"""Orchestration layer: extract -> filter -> aggregate -> render -> report.

The ``main()`` function wires together the extraction, aggregation, and
rendering modules into a single pipeline. It is called by the argparse front-end
in :mod:`token_dashboard.cli`; the package entry point ``python -m token_dashboard``
delegates here.

Month filtering handles the real on-disk schema where ``started_at`` is a Unix
epoch float (not an ISO string). Records with ``None`` started_at are skipped.
"""
from __future__ import annotations

import datetime as _dt
import os
from typing import Optional

from token_dashboard.aggregate import (
    by_day,
    by_model,
    by_profile,
    by_provider,
    summary,
)
from token_dashboard.extract import extract_all
from token_dashboard.render import render_html

# Monthly subscriptions applied in addition to per-session API cost.
# ZAI's cost is configurable at runtime via the ``--zai-cost`` CLI flag.
DEFAULT_SUBSCRIPTIONS = [
    {"name": "OpenAI Plus", "cost": 20.0},
    {"name": "Windsurf Pro", "cost": 15.0},
    {"name": "ZAI", "cost": 0.0},  # configurable via --zai-cost
]


def _month_of(started_at) -> Optional[str]:
    """Return ``YYYY-MM`` for a Unix-epoch ``started_at``, or ``None`` if invalid.

    ``started_at`` in the real session DB is a float epoch (e.g.
    ``1782235534.65``). Returns ``None`` when the value is ``None`` or cannot be
    interpreted as a number, so callers can simply skip such records.
    """
    if started_at is None:
        return None
    try:
        return _dt.datetime.fromtimestamp(float(started_at), _dt.timezone.utc).strftime("%Y-%m")
    except (TypeError, ValueError, OverflowError, OSError):
        return None


def _filter_month(records: list[dict], month: str) -> list[dict]:
    """Keep only records whose ``started_at`` falls in the given ``YYYY-MM`` month.

    Records with ``None`` started_at (or unparseable values) are skipped.
    """
    out = []
    for r in records:
        ym = _month_of(r.get("started_at"))
        if ym is not None and ym == month:
            out.append(r)
    return out


def build_subscriptions(zai_cost: float = 0.0) -> list[dict]:
    """Return the subscription list with the configurable ZAI cost applied."""
    subs = []
    for s in DEFAULT_SUBSCRIPTIONS:
        item = dict(s)
        if item["name"] == "ZAI":
            item["cost"] = float(zai_cost)
        subs.append(item)
    return subs


def main(
    profiles_dir: str = "profiles",
    output: str = "token-usage.html",
    month: Optional[str] = None,
    zai_cost: float = 0.0,
) -> int:
    """Run the full dashboard pipeline.

    1. Extract all records from every profile DB under ``profiles_dir``.
    2. Filter to ``month`` (defaults to the current UTC month).
    3. Aggregate by provider, model, day, profile, and compute grand totals.
    4. Render the dashboard HTML to ``output``.
    5. Print a token/cost summary to stdout.

    Returns the number of records rendered (useful for tests; ``0`` is not an
    error -- an empty dashboard is still produced).
    """
    if month is None:
        month = _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m")

    # 1. Extract
    records = extract_all(profiles_dir)

    # 2. Filter by month
    records = _filter_month(records, month)

    # 3. Aggregate
    aggregates = {
        "provider": by_provider(records),
        "model": by_model(records),
        "day": by_day(records),
        "profile": by_profile(records),
        "summary": summary(records),
    }

    # 4. Render
    subscriptions = build_subscriptions(zai_cost)
    os.makedirs(os.path.dirname(os.path.abspath(output)), exist_ok=True)
    out_path = render_html(aggregates, subscriptions, output)

    # 5. Print summary to stdout
    s = aggregates["summary"]
    total_in = s["total_tokens_in"]
    total_out = s["total_tokens_out"]
    api_cost = s["total_cost"]
    sub_total = sum(item["cost"] for item in subscriptions)
    monthly_total = api_cost + sub_total

    print("=" * 60)
    print(f"Token Usage Dashboard  (month: {month})")
    print("=" * 60)
    print(f"Sessions:        {s['session_count']}")
    print(f"Input tokens:    {total_in:,}")
    print(f"Output tokens:   {total_out:,}")
    print(f"Total tokens:    {total_in + total_out:,}")
    print("-" * 60)
    print(f"API cost:        ${api_cost:,.2f}")
    print(f"Subscriptions:   ${sub_total:,.2f}")
    for item in subscriptions:
        print(f"  - {item['name']:<14} ${item['cost']:,.2f}")
    print("-" * 60)
    print(f"Monthly total:   ${monthly_total:,.2f}")
    print(f"Output:          {out_path}")
    print("=" * 60)

    return s["session_count"]
