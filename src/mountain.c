/*
 * mountain.c - player-made mountains: things to ride on top of the disc's.
 *
 * The menu's CUSTOM CREATED RUNS list starts one (StartMountain in
 * recomp_manual.c); until the menu comes back it is the only one there is,
 * and the disc's own runs have none. A run on it can't change the career:
 * see amped2_mountain_career.
 *
 * tools/mods/mountain.py turns a mountain (a JSON file from the mountain
 * editor: names, goals and placements, nothing of the game's) into a mod
 * pack on the player's own machine. Most of the pack is loose archive
 * entries the game reads by itself: the rails, the model, the goals. What
 * the game has no file for is ground that isn't part of the level's own
 * mesh, whose collision tree is baked. That part is here: the pack's
 * mountain.bin lists the triangles, and the game's two questions about the
 * ground get them as well.
 *
 *   0x00040A40  highest ground at x, z            (level, point, layers, hit)
 *   0x00040B20  ground nearest the point's height (same arguments)
 *
 * Both return al = found, write the height into point.y and describe the
 * triangle in a 64-byte hit record: three vertex pointers (+0x10, +0x14,
 * +0x18; 28 bytes a vertex, position first), the weights of the second and
 * third (+0x2C, +0x30), a flag that turns the normal round (+0x38) and a
 * matrix for moving things (+0x3C, 0 for the level). The other fields say
 * what the ground is made of; they stay as the level's own answer has them,
 * so a jump rides and sounds like the snow it stands on.
 *
 * What a rider runs into is a third question, how far a ball gets on its way:
 *
 *   0x00040C40  (ray, radius, layers, hit, ?), eax = level, ebx = &how far
 *
 * The game asks it for the rider's body each frame and does the rest itself:
 * a brush, a push or a crash, by how hard it was. mountain.bin has a second
 * list for it, what is solid: the sides of the jumps, vehicles, posts.
 *
 * mountain.bin, little-endian: "A2MT", u32 version (2), the level's name (4
 * bytes: "ML1"), the mountain's (44 bytes, Latin-1), the level's box as its
 * collision tree has it (6 floats), u32 triangle count, then per triangle
 * three vertices of 3 floats, clockwise or not. Then the same again for what
 * is solid, each counter-clockwise from the outside and followed by the
 * game's number for what it is made of (u32). Last a count and the places (3
 * floats) of the vehicles that aren't in their own size. A file may end
 * before what is solid, and a game that doesn't know of it stops reading
 * there.
 * The box alone doesn't tell the level: ML1 and ML2 are the same slope,
 * and so are the other pairs. So the level is the one whose files the game
 * opened last, and the box only says that the pack fits this copy of it.
 */
#include <ctype.h>
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "recomp/gen/recomp_types.h"
#include "recomp/gen/recomp_funcs.h"
#include "host.h"
#include "kernel.h"
#include "xbox_memory_layout.h"

#define MTN_MAX_FILES 64
#define MTN_MAX_TRIS  20000
#define MTN_MAX_SOLID 60000
#define MTN_MAX_SIZED 300
#define MTN_VERTEX    28            /* the level's vertex: position, normal, colour */
#define MTN_STEP      0.9f          /* how far below a surface the rider may be and still ride onto it */
#define MTN_CELL      16.0f
#define MTN_HASH      1024

typedef struct { float v[3][3]; float n[3]; float lo[2], hi[2]; uint32_t of; } MtnTri;
typedef struct {
    int count;
    MtnTri *tri;
    int *next_buf;                  /* grid: head per bucket, (triangle, next) pairs */
    int head[MTN_HASH];
    int links, links_max;
} MtnTris;
typedef struct {
    char id[56];                    /* the pack, without "mountain-" */
    char level[4];
    char name[44];                  /* Latin-1, for the screens in the level */
    float box[6];
    MtnTris ride, solid;
    uint32_t sized;                 /* vehicles not in their own size, and where */
    float (*sized_at)[3];
    uint32_t guest;                 /* the vertices of what is ridden, in guest memory */
} Mountain;

static Mountain s_mtn[MTN_MAX_FILES];
static int s_count, s_trace;
static int s_on = -1;                   /* the one picked in the menu, or -1 */
static char s_overlays[2048];           /* where the game reads its archives from without one */
static char s_level[4];                 /* the level loaded, "" before the first */
static char s_seed[64][32];             /* career files copied for this mountain */
static int s_seeded, s_goals_kept;
#define SCRIPT_MAX 0x8000u
#define MTN_SCRIPTS 2
static uint32_t s_script_size[MTN_SCRIPTS];       /* of the scripts read for this mountain */
static void (*s_prev_hook)(const char *xbox_path);

/* mountain_save.c: what the rider keeps */
extern void mountain_save_begin(const char *mountain, const char *level), mountain_save_end(void);
extern void mountain_save_opened(const char *career, const char *file, int writes);
extern uint32_t mountain_save_goals(char *text, uint32_t size);

static int same(const char *a, const char *b, int n)
{
    while (n > 0 && toupper((unsigned char)*a) == toupper((unsigned char)*b))
        a++, b++, n--;
    return n == 0;
}

/* Any path the game opens: "D:\\Levels\\ML1\\ML1.gfx" is a level being loaded. */
static void amped2_mountain_stop(void);
static void on_path(const char *path)
{
    const char *p;
    int i;

    if (s_prev_hook)
        s_prev_hook(path);
    /* The menu loads: the custom run is over, and the game is about to read
     * the career again, the real one. */
    if (s_on >= 0 && (p = strrchr(path, '\\')) != NULL && same(p, "\\Shell.rui", 11))
        amped2_mountain_stop();
    for (p = path; *p; p++) {
        if ((*p != '\\' && *p != '/') || strlen(p) != 12 || (p[4] != '\\' && p[4] != '/')
            || !same(p + 1, p + 5, 3) || !same(p + 8, ".gfx", 4))
            continue;
        for (i = 0; i < 3; i++)
            s_level[i] = (char)toupper((unsigned char)p[1 + i]);
        return;
    }
}


