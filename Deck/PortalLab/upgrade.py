# SPDX-License-Identifier: GPL-3.0-or-later
"""Optional local copy from an earlier picker. Never moves or replaces a user's files."""

import fcntl
import json
import os
import re
from pathlib import Path

from library import BadImage, atomicfile, raw
from savebook import bits, digest


def prior_folder(p):
    if p.preview or p.save_profile or not p.primary:
        return None
    target = p.primary.home

    def occupied(root):
        return (
            any(root.glob("*.dump"))
            or (root / "History").exists()
            or (root / "Trap-labels.json").exists()
        )

    if occupied(target) or occupied(target / "Co-op"):
        return None
    for root in (p.base.parent, p.base.parent.parent, Path.home() / "Downloads"):
        prev = root / "Portal-Lab-10" / "Progress"
        if (
            prev == target
            or prev.parent.is_symlink()
            or prev.is_symlink()
            or not prev.is_dir()
        ):
            continue
        if occupied(prev) or occupied(prev / "Co-op"):
            return prev
    return None


def transfer(p, old):
    if old is None or old != prior_folder(p):
        raise BadImage("No matching progress folder.")
    allowed = {f.identity for f in p.entries}
    queued = {}
    with (old / ".lock").open("rb") as guard:
        fcntl.flock(guard, fcntl.LOCK_SH | fcntl.LOCK_NB)
        for label in ("", "Co-op"):
            base = old / label
            if not base.is_dir() or base.is_symlink():
                continue
            for src in base.iterdir():
                if (
                    src.stem in allowed
                    and src.suffix in (".previous", ".dump")
                    and not src.is_symlink()
                ):
                    queued[src.relative_to(old)] = bits(src)
            for name in ("Trap-labels.json", "Favorites.json"):
                src = base / name
                if src.is_file() and not src.is_symlink():
                    data = raw(src, 1024 * 1024)
                    parsed = json.loads(data)
                    if isinstance(parsed, dict if name.startswith("Trap") else list):
                        queued[src.relative_to(old)] = data
            history = base / "History"
            if history.is_dir() and not history.is_symlink():
                for folder in history.iterdir():
                    if (
                        folder.name not in allowed
                        or folder.is_symlink()
                        or not folder.is_dir()
                    ):
                        continue
                    for src in folder.glob("*.dump"):
                        if src.is_symlink() or not re.fullmatch(
                            r"[0-9]{20}-[0-9a-f]{64}\.dump", src.name
                        ):
                            continue
                        data = bits(src)
                        if src.name.endswith(digest(data) + ".dump"):
                            queued[src.relative_to(old)] = data
        if not queued:
            raise BadImage("No matching files.")
        home = p.primary.home
        for rel in queued:
            path = home / rel
            for parent in rel.parts[:-1]:
                if parent not in ("Co-op", "History") and parent not in allowed:
                    raise BadImage("Unexpected folder.")
            if path.exists() or path.is_symlink():
                raise BadImage("Copy already exists.")
        stage = home / ".importing"
        if stage.exists() or stage.is_symlink():
            raise BadImage("Check the progress folder.")
        stage.mkdir(mode=0o700)
        try:
            for rel, data in queued.items():
                target = stage / rel
                target.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
                atomicfile(target, data)
                if raw(target, 1024 * 1024) != data:
                    raise BadImage("Copy failed.")
            for child in list(stage.iterdir()):
                where = home / child.name
                if where.is_symlink() or where.exists():
                    raise BadImage("Copy already exists.")
                os.rename(child, where)
        finally:
            # Remove only this run's uncommitted copies.
            for rel in queued:
                if (stage / rel).is_file():
                    (stage / rel).unlink()
            for d in sorted(stage.rglob("*"), key=lambda f: -len(f.parts)):
                if d.is_dir():
                    d.rmdir()
            stage.rmdir()
    return len(queued)
