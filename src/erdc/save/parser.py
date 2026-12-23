"""Turn the bytes of ER0000.sl2 into character data.

This is a pure function of the bytes: no I/O. A character slot has no fixed
offset for the death count, because several sections before it vary in length,
so the slot has to be walked from the start.

Anything unexpected raises instead of returning a doubtful number.
"""

from __future__ import annotations

import hashlib
import struct
from dataclasses import dataclass, field

SLOT_COUNT = 10
MD5_SIZE = 0x10
SLOT_SIZE = 0x280000

ENTRY_HEADERS_OFFSET = 0x40
ENTRY_HEADER_SIZE = 0x20
PROFILES_ENTRY = 10

# Offsets inside USER_DATA_10, including its MD5.
STEAM_ID_OFFSET = 0x14
ACTIVE_PROFILES_OFFSET = 0x1964
PROFILES_OFFSET = ACTIVE_PROFILES_OFFSET + SLOT_COUNT
PROFILE_SIZE = 0x24C

NAME_SIZE = 32
CHARACTER_NAME_OFFSET = 0x94
EVENT_FLAGS_SIZE = 0x1BF99F

MAX_PROJECTILES = 10_000
MAX_REGIONS = 10_000
MAX_BLOCK_SIZE = 0x10000
MAX_NG_CYCLE = 9_999


class SaveError(Exception):
    """The save could not be used."""


class IncompleteSave(SaveError):
    """Truncated or failing its checksum: probably mid-write, so try again."""


class LayoutError(SaveError):
    """Intact, but not laid out as expected. Retrying will not help."""


@dataclass(frozen=True)
class Character:
    slot: int  # 1-10, as shown in the game's load menu order
    name: str
    level: int
    seconds_played: int
    deaths: int
    ng_cycle: int  # 0 is the first playthrough
    event_flags: bytes = field(repr=False)


@dataclass(frozen=True)
class Save:
    steam_id: int
    characters: dict[int, Character]
    errors: dict[int, SaveError]  # active slots that could not be read


class _Reader:
    """A bounds-checked cursor over one slot."""

    def __init__(self, data: memoryview) -> None:
        self.data = data
        self.pos = 0

    def skip(self, size: int, what: str) -> None:
        if self.pos + size > len(self.data):
            raise LayoutError(f"{what} runs past the end of the slot (at 0x{self.pos:X})")
        self.pos += size

    def u8(self, what: str) -> int:
        self.skip(1, what)
        return self.data[self.pos - 1]

    def u32(self, what: str) -> int:
        self.skip(4, what)
        return struct.unpack_from("<I", self.data, self.pos - 4)[0]

    def limited_u32(self, limit: int, what: str) -> int:
        value = self.u32(what)
        if value > limit:
            raise LayoutError(f"implausible {what}: {value} (at 0x{self.pos - 4:X})")
        return value

    def boolean(self, what: str) -> None:
        value = self.u8(what)
        if value > 1:
            raise LayoutError(f"implausible {what}: {value} (at 0x{self.pos - 1:X})")


def _name(data: memoryview, offset: int) -> str:
    raw = bytes(data[offset : offset + NAME_SIZE])
    return raw.decode("utf-16-le", errors="replace").split("\0", 1)[0]


def _entry(data: memoryview, index: int, expected_size: int | None = None) -> memoryview:
    """Return a container entry after checking its MD5, including the MD5 itself."""
    header = ENTRY_HEADERS_OFFSET + index * ENTRY_HEADER_SIZE
    size = struct.unpack_from("<Q", data, header + 0x08)[0]
    offset = struct.unpack_from("<I", data, header + 0x10)[0]
    if size <= MD5_SIZE or (expected_size is not None and size != expected_size):
        raise LayoutError(f"entry {index} has an unexpected size: 0x{size:X}")
    if offset + size > len(data):
        raise IncompleteSave(f"the file ends inside entry {index}")
    entry = data[offset : offset + size]
    if hashlib.md5(entry[MD5_SIZE:]).digest() != bytes(entry[:MD5_SIZE]):
        raise IncompleteSave(f"checksum mismatch in entry {index}")
    return entry


