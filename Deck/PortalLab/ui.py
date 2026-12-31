# SPDX-License-Identifier: GPL-3.0-or-later
"""Portal Lab v1.0. All the touch and network actions run on the same thread."""

import time
import re
import segno
from skin import (
    Canvas,
    Catalog,
    TITLE,
    WHITE,
    BG,
    PANEL,
    CARD,
    LIFT,
    STROKE,
    MINT,
    VIOLET,
    BLUE,
    GOLD,
    ROSE,
    DEEP,
    SUB,
    MUTED,
    COLORS,
    mix,
    norm,
)
from library import SLOTS
from savebook import WORDS
from bridge import PickerBridge, Remote, wifi_addresses
from upgrade import prior_folder, transfer

GAMES = (
    "All games",
    "Spyro’s Adventure",
    "Giants",
    "SWAP Force",
    "Trap Team",
    "SuperChargers",
    "Imaginators",
)
TYPES = {
    "Trap": "Traps",
    "Top": "Halves",
    "Bottom": "Halves",
    "Vehicle": "Vehicles",
    "Crystal": "Crystals",
    "Item": "Items",
}


def short(name):
    m = re.fullmatch(r".+ \(([^)]+)\)", name)
    return m[1] if m and name.split()[0] in COLORS else name


def date(ts):
    try:
        return time.strftime("%d %b %Y  ·  %H:%M:%S", time.localtime(ts))
    except (ValueError, OverflowError, OSError):
        return "Saved version"


