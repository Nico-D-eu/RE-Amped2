/**
 * Manual function overrides and ICALL diagnostics
 *
 * This file provides:
 *   - recomp_lookup_manual()  : intercept specific Xbox VAs with hand-written code
 *   - recomp_icall_fail_log() : log when an indirect call target can't be resolved
 *   - ICALL trace ring buffer  : globals used by the RECOMP_ICALL macro
 *
 * The recomp pipeline generates an auto-dispatch table (recomp_lookup) that
 * resolves most function addresses. recomp_lookup_manual() is called FIRST,
 * giving you a chance to override any function with a custom implementation.
 *
 * Common reasons to add manual overrides:
 *   - Trace a function to understand call flow (wrap the generated version)
 *   - Fix a function the lifter translated incorrectly
 *   - Stub out a function that crashes (return early, set eax to a safe value)
 *   - Redirect a function to a native implementation (e.g., skip CRT init)
 *   - Intercept D3D/audio calls for custom rendering or sound
 */

#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

/* ── ICALL trace ring buffer ───────────────────────────────── */

/*
 * These globals are written by the RECOMP_ICALL macro (defined in
 * recomp_types.h) every time an indirect call is dispatched. When a
 * crash occurs, the VEH handler or recomp_icall_fail_log() can dump
 * the last 16 call targets to help you trace what happened.
 *
 * The runtime owns them: xbox_kernel defines all three in
 * src/kernel/xbox_memory_layout.c, and recomp_types.h declares them extern.
 * Declare, do not define -- a definition here as well is a duplicate symbol,
 * and a project copied from this template failed to link on all three:
 *
 *   xbox_memory_layout.obj : error LNK2005: g_icall_count already defined
 *                            in recomp_manual.obj
 */
extern volatile uint32_t g_icall_trace[16];
extern volatile uint32_t g_icall_trace_idx;
extern volatile uint64_t g_icall_count;

typedef void (*recomp_func_t)(void);

/* ── Register state (defined in xbox_memory_layout.c) ──────── */

/* The generated runtime header, for the register file (g_eax, g_esp ...),
 * MEM32 and XBOX_PTR. The bare eax/esp aliases exist only under
 * RECOMP_GENERATED_CODE, so hand-written code spells the globals out. It
 * declares the registers
 * RECOMP_TLS, which a hand-written `extern uint32_t g_eax;` here would not:
 * that resolves to the image's TLS template rather than the calling thread's
 * copy, so an override would read and write registers nobody else sees. */
#include <string.h>
#include "recomp/gen/recomp_types.h"

/* ── Diagnostics ───────────────────────────────────────────── */

/* printf to stderr for a probe pasted into generated code, which cannot
 * include stdio.h (the Ghidra-named declarations collide with the CRT's). */
#include <stdarg.h>
#include <stdlib.h>
void amped2_diag(const char *fmt, ...)
{
    va_list ap;
    va_start(ap, fmt);
    vfprintf(stderr, fmt, ap);
    va_end(ap);
    fflush(stderr);
}

/* Timestamped event, for probes pasted into generated code: milliseconds
 * since the first event, the host thread, a tag and three values. */
#if defined(_WIN32)
__declspec(dllimport) unsigned long __stdcall GetCurrentThreadId(void);
__declspec(dllimport) int __stdcall QueryPerformanceCounter(long long *);
__declspec(dllimport) int __stdcall QueryPerformanceFrequency(long long *);
__declspec(dllimport) unsigned long __stdcall GetTickCount(void);
__declspec(dllimport) void __stdcall Sleep(unsigned long);
#else
/* The toolkit's POSIX versions (win32_compat.c), whose DWORD is 32 bits. */
uint32_t GetCurrentThreadId(void);
int QueryPerformanceCounter(long long *);
int QueryPerformanceFrequency(long long *);
uint32_t GetTickCount(void);
void Sleep(uint32_t);
#endif
void amped2_race(const char *tag, uint32_t a, uint32_t b, uint32_t c)
{
    static long long f, t0;
    long long now;
    if (!f) {
        QueryPerformanceFrequency(&f);
        QueryPerformanceCounter(&t0);
    }
    QueryPerformanceCounter(&now);
    fprintf(stderr, "[RACE] %9.3f ms t%-6lu %s %08X %08X %08X\n",
            (double)(now - t0) * 1000.0 / (double)f,
            (unsigned long)GetCurrentThreadId(), tag, a, b, c);
    fflush(stderr);
}

/* Object lifetimes through the game's operator new/delete (sub_0002CFD0 /
 * sub_0002D040), by the caller of new: which call sites keep objects alive.
 * Paste amped2_new_probe(eax, MEM32(esp + 0xC), MEM32(esp + 0x10),
 * MEM32(esp + 8)) at sub_0002CFD0's loc_0002D02C, and
 * amped2_delete_probe(MEM32(esp + 4), MEM32(esp)) at loc_0002D040.
 * Every 20000 news the callers holding the most live objects are listed. */
#define LIVE_SLOTS (1u << 20)
#define SITE_SLOTS 2048
static struct { uint32_t ptr; uint16_t site; } s_live[LIVE_SLOTS];
static struct { uint32_t ret, news, deletes, bytes, flags; } s_site[SITE_SLOTS];
static uint32_t s_news, s_deletes, s_unknown_deletes;
#if defined(_MSC_VER)
long _InterlockedExchange(long volatile *, long);
void _mm_pause(void);
#pragma intrinsic(_InterlockedExchange, _mm_pause)
#define live_xchg(p, v) _InterlockedExchange((p), (v))
#define live_pause()    _mm_pause()
#else
#define live_xchg(p, v) __atomic_exchange_n((p), (v), __ATOMIC_SEQ_CST)
#if defined(__x86_64__) || defined(__i386__)
#define live_pause()    __builtin_ia32_pause()
#else
#define live_pause()    ((void)0)
#endif
#endif
static volatile long s_live_lock;

static void live_lock(void)   { while (live_xchg(&s_live_lock, 1)) live_pause(); }
static void live_unlock(void) { live_xchg(&s_live_lock, 0); }

static void live_report(void)
{
    uint32_t order[16] = {0}, i, k;
    for (i = 1; i < SITE_SLOTS; i++) {
        uint32_t live = s_site[i].news - s_site[i].deletes;
        if (!s_site[i].ret)
            continue;
        for (k = 0; k < 16; k++) {
            uint32_t o = order[k];
            if (!o || live > s_site[o].news - s_site[o].deletes) {
                memmove(&order[k + 1], &order[k], (15 - k) * sizeof order[0]);
                order[k] = i;
                break;
            }
        }
    }
    /* XACT sound cues (new at 0x0031005C): what the live ones are waiting
     * on -- refcount (+0x34), flags (+0x38), and the state (+0x30) of each
     * of the three track slots (+0x28/+0x2C/+0x30, 0 = empty). */
    {
        static struct { uint32_t key[5], count; } h[32];
        uint32_t n = 0, j, t;
        memset(h, 0, sizeof h);
        for (j = 0; j < LIVE_SLOTS; j++) {
            uint32_t p = s_live[j].ptr, key[5];
            if (!p || p == 0xFFFFFFFFu || s_site[s_live[j].site].ret != 0x0031005Cu)
                continue;
            key[0] = MEM32(p + 0x34);
            key[1] = MEM16(p + 0x38);
            for (t = 0; t < 3; t++) {
                uint32_t tr = MEM32(p + 0x28 + t * 4);
                key[2 + t] = tr ? 0x10000u | MEM16(tr + 0x30) : 0;
            }
            for (t = 0; t < 32; t++)
                if (!h[t].count || !memcmp(h[t].key, key, sizeof key)) {
                    memcpy(h[t].key, key, sizeof key);
                    h[t].count++;
                    break;
                }
            n++;
        }
        fprintf(stderr, "[LIVE] %u live XACT cues by (refs, flags, track states):\n", n);
        for (t = 0; t < 32 && h[t].count; t++)
            fprintf(stderr, "[LIVE]   refs %u flags %04X tracks %05X %05X %05X: %u\n",
                    h[t].key[0], h[t].key[1], h[t].key[2], h[t].key[3], h[t].key[4], h[t].count);
    }
    fprintf(stderr, "[LIVE] %u news, %u deletes (%u of unknown objects); top live by caller of new:\n",
            s_news, s_deletes, s_unknown_deletes);
    for (k = 0; k < 16 && order[k]; k++) {
        i = order[k];
        fprintf(stderr, "[LIVE]   ret 0x%08X flags %08X: %u new, %u deleted, %u live, %u bytes total\n",
                s_site[i].ret, s_site[i].flags, s_site[i].news, s_site[i].deletes,
                s_site[i].news - s_site[i].deletes, s_site[i].bytes);
    }
    fflush(stderr);
}

void amped2_new_probe(uint32_t ptr, uint32_t size, uint32_t flags, uint32_t ret)
{
    uint32_t i, k, site = 0;
    if (!ptr)
        return;
    live_lock();
    for (i = (ret * 2654435761u) & (SITE_SLOTS - 1), k = 0; k < SITE_SLOTS; k++, i = (i + 1) & (SITE_SLOTS - 1)) {
        if (!i) continue;
        if (s_site[i].ret == ret || !s_site[i].ret) {
            s_site[i].ret = ret;
            site = i;
            break;
        }
    }
    if (site) {
        s_site[site].news++;
        s_site[site].bytes += size;
        s_site[site].flags = flags;
        for (i = (ptr >> 3) & (LIVE_SLOTS - 1), k = 0; k < 256; k++, i = (i + 1) & (LIVE_SLOTS - 1))
            if (!s_live[i].ptr || s_live[i].ptr == 0xFFFFFFFFu || s_live[i].ptr == ptr) {
                if (s_live[i].ptr == ptr)       /* reused without a delete we saw */
                    s_site[s_live[i].site].deletes++;
                s_live[i].ptr = ptr;
                s_live[i].site = (uint16_t)site;
                break;
            }
    }
    s_news++;
    live_unlock();
    if (s_news % 20000 == 0)
        live_report();
}

void amped2_delete_probe(uint32_t ptr, uint32_t ret)
{
    uint32_t i, k;
    (void)ret;
    if (!ptr)
        return;
    live_lock();
    s_deletes++;
    for (i = (ptr >> 3) & (LIVE_SLOTS - 1), k = 0; k < 256 && s_live[i].ptr; k++, i = (i + 1) & (LIVE_SLOTS - 1))
        if (s_live[i].ptr == ptr) {
            s_site[s_live[i].site].deletes++;
            s_live[i].ptr = 0xFFFFFFFFu;
            live_unlock();
            return;
        }
    s_unknown_deletes++;
    live_unlock();
}

/* XACT cue lifecycle trace (RECOMP_CUE_TRACE=<lines>): Play, Stop, Release
 * and notification events with the cue, its refcount and flags, and the
 * caller. For probes pasted at the entry labels of sub_00310369 (Play),
 * sub_00312FB0 (Stop), sub_00312C4F (Release), sub_00313600 (notify). */
void amped2_cue_event(const char *tag, uint32_t cue, uint32_t a, uint32_t caller)
{
    static long limit = -1, lines;
    if (limit < 0) {
        const char *e = getenv("RECOMP_CUE_TRACE");
        limit = e ? atol(e) : 0;
    }
    if (lines >= limit)
        return;
    lines++;
    fprintf(stderr, "[CUE] %-7s cue %08X refs %u flags %04X arg %08X from %08X\n", tag, cue,
            cue ? MEM32(cue + 0x34) : 0, cue ? MEM16(cue + 0x38) : 0, a, caller);
}

/* Allocation probe, for a call pasted into the generated allocators
 * (sub_000DC0F0 at loc_000DC1B8, sub_000DC1E0 at loc_000DC2AD -- see README
 * "Bring-up notes"): who allocates from which heap object, by caller and
 * thread, printed by the OOM wrapper below. RECOMP_AP_HEAP=<object> also
 * logs every 20th allocation into that one heap. Nothing calls it unless
 * the generated code has been edited to. */
#define PROBE_SLOTS 4096
static struct { uint32_t heap, ret, count, bytes, fails; unsigned long tid; } s_ap[PROBE_SLOTS];
void amped2_alloc_probe(uint32_t heap, uint32_t size, uint32_t result, uint32_t ret)
{
    unsigned long tid = GetCurrentThreadId();
    int i;
    for (i = 0; i < PROBE_SLOTS; i++) {
        if (s_ap[i].count && s_ap[i].heap == heap && s_ap[i].ret == ret && s_ap[i].tid == tid)
            break;
        if (!s_ap[i].count) {
            s_ap[i].heap = heap; s_ap[i].ret = ret; s_ap[i].tid = tid;
            break;
        }
    }
    if (i == PROBE_SLOTS)
        return;
    s_ap[i].count++;
    s_ap[i].bytes += size;
    if (!result)
        s_ap[i].fails++;
    {
        static uint32_t watch_heap = 1;
        if (watch_heap == 1) {
            const char *e = getenv("RECOMP_AP_HEAP");
            watch_heap = e ? (uint32_t)strtoul(e, NULL, 0) : 0;
        }
        if (!watch_heap || heap != watch_heap)
            return;
    }
    {
        static uint32_t n, total;
        n++;
        total += size;
        if (n % 20 == 0 || size > 1000)
            fprintf(stderr, "[AP] heap 0x%08X: alloc #%u size %u from 0x%08X tid %lu, %u bytes so far%s\n",
                    heap, n, size, ret, tid, total, result ? "" : " FAILED");
    }
}

static void alloc_probe_dump(uint32_t heap)
{
    int i;
    live_report();
    fprintf(stderr, "[AP] allocations from heap object 0x%08X, by caller and thread:\n", heap);
    for (i = 0; i < PROBE_SLOTS && s_ap[i].count; i++)
        if (s_ap[i].heap == heap || s_ap[i].count >= 200)
            fprintf(stderr, "[AP]   heap 0x%08X ret 0x%08X tid %5lu: %u allocs, %u bytes, %u failed\n",
                    s_ap[i].heap, s_ap[i].ret, s_ap[i].tid, s_ap[i].count, s_ap[i].bytes, s_ap[i].fails);
    fflush(stderr);
}

/*
 * Deep guest backtrace: every stack dword from esp up that is a real return
 * address, meaning the guest code bytes just before it are a call instruction.
 * Guest code is mapped at its own VA, so this is checked directly. It still
 * over-reports (dead frames keep their return addresses), but only with values
 * that genuinely were call sites, which is what makes the chain readable.
 * Much deeper than the runtime's 200-dword exit dump, which the XAPI launch
 * path's on-stack launch-data buffer alone overflows.
 */
extern uint32_t g_xbox_code_lo, g_xbox_code_hi;

static int is_return_address(uint32_t v)
{
    if (v < g_xbox_code_lo + 8 || v >= g_xbox_code_hi)
        return 0;
    if (MEM8(v - 5) == 0xE8)                                    /* call rel32 */
        return 1;
    if (MEM8(v - 2) == 0xFF && ((MEM8(v - 1) >> 3) & 7) == 2)  /* call reg/[reg] */
        return 1;
    if (MEM8(v - 3) == 0xFF && ((MEM8(v - 2) >> 3) & 7) == 2)  /* call [reg+d8] */
        return 1;
    if (MEM8(v - 6) == 0xFF && ((MEM8(v - 5) >> 3) & 7) == 2)  /* call [abs]/[reg+d32] */
        return 1;
    return 0;
}

static void dump_guest_backtrace(const char *why, uint32_t max_dwords)
{
    uint32_t i, shown = 0;

    fprintf(stderr, "[BT] %s: esp=0x%08X eax=%08X ecx=%08X edx=%08X "
            "ebx=%08X esi=%08X edi=%08X\n", why, g_esp, g_eax, g_ecx, g_edx,
            g_ebx, g_esi, g_edi);
    fprintf(stderr, "[BT]   raw:");
    for (i = 0; i < 16; i++)
        fprintf(stderr, " %08X", MEM32(g_esp + i * 4));
    fprintf(stderr, "\n");
    for (i = 0; i < max_dwords && shown < 48; i++) {
        uint32_t a = g_esp + i * 4, v;
        if (a >= 0x04000000u)
            break;
        v = MEM32(a);
        if (is_return_address(v)) {
            fprintf(stderr, "[BT]   [esp+0x%04X] ret 0x%08X\n", i * 4, v);
            shown++;
        }
    }
    fflush(stderr);
}

/*
 * 0x0002B6C0: the title's out-of-memory handler. sub_0002B740 registers it at
 * 0x0038CE1C and 0x003A7B98; the allocator sub_000DC0F0 calls it when its pool
 * returns NULL (esi == 0, edi = the allocator object). It tears the title
 * down and launches d:\Boom.xbe. Wrapped, not replaced: it logs which
 * allocation failed, then does what it always did.
 */
extern void sub_0002B6C0_gen(void);
extern void sub_000F37E0(void);   /* src/lua_probe.c */
extern void sub_000F24C0(void);   /* src/lua_probe.c */
extern void sub_00150E80(void);   /* src/lua_probe.c */
extern void sub_000B1E20(void);   /* src/lua_probe.c */

/* Skip FMV (see sub_00150E80 in lua_probe.c). main.c sets it from
 * AMPED2_PLAY_MOVIES: movies play unless that is 0. */
int g_amped2_skip_movies = 0;

/*
 * 0x0031C4B0: D3DDevice_Swap. It writes FLIP_INCREMENT_WRITE + FLIP_STALL
 * through sub_0031C050 or sub_0031C1D0, and the title calls it once per
 * presented frame (FLIP_STALL alone also comes from sub_0031A180, several
 * times a frame). Wrapped to pace the frame on the title's thread -- see
 * xbox_PresentPace in the toolkit's nv2a_pb_exec.c -- then do what it
 * always did.
 */
extern void sub_0031C4B0_gen(void);
extern void xbox_PresentPace(void);

/* One frame of the title's work alongside the graphics, no more.
 *
 * With exact fences D3D lets the title run two swaps ahead of the GPU, as on
 * the console, and the render thread holds two more frames for the display:
 * 4.0 frames between the pad and the screen at 60 fps, against 2.8 when
 * every kick waited for the walk. So the next frame starts once the walk is
 * done with the previous swap, as it did then. AMPED2_FRAMES_QUEUED=2 leaves it
 * to D3D.
 *
 * AMPED2_QUEUE_TRACE=1: a line every 600 swaps with how many frames lie
 * between the title and the display as the next frame starts. */
extern int nv2a_d3d11_frames_in_flight(void);
extern int xbox_Nv2aFenceExact(void);
extern uint32_t nv2a_pb_flips_done(void);
extern uint32_t nv2a_pb_wait_flips(uint32_t swaps, uint32_t ms);

static void d3d_queue_limit(void)
{
    static int queued = -1, trace;
    static uint32_t swaps, walk[5], show[5], sum, n;
    uint32_t done, w, r;
    int f;

    if (queued < 0) {
        const char *e = getenv("AMPED2_FRAMES_QUEUED");
        queued = e && atoi(e) > 0 ? atoi(e) : 1;
        trace = getenv("AMPED2_QUEUE_TRACE") != NULL;
        swaps = nv2a_pb_flips_done();
    }
    swaps++;
    if (xbox_Nv2aFenceExact()) {
        done = nv2a_pb_wait_flips(swaps - (uint32_t)queued, 100);
        /* A swap that queued no flip, or a walk that is stuck: count again
         * from here rather than wait at every swap. */
        if ((int32_t)(done - (swaps - (uint32_t)queued)) < 0)
            swaps = done + (uint32_t)queued;
    } else {
        done = nv2a_pb_flips_done();
    }
    if ((int32_t)(swaps - done) < 0)
        swaps = done;
    if (!trace)
        return;
    w = swaps - done;
    f = nv2a_d3d11_frames_in_flight();
    r = f > 0 ? (uint32_t)f : 0;
    walk[w > 4 ? 4 : w]++;
    show[r > 4 ? 4 : r]++;
    sum += w + r;
    if (++n == 600) {
        fprintf(stderr, "  [QUEUE] 600 swaps: %.2f frames queued; walk behind by"
                " 0..4+: %u %u %u %u %u; waiting to be shown: %u %u %u %u %u\n",
                sum / 600.0, walk[0], walk[1], walk[2], walk[3], walk[4],
                show[0], show[1], show[2], show[3], show[4]);
        memset(walk, 0, sizeof walk);
        memset(show, 0, sizeof show);
        sum = n = 0;
    }
}

void sub_0031C4B0(void)
{
    /* Opt-in (RECOMP_PACE_PRESENT=1). Measured in ML1: pacing here, before
     * the swap, 48 fps; after it, 23-43 (it collides with D3D's own wait at
     * the next swap); the executor's FLIP_STALL pacing, the default, 51. */
    static int on = -1;
    if (on < 0)
        on = getenv("RECOMP_PACE_PRESENT") != NULL;
    if (on)
        xbox_PresentPace();
    sub_0031C4B0_gen();
    d3d_queue_limit();
}

/*
 * 0x003285F0: D3D's recorded-pushbuffer patcher (RunPushBuffer's fixups). It
 * writes the buffer's jump back into the ring and copies the per-call fixup
 * data into the buffer itself. On the console D3D only does this from the CPU
 * when the GPU has finished with the buffer; otherwise it queues a NOP with an
 * interrupt and patches from the PGRAPH handler (0x322830) when the GPU gets
 * there. Our fence mirror always says the GPU is done, so D3D patched from the
 * CPU three times a frame while the pushbuffer walker was still behind: the
 * walker then followed a later call's jump back (into data, or past commands)
 * and ran earlier calls with later fixups -- the corrupted state in level 2
 * that stayed into the menus.
 *
 * So before patching, make it true. RunPushBuffer (0x328690) has written the
 * jump to the buffer at the ring's write pointer (device + 0) and not yet
 * moved the pointer, so everything before the pointer is complete: set PUT
 * there (D3D's own form, VA & 0x0FFFFFFF) and wait for the walker to report
 * it consumed (DMA_GET == PUT). Every earlier call of the buffer has then
 * run with its own patch. RECOMP_PB_PATCH_NOWAIT=1 restores the old
 * behaviour.
 *
 * With exact fences (RECOMP_FENCE_EXACT, below) D3D knows how far the GPU
 * is and makes the console's choice itself, so there is nothing to wait for.
 */
extern void sub_003285F0_gen(void);
extern int xbox_Nv2aFenceExact(void);

#define AMPED2_D3D_DEVICE_PTR 0x0032CEF8u
#define AMPED2_NV2A_DMA_PUT   0xFD800040u
#define AMPED2_NV2A_DMA_GET   0xFD800044u

void sub_003285F0(void)
{
    static int nowait = -1;
    if (nowait < 0)
        nowait = getenv("RECOMP_PB_PATCH_NOWAIT") != NULL || xbox_Nv2aFenceExact();
    if (!nowait) {
        uint32_t dev = MEM32(AMPED2_D3D_DEVICE_PTR);
        uint32_t put = dev ? (MEM32(dev) & 0x0FFFFFFFu) : 0;
        unsigned long t0 = GetTickCount();
        if (put) {
            uint32_t cur = MEM32(AMPED2_NV2A_DMA_PUT);
            /* Only forward within the same lap; a pointer behind PUT is a
             * wrap D3D has not kicked yet, and the walker is ahead of it. */
            if (put > cur || cur - put > 0x00400000u)
                MEM32(AMPED2_NV2A_DMA_PUT) = put;
            while (MEM32(AMPED2_NV2A_DMA_GET) != MEM32(AMPED2_NV2A_DMA_PUT)) {
                if (GetTickCount() - t0 > 250) {
                    static unsigned said;
                    if (said++ < 8)
                        fprintf(stderr, "  [D3D] pushbuffer patch: GET %08X did not"
                                " reach PUT %08X in 250 ms; patching anyway\n",
                                MEM32(AMPED2_NV2A_DMA_GET), MEM32(AMPED2_NV2A_DMA_PUT));
                    break;
                }
                Sleep(0);
            }
        }
    }
    sub_003285F0_gen();
}

/*
 * Exact fences: D3D and the GPU side by side.
 *
 * With RECOMP_FENCE_EXACT the toolkit's fence word and GET say what the
 * pushbuffer walk has really executed. Told the truth, D3D does what it does
 * on the console: where something has to happen when the GPU gets to a
 * point, it puts a NO_OPERATION with a value there, the GPU stops and
 * interrupts, and the PGRAPH handler (0x003225F0 -> 0x00322830) does it. The
 * value is type | argument << 5. Here the walk's own thread does it at that
 * point of the stream, so there is no interrupt to wait for.
 *
 *    5   KeSetEvent on the event a fence wait sleeps on (miniport + 0x1A4)
 *   12   patch, for the entry at argument | 0x80000000 (in the ring)
 *   13   patch, for entry `argument` of the 64 at device + 0x260
 *   14   as 12, without the count
 *
 * 1 is the swap, which the executor's FLIP_STALL handles, and 11 does
 * nothing on the console either. 7 (a callback the title queued), 8 and 9
 * (GPU registers nothing here reads back) have been no-ops all along.
 */
