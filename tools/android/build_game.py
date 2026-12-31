#!/usr/bin/env python3
"""Build the game's library (libmain.so) on the Android device itself, from
the default.xbe of the player's own disc.

    libpyrun.so build_game.py --kit DIR --xbe FILE --work DIR --out FILE --llvm FILE [--mods DIR]

The app runs it (android/java, InstallService); docs/android.md has the
overview. It does what tools/linux/regen.sh and the CMake build do, with what
the app carries in its kit (tools/android/make_kit.sh):

  1. the toolkit's Python tools turn default.xbe into C;
  2. Clang compiles that and the project's own sources, with the flags CMake
     gave the same files (build.json);
  3. LLD links them with the toolkit's libraries, which are in the kit
     compiled: they hold nothing of the game;
  4. with --mods, make_mods.py makes the RE-Amped2 menus, look, developer
     challenges and mountains. The game runs without them, so a failure there
     is only told ("note <text>") and in the log.

Lines for the app start with "progress <0..1> <text>"; the rest is the log.
What is finished stays in --work, so a build that was cut off goes on where it
was. Exit codes: 0 done, 3 the translation failed, 4 the compiler failed,
5 out of memory.
"""
import argparse
import hashlib
import json
import os
import shutil
import signal
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

GENERATE = 0.62         # share of the time until the C is written, of what comes before the mods
MB_PER_JOB = 420        # the largest file takes about 350 MB


share = 1.0             # of the whole for the game's library; the mods get the rest


def progress(at, text):
    print(f"progress {at * share:.4f} {text}", flush=True)


class Children:
    """The programs now running, so that stopping stops them all."""
    def __init__(self):
        self.lock = threading.Lock()
        self.running = set()
        self.stopped = False

    def start(self, args, **kw):
        with self.lock:
            if self.stopped:
                raise SystemExit(1)
            p = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                 text=True, errors="replace", start_new_session=True, **kw)
            self.running.add(p)
            return p

    def finish(self, p):
        p.wait()
        with self.lock:
            self.running.discard(p)
        return p.returncode

    def run(self, args, **kw):
        p = self.start(args, **kw)
        try:
            out, _ = p.communicate()
        finally:
            self.finish(p)
        return p.returncode, out

    def stop(self, *_):
        self.stopped = True         # no lock: this may interrupt the thread that has it
        for p in list(self.running):
            try:
                os.killpg(p.pid, signal.SIGKILL)        # with what it started itself
            except OSError:
                pass


children = Children()


def available_mb():
    try:
        with open("/proc/meminfo") as f:
            for line in f:
                if line.startswith("MemAvailable:"):
                    return int(line.split()[1]) // 1024
    except OSError:
        pass
    return 1024


