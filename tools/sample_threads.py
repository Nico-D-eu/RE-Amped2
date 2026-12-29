"""
Where is each thread of a running RE-Amped2.exe spending its time?

A poor man's profiler for hangs: start the exe (or attach to a running one),
wait, then repeatedly suspend every thread, read its host RIP, and map it
through the .pdb to the generated function, the C source line, and the guest
address label (loc_XXXXXXXX) that line sits under. A thread spinning in a
tight guest loop shows up as the same one or two guest addresses on every
sample.

    py -3 tools/sample_threads.py                       # start, wait 15 s, sample
    py -3 tools/sample_threads.py --env RECOMP_VBLANK=1 --wait 20
    py -3 tools/sample_threads.py --pid 1234            # attach instead

Needs the .pdb beside the .exe (CMakeLists.txt builds one in Release).
"""

import argparse
import collections
import ctypes
import ctypes.wintypes as wt
import os
import re
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXE = os.path.join(ROOT, "build", "Release", "RE-Amped2.exe")

k32 = ctypes.WinDLL("kernel32", use_last_error=True)
dbg = ctypes.WinDLL("dbghelp", use_last_error=True)

TH32CS_SNAPTHREAD = 0x4
THREAD_ALL = 0x0002 | 0x0008 | 0x0010 | 0x0040  # suspend/resume, get/set ctx, query
PROCESS_ALL = 0x0400 | 0x0010                    # query info, vm read
CONTEXT_CONTROL = 0x00100001
CTX_SIZE = 1232
CTX_FLAGS_OFF, CTX_RSP_OFF, CTX_RIP_OFF = 0x30, 0x98, 0xF8


class THREADENTRY32(ctypes.Structure):
    _fields_ = [("dwSize", wt.DWORD), ("cntUsage", wt.DWORD),
                ("th32ThreadID", wt.DWORD), ("th32OwnerProcessID", wt.DWORD),
                ("tpBasePri", wt.LONG), ("tpDeltaPri", wt.LONG),
                ("dwFlags", wt.DWORD)]


class SYMBOL_INFO(ctypes.Structure):
    _fields_ = [("SizeOfStruct", wt.ULONG), ("TypeIndex", wt.ULONG),
                ("Reserved", ctypes.c_uint64 * 2), ("Index", wt.ULONG),
                ("Size", wt.ULONG), ("ModBase", ctypes.c_uint64),
                ("Flags", wt.ULONG), ("Value", ctypes.c_uint64),
                ("Address", ctypes.c_uint64), ("Register", wt.ULONG),
                ("Scope", wt.ULONG), ("Tag", wt.ULONG), ("NameLen", wt.ULONG),
                ("MaxNameLen", wt.ULONG), ("Name", ctypes.c_char * 256)]


class IMAGEHLP_LINE64(ctypes.Structure):
    _fields_ = [("SizeOfStruct", wt.DWORD), ("Key", ctypes.c_void_p),
                ("LineNumber", wt.DWORD), ("FileName", ctypes.c_char_p),
                ("Address", ctypes.c_uint64)]


k32.OpenThread.restype = wt.HANDLE
k32.OpenProcess.restype = wt.HANDLE
k32.CreateToolhelp32Snapshot.restype = wt.HANDLE
k32.GetThreadContext.argtypes = [wt.HANDLE, ctypes.c_void_p]
dbg.SymFromAddr.argtypes = [wt.HANDLE, ctypes.c_uint64,
                            ctypes.POINTER(ctypes.c_uint64),
                            ctypes.POINTER(SYMBOL_INFO)]
dbg.SymGetLineFromAddr64.argtypes = [wt.HANDLE, ctypes.c_uint64,
                                     ctypes.POINTER(wt.DWORD),
                                     ctypes.POINTER(IMAGEHLP_LINE64)]


def threads_of(pid):
    snap = k32.CreateToolhelp32Snapshot(TH32CS_SNAPTHREAD, 0)
    te = THREADENTRY32()
    te.dwSize = ctypes.sizeof(te)
    tids = []
    ok = k32.Thread32First(snap, ctypes.byref(te))
    while ok:
        if te.th32OwnerProcessID == pid:
            tids.append(te.th32ThreadID)
        ok = k32.Thread32Next(snap, ctypes.byref(te))
    k32.CloseHandle(snap)
    return tids


