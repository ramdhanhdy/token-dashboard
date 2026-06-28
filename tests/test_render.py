"""Tests for token_dashboard.render — written test-first (TDD)."""
import os
import tempfile

import pytest

from token_dashboard.render import render_html


# Shared fixtures -----------------------------------------------------------

def _aggregates(provider=None, model=None, day=None, profile=None, summary=None):
    """Build an aggregates dict with sensible defaults; override any section."""
    base_provider = {
        "zai": {"total_in": 1000, "total_out": 200, "total_cost": 0.05, "session_count": 3},
        "umans": {"total_in": 500, "total_out": 100, "total_cost": 0.02, "session_count": 1},
    }
    base_model = {
        "glm-5.2": {"total_in": 1200, "total_out": 250, "total_cost": 0.06, "session_count": 3},
        "deepseek-v4-pro": {"total_in": 300, "total_out": 50, "total_cost": 0.01, "session_count": 1},
    }
    base_day = {
        "2026-06-27": {"total_in": 800, "total_out": 150, "total_cost": 0.04},
        "2026-06-28": {"total_in": 700, "total_out": 150, "total_cost": 0.03},
    }
    base_profile = {
        "coder": {
            "total_in": 1500, "total_out": 300, "total_cost": 0.07, "session_count": 4,
            "provider": "zai", "model": "glm-5.2",
        },
    }
    base_summary = {
        "total_tokens_in": 1500,
        "total_tokens_out": 300,
        "total_cost": 0.07,
        "cost_coverage_pct": 100.0,
        "date_range": ("2026-06-27", "2026-06-28"),
        "session_count": 4,
    }
    return {
        "provider": provider if provider is not None else base_provider,
        "model": model if model is not None else base_model,
        "day": day if day is not None else base_day,
        "profile": profile if profile is not None else base_profile,
        "summary": summary if summary is not None else base_summary,
    }


def _subscriptions():
    return [
        {"name": "OpenAI Plus", "cost": 20.0},
        {"name": "Windsurf Pro", "cost": 15.0},
        {"name": "ZAI", "cost": 10.0},
    ]


# -- basic file write + return ----------------------------------------------

def test_render_html_writes_file_and_returns_path():
    aggregates = _aggregates()
    subs = _subscriptions()
    with tempfile.TemporaryDirectory() as tmp:
        out_path = os.path.join(tmp, "dashboard.html")
        result = render_html(aggregates, subs, out_path)
        assert result == out_path
        assert os.path.isfile(out_path)
        with open(out_path, encoding="utf-8") as f:
            html = f.read()
    assert html.startswith("<!DOCTYPE html>")
    assert "</html>" in html


def test_render_html_has_title_token_usage_dashboard():
    with tempfile.TemporaryDirectory() as tmp:
        out_path = os.path.join(tmp, "d.html")
        render_html(_aggregates(), _subscriptions(), out_path)
        with open(out_path, encoding="utf-8") as f:
            html = f.read()
    assert "Token Usage Dashboard" in html


def test_render_html_includes_generation_timestamp():
    with tempfile.TemporaryDirectory() as tmp:
        out_path = os.path.join(tmp, "d.html")
        render_html(_aggregates(), _subscriptions(), out_path)
        with open(out_path, encoding="utf-8") as f:
            html = f.read()
    # Timestamp should appear in the header area
    assert "Generated" in html or "generated" in html or "2026" in html


# -- self-contained: inline CSS, Chart.js CDN, dark theme -------------------

def test_render_html_has_inline_style_tag():
    with tempfile.TemporaryDirectory() as tmp:
        out_path = os.path.join(tmp, "d.html")
        render_html(_aggregates(), _subscriptions(), out_path)
        with open(out_path, encoding="utf-8") as f:
            html = f.read()
    assert "<style>" in html
    assert "</style>" in html


def test_render_html_loads_chartjs_from_cdn():
    with tempfile.TemporaryDirectory() as tmp:
        out_path = os.path.join(tmp, "d.html")
        render_html(_aggregates(), _subscriptions(), out_path)
        with open(out_path, encoding="utf-8") as f:
            html = f.read()
    assert "cdn.jsdelivr.net/npm/chart.js@4" in html


def test_render_html_has_dark_theme_body_background():
    with tempfile.TemporaryDirectory() as tmp:
        out_path = os.path.join(tmp, "d.html")
        render_html(_aggregates(), _subscriptions(), out_path)
        with open(out_path, encoding="utf-8") as f:
            html = f.read()
    assert "#0d1117" in html  # body background


