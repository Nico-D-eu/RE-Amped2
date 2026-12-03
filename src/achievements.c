/*
 * Achievements and leaderboards for RecompLauncher (Recomp Achievements).
 *
 * RecompLauncher's developer hub takes RE-Amped2's list as memory rules
 * (RetroAchievements conditions, checked by the SDK every tick). The rules
 * don't read the Xbox's memory: the SDK's read callback answers from a small
 * table of the game's own, filled from the career save (the layout is below,
 * at s_mem; the rules are content/recomplauncher/achievements.json). The
 * game also fires named events (docs/achievements.md), for an events list.
 * Started outside RecompLauncher (no RL_SESSION), the thread stops at once
 * and nothing else happens.
 *
 * Everything comes from the career save, which Amped 2 writes as plain Lua
 * tables in UDATA\4d530041\<profile>\ whenever it saves:
 *   <L>_Progress.lua  each challenge of a level and its State: ProChal1-3,
 *                     MediaScore1-3 (photo score), LegendChal,
 *                     OwnTheMountain* (all Complete: the mountain is owned)
 *   Career.progress   BestRankInEvent1-4 (Event 1-4: BR1 AU1 BR3 BK2)
 *   Career.records    <L>HighScore, <L>MediaScore (the level's best)
 *   Career.boarder    WorldRank
 * A new career keeps the disc's compiled Progress files until the game
 * first writes its own; those read as no progress.
 *
 * A thread looks at the save folders every two seconds (file times and
 * sizes only) and reads a career again once it changed and has been still
 * for a check. What a career held when the game started counts as earned
 * earlier: on its first save, rl_ach_save_loaded() goes out and the table
 * shows the career as it was at the start (unlocks the launcher keeps as
 * Casual); a minute later it shows today's, so what was earned in play
 * isn't taken for part of the load. Each event goes out once a session.
 *
 * AMPED2_ACH_TRACE=1 prints every event and score to stderr, with or
 * without the launcher (testing the rules against a copy of a save).
 */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>

#include "host.h"

#if defined(_WIN32)
#include <windows.h>
#else
#include <dirent.h>
#include <pthread.h>
#include <time.h>
#endif

#if defined(AMPED2_HAVE_RL_ACHIEVEMENTS)
#include <rl_achievements.h>
#else
/* Built without the SDK (tools/fetch_rl_achievements.py was not run): no
 * launcher to talk to, so only the trace works. */
typedef uint32_t (*rl_ach_read_fn)(uint32_t, uint8_t *, uint32_t, void *);
static int rl_ach_init(const char *c, rl_ach_read_fn r, void *u) { (void)c; (void)r; (void)u; return 0; }
static void rl_ach_set_info(const char *g, const char *v) { (void)g; (void)v; }
static void rl_ach_frame(void) {}
static void rl_ach_event(const char *n) { (void)n; }
static void rl_ach_presence(const char *t) { (void)t; }
static void rl_ach_save_loaded(void) {}
#endif

#define TITLE_DIR "4d530041"
#define MAX_PROFILES 64
#define NUM_MOUNTAINS 10
#define NUM_EVENTS 4

/* The ten mountains, in career order. Leaderboards (the list's ids):
 * 101-110 high score, 201-210 photo (media) score; best trick has none yet:
 * the save keeps only the career's best trick, not each level's. */
static const char *const k_mountains[NUM_MOUNTAINS] = {
    "ML1", "BK1", "BR2", "HD2", "LX1", "AU2", "NZ1", "ML2", "BR4", "LX2"
};

/* What a career holds, as the achievements see it. */
typedef struct {
    int valid;
    int owned, pro, photo, legend;             /* counts over the ten mountains */
    int event_rank[NUM_EVENTS];                /* 0 = not ridden */
    int world_rank;                            /* 0 = unknown */
    int32_t high[NUM_MOUNTAINS], media[NUM_MOUNTAINS];
} career_t;

typedef struct {
    char id[24];
    uint64_t sig;          /* file times and sizes when last looked at */
    int pending;           /* changed, waiting for the files to settle */
    career_t start;        /* as it was when the game started */
    int earlier_sent;      /* save_loaded and the earlier unlocks went out */
} profile_t;

static profile_t s_prof[MAX_PROFILES];
static int s_nprof;
static char s_udata[512];
static int s_trace, s_connected;

