# RE-Amped2: project plan

**Goal:** a native Windows build of *Amped 2* (USA disc since 2026-10-07; the EU
one works too; `0x4D530041`) that plays
the whole game at least as well as the original Xbox. Once that works, it
becomes a moddable base: higher-resolution rendering, AI-upscaled textures,
and new content.

**The one rule of this plan:** no mod work (Phases 6–9) starts before
milestone **M4 "Playable"** is met. The only exception is keeping the
already-written asset toolkit (`tools/assets/`) and the texture-pack
format consistent. Mod features on a runtime that can't draw a frame
can't be tested, and they grow the surface area we have to debug.

**Update (2026-12-04): the roadmap for the next major version** is
Phase 32. The maintainer's decisions: the PS5 (Phase 14) and a Vulkan back
end (Phase 22) are wanted; RecompLauncher's leaderboards replace our own
online scores (Phase 26); there will be no practice save state (Phase 24),
because it would help cheat achievements and leaderboards; Xbox Dev Mode
(Phase 13) and a mods loader in RecompLauncher are on hold. Toolkit
upstream syncs happen by hand when a newer xboxrecomp brings a clear
benefit, not on a schedule.

**Update (2026-11-04): HD movies in the installer.** The movie pack (HD
copies of the movies, made on the player's PC) is now an opt-in installer
option. The installer downloads pinned FFmpeg and Real-ESRGAN releases with
the player's consent, then converts the movies in the background after the
install (`installer/README.md`). The recipe now works in batches (about 2
GB of work space instead of 13 GB) and keeps each frame's exact time.

**Update (2026-10-30, late): the regression suite runs** (Phase 16;
`tools\suite.ps1 -Quick` in about 4 minutes). On its first day it found
two things: the intro movie has played at about 0.4x since the v0.16
merge (fixed 2026-11-03), and an intermittent stutter in ML1. level2 (it needs a fixture
save) and the soak are left.

**Update (2026-10-30): v0.2.1 released on toolkit v0.16.0; the suite
next.** Both PRs are merged, and `amped2-fixes` is on upstream v0.16.0. The
user has played the installed 0.2.1 at length: no music dropout, no audio
issues, no hitches they could notice. That closes Phase 15. Next comes
Phase 16 (the suite), which Phase 17's last checks and v0.3.0 wait on.

**Update (2026-10-28): Phase 15 done; the toolkit sync next.**
- Test runs are isolated and safe to run next to the player's game.
- Every run keeps a coverage list of reached guesses.
- A crash leaves a report (minidump, guest chain, log).
- The log and F3 name the build.

At the user's request the toolkit sync (Phase 17) comes before the suite
(Phase 16).

**Update (2026-10-26): next phases.** v0.2.0 is released. The user is
testing a full career to the end and the Legend challenges. The work next
to that is Part D (Phases 15–20):
1. test isolation and coverage logs;
2. a regression suite;
3. the toolkit sync to upstream v0.16.0;
4. v0.3.0;
5. split-screen (optional);
6. offline content tooling.

Bugs from the testing come first.

**Update (2026-10-07): USA disc, HD widescreen, in-game PC settings.**
- **Source.** The USA disc is the source now; the EU one still works.
  Both XBEs are the same build apart from the EU rip's media patch.
- **HD.** The game's own 1280x720 16:9 mode is on by default (toolkit
  video-flag fixes, `RECOMP_VIDEO_MODES`), with 16x anisotropic filtering.
  21:9 dropped.
- **Mods.** The string table is decoded, so mods can add text. The main
  menu has "QUIT GAME", and Options → Game Options has WINDOW and
  RESOLUTION, saved to `amped2.ini`.
- **M4.** The clean-checkout build is ticked.
- **Evening.** Done: the texture-pack runtime hook (7.3), FXAA (7.4),
  `mods.json` mod packs, and the F3 debug overlay. The full AI-upscaled
  pack is being built.
- **Next:** ~~more guest memory~~ (done 2026-10-08, `[Game] Memory=128`);
  the free camera; ~~loose-entry overlays~~ and ~~gameplay-script
  overrides~~ (done 2026-10-08).

**Update (2026-10-03): M4 "Playable" reached; Part B (mods) starts.**
The user called M4 after playing every unlocked level, Career, Free Ride,
the sponsor, photo and Pro challenges and sk8 runs, with movies and
sound. Legend runs unlock only once the whole game is completed, so
they are a long-term check. Hiccups found later get fixed as they come. Still open
from the M4 list, kept as follow-ups: a full career to the end, long play
with the dead-voice fix (`c79483a`), in-game movies, and the
clean-checkout build check. First mod work: the menu changes below
(Phase 6).

**Update (2026-10-02, afternoon): the movies play.**
- **FMV.** The boot movies (MGS, XSN, Intro) play with sound and lead to
  the title screen, on by default (`PlayMovies=0` skips them). XMV needed
  D3D's vblank count to move, the TV field pin at port 0x80C0 (the lifter
  now lifts port I/O), the PVIDEO overlay drawn, and PVIDEO_STOP honoured
  (toolkit `1c3c3d4`, `c260dd4`). In-game movies are untested.
- **Sound after long play.** Dead voices left linked in the APU's voice
  lists slowed the APU to a third of real time, and the game with it. DPCs
  now hold the dispatch lock, and traps are serviced at once (`c79483a`).
  Under test; [HEALTH] counts "idle voices linked".

**Update (2026-10-01, overnight): menu rider, in-game state and crackle fixed.**
- **Renderer.** The menu rider is drawn with cube maps and the dot-product
  texture modes (`856bc12`). The pushbuffer walker finishes methods split
  at PUT (`1265dee`). It now runs the ring from a GET pointer and follows
  every jump, wraps included (`58ef72d`), which ends the garbage state and
  the terrain without ground. 240 s in ML1 with pause/resume: no bad state,
  no crash, 58 fps.
- **Sound.** Voices are resampled to their pitch (`0970b90`), so the
  crackle on APU frame boundaries is down 99%.
- **Soak.** 60 minutes in ML1 at 2x internal resolution with constant
  pause/resume: no crash, no bad state, 59.2 fps, memory flat (`soak7`).
- **Settings.** `amped2.ini` beside the exe: window size, borderless (F11),
  render scale 1-8x, WASD or custom key bindings, dead zone, volume.
