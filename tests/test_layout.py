from copy import deepcopy

import pytest

from tools.validate_layout import LayoutError, load_layout, validate_layout


def test_layout_is_valid():
    validate_layout(load_layout())


def test_known_keys_and_sparse_indices():
    keys = {key["id"]: key for key in load_layout()["keys"]}
    assert len(keys) == 68
    assert keys["esc"]["led"] == 1
    assert keys["space"]["led"] == 35
    assert keys["right"]["led"] == 95
    assert keys["fn"]["keyd"] is None
    assert keys["fn"]["evdev"] is None
    assert keys["fn"]["openrgb"] == "KEY_EN_RIGHT_FUNCTION"


def test_rejects_duplicate_led_index():
    data = deepcopy(load_layout())
    data["keys"][1]["led"] = data["keys"][0]["led"]
    with pytest.raises(LayoutError, match="duplicate led"):
        validate_layout(data)


def test_rejects_missing_keyd_name_on_remappable_key():
    data = deepcopy(load_layout())
    data["keys"][0]["keyd"] = None
    with pytest.raises(LayoutError, match="keyd"):
        validate_layout(data)
