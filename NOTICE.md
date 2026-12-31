# RE-Amped2: notices

## What this project is

RE-Amped2 is an unofficial fan project. It is **not affiliated with,
endorsed by or sponsored by Microsoft** or Indie Built. Amped, Amped 2, Xbox
and Microsoft are trademarks of Microsoft Corporation. They are used here
only to say which game this project works with.

Amped 2 © Microsoft Corporation.

## What the MIT licence covers

`LICENSE` (MIT) covers this repository's own work: the host program and
hand-written code in `src/`, the tools in `tools/`, the installer in
`installer/`, the configuration in `config/`, and the documentation.

It does **not** cover, and this repository contains none of:

- **the game.** That means its executable (`default.xbe`), its data, music,
  movies and art. Players need their own legally owned copy of Amped 2.
- **the code generated from the game.** `tools/regen.ps1` writes it to
  `src/recomp/gen/` on the player's PC, from the player's own disc. It is
  never committed or distributed.
- **anything built from the game on the player's PC.** That covers the
  compiled `RE-Amped2.exe` and the edited archives the mod recipes write to
  `mods/`. They stay on that PC.

## RE-Amped2 art

The RE-Amped2 logo, start-up splash, loading screen, installer art and icon
(`branding/` and `installer/assets/`) are fan art. They were composed with
the help of AI image tools, using screenshots of the original game as
reference.

> RE-Amped2's art was created under Microsoft's "Game Content Usage Rules"
> using assets from Amped 2, and it is not endorsed by or affiliated with
> Microsoft. Game Content Usage Rules:
> https://www.xbox.com/en-US/developers/rules

RE-Amped2 is free. Nothing in it is sold, and nothing is put behind a paid
subscription.

## Heights of real mountains

