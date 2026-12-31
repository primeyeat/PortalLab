<p align="center">
  <img src="iPhone/Phone/Assets.xcassets/AppIcon.appiconset/Icon.png" alt="" width="84">
</p>

<h1 align="center">PortalLab</h1>
<p align="center"><strong>A Steam Deck USB portal for Skylanders Trap Team, with an optional iPhone remote.</strong></p>
<p align="center">
  <a href="docs/SETUP.md">Deck setup</a> ·
  <a href="docs/PLAY.md">iPhone, co-op and saves</a> ·
  <a href="docs/TROUBLESHOOTING.md">Troubleshooting</a> ·
  <a href="docs/DEVELOPMENT.md">Building and testing</a>
</p>

I had the game, my figure backups and a Steam Deck. I was missing the portal. I built PortalLab so I could play on my PS5 and swap figures from the couch.

The Deck plugs into the console over USB. Tap a figure on the Deck or scan a pairing code and use your iPhone. The Deck keeps the original files and saves your progress. The phone only needs to be on the same local Wi-Fi as the Deck.

<p align="center">
  <img src="docs/deck.png" width="74%" alt="Deck preview with Snap Shot, Food Fight and a shared Seed Serpent trap">
  <img src="docs/iphone.png" width="21%" alt="SwiftUI remote showing the same two players, shared trap and library">
</p>
<p align="center"><em>Public app previews with sample data. Bring your own figure backups.</em></p>

## What you can do

- **Play together.** Select P1 or P2 and use a shared trap slot. Switch figures without restarting USB.
- **Keep separate collections of saves.** Personal and Co-op each have their own favorites, working copies and version history.
- **Find a trap again.** Label a saved capture by hand or scan the villain’s name on the TV with a supported iPhone.
- **Leave your phone in your pocket.** The Deck has the full picker. Wi-Fi is only needed for the remote.

## Try it first

On a Steam Deck in Desktop Mode, open a terminal in the project folder and run the preview. No console, USB helper or administrator prompt is needed.

```sh
cd Deck
bash Start.sh --preview
```

An empty library is expected on first launch. Add your own files under `Deck/Dumps/` and reopen the preview. Changes made in preview disappear on exit.

**Ready to play?** Follow the [Deck setup guide](docs/SETUP.md) to build the USB helper, organize your backups and connect the console. This is a source release. It includes the Deck app and SwiftUI project. Games, figure dumps, character artwork and signed apps are excluded.

> [!IMPORTANT]
> Start USB **before** launching the game. Wait for saving to finish and close the game **before** stopping USB. Restarting USB during play can crash Trap Team.

## Compatibility

| Component | What I’ve tested |
| --- | --- |
| Game and console | The original build worked with the PS4 version of Trap Team running on PS5. |
| Portal | LCD Steam Deck running SteamOS, USB dual-role mode enabled, direct USB-C data cable. |
| Public source | The Deck helper and unsigned iPhone app build. Local tests use synthetic figures. This edition still needs a complete test on the console. |
| Other setups | SWAP Force, Imaginators, other consoles and other Deck models are unverified. A library filter alone doesn't establish game compatibility. |

## A fun project

I made this for fun. I’ll maintain it occasionally when I have time, so updates and replies may be slow. There’s no release schedule. If you try it, [a short, reproducible bug report](docs/TROUBLESHOOTING.md#reporting-a-problem) is welcome.

## Independence and credits

I’m not affiliated with any company involved in the games, consoles or devices mentioned here. PortalLab is an unofficial fan project. Activision, Toys for Bob, Sony, Valve and Apple have no involvement in it and do not sponsor or endorse it. All trademarks belong to their respective owners.

PortalLab code is licensed under [GPL-3.0-or-later](LICENSE). See [credits and third-party notices](NOTICE.md) for the references, libraries and fonts that helped make this possible.
