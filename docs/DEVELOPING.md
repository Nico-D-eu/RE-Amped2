# RE-Amped2: developer guide

How the recompilation is built, how the pipeline and the installer work, and
the bring-up notes: what was found, at which address, and how it was fixed.
For playing, see the [README](../README.md). For the rules on contributing,
see [CONTRIBUTING.md](../CONTRIBUTING.md) and [AGENTS.md](../AGENTS.md).

## Layout

```
recompilation/
├── xboxrecomp/            toolkit (libraries + Python pipeline), sibling of this dir
├── Ghidra/                Ghidra 12.0.3 (+ ghidra-xbe in the user profile), for naming
├── xdvdfs.exe             disc extractor
└── amped2/                ← this project
    ├── CMakeLists.txt     builds RE-Amped2.exe, add_subdirectory(../xboxrecomp)
    ├── tools/regen.ps1    runs the whole pipeline and regenerates src/recomp/gen
    ├── src/
    │   ├── main.c         host entry: loads the XBE, boots kernel/memory, calls the guest
    │   ├── recomp_manual.c hand-written overrides + ICALL diagnostics
    │   └── recomp/gen/    generated C (git-ignored)
    └── game/              extracted disc (git-ignored)
```

## Title facts

From `py -3 -m tools.xbe_parser` (full output in `game/default_analysis.json`):

| | |
|---|---|
| Release | **USA** (since 2026-10-07); Europe, Australia (En, Fr, De) also works |
| Title ID | `0x4D530041` — retail, DVD_X2 |
| Built | 2003-10-03, XDK **1.0.5558** — internal codename *Yeti* (`c:\depot\yeti\...\YetiGame\Default.exe`) |
| Image | base `0x00010000`, size `0x003E9520` |
| Entry point | **`0x00254899`** |
| Kernel thunks | `0x00336DE0`, 158 kernel imports |
| `.text` | `0x00011000`, 2.49 MB |
| XDK code sections | DSOUND, XONLINE, XNET, XMV, WMADEC, XACTENG, XGRPH, D3D, XPP, DOLBY, XON_RD |
| Libraries | XAPILIB, LIBCMT, DSOUND, XONLINES, XVOICE, XMV, D3D8LTCG, XGRAPHCL, XACTENLT |

**Either disc works.** The USA and PAL XBEs are the same build: same entry
point, layout, imports and code, apart from one byte (at `0x0025543A`),
and all 720 data files are identical. The certificates differ (region
`0x1` vs `0x4`, ratings, keys). The port runs from extracted files and has
no disc drive, so XAPI's start-up drive check `sub_00255202` is answered
directly in `recomp_manual.c`. That way `game/` can hold either disc and
`regen.ps1` works from either `default.xbe`. The exe prints which one it
loaded (`XBE region: ...`).

Other executables on the disc (`Boom.xbe`, `cdx.xbe`, `update.xbe`,
`dashupdate.xbe`) are not part of the port; only `default.xbe` is recompiled.

Things worth knowing going in:

- **Custom engine, not RenderWare.** `func_id` finds no RW modules, so the
  RenderWare-specific tooling does not apply.
- **D3D8LTCG.** The D3D library is link-time-code-generated, so its functions do
  not have the standard XDK shapes. See
  `xboxrecomp/docs/technical/d3d8ltcg-device-context.md`.
- **Xbox Live and networking** (XONLINE, XNET, XVOICE) are linked in. Expect to
  stub or force-return the online paths during bring-up.
- **XACT audio engine and WMA decoder** (XACTENG, WMADEC) are present alongside
  DSOUND. Audio is likely a later-stage problem.
- **XMV video** is used for FMVs (`Movies/`); see `tools.xmv`.

## Pipeline status

| Step | Tool | Result |
|---|---|---|
| 1 Extract | `xdvdfs unpack` | 719 files, 4.25 GB → `game/` |
| 2 Parse | `tools.xbe_parser` | `game/default_analysis.json` |
| 3 Disassemble | `tools.disasm` (all code sections) + `config/seed_functions.json` | 14,715 functions |
| 4 Identify | `tools.func_id` | 17,843 classified; 11 CRT, 0 RW, 7,407 unknown |
| 4.5 ABI | `tools.abi_analysis` | 14,714 entries, 2,590 thiscall |
| 4.6 Names | Ghidra headless + `merge_names.py` | 190 FidDb CRT/XDK names, all on function starts |
| 5 Recompile | `tools.recomp --split 250 --exclude-manual` | 14,714 generated + 1 hand-written, 0 failed; 2.06M lines in 59 chunks (~78 MB); 109 unresolved call targets stubbed |
| — Health | `tools/doctor.py` | 348 unimplemented instructions (`outsb`, `das`, `popal`, `bound`, `arpl`…), mostly data decoded as code; each is a `RECOMP_UNIMPL` no-op that logs if reached |
| 6 Project | template customised | entry point + paths set in `main.c` |
| 7 Build | CMake + MSVC 19.51 (VS 2026) | builds `RE-Amped2.exe` + `.pdb`, 0 errors, ~20 min full rebuild |

## Regenerating

From PowerShell in this directory:

```powershell
.\tools\regen.ps1                 # steps 2-5, reusing the cached Ghidra export
.\tools\regen.ps1 -Ghidra         # also re-run the headless Ghidra analysis
.\tools\regen.ps1 -SkipAnalysis   # only re-run the recompiler
.\tools\regen.ps1 -SkipAnalysis -RecompArgs '--force-return','0x00123456=0'
```

The disassembler rewrites `functions.json` from scratch each time, which drops
the Ghidra names; the script re-applies them after step 3 for that reason.

Both regen scripts pass `--local-registers`, which keeps the guest's registers
in C locals. For code that reads like the disassembly, to debug one function
say, add `-RecompArgs '--no-local-registers'`. After a change to what the
lifter writes, compare the old and the new code with the toolkit's
`tools.conformance.gen_diff`, with gcc **and** MSVC: they find different bugs.

## Building

Requires Visual Studio with the **Desktop development with C++** workload (MSVC
x64 + Windows SDK) and CMake 3.20+.

```powershell
cmake -S . -B build -G "Visual Studio 18 2026" -A x64
cmake --build build --config Release --parallel
.\build\Release\RE-Amped2.exe 2> stderr.txt   # run from this directory
```

Release builds carry a `.pdb` (`/Zi /DEBUG`), which the crash handler needs to
name the faulting guest function. The generated chunks compile 4 at a time
(`/MP4`); raise it with `-DAMPED2_MP_JOBS=8` if you have memory to spare. Peak
use at 4 stayed under ~1 GB of the 16 GB machine this was built on.

The `.exe` finds `game\default.xbe` itself. It tries the working directory
first, then the `.exe`'s folder and its parents, so a double-click in
`build\Release` finds `amped2\game`. It is a GUI-subsystem app, so a
double-click shows no log. Run it from a terminal with `2> stderr.txt` to
capture the boot trace. It will crash on first run. That is expected; see
`xboxrecomp/docs/GETTING_STARTED.md` step 8 and
`xboxrecomp/docs/pipeline/06-debugging.md`.

The first log line names the build: `[BOOT] RE-Amped2 build amped2=<commit>
xboxrecomp=<commit>`, with `+modified` for a tree that had uncommitted changes.
F3 shows it too. `cmake/version.cmake` writes it on every build
(`build\amped2_version.c`). A player's install has no `.git`, so there it
comes from the installer's `manifest.txt`.

## Testing

**The rule:** a test run never changes the player's saves, caches or
settings. It also never starts while the player's game is running, unless
they say so. Their game is usually the installed copy (for example
`C:\Games\RE-Amped2`), with its own `game\UDATA`. The dev tree's runs used to
share `%LOCALAPPDATA%\xboxrecomp`, the console storage, with it.

