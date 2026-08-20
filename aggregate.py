"""TokenBoard aggregator.

Reads the raw agent-log extraction (data/agent-*.json) + Hermes billing
metadata and produces one normalized dataset with corrected pricing, using
the resolution chain:

  1. config overrides (exact model / provider+model)     -> your numbers
  2. Hermes actual_cost_usd join (provider + model)      -> provider-reported
  3. subscription / gateway provider rules               -> $0 marginal (labeled)
  4. public rate-card estimate                           -> flagged low confidence

Outputs: data/normalized.json (dashboard + export) and data/export.csv.
"""

from __future__ import annotations

import csv
import glob
import json
import os
import sqlite3
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
CONFIG = ROOT / "config" / "pricing.yaml"
HERMES_HOME = Path(os.environ.get("HERMES_HOME", Path.home() / "AppData" / "Local" / "hermes"))


# --------------------------------------------------------------------------- #
# Config
# --------------------------------------------------------------------------- #
def load_config() -> dict:
    with open(CONFIG, encoding="utf-8") as f:
        cfg = yaml.safe_load(f) or {}
    cfg["subscription_providers"] = cfg.get("subscription_providers") or {}
    cfg["gateway_providers"] = cfg.get("gateway_providers") or {}
    cfg["overrides"] = cfg.get("overrides") or []
    return cfg


def find_override(cfg: dict, provider: str | None, model: str) -> dict | None:
    for ov in cfg["overrides"]:
        key = ov.get("model") or ""
        if "/" in key:
            p, m = key.split("/", 1)
            if p == provider and m == model:
                return ov
        elif key == model:
            return ov
    return None


# --------------------------------------------------------------------------- #
# Hermes billing metadata (actual costs + billing modes + profiles)
# --------------------------------------------------------------------------- #
def read_hermes_db(db_path: Path, profile: str) -> list[dict]:
    """Return per-(provider, model) billing rows from one Hermes state.db."""
    rows = []
    if not db_path.exists():
        return rows
    try:
        con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    except sqlite3.Error:
        return rows
    try:
        cur = con.cursor()
        # session_model_usage: per-session per-model billing detail
        try:
            for r in cur.execute(
                """
                SELECT billing_provider, model, billing_mode,
                       SUM(api_call_count), SUM(input_tokens), SUM(output_tokens),
                       SUM(cache_read_tokens), SUM(reasoning_tokens),
                       SUM(estimated_cost_usd), SUM(actual_cost_usd)
                FROM session_model_usage
                GROUP BY billing_provider, model, billing_mode
                """
            ):
                rows.append(
                    {
                        "hermes_profile": profile,
                        "billing_provider": r[0],
                        "model": r[1],
                        "billing_mode": r[2],
                        "api_calls": r[3] or 0,
                        "input": r[4] or 0,
                        "output": r[5] or 0,
                        "cache_read": r[6] or 0,
                        "reasoning": r[7] or 0,
                        "estimated_cost": r[8] or 0.0,
                        "actual_cost": r[9],
                    }
                )
        except sqlite3.OperationalError:
            pass
        # sessions: billing_mode coverage
        try:
            for r in cur.execute(
                """
                SELECT billing_provider, billing_mode, COUNT(*),
                       SUM(input_tokens), SUM(output_tokens)
                FROM sessions GROUP BY billing_provider, billing_mode
                """
            ):
                rows.append(
                    {
                        "hermes_profile": profile,
                        "billing_provider": r[0],
                        "model": None,
                        "billing_mode": r[1],
                        "api_calls": 0,
                        "input": r[3] or 0,
                        "output": r[4] or 0,
                        "cache_read": 0,
                        "reasoning": 0,
                        "estimated_cost": 0.0,
                        "actual_cost": None,
                        "_sessions": r[2],
                    }
                )
        except sqlite3.OperationalError:
            pass
    finally:
        con.close()
    return rows


def read_all_hermes() -> list[dict]:
    rows = read_hermes_db(HERMES_HOME / "state.db", "default")
    for db in sorted(glob.glob(str(HERMES_HOME / "profiles" / "*" / "state.db"))):
        rows.extend(read_hermes_db(Path(db), Path(db).parent.name))
    return rows