extern void xbox_SetGuestEvent(uint32_t va);
extern int xbox_Nv2aFenceExact(void);

#define AMPED2_D3D_PATCH_COUNT  0x0032AAACu     /* device + 0x4C */
#define AMPED2_D3D_PATCH_TABLE  0x0032ACC0u     /* device + 0x260 */
#define AMPED2_D3D_MINIPORT_EVT 0x1DBCu         /* from the device pointer */

static uint32_t d3d_xchg(uint32_t va, uint32_t v)
{
    uint32_t old;

    do
        old = MEM32(va);
    while (RECOMP_ATOMIC_CAS32(XBOX_PTR(va), old, v) != old);
    return old;
}

/* sub_003285F0 without guest registers. An entry: +0 the ring address to
 * return to and flags, +4 the next entry (0 none yet, -1 done), +8 where the
 * buffer's jump back is, +C the fixup data, +10 the buffer. The title adds
 * to the list with a compare-and-swap on +4 while this runs, and reuses an
 * entry once +0's 0x40000000 is clear, so those two go last. */
static void amped2_d3d_patch(uint32_t e)
{
    unsigned guard = 0;

    while (e != 0 && e != 0xFFFFFFFFu && guard++ < 4096) {
        uint32_t head = MEM32(e), next;

        MEM32(MEM32(e + 8)) = (head & 0x0FFFFFFFu) + 1u;
        if (head & 0x20000000u) {
            uint32_t at = MEM32(e + 0xC), base = MEM32(e + 0x10), n;
            while ((n = MEM32(at)) != 0xFFFFFFFFu) {
                memcpy((void *)XBOX_PTR(MEM32(at + 4) + base),
                       (const void *)XBOX_PTR(at + 8), n);
                at += 8 + n;
            }
        }
        next = d3d_xchg(e + 4, 0xFFFFFFFFu);
        if (head & 0x80000000u)
            d3d_xchg(e, head & 0xBFFFFFFFu);
        e = next;
    }
}

static void amped2_d3d_software_method(uint32_t value)
{
    static unsigned seen[32];
    uint32_t type = value & 0x1Fu, arg = value >> 5;

    if (seen[type]++ == 0)
        fprintf(stderr, "  [D3D] software method %u (value %08X)\n", type, value);
    if (!xbox_Nv2aFenceExact())
        return;
    switch (type) {
    case 5: {
        uint32_t dev = MEM32(AMPED2_D3D_DEVICE_PTR);
        if (dev)
            xbox_SetGuestEvent(dev + AMPED2_D3D_MINIPORT_EVT);
        break;
    }
    case 12:
        (void)RECOMP_ATOMIC_ADD32(XBOX_PTR(AMPED2_D3D_PATCH_COUNT), -1);
        amped2_d3d_patch(arg | 0x80000000u);
        break;
    case 13:
        (void)RECOMP_ATOMIC_ADD32(XBOX_PTR(AMPED2_D3D_PATCH_COUNT), -1);
        amped2_d3d_patch(AMPED2_D3D_PATCH_TABLE + arg * 20u);
        break;
    case 14:
        amped2_d3d_patch(arg | 0x80000000u);
        break;
    default:
        break;
    }
}

void amped2_d3d_fences_init(void)
{
    extern void nv2a_pb_set_software_method(void (*fn)(uint32_t value));

    nv2a_pb_set_software_method(amped2_d3d_software_method);
}

/*
 * 0x0031EC30: D3D's write-combining flush, before it moves PUT: set PFB
 * 0x100410 bit 16 and wait for the GPU to clear it. On the console that takes
 * microseconds and says nothing about how far the GPU is. Here the walk
 * cleared it only once it had run everything submitted, 14-18% of the main
 * thread in ML1 -- and with fences that always read as done, that wait was
 * all that kept the title from writing over data not drawn yet. Exact
 * fences do that properly, so what is left is the ordering: the commands
 * have to be visible before PUT is. eax ends as the register base; ecx is
 * scratch. AMPED2_D3D_FLUSH_WAIT=1 keeps the wait.
 */
extern void sub_0031EC30_gen(void);

void sub_0031EC30(void)
{
    static int wait = -1;

    if (wait < 0)
        wait = !xbox_Nv2aFenceExact() || getenv("AMPED2_D3D_FLUSH_WAIT") != NULL;
    if (wait) {
        sub_0031EC30_gen();
        return;
    }
    {
        uint32_t full_barrier = 0;
        (void)RECOMP_ATOMIC_ADD32(&full_barrier, 0);
    }
    g_eax = MEM32(MEM32(AMPED2_D3D_DEVICE_PTR) + 0x1C18u);
    g_esp += 4; /* ret */
}

/*
 * 0x0032F339: XInputSetState(HANDLE, PXINPUT_FEEDBACK), stdcall. The game's
 * rumble update (0x000ACA31) calls it every frame. The device pointer it
 * follows (handle + 0xA3) is filled in once the pad is attached; until then it
 * holds XPP's fresh-block fill, 0xCCCCCCCC (the pool allocator at 0x0033195B).
 * Twice the game called it in that window -- after ten minutes of play and
 * once 40 s into a level -- and crashed reading through 0xCCCCCCCC, with the
 * USB DPC faulting on the same half-built structure. Answer
 * ERROR_DEVICE_NOT_CONNECTED for a device pointer that is not an address yet,
 * which the game already handles for an unplugged pad.
 */
/*
 * 0x00040A40 / 0x00040B20: the ground under a point -- the highest, and the
 * nearest to the point's height. Wrapped so that a player-made mountain's
 * jumps answer as well (mountain.c).
 */
extern void sub_00040A40_gen(void);
extern void sub_00040B20_gen(void);
extern void amped2_ground_query(void (*level_query)(void), int nearest);

void sub_00040A40(void)
{
    amped2_ground_query(sub_00040A40_gen, 0);
}

void sub_00040B20(void)
{
    amped2_ground_query(sub_00040B20_gen, 1);
}

/*
 * 0x00040C40: how far a ball gets on its way through the level, its walls and
 * its trees, and what stops it. The rider's body asks this each frame.
 * Wrapped so that what stands on a player-made mountain does too (mountain.c).
 */
extern void sub_00040C40_gen(void);
extern void amped2_sweep_query(void (*level_query)(void));

void sub_00040C40(void)
{
    amped2_sweep_query(sub_00040C40_gen);
}

/*
 * 0x002CDE60: XMV's GetNextFrame(decoder, ?, PXMVSTATUS, ?), stdcall 16.
 * AMPED2_XMV_TRACE=1: the decoder's packet state before the call and the
 * status after, for the first calls and on every change -- why a movie
 * never gets a frame. Fields: +0x1C/+0x20 the packet callbacks (get next,
 * release), +0x24 their context, +0x50 frames left in the packet, +0x60 the
 * current packet, +0x68/+0x74 end flags, +0x6C a packet requested.
 *
 * AMPED2_XMV_STATS=1: once a second, the calls, how many returned each
 * status, how many found a packet request pending, and how far the next
 * frame's time (+0xF8, ms) is behind the movie clock (D3D's vblank count
 * at device + 0x1DD8, less the start at +0xB8, at 60 a second) -- whether
 * a slow movie is waiting for data or for time.
 */
extern void sub_002CDE60_gen(void);

static uint32_t xmv_vblank_count(void);   /* the count XMV sees (0x0031AE50) */

static void xmv_stats(uint32_t dec, uint32_t status, int req_before, double ms)
{
    static int on = -1;
    static unsigned long t0;
    static unsigned calls, st[4], req, why[4], drained;
    static double in_ms[2], max_ms[2], drain_ms, drain_max;
    static long long drain_t0;
    long long now, qf;
    if (on < 0)
        on = getenv("AMPED2_XMV_STATS") != NULL;
    if (!on || !dec)
        return;
    if (!t0)
        t0 = GetTickCount();
    calls++;
    st[status < 3 ? status : 3]++;
    req += req_before != 0;
    in_ms[status == 1] += ms;
    if (ms > max_ms[status == 1])
        max_ms[status == 1] = ms;
    /* Why a call had no frame: 0 the spent packet waits for its audio
     * (+0x68 set, +0x74 clear: a stream packet still pending), 1 a packet
     * read is requested, 2 a frame is decoded but not due, 3 other. */
    if (status == 0)
        why[MEM32(dec + 0x68) && !MEM32(dec + 0x74) ? 0 : MEM32(dec + 0x6C) ? 1 :
            MEM32(dec + 0xF8) != 0xFFFFFFFFu ? 2 : 3]++;
    /* How long each spent packet waited for its audio. */
    QueryPerformanceCounter(&now);
    QueryPerformanceFrequency(&qf);
    if (MEM32(dec + 0x68) && !drain_t0)
        drain_t0 = now;
    else if (!MEM32(dec + 0x68) && drain_t0) {
        double d = (double)(now - drain_t0) * 1000.0 / (double)qf;
        drain_ms += d;
        if (d > drain_max)
            drain_max = d;
        drained++;
        drain_t0 = 0;
    }
    if (GetTickCount() - t0 >= 1000) {
        extern volatile int32_t g_xbox_vblank_count;   /* LONG in the toolkit */
        static uint32_t last_d3d, last_ours;
        uint32_t dev = MEM32(0x0032CEF8u);
        uint32_t d3d = dev ? MEM32(dev + 0x1DD8) : 0, ours = (uint32_t)g_xbox_vblank_count;
        long clock_ms = dev ? (long)((xmv_vblank_count() - MEM32(dec + 0xB8)) * 1000u / 60u) : 0;
        fprintf(stderr, "  [XMV] stats: %u calls, status 0/1/2/other %u/%u/%u/%u,"
                " %u with a packet requested; next frame %u ms, clock %ld ms (%+ld);"
                " in the call %.0f ms without a frame (longest %.1f), %.0f ms with"
                " (longest %.1f); no frame: audio %u read %u early %u other %u;"
                " %u packets waited %.0f ms for audio (longest %.0f); c8 %d ms;"
                " vblanks D3D %u ours %u\n",
                calls, st[0], st[1], st[2], st[3], req, MEM32(dec + 0xF8), clock_ms,
                clock_ms - (long)MEM32(dec + 0xF8), in_ms[0], max_ms[0], in_ms[1], max_ms[1],
                why[0], why[1], why[2], why[3], drained, drain_ms, drain_max,
                (int)MEM32(dec + 0xC8), d3d - last_d3d, ours - last_ours);
        last_d3d = d3d;
        last_ours = ours;
        t0 = GetTickCount();
        calls = req = drained = 0;
        memset(st, 0, sizeof st);
        memset(why, 0, sizeof why);
        in_ms[0] = in_ms[1] = max_ms[0] = max_ms[1] = drain_ms = drain_max = 0;
    }
}

void sub_002CDE60(void)
{
    static int trace = -1;
    static unsigned n;
    static uint32_t last[6];
    uint32_t dec = MEM32(g_esp + 4), pstatus = MEM32(g_esp + 12);
    uint32_t cur[6];
    int k, changed = 0, req_before = dec ? (int)MEM32(dec + 0x6C) : 0;
    long long q0, q1, qf;

    if (trace < 0)
        trace = getenv("AMPED2_XMV_TRACE") != NULL;
    if (trace && dec) {
        cur[0] = MEM32(dec + 0x50); cur[1] = MEM32(dec + 0x60); cur[2] = MEM32(dec + 0x68);
        cur[3] = MEM32(dec + 0x6C); cur[4] = MEM32(dec + 0x74); cur[5] = MEM32(dec + 0x64);
        for (k = 0; k < 6; k++)
            changed |= cur[k] != last[k];
    }
    QueryPerformanceCounter(&q0);
    sub_002CDE60_gen();
    QueryPerformanceCounter(&q1);
    QueryPerformanceFrequency(&qf);
    if (trace && dec && (n < 12 || (changed && n < 400) || n % 120 == 0)) {
        fprintf(stderr, "  [XMV] #%u dec %08X cb %08X/%08X ctx %08X: frames %08X pkt %08X"
                " end %08X/%08X req %08X +64 %08X -> status %u (eax %08X)\n", n, dec,
                MEM32(dec + 0x1C), MEM32(dec + 0x20), MEM32(dec + 0x24), cur[0], cur[1],
                cur[2], cur[4], cur[3], cur[5], pstatus ? MEM32(pstatus) : 0xFFu, g_eax);
        fprintf(stderr, "  [XMV]    vblank %u start %u next-frame %08X e8 %08X 3c %08X"
                " b0/b4 %08X/%08X c8 %08X bc %08X\n",
                MEM32(MEM32(0x0032CEF8u) + 0x1DD8), MEM32(dec + 0xB8), MEM32(dec + 0xF8),
                MEM32(dec + 0xE8), MEM32(dec + 0x3C), MEM32(dec + 0xB0), MEM32(dec + 0xB4),
                MEM32(dec + 0xC8), MEM32(dec + 0xBC));
        if (n < 3) {   /* the per-stream decoders: object, vtable, the two flags */
            uint32_t cnt = MEM32(dec + 0x48), i;
            for (i = 0; i < cnt && i < 8; i++) {
                uint32_t obj = MEM32(MEM32(dec + 0x134) + i * 4);
                fprintf(stderr, "  [XMV]    stream %u: obj %08X vtbl %08X flag138 %08X flag13C %08X"
                        " obj+4..+1C %08X %08X %08X %08X %08X %08X %08X\n", i, obj,
                        obj ? MEM32(obj) : 0, MEM32(MEM32(dec + 0x138) + i * 4),
                        MEM32(MEM32(dec + 0x13C) + i * 4),
                        obj ? MEM32(obj + 4) : 0, obj ? MEM32(obj + 8) : 0,
                        obj ? MEM32(obj + 12) : 0, obj ? MEM32(obj + 16) : 0,
                        obj ? MEM32(obj + 20) : 0, obj ? MEM32(obj + 24) : 0,
                        obj ? MEM32(obj + 28) : 0);
            }
        }
        memcpy(last, cur, sizeof last);
    }
    xmv_stats(dec, pstatus ? MEM32(pstatus) : 3u, req_before,
              (double)(q1 - q0) * 1000.0 / (double)qf);
    {   /* The movie pack (movie_pack.c) follows the frame shown, +0xE4 (ms). */
        extern void movie_pack_frame(uint32_t ms), movie_pack_end(void);
        uint32_t st = pstatus ? MEM32(pstatus) : 0;
        if (dec && st == 1)
            movie_pack_frame(MEM32(dec + 0xE4));
        else if (st == 2)
            movie_pack_end();
    }
    n++;
}

/*
 * 0x00295E64: DirectSound's voice pause worker, thiscall (ecx = voice client,
 * one stack arg: the new state flags; bits 0x40 paused, 0x04 starved, 0x400
 * at +0x12). AMPED2_XMV_TRACE=1 logs every call with the old flags and the
 * caller -- whether a movie's audio stream is ever told to resume.
 */
extern void sub_00295E64_gen(void);

void sub_00295E64(void)
{
    static int trace = -1;
    static unsigned n;
    uint32_t self = g_ecx, flags = MEM32(g_esp + 4), ret = MEM32(g_esp);
    uint32_t old = self ? (MEM32(self + 0x12) & 0xFFFFu) : 0;
    if (trace < 0)
        trace = getenv("AMPED2_XMV_TRACE") != NULL;
    if (trace && n++ < 200)
        fprintf(stderr, "  [DSPAUSE] client %08X flags %04X -> %04X from %08X\n",
                self, old, flags & 0xFFFFu, ret);
    sub_00295E64_gen();
}

/*
 * 0x00295E10: one pass of DirectSound's wait for a voice to finish stopping,
 * thiscall (ecx = voice client), plain ret. sub_00296A78 spins on it while
 * bit 0x8000 of the flags at +0x12 is set. With bits 0x8001 both set, a pass
 * reads KeQuerySystemTime and, once 500 ms (0x4C4B40 in 100 ns units) have
 * passed since the stamp at +0x78/+0x7C, forces the stop through
 * (sub_00295D27, which clears the bit). Otherwise the bit is cleared when the
 * APU's interrupt is serviced.
 *
 * Here the APU's ISR and the DPCs both run on the toolkit's timer thread. So
 * when the wait itself runs inside a DPC (XACT's, 0x00318663), the interrupt
 * that would end it cannot come until the DPC returns, and every such wait
 * runs out the full 500 ms, holding the dispatch lock: the "XACT DPC hitch"
 * (406-500 ms, about 1000 Mcycles, roughly 1 ML1 run in 20, and the spike the
 * playtest of 2026-12-05 saw mid-run). Inside a DPC this takes the timeout's
 * path at once, which is where the wait ended anyway. Outside a DPC the
 * interrupt can come, so the wait runs as written.
 * AMPED2_DSOUND_DPC_WAIT=1 keeps the 500 ms wait in DPCs too.
 */
#ifndef XBOX_THREAD_LOCAL
#ifdef _MSC_VER
#define XBOX_THREAD_LOCAL __declspec(thread)
#else
#define XBOX_THREAD_LOCAL __thread
#endif
#endif
extern void sub_00295E10_gen(void);
extern void sub_00295D27(void);

void sub_00295E10(void)
{
    extern XBOX_THREAD_LOCAL uint32_t g_xbox_current_dpc;
    static int keep_wait = -1;
    static volatile long told;
    uint32_t voice = g_ecx;

    if (keep_wait < 0)
        keep_wait = getenv("AMPED2_DSOUND_DPC_WAIT") != NULL;
    if (keep_wait || !g_xbox_current_dpc || !voice
            || (MEM16(voice + 0x12) & 0x8001u) != 0x8001u) {
        sub_00295E10_gen();
        return;
    }
    if (told < 8) {
        told++;
        fprintf(stderr, "  [DSOUND] voice %08X stop wait inside DPC 0x%08X:"
                " completing it now instead of after 500 ms\n",
                voice, g_xbox_current_dpc);
        fflush(stderr);
    }
    g_esp -= 4; MEM32(g_esp) = 0;       /* sub_00295D27's return address */
    g_ecx = voice;
    sub_00295D27();
    g_esp += 4;                         /* our own ret */
}

extern void sub_0032F339_gen(void);

/* An XInput handle whose device pointer (handle + 0xA3) is an address. */
static int xinput_handle_ok(uint32_t h)
{
    uint32_t dev = h ? MEM32(h + 0xA3) : 0;
    int ok = h && dev >= 0x1000u && (dev < 0x04000000u
                                     || (dev >= 0x80000000u && dev < 0x84000000u));
    if (!ok && h) {
        /* The first time: physical page 0 (XPP's pool, where the handle
         * lives) and XPP's data (its pool counter is 0x0032E2C8) to
         * diag/xinput_page0.bin, and the extent of the 0xCC fill, to tell
         * which write refilled the block. */
        static int dumped;
        if (!dumped++) {
            FILE *f = fopen("diag/xinput_page0.bin", "wb");
            uint32_t a, lo = 0, hi = 0;
            for (a = 0x80000000u; a < 0x80001000u; a += 4) {
                uint32_t v = MEM32(a);
                if (f) fwrite(&v, 4, 1, f);
                if (v == 0xCCCCCCCCu) { if (!lo) lo = a; hi = a + 4; }
            }
            for (a = 0x0032E120u; a < 0x0032E420u; a += 4) {
                uint32_t v = MEM32(a);
                if (f) fwrite(&v, 4, 1, f);
            }
            if (f) fclose(f);
            fprintf(stderr, "  [XINPUT] handle %08X device %08X: XPP pool counter %08X;"
                    " 0xCC dwords in page 0 from %08X to %08X; dumped to"
                    " diag/xinput_page0.bin\n", h, dev, MEM32(0x0032E2C8u), lo, hi);
        }
    }
    return ok;
}

void sub_0032F339(void)
{
    uint32_t h = MEM32(g_esp + 4);
    uint32_t dev = h ? MEM32(h + 0xA3) : 0;
    if (!xinput_handle_ok(h)) {
        static unsigned said;
        if (said++ < 8)
            fprintf(stderr, "  [XINPUT] SetState on handle %08X with device %08X:"
                    " not attached yet, ignored\n", h, dev);
        g_eax = 0x48Fu;                       /* ERROR_DEVICE_NOT_CONNECTED */
        g_esp += 4 + 8;                       /* ret 8 */
        return;
    }
    sub_0032F339_gen();
}

/*
 * 0x0032F2C6: XInputGetState(HANDLE, PXINPUT_STATE), stdcall. Same
 * device pointer, read the same way (test byte [dev+0x28] at raised IRQL),
 * called by the game's pad poll (0x000ABD21). With the SetState guard in
 * place, run l3t0 (2026-10-01) crashed here instead: the block holding the
 * handle (XPP's page-0 device block at 0x80000080) had been filled with
 * 0xCC again mid-level, by what is still unknown. Same answer: not
 * connected.
 */
extern void sub_0032F2C6_gen(void);

void sub_0032F2C6(void)
{
    uint32_t h = MEM32(g_esp + 4);
    if (!xinput_handle_ok(h)) {
        static unsigned said;
        if (said++ < 8)
            fprintf(stderr, "  [XINPUT] GetState on handle %08X with device %08X:"
                    " not attached, ignored\n", h, h ? MEM32(h + 0xA3) : 0);
        g_eax = 0x48Fu;                       /* ERROR_DEVICE_NOT_CONNECTED */
        g_esp += 4 + 8;                       /* ret 8 */
        return;
    }
    sub_0032F2C6_gen();
}

/*
 * 0x0031AE90: D3DDevice_BlockUntilVerticalBlank. It clears the device's
 * vblank KEVENT (device + 0x1DAC) and waits on it; D3D's GPU interrupt
 * handler sets it each vblank. Nothing here raises the NV2A interrupt, so the
 * wait never ended -- and the FMV player (sub_00150FF0, 0x0015154D) calls it
 * every frame when its decoder has nothing ready, which left AMPED2_PLAY_MOVIES
 * on a black screen at the first movie. Wait for the kernel's own 60 Hz
 * vblank tick instead (the one the title's vblank counter follows).
 */
void sub_0031AE90(void)
{
    extern volatile int32_t g_xbox_vblank_count;   /* LONG in the toolkit */
    long v = g_xbox_vblank_count;
    unsigned long t0 = GetTickCount();
    uint32_t dev = MEM32(0x32CEF8);

    if (dev)
        MEM32(dev + 0x1DB0) = 0;           /* the event's SignalState, as it did */
    while (g_xbox_vblank_count == v && GetTickCount() - t0 < 50)
        Sleep(1);
    g_esp += 4; /* ret */
}

/*
 * 0x0031AE50: D3DDevice_GetDisplayFieldStatus(PD3DFIELD_STATUS), stdcall 4.
 * Writes the field (+0: 1 odd, 2 even, 3 progressive, from the device's mode
 * flags at +0x1DCC and its current field at +0x1DE8) and the vblank count
 * (+4). Its one caller is XMV's GetNextFrame (0x002CE181), which shows a
 * frame once that count, at 59.94 a second, passes the frame's time plus an
 * audio offset (decoder + 0xC8).
 *
 * D3D's count (device + 0x1DD8) only moves in its vblank DPC, and only when
 * its parity matches the field our HAL reports from g_xbox_vblank_count. Two
 * ticks before one DPC run (a late timer pass) cost it a count, so it ran at
 * 56-59 a second. That was enough to sink the movies: the picture ran a few
 * percent slow, its packets were freed late, the audio stream (two packets of
 * about 0.28 s) ran dry, and every gap went into the audio offset and delayed
 * the picture further. The intro then fell behind at about 0.6 s a second
 * from 15 s in (AMPED2_XMV_STATS, 2026-11-03), and the long career movies
 * crawled. Report the kernel's own tick instead, the one the movie loop
 * already waits on (0x0031AE90 above). AMPED2_XMV_CLOCK=d3d restores D3D's
 * count.
 */
static uint32_t xmv_vblank_count(void)
{
    extern volatile int32_t g_xbox_vblank_count;   /* LONG in the toolkit */
    static int d3d_clock = -1;

    if (d3d_clock < 0) {
        const char *s = getenv("AMPED2_XMV_CLOCK");
        d3d_clock = s && strcmp(s, "d3d") == 0;
    }
    return d3d_clock ? MEM32(MEM32(0x32CEF8) + 0x1DD8) : (uint32_t)g_xbox_vblank_count;
}

void sub_0031AE50(void)
{
    uint32_t dev = MEM32(0x32CEF8), out = MEM32(g_esp + 4);

    MEM32(out + 4) = xmv_vblank_count();
    if (MEM32(dev + 0x1DCC) & 0x1200000u)       /* interlaced: which field */
        MEM32(out) = MEM32(dev + 0x1DE8) == 0 ? 2u : 1u;
    else
        MEM32(out) = 3;
    g_esp += 4 + 4; /* ret 4 */
}

