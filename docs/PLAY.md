[PortalLab](../README.md) / Using the portal

# iPhone, co-op and saves

Use the Deck alone or control the same session from one iPhone. The phone can disconnect while the Deck continues serving the game over USB.

## Install the optional remote

1. On a Mac, open `iPhone/PortalLab.xcodeproj` in Xcode. Keep the `Deck` directory next to `iPhone`. Both apps use `Deck/PortalLab/assets/index.json`.
2. Select the **PortalLab** project, then the **PortalLab** target. In **Signing & Capabilities**, choose your development team, leave automatic signing on and give the app a unique bundle identifier.
3. Choose your iPhone as the run destination and press **Run**. The project targets iOS 17 or later. Follow the device’s prompts if it asks to enable Developer Mode or trust the development build.
4. Keep your signing changes in your local copy. You don’t need to put backups on the phone.

## Pair over Wi-Fi

1. Connect the iPhone and Deck to the same trusted Wi-Fi. The console can stay offline. The Deck uses the system OpenSSL tool for pairing.
2. Open the picker and choose a profile. You can also practice using `bash Start.sh --preview`.
3. On the Deck tap **Phone → Pair iPhone**. On the iPhone tap **Scan Deck code** and allow Camera and Local Network access.
4. Scan the code within three minutes. Keep it private. **New code** replaces the pairing and **Remote off** disconnects the phone without stopping USB.

The paired phone receives library names, categories, slots, favorites and save information. It can control the active profile’s figures. The raw figure files remain on the Deck.

## Play with a friend

Choose **Co-op** when starting the Deck picker, then choose a story save separately in the game. A PortalLab profile controls figure progress only.

| Action | On iPhone |
| --- | --- |
| Place a figure | Select **P1** or **P2** and tap the name in the list. Confirm a replacement if prompted. |
| See details | Tap the figure’s icon. Tap the star to mark a favorite. |
| Use a trap | Tap **Add trap** below the player cards. Both players share this slot. |
| Change a trap | Tap the circular arrows on the occupied trap row and pick another trap. |
| Remove a figure or trap | Wait for writes to finish, then tap the minus button beside the occupied slot. |
| Find an earlier figure | Open the game menu, select **All games** and search by name. |

On the Deck, use **Player 1** or **Player 2** and tap a card. Selecting a trap sends it to the shared slot regardless of which player is active.

## Keep a capture

After catching a villain, leave the same trap in place until the game finishes saving. Open **Saves** on the Deck and look for **Verified**. The picker records verified changes automatically. **Keep a copy** stores the current verified contents. Only the game can write a new capture.

For a recognizable label, open the saved trap’s details and choose the villain. On supported iPhones, **Scan name on TV** can suggest a match. Confirm the name before applying it. If the picker asks you to check an old label, compare it with the game. Changing or clearing the label leaves the actual capture untouched.

## Back up or restore

Close the game, stop USB and exit the picker before copying these folders.

| Location | Contents |
| --- | --- |
| `Deck/Dumps/` | Original figure backups. |
| `Deck/Progress/` | Personal working copies, history, favorites, labels and the Co-op subfolder. |
| `Deck/Progress/Co-op/` | Independent working copies and history for the shared profile. |

Back up **both Dumps and Progress**. Progress is associated with the original file’s contents, so renaming it preserves the association. Two byte-identical copies use the same progress within one profile.

To roll back one figure, close the game and stop USB. On the Deck choose **Saved**, open the card’s info button, select **History** and confirm **Restore** on the version you want. The later copy stays in History. To change profiles, exit and reopen the picker.

[Deck setup](SETUP.md) · [Troubleshooting](TROUBLESHOOTING.md)