def job_count():
    """One compiler a core, as long as they fit in the free memory."""
    return max(1, min(os.cpu_count() or 1, 8, available_mb() * 3 // 4 // MB_PER_JOB))


def stamp(*parts):
    h = hashlib.sha256()
    for p in parts:
        h.update(p if isinstance(p, bytes) else str(p).encode())
        h.update(b"\0")
    return h.hexdigest()


def generate(kit, xbe, work, version):
    """default.xbe -> work/amped2/src/recomp/gen, as tools/linux/regen.sh."""
    project = work / "amped2"
    tools = work / "xboxrecomp"
    gen = project / "src" / "recomp" / "gen"
    done = work / "generated"
    want = stamp(version, xbe.read_bytes())
    if done.is_file() and done.read_text() == want:
        print("The C code is there from the last time")
        return gen
    done.unlink(missing_ok=True)
    for d in (project, tools):
        shutil.rmtree(d, ignore_errors=True)
    shutil.copytree(kit / "amped2", project)
    shutil.copytree(kit / "xboxrecomp" / "tools", tools / "tools")
    (project / "game").mkdir()
    game_xbe = project / "game" / "default.xbe"
    shutil.copyfile(xbe, game_xbe)

    config = project / "config"
    recomp = ["tools.recomp", game_xbe, "--all", "--split", "250", "--game-name", "Amped 2",
              "--local-registers", "--gen-dir", gen,
              "--exclude-manual", project / "src" / "recomp_manual.c",
              "--manual-functions", config / "manual_functions.json"]
    for line in (config / "force_return.txt").read_text(encoding="utf-8").splitlines():
        line = line.split("#")[0].strip()
        if line:
            recomp += ["--force-return", line]
    # Where each step starts, by the time it took on a Galaxy S25.
    steps = [
        (0.00, "Reading the game's program file",
         ["tools.xbe_parser", game_xbe, "--json", project / "game" / "default_analysis.json"]),
        (0.01, "Finding every function in the game's code",
         ["tools.disasm", game_xbe, "--no-listing", "--seed-functions", config / "seed_functions.json"]),
        (0.50, "Recognising Microsoft's library code", ["tools.func_id", game_xbe]),
        (0.55, "Working out how the functions call each other", ["tools.abi_analysis", game_xbe]),
        (0.59, "Writing the game's code as C", recomp),
        (1.00, "", None),
    ]
    for (at, text, args), (until, _, _) in zip(steps, steps[1:]):
        progress(at * GENERATE, text)
        t = time.monotonic()
        over = threading.Event()

        def creep(at=at, until=until):          # the tools say nothing meanwhile
            f = 0.0
            while not over.wait(2):
                f += (1 - f) * 0.03
                progress((at + (until - at) * f * 0.95) * GENERATE, text)
        mover = threading.Thread(target=creep, daemon=True)
        mover.start()
        code, out = children.run([sys.executable, "-m", *map(str, args)], cwd=tools)
        over.set()
        mover.join()
        print(f"== {args[0]}: {time.monotonic() - t:.1f} s, exit {code}", flush=True)
        # A good step's words stay out of the log: they have data off the disc,
        # and players send the log in.
        if code != 0:
            print(out[-3000:])
            print(f"{args[0]} failed")
            raise SystemExit(5 if code in (-9, 137) else 3)
    if not list(gen.glob("recomp_[0-9]*.c")):
        print("no C code came out")
        raise SystemExit(3)
    # The part of the generated code that is the same for every game.
    shutil.copyfile(kit / "xboxrecomp/templates/runtime/recomp_types.h", gen / "recomp_types.h")
    done.write_text(want)
    return gen


def compile_all(kit, work, gen, llvm, version, jobs):
    """Every source file -> work/o/*.o. Returns the objects, in link order."""
    info = json.loads((kit / "build.json").read_text(encoding="utf-8"))
    place = {"@KIT@": str(kit), "@WORK@": str(work)}

    def fill(args):
        for k, v in place.items():
            args = [a.replace(k, v) for a in args]
        return args

    flags = [fill(f) for f in info["flags"]]
    files = [(Path(fill([f])[0]), flags[k]) for f, k in info["files"]]
    files += [(p, flags[info["gen"]]) for p in sorted(gen.glob("*.c"))]
    objects = work / "o"
    objects.mkdir(exist_ok=True)
    headers = stamp(version, *(p.read_bytes() for p in sorted(gen.glob("*.h"))))
    todo, result, total, ready = [], [], 0, 0
    for path, f in files:
        size = path.stat().st_size + 40000      # small files cost their headers
        o = objects / (path.stem + ".o")
        mark = o.with_suffix(".ok")
        want = stamp(headers, "\n".join(f), path.read_bytes())
        result.append(o)
        total += size
        if o.is_file() and mark.is_file() and mark.read_text() == want:
            ready += size
        else:
            mark.unlink(missing_ok=True)
            todo.append((size, path, f, o, mark, want))
    todo.sort(key=lambda t: -t[0])              # the long ones first: no waiting at the end
    print(f"{len(files)} files, {len(todo)} to compile, {jobs} at a time, {available_mb()} MB free", flush=True)
    state = {"done": ready, "n": len(files) - len(todo)}
    lock = threading.Lock()

    def show():
        progress(GENERATE + (0.985 - GENERATE) * state["done"] / total,
                 f"Compiling the game ({state['n']} of {len(files)} files)")

    def one(job):
        size, path, f, o, mark, want = job
        part = o.with_suffix(".part")
        args = [str(llvm), "clang", *f, "-c", str(path), "-o", str(part)]
        code, out = children.run(args)
        if code != 0 and not children.stopped:
            # Android ends programs when memory runs short: once more, alone.
            with alone:
                code, out = children.run(args)
        if code != 0:
            print(f"{path.name}: exit {code}\n{out[-3000:]}", flush=True)
            return code
        os.replace(part, o)
        mark.write_text(want)
        with lock:
            state["done"] += size
            state["n"] += 1
            show()
        return 0

    alone = threading.Lock()
    show()
    with ThreadPoolExecutor(jobs) as pool:
        codes = [c for c in pool.map(one, todo) if c]
    if codes:
        raise SystemExit(5 if all(c in (-9, 137) for c in codes) else 4)
    return result, fill(info["link"])


def make_mods(kit, game, mods, work):
    """make_mods.py, its lines passed on as they come."""
    p = children.start([sys.executable, "-u", str(kit / "make_mods.py"), "--kit", str(kit), "--game", str(game),
                        "--mods", str(mods), "--work", str(work / "mods")])
    for line in p.stdout:
        if line.startswith("progress "):
            _, at, text = line.rstrip().split(" ", 2)
            print(f"progress {share + (1 - share) * float(at):.4f} {text}", flush=True)
        else:
            print(line, end="", flush=True)
    code = children.finish(p)
    if children.stopped:
        raise SystemExit(1)
    if code != 0:
        print(f"make_mods.py: exit {code}\nnote The RE-Amped2 menus and extras couldn't be made. "
              "The game works without them.", flush=True)


def main():
    a = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    a.add_argument("--kit", type=Path, required=True)
    a.add_argument("--xbe", type=Path, required=True)
    a.add_argument("--work", type=Path, required=True)
    a.add_argument("--out", type=Path, required=True)
    a.add_argument("--llvm", type=Path, required=True, help="Clang and LLD in one program (libllvm.so)")
    a.add_argument("--jobs", type=int, default=0)
    a.add_argument("--mods", type=Path, help="the player's mods folder, beside their game folder")
    o = a.parse_args()
    global share
    if o.mods:
        share = 0.85
    signal.signal(signal.SIGTERM, children.stop)
    os.environ["TMPDIR"] = str(o.work / "tmp")
    (o.work / "tmp").mkdir(parents=True, exist_ok=True)
    version = (o.kit / "manifest.txt").read_text(encoding="utf-8")

    t = time.monotonic()
    gen = generate(o.kit, o.xbe, o.work, version)
    t1 = time.monotonic()
    objects, link = compile_all(o.kit, o.work, gen, o.llvm, version, o.jobs or job_count())
    t2 = time.monotonic()
    progress(0.99, "Putting the pieces together")
    part = o.out.with_name(o.out.name + ".part")
    rsp = o.work / "objects.rsp"
    rsp.write_text("\n".join(f'"{p}"' for p in objects))
    link = [x for w in link for x in ([f"@{rsp}"] if w == "@OBJECTS@" else [w])]
    code, out = children.run([str(o.llvm), "ld.lld", *link, "-o", str(part)])
    if code != 0:
        print("link: exit %d\n%s" % (code, out[-6000:]))
        raise SystemExit(5 if code in (-9, 137) else 4)
    os.replace(part, o.out)
    print(f"Done: C code {t1 - t:.0f} s, compiler {t2 - t1:.0f} s, link {time.monotonic() - t2:.1f} s; "
          f"{o.out.stat().st_size >> 20} MB")
    if o.mods:
        make_mods(o.kit, o.xbe.parent, o.mods, o.work)
    share = 1.0
    progress(1, "Done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