/* The table the hub's memory rules read (achievements.json): addresses as
 * the rules give them, all the game's own numbers, little-endian.
 *   0x00  mountains owned (0-10)    0x01  pro challenges beaten (0-30)
 *   0x02  photo score challenges    0x03  legendary challenges (0-10)
 *   0x04-0x07  best rank in Event 1-4 (0 = not ridden)
 *   0x08  world rank (0 = not known yet)
 *   0x20-0x29  1 for a few ticks: a new high-score record on mountain 1-10
 *   0x30-0x39  the same for the photo score
 *   0x100 + 4*i  high score of mountain i+1 (32-bit)
 *   0x140 + 4*i  photo score of mountain i+1 (32-bit)
 * Mountains in k_mountains order. A leaderboard starts and submits on its
 * flag and takes the score as its value. Only the SDK's thread (ach_thread)
 * reads and writes it. */
#define MEM_SIZE 0x200
#define MEM_HIGH_FLAG 0x20
#define MEM_PHOTO_FLAG 0x30
#define MEM_HIGH 0x100
#define MEM_PHOTO 0x140
static uint8_t s_mem[MEM_SIZE];
static int s_flag_ticks;                 /* ticks until the record flags clear */
static career_t s_later;                 /* shown when s_later_ticks runs out */
static int s_later_ticks;

static uint32_t mem_read(uint32_t address, uint8_t *buffer, uint32_t num_bytes, void *ud)
{
    (void)ud;
    if (address >= MEM_SIZE)
        return 0;
    if (num_bytes > MEM_SIZE - address)
        num_bytes = MEM_SIZE - address;
    memcpy(buffer, s_mem + address, num_bytes);
    return num_bytes;
}

static uint32_t mem_get32(uint32_t a)
{
    return (uint32_t)s_mem[a] | (uint32_t)s_mem[a + 1] << 8 | (uint32_t)s_mem[a + 2] << 16 |
           (uint32_t)s_mem[a + 3] << 24;
}

static void mem_put32(uint32_t a, uint32_t v)
{
    s_mem[a] = (uint8_t)v;
    s_mem[a + 1] = (uint8_t)(v >> 8);
    s_mem[a + 2] = (uint8_t)(v >> 16);
    s_mem[a + 3] = (uint8_t)(v >> 24);
}

static uint8_t clamp8(int v) { return (uint8_t)(v < 0 ? 0 : v > 255 ? 255 : v); }

/* A career into the table; a score above the one shown raises its flag. */
static void mem_show(const career_t *c, const char *why)
{
    int i, flagged = 0;
    s_mem[0] = clamp8(c->owned);
    s_mem[1] = clamp8(c->pro);
    s_mem[2] = clamp8(c->photo);
    s_mem[3] = clamp8(c->legend);
    for (i = 0; i < NUM_EVENTS; i++)
        s_mem[4 + i] = clamp8(c->event_rank[i]);
    s_mem[8] = clamp8(c->world_rank);
    for (i = 0; i < NUM_MOUNTAINS; i++) {
        if (c->high[i] > 0 && (uint32_t)c->high[i] > mem_get32(MEM_HIGH + 4 * i)) {
            mem_put32(MEM_HIGH + 4 * i, (uint32_t)c->high[i]);
            s_mem[MEM_HIGH_FLAG + i] = 1;
            flagged = 1;
        }
        if (c->media[i] > 0 && (uint32_t)c->media[i] > mem_get32(MEM_PHOTO + 4 * i)) {
            mem_put32(MEM_PHOTO + 4 * i, (uint32_t)c->media[i]);
            s_mem[MEM_PHOTO_FLAG + i] = 1;
            flagged = 1;
        }
    }
    if (flagged)
        s_flag_ticks = 3;
    if (s_trace)
        fprintf(stderr, "  [ACH] table (%s): owned %d, pro %d, photo %d, legend %d, events %d/%d/%d/%d, rank %d%s\n",
                why, c->owned, c->pro, c->photo, c->legend, c->event_rank[0], c->event_rank[1],
                c->event_rank[2], c->event_rank[3], c->world_rank, flagged ? ", new records flagged" : "");
}

/* Event names sent this session. */
static char s_sent[64][32];
static int s_nsent;

/* ---- reading the save ------------------------------------------------ */

static char *read_file(const char *path, size_t *len)
{
    FILE *f = fopen(path, "rb");
    char *buf;
    long n;
    if (!f)
        return NULL;
    fseek(f, 0, SEEK_END);
    n = ftell(f);
    fseek(f, 0, SEEK_SET);
    if (n < 0 || n > (8 << 20) || !(buf = (char *)malloc((size_t)n + 1))) {
        fclose(f);
        return NULL;
    }
    n = (long)fread(buf, 1, (size_t)n, f);
    fclose(f);
    buf[n] = 0;
    if (len)
        *len = (size_t)n;
    /* The disc's compiled default (a new career): no progress in it. */
    if (n >= 4 && !memcmp(buf, "\x1bLua", 4)) {
        free(buf);
        return NULL;
    }
    return buf;
}