def hermes_actual_index(hermes_rows: list[dict]) -> dict[tuple[str, str], float]:
    """(provider, model) -> actual_cost_usd reported by providers."""
    idx: dict[tuple[str, str], float] = {}
    for r in hermes_rows:
        if r.get("model") and r.get("actual_cost") is not None:
            key = (r["billing_provider"] or "", r["model"])
            idx[key] = idx.get(key, 0.0) + r["actual_cost"]
    return idx


def hermes_billing_modes(hermes_rows: list[dict]) -> dict[str, set[str]]:
    """provider -> set of billing modes observed."""
    modes: dict[str, set[str]] = {}
    for r in hermes_rows:
        if r.get("billing_provider"):
            modes.setdefault(r["billing_provider"], set()).add(r.get("billing_mode") or "")
    return modes


# --------------------------------------------------------------------------- #
# Model normalization
# --------------------------------------------------------------------------- #
_GATEWAY_PREFIXES = ("umans-",)
_VARIANT_SUFFIXES = (":free", ":extended", ":nitro", ":floor", ":beta")

# Trailing channel markers: same model served on a preview channel.
_CHANNEL_SUFFIXES = ("-preview",)
# Trailing thinking-budget markers: same model, different reasoning level.
# NOTE: "-max" is intentionally NOT here — several providers (qwen3.8-max,
# qwen3.7-max) use "-max" as a product tier, not a reasoning level. Those
# reasoning "-max" variants are handled explicitly in _ALIAS_MAP below.
_REASONING_SUFFIXES = ("-high", "-medium", "-low")

# Aliases for model-id variants the catalog does not carry verbatim.
# Maps extractor spellings -> canonical model names.
_ALIAS_MAP = {
    "glm-5-2": "glm-5.2",
    "glm-5-2-1m": "glm-5.2",
    "gpt-5-6-sol": "gpt-5.6-sol",
    "gpt-5-6-terra": "gpt-5.6-terra",
    "gpt-5-6-luna": "gpt-5.6-luna",
    "claude-opus-4-6-thinking": "claude-opus-4.6",
    "claude-opus-4-6": "claude-opus-4.6",
    "claude sonnet 4-5": "claude-sonnet-4.5",
    "claude sonnet 4": "claude-sonnet-4",
    "deepseek-v4-flash-0731": "deepseek-v4-flash",
    "deepseek-v4-flash-latest": "deepseek-v4-flash",
    "kimi-k3-max": "kimi-k3",
    # --- same model, reasoning-level / channel / free-form spellings ---
    "deepseek-v4-flash-max": "deepseek-v4-flash",
    "gpt-5.1-codex-max": "gpt-5.1-codex",
    "grok-4-5": "grok-4.5",
    "openai gpt-5-codex (auto)": "gpt-5-codex",
    "deepseek-v4-pro-0813-lab": "deepseek-v4-pro",
}


def normalize_model(name: str) -> str:
    """cmc/deepseek/deepseek-v4-flash -> deepseek-v4-flash.

    Strips router/gateway path prefixes, marketplace variant suffixes, gateway
    brand prefixes, and same-model channel/thinking-budget suffixes (preview,
    -high/-medium/-low) so the same logical model aggregates into one row.
    """
    n = (name or "").strip()
    if "/" in n:
        n = n.split("/")[-1]
    for suf in _VARIANT_SUFFIXES:
        if n.endswith(suf):
            n = n[: -len(suf)]
    for pre in _GATEWAY_PREFIXES:
        if n.startswith(pre):
            n = n[len(pre):]
    # Same model on a preview channel / at a different reasoning level.
    # Loop to handle stacked suffixes.
    changed = True
    while changed:
        changed = False
        for suf in _CHANNEL_SUFFIXES + _REASONING_SUFFIXES:
            if n.endswith(suf):
                n = n[: -len(suf)]
                changed = True
    n = n or (name or "unknown")
    return _ALIAS_MAP.get(n, n)


# --------------------------------------------------------------------------- #
# Pricing resolution
# --------------------------------------------------------------------------- #
def load_openrouter_prices() -> dict:
    path = DATA / "openrouter-prices.json"
    if not path.exists():
        return {}
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError):
        return {}


