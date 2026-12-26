/* SPDX-License-Identifier: GPL-3.0-only */
/* SubSpace — generative ambient machine for the M-VAVE FM-1 (SubCore overlay).
 *
 * Ported 1:1 in architecture, parameters, pieces, modes, and controls from
 * AMB-1 (https://github.com/charlesvestal/fm1-amb) by Charles Vestal (MPL-2.0,
 * Secondary License compatible with GPL-3.0-only under MPL-2.0 §3.3).
 *
 * SubSpace changes:
 *   1. Integer-only SubCore DSP (Q15/Q16/Q32, zero floats, zero libgcc div64).
 *   2. Restyled deep-space UI (indigo-obsidian void, cyan bells, magenta pad,
 *      amber bass, teal pulse, ice-cyan freeze, orbital loop constellation).
 *   3. Subtle sonic updates:
 *      - Stereo orbital pad chorus (gentle anti-phase L/R voice detune)
 *      - Warm Q15 soft-clip tape saturation on the echo feedback path
 *      - Gentle fifth/octave shimmer air fed lightly into the reverb tail
 *
 * Controls (1:1 with AMB-1):
 *   KEYS            Scale pool: toggle pitch class in/out (root always stays)
 *   PLAY            Grow / rest (tails ring on)
 *   REC             Freeze chord & let reverb ring infinitely
 *   ARP             Bells page
 *   EDIT            Next chord now
 *   OCT- / OCT+     Bell octave (-2 .. +2)
 *   HOME/ENV/ARP/LFO/SEQ/FX/GLO   Pages: Garden/Pad/Bells/Bass/Pulse/Space/Setup
 *   KNOB 1..4       Active page's four parameters
 *   SELECT          Cycle pages
 *   ALGORITHM       Cycle mode (loads scale pool)
 *   PRESETS         Cycle piece (8 pieces)
 *   SAVE            Save session; hold 1.5s to reset piece to its recipe
 *   Hold any button 0.8s for an on-screen help card.
 */
#define APP_NAME "SUBSPACE"
#define CV_MAX (240u * 136u)
static void app_idle(void) {}
#define LCD_IDLE app_idle
#include "platform.c"
#include "acid_tables.h"

#if defined(DINGHY_HOST) || defined(SS_HOST_TEST)
#define SS_POOL
#else
#define SS_POOL __attribute__((section(".pool")))
#endif

/* @ENGINE_BEGIN */

/* =========================================================================
 * Constants & Tables (1:1 with AMB-1)
 * ========================================================================= */
#define SS_SR           44100u
#define SS_NLOOP        4u
#define SS_LOOP_MAX     29u
#define SS_NDRUM        3u
#define SS_NPAD         4u
#define SS_NPIECES      8u
#define SS_NMODES       8u
#define SS_NVIEWS       7u

#define SS_HDR_H        28
#define SS_MAIN_Y       28
#define SS_MAIN_H       136
#define SS_KNB_Y        164
#define SS_KNB_H        76

#define SS_PROJ_MAGIC   0x53535043u  /* "SSPC" */
#define SS_PROJ_FORMAT  2u

enum {
    MODE_IONIAN, MODE_DORIAN, MODE_PHRYGIAN, MODE_LYDIAN,
    MODE_MIXOLYDIAN, MODE_AEOLIAN, MODE_PENT_MAJ, MODE_PENT_MIN
};

static const char *const NOTE_NAME[12] = {
    "C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"
};
static const char *const MODE_NAME[SS_NMODES] = {
    "Ionian", "Dorian", "Phrygian", "Lydian",
    "Mixolyd.", "Aeolian", "Pent maj", "Pent min"
};
#define MP(a, b, c, d, e, f, g) \
    (uint16_t)((1u << (a)) | (1u << (b)) | (1u << (c)) | (1u << (d)) | (1u << (e)) | (1u << (f)) | (1u << (g)))
static const uint16_t MODE_POOL[SS_NMODES] = {
    MP(0, 2, 4, 5, 7, 9, 11),
    MP(0, 2, 3, 5, 7, 9, 10),
    MP(0, 1, 3, 5, 7, 8, 10),
    MP(0, 2, 4, 6, 7, 9, 11),
    MP(0, 2, 4, 5, 7, 9, 10),
    MP(0, 2, 3, 5, 7, 8, 10),
    MP(0, 2, 4, 7, 9, 9, 9),
    MP(0, 3, 5, 7, 10, 10, 10)
};
#undef MP

static const uint8_t LOOP_LEN[SS_NLOOP] = {13, 17, 23, 29};
static const uint8_t DRUM_N[SS_NDRUM] = {16, 12, 7};

/* MIDI 120..131 (C9..B9) phase increments for 44.1 kHz, 32-bit accumulator */
static const uint32_t INC_C9[12] = {
    815363807u, 863847862u, 915214929u, 969636441u, 1027294024u, 1088380105u,
    1153098554u, 1221665363u, 1294309365u, 1371273005u, 1452813141u, 1539201906u
};

/* Parameters: exact 28-entry order from AMB-1 */
enum {
    P_PAD, P_BELLS, P_BASS, P_PULSE,
    P_DENSITY, P_EVOLVE, P_DRIFT, P_HITS,
    P_ECHO, P_ETIME, P_REVERB, P_SIZE,
    P_BRIGHT, P_SWELL, P_BTONE, P_MOTION,
    P_TUNE, P_MIDI, P_TEMPO, P_ROOT, P_MODE, P_BOCT,
    P_PADTONE,
    P_BASSOCT, P_GLIDE, P_FIFTH,
    P_SWING, P_HATS,
    P_NPARAMS
};

typedef struct {
    const char *name;
    int16_t lo, hi, def;
} ss_param_t;

static const ss_param_t PARAMS[P_NPARAMS] = {
    {"Pad",       0, 100, 60},  {"Bells",     0, 100, 65},
    {"Bass",      0, 100, 45},  {"Pulse",     0, 100, 40},
    {"Density",   0, 100, 40},  {"Evolve",    0, 100, 35},
    {"Drift",     0, 100, 25},  {"Hits",      0, 100, 35},
    {"Echo",      0, 100, 45},  {"Echo time", 0,   5,  3},
    {"Reverb",    0, 100, 65},  {"Size",      0, 100, 80},
    {"Bright",    0, 100, 40},  {"Swell",     0, 100, 60},
    {"Bell tone", 0, 100, 50},  {"Motion",    0, 100, 50},
    {"Tune",    -50,  50,  0},  {"MIDI out",  0,   1,  1},
    {"Tempo",    30, 120, 72},  {"Root",      0,  11,  2},
    {"Mode",      0,   7,  1},  {"Bell oct", -2,   2,  0},
    {"Pad tone",  0,   1,  0},  {"Bass oct", -1,   1,  0},
    {"Glide",     0, 100, 20},  {"Fifth",     0, 100, 35},
    {"Swing",     0, 100,  0},  {"Hats",      0, 100, 50},
};

/* Eight pieces: exact recipes from AMB-1 */
static const struct {
    const char *name;
    int8_t v[P_NPARAMS];
} PIECES[SS_NPIECES] = {
    {"Garden",     {60, 65, 45, 40, 40, 35, 25, 35, 45, 3, 65, 80, 40, 60, 50, 50, 0, 1, 72,  2, 1,  0, 0,  0, 20, 35,  0, 50}},
    {"Departures", {35, 75,  0,  0, 35, 30, 40,  0, 30, 3, 70, 85, 20, 55,  5, 40, 0, 1, 60,  1, 0, -1, 0,  0, 30, 25,  0, 40}},
    {"Voices",     {85,  0, 25,  0, 30, 30, 50,  0, 20, 5, 80, 90, 67, 70, 30, 55, 0, 1, 56,  5, 5,  0, 1, -1, 45, 30,  0, 40}},
    {"Afternoon",  {50, 65, 35, 25, 55, 45, 20, 30, 50, 2, 60, 75, 60, 50, 60, 55, 0, 1, 84,  7, 3,  0, 0,  0, 15, 40, 15, 65}},
    {"Night Bus",  {45, 55, 55, 60, 45, 50, 15, 55, 55, 1, 55, 70, 35, 40, 75, 70, 0, 1, 96,  9, 5,  0, 0,  0, 10, 45, 30, 70}},
    {"Shoreline",  {40, 60, 30,  0, 30, 40, 40,  0, 85, 4, 55, 95, 30, 80,  0, 85, 0, 1, 64,  4, 6,  0, 0,  0, 40, 20,  0, 30}},
    {"Glass",      {35, 80, 30, 20, 60, 55, 25, 25, 45, 2, 65, 80, 55, 45, 90, 50, 0, 1, 76,  3, 7,  1, 0,  1, 10, 30, 10, 85}},
    {"Tides",      {55, 60, 40, 35, 45, 75, 10, 40, 50, 3, 65, 85, 60, 60, 55, 95, 0, 1, 70, 10, 4,  0, 1,  0, 25, 55, 10, 50}},
};

static const char *const ETIME_NAME[6] = {"1/4.", "1/2", "1/2.", "1 bar", "2 bar", "4 bar"};
static const uint16_t ETIME_Q16_BEATS[6] = {3, 4, 6, 8, 16, 32}; /* in 1/8-notes (half-beats) */

/* Pages (7 views, 4 knobs each — 1:1 with AMB-1) */
enum { V_GARDEN, V_PAD, V_BELLS, V_BASS, V_PULSE, V_SPACE, V_SETUP };
enum { K_LEDS = 100 };

static const char *const VIEW_NAME[SS_NVIEWS] = {
    "GARDEN", "PAD", "BELLS", "BASS", "PULSE", "SPACE", "SETUP"
};
static const uint8_t VIEW_KNOB[SS_NVIEWS][4] = {
    {P_TEMPO, P_EVOLVE,  P_MOTION,  P_DRIFT},
    {P_PAD,   P_SWELL,   P_BRIGHT,  P_PADTONE},
    {P_BELLS, P_DENSITY, P_BTONE,   P_BOCT},
    {P_BASS,  P_BASSOCT, P_GLIDE,   P_FIFTH},
    {P_PULSE, P_HITS,    P_SWING,   P_HATS},
    {P_ECHO,  P_ETIME,   P_REVERB,  P_SIZE},
    {P_ROOT,  P_TUNE,    P_MIDI,    K_LEDS},
};
static const char *const KNOB_LABEL[SS_NVIEWS][4] = {
    {"TEMPO", "EVOLVE",   "MOTION",   "DRIFT"},
    {"LEVEL", "SWELL",    "BRIGHT",   "COLOUR"},
    {"LEVEL", "DENSITY",  "TONE",     "OCTAVE"},
    {"LEVEL", "OCTAVE",   "GLIDE",    "FIFTH"},
    {"LEVEL", "HITS",     "SWING",    "HATS"},
    {"ECHO",  "ECHO TIME","REVERB",   "SIZE"},
    {"ROOT",  "TUNE",     "MIDI OUT", "LIGHTS"},
};

/* =========================================================================
 * Restyled Deep-Space UI Palette (RGB565)
 * ========================================================================= */
#define K_BG        RGB(8, 10, 26)      /* deep void indigo */
#define K_PANEL     RGB(18, 22, 48)     /* obsidian panel */
#define K_PANEL2    RGB(26, 30, 62)     /* raised card */
#define K_LINE      RGB(50, 58, 102)    /* nebula hairline */
#define K_DIM       RGB(142, 152, 196)  /* starlight dim */
#define K_TEXT      RGB(236, 238, 252)  /* crisp starlight */
#define K_ACC       RGB(96, 230, 250)   /* electric cyan accent */
#define K_BELL      RGB(96, 230, 250)   /* bells: cyan */
#define K_BELL_T    RGB(26, 62, 82)
#define K_PAD       RGB(245, 118, 200)  /* pad: magenta nebula */
#define K_PAD_T     RGB(68, 30, 64)
#define K_BASS      RGB(250, 184, 86)   /* bass: amber core */
#define K_BASS_T    RGB(72, 50, 24)
#define K_PULSE     RGB(94, 234, 198)   /* pulse: teal-jade */
#define K_PULSE_T   RGB(24, 64, 58)
#define K_FROST     RGB(130, 224, 255)  /* frozen: icy halo */
#define K_FROST_T   RGB(26, 56, 84)
#define K_SKY_TOP   RGB(6, 6, 24)
#define K_SKY_MID   RGB(24, 14, 58)
#define K_SKY_LOW   RGB(68, 22, 78)
#define K_WATER_TOP RGB(10, 12, 42)
#define K_WATER_BOT RGB(6, 18, 44)
#define K_CHROME    RGB(206, 214, 242)
#define K_HULL      RGB(36, 42, 84)
#define K_HULL_DARK RGB(18, 22, 48)
#define K_WHITE     RGB(255, 255, 255)
#define K_GOLD      RGB(255, 218, 102)
#define K_CORAL     RGB(255, 122, 78)

/* =========================================================================
 * Integer Math Helpers (zero float, zero libgcc div64)
 * ========================================================================= */
#if defined(__GNUC__) || defined(__clang__)
#define SS_INLINE static inline __attribute__((always_inline))
#else
#define SS_INLINE static inline
#endif

SS_INLINE int32_t m15(int32_t a, int32_t b)
{
    return (int32_t)(((int64_t)a * (int64_t)b) >> 15);
}

/* Fast 32-bit Q15 multiply: safe when |a|<=32767 and |b|<=65535 (product < 2^31) */
SS_INLINE int32_t m15_32(int32_t a, int32_t b)
{
    return (a * b) >> 15;
}

SS_INLINE int32_t sat16(int32_t x)
{
    if (x > 32767) return 32767;
    if (x < -32767) return -32767;
    return x;
}

SS_INLINE int32_t clamp_i32(int32_t x, int32_t lo, int32_t hi)
{
    if (x < lo) return lo;
    if (x > hi) return hi;
    return x;
}

/* Unity-gain odd-symmetric cubic soft-limiter: f(x) = x - (4/27)x^3 for |x|<1.5,
 * clamping smoothly to +/-32767 at |x|>=49152. Pure 32-bit, zero divisions. */
SS_INLINE int32_t soft_tape(int32_t x)
{
    int32_t neg = (x < 0);
    int32_t ax, h, u2, u3, c;
    if (x == (-2147483647 - 1)) return -32767;
    ax = neg ? -x : x;
    if (ax >= 49152) return neg ? -32767 : 32767;
    h = ax >> 1;
    u2 = (h * h) >> 13;
    u3 = (u2 * h) >> 14;
    c = ax - ((u3 * 4855) >> 15);
    if (c > 32767) c = 32767;
    return neg ? -c : c;
}

static int32_t ss_sin_vd[256];

static void ss_sin_init(void)
{
    uint32_t i;
    for (i = 0; i < 256u; i++) {
        int32_t a = SIN256[i];
        int32_t d = (int32_t)SIN256[(i + 1u) & 255u] - a;
        ss_sin_vd[i] = (int32_t)(((uint32_t)d << 16) | ((uint32_t)a & 0xFFFFu));
    }
}

SS_INLINE int32_t sn(uint32_t ph)
{
    int32_t vd = ss_sin_vd[ph >> 24];
    int32_t a = (int32_t)(int16_t)(vd & 0xFFFFu);
    int32_t d = vd >> 16;
    return a + ((d * (int32_t)((ph >> 16) & 255u)) >> 8);
}

SS_INLINE int32_t cs(uint32_t ph)
{
    return sn(ph + 0x40000000u);
}

static uint32_t note_inc(int32_t note)
{
    int32_t oct;
    uint32_t idx;
    if (note < 12) note = 12;
    if (note > 131) note = 131;
    oct = note / 12;
    idx = (uint32_t)(note % 12);
    return INC_C9[idx] >> (uint32_t)(10 - oct);
}

static uint32_t note_inc_tuned(int32_t note, int32_t tune_cents)
{
    uint32_t base = note_inc(note);
    int32_t fac_q15 = 32768 + tune_cents * 19; /* ~2^(1/1200)-1 = 18.93 / 32768 */
    return (uint32_t)(((uint64_t)base * (uint32_t)fac_q15) >> 15);
}

/* Quadratic volume curve: (v*v*32767)/10000, control-rate only */
static int32_t qvol(int32_t v)
{
    if (v <= 0) return 0;
    if (v >= 100) return 32767;
    return (v * v * 32767) / 10000;
}

/* Per-sample Q30 decay fraction for T60 in ms: 6.9 / 44.1 * 2^30 = 167996409 */
static uint32_t q30_decay_rate(uint32_t t60_ms)
{
    if (t60_ms < 10u) t60_ms = 10u;
    return 167996409u / t60_ms;
}

/* Marsaglia xorshift32 PRNG */
static uint32_t ss_rng_state = 0x51A7E9C3u;
static uint32_t ss_rnd(void)
{
    uint32_t x = ss_rng_state;
    x ^= x << 13;
    x ^= x >> 17;
    x ^= x << 5;
    ss_rng_state = x ? x : 1u;
    return ss_rng_state;
}
static int32_t ss_irand(int32_t n)
{
    return (n > 0) ? (int32_t)((ss_rnd() >> 8) % (uint32_t)n) : 0;
}
/* Random signed Q15 in [-32767, +32767] */
static int32_t ss_rand_q15(void)
{
    return (int32_t)((ss_rnd() >> 16) & 0xFFFFu) - 32768;
}

/* =========================================================================
 * Pure Music Helpers (Bjorklund Euclidean, Scale, Chord, Voice Leading)
 * ========================================================================= */
static uint32_t ss_euclid(int k, int n, int rot)
{
    uint32_t gb[32], m = 0;
    uint8_t gl[32];
    int ng, heads, tails, i, pos = 0;
    if (n <= 0 || n > 32 || k <= 0) return 0u;
    if (k > n) k = n;
    for (i = 0; i < n; i++) {
        gb[i] = (i < k) ? 1u : 0u;
        gl[i] = 1;
    }
    ng = n;
    heads = k;
    tails = n - k;
    while (tails > 1 && heads > 0) {
        int pairs = (heads < tails) ? heads : tails;
        for (i = 0; i < pairs; i++) {
            gb[i] |= gb[ng - pairs + i] << gl[i];
            gl[i] = (uint8_t)(gl[i] + gl[ng - pairs + i]);
        }
        if (heads > tails) {
            tails = heads - pairs;
            heads = pairs;
        } else {
            tails -= pairs;
            heads = pairs;
        }
        ng = heads + tails;
    }
    for (i = 0; i < ng; i++) {
        uint32_t j;
        for (j = 0; j < gl[i]; j++) {
            if ((gb[i] >> j) & 1u) {
                int p = (pos + (int)j + rot) % n;
                if (p < 0) p += n;
                m |= (1u << p);
            }
        }
        pos += gl[i];
    }
    return m;
}

static int ss_scale(uint32_t pool, int *steps)
{
    int i, n = 0;
    pool |= 1u;
    for (i = 0; i < 12; i++) {
        if (pool & (1u << i)) steps[n++] = i;
    }
    return n;
}

static int ss_chord_tones(uint32_t pool, int root, int deg, int *pcs)
{
    static const uint8_t OFF[7] = {0, 2, 4, 6, 1, 3, 5};
    int st[12], m = ss_scale(pool, st), want, n = 0, i, j;
    want = (m >= 6) ? 4 : 3;
    deg = ((deg % m) + m) % m;
    for (i = 0; i < 7 && n < want; i++) {
        int pc = (root + st[(deg + OFF[i]) % m]) % 12;
        int dup = 0;
        for (j = 0; j < n; j++) dup |= (pcs[j] == pc);
        if (!dup) pcs[n++] = pc;
    }
    return n;
}

static int nearest_midi(int from, int pc, int lo, int hi)
{
    int n = from + ((pc - from) % 12 + 12) % 12;
    if (n - from > 6) n -= 12;
    while (n < lo) n += 12;
    while (n > hi) n -= 12;
    return n;
}

static void ss_voice_lead(const int *from, const int *pcs, int nt, int *to, int lo, int hi)
{
    static const uint8_t PERM[24][4] = {
        {0, 1, 2, 3}, {0, 1, 3, 2}, {0, 2, 1, 3}, {0, 2, 3, 1}, {0, 3, 1, 2}, {0, 3, 2, 1},
        {1, 0, 2, 3}, {1, 0, 3, 2}, {1, 2, 0, 3}, {1, 2, 3, 0}, {1, 3, 0, 2}, {1, 3, 2, 0},
        {2, 0, 1, 3}, {2, 0, 3, 1}, {2, 1, 0, 3}, {2, 1, 3, 0}, {2, 3, 0, 1}, {2, 3, 1, 0},
        {3, 0, 1, 2}, {3, 0, 2, 1}, {3, 1, 0, 2}, {3, 1, 2, 0}, {3, 2, 0, 1}, {3, 2, 1, 0}
    };
    int t[4], p, v, best = 1 << 30;
    for (v = 0; v < 4; v++) t[v] = pcs[v < nt ? v : 0];
    for (p = 0; p < 24; p++) {
        int c = 0, n[4], a, b;
        for (v = 0; v < 4; v++) {
            n[v] = nearest_midi(from[v], t[PERM[p][v]], lo, hi);
            c += (n[v] > from[v]) ? (n[v] - from[v]) : (from[v] - n[v]);
        }
        for (a = 0; a < 4; a++)
            for (b = a + 1; b < 4; b++)
                if (n[a] == n[b]) c += 40;
        if (c < best) {
            best = c;
            for (v = 0; v < 4; v++) to[v] = n[v];
        }
    }
}

static void ss_chord_name(const int *pcs, int n, char *buf)
{
    uint32_t iv = 0;
    int i, k = 0, third, fifth;
    const char *q = "", *r;
    if (n <= 0) { buf[0] = '-'; buf[1] = 0; return; }
    r = NOTE_NAME[((pcs[0] % 12) + 12) % 12];
    for (i = 1; i < n; i++) iv |= 1u << ((pcs[i] - pcs[0] + 12) % 12);
    third = ((iv >> 4) & 1u) ? 4 : (((iv >> 3) & 1u) ? 3 : 0);
    fifth = ((iv >> 7) & 1u) ? 7 : (((iv >> 6) & 1u) ? 6 : (((iv >> 8) & 1u) ? 8 : 0));
    if (third == 4) {
        q = (fifth == 8) ? "aug" : ((iv >> 11) & 1u) ? "M7" : ((iv >> 10) & 1u) ? "7" :
            ((iv >> 9) & 1u) ? "6" : ((iv >> 2) & 1u) ? "add9" : "";
    } else if (third == 3) {
        if (fifth == 6)
            q = ((iv >> 10) & 1u) ? "m7b5" : ((iv >> 9) & 1u) ? "dim7" : "dim";
        else
            q = ((iv >> 10) & 1u) ? "m7" : ((iv >> 11) & 1u) ? "mM7" : ((iv >> 9) & 1u) ? "m6" :
                ((iv >> 2) & 1u) ? "madd9" : "m";
    } else {
        q = ((iv >> 5) & 1u) ? (((iv >> 10) & 1u) ? "7sus4" : "sus4") :
            ((iv >> 2) & 1u) ? "sus2" : "5";
    }
    while (*r) buf[k++] = *r++;
    while (*q) buf[k++] = *q++;
    buf[k] = 0;
}

