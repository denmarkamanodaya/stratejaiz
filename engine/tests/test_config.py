from pathlib import Path

import pytest

from stratejaiz.config import load_config


def test_defaults_point_at_sibling_data_repo_and_local_var():
    config = load_config({})

    assert config.data_dir == Path("../stl-hackathon-2026-grid-starter")
    assert config.var_dir == Path("./var")
    assert config.anthropic_api_key is None
    assert config.narrate_enabled is False


def test_env_values_override_defaults():
    config = load_config(
        {
            "STL_DATA_DIR": "/data",
            "VAR_DIR": "/out",
            "ANTHROPIC_API_KEY": "k",
            "NARRATE_ENABLED": "1",
        }
    )

    assert config.data_dir == Path("/data")
    assert config.var_dir == Path("/out")
    assert config.anthropic_api_key == "k"
    assert config.narrate_enabled is True


def test_rejects_a_malformed_boolean():
    with pytest.raises(ValueError, match="NARRATE_ENABLED"):
        load_config({"NARRATE_ENABLED": "maybe"})
