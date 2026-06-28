"""Tests for token_dashboard.extract — written test-first (TDD)."""
import os
import sqlite3
import tempfile

import pytest

from token_dashboard.extract import normalize_provider, normalize_model, extract_all


# -- normalize_provider -------------------------------------------------------

@pytest.mark.parametrize("raw,expected", [
    ("custom", "umans"),
    ("custom:api.code.umans.ai", "umans"),
    ("zai", "zai"),
    ("opencode-go", "opencode-go"),
    ("deepseek", "deepseek"),
    ("minimax", "minimax"),
    ("xiaomi", "xiaomi"),
])
def test_normalize_provider_maps_to_clean_names(raw, expected):
    assert normalize_provider(raw) == expected


def test_normalize_provider_lowercases_and_strips_whitespace():
    assert normalize_provider("  ZAI ") == "zai"
    assert normalize_provider("Custom") == "umans"


def test_normalize_provider_none_returns_unknown():
    assert normalize_provider(None) == "unknown"


def test_normalize_provider_unknown_passthrough():
    assert normalize_provider("some-new-provider") == "some-new-provider"


# -- normalize_model ----------------------------------------------------------

@pytest.mark.parametrize("raw,expected", [
    ("umans-glm-5.2", "glm-5.2"),
    ("custom:glm-5.2", "glm-5.2"),
    ("opencode-go/glm-5.2", "glm-5.2"),
    ("deepseek-v4-pro", "deepseek-v4-pro"),
    ("glm-5.2", "glm-5.2"),
    ("minimax-m3", "minimax-m3"),
    ("xiaomi-mimo-v2.5-pro", "xiaomi-mimo-v2.5-pro"),
])
def test_normalize_model_strips_provider_prefixes(raw, expected):
    assert normalize_model(raw) == expected


def test_normalize_model_none_returns_unknown():
    assert normalize_model(None) == "unknown"


# -- extract_all --------------------------------------------------------------

def _make_db(path, schema_cols, rows):
    """Create a sessions table with given columns and rows."""
    conn = sqlite3.connect(path)
    conn.execute(f"CREATE TABLE sessions ({', '.join(schema_cols)})")
    if rows:
        placeholders = ", ".join("?" * len(rows[0]))
        conn.executemany(f"INSERT INTO sessions VALUES ({placeholders})", rows)
    conn.commit()
    conn.close()


@pytest.fixture
def profiles_root():
    """Create a temp profiles dir with several profile/<state.db> structures."""
    with tempfile.TemporaryDirectory() as d:
        # Profile "alpha": full schema, real-ish data, billing_provider present.
        alpha = os.path.join(d, "alpha")
        os.makedirs(alpha)
        _make_db(
            os.path.join(alpha, "state.db"),
            [
                "id TEXT", "model TEXT", "provider TEXT",
                "billing_provider TEXT", "billing_base_url TEXT",
                "input_tokens INTEGER", "output_tokens INTEGER",
                "estimated_cost_usd REAL", "started_at REAL", "ended_at REAL",
            ],
            [
                ("s1", "umans-glm-5.2", "custom", "custom", "https://api.code.umans.ai/v1",
                 100, 20, 0.001, 1000.0, None),
                ("s2", "glm-5.2", "zai", "zai", "https://api.z.ai/api/coding/paas/v4",
                 200, 40, None, 2000.0, None),
            ],
        )
        # Profile "beta": missing token columns -> should be skipped.
        beta = os.path.join(d, "beta")
        os.makedirs(beta)
        _make_db(
            os.path.join(beta, "state.db"),
            ["id TEXT", "model TEXT"],
            [("s3", "glm-5.2")],
        )
        # Profile "gamma": NULL tokens + NULL cost -> handled as zeros.
        gamma = os.path.join(d, "gamma")
        os.makedirs(gamma)
        _make_db(
            os.path.join(gamma, "state.db"),
            [
                "id TEXT", "model TEXT", "billing_provider TEXT",
                "input_tokens INTEGER", "output_tokens INTEGER",
                "estimated_cost_usd REAL", "started_at REAL",
            ],
            [
                ("s4", "deepseek-v4-pro", "deepseek", None, None, None, 3000.0),
            ],
        )
        yield d


def test_extract_all_returns_normalized_records(profiles_root):
    data = extract_all(profiles_root)
    # beta is skipped (missing required cols); alpha has 2, gamma has 1
    assert len(data) == 3
    # All records have the expected keys
    expected_keys = {
        "profile", "provider", "model", "input_tokens",
        "output_tokens", "estimated_cost_usd", "started_at",
    }
    for rec in data:
        assert set(rec.keys()) == expected_keys
    # Find the umans record
    umans = next(r for r in data if r["profile"] == "alpha" and r["model"] == "glm-5.2" and r["provider"] == "umans")
    assert umans["input_tokens"] == 100
    assert umans["output_tokens"] == 20
    assert umans["estimated_cost_usd"] == 0.001


def test_extract_all_handles_null_tokens_and_cost_as_zero(profiles_root):
    data = extract_all(profiles_root)
    gamma = next(r for r in data if r["profile"] == "gamma")
    assert gamma["input_tokens"] == 0
    assert gamma["output_tokens"] == 0
    assert gamma["estimated_cost_usd"] == 0.0


def test_extract_all_skips_dbs_missing_required_columns(profiles_root):
    data = extract_all(profiles_root)
    profiles_seen = {r["profile"] for r in data}
    assert "beta" not in profiles_seen


def test_extract_all_empty_dir(tmp_path):
    assert extract_all(str(tmp_path)) == []


def test_extract_all_missing_dir_does_not_crash(tmp_path):
    bogus = str(tmp_path / "does_not_exist")
    assert extract_all(bogus) == []


def test_extract_all_uses_real_profiles():
    """Smoke test against the actual profiles directory.
    Should not crash and should return >=1 record (8 profiles with data exist).
    Skipped if HERMES_PROFILES_DIR env var is not set or directory doesn't exist.
    """
    import os
    profiles_dir = os.environ.get("HERMES_PROFILES_DIR")
    if not profiles_dir or not os.path.isdir(profiles_dir):
        pytest.skip("HERMES_PROFILES_DIR not set or directory does not exist")
    data = extract_all(profiles_dir)
    assert len(data) >= 1
    providers = {r["provider"] for r in data}
    # umans and deepseek both appear in real data
    assert "umans" in providers or "deepseek" in providers
