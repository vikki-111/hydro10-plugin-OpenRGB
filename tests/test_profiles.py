from copy import deepcopy

from hydra10.profiles import DEFAULT_CONFIG, load_config, save_config


def test_config_roundtrip(tmp_path):
    path = tmp_path / "config.toml"
    config = deepcopy(DEFAULT_CONFIG)
    config["audio"]["sensitivity"] = 1.7
    save_config(config, path)
    loaded = load_config(path)
    assert loaded["audio"]["sensitivity"] == 1.7
    assert loaded["effects"]["spectrum"]["type"] == "spectrum_beat"


def test_missing_config_returns_defaults(tmp_path):
    assert load_config(tmp_path / "missing.toml") == DEFAULT_CONFIG
