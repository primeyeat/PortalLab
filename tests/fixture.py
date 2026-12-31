from pathlib import Path
import sys

sys.path[:0] = ["Deck/PortalLab", "Deck/PortalLab/vendor"]


def populate(root):
    root = Path(root)
    for i, name in enumerate(
        [
            "4. Trap Team/Trap Masters/Snap Shot",
            "4. Trap Team/Food Fight",
            "4. Trap Team/Traps/Life Snake (Seed Serpent)",
            "4. Trap Team/Traps/Water Tiki (Tidal Tiki)",
            "4. Trap Team/Traps/Sheep Creep",
            "4. Trap Team/Traps/Gulper (Doom Raider)",
        ],
        1,
    ):
        p = root / "Dumps" / (name + ".dump")
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(bytes([i]) * 1024)
    return root