/* =========================================================================
 * Persistence (settings_save / settings_load via SubCore)
 * ========================================================================= */
typedef struct {
    int16_t par[P_NPARAMS];
    uint16_t pool;
    int8_t rec_note[32][2];
    uint8_t rec_active;
    uint8_t rsv;
} ss_slot_t;

typedef struct {
    uint32_t magic;
    uint32_t format;
    int16_t par[P_NPARAMS];
    uint16_t pool;
    uint8_t leds;
    uint8_t piece;
    uint8_t rsv[2];
    ss_slot_t slot[SS_NPIECES];
} ss_proj_t;

static ss_proj_t proj;
static int8_t rec_note[32][2];
static volatile uint8_t e_rec;
static volatile uint8_t e_rec_clear;

static int is_global_par(int p) { return (p == P_TUNE || p == P_MIDI); }

static void piece_recipe(int i, ss_slot_t *s)
{
    int p, q;
    if (i < 0 || i >= (int)SS_NPIECES) i = 0;
    for (p = 0; p < P_NPARAMS; p++) s->par[p] = PIECES[i].v[p];
    s->pool = MODE_POOL[PIECES[i].v[P_MODE]];
    for (q = 0; q < 32; q++) s->rec_note[q][0] = s->rec_note[q][1] = 0;
    s->rec_active = 0;
    s->rsv = 0;
}

static void proj_take(const ss_slot_t *s)
{
    int p, q;
    for (p = 0; p < P_NPARAMS; p++) {
        if (!is_global_par(p)) proj.par[p] = s->par[p];
    }
    proj.pool = s->pool | 1u;
    for (q = 0; q < 32; q++) {
        rec_note[q][0] = s->rec_note[q][0];
        rec_note[q][1] = s->rec_note[q][1];
    }
    e_rec_clear = 0;
    e_rec = s->rec_active ? 2u : 0u;
}

static void proj_keep(void)
{
    int p, q;
    for (p = 0; p < P_NPARAMS; p++) proj.slot[proj.piece].par[p] = proj.par[p];
    proj.slot[proj.piece].pool = proj.pool | 1u;
    for (q = 0; q < 32; q++) {
        proj.slot[proj.piece].rec_note[q][0] = rec_note[q][0];
        proj.slot[proj.piece].rec_note[q][1] = rec_note[q][1];
    }
    proj.slot[proj.piece].rec_active = (e_rec != 0u) ? 1u : 0u;
}

static void proj_defaults(void)
{
    int i;
    uint8_t *z = (uint8_t *)&proj;
    for (i = 0; i < (int)sizeof(proj); i++) z[i] = 0;
    proj.magic = SS_PROJ_MAGIC;
    proj.format = SS_PROJ_FORMAT;
    for (i = 0; i < (int)SS_NPIECES; i++) piece_recipe(i, &proj.slot[i]);
    for (i = 0; i < P_NPARAMS; i++) proj.par[i] = PARAMS[i].def;
    proj_take(&proj.slot[0]);
    proj.leds = 1;
    proj.piece = 0;
}

static int proj_valid(void)
{
    int i;
    if (proj.magic != SS_PROJ_MAGIC || proj.format != SS_PROJ_FORMAT) return 0;
    if (proj.piece >= SS_NPIECES) return 0;
    for (i = 0; i < P_NPARAMS; i++) {
        if (proj.par[i] < PARAMS[i].lo || proj.par[i] > PARAMS[i].hi) return 0;
    }
    return (proj.pool & 1u) != 0u;
}

static void proj_load(void)
{
    int r = settings_load(&proj, sizeof(proj));
    if (r != 0 || !proj_valid()) proj_defaults();
    else proj_take(&proj.slot[proj.piece]);
}

static void proj_save(void)
{
    proj_keep();
    settings_save(&proj, sizeof(proj));
}

/* =========================================================================
 * Engine State (faithful integer port of AMB-1 DSP; ISR owns DSP state)
 * ========================================================================= */
static volatile int16_t e_par[P_NPARAMS];
static volatile uint16_t e_pool = 0x05ADu;
static volatile uint8_t e_ready = 0;
static volatile uint8_t e_playing = 1;
static volatile uint8_t e_frozen = 0;
static volatile uint8_t e_cmd_next = 0;
static volatile uint8_t e_cmd_regrow = 0;

/* Live keys + phrase recorder (main loop = single writer of ev_head/e_rec; ISR = single writer of ev_tail) */
#define SS_NEV   16u
#define SS_RECN  32u            /* 32 sixteenths = a 2-bar phrase */
#define REC_OFF  0u
#define REC_ARM  1u             /* recording the keys you play */
#define REC_LOOP 2u             /* replaying the phrase every 2 bars */
static volatile uint8_t ev_note[SS_NEV];
static volatile uint8_t ev_head = 0, ev_tail = 0;
static volatile uint8_t ui_rec_step = 0;

/* Shadow copies inside ISR so changes trigger smooth handoffs/rebuilds */
static int16_t s_par[P_NPARAMS];
static uint16_t s_pool = 0x05ADu;

/* Shared telemetry for screen */
static volatile uint8_t ui_chord_pcs[SS_NPAD] = {2, 5, 9, 0};
static volatile uint8_t ui_chord_n = 4;
static volatile uint8_t ui_pad_amp[SS_NPAD];
static volatile uint8_t ui_pad_peak = 0;
static volatile uint8_t ui_bass_level = 0;
static volatile uint8_t ui_bass_midi = 38;
static volatile uint8_t ui_bass_is_fifth = 0;
static volatile uint8_t ui_drift_q8 = 0;
static volatile uint8_t ui_loop_pos[SS_NLOOP];
static volatile uint8_t ui_loop_glow[SS_NLOOP];
static volatile uint8_t ui_drum_pos[SS_NDRUM];
static volatile uint32_t ui_drum_pat[SS_NDRUM];
static volatile uint8_t ui_drum_glow[SS_NDRUM];
static volatile uint32_t ui_bars = 0;
static volatile uint32_t ui_bell_seq = 0;
static volatile uint8_t ui_bell_last_loop = 0;
static volatile uint32_t ui_chord_seq = 0;
static volatile uint32_t ui_kick_seq = 0;
static volatile int8_t ui_arc = 0; /* -100..+100 */

/* Block-rate rendering scratch (32 samples) */
#define SS_BLK 32u
static int32_t mixl[SS_BLK], mixr[SS_BLK], rsend[SS_BLK], esend[SS_BLK];
static int32_t padl[SS_BLK], padr[SS_BLK];

/* Slow random motion modulators (0..5 pads, 6..8 echo) */
#define SS_NMOD 9
#define SS_NMOD_PAD 6
typedef struct {
    int32_t v;     /* Q15: -32767..+32767 */
    int32_t tgt;   /* Q15 */
    int32_t rate;  /* Q15 per block */
    uint32_t left; /* samples until next target */
} ss_mod_t;
static ss_mod_t s_mod[SS_NMOD];

/* Derived scalar parameters (Q15 unless noted) */
static int32_t pad_vol_q15 = 11796;
static int32_t bell_vol_q15 = 13844;
static int32_t bass_vol_q15 = 6635;
static int32_t pulse_vol_q15 = 5243;
static int32_t echo_send_q15 = 6635;
static int32_t rev_send_q15 = 13844;
static int32_t motion_q15 = 16384;
static int32_t evolve_q15 = 11469;
static int32_t btone_q15 = 16384;
static int32_t swing_q15 = 0;
static int32_t glide_k_q30 = 97391; /* 1/(0.25*44100) * 2^30 */
static int32_t arc_q15 = 0, arc_tgt_q15 = 0, arcm_q15 = 0;
static uint32_t arc_left = 0;
static int32_t pad_gate_q15 = 32767, pad_gain_q15 = 0;
static int32_t rev_in_gain_q15 = 32767;
static int32_t pl_decay_q15 = 29491, pl_decay_t_q15 = 29491, pl_dd2_q15 = 16384;
static int32_t echo_fb_q15 = 24773;
static int32_t hat_f_q15 = 29491;
static uint32_t hat_open_rate_q30 = 399991; /* ~420 ms */

/* Scale, chord, drift */
static int ss_nsteps = 7;
static int ss_steps[12];
static int chord_deg = 0;
static int chord_pcs[4] = {2, 5, 9, 0};
static int chord_n = 4;
static uint32_t step_len = 9187u; /* 16th note samples */
static uint32_t step_acc = 0;
static uint32_t sixteenth_count = 0;
static uint32_t drift_total = 0, drift_left = 0;
static uint8_t change_pending = 0, fifth_done = 0;

/* Pad voices (4 breathing voices) */
typedef struct {
    uint32_t ph;
    uint32_t inc;
    int32_t note, target;
    uint32_t t_q20;      /* 0..1048575 through breath */
    uint32_t rate_q20;   /* per 32-sample block */
    int32_t peak_q15;
    int32_t amp_q15;
    int32_t lp1, bp1, lp2, bp2;
    int32_t f1_q15, f2_q15;
    int32_t hf_q15;
    int32_t pan_q15;
    uint8_t hand;        /* 0 none, 1 fading out, 2 fading in */
    uint8_t voices;      /* 0 Rhodes, 1 Voices */
    uint8_t midi_note;
} pad_v_t;
static pad_v_t pads[SS_NPAD];
static int32_t plp_l1 = 0, plp_l2 = 0, plp_r1 = 0, plp_r2 = 0;

static const int32_t PAD_PAN_Q15[SS_NPAD] = {-18022, -5898, 5898, 18022}; /* -0.55..+0.55 */
static const uint16_t BREATH_Q8[SS_NPAD] = {256, 310, 366, 428};          /* 1.0, 1.21, 1.43, 1.67 */
static const uint32_t START_T_Q20[SS_NPAD] = {0u, 943718u, 859832u, 996147u};
static const uint16_t VOWEL_HZ[4][2] = {{320, 800}, {480, 900}, {730, 1090}, {530, 1840}};

/* Bass voice */
static uint32_t bass_ph = 0, bass_sub_ph = 0;
static int32_t bass_note_q8 = 38 << 8, bass_target_q8 = 38 << 8;
static int32_t bass_amp_q24 = 0;
static uint8_t bass_midi = 38, bass_rest = 0;

/* Bells (6 FM voices, 4 unequal loops) */
#define NBELL_V 8u
typedef struct {
    uint32_t cph, mph, cinc, minc;
    int32_t amp_q15;
    int32_t amp_q24;
    uint32_t adec_rate_q30;
    int32_t idx_q12;
    uint32_t idec_rate_q30;
    int32_t att_q15;
    int32_t gl_q15, gr_q15;
    int32_t wait;
    uint8_t on, loop;
} bell_v_t;
static bell_v_t bells[NBELL_V];
static int8_t loop_note[SS_NLOOP][SS_LOOP_MAX];
static uint8_t loop_vel[SS_NLOOP][SS_LOOP_MAX];
static uint8_t loop_pos[SS_NLOOP];
static uint8_t loop_rest[SS_NLOOP];
static const uint8_t LOOP_BASE[SS_NLOOP] = {72, 67, 79, 62};
static const int32_t LOOP_PAN_Q15[SS_NLOOP] = {-19661, 11469, 22938, -8192};
static const uint16_t LOOP_IDX_Q8[SS_NLOOP] = {256, 141, 384, 205};  /* 1.0, 0.55, 1.5, 0.8 */
static const uint16_t LOOP_DEC_Q8[SS_NLOOP] = {256, 346, 192, 410};  /* 1.0, 1.35, 0.75, 1.6 */
static const int8_t LOOP_RAT[SS_NLOOP] = {0, 0, 1, -1};
static const uint32_t BELL_RATIO_Q16[5] = {65536u, 131072u, 196608u, 229376u, 312607u}; /* 1, 2, 3, 3.5, 4.77 */

/* Euclidean drums */
typedef struct {
    uint32_t ph, inc, inc_end;
    int32_t amp_q24;
    uint32_t adec_rate_q30;
    int32_t att_q15;
    uint32_t mph[4];
    int32_t x1, x2;
    int32_t wait;
    uint8_t pend_vel;
    uint8_t on;
} drum_v_t;
static drum_v_t drums[SS_NDRUM];
static uint32_t drum_pat[SS_NDRUM];
static uint8_t drum_pos[SS_NDRUM];
static int drum_k[SS_NDRUM], drum_kb[SS_NDRUM], drum_rot[SS_NDRUM];
static int pulse_rest = 0;
static uint32_t hat_noise = 22222u;
static const uint8_t DRUM_KMAX[SS_NDRUM] = {5, 7, 3};
static const uint8_t DRUM_ROT[SS_NDRUM] = {0, 2, 3};
static const uint32_t HAT_INC[4] = {29645987u, 35995916u, 50906562u, 77913239u};

/* =========================================================================
 * Dattorro 13-line Plate Reverb (half-rate 22.05 kHz, power-of-two masks)
 * ========================================================================= */
#define DS(n) (((n) * 7409 + 5000) / 10000) /* plate runs at HALF rate: lengths halved */
#define PRE_N 662
#define EXC   DS(16)
enum { L_PRE, L_IN1, L_IN2, L_IN3, L_IN4, L_APL, L_D1L, L_AP2L, L_D2L, L_APR, L_D1R, L_AP2R, L_D2R, L_N };
static const int DL_LEN[L_N] = {
    1024, 128, 128, 512, 256,
    1024, 4096, 2048, 4096,
    1024, 4096, 2048, 4096
};
#define DL_TOTAL 25600
static int16_t pl_buf[DL_TOTAL] SS_POOL;
typedef struct {
    int16_t *b;
    int mask, i;
} dl_t;
static dl_t dl[L_N];
static int32_t pl_bw = 0, pl_damp_l = 0, pl_damp_r = 0;
static uint32_t pl_lfo_ph = 0;
static int32_t fx_es_prev = 0, fx_rs_prev = 0, fx_pl = 0, fx_pr = 0, fx_cl = 0, fx_cr = 0;
static uint32_t fx_par = 0;
static uint32_t shim_ph = 0;
static uint32_t shim_inc = 0;
static int32_t shim_env = 0;
#define SHIM_LEN 4096u
static SS_POOL int16_t shim_buf[SHIM_LEN];
static uint32_t shim_wr = 0;
static uint32_t shim_rd = 0;
static volatile uint8_t ui_shim_level = 0;

SS_INLINE int32_t dl_tap(const dl_t *d, int k)
{
    return (int32_t)d->b[(d->i - k) & d->mask];
}
SS_INLINE void dl_push(dl_t *d, int32_t x)
{
    d->b[d->i] = (int16_t)sat16(x);
    d->i = (d->i + 1) & d->mask;
}
/* Input diffusers: shift-only exact g = 0.75 (3/4) and 0.625 (5/8) */
SS_INLINE int32_t dl_ap_34(dl_t *d, int len, int32_t x)
{
    int32_t z = dl_tap(d, len);
    int32_t v = x - ((z * 3) >> 2);
    dl_push(d, v);
    return z + ((v * 3) >> 2);
}
SS_INLINE int32_t dl_ap_58(dl_t *d, int len, int32_t x)
{
    int32_t z = dl_tap(d, len);
    int32_t v = x - ((z * 5) >> 3);
    dl_push(d, v);
    return z + ((v * 5) >> 3);
}
SS_INLINE int32_t dl_ap_tank(dl_t *d, int len, int32_t x, int32_t g_q15)
{
    int32_t z = dl_tap(d, len);
    int32_t v = x - m15_32(z, g_q15);
    dl_push(d, v);
    return z + m15_32(sat16(v), g_q15);
}
/* LFO-modulated tank allpass with linear fractional Q8 interpolation (g = -0.7) */
SS_INLINE int32_t dl_ap_mod(dl_t *d, int base_len, int32_t mod_q8, int32_t x)
{
    int32_t len_q8 = (base_len << 8) + mod_q8;
    int k = len_q8 >> 8;
    int32_t fr = len_q8 & 255;
    int32_t z0 = dl_tap(d, k);
    int32_t z1 = dl_tap(d, k + 1);
    int32_t z = z0 + (((z1 - z0) * fr) >> 8);
    int32_t v = x + m15_32(z, 22938); /* -(-0.7) */
    dl_push(d, v);
    return z - m15_32(sat16(v), 22938);
}

static void plate_init(void)
{
    int16_t *p = pl_buf;
    int k, i;
    for (k = 0; k < L_N; k++) {
        dl[k].b = p;
        dl[k].mask = DL_LEN[k] - 1;
        dl[k].i = 0;
        p += DL_LEN[k];
    }
    for (i = 0; i < DL_TOTAL; i++) pl_buf[i] = 0;
    pl_bw = pl_damp_l = pl_damp_r = 0;
    fx_es_prev = fx_rs_prev = fx_pl = fx_pr = fx_cl = fx_cr = 0;
    fx_par = 0;
    pl_lfo_ph = 0;
    shim_ph = 0;
    shim_env = 0;
    for (i = 0; i < (int)SHIM_LEN; i++) shim_buf[i] = 0;
    shim_wr = 0;
    shim_rd = 0;
    ui_shim_level = 0;
}

SS_INLINE void plate_step(int32_t in_q15, int32_t mod_s_q8, int32_t mod_c_q8, int32_t *ol_q15, int32_t *or_q15)
{
    int32_t x, a, b, fb_l, fb_r, sl, sr;
    if (!dl[0].b) { *ol_q15 = *or_q15 = 0; return; }
    dl_push(&dl[L_PRE], in_q15 >> 1); /* store at Q14 for tank headroom */
    x = dl_tap(&dl[L_PRE], PRE_N);
    pl_bw += m15_32(x - pl_bw, 26214);   /* 0.8 (half-rate) input bandwidth LP */
    x = dl_ap_34(&dl[L_IN1], DS(142), pl_bw);
    x = dl_ap_34(&dl[L_IN2], DS(107), x);
    x = dl_ap_58(&dl[L_IN3], DS(379), x);
    x = dl_ap_58(&dl[L_IN4], DS(277), x);

    fb_l = dl_tap(&dl[L_D2R], DS(3163));
    fb_r = dl_tap(&dl[L_D2L], DS(3720));

    a = dl_ap_mod(&dl[L_APL], DS(672), mod_s_q8, x + m15_32(fb_l, pl_decay_q15));
    dl_push(&dl[L_D1L], a);
    b = dl_tap(&dl[L_D1L], DS(4453));
    pl_damp_l += m15_32(b - pl_damp_l, 21627); /* 0.66 (half-rate) */
    b = dl_ap_tank(&dl[L_AP2L], DS(1800), m15_32(pl_damp_l, pl_decay_q15), pl_dd2_q15);
    dl_push(&dl[L_D2L], b);

    a = dl_ap_mod(&dl[L_APR], DS(908), mod_c_q8, x + m15_32(fb_r, pl_decay_q15));
    dl_push(&dl[L_D1R], a);
    b = dl_tap(&dl[L_D1R], DS(4217));
    pl_damp_r += m15_32(b - pl_damp_r, 21627);
    b = dl_ap_tank(&dl[L_AP2R], DS(2656), m15_32(pl_damp_r, pl_decay_q15), pl_dd2_q15);
    dl_push(&dl[L_D2R], b);

    sl = dl_tap(&dl[L_D1R], DS(266)) + dl_tap(&dl[L_D1R], DS(2974)) - dl_tap(&dl[L_AP2R], DS(1913)) +
         dl_tap(&dl[L_D2R], DS(1996)) - dl_tap(&dl[L_D1L], DS(1990)) - dl_tap(&dl[L_AP2L], DS(187)) -
         dl_tap(&dl[L_D2L], DS(1066));
    sr = dl_tap(&dl[L_D1L], DS(353)) + dl_tap(&dl[L_D1L], DS(3627)) - dl_tap(&dl[L_AP2L], DS(1228)) +
         dl_tap(&dl[L_D2L], DS(2673)) - dl_tap(&dl[L_D1R], DS(2111)) - dl_tap(&dl[L_AP2R], DS(335)) -
         dl_tap(&dl[L_D2R], DS(121));
    /* Q14 * 0.6 -> Q15 = * 1.2 (pure 32-bit, overflow-safe) */
    *ol_q15 = ((sl >> 1) * 19661) >> 13;
    *or_q15 = ((sr >> 1) * 19661) >> 13;
}

/* =========================================================================
 * Dual-Head Quarter-Rate Tape Loop (5.6 s @ 11.025 kHz) + Half-Rate Echoplex
 * ========================================================================= */
#define TAPE_N       65536
#define TAPE_MASK    65535
#define TAPE_MAX_LEN 62000
#define TAPE_SR      11025u
#define PLEX_N       4096
#define PLEX_MASK    4095
#define PLEX_DELAY   3550
#define PLEX_TAP     1350
static int16_t tape_buf[TAPE_N] SS_POOL;
static int16_t plex_buf[PLEX_N] SS_POOL;
static int tape_w = 0, tape_ph = 0, plex_w = 0;
static int32_t tape_acc = 0, tape_lp = 0, tape_hp = 0;
static int32_t tape_p1 = 0, tape_p2 = 0, tape_c1 = 0, tape_c2 = 0;
static int32_t plex_lp = 0, plex_lp2 = 0;
static int32_t echo_len_q8 = (11025 * 2) << 8, echo_len_t_q8 = (11025 * 2) << 8;
static const int32_t HEAD2_Q15[5] = {24576, 21845, 20480, 16384, 12288}; /* 3/4, 2/3, 5/8, 1/2, 3/8 */
static int32_t head2_q15 = 24576, head2_t_q15 = 24576, head2_v_q15 = 0;
static int32_t fb_lean_q15 = 0;
static int32_t hg_q15[4] = {32767, 0, 0, 32767};
static uint32_t head_left = 0;

SS_INLINE int32_t tape_read_q15(int32_t d_q8)
{
    int k = d_q8 >> 8;
    int32_t fr = d_q8 & 255;
    int i0, i1;
    int32_t a, c;
    if (k < 1) k = 1;
    if (k > TAPE_MAX_LEN - 3) k = TAPE_MAX_LEN - 3;
    i0 = (tape_w - k) & TAPE_MASK;
    i1 = (i0 - 1) & TAPE_MASK;
    a = (int32_t)tape_buf[i0] << 1; /* stored in Q14 -> Q15 */
    c = (int32_t)tape_buf[i1] << 1;
    return a + (((c - a) * fr) >> 8);
}

static void echo_time_update(void)
{
    int idx = s_par[P_ETIME];
    int32_t tempo = s_par[P_TEMPO];
    uint32_t beat_s, t_s;
    if (idx < 0) idx = 0;
    if (idx > 5) idx = 5;
    if (tempo <= 0) tempo = 72;
    beat_s = (TAPE_SR * 60u) / (uint32_t)tempo;
    t_s = (ETIME_Q16_BEATS[idx] * beat_s) >> 1;
    while (t_s > (uint32_t)(TAPE_MAX_LEN - 8) && idx > 0) {
        idx--;
        t_s = (ETIME_Q16_BEATS[idx] * beat_s) >> 1;
    }
    if (t_s > (uint32_t)(TAPE_MAX_LEN - 8)) t_s = (uint32_t)(TAPE_MAX_LEN - 8);
    if (t_s < 64u) t_s = 64u;
    echo_len_t_q8 = (int32_t)(t_s << 8);
    if (echo_len_q8 <= 0) echo_len_q8 = echo_len_t_q8;
}

