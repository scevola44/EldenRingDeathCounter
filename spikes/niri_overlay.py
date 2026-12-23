#!/usr/bin/env python3
"""Milestone 2 test: overlay and search box above a fullscreen game on Niri.

    python spikes/niri_overlay.py            start the overlay, log focus changes
    python spikes/niri_overlay.py picker     open or close the search box
    python spikes/niri_overlay.py quit       stop

The counts are made up. Nothing here reads the save or the game.
"""

# gtk4-layer-shell must be loaded before anything that loads libwayland-client.
from ctypes import CDLL

CDLL("libgtk4-layer-shell.so.0")

import json
import os
import signal
import socket
import sys
import threading
import time
from pathlib import Path

import cairo
import gi

gi.require_version("Gdk", "4.0")
gi.require_version("Gtk", "4.0")
gi.require_version("Gtk4LayerShell", "1.0")
from gi.repository import Gdk, Gio, GLib, Gtk
from gi.repository import Gtk4LayerShell as LayerShell

CSS = """
window.erdc-overlay { background: transparent; }
.erdc-box { background: rgba(0, 0, 0, 0.55); color: #f2e6c9; border-radius: 8px; padding: 8px 14px; }
.erdc-total { font-size: 22px; font-weight: bold; }
.erdc-boss { font-size: 16px; }
"""
BOSSES = [
    "Margit, the Fell Omen (Stormveil Castle)",
    "Tree Sentinel (Church of Elleh, Limgrave)",
    "Erdtree Burial Watchdog (Stormfoot Catacombs, Limgrave)",
    "Erdtree Burial Watchdog (Impaler's Catacombs, Weeping Peninsula)",
    "Starscourge Radahn (Caelid)",
    "Messmer the Impaler (Shadow Keep)",
]


def log(text: str) -> None:
    print(f"{time.strftime('%H:%M:%S')}  {text}", flush=True)


def game_processes() -> list[str]:
    """Names of running processes that look like the game."""
    names = set()
    for path in Path("/proc").glob("[0-9]*/comm"):
        try:
            name = path.read_text().strip()
        except OSError:
            continue  # it just ended
        if "elden" in name.lower():
            names.add(name)
    return sorted(names)


def log_focus() -> None:
    """Print which window Niri reports as focused."""
    path = os.environ.get("NIRI_SOCKET")
    if not path:
        log("NIRI_SOCKET is not set: focus changes will not be logged")
        return
    windows: dict[int, str] = {}
    try:
        with socket.socket(socket.AF_UNIX) as connection:
            connection.connect(path)
            connection.sendall(b'"EventStream"\n')
            for line in connection.makefile(encoding="utf-8"):
                event = json.loads(line)
                if "WindowsChanged" in event:
                    listed = event["WindowsChanged"]["windows"]
                    windows = {w["id"]: w["app_id"] for w in listed}
                    focused = next((w["app_id"] for w in listed if w["is_focused"]), None)
                    log(f"focused window: {focused}")
                elif "WindowOpenedOrChanged" in event:
                    window = event["WindowOpenedOrChanged"]["window"]
                    if window["id"] not in windows:
                        log(f"window opened: {window['app_id']}; game processes: {game_processes()}")
                    windows[window["id"]] = window["app_id"]
                elif "WindowClosed" in event:
                    windows.pop(event["WindowClosed"]["id"], None)
                elif "WindowFocusChanged" in event:
                    window_id = event["WindowFocusChanged"]["id"]
                    log(f"focused window: {windows.get(window_id)}")
    except (OSError, ValueError, KeyError) as error:
        log(f"focus log stopped: {error!r}")


