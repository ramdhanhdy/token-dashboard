"""Aggregation module for the token dashboard.

Groups extracted session records into chart-ready summaries.

Records are dicts with keys: profile, provider, model, input_tokens,
output_tokens, estimated_cost_usd, started_at. ``estimated_cost_usd`` may be
None for sessions without billing data; such records are counted in session
totals and tokens but skipped in cost sums.
"""
from __future__ import annotations

from typing import Iterable
import datetime as _dt


def _group(records: Iterable[dict], key_fn) -> dict:
    """Group records by ``key_fn``, summing tokens/cost and counting sessions.

    Cost is summed only over records where estimated_cost_usd is not None.
    Returns ``{key: {total_in, total_out, total_cost, session_count}}``.
    """
    out: dict = {}
    for r in records:
        key = key_fn(r)
        bucket = out.setdefault(
            key,
            {"total_in": 0, "total_out": 0, "total_cost": 0.0, "session_count": 0},
        )
        bucket["total_in"] += r["input_tokens"]
        bucket["total_out"] += r["output_tokens"]
        cost = r["estimated_cost_usd"]
        if cost is not None:
            bucket["total_cost"] += cost
        bucket["session_count"] += 1
    return out


def by_provider(records: list[dict]) -> dict:
    """Group records by provider, returning per-provider totals."""
    return _group(records, lambda r: r["provider"])


def by_model(records: list[dict]) -> dict:
    """Group records by model, returning per-model totals."""
    return _group(records, lambda r: r["model"])


def by_profile(records: list[dict]) -> dict:
    """Group records by profile name, returning per-profile totals."""
    return _group(records, lambda r: r["profile"])


def _day_key(started_at) -> str:
    """Convert a ``started_at`` value (Unix epoch float/int) to ``YYYY-MM-DD``."""
    return _dt.datetime.fromtimestamp(float(started_at), _dt.timezone.utc).strftime("%Y-%m-%d")


def by_day(records: list[dict]) -> dict:
    """Group records by date (YYYY-MM-DD), returning per-day token/cost totals.

    Unlike ``by_provider``/``by_model``/``by_profile``, the per-day dict does not
    include ``session_count``.
    """
    out: dict = {}
    for r in records:
        key = _day_key(r["started_at"])
        bucket = out.setdefault(key, {"total_in": 0, "total_out": 0, "total_cost": 0.0})
        bucket["total_in"] += r["input_tokens"]
        bucket["total_out"] += r["output_tokens"]
        cost = r["estimated_cost_usd"]
        if cost is not None:
            bucket["total_cost"] += cost
    return out


def summary(records: list[dict]) -> dict:
    """Compute grand totals across all records.

    Returns a dict with:
    - total_tokens_in, total_tokens_out: sum across all records
    - total_cost: sum of non-None costs
    - cost_coverage_pct: percentage of records with non-None estimated_cost_usd
    - date_range: (start, end) as YYYY-MM-DD strings, or (None, None) if empty
    - session_count: number of records
    """
    if not records:
        return {
            "total_tokens_in": 0,
            "total_tokens_out": 0,
            "total_cost": 0.0,
            "cost_coverage_pct": 0.0,
            "date_range": (None, None),
            "session_count": 0,
        }
    total_in = sum(r["input_tokens"] for r in records)
    total_out = sum(r["output_tokens"] for r in records)
    covered = [r for r in records if r["estimated_cost_usd"] is not None]
    total_cost = sum(r["estimated_cost_usd"] for r in covered)
    coverage = 100.0 * len(covered) / len(records)
    dates = sorted(_day_key(r["started_at"]) for r in records)
    return {
        "total_tokens_in": total_in,
        "total_tokens_out": total_out,
        "total_cost": total_cost,
        "cost_coverage_pct": coverage,
        "date_range": (dates[0], dates[-1]),
        "session_count": len(records),
    }
