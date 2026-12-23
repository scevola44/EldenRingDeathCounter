# Milestone 2: overlay tests

Both programs show made-up numbers. They only answer whether an overlay works.
For each line, note yes, no, or what happened instead.

## PC with Niri

Install the packages, then start the overlay from a terminal in this folder:

```sh
sudo pacman -S --needed python-gobject python-cairo gtk4 gtk4-layer-shell
python spikes/niri_overlay.py
```

Add a temporary bind to the `binds` section of your Niri config:

```kdl
Mod+F10 repeat=false allow-inhibiting=false { spawn "python" "/path/to/EldenRingDeathCounter/spikes/niri_overlay.py" "picker"; }
```

Start Elden Ring in fullscreen and stand somewhere safe: the game does not pause.

1. The counter is visible at the top right, above the game.
2. Mouse clicks and camera movement work as usual, also over the counter.
3. The bind opens the search box above the game, and typing goes only there.
4. Arrow keys and Enter pick a boss. Escape closes the box.
5. Afterwards the game reacts to keyboard and mouse at once, without a click.
6. While the box is open: is the mouse pointer free? Does a controller still move the character?
7. The game feels as smooth as without the overlay. With VRR, check for flicker.

Copy the terminal output too. It shows the game's window and process names, which
the real version needs. Stop with `python spikes/niri_overlay.py quit`.

## Steam Deck

Copy `erdc-deck.zip` to the Deck. In Decky's settings, turn on developer mode, then
use "Install Plugin from ZIP File" in the Developer section. To build the ZIP
yourself, run `deck/package.sh` (needs Node.js and pnpm).

Open the plugin in the sidebar and press **Read the save**. Note the whole result.
Then start Elden Ring and go through this list with **method B**, and again with **method A**:

1. The counter is visible over the game with the sidebar closed.
2. "Boss count +1" changes the number on screen.
3. It is still there after opening and closing the Steam menu.
4. It is still there after sleep and wake.
5. The controller works as usual in the game.
6. Turn on Steam's performance overlay: are both visible?
7. Frame rate and power use, compared with the method set to "Off".
8. It is still there after 30 minutes.
9. If you use a dock: position and size are right on the external screen.

If method B shows an error, the log is in `~/homebrew/logs/`, in the plugin's folder.