SS_INLINE void echoes_step_half(int32_t in_q15, int32_t *el, int32_t *er, int32_t *xl, int32_t *xr)
{
    int32_t y = (int32_t)plex_buf[(plex_w - PLEX_DELAY) & PLEX_MASK] << 1; /* Q14 -> Q15 */
    int32_t y2 = (int32_t)plex_buf[(plex_w - PLEX_TAP) & PLEX_MASK] << 1;
    plex_lp += m15_32(y - plex_lp, 18924);   /* 1 - (1 - 0.35)^2 = 0.5775 (half-rate) */
    plex_lp2 += m15_32(y2 - plex_lp2, 18924);
    plex_buf[plex_w] = (int16_t)(soft_tape(in_q15 + m15_32(plex_lp, 18022)) >> 1);
    plex_w = (plex_w + 1) & PLEX_MASK;
    *xl = plex_lp;
    *xr = plex_lp2;

    tape_acc += in_q15 + m15_32(plex_lp, 9830); /* 0.3 */
    if (++tape_ph >= 2) {
        int32_t wow_q15 = m15_32(m15_32(98, motion_q15), s_mod[5].v); /* +/-0.003 * motion */
        int32_t d_q8, h1, h2, fb, d2_q8;
        tape_ph = 0;
        echo_len_q8 += (echo_len_t_q8 - echo_len_q8) >> 10;
        head2_q15 += head2_v_q15;
        if (head2_q15 < 10000) head2_q15 = 10000;
        if (head2_q15 > 28000) head2_q15 = 28000;
        d_q8 = echo_len_q8 + (int32_t)(((int64_t)echo_len_q8 * (int64_t)wow_q15) >> 15);
        if (d_q8 > ((TAPE_MAX_LEN - 4) << 8)) d_q8 = (TAPE_MAX_LEN - 4) << 8;
        if (d_q8 < (16 << 8)) d_q8 = 16 << 8;
        d2_q8 = (int32_t)(((int64_t)d_q8 * (int64_t)head2_q15) >> 15);
        h1 = tape_read_q15(d_q8);
        h2 = tape_read_q15(d2_q8);
        tape_lp += m15_32(h1 + m15_32(fb_lean_q15, h2 - h1) - tape_lp, 18022); /* 0.55 */
        tape_hp += m15_32(tape_lp - tape_hp, 983);                          /* 0.03 */
        fb = tape_lp - tape_hp;
        tape_w = (tape_w + 1) & TAPE_MASK;
        tape_buf[tape_w] = (int16_t)(soft_tape((tape_acc >> 1) + m15_32(fb, echo_fb_q15)) >> 1);
        tape_acc = 0;
        tape_p1 = tape_c1;
        tape_p2 = tape_c2;
        tape_c1 = h1;
        tape_c2 = h2;
    }
    {
        int32_t h1 = tape_ph ? ((tape_p1 + tape_c1) >> 1) : tape_p1;
        int32_t h2 = tape_ph ? ((tape_p2 + tape_c2) >> 1) : tape_p2;
        *el = m15_32(h1, hg_q15[0]) + m15_32(h2, hg_q15[2]);
        *er = m15_32(h1, hg_q15[1]) + m15_32(h2, hg_q15[3]);
    }
}

/* =========================================================================
 * Engine Control Helpers (ISR context)
 * ========================================================================= */
static void scale_update(void)
{
    ss_nsteps = ss_scale(s_pool, ss_steps);
}

static void drums_rebuild(void)
{
    int d;
    for (d = 0; d < (int)SS_NDRUM; d++) {
        drum_kb[d] = drum_k[d] = (s_par[P_HITS] * DRUM_KMAX[d] + 50) / 100;
        drum_rot[d] = DRUM_ROT[d];
        drum_pat[d] = ss_euclid(drum_k[d], DRUM_N[d], drum_rot[d]);
        ui_drum_pat[d] = drum_pat[d];
    }
}

static void drums_evolve(void)
{
    int d = ss_irand((int)SS_NDRUM);
    int n = DRUM_N[d];
    if (!drum_kb[d]) return;
    if (ss_irand(2) == 0) {
        drum_rot[d] = (drum_rot[d] + (ss_irand(2) ? 1 : n - 1)) % n;
    } else {
        int k = drum_k[d] + (ss_irand(2) ? 1 : -1);
        if (k >= drum_kb[d] - 1 && k <= drum_kb[d] + 1 && k >= 1 && k <= n)
            drum_k[d] = k;
    }
    drum_pat[d] = ss_euclid(drum_k[d], n, drum_rot[d]);
    ui_drum_pat[d] = drum_pat[d];
}

static int rand_offset(void)
{
    if (ss_irand(100) < 72) {
        int o = 2 * ss_irand(chord_n > 0 ? chord_n : 1);
        return o + ((ss_irand(100) < 30) ? ss_nsteps : 0);
    }
    return 1 + 2 * ss_irand(3);
}

static int loop_count(uint32_t l)
{
    int i, c = 0;
    for (i = 0; i < (int)LOOP_LEN[l]; i++) c += (loop_note[l][i] >= 0);
    return c;
}

static int loop_target(void)
{
    int32_t mod_q15 = 32768 + ((26214 * arcm_q15) >> 15); /* 1 + 0.8*arcm */
    int32_t d = (s_par[P_DENSITY] * 5 * mod_q15) / (100 * 32768);
    if (d < 0) d = 0;
    if (d > 5) d = 5;
    return d + (ss_irand(100) < 50 ? 1 : 0);
}

static void loop_add(uint32_t l)
{
    int len = LOOP_LEN[l], i, s;
    for (i = 0; i < 8; i++) {
        s = ss_irand(len);
        if (loop_note[l][s] < 0) {
            loop_note[l][s] = (int8_t)rand_offset();
            loop_vel[l][s] = (uint8_t)(50 + ss_irand(50));
            return;
        }
    }
}

static int loop_pick(uint32_t l)
{
    int len = LOOP_LEN[l], i, s = ss_irand(len);
    for (i = 0; i < len; i++, s = (s + 1) % len)
        if (loop_note[l][s] >= 0) return s;
    return -1;
}

static void loop_populate(uint32_t l)
{
    int i, target = loop_target();
    for (i = 0; i < (int)SS_LOOP_MAX; i++) loop_note[l][i] = -1;
    if (s_par[P_DENSITY] > 0 && target == 0) target = 1;
    for (i = 0; i < target; i++) loop_add(l);
}

static void loop_pass(uint32_t l)
{
    int c = loop_count(l), t = loop_target(), s;
    for (; c < t; c++) loop_add(l);
    for (; c > t && (s = loop_pick(l)) >= 0; c--) loop_note[l][s] = -1;
    loop_rest[l] = (uint8_t)(ss_irand(32767) < (m15(evolve_q15, 4915) + m15(4915, arcm_q15 < 0 ? -arcm_q15 : 0)));
    if (ss_irand(32767) < m15(evolve_q15, 22938) && (s = loop_pick(l)) >= 0) {
        if (ss_irand(2) == 0) {
            loop_note[l][s] = (int8_t)rand_offset();
        } else {
            int d = ss_irand(LOOP_LEN[l]);
            if (loop_note[l][d] < 0) {
                loop_note[l][d] = loop_note[l][s];
                loop_vel[l][d] = loop_vel[l][s];
                loop_note[l][s] = -1;
            }
        }
    }
}

static void pad_breathe(pad_v_t *v, int i)
{
    int32_t base_ms = 4000 + s_par[P_SWELL] * 120;
    int32_t rnd_q8 = 218 + ss_irand(77); /* 0.85..1.15 */
    int32_t secs_ms = (base_ms * BREATH_Q8[i] * rnd_q8) >> 16;
    uint32_t frames;
    if (secs_ms < 2000) secs_ms = 2000;
    frames = ((uint32_t)secs_ms * 441u) / 10u;
    v->rate_q20 = (uint32_t)((1048576u * SS_BLK) / (frames > 64u ? frames : 64u));
    v->peak_q15 = 19661 + ss_irand(13106); /* 0.6..1.0 */
    v->note = v->target;
    v->voices = (uint8_t)(s_par[P_PADTONE] != 0);
    v->midi_note = (uint8_t)v->target;
}

static void pad_handoff(void)
{
    int i;
    for (i = 0; i < (int)SS_NPAD; i++) {
        pad_v_t *v = &pads[i];
        if (v->amp_q15 > 64 && (v->midi_note != v->target || v->voices != (uint8_t)(s_par[P_PADTONE] != 0)))
            v->hand = 1;
        else if (!v->hand)
            v->note = v->target;
    }
}

static void pad_leave(void)
{
    int i, k;
    for (i = 0; i < (int)SS_NPAD; i++) {
        pad_v_t *v = &pads[i];
        int pc = v->midi_note % 12, shared = 0;
        for (k = 0; k < chord_n; k++) shared |= (chord_pcs[k] == pc);
        if (v->amp_q15 > 64 && !shared && !v->hand)
            v->hand = 1;
        else if (v->amp_q15 <= 64 && !v->hand)
            v->note = v->target;
    }
}

static void bass_to_pc(int pc, uint8_t is5)
{
    int n = 36 + (pc % 12) + 12 * s_par[P_BASSOCT];
    if (n < 24) n = 24;
    if (n > 72) n = 72;
    bass_target_q8 = n << 8;
    bass_midi = (uint8_t)n;
    ui_bass_midi = bass_midi;
    ui_bass_is_fifth = is5;
}

static uint32_t drift_secs_from_par(int v)
{
    static const uint16_t DT[11] = {20, 26, 34, 45, 59, 77, 101, 133, 174, 229, 300};
    int idx, rem;
    if (v < 0) v = 0;
    if (v > 100) v = 100;
    idx = v / 10;
    rem = v % 10;
    return (idx >= 10) ? DT[10] : (uint32_t)(DT[idx] + ((DT[idx + 1] - DT[idx]) * rem) / 10);
}

static void drift_reset(void)
{
    uint32_t base_s = drift_secs_from_par(s_par[P_DRIFT]);
    uint32_t mult_q8 = 179u + (uint32_t)ss_irand(154); /* 0.7..1.3 */
    drift_total = ((base_s * mult_q8) >> 8) * SS_SR;
    drift_left = drift_total;
    fifth_done = 0;
}

static void pad_retarget(void)
{
    int from[SS_NPAD], to[SS_NPAD], i;
    chord_n = ss_chord_tones(s_pool, s_par[P_ROOT], chord_deg, chord_pcs);
    for (i = 0; i < (int)SS_NPAD; i++) {
        from[i] = pads[i].target ? pads[i].target : (50 + 7 * i);
        ui_chord_pcs[i] = (uint8_t)chord_pcs[i % chord_n];
    }
    ui_chord_n = (uint8_t)chord_n;
    ss_voice_lead(from, chord_pcs, chord_n, to, 48, 77);
    for (i = 0; i < (int)SS_NPAD; i++) pads[i].target = to[i];
}

static void chord_apply(int advance)
{
    static const uint8_t W7[7] = {40, 20, 10, 30, 30, 30, 4};
    if (advance) {
        int w[12], sum = 0, r, i;
        for (i = 0; i < ss_nsteps; i++) {
            w[i] = (i == chord_deg) ? 0 : (ss_nsteps == 7 ? W7[i] : (i == 0 ? 30 : 15));
            sum += w[i];
        }
        r = ss_irand(sum > 0 ? sum : 1);
        for (i = 0; i < ss_nsteps; i++) {
            r -= w[i];
            if (r < 0 && w[i] > 0) break;
        }
        if (i >= ss_nsteps) i = (chord_deg == 0) ? (ss_nsteps > 1 ? 1 : 0) : 0;
        chord_deg = i;
        pad_retarget();
        pad_leave();
        bass_to_pc(chord_pcs[0], 0);
        bass_rest = (uint8_t)(ss_irand(32767) < (m15(evolve_q15, 9830) + m15(8192, arcm_q15 < 0 ? -arcm_q15 : 0)));
        drift_reset();
        ui_chord_seq++;
    } else {
        pad_retarget();
        bass_to_pc(chord_pcs[0], 0);
    }
}

static int bell_note_for(uint32_t l, int off)
{
    int d = chord_deg + off;
    int oct = d / ss_nsteps;
    int s = ss_steps[d % ss_nsteps];
    int root = s_par[P_ROOT];
    int base = LOOP_BASE[l] - ((LOOP_BASE[l] - root) % 12 + 12) % 12;
    int n = base + s + 12 * oct + 12 * s_par[P_BOCT];
    while (n > 103) n -= 12;
    while (n < 36) n += 12;
    return n;
}

static void bell_voice(uint32_t l, int midi, int vel_q15, int32_t wait)
{
    uint32_t i, best = 0;
    int32_t lo = 0x7FFFFFFF;
    bell_v_t *v;
    int ri;
    int32_t t60_ms, idx_t_q12, bt2_q15, idec_ms;
    int32_t pan_q15 = LOOP_PAN_Q15[l];
    uint32_t pan_ph = (uint32_t)(((int32_t)(pan_q15 + 32768)) << 14); /* [0, 2^30] = [0, pi/2] */

    for (i = 0; i < NBELL_V; i++) {
        int32_t a = bells[i].on ? bells[i].amp_q15 : -1;
        if (a < lo) { lo = a; best = i; }
    }
    v = &bells[best];
    v->on = 1;
    v->loop = (uint8_t)l;
    v->cph = v->mph = 0;
    v->cinc = note_inc_tuned(midi, s_par[P_TUNE]);
    ri = (s_par[P_BTONE] * 5) / 101 + LOOP_RAT[l];
    if (ri < 0) ri = 0;
    if (ri > 4) ri = 4;
    v->minc = (uint32_t)(((uint64_t)v->cinc * (uint64_t)BELL_RATIO_Q16[ri]) >> 16);
    v->amp_q15 = vel_q15;
    v->amp_q24 = vel_q15 << 9;
    t60_ms = 4200 - (midi - 60) * 60;
    t60_ms = clamp_i32(t60_ms, 1600, 5000);
    t60_ms = (t60_ms * LOOP_DEC_Q8[l]) >> 8;
    v->adec_rate_q30 = q30_decay_rate((uint32_t)t60_ms);
    bt2_q15 = m15(btone_q15, btone_q15);
    /* (0.15 + 6.5*btone^2)/(2*pi) in Q12 (4096 = 1 turn) -> 98 + 4236*btone^2 */
    idx_t_q12 = 98 + ((bt2_q15 * 4236) >> 15);
    idx_t_q12 = (idx_t_q12 * LOOP_IDX_Q8[l]) >> 8;
    idx_t_q12 = (idx_t_q12 * (19661 + m15(13106, vel_q15))) >> 15;
    idx_t_q12 = (idx_t_q12 * (32768 + m15_32(8192, arcm_q15))) >> 15;
    v->idx_q12 = idx_t_q12;
    idec_ms = 350 + ((2600 * btone_q15) >> 15);
    v->idec_rate_q30 = q30_decay_rate((uint32_t)idec_ms);
    v->att_q15 = 0;
    v->gl_q15 = cs(pan_ph);
    v->gr_q15 = sn(pan_ph);
    v->wait = wait;
    ui_loop_glow[l] = 255;
    ui_bell_last_loop = (uint8_t)l;
    ui_bell_seq++;
    if (!e_frozen) shim_env = 4096;
}

static void trigger_bell(uint32_t l, int8_t offset)
{
    int n = bell_note_for(l, offset);
    int vel_q15 = (75 * 32767) / 100;
    bell_voice(l, n, vel_q15, 0);
}

static void bell_ring_slot(uint32_t l, uint32_t slot)
{
    int n = bell_note_for(l, loop_note[l][slot]);
    int vel_q15 = (loop_vel[l][slot] * 32767) / 100;
    int32_t wait = ss_irand(2600);
    bell_voice(l, n, vel_q15, wait);
    if (n + 12 <= 103 && ss_irand(32767) < (2621 + m15(3932, arcm_q15 > 0 ? arcm_q15 : 0))) {
        bell_voice(l, n + 12, (vel_q15 * 2) / 5, wait + 300 + ss_irand(2000));
    }
}

static void drum_fire(uint32_t d, int vel_q15)
{
    drum_v_t *v = &drums[d];
    v->on = 1;
    v->amp_q24 = vel_q15 << 9;
    v->att_q15 = 0;
    if (d == 0u) {
        uint32_t f_inc = note_inc_tuned(36 + chord_pcs[0], s_par[P_TUNE]);
        v->inc = (f_inc * 11u) / 5u; /* 2.2x pitch drop */
        v->inc_end = f_inc;
        v->adec_rate_q30 = q30_decay_rate(450u);
        ui_kick_seq++;
    } else if (d == 1u) {
        v->adec_rate_q30 = q30_decay_rate(60u);
        drums[2].adec_rate_q30 = q30_decay_rate(20u); /* closed hat chokes open */
    } else {
        v->adec_rate_q30 = hat_open_rate_q30;
    }
    ui_drum_glow[d] = 255;
}

static void tempo_set(void)
{
    int32_t t = s_par[P_TEMPO];
    if (t < 30) t = 30;
    if (t > 120) t = 120;
    step_len = (SS_SR * 15u) / (uint32_t)t;
}

static void ss_apply(int p, int v)
{
    s_par[p] = (int16_t)v;
    switch (p) {
    case P_PAD:   pad_vol_q15 = qvol(v); break;
    case P_BELLS: bell_vol_q15 = qvol(v); break;
    case P_BASS:  bass_vol_q15 = qvol(v); break;
    case P_PULSE: pulse_vol_q15 = qvol(v); break;
    case P_ECHO:  echo_send_q15 = qvol(v); break;
    case P_REVERB: rev_send_q15 = qvol(v); break;
    case P_HITS:  drums_rebuild(); break;
    case P_BASSOCT:
        if (ss_nsteps) bass_to_pc(bass_midi % 12, ui_bass_is_fifth);
        break;
    case P_GLIDE: {
        uint32_t ms = 20u + (uint32_t)v * 12u; /* 20..1220 ms */
        glide_k_q30 = (int32_t)(24347709u / ms);
        break;
    }
    case P_SWING: swing_q15 = (v * 32767) / 200; break; /* up to 0.5 step */
    case P_HATS: {
        int32_t open_ms = 600 - (v * 35) / 10;
        if (open_ms < 200) open_ms = 200;
        hat_f_q15 = clamp_i32(18022 + v * 164, 18022, 34406); /* 0.55..1.05 */
        hat_open_rate_q30 = q30_decay_rate((uint32_t)open_ms);
        break;
    }
    case P_DRIFT:
        if (drift_total > 0u) {
            uint32_t frac_q8 = (drift_left >> 8) * 256u / ((drift_total >> 8) + 1u);
            drift_total = drift_secs_from_par(v) * SS_SR;
            drift_left = (drift_total >> 8) * frac_q8;
        }
        break;
    case P_ETIME: echo_time_update(); break;
    case P_SIZE:
        pl_decay_t_q15 = 19661 + (v * 12288) / 100; /* 0.60..0.975 */
        echo_fb_q15 = 16384 + (v * 10486) / 100;    /* 0.50..0.82 */
        break;
    case P_EVOLVE: evolve_q15 = (v * 32767) / 100; break;
    case P_BTONE:  btone_q15 = (v * 32767) / 100; break;
    case P_PADTONE: pad_handoff(); break;
    case P_MOTION: motion_q15 = (v * 32767) / 100; break;
    case P_TEMPO:
        tempo_set();
        echo_time_update();
        break;
    case P_ROOT:
        shim_inc = (note_inc_tuned(72 + s_par[P_ROOT], s_par[P_TUNE]) * 3u) >> 1;
        if (ss_nsteps) {
            pad_retarget();
            pad_handoff();
            bass_to_pc(chord_pcs[0], 0);
        }
        break;
    case P_TUNE:
        shim_inc = (note_inc_tuned(72 + s_par[P_ROOT], s_par[P_TUNE]) * 3u) >> 1;
        break;
    default: break;
    }
}

static void engine_regrow(void)
{
    uint32_t l, i;
    scale_update();
    chord_deg = 0;
    pad_retarget();
    pad_handoff();
    bass_to_pc(chord_pcs[0], 0);
    bass_rest = 0;
    pulse_rest = 0;
    for (l = 0; l < SS_NLOOP; l++) {
        loop_pos[l] = 0;
        loop_rest[l] = 0;
        loop_populate(l);
    }
    for (i = 0; i < SS_NDRUM; i++) {
        drum_pos[i] = 0;
        drums[i].wait = 0;
    }
    drums_rebuild();
    drift_reset();
    change_pending = 0;
    ui_drift_q8 = 0;
}

static void engine_init(void)
{
    int i;
    ss_sin_init();
    plate_init();
    for (i = 0; i < TAPE_N; i++) tape_buf[i] = 0;
    for (i = 0; i < PLEX_N; i++) plex_buf[i] = 0;
    tape_w = plex_w = tape_ph = 0;
    tape_acc = tape_lp = tape_hp = tape_p1 = tape_p2 = tape_c1 = tape_c2 = 0;
    plex_lp = plex_lp2 = 0;
    plp_l1 = plp_l2 = plp_r1 = plp_r2 = 0;
    head2_q15 = head2_t_q15 = 24576;
    head2_v_q15 = 0;
    head_left = 0;
    echo_len_q8 = 0;
    arc_q15 = arc_tgt_q15 = arcm_q15 = 0;
    arc_left = 0;
    pad_gain_q15 = 0;
    pad_gate_q15 = e_playing ? 32767 : 0;
    rev_in_gain_q15 = 32767;
    sixteenth_count = 0;
    step_acc = 0;
    bass_ph = 0;
    bass_sub_ph = 0;
    bass_amp_q24 = 0;
    bass_rest = 0;
    ui_bass_level = 0;
    ui_pad_peak = 0;
    for (i = 0; i < SS_NMOD; i++) {
        s_mod[i].v = s_mod[i].tgt = s_mod[i].rate = 0;
        s_mod[i].left = 0;
    }
    for (i = 0; i < (int)NBELL_V; i++) bells[i].on = 0;
    for (i = 0; i < (int)SS_NDRUM; i++) {
        drums[i].on = 0;
        drums[i].wait = 0;
        drums[i].x1 = drums[i].x2 = 0;
        drums[i].ph = 0;
    }
    for (i = 0; i < (int)SS_NPAD; i++) {
        pads[i].ph = 0;
        pads[i].note = pads[i].target = 50 + 7 * i;
        pads[i].pan_q15 = PAD_PAN_Q15[i];
        pads[i].amp_q15 = 0;
        pads[i].lp1 = pads[i].bp1 = pads[i].lp2 = pads[i].bp2 = 0;
        pads[i].hf_q15 = 32767;
        pads[i].hand = 0;
        pads[i].midi_note = 0;
        pads[i].t_q20 = START_T_Q20[i];
        pads[i].rate_q20 = 150u;
    }
    s_pool = proj.pool | 1u;
    e_pool = s_pool;
    for (i = 0; i < P_NPARAMS; i++) {
        e_par[i] = proj.par[i];
        ss_apply(i, proj.par[i]);
    }
    shim_inc = (note_inc_tuned(72 + s_par[P_ROOT], s_par[P_TUNE]) * 3u) >> 1;
    pl_decay_q15 = pl_decay_t_q15;
    engine_regrow();
    for (i = 0; i < (int)SS_NPAD; i++) {
        pads[i].note = pads[i].target;
        pads[i].t_q20 = START_T_Q20[i];
        pad_breathe(&pads[i], i);
    }
    bass_note_q8 = bass_target_q8;
    echo_time_update();
    echo_len_q8 = echo_len_t_q8;
}