def resolve_price(
    cfg: dict,
    provider: str | None,
    model: str,
    tokens: int,
    cost_estimate: float,
    hermes_actual: dict[tuple[str, str], float],
    openrouter: dict,
    input_t: int = 0,
    output_t: int = 0,
    cache_read_t: int = 0,
    cache_write_t: int = 0,
) -> tuple[float, str, str, str | None]:
    """Return (cost_usd, source_label, confidence, billing_note).

    Philosophy: this is a consumption dashboard, not an invoice. Every row
    shows what the consumption is WORTH at list price; the billing_note
    says who actually absorbed it (subscription / unmetered gateway).

    Resolution chain:
      1. config override            -> your numbers (high)
      2. Hermes actual cost > $0    -> provider-reported money (high)
      3. OpenRouter catalog rates   -> list price, computed per token (medium)
      4. extractor estimate > $0    -> public rate cards (low)
      5. nothing matched            -> $0, labeled unpriced (needs attention)
    """
    provider = provider or ""
    # billing context — never zeros the number, only labels who paid
    billing = None
    if provider in cfg["subscription_providers"]:
        billing = "subscription-included"
    elif provider in cfg["gateway_providers"]:
        billing = "gateway-unmetered"

    # 1. config override (highest priority)
    ov = find_override(cfg, provider, model)
    if ov is not None:
        rates = ov.get("rates_per_mtok") or {}
        cost = (
            input_t * rates.get("input", 0) / 1e6
            + output_t * rates.get("output", 0) / 1e6
            + cache_read_t * rates.get("cache_read", 0) / 1e6
        )
        return cost, "config-override", "high", billing
    # 2. Hermes actual cost — only when the provider actually charged money.
    #    actual_cost == 0 means "absorbed" (subscription/unmetered), which is
    #    billing context, not a price — the list price below stays visible.
    actual = hermes_actual.get((provider, model))
    if actual and actual > 0:
        return actual, "hermes-actual", "high", billing
    # 3. OpenRouter catalog — real per-token list prices, computed honestly.
    #    Match raw id -> normalized slug -> alias map, in that order.
    model_norm = normalize_model(model)
    rec = (
        openrouter.get(model)
        or openrouter.get(model_norm)
        or openrouter.get(_ALIAS_MAP.get(model_norm, ""))
        or openrouter.get(_ALIAS_MAP.get(model, ""))
    )
    if rec is not None:
        cost = (
            input_t * rec["prompt"]
            + output_t * rec["completion"]
            + cache_read_t * rec["cache_read"]
            + cache_write_t * rec.get("cache_write", 0)
        )
        return cost, "openrouter-catalog", "medium", billing
    # 4. extractor estimate (public rate cards) — better than silence
    if cost_estimate > 0:
        # Sanitize upstream scaling bug where Hermes/extractor logged tokens * rate without / 1e6.
        # Any rate exceeding $100 per 1M tokens ($0.0001/token) is a 10^6 scaling artifact.
        implied_rate = (cost_estimate / max(tokens, 1)) * 1e6
        if implied_rate > 100.0:
            cost_estimate = cost_estimate / 1e6
        return cost_estimate, "extractor-estimate", "low", billing
    # 5. truly unknown — $0 but flagged, never silently
    return 0.0, "unpriced", "low", billing


