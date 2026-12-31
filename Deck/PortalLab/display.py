# SPDX-License-Identifier: GPL-3.0-or-later
"""Small, offline SDL2 frontend. Only the operating system's SDL is loaded."""

import ctypes as C
import json
import math
import struct
import sys
import zlib
from pathlib import Path

P = C.c_void_p
I = C.c_int
S = C.c_char_p
U = C.c_uint32


class Rect(C.Structure):
    _fields_ = [("x", I), ("y", I), ("w", I), ("h", I)]


def rgb(c):
    return ((c >> 16) & 255, (c >> 8) & 255, c & 255)


class Display:
    def __init__(self, test=False):
        self.test = test
        path = (
            "/opt/homebrew/opt/sdl2/lib/libSDL2.dylib"
            if sys.platform == "darwin"
            else "libSDL2-2.0.so.0"
        )
        self.sdl = C.CDLL(path)

        def fn(name, returns, *args):
            f = getattr(self.sdl, "SDL_" + name)
            f.argtypes = args
            f.restype = returns
            setattr(self, name, f)

        fn("GetError", S)
        fn("Init", I, U)
        fn("Quit", None)
        fn("SetHint", I, S, S)
        fn("CreateWindow", P, S, I, I, I, I, U)
        fn("CreateRenderer", P, P, I, U)
        fn("DestroyWindow", None, P)
        fn("DestroyRenderer", None, P)
        fn("RenderSetLogicalSize", I, P, I, I)
        fn("SetRenderDrawBlendMode", I, P, I)
        fn("SetRenderDrawColor", I, P, I, I, I, I)
        fn("RenderClear", I, P)
        fn("RenderFillRect", I, P, P)
        fn("RenderDrawLine", I, P, I, I, I, I)
        fn("RenderPresent", None, P)
        fn("RenderReadPixels", I, P, P, U, P, I)
        fn("CreateTexture", P, P, U, I, I, I)
        fn("UpdateTexture", I, P, P, P, I)
        fn("SetTextureBlendMode", I, P, I)
        fn("SetTextureColorMod", I, P, I, I, I)
        fn("RenderCopy", I, P, P, P, P)
        fn("DestroyTexture", None, P)
        fn("PollEvent", I, P)
        fn("StartTextInput", None)
        fn("StopTextInput", None)
        fn("DisableScreenSaver", None)
        fn("EnableScreenSaver", None)
        self.SetHint(b"SDL_TOUCH_MOUSE_EVENTS", b"1")
        self.SetHint(b"SDL_RENDER_SCALE_QUALITY", b"linear")
        if self.Init(0x20):
            self.error()
        self.w = self.CreateWindow(
            b"Portal Lab | Steam Deck",
            0x2FFF0000,
            0x2FFF0000,
            1280,
            800,
            8 if test else 0x1001,
        )
        if not self.w:
            self.error()
        self.r = self.CreateRenderer(self.w, -1, 1 if test else 2)
        if not self.r:
            self.r = self.CreateRenderer(self.w, -1, 1)
        if not self.r:
            self.error()
        self.RenderSetLogicalSize(self.r, 1280, 800)
        self.SetRenderDrawBlendMode(self.r, 1)
        assets = Path(__file__).resolve().parent / "assets"
        w, h, atlas = json.loads((assets / "type.json").read_text("utf-8"))
        self.fonts = {int(sz): glyphs for sz, glyphs in atlas.items()}
        alpha = zlib.decompress((assets / "type.dat").read_bytes())
        if len(alpha) != w * h or w > 2048 or h > 2048:
            raise ValueError("Bad font data")
        rgba = bytearray(b"\xff") * (w * h * 4)
        rgba[3::4] = alpha
        self.fmt = 0x16762004
        self.texture = self.CreateTexture(self.r, self.fmt, 0, w, h)
        if not self.texture or self.UpdateTexture(
            self.texture, None, bytes(rgba), w * 4
        ):
            self.error()
        self.SetTextureBlendMode(self.texture, 1)
        self.events = C.create_string_buffer(80)
        self.DisableScreenSaver()

    def error(self):
        raise OSError((self.GetError() or b"SDL error").decode(errors="replace"))

    def release(self):
        self.EnableScreenSaver()
        self.DestroyTexture(self.texture)
        self.DestroyRenderer(self.r)
        self.DestroyWindow(self.w)
        self.Quit()

    def screen(self, color):
        self.SetRenderDrawColor(self.r, *rgb(color), 255)
        self.RenderClear(self.r)

    def line(self, x, y, x2, y2, col):
        self.SetRenderDrawColor(self.r, *rgb(col), 255)
        self.RenderDrawLine(self.r, x, y, x2, y2)

    def box(self, x, y, w, h, color, rad=0, alpha=255):
        self.SetRenderDrawColor(self.r, *rgb(color), alpha)
        rad = min(w // 2, h // 2, rad)
        if h > 2 * rad:
            self.RenderFillRect(self.r, C.byref(Rect(x, y + rad, w, h - 2 * rad)))
        for j in range(rad):
            dx = rad - round(math.sqrt(rad * rad - (rad - j - 0.5) ** 2))
            self.RenderDrawLine(self.r, x + dx, y + j, x + w - 1 - dx, y + j)
            self.RenderDrawLine(
                self.r, x + dx, y + h - 1 - j, x + w - 1 - dx, y + h - 1 - j
            )

    def width(self, label, size):
        g = self.fonts[size]
        return round(sum(g.get(c, g["?"])[6] for c in label) / 64)

    def text(self, label, x, cy, sz, col, limit=0, align="left"):
        g = self.fonts[sz]
        if limit and self.width(label, sz) > limit:
            while label and self.width(label + "…", sz) > limit:
                label = label[:-1]
            label += "…"
        if align == "center":
            x -= self.width(label, sz) // 2
        if align == "right":
            x -= self.width(label, sz)
        self.SetTextureColorMod(self.texture, *rgb(col))
        px = x * 64
        for c in label:
            a, b, w, h, l, t, adv = g.get(c, g["?"])
            if w and h:
                self.RenderCopy(
                    self.r,
                    self.texture,
                    C.byref(Rect(a, b, w, h)),
                    C.byref(Rect(round(px / 64) + l, cy + round(0.36 * sz) + t, w, h)),
                )
            px += adv

    def show(self):
        self.RenderPresent(self.r)

    def screenshot(self):
        data = C.create_string_buffer(1280 * 800 * 4)
        if self.RenderReadPixels(self.r, None, self.fmt, data, 1280 * 4):
            self.error()
        return data.raw

    def actions(self):
        while self.PollEvent(self.events):
            data = self.events.raw
            kind = struct.unpack_from("<I", data)[0]
            if kind == 0x100 or (kind == 0x200 and data[12] == 14):
                yield ("quit",)
            elif kind == 0x200:
                yield ("refresh",)
            elif kind == 0x401 and data[16] == 1:
                yield ("tap", *struct.unpack_from("<ii", data, 20))
            elif kind == 0x403:
                step = struct.unpack_from("<i", data, 20)[0]
                if step:
                    yield ("page", 1 if step < 0 else -1)
            elif kind == 0x300:
                yield ("key", struct.unpack_from("<i", data, 20)[0])
            elif kind == 0x303:
                yield ("type", data[12:44].split(b"\0")[0].decode("utf8", "ignore"))