static void on_sixteenth(void)
{
    uint32_t l, d;
    int32_t pa_q15 = clamp_i32(32768 + ((42598 * arcm_q15) >> 15), 9830, 37683); /* 0.3..1.15 */

    ui_rec_step = (uint8_t)(sixteenth_count & (SS_RECN - 1u));
    if (e_rec == REC_LOOP) {
        uint32_t s = sixteenth_count & (SS_RECN - 1u), q;
        for (q = 0; q < 2u; q++) {
            int n = rec_note[s][q];
            if (n > 0) bell_voice((uint32_t)n & 3u, n, 22000, 0);
        }
    }

    if ((sixteenth_count & 15u) == 0u) {
        if (pulse_rest > 0) pulse_rest--;
        else if (ss_irand(32767) < m15(evolve_q15, 492)) pulse_rest = 2 + ss_irand(3);
        if (ss_irand(32767) < m15(evolve_q15, 8192)) drums_evolve();
    }
    if (s_par[P_PULSE] > 0) {
        for (d = 0; d < SS_NDRUM; d++) {
            uint8_t dp = drum_pos[d];
            ui_drum_pos[d] = dp;
            if (((drum_pat[d] >> dp) & 1u) && !pulse_rest) {
                int32_t v0 = (dp == 0) ? 31130 : 19661; /* 0.95 / 0.60 */
                int32_t vel = m15(v0 + ss_irand(8192), pa_q15);
                if (vel > 32767) vel = 32767;
                if ((sixteenth_count & 1u) && swing_q15 > 0) {
                    drums[d].wait = (int32_t)(((int64_t)step_len * (int64_t)swing_q15) >> 15);
                    drums[d].pend_vel = (uint8_t)(vel >> 8);
                } else {
                    drum_fire(d, vel);
                }
            }
            dp++;
            if (dp >= DRUM_N[d]) dp = 0;
            drum_pos[d] = dp;
        }
    }
    if ((sixteenth_count & 3u) == 0u) {
        for (l = 0; l < SS_NLOOP; l++) {
            uint8_t pos = loop_pos[l];
            ui_loop_pos[l] = pos;
            if (loop_note[l][pos] >= 0 && !loop_rest[l] && s_par[P_BELLS] > 0) {
                bell_ring_slot(l, pos);
            }
            pos++;
            if (pos >= LOOP_LEN[l]) {
                pos = 0;
                loop_pass(l);
            }
            loop_pos[l] = pos;
        }
    }
    if ((sixteenth_count & 15u) == 0u && change_pending && !e_frozen) {
        change_pending = 0;
        chord_apply(1);
    }
    sixteenth_count++;
    ui_bars = sixteenth_count;
}

static void control_block(uint32_t n)
{
    int i;
    /* Sync volatile parameter/pool changes from main loop cleanly */
    if (e_pool != s_pool) {
        s_pool = (uint16_t)((e_pool | 1u) & 0xFFFu);
        scale_update();
        if (chord_deg >= ss_nsteps) chord_deg = 0;
        pad_retarget();
        pad_handoff();
        bass_to_pc(chord_pcs[0], ui_bass_is_fifth);
    }
    for (i = 0; i < P_NPARAMS; i++) {
        if (e_par[i] != s_par[i]) ss_apply(i, e_par[i]);
    }
    if (e_cmd_regrow) { e_cmd_regrow = 0; engine_regrow(); }
    if (e_rec_clear) {
        uint32_t q;
        for (q = 0; q < SS_RECN; q++) rec_note[q][0] = rec_note[q][1] = 0;
        e_rec_clear = 0;
    }
    if (e_cmd_next) { e_cmd_next = 0; if (e_playing) change_pending = 1; else chord_apply(1); }

    /* Slow random modulators */
    for (i = 0; i < SS_NMOD; i++) {
        if (s_mod[i].left <= n) {
            uint32_t secs = 7u + (uint32_t)ss_irand(34);
            s_mod[i].tgt = ss_rand_q15();
            s_mod[i].left = secs * SS_SR;
            s_mod[i].rate = clamp_i32((int32_t)((32768u * 2u * n) / (secs * SS_SR)), 1, 32767);
        } else {
            s_mod[i].left -= n;
        }
        {
            int32_t d = s_mod[i].tgt - s_mod[i].v;
            int32_t st = m15(d, s_mod[i].rate);
            if (!st && d) st = (d > 0) ? 1 : -1;
            s_mod[i].v += st;
        }
    }

    /* Tape echo wandering stereo pan & second-head slide */
    for (i = 0; i < 2; i++) {
        int32_t p = clamp_i32((i ? 22938 : -22938) + m15(m15(29491, motion_q15), s_mod[6 + i].v), -32767, 32767);
        uint32_t ph = (uint32_t)((p + 32768) << 14);
        hg_q15[2 * i] = cs(ph);
        hg_q15[2 * i + 1] = sn(ph);
    }
    fb_lean_q15 = m15(8192, m15(motion_q15, 32768 + s_mod[8].v));
    if (head_left <= n) {
        head_left = (20u + (uint32_t)ss_irand(41)) * SS_SR;
        if (e_playing && !e_frozen && ss_irand(32767) < motion_q15)
            head2_t_q15 = HEAD2_Q15[ss_irand(5)];
    } else {
        head_left -= n;
    }
    {
        int32_t diff = head2_t_q15 - head2_q15;
        int32_t want = diff / 256;
        if (want > 4) want = 4;
        if (want < -4) want = -4;
        head2_v_q15 = want;
    }

    /* Slow ARC tide */
    if (arc_left <= n) {
        int32_t r = ss_rand_q15();
        arc_tgt_q15 = clamp_i32(r + (r > 0 ? 8192 : -8192), -32767, 32767);
        arc_left = (50u + (uint32_t)ss_irand(101)) * SS_SR;
    } else {
        arc_left -= n;
    }
    if (e_playing) {
        int32_t d = arc_tgt_q15 - arc_q15;
        arc_q15 += d / 2048;
    }
    arcm_q15 = m15(arc_q15, motion_q15);
    ui_arc = (int8_t)((arcm_q15 * 100) >> 15);

    /* Freeze crossfades (smooth, click-free, bounded tail) */
    {
        int32_t dtgt = e_frozen ? 32637 : pl_decay_t_q15; /* 0.996 vs 0.60..0.975 */
        int32_t dd = dtgt - pl_decay_q15;
        int32_t st = dd >> 6;
        if (!st && dd) st = (dd > 0) ? 1 : -1;
        pl_decay_q15 += st;
        pl_dd2_q15 = clamp_i32(pl_decay_q15 + 4915, 8192, 16384);
    }
    {
        int32_t rtgt = e_frozen ? 0 : 32767;
        int32_t dr = rtgt - rev_in_gain_q15;
        int32_t st = dr >> 5;
        if (!st && dr) st = (dr > 0) ? 1 : -1;
        rev_in_gain_q15 += st;
    }

    /* Pad gate smooth fade (no cut on PLAY/PAUSE) */
    pad_gate_q15 = e_playing ? 32767 : 0;
    {
        int32_t dg = pad_gate_q15 - pad_gain_q15;
        int32_t max_step = e_playing ? 12 : 5; /* ~2s in / ~5s out */
        if (dg > max_step) dg = max_step;
        if (dg < -max_step) dg = -max_step;
        pad_gain_q15 += dg;
    }

    /* Chord drift timer */
    if (e_playing && !e_frozen && !change_pending) {
        if (drift_left <= n) {
            drift_left = 0;
            change_pending = 1;
        } else {
            drift_left -= n;
        }
        if (!fifth_done && drift_left < (drift_total >> 1)) {
            fifth_done = 1;
            if (ss_irand(100) < s_par[P_FIFTH] && chord_n >= 3)
                bass_to_pc(chord_pcs[2], 1);
        }
        ui_drift_q8 = (drift_total > 0u)
            ? (uint8_t)(((drift_total - drift_left) >> 8) * 255u / ((drift_total >> 8) + 1u))
            : 0u;
    }
}

/* Smooth cosine breath curve: 0..0.4 rise, 0.4..0.55 hang, 0.55..0.9 fall, 0.9..1.0 rest */
static int32_t pad_breath_curve(uint32_t t_q20)
{
    if (t_q20 < 419430u) {
        uint32_t ph = t_q20 * 5120u; /* 0..0.4 -> 0..pi (0x80000000) */
        return 16384 - (cs(ph) >> 1);
    }
    if (t_q20 < 576717u) return 32767;
    if (t_q20 < 943718u) {
        uint32_t ph = (t_q20 - 576717u) * 5851u; /* 0..0.35 -> 0..pi */
        return 16384 + (cs(ph) >> 1);
    }
    return 0;
}

static void render_pad_block(uint32_t n)
{
    uint32_t i, j;
    int32_t g_q15 = pad_vol_q15 >> 1; /* pad_vol * 0.5 */
    int32_t bright_q15 = (s_par[P_BRIGHT] * 32767) / 100;
    int32_t lp_c_q15;
    uint8_t pk = 0;

    for (j = 0; j < n; j++) padl[j] = padr[j] = 0;

    for (i = 0; i < SS_NPAD; i++) {
        pad_v_t *v = &pads[i];
        int32_t br_q15, tgt_q15, idx_q15, gl_q15, gr_q15;
        int32_t pn, det_q15, vw_q15, a, f_frac, f1_hz, f2_hz;
        uint32_t pan_ph, ph, inc;
        int32_t amp;

        if (v->hand == 1) {
            v->hf_q15 -= 24;
            if (v->hf_q15 <= 0) {
                v->hf_q15 = 0;
                v->hand = 2;
                v->t_q20 = 157286u; /* 0.15 */
                pad_breathe(v, (int)i);
            }
        } else if (v->hand == 2) {
            v->hf_q15 += 14;
            if (v->hf_q15 >= 32767) { v->hf_q15 = 32767; v->hand = 0; }
        }
        v->t_q20 += v->rate_q20;
        if (v->t_q20 >= 1048576u) {
            v->t_q20 -= 1048576u;
            pad_breathe(v, (int)i);
        }

        if (v->amp_q15 < 8 && pad_gain_q15 < 16) {
            v->amp_q15 = 0;
            ui_pad_amp[i] = 0;
            continue;
        }

        det_q15 = m15_32(m15_32(150, motion_q15), s_mod[i].v); /* subtle tape drift */
        inc = (uint32_t)(((uint64_t)note_inc_tuned(v->note, s_par[P_TUNE]) * (uint32_t)(32768 + det_q15)) >> 15);
        v->inc = inc;
        br_q15 = pad_breath_curve(v->t_q20);
        tgt_q15 = m15_32(m15_32(m15_32(br_q15, v->peak_q15), pad_gain_q15), v->hf_q15);
        if (v->amp_q15 < 4 && tgt_q15 == 0) {
            v->amp_q15 = 0;
            ui_pad_amp[i] = 0;
            continue;
        }
        idx_q15 = m15_32(1311 + m15_32(3277, bright_q15) + m15_32(3277, br_q15),
                         32768 + m15_32(13107, arcm_q15)); /* Rhodes bloom */
        idx_q15 = clamp_i32(idx_q15 + m15_32(m15_32(1400, motion_q15), s_mod[i].v), 400, 16384);

        pn = clamp_i32(v->pan_q15 + m15_32(m15_32(11469, motion_q15), s_mod[(i + 3u) % SS_NMOD_PAD].v), -32767, 32767);
        pan_ph = (uint32_t)((pn + 32768) << 14);
        gl_q15 = m15_32(cs(pan_ph), g_q15);
        gr_q15 = m15_32(sn(pan_ph), g_q15);

        ph = v->ph;
        amp = v->amp_q15;

        if (!v->voices) {
            /* Rhodes: clean 1:1 FM blooming with breath */
            for (j = 0; j < n; j++) {
                int32_t m = m15_32(sn(ph), idx_q15);
                int32_t x = sn(ph + ((uint32_t)m << 17)) + (sn(ph << 1) >> 3);
                ph += inc;
                amp += (tgt_q15 - amp) >> 7;
                x = m15_32(x, amp);
                padl[j] += m15_32(x, gl_q15);
                padr[j] += m15_32(x, gr_q15);
            }
        } else {
            /* Vowel formant frequencies for Voices mode (Chamberlin SVF f = 2*sin(pi*fc/SR)) */
            int32_t lp1s = v->lp1, bp1s = v->bp1, lp2s = v->lp2, bp2s = v->bp2;
            int32_t f1, f2;
            vw_q15 = clamp_i32(bright_q15 + m15_32(8192, arcm_q15) + m15_32(m15_32(6554, motion_q15), s_mod[(i + 2u) % SS_NMOD_PAD].v),
                               0, 32767);
            vw_q15 = (vw_q15 * 3 * 32760) >> 15;
            a = vw_q15 >> 15;
            if (a > 2) a = 2;
            f_frac = vw_q15 & 32767;
            f1_hz = VOWEL_HZ[a][0] + (((VOWEL_HZ[a + 1][0] - VOWEL_HZ[a][0]) * f_frac) >> 15);
            f2_hz = VOWEL_HZ[a][1] + (((VOWEL_HZ[a + 1][1] - VOWEL_HZ[a][1]) * f_frac) >> 15);
            f1 = clamp_i32(sn((uint32_t)f1_hz * 48695u) << 1, 800, 12000);
            f2 = clamp_i32(sn((uint32_t)f2_hz * 48695u) << 1, 1600, 18000);
            v->f1_q15 = f1;
            v->f2_q15 = f2;

            /* Voices: mellow triangle + band-limited 3-harmonic saw + sine -> dual vowel SVF */
            for (j = 0; j < n; j++) {
                uint32_t p0 = ph;
                int32_t tri = (int32_t)((p0 & 0x80000000u) ? (0xFFFFFFFFu - p0) : p0);
                int32_t saw3, exc, hp1, hp2, bp1, bp2, lp1, x;
                ph = p0 + inc;
                amp += (tgt_q15 - amp) >> 7;
                tri = (tri >> 16) - 16384;
                saw3 = (sn(p0) >> 1) - (sn(p0 << 1) >> 2) + m15_32(sn(p0 * 3u), 5461);
                exc = (tri + (saw3 >> 1) + (sn(p0) >> 1)) >> 2;
                hp1 = exc - lp1s - m15_32(bp1s, 14746); /* k = 0.45 */
                bp1s = clamp_i32(bp1s + m15_32(hp1, f1), -32767, 32767);
                lp1s = clamp_i32(lp1s + m15_32(bp1s, f1), -32767, 32767);
                hp2 = exc - lp2s - m15_32(bp2s, 9830);  /* k = 0.30 */
                bp2s = clamp_i32(bp2s + m15_32(hp2, f2), -32767, 32767);
                lp2s = clamp_i32(lp2s + m15_32(bp2s, f2), -32767, 32767);
                bp1 = m15_32(bp1s, 14746);
                bp2 = m15_32(bp2s, 9830);
                lp1 = m15_32(lp1s, 14746);
                x = (bp1 + (bp2 >> 1) + lp1) << 1;
                x = ((x >> 1) * amp) >> 14;
                padl[j] += m15_32(x, gl_q15);
                padr[j] += m15_32(x, gr_q15);
            }
            v->lp1 = lp1s;
            v->bp1 = bp1s;
            v->lp2 = lp2s;
            v->bp2 = bp2s;
        }
        v->ph = ph;
        v->amp_q15 = amp;
        ui_pad_amp[i] = (uint8_t)(amp >> 7);
        if (ui_pad_amp[i] > pk) pk = ui_pad_amp[i];
    }
    ui_pad_peak = pk;

    /* 12 dB two-pole pad bus low-pass (warm analog roll-off: ~600..6500 Hz) */
    lp_c_q15 = clamp_i32(2800 + (s_par[P_BRIGHT] * 140) + (arcm_q15 >> 4), 1600, 19000);
    {
        int32_t l1 = plp_l1, l2 = plp_l2, r1 = plp_r1, r2 = plp_r2;
        for (j = 0; j < n; j++) {
            int32_t ssum;
            l1 += (((padl[j] - l1) >> 1) * lp_c_q15) >> 14;
            l2 += (((l1 - l2) >> 1) * lp_c_q15) >> 14;
            r1 += (((padr[j] - r1) >> 1) * lp_c_q15) >> 14;
            r2 += (((r1 - r2) >> 1) * lp_c_q15) >> 14;
            ssum = l2 + r2;
            mixl[j] += m15_32(l2, 26214);          /* 0.8 */
            mixr[j] += m15_32(r2, 26214);
            rsend[j] += ((ssum >> 1) * 19661) >> 14; /* 0.6 */
            esend[j] += ((ssum >> 1) * 6554) >> 14;  /* 0.2 */
        }
        plp_l1 = l1;
        plp_l2 = l2;
        plp_r1 = r1;
        plp_r2 = r2;
    }
}

static void render_bass_block(uint32_t n)
{
    uint32_t j, inc, sinc, ph, sph;
    int32_t g_q15 = m15_32(bass_vol_q15, 13763); /* 0.42 */
    int32_t tgt_q24 = (e_playing && !bass_rest) ? (32767 << 9) : 0;
    int32_t amp24 = bass_amp_q24;
    int32_t step_q24 = (tgt_q24 > amp24) ? 152 : -95; /* ~2.5 s up, ~4 s down */
    if (amp24 < 256 && (!e_playing || bass_rest || g_q15 == 0)) {
        bass_amp_q24 = 0;
        ui_bass_level = 0;
        return;
    }
    /* Smooth pitch glide (control rate) */
    {
        int32_t dn = bass_target_q8 - bass_note_q8;
        int32_t ds = (int32_t)(((int64_t)dn * (int64_t)glide_k_q30) >> 30);
        if (!ds && dn) ds = (dn > 0) ? 1 : -1;
        bass_note_q8 += ds;
    }
    {
        int32_t n0 = bass_note_q8 >> 8;
        int32_t frac = bass_note_q8 & 255;
        uint32_t i0 = note_inc_tuned(n0, s_par[P_TUNE]);
        uint32_t i1 = note_inc_tuned(n0 + 1, s_par[P_TUNE]);
        inc = i0 + (uint32_t)(((uint64_t)(i1 - i0) * (uint32_t)frac) >> 8);
    }
    ph = bass_ph;
    sph = bass_sub_ph;
    sinc = inc >> 1;
    for (j = 0; j < n; j++) {
        int32_t x, amp_q15;
        if (step_q24 > 0) {
            amp24 += step_q24;
            if (amp24 > tgt_q24) amp24 = tgt_q24;
        } else {
            amp24 += step_q24;
            if (amp24 < tgt_q24) amp24 = tgt_q24;
        }
        /* Dedicated sub-octave phase accumulator keeps 36.7 Hz sub continuous with zero wrap buzz */
        x = m15_32(sn(ph), 24576) + m15_32(sn(sph), 14746) + m15_32(sn(ph << 1), 3932);
        ph += inc;
        sph += sinc;
        amp_q15 = amp24 >> 9;
        x = m15_32(m15_32(x, amp_q15), g_q15);
        mixl[j] += x;
        mixr[j] += x;
        rsend[j] += m15_32(x, 2621); /* 0.08 */
    }
    bass_ph = ph;
    bass_sub_ph = sph;
    bass_amp_q24 = amp24;
    ui_bass_level = (uint8_t)(amp24 >> 16);
}

static void render_bells_block(uint32_t n)
{
    uint32_t i, j;
    int32_t g_q15 = m15_32(bell_vol_q15, 20316); /* 0.62 */
    int32_t arate_q15 = 13 + (((btone_q15 > 16384 ? 32767 : btone_q15 * 2) * 183) >> 15);
    int any_bell = 0;
    for (i = 0; i < NBELL_V; i++) {
        bell_v_t *v = &bells[i];
        uint32_t cph, mph, cinc, minc;
        int32_t att, amp24, idx12, gl, gr, rem, damp_step, didx_step;
        if (!v->on) continue;
        j = 0;
        if (v->wait > 0) {
            if ((uint32_t)v->wait >= n) {
                v->wait -= (int32_t)n;
                continue;
            }
            j = (uint32_t)v->wait;
            v->wait = 0;
        }
        if (!any_bell) {
            uint32_t z;
            for (z = 0; z < n; z++) padl[z] = 0; /* reuse consumed padl as mono bell send sum */
            any_bell = 1;
        }
        cph = v->cph;
        mph = v->mph;
        cinc = v->cinc;
        minc = v->minc;
        att = v->att_q15;
        amp24 = v->amp_q24;
        idx12 = v->idx_q12;
        gl = v->gl_q15;
        gr = v->gr_q15;
        rem = (int32_t)(n - j);
        damp_step = (int32_t)(((int64_t)amp24 * (int64_t)v->adec_rate_q30) >> 30);
        didx_step = (int32_t)(((int64_t)idx12 * (int64_t)v->idec_rate_q30) >> 30);
        if (rem > 0 && damp_step * rem > amp24) damp_step = amp24 / rem;
        if (rem > 0 && didx_step * rem > idx12) didx_step = idx12 / rem;
        for (; j < n; j++) {
            int32_t m = m15_32(sn(mph), idx12);
            int32_t s = sn(cph + ((uint32_t)m << 20));
            int32_t amp_q15, x;
            cph += cinc;
            mph += minc;
            att += m15_32(32767 - att, arate_q15);
            amp24 -= damp_step;
            idx12 -= didx_step;
            amp_q15 = amp24 >> 9;
            x = m15_32(m15_32(m15_32(s, amp_q15), att), g_q15);
            mixl[j] += m15_32(x, gl);
            mixr[j] += m15_32(x, gr);
            padl[j] += x;
        }
        v->cph = cph;
        v->mph = mph;
        v->att_q15 = att;
        v->amp_q24 = amp24;
        v->idx_q12 = idx12;
        v->amp_q15 = amp24 >> 9;
        if (v->amp_q15 < 26) v->on = 0;
    }
    if (any_bell) {
        for (j = 0; j < n; j++) {
            int32_t bs = padl[j];
            rsend[j] += m15_32(bs, 22938); /* 0.70 */
            esend[j] += m15_32(bs, 27853); /* 0.85 */
        }
    }
}

