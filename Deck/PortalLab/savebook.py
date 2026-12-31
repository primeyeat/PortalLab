# SPDX-License-Identifier: GPL-3.0-or-later
"""Profile-local, verified copies. The game owns the contents of all 1 KiB images."""

from __future__ import annotations

import hashlib
import json
import re
import struct
import time
from pathlib import Path

from library import BadImage, Portal, Store, atomicfile, raw

HERE = Path(__file__).resolve().parent
PROFILES = ("Personal", "Co-op")
WORDS = (
    json.loads((HERE / "traps.json").read_text("utf-8"))
    if (HERE / "traps.json").is_file()
    else {}
)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def bits(file):
    b = raw(file)
    if len(b) != 1024:
        raise BadImage("Incorrect working copy size.")
    return b


def private_directory(path):
    if path.is_symlink():
        raise BadImage("Please use a regular progress directory.")
    path.mkdir(exist_ok=True, mode=0o700)
    if not path.is_dir() or path.is_symlink():
        raise BadImage("Progress directory unavailable.")
    return path


class SaveBook:
    """Never use a name provided over Wi-Fi as a path. Copy before replacing.
    The live file remains readable by the original picker. History is immutable.
    """

    def __init__(self, store, entries):
        self.store = store
        self.entries = entries
        self.by_id = {f.identity: f for f in entries}
        self.saves = {}
        self.change = 0
        self.labels = {}
        self.stars = set()
        self.pending_archive = {}
        self.active = {}
        self.stamps = {}
        self.problem = ""
        self.health = {}
        if not store:
            return
        self.home = store.home
        self.history = private_directory(self.home / "History")
        self.starfile = self.home / "Favorites.json"
        if self.starfile.is_symlink():
            raise BadImage("Please check the favorites file.")
        if self.starfile.is_file():
            lst = json.loads(raw(self.starfile, 512 * 1024))
            if not isinstance(lst, list):
                raise BadImage("Please check the favorites file.")
            self.stars = {k for k in lst if isinstance(k, str) and k in self.by_id}
        self.notes = self.home / "Trap-labels.json"
        if self.notes.is_symlink():
            raise BadImage("Check the labels file.")
        if self.notes.is_file():
            obj = json.loads(raw(self.notes, 1024 * 1024))
            if type(obj) != dict:
                raise BadImage("Check the labels file.")
            for key, entry in obj.items():
                if key not in self.by_id or type(entry) != dict:
                    continue
                info = WORDS.get(self.by_id[key].name, {})

                def valid(version, villain):
                    return (
                        type(version) is str
                        and re.fullmatch("[0-9a-f]{64}", version)
                        and type(villain) is str
                        and (not villain or villain in info.get("choices", []))
                    )

                last, name = entry.get("digest"), entry.get("villain")
                if valid(last, name):
                    versions = entry.get("versions", {})
                    if type(versions) is not dict:
                        versions = {}
                    matches = {k: v for k, v in versions.items() if valid(k, v)}
                    matches[last] = name
                    self.labels[key] = {
                        "villain": name,
                        "digest": last,
                        "versions": matches,
                    }
        existing = {p.stem for p in self.home.glob("*.dump")}
        previous = {p.name for p in self.history.iterdir() if p.is_dir()}
        for key in existing | previous:
            f = self.by_id.get(key)
            if not f:
                continue
            try:
                where = self.folder(key)
                current = self.home / (key + ".dump")
                if not current.exists() and not current.is_symlink():
                    safe = self.last(key)
                    if safe is None:
                        continue
                    latest = bits(safe)
                    if safe.name.split("-")[-1] != digest(latest) + ".dump":
                        raise BadImage("Archive verification failed")
                    atomicfile(current, latest)
                data = bits(current)
                old = self.home / (key + ".previous")
                if old.is_file() and not any(where.glob("*.dump")):
                    self.archive(key, bits(old), stamp=old.stat().st_mtime_ns)
                self.archive(key, data, stamp=current.stat().st_mtime_ns)
                self.update(key, data, current.stat().st_mtime_ns // 1_000_000_000)
            except (OSError, ValueError):
                self.health[key] = "Check this working copy in Progress."

    def favorite(self, f, value):
        if f.identity not in self.by_id:
            raise BadImage("Unknown figure.")
        chosen = self.stars.copy()
        if value:
            chosen.add(f.identity)
        else:
            chosen.discard(f.identity)
        if self.store:
            atomicfile(
                self.starfile,
                json.dumps(sorted(chosen), separators=(",", ":")).encode(),
            )
        self.stars = chosen
        self.change += 1

    def folder(self, key):
        if key not in self.by_id:
            raise BadImage("Unknown backup.")
        return private_directory(self.history / key)

    def last(self, key):
        choices = self.files(key)
        return choices[-1] if choices else None

    def files(self, key):
        d = self.folder(key)
        return sorted(
            x
            for x in d.glob("*.dump")
            if re.fullmatch("[0-9]{20}-[0-9a-f]{64}\\.dump", x.name)
            and not x.is_symlink()
        )

    def archive(self, key, data, stamp=None):
        if len(data) != 1024:
            raise BadImage("Incorrect checkpoint size.")
        version = digest(data)
        prior = self.last(key)
        if prior and prior.name.endswith("-" + version + ".dump"):
            if bits(prior) != data:
                raise BadImage("Prior checkpoint damaged.")
            return
        tick = stamp or time.time_ns()
        if prior:
            tick = max(tick, int(prior.name[:20]) + 1)
        dst = self.folder(key) / ("%020d-%s.dump" % (tick, version))
        atomicfile(dst, data)
        if bits(dst) != data:
            raise BadImage("Could not verify checkpoint.")
        self.change += 1

    def update(self, key, data, stamp=None):
        checksum = digest(data)
        self.active[key] = checksum
        self.stamps[key] = int(stamp if stamp is not None else time.time())
        self.saves[key] = dict(when=self.stamps[key], versions=len(self.files(key)))
        self.health.pop(key, None)
        self.change += 1

    def inspect(self, f):
        if not self.store:
            return f.origin
        key = f.identity
        if key in self.health:
            raise BadImage(self.health[key])
        if key in self.store.pending:
            raise BadImage("Saving is still in progress.")
        path = self.home / (key + ".dump")
        if key in self.active:
            data = bits(path)
            if digest(data) != self.active[key]:
                raise BadImage("Progress was changed outside Portal Lab.")
            return data
        if path.exists() or path.is_symlink():
            raise BadImage("Progress changed. Reopen the picker.")
        return f.origin

    def write(self, updates, freeze=False):
        if not self.store:
            return
        # The old image must have a checkpoint before its working file changes.
        for key, data in updates.items():
            if key not in self.by_id or len(data) != 1024:
                raise BadImage("Incorrect pending image.")
            current = self.home / (key + ".dump")
            if current.exists() or current.is_symlink():
                prior = bits(current)
                if self.active.get(key) != digest(prior) and prior != data:
                    raise BadImage("Unexpected external change.")
                if key in self.pending_archive and prior != data and freeze:
                    self.archive(key, prior)
            elif key in self.active:
                raise BadImage("Working copy missing.")
        self.store.flush()
        for key, data in updates.items():
            if bits(self.home / (key + ".dump")) != data:
                raise BadImage("Check after writing failed.")
            self.pending_archive[key] = data
            self.active[key] = digest(data)
            self.health.pop(key, None)
            self.change += 1
        if freeze:
            self.freeze()

    def freeze(self):
        for key, data in list(self.pending_archive.items()):
            self.archive(key, data)
            self.update(key, data)
            del self.pending_archive[key]

    def _portrait(self, f):
        """Match earlier confirmations to the exact saved version when rolling back."""
        if f.kind != "Trap":
            return "", False
        key = f.identity
        base = digest(f.origin)
        current = self.active.get(key, base)
        label = self.labels.get(key, {})
        confirmed = label.get("versions", {})
        if current in confirmed:
            return confirmed[current], False
        preset = WORDS.get(f.name, {}).get("boss", "")
        if current == base:
            return preset, False
        # A game write can reflect an upgrade or a different villain.
        # Show the most recent portrait as a hint and ask the player to check it.
        return label.get("villain", preset), True

    def note(self, f):
        return self._portrait(f)[0]

    def unconfirmed(self, f):
        return self._portrait(f)[1]

    def label(self, f, villain):
        info = WORDS.get(f.name, {})
        if f.kind != "Trap" or not info.get("element") or type(villain) != str:
            return False
        if villain and villain not in info.get("choices", []):
            return False
        if self.store and f.identity not in self.saves and not info.get("boss"):
            raise BadImage("Wait for a trap write or use Keep copy first.")
        data = self.inspect(f)
        version = digest(data)
        versions = self.labels.get(f.identity, {}).get("versions", {}).copy()
        versions.pop(version, None)
        versions[version] = villain
        # Bound the small index independently of the unpruned working files.
        while len(versions) > 64:
            del versions[next(iter(versions))]
        row = {"villain": villain, "digest": version, "versions": versions}
        new = {**self.labels, f.identity: row}
        if self.store:
            atomicfile(self.notes, json.dumps(new, separators=(",", ":")).encode())
        self.labels = new
        self.change += 1
        return True

    def rows(self):
        arr = []
        for i, f in enumerate(self.entries):
            key = f.identity
            if (
                key not in self.saves
                and key not in self.labels
                and key not in self.health
            ):
                continue
            item = self.saves.get(key, {})
            arr.append(
                dict(
                    id=i,
                    when=item.get("when", 0),
                    versions=item.get("versions", 0),
                    boss=self.note(f),
                    confirm=self.unconfirmed(f),
                    error=key in self.health,
                )
            )
        return arr

    def restore(self, f, file):
        """Restore is a local choice in the Deck UI with USB stopped."""
        key = f.identity
        if not self.store or file not in self.files(key):
            raise BadImage("Choose a saved version.")
        data = bits(file)
        if file.name.split("-")[-1] != digest(data) + ".dump":
            raise BadImage("Archive verification failed.")
        current = self.inspect(f)
        if current == data:
            return
        self.archive(key, current)
        self.store.pending[key] = data
        self.write({key: data}, freeze=True)

    def keep(self, f):
        if not self.store:
            raise BadImage("Preview does not save copies.")
        data = self.inspect(f)
        self.store.pending[f.identity] = data
        self.write({f.identity: data}, freeze=True)


class SavePortal(Portal):
    """Read back complete images and only eject a verified USB revision."""

    QUIET = 1.1

    def __init__(self, base, preview=False, sudo=False, profile="Personal"):
        super().__init__(base, preview, sudo)
        self.save_profile = None
        self.primary = self.store
        self.book = None
        self.helper = HERE / "bin" / "portal-usb"
        self.jobs = {}
        self.first = {}
        self.writes = [0] * 8
        self.until = [0.0] * 8
        self.verified = [False] * 8
        self.write_misses = 0
        self.due_archive = 0.0
        self.closing = False
        self.on_closed = None
        self.issue = ""
        self.mark("Save verification enabled / v1.0")
        if profile or preview:
            self.select_profile("Personal" if preview else profile)

    def select_profile(self, name):
        if name not in PROFILES or self.save_profile or self.child:
            raise BadImage("Choose a profile before starting USB.")
        other = None
        try:
            if not self.preview and name == "Co-op":
                other = Store(self.primary.home / "Co-op")
            self.book = SaveBook(other or self.primary, self.entries)
        except Exception:
            if other:
                other.close()
            raise
        self.store = other or self.primary
        self.save_profile = "Preview" if self.preview else name
        if not self.preview:
            self.tip = (
                self.save_profile
                + "   /   "
                + str(len(self.book.saves))
                + " saved figures. Start USB with the slots empty."
            )
            if self.book.health:
                self.tip += " Check the Saves panel for unreadable files."
            self.mark("Profile " + self.save_profile)
        self.rev += 1

    def start(self):
        if self.save_profile and not self.preview and not self.problem:
            super().start()
            if self.child:
                self.write_misses = 0

    def host_counts(self):
        # The helper reports at most three rejected HID writes per process.
        # This is separate from the count of actual writes to each live slot.
        missed = str(self.write_misses) if self.write_misses < 3 else "3+"
        q = self.query_info or self.latest_miss
        return (
            f"Model  {self.resets}    On/off  {self.ons}/{self.offs}    "
            f"Missed Q  {self.stats[6]}  {q}    Missed W  {missed}  {self.write_info}"
        )

    def reset_slots(self):
        super().reset_slots()
        self.jobs.clear()
        self.first.clear()
        self.writes = [0] * 8
        self.until = [0.0] * 8
        self.verified = [False] * 8
        self.closing = False

    def saving(self):
        return bool(
            self.jobs
            or self.due_archive
            or (self.store and self.store.pending)
            or time.monotonic() < max(self.until)
            or any(
                self.tag[i] and self.writes[i] and not self.verified[i]
                for i in range(8)
            )
        )

    def insert(self, i, f):
        if not self.preview:
            if not self.book or self.problem:
                return
            try:
                self.book.inspect(f)
            except (OSError, ValueError) as err:
                self.tip = "Could not load " + f.name + ". " + str(err)
                self.rev += 1
                return
        super().insert(i, f)

    def choose(self, f, player=0):
        if self.preview:
            return super().choose(f, player)
        if not self.book or self.problem or self.closing or self.saving():
            self.tip = "Wait for the current save or swap to finish."
            self.rev += 1
            return
        try:
            self.book.inspect(f)
        except (OSError, ValueError) as err:
            self.tip = "Could not load " + f.name + ". " + str(err)
            self.rev += 1
            return
        if any(
            other and other.identity == f.identity for other in self.tag + self.queue
        ):
            self.tip = "That backup is already in a slot."
            self.rev += 1
            return
        super().choose(f, player)

    def drop(self, i):
        if self.preview:
            return super().drop(i)
        if (
            not self.tag[i]
            or self.phase[i] == "Removing"
            or self.problem
            or self.closing
        ):
            return
        self.jobs[i] = {
            "mode": "remove",
            "wait": False,
            "due": max(time.monotonic() + 0.2, self.until[i]),
        }
        self.phase[i] = "Saving"
        self.rev += 1

    def check_now(self, i, mode):
        if not self.tag[i] or not self.send(bytes((70, i))):
            self.broken(i, "The USB helper did not answer.")
            return False
        self.jobs[i] = {"mode": mode, "wait": True, "due": time.monotonic() + 3}
        self.rev += 1
        return True

    def broken(self, i, why):
        self.issue = why
        self.problem = (
            "Slot "
            + str(i + 1)
            + " · "
            + why
            + " Keep the game open until saving finishes."
        )
        self.jobs.pop(i, None)
        self.first.pop(i, None)
        self.queue[i] = None
        if self.tag[i]:
            self.phase[i] = "Check save"
        self.closing = False
        self.mark("Save verification paused slot " + str(i))
        self.rev += 1

    def retry(self):
        self.issue = ""
        self.problem = ""
        self.flush()
        if self.problem:
            return
        for i, f in enumerate(self.tag):
            if f and self.phase[i] == "Check save":
                self.check_now(i, "keep")
        self.rev += 1

    def line(self, text):
        if text.startswith("unhandled-write HID "):
            self.write_misses += 1
        # Never pass a private snapshot or raw W notification to trace logging.
        if text.startswith("image"):
            a = text.split()
            try:
                if len(a) != 4 or a[0] not in ("image0", "image1"):
                    raise ValueError()
                i = int(a[1])
                serial = int(a[2])
                if not 0 <= i < 8 or not 0 <= serial <= 0xFFFFFFFF or len(a[3]) != 1024:
                    raise ValueError()
                half = bytes.fromhex(a[3])
                if len(half) != 512:
                    raise ValueError()
                if not self.tag[i] or i not in self.jobs:
                    return
                if a[0] == "image0":
                    self.first[i] = (serial, half)
                    return
                version, left = self.first.pop(i, (-1, b""))
                if version != serial or len(left) != 512:
                    raise ValueError()
                self.complete(i, serial, left + half)
            except (ValueError, IndexError):
                self.mark("Invalid save response. No slot released.")
            return
        if text.startswith("newer "):
            i = int(text.split()[1])
            if 0 <= i < 8 and self.tag[i]:
                self.jobs[i] = dict(
                    mode="remove", wait=False, due=time.monotonic() + self.QUIET
                )
                self.phase[i] = "Saving"
                self.mark("Write during swap. Retrying slot " + str(i))
                self.rev += 1
            return
        if text.startswith("busy "):
            i = int(text.split()[1])
            if 0 <= i < 8 and i in self.jobs:
                self.broken(i, "Slot busy. Check the Deck.")
                return
        if text.startswith("empty "):
            i = int(text.split()[1])
            if 0 <= i < 8:
                self.jobs.pop(i, None)
                self.first.pop(i, None)
                self.writes[i] = 0
                self.verified[i] = False
                self.until[i] = 0.0
        if text.startswith("change "):
            i = int(text.split()[1])
            if i not in range(8) or not self.tag[i] or not self.store:
                return
            super().line(text)
            self.writes[i] += 1
            self.verified[i] = False
            self.until[i] = time.monotonic() + self.QUIET
            self.due_archive = time.monotonic() + 0.55
            self.phase[i] = "Saving"
            if i in self.jobs and not self.jobs[i]["wait"]:
                self.jobs[i]["due"] = self.until[i]
            return
        super().line(text)
        if text.startswith("added ") and not self.preview:
            i = int(text.split()[1])
            if i in range(8) and self.tag[i] and i not in self.jobs:
                self.check_now(i, "load")

    def complete(self, i, serial, data):
        f = self.tag[i]
        job = self.jobs.pop(i)
        mode = job["mode"]
        key = f.identity
        try:
            if serial != self.writes[i] or bytes(self.data[i]) != data:
                if serial <= self.writes[i]:
                    raise BadImage("USB readback mismatch.")
                # Only a newer image from the live slot can replace missing deltas.
                self.data[i] = bytearray(data)
                self.writes[i] = serial
                self.store.pending[key] = data
                self.until[i] = time.monotonic() + self.QUIET
                self.due_archive = time.monotonic() + 0.55
                self.mark("Recovered a newer live slot " + str(i))
            self.flush(freeze=True)
            if self.problem:
                raise BadImage("Working file could not be verified.")
            if self.book.inspect(f) != data:
                raise BadImage("Saved bytes did not match USB.")
            if mode == "keep":
                self.book.keep(f)
            self.verified[i] = True
            self.mark("Verified slot " + str(i) + " updates " + str(serial))
            if mode == "remove":
                if self.until[i] > time.monotonic():
                    self.jobs[i] = dict(mode="remove", wait=False, due=self.until[i])
                    return
                if not self.send(b"E" + bytes([i]) + struct.pack("<I", serial)):
                    raise BadImage("Eject interrupted.")
                self.phase[i] = "Removing"
                self.jobs[i] = dict(mode="eject", wait=True, due=time.monotonic() + 6.0)
            elif key in self.book.saves:
                self.phase[i] = "Saved" if serial or mode == "keep" else "Reloaded"
            elif self.phase[i] in ("Saving", "Check save"):
                self.phase[i] = "Read"
        except (OSError, ValueError):
            self.broken(i, "Save verification failed. Check free space and retry.")
        self.rev += 1

    def flush(self, freeze=False):
        if not self.store or not self.book:
            return
        if not self.store.pending and not (freeze and self.book.pending_archive):
            return
        updates = dict(self.store.pending)
        try:
            self.book.write(updates, freeze=freeze)
            self.next_save = 0
            if freeze:
                self.due_archive = 0.0
            if not self.issue:
                self.problem = ""
        except (OSError, ValueError):
            for key, data in updates.items():
                self.store.pending.setdefault(key, data)
            self.problem = "Save failed. Check free space and use Retry in Saves."
            self.next_save = time.monotonic() + 2
            self.due_archive = self.next_save
        self.rev += 1

    def tick(self):
        super().tick()
        if not self.book or self.preview:
            return
        now = time.monotonic()
        if self.due_archive and now >= self.due_archive:
            self.flush(freeze=True)
            if not self.problem:
                self.due_archive = 0.0
        if self.child and not self.stopping:
            for i, job in list(self.jobs.items()):
                if job["due"] > now:
                    continue
                if job["wait"]:
                    if self.closing and job["mode"] == "eject":
                        self.jobs.pop(i, None)
                    else:
                        self.broken(i, "No save confirmation. Check the connection.")
                elif now >= self.until[i] and not self.problem:
                    self.check_now(i, job["mode"])
            for i, f in enumerate(self.tag):
                if (
                    f
                    and i not in self.jobs
                    and self.writes[i]
                    and not self.verified[i]
                    and now >= self.until[i]
                    and not self.problem
                    and self.phase[i] != "Removing"
                ):
                    self.check_now(i, "save")
        if self.closing and not self.jobs and not self.saving() and not self.problem:
            self.flush(freeze=True)
            if not self.problem:
                self.closing = False
                super().stop()
                if self.on_closed:
                    self.on_closed()

    def shutdown_safely(self, on_closed=None):
        if self.problem:
            self.tip = "Check Saves before stopping USB."
            self.rev += 1
            return
        self.closing = True
        self.on_closed = on_closed
        self.queue = [None] * 8
        if self.preview or not self.child:
            self.closing = False
            self.flush(freeze=True)
            if not self.problem and on_closed:
                on_closed()
            return
        for i, f in enumerate(self.tag):
            if f and self.phase[i] != "Removing" and i not in self.jobs:
                self.jobs[i] = dict(
                    mode="stop", wait=False, due=max(self.until[i], time.monotonic())
                )
        self.tip = "Checking saved figures before stopping USB…"
        self.rev += 1

    def stop(self):
        super().stop()
        self.flush(freeze=True)

    def close(self):
        try:
            super().close()
        finally:
            if self.primary and self.primary is not self.store:
                self.primary.close()
