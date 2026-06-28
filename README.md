# Token Usage Dashboard

Standalone HTML token-usage dashboard for [Hermes Agent](https://github.com/nousresearch/hermes-agent) profile session databases. Aggregates token counts and estimated costs across all providers, models, profiles, and time periods — then renders a self-contained dark-themed HTML report.

## Quick Start

```bash
# Install
pip install -e .

# Generate dashboard from default ./profiles directory
python -m token_dashboard

# Or point to a specific profiles directory
python -m token_dashboard --profiles-dir /path/to/profiles --output dashboard.html
```

Open the generated `token-usage.html` in your browser.

## What It Shows

- **Subscription costs** — flat-rate line items (OpenAI Plus, Windsurf Pro, ZAI)
- **Tokens by provider** — bar chart
- **Daily token trend** — line chart
- **Token distribution by model** — donut chart
- **Per-profile breakdown** — table with input/output tokens, cost, session count

## How It Works

1. **Extract** — reads every `<profile>/state.db` SQLite database under the profiles directory
2. **Normalize** — strips provider routing prefixes (`umans-`, `custom:`, `opencode-go/`) from model names; maps `custom:api.code.umans.ai` → `umans`
3. **Aggregate** — groups by provider, model, day, and profile
4. **Render** — generates a standalone HTML file with inline CSS and Chart.js from CDN

No server, no database, no dependencies beyond Python 3.11+.

## CLI Options

```
--profiles-dir DIR    Directory containing <profile>/state.db (default: $HERMES_PROFILES_DIR or ./profiles)
--output PATH         Output HTML path (default: token-usage.html)
--month YYYY-MM       Filter to a specific month (default: current month)
--zai-cost FLOAT      ZAI subscription monthly cost in USD (default: 0)
```

## Testing

```bash
pip install -e ".[dev]"
pytest
```

## License

MIT
