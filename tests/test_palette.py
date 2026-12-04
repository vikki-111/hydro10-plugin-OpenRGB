from hydra10.palette import PALETTES, palette_color


def test_palette_endpoints_are_exact():
    assert palette_color("catppuccin", 0.0) == PALETTES["catppuccin"][0]
    assert palette_color("catppuccin", 1.0) == PALETTES["catppuccin"][-1]


def test_unknown_palette_falls_back_to_catppuccin():
    assert palette_color("does-not-exist", 0.5) == palette_color("catppuccin", 0.5)