static void profile_path(char *out, size_t size, const char *prof, const char *file)
{
    snprintf(out, size, "%s%c%s%c%s", s_udata, HOST_SEP, prof, HOST_SEP, file);
}

/* "\n\t<key> = <int>," at the top level of a table. */
static int find_int(const char *text, const char *key, int *out)
{
    char pat[64];
    const char *p;
    snprintf(pat, sizeof pat, "\n\t%s = ", key);
    if (!text || !(p = strstr(text, pat)))
        return 0;
    *out = atoi(p + strlen(pat));
    return 1;
}

/* A level's Progress.lua: each top-level entry ("\t<Name> = ") and its own
 * State ("\t\tState = \"...\""), the first one inside it. */
typedef struct {
    int pro, photo, legend;
    int otm_total, otm_done;
} level_t;

static int done_state(const char *s)
{
    /* Locked, New, Available: not yet. Complete, or Improve (won, and the
     * challenge's StateOnComplete is to beat it again). */
    return !strncmp(s, "\"Complete\"", 10) || !strncmp(s, "\"Improve\"", 9);
}

static void read_level(const char *text, level_t *lv)
{
    const char *p = text;
    char name[48] = "";
    int have_state = 1;
    memset(lv, 0, sizeof *lv);
    while (p && *p) {
        const char *eol = strchr(p, '\n');
        size_t n = eol ? (size_t)(eol - p) : strlen(p);
        if (n > 2 && p[0] == '\t' && p[1] != '\t' && p[1] != '{' && p[1] != '}') {
            size_t k = 0;
            while (k + 1 < n && k < sizeof name - 1 && p[1 + k] != ' ')
                name[k] = p[1 + k], k++;
            name[k] = 0;
            have_state = 0;
        } else if (!have_state && n > 12 && !strncmp(p, "\t\tState = ", 10)) {
            const char *v = p + 10;
            int won = done_state(v);
            have_state = 1;
            if (!strncmp(name, "ProChal", 7) && name[7] >= '1' && name[7] <= '3' && !name[8])
                lv->pro += won;
            else if (!strncmp(name, "MediaScore", 10) && name[10] >= '1' && name[10] <= '3' && !name[11])
                lv->photo += won;
            else if (!strcmp(name, "LegendChal"))
                lv->legend += won;
            else if (!strncmp(name, "OwnTheMountain", 14)) {
                lv->otm_total++;
                lv->otm_done += !strncmp(v, "\"Complete\"", 10);
            }
        }
        p = eol ? eol + 1 : NULL;
    }
}

static void read_career(const char *prof, career_t *c)
{
    char path[640], key[32];
    char *t;
    int i, v;
    memset(c, 0, sizeof *c);
    for (i = 0; i < NUM_MOUNTAINS; i++) {
        level_t lv;
        snprintf(key, sizeof key, "%s_Progress.lua", k_mountains[i]);
        profile_path(path, sizeof path, prof, key);
        if (!(t = read_file(path, NULL)))
            continue;
        for (char *q = t; *q; q++)       /* CRLF: the game writes DOS lines */
            if (*q == '\r')
                *q = ' ';
        read_level(t, &lv);
        free(t);
        c->valid = 1;
        c->pro += lv.pro;
        c->photo += lv.photo;
        c->legend += lv.legend;
        c->owned += lv.otm_total > 0 && lv.otm_done == lv.otm_total;
    }
    profile_path(path, sizeof path, prof, "Career.progress");
    if ((t = read_file(path, NULL)) != NULL) {
        for (i = 0; i < NUM_EVENTS; i++) {
            snprintf(key, sizeof key, "BestRankInEvent%d", i + 1);
            if (find_int(t, key, &v))
                c->event_rank[i] = v;
        }
        free(t);
    }
    profile_path(path, sizeof path, prof, "Career.records");
    if ((t = read_file(path, NULL)) != NULL) {
        for (i = 0; i < NUM_MOUNTAINS; i++) {
            snprintf(key, sizeof key, "%sHighScore", k_mountains[i]);
            if (find_int(t, key, &v))
                c->high[i] = v;
            snprintf(key, sizeof key, "%sMediaScore", k_mountains[i]);
            if (find_int(t, key, &v))
                c->media[i] = v;
        }
        free(t);
    }
    profile_path(path, sizeof path, prof, "Career.boarder");
    if ((t = read_file(path, NULL)) != NULL) {
        if (find_int(t, "WorldRank", &v))
            c->world_rank = v;
        free(t);
    }
}

