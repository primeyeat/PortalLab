[PortalLab](../README.md) / Deck setup

# From a fresh checkout to the first figure

You’ll need an LCD Steam Deck with SteamOS, a direct USB data cable, the game on your console and your own figure backups. The iPhone is optional. The Deck’s USB-C port will be in use while playing, so start with a charged battery.

## 1. Get the code

Download and extract the [source ZIP](https://github.com/primeyeat/PortalLab/archive/refs/heads/main.zip), or clone the repository.

```sh
git clone https://github.com/primeyeat/PortalLab.git
cd PortalLab
```

The repository root is the directory containing `Makefile`, `Deck` and `iPhone`. You can build on a separate computer and copy just the built `Deck` folder to the Deck. Keep the full checkout on your Mac if you want to build the iPhone remote.

## 2. Build the USB helper

Use **one** of these commands from the repository root. Both require Make and Python 3. The second option is useful on a Mac.

| Build machine | Command |
| --- | --- |
| x86-64 Linux with a C compiler, Linux headers and static C libraries | `make usb` |
| Mac or Linux with Zig 0.14.1 | `make usb USB_CC="zig cc -target x86_64-linux-musl"` |

The build writes `Deck/PortalLab/bin/portal-usb` and `Deck/PortalLab/USB.sha256`. Keep them together. The picker checks the binary against that checksum before use. Build it from a checkout you trust.

Copy the entire built `Deck` directory to writable internal storage on the Deck. If the transfer removed the executable bit, run `chmod +x PortalLab/bin/portal-usb` from inside that directory.

## 3. Add your own collection

Create a folder named `Dumps` next to `Start.sh`. The picker reads filenames and folders to organize the library. One example layout is shown below.

```text
Deck/
├── Start.sh
├── PortalLab/
└── Dumps/
    ├── 4. Trap Team/
    │   ├── Trap Masters/
    │   │   └── Snap Shot.dump
    │   ├── Food Fight.sky
    │   └── Traps/
    │       └── Life Snake (Seed Serpent).dump
    └── 3. SWAP Force/
        ├── Example Top.bin
        └── Example Bottom.bin
```

| Format | Required contents |
| --- | --- |
| `.bin`, `.dump`, `.sky`, `.dmp` | A raw file of exactly 1,024 bytes. |
| `.nfc` | A complete Flipper NFC MIFARE Classic 1K export with all 64 blocks and no unknown bytes. |

Use `Traps` for traps and `Trap Masters` for characters. Place items and vehicles in `Items` and `Vehicles`. End the name of each swappable half with ` Top` or ` Bottom` before the extension. The numbered folder prefix controls the game filter. Use **All games** to see unnumbered imports.

The public edition displays initials, symbols and recognized trap elements. Card names come from your filenames. The picker scans at startup, skips incomplete files and ignores symbolic links. Keep a separate copy of your originals.

## 4. Preview on the Deck

In Desktop Mode, open the folder containing `Start.sh` in Dolphin. Right-click the background and choose **Open Terminal Here**.

```sh
bash Start.sh --preview
```

Check the library, select a player and try placing a figure. Preview uses temporary state. Exit when you’re ready. The picker uses SteamOS Python 3 and SDL2. Run it as your regular user.

## 5. Connect USB

1. Close the game. Connect the Deck directly to the awake PS5 with a USB data cable. The original setup used USB-C to USB-C.
2. In the same Deck terminal, run `bash Start.sh --check`. Look for **Controller found**. If it appears, skip the next step.
3. If the controller is missing, shut down the Deck. Hold **Volume Up** and press **Power**. On the LCD Deck used for this project, the setting was under **Setup Utility → Advanced → USB Configuration → USB Dual Role Device**. Note the original value, select **DRD**, save and reboot. Return to Desktop Mode, reconnect the cable and repeat the check.
4. Run `bash Start.sh`. Choose **Personal** or **Co-op**. Leave the slots empty and the USB settings at **02 18 / Auto / FunctionFS**.
5. Tap **Start USB** and approve the SteamOS prompt locally. Only the USB helper needs elevated access. Never share your password or run the entire picker as root.
6. Wait for **USB configured**. Launch Trap Team, press X and wait for the game to ask for a figure. Choose **Player 1** and tap the figure’s card.

Keep USB running while swapping figures. To end a session, wait for saving to finish on both screens, close the game, tap **Stop USB**, confirm, exit the picker and then unplug the cable.

[Pair a phone or manage saves →](PLAY.md) · [Troubleshooting](TROUBLESHOOTING.md)
