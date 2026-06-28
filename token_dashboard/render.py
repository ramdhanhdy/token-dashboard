"""HTML rendering module for the token dashboard.

Turns aggregated session data into a standalone, self-contained, dark-themed
dashboard HTML file. Uses only Python stdlib (string templates / f-strings);
Chart.js is loaded from CDN at view time.
"""
from __future__ import annotations

import datetime as _dt
import json as _json


# Color palette per provider (cycled when a chart needs N colors).
_PROVIDER_COLORS = ["#58a6ff", "#f78166", "#3fb950", "#bc8cff", "#ffa657"]

def _fmt_int(n: int) -> str:
    """Format an integer with thousands separators: 1234567 -> '1,234,567'."""
    return f"{int(n):,}"


def _fmt_cost(value: float) -> str:
    """Format a cost with $ prefix and 2 decimals: 12.3 -> '$12.30'."""
    return f"${float(value):.2f}"


_CSS = """
* { box-sizing: border-box; margin: 0; padding: 0; }
body {
    background: #0d1117;
    color: #c9d1d9;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif;
    padding: 32px;
    line-height: 1.6;
}
.header {
    background: linear-gradient(135deg, #161b22 0%, #0d1117 100%);
    padding: 32px;
    border-radius: 12px;
    border: 1px solid #30363d;
    margin-bottom: 32px;
}
.header h1 { color: #f0f6fc; font-size: 1.75rem; font-weight: 600; }
.header .timestamp { color: #8b949e; font-size: 0.875rem; margin-top: 4px; }
.header .total-cost { color: #58a6ff; font-size: 2.5rem; font-weight: 700; margin-top: 12px; }
.header .total-cost-label { color: #8b949e; font-size: 0.875rem; }
.grid {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 24px;
}
.card {
    border: 1px solid #30363d;
    border-radius: 12px;
    padding: 24px;
    background: #161b22;
    box-shadow: 0 2px 8px rgba(0,0,0,0.3);
    margin-bottom: 24px;
}
.card h2 { color: #f0f6fc; font-size: 1.1rem; font-weight: 600; margin-bottom: 16px; }
.card.full-width { grid-column: 1 / -1; }
.sub-pill {
    display: flex; justify-content: space-between; align-items: center;
    border: 1px solid #30363d;
    border-radius: 999px;
    padding: 8px 16px;
    margin-bottom: 8px;
}
.sub-pill:last-of-type { margin-bottom: 0; }
.sub-total {
    display: flex; justify-content: space-between; align-items: center;
    margin-top: 12px; padding-top: 12px;
    border-top: 1px solid #30363d;
    font-weight: 600;
}
.chart-container { position: relative; height: 280px; }
.table-wrapper { overflow-x: auto; }
table { width: 100%; border-collapse: collapse; }
th, td { text-align: left; padding: 10px 8px; border-bottom: 1px solid #21262d; }
th {
    color: #8b949e;
    font-size: 0.75rem;
    font-weight: 600;
    text-transform: uppercase;
    letter-spacing: 0.05em;
    background: #21262d;
}
td { color: #c9d1d9; }
tbody tr:nth-child(odd) { background: #161b22; }
tbody tr:nth-child(even) { background: #1c2331; }
tbody tr:hover { background: #1f2937; }
.num {
    font-family: "SF Mono", "Monaco", "Inconsolata", "Roboto Mono", monospace;
    text-align: right;
}
@media (max-width: 768px) {
    .grid { grid-template-columns: 1fr; }
    body { padding: 16px; }
    .header { padding: 20px; }
}
"""


def _section_subscriptions(subscriptions: list[dict]) -> str:
    """Render the subscription cost section as a full-width card."""
    rows = "\n".join(
        f'<div class="sub-pill"><span>{_esc(s["name"])}</span>'
        f'<span class="num">{_fmt_cost(s["cost"])}</span></div>'
        for s in subscriptions
    )
    monthly_total = sum(float(s["cost"]) for s in subscriptions)
    return (
        '<div class="card full-width">'
        "<h2>Monthly Subscriptions</h2>"
        f"{rows}"
        f'<div class="sub-total"><span>Monthly Total</span>'
        f'<span class="num">{_fmt_cost(monthly_total)}</span></div>'
        "</div>"
    )


