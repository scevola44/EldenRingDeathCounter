#!/usr/bin/env python3
"""Draws the counter in its own window above the game in Steam Deck Game Mode.

Run by the plugin with the system's Python, not Decky's. Each line on stdin is
a JSON list of text lines to show; an empty list hides the window. It ends when
stdin closes, so it cannot outlive the plugin.

The window is marked GAMESCOPE_EXTERNAL_OVERLAY, which makes Gamescope draw it
over the game. Only libraries that SteamOS already has are used, via ctypes.
The technique, and parts of the Xlib setup, come from powange/decky-overlay
(BSD-3-Clause, see THIRD_PARTY.md).
"""

from __future__ import annotations

import json
import os
import select
import sys
from ctypes import (
    CDLL, POINTER, Structure, byref, c_char_p, c_double, c_int, c_long, c_uint, c_ulong, c_void_p,
    create_string_buffer,
)

x11 = CDLL("libX11.so.6")
xext = CDLL("libXext.so.6")
cairo = CDLL("libcairo.so.2")

MARGIN = 14
PADDING = 10
FONT_SIZES = (24, 17)  # first line, other lines
RESIZE_CHECK_SECONDS = 2


class XVisualInfo(Structure):
    _fields_ = [
        ("visual", c_void_p), ("visualid", c_ulong), ("screen", c_int), ("depth", c_int),
        ("c_class", c_int), ("red_mask", c_ulong), ("green_mask", c_ulong), ("blue_mask", c_ulong),
        ("colormap_size", c_int), ("bits_per_rgb", c_int),
    ]


class XSetWindowAttributes(Structure):
    _fields_ = [
        ("background_pixmap", c_ulong), ("background_pixel", c_ulong), ("border_pixmap", c_ulong),
        ("border_pixel", c_ulong), ("bit_gravity", c_int), ("win_gravity", c_int),
        ("backing_store", c_int), ("backing_planes", c_ulong), ("backing_pixel", c_ulong),
        ("save_under", c_int), ("event_mask", c_long), ("do_not_propagate_mask", c_long),
        ("override_redirect", c_int), ("colormap", c_ulong), ("cursor", c_ulong),
    ]


class TextExtents(Structure):
    _fields_ = [(name, c_double) for name in (
        "x_bearing", "y_bearing", "width", "height", "x_advance", "y_advance")]


def _declare(library: CDLL, result: object, **functions: tuple) -> None:
    for name, arguments in functions.items():
        function = getattr(library, name)
        function.restype = result
        function.argtypes = arguments


P, D = c_void_p, c_double
_declare(x11, P, XOpenDisplay=(c_char_p,))
_declare(x11, c_ulong,
         XDefaultRootWindow=(P,), XInternAtom=(P, c_char_p, c_int), XCreateColormap=(P, c_ulong, P, c_int),
         XCreateWindow=(P, c_ulong, c_int, c_int, c_uint, c_uint, c_uint, c_int, c_uint, P, c_ulong,
                        POINTER(XSetWindowAttributes)))
_declare(x11, c_int,
         XDefaultScreen=(P,), XMatchVisualInfo=(P, c_int, c_int, c_int, POINTER(XVisualInfo)),
         XChangeProperty=(P, c_ulong, c_ulong, c_ulong, c_int, c_int, P, c_int),
         XStoreName=(P, c_ulong, c_char_p), XMapWindow=(P, c_ulong), XUnmapWindow=(P, c_ulong),
         XResizeWindow=(P, c_ulong, c_uint, c_uint), XFlush=(P,), XPending=(P,), XNextEvent=(P, P),
         XConnectionNumber=(P,),
         XGetGeometry=(P, c_ulong, P, P, P, POINTER(c_uint), POINTER(c_uint), P, P))
_declare(xext, None, XShapeCombineRectangles=(P, c_ulong, c_int, c_int, c_int, P, c_int, c_int, c_int))
_declare(cairo, P, cairo_xlib_surface_create=(P, c_ulong, P, c_int, c_int), cairo_create=(P,))
_declare(cairo, None,
         cairo_xlib_surface_set_size=(P, c_int, c_int), cairo_surface_flush=(P,),
         cairo_push_group=(P,), cairo_pop_group_to_source=(P,), cairo_set_operator=(P, c_int),
         cairo_paint=(P,), cairo_set_source_rgba=(P, D, D, D, D), cairo_rectangle=(P, D, D, D, D),
         cairo_fill=(P,), cairo_select_font_face=(P, c_char_p, c_int, c_int),
         cairo_set_font_size=(P, D), cairo_text_extents=(P, c_char_p, POINTER(TextExtents)),
         cairo_move_to=(P, D, D), cairo_show_text=(P, c_char_p))