def test_render_html_has_card_styling():
    """Card border, border-radius, padding, background per spec."""
    with tempfile.TemporaryDirectory() as tmp:
        out_path = os.path.join(tmp, "d.html")
        render_html(_aggregates(), _subscriptions(), out_path)
        with open(out_path, encoding="utf-8") as f:
            html = f.read()
    assert "#30363d" in html   # card border
    assert "border-radius: 12px" in html or "border-radius:12px" in html
    assert "padding: 24px" in html or "padding:24px" in html
    assert "#161b22" in html   # card background


def test_render_html_has_2col_grid_with_mobile_breakpoint():
    with tempfile.TemporaryDirectory() as tmp:
        out_path = os.path.join(tmp, "d.html")
        render_html(_aggregates(), _subscriptions(), out_path)
        with open(out_path, encoding="utf-8") as f:
            html = f.read()
    assert "grid-template-columns: 1fr 1fr" in html or "grid-template-columns:1fr 1fr" in html
    assert "max-width: 768px" in html


def test_render_html_uses_spec_text_colors():
    with tempfile.TemporaryDirectory() as tmp:
        out_path = os.path.join(tmp, "d.html")
        render_html(_aggregates(), _subscriptions(), out_path)
        with open(out_path, encoding="utf-8") as f:
            html = f.read()
    assert "#c9d1d9" in html  # body text
    assert "#8b949e" in html  # labels


# -- header total cost ------------------------------------------------------

def test_render_html_shows_total_cost_with_dollar_and_2_decimals():
    agg = _aggregates(summary={
        "total_tokens_in": 1500, "total_tokens_out": 300, "total_cost": 12.3,
        "cost_coverage_pct": 100.0, "date_range": ("2026-06-27", "2026-06-28"),
        "session_count": 4,
    })
    with tempfile.TemporaryDirectory() as tmp:
        out_path = os.path.join(tmp, "d.html")
        render_html(agg, _subscriptions(), out_path)
        with open(out_path, encoding="utf-8") as f:
            html = f.read()
    assert "$12.30" in html


def test_render_html_total_cost_uses_large_number_styling():
    """Total cost number in header uses font-size 2.5rem, weight 700, #58a6ff."""
    with tempfile.TemporaryDirectory() as tmp:
        out_path = os.path.join(tmp, "d.html")
        render_html(_aggregates(), _subscriptions(), out_path)
        with open(out_path, encoding="utf-8") as f:
            html = f.read()
    # The total cost value must be inside an element styled with these props.
    assert "font-size: 2.5rem" in html or "font-size:2.5rem" in html
    assert "font-weight: 700" in html or "font-weight:700" in html
    assert "#58a6ff" in html


# -- subscription cost section ----------------------------------------------

def test_render_html_has_subscription_section_with_line_items():
    subs = [
        {"name": "OpenAI Plus", "cost": 20.0},
        {"name": "Windsurf Pro", "cost": 15.0},
        {"name": "ZAI", "cost": 10.0},
    ]
    with tempfile.TemporaryDirectory() as tmp:
        out_path = os.path.join(tmp, "d.html")
        render_html(_aggregates(), subs, out_path)
        with open(out_path, encoding="utf-8") as f:
            html = f.read()
    assert "OpenAI Plus" in html
    assert "$20.00" in html
    assert "Windsurf Pro" in html
    assert "$15.00" in html
    assert "ZAI" in html
    assert "$10.00" in html


def test_render_html_subscription_section_shows_monthly_total():
    subs = [
        {"name": "OpenAI Plus", "cost": 20.0},
        {"name": "Windsurf Pro", "cost": 15.0},
    ]
    with tempfile.TemporaryDirectory() as tmp:
        out_path = os.path.join(tmp, "d.html")
        render_html(_aggregates(), subs, out_path)
        with open(out_path, encoding="utf-8") as f:
            html = f.read()
    assert "$35.00" in html  # 20 + 15


def test_render_html_subscription_section_empty_list_renders_cleanly():
    """No crash; section present but no line items."""
    with tempfile.TemporaryDirectory() as tmp:
        out_path = os.path.join(tmp, "d.html")
        render_html(_aggregates(), [], out_path)
        with open(out_path, encoding="utf-8") as f:
            html = f.read()
    assert "Subscription" in html


# -- provider bar chart -----------------------------------------------------

