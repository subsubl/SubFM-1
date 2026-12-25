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
 *   ARP             Next chord now (or view Bells page on short tap)
 *   OCT- / OCT+     Bell octave (-2 .. +2)
 *   HOME/ENV/ARP/LFO/SEQ/FX/GLO   Pages: Garden/Pad/Bells/Bass/Pulse/Space/Setup
 *   KNOB 1..4       Active page's four parameters
 *   SELECT          Cycle pages
 *   ALGORITHM       Cycle mode (loads scale pool)
 *   PRESETS         Cycle piece (8 pieces)
 *   SAVE            Save session; hold 1.5s to reset piece to its recipe
 */
#define APP_NAME "SUBSPACE"
static void app_idle(void) {}
#define LCD_IDLE app_idle
#include "platform.c"
#include "acid_tables.h"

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
    {"TEMPO", "EVOLV", "MOTN",  "DRIFT"},
    {"LEVEL", "SWELL", "BRITE", "TONE"},
    {"LEVEL", "DENS",  "TONE",  "OCT"},
    {"LEVEL", "OCT",   "GLIDE", "FIFTH"},
    {"LEVEL", "HITS",  "SWING", "HATS"},
    {"ECHO",  "TIME",  "VERB",  "SIZE"},
    {"ROOT",  "TUNE",  "MIDI",  "LEDS"},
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
static volatile uint8_t ui_loop_pos[SS_NLOOP];
static volatile uint8_t ui_loop_glow[SS_NLOOP];
static volatile uint8_t ui_drum_pos[SS_NDRUM];
static volatile uint32_t ui_drum_pat[SS_NDRUM];
static volatile uint8_t ui_drum_glow[SS_NDRUM];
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

static int16_t ap1_buf[AP1_LEN], ap2_buf[AP2_LEN];
static uint32_t ap1_p = 0, ap2_p = 0;
static uint32_t rev_lfo_ph = 0;

static int16_t echo_buf[ECHO_LEN];
static uint32_t echo_pos = 0;
static int32_t echo_lp = 0;

static int16_t tape_buf[LOOP_LEN_S];
static uint32_t tape_pos = 0;
static int32_t tape_lp = 0;

