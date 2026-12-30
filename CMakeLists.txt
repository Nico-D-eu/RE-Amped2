cmake_minimum_required(VERSION 3.20)

# ============================================================================
# RE-Amped2 - Static Recompilation of Amped 2 (USA; Europe, Australia)
#
# Title ID 0x4D530041, XDK 5558, built 2003-10-03 (Microsoft Game Studios).
# Built on the xboxrecomp toolkit, cloned next to this directory.
#
# Generated code lives in src/recomp/gen/ -- regenerate it with
# tools/regen.ps1 rather than editing it by hand; put fixes in
# src/recomp_manual.c instead.
# ============================================================================

project(RE-Amped2 C)

set(CMAKE_C_STANDARD 11)
set(CMAKE_C_STANDARD_REQUIRED ON)

# Common definitions
add_compile_definitions(
    WIN32_LEAN_AND_MEAN
    NOMINMAX
)

# ── xboxrecomp toolkit ──────────────────────────────────────────
#
# Option A: xboxrecomp as a subdirectory (simplest)
#   Place xboxrecomp/ next to your game project and use a relative path.
#
# Option B: find_package (if you install xboxrecomp system-wide)
#   find_package(xboxrecomp REQUIRED)
#
# Adjust this path to point to your xboxrecomp clone:
set(XBOXRECOMP_DIR "${CMAKE_CURRENT_SOURCE_DIR}/../xboxrecomp" CACHE PATH
    "Path to the xboxrecomp toolkit root directory")

# Add xboxrecomp as a subdirectory -- this builds all 6 runtime libraries
# and provides the 'xboxrecomp' umbrella target to link against.
add_subdirectory(${XBOXRECOMP_DIR} ${CMAKE_BINARY_DIR}/xboxrecomp)

# ── Recompiled game executable ──────────────────────────────────

# Collect generated recompiled code.
# The recomp pipeline outputs files into src/recomp/gen/.
# With --split 1000, you get gen_0000.c, gen_0001.c, etc.
# CONFIGURE_DEPENDS so re-running the recompiler picks up added/removed files
# without a manual re-configure. A plain GLOB is evaluated once at configure
# time, so a newly generated file (an extra chunk, recomp_stubs_unresolved.c)
# is silently left out of the build and shows up as unresolved externals.
file(GLOB RECOMP_GEN_SOURCES CONFIGURE_DEPENDS "src/recomp/gen/*.c")

# Core game sources
set(GAME_SOURCES
    src/main.c
    src/recomp_manual.c
    src/mod_loose.c         # loose archive entries merged at start-up
    src/lua_probe.c         # hand copies of generated functions, instrumented
    src/coverage.c          # which guessed or missing code a run reached
    src/mountain.c          # player-made mountains: ground the level doesn't have
    src/mountain_save.c     # what a rider keeps from them: skills, goals, scores
    src/movie_pack.c        # mods\movie_pack: higher-resolution movie pictures
    src/achievements.c      # RecompLauncher achievements, from the career save
    # Add game-specific sources here, e.g.:
    # src/asset_loader.c
    # src/custom_renderer.c
)
if(WIN32)
    list(APPEND GAME_SOURCES src/RE-Amped2.rc)  # exe and window icon (branding/RE-Amped2.ico)
endif()

# The recomp pipeline also generates a dispatch header and function declarations.
# These are included by the generated .c files:
#   src/recomp/gen/recomp_funcs.h    - extern declarations for all recompiled functions
#   src/recomp/recomp_dispatch.h     - binary search dispatch table
#   src/recomp/recomp_types.h        - register model, ICALL macros, MEM helpers

# The build string (amped2_build_version): both repos' commits, refreshed on
# every build by cmake/version.cmake and written only when it changes. Once at
# configure time too, so the file exists before the first build.
set(AMPED2_VERSION_C "${CMAKE_BINARY_DIR}/amped2_version.c")
set(AMPED2_VERSION_ARGS
    -DSRC=${CMAKE_CURRENT_SOURCE_DIR} -DTOOLKIT=${XBOXRECOMP_DIR}
    -DOUT=${AMPED2_VERSION_C} -P ${CMAKE_CURRENT_SOURCE_DIR}/cmake/version.cmake)
execute_process(COMMAND ${CMAKE_COMMAND} ${AMPED2_VERSION_ARGS})
add_custom_target(amped2_version
    COMMAND ${CMAKE_COMMAND} ${AMPED2_VERSION_ARGS}
    BYPRODUCTS ${AMPED2_VERSION_C}
    COMMENT "Build version")

