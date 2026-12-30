# RE-Amped2 on Android

How the app is put together, how the game gets into it, and how a release
works. For players, the README's "On Android" says what to do.

## Two ways in

The game's code is generated from the player's disc, so no finished app can
be published. What is published is an app that makes the game on the device:

| Part | What is in it | Who makes it |
|---|---|---|
| **The app** (`RE-Amped2-v<version>-android-arm64.apk`) | SDL, the app's own Java (`android/java`) and the build kit: a compiler, Python and this project's sources. Nothing of the game | the project, once a release |
| **The disc image** (`.iso`) | the game | the player, from their disc |
| or **a pack** (`RE-Amped2-android-pack.zip`, about 4 GB) | `libmain.so` built from the player's disc, `game/`, `mods/` | the player, on their PC |

The setup screen asks for the disc image. The same button takes a pack, which
is the way for a device too weak to compile, and the one that can bring the
HD movies.

The installer's Android option also makes `RE-Amped2.apk`, the same app with
`libmain.so` inside, signed with a key made on that PC. It is what "install it
on a phone connected over USB" puts on the phone. It takes packs too.

## Building on the device

`InstallService` (a foreground service, so it goes on in the background) does
it, and `SetupActivity` shows how far it is:

1. `DiscImage` reads the image's file system (XDVDFS; full dumps and trimmed
   images), checks that it is the retail Amped 2, and `GameBuilder` copies the
   files to `game/`. `default.xbe` goes last.
2. `GameBuilder` unpacks `assets/kit.zip` into the app's own storage and runs
   `tools/android/build_game.py` on `default.xbe`: the toolkit's Python tools
   write the C code, Clang compiles it with the project's sources, and LLD
   links it with the toolkit's libraries, which the kit has compiled already.
3. `tools/android/make_mods.py` runs the scripts of `tools/mods` in the PC
   installer's order: menus, developer challenges, mountains, sharp fonts and
   the look. They go to `mods/` beside `game/`; other packs there stay. What
   fails is left out and told, since the game runs without it. JSON files in
   `my-mountains/` are built too.
4. `libmain.so` goes to `files/pack/`, where a pack's goes, and the build
   folder is deleted. `files/pack/built` says which kit made it.

On a Galaxy S25 (2026-12-30) the C code takes 163 s and the compiler 48 s with
8 files at a time, and the menus and extras about 100 s; the battery went from
34 to 42 degrees. In the background Android gives it the slow cores, and it
takes about twice as long.

