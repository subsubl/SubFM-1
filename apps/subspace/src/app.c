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
#define SS_PROJ_FORMAT  1u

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
 * Integer Math Helpers (no float, no libgcc div64)
 * ========================================================================= */
static int32_t m15(int32_t a, int32_t b)
{
    return (int32_t)(((int64_t)a * (int64_t)b) >> 15);
}

static int32_t sat16(int32_t x)
{
    if (x > 32767) return 32767;
    if (x < -32767) return -32767;
    return x;
}

/* Warm soft-clip (SubSpace tape saturation): exact odd-symmetric cubic curve in Q15 */
static int32_t soft_tape(int32_t x)
{
    int32_t neg = (x < 0);
    int32_t ax = neg ? -x : x;
    int32_t x2, x3, c;
    if (ax > 32767) ax = 32767;
    x2 = (ax * ax) >> 15;
    x3 = (x2 * ax) >> 15;
    c = ((ax - (x3 / 3)) * 3) >> 1;
    if (c > 32767) c = 32767;
    return neg ? -c : c;
}

static int32_t sn(uint32_t ph)
{
    uint32_t i = ph >> 24;
    uint32_t f = (ph >> 16) & 255u;
    int32_t a = SIN256[i];
    int32_t b = SIN256[(i + 1u) & 255u];
    return a + (((b - a) * (int32_t)f) >> 8);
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

/* =========================================================================
 * Pure Music Helpers (Bjorklund Euclidean, Scale, Chord, Voice Leading)
 * ========================================================================= */
static uint32_t ss_euclid(int k, int n, int rot)
{
    uint32_t pat = 0;
    int i, acc = 0;
    if (n <= 0 || n > 32 || k <= 0) return 0u;
    if (k >= n) return (n == 32) ? 0xFFFFFFFFu : ((1u << n) - 1u);
    for (i = 0; i < n; i++) {
        if ((i * k) % n < k) {
            int pos = (i + rot) % n;
            if (pos < 0) pos += n;
            pat |= (1u << pos);
        }
        (void)acc;
    }
    return pat;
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
    int steps[12];
    int ns = ss_scale(pool, steps);
    int i, count = (ns >= 4) ? 4 : ns;
    for (i = 0; i < count; i++) {
        int s = (deg + i * 2) % ns;
        pcs[i] = (root + steps[s]) % 12;
    }
    return count;
}

static int nearest_midi(int from, int pc, int lo, int hi)
{
    int best = lo, best_d = 999, m;
    for (m = lo; m <= hi; m++) {
        if ((m % 12) == pc) {
            int d = m - from;
            if (d < 0) d = -d;
            if (d < best_d) { best_d = d; best = m; }
        }
    }
    return best;
}

static void ss_voice_lead(const int *from, const int *pcs, int nt, int *to, int lo, int hi)
{
    int i;
    for (i = 0; i < (int)SS_NPAD; i++) {
        int pc = pcs[i % nt];
        to[i] = nearest_midi(from[i], pc, lo, hi);
    }
}

static void ss_chord_name(const int *pcs, int n, char *buf)
{
    const char *rn = NOTE_NAME[pcs[0] % 12];
    int has_m3 = 0, has_M3 = 0, has_m7 = 0, has_M7 = 0, has_4 = 0;
    int i, p = 0;
    while (rn[p]) { buf[p] = rn[p]; p++; }
    for (i = 1; i < n; i++) {
        int iv = (pcs[i] - pcs[0] + 12) % 12;
        if (iv == 3) has_m3 = 1;
        if (iv == 4) has_M3 = 1;
        if (iv == 5) has_4 = 1;
        if (iv == 10) has_m7 = 1;
        if (iv == 11) has_M7 = 1;
    }
    if (has_m3) buf[p++] = 'm';
    else if (!has_M3 && has_4) { buf[p++] = 's'; buf[p++] = 'u'; buf[p++] = 's'; buf[p++] = '4'; }
    if (has_M7) { buf[p++] = 'M'; buf[p++] = '7'; }
    else if (has_m7) { buf[p++] = '7'; }
    buf[p] = 0;
}

/* =========================================================================
 * Persistence (settings_save / settings_load via SubCore)
 * ========================================================================= */
typedef struct {
    int16_t par[P_NPARAMS];
    uint16_t pool;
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

static int is_global_par(int p) { return (p == P_TUNE || p == P_MIDI); }

static void piece_recipe(int i, ss_slot_t *s)
{
    int p;
    if (i < 0 || i >= (int)SS_NPIECES) i = 0;
    for (p = 0; p < P_NPARAMS; p++) s->par[p] = PIECES[i].v[p];
    s->pool = MODE_POOL[PIECES[i].v[P_MODE]];
}

static void proj_take(const ss_slot_t *s)
{
    int p;
    for (p = 0; p < P_NPARAMS; p++) {
        if (!is_global_par(p)) proj.par[p] = s->par[p];
    }
    proj.pool = s->pool | 1u;
}

static void proj_keep(void)
{
    int p;
    for (p = 0; p < P_NPARAMS; p++) proj.slot[proj.piece].par[p] = proj.par[p];
    proj.slot[proj.piece].pool = proj.pool | 1u;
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
}

static void proj_save(void)
{
    proj_keep();
    settings_save(&proj, sizeof(proj));
}

/* =========================================================================
 * Engine State (audio ISR owns DSP state; main loop posts via volatile)
 * ========================================================================= */
static volatile int16_t e_par[P_NPARAMS];
static volatile uint16_t e_pool = 0x05ADu;
static volatile uint8_t e_playing = 1;
static volatile uint8_t e_frozen = 0;
static volatile uint8_t e_cmd_next = 0;
static volatile uint8_t e_cmd_regrow = 0;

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

/* Pad voices (4 breathing voices) */
typedef struct {
    uint32_t ph_l, ph_r, mph, inc;
    int32_t note;
    int32_t env;         /* Q15 0..32767 */
    uint32_t breath_pos; /* samples into current breath */
    uint32_t breath_len; /* total breath length in samples */
    int32_t lp_l, lp_r;
    /* Dual-formant vowel filter state (Voices mode) */
    int32_t f1_l, f1_r, f2_l, f2_r;
} pad_v_t;
static pad_v_t pads[SS_NPAD];

/* Bell FM voices (4 polyphonic slots) */
#define NBELL_V 4u
typedef struct {
    uint32_t cph, mph, inc, minc;
    int32_t env, menv;
    int32_t pan; /* Q15: -16384..+16384 */
    uint8_t active;
} bell_v_t;
static bell_v_t bells[NBELL_V];
static uint32_t bell_rr = 0;

/* Tape loops for bells */
static int8_t loop_note[SS_NLOOP][SS_LOOP_MAX];
static uint8_t loop_pos[SS_NLOOP];

/* Bass voice */
static uint32_t bass_ph = 0, bass_sub_ph = 0;
static uint32_t bass_inc = 0, bass_target_inc = 0;
static int32_t bass_env = 0, bass_lp = 0;

/* Euclidean drums */
static uint32_t drum_pat[SS_NDRUM];
static uint8_t drum_pos[SS_NDRUM];
static int32_t kick_env = 0, kick_ph = 0, kick_inc = 0;
static int32_t ch_env = 0, oh_env = 0;
static int32_t hat_hp = 0, hat_prev = 0, hat_lp = 0;

/* Harmony & clocks */
static int chord_deg = 0;
static int chord_pcs[SS_NPAD] = {2, 5, 9, 0};
static int chord_n = 4;
static uint32_t step_acc = 0;
static uint32_t sixteenth_count = 0;
static uint32_t drift_acc = 0;
static uint32_t arc_ph = 0;

/* Space buffers (integer Q15, sized conservatively for SubCore RAM budget) */
#define ECHO_LEN   7056u   /* ~160 ms Echoplex slap */
#define LOOP_LEN_S 22050u  /* ~500 ms stereo-spread long tape loop */
#define AP1_LEN    142u    /* input all-pass diffuser 1 */
#define AP2_LEN    211u    /* input all-pass diffuser 2 */
#define REV_A      1327u
#define REV_B      1789u
#define REV_C      2293u
#define REV_D      2719u

static int16_t ap1_buf[AP1_LEN] SS_POOL;
static int16_t ap2_buf[AP2_LEN] SS_POOL;
static uint32_t ap1_p = 0, ap2_p = 0;
static uint32_t rev_lfo_ph = 0;

static int16_t echo_buf[ECHO_LEN] SS_POOL;
static uint32_t echo_pos = 0;
static int32_t echo_lp = 0;

static int16_t tape_buf[LOOP_LEN_S] SS_POOL;
static uint32_t tape_pos = 0;
static int32_t tape_lp = 0;

static int16_t rev_a[REV_A] SS_POOL;
static int16_t rev_b[REV_B] SS_POOL;
static int16_t rev_c[REV_C] SS_POOL;
static int16_t rev_d[REV_D] SS_POOL;
static uint32_t ra_p = 0, rb_p = 0, rc_p = 0, rd_p = 0;
static int32_t rev_lp_l = 0, rev_lp_r = 0;
static uint32_t shim_ph = 0;
static int32_t shim_env = 0;

/* =========================================================================
 * Engine Control Helpers (ISR context)
 * ========================================================================= */
static void drums_rebuild(void)
{
    int hits = e_par[P_HITS];
    int k0 = (hits * 5) / 100;
    int k1 = (hits * 7) / 100;
    int k2 = (hits * 3) / 100;
    if (hits > 0 && k0 == 0) k0 = 1;
    drum_pat[0] = ss_euclid(k0, DRUM_N[0], 0);
    drum_pat[1] = ss_euclid(k1, DRUM_N[1], 1);
    drum_pat[2] = ss_euclid(k2, DRUM_N[2], 2);
    ui_drum_pat[0] = drum_pat[0];
    ui_drum_pat[1] = drum_pat[1];
    ui_drum_pat[2] = drum_pat[2];
}

static void loop_populate(uint32_t l)
{
    uint32_t i;
    int dens = e_par[P_DENSITY];
    int target = (dens * 5) / 100;
    if (dens > 0 && target == 0) target = 1;
    for (i = 0; i < SS_LOOP_MAX; i++) loop_note[l][i] = -1;
    for (i = 0; (int)i < target; i++) {
        uint32_t slot = (uint32_t)ss_irand(LOOP_LEN[l]);
        loop_note[l][slot] = (int8_t)(ss_irand(9) - 2);
    }
}

static void chord_apply(int advance)
{
    int steps[12], from[SS_NPAD], to[SS_NPAD];
    int ns = ss_scale(e_pool, steps);
    int i, boct;
    if (advance) {
        int jump = (ss_irand(3) == 0) ? 3 : (ss_irand(2) ? 1 : -1);
        chord_deg = (chord_deg + jump + ns * 4) % ns;
    }
    chord_n = ss_chord_tones(e_pool, e_par[P_ROOT], chord_deg, chord_pcs);
    for (i = 0; i < (int)SS_NPAD; i++) {
        from[i] = pads[i].note ? pads[i].note : (48 + chord_pcs[i % chord_n]);
        ui_chord_pcs[i] = (uint8_t)chord_pcs[i % chord_n];
    }
    ui_chord_n = (uint8_t)chord_n;
    ss_voice_lead(from, chord_pcs, chord_n, to, 48, 72);
    for (i = 0; i < (int)SS_NPAD; i++) {
        pads[i].note = to[i];
        pads[i].inc = note_inc(to[i]);
    }
    boct = 36 + (e_par[P_BASSOCT] * 12);
    {
        int pc = chord_pcs[0];
        uint8_t is5 = 0;
        if (ss_irand(100) < e_par[P_FIFTH] && chord_n >= 3) {
            pc = (pc + 7) % 12;
            is5 = 1;
        }
        ui_bass_midi = (uint8_t)(boct + pc);
        ui_bass_is_fifth = is5;
        bass_target_inc = note_inc(boct + pc);
        if (!bass_inc) bass_inc = bass_target_inc;
    }
    if (advance) ui_chord_seq++;
}

static void trigger_bell(uint32_t l, int8_t offset)
{
    int steps[12];
    int ns = ss_scale(e_pool, steps);
    int deg = (chord_deg + offset + ns * 4) % ns;
    int midi = 60 + (e_par[P_BOCT] * 12) + e_par[P_ROOT] + steps[deg];
    uint32_t idx = bell_rr++ % NBELL_V;
    bell_v_t *b = &bells[idx];
    b->inc = note_inc(midi);
    b->minc = b->inc * 2u; /* classic bell FM 2:1 ratio */
    b->cph = 0;
    b->mph = 0;
    b->env = 30000;
    b->menv = 12000 + (e_par[P_BTONE] * 180);
    b->pan = (l & 1u) ? 9000 : -9000;
    b->active = 1;
    ui_loop_glow[l] = 255;
    ui_bell_last_loop = (uint8_t)l;
    ui_bell_seq++;
    shim_env = 22000; /* excite SubSpace shimmer tail lightly */
}

static void engine_regrow(void)
{
    uint32_t l, i;
    chord_deg = 0;
    for (i = 0; i < SS_NPAD; i++) {
        pads[i].breath_len = (5u + i * 2u) * SS_SR;
        pads[i].breath_pos = i * SS_SR;
        pads[i].env = 0;
    }
    chord_apply(0);
    for (l = 0; l < SS_NLOOP; l++) {
        loop_pos[l] = 0;
        loop_populate(l);
    }
    for (i = 0; i < SS_NDRUM; i++) drum_pos[i] = 0;
    drums_rebuild();
    drift_acc = 0;
    ui_drift_q8 = 0;
}

static void engine_init(void)
{
    int p;
    for (p = 0; p < P_NPARAMS; p++) e_par[p] = proj.par[p];
    e_pool = proj.pool | 1u;
    engine_regrow();
}

static void on_sixteenth(void)
{
    uint32_t l, d;
    sixteenth_count++;
    ui_bars = sixteenth_count;

    /* Every beat (4 sixteenths), advance unequal bell tape loops */
    if ((sixteenth_count & 3u) == 0u) {
        for (l = 0; l < SS_NLOOP; l++) {
            uint8_t pos = loop_pos[l];
            int8_t off = loop_note[l][pos];
            if (off >= 0 && e_par[P_BELLS] > 0) {
                trigger_bell(l, off);
            }
            ui_loop_pos[l] = pos;
            pos++;
            if (pos >= LOOP_LEN[l]) {
                pos = 0;
                /* Evolve loop on wrap */
                if (ss_irand(100) < e_par[P_EVOLVE]) {
                    uint32_t slot = (uint32_t)ss_irand(LOOP_LEN[l]);
                    if (loop_note[l][slot] >= 0) loop_note[l][slot] = -1;
                    else loop_note[l][slot] = (int8_t)(ss_irand(9) - 2);
                }
            }
            loop_pos[l] = pos;
        }
    }

    /* Euclidean drums */
    if (e_par[P_PULSE] > 0) {
        for (d = 0; d < SS_NDRUM; d++) {
            uint8_t dp = drum_pos[d];
            ui_drum_pos[d] = dp;
            if (drum_pat[d] & (1u << dp)) {
                ui_drum_glow[d] = 255;
                if (d == 0) { kick_env = 28000; kick_inc = note_inc(38); ui_kick_seq++; }
                else if (d == 1) { ch_env = 14000; }
                else { oh_env = 16000; }
            }
            dp++;
            if (dp >= DRUM_N[d]) {
                dp = 0;
                if (d == 0 && ss_irand(100) < e_par[P_EVOLVE]) drums_rebuild();
            }
            drum_pos[d] = dp;
        }
    }

    /* Slow chord drift */
    if (!e_frozen) {
        uint32_t drift_sixteenths = 16u + (uint32_t)(e_par[P_DRIFT] * 2);
        drift_acc++;
        if (drift_acc >= drift_sixteenths) {
            drift_acc = 0;
            ui_drift_q8 = 0;
            chord_apply(1);
        } else {
            ui_drift_q8 = (uint8_t)((drift_acc * 255u) / drift_sixteenths);
        }
    }
}

/* =========================================================================
 * Audio ISR (integer-only stereo Q15 frames)
 * ========================================================================= */
static void app_audio(int32_t *out, uint32_t n)
{
    uint32_t i, v;
    int32_t pad_g = (e_par[P_PAD] * 240);
    int32_t bell_g = (e_par[P_BELLS] * 260);
    int32_t bass_g = (e_par[P_BASS] * 220);
    int32_t pulse_g = (e_par[P_PULSE] * 210);
    int32_t echo_amt = (e_par[P_ECHO] * 240);
    int32_t rev_amt = (e_par[P_REVERB] * 260);
    int32_t rev_fb = 16000 + (e_par[P_SIZE] * 145);
    int32_t bright = 1024 + (e_par[P_BRIGHT] * 120);
    uint32_t step_len = (uint32_t)((SS_SR * 15u) / (uint32_t)(e_par[P_TEMPO] > 0 ? e_par[P_TEMPO] : 72));
    uint32_t swing_add = (step_len * (uint32_t)e_par[P_SWING]) / 300u;
    int32_t hat_cut = 3000 + (e_par[P_HATS] * 260);
    int32_t glide_shift = 12 - (e_par[P_GLIDE] / 12);
    uint32_t etime_idx = (uint32_t)((e_par[P_ETIME] >= 0 && e_par[P_ETIME] < 6) ? e_par[P_ETIME] : 3);
    uint32_t echo_span = (step_len * ETIME_Q16_BEATS[etime_idx]);
    uint32_t tape_span;
    if (echo_span < 1024u) echo_span = 1024u;
    if (echo_span > ECHO_LEN) echo_span = ECHO_LEN;
    tape_span = echo_span * 3u;
    if (tape_span > LOOP_LEN_S) tape_span = LOOP_LEN_S;
    if (glide_shift < 4) glide_shift = 4;

    if (e_cmd_regrow) { e_cmd_regrow = 0; engine_regrow(); }
    if (e_cmd_next) { e_cmd_next = 0; chord_apply(1); drift_acc = 0; }

    /* Infinite tail when frozen */
    if (e_frozen) rev_fb = 31900;

    for (i = 0; i < n; i++) {
        int32_t L = 0, R = 0;
        int32_t bells_sum = 0;

        /* Slow ARC tide + gentle reverb tank modulation LFO */
        arc_ph += 22u;
        ui_arc = (int8_t)(sn(arc_ph) >> 8);
        rev_lfo_ph += 97u;

        /* Transport step clock (with P_SWING on off-sixteenths) */
        if (e_playing) {
            uint32_t cur_step = (sixteenth_count & 1u) ? (step_len + swing_add) : step_len;
            step_acc++;
            if (step_acc >= cur_step) {
                step_acc = 0;
                on_sixteenth();
            }
        }

        /* ---- PAD (4 breathing voices + Voices dual-formant + stereo orbital chorus) ---- */
        if (e_playing && pad_g > 0) {
            int32_t pl = 0, pr = 0;
            int32_t f1_k = 1800 + ((e_par[P_BRIGHT] * 24) + (ui_arc * 6));
            int32_t f2_k = 6400 + ((e_par[P_BRIGHT] * 48) - (ui_arc * 10));
            if (f1_k < 800) f1_k = 800;
            if (f2_k < 2400) f2_k = 2400;
            for (v = 0; v < (uint32_t)SS_NPAD; v++) {
                pad_v_t *p = &pads[v];
                uint32_t detune = 1200u + (v * 350u); /* anti-phase orbital width */
                int32_t s_l, s_r, env;
                p->breath_pos++;
                if (p->breath_pos >= p->breath_len) {
                    p->breath_pos = 0;
                    p->breath_len = (4u + (uint32_t)(e_par[P_SWELL] / 14) + v) * SS_SR;
                }
                /* Triangle breath envelope */
                if (p->breath_pos < (p->breath_len >> 1)) {
                    env = (int32_t)((p->breath_pos >> 6) * 32767u / ((p->breath_len >> 7) + 1u));
                } else {
                    uint32_t rem = p->breath_len - p->breath_pos;
                    env = (int32_t)((rem >> 6) * 32767u / ((p->breath_len >> 7) + 1u));
                }
                if (env > 32767) env = 32767;
                p->env = env;
                ui_pad_amp[v] = (uint8_t)(env >> 7);

                p->ph_l += p->inc + detune;
                p->ph_r += p->inc - detune;
                if (e_par[P_PADTONE] == 1) {
                    /* Voices mode: saw excitation through two vowel formant resonators */
                    int32_t saw_l = (int32_t)(p->ph_l >> 17) - 16384;
                    int32_t saw_r = (int32_t)(p->ph_r >> 17) - 16384;
                    p->f1_l += ((saw_l - p->f1_l) * f1_k) >> 15;
                    p->f1_r += ((saw_r - p->f1_r) * f1_k) >> 15;
                    p->f2_l += ((saw_l - p->f1_l - p->f2_l) * f2_k) >> 15;
                    p->f2_r += ((saw_r - p->f1_r - p->f2_r) * f2_k) >> 15;
                    s_l = (p->f1_l + (p->f2_l >> 1));
                    s_r = (p->f1_r + (p->f2_r >> 1));
                } else {
                    /* Rhodes mode: warm 2-op FM blooming brighter with swell */
                    int32_t mod;
                    p->mph += p->inc * 2u;
                    mod = (sn(p->mph) * 2800) >> 15;
                    s_l = sn(p->ph_l + (uint32_t)(mod << 14));
                    s_r = sn(p->ph_r - (uint32_t)(mod << 14));
                }
                p->lp_l += ((s_l - p->lp_l) * bright) >> 15;
                p->lp_r += ((s_r - p->lp_r) * bright) >> 15;
                pl += m15(p->lp_l, env);
                pr += m15(p->lp_r, env);
            }
            L += m15(pl >> 2, pad_g);
            R += m15(pr >> 2, pad_g);
            {
                uint8_t pk = 0;
                for (v = 0; v < (uint32_t)SS_NPAD; v++)
                    if (ui_pad_amp[v] > pk) pk = ui_pad_amp[v];
                ui_pad_peak = pk;
            }
        } else if (i == 0u) {
            ui_pad_peak = 0;
        }

        /* ---- BASS (sine + sub, gliding) ---- */
        if (e_playing && bass_g > 0) {
            int32_t bs;
            if (bass_inc < bass_target_inc) bass_inc += ((bass_target_inc - bass_inc) >> glide_shift) + 1u;
            else if (bass_inc > bass_target_inc) bass_inc -= ((bass_inc - bass_target_inc) >> glide_shift) + 1u;
            bass_ph += bass_inc;
            bass_sub_ph += bass_inc >> 1;
            bass_env += (22000 - bass_env) >> 10;
            ui_bass_level = (uint8_t)(bass_env >> 7);
            bs = (sn(bass_ph) + (sn(bass_sub_ph) >> 1)) >> 1;
            bass_lp += ((bs - bass_lp) * 4096) >> 15;
            bs = m15(m15(bass_lp, bass_env), bass_g);
            L += bs;
            R += bs;
        } else if (i == 0u) {
            ui_bass_level = 0;
        }

        /* ---- BELLS (4 FM voices) ---- */
        for (v = 0; v < NBELL_V; v++) {
            bell_v_t *b = &bells[v];
            if (!b->active) continue;
            b->cph += b->inc;
            b->mph += b->minc;
            {
                int32_t mod = m15(sn(b->mph), b->menv);
                int32_t s = m15(sn(b->cph + (uint32_t)(mod << 15)), b->env);
                s = m15(s, bell_g);
                bells_sum += s;
                L += m15(s, 16384 - (b->pan >> 1));
                R += m15(s, 16384 + (b->pan >> 1));
            }
            if ((i & 7u) == 0u) {
                b->env -= (b->env >> 10) + 1;
                b->menv -= (b->menv >> 8) + 1;
                if (b->env < 8) b->active = 0;
            }
        }

        /* ---- PULSE (thump + P_HATS-filtered hats) ---- */
        if (kick_env > 12) {
            int32_t ks;
            kick_ph += kick_inc;
            ks = m15(m15(sn((uint32_t)kick_ph), kick_env), pulse_g);
            L += ks;
            R += ks;
            kick_inc -= (kick_inc >> 9);
            if (kick_inc < 2000000) kick_inc = 2000000;
            kick_env -= (kick_env >> 8) + 2;
        }
        if (ch_env > 12 || oh_env > 12) {
            int32_t nz = (int32_t)(ss_rnd() >> 17) - 16384;
            int32_t hp = nz - hat_prev;
            hat_prev = nz;
            hat_hp = (hat_hp + hp) >> 1;
            hat_lp += ((hat_hp - hat_lp) * hat_cut) >> 15;
            if (ch_env > 12) {
                int32_t h = m15(m15(hat_lp, ch_env), pulse_g);
                L += h >> 1;
                R += (h * 3) >> 2;
                ch_env -= (ch_env >> 6) + 4;
            }
            if (oh_env > 12) {
                int32_t h = m15(m15(hat_lp, oh_env), pulse_g);
                L += (h * 3) >> 2;
                R += h >> 1;
                oh_env -= (oh_env >> 8) + 2;
            }
        }

        /* ---- ECHO (tempo-synced P_ETIME + warm soft-clip tape saturation) ---- */
        {
            int32_t dry = (L + R) >> 1;
            int32_t er = echo_buf[echo_pos];
            int32_t tr = tape_buf[tape_pos];
            int32_t ew;
            echo_lp += ((er - echo_lp) * 9000) >> 15;
            tape_lp += ((tr - tape_lp) * 6500) >> 15;
            ew = soft_tape(dry + m15(echo_lp, 19000));
            echo_buf[echo_pos] = (int16_t)sat16(ew);
            tape_buf[tape_pos] = (int16_t)sat16(soft_tape((dry >> 1) + m15(tape_lp, 20000)));
            echo_pos++;
            if (echo_pos >= echo_span) echo_pos = 0;
            tape_pos++;
            if (tape_pos >= tape_span) tape_pos = 0;
            L += m15(echo_lp, echo_amt);
            R += m15(tape_lp, echo_amt);
        }

        /* ---- REVERB (input all-pass diffusers + modulated tank + SubSpace shimmer) ---- */
        {
            int32_t rin = ((L + R) >> 1);
            /* Two cascaded input all-pass diffusers (Dattorro plate topology) */
            int32_t a1d = ap1_buf[ap1_p];
            int32_t a1x = rin + m15(a1d, 20480);
            int32_t a1y = a1d - m15(a1x, 20480);
            int32_t a2d, a2x, a2y;
            ap1_buf[ap1_p] = (int16_t)sat16(a1x);
            ap1_p++; if (ap1_p >= AP1_LEN) ap1_p = 0;
            a2d = ap2_buf[ap2_p];
            a2x = a1y + m15(a2d, 19660);
            a2y = a2d - m15(a2x, 19660);
            ap2_buf[ap2_p] = (int16_t)sat16(a2x);
            ap2_p++; if (ap2_p >= AP2_LEN) ap2_p = 0;

            /* Gentle LFO modulation offset (±8 samples) on tank A read */
            {
                int32_t mod_off = sn(rev_lfo_ph) >> 12;
                uint32_t ra_rd = (uint32_t)(((int32_t)ra_p + mod_off + (int32_t)REV_A) % (int32_t)REV_A);
                int32_t da = rev_a[ra_rd], db = rev_b[rb_p], dc = rev_c[rc_p], dd = rev_d[rd_p];
                int32_t shim = 0;
                if (shim_env > 64) {
                    shim_ph += (note_inc(72 + e_par[P_ROOT]) * 3u) >> 1; /* gentle fifth air */
                    shim = m15(sn(shim_ph), shim_env >> 2);
                    if ((i & 15u) == 0u) shim_env -= (shim_env >> 10) + 1;
                }
                rev_lp_l += ((da + dc - rev_lp_l) * 10000) >> 15;
                rev_lp_r += ((db + dd - rev_lp_r) * 10000) >> 15;
                rev_a[ra_p] = (int16_t)sat16(a2y + shim + m15(rev_lp_r, rev_fb));
                rev_b[rb_p] = (int16_t)sat16(a2y - m15(rev_lp_l, rev_fb));
                rev_c[rc_p] = (int16_t)sat16(m15(da, 18000) + m15(dc, rev_fb >> 1));
                rev_d[rd_p] = (int16_t)sat16(m15(db, 18000) + m15(dd, rev_fb >> 1));
                ra_p = (ra_p + 1u) % REV_A;
                rb_p = (rb_p + 1u) % REV_B;
                rc_p = (rc_p + 1u) % REV_C;
                rd_p = (rd_p + 1u) % REV_D;
                L += m15(rev_lp_l + (bells_sum >> 2), rev_amt);
                R += m15(rev_lp_r + (bells_sum >> 2), rev_amt);
            }
        }

        out[i * 2u]      = sat16(L) << 8;
        out[i * 2u + 1u] = sat16(R) << 8;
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
static uint32_t ui_frame = 0;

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
                   ((uint32_t)ui_dirty << 14) | ((uint32_t)show_msg << 15) | (beat << 16));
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
    return 120 + (curve * dy * dy) / 6561;
}

static void draw_main_garden(void)
{
    int32_t y, i, hy = 54;
    int32_t curve = (ui_arc * 16) / 100;
    int32_t vp_x = road_cx(hy, curve);
    int32_t bank_x = ui_bank_q4 / 16;
    int32_t bob_y = (ss_sin8((int32_t)(ui_frame * 11u)) * 2) / 32767;
    int32_t bx = 120 + bank_x;
    int32_t by = 102 + bob_y;
    uint16_t sky_a = e_frozen ? RGB(4, 12, 30) : K_SKY_TOP;
    uint16_t sky_b = e_frozen ? RGB(10, 32, 62) : K_SKY_MID;
    uint16_t sky_c = e_frozen ? RGB(22, 62, 98) : K_SKY_LOW;
    uint16_t grid_c = e_frozen ? K_FROST : K_PAD;
    uint16_t rail_c = e_frozen ? K_ACC : K_BELL;
    uint32_t abs_pool = ((uint32_t)(proj.pool | 1u) << (proj.par[P_ROOT] % 12));
    uint32_t chord_mask = 0;

    abs_pool = (abs_pool | (abs_pool >> 12)) & 0xFFFu;
    for (i = 0; i < (int)ui_chord_n; i++) chord_mask |= (1u << (ui_chord_pcs[i] % 12));

    /* 1. Deep-space twilight sky gradient */
    for (y = 0; y < hy; y++) {
        uint16_t sc = (y < 28)
            ? ss_mix(sky_a, sky_b, (y * 16) / 28)
            : ss_mix(sky_b, sky_c, ((y - 28) * 16) / (hy - 28));
        cv_rect(0, y, 240, 1, sc);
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

    /* 6. Perspective Synthwave Sea (y = 54..135) */
    for (y = hy; y < SS_MAIN_H; y++) {
        uint16_t wc = ss_mix(K_WATER_TOP, K_WATER_BOT, ((y - hy) * 16) / (SS_MAIN_H - hy));
        cv_rect(0, y, 240, 1, wc);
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
    ss_round(126, 16, 104, 104, 8, e_frozen ? K_FROST_T : K_PANEL);
    if (e_frozen) {
        cv_rect(126, 16, 104, 1, K_FROST);
        cv_rect(126, 119, 104, 1, K_FROST);
        cv_rect(126, 16, 1, 104, K_FROST);
        cv_rect(229, 16, 1, 104, K_FROST);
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
    case BTN_EDIT: title = "EDIT";   l1 = "NEXT CHORD"; l2 = "ADVANCE HARMONY NOW"; break;
    case BTN_SEL:  title = "SELECT"; l1 = "CYCLE PAGE"; l2 = "7 VIEWS"; break;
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

static void ui_update_leds(void)
{
    static const uint8_t page_btn[SS_NVIEWS] = {
        BTN_HOME, BTN_ENV, BTN_ARP, BTN_LFO, BTN_SEQ, BTN_FX, BTN_GLO
    };
    int i;
    int all_on = (proj.leds == 1);
    int keys_on = (proj.leds != 0);

    fm1_led_key(BTN_PLAY, all_on && e_playing);
    fm1_led_key(BTN_REC, all_on && e_frozen);
    for (i = 0; i < (int)SS_NVIEWS; i++) {
        fm1_led_key(page_btn[i], all_on && (ui_view == (uint8_t)i));
    }
    for (i = 0; i < 12; i++) {
        int in_pool = (proj.pool & (1u << i)) != 0u;
        fm1_led_key(KEY_LED(i), keys_on && in_pool);
    }
}

static void sync_engine_params(void)
{
    int p;
    for (p = 0; p < P_NPARAMS; p++) e_par[p] = proj.par[p];
    e_pool = proj.pool | 1u;
}

static void app_main(void)
{
    uint32_t prev_keys = 0;
    uint32_t next_draw = 0;
    int i;

    proj_load();
    engine_init();
    ui_voyage_init();
    ui_draw();

    for (;;) {
        uint32_t released = 0;
        uint32_t pressed;
        uint32_t keys, kdown;
        int delta;

        platform_poll();

        pressed = fm1_input_edges(&released);
        keys = fm1_in.notes;
        kdown = keys & ~prev_keys;
        prev_keys = keys;

        /* Track button hold timestamps for help cards (non-SAVE buttons, 0.8s) */
        for (i = 0; i < 14; i++) {
            if (pressed & (1u << i)) ui_btn_down_ms[i] = fm1_ms;
            if (released & (1u << i)) {
                if (ui_help == (uint8_t)(i + 1)) ui_help = 0;
            }
            if (i != BTN_SAVE && (fm1_in.buttons & (1u << i)) && !ui_help &&
                (fm1_ms - ui_btn_down_ms[i]) >= 800u) {
                ui_help = (uint8_t)(i + 1);
            }
        }

        /* Keys: toggle pitch class in scale pool (root stays locked on) */
        if (kdown) {
            for (i = 0; i < 12; i++) {
                if (kdown & (1u << i)) {
                    if (i != 0) proj.pool ^= (uint16_t)(1u << i);
                    proj.pool |= 1u;
                    e_pool = proj.pool;
                    ui_dirty = 1;
                    ui_flash_msg2("SCALE", NOTE_NAME[(proj.par[P_ROOT] + i) % 12]);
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
        if (pressed & (1u << BTN_EDIT)) {
            e_cmd_next = 1;
            ui_flash_msg("NEXT CHORD");
        }
        if (pressed & (1u << BTN_SEL)) {
            ui_view = (uint8_t)((ui_view + 1u) % SS_NVIEWS);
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
        if (delta) ui_view = (uint8_t)((ui_view + delta + SS_NVIEWS) % SS_NVIEWS);

        delta = fm1_enc_take(ENC_ALGORITHM);
        if (delta) {
            int m = (proj.par[P_MODE] + delta + (int)SS_NMODES) % (int)SS_NMODES;
            proj.par[P_MODE] = (int16_t)m;
            proj.pool = MODE_POOL[m];
            sync_engine_params();
            ui_dirty = 1;
            ui_flash_msg2("MODE", MODE_NAME[m]);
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
            }
        }

        /* LEDs (honors proj.leds: 0=OFF, 1=ALL, 2=KEYS) */
        ui_update_leds();

        /* Refresh screen at ~15 FPS (65 ms cadence, atomic band blits) */
        if ((int32_t)(fm1_ms - next_draw) >= 0) {
            next_draw = fm1_ms + 65u;
            ui_voyage_step();
            ui_draw();
        }
    }
}
/* @ENGINE_END */
