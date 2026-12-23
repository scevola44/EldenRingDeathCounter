"""The boss list and its 'defeated' flags."""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import cache
from importlib.resources import files

FLAGS_PER_BLOCK = 1000
BLOCK_BYTES = FLAGS_PER_BLOCK // 8


@dataclass(frozen=True)
class Boss:
    region: str
    name: str
    place: str
    flag: int
    flag_block: int  # where the game stores this flag's block of 1000

    @property
    def label(self) -> str:
        return f"{self.name} ({self.place}, {self.region})" if self.place else f"{self.name} ({self.region})"

    def defeated(self, event_flags: bytes) -> bool:
        index = self.flag % FLAGS_PER_BLOCK
        byte = event_flags[self.flag_block * BLOCK_BYTES + index // 8]
        return bool(byte >> (7 - index % 8) & 1)


@cache
def load_bosses() -> tuple[Boss, ...]:
    text = (files("erdc") / "data/bosses.json").read_text("utf-8")
    return tuple(Boss(**entry) for entry in json.loads(text))