void sub_0002B6C0(void)
{
    uint32_t obj = g_edi;

    dump_guest_backtrace("out-of-memory handler 0x0002B6C0", 4096);
    alloc_probe_dump(obj);
    if (obj && obj < 0x04000000u) {
        uint32_t i, vt = MEM32(obj);
        fprintf(stderr, "[BT]   heap object 0x%08X:", obj);
        for (i = 0; i < 56; i++)
            fprintf(stderr, "%s%08X", (i % 8) ? " " : "\n[BT]     ", MEM32(obj + i * 4));
        fprintf(stderr, "\n[BT]   its table 0x%08X:", vt);
        if (vt && vt < 0x04000000u)
            for (i = 0; i < 16; i++)
                fprintf(stderr, " %08X", MEM32(vt + i * 4));
        fprintf(stderr, "\n");
    }
    if (obj && obj < 0x04000000u) {
        uint32_t i, vt = MEM32(obj);
        fprintf(stderr, "[BT]   allocator object 0x%08X vtable 0x%08X:", obj, vt);
        for (i = 0; i < 16; i++)
            fprintf(stderr, " %08X", MEM32(obj + i * 4));
        fprintf(stderr, "\n");
    }
    fflush(stderr);
    sub_0002B6C0_gen();
}

/*
 * Report a Lua error object: the top of a lua_State's stack after a failed
 * protected call. Called from the instrumented sub_000F37E0 in lua_probe.c.
 *
 * Layout, as this build of Lua 5.0 uses it: L->top at +8, L->stack at +0x1C;
 * a stack slot is 12 bytes, { int tt; Value value; } with value at +4; a
 * string (tt 4) points at a TString whose characters follow a 16-byte header,
 * length at +12. All reads are guarded; anything unexpected is dumped raw.
 */
void amped2_report_lua_error(uint32_t L, uint32_t status)
{
    uint32_t top, obj, tt, val, i;

    fprintf(stderr, "[LUA] protected call failed: status %u (1 run, 2 file, "
            "3 syntax, 4 memory, 5 error-in-error), L=0x%08X\n", status, L);
    if (!L || L >= 0x04000000u)
        goto out;
    top = MEM32(L + 8);
    if (!top || top >= 0x04000000u || top < 12)
        goto out;
    obj = top - 12;
    tt = MEM32(obj);
    val = MEM32(obj + 4);
    fprintf(stderr, "[LUA]   top-1 tt=%u value=0x%08X\n", tt, val);
    if (val && val < 0x04000000u) {
        uint32_t len = MEM32(val + 12);
        if (tt == 4 && len && len < 2048) {
            fprintf(stderr, "[LUA]   message (%u bytes): ", len);
            for (i = 0; i < len; i++) {
                uint8_t ch = MEM8(val + 16 + i);
                fputc((ch >= 32 && ch < 127) || ch == '\n' ? ch : '?', stderr);
            }
            fputc('\n', stderr);
        } else {
            fprintf(stderr, "[LUA]   raw at value:");
            for (i = 0; i < 64; i++) {
                uint8_t ch = MEM8(val + i);
                fputc(ch >= 32 && ch < 127 ? ch : '.', stderr);
            }
            fputc('\n', stderr);
        }
    }
    dump_guest_backtrace("failed Lua call", 2048);
out:
    fflush(stderr);
}

/* Called at entry of the instrumented luaD_throw (lua_probe.c). Logs the error
 * object as it stands when the error is raised, which says whether a nil
 * message after the protected call was thrown that way or lost on the way
 * back through setjmp/longjmp, and who raised it. Rate-limited: a title
 * can use errors for control flow. */
void amped2_report_lua_throw(uint32_t L, uint32_t errcode)
{
    static int reported;
    uint32_t top, tt = 0xFFFFFFFFu, val = 0;

    if (reported++ >= 8)
        return;
    top = (L && L < 0x04000000u) ? MEM32(L + 8) : 0;
    if (top >= 12 && top < 0x04000000u) {
        tt = MEM32(top - 12);
        val = MEM32(top - 8);
    }
    fprintf(stderr, "[LUA] throw #%d: errcode %u, L=0x%08X, handler=0x%08X, "
            "top-1 tt=%u value=0x%08X\n", reported, errcode, L,
            L ? MEM32(L + 0x54) : 0, tt, val);
    if (tt == 4 && val && val < 0x04000000u) {
        uint32_t len = MEM32(val + 12), i;
        if (len && len < 2048) {
            fprintf(stderr, "[LUA]   message: ");
            for (i = 0; i < len; i++) {
                uint8_t ch = MEM8(val + 16 + i);
                fputc((ch >= 32 && ch < 127) || ch == '\n' ? ch : '?', stderr);
            }
            fputc('\n', stderr);
        }
    }
    dump_guest_backtrace("luaD_throw", 1024);
}

/* ── Native CRT replacements ───────────────────────────────── */

/*
 * memmove @ 0x00259000 (LIBCMT, named by Ghidra FidDb; 142 callers).
 *
 * The lifted body is unusable: MSVC's memmove dispatches its unaligned heads
 * and tails through jump tables at 0x00259060 and 0x0025915C, and the arms
 * those tables point at (0x002592A4 onwards) sit past the function's recorded
 * end at 0x002592A2, where the disassembler decoded the tables as
 * instructions. Every copy that reaches an arm ends in an unresolved indirect
 * jump -- the first boot logged "[ICALL] Failed to resolve VA 0x002592A4" --
 * and the bytes that arm should have copied are silently skipped.
 *
 * It is a pure function of its arguments, so the host memmove is an exact
 * replacement. cdecl: void *memmove(void *dst, const void *src, size_t n),
 * caller cleans the arguments; on entry [esp] is the return address the
 * lifted call pushed, which `ret` pops.
 *
 * Skipped in codegen by tools\regen.ps1's --exclude-manual, which reads the
 * definition from this file.
 */
void sub_00259000(void)
{
    uint32_t dst = MEM32(g_esp + 4);
    uint32_t src = MEM32(g_esp + 8);
    uint32_t n   = MEM32(g_esp + 12);

    memmove((void *)XBOX_PTR(dst), (const void *)XBOX_PTR(src), n);
    g_eax = dst;
    g_esp += 4; /* ret */
}

/* ── Manual function overrides ─────────────────────────────── */

/*
 * Return a function pointer to override the given Xbox VA, or NULL
 * to fall through to the auto-generated dispatch table.
 *
 * This is called on every indirect call (RECOMP_ICALL) and every
 * direct call through the dispatch table, so keep it fast. A chain
 * of if-statements on uint32_t compiles to a simple comparison
 * sequence; for large override tables, consider a sorted array
 * with binary search.
 *
 * Examples of common override patterns:
 *
 *   // Trace wrapper: log entry/exit around the generated function
 *   extern void sub_00012345(void);
 *   static void traced_sub_00012345(void) {
 *       fprintf(stderr, "[TRACE] sub_00012345 entered, eax=0x%08X\n", g_eax);
 *       sub_00012345();
 *       fprintf(stderr, "[TRACE] sub_00012345 returned, eax=0x%08X\n", g_eax);
 *   }
 *
 *   // Stub: skip a function entirely (return 0 in eax)
 *   static void stub_00067890(void) {
 *       g_eax = 0;
 *   }
 *
 *   // Fix: replace a broken lifted function with correct C
 *   static void fixed_sub_000ABCDE(void) {
 *       // Read arguments from stack/registers per calling convention
 *       uint32_t arg1 = g_ecx;
 *       uint32_t arg2 = MEM32(g_esp + 4);
 *       // ... correct implementation ...
 *       g_eax = result;
 *   }
 */
/* ── Menu mod: a "QuitGame" shell command ──────────────────────────────
 *
 * The GUI's actions call native commands by name (PushMenu, PopMenu,
 * PlayMenuItemSelectSound ...). 0x00218140 registers them, thiscall on the
 * shell object, one name at a time into the registry at [this+4]:
 *     key = String(name)               sub_000122B0  eax = C string, push &key
 *     Register(registry, &key), ecx=fn sub_00205370  (ebx = the shell, non-zero)
 *     ~key                             sub_0001A490  ecx = &key
 * A command is thiscall with one stack argument and returns al = 0 (`ret 4`).
 *
 * The wrapper registers one more, QuitGame, after the title's own. Its name
 * lives in the unused tail of the XBE header page (headers end at
 * 0x00010B60, .text starts at 0x00011000). Its "code address" is a value
 * no guest code or data uses, above 0xFE000000: the indirect-call guard
 * (RECOMP_ICALL_IS_CODE) passes that range, and recomp_lookup_manual below
 * answers it before anything else. One in the header page was refused as
 * "not code". The menu mod (tools/mods/menus.py) gives the main menu a QUIT
 * item that calls it.
 */
#define AMPED2_QUIT_NAME_VA 0x00010F00u
#define AMPED2_QUIT_FN_VA   0xFEFFFF00u

extern void sub_000122B0(void);
extern void sub_00205370(void);
extern void sub_0001A490(void);
extern void sub_00218140_gen(void);

/* The command: close the window, which is how the game quits (the title
 * saves as it goes). */
static void amped2_cmd_quit(void)
{
    extern void xbox_RequestQuit(void);     /* toolkit fb_present.c */
    fprintf(stderr, "  [MOD] QuitGame from the menu\n");
    fflush(stderr);
    xbox_RequestQuit();
    SET_LO8(g_eax, 0);
    g_esp += 8;                             /* ret 4 */
}

static void amped2_register_command(uint32_t self, const char *name, uint32_t fn_va,
                                    uint32_t name_va)
{
    uint32_t key, saved_ebx = g_ebx, saved_ecx = g_ecx;
    size_t i;

    for (i = 0; name[i]; i++)
        MEM8(name_va + i) = (uint8_t)name[i];
    MEM8(name_va + i) = 0;

    g_esp -= 16;                            /* the key, on the guest stack */
    key = g_esp;
    MEM32(key) = 0;

    g_esp -= 4; MEM32(g_esp) = key;         /* String(name) -> key */
    g_esp -= 4; MEM32(g_esp) = 0;
    g_eax = name_va;
    sub_000122B0();

    /* Register(registry, &key). ebx is the shell object here, as in the
     * title (`ebx = edi` before its registrations): sub_00205370 builds the
     * functor from ecx only when ebx is non-zero, and with ebx = 0 it
     * stored a null function, so QuitGame() was never found. */
    g_ebx = self;
    g_esp -= 4; MEM32(g_esp) = key;         /* pushed first, as the title does */
    g_esp -= 4; MEM32(g_esp) = MEM32(self + 4);
    g_esp -= 4; MEM32(g_esp) = 0;
    g_ecx = fn_va;
    sub_00205370();

    g_ecx = key;                            /* ~key */
    g_esp -= 4; MEM32(g_esp) = 0;
    sub_0001A490();

    g_esp += 16;
    g_ebx = saved_ebx;
    g_ecx = saved_ecx;
}

/* ── Developer challenges: StartDevChallenge(n) ─────────────────────── */
#define AMPED2_DEVCHAL_NAME_VA 0x00010F10u
#define AMPED2_DEVCHAL_FN_VA   0xFEFFFF10u

static const char *amped2_gstr(uint32_t va)
{
    if (va < 0x10000u || va >= 0x08000000u)
        return "(null)";
    return (const char *)XBOX_PTR(va);
}

static int amped2_ieq(const char *a, const char *b)
{
    for (; *a && *b; a++, b++) {
        char x = *a, y = *b;
        if (x >= 'A' && x <= 'Z') x += 32;
        if (y >= 'A' && y <= 'Z') y += 32;
        if (x != y) return 0;
    }
    return *a == *b;
}

/* A C string into the header-page scratch at va (64 bytes each). */
static void amped2_put_cstr(uint32_t va, const char *s)
{
    size_t i;
    for (i = 0; s[i] && i < 63; i++)
        MEM8(va + i) = (uint8_t)s[i];
    MEM8(va + i) = 0;
}

/* Call a guest function from C: dummy return address, as the generated
 * bodies pop it themselves. Callers push stack arguments first. */
#define AMPED2_GCALL(fn) do { g_esp -= 4; MEM32(g_esp) = 0; fn(); } while (0)

extern void sub_00013800(void), sub_00020C30(void), sub_000200B0(void);
extern void sub_0010BCB0(void), sub_0010DA50(void), sub_000A2590(void);
extern void sub_00102360(void), sub_001022A0(void), sub_0010FED0(void), sub_0010FEA0(void);
extern void sub_0010ED60(void);
extern void sub_002194B0(void), sub_00018B40(void);

/* The challenge StartDevChallenge set up: its level and drop point ID. The
 * next drop-point screen starts it (amped2_droppoint_push). */
static char g_devchal_level[8], g_devchal_drop[24], g_devchal_playing[24];
static int g_devchal_pending;
/* The run in progress: its drop point (guest; valid while the level is
 * loaded), whether its win was counted, and whether the shell, when it
 * starts after the level, opens the DEVELOPER CHALLENGES list. */
static uint32_t g_devchal_dp;
/* The run's challenge object (amped2_challenges_load) and its state then. */
static uint32_t g_devchal_chal, g_devchal_state0;
static int g_devchal_counted, g_devchal_return;
/* Stat points earned (one per three challenges won) and not yet handed to
 * the game's own skill-point check. */
static int g_devchal_award;

/* ── Developer challenges: results, in devchallenges.json beside amped2.ini
 *
 *     { "won": ["dev1", "dev3"], "points": 0 }
 *
 * "won" holds each challenge won (its pack ID, the drop point's ID in lower
 * case), once however often it is won; "points" the stat points already
 * given, one per three wins. Not the career save: the career only changes
 * by the stat point, spent the game's own way. */
#define AMPED2_DEVCHAL_MAX 64
static char g_devchal_won[AMPED2_DEVCHAL_MAX][24];
static int g_devchal_nwon, g_devchal_points, g_devchal_loaded;

extern int amped2_side_file(const char *name, char *path, size_t size);

static void amped2_devchal_load(void)
{
    char path[512], buf[8192], *p, *end;
    FILE *f;
    size_t len;
    if (g_devchal_loaded)
        return;
    g_devchal_loaded = 1;
    if (!amped2_side_file("devchallenges.json", path, sizeof path) || !(f = fopen(path, "rb")))
        return;
    len = fread(buf, 1, sizeof buf - 1, f);
    fclose(f);
    buf[len] = 0;
    p = strstr(buf, "\"won\"");
    p = p ? strchr(p, '[') : NULL;
    end = p ? strchr(p, ']') : NULL;
    while (p && end && g_devchal_nwon < AMPED2_DEVCHAL_MAX) {
        char *q = strchr(p + 1, '"'), *r;
        if (!q || q > end) break;
        r = strchr(q + 1, '"');
        if (!r || r > end) break;
        if (r - q - 1 > 0 && r - q - 1 < 24) {
            memcpy(g_devchal_won[g_devchal_nwon], q + 1, (size_t)(r - q - 1));
            g_devchal_won[g_devchal_nwon][r - q - 1] = 0;
            g_devchal_nwon++;
        }
        p = r;
    }
    p = strstr(buf, "\"points\"");
    p = p ? strchr(p, ':') : NULL;
    g_devchal_points = p ? atoi(p + 1) : 0;
    fprintf(stderr, "  [DEVCHAL] %s: %d won, %d point(s) given\n", path, g_devchal_nwon,
            g_devchal_points);
}

static void amped2_devchal_save(void)
{
    char path[512], tmp[520];
    FILE *f;
    int i;
    if (!amped2_side_file("devchallenges.json", path, sizeof path))
        return;
    snprintf(tmp, sizeof tmp, "%s.tmp", path);
    if (!(f = fopen(tmp, "wb")))
        return;
    fprintf(f, "{\n  \"won\": [");
    for (i = 0; i < g_devchal_nwon; i++)
        fprintf(f, "%s\"%s\"", i ? ", " : "", g_devchal_won[i]);
    fprintf(f, "],\n  \"points\": %d\n}\n", g_devchal_points);
    fclose(f);
    remove(path);
    rename(tmp, path);
}

static void amped2_devchal_card_note(void);
static int g_devchal_point_now;             /* this run's win earned a stat point */

/* A win of the run in progress: count the challenge (once) and work out
 * whether a stat point is due. */
static void amped2_devchal_list_retarget(const char *id);
static void amped2_devchal_win(void)
{
    char id[24];
    int i, due, fresh = 0;
    amped2_devchal_load();
    for (i = 0; g_devchal_playing[i] && i < 23; i++)
        id[i] = (char)(g_devchal_playing[i] >= 'A' && g_devchal_playing[i] <= 'Z'
                       ? g_devchal_playing[i] + 32 : g_devchal_playing[i]);
    id[i] = 0;
    for (i = 0; i < g_devchal_nwon; i++)
        if (!strcmp(g_devchal_won[i], id))
            break;
    if (i == g_devchal_nwon && g_devchal_nwon < AMPED2_DEVCHAL_MAX) {
        snprintf(g_devchal_won[g_devchal_nwon++], 24, "%s", id);
        amped2_devchal_save();
        fresh = 1;
        amped2_devchal_list_retarget(id);
    }
    due = g_devchal_nwon / 3 - g_devchal_points;
    g_devchal_award = due > 0 ? due : 0;
    fprintf(stderr, "  [DEVCHAL] won %s: %d challenge(s) won, %d point(s) given, %d due\n",
            id, g_devchal_nwon, g_devchal_points, g_devchal_award);
    fflush(stderr);
    g_devchal_point_now = fresh && g_devchal_nwon % 3 == 0;
    amped2_devchal_card_note();
}

/* The i-th argument of a GUI command call as text ("" if none). Arguments
 * are 12-byte values at [args+0x84], [args+0x88] of them; a quoted one keeps
 * its text as a String (char *) at +8. */
static const char *amped2_cmd_arg(uint32_t args, uint32_t i)
{
    if (i >= MEM32(args + 0x88))
        return "";
    return amped2_gstr(MEM32(MEM32(args + 0x84) + 12 * i + 8));
}

/* What SelectLevel() does for a level's entry (sub_001E0F50), without the
 * entry's locked check: the session's level file and path, as the Level
 * Select entries hold them ("LX2.LVL", "D:\LEVELS\LX2\"). LaunchGame()
 * then loads it. */
static void amped2_session_level(const char *level)
{
    uint32_t sb = g_ebx, ss = g_esi, sd = g_edi, sp = g_ebp, key;
    char buf[64];

    snprintf(buf, sizeof buf, "%s.LVL", level);
    amped2_put_cstr(0x00010F40u, buf);
    snprintf(buf, sizeof buf, "D:\\LEVELS\\%s\\", level);
    amped2_put_cstr(0x00010F80u, buf);
    g_esp -= 16;
    key = g_esp;
    MEM32(key) = 0;
    MEM32(key + 4) = 0;
    g_esp -= 4; MEM32(g_esp) = key;         /* String("LX2.LVL") */
    g_eax = 0x00010F40u;
    AMPED2_GCALL(sub_000122B0);
    g_esp -= 4; MEM32(g_esp) = key + 4;     /* String("D:\LEVELS\LX2\") */
    g_eax = 0x00010F80u;
    AMPED2_GCALL(sub_000122B0);
    g_esp -= 4; MEM32(g_esp) = key;         /* session.SetLevelFile(file) */
    g_ecx = 0x003AD748u;
    AMPED2_GCALL(sub_00020C30);
    g_eax = key + 4;                        /* session.LevelPath = path */
    g_ebx = 0x003AD758u;
    AMPED2_GCALL(sub_00013800);
    g_ecx = 0x003AD748u;                    /* session -> SessionDetails */
    AMPED2_GCALL(sub_000200B0);
    MEM32(MEM32(0x003ACD14u) + 0x94) = 0xFFFFFFFFu;
    {
        uint32_t obj = MEM32(0x003AD0DCu), va = MEM32(MEM32(obj) + 0x58);
        recomp_func_t fn = recomp_lookup_manual(va);
        if (!fn) fn = recomp_lookup(va);
        g_ecx = obj;
        if (fn) AMPED2_GCALL(fn);
    }
    g_ecx = key;
    AMPED2_GCALL(sub_0001A490);
    g_ecx = key + 4;
    AMPED2_GCALL(sub_0001A490);
    g_esp += 16;
    g_ebx = sb; g_esi = ss; g_edi = sd; g_ebp = sp;
}

static void amped2_cmd_devchal(void)
{
    uint32_t args = MEM32(g_esp + 4);
    const char *level = amped2_cmd_arg(args, 0), *drop = amped2_cmd_arg(args, 1);
    size_t i;

    if (!level[0] || strlen(level) > 4 || !drop[0] || strlen(drop) >= sizeof g_devchal_drop) {
        fprintf(stderr, "  [DEVCHAL] StartDevChallenge(\"%s\", \"%s\"): bad arguments\n", level, drop);
        fflush(stderr);
        SET_LO8(g_eax, 0);
        g_esp += 8;
        return;
    }
    for (i = 0; level[i]; i++)
        g_devchal_level[i] = (char)(level[i] >= 'a' && level[i] <= 'z' ? level[i] - 32 : level[i]);
    g_devchal_level[i] = 0;
    snprintf(g_devchal_drop, sizeof g_devchal_drop, "%s", drop);
    g_devchal_pending = 1;

    amped2_session_level(g_devchal_level);
    fprintf(stderr, "  [DEVCHAL] StartDevChallenge: level %s ('%s', '%s'), drop point %s\n",
            g_devchal_level, amped2_gstr(MEM32(0x003AD754u)), amped2_gstr(MEM32(0x003AD758u)),
            g_devchal_drop);
    fflush(stderr);
    SET_LO8(g_eax, 0);
    g_esp += 8;                             /* ret 4 */
}

/* ── Player-made mountains: CUSTOM CREATED RUNS ───────────────────────
 *
 * RIDE! in Career and in Free Ride pushes "LevelSelect". With mountains
 * installed (mountain.c) amped2_pushmenu shows the choice first: ORIGINAL
 * RUNS, which pushes "OriginalRuns" and gets the Level Select asked for, or
 * CUSTOM CREATED RUNS, the list. Both screens are written by
 * tools/mods/mountain.py into Xbox Live screens nothing reaches. An item of
 * the list calls StartMountain("<id>") and then LaunchGame(), as the
 * developer challenges do. */
#define AMPED2_MTN_NAME_VA 0x00010F28u
#define AMPED2_MTN_FN_VA   0xFEFFFF20u
#define AMPED2_MTN_CHOICE  "XBox_Live_PlayerStatus"
#define AMPED2_MTN_LIST    "XBox_Live_FriendStatus"
extern int amped2_mountain_count(void), amped2_mountain_on(void);
extern void amped2_mountain_tilt(uint32_t obj);
extern int amped2_mountain_lit(uint32_t obj, uint32_t out);
enum { MTN_PROGRESS, MTN_STARTS };   /* as in src/mountain.c */
extern int amped2_mountain_script(int what, uint32_t *va, uint32_t *size);
extern int amped2_mountain_kept(uint32_t text, uint32_t size, uint32_t *va, uint32_t *n);
extern void amped2_mountain_tick(void);
extern int amped2_mountain_paid(int add);
extern const char *amped2_mountain_start(const char *id), *amped2_mountain_name(void);
extern int amped2_mountain_career(const char *name, const char *career, int writes, char *out, size_t size);
static int g_mtn_ridden;                    /* the shell comes back from a custom run */

static void amped2_cmd_mountain(void)
{
    const char *id = amped2_cmd_arg(MEM32(g_esp + 4), 0), *level = amped2_mountain_start(id);
    if (level) {
        amped2_session_level(level);
        g_mtn_ridden = 1;
    } else {
        fprintf(stderr, "  [MOUNTAIN] StartMountain(\"%s\"): no such mountain\n", id);
    }
    fflush(stderr);
    SET_LO8(g_eax, 0);
    g_esp += 8;                             /* ret 4 */
}

/* The career's folder under U:\ ("6C9499FAA26E"): the session's career, a
 * String at [0x003AD768] + 0x10 (sub_00049970 makes the names of the
 * career's Progress files from it). Its 12 characters, or "". */
static const char *amped2_career_folder(void)
{
    static char id[16];
    uint32_t o = MEM32(0x003AD768u), i, k;
    const char *t = o >= 0x10000u && o < 0x08000000u ? amped2_gstr(MEM32(o + 0x10)) : "";
    for (i = 0; t[i] && i < 200; i++) {
        for (k = 0; k < 12 && ((t[i + k] >= '0' && t[i + k] <= '9') || ((t[i + k] | 32) >= 'a' && (t[i + k] | 32) <= 'f')); k++)
            ;
        if (k == 12) {
            memcpy(id, t + i, 12);
            id[12] = 0;
            return id;
        }
    }
    return "";
}

