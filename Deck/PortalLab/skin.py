# SPDX-License-Identifier: GPL-3.0-or-later
"""Deck touch UI. Built-in controls and letter badges require no external pictures."""

import ctypes as C
import math
import json
import zlib
import unicodedata
from pathlib import Path
from display import Display, Rect, rgb, I, P

ROOT = Path(__file__).resolve().parent / "assets"
BG = 0x080E1C
CARD = 0x141E31
PANEL = 0x10192A
LIFT = 0x1C2940
STROKE = 0x2A3952
TITLE = 0xF5F8FF
SUB = 0xA7B7D1
MUTED = 0x8294B1
MINT = 0x60F4D1
VIOLET = 0xBEA7FF
BLUE = 0x75C6FF
GOLD = 0xFFCD73
ROSE = 0xFF978E
DEEP = 0x0B3037
WHITE = 0xFFFFFF
COLORS = {
    "Life": 0x86DF7F,
    "Water": 0x6EC8FF,
    "Air": 0xB9E6FF,
    "Magic": 0xC197FF,
    "Undead": 0xA8AFFF,
    "Earth": 0xECAF75,
    "Fire": 0xFF9072,
    "Light": 0xFFDF90,
    "Dark": 0xAE9CFF,
    "Tech": 0xFFC368,
    "Kaos": 0xE8D0EA,
    "Adventure Pack": 0x78E5BF,
    "Magic Item": 0xCDACFF,
    "Unknown": 0xAAAEBD,
}


def norm(text):
    return "".join(
        k
        for k in unicodedata.normalize("NFKD", text).lower()
        if k.isascii() and k.isalnum()
    )


def mix(a, b, t):
    return sum(
        round(c + (d - c) * t) << s for c, d, s in zip(rgb(a), rgb(b), (16, 8, 0))
    )


class Catalog:
    def __init__(self, entries):
        data = json.loads((ROOT / "index.json").read_text("utf8"))
        names = {k[2:]: v for k, v in reversed(list(data["figures"].items()))}
        self.badges = data["badges"]
        self.bosses = {v["id"]: v for v in data["bosses"]}
        self.pics = {}
        for f in entries:
            k = norm(f.name)
            self.pics[id(f)] = data["figures"].get(f"{f.game}|" + k, names.get(k, {}))

    def card(self, f, book):
        item = self.pics.get(id(f), {})
        el = item.get("element", "Unknown")
        badge = self.badges.get(norm(el), "elements/magic-item")
        boss = self.bosses.get(
            book.note(f) if book and f.kind == "Trap" else item.get("boss")
        )
        art = (
            boss["art"]
            if boss
            else badge
            if item.get("boss")
            else item.get("art", badge)
        )
        name = boss["name"] if boss else f.name
        return name, el, art, badge, bool(boss)