- **Open:** the loading screen is black (its textures' memory is zero),
  FMV needs the NV2A video overlay, and resyncs come from the fence mirror
  being ahead of the walk (docs/DEVELOPING.md, Bring-up notes).

**Update (2026-09-30, night): sound works and ML1 holds 60 fps.**
- **Sound.** The sound-heap out-of-memory was a lifter flag-join bug in
  XACT (toolkit `59854f9`). The freeze that followed was the APU spinning
  on a dry stream voice (`3ec97f7`). The APU now reads the right memory by
  default, and in-game sound plays throughout. The soundtrack plays too:
  directory listing with an empty pattern was broken (`0bfd7ab`).
- **Frame rate.** Paced ML1 is a locked 60.0 fps, 600 flips in 10.00 s,
  even with a cold shader cache (`c6b2d5e`, and async stderr in `main.c`).
  The hitches came from logging on hot threads and from compiling shaders
  on the render thread.
- **Soak.** 45 minutes in ML1 with no crash, no out-of-memory and no
  freeze, at 60 fps with the soundtrack cycling (`soak6`). FMV is still
  black (docs/DEVELOPING.md, Bring-up notes).

**Update (2026-09-29, evening): the D3D11 GPU backend is in** (toolkit
`0894af8`, the default via `RECOMP_GPU=d3d11` in `main.c`). Vertex programs
and register combiners are compiled to HLSL; textures, render targets and
depth live on the GPU. The front end runs at 60–90 fps and level ML1 at
**about 46 fps** (was 1.6), on the RTX 2070. Flips now wait for a 60 Hz
vblank. **The level-load failure is fixed** (`8619c99`). Per-read logging made a
front-end character take 11 s to load, and leaving the menu destroyed its
heaps mid-load; 4/4 loads now reach ML1. **The rider renders whole** (`199e772`): the pushbuffer walker now follows jumps and calls out of the ring, and **fog** is in (`11b3279`). Next: shadows,
presenting to a swap chain with upscaling, and cheaper per-draw state.

**Update (2026-09-29, later afternoon):** lit models render (packed
normals, `e1950c6`), and the executor is about twice as fast (`6cc0668`),
at roughly 1.6 fps in game. That's the ceiling of the single-threaded
software renderer: the game waits on it. **Next decision: a GPU
backend.** Vertex programs → HLSL, combiners → pixel shaders, texture
upload/swizzle/DXT, render targets and depth on D3D11. The toolkit's
`src/nv2a/nv2a_pgraph_d3d11.c` is a 653-line 2D-menu prototype for
another title, not a base for this. The alternative is a multi-threaded
software path with predecoded vertex programs, which is cheaper but
probably tops out at a few fps.

**Update (2026-09-29, afternoon):** with register combiners and four
texture stages in the executor (toolkit `662ddaf`), **the front end and
level ML1 render like the game**: the logo and snow backdrop, the rider
portraits, and in game the snowy slopes, forest, lifts, sky, HUD and
CHALLENGES panel (`diag/comb_menu_sheet.png`,
`diag/comb_game_sheet.png`). Still open: the rider model draws black,
sky-strip tearing, fog, shadows (the depth-only pass isn't sampled yet),
and speed (software rasteriser).

**Status (2026-09-29, midday):** Phase 3 started. **The game is
in a level.** An unattended walk (START+A pulses, fresh save) goes from
the title through the front end, which renders correctly with no stacking,
to career save, RIDE!, the LOADING screen, and into **level ML1**. There
the 3D world renders: trees, lift towers, mountains, the in-game
CHALLENGES panel and the score HUD (`diag/ingame1_sheet.png`). It runs
10 minutes with no crash. What's still wrong in-game: the snow terrain
draws black, there are depth/alpha glitches, and one function
(`0x001C8C20`) is still unresolved. Details in `CHANGELOG.md`.

The three fixes that got here:
- the lifter's `lahf` after `ucomiss` (the menu camera),
- contiguous memory kept off physical page 0, where XAPI's USB driver
  lives,
- the executor honouring `SET_COLOR_MASK`, so a depth-only pass no
  longer paints page 0.

---

## Milestones

| # | Milestone | Meaning | Phase |
|---|---|---|---|
| M0 | Builds & boots | Exe builds and reaches guest code | 0 ✅ |
| M1 | First frame | Anything guest-rendered is presented to the window | 1 |
| M2 | Menus | Legal screens → title → main menu, navigable with a pad | 2 |
| M3 | On the mountain | One level loads and the rider can be controlled | 3 |
| **M4** | **Playable** | **Career run on every level, audio, saves, no crash** | 4–5 |
| M5 | Mod framework | Loader, asset overrides, hooks, config | 6 |
| M6 | HD | Resolution scaling, widescreen, texture pack in-game | 7 |
| M7 | New content | First custom character and remixed level | 8 |
| M8 | Release | Distributable patch or launcher, no game data | 9 (v0.2.0 tagged 2026-10-25, v0.2.1 built 2026-10-30) |
| M9 | Safety net | Isolated test runs, coverage logs, regression suite | 15–16 |
| M10 | Current toolkit | `amped2-fixes` on upstream v0.16.0, suite green | 17 |
| M11 | v0.3.0 | Sharp fonts and optional HD textures at install, unstretched menus | 18 |

---

## Part A: Get the game up and running

### Phase 0: Foundation ✅ (done 2026-09-28)

- Extract the disc; parse, disassemble, identify, ABI-analyse and name the
  functions (Ghidra FidDb); lift to C (14,714 functions, 59 chunks).
- CMake/MSVC build (VS 2026), `tools/regen.ps1`, `tools/diag.ps1`,
  watchdog and thread sampling.
- Fixes so far: 3 seeds (`0x00254825`, `0x00259939`, `0x0031CB60`) and a
  native `memmove`.

### Phase 1: First frame (M1)

**Problem:** after D3D init the main loop in `sub_001455C0` polls a shared
value under `RtlEnter/LeaveCriticalSection` and never moves on.

Work items, in order of likelihood:

1. **Find what the loop is waiting for.** Disassemble `sub_001455C0` in
   Ghidra and name the global it polls. Then find every writer of that
   global (Ghidra xrefs). The writer tells us which thread, ISR or
   callback is missing.
2. **GPU interrupts and vblank.** Check that the vector-3 ISR at
   `0x003220C0` (connected via `KeConnectInterrupt`) actually runs with
   `RECOMP_VBLANK`, and that its DPC runs as well. D3D8LTCG's `Present`,
   `BlockUntilIdle` and fence waits depend on it. Compare against
   `docs/technical/d3d8ltcg-device-context.md`.
3. **Threads.** Diff `sample_threads` against the expected set: main, the
   worker at `0x00259939`, and any audio, streaming or loader threads.
   Seed any start routine that never runs.
4. **Quiet probe failures.** Walk the D3D, DSOUND and XACT init return
   values. A failed `CreateDevice`-style call that the title ignores
   usually shows up later as a wait like this one.
5. **Pushbuffer execution.** With `RECOMP_PB_EXEC=1`, confirm the NV2A
   translator handles the methods in the first three submits (clear,
   surface setup) and that a `Present`/flip shows up.
6. ~~Look into the `recomp_0020.c` compile stall (31 min)~~. Done
   2026-09-29: `sub_00148D80` is compiled unoptimised through
   `config/no_optimize.txt`, and a full rebuild takes ~7.5 min.

**Exit criteria**

- [x] The main loop leaves `sub_001455C0` (2026-09-29: the stall was
      downstream failures, now fixed; boot reaches `app->Run()`)
- [x] At least one `Present` or flip reaches the host swap chain (D3D11 swap chain, 2026-09-29)
- [x] The window shows a guest-rendered image (the legal or splash screen)
      (2026-09-29: title splash, `RECOMP_FB_WINDOW`)
- [x] The finding is written up in the bring-up notes (docs/DEVELOPING.md)

### Phase 2: Frontend and menus (M2)

- **Rendering correctness:** the UI's NV2A combiner and vertex shader paths
  (`docs/technical/nv2a-shaders.md`), texture formats (DXT1/3, swizzled
  A8R8G8B8/L8/A8), alpha blending, and render-to-texture if the UI uses it.
- **Input:** XInput to Xbox pad mapping; the pad is detected at the "press
  Start" screen (`RECOMP_PAD_PRESS` for automated runs).
- **Storage:** `UDATA`/`TDATA` save paths, `TitleImage.xbx`, and a
  `NtFsControlFile(0x90020)` stub that returns success rather than
  `0xC00000BB` if the title needs it. Trace the one failed
  `ERROR_PATH_NOT_FOUND` open.
- **Online:** stub the Xbox Live paths (XONLINE, XNET, XVOICE) so the
  menus don't wait on a network sign-in. Force-return where needed.
  *(2026-09-29: `XNetGetTitleXnAddr` now reports NONE via
  `config/force_return.txt`, which removed the post-splash deadlock.)*
- **FMV:** decide whether XMV plays (`tools.xmv`) or is skipped for now.
  Skipping is acceptable for M2. *(2026-09-29: skipped by default.
  2026-10-02: XMV plays, on by default; see docs/DEVELOPING.md "FMV".)*
- ~~**Front-end rendering:** the executor drew the UI squashed into the
  top-left.~~ Done 2026-09-29: vertex-program interpreter
  (`src/kernel/nv2a_vp.c`), viewport constants, general blending, texture ×
  vertex colour. The title screen renders cleanly. Still missing:
  fixed-function T&L (some batches run in mode 0x4), per-vertex (Gouraud)
  colour, multi-texture, register combiners, depth.
- ~~**Input:**~~ Done 2026-09-29: USB wired in `main.c`, the toolkit's
  bus-address fix, and seeds for the XPP class-driver and report routines
  (`0x003306DF`, `0x0032FC8B`). START is read; the menus navigate.
- ~~**Menu camera.**~~ Done 2026-09-29 (toolkit `2cc2ee3`). It wasn't an
  ordering problem: `lahf` after `ucomiss` was never lifted, so
  `sub_000BD8E0` decided at random whether a node's position was set.
- ~~**Level-load crash.**~~ Done 2026-09-29 (toolkit `4d01c4d`,
  `94b15ac`). A depth-only pass painted physical page 0, where XAPI's
  USB driver keeps its structures.
- ~~**In-game rendering: black terrain.**~~ Done 2026-09-29 (toolkit
  `662ddaf`): register combiners and texture stages 0–3. `0x001C8C20`
  seeded.
- **In-game rendering (next):**
  - the rider draws black: check its combiner inputs, likely lighting
    in V0/V1 or a stage mode that isn't modelled;
  - fog (the FOG register is taken as factor 1);
  - shadows (the depth-only pass as a texture: shadow compare);
  - fixed-function mode `0x4` batches (the shadow pass);
  - speed.
- ~~**Depth, Gouraud, perspective, alpha test in the executor.**~~ Done
  2026-09-29 (toolkit `95eb12b`). Fixed-function T&L (mode `0x4`) and
  register combiners are still open.
- **Menu rendering: 3D in the executor.** The streaks are fixed
  (near-plane clipping). The remaining problem is menus stacking over one
  another. The title clears colour only a few times a run and relies on a
  3D background to cover each frame. It needs, in order: a depth buffer
  (NV097 zeta surface, depth test/func, Z clears), fixed-function T&L for
  execution mode `0x4` batches (composite matrix, `0x0680`), per-vertex
  (Gouraud) colour and perspective-correct UVs, then register combiners
  (`0x0A60`…) and multi-texture. The alternative is bringing up the
  toolkit's D3D11 PGRAPH translator (`src/nv2a/nv2a_pgraph_d3d11.c`) and
  feeding it the vertex-program interpreter's output. That's bigger, but
  it's the path to in-game rendering at speed.

**Exit criteria**

- [x] Legal → splash → title → main menu with no manual steps
      (2026-09-29: splash → title automatic; START reaches the menus,
      which render correctly since the lahf fix)
- [x] All top-level menus open and close with a pad
      (2026-10-02: the user plays career, challenges and events from the menus)
- [ ] No unresolved indirect calls reached in the frontend
      (2026-09-29: only `0x002C8DAD`, XNET, deliberately left unseeded)

### Phase 3: In-game (M3)

- Level loading: `Levels/*/*.pgf` geometry, `.trees`, lightmaps, and the
  streaming thread, if there is one.
- Character loading (`Characters/**`), skeletons and `.ani` animations,
  including the skinning path in the vertex shaders.
- Physics and x87 precision: board and snow physics are float-heavy, so
  check the lifted x87 code against xemu for drift (conformance tests,
  `docs/technical/conformance-testing.md`).
- The Lua 5.0 beta VM runs game scripts. Confirm that script-driven events
  (challenges, photographers, sponsors) fire.
- Camera, the HUD (`GuiPackages` HUDs), and the replay system.

**Exit criteria**

- [x] One level (the first career level) loads and renders (ML1, 2026-09-29)
      (2026-09-29: ML1 loads, runs and renders on the GPU at about 46 fps;
      no fog or shadows yet)
- [x] The rider can be controlled, tricks register, the score works
      (2026-10-02: user play, styled tricks score extra points)
- [x] The run can be finished and exited back to the menu
      (2026-10-02: competitions won, challenges completed, menu and back)

### Phase 4: Complete systems

- **Audio:** DSOUND and the APU/DSP, XACT (`XACTENG`), and WMA decode
  (`WMADEC`) for the soundtrack. Custom soundtrack support is optional.
- **FMV:** XMV playback of `Movies/`.
- **Saves:** career save and load round-trips, and profile handling.
- **Every level:** every mountain loads (`AU`, `BK`, `BR`, `HD`, `LX`,
  `ML`, `NZ`, …), along with every game mode, splitscreen multiplayer and
  character creation (`NewCareer*`).
- Hit every remaining `RECOMP_UNIMPL` in live code, and every unresolved
  call target (109 are stubbed now) that is reached.

### Phase 5: Stability and performance (M4, **Playable**)

- A full career playthrough with no crash and no soft-lock.
- A frame-pacing target of a locked 30 or 60 fps (as on Xbox) with no
  stutter on the RTX 2070 laptop. (2026-09-30: ML1 is locked at 60 after
  loading. Level loads still hitch, and other levels are unmeasured.)
- Faster builds: hot-rebuild a single chunk, and `/MP` tuning.
- Fix the lifter's unmasked immediate shift count (C4293) upstream if any
  real code turns out to hit it.
- Record known issues in the README (player status table).

**M4 exit criteria (the gate for Part B)**

- [x] Every level and mode can be played start to finish
      (2026-10-03, by the user's call: every mode reached plays; a full
      career run to the end is still a follow-up)
- [x] Audio, music and FMV work
      (2026-10-02: audio and music work in play after the dispatch lock,
      toolkit `1ed18f9`. The boot movies play with sound, `c260dd4`.
      Still to confirm: in-game movies, and long play without the
      dead-voice slowdown, `c79483a`)
- [x] Saves persist across restarts
      (2026-10-02: career progress, level 4+ unlocks kept across many sessions)
- [x] 60 minutes of play with no crash (`soak7`, 2026-10-01: ML1 at 2x with scripted pause/resume, 59.2 fps, memory flat at ~500 MB)
- [x] The build reproduces from a clean checkout plus the user's own disc
      (2026-10-07: fresh clones of amped2 and xboxrecomp, the USA disc
      unpacked with xdvdfs, `regen.ps1`, configure, build, boot to the
      title. It first failed to link: `src/lua_probe.c` called a
      Ghidra-only name, which a checkout without the cached Ghidra export
      does not have; fixed by pinning the sub_ name. The menu mods are a
      separate, optional step, `py -3.10 tools/mods/menus.py`)

---

## Part B: Mods (only after M4)

### Phase 6: Mod framework (M5)

The base every later mod builds on. None of the later phases should need to
touch generated code directly.

- **More memory (user request, 2026-10-01).** The guest has the retail
  layout: 64 MB of low RAM (heap about 48 MB) plus a separate 64 MB
  contiguous window. Mods with bigger textures and new content will want
  more. The model to copy is the debug kit's 128 MB, which emulators such
  as xemu also offer (xboxdevwiki "Memory"), or 256/512 MB for CPU-only
  data placed above the hardware-visible range. Constraint: the GPU and APU
  get physical addresses from `MmGetPhysicalAddress`/the contiguous
  allocator, so anything they read must stay in the RAM range they map;
  `g_xbox_phys_lowram`, `guest_ok` in the D3D11 backend and
  `xbox_ContiguousAllocatedBytes` all assume 64 MB today. Not needed for
  M4: the level-2 out-of-memory was a leak (`fbf31f2`).
  **Done (2026-10-08), opt-in:** ini `[Game] Memory=128` (toolkit
  `RECOMP_GUEST_RAM_MB=128`, `db4b7bd`) gives a debug kit's layout: heap
  48 → 112 MB, contiguous window 64 → 128 MB. The game sizes its graphics
  pool by probing from 60 MB down in 8 KB steps (`0x0013A181`); at 64 MB it
  settles at ~48 MB after 1571 failed tries, at 128 MB it gets the full
  60 MB first time. More than 60 MB would need the pool code reversed.
  Verified in ML1 at 60.1 fps, and with `RECOMP_TEST_HIGH_MEM=1` (every
  guest allocation above 64 MB). That test found the fixed DSP-ack address
  (`0x8106C810`) moving with the allocation order; a hook on the mailbox
  (`sub_00292F33`) now registers it at runtime.
- **Virtual file system overlay. Done (archive level):** the path layer
  reads `mods\build\game\` over `game\` (toolkit `RECOMP_OVERLAY_DIR`,
  ini `Mods`), and recipes in `tools/mods/` rebuild whole archives from
  `mods/overrides/` with the asset toolkit's `repack`. ~~Still open: loose
  entries served without a repack.~~ **Done (2026-10-08):**
  `mods\loose\<archive>\<entry>` (and a pack's `loose\`) are merged at
  start-up into `mods\cache\loose\<archive>` over the archive the game would
  read, first in the overlay order, cached until a source changes
  (`src/mod_loose.c`). Verified with a loose `StringTable.dat` in `Base.rui`
  (main menu showed the new label), the cache reused, and removed when the
  loose folder went away.
- **Mod loader and config.** A `mods/mods.json` (or TOML) with enabled
  packs, load order and per-mod settings; a user-facing `amped2.ini`
  for graphics and input options. **`amped2.ini` done** (display, input,
  audio, game, advanced; Game Options writes back to it); `mods.json`
  with several packs and a load order is still open.
  **`mods.json` done (2026-10-07):** `{ "packs": ["a", "b"] }`, first
  wins; each pack is `mods\packs\<name>\` with `game\` (file
  overrides) and `textures\` (DDS), ahead of the tools' default
  folders. The toolkit takes `;`-separated lists in `RECOMP_OVERLAY_DIR`
  and `RECOMP_TEXTURE_PACK`.
- **Hook points. Done:** in `recomp_manual.c`, define `sub_X` and declare
  `extern void sub_X_gen(void);` to wrap a guest function. The recompiler
  then emits the original as `sub_X_gen`, so code runs before and after
  it (examples: the QuitGame registration, both Game Options wrappers,
  XInput). Add the address to `recomp_lookup_manual` when the function is
  reached through an indirect call. A function another file calls by name
  must be mentioned in `recomp_manual.c`, or the naming pass may rename it
  (see the clean-checkout fix, 2026-10-07).
- **Lua script overrides. Done for GUI scenes:** the game's Lua loads
  plain source as readily as bytecode, so decompiled and edited scenes go
  back through the overlay as source (the menu mod). **Gameplay scripts
  done (2026-10-08):** a decompiled `GameInfo.res` `TrickInfo.lua` as a
  loose entry is compiled from source (a marker error at its line 580 was
  reported from `D:\GameInfo\TrickInfo.lua`), and an edited one (flip base
  score 2500 → 25000) runs into ML1 with no Lua errors. The game caches
  `gameinfo.res` on its cache partition and re-copies it when it changes.
  The script Lua has no `error`. Not shown in game yet: the effect of a
  changed value (the scripted test run does no tricks).
- **Menu changes (user request, 2026-10-03)**, the first users of the
  overlay, script overrides and hook points:
  1. Hide "Multiplayer" from the main menu (`Shell.rui`
     `Scenes/Main.scene`: the `Items`/`TextIDs`/`HelpTextIDs` lists).
  2. A "Close game" item at the end of the main menu: a new action name
     caught by a native hook on the game's GUI action dispatcher.
  3. "Options" → "Game Options" (`Base.rui` `Scenes/Options_Game.scene`)
     gains the non-advanced `amped2.ini` settings, read from and written
     back to the ini, applied live where possible. **Done (2026-10-07)
     for WINDOW (live) and RESOLUTION (after a restart).** The screen has
     six visible rows; a seventh scrolls the list, and the value boxes
     stay bound to their slots, so further settings need a second page or
     a fix to the list's combo binding. Volume and rumble already have the
     game's own Audio and Vibration options; dead zone, movies and the
     picture format stay ini-only for now.
  1-2 done (2026-10-03); the QUIT item has its own label "QUIT GAME"
  since the string table was decoded (2026-10-07).
  4. **(user request, 2026-10-08)** "Options" renamed "Options and Mods";
     its CREDITS and XBOX LIVE OPTIONS items hidden; a MODS item added,
     the Xbox Live options screen reused with MOD PACKS and TEXTURE PACK
     rows (`[Game] ModPacks`, `TexturePack`). The mouse cursor hides over
     the game window until the mouse moves (toolkit `fb_present.c`).
  Scenes are compiled Lua 5.0 beta tables; the exe carries Lua's text
  parser, so replacements can likely be source. Strings: `Base.rui`
  `StringTables/<lang>/StringTable.dat`.
- **A debug overlay** (Dear ImGui): FPS, the loaded mods, texture-pack hit
  and miss counts, and a free camera. **Done without ImGui (2026-10-07):**
  F3 (or `RECOMP_GPU_HUD=1`) shows fps, the game's size and scale, FXAA
  and anisotropic flags, texture-pack hits and misses, and the active file
  overlays, drawn with GDI text over the presented frame. ImGui would be a
  third-party download, and the free camera needs game-side camera hooks;
  both are still open.

### Phase 7: Graphics upscaling (M6)

In order: the cheapest win first, and the ones that affect gameplay last.

1. **Internal resolution scaling. Done** (toolkit `RECOMP_GPU_SCALE`, ini
   `RenderScale` 1-8, in-game Game Options RESOLUTION 1x-4x): 3x of the
   720p mode is 3840x2160 at ~58 fps in ML1.
2. **Widescreen 16:9. Done (2026-10-07).** The game has its own 1280x720
   widescreen mode, with the HUD at the edges and the menus laid out for
   it. It was hidden because the toolkit reported the video flags in the
   wrong bits; `RECOMP_VIDEO_MODES` (default `480p,720p,widescreen`) turns
   it on. Verified in ML1 at 3840x2160 (RenderScale 3), 58.6 fps. Wider
   formats (21:9) are not wanted (user, 2026-10-07).
3. **AI-upscaled texture pack.** **Runtime hook done (2026-10-07):**
   toolkit `RECOMP_TEXTURE_PACK` loads `mods\texture_pack\<key>.dds`
   (any size, BC1-3/BC7/32-bit, own mips) in place of the original; the
   key the runtime computes matched the asset toolkit's for 32 of the 33
   textures up to the main menu (the other is built at run time), and a
   2048x2048 recoloured jacket showed up in game. `RECOMP_TEXTURE_PACK_MISSES`
   lists keys the pack lacks. **Pack built (2026-10-07):** 3376 textures
   (ultrasharp-4x, lightmaps/tiny ones Lanczos), BC7, 4.8 GB in
   `mods/texture_pack`, about an hour on the RTX 2070. In ML1: 229
   replaced, 22 not covered, 59.2 fps, no visible artifacts. **Misses
   resolved (2026-10-08):** they were not missing textures. The game draws
   menu and loading-screen textures after freeing them, when the pool's
   free-list header has replaced the first 16 bytes (a pointer, so a new
   key each run). The runtime now matches DXT textures by the rest of the
   top mip (toolkit `bd652ed`, `tails.txt` from `tex-pack`); the loading
   screen shows its upscaled art for the first time. Left: four fonts (by
   design), a 1x1 fill, one 0x3C texture, and a few textures drawn after
   their memory was reused. `RECOMP_TEXTURE_PACK_DUMP` + `tex-misses` add
   genuine run-time textures to a pack. Open: hand edits; a faint seam
   between the title screen's background tiles (also without the pack).
   Original plan: add the runtime hook the asset toolkit
   already targets: on texture create, key =
   `crc32(top mip)_WxH_fmt`, and load `mods/texture_pack/<key>.dds` (BC7,
   full mips) into host VRAM only. Pipeline: `tex-export` → `tex-upscale`
   (Upscayl, `ultrasharp-4x`) → hand edits in `mods/textures/edit/` →
   `tex-pack`. Needs a hit and miss report, plus a dump of missed keys to
   catch textures created at runtime.
4. **Anti-aliasing and filtering:** MSAA or SMAA and 16× anisotropic
   filtering. **Anisotropic done (2026-10-07):** `RECOMP_GPU_ANISO`, 16 by
   default (ini `Anisotropic`), on mipmapped, linearly filtered textures
   only; 58.3 fps with and without it in ML1. **FXAA done (2026-10-07):**
   `RECOMP_GPU_FXAA`, off by default (ini `FXAA=1`), in the final blit;
   `RenderScale` 2 and up already supersample. MSAA/SMAA not pursued:
   every render target would need multisampled copies and resolves.
5. **Optional extras:** higher-precision shadows, a higher LOD distance,
   60 fps or an uncapped framerate. Needs the game timestep to be
   separated from the frame rate first, so it goes last and needs its own
   physics check.

**Exit criteria:** 4K 16:9 with the full texture pack and no visual
regressions on any level, at a steady framerate.

### Phase 8: Additional content (M7)

Built from existing parts first, then new assets.

- **New characters.** Use the `NewCareerParts` system: new part and
  texture combinations, then new meshes once the `.pgf` mesh half is
  decoded. Then new `.tmap` and `.ani` entries, and a pro rider slot
  through the script overrides.
- **Level remixes.** Rearrange objects, rails, jumps and challenges using
  the level scripts and object placements on existing mountains. New
  lighting and time-of-day variants come after that.
- **New challenges and modes:** script-driven goals, photographer and
  sponsor tasks, score attack.
- **Music:** add tracks to the soundtrack list (WMA or a host decoder).
- **Tooling needed first:** decode the `.pgf` mesh block, the `.ani`
  format and the level object placement format. Add round-trip tests for
  each: decode, re-encode, then byte-compare the output with the input.

### Phase 9: Release (M8)

- Distribution **without any game data**: the user supplies their own disc
  image. The installer or launcher extracts it, verifies hashes, builds or
  applies the recomp, and drops in the mod packs.
- Mod pack format and docs for other modders.
- License check: xboxrecomp's license, third-party tools (texconv, unluac,
  Upscayl models) and their redistribution terms.
  - [x] 2026-10-25: RE-Amped2 is MIT (`LICENSE`). `NOTICE.md` covers the
        disclaimer, the Game Content Usage Rules notice for the art and the
        third-party list. The xdvdfs and unluac licence texts are in
        `licenses/`, and every install writes them, the toolkit's licences
        and its LGPL text to `licenses\`. The installer's footer links them.
        texconv and the Upscayl models aren't shipped.
  - [x] 2026-10-25: the installer installs no build tool without consent.
        `ConsentDialog` lists each tool with its licence terms, and only the
        approved ones are installed.
  - [x] Wordmark (2026-10-25, user): a new design inspired by the original
        logo, with a similar but redrawn font, different colours and added
        effects. It is not the game's logo, which the Game Content Usage
        Rules forbid in a fan item's logo. Keep it that way: redraw rather
        than trace or cut letters from the original.
  - [x] 2026-10-25: Patreon removed everywhere (the user disabled it, to
        leave no grey area). Feedback goes to GitHub Issues
        (`Links.Issues`), and new versions to Releases.
- **RE-Amped2 branding** (docs/DEVELOPING.md "Branding"). In the pack: title logo
  `ampedLogo`, the 4 boot splashes, `Logo_Amped2`, course banner
  `Banneramped2`, `RegisteredTradeMark` (blanked), the level loading screen
  (splash art, controller pictures and labels blanked, "LOADING ..."
  stays), and the six font atlases. Masters in `branding/drafts/`, built by
  `tools/branding/build.py`.
  - [x] Final wordmark: the user's reconstruction of the R and E, made
        transparent by `tools/branding/unblack.py` (2026-10-08).
  - [x] Icon: `branding/RE-Amped2.ico` for the installer, the shortcut and
        `RE-Amped2.exe` (resource + window class icon, toolkit) (2026-10-08).
  - [x] Level loading screen with the splash art and "LOADING ..."
        (2026-10-08, `brand8`).
  - [x] Sharp text: the font atlases AI-upscaled, alpha included
        (2026-10-08, `brand7`).
  - [x] Text at its own proportions in the 16:9 mode (2026-10-08,
        `text1`): wrapper of Font2dStandardShader::Begin `0x00248FF0`
        narrows stretched text 0.75x about its alignment point (ini
        `TextAspect`). Images (menu titles, icons) stay stretched; that
        would need per-scene AspectCorrect anchors.
  - [ ] Check `Logo_Amped2` and the course banner in game (user; backlog).
  - [x] Boot splash for players (2026-10-08, `ea1`): without the big
        local pack, `main.c` loads packs in place, so the splash shows.
        With `mods\texture_pack` it still needs
        `RECOMP_TEXTURE_PACK_SYNC=1` (fine for now, user).
  - [x] Early-access installer 0.1.0: the art in the header, the "RE-Amped2
        look" option installs `branding/pack` as `mods\packs\re-amped2`
        (2026-10-08).
  - [ ] Sharp fonts for players: the pack can't carry them (upscaled from
        the game's own). Generate them on the player's PC instead, e.g.
        at install time with a run-time dump (`RECOMP_TEXTURE_PACK_DUMP`)
        and a non-AI upscale.
  - [ ] Intro video `Movies\Intro.xmv`: a sharper re-encode with the new
        logo (user's TODO).
  - [ ] Optional: simpler 16 and 32 px icon frames (the badge is busy
        there).

---

## Part C: Input and other platforms (options, after a stable M4)

Not on the critical path. Written down so the options stay open once the
Windows build is stable. The generated game code is plain C and doesn't
care what it runs on. What ties it to Windows is the toolkit runtime:
- guest memory mapped at fixed addresses (a file mapping, plus the
  contiguous window at `0x80000000`);
- **device registers emulated by page faults**, a vectored exception
  handler that decodes the faulting *x86-64* host instruction (APU, OHCI,
  AC'97);
- Win32 threads and events;
- the D3D11 renderer, XAudio2 or waveOut, the GDI window, and XInput.

### Phase 10: Input

- **Remappable keyboard → controller.** Today the keyboard mapping is
  fixed in `xboxrecomp/src/input` (Enter = START, arrows = d-pad,
  Z X A S = A B X Y, Backspace = BACK), with no analog sticks or triggers.
  Add a `config/input.ini` with per-key bindings, keys for stick
  directions (with a modifier for half-tilt), the triggers, and Black and
  White. **Effort: low.**
- **Any controller, including Bluetooth.** XInput covers Xbox pads, wired
  or Bluetooth. An SDL3 gamepad backend (HIDAPI) adds DualShock 4,
  DualSense, Switch Pro, 8BitDo and generic pads, with hot-plug. It maps
  to the emulated USB Duke pad the game already reads, analog buttons
  included. **Effort: low to medium.**
- **Rumble:** route the pad's USB output report (motor speeds) to
  XInput or SDL rumble. **Effort: low.**
- **Two to four players** for split-screen modes: one emulated USB pad
  per host controller, on the OHCI root-hub ports. **Effort: medium**; it
  needs the OHCI model to expose more than one port.

### Phase 11: Other platforms

| Target | What changes | Effort |
|---|---|---|
| **UWP: Windows Store, and Xbox One/Series in Dev Mode** | Still Windows and D3D11, so the renderer and audio carry over. Swap GDI for CoreWindow and a swap chain (Phase 7 needs one anyway), file mappings for `CreateFileMappingFromApp`/`MapViewOfFile3FromApp`, and XInput for `Windows.Gaming.Input`. Game data goes in app-local storage. Check that fixed-address mapping and a vectored exception handler are allowed inside the app container. On Xbox Dev Mode, a "Game" app gets enough memory (the game needs ~64 MB guest plus the host). | **Medium.** The most realistic port. Planned as **Phase 13**. |
| **PlayStation 5 (homebrew)** | Same x86-64 CPU (Zen 2), so the generated C compiles unchanged, but everything around it is new: a POSIX (FreeBSD) runtime, a GPU backend with no D3D or Vulkan to lean on, and Sony's audio, pad and file APIs, all through the community homebrew toolchain on exploitable firmware only. | **High**, mostly the renderer, with legal attention on top. Planned as **Phase 14**, after Phases 12 and 13. |
| **Android (ARM64)** | The generated C compiles for ARM64 once the lifter's SSE helpers (`XMM_*`) have scalar or NEON versions. Device emulation needs a SIGSEGV handler that decodes *ARM64* loads and stores (or MMIO calls emitted by the lifter, which would be cleaner everywhere). Also needed: a Vulkan (or GLES) backend next to D3D11, AAudio audio, Android input, `mmap` for memory, and pthreads for the kernel's threads. | **High.** |
| **Nintendo Switch** | Same ARM64 work as Android, on either homebrew (libnx, deko3d or Mesa OpenGL) or the official SDK (licensed developers only, under NDA). There are 4 GB of RAM and tight virtual-memory control, so the fixed-address guest mapping needs checking first. | **Highest**, with distribution and legal constraints on top. |

What they'd share, in the order to do it:
1. A renderer interface under the executor, with D3D11 as one backend and
   Vulkan as the second (it covers Android, Linux and Steam Deck).
2. MMIO accesses emitted by the lifter as calls instead of trapped page
   faults. That removes the host-instruction decoder, the least portable
   piece.
3. An audio sink interface.
4. SDL3 for the window, input and audio on everything except UWP and
   Switch.

The same rule as Part B applies: none of this starts before M4, and no
game data ships with any build.

### Phase 12: Portable runtime (groundwork for the consoles)

Both consoles have x86-64 Zen 2 CPUs, so **the generated C compiles as it
is** on either, and needs no JIT, which neither console allows homebrew to
use freely. What ties the game to Windows is the toolkit runtime. This phase
puts interfaces between the runtime and the OS, with today's Win32 code as
the first implementation. It is toolkit work, so do it in xboxrecomp,
written to go upstream. Open it as a proposal with the toolkit's maintainer
first: upstream may already be partway there (`src/platform/win32_compat.*`,
`Dockerfile.gcc`).

1. **Platform interface** (`src/platform/`): guest memory (reserve and map
   at fixed host addresses, and the contiguous window), threads, events and
   TLS, file I/O, timers, and fault handling. The Win32 version is the code
   as it is now.
2. **Device registers without page faults.** The lifter emits calls for
   accesses to the device register ranges (NV2A, APU, OHCI, AC'97) instead
   of letting them fault. That retires the decoder for faulting x86-64 host
   instructions, the least portable piece, and works where a fault handler
   is restricted. Keep the fault path as a fallback while it settles.
3. **Renderer split.** Divide `nv2a_d3d11.c` into a front end (NV2A state
   to abstract draws and state) and a back end. D3D11 is the first back
   end. Later ones: D3D12 (if the Xbox caps D3D11), Vulkan (Phase 22:
   Linux, macOS through MoltenVK, Android), and the PS5's native interface.
4. **Shaders.** The HLSL generator gets a back-end hook, and the shader
   cache can be filled ahead of time for platforms that have no run-time
   compiler (the PS5).
5. **Audio sink and input interfaces**: XAudio2 and XInput today;
   Windows.Gaming.Input, and the PS5's audio out and pad, later.
6. **Portability check of the generated code** with clang and GCC (no MSVC
   intrinsics or `__declspec` that the other compilers lack).

**Exit criteria:** the Windows build runs entirely through the interfaces
with no regression: ML1 at 60 fps, sound, pad and saves, and a 60-minute
soak with no crash.

### Phase 13: Xbox Series X|S (Dev Mode)

**Status: on hold (user, 2026-12-04).** PS5 (Phase 14) and the Vulkan back
end (Phase 22) come first.

**Route.** Dev Mode is Microsoft's own route for running your own apps on a
retail console: a Partner Center developer account (one-time fee), the Dev
Mode Activation app, then sideloading through Device Portal. Nothing goes
to the Store. As on Windows, **the player builds their own package** from
their own disc, and nothing from the game is downloaded.

**Effort:** medium, about 3–6 weeks of focused work. It's the same Windows
and D3D11 stack, and most of it can be developed and tested as a UWP app on
a PC.

1. **Spike (go/no-go, 1–2 days).** A minimal UWP "Game" app on the console
   that:
   - maps the guest memory layout with `MapViewOfFile3FromApp`, at fixed
     addresses if allowed, through the offset otherwise;
   - installs a vectored exception handler and catches a guarded-page
     access;
   - creates a D3D11 device and reports its feature level (the backend asks
     for 11_0+);
   - plays an XAudio2 tone and reads a pad through Windows.Gaming.Input.

   One answer per item. Each "no" points to Phase 12 (fault-free device
   registers, D3D12 or D3D11On12).
2. **App shell.** CoreApplication entry and a swap chain for the
   CoreWindow. Suspend and resume: pause audio and rendering, and survive
   constrained mode. Title-safe area and 4K output.
3. **Platform layer for UWP.** File access under the package and
   `LocalState` (`CreateFile2FromApp`). No registry, GDI, console or
   process launch. `amped2.ini`, `amped2.log`, the saves and the shader
   cache live in `LocalState`.
4. **Graphics.** D3D11 as it is if the feature level allows, otherwise
   D3D11On12 or a D3D12 back end (Phase 12.3). `D3DCompile` at run time
   (ship `d3dcompiler_47.dll` in the package), with the shader cache kept
   on disk.
5. **Input and audio.** Windows.Gaming.Input feeds the emulated USB pads.
   Up to four pads are natural here, which opens up split-screen (Phase 10).
   Rumble works through the same API. XAudio2 stays.
6. **Game data.** Decide in the spike between packing the player's
   extracted `game/` into their own package (simple; it's their copy and
   never shared) and copying it to `LocalState` or a USB drive after
   install.
7. **Packaging.** A UWP build of the CMake project (`WindowsStore`), an
   `AppxManifest`, and an `.msix` signed with a certificate generated on
   the player's PC. The installer gets an "Xbox package" option, plus
   step-by-step instructions for Dev Mode and Device Portal, including
   setting the app type to Game.
8. **Tuning.** Default `RenderScale` per console (Series S at 1080p,
   Series X at 4K) and a check of the memory headroom.

**Exit criteria:** boot to the menus. ML1 at 60 fps, at 1080p on Series S
and 4K on Series X. Sound, pad and rumble work. Saves persist across app
restarts and suspends. A 60-minute soak with no crash. A package built by
the installer installs by following the written instructions.

### Phase 14: PlayStation 5 (homebrew)

**Status (user, 2026-12-04): the preferred console port.** The PS5
homebrew scene is large and short on quality titles, and the maintainer
has a jailbroken PS5 for tests. It no longer waits for Phase 13 (on hold).
It starts with the research spike below; the parts of Phase 12 it needs
(the POSIX platform layer, device registers without page faults, the
renderer split) come with it, and the Linux build already provides most of
the POSIX side. The plan for the next major version is Phase 32.

**Ground rules, written down before any code:**
- Use only the open community homebrew toolchain. Never use Sony's SDK,
  leaked SDK files, keys or Sony code.
- Put no exploit or jailbreak code in this project. Players use whatever
  their console's homebrew scene provides; RE-Amped2 only offers a
  homebrew build.
- Keep it a separate build target with its own notice, not in the default
  installer. Consider a separate repository.
- The distribution rule is unchanged: the player builds it on their own PC,
  by cross-compiling, from their own disc. Nothing from the game ships.

**Steps:**
1. **Research spike (go/no-go)**, written up in `docs/ps5.md`:
   - which firmware versions homebrew covers, and how homebrew runs (ELF
     payload loader or package);
   - which system libraries a homebrew app can use: video out, audio out,
     pad, files on internal or USB storage;
   - fixed-address memory mapping, signal handling and threads;
   - **graphics**: can homebrew drive the GPU, and how do shaders get built?
     This answer decides the phase.
2. **POSIX platform layer** (from Phase 12). Prove it on Linux and FreeBSD
   on a PC first, with `mmap`, pthreads, a SIGSEGV/SIGBUS handler (or the
   fault-free device registers) and `clock_gettime`. As a side effect, this
   gives a Linux and Steam Deck build (with a Vulkan back end).
3. **Cross-compile.** clang with the homebrew sysroot must build all ~78 MB
   of generated C plus the runtime (Phase 12.6).
4. **Bring-up on the software rasteriser.** The old software executor
   needs no GPU API, so it can prove boot, audio, input and saves on the
   console, even at low frame rates.
5. **GPU back end.** The big item: native command buffers through
   whatever interface homebrew can reach, and shaders compiled ahead of
   time for RDNA 2 (for example through LLVM's AMDGPU back end or Mesa's
   ACO), packed in the format the system expects. Expect months.
6. **Audio, pad, files and saves** through the system libraries.
7. **Packaging.** Whatever format the homebrew loaders take. The installer
   would need LLVM and the sysroot on the player's PC to cross-compile.

**Milestones:** P1, boot to the title screen with software rendering. P2,
the menus at full speed on the GPU back end. P3, ML1 playable at 60 fps.

**Effort:** high, months, with the renderer the bulk of it. The audience
is limited to players on exploitable firmware.

---

## Part D: Next phases (from 2026-10-26)

Written while the user tests a full career to the end and the Legend
challenges (the last two 🟡 gameplay rows in the README). These hours of
manual play need the game, its files and `game/UDATA` to themselves.
So the order puts first what makes those runs produce data and what keeps
test runs off the player's copy. Then come the work that needs a safety
net, the toolkit sync, and the player-facing polish for v0.3.0.

| # | Phase | Why now | Runs the game? |
|---|---|---|---|
| 15 | Test isolation and coverage telemetry ✅ (2026-10-30) | Makes the user's runs useful; unblocks the rest | Short checks only |
| 17 | Toolkit upstream sync (v0.16.0), merged and shipped in 0.2.1 (2026-10-30); the suite and write-ups left | `amped2-fixes` was 101 ahead and 333 behind upstream: five releases | Yes, isolated runs |
| 16 | Automated regression suite | The safety net for 18 | Yes, in an isolated copy |
| 18 | v0.3.0 "out of the box" | Closes the README rows players see | Partly |
| 19 | Split-screen multiplayer (optional) | The last hidden game mode | Yes, with 2+ pads |
| 20 | Content tooling (Phase 8 prerequisites) | Offline format work | No |
| 21 | Linux build (then macOS and arm64), **next (user, 2026-10-31)** | Upstream v0.16 already has a POSIX runtime; the GPU back end is what's missing | Yes, under Linux |
| 22 | Vulkan back end (proposed 2026-11-05) | Replaces GL off Windows and the D3D12 step of the upscaler plan; not a Windows speed fix | Yes, Windows first, then native Linux |
| 23–26 | Gameplay features (proposed 2026-11-07): state map, practice save state, developer challenges, online high scores | Player-facing; the game's replay and Pro-challenge systems do most of the work | Yes, isolated runs |

- **Standing lane:** bugs from the user's testing come before any phase.
  For each one: reproduce it, fix it, add a suite case, and ship the fix in
  the next 0.2.x.
- Phase 20 never starts the game, so it can run while the user plays.
- **Order changed (user, 2026-10-28):** the toolkit sync (17) comes before
  the suite (16), since it is five releases behind. Its check is Phase 15's
  coverage list and isolated runs: one baseline before the sync, the same
  runs after it.
- Phases 12–14 (platforms) come after Phase 17, because upstream's POSIX
  work (e.g. the POSIX file backend) changes their starting point.

### Phase 15: Test isolation and coverage telemetry

The user's play sessions double as coverage runs, and test runs never
collide with them.

1. **Save redirect.** A switch in the toolkit's path layer (e.g.
   `RECOMP_UDATA_DIR`, ini `[Advanced]`) gives a run its own UDATA and TDATA
   folders. `diag.ps1 -FreshSave` uses it instead of moving the player's
   profile aside. The move-and-restore logic stays as a fallback.
2. **Isolated test install.** `tools/testenv.ps1` builds `test/` with a
   hard-linked `game/`, its own UDATA, cache partition and `amped2.ini`. Runs
   from there avoid the sharing violation. They still share the GPU and CPU,
   so the rule stays: no runs while the user plays, unless they ask.
3. **Coverage counters, off the hot path.** Keep three sets of unique
   addresses:
   - unresolved indirect-call targets;
   - `RECOMP_UNIMPL` hits;
   - lifter `_flags` fallbacks reached.

   They go to `amped2.log` at exit and every few minutes. They are on by
   default: the cost is one set insert per new address. This also feeds the
   Phase 2 exit criterion "no unresolved indirect calls" and the Phase 4
   `RECOMP_UNIMPL` audit.
4. **Crash report.** The unhandled-exception path writes a minidump plus
   the guest call chain (RIP → PDB → `loc_` label, as `sample_threads.py`
   does) to `crash\<time>\`. The bug-report form gets a "crash folder"
   field.
5. **Version line.** The build writes its commit pair (as `installer\build.ps1`
   computes it) to the log and the F3 overlay.

**Done (2026-10-28)**, as described in docs/DEVELOPING.md "Testing". It
differs from the steps above in these ways:
- The switches are the toolkit's `RECOMP_HDD_DIR` (E:, which holds UDATA
  and TDATA) and `RECOMP_SAVE_DIR` (storage: partition images and the cache
  partitions). Toolkit `52838f8`.
- Nothing of the player's is moved any more, so the move-and-restore
  fallback is gone.
- No hard-linked `game/`: hard links share Windows' sharing checks, so they
  would not have helped. The conflicts were elsewhere:
  - the storage both runs shared, `%LOCALAPPDATA%\xboxrecomp`;
  - disc files opened with no sharing, `shaders\shaders.res` even for
    writing.

  Disc files are now opened read-only and shared for reading.
- Coverage covers five kinds, not three:
  - unresolved stubs and `_flags` fallbacks, as generated markers
    (`RECOMP_REACHED`, toolkit `f461003`);
  - unimpl, icall-unresolved and icall-not-code.

  They are kept across sessions in `amped2-coverage.txt`.
- The crash test switch is `AMPED2_TEST_CRASH=1`.

**Exit criteria**

- [x] A `-FreshSave` run leaves `game/UDATA` byte-identical (hashed before
      and after) (2026-10-28: 239 files unchanged across 7 isolated runs. The
      check covered the dev tree's and the installed game's UDATA/TDATA, both
      ini files and `%LOCALAPPDATA%\xboxrecomp`)
- [x] A run from `test/` works while `game/` is open in another process
      (2026-10-28: two isolated instances reached ML1 at the same time, with
      no sharing violation. A run started next to another instance gets its
      own storage)
- [x] One user play session yields a log with the coverage sets and the
      version line (2026-10-30, the installed 0.2.1: `[BOOT]` names
      `amped2=abe1bbc xboxrecomp=a95c347`, and `[COVERAGE]` lists
      2 flags-fallback and 5 unimpl addresses, written to
      `amped2-coverage.txt`)
- [x] A forced crash (e.g. `RECOMP_TEST_CRASH=1`) leaves a minidump that
      opens in Visual Studio with symbols, plus a guest call chain
      (2026-10-28: `AMPED2_TEST_CRASH=1` writes `crash\<date-time>\`. Its
      `crash.txt` names `WinMain+0x954` through the PDB. The dump's module
      record matches the exe's PDB GUID and age, so a debugger loads the
      symbols. Not yet opened in Visual Studio itself)
- [x] docs/DEVELOPING.md has a "Testing" section

### Phase 16: Automated regression suite

One command that says "nothing regressed". It reuses `RECOMP_PAD_SCRIPT`,
`RECOMP_GPU_SHOT`, `[HEALTH]` and `RECOMP_PACE_TRACE`.

1. `tools/suite.ps1` runs named cases in `test/`. A case is a pad script, a
   time limit and pass checks read from the log.
2. Cases:
   - **boot:** title to main menu;
   - **ml1:** a career save into ML1 for 120 s, at ≥ 58 fps, with no
     resync storm;
   - **reload3:** three Leave Mountain/reload cycles;
   - **level2:** a second mountain, from a fixture save;
   - **movie:** the intro plays through to the title;
   - **mods:** a loose `StringTable.dat` entry shows its label;
   - **texpack:** hits > 0, with misses under a threshold;
   - **soak:** 60 min in ML1, for `soak7`'s numbers.
3. **Fixture saves.** Copies of the user's progressed profiles, taken only
   with their OK, kept in the git-ignored `test/fixtures/`. Later levels
   then load without a full career.
4. **Screenshot checks.** `RECOMP_GPU_SHOT` frames at fixed times are
   compared with git-ignored goldens (perceptual diff with a tolerance).
5. **Health checks.**
   - "idle voices linked" stays at 0;
   - memory stays flat (±5% over the run);
   - no unresolved-call addresses beyond the Phase 15 baseline.
6. **Report.** A summary table, plus logs and frames in
   `diag/suite-<date>/`.

**Status (2026-10-30): the suite runs; level2 and the soak are left.**
`tools\suite.ps1` with `tools\suite\cases.json`, `analyze.py` and pad
scripts (docs/DEVELOPING.md "Testing"). Differences from the list above:
- The cases are boot, ml1, reload3, movie, texpack, mods and soak.
  - **level2 waits for a fixture:** a copy of the user's progressed
    profile, taken only with their OK.
  - texpack and mods are skipped on a tree without `mods\texture_pack` or
    `mods\loose`. Phase 18's font pack will give texpack something to run on.
- ml1 now rides (weaving and jumping, `pads\ml1.pad`). The old
  `RECOMP_PAD_PRESS=0x110` walk spent ML1 toggling the pause menu.
- "Idle voices linked stays 0" became "not steady": a few in one
  `[HEALTH]` line is DirectSound's normal stop path. The APU rate is
  checked too.
- Goldens only for screens that hold still (the main menu). Shots of
  riding or of a movie differ from run to run more than a fault changes
  them.

Found by the suite:
- **The intro movie plays at about 0.4x since the v0.16 merge.** It takes
  152–237 s from the intro to the front end, against 79 s before the sync.
  `Intro.xmv` is 60.9 s. **Fixed 2026-11-03** (docs/DEVELOPING.md "The
  slow movies"): XMV paces the picture on D3D's vblank count, which lost
  1–4 counts a second in our timer loop, and the audio-sync feedback
  turned that into 0.4x. GetDisplayFieldStatus (`0x0031AE50`) now reports
  the kernel's 60 Hz tick: the intro takes 60.8 s, and the movie case's
  "known" mark is gone.
- **An intermittent stutter:** 1 s bursts of 33–54 ms late frames every
  10–20 s, all through a run, with the render thread idle. Seen in 2 of
  about 12 riding runs (ml1 and reload3); `base.exe` and `.fix2` had none
  in their one run each.

**Exit criteria**

- [x] `suite.ps1 -Quick` (boot, ml1) takes ≤ 5 min; the full suite without
      the soak takes ≤ 30 min, unattended (2026-10-30: 4.2 min and about
      13.5 min)
- [ ] Three passes in a row on the current build (no flaky cases)
      (2026-10-30: boot 3/3. ml1 3/3 apart from its riding golden, now
      dropped. reload3 2/3: the stutter. movie 1/3: the slow intro left no
      window, now 300 s)
- [x] An injected regression fails the right case (2026-10-30:
      `RECOMP_GPU=software` fails boot. `RECOMP_GPU_NODEPTH=1` and
      `RECOMP_GPU_SCALE=8` were not caught: the shot compare is coarse,
      and 8x still holds 60 fps)
- [ ] The soak case reproduces `soak7` (60 min, no crash, ~59 fps, memory
      flat)

### Phase 17: Toolkit upstream sync (xboxrecomp v0.16.0)

**Status (2026-10-30): `amped2-fixes` is fast-forwarded to the sync
(`1fad747`), 0 behind upstream v0.16.0.** The old tip is the local tag
`amped2-fixes-pre-sync`. The history:
- All 30 conflicting files are resolved. The toolkit builds, and the
  recompiler and disassembler tests pass.
- Findings (details in CHANGELOG):
  1. Upstream's stricter disassembler drops real function starts, such as
     `0x00282C0A`. For now the analysis runs with our tools.
  2. The merged APU leaks XACT's sound heap. The sync keeps our APU, which
     brings the walk back to the baseline's 57 fps.
  3. That tree still had an intermittent race in the merged kernel: of 5
     runs, 1 crashed in XACT and 2 deadlocked in ML1. **Found and fixed
     (sync `f9cb831`)**: device threads wrote their ISR's IRQL into the
     main thread's KPCR, so DirectSound skipped its lock. Since the fix, 6
     parallel runs have had no freeze in ML1 and no bug check. One run
     stalled before ML1, unexplained.
  4. The user's first play test of that fix crashed in DirectSound and
     XACT, and the music dropped out. Publishing KPCR.Irql at all is unsafe
     without upstream's one-CPU gate. **Fixed (sync `6ebbbec`)**: it is now
     published only under the gate. Recorded ML1 audio matches the
     baseline.
- **Play test of `6ebbbec` passed (2026-10-30):** about 57 minutes of
  career play at 59 fps, Pro challenges included, with no crash and no
  dropout. The one ~1.5 s hitch was the XACT DPC waiting on a DirectSound
  critical section (CHANGELOG).
- **`amped2-fixes` moved (2026-10-30), at the user's call.** `1fad747`
  keeps our `tools/disasm`, as `25f1d07` did for the APU. A full
  `regen.ps1` on the moved branch gives `src/recomp/gen` byte-identical to
  the play-tested build (14,737 functions, 109 stubs). The ML1 audio check
  on `RE-Amped2.exe` (`xboxrecomp=1fad747`) passes: 0 s silent, 57.5 fps.
- The XACT DPC hitch is older than the merge: `0x00318663` ran 157–719 ms
  in the 2026-10-02 runs.
- **The music dropout is older too (2026-10-30 A/B).** The in-level music
  stops being fed and loops 4 s of stale data. Under 4 parallel instances:
  2 of 20 pre-sync runs, 4–5 of 20 post-sync. So it is a standing-lane bug,
  not a reason to undo the move. Toolkit `a95c347` and amped2 `7821108`
  detect it in-process and snapshot every thread (docs/DEVELOPING.md
  "XACT, DirectSound and the music dropout").
- **Released as 0.2.1 (2026-10-30).** The user merged both PRs: amped2 by
  squash (`998ffe6`; the detailed commits behind the build line `abe1bbc`
  are kept under the local tag `v0.2.1-detail`), and the toolkit by merge
  (`391d0a5`). Long play on the installed build had no dropout and no
  noticeable hitch. Its last session ran 29 min at 59.0 fps: the dropout
  detector never fired, `0 idle voices linked` throughout, and there were
  two 32 ms dispatch-lock stalls.

Next:
1. Standing lane: why XACT's stream reader stops being asked for more (the
   dropout), and what the 0.5–1.5 s XACT DPC waits on (the hitch).
2. Upstream's APU changes one at a time, then its disassembler
   (seeding the real starts it drops).

1. **Survey** `amped2-fixes..upstream/main` (333 commits on 2026-10-26).
   Group them into lifter/disasm (changes the generated code), kernel/HLE,
   NV2A/APU, and platform/POSIX. Mark the ones that touch the same code as
   our commits.
2. **Rebase or merge** onto upstream on a new local branch
   (`amped2-sync-v0.16`), whichever conflicts less. Where both sides touch
   the same area, keep our behaviour.
3. **Regenerate** with `tools/regen.ps1`. Compare these with the current
   build, and explain every change:
   - the function count;
   - seed resolution;
   - the `_flags` fallback count;
   - the unresolved stubs.
4. **Full rebuild**, then the full Phase 16 suite and the soak.
5. **Upstream candidates.** List our generic toolkit fixes with a note each:
   contiguous free, `lahf` after `ucomiss`, the APU, OHCI, the D3D11 backend,
   texture packs, and so on. Whether and how to offer them upstream is the
   user's call.
6. Move `amped2-fixes` onto the sync branch only once the suite passes.

**Exit criteria**

- [ ] `amped2-fixes` contains `upstream/main` (0 behind) and builds from a
      fresh checkout (0 behind since 2026-10-30; a build from a fresh clone
      has not been tried)
- [ ] The full suite and the soak pass
- [ ] The generated-code delta is written up in docs/DEVELOPING.md
- [ ] The list of upstream candidates is written

### Phase 18: v0.3.0, "out of the box"

1. **Fixes from the completion and Legend testing** (the standing lane),
   each with a suite case.
2. **Sharp fonts made on the player's PC** (Phase 9's open item). At the
   end of the install:
   - a headless run dumps the six font atlases (`RECOMP_TEXTURE_PACK_DUMP`);
   - a non-AI upscale (Lanczos with an alpha-preserving sharpen) packs
     them into `mods\packs\fonts`.

   No game pixels ship. **Done (2026-11-05), without the headless run:**
   the menu and HUD fonts are plain DXT3 atlases on the disc
   (`GuiPackages/*.ruirr` `Fonts/*.xpr`), and the runtime matched them by
   their file keys (the run lists them as replaced; none among the misses).
   `tools/mods/font_pack.py` reads the player's game folder, scales 4x
   (Lanczos, smoothstep on the glyph alpha) and writes uncompressed DDS, so
   no texture compressor is needed: 10 atlases, ~80 MB, 7 s. Both
   installers run it with the RE-Amped2 look; suite case `fonts`.
3. **Optional HD textures, built at install time.** An installer option,
   "Build HD textures (about an hour, needs a GPU)", runs `tex-export`, the
   upscale and `tex-pack` on the player's machine. The option asks for
   consent the way the build tools do, with the upscaler's licence in
   `ConsentDialog`. A cancelled build can be resumed.
4. **Menu pictures at 16:9.** Per-scene `AspectCorrect` anchors, or a
   wrapper like the text one at `0x00248FF0`, for menu titles and icons.
   **Done (2026-11-05):** the titles are text in the Gunship font, drawn
   condensed, so the text wrapper skipped them (ratio 0.96 against its
   0.875 cut). The cut is now 0.98 (DEVELOPING, "Text aspect in 16:9").
   The button icons are font glyphs and were already round.
5. **Backlog checks:**
   - `Logo_Amped2` and the course banner in game;
   - the seam between the title screen's background tiles.
6. **Release.** Bump to 0.3.0 and build with `installer\build.ps1` from
   clean trees. Test-install on a clean Windows user account and write the
   release notes. The user publishes.

**Exit criteria**

- [ ] Every 🟡 row in the README is ✅, or is listed under known issues
      (the Linux row belongs to Phase 21)
- [ ] A fresh install shows sharp text with the font option. With the HD
      option, ML1 uses the upscaled pack at ≥ 58 fps
- [x] Menu titles and icons are not stretched at 16:9 (a screenshot of
      each main menu: main, Options, Career, Ride, 2026-11-05)
- [ ] The suite passes on the release build; `v0.3.0` is tagged locally

### Phase 19: Split-screen multiplayer (optional; Phase 10, item 4)

1. An OHCI root hub with 2–4 ports, and one emulated Duke pad per host
   controller (XInput slots 0–3, with hot-plug).
2. Multiplayer back in the main menu (the menu mod, `Shell.rui`
   `Scenes/Main.scene`).
3. **Check split-screen rendering:**
   - per-viewport state;
   - shadows;
   - frame rate at `RenderScale` 2.
4. A suite case with two scripted pads.

**Exit criteria**

- [ ] 2-player and 4-player sessions run start to finish, each pad
      steering its own rider
- [ ] Split-screen holds 60 fps at 1080p
- [ ] The README's split-screen row is ✅

### Phase 20: Content tooling (Phase 8 prerequisites, offline)

1. Decode the `.pgf` **mesh** block in `tools/assets/`: vertex formats,
   index buffers and material references.
2. Decode `.ani` (skeleton tracks) and the level object placement format.
3. A **round-trip test** for each format: decode, re-encode and
   byte-compare, over every file on the disc.
4. glTF export for viewing, then import for edited meshes.
5. A first M7 proof: a new `NewCareerParts` combination (part and texture
   swap) as a mod-pack recipe in `tools/mods/`.

**Exit criteria**

- [ ] Every `.pgf`, `.ani` and placement file on the disc round-trips
      byte-identical
- [ ] glTF exports of a rider and a level chunk open correctly in Blender
- [ ] A recipe-built custom character shows up in career creation in game

### Phase 21: Linux build (then macOS and arm64)

**Where things stand (survey 2026-10-31).** Phases 11 and 12 assumed the
runtime was tied to Windows. Since v0.16, upstream's toolkit builds on
Linux and macOS, on x86-64 and arm64:
- a POSIX version of its Win32 layer (`src/platform/`);
- SDL2 for the window (`src/video`), input (`src/input`) and audio
  (`src/apu/apu_sdl2.c`);
- a POSIX fault handler for the device registers, with an arm64 decoder
  (`mmio_decode_a64.h`);
- `tools/linux/install_deps.sh` and `Dockerfile.gcc`.

Its OpenGL 3.3 back end (`d3d8_gl.c`) belongs to the high-level D3D8 layer.
Amped 2 does not use that layer: D3D8LTCG runs recompiled and draws
through the pushbuffer executor. **The executor's GPU back end
(`nv2a_d3d11.c`, 4.3k lines, with `nv2a_hlsl.c`) is Windows-only.** On
POSIX it compiles to empty stubs, which leaves the software rasteriser
(about 1.6 fps in game). On the Amped 2 side, `main.c` uses a short list
of Win32 calls:
- the vectored exception handler;
- the crash minidump and its dbghelp symbols;
- the stall snapshot (SuspendThread, GetThreadContext);
- the stderr pipe;
- MessageBox and `_putenv`.

`coverage.c` and `mod_loose.c` use a few more. The installer is .NET and
Windows-only.

**Status (2026-10-31): steps 1 and 2 done, step 3 under way.** Ubuntu
24.04 under WSL2, GCC 13. The whole game builds and links on Linux (the
generated chunks compiled first time, in about 3 minutes). It boots in an
SDL window under WSLg: the XBE loads, the kernel comes up, the USB pad
enumerates, AC'97 and the APU registers are answered. It reads the
archives, music and XACT banks, the APU runs (about 1550 frames/s), and it
gets as far as the boot movies (MGS, XSN, Intro) and the front end's GUI
packages.

**Step 4 started (same day): the OpenGL back end draws.** The shader
generator emits GLSL 3.30 beside HLSL (HLSL byte-identical, checked on 801
random shaders; all GLSL compiles), and the toolkit's `nv2a_gl.c` takes
the executor's draws on Linux. With `GALLIUM_DRIVER=d3d12` WSLg runs it on
the RTX 2070. The title screen draws correctly at 1280x720 and about
58 fps, the main menu with its 3D rider at about 30 fps; the software
rasteriser managed 0.45 fps on the same screens. Now the default on Linux.
**In game (ML1 with the suite's pad script): drawn correctly at a steady
30 fps** after the speed work (persistent streaming rings, asynchronous
readback; 5 fps before). The GL work is about 21 ms a frame, so the title
halves to 30; the index section (about 6.7 ms, probably fence waits) is
the first place to look for the 60. Since then (same evening): a render
thread like D3D11's (ML1 about 43-50 fps), the video overlay (boot movies
play), shadow maps, and sound through PulseAudio (two toolkit bugs: a
458 KB static TLS that stopped SDL's audio thread, and an APU clock that
overflowed after 2.5 h of uptime). The APU "at half speed" with
PulseAudio is WSLg's sound server stalling (DEVELOPING, "Linux bring-up").
**Step 6 started (same evening): a Linux release.**
`tools/linux/package.sh` packs a source tarball like the Windows
installer's payload (15 MB, no game data), and its `install.sh` builds the
game from the player's disc: a clean install from the tarball took 10.5 min
under WSL and the result boots with sound. The title "unpaced after long
uptime" was a missing flip pacer in the GL back end, not uptime: fixed, a
steady 60. Visibility counts (lens flares, floodlight glows) are in, as
GL occlusion queries, and texture packs (with the D3D11 keys, so one pack
serves both); the Linux install adds the RE-Amped2 look and menus (mod
overlays now work on POSIX). Open in the GL
back end: volume textures, CPU-written pixels under a surface,
anisotropy, render scale, and faint vertical seams on the title's
background. Found and fixed on the way to
booting (details in DEVELOPING, "Linux bring-up"):
- the lifted CRT's `close`/`read`/`write`/... took over libc's names;
- the window's GL driver took the address range the guest windows need,
  so memory is now mapped before the window opens;
- x86-64 Linux had no decoder for trapped registers (APU, USB, AC'97);
- a merge leftover stubbed out the SDL audio backend;
- file names are case-sensitive on Linux: the game caches
  `z:\guipackages\...` and opens `z:\GuiPackages\...`, which failed, so
  audio init gave up and the title launched `Boom.xbe`.

Not yet: Clang, the stall snapshot.

1. **Build environment.**
   - WSL2 with Ubuntu 24.04: WSLg gives a window, the GPU and sound. The
     user installs it (admin rights).
   - Then `tools/linux/install_deps.sh`.
   - Docker Desktop is installed and works for compile-only checks
     (`Dockerfile.gcc`), but has no display.
2. **It compiles.** Amped 2's CMake on Linux with GCC and Clang: the
   generated code (14,737 functions) plus the toolkit.
   - `main.c` gets POSIX versions or `#ifdef`s:
     - the fault handler goes through the toolkit's POSIX handler;
     - a minimal crash report from a signal handler;
     - stall snapshots off at first;
     - the stderr pump on a pthread;
     - SDL message boxes;
     - `setenv`.
   - `coverage.c` and `mod_loose.c` are small fixes.
3. **It boots.** First to the title in a log (`RECOMP_HEADLESS`), then on
   the software rasteriser in an SDL window under WSLg. Menus should be
   usable; the game itself will be slow.
4. **GPU: an OpenGL 3.3 back end for the executor** (`nv2a_gl.c`). Same
   entry points as `nv2a_d3d11.c`: draw, clear, flip, zpass and reports.
   - A GLSL emitter beside the HLSL one.
   - The SDL2 and epoxy setup from upstream's `d3d8_gl.c` and video
     window.
   - This is most of the work. Do Phase 12's renderer split at the same
     time (one NV2A front end, D3D11 and GL back ends), so the Windows
     build keeps using the same front end. GL rather than Vulkan first:
     upstream already links it, and it reaches macOS (up to 4.1).
5. **Sound, pad, settings.**
   - Our APU feeds `apu_sdl2.c` instead of XAudio2.
   - The emulated USB pad reads SDL game controllers.
   - `amped2.ini`, the keymap, F11 and the texture packs work as on
     Windows.
6. **For players.** Done in its first form (DEVELOPING, "Linux release"):
   - `tools/linux/install.sh`: extracts the player's disc with xdvdfs,
     runs `tools/linux/regen.sh` (`regen.ps1` in bash), then the build.
   - `tools/linux/package.sh`: the tarball of the sources and xdvdfs. No
     game data, as always.
   - Done since: the RE-Amped2 look and menus, mod-pack overlays and
     loose archive entries on POSIX, and `.github/workflows/linux.yml`.
   - Still to do: a test on a real Linux PC (only WSL so far).
7. **The suite on Linux.** `suite.ps1` and `diag.ps1` under PowerShell 7,
   with `-Samples` via `/proc`.

**macOS and arm64 afterwards:** Phase 27.

**Exit criteria**

- [ ] Amped 2 builds on Ubuntu 24.04 with GCC and Clang from a clean
      checkout plus the player's disc
- [ ] Boots to the main menu on Linux (the suite's boot case, headless)
- [ ] ML1 at ≥ 58 fps with the GL back end, with sound and a pad
- [ ] The Windows build still passes the suite after the renderer split

### Phase 22: Vulkan back end (after Phase 21)

**Status: proposed (user, 2026-11-05), not started.** A third back end for
the pushbuffer executor, beside `nv2a_d3d11.c` and `nv2a_gl.c`. On
2026-10-31 the answer was "not now": the GL back end did not exist yet,
and WSL's Vulkan ("dozen", Vulkan over D3D12) is no test bed. Both still
hold; this phase is written so the decision is made on its merits once
Phase 21 is done.

**Update (user, 2026-12-04): wanted, for portability.** Most platforms
reach Vulkan somehow (Linux, Android, Steam Deck, macOS through MoltenVK,
Switch homebrew through Mesa), while D3D11 is Windows-only and GL is
deprecated on macOS and thin on some Android drivers. Phase 21 is done.
Scheduled in Phase 32.

**What it is not: a Windows speed fix.** D3D11 holds a locked 60 fps in
ML1 at 1x. The limits there are the recompiled guest code, the pushbuffer
decode and vblank pacing, not the D3D11 driver; at high `RenderScale` the
GPU itself is the limit, which Vulkan does not change.

**What it is for.** The aim is two back ends in the end, D3D11 on Windows
and Vulkan everywhere else, instead of four (D3D11, GL, D3D12, Vulkan):
- **Native Linux.** No CPU read-back at present: GL reads every frame into
  a pixel-pack buffer and the SDL window shows it a frame late. Lower driver
  overhead than GL, and command recording on the render thread.
- **Upscalers off Windows.** FSR 1 (EASU + RCAS) is D3D11-only today,
  because GL presents through the CPU. FSR 2/3, DLSS and XeSS all have
  Vulkan back ends, and FSR 3 and DLSS frame generation run on Vulkan, so
  the upscaler plan's last step (a D3D12 present for frame generation)
  becomes this phase and also reaches Linux.
- **macOS** through MoltenVK (Vulkan over Metal). Apple caps OpenGL at 4.1
  and has deprecated it. MoltenVK implements Vulkan's portability subset,
  so check each feature used against it.
- **Android** (Phase 11 needs Vulkan or GLES there).
- **Maybe zero-copy guest memory:** `VK_EXT_external_memory_host` can import
  the Xbox's unified RAM as a GPU buffer, so vertex and texture uploads skip
  a copy. Desktop AMD and NVIDIA only; measure before relying on it.

**Not gained:** Steam Deck (the Windows build under Proton already runs
D3D11 through DXVK, which is Vulkan), and the PS5 and Switch homebrew
targets (no usable Vulkan).

**Do first, in GL:** present from a context shared with the window instead
of the read-back. If that gives native Linux its 60 fps and the upscalers
are not wanted there, put the rest of this phase off.

1. **Skeleton.** `nv2a_vk.c` behind the same entry points as the other two
   (draw, clear, flip, zpass, reports), `RECOMP_GPU=vulkan`, off by
   default. Develop it on Windows with the native NVIDIA driver (RTX 2070),
   so D3D11 is the reference for side-by-side screenshots. Loader through
   `volk` or the SDK loader; window surface through SDL2 off Windows.
2. **Shaders.** The GLSL emitter (`nv2a_glsl_*` in `nv2a_hlsl.c`) feeds
   glslang or shaderc for SPIR-V, at run time with a disk cache, as the
   D3D11 shader cache does. Check each library's licence and credit it in
   `NOTICE.md` and `licenses/`.
3. **Pipelines.** The NV2A changes blend, depth, stencil, cull and combiner
   state between draws, and Vulkan bakes state into pipeline objects. Keep
   the count down with dynamic state (`VK_EXT_extended_dynamic_state` 1-3),
   compile asynchronously, and keep a `VkPipelineCache` on disk. Exit
   condition for this step: no hitches in ML1 once the cache is warm.
4. **Parity with the GL back end:** surfaces keyed by guest address, shadow
   maps as depth textures, occlusion queries for the visibility counts, the
   PVIDEO overlay (movies), texture packs (same keys), render scale and
   anisotropy.
5. **Present:** swap chain with vblank pacing as D3D11's, FSR 1 at present,
   then the upscaler plan's next steps (jitter, motion vectors, a HUD split
   for FSR 2+ and DLSS) and frame generation.
6. **Linux default.** Once at parity on real Linux hardware (not WSL),
   Vulkan becomes the Linux default and GL the fallback for machines
   without Vulkan 1.1.
7. **macOS** through MoltenVK, after Phase 21's macOS step.

**Cost.** Large: about the size of `nv2a_d3d11.c` (4.7k lines) plus the
pipeline handling, over several sessions, so it runs under the usual
weekly-usage stops. Until GL is retired every renderer fix lands in three
back ends.

**Exit criteria**

- [ ] On Windows, `RECOMP_GPU=vulkan` matches D3D11's screenshots in the
      suite's cases, ML1 at 60 fps, no pipeline hitches with a warm cache
- [ ] On native Linux (real hardware), ML1 at ≥ 58 fps at `RenderScale` 2
      with FSR 1, sound and a pad
- [ ] The suite passes with each back end
- [ ] The Windows default (D3D11) is unchanged

### Phases 23–26: gameplay features (proposed by the user, 2026-11-07)

**Status: proposed, not started.** Three player-facing ideas: a save state
for practice, recorded "developer challenges", and shared online high
scores. All three are possible within reason, because the game already
has most of the machinery. Phase 23 is the groundwork that all three need.

**Update (user, 2026-12-04):** developer challenges (Phase 25) shipped in
0.4.0. **Phase 24 (practice save state) is dropped:** a checkpoint would
help cheat RecompLauncher's achievements and leaderboards. **Phase 26
(online high scores) is replaced** by RecompLauncher's leaderboards; the
work moves to Phase 34 (more boards, the launcher's setup). Phase 24 and
26 stay below for reference only.

**What the game already has** (strings in `default.xbe` and the level
scripts; checked 2026-11-07):
- **A replay system.** Every Pro challenge (`CHAL_PRO`) plays a recorded
  run: `ProReplay = "Pro\\Pro1"` names `Pro/Pro1.rpl` (motion), `.evt`
  (trick events) and `.ActionMap` in the level's `.res`. The ambient
  riders use the same format (`AmbientRuns/*`). The player's own run is
  recorded too (`Career.rpl`, `Career.evt`, `Career.ActionMap`), for the
  Replay Theater and the replay VCR's Save Replay (`SaveReplay`,
  `Replay_VCR_Record`, `BOARDER_REPLAY_IO`).
- **Three strikes.** `CHAL_PRO` parts carry `Value = 3` (tries),
  `TrickRadius`, `PointThreshold` and a `ProParts` look file; the HUD has
  `$ProScore_ResetStrikes`. This is the "max 3 failed" rule, ready-made.
- **Data-driven sessions.** `Multiplayer_Session_Race.lua` takes its
  `ProReplay` from `MultiplayerGameDescr.GameData`, so a session can be
  described by data rather than by the career list.
- **Drop points.** `<Level>_DropPoints.lua` spawns the rider at
  `DropLoc`/`DropDir`; some are `IsDebugOnly` recording spots
  (`ambrec0`, ID `Replay0`), so the developers recorded runs in game.
- **Records.** `<Level>_Records.lua` (`HighScore`), `RecordHS`,
  `RecordMS` (media/photo score), `StatsTrickScore`, a `.records` save
  file, and Xbox Live stats (`/xstats/...`), which are stubbed.

**What it does not have:** a mid-run save state. A whole-machine snapshot
(as emulators do) is **not feasible** here: the recompiled game runs on
host threads and host stacks, with live D3D11, XAudio2 and kernel objects
that guest RAM doesn't describe. Phase 24 is therefore a gameplay
checkpoint: the rider and the score, not the machine.

| # | Phase | Size | Depends on |
|---|---|---|---|
| 23 | Gameplay state map (RE groundwork) | Medium | — |
| 24 | Practice save state (checkpoint; undoes gaps and snowmen too) | Medium–large | 23 |
| 25 | Developer challenges (Career menu item, stat-point reward, photo shoots); the challenge tool is done | Medium–large | 23; the replay format |
| 26 | Online high scores with replays (opt-in, honor system) | Medium client, plus a service to run | 23; 24's "assisted" flag; 25's replay playback for watching in game |

Suggested order: 23, 24, then 26's upload and web page (steps 1-3, 5,
6), then 25, then 26's in-game watching (step 4), which plays replays the
way 25 does. Each phase is a separate branch and PR.

#### Phase 23: Gameplay state map

Find, by address, what the other three phases read and write. Record the
findings in `docs/DEVELOPING.md` "Bring-up notes"; no player-facing change.

1. **Session lifecycle.** The functions for run start, Restart Run, Leave
   Mountain, level load and unload, and challenge start, success and fail.
   A native hook on each, with an opt-in log line (`AMPED2_GAMEPLAY_TRACE`).
2. **The rider object.** Position, orientation, linear and angular
   velocity, grounded or airborne, stance, trick and animation state.
   Start from the drop-point spawn (it writes `DropLoc` into the rider)
   and use `RECOMP_WATCH` / `RECOMP_FIND_FLOAT` to confirm.
3. **Score state.** Run score, combo, style meter and multipliers, the
   session counters the HUD draws (`$TrickScore`, `$HighScore`,
   `$MediaScore`), and where the challenge scripts keep their progress
   (Lua tables in the guest heap, or native counters).
   **Challenge progress in full** (Phase 24 undoes it): for gaps
   (`JumpGap.scr`, the gap sparkles at 0x001A2460) and snowmen
   (`ExplorationItem.scr`, 0x001B1BC0), where "found" is stored, what a
   find changes on the object (hidden, script state, sound, HUD count),
   and whether the find is written to `Career.progress` at once or only
   at the end of the run.
4. **Records.** Where best score, best photo (media) score and best trick
   live in memory and in the `.records` file, and when the game updates
   them. **Read-only;** saves are never written by our code.
5. **Replay files.** Where `Career.rpl/.evt/.ActionMap` are written
   (cache partition or `UDATA`), when, and how Save Replay stores them in
   the Replay Theater. Enough of the `.rpl`/`.evt` layout to find the
   start position, length and frame rate (needed to trim a run in 25).
   **Partly answered (2026-11-07):** Save Replay makes a save of its own
   in `UDATA\4d530041\<id>\` named like `Replay5 LX2 Brd <rider>`
   (`SaveMeta.xbx`; photo-shoot replays are `Photo<n> <level>`), holding
   `Career.rpl`, `.evt`, `.ActionMap` (the same 9300-byte table as the
   disc's runs), `Career.parts` (the rider's look), `Career.boarder` and
   `career.sig`. Same format as the Pro replays (`.rpl` starts
   `02000000`, then bit-packed records of about 19 bytes; not decoded).
6. **Pad input.** Which buttons the game uses in a run: Back, L3 and R3
   (stick clicks), and the triggers. The chord in 24 must not collide.

**Exit:** every item above has an address and a one-line description, and
the trace shows a full run (start, tricks, a challenge, Leave Mountain)
in the right order.

#### Phase 24: Practice save state

**Behaviour (user's design):** a button chord stores a checkpoint; Back
restores the rider **and the score** to that moment. The checkpoint is
cleared when the level is completed or left.

1. **Input.** Detect the chord on the host, in the toolkit's pad layer
   (before the emulated USB report), so it works the same with every pad
   and keyboard. Default **L3+R3** (both stick clicks; the triggers are
   trick buttons). Configurable in `amped2.ini` `[Game] SaveStateChord`
   and `SaveStateRestore`. While a checkpoint exists, Back is swallowed so
   the game doesn't also act on it.
2. **Save** (only when allowed): rider on the ground, not mid-trick, not in
   a cut scene, menu or challenge transition. Otherwise a short "can't save
   now" notice. The copy is taken on the game's main thread at the top of
   a frame, never from the input thread.
3. **Restore** at the same safe point: rider state (position, orientation,
   velocity, so a gap can still be cleared), score, combo and meters, and
   **challenge progress: gaps and snowmen found after the checkpoint are
   undone** (user, 2026-11-07). The save copies the progress state Phase
   23 found; the restore puts it back and brings the found objects back
   (visible again, their scripts back in the waiting state, the CHALLENGES
   panel counts back). If the game writes a find to `Career.progress` at
   once, our code still writes no save: it restores memory only, and the
   game's next save writes the restored state. Then one frame of settling (camera snap, trail reset). A HUD notice
   ("Checkpoint saved" / "Back to checkpoint") through the game's own
   `$EventNotification` or the debug overlay.
4. **Cleared on** run end, Restart Run, Choose New Run, Leave Mountain,
   level change and challenge completion. Never stored to disk.
5. **Fairness.** A run that used a restore is marked **assisted**: no
   online submission (Phase 26). Whether career challenges still count is
   a setting (default: they count, since easing gaps and snowmen is the
   point).
6. A MODS AND GRAPHICS row "PRACTICE CHECKPOINTS: OFF/ON" (default OFF).

**Decided (user, 2026-11-07):** a restore undoes everything since the
checkpoint, gaps and snowmen included, so a checkpoint can't be used to
bank finds. This is the larger half of the phase: the score is a few
counters, the challenge state is spread over script tables and objects.
If a full undo proves unsafe for one challenge type, that type falls back
to "found stays found" and the plan notes it; the rider and score restore
ship either way.

**Risks:** restoring mid-air or mid-grind leaves the physics or animation
inconsistent (hence the "on the ground" rule); challenge scripts may hold
their own timers; an undone find may not reappear if the object was
freed rather than hidden, or the HUD count may drift from the script's.
Try ML1's gaps and snowmen first.

**Exit:** save before an ML1 gap, miss it, restore, clear it, with the
score back at the saved value each time; save, find a snowman and clear a
gap, restore: both are unfound again, visible, counted as before, and can
be found again; Leave Mountain after that saves the restored progress; the
checkpoint is gone after Leave Mountain; 30 minutes of use with no crash;
the default (off) changes nothing.

#### Phase 25: Developer challenges

**Behaviour (user's design):** a recorded run, or part of one, with its
tricks and score, that the player tries to beat, with at most three failed
tries, like the Pro challenges. **Menu (user, 2026-11-07):** Career ->
"DEVELOPER CHALLENGES", the second item, under "Ride!", with a description
that ends "For every 3 challenges won, you will be awarded a stat point to
add to your board stats." **Reward:** one stat point per three developer
challenges won.

1. **Recording. Done (2026-11-07): `tools/mods/dev_challenge.py`.** A
   developer saves a run with the game's own Save Replay; `list` shows the
   saved replays (level, board or skate, start position), `add --save ID`
   copies one (read-only) into `mods\packs\dev-challenges\recordings\` and
   its list `devchallenges.json`, `remove` and `build` keep the pack's
   loose entries in step, and the pack is listed first in `mods.json`.
   It does everything the proof of concept below did by hand, and its
   output is byte-identical to the play-tested pack. Until the menu
   exists, a developer challenge stands in for one of the level's Pro
   challenges of the same board type (`--slot`), so a win there is
   recorded as that Pro challenge's in the career save: test on a copy of
   the saves.
   **Proof of concept works (user's play test, 2026-11-07):** a local
   loose-entry pack made Laax 2's "Pro 3" replay the user's saved
   `Photo2 LX2` run (`Pro\dev1.*` in `LX2.res`, `ProReplay =
   "Pro\\dev1"`). The pro rode the recorded run, there were tricks to beat
   (3, as many as the run had) and the three strikes counted. What it
   took, and what the tool must do:
   - **Start position.** A `.rpl` starts with `02000000 00` and the first
     position as three int16 X, Y, Z in 1/20 m. Recordings start within
     3 m of the drop point they were ridden from.
   - **Drop point type.** The session follows the drop point's `Type`;
     only a `"Pro"` drop point starts a Pro challenge. So the tool moves
     (or adds) a `Type = "Pro"` drop point, rather than pointing the
     challenge at the recording's own (photo-shoot) drop point. The
     drop points exist twice, identical: `<Level>.res`
     `<Level>_DropPoints.lua` and `Levels.res` `<Level>/<Level>_droppoints.lua`.
   - **Head start.** The disc's pros start 21-40 m ahead of the player
     along `DropDir`; with the player on the recording's own start, the
     pro spawned inside them. Moving the drop point (and its camera) 20 m
     back along `-DropDir`, plus 1 m up, works ("like a charm").
   - **The pro's look.** `ProParts` names a look file; a saved replay
     carries the rider's own (`Career.parts` / `Career.boarder`, plain
     Lua `BoarderParts` / `BoarderDefinition` tables, as the pros'
     `.parts`/`.boarder`). Added as `Characters\pro\pro.res\ProParts\
     Dev1.parts`: the pro rides in the recording rider's look.
   - **Not yet: the pro's name and picture.** The challenge intro and
     the avatar still show the disc pro (Mitch Nelson). The names are a
     fixed UTF-16 table in `default.xbe` (around 0x33FA04, `ProName%d`
     at 0x335D9C), the pictures GUI textures (`Pict_Pro_Mitch.xpr` in
     `Textures.gfx`). Needs a native hook that substitutes the
     developer's name (from the `.boarder` `Name`) and a picture.
   - **Win and fail both work** (user, 2026-11-07): beating the run, and
     failing by a lower score, a missed jump or bails.
   - **Board or skate:** a board run in a snowskate challenge fails at
     once (tricks go through the wrong `.ActionMap` table).
2. **Trimming** ("a section of a run") needs the `.rpl`/`.evt` layout from
   Phase 23.
   **Built (2026-11-09):** `add --from/--to` (seconds) or `--marks` cuts a
   run to a section (checked in the game: a 2-trick challenge from 10-30 s
   of the Photo2 run); L3+R3 marks in `test\devchal-play.cmd`
   (`AMPED2_DEVCHAL_RECORD=1`, XInput thread, src/main.c) go to
   `devchal-marks.json`; the clock was seen starting at ChooseDropPoint, the
   presses themselves need a hand test (scripted input is not XInput). The
   `.rpl`/`.evt` layouts used are in DEVELOPING.md.
   **Fixed (2026-11-11): replay coordinates are kept modulo 1000 m** (the
   disc's ML1 pros decode 1000 m short in X of their drop points); the tool
   now unwraps them and finds each run's offset from its drop point. The
   user's ML1 run plays with the pro ahead. The note below is the hunt.
   **Was open (user's test, 2026-11-09): an ML1 developer challenge fails at
   once.** Replay6 ML1 (`151C6100500E`), cut 0.9-82.5 s and also uncut:
   "GO!", "Slow Down", "Ahead of the pro", three misses, "Challenge
   failed", the pro never leads. The HUD reads the recording ("1 OF 9",
   pro score 42,677), the drop point sits at the section's start, the
   challenge and drop-point templates match LX2's, and the recorded rider
   starts moving at 2.5 s as dev1 does. Ruled out: the cut's first record,
   the pro folder's case (ML1 has "pro/", fixed anyway). Leads: this run
   crosses X = 0 (a coordinate that jumps 1 -> 19994 there, so near the
   origin the encoding differs; whether the game's own reader copes, and
   whether the start of this run is affected); whether the pro waits for
   the player on ML1 (compare a disc ML1 pro started the same way:
   StartDevChallenge("ML1", "Pro3")); a run recorded on LX2 or another
   level away from X = 0.
   **Marking the section by pad (user, 2026-11-09):** in developer
   recording sessions (`test\devchal-play.cmd`), L3+R3 during a run marks
   the challenge's start, pressed again its end, so a challenge can be a
   short, doable mid-run section instead of a whole run with three misses.
   Plan: (a) a native check of the pad each frame (only with a recording
   switch set, e.g. `AMPED2_DEVCHAL_RECORD=1`): on L3+R3 note the player's
   position and the time since the run started, show a short confirmation
   (sound or HUD text), and write the marks to `devchal-marks.json` beside
   amped2.ini, tagged with the level and the run; (b) `dev_challenge.py add
   --save ID` picks the marks for that saved replay and cuts `.rpl`/`.evt`
   to the section, starting the drop point (and the 20 m head start) at the
   start mark. (b) needs the `.rpl` frame layout and the `.evt` event
   times decoded (Phase 23 item 5): first finding is that a `.rpl` starts
   `02 00 00 00 00` then int16 X, Y, Z in 1/20 m. Until then a challenge is a whole run started from a drop
   point; the tool adds that drop point (`DropLoc` = the run's first
   frame).
3. **Playing it: the menu.** Don't add to the career list: new entries
   would shift the challenge indices in `Career.progress`.
   - **Menu item:** the Career screen (`Shell.rui`, found and edited by
     `tools/mods/menus.py` the way it already edits the main menu) gets
     "DEVELOPER CHALLENGES" as its second item, under "Ride!", with a new
     action name caught by the native GUI-action hook (as QUIT GAME) and a
     help line in the string table: "Race runs recorded by the RE-Amped2
     developers: beat their tricks and score with no more than three
     misses. For every 3 challenges won, you will be awarded a stat point
     to add to your board stats."
   - **List screen:** a reused list scene (the Replay Theater's or the
     challenge checklist's) showing each challenge's title, level, board
     or skate, and won or not. A screen of its own, pushed with
     `$FlyButton` + `PushMenu`, with its own description per challenge:
     Career's help card must not show there (user, 2026-11-07). **Done
     (2026-11-07):** the Career item (menus.py edit 10) opens
     the list screen, a scene with Career's list layout and its own
     items. The game opens only screen names default.xbe registers, so it
     takes the place of an unused Xbox Live screen, `Base.rui`
     `Scenes/PlayerFeedback.*` (a new `DevChallenges` scene never opened;
     DEVELOPING.md, "GUI screens are registered natively"). It shows
     "NO CHALLENGES YET" from the menu mod, or
     the pack's challenges (`dev_challenge.py build` writes the scene and
     its strings as loose entries; the strings start from the menu mod's
     `Base.rui` tables, so rerun `build` after `menus.py`). For now an
     item's help says which mountain and Pro challenge it stands in for,
     and A goes to the mountain list (`PushMenu("LevelSelect")`). The pro
     pictures are strings too: `<Level>_<ChallengeID>` = `Pict_Pro_<name>`
     (e.g. `LX2_ProChal3`), names `ProName<n>`.
   - **Starting one (user, 2026-11-07, after checking the list):** A on a
     challenge loads it straight away. No mountain list, no drop-point
     menu, no Pro challenge taken over, and the mountain need not be
     unlocked. The item's help names the mountain and says A starts it;
     nothing else for the player to do. Plan:
     The challenges are reachable only from Career > DEVELOPER CHALLENGES,
     never from a stage's drop-point menu under RIDE! (user, 2026-11-07).
     1. *Its own challenge, not Pro N.* **Done (2026-11-07):** the pack
        appends drop point `Dev<n>` and `CHAL_PRO` challenge `DevChal<n>`
        (no rank, REWARD_NONE) to the level's scripts; the Pro challenges
        stay as on the disc. The drop point has `IsDebugOnly = true`, as
        the disc's own debug drop points, so the stage's menu does not list
        it (the flag lands in byte +0xA of the parsed drop point,
        `0x000A5EA0`). Still to check on screen: hidden from the menu, and
        the checklist and "Own the mountain" counts unchanged.
     **Steps 2-4 done (2026-11-07), checked from the title screen** (a
     scratch pack's Start calls the command, save copy with Laax 2
     locked): Laax 2 loads and opens on the Pro challenge intro of the
     developer run, no drop-point menu. `StartDevChallenge("LX2", "Dev1")`
     takes the level and drop point as arguments (the tool writes them
     into the item's action), so there is no table file to keep in step.
     Details in DEVELOPING.md, "Starting a level and a drop point
     natively". Not yet checked from the Career list itself.
     2. *A native command* beside QuitGame (`recomp_manual.c`, the
        `sub_00218140` wrapper): `StartDevChallenge(n)` reads challenge n's
        level and drop point from a small table the tool writes, sets the
        level the way `SelectLevel()` does without the unlock check, and
        runs what `LaunchGame()` runs (handler `sub_00102630`).
        `SelectLevel()` (handler `sub_001E0F50`, `this` = the LevelSelect
        scene) takes the selected entry from the list (`this+0x3C` ->
        `+0x24` index, `+0x4C` array). An entry has the locked flag at
        `+0x1C` (zero: locked sound and return), strings at `+0x08`,
        `+0x28` and `+0x3C`, and `+0x2C`. It copies `+0x2C` into the
        next-level object `0x003AD748` (`sub_00020C30`) and `+0x28` into
        `0x003AD758`, then calls `sub_000200B0` on `0x003AD748`. The
        native command needs Laax 2's entry (find the table the list is
        filled from) and must do the same without the `+0x1C` check.
        Because the drop point is debug-only, the in-level part (step 3)
        must start it by ID, not through the menu's list. Leads for the
        level entries: LevelSelect's class (object `0x003E3600`, vtable
        `0x003661E8`) fills its list when pushed, slot 6 `sub_001DEBF0` ->
        `sub_001DF370` (reads `0x003ACD24`, `0x003ACD0C`, `0x003AD748`;
        calls `sub_001DF680`, `sub_001DFBA0`). A test harness that needs no
        menu walk: rewire the title's Start (Shell.rui
        `IntroMovie.actions`) to `StartDevChallenge(1)` in a scratch pack,
        `RECOMP_PAD_SCRIPT=15000:start`, shots every 3 s (DEVELOPING.md,
        "GUI screens are registered natively").
     3. *In the level,* where the drop-point menu would open, a pending
        dev challenge picks its drop point and starts it as
        `ChooseDropPoint()` does (handler `sub_0010DA50`, Game.rui
        `DropPoint.actions`). Leaving the run (pause menu, end of run) goes
        back to the DEVELOPER CHALLENGES list, not the level select
        (`LaunchShellToCareerLevelSelect`, handler `sub_00102360`, is
        the existing way back).
     4. The list's A action becomes `$FlyButton` + `StartDevChallenge(n)`;
        the tool writes the table with each challenge's level and drop
        point.
     The handlers were found from their names' registrations
     (`ecx = <handler>` after `eax = <name>`).
     **Checked from the list (2026-11-07, fresh save, menu walk: Career >
     DEVELOPER CHALLENGES > A):** Laax 2 loads, the drop-point menu is
     skipped, the PRO CHALLENGE intro shows and the run starts. Pause >
     Choose New Run comes back to the DEVELOPER CHALLENGES list. Leave
     Mountain and the end-of-run menu's Change/Leave Mountain take the same
     way back (`sub_00102360`, then the shell's LevelSelect push becomes
     the list); not seen on screen, nor the end of a won or failed run:
     scripted input never finished a run.
     **Fixed (2026-11-09): the challenge runs as a Pro challenge.** The
     level's challenges are loaded when the run starts (`sub_0004A700`,
     vtable `0x00347814`, calls the loader `sub_0005C450`), each with its
     state from the career's own `<L>_Progress.lua`; a challenge missing
     from it parses as Locked and is switched off (`+0x4C`). After that
     load, a Locked developer challenge of the run is set Available in
     memory (the loader's own defaults); the career's file is not touched.
     Checked on a copy of the user's save: "1 OF 3", the misses, "Pro
     Trick Score", launch circles. (The career is signed, `career.sig`:
     editing its progress file hangs the load.) Leave Mountain and the
     list's header after a run were fixed too. The note below is how it
     was found.
     **User's hand test after that (2026-11-09):** runs as a full challenge,
     won, the ways out work. Two open problems:
     - *Replays fail at once after a win.* A challenge missing from the
       career's progress inherits the previous entry's leftovers in the
       loader (here `RecordHSlegend`: LockedByChallenge LegendChal, part
       State/StateOnComplete Complete), and the game saved that into the
       test career after the win. Fix to make after the load, in memory:
       challenge record (`+0x38`) state Locked -> Available and Complete ->
       Improve, on complete Improve, LockedByChallenge count (record
       `+0x28`, vector at `+0x24`) 0; the part (challenge `+4` vector,
       element 0; Pro part vtable `0x0034A268`) record at part `+0x18`, the
       same states. Layout read from dumps, not yet tried.
     - *No stat point.* The win was counted only on the way out
       (`devchallenges.json` got dev1), after the end of the run; the
       end-of-run update `sub_00018B40` was never seen running in career,
       so the skill-point trick there never fires. Needs the career's own
       end-of-run reward path (EarnedSkillPoints message 0x003E32D0,
       SkillsPoints_InGame 0x003E3208) found and driven, or a frame hook
       during the run.
     **Was open: `DevChal<n>` never runs as a Pro challenge (user's hand test,
     2026-11-07).** The player starts at `Dev1`, but there is no pro, no
     markers and no score (with a "New" challenge only its intro card
     shows); with no input the player's own rider rides and does tricks.
     Started the same way on the same save, `Pro1` (ProChal1) runs fully:
     "1 OF 10", the miss markers, the target score, launch circles. So the
     start path is right and the challenge itself is the problem. Ruled
     out: the lent menu item (the drop point now stays in it); a
     `<L>_Progress.lua` entry for `Dev1`/`DevChal1` (Available, no locks;
     no change). Leads: the game knows Pro challenges by ID. The career
     drop-point menu adds only the fixed names Sponsor1-3, PhotoShoot1-3
     and Pro1-3 (`0x0010C416` on, `sub_000A1E70` by name), plain drop
     points only of type 0, 4 or 9 (`0x0010C205`); challenge code finds
     "ProChal" in the ID and reads its number 1-3 (`0x0004CC3F`,
     `strstr` + `atoi`); the end of a run builds "ProChal%d" from a pro
     index (`0x00016F7B`, `[obj+0x40]`). Next: find where a run starts a
     CHAL_PRO challenge's pro and HUD, and whether an ID like
     `ProChal4`/`ProChalDev1` or a temporary in-memory stand-in for a
     ProChal slot gets it running without touching the career's records.
   - **The pro's name and picture** in the intro and the avatar: a native
     hook on the fixed pro-name table (see above) gives the developer's
     name and a generic picture.
4. **Results and the reward.** Wins, best score and tries go to our own
   `devchallenges.json` beside `amped2.ini`, not to the career save. On
   every third win, the player gets one stat point through the game's own
   reward path (the one a `REWARD_PROSKILLPOINTS` or
   `REWARD_SCORESKILLPOINTS` challenge takes, "EarnedSkillPoints"), so the
   career save changes only the way the game itself changes it. Each
   point is awarded once (the count of points given is kept too), and a
   challenge counts once, however often it is won.
   **User, 2026-11-09:** best score and tries are not needed. The intro
   must show the developer: per challenge a display name and a 128x128
   portrait (the pros' `Pict_Pro_<name>.xpr` in `Gui/Textures/Textures.gfx`
   are 128x128, one byte per pixel, no mips; loose entries can add to a
   .gfx). The picture is data (`<L>_<ChallengeID>` = texture name in Base.rui's
   strings, e.g. `LX2_ProChal3 = Pict_Pro_Mitch`); the name needs a look at
   where the intro takes it (the fixed `ProName%d` table, PLAN above). The
   current dev1 (3 jumps) is a test run, not for release.
   **Works (user's hand test, 2026-11-09):** a won developer challenge is
   added to `devchallenges.json`, and the third win gave one stat point
   through the game's own "new skill point" screen; the career's
   NumScoreChalDone stayed at its value (60). What it took, beyond the
   design below: the win shows on the challenge's *part* (its record
   goes 1 -> 3; the challenge's own record stays 1 during the run), the
   challenge and part load as Available every time so the change shows,
   and the end of a developer run takes the normal rewards (end-of-run
   sub-state 0, `sub_00017840`) instead of the Pro ones (1,
   `sub_00017D60`, no skill-point check) when a point is due. The
   end-of-run update `sub_00018B40` runs only after a run really ends,
   which no scripted probe reached. Still open: best score and tries are
   not recorded; the career's progress keeps a `DevChal1` entry the game
   saves (Improve), as for any challenge.
   **Built (2026-11-07), then fixed as above:** `devchallenges.json`
   beside `amped2.ini` holds `"won"` (pack IDs) and `"points"` (given). A
   win is the challenge's state turning 2 or 3 ("Completed"), looked for
   every frame of the end-of-run update (`sub_00018B40`, flow object
   `0x003AD688`) and on every way out of the level. When wins / 3 is more
   than the points given, the next skill-point check of the end of a run
   (end-of-run state 2, `sub_00017840`) sees `NumScoreChalDone` two higher
   per point for that one frame, so the game shows its own
   "EarnedSkillPoints" message and stat screen, and the count goes back
   down at once (the career keeps only the spent point). Best score and
   tries are not recorded yet. A test switch, `AMPED2_DEVCHAL_FAKEWIN=1`,
   counts a dev challenge as won as soon as it is checked; with two other
   IDs already in `"won"` the third gives the point. The probes never
   reached the end-of-run update (no run finished), so the award and real
   win detection need a hand test. To check: the win probably also marks
   `DevChal1` completed in the career's level progress, as any challenge
   (and may count toward its totals).
   **User's retest (2026-11-11):** no crash; both BR2 challenges started
   on the right map, but not active (no pro/HUD, no rings) - the
   missing-progress-entry problem below; the photo run-up (40 m) was too
   short for the lift-wire jump (`--runup`, commit after e9c40bc).
   `career.sig` = a table of the save's files (name, offset) and a 24-byte
   signature each: signed per file by the game's XAPI code (not the
   toolkit), so re-signing needs the game's key derivation.
   **Decided (user, 2026-11-11): in-memory entries** (option a below), not
   re-signing. Approach: inside sub_0005C450 the career progress is loaded
   by sub_00022CB0 at 0x0005CFAB (path [ebp+0x74], table out [ebp-0x50C]),
   then "Progress" is fetched (0x0005CFBD) into [ebp-0xD4], then each
   challenge's entry by ID (sub_000EAE50 at 0x0005D6F8). None of these are
   reached through a vtable, so: find what sub_00022CB0 runs (a Lua chunk
   from the file's text?) and a hookable point (ICALL) in it or in the
   file read where the parsed Progress table can get, for each DevChal<n>
   of the level, {State = "Available", StateOnComplete = "Improve",
   Parts = {{State = "Available", StateOnComplete = "Improve"}}} - only in
   memory; the game then saves them signed. Check that the career's
   signature is not re-checked on that read (a hand-edited file hung the
   load). Test on fixtures devchal-now (BR2 dev3/dev4 missing) and
   devchal-won.
   **Done (2026-11-11), user's hand test on the devchal-play save:** both
   files reach Lua through luaL_loadbuffer, whose reader getS (`0x000F3640`)
   is called through a pointer, so `amped2_lua_getS` wraps it: while the
   challenges load it notes the `DevChal<n>` IDs of `<L>_Challenges.lua` and
   hands Lua a second piece after the career's `Progress` text that adds the
   default entry for each ID the career lacks (DEVELOPING.md, "Starting a
   level and a drop point natively"). BR2 line and BR2 photo now load
   active (log: "progress: entries for 2", "DevChal3 ... state 1, active
   1"): a pro, HUD, miss markers and target score; rings and the score.
   No hang, so no signature check sees the change. Not rechecked: LX2/ML1
   (their careers already list their entries; the `== nil` test leaves
   those alone). The scripted title probe stopped launching levels today,
   with or without this change (diag devchal-pe3a); not looked into.
   **Next (user's hand test, 2026-11-11):** BR2 line starts with 2 misses
   and the pro far ahead, out of sight: the pro should start where the
   player starts now, the player behind that again. BR2 photo: score to
   beat 75,000, and the player must start further back to have the speed
   for the first jump. **Built (2026-11-11), to hand-test:** a Pro
   section's pro now starts `--runup` m (40) back up the line from the
   section and the player `HEAD_START` (20 m) behind the pro; where the
   line runs out (the run's start), the run-up goes on straight back
   against the rider's first direction. BR2 line re-added: the pro from
   2.44 s, where the player started before, the player 19 m behind it.
   BR2 photo re-added with `--score 75000 --runup 100`: the player 98 m
   before the first ring (45 m of line, 55 m straight back).
5. **Root cause, fixed 2026-11-11 (above):** a challenge missing from the
   career's existing `<L>_Progress.lua` is read through stale locals in the
   loader (`sub_0005C450`; crash for the user at 0x0005D786 reading its
   "Parts", crash report 20261111-145855), so it loads, is left out or
   crashes depending on what memory held. The career file is signed
   (`career.sig`; a hand edit hung the load), but the game re-signs when it
   saves (it saved DevChal1 after the LX2 win). Fix options: (a) give the
   loader real entries: wrap the progress-file load so the parsed Lua table
   gets DevChal<n> entries before the loop (find where sub_0005C450 loads
   it, `0x0005CFAB` sub_00022CB0, and a hookable point before); (b) let the
   port re-sign the career after adding the entries (the toolkit's
   XCalculateSignature). Until then BR2 line may crash; dev challenges are
   back at the end of the list (no crash seen there).
5. **Next (user's hand test, 2026-11-11):** BR2 line (Pro) and BR2 photo
   had no pro/HUD/rings: log "DevChal3 at 00000000" - amped2_find_challenge
   scans only to 0x04000000 and the challenge objects were above it in the
   user's run (map is g_xbox_map_size / g_xbox_total_ram); scan the mapped
   size. And: the player starts 40 m back up the recorded line before the
   section (Pro: the pro from the section's start, so >= 40 m ahead; photo:
   rings from the section's start); from the run's first position when the
   section starts sooner.
5. **Developer photo shoots: built (2026-11-11, commit a9b9239)**, checked
   in the game with Replay8 BR2: intro, 10 rings along the line, 10,000
   points to beat, a missed ring fails. Not yet: a win by hand, the stat
   point after a photo win (its drop point type is Sequence, not Pro: the
   end-of-run switch to the normal rewards only handles sub-state 1), the
   run's own photo score as the default target.
   **Planned as:** First recording:
   Replay8 BR2 (`2F6DDEB4737B`, marks 6.66-19.42 s, in the devchal-play
   test save). Plan: `add --photo` writes a `CHAL_MEDIASEQ` challenge
   DevChal<n> (copy of the level's PhotoShoot challenge: its parts,
   evaluator, `RingArrayFile`), a `Type = "Sequence"` drop point Dev<n> at
   the section's start (as for Pro sections), and a ring file
   `Levels\<L>\photoshoot\dev<n>.lua` (`MediaRings` points) placed
   along the recorded line, unwrapped as for Pro runs (positions are kept
   modulo 1000 m); target `Value` = the run's photo score if the `.evt`
   carries it, else `--score`. The native side should need nothing new
   (start, win, stat point already per challenge); check that a
   `Sequence` drop point starts through the same push and that the win
   shows on its part. Then the list item says "photo".
   **Was: Developer photo shoots: possible.** A photo shoot is a
   `CHAL_MEDIASEQ` challenge whose `RingArrayFile` (e.g.
   `Levels\LX2\photoshoot\ps_1.lua`) is a plain list of `MediaRings`
   points, with the score to beat as `Value`. A developer photo shoot puts
   rings along the developer's own line and sets their photo score as the
   target; it starts from a `Type = "Sequence"` drop point (the photo
   shoots' type). Needs the `.rpl` positions over the whole run (Phase 23,
   item 5), not just the start; the target score comes from the
   recording's `.evt` or is typed in. Shown in the same menu, marked
   "photo".
6. **Distribution.** The `.rpl` and `.evt` files are made by a player and
   hold no game data, so the project may ship them. The `.ActionMap` is a
   snapshot of a game table (8 versions across 441 disc files): the
   recipe copies the matching one from the player's own disc at install
   time. The look files (`Career.parts`/`.boarder`) name the game's
   meshes and textures only; check them before shipping a recording.

**Exit:** three developer challenges on two levels, played from Career ->
DEVELOPER CHALLENGES; the pro rider follows the recording, in the
developer's look and name; three misses fail the challenge; a win is
remembered; after three wins the player has one more stat point to spend,
and the career save differs only by it; one developer photo shoot.

**The intro/end card and the list (user, 2026-11-11). Built 2026-11-12 (7440a21, 48e5728): title, Nico-D and banter verified in game; the picture, the text box's stat-point note and the list's green check wait for the user's test. See DEVELOPING "The intro/results card".**
- The card says "DEV CHALLENGE" / "DEV PHOTOSHOOT" (not "PRO CHALLENGE" /
  "PHOTO SHOOT"), the developer's name (Nico-D, the `.boarder` Name) and
  portrait (`mods\packs\dev-challenges\art\nico-d.png`, the user's photo,
  512x512; the pros' pictures are 128x128 `Pict_Pro_<name>.xpr` in
  `Gui/Textures/Textures.gfx`). A photo card shows no "Sponsor:" / "Likes:",
  only Nico-D, and a short, precise, humorous snowboard line where "Big
  Air" is now.
- The list: a green checkmark after a won challenge's title.
- **Found (2026-11-11):** the card is the PreRun screen, filled natively
  (around `0x0004C435`-`0x0004D876`) from Base.rui string keys:
  `PreRun_Pro_Title` (ref `0x0004CAB3`), `PreRun_PhotoShoot_Title`
  (`0x0004C435`, `0x0004D0F4`), `PreRun_Sponsor_Name` / `_Likes`
  (`0x0004C561`, `0x0004D876`), the likes as `SponsorLikes<kind>` (Big Air
  = `SponsorLikesBigAir`), the pro's name `ProName%d` (`0x0004CD54`; index
  probably from "ProChal" + digit, `0x0004CC3F`, which a DevChal ID lacks),
  the picture `<L>_<ChallengeID>` = texture name (e.g. `BR2_ProChal3 =
  Pict_Pro_Bobby`; a `BR2_DevChal4` string can name our own texture, tool
  only). Each key goes through `sub_00012290`/`sub_000122B0` (String) and
  the lookup `sub_000B1E20` (key String in eax, push table `[0x0038CDF4]`,
  push out; "Package.Key" splits at '.', packages at table `+0x1434`,
  `sub_000B2990`, then `sub_000B4A90`). All direct calls: wrapping the
  lookup needs it in `config/manual_functions.json` and a regeneration
  (callers then go through the manual lookup); the alternative is
  swapping the loaded table's entries in memory while a developer challenge
  runs. Next: decide that, then the portrait texture (format of the
  pros' 128x128 xpr) and the list's won marks (the list is built by the
  tool, so a native swap of the item text when the list opens).

**Release target (user, 2026-11-11):** the next release ships 6 or 9
developer challenges, so players can earn up to 3 extra stat points.
Kept so far (user's hand tests): dev2 ML1 line (Pro section) and dev4 BR2
photo (75,000). Removed: dev1 (LX2 Photo2 line, the first test run) and
dev3 (BR2 line, the pro still far ahead after the countdown hold; to be
recorded anew). Note: `add` reuses the first free ID, so a new dev1/dev3
would count as already won in a test save whose `devchallenges.json` lists
the old one.

#### Phase 26: Online high scores (opt-in)

**Behaviour (user's design):** shared "live" high scores per level, with
the rider name: best score, best photo score, best trick. **Every entry
carries the run's replay**, for verification and bragging rights, and
the board is an **honor system** (user, 2026-11-07): no anti-cheat, the
replay is the proof, and anyone can watch it.

**Before any code, three decisions:**
- **Privacy.** Today "the game makes no network connections" (checked
  2026-10-31) and the installer links a privacy policy that says so. This
  phase makes it opt-in (off by default, asked once), updates the policy
  and the README, and sends only the rider name, level, category, score,
  game version, a random install ID, the list of active gameplay mods and
  the replay. A replay holds the rider's motion and trick events, nothing
  personal. No account, no e-mail.
- **Honor system.** An open-source client can't be trusted, and this
  phase doesn't try: no score checks against the replay, no signing. What
  keeps the board honest is that every record can be watched. The server
  only guards against abuse, not cheating: a size cap per upload, rate
  limits per install ID, a "report" link and a moderator delete. Runs
  that used a checkpoint restore (24) are not sent (the replay would show
  the jumps anyway); runs with gameplay-changing mods (e.g. an edited
  `TrickInfo.lua`) are sent with a visible "modded" tag.
- **Hosting and cost.** Recommended: a small HTTP API on Cloudflare
  Workers, with D1 (SQLite) for the entries and R2 for the replay files,
  owned by the maintainer's account. A replay is about 50-150 KB (the
  pro and ambient runs are 40-100 KB of `.rpl` plus `.evt`; a full career
  run may be longer, measured in Phase 23), so the free tiers cover
  thousands of records. Only replays still on a board are kept; a beaten
  entry's replay is deleted. Supabase (Postgres plus storage) is the
  alternative. Not dreamlo-style services (plain HTTP, no file storage,
  no moderation).

1. **Capturing the replay.** The game overwrites `Career.rpl`/`.evt` on
   every run, so the client copies them the moment Phase 23's records
   hook sees a new personal best, before the next run starts, into a
   local `replays/` folder beside `amped2.ini` (never into the save). One
   whole-run replay serves all three categories; for best trick and best
   photo the entry also stores the time of that trick or photo (from
   `.evt`), so viewers jump straight to it. Only `.rpl` and `.evt` are
   uploaded: if `.ActionMap` turns out to be game data (see Phase 25), the
   viewer supplies it from the player's own disc.
2. **Service:** `POST /scores` (entry plus replay, one multipart upload),
   `GET /scores?level=&category=` (top 100, best per rider name),
   `GET /replays/<id>` (the files), `POST /report/<id>`. Source in its
   own repository (MIT), not in the game's.
3. **Client upload:** from a background thread (WinHTTP on Windows,
   libcurl on Linux; credit it in `NOTICE.md`), never from a game thread,
   with retries and an offline queue (the entry and its replay copy stay
   in `replays/` until sent).
4. **Watching records in game.** An "ONLINE RECORDS" screen (a stubbed
   Xbox Live scene reused) lists the boards; choosing an entry downloads
   its replay and plays it in the level, the way the game plays a Pro
   rider's run: through the loose-file overlay, as a data-described
   session (the Phase 25 route), never by writing into the Replay
   Theater's save slots. "Race this run" turns the same replay into a
   Phase 25 challenge, three tries included.
5. **Web page** served by the same Worker: the boards, rider names, tags
   and a download link per replay. A 3D web viewer is out of scope.
6. **Settings:** `[Online] Enabled`, `RiderName` (defaults to the
   profile's name), a MODS AND GRAPHICS row, and the installer's opt-in.

**Exit:** two machines submit records and see each other's on the web
page and in game; each entry's replay downloads and plays back in the
right level, matching the run that was recorded, and the best-trick and
best-photo entries start at the right moment; a checkpoint-assisted run
is not sent and a modded one shows its tag; a beaten entry's replay is
deleted from storage; with the setting off, no network connection is made
(checked with a packet capture); a game started offline queues and sends
later; no frame-time change while uploading.

---

### Phase 27: arm64 Linux and macOS (the road to Android and Switch)

**Why now (user, 2026-11-18):** the next release's focus is the game, the
Linux version and other platforms: PS5, Xbox Dev Mode, macOS, Switch and
Android. Three of those (Apple Silicon macOS, Android, Switch) are arm64,
so an arm64 build is the shared first step, and it can be built and run
here without Arm hardware: cross-compiled in WSL, run through qemu-user.

**Status (2026-11-18): the arm64 Linux build compiles, links and boots.**
- `cmake/toolchains/aarch64-linux-gnu.cmake` cross-compiles on Ubuntu with
  multiarch (arm64 SDL2, epoxy, GL, OpenSSL and ffmpeg from
  `ports.ubuntu.com`). All of the generated code compiled for aarch64 on
  the first try: the lifter's SSE helpers are lane-wise C, and the x86
  intrinsics in `recomp_types.h` all have portable fallbacks.
- One toolkit fix to link: this fork's APU file had lost upstream's arm64
  APU register trap (`apu_hook_handle_mmio_posix`, the A64 decoder over
  the signal's ucontext). Restored (xboxrecomp `arm64-port`).
- Under qemu-user (software rasteriser, 150 s): no crash; the guest memory
  is mapped at `0x400003631000`, far above 4 GB, which is what macOS
  forces (`__PAGEZERO`), so the offset path works; the APU runs at about
  1570 frames/s through the arm64 register traps; the game reads the
  front end's archives (about the point x86 reaches in 20 s).
- On x86 Linux the guest memory is also placed by the OS at a high
  address (the POSIX span is reserved with no hint), so the macOS memory
  situation is already exercised by every Linux run.

**macOS.** Expected to need little beyond a build: upstream's toolkit
already handles arm64 macOS (OS-chosen base when the low bases sit in
`__PAGEZERO`, Apple's ucontext layout, QoS on the guest thread). Done:
`nv2a_gl.c` asks for a forward-compatible core context on Apple, without
which macOS gives no 3.3 context. The GL back end uses nothing above 4.1
unconditionally (`glBufferStorage` is optional). Still to do, on a Mac:
a native build (Homebrew SDL2, libepoxy, OpenSSL, ffmpeg), the
`main.c` crash handler's Apple register names, and an `.app` bundle in
the Linux tarball's style (the player builds it from their own disc).
Cannot be tested without a Mac; the qemu run covers the arm64 half.

- **The GL back end draws on arm64:** under qemu with Mesa's llvmpipe
  (OpenGL 4.5 core), the title screen ("PRESS START TO BEGIN") is drawn
  correctly, with no shader failures: 159 flips and 2945 draws in about
  9 minutes (1.8 fps; the speed is qemu's, not the port's).
- **Clang** (x86-64 Linux) builds the whole game with no errors. It
  crashed at boot until the APU trap used the shared decoder: Clang turns
  DirectSound's register poll into `test dword [mem], imm32`, which this
  fork's private APU decoder lacked (xboxrecomp `75f674c`, checked on
  Windows too: ML1 rides, APU at speed). With it, the title runs at 58 fps.
- **Anisotropic filtering in GL** (`RECOMP_GPU_ANISO`, 16 by default), as in
  D3D11.
- **ML1 on Linux at 59 fps:** the Clang build riding ML1 through GL on the
  RTX 2070 (WSLg, D3D12 driver, anisotropy 16) drew 2949 frames in the
  50 s after the pad walk reached the slope; earlier measurements were
  43-50. Meets Phase 21's frame-rate criterion (the run's audio was the
  dummy driver, so not its sound half).
- **arm64 + OpenGL ES together** (the Android combination) under qemu:
  the title drawn correctly on ES 3.2, no shader failures.
- `install.sh` on an arm64 machine: the bundled xdvdfs is x86-64, so the
  installer now checks that it runs and otherwise takes one from the
  PATH (`cargo install xdvdfs-cli`).

**Next steps.**
1. A real arm64 machine (a Raspberry Pi 5, an Asahi Mac, an Arm laptop):
   the native build through `install.sh`, and the frame rate in ML1.
2. Rendering differences on arm64: `rcpss`/`rsqrtss` become exact
   division instead of x86's 12-bit approximations; check a frame against
   x86.
3. CI: an aarch64 cross-compile job beside the Linux one (compile and
   link only).
4. **Android:** the same arm64 code, SDL2's Android activity, AAudio
   through SDL, and the game data in app storage; a Gradle wrapper around
   the CMake build. **The renderer is ready:** `nv2a_gl.c` has an OpenGL
   ES 3.2 mode (`RECOMP_GL_ES=1`, the default under `__ANDROID__`;
   xboxrecomp `bc4df0e`). Checked on Mesa's ES 3.2 (llvmpipe, SDL on EGL):
   the title with correct colours, and ML1 ridden with fog, shadows, the
   rider and the HUD, no shader failures in 2 million draws. Differences
   from desktop GL: RGBA uploads with a red/blue swizzle and a CPU swap of
   the presented frame, visibility tests that only say "any sample
   passed" (lens flares are all-or-nothing), no depth clamp without
   `GL_EXT_depth_clamp`. Mobile GPUs have no S3TC: texture packs in DXT
   fall back to the decoded game textures (the game's own textures are
   decoded on the CPU anyway).
   **APK built (2026-11-18):** with NDK 27.2 (API 29+) and SDL 2.30.10
   built for arm64-v8a, the whole game links as `libmain.so` (102 MB) and
   `android/build_apk.sh` packs a signed 28 MB APK with the SDK's own tools
   (no Gradle). Runtime changes for bionic and GLES are in xboxrecomp
   `619fb8c` (an `epoxy/gl.h` over the system GLES 3.2, no OpenSSL, no
   thread pinning, memfd through the syscall). The game reads `game/`
   from the app's external files folder (`Android/data/org.reamped2.app/
   files/game`), and logs to `amped2.log` there. Still to do: run it (an
   emulator with arm64 translation, then a phone), touch controls (a pad
   is the target for now), audio through SDL's AAudio/OpenSL path, and an
   installer step that builds the APK from the player's disc.
   **Boots on Android (emulator, 2026-11-18):** an Android 11 x86_64
   emulator image (KVM, run as root in WSL) runs the arm64 APK through its
   arm64 translation. With `RECOMP_EXT_VMA` (set by main.c on Android)
   every guest window maps; the APU runs at 1500 frames/s; SDL's window
   (GLES2 renderer) and OpenSL ES audio (48 kHz) open; the game reads its
   archives up to the front end and the first music track. The GL back
   end does not start yet: it makes a hidden window of its own for its
   context, and Android has only one window ("Android only supports one
   window"), so the run fell back to the software rasteriser (2 frames in
   70 s under translation; the screen stays black). The emulator's GPU
   (SwiftShader) is GLES 3.0 anyway. **Done since:** the GL back end's
   one-window mode (`RECOMP_GL_ONE_WINDOW`, default on Android; xboxrecomp
   `d5067dc`): the presenter makes its window GL-capable with the back
   end's attributes and no SDL renderer, and the back end makes its context
   on it and presents each flip itself (blit, flip, letterbox, swap).
   Checked under WSLg with `RECOMP_GL_WINSHOT` (the window's own pixels):
   desktop GL at 57 fps, and OpenGL ES 3.2 through EGL on llvmpipe, the
   Android path, both showing the title correctly. The movie overlay is not
   drawn in this mode yet.
   **In the installer (2026-11-19):** a tick box "Also build an Android
   app (APK)" plus "Install it on a phone connected over USB"; the work is
   `tools/android/build_android.ps1` (pinned OpenJDK 17, Google's
   command-line tools and SDL 2.30.10; Android SDK/NDK through sdkmanager
   after the player's consent; NDK build on Windows; APK with the launcher
   icon from `branding/RE-Amped2.ico`, signed with a key made on the PC;
   optional adb install and game copy). Checked end to end on this PC
   (a 27 MB APK); not yet a whole install with the option. The
   Windows-built APK is on the S25 since 2026-11-19 (amped2 `a8eec95`
   fixed its game copy, which had dropped the Animations folder level,
   and made Android read amped2.ini from the files folder and skip the
   boot movies until one-window mode draws them); ML1 58.5 fps. Movies are
   drawn in one-window mode since toolkit `a17c04e` (on again on Android),
   HD movie copies decode with MediaCodec on Android (amped2 `ecd555e`),
   and the phone install copies the mods, the HD movies on request
   (`8d7b3a0`). Linux and macOS stay
   their own install scripts, run on those machines.
   **Playable on a phone (2026-11-19, Galaxy S25 + Xbox Series X
   controller over Bluetooth):** ML1 holds 58.9 fps (GPU about 4.4 ms a
   frame) and the user played it. Two fixes in xboxrecomp `ab0f907`: pads
   that arrive after start-up are opened (on Android all do; only A got
   through before, as a key), and the GLES streaming rings are persistent
   through `GL_EXT_buffer_storage` (they mapped per upload: 1-2 fps).
   Sound plays well. Rumble works too (xboxrecomp `0ad2d35`: SDL 2's
   Android joystick rumble is unsupported, so the pad's SDL haptic device,
   its Android vibrator, plays it). **Open:** touch controls; the movie overlay in
   one-window mode; an installer path for the APK; a signed release key.
   **The title screen on a phone (2026-11-19, Galaxy S25):** fixed. The
   stall below was Android's 32 KB per-thread signal stack: ART chains every
   handler through its own on that stack, and the AC'97 trap path needs
   more, so it overflowed, faulted on its first push and looped (470,000
   faults a second). xboxrecomp `1dbbe0f` gives trapping threads a 512 KB
   alternate stack on Android. Now: the APU is started by the title (1500
   frames/s), GL comes up on the Adreno 830 (ES 3.2, one-window mode) and
   the title screen is drawn correctly at about 53 fps, no shader
   failures. Found with `RECOMP_FAULT_REPORT` (amped2 `ee7afcf`).
   **Next:** input on the phone (a Bluetooth or USB pad through SDL should
   already reach the emulated pad; touch controls after), then the menus
   and ML1 on the phone, the movie overlay in one-window mode, and an
   installer path that builds the APK from the player's disc.
   **First phone run (2026-11-18, Galaxy S25 SM-S931B, Android 17 / API
   37, Snapdragon 8 Elite, Adreno 830 GLES 3.2, 4 KB pages):** adb from
   Windows (`C:\Users\nicko\android-platform-tools`; WSL sees no USB).
   On this phone adb may write the app's `Android/data` folder directly
   (group `ext_data_rw`) once the app has run. The APK runs natively: the
   memory layout maps (all 28 mirrors, `RECOMP_EXT_VMA`), the one-window
   window opens, AAudio or OpenSL ES opens, and the game reads its
   archives up to `characters\boarder\MedHiResCharacter.gfx`, then stalls.
   No GL start, no draws; the APU's frame thread reports 0 frames/s from
   the first status line (1500 on the emulator), whatever the audio
   driver (OpenSL ES, AAudio, SDL's dummy). Pinning everything to one core
   (`RECOMP_ANDROID_CPU=7`) changes nothing, so it is not cross-core
   memory ordering. simpleperf (profileable APK) shows one guest thread
   looping through the signal chain: `fault_handler` ->
   `xbox_PosixMmioFault` -> `xbox_Ac97PosixFault`, again and again, so the
   game keeps writing the trapped AC'97 page, presumably waiting for the
   codec to report ready, which the stalled APU never does. The other hot
   thread is `nv2a_ack_thread` (sched_yield). **Next:** find why
   `mcpx_apu_frame_thread` makes no frames on the phone (throttle /
   `qemu_cond_timedwait` with bionic, `pause_requested`, or the thread
   never starting), e.g. by logging its loop; the fault log in main.c
   printed nothing in that run, also to explain. Test aids: amped2
   `d04e5f4` (`android_env.txt`, `RECOMP_ANDROID_CPU`, the fault log,
   profileable). Data setup for tests:
   `adb root`, push to `/sdcard/Android/data/org.reamped2.app/files/game`
   after the app has run once, then `chown` to the app's user and
   `restorecon` (SELinux label).
5. **Switch (homebrew):** devkitA64 + libnx, Mesa GL through libnx's
   EGL, the same arm64 code. Check the fixed 4 GB guest window against
   the Switch's address-space limits first.
6. **Xbox Dev Mode (Phase 13):** needs Visual Studio's UWP workload (not
   installed here) and a console for the spike.
7. **PS5 (Phase 14):** unchanged; research only.

### Phase 28: launchers (RecompLauncher, Quiver) — in 0.5.0

**Goal:** a player can install, set up, configure and play RE-Amped2 from
RecompLauncher without our wizard, with their saves backed up.

Done (2026-11-19, for 0.5.0):
- [x] `RE-Amped2-Setup.exe --prepare --game --dir [--menus] [--look]
  [--accept-tools]`: the wizard's InstallJob without a window, progress
  lines on stdout, exit codes 0-6 (installer/README.md).
- [x] `installer/recomplauncher.json` (validated against RecompLauncher's
  schema): disc check, prepare with licence and option ticks, start, saves,
  ten amped2.ini settings, folders, actions, exit-code messages.
- [x] `RE-Amped2-v<version>-Windows-x64.zip` from build.ps1 and the
  Installer workflow (prepare.version = release version, so updates
  rebuild).
- [x] Game: borderless in Big Picture mode (`RECOMPLAUNCHER_MODE`), exit
  code 10 when the game files are missing.
- [x] Tested with the zip unpacked as the launcher does: the failure exit
  codes, a full build (29.5 min) and a Big Picture start.

Open:
- [ ] Check the file in RecompLauncher's own Developer tools ("Add a build")
  and a real install from the launcher once 0.5.0 is published, including
  disc detection (the schema documents `xdvdfs` for Xbox 360 images) and
  how it edits the commented-out keys in amped2.ini.
- [ ] Linux through the launcher: `install.sh --prepare` (no prompts,
  missing packages as a message) and a Linux-x64 asset with the file.
- [ ] Quiver: no setup step or save locations in its public docs; ask its
  author whether a prepare-like step is planned.
- [ ] `game.dumps` from Redump (verified-disc badge), cosmetic.

### Phase 29: 0.6.0 — upstream sync, frame rate, wide screens, AUR

**Goal:** players' requests from 0.5.0 (higher frame rates, ultrawide), the
toolkit on upstream v0.18, RecompLauncher's changed spec, and an easy Linux
install on Arch-based distros.

Done (2026-12-02):
- [x] xboxrecomp fork merged with upstream v0.18.0; the game regenerated
  with its lifter (unimplemented sites 230 -> 167). `sub_002629C8` in
  `config/no_optimize.txt` (MSVC took 40+ min on it).
- [x] `FrameRate` (60 / display / 30-1000 / unlimited): the toolkit's
  pacers. The game steps by measured time (frame timer `sub_000269E0`), so
  its speed doesn't change. ML1 is CPU-bound at ~75-80 fps on a mid-range PC.
- [x] `AspectRatio` (16:9 / 21:9 / 32:9 / W:H / window): camera aspect in
  `sub_0015F810`, GUI squeezed about x = 0 in SetWorld `sub_00247D90`,
  presentation at the wide shape and black bars on D3D11 and GL (both
  window modes).
- [x] RecompLauncher: `inputs`, `keeps_copy`, `wrong-input`, "Already
  built", `RE-Amped2-Prepare.exe`; settings Frame rate and Screen shape.
- [x] Linux: AUR package `re-amped2` (tools/linux/aur.sh, CI job `aur`) and
  `install.sh --rebuild`.

Open:
- [ ] The hourly XACT hitch (dispatch lock held from guest `0x0030E3A3`
  while a DirectSound critical section is taken).
- [ ] Frame rate and screen shape in the RE-Amped2 menus (planned in
  Phase 31, 0.6.4).
- [x] The save indicator still draws at the far right on wide screens
  (outside the 16:9 middle). **Fixed 2026-12-22** with the rest of the
  edges: menus, film strips and the loading screen fill the screen, and
  what the title parks past the 16:9 edge (the save icon, the media
  score's `{0}`) stays hidden (`amped2_gui_draw`, recomp_manual.c).
- [ ] ML1 now and then has a bad ten seconds of pacing: `suite.ps1 -Cases
  ml1` had 38 resyncs in 5 bursts on the build before 2026-12-22's changes
  and none on its next run; the build after them had 18, 1 and 8 (limits 15
  resyncs, 1 burst).
- [ ] Faster levels at high frame rates: the guest code plus the push-buffer
  executor take ~13 ms a frame in ML1.

### Phase 30: 0.6.1 — RecompLauncher on Linux, no admin rights, achievements

**Goal:** the RecompLauncher developers' remaining points after 0.6.0 (a
Linux listing, no administrator rights, no self-update) and achievements
through Recomp Achievements.

Done (2026-12-03):
- [x] Linux launcher tarball `RE-Amped2-v<v>-Linux-x64.tar.gz` with its own
  `recomplauncher.json` and `RE-Amped2-Prepare` (tools/linux/
  launcher-prepare.sh); the people/AUR tarball renamed `-linux-source`.
- [x] Portable build tools under RecompLauncher, never installed: Windows
  (MSVC + Windows SDK from the VS manifest, CMake, Ninja, Python, JRE;
  Ninja build) and Linux (zig, CMake, Ninja, Python, JRE and the kit of
  SDL2/libepoxy/libcrypto from tools/linux/build-kit.sh, release
  `linux-kit-1`). Tested unelevated on Windows and in a clean Ubuntu
  container as a plain user.
- [x] Achievements and leaderboards (src/achievements.c,
  docs/achievements.md): events from the career save; the SDK fetched at
  a fixed commit (not MIT, not committed).
- [x] Confirmed: nothing checks for or installs updates.

Open:
- [ ] Best-trick leaderboards (301-310): need the run's best trick from the
  end-of-run results, not the save.
- [ ] RecompLauncher on a real Steam Deck; arm64 Linux portable tools.
- [x] AppImage (2026-12-03, for 0.6.3; the launcher's developers asked
  for one next to the tarball): `RE-Amped2-v<v>-Linux-x64.AppImage` from
  tools/linux/appimage.sh in the Linux CI job, the tarball's files plus
  AppRun. Tested unpacked as the launcher runs it (setup and game start)
  and as a plain AppImage.

### Phase 31: 0.6.4 — settings in the menus, a realistic test run

**Goal:** the frame rate, screen shape and resolution choices in the
RE-Amped2 menus (they are only in amped2.ini and RecompLauncher's settings
today), and a suite case that plays ML1 the way a player does. Planned
2026-12-03, to start after the weekly usage reset.

- [x] **FRAME RATE** (60 / display / 120 / 144 / unlimited) and **SCREEN
  SHAPE** (16:9 / 21:9 / 32:9 / window) rows. Game Options has no free
  on-screen slot (a seventh row scrolls the list and the value boxes stay
  with their slots, tools/mods/menus.py), so they need room elsewhere:
  MODS AND GRAPHICS (five rows now), a new screen, or a row that holds
  both. Decide what applies at once (frame rate, through the pacers) and
  what after a restart (screen shape).
  **FRAME RATE done 2026-12-05:** row 5 of MODS AND GRAPHICS (item slot 6,
  60 / DISPLAY / 120 / 144 / UNLIMITED, `[Display] FrameRate`), applied
  after a restart because the toolkit's three pacers each read the rate
  once; checked in an isolated run (row shown, ini written, 120 Hz after
  the restart). **SCREEN SHAPE done the same day:** MOD PACKS and TEXTURE
  PACK became one MODS row (OFF / MOD PACKS / HD TEXTURES / ALL), and row 1
  is SCREEN SHAPE (16:9 / 21:9 / 32:9 / WINDOW, `[Display] AspectRatio`,
  after a restart); checked in an isolated run (rows shown, ini written,
  21:9 and packs off after the restart).
- [x] **RESOLUTION** by name instead of 1x-4x, done 2026-12-05: 720p /
  1440p / 4K / 5K, the heights RenderScale 1-4 gives over the game's
  1280x720 mode (whole multiples only, so no 1080p step). The labels are
  the same in all three languages.
- [ ] **A recorded ML1 run as a suite case**, from the maintainer: beat the
  high score and photo score objectives, crush a snowman, complete a gap,
  land a trick from the challenge list. Record it with the game's own Save
  Replay (motion and events, `.rpl`/`.evt`, PLAN Phase 25's format) and
  play it in Replay Theater in an isolated run: the same path and camera
  every time, which the game's measured-time stepping wouldn't give a
  replay of pad input. Check first that a replay draws what the run did
  (snowman crush, effects, sounds); if it doesn't, input recording keyed
  to the game's frames is the fallback, accepting some drift. Keep the
  current jump-and-spin `ml1` case for quick checks.
- [x] **The PDB beside the exe costs frame pacing.** Quick suite 2026-12-03,
  the same build (code identical to 0.6.2): with `RE-Amped2.pdb` beside
  `RE-Amped2.exe`, ML1 failed six runs in a row (7-41 resyncs, once a 495 ms
  dispatch-lock hold and +24 MB, which looks like dbghelp loading the PDB
  for a stall snapshot, `thread_snapshot` in src/main.c); with it set aside,
  or an exe whose PDB isn't found, it passed (60.09-60.1). Installs keep the
  PDB in the game folder, so players likely have this. Find what touches
  symbols during play (SymInitialize invades the process at start; stall
  snapshots call SymFromAddr) and load them only for a crash report, or
  stop installing the PDB.
  **Done 2026-12-05, partly a false lead.** The only symbol lookup during
  play is the stall snapshot (`thread_snapshot`), which ran SymFromAddr on
  the thread that gave up waiting for the dispatch lock: its first call loads
  the PDB (+20 MB, measured). The names are now looked up on a low-priority
  thread after every thread is resumed. A fresh A/B of the same build (3 ML1
  runs each) did not reproduce a steady PDB cost: with it 1 of 3 passed
  (42 and 10 resyncs), without it 2 of 3 (9), memory the same, so the PDB
  was never loaded and no snapshot fired. The resync clusters (frames
  35-50 ms late with the render thread idle, at varying times) are a
  separate, noisy suite issue.
- [x] **The hitch when a snowman is crushed** (seen by the maintainer): found
  with an isolated playtest (2026-12-05) rather than a recorded run. Two
  causes, neither a save: DirectSound's 500 ms voice stop wait running inside
  XACT's DPC (cde33dc), and draws waiting up to 250 ms for a new shader during
  a run (d2adc58, runs now wait 0, menus keep 250). The maintainer's playtest
  of both: no lag at snowmen, objective notifications or the first trick.
- [x] **Remove the Android build files after the APK is built.** The
  Android option leaves 3.8 GB in the install folder's `android` folder
  (SDK 2.7 GB, JDK, downloads, build folders). Keep only
  `re-amped2.keystore`, so later APKs install over the old one without
  wiping the save. A later APK build fetches the tools again. See Phase 33.
  **Done 2026-12-05:** `build_android.ps1` removes the folders it made
  (downloads, jdk, sdk, SDL source and builds, apk-staging) at the end and
  keeps the keystore and the APK; `-KeepTools` skips it. The installer's
  note says so. Not run end to end yet (an APK build takes about an hour).

### Phase 32: 0.7.0, the next major version (roadmap, 2026-12-04)

**Goal:** RE-Amped2 on more platforms through one portable renderer, and
smoother play on modest hardware. Decided with the maintainer on
2026-12-04 (the update at the top of this file).

**Update 2026-12-22 (maintainer): the PS5 is not part of the next
release.** Its work stays on branches of its own (`after-064` here,
`ps5-runtime` in the toolkit) and Phase 14 goes on after it. The next
release has the speed work (Phase 35), Android with touch controls
(Phase 34) and what is ready of the items below.

**Order.** Cheap items that inform the rest come first.

1. **Profile ML1** (Phase 35, step 1). One session. It ranks the speed
   work, and phones are where CPU cost matters most.
2. **Renderer split** (Phase 12, step 3): a front end that turns NV2A
   state into abstract draws, and back ends under it. D3D11 and GL move
   onto it first, with no change in behaviour (the suite stays green).
   Both Vulkan and the PS5's GPU back end build on it.
3. **Vulkan back end** (Phase 22): Linux and Android first (real
   hardware, not WSL), then macOS through MoltenVK (Phase 36).
4. ~~PS5 track~~ (Phase 14): moved out of this release, see above.
5. **RecompLauncher and Android** (Phase 34): more leaderboards, the
   Android launcher, touch controls. Small items, taken whenever a release
   goes out.
6. **Install footprint** (Phase 33) and the **low-effort speed items**
   (Phase 35): small, ship as they are done (some in 0.6.4).
7. **macOS** (Phase 36) once a tester or a Mac is available; the CI build
   can come earlier.

**Not in 0.7.0:** practice save state (dropped), our own online scores
(replaced by RecompLauncher), the PS5 (its own branches, see above),
Xbox Dev Mode (on hold), the RecompLauncher
mods loader (waits for the launcher team), split-screen (Phase 19; after
the renderer split, which per-viewport state needs anyway), new content
(Phase 8).

**What 0.7.0 became (2026-12-29):** the speed work (1), Android with touch
controls and an app that can be published (5), and player-made mountains
(Phase 37). The renderer split, Vulkan, the install footprint and macOS
(2, 3, 6, 7) move to the next release, and so do the criteria below.

**Release criteria:** Vulkan at parity with GL on Linux and Android
(ML1 at 60 fps on the S25, no shader failures, suite green), the Android
launcher items done, and no regression on Windows (suite, 60-minute soak).

### Phase 33: install footprint

**Why:** players asked on GitHub why an install is so large for an old
game, and space matters more on phones, the Steam Deck and the PS5.
Measured on 2026-12-04 (the maintainer's install, without HD movies):

| Part | Size | Notes |
|---|---|---|
| `game\` (the extracted disc) | 4.05 GB | XMV movies 1.5 GB, WMA soundtrack 1.1 GB, XACT wave banks 665 MB |
| of which `game\cdxmedia\` | 888 MB | the disc's demo menu (other games' demos and videos), likely never opened |
| of which `game\dashupdate.xbe` | 52 MB | the Xbox dashboard update; never run |
| `RE-Amped2.exe` + `.pdb` | 30 + 26 MB | the PDB also costs frame pacing (Phase 31) |
| `mods\`, `tools\`, shader cache | about 330 MB | |
| `android\` (Android option) | 3.8 GB | build tools left behind (Phase 31) |
| `mods\movie_pack` (HD movies) | 4.4 GB | optional |

The build leaves nothing: it works in `_install_temp` and deletes it.
Outside the install folder: `%LOCALAPPDATA%\xboxrecomp` (Linux:
`$XDG_DATA_HOME/xboxrecomp`) holds the game's own hard-drive cache
(`Cache\`, 193 MB: the game copies level archives to the cache partition,
as on the console) and `Partition1-5.img`, which show as 5 GB in Explorer
but are sparse (about 0 bytes on disk). Nothing removes that folder on
uninstall. The wizard also installs missing build tools system-wide (VS
Build Tools up to 7 GB, Python, CMake), as the README says; under
RecompLauncher the tools are portable and go with the game.

1. **Skip `cdxmedia` and `dashupdate.xbe`** (about 0.9 GB, 22% of
   `game\`), after proving the game never opens them: `RECOMP_READ_TRACE`
   over a full career, the Extras menus and the Replay Theater. The disc
   check and Redump verification run on the image, so they're unaffected.
   Leave the files out of the copy (wizard, `install.sh`, the phone copy).
2. **The save dir in the install folder:** pass a save dir to
   `xbox_path_init` (`{data}` under RecompLauncher, the install folder
   otherwise) instead of the shared `%LOCALAPPDATA%\xboxrecomp`. The install
   becomes self-contained, uninstall takes the cache with it, and two
   xboxrecomp games no longer share a cache folder. Move an existing cache
   once; the saves are already in `game\UDATA`.
3. **Android build files** (Phase 31).
4. **README:** what a full install takes, per option, and that the
   partition images are sparse.
5. **Not worth it:** compressing `game\`. The audio and movies are
   already compressed formats, and the `.gfx`/`.res` archives are ZIPs.

### Phase 34: RecompLauncher and Android

**Why:** RecompLauncher's leaderboards are the online scores now (Phase 26
is replaced), and RecompLauncher has announced an Android launcher (a beta
waitlist, 2026-12).

1. **Best-trick leaderboards** (301-310, Phase 30): read the run's best
   trick from the end-of-run results, not the save. Find the hook with
   Phase 23's session lifecycle (run end, results screen).
2. **More boards** from the same hook, if the hub takes them: per-level
   high score and photo score.
3. **The Android launcher.** **Built (2026-12-22, `docs/android.md`):** an app
   without the game in it, which a release can carry, and a pack the player
   makes on a PC. Open: the release signing key, and the Save Door class,
   whose licence has to be asked for. **Since 2026-12-30** the app builds the
   game itself from the player's .iso, with Clang and Python inside the APK
   (about 75 MB), with the menus, look, dev challenges and mountains: 5.5
   minutes on a Galaxy S25, and levels played. Open: a try on an old device.
   The original note:
   RecompLauncher's docs (checked 2026-12-04)
   cover Android only for cloud saves: `android_saves`,
   `android_saves_shared` (shared storage only), and the "Save Door", a
   `ContentProvider` class (`com.recomplauncher.savedoor.RecompSaveDoor`)
   copied into the APK with a `<provider>` entry and a
   `recomplauncher.saves` setting. Our saves live in the app's private
   folder (`Android/data/org.reamped2.app/files/game/UDATA`), so the Save
   Door is the route (setting `{external}/game/UDATA`). The Gradle-free
   APK build already compiles SDL's Java, so it adds one class. About 1-2
   days.
   **Ask the launcher's developers first:** how an APK gets into the
   Android launcher (no prebuilt APK can ship: it holds code generated
   from the game, and building on a phone isn't realistic). The likely
   shape: the PC launcher's setup builds it (the `android` option on
   branch `launcher-hub-features`) and the Android launcher installs and
   starts it.
4. **Touch controls** (Phase 27 open item). **Built (2026-12-22):** left
   stick, A/B/X/Y and a trigger above each; in the air the four buttons are
   the right stick. Played on a Galaxy S25 on 2026-12-23: plays well.
   The original note: A phone launcher's players
   will expect them. An on-screen pad drawn by the host over the game,
   feeding the emulated Duke pad; layout and opacity in amped2.ini.
5. **Rumble on Android 14+:** SDL's HIDAPI fails over the receiver-export
   flag. targetSdk 33 or SDL3 (step 6).
6. **SDL2 to SDL3** (RecompLauncher recommends SDL3 for input): better
   Android and macOS support. Toolkit work; keep SDL2 builds working until
   SDL3 is in every installer path.
7. **A signing key that survives a new install folder.** **Solved for the
   published app (2026-12-22):** one release key, and new code arrives as a
   pack. The original note: Today an APK
   built from another PC (or a new install folder) has a new key, and
   installing it wipes the phone's save. Keep the keystore with the
   player's saves, or let the installer import an existing one.
8. **HD movies and the Android app from RecompLauncher on Linux** (asked
   2026-12-05). Both launcher options (`movies`, `android`) are
   Windows-only today, because only the Windows setup program has them.
   - *HD movies:* `install.sh --hd-movies` exists, but the launcher runs
     `tools/linux/launcher-prepare.sh`, which has no such option, and
     install.sh takes FFmpeg from the system (root). For the launcher: a
     self-contained FFmpeg build and Real-ESRGAN's Linux (Vulkan) build
     downloaded into the game's folder at fixed hashes, then
     `convert-hd-movies.sh` in the background after setup (carries on
     when restarted, as on Windows). Linux then gets the AI upscale, not
     only a plain resize. Licences in NOTICE.md as for Windows (downloaded,
     not shipped).
   - *Android app:* a bash version of `tools/android/build_android.ps1`
     with the Linux JDK, SDK and NDK (the build has no Gradle: SDL, the
     game, javac/d8/aapt2/apksigner), the same tool cleanup afterwards and
     the same keystore rule (item 7); optional install over adb. Then
     `android` stops being Windows-only in recomplauncher.json and
     install.sh gets `--android`.
   - Each needs a full run to test (about an hour for the APK).
9. **Steam Deck** (asked 2026-12-05; Phase 30's open item). Today: the
   Linux launcher route and `install.sh` (container build on SteamOS's
   read-only system) should work, and the Windows build under Proton is
   another route, but nothing has run on a real Deck.
   - Test on a Deck: install through RecompLauncher in Desktop Mode, start
     in Gaming Mode (Big Picture), controls through Steam Input, suspend
     and resume, saves.
   - Deck defaults: 1280x800 screen, so SCREEN SHAPE Window (16:10 fills
     the screen) and RESOLUTION 720p or 1080p; a frame rate check (4-core
     Zen 2, the GL back end; ML1 should hold 60 at 720p).
   - The GL path that reads each frame back through the CPU dropped to
     about 45 fps at 1080p under WSL (57 at 720p): check which path the
     Deck takes, prefer the one-window blit, or Phase 22's Vulkan back end
     later.
   - README's Steam Deck row and a Deck section once tested.

### Phase 35: speed and smoothness

**Why:** the original game ran on a 733 MHz Pentium III, so its own work
is small for a modern PC. What costs time is the translation: guest
registers and flags kept in globals by the generated C, every NV2A command
decoded on the CPU and turned into D3D11 or GL calls, and some device
registers emulated by trapping page faults. ML1 is CPU-bound at about
75-84 fps on a mid-range laptop at any resolution (guest code plus the
push-buffer executor take about 13 ms a frame, Phase 29); a 2017 phone
manages about 19 fps for the same reason.

1. **Profile ML1 first** (one session): the frame split into guest code,
   the push-buffer executor, the driver and fault traps, with
   `tools/sample_threads.py` or WPR on Windows and simpleperf on Android.
   Rank the items below by it.
   **Done 2026-12-05** (`tools/sample_threads.py --top 25`, ML1 uncapped,
   about 81-87 fps on the RTX 2070 Max-Q laptop): the game's main thread
   is the bottleneck. It spends 78% in recompiled game code (15% of it in
   D3D's CPU/GPU sync spin `sub_0031EC30`, waiting for the executor), 8%
   asleep, 5% in native `strchr`, about 1% in fault traps. The executor
   sleeps about half the time and the render thread waits 63%, so they
   have room. (The `strchr` was `getenv` in the C runtime, found 2026-12-22
   with `sample_threads.py --callers strchr`: two switches read on every
   APU access and every marker. Both are read once now.)
   **Done 2026-12-22:** lean pixel shaders (Intel UHD 630 at 4K: about 33
   to 46 fps; 1440p now 67) and 16-byte guest vector moves (72.4 to 75.4
   fps on the RTX, the matrix multiply `sub_0002D786` from 6% to under 1%).
   Tried and dropped, no gain: lean vertex shaders, faster full clears,
   upstream 6ad8199 and 3bdc89a.
   **Done 2026-12-22, the largest single item:** the sync spin
   (`sub_0031EC30`, 14-18% of the main thread). D3D now gets exact fences,
   the pushbuffer walk answers its software methods in place, and the spin
   is a memory barrier (`docs/DEVELOPING.md`, "Exact fences"). ML1
   uncapped, same build with it off and on: RTX about 73 to 100 fps, Intel
   UHD 630 70 to 92 at 720p and 63 to 81 at 1440p; 4K is limited by the
   Intel chip and unchanged. arm64 boots under qemu as before, and
   the game plays well on a Galaxy S25 (2026-12-23, by feel: no frame
   rates taken).
   The game's main thread now spends 87% in game code, no function above
   7%, so items 9, 6 and 5 are what is left there.
   **OpenGL has the lean shaders too (2026-12-22, toolkit "OpenGL: lean
   pixel shaders"):** about 16% less GPU time a frame in the menu at 6x on
   an RTX 2070 under WSLg (9.28 against 11.10 ms); no difference where the
   CPU is the limit. Not measured on a phone.
   Also open: about 5 ms more at 4K on the UHD 630.
   **OpenGL, for old devices (2026-12-30):** on a Shield TV Pro the render
   thread was the limit, at about 50 us a draw. A draw now sends only what
   differs from the last, and a run of meshes with the same transform and
   state is drawn with one call per set of textures: about 400 calls a frame
   instead of 925 to 1,081 in ML1. Same picture but for a few pixels where
   two surfaces lie at exactly the same depth (toolkit, `RECOMP_GL_BATCH`).
   *Only what is in view:* nearly half of ML1's draws leave no pixel, but
   only one in twenty is outside the picture: the game leaves out the rest
   itself. A test for it cost more than it saved. The others are hidden
   behind something, which takes an occlusion test to know.
   **Then the game's own code on Android (same day):** in a shared library
   each guest register took a call into the dynamic linker on every function
   entry. They are now one block behind bionic's app slot (24% fewer
   instructions, no calls), and the executor writes vertices straight into the
   GPU's memory instead of the render thread copying them again. ML1 on the
   Shield, 10-second windows: 36–38, then 51–54, then 51–60 fps (cap 60);
   21–24 in 0.7.0. The game thread is the limit again there, at 85–95% of a
   core. The bare wait at `0x0031E901` is down to 6% of it.
   Ranking: guest code first (items 9, 6, 5). Spread: no single game function above 5%; hottest `sub_0002D786` 5%, `sub_001412B0` 4%,
   `sub_00236B90` 3%. Taken already: `recomp_lookup_manual` as a switch
   (3% of the thread on every indirect call; about +4% fps, amped2
   2788986).

**Low effort:**

2. **No symbols during play** (Phase 31): load them only for a crash
   report, or stop installing the PDB.
3. **First-use hitches:** the snowman crush (Phase 31) and the hourly XACT
   hitch (Phase 29). Create or compile what they need during level load.
4. **Link-time code generation for the toolkit runtime** (`/GL` and
   `/LTCG` on the xboxrecomp library only; the generated code is too big
   for it). The build uses CMake's default `/O2` today. Measure ML1.

**Medium effort:**

5. **clang-cl on Windows.** The Linux Clang build works already; compare
   ML1's CPU time against MSVC.
6. **Native versions of hot guest functions**, as `sub_00259000`
   (memmove) already is: memcpy/memset, matrix and vector maths, string
   helpers, where the profile shows them.
7. **Executor:** skip redundant state changes, and cache textures and
   vertex data that didn't change since the last frame.
8. **Device registers as calls** (Phase 12, step 2) instead of page
   faults. Each trapped access costs microseconds; the PS5 and Android need
   this anyway, where signal handling is restricted or costly.

**High effort (upstream-scale):**

9. **Lifter:** drop flag calculations nobody reads, and keep registers in
   locals within a function. Likely the largest gain for guest code; do it
   in xboxrecomp, written to go upstream.

**Exit criteria:** ML1 above 120 fps uncapped on the RTX 2070 Max-Q
laptop, frame pacing clean in the suite, and a measurable gain on the
Mate 10 Pro.

### Phase 36: macOS (Apple Silicon)

**Status:** the code is mostly in (Phase 27): arm64 macOS memory and
signal handling in the toolkit, a forward-compatible GL core context, the
crash handler's Apple register names. It has never run on a Mac.

1. **CI build** on a GitHub `macos-14` (arm64) runner: compile and link
   only, with Homebrew SDL2, libepoxy, OpenSSL and ffmpeg. No Mac needed.
2. **An `.app` bundle**, built on the player's Mac from their own disc
   (`install.sh` style). The player needs the Xcode Command Line Tools,
   which can't be shipped as portable tools.
3. **RecompLauncher:** a `macos-arm64` zip and its manifest. The launcher
   says its Mac setup step hasn't been tried on a Mac yet.
4. **On a Mac** (a tester or a borrowed machine): boot, ML1 at 60 fps,
   sound, pad, saves. GL tops out at 4.1 there, which the back end
   handles; MoltenVK through Phase 22 is the long-term path.

### Phase 37: player-made mountains (2026-12-23)

**Status:** in 0.7.0.
[docs/mountains.md](docs/mountains.md) has the format, the guide and how the
game's ground works.

1. [x] An editor page: a level from the player's own copy, seven kinds of
   things to place, goals, save and submit.
2. [x] A JSON file with names, goals and placements only, checked by the
   same rules on the page and in `tools/mods/mountain.py`.
3. [x] In the game: ground, rails, looks, goals. Ridden on all ten
   levels on Windows, and on ML1 in a full Linux install (WSL).
4. [x] A GitHub form to send one in; the installers build what is in
   `content/mountains`.
5. [x] Picked in the menus: *Ride!* asks for original or custom runs. A
   custom run has its own name, start and goals. What the rider earns there
   (goals, best scores, skill points) is kept beside the career's own files.
6. [x] Ridden on Android: a custom run with the on-screen controls on a
   Galaxy S25.
7. [x] Proof that a mountain can have ground of its own instead of a level's
   (`tools/mods/ground.py`, ridden on Windows 2026-12-23).
8. [x] The editor for it: a blank mountain in four sizes and six shapes,
   brushes to shape and paint it, a tool that carves a run along a line,
   starts, finish, photographers, lifts and other scenery, wheel controls, a
   preview of speed and jumps, autosave. The file has the heights in it, and
   `tools/mods/blank.py` writes the boundary, lifts and the rest.
9. [x] Trees on a blank mountain from the game's six forests, with their
   shadows (`tools/mods/trees.py`); the sky, light and mountains of any of the
   ten slopes, two of them nights; groups of things saved to be placed again.
10. [x] Vehicles that follow the slope, and lamps for the two night skies: they
    light snow, rider and what is placed (`tools/mods/lamps.py`), one at a
    time or along every run.
11. [x] Riders run into what is placed: vehicles in any size, posts, fences,
    banners, snowmen, lift masts, and the high sides of jumps, boxes and
    half-pipes. The preview warns of what stands in the way.
12. [x] Real mountains from measured heights. *Trysil Park*, *Geilo Park* and
    *Tryvann Park* ship, with cabins, bent rails and pipes that ride as pipes.
13. [ ] The pale pink New Zealand's sun gives bark up close.

**MVP2:** Event mountains, snowman, gap and trick goals, clearing trees off a
level's line, more materials.

**Exit:** a mountain sent in by a player is ridden on Windows and Linux and
ships.

## Risks

| Risk | Impact | Mitigation |
|---|---|---|
| The Phase 1 wait is a deep runtime gap (interrupt or DPC model) | Blocks everything | Fix it upstream in xboxrecomp and ask on the toolkit's Discord |
| Build times of 20–40 min | Slow iteration | Chunk-level rebuilds, fix the `recomp_0020` stall |
| D3D8LTCG's non-standard shapes | Many rendering bugs | Follow the D3D8LTCG device-context doc and compare frame captures with xemu |
| x87 precision drift in physics | Gameplay differs | Conformance tests against xemu traces |
| The texture hash changes if a texture is modified at runtime | Pack misses | Done: missed keys are dumped (`RECOMP_TEXTURE_PACK_DUMP`), and freed textures are matched past their first block (`tails.txt`) |
| Legal and distribution | Can't share the result | Never ship game data; the user brings their own disc. MIT licence, `NOTICE.md`, the Game Content Usage Rules notice for the art, and nothing paywalled |
| Microsoft changes the Dev Mode policy | The Xbox port (Phase 13) stops working | Keep the Xbox layer thin over Phase 12; the Windows build is unaffected |
| PS5 homebrew: firmware churn, toolchain changes, Sony's attention | Phase 14 breaks or draws a takedown | Exploratory only, separate target, open toolchain only, no exploit code, no Sony code |
| Vulkan: too many pipelines, compile hitches, driver differences | Phase 22 stutters or looks different per vendor | Dynamic state, async compile with a disk pipeline cache, D3D11 screenshots as the reference, validation layers in debug builds |
| A restored checkpoint leaves physics or scripts inconsistent | Phase 24 crashes or breaks a challenge | Save only on the ground and outside tricks and transitions; restore at the top of a frame; ML1 first |
| Undone gaps and snowmen don't come back cleanly (freed objects, HUD drift) | A challenge can't be finished after a restore | Map the progress state fully in Phase 23; per-type fallback to "found stays found" |
| Recorded runs contain game data (`.ActionMap`) | Can't ship developer challenges | Check the format; copy game-derived parts from the player's disc at install time |
| Online scores: cheating, privacy, a service to keep running | Fake records, broken "no network" promise, cost | Honor system with the replay as proof on every entry, report and moderator delete; opt-in and off by default, minimal data; free-tier hosting the maintainer owns, replays kept only while on a board |
| Something of the game's is sent in with a mountain | Can't be published | The format refuses unknown fields; only the JSON text is taken from an issue, checked by `mountain.py check` |
| A downloaded replay doesn't play back as recorded (version or mod differences) | Records can't be verified | Store the game version and mod list with each entry; play back only with a matching version; Phase 23 maps the replay format first |

## Working agreements

- The detailed log lives in `CHANGELOG.md` (local, git-ignored). This file
  records phases and exit criteria only.
- Contribution rules are in `CONTRIBUTING.md` and `AGENTS.md`. The
  maintainer's own workflow (local commits, publishing) is in the
  untracked `CLAUDE.local.md`.
- Toolkit fixes that aren't specific to Amped 2 go into `../xboxrecomp` on
  a local branch, written as upstreamable patches.