class Overlay:
    def __init__(self) -> None:
        self.display = x11.XOpenDisplay(None)
        if not self.display:
            raise RuntimeError(f"cannot open display {os.environ.get('DISPLAY')}")
        self.root = x11.XDefaultRootWindow(self.display)
        visual = XVisualInfo()
        if not x11.XMatchVisualInfo(self.display, x11.XDefaultScreen(self.display), 32, 4, byref(visual)):
            raise RuntimeError("no transparent visual available")
        attributes = XSetWindowAttributes(override_redirect=1)
        attributes.colormap = x11.XCreateColormap(self.display, self.root, visual.visual, 0)
        self.size = self.screen_size()
        # Mask: background pixel, border pixel, override redirect, colormap.
        self.window = x11.XCreateWindow(
            self.display, self.root, 0, 0, *self.size, 0, 32, 1, visual.visual,
            1 << 1 | 1 << 3 | 1 << 9 | 1 << 13, byref(attributes))
        x11.XStoreName(self.display, self.window, b"erdc overlay")
        atom = x11.XInternAtom(self.display, b"GAMESCOPE_EXTERNAL_OVERLAY", 0)
        x11.XChangeProperty(self.display, self.window, atom, 6, 32, 0, byref(c_long(1)), 1)
        # An empty input shape: touches and clicks go to the game.
        xext.XShapeCombineRectangles(self.display, self.window, 2, 0, 0, None, 0, 0, 0)
        self.surface = cairo.cairo_xlib_surface_create(self.display, self.window, visual.visual, *self.size)
        self.context = cairo.cairo_create(self.surface)
        self.lines: list[str] = []
        self.mapped = False
        x11.XFlush(self.display)

    def screen_size(self) -> tuple[int, int]:
        width, height = c_uint(), c_uint()
        skip = byref(create_string_buffer(16))
        x11.XGetGeometry(self.display, self.root, skip, skip, skip, byref(width), byref(height), skip, skip)
        return width.value, height.value

    def show(self, lines: list[str]) -> None:
        self.lines = lines
        if bool(lines) != self.mapped:
            (x11.XMapWindow if lines else x11.XUnmapWindow)(self.display, self.window)
            self.mapped = bool(lines)
        if lines:
            self.draw()
        x11.XFlush(self.display)

    def follow_screen_size(self) -> None:
        """Docking changes the resolution."""
        size = self.screen_size()
        if size != self.size:
            self.size = size
            x11.XResizeWindow(self.display, self.window, *size)
            cairo.cairo_xlib_surface_set_size(self.surface, *size)
            self.show(self.lines)

    def draw(self) -> None:
        c = self.context
        cairo.cairo_push_group(c)  # draw off-screen first, so nothing flickers
        cairo.cairo_select_font_face(c, b"sans-serif", 0, 1)
        placed = []
        width = y = 0.0
        for index, text in enumerate(self.lines):
            size = FONT_SIZES[min(index, len(FONT_SIZES) - 1)]
            extents = TextExtents()
            cairo.cairo_set_font_size(c, size)
            cairo.cairo_text_extents(c, text.encode(), byref(extents))
            y += size * 1.25
            width = max(width, extents.x_advance)
            placed.append((text, size, extents.x_advance, y))
        right = self.size[0] - MARGIN - PADDING
        cairo.cairo_set_source_rgba(c, 0, 0, 0, 0.55)
        cairo.cairo_rectangle(c, right - width - PADDING, MARGIN, width + 2 * PADDING, y + 1.5 * PADDING)
        cairo.cairo_fill(c)
        cairo.cairo_set_source_rgba(c, 0.95, 0.90, 0.79, 1)
        for text, size, advance, baseline in placed:
            cairo.cairo_set_font_size(c, size)
            cairo.cairo_move_to(c, right - advance, MARGIN + baseline)
            cairo.cairo_show_text(c, text.encode())
        cairo.cairo_pop_group_to_source(c)
        cairo.cairo_set_operator(c, 1)  # replace, so old text does not shine through
        cairo.cairo_paint(c)
        cairo.cairo_set_operator(c, 2)
        cairo.cairo_surface_flush(self.surface)

    def handle_events(self) -> None:
        event = create_string_buffer(256)
        while x11.XPending(self.display):
            x11.XNextEvent(self.display, event)


def main() -> None:
    overlay = Overlay()
    connection = x11.XConnectionNumber(overlay.display)
    pending = b""
    while True:
        ready = select.select([0, connection], [], [], RESIZE_CHECK_SECONDS)[0]
        overlay.handle_events()
        overlay.follow_screen_size()
        if 0 in ready:
            data = os.read(0, 65536)
            if not data:
                return
            *complete, pending = (pending + data).split(b"\n")
            if complete:
                overlay.show(json.loads(complete[-1]))


if __name__ == "__main__":
    try:
        main()
    except RuntimeError as error:
        sys.exit(f"overlay: {error}")
