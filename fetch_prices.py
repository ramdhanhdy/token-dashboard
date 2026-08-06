"""Fetch the OpenRouter model catalog and cache a normalized price table.

Output: data/openrouter-prices.json keyed by:
  - full model id   ("deepseek/deepseek-v4-flash")
  - normalized slug ("deepseek-v4-flash")  <- first canonical entry wins

Prices are USD per token (as OpenRouter returns them). The aggregator
converts to per-Mtok at lookup time.
"""

from __future__ import annotations

import json
import urllib.request
from pathlib import Path

DATA = Path(__file__).resolve().parent / "data"
URL = "https://openrouter.ai/api/v1/models"


def fetch() -> dict:
    req = urllib.request.Request(URL, headers={"User-Agent": "tokenboard/0.1"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode("utf-8"))["data"]


def num(p: dict, key: str) -> float:
    try:
        return float(p.get(key) or 0)
    except (TypeError, ValueError):
        return 0.0


def build(models: list[dict]) -> dict:
    prices: dict[str, dict] = {}
    for m in models:
        p = m.get("pricing") or {}
        rec = {
            "prompt": num(p, "prompt"),
            "completion": num(p, "completion"),
            "cache_read": num(p, "input_cache_read"),
            "cache_write": num(p, "input_cache_write"),
        }
        prices[m["id"]] = rec
        seg = m["id"].split("/")[-1]
        if seg not in prices:  # first canonical entry wins
            prices[seg] = rec
    return prices


def main() -> None:
    models = fetch()
    prices = build(models)
    DATA.mkdir(exist_ok=True)
    with open(DATA / "openrouter-prices.json", "w", encoding="utf-8") as f:
        json.dump(prices, f, indent=1)
    print(f"models in catalog: {len(models)}")
    print(f"price entries (id + slug): {len(prices)}")
    for nm in ["glm-5.2", "kimi-k3", "deepseek-v4-flash", "gpt-5.6-sol", "hy3"]:
        r = prices.get(nm)
        if r:
            print(
                f"{nm:20s} in=${r['prompt']*1e6:.3f}/M  out=${r['completion']*1e6:.3f}/M"
                f"  cache_read=${r['cache_read']*1e6:.4f}/M"
            )
        else:
            print(f"{nm:20s} MISSING")


if __name__ == "__main__":
    main()