/* 0x00253D2B: CreateFileA (stdcall, 7 arguments: the path first, the access
 * second, the disposition fifth). During a custom run the career's files are
 * opened in the copy mountain.c keeps. */
extern void sub_00253D2B_gen(void);
void sub_00253D2B(void)
{
    uint32_t esp = g_esp, name = MEM32(esp + 4), i;
    char to[64];
    if (amped2_mountain_on() && name
        && amped2_mountain_career(amped2_gstr(name), amped2_career_folder(),
                                  MEM32(esp + 0x14) == 2 || MEM32(esp + 0x14) == 1, to, sizeof to)) {
        g_esp -= 0x60;                      /* the path, then the call again */
        name = g_esp + 0x20;
        for (i = 0; i <= strlen(to); i++)
            MEM8(name + i) = (uint8_t)to[i];
        for (i = 0; i < 8; i++)
            MEM32(g_esp + 4 * i) = MEM32(esp + 4 * i);
        MEM32(g_esp + 4) = name;
        sub_00253D2B_gen();
        g_esp = esp + 0x20;                 /* ret 0x1C */
        return;
    }
    sub_00253D2B_gen();
}

/* Has the run in progress been won? Its challenge's progress record
 * (challenge +0x38) state +4 turns 2 (Complete) or 3 (Improve, the
 * challenge's StateOnComplete). Checked every frame of the end-of-run update
 * and once more on the way out. A drop point's +0x10 is the drop point's
 * own record, not the challenge's. */
static void amped2_devchal_poll(void)
{
    static int fake = -1;
    uint32_t rec, st;
    if (g_devchal_chal && getenv("AMPED2_DEVCHAL_TRACE")) {
        uint32_t r = MEM32(g_devchal_chal + 0x38), ps = MEM32(g_devchal_chal + 0x24);
        uint32_t pr = ps && MEM32(ps) ? MEM32(MEM32(ps) + 0x18) : 0;
        static uint32_t lastlog = 0xFFFFFFFFu;
        uint32_t now = (r ? MEM32(r + 4) : 0xFF) << 8 | (pr ? MEM32(pr + 4) : 0xFF);
        if (now != lastlog) {
            fprintf(stderr, "  [DEVCHAL] poll: challenge %d part %d active %u counted %d\n",
                    r ? (int)MEM32(r + 4) : -1, pr ? (int)MEM32(pr + 4) : -1,
                    MEM8(g_devchal_chal + 0x4C), g_devchal_counted);
            fflush(stderr);
            lastlog = now;
        }
    }
    if (!g_devchal_chal || g_devchal_counted)
        return;
    if (fake < 0)
        fake = getenv("AMPED2_DEVCHAL_FAKEWIN") != NULL;   /* tests only */
    rec = MEM32(g_devchal_chal + 0x38);
    st = rec ? MEM32(rec + 4) : 0;
    {
        /* Its part (loaded as Available too) completes with the run. */
        uint32_t ps = MEM32(g_devchal_chal + 0x24), pr = ps && MEM32(ps) ? MEM32(MEM32(ps) + 0x18) : 0;
        uint32_t pst = pr ? MEM32(pr + 4) : 0;
        if (pst == 2 || pst == 3)
            st = pst;
    }
    if (((st == 2 || st == 3) && st != g_devchal_state0) || fake) {   /* loaded as 1 */
        g_devchal_counted = 1;
        amped2_devchal_win();
    }
}

/* The level's drop points: [[[0x003ACDC8]+0x24]+0x58], +8 array, +0xC
 * count, +0 the current one. The one whose ID (+0x4C) is `id`, or 0. */
static uint32_t amped2_find_drop(const char *id)
{
    uint32_t mgr = MEM32(MEM32(MEM32(0x003ACDC8u) + 0x24) + 0x58), i, n;
    n = mgr ? MEM32(mgr + 0xC) : 0;
    for (i = 0; i < n; i++) {
        uint32_t d = MEM32(MEM32(mgr + 8) + 4 * i);
        if (d && amped2_ieq(amped2_gstr(MEM32(d + 0x4C)), id))
            return d;
    }
    return 0;
}

/* The level's drop-point screen (Game.rui DropPoint, object 0x003CDF90,
 * vtable 0x003573D8) builds its menu when pushed, slot 6 sub_0010BCB0
 * (thiscall, `ret 4`). With a developer challenge pending, its drop point
 * goes into this one menu as any other (its IsDebugOnly flag, byte +0xA,
 * is cleared while the menu is built), selected beforehand as the current
 * drop point (sub_000A2590), and is chosen at once as ChooseDropPoint()
 * (sub_0010DA50) does for the selected item: the run then starts as from
 * the menu. Lending another item the drop point instead put the player at
 * the right place but started no challenge (no pro, no markers) when the
 * challenge was not "New". */
/* A level's challenge by ID: an object whose +0x1C is its ID (a String's
 * char *) and whose progress record (+0x38) points back at it (+0), as the
 * challenge loader (sub_0005C450, 0x0005D89C) links them. Found by a scan of
 * the guest heap, once per level; 0 if none. The whole mapped guest memory:
 * this build maps more than the Xbox's 64 MB (toolkit g_xbox_map_size), and
 * in the user's BR2 runs the challenges lay above 0x04000000, so a scan that
 * stopped there found nothing and the challenge stayed switched off. */
extern size_t g_xbox_map_size, g_xbox_total_ram;    /* toolkit memory layout */
static uint32_t amped2_find_challenge(const char *id)
{
    const uint32_t lo = 0x00400000u;
    const uint32_t hi = (uint32_t)(g_xbox_map_size ? g_xbox_map_size : g_xbox_total_ram);
    size_t n = strlen(id);
    uint32_t a, b;
    int copies = 0, refs = 0;
    /* Every byte: a String's text need not be 4-byte aligned. */
    for (a = lo; a + n + 1 < hi; a++) {
        if (MEM8(a) != (uint8_t)id[0] || memcmp((const void *)XBOX_PTR(a), id, n + 1))
            continue;
        copies++;
        for (b = lo; b + 0x40 < hi; b += 4) {
            uint32_t obj, rec;
            if (MEM32(b) != a)
                continue;
            refs++;
            obj = b - 0x1C;
            rec = MEM32(obj + 0x38);
            if (rec >= lo && rec < hi && MEM32(rec) == obj)
                return obj;
        }
    }
    fprintf(stderr, "  [DEVCHAL] %s not found: %d copies of the ID, %d references, scanned %08X-%08X\n",
            id, copies, refs, lo, hi);
    return 0;
}

/* In-memory progress entries for the developer challenges. The loader
 * sub_0005C450 runs the level's <L>_Challenges.lua (sub_00022CB0 at
 * 0x0005C571), then the career's <L>_Progress.lua (0x0005CFAB) into a table,
 * and looks up each challenge's entry by ID (sub_000EAE50 at 0x0005D6F8). A
 * challenge the career does not list (a developer challenge added after the
 * career was saved) is read through the previous entry's leftovers: it
 * loads, is left out or crashes (0x0005D786, its "Parts"). Both files reach
 * Lua through luaL_loadbuffer, whose reader getS (0x000F3640, cdecl
 * (L, ud, size *); ud = {text, size}, handed out once) is called through a
 * pointer from luaZ_fill. While the challenges load, this wrapper notes the
 * IDs DevChal<n> the level's challenges file names, and gives a progress
 * file (text starting "Progress") a second piece of text after its own: for
 * each of those IDs it has no entry for, the default entry the loader makes
 * without a progress file (Available, on complete Improve, one Available
 * part). Only the Lua text in memory changes, after the file was read (and
 * any signature check of the bytes); the career's files are not written,
 * and the game saves the entries itself, signed, as for any challenge.
 * The text goes into the header-page scratch at 0x00010C00 (the XBE
 * headers end at 0x00010B60; 0x00010E00 holds the card's Strings below, the
 * strings at 0x00010F00). */
#define AMPED2_PROGRESS_ADD_VA  0x00010C00u
#define AMPED2_PROGRESS_ADD_MAX 0x200u
extern void sub_000F3640(void);
static int g_devchal_loading;               /* inside amped2_challenges_load */
static char g_devchal_ids[16][16];          /* the level's DevChal<n> IDs */
static int g_devchal_nids;
static uint32_t g_progress_ud, g_progress_added;

static const char *amped2_gmemmem(uint32_t p, uint32_t n, const char *s, uint32_t *at)
{
    uint32_t k = (uint32_t)strlen(s), i;
    for (i = 0; i + k <= n; i++)
        if (!memcmp((const void *)XBOX_PTR(p + i), s, k)) {
            *at = p + i;
            return s;
        }
    return NULL;
}

static void amped2_lua_getS(void)
{
    uint32_t ud = MEM32(g_esp + 8), sizep = MEM32(g_esp + 0xC);
    uint32_t text = ud ? MEM32(ud) : 0, size = ud ? MEM32(ud + 4) : 0;
    /* A custom run: the mountain's own start points and progress stand in for
     * the level's. The starts come from Levels.res, which is open since the
     * game began; the progress is text once the game has written it, and
     * before that the disc's compiled one, and is checked before it gets
     * here, so the file has to stay as it is. */
    uint32_t own, own_size;
    /* The career's files, with what the rider got on custom runs. */
    if (text && size && amped2_mountain_kept(text, size, &own, &own_size)) {
        MEM32(ud) = own;
        MEM32(ud + 4) = own_size;
        sub_000F3640();
        return;
    }
    if (text && size && amped2_mountain_on()) {
        uint32_t unused;
        int what = amped2_gmemmem(text, size, "DropLocX", &unused) ? MTN_STARTS
                 : amped2_gmemmem(text, size, "StateOnComplete", &unused)
                   && !amped2_gmemmem(text, size, "ChallengeInfo", &unused) ? MTN_PROGRESS : -1;
        if (what >= 0 && amped2_mountain_script(what, &own, &own_size)) {
            static const char *const name[] = { "progress", "start points" };
            MEM32(ud) = own;
            MEM32(ud + 4) = own_size;
            fprintf(stderr, "  [MOUNTAIN] its own %s\n", name[what]);
            fflush(stderr);
            sub_000F3640();
            return;
        }
    }
    if (g_devchal_loading && text && size) {
        uint32_t i = 0, at;
        while (i < size && (MEM8(text + i) == ' ' || MEM8(text + i) == '\t'
                            || MEM8(text + i) == '\r' || MEM8(text + i) == '\n'))
            i++;
        if (size - i >= 8 && !memcmp((const void *)XBOX_PTR(text + i), "Progress", 8)) {
            g_progress_ud = ud;             /* the career's progress: add after it */
            g_progress_added = 0;
        } else {                            /* the challenges file: its DevChal IDs */
            uint32_t p = text, n = size;
            while (g_devchal_nids < 16 && amped2_gmemmem(p, n, "\"DevChal", &at)) {
                char id[16];
                int k = 0, j;
                at++;
                while (k < 15 && at + k < text + size && MEM8(at + k) != '"') {
                    id[k] = (char)MEM8(at + k);
                    k++;
                }
                id[k] = 0;
                for (j = 0; j < g_devchal_nids && strcmp(g_devchal_ids[j], id); j++)
                    ;
                if (j == g_devchal_nids && k > 7)
                    strcpy(g_devchal_ids[g_devchal_nids++], id);
                n -= at + k - p;
                p = at + k;
            }
        }
    }
    sub_000F3640();
    if (g_eax == 0 && ud && ud == g_progress_ud && !g_progress_added) {
        char buf[AMPED2_PROGRESS_ADD_MAX];
        int len = snprintf(buf, sizeof buf,
            "\nlocal function DevChalEntry(id) if Progress and Progress[id] == nil then"
            " Progress[id] = {State = \"Available\", StateOnComplete = \"Improve\","
            " Parts = {{State = \"Available\", StateOnComplete = \"Improve\"}}} end end\n");
        int i;
        g_progress_added = 1;
        for (i = 0; i < g_devchal_nids && len > 0 && len + 40 < (int)sizeof buf; i++)
            len += snprintf(buf + len, sizeof buf - len, "DevChalEntry(\"%s\")\n", g_devchal_ids[i]);
        if (g_devchal_nids && len > 0) {
            for (i = 0; i < len; i++)
                MEM8(AMPED2_PROGRESS_ADD_VA + i) = (uint8_t)buf[i];
            MEM32(sizep) = (uint32_t)len;
            g_eax = AMPED2_PROGRESS_ADD_VA;
            fprintf(stderr, "  [DEVCHAL] progress: entries for %d developer challenge(s) if missing\n",
                    g_devchal_nids);
            fflush(stderr);
        }
    }
}

/* The intro and end card of a developer challenge (user, 2026-11-11): the
 * PreRun card is a record of Strings, filled natively by sub_0004C6F0 (Pro
 * card) and sub_0004CF30 (photo shoot) into [screen +0x184] + 0x94, from
 * Base.rui string keys, each looked up through sub_000B1E20 (hand copy in
 * lua_probe.c, config/manual_functions.json: its callers are direct calls).
 * The card's fields: +0x00 title, +0x20 the player's name, +0x24 / +0x2C
 * the two labels, +0x28 / +0x30 the two boxes (Pro: "Ride with <pro>." and
 * "Try to beat the pro's run.", photo: the director and the score),
 * +0x38 the player's status, +0x40 the challenge ID (the picture is the
 * texture named by the string <L>_<ID>), +0x48 the kind (0xF Pro, 5 photo).
 * The boxes, labels and ID are filled only by a loop over the level's
 * ProChal<n> / Sequence<n> challenges, so a developer challenge's card kept
 * stale text (user's test, 2026-11-12: "Sponsor:", "Likes:", "Big Air").
 * While a developer challenge runs, the probe hands the lookup the title
 * DEV CHALLENGE / DEV PHOTOSHOOT, and at the card's last lookup before that
 * loop (the player's status: return address 0x0004CBCB Pro, 0x0004D1CB
 * photo) fills the labels empty, the boxes with the developer's name and a
 * banter line (a different one each run) and the ID with DevChal<n>.
 * dev_challenge.py writes those keys (DevChal_Card_*, DevChal_Name_<drop
 * point>, DevChal_Banter1..AMPED2_DEVCHAL_BANTERS). The keys' Strings are
 * made once (sub_000122B0) and kept, in the header-page scratch at
 * 0x00010E00. */
#define AMPED2_DEVCHAL_BANTERS 10
#define AMPED2_KEYSTR_VA  0x00010E00u       /* 4-byte String slots */
#define AMPED2_KEYSTR_MAX 40
#define AMPED2_CARDTXT_VA 0x00010EA0u       /* a looked-up text while it is copied */
#define AMPED2_KEYTXT_VA  0x00010EC0u       /* a key's text while its String is made */
extern void sub_00017830(void), sub_0001EE70(void), sub_000B2020(void);
static char g_keystr_name[AMPED2_KEYSTR_MAX][48];
static int g_keystr_n;
static unsigned g_devchal_runs;             /* picks the banter line */

static uint32_t amped2_key_string(const char *name)
{
    uint32_t sa = g_eax, sb = g_ebx, sc = g_ecx, sd = g_edx, ss = g_esi, si = g_edi, sp = g_ebp;
    uint32_t sesp = g_esp, slot;
    int i;
    for (i = 0; i < g_keystr_n; i++)
        if (!strcmp(g_keystr_name[i], name))
            return AMPED2_KEYSTR_VA + 4 * i;
    if (g_keystr_n == AMPED2_KEYSTR_MAX || strlen(name) >= sizeof g_keystr_name[0])
        return 0;
    slot = AMPED2_KEYSTR_VA + 4 * g_keystr_n;
    amped2_put_cstr(AMPED2_KEYTXT_VA, name);
    MEM32(slot) = 0;
    g_esp -= 4; MEM32(g_esp) = slot;        /* String(name) into the slot */
    g_eax = AMPED2_KEYTXT_VA;
    AMPED2_GCALL(sub_000122B0);
    g_esp = sesp;
    g_eax = sa; g_ebx = sb; g_ecx = sc; g_edx = sd; g_esi = ss; g_edi = si; g_ebp = sp;
    if (!MEM32(slot))
        return 0;
    strcpy(g_keystr_name[g_keystr_n++], name);
    return slot;
}

/* Field `field` of the card = `how` CARD_TEXT: the text of string key
 * `key`, looked up through sub_000B2020 (stdcall table, &key, 0; edi = out
 * String); CARD_EMPTY: an empty String (sub_00017830, esi = String);
 * CARD_KEY: `key` itself. Assigned (sub_0001EE70: eax = &from, ebx = &to),
 * the scratch String released. The registers are the caller's again
 * afterwards. */
enum { CARD_KEY, CARD_TEXT, CARD_EMPTY };
static void amped2_card_set(uint32_t field, const char *key, int how)
{
    uint32_t sa = g_eax, sb = g_ebx, sc = g_ecx, sd = g_edx, ss = g_esi, si = g_edi, sp = g_ebp;
    uint32_t sesp = g_esp, sseh = g_seh_ebp, ks = how == CARD_EMPTY ? 0 : amped2_key_string(key);
    if (how != CARD_EMPTY && !ks)
        return;
    if (how != CARD_KEY) {
        g_esi = AMPED2_CARDTXT_VA;
        AMPED2_GCALL(sub_00017830);              /* an empty String */
        g_esp = sesp;
    }
    if (how == CARD_TEXT) {
        g_esp -= 4; MEM32(g_esp) = 0;
        g_esp -= 4; MEM32(g_esp) = ks;
        g_esp -= 4; MEM32(g_esp) = MEM32(0x0038CDF4u);
        g_edi = AMPED2_CARDTXT_VA;
        AMPED2_GCALL(sub_000B2020);
        g_esp = sesp;
    }
    g_eax = how == CARD_KEY ? ks : AMPED2_CARDTXT_VA;
    g_ebx = field;
    AMPED2_GCALL(sub_0001EE70);
    g_esp = sesp;
    if (how != CARD_KEY) {
        g_ecx = AMPED2_CARDTXT_VA;
        AMPED2_GCALL(sub_0001A490);
        g_esp = sesp;
    }
    g_eax = sa; g_ebx = sb; g_ecx = sc; g_edx = sd; g_esi = ss; g_edi = si; g_ebp = sp;
    g_seh_ebp = sseh;
}

static uint32_t g_devchal_card;            /* the card record of the run */

/* The card's text box (user, 2026-11-12/13): how many more wins the next
 * stat point takes (one per 3 developer challenges won), or, after the win
 * that earned one, that it did. The box is the PreRun screen's text widget
 * [screen +0x64] (text String +0x2C, shown when its +0x50 is set; the
 * game's own setter sub_001202A0 does the same), screen = card - 0x94; the
 * end card sets it only for ProChal<n> (ChalProResults*), so a developer
 * challenge showed the layout's placeholder ("The text that will be used to
 * tell trick number..."). Card +0x34 is the yellow line under the header,
 * not the box (user's test, 2026-11-13). */
static void amped2_devchal_card_note(void)
{
    char k[40];
    uint32_t card = g_devchal_card, w;
    if (!card || !g_devchal_playing[0] || (MEM32(card + 0x48) != 0xF && MEM32(card + 0x48) != 5))
        return;
    w = MEM32(card - 0x94 + 0x64);
    if (!w || w >= 0x04000000u || !MEM32(w + 0x50))
        return;
    amped2_devchal_load();
    if (g_devchal_point_now)
        snprintf(k, sizeof k, "DevChal_Card_Point");
    else
        snprintf(k, sizeof k, "DevChal_Card_Win%d", 3 - g_devchal_nwon % 3);
    amped2_card_set(w + 0x2C, k, CARD_TEXT);
}

static void amped2_card_fill(uint32_t card)
{
    char k[40];
    g_devchal_card = card;
    g_devchal_point_now = 0;
    amped2_devchal_card_note();
    amped2_card_set(card + 0x24, NULL, CARD_EMPTY);     /* the labels */
    amped2_card_set(card + 0x2C, NULL, CARD_EMPTY);
    snprintf(k, sizeof k, "DevChal_Name_%s", g_devchal_playing);
    amped2_card_set(card + 0x28, k, CARD_TEXT);
    snprintf(k, sizeof k, "DevChal_Banter%u", g_devchal_runs % AMPED2_DEVCHAL_BANTERS + 1);
    amped2_card_set(card + 0x30, k, CARD_TEXT);
    if (!strncmp(g_devchal_playing, "Dev", 3)) {
        snprintf(k, sizeof k, "DevChal%s", g_devchal_playing + 3);
        amped2_card_set(card + 0x40, k, CARD_KEY);  /* the picture: string <L>_DevChal<n> */
    }
    fprintf(stderr, "  [DEVCHAL] card %08X (kind %u): %s, banter %u\n", card, MEM32(card + 0x48),
            g_devchal_playing, g_devchal_runs % AMPED2_DEVCHAL_BANTERS + 1);
    fflush(stderr);
}

/* The DEVELOPER CHALLENGES list (user, 2026-11-12): a won challenge's item
 * says its title with a green check after it. The item's text key is
 * DevChal_dev<n> (dev_challenge.py); for a challenge in devchallenges.json's
 * won list the lookup gets DevChal_dev<n>_Won instead, the title followed
 * by glyph 0x1E, which the tool turns into a green check in the GUI fonts
 * (an unused icon cell; icons keep their own colours). */
static uint32_t amped2_devchal_list_key(uint32_t key)
{
    const char *k = amped2_gstr(MEM32(key)), *dot, *n;
    char to[40];
    uint32_t s;
    int i;
    if (!k)
        return key;
    dot = strrchr(k, '.');
    if (dot)
        k = dot + 1;
    if (strncmp(k, "DevChal_dev", 11) || !k[11] || strlen(k) > 24)
        return key;
    for (n = k + 11; *n; n++)
        if (*n < '0' || *n > '9')
            return key;                     /* DevChal_dev<n>_Help and the like */
    amped2_devchal_load();
    for (i = 0; i < g_devchal_nwon; i++)
        if (!strcmp(g_devchal_won[i], k + 8))
            break;
    if (i == g_devchal_nwon)
        return key;
    snprintf(to, sizeof to, "%s_Won", k);
    s = amped2_key_string(to);
    return s ? s : key;
}

/* The list (PlayerFeedback, in Base.rui, which stays loaded) makes its items
 * once, at start-up, so the swap above gives a challenge won since then its
 * check only after a restart (user's tests, 2026-11-13). At the win, every
 * String holding the item's plain text (the title: the _Won text without
 * "  " and the check) is pointed at the _Won text instead, with the game's
 * own assign (refcounts kept). The buffers are found by text and header
 * (length -0x0C, capacity -0x08, references -0x04) in committed guest RAM,
 * the Strings by holding a buffer's address. GUI text is UTF-16 (the
 * lookup's String of "BEAR..." read as bytes is "B"). */