static unsigned cell_hash(int cx, int cz)
{
    return ((unsigned)cx * 73856093u ^ (unsigned)cz * 19349663u) % MTN_HASH;
}

static int grid_add(MtnTris *m, int t)
{
    const MtnTri *q = &m->tri[t];
    int x0 = (int)floorf(q->lo[0] / MTN_CELL), x1 = (int)floorf(q->hi[0] / MTN_CELL);
    int z0 = (int)floorf(q->lo[1] / MTN_CELL), z1 = (int)floorf(q->hi[1] / MTN_CELL);
    int x, z;

    if (x1 - x0 > 64 || z1 - z0 > 64)
        return 0;
    for (x = x0; x <= x1; x++)
        for (z = z0; z <= z1; z++) {
            unsigned h = cell_hash(x, z);
            if (m->links == m->links_max) {
                int want = m->links_max ? m->links_max * 2 : 1024;
                int *grown = (int *)realloc(m->next_buf, (size_t)want * 2 * sizeof(int));
                if (!grown) return 0;
                m->next_buf = grown;
                m->links_max = want;
            }
            m->next_buf[m->links * 2] = t;
            m->next_buf[m->links * 2 + 1] = m->head[h];
            m->head[h] = m->links++;
        }
    return 1;
}

/* One of the file's two lists. solid: with what each is made of, and walls. */
static int read_tris(FILE *f, MtnTris *m, uint32_t most, int solid)
{
    uint32_t count = 0, i;
    int k, j;

    memset(m->head, 0xFF, sizeof m->head);
    if (fread(&count, 4, 1, f) != 1 || count > most)
        return 0;
    m->tri = (MtnTri *)calloc(count + 1, sizeof(MtnTri));
    for (i = 0; m->tri && i < count; i++) {
        MtnTri *t = &m->tri[m->count];
        float a[3], b[3], len;
        if (fread(t->v, 4, 9, f) != 9 || (solid && fread(&t->of, 4, 1, f) != 1))
            break;
        for (k = 0; k < 9 && isfinite(t->v[k / 3][k % 3]) && fabsf(t->v[k / 3][k % 3]) < 1e5f; k++)
            ;
        if (k < 9)
            continue;
        for (k = 0; k < 3; k++) {
            a[k] = t->v[1][k] - t->v[0][k];
            b[k] = t->v[2][k] - t->v[0][k];
        }
        t->n[0] = a[1] * b[2] - a[2] * b[1];
        t->n[1] = a[2] * b[0] - a[0] * b[2];
        t->n[2] = a[0] * b[1] - a[1] * b[0];
        len = sqrtf(t->n[0] * t->n[0] + t->n[1] * t->n[1] + t->n[2] * t->n[2]);
        /* Slivers are nothing, and walls can't be stood on. */
        if (!(len > 1e-6f) || (!solid && fabsf(t->n[1]) / len < 0.02f))
            continue;
        for (k = 0; k < 3; k++)
            t->n[k] /= !solid && t->n[1] < 0 ? -len : len;
        for (j = 0; j < 2; j++) {
            t->lo[j] = fminf(t->v[0][j * 2], fminf(t->v[1][j * 2], t->v[2][j * 2]));
            t->hi[j] = fmaxf(t->v[0][j * 2], fmaxf(t->v[1][j * 2], t->v[2][j * 2]));
        }
        if (grid_add(m, m->count))
            m->count++;
    }
    /* None at all is fine: the ground of a blank mountain is the level's own. */
    return m->count || !count;
}

static int more(FILE *f)
{
    int c = fgetc(f);
    return c != EOF && ungetc(c, f) != EOF;
}

static int read_sized(FILE *f, Mountain *m)
{
    if (fread(&m->sized, 4, 1, f) != 1 || m->sized > MTN_MAX_SIZED)
        return 0;
    m->sized_at = calloc(m->sized + 1, sizeof *m->sized_at);
    return m->sized_at && fread(m->sized_at, sizeof *m->sized_at, m->sized, f) == m->sized;
}

/* A pack's mountain.bin, at start-up. */
static void mountain_add(const char *pack)
{
    char path[160];
    FILE *f;
    Mountain *m = &s_mtn[s_count];
    char magic[4];
    uint32_t version = 0;

    snprintf(path, sizeof path, "mods" HOST_SEPS "packs" HOST_SEPS "%s" HOST_SEPS "mountain.bin", pack);
    if (s_count == MTN_MAX_FILES || strlen(pack + 9) >= sizeof m->id || !(f = fopen(path, "rb")))
        return;
    if (fread(magic, 1, 4, f) != 4 || memcmp(magic, "A2MT", 4) != 0
        || fread(&version, 4, 1, f) != 1 || version != 2
        || fread(m->level, 1, 4, f) != 4 || m->level[3] != 0
        || fread(m->name, 1, sizeof m->name, f) != sizeof m->name || m->name[sizeof m->name - 1] != 0
        || fread(m->box, 4, 6, f) != 6
        || !read_tris(f, &m->ride, MTN_MAX_TRIS, 0)
        || (more(f) && (!read_tris(f, &m->solid, MTN_MAX_SOLID, 1) || !read_sized(f, m)))) {
        fprintf(stderr, "  [MOUNTAIN] %s: not a mountain file this version reads\n", path);
        fclose(f);
        free(m->ride.tri);
        free(m->ride.next_buf);
        free(m->solid.tri);
        free(m->solid.next_buf);
        free(m->sized_at);
        memset(m, 0, sizeof *m);
        return;
    }
    fclose(f);
    snprintf(m->id, sizeof m->id, "%s", pack + 9);
    s_trace = getenv("AMPED2_MOUNTAIN_TRACE") != NULL;
    fprintf(stderr, "  [MOUNTAIN] %s: %s, %d triangles to ride, %d solid\n", path, m->level, m->ride.count, m->solid.count);
    if (!s_count++) {
        s_prev_hook = g_xbox_path_hook;
        g_xbox_path_hook = on_path;
    }
}

