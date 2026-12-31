# SPDX-License-Identifier: GPL-3.0-or-later
"""Portal Lab v1.0. All files come from this distribution."""

import argparse
import hashlib
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
sys.path[0:0] = [str(HERE), str(HERE / "vendor")]


def main():
    if os.geteuid() == 0:
        raise SystemExit("Run Start.sh as your normal user.")
    os.umask(0o077)
    from library import scan
    from savebook import PROFILES, SavePortal

    parser = argparse.ArgumentParser(description="Portal Lab v1.0 for Steam Deck")
    for option in ("preview", "check", "sudo"):
        parser.add_argument("--" + option, action="store_true")
    parser.add_argument("--profile", choices=PROFILES)
    args = parser.parse_args()
    helper = HERE / "bin" / "portal-usb"
    if not args.preview or args.check:
        checksum = HERE / "USB.sha256"
        if (
            helper.parent.is_symlink()
            or helper.is_symlink()
            or not helper.is_file()
            or not checksum.is_file()
            or checksum.read_text("ascii").split()[:1]
            != [hashlib.sha256(helper.read_bytes()).hexdigest()]
        ):
            raise SystemExit(
                "Build the USB helper with make usb from the project root."
            )
        if not os.access(helper, os.X_OK):
            raise SystemExit("Make the USB helper executable on internal storage.")
    if args.check:
        import json
        import subprocess

        import segno
        from bridge import tls_context, wifi_addresses

        rows, skipped = scan(BASE / "Dumps")
        print(
            f"Portal Lab v1.0 · {len(rows)} figures and accessories · {skipped} skipped"
        )
        lookup = json.loads((HERE / "assets" / "index.json").read_text())
        print(f"{len(lookup['bosses'])} villain labels. USB helper verified.")
        try:
            tls_context()
            segno.make_qr("Portal Lab")
            print(
                "QR pairing ready."
                if wifi_addresses()
                else "Connect to home Wi-Fi to pair a phone."
            )
        except Exception:
            print("Phone pairing unavailable. Check SteamOS OpenSSL.")
        if sys.platform == "linux":
            result = subprocess.run(
                [str(helper), "--check"], capture_output=True, timeout=6
            )
            print(
                "Controller found"
                if result.returncode == 0
                else "Check DRD in USB Configuration and connect a data cable."
            )
        return
    if args.sudo and not args.preview:
        import subprocess

        print("Authenticate locally on Steam Deck to use USB.")
        subprocess.run(["/usr/bin/sudo", "-v"], check=True)
    from ui import Picker

    try:
        p = SavePortal(BASE, preview=args.preview, sudo=args.sudo, profile=args.profile)
    except (OSError, ValueError) as err:
        raise SystemExit("Close any running copy and check Progress. " + str(err))
    try:
        Picker(p).run()
    finally:
        p.close()


if __name__ == "__main__":
    main()
