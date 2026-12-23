"""Command line entry point."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from . import probe
from .save.locate import find_saves
from .save.parser import SaveError


def _choose_save(explicit: Path | None) -> Path:
    if explicit:
        if not explicit.is_file():
            raise SaveError(f"no such file: {explicit}")
        return explicit
    saves = find_saves()
    if not saves:
        raise SaveError("no ER0000.sl2 found in your Steam libraries; pass --save PATH")
    if len(saves) > 1:
        listing = "\n".join(f"  {path}" for path in saves)
        raise SaveError(f"several saves found; pass one with --save PATH:\n{listing}")
    return saves[0]


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="erdc", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    show = commands.add_parser("probe", help="show what can be read from the save")
    show.add_argument("--save", type=Path, metavar="PATH", help="path to ER0000.sl2")
    show.add_argument("--bosses", action="store_true", help="list bosses the save marks as defeated")
    show.add_argument("--watch", action="store_true", help="keep running and measure the save delay")

    commands.add_parser("mark", help="tell a running 'probe --watch' that you died just now")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.command == "mark":
            probe.mark()
            return 0
        path = _choose_save(args.save)
        if args.watch:
            probe.watch(path)
        else:
            probe.show(path, list_bosses=args.bosses)
    except KeyboardInterrupt:
        print()
    except BrokenPipeError:
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
    except (SaveError, OSError) as error:
        print(f"erdc: {error}", file=sys.stderr)
        return 1
    return 0
