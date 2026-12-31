# SPDX-License-Identifier: GPL-3.0-or-later
"""Local files, per-figure working copies and the unprivileged portal controller."""

import fcntl
import hashlib
import os
import re
import stat
import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent
GAMES = (
    "All games",
    "Spyro's Adventure",
    "Giants",
    "Swap Force",
    "Trap Team",
    "SuperChargers",
    "Imaginators",
)
SLOTS = (
    "Player 1",
    "Player 2",
    "P1 bottom",
    "P2 bottom",
    "Trap",
    "Item",
    "Vehicle",
    "Extra",
)
RAW = (".bin", ".dump", ".sky", ".dmp")


class BadImage(ValueError):
    pass


def raw(path, limit=1024):
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    with os.fdopen(fd, "rb") as src:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or not 1 <= st.st_size <= limit:
            raise BadImage("Unexpected file type or length")
        data = src.read(limit + 1)
        if len(data) != st.st_size:
            raise BadImage("File changed during read")
        return data


def decode(path):
    if path.suffix.lower() in RAW:
        data = raw(path)
        if len(data) != 1024:
            raise BadImage("A raw figure must have 1024 bytes")
        return data
    if path.suffix.lower() != ".nfc":
        raise BadImage("Unknown type")
    fields, blocks = {}, {}
    for ln in raw(path, 65536).decode("utf-8-sig").splitlines():
        ln = ln.strip()
        if not ln or ln.startswith("#"):
            continue
        key, sep, val = ln.partition(":")
        key = key.strip().lower()
        val = val.strip().lower()
        if not sep or key in fields:
            raise BadImage("Invalid or duplicate field")
        fields[key] = val
        match = re.fullmatch(r"block ([0-9]{1,2})", key)
        if match:
            i = int(match[1])
            if (
                i >= 64
                or i in blocks
                or not re.fullmatch(r"[0-9a-f]{2}(?:\s+[0-9a-f]{2}){15}", val)
            ):
                raise BadImage("Missing or unknown NFC bytes")
            blocks[i] = bytes.fromhex(val)
    if not (
        fields.get("filetype") == "flipper nfc device"
        and fields.get("device type") == "mifare classic"
        and fields.get("mifare classic type") == "1k"
        and len(blocks) == 64
    ):
        raise BadImage("Expected a complete Classic 1K export")
    for key in ("key a map", "key b map"):
        if key in fields:
            if (
                not re.fullmatch(r"[0-9a-f]{1,16}", fields[key])
                or int(fields[key], 16) & 65535 != 65535
            ):
                raise BadImage("Incomplete export")
        elif fields.get("data format version") == "1":
            raise BadImage("Incomplete export")
    return b"".join(blocks[i] for i in range(64))


@dataclass(frozen=True)
class Figure:
    path: Path
    name: str
    game: int
    kind: str
    identity: str
    origin: bytes

    def role(self, player):
        return {"Bottom": player + 2, "Trap": 4, "Item": 5, "Vehicle": 6}.get(
            self.kind, player
        )

    @property
    def info(self):
        return self.kind + "   /   " + (GAMES[self.game] if self.game else "Imported")


def figure(path, root):
    data = decode(path)
    name = "".join(
        " " if c == "_" or not c.isprintable() else c for c in path.stem
    ).strip()
    if not name:
        raise BadImage("Missing figure name")
    folders = "/" + path.relative_to(root).parent.as_posix().lower() + "/"
    game = re.search(r"/([1-6])\. ", folders)
    game = int(game[1]) if game else 0
    kind = "Figure"
    n = name.lower()
    if "traps/" in folders or n.endswith(" trap") or n == "trap":
        kind = "Trap"
    elif (
        any(x in folders for x in ("items/", "adventure packs/", "expansion packs/"))
        or n == "item"
    ):
        kind = "Item"
    elif "vehicles/" in folders or n == "vehicle":
        kind = "Vehicle"
    elif n.endswith(" top"):
        kind = "Top"
    elif n.endswith(" bottom"):
        kind = "Bottom"
    elif "trap masters/" in folders:
        kind = "Trap Master"
    elif "minis/" in folders:
        kind = "Mini"
    elif "crystals/" in folders:
        kind = "Crystal"
    elif "senseis/" in folders:
        kind = "Sensei"
    elif "variants/" in folders:
        kind = "Variant"
    return Figure(path, name, game, kind, hashlib.sha256(data).hexdigest(), data)