/* ---- picking one ---------------------------------------------------------- */

extern int mod_loose_mountain(const char *loose, const char *overlays);
extern void mod_loose_each_mountain(void (*add)(const char *pack));

/* At start-up: which mountains there are. overlays: the folders the game's
 * archives are read from without one. */
int amped2_mountains_find(const char *overlays)
{
    snprintf(s_overlays, sizeof s_overlays, "%s", overlays);
    mod_loose_each_mountain(mountain_add);
    if (s_count)
        mod_loose_mountain(NULL, s_overlays);   /* one left by a game that was killed */
    return s_count;
}

int amped2_mountain_count(void) { return s_count; }
int amped2_mountain_on(void) { return s_on >= 0; }
const char *amped2_mountain_name(void) { return s_on >= 0 ? s_mtn[s_on].name : ""; }

/* The one the menu picked: its archives go in place, the game reads them when
 * it loads the level. Returns the level's name, or NULL. */
const char *amped2_mountain_start(const char *id)
{
    char loose[160];
    int i;

    for (i = 0; i < s_count && strcmp(s_mtn[i].id, id) != 0; i++)
        ;
    if (i == s_count)
        return NULL;
    snprintf(loose, sizeof loose, "mods" HOST_SEPS "packs" HOST_SEPS "mountain-%s" HOST_SEPS "loose", id);
    if (mod_loose_mountain(loose, s_overlays) <= 0)
        return NULL;
    s_on = i;
    s_seeded = 0;
    s_goals_kept = 0;
    mountain_save_begin(id, s_mtn[i].level);
    memset(s_script_size, 0, sizeof s_script_size);
    fprintf(stderr, "  [MOUNTAIN] %s on %s\n", id, s_mtn[i].level);
    return s_mtn[i].level;
}

static void amped2_mountain_stop(void)
{
    fprintf(stderr, "  [MOUNTAIN] %s: over\n", s_mtn[s_on].id);
    mountain_save_end();
    s_on = -1;
    mod_loose_mountain(NULL, s_overlays);
}

/* ---- the career ------------------------------------------------------------ */

/* A custom run must not change the career: its goals are the maker's, and
 * would tick off the disc's own on that level, with rank and records. So
 * until the menu is back the game reads and writes the career's files
 * (U:\\<id>\\...) in a copy on the cache partition, each copied when it is
 * first opened. The menu then reads the real ones again, as it always does.
 * mountain_save.c keeps what is the rider's: skills, this mountain's goals.
 * Other saves (replays) are left alone.
 *
 * name: the path a guest CreateFile got; career: the career's own folder.
 * Returns 1 with the path to open instead in out. */
#define CAREER_COPY "Z:\\rea_mtn_"

static int copy_file(const char *from, const char *to)
{
    xbox_host_char a[MAX_PATH], b[MAX_PATH];
    char buf[16384];
    FILE *in, *out;
    size_t n;
    int ok = 1;

    if (!xbox_translate_path(from, a, MAX_PATH) || !xbox_translate_path(to, b, MAX_PATH))
        return 0;
#ifdef _WIN32
    in = _wfopen(a, L"rb");
    out = _wfopen(b, L"wb");
#else
    in = fopen(a, "rb");
    out = fopen(b, "wb");
#endif
    while (in && out && ok && (n = fread(buf, 1, sizeof buf, in)) > 0)
        ok = fwrite(buf, 1, n, out) == n;
    ok = ok && in && out;
    if (in) fclose(in);
    if (out && fclose(out)) ok = 0;
    if (!ok && out) {                       /* no such file in the career: nor here */
#ifdef _WIN32
        _wremove(b);
#else
        remove(b);
#endif
    }
    return ok;
}

int amped2_mountain_career(const char *name, const char *career, int writes, char *out, size_t size)
{
    static const char dev[] = "\\Device\\Harddisk0\\Partition1\\UDATA\\4d530041\\";
    char from[MAX_PATH], to[MAX_PATH];
    const char *file;
    int i;

    if (s_on < 0 || !career || strlen(career) != 12 || !same(name, "U:\\", 3)
        || !same(name + 3, career, 12) || name[15] != '\\')
        return 0;
    file = name + 16;
    if (!*file || strlen(file) >= sizeof s_seed[0] || strchr(file, '\\'))
        return 0;
    mountain_save_opened(career, file, writes);
    snprintf(out, size, CAREER_COPY "%s", file);
    for (i = 0; i < s_seeded && !(strlen(s_seed[i]) == strlen(file) && same(s_seed[i], file, (int)strlen(file))); i++)
        ;
    if (i == s_seeded) {
        if (s_seeded == (int)(sizeof s_seed / sizeof s_seed[0])) {
            fprintf(stderr, "  [MOUNTAIN] too many career files\n");
            return 1;
        }
        snprintf(s_seed[s_seeded++], sizeof s_seed[0], "%s", file);
        snprintf(from, sizeof from, "%s%s\\%s", dev, career, file);
        snprintf(to, sizeof to, "\\Device\\Harddisk0\\Partition5\\rea_mtn_%s", file);
        i = copy_file(from, to);
        if (s_trace)
            fprintf(stderr, "  [MOUNTAIN] career: %s in the copy%s\n", file, i ? "" : ", new");
    }
    if (s_trace && writes)
        fprintf(stderr, "  [MOUNTAIN] career: %s written to the copy\n", file);
    if (writes && strlen(file) == 16 && same(file + 3, "_Progress.lua", 13))
        s_goals_kept = 1;
    return 1;
}

