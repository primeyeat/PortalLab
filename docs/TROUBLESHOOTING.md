[PortalLab](../README.md) / Troubleshooting

# Troubleshooting

**Before restarting USB, wait for the game to finish saving and close it.** Keep the Deck connected during normal figure swaps. If you have a save problem, preserve the current `Dumps` and `Progress` folders before making changes.

## Deck and USB

From the directory containing `Start.sh`, run `bash Start.sh --check` with the cable attached. This checks the build and controller without starting a USB session.

| What you see | What to try |
| --- | --- |
| Build the USB helper | Run [the build command](SETUP.md#2-build-the-usb-helper) in the repository root. Transfer the resulting helper and its matching checksum together. |
| Make the USB helper executable | Use internal storage and run `chmod +x PortalLab/bin/portal-usb` in the Deck folder. |
| Check DRD | Check the [dual-role setting](SETUP.md#5-connect-usb), use a direct data cable, wake the console and close other USB gadget apps. A charging light alone doesn’t confirm data transfer. |
| No desktop authorization tool | In Konsole, start the picker with `bash Start.sh --sudo` as your regular user. Enter the Deck password locally when prompted. |
| USB configured, game still asks for the portal | The console detected a device. Check the default settings **02 18 / Auto / FunctionFS**. Start USB with the game closed, wait for configuration and then launch the game with empty slots. |
| Incompatible portal | Check the same settings, confirm that you copied the current helper and try another direct data cable. The original setup used USB-C to USB-C. |
| Game asks for a figure after placement | Check that you exited Preview and the Deck shows the intended player. Try one known working backup from the game’s own folder. The settings screen shows USB activity. |
| Blank library | Check that `Dumps` sits beside `Start.sh`. Choose **All games**, clear any filters and restart the picker after adding files. Check the skipped count against the [file requirements](SETUP.md#3-add-your-own-collection). |

## Traps and saves

- **A trap appears empty.** Check the profile and exact trap. Open its details to see the write count and saved versions. A villain label alone can’t restore a missing game write.
- **A save warning appears.** Keep the figure in place. Check free disk space, folder permissions and whether another picker is open. Wait for verification before swapping. Preserve the folder if verification keeps failing.
- **Need an older copy?** Follow [Back up or restore](PLAY.md#back-up-or-restore) with the game closed and USB stopped.

## iPhone

- **No QR code.** The Deck needs a private IPv4 address on Wi-Fi and the system OpenSSL executable. Run the Deck check and look for its pairing message.
- **Code rejected.** Use the scanner inside PortalLab. On the Deck, generate a fresh code and scan within three minutes. Only one iPhone can use the pairing.
- **Can’t connect.** Check Camera and Local Network permission, then make sure both devices are on the same Wi-Fi and the router allows devices to talk to each other. Guest networks may isolate clients.
- **Lost connection.** Leave USB running and reopen the iPhone app. If necessary use **New code** and pair again.
- **Missing label index in Xcode.** Restore the repository’s folder layout. The iPhone target expects `../Deck/PortalLab/assets/index.json` relative to `iPhone`.

## Reporting a problem

If you’d like to [open an issue](https://github.com/primeyeat/PortalLab/issues), include your Deck model, SteamOS version, game, console, cable type and the smallest sequence that reproduces the problem. Include the exact error and whether it happens in Preview. For remote issues, include the iOS version.

Keep figure backups, saves, QR codes, passwords, signing details, network addresses and unredacted logs private. If the app wrote `Last-session.txt` in the active profile, copy only the relevant lines after reviewing them. This is a hobby project and replies may take a while.