static int16_t rev_a[REV_A], rev_b[REV_B], rev_c[REV_C], rev_d[REV_D];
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
        if (ss_irand(100) < e_par[P_FIFTH] && chord_n >= 3) pc = (pc + 7) % 12;
        bass_target_inc = note_inc(boct + pc);
        if (!bass_inc) bass_inc = bass_target_inc;
    }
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
                if (d == 0) { kick_env = 28000; kick_inc = note_inc(38); }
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
            chord_apply(1);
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
        }

        /* ---- BASS (sine + sub, gliding) ---- */
        if (e_playing && bass_g > 0) {
            int32_t bs;
            if (bass_inc < bass_target_inc) bass_inc += ((bass_target_inc - bass_inc) >> glide_shift) + 1u;
            else if (bass_inc > bass_target_inc) bass_inc -= ((bass_inc - bass_target_inc) >> glide_shift) + 1u;
            bass_ph += bass_inc;
            bass_sub_ph += bass_inc >> 1;
            bass_env += (22000 - bass_env) >> 10;
            bs = (sn(bass_ph) + (sn(bass_sub_ph) >> 1)) >> 1;
            bass_lp += ((bs - bass_lp) * 4096) >> 15;
            bs = m15(m15(bass_lp, bass_env), bass_g);
            L += bs;
            R += bs;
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
 * UI Formatting & Rendering (Deep-Space Restyle — 240x240 RGB565)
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

static void fmt_param(int p, int v, char *b)
{
    if (p == K_LEDS) {
        const char *s = (v == 0) ? "OFF" : (v == 1) ? "ALL" : "KEYS";
        int i = 0; while ((b[i] = s[i])) i++;
    } else if (p == P_ROOT) {
        const char *s = NOTE_NAME[((v % 12) + 12) % 12];
        int i = 0; while ((b[i] = s[i])) i++;
    } else if (p == P_MODE) {
        const char *s = MODE_NAME[(v >= 0 && v < (int)SS_NMODES) ? v : 0];
        int i = 0; while ((b[i] = s[i])) i++;
    } else if (p == P_ETIME) {
        const char *s = ETIME_NAME[(v >= 0 && v < 6) ? v : 3];
        int i = 0; while ((b[i] = s[i])) i++;
    } else if (p == P_PADTONE) {
        const char *s = v ? "VOX" : "RHOD";
        int i = 0; while ((b[i] = s[i])) i++;
    } else if (p == P_MIDI) {
        const char *s = v ? "ON" : "OFF";
        int i = 0; while ((b[i] = s[i])) i++;
    } else {
        ss_fmt_int(v, b);
    }
}

static uint8_t ui_view = V_GARDEN;
static int8_t ui_touched = -1;
static uint32_t ui_touch_until = 0;
static uint32_t ui_save_down_ms = 0;
static uint8_t ui_reset_done = 0;
static uint32_t ui_msg_until = 0;
static char ui_msg[24] = "";
static uint8_t ui_inited = 0;
static uint32_t ui_sig_hdr = 0xFFFFFFFFu;
static uint32_t ui_sig_mid = 0xFFFFFFFFu;
static uint32_t ui_sig_knobs = 0xFFFFFFFFu;

static void ui_flash_msg(const char *s)
{
    int i = 0;
    while (s[i] && i < 23) { ui_msg[i] = s[i]; i++; }
    ui_msg[i] = 0;
    ui_msg_until = fm1_ms + 1400u;
    ui_sig_mid = 0xFFFFFFFFu;
}

static uint32_t ui_hash_knobs(void)
{
    uint32_t h = 2166136261u;
    int i;
    int active = (ui_touched >= 0 && (int32_t)(ui_touch_until - fm1_ms) > 0) ? ui_touched : -1;
    h = (h ^ (uint32_t)ui_view) * 16777619u;
    h = (h ^ (uint32_t)(active + 1)) * 16777619u;
    for (i = 0; i < 4; i++) {
        int p = VIEW_KNOB[ui_view][i];
        int val = (p == K_LEDS) ? proj.leds : proj.par[p];
        h = (h ^ (uint32_t)(val + 128)) * 16777619u;
    }
    return h;
}

static void ui_draw(void)
{
    char buf[32];
    int pcs[SS_NPAD];
    int i, l, d;
    uint16_t acc = e_frozen ? K_FROST : K_ACC;
    uint8_t show_msg = (ui_msg[0] && (int32_t)(ui_msg_until - fm1_ms) > 0) ? 1u : 0u;
    uint32_t sig_hdr, sig_mid, sig_knobs;

    if (!ui_inited) {
        /* Paint the deep-space backdrop once at boot (avoids 115 KB SPI1 clears) */
        lcd_fill(0, 0, 240, 240, K_BG);
        lcd_fill(6, 40, 228, 118, K_PANEL);
        lcd_fill(6, 40, 228, 1, K_LINE);
        lcd_fill(6, 157, 228, 1, K_LINE);
        ui_inited = 1;
        ui_sig_hdr = 0xFFFFFFFFu;
        ui_sig_mid = 0xFFFFFFFFu;
        ui_sig_knobs = 0xFFFFFFFFu;
    }

    sig_hdr = ((uint32_t)proj.piece << 16)
            | ((uint32_t)ui_chord_pcs[0] << 8)
            | ((uint32_t)ui_chord_n << 4)
            | ((uint32_t)e_frozen << 1)
            | (uint32_t)e_playing;
    if (sig_hdr != ui_sig_hdr) {
        ui_sig_hdr = sig_hdr;
        lcd_fill(0, 0, 240, 32, K_PANEL);
        lcd_fill(0, 32, 240, 2, acc);
        draw_text_box(6, 8, 128, &FONT_S, PIECES[proj.piece].name, K_TEXT, 0);
        for (i = 0; i < (int)ui_chord_n; i++) pcs[i] = ui_chord_pcs[i];
        ss_chord_name(pcs, ui_chord_n, buf);
        draw_text_box(134, 8, 52, &FONT_S, buf, K_PAD, 1);
        draw_text_box(188, 8, 46, &FONT_S, e_frozen ? "ICE" : (e_playing ? "RUN" : "RST"), e_frozen ? K_FROST : K_PULSE, 2);
    }

    /* Constellation card telemetry (bounded sub-rect updates, no full clear) */
    for (i = 0; i < (int)SS_NPAD; i++) {
        int bx = 14 + i * 16;
        int h = 6 + ((ui_pad_amp[i] * 38) >> 8);
        lcd_fill(bx, 50, 10, 44, K_PAD_T);
        lcd_fill(bx, 94 - h, 10, h, K_PAD);
    }

    for (l = 0; l < (int)SS_NLOOP; l++) {
        int ly = 50 + l * 12;
        int len = LOOP_LEN[l];
        int step_w = 136 / len;
        if (step_w < 3) step_w = 3;
        lcd_fill(86, ly, 136, 7, K_BELL_T);
        for (i = 0; i < len; i++) {
            int sx = 86 + i * step_w;
            if (i == (int)ui_loop_pos[l]) lcd_fill(sx, ly, step_w - 1, 7, K_BELL);
            else if (loop_note[l][i] >= 0) lcd_fill(sx, ly + 2, step_w - 1, 3, K_TEXT);
        }
    }

    for (d = 0; d < (int)SS_NDRUM; d++) {
        int dy = 108 + d * 11;
        int n = DRUM_N[d];
        int sw = 212 / n;
        for (i = 0; i < n; i++) {
            uint16_t c = (ui_drum_pat[d] & (1u << i)) ? K_PULSE : K_PULSE_T;
            if (i == (int)ui_drum_pos[d]) c = K_TEXT;
            lcd_fill(14 + i * sw, dy, sw - 2, 6, c);
        }
    }

    {
        int aw = 106 + ui_arc;
        if (aw < 8) aw = 8;
        if (aw > 212) aw = 212;
        lcd_fill(14, 145, 212, 5, K_BASS_T);
        lcd_fill(14, 145, aw, 5, K_BASS);
    }

    sig_mid = ((uint32_t)ui_view << 16)
            | ((uint32_t)proj.par[P_MODE] << 8)
            | ((uint32_t)e_frozen << 1)
            | (uint32_t)show_msg;
    if (sig_mid != ui_sig_mid) {
        ui_sig_mid = sig_mid;
        lcd_fill(0, 160, 240, 22, K_BG);
        if (show_msg) {
            draw_text_box(8, 163, 224, &FONT_S, ui_msg, K_ACC, 1);
        } else {
            draw_text_box(8, 163, 100, &FONT_S, VIEW_NAME[ui_view], acc, 0);
            draw_text_box(112, 163, 120, &FONT_S, MODE_NAME[proj.par[P_MODE]], K_DIM, 2);
        }
    }

    sig_knobs = ui_hash_knobs();
    if (sig_knobs != ui_sig_knobs) {
        ui_sig_knobs = sig_knobs;
        for (i = 0; i < 4; i++) {
            int kx = 6 + i * 57;
            int p = VIEW_KNOB[ui_view][i];
            int val = (p == K_LEDS) ? proj.leds : proj.par[p];
            uint16_t border = (ui_touched == i && (int32_t)(ui_touch_until - fm1_ms) > 0) ? K_ACC : K_LINE;
            lcd_fill(kx, 184, 54, 48, K_PANEL2);
            lcd_fill(kx, 184, 54, 2, border);
            draw_text_box(kx + 2, 189, 50, &FONT_S, KNOB_LABEL[ui_view][i], K_DIM, 1);
            fmt_param(p, val, buf);
            draw_text_box(kx + 2, 209, 50, &FONT_S, buf, K_TEXT, 1);
        }
    }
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
        if (page_btn[i] == BTN_ARP) continue;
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

        /* Keys: toggle pitch class in scale pool (root stays locked on) */
        if (kdown) {
            for (i = 0; i < 12; i++) {
                if (kdown & (1u << i)) {
                    if (i != 0) proj.pool ^= (uint16_t)(1u << i);
                    proj.pool |= 1u;
                    e_pool = proj.pool;
                    ui_flash_msg("SCALE UPDATED");
                }
            }
        }

        /* Transport & function buttons */
        if (pressed & (1u << BTN_PLAY)) {
            e_playing ^= 1u;
            ui_flash_msg(e_playing ? "GROWING" : "RESTING");
        }
        if (pressed & (1u << BTN_REC)) {
            e_frozen ^= 1u;
            ui_flash_msg(e_frozen ? "FROZEN" : "UNFROZEN");
        }
        if (pressed & (1u << BTN_ARP)) {
            ui_view = V_BELLS;
            e_cmd_next = 1;
        }
        if (pressed & (1u << BTN_HOME)) ui_view = V_GARDEN;
        if (pressed & (1u << BTN_ENV))  ui_view = V_PAD;
        if (pressed & (1u << BTN_LFO))  ui_view = V_BASS;
        if (pressed & (1u << BTN_SEQ))  ui_view = V_PULSE;
        if (pressed & (1u << BTN_FX))   ui_view = V_SPACE;
        if (pressed & (1u << BTN_GLO))  ui_view = V_SETUP;

        if (pressed & (1u << BTN_OCT_DOWN)) {
            if (proj.par[P_BOCT] > -2) proj.par[P_BOCT]--;
            e_par[P_BOCT] = proj.par[P_BOCT];
        }
        if (pressed & (1u << BTN_OCT_UP)) {
            if (proj.par[P_BOCT] < 2) proj.par[P_BOCT]++;
            e_par[P_BOCT] = proj.par[P_BOCT];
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
            ui_flash_msg("PIECE RESET");
        }
        if ((released & (1u << BTN_SAVE)) && !ui_reset_done) {
            proj_save();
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
            ui_flash_msg(MODE_NAME[m]);
        }

        delta = fm1_enc_take(ENC_PRESETS);
        if (delta) {
            proj_keep();
            proj.piece = (uint8_t)((proj.piece + delta + (int)SS_NPIECES) % (int)SS_NPIECES);
            proj_take(&proj.slot[proj.piece]);
            sync_engine_params();
            e_cmd_regrow = 1;
            ui_flash_msg(PIECES[proj.piece].name);
        }

        /* KNOB 1..4: active page parameters */
        for (i = 0; i < 4; i++) {
            delta = fm1_enc_take(ENC_KNOB1 + i);
            if (delta) {
                int p = VIEW_KNOB[ui_view][i];
                if (p == K_LEDS) {
                    int nl = ((int)proj.leds + delta) % 3;
                    if (nl < 0) nl += 3;
                    proj.leds = (uint8_t)nl;
                } else {
                    int nv = (int)proj.par[p] + delta * ((PARAMS[p].hi - PARAMS[p].lo) >= 50 ? 2 : 1);
                    if (nv < PARAMS[p].lo) nv = PARAMS[p].lo;
                    if (nv > PARAMS[p].hi) nv = PARAMS[p].hi;
                    proj.par[p] = (int16_t)nv;
                    e_par[p] = (int16_t)nv;
                }
                ui_touched = (int8_t)i;
                ui_touch_until = fm1_ms + 900u;
            }
        }

        /* LEDs (honors proj.leds: 0=OFF, 1=ALL, 2=KEYS) */
        ui_update_leds();

        /* Refresh screen at ~20 Hz */
        if ((int32_t)(fm1_ms - next_draw) >= 0) {
            next_draw = fm1_ms + 50u;
            ui_draw();
        }
    }
}
/* @ENGINE_END */