/* The scripts a custom run gets instead of the level's, in guest memory: its
 * start points (starts.lua), and what a new career holds for them and its
 * goals, all open (progress.lua), or the goals this rider reached here
 * before. The progress only until a run has been saved; from then on the copy
 * knows better. */
enum { MTN_PROGRESS, MTN_STARTS };   /* as in src/recomp_manual.c */

/* Goals kept from before its maker gave the mountain more starts know nothing
 * of the new ones: those are opened here. path: the mountain's progress.lua,
 * with a line for each. Returns the text's new size. */
static uint32_t with_new_starts(char *text, uint32_t size, const char *path)
{
    char line[256], name[24], own[96], *at = strchr(text, '{');
    FILE *f = at ? fopen(path, "rb") : NULL;
    if (!f)
        return size;
    while (fgets(line, sizeof line, f)) {
        int n;
        if (sscanf(line, "  %20[A-Za-z0-9] = {", name) != 1 || strncmp(name, "Custom", 6))
            continue;
        snprintf(own, sizeof own, "\t%s = ", name);
        if (strstr(text, own))
            continue;
        n = snprintf(own, sizeof own, "\n\t%s = {State = \"Available\", StateOnComplete = \"Improve\"},", name);
        if (size + (uint32_t)n >= SCRIPT_MAX)
            break;
        memmove(at + 1 + n, at + 1, size - (uint32_t)(at + 1 - text) + 1);
        memcpy(at + 1, own, (size_t)n);
        size += (uint32_t)n;
    }
    fclose(f);
    return size;
}

/* Goals kept before the last score goal opened the record leave a finished
 * mountain without any score on screen. As the game writes them: an entry
 * starts with one tab, its fields with two. Returns the text's new size. */
static uint32_t with_records(char *text, uint32_t size)
{
    static const char *const goal[2] = { "\n\tHighScore3 = ", "\n\tMediaScore3 = " };
    static const char *const record[2] = { "RecordHS", "RecordMS" };
    int i;
    for (i = 0; i < 2; i++) {
        char *g = strstr(text, goal[i]), *end = g ? strstr(g, "\n\t}") : NULL, *p, own[24];
        int done, n;
        if (!end)
            continue;
        p = strstr(g, "\n\t\tState = \"Complete\"");
        done = p && p < end;
        p = strstr(g, "\n\t\tUnlockChallenge = ");
        if (p && p < end && (p = strchr(p, '{')) != NULL && p[1 + strspn(p + 1, " \t\r\n")] == '}'
            && size + sizeof own < SCRIPT_MAX) {
            n = snprintf(own, sizeof own, "\"%s\",", record[i]);
            memmove(p + 1 + n, p + 1, size - (uint32_t)(p + 1 - text) + 1);
            memcpy(p + 1, own, (size_t)n);
            size += (uint32_t)n;
        }
        snprintf(own, sizeof own, "\n\t%s = ", record[i]);
        if (!done || !(g = strstr(text, own)) || !(end = strstr(g, "\n\t}"))
            || !(p = strstr(g, "\n\t\tState = \"Locked\"")) || p > end || size + 4 >= SCRIPT_MAX)
            continue;
        p += strlen("\n\t\tState = \"");
        memmove(p + 9, p + 6, size - (uint32_t)(p + 6 - text) + 1);
        memcpy(p, "Available", 9);
        size += 3;
        if ((p = strstr(g, "Unlocked = false")) != NULL && p < end + 3) {
            memmove(p + 15, p + 16, size - (uint32_t)(p + 16 - text) + 1);
            memcpy(p + 11, "true", 4);
            size -= 1;
        }
    }
    return size;
}

int amped2_mountain_script(int what, uint32_t *va, uint32_t *size)
{
    static uint32_t room[MTN_SCRIPTS];      /* one of each is read at a time */
    char path[160];
    FILE *f;

    if (s_on < 0 || (what == MTN_PROGRESS && s_goals_kept))
        return 0;
    if (!room[what] && !(room[what] = xbox_HeapAlloc(SCRIPT_MAX, 16)))
        return 0;
    snprintf(path, sizeof path, "mods" HOST_SEPS "packs" HOST_SEPS "mountain-%s" HOST_SEPS "%s.lua",
             s_mtn[s_on].id, what == MTN_STARTS ? "starts" : "progress");
    if (what == MTN_PROGRESS && (*size = mountain_save_goals((char *)XBOX_PTR(room[what]), SCRIPT_MAX)) != 0) {
        *va = room[what];
        *size = with_new_starts((char *)XBOX_PTR(room[what]), *size, path);
        *size = with_records((char *)XBOX_PTR(room[what]), *size);
        s_script_size[what] = 0;            /* the room has other text now */
        return 1;
    }
    if (!s_script_size[what] && (f = fopen(path, "rb")) != NULL) {
        s_script_size[what] = (uint32_t)fread((void *)XBOX_PTR(room[what]), 1, SCRIPT_MAX, f);
        fclose(f);
    }
    *va = room[what];
    *size = s_script_size[what];
    return *size != 0;
}

/* The mountain for this level. A level set is {count, ?, ?,
 * collision[count]}; a collision is {cells, ?, nodes, ...}, and the first
 * node starts with the box around the whole level. */