#define AMPED2_RETARGET_MAX 16
static void amped2_devchal_list_retarget(const char *id)
{
    uint32_t sa = g_eax, sb = g_ebx, sc = g_ecx, sd = g_edx, ss = g_esi, si = g_edi, sp = g_ebp;
    uint32_t sesp = g_esp, sseh = g_seh_ebp, ks, g, wbuf, bufs[AMPED2_RETARGET_MAX], locs[64];
    const uint8_t *mem = (const uint8_t *)XBOX_PTR(0), *at;
    const uint8_t *top = mem + (g_xbox_map_size ? g_xbox_map_size : g_xbox_total_ram);  /* committed RAM */
    char key[48], title[64];
    uint16_t won[64];
    size_t len, n;
    int nb = 0, nl = 0, i;
    snprintf(key, sizeof key, "DevChal_%s_Won", id);
    if (!(ks = amped2_key_string(key)))
        return;
    g_esi = AMPED2_CARDTXT_VA;
    AMPED2_GCALL(sub_00017830);                 /* an empty String */
    g_esp = sesp;
    g_esp -= 4; MEM32(g_esp) = 0;
    g_esp -= 4; MEM32(g_esp) = ks;
    g_esp -= 4; MEM32(g_esp) = MEM32(0x0038CDF4u);
    g_edi = AMPED2_CARDTXT_VA;
    AMPED2_GCALL(sub_000B2020);                 /* its text */
    g_esp = sesp;
    wbuf = MEM32(AMPED2_CARDTXT_VA);
    len = 0;
    if (wbuf >= 0x10000u && wbuf < 0x08000000u)
        for (; len < 63 && MEM16(wbuf + 2 * len); len++)
            won[len] = MEM16(wbuf + 2 * len);
    for (i = 0; i < (int)len; i++)
        title[i] = won[i] < 0x80 ? (char)won[i] : '?';
    title[len] = 0;
    if (len < 4 || len == 63 || won[len - 3] != ' ' || won[len - 2] != ' ' || won[len - 1] != 0x1E) {
        fprintf(stderr, "  [DEVCHAL] list: %s not marked, %s is \"%s\" (%u UTF-16)\n",
                id, key, title, (unsigned)len);
    } else {
        len -= 3;                               /* the title */
        title[len] = 0;
        n = 2 * len;                            /* its bytes */
        for (at = mem + 0x10; at + n + 2 <= top && nb < AMPED2_RETARGET_MAX; at++) {
            at = memchr(at, (uint8_t)won[0], (size_t)(top - n - 2 - at));
            if (!at)
                break;
            g = (uint32_t)(at - mem);
            if ((g & 1) || at[n] || at[n + 1] || memcmp(at, won, n) || g < 0x10)
                continue;
            if ((MEM32(g - 0x0C) != len && MEM32(g - 0x0C) != n)
                || MEM32(g - 0x08) < MEM32(g - 0x0C)
                || (int32_t)MEM32(g - 0x04) < 0 || MEM32(g - 0x04) > 0x10000u)
                continue;
            bufs[nb++] = g;
        }
        for (g = 0x10; mem + g + 4 <= top && nl < 64; g += 4)
            for (i = 0; i < nb; i++)
                if (MEM32(g) == bufs[i] && g != AMPED2_CARDTXT_VA) {
                    locs[nl++] = g;
                    break;
                }
        for (i = 0; i < nl; i++) {
            g_eax = AMPED2_CARDTXT_VA;
            g_ebx = locs[i];
            AMPED2_GCALL(sub_0001EE70);         /* String assign: from eax to ebx */
            g_esp = sesp;
        }
        fprintf(stderr, "  [DEVCHAL] list: %s marked won: \"%s\" in %d buffer(s), %d String(s)",
                id, title, nb, nl);
        for (i = 0; i < nb && i < 4; i++)
            fprintf(stderr, " buf %08X len %u", bufs[i], MEM32(bufs[i] - 0x0C));
        for (i = 0; i < nl && i < 8; i++)
            fprintf(stderr, " %08X", locs[i]);
        fprintf(stderr, "\n");
    }
    fflush(stderr);
    g_ecx = AMPED2_CARDTXT_VA;
    AMPED2_GCALL(sub_0001A490);                 /* release the scratch String */
    g_esp = sesp;
    g_eax = sa; g_ebx = sb; g_ecx = sc; g_edx = sd; g_esi = ss; g_edi = si; g_ebp = sp;
    g_seh_ebp = sseh;
}

uint32_t amped2_devchal_key(uint32_t key, uint32_t sp)
{
    static int trace = -1;
    static char seen[64][40];
    static int nseen;
    static unsigned seen_run;
    const char *k, *dot;
    char to[40];
    uint32_t s, ret, card = 0;
    int i;
    if (!key || !MEM32(key))
        return key;
    if (!g_devchal_playing[0])
        return amped2_devchal_list_key(key);
    ret = MEM32(sp);
    if (ret == 0x0004CBCBu)                     /* Pro card, the player's status */
        card = MEM32(sp + 0xB8);
    else if (ret == 0x0004D1CBu)                /* photo-shoot card, the same */
        card = MEM32(sp + 0xBC);
    if (card && (MEM32(card + 0x48) == 0xF || MEM32(card + 0x48) == 5))
        amped2_card_fill(card);
    if ((ret == 0x0004C766u && MEM32(sp + 0xB8) == g_devchal_card)   /* the end card: */
        || (ret == 0x0004CFA6u && MEM32(sp + 0xBC) == g_devchal_card))  /* its status */
        amped2_devchal_card_note();
    k = amped2_gstr(MEM32(key));
    if (!k)
        return key;
    dot = strrchr(k, '.');
    if (dot)
        k = dot + 1;
    to[0] = 0;
    if (!strcmp(k, "PreRun_Pro_Title"))
        strcpy(to, "DevChal_Card_Pro");
    else if (!strcmp(k, "PreRun_PhotoShoot_Title"))
        strcpy(to, "DevChal_Card_Photo");
    if (trace < 0)
        trace = getenv("AMPED2_DEVCHAL_TRACE") != NULL;
    if (trace) {                            /* each key once a run, for finding the card's */
        if (seen_run != g_devchal_runs) {
            seen_run = g_devchal_runs;
            nseen = 0;
        }
        for (i = 0; i < nseen && strcmp(seen[i], k); i++)
            ;
        if (i == nseen && nseen < 64) {
            snprintf(seen[nseen++], sizeof seen[0], "%s", k);
            fprintf(stderr, "  [DEVCHAL] text %s%s%s\n", k, to[0] ? " -> " : "", to);
            fflush(stderr);
        }
    }
    if (!to[0] || !(s = amped2_key_string(to)))
        return key;
    return s;
}

/* The level's challenges are built when the run starts (vtable 0x00347814,
 * sub_0004A700, thiscall, `ret`; it calls the loader sub_0005C450 on the
 * level's <L>_Challenges.lua). The loader takes each challenge's state from
 * the career's own <L>_Progress.lua when the career has one: a challenge it
 * does not list (a developer challenge, added after the career was saved)
 * parses as Locked (sub_00031020 on a missing entry), and its +0x4C
 * ("active") is cleared, so the run had no pro, markers or score. Without a
 * progress file the loader makes a default record instead (0x0005D855:
 * Available, on complete Improve). After the load, a Locked developer
 * challenge of the run gets those defaults in memory; the career's file is
 * not touched. */
/* The shader wait in gameplay (2026-12-05). A program not in the disk
 * shader cache compiles on a worker, and a draw that needs it waits for it up
 * to RECOMP_GPU_SHADER_WAIT_MS a frame (default 250) before it is skipped. In
 * the menus that keeps the rider whole on a cold cache. In a run, a new
 * effect (the first trick, the score popups) then froze the frame for the
 * compile: 174 ms at the first trick in the playtest of 2026-12-05. So a run
 * waits AMPED2_SHADER_WAIT_GAME_MS (default 0: the new effect is missing for
 * the few frames the compile takes, the first time only), and leaving the
 * mountain puts the menu's wait back. */
extern void nv2a_d3d11_set_shader_wait_ms(int ms);
static void amped2_shader_wait(int in_run)
{
    static int game_ms = -1, menu_ms = -1, told;
    if (game_ms < 0) {
        const char *g = getenv("AMPED2_SHADER_WAIT_GAME_MS");
        const char *m = getenv("RECOMP_GPU_SHADER_WAIT_MS");
        game_ms = g && *g ? atoi(g) : 0;
        menu_ms = m && *m ? atoi(m) : 250;
        if (game_ms < 0) game_ms = 0;
        if (menu_ms < 0) menu_ms = 0;
    }
    nv2a_d3d11_set_shader_wait_ms(in_run ? game_ms : menu_ms);
    if (told < 4) {
        told++;
        fprintf(stderr, "  [SHADER] wait for new shaders: %d ms a frame (%s)\n",
                in_run ? game_ms : menu_ms, in_run ? "run" : "menus");
        fflush(stderr);
    }
}

extern void sub_0004A700(void);
static void amped2_challenges_load(void)
{
    uint32_t sb = g_ebx, ss = g_esi, sd = g_edi, sp = g_ebp;
    g_devchal_nids = 0;
    g_progress_ud = 0;
    g_devchal_loading = 1;
    if (g_devchal_playing[0])
        g_devchal_runs++;           /* the next banter line */
    sub_0004A700();
    amped2_shader_wait(1);
    g_devchal_loading = 0;
    g_progress_ud = 0;
    if (g_devchal_playing[0]) {
        char id[32];
        uint32_t c, rec;
        snprintf(id, sizeof id, "DevChal%s", g_devchal_playing + 3);  /* Dev1 -> DevChal1 */
        c = amped2_find_challenge(id);
        rec = c ? MEM32(c + 0x38) : 0;
        fprintf(stderr, "  [DEVCHAL] challenges loaded: %s at %08X, state %d, active %u\n", id, c,
                rec ? (int)MEM32(rec + 4) : -1, c ? MEM8(c + 0x4C) : 0);
        g_devchal_chal = c;
        g_devchal_counted = 0;
        if (rec) {
            uint32_t parts = MEM32(c + 0x24), nparts = MEM32(c + 0x28), i;
            if (MEM32(rec + 4) == 0) {      /* missing: the loader's defaults */
                MEM32(rec + 0xC) = 1;
                MEM32(rec + 0x10) = 2;
            }
            /* Available every time, won before or not: a win turns it into
             * its StateOnComplete (Improve), which is how the win is seen
             * (a career that saved it as Improve kept it at 3 through a
             * win, user's trace 2026-11-09). */
            if (MEM32(rec + 4) != 6)
                MEM32(rec + 4) = 1;
            MEM32(rec + 8) = 3;             /* on complete: Improve, as the pros */
            MEM32(rec + 0x28) = 0;          /* LockedByChallenge (vector +0x24): none */
            MEM8(c + 0x4C) = 1;
            /* Its parts (vector at challenge +0x24, +0x28 of them; a Pro
             * part, vtable 0x00349220, keeps its record at +0x18, state +4,
             * on complete +8; challenge +4 is its drop-point list): a
             * missing entry gets the previous challenge's part states
             * too (RecordHSlegend: Complete, Complete), and the game saves
             * them after a win, so every later run ended at once. */
            for (i = 0; parts && i < nparts && i < 8; i++) {
                uint32_t part = MEM32(parts + 4 * i), prec = part ? MEM32(part + 0x18) : 0;
                fprintf(stderr, "  [DEVCHAL] part %u %08X vt %08X record %08X state %d/%d\n", i,
                        part, part ? MEM32(part) : 0, prec, prec ? (int)MEM32(prec + 4) : -1,
                        prec ? (int)MEM32(prec + 8) : -1);
                if (!prec || prec < 0x00400000u || prec >= 0x04000000u
                    || MEM32(prec + 4) > 6 || MEM32(prec + 8) > 6)
                    continue;
                if (MEM32(prec + 4) != 6)
                    MEM32(prec + 4) = 1;    /* Available, as the challenge */
                MEM32(prec + 8) = 3;
            }
            fprintf(stderr, "  [DEVCHAL] %s set up: state %d, %u part(s)\n", id,
                    (int)MEM32(rec + 4), nparts);
        }
        g_devchal_state0 = rec ? MEM32(rec + 4) : 0;
        fflush(stderr);
    }
    g_ebx = sb; g_esi = ss; g_edi = sd; g_ebp = sp;
}

static void amped2_droppoint_push(void)
{
    uint32_t self = g_ecx, ret, dp = 0;
    uint32_t sb = g_ebx, ss = g_esi, sd = g_edi, sp = g_ebp, sc = g_ecx;
    uint8_t debug_only = 0;
    if (g_devchal_pending && (dp = amped2_find_drop(g_devchal_drop)) != 0) {
        debug_only = MEM8(dp + 0xA);
        MEM8(dp + 0xA) = 0;
        g_ecx = MEM32(MEM32(MEM32(0x003ACDC8u) + 0x24) + 0x58);
        g_edi = dp;
        AMPED2_GCALL(sub_000A2590);
        g_ebx = sb; g_esi = ss; g_edi = sd; g_ebp = sp; g_ecx = sc;
    }
    sub_0010BCB0();
    ret = g_eax;
    if (g_devchal_pending) {
        uint32_t list = MEM32(self + 0x3C), item = 0, i, n, sel = 0;
        if (dp)
            MEM8(dp + 0xA) = debug_only;
        n = list ? MEM32(list + 0x50) : 0;
        for (i = 0; i < n && dp && !item; i++) {
            uint32_t it = MEM32(MEM32(list + 0x4C) + 4 * i);
            if (it && MEM32(it + 0x20) == dp) {
                item = it;
                sel = i;
            }
        }
        /* The career menu lists only plain drop points and the fixed
         * Sponsor1-3, PhotoShoot1-3, Pro1-3: a Dev<n> is never in it, so an
         * unlocked item lends it its slot. */
        for (i = 0; i < n && dp && !item; i++) {
            uint32_t it = MEM32(MEM32(list + 0x4C) + 4 * i);
            if (it && MEM32(it + 0x20) && !amped2_ieq(amped2_gstr(MEM32(it + 8)), "Locked")) {
                item = it;
                sel = i;
                MEM32(it + 0x20) = dp;
            }
        }
        fprintf(stderr, "  [DEVCHAL] drop-point screen: %s -> dp %08X (challenge %08X state %d),"
                " menu item %u of %u%s, was selected %d\n", g_devchal_drop, dp,
                dp ? MEM32(dp + 0x10) : 0,
                dp && MEM32(dp + 0x10) ? (int)MEM32(MEM32(dp + 0x10) + 4) : -1, sel, n,
                item ? "" : " (not in the menu)", list ? (int)MEM32(list + 0x24) : -1);
        if (item) {
            MEM32(list + 0x24) = sel;
            MEM32(self + 0x7C) = 0;         /* 0.0f: the screen's input delay */
            g_ecx = self;
            g_esp -= 4; MEM32(g_esp) = 0;   /* the (unused) call arguments */
            AMPED2_GCALL(sub_0010DA50);
            snprintf(g_devchal_playing, sizeof g_devchal_playing, "%s", g_devchal_drop);
            g_devchal_dp = dp;
            g_devchal_counted = 0;
        }
        g_devchal_pending = 0;
        fflush(stderr);
    } else if (g_devchal_playing[0]) {
        amped2_devchal_poll();
        /* Back at the drop points after the run ("Choose new run", "New
         * run"): a developer challenge has no menu here, so leave for the
         * DEVELOPER CHALLENGES list. */
        fprintf(stderr, "  [DEVCHAL] drop-point screen after %s: back to the list\n",
                g_devchal_playing);
        fflush(stderr);
        g_devchal_return = 1;
        amped2_shader_wait(0);
        g_esp -= 4; MEM32(g_esp) = 0;
        AMPED2_GCALL(sub_00102360);         /* LaunchShellToCareerLevelSelect() */
    }
    g_ebx = sb; g_esi = ss; g_edi = sd; g_ebp = sp;
    g_eax = ret;
}

/* Leaving the mountain during or after a developer challenge (pause menu
 * LaunchShellToMainMenu sub_001022A0, end-of-run EORLeaveMountain
 * sub_0010FED0 and EORChangeMountain sub_0010FEA0; all thiscall `ret 4`)
 * goes to the career's level select instead, which the shell's PushMenu
 * then turns into the DEVELOPER CHALLENGES list. */
static void amped2_devchal_leave(void (*orig)(void))
{
    amped2_shader_wait(0);
    if (g_devchal_playing[0]) {
        amped2_devchal_poll();
        fprintf(stderr, "  [DEVCHAL] leaving %s: back to the list\n", g_devchal_playing);
        fflush(stderr);
        g_devchal_return = 1;
        sub_00102360();                     /* same stack: ret 4 */
    } else {
        orig();
    }
}
static void amped2_leave_main(void) { amped2_devchal_leave(sub_001022A0); }
static void amped2_leave_eor(void) { amped2_devchal_leave(sub_0010FED0); }
static void amped2_leave_change(void) { amped2_devchal_leave(sub_0010FEA0); }
static void amped2_leave_pause(void) { amped2_devchal_leave(sub_0010ED60); }

/* The GUI's PushMenu (vtable 0x0036C868 +0x50, sub_002194B0, thiscall, one
 * stack argument: the name, a String). When the shell starts after a
 * developer challenge it pushes Main, MainCareer and LevelSelect (its
 * start-up switch on [[0x003ACD0C]+0x54] = 5, at 0x00100B9B); LevelSelect
 * becomes the list (PlayerFeedback). The name is a String the wrapper makes
 * once and keeps at 0x00010FC0. */
#define AMPED2_DEVLIST_STR_VA  0x00010FC0u
#define AMPED2_DEVLIST_NAME_VA 0x00010FC4u
/* After those pushes the start-up sets the screen's header from the text ID
 * "FreeRide_PlayLevel" (RIDE!), a C string at 0x00355530 with 18 characters
 * of room. For this one start it reads "DevChal_Title" (DEVELOPER
 * CHALLENGES, a string dev_challenge.py adds), put back at the next push. */
#define AMPED2_TITLE_ID_VA 0x00355530u
static char g_title_saved[19];
static int g_title_patched;

static void amped2_title_restore(void)
{
    size_t i;
    if (!g_title_patched)
        return;
    for (i = 0; i < sizeof g_title_saved; i++)
        MEM8(AMPED2_TITLE_ID_VA + i) = (uint8_t)g_title_saved[i];
    g_title_patched = 0;
}

static void amped2_title_set(const char *id)
{
    size_t i;
    for (i = 0; i < sizeof g_title_saved; i++)
        g_title_saved[i] = (char)MEM8(AMPED2_TITLE_ID_VA + i);
    if (!strcmp(g_title_saved, "FreeRide_PlayLevel")) {
        amped2_put_cstr(AMPED2_TITLE_ID_VA, id);
        g_title_patched = 1;
    }
}

/* The level's name on its screens: a wide String in the level object,
 * [[0x003ACDC8]+0x24]+0x60, from the level's string table. A mountain's own
 * goes in when the first of them, the start points, is about to open:
 * sub_0001ECB0 formats a wide text into the String at edi (cdecl). The title
 * has room for some 20 letters, so a longer name is cut after a word; the
 * list under it has all of it. */
extern void sub_0001ECB0(void);
static void amped2_mountain_title(void)
{
    uint32_t sa = g_eax, sb = g_ebx, sc = g_ecx, sd = g_edx, ss = g_esi, si = g_edi, sp = g_ebp, sesp = g_esp;
    uint32_t level = MEM32(0x003ACDC8u), i = AMPED2_PROGRESS_ADD_VA;
    char name[48];
    const char *c;
    int n;
    level = level ? MEM32(level + 0x24) : 0;
    if (!level)
        return;
    snprintf(name, sizeof name, "%s", amped2_mountain_name());
    if (strlen(name) > 20) {
        for (n = 18; n > 8 && name[n] != ' '; n--)
            ;
        if (name[n] != ' ')
            n = 18;
        while (n > 1 && (name[n - 1] == ' ' || name[n - 1] == ',' || name[n - 1] == '.'))
            n--;
        snprintf(name + n, sizeof name - n, "...");
    }
    for (c = name; *c; c++) {
        MEM16(i) = (uint8_t)*c; i += 2;
        if (*c == '%') { MEM16(i) = '%'; i += 2; }
    }
    MEM16(i) = 0;
    g_esp -= 4; MEM32(g_esp) = AMPED2_PROGRESS_ADD_VA;
    g_edi = level + 0x60;
    AMPED2_GCALL(sub_0001ECB0);
    g_esp = sesp;
    g_eax = sa; g_ebx = sb; g_ecx = sc; g_edx = sd; g_esi = ss; g_edi = si; g_ebp = sp;
}

static void amped2_pushmenu(void)
{
    uint32_t name = MEM32(g_esp + 4);
    if (amped2_mountain_on() && name && amped2_ieq(amped2_gstr(MEM32(name)), "DropPoint"))
        amped2_mountain_title();
    amped2_title_restore();
    if (!g_devchal_return && g_devchal_playing[0] && name
        && amped2_ieq(amped2_gstr(MEM32(name)), "Main")) {
        g_devchal_playing[0] = 0;           /* the shell, some other way */
        g_devchal_dp = 0;
        g_devchal_chal = 0;
    }
    if (g_devchal_return && name
        && amped2_ieq(amped2_gstr(MEM32(name)), "LevelSelect")) {
        amped2_title_set("DevChal_Title");
        if (!MEM32(AMPED2_DEVLIST_STR_VA)) {
            uint32_t sb = g_ebx, ss = g_esi, sd = g_edi, sc = g_ecx;
            amped2_put_cstr(AMPED2_DEVLIST_NAME_VA, "PlayerFeedback");
            g_esp -= 4; MEM32(g_esp) = AMPED2_DEVLIST_STR_VA;
            g_eax = AMPED2_DEVLIST_NAME_VA;
            AMPED2_GCALL(sub_000122B0);
            g_ebx = sb; g_esi = ss; g_edi = sd; g_ecx = sc;
        }
        MEM32(g_esp + 4) = AMPED2_DEVLIST_STR_VA;
        g_devchal_return = 0;
        g_devchal_playing[0] = 0;
        g_devchal_dp = 0;
        g_devchal_chal = 0;
        fprintf(stderr, "  [DEVCHAL] shell: LevelSelect -> the DEVELOPER CHALLENGES list\n");
        fflush(stderr);
    } else if (name) {
        /* Player-made mountains (StartMountain): RIDE! asks which runs. The
         * shell's own start-up (0x00100B9B) pushes LevelSelect after "change
         * mountain": the list after a custom run, else as it is. */
        static int trace = -1;
        const char *want = amped2_gstr(MEM32(name));
        uint32_t to = 0, from = MEM32(g_esp);
        int startup = from >= 0x00100A00u && from < 0x00100F00u;
        if (trace < 0)
            trace = getenv("AMPED2_MOUNTAIN_TRACE") != NULL;
        if (trace) {
            fprintf(stderr, "  [MOUNTAIN] PushMenu %s from %08X\n", want, from);
            fflush(stderr);
        }
        if (amped2_ieq(want, "OriginalRuns")) {
            to = amped2_key_string("LevelSelect");
            g_mtn_ridden = 0;
        } else if (amped2_ieq(want, "LevelSelect") && amped2_mountain_count()) {
            if (!startup) {
                to = amped2_key_string(AMPED2_MTN_CHOICE);
            } else if (g_mtn_ridden) {
                to = amped2_key_string(AMPED2_MTN_LIST);
                amped2_title_set("Mountains_Title");
            }
        }
        if (to) {
            /* These two go by the plain screen class (vtable 0x00356068, as
             * most screens have): their own would ask Xbox Live for a player. */
            MEM32(0x003E3938u) = 0x00356068u;       /* XBox_Live_PlayerStatus */
            MEM32(0x003E39A0u) = 0x00356068u;       /* XBox_Live_FriendStatus */
            MEM32(g_esp + 4) = to;
        }
    }
    sub_002194B0();
}

/* What a run may open, asked once its results are shown. 0x00048C00 (`ret
 * 12`): the next locked level the rider's rank now reaches (al = found one;
 * it also marks it open). 0x000465A0 (`ret 4`): the video of a level with six
 * goals reached (al = yes). A custom run counts in the copy of the career
 * only, so the game said "You unlocked the Event 1 level!" about one that was
 * locked again once the menu was back: nothing is opened there. */
extern void sub_00048C00_gen(void);    /* one a line: the recompiler looks for them so */
extern void sub_000465A0_gen(void);
void sub_00048C00(void)
{
    if (!amped2_mountain_on()) {
        sub_00048C00_gen();
        return;
    }
    g_eax = 0;
    g_esp += 16;                            /* ret 12 */
}

void sub_000465A0(void)
{
    if (!amped2_mountain_on()) {
        sub_000465A0_gen();
        return;
    }
    g_eax = 0;                              /* the caller marks "none" itself */
    g_esp += 8;                             /* ret 4 */
}

/* The most a skill can be, the rider's points and the board's together: the
 * tables it picks a number from (spin torque and the rest, behind the skills
 * at rider +0xC64) have 18 entries each, and nothing looks at their end. */
#define SKILL_TOP 17

/* 0x00173280: the rider's five skills, board included (eax = rider + 0xC64;
 * three on the stack, edx, ecx). One past the top read the next table: spin
 * at 18 turned the rider many times too fast. */
extern void sub_00173280_gen(void);
void sub_00173280(void)
{
    int i;
    for (i = 1; i <= 3; i++)
        if ((int32_t)MEM32(g_esp + 4 * i) > SKILL_TOP)
            MEM32(g_esp + 4 * i) = SKILL_TOP;
    if ((int32_t)g_edx > SKILL_TOP)
        g_edx = SKILL_TOP;
    if ((int32_t)g_ecx > SKILL_TOP)
        g_ecx = SKILL_TOP;
    sub_00173280_gen();
}

/* 0x001D26E0: one point more for the skill picked on the points screen
 * (thiscall; own skills at +0x64, points added now +0x88, the board's +0xAC,
 * points left +0xBC, the skill at [+0x3C]+0x24; +0xC4: the rider's points,
 * else a new board's). For the rider's it leaves the board's out, so a skill
 * could end above the top. With no points left it refuses, as it should. */
extern void sub_001D26E0_gen(void);
void sub_001D26E0(void)
{
    uint32_t scr = g_ecx, k = MEM32(MEM32(scr + 0x3C) + 0x24), left = MEM32(scr + 0xBC);
    int full = MEM8(scr + 0xC4) != 0 && k < 5
               && (int32_t)(MEM32(MEM32(scr + 0x64) + 4 * k) + MEM32(MEM32(scr + 0x88) + 4 * k)
                            + MEM32(MEM32(scr + 0xAC) + 4 * k)) >= SKILL_TOP;
    if (full)
        MEM32(scr + 0xBC) = 0;
    sub_001D26E0_gen();
    if (full)
        MEM32(scr + 0xBC) = left;
}

