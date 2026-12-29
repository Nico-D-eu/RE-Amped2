# RE-Amped2 installer

`RE-Amped2-Setup.exe` is the player-facing way to get the recomp: a four-step
wizard that builds the game on the player's PC from their own disc image.
No game code or data is in it; it carries this project's sources, the
xboxrecomp toolkit, xdvdfs and the RE-Amped2 look (15 MB in all).

Version 0.3.1 is an **early-access** build (0.2.0 was the first public one,
0.1.0 the testers'): the header carries an
EARLY ACCESS tag, the footer says `v0.3.1 · Early Access`, and the first and
last pages and `README.txt` ask testers to report problems on GitHub Issues
(`Links.Issues` in `Shortcut.cs`) with their `amped2.log`. The footer's **Licences** link
opens the licence texts (see below).

## What the player sees

1. **Disc.** Pick the `.iso`/`.xiso` (or drop it on the window or on the
   `.exe`). The image is checked with `xdvdfs`: it must list, and its
   `default.xbe` must carry title ID `0x4D530041` and the retail entry point
   `0x00254899` (pre-release and dev-kit builds share the title ID but not
   the code). USA and Europe both pass.
2. **Location.** Install folder (default `C:\Games\RE-Amped2`, or the last
   one used), and four checkboxes: desktop shortcut, the RE-Amped2 menus
   (the menu mod), the RE-Amped2 look (the branding pack and sharp fonts) and, unticked by
   default, HD movies (below). HD movies add 6.5 GB to the space needed.
   Below them, unticked: **Also build an Android app (APK)**, with **Install
   it on a phone connected over USB** and **Copy the HD movies to the phone
   too** under it (stage 8, `tools\android\build_android.ps1`; about 8 GB
   more on the PC). Its downloads (OpenJDK 17, Google's command-line tools
   and the Android SDK/NDK, SDL 2.30.10; pinned and hash-checked) are listed
   in the consent dialog (`AndroidTools.cs`), which also accepts Google's
   Android SDK licence for the player.
   The page lists the build tools: found, missing but installable (winget),
   or missing with a download link. Folders under Program Files or Windows are
   refused, since the game writes its saves and `amped2.ini` beside itself.
   **Nothing is installed without consent:** if any tool would be installed,
   Install first opens a dialog (`ConsentDialog.cs`) listing each tool with
   its publisher, size, purpose and a link to its licence terms, plus the
   Python packages fetched into the temporary folder. Only after the player
   ticks "I accept ..." and clicks *Agree and install* does the install
   start. With HD movies ticked, the same dialog (or one of its own, *Agree
   and download*, when no build tool is missing) lists FFmpeg and
   Real-ESRGAN. The approved tool names go into `InstallOptions.ApprovedTools`, and
   `Toolchain.InstallMissing` refuses any tool not in that set (for example
   CMake, if the build tools turn up without it): the install stops and asks
   the player to go back. winget's `--accept-package-agreements` is passed
   only for approved tools.
3. **Install.** The stages below, with a progress bar, elapsed time and a
   "Show details" log. Cancel kills the running tool's process tree.
4. **Done.** What was installed and where, short play tips (controls, F11,
   Game Options, where saves live), and a box with a "Report a problem"
   button that opens GitHub Issues. On failure: the step that failed, a plain
   explanation and advice, and the install log.

## What it does

All work happens in `<install>\_install_temp`, removed at the end.

| Stage | Work |
|---|---|
| Build tools | Finds Python 3.10+ (64-bit, with venv), Visual Studio C++ tools + Windows SDK (vswhere), a CMake that knows that Visual Studio's generator (VS-bundled first), Java (only for the menu mod). Missing ones the player approved are installed with winget: `Microsoft.VisualStudio.2022.BuildTools` (VCTools workload + CMake), `Python.Python.3.13` (user scope), `Kitware.CMake`, `Microsoft.OpenJDK.21`. |
| Disc | `xdvdfs unpack` straight into `<install>\game`. Existing files are overwritten, so a reinstall keeps `game\UDATA` (saves). |
| Recompiler | Unpacks the payload to `_install_temp\src\amped2` and `\xboxrecomp`, makes `src\amped2\game` a junction to `<install>\game`, creates a venv and installs `capstone>=5,<6` (plus `numpy pillow` for the menu mod). |
| Translate | `tools\regen.ps1 -Python <venv python>` (steps 2–5; no Ghidra, so no FidDb names, which the build does not need). |
| Compile | `cmake -G "<that VS>" -A x64 -DCMAKE_GENERATOR_INSTANCE=... -DAMPED2_MP_JOBS=<cores, RAM/3 GB, 2..8>`, then `cmake --build --config Release --parallel`. |
| Menu mod | `tools\mods\menus.py` with Java on PATH; `mods\build\game` is copied to `<install>\mods\build\game`. A failure here only skips the mod. |
| HD movie tools | Only with HD movies ticked and both tools approved (`MovieTools.cs`). Downloads FFmpeg (BtbN's LGPL shared build, month-end autobuild 2026-10-31) and Real-ESRGAN ncnn-vulkan v0.2.5.0 from GitHub, checks each zip's SHA-256, and unpacks only what the recipe uses into `<install>\tools\bin\ffmpeg` (`bin\` without ffplay, and `LICENSE.txt`) and `tools\bin\realesrgan` (the program, `vcomp140.dll` and the realesr-animevideov3 models). A `.sha256` stamp skips the download on an update. Then it copies `tools\mods\movie_pack.py` to `<install>\tools\mods\` and writes `Convert HD movies.cmd`, which runs it with the Python the install used (`py -3` if that one is gone). A failure here only skips the HD movies. |
| Mountain editor | In Finish: `tools\mountain-editor` goes to `<install>\mountain-editor`, with `Mountain editor.html` beside the game to open it. `Add my mountains.cmd` runs a copy of `tools\mods\mountain.py mine` (standard library only) with this Python and Java, and makes every mountain in `<install>\my-mountains` ready to ride. On an update that runs once by itself, so the player's own stay in the menus. |
| Look | After Finish: `branding\pack\textures` (from `tools/branding/build.py`) goes to `<install>\mods\packs\re-amped2\textures`, with `re-amped2` first in `mods\mods.json` (other packs are kept). Without the menu mod, the loading screen's controller pictures stay, since their labels do (`menu-mod-only.txt`). Then `tools\mods\font_pack.py` (venv Python with NumPy and Pillow, a few seconds) scales the player's font atlases 4x into `<install>\mods\packs\fonts`, listed after `re-amped2`; if it fails, only the fonts are left out. If unticked, an update removes both packs. |
| Finish | `RE-Amped2.exe` (+ `RE-Amped2.pdb` for the crash handler), `RE-Amped2.ico`, `README.txt` (with the unofficial-project and Game Content Usage Rules notices), `install-info.txt` (sources' commits), `licenses\` (the licence texts, as below), desktop shortcut. An install from before the rename to RE-Amped2 loses its `Amped2.exe`, `Amped2.ico`, `amped2_recomp.pdb` and `Amped 2` desktop shortcut. |

Cleanup removes the junction on its own first and checks it is gone before
deleting the work folder, so the delete can never reach `game\`.

After a successful install with HD movies, the installer starts
`Convert HD movies.cmd` minimised, below normal priority (its children
inherit that), and the Done page says so. The recipe converts the start-up
movies first. Each copy is written as `.mp4.part` and renamed when it is
complete, so the game, which looks for a copy each time a movie starts,
uses finished ones straight away. On the RTX 2070 Max-Q all 50 took 4 h 48
min. Closing the window stops it; running the `.cmd` again skips the
finished movies. Without Vulkan, Real-ESRGAN fails and the recipe switches
to a plain Lanczos resize. An update leaves existing copies and tools alone,
ticked or not.

The full log is `<install>\install.log`. The install folder is remembered in
`HKCU\Software\REAmped2\Amped 2` (`InstallDir`) for the next run.

## Building the installer

Needs the .NET SDK (any recent one; the target is .NET Framework 4.8, which
Windows 10 and 11 have built in) and git.

```powershell
.\installer\build.ps1
```

It packs `obj\payload.zip` from the working trees of `amped2` (minus
`installer\`, `.claude\` and `screenshots\`) and `..\xboxrecomp` (git-tracked plus untracked,
not ignored, so never `game\`, `mods\`, generated code or build output),
`tools\bin\unluac.jar` and `..\xdvdfs.exe`, then builds
`installer\dist\RE-Amped2-Setup.exe`. Uncommitted changes are included;
`manifest.txt` in the payload (and `install-info.txt` after an install)
records the commits with `+modified`. Commit both repos first for a release.
`-Toolkit <path>` packs another xboxrecomp checkout (a worktree of a branch
that isn't merged yet). The build ends with `pack-launcher-zip.ps1`, which
writes `dist\RE-Amped2-v<version>-Windows-x64.zip` (below).

## For launchers: `--prepare` and recomplauncher.json

```
RE-Amped2-Prepare.exe --prepare [--game=<disc image>] --dir <folder> [--menus] [--look] [--accept-tools]
```

runs the install with no window: the same `InstallJob` the wizard runs
(`src\Headless.cs`), into `<folder>`. stdout carries only progress lines in
RecompLauncher's form, `progress 0.420 Compiling the game: ...`; messages go
to stderr and the full log to `<folder>\install.log`. No desktop shortcut, no
HD movies, no Android app, and the wizard's registry entry is left alone.
Build tools are fetched only with `--accept-tools` (the player's tick in
the launcher stands in for the consent dialog); without it a missing tool
ends the run with exit code 3 and its name.

With `RECOMPLAUNCHER=1` nothing is installed and nothing asks for
administrator rights: missing tools are downloaded, portable, into
`{data}\tools` (`recompdata\tools` in the game's folder, or
`RECOMPLAUNCHER_DATA`), on the game's drive, and the launcher's Uninstall
removes them with the game. Tools the PC already has are used as before.

- Python: python.org's NuGet package (a whole Python, venv and pip
  included, as a zip; pinned version and SHA-256 in `src\Toolchain.cs`).
- `tools\portable_tools.py` (run with that Python) fetches the rest:
  Microsoft's C/C++ compiler and the Windows SDK straight from the Visual
  Studio 2022 channel manifest (compiler packages are zips, the SDK's MSIs
  are unpacked with `msiexec /a`, an extraction that needs no elevation;
  every file checked against the manifest's SHA-256), then CMake, Ninja and
  a Temurin JRE for the menus (pinned versions and hashes). About 500 MB
  download, 1.2 GB on disk; the other processors' libraries, the SDK's
  sources and C++/WinRT headers, and `vctip.exe` (the compiler's telemetry)
  are left out. msiexec can't write paths over 260 characters, so the SDK
  is unpacked in a short temporary folder (`<drive>:\ra2sdk-*`, else
  `%LOCALAPPDATA%\Temp`) and moved.
- The build then uses CMake's Ninja generator with the compiler's `PATH`,
  `INCLUDE` and `LIB` (`msvc\env.txt`), not MSBuild: there is no Visual
  Studio. The exe lands in `build\` instead of `build\Release\`.
- Only the game target is built (`--target RE-Amped2`): Ninja names the
  objects of the toolkit's test programs after their sources' full paths,
  which pass Windows' 260 characters in a deep game folder. The game's own
  deepest object sits about 90 characters below the game folder, so a
  folder up to about 150 characters long builds.
- A rebuild after an update finds the tools there and downloads nothing.
- `AMPED2_PORTABLE_TOOLS_ONLY=1` (tests) ignores the PC's own tools.

Outside the launcher (the wizard, or `--prepare` without
`RECOMPLAUNCHER=1`) winget installs them as before.

In the launcher zip the
installer is named `RE-Amped2-Prepare.exe` (the same binary; RecompLauncher
doesn't run installers, and the wizard still opens without arguments).

- `--game=<path>` as one argument (or `--game <path>`). Without it, the game
  files already in `<folder>\game` are used, checked as a disc is (title ID
  and retail entry point): RecompLauncher's `keeps_copy` runs the build
  again after an update without asking for the disc.
- A wrong disc also prints `wrong-input game <reason>` on stdout, so the
  launcher asks for the copy again.
- `recompdata\re-amped2-build.txt` (or `RECOMPLAUNCHER_DATA`) records the
  sources and options of a finished build; removed before a build, written
  after it. A run that finds it unchanged, with `RE-Amped2.exe` there,
  prints `progress 1 Already built` and exits 0 (a reinstall of the same
  release).

| Exit code | Meaning |
|---|---|
| 0 | Installed; `RE-Amped2.exe` is in the folder |
| 1 | Bad arguments, or the wizard is open |
| 2 | Not the retail Amped 2 disc (USA or Europe) |
| 3 | Build tools missing and not allowed, or not installable on this PC |
| 4 | The build failed (`install.log`) |
| 5 | Cancelled (Ctrl+C) |
| 6 | A folder the game can't keep its saves in (Program Files, Windows, a drive's top) |

The game itself exits with 10 when it can't find its game files.

`recomplauncher.json` (this folder) describes RE-Amped2 to
[RecompLauncher](https://recomplauncher.com): the disc it wants, the
`prepare` step above with licence and option ticks, `RE-Amped2.exe` to
start, the saves (`game\UDATA`, `game\TDATA`, `amped2.ini`,
`devchallenges.json`), the `amped2.ini` settings it shows on the game's
page, folders, buttons and messages for the exit codes. It validates against
https://recomplauncher.com/schema/recomplauncher.json. `pack-launcher-zip.ps1`
puts it beside `RE-Amped2-Prepare.exe` in the release zip.
RecompLauncher runs the step again after every new release, which the game
needs (it is compiled from that release's sources). When `amped2.ini`
keys change, change the `settings` here too. RecompLauncher's Developer
tools (Settings › Developers, "Add a build" on an unzipped release) check
the file. In Big Picture mode RecompLauncher sets
`RECOMPLAUNCHER_MODE=bigpicture`, and the game then starts borderless unless
`WindowMode` is set.

Neither the game nor this installer checks for or installs updates, with or
without `RECOMPLAUNCHER=1`: they make no requests for releases at all.
Updates come from wherever the game was installed from (RecompLauncher, the
release page, the AUR).

### On Linux

`tools/linux/package.sh` also packs `RE-Amped2-v<version>-Linux-x64.tar.gz`
for RecompLauncher: the Linux tarball's files at the top of the archive,
with `RE-Amped2-Prepare` (`tools/linux/launcher-prepare.sh`) and a Linux
`recomplauncher.json`, made from this one when packing: `prepare.done` must
list files that all exist after a build, so the two systems can't share
one. The step takes the same arguments as the Windows one and runs
`install.sh` into the folder, without asking anything and without an
applications-menu entry; the build marker and "Already built" work the
same. It never installs anything on the system (that needs `sudo`): when
build tools are missing it fetches portable ones if the player allowed it
(below), else it stops with code 3 and prints the command that installs
them. Exit codes: 0, 1 (arguments), 2 (not the retail disc, with `wrong-input`),
3 (build tools), 4 (the build failed), 10 (no game files to build again
from). The other Linux tarball is named `...-linux-source.tar.gz`, so the
launcher never takes it for the game.

`tools/linux/appimage.sh` packs that same tarball as
`RE-Amped2-v<version>-Linux-x64.AppImage` (the Linux CI job does both),
which the launcher's developers asked for: the tarball's files at the
AppDir root (so `recomplauncher.json` is the image's own manifest), plus
`AppRun` (`tools/linux/AppRun`), `RE-Amped2.desktop` and the icon. The
launcher never runs it as an AppImage: it unpacks it into the game's folder
with `APPDIR` set to that folder, and the setup step and game start as from
the tarball, so nothing in them reads `APPIMAGE`. Run by hand, `AppRun`
starts a built game (its own folder, else `~/Games/RE-Amped2`) or says how
to build one: `--install DISC.iso [DIR]` runs install.sh from inside the
image, `--prepare` the launcher's step. Check one as the launcher uses it:
`./RE-Amped2-*.AppImage --appimage-extract`, then
`env -u APPIMAGE APPDIR=$PWD/squashfs-root squashfs-root/AppRun --help`.

#### Build tools on Linux (no `sudo`)

A PC without build tools (and every Steam Deck or image-based system,
where packages can't be installed) gets portable ones, as on Windows. With
`--accept-tools` (the Linux manifest's "Download the free build tools"
tick) and install.sh reporting missing tools (code 3), the step downloads
into `{data}/tools` (about 300 MB, 1 GB unpacked), then runs install.sh
again with `--tools=<that folder>`; later setups (updates) reuse it:

- a Python: python-build-standalone 3.13.16 (pinned in the step itself,
  since portable_tools.py needs a Python to run);
- `tools/portable_tools.py` with it: zig 0.14.1 as the compiler (`zig cc`
  is Clang with its own glibc headers; wrappers `cc`, `ar` and `ranlib`
  target glibc 2.31), CMake 3.31.10, Ninja 1.12.1, a Temurin 21 JRE for
  the menus, and the **kit**;
- the kit (`tools/linux/build-kit.sh`, CI workflow "Linux kit"): SDL2
  2.30.12, libepoxy 1.5.10 and OpenSSL 3.0.15's libcrypto as shared
  libraries built on Ubuntu 20.04 (glibc 2.31), with headers and a static
  pkg-config. SDL2 loads X11, Wayland, PulseAudio, ALSA, D-Bus and udev at
  run time and libepoxy loads libGL/libEGL, so the three need nothing but
  glibc. The game is linked with an rpath of `$ORIGIN/lib`, and install.sh
  puts the three libraries in `lib/` beside it with their licences.

The kit is a release of the toolkit fork (Nico-D-eu/xboxrecomp, tag
`linux-kit-1`): a release in RE-Amped2's own repository could become its
"latest", which RecompLauncher installs. Its URL and SHA-256 are in
`tools/portable_tools.py`. `AMPED2_LINUX_KIT_URL` (a URL or
a local file) replaces it for tests. A PC that has the tools builds as
before, with its own libraries. The game, not the tools, is what needs a
desktop: its GL comes from the system's driver.

x86-64 only for now: on arm64 the step still needs the system's tools.

Achievements and leaderboards: [docs/achievements.md](../docs/achievements.md).

### Release builds on GitHub

`.github/workflows/installer.yml` builds the same installer from the public
repositories, on every `v*` tag or by hand (Actions › Installer › Run
workflow), so anyone can check where a release comes from:

- this repository at the tag;
- the toolkit fork at the full commit in `toolkit.ref`. Push that commit
  to `Nico-D-eu/xboxrecomp` and update the file before tagging;
- xdvdfs and unluac from `fetch-tools.ps1`, which downloads fixed versions
  and checks their SHA-256 (also handy locally:
  `.\installer\fetch-tools.ps1 -OutDir ..\tools`, then pass `-Xdvdfs` and
  `-Unluac` to `build.ps1`).

The installer comes out as a workflow artifact, with its SHA-256 in the run's
summary, and the launcher zip as a second one (again with the signed
installer once signing is on). `.github/workflows/linux.yml` packs the Linux tarball
(`tools/linux/package.sh`, see DEVELOPING "Linux release") from the same two
commits on the same triggers; the toolkit commit must include the Linux back
end for that tarball to build. Signing through [SignPath Foundation](https://signpath.org/) is
wired in and switches on when the repository variable
`SIGNPATH_ORGANIZATION_ID` and the secret `SIGNPATH_API_TOKEN` are set; the
project slug `RE-Amped2` and signing policy `release-signing` must match the
SignPath project. Publishing the release stays manual.

The icon (the installer, its window, the installed `RE-Amped2.ico` and the
desktop shortcut) is `..\branding\RE-Amped2.ico`, the same file
`RE-Amped2.exe` embeds. `tools/branding/build.py` also makes the header art
(`assets\header.jpg`, 1600x280 for the 800x140 header at 200% scaling) and
the Done page's badge (`assets\badge.png`). The colours in `WizardForm.cs`
are taken from that art.

## Third-party pieces in the payload

- [xdvdfs](https://github.com/antangelo/xdvdfs) (MIT), disc extraction.
  Licence text: `../licenses/xdvdfs-LICENSE.txt`.
- [unluac](https://sourceforge.net/projects/unluac/) (MIT), Lua decompiling
  for the menu mod. Licence text: `../licenses/unluac-LICENSE.txt`.
- [xboxrecomp](https://github.com/sp00nznet/xboxrecomp) (MIT, with
  LGPL-2.1-or-later files from xemu), the toolkit, as source. Its `LICENSE`,
  `NOTICE` and `LICENSES/` travel with it.
- Downloaded on the player's PC, under their own terms and only with the
  player's consent: Visual Studio Build Tools, Python, CMake, OpenJDK; with
  HD movies, FFmpeg and Real-ESRGAN (into the install folder, see
  `../NOTICE.md`); and into the temporary folder, the pip packages
  (capstone, numpy, pillow).

The HD movie tools are downloaded rather than shipped. Packing them would
make the installer about 8 times bigger (16 MB now; the two zips are 122
MB) for an option most players leave off. It would also make RE-Amped2
the distributor of an LGPL FFmpeg build, which brings source-offer duties.
Downloading pinned, hash-checked releases gives the player the same files
without either cost.

`Payload.LicenseFiles` lists the licence texts: RE-Amped2's `LICENSE` and
`NOTICE.md`, xboxrecomp's `LICENSE`, `NOTICE` and `LGPL-2.1.txt`, and the
xdvdfs and unluac licences. The footer's Licences link extracts them to the
temp folder and opens it, and every install writes them to
`<install>\licenses\`. They come from the payload's `amped2/` and
`xboxrecomp/` trees, so keep the paths in `LicenseFiles` in step if a file
moves. See `../NOTICE.md` for the full picture.