static Mountain *mountain_for(uint32_t set)
{
    static uint32_t last_nodes;
    static Mountain *last;
    uint32_t coll, nodes;
    int k;

    if (s_on < 0 || !set || (int32_t)MEM32(set) <= 0)
        return NULL;
    coll = MEM32(set + 0xC);
    nodes = coll ? MEM32(coll + 8) : 0;
    if (!nodes)
        return NULL;
    if (memcmp(s_mtn[s_on].level, s_level, 4) != 0)
        return NULL;
    if (nodes == last_nodes && last == &s_mtn[s_on]
        && MEMF(nodes) == last->box[0] && MEMF(nodes + 0x14) == last->box[5])
        return last;
    for (k = 0; k < 6 && fabsf(MEMF(nodes + 4 * k) - s_mtn[s_on].box[k]) < 0.01f; k++)
        ;
    if (k < 6)
        return NULL;
    last = &s_mtn[s_on];
    last_nodes = nodes;
    fprintf(stderr, "  [MOUNTAIN] this level has a mountain: %d triangles\n", last->ride.count + last->solid.count);
    return last;
}

extern void sub_000411C0(void);         /* the normal of a hit: eax = hit, edi = out */

/* The vertices live in guest memory, because hit records point at them. From
 * the toolkit, not the game: they are kept from one ride to the next. */
static int guest_vertices(Mountain *m)
{
    uint32_t p;
    int i, j, k;

    if (m->guest || !m->ride.count)
        return m->guest > 1;
    p = xbox_HeapAlloc((uint32_t)m->ride.count * 3 * MTN_VERTEX, 16);
    m->guest = p ? p : 1;
    if (!p)
        return 0;
    for (i = 0; i < m->ride.count; i++)
        for (j = 0; j < 3; j++, p += MTN_VERTEX) {
            for (k = 0; k < 3; k++) {
                MEMF(p + 4 * k) = m->ride.tri[i].v[j][k];
                MEMF(p + 12 + 4 * k) = m->ride.tri[i].n[k];
            }
            MEM32(p + 24) = 0;
        }
    return 1;
}

/* Every surface at x, z: the highest (feet == NULL), or the best to ride for
 * someone at *feet. Returns the triangle, or -1. */
static int find_surface(const MtnTris *m, float x, float z, const float *feet,
                        float *y, float *u, float *w)
{
    int l = m->head[cell_hash((int)floorf(x / MTN_CELL), (int)floorf(z / MTN_CELL))];
    int best = -1;

    for (; l >= 0; l = m->next_buf[l * 2 + 1]) {
        const MtnTri *t = &m->tri[m->next_buf[l * 2]];
        float ax, az, bx, bz, px, pz, d, p, q, h;
        if (x < t->lo[0] || x > t->hi[0] || z < t->lo[1] || z > t->hi[1])
            continue;
        ax = t->v[1][0] - t->v[0][0]; az = t->v[1][2] - t->v[0][2];
        bx = t->v[2][0] - t->v[0][0]; bz = t->v[2][2] - t->v[0][2];
        px = x - t->v[0][0];          pz = z - t->v[0][2];
        d = ax * bz - az * bx;
        if (fabsf(d) < 1e-9f)
            continue;
        p = (px * bz - pz * bx) / d;
        q = (ax * pz - az * px) / d;
        if (p < -1e-4f || q < -1e-4f || p + q > 1.0002f)
            continue;
        h = t->v[0][1] + p * (t->v[1][1] - t->v[0][1]) + q * (t->v[2][1] - t->v[0][1]);
        if (feet && h > *feet + MTN_STEP)
            continue;                   /* overhead: ridden under */
        if (best < 0 || h > *y) {
            best = m->next_buf[l * 2];
            *y = h; *u = p; *w = q;
        }
    }
    return best;
}

/* A hit's three corners, for a triangle that is counter-clockwise from the
 * side it is hit on when flip is 0. Which way round the game wants them, the
 * game says: its own normal for the first. n is the triangle's. */
static void hit_corners(uint32_t hit, uint32_t v, const float n[3], int flip)
{
    static int turned = -1;

    MEM8(hit + 0x38) = 0;
    MEM32(hit + 0x3C) = 0;
    MEM32(hit + 0x10) = v;
    if (turned < 0) {
        uint32_t eax = g_eax, ebx = g_ebx, ecx = g_ecx, edx = g_edx, esi = g_esi, edi = g_edi, esp = g_esp;
        uint32_t out;
        MEM32(hit + 0x14) = v + (flip ? 2 : 1) * MTN_VERTEX;
        MEM32(hit + 0x18) = v + (flip ? 1 : 2) * MTN_VERTEX;
        g_esp -= 16; out = g_esp;
        g_eax = hit; g_edi = out;
        g_esp -= 4; MEM32(g_esp) = 0;
        sub_000411C0();
        turned = MEMF(out) * n[0] + MEMF(out + 4) * n[1] + MEMF(out + 8) * n[2] < 0;
        g_eax = eax; g_ebx = ebx; g_ecx = ecx; g_edx = edx; g_esi = esi; g_edi = edi; g_esp = esp;
    }
    if (turned)
        flip = !flip;
    MEM32(hit + 0x14) = v + (flip ? 2 : 1) * MTN_VERTEX;
    MEM32(hit + 0x18) = v + (flip ? 1 : 2) * MTN_VERTEX;
}