/* The skill points this player still has room for. The screen that hands them
 * out can't be left with one over. */
static int amped2_skill_room(uint32_t player)
{
    uint32_t rider = MEM32(player + 0x170), total = rider ? MEM32(rider + 0xC7C) : 0;
    int i, room = 0;
    if (!total)
        return 255;
    for (i = 0; i < 5; i++)
        if ((int32_t)MEM32(total + 4 * i) < SKILL_TOP)
            room += SKILL_TOP - (int32_t)MEM32(total + 4 * i);
    return room;
}

/* The level session's update (vtable 0x00344860, sub_00018B40, thiscall,
 * `ret 8`; the flow object 0x003AD688, +0x10 = the player). It runs the
 * end of a run (results, rewards); each frame looks for a developer
 * challenge's win.
 *
 * A stat point goes through the game's own skill-point check: end-of-run
 * state +0x28 = 2 (sub-state +0x1C = 0, flow +0x20 = 0) runs sub_00017840,
 * where sub_000469E0 gives a point for every two steps the player's +0x2DD
 * climbs to +0x2DE (NumScoreChalDone, the REWARD_SCORESKILLPOINTS count),
 * then the "EarnedSkillPoints" message and the SkillPoints_InGame screen.
 * +0x2DE goes up by two per point due for that one frame and both come back
 * down after, so the career's count stays as it was (+0x2DD is not saved:
 * the career load sets it to +0x2DE). */
/* AMPED2_DEVCHAL_TRACE: a challenge's reward description (challenge
 * vtable 0x0034A424 slot 3, sub_00066890, thiscall, `ret 4`; switches on
 * the reward type at [challenge+0x18]) is logged with the challenge's ID,
 * to see when the career hands out rewards. */
extern void sub_00066890(void);
static void amped2_trace_reward(void)
{
    uint32_t c = g_ecx, r = MEM32(c + 0x18);
    static int trace = -1;
    if (trace < 0)
        trace = getenv("AMPED2_DEVCHAL_TRACE") != NULL;
    if (trace) {
        fprintf(stderr, "  [DEVCHAL] reward of %s: type %u index %u\n", amped2_gstr(MEM32(c + 0x1C)),
                r ? MEM16(r) : 0, r ? MEM16(r + 2) : 0);
        fflush(stderr);
    }
    sub_00066890();
}

/* Recording sessions (AMPED2_DEVCHAL_RECORD, src/main.c): the run clock
 * for the L3+R3 marks. ChooseDropPoint() (sub_0010DA50), the restarts
 * (RestartChallenge sub_0010F150, EORRestartChallenge sub_0010FEE0), Pause()
 * (sub_0010F200) and Unpause() (sub_0010F1C0) are GUI commands, thiscall,
 * `ret 4`; the level is the session's file (0x003AD754, "LX2.LVL"). */
extern void amped2_devrec_event(int what);
extern void sub_0010F150(void), sub_0010FEE0(void), sub_0010F200(void), sub_0010F1C0(void);
char amped2_devrec_level[8];

static void amped2_devrec_level_now(void)
{
    const char *f = amped2_gstr(MEM32(0x003AD754u));
    size_t i;
    for (i = 0; f[i] && f[i] != '.' && i < sizeof amped2_devrec_level - 1; i++)
        amped2_devrec_level[i] = (char)(f[i] >= 'a' && f[i] <= 'z' ? f[i] - 32 : f[i]);
    amped2_devrec_level[i] = 0;
}
static void amped2_rec_choose(void) { amped2_devrec_level_now(); amped2_devrec_event(0); sub_0010DA50(); }
static void amped2_rec_restart(void) { amped2_devrec_event(0); sub_0010F150(); }
static void amped2_rec_eor_restart(void) { amped2_devrec_event(0); sub_0010FEE0(); }
static void amped2_rec_pause(void) { amped2_devrec_event(1); sub_0010F200(); }
static void amped2_rec_unpause(void) { amped2_devrec_event(2); sub_0010F1C0(); }

static void amped2_session_update(void)
{
    uint32_t sess = g_ecx, player = MEM32(sess + 0x10), bump = 0, odd = 0, before = 0;
    static uint32_t last = 0xFFFFFFFFu;
    static int trace = -1;
    if (trace < 0) {
        int due;
        trace = getenv("AMPED2_DEVCHAL_TRACE") != NULL;
        /* A point earned and not given yet (left before the check ran, or
         * from an earlier game) is given at the next check, any mountain. */
        amped2_devchal_load();
        due = g_devchal_nwon / 3 - g_devchal_points;
        if (due > g_devchal_award)
            g_devchal_award = due;
    }
    if (trace) {
        uint32_t c = g_devchal_chal, rec = c ? MEM32(c + 0x38) : 0;
        uint32_t parts = c ? MEM32(c + 0x24) : 0, part = parts ? MEM32(parts) : 0;
        uint32_t prec = part ? MEM32(part + 0x18) : 0;
        int cs = rec ? (int)MEM32(rec + 4) : -1, ps = prec ? (int)MEM32(prec + 4) : -1;
        int act = c ? MEM8(c + 0x4C) : -1;
        uint32_t now = (MEM32(sess + 0x20) << 24) | (MEM32(sess + 0x1C) << 16)
                       | (MEM32(sess + 0x28) << 8) | ((uint32_t)(cs & 0xF) << 4) | (uint32_t)(ps & 0xF);
        static int lastact = -2;
        if (now != last || act != lastact) {
            fprintf(stderr, "  [DEVCHAL] session flow %u sub %u end %u challenge %d part %d active %d"
                    " 2DD %u 2DE %u\n", MEM32(sess + 0x20), MEM32(sess + 0x1C), MEM32(sess + 0x28),
                    cs, ps, act, player ? MEM8(player + 0x2DD) : 0, player ? MEM8(player + 0x2DE) : 0);
            fflush(stderr);
            last = now;
            lastact = act;
        }
    }
    amped2_devchal_poll();
    /* The end of a run from a Pro drop point runs the Pro rewards
     * (sub-state +0x1C = the drop point's type, 1: sub_00017D60), which has
     * no skill-point check; a developer challenge has no reward of its own,
     * so the end of its run takes the normal one (0: sub_00017840) when a
     * point is due, as a High Score challenge's run does (user's trace:
     * end-of-run state 2 -> 3 as +0x2DD climbs, then the stat screen). */
    if (g_devchal_award > 0 && g_devchal_chal && player && MEM32(sess + 0x20) == 0
        && MEM32(sess + 0x1C) == 1 && MEM32(sess + 0x28) == 2) {
        MEM32(sess + 0x1C) = 0;
        fprintf(stderr, "  [DEVCHAL] end of the run: normal rewards, for the stat point\n");
        fflush(stderr);
    }
    if (g_devchal_award > 0 && player && MEM32(sess + 0x20) == 0 && MEM32(sess + 0x1C) == 0
        && MEM32(sess + 0x28) == 2 && MEM8(player + 0x2DD) == MEM8(player + 0x2DE)
        && MEM8(player + 0x2DE) + 2 * g_devchal_award < 256) {
        bump = 2u * (uint32_t)g_devchal_award;
        MEM8(player + 0x2DE) += (uint8_t)bump;
    }
    /* Goals of custom runs are paid by a count of their own: every other one
     * is a point, whatever the career's own count is at. */
    if (amped2_mountain_on() && player && MEM32(sess + 0x20) == 0 && MEM32(sess + 0x1C) == 0
        && MEM32(sess + 0x28) == 2 && MEM8(player + 0x2DD) < MEM8(player + 0x2DE) && MEM8(player + 0x2DE) < 255) {
        odd = 1 + ((uint32_t)(amped2_mountain_paid(0) ^ MEM8(player + 0x2DD)) & 1);
        MEM8(player + 0x2DD) += (uint8_t)(odd - 1);
        MEM8(player + 0x2DE) += (uint8_t)(odd - 1);
    }
    /* A point for each even count passed, as far as the rider can take them. */
    if (player && MEM32(sess + 0x20) == 0 && MEM32(sess + 0x1C) == 0 && MEM32(sess + 0x28) == 2
        && MEM8(player + 0x2DD) < MEM8(player + 0x2DE)) {
        int room = amped2_skill_room(player), over = 0;
        while ((int)((MEM8(player + 0x2DE) + 1u) / 2 - (MEM8(player + 0x2DD) + 1u) / 2) > room)
            MEM8(player + 0x2DD)++, over++;
        if (over)
            fprintf(stderr, "  [SKILLS] room for %d point(s): %d goal(s) give none\n", room, over);
    }
    if (odd)
        before = MEM8(player + 0x2DD);
    sub_00018B40();
    amped2_mountain_tick();
    if (odd) {
        if (MEM8(player + 0x2DD) > before)
            amped2_mountain_paid((int)(MEM8(player + 0x2DD) - before));
        MEM8(player + 0x2DD) -= (uint8_t)(odd - 1);
        MEM8(player + 0x2DE) -= (uint8_t)(odd - 1);
    }
    if (bump) {
        int given = (int)(MEM8(player + 0x2DD) - (MEM8(player + 0x2DE) - bump)) / 2;
        MEM8(player + 0x2DE) -= (uint8_t)bump;
        MEM8(player + 0x2DD) -= (uint8_t)(2 * given);
        fprintf(stderr, "  [DEVCHAL] skill-point check: %d stat point(s) given\n", given);
        fflush(stderr);
        if (given > 0) {
            g_devchal_points += given;
            g_devchal_award -= given;
            amped2_devchal_save();
        }
    }
}

void sub_00218140(void)
{
    uint32_t self = g_ecx, ret;
    sub_00218140_gen();
    ret = g_eax;
    amped2_register_command(self, "QuitGame", AMPED2_QUIT_FN_VA, AMPED2_QUIT_NAME_VA);
    amped2_register_command(self, "StartDevChallenge", AMPED2_DEVCHAL_FN_VA,
                            AMPED2_DEVCHAL_NAME_VA);
    amped2_register_command(self, "StartMountain", AMPED2_MTN_FN_VA, AMPED2_MTN_NAME_VA);
    fprintf(stderr, "  [MOD] shell commands QuitGame, StartDevChallenge, StartMountain registered\n");
    fflush(stderr);
    g_eax = ret;
}

/* Names other hand-written files call. The recompiler keeps the sub_ name of
 * every function this file mentions, whatever the Ghidra pass calls it; it
 * does not scan src/lua_probe.c, whose copy of sub_000F24C0 calls the CRT
 * longjmp. Without this, that call had to use the Ghidra name
 * (longjmp_0025B8FC), and a checkout without the cached Ghidra export
 * failed to link. */
extern void sub_0025B8FC(void);             /* longjmp */

/* ── Menu mod: PC settings in Options -> Game Options ─────────────────
 *
 * The Game Options menu object (vtable 0x00367DA0) keeps its four rows in
 * +0x40 vibration, +0x44 camera distance, +0x48 button layout, +0x4C hints.
 * sub_001EE6A0 (eax = the menu) shows them when the screen opens: for each
 * row, sub_002116F0(ecx = row, eax = combo index, push the list control
 * [menu+0x3C]), `ret 4`. Changing a value runs the GUI action
 * GameOptions_ComboChanged(listIndex, comboItemIndex), the command
 * sub_001EE7E0 (thiscall, one stack argument: the call's arguments, an
 * array of 12-byte values at [arg+0x84], the value at +4); its switch knows
 * rows 0-3 and ignores any other.
 *
 * The menu mod (tools/mods/menus.py) adds two rows to the scene, bound to
 * the two free item slots on screen: 4 Window (windowed / full screen) and
 * 5 Resolution (720p / 1080p / 1440p / 4K, written as RenderScale by name,
 * which main.c turns into the scale over the game's own height: 1, 1.5, 2
 * and 3 at 1280x720; before 2026-12-05 it was RenderScale 1-4, and the
 * toolkit only took whole scales). Their values come from the settings in
 * effect and are written back to amped2.ini. Window applies at once;
 * Resolution at the next start, which its help text says. A third row
 * would make the list scroll, and the value boxes do not scroll with it.
 */
#define AMPED2_OPT_WINDOW     4
#define AMPED2_OPT_RESOLUTION 5

static const char *const k_res_names[4] = { "720p", "1080p", "1440p", "4k" };
static const unsigned k_res_lines[4] = { 720, 1080, 1440, 2160 };

/* The Resolution row's value: the name nearest the height drawn now. */
static uint32_t amped2_res_index(void)
{
    const char *e = getenv("RECOMP_GPU_SCALE"), *modes = getenv("RECOMP_VIDEO_MODES");
    double base = modes && strstr(modes, "720p") ? 720.0 : 480.0;
    double lines = base * (e && *e ? atof(e) : 1.0);
    uint32_t i, best = 0;
    for (i = 1; i < 4; i++) {
        double d = lines - k_res_lines[i], db = lines - k_res_lines[best];
        if (d * d < db * db)
            best = i;
    }
    return best;
}

extern void sub_001EE6A0_gen(void);
extern void sub_001EE7E0_gen(void);
extern void sub_002116F0(void);
extern void amped2_ini_set(const char *section, const char *key,
                           const char *value);       /* main.c */
extern void xbox_SetFullscreen(int on);               /* toolkit fb_present.c */
extern int xbox_IsFullscreen(void);

static uint32_t amped2_opt_current(int row)
{
    switch (row) {
    case AMPED2_OPT_WINDOW:
        return xbox_IsFullscreen() ? 1 : 0;
    case AMPED2_OPT_RESOLUTION:
        return amped2_res_index();
    }
    return 0;
}

void sub_001EE6A0(void)
{
    uint32_t menu = g_eax, saved_ebx = g_ebx;
    int row;

    sub_001EE6A0_gen();                     /* the four rows; pops our return */
    for (row = AMPED2_OPT_WINDOW; row <= AMPED2_OPT_RESOLUTION; row++) {
        g_esp -= 4; MEM32(g_esp) = MEM32(menu + 0x3C);
        g_esp -= 4; MEM32(g_esp) = 0;       /* return address */
        g_ecx = (uint32_t)row;
        g_eax = amped2_opt_current(row);
        sub_002116F0();                     /* ret 4 */
    }
    g_ebx = saved_ebx;
}

void sub_001EE7E0(void)
{
    uint32_t arg = MEM32(g_esp + 4);
    uint32_t count = MEM32(arg + 0x88), values = MEM32(arg + 0x84);
    uint32_t row, combo;

    if (count < 2) {
        sub_001EE7E0_gen();
        return;
    }
    row = MEM32(values + 4);
    combo = MEM32(values + 0xC + 4);
    if (row < AMPED2_OPT_WINDOW || row > AMPED2_OPT_RESOLUTION) {
        sub_001EE7E0_gen();
        return;
    }
    switch (row) {
    case AMPED2_OPT_WINDOW:
        xbox_SetFullscreen(combo == 1);
        amped2_ini_set("Display", "WindowMode",
                       combo == 1 ? "borderless" : "windowed");
        break;
    case AMPED2_OPT_RESOLUTION:
        if (combo < 4)
            amped2_ini_set("Display", "RenderScale", k_res_names[combo]);
        break;
    }
    SET_LO8(g_eax, 0);
    g_esp += 8;                             /* ret 4 */
}

/* ── Menu mod: Options and Mods -> Mods ───────────────────────────────
 *
 * The Mods screen is the Xbox Live options screen with new rows: the menu
 * mod (tools/mods/menus.py) drops XBOX LIVE OPTIONS from the Options list
 * and adds MODS, which pushes the same menu, "Options_Online" (object
 * 0x003E3CC0, vtable 0x00367C98), whose scene it rewrites. Its layout is
 * Game Options': combo rows, each with a value list.
 *
 * sub_001ED950 is the menu's enter (vtable +0x18, thiscall, `ret 4`): it
 * finds the list control ([menu+0x3C]), reads the Live settings from the
 * profile and shows them in rows 0 and 1 with sub_002116F0 (ecx = row,
 * eax = combo index, push the list). The wrapper lets it run and then shows
 * the Mods values over them. Changing a value runs
 * LiveOptions_ComboChanged(listIndex, comboItemIndex), the command
 * sub_001EDF30 (same calling convention as GameOptions_ComboChanged),
 * replaced here: it wrote the Live settings, which no one uses now, and the
 * exit (sub_001ED9B0) saves those to the profile unchanged.
 *
 * Row 0, MODS: OFF / MOD PACKS / HD TEXTURES / ALL (combo = packs + 2 *
 * textures), written to [Game] ModPacks (mods.json packs, mods\loose) and
 * TexturePack (mods\texture_pack). They were two OFF / ON rows until
 * 2026-12-05; one row left row 1 for the screen shape. Both are read once
 * at start-up (main.c mod_packs), so they apply after a restart.
 *
 * Row 1, SCREEN SHAPE: 16:9 / 21:9 / 32:9 / WINDOW, [Display] AspectRatio
 * (see "Wide and ultrawide screens" below). The toolkit reads
 * RECOMP_ASPECT once (xbox_AspectRatio), so it applies after a restart.
 * Another shape from amped2.ini (16:10, 3.2) shows as 16:9.
 *
 * Rows 0, 1 and 5 update the environment too, so the screen shows the new
 * value when it is opened again.
 *
 * Rows 2 and 3 (the menu mod binds them to the free item slots 3 and 4):
 *   2  UPSCALING   STANDARD / FSR          [Display] Upscale  bilinear / FSR
 *   3  SHARPENING  OFF / LOW / MEDIUM / HIGH  [Display] Sharpen  0 / 0.4 / 0.8 / 1
 * They apply at once (the toolkit's xbox_GpuSetPost) and are saved. Both
 * are written whenever either changes, so the next start shows the same
 * picture: Sharpen left out of the ini means 0.8 with FSR and 0 without.
 *
 * Row 4 (item slot 5):
 *   4  SNOWMEN AND GAPS  NORMAL / FAR / VERY FAR  [Game] MarkerDistance 1 / 2 / 4
 * How far away snowmen and gap sparkles are drawn (see "Marker distance"
 * below); applies at once and is saved.
 *
 * Row 5 (item slot 6, the last on screen):
 *   5  FRAME RATE  60 / DISPLAY / 120 / 144 / UNLIMITED
 *                  [Display] FrameRate  60 / display / 120 / 144 / unlimited
 * The toolkit reads RECOMP_FRAME_RATE once (xbox_FrameRateHz) and each
 * pacer keeps its own copy, so it applies after a restart. Another value
 * from amped2.ini (FrameRate=90) shows as the nearest of the five.
 */
#define AMPED2_OPT_MODS     0
#define AMPED2_OPT_SHAPE    1
#define AMPED2_OPT_UPSCALE  2
#define AMPED2_OPT_SHARPEN  3
#define AMPED2_OPT_MARKERS  4
#define AMPED2_OPT_FPS      5

static const char *const k_marker_names[4] = { "1", "2", "4", "always" };
static const char *const k_fps_names[5] = { "60", "display", "120", "144", "unlimited" };

static uint32_t amped2_fps_index(void)
{
    const char *e = getenv("RECOMP_FRAME_RATE");
    int hz;
    if (!e || !*e)
        return 0;
    if (!strcmp(e, "display"))
        return 1;
    if (!strcmp(e, "unlimited") || !strcmp(e, "off") || !strcmp(e, "0"))
        return 4;
    hz = atoi(e);
    return hz >= 132 ? 3 : hz >= 90 ? 2 : 0;
}

static uint32_t amped2_marker_index(void);   /* below, with the markers */
static volatile float g_marker_scale = -1.0f; /* the setting; -1 = not read yet */

static const char *const k_shape_names[4] = { "16:9", "21:9", "32:9", "window" };

/* Row 0: packs + 2 * textures, each on unless its switch is "0". */
static uint32_t amped2_mods_index(void)
{
    const char *p = getenv("AMPED2_MOD_PACKS"), *t = getenv("AMPED2_TEXTURE_PACK");
    return (p && *p == '0' ? 0u : 1u) + (t && *t == '0' ? 0u : 2u);
}

static uint32_t amped2_shape_index(void)
{
    const char *e = getenv("RECOMP_ASPECT");
    int i;
    if (e && !strcmp(e, "auto"))
        return 3;
    for (i = 1; e && i < 4; i++)
        if (!strcmp(e, k_shape_names[i]))
            return (uint32_t)i;
    return 0;
}

static const float k_sharpen_levels[4] = { 0.0f, 0.4f, 0.8f, 1.0f };
static const char *const k_sharpen_names[4] = { "0", "0.4", "0.8", "1" };

extern void xbox_GpuSetPost(int upscale, float sharpen);   /* toolkit nv2a_d3d11.c */

static int amped2_upscale_on(void)
{
    /* "fsr" or "fsr1", any case (the toolkit's test), without _stricmp,
     * which POSIX lacks. */
    const char *e = getenv("RECOMP_GPU_UPSCALE");
    return e && (e[0] | 0x20) == 'f' && (e[1] | 0x20) == 's' && (e[2] | 0x20) == 'r'
             && (!e[3] || (e[3] == '1' && !e[4]));
}

/* The sharpening in effect, as the nearest of the four levels. */
static uint32_t amped2_sharpen_level(void)
{
    const char *e = getenv("RECOMP_GPU_SHARPEN");
    float v = (e && *e) ? (float)atof(e) : amped2_upscale_on() ? 0.8f : 0.0f;
    uint32_t i, best = 0;
    for (i = 1; i < 4; i++) {
        float d = v - k_sharpen_levels[i], db = v - k_sharpen_levels[best];
        if (d * d < db * db)
            best = i;
    }
    return best;
}

static void amped2_setenv(const char *var, const char *value)
{
#if defined(_WIN32)
    char buf[96];
    snprintf(buf, sizeof buf, "%s=%s", var, value);
    _putenv(buf);
#else
    setenv(var, value, 1);
#endif
}

static void amped2_set_picture(int upscale, uint32_t level)
{
    const char *up = upscale ? "FSR" : "bilinear";
    amped2_setenv("RECOMP_GPU_UPSCALE", up);
    amped2_setenv("RECOMP_GPU_SHARPEN", k_sharpen_names[level]);
    amped2_ini_set("Display", "Upscale", up);
    amped2_ini_set("Display", "Sharpen", k_sharpen_names[level]);
    xbox_GpuSetPost(upscale, k_sharpen_levels[level]);
}

extern void sub_001ED950_gen(void);

void sub_001ED950(void)
{
    uint32_t menu = g_ecx, saved_ebx = g_ebx;
    int row;

    sub_001ED950_gen();                     /* the Live rows; pops our return */
    for (row = 0; row <= AMPED2_OPT_FPS; row++) {
        g_esp -= 4; MEM32(g_esp) = MEM32(menu + 0x3C);
        g_esp -= 4; MEM32(g_esp) = 0;       /* return address */
        g_ecx = (uint32_t)row;
        if (row == AMPED2_OPT_FPS) {
            g_eax = amped2_fps_index();
        } else if (row == AMPED2_OPT_UPSCALE) {
            g_eax = (uint32_t)amped2_upscale_on();
        } else if (row == AMPED2_OPT_SHARPEN) {
            g_eax = amped2_sharpen_level();
        } else if (row == AMPED2_OPT_MARKERS) {
            g_eax = amped2_marker_index();
        } else if (row == AMPED2_OPT_SHAPE) {
            g_eax = amped2_shape_index();
        } else {
            g_eax = amped2_mods_index();
        }
        sub_002116F0();                     /* ret 4 */
    }
    g_ebx = saved_ebx;
}

void sub_001EDF30(void)
{
    uint32_t arg = MEM32(g_esp + 4);
    uint32_t count = MEM32(arg + 0x88), values = MEM32(arg + 0x84);
    uint32_t row, combo;

    if (count >= 2) {
        row = MEM32(values + 4);
        combo = MEM32(values + 0xC + 4);
        if (row == AMPED2_OPT_MODS && combo < 4) {
            const char *packs = combo & 1 ? "1" : "0", *tex = combo & 2 ? "1" : "0";
            amped2_ini_set("Game", "ModPacks", packs);
            amped2_ini_set("Game", "TexturePack", tex);
            amped2_setenv("AMPED2_MOD_PACKS", packs);
            amped2_setenv("AMPED2_TEXTURE_PACK", tex);
        } else if (row == AMPED2_OPT_SHAPE && combo < 4) {
            amped2_setenv("RECOMP_ASPECT", k_shape_names[combo]);
            amped2_ini_set("Display", "AspectRatio", k_shape_names[combo]);
        } else if (row == AMPED2_OPT_UPSCALE) {
            amped2_set_picture(combo != 0, amped2_sharpen_level());
        } else if (row == AMPED2_OPT_SHARPEN && combo < 4) {
            amped2_set_picture(amped2_upscale_on(), combo);
        } else if (row == AMPED2_OPT_MARKERS && combo < 4) {
            amped2_setenv("AMPED2_MARKER_DISTANCE", k_marker_names[combo]);
            g_marker_scale = -1.0f;         /* read it again */
            amped2_ini_set("Game", "MarkerDistance", k_marker_names[combo]);
        } else if (row == AMPED2_OPT_FPS && combo < 5) {
            amped2_setenv("RECOMP_FRAME_RATE", k_fps_names[combo]);
            amped2_ini_set("Display", "FrameRate", k_fps_names[combo]);
        }
    }
    SET_LO8(g_eax, 0);
    g_esp += 8;                             /* ret 4 */
}