static void render_hat_block(drum_v_t *v, uint32_t n, int32_t g_q15, int32_t pl_q15, int32_t pr_q15)
{
    uint32_t j, k, mph0, mph1, mph2, mph3, noise;
    int32_t x1, x2, att, amp24, damp_step, hf;
    if (!v->on || n == 0u) return;
    mph0 = v->mph[0];
    mph1 = v->mph[1];
    mph2 = v->mph[2];
    mph3 = v->mph[3];
    x1 = v->x1;
    x2 = v->x2;
    att = v->att_q15;
    amp24 = v->amp_q24;
    noise = hat_noise;
    hf = hat_f_q15;
    damp_step = (int32_t)(((int64_t)amp24 * (int64_t)v->adec_rate_q30) >> 30);
    if (damp_step * (int32_t)n > amp24) damp_step = amp24 / (int32_t)n;
    (void)k;
    for (j = 0; j < n; j++) {
        int32_t in = 0, nz, hp, x, amp_q15;
        mph0 += HAT_INC[0]; in += (mph0 & 0x80000000u) ? -4096 : 4096;
        mph1 += HAT_INC[1]; in += (mph1 & 0x80000000u) ? -4096 : 4096;
        mph2 += HAT_INC[2]; in += (mph2 & 0x80000000u) ? -4096 : 4096;
        mph3 += HAT_INC[3]; in += (mph3 & 0x80000000u) ? -4096 : 4096;
        noise = noise * 1664525u + 1013904223u;
        nz = ((int32_t)noise >> 17);
        in = (in >> 1) + m15_32(19661, nz);
        hp = in - x2 - m15_32(26214, x1); /* q = 0.8 */
        x1 = clamp_i32(x1 + (((hp >> 1) * hf) >> 14), -65535, 65535);
        x2 = clamp_i32(x2 + (((x1 >> 1) * hf) >> 14), -65535, 65535);
        att += m15_32(32767 - att, 9830); /* 0.3 */
        amp24 -= damp_step;
        amp_q15 = amp24 >> 9;
        x = m15_32(m15_32(((hp >> 2) * amp_q15) >> 13, att), g_q15);
        mixl[j] += m15_32(x, pl_q15);
        mixr[j] += m15_32(x, pr_q15);
        rsend[j] += m15_32(x, 6554);  /* 0.20 */
        esend[j] += m15_32(x, 2621);  /* 0.08 */
    }
    v->mph[0] = mph0;
    v->mph[1] = mph1;
    v->mph[2] = mph2;
    v->mph[3] = mph3;
    v->x1 = x1;
    v->x2 = x2;
    v->att_q15 = att;
    v->amp_q24 = amp24;
    hat_noise = noise;
    if ((amp24 >> 9) < 16) v->on = 0;
}

static void render_drums_block(uint32_t n)
{
    uint32_t j;
    int32_t g_q15 = pulse_vol_q15 + (pulse_vol_q15 / 10); /* 1.1x */
    drum_v_t *v = &drums[0];
    if (v->on && n > 0u) {
        uint32_t ph = v->ph, inc = v->inc, inc_end = v->inc_end;
        int32_t att = v->att_q15, amp24 = v->amp_q24;
        int32_t damp_step = (int32_t)(((int64_t)amp24 * (int64_t)v->adec_rate_q30) >> 30);
        if (damp_step * (int32_t)n > amp24) damp_step = amp24 / (int32_t)n;
        for (j = 0; j < n; j++) {
            int32_t amp_q15 = amp24 >> 9;
            int32_t x = m15_32(m15_32(m15_32(sn(ph), amp_q15), att), g_q15);
            mixl[j] += x;
            mixr[j] += x;
            rsend[j] += m15_32(x, 3277); /* 0.10 */
            ph += inc;
            if (inc > inc_end) inc -= (inc - inc_end) >> 9;
            att += m15_32(32767 - att, 655); /* ~2 ms soft attack */
            amp24 -= damp_step;
        }
        v->ph = ph;
        v->inc = inc;
        v->att_q15 = att;
        v->amp_q24 = amp24;
        if ((amp24 >> 9) < 16) v->on = 0;
    }
    render_hat_block(&drums[1], n, m15_32(g_q15, 6554), 19661, 32767);  /* closed: 0.20*g */
    render_hat_block(&drums[2], n, m15_32(g_q15, 4588), 32767, 22938);  /* open:   0.14*g */
}

/* =========================================================================
 * Audio ISR (integer-only stereo Q15 frames: raw +/-32767, NO << 8!)
 * ========================================================================= */
static void live_drain(void)
{
    while (ev_tail != ev_head) {
        int m = ev_note[ev_tail];
        ev_tail = (uint8_t)((ev_tail + 1u) & (SS_NEV - 1u));
        bell_voice((uint32_t)m & 3u, m, 24000, 0);
        if (e_rec == REC_ARM || e_rec == REC_LOOP) {
            uint32_t s = (sixteenth_count + ((step_acc * 2u >= step_len) ? 1u : 0u)) & (SS_RECN - 1u);
            if (rec_note[s][0] <= 0) rec_note[s][0] = (int8_t)m;
            else if (rec_note[s][1] <= 0 && rec_note[s][0] != m) rec_note[s][1] = (int8_t)m;
        }
    }
}

static void app_audio(int32_t *out, uint32_t n)
{
    if (!e_ready) return;
    live_drain();
    while (n > 0u) {
        uint32_t k = (n > SS_BLK) ? SS_BLK : n;
        uint32_t j;
        int32_t rg_q15, eg_q15, er_mix_q15, mod_s_q8, mod_c_q8;

        /* Trim block at next sixteenth note or swung drum hit */
        if (e_playing) {
            uint32_t rem = (step_len > step_acc) ? (step_len - step_acc) : 1u;
            if (rem < k) k = rem;
        }
        for (j = 0; j < SS_NDRUM; j++) {
            if (drums[j].wait > 0 && (uint32_t)drums[j].wait < k)
                k = (uint32_t)drums[j].wait;
        }
        if (k == 0u) k = 1u;

        control_block(k);

        rg_q15 = m15(m15(rev_send_q15, rev_in_gain_q15), 32768 - m15(8192, arcm_q15));
        eg_q15 = echo_send_q15;
        er_mix_q15 = m15(11469, rev_send_q15); /* 0.35 * rev_send */

        for (j = 0; j < k; j++) mixl[j] = mixr[j] = rsend[j] = esend[j] = 0;

        render_pad_block(k);
        render_bass_block(k);
        render_bells_block(k);
        render_drums_block(k);

        pl_lfo_ph += 68357u * k;
        mod_s_q8 = (sn(pl_lfo_ph) * EXC) >> 7;
        mod_c_q8 = (cs(pl_lfo_ph) * EXC) >> 7;

        for (j = 0; j < k; j++) {
            int32_t wetl, wetr, l, r;
            int32_t es = esend[j], rs = rsend[j];
            if ((fx_par++ & 1u) == 0u) {
                int32_t el, er, xl, xr, wl, wr, rin_pre, rin, shim = 0, oct_shim;
                int32_t es_avg = (es + fx_es_prev) >> 1;
                int32_t rs_avg = (rs + fx_rs_prev) >> 1;
                uint32_t d_shim = (shim_rd - shim_wr) & (SHIM_LEN - 1u);
                int32_t tri = (d_shim < (SHIM_LEN >> 1)) ? (int32_t)d_shim : (int32_t)(SHIM_LEN - d_shim);
                int32_t w1 = tri << 4;
                int32_t s1 = shim_buf[shim_rd & (SHIM_LEN - 1u)];
                int32_t s2 = shim_buf[(shim_rd + (SHIM_LEN >> 1)) & (SHIM_LEN - 1u)];
                int32_t shim_g = e_frozen ? 7200 : m15_32(rev_send_q15, 4915 + m15_32(4915, arcm_q15));
                oct_shim = ((s1 * w1) + (s2 * (32768 - w1))) >> 15;
                echoes_step_half(((es_avg >> 1) * eg_q15) >> 14, &el, &er, &xl, &xr);
                if (shim_env > 16 && !e_frozen) {
                    shim_ph += shim_inc << 1;
                    shim = m15_32(sn(shim_ph), shim_env >> 3);
                    shim_env -= (shim_env >> 9) + 2;
                }
                shim += m15_32(oct_shim, shim_g);
                rin_pre = (((rs_avg >> 1) * rg_q15) >> 14) +
                          ((((el + er + xl + xr) >> 2) * er_mix_q15) >> 13) + shim;
                rin = ((rin_pre >> 1) * 26214) >> 14;
                plate_step(rin, mod_s_q8, mod_c_q8, &wl, &wr);
                shim_buf[shim_wr] = (int16_t)sat16((wl + wr) >> 1);
                shim_wr = (shim_wr + 1u) & (SHIM_LEN - 1u);
                shim_rd = (shim_rd + 2u) & (SHIM_LEN - 1u);
                {
                    int32_t sa = (oct_shim < 0) ? -oct_shim : oct_shim;
                    ui_shim_level = (uint8_t)clamp_i32(sa >> 7, 0, 255);
                }
                fx_pl = fx_cl;
                fx_pr = fx_cr;
                fx_cl = (el - (el >> 2)) + m15_32(xl, 9830) + wl + m15_32(wl, 9830);
                fx_cr = (er - (er >> 2)) + m15_32(xr, 9830) + wr + m15_32(wr, 9830);
                wetl = fx_pl;
                wetr = fx_pr;
            } else {
                wetl = (fx_pl + fx_cl) >> 1;
                wetr = (fx_pr + fx_cr) >> 1;
            }
            fx_es_prev = es;
            fx_rs_prev = rs;
            l = mixl[j] + wetl;
            r = mixr[j] + wetr;
            /* Output scaling matching AMB-1 master bus (* 0.65 -> soft_tape -> raw Q15) */
            out[2u * j]      = soft_tape(((l >> 1) * 21299) >> 14);
            out[2u * j + 1u] = soft_tape(((r >> 1) * 21299) >> 14);
        }

        /* Advance sixteenth clock & swung drum timers */
        if (e_playing) {
            step_acc += k;
            if (step_acc >= step_len) {
                step_acc = 0;
                on_sixteenth();
            }
        }
        for (j = 0; j < SS_NDRUM; j++) {
            if (drums[j].wait > 0) {
                drums[j].wait -= (int32_t)k;
                if (drums[j].wait <= 0) {
                    drums[j].wait = 0;
                    drum_fire(j, (int32_t)drums[j].pend_vel << 8);
                }
            }
        }

        out += 2u * k;
        n -= k;
    }
}

/* =========================================================================
 * Integer Canvas Graphics & Typography Helpers (zero floats, no black boxes)
 * ========================================================================= */
static int32_t ss_sin8(int32_t idx) { return SIN256[(uint32_t)idx & 255u]; }
static int32_t ss_cos8(int32_t idx) { return SIN256[((uint32_t)idx + 64u) & 255u]; }

static void ss_polar(int32_t cx, int32_t cy, int32_t r, int32_t i, int32_t n, int32_t *ox, int32_t *oy)
{
    int32_t a = (n > 0) ? ((i * 256) / n) : 0;
    *ox = cx + (ss_sin8(a) * r + (ss_sin8(a) >= 0 ? 16384 : -16384)) / 32767;
    *oy = cy - (ss_cos8(a) * r + (ss_cos8(a) >= 0 ? 16384 : -16384)) / 32767;
}

static uint16_t ss_mix(uint16_t c0, uint16_t c1, int32_t t16)
{
    int32_t r0, g0, b0, r1, g1, b1;
    if (t16 <= 0) return c0;
    if (t16 >= 16) return c1;
    r0 = (c0 >> 11) & 31; g0 = (c0 >> 5) & 63; b0 = c0 & 31;
    r1 = (c1 >> 11) & 31; g1 = (c1 >> 5) & 63; b1 = c1 & 31;
    r0 = (r0 * (16 - t16) + r1 * t16) >> 4;
    g0 = (g0 * (16 - t16) + g1 * t16) >> 4;
    b0 = (b0 * (16 - t16) + b1 * t16) >> 4;
    return (uint16_t)((r0 << 11) | (g0 << 5) | b0);
}

static void ss_disc(int32_t cx, int32_t cy, int32_t r, uint16_t c)
{
    int32_t dy, r2 = r * r;
    if (r <= 0) { cv_pset(cx, cy, c); return; }
    for (dy = -r; dy <= r; dy++) {
        int32_t dx = 0;
        while ((dx + 1) * (dx + 1) + dy * dy <= r2) dx++;
        cv_rect(cx - dx, cy + dy, dx * 2 + 1, 1, c);
    }
}

static void ss_round(int32_t x, int32_t y, int32_t w, int32_t h, int32_t r, uint16_t c)
{
    int32_t j;
    if (w <= 0 || h <= 0) return;
    if (r <= 0) { cv_rect(x, y, w, h, c); return; }
    if (r * 2 > w) r = w / 2;
    if (r * 2 > h) r = h / 2;
    cv_rect(x, y + r, w, h - r * 2, c);
    for (j = 0; j < r; j++) {
        int32_t dy = r - j;
        int32_t dx = 0;
        while ((dx + 1) * (dx + 1) + dy * dy <= r * r) dx++;
        cv_rect(x + r - dx, y + j, w - 2 * (r - dx), 1, c);
        cv_rect(x + r - dx, y + h - 1 - j, w - 2 * (r - dx), 1, c);
    }
}

static void ss_trap(int32_t x0t, int32_t x1t, int32_t yt, int32_t x0b, int32_t x1b, int32_t yb, uint16_t c)
{
    int32_t y, span = yb - yt;
    if (span < 0) return;
    if (span == 0) {
        if (x1t >= x0t) cv_rect(x0t, yt, x1t - x0t + 1, 1, c);
        return;
    }
    for (y = yt; y <= yb; y++) {
        int32_t t = y - yt;
        int32_t lx = x0t + ((x0b - x0t) * t) / span;
        int32_t rx = x1t + ((x1b - x1t) * t) / span;
        if (rx >= lx) cv_rect(lx, y, rx - lx + 1, 1, c);
    }
}

static uint32_t ss_glyph(const felucca_font_t *f, uint32_t ch)
{
    if (ch >= 'a' && ch <= 'z' && f->last < 'a') ch -= 32u;
    if (ch < f->first || ch > f->last || (ch >= 127u && ch < 160u)) ch = '?';
    return ch - f->first;
}

/* Blend 4-bit glyph alpha straight over existing canvas pixels (no black boxes!) */
static int32_t ss_cv_text(int32_t x, int32_t y, const felucca_font_t *f, const char *s, uint16_t fg)
{
    uint32_t fr = (fg >> 11) & 31u, fg_g = (fg >> 5) & 63u, fb = fg & 31u;
    for (; *s; s++) {
        uint32_t gi = ss_glyph(f, (uint8_t)*s);
        uint32_t gx, gy, w = f->bw[gi], bpr = (w + 1u) / 2u;
        const uint8_t *gd = f->data + f->off[gi];
        for (gy = 0; gy < f->h; gy++) {
            int32_t py = y + (int32_t)gy + cv_oy;
            if ((uint32_t)py >= cv_h) continue;
            for (gx = 0; gx < w; gx++) {
                uint32_t v = gd[gy * bpr + gx / 2u];
                int32_t px = x - f->pad + (int32_t)gx;
                if ((uint32_t)px >= cv_w) continue;
                v = (gx & 1u) ? (v & 15u) : (v >> 4);
                if (!v) continue;
                if (v >= 15u) {
                    cv_pset(px, py - cv_oy, fg);
                } else {
                    uint16_t bg = swap16(cv_px[(uint32_t)py * cv_w + (uint32_t)px]);
                    uint32_t br = (bg >> 11) & 31u, bg_g = (bg >> 5) & 63u, bb = bg & 31u;
                    uint32_t inv = 15u - v;
                    uint16_t out = (uint16_t)(
                        (((br * inv + fr * v) / 15u) << 11) |
                        (((bg_g * inv + fg_g * v) / 15u) << 5) |
                        ((bb * inv + fb * v) / 15u));
                    cv_pset(px, py - cv_oy, out);
                }
            }
        }
        x += f->adv[gi];
    }
    return x;
}

static void ss_cv_text_c(int32_t cx, int32_t y, const felucca_font_t *f, const char *s, uint16_t fg)
{
    ss_cv_text(cx - text_w(f, s) / 2, y, f, s, fg);
}

/* Crisp 5x7 uppercase micro-font (6 px pitch, transparent background) */
static const uint8_t *ss_micro_glyph(char ch)
{
    static const uint8_t G_SP[7] = {0,0,0,0,0,0,0};
    static const uint8_t G_0[7] = {14,17,19,21,25,17,14};
    static const uint8_t G_1[7] = {4,12,4,4,4,4,14};
    static const uint8_t G_2[7] = {14,17,1,6,8,16,31};
    static const uint8_t G_3[7] = {30,1,1,14,1,1,30};
    static const uint8_t G_4[7] = {2,6,10,18,31,2,2};
    static const uint8_t G_5[7] = {31,16,30,1,1,17,14};
    static const uint8_t G_6[7] = {6,8,16,30,17,17,14};
    static const uint8_t G_7[7] = {31,1,2,4,8,8,8};
    static const uint8_t G_8[7] = {14,17,17,14,17,17,14};
    static const uint8_t G_9[7] = {14,17,17,15,1,2,12};
    static const uint8_t G_A[7] = {14,17,17,31,17,17,17};
    static const uint8_t G_B[7] = {30,17,17,30,17,17,30};
    static const uint8_t G_C[7] = {14,17,16,16,16,17,14};
    static const uint8_t G_D[7] = {28,18,17,17,17,18,28};
    static const uint8_t G_E[7] = {31,16,16,30,16,16,31};
    static const uint8_t G_F[7] = {31,16,16,30,16,16,16};
    static const uint8_t G_G[7] = {14,17,16,23,17,17,15};
    static const uint8_t G_H[7] = {17,17,17,31,17,17,17};
    static const uint8_t G_I[7] = {14,4,4,4,4,4,14};
    static const uint8_t G_J[7] = {7,2,2,2,18,18,12};
    static const uint8_t G_K[7] = {17,18,20,24,20,18,17};
    static const uint8_t G_L[7] = {16,16,16,16,16,16,31};
    static const uint8_t G_M[7] = {17,27,21,21,17,17,17};
    static const uint8_t G_N[7] = {17,25,21,19,17,17,17};
    static const uint8_t G_O[7] = {14,17,17,17,17,17,14};
    static const uint8_t G_P[7] = {30,17,17,30,16,16,16};
    static const uint8_t G_Q[7] = {14,17,17,17,21,18,13};
    static const uint8_t G_R[7] = {30,17,17,30,20,18,17};
    static const uint8_t G_S[7] = {15,16,16,14,1,1,30};
    static const uint8_t G_T[7] = {31,4,4,4,4,4,4};
    static const uint8_t G_U[7] = {17,17,17,17,17,17,14};
    static const uint8_t G_V[7] = {17,17,17,17,17,10,4};
    static const uint8_t G_W[7] = {17,17,17,21,21,27,17};
    static const uint8_t G_X[7] = {17,17,10,4,10,17,17};
    static const uint8_t G_Y[7] = {17,17,10,4,4,4,4};
    static const uint8_t G_Z[7] = {31,1,2,4,8,16,31};
    static const uint8_t G_MIN[7] = {0,0,0,14,0,0,0};
    static const uint8_t G_PLS[7] = {0,4,4,31,4,4,0};
    static const uint8_t G_SL[7]  = {1,2,2,4,8,8,16};
    static const uint8_t G_DOT[7] = {0,0,0,0,0,12,12};
    static const uint8_t G_COL[7] = {0,12,12,0,12,12,0};
    static const uint8_t G_PCT[7] = {25,26,2,4,8,11,19};
    static const uint8_t G_HSH[7] = {10,31,10,10,31,10,0};
    static const uint8_t G_UND[7] = {0,0,0,0,0,0,31};
    static const uint8_t *const DIG[10] = {G_0,G_1,G_2,G_3,G_4,G_5,G_6,G_7,G_8,G_9};
    static const uint8_t *const ALP[26] = {
        G_A,G_B,G_C,G_D,G_E,G_F,G_G,G_H,G_I,G_J,G_K,G_L,G_M,
        G_N,G_O,G_P,G_Q,G_R,G_S,G_T,G_U,G_V,G_W,G_X,G_Y,G_Z
    };
    if (ch >= 'a' && ch <= 'z') ch = (char)(ch - 32);
    if (ch >= '0' && ch <= '9') return DIG[ch - '0'];
    if (ch >= 'A' && ch <= 'Z') return ALP[ch - 'A'];
    if (ch == '-') return G_MIN;
    if (ch == '+') return G_PLS;
    if (ch == '/') return G_SL;
    if (ch == '.') return G_DOT;
    if (ch == ':') return G_COL;
    if (ch == '%') return G_PCT;
    if (ch == '#') return G_HSH;
    if (ch == '_') return G_UND;
    return G_SP;
}

static int32_t ss_micro_w(const char *s)
{
    int32_t n = 0;
    while (s[n]) n++;
    return n > 0 ? (n * 6 - 1) : 0;
}

static void ss_micro_text(int32_t x, int32_t y, const char *s, uint16_t c)
{
    for (; *s; s++, x += 6) {
        const uint8_t *g = ss_micro_glyph(*s);
        int32_t r, col;
        for (r = 0; r < 7; r++) {
            uint8_t bits = g[r];
            if (!bits) continue;
            for (col = 0; col < 5; col++) {
                if (bits & (16u >> col)) cv_pset(x + col, y + r, c);
            }
        }
    }
}

static void ss_micro_text_c(int32_t cx, int32_t y, const char *s, uint16_t c)
{
    ss_micro_text(cx - ss_micro_w(s) / 2, y, s, c);
}

/* 270-degree integer rotary dial (open at bottom: 160..352 in 256-step circle) */
static void ss_arc(int32_t cx, int32_t cy, int32_t r, int32_t frac256, int bipolar,
                   uint16_t track, uint16_t fill, uint16_t thumb)
{
    int32_t i, va, mid = 256;
    if (frac256 < 0) frac256 = 0;
    if (frac256 > 256) frac256 = 256;
    va = 160 + (frac256 * 192) / 256;
    for (i = 0; i <= 48; i++) {
        int32_t a = 160 + i * 4;
        int32_t px = cx + (ss_sin8(a) * r) / 32767;
        int32_t py = cy - (ss_cos8(a) * r) / 32767;
        int lit = bipolar ? ((a >= mid && a <= va) || (a <= mid && a >= va)) : (a <= va);
        cv_rect(px - 1, py - 1, 3, 3, lit ? fill : track);
    }
    {
        int32_t tx = cx + (ss_sin8(va) * r) / 32767;
        int32_t ty = cy - (ss_cos8(va) * r) / 32767;
        ss_disc(tx, ty, 2, thumb);
    }
}

/* =========================================================================
 * UI Formatting & State
 * ========================================================================= */
static void ss_fmt_int(int v, char *b)
{
    char t[10];
    int n = 0, neg = v < 0;
    if (neg) v = -v;
    do { t[n++] = (char)('0' + (v % 10)); v /= 10; } while (v && n < 8);
    if (neg) *b++ = '-';
    while (n) *b++ = t[--n];
    *b = 0;
}

