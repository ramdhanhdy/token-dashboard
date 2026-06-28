"""Argparse front-end for the token dashboard CLI.

Parses command-line flags and delegates to :func:`token_dashboard.main.main`.
Invocation: ``python -m token_dashboard [options]``.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import os
import sys

from token_dashboard.main import main as run_pipeline


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="token_dashboard",
        description=(
            "Generate an HTML token-usage dashboard from Hermes profile session "
            "databases. Extracts token/cost data, filters to a single month, "
            "aggregates by provider/model/day/profile, and renders a self-contained "
            "dark-themed HTML report."
        ),
    )
    parser.add_argument(
        "--profiles-dir",
        default=os.environ.get("HERMES_PROFILES_DIR", "profiles"),
        help="Directory containing <profile>/state.db databases "
             "(default: $HERMES_PROFILES_DIR or './profiles').",
    )
    parser.add_argument(
        "--output",
        default="token-usage.html",
        help="Path to write the HTML dashboard (default: token-usage.html).",
    )
    parser.add_argument(
        "--month",
        default=None,
        help="Filter records to this month, as YYYY-MM "
             "(default: current UTC month).",
    )
    parser.add_argument(
        "--zai-cost",
        type=float,
        default=0.0,
        help="Monthly cost of the ZAI subscription, in USD (default: 0).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """Parse ``argv`` and run the dashboard pipeline.

    Returns the process exit code (0 on success).
    """
    parser = _build_parser()
    args = parser.parse_args(argv)

    # Default month is the current UTC month, computed here so the value is
    # stable for a single CLI invocation regardless of when main() resolves it.
    month = args.month
    if month is None:
        month = _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m")

    run_pipeline(
        profiles_dir=args.profiles_dir,
        output=args.output,
        month=month,
        zai_cost=args.zai_cost,
    )
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