# --------------------------------------------------------------------------- #
# Main aggregation
# --------------------------------------------------------------------------- #
def aggregate() -> dict:
    cfg = load_config()

    with open(DATA / "agent-models.json", encoding="utf-8") as f:
        models_doc = json.load(f)
    with open(DATA / "activity-graph.json", encoding="utf-8") as f:
        graph_doc = json.load(f)
    with open(DATA / "agent-monthly.json", encoding="utf-8") as f:
        monthly_doc = json.load(f)
    hourly_entries = []
    hourly_path = DATA / "agent-hourly.json"
    if hourly_path.exists():
        with open(hourly_path, encoding="utf-8") as f:
            hourly_entries = json.load(f).get("entries", [])

    hermes_rows = read_all_hermes()
    actual_idx = hermes_actual_index(hermes_rows)
    billing_modes = hermes_billing_modes(hermes_rows)
    openrouter = load_openrouter_prices()

    # subscription detection from Hermes billing modes
    for r in hermes_rows:
        if r.get("billing_mode") == "subscription_included" and r.get("billing_provider"):
            cfg["subscription_providers"].setdefault(
                r["billing_provider"], {"plan": "Hermes-reported subscription", "monthly_fee_usd": 0.0}
            )

    entries = []
    merged: dict[tuple[str, str, str], dict] = {}
    totals = {"input": 0, "output": 0, "cacheRead": 0, "cacheWrite": 0, "reasoning": 0, "messages": 0}
    cost_totals = {"corrected": 0.0, "estimate": 0.0}
    confidence_counts = {"high": 0, "medium": 0, "low": 0}
    clients = {}

    for e in models_doc["entries"]:
        provider = e.get("provider")
        model_raw = e.get("model", "")
        model = normalize_model(model_raw)

        tokens = e["input"] + e["output"] + e["cacheRead"] + e["cacheWrite"]
        if tokens == 0:
            continue  # empty rows carry no information

        cost, source, confidence, billing = resolve_price(
            cfg, provider, model_raw, tokens,
            e.get("cost", 0.0), actual_idx, openrouter,
            input_t=e["input"], output_t=e["output"],
            cache_read_t=e["cacheRead"], cache_write_t=e["cacheWrite"],
        )

        # billing-mode cross-check from Hermes sessions (context, not a price)
        modes = billing_modes.get(provider, set())
        if "subscription_included" in modes:
            billing = "subscription-included"

        # merge rows that collapse to the same (client, provider, model) slug
        key = (e["client"], provider or "unknown", model)
        row = merged.get(key)
        if row is None:
            row = {
                "client": e["client"],
                "provider": provider or "unknown",
                "model": model,
                "model_raw": model_raw,
                "input": 0, "output": 0, "cacheRead": 0, "cacheWrite": 0,
                "reasoning": 0, "messages": 0, "tokens": 0,
                "cost_corrected": 0.0, "cost_estimate": 0.0,
                "cost_source": source, "confidence": confidence,
                "billing": billing,
            }
            merged[key] = row
            confidence_counts[confidence] += 1
        row["input"] += e["input"]
        row["output"] += e["output"]
        row["cacheRead"] += e["cacheRead"]
        row["cacheWrite"] += e["cacheWrite"]
        row["reasoning"] += e["reasoning"]
        row["messages"] += e["messageCount"]
        row["tokens"] += tokens
        row["cost_corrected"] += cost
        row["cost_estimate"] += e.get("cost", 0.0)

        for k in totals:
            totals[k] += e.get(
                {"input": "input", "output": "output", "cacheRead": "cacheRead",
                 "cacheWrite": "cacheWrite", "reasoning": "reasoning",
                 "messages": "messageCount"}[k],
                0,
            )
        cost_totals["corrected"] += cost
        cost_totals["estimate"] += e.get("cost", 0.0)
        clients[e["client"]] = clients.get(e["client"], 0) + 1

    entries = list(merged.values())
    for row in entries:
        row["cost_corrected"] = round(row["cost_corrected"], 6)
        row["cost_estimate"] = round(row["cost_estimate"], 6)
    entries.sort(key=lambda x: -x["tokens"])

    # daily trend from graph contributions (with 10^6 scaling sanity check)
    daily = []
    for c in graph_doc["contributions"]:
        tokens_d = c["totals"]["tokens"]
        cost_d = c["totals"]["cost"]
        if tokens_d > 0 and (cost_d / tokens_d) * 1e6 > 100.0:
            cost_d = cost_d / 1e6
        daily.append({
            "date": c["date"],
            "tokens": tokens_d,
            "cost": round(cost_d, 4),
            "messages": c["totals"]["messages"],
        })

    # monthly rollup
    monthly = monthly_doc["entries"]

    # --- derived analytics (peculiar-taste layer) --------------------------- #
    cache_total = totals["cacheRead"] + totals["input"]
    cache_hit_rate = totals["cacheRead"] / cache_total if cache_total else 0.0

    # concentration: how skewed is consumption? (Herfindahl-style)
    by_model_tokens: dict[str, int] = {}
    for e in entries:
        by_model_tokens[e["model"]] = by_model_tokens.get(e["model"], 0) + e["tokens"]
    total_t = sum(by_model_tokens.values()) or 1
    hhi = sum((v / total_t) ** 2 for v in by_model_tokens.values())
    top3 = sorted(by_model_tokens.items(), key=lambda x: -x[1])[:3]
    top3_share = sum(v for _, v in top3) / total_t

    # burn pace: last 7 active days vs 30-day average
    recent = daily[-7:] if len(daily) >= 7 else daily
    last30 = daily[-30:] if len(daily) >= 30 else daily
    burn_7d = sum(d["tokens"] for d in recent) / max(len(recent), 1)
    burn_30d = sum(d["tokens"] for d in last30) / max(len(last30), 1)

    # streak: consecutive active days ending today/yesterday
    streak = 0
    if daily:
        from datetime import date, timedelta
        cursor = date.fromisoformat(daily[-1]["date"])
        dates = {d["date"] for d in daily}
        while cursor.isoformat() in dates:
            streak += 1
            cursor -= timedelta(days=1)

    # peak day
    peak = max(daily, key=lambda d: d["tokens"]) if daily else None

    # hourly rhythm is not available from extraction; skip honestly.

    summary = {
        "total_tokens": sum(totals.values()) - totals["messages"],
        "totals": totals,
        "cost_corrected_usd": round(cost_totals["corrected"], 2),
        "cost_estimate_usd": round(cost_totals["estimate"], 2),
        "cost_correction": round(cost_totals["estimate"] - cost_totals["corrected"], 2),
        "confidence": confidence_counts,
        "clients": clients,
        "sources_detected": len(clients),
        "subscription_plans": cfg["subscription_providers"],
        "analytics": {
            "absorbed_value_usd": round(
                sum(r["cost_corrected"] for r in entries if r.get("billing")), 2
            ),
            "absorbed_ratio": round(
                sum(r["cost_corrected"] for r in entries if r.get("billing"))
                / cost_totals["corrected"]
                if cost_totals["corrected"] > 0
                else 0.0,
                4,
            ),
            "cache_hit_rate": round(cache_hit_rate, 4),
            "concentration_hhi": round(hhi, 4),
            "top3_models_share": round(top3_share, 4),
            "top3_models": [{"model": m, "tokens": t} for m, t in top3],
            "burn_tokens_per_day_7d": int(burn_7d),
            "burn_tokens_per_day_30d": int(burn_30d),
            "burn_ratio": round(burn_7d / burn_30d, 3) if burn_30d else None,
            "active_day_streak": streak,
            "peak_day": peak,
            "active_days": len(daily),
            "time_metrics": graph_doc.get("timeMetrics"),
        },
        "generated_at": __import__("datetime").datetime.now().isoformat(timespec="seconds"),
    }

    # hourly series — compact rows for the granularity view
    hourly = [
        [h["hour"], h["input"] + h["output"] + h["cacheRead"] + h["cacheWrite"], h["messageCount"]]
        for h in hourly_entries
    ]

    result = {"summary": summary, "entries": entries, "daily": daily, "monthly": monthly, "hourly": hourly}

    DATA.mkdir(exist_ok=True)
    with open(DATA / "normalized.json", "w", encoding="utf-8") as f:
        json.dump(result, f, indent=1)

    # CSV export for analysis
    with open(DATA / "export.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(
            f,
            fieldnames=[
                "client", "provider", "model", "model_raw", "input", "output", "cacheRead",
                "cacheWrite", "reasoning", "messages", "tokens",
                "cost_corrected", "cost_estimate", "cost_source", "confidence", "billing",
            ],
        )
        w.writeheader()
        for e in entries:
            w.writerow(e)

    return result


if __name__ == "__main__":
    r = aggregate()
    s = r["summary"]
    print(f"Sources detected: {s['sources_detected']} -> {sorted(s['clients'])}")
    print(f"Entries: {len(r['entries'])}")
    print(f"Tokens: {s['total_tokens']:,}")
    print(f"Cost corrected: ${s['cost_corrected_usd']:,.2f}  (rate-card estimate: ${s['cost_estimate_usd']:,.2f})")
    print(f"Correction: ${s['cost_correction']:,.2f}")
    print(f"Confidence: {s['confidence']}")
    print("Wrote data/normalized.json + data/export.csv")