static void ss_fmt_drift(int v, char *b)
{
    static const uint16_t DT[11] = {20, 26, 34, 45, 59, 77, 101, 133, 174, 229, 300};
    int idx, rem, sec;
    if (v < 0) v = 0;
    if (v > 100) v = 100;
    idx = v / 10;
    rem = v % 10;
    sec = (idx >= 10) ? DT[10] : (int)(DT[idx] + ((DT[idx + 1] - DT[idx]) * rem) / 10);
    if (sec < 60) {
        ss_fmt_int(sec, b);
        while (*b) b++;
        *b++ = 's';
        *b = 0;
    } else {
        int m = sec / 60, r = sec % 60;
        *b++ = (char)('0' + m);
        *b++ = 'm';
        if (r > 0) {
            *b++ = (char)('0' + (r / 10));
            *b++ = (char)('0' + (r % 10));
        }
        *b = 0;
    }
}

static void ss_str_cp(char *b, const char *s)
{
    int i = 0;
    while ((b[i] = s[i])) i++;
}

static void fmt_param(int p, int v, char *b)
{
    if (p == K_LEDS) {
        ss_str_cp(b, (v == 0) ? "Off" : (v == 1) ? "All" : "Keys");
    } else if (p == P_ROOT) {
        ss_str_cp(b, NOTE_NAME[((v % 12) + 12) % 12]);
    } else if (p == P_MODE) {
        ss_str_cp(b, MODE_NAME[(v >= 0 && v < (int)SS_NMODES) ? v : 0]);
    } else if (p == P_ETIME) {
        ss_str_cp(b, ETIME_NAME[(v >= 0 && v < 6) ? v : 3]);
    } else if (p == P_PADTONE) {
        ss_str_cp(b, v ? "Voices" : "Rhodes");
    } else if (p == P_MIDI) {
        ss_str_cp(b, v ? "On" : "Off");
    } else if (p == P_DRIFT) {
        ss_fmt_drift(v, b);
    } else if ((p == P_BOCT || p == P_BASSOCT || p == P_TUNE) && v > 0) {
        b[0] = '+';
        ss_fmt_int(v, b + 1);
    } else {
        ss_fmt_int(v, b);
    }
}

static uint32_t ss_hash(uint32_t h, uint32_t v)
{
    return (h ^ v) * 16777619u;
}

static uint8_t ui_view = V_GARDEN;
static int8_t ui_touched = -1;
static uint32_t ui_touch_until = 0;
static uint32_t ui_save_down_ms = 0;
static uint8_t ui_reset_done = 0;
static uint8_t ui_dirty = 0;
static uint32_t ui_msg_until = 0;
static char ui_msg[24] = "";
static char ui_msg2[24] = "";
static uint8_t ui_help = 0;
static uint32_t ui_btn_down_ms[14];
static uint32_t ui_sig_hdr = 0;
static uint32_t ui_sig_knb = 0;
static uint32_t ui_sig_main = 0;
static uint32_t ui_frame = 0;
static uint16_t sky_lut[54];
static uint16_t water_lut[82];
static int16_t grad_lut_key = -1;

static void ui_update_grad_luts(int frozen, int piece)
{
    static const uint16_t PIECE_SKY[8][3] = {
        { RGB(6, 6, 24),  RGB(24, 14, 58), RGB(68, 22, 78) }, /* Garden: twilight violet */
        { RGB(8, 8, 28),  RGB(28, 18, 64), RGB(82, 34, 62) }, /* Departures: dusk rose */
        { RGB(8, 6, 26),  RGB(36, 12, 56), RGB(86, 20, 82) }, /* Voices: aurora magenta */
        { RGB(10, 8, 22), RGB(34, 20, 52), RGB(92, 42, 48) }, /* Afternoon: warm sunset */
        { RGB(4, 6, 20),  RGB(12, 16, 48), RGB(30, 32, 80) }, /* Night Bus: midnight indigo */
        { RGB(4, 10, 26), RGB(12, 28, 56), RGB(26, 64, 78) }, /* Shoreline: coastal teal */
        { RGB(6, 10, 28), RGB(18, 26, 64), RGB(44, 58, 98) }, /* Glass: crystal blue */
        { RGB(4, 8, 22),  RGB(10, 24, 50), RGB(20, 56, 72) }  /* Tides: deep ocean */
    };
    int32_t y, hy = 54;
    int p = piece & 7;
    int16_t key = (int16_t)((frozen ? 16 : 0) | p);
    uint16_t sky_a = frozen ? RGB(4, 12, 30)  : PIECE_SKY[p][0];
    uint16_t sky_b = frozen ? RGB(10, 32, 62) : PIECE_SKY[p][1];
    uint16_t sky_c = frozen ? RGB(22, 62, 98) : PIECE_SKY[p][2];
    if (grad_lut_key == key) return;
    grad_lut_key = key;
    for (y = 0; y < hy; y++) {
        sky_lut[y] = (y < 28)
            ? ss_mix(sky_a, sky_b, (y * 16) / 28)
            : ss_mix(sky_b, sky_c, ((y - 28) * 16) / (hy - 28));
    }
    for (y = 0; y < 82; y++) {
        water_lut[y] = ss_mix(frozen ? RGB(8, 20, 48) : K_WATER_TOP,
                              frozen ? RGB(12, 34, 62) : K_WATER_BOT, (y * 16) / 82);
    }
}

/* Generative pseudo-3D voyage state (main loop domain) */
#define SS_MAX_OBJS 8
enum { OBJ_NONE = 0, OBJ_PYLON = 1, OBJ_ARCH = 2, OBJ_WAVE = 3 };
typedef struct {
    uint8_t kind;
    int8_t lane;      /* -2 or +2 for pylons */
    uint8_t color;    /* 0 cyan, 1 magenta, 2 amber, 3 teal */
    int16_t z;        /* 100 (horizon) -> 0 (passed camera) */
} ss_obj_t;

static ss_obj_t ui_objs[SS_MAX_OBJS];
static uint8_t ui_voyage_inited = 0;
static uint32_t ui_scroll_q8 = 0;
static uint32_t ui_last_bell_seq = 0;
static uint32_t ui_last_chord_seq = 0;
static uint32_t ui_last_kick_seq = 0;
static int16_t ui_bank_q4 = 0;
static uint8_t ui_reel_ang = 0;
static uint8_t ui_loop_glow_vis[SS_NLOOP];
static uint8_t ui_drum_glow_vis[SS_NDRUM];
static uint8_t ui_star_x[24];
static uint8_t ui_star_y[24];
static uint8_t ui_star_z[24];

static void ui_flash_msg2(const char *a, const char *b)
{
    int i = 0;
    while (a[i] && i < 23) { ui_msg[i] = a[i]; i++; }
    ui_msg[i] = 0;
    i = 0;
    while (b && b[i] && i < 23) { ui_msg2[i] = b[i]; i++; }
    ui_msg2[i] = 0;
    ui_msg_until = fm1_ms + 1400u;
    ui_sig_hdr = 0;
}

static void ui_flash_msg(const char *s) { ui_flash_msg2(s, ""); }

static void ui_obj_spawn(uint8_t kind, int8_t lane, uint8_t color, int16_t z)
{
    int i, slot = 0;
    int16_t best_z = 999;
    for (i = 0; i < SS_MAX_OBJS; i++) {
        if (ui_objs[i].kind == OBJ_NONE) { slot = i; break; }
        if (ui_objs[i].z < best_z) { best_z = ui_objs[i].z; slot = i; }
    }
    ui_objs[slot].kind = kind;
    ui_objs[slot].lane = lane;
    ui_objs[slot].color = color;
    ui_objs[slot].z = z;
}

static void ui_voyage_init(void)
{
    int i;
    uint32_t s = 0x57B5A123u;
    for (i = 0; i < 24; i++) {
        s = s * 1664525u + 1013904223u;
        ui_star_x[i] = (uint8_t)(s >> 24);
        s = s * 1664525u + 1013904223u;
        ui_star_y[i] = (uint8_t)((s >> 24) % 52u);
        s = s * 1664525u + 1013904223u;
        ui_star_z[i] = (uint8_t)(24u + ((s >> 24) % 220u));
    }
    for (i = 0; i < SS_MAX_OBJS; i++) ui_objs[i].kind = OBJ_NONE;
    /* Seed opening skyline so frame 1 is immediately cinematic */
    ui_obj_spawn(OBJ_ARCH, 0, 1, 78);
    ui_obj_spawn(OBJ_PYLON, -2, 0, 52);
    ui_obj_spawn(OBJ_PYLON, 2, 1, 66);
    ui_obj_spawn(OBJ_WAVE, 0, 3, 28);
    ui_voyage_inited = 1;
}

static void ui_voyage_step(void)
{
    int i;
    int32_t tempo = (e_par[P_TEMPO] > 0) ? e_par[P_TEMPO] : 72;
    int32_t speed = e_playing ? (e_frozen ? 1 : (2 + tempo / 28)) : 0;
    int32_t curve = (ui_arc * 16) / 100;
    int32_t target_bank = (curve * 8);
    if (!ui_voyage_inited) ui_voyage_init();

    ui_frame++;
    ui_scroll_q8 = (ui_scroll_q8 + (uint32_t)(speed * 20)) & 0xFFFFu;
    ui_reel_ang = (uint8_t)(ui_reel_ang + (e_playing ? (2 + (5 - e_par[P_ETIME])) : 0));
    ui_bank_q4 = (int16_t)(ui_bank_q4 + ((target_bank - ui_bank_q4) >> 3));

    /* Smooth decay of ISR hit glows for main-loop rendering */
    for (i = 0; i < (int)SS_NLOOP; i++) {
        uint8_t g = ui_loop_glow[i];
        if (g > ui_loop_glow_vis[i]) ui_loop_glow_vis[i] = g;
        else if (ui_loop_glow_vis[i] > 18) ui_loop_glow_vis[i] = (uint8_t)(ui_loop_glow_vis[i] - 18);
        else ui_loop_glow_vis[i] = 0;
        if (g) ui_loop_glow[i] = 0;
    }
    for (i = 0; i < (int)SS_NDRUM; i++) {
        uint8_t g = ui_drum_glow[i];
        if (g > ui_drum_glow_vis[i]) ui_drum_glow_vis[i] = g;
        else if (ui_drum_glow_vis[i] > 24) ui_drum_glow_vis[i] = (uint8_t)(ui_drum_glow_vis[i] - 24);
        else ui_drum_glow_vis[i] = 0;
        if (g) ui_drum_glow[i] = 0;
    }

    /* Spawn generative world objects directly from musical events */
    if (ui_bell_seq != ui_last_bell_seq) {
        int8_t side = (ui_bell_last_loop & 1u) ? 2 : -2;
        ui_last_bell_seq = ui_bell_seq;
        ui_obj_spawn(OBJ_PYLON, side, (uint8_t)(ui_bell_last_loop & 3u), 98);
    }
    if (ui_chord_seq != ui_last_chord_seq) {
        ui_last_chord_seq = ui_chord_seq;
        ui_obj_spawn(OBJ_ARCH, 0, 1, 98);
    }
    if (ui_kick_seq != ui_last_kick_seq) {
        ui_last_kick_seq = ui_kick_seq;
        ui_obj_spawn(OBJ_WAVE, 0, 3, 98);
    }

    /* Advance objects toward the camera */
    for (i = 0; i < SS_MAX_OBJS; i++) {
        if (ui_objs[i].kind == OBJ_NONE) continue;
        ui_objs[i].z = (int16_t)(ui_objs[i].z - speed);
        if (ui_objs[i].z <= 2) ui_objs[i].kind = OBJ_NONE;
    }

    /* Gentle ambient starfield warp */
    for (i = 0; i < 24; i++) {
        if (e_playing) {
            int32_t dz = e_frozen ? 1 : (2 + (i & 3));
            int32_t nz = (int32_t)ui_star_z[i] - dz;
            if (nz <= 12) nz = 230;
            ui_star_z[i] = (uint8_t)nz;
        }
    }
}

/* =========================================================================
 * Band 0 — Header (240 x 28, dirty-hashed, AMB-1 structure)
 * ========================================================================= */
static void draw_header(void)
{
    char t[16];
    int show_msg = (ui_msg[0] && (int32_t)(ui_msg_until - fm1_ms) > 0) ? 1 : 0;
    uint32_t beat = (ui_bars >> 2) & 1u;
    uint32_t h = 2166136261u;
    h = ss_hash(h, (uint32_t)proj.piece | ((uint32_t)proj.par[P_ROOT] << 8) | ((uint32_t)proj.par[P_MODE] << 16));
    h = ss_hash(h, (uint32_t)proj.par[P_TEMPO] | ((uint32_t)e_playing << 12) | ((uint32_t)e_frozen << 13) |
                   ((uint32_t)ui_dirty << 14) | ((uint32_t)show_msg << 15) | (beat << 16) | ((uint32_t)e_rec << 20));
    if (show_msg) {
        h = ss_hash(h, (uint32_t)(ui_msg[0] | (ui_msg[1] << 8) | (ui_msg2[0] << 16)));
        h = ss_hash(h, ui_msg_until);
    }
    if (h == ui_sig_hdr) return;
    ui_sig_hdr = h;

    cv_begin(240, SS_HDR_H, K_BG);
    cv_rect(0, SS_HDR_H - 1, 240, 1, e_frozen ? K_FROST : K_LINE);

    if (show_msg) {
        int32_t x = ss_cv_text(10, 6, &FONT_S, ui_msg, K_TEXT);
        if (ui_msg2[0]) ss_cv_text(x + 8, 6, &FONT_S, ui_msg2, e_frozen ? K_FROST : K_ACC);
    } else {
        const char *pname = PIECES[proj.piece].name;
        int32_t pw = text_w(&FONT_S, pname) + 12;
        int32_t rx = 232;
        /* Piece pill on left (AMB-1 nod, deep-space chrome) */
        ss_round(6, 4, pw, 19, 6, e_frozen ? K_FROST : K_TEXT);
        ss_cv_text(12, 6, &FONT_S, pname, K_BG);

        /* Right side: Tempo + beat orb / play triangle + unsaved dot */
        ss_fmt_int(proj.par[P_TEMPO], t);
        rx -= text_w(&FONT_S, t);
        ss_cv_text(rx, 6, &FONT_S, t, e_playing ? K_TEXT : K_DIM);
        rx -= 15;
        if (e_frozen) {
            ss_disc(rx + 4, 13, 4, K_FROST);
            ss_disc(rx + 4, 13, 1, K_WHITE);
        } else if (e_playing) {
            ss_disc(rx + 4, 13, 4, beat ? K_PAD : K_PAD_T);
        } else {
            int32_t j;
            for (j = 0; j < 5; j++) cv_rect(rx + 1 + j, 9 + j, 1, 9 - j * 2, K_DIM);
        }
        if (e_rec) {
            const char *rt = (e_rec == REC_ARM) ? "REC" : "LOOP";
            rx -= ss_micro_w(rt) + 8;
            ss_disc(rx + 2, 13, 2, (e_rec == REC_ARM) ? K_CORAL : K_PULSE);
            ss_micro_text(rx + 7, 11, rt, (e_rec == REC_ARM) ? K_CORAL : K_PULSE);
        }
        if (ui_dirty) {
            rx -= 9;
            ss_disc(rx + 2, 13, 2, K_GOLD);
        }

        /* Root + Mode beside pill if space clears right cluster */
        {
            int32_t mx = 6 + pw + 8;
            const char *rn = NOTE_NAME[proj.par[P_ROOT] % 12];
            const char *mn = MODE_NAME[proj.par[P_MODE] % (int)SS_NMODES];
            if (mx + text_w(&FONT_S, rn) + 4 <= rx) {
                mx = ss_cv_text(mx, 6, &FONT_S, rn, K_ACC);
                if (mx + 4 + ss_micro_w(mn) <= rx) {
                    ss_micro_text(mx + 4, 11, mn, K_DIM);
                }
            }
        }
    }
    cv_blit(0, 0);
}

/* =========================================================================
 * Band 1 — Helper: 4 sleek vertical layer meters (AMB-1 left rail)
 * ========================================================================= */
static void draw_sky_meters(int32_t x0, int32_t y0, int32_t h)
{
    static const uint16_t MC[4] = {K_PAD, K_BELL, K_BASS, K_PULSE};
    static const uint16_t MT[4] = {K_PAD_T, K_BELL_T, K_BASS_T, K_PULSE_T};
    int32_t lv[4], bm = 0, dm = 0, i;
    for (i = 0; i < (int)SS_NLOOP; i++) if (ui_loop_glow_vis[i] > bm) bm = ui_loop_glow_vis[i];
    for (i = 0; i < (int)SS_NDRUM; i++) if (ui_drum_glow_vis[i] > dm) dm = ui_drum_glow_vis[i];
    lv[0] = ((int32_t)ui_pad_peak * proj.par[P_PAD]) / 100;
    lv[1] = (bm * proj.par[P_BELLS]) / 100;
    lv[2] = ((int32_t)ui_bass_level * proj.par[P_BASS]) / 100;
    lv[3] = (dm * proj.par[P_PULSE]) / 100;
    for (i = 0; i < 4; i++) {
        int32_t bx = x0 + i * 9;
        int32_t fh = (lv[i] * h) / 255;
        if (fh > h) fh = h;
        ss_round(bx, y0, 6, h, 3, MT[i]);
        if (fh >= 2) ss_round(bx, y0 + h - fh, 6, fh, 3, MC[i]);
    }
}

/* =========================================================================
 * Band 1 — View 0: GARDEN (Pseudo-3D Retro UFO-ish SpeedBoat Voyage!)
 * ========================================================================= */
static int32_t road_cx(int32_t y, int32_t curve)
{
    int32_t dy = 135 - y;
    return 120 + ((curve * dy * dy) >> 13);
}