static void fill_hit(const Mountain *m, int t, float u, float w, uint32_t hit, int fresh)
{
    uint32_t v = m->guest + (uint32_t)t * 3 * MTN_VERTEX;
    const MtnTri *q = &m->ride.tri[t];
    float ax = q->v[1][0] - q->v[0][0], az = q->v[1][2] - q->v[0][2];
    float bx = q->v[2][0] - q->v[0][0], bz = q->v[2][2] - q->v[0][2];
    int up = az * bx - ax * bz > 0;     /* counter-clockwise from above */
    int i;

    if (fresh) {
        for (i = 0; i < 16; i++)
            MEM32(hit + 4 * i) = 0;
        MEM32(hit) = 1;
        MEM32(hit + 0xC) = 0xFFFFFFFFu;
    }
    hit_corners(hit, v, q->n, !up);
    up = MEM32(hit + 0x14) == v + MTN_VERTEX;
    MEMF(hit + 0x2C) = up ? u : w;
    MEMF(hit + 0x30) = up ? w : u;
}

/* ---- things that follow the slope, and their size -------------------------- */

/* Two things the game's scripted objects don't do, put right in the matrix of
 * a mountain's own (names that begin with REA_) the first time one is about to
 * be drawn. The object's node is at +0x30 (0x00240850 makes both) and its
 * matrix at +0x70 there, a row a direction, with the place in the fourth.
 *
 * ObjectScale is for the height alone, so a snowcat of half the size was as
 * long and wide as ever. The other two rows get the length of the second.
 *
 * They only turn round the upright. A vehicle parked on a slope has the way up
 * there at the end of its name, "REA_7_T-0.1204_0.2210" (x and z of a unit
 * vector). An upright one hasn't been done, so nothing is kept. */
void amped2_mountain_tilt(uint32_t obj)
{
    uint32_t name = MEM32(obj + 8), node, at;
    const char *p;
    float x, y, z, len, flat;
    int i, k;

    if (name < 0x10000u || name >= 0x08000000u)
        return;
    p = (const char *)XBOX_PTR(name);
    if (strncmp(p, "REA_", 4) != 0)
        return;
    node = MEM32(obj + 0x30);
    if (node < 0x10000u || node >= 0x08000000u)
        return;
    at = node + 0x70;
    len = sqrtf(MEMF(at + 0x10) * MEMF(at + 0x10) + MEMF(at + 0x14) * MEMF(at + 0x14) + MEMF(at + 0x18) * MEMF(at + 0x18));
    flat = sqrtf(MEMF(at) * MEMF(at) + MEMF(at + 4) * MEMF(at + 4) + MEMF(at + 8) * MEMF(at + 8));
    if (len > 0.01f && flat > 0.01f && fabsf(len / flat - 1.0f) > 0.0005f) {
        for (i = 0; i < 3; i += 2)
            for (k = 0; k < 3; k++)
                MEMF(at + 0x10 * i + 4 * k) *= len / flat;
        if (s_trace)
            fprintf(stderr, "  [MOUNTAIN] %s is %.2f times its size\n", p, len);
    }
    if (!(p = strstr(p + 4, "_T")) || sscanf(p + 2, "%f_%f", &x, &z) != 2
        || x * x + z * z >= 0.75f || x * x + z * z < 1e-6f
        || MEMF(at + 0x10) != 0.0f || MEMF(at + 0x18) != 0.0f || !(MEMF(at + 0x14) > 0.0f))
        return;
    y = sqrtf(1.0f - x * x - z * z);
    for (i = 0; i < 3; i++, at += 0x10) {   /* the shortest turn that takes (0, 1, 0) to (x, y, z) */
        float a = MEMF(at), b = MEMF(at + 4), c = MEMF(at + 8), t = (a * x + c * z) / (1.0f + y);
        MEMF(at) = a + b * x - t * x;
        MEMF(at + 4) = b * y - a * x - c * z;
        MEMF(at + 8) = c + b * z - t * z;
    }
    if (s_trace)
        fprintf(stderr, "  [MOUNTAIN] %s at %.1f %.1f %.1f follows the slope\n",
                (const char *)XBOX_PTR(name), MEMF(at), MEMF(at + 4), MEMF(at + 8));
}

/* On a night level only people are lit by the lamps (DynamicLights.CFG, asked
 * about their place by 0x001484F0). A model's vertex shader has the moon and
 * the ambient light alone, as spherical harmonics in constants 0xB3 to 0xB9
 * (0x003DE518 is what they were last set to): the scenery on the disc has the
 * lamps painted in. What is placed on a mountain has no such paint, so it is
 * drawn with constants that have the lamplight at its place too. out: room for
 * 56 floats, the new ones and those to put back. 0: no lamp there.
 * [0x003CE440] is the renderer's state: +0x1D0 the lamps, 140 bytes each, and
 * +0x1D4 how many. */
int amped2_mountain_lit(uint32_t obj, uint32_t out)
{
    uint32_t r = MEM32(0x003CE440), node = MEM32(obj + 0x30);
    uint32_t lamp, count, i, k;
    float at[3], sum[3] = { 0, 0, 0 };

    if (r < 0x10000u || r >= 0x08000000u || node < 0x10000u || node >= 0x08000000u)
        return 0;
    lamp = MEM32(r + 0x1D0);
    count = MEM32(r + 0x1D4);
    if (!count || count > 4096 || lamp < 0x10000u || lamp >= 0x08000000u)
        return 0;
    for (k = 0; k < 3; k++)
        at[k] = MEMF(node + 0xA0 + 4 * k);
    for (i = 0; i < count; i++, lamp += 140) {
        float d[3], deep = 0, far2 = 0, edge = MEMF(lamp + 132), range = MEMF(lamp + 136), bright;
        for (k = 0; k < 3; k++) {
            d[k] = at[k] - MEMF(lamp + 108 + 4 * k);
            deep += d[k] * MEMF(lamp + 120 + 4 * k);
            far2 += d[k] * d[k];
        }
        if (!(deep > 0.0f && deep < range && edge < 1.0f))
            continue;
        bright = (deep / sqrtf(far2) - edge) / (1.0f - edge);   /* as 0x00147040 */
        if (bright <= 0.0f)
            continue;
        bright *= 1.0f - deep * deep / (range * range);
        for (k = 0; k < 3; k++)
            sum[k] += bright * MEMF(lamp + 4 * k);
    }
    if (sum[0] + sum[1] + sum[2] <= 0.0f)
        return 0;
    for (i = 0; i < 28; i++)
        MEMF(out + 4 * i) = MEMF(out + 112 + 4 * i) = MEMF(0x003DE518 + 4 * i);
    for (k = 0; k < 3; k++)                 /* red, green, blue: x, y, z and the even part */
        MEMF(out + 16 * k + 12) += sum[k];
    return 1;
}