class Picker:
    def __init__(self, p, test=False):
        self.p = p
        self.d = Canvas(test)
        self.cat = Catalog(p.entries)
        self.bridge = PickerBridge(p)
        self.remote = None
        self.pairerror = ""
        self.qr = None
        self.layer = "" if p.save_profile else "profiles"
        self.old = prior_folder(p)
        self.game = 4 if any(f.game == 4 for f in p.entries) else 0
        self.category = "All"
        self.element = ""
        self.player = 0
        self.query = ""
        self.page = 0
        self.pending = None
        self.detail = None
        self.hist = 0
        self.running = True
        self.buttons = []
        self.dirty = True
        self.toast = ""
        self.until = 0
        self.last_query = None
        self.listed = []
        self.pages = 1
        self.fields = [
            norm(f.name + " " + f.kind + " " + self.cat.card(f, None)[1])
            for f in p.entries
        ]
        self.featured = list(range(len(p.entries)))
        self.counts = [sum(g == 0 or f.game == g for f in p.entries) for g in range(7)]
        self.drawn = None
        self.before = ""

    def release(self):
        self.disconnect()
        self.d.release()

    def disconnect(self):
        if self.remote:
            self.remote.stop()
        self.remote = None
        self.qr = None
        self.pairerror = ""

    def info(self):
        return self.remote.info() if self.remote else ("", False, False, self.pairerror)

    def pair(self):
        self.disconnect()
        try:
            ips = wifi_addresses()
            if not ips:
                self.pairerror = (
                    "Connect the Deck to a private Wi-Fi network and try again."
                )
                return
            self.remote = Remote(self.bridge, ips[0])
            self.remote.start()
        except (OSError, ValueError, RuntimeError):
            self.disconnect()
            self.pairerror = "Could not start pairing. Check your Wi-Fi and try again."

    def pop(self, layer):
        self.layer = layer
        self.bridge.paused = layer == "confirm"
        self.dirty = True
        if layer != "confirm":
            self.pending = None

    def hint(self, msg, col=MINT):
        self.toast = msg
        self.toastc = col
        self.until = time.monotonic() + 2.8
        self.dirty = True

    def touch(self, key, x, y, w, h):
        if key is not None:
            self.buttons.append((x, y, w, h, key))

    def button(
        self, key, label, x, y, w, h=50, fg=TITLE, bg=LIFT, ico=None, sz=17, r=14
    ):
        d = self.d
        cx = x + w // 2
        cy = y + h // 2
        if bg:
            d.box(x, y, w, h, bg, r)
        if key is None:
            fg = MUTED
        width = min(d.width(label, sz), w - 50) if label else 0
        if ico:
            d.icon(
                ico, cx - (width + 9) // 2 if label else cx, cy, 22 if label else 24, fg
            )
        if label:
            d.center(
                label, cx + (16 if ico else 0), cy, sz, fg, w - (44 if ico else 16)
            )
        self.touch(key, x, y, w, h)

    def closebtn(self, x=1200, y=24):
        self.button("back", "", x, y, 48, 48, SUB, LIFT, "close", r=24)

    def frame(self):
        d = self.d
        self.buttons = []
        self.dirty = False
        d.screen(BG)
        self.s = self.bridge.state()
        self.drawn = self.s["rev"]
        d.glow(250, 20, 1100, 600, 0x235274, 48)
        d.glow(1140, 710, 870, 790, 0x493280, 35)
        if self.layer == "confirm":
            self.confirm_view()
        elif self.layer == "profiles":
            self.profiles()
        elif self.layer == "phone":
            self.phone()
        elif self.layer == "settings":
            self.settings()
        elif self.layer == "details":
            self.details()
        elif self.layer == "history":
            self.history()
        elif self.layer == "search":
            self.keyboard()
        elif self.layer in ("games", "filters"):
            self.filters()
        elif self.layer == "saves":
            self.saves()
        else:
            self.home()
        if self.toast and self.until > time.monotonic():
            w = min(1140, d.width(self.toast, 19) + 76)
            d.panel(640 - w // 2, 710, w, 63, 0x091427, self.toastc, 18, 2)
            d.center(self.toast, 640, 741, 19, self.toastc, w - 30)
        if not d.test:
            d.show()

    def brand(self, x=26, y=18):
        d = self.d
        d.art("brand", x, y, 50)
        d.text("Portal Lab", x + 62, y + 25, 28, TITLE)
        d.box(x + 211, y + 11, 54, 28, DEEP, 10)
        d.center("v1.0", x + 238, y + 25, 15, MINT)

    def top(self):
        d = self.d
        p = self.p
        self.brand()
        col = (
            ROSE
            if p.problem
            else GOLD
            if p.preview or self.s["saving"]
            else MINT
            if self.s["ready"]
            else SUB
        )
        d.box(316, 22, 1, 42, STROKE)
        d.dot(344, 43, 5, col)
        d.text(
            "Save error" if p.problem else "Saving…" if self.s["saving"] else p.state,
            360,
            43,
            18,
            col,
            190,
        )
        self.button(
            "saves",
            p.save_profile if not p.preview else "Saves",
            558,
            18,
            162,
            50,
            SUB,
            PANEL,
            "group" if p.save_profile == "Co-op" else "person",
        )
        linked = self.info()[1]
        self.button(
            "phone",
            "Connected" if linked else "Phone",
            730,
            18,
            160,
            50,
            MINT if linked else TITLE,
            DEEP if linked else LIFT,
            "linked" if linked else "phone",
        )
        busy = p.stopping or p.closing
        if p.preview:
            self.button(
                "settings", "USB disabled", 900, 18, 222, 50, GOLD, 0x30293A, "usb"
            )
        elif p.child:
            self.button(
                None if busy else "stop",
                "Checking…" if busy else "Stop USB",
                900,
                18,
                222,
                50,
                ROSE,
                0x392136,
                "usb",
                19,
            )
        else:
            self.button("start", "Start USB", 900, 18, 222, 50, BG, MINT, "usb", 19)
        self.button("settings", "", 1134, 18, 54, 50, SUB, LIFT, "settings")
        self.button("exit", "", 1198, 18, 54, 50, SUB, LIFT, "power")
        d.box(26, 86, 1228, 1, STROKE)

    def listing(self):
        p = self.p
        b = p.book
        q = norm(self.query)
        sig = self.game, self.category, self.element, q, b.change if b else 0
        if sig != self.last_query:
            self.last_query = sig
            result = []
            for n in self.featured:
                f = p.entries[n]
                if self.game and self.game != f.game:
                    continue
                if self.category == "Saved":
                    if f.identity not in b.saves and f.identity not in b.health:
                        continue
                elif self.category == "Favorites":
                    if f.identity not in b.stars:
                        continue
                elif self.category not in ("All", TYPES.get(f.kind, "Figures")):
                    continue
                if self.element and self.element != self.cat.card(f, b)[1]:
                    continue
                if (
                    q
                    and q not in self.fields[n]
                    and (f.kind != "Trap" or q not in norm(self.cat.card(f, b)[0]))
                ):
                    continue
                result.append(n)
            if self.category == "Saved":
                result.sort(
                    key=lambda i: b.saves.get(p.entries[i].identity, {}).get("when", 0),
                    reverse=True,
                )
            self.listed = result
        self.pages = max(1, (len(self.listed) + 7) // 8)
        self.page = min(max(0, self.page), self.pages - 1)
        return self.listed

    def home(self):
        d = self.d
        p = self.p
        self.top()
        rows = self.listing()
        label = GAMES[self.game]
        d.text(label, 28, 132, 30, TITLE)
        end = 28 + d.width(label, 30)
        d.icon("down", end + 21, 133, 23, MINT)
        d.text(str(len(rows)), end + 49, 133, 19, SUB)
        self.touch("games", 22, 99, 405, 63)
        d.panel(434, 105, 408, 52, PANEL, STROKE, 16)
        d.icon("search", 462, 131, 22, SUB)
        d.text(
            self.query or "Search by name or element",
            485,
            131,
            17,
            TITLE if self.query else MUTED,
            300,
        )
        self.touch("search", 434, 105, 408, 52)
        if self.query:
            self.button("clear", "", 791, 107, 48, 48, SUB, PANEL, "close")
        lead = ["All", "Figures", "Traps", "Saved", "Favorites"]
        x = 28
        for label, w, ico in zip(
            lead, [73, 138, 125, 133, 166], [None, "person", "trap", "saved", "star"]
        ):
            active = self.category == label
            self.button(
                ("category", label),
                label,
                x,
                172,
                w,
                46,
                BG if active else SUB,
                MINT if active else CARD,
                ico,
                17,
                14,
            )
            x += 9 + w
        extra = self.category if self.category not in lead else self.element
        self.button(
            "filters",
            extra or "More",
            x,
            172,
            842 - x,
            46,
            VIOLET if extra else SUB,
            0x30284A if extra else CARD,
            "filter",
            16,
        )
        for k, n in enumerate(rows[self.page * 8 : self.page * 8 + 8]):
            self.tile(n, 28 + k % 4 * 206, 233 + k // 4 * 229)
        if not rows:
            d.icon("search", 435, 365, 43, VIOLET)
            d.center(
                "No matches here" if p.entries else "Your library is empty",
                435,
                425,
                26,
            )
            d.center(
                "Try a different search or open every game folder."
                if p.entries
                else "Add your own backups to Deck/Dumps and reopen Portal Lab.",
                435,
                466,
                18,
                SUB,
            )
            self.button(
                "reset", "Show all games", 306, 505, 258, 54, BG, MINT, "grid", 18
            )
        self.button(
            "first" if self.page else None, "", 28, 699, 55, 49, TITLE, CARD, "first"
        )
        self.button(
            "prev" if self.page else None, "", 92, 699, 72, 49, TITLE, LIFT, "back"
        )
        d.center(f"Page   {self.page + 1}   /   {self.pages}", 435, 722, 18, SUB)
        self.button(
            "next" if self.page + 1 < self.pages else None,
            "",
            706,
            699,
            72,
            49,
            TITLE,
            LIFT,
            "next",
        )
        self.button(
            "last" if self.page + 1 < self.pages else None,
            "",
            787,
            699,
            55,
            49,
            TITLE,
            CARD,
            "last",
        )
        self.slots()
        if (
            p.problem
            or p.state in ("USB error", "Disconnected")
            or (
                not p.child
                and not p.preview
                and p.tip.startswith(
                    (
                        "Cannot",
                        "Could",
                        "USB",
                        "Check",
                        "Authorization",
                        "Unable",
                        "No desktop",
                    )
                )
            )
        ):
            d.text(p.problem or p.tip, 28, 773, 16, ROSE, 1196)
            self.touch("saves" if p.problem else "settings", 20, 749, 1240, 50)
        else:
            d.icon("info", 39, 773, 18, MUTED)
            txt = (
                "Preview only   ·   Changes last until you exit"
                if p.preview
                else (
                    "Approve the SteamOS prompt on your Deck."
                    if p.state == "Starting"
                    else self.s["gate"]
                )
                or "Tap a card to place it. Tap its info button for saves and labels."
            )
            d.text(txt, 57, 773, 16, GOLD if self.s["saving"] else SUB, 790)
            d.text(
                f"{len(p.entries):,} in collection   ·   "
                + str(p.count_writes)
                + " USB writes",
                1251,
                773,
                15,
                MUTED,
                385,
                "right",
            )

    def tile(self, n, x, y):
        d = self.d
        p = self.p
        b = p.book
        f = p.entries[n]
        pic = self.cat.card(f, b)
        name, el, path, badge, boss = pic
        tint = COLORS.get(el, MINT)
        active = n in self.s["slots"]
        loved = f.identity in b.stars
        fill = mix(CARD, tint, 0.065)
        d.panel(
            x,
            y,
            196,
            215,
            fill,
            MINT if active else mix(CARD, tint, 0.21),
            20,
            2 if active else 1,
        )
        d.glow(x + 98, y + 78, 196, 153, tint, 48)
        self.touch(("pick", n), x, y, 196, 215)
        size = 123 if path == badge else 138
        d.portrait(pic, x + 98 - size // 2, y + 80 - size // 2, size, 35, fill)
        for j, icon in enumerate(("info", "star-full" if loved else "star")):
            cx = x + (22 if j == 0 else 174)
            cy = y + 24
            d.dot(cx, cy, 17, 0x0F192A)
            d.icon(icon, cx, cy, 20, GOLD if j and loved else SUB)
            self.touch(("detail" if not j else "star", n), cx - 22, cy - 23, 44, 47)
        d.fit(short(name), x + 98, y + 171, 179, (20, 19, 17, 15), TITLE, "center")
        sub = (
            (el + "  ·  " + ("Villain" if boss else f.kind))
            if el not in ("Unknown", f.kind, "Magic Item")
            else f.kind
        )
        if active:
            sub = SLOTS[self.s["slots"].index(n)] + "  ·  On portal"
            tint = MINT
        if f.identity in b.health:
            sub = "Check save"
            tint = ROSE
        if b.unconfirmed(f):
            sub = "Check label"
            tint = GOLD
        d.center(sub, x + 98, y + 196, 15, tint, 179)
        if f.identity in b.saves:
            d.dot(x + 22, y + 133, 15, 0x0D2830)
            d.icon("saved", x + 22, y + 133, 19, MINT)

    def slots(self):
        d = self.d
        p = self.p
        d.panel(865, 105, 389, 643, PANEL, STROKE, 24)
        d.text("On the portal", 886, 142, 24, TITLE)
        n = sum(f is not None for f in p.tag)
        d.text(str(n) + " placed", 1232, 142, 16, MINT if n else MUTED, 112, "right")
        for i, y, h, ico, tint in [
            (0, 179, 107, "person", MINT),
            (1, 296, 107, "person", VIOLET),
            (4, 417, 78, "trap", GOLD),
            (5, 505, 78, "item", BLUE),
            (6, 593, 78, "car", SUB),
        ]:
            active = self.player == i
            f = p.tag[i]
            bottom = p.tag[i + 2] if i < 2 else None
            fill = mix(CARD, tint, 0.10) if active else CARD
            d.panel(
                880, y, 359, h, fill, tint if active else STROKE, 18, 2 if active else 1
            )
            cy = y + h // 2
            size = 72 if i < 2 else 54
            cx = 898 + size // 2
            tx = 898 + size + 14
            if i < 2:
                self.touch(("player", i), 880, y, 359, h)
            elif not f:
                self.touch(("empty", i), 880, y, 359, h)
            if f:
                pic = self.cat.card(f, p.book)
                d.portrait(pic, cx - size // 2, cy - size // 2, size, 23, fill)
                self.touch(
                    ("detail", self.bridge.index[id(f)]), 887, y + 5, size + 20, h - 10
                )
            else:
                d.dot(cx, cy, size // 2, mix(fill, tint, 0.09))
                d.icon(ico, cx, cy, 29, tint if active or i >= 2 else MUTED)
            label = SLOTS[i]
            if active:
                label += "   ·   Selected"
            d.text(
                label,
                tx,
                y + (23 if i < 2 else 23),
                15,
                tint if active or i >= 2 else SUB,
            )
            if f:
                title = short(pic[0])
                if bottom:
                    title = (
                        f.name.removesuffix(" Top")
                        + " + "
                        + bottom.name.removesuffix(" Bottom")
                    )
                d.fit(
                    title,
                    tx,
                    cy + (0 if i < 2 else 12),
                    1214 - tx - 27,
                    (20, 18, 17, 15),
                    TITLE,
                )
                if i >= 2:
                    self.touch(("detail", self.bridge.index[id(f)]), 880, y, 297, h)
                if i < 2:
                    info = (
                        "Choose a bottom"
                        if f.kind == "Top" and not bottom
                        else p.phase[i] or "Placed"
                    )
                    if p.verified[i] and p.writes[i]:
                        info = "Saved   ·   " + str(p.writes[i]) + " writes"
                    if bottom:
                        info = "View bottom  →"
                        self.touch(
                            ("detail", self.bridge.index[id(bottom)]),
                            tx,
                            y + 67,
                            190,
                            40,
                        )
                    d.text(info, tx, y + 82, 15, MINT if p.verified[i] else SUB, 190)
                self.button(
                    ("remove", i),
                    "",
                    1188,
                    cy - 22,
                    44,
                    44,
                    SUB,
                    mix(fill, STROKE, 0.65),
                    "minus",
                    r=22,
                )
            else:
                d.text(
                    "Choose a figure"
                    if active
                    else "Tap to select"
                    if i < 2
                    else "Empty",
                    tx,
                    cy + (5 if i < 2 else 12),
                    18,
                    TITLE if active else MUTED,
                )
                if i < 2:
                    d.icon(
                        "check" if active else "plus",
                        1208,
                        cy,
                        23,
                        tint if active else MUTED,
                    )
                else:
                    d.icon("plus", 1208, cy, 21, MUTED)
        self.button(
            "saves",
            "Check saves" if p.problem else "Saves   ·   " + str(len(p.book.saves)),
            881,
            684,
            357,
            49,
            ROSE if p.problem else MINT,
            DEEP,
            "save",
            17,
        )

    def headline(self, title, subtitle=""):
        d = self.d
        self.closebtn()
        d.text(title, 50, 53, 32, TITLE, 1110)
        if subtitle:
            d.text(subtitle, 52, 98, 19, SUB, 1150)
        d.box(48, 130, 1184, 1, STROKE)

    def profiles(self):
        d = self.d
        p = self.p
        self.brand(42, 32)
        self.button("exit", "Exit", 1107, 33, 125, 51, SUB, CARD, "power")
        d.glow(615, 75, 1200, 530, 0x307599, 40)
        d.center("Choose a profile", 640, 142, 44)
        d.center(
            "Each profile keeps its own figure progress, traps and favorites on this Deck.",
            640,
            199,
            20,
            SUB,
        )
        for i, col in enumerate((MINT, VIOLET)):
            x = 101 + 552 * i
            cx = x + 263
            name = ("Personal", "Co-op")[i]
            d.panel(x, 250, 526, 375, mix(PANEL, col, 0.043), mix(CARD, col, 0.34), 28)
            d.glow(cx, 360, 516, 212, col, 56)
            featured = self.featured[:2] if i else self.featured[:1]
            if not featured:
                d.icon("group" if i else "person", cx, 358, 100, col)
            for j, n in enumerate(featured):
                dx = cx - 80 + (-68 + 136 * j if i else 0)
                d.box(dx - 5, 278, 170, 170, mix(CARD, col, 0.36), 28)
                d.portrait(self.cat.card(p.entries[n], None), dx, 283, 160, 0)
            d.center(name, cx, 485, 32, TITLE)
            d.center(
                "For your own adventure" if i == 0 else "For playing with a friend",
                cx,
                525,
                18,
                SUB,
            )
            self.button(
                ("profile", name),
                "Open " + name,
                x + 45,
                551,
                436,
                53,
                BG,
                col,
                "person" if i == 0 else "group",
                19,
            )
            self.touch(("profile", name), x, 250, 526, 375)
        if self.old:
            self.button(
                "migrate",
                "Copy earlier saves",
                470,
                649,
                340,
                54,
                TITLE,
                LIFT,
                "save",
                18,
            )
        else:
            d.center(
                f"{len(p.entries):,} figures and accessories   ·   Originals stay untouched",
                640,
                681,
                18,
                MUTED,
            )
        d.center("Choose your PS5 save separately in the game.", 640, 748, 17, SUB)

    def phone(self):
        d = self.d
        code, linked, paired, error = self.info()
        self.headline(
            "iPhone remote",
            "Use the same home Wi-Fi on both devices. Keep the Steam Deck connected to the PS5 by USB.",
        )
        d.panel(49, 159, 507, 540, PANEL, STROKE, 28)
        if code and not paired:
            if not self.qr or self.qr[0] != code:
                self.qr = (
                    code,
                    segno.make_qr(code, error="M", boost_error=False).matrix,
                )
            matrix = self.qr[1]
            n = len(matrix)
            scale = 436 // (n + 8)
            d.box(84, 186, 436, 436, WHITE, 20)
            x0 = 302 - n * scale // 2
            y0 = 404 - n * scale // 2
            for y, row in enumerate(matrix):
                a = None
                for x in range(n + 1):
                    if x < n and row[x]:
                        if a is None:
                            a = x
                    elif a is not None:
                        d.box(
                            x0 + a * scale,
                            y0 + y * scale,
                            (x - a) * scale,
                            scale,
                            0x081525,
                        )
                        a = None
            left = max(0, int(self.remote.expires - time.monotonic()))
            d.center(
                f"Private code   ·   {left // 60}:{left % 60:02d} left",
                302,
                660,
                19,
                MINT,
            )
        else:
            c = MINT if linked else GOLD if error else VIOLET
            d.glow(302, 358, 489, 466, c, 58)
            d.dot(302, 365, 118, mix(PANEL, c, 0.085))
            d.icon(
                "linked"
                if linked
                else "warn"
                if error
                else "phone"
                if paired
                else "qr",
                302,
                365,
                103,
                c,
            )
            msg = (
                "iPhone connected"
                if linked
                else "Waiting for iPhone"
                if paired
                else "Pairing unavailable"
                if error
                else "Preparing code…"
                if self.remote
                else "Ready to pair"
            )
            d.center(msg, 302, 548, 28, c)
            d.paragraph(
                error
                or (
                    "Your figures stay on the Deck."
                    if paired
                    else "Your QR code will appear here."
                ),
                302,
                600,
                437,
                17,
                SUB,
                25,
                3,
                "center",
            )
        x = 614
        d.text("Control your portal", x, 211, 32, TITLE)
        steps = [
            (
                "Open Portal Lab on iPhone",
                "Tap Scan Deck code and allow camera access.",
            ),
            (
                "Scan the code",
                "Allow Local Network access. Only one iPhone can use this code.",
            ),
            (
                "Choose a player",
                "Tap a figure to place it. Tapping the icon opens details, saves and villain labels.",
            ),
        ]
        if paired:
            steps = [
                (
                    "Your Deck keeps the library",
                    "Both screens share slots, favorites and the current profile.",
                ),
                (
                    "Switch figures during play",
                    "Wait for the game to finish saving first. Keep USB running while switching.",
                ),
                (
                    "When you finish",
                    "Turn off the remote here to end pairing. Your USB connection stays active.",
                ),
            ]
        for i, (head, txt) in enumerate(steps):
            y = 290 + i * 105
            d.dot(x + 18, y, 18, DEEP)
            d.center(str(i + 1), x + 18, y, 17, MINT)
            d.text(head, x + 58, y, 20, TITLE)
            d.paragraph(txt, x + 58, y + 33, 525, 17, SUB, 23, 2)
        if self.remote or error:
            self.button("renew", "New code", x, 620, 267, 59, TITLE, LIFT, "qr", 19)
            self.button(
                "off", "Remote off", 895, 620, 300, 59, ROSE, 0x392136, "power", 19
            )
        else:
            self.button("pair", "Pair iPhone", x, 620, 580, 59, BG, MINT, "qr", 20)
        d.center(
            "You can close this panel while the remote is connected.",
            640,
            747,
            17,
            MUTED,
        )

    def details(self):
        d = self.d
        p = self.p
        b = p.book
        n = self.detail
        f = p.entries[n]
        pic = self.cat.card(f, b)
        name, el, path, badge, boss = pic
        tint = COLORS.get(el, MINT)
        self.headline(
            "Trap details" if f.kind == "Trap" else "Figure details",
            f.name + "   ·   " + GAMES[f.game],
        )
        loved = f.identity in b.stars
        self.button(
            ("star", n),
            "Favorite" if not loved else "Favorited",
            970,
            27,
            204,
            49,
            GOLD,
            LIFT,
            "star-full" if loved else "star",
        )
        active = self.s["slots"].index(n) if n in self.s["slots"] else None
        dest = f.role(self.player)
        d.panel(48, 155, 436, 589, mix(PANEL, tint, 0.055), mix(STROKE, tint, 0.3), 26)
        d.glow(266, 326, 430, 344, tint, 67)
        d.portrait(pic, 134, 188, 264, 59, CARD)
        d.fit(short(name), 266, 507, 398, (30, 28, 24, 21, 19), TITLE, "center")
        d.center(el + "   ·   " + f.kind, 266, 552, 20, tint, 380)
        if active is not None:
            slot = active - 2 if active in (2, 3) else active
            self.button(
                ("remove", slot),
                "Remove " + SLOTS[slot],
                76,
                649,
                380,
                63,
                ROSE,
                0x392136,
                "minus",
                20,
            )
            d.center(
                SLOTS[active] + "   ·   " + (p.phase[active] or "Placed"),
                266,
                603,
                18,
                MINT,
            )
        else:
            if dest < 4:
                for i, col in enumerate((MINT, VIOLET)):
                    sel = self.player == i
                    self.button(
                        ("player", i),
                        SLOTS[i],
                        76 + 195 * i,
                        584,
                        185,
                        48,
                        BG if sel else SUB,
                        col if sel else LIFT,
                        "check" if sel else None,
                    )
            self.button(
                ("activate", n),
                "Place  ·  " + SLOTS[dest],
                76,
                649,
                380,
                63,
                BG if not self.s["gate"] else SUB,
                MINT if not self.s["gate"] else LIFT,
                "plus",
                20,
            )
        x = 514
        w = 718
        d.panel(x, 155, w, 208, PANEL, STROKE, 22)
        d.text("Progress   ·   " + p.save_profile, x + 26, 195, 23, TITLE)
        rec = b.saves.get(f.identity)
        if rec:
            status = (
                date(rec["when"])
                + f"   ·   {rec['versions']} version"
                + ("s" if rec["versions"] != 1 else "")
            )
        else:
            status = "Your original figure is ready to use."
        if p.preview:
            status = "Preview only. No changes will be saved."
        if f.identity in b.health:
            status = "Check the working copy in Progress."
        d.text(status, x + 26, 239, 18, ROSE if f.identity in b.health else SUB, 661)
        self.button(
            "history" if rec else None,
            "History",
            x + 26,
            283,
            198,
            54,
            TITLE,
            LIFT,
            "clock",
            18,
        )
        if active is not None:
            keep = not p.preview and self.s["checked"][active] and not self.s["gate"]
            self.button(
                ("keep", n) if keep else None,
                "Keep a copy",
                x + 235,
                283,
                208,
                54,
                MINT,
                DEEP if keep else LIFT,
                "save",
                18,
            )
            d.text(
                str(p.writes[active])
                + " writes  ·  "
                + ("Verified" if p.verified[active] else "Waiting"),
                x + 460,
                310,
                16,
                MINT if p.verified[active] else SUB,
                239,
            )
        elif rec:
            d.text("Place to resume this version.", x + 247, 310, 17, MINT)
        if f.kind == "Trap":
            opts = WORDS.get(f.name, {}).get("choices", [])
            d.text("Villain label", x, 405, 23, TITLE)
            self.button(
                ("label", ""),
                "Clear label",
                x + 534,
                383,
                183,
                45,
                SUB,
                LIFT,
                "trap",
                16,
            )
            d.text(
                "Choose the villain shown on TV. This changes only the displayed name.",
                x,
                449,
                17,
                GOLD if b.unconfirmed(f) else SUB,
                714,
            )
            for i, bid in enumerate(opts):
                opt = self.cat.bosses[bid]
                chosen = b.note(f) == bid
                xx = x + (i % 4) * 182
                yy = 478 + i // 4 * 134
                d.panel(
                    xx,
                    yy,
                    171,
                    124,
                    DEEP if chosen else CARD,
                    MINT if chosen else STROKE,
                    16,
                    2 if chosen else 1,
                )
                d.art(opt["art"], xx + 47, yy + 9, 76)
                d.fit(
                    opt["name"],
                    xx + 86,
                    yy + 103,
                    161,
                    (17, 15, 14),
                    MINT if chosen else TITLE,
                    "center",
                )
                if chosen:
                    d.icon("verified", xx + 148, yy + 26, 22, MINT)
                self.touch(("label", bid), xx, yy, 171, 124)
        else:
            d.panel(x, 390, w, 354, PANEL, STROKE, 22)
            for i, (ico, txt, desc, col) in enumerate(
                [
                    (
                        "save",
                        "Automatic saves",
                        "The Deck keeps a separate working copy when the game writes progress.",
                        MINT,
                    ),
                    (
                        "verified",
                        "Verified before removal",
                        "Wait for the TV to finish saving. The Deck checks the figure again before a swap.",
                        BLUE,
                    ),
                    (
                        "clock",
                        "Previous versions",
                        "Close the game and stop USB to restore a previous save from History.",
                        VIOLET,
                    ),
                ]
            ):
                y = 439 + i * 103
                d.dot(x + 54, y + 10, 25, mix(PANEL, col, 0.12))
                d.icon(ico, x + 54, y + 10, 28, col)
                d.text(txt, x + 102, y, 19, TITLE)
                d.paragraph(desc, x + 102, y + 30, 565, 17, SUB, 23, 2)
        d.text(
            ("" if f.kind == "Trap" and self.s["can_label"] else self.s["gate"])
            or (
                "A label can be set after the game saves a trap."
                if f.kind == "Trap" and not rec and not p.preview and not boss
                else ""
            ),
            50,
            772,
            17,
            GOLD,
            1180,
        )

    def saves(self):
        d = self.d
        p = self.p
        b = p.book
        self.headline(
            "Saves   ·   " + p.save_profile,
            "Select a figure to see its writes, keep a copy or view previous versions.",
        )
        d.panel(48, 151, 762, 585, PANEL, STROKE, 26)
        active = [(i, f) for i, f in enumerate(p.tag) if f is not None]
        d.text("Live figures", 78, 192, 23, TITLE)
        d.text(str(p.count_writes) + " USB writes", 778, 192, 17, MINT, 260, "right")
        if not active:
            d.icon("save", 429, 376, 58, VIOLET)
            d.center("Nothing on the portal", 429, 452, 24)
            d.center("Place a figure to follow its progress here.", 429, 495, 18, SUB)
        for k, (i, f) in enumerate(active):
            y = 224 + k * 70
            pic = self.cat.card(f, b)
            n = self.bridge.index[id(f)]
            d.box(69, y, 720, 63, CARD, 14)
            d.portrait(pic, 79, y + 6, 51, 17)
            d.text(SLOTS[i], 153, y + 31, 16, SUB)
            d.text(short(pic[0]), 271, y + 31, 18, TITLE, 224)
            d.text(str(p.writes[i]) + " writes", 508, y + 31, 16, SUB, 98)
            d.text(
                "Verified" if p.verified[i] else p.phase[i] or "Waiting",
                610,
                y + 31,
                16,
                MINT if p.verified[i] else GOLD,
                134,
            )
            d.icon("next", 760, y + 31, 20, SUB)
            self.touch(("detail", n), 69, y, 720, 63)
        d.panel(830, 151, 402, 585, PANEL, STROKE, 26)
        d.icon("save", 883, 211, 38, MINT)
        d.text("On this Deck", 927, 211, 22, TITLE)
        d.text(str(len(b.saves)) + " saved", 861, 277, 30, TITLE)
        d.text(
            str(len(b.stars)) + (" favorite" if len(b.stars) == 1 else " favorites"),
            862,
            320,
            18,
            SUB,
        )
        d.box(861, 354, 340, 1, STROKE)
        issue = p.problem or (
            str(len(b.health)) + " working copies need attention." if b.health else ""
        )
        d.paragraph(
            issue
            or (
                "Preview leaves your files untouched."
                if p.preview
                else "Wait until the game has saved. Every verified change goes into this profile. Close the game and stop USB before you restore a version."
            ),
            862,
            396,
            330,
            18,
            ROSE if issue else SUB,
            27,
            6,
        )
        if p.problem:
            self.button(
                "retry",
                "Retry verification",
                861,
                552,
                340,
                52,
                ROSE,
                0x392136,
                "verified",
                18,
            )
        self.button(
            "saved", "Browse all saves", 861, 640, 340, 63, BG, MINT, "list", 19
        )
        d.center(
            "To switch profiles, close the game, stop USB, then exit and reopen Portal Lab.",
            640,
            768,
            17,
            MUTED,
        )

    def history(self):
        d = self.d
        p = self.p
        f = p.entries[self.detail]
        self.headline(
            "Save history   ·   " + p.save_profile,
            f.name
            + "   ·   The most recent working copy stays in History after a restore.",
        )
        rows = self.versions
        pages = max(1, (len(rows) + 5) // 6)
        self.hist = min(max(self.hist, 0), pages - 1)
        for i, path in enumerate(rows[self.hist * 6 : self.hist * 6 + 6]):
            y = 157 + i * 83
            current = path.stem.split("-")[-1] == p.book.active.get(f.identity)
            d.panel(
                50,
                y,
                1180,
                72,
                DEEP if current else CARD,
                MINT if current else STROKE,
                15,
            )
            d.icon(
                "verified" if current else "clock",
                88,
                y + 36,
                26,
                MINT if current else SUB,
            )
            d.text(
                "Version " + str(len(rows) - self.hist * 6 - i), 124, y + 36, 20, TITLE
            )
            d.text(date(int(path.name[:20]) / 1e9), 366, y + 36, 19, SUB)
            label = (
                p.book.labels.get(f.identity, {})
                .get("versions", {})
                .get(path.stem.split("-")[-1])
            )
            if label and label in self.cat.bosses:
                d.text(self.cat.bosses[label]["name"], 711, y + 36, 18, GOLD, 265)
            if current:
                d.center("Current", 1115, y + 36, 18, MINT)
            else:
                self.button(
                    ("restore", path),
                    "Restore",
                    1018,
                    y + 10,
                    192,
                    52,
                    TITLE,
                    LIFT,
                    "clock",
                    18,
                )
        if not rows:
            d.center("No archived versions yet", 640, 390, 24, SUB)
        self.button(
            ("history", self.hist - 1) if self.hist else None,
            "Previous",
            52,
            684,
            211,
            55,
            TITLE,
            CARD,
            "back",
        )
        d.center(f"Page   {self.hist + 1}   /   {pages}", 640, 710, 18, SUB)
        self.button(
            ("history", self.hist + 1) if self.hist + 1 < pages else None,
            "Next",
            1017,
            684,
            211,
            55,
            TITLE,
            CARD,
            "next",
        )
        if p.child:
            d.center(
                "Close the PS5 game and stop USB before restoring a copy.",
                640,
                769,
                16,
                GOLD,
            )

    def settings(self):
        d = self.d
        p = self.p
        editable = not p.child and not p.preview
        self.headline(
            "USB & help",
            "Start with the game closed. Once USB is configured, launch the game and wait for it to ask for a figure.",
        )
        d.panel(49, 155, 1182, 190, PANEL, STROKE, 22)
        d.text("USB settings", 74, 194, 22, TITLE)
        d.text(
            "Use 02 18  /  Auto  /  FunctionFS for Trap Team.",
            1208,
            194,
            17,
            SUB,
            770,
            "right",
        )
        for i, (op, name) in enumerate(
            [
                ("model", "Model   " + ("02 1B" if p.alternate else "02 18")),
                ("status", "Status   " + p.modes[p.mode]),
                ("speed", p.speeds[p.speed]),
                ("defaults", "Reset settings"),
            ]
        ):
            self.button(
                op if editable else None,
                name,
                75 + 286 * i,
                225,
                270,
                57,
                MINT if i < 3 else SUB,
                LIFT,
                "swap" if i < 3 else "usb",
                17,
            )
        d.text(
            "Tap a setting to change it."
            if editable
            else "Settings can only change when USB is off and preview is closed.",
            75,
            314,
            16,
            MUTED,
        )
        d.panel(49, 368, 1182, 304, PANEL, STROKE, 22)
        d.text("USB activity", 75, 408, 22, TITLE)
        d.text(p.state, 1208, 408, 19, MINT, 565, "right")
        for i, t in enumerate(
            (p.figures(), p.host_counts(), p.exchange(), p.link_info())
        ):
            d.text(t, 75, 457 + i * 38, 18, SUB, 1127)
        d.paragraph(
            p.problem or p.tip,
            75,
            616,
            1120,
            17,
            ROSE if p.problem or p.state == "USB error" else GOLD,
            23,
            2,
        )
        self.button("saves", "Saves", 50, 702, 200, 58, TITLE, CARD, "save", 18)
        self.button("phone", "Phone", 262, 702, 200, 58, TITLE, CARD, "phone", 18)
        self.button("back", "Back to portal", 936, 702, 294, 58, BG, MINT, "back", 19)

    def filters(self):
        d = self.d
        if self.layer == "games":
            self.headline(
                "Game folders",
                "Browse by release, or choose All games to search across the collection.",
            )
            for i, label in enumerate(GAMES):
                sel = self.game == i
                x = 52 + i % 2 * 596
                y = 169 + i // 2 * 139
                col = MINT if sel else SUB
                d.panel(
                    x,
                    y,
                    578,
                    122,
                    DEEP if sel else CARD,
                    col if sel else STROKE,
                    21,
                    2 if sel else 1,
                )
                row = next(
                    (
                        self.p.entries[n]
                        for n in self.featured
                        if self.p.entries[n].game == i
                    ),
                    None,
                )
                if row:
                    d.portrait(self.cat.card(row, self.p.book), x + 22, y + 17, 88, 26)
                else:
                    d.icon("grid", x + 65, y + 61, 41, col)
                d.text(label, x + 141, y + 44, 24, TITLE)
                d.text(f"{self.counts[i]:,} entries", x + 141, y + 84, 18, col)
                d.icon("verified" if sel else "next", x + 528, y + 61, 29, col)
                self.touch(("game", i), x, y, 578, 122)
            d.center("The game decides which figures it supports.", 640, 746, 17, SUB)
            return
        self.headline(
            "More filters",
            GAMES[self.game]
            + "   ·   Filter by type, then narrow your selection by element.",
        )
        cats = (
            "All",
            "Figures",
            "Traps",
            "Items",
            "Vehicles",
            "Halves",
            "Crystals",
            "Saved",
            "Favorites",
        )
        d.text("Type", 54, 173, 21, TITLE)
        for i, k in enumerate(cats):
            sel = self.category == k
            self.button(
                ("type", k),
                k,
                52 + 236 * (i % 5),
                207 + 65 * (i // 5),
                225,
                55,
                BG if sel else TITLE,
                MINT if sel else LIFT,
                "check" if sel else None,
                18,
            )
        d.text("Element", 54, 377, 21, TITLE)
        for i, k in enumerate(
            [
                "Any",
                "Life",
                "Water",
                "Fire",
                "Earth",
                "Air",
                "Magic",
                "Tech",
                "Undead",
                "Light",
                "Dark",
                "Kaos",
            ]
        ):
            sel = (self.element or "Any") == k
            x = 52 + i % 4 * 296
            y = 411 + i // 4 * 77
            col = COLORS.get(k, MINT)
            d.panel(
                x,
                y,
                283,
                66,
                mix(CARD, col, 0.16) if sel else CARD,
                col if sel else STROKE,
                17,
                2 if sel else 1,
            )
            if i:
                d.art(self.cat.badges[norm(k)], x + 15, y + 11, 44)
            else:
                d.icon("grid", x + 37, y + 33, 28, MINT)
            d.text(k, x + 79, y + 33, 19, col)
            if sel:
                d.icon("verified", x + 246, y + 33, 24, col)
            self.touch(("element", k), x, y, 283, 66)
        self.button(
            "filters-off", "Clear filters", 52, 684, 244, 61, SUB, LIFT, "close", 18
        )
        self.button(
            "back",
            f"Show {len(self.listing()):,} results",
            870,
            684,
            352,
            61,
            BG,
            MINT,
            "list",
            19,
        )

    def keyboard(self):
        d = self.d
        self.headline(
            "Search   ·   " + GAMES[self.game],
            "Type a name, element, figure type or villain. The current filters still apply.",
        )
        d.panel(113, 169, 1054, 83, PANEL, MINT, 20, 2)
        d.icon("search", 159, 210, 29, MINT)
        d.text(
            self.query or "Search your collection",
            201,
            210,
            26,
            TITLE if self.query else MUTED,
            826,
        )
        self.button("clear", "Clear", 1031, 183, 120, 56, SUB, LIFT)
        for i, row in enumerate(("1234567890", "QWERTYUIOP", "ASDFGHJKL", "ZXCVBNM")):
            for k, ch in enumerate(row):
                x = 640 - len(row) * 51 + 4 + k * 102
                self.button(
                    ("key", ch), ch, x, 287 + i * 77, 93, 66, TITLE, CARD, None, 23
                )
        self.button("space", "Space", 149, 608, 700, 62, TITLE, LIFT, None, 20)
        self.button("erase", "Delete", 862, 608, 269, 62, SUB, LIFT, "erase", 20)
        self.button(
            "reset", "Clear all filters", 149, 698, 294, 61, SUB, CARD, "filter", 18
        )
        self.button(
            "back",
            f"Show {len(self.listing()):,} results",
            455,
            698,
            676,
            61,
            BG,
            MINT,
            "list",
            20,
        )

    def ask(self, action, title, body, ok, col=MINT):
        last = self.layer
        self.pop("confirm")
        self.before = last
        self.pending = (action, title, body, ok, col)
        self.freeze = self.bridge.state()["rev"]

    def confirm_view(self):
        action, title, body, ok, col = self.pending
        d = self.d
        d.glow(640, 398, 1170, 800, col, 28)
        d.panel(209, 171, 862, 461, PANEL, STROKE, 30)
        d.dot(640, 264, 42, mix(PANEL, col, 0.10))
        d.icon("warn" if col == ROSE else "verified", 640, 264, 43, col)
        d.fit(title, 640, 354, 778, (30, 28, 26, 22), TITLE, "center")
        d.paragraph(body, 640, 412, 760, 19, SUB, 29, 3, "center")
        self.button("back", "Cancel", 255, 530, 376, 63, TITLE, LIFT, None, 20)
        self.button("yes", ok, 649, 530, 376, 63, BG, col, None, 20)

    def execute(self, cmd, close=True):
        cmd["rev"] = self.bridge.state()["rev"]
        result = self.bridge.interact(cmd)
        if not result["ok"]:
            self.hint(result["message"], GOLD)
            return False
        if close:
            self.pop("")
        if cmd["op"] in ("keep", "label"):
            self.hint(result["message"])
        return True

    def select(self, n, from_detail=False):
        p = self.p
        s = self.bridge.state()
        f = p.entries[n]
        slot = f.role(self.player)
        if n in s["slots"] or s["gate"] and not from_detail:
            self.detail = n
            self.pop("details")
            return
        if s["gate"]:
            self.hint(s["gate"], GOLD)
            return
        cmd = dict(op="place", id=n, player=self.player)
        if p.tag[slot] or (slot < 2 and p.tag[slot + 2]):
            old = p.tag[slot] or p.tag[slot + 2]
            self.ask(
                cmd,
                "Switch to " + short(f.name) + "?",
                "This replaces "
                + short(old.name)
                + " in "
                + SLOTS[slot]
                + ". Wait for the TV to finish saving first.",
                "Switch",
            )
        else:
            self.execute(cmd)

    def confirm(self):
        action = self.pending[0]
        same = self.bridge.state()["rev"] == self.freeze
        self.pop(self.before)
        p = self.p
        if isinstance(action, dict):
            if not same:
                self.hint("The portal changed. Try again.", GOLD)
                return
            self.execute(action)
        elif action in ("exit", "stop"):
            if p.problem:
                self.pop("saves")
                return
            self.pop("")
            p.shutdown_safely(
                (lambda: setattr(self, "running", False)) if action == "exit" else None
            )
        elif action == "migrate":
            try:
                cnt = transfer(p, self.old)
                self.old = prior_folder(p)
                self.hint(f"Copied {cnt} files. Choose a profile.")
            except (OSError, ValueError):
                self.hint(
                    "Close the previous version and check the Progress folders.", ROSE
                )
        elif action == "renew":
            self.pair()
        elif action == "off":
            self.disconnect()
            self.pop("")
        elif isinstance(action, tuple) and action[0] == "restore":
            if p.child or p.saving() or p.problem:
                self.hint("Stop USB and finish saving before recovery.", GOLD)
                return
            try:
                p.book.restore(p.entries[self.detail], action[1])
                self.pop("details")
                self.hint("Restored. The later copy is still in History.")
            except (OSError, ValueError):
                self.hint("Could not verify this version. Check Progress.", ROSE)

    def do(self, key):
        if key is None:
            return
        self.dirty = True
        p = self.p
        s = self.bridge.state()
        op, v = key if isinstance(key, tuple) else (key, None)
        if p.closing:
            self.hint("Checking your figures before closing USB.", GOLD)
            return
        if op == "back":
            if self.layer == "confirm":
                self.pop(self.before)
            elif self.layer == "history":
                self.pop("details")
            elif self.layer == "profiles":
                self.running = False
            else:
                self.pop("")
            return
        if op == "exit":
            if not p.save_profile:
                self.running = False
                return
            if self.layer == "confirm":
                self.pop(self.before)
                return
            if p.problem:
                self.pop("saves")
                return
            self.ask(
                "exit",
                "Exit Portal Lab?",
                "Finish saving and close the PS5 game first. The Deck will verify your figures, stop USB and disconnect the phone."
                if p.child
                else "This closes the Deck app and ends phone pairing.",
                "Exit",
                ROSE,
            )
            return
        if op == "yes" and self.layer == "confirm":
            self.confirm()
            return
        if self.layer == "confirm":
            return
        if op == "profile":
            try:
                p.select_profile(v)
                self.pop("")
            except (OSError, ValueError):
                self.hint("Check Progress permissions or close the other picker.", ROSE)
        elif op == "migrate":
            self.ask(
                "migrate",
                "Copy earlier saves?",
                "Copy valid progress from Portal-Lab-10 to the matching profiles. Existing files in both folders stay untouched.",
                "Copy saves",
            )
        elif op in ("games", "phone", "search", "filters", "settings", "saves"):
            self.pop(op)
        elif op == "start":
            if p.problem:
                self.pop("saves")
            else:
                p.start()
                if not p.child:
                    self.hint(p.tip, ROSE)
        elif op == "stop":
            if p.problem:
                self.pop("saves")
            else:
                self.ask(
                    "stop",
                    "Stop USB?",
                    "Finish saving and close the PS5 game first. The Deck will check all figures before it disconnects.",
                    "Stop USB",
                    ROSE,
                )
        elif (
            op in ("model", "speed", "status", "defaults")
            and not p.child
            and not p.preview
        ):
            if op == "model":
                p.alternate = not p.alternate
            if op == "status":
                p.mode = (p.mode + 1) % len(p.modes)
            if op == "speed":
                p.speed = (p.speed + 1) % len(p.speeds)
            if op == "defaults":
                p.mode = p.speed = 0
                p.alternate = False
        elif op in ("pair", "renew", "off"):
            if self.info()[2]:
                self.ask(
                    op,
                    "Disconnect this iPhone?",
                    "USB and every figure stay in place. The iPhone needs a new code to reconnect.",
                    "New code" if op == "renew" else "Disconnect",
                    GOLD,
                )
            elif op == "off":
                self.disconnect()
                self.pop("")
            else:
                self.pair()
        elif op == "player":
            self.player = v
        elif op == "empty":
            self.category = {4: "Traps", 5: "Items", 6: "Vehicles"}[v]
            self.page = 0
            self.query = ""
            self.element = ""
            if not self.listing():
                self.game = 0
        elif op in ("category", "type"):
            self.category = v
            self.page = 0
            if op == "category" and v == "All":
                self.element = ""
        elif op in ("reset", "filters-off", "game", "saved"):
            self.page = 0
            self.query = ""
            self.element = ""
            self.category = "Saved" if op == "saved" else "All"
            if op != "filters-off":
                self.game = v if op == "game" else 0
            self.pop("")
        elif op == "element":
            self.element = "" if v == "Any" else v
            self.page = 0
        elif op in ("next", "prev", "last", "first"):
            self.page = min(
                self.pages - 1,
                max(
                    0,
                    {
                        "next": self.page + 1,
                        "prev": self.page - 1,
                        "last": self.pages - 1,
                        "first": 0,
                    }[op],
                ),
            )
        elif op in ("clear", "space", "erase", "key"):
            self.page = 0
            if op == "clear":
                self.query = ""
            elif op == "erase":
                self.query = self.query[:-1]
            elif op == "space":
                self.query = (self.query + " ")[:44]
            else:
                self.query = (self.query + v)[:44]
        elif op == "detail":
            self.detail = v
            self.pop("details")
        elif op == "star":
            loved = p.entries[v].identity in p.book.stars
            self.execute(dict(op="favorite", id=v, value=int(not loved)), False)
        elif op in ("pick", "activate"):
            self.select(v, op == "activate")
        elif op == "remove":
            if s["gate"]:
                self.hint(s["gate"], GOLD)
                return
            f = p.tag[v] or (p.tag[v + 2] if v < 2 else None)
            if f:
                self.ask(
                    dict(op="remove", slot=v),
                    "Remove " + short(f.name) + "?",
                    "Wait for the game to finish saving. Both halves of this swapper will be removed."
                    if v < 2 and p.tag[v + 2]
                    else "Wait for the game to finish saving before removing this figure.",
                    "Remove",
                    GOLD,
                )
        elif op == "label":
            self.execute(dict(op="label", id=self.detail, boss=v), False)
        elif op == "keep":
            self.execute(dict(op="keep", id=v), False)
        elif op == "retry":
            p.retry()
            if not p.problem:
                self.hint("Retrying save verification.")
        elif op == "history":
            try:
                self.versions = list(
                    reversed(p.book.files(p.entries[self.detail].identity))
                )
                self.hist = v or 0
                self.pop("history")
            except (OSError, ValueError):
                self.hint("Cannot read this history. Check Progress.", ROSE)
        elif op == "restore":
            if p.child or p.saving() or p.problem:
                self.hint("Close the game, then stop USB before recovery.", GOLD)
            else:
                self.ask(
                    key,
                    "Restore this version?",
                    "Use the copy saved on "
                    + date(int(v.name[:20]) / 1e9)
                    + ". Your current copy stays in History.",
                    "Restore",
                    GOLD,
                )

    def event(self, event):
        kind, *args = event
        if kind == "quit":
            self.do("exit")
        elif kind == "refresh":
            self.dirty = True
        elif kind == "tap":
            a, b = args
            for x, y, w, h, key in reversed(self.buttons):
                if x <= a < x + w and y <= b < y + h:
                    op = key[0] if isinstance(key, tuple) else key
                    if (
                        op in ("pick", "activate", "remove", "keep", "label", "star")
                        and self.drawn != self.bridge.state()["rev"]
                    ):
                        self.hint("The portal changed. Try again.", GOLD)
                        return
                    self.do(key)
                    break
        elif kind == "type" and self.layer in ("", "search"):
            text = "".join(c for c in args[0] if c.isascii() and c.isprintable())
            if text:
                self.do(("key", text))
        elif kind == "key":
            key = args[0]
            if key == 27:
                self.do("back" if self.layer else "exit")
            elif key == 8 and self.layer in ("", "search"):
                self.do("erase")
            elif key == 13 and self.layer == "search":
                self.do("back")
            elif key in (1073741904, 1073741903):
                self.event(("page", -1 if key == 1073741904 else 1))
        elif kind == "page":
            if not self.layer:
                self.do("next" if args[0] > 0 else "prev")
            elif self.layer == "history":
                self.do(("history", self.hist + args[0]))

    def run(self):
        try:
            last = None
            tick = 0
            self.d.StartTextInput()
            while self.running:
                p = self.p
                p.tick()
                if self.remote:
                    self.remote.tick()
                now = time.monotonic()
                if self.toast and self.until <= now:
                    self.toast = ""
                    self.dirty = True
                state = self.bridge.state()
                conn = self.info()
                sig = (
                    state["rev"],
                    tuple(state["phases"]),
                    p.state,
                    p.problem,
                    p.tip if self.layer == "settings" or not p.child else "",
                    p.count_writes,
                    conn,
                    int(now) if self.layer == "phone" and conn[0] else 0,
                )
                if (
                    self.dirty
                    or sig != last
                    or (self.layer == "settings" and now - tick > 0.35)
                    or now - tick > 1.5
                ):
                    last = sig
                    tick = now
                    self.frame()
                for evt in self.d.actions():
                    self.event(evt)
                    if self.dirty or not self.running:
                        break
                time.sleep(0.012)
        finally:
            self.d.StopTextInput()
            self.release()
