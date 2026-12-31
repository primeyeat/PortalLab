from fixture import populate
from savebook import SavePortal
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
import struct
import tempfile


def check_saves():
    with tempfile.TemporaryDirectory(dir="build") as root:
        base = populate(root)
        p = SavePortal(base, profile="Co-op")
        sent = []

        def respond(serial, data):
            p.line(f"image0 4 {serial} " + data[:512].hex())
            p.line(f"image1 4 {serial} " + data[512:].hex())

        try:
            p.child = SimpleNamespace(pid=153)
            p.send = lambda data: sent.append(data) or True
            p.line("configured")
            p.line("active 1")
            f = next(f for f in p.entries if f.name == "Life Snake (Seed Serpent)")
            key = f.identity
            p.choose(f)
            p.line("added 4")
            assert sent[-1] == b"F\4"
            respond(0, f.origin)
            assert p.verified[4] and not p.problem
            p.eject(4)
            p.check_now(4, "remove")
            respond(0, f.origin)
            assert sent[-1] == b"E\4" + struct.pack("<I", 0)
            p.line("change 4 12 " + "3d" * 16)
            p.line("newer 4")
            assert p.tag[4] == f and p.jobs[4]["mode"] == "remove" and not p.verified[4]
            p.until[4] = 0
            data = bytes(p.data[4])
            p.check_now(4, "remove")
            respond(1, data)
            assert sent[-1] == b"E\4" + struct.pack("<I", 1)
            assert p.book.inspect(f) == data
            p.line("empty 4")
            assert p.book.label(f, "sheep-creep")
            v1 = p.book.last(key)
            p.choose(f)
            p.line("added 4")
            respond(0, data)
            assert p.verified[4] and p.data[4] == data
            p.line("change 4 13 " + "45" * 16)
            newer = bytes(p.data[4])
            p.until[4] = 0
            p.check_now(4, "remove")
            with patch.object(
                p.store, "flush", side_effect=OSError("synthetic disk full")
            ):
                respond(1, newer)
            assert (
                sent[-1] == b"F\4"
                and p.problem
                and p.tag[4] == f
                and key in p.store.pending
            )
            p.retry()
            assert sent[-1] == b"F\4"
            respond(1, newer)
            assert p.book.inspect(f) == newer and not p.problem and p.verified[4]
            assert p.book.note(f) == "sheep-creep" and p.book.unconfirmed(f)
            assert not p.book.label(f, "the-gulper")
            assert p.book.label(f, "")
            v2 = p.book.last(key)
            assert p.book.note(f) == "" and not p.book.unconfirmed(f)
            p.check_now(4, "remove")
            respond(1, data)
            assert p.problem and sent[-1] == b"F\4" and p.tag[4] == f
            p.retry()
            respond(1, newer)
            assert p.verified[4] and not p.problem
            assert p.book.inspect(f) == newer and f.origin == f.path.read_bytes()
            assert "3d" * 16 not in str(p.trace) and "45" * 16 not in str(p.trace)
        finally:
            p.child = None
            p.close()
        p = SavePortal(base, profile="Co-op")
        try:
            f = next(f for f in p.entries if f.identity == key)
            assert p.book.note(f) == "" and not p.book.unconfirmed(f)
            p.book.restore(f, v1)
            assert p.book.note(f) == "sheep-creep" and not p.book.unconfirmed(f)
            p.book.restore(f, v2)
            assert p.book.note(f) == "" and not p.book.unconfirmed(f)
            assert f.path.read_bytes() == f.origin
        finally:
            p.close()
        print(
            "PASS late game write, disk-full retry, same-revision mismatch held, original unchanged and portrait restored by save version"
        )


check_saves()