/* Around either question (recomp_manual.c has the wrappers, where the
 * recompiler looks for them): the level's answer first, then this one's. */
void amped2_ground_query(void (*level_query)(void), int nearest)
{
    uint32_t set = MEM32(g_esp + 4), pt = MEM32(g_esp + 8);
    uint32_t layers = MEM32(g_esp + 0xC), hit = MEM32(g_esp + 0x10);
    float x = 0, y0 = 0, z = 0, y = 0, u = 0, w = 0;
    Mountain *m = (layers & 1) ? mountain_for(set) : NULL;
    int found, t;

    if (m) {
        x = MEMF(pt); y0 = MEMF(pt + 4); z = MEMF(pt + 8);
    }
    level_query();
    if (!m)
        return;
    t = find_surface(&m->ride, x, z, nearest ? &y0 : NULL, &y, &u, &w);
    if (t < 0)
        return;
    found = (g_eax & 0xFF) != 0;
    if (found) {
        float ground = MEMF(pt + 4);
        /* Under the snow it isn't there. Above the rider's feet it was
         * already left out, so what is left is what they stand on. */
        if (y <= ground)
            return;
    }
    if (!guest_vertices(m))
        return;
    if (s_trace) {
        static int n;
        if (n++ % 60 == 0)
            fprintf(stderr, "  [MOUNTAIN] %s (%.1f, %.1f, %.1f): %.2f instead of %.2f, triangle %d\n",
                    nearest ? "nearest" : "highest", x, y0, z, y, found ? MEMF(pt + 4) : 0.0f, t);
    }
    MEMF(pt + 4) = y;
    if (hit)
        fill_hit(m, t, u, w, hit, !found);
    g_eax = (g_eax & 0xFFFFFF00u) | 1;
}

/* ---- things to run into ----------------------------------------------------- */

/* When a point on its way from o along d (which is all of the way: 1) comes
 * within r of the line from a to b: earlier than *t, or 0. */
static int meet_edge(const float *o, const float *d, float r, const float *a, const float *b, float *t)
{
    float e[3], w[3], ee = 0, ew = 0, ed = 0, ww = 0, wd = 0, dd = 0, qa, qb, qc, disc, at, s;
    int k;

    for (k = 0; k < 3; k++) {
        e[k] = b[k] - a[k];
        w[k] = o[k] - a[k];
        ee += e[k] * e[k]; ew += e[k] * w[k]; ed += e[k] * d[k];
        ww += w[k] * w[k]; wd += w[k] * d[k]; dd += d[k] * d[k];
    }
    if (!(ee > 1e-10f))
        return 0;
    /* The line without its ends first. */
    qa = dd - ed * ed / ee; qb = wd - ew * ed / ee; qc = ww - ew * ew / ee - r * r;
    if (qc <= 0) {
        at = 0;
    } else {
        disc = qb * qb - qa * qc;
        if (!(qa > 1e-10f) || qb >= 0 || disc < 0)
            return 0;
        at = (-qb - sqrtf(disc)) / qa;
    }
    s = (ew + at * ed) / ee;
    if (s < 0 || s > 1) {                   /* then the end it goes by */
        if (s > 1) {
            ww += ee - 2 * ew;
            wd -= ed;
        }
        qc = ww - r * r;
        if (qc <= 0) {
            at = 0;
        } else {
            disc = wd * wd - dd * qc;
            if (!(dd > 1e-10f) || wd >= 0 || disc < 0)
                return 0;
            at = (-wd - sqrtf(disc)) / dd;
        }
    }
    if (at >= *t)
        return 0;
    *t = at;
    return 1;
}

/* The same for a triangle, from its outside alone: a rider who is in
 * something can always get out of it. */
static int meet_tri(const MtnTri *q, const float *o, const float *d, float r, float *t)
{
    float dn = 0, off = 0, at, p[3];
    int k, in = 1;

    for (k = 0; k < 3; k++) {
        dn += d[k] * q->n[k];
        off += (o[k] - q->v[0][k]) * q->n[k];
    }
    if (dn > -1e-6f || off < 0 || off + dn > r)
        return 0;
    at = off > r ? (off - r) / -dn : 0;
    if (at >= *t)
        return 0;
    for (k = 0; k < 3; k++)
        p[k] = o[k] + d[k] * at - q->n[k] * (off + dn * at);
    for (k = 0; k < 3 && in; k++) {
        const float *a = q->v[k], *b = q->v[(k + 1) % 3];
        float e[3] = { b[0] - a[0], b[1] - a[1], b[2] - a[2] };
        float w[3] = { p[0] - a[0], p[1] - a[1], p[2] - a[2] };
        in = (e[1] * w[2] - e[2] * w[1]) * q->n[0] + (e[2] * w[0] - e[0] * w[2]) * q->n[1]
           + (e[0] * w[1] - e[1] * w[0]) * q->n[2] >= 0;
    }
    if (in) {
        *t = at;
        return 1;
    }
    for (in = 0, k = 0; k < 3; k++)
        in |= meet_edge(o, d, r, q->v[k], q->v[(k + 1) % 3], t);
    return in;
}

