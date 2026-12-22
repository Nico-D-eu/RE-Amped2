/*
 * mountain.c - player-made mountains: things to ride on top of the disc's.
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
 * mountain.bin, little-endian: "A2MT", u32 version (1), the level's name (4
 * bytes: "ML1"), its box as its collision tree has it (6 floats), u32
 * triangle count, then per triangle three vertices of 3 floats, clockwise or
 * not. The box alone doesn't tell the level: ML1 and ML2 are the same slope,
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

extern void (*g_xbox_path_hook)(const char *xbox_path);     /* the toolkit's kernel.h */

#define MTN_MAX_FILES 16
#define MTN_MAX_TRIS  20000
#define MTN_VERTEX    28            /* the level's vertex: position, normal, colour */
#define MTN_STEP      0.9f          /* how far below a surface the rider may be and still ride onto it */
#define MTN_CELL      16.0f
#define MTN_HASH      1024

typedef struct { float v[3][3]; float n[3]; float lo[2], hi[2]; } MtnTri;
typedef struct {
    char level[4];
    float box[6];
    int count;
    MtnTri *tri;
    int *next_buf;                  /* grid: head per bucket, (triangle, next) pairs */
    int head[MTN_HASH];
    int links, links_max;
    uint32_t guest;                 /* the vertices, in guest memory */
} Mountain;

static Mountain s_mtn[MTN_MAX_FILES];
static int s_count, s_trace;
static char s_level[4];                 /* the level loaded, "" before the first */
static void (*s_prev_hook)(const char *xbox_path);

static int same(const char *a, const char *b, int n)
{
    while (n > 0 && toupper((unsigned char)*a) == toupper((unsigned char)*b))
        a++, b++, n--;
    return n == 0;
}

