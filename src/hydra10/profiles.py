from __future__ import annotations

import copy
import tomllib
from pathlib import Path

import tomli_w

from hydra10.config import CONFIG_PATH

DEFAULT_CONFIG = {
    "audio": {
        "monitor": "auto",
        "sensitivity": 1.0,
        "smoothing": 0.75,
    },
    "effects": {
        "spectrum": {
            "type": "spectrum_beat",
            "palette": "catppuccin",
            "beat_gain": 0.65,
            "ambient": 0.03,
        },
        "rainbow": {
            "type": "rainbow",
            "speed": 1.0,
        },
    },
}


def load_config(path: Path = CONFIG_PATH) -> dict:
    if not path.exists():
        return copy.deepcopy(DEFAULT_CONFIG)
    with path.open("rb") as handle:
        data = tomllib.load(handle)
    merged = copy.deepcopy(DEFAULT_CONFIG)
    for section, values in data.items():
        if isinstance(values, dict) and isinstance(merged.get(section), dict):
            merged[section].update(values)
        else:
            merged[section] = values
    return merged


def save_config(config: dict, path: Path = CONFIG_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(tomli_w.dumps(config))