/* ── Marker distance: snowmen and gaps seen from further away ─────────
 *
 * The game drops a scripted object from the picture once it would look too
 * small on screen. YetiScriptedObject's visibility test (vtable 0x003627C0
 * +0x3C, 0x001B1BC0, thiscall, ret) moves the object's bounding sphere
 * ([obj+0x34], class vtable 0x0035C918: centre and radius at [[vol+4]]) to
 * the object and asks it whether the camera sees it (sphere vtable +8,
 * 0x001412B0, thiscall, [esp+4] = matrix, [esp+8] = camera, ret 8). That
 * test takes the sphere's depth along the camera's view direction, and when
 * radius / depth is below [0x00380F20] (0.02; [0x0036E894], 0.05, while
 * [0x003ACF44] is set) the object is not drawn; then it checks the frustum
 * planes. A snowman (radius 1.3) is therefore cut at about 65 m. The result
 * goes to [obj+0x9D], which the object's render (0x0023C450) requires.
 *
 * Snowmen are the "ExplorationItem<n>" objects ([obj+8] = name; eight a
 * mountain). The gap markers are challenge objects (ChallengeScriptedObject,
 * vtable 0x00361798; its test is the last slot, 0x001A2460, the same shape
 * with the sphere at [[obj+0xA4]+0x4C]). Their type is [obj+0xAC], the
 * number 0x001A1810 gives their name: 0x15 GapSparkleField (a gap's end),
 * 0x16-0x1F GapSparkle1-10 along the gap's path (the Gaps\Gap<n>.lua
 * points), 0x20-0x29 ProSparkle1-10. While one of these is tested, both
 * size limits are divided by the setting, so it is drawn that many times
 * further away; the frustum test and every other object are unchanged.
 * "always" drops the size limit for them altogether: a marker in the view
 * is drawn at any distance (the frustum's five planes have no far one).
 *
 * The snowman's model tests its parts once more while it draws: its render
 * (0x0023C450, thiscall, ret 4) calls the model's draw ([[obj+0x30]]+0x18,
 * 0x0015E1C0), and each group node in its tree (vtable 0x0035D5C0, draw
 * 0x0015EB80) puts its own sphere ([node+0x24], radius about 2) through the
 * same camera test (from 0x0015EBB8) before drawing its children. That test
 * is therefore also widened while a snowman draws; without it the snowman
 * passed but its parts were still cut at the original distance.
 * The level's fog would still hide a white snowman in white haze, so with
 * "always" a snowman is also drawn without fog: its render is bracketed by
 * two NO_OPERATION methods in D3D's push buffer that the toolkit's executor
 * reads as "fog off" and "fog back" (0x52460001 / 0x52460000).
 *
 * [Game] MarkerDistance=1 (default), 2, 4 or always: AMPED2_MARKER_DISTANCE,
 * row 4 of the Mods and Graphics screen, applies at once.
 * AMPED2_MARKER_PROBE=1 logs the first test of each sphere caller (return
 * address, centre, radius), the camera's planes once, and every visibility
 * change of the scripted objects with the depth of a marker.
 */
#define AMPED2_SIZE_LIMIT       0x00380F20u
#define AMPED2_SIZE_LIMIT_ALT   0x0036E894u

static int g_marker_test;                   /* a marker's test is running */

/* A player-made mountain's models (mountain.c; their names start with "REA_")
 * are as large as the mountain, so their centre is often behind the rider.
 * The size test divides by the centre's depth: negative there, "too small",
 * and all of it vanished half-way down (2026-12-23). They always pass. */
static int g_mountain_test;

static float g_marker_depth;                /* of the last marker tested */

static int amped2_marker_always(const char *e)
{
    return e && (e[0] | 0x20) == 'a';
}

/* The factor the size limits are divided by; 0 = no limit ("always").
 * Kept until the menu row changes it: this runs for every marker's size test,
 * and getenv searches the whole environment (1.5% of the game thread in ML1,
 * profile 2026-12-22). */
static float amped2_marker_scale(void)
{
    float v = g_marker_scale;
    if (v < 0.0f) {
        const char *e = getenv("AMPED2_MARKER_DISTANCE");
        if (amped2_marker_always(e)) {
            v = 0.0f;
        } else {
            v = (e && *e) ? (float)atof(e) : 1.0f;
            v = v < 1.0f ? 1.0f : v > 8.0f ? 8.0f : v;
        }
        g_marker_scale = v;
    }
    return v;
}

/* The setting as the menu row's value: Normal, Far, Very far, Always. */
static uint32_t amped2_marker_index(void)
{
    float f = amped2_marker_scale();
    return f == 0.0f ? 3 : f >= 3.0f ? 2 : f >= 1.5f ? 1 : 0;
}

static int amped2_marker_probe(void)
{
    static int on = -1;
    if (on < 0) {
        const char *e = getenv("AMPED2_MARKER_PROBE");
        on = e && *e && *e != '0';
    }
    return on;
}

static int amped2_name_starts(uint32_t name_va, const char *prefix)
{
    const char *n;
    size_t i;
    if (name_va < 0x10000u || name_va >= 0x08000000u)
        return 0;
    n = (const char *)XBOX_PTR(name_va);
    for (i = 0; prefix[i]; i++)
        if (n[i] != prefix[i])
            return 0;
    return 1;
}

extern void sub_001412B0_gen(void);

void sub_001412B0(void)
{
    float scale, a = 0, b = 0;
    uint32_t cam = MEM32(g_esp + 8);

    if (amped2_marker_probe()) {
        static uint32_t seen[64];
        static int nseen;
        uint32_t ret = MEM32(g_esp), sph = MEM32(g_ecx + 4);
        int k;
        for (k = 0; k < nseen && seen[k] != ret; k++)
            ;
        if (k == nseen && nseen < 64) {
            seen[nseen++] = ret;
            amped2_diag("[MARK] sphere test from %08X: %.1f %.1f %.1f r %.2f\n", ret,
                        MEMF(sph), MEMF(sph + 4), MEMF(sph + 8), MEMF(sph + 0xC));
        }
    }
    if (!g_marker_test || (scale = amped2_marker_scale()) == 1.0f) {
        sub_001412B0_gen();
        if (g_mountain_test)
            SET_LO8(g_eax, 1);
        return;
    }
    a = MEMF(AMPED2_SIZE_LIMIT);
    b = MEMF(AMPED2_SIZE_LIMIT_ALT);
    MEMF(AMPED2_SIZE_LIMIT) = scale > 0.0f ? a / scale : 0.0f;
    MEMF(AMPED2_SIZE_LIMIT_ALT) = scale > 0.0f ? b / scale : 0.0f;
    sub_001412B0_gen();
    MEMF(AMPED2_SIZE_LIMIT) = a;
    MEMF(AMPED2_SIZE_LIMIT_ALT) = b;
    if (amped2_marker_probe()) {
        /* The test leaves the sphere's world centre at 0x003E92F8; the
         * camera's position is at +0x80, its view direction at +0x70. */
        static int planes;
        int i;
        g_marker_depth = (MEMF(0x003E92F8) - MEMF(cam + 0x80)) * MEMF(cam + 0x70)
                       + (MEMF(0x003E92FC) - MEMF(cam + 0x84)) * MEMF(cam + 0x74)
                       + (MEMF(0x003E9300) - MEMF(cam + 0x88)) * MEMF(cam + 0x78);
        if (!planes++) {
            amped2_diag("[MARK] view dir %.3f %.3f %.3f\n", MEMF(cam + 0x70),
                        MEMF(cam + 0x74), MEMF(cam + 0x78));
            for (i = 0; i < 5; i++) {
                uint32_t pl = cam + 0x110 + 0x10 * (uint32_t)i;
                amped2_diag("[MARK] plane +%X: %.3f %.3f %.3f d %.1f\n", 0x110 + 0x10 * i,
                            MEMF(pl), MEMF(pl + 4), MEMF(pl + 8), MEMF(pl + 0xC));
            }
        }
    }
}

/* A visibility test (thiscall, ret) run with the marker flag set when the
 * object is a marker; the probe logs each change of its result. */
static void amped2_marker_vis(void (*gen)(void), int marker)
{
    uint32_t obj = g_ecx;

    g_marker_test = marker;
    gen();
    g_marker_test = 0;
    if (amped2_marker_probe()) {
        static uint32_t seen[512];
        static uint8_t last[512];
        static int nseen;
        int k;
        for (k = 0; k < nseen && seen[k] != obj; k++)
            ;
        if (k == nseen && nseen < 512) {
            seen[nseen++] = obj;
            last[k] = 2;
        }
        if (k < nseen && last[k] != LO8(g_eax)) {
            uint32_t n = MEM32(obj + 8);
            last[k] = LO8(g_eax);
            amped2_diag("[MARK] %08X %s%s -> %u (depth %.0f)\n", obj,
                        (n >= 0x10000u && n < 0x08000000u) ? (const char *)XBOX_PTR(n) : "?",
                        marker ? " (marker)" : "", LO8(g_eax),
                        marker ? g_marker_depth : 0.0f);
        }
    }
}

extern void sub_001B1BC0_gen(void);

void sub_001B1BC0(void)                     /* YetiScriptedObject */
{
    g_mountain_test = amped2_name_starts(MEM32(g_ecx + 8), "REA_");
    if (g_mountain_test)
        amped2_mountain_tilt(g_ecx);
    amped2_marker_vis(sub_001B1BC0_gen,
                      amped2_name_starts(MEM32(g_ecx + 8), "ExplorationItem"));
    g_mountain_test = 0;
}

extern void sub_001A2460_gen(void);

void sub_001A2460(void)                     /* ChallengeScriptedObject */
{
    uint32_t type = MEM32(g_ecx + 0xAC);
    amped2_marker_vis(sub_001A2460_gen, type >= 0x15 && type <= 0x29);
}

/* One method into D3D's push buffer, as the XDK's own writers do: the
 * device is [0x0032CEF8], [dev] the write pointer and [dev+4] the point
 * where 0x0031E940 (stdcall, its two arguments from [0x0032DDC4]) has to
 * make room first. */
extern void sub_0031E940(void);

static void amped2_pb_nop(uint32_t param)
{
    uint32_t dev = MEM32(0x0032CEF8), put, saved_eax = g_eax;

    if (!dev)
        return;
    put = MEM32(dev);
    if (put >= MEM32(dev + 4)) {
        uint32_t n = MEM32(0x0032DDC4);
        g_esp -= 4; MEM32(g_esp) = n;
        g_esp -= 4; MEM32(g_esp) = n >> 1;
        g_esp -= 4; MEM32(g_esp) = 0;       /* return address */
        sub_0031E940();                     /* ret 8 */
        put = g_eax;
    }
    MEM32(put) = 0x00040100u;               /* NO_OPERATION, one parameter */
    MEM32(put + 4) = param;
    MEM32(dev) = put + 8;
    g_eax = saved_eax;
}

extern void sub_0023C450_gen(void);
extern void sub_00099260(void);             /* vertex shader constants: eax first, edx how many */

static void amped2_model_light(uint32_t harmonics)
{
    uint32_t saved_eax = g_eax, saved_ecx = g_ecx, saved_edx = g_edx;

    g_eax = 0xB3;
    g_edx = 7;
    g_esp -= 4; MEM32(g_esp) = harmonics;
    g_esp -= 4; MEM32(g_esp) = 0;           /* return address */
    sub_00099260();
    g_esp += 4;
    g_eax = saved_eax; g_ecx = saved_ecx; g_edx = saved_edx;
}

void sub_0023C450(void)                     /* YetiScriptedObject render */
{
    uint32_t obj = g_ecx;
    int snowman = MEM8(obj + 0x9D)
               && amped2_name_starts(MEM32(obj + 8), "ExplorationItem");
    int fogless = snowman && amped2_marker_scale() == 0.0f;
    uint32_t esp = g_esp, light = (g_esp - 0x100) & ~15u;
    int lit;

    if (fogless)
        amped2_pb_nop(0x52460001u);
    g_marker_test = snowman;                /* its nodes' tests (0x0015EB80) */
    g_mountain_test = amped2_name_starts(MEM32(obj + 8), "REA_");
    lit = g_mountain_test && amped2_mountain_lit(obj, light);
    if (lit) {                              /* the return address and the argument stay on top */
        g_esp = light - 8;
        MEM32(g_esp) = MEM32(esp);
        MEM32(g_esp + 4) = MEM32(esp + 4);
        amped2_model_light(light);
    }
    sub_0023C450_gen();
    if (lit) {
        amped2_model_light(light + 112);
        g_esp += esp + 8 - light;
    }
    g_marker_test = g_mountain_test = 0;
    if (fogless)
        amped2_pb_nop(0x52460000u);         /* keeps the result in g_eax */
}

/* ── Text aspect in the 16:9 mode ─────────────────────────────
 * The GUI draws on a 640x480 canvas. A scene's root is Scale(W/640, H/480),
 * (2.0, 1.5) at 1280x720, so text not under an AspectCorrect anchor comes
 * out 1.33x too wide. Every string goes through Font2dStandardShader::Begin
 * (0x00248FF0, thiscall: ecx = shader, [esp+4] = text node, [esp+8] = world
 * with the node's scale folded in, ret 8), which hands the world matrix to
 * the GUI device (SetWorld, 0x00247D90: a copy at [0x0038CDFC]+0x10, applied
 * when the glyph batch is drawn). After it, a world whose x axis is longer
 * than its y axis by the screen's stretch gets its x axis scaled back, about
 * the node's alignment point, so layout and line breaks stay as they were.
 * Text under an AspectCorrect anchor is already uniform and is left alone.
 * Text node: +0x34 box left, +0x38 box right, +0x54 scale, +0x58 bits 0-2
 * alignment (0 left, 1 centre, 2 right). GUI (G = [0x0038CDF4]): +0x1380
 * and +0x1384 the screen size. ini [Display] TextAspect=0 turns it off;
 * AMPED2_TEXT_ASPECT_LOG=1 logs the first 400 strings' matrices, =<n> the
 * first n (in game, the menus before it use up 400). */
extern void sub_00248FF0_gen(void);

void sub_00248FF0(void)
{
    static int on = -1, log_left = -1;
    uint32_t node = MEM32(g_esp + 4), gui = MEM32(0x0038CDF4), w;
    float sw, sh, k, l0, l1, L, R, s, xa, t;
    unsigned align;
    int i;

    sub_00248FF0_gen();                     /* pops our return and the 2 args */
    if (on < 0) {
        const char *e = getenv("AMPED2_TEXT_ASPECT");
        on = !(e && *e == '0');
        e = getenv("AMPED2_TEXT_ASPECT_LOG");
        log_left = (e && *e && *e != '0') ? (atoi(e) > 1 ? atoi(e) : 400) : 0;
    }
    if ((!on && !log_left) || !gui || !node)
        return;
    sw = (float)MEM32(gui + 0x1380);
    sh = (float)MEM32(gui + 0x1384);
    if (sw <= 0.f || sh <= 0.f)
        return;
    k = (sh * 640.f) / (sw * 480.f);        /* 0.75 at 1280x720 */
    w = MEM32(0x0038CDFC) + 0x10;
    l0 = sqrtf(MEMF(w) * MEMF(w) + MEMF(w + 4) * MEMF(w + 4) + MEMF(w + 8) * MEMF(w + 8));
    l1 = sqrtf(MEMF(w + 16) * MEMF(w + 16) + MEMF(w + 20) * MEMF(w + 20) + MEMF(w + 24) * MEMF(w + 24));
    L = MEMF(node + 0x34); R = MEMF(node + 0x38); s = MEMF(node + 0x54);
    align = MEM8(node + 0x58) & 7;
    if (log_left > 0) {
        static uint32_t seen[512];
        uint32_t tag = node ^ ((uint32_t)(l0 > 0.f ? l1 / l0 * 100.f : 0.f) << 24), h = tag % 509;
        if (seen[h] != tag) {
            uint32_t d = MEM32(0x0038CDFC);
            seen[h] = tag;
            log_left--;
            fprintf(stderr, "  [TEXT] node %08X align %u s %.3f L %.1f R %.1f x %.3f y %.3f ratio %.3f"
                    " t %.1f %.1f | d50 %.3f %.3f %.3f %.3f d90 %.3f %.3f %.3f %.3f\n",
                    node, align, s, L, R, l0, l1, l0 > 0.f ? l1 / l0 : 0.f, MEMF(w + 0x30), MEMF(w + 0x34),
                    MEMF(d + 0x50), MEMF(d + 0x64), MEMF(d + 0x78), MEMF(d + 0x8C),
                    MEMF(d + 0x90), MEMF(d + 0xA4), MEMF(d + 0xB8), MEMF(d + 0xCC));
        }
    }
    if (!on || k > 0.99f)
        return;                             /* off, or a 4:3 screen */
    /* Stretched text is wider than tall: 0.75 for plain text, 0.96 for the
     * main menu's title (Gunship, drawn condensed to 0.78), and anything
     * between during a fly-in. Text under an AspectCorrect anchor was 1.0
     * or more on every menu screen logged (1.0, 1.29, 1.4, 1.5), so 0.98
     * splits them. The old cut at halfway (0.875) missed the titles (MAIN
     * MENU, CAREER, RIDE!) and narrowed the menu rows only at the end of
     * their fly-in, so they jumped. An A/B of both cuts into ML1 showed the
     * session menu, Challenges box and HUD unchanged. */
    if (l0 <= 0.f || l1 / l0 > 0.98f)
        return;                             /* already uniform */
    switch (align) {                        /* the anchor, in the node's unscaled units */
    case 0:  xa = s != 0.f ? L / s : 0.f; break;
    case 1:  xa = s != 0.f ? 0.5f * (L + R) / s : 0.f; break;
    case 2:  xa = s != 0.f ? R / s : 0.f; break;
    default: xa = 0.f;
    }
    t = (1.f - k) * xa;                     /* M' = T(-xa) Sx(k) T(xa) M, row vectors */
    for (i = 0; i < 4; i++) {
        MEMF(w + 0x30 + 4 * i) += t * MEMF(w + 4 * i);
        MEMF(w + 4 * i) *= k;
    }
}

/* ── Touch controls: is the rider in the air? ──────────────────────────
 *
 * On a touch screen A, B, X and Y stand in for the right stick (grabs) while
 * the rider is in the air (toolkit src/input/touch_input.h), so the toolkit
 * asks here at every press and frame.
 *
 * The player's CBoarder is at [0x00383A10]. Its state machine, at +0xC60,
 * starts with a table of CBoarderState objects and has the current index at
 * +0x10: 0 ground, 1 rail, 2 air (CAirState, vtable 0x00361000), 3 butter,
 * then crash, lip trick, start run, end run and director. The index alone
 * would call a pause menu opened in the air "in the air" and take A away
 * from it, so the update of the air state (vtable +0x20, sub_0019CAF0) has to
 * have run for the player just now too. */
#define AMPED2_PLAYER_VA    0x00383A10u
#define AMPED2_STATE_AIR    2u
extern void sub_0019CAF0(void);
extern void xbox_TouchSetFaceStick(int (*query)(void));
static volatile uint32_t s_air_tick;

static void amped2_air_update(void)
{
    if (MEM32(g_ecx + 4) == MEM32(AMPED2_PLAYER_VA))
        s_air_tick = GetTickCount() | 1u;
    sub_0019CAF0();
}

/* Asked from the event and render threads: only reads. */
static int amped2_rider_in_air(void)
{
    uint32_t tick = s_air_tick, rider, sm;
    static int trace = -1, last;
    int air = 0;

    if (tick && GetTickCount() - tick < 150u) {
        rider = MEM32(AMPED2_PLAYER_VA);
        sm = rider >= 0x10000u && rider < 0x03FF0000u ? MEM32(rider + 0xC60u) : 0;
        air = sm >= 0x10000u && sm < 0x03FF0000u && MEM32(sm + 0x10u) == AMPED2_STATE_AIR;
    }
    if (trace < 0)
        trace = getenv("AMPED2_TOUCH_TRACE") != NULL;
    if (trace && air != last) {
        fprintf(stderr, "  [TOUCH] the rider is %s\n", air ? "in the air" : "down");
        last = air;
    }
    return air;
}

void amped2_touch_init(void)
{
    xbox_TouchSetFaceStick(amped2_rider_in_air);
}


static void amped2_gui_mesh1(void);         /* "Wide and ultrawide screens" */
static void amped2_gui_mesh2(void);
static void amped2_gui_text(void);

/* ---- a custom run's goal lists -----------------------------------------
 *
 * A mountain has score and photo goals only. The card before a run also
 * counts the level's tricks, gaps and snowmen, and the pause menu's checklist
 * its sponsor, photo shoot, pro and legend goals; missing ones count as done.
 * Those rows are hidden the way the scripts' SetControlNodeInvisible does it
 * (sub_002190C0): the control's drawing node (+0x20), its vtable's +0x30,
 * with 0. The scenes are loaded again with every level, so an original run
 * has them back. */
static void amped2_vcall(uint32_t object, uint32_t slot)
{
    uint32_t va = MEM32(MEM32(object) + slot);
    recomp_func_t fn = recomp_lookup_manual(va);
    if (!fn)
        fn = recomp_lookup(va);
    g_ecx = object;
    if (fn)
        AMPED2_GCALL(fn);
}

static void amped2_control_hide(uint32_t control)
{
    uint32_t sa = g_eax, sc = g_ecx, sd = g_edx, sesp = g_esp;
    uint32_t node = control ? MEM32(control + 0x20) : 0;
    if (!node)
        return;
    g_esp -= 4; MEM32(g_esp) = 0;
    amped2_vcall(node, 0x30);
    g_esp = sesp;
    g_eax = sa; g_ecx = sc; g_edx = sd;
}

/* sub_000C5370: ecx = &String path, esi = &out, the scene pushed (stdcall);
 * the control comes back with a reference to give back. */
extern void sub_000C5370(void);
static void amped2_scene_hide(uint32_t scene, const char *path)
{
    uint32_t sa = g_eax, sb = g_ebx, sc = g_ecx, sd = g_edx, ss = g_esi, si = g_edi, sp = g_ebp;
    uint32_t sesp = g_esp, key = amped2_key_string(path), out, control;
    if (!scene || !key)
        return;
    g_esp -= 4;
    out = g_esp;
    MEM32(out) = 0;
    g_esp -= 4; MEM32(g_esp) = scene;
    g_ecx = key;
    g_esi = out;
    AMPED2_GCALL(sub_000C5370);
    control = MEM32(out);
    if (control)
        MEM32(control + 4) -= 1;            /* the scene still holds it */
    amped2_control_hide(control);
    g_esp = sesp;
    g_eax = sa; g_ebx = sb; g_ecx = sc; g_edx = sd; g_esi = ss; g_edi = si; g_ebp = sp;
}

/* The card's lines: score, photo, tricks, gaps, snowmen. Its scene comes
 * from its vtable's +0x28. Start-up (sub_00133DF0, thiscall, in its vtable)
 * and every step of its state machine (edi = the card, +0x9C = the state to
 * go to) may show them again. */
static void amped2_card_hide(uint32_t card)
{
    uint32_t sa = g_eax, sb = g_ebx, sc = g_ecx, sd = g_edx, ss = g_esi, si = g_edi, sp = g_ebp, sesp = g_esp;
    uint32_t scene;
    g_eax = 0;
    amped2_vcall(card, 0x28);
    scene = g_eax;
    g_esp = sesp;
    amped2_scene_hide(scene, "HUD_PreRun_Results_Type_A|Line_03");
    amped2_scene_hide(scene, "HUD_PreRun_Results_Type_A|Line_04");
    amped2_scene_hide(scene, "HUD_PreRun_Results_Type_A|Line_05");
    g_eax = sa; g_ebx = sb; g_ecx = sc; g_edx = sd; g_esi = ss; g_edi = si; g_ebp = sp;
}

extern void sub_00133450_gen(void);
extern void sub_00133DF0(void);
void sub_00133450(void)
{
    uint32_t card = g_edi, state = MEM32(card + 0x9C);
    sub_00133450_gen();
    if (state && amped2_mountain_on())
        amped2_card_hide(card);
}