*Trysil Park*, *Geilo Park* and *Tryvann Park* (`content/mountains/`) are made
from the national height model of Norway, DTM1 and DOM1, © Kartverket
(https://www.kartverket.no/), licensed under CC BY 4.0
(https://creativecommons.org/licenses/by/4.0/). Changed: cut out, turned, made
coarser and smoothed, about twice as steep, with carved runs, trees where the model has tall ones, and
jumps, rails and pipes added. RE-Amped2 has no connection with the resorts or
with Kartverket.

## Third-party components

| Component | Licence | Where | How it is used |
|---|---|---|---|
| [xboxrecomp](https://github.com/sp00nznet/xboxrecomp) | MIT, with some files under LGPL-2.1-or-later (from [xemu](https://github.com/xemu-project/xemu)) | `../xboxrecomp`, in the installer as source | The recompiler and runtime. See its `LICENSE`, `NOTICE` and `LICENSES/`. |
| [xdvdfs](https://github.com/antangelo/xdvdfs) | MIT | In the installer as `xdvdfs.exe` | Extracts the player's disc image. Text: `licenses/xdvdfs-LICENSE.txt`. |
| [unluac](https://sourceforge.net/projects/unluac/) | MIT | In the installer as `unluac.jar` | Decompiles the game's menu scripts for the menu mod, on the player's PC. Text: `licenses/unluac-LICENSE.txt`. |
| [Recomp Achievements](https://github.com/elripalda/RecompAchievements) (`rl_achievements`), with [rcheevos](https://github.com/RetroAchievements/rcheevos) and [cJSON](https://github.com/DaveGamble/cJSON) | Recomp Achievements License 1.0 (free for games; **not** MIT: launchers need the authors' permission); rcheevos and cJSON MIT | Not in this repository. `tools/fetch_rl_achievements.py` fetches it at a fixed commit into `third_party/rl-achievements`; the installer and the Linux tarballs carry it as source | Built into the game on the player's PC; reports achievements and scores to RecompLauncher ([docs/achievements.md](docs/achievements.md)). Texts: `licenses/RecompAchievements-LICENSE.txt`, `cJSON-LICENSE.txt`, `rcheevos-LICENSE.txt`. |
| [AppImage runtime](https://github.com/AppImage/type2-runtime) (type2-runtime, release 20251108) | MIT; it links [musl](https://musl.libc.org/) (MIT), [libfuse](https://github.com/libfuse/libfuse) (LGPL-2.1), [squashfuse](https://github.com/vasi/squashfuse) (BSD-2-Clause), [zstd](https://github.com/facebook/zstd) (BSD-3-Clause) and [zlib](https://zlib.net/) (zlib) statically | Not in this repository. `tools/linux/appimage.sh` downloads it at a fixed SHA-256, with [appimagetool](https://github.com/AppImage/appimagetool) 1.9.1 (MIT, not shipped) | The start of `RE-Amped2-v<version>-Linux-x64.AppImage`, which unpacks or mounts the files after it; RecompLauncher unpacks the AppImage without running it. Text: `licenses/AppImage-runtime-LICENSE.txt` (links to each library's terms; the sources are on their pages). |
| [Capstone](https://www.capstone-engine.org/) | BSD-3-Clause | Downloaded from PyPI during an install, into a temporary folder that is removed afterwards | The recompiler's disassembler. Not redistributed. |
| [NumPy](https://numpy.org/), [Pillow](https://python-pillow.org/) | BSD-3-Clause, MIT-CMU | Same as Capstone | Used by the menu mod. Not redistributed. |

### Build tools the installer can install

The installer can install these only after the player agrees on the
installer's Location page. They come from their publishers through Windows'
package manager (winget), under the publishers' own terms:

| Tool | Licence |
|---|---|
| Visual Studio 2022 Build Tools (Microsoft) | https://visualstudio.microsoft.com/license-terms/ |
| Python 3.13 (Python Software Foundation) | https://docs.python.org/3/license.html |
| CMake (Kitware) | https://cmake.org/licensing/ |
| Microsoft Build of OpenJDK 21 (only for the menu mod) | https://openjdk.org/legal/gplv2+ce.html |

Set up from RecompLauncher, nothing is installed: when the player ticks the
launcher's build-tools option (which shows Microsoft's Build Tools licence),
the missing tools are downloaded from their publishers into the game's own
folder (`recompdata\tools`), unpacked, and used from there
(`installer/src/Toolchain.cs`, `tools/portable_tools.py`). RE-Amped2 does
not ship or redistribute them.

| Tool | Where it comes from | Licence |
|---|---|---|
| MSVC compiler and Windows SDK (Microsoft) | Microsoft's Visual Studio 2022 channel manifest, each file checked against its SHA-256 | Visual Studio Build Tools licence, https://visualstudio.microsoft.com/license-terms/ |
| Python 3.13.17 (Python Software Foundation) | python.org's NuGet package, fixed SHA-256 | https://docs.python.org/3/license.html |
| CMake 3.31.10 (Kitware) | Kitware's GitHub release, fixed SHA-256 | BSD-3-Clause, https://cmake.org/licensing/ |
| Ninja 1.12.1 | ninja-build's GitHub release, fixed SHA-256 | Apache-2.0 |
| Eclipse Temurin JRE 21.0.9 (only for the menu mod) | Adoptium's GitHub release, fixed SHA-256 | GPL-2.0 with Classpath Exception, https://openjdk.org/legal/gplv2+ce.html |

On Linux the same option (RecompLauncher's setup step,
`tools/linux/launcher-prepare.sh`) downloads, into `recompdata/tools`:

| Tool | Where it comes from | Licence |
|---|---|---|
| Python 3.13.16 | python-build-standalone's GitHub release, fixed SHA-256 | PSF licence (and its bundled libraries'), https://docs.python.org/3/license.html |
| zig 0.14.1 (the compiler: Clang/LLVM, with glibc and Linux headers) | ziglang.org, fixed SHA-256 | MIT (LLVM: Apache-2.0 with LLVM exception; glibc headers: LGPL-2.1) |
| CMake 3.31.10, Ninja 1.12.1 | their GitHub releases, fixed SHA-256 | BSD-3-Clause, Apache-2.0 |
| Eclipse Temurin JRE 21.0.9 | Adoptium's GitHub release, fixed SHA-256 | GPL-2.0 with Classpath Exception |
| RE-Amped2 Linux kit 1 | release `linux-kit-1` of the toolkit fork Nico-D-eu/xboxrecomp (`tools/linux/build-kit.sh`), fixed SHA-256 | see below |

The kit is built by this project from unmodified sources and so is
redistributed by it: SDL2 2.30.12 (zlib licence), libepoxy 1.5.10 (MIT),
OpenSSL 3.0.15's libcrypto (Apache-2.0) and pkgconf 2.3.0 (ISC). A game
built with it carries the three libraries in its `lib/` folder and their
licence texts in `licenses/`.

### What the Android app carries to build the game on the device

The app on the releases page holds a build kit (`tools/android/make_kit.sh`,
`docs/android.md`). It has nothing of the game in it. Its parts, all
unmodified, with their licence texts in the kit's `licenses/`:

| Part | Where it comes from | Licence |
|---|---|---|
| Clang and LLD 21.1.8 | built by this project from the LLVM project's source release, fixed SHA-256 | Apache-2.0 with LLVM exception |
| Python 3.14.11 for Android | python.org, fixed SHA-256 | PSF licence (and its bundled libraries') |
| Capstone 5.0.7 | built by this project from the PyPI source release, fixed SHA-256 | BSD-3-Clause |
| NumPy 2.6.0, official Android build (with OpenBLAS and LLVM's libc++) | PyPI, fixed SHA-256; without its tests and headers | BSD-3-Clause and others (`licenses/NumPy`) |
| Pillow 13.0.0 | built by this project from the PyPI source release, fixed SHA-256; images in memory and PNG only | MIT-CMU |
| unluac 2025-12-23 | SourceForge, fixed SHA-256, converted for Android with the SDK's d8 | MIT |
| Android's C headers, link stubs and compiler helper libraries | the Android NDK r27c | Apache-2.0, BSD and others (the NDK's `NOTICE`) |
| Recomp Achievements | see above | Recomp Achievements License 1.0 |

### HD movie tools the installer can download

When the player ticks "Convert the movies to HD" and agrees in the
installer's consent dialog, the installer downloads these two programs from
their publishers' GitHub releases, at fixed versions with fixed SHA-256
hashes (`installer/src/MovieTools.cs`), into the install folder's
`tools\bin`. RE-Amped2 does not ship or redistribute them. The installer
only fetches them for the player, who gets them under the publishers' own
terms. `tools/mods/movie_pack.py` then uses them on the player's PC to make
HD copies of the player's own movies in `mods\movie_pack`.

| Tool | Version | Licence |
|---|---|---|
| [FFmpeg](https://ffmpeg.org/), Windows build by [BtbN](https://github.com/BtbN/FFmpeg-Builds) | n9.0.2 LGPL shared build, autobuild-2026-10-31 | LGPL-2.1-or-later (https://ffmpeg.org/legal.html). Its `LICENSE.txt` is kept beside it. The build includes OpenH264 (BSD-2-Clause), which encodes the copies. Cisco's H.264 patent licence covers only Cisco's own OpenH264 binaries, not a build like this one. |
| [Real-ESRGAN](https://github.com/xinntao/Real-ESRGAN) ncnn-vulkan | v0.2.5.0 (20220424) | BSD-3-Clause (https://github.com/xinntao/Real-ESRGAN/blob/master/LICENSE), with [ncnn](https://github.com/Tencent/ncnn) (BSD-3-Clause) and Microsoft's OpenMP runtime `vcomp140.dll` |
