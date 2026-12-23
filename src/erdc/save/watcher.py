"""Read the save safely while the game may be writing it."""

from __future__ import annotations

import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path

from .parser import IncompleteSave, Save, SaveError, parse_save

Signature = tuple[int, int, int]


@dataclass(frozen=True)
class Reading:
    save: Save
    first_change: float  # when this write was first noticed (unix time)
    modified: float  # the file's own modification time


def _signature(path: Path) -> Signature:
    stat = path.stat()
    return stat.st_ino, stat.st_mtime_ns, stat.st_size


def _read(path: Path) -> tuple[bytes, Signature]:
    try:
        before = _signature(path)
        with open(path, "rb") as file:
            data = file.read()
        after = _signature(path)
    except OSError as error:
        raise IncompleteSave(f"could not read the save: {error.strerror}") from error
    if before != after or len(data) != after[2]:
        raise IncompleteSave("the save changed while it was being read")
    return data, after


def _parse_complete(data: bytes) -> Save:
    save = parse_save(data)
    for error in save.errors.values():
        if isinstance(error, IncompleteSave):
            raise error
    return save


def read_save(path: Path, attempts: int = 10, delay: float = 0.5) -> Save:
    """Read once, retrying while the save looks half-written."""
    for remaining in reversed(range(attempts)):
        try:
            return _parse_complete(_read(path)[0])
        except IncompleteSave:
            if not remaining:
                raise
            time.sleep(delay)
    raise ValueError("attempts must be at least 1")


def watch_save(
    path: Path,
    *,
    settle: float = 0.75,
    poll: float = 0.1,
    on_error: Callable[[SaveError], None] = lambda error: None,
    idle: Callable[[], None] = lambda: None,
) -> Iterator[Reading]:
    """Yield a reading at the start and after every completed write.

    Polling file info is cheap, and unlike a watch on the file itself it keeps
    working when the game replaces the file instead of rewriting it.
    """
    handled: Signature | None = None
    seen: Signature | None = None
    first_change = 0.0
    quiet_since = 0.0
    reported = ""
    while True:
        idle()
        try:
            current = _signature(path)
        except OSError:
            current = None  # missing for a moment while being replaced
        now = time.monotonic()
        if current != seen:
            if seen == handled:
                first_change = time.time()
            seen, quiet_since = current, now
        elif current is not None and current != handled and now - quiet_since >= settle:
            try:
                data, signature = _read(path)
                if signature != current:
                    raise IncompleteSave("the save changed again")
                save = _parse_complete(data)
            except IncompleteSave as error:
                quiet_since = now  # wait another settle period, then retry
                if str(error) != reported:
                    reported = str(error)
                    on_error(error)
            except SaveError as error:
                handled = current  # intact but not understood: wait for a new write
                on_error(error)
            else:
                handled, reported = current, ""
                yield Reading(save, first_change, current[1] / 1e9)
        time.sleep(poll)