def scan(folder):
    folder = Path(folder)
    out = []
    skipped = seen = 0
    if folder.is_symlink() or not folder.is_dir():
        return out, 0
    for parent, sub, files in os.walk(folder, followlinks=False):
        root = Path(parent)
        sub[:] = [
            f
            for f in sub
            if not f.startswith(".")
            and not (root / f).is_symlink()
            and len(root.relative_to(folder).parts) < 10
        ]
        for leaf in files:
            seen += 1
            if len(out) >= 5000 or seen > 20000:
                return out, skipped + 1
            if leaf.startswith(".") or Path(leaf).suffix.lower() not in RAW + (".nfc",):
                continue
            try:
                out.append(figure(root / leaf, folder))
            except (OSError, ValueError):
                skipped += 1
    priority = {
        name: i
        for i, name in enumerate(
            (
                "Snap Shot",
                "Food Fight",
                "Life Snake (Seed Serpent)",
                "Wallop",
                "Krypt King",
                "Blades",
                "Water Tiki (Tidal Tiki)",
                "Wildfire",
                "Enigma",
                "Gearshift",
                "Knight Light",
                "Gusto",
            )
        )
    }
    return sorted(
        out,
        key=lambda f: (
            priority.get(f.name, len(priority)) if f.game == 4 else len(priority),
            f.name.casefold(),
            str(f.path),
        ),
    ), skipped


