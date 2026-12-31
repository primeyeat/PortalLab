# SPDX-License-Identifier: GPL-3.0-or-later
"""One local, paired iPhone. The picker alone owns USB and save state."""

from __future__ import annotations

import fcntl
import hashlib
import hmac
import ipaddress
import json
import os
import queue
import re
import secrets
import socket
import ssl
import struct
import subprocess
import tempfile
import threading
import time
from pathlib import Path

PRIVATE = tuple(
    ipaddress.ip_network(n) for n in ("192.168.0.0/16", "172.16.0.0/12", "10.0.0.0/8")
)


def private(ip):
    try:
        a = ipaddress.IPv4Address(ip)
    except ValueError:
        return False
    return any(a in network for network in PRIVATE)


def wifi_addresses():
    """Only addresses already assigned to local wireless interfaces, no discovery packets."""
    result = []
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as fd:
        for i, name in socket.if_nameindex():
            if not (
                name.startswith("wl")
                or (Path("/sys/class/net") / name / "wireless").exists()
            ):
                continue
            try:
                raw = fcntl.ioctl(
                    fd.fileno(), 0x8915, struct.pack("256s", name.encode()[:15])
                )
                ip = socket.inet_ntoa(raw[20:24])
                if private(ip) and ip not in result:
                    result.append(ip)
            except OSError:
                pass
    return result


def tls_context():
    """Generate an ephemeral TLS certificate for the QR-pinned session."""
    program = next(
        (x for x in ("/usr/bin/openssl", "/bin/openssl") if os.access(x, os.X_OK)), None
    )
    if not program:
        raise RuntimeError(
            "SteamOS OpenSSL is unavailable. The regular Deck picker still works."
        )
    with tempfile.TemporaryDirectory(prefix="portal-phone-") as name:
        d = Path(name)
        key = d / "server.key"
        cert = d / "server.crt"
        argv = [
            program,
            "req",
            "-x509",
            "-newkey",
            "rsa:2048",
            "-sha256",
            "-nodes",
            "-days",
            "1",
            "-subj",
            "/CN=Portal Lab Deck",
            "-keyout",
            str(key),
            "-out",
            str(cert),
        ]
        subprocess.run(
            argv,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=True,
            timeout=12,
        )
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.minimum_version = ssl.TLSVersion.TLSv1_2
        ctx.load_cert_chain(cert, key)
        der = ssl.PEM_cert_to_DER_cert(cert.read_text("ascii"))
        return ctx, hashlib.sha256(der).hexdigest()


def packet(value):
    return (
        json.dumps(
            value, ensure_ascii=False, separators=(",", ":"), allow_nan=False
        ).encode("utf-8")
        + b"\n"
    )