/* ---- events ---------------------------------------------------------- */

/* Every event the career has earned, into names[]. */
static int earned(const career_t *c, char names[][32], int max)
{
    static const int owned_at[] = { 2, 5, 10 }, pro_at[] = { 10, 20, 30 },
                     legend_at[] = { 3, 5, 10 };
    int n = 0, i;
#define ADD(...) do { if (n < max) snprintf(names[n++], 32, __VA_ARGS__); } while (0)
    if (!c->valid)
        return 0;
    for (i = 0; i < 3; i++) {
        if (c->owned >= owned_at[i]) ADD("own_mountains_%d", owned_at[i]);
        if (c->pro >= pro_at[i]) ADD("pro_challenges_%d", pro_at[i]);
        if (c->photo >= pro_at[i]) ADD("photo_challenges_%d", pro_at[i]);
        if (c->legend >= legend_at[i]) ADD("legend_challenges_%d", legend_at[i]);
    }
    for (i = 0; i < NUM_EVENTS; i++)
        if (c->event_rank[i] == 1)
            ADD("event%d_first", i + 1);
    if (c->world_rank == 1)
        ADD("world_rank_1");
#undef ADD
    return n;
}

static int sent(const char *name)
{
    int i;
    for (i = 0; i < s_nsent; i++)
        if (!strcmp(s_sent[i], name))
            return 1;
    return 0;
}

static void fire(const char *name, const char *why)
{
    if (sent(name))
        return;
    if (s_nsent < (int)(sizeof s_sent / sizeof s_sent[0]))
        snprintf(s_sent[s_nsent++], sizeof s_sent[0], "%s", name);
    rl_ach_event(name);
    if (s_trace)
        fprintf(stderr, "  [ACH] event %s (%s)\n", name, why);
}

static int in_list(char names[][32], int n, const char *name)
{
    int i;
    for (i = 0; i < n; i++)
        if (!strcmp(names[i], name))
            return 1;
    return 0;
}

/* A career the game just wrote: what is new since the game started, then
 * (once) what it already had. */
static void career_saved(profile_t *p)
{
    career_t now;
    char had[32][32], has[32][32], text[96];
    int nhad, nhas, i;
    read_career(p->id, &now);
    if (!now.valid)
        return;
    nhad = earned(&p->start, had, 32);
    nhas = earned(&now, has, 32);
    for (i = 0; i < nhas; i++)
        if (!in_list(had, nhad, has[i]))
            fire(has[i], "new");
    if (!p->earlier_sent && (nhad > 0 || p->start.valid)) {
        /* The career had progress before this session: that loads first
         * (Casual), today's a minute later. */
        p->earlier_sent = 1;
        rl_ach_save_loaded();
        if (s_trace)
            fprintf(stderr, "  [ACH] career %s: earlier progress follows (save_loaded)\n", p->id);
        for (i = 0; i < nhad; i++)
            if (in_list(has, nhas, had[i]))
                fire(had[i], "earlier");
        mem_show(&p->start, "earlier");
        s_later = now;
        s_later_ticks = 60 * 60;
    } else if (s_later_ticks > 0) {
        s_later = now;                  /* still waiting: show the newest then */
    } else {
        p->earlier_sent = 1;
        mem_show(&now, "saved");
    }
    snprintf(text, sizeof text, "World rank #%d, %d of 10 mountains owned",
             now.world_rank > 0 ? now.world_rank : 250, now.owned);
    rl_ach_presence(text);
    if (s_trace)
        fflush(stderr);
}

/* ---- watching the save folders --------------------------------------- */

static uint64_t file_sig(const char *prof, const char *file)
{
    char path[640];
    struct stat st;
    profile_path(path, sizeof path, prof, file);
    if (stat(path, &st) != 0)
        return 0;
    return (uint64_t)st.st_mtime * 1000003u + (uint64_t)st.st_size;
}

static uint64_t profile_sig(const char *prof)
{
    static const char *const career[] = { "Career.progress", "Career.records", "Career.boarder" };
    char name[32];
    uint64_t s = 0;
    int i;
    for (i = 0; i < 3; i++)
        s = s * 31 + file_sig(prof, career[i]);
    for (i = 0; i < NUM_MOUNTAINS; i++) {
        snprintf(name, sizeof name, "%s_Progress.lua", k_mountains[i]);
        s = s * 31 + file_sig(prof, name);
    }
    return s;
}

