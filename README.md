# RE-Amped2

**Amped 2 for Windows, Linux and Android, rebuilt from your own disc.**

[![Latest release](https://img.shields.io/github/v/release/Nico-D-eu/RE-Amped2?include_prereleases&label=download)](../../releases)
[![Licence: MIT](https://img.shields.io/badge/licence-MIT-blue)](LICENSE)
![Windows 10 and 11](https://img.shields.io/badge/Windows-10%20%7C%2011-0078D4)
[![Linux and Steam Deck](https://img.shields.io/badge/Linux-Steam%20Deck%20%7C%20AUR-FCC624?logo=linux&logoColor=black)](#on-linux)
[![Android: new](https://img.shields.io/badge/Android-new%20in%200.5.0-3DDC84?logo=android&logoColor=white)](#on-android-new-in-050)
[![Discord](https://img.shields.io/discord/1567622487565541478?label=Discord&logo=discord&logoColor=white&color=5865F2)](https://discord.gg/e2SfPrMK)
[![Buy me a coffee](https://img.shields.io/badge/Buy%20me%20a%20coffee-optional-FFDD00?logo=buymeacoffee&logoColor=black)](#support-the-project)

![RE-Amped2 on Windows at 1080p: the title screen, the main menu, the Mods screen, the career menu and the course select](screenshots/screenshots.gif)

<p>
  <img src="screenshots/1.png" width="32%" alt="A Backside 180 Stalefish off a kicker on a night run">
  <img src="screenshots/2.png" width="32%" alt="A Frontside 720 Melon down a sunlit slope, with the rival rider ahead">
  <img src="screenshots/3.png" width="32%" alt="A Backside 540 Stalefish over a stair rail, with the rider's shadow on the snow">
</p>

RE-Amped2 brings **Amped 2** (Microsoft Game Studios / Indie Built, 2003, for
the original Xbox) to Windows as a native PC game. It isn't an emulator. The
game's own code is translated to C and compiled into a Windows program, on
your PC, from your own disc. It runs at a steady 60 fps, in widescreen, at
up to 4K and beyond, with controller and keyboard support. The same
way, the Android app builds it on your phone. On Linux and the Steam
Deck, an install script, the AppImage or RecompLauncher builds it the same
way.

> **Early access.** RE-Amped2 is a work in progress. The whole game is
> playable, but expect bugs and rough edges. Reports help a lot; see
> [Reporting problems](#reporting-problems).

**No game files are included or downloaded.** You need your own legally
owned copy of Amped 2.

### Quick start

1. Make a disc image (`.iso`) of your Amped 2 disc, USA or European.
2. Download and run **`RE-Amped2-Setup.exe`** from the
   [Releases page](../../releases), and give it the disc image.
3. Wait while it builds the game on your PC (10 to 35 minutes), then play
   from the desktop shortcut.

Or install it from [RecompLauncher](#in-recomplauncher-new-in-050): it
builds the game on its setup screen, puts the settings on the game's page
and backs up your saves.

The details, and what the installer asks before it installs anything, are in
[Getting started](#getting-started). Something not working? See
[Known issues](#known-issues), then [tell us](#reporting-problems).

**Questions, or want to share how it runs for you?** Join the
[RE-Amped2 Discord](https://discord.gg/e2SfPrMK).

RE-Amped2 is also listed in RecompLauncher, Decomp Buddy and PlayPorted:

<p>
  <a href="https://recomplauncher.com/game/re-amped2"><picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://recomplauncher.com/assets/press/launcher/badge-light.svg">
    <img alt="Get it on RecompLauncher" src="https://recomplauncher.com/assets/press/launcher/badge-dark.svg" height="56">
  </picture></a>
  &nbsp;&nbsp;
  <a href="https://recompstore.com/dev/nico-d-eu"><picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://recompstore.com/assets/press/verified-light.svg">
    <img alt="Verified developer on RecompStore" src="https://recompstore.com/assets/press/verified-dark.svg" height="56">
  </picture></a>
</p>

[![Install With Decomp Buddy](https://decompbuddy.com/install-button.svg)](https://decompbuddy.com/games/amped-2-re-amped2-xbox?install)
[![Listed on Decomp Buddy](https://decompbuddy.com/badge.svg)](https://decompbuddy.com/games/amped-2-re-amped2-xbox)
[![Listed on PlayPorted](https://playported.com/badge.svg)](https://playported.com/ports/1098-amped-2/)

---

## Status

✅ works · 🟡 partly working, or still being checked · ⬜ planned · ➖ not planned

| | Feature | Status |
|---|---|---|
| **Install** | One installer that builds the game from your USA or European disc image | ✅ |
| | No game files in any download | ✅ |
| **Gameplay** | Career, Free Ride and Tutorials | ✅ |
| | Pro challenges, snowskate runs | ✅ |
| | Saves | ✅ |
| | A full career to the end | ✅ |
| | Legend challenges (they unlock after the career) | ✅ beaten by several players |
| | Developer challenges: races and photo shoots against the developer's own runs, a stat point per 3 wins | ✅ new in 0.4.0 |
| | Custom runs: three real mountains from Norway, and an editor to make your own ([Player-made mountains](#player-made-mountains)) | ✅ new in 0.7.0 |
| | Split-screen multiplayer | ⬜ hidden for now |
| | Xbox Live | ➖ the service is gone |
| **Graphics** | DirectX 11 renderer, steady 60 fps | ✅ |
| | Higher resolutions: up to 8× (4K and beyond) | ✅ |
| | Anisotropic filtering, optional FXAA | ✅ |
| | AMD FSR 1 upscaling and sharpening (Windows) | ✅ |
| | Widescreen 16:9, with text and menu titles at their own proportions | ✅ |
| | Ultrawide 21:9 and 32:9 (or any window shape): more of the mountain to the sides, menus fill the screen with their text at 16:9 in the middle, and the HUD stays 16:9 | ✅ new in 0.6.0 |
| | Higher frame rates: 60 by default, or your monitor's rate, 120, 144, 240, unlimited (the game keeps its speed) | ✅ new in 0.6.0 |
| | Rider shadows | ✅ |
| | Texture packs (replacement textures) | ✅ |
| | Snowmen and gaps visible from further away (optional) | ✅ |
| | Sharper text out of the box (the fonts, upscaled on your PC by the installer) | ✅ |
| | HD texture pack out of the box | ⬜ planned |
| **Sound and video** | Sound effects, the soundtrack, rumble | ✅ |
| | Intro and in-game movies | ✅ (at their original resolution) |
| | Sharper movies | 🟡 optional HD copies, made on your PC by the installer (Windows; Linux with `--hd-movies`; on Android they play too, copied to the phone if you tick it) |
| **Controls** | Xbox-style controllers | ✅ |
| | Keyboard: two layouts, fully remappable | ✅ |
| **Comfort** | Window or borderless full screen (F11), window size and resolution in the menus, Quit Game in the main menu | ✅ |
| **Mods** | Mod packs, single-file replacements, script mods | ✅ |
| | New characters and remixed levels | ⬜ planned |
| **Platforms** | Windows 10 and 11 (64-bit) | ✅ |
| | Linux (x86-64; arm64 through the install script) | ✅ an install script that builds the game from your disc, the AppImage, RecompLauncher, and a community-maintained AUR package `re-amped2` for Arch, CachyOS and the like. Played on the Steam Deck (SteamOS), and tested under WSL2 and in clean Ubuntu and Arch containers; reports from more distros welcome |
| | Android phones and tablets (on-screen controls or a gamepad) | ✅ the app builds the game on the device from your disc image; the Windows installer can build it too, and put it on a phone over USB. Galaxy S25: 58 fps; a 2017 phone (Mate 10 Pro): about 19 fps |
| | Steam Deck (SteamOS) | ✅ plays well. Install it through RecompLauncher (new in 0.6.1), which downloads its own build tools, or the install script in a Distrobox container, so SteamOS's read-only system isn't touched; see [On the Steam Deck](#on-the-steam-deck) |
| | macOS | ⬜ planned (builds, untested) |
| **Launchers** | RecompLauncher: one-click install, settings on the game's page and in Big Picture mode, save backups and cloud saves | ✅ new in 0.5.0 (Windows); Linux and Steam Deck new in 0.6.1, with the build tools downloaded into the game's folder (no administrator rights, no `sudo`) |
| | RecompLauncher achievements and leaderboards: own the mountains, pro, photo and legendary challenges, event wins, rank #1; high and photo scores per mountain | ✅ new in 0.6.1 |
| | Xbox Series X\|S (Dev Mode) | ⬜ planned |
| | PlayStation 5 (homebrew) | ⬜ being explored |

The roadmap, including the console plans, is in [PLAN.md](PLAN.md).

---

## Getting started

### What you need

- **Windows 10 or 11, 64-bit**, and a graphics card with DirectX 11.
- **Your own Amped 2 disc image** (`.iso` or `.xiso`), made from your own
  disc. The USA and the European/Australian releases both work.
- **About 6 GB of free space** for the game. If the free build tools are
  missing (see below), they need up to 7 GB more on drive C:.
- **An internet connection** during the install, for the build tools.

### What to expect

RE-Amped2 runs at 60 fps by default, as the original did, at 720p or
whatever resolution you pick. Two things set how far beyond that it goes:

- **Frame rate (`FrameRate`) depends mostly on your CPU**, one fast core in
  particular: the game's own code and the translation of its graphics
  commands take most of each frame. More cores don't help much.
- **Resolution (`RenderScale`, and wider `AspectRatio`) depends on your
  GPU.** The game is light by today's standards, so any dedicated graphics
  card from the last ten years handles 4K. Integrated graphics from 2018
  still hold 60 fps at 1440p, but not at 4K.

Measured on a riding level (ML1, frame rate unlimited, average and slowest
10 seconds):

| PC | OS | 720p | 1440p | 4K |
|---|---|---|---|---|
| Core i7-8750H laptop (2018, 6 cores) + RTX 2070 Max-Q | Windows 11 | 184 fps (172) | 187 fps (187) | 188 fps (180) |
| Same laptop, its Intel UHD 630 integrated graphics | Windows 11 | 104 fps (100) | 80 fps (77) | 46 fps (45) |
| Galaxy S25 (2025 phone) | Android | 58–60 fps at 60 | | |
| NVIDIA Shield TV Pro (2015, Android TV) | Android | 51–60 fps at 60 | | |
| Huawei Mate 10 Pro (2017 phone) | Android | about 19 fps | | |

What other PCs should manage, **estimated** from the laptop above (no
measurements yet; reports with your numbers are very welcome, F3 shows the
frame rate):

| Range | Example | Expect |
|---|---|---|
| Entry | Windows: Core i5-4590 or Ryzen 5 1600, GTX 1050 or RX 560 | 60 fps at 1080p, with some room above |
| Entry | Linux: Ryzen 5 5500U laptop, Radeon integrated graphics (Mesa) | 60 fps at 720p–1080p |
| Mid | Windows: Core i5-12400 or Ryzen 5 5600, RTX 3060 or RX 6600 | 60 fps at 4K; over 100 fps uncapped |
| Mid | Linux: Ryzen 5 5600, Radeon RX 6600 (Mesa) | 60 fps at 1440p–4K; over 100 fps uncapped |
| High | Windows: Ryzen 7 7800X3D or Core i7-13700K, RTX 4070 or better | 4K at 120 fps or more, 21:9 included |
| High | Linux: Ryzen 7 7700X, Radeon RX 7800 XT (Mesa) | 4K at 120 fps or more |

The higher frame rates hold best in the menus; busy stretches of a level
dip first. Whatever the frame rate, the game plays at its normal speed.
On Linux you need OpenGL 3.3 (4.2 for the RE-Amped2 look). Linux has only
been measured under WSL2 so far: 40 to 60 fps on the laptop above, held back
by WSL's own graphics layer.

### Install

1. Download **`RE-Amped2-Setup.exe`** from the
   [Releases page](../../releases) (the newest release is at the top).
2. Run it. The installer isn't code-signed, so Windows may show a
   SmartScreen warning ("Windows protected your PC"). If you want to check
   the file first, compare its SHA-256 with the one on the release page
   (see [Where the installer comes from](#where-the-installer-comes-from)).
   Then choose **More info → Run anyway**.
3. **Disc:** pick your disc image, or drag it onto the window.
4. **Location:** choose a folder you own (for example `C:\Games\RE-Amped2`)
   and the options: a desktop shortcut, the RE-Amped2 menus, the
   RE-Amped2 look, HD movies (below) and an Android app
   ([On Android](#on-android-new-in-050)).
5. **Build tools:** the game is compiled on your PC, which takes Microsoft's
   free C++ Build Tools and Python (plus Java, only for the RE-Amped2 menus).
   If any are missing, the installer lists each one with its licence terms
   and **installs nothing unless you agree**.
6. **Wait.** Installing takes about 10 to 35 minutes, depending on your PC
   and on which tools it has to fetch. Most of it is compiling.
7. **Play** with the desktop shortcut or `RE-Amped2.exe` in the install
   folder.

**Updating:** run a newer installer and pick the same folder. Your saves and
settings are kept.

**Uninstalling:** back up your saves (`game\UDATA` in the install folder),
then delete the folder. The build tools are normal programs you can remove in
Settings › Apps if you don't need them.

### On Linux

RE-Amped2 has run on Linux since 0.3.0 (x86-64, and arm64 through the
install script). It is played on the Steam Deck, and has been tested under
WSL2 (Ubuntu 24.04 on Windows) and in clean Ubuntu and Arch containers, with
GCC and Clang.
Reports from your distro, working or not, help a lot.

1. Download **`RE-Amped2-<version>-linux-source.tar.gz`** and its `.sha256` from
   the [Releases page](../../releases), and check it with
   `sha256sum -c RE-Amped2-*-linux-source.tar.gz.sha256`.
2. Unpack it and run the install script with your disc image:

   ```bash
   tar xzf RE-Amped2-*-linux-source.tar.gz
   cd RE-Amped2-*-linux
   ./install.sh "/path/to/Amped 2.iso"
   ```

   It installs to `~/Games/RE-Amped2` unless you give a folder after the
   disc image. Like the Windows installer, it compiles the game on your PC.
   If build tools are missing, it shows the `apt`, `dnf` or `pacman` command
   for them and runs it only if you agree. On Bazzite, Silverblue, SteamOS
   and other systems that keep themselves read-only, it offers a Distrobox
   container instead.
3. Start **RE-Amped2** from your applications menu, or `./RE-Amped2` in the
   install folder.

From **RecompLauncher** (Linux and Steam Deck, x86-64), add RE-Amped2 there
instead and tick "Download the free build tools": it then needs no packages
and no `sudo`. The compiler and libraries go into the game's own folder
(about 300 MB download) and Uninstall removes them.

The **AppImage** (`RE-Amped2-v<version>-Linux-x64.AppImage`, from 0.6.3) holds
the same files as the tarball, mainly for launchers. Without one, make it
executable and run it with `--install "/path/to/Amped 2.iso"` to build the
game into `~/Games/RE-Amped2`. After that, starting the AppImage starts the
game. `--help` lists the rest.

After an update, unpack the new tarball and run
`./install.sh --rebuild [INSTALL_DIR]`: it builds the new version from the
game files already installed, so the disc image isn't needed again. Saves
are kept either way.

You need OpenGL 3.3 or newer, and 4.2 for the RE-Amped2 look. Java is only
needed for the RE-Amped2 menus; without it they are left out.

#### On Arch, CachyOS, EndeavourOS, Manjaro, Omarchy: the AUR

The [AUR](https://aur.archlinux.org/packages/re-amped2) package
`re-amped2` is **maintained by a community member** (n0yd), not by this
project; thank you! It installs the release's Linux files, unchanged, in
`/usr/lib/re-amped2`, with the build tools as dependencies, so pacman
installs them:

```bash
yay -S re-amped2                       # or paru -S re-amped2
re-amped2-setup "/path/to/Amped 2.iso"
```

`re-amped2-setup` is the release's `install.sh`: same options (`--help`),
and it builds into `~/Games/RE-Amped2`. Run it as your user, not with sudo.
Start the game from the applications menu or with
`~/Games/RE-Amped2/RE-Amped2`. When the package is upgraded, build the game
again with `re-amped2-setup --rebuild`. For the RE-Amped2 menus, also
install Java (`java-runtime-headless`); without it they are left out.

Problems with the game go to this project's [issues](../../issues);
problems with the package itself (dependencies, updates) to its AUR page.

#### On the Steam Deck

The Steam Deck runs the Linux version, and runs it well. SteamOS keeps its
system read-only, so the AUR package doesn't apply there. The easiest way is
**RecompLauncher**, which needs no system packages:

1. In Desktop Mode, install RecompLauncher for Linux, add RE-Amped2 and
   tick "Download the free build tools". The compiler and libraries go into
   the game's own folder (about 300 MB download), with no `sudo`, and the
   build takes a while on the Deck's CPU.
2. Copy your disc image to the Deck (or an SD card) and give it to the
   setup screen.
3. To play in Gaming Mode, add RecompLauncher to Steam as a non-Steam game
   and start RE-Amped2 from its Big Picture mode. The Deck's controls reach
   the game as an Xbox-style pad.

The install script works too, in Desktop Mode's terminal: it sees that the
system is read-only and offers to build in a Distrobox container (recent
SteamOS versions include Distrobox; about 1 GB download), and the game then
starts through that container.

The Deck's screen is 16:10, so the default 16:9 picture has thin bars at
the top and bottom; keep `AspectRatio` at `16:9` (the screen shapes are
made for screens wider than 16:9). We have no measured frame rates from a
Deck yet; F3 shows yours, and reports are very welcome.

Up to 0.6.4, the install failed in a folder with a space in its path (such as
`drm free/re-amped2`) when it used the downloaded build tools. That is fixed
in 0.7.0.

### In RecompLauncher (new in 0.5.0)

[RecompLauncher](https://recomplauncher.com/game/re-amped2) can install
RE-Amped2 for you on Windows:

1. Press **Install** on RE-Amped2's page. The launcher downloads the
   release's `RE-Amped2-v<version>-Windows-x64.zip`.
2. On the setup screen, give it your disc image (it may already have found
   it in your game folders) and tick what you want: the free build tools if
   your PC is missing them (their licence is linked there), the RE-Amped2
   menus and the RE-Amped2 look.
3. The setup screen builds the game from your disc, the same build the
   installer does (10 to 35 minutes), then shows **Play**.

Resolution, window or full screen, upscaling, sharpening, texture filtering,
anti-aliasing, snowmen and gaps, movies, mods and rumble are on the game's
page and in Big Picture mode, where Play starts the game full screen. The
launcher backs up your saves after every session, and can keep them in your
RecompLauncher account for another PC. Each update builds the game again,
since it is compiled from that release's code; your saves and settings stay.

### On Android (new in 0.5.0)

RE-Amped2 runs on Android phones, tablets and handhelds, with on-screen
controls or a gamepad. Like the PC game, it is built from your own disc, on
the phone itself. The app has none of the game in it.

1. Get the app: install RE-Amped2 with RecompLauncher, or take the Android APK
   from the [releases page](../../releases) (allow installs from that source).
2. Copy the disc image (`.iso`) of your Amped 2, USA or Europe, to the phone.
3. Open RE-Amped2, tap **Choose the disc image** and pick it. The app copies
   the game and builds it: a few minutes on a fast phone, much longer on an
   old device. You need about 5.5 GB free, and can delete the `.iso`
   afterwards.
4. To update, update the app and tap **Build the update**. Your saves stay.
   Settings go in `Android/data/org.reamped2.app/files/amped2.ini`.

The RE-Amped2 menus and look, the developer challenges and the players'
mountains are made on the phone too. For the HD movies, or for a device too
weak to build the game itself, the Windows installer can make a pack:

1. Run the installer as usual and tick **Also build for Android**.
   It downloads Java and Google's Android tools (about 3 GB, kept in the
   install folder's `android` folder) after asking you, and adds about an
   hour to the install.
2. To put it on your phone straight away, switch on USB debugging
   (Settings › About phone › tap *Build number* seven times, then
   Developer options › USB debugging), connect the phone, allow the PC, and
   tick **Install it on a phone connected over USB**. The installer copies
   the game (about 4.3 GB) and the mods to it. **Copy the HD movies to the
   phone too** adds about 4.3 GB more. Keep the phone unlocked while it
   copies.
3. Without a phone connected, the install folder gets
   `RE-Amped2-android-pack.zip` (about 4 GB): your game, in one file.
   - Get the app as above, or use `RE-Amped2.apk` from the install folder.
   - Copy the pack to the phone (USB or a card), open RE-Amped2, tap **Choose
     the disc image** and pick the pack instead. You can delete the pack
     afterwards.
   - The pack holds your copy of the game, so keep it to yourself. Only open
     packs you built.
4. To update, build a new pack and choose it from **Add or update game
   files** (long-press the app's icon). Your saves stay.

**On-screen controls.** A stick on the left, A, B, X and Y on the right, the
two triggers above them. On the snow the buttons are the controller's own (B
for rails, Y for hand plants). In the air they turn into arrows and work as
the right stick, for grabs: up, down, left, right, and two neighbours for a
diagonal. A button you hold through the jump stays what it was. They hide
when you use a gamepad and come back when you touch the screen.
`TouchControls`, `TouchSize` and `TouchOpacity` in `amped2.ini` change them.

You need Android 10 or newer with OpenGL ES 3.2 (most phones since 2017).

**Android TV.** It runs on a 2015 NVIDIA Shield TV Pro, at 51 to 60 fps in a
level, with an Xbox controller over Bluetooth. You need a controller; the
TV's remote isn't enough. The screen stays black for about five seconds
while the game starts. The first start after an install or update stutters
while the device prepares the graphics; it keeps the result. Building the
game on the Shield itself takes about 30 minutes.

---

## Playing

**Controller:** an Xbox-style controller works out of the box, with rumble.

**Keyboard** (`KeyboardPreset` in `amped2.ini`; a controller works alongside
either):

| Action | `default` | `wasd` |
|---|---|---|
| Steer (left stick) | number pad | W A S D |
| D-pad | arrow keys | number pad |
| A / B / X / Y | Z / X / A / S | Space / J / K / L |
| White / Black | Q / E | U / O |
| Left / right trigger | 1 / 3 | Q / E |
| Right stick | I J K L | arrow keys |
| Start | Enter | Enter or Esc |
| Back | Backspace | Backspace or Tab |

**Keys:** **F11** or **Alt+Enter** switches between a window and full
screen. **F3** shows the frame rate and the active mods.

**Saves** are in `game\UDATA` in the install folder.

### Developer challenges

New in 0.4.0, with the RE-Amped2 menus: **Career › Developer Challenges**
lists six challenges the developer recorded across the mountains. In a Pro
race you chase the developer's own run down the line; in a photo shoot you
fly through the rings of their line and beat their score. A won challenge
gets a green check, and every third win gives your boarder a stat point.
Wins are kept in `devchallenges.json` in the install folder. The runs ship
as recordings in `content/dev-challenges`; the installer builds the
challenges from your own game files.

### Player-made mountains

New in 0.7.0: runs that aren't on the disc. Pick *Ride!* in Career or Free
Ride, then *Custom created runs*. *Original runs* takes you to the game's own
mountains.

Three come with RE-Amped2, made from the measured heights of real mountains
in Norway:

| | Runs | Drop | On the way down | Pro scores (low / medium / high) | Photo scores |
|---|---|---|---|---|---|
| **Trysil Park** | 2, up to 1.2 km | 470 m | 14 jumps and tabletops, 64 rails and boxes, a half-pipe | 125,000 / 200,000 / 300,000 | 75,000 / 150,000 / 250,000 |
| **Tryvann Park** (Oslo), at night under floodlights | 3, up to 1.3 km | 540 m | 20 jumps and tabletops, 87 rails and boxes, a half-pipe with its own start, where the superpipe was | 150,000 / 275,000 / 400,000 | 100,000 / 175,000 / 250,000 |
| **Geilo Park** | 2, up to 1.2 km | 490 m | 14 jumps and tabletops, 62 rails and boxes, a half-pipe | 200,000 / 350,000 / 500,000 | 150,000 / 250,000 / 400,000 |

The slopes are the real ones, about twice as steep as they are, because real
park runs feel flat in this game. The jumps, rails and cabins on them are
ours. The heights are © Kartverket (CC BY 4.0).

The goals you reach, your best scores and the skill points you earn are kept
with your career, and the skill points count on the game's own runs too. The
game's own goals and your rank stay as they are.

#### Make your own

![The mountain editor in a browser, with Trysil Park open: two runs with jumps, rails and cabins between the trees, the tools on the left, the name and score goals on the right](screenshots/mountain-editor.png)

The editor comes with the game: open `Mountain editor.html` in the install
folder. It runs in your browser and sends nothing anywhere. Its **Guide**
button takes you through your first mountain in about ten minutes.

- **Start** with a blank mountain, with the measured heights of a real one, or
  with a slope from your own copy of the game.
- **Shape it** with brushes, paint powder, ice and rock, plant a forest, and
  pick one of ten skies, two of them nights with lamps.
- **Build** jumps, half-pipes, rails, boxes, lifts and cabins, and draw the
  runs. The ride preview works out speed and air before you try it.
- **Ride it:** drag the saved mountain onto `Add my mountains.cmd` in the
  install folder (on Linux, put it in `my-mountains` and run
  `./add-my-mountains.sh`). It is then under *Ride!*, *Custom created runs*.
- **Share it:** *Copy and submit* copies the mountain and opens a form here on
  GitHub, and the good ones ship in later releases. A mountain is a small text
  file with heights, placements and names, and nothing from the game.

[docs/mountains.md](docs/mountains.md) has the details and the file format.

### Settings

With the RE-Amped2 menus, **Options and Mods › Game Options** has *Window*
and *Resolution*, and **Options and Mods › Mods and Graphics** turns mod packs
and texture packs on or off and sets *Upscaling* (Standard or FSR) and
*Sharpening* (Off to High), which change the picture at once, and
*Snowmen and Gaps* (Normal, Far, Very far or Always), how far away the
snowmen and gap sparkles show.

Every setting is in **`amped2.ini`**, next to `RE-Amped2.exe`. The game
writes it the first time it starts, with each line commented out. Remove the
`;` in front of a line to use it, then restart.

| Section | Setting | Values |
|---|---|---|
| `[Display]` | `WindowSize` | `1280x960`, `1920x1080`, … |
| | `WindowMode` | `windowed` or `borderless` (the default on Android, where `windowed` keeps the status and navigation bars) |
| | `RenderScale` | `1` to `8` (fractions such as `1.5` too), or `720p`, `1080p`, `1440p`, `4k` |
| | `VideoModes` | which of `480p`, `720p`, `1080i`, `widescreen` the game may use, or `none` |
| | `Anisotropic` | `1` (off) to `16` (default) |
| | `FXAA` | `1` on, `0` off (default) |
| | `Upscale` | `bilinear` (default) or `FSR`: how the picture is scaled up to a larger window (Windows) |
| | `Sharpen` | `0` (off) to `1`; `0.8` with `Upscale=FSR` unless set (Windows) |
| | `TextAspect` | `1` (default) draws text at its own proportions in 16:9 |
| | `FrameRate` | `60` (default), `display` (your monitor's refresh rate), a number such as `120` or `144`, or `unlimited`. The game measures its own frame time, so it plays at the same speed; how high it goes depends on your PC |
| | `AspectRatio` | `16:9` (default), `21:9`, `32:9`, another `width:height`, or `window` (the window's shape). Wider shows more of the mountain to the sides; menu text and the HUD stay 16:9 in the middle, and menu backgrounds fill the screen |
| `[Input]` | `KeyboardPreset` | `default` or `wasd` |
| | `KeyMap` | your own key bindings, e.g. `A=SPACE\|Z,START=RETURN` |
| | `DeadZone` | `0` to `0.9` |
| | `Rumble` | `1` or `0` |
| | `TouchControls` | on-screen controls on Android: `auto` (default), `on`, `off` |
| | `TouchSize`, `TouchOpacity` | percent: `60` to `160`, `10` to `100` |
| `[Audio]` | `Volume` | `0` to `100` |
| `[Game]` | `PlayMovies` | `1` (default), `0` skips the intro movies |
| | `Mods` | `1` (default), `0` plays the original game data |
| | `ModPacks`, `TexturePack`, `MoviePack` | `1` (default) or `0` |

### Mods and texture packs

Mods live in the install folder's `mods` folder and never touch your game
files. `mods\mods.json` lists the packs to use, and each pack is a folder in
`mods\packs\`. The RE-Amped2 look (logo, splash and loading screen) is
one of them, `re-amped2`; its sharper text is another, `fonts`, made by the
installer from your own game's fonts. To make your own, see the modding sections of the
[developer guide](docs/DEVELOPING.md#settings-amped2ini).

**HD movies (Windows, experimental).** Tick *Convert the movies to HD* in
the installer. It downloads two free tools, FFmpeg and Real-ESRGAN (with
your consent; 120 MB). After the install it makes 1440x1080 copies of the
game's movies from your own disc, upscaled on your graphics card, into
`mods\movie_pack\`. The game shows each copy in place of the original
640x480 picture as soon as it is done; sound, timing and skipping are
unchanged.

All 50 movies take a few hours (about 5 hours on an RTX 2070 laptop GPU)
and about 6.5 GB. The conversion runs in a minimised window. If you close it,
`Convert HD movies.cmd` in the install folder carries on where it stopped.
`MoviePack=0` in `amped2.ini` turns the copies off. The recipe is
`tools\mods\movie_pack.py` (see the
[developer guide](docs/DEVELOPING.md#the-movie-pack)).

---

## Known issues

In the current release (0.7.1):

- **Linux is played on the Steam Deck** and tested under WSL2 and in
  containers. Reports from Ubuntu, Fedora, Arch, Bazzite and others are very
  welcome, working or not.
- **Custom runs have no snowmen, gaps or trick goals yet**, only Pro and Photo
  scores.
- **HD movies on Linux** (`./install.sh --hd-movies`) are made with a plain
  resize, not the AI upscaler, unless you add Real-ESRGAN yourself, and have
  only been tried under WSL2.
- **Now and then the in-level music repeats the same few seconds** until the
  next track starts. Sound effects keep working. Your `amped2.log` from such
  a session helps.
- **An occasional 1–2 second hitch** in a level, about once an hour.
- **The on-screen controls on Android are new.** They play well on a Galaxy
  S25; no other phone or tablet has been tried with them. Tell us how they
  feel on yours. Older phones are slow: a 2017 Mate 10 Pro runs levels at
  about 19 fps.
- **RecompLauncher on Linux** is x86-64 only (on arm64, use the install
  script).
- **Achievements** read your career save: progress from before the first
  run with RecompLauncher counts when the game next saves, as "Casual"
  (earned earlier). There are no best-trick leaderboards yet.
- **Android: changing to an app signed with another key** (from a
  `RE-Amped2.apk` built on your PC to the one from the releases page or
  RecompLauncher, or to one from another PC) needs the old app uninstalled
  first, which deletes its saves. Copy
  `Android/data/org.reamped2.app/files/game/UDATA` off the phone first and
  back afterwards.

---

## Reporting problems

Open an [issue](../../issues) and include:

- what you were doing, what happened, and how often;
- **`amped2.log`** from the install folder. The game rewrites it on every
  start, so copy it before starting again;
- after a crash, the newest folder in **`crash`** in the install folder,
  zipped. The game saves a report there and tells you where;
- **`amped2-coverage.txt`** from the install folder, if you like. It lists
  the parts of the game's code that are still guesses and that your play
  reached, which tells us what to fix first;
- for install problems, **`install.log`**, and the step that failed;
- your disc (USA or Europe), Windows version (or Linux distro), graphics
  card, and whether you play with a controller or the keyboard.

Not sure it's a bug, or just want to ask something first? The
[Discord](https://discord.gg/e2SfPrMK) is the quickest place. Bugs still
belong in an issue, so they don't get lost.

---

## Community

The [RE-Amped2 Discord](https://discord.gg/e2SfPrMK) is the place to ask
questions, share clips and screenshots, tell us how it runs on your PC
(Linux reports especially welcome), and follow what's coming next.

[![Join the RE-Amped2 Discord](https://img.shields.io/discord/1567622487565541478?label=Join%20the%20Discord&logo=discord&logoColor=white&color=5865F2&style=for-the-badge)](https://discord.gg/e2SfPrMK)

---

## FAQ

**Is this an emulator?** No. The game's code is translated into C once and
compiled into a normal Windows (or Android, or Linux) program, which is why
it runs so well.

**Why does the installer compile the game?** So that none of the game is
ever distributed. The translation happens on your PC, from your own disc,
and the result stays there.

**Can I get the game files here?** No. You need your own copy of Amped 2.

**Which disc works?** The USA and the European/Australian releases.
Pre-release and dev-kit builds of the game don't: the installer says so.

**Online play?** No. Xbox Live for the original Xbox shut down long ago.

**Linux? Steam Deck?** Yes, since 0.3.0: see [On Linux](#on-linux). Arch-based
distros can use the community AUR package, and the Steam Deck plays it well,
installed through RecompLauncher ([On the Steam Deck](#on-the-steam-deck)).
macOS is planned.

**Android?** Yes, with on-screen controls or a gamepad: see
[On Android](#on-android-new-in-050). The app builds the game on your phone
from your disc image; you don't need a PC.

**Can I install it with RecompLauncher?** Yes, on Windows
([In RecompLauncher](#in-recomplauncher-new-in-050)), Linux
([On Linux](#on-linux)) and the
[Steam Deck](#on-the-steam-deck).

**Xbox, PlayStation?** Planned or being explored; see [PLAN.md](PLAN.md),
Parts C and D.

**Windows says "Windows protected your PC".** The installer isn't
code-signed. Choose **More info → Run anyway**, after checking the
SHA-256 on the release page if you like.

**I only have the physical disc.** You need a disc image made from it. Any
tool that rips original Xbox discs to `.iso` or `.xiso` works.

---

## Where the installer comes from

- **What you download:** `RE-Amped2-Setup.exe` (Windows) and
  `RE-Amped2-<version>-linux-source.tar.gz` or the AppImage (Linux), from the
  [Releases page](../../releases) only. Neither is code-signed. The
  community AUR package `re-amped2` downloads the release's
  `RE-Amped2-v<version>-Linux-x64.tar.gz` and checks its SHA-256 (all
  Linux files are made by the [Linux workflow](.github/workflows/linux.yml),
  which also builds and installs an Arch package of its own as a test).
  `RE-Amped2-v<version>-Windows-x64.zip` is the same installer with
  [installer/recomplauncher.json](installer/recomplauncher.json), for
  RecompLauncher. The game
  itself, `RE-Amped2.exe`, is compiled on your PC during the install, so it
  is never downloaded.
- **How it is built:** by the
  [Installer workflow](.github/workflows/installer.yml) on GitHub Actions,
  from this repository at the release tag and the toolkit fork
  [Nico-D-eu/xboxrecomp](https://github.com/Nico-D-eu/xboxrecomp) at the
  commit in [installer/toolkit.ref](installer/toolkit.ref). The two
  third-party tools in it, xdvdfs and unluac, are downloaded at fixed
  versions and checked by SHA-256. Anyone can read the workflow and its
  runs.
- **Who maintains it:** [Nico-D-eu](https://github.com/Nico-D-eu). Changes
  from anyone else come in as pull requests and are reviewed before they
  are merged.
- **Checking a download:** compare its SHA-256 with the one on the release
  page. On Windows: `certutil -hashfile RE-Amped2-Setup.exe SHA256` in a
  command prompt. On Linux: `sha256sum -c` with the `.sha256` file. If it
  doesn't match, don't run it; [open an issue](../../issues) with its
  SHA-256 and where you got it.

## Privacy

This program will not transfer any information to other networked systems
unless specifically requested by the user or the person installing or
operating it.

- **The installer** downloads only while it installs, and sends nothing
  about you or your PC:
  - the build tools you agree to, through Windows' package manager
    (winget), from their publishers;
  - the recompiler's Python packages (Capstone, plus NumPy and Pillow for
    the RE-Amped2 menus) from the Python Package Index;
  - only if you tick *Convert the movies to HD*: FFmpeg and Real-ESRGAN, at
    fixed versions checked by SHA-256, from GitHub releases (BtbN's FFmpeg
    builds, and Real-ESRGAN's own);
  - only if you tick *Also build an Android app*: Microsoft's build of
    OpenJDK, Google's Android command-line tools (which then fetch the
    Android SDK and NDK from Google) and SDL's source, at fixed versions
    checked by SHA-256. With *Install it on a phone*, the app and the game
    go to your phone over USB and nowhere else.

  On Linux, `install.sh` uses your distro's package manager for the build
  tools you agree to, and pip for the recompiler's Python packages.

  These downloads fall under the
  [Microsoft Privacy Statement](https://privacy.microsoft.com/privacystatement),
  the [PyPI Privacy Notice](https://policies.python.org/pypi.org/Privacy-Notice/),
  [Google's Privacy Policy](https://policies.google.com/privacy) (the Android
  tools) and the privacy policies of each tool's publisher. Installing
  through RecompLauncher, its own
  [privacy policy](https://recomplauncher.com/privacy) covers what the launcher
  does, such as cloud saves if you turn them on.
- **The game** makes no network connections.
- **Logs and crash reports** (`amped2.log`, `crash\`) stay on your PC unless
  you attach them to a report yourself.

---

## For developers

- [Developer guide](docs/DEVELOPING.md): the recompilation pipeline,
  building from source, the installer, and the bring-up notes.
- [Nico-D-eu/xboxrecomp](https://github.com/Nico-D-eu/xboxrecomp), branch
  `amped2-fixes`: the toolkit fork with RE-Amped2's changes. The build
  expects it in a sibling folder, `../xboxrecomp`.
- [CONTRIBUTING.md](CONTRIBUTING.md): how to help. The one rule is never to
  submit game files or anything made from them.
- [AGENTS.md](AGENTS.md): rules for AI coding agents.

## Support the project

RE-Amped2 is free, and it stays free. If you'd like to say thanks, you can
[buy me a coffee](https://buymeacoffee.com/nico.d). It's entirely optional
and unlocks nothing: every player gets the same game, the same releases and
the same help. Bug reports and play-testing help the project just as much.

## Credits

- **Amped 2** was made by Indie Built and published by Microsoft Game
  Studios.
- **[xboxrecomp](https://github.com/sp00nznet/xboxrecomp)** by sp00nznet and
  its contributors is the toolkit RE-Amped2 is built on. Its audio core comes
  from **[xemu](https://github.com/xemu-project/xemu)**.
- **[xdvdfs](https://github.com/antangelo/xdvdfs)** extracts the disc image.
  **[unluac](https://sourceforge.net/projects/unluac/)** decompiles the menu
  scripts for the RE-Amped2 menus. **[Capstone](https://www.capstone-engine.org/)**
  disassembles the game's code. **[FFmpeg](https://ffmpeg.org/)** and
  **[Real-ESRGAN](https://github.com/xinntao/Real-ESRGAN)** make the
  optional HD movies.

## Legal

- RE-Amped2 is an **unofficial, free fan project**, not affiliated with or
  endorsed by Microsoft. Amped, Amped 2 and Xbox are trademarks of Microsoft
  Corporation. Amped 2 © Microsoft Corporation.
- **No game code or data** is in this repository or in its releases. The
  installer builds the game on the player's PC, from the player's own disc.
- This project's own code is under the **MIT licence** ([LICENSE](LICENSE)).
  Third-party components and their licences are listed in
  [NOTICE.md](NOTICE.md).
- RE-Amped2's art and the screenshots in this README were created under
  Microsoft's
  ["Game Content Usage Rules"](https://www.xbox.com/en-US/developers/rules)
  using assets from Amped 2, and they are not endorsed by or affiliated
  with Microsoft. The screenshots are not part of any download.
