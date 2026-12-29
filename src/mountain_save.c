/*
 * mountain_save.c - what a rider keeps from the custom runs.
 *
 * During a custom run the game reads and writes the career in a copy
 * (amped2_mountain_career in mountain.c), because the run's goals and scores
 * would else count as the disc's own on that level. What belongs to the rider
 * is taken out of the copy once the game has saved, and kept in
 * TDATA\4d530041\rea_mountains\, next to the saves:
 *
 *   <career>.txt             the rider's skills (Balance, Jump, ...), and how
 *                            many goals of custom runs have been paid
 *   <career>_<mountain>.lua  the goals reached there, as the game wrote them
 *   <career>_<mountain>.txt  the best scores there
 *
 * It comes back as the game reads the career's files, in the text on its way
 * to Lua: the goals and scores for a run on that mountain, the skills
 * for every career load, in the menus and on the disc's own runs too. A skill
 * is the higher of the two numbers, so it can be laid over the career any
 * number of times, and the game puts it in its own save the next time it
 * writes one. The career's files are never written here: they are signed, and
 * the game refuses one that doesn't match.
 */
#include <ctype.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "recomp/gen/recomp_types.h"
#include "host.h"
#include "kernel.h"
#include "xbox_memory_layout.h"
#ifdef _WIN32
#include <direct.h>
#endif

#define KEPT "\\Device\\Harddisk0\\Partition1\\TDATA\\4d530041\\rea_mountains"
#define COPY "\\Device\\Harddisk0\\Partition5\\rea_mtn_"
#define TEXT_MAX 0x8000u
#define SKILLS 5
#define FULL 14                         /* points a skill and its board take: 17 bars, up to 3 of them the rider's from the start */
#define STILL 30                        /* frames without a career file opened: the game has written them */

static const char *const s_skill[SKILLS] = { "Balance", "Jump", "Speed", "Spin", "Switch" };
typedef struct { int skill[SKILLS], paid; } Rider;

static char s_mountain[56], s_level[4], s_career[16];
static int s_dirty, s_still, s_records_kept;

/* ---- files ------------------------------------------------------------------ */

static FILE *open_at(const char *path, int writes)
{
    xbox_host_char host[MAX_PATH];
    if (!xbox_translate_path(path, host, MAX_PATH))
        return NULL;
#ifdef _WIN32
    return _wfopen(host, writes ? L"wb" : L"rb");
#else
    return fopen(host, writes ? "wb" : "rb");
#endif
}

/* A whole file, as a string; its size, or 0. */
static size_t load(const char *path, char *text, size_t size)
{
    FILE *f = open_at(path, 0);
    size_t n = f ? fread(text, 1, size - 1, f) : 0;
    if (f)
        fclose(f);
    text[n] = 0;
    return n;
}

/* Into a file of its own first, so one cut off never replaces a whole one. */
static int store(const char *path, const char *text, size_t n)
{
    xbox_host_char from[MAX_PATH], to[MAX_PATH];
    char part[MAX_PATH];
    FILE *f;
    int ok;

    if (xbox_translate_path(KEPT, to, MAX_PATH)) {
#ifdef _WIN32
        _wmkdir(to);
#else
        mkdir(to, 0755);
#endif
    }
    snprintf(part, sizeof part, "%s.part", path);
    if (!(f = open_at(part, 1))) {
        fprintf(stderr, "  [MOUNTAIN] can't write %s\n", part);
        return 0;
    }
    ok = fwrite(text, 1, n, f) == n;
    ok = fclose(f) == 0 && ok;
    if (!ok || !xbox_translate_path(part, from, MAX_PATH) || !xbox_translate_path(path, to, MAX_PATH))
        return 0;
#ifdef _WIN32
    return MoveFileExW(from, to, MOVEFILE_REPLACE_EXISTING) != 0;
#else
    return rename(from, to) == 0;
#endif
}

/* ---- the game's text ---------------------------------------------------------- */

/* Where the number of `\t<key> = <number>` starts, from p on, or NULL. */
static char *number_of(char *p, const char *key)
{
    size_t n = strlen(key);
    for (; p && (p = strstr(p, key)) != NULL; p += n)
        if (p[-1] == '\t' && !strncmp(p + n, " = ", 3) && isdigit((unsigned char)p[n + 3]))
            return p + n + 3;
    return NULL;
}

/* The part of a Career.boarder with the rider's own skills (the board has
 * BoardSkills before it), or NULL. */
static char *skills_in(char *text)
{
    return strstr(text, "\tSkills = ");
}

/* Is a file the game writes as text there to its end? */
static int whole(const char *text, size_t n)
{
    while (n && ((unsigned char)text[n - 1] <= ' '))
        n--;
    return n > 2 && text[n - 1] == '}';
}