static void amped2_card_start(void)
{
    uint32_t card = g_ecx;
    sub_00133DF0();
    if (amped2_mountain_on())
        amped2_card_hide(card);
}

/* The checklist's set-up (thiscall, vtable 0x00357AA8). Its list, at +0x3C,
 * has six entries (count +0x50): score, photo, sponsor, photo shoot, pro,
 * legend. The layout pass after the set-up shows as many rows as there are
 * entries, so two are left of them; they stay two when the menu is opened
 * again, so the set-up must not fill in the rest. The second page is
 * all tricks, gaps and snowmen, and the set-up leaves it out, arrows and all,
 * when the start point's type (+0x54) isn't Normal, 0; so it is lent
 * another. */
extern void sub_001102B0(void);
extern void sub_00110650_gen(void);

/* One row of the checklist: eax = menu, ecx = row, two pushed (ret 8). */
void sub_00110650(void)
{
    if (g_ecx >= 2 && amped2_mountain_on()) {
        g_esp += 12;
        return;
    }
    sub_00110650_gen();
}

static void amped2_checklist_setup(void)
{
    uint32_t menu = g_ecx, starts, start, type, list, i;
    if (!amped2_mountain_on()) {
        sub_001102B0();
        return;
    }
    starts = MEM32(MEM32(MEM32(0x003ACDC8u) + 0x24) + 0x58);
    i = MEM32(starts) < MEM32(starts + 0xC) ? MEM32(starts) : 0;
    start = MEM32(MEM32(starts + 8) + 4 * i);
    type = MEM32(start + 0x54);
    MEM32(start + 0x54) = 1;
    sub_001102B0();
    MEM32(start + 0x54) = type;
    list = MEM32(menu + 0x3C);
    if (list && MEM32(list + 0x50) > 2)
        MEM32(list + 0x50) = 2;
}

recomp_func_t recomp_lookup_manual(uint32_t xbox_va)
{
    /* A switch, so a miss (most indirect calls) costs a few compares in
     * a decision tree rather than one per override; this ran on every
     * indirect call and took 3% of the game thread (profile 2026-12-05). */
    switch (xbox_va) {
    case 0x00248FF0: return sub_00248FF0;  /* text aspect (vtable 0x0036E518) */
    case 0x00249B10: return amped2_gui_mesh1;       /* GUI mesh draw */
    case 0x0024A430: return amped2_gui_mesh2;       /* GUI mesh draw, layered */
    case 0x00249040: return amped2_gui_text;        /* GUI text: end of a string */
    case AMPED2_QUIT_FN_VA: return amped2_cmd_quit;
    case 0x001102B0: return amped2_checklist_setup;
    case 0x00133DF0: return amped2_card_start;
    case AMPED2_DEVCHAL_FN_VA: return amped2_cmd_devchal;
    case AMPED2_MTN_FN_VA: return amped2_cmd_mountain;
    case 0x0010BCB0: return amped2_droppoint_push;  /* drop-point screen: push */
    case 0x001022A0: return amped2_leave_main;      /* LaunchShellToMainMenu */
    case 0x0010FED0: return amped2_leave_eor;       /* EORLeaveMountain */
    case 0x0010FEA0: return amped2_leave_change;    /* EORChangeMountain */
    case 0x0010ED60: return amped2_leave_pause;     /* LeaveMountain (pause) */
    case 0x002194B0: return amped2_pushmenu;        /* GUI PushMenu */
    case 0x00018B40: return amped2_session_update;  /* level session update */
    case 0x0004A700: return amped2_challenges_load; /* level challenges: load */
    case 0x000F3640: return amped2_lua_getS;        /* luaL_loadbuffer's reader */
    case 0x00066890: return amped2_trace_reward;    /* challenge reward text */
    case 0x0010DA50: return amped2_rec_choose;      /* ChooseDropPoint() */
    case 0x0010F150: return amped2_rec_restart;     /* RestartChallenge() */
    case 0x0010FEE0: return amped2_rec_eor_restart; /* EORRestartChallenge() */
    case 0x0010F200: return amped2_rec_pause;       /* Pause() */
    case 0x0010F1C0: return amped2_rec_unpause;     /* Unpause() */
    case 0x0019CAF0: return amped2_air_update;      /* CAirState: update */
    case 0x00218140: return sub_00218140;  /* registers QuitGame */
    case 0x001EE6A0: return sub_001EE6A0;  /* Game Options: show */
    case 0x001EE7E0: return sub_001EE7E0;  /* Game Options: change */
    case 0x001ED950: return sub_001ED950;  /* Mods: show */
    case 0x001EDF30: return sub_001EDF30;  /* Mods: change */

    /*
     * TODO: Add your overrides here. Examples:
     *
     * if (xbox_va == 0x00012345) return traced_sub_00012345;
     * if (xbox_va == 0x00067890) return stub_00067890;
     * if (xbox_va == 0x000ABCDE) return fixed_sub_000ABCDE;
     */

    /* Native CRT replacements (defined above). Answered here so the calls,
     * which the recompiler routes through RECOMP_ICALL_SAFE, resolve without
     * a dispatch-table search. */
    case 0x00259000: return sub_00259000;  /* memmove */

    /* Wrappers. The generated dispatch table maps a wrapped function's VA to
     * its sub_X_gen body, so a function reached only through a pointer (like
     * the OOM handler below) would skip the wrapper without this. */
    case 0x0002B6C0: return sub_0002B6C0;  /* OOM handler */

    /* Hand copies in src/lua_probe.c (config/manual_functions.json). */
    case 0x000F37E0: return sub_000F37E0;  /* lua_pcall-shaped */
    case 0x000F24C0: return sub_000F24C0;  /* luaD_throw */
    case 0x00150E80: return sub_00150E80;
    case 0x000B1E20: return sub_000B1E20;  /* string-table lookup */  /* movie next-frame */

    default: break;
    }

    return (recomp_func_t)0;
}

/* ── ICALL failure logging ─────────────────────────────────── */

/*
 * Called when RECOMP_ICALL cannot resolve a target address.
 * This usually means one of:
 *   - A vtable dispatch to an address not in the dispatch table
 *   - A function pointer loaded from uninitialized or corrupt memory
 *   - A kernel thunk address that the bridge doesn't handle
 *
 * During early bring-up you will see many of these. Most are harmless
 * (the ICALL macro pops the dummy return address and continues).
 * Focus on the ones that cause crashes or incorrect behavior.
 */
/* src/coverage.c: kind 3 unimpl, 4 icall-unresolved, 5 icall-not-code. */
void amped2_coverage_note(int kind, uint32_t va);

void recomp_icall_fail_log(uint32_t va)
{
    amped2_coverage_note(4, va);
    fprintf(stderr, "[ICALL] Failed to resolve VA 0x%08X (total calls: %llu)\n",
            va, (unsigned long long)g_icall_count);

    /* Dump last 16 call targets from the ring buffer */
    fprintf(stderr, "  Recent ICALL targets:\n");
    for (int i = 0; i < 16; i++) {
        int idx = (g_icall_trace_idx - 16 + i) & 15;
        if (g_icall_trace[idx])
            fprintf(stderr, "    [%2d] 0x%08X\n", i, g_icall_trace[idx]);
    }
    fflush(stderr);
}

/* An indirect call whose target is not code: a null or wild function pointer.
 *
 * Skipping these is right -- calling a data address is worse -- but skipping
 * them *silently* is not. They almost always arrive inside a loop, so the
 * symptom is a hang with no output rather than a diagnosable null vtable call.
 *
 * Rate-limited per address: a spin can produce millions of these, and the
 * useful information is which addresses occur, not how often.
 */
void recomp_icall_not_code_log(uint32_t va)
{
    enum { SLOTS = 16 };
    static uint32_t seen[SLOTS];
    static uint64_t hits[SLOTS];
    static int count;
    int i;

    amped2_coverage_note(5, va);
    for (i = 0; i < count; i++)
        if (seen[i] == va)
            break;
    if (i == count) {
        if (count == SLOTS)
            return;
        seen[count] = va;
        hits[count] = 0;
        count++;
    }
    hits[i]++;
    /* Report at 1, 10, 100, 1000 ... rather than once. A single line says a
     * wild pointer was skipped; the progression says it is being skipped in a
     * loop, which is the difference between a curiosity and the reason the
     * title is hung. */
    {
        uint64_t n = hits[i];
        while (n >= 10 && n % 10 == 0)
            n /= 10;
        if (n != 1)
            return;
    }
    fprintf(stderr, "[ICALL] target 0x%08X is not code -- skipped %llu time(s) "
                    "(null or wild function pointer, at call #%llu)\n",
            va, (unsigned long long)hits[i],
            (unsigned long long)g_icall_count);
    fflush(stderr);
}

/* ── Untranslated instructions ───────────────────────────────────────────
 *
 * The lifter emits RECOMP_UNIMPL(text, va) at every instruction it has no
 * translation for, in place of the bare comment it used to leave. The
 * instruction is still a no-op; this only stops the omission being silent.
 * RECOMP_UNIMPL_TRAP=1 aborts at the first hit, at the guest address of the
 * cause rather than wherever the damage surfaces. */
#include <stdlib.h>

void recomp_unimpl(const char *text, uint32_t va)
{
    static int printed;
    const char *trap = getenv("RECOMP_UNIMPL_TRAP");
    int stop = trap && *trap && *trap != '0';

    amped2_coverage_note(3, va);
    if (printed < 50 || stop) {
        printed++;
        fprintf(stderr,
                "[UNIMPL] untranslated instruction REACHED: `%s` at 0x%08X"
                " (a no-op; set RECOMP_UNIMPL_TRAP=1 to stop here)\n",
                text, va);
        fflush(stderr);
    }
    if (stop) abort();
}

/*
 * 0x00255202: XAPI's disc-drive check, called once from the startup code
 * sub_002553DC. On the console it queries the DVD drive (\Device\CdRom0)
 * and compares the disc's media information with the XBE certificate; a
 * failure ends in sub_002550E6 -> sub_00252E25, a relaunch to the dashboard.
 *
 * The port has no disc drive: it runs from the files the player extracted
 * from their own disc, so there is nothing for this check to query. It is
 * answered with STATUS_SUCCESS here, with no IOCTLs sent, so the USA and
 * the European XBE start the same way (the two differ in how they use the
 * result, at 0x0025543A).
 */
void sub_00255202(void)
{
    g_eax = 0;   /* STATUS_SUCCESS */
    g_esp += 4;  /* ret */
}

/* DirectSound's DSP mailbox (sub_00292F33, a method; this in ecx). It copies
 * a command into the mailbox block, writes the command word at block + 0x810
 * and spins until the DSP clears it. The GP is a stub here, so the toolkit's
 * DSP ack clears it. The block is *(*(this + 8) + 0x10) and is contiguous
 * memory, so its address depends on every allocation before it: main.c used
 * to name it (0x8106C810), which holds for one allocation order only and
 * hung boot with RECOMP_GUEST_RAM_MB=128 and its upper-half test. Registered
 * from here instead, before the first command is posted. */
extern void sub_00292F33_gen(void);
extern void xbox_DspAckAdd(uint32_t va);

void sub_00292F33(void)
{
    static uint32_t known;
    uint32_t a = MEM32(g_ecx + 8);
    a = a ? MEM32(a + 0x10) : 0;
    a = a ? MEM32(a) : 0;
    if (a && a + 0x810 != known) {
        known = a + 0x810;
        xbox_DspAckAdd(known);
    }
    sub_00292F33_gen();
}

/* ── Wide and ultrawide screens (RECOMP_ASPECT, ini [Display] AspectRatio) ──
 *
 * The game's own widescreen mode renders 1280x720 at 16:9. For a wider
 * screen the frame keeps that size, but the 3D is drawn with a projection
 * as wide as the screen (the camera's aspect below) and the presenter
 * stretches the frame to that shape (xbox_AspectRatio in the toolkit's
 * presenters), so the world fills the screen at its true proportions with
 * more of it to the sides. The GUI (menus, HUD, text) is laid out for 16:9,
 * so its drawing is squeezed back by 16:9 over the screen's aspect about the
 * centre (SetWorld below): it stays at its own proportions, centred. What
 * reaches the 16:9 screen's edges is placed draw by draw ("The GUI's draws"
 * below): backgrounds fill the screen. Nothing changes at 16:9 or in the 4:3
 * mode. */
extern double xbox_AspectRatio(double window_aspect);   /* toolkit, kernel.h */

static int amped2_gui_is_169(void)
{
    uint32_t gui = MEM32(0x0038CDF4);
    float sw, sh;
    if (!gui)
        return 0;
    sw = (float)MEM32(gui + 0x1380);
    sh = (float)MEM32(gui + 0x1384);
    return sh > 0.f && sw / sh > 1.7f && sw / sh < 1.8f;
}

/*
 * 0x0015F810: the camera's update (eax = camera). When the dirty byte +0x170
 * is set it rebuilds the projection (vtable +0xC); +0x184 is the aspect,
 * which the camera setup writes as 16:9 (0x3FE38E39, at 0x001D85F3) or 4:3
 * (0x001D8618) for the video mode. A 16:9 aspect, or the wide one written
 * here before (the window's shape can change), becomes the screen's, and the
 * dirty byte makes the camera use it.
 */
extern void sub_0015F810_gen(void);
void sub_0015F810(void)
{
    static uint32_t s_wide_bits;            /* the aspect this wrote last */
    uint32_t cam = g_eax;
    double a = xbox_AspectRatio(0);         /* the window's shape if "window" */

    if (cam && a > 0) {
        uint32_t cur = MEM32(cam + 0x184), want;
        float f = (float)a;
        memcpy(&want, &f, 4);
        if ((cur == 0x3FE38E39u || (s_wide_bits && cur == s_wide_bits)) && cur != want) {
            MEM32(cam + 0x184) = want;
            MEM8(cam + 0x170) = 1;
            s_wide_bits = want;
        }
    }
    sub_0015F810_gen();
}

/*
 * 0x00247D90: the GUI device's SetWorld (thiscall: ecx the device
 * [0x0038CDFC], [esp+4] the world, ret 4), which copies the 4x4 world to
 * device +0x10 and sets +0x191; the glyph and quad batches use that copy.
 * On a wide screen the copy is squeezed horizontally by k = (16/9) / aspect
 * about the screen's centre: x' = k*x + (1-k)*cx, so every GUI element keeps
 * its 16:9 proportions once the frame is stretched to the screen.
 * AMPED2_WIDE_CX=<x> overrides the centre (the GUI's x where the screen's
 * middle is: 0, its world is centred).
 */
extern void sub_00247D90_gen(void);
void sub_00247D90(void)
{
    static float s_cx;
    static int s_cx_read;
    uint32_t dev = g_ecx;
    double a = xbox_AspectRatio(0);

    sub_00247D90_gen();
    if (!dev || a <= 0 || !amped2_gui_is_169())
        return;
    if (!s_cx_read) {
        const char *e = getenv("AMPED2_WIDE_CX");
        s_cx_read = 1;
        /* The GUI's world is centred: x runs from -W/2 to W/2 and its view
         * puts 0 in the middle of the screen. Measured: centre 640 put the
         * full-width career panel at 315-1275 of 1280, 320 at 235-1195, so
         * 0 is at 155-1115 -- the middle three quarters at 21:9. */
        s_cx = e && *e ? (float)atof(e) : 0.f;
    }
    {
        float k = (float)((16.0 / 9.0) / a), m[16];
        int r;
        memcpy(m, (const void *)XBOX_PTR(dev + 0x10), sizeof m);
        /* Row vectors (v * M): column 0 makes x. */
        for (r = 0; r < 3; r++)
            m[r * 4 + 0] *= k;
        m[12] = k * m[12] + (1.f - k) * s_cx * m[15];
        memcpy((void *)XBOX_PTR(dev + 0x10), m, sizeof m);
    }
}

/*
 * The GUI's draws on a wide screen. Everything the GUI puts on the screen goes
 * through a few functions, all reached by pointer only: two mesh draws
 * (0x00249B10 and 0x0024A430, ret 8, [esp+4] the mesh, [esp+8] its material)
 * and the glyph batch's end (0x00249040, thiscall). A mesh is +4 the vertex
 * stride, +8 the vertex count, +0x14 the vertices' physical address
 * (position first).
 *
 * The squeeze in SetWorld is right for what lies on the 16:9 screen, but not
 * at its edges: the title parks what it hides just outside them (the save
 * icon at 1.03-1.17, where 1 is the right edge; the media score with its
 * unfilled "{0}"), slides menus in from there, and draws backgrounds from
 * edge to edge. So each draw is placed by where it lands on the 16:9 screen:
 *   - from edge to edge, or the full height at an edge (backgrounds, film
 *     strips): no squeeze, so it covers the whole screen;
 *   - past an edge: moved out by the share of it that is past, so what was
 *     hidden still is, and what slides in comes from the screen's own edge;
 *   - a wide piece at an edge (the menu rows' bars, the mountain's picture):
 *     its outer end goes to the screen's edge as well.
 * Each rule sets in gradually, so nothing jumps while it moves.
 * AMPED2_WIDE_EDGES=0 turns this off. AMPED2_GUI_TRACE=<n> logs the first n
 * different draws with their place: -1 to 1 across the 16:9 screen.
 */
extern void sub_00249B10(void);
extern void sub_0024A430(void);
extern void sub_00249040(void);
extern void sub_00248190(void);

typedef struct { float x0, x1, y0, y1; } amped2_gui_box;

static float amped2_ramp(float v, float from, float to)
{
    v = (v - from) / (to - from);
    return v < 0.f ? 0.f : v > 1.f ? 1.f : v;
}

/* Where n vertices land on the squeezed screen (-1 to 1), through the
 * device's world * view * projection (+0x110, made current here). */
static int amped2_gui_bounds(uint32_t va, uint32_t stride, uint32_t n, amped2_gui_box *b)
{
    uint32_t dev = MEM32(0x0038CDFC), i;
    float m[16];

    if (!dev || !n || n > 4096)
        return 0;
    if (MEM8(dev + 0x191)) {
        uint32_t eax = g_eax, ecx = g_ecx, edx = g_edx, esi = g_esi;
        g_esi = dev;
        g_esp -= 4; MEM32(g_esp) = 0;
        sub_00248190();
        g_eax = eax; g_ecx = ecx; g_edx = edx; g_esi = esi;
    }
    memcpy(m, (const void *)XBOX_PTR(dev + 0x110), sizeof m);
    b->x0 = b->y0 = 1e30f;
    b->x1 = b->y1 = -1e30f;
    for (i = 0; i < n; i++, va += stride) {
        float x = MEMF(va), y = MEMF(va + 4), z = MEMF(va + 8);
        float w = x * m[3] + y * m[7] + z * m[11] + m[15], cx, cy;
        if (!(w > 1e-6f))
            return 0;                       /* behind the view: leave it alone */
        cx = (x * m[0] + y * m[4] + z * m[8] + m[12]) / w;
        cy = (x * m[1] + y * m[5] + z * m[9] + m[13]) / w;
        if (cx < b->x0) b->x0 = cx;
        if (cx > b->x1) b->x1 = cx;
        if (cy < b->y0) b->y0 = cy;
        if (cy > b->y1) b->y1 = cy;
    }
    return 1;
}

/* The placement as x' = a * x + b on the squeezed screen; 0 = as it is. The
 * box is on the squeezed screen, k the squeeze. */
static int amped2_gui_place(const amped2_gui_box *box, float k, int text, float *a, float *b)
{
    float x0 = box->x0 / k, x1 = box->x1 / k, w = x1 - x0, full, l, r, n0, n1;

    *a = 1.f; *b = 0.f;
    if (x0 >= -0.98f && x1 <= 0.98f && !(w < 0.02f && box->y0 < -0.9f && box->y1 > 0.9f))
        return 0;                           /* on the screen, off its edges */
    if (!text) {
        if (box->y0 < -0.9f && box->y1 > 0.9f && (x0 < -0.98f || x1 > 0.98f || w < 0.02f))
            full = 1.f;
        else
            full = amped2_ramp(-x0 < x1 ? -x0 : x1, 0.98f, 0.995f);
        if (full > 0.f) {
            *a = 1.f + full * (1.f / k - 1.f);
            return 1;
        }
    }
    if (!(w > 1e-5f))
        return 0;
    l = amped2_ramp(-1.f - x0, 0.f, w);     /* the share past each edge */
    r = amped2_ramp(x1 - 1.f, 0.f, w);
    n0 = k * x0 + (1.f - k) * (r - l);
    n1 = k * x1 + (1.f - k) * (r - l);
    if (!text && w > 0.3f) {                /* the outer end to the edge */
        if (n0 > x0)
            n0 += (x0 - n0) * amped2_ramp(-x0, 0.98f, 0.995f);
        if (n1 < x1)
            n1 += (x1 - n1) * amped2_ramp(x1, 0.98f, 0.995f);
    }
    *a = (n1 - n0) / (k * w);
    *b = n0 - *a * k * x0;
    return 1;
}

/* Run one GUI draw placed for the wide screen. */
static void amped2_gui_draw(void (*gen)(void), int which, uint32_t va, uint32_t stride,
                            uint32_t n, uint32_t mat)
{
    static int trace = -1, on;
    uint32_t dev = MEM32(0x0038CDFC);
    double aspect = xbox_AspectRatio(0);
    float k, a, b, world[16];
    amped2_gui_box box;
    int moved = 0;

    if (trace < 0) {
        const char *e = getenv("AMPED2_WIDE_EDGES");
        on = !(e && *e == '0');
        e = getenv("AMPED2_GUI_TRACE");
        trace = e ? atoi(e) : 0;
    }
    if (aspect <= 0 || !dev || !amped2_gui_is_169() || !amped2_gui_bounds(va, stride, n, &box)) {
        gen();
        return;
    }
    k = (float)((16.0 / 9.0) / aspect);
    if (trace > 0) {
        static uint32_t seen[4096];
        uint32_t tag = va * 31u ^ mat ^ ((uint32_t)(int)(box.x0 / k * 20.f) << 8)
                     ^ ((uint32_t)(int)(box.y0 * 20.f) << 20), h = tag % 4093u;
        if (seen[h] != tag) {
            seen[h] = tag;
            trace--;
            fprintf(stderr, "  [GUI] fn%d mesh %08X mat %08X n %u x %.3f %.3f y %.3f %.3f\n",
                    which, va, mat, n, box.x0 / k, box.x1 / k, box.y0, box.y1);
        }
    }
    if (on && amped2_gui_place(&box, k, which == 3, &a, &b)) {
        /* clip x' = a * x + b * w, as a change of the world's column 0. The
         * view * projection (+0xD0) makes clip x from world x alone and an
         * offset, and clip w from world z and an offset. */
        uint32_t vp = dev + 0xD0;
        float p = MEMF(vp), t = MEMF(vp + 0x30), wz = MEMF(vp + 0x2C), w0 = MEMF(vp + 0x3C), m[16];
        if (p != 0.f) {
            int r;
            memcpy(world, (const void *)XBOX_PTR(dev + 0x10), sizeof world);
            memcpy(m, world, sizeof m);
            for (r = 0; r < 4; r++)
                m[r * 4] = a * m[r * 4] + b * wz / p * m[r * 4 + 2]
                         + ((a - 1.f) * t + b * w0) / p * m[r * 4 + 3];
            memcpy((void *)XBOX_PTR(dev + 0x10), m, sizeof m);
            MEM8(dev + 0x191) = 1;
            moved = 1;
        }
    }
    gen();
    if (moved) {                            /* the next draw may share the world */
        memcpy((void *)XBOX_PTR(dev + 0x10), world, sizeof world);
        MEM8(dev + 0x191) = 1;
    }
}

static void amped2_gui_mesh(void (*gen)(void), int which)
{
    uint32_t mesh = MEM32(g_esp + 4), stride = MEM32(mesh + 4), data = MEM32(mesh + 0x14);

    if (!data || stride < 12 || stride > 256)
        gen();
    else
        amped2_gui_draw(gen, which, (data & 0x0FFFFFFFu) | 0x80000000u, stride,
                        MEM32(mesh + 8), MEM32(g_esp + 8));
}

static void amped2_gui_mesh1(void) { amped2_gui_mesh(sub_00249B10, 1); }
static void amped2_gui_mesh2(void) { amped2_gui_mesh(sub_0024A430, 2); }

/* The end of a string: +8 counts the nested Begins, and the last End draws
 * the +0x10 vertices batched at 0x003A8208, 0x18 bytes each. */
static void amped2_gui_text(void)
{
    if (MEM32(g_ecx + 8) == 1 && MEM32(g_ecx + 0x10))
        amped2_gui_draw(sub_00249040, 3, 0x003A8208u, 0x18, MEM32(g_ecx + 0x10), g_ecx);
    else
        sub_00249040();
}
