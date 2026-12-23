"""Builds artificial saves, so that no real save has to be committed."""

import hashlib
import struct

SLOT_SIZE = 0x280000
UD10_SIZE = 0x60000
FIRST_ENTRY = 0x300
STEAM_ID = 76561190000000000


def _u32(value):
    return struct.pack("<I", value)


def _with_md5(payload):
    return hashlib.md5(payload).digest() + payload


def slot_payload(name="Tarnished", deaths=321, ng_cycle=0, items=(), projectiles=2, regions=3,
                 menu=17, tutorial=23, flags=(), version=200):
    """`items` are item handles; `flags` are (byte, bit value) pairs."""
    out = bytearray(_u32(version) + bytes(28))
    count = 0x13FE if version <= 81 else 0x1400
    for handle in list(items) + [0] * (count - len(items)):
        out += _u32(handle) + _u32(0)
        if handle and handle >> 28 != 0xC:
            out += b"\xAA" * (13 if handle >> 28 == 0x8 else 8)
    character = bytearray(0x1B0)
    encoded = name.encode("utf-16-le")
    character[0x94 : 0x94 + len(encoded)] = encoded
    out += character
    out += bytes(208 + 88 + 28 + 88 + 88 + 36880 + 116 + 140 + 24)
    out += _u32(projectiles) + b"\xAA" * (8 * projectiles)
    out += bytes(156 + 12 + 303 + 24592 + 256)
    out += _u32(regions) + b"\xAA" * (4 * regions)
    out += bytes(40) + b"\x01" + b"\xAA" * 68
    out += _u32(ng_cycle) + bytes(8)
    out += _u32(menu) + b"\xAA" * menu
    out += bytes(52 + 0x1B588 + 4)
    out += _u32(tutorial) + b"\xAA" * tutorial
    out += bytes(3) + _u32(deaths) + bytes(22)
    start = len(out)
    out += bytes(SLOT_SIZE - len(out))
    for byte, value in flags:
        out[start + byte] |= value
    return bytes(out)


def make_save(slots):
    """`slots` maps slot numbers (1-10) to slot_payload() arguments."""
    profiles = bytearray(UD10_SIZE)  # without the MD5, so offsets are 0x10 lower
    struct.pack_into("<Q", profiles, 0x04, STEAM_ID)
    entries = []
    for index in range(10):
        options = slots.get(index + 1)
        if options is None:
            entries.append(bytes(0x10 + SLOT_SIZE))
            continue
        entries.append(_with_md5(slot_payload(**options)))
        profiles[0x1954 + index] = 1
        encoded = options.get("name", "Tarnished").encode("utf-16-le")
        at = 0x195E + index * 0x24C
        profiles[at : at + len(encoded)] = encoded
        struct.pack_into("<II", profiles, at + 0x22, 150, 12_345)
    entries.append(_with_md5(bytes(profiles)))

    header = bytearray(FIRST_ENTRY)
    header[:4] = b"BND4"
    struct.pack_into("<I", header, 0x0C, len(entries))
    offset = FIRST_ENTRY
    for index, entry in enumerate(entries):
        struct.pack_into("<Q", header, 0x40 + index * 0x20 + 0x08, len(entry))
        struct.pack_into("<I", header, 0x40 + index * 0x20 + 0x10, offset)
        offset += len(entry)
    return bytes(header) + b"".join(entries)
