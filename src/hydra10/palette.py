from __future__ import annotations

Color = tuple[int, int, int]

PALETTES: dict[str, list[Color]] = {
    "catppuccin": [
        (245, 224, 220),
        (242, 205, 205),
        (245, 194, 231),
        (203, 166, 247),
        (243, 139, 168),
        (235, 160, 172),
        (250, 179, 135),
        (249, 226, 175),
        (166, 227, 161),
        (148, 226, 213),
        (137, 220, 235),
        (116, 199, 236),
        (137, 180, 250),
        (180, 190, 254),
    ],
    "warm": [
        (255, 214, 102),
        (255, 170, 80),
        (255, 120, 70),
        (255, 70, 90),
        (200, 50, 120),
    ],
    "ice": [
        (220, 245, 255),
        (150, 220, 255),
        (90, 180, 255),
        (80, 120, 255),
        (140, 90, 255),
    ],
}


def _clamp(value: float) -> int:
    return max(0, min(255, int(round(value))))


def palette_color(name: str, t: float) -> Color:
    colors = PALETTES.get(name, PALETTES["catppuccin"])
    t = max(0.0, min(1.0, t))
    if len(colors) == 1:
        return colors[0]
    scaled = t * (len(colors) - 1)
    index = min(int(scaled), len(colors) - 2)
    fraction = scaled - index
    start, end = colors[index], colors[index + 1]
    return tuple(_clamp(a + (b - a) * fraction) for a, b in zip(start, end))