def _parse_slot(slot: int, data: memoryview, profile_name: str, level: int, seconds: int) -> Character:
    r = _Reader(data)
    version = r.u32("version")
    if version == 0:
        raise LayoutError("the profile is active but its slot is empty")
    r.skip(4 + 24, "slot header")

    for _ in range(0x13FE if version <= 81 else 0x1400):
        handle = r.u32("item handle")
        r.skip(4, "item id")
        kind = handle & 0xF0000000
        if handle != 0 and kind != 0xC0000000:
            r.skip(8, "item data")
            if kind == 0x80000000:
                r.skip(5, "weapon data")

    character_start = r.pos
    r.skip(0x1B0, "character data")
    # Proves that the variable-length item list above was walked correctly.
    if _name(data, character_start + CHARACTER_NAME_OFFSET) != profile_name:
        raise LayoutError("the name in the slot does not match the profile list")

    r.skip(13 * 16, "status effects")
    r.skip(88 + 28 + 88 + 88, "equipment")
    r.skip(16 + 12 * (0xA80 + 0x180), "inventory")
    r.skip(116 + 140 + 24, "spells, items and gestures")
    r.skip(8 * r.limited_u32(MAX_PROJECTILES, "projectile count"), "projectiles")
    r.skip(156 + 12 + 303, "armaments, physick and face")
    r.skip(16 + 12 * (0x780 + 0x80), "storage box")
    r.skip(256, "unlocked gestures")
    r.skip(4 * r.limited_u32(MAX_REGIONS, "region count"), "regions")
    r.skip(40, "Torrent")
    r.boolean("bloodstain marker")
    r.skip(68, "bloodstain")
    ng_cycle = r.limited_u32(MAX_NG_CYCLE, "NG+ cycle")
    r.skip(4 + 4, "menu header")
    r.skip(r.limited_u32(MAX_BLOCK_SIZE, "menu data size"), "menu data")
    r.skip(52 + 0x1B588, "trophy and item history")
    r.skip(4, "tutorial header")
    r.skip(r.limited_u32(MAX_BLOCK_SIZE, "tutorial data size"), "tutorial data")
    r.skip(3, "game state")
    deaths = r.u32("death count")
    r.skip(4, "character type")
    r.boolean("online session marker")
    r.skip(4 + 4, "online type and last grace")
    r.boolean("co-op marker")
    r.skip(4 + 4, "countdown")
    flags_start = r.pos
    r.skip(EVENT_FLAGS_SIZE, "event flags")

    return Character(
        slot=slot,
        name=profile_name,
        level=level,
        seconds_played=seconds,
        deaths=deaths,
        ng_cycle=ng_cycle,
        event_flags=bytes(data[flags_start : r.pos]),
    )


def parse_save(raw: bytes) -> Save:
    """Parse a whole save. One unreadable slot does not hide the others."""
    data = memoryview(raw)
    headers_end = ENTRY_HEADERS_OFFSET + (PROFILES_ENTRY + 1) * ENTRY_HEADER_SIZE
    if len(data) < headers_end:
        raise IncompleteSave("the file is too short")
    if data[:4] != b"BND4":
        raise LayoutError(f"not a PC Elden Ring save (starts with {bytes(data[:4])!r})")
    if struct.unpack_from("<I", data, 0x0C)[0] <= PROFILES_ENTRY:
        raise LayoutError("the save container has too few entries")

    profiles = _entry(data, PROFILES_ENTRY)
    if len(profiles) < PROFILES_OFFSET + SLOT_COUNT * PROFILE_SIZE:
        raise LayoutError("the profile list is too short")

    characters: dict[int, Character] = {}
    errors: dict[int, SaveError] = {}
    for index in range(SLOT_COUNT):
        if not profiles[ACTIVE_PROFILES_OFFSET + index]:
            continue
        slot = index + 1
        profile = PROFILES_OFFSET + index * PROFILE_SIZE
        level, seconds = struct.unpack_from("<II", profiles, profile + 0x22)
        try:
            entry = _entry(data, index, MD5_SIZE + SLOT_SIZE)
            characters[slot] = _parse_slot(
                slot, entry[MD5_SIZE:], _name(profiles, profile), level, seconds
            )
        except SaveError as error:
            errors[slot] = error

    steam_id = struct.unpack_from("<Q", profiles, STEAM_ID_OFFSET)[0]
    return Save(steam_id, characters, errors)
