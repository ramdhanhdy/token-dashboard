"""Tests for token_dashboard.aggregate — written test-first (TDD)."""
import pytest

from token_dashboard.aggregate import by_provider, by_model, by_profile, by_day, summary


# Shared fixtures -----------------------------------------------------------

def _rec(**over):
    """A single record with sensible defaults; override any field via kwargs."""
    base = {
        "profile": "coder",
        "provider": "zai",
        "model": "glm-5.2",
        "input_tokens": 100,
        "output_tokens": 20,
        "estimated_cost_usd": 0.01,
        "started_at": 1782604800.0,  # 2026-06-28 00:00 UTC
    }
    base.update(over)
    return base


# -- by_provider -------------------------------------------------------------

def test_by_provider_groups_and_sums():
    records = [
        _rec(provider="zai", input_tokens=100, output_tokens=20, estimated_cost_usd=0.01),
        _rec(provider="zai", input_tokens=50, output_tokens=10, estimated_cost_usd=0.02),
        _rec(provider="umans", input_tokens=200, output_tokens=40, estimated_cost_usd=0.05),
    ]
    result = by_provider(records)
    assert result["zai"] == {
        "total_in": 150, "total_out": 30, "total_cost": 0.03, "session_count": 2,
    }
    assert result["umans"] == {
        "total_in": 200, "total_out": 40, "total_cost": 0.05, "session_count": 1,
    }


def test_by_provider_skips_none_cost_in_sum():
    records = [
        _rec(provider="zai", input_tokens=100, estimated_cost_usd=0.01),
        _rec(provider="zai", input_tokens=50, estimated_cost_usd=None),
    ]
    result = by_provider(records)
    # None cost skipped in sum, but session still counted
    assert result["zai"]["total_cost"] == 0.01
    assert result["zai"]["session_count"] == 2
    assert result["zai"]["total_in"] == 150


# -- by_model ----------------------------------------------------------------

def test_by_model_groups_by_normalized_model_name():
    records = [
        _rec(model="glm-5.2", input_tokens=100, output_tokens=20, estimated_cost_usd=0.01),
        _rec(model="glm-5.2", input_tokens=50, output_tokens=10, estimated_cost_usd=0.02),
        _rec(model="minimax-m3", input_tokens=200, output_tokens=40, estimated_cost_usd=0.05),
    ]
    result = by_model(records)
    assert result["glm-5.2"] == {
        "total_in": 150, "total_out": 30, "total_cost": 0.03, "session_count": 2,
    }
    assert result["minimax-m3"] == {
        "total_in": 200, "total_out": 40, "total_cost": 0.05, "session_count": 1,
    }


def test_by_model_none_cost_excluded_from_sum():
    records = [
        _rec(model="glm-5.2", estimated_cost_usd=None),
        _rec(model="glm-5.2", estimated_cost_usd=0.04),
    ]
    result = by_model(records)
    assert result["glm-5.2"]["total_cost"] == 0.04
    assert result["glm-5.2"]["session_count"] == 2


# -- by_profile --------------------------------------------------------------

def test_by_profile_groups_by_profile_name():
    records = [
        _rec(profile="coder", input_tokens=100, output_tokens=20, estimated_cost_usd=0.01),
        _rec(profile="coder", input_tokens=50, output_tokens=10, estimated_cost_usd=None),
        _rec(profile="judge", input_tokens=200, output_tokens=40, estimated_cost_usd=0.05),
    ]
    result = by_profile(records)
    assert result["coder"] == {
        "total_in": 150, "total_out": 30, "total_cost": 0.01, "session_count": 2,
    }
    assert result["judge"] == {
        "total_in": 200, "total_out": 40, "total_cost": 0.05, "session_count": 1,
    }


# -- by_day ------------------------------------------------------------------

def test_by_day_groups_by_date_string_from_epoch():
    # 1782604800.0 = 2026-06-28 00:00 UTC ; 1782518400.0 = 2026-06-27 00:00 UTC
    records = [
        _rec(started_at=1782604800.0, input_tokens=100, output_tokens=20, estimated_cost_usd=0.01),
        _rec(started_at=1782604800.0, input_tokens=50, output_tokens=10, estimated_cost_usd=0.02),
        _rec(started_at=1782518400.0, input_tokens=200, output_tokens=40, estimated_cost_usd=0.05),
    ]
    result = by_day(records)
    assert set(result.keys()) == {"2026-06-28", "2026-06-27"}
    assert result["2026-06-28"] == {
        "total_in": 150, "total_out": 30, "total_cost": 0.03,
    }
    assert result["2026-06-27"] == {
        "total_in": 200, "total_out": 40, "total_cost": 0.05,
    }


def test_by_day_skips_none_cost():
    records = [
        _rec(started_at=1782604800.0, estimated_cost_usd=None),
        _rec(started_at=1782604800.0, estimated_cost_usd=0.04),
    ]
    result = by_day(records)
    assert result["2026-06-28"]["total_cost"] == 0.04


# -- summary -----------------------------------------------------------------

def test_summary_grand_totals_and_date_range():
    records = [
        _rec(started_at=1782518400.0, input_tokens=100, output_tokens=20, estimated_cost_usd=0.01),  # 06-27
        _rec(started_at=1782604800.0, input_tokens=50, output_tokens=10, estimated_cost_usd=None),   # 06-28
        _rec(started_at=1782604800.0, input_tokens=200, output_tokens=40, estimated_cost_usd=0.05),   # 06-28
    ]
    result = summary(records)
    assert result["total_tokens_in"] == 350
    assert result["total_tokens_out"] == 70
    assert result["total_cost"] == pytest.approx(0.06)
    assert result["session_count"] == 3
    assert result["cost_coverage_pct"] == pytest.approx(100 * 2 / 3, abs=0.01)
    assert result["date_range"] == ("2026-06-27", "2026-06-28")


def test_summary_empty_records():
    result = summary([])
    assert result["session_count"] == 0
    assert result["total_cost"] == 0.0
    assert result["cost_coverage_pct"] == 0.0
    assert result["date_range"] == (None, None)


def test_summary_all_none_costs_zero_coverage():
    records = [
        _rec(estimated_cost_usd=None),
        _rec(estimated_cost_usd=None),
    ]
    result = summary(records)
    assert result["total_cost"] == 0.0
    assert result["cost_coverage_pct"] == 0.0
    assert result["session_count"] == 2