def sample_rip(tid):
    """(rip, rsp) of a thread, read while it is suspended."""
    h = k32.OpenThread(THREAD_ALL, False, tid)
    if not h:
        return None
    raw = ctypes.create_string_buffer(CTX_SIZE + 16)
    base = (ctypes.addressof(raw) + 15) & ~15          # CONTEXT is 16-aligned
    ctypes.c_uint32.from_address(base + CTX_FLAGS_OFF).value = CONTEXT_CONTROL
    try:
        if k32.SuspendThread(h) == 0xFFFFFFFF:
            return None
        try:
            if not k32.GetThreadContext(h, ctypes.c_void_p(base)):
                return None
            return (ctypes.c_uint64.from_address(base + CTX_RIP_OFF).value,
                    ctypes.c_uint64.from_address(base + CTX_RSP_OFF).value)
        finally:
            k32.ResumeThread(h)
    finally:
        k32.CloseHandle(h)


_src_cache = {}
LOC_RE = re.compile(r"^loc_([0-9A-Fa-f]{8}):")


def guest_label(path, line):
    """Nearest loc_XXXXXXXX label at or above a generated source line."""
    if path not in _src_cache:
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                _src_cache[path] = f.read().splitlines()
        except OSError:
            _src_cache[path] = []
    lines = _src_cache[path]
    for i in range(min(line, len(lines)) - 1, -1, -1):
        m = LOC_RE.match(lines[i])
        if m:
            return "0x" + m.group(1).upper()
        if lines[i].startswith("void ") and lines[i].endswith("(void)"):
            break
    return "?"


class ADDRESS64(ctypes.Structure):
    _fields_ = [("Offset", ctypes.c_uint64), ("Segment", wt.WORD), ("Mode", wt.DWORD)]


class KDHELP64(ctypes.Structure):
    _fields_ = [("Thread", ctypes.c_uint64), ("ThCallbackStack", wt.DWORD),
                ("ThCallbackBStore", wt.DWORD), ("NextCallback", wt.DWORD),
                ("FramePointer", wt.DWORD), ("KiCallUserMode", ctypes.c_uint64),
                ("KeUserCallbackDispatcher", ctypes.c_uint64),
                ("SystemRangeStart", ctypes.c_uint64),
                ("KiUserExceptionDispatcher", ctypes.c_uint64),
                ("StackBase", ctypes.c_uint64), ("StackLimit", ctypes.c_uint64),
                ("BuildVersion", wt.DWORD), ("RetpolineStubFunctionTableSize", wt.DWORD),
                ("RetpolineStubFunctionTable", ctypes.c_uint64),
                ("RetpolineStubOffset", wt.DWORD), ("RetpolineStubSize", wt.DWORD),
                ("Reserved0", ctypes.c_uint64 * 2)]


class STACKFRAME64(ctypes.Structure):
    _fields_ = [("AddrPC", ADDRESS64), ("AddrReturn", ADDRESS64),
                ("AddrFrame", ADDRESS64), ("AddrStack", ADDRESS64),
                ("AddrBStore", ADDRESS64), ("FuncTableEntry", ctypes.c_void_p),
                ("Params", ctypes.c_uint64 * 4), ("Far", wt.BOOL),
                ("Virtual", wt.BOOL), ("Reserved", ctypes.c_uint64 * 3),
                ("KdHelp", KDHELP64)]


CONTEXT_FULL = 0x0010000B
CTX_RBP_OFF = 0xA0