if(ANDROID)
    # Android: the game is libmain.so, the library SDL's Java activity loads
    # and whose SDL_main it runs on its own thread. main.c's main() is that
    # SDL_main (see the Android block at the top of main()). android/ holds
    # the activity and the APK script.
    add_library(${PROJECT_NAME} SHARED
        ${GAME_SOURCES}
        ${RECOMP_GEN_SOURCES}
        ${AMPED2_VERSION_C}
    )
    set_target_properties(${PROJECT_NAME} PROPERTIES OUTPUT_NAME main)
    set_source_files_properties(src/main.c PROPERTIES COMPILE_DEFINITIONS main=SDL_main)
    find_package(SDL2 REQUIRED)
    target_link_libraries(${PROJECT_NAME} PRIVATE SDL2::SDL2 log android mediandk)  # mediandk: movie_pack.c's MediaCodec
else()
    add_executable(${PROJECT_NAME} WIN32
        ${GAME_SOURCES}
        ${RECOMP_GEN_SOURCES}
        ${AMPED2_VERSION_C}
    )
endif()
add_dependencies(${PROJECT_NAME} amped2_version)

# Coverage markers in the generated code (RECOMP_REACHED in recomp_types.h):
# each unresolved-call stub and `_flags` fallback reports itself the first
# time it runs (src/coverage.c). One byte test per pass after that.
target_compile_definitions(${PROJECT_NAME} PRIVATE RECOMP_COVERAGE)

# Link against the xboxrecomp umbrella target (all 6 runtime libraries)
target_link_libraries(${PROJECT_NAME} PRIVATE xboxrecomp)

# Recomp Achievements (RecompLauncher's achievements and leaderboards). Not
# MIT, so not in this repository: tools/fetch_rl_achievements.py puts it in
# third_party/rl-achievements, and the release packers ship it with its
# licence. Without it src/achievements.c builds with no launcher channel.
set(AMPED2_RL_ACHIEVEMENTS_DIR "${CMAKE_CURRENT_SOURCE_DIR}/third_party/rl-achievements"
    CACHE PATH "The Recomp Achievements SDK (tools/fetch_rl_achievements.py)")
if(EXISTS "${AMPED2_RL_ACHIEVEMENTS_DIR}/sdk/CMakeLists.txt")
    add_subdirectory("${AMPED2_RL_ACHIEVEMENTS_DIR}/sdk" "${CMAKE_BINARY_DIR}/rl-achievements")
    target_link_libraries(${PROJECT_NAME} PRIVATE rl_achievements)
    target_compile_definitions(${PROJECT_NAME} PRIVATE AMPED2_HAVE_RL_ACHIEVEMENTS)
    message(STATUS "Recomp Achievements: ${AMPED2_RL_ACHIEVEMENTS_DIR}")
else()
    message(STATUS "Recomp Achievements: not found (python tools/fetch_rl_achievements.py); left out")
endif()

# Include paths for generated recomp headers
target_include_directories(${PROJECT_NAME} PRIVATE
    ${CMAKE_CURRENT_SOURCE_DIR}/src
    ${CMAKE_CURRENT_SOURCE_DIR}/src/recomp
    ${XBOXRECOMP_DIR}/include
)

# Windows SDK libraries needed at link time
if(WIN32)
    target_link_libraries(${PROJECT_NAME} PRIVATE
        d3d11
        dxgi
        dxguid
        xinput
        winmm
        # The movie pack's decoder (Media Foundation, part of Windows).
        mfplat
        mfreadwrite
        mfuuid
        ole32
        # Lets the fault handler resolve the host RIP back to the generated
        # function's symbol, i.e. to the guest function that faulted.
        dbghelp
    )