/* Any path the game opens: "D:\\Levels\\ML1\\ML1.gfx" is a level being loaded. */
static void on_path(const char *path)
{
    const char *p;
    int i;

    if (s_prev_hook)
        s_prev_hook(path);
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

static int grid_add(Mountain *m, int t)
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

/* A pack's mountain.bin, at start-up. Missing is normal: most packs have none. */
void amped2_mountain_add(const char *path)
{
    FILE *f = fopen(path, "rb");
    Mountain *m = &s_mtn[s_count];
    char magic[4];
    uint32_t version = 0, count = 0, i;
    int k, j;

    if (!f)
        return;
    if (s_count == MTN_MAX_FILES
        || fread(magic, 1, 4, f) != 4 || memcmp(magic, "A2MT", 4) != 0
        || fread(&version, 4, 1, f) != 1 || version != 1
        || fread(m->level, 1, 4, f) != 4 || m->level[3] != 0
        || fread(m->box, 4, 6, f) != 6
        || fread(&count, 4, 1, f) != 1 || count == 0 || count > MTN_MAX_TRIS) {
        fprintf(stderr, "  [MOUNTAIN] %s: not a mountain file this version reads\n", path);
        fclose(f);
        return;
    }
    memset(m->head, 0xFF, sizeof m->head);
    m->tri = (MtnTri *)calloc(count, sizeof(MtnTri));
    for (i = 0; m->tri && i < count; i++) {
        MtnTri *t = &m->tri[m->count];
        float a[3], b[3], len;
        if (fread(t->v, 4, 9, f) != 9)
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
        /* Walls and slivers can't be stood on. */
        if (!(len > 1e-6f) || fabsf(t->n[1]) / len < 0.02f)
            continue;
        for (k = 0; k < 3; k++)
            t->n[k] /= t->n[1] < 0 ? -len : len;
        for (j = 0; j < 2; j++) {
            t->lo[j] = fminf(t->v[0][j * 2], fminf(t->v[1][j * 2], t->v[2][j * 2]));
            t->hi[j] = fmaxf(t->v[0][j * 2], fmaxf(t->v[1][j * 2], t->v[2][j * 2]));
        }
        if (grid_add(m, m->count))
            m->count++;
    }
    fclose(f);
    if (!m->count) {
        free(m->tri);
        free(m->next_buf);
        memset(m, 0, sizeof *m);
        return;
    }
    s_trace = getenv("AMPED2_MOUNTAIN_TRACE") != NULL;
    fprintf(stderr, "  [MOUNTAIN] %s: %s, %d triangles\n", path, m->level, m->count);
    if (!s_count++) {
        s_prev_hook = g_xbox_path_hook;
        g_xbox_path_hook = on_path;
    }
}

/* The mountain for this level. A level set is {count, ?, ?,
 * collision[count]}; a collision is {cells, ?, nodes, ...}, and the first
 * node starts with the box around the whole level. */
static Mountain *mountain_for(uint32_t set)
{
    static uint32_t last_nodes;
    static Mountain *last;
    uint32_t coll, nodes;
    int i, k;

    if (!s_count || !set || (int32_t)MEM32(set) <= 0)
        return NULL;
    coll = MEM32(set + 0xC);
    nodes = coll ? MEM32(coll + 8) : 0;
    if (!nodes)
        return NULL;
    if (nodes == last_nodes && last && memcmp(last->level, s_level, 4) == 0
        && MEMF(nodes) == last->box[0] && MEMF(nodes + 0x14) == last->box[5])
        return last;
    for (i = s_count - 1; i >= 0; i--) {
        if (memcmp(s_mtn[i].level, s_level, 4) != 0)
            continue;
        for (k = 0; k < 6 && fabsf(MEMF(nodes + 4 * k) - s_mtn[i].box[k]) < 0.01f; k++)
            ;
        if (k == 6)
            break;
    }
    if (i < 0)
        return NULL;
    last = &s_mtn[i];
    last_nodes = nodes;
    fprintf(stderr, "  [MOUNTAIN] this level has a mountain: %d triangles\n", last->count);
    return last;
}

extern void sub_0002CFD0(void);         /* operator new(size, tag) */
extern void sub_000411C0(void);         /* the normal of a hit: eax = hit, edi = out */

/* The vertices live in guest memory, because hit records point at them. */
static int guest_vertices(Mountain *m)
{
    uint32_t eax = g_eax, ecx = g_ecx, edx = g_edx, esp = g_esp, p;
    int i, j, k;

    if (m->guest)
        return m->guest != 1;
    g_esp -= 4; MEM32(g_esp) = 0;
    g_esp -= 4; MEM32(g_esp) = (uint32_t)m->count * 3 * MTN_VERTEX;
    g_esp -= 4; MEM32(g_esp) = 0;
    sub_0002CFD0();
    p = g_eax;
    g_eax = eax; g_ecx = ecx; g_edx = edx; g_esp = esp;
    m->guest = p ? p : 1;
    if (!p)
        return 0;
    for (i = 0; i < m->count; i++)
        for (j = 0; j < 3; j++, p += MTN_VERTEX) {
            for (k = 0; k < 3; k++) {
                MEMF(p + 4 * k) = m->tri[i].v[j][k];
                MEMF(p + 12 + 4 * k) = m->tri[i].n[k];
            }
            MEM32(p + 24) = 0;
        }
    return 1;
}

/* Every surface at x, z: the highest (feet == NULL), or the best to ride for
 * someone at *feet. Returns the triangle, or -1. */
static int find_surface(const Mountain *m, float x, float z, const float *feet,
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

static void fill_hit(const Mountain *m, int t, float u, float w, uint32_t hit, int fresh)
{
    static int turned = -1;             /* which way round the game winds its triangles */
    uint32_t v = m->guest + (uint32_t)t * 3 * MTN_VERTEX;
    const MtnTri *q = &m->tri[t];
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
    if (turned < 0) {
        uint32_t eax = g_eax, ebx = g_ebx, ecx = g_ecx, edx = g_edx, esi = g_esi, edi = g_edi, esp = g_esp;
        uint32_t out;
        MEM32(hit + 0x10) = v;
        MEM32(hit + 0x14) = v + (up ? 1 : 2) * MTN_VERTEX;
        MEM32(hit + 0x18) = v + (up ? 2 : 1) * MTN_VERTEX;
        MEM8(hit + 0x38) = 0;
        MEM32(hit + 0x3C) = 0;
        g_esp -= 16; out = g_esp;
        g_eax = hit; g_edi = out;
        g_esp -= 4; MEM32(g_esp) = 0;
        sub_000411C0();
        turned = MEMF(out + 4) < 0;
        g_eax = eax; g_ebx = ebx; g_ecx = ecx; g_edx = edx; g_esi = esi; g_edi = edi; g_esp = esp;
    }
    if (turned)
        up = !up;
    MEM32(hit + 0x10) = v;
    MEM32(hit + 0x14) = v + (up ? 1 : 2) * MTN_VERTEX;
    MEM32(hit + 0x18) = v + (up ? 2 : 1) * MTN_VERTEX;
    MEMF(hit + 0x2C) = up ? u : w;
    MEMF(hit + 0x30) = up ? w : u;
    MEM8(hit + 0x38) = 0;
    MEM32(hit + 0x3C) = 0;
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
    t = find_surface(m, x, z, nearest ? &y0 : NULL, &y, &u, &w);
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