static void draw_main_garden(void)
{
    int32_t y, i, hy = 54;
    int32_t curve = (ui_arc * 20) / 100;
    int32_t vp_x = road_cx(hy, curve);
    int32_t bank_x = ui_bank_q4 / 16;
    int32_t bob_y = (ss_sin8((int32_t)(ui_frame * 11u)) * 2) / 32767;
    int32_t bx = 120 + bank_x;
    int32_t by = 102 + bob_y;
    uint16_t grid_c = e_frozen ? K_FROST : K_PAD;
    uint16_t rail_c = e_frozen ? K_ACC : K_BELL;
    uint32_t abs_pool = ((uint32_t)(proj.pool | 1u) << (proj.par[P_ROOT] % 12));
    uint32_t chord_mask = 0;

    ui_update_grad_luts(e_frozen, proj.piece);
    abs_pool = (abs_pool | (abs_pool >> 12)) & 0xFFFu;
    for (i = 0; i < (int)ui_chord_n; i++) chord_mask |= (1u << (ui_chord_pcs[i] % 12));

    /* 1. Deep-space twilight sky gradient (cached LUT) */
    for (y = 0; y < hy; y++) {
        cv_rect(0, y, 240, 1, sky_lut[y]);
    }

    /* 2. Radial warp starfield */
    for (i = 0; i < 24; i++) {
        int32_t ox = (int32_t)ui_star_x[i] - 120;
        int32_t oy = (int32_t)ui_star_y[i] - 48;
        int32_t z = ui_star_z[i];
        int32_t sx = vp_x + (ox * 120) / (z + 20);
        int32_t sy = 48 + (oy * 90) / (z + 20);
        if (sx >= 2 && sx < 238 && sy >= 1 && sy < hy - 1) {
            uint16_t stc = (z < 75) ? K_WHITE : (z < 140) ? K_ACC : K_DIM;
            cv_pset(sx, sy, stc);
            if (z < 65 && e_playing && !e_frozen) {
                int32_t sx2 = vp_x + (ox * 120) / (z + 32);
                int32_t sy2 = 48 + (oy * 90) / (z + 32);
                cv_line(sx, sy, sx2, sy2, K_BELL_T);
            }
        }
    }

    /* 3. Retro striped synthwave sun clipped to horizon */
    {
        int32_t sr = 23, scy = 46;
        for (y = scy - sr; y < hy; y++) {
            int32_t dy = y - scy, dx = 0;
            uint16_t sun_c;
            if (y < 0 || dy * dy > sr * sr) continue;
            /* Scanline cutouts across lower half */
            if (y >= 34 && (((y - 34) % 5) == 0 || (y >= 44 && ((y - 34) % 5) == 1))) continue;
            while ((dx + 1) * (dx + 1) + dy * dy <= sr * sr) dx++;
            if (e_frozen) {
                sun_c = (y < 34)
                    ? ss_mix(K_WHITE, K_FROST, ((y - (scy - sr)) * 16) / 14)
                    : ss_mix(K_FROST, RGB(44, 128, 188), ((y - 34) * 16) / 20);
            } else {
                sun_c = (y < 35)
                    ? ss_mix(K_GOLD, K_CORAL, ((y - (scy - sr)) * 16) / 15)
                    : ss_mix(K_CORAL, K_PAD, ((y - 35) * 16) / 19);
            }
            cv_rect(vp_x - dx, y, dx * 2 + 1, 1, sun_c);
        }
    }

    /* 4. Subtle 12-note orbital scale/chord halo around the sun */
    for (i = 0; i < 12; i++) {
        int32_t a = (i * 256) / 12;
        int32_t ox = vp_x + (ss_sin8(a) * 34) / 32767;
        int32_t oy = 37 - (ss_cos8(a) * 17) / 32767;
        int in_s = (int)((abs_pool >> i) & 1u);
        int in_c = (int)((chord_mask >> i) & 1u);
        if (oy < 2 || oy >= hy - 2) continue;
        if (in_c) ss_disc(ox, oy, 2, e_frozen ? K_WHITE : K_PAD);
        else if (in_s) cv_rect(ox - 1, oy - 1, 2, 2, K_ACC);
        else cv_pset(ox, oy, K_LINE);
    }

    /* 5. Left AMB-1 vertical layer meters & right Chord + Drift readout */
    draw_sky_meters(6, 7, 40);
    {
        char cbuf[16];
        int pcs[SS_NPAD];
        for (i = 0; i < (int)ui_chord_n; i++) pcs[i] = ui_chord_pcs[i];
        ss_chord_name(pcs, ui_chord_n, cbuf);
        ss_cv_text(233 - text_w(&FONT_S, cbuf), 6, &FONT_S, cbuf, e_frozen ? K_FROST : K_TEXT);
        if (e_frozen) {
            ss_micro_text(233 - ss_micro_w("FROZEN"), 25, "FROZEN", K_FROST);
        } else {
            int32_t dw = (ui_drift_q8 * 36) / 255;
            ss_round(197, 26, 36, 5, 2, K_PANEL2);
            if (dw >= 2) ss_round(197, 26, dw < 4 ? 4 : dw, 5, 2, K_PAD);
        }
    }

    /* 6. Perspective Synthwave Sea (y = 54..135, cached LUT) */
    for (y = hy; y < SS_MAIN_H; y++) {
        cv_rect(0, y, 240, 1, water_lut[y - hy]);
    }
    /* Glowing sun reflection shimmer down the center corridor */
    for (y = hy + 1; y < SS_MAIN_H; y += 2) {
        int32_t ry = y - hy;
        int32_t w = 16 - ry / 6 + ((ss_sin8((int32_t)(y * 14 + ui_frame * 9)) * 3) / 32767);
        int32_t cx = road_cx(y, curve);
        if (w > 2) {
            uint16_t rc = e_frozen ? ss_mix(K_FROST, K_WATER_TOP, 8 + ry / 14) : ss_mix(K_CORAL, K_PAD_T, 6 + ry / 10);
            cv_rect(cx - w, y, w * 2, 1, rc);
        }
    }
    /* Horizon neon glow bar */
    cv_rect(0, hy, 240, 1, e_frozen ? K_WHITE : K_CORAL);
    cv_rect(0, hy + 1, 240, 1, e_frozen ? K_FROST : K_PAD);

    /* Scrolling perspective horizontal depth lines */
    {
        int32_t off = (int32_t)((ui_scroll_q8 >> 4) % 12u);
        for (i = 0; i < 9; i++) {
            int32_t z = i * 12 + (12 - off);
            int32_t gy = hy + (82 * 18) / (z + 18);
            if (gy > hy + 1 && gy < SS_MAIN_H) {
                uint16_t gc = ss_mix(grid_c, K_WATER_TOP, (z * 11) / 110);
                cv_rect(0, gy, 240, 1, gc);
            }
        }
    }

    /* Curved longitudinal perspective rails (-4..+4 lanes) */
    for (i = -4; i <= 4; i++) {
        int32_t prev_x = vp_x + (i * 16) / 4, prev_y = hy + 1;
        uint16_t lc = (i == -2 || i == 2) ? rail_c : (i == 0 ? K_LINE : ss_mix(grid_c, K_WATER_TOP, 9));
        for (y = hy + 6; y <= SS_MAIN_H - 1; y += 6) {
            int32_t hw = 16 + (152 * (y - hy)) / (SS_MAIN_H - 1 - hy);
            int32_t lx = road_cx(y, curve) + (i * hw) / 4;
            cv_line(prev_x, prev_y, lx, y, lc);
            prev_x = lx;
            prev_y = y;
        }
    }

    /* 7. Generative passing world objects (sorted far -> near by z) */
    {
        uint8_t drawn = 0;
        int pass;
        for (pass = 0; pass < SS_MAX_OBJS; pass++) {
            int best = -1;
            int16_t max_z = -1;
            int32_t oz, oy, hw, ocx, sc;
            uint16_t oc;
            for (i = 0; i < SS_MAX_OBJS; i++) {
                if ((drawn & (uint8_t)(1u << i)) != 0) continue;
                if (ui_objs[i].kind != OBJ_NONE && ui_objs[i].z > max_z) {
                    best = i;
                    max_z = ui_objs[i].z;
                }
            }
            if (best < 0) break;
            drawn |= (uint8_t)(1u << best);
            i = best;
            oz = ui_objs[i].z;
            if (oz < 6) oz = 6;
            oy = hy + (82 * 18) / (oz + 18);
            if (oy <= hy + 2 || oy >= SS_MAIN_H) continue;
            hw = 16 + (152 * (oy - hy)) / (SS_MAIN_H - 1 - hy);
            ocx = road_cx(oy, curve);
            sc = 1 + (oy - hy) / 14;
            oc = (ui_objs[i].color == 0) ? K_BELL :
                 (ui_objs[i].color == 1) ? K_PAD :
                 (ui_objs[i].color == 2) ? K_GOLD : K_PULSE;
            if (e_frozen) oc = K_FROST;

            if (ui_objs[i].kind == OBJ_WAVE) {
                int32_t ww = (hw * 3) / 4;
                cv_rect(ocx - ww, oy, ww * 2, sc > 2 ? 2 : 1, oc);
                cv_rect(ocx - ww / 2, oy - 1, ww, 1, K_WHITE);
            } else if (ui_objs[i].kind == OBJ_PYLON) {
                int32_t px = ocx + (ui_objs[i].lane * hw) / 3;
                int32_t ph = sc * 4 + 3;
                cv_rect(px - 1, oy - ph, 2, ph, K_CHROME);
                ss_disc(px, oy - ph, sc > 3 ? 3 : 2, oc);
                cv_pset(px, oy - ph, K_WHITE);
            } else if (ui_objs[i].kind == OBJ_ARCH) {
                int32_t span = (hw * 2) / 3;
                int32_t ah = sc * 7 + 8;
                int32_t lx = ocx - span, rx = ocx + span;
                if (oy - ah > 2) {
                    cv_rect(lx, oy - ah, sc > 3 ? 3 : 2, ah, oc);
                    cv_rect(rx, oy - ah, sc > 3 ? 3 : 2, ah, oc);
                    cv_rect(lx, oy - ah, rx - lx + 2, sc > 3 ? 3 : 2, oc);
                    cv_rect(lx + 1, oy - ah, rx - lx, 1, K_WHITE);
                }
            }
        }
    }

    /* 8. V-Wake foam ribbons & hover shadow behind the craft */
    {
        int32_t wob = (ss_sin8((int32_t)(ui_frame * 29u)) * 2) / 32767;
        uint16_t wake_c = e_frozen ? K_FROST : K_ACC;
        ss_trap(bx - 16, bx + 16, by + 13, bx - 46, bx + 46, SS_MAIN_H - 1, ss_mix(K_WATER_BOT, K_BELL_T, 12));
        cv_line(bx - 15, by + 12, bx - 50 + wob, SS_MAIN_H - 1, wake_c);
        cv_line(bx - 14, by + 12, bx - 47 + wob, SS_MAIN_H - 1, K_WHITE);
        cv_line(bx + 15, by + 12, bx + 50 - wob, SS_MAIN_H - 1, wake_c);
        cv_line(bx + 14, by + 12, bx + 47 - wob, SS_MAIN_H - 1, K_WHITE);
        /* Spray droplets */
        if (e_playing) {
            for (i = 0; i < 6; i++) {
                int32_t t = ((ui_frame * 3u + (uint32_t)i * 5u) % 18u);
                cv_pset(bx - 18 - t * 2, by + 14 + t, (i & 1) ? K_WHITE : wake_c);
                cv_pset(bx + 18 + t * 2, by + 14 + t, (i & 1) ? wake_c : K_WHITE);
            }
        }
        /* Dark hover shadow on water */
        ss_trap(bx - 22, bx + 22, by + 14, bx - 28, bx + 28, by + 17, RGB(4, 6, 20));
    }

    /* 9. Hero Craft — Rear-3/4 Retro UFO-ish SpeedBoat traveling AWAY from us */
    {
        int32_t tilt = bank_x / 3;
        int32_t fl = e_playing ? (5 + (ui_bass_level >> 5) + (ui_drum_glow_vis[0] >> 6) + (int32_t)(ui_frame & 1u) * 2) : 1;
        uint16_t trim_c = e_frozen ? K_FROST : K_PAD;
        uint16_t flame_c = e_frozen ? K_FROST : K_ACC;
        uint16_t tip_l = ((ui_frame >> 2) & 1u) ? K_ACC : K_PAD;
        uint16_t tip_r = ((ui_frame >> 2) & 1u) ? K_PAD : K_ACC;

        /* Wide saucer hydro-wings (underside + chrome upper rim) */
        ss_trap(bx - 20 + tilt, bx + 20 + tilt, by - 2, bx - 42, bx + 42, by + 5, K_HULL_DARK);
        ss_trap(bx - 22 + tilt, bx + 22 + tilt, by - 4, bx - 41, bx + 41, by + 2, K_HULL);
        cv_line(bx - 41, by + 2, bx - 22 + tilt, by - 4, K_CHROME);
        cv_line(bx + 41, by + 2, bx + 22 + tilt, by - 4, K_CHROME);
        cv_rect(bx - 40, by + 2, 81, 2, ss_mix(K_CHROME, trim_c, 8));
        /* Pulsing saucer wingtip beacons */
        ss_disc(bx - 40, by + 2, 2, tip_l);
        ss_disc(bx + 40, by + 2, 2, tip_r);

        /* Angled twin rear tail fins */
        ss_trap(bx - 22 + tilt, bx - 17 + tilt, by - 12, bx - 20, bx - 12, by + 2, K_HULL);
        ss_trap(bx + 17 + tilt, bx + 22 + tilt, by - 12, bx + 12, bx + 20, by + 2, K_HULL);
        cv_line(bx - 22 + tilt, by - 12, bx - 20, by + 2, trim_c);
        cv_line(bx + 22 + tilt, by - 12, bx + 20, by + 2, trim_c);

        /* Sculpted speedboat V-hull stern & foreshortened deck */
        ss_trap(bx - 12 + tilt, bx + 12 + tilt, by - 7, bx - 20, bx + 20, by + 11, K_HULL_DARK);
        ss_trap(bx - 10 + tilt, bx + 10 + tilt, by - 8, bx - 18, bx + 18, by + 6, K_HULL);
        cv_line(bx - 18, by + 6, bx + 18, by + 6, K_CHROME);
        /* Converging retro racing stripes */
        cv_line(bx - 7, by + 5, bx - 4 + tilt, by - 7, trim_c);
        cv_line(bx + 7, by + 5, bx + 4 + tilt, by - 7, trim_c);
        cv_line(bx, by + 5, bx + tilt, by - 8, K_ACC);

        /* Glowing UFO glass canopy dome + specular crescent */
        ss_disc(bx + tilt, by - 9, 10, K_CHROME);
        ss_disc(bx + tilt, by - 9, 8, e_frozen ? RGB(20, 74, 118) : RGB(18, 42, 86));
        cv_rect(bx - 10 + tilt, by - 6, 21, 5, K_HULL);
        ss_disc(bx - 3 + tilt, by - 12, 3, K_ACC);
        cv_pset(bx - 4 + tilt, by - 13, K_WHITE);
        cv_pset(bx - 3 + tilt, by - 13, K_WHITE);

        /* Twin recessed afterburner nacelles + tapered plasma jet plumes */
        ss_round(bx - 16, by + 4, 10, 6, 2, K_HULL_DARK);
        ss_round(bx + 6, by + 4, 10, 6, 2, K_HULL_DARK);
        ss_trap(bx - 15, bx - 7, by + 9, bx - 12, bx - 10, by + 11 + fl, flame_c);
        ss_trap(bx + 7, bx + 15, by + 9, bx + 10, bx + 12, by + 11 + fl, flame_c);
        ss_trap(bx - 13, bx - 9, by + 8, bx - 11, bx - 11, by + 8 + (fl >> 1), K_WHITE);
        ss_trap(bx + 9, bx + 13, by + 8, bx + 11, bx + 11, by + 8 + (fl >> 1), K_WHITE);
        ss_disc(bx - 11, by + 7, 2, K_WHITE);
        ss_disc(bx + 11, by + 7, 2, K_WHITE);
        cv_rect(bx - 15, by + 4, 8, 1, trim_c);
        cv_rect(bx + 7, by + 4, 8, 1, trim_c);
    }
}

/* =========================================================================
 * Band 1 — View 1: PAD (AMB-1 12-note scale/chord ring + 4 voice bars + tone)
 * ========================================================================= */
static void draw_main_pad(void)
{
    int32_t i, cx = 120, cy = 68;
    uint32_t abs_pool = ((uint32_t)(proj.pool | 1u) << (proj.par[P_ROOT] % 12));
    uint32_t chord_mask = 0;
    char nm[16];
    int pcs[SS_NPAD];
    abs_pool = (abs_pool | (abs_pool >> 12)) & 0xFFFu;
    for (i = 0; i < (int)ui_chord_n; i++) {
        pcs[i] = ui_chord_pcs[i];
        chord_mask |= (1u << (ui_chord_pcs[i] % 12));
    }

    /* Left: 4 tall breathing voice bars */
    for (i = 0; i < (int)SS_NPAD; i++) {
        int32_t bx = 12 + i * 11, bh = 88;
        int32_t fh = ((int32_t)ui_pad_amp[i] * bh) / 255;
        ss_round(bx, 24, 7, bh, 3, K_PAD_T);
        if (fh >= 2) ss_round(bx, 24 + bh - fh, 7, fh, 3, K_PAD);
    }
    ss_micro_text_c(30, 118, "VOICES", K_DIM);

    /* Center: 12-note harmonic ring */
    for (i = 0; i < 12; i++) {
        int32_t x, y;
        int in_s = (int)((abs_pool >> i) & 1u);
        int in_c = (int)((chord_mask >> i) & 1u);
        ss_polar(cx, cy, 42, i, 12, &x, &y);
        if (i == proj.par[P_ROOT] % 12) ss_disc(x, y, 7, K_TEXT);
        if (in_c) ss_disc(x, y, 5, K_PAD);
        else if (in_s) ss_disc(x, y, 3, K_BELL);
        else ss_disc(x, y, 1, K_LINE);
    }
    ss_chord_name(pcs, ui_chord_n, nm);
    ss_cv_text_c(cx, cy - 8, &FONT_S, nm, e_frozen ? K_FROST : K_TEXT);

    /* Right: Colour visualizer (Rhodes FM ring vs Voices dual-formant curve) */
    ss_round(176, 26, 56, 76, 6, K_PANEL);
    cv_rect(176, 26, 56, 1, K_LINE);
    if (proj.par[P_PADTONE] == 1) {
        int32_t x, p1 = 16 + (proj.par[P_BRIGHT] / 8), p2 = 34 + (proj.par[P_BRIGHT] / 10);
        for (x = 0; x < 46; x++) {
            int32_t d1 = x - p1, d2 = x - p2;
            int32_t y1 = 18 / (1 + (d1 * d1) / 14);
            int32_t y2 = 14 / (1 + (d2 * d2) / 18);
            int32_t h = y1 + y2 + 4;
            cv_rect(181 + x, 86 - h, 1, h, ss_mix(K_PAD, K_ACC, (x * 16) / 46));
        }
        ss_micro_text_c(204, 108, "VOICES", K_PAD);
    } else {
        int32_t prev_x = 181, prev_y = 64;
        for (i = 1; i < 46; i++) {
            int32_t m = ss_sin8(i * 12) >> 12;
            int32_t wy = 64 - ((ss_sin8(i * 6 + m + (int32_t)ui_frame * 6) * 18) / 32767);
            cv_line(prev_x, prev_y, 181 + i, wy, K_PAD);
            prev_x = 181 + i;
            prev_y = wy;
        }
        ss_micro_text_c(204, 108, "RHODES", K_ACC);
    }
}

/* =========================================================================
 * Band 1 — View 2: BELLS (4 concentric orbital tape-loop rings)
 * ========================================================================= */
static void draw_main_bells(void)
{
    static const int32_t LR[SS_NLOOP] = {22, 32, 42, 52};
    int32_t l, s, cx = 104, cy = 68;
    char octbuf[12];
    for (l = 0; l < (int)SS_NLOOP; l++) {
        int32_t len = LOOP_LEN[l];
        int32_t pos = ui_loop_pos[l];
        int32_t g = ui_loop_glow_vis[l] >> 4;
        for (s = 0; s < len; s++) {
            int32_t x, y;
            ss_polar(cx, cy, LR[l], s, len, &x, &y);
            if (loop_note[l][s] >= 0) {
                uint16_t nc = (s == pos && e_playing) ? ss_mix(K_BELL, K_WHITE, g) : K_BELL;
                ss_disc(x, y, (s == pos && e_playing) ? 3 : 2, nc);
            } else {
                cv_pset(x, y, ss_mix(K_LINE, K_BELL, 5));
            }
        }
        if (e_playing) {
            int32_t x, y;
            ss_polar(cx, cy, LR[l], pos, len, &x, &y);
            ss_disc(x, y, g > 6 ? 3 : 2, ss_mix(K_DIM, K_WHITE, g));
        }
    }
    ss_micro_text_c(cx, cy - 3, "BELLS", K_BELL);

    /* Right readout card */
    ss_round(170, 22, 62, 92, 6, K_PANEL);
    ss_micro_text_c(201, 30, "LOOPS", K_DIM);
    ss_micro_text_c(201, 44, "13/17", K_BELL);
    ss_micro_text_c(201, 56, "23/29", K_BELL);
    cv_rect(178, 70, 46, 1, K_LINE);
    ss_micro_text_c(201, 78, "OCTAVE", K_DIM);
    fmt_param(P_BOCT, proj.par[P_BOCT], octbuf);
    ss_cv_text_c(201, 90, &FONT_S, octbuf, K_TEXT);

    /* 32-step phrase recorder strip */
    {
        int32_t s, any = (e_rec != REC_OFF);
        for (s = 0; s < 32 && !any; s++) {
            if (rec_note[s][0] > 0 || rec_note[s][1] > 0) any = 1;
        }
        if (any) {
            int32_t gx = 16;
            for (s = 0; s < 32; s++) {
                int32_t x = gx + s * 6;
                int has = (rec_note[s][0] > 0 || rec_note[s][1] > 0);
                int cur = (e_playing && (int32_t)ui_rec_step == s);
                uint16_t c = cur ? (e_rec == REC_ARM ? K_CORAL : K_WHITE)
                                 : (has ? (e_rec == REC_LOOP ? K_PULSE : K_BELL) : K_LINE);
                cv_rect(x, cur ? 123 : 125, 4, cur ? 7 : (has ? 5 : 2), c);
            }
        }
    }
}

/* =========================================================================
 * Band 1 — View 3: BASS (Amber sub-orbital oscilloscope + glide readout)
 * ========================================================================= */
static void draw_main_bass(void)
{
    int32_t x, prev_y = 66;
    char nb[12];
    int32_t note = ui_bass_midi;
    ss_round(10, 14, 152, 108, 8, K_PANEL);
    cv_rect(16, 68, 140, 1, K_BASS_T);

    for (x = 0; x < 140; x++) {
        int32_t ph = x * 5 + (int32_t)(ui_frame * (e_playing ? 12 : 0));
        int32_t s1 = ss_sin8(ph);
        int32_t s2 = ss_sin8(ph >> 1) >> 1;
        int32_t amp = e_playing ? (12 + (ui_bass_level >> 3)) : 2;
        int32_t wy = 68 - (((s1 + s2) * amp) / 49152);
        if (x > 0) cv_line(16 + x - 1, prev_y, 16 + x, wy, K_BASS);
        prev_y = wy;
    }
    ss_micro_text(18, 22, "SINE + SUB", K_DIM);
    if (ui_bass_is_fifth) {
        ss_round(126, 20, 28, 13, 3, K_BASS);
        ss_micro_text_c(140, 23, "5TH", K_BG);
    }

    /* Right note & glide card */
    ss_round(170, 14, 60, 108, 8, K_PANEL);
    ss_micro_text_c(200, 24, "NOTE", K_DIM);
    nb[0] = NOTE_NAME[note % 12][0];
    if (NOTE_NAME[note % 12][1]) {
        nb[1] = NOTE_NAME[note % 12][1];
        nb[2] = (char)('0' + (note / 12) - 1);
        nb[3] = 0;
    } else {
        nb[1] = (char)('0' + (note / 12) - 1);
        nb[2] = 0;
    }
    ss_cv_text_c(200, 39, &FONT_S, nb, K_BASS);
    cv_rect(178, 62, 44, 1, K_LINE);
    ss_micro_text_c(200, 72, "GLIDE", K_DIM);
    {
        int32_t gw = (proj.par[P_GLIDE] * 40) / 100;
        ss_round(180, 86, 40, 6, 3, K_BASS_T);
        if (gw >= 2) ss_round(180, 86, gw, 6, 3, K_BASS);
    }
    ss_micro_text_c(200, 100, ui_bass_is_fifth ? "LEAN 5" : "ROOT", K_TEXT);
}

/* =========================================================================
 * Band 1 — View 4: PULSE (3 large side-by-side Euclidean rings)
 * ========================================================================= */
static void draw_main_pulse(void)
{
    static const char *const DNAME[SS_NDRUM] = {"KICK 16", "CH 12", "OH 7"};
    static const int32_t CX[SS_NDRUM] = {44, 120, 196};
    int32_t d, s;
    for (d = 0; d < (int)SS_NDRUM; d++) {
        int32_t n = DRUM_N[d], cx = CX[d], cy = 58;
        uint32_t pat = ui_drum_pat[d];
        int32_t g = ui_drum_glow_vis[d] >> 4;
        for (s = 0; s < n; s++) {
            int32_t x, y;
            int hit = (int)((pat >> s) & 1u);
            int cur = e_playing && (s == (int)ui_drum_pos[d]);
            ss_polar(cx, cy, 26, s, n, &x, &y);
            if (hit) ss_disc(x, y, cur ? 4 : 3, cur ? K_WHITE : K_PULSE);
            else if (cur) ss_disc(x, y, 2, K_ACC);
            else cv_rect(x - 1, y - 1, 2, 2, ss_mix(K_LINE, K_PULSE, 4));
        }
        ss_disc(cx, cy, 2 + g / 4, ss_mix(K_PULSE_T, K_PULSE, g));
        ss_micro_text_c(cx, 96, DNAME[d], K_DIM);
    }
    /* Bottom SWING & HATS bar */
    ss_round(14, 112, 212, 16, 4, K_PANEL);
    ss_micro_text(22, 117, "SWING", K_DIM);
    {
        int32_t sw = (proj.par[P_SWING] * 48) / 100;
        ss_round(58, 118, 48, 4, 2, K_PULSE_T);
        if (sw >= 2) ss_round(58, 118, sw, 4, 2, K_PULSE);
    }
    ss_micro_text(128, 117, "HATS", K_DIM);
    {
        int32_t hw = (proj.par[P_HATS] * 52) / 100;
        ss_round(160, 118, 52, 4, 2, K_PULSE_T);
        if (hw >= 2) ss_round(160, 118, hw, 4, 2, K_ACC);
    }
}

/* =========================================================================
 * Band 1 — View 5: SPACE (Dual spinning tape reels + Shimmer plate chamber)
 * ========================================================================= */
static void draw_main_space(void)
{
    int32_t r, sp, i;
    /* Left: Echoplex dual tape reels */
    ss_round(10, 16, 108, 104, 8, K_PANEL);
    cv_line(36, 78, 92, 78, ss_mix(K_LINE, K_CORAL, (proj.par[P_ECHO] * 16) / 100));
    cv_line(36, 79, 92, 79, ss_mix(K_LINE, K_PAD, (proj.par[P_ECHO] * 16) / 100));
    for (r = 0; r < 2; r++) {
        int32_t rcx = (r == 0) ? 38 : 90, rcy = 58;
        ss_disc(rcx, rcy, 19, ss_mix(K_LINE, K_CHROME, 6));
        ss_disc(rcx, rcy, 18, K_PANEL2);
        ss_disc(rcx, rcy, 16, K_BG);
        ss_disc(rcx, rcy, 6, K_CHROME);
        for (sp = 0; sp < 3; sp++) {
            int32_t a = (int32_t)ui_reel_ang + sp * 85;
            int32_t sx = rcx + (ss_sin8(a) * 14) / 32767;
            int32_t sy = rcy - (ss_cos8(a) * 14) / 32767;
            cv_line(rcx, rcy, sx, sy, K_ACC);
        }
    }
    ss_micro_text_c(64, 96, "TAPE ECHO", K_DIM);
    ss_micro_text_c(64, 106, ETIME_NAME[proj.par[P_ETIME] % 6], K_ACC);

    /* Right: Shimmer plate chamber */
    {
        int32_t sg = (int32_t)(ui_shim_level >> 4);
        uint16_t bgc = e_frozen ? K_FROST_T : ss_mix(K_PANEL, K_PAD_T, sg >> 1);
        uint16_t bdc = e_frozen ? K_FROST : ss_mix(K_LINE, K_ACC, sg);
        ss_round(126, 16, 104, 104, 8, bgc);
        if (e_frozen || sg > 2) {
            cv_rect(126, 16, 104, 1, bdc);
            cv_rect(126, 119, 104, 1, bdc);
            cv_rect(126, 16, 1, 104, bdc);
            cv_rect(229, 16, 1, 104, bdc);
        }
    }
    {
        int32_t stars = 8 + (proj.par[P_REVERB] / 5);
        uint32_t s = 0x9912345u;
        for (i = 0; i < stars; i++) {
            int32_t sx, sy;
            s = s * 1664525u + 1013904223u;
            sx = 136 + (int32_t)(((s >> 24) + ui_frame * (uint32_t)(i & 1)) % 84u);
            s = s * 1664525u + 1013904223u;
            sy = 26 + (int32_t)((s >> 24) % 62u);
            ss_disc(sx, sy, (i % 5 == 0) ? 2 : 1, e_frozen ? K_FROST : ((i & 1) ? K_PAD : K_ACC));
        }
    }
    ss_micro_text_c(178, 96, e_frozen ? "FROZEN" : "SHIMMER", e_frozen ? K_FROST : K_TEXT);
    ss_micro_text_c(178, 106, "PLATE", K_DIM);
}