#define SOLID_LAYER 4                   /* the level's walls and rocks */
#define SOLID_KEPT  64

/* A solid triangle's corners in guest memory, for a hit to point at: those of
 * the last few hits, as the game keeps a hit no longer than a frame. */
static uint32_t solid_vertices(const MtnTri *q)
{
    static uint32_t room, next;
    uint32_t p;
    int j, k;

    if (!room && !(room = xbox_HeapAlloc(SOLID_KEPT * 3 * MTN_VERTEX, 16)))
        return 0;
    p = room + next++ % SOLID_KEPT * 3 * MTN_VERTEX;
    for (j = 0; j < 3; j++) {
        for (k = 0; k < 3; k++) {
            MEMF(p + j * MTN_VERTEX + 4 * k) = q->v[j][k];
            MEMF(p + j * MTN_VERTEX + 12 + 4 * k) = q->n[k];
        }
        MEM32(p + j * MTN_VERTEX + 24) = 0;
    }
    return p;
}

/* A vehicle's own shape in the level set only fits a model in its own size: a
 * point is taken into its frame by the matrix's rows, and the length of the
 * rows is left in. mountain.bin has shapes that fit, so the game's get no
 * layers and are passed over. A set has its count first and its groups
 * from +0xC; a group a count and at +0xC its shapes, 0x48 bytes each: +0x30
 * the matrix (the place in the fourth row), +0x34 the layers, bit 0 of +0x3E
 * that it has a matrix. */
static void drop_sized(const Mountain *m, uint32_t set)
{
    uint32_t i, k, n;

    for (i = 0; i < MEM32(set); i++) {
        uint32_t group = MEM32(set + 0xC + 4 * i), e = MEM32(group + 0xC);
        for (k = 0; k < MEM32(group); k++, e += 0x48) {
            uint32_t at = MEM32(e + 0x30) + 0x30;
            if (!(MEM8(e + 0x3E) & 1) || !MEM32(e + 0x34))
                continue;
            for (n = 0; n < m->sized; n++)
                if (fabsf(MEMF(at) - m->sized_at[n][0]) < 0.02f && fabsf(MEMF(at + 4) - m->sized_at[n][1]) < 0.02f
                    && fabsf(MEMF(at + 8) - m->sized_at[n][2]) < 0.02f) {
                    MEM32(e + 0x34) = 0;
                    if (s_trace)
                        fprintf(stderr, "  [MOUNTAIN] the game's shape at %.1f %.1f %.1f isn't in the model's size\n",
                                MEMF(at), MEMF(at + 4), MEMF(at + 8));
                    break;
                }
        }
    }
}

/* Around the question of how far a ball gets (recomp_manual.c): the level's
 * answer, then whether something of the mountain's is in the way before. */
void amped2_sweep_query(void (*level_query)(void))
{
    uint32_t set = g_eax, reach = g_ebx, back = MEM32(g_esp), ray = MEM32(g_esp + 4);
    uint32_t layers = MEM32(g_esp + 0xC), hit = MEM32(g_esp + 0x10), v;
    float r = MEMF(g_esp + 8), o[3], d[3], t, was;
    Mountain *m = layers & SOLID_LAYER ? mountain_for(set) : NULL;
    const MtnTris *all;
    int k, x, z, x0, x1, z0, z1, l, best = -1;

    if (m)
        for (k = 0; k < 3; k++) {
            o[k] = MEMF(ray + 4 * k);
            d[k] = MEMF(ray + 12 + 4 * k);
        }
    if (m && m->sized)
        drop_sized(m, set);
    level_query();
    if (!m || !m->solid.count)
        return;
    all = &m->solid;
    was = t = MEMF(reach);
    x0 = (int)floorf((fminf(o[0], o[0] + d[0]) - r) / MTN_CELL); x1 = (int)floorf((fmaxf(o[0], o[0] + d[0]) + r) / MTN_CELL);
    z0 = (int)floorf((fminf(o[2], o[2] + d[2]) - r) / MTN_CELL); z1 = (int)floorf((fmaxf(o[2], o[2] + d[2]) + r) / MTN_CELL);
    if (x1 - x0 > 16 || z1 - z0 > 16)
        return;
    for (x = x0; x <= x1; x++)
        for (z = z0; z <= z1; z++)
            for (l = all->head[cell_hash(x, z)]; l >= 0; l = all->next_buf[l * 2 + 1])
                if (meet_tri(&all->tri[all->next_buf[l * 2]], o, d, r, &t))
                    best = all->next_buf[l * 2];
    if (s_trace) {
        static int n;
        if (best >= 0 || was < 1 || n++ % 120 == 0)
            fprintf(stderr, "  [MOUNTAIN] sweep from %08X, %.2f %.2f %.2f by %.2f %.2f %.2f, radius %.2f, layers %X: "
                    "the level %s %.2f, solid %d at %.2f\n", back, o[0], o[1], o[2], d[0], d[1], d[2], r, layers,
                    g_eax & 0xFF ? "stops it at" : "lets it by", was, best, t);
    }
    if (best < 0)
        return;
    if (hit) {
        if (!(v = solid_vertices(&all->tri[best])))
            return;
        for (k = 0; k < 16; k++)
            MEM32(hit + 4 * k) = 0;
        MEM32(hit) = SOLID_LAYER;
        MEM32(hit + 0xC) = all->tri[best].of;
        hit_corners(hit, v, all->tri[best].n, 0);
    }
    MEMF(reach) = t;
    g_eax = (g_eax & 0xFFFFFF00u) | 1;
}