/* ---- what is kept ---------------------------------------------------------------- */

static void rider_path(char *path, size_t size, const char *career)
{
    snprintf(path, size, KEPT "\\%s.txt", career);
}

static int rider_load(const char *career, Rider *r)
{
    char path[MAX_PATH], text[256], *p;
    int i;

    memset(r, 0, sizeof *r);
    rider_path(path, sizeof path, career);
    if (!load(path, text, sizeof text))
        return 0;
    for (i = 0; i < SKILLS; i++)
        if ((p = strstr(text, s_skill[i])) != NULL)
            r->skill[i] = atoi(p + strlen(s_skill[i]));
    if ((p = strstr(text, "Paid")) != NULL)
        r->paid = atoi(p + 4);
    return 1;
}

static int rider_store(const char *career, const Rider *r)
{
    char path[MAX_PATH], text[256];
    int i, n = 0;

    for (i = 0; i < SKILLS; i++)
        n += snprintf(text + n, sizeof text - n, "%s %d\n", s_skill[i], r->skill[i]);
    n += snprintf(text + n, sizeof text - n, "Paid %d\n", r->paid);
    rider_path(path, sizeof path, career);
    return store(path, text, (size_t)n);
}

/* Takes what the game has saved out of the copy. 0: not all written yet. */
static int collect(void)
{
    static char text[TEXT_MAX + 1];
    char path[MAX_PATH], name[40], *p, *q;
    size_t n;
    int i;

    snprintf(path, sizeof path, COPY "Career.boarder");
    n = load(path, text, sizeof text);
    if (n && text[0] == 'B') {
        Rider r;
        int more = 0;
        if (!whole(text, n))
            return 0;
        rider_load(s_career, &r);
        for (i = 0, p = skills_in(text); p && i < SKILLS; i++)
            if ((q = number_of(p, s_skill[i])) != NULL && atoi(q) > r.skill[i])
                r.skill[i] = atoi(q), more = 1;
        if (more && rider_store(s_career, &r))
            fprintf(stderr, "  [MOUNTAIN] kept the rider's skills: %d %d %d %d %d\n",
                    r.skill[0], r.skill[1], r.skill[2], r.skill[3], r.skill[4]);
    }
    snprintf(path, sizeof path, COPY "%s_Progress.lua", s_level);
    n = load(path, text, sizeof text);
    if (n && text[0] == 'P') {
        if (!whole(text, n))
            return 0;
        snprintf(path, sizeof path, KEPT "\\%s_%s.lua", s_career, s_mountain);
        if (store(path, text, n))
            fprintf(stderr, "  [MOUNTAIN] kept the goals of %s\n", s_mountain);
    }
    snprintf(path, sizeof path, COPY "Career.records");
    n = load(path, text, sizeof text);
    if (n && text[0] == 'R') {
        int high, media;
        if (!whole(text, n))
            return 0;
        snprintf(name, sizeof name, "%sHighScore", s_level);
        high = (p = number_of(text, name)) != NULL ? atoi(p) : 0;
        snprintf(name, sizeof name, "%sMediaScore", s_level);
        media = (p = number_of(text, name)) != NULL ? atoi(p) : 0;
        n = (size_t)snprintf(text, sizeof text, "HighScore %d\nMediaScore %d\n", high, media);
        snprintf(path, sizeof path, KEPT "\\%s_%s.txt", s_career, s_mountain);
        store(path, text, n);
    }
    fflush(stderr);
    return 1;
}

/* ---- from mountain.c and recomp_manual.c -------------------------------------------- */

void mountain_save_begin(const char *mountain, const char *level)
{
    snprintf(s_mountain, sizeof s_mountain, "%s", mountain);
    snprintf(s_level, sizeof s_level, "%s", level);
    s_career[0] = 0;
    s_dirty = s_still = s_records_kept = 0;
}

/* The game opens one of the career's files, in the copy. */
void mountain_save_opened(const char *career, const char *file, int writes)
{
    snprintf(s_career, sizeof s_career, "%s", career);
    s_still = 0;
    if (writes) {
        s_dirty = 1;
        if (!strcmp(file, "Career.records"))
            s_records_kept = 1;
    }
}

/* Every frame in a level. */
void amped2_mountain_tick(void)
{
    if (s_dirty && ++s_still >= STILL) {
        s_dirty = !collect();
        s_still = 0;
    }
}

/* The menu is back, and reads the career next. */
void mountain_save_end(void)
{
    if (s_dirty)
        collect();
    s_dirty = 0;
    s_mountain[0] = 0;
}

