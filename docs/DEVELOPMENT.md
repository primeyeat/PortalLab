[PortalLab](../README.md) / Development

# Building and testing

The Deck is the source of truth for slot state and progress. The touchscreen and the optional SwiftUI client send actions to the same picker. USB works independently of the phone connection.

| Path | Responsibility |
| --- | --- |
| [Deck/Start.sh](../Deck/Start.sh) | Starts the regular-user SteamOS picker. |
| [Deck/PortalLab/source](../Deck/PortalLab/source) | C portal model, USB controller and FunctionFS interface. |
| [library.py](../Deck/PortalLab/library.py) and [savebook.py](../Deck/PortalLab/savebook.py) | Import, slot control, profiles, save verification and history. |
| [bridge.py](../Deck/PortalLab/bridge.py) | Local QR pairing and remote commands with revision checks. |
| [ui.py](../Deck/PortalLab/ui.py) and [skin.py](../Deck/PortalLab/skin.py) | SDL2 picker, badges and controls. |
| [iPhone/Phone](../iPhone/Phone) | SwiftUI remote, QR scanner and optional villain name recognition. |
| [tests](../tests) | Synthetic protocol, remote, save and UI checks. |

## Run the tests

From the repository root, use a C11 compiler, Make, Python 3.13 and the OpenSSL command-line tool. The UI test also needs SDL2. On Apple silicon the renderer looks in `/opt/homebrew/opt/sdl2/lib`. The tests use temporary synthetic data and a loopback connection. No console, administrator access or personal backups are needed.

```sh
make test
make ui-test
```

To select a specific Python interpreter, use `make test PYTHON=python3.13`. The protocol tests cover slot and block selection. The save tests include delayed writes, retry after a disk-full error, mismatched snapshots and versioned labels. The UI test renders an empty picker and a populated example offscreen.

## Build the Deck helper

See [build options](SETUP.md#2-build-the-usb-helper). The cross-build used for this source edition targets x86-64 Linux with Zig 0.14.1 and musl.

```sh
make usb USB_CC="zig cc -target x86_64-linux-musl"
```

The build generates the checksum alongside the helper. It detects a mismatched copy. Review the source before granting the helper USB access. The regular-user picker owns file management and the phone session. The helper uses standard input and output to communicate with it.

## Build the remote

The checked-in Xcode project uses an example bundle identifier. Use [the signing instructions](PLAY.md#install-the-optional-remote) for a physical device. To compile without signing on a Mac with Xcode, run this from the repository root.

```sh
xcodebuild -project iPhone/PortalLab.xcodeproj -scheme PortalLab \
  -configuration Release -destination 'generic/platform=iOS' \
  -derivedDataPath build/DerivedData CODE_SIGNING_ALLOWED=NO build
```

The shared label index is bundled as a resource. To regenerate the project after editing `iPhone/project.yml`, run `(cd iPhone && xcodegen generate)` in a clean checkout. Regeneration can replace local signing edits.

## Rebuild interface assets

The font and icon masks are already included. To update them, install Pillow in your development environment and use Swift on macOS.

```sh
python3 tools/fonts.py
xcrun swift tools/icons.swift
python3 tools/icons.py
```

## Before sharing changes

Run the tests and review `git diff --cached`, including the Xcode project. Exclude signing identities, pairing codes, session logs, backups, game assets and save data. Tests should use synthetic fixtures. Clearly separate console results from simulated tests in any compatibility report.

[License](../LICENSE) · [Third-party notices](../NOTICE.md)