def atomicfile(dest, data):
    if dest.is_symlink():
        raise BadImage("Working copy link refused")
    fd, tmp = tempfile.mkstemp(prefix=".part-", dir=dest.parent)
    try:
        with os.fdopen(fd, "wb") as out:
            out.write(data)
            out.flush()
            os.fsync(out.fileno())
        os.replace(tmp, dest)
        d = os.open(dest.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(d)
        finally:
            os.close(d)
    finally:
        try:
            os.unlink(tmp)
        except FileNotFoundError:
            pass


class Store:
    def __init__(self, home):
        self.home = Path(home)
        self.home.mkdir(mode=0o700, parents=True, exist_ok=True)
        if self.home.is_symlink() or not self.home.is_dir():
            raise BadImage("Check the progress directory")
        self.guard = os.open(
            self.home / ".lock",
            os.O_CREAT | os.O_CLOEXEC | os.O_RDWR | os.O_NOFOLLOW,
            0o600,
        )
        try:
            fcntl.flock(self.guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except Exception:
            os.close(self.guard)
            raise BadImage("Close the other running copy of Portal Lab")
        self.pending = {}
        self.backed = set()

    def read(self, f):
        if f.identity in self.pending:
            return self.pending[f.identity]
        file = self.home / (f.identity + ".dump")
        if not file.exists() and not file.is_symlink():
            return f.origin
        data = raw(file)
        if len(data) != 1024:
            raise BadImage("Invalid working copy. Original left untouched.")
        return data

    def flush(self):
        for k, data in list(self.pending.items()):
            dest = self.home / (k + ".dump")
            if dest.is_symlink():
                raise BadImage("Working copy link refused")
            if k not in self.backed and dest.exists():
                prev = raw(dest)
                if len(prev) != 1024:
                    raise BadImage("Unexpected working copy size")
                atomicfile(self.home / (k + ".previous"), prev)
            self.backed.add(k)
            atomicfile(dest, data)
            del self.pending[k]

    def close(self):
        try:
            self.flush()
        finally:
            os.close(self.guard)


FAILURES = {
    "no-udc": "No USB device controller. Check DRD and connect a data cable directly.",
    "multiple-udcs": "Several USB controllers found. No device changed.",
    "busy": "USB already in use. Close any other Deck USB gadget and retry.",
    "gadgetfs": "GadgetFS unavailable or busy. Check the kernel and any other USB apps.",
    "endpoints": "USB endpoint pair unavailable on this controller.",
    "permission": "Use Start USB and approve the SteamOS prompt.",
    "register": "The Deck could not register the portal. Disconnect other USB gadgets.",
    "interrupt-in": "USB connection ended. Reconnect and start USB again.",
    "interrupt-out": "USB connection ended. Reconnect and start USB again.",
    "enable-in": "The USB controller rejected the input endpoint.",
    "enable-out": "The USB controller rejected the output endpoint.",
    "privacy": "Could not isolate the USB helper.",
    "libcomposite": "SteamOS could not load its existing USB composite module.",
    "configfs": "SteamOS could not create the temporary USB configuration.",
    "usb-profile": "Linux could not set the full-speed USB profile.",
    "usb-config": "SteamOS did not accept the requested USB configuration.",
    "bind": "Unable to connect the USB function. Close other USB device apps first.",
    "usb-function": "The SteamOS FunctionFS module is unavailable.",
    "functionfs": "The SteamOS FunctionFS driver could not start.",
    "function-descriptors": "The installed driver did not accept the HID interface.",
    "function-strings": "The installed driver did not accept the string table.",
    "cleanup": "SteamOS could not finish USB cleanup. Close the app and reboot the Deck.",
    "drop-privileges": "Could not drop privileges. USB has stopped.",
}


class Portal:
    def __init__(self, base=ROOT, preview=False, sudo=False):
        self.base = Path(base)
        self.preview = preview
        self.sudo = sudo
        self.entries, self.skipped = scan(self.base / "Dumps")
        self.store = None if preview else Store(self.base / "Progress")
        self.helper = self.base / "bin" / "portal-usb"
        self.child = None
        self.buf = b""
        self.next_save = 0.0
        self.problem = ""
        self.ready = False
        self.tag = [None] * 8
        self.data = [None] * 8
        self.phase = [""] * 8
        self.queue = [None] * 8
        self.count_writes = 0
        self.active = False
        self.last_event = ""
        self.trace = []
        self.state = "Preview" if preview else "USB off"
        self.tip = (
            "UI test only. USB is off."
            if preview
            else "Start USB with the portal empty. Select a figure once the game asks."
        )
        self.mode = 0
        self.modes = ("Auto", "Changes", "Continuous")
        self.speed = 0
        self.speeds = ("FunctionFS", "Classic", "High 1", "High 4")
        self.requests = []
        self.answers = []
        self.last_setup = ""
        self.skipped_reports = 0
        self.link_speed = "pending"
        self.setups = []
        self.ep_names = ""
        self.stats = (0,) * 9
        self.latest_miss = ""
        self.query_info = ""
        self.write_info = ""
        self.resets = 0
        self.ons = 0
        self.offs = 0
        self.alternate = False
        self.system = ""
        self.rev = 0
        self.stopping = False
        self.mark("Portal Lab v1.0 / " + os.uname().release)

    def mark(self, s):
        self.trace = (self.trace + [time.strftime("%H:%M:%S") + "  " + s])[-60:]

    def reset_slots(self):
        self.ready = self.active = False
        for i in range(8):
            self.tag[i] = self.data[i] = self.queue[i] = None
            self.phase[i] = ""

    def check(self):
        if self.preview:
            return True
        try:
            r = subprocess.run(
                [str(self.helper), "--check"], capture_output=True, timeout=4, text=True
            )
            text = r.stdout.strip()
            self.mark("USB check " + text[:82])
            if r.returncode == 0 and text == "controller-found":
                self.system = "Controller available"
                return True
            if text.startswith("error "):
                self.line(text)
            else:
                self.tip = "USB check failed. Rebuild the helper and copy the full Deck folder."
        except (OSError, subprocess.SubprocessError) as e:
            self.tip = (
                "Cannot run USB helper. Check execute permission and use internal storage."
            )
            self.mark("check " + type(e).__name__)
        self.system = "Controller unavailable"
        self.rev += 1
        return False

    def start(self):
        if self.preview or self.child:
            return
        if not self.check():
            return
        auth = "/usr/bin/sudo" if self.sudo else "/usr/bin/pkexec"
        if not os.access(auth, os.X_OK):
            self.tip = (
                "No desktop authorization tool. In Konsole use bash Start.sh --sudo"
            )
            self.rev += 1
            return
        flags = ["-n", "--"] if self.sudo else ["--disable-internal-agent"]
        args = [
            auth,
            *flags,
            str(self.helper),
            "--alternate" if self.alternate else "--serve",
        ]
        if self.mode:
            args.append(("--changes", "--continuous")[self.mode - 1])
        if self.speed:
            args.append(("--classic", "--high", "--previous")[self.speed - 1])
        try:
            self.child = subprocess.Popen(
                args,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                bufsize=0,
                close_fds=True,
            )
            os.set_blocking(self.child.stdout.fileno(), False)
        except OSError:
            self.tip = "Unable to open the SteamOS authorization prompt."
            self.rev += 1
            return
        self.stopping = False
        self.buf = b""
        self.reset_slots()
        self.requests = []
        self.answers = []
        self.skipped_reports = 0
        self.last_setup = ""
        self.link_speed = "pending"
        self.setups = []
        self.ep_names = ""
        self.stats = (0,) * 9
        self.latest_miss = ""
        self.query_info = ""
        self.write_info = ""
        self.resets = 0
        self.ons = 0
        self.offs = 0
        self.mark("profile " + self.profile())
        self.state = "Starting"
        self.tip = "Approve the USB helper in the SteamOS desktop prompt."
        self.rev += 1
        self.mark("start alternate" if self.alternate else "start standard")

    def profile(self):
        return (
            ("02 1B" if self.alternate else "02 18")
            + "  /  "
            + self.modes[self.mode]
            + "  /  "
            + self.speeds[self.speed]
        )

    def exchange(self):
        summary = (
            "Received  "
            + (" ".join(self.requests) or "none")
            + "     Sent  "
            + (" ".join(self.answers) or "none")
        )
        if self.skipped_reports:
            summary += "     Skipped  " + str(self.skipped_reports)
        return summary

    def link_info(self):
        return (
            "Link  "
            + self.link_speed
            + self.ep_names
            + "     Setup  "
            + ("  ".join(self.setups[:10]) or "none")
        )

    def figures(self):
        n, slots, reads, done, writes, written, miss, out, hid = self.stats
        labels = ["empty", "ready", "leaving", "arriving"]
        p1 = labels[slots & 3] if n else "waiting"
        p2 = labels[(slots >> 2) & 3] if n else "waiting"
        return f"Status  {n}     P1  {p1}     P2  {p2}     Reads  {reads} / {done}     Writes  {writes} / {written}"

    def host_counts(self):
        _, _, _, _, _, _, miss, out, hid = self.stats
        return (
            f"Model  {self.resets}    On / off  {self.ons} / {self.offs}    Missed Q  {miss}    "
            + (self.query_info or self.latest_miss)
            + "    "
            + self.write_info
        )

    def send(self, b):
        if self.preview:
            return True
        if not self.child or not self.child.stdin or self.child.stdin.closed:
            return False
        try:
            return self.child.stdin.write(b) == len(b)
        except (OSError, ValueError):
            return False

    def drop(self, i):
        if not self.tag[i] or self.phase[i] == "Removing":
            return
        if self.preview:
            self.line("empty " + str(i))
            return
        if self.send(bytes((68, i))):
            self.phase[i] = "Removing"
            self.rev += 1

    def insert(self, i, f):
        self.rev += 1
        if not (self.ready or self.preview):
            self.tip = "Wait for USB configuration first. Start with an empty portal."
            return
        if any(
            other and other.identity == f.identity for other in self.tag + self.queue
        ):
            self.tip = "That image is already on the portal. Remove it first."
            return
        if self.tag[i]:
            self.queue[i] = f
            self.drop(i)
            return
        try:
            data = f.origin if self.preview else self.store.read(f)
        except (OSError, ValueError):
            self.tip = "Cannot read the working copy. Check Progress before continuing."
            return
        if self.send(bytes((80, i)) + data):
            self.tag[i] = f
            self.data[i] = bytearray(data)
            self.phase[i] = "Placing"
            if self.preview:
                self.line("added " + str(i))

    def choose(self, f, player=0):
        i = f.role(player)
        if i < 2 and f.kind != "Top" and self.tag[2 + i]:
            self.queue[2 + i] = None
            self.drop(2 + i)
        self.insert(i, f)

    def eject(self, i):
        self.queue[i] = None
        self.drop(i)
        if i in (0, 1):
            self.queue[i + 2] = None
            self.drop(i + 2)

    def line(self, text):
        a = text.split()
        self.rev += 1
        if not a:
            return
        op = a[0]
        if op == "stats" and len(a) == 10:
            stats = tuple(int(x) for x in a[1:])
            if (
                stats[1] != self.stats[1]
                or bool(stats[2]) != bool(self.stats[2])
                or bool(stats[3]) != bool(self.stats[3])
                or bool(stats[0]) != bool(self.stats[0])
            ):
                self.mark(text[:90])
            self.stats = stats
            for i, f in enumerate(self.tag):
                if f and self.phase[i] == "Placed" and (stats[1] >> (i * 2)) & 3 == 1:
                    self.phase[i] = "Reported"
                    self.tip = (
                        "Sent the ready status for "
                        + f.name
                        + ". Waiting for a read from the game."
                    )
            return
        if op == "address" and len(a) == 5:
            detail = a[1] + " " + a[2] + "/" + a[3] + " " + a[4]
            if a[1] == "Q":
                self.query_info = detail
            if a[1] == "W":
                self.write_info = detail
        if op == "unhandled-write" and len(a) == 3 and not self.write_info:
            self.write_info = "W " + a[1] + " " + a[2] + " bytes"
        if op == "unhandled-query" and len(a) == 3:
            self.latest_miss = a[1] + " " + a[2] + " bytes"
        if op != "change":
            self.mark(text[:90])
        if op == "request" and len(a) == 4:
            if len(self.requests) < 12:
                self.requests.append(a[2])
        elif op == "sent" and len(a) == 2:
            if len(self.answers) < 12:
                self.answers.append(a[1])
            if a[1] == "R" and not self.active:
                self.tip = "The host read the portal model. Keep the slots empty until prompted."
        elif op == "skipped":
            self.skipped_reports += 1
        elif op == "endpoints" and len(a) == 3:
            self.ep_names = "     Ports  " + a[1] + "/" + a[2]
        elif op == "setup":
            self.last_setup = " ".join(a[1:])
            if len(a) == 6 and len(self.setups) < 10:
                code = {
                    "80:6": "String",
                    "81:6": "HID",
                    "21:10": "Idle",
                    "21:11": "Protocol",
                    "21:9": "Set",
                    "A1:1": "Get",
                    "00:9": "Config",
                    "01:11": "Interface",
                }.get(a[1] + ":" + a[2], a[1] + "/" + a[2])
                if code in ("Set", "Get"):
                    code += "(" + a[5] + ")"
                if not self.setups or self.setups[-1] != code:
                    self.setups.append(code)
        elif op == "ready":
            self.state = "USB ready"
            self.tip = "Connect the Deck directly to the PS5 with a USB data cable."
        elif op == "attached":
            self.link_speed = {"2": "12 Mbps", "3": "480 Mbps", "5": "5 Gbps"}.get(
                a[1] if len(a) > 1 else "", "unknown"
            )
            self.state = "USB attached"
            self.tip = "Waiting for the USB host to configure the portal."
        elif op == "configured":
            self.ready = True
            self.state = "USB configured"
            self.tip = (
                self.link_speed
                + "   /   Start Trap Team and press X. Keep all slots empty until the TV asks."
            )
        elif op == "reset":
            self.resets += 1
            self.active = False
            self.state = "Portal queried"
            self.tip = (
                "The host requested the Traptanium model. Waiting for activation."
            )
        elif op == "active":
            if a[1] == "1":
                self.ons += 1
            else:
                self.offs += 1
            self.active = a[1] == "1"
            self.state = "Portal active" if self.active else "USB configured"
            self.tip = (
                "Host activated the portal. Select Snap Shot when the game asks."
                if self.active
                else "Waiting for the game to activate the portal."
            )
        elif op == "error":
            self.state = "USB error"
            self.tip = (
                FAILURES.get(a[1], "USB helper stopped.") + " (" + " ".join(a[1:]) + ")"
            )
        elif op == "disconnected":
            self.state = "Disconnected"
            self.tip = "Close the game. Reconnect the Deck, then start USB again."
        elif op in ("read", "added", "empty", "leaving", "busy", "change"):
            i = int(a[1])
            if i not in range(8):
                return
            if op == "added" and self.tag[i]:
                self.phase[i] = "Placed"
                if not self.preview:
                    self.tip = (
                        "Placed "
                        + self.tag[i].name
                        + ". Waiting for a read from the game."
                    )
            elif op == "read" and self.tag[i]:
                self.phase[i] = "Read"
                self.tip = (
                    "The host requested data from "
                    + self.tag[i].name
                    + ". Check the character in game."
                )
            elif op == "empty":
                self.tag[i] = self.data[i] = None
                self.phase[i] = ""
                f = self.queue[i]
                self.queue[i] = None
                self.flush()
                if f:
                    self.insert(i, f)
                elif not self.preview:
                    self.tip = SLOTS[i] + " removed."
            elif op == "leaving":
                self.phase[i] = "Removing"
            elif op == "busy":
                self.tip = "Slot busy. Close the game before reconnecting USB."
            elif op == "change" and self.tag[i] and self.store:
                block = int(a[2])
                payload = bytes.fromhex(a[3])
                if block not in range(64) or len(payload) != 16:
                    raise ValueError("bad update")
                self.data[i][16 * block : 16 * block + 16] = payload
                self.store.pending[self.tag[i].identity] = bytes(self.data[i])
                self.count_writes += 1
                if not self.next_save:
                    self.next_save = time.monotonic() + 0.18
                self.phase[i] = "Written"

    def flush(self):
        if not self.store or not self.store.pending:
            return
        try:
            self.store.flush()
            self.problem = ""
            self.next_save = 0
        except (OSError, ValueError):
            self.problem = (
                "Progress could not be saved. Check free space and folder permissions."
            )
            self.next_save = time.monotonic() + 2
        self.rev += 1

    def tick(self):
        if self.next_save and time.monotonic() >= self.next_save:
            self.flush()
        if not self.child:
            return
        child = self.child
        for _ in range(32):
            try:
                data = os.read(child.stdout.fileno(), 8192)
            except BlockingIOError:
                break
            if not data:
                if child.poll() is not None:
                    self.finished()
                break
            self.buf += data
            while b"\n" in self.buf:
                line, self.buf = self.buf.split(b"\n", 1)
                try:
                    self.line(line.decode("ascii"))
                except (ValueError, IndexError):
                    self.mark("Invalid USB event")
            if len(self.buf) > 2048:
                self.buf = b""

    def finished(self):
        rc = self.child.returncode
        self.child.stdin.close()
        self.child.stdout.close()
        self.child = None
        self.mark("exit " + str(rc))
        self.flush()
        self.reset_slots()
        self.rev += 1
        if self.stopping:
            self.state = "USB off"
            self.tip = "Portal stopped. You can unplug the Deck."
        elif self.state not in ("Disconnected", "USB error"):
            if self.state == "Starting":
                self.state = "USB off"
                self.tip = "Authorization cancelled or unavailable. See the Konsole option in the guide."
            else:
                self.state = "USB off"
                self.tip = "USB stopped. Check the cable and try Start USB again."
        self.stopping = False

    def stop(self):
        if self.child:
            self.stopping = True
            self.send(b"X0")
            self.child.stdin.close()
            until = time.monotonic() + 2
            while self.child and time.monotonic() < until:
                self.tick()
                if self.child:
                    time.sleep(0.02)
            if self.child:
                self.tip = (
                    "Waiting for SteamOS. Close any pending authorization prompt."
                )
        self.flush()

    def close(self):
        self.stop()
        if self.store:
            if self.stats[0] or self.stats[2] or self.stats[6]:
                self.mark(self.figures())
                self.mark(self.host_counts())
            self.store.close()
            try:
                atomicfile(
                    self.store.home / "Last-session.txt",
                    ("\n".join(self.trace) + "\n").encode(),
                )
            except OSError:
                pass
