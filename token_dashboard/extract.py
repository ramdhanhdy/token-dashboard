"""Data extraction module for the token dashboard.

Reads all Hermes profile session DBs and normalizes provider/model names.

Real DB schema notes (verified against Hermes profile session DBs):
- The provider column is named ``billing_provider`` (the task spec's ``provider``
  column does not exist in practice). We support both, preferring billing_provider.
- Models may carry provider routing prefixes (``umans-``, ``custom:``,
  ``opencode-go/``) that should be stripped to reveal the canonical model name.
- ``estimated_cost_usd`` and token columns may be NULL; we coerce NULL -> 0.
"""
from __future__ import annotations

import glob
import os
import re
import sqlite3
from typing import Optional

# Columns that MUST all be present in the sessions table for us to read it.
REQUIRED_COLUMNS = (
    "model",
    "input_tokens",
    "output_tokens",
    "estimated_cost_usd",
    "started_at",
)

# Known provider routing prefixes that prefix a model name and should be stripped.
_MODEL_PREFIXES = ("umans-", "custom:", "opencode-go/")

# Map of raw provider values to clean canonical names.
_PROVIDER_MAP = {
    "custom": "umans",
    "custom:api.code.umans.ai": "umans",
}


def normalize_provider(raw: Optional[str]) -> str:
    """Normalize a raw provider/billing_provider string to a clean canonical name.

    - ``custom`` and ``custom:api.code.umans.ai`` -> ``umans``
    - ``zai``, ``opencode-go``, ``deepseek``, ``minimax``, ``xiaomi`` -> themselves
    - ``None`` -> ``unknown``
    - Unknown values are lowercased and stripped, then passed through.
    """
    if raw is None:
        return "unknown"
    cleaned = str(raw).strip().lower()
    if not cleaned:
        return "unknown"
    return _PROVIDER_MAP.get(cleaned, cleaned)


def normalize_model(raw: Optional[str]) -> str:
    """Strip provider routing prefixes from a model name.

    - ``umans-glm-5.2``      -> ``glm-5.2``
    - ``custom:glm-5.2``     -> ``glm-5.2``
    - ``opencode-go/glm-5.2`` -> ``glm-5.2``
    - ``deepseek-v4-pro``    -> ``deepseek-v4-pro`` (canonical, untouched)
    - ``None``               -> ``unknown``
    """
    if raw is None:
        return "unknown"
    name = str(raw).strip()
    if not name:
        return "unknown"
    changed = True
    while changed:
        changed = False
        for prefix in _MODEL_PREFIXES:
            if name.lower().startswith(prefix):
                name = name[len(prefix):]
                changed = True
                break
    return name


def _table_columns(conn: sqlite3.Connection, table: str) -> set[str]:
    cur = conn.execute(f"PRAGMA table_info({table})")
    return {row[1] for row in cur.fetchall()}


def extract_all(profiles_dir: str = "profiles") -> list[dict]:
    """Read every ``<profile>/state.db`` under ``profiles_dir``.

    For each DB whose ``sessions`` table has the required columns, query token
    and cost data, normalize provider/model names, and return a list of dicts
    with keys: profile, provider, model, input_tokens, output_tokens,
    estimated_cost_usd, started_at.

    DBs lacking required columns are silently skipped. Missing/NULL tokens and
    costs are coerced to 0. Missing directories or empty dirs return [].
    """
    pattern = os.path.join(profiles_dir, "*", "state.db")
    records: list[dict] = []
    for db_path in sorted(glob.glob(pattern)):
        profile = os.path.basename(os.path.dirname(db_path))
        try:
            conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
        except sqlite3.Error:
            continue
        try:
            cols = _table_columns(conn, "sessions")
            if not cols.issuperset(REQUIRED_COLUMNS):
                continue
            # Prefer billing_provider, fall back to provider.
            provider_col = "billing_provider" if "billing_provider" in cols else (
                "provider" if "provider" in cols else None
            )
            select_cols = [
                provider_col if provider_col else "NULL",
                "model",
                "input_tokens",
                "output_tokens",
                "estimated_cost_usd",
                "started_at",
            ]
            query = "SELECT {} FROM sessions".format(", ".join(select_cols))
            cur = conn.execute(query)
            for row in cur.fetchall():
                raw_provider, raw_model, in_tok, out_tok, cost, started = row
                records.append({
                    "profile": profile,
                    "provider": normalize_provider(raw_provider),
                    "model": normalize_model(raw_model),
                    "input_tokens": int(in_tok) if in_tok is not None else 0,
                    "output_tokens": int(out_tok) if out_tok is not None else 0,
                    "estimated_cost_usd": float(cost) if cost is not None else 0.0,
                    "started_at": started,
                })
        except sqlite3.Error:
            continue
        finally:
            conn.close()
    return records
