# RE-Amped2 on Android

How the app is put together, how the game gets into it, and how a release
works. For players, the README's "On Android" says what to do.

## Two parts

The game's code is generated from the player's disc, so no finished app can
be published. What can be published is everything around it:

| Part | What is in it | Who makes it |
|---|---|---|
| **The app** (`RE-Amped2-v<version>-android-arm64.apk`, about 2 MB) | SDL and the app's own Java (`android/java`): the setup screen, the pack importer, the activity that runs the game | the project, once a release |
| **The pack** (`RE-Amped2-android-pack.zip`, about 4 GB) | `libmain.so` built from the player's disc, `game/`, `mods/` | the player, on their PC |

The installer's Android option also makes `RE-Amped2.apk`, the same app with
`libmain.so` inside, signed with a key made on that PC. It is what "install it
on a phone connected over USB" puts on the phone. It takes packs too.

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

A pack is a program: the setup screen tells the player to open only one they
built.

`adb push RE-Amped2-android-pack.zip /sdcard/Android/data/org.reamped2.app/files/`
works as well: the setup screen offers a pack it finds there.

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

    RE_AMPED2_KEYSTORE=~/keys/re-amped2-release.keystore \
    android/build_apk.sh --shell build-shell $SDL2_SOURCE $SDL2_PREFIX \
        RE-Amped2-v0.7.0-android-arm64.apk

`--shell` stops if anything but the app's own files and `libSDL2.so` is in the
APK, so nothing of the game can slip into a release. The app only changes when
`android/` or SDL does: a player updates the game with a new pack.

## On-screen controls

The toolkit draws and reads them (`src/input/touch_input.c`,
`nv2a_gl.c`); the game says when A, B, X and Y are the right stick
(`amped2_rider_in_air` in `src/recomp_manual.c`). Settings: `TouchControls`,
`TouchSize`, `TouchOpacity` under `[Input]`. Tests without a phone:
`tests/input_touch` in the toolkit, and on Linux
`RECOMP_GL_ONE_WINDOW=1 RECOMP_TOUCH=on` with `RECOMP_TOUCH_SCRIPT`.
