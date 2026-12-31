"""Render the picker in memory with an empty library and a synthetic trap."""

from pathlib import Path
from tempfile import TemporaryDirectory
from fixture import populate
from savebook import SavePortal
from ui import Picker


def render(root, populated):
    portal = SavePortal(root, preview=True)
    try:
        ui = Picker(portal, test=True)
        try:
            ui.frame()
            for page in (
                "profiles",
                "filters",
                "games",
                "phone",
                "saves",
                "settings",
                "search",
                "",
            ):
                ui.pop(page)
                ui.frame()
            if populated:
                slot = next(
                    i for i, f in enumerate(portal.entries) if "Seed Serpent" in f.name
                )
                ui.do(("pick", slot))
                ui.frame()
                assert portal.tag[4] is portal.entries[slot]
                ui.do(("detail", slot))
                ui.frame()
                ui.do(("label", "sheep-creep"))
                ui.frame()
            else:
                assert not portal.entries
        finally:
            ui.release()
    finally:
        portal.close()


with TemporaryDirectory(dir="build") as folder:
    render(Path(folder), False)
    render(populate(folder), True)
print("PASS empty library, main screens and trap preview")