def native_stack(hproc, tid, depth=40):
    """Native call stack of a thread (suspended while walked), as addresses.

    Recompiled guest functions are ordinary native frames, so the walk names
    the guest call chain that led into a host wait -- which the RIP alone,
    sitting in ntdll, cannot."""
    h = k32.OpenThread(THREAD_ALL, False, tid)
    if not h:
        return []
    raw = ctypes.create_string_buffer(CTX_SIZE + 16)
    base = (ctypes.addressof(raw) + 15) & ~15
    ctypes.c_uint32.from_address(base + CTX_FLAGS_OFF).value = CONTEXT_FULL
    pcs = []
    if k32.SuspendThread(h) == 0xFFFFFFFF:
        k32.CloseHandle(h)
        return []
    try:
        if not k32.GetThreadContext(h, ctypes.c_void_p(base)):
            return []
        sf = STACKFRAME64()
        sf.AddrPC.Offset = ctypes.c_uint64.from_address(base + CTX_RIP_OFF).value
        sf.AddrStack.Offset = ctypes.c_uint64.from_address(base + CTX_RSP_OFF).value
        sf.AddrFrame.Offset = ctypes.c_uint64.from_address(base + CTX_RBP_OFF).value
        sf.AddrPC.Mode = sf.AddrStack.Mode = sf.AddrFrame.Mode = 3  # AddrModeFlat
        fta = ctypes.cast(dbg.SymFunctionTableAccess64, ctypes.c_void_p)
        gmb = ctypes.cast(dbg.SymGetModuleBase64, ctypes.c_void_p)
        dbg.StackWalk64.argtypes = [wt.DWORD, wt.HANDLE, wt.HANDLE,
                                    ctypes.POINTER(STACKFRAME64), ctypes.c_void_p,
                                    ctypes.c_void_p, ctypes.c_void_p,
                                    ctypes.c_void_p, ctypes.c_void_p]
        for _ in range(depth):
            if not dbg.StackWalk64(0x8664, hproc, h, ctypes.byref(sf),
                                   ctypes.c_void_p(base), None, fta, gmb, None):
                break
            if not sf.AddrPC.Offset:
                break
            pcs.append(sf.AddrPC.Offset)
    finally:
        k32.ResumeThread(h)
        k32.CloseHandle(h)
    return pcs


def symbolize(hproc, addr):
    sym = SYMBOL_INFO()
    sym.SizeOfStruct = 88   # sizeof(SYMBOL_INFO) with a 1-char Name, per dbghelp
    sym.MaxNameLen = 255
    disp = ctypes.c_uint64(0)
    name = "?"
    if dbg.SymFromAddr(hproc, addr, ctypes.byref(disp), ctypes.byref(sym)):
        name = "%s+0x%X" % (sym.Name.decode(errors="replace"), disp.value)
    ln = IMAGEHLP_LINE64()
    ln.SizeOfStruct = ctypes.sizeof(ln)
    d32 = wt.DWORD(0)
    where, label = "", ""
    if dbg.SymGetLineFromAddr64(hproc, addr, ctypes.byref(d32), ctypes.byref(ln)):
        path = ln.FileName.decode(errors="replace")
        where = "%s:%d" % (os.path.basename(path), ln.LineNumber)
        if "recomp" + os.sep + "gen" in path or "recomp/gen" in path:
            label = guest_label(path, ln.LineNumber)
    return name, where, label