A build that is stopped or cut off goes on where it was. `build.log` in
`Android/data/org.reamped2.app/files` has the last build's log. After an
update of the app (`built` differs from the kit's version) the setup screen
offers to build again from the files in `game/`; the disc image isn't needed.

Android lets an app start only programs that came in its APK as
`lib/<abi>/lib*.so`, so the compiler is `libllvm.so` (Clang and LLD in one
program: `libllvm.so clang ...`, `libllvm.so ld.lld ...`) and Python is
`libpyrun.so`. Everything they load may be anywhere in the app's storage.
Python on Android has no process pools; the toolkit forks instead
(`tools/recomp/local_regs.py`). unluac, a Java program, is in the kit as a dex
that `/system/bin/app_process` runs; in an app Android refuses a dex the app
could write to, so it is made read-only.

`tools/android/make_kit.sh` makes the kit, on Linux or WSL:

    tools/android/make_kit.sh ../xboxrecomp $SDL2_PREFIX ~/a2kit kit-out

It builds LLVM, Capstone and Pillow from source and takes python.org's and
NumPy's Android builds, all pinned by hash. The first run takes most of an hour, later ones a few
minutes. The compiler's flags come out of the CMake build (`build.json`), so
there is no second list of them. No game files are needed, and none go in.

To try the script without the app: push the kit, `libpyrun.so`,
`libpython3.14.so`, `libllvm.so` and a `default.xbe` to `/data/local/tmp` and
run it from `adb shell` (its first lines say how).

## The pack

`tools/android/make_pack.py` writes it: `pack.json` first (kind, format, the
number of files and bytes that follow), then `lib/arm64-v8a/libmain.so`,
`game/...` and `mods/...`. Saves (`UDATA`, `TDATA`, `CACHE`) are never packed.
Without `--game` it is a pack with only the code, 30 MB, for an update.

`PackImporter.java` reads it as a stream from Android's file picker, so a 4 GB
file is not copied twice. Every file is written beside its place and renamed;
the library goes in last, once the counts in `pack.json` match, so a pack that
was cut off leaves the version before it working. Names outside `game/` and
`mods/`, `..`, and the save folders are refused.

- Code: the app's private storage (`files/pack/libmain.so`), read-only. No
  other app can write there. `GameActivity` hands SDL that path.
- Data: `Android/data/org.reamped2.app/files`, where it always was.

A pack is a program: players should only open one they built.

`adb push RE-Amped2-android-pack.zip /sdcard/Android/data/org.reamped2.app/files/`
works as well, and so does an `.iso`: the setup screen offers what it finds
there. That is the way for TV boxes without a file picker.

## RecompLauncher

The launcher (its docs/DEVELOPERS.md and docs/ANDROID.md, read 2026-12-22)
installs an `.apk` from the game's GitHub release, keeps it up to date and
starts it. What it needs from us:

- **An asset named with `android` and the CPU**, directly on the release:
  `RE-Amped2-v0.7.0-android-arm64.apk`.
- **One package name** (`org.reamped2.app`) **and one signing key, for ever.**
  Android refuses an update signed with another key, and the way out, an
  uninstall, deletes the saves.
- **A `versionCode` that goes up** with every release
  (`android/AndroidManifest.xml`).
- **A launcher activity**, and `touchscreen` and `leanback` not required, for
  TV boxes and handhelds: in the manifest.
- **The game's files through Android's file picker**, which its "Easy Setup"
  works with: the setup screen uses `ACTION_OPEN_DOCUMENT`.

What it passes to the app when it starts it goes on to the game's activity.

**Save Door** (cloud saves for a game whose saves are in a private folder):
one Java file of theirs, `RecompSaveDoor.java`, copied unchanged. It is not in
this repository: it has no licence of its own, and theirs is GPL-3.0 where
this project is MIT. `SAVE_DOOR=/path/RecompSaveDoor.java` makes
`android/build_apk.sh` build it in and add its manifest entry
(`android/save_door.py`). Ask its author about the licence before a release
has it.

## Releasing the app

Once, make the key, and keep it and its password somewhere safe and backed
up. It is never committed:

    keytool -genkeypair -keystore re-amped2-release.keystore -alias re-amped2 \
        -keyalg RSA -keysize 4096 -validity 20000 -dname "CN=RE-Amped2"

For every release, on Linux or WSL, raise `versionCode` and `versionName`,
then:

    tools/android/make_kit.sh ../xboxrecomp $SDL2_PREFIX ~/a2kit kit-out
    RE_AMPED2_KEYSTORE=~/keys/re-amped2-release.keystore \
    android/build_apk.sh --shell --kit kit-out build-shell $SDL2_SOURCE $SDL2_PREFIX \
        RE-Amped2-v0.7.0-android-arm64.apk

`--shell` stops if anything but the app's own files, `libSDL2.so` and the kit
is in the APK, or if the kit holds a file of the game or C code made from it,
so nothing of the game can slip into a release. Every release needs a new app,
with a kit made from that release's sources: that is how players get the
update.

To try an app beside the real one, give it another name:
`TEST_PACKAGE=org.reamped2.app.test android/build_apk.sh ...`.

## On-screen controls

The toolkit draws and reads them (`src/input/touch_input.c`,
`nv2a_gl.c`); the game says when A, B, X and Y are the right stick
(`amped2_rider_in_air` in `src/recomp_manual.c`). Settings: `TouchControls`,
`TouchSize`, `TouchOpacity` under `[Input]`. Tests without a phone:
`tests/input_touch` in the toolkit, and on Linux
`RECOMP_GL_ONE_WINDOW=1 RECOMP_TOUCH=on` with `RECOMP_TOUCH_SCRIPT`.
