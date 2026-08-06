# Token Dashboard

A personal token-usage dashboard that auto-detects every AI agent on your machine,
prices consumption honestly, and renders it in a hand-built dark interface.

## What it does

- **Zero-config detection** — scans known agent session stores (10+ sources: Hermes
  profiles, CLI agents, desktop apps) with no registration or setup.
- **Honest pricing** — a resolution chain that never fabricates a number:
  1. your overrides (`config/pricing.yaml`)
  2. provider-reported actuals
  3. OpenRouter list prices (fetched live, cached in `data/`)
  4. public rate-card estimates (flagged)
  5. genuinely unknown models → shown at $0 and flagged, never silently
- **Consumption value, not an invoice** — every row shows what usage is worth at
  list prices; billing tags (`plan` / `gateway`) say who absorbed it.
- **Time granularity** — hour / day / week / month views over windows from 7d to
  all-time (span derived from your actual data, not a default).
- **Model normalization** — router slugs (`cmc/deepseek/deepseek-v4-flash`)
  collapse to the real model name, so the same model aggregates into one row.
- **Export** — full ledger as CSV.

## Run

```bash
python -m venv .venv
.venv/Scripts/pip install -r requirements.txt   # Windows
# or: .venv/bin/pip install -r requirements.txt # macOS/Linux

python aggregate.py      # rebuild data/normalized.json from detected sources
python server.py         # dashboard at http://127.0.0.1:8377
```

`SCAN SOURCES` on the dashboard re-runs extraction and aggregation (~1 min).

## Layout

```
aggregate.py         pricing resolution chain + analytics + CSV export
fetch_prices.py      fetch OpenRouter catalog -> data/openrouter-prices.json
server.py            FastAPI: dashboard, /api/data, /api/refresh, /export.csv
web/index.html       the dashboard (hand-rolled SVG, no chart libraries)
config/pricing.yaml  your rate overrides, subscription & gateway rules
data/                generated artifacts (gitignored, regenerable)
```

## License

MIT
