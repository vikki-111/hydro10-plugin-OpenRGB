from __future__ import annotations

import json
from dataclasses import dataclass
from importlib.resources import files
from typing import Iterable


@dataclass(frozen=True)
class Key:
    index: int
    id: str
    label: str
    row: int
    col: int
    led: int


@dataclass(frozen=True)
class Layout:
    keys: tuple[Key, ...]
    rows: int
    cols: int

    def key_at(self, row: int, col: int) -> Key:
        for key in self.keys:
            if key.row == row and key.col == col:
                return key
        raise KeyError((row, col))

    def column(self, col: int) -> Iterable[Key]:
        return (key for key in self.keys if key.col == col)


def load_layout() -> Layout:
    data = json.loads(files("hydra10").joinpath("data/hydra10.json").read_text())
    keys = tuple(
        Key(
            index=index,
            id=entry["id"],
            label=entry["label"],
            row=entry["row"],
            col=entry["col"],
            led=entry["led"],
        )
        for index, entry in enumerate(data["keys"])
    )
    return Layout(keys=keys, rows=data["rows"], cols=data["cols"])
