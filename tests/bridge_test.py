"""Loopback-only checks using labelled, synthetic 1 KiB samples."""

import sys, os, time, ssl, tempfile, socket, threading, json, hashlib, secrets, unittest
from types import SimpleNamespace
from pathlib import Path

sys.path[:0] = ["Deck/PortalLab", "Deck/PortalLab/vendor"]
from bridge import PickerBridge, Remote, private, packet, Command
from library import Portal

os.umask(0o077)


class Controller(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir="build")
        self.base = Path(self.temp.name)
        files = self.base / "Dumps" / "4. Examples"
        files.mkdir(parents=True)
        for i, k in enumerate(
            ["Alpha", "Beta", "Water Trap", "Extra Top", "Lower Bottom", "Copy", "Item"]
        ):
            (files / (k + ".dump")).write_bytes(
                bytes([1 if k == "Copy" else i + 1]) * 1024
            )
        self.p = p = Portal(self.base)
        self.sent = []
        p.send = lambda s: self.sent.append(s) or True
        self.b = PickerBridge(p)
        self.ids = {f.name: i for i, f in enumerate(p.entries)}

    def tearDown(self):
        self.p.child = None
        self.p.close()
        self.temp.cleanup()

    def start(self):
        p = self.p
        p.child = SimpleNamespace(pid=1)
        p.line("ready")
        p.line("attached 2")
        p.line("configured")
        self.assertFalse(self.op("place", id=self.ids["Alpha"], player=0)["ok"])
        p.line("reset control")
        p.line("active 1")

    def op(self, k, **kwargs):
        kwargs.setdefault("rev", self.b.state()["rev"])
        return self.b.interact(dict(op=k, **kwargs))

    def test_edit(self):
        p = self.p
        ids = self.ids
        origin = next((self.base / "Dumps").rglob("Alpha.dump"))
        self.assertFalse(self.op("place", id=ids["Alpha"], player=0)["ok"])
        self.assertFalse(self.sent)
        self.start()
        self.assertFalse(self.op("place", id=ids["Lower Bottom"], player=1)["ok"])
        before = self.b.state()["rev"]
        self.assertTrue(self.op("place", id=ids["Alpha"], player=0)["ok"])
        self.assertEqual(self.sent[-1], b"P\0" + bytes([1]) * 1024)
        self.assertFalse(self.op("remove", slot=0)["ok"])
        p.line("added 0")
        p.line("read 0")
        self.assertFalse(self.op("place", rev=before, id=ids["Beta"], player=0)["ok"])
        self.assertFalse(self.op("place", id=ids["Copy"], player=1)["ok"])
        self.assertFalse(self.op("place", id=ids["Alpha"], player=1)["ok"])
        p.line("change 0 1 " + "88" * 16)
        self.assertTrue(p.store.pending and self.b.state()["saving"])
        self.assertFalse(self.op("remove", slot=0)["ok"])
        p.flush()
        self.assertTrue(self.b.state()["saving"])
        self.assertFalse(self.op("place", id=ids["Beta"], player=0)["ok"])
        time.sleep(1.05)
        self.assertFalse(self.b.state()["saving"])
        self.assertEqual(origin.read_bytes(), bytes([1]) * 1024)
        self.assertEqual(p.store.read(p.tag[0])[16:32], b"\x88" * 16)
        self.assertTrue(self.op("place", id=ids["Water Trap"], player=0)["ok"])
        p.line("added 4")
        stamp = self.b.state()["rev"]
        p.choose(p.entries[ids["Item"]])
        p.line("added 5")
        result = self.op("place", rev=stamp, id=ids["Beta"], player=0)
        self.assertFalse(result["ok"])
        self.assertIn("portal changed", result["message"])
        self.b.paused = True
        self.assertFalse(self.op("remove", slot=0)["ok"])
        self.b.paused = False
        self.assertTrue(self.op("place", id=ids["Beta"], player=0)["ok"])
        self.assertEqual(self.sent[-1], b"D\0")
        self.assertTrue(self.b.state()["busy"])
        p.line("leaving 0")
        p.line("empty 0")
        self.assertEqual(self.sent[-1], b"P\0" + bytes([2]) * 1024)
        p.line("added 0")
        p.line("read 0")
        self.assertEqual(p.tag[4].name, "Water Trap")
        self.assertTrue(self.op("remove", slot=0)["ok"])
        p.line("empty 0")
        self.assertTrue(self.op("place", id=ids["Alpha"], player=0)["ok"])
        self.assertEqual(self.sent[-1][18:34], b"\x88" * 16)
        p.line("added 0")
        p.problem = "Write attempt pending"
        self.assertFalse(self.op("remove", slot=4)["ok"])
        p.problem = ""
        p.line("disconnected")
        self.assertFalse(self.op("remove", slot=0)["ok"])
        self.assertEqual(origin.read_bytes(), bytes([1]) * 1024)

    def test_invalid_requests(self):
        self.start()
        h = self.b.interact(dict(op="hello"))
        self.assertEqual(set(h["items"][0]), {"id", "game", "kind", "name"})
        self.assertNotIn(str(self.base), str(h))
        self.assertNotIn(self.p.entries[0].identity, str(h))
        for op, params in [
            ("start", {}),
            ("stop", {}),
            ("exit", {}),
            ("clear", {}),
            ("remove", dict(slot=-1)),
            ("remove", dict(slot=7)),
            ("remove", dict(slot=0)),
            ("place", dict(id=-1, player=0)),
            ("place", dict(id=0, player=2)),
            ("place", dict(id=0, player=False)),
            ("place", dict(id=5, player=1, file="ignored")),
            ("place", dict(id=0, player=1, rev=-4)),
        ]:
            self.assertFalse(self.op(op, **params)["ok"])
        self.assertFalse(self.sent)
        for forbidden in (
            "8.8.8.8",
            "0.0.0.0",
            "::1",
            "127.0.0.1",
            "169.254.1.1",
            "172.32.0.1",
            "10.00.1.3",
        ):
            self.assertFalse(private(forbidden))
            with self.assertRaises(ValueError):
                Remote(self.b, forbidden)
        for allowed in ("192.168.10.11", "172.31.0.4", "10.0.2.6"):
            self.assertTrue(private(allowed))

    def test_local_tls(self):
        self.start()
        server = Remote(self.b, "127.0.0.1", local_test=True)
        server.start()

        def until(f):
            for _ in range(500):
                if f():
                    return
                time.sleep(0.01)
            self.fail("timeout")

        until(lambda: server.info()[0] or server.info()[3])
        code = server.info()[0]
        self.assertTrue(code)
        _, ip, port, pin, token = code.split("|")

        def client(handshake):
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            sock = ctx.wrap_socket(socket.create_connection((ip, int(port)), timeout=3))
            self.assertEqual(
                hashlib.sha256(sock.getpeercert(binary_form=True)).hexdigest(), pin
            )
            sock.sendall(packet(handshake))
            return sock

        a = dict(op="join", token=token, phone=secrets.token_hex(32))
        other = dict(a, phone=secrets.token_hex(32))
        for denied in [dict(op="poll"), dict(a, token="invalid")]:
            with client(denied) as s:
                self.assertFalse(s.recv(4))
        with client(a) as s, s.makefile("rb") as lines:
            until(lambda: not server.commands.empty())
            server.tick()
            hello = json.loads(lines.readline())
            self.assertEqual(hello["t"], "hello")
            self.assertEqual(len(hello["items"]), 7)
            self.assertFalse(server.info()[0])
            with client(other) as s2:
                self.assertFalse(s2.recv(4))
            s.sendall(
                packet(
                    dict(
                        op="place",
                        player=0,
                        id=self.ids["Alpha"],
                        rev=hello["state"]["rev"],
                    )
                )
            )
            until(lambda: not server.commands.empty())
            server.tick()
            self.assertTrue(json.loads(lines.readline())["ok"])
            self.p.line("added 0")
            self.p.line("read 0")
            s.sendall(packet(dict(op="poll")))
            until(lambda: not server.commands.empty())
            server.tick()
            stamp = json.loads(lines.readline())["state"]["rev"]
            s.sendall(packet(dict(op="remove", slot=0, rev=stamp)))
            until(lambda: not server.commands.empty())
            with client(a) as s3, s3.makefile("rb") as r3:
                until(lambda: server.commands.qsize() >= 2)
                server.tick()
                self.assertEqual(
                    json.loads(r3.readline())["state"]["slots"][0], self.ids["Alpha"]
                )
                self.assertEqual(len(self.sent), 1)
                s3.sendall(packet(dict(op="bye")))
                until(lambda: not server.info()[2])
            self.assertEqual(self.p.tag[0].name, "Alpha")
        server.thread.join(timeout=1)
        self.assertIn("disconnected", server.info()[3])
        server.stop()
        self.assertFalse(server.thread.is_alive())

    def test_expiry(self):
        server = Remote(self.b, "127.0.0.1", local_test=True)
        server.start()
        for _ in range(250):
            if server.info()[0]:
                break
            time.sleep(0.015)
        self.assertTrue(server.info()[0])
        with server.lock:
            server.expires = time.monotonic() - 0.01
        server.thread.join(1)
        self.assertIn("expired", server.info()[3])
        self.assertFalse(server.info()[0])
        self.assertFalse(server.thread.is_alive())
        server.stop()


if __name__ == "__main__":
    unittest.main(verbosity=2)