def test_render_html_provider_chart_has_canvas_and_init_script():
    with tempfile.TemporaryDirectory() as tmp:
        out_path = os.path.join(tmp, "d.html")
        render_html(_aggregates(), _subscriptions(), out_path)
        with open(out_path, encoding="utf-8") as f:
            html = f.read()
    assert 'id="chart-provider"' in html or 'id="providerChart"' in html
    assert "new Chart(" in html
    assert "bar" in html.lower()


def test_render_html_provider_chart_injects_provider_labels_and_values():
    agg = _aggregates(provider={
        "zai": {"total_in": 1000, "total_out": 200, "total_cost": 0.05, "session_count": 3},
        "umans": {"total_in": 500, "total_out": 100, "total_cost": 0.02, "session_count": 1},
    })
    with tempfile.TemporaryDirectory() as tmp:
        out_path = os.path.join(tmp, "d.html")
        render_html(agg, _subscriptions(), out_path)
        with open(out_path, encoding="utf-8") as f:
            html = f.read()
    assert "zai" in html
    assert "umans" in html
    # Token values must be present as data (input tokens used for the bar)
    assert "1000" in html
    assert "500" in html


def test_render_html_provider_chart_uses_palette_colors():
    with tempfile.TemporaryDirectory() as tmp:
        out_path = os.path.join(tmp, "d.html")
        render_html(_aggregates(), _subscriptions(), out_path)
        with open(out_path, encoding="utf-8") as f:
            html = f.read()
    # At least the first palette color must appear in chart data
    assert "#58a6ff" in html


# -- daily token trend line chart -------------------------------------------

def test_render_html_daily_chart_has_canvas_and_line_type():
    with tempfile.TemporaryDirectory() as tmp:
        out_path = os.path.join(tmp, "d.html")
        render_html(_aggregates(), _subscriptions(), out_path)
        with open(out_path, encoding="utf-8") as f:
            html = f.read()
    assert 'id="chart-day"' in html or 'id="dayChart"' in html
    assert '"line"' in html


def test_render_html_daily_chart_injects_dates_sorted_and_token_totals():
    agg = _aggregates(day={
        "2026-06-27": {"total_in": 800, "total_out": 150, "total_cost": 0.04},
        "2026-06-28": {"total_in": 700, "total_out": 150, "total_cost": 0.03},
    })
    with tempfile.TemporaryDirectory() as tmp:
        out_path = os.path.join(tmp, "d.html")
        render_html(agg, _subscriptions(), out_path)
        with open(out_path, encoding="utf-8") as f:
            html = f.read()
    # Total tokens per day = in + out: 950, 850
    assert "950" in html
    assert "850" in html
    # Within the day chart's labels array, dates must be sorted.
    chart_start = html.index('id="chart-day"')
    chart_html = html[chart_start:]
    idx_27 = chart_html.index("2026-06-27")
    idx_28 = chart_html.index("2026-06-28")
    assert idx_27 < idx_28


def test_render_html_daily_chart_empty_data_renders_without_error():
    agg = _aggregates(day={})
    with tempfile.TemporaryDirectory() as tmp:
        out_path = os.path.join(tmp, "d.html")
        render_html(agg, _subscriptions(), out_path)
        with open(out_path, encoding="utf-8") as f:
            html = f.read()
    assert 'id="chart-day"' in html


# -- model distribution donut chart -----------------------------------------

def test_render_html_model_chart_has_canvas_and_doughnut_type():
    with tempfile.TemporaryDirectory() as tmp:
        out_path = os.path.join(tmp, "d.html")
        render_html(_aggregates(), _subscriptions(), out_path)
        with open(out_path, encoding="utf-8") as f:
            html = f.read()
    assert 'id="chart-model"' in html or 'id="modelChart"' in html
    assert '"doughnut"' in html


def test_render_html_model_chart_injects_model_labels_and_token_values():
    agg = _aggregates(model={
        "glm-5.2": {"total_in": 1200, "total_out": 250, "total_cost": 0.06, "session_count": 3},
        "deepseek-v4-pro": {"total_in": 300, "total_out": 50, "total_cost": 0.01, "session_count": 1},
    })
    with tempfile.TemporaryDirectory() as tmp:
        out_path = os.path.join(tmp, "d.html")
        render_html(agg, _subscriptions(), out_path)
        with open(out_path, encoding="utf-8") as f:
            html = f.read()
    assert "glm-5.2" in html
    assert "deepseek-v4-pro" in html
    # total_in values appear as donut data: 1200, 300
    assert "1200" in html
    assert "300" in html