class PickerBridge:
    """Only called on the SDL main thread. All item IDs are session-local integers."""

    def __init__(self, picker):
        self.p = picker
        self.index = {id(f): i for i, f in enumerate(picker.entries)}
        self.rows = [
            dict(id=i, name=f.name, kind=f.kind, game=f.game)
            for i, f in enumerate(picker.entries)
        ]
        self.previous = None
        self.revision = 0
        self.last_write = picker.count_writes
        self.hold = 0.0
        self.paused = False
        self.save_revision = -1
        self.progress = []
        self.stars = []

    def state(self):
        p = self.p
        if p.count_writes != self.last_write:
            self.last_write = p.count_writes
            self.hold = time.monotonic() + 1.0
        ids = [self.index.get(id(f), -1) if f else -1 for f in p.tag[:7]]
        pending = any(f is not None for f in p.queue) or any(
            t in ("Placing", "Removing") for t in p.phase
        )
        saving = bool(p.store and p.store.pending) or time.monotonic() < self.hold
        book = getattr(p, "book", None)
        if book:
            saving = saving or p.saving()
            if book.change != self.save_revision:
                self.save_revision = book.change
                self.progress = book.rows()
                self.stars = [
                    i for i, f in enumerate(p.entries) if f.identity in book.stars
                ]
        ready = bool(
            p.preview
            or (
                p.ready
                and p.child
                and not p.stopping
                and p.state not in ("Disconnected", "USB error")
            )
        )
        problem = bool(p.problem)
        if problem:
            gate = "Save error. Check the Deck."
        elif getattr(p, "closing", False):
            gate = "Checking figures before closing USB."
        elif self.paused:
            gate = "Finish the confirmation on your Deck."
        elif not ready:
            gate = "Start USB on the Deck with the game closed."
        elif saving:
            gate = "Saving. Wait before switching."
        elif pending:
            gate = "Waiting for the portal…"
        elif not p.preview and not p.ons:
            gate = "Start the game. Keep the slots empty until the TV asks."
        else:
            gate = ""
        sig = (
            tuple(ids),
            ready,
            pending,
            saving,
            problem,
            gate,
            self.save_revision,
            p.child.pid if p.child and hasattr(p.child, "pid") else 0,
        )
        if self.previous != sig:
            self.revision += 1
            self.previous = sig
        return dict(
            rev=self.revision,
            slots=ids,
            phases=p.phase[:7],
            ready=ready,
            preview=bool(p.preview),
            saving=saving,
            busy=pending,
            gate=gate,
            writes=p.count_writes,
            status=p.state,
            profile=getattr(p, "save_profile", None)
            or ("Preview" if p.preview else "Personal"),
            updates=getattr(p, "writes", [0] * 8)[:7],
            checked=getattr(p, "verified", [False] * 8)[:7],
            progress=self.progress,
            favorites=self.stars,
            can_label=bool(
                book
                and not self.paused
                and not problem
                and not saving
                and not pending
                and not getattr(p, "closing", False)
                and not p.stopping
            ),
        )

    def interact(self, cmd):
        state = self.state()
        op = cmd.get("op")

        def reject(message):
            return dict(t="reply", ok=False, message=message, state=self.state())

        if op == "poll" and set(cmd) == {"op"}:
            return dict(t="state", state=state)
        if op == "hello" and set(cmd) == {"op"}:
            return dict(t="hello", v=1, state=state, items=self.rows)
        if op == "favorite" and set(cmd) == {"op", "id", "value", "rev"}:
            n = cmd["id"]
            value = cmd["value"]
            if (
                self.paused
                or getattr(self.p, "closing", False)
                or type(cmd["rev"]) is not int
                or cmd["rev"] != state["rev"]
            ):
                return reject("The portal changed. Try again.")
            if (
                type(n) is not int
                or n not in range(len(self.p.entries))
                or type(value) is not int
                or value not in (0, 1)
                or not getattr(self.p, "book", None)
            ):
                return reject("Choose a valid favorite.")
            try:
                self.p.book.favorite(self.p.entries[n], value == 1)
            except (OSError, ValueError):
                return reject("Could not save your favorite on the Deck.")
            self.p.rev += 1
            return dict(
                t="reply", ok=True, message="Favorites updated", state=self.state()
            )
        if op not in ("place", "remove", "keep", "label"):
            return reject("Unsupported action.")
        if state["gate"] and not (op == "label" and state["can_label"]):
            return reject(state["gate"])
        if type(cmd.get("rev")) != int or cmd["rev"] != state["rev"]:
            return reject("The portal changed. Check the slots and try again.")
        p = self.p
        if op == "place" and set(cmd) == {"op", "rev", "id", "player"}:
            idx = cmd.get("id")
            player = cmd.get("player")
            if (
                type(idx) != int
                or not 0 <= idx < len(p.entries)
                or type(player) != int
                or player not in (0, 1)
            ):
                return reject("Choose a valid figure and player.")
            f = p.entries[idx]
            slot = f.role(player)
            if any(x and x.identity == f.identity for x in p.tag + p.queue):
                return reject("This backup is already on the portal.")
            if f.kind == "Bottom" and (
                not p.tag[player] or p.tag[player].kind != "Top"
            ):
                return reject("Choose a top for this player first.")
            try:
                if not p.preview:
                    if getattr(p, "book", None):
                        p.book.inspect(f)
                    else:
                        p.store.read(f)
            except (OSError, ValueError):
                return reject("Check the working copy on the Deck.")
            p.choose(f, player)
            if p.tag[slot] is not f and p.queue[slot] is not f:
                return reject("Could not place that figure. Check the Deck.")
            msg = "Selected " + f.name
        elif op == "remove" and set(cmd) == {"op", "slot", "rev"}:
            slot = cmd.get("slot")
            if type(slot) != int or slot not in (0, 1, 4, 5, 6):
                return reject("Choose an active slot.")
            if not p.tag[slot] and not (slot < 2 and p.tag[slot + 2]):
                return reject("The slot is empty.")
            p.eject(slot)
            if p.tag[slot] and p.phase[slot] not in ("Removing", "Saving"):
                return reject("Check the USB status on the Deck.")
            msg = "Removing figure"
        elif (
            op == "keep"
            and set(cmd) == {"op", "rev", "id"}
            and getattr(p, "book", None)
        ):
            idx = cmd.get("id")
            if type(idx) != int or not 0 <= idx < len(p.entries):
                return reject("Choose a current slot.")
            f = p.entries[idx]
            if p.preview:
                return reject("Preview mode does not write saves.")
            if f not in p.tag or not p.verified[p.tag.index(f)]:
                return reject("Wait for a verified slot on the Deck.")
            if not p.check_now(p.tag.index(f), "keep"):
                return reject("Check the USB status on the Deck.")
            msg = "Checking a copy of " + f.name
        elif (
            op == "label"
            and set(cmd) == {"op", "rev", "id", "boss"}
            and getattr(p, "book", None)
        ):
            idx = cmd.get("id")
            boss = cmd.get("boss")
            if (
                type(idx) != int
                or not 0 <= idx < len(p.entries)
                or type(boss) != str
                or len(boss) > 80
            ):
                return reject("Choose a trap and villain.")
            f = p.entries[idx]
            try:
                if not p.book.label(f, boss):
                    return reject("Choose a matching villain for this trap.")
                p.rev += 1
                msg = "Villain label updated"
            except (OSError, ValueError):
                return reject("Save the trap on the Deck before editing its label.")
        else:
            return reject("Check your selection.")
        return dict(t="reply", ok=True, message=msg, state=self.state())


