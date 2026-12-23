"""Milestone 1: prove that the save can be read, and measure the save delay."""

from __future__ import annotations

import os
import select
import statistics
import sys
import time
from pathlib import Path

from .bosses import load_bosses
from .save.parser import Character, Save, SaveError
from .save.watcher import read_save, watch_save


def _mark_file() -> Path:
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    if not runtime:
        raise SaveError("XDG_RUNTIME_DIR is not set, so there is nowhere to put the mark")
    return Path(runtime) / "erdc-mark"


def mark() -> None:
    with open(_mark_file(), "a", encoding="ascii") as file:
        file.write(f"{time.time()}\n")


def _display_path(path: Path) -> str:
    """The folder name is the SteamID: hide it so output is safe to share."""
    parts = ["<SteamID>" if part.isdigit() and len(part) == 17 else part for part in path.parts]
    return str(Path(*parts))


def _describe(character: Character) -> str:
    hours, minutes = divmod(character.seconds_played // 60, 60)
    playthrough = f"NG+{character.ng_cycle}" if character.ng_cycle else "NG"
    return (
        f"slot {character.slot}: {character.name}, level {character.level}, "
        f"{hours}h{minutes:02}m, {playthrough}, deaths: {character.deaths}"
    )


def _print_save(save: Save, list_bosses: bool) -> None:
    for slot in sorted(save.characters.keys() | save.errors.keys()):
        if slot in save.errors:
            print(f"slot {slot}: COULD NOT BE READ: {save.errors[slot]}")
            continue
        character = save.characters[slot]
        defeated = [boss for boss in load_bosses() if boss.defeated(character.event_flags)]
        print(f"{_describe(character)}, bosses defeated: {len(defeated)}/{len(load_bosses())}")
        if list_bosses:
            for boss in defeated:
                print(f"    {boss.label}")


def show(path: Path, *, list_bosses: bool = False) -> None:
    print(f"Save: {_display_path(path)}")
    save = read_save(path)
    if not save.characters and not save.errors:
        print("The save contains no characters.")
    _print_save(save, list_bosses)


class DelayLog:
    """Pairs 'I died' marks with the save write in which the death shows up."""

    def __init__(self) -> None:
        self.marks: list[float] = []
        self.delays: list[float] = []

    def add_mark(self, when: float) -> None:
        self.marks.append(when)

    def deaths_seen(self, count: int, written: float) -> float | None:
        """Return the delay, if exactly one death matches exactly one mark."""
        marks = [when for when in self.marks if when <= written]
        self.marks = [when for when in self.marks if when > written]
        if count != 1 or len(marks) != 1:
            return None
        self.delays.append(written - marks[0])
        return self.delays[-1]

    def summary(self) -> str:
        if not self.delays:
            return "No delay measured."
        return (
            f"{len(self.delays)} delays measured: shortest {min(self.delays):.1f}s, "
            f"median {statistics.median(self.delays):.1f}s, longest {max(self.delays):.1f}s"
        )


def watch(path: Path) -> None:
    log = DelayLog()
    try:
        mark_file: Path | None = _mark_file()
        mark_file.unlink(missing_ok=True)
    except SaveError:
        mark_file = None
    stdin_open = sys.stdin.isatty()

    def say(text: str) -> None:
        print(f"{time.strftime('%H:%M:%S')}  {text}", flush=True)

    def collect_marks() -> None:
        nonlocal stdin_open
        if stdin_open and select.select([sys.stdin], [], [], 0)[0]:
            if sys.stdin.readline():
                log.add_mark(time.time())
                say("mark")
            else:
                stdin_open = False
        if mark_file and mark_file.exists():
            taken = mark_file.with_name("erdc-mark.read")
            mark_file.replace(taken)
            for line in taken.read_text("ascii").split():
                log.add_mark(float(line))
                say("mark")
            taken.unlink()

    print(f"Save: {_display_path(path)}")
    print("At each YOU DIED, run 'erdc mark' from a keybind or press Enter here. Ctrl+C stops.")

    previous: dict[int, Character] = {}
    try:
        for reading in watch_save(path, on_error=lambda e: say(f"waiting: {e}"), idle=collect_marks):
            save = reading.save
            if not previous:
                _print_save(save, list_bosses=False)
            for slot, character in save.characters.items():
                old = previous.get(slot)
                if old is None:
                    continue
                change = character.deaths - old.deaths
                if change:
                    text = f"{character.name}: deaths {old.deaths} -> {character.deaths}"
                    if change > 0:
                        delay = log.deaths_seen(change, reading.first_change)
                        text += " (no single matching mark)" if delay is None else f" ({delay:.1f}s after the mark)"
                    say(text)
                elif character.seconds_played != old.seconds_played:
                    say(f"{character.name}: saved, no new death")
            for slot, error in save.errors.items():
                say(f"slot {slot} could not be read: {error}")
            previous = {**previous, **save.characters}
    finally:
        print(f"\n{log.summary()}")
