"""Milestone 2 test plugin: can a counter stay on screen, and can we read the save?"""

import asyncio
import json
import os
import platform
import subprocess

import decky

# Decky's bundled Python sets these. They would break the system's Python.
DECKY_ONLY = ("LD_LIBRARY_PATH", "LD_PRELOAD", "PYTHONHOME", "PYTHONPATH")


def read_deaths() -> dict:
    """Uses the shared save reader inside Decky's Python."""
    try:
        from erdc.bosses import load_bosses
        from erdc.save.locate import find_saves
        from erdc.save.watcher import read_save

        saves = find_saves()
        if len(saves) != 1:
            return {"ok": False, "detail": f"{len(saves)} saves found"}
        save = read_save(saves[0])
        characters = [f"{c.name}: {c.deaths}" for c in save.characters.values()]
        problems = [f"slot {slot}: {error}" for slot, error in save.errors.items()]
        return {
            "ok": bool(characters) and not problems,
            "detail": "; ".join(characters + problems) + f" ({len(load_bosses())} bosses loaded)",
        }
    except Exception as error:  # shown in the sidebar: this is what the test is for
        decky.logger.exception("save test failed")
        return {"ok": False, "detail": f"{type(error).__name__}: {error}"}


class Plugin:
    def __init__(self) -> None:
        self.window: subprocess.Popen | None = None

    async def _main(self) -> None:
        decky.logger.info("started with Python %s", platform.python_version())

    async def _unload(self) -> None:
        await self.set_window([])

    async def save_test(self) -> dict:
        result = await asyncio.to_thread(read_deaths)
        return {**result, "python": platform.python_version()}

    async def set_window(self, lines: list[str]) -> str:
        """Show lines in our own window, or close it. Returns an error or ''."""
        if not lines:
            if self.window:
                self.window.stdin.close()
                try:
                    await asyncio.to_thread(self.window.wait, 3)
                except subprocess.TimeoutExpired:
                    self.window.kill()
                self.window = None
            return ""
        try:
            if self.window and self.window.poll() is not None:
                self.window.stdin.close()
                self.window = None
            if self.window is None:
                self._start_window()
            self.window.stdin.write(json.dumps(lines).encode() + b"\n")
            self.window.stdin.flush()
        except OSError as error:
            decky.logger.error("overlay window: %s", error)
            return str(error)
        await asyncio.sleep(0.5)  # long enough for a failing start to show
        return await self.window_error()

    async def window_error(self) -> str:
        if self.window is None or self.window.poll() is None:
            return ""
        return f"the overlay window stopped (code {self.window.returncode}), see overlay.log"

    def _start_window(self) -> None:
        environment = {k: v for k, v in os.environ.items() if k not in DECKY_ONLY}
        environment.setdefault("DISPLAY", ":0")
        with open(os.path.join(decky.DECKY_PLUGIN_LOG_DIR, "overlay.log"), "wb") as log:
            self.window = subprocess.Popen(
                ["/usr/bin/python3", os.path.join(decky.DECKY_PLUGIN_DIR, "overlay_window.py")],
                stdin=subprocess.PIPE, stdout=log, stderr=log, env=environment,
            )