class Command:
    def __init__(self, msg, generation):
        self.msg = msg
        self.generation = generation
        self.due = time.monotonic() + 1.8
        self.result = None
        self.ready = threading.Event()


class Remote:
    """One-use QR. No file server, browser, discovery or outbound network calls."""

    def __init__(self, bridge, ip, *, local_test=False):
        if not (private(ip) or (local_test and ip == "127.0.0.1")):
            raise ValueError("A local Wi-Fi address is required.")
        self.picker = bridge
        self.ip = ip
        self.stop_event = threading.Event()
        self.lock = threading.RLock()
        self.slots = threading.BoundedSemaphore(4)
        self.commands = queue.Queue(8)
        self.server = None
        self.sessions = set()
        self.invite = secrets.token_urlsafe(24)
        self.secret = None
        self.code = ""
        self.expires = 0.0
        self.linked = False
        self.generation = 0
        self.error = ""
        self.thread = threading.Thread(
            target=self._serve, daemon=True, name="PortalPhone"
        )

    def start(self):
        self.thread.start()

    def info(self):
        with self.lock:
            return self.code, self.linked, bool(self.secret), self.error

    def _serve(self):
        try:
            ctx, pin = tls_context()
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
                listener.bind((self.ip, 0))
                listener.listen(4)
                listener.settimeout(0.35)
                port = listener.getsockname()[1]
                with self.lock:
                    if self.stop_event.is_set():
                        return
                    self.server = listener
                    self.expires = time.monotonic() + 180
                    self.code = f"PLDECK1|{self.ip}|{port}|{pin}|{self.invite}"
                while not self.stop_event.is_set():
                    with self.lock:
                        if self.secret is None and time.monotonic() >= self.expires:
                            self.code = ""
                            self.invite = ""
                            if not self.error:
                                self.error = "The pairing code expired. Tap New code to try again."
                            break
                    try:
                        conn, peer = listener.accept()
                    except socket.timeout:
                        continue
                    if not (
                        private(peer[0])
                        or (self.ip == "127.0.0.1" and peer[0] == self.ip)
                    ) or not self.slots.acquire(False):
                        conn.close()
                        continue
                    threading.Thread(
                        target=self._session,
                        args=(ctx, conn),
                        daemon=True,
                        name="PhoneSession",
                    ).start()
        except (OSError, subprocess.SubprocessError, RuntimeError) as err:
            if not self.stop_event.is_set():
                with self.lock:
                    self.error = (
                        str(err)
                        if isinstance(err, RuntimeError)
                        else "Could not start phone pairing. Check Wi-Fi and SteamOS OpenSSL."
                    )
        finally:
            with self.lock:
                self.server = None
                self.code = ""

    def _session(self, ctx, conn):
        sock = None
        generation = -1
        try:
            conn.settimeout(4)
            sock = ctx.wrap_socket(conn, server_side=True)
            with self.lock:
                if self.stop_event.is_set():
                    return
                self.sessions.add(sock)
            with sock.makefile("rb", buffering=1024) as rx:

                def line():
                    data = rx.readline(1025)
                    if len(data) > 1024 or not data.endswith(b"\n"):
                        raise ValueError()
                    msg = json.loads(data)
                    if type(msg) != dict or any(
                        type(v) not in (str, int) for v in msg.values()
                    ):
                        raise ValueError()
                    return msg

                hello = line()
                if set(hello) != {"op", "token", "phone"} or hello.get("op") != "join":
                    return
                phone = hello["phone"]
                token = hello["token"]
                if not (
                    type(phone) == str
                    and type(token) == str
                    and re.fullmatch("[a-f0-9]{64}", phone)
                    and token.isascii()
                ):
                    return
                with self.lock:
                    if self.stop_event.is_set():
                        return
                    if self.secret is None:
                        if (
                            time.monotonic() >= self.expires
                            or not self.invite
                            or not hmac.compare_digest(token, self.invite)
                        ):
                            return
                        self.secret = phone
                        self.invite = ""
                        self.code = ""
                    elif not hmac.compare_digest(phone, self.secret):
                        return
                    self.generation += 1
                    generation = self.generation
                    self.linked = True
                    old = [s for s in self.sessions if s is not sock]
                for x in old:
                    try:
                        x.shutdown(socket.SHUT_RDWR)
                    except OSError:
                        pass
                sock.settimeout(12)
                message = {"op": "hello"}
                while not self.stop_event.is_set():
                    with self.lock:
                        if self.generation != generation:
                            break
                    req = Command(message, generation)
                    self.commands.put_nowait(req)
                    if not req.ready.wait(2.2) or not req.result:
                        break
                    sock.sendall(req.result)
                    message = line()
                    if message.get("op") not in (
                        "poll",
                        "place",
                        "remove",
                        "keep",
                        "label",
                        "favorite",
                        "bye",
                    ):
                        break
                    if message.get("op") == "bye" and set(message) == {"op"}:
                        with self.lock:
                            if self.generation == generation:
                                self.secret = None
                                self.code = ""
                                self.expires = 0.0
                                self.generation += 1
                                self.linked = False
                                self.error = (
                                    "Phone disconnected. Tap New code to pair again."
                                )
                        break
                    if message.get("op") == "poll":
                        time.sleep(0.025)
        except (OSError, ValueError, TypeError, queue.Full, RecursionError):
            pass
        finally:
            with self.lock:
                self.sessions.discard(sock)
                if self.generation == generation:
                    self.linked = False
            if sock is not None:
                sock.close()
            conn.close()
            self.slots.release()

    def tick(self):
        for _ in range(4):
            try:
                req = self.commands.get_nowait()
            except queue.Empty:
                return
            try:
                with self.lock:
                    if (
                        self.stop_event.is_set()
                        or req.generation != self.generation
                        or time.monotonic() > req.due
                    ):
                        continue
                result = self.picker.interact(req.msg)
                req.result = packet(result)
            except (TypeError, ValueError, IndexError, OSError):
                req.result = packet(
                    dict(
                        t="reply",
                        ok=False,
                        message="Check the Deck and try again.",
                        state=self.picker.state(),
                    )
                )
            finally:
                req.ready.set()

    def stop(self):
        self.stop_event.set()
        with self.lock:
            self.generation += 1
            self.invite = ""
            self.secret = None
            self.code = ""
            self.linked = False
            sockets = list(self.sessions)
            if self.server is not None:
                sockets.append(self.server)
        for fd in sockets:
            try:
                fd.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                fd.close()
            except OSError:
                pass
        self.tick()