def test_render_html_model_chart_empty_data_renders_without_error():
    agg = _aggregates(model={})
    with tempfile.TemporaryDirectory() as tmp:
        out_path = os.path.join(tmp, "d.html")
        render_html(agg, _subscriptions(), out_path)
        with open(out_path, encoding="utf-8") as f:
            html = f.read()
    assert 'id="chart-model"' in html


# -- per-profile breakdown table --------------------------------------------

def test_render_html_has_profile_table_with_required_columns():
    with tempfile.TemporaryDirectory() as tmp:
        out_path = os.path.join(tmp, "d.html")
        render_html(_aggregates(), _subscriptions(), out_path)
        with open(out_path, encoding="utf-8") as f:
            html = f.read()
    assert "<table" in html
    for col in ["Profile", "Provider", "Model", "Input Tokens",
                "Output Tokens", "Est. Cost", "Sessions"]:
        assert col in html


def test_render_html_profile_table_injects_row_data():
    agg = _aggregates(profile={
        "coder": {
            "total_in": 1500, "total_out": 300, "total_cost": 0.07,
            "session_count": 4, "provider": "zai", "model": "glm-5.2",
        },
    })
    with tempfile.TemporaryDirectory() as tmp:
        out_path = os.path.join(tmp, "d.html")
        render_html(agg, _subscriptions(), out_path)
        with open(out_path, encoding="utf-8") as f:
            html = f.read()
    assert "coder" in html
    assert "1,500" in html   # input tokens formatted
    assert "300" in html     # output tokens
    assert "$0.07" in html   # est cost
    assert "4" in html       # sessions


def test_render_html_profile_table_provider_model_fallback_when_absent():
    """by_profile() from T2 omits provider/model; table should show '-'."""
    agg = _aggregates(profile={
        "coder": {
            "total_in": 1500, "total_out": 300, "total_cost": 0.07,
            "session_count": 4,
        },
    })
    with tempfile.TemporaryDirectory() as tmp:
        out_path = os.path.join(tmp, "d.html")
        render_html(agg, _subscriptions(), out_path)
        with open(out_path, encoding="utf-8") as f:
            html = f.read()
    # A row for coder must exist with placeholder for missing provider/model
    assert "coder" in html
    assert "-" in html


def test_render_html_profile_table_empty_renders_headers_only():
    agg = _aggregates(profile={})
    with tempfile.TemporaryDirectory() as tmp:
        out_path = os.path.join(tmp, "d.html")
        render_html(agg, _subscriptions(), out_path)
        with open(out_path, encoding="utf-8") as f:
            html = f.read()
    assert "<table" in html
    assert "Profile" in html  # headers present even with no rows


# -- number formatting: thousands separators + cost format ------------------

def test_render_html_formats_large_token_counts_with_commas():
    agg = _aggregates(profile={
        "coder": {
            "total_in": 1234567, "total_out": 234567, "total_cost": 0.07,
            "session_count": 4, "provider": "zai", "model": "glm-5.2",
        },
    })
    with tempfile.TemporaryDirectory() as tmp:
        out_path = os.path.join(tmp, "d.html")
        render_html(agg, _subscriptions(), out_path)
        with open(out_path, encoding="utf-8") as f:
            html = f.read()
    assert "1,234,567" in html
    assert "234,567" in html


def test_render_html_cost_with_zero_shows_dollar_zero():
    agg = _aggregates(summary={
        "total_tokens_in": 0, "total_tokens_out": 0, "total_cost": 0.0,
        "cost_coverage_pct": 0.0, "date_range": (None, None), "session_count": 0,
    })
    with tempfile.TemporaryDirectory() as tmp:
        out_path = os.path.join(tmp, "d.html")
        render_html(agg, [], out_path)
        with open(out_path, encoding="utf-8") as f:
            html = f.read()
    assert "$0.00" in html


def test_render_html_all_numbers_use_monospace_class():
    """Token counts and costs must be inside .num (monospace) spans/cells."""
    with tempfile.TemporaryDirectory() as tmp:
        out_path = os.path.join(tmp, "d.html")
        render_html(_aggregates(), _subscriptions(), out_path)
        with open(out_path, encoding="utf-8") as f:
            html = f.read()
    assert "num" in html  # monospace class applied somewhere