class Canvas(Display):
    def __init__(self, test=False):
        super().__init__(test)
        self.alpha = self.sdl.SDL_SetTextureAlphaMod
        self.alpha.argtypes = [P, C.c_uint8]
        self.alpha.restype = I
        self.corners = {}
        self.icons = {}
        masks = zlib.decompress((ROOT / "ui.dat").read_bytes())
        for i, name in enumerate(json.loads((ROOT / "ui.json").read_text())):
            self.icons[name] = self.mask(96, 96, masks[i * 9216 : (i + 1) * 9216])
        self.errors = []

    def release(self):
        for tex in list(self.corners.values()) + list(self.icons.values()):
            self.DestroyTexture(tex)
        super().release()

    def surface(self, w, h, pixel):
        if len(pixel) != w * h * 4 or not 1 <= w <= 1024 or not 1 <= h <= 1024:
            raise ValueError("Invalid UI texture")
        surf = self.CreateTexture(self.r, self.fmt, 0, w, h)
        if not surf or self.UpdateTexture(surf, None, pixel, w * 4):
            self.error()
        self.SetTextureBlendMode(surf, 1)
        return surf

    def mask(self, w, h, a):
        rgba = bytearray(b"\xff") * (w * h * 4)
        rgba[3::4] = a
        return self.surface(w, h, bytes(rgba))

    def blit(self, tex, x, y, w, h, col=WHITE, alpha=255):
        self.SetTextureColorMod(tex, *rgb(col))
        self.alpha(tex, alpha)
        self.RenderCopy(
            self.r, tex, None, C.byref(Rect(int(x), int(y), int(w), int(h)))
        )

    def art(self, name, x, y, size, opacity=255):
        cx, cy, r = x + size // 2, y + size // 2, size // 2
        if name == "brand":
            self.dot(cx, cy, r, DEEP)
            self.icon("trap", cx, cy, int(0.74 * size), MINT, opacity)
            return
        group, _, value = name.partition("/")
        color = COLORS.get(value, VIOLET)
        self.dot(cx, cy, r, mix(PANEL, color, 0.17))
        initials = (
            "".join(word[0] for word in value.split() if word.lower() != "the")[
                :2
            ].upper()
            if group == "villain"
            else value[:2].upper()
        )
        self.center(
            initials or "?",
            cx,
            cy,
            26 if size > 55 else 16 if size > 32 else 13,
            color,
            size - 3,
        )

    def icon(self, name, cx, cy, size, tint=TITLE, opacity=255):
        self.blit(
            self.icons[name], cx - size // 2, cy - size // 2, size, size, tint, opacity
        )

    def glow(self, cx, cy, w, h, c, alpha=60):
        self.blit(self.icons["glow"], cx - w // 2, cy - h // 2, w, h, c, alpha)

    def box(self, x, y, w, h, color, rad=0, alpha=255):
        if w < 1 or h < 1:
            return
        r = min(rad, w // 2, h // 2)
        if not r:
            return super().box(x, y, w, h, color, 0, alpha)
        # 9-slice mask with antialiased corners. Constant memory per corner radius.
        n = 2 * r + 1
        if r not in self.corners:
            a = bytearray([255]) * (n * n)
            for i in range(r):
                for j in range(r):
                    fac = max(
                        0.0, min(1.0, r + 0.5 - math.hypot(r - i - 0.5, r - j - 0.5))
                    )
                    val = round(255 * fac)
                    a[i * n + j] = a[i * n + n - j - 1] = a[(n - i - 1) * n + j] = a[
                        (n - i - 1) * n + n - j - 1
                    ] = val
            self.corners[r] = self.mask(n, n, a)
        tex = self.corners[r]
        self.SetTextureColorMod(tex, *rgb(color))
        self.alpha(tex, alpha)
        for sy, sh, ty, th in (
            (0, r, y, r),
            (r, 1, y + r, h - 2 * r),
            (r + 1, r, y + h - r, r),
        ):
            if th < 1:
                continue
            for sx, sw, tx, tw in (
                (0, r, x, r),
                (r, 1, x + r, w - 2 * r),
                (r + 1, r, x + w - r, r),
            ):
                if tw > 0:
                    self.RenderCopy(
                        self.r,
                        tex,
                        C.byref(Rect(sx, sy, sw, sh)),
                        C.byref(Rect(tx, ty, tw, th)),
                    )

    def panel(self, x, y, w, h, fill=CARD, edge=STROKE, r=18, thick=1):
        if edge:
            self.box(x, y, w, h, edge, r)
            self.box(
                x + thick,
                y + thick,
                w - 2 * thick,
                h - 2 * thick,
                fill,
                max(0, r - thick),
            )
        else:
            self.box(x, y, w, h, fill, r)

    def dot(self, x, y, r, color):
        self.box(x - r, y - r, r * 2, r * 2, color, r)

    def badge(self, name, x, y, size, bg=CARD):
        self.dot(x, y, size // 2 + 2, bg)
        self.art(name, x - size // 2, y - size // 2, size)

    def portrait(self, pic, x, y, size, badge=0, bg=CARD):
        name, element, path, icon, boss = pic
        tint = COLORS.get(element)
        if tint is None or element == "Unknown":
            tint = (MINT, VIOLET, BLUE, GOLD, ROSE)[sum(map(ord, name)) % 5]
        cx, cy = x + size // 2, y + size // 2
        self.dot(cx, cy, size // 2 - 1, mix(CARD, tint, 0.24))
        self.dot(cx, cy, int(size * 0.45), mix(BG, tint, 0.125))
        if path == "trap" and not boss:
            self.icon("trap", cx, cy, int(size * 0.55), tint)
        else:
            monogram = "".join(
                word[0] for word in name.split() if word.lower() != "the"
            )[:2].upper()
            k = 54 if size >= 135 else 30 if size >= 76 else 21 if size >= 54 else 16
            self.center(monogram or "?", cx, cy, k, tint, int(size * 0.83))
        if badge and element != "Unknown":
            self.badge(icon, x + size - badge // 3, y + size - badge // 3, badge, bg)

    def label(self, txt, x, cy, sz=18, col=TITLE, limit=0, align="left"):
        self.text(txt, x, cy, sz, col, limit, align)

    def center(self, txt, x, cy, sz=18, col=TITLE, limit=0):
        self.text(txt, x, cy, sz, col, limit, "center")

    def split(self, text, size, limit):
        rows = []
        row = ""
        for word in text.split():
            trial = (row + " " + word).strip()
            if row and self.width(trial, size) > limit:
                rows.append(row)
                row = word
            else:
                row = trial
        if row:
            rows.append(row)
        return rows

    def paragraph(
        self, txt, x, y, w, sz=18, col=SUB, leading=26, lines=3, align="left"
    ):
        rows = self.split(txt, sz, w)
        for j, row in enumerate(rows[:lines]):
            if j == lines - 1 and len(rows) > lines:
                row += "…"
            self.text(row, x, y + j * leading, sz, col, w, align)

    def fit(self, txt, x, cy, w, sizes=(20, 19, 17), col=TITLE, align="left"):
        sz = next((v for v in sizes if self.width(txt, v) <= w), sizes[-1])
        self.text(txt, x, cy, sz, col, w, align)