def _esc(text: str) -> str:
    """Escape HTML-special characters in text."""
    return (
        str(text)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def _section_provider_chart(provider_data: dict) -> str:
    """Render the provider bar chart card (canvas + Chart.js init script)."""
    labels = list(provider_data.keys())
    values = [provider_data[k]["total_in"] for k in labels]
    colors = [_PROVIDER_COLORS[i % len(_PROVIDER_COLORS)] for i in range(len(labels))]
    config = {
        "type": "bar",
        "data": {
            "labels": labels,
            "datasets": [{
                "label": "Input Tokens",
                "data": values,
                "backgroundColor": colors,
                "borderWidth": 0,
                "borderRadius": 8,
            }],
        },
        "options": {
            "responsive": True,
            "maintainAspectRatio": False,
            "plugins": {"legend": {"labels": {"color": "#c9d1d9"}}},
            "scales": {
                "x": {"ticks": {"color": "#c9d1d9"}, "grid": {"color": "#21262d"}},
                "y": {"ticks": {"color": "#c9d1d9"}, "grid": {"color": "#21262d"}},
            },
        },
    }
    config_js = _json.dumps(config)
    return (
        '<div class="card">'
        "<h2>Tokens by Provider</h2>"
        '<div class="chart-container"><canvas id="chart-provider"></canvas></div>'
        '<script>(function(){'
        'new Chart(document.getElementById("chart-provider"),'
        f'{config_js});'
        "})();</script>"
        "</div>"
    )


def _section_day_chart(day_data: dict) -> str:
    """Render the daily token trend line chart card.

    ``day_data`` comes from ``aggregate.by_day`` (no session_count key).
    Each day's plotted value is total_in + total_out.
    """
    dates = sorted(day_data.keys())
    totals = [day_data[d]["total_in"] + day_data[d]["total_out"] for d in dates]
    config = {
        "type": "line",
        "data": {
            "labels": dates,
            "datasets": [{
                "label": "Total Tokens",
                "data": totals,
                "borderColor": "#58a6ff",
                "backgroundColor": "rgba(88,166,255,0.15)",
                "fill": True,
                "tension": 0.3,
                "pointBackgroundColor": "#58a6ff",
            }],
        },
        "options": {
            "responsive": True,
            "maintainAspectRatio": False,
            "plugins": {"legend": {"labels": {"color": "#c9d1d9"}}},
            "scales": {
                "x": {"ticks": {"color": "#c9d1d9"}, "grid": {"color": "#21262d"}},
                "y": {"ticks": {"color": "#c9d1d9"}, "grid": {"color": "#21262d"}},
            },
        },
    }
    config_js = _json.dumps(config)
    return (
        '<div class="card">'
        "<h2>Daily Token Trend</h2>"
        '<div class="chart-container"><canvas id="chart-day"></canvas></div>'
        '<script>(function(){'
        'new Chart(document.getElementById("chart-day"),'
        f'{config_js});'
        "})();</script>"
        "</div>"
    )


def _section_model_chart(model_data: dict) -> str:
    """Render the token distribution by model as a donut (doughnut) chart."""
    labels = list(model_data.keys())
    values = [model_data[k]["total_in"] for k in labels]
    colors = [_PROVIDER_COLORS[i % len(_PROVIDER_COLORS)] for i in range(len(labels))]
    config = {
        "type": "doughnut",
        "data": {
            "labels": labels,
            "datasets": [{
                "data": values,
                "backgroundColor": colors,
                "borderWidth": 0,
            }],
        },
        "options": {
            "responsive": True,
            "maintainAspectRatio": False,
            "cutout": "65%",
            "plugins": {"legend": {"labels": {"color": "#c9d1d9"}}},
        },
    }
    config_js = _json.dumps(config)
    return (
        '<div class="card">'
        "<h2>Token Distribution by Model</h2>"
        '<div class="chart-container"><canvas id="chart-model"></canvas></div>'
        '<script>(function(){'
        'new Chart(document.getElementById("chart-model"),'
        f'{config_js});'
        "})();</script>"
        "</div>"
    )


def _section_profile_table(profile_data: dict) -> str:
    """Render the per-profile breakdown table as a full-width card.

    ``profile_data`` is the output of ``aggregate.by_profile``. The T2 spec for
    ``by_profile`` groups by name only (no provider/model), so those columns
    fall back to "-" unless the dict carries those keys (e.g. enriched upstream).
    """
    header = (
        "<tr>"
        "<th>Profile</th><th>Provider</th><th>Model</th>"
        "<th>Input Tokens</th><th>Output Tokens</th>"
        "<th>Est. Cost</th><th>Sessions</th>"
        "</tr>"
    )
    rows = []
    for name in sorted(profile_data.keys()):
        d = profile_data[name]
        provider = _esc(d.get("provider", "-"))
        model = _esc(d.get("model", "-"))
        rows.append(
            "<tr>"
            f"<td>{_esc(name)}</td>"
            f"<td>{provider}</td>"
            f"<td>{model}</td>"
            f'<td class="num">{_fmt_int(d["total_in"])}</td>'
            f'<td class="num">{_fmt_int(d["total_out"])}</td>'
            f'<td class="num">{_fmt_cost(d["total_cost"])}</td>'
            f'<td class="num">{d["session_count"]}</td>'
            "</tr>"
        )
    body = "".join(rows) if rows else ""
    return (
        '<div class="card full-width">'
        "<h2>Per-Profile Breakdown</h2>"
        '<div class="table-wrapper">'
        "<table>"
        f"<thead>{header}</thead>"
        f"<tbody>{body}</tbody>"
        "</table>"
        "</div>"
        "</div>"
    )


def render_html(aggregates: dict, subscriptions: list[dict], output_path: str) -> str:
    """Render ``aggregates`` + ``subscriptions`` to a standalone HTML dashboard.

    Writes the full HTML document to ``output_path`` and returns that path.
    """
    timestamp = _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    total_cost = _fmt_cost(aggregates["summary"]["total_cost"])
    sections = [
        _section_subscriptions(subscriptions),
        _section_provider_chart(aggregates["provider"]),
        _section_day_chart(aggregates["day"]),
        _section_model_chart(aggregates["model"]),
        _section_profile_table(aggregates["profile"]),
    ]
    grid_inner = "\n".join(sections)
    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Token Usage Dashboard</title>
<style>{_CSS}</style>
</head>
<body>
<div class="header">
    <h1>Token Usage Dashboard</h1>
    <div class="timestamp">Generated {timestamp}</div>
    <div class="total-cost-label">Total Estimated Cost</div>
    <div class="total-cost num">{total_cost}</div>
</div>
<div class="grid">
{grid_inner}
</div>
<script src="https://cdn.jsdelivr.net/npm/chart.js@4"></script>
</body>
</html>"""
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(html)
    return output_path