class App(Gtk.Application):
    def __init__(self) -> None:
        super().__init__(
            application_id="io.github.scevola44.erdc.spike",
            flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE,
        )
        self.picker: Gtk.Window | None = None

    def do_startup(self) -> None:
        Gtk.Application.do_startup(self)
        if not LayerShell.is_supported():
            sys.exit("This compositor does not support layer-shell (or GTK is not using Wayland).")
        provider = Gtk.CssProvider()
        provider.load_from_data(CSS, -1)
        Gtk.StyleContext.add_provider_for_display(
            Gdk.Display.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )
        self.show_overlay()
        threading.Thread(target=log_focus, daemon=True).start()
        log(f"overlay started; game processes: {game_processes()}")

    def do_command_line(self, command_line: Gio.ApplicationCommandLine) -> int:
        """Runs in the first process, also for later calls from a Niri bind."""
        command = (command_line.get_arguments()[1:] or ["start"])[0]
        if command == "picker":
            self.toggle_picker()
        elif command == "quit":
            self.quit()
        elif command != "start":
            command_line.printerr_literal(f"unknown command: {command}\n")
            return 2
        return 0

    def show_overlay(self) -> None:
        window = Gtk.Window(application=self, decorated=False, can_focus=False, css_classes=["erdc-overlay"])
        LayerShell.init_for_window(window)
        LayerShell.set_namespace(window, "erdc-overlay")
        LayerShell.set_layer(window, LayerShell.Layer.OVERLAY)
        LayerShell.set_keyboard_mode(window, LayerShell.KeyboardMode.NONE)
        LayerShell.set_exclusive_zone(window, -1)  # ignore bars
        for edge in (LayerShell.Edge.TOP, LayerShell.Edge.RIGHT):
            LayerShell.set_anchor(window, edge, True)
            LayerShell.set_margin(window, edge, 24)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, css_classes=["erdc-box"])
        box.append(Gtk.Label(label="Deaths: 143", xalign=1, css_classes=["erdc-total"]))
        box.append(Gtk.Label(label="Margit, the Fell Omen: 12", xalign=1, css_classes=["erdc-boss"]))
        window.set_child(box)
        # An empty input region lets every click fall through to the game.
        window.connect("map", lambda w: w.get_surface().set_input_region(cairo.Region()))
        window.present()

    def toggle_picker(self) -> None:
        if self.picker:
            self.picker.close()
            return
        window = Gtk.Window(application=self, decorated=False, default_width=560, default_height=420)
        LayerShell.init_for_window(window)
        LayerShell.set_namespace(window, "erdc-picker")
        LayerShell.set_layer(window, LayerShell.Layer.OVERLAY)
        LayerShell.set_keyboard_mode(window, LayerShell.KeyboardMode.EXCLUSIVE)

        entry = Gtk.SearchEntry(placeholder_text="Search bosses")
        rows = Gtk.ListBox()
        for boss in BOSSES:
            rows.append(Gtk.Label(label=boss, xalign=0, margin_top=8, margin_bottom=8, margin_start=8))
        rows.set_filter_func(lambda row: entry.get_text().lower() in row.get_child().get_label().lower())

        def choose(*_args: object) -> None:
            row = rows.get_selected_row()
            log(f"chosen: {row.get_child().get_label() if row else None}")
            window.close()

        def refilter(_entry: Gtk.SearchEntry) -> None:
            rows.invalidate_filter()
            rows.select_row(next((row for row in rows if row.get_child_visible()), None))

        def move(step: int) -> None:
            visible = [row for row in rows if row.get_child_visible()]
            if visible:
                current = rows.get_selected_row()
                index = visible.index(current) + step if current in visible else 0
                rows.select_row(visible[max(0, min(index, len(visible) - 1))])

        def key_pressed(_controller: object, key: int, _code: int, _state: object) -> bool:
            if key == Gdk.KEY_Escape:
                window.close()
            elif key in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
                choose()
            elif key in (Gdk.KEY_Down, Gdk.KEY_Up):
                move(1 if key == Gdk.KEY_Down else -1)
            else:
                return False
            return True

        keys = Gtk.EventControllerKey(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        keys.connect("key-pressed", key_pressed)
        window.add_controller(keys)
        entry.set_search_delay(0)
        entry.connect("search-changed", refilter)
        rows.connect("row-activated", choose)
        rows.select_row(rows.get_row_at_index(0))

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        for margin in ("top", "bottom", "start", "end"):
            box.set_property(f"margin-{margin}", 12)
        box.append(entry)
        box.append(Gtk.ScrolledWindow(child=rows, vexpand=True))
        window.set_child(box)
        window.connect("close-request", self.picker_closed)
        self.picker = window
        window.present()
        entry.grab_focus()
        log("search box opened")

    def picker_closed(self, _window: Gtk.Window) -> bool:
        self.picker = None
        log("search box closed")
        return False


if __name__ == "__main__":
    app = App()
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGINT, app.quit)
    sys.exit(app.run(sys.argv))