/* The goals reached on this mountain, or 0, with text as it was. */
uint32_t mountain_save_goals(char *text, uint32_t size)
{
    char path[MAX_PATH];
    FILE *f;
    if (!s_mountain[0] || !s_career[0])
        return 0;
    snprintf(path, sizeof path, KEPT "\\%s_%s.lua", s_career, s_mountain);
    if (!(f = open_at(path, 0)))
        return 0;
    fclose(f);
    return (uint32_t)load(path, text, size);
}

/* How many goals of custom runs this rider has got skill points for; add: so
 * many more. The game gives a point for every other goal of a career. */
int amped2_mountain_paid(int add)
{
    Rider r;
    if (!s_mountain[0] || !s_career[0])
        return 0;
    rider_load(s_career, &r);
    if (add) {
        r.paid += add;
        rider_store(s_career, &r);
    }
    return r.paid;
}

/* How many skill points there is still room for. The screen that hands them
 * out can't be left with one over, and nothing takes any once all is full. */
int amped2_mountain_room(void)
{
    static char text[TEXT_MAX + 1];
    char *board, *own, *p;
    Rider r;
    int i, n, room = 0;

    if (!load(COPY "Career.boarder", text, sizeof text) || !(own = skills_in(text))
        || !(board = strstr(text, "BoardSkills = ")))
        return 0;
    rider_load(s_career, &r);
    for (i = 0; i < SKILLS; i++) {
        n = (p = number_of(own, s_skill[i])) != NULL ? atoi(p) : 0;
        n = n > r.skill[i] ? n : r.skill[i];
        n += (p = number_of(board, s_skill[i])) != NULL && p < own ? atoi(p) : 0;
        room += n < FULL ? FULL - n : 0;
    }
    return room;
}

/* text with the number at p made another. Returns where the text goes on. */
static char *renumber(char *text, char *p, int value)
{
    char digits[16];
    size_t old = strspn(p, "0123456789"), n = (size_t)snprintf(digits, sizeof digits, "%d", value);
    if (strlen(text) + n - old >= TEXT_MAX)
        return p + old;
    memmove(p + n, p + old, strlen(p + old) + 1);
    memcpy(p, digits, n);
    return p + n;
}

/* The game has read a script, and it is on its way to Lua. If it is one of a
 * career's that something is kept for, returns 1 with the text to use
 * instead, in guest memory. */
int amped2_mountain_kept(uint32_t text, uint32_t size, uint32_t *va, uint32_t *n)
{
    static uint32_t room;
    char name[40], path[MAX_PATH], kept[128], *t, *p, *q;
    int i, changed = 0, boarder;

    if (size < 64 || size > TEXT_MAX / 2)
        return 0;
    boarder = !memcmp((const void *)XBOX_PTR(text), "BoarderDefinition", 17);
    if (!boarder && (memcmp((const void *)XBOX_PTR(text), "Records", 7) != 0
                     || !s_mountain[0] || !s_career[0] || s_records_kept))
        return 0;
    if (!room && !(room = xbox_HeapAlloc(TEXT_MAX, 16)))
        return 0;
    t = (char *)XBOX_PTR(room);
    memcpy(t, (const void *)XBOX_PTR(text), size);
    t[size] = 0;
    if (boarder) {
        /* Whose it is, it says itself: MeshFilename = "U:\\<career>\\Career.parts".
         * A replay has a Career.boarder too, under a name of its own. */
        char career[13];
        Rider r;
        if (!(p = strstr(t, "\"U:\\\\")) || strlen(p) < 24 || p[17] != '\\')
            return 0;
        memcpy(career, p + 5, 12);
        career[12] = 0;
        for (i = 0; i < 12; i++)
            if (!isxdigit((unsigned char)career[i]))
                return 0;
        if (!rider_load(career, &r) || !(p = skills_in(t)))
            return 0;
        for (i = 0; i < SKILLS; i++)
            if ((q = number_of(p, s_skill[i])) != NULL && atoi(q) < r.skill[i])
                renumber(t, q, r.skill[i]), changed = 1;
        if (changed)
            fprintf(stderr, "  [MOUNTAIN] career %s: skills from custom runs\n", career);
    } else {
        /* The disc's level has a record of its own, not this mountain's. */
        static const char *const score[] = { "HighScore", "MediaScore" };
        snprintf(path, sizeof path, KEPT "\\%s_%s.txt", s_career, s_mountain);
        load(path, kept, sizeof kept);
        for (i = 0; i < 2; i++) {
            snprintf(name, sizeof name, "%s%s", s_level, score[i]);
            if ((q = number_of(t, name)) != NULL) {
                renumber(t, q, (p = strstr(kept, score[i])) != NULL ? atoi(p + strlen(score[i])) : 0);
                changed = 1;
            }
        }
    }
    if (!changed)
        return 0;
    fflush(stderr);
    *va = room;
    *n = (uint32_t)strlen(t);
    return 1;
}