**Isolated runs.** `tools\diag.ps1` isolates every run, through
`tools\testenv.ps1`. Everything the game writes goes under `test\`
(git-ignored):

| Switch | Isolated value | Holds |
|---|---|---|
| `RECOMP_HDD_DIR` (toolkit) | `test\runs\<name>\hdd` | E:, which holds UDATA and TDATA. By default a copy of the dev tree's `game\UDATA`/`TDATA`; empty with `-FreshSave`; `test\fixtures\<name>` with `-Fixture <name>` |
| `RECOMP_SAVE_DIR` (toolkit) | `test\storage` | partition images and the cache partitions, shared by test runs |
| `AMPED2_INI` | `test\amped2.ini` | test settings: the defaults unless edited |
| `RECOMP_SHADER_CACHE` (toolkit) | `test\shader_cache` | seeded from `shader_cache\` |
| `AMPED2_COVERAGE_FILE` | `test\amped2-coverage.txt` | what test runs reached |
| `AMPED2_CRASH_DIR` | `test\runs\<name>\crash` | crash reports |

- The player's folders are only ever read.
- `-Shared` runs on the dev tree's own saves and settings, as runs did
  before.
- A run refuses to start while any RE-Amped2 is running; `-AllowParallel`
  overrides that. Next to another instance, a run gets its own storage
  (`test\runs\<name>\storage`), because the game writes its cache partitions
  with exclusive opens.
- Disc files are read from `game\` like any run. The toolkit opens every
  disc file read-only: the game opens `shaders\shaders.res` for read and
  write with no sharing, which a DVD makes harmless and a writable host
  copy does not. It also opens read-only files with read sharing
  (`kernel_file.c`), so two instances can read the same files.
- `mods\` is read as is. If a loose entry changed, `mods\cache\loose` is
  rebuilt at start-up.

**Coverage** (`src/coverage.c`). Some of the generated code is a guess:
- an **unresolved-call stub** is a target the disassembler missed;
- a **flags fallback** is a condition the lifter could not trace;
- **unimpl** is an untranslated instruction;
- **icall-unresolved** and **icall-not-code** are indirect calls into
  nothing.

Each run reports the ones it reaches:
- a `[REACHED] <kind> 0x<address>` line in the log, once per address;
- a `[COVERAGE]` summary when things go quiet and at exit;
- a line in `amped2-coverage.txt` in the game root (`AMPED2_COVERAGE_FILE`;
  `0` turns the file off).

The file is read back at start-up and only added to. So a player's long
sessions build up one list across runs, with the date and build that
first reached each entry. Lines are queued and written once a minute, and
when the game quits or crashes.

The generated sites report themselves through `RECOMP_REACHED`
(`recomp_types.h`), which CMake turns on with `RECOMP_COVERAGE`. Each site
calls once; after that it costs a byte test. What to do with an entry:
- a reached **stub**: the function the disassembler missed goes into
  `config\seed_functions.json`;
- a reached **flags fallback**: needs the lifter to trace that condition;
- **icall-unresolved**: a missing function, seeded through
  `tools.seed_from_log`.

**Crash reports.** An exception nothing handles writes `crash\<date-time>\`
in the game root (`AMPED2_CRASH_DIR` moves it). It holds:
- `RE-Amped2.dmp`, a minidump. Open it in Visual Studio with the `.pdb` of
  the same build;
- `crash.txt`, with the build, the exception, the guest registers and the
  guest call chain;
- `amped2.log`, the run's log up to the crash.

A double-clicked game also shows a dialog saying where the report is.
`AMPED2_TEST_CRASH=1` faults on purpose just before the game starts, to
check the whole path.

**The regression suite** (`tools\suite.ps1`). One command that says
whether anything regressed:

```powershell
.\tools\suite.ps1 -Quick                 # boot and ml1, about 4 minutes
.\tools\suite.ps1                        # every case but the soak
.\tools\suite.ps1 -Cases ml1 -Repeat 3   # one case, three times
.\tools\suite.ps1 -Soak                  # everything, the 60-minute soak too
.\tools\suite.ps1 -Cases ml1 -ExeName RE-Amped2.base.exe   # another build
.\tools\suite.ps1 -Cases ml1 -Env @{ RECOMP_GPU_NODEPTH = '1' }   # inject a fault
```

The cases are in `tools\suite\cases.json`. Each one is an isolated
`diag.ps1` run with a scripted pad, a time limit and checks:

| Case | What it does | Time |
|---|---|---|
| `boot` (quick) | Fresh console: title, Choose a Look, Enter Name, Done, the main menu | 50 s |
| `ml1` (quick) | A new career into ML1, then riding: weaving and jumping | 200 s |
| `reload3` | ML1, then three times Pause → Leave Mountain and back onto the mountain | 250 s |
| `movie` | No input: the boot movies to the end, then the title. Intro.xmv is 60.9 s | 240 s |
| `texpack` | ML1 with `mods\texture_pack`: textures replaced, few misses (skipped without a pack) | 120 s |
| `fonts` | The main menu with `mods\packs\fonts` (`tools/mods/font_pack.py`): at least 3 font atlases replaced (skipped without the pack) | 50 s |
| `mods` | Loose entries merged at start-up (skipped without `mods\loose`) | 45 s |
| `soak` | 60 min in ML1 (the old Start+A pulse walk; only with `-Soak`) | 62 min |

The pad scripts are `tools\suite\pads\*.pad`, written by
`tools\suite\pads\make_pads.py`, which also documents the menu path. The
toolkit's script parser takes no comments and at most 256 steps. A case
names one as `"RECOMP_PAD_SCRIPT": "@pads\\ml1.pad"`.
`tools\suite\analyze.py` makes the checks on what the run left:

| Check | From |
|---|---|
| No crash, watchdog, reboot into `Boom.xbe`, out-of-memory handler, bug check, or music replaying stale data | the log |
| Markers in order (the files a screen loads, the save a step writes) | `[PATH]` lines |
| Idle voices linked stay 0 | `[HEALTH]` |
| Frame rate over a window from a marker on, and the slowest 10 s | `[GPU] frames` |
| Pacing resyncs (frames 33 ms or more late) in that window, in all and in bursts (resyncs under 2 s apart); ML1 allows one burst, as about one run in three meets a 1-1.5 s slow spell in any build (on the maintainer's laptop: something outside the game, every ~607 s of wall-clock time, 2026-12-05; `RECOMP_PACE_SNAPSHOT=1` dumps every thread when a frame comes late) | `[PACE]` (`RECOMP_PACE_TRACE`, always on in the suite) |
| Private memory flat (±5 %) over the window | `diag.ps1 -Samples` |
| Nothing reached beyond the coverage baseline | `[REACHED]` |
| Shots not black, and close to the golden | `RECOMP_GPU_SHOT_PRESENT` |

The log has no timestamps. `diag.ps1 -Samples` records the log's size and
the process memory once a second, which dates every line to within a
second.

A pass writes `diag\suite-<date-time>\`: each case's log, samples, shots
and result JSON, plus `report.md`. The goldens and the coverage baseline
come from the game, so they stay local in `test\suite\` (git-ignored).
`-UpdateGoldens` and `-UpdateBaseline` take them from the current pass;
only do that on a build you trust. The screenshot compare is coarse on
purpose: a 32×18 grid of mean colours, since the front end animates and
shots are taken by wall-clock time.

Cases that need something this tree may not have (`requires`, e.g.
`mods\texture_pack`) are skipped and listed as such. The suite refuses to
start while any RE-Amped2 is running, like every test run.

## Installer (for players)

`installer\build.ps1` makes `installer\dist\RE-Amped2-Setup.exe`, a single-file
wizard that does all of the above on a player's PC: they pick their disc
image and a folder, it installs any missing build tools with winget,
extracts the disc, runs `regen.ps1` and the build, adds the menu mod, and
installs `RE-Amped2.exe` with a desktop shortcut. It carries no game data. See
`installer\README.md`.

## Branding

Players see the port as **RE-Amped2**: `RE-Amped2.exe`, `RE-Amped2-Setup.exe`,
the window title, the shortcut and new menu text ("Close RE-Amped2."). "Amped 2"
means the original game only. Internal names stay as they are: the `amped2/`
folder, `amped2.ini`, `AMPED2_*` variables, CMake and tool names.

- **Icon:** `branding/RE-Amped2.ico` (16-256 px, from the RE-Amped2 badge). It is
  `RE-Amped2.exe`'s icon resource (`src/RE-Amped2.rc`), which xboxrecomp's
  game and video windows load for their title bar and taskbar button. It is
  also the installer's icon, its window's, and the installed `RE-Amped2.ico`
  the desktop shortcut uses.
- **In-game art** comes through the texture pack. `tools/branding/build.py`
  writes these into `mods/textures/edit/` under the original names, and
  `tex-pack` packs them:
  - the title logo (`ampedLogo`), the small sponsor-style logo (`Logo_Amped2`)
    and the course banner (`Banneramped2`), all with the RE-Amped2 wordmark;
  - the four boot splashes (`splash_eng/fre/ger/jan`). The game draws these
    4:3 with side bars, so they are laid out at 4:3;
  - the loading screen before a level. `Loading_Background` (stretched to
    16:9) gets the splash art, and the controller pictures are blanked
    (`LoadingScreen2`, `Loading_Controller`, `Loading_Controls`). The menu mod
    blanks their labels (edit 7), so only the game's "LOADING ..." shows;
  - `RegisteredTradeMark` is blanked, because the title placed its "®" for the
    old logo.
- **For players:** `branding/pack/` (tracked, 15 MB) holds the same art as
  `<key>.dds` and `tails.txt`. It contains only textures made from the
  RE-Amped2 art. The course banner in it is drawn from scratch, since the
  local one is Microsoft's texture with its logo painted out, and the sharp
  fonts stay local because they are upscaled from the game's own. The
  installer puts the pack in `mods\packs\re-amped2` and lists it in
  `mods.json` (the "RE-Amped2 look" checkbox). Without `mods\texture_pack`,
  `main.c` sets `RECOMP_TEXTURE_PACK_SYNC=1`: with only small packs, loading
  in place costs nothing, and the boot splash, drawn for one frame, then
  shows too. `build.py` also makes the installer's header and badge
  (`installer/assets/`). After changing the art, rebuild and commit
  `branding/pack/` and `installer/assets/`.
- **Masters** are local and git-ignored, in `branding/drafts/`: the project's art, composed with AI image tools from screenshots of the game (see `NOTICE.md`).
  These are `reamped2_wordmark_full.png` and `..._noglow_full.png` (the logo,
  transparent) and `work/` (4x upscales of the banner and badge, and the course
  banner with its old logo painted out). `tools/branding/unblack.py` turns a
  logo rendered on black into a transparent master. After editing a master:
  `py -3.10 tools/branding/build.py`, then
  `py -3.10 tools/assets/amped_assets.py tex-pack`.
- **Fonts:** the six font atlases (the menu and HUD fonts, built at run time,
  plus `Media/font.xpr` and `XprMedia/Font.xpr`) are in the texture pack. `tex-upscale` upscales
  their alpha, which holds the glyphs, with the AI model and tightens the edges.
  Text is sharp at any `RenderScale`.
- **Sharp fonts for players (2026-11-05):** `tools/mods/font_pack.py` makes
  them on the player's PC, without AI and without game pixels in any
  download. It reads every font atlas from the player's own game folder (the
  eight GUI fonts in `GuiPackages/*.ruirr` `Fonts/*.xpr`, DXT3, plus the two
  XDK fonts), scales them 4x (Lanczos, then a smoothstep about the glyph
  outline in the alpha, which holds the glyphs) and writes uncompressed
  32-bit DDS with mips under the original keys, about 80 MB in 7 s. Both
  installers run it as part of the RE-Amped2 look into `mods/packs/fonts`,
  listed after `re-amped2` in `mods.json`; it needs only the NumPy and
  Pillow the menu mod already downloads.
- **Text proportions:** in the 16:9 mode the game stretches its 4:3 2D layer
  1.33x wide. `TextAspect=1` (default) draws text at its own proportions (see
  Bring-up notes, "Text aspect in 16:9"), menu titles included (they are
  text). Backgrounds, frames and bars stay stretched to fill the screen.
- **Not covered by textures:** with the big local pack, the boot splash is
  presented once, before the background loader has it. It shows with
  `RECOMP_TEXTURE_PACK_SYNC=1` (automatic without `mods\texture_pack`).
  The intro video `Movies\Intro.xmv` has the old logo baked in.

## Settings (`amped2.ini`)

The game reads `amped2.ini` from the folder of the `.exe` (`build\Release`).
It writes the file with every setting commented out the first time it starts
without one. Remove the `;` in front of a line to use it, then restart. An
environment variable that is already set wins over the file.

| Section | Setting | Values | Switch |
|---|---|---|---|
| `[Display]` | `WindowSize` | `1280x960`, `1920x1080`, … (client area) | `RECOMP_WINDOW_SIZE` |
| | `WindowMode` | `windowed`, `borderless` (F11 / Alt+Enter toggles) | `RECOMP_WINDOW_MODE` |
| | `RenderScale` | `1`–`8` (fractions such as `1.5` too), or `720p` (1), `1080p` (1.5), `1440p` (2), `4k` (3) at 1280x720 | `RECOMP_GPU_SCALE` |
| | `VideoModes` | comma list of `480p`, `720p`, `1080i`, `widescreen`, or `none` | `RECOMP_VIDEO_MODES` |
| | `Anisotropic` | `1` (off) to `16` (default) | `RECOMP_GPU_ANISO` |
| | `FXAA` | `1` on, `0` off (default); most useful at `RenderScale=1` | `RECOMP_GPU_FXAA` |
| | `Upscale` | `bilinear` (default), `FSR` (FSR 1 EASU when the window is larger than the render; D3D11 only) | `RECOMP_GPU_UPSCALE` |
| | `Sharpen` | `0`–`1` (FSR 1 RCAS at window size; `0.8` with `FSR` unless set; D3D11 only) | `RECOMP_GPU_SHARPEN` |
| | `TextAspect` | `1` (default) draws menu/HUD text at its own proportions in 16:9, `0` leaves it stretched | `AMPED2_TEXT_ASPECT` |
| `[Input]` | `KeyboardPreset` | `default`, `wasd` | `RECOMP_KEYMAP_PRESET` |
| | `KeyMap` | `A=SPACE\|Z,START=RETURN\|ESCAPE,…` | `RECOMP_KEYMAP` |
| | `DeadZone` | `0`–`0.9` (stick dead zone for a controller) | `RECOMP_PAD_DEADZONE` |
| | `Rumble` | `1`, `0` | `RECOMP_RUMBLE` |
| `[Audio]` | `Volume` | `0`–`100` | `RECOMP_AUDIO_VOLUME` |
| `[Game]` | `PlayMovies` | `1` (default), `0` skips the intro movies | `AMPED2_PLAY_MOVIES` |
| | `Mods` | `1` (default), `0` plays the original data | `AMPED2_MODS` |
| | `ModPacks` | `1` (default), `0` leaves out the `mods.json` packs and `mods\loose` | `AMPED2_MOD_PACKS` |
| | `TexturePack` | `1` (default; uses `mods\texture_pack\` if present), `0` off | `RECOMP_TEXTURE_PACK` |
| | `MoviePack` | `1` (default; uses `mods\movie_pack\` if present), `0` off | `AMPED2_MOVIE_PACK` |
| `[Advanced]` | any `RECOMP_…=value` | passed through as written | |

**Mods.** The runtime reads `mods\build\game\` over `game\`
(`RECOMP_OVERLAY_DIR`), so modded archives never touch your game files.
They are built from your own data by recipe scripts in `tools/mods/`, since
no game data is committed. The menu mod (`python tools/mods/menus.py`)
removes "Multiplayer" from the main menu, adds QUIT GAME at the end, and
puts WINDOW and RESOLUTION into Options -> Game Options (they read and
write `amped2.ini`; Window applies at once, Resolution after a restart;
Resolution shows 720p / 1080p / 1440p / 4K, written as RenderScale by
name: 1, 1.5, 2 and 3 times the game's 1280x720 mode). OPTIONS is renamed OPTIONS AND MODS; its list loses XBOX
LIVE OPTIONS and CREDITS and gains MODS AND GRAPHICS, the Xbox Live
options screen rewritten with six rows: MODS (OFF / MOD PACKS / HD
TEXTURES / ALL, written to `[Game] ModPacks` and `TexturePack`, used from
the next start; two OFF / ON rows until 2026-12-05), SCREEN SHAPE (16:9 /
21:9 / 32:9 / WINDOW, `[Display] AspectRatio`, next start), UPSCALING (STANDARD / FSR) and SHARPENING (OFF / LOW / MEDIUM /
HIGH = 0 / 0.4 / 0.8 / 1), written to `[Display] Upscale` and `Sharpen` and
applied at once through the toolkit's `xbox_GpuSetPost`, SNOWMEN AND GAPS
(`[Game] MarkerDistance`, at once) and FRAME RATE (60 / DISPLAY / 120 / 144
/ UNLIMITED, `[Display] FrameRate`, after a restart: the toolkit's pacers
read it once). Wrappers of `0x001ED950` and `0x001EDF30`. Rows 2-5's value
lists are new controls 4 to 7, bound in `.sceneData` to the free item slots
3 to 6. Both screens now fill their six rows on screen; a seventh would
scroll, and the value boxes stay with their slots. It also blanks the level loading screen's controller labels,
whose pictures the texture pack replaces with the RE-Amped2 art. The pause
menu's Options loses XBOX LIVE OPTIONS, and the button legends ("A=Select
B=Back", "X=Xbox Live"; the button icons are glyphs in those strings) lose
their navigation, Xbox Live and Xbox demos items in every language; items for
other actions (Delete, page turns, skill points, Save replay) stay. `ModPacks=0` leaves out the packs in `mods.json` and the
loose entries but keeps `mods\build\game`, so the Mods screen stays. It
decompiles the original scene, edits it, writes plain Lua source into
`mods\overrides\` (the game's Lua loads source as well as bytecode) and
repacks with the asset toolkit. QUIT runs a new `Quit` action
(`tools/assets/rui_actions.py` edits the GUI `.actions` format), which
calls `QuitGame()`, a shell command `recomp_manual.c` registers. That
command closes the window. New labels go into the game's string table
(`tools/assets/string_table.py`). `Mods=0` turns all of it off. The recipe
needs the toolkit's Python packages: `py -3.10 tools/mods/menus.py` here.

**Developer challenges (in progress, PLAN Phase 25).** `python
tools/mods/dev_challenge.py list` shows the replays saved with the game's
Save Replay (each is its own save in `UDATA\4d530041\<id>\`, in the Pro
replay format, with the rider's look); `add --save <id>` turns one into a
Pro challenge in `mods\packs\dev-challenges` (loose entries: the
recording, the look, and the level's challenge and drop-point scripts from
`mods\source`). For now it stands in for one of the level's Pro
challenges, so try it on a copy of the saves. `build` also lists the
challenges under Career > DEVELOPER CHALLENGES (Base.rui
`Scenes/PlayerFeedback.*`, see "GUI screens are registered natively").

**Mod packs.** `mods\mods.json` lists the packs to use, highest priority
first: `{ "packs": ["hd-snow", "menus"] }`. A pack is a folder
`mods\packs\<name>\` with `game\` (files that stand in for the same paths in
`game\`, e.g. repacked archives) and/or `textures\` (`<key>.dds` replacements
from `tex-pack`). The tools' own output folders, `mods\build\game\` and
`mods\texture_pack\`, always come last.

**Loose archive entries.** One file in place of one entry of an archive,
without a repack: put it in `mods\loose\` (or a pack's `loose\`) under a
folder named like the archive, e.g.
`mods\loose\GuiPackages\Base.rui\StringTables\eng\StringTable.dat` or
`mods\loose\Gui\Textures\Textures.gfx\Controller_all.xpr`. New names are
added to the archive. At start-up `src/mod_loose.c` merges them into
`mods\cache\loose\` over whichever archive the game would otherwise read,
and reuses that until a source file changes; the log says
`[MODS] loose: ...`. Loose entries win over a repacked archive of the same
name. Entry paths are as `tools/assets` `unpack` lists them. The same on
Linux (with `/`); folder names there may differ in case from the disc's.

**Script mods.** The game's scripts are compiled Lua, but it compiles plain
source just as well, so a decompiled and edited script (`tools/assets`
`decompile` writes them to `mods\source\`) works as a loose entry under its
original name, e.g. `mods\loose\GameInfo\GameInfo.res\TrickInfo.lua`. This
holds for the gameplay scripts as well as the menus. The game copies some
archives to its cache partition and reads them from there; it copies them
again when they change, so edits are picked up on the next start. The
scripts' Lua has no `error` (and no standard library to speak of); a script
error is logged as `[LUA] ...` with the file and line.

`RenderScale` renders the game's surfaces at that multiple: 1280×720 with
the default `VideoModes`, so 3 renders at 3840×2160 (640×480 with
`VideoModes=none`, so 3 is 1920×1440). Fractional scales work since
2026-12-05 (the toolkit rounds every size and rectangle through `gpu_px`):
1.5 is 1920×1080, and `RenderScale=1080p` resolves to it. Before that the
names never worked: they start with a digit, so the ini reader passed them
on as numbers (`atoi("1080p")`), and the toolkit drew at its 8x cap. The result is scaled into the window,
keeping its 16:9 (or 4:3). On an RTX 2070, ML1 holds ~58 fps at 3× in 720p.

**F3** shows a debug overlay: fps, the game's size and render scale, the
texture pack's counts and the active mod folders.

The mouse cursor is hidden over the game from the start. Moving the mouse
shows it; it hides again after two seconds without a move
(`RECOMP_CURSOR_HIDE_MS` under `[Advanced]`, `0` keeps it always visible).

Keyboard layouts (a connected controller works alongside either):

- **default:** arrows = d-pad, Z X A S = A B X Y, Q/E = white/black, 1/3 =
  triggers, numeric pad = left stick, I J K L = right stick, Enter = Start,
  Backspace = Back, Shift/Ctrl = stick clicks.
- **wasd:** W A S D = left stick, Space = A, J K L = B X Y, U/O =
  white/black, Q/E = triggers, arrows = right stick, numeric pad = d-pad,
  Enter or Esc = Start, Backspace or Tab = Back.

`KeyMap` targets: `UP DOWN LEFT RIGHT START BACK LTHUMB RTHUMB A B X Y WHITE
BLACK LT RT LX- LX+ LY- LY+ RX- RX+ RY- RY+`. A key is a letter or digit, a
name (`SPACE`, `RETURN`, `ESCAPE`, `TAB`, `SHIFT`, `CTRL`, `ALT`, `UP`…,
`F1`–`F24`, `NUMPAD0`–`NUMPAD9`, `HOME`, `END`, `PAGEUP`, `PAGEDOWN`,
`INSERT`, `DELETE`, `COMMA`, `PERIOD`), or a virtual-key code (`0x41`). Up to
three keys per target, joined with `|`.

For unattended runs, `RECOMP_PAD_SCRIPT="ms:mask[:hold],…"` presses a
button mask at a time after the first pad poll. Mask bits 16–19 push the
left stick down, up, left and right. A mask of 0 holds
`RECOMP_PAD_PRESS` pulses off for its hold time. For example,
`14000:0:16000,16000:0x02:250,17000:0x02:250,18500:0x100` opens Tutorials.

### The movie pack

`mods\movie_pack\<Name>.mp4` replaces the picture of `game\Movies\<Name>.xmv`
(Windows, D3D11 renderer). Only the picture is replaced. The game's own
XMV decoder still runs underneath, so the timing, the sound, Start to skip
and the end of the movie behave as they always did.

**Making the copies** (`tools\mods\movie_pack.py`, a recipe: nothing
derived from the game is committed):

```
python tools\mods\movie_pack.py                 # every movie, start-up ones first
python tools\mods\movie_pack.py Intro XSN       # just these
python tools\mods\movie_pack.py --upscale lanczos   # a plain resize, minutes
python tools\mods\movie_pack.py --deinterlace on Intro   # auto: only Port_*
```

1. FFmpeg decodes each XMV (WMV2 640x480 with six Xbox ADPCM tracks) to
   PNG frames and keeps each frame's time. The frames are not evenly
   spaced (Intro: 1801 frames in 60.86 s, 33 or 34 ms apart with a few
   long gaps). The live-action `Port_*` movies are deinterlaced (bwdif)
   first.
2. Real-ESRGAN (`realesrgan-ncnn-vulkan`, Vulkan on the GPU) upscales 3x
   with its fast video model `realesr-animevideov3`. If it fails (no
   Vulkan), `--upscale auto` (the default) switches to Lanczos.
3. FFmpeg scales to 1440x1080 and encodes H.264 (OpenH264) with the
   original frame times.
4. Steps 2 and 3 run 500 frames at a time (`--batch`). The pieces are
   joined without re-encoding, each with its exact duration. An upscaled
   frame is 1.7 MB as PNG, so Port_Career_legend (7100 frames) needed 13 GB
   of work space in one go; in batches it needs about 2 GB. The copy is
   written as `<Name>.mp4.part` and renamed at the end.

**Frame times.** The copy must keep each frame's own time, since the
runtime matches frames by time:
- In the concat demuxer's default 1/25 s timestamps, frames 33 ms apart
  share a slot and vfr drops one (291 of the intro's 1801). Hence
  `-fps_mode passthrough -enc_time_base 1/1000 -video_track_timescale 1000`.
- That kept every frame, but the times still snapped to 40 ms, because
  the demuxer's time base comes from the first picture's (1/25 s for a
  still image). `option framerate 1000` on each picture fixes it, and the
  times now match the source to the millisecond (Port_OwnMtn_MoCap_2: 721
  of 721 frames, 0 ms off). Before that, frames were up to 20 ms off, and
  colliding ones landed 1 ms apart, so about every fifth frame was never
  shown. The 50 copies made before the fix (2026-11-04) were corrected in
  place by rewriting each mp4's `stts` table. With the corrected copies,
  `AMPED2_MOVIE_TRACE` shows the copy at exactly the game's frame time
  ("title at 4404 ms, showing 4404 ms"); before the fix it was 0–37 ms
  behind.
- **Bitrate.** OpenH264 shares the bitrate out by the frame rate it is
  told, and caps that rate at 60. After the fix it is told 1000 (the
  pictures' rate), so it budgets for 60 frames a second, twice the movies'
  29.97, and the test install's first copies came out at half the bits
  (xsn 3.8 Mbit/s against 7.0). FFmpeg refuses `-r` together with
  passthrough, so the recipe asks for twice `--bitrate` instead. With that,
  Port_OwnMtn_MoCap_2 comes out at 11.2 Mbit/s for 12M, still 0 ms off.
  The 50 copies made before the frame-time fix are not affected: back then
  the encoder was told 25.
- Windows' own H.264 encoder (`h264_mf`) would avoid OpenH264's patent
  question, but it refuses to open at the 1/1000 rate ("could not set
  output type").

Tools: `tools\bin\ffmpeg\` (BtbN's FFmpeg-Builds, LGPL shared build) and
`tools\bin\realesrgan\` (xinntao/Real-ESRGAN `realesrgan-ncnn-vulkan-20220424-windows`,
BSD-3-Clause), or the same programs on PATH. Both are git-ignored. The
installer downloads pinned versions of both for players who tick HD movies
(`installer/src/MovieTools.cs`, `installer/README.md`, `NOTICE.md`) and
runs the recipe from the install folder after the install.

Measured on the RTX 2070 (2026-11-03):

| Upscaler | Time per 640x480 frame | Intro (1801 frames) |
|---|---|---|
| `realesr-animevideov3`, 3x | 0.11 s | 6 min including decode and encode, 99 MB |
| `realesrgan-x4plus`, 4x | 2.1 s | about an hour |
| Lanczos | - | seconds |

All 50 movies come to 53.5 minutes (about 96,000 frames). The full run on
2026-11-03/04 took 4 h 48 min, with no failures. Port_Career_legend and
Port_Career_Number1 took 23 min each; most others took 2–7 min. The copies
total 4.26 GB. The same GPU (an RTX 2070 Max-Q, in a laptop) was about 3x
slower the next morning (0.38 s a frame), probably because of power limits,
so expect the time to vary. The career movies are live footage with
interlacing combs in the source. The fast model smooths those, and some
snow texture with them; x4plus keeps the texture but sharpens the combs.
That is why the `Port_*` movies are deinterlaced.

**At run time** (`src/movie_pack.c`):
- **Hooks.** It is on when `mods\movie_pack` exists (`MoviePack=0` turns it
  off). It hooks the kernel's path translation (`g_xbox_path_hook`): when
  the game opens `Movies\<Name>.xmv` and a copy exists, a thread decodes
  the copy with Media Foundation (built into Windows) into a ring of four
  BGRA frames.
- **Frame times.** The GetNextFrame wrapper (`0x002CDE60`) reports the time
  of each frame the game shows (`decoder + 0xE4`, in ms) and the end of
  the movie (status 2).
- **Drawing.** The toolkit's overlay source (`g_xbox_overlay_source`,
  `overlay_source.h`) lets the D3D11 renderer draw the copy's frame for
  that time into the overlay's rectangle, with linear filtering and the
  colour key. With no frame ready, the game's own picture shows.
- **Opens.** The game opens each movie three times (twice briefly).
  Each open restarts the decoder.
- **Ending.** A skip with Start never reports the end. So a decoder whose
  full ring nobody has drawn from for 10 s ends itself: Media Foundation
  and the ring hold about 110 MB, which the quick suite's memory figures
  showed (boot 411 -> 523 MB before this). With `PlayMovies=0` the game
  still opens the movies, so the hook does nothing then.
- `AMPED2_MOVIE_TRACE=1` prints the game's frame time against the copy's
  every 300 presents.

**Measured** (`diag/movie-pack/mp3`, `mp4`):
- All 1801 intro frames were decoded.
- The copy's frame stayed 0–37 ms behind the game's (about one frame),
  with 2–4 frames queued.
- The intro still ends at 60 s and the front end loads.
- Start at 40 s skips cleanly.
- MGS, which has no copy, shows its own picture.

**Not done yet:**
- the GL renderer (Linux) and a Linux decoder;
- an installer option (download the two tools, then convert in the
  background);
- converting all movies (about 2 h).

## Bring-up notes

Record addresses, identified functions and overrides here as they are found.

- `0x00254899` — XBE entry point (`xbe_entry_point`)
- `0x0025A120` / `0x0025A15B` — `__SEH_prolog` / `__SEH_epilog` (auto-detected by `tools.recomp`)
- `0x002838DC` / `0x0025B8FC` — CRT `setjmp` / `longjmp`
- Guest stack at `0x00780000` (8 MB) sits well above the image end `0x003F9520`; no layout conflict.

### The ground, rails and placed objects (2026-12-23)

How the game finds the ground (`0x00040A40`, `0x00040B20` and the hit
record), the `.rl` and `.pgf` formats, a level's terrain and its list of
objects are in [mountains.md](mountains.md), and so are the files a level of one's
own needs (boundary, lifts, photographers). Things that cost time:

- A level's list of objects is `ScriptedObjects.Objects` in
  `<L>_ScriptedObjectsMap.scm.lua`. An entry one table further out is read
  and ignored.
- The size test (`0x001412B0`, below) divides by the depth of an object's
  centre. A large object whose centre is behind the camera fails it and is
  not drawn, however much of it is in view.
- The game lights a model apart from the terrain: shown colour = texture x
  light, the light capped at 1 for each corner. White snow so stood out on
  most levels. `SNOW_COLOUR` in `mountain.py` is the slope's colour over
  that light, measured with a flat strip in grey (99, 97, 99) beside the
  rider on each level. The light turns with the surface, so a tilted side
  can still be a shade off (NZ1 and LX1 a little lilac).
- Blowing snow with no ground under it crashes the game as a ride starts, an
  access violation without a crash report. A blank mountain on NZ1 did, until
  its `<L>_BlowingSnow.lua` was emptied.
- A level that doesn't fit the game's 20 MB graphics heap ends the game with a
  launch of `Boom.xbe` right after `objects.gfx`: exit code 0, no crash. The
  heap's name (`HEAP_SESSION_GRAPHICS`) is in the object the log dumps.
- To test a locked level, set the byte at `+0x1C` of its Level Select entry
  (see "Starting a level and a drop point natively") in the test process:
  the list then opens it, and no save is changed.
- ML1 and ML2, and BR1 to BR4, have the same level box. The level that is
  loaded is known by the `.gfx` it opened.

### Light on models, and objects on a slope (2026-12-23)

Both are for what a player's mountain places (names that begin with `REA_`),
in `src/mountain.c`; the wrappers are in `src/recomp_manual.c`.

- **A scripted object** is made by `0x00240850`. Its node is at `+0x30`, the
  node's matrix at `+0x70`: three rows, the directions, and the place at
  `+0xA0`. Its script has a `YRotation` and no other turn. The wrapper of the
  camera test (`0x001B1BC0`) turns the matrix with the slope the first time.
- **Models are lit in the vertex shader** by the moon or sun and the ambient
  light together, as spherical harmonics in constants 0xB3 to 0xB9: red, green
  and blue (x, y, z, even), then the second order. `0x00099260` (eax first, edx
  how many, one pointer on the stack) sets constants. It keeps what was set at
  `0x003DD9E8 + 16 * n`, so 0xB3 is at `0x003DE518`: save it before changing it.
- **Lamps** (`DynamicLights.CFG`) are loaded by `0x00146B20` into the renderer's
  state `[0x003CE440]`: `+0x1D0` the lamps, `+0x1D4` how many, then the grid.
  `0x001484F0` asks `0x00147040` for those at `[+0x200]` and mixes them into the
  constants, but only with `[+0x1FC]` set, which it is for people alone. For any
  other object the place is (0, 0, 0).
- So the wrapper of an object's render (`0x0023C450`) adds the lamplight at the
  object's place to the even part, draws, and puts the constants back.
- Dead ends: the ambient (`+0x68`, `+0x78`) and moon (`+0x88`) colours of
  `[0x003CE42C]` and the pixel shader's constants (`0x00324760`) change nothing
  on such a model.

### Custom runs in the menus (2026-12-23)

`src/mountain.c` and "Player-made mountains" in `src/recomp_manual.c`. The
game knows nothing of mountains; a custom run is an ordinary run of the
slope's level with these things handed to it:

- **The screens.** The choice and the list are two Xbox Live screens the port
  doesn't use (`XBox_Live_PlayerStatus`, `XBox_Live_FriendStatus`), given the
  plain menu vtable `0x00356068`. PushMenu("LevelSelect") goes to the choice
  while a mountain is installed. `StartMountain("<id>")` sets the level and
  merges the mountain's archives; reading `Shell.rui` again ends it.
- **The career.** A career file opened as `U:\<career>\<file>` (`0x00253D2B`)
  becomes a copy on Z:, made at the first opening. A progress file that has
  been edited isn't accepted (`career.sig`), so the mountain's own progress is
  handed out where Lua reads the text (`getS`, `0x000F3640`).
- **What a rider keeps.** The copy is thrown away, so `src/mountain_save.c`
  takes the skills, the goals and the best scores out of it once the game has
  saved, into `TDATA\4d530041\rea_mountains\`. They come back in `getS`: the
  goals for that mountain, the skills for every load of that career (the higher
  number counts), so the disc's own runs have them too and the career's next
  save holds them. The career's files are never written by the port.
- **Skill points.** The player's +0x2DD climbs to +0x2DE, the goals done
  (`0x000469E0`), and every even count passed gives a point. Custom goals are
  paid by a count of their own (`Paid`), or half of them would give nothing.
  The screen can't be left with a point over, so nothing is paid that wouldn't
  fit.
- **A skill's top is 17**, the rider's points and the board's together. The
  totals (rider `+0xC64+0x18`: spin, balance, jump, speed, switch; the board's
  part at `+0xCA0`) pick straight from tables of 18 entries behind them, and
  nothing checks the end: spin at 18 read 0.01 and 0 from the next tables
  where 59 and 13 belong, and the rider span wildly. The points screen
  (`0x001D26E0`, its limit 0x11) forgets the board's part for the rider's own
  points. The game's own goals hardly give enough points to get there; custom
  runs do. Now the screen counts both, and `0x00173280`, which stores the
  totals, caps them.
- **What a run opens.** After the results `0x00048C00` looks for a locked
  level whose rank the rider now has (`[player+0x170]`, +0x22 and +0x25) and
  marks it open, and `0x000465A0` for the video of a level with six goals
  reached (a byte per level from +0x2E7). On a custom run both say no, as only
  the copy of the career would have them open.
- **Start points** come from `Levels.res`, opened once when the game starts,
  so a pack's `<L>_DropPoints.lua` in `<L>.res` isn't read. They too are
  handed out in `getS`. They need IDs of their own: the level's string table
  names the game's (`Evergreen`), and goals list the starts they count from.
- **The name** of the level is the wide String `[[0x003ACDC8]+0x24]+0x60`,
  set by `0x00023FF0` from the level's string table (`LevelName`). It is
  replaced when the start point screen is about to open.
- **Goals.** A goal missing from `<L>_Challenges.lua` counts as done, so the
  card before a run (`0x00133450`, lines `Line_03`-`05`) and the pause menu's
  checklist (`0x001102B0`) have those rows hidden. A control is hidden through
  its drawing node (`+0x20`, vtable `+0x30`, 0). A list shows as many rows as
  it has entries (`+0x50`), whatever its nodes were told before. The list
  outlives its screen, count and all, so the set-up mustn't fill in rows past
  the count when it is opened again (`0x00110650`).
- **The score panels** during a run belong to the goals that are open: with all
  three pro (or photo) scores reached there is none, unless `RecordHS`
  (`RecordMS`) is open, which shows the rider's own record as the target.
  `HighScore3` (`MediaScore3`) opens it through its `UnlockChallenge`.

### Marker distance: snowmen and gaps (2026-11-06)

Scripted objects are not culled by distance but by size on screen.
`YetiScriptedObject` (vtable `0x003627C0`) tests visibility in slot +0x3C,
`0x001B1BC0`: it moves its bounding sphere (`[obj+0x34]`, sphere class
vtable `0x0035C918`) to the object and calls the sphere's camera test
(+8, `0x001412B0`). That test drops the object when radius / depth (depth
along the view direction) is below `[0x00380F20]` = 0.02, or `[0x0036E894]` =
0.05 while `[0x003ACF44]` is set, and then checks the frustum planes. The
result lands in `[obj+0x9D]`, which the render (`0x0023C450`) requires. A
snowman's sphere has radius 1.3, so it is cut at about 65 m.

- Snowmen: `ExplorationItem1`-`8` (`[obj+8]` = name), eight per mountain.
- Gap markers: `ChallengeScriptedObject` (vtable `0x00361798`, visibility
  `0x001A2460`, sphere at `[[obj+0xA4]+0x4C]`, radius 5). The type is
  `[obj+0xAC]` (names mapped by `0x001A1810`): 0x15 GapSparkleField, 0x16-0x1F
  GapSparkle1-10 (on the `Gaps\Gap<n>.lua` points), 0x20-0x29 ProSparkle1-10.
  0x14 objects (21 in ML1) are another challenge type and stay as they are.
- Dead ends: `CObjSnowman` (vtable `0x00361A34`) is not used for ML1's
  snowmen, and `CLODNode` (vtable `0x0035D2D8`, traversal `0x0015EC90`) is
  never traversed in game.

`recomp_manual.c` wraps all three. While a marker's test runs, both limits
are divided by `[Game] MarkerDistance` (1, 2 or 4; Mods and Graphics row 4),
or set to 0 for `always`. The camera's five planes (`[cam+0x110]` to
`+0x150`, normal and distance) are four sides and the near plane (`+0x150`
is the view direction, `[cam+0x70]`); there is no far plane, so with
`always` a marker in view is drawn at any distance. ML1 with `always`: all 8
snowmen become visible, first at depths of 240-920 m (at 4x, 6 of them at
about 170 m); gap markers 44, as at 4x; about 58 fps.

That was not enough in play: a snowman passed, but its parts did not draw.
Its render (`0x0023C450`) calls the model's draw (`[[obj+0x30]]+0x18`,
`0x0015E1C0`), and each group node of the model's tree (vtable `0x0035D5C0`,
draw `0x0015EB80`; children at `[node+4]`, siblings at `+0x14`) sends its own
sphere (`[node+0x24]`, radius about 2) through the same camera test (called
from `0x0015EBB8`) before its children. The wrapper of `0x0023C450` now sets
the marker flag too. With `always` it also brackets the render with two
`NO_OPERATION` methods (`0x00040100`, parameter `0x52460001` / `0x52460000`)
written to D3D's push buffer (device `[0x0032CEF8]`, write pointer `[dev]`,
limit `[dev+4]`, make room with `0x0031E940`). The toolkit's executor reads
them as fog off and back on, so a snowman is not hidden by the level's white
fog. ML1, `always`, `RECOMP_FOG_OFF_LOG=1`: 12 draws between each pair (none
before the node fix), 58 fps, the rest of the scene fogged as before.
ML1 with the `ml1` pad walk and `AMPED2_MARKER_PROBE=1`: at 1x, 1 of 8
snowmen and 22 gap markers become visible during the ride; at 4x, 6 snowmen
and 44 gap markers. The other challenge objects stay at 14, and the frame rate
is unchanged (about 58 fps).

### Linux bring-up (2026-10-31, PLAN Phase 21)

Built in WSL2 (Ubuntu 24.04, GCC 13) with the build directory on the Linux
side and the sources read over `/mnt/c`:

```bash
cmake -S /mnt/c/Projects/recompilation/amped2 -B ~/build/a2 -G Ninja -DCMAKE_BUILD_TYPE=Release
ninja -C ~/build/a2 -j3
```

What a Linux build needs that Windows hides:
- **The lifted CRT owns libc's names.** The game's LIBCMT, as lifted, has
  functions called `close`, `read`, `write`, `lseek`, `isatty`, `tzset` and
  `fsopen` (MSVC's `_close` and so on). On Linux these took over libc's:
  the toolkit's `xbox_path_init` called `close()` and ran `sub_0025E405`.
  CMakeLists renames them to `guest_*` in the generated code. A new
  clash shows up as a toolkit or library call landing in a `sub_` function;
  `nm` the generated objects against `ldd`'s libraries to find it.
- **Map the guest before the window.** The guest needs fixed windows above
  2 GB of its 4 GB range (contiguous memory at `0x80000000`, NV2A, MCPX,
  flash, the tiled alias). Once SDL's GL driver has mapped memory, those
  fail with ENOMEM. `main.c` loads the XBE and maps memory (`amped2_load`)
  before `xbox_HostWindowMain` opens the window.
- **The game runs on a pthread.** SDL keeps the main thread
  (`xbox_HostWindowMain`), so `amped2_run` is the guest thread's body.
- **Trapped registers on x86-64.** APU, AC'97 and USB registers fault and
  are decoded. On Linux `main.c`'s SIGSEGV handler offers each fault to
  `xbox_PosixMmioFault`, which copies the registers into the Win32 CONTEXT
  names and runs the same x86-64 decoder as Windows.
- **Sound.** `apu_sdl2.c` drives SDL audio, through PulseAudio under
  WSLg. Opening the device used to hang: SDL's audio thread could not
  start, since the toolkit's static TLS (458 KB, mostly the upstream
  executor's DXT cache) was larger than SDL's 256 KB thread stack. The
  cache is allocated now. `SDL_AUDIODRIVER=dummy` still gives a silent run
  that drains in real time.
- **WSLg's PulseAudio stalls.** After 5-25 s it stops pulling: a small SDL
  test that keeps a push queue topped up saw about 51k samples a second,
  then 0-1k, with no game running. The APU pacer follows the device, so the
  `[HEALTH]` line drops from 1500 to 750 frames/s and the sound stops.
  `apu_sdl2.c` now drops periods past 32 queued device buffers (`device is
  not pulling`), so the queue no longer grows by 96 KB a second. A WSLg
  problem, not ours; `wsl --shutdown` restarts its sound server.
- **Case.** FATX and NTFS ignore case; Linux does not. The game copies its
  GUI packages to `z:\guipackages\` and opens `z:\GuiPackages\
  PackageHierarchy.dat`. That failed, the `[AP]` dump followed and the title
  launched `Boom.xbe` (the "audio init failed" exit). The toolkit's
  `xbox_translate_path` now folds case on POSIX (`fold_case`, kernel_path.c).
- **GCC.** The generated code builds with `-fno-strict-aliasing -fwrapv`,
  the guarantees MSVC gives it implicitly.
- **GPU.** The toolkit's `nv2a_gl.c` (OpenGL 3.3, shaders from
  `nv2a_glsl_*`) is the default off Windows (`RECOMP_GPU=gl`). Under WSL
  Mesa picks llvmpipe unless `GALLIUM_DRIVER=d3d12`, which main.c sets
  when `/dev/dxg` exists. `RECOMP_GL_SHOT=<n>` writes every n-th frame as
  `gl_shot_<frame>.ppm` in the working directory.
- **Movies take minutes at boot.** With them on, the first two minutes are
  the three boot movies (overlay, few flips): `AMPED2_PLAY_MOVIES=0` for
  quick checks. That was the "0.05 fps" first measured; with movies off
  the software rasteriser drew the menus at about 0.45 fps.
- **GL speed.** `RECOMP_GL_PROFILE=1` adds the draw split into sections
  to the `[GL]` report (prepare, targets, vertices, indices, uniforms,
  textures, state, draw call; ms per frame). Under Mesa's d3d12 driver a
  buffer re-specified or mapped per draw costs 60-120 us, so the back end
  streams through persistently mapped rings; keep it that way.
- **Flip pacing.** D3D11's render thread holds flips to 60 Hz itself
  (`pace_display`); the SDL window's vsync only paces the window thread.
  The GL render thread lacked that, and once GL got fast the title ran at
  150-175 fps (it looked uptime-dependent and was not). `nv2a_gl.c` has
  the same pacer now (`RECOMP_FLIP_NOWAIT` turns it off). `[GPU] frames:`
  is cumulative: compare the differences between lines.
- **Where it stands:** title a steady 60 fps, ML1 in game 44-50 with the
  render thread (pad script `tools/suite/pads/ml1.pad` works on Linux too:
  `RECOMP_PAD_SCRIPT=@<path>`). See PLAN Phase 21 for what is missing.
- **Render scale (2026-11-05, toolkit `1555bb4`, branch `gl-render-scale`).**
  `nv2a_gl.c` ignored `RECOMP_GPU_SCALE` until then: Linux always drew
  1280x720, and RenderScale and the in-game RESOLUTION did nothing. It now
  scales as D3D11 does (surfaces n times larger, viewports, scissors,
  clears, the read-back frame and the overlay rectangle to match; sample
  counts divided by n*n). The frame still reaches the window through the
  CPU, so the read-back grows with n squared. WSL2 on the RTX 2070, ML1:
  scale 1 at 40-47 fps (flip 3 ms), scale 2 at about 37 fps (flip 6 ms).
  The default stays 1. Presenting straight from GL (a blit into the
  window's own context) would remove the read-back; not done yet.
- **HD movies on Linux (2026-11-05, toolkit `5b631e2`).** The GL back end
  draws `g_xbox_overlay_source` (the whole picture into the overlay
  rectangle, colour key, nearest sample), and the POSIX path code calls
  `g_xbox_path_hook`, which only Windows' did. `src/movie_pack.c`'s POSIX
  half decodes with the system's FFmpeg instead of Media Foundation:
  ffprobe lists the packet times (about 0.6 s under WSL), ffmpeg writes
  raw BGRA to a pipe (`-vsync passthrough`: Ubuntu 22.04 has FFmpeg 4.4),
  into the same 4-frame ring. A late frame is decoded over by the next,
  at most two in a row: without it the copy stayed 0.3-0.5 s behind at
  RenderScale 2, and skipping every late frame froze it once FFmpeg only
  just kept up. The recipe uses libx264 where FFmpeg has no OpenH264
  (Ubuntu's); `install.sh --hd-movies` adds the package (Fedora:
  ffmpeg-free + openh264) and `convert-hd-movies.sh`. WSL: the three
  start-up movies converted in 2 min (plain resize; no Vulkan for
  Real-ESRGAN), shown in step with the title at RenderScale 2.
- **Visibility counts** (floodlight glows, lens flares) are GL
  `GL_SAMPLES_PASSED` queries, ported from the D3D11 back end (see
  "Lights" below for how the game uses them). `RECOMP_VIS_TRACE=1` prints
  the same tally on both: on ML1 with `ml1.pad` most reports see nothing
  on either platform.

### Linux release (2026-10-31)

The Linux counterpart of `RE-Amped2-Setup.exe` is a source tarball that
builds on the player's PC from their own disc, with the same rule: no game
code or data in it.

- `tools/linux/package.sh` (run on Linux or WSL) writes
  `installer/dist/RE-Amped2-<version>-linux-source.tar.gz` and its `.sha256`. It
  holds the working trees of amped2 (minus `installer/`, `.claude/`,
  `screenshots/`) and `../xboxrecomp` as `build.ps1` packs them, xdvdfs
  0.8.3 for Linux (downloaded, SHA-256 checked), the icon as a PNG,
  `manifest.txt` with both commits (`+modified` for uncommitted changes) and
  a top-level `install.sh`. The version is the installer's. Shell scripts
  are made LF on the way in (a Windows checkout has CRLF; `.gitattributes`
  now keeps `*.sh` LF in both repos).
- `./install.sh DISC.iso [DIR]` (`tools/linux/install.sh`; default
  `~/Games/RE-Amped2`) runs the installer's stages: checks the build tools
  (offers the apt, pacman or dnf command for what is missing, and runs it
  only on a yes), unpacks the disc with xdvdfs and checks the title ID and the retail
  entry point,
  copies the sources to `DIR/_install_temp` with `game` linked to
  `DIR/game`, makes a venv with capstone, runs `tools/linux/regen.sh`
  (`regen.ps1`'s steps 2-5 in bash, without Ghidra or `no_optimize.txt`),
  builds with CMake and Ninja (jobs: cores, RAM/3 GB, 2..8), and installs
  `RE-Amped2`, `README.txt` (`tools/linux/README.txt`), `licenses/`,
  `install-info.txt` and an applications-menu entry. The link is removed
  before the work folder, so the delete never reaches `game/`. Saves in
  `game/UDATA` survive a reinstall. Log: `DIR/install.log`.
- The RE-Amped2 look goes in as on Windows: `branding/pack/textures` as
  `mods/packs/re-amped2`, first in `mods/mods.json` (other packs kept),
  minus `menu-mod-only.txt`'s keys; `--no-look` leaves it out and an
  update then removes it. The GL back end reads packs with the D3D11 keys
  (toolkit `fedcfd2`); the look's BC7 files need GL 4.2. Its sharp fonts
  (`tools/mods/font_pack.py`, uncompressed DDS) go to `mods/packs/fonts`,
  listed after it. Checked under WSL (2026-11-05, `~/a2inst`, runs
  `~/a2run/lxfonts` and `lxnofonts`): the install step's commands make the
  same 10 keys as on Windows, and GL loads and draws them (the
  `[GL] texture pack:` lines list the four menu fonts).
- The menu mod is built as on Windows (`tools/mods/menus.py`, unchanged)
  after the compile, with numpy and pillow in the venv, Java on PATH and
  unluac in `tools/bin` (`package.sh` downloads the same build as
  `fetch-tools.ps1`, SHA-256 checked). Java is optional: the tool check
  offers the package command, and without Java the menus are left out
  (`--no-menus` does it on purpose). With the menus in, the look keeps
  the controller pictures. The menus and mod packs need
  `RECOMP_OVERLAY_DIR`, which the POSIX path code did not read until
  toolkit `45fabe7`.
- **Image-based distros** (Bazzite, Silverblue, Kinoite; `/run/ostree-booted`)
  keep `/usr` read-only, so `dnf install` is not the way to get build
  tools. When tools are missing there, `install.sh` offers a Distrobox
  container instead:
  - The container is `re-amped2`, `registry.fedoraproject.org/fedora-toolbox:<host VERSION_ID>`,
    with `--nvidia` when `nvidia-smi` exists.
  - `install.sh` runs itself again inside it (`distrobox enter -- bash ...`).
    Paths outside the home folder are passed as `/run/host/...`. The
    install folder must be in the home folder, which the container shares.
  - Inside (`CONTAINER_ID` set), the dnf line also installs what a bare
    image lacks and SDL loads at run time: Mesa's drivers, PipeWire,
    PulseAudio and ALSA client libraries, Wayland, libdecor, xkbcommon and
    the X11 extensions.
  - It writes `RE-Amped2.sh`, which starts the game through
    `distrobox-enter -n re-amped2`; the menu entry points at it.
  - Written 2026-11-04 for the user's Bazzite test. Not run on an
    image-based system yet (only `bash -n`).
- Fedora 44 dropped `java-21-openjdk-headless`, so the Java line asks for
  `java-latest-openjdk-headless`. The other dnf names were checked against
  Fedora 43–45 with mdapi. `SDL2-devel` comes from `sdl2-compat-devel`.
- Loose archive entries work on Linux too: `mod_loose.c` has a small
  host layer (stat, opendir, rename) beside the Win32 one, and folds case
  where a loose folder and the disc spell an archive differently.

### The slow movies (fixed 2026-11-03)

Since the v0.16 merge, every movie longer than a few seconds played slowly:
`Movies\Intro.xmv` (60.9 s; 1801 frames at 29.6 fps) took 150–237 s, and
the career movies (`Port_Career_Number1.xmv`, about 100 MB) crawled until
the player had to kill the game. The pre-sync build was slow too, only less
so (79 s). Now the intro takes 60.8 s.

**How XMV paces the picture.** GetNextFrame (`0x002CDE60`) shows a decoded
frame once D3D's vblank count, less the start at `decoder + 0xB8`, passes
the frame's time plus an audio offset at `decoder + 0xC8`. It converts
milliseconds to vblanks at 59.94 a second (`decoder + 0xBC` = 0x10AEF0).
The count comes from GetDisplayFieldStatus (`0x0031AE50`), whose one
caller this is. The offset is set by the movie's DirectSound stream
callback (`0x002CDC71`, registered in `0x002CDCC2`). On each completed
audio packet it stores the TSC time since the start (`decoder + 0xB0`,
ticks per ms at `0x2F5268`) less the packet's timestamp. In short, the
picture follows the audio, and the audio's lateness holds the picture
back.

**The packet cycle.** A packet holds about 0.28 s of the intro, both
streams. The decoder keeps two: `+0x60` is loaded next and `+0x64` is
being shown. When `+0x64` runs out of frames, it moves to `+0x68` and
waits until DirectSound has finished its audio (a packet status at
`[+0x148][i]` still `0x8000000A` means pending; `0x00290723` is
DirectSoundDoWork). Only then is a new packet read. So the audio
stream never has more than about two packets queued.

**What went wrong.** D3D's count (`device + 0x1DD8`) moves only in its
vblank DPC (`0x0031C3B1`), and only when the count's parity matches the
field from the HAL's AV query, which is `g_xbox_vblank_count & 1`. Two of
our ticks before one DPC run (a late timer pass) cost D3D a count, so it
ran at 56–59 a second while ours ran at 60. The picture therefore ran a
few percent slow, packets were freed late, and the audio stream ran dry.
Each gap went into `+0xC8` and held the picture back further. From about
15 s into the intro the offset grew 0.5–0.7 s every second. MGS and XSN
were too short to reach that point. `RECOMP_VBLANK=paced` (upstream's
loop) "fixed" it because D3D lost no counts there, but it broke the
in-level sound (2026-10-31).

**The fix** (`recomp_manual.c`): `0x0031AE50` reports the kernel's own
60 Hz tick, the one the movie loop's BlockUntilVerticalBlank
(`0x0031AE90`) already waits on. The field status is unchanged.
`AMPED2_XMV_CLOCK=d3d` brings back D3D's count. Gameplay is untouched:
nothing else calls GetDisplayFieldStatus. The cause of D3D's lost counts
(coalesced ticks in our timer loop) is still there, but nothing else is
known to depend on that count.

**Diagnostics.** `AMPED2_XMV_STATS=1` prints a line a second:
- the calls and their statuses;
- why each "no frame" call had none: the spent packet waiting for its
  audio, a read requested, or a decoded frame not yet due;
- how long spent packets waited for their audio;
- `+0xC8`;
- the vblanks D3D counted against ours.

Before the fix, nearly every "no frame" call held a frame that was 10 s
or more behind and still "not due" (`diag/xmv-slow/why2.txt`). After it,
`+0xC8` stays within ±10 ms (`fix1.txt`).

Ruled out on the way (2026-10-31): the TSC scaling, kernel timers on QPC,
DPC removal and lock variants, coalescing unacknowledged vblanks, honouring
`PMC_INTR_EN_0`, waking the loop on queued DPCs, read starvation, and
decode cost.

### XACT, DirectSound and the music dropout (2026-10-30)

Two intermittent audio faults, both older than the v0.16 toolkit sync:

- **The music dropout.** The in-level music stops being fed and its voice
  keeps playing a 4 s ring of old data: the output repeats exactly every
  4 s, with digital silence where the ring was never refilled. One-shot
  effects keep playing. ML1 walks under 4 parallel instances: 2 of 20 on the
  pre-sync build, 4–5 of 20 after the sync, every run with KPCR.Irql
  published (fixed in `6ebbbec`). It is not tied to a track.
- **The XACT DPC hitch.** XACT's DPC `0x00318663` runs for 0.5–1.5 s now
  and then (157–719 ms on 2026-10-02 already), holding the dispatch lock,
  so raises time out.

**Cause of the DPC hitch (2026-12-05).** Inside XACT's DPC, DirectSound
waits for a voice to finish stopping: `sub_00296A78` spins on
`sub_00295E10` while bit 0x8000 of the voice's flags (`+0x12`) is set. The
bit is cleared when the APU interrupt is serviced, or, with bits 0x8001 both
set, by `sub_00295D27` once 500 ms (`0x4C4B40` in 100 ns units) have passed
since the stamp at `+0x78`. The toolkit runs the APU ISR and the DPCs on the
same timer thread, so inside a DPC the interrupt cannot come and every such
wait ran out the full 500 ms. That is why the holds cluster at 406-500 ms,
about 1000 Mcycles, busy rather than blocked. A symbolized stack (dr/lp runs)
had the holder in `sub_00295E10` ← `sub_00296A78` ← `sub_00296F6D` ←
`sub_0029799D` ← … ← `sub_00294954`. `recomp_manual.c` now wraps
`sub_00295E10`: inside a DPC (`g_xbox_current_dpc` set) it takes the timeout's
path at once and logs `[DSOUND] voice … stop wait inside DPC`.
`AMPED2_DSOUND_DPC_WAIT=1` restores the wait. Rate before: about 1 ML1 walk
in 20.

What is known so far:

- `0x00318663` is a thunk: DeferredContext → `[obj]` → vtable `+4`.
- `sub_0030E385` is XACT/DirectSound's IRQL guard (`CIrql`): it reads
  KPCR.Irql (`fs:[0x24]`), raises to DISPATCH through KfRaiseIrql if below,
  and records whether it did at `+4`. Its partner calls KfLowerIrql.
  `0x0030E3A3` (just after the raise) is the usual "longest hold" site in
  `[HEALTH]`. Since KPCR.Irql reads 0 outside the gate, a DPC goes through
  the raise and DirectSound's critical section too, where the console's
  DPC would skip both.
- **Not only DPCs** (2026-12-02 soak, 2936 ms): a guest thread raised at
  `0x0030E3A3` and then blocked in RtlEnterCriticalSection (the shadow
  `EnterCriticalSection`) while a thread that was raising owned the
  section. Toolkit `bbffe8a`: any thread holding the dispatch lock lets go
  of it for the blocking wait (`xbox_DispatchLockDropForWait`, logged as
  `[IRQL] ... lets go of the dispatch lock`; `RECOMP_CS_KEEP_DISPATCH=1`
  restores the old way). Not yet seen firing in a soak.
- `sub_00317C9B` / `sub_00317E25`: XACT elapsed-time reads
  (KeQuerySystemTime), one call each, not loops.
- XACT's stream reader thread is `sub_003120E9` → `sub_003123A9`. Its loop:
  1. wait on the event handle at `[obj+0x9C]` with no timeout;
  2. enter the critical section at `obj+0x7C`;
  3. take the next request (`sub_0031245E`) and issue its read
     (`sub_00310369`);
  4. leave and wait again.

  In every dropout snapshot it is idle in step 1, so the "read more" signal
  is what stops coming.
- DirectSound calls KeRemoveQueueDpc at `0x00293760` and `0x0029A012`.
- Kernel thunks: KeQuerySystemTime `0x00336E04`, KfRaiseIrql `0x00336FE0`,
  KfLowerIrql `0x00336F34`, RtlEnterCriticalSection `0x00336DE8`,
  RtlLeaveCriticalSection `0x00336DE4`, KeRemoveQueueDpc `0x00336FF4`,
  NtSetEvent `0x00336E44`.

How to catch them:
- The toolkit's stale-loop check prints `[AUDIO] the output repeats itself
  4 s back`, and main.c then logs every thread (`[STALL]`).
- A raise that gives up on the dispatch lock does the same.
- In diag runs, `diag/sync-v0.16/ab_audio.ps1` (parallel A/B with
  recording), `wav_loop.py` (the WAV verdict) and `tracks.py` (track
  against verdict).

### Text aspect in 16:9 (2026-10-08)

The GUI lays out on a 640x480 canvas. A scene's root is `Scale(W/640, H/480)`,
(2.0, 1.5) at 1280x720, so in the 16:9 mode text not under an `AspectCorrect`
anchor (`RGuiAnchorNode` update `0x000B5410`) is drawn 1.33x too wide; the
GUI camera's projection is pixel-square. All text goes through
RGuiTextNode::Render `0x000D2070` → Font2dStandardShader::Begin `0x00248FF0`
(thiscall, ecx shader, `[esp+4]` text node, `[esp+8]` world with the node's
scale, ret 8), which passes the world to the GUI device (`[0x0038CDFC]`,
SetWorld `0x00247D90` keeps a copy at +0x10, used when the glyph batch is
drawn). `recomp_manual.c` wraps Begin: if the world's y/x axis ratio is
below 0.98, x is scaled by
`(H*640)/(W*480)` about the node's alignment point (+0x34 box left, +0x38
right, +0x54 scale, +0x58 bits 0-2: 0 left, 1 centre, 2 right). Layout, line
breaks and highlight bars are unchanged. G = `[0x0038CDF4]`: +0x1380/+0x1384
screen size. `AMPED2_TEXT_ASPECT_LOG=1` logs 400 distinct node matrices,
`=<n>` the first n (`text169`/`text43` runs). Verified in `text1`: main menu,
career, pause, HUD.

The ratios logged at 16:9 (2026-11-05, `menu169`, `hud169b`): plain stretched
text 0.75; the menu titles 0.96, because they are drawn in Gunship already
condensed to about 0.78 (MAIN MENU, OPTIONS, CAREER, RIDE! are text in that
font, not pictures); menu rows between 0.75 and 0.83 during their fly-in;
text under AspectCorrect anchors 1.0 or more (1.0, 1.29, 1.4, 1.5). The cut
was halfway (0.875) until then, which left the titles stretched and narrowed
the rows only at the end of their fly-in, so they jumped. 0.98 fixes both;
an A/B of both cuts into ML1 (`hudcut0875`, `hudcut098`) showed the session
menu, the Challenges box and the HUD unchanged. The button icons (A, B, X)
are glyphs in ArialBlack_14 and were already round (13x13 px in a 640x360
shot). What stays stretched are backgrounds, frames and highlight bars,
which are meant to fill the screen.
Fonts: `Base.rui Fonts/*.abc` (metrics, parser `0x000C38C0`) with
`Base.ruirr Fonts/*.xpr` atlases.

### Built-in HD and widescreen modes (2026-10-07)

The game has its own 720p and widescreen modes; it never saw them enabled.
Its video setup `sub_00139640` (called from `sub_0002B740` with mode 4,
"best available") reads `XGetVideoFlags` (`sub_00263799`):

- 720p flag, pack HDTV, language not Japanese -> **1280x720**, progressive
  (`0x40`), widescreen (`0x10`).
- Otherwise 640x480, progressive if the 480p flag is set, widescreen if the
  widescreen flag is set.
- Refresh 60 Hz is requested only for PAL-I with the PAL60 flag; NTSC is
  60 Hz anyway.

`XGetVideoFlags` returns `(XC_VIDEO >> 16) & 0x5F`, and clears the HD bits
unless `XGetAVPack` (`sub_00263BEA`, which reads `HalBootSMCVideoMode`) is 1
(HDTV) and the standard (`XC_FACTORY_AV_REGION` byte 1) is not PAL-I. The
toolkit stored the flags in the low bits (`0x3`) and left
`HalBootSMCVideoMode` at 0, so the game always saw 0: 480i, 4:3. Toolkit
change: `RECOMP_VIDEO_MODES` (kernel_xbox.c, kernel_bridge.c) reports the
flags in the EEPROM layout, an HDTV pack and NTSC-M, and folds them into
the `AvSendTVEncoderOption` AV-pack word, where D3D's mode lookup reads the
allowed HD modes (`avpack & 0xE0000` at `0x00322CFE` for an HDTV pack;
without it CreateDevice failed and the title tore down to `Boom.xbe`).
Unset, nothing changes. `main.c` defaults it to `480p,720p,widescreen`
(ini `VideoModes`; `none` gives the old 640x480 4:3). Verified on both XBEs:
title screen and level ML1 at 1280x720 x3, HUD at the edges, 58.6 fps.
This is the same in the PAL XBE; the USA disc is not needed for it. The
60 fps was never a PAL/NTSC matter here either: the runtime has always
reported NTSC 60 Hz, so the PAL XBE never ran at 50 Hz.

`[0x3CE228]` is the game's display object: `+0xC` width (`0x3CE234`),
`+0x10` height (`0x3CE238`), `+0x34` present flags (`0x3CE25C`). Code at
`0x0002C862` and elsewhere branches on height 720 / 1080.

### First boot (2026-09-28)

Boot reached guest code without crashing: memory layout, all 158 kernel thunks
bridged, and a first system thread started. The log shows the title reading
`\Device\Harddisk0\partition0` and opening
`UDATA\4d530041\TitleImage.xbx`. Within 45 s it settled into
`KeDelayExecutionThread` (ordinal 99) at ~120 calls/s from one stack position,
meaning a wait loop. Two failed indirect calls came first, and both were fixed:

- **`0x00259939` is a thread routine** handed to `PsCreateSystemThreadEx`
  through the XAPI trampoline at `0x00252D12`, but the disassembler had folded
  it into `sub_0025992F`. That worker thread could never start, which is the
  likely reason the main thread waits forever. Seeded via
  `tools.seed_from_log` into `config/seed_functions.json`, along with the first
  thread's start context `0x00254825`.
- **`0x00259000` is CRT `memmove`**, and its jump-table arms (from `0x002592A4`)
  sit past its recorded end, so the lifted copy dropped its unaligned tails.
  Replaced natively in `recomp_manual.c` (`sub_00259000`) and excluded from
  codegen. The seed for `0x002592A4` was correctly rejected, since it is a
  table arm and not a function.

**Second boot, with both fixes:** no crash and no failed indirect calls until
D3D init. The worker thread starts, and the title reads its own data off the
disc: `image.res`, `guipackages/packagehierarchy.dat` and all 17 GUI packages
(`legal`, `base`, `shell`, `multiplayer`, HUDs, loading tips, each as
`.ruirr` + `.rui`), then `gameinfo/gameinfo.res` and `levels/levels.res`. It
stops in D3D8LTCG device creation: `KeConnectInterrupt` vector 3 → `0x003220C0`,
then `out dx, al` at `0x00321731` and `wbinvd` at `0x0031FFEF` (both no-ops
here), then a call through a table of NV2A init routines
(`0x0031C660`…`0x0031CE70`) to **`0x0031CB60`, which is not a detected
function**. Next step: seed it the same way and look at what the D3D init
expects from the GPU:

```powershell
cd ..\xboxrecomp
py -3 -m tools.seed_from_log ..\amped2\stderr.txt ..\amped2\game\default.xbe --functions tools\disasm\output\functions.json --seeds ..\amped2\config\seed_functions.json
cd ..\amped2
.\tools\regen.ps1
cmake --build build --config Release --parallel
```

**Third boot, with `0x0031CB60` seeded:** that call resolves. It is one of 30
entries in D3D's NV2A handler table at `0x003297F8`–`0x0032986C`, and the only
one that was missing. D3D init completes, and the GPU pushbuffer is submitted
and consumed three times (`DMA_PUT` = `DMA_GET` = `0x00709000` → `0x00709280`
→ `0x00709AD8`), then nothing more is submitted. There is no crash, no failed
call and no further log output: the title spins. `RECOMP_WATCHDOG_SECS=8`
names the loop:

- the chain is `sub_0002B740` → `sub_00027490` → `sub_0028592A` →
  `sub_00139640` → **`sub_001455C0`**, all game code in `.text`;
- `sub_001455C0` calls `sub_00029AB0` / `sub_00029A80` over and over. Those go
  to kernel thunk slots 1 and 2, which are `RtlLeaveCriticalSection` and
  `RtlEnterCriticalSection`;
- so the loop polls a shared value under a lock and waits for something that
  never happens. Candidates, in order: a GPU interrupt or vblank that the
  vector-3 ISR at `0x003220C0` would deliver (the runtime raises no NV2A
  interrupts by default), a second game thread that never starts, or a
  device probe that failed quietly (see "Runs, Never Draws a Frame" in
  `xboxrecomp/docs/pipeline/06-debugging.md`).

Next diagnostics, each a single run:

```powershell
$env:RECOMP_WATCHDOG_SECS=8; $env:RECOMP_PB_EXEC=1;      .\build\Release\RE-Amped2.exe 2> stderr.txt
$env:RECOMP_WATCHDOG_SECS=8; $env:RECOMP_AC97_READY=1;   .\build\Release\RE-Amped2.exe 2> stderr.txt
```

Note: the watchdog calls `_exit(3)` after its dump, so a watchdog run ending
by itself is expected.

Build note: `recomp_0020.c` took ~31 min to compile in this build, against
~20 min for the whole game target before. If that repeats, find the
function in that chunk that is stalling the optimiser.

**Diagnostic runs** (`tools/diag.ps1`, logs in `diag/`):

| Run | Switches | Result |
|---|---|---|
| `vblank` | `RECOMP_VBLANK` | vblank → GPU ISR `0x003220C0` claims it → `KeInsertQueueDpc` at ~60 Hz, and the DPCs run. The main thread does not move. |
| `vblank_pbexec` | + `RECOMP_PB_EXEC` | executor handles 419 methods and sets up a 640×480 target at `0x0098C000`. 0 clears, 0 draws. No change. |
| `vblank_pbexec_ac97` | + `RECOMP_AC97_READY` | APU and XAudio2 come up. No change. |

None of the switches was the gate. `tools/sample_threads.py` (host RIP → PDB →
generated line → `loc_` label) put the main thread at 100% on guest
**`0x0031E901`** in D3D's `sub_0031E7E0`. That is a self-throttle that spins
until `submitted - completed <= 2`, where *submitted* is `[device+0x2C]` (9)
and *completed* is the semaphore that `[device+0x30]` points at
(`0x80708000`, stuck at 3). Only the GPU advances it. The device pointer is at
`0x0032CEF8` (device `0x0032AA60`), confirmed live with `RECOMP_PEEK`.

**Fix:** `main.c` registers `xbox_Nv2aMirrorFence(0x0032CEF8, 0x2C, 0x30)`,
the runtime's mechanism for exactly this (Wreckless has the same fence).

**After the fence fix**, with no switches: boot continues to 61 distinct disc
files. Additions are the XACT audio banks (`audio/XACTdata/*.xsb`/`.xwb`,
English streams), `characters/boarder/MedHiResCharacter.gfx` and
`shaders/shaders.res`. Open problems:

1. **Access violation** in `sub_000DC0F0+0x42A`, reading `0xAFAFAA17` through
   `ebx = 0xAFAFAB2B`, right after `shaders.res` is read in 16 KB chunks. The
   runtime has no `0xAF` fill, so the pointer comes from the title's own
   data or allocator. Caller chain: `0x000DE958`, `0x0002F36D`, `0x000DBC09`, ...
2. **Contiguous-memory probe:** the title asks `MmAllocateContiguousMemory`
   for 60 MB and retries 8 KB smaller each time (1,567 failures) until it gets
   what is left of the 64 MB arena, about 47 MB with 16.8 MB already used. It
   keeps that as a pool, so later 4–8 KB contiguous requests fail. On
   hardware the probe would see the whole console's free memory. Here the XBE
   image and the 48 MB heap live outside the arena, so the numbers differ. This
   is a candidate cause of (1).
3. **Two undetected XPP (controller library) functions**, reached indirectly:
   `0x0032E3A4` (inside `sub_0032E208`) and `0x0032EDAB`. They pass
   `seed_from_log`'s checks and are ready to seed from
   `diag/fence_default.txt`.

**After seeding the XPP functions and fixing the contiguous allocator:**

- *Toolkit fix* (local change in `xboxrecomp/`, worth upstreaming):
  `MmFreeContiguousMemory` handed contiguous blocks to `xbox_HeapFree`, which
  does not own them, so every free was silently lost. The contiguous
  allocator (`xbox_ContiguousAlloc` in `src/kernel/xbox_memory_layout.c`) now
  tracks blocks: frees are honoured, neighbours coalesce, the top block
  rewinds, and allocation is first-fit before bump. A standalone test of the
  exact code passes (probe-then-free, split, coalesce, rewind, alignment
  gaps, double free, zeroing). The probe now gets its ~50 MB back, and the
  later 4–8 KB failures and the `0xAFAF…` crash in `sub_000DC0F0` are gone.
- **`d:\Boom.xbe` hand-off.** With no crash left, the title tore down on
  purpose (`sub_0002B740` → cleanup `sub_00026A30` →
  `sub_00252E25("d:\Boom.xbe", 0)` → `HalReturnToFirmware`). `Boom.xbe` is
  the title's own JPEG helper (libjpeg strings, jumps back to
  `D:\default.xbe`), and 39 code paths launch it. The first trigger was
  **audio**: with the AC'97 codec not ready, audio init fails and the title
  gives up. `RECOMP_AC97_READY=1` moves past it.
- **DSP mailbox.** DirectSound (`sub_00292F33`) then writes command `3` to
  `0x8105C810` and spins at `0x0029309A` until the DSP clears it. The GP DSP
  is a stub. `RECOMP_DSP_ACK=0x8105C810` clears it (the same pattern the
  runtime documents for DDS9).
- Both are now **defaults in `main.c`**; an environment variable that is
  already set wins. With no switches the title reads **111 distinct disc
  files**, through the XACT banks, `Audio/DSP/yetidsp.bin` and the sound
  effects (`Audio/SoundFX/*.wav`), starts a second worker, then launches
  `Boom.xbe` again. Just before, a worker waits on an XACT-engine lock at
  `0x003188E0`, gets it, and exits. **Next:** find which of the 39 launch
  sites fires now and what it tested. Candidates are another audio/XACT
  result, or a missing save or photo prerequisite that `Boom.xbe` exists to
  create.

`RECOMP_VBLANK` and `RECOMP_PB_EXEC` made no difference to how far boot gets.

### Overnight session (2026-09-28/29)

**Why the second `Boom.xbe` launch:** it is not out-of-memory. `sub_0002B6C0`
is the title's fatal handler. It shuts down and launches `Boom.xbe`, and it
is registered as the allocator's OOM callback (`0x0038CE1C`, `0x003A7B98`).
It is also called directly from five places. A deeper exit dump (the toolkit
dump is now 1,024 dwords, not 200) put the caller at `sub_0014ED70`, a
script-running loop. It calls `sub_000F37E0`, which is **`lua_pcall`**
(`sub_000F24F0` = `luaD_rawrunprotected` with setjmp, `sub_000F24C0` =
`luaD_throw` with longjmp), and treats any status other than 0 (or a
retryable 2) as fatal.

**The Lua error:** hand copies of both functions in `src/lua_probe.c`,
listed in `config/manual_functions.json`, log the error object at the throw:

```
[LUA] throw #1: errcode 1 ... message: ../Image/SessionDetails.lua:21: table index is NaN
```

**Root cause, a lifter bug** (fixed in `xboxrecomp/tools/recomp/lifter.py`):
Lua's `luaH_set` checks a numeric key with MSVC's P6 idiom
`fucomip; lahf; test ah, 44h; jnp`. `lahf` lifted to a comment, so AH held
stale eax, parity came out wrong, and **every number used as a table key was
reported as NaN**. `lahf` is now lifted from the tracked flag setter via the
same conditions the jcc use. The FPU compare conditions are also now
unordered-correct: `g_fp_cmp == 2` sets ZF, PF and CF as on hardware, where
before it read as not-equal, not-below and `jp` never taken. There is a new
regression test, `tools/recomp/test_lahf_fcomi.py`, which compiles the lifted
expressions and checks all four compare outcomes. Suite: 454 passed.

**After the `lahf` fix:** no Lua error, and `AvSetDisplayMode` (640×480,
`fb=0x0098C000`) is called. A worker thread then crashed in the allocator
`sub_000DC0F0`: TLS slot 0 pointed at a 64-byte scratch area while the
title reads TLS offset `0xA8`. Fixed in the toolkit (the slot now points
at the thread's own copy of the 272-byte template).

**First frame:** with `RECOMP_VBLANK=1 RECOMP_PB_EXEC=1 RECOMP_FB_WINDOW=1`
the title draws its **title splash** (two textured triangles) into the
framebuffer window. `RECOMP_FB_DUMP=diag\x.bmp` saves it. The main thread
then sits in `app->Run()`: `[0x003ACD2C]` vtable slot 1, called from
`sub_0002B740`. The image never changes and no flip is logged, so the next
problem is why the loop stalls after one frame. An XNet worker
(`sub_002BEE4D`) spins polling link status at raised IRQL; there is no NIC.

**After the splash**, three more blockers, all fixed:

1. **Deadlock on the global lock `0x0038C890`.** Network startup
   `sub_001BE680` holds it while looping on `XNetGetTitleXnAddr` until an
   address arrives. With no NIC that never happens. Fixed by forcing
   `sub_002BEE4D` to return `XNET_GET_XNADDR_NONE` (1),
   `config/force_return.txt`.
2. **Ke\* waits on inline-initialised events.** A toolkit fix in
   `kernel_bridge.c` (`ke_dispatcher_handle`, event-state mirroring).
   Before it, the movie worker and D3D's vblank wait spun through tens of
   millions of failed or instantly-satisfied waits.
3. **The intro movie never ended,** so movies were skipped
   (`sub_00150E80` hand copy). They have played since 2026-10-02; see
   "FMV" below. `AMPED2_PLAY_MOVIES=0` still skips them.

The title then reaches its **front end**: 150 disc files, 6 threads,
continuous rendering. The UI is drawn **wrong**: squashed into the top-left
~320×256, textures sampled at a constant v, most triangles off-surface. That
is the next thing to fix, in the pushbuffer executor's vertex/viewport path.

**Title screen (2026-09-29).** Four toolkit changes made it render: a
vertex-program interpreter for the pushbuffer executor
(`src/kernel/nv2a_vp.c`), the viewport scale/offset constants
(`XFCTX_VPSCL`/`VPOFF` = c[58]/c[59]), general blend factors, and texture
× vertex colour. The front end now shows the copyright text, "PRESS START
TO BEGIN" and the ESRB notice correctly (`diag/title_screen_2026-09-29.png`).

**Input (works).** `main.c` calls `xbox_OhciInit()` and routes OHCI
register faults, which nothing did before. With the toolkit's bus-address
fix in `src/usb/ohci.c`, the pad enumerates: GET_DESCRIPTOR, SET_ADDRESS,
GET_DESCRIPTOR(config), SET_CONFIGURATION. Seeding the XPP class-driver
step `0x003306DF` and the report routine `0x0032FC8B` completes the XID
handshake (`C1 06`, `A1 01`) and the endpoint-1 polling. A PC controller,
or the keyboard with the game window focused (Enter = START, arrows = d-pad,
Z X A S = A B X Y, Backspace = BACK), is player 1. `RECOMP_PAD_PRESS=0x10`
pulses START for unattended runs, and `RECOMP_USB_TRACE=1` shows the USB
traffic.

**Menus (2026-09-29).** Pressing START walks the front end to the career
event select (`diag/menu_event_select_2026-09-29.png`: Millicent 1,
Breckenridge, Bear Mtn., Mt. Hood, Laax, Challenges To Do). The title
starts loading `LEVELS\ML1\ML1.gfx`. Rendering artefacts remain (doubled
text, grey streaks).

**Menu rendering status.** Near-plane clipping in the toolkit removed the
streaks from background layers rotating past the camera, and boarder
creation renders cleanly (`diag/menu_create_boarder_2026-09-29.png`). The
menus still stack over earlier screens: the title redraws a 3D background
each frame instead of clearing colour, and the executor has no depth
buffer or fixed-function T&L to draw it. That's the next rendering work
(see PLAN.md, Phase 2).

**Do not seed `0x002C8DAD`** (XNET). Making it callable enables the network
card's deferred-interrupt path, which crashes with no NIC. The seeder will
suggest it again from any log.

Default runtime switches now set in `main.c`: `RECOMP_AC97_READY`,
`RECOMP_DSP_ACK`, `RECOMP_FORCE_RETURN`, `RECOMP_VBLANK`, `RECOMP_PB_EXEC`,
`RECOMP_FB_WINDOW`, `RECOMP_USB`, `RECOMP_KEYBOARD`. A variable that is already set in the environment wins.

**Build time:** `sub_00148D80`, a one-shot render-state table setup, took
2,121 s of `recomp_0020.c`'s 2,133 s code generation (MSVC `/d2cgsummary`).
It is now compiled with `#pragma optimize("", off)`: `config/no_optimize.txt`,
applied by `regen.ps1`. **Full rebuild: ~7.5 min, was ~27.**

**Also noted:**
- The toolkit's "wrap" (`sub_X_gen`) rewrites direct callers *and* the
  dispatch entry to the generated body, so a wrapper only sees calls from
  hand code and from `recomp_lookup_manual`. That is surprising, and worth
  raising upstream. `lua_probe.c` uses full hand copies instead.
- `recomp_funcs.h` declares guest functions under Ghidra names like
  `flushall`, which collide with `<stdio.h>`. A file using the
  generated-code dialect must not include CRT headers.
- After the protected call returns, the error object at `L->top - 1` reads as
  nil (`0xFDFDFDFD` value), although the throw carried a string. Not
  blocking; possibly how this Lua build's `luaD_pcall` places the message.
- `Audio/SoundFX/{ConcreteCrash00,GlassWall Collide02,QuickRip2}.wav` are
  genuinely missing from the disc.

Build note: `recomp_0020.c` took ~30 min again (reproducible), 27 min of a
~27 min build at `/MP6`. To find the function, compile that file alone with
MSVC's `/d2cgsummary`.

**Why no window opens yet:** the framebuffer window needs `RECOMP_FB_WINDOW=1`,
and it only opens once the title calls `AvSetDisplayMode` or, with
`RECOMP_PB_EXEC=1`, clears a surface. Amped 2 has not reached either point yet.

Other things seen in those runs, not yet looked at:

- `NtFsControlFile(0x90020)` is a runtime stub and returns `0xC00000BB`
  (not supported) while the title checks a partition. The title carried on.
- One file open failed with `ERROR_PATH_NOT_FOUND` (`0xC000003A`).

### 3D rendering and the menu camera (2026-09-29)

**Executor:** the toolkit's software rasteriser (`nv2a_pb_exec.c`) now has
a host-side depth buffer per zeta offset, Gouraud colour, colour and UVs
that are perspective-correct through 1/w, and alpha test. Vertex-program
vertices carry `oPos.z/w` and `oD0` through the near clip. In the menus
none of this changes the picture, because every menu batch runs vertex
program mode `0x6` with **depth test off** and SRC_ALPHA/INV_SRC_ALPHA
blending (see `RECOMP_BATCH_TRACE`).

**USB:** the OHCI thread gave up after 30 s if the driver had not yet
started the controller. Amped 2 starts it at 28–33 s, so the pad was
missing on roughly half of all runs. It now waits indefinitely.

**Why the menus stack:** the menu sprites' composite matrix `c[96..99]`
has an x row of (0,0,s,0). Every vertex lands on screen x = 320.5 and
most get w < 0, so the near clip drops them. Tracing it back:

- The heap holds the matrix stack at `0x015D9CF0`: world, **view**
  (`0x015D9D30`), projection (RH, x scale 1.9445, y scale 2.5927, zn 0.5),
  then the composites.
- The view is written by `sub_0002DFFA` (LookAtRH: eye in edi, at and up
  on the stack, out in esi), called from the camera method `sub_00247DE0`
  and that from `sub_000B5030` (camera update). Three GUI cameras run
  every frame:
  - `0x017CF790`: identity node
  - `0x01861350`: correct; eye (0.5,−0.5,623.25), at (0.5,−0.5,0)
  - `0x017D17A0`: at (1,−1,623.25), a view along (1,−1,0)
- Camera 3's local target is (0.0143,−0.0143,0) = world (0.5,−0.5,0)/35.
  `sub_000B4F50` (camera init from script: reads `target`, inverts the
  node matrix built by `sub_000BE610`, transforms the target) ran while
  the node's translation at `this+0x44` was still 0.
- The translation (z = 623.252 at `this+0x4C`) is written later by
  `0x000BDFDB` from the scene-graph animation pass (`0x002FCD65`,
  recursive `0x000BD6C9`), after a 747-byte ZIP member is read.
- Checked and correct: the lifted inverse `sub_0002D884` (against a
  double-precision reference, including this exact matrix), LookAt,
  cross product `sub_0002D4D3` (computes ecx × eax), normalize
  `sub_0002D68C`, subtract `sub_0002D51C`, TransformCoord `sub_0002D6FC`
  and `SetVertexShaderConstant` `sub_00323C40`.

So the remaining bug is ordering in title logic: the animation pass runs
after the camera init. It still has to be found why that order differs
from hardware.

**Tools used** (all opt-in):

- `RECOMP_BATCH_TRACE=<n>[,<from>[,<stride>]]` prints per-batch state and
  `c[96..99]`.
- `RECOMP_FIND_FLOAT=<v>` (with `RECOMP_FIND_FLOAT_CTX=<rows>`) finds
  matrices in guest RAM by value.
- `RECOMP_WATCH=<va>` (toolkit, page-protection) gives the writer's guest
  call chain.
- `amped2_diag()` in `recomp_manual.c` is a stderr printf for probes
  pasted temporarily into generated code, which cannot include
  `stdio.h`.
- `tools/check_lifted_inverse.py` runs a lifted function over a copy of
  the XBE and compares it against a reference.

### Menus fixed, level-load crash fixed, in game (2026-09-29, midday)

**Menu camera: a lifter bug, not ordering.** `ucomiss x, 0; lahf; test
ah, 44h; jp` ("is this float non-zero") lifted `lahf` to a comment,
because the comiss branch of the lifter's condition table had no `js`.
`sub_000BD8E0` (scene-graph node transform) uses the idiom for
position, rotation and scale, so camera `0x017D17A0` randomly lost its
translation. Fixed in toolkit `2cc2ee3`; 60 of 61 sites are lifted now.

**Level-load crash: page 0.**
- XAPI's USB driver keeps its device extensions in physical page 0,
  with no allocation. Its private pool, `sub_0033195B`, returns
  `0x80001000` minus what it has used. The KDPC was at `0x80000D04`.
- The toolkit's contiguous allocator started at physical 0, so the
  title's first 14 MB pool began on that page.
- Loading ML1, the title draws a depth-only pass with colour offset 0
  and colour mask 0, which the executor rasterised anyway into page 0.
- The results: a DPC routine pointer of `0x00200020` (UTF-16 spaces), a
  CString crash inside the USB DPC, `XInputGetState` reading garbage,
  and OHCI giving up.
- Fixed by reserving the bottom 64 KB of the window (`4d01c4d`) and by
  honouring `SET_COLOR_MASK` (`94b15ac`). Both allocators are locked
  now too.
- Because every contiguous block moved up by 0x10000, the DSP mailbox
  default in `main.c` is now `0x8106C810`.

**How it was found:** a raw stack dump in the crash handler, the current
DPC routine (`g_xbox_current_dpc`), `RECOMP_DPC_TRACE`, `RECOMP_WATCH` on
the KDPC's routine field (which now names a host writer by exe offset),
dbghelp on that offset (`put_pixel`), `RECOMP_CONTIG_TRACE`, and
disassembling the driver's pool routine.

**Seeds:** `0x00103840` and `0x00014760` (level load). `0x001C8C20` is
still unresolved in game.

**Unattended walks:** `tools\diag.ps1 -FreshSave` moves the saved
profiles (`game\UDATA\4d530041\<id>`) aside, so a walk creates a player
instead of looping on "That player already exists. Overwrite?"
(default No). *(Since 2026-10-28 it starts the run on an empty, isolated E:
instead, and nothing is moved; see "Testing".)*

### Register combiners (2026-09-29, afternoon)

The black terrain was the executor's pixel model. It did texture 0 ×
diffuse, and ML1's terrain has a 2048×2048 lightmap in stage 0 (found by
dumping textures with `RECOMP_TEX_DUMP`), with its snow detail in another
stage. `RECOMP_TEX_STATE` showed all four stages enabled, and the top
unhandled methods had been the combiner registers all along.

Toolkit `662ddaf` adds a software register combiner
(`src/kernel/nv2a_combiner.c`, using Xbox D3D's `PS_*` encodings),
per-stage texture state, and oD1 plus oT0–oT3 carried per vertex. The
menus now match the game, including the rider portraits that used to be
dark, and ML1 renders snow, forest, lifts, sky and the HUD.
`RECOMP_NO_COMBINERS=1` switches back to the old path.

### GPU backend (2026-09-29, evening)

Toolkit `0894af8` draws on D3D11. It's on by default (`main.c` sets
`RECOMP_GPU=d3d11`; `RECOMP_GPU=software` gets the software path back).
The executor still decodes the pushbuffer; only draws, clears and flips
change. Vertex programs and combiners become HLSL (`nv2a_hlsl.c`), and
textures and surfaces are cached on the GPU by guest address. Finished
frames are read back into the same window, so `RECOMP_FB_DUMP` and
`RECOMP_FB_WINDOW_DUMP_EVERY` still work. The front end runs at 60–90 fps
and ML1 at about 46 fps on the RTX 2070 (`diag/gpu3`, `diag/prof2`).

Switches: `RECOMP_GPU_DEBUG` (D3D11 debug layer), `RECOMP_GPU_ADAPTER=default`
(don't pick the high-performance GPU), `RECOMP_GPU_CULL` (backface culling;
off until the winding has been checked on screen), `RECOMP_FLIP_INTERVAL=<n>`
and `RECOMP_FLIP_NOWAIT` (flip pacing), `RECOMP_DVD_SPEED=<KB/s>` (reads take
disc time), and `RECOMP_GUEST_CPU=<n>` (all guest threads on one CPU).
`RECOMP_GPU_TIMING=1` prints a `[GPUTIME]` line every 5 s: GPU milliseconds
a frame per render target, time spent waiting for commands included.
`RECOMP_GPU_LEAN_SHADERS=0` keeps the general pixel shaders instead of the
ones made for each draw state (D3D11). `AMPED2_WIDE_EDGES=0` turns off the
wide-screen menu fixes, and `AMPED2_GUI_TRACE=<n>` logs the first n menu
pieces and where they were placed. `RECOMP_FENCE_EXACT=0` goes back to
waiting for the pushbuffer walk at every kick, `AMPED2_FRAMES_QUEUED=2` lets
the game run two frames ahead of the walk, and `AMPED2_QUEUE_TRACE=1` prints
how many frames are queued (see "Exact fences").

To test integrated graphics on a laptop with two GPUs: `RECOMP_GPU_ADAPTER=default`,
`RECOMP_FRAME_RATE=unlimited` and `RECOMP_GPU_SCALE=<n>` (2 is 1440p, 3 is 4K).
Repeat the first run at the end, to catch anything that changed meanwhile.

In game, the main thread spent about 40% of its time in `sub_0031EC30` (until
2026-12-22; see "Exact fences" below). That function sets PFIFO `0x100410` bit 16 and spins until the executor clears it,
which is D3D's CPU/GPU sync point. So frame time is roughly game time plus
executor time. Per frame in ML1: about 800 draws, 2.9 MB of vertex copies,
3.3 MB of texture hashing, and 5 ms inside `nv2a_d3d11_draw`.

**Level-load race (fixed, toolkit `8619c99`).** With the GPU backend the ML1
load failed about half the time, and every time at disc speed. The title's
out-of-memory handler (`0x0002B6C0`, reached from `0x000DC1D6`) launched
`d:\Boom.xbe` when the boarder's 41,000-byte `"SkeletonData"` sub-heap
(created at `0x0017C83A` by `sub_000DBE50(parent, 0xA028, 1, 0)`) ran out.

Timestamped probes (`amped2_race`, pasted into the generated code) showed
the order. The loader thread starts loading the front-end preview boarder
(`sub_0017C780`), creates its heaps, and is still loading 11 s later. By
then leaving the menu has run the teardown (`sub_0017BF20` at
`0x0017BFAD`, called from `0x0017BFE0`), which destroys those heaps under
it. The native profile of the loader explained the 11 s: 71% `WriteFile`.
`bridge_NtReadFile` printed and flushed a `[READ]` line per read, and the
skeleton loader (`0x0015D710`, recursive) reads a node at a time. The
software rasteriser's slow menus had always left the load enough time.
With the per-read trace opt-in (`RECOMP_READ_TRACE=1`), 4/4 loads reach the
level, disc speed included (`diag/fx1`–`fx4`).

Ruled out on the way: flips at 30 fps, one guest CPU
(`RECOMP_GUEST_CPU`, which also hangs), and priority boosts. Found on the
way: new threads copied the main thread's live TLS block (current-heap
stack included). They now copy a snapshot taken at load (`d023506`).
**Lesson:** per-call logging on the file path changes the title's timing
enough to lose its races. Keep hot-path traces opt-in.

To trace allocations again, paste
`amped2_alloc_probe(edi, MEM32(esp + 0x28), eax, MEM32(esp + 0x24))` into
the generated `sub_000DC0F0` at `loc_000DC1B8`. The out-of-memory wrapper
then prints callers by heap and thread, and `RECOMP_AP_HEAP=<object>` logs
one heap's allocations.

### Missing rider torso (fixed, toolkit `199e772`)

In game only the rider's legs, board and hair rendered, on both draw
paths. `RECOMP_VP_BAD` (toolkit `20e85fa`) found the torso batches
collapsed to one point with w ≈ −974. `tools/vp_disasm.py` shows their
program is 4-bone skinning:
- `a0 = v3*c[168].x`, with `c[168].x` = 256;
- the rows are `c[a0+0..2]`;
- oPos = `r5·c[164..167]`, the view-projection.

At the draw, the palette rows in the executor's constant memory were
identity, so the vertices stayed in model space and ended up behind the
camera.

The CPU was right. Probes in the palette upload (`sub_0014D5D0`: it
multiplies inverse-bind `[obj+0x30]` by bone world `bone+0x30` with
`sub_0002D786`, transposes with SSE, and uploads with `sub_00323C40`
starting at register −96) showed world-placed rows, for example bone 2
translated to (1214.45, 459.5, 0.75). **The upload never reached the
executor.** `nv2a_pb_scan` ended a segment at any jump and skipped calls,
so pushbuffers D3D runs from outside the ring (`RunPushBuffer`, recorded
buffers) were never executed. It now follows jumps out of the ring until
one lands back in it, plus one level of call/return: about 23,500 per
140 s run. The rider renders whole (`diag/fb_jmp1.bmp`).

### Render thread and pacing (2026-09-29, night)

D3D11 calls run on a render thread (toolkit `bd1f87f`). The executor queues
packets, and the display paces at 60 Hz with up to
`RECOMP_GPU_FRAMES_AHEAD` (2) frames queued. ML1 runs at about 50–55 fps
paced and about 70 unpaced (`RECOMP_FLIP_NOWAIT=1`).

### Sound heap out of memory and the APU freeze (fixed, 2026-09-29/30)

**The out-of-memory was a lifter bug.** XACT's track state machine
`sub_00316595` joins a 16-bit `cmp word [esi+30h],7` and a 32-bit
`cmp eax,7` at one `jne` (`0x003165E3`).
- The translator refused to merge compares of different widths, so the
  `jne` became the `_flags` fallback, which is always false.
- As a result, every transition into track states 3–6 was "illegal". The
  track start `0x0031449F` returned E_FAIL, and every SoundBank Play
  (`0x00310369`) failed.
- Play's error path (`0x00310343`) stops the cue. That frees the track's
  reference but not the cue's own, so each sound the game played leaked a
  64-byte cue (refcount 1, flags 4, no tracks) plus a chunk of the size-class
  pool (`0x0001304D`). The pool never returns chunks to the heap.

The fix is toolkit `59854f9`: mixed-width joins merge into a marker that
answers only the width-independent conditions.

How it was found:
- A free probe showed 0 heap frees of the chunks.
- Object tracking at `operator new`/`delete` (`sub_0002CFD0`/`sub_0002D040`)
  found 4,091 cues and 30 deletes.
- A cue lifecycle trace showed play → new → stop from the error path.
- `setst 1→5` returned 0, which the original code allows.

The probes are kept in `src/recomp_manual.c`: `amped2_new_probe`/
`amped2_delete_probe`, and `amped2_cue_event` with
`RECOMP_CUE_TRACE=<lines>`. Paste them into gen as the comments say.

**With sounds playing, the game then froze after 1–4 min.** The APU frame
thread spun forever in `voice_process`:
- A persist stream voice with no SSLs left makes `voice_get_samples`
  answer -1 with a notification. `voice_resample` turned that into 0, and
  the caller loops until it gets a negative count. The frame thread spun
  with `d->lock` held and wrote tens of millions of notifications.
- The next DirectSound `VOICE_LOCK` write (`sub_0029694E`, through the MMIO
  VEH) then waited on `d->lock` while holding the title's DirectSound lock.

The fix is toolkit `3ec97f7`, which also makes the frame thread hand the
lock to queued writers. `RECOMP_APU_STATS=1` prints voice, notification and
frame-rate counters every 5 s.

Now the default: the APU reads the contiguous window (`AMPED2_APU_PHYS=0`
restores the old silent base). In-game audio plays throughout
(`diag/audio_fixed.wav`). `soak4` ran 15 min in ML1 at about 51 fps.

### Locked 60 fps in ML1 (2026-09-30, night)

Paced ML1 ran at 53–55 fps, though the game can do 80 unpaced
(`RECOMP_FLIP_NOWAIT=1`). A deeper frame queue (`RECOMP_GPU_FRAMES_AHEAD`
3 or 4) made no difference. `RECOMP_PACE_TRACE=1` shows the cause: steady
state was fine, with the render thread waiting about 12 ms per flip, and
the rate was lost in hitches.

- **Every 2 s, about 100 ms:** the kernel-call summary. It is now opt-in
  with `RECOMP_KERNEL_SUMMARY`.
- **Every 10 s, about 430 ms:** the GPU report on the executor thread. Each
  `fprintf(stderr)` cost 12–15 ms with stderr redirected to a file by
  `diag.ps1`. `main.c` now sends stderr through a 1 MB pipe drained by a
  writer thread. `RECOMP_SYNC_STDERR=1` restores the synchronous stderr;
  the pipe is drained at exit, in the crash reporter, and through the
  toolkit's `g_xbox_flush_logs` before ExitProcess and `_exit`.
- **80–300 ms whenever a vertex program is seen for the first time:**
  `D3DCompile` of the generated HLSL (500+ lines) on the render thread.
  Even with optimization skipped it takes about 110 ms. The game keeps
  meeting new programs for minutes into a level, as it builds them from
  material and light state. Shaders now compile on a worker thread, and the
  draws that need one are skipped for the frame or two until it's ready
  (`RECOMP_GPU_ASYNC_SHADERS=0` restores blocking). They're also cached on
  disk in `shader_cache/` (`RECOMP_SHADER_CACHE`).

Result: 600 flips in 10.00 s, repeatedly, with zero resyncs, from a cold
cache (`diag/async3`). Only level loading still hitches. A screenshot shows
nothing missing (`diag/async_game.png`).

**Lesson:** logging is not free here. Anything printed from the executor,
render, APU or guest threads has to be rare or go through the pipe.

### Soundtrack (fixed, toolkit `0bfd7ab`, 2026-09-30)

The jukebox builds its playlist by listing `d:\Audio\Music`, then each
genre directory, with `NtQueryDirectoryFile` and an empty pattern (a
buffer of length 0). The Windows implementation searched `dir\` for that,
found nothing, and answered STATUS_NO_MORE_FILES straight away. The game
only ever opened the six hardcoded probe tracks (a 4-byte ASF check), and
music never played.

An empty pattern now means `*`. The menus open a song
(`HardCore\HEAVENS TO MURGATROID.wma`), and front-end audio starts at 20 s
instead of at level start (`diag/audio_music1.wav`). `RECOMP_DIR_TRACE=1`
logs each query.

### Crashes on entering an untested mode: missed vtable methods (2026-10-02)

The photo-shoot challenge (`0x00123F30`) and a Pro challenge (`0x00124BA0`,
`0x001A2D10`) crashed the first time they ran. The log shows
`[ICALL] Failed to resolve VA ...` just before the fault. Each was a
vtable method the static analysis never found. The fix is a seed in
`config/seed_functions.json` (never `0x002C8DAD`) and a regen.

To catch the rest before a player does, a scan of the data sections
(`.rdata` is flagged executable here, so treat only `.text` and the XDK
library sections as code) looks for vtable runs whose entries are neither
known functions nor inside one. It found six more, now seeded. Two of
them follow a switch's jump tables with no prologue, and the disassembler
rejected them until toolkit `2bf2c72` (an aligned seed after int3 padding
counts as a boundary).

### FMV (fixed, 2026-10-02)

The boot movies (`MGS.xmv`, `XSN.xmv`, `Intro.xmv`) play with sound and the
game reaches the title screen. They play by default; `PlayMovies=0` skips
them. Four things were missing, all in the toolkit:

- **XMV's clock is D3D's vblank count** (`dev+0x1DD8`, miniport `+0x1C0`,
  read by GetDisplayFieldStatus 0x0031AE50). It stood at 2–4. The NV2A ISR
  0x003220C0 only masks PMC_INTR_EN and queues a DPC. The DPC 0x003221E0
  calls the vblank handler 0x00322390 (count++) only if PMC_INTR_0 still
  shows PCRTC, and our ack thread had zeroed it by then. The tick now writes
  PCRTC_INTR_0 = 0x80000001; the bits stay pending until the title's
  acknowledge drops the marker, and a vblank-only thread then clears them at
  once (toolkit `c260dd4`). (0x0031C2E0, which counts only on a field parity
  match, is the mode-set path, not this one.)
- **XMV starts only on an even field.** GetNextFrame sets its start time
  (0x002CE2D5) only when the field is not ODD. In interlaced modes the field
  comes from `in al, dx` at port 0x80C0 (bit 5, the TV encoder's field pin)
  in the ISR (0x0032213C) and the handler (0x0032240D). The lifter left `in`
  unimplemented. It now lifts port I/O to `xbox_PortIn/xbox_PortOut`, and
  0x80C0 follows the vblank parity (toolkit `1c3c3d4`; needs a regen).
- **The picture is the NV2A video overlay** (PVIDEO, registers at
  0xFD008000; D3D UpdateOverlay 0x00329240). The D3D11 backend reads it at
  present time and draws the YUY2 surface (BT.601) into its destination
  rect, presenting every 16 ms while the player does not flip.
- **The end of a movie:** EnableOverlay(FALSE) (0x003293B0) writes
  PVIDEO_STOP and spins until PVIDEO_BUFFER reads 0, which hardware does on
  STOP. Plain memory never did, so the first movie never ended.

XMV opens movies for overlapped reads. With them completed synchronously it
gets fewer packets ahead and the intro plays late, so `main.c` makes
`RECOMP_ASYNC_IO=1` the default (gameplay and music unchanged in a BR1 run).
The diagnostics: `AMPED2_XMV_TRACE=1` (GetNextFrame state, `[DSPAUSE]`),
`RECOMP_PVIDEO_TRACE=1`, `RECOMP_GPU_SHOT_PRESENT=<prefix>` (the presented
picture, overlay included). `xbox_VideoPlayFile` is the host-side `.wmv`
player (`RECOMP_FMV_HOST`) and is not involved.

### Sound breaks up after a while: dead voices in the APU lists (fix under test, 2026-10-02)

After 10–30 minutes of play the sound could go bad and the game lag behind
it, for good. [HEALTH] showed it: APU 250–500 of 1500 frames/s, an APU
interrupt every timer pass, thousands of trapped-front-end waits.

- About 25 idle voices were still linked in the APU's voice lists. The VP
  traps the front end for each idle voice in a list (SE2FE_IDLE_VOICE),
  and the last one in the frame (0x7D) is reported in FEDECPARAM.
  DirectSound's trap service 0x00293D39 → 0x002936B5 acts only on a voice
  it still owns (`this[0x88 + v*4]`, the object's current handle == v).
  0x00295B4B then unlinks it by rewriting the predecessor's link word
  (+0x7C) from its own copy of the list order.
- The two copies of the order had drifted apart. At dispatch-lock level 1
  the timer thread ran DPCs without the lock, so DirectSound's trap DPC
  could run beside a game thread inserting voices. Each DPC now holds the
  lock (bounded at 20 ms), and the APU wakes the timer thread when it
  raises its line, so a trap is serviced at once (toolkit `c79483a`).
- [HEALTH] now ends with "N idle voices linked"; a steady count above a
  handful is this failure.
- Separately, the kernel call counter wrapped at 2^31 calls and logged
  every kernel call from then on (135 MB in ten minutes), fixed in toolkit
  `bbc9920`.

### Pad dead in game, hissing sound effects, rumble (fixed, 2026-09-30)

- **Pad input stopped a few seconds into every level** (toolkit
  `51c6d5f`). Rumble starts in game as HID SET_REPORT on the control pipe.
  The OHCI model published the control list's done list over the periodic
  list's in the same tick, so a pad report's completion was lost, and the
  driver never polled again. All lists now share one done list per tick.
  The DPC queue is also locked, since the OHCI and timer threads both
  insert into it. Measured with `RECOMP_INPUT_DIAG`.
- **Sound effects hissed; music inaudible** (toolkit `55681e6`). Low RAM
  and the contiguous window are separate storage with overlapping physical
  offsets. XACT keeps its wave banks in the ordinary heap, and DirectSound
  maps them with `MmGetPhysicalAddress`, but the APU read every page from
  the window, so every ADPCM voice decoded noise.
  - `MmGetPhysicalAddress` now records each page's store
    (`g_xbox_phys_lowram`), and the APU follows that record.
  - A soft knee above 0.8 replaces hard clipping.
  - `RECOMP_APU_STATS` lists every voice with its RMS, DC and Nyquist
    level.
- **Rumble**: the pad's output report goes to XInput. `RECOMP_RUMBLE=0`
  turns it off.
- **Still open (renderer)** (the rider and the terrain were fixed on
  2026-10-01, see below):
  - the rider is a black silhouette on the Career menu;
  - the loading screen's controller picture is missing (the text draws);
  - terrain sometimes draws without ground after pause/resume.
  
  These happen with async shaders on or off, and `RECOMP_GPU_LOWRAM_PAGES`
  doesn't change them. `RECOMP_GPU_SHOT=<prefix>` saves the renderer's own
  frames for checking them.

### Renderer glitches, game-wide crackle (2026-10-01, overnight)

- **Terrain without ground, garbage state** (toolkit `1265dee`,
  `58ef72d`). Two pushbuffer-walker bugs:
  - D3D sets PUT in the middle of a long method, and the walker dropped
    the rest of it. The unfinished method is now carried over.
  - Ring wraps were handled as segments bounded by the lowest and highest
    PUT ever seen. Amped 2 writes past the old PUT and jumps back to the
    ring start wherever it runs out, sometimes from inside a recorded buffer
    (RunPushBuffer). The walker now keeps one GET position and follows
    every jump, as the GPU does (`nv2a_pb_run`).

  D3D doesn't use calls, so a call word, or a word with low bits 3, means
  the walk is reading data. It then resyncs at PUT instead of executing it.
  The D3D11 backend range-checks every guest read (`guest_ok`). Result:
  240 s in ML1 with pause/resume, no bad state, no crash, 58 fps.
- **Black rider on the menus** (toolkit `856bc12`): cube maps and the
  dot-product texture modes (DOT_PRODUCT, DOT_ST, DOT_RFLCT_*,
  DOT_STR_CUBE) with PS_INPUTTEXTURE and PS_DOTMAPPING. The rider has a
  reflective look.
- **Crackle/hiss in game** (toolkit `0970b90`): voices were played at
  48 kHz whatever their pitch. Slower streams ran dry mid-frame, so each
  32-sample frame could end in a step. A per-voice linear resampler cut the
  steps on frame boundaries from 1901 to 22 a minute.
- **Still open:**
  - **Loading screen black.** Its background and controller picture are
    one quad sampling two 512×512 DXT3 textures (0x81FFD080, 0x8203D100)
    whose memory is all zero while drawn. There are no CPU writes to the
    back buffer and no 2D blits. Tools: `RECOMP_TEX_LOG`,
    `RECOMP_GPU_SHOT_MEM`.
  - **Walker resyncs.** A reused recorded buffer (0x8264A580) has its jump
    back re-patched for a later call before the walk follows it. The fence
    mirror reports D3D's submitted count, not what was executed.
    `RECOMP_FENCE_EXACT` reports the executed release (NV097 0x1D70);
    boot stalled at frame 306 with it until 2026-12-22 ("Exact fences").

### Second level crashed: memory never freed (fixed, 2026-10-01)

Loading a second level ran the 48 MB guest heap out. `NtFreeVirtualMemory`
handed the guest's pointer to the host's `VirtualFree`, which always failed,
so the level pools Amped 2 gets from `NtAllocateVirtualMemory` were never
released (toolkit `fbf31f2`). The heap's block reuse now also splits and
coalesces properly. Three scripted Leave Mountain/reload cycles of ML1 run
clean (`reload3`). One run crashed once in the USB driver's DPC
(`sub_00334BA5`) after a reload; this has not been reproduced.

### Level-2 glitches: the recorded-pushbuffer race (fixed, 2026-10-01)

D3D re-patches recorded pushbuffers (RunPushBuffer) several times a frame:
the jump back into the ring and the per-call fixup data. On the console it
patches from the CPU only when the GPU has finished with the buffer.
Otherwise it patches from the NOP-interrupt handler when the GPU gets there.
Our fence mirror always reports the GPU as done, so D3D patched while the
pushbuffer walker was still behind. The walker then followed later calls'
jumps and ran earlier calls with later fixups. In level 2 this caused garbage
state that persisted into the menus.

`recomp_manual.c` now wraps the patcher (`sub_003285F0`). Before patching,
it sets PUT to D3D's write pointer and waits until the walker has consumed
it (amped2 `5b9c915`). Walker resyncs dropped to zero, and level 2
(Breckenridge) plays clean.

Since 2026-12-22 this wait is only used with `RECOMP_FENCE_EXACT=0`. The
default is the faithful way, below.

### Exact fences: the game and the GPU side by side (2026-12-22)

The fence mirror used to tell D3D that everything submitted was done. What
kept the game from overwriting data not drawn yet was an accident:
`sub_0031EC30`, D3D's write-combining flush, waited at every kick until the
executor had run everything. That wait was 14-18% of the main thread in ML1.

With `RECOMP_FENCE_EXACT` (on by default in `main.c`) D3D gets the truth,
and the flush is only a memory barrier:

- **Fence word, PGRAPH `0x400B10` and DMA_GET** are written as the walk
  executes each release and each ring command (`xbox_Nv2aFenceRelease`,
  `pb_run_body`).
- **Software methods.** Told the truth, D3D puts a NO_OPERATION with a value
  in the stream where the GPU should stop and interrupt the CPU. The game's
  handler is `sub_003225F0` -> `sub_00322830`; the value is type | argument
  << 5. Types 12-14 patch a recorded pushbuffer (what the wait in
  `sub_003285F0` was for) and type 5 sets the event that a fence wait
  sleeps on. `amped2_d3d_software_method` (`recomp_manual.c`) does that work
  on the walk's own thread at that point of the stream, instead of raising
  an interrupt and stopping the walk until the game has answered. It runs
  no guest code, and shares the patch list with the game through atomic
  operations, as the original does.
- **Frames queued.** D3D now lets the game run two swaps ahead of the GPU,
  as on the console, which on top of the render thread's two is 4.0 frames
  from pad to screen at 60 fps, against 2.8 before. `d3d_queue_limit` starts
  the next frame once the walk has finished the previous swap: 2.6-2.7.

`RECOMP_GPU=upstream` reports no releases, so it keeps the old way.

### Registers in locals, and sound chip access without faults (2026-12-24)

Three threads share a frame: the game's code, the pushbuffer walk and
drawing. Uncapped, all three were about 90% busy, so each needed work. ML1
uncapped on the i7-8750H with the RTX 2070 went from about 97 to 170-190 fps.

- **Registers in locals.** The lifter kept `eax` and the others in
  thread-local memory, written around every instruction. With
  `--local-registers` a function holds them in locals and writes back only
  what changed, at calls. The .exe went from 31.6 to 23 MB and a full build
  from about 9 to 4 minutes.
- **The sound chip.** DirectSound reads and writes APU registers
  (`0xFE800000`-`0xFE87FFFF`), and each access was an access violation that
  the handler decoded. Generated code now calls the APU directly where the
  address is known (`xbox_SetDirectMmio`, `main.c`). The profiler gave the
  faults only 6% of the thread, but removing the last of them took ML1 from
  about 160 to 190 fps. `RECOMP_APU_TRACE` puts the faults back, since it
  lists them.
- **The pushbuffer walk.** A command of indices, inline vertices, shader
  constants or program words goes to the executor in one call.
- **An MSVC bug on the way.** At `/O1` and `/O2`, MSVC 19.52 made one
  division of `/` and `%` on the same operands and returned the quotient for
  both (`0x00261871`, a CRT helper for number parsing). The scripts read
  numbers wrongly, stopped with "table index is NaN", and the game left for
  `Boom.xbe` while a level loaded. The lifter now works the remainder out
  from the quotient.

### Loading screen black (fixed, 2026-10-01)

The loading screen's background and controller picture are one textured
quad. Amped 2 frees that package while the screen is still up. Our
`MmAllocateContiguousMemory` zeroed reused memory (the console doesn't), so
the level's first allocations wiped the textures. Reused memory is now
handed out unzeroed (toolkit; `RECOMP_CONTIG_ZERO=1` restores the old
behaviour).

### Level 3 black screen and in-level audio noise (fixed, 2026-10-01)

- **Level 3 (Event 1, BR1)** calls a virtual method (`0x0012F7D0`) that
  static analysis missed. The unresolved call blacked out the picture, and
  it's now seeded (amped2 `0836027`). A USB DPC crash in the same run was
  OHCI raising StartOfFrame before its list walk (toolkit `44b5808`).
- **Audio noise a few minutes into a level:** freeing `NtFreeVirtualMemory`
  regions straight away (the level-2 memory fix) let the heap recycle memory
  the sound engine was still reading. Those regions are now held until the
  heap actually runs out, which happens at a level load (toolkit `ed0ad31`).

### Competition-stage crash; night level too dark (2026-10-01)

- **Crash:** the game's rumble update calls `XInputSetState`
  (`sub_0032F339`) while the pad's device pointer (handle+0xA3) still holds
  XPP's fresh-block fill 0xCCCCCCCC. A wrapper in `recomp_manual.c` now
  returns "not connected" in that window (amped2 `8e1da42`). Held heap
  regions are also released oldest-first, only as far as needed (toolkit
  `fdf479e`). A full competition then ran to the ranking screen with clean
  audio.
- **Crash, second site (amped2, `sub_0032F2C6` wrapper):** run `l3t0`
  crashed in `XInputGetState` the same way: the handle block at 0x80000080
  (XPP's page-0 pool) was refilled with 0xCC mid-level. The pool counter
  `[0x32E2C8]` only moved at boot in `l3watchc` (0xFE0 down to 0x25C, five
  allocations), and handle+0xA3 was only written at boot in a 5-minute
  watch, so the writer is still unknown. The one run that crashed was also
  the only one with a `[NV2A] ring walk … lost` line. GetState now answers
  "not connected" for such a handle, like SetState.
- **Night level (fixed, toolkit `efdf84e`):** the near terrain (pixel
  shader `c585d542…`) blends each pixel between lit, `(v0 + t0)·t2`, and
  "in shadow", `v1·t2`, which is dark blue. The blend factor is t0.a
  (baked floodlight mask, from the 1024×2048 atlas at 0x81118400) times
  t1.b. Stage 1 is a 512×512 Y16 shadow map at 0x80D20000 (format 0x30)
  that the game renders the rider and props into, sampled with
  SET_SHADOW_DEPTH_FUNC 6 (GEQUAL). We read it as colour from guest memory
  that never receives our depth, so it returned 0 and the whole level sat
  "in shadow". Depth textures now sample our own depth surface at that
  address and compare in the shader. 0x81F3FE00 turned out to be a
  32×64×32 3D volume (trees, some slopes), now uploaded as Texture3D.
  - The distant terrain (shader `d6ca92e0…`) fogs through a 256×256 ramp at
    0x80DA4000: alpha by distance/2087, near-black colour.
  - Its stage-2 texture 0x81114200 is a 32×32 all-transparent DXT1 that
    turns off a night tint (factor0 0x243748).
  - Tools used: `RECOMP_DRAW_DUMP`, `RECOMP_SKIP_PS`/`RECOMP_SKIP_BLEND`,
    and `RECOMP_GPU_PS_DEBUG` 13 (what each stage has bound) and 18 (each
    pixel shader in its own colour, matching the DRAWDUMP tag).

### Night-stage lights and audio break-up (fixed, 2026-10-01 evening)

- **Lights (toolkit `e4c81d6`):** floodlight glows and lens flares are
  gated by D3D visibility tests:
  - Begin pushes `0x817C8 1 1` (game code at 0x13A1CB); End (D3D
    0x31ADF0) pushes `0x817CC 0 <report>`.
  - Both were ignored, so flares drew through hills and the rider. They
    are now D3D11 occlusion queries.
  - GET_REPORT's parameter is `(slot & 0x0EFFFFFF) | 1<<24`, so with our
    report page above 16 MB bits 24-27 are address bits.
  - The report is completed at once with that slot's last count, because
    the title reads results a frame later than our GPU delivers them.
- **Audio (toolkit `65dc2e3`):** DirectSound traps the APU front end
  (SE2FE_IDLE_VOICE) until its ISR/DPC run. The frame thread used to emit
  silent sub-frames meanwhile: 224-sample holes, dozens a second. It now
  waits instead. The throttle also makes up lost time and steers by the
  XAudio2 queue depth.

### Mixbin downmix (toolkit `d038c75`, 2026-10-01)

The DSP is a stub, so the mixbins are folded to stereo on the host. Amped 2
routes:
- music to bins 0/1 (front), 3 (LFE, as loud as the fronts) and 4/5
  (back);
- 3D effects to 6/7 (crosstalk front);
- some voices to 2 (centre), active on the night stage;
- reverb sends to bin 10 (I3DL2), heavy on the night stage.

The old even/odd sum put centre and the reverb send left only and LFE
right at full level. The downmix is now ITU-style: centre and back at
-3 dB; LFE and the sends dropped. `RECOMP_APU_MIXDOWN=sum` brings back the
old fold.

### Music corruption and the whistle (fixed, 2026-10-02)

- **Music crackle/distortion in levels (toolkit `1ed18f9`).** DirectSound's
  critical section is KeRaiseIrql to DISPATCH, which on the console's one
  CPU excludes everything else. Here the game and XACT threads ran their
  `SET_CURRENT_VOICE` + `SET_VOICE_*` sequences on different cores at
  once, and SFX settings landed on the music stream voices: fmt
  0xA200E041, BA 0, EBO 0, still active, a constant DC from one ADPCM
  header sample. Fixed by the dispatch lock (`RECOMP_DISPATCH_LOCK=1`,
  the default): one guest thread at DISPATCH at a time. Level 2 (which
  also holds it across the timer's DPC passes) hitched, so it is opt-in.
- **Pad crash, same root cause.** XPP built a pad slot ten bytes off the
  handle it returned (see "Pad-handle race" below); the lock covers the
  thread-vs-thread half of that.
- **Whistle (toolkit `29a9870`).** Voices 0x40–0x43 loop one VP frame (32
  samples) of a buffer the GP DSP rewrites every frame; our GP is a stub,
  so they replayed stale memory, in one session the DSP program image.
  They are now silent (`RECOMP_APU_GP_READBACK=1` to hear them).
- **Physical numbering (toolkit `95c5fde`).** Ordinary memory is now
  64–128 MB physical, so it never shares a page number with the window.
- **Pad-handle race.** `diag/xinput_page0.bin`: the device pointer was
  written at 0x80000322 while the handle 0x80000289 expects it at +0xA3.

### GUI screens are registered natively (2026-11-07)

`PushMenu("<name>")` opens a screen only if default.xbe registers that name.
Static initialisers build one object per screen (for example MainCareer at
`0x003E378C`, vtable `0x00366688`, made by `sub_00289C60` through the base
constructor `sub_00212770(id, name, default control)`), and the GUI code
calls them by address (`sub_000FF040`, `sub_000FF9E0`). A scene whose three
files (`.scene`, `.sceneData`, `.actions`) exist but whose name has no object
is ignored: a new `Scenes/DevChallenges.*` in Shell.rui, and even an exact
copy of Options as `Options2`, never opened, wherever they sat in the
archive. The screen stayed on the old one, its list flown away, so A ran the
same item again. Found with title-screen probes (Start rewired to
`PushMenu`, `RECOMP_PAD_SCRIPT`, `RECOMP_GPU_SHOT_PRESENT`); the Options
control opened at once.

A mod that needs a screen of its own therefore reuses a registered one the
port never shows. The Xbox Live screens in Base.rui (always loaded) are the
candidates: the menu mod's MODS AND GRAPHICS is `Options_Online`, the
developer-challenge list is `PlayerFeedback`. Both classes override only
slots 6, 7, 28 and 29 of the base vtable `0x00356068`. A screen's class
can do its own work in those slots, so check a reused one on screen.

Note for tests: the game reads the pad whether or not its window has focus,
so a test run beside a game someone is playing gets their presses too.

### Starting a level and a drop point natively (2026-11-07)

What `StartDevChallenge(level, drop point)` (`src/recomp_manual.c`) builds on:

- **GUI command arguments.** A command is thiscall with one stack argument,
  the call: `[arg+0x88]` arguments, 12 bytes each from `[arg+0x84]`. A quoted
  one (`"LX2"`) has type 2 at +0 and its text as a String (`char *`) at +8;
  a bare number has type 1. Commands registered in `sub_00218140` (the shell)
  and in the game's own table (`LaunchGame` and the other `0x0010xxxx`
  handlers, registered around `0x00100235`) are all callable from any scene,
  shell or Base.rui.
- **The level.** Level Select's entries (`0x003E3600 +0x74`, `+0x78` of them,
  filled when the screen is pushed) hold the level's path at `+0x28`
  (`D:\LEVELS\LX2\`), its file at `+0x2C` (`LX2.LVL`), its code at `+0x3C`
  and the unlocked flag at `+0x1C`. `SelectLevel()` (`sub_001E0F50`) copies
  the file into the session `0x003AD748` with `sub_00020C30` (thiscall, the
  String pushed; also derives +0x10), sets the path (`+0x10`, `0x003AD758`)
  with `sub_00013800` (eax = source String, ebx = target), writes the
  session to Lua (`sub_000200B0`, ecx = session), sets
  `[[0x003ACD14]+0x94] = -1` and calls `[[0x003AD0DC]]` vtable `+0x58`.
  Its remaining work (marking the level's state "Available" in the career's
  `.levels`) is not needed to play. `LaunchGame()` (`sub_00102630`) only
  writes the session again and calls `sub_00023700([0x003ACD0C])`. The
  session's other fields (`+0x14` AniInfoFilename, `+0x18` CareerName ...)
  are already set by then, so a locked level loads like any other; checked
  from the title screen with a save where Laax 2 is locked.
- **The drop point.** The level's drop-point screen (Game.rui `DropPoint`,
  object `0x003CDF90`, vtable `0x003573D8`) fills its menu when pushed (slot
  6, `sub_0010BCB0`, `ret 4`). The level's drop points are in
  `[[[0x003ACDC8]+0x24]+0x58]`: `+8` array, `+0xC` count, `+0` current;
  each has its ID at `+0x4C` (char *) and its challenge at `+0x10`.
  `IsDebugOnly` ones are there but not in the menu. `ChooseDropPoint()`
  (`sub_0010DA50`) needs the screen's `+0x7C` (a float delay) at or below
  zero, takes the list's (`+0x3C`) selected item (`+0x24`), refuses a
  "Locked" item (`+8`), selects its drop point (`+0x20`) with
  `sub_000A2590` (ecx = the drop points, edi = the drop point), runs
  `$EndMenuForward` and hides the legends (`sub_00103E60` ... on
  `0x003CDA08`). Run right after the push, with the drop point lent to the
  selected item, it goes straight to the challenge's intro screen.
- **Leaving a run.** The pause menu is Resume, Restart Run
  (`RestartChallenge`), Choose New Run (`QuitChallenge`, `sub_0010F0F0`:
  back to the drop-point screen), Challenge Checklist, Recent Players,
  Options, Leave Mountain (`LaunchShellToMainMenu`, `sub_001022A0`). The
  end-of-run menu (`EndOfRunOptions`) has `EORQuitChallenge`
  (`sub_0010FE80`, drop points), `EORChangeMountain` (`sub_0010FEA0`),
  `EORLeaveMountain` (`sub_0010FED0`). `LaunchShellToCareerLevelSelect`
  (`sub_00102360`) sets `[[0x003ACD0C]+0x54] = 5`; when the shell starts it
  switches on that value (`0x00100B9B`, table `0x001013E4`): 5 pushes Main,
  MainCareer, LevelSelect, 8 Main, MainCareer, Portfolio, 6 Main,
  MainFreeRide. The pushes go through the GUI object's PushMenu, vtable
  `0x0036C868 +0x50` = `sub_002194B0` (thiscall, the name String pushed).
  A developer challenge leaves through `sub_00102360` from all of these
  (and from the drop-point screen when it comes back), and the PushMenu
  wrapper turns the LevelSelect push into `PlayerFeedback`, the list.
- **Progress states** (`sub_00031960`, table `0x00031AE0`): 0 Locked,
  1 Available, 2 Complete, 3 Improve, 6 New. A drop point's `+0x10` is the
  drop point's own progress record (state at `+4`), not a challenge.
- **Challenges.** Loaded when a run starts, not with the level:
  `sub_0004A700` (vtable `0x00347814`, thiscall, `ret`) calls
  `sub_0005C450` on `<L>_Challenges.lua`. A challenge object has its ID
  (String `char *`) at `+0x1C`, its progress record at `+0x38` (record
  `+0` points back; `+4` state, `+8` on complete), and `+0x4C` set when
  it can run. The record comes from the career's own `<L>_Progress.lua`
  (`sub_00031020` per entry; a missing entry parses as Locked and clears
  `+0x4C`), or, with no progress file, the default at `0x0005D855`
  (Available, Improve, 1, 2, `+0x34 = 0xFA`). The career is signed
  (`career.sig`): a hand-edited progress file hangs the load.
- **Progress entries in memory** (2026-11-11). The loader `sub_0005C450`
  runs `<L>_Challenges.lua` (`sub_00022CB0` at `0x0005C571`) and then the
  career's `<L>_Progress.lua` (`0x0005CFAB`), and looks up each challenge's
  entry by ID (`sub_000EAE50` at `0x0005D6F8`). A challenge the career
  doesn't list is read through the previous entry's leftovers (it loads, is
  left out, or crashes at `0x0005D786` on its "Parts"). Both files go
  through `sub_0014ED70` -> lua_load `0x000F3660` with luaL_loadbuffer's
  reader getS `0x000F3640` (cdecl `(L, ud, size *)`, `ud` = {text, size},
  handed out once), called through a pointer from luaZ_fill. The wrapper
  `amped2_lua_getS` adds, only while the challenges load, a second piece
  of text after a `Progress` file's own: an entry (Available, on complete
  Improve, one Available part) for each `DevChal<n>` of the challenges
  file that `Progress` lacks. The text goes to the header page at
  `0x00010C00` (XBE headers end at `0x00010B60`). The files on disk are
  not touched, and the game saves the entries itself, signed.
- **The intro/results card and the list's check** (2026-11-12). The
  PreRun card is a record of Strings at `[screen +0x184] + 0x94`, filled by
  `sub_0004C6F0` (Pro, kind 0xF at +0x48) and `sub_0004CF30` (photo shoot,
  kind 5), called from `0x00047C07` / `0x00047C47`: +0x00 title, +0x20 the
  player's name, +0x24 / +0x2C the labels, +0x28 / +0x30 the two boxes,
  +0x34 the yellow line under the header, +0x38 the player's status, +0x40 the challenge ID (the picture is
  the texture named by the string `<L>_<ID>`). Labels, boxes and ID are
  filled only in a loop over the level's `ProChal<n>` / `Sequence<n>`
  challenges. Every text key goes through the string-table lookup
  `sub_000B1E20` (eax = &key String, stack table `[0x0038CDF4]`, out;
  `ret 8`; `sub_000B2020` wraps it, stdcall table, &key, flag, edi = out).
  Its callers are direct calls, so it is a hand copy in `src/lua_probe.c`
  listed in `config/manual_functions.json`, with a probe
  (`amped2_devchal_key`) that gets the key and the stack pointer. During a
  developer challenge it swaps the title keys and, at the card's status
  lookup (return `0x0004CBCB` / `0x0004D1CB`, card at `[sp+0xB8]` /
  `[sp+0xBC]`), writes the record's fields itself (String helpers:
  `sub_00017830` empty, esi; `sub_0001EE70` assign, eax = &from, ebx = &to;
  `sub_0001A490` release, ecx). In the shell it swaps a won challenge's
  list item key to `DevChal_dev<n>_Won`. The list (PlayerFeedback,
  `Base.rui`) stays loaded; leaving the mountain reloads only
  `SharedShell.rui` and `Shell.rui`. So a fresh win retargets the item's
  text String: it finds the buffers holding the title by text and header,
  then the Strings holding them, and assigns the _Won text to each. The
  string table's texts are UTF-16 (`String` +0 points at the 16-bit text). The end card sets the stat-point note in the screen's
  text widget `[screen +0x64]` (screen = card - 0x94; text String +0x2C,
  shown when +0x50 is set; the game's setter is `sub_001202A0`) at its
  status lookup (return `0x0004C766` / `0x0004CFA6`); +0x34 is the yellow
  line under the header, not the box. The GUI fonts (`Base.rui
  Fonts/*.abc` metrics, 28-byte glyph records with an icon flag in the last
  dword; `Base.ruirr Fonts/*.xpr` atlases) have no check glyph:
  `dev_challenge.py` draws one, green, into the unused icon cell 0x1E.
- The career drop-point menu lists only plain drop points (type `+0x54`
  0, 4 or 9; `0x0010C205`) and the fixed IDs Sponsor1-3, PhotoShoot1-3,
  Pro1-3 (`0x0010C416` on). Challenge code also knows Pro challenges as
  "ProChal" + 1-3 (`0x0004CC3F`).
- **Skill points.** The end-of-run flow object `0x003AD688` (vtable
  `0x0034480C`; update `+0x54` = `sub_00018B40`, `ret 8`; flow `+0x20`,
  sub-state `+0x1C`, end-of-run state `+0x28`, the player at `+0x10`) runs
  the rewards in `sub_00017840` (state 2: skill points, 0: unlock
  messages). `sub_000469E0(ecx = player)` gives a point for each even value
  as the player's `+0x2DD` climbs to `+0x2DE`; `+0x2DE` is
  `NumScoreChalDone` from the career's `Progress` file (`0x0004A8B7`), and
  the career load sets `+0x2DD` to it (`0x0004AFBF`), so two score
  challenges make one point (REWARD_SCORESKILLPOINTS). The point shows as
  the "EarnedSkillPoints" message (`0x003E32D0`, points in `0x003E32C4`)
  and the SkillsPoints_InGame screen (`0x003E3208`, `sub_001D2A70`, ecx =
  `[player+0x170]`). The message callbacks `0x000166A0/B0/C0` set the
  state `0x003AD6B0` (= `0x003AD688+0x28`). The update runs only after a
  run really ends (flow 0, 1, 3, 4 ... 23 through the results; traced by
  hand, 2026-11-09): scripted probes that never finished a run never saw
  it. The sub-state `+0x1C` is the drop point's type: 0 runs
  `sub_00017840` (skill points), 1 (Pro) `sub_00017D60` (Pro rewards, no
  skill-point check). Rewards per challenge are data: a reward object at
  challenge `+0x18` (word type: 1 SCORESKILLPOINTS, 2 PHOTOSHOOTREPLAY,
  3 SPONSORSTUFF, 4 PROTAUGHTTRICK, 5 PROSKILLPOINTS, 6 PROBIOVIDEO ...;
  word RewardIndex; String RewardInfo), described by `sub_00066890`
  (challenge vtable `0x0034A424` slot 3).
- **Replay files** (as far as tools/mods/dev_challenge.py needs them).
  `.rpl`: 5-byte header `02 00 00 00 00`, then 20-22-byte records: position
  (three int16, 1/20 m; Y up, the drop points' coordinates), orientation
  (three int16), state sized by a flags byte, and the run's time as a
  float32 at the end (about 1/60 s apart); an 18-byte trailer. `.evt`:
  0x53-byte header, then events: float32 time, uint32 kind, and for kind
  10 (the pad) a uint16 length and that many bytes, kind 22 (a jump, with
  positions in m) 20 bytes, kinds 0, 2, 7, 11, 12 (tricks and states; 12
  per trick) 4 bytes. Cutting both to a time window and moving the times
  back to the run's start plays as a run of its own.
- **A challenge's win** shows on its part: the part's record (part at
  challenge `+0x24` vector, record at part `+0x18`) turns its
  StateOnComplete during the run, while the challenge's own record keeps
  its state until later.
- Calls into the game's own bodies from C push a dummy return address (the
  bodies pop it), and the generated function names (`sub_X`) link from
  `recomp_manual.c` without regenerating. Vtable slots and commands are
  reached through `recomp_lookup_manual`, so they can be wrapped there
  without a `sub_X_gen` regeneration.

### Known toolkit issue (for upstream)

The lifter emits immediate shift counts unmasked: `shl ecx, 0x32` becomes
`ecx << 0x32` (C4293, undefined behaviour), where x86 masks the count to 5 bits
(`0x12`). The 8 hits here are all in data decoded as code in the last chunk
(`recomp_0057.c`), so they are harmless for Amped 2. The same lift on real code
would be wrong.