def print_callers(hproc, pid, wanted, samples, interval):
    """Who calls a function on the busiest game thread.

    Samples that thread's whole native stack and, for each sample whose
    innermost frame is `wanted`, counts the chain above it. The offsets into
    the symbol are printed too: a system DLL without a PDB has export names
    only, so a large offset means the name is a neighbour's, not the
    function's."""
    game = collections.Counter()
    names = {}

    def name_of(pc):
        if pc not in names:
            names[pc] = symbolize(hproc, pc)
        return names[pc]

    for _ in range(40):
        for tid in threads_of(pid):
            r = sample_rip(tid)
            if r and name_of(r[0])[1].startswith("recomp_"):
                game[tid] += 1
        time.sleep(0.02)
    if not game:
        sys.exit("no thread is in recompiled code")
    tid = game.most_common(1)[0][0]
    total, leaf, chains, offs = 0, collections.Counter(), collections.Counter(), collections.Counter()
    for _ in range(samples):
        pcs = native_stack(hproc, tid)
        if pcs:
            total += 1
            fn, _, off = name_of(pcs[0])[0].partition("+")
            leaf[fn] += 1
            if fn == wanted:
                offs[off] += 1
                chains[" < ".join("%s[%s]" % (name_of(pc)[0], name_of(pc)[1])
                                  for pc in pcs[1:7])] += 1
        time.sleep(interval)
    print("\nthread %d: %d stacks, %s innermost in %d (%.1f%%)"
          % (tid, total, wanted, leaf[wanted], 100.0 * leaf[wanted] / max(1, total)))
    print("  innermost: " + ", ".join("%s %.1f%%" % (f, 100.0 * n / total)
                                      for f, n in leaf.most_common(15)))
    print("  offsets into it: " + ", ".join("%s x%d" % o for o in offs.most_common(12)))
    for c, n in chains.most_common(12):
        print("  %4d  %s" % (n, c))


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pid", type=int, help="attach to a running process")
    ap.add_argument("--env", action="append", default=[], metavar="NAME=VALUE")
    ap.add_argument("--wait", type=float, default=15.0, help="seconds before sampling")
    ap.add_argument("--samples", type=int, default=40)
    ap.add_argument("--interval", type=float, default=0.05)
    ap.add_argument("--top", type=int, default=4,
                    help="functions listed per thread; above 4, counted per function rather than per source line")
    ap.add_argument("--log", default=os.path.join(ROOT, "diag", "sample_threads.txt"),
                    help="stderr of a started exe goes here")
    ap.add_argument("--stacks", action="store_true",
                    help="also print each thread's native call stack once, "
                         "keeping the frames in recompiled or runtime code")
    ap.add_argument("--all-frames", action="store_true",
                    help="with --stacks, keep every frame (system DLLs too)")
    ap.add_argument("--callers", metavar="FUNCTION",
                    help="only show who calls FUNCTION on the busiest game thread")
    args = ap.parse_args()

    proc = None
    if args.pid:
        pid = args.pid
    else:
        env = dict(os.environ)
        for kv in args.env:
            k, _, v = kv.partition("=")
            env[k] = v
        os.makedirs(os.path.dirname(args.log), exist_ok=True)
        log = open(args.log, "wb")
        proc = subprocess.Popen([EXE], cwd=ROOT, env=env,
                                stdout=subprocess.DEVNULL, stderr=log)
        pid = proc.pid
        print("started pid %d, waiting %.0fs ..." % (pid, args.wait))
        time.sleep(args.wait)
        if proc.poll() is not None:
            sys.exit("exe exited (code %s) before sampling; see %s"
                     % (proc.returncode, args.log))

    hproc = k32.OpenProcess(PROCESS_ALL, False, pid)
    dbg.SymSetOptions(0x2 | 0x10)  # UNDNAME | LOAD_LINES
    if not dbg.SymInitialize(hproc, os.path.dirname(EXE).encode(), True):
        sys.exit("SymInitialize failed: %d" % ctypes.get_last_error())

    dbg.SymFunctionTableAccess64.restype = ctypes.c_void_p
    dbg.SymGetModuleBase64.restype = ctypes.c_uint64
    if args.callers:
        print_callers(hproc, pid, args.callers, args.samples, args.interval)
        dbg.SymCleanup(hproc)
        if proc:
            proc.kill()
        return
    if args.stacks:
        for tid in threads_of(pid):
            frames = native_stack(hproc, tid)
            named = []
            for pc in frames:
                name, where, label = symbolize(hproc, pc)
                if args.all_frames or where or name.startswith(("sub_", "xbox_", "bridge_", "recomp_")):
                    named.append("%s%s" % (name.split("+")[0],
                                           (" [guest %s]" % label) if label and label != "?" else ""))
            if named:
                print("\nthread %d native stack (own code only):" % tid)
                for n in named[:24]:
                    print("    " + n)

    hits = collections.defaultdict(collections.Counter)
    for _ in range(args.samples):
        for tid in threads_of(pid):
            r = sample_rip(tid)
            if r:
                hits[tid][r[0]] += 1
        time.sleep(args.interval)

    for tid, ctr in sorted(hits.items(), key=lambda kv: -max(kv[1].values())):
        total = sum(ctr.values())
        byfunc = collections.Counter()
        detail = {}
        for rip, n in ctr.items():
            name, where, label = symbolize(hproc, rip)
            key = (name.split("+")[0], "" if args.top > 4 else label,
                   where.split(":")[0] if args.top > 4 else where)
            byfunc[key] += n
        top = byfunc.most_common(args.top)
        print("\nthread %d  (%d samples)" % (tid, total))
        # Where the thread was, by kind of code: the recompiled game
        # (recomp/gen), the toolkit and the port (other source lines), or
        # Windows and the drivers (no source line). Waits count as Windows.
        kinds = collections.Counter()
        for (fn, label, where), n in byfunc.items():
            kinds["game" if where.startswith("recomp_") else
                  "runtime" if where else "system"] += n
        print("  split: " + ", ".join("%s %d%%" % (k, 100 * kinds[k] // total)
                                      for k in ("game", "runtime", "system")))
        for (fn, label, where), n in top:
            print("  %3d%%  %-32s guest %-11s %s" % (100 * n // total, fn, label or "-", where))

    dbg.SymCleanup(hproc)
    if proc:
        proc.kill()


if __name__ == "__main__":
    main()