/* =========================================================================
 * Band 1 — View 6: SETUP (12-key scale-pool mini keyboard + info badges)
 * ========================================================================= */
static void draw_main_setup(void)
{
    static const uint8_t IS_BLK[12] = {0,1,0,1,0,0,1,0,1,0,1,0};
    int32_t i, wx = 18;
    uint32_t abs_pool = ((uint32_t)(proj.pool | 1u) << (proj.par[P_ROOT] % 12));
    abs_pool = (abs_pool | (abs_pool >> 12)) & 0xFFFu;

    ss_round(10, 12, 220, 68, 8, K_PANEL);
    ss_micro_text_c(120, 19, "SCALE POOL", K_DIM);
    /* White keys */
    for (i = 0; i < 12; i++) {
        if (IS_BLK[i]) continue;
        {
            int in_s = (int)((abs_pool >> i) & 1u);
            int is_r = (i == proj.par[P_ROOT] % 12);
            uint16_t kc = is_r ? K_GOLD : (in_s ? K_ACC : K_PANEL2);
            ss_round(wx, 31, 26, 40, 3, kc);
            wx += 29;
        }
    }
    /* Black keys */
    {
        static const int32_t BX[12] = {0, 36, 0, 65, 0, 0, 123, 0, 152, 0, 181, 0};
        for (i = 0; i < 12; i++) {
            if (!IS_BLK[i]) continue;
            {
                int in_s = (int)((abs_pool >> i) & 1u);
                int is_r = (i == proj.par[P_ROOT] % 12);
                uint16_t kc = is_r ? K_GOLD : (in_s ? K_PAD : K_BG);
                ss_round(BX[i], 31, 18, 24, 2, kc);
            }
        }
    }

    /* Info badges */
    ss_round(10, 88, 106, 36, 6, K_PANEL);
    ss_micro_text_c(63, 95, "SUBSPACE", K_ACC);
    ss_micro_text_c(63, 108, "FM-1_34X", K_DIM);

    ss_round(124, 88, 106, 36, 6, K_PANEL);
    ss_micro_text_c(177, 95, ui_dirty ? "UNSAVED" : "SAVED", ui_dirty ? K_GOLD : K_PULSE);
    ss_micro_text_c(177, 108, "HOLD:HELP", K_DIM);
}

/* =========================================================================
 * Hold-for-help card overlay (0.8 s hold on any non-SAVE button)
 * ========================================================================= */
static void draw_main_help(uint8_t b)
{
    const char *title = "BUTTON";
    const char *l1 = "";
    const char *l2 = "";
    switch (b) {
    case BTN_HOME: title = "GARDEN"; l1 = "VOYAGE VIEW"; l2 = "TEMPO EVOLVE MOTION DRIFT"; break;
    case BTN_ENV:  title = "PAD";    l1 = "BREATHING CHORD"; l2 = "LEVEL SWELL BRIGHT COLOUR"; break;
    case BTN_ARP:  title = "BELLS";  l1 = "4 TAPE LOOPS"; l2 = "13 / 17 / 23 / 29 STEPS"; break;
    case BTN_LFO:  title = "BASS";   l1 = "SINE + SUB"; l2 = "LEVEL OCTAVE GLIDE FIFTH"; break;
    case BTN_SEQ:  title = "PULSE";  l1 = "EUCLIDEAN DRUMS"; l2 = "16 / 12 / 7 POLYRHYTHM"; break;
    case BTN_FX:   title = "SPACE";  l1 = "ECHO + PLATE"; l2 = "SATURATED TAPE + SHIMMER"; break;
    case BTN_GLO:  title = "SETUP";  l1 = "SCALE & SYSTEM"; l2 = "ROOT TUNE MIDI LIGHTS"; break;
    case BTN_PLAY: title = "PLAY";   l1 = "GROW OR REST"; l2 = "TAILS RING ON"; break;
    case BTN_REC:  title = "FREEZE"; l1 = "HOLD CHORD"; l2 = "INFINITE SHIMMER TAIL"; break;
    case BTN_EDIT: title = "EDIT";   l1 = "TAP: NEXT CHORD"; l2 = "HOLD: REC / LOOP / OFF"; break;
    case BTN_SEL:  title = "SELECT"; l1 = "TAP: NEXT PAGE"; l2 = "HOLD + KEY: EDIT SCALE"; break;
    case BTN_OCT_DOWN:
    case BTN_OCT_UP: title = "OCTAVE"; l1 = "BELL OCTAVE"; l2 = "-2 TO +2"; break;
    default: break;
    }
    cv_rect(0, 0, 240, SS_MAIN_H, K_BG);
    ss_round(14, 14, 212, 108, 8, K_PANEL);
    ss_round(14, 14, 212, 26, 8, K_ACC);
    cv_rect(14, 34, 212, 6, K_ACC);
    ss_cv_text_c(120, 19, &FONT_S, title, K_BG);
    ss_micro_text_c(120, 60, l1, K_TEXT);
    ss_micro_text_c(120, 82, l2, K_DIM);
}

static void draw_main(void)
{
    if (ui_help) {
        uint32_t h = ss_hash(2166136261u, 0x80000000u | (uint32_t)ui_help);
        if (h == ui_sig_main) return;
        ui_sig_main = h;
    } else if (ui_view == V_SETUP) {
        uint32_t h = ss_hash(2166136261u, (uint32_t)ui_view | ((uint32_t)proj.pool << 8) | ((uint32_t)ui_dirty << 24));
        h = ss_hash(h, (uint32_t)(proj.par[P_ROOT] + 64));
        if (h == ui_sig_main) return;
        ui_sig_main = h;
    } else {
        ui_sig_main = 0;
    }

    cv_begin(240, SS_MAIN_H, K_BG);
    if (ui_help) {
        draw_main_help(ui_help - 1u);
    } else {
        switch (ui_view) {
        case V_GARDEN: draw_main_garden(); break;
        case V_PAD:    draw_main_pad();    break;
        case V_BELLS:  draw_main_bells();  break;
        case V_BASS:   draw_main_bass();   break;
        case V_PULSE:  draw_main_pulse();  break;
        case V_SPACE:  draw_main_space();  break;
        case V_SETUP:  draw_main_setup();  break;
        default:       draw_main_garden(); break;
        }
    }
    cv_blit(0, SS_MAIN_Y);
}

/* =========================================================================
 * Band 2 — Knob Strip (240 x 76, dirty-hashed, 7 page dots, rotary dials)
 * ========================================================================= */
static void draw_knobs(void)
{
    int i, hot_i = (ui_touched >= 0 && (int32_t)(ui_touch_until - fm1_ms) > 0) ? ui_touched : -1;
    uint32_t h = ss_hash(2166136261u, (uint32_t)ui_view | ((uint32_t)(hot_i + 1) << 8) | ((uint32_t)e_frozen << 16));
    for (i = 0; i < 4; i++) {
        int p = VIEW_KNOB[ui_view][i];
        int val = (p == K_LEDS) ? proj.leds : proj.par[p];
        h = ss_hash(h, (uint32_t)(val + 256));
    }
    if (h == ui_sig_knb) return;
    ui_sig_knb = h;

    cv_begin(240, SS_KNB_H, K_BG);

    /* Top rule + page title + 7 page indicator dots */
    {
        int32_t dots_x = 194;
        const char *vn = VIEW_NAME[ui_view];
        int32_t title_x = dots_x - 6 - ss_micro_w(vn);
        cv_rect(6, 6, title_x - 10, 1, K_LINE);
        ss_micro_text(title_x, 3, vn, e_frozen ? K_FROST : K_ACC);
        for (i = 0; i < (int)SS_NVIEWS; i++) {
            ss_disc(dots_x + i * 6 + 2, 6, 2, (i == (int)ui_view) ? (e_frozen ? K_FROST : K_ACC) : K_LINE);
        }
    }

    /* 4 knob columns (60 px each) */
    for (i = 0; i < 4; i++) {
        int32_t x = i * 60, cx = x + 30;
        int p = VIEW_KNOB[ui_view][i];
        int lo = (p == K_LEDS) ? 0 : PARAMS[p].lo;
        int hi = (p == K_LEDS) ? 2 : PARAMS[p].hi;
        int val = (p == K_LEDS) ? proj.leds : proj.par[p];
        int hot = (hot_i == i);
        char vb[16];

        if (i > 0) cv_rect(x, 16, 1, 54, K_LINE);
        if (hot) {
            ss_round(x + 3, 13, 54, 60, 6, K_PANEL2);
            cv_rect(x + 6, 13, 48, 2, K_ACC);
        }
        ss_micro_text_c(cx, 17, KNOB_LABEL[ui_view][i], hot ? K_TEXT : K_DIM);
        if (hi - lo <= 5) {
            /* Discrete switch pips */
            int n = hi - lo + 1, j;
            int pw = (n > 4) ? 6 : 9, gap = 3;
            int w0 = n * (pw + gap) - gap;
            uint16_t lit_c = hot ? K_ACC : (e_frozen ? K_FROST : K_PAD);
            for (j = 0; j < n; j++) {
                uint16_t pc = (j == val - lo) ? lit_c : K_LINE;
                ss_round(cx - w0 / 2 + j * (pw + gap), 36, pw, 8, 2, pc);
            }
        } else {
            int32_t frac = (hi > lo) ? (((val - lo) * 256) / (hi - lo)) : 0;
            uint16_t fill_c = hot ? K_ACC : (e_frozen ? K_FROST : K_PAD);
            ss_arc(cx, 40, 12, frac, lo < 0, K_LINE, fill_c, K_WHITE);
        }
        fmt_param(p, val, vb);
        ss_cv_text_c(cx, 56, &FONT_S, vb, hot ? K_ACC : K_TEXT);
    }
    cv_blit(0, SS_KNB_Y);
}

static void ui_draw(void)
{
    draw_header();
    draw_main();
    draw_knobs();
}

/* The 27 note keys: bit n = MIDI 53 + n (F3 .. G5). rel = scale degree offset from the root, 0..11 */
#define SS_NKEYS 27
static int key_rel(int n)
{
    return ((53 + n - (int)proj.par[P_ROOT]) % 12 + 12) % 12;
}

/* Key -> MIDI note, snapped up into the scale so you can't play a wrong note; OCT-/OCT+ transpose */
static int key_midi(int n)
{
    int m = 53 + n + 12 * (int)proj.par[P_BOCT];
    int i, root = proj.par[P_ROOT];
    uint32_t pool = (uint32_t)(proj.pool | 1u);
    for (i = 0; i < 12; i++) {
        int rel = ((m + i - root) % 12 + 12) % 12;
        if ((pool >> rel) & 1u) { m += i; break; }
    }
    return clamp_i32(m, 36, 103);
}

static void live_push(int midi)
{
    uint8_t nh = (uint8_t)((ev_head + 1u) & (SS_NEV - 1u));
    if (nh != ev_tail) { ev_note[ev_head] = (uint8_t)midi; ev_head = nh; }
}

static void ui_update_leds(void)
{
    static const uint8_t page_btn[SS_NVIEWS] = {
        BTN_HOME, BTN_ENV, BTN_ARP, BTN_LFO, BTN_SEQ, BTN_FX, BTN_GLO
    };
    static uint32_t ui_sig_leds = 0xFFFFFFFFu;
    int i;
    int all_on = (proj.leds == 1);
    int keys_on = (proj.leds != 0);
    int rec_led = (e_rec == REC_LOOP) || (e_rec == REC_ARM && ((fm1_ms >> 8) & 1u));
    uint32_t h = (uint32_t)proj.leds | ((uint32_t)e_playing << 2) | ((uint32_t)e_frozen << 3) |
                 ((uint32_t)ui_view << 4) | ((uint32_t)e_rec << 8) | ((uint32_t)rec_led << 10) |
                 ((uint32_t)(proj.pool & 0xFFFu) << 12) | ((uint32_t)(proj.par[P_ROOT] & 15) << 24);
    if (h == ui_sig_leds) return;
    ui_sig_leds = h;

    fm1_led_key(BTN_PLAY, all_on && e_playing);
    fm1_led_key(BTN_REC, all_on && e_frozen);
    fm1_led_key(BTN_EDIT, all_on && rec_led);
    for (i = 0; i < (int)SS_NVIEWS; i++) {
        fm1_led_key(page_btn[i], all_on && (ui_view == (uint8_t)i));
    }
    for (i = 0; i < SS_NKEYS; i++) {
        int in_pool = (((uint32_t)proj.pool | 1u) >> key_rel(i)) & 1u;
        fm1_led_key(KEY_LED(i), keys_on && in_pool);
    }
}

static void sync_engine_params(void)
{
    int p;
    for (p = 0; p < P_NPARAMS; p++) e_par[p] = proj.par[p];
    e_pool = proj.pool | 1u;
}

#if !defined(DINGHY_HOST) && !defined(SS_HOST_TEST)
static void ss_main_pace(uint32_t us)
{
    uint32_t start = fm1_ticks();
    uint32_t span = us * FM1_TICKS_PER_US;
    while ((uint32_t)(fm1_ticks() - start) < span)
        ;
}
#else
static void ss_main_pace(uint32_t us) { (void)us; }
#endif

static void app_main(void)
{
    uint32_t prev_keys = 0;
    uint32_t next_draw = 0;
    uint32_t edit_down_ms = 0;
    uint8_t edit_handled = 1, sel_down = 0, sel_used = 0;
    int i;

    e_ready = 0;
    proj_load();
    engine_init();
    e_ready = 1;
    ui_voyage_init();
    ui_draw();

    for (;;) {
        uint32_t released = 0;
        uint32_t pressed;
        uint32_t keys, kdown;
        int delta, busy_pass;

        platform_poll();

        pressed = fm1_input_edges(&released);
        keys = fm1_in.notes;
        kdown = (keys & ~prev_keys) | fm1_input_note_edges();
        prev_keys = keys;
        busy_pass = (pressed || released || kdown);

        /* Track button hold timestamps for help cards (non-SAVE buttons, 0.8s) */
        for (i = 0; i < 14; i++) {
            if (pressed & (1u << i)) ui_btn_down_ms[i] = fm1_ms;
            if (released & (1u << i)) {
                if (ui_help == (uint8_t)(i + 1)) ui_help = 0;
            }
            if (i != BTN_SAVE && i != BTN_EDIT && i != BTN_SEL && (fm1_in.buttons & (1u << i)) && !ui_help &&
                (fm1_ms - ui_btn_down_ms[i]) >= 800u) {
                ui_help = (uint8_t)(i + 1);
            }
        }

        /* SEL is a modifier: SEL + key = toggle that note in the scale; SEL alone = next page (on release) */
        if (pressed & (1u << BTN_SEL)) { sel_down = 1; sel_used = 0; }

        /* Keys: play scale-snapped bells (all 27 keys); with SEL held, toggle the note in the scale pool */
        if (kdown) {
            for (i = 0; i < SS_NKEYS; i++) {
                if (!(kdown & (1u << i))) continue;
                if (sel_down || (fm1_in.buttons & (1u << BTN_SEL))) {
                    int rel = key_rel(i);
                    if (rel != 0) proj.pool ^= (uint16_t)(1u << rel);
                    proj.pool |= 1u;
                    e_pool = proj.pool;
                    ui_dirty = 1;
                    sel_used = 1;
                    ui_flash_msg2("SCALE", NOTE_NAME[(53 + i) % 12]);
                } else {
                    live_push(key_midi(i));
                }
            }
        }

        /* Transport & function buttons (1:1 with AMB-1) */
        if (pressed & (1u << BTN_PLAY)) {
            e_playing ^= 1u;
            ui_flash_msg(e_playing ? "GROWING" : "RESTING");
        }
        if (pressed & (1u << BTN_REC)) {
            e_frozen ^= 1u;
            ui_flash_msg(e_frozen ? "FROZEN" : "THAWED");
        }
        /* EDIT: tap = next chord now; SEL+EDIT = clear phrase; hold 0.5 s = REC -> LOOP -> OFF */
        if (pressed & (1u << BTN_EDIT)) {
            if (sel_down) {
                sel_used = 1;
                edit_handled = 1;
                e_rec = REC_OFF;
                e_rec_clear = 1;
                ui_dirty = 1;
                ui_sig_hdr = 0;
                ui_flash_msg("PHRASE CLEARED");
            } else {
                edit_down_ms = fm1_ms;
                edit_handled = 0;
            }
        }
        if ((fm1_in.buttons & (1u << BTN_EDIT)) && !edit_handled && (fm1_ms - edit_down_ms) >= 500u) {
            edit_handled = 1;
            if (e_rec == REC_OFF) {
                e_rec_clear = 1;
                e_rec = REC_ARM;
                if (!e_playing) e_playing = 1;
                ui_flash_msg2("REC", "PLAY THE KEYS");
            } else if (e_rec == REC_ARM) {
                e_rec = REC_LOOP;
                ui_dirty = 1;
                ui_flash_msg("LOOP");
            } else {
                e_rec = REC_OFF;
                ui_flash_msg("LOOP OFF");
            }
            ui_sig_hdr = 0;
        }
        if ((released & (1u << BTN_EDIT)) && !edit_handled) {
            edit_handled = 1;
            e_cmd_next = 1;
            ui_flash_msg("NEXT CHORD");
        }
        if (released & (1u << BTN_SEL)) {
            if (!sel_used) ui_view = (uint8_t)((ui_view + 1u) % SS_NVIEWS);
            sel_down = 0;
        }
        if (pressed & (1u << BTN_HOME)) ui_view = V_GARDEN;
        if (pressed & (1u << BTN_ENV))  ui_view = V_PAD;
        if (pressed & (1u << BTN_ARP))  ui_view = V_BELLS;
        if (pressed & (1u << BTN_LFO))  ui_view = V_BASS;
        if (pressed & (1u << BTN_SEQ))  ui_view = V_PULSE;
        if (pressed & (1u << BTN_FX))   ui_view = V_SPACE;
        if (pressed & (1u << BTN_GLO))  ui_view = V_SETUP;

        if (pressed & (1u << BTN_OCT_DOWN)) {
            if (proj.par[P_BOCT] > -2) proj.par[P_BOCT]--;
            e_par[P_BOCT] = proj.par[P_BOCT];
            ui_dirty = 1;
        }
        if (pressed & (1u << BTN_OCT_UP)) {
            if (proj.par[P_BOCT] < 2) proj.par[P_BOCT]++;
            e_par[P_BOCT] = proj.par[P_BOCT];
            ui_dirty = 1;
        }

        /* SAVE: tap saves, hold 1.5s resets piece to recipe */
        if (pressed & (1u << BTN_SAVE)) {
            ui_save_down_ms = fm1_ms;
            ui_reset_done = 0;
        }
        if ((fm1_in.buttons & (1u << BTN_SAVE)) && !ui_reset_done && (fm1_ms - ui_save_down_ms) >= 1500u) {
            ss_slot_t s;
            piece_recipe(proj.piece, &s);
            proj_take(&s);
            sync_engine_params();
            e_cmd_regrow = 1;
            ui_reset_done = 1;
            ui_dirty = 1;
            ui_flash_msg("PIECE RESET");
        }
        if ((released & (1u << BTN_SAVE)) && !ui_reset_done) {
            proj_save();
            ui_dirty = 0;
            ui_flash_msg("SAVED");
        }

        /* Encoders: SELECT pages, ALGORITHM mode, PRESETS piece */
        delta = fm1_enc_take(ENC_SELECT);
        if (delta) {
            ui_view = (uint8_t)((ui_view + delta + SS_NVIEWS) % SS_NVIEWS);
            busy_pass = 1;
        }

        delta = fm1_enc_take(ENC_ALGORITHM);
        if (delta) {
            int m = (proj.par[P_MODE] + delta + (int)SS_NMODES) % (int)SS_NMODES;
            proj.par[P_MODE] = (int16_t)m;
            proj.pool = MODE_POOL[m];
            sync_engine_params();
            ui_dirty = 1;
            ui_flash_msg2("MODE", MODE_NAME[m]);
            busy_pass = 1;
        }

        delta = fm1_enc_take(ENC_PRESETS);
        if (delta) {
            proj_keep();
            proj.piece = (uint8_t)((proj.piece + delta + (int)SS_NPIECES) % (int)SS_NPIECES);
            proj_take(&proj.slot[proj.piece]);
            sync_engine_params();
            e_cmd_regrow = 1;
            ui_dirty = 1;
            ui_flash_msg(PIECES[proj.piece].name);
            busy_pass = 1;
        }

        /* KNOB 1..4: active page parameters with gentle acceleration */
        for (i = 0; i < 4; i++) {
            delta = fm1_enc_take(ENC_KNOB1 + i);
            if (delta) {
                int p = VIEW_KNOB[ui_view][i];
                if (p == K_LEDS) {
                    int nl = ((int)proj.leds + delta) % 3;
                    if (nl < 0) nl += 3;
                    proj.leds = (uint8_t)nl;
                } else {
                    int span = PARAMS[p].hi - PARAMS[p].lo;
                    int mult = (span >= 50) ? (delta > 2 || delta < -2 ? 4 : 2) : 1;
                    int nv = (int)proj.par[p] + delta * mult;
                    if (nv < PARAMS[p].lo) nv = PARAMS[p].lo;
                    if (nv > PARAMS[p].hi) nv = PARAMS[p].hi;
                    proj.par[p] = (int16_t)nv;
                    e_par[p] = (int16_t)nv;
                }
                ui_dirty = 1;
                ui_touched = (int8_t)i;
                ui_touch_until = fm1_ms + 1200u;
                busy_pass = 1;
            }
        }

        /* LEDs (honors proj.leds: 0=OFF, 1=ALL, 2=KEYS) */
        ui_update_leds();

        /* Refresh screen at ~10 FPS (100 ms cadence, atomic band blits) */
        if ((int32_t)(fm1_ms - next_draw) >= 0) {
            next_draw = fm1_ms + 100u;
            ui_voyage_step();
            ui_draw();
            busy_pass = 1;
        }
        if (!busy_pass) ss_main_pace(3000u);
    }
}
/* @ENGINE_END */
