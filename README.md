# Elden Ring Death Counter

A personal death counter for Elden Ring on Linux. It will show your total deaths
over the game, in [Niri](https://github.com/niri-wm/niri) and in Steam Deck Game Mode,
and count deaths per boss.

**Status: early.** So far it can read the save and print what it finds. There are also
two test programs, for Niri and for Steam Deck, that check whether an overlay works
(see [docs/overlay-tests.md](docs/overlay-tests.md)). Per-boss counting does not exist yet.

## What it touches

The tool only **reads** the save file, `ER0000.sl2`. It never writes to it, and it
never reads game memory, injects code or interacts with Easy Anti-Cheat.

The save holds one death total per character and nothing per boss, so per-boss
counts will be tracked and stored by this tool.

## Try it

You need Python 3.11 or newer and nothing else. From this folder:

```sh
env PYTHONPATH=src python -m erdc probe            # characters, deaths, NG+ cycle
env PYTHONPATH=src python -m erdc probe --bosses   # also list bosses marked as defeated
```

The save is found through your Steam libraries. If that fails, add
`--save /path/to/ER0000.sl2`. Your SteamID is hidden in the normal output, but
character names are not. If several saves are found, the message lists their full
paths, including the SteamID.

### Measure the save delay

The game writes a death to the save a little after it happens. To measure how
long that takes, add a temporary bind to the `binds` section of your Niri config:

```kdl
Mod+F9 repeat=false allow-inhibiting=false { spawn "env" "PYTHONPATH=/path/to/EldenRingDeathCounter/src" "python" "-m" "erdc" "mark"; }
```

Then run `env PYTHONPATH=src python -m erdc probe --watch`, play, and press the
bind each time YOU DIED appears. `Ctrl+C` prints the shortest, median and longest
delay.

## Tests

```sh
env PYTHONPATH=src python -m unittest discover tests
```

The tests build artificial saves. Never commit a real one: it contains your SteamID.

## Licence and credits

GPL-3.0, see [LICENSE](LICENSE). Third-party data and code are
listed in [THIRD_PARTY.md](THIRD_PARTY.md).

This is an unofficial fan project, not affiliated with FromSoftware or Bandai Namco.