else()
    # The same job on Linux and macOS: export the generated functions so the
    # fault handler's dladdr can name the one that faulted.
    set_property(TARGET ${PROJECT_NAME} PROPERTY ENABLE_EXPORTS ON)
    target_link_libraries(${PROJECT_NAME} PRIVATE ${CMAKE_DL_LIBS} m)

    # The game's own CRT, as lifted, has functions called close, read, write,
    # lseek, isatty, tzset and fsopen (MSVC's _close and so on, underscore
    # dropped). Windows' CRT keeps the underscore, but on Linux and macOS
    # these are libc's names: the toolkit's close() -- and every shared
    # library's, the symbols being exported -- would run game code. Renamed
    # wherever the generated declarations are seen; main.c and coverage.c,
    # which call libc's, are left alone.
    set(AMPED2_GUEST_CRT_NAMES close read write lseek isatty tzset fsopen)
    set(AMPED2_GUEST_CRT_RENAMES)
    foreach(name ${AMPED2_GUEST_CRT_NAMES})
        list(APPEND AMPED2_GUEST_CRT_RENAMES "${name}=guest_${name}")
    endforeach()
    set_source_files_properties(${RECOMP_GEN_SOURCES} src/recomp_manual.c src/lua_probe.c
        PROPERTIES COMPILE_DEFINITIONS "${AMPED2_GUEST_CRT_RENAMES}")

    # The lifted code reads guest memory through whatever type an
    # instruction uses and relies on two's-complement wraparound, as MSVC
    # (which never exploits either) has always compiled it.
    target_compile_options(${PROJECT_NAME} PRIVATE -fno-strict-aliasing -fwrapv)
endif()
if(ANDROID)
    # Calls between the generated functions go straight there, not through a
    # table another library could change.
    target_link_options(${PROJECT_NAME} PRIVATE -Wl,-Bsymbolic)
endif()

# MSVC-specific: large address aware, increase section limit for big generated files
if(MSVC)
    target_link_options(${PROJECT_NAME} PRIVATE
        /LARGEADDRESSAWARE
    )
    # The generated code files can be very large. Increase object file section limit.
    target_compile_options(${PROJECT_NAME} PRIVATE /bigobj)
    # Compile the ~60 generated chunks in parallel. Capped rather than bare /MP:
    # each chunk is a whole slice of the game as one translation unit, and on a
    # 16 GB machine one compiler per core risks running out of memory.
    set(AMPED2_MP_JOBS 4 CACHE STRING "Parallel cl.exe jobs for generated code")
    target_compile_options(${PROJECT_NAME} PRIVATE /MP${AMPED2_MP_JOBS})
    # A .pdb in every config, Release included. The VEH handler in main.c turns
    # a faulting host RIP into the guest function's name (sub_XXXXXXXX) through
    # dbghelp, and without the .pdb beside the .exe it can only print addresses.
    # /OPT:REF,ICF keeps /DEBUG from switching off the linker's Release
    # optimisations. /FS: with Ninja (the installer's portable compiler)
    # several cl.exe processes write that one .pdb at once.
    target_compile_options(${PROJECT_NAME} PRIVATE /Zi /FS)
    target_link_options(${PROJECT_NAME} PRIVATE /DEBUG /OPT:REF /OPT:ICF)

    # F5 in Visual Studio: the game as the startup project, run from the
    # project root (it finds game\ and writes game\UDATA relative to it),
    # with the toolkit libraries and the generated chunks in the same
    # solution. AMPED2_DEBUG_ENV adds RECOMP_* switches to the debug
    # session, e.g. -DAMPED2_DEBUG_ENV="RECOMP_GPU_DEBUG=1".
    set_property(DIRECTORY ${CMAKE_CURRENT_SOURCE_DIR} PROPERTY VS_STARTUP_PROJECT ${PROJECT_NAME})
    set_property(TARGET ${PROJECT_NAME} PROPERTY VS_DEBUGGER_WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}")
    set(AMPED2_DEBUG_ENV "" CACHE STRING "Environment for Visual Studio debug sessions (NAME=value;...)")
    if(AMPED2_DEBUG_ENV)
        set_property(TARGET ${PROJECT_NAME} PROPERTY VS_DEBUGGER_ENVIRONMENT "${AMPED2_DEBUG_ENV}")
    endif()
endif()

# ── Game-specific additions ─────────────────────────────────────
#
# Add any game-specific libraries, loaders, or custom renderers below.
# Examples:
#
# # Custom texture loader for your game's format
# target_sources(${PROJECT_NAME} PRIVATE src/texture_loader.c)
#
# # If your game uses RenderWare, you may need a RW bridge layer
# target_sources(${PROJECT_NAME} PRIVATE src/rw_bridge.c)
#
# # Additional compile definitions for debugging
# target_compile_definitions(${PROJECT_NAME} PRIVATE
#     ENABLE_ICALL_TRACE=1
#     VERBOSE_KERNEL_LOG=1
# )