static profile_t *profile_get(const char *id, int at_start)
{
    int i;
    for (i = 0; i < s_nprof; i++)
        if (!strcmp(s_prof[i].id, id))
            return &s_prof[i];
    if (s_nprof >= MAX_PROFILES)
        return NULL;
    profile_t *p = &s_prof[s_nprof++];
    memset(p, 0, sizeof *p);
    snprintf(p->id, sizeof p->id, "%.23s", id);   /* profile folders are 12 hex digits */
    p->sig = profile_sig(id);
    if (at_start)               /* a career made during the session starts empty */
        read_career(id, &p->start);
    return p;
}

static void look(int at_start)
{
    int i;
#if defined(_WIN32)
    WIN32_FIND_DATAA fd;
    char pat[640];
    HANDLE h;
    snprintf(pat, sizeof pat, "%s\\*", s_udata);
    h = FindFirstFileA(pat, &fd);
    if (h != INVALID_HANDLE_VALUE) {
        do {
            if ((fd.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) && fd.cFileName[0] != '.')
                profile_get(fd.cFileName, at_start);
        } while (FindNextFileA(h, &fd));
        FindClose(h);
    }
#else
    DIR *d = opendir(s_udata);
    struct dirent *e;
    if (d) {
        while ((e = readdir(d)) != NULL)
            if (e->d_name[0] != '.' && strlen(e->d_name) < 24)
                profile_get(e->d_name, at_start);
        closedir(d);
    }
#endif
    if (at_start)
        return;
    for (i = 0; i < s_nprof; i++) {
        profile_t *p = &s_prof[i];
        uint64_t sig = profile_sig(p->id);
        if (sig != p->sig) {            /* being written: wait for it to settle */
            p->sig = sig;
            p->pending = 1;
        } else if (p->pending) {
            p->pending = 0;
            career_saved(p);
        }
    }
}

static void sleep_ms(int ms)
{
#if defined(_WIN32)
    Sleep((DWORD)ms);
#else
    struct timespec ts = { ms / 1000, (long)(ms % 1000) * 1000000L };
    nanosleep(&ts, NULL);
#endif
}

#if defined(_WIN32)
static DWORD WINAPI ach_thread(LPVOID arg)
#else
static void *ach_thread(void *arg)
#endif
{
    unsigned tick = 0;
    (void)arg;
    look(1);
    if (s_trace) {
        fprintf(stderr, "  [ACH] watching %s (%d careers), launcher %s\n", s_udata, s_nprof,
                s_connected ? "connected" : "not connected");
        fflush(stderr);
    }
    for (;;) {
        /* The SDK's frame counter, at about 60 a second whatever the game's
         * frame rate; it also reads the launcher's messages. */
        rl_ach_frame();
        if (s_flag_ticks > 0 && --s_flag_ticks == 0)
            memset(s_mem + MEM_HIGH_FLAG, 0, 0x20);    /* both flag rows */
        if (s_later_ticks > 0 && --s_later_ticks == 0)
            mem_show(&s_later, "now");
        if (++tick % 120 == 0)
            look(0);
        sleep_ms(16);
    }
#if defined(_WIN32)
    return 0;
#else
    return NULL;
#endif
}

/* From main.c once the game folder is known. version: the build's. */
void amped2_achievements_start(const char *version)
{
    const char *hdd = getenv("RECOMP_HDD_DIR");
    const char *t = getenv("AMPED2_ACH_TRACE");
    s_trace = t && *t && *t != '0';
    rl_ach_set_info("re-amped2", version);
    s_connected = rl_ach_init("xbox", mem_read, NULL);
    if (!s_connected && !s_trace)
        return;
    snprintf(s_udata, sizeof s_udata, "%s%cUDATA%c" TITLE_DIR,
             hdd && *hdd ? hdd : "game", HOST_SEP, HOST_SEP);
#if defined(_WIN32)
    {
        HANDLE h = CreateThread(NULL, 0, ach_thread, NULL, 0, NULL);
        if (h) {
            SetThreadPriority(h, THREAD_PRIORITY_BELOW_NORMAL);
            CloseHandle(h);
        }
    }
#else
    {
        pthread_t th;
        if (pthread_create(&th, NULL, ach_thread, NULL) == 0)
            pthread_detach(th);
    }
#endif
}
