/* SPDX-License-Identifier: GPL-3.0-only */
/* TWOOP: two-operator FM, eight voices — SubSpace-class multi-view canvas GUI on SubCore.
 *
 *   KEYS         All 27 keys (F3..G5 + octave shift), 8-voice round-robin polyphony
 *   KNOB 1       operator ratio: 0.25x, 0.5x, 1.0x, 1.5x, 2.0x
 *   KNOB 2       FM depth: 0..100% (0.03 .. 0.25 cycle modulator swing)
 *   KNOB 3       decay / sustain: 3.0 s down to 0.3 s, plus matching sustain floor
 *   KNOB 4       level: 0..100%
 *   SELECT/SEL   cycle views: FM SCOPE / ENVELOPE / KEYS
 *   ALGORITHM    step operator ratio (0.25x .. 2.0x)
 *   PRESETS      cycle 4 instant FM patches (INIT, BELL, BASS, GLASS)
 *   OCT- / OCT+  shift keyboard octave (-2 .. +2)
 *   HOME         4 s smooth fade-out to silence + stop arp/loop
 *   ENV          jump to ENVELOPE / VOICES view
 *   LFO          toggle 5.5 Hz pitch vibrato
 *   FX           toggle stereo chorus
 *   ARP          toggle 16th-note arpeggiator
 *   SEQ          toggle key Hold / Latch
 *   REC          cycle phrase recorder (REC -> LOOP -> OFF, 32-step 2-bar phrase)
 *   PLAY         play / pause arp & phrase loop
 *   EDIT         clear phrase loop (or jump to KEYS view)
 *   GLO          cycle scale snap (CHROMATIC / MAJOR / PENT MIN)
 *   SAVE         save patch & settings to flash
 *
 * Integer-only (no float/double, no 64-bit division, no inline asm, -Os safe).
 * Raw Q15 audio output contract (+/-32767, no << 8). */
#define APP_NAME "TWOOP"
#define CV_MAX (240u * 136u)
#ifndef TWOOP_HOST_TEST
static void app_idle(void) {}
#define LCD_IDLE app_idle
#endif
#include "platform.c"
#include "acid_tables.h"

/* @ENGINE_BEGIN */
#define NP 4u
#define NV 8u
#define NKEYS 27u
#define TW_NVIEWS 3u
#define TW_NPATCHES 4u
#define TW_RECN 32u

enum { TW_V_SCOPE = 0, TW_V_ENV = 1, TW_V_KEYS = 2 };
enum { REC_OFF = 0, REC_ARM = 1, REC_LOOP = 2 };

/* ---- Shared with the audio ISR (one writer each, 32-bit atomic stores) ---- */
static volatile uint32_t P[NP] = {64u, 64u, 64u, 100u};
static volatile int8_t e_oct = 0;               /* -2 .. +2 octave shift */
static volatile uint8_t e_lfo = 0;              /* vibrato LFO toggle */
static volatile uint8_t e_chorus = 0;           /* stereo chorus toggle */
static volatile uint8_t e_arp = 0;              /* arpeggiator toggle */
static volatile uint8_t e_hold = 0;             /* key hold / latch */
static volatile uint8_t e_scale = 0;            /* 0=CHROMATIC, 1=MAJOR, 2=PENT MIN */
static volatile uint8_t e_play = 1;             /* arp/loop transport */
static volatile uint8_t e_rec = REC_OFF;        /* phrase recorder state */
static volatile uint8_t e_rec_clear = 0;
static volatile uint32_t load_peak = 0;

/* Telemetry published from audio ISR -> main loop UI */
static volatile int16_t ui_scope[64];
static volatile uint8_t ui_v_env[NV];
static volatile uint8_t ui_v_active = 0;
static volatile uint8_t ui_peak = 0;
static volatile uint8_t ui_step = 0;

#define EV_HOME 67u
static volatile uint32_t ev_q[32], ev_w = 0, ev_r = 0;
static void ev_post(uint32_t e)
{
    uint32_t w = ev_w;
    if (w - ev_r >= 31u) return;
    ev_q[w & 31u] = e;
    ev_w = w + 1u;
}

static const uint32_t INC_C9[12] = {
    815363807u, 863847862u, 915214929u, 969636441u, 1027294024u, 1088380105u,
    1153098554u, 1221665363u, 1294309365u, 1371273005u, 1452813141u, 1539201906u
};
static uint32_t note_inc(uint32_t note)
{
    if (note > 131u) note = 131u;
    return INC_C9[note % 12u] >> (10u - note / 12u);
}

#define E30 1073741824
#define RT(ms) (380449u / (uint32_t)(ms))

static int32_t m15(int32_t a, int32_t b) { return (int32_t)(((int64_t)a * b) >> 15); }
static int32_t tw_sin_vd[256];
static uint8_t tw_sin_ready = 0;
static void tw_sin_init(void)
{
    uint32_t i;
    for (i = 0; i < 256u; i++) {
        int32_t a = SIN256[i];
        int32_t d = (int32_t)SIN256[(i + 1u) & 255u] - a;
        tw_sin_vd[i] = (int32_t)(((uint32_t)d << 16) | ((uint32_t)a & 0xFFFFu));
    }
    tw_sin_ready = 1;
}
static inline int32_t sn(uint32_t ph)
{
    int32_t vd = tw_sin_vd[ph >> 24];
    int32_t a = (int32_t)(int16_t)(vd & 0xFFFFu);
    int32_t d = vd >> 16;
    return a + ((d * (int32_t)((ph >> 16) & 255u)) >> 8);
}
static int16_t sat16(int32_t x) { return (int16_t)(x > 32767 ? 32767 : x < -32767 ? -32767 : x); }
static int32_t tw_soft(int32_t x)
{
    int32_t neg = x < 0, ax = neg ? -x : x, c;
    if (ax >= 49152) c = 32767;
    else {
        int32_t h = ax >> 1;
        int32_t u2 = (h * h) >> 13;
        int32_t u3 = (u2 * h) >> 14;
        c = ax - ((u3 * 4855) >> 15);
        if (c > 32767) c = 32767;
    }
    return neg ? -c : c;
}

static uint32_t tw_snap_midi(uint32_t k, int32_t oct, uint8_t sc)
{
    static const uint16_t MASK[3] = {0xFFFu, 0xAB5u, 0x4A9u}; /* Chromatic, C Major, A Pent Min */
    int32_t m = 53 + (int32_t)k + oct * 12;
    uint16_t pool = MASK[sc < 3u ? sc : 0u];
    int32_t i;
    for (i = 0; i < 12; i++) {
        int32_t pc = ((m + i) % 12 + 12) % 12;
        if ((pool >> pc) & 1u) { m += i; break; }
    }
    if (m < 12) m = 12;
    if (m > 108) m = 108;
    return (uint32_t)m;
}

typedef struct {
    uint32_t cph, mph, inc, minc, age;
    int32_t e, a;
    uint8_t stage;
} voice_t;

static voice_t V[NV];
static uint32_t v_next = 0;
static uint8_t key_slot[NKEYS];
static uint32_t k_dn = 0;
static uint8_t rec_note[TW_RECN][2];
static uint32_t step_acc = 0, step_cnt = 0;
static uint8_t arp_idx = 0, arp_last_slot = 255u;
#define TW_STEP_LEN 5512u /* ~120 BPM 16th note at 44.1 kHz */

/* Lightweight 1024-sample stereo chorus buffer (2 KB .bss) */
#define CH_N 1024u
#define CH_MASK 1023u
static int16_t ch_buf[CH_N];
static uint32_t ch_w = 0, ch_lfo = 0, lfo_ph = 0;

static int32_t ks[NP] = {64 << 16, 64 << 16, 64 << 16, 100 << 16};
static int32_t kq[NP];

static uint32_t g_ratio_q16 = 65536u;
static int32_t g_dev_q15 = 4608;
static uint32_t g_dec_rt = RT(1678);
static int32_t g_sus_q15 = 20480;
static int32_t g_vol_q15 = 23209;
static int32_t g_gain = 14418;
static int32_t g_vol_gain = 10212;
static uint32_t scope_wr = 0, scope_div = 0;
static int32_t blk_peak = 0;

#define ATK_STEP 74
#define SIL 107374
#define AGE_MAX (4u * 44100u)
#define REL_RT RT(300)
static const uint32_t RAT_Q16[5] = {16384u, 32768u, 65536u, 98304u, 131072u};
static const char *const RAT_NAME[5] = {"0.25X", "0.5X", "1.0X", "1.5X", "2.0X"};
static const uint8_t RAT_KNOB[5] = {0u, 32u, 64u, 96u, 127u};

static volatile uint32_t hm_s = 0;              /* 0 playing, 1 fading, 2 silent */
static uint32_t hm_n = 0;
static int32_t hm_g = 32768;
#define HM_LEN (4u * 44100u)

static void stop_all(void)
{
    uint32_t i;
    k_dn = 0;
    for (i = 0; i < NKEYS; i++) key_slot[i] = 255u;
    for (i = 0; i < NV; i++) V[i].stage = 0;
    arp_last_slot = 255u;
}

static void resume(void)
{
    if (hm_s) {
        stop_all();
        hm_s = 0;
        hm_n = 0;
        hm_g = 32768;
    }
}

static uint32_t trigger_midi(uint32_t midi)
{
    voice_t *v;
    uint32_t slot = v_next++ % NV;
    resume();
    v = &V[slot];
    v->inc = note_inc(midi);
    v->minc = (uint32_t)(((uint64_t)v->inc * g_ratio_q16) >> 16);
    v->cph = 0;
    v->mph = 0;
    v->e = E30;
    v->a = 0;
    v->age = AGE_MAX;
    v->stage = 1;
    return slot;
}

static void key_down(uint32_t k)
{
    uint32_t midi = tw_snap_midi(k, (int32_t)e_oct, e_scale);
    k_dn |= 1u << k;
    if (!e_arp) {
        key_slot[k] = (uint8_t)trigger_midi(midi);
    }
    if (e_rec == REC_ARM) {
        uint32_t s = (step_cnt + ((step_acc * 2u >= TW_STEP_LEN) ? 1u : 0u)) & (TW_RECN - 1u);
        if (rec_note[s][0] == 0u) rec_note[s][0] = (uint8_t)midi;
        else if (rec_note[s][1] == 0u && rec_note[s][0] != (uint8_t)midi) rec_note[s][1] = (uint8_t)midi;
    }
}

static void key_up(uint32_t k)
{
    if (!(k_dn >> k & 1u)) return;
    k_dn &= ~(1u << k);
    if (!e_arp && key_slot[k] != 255u && key_slot[k] < NV) V[key_slot[k]].stage = 4;
}

static void on_tw_step(void)
{
    uint32_t s = step_cnt & (TW_RECN - 1u);
    ui_step = (uint8_t)s;
    if (e_rec == REC_LOOP) {
        uint32_t q;
        for (q = 0; q < 2u; q++) {
            uint8_t m = rec_note[s][q];
            if (m > 0u) {
                uint32_t sl = trigger_midi(m);
                V[sl].stage = 2; /* percussive pluck decay for loop replay */
                V[sl].a = 32768;
            }
        }
    }
    if (e_arp && k_dn) {
        uint32_t cnt = 0, pick = 0, k;
        uint32_t list[NKEYS];
        for (k = 0; k < NKEYS; k++) if ((k_dn >> k) & 1u) list[cnt++] = k;
        if (cnt > 0u) {
            if (arp_last_slot < NV && V[arp_last_slot].stage != 0u) V[arp_last_slot].stage = 4;
            pick = list[arp_idx % cnt];
            arp_idx++;
            arp_last_slot = (uint8_t)trigger_midi(tw_snap_midi(pick, (int32_t)e_oct, e_scale));
        }
    }
    step_cnt++;
}

static void ev_drain(void)
{
    while (ev_r != ev_w) {
        uint32_t e = ev_q[ev_r & 31u];
        ev_r++;
        if (e < NKEYS) key_down(e);
        else if (e >= 32u && e < 32u + NKEYS) key_up(e - 32u);
        else if (e == EV_HOME) {
            if (hm_s == 0u) {
                hm_s = 1u;
                hm_n = 0;
            }
        }
    }
}

static uint32_t ratio_idx_from_kq(int32_t k0)
{
    uint32_t ri = ((uint32_t)(k0 < 0 ? 0 : k0) * 4u) >> 15;
    if (ri > 4u) ri = 4u;
    return ri;
}

static uint32_t ratio_idx_from_knob(uint32_t kv)
{
    uint32_t ri = (kv * 4u + 63u) / 127u;
    if (ri > 4u) ri = 4u;
    return ri;
}

static void app_audio(int32_t *out, uint32_t n)
{
    static uint32_t blk = 0;
    static int32_t vib_q15 = 0;
    uint32_t i, t0 = fm1_ticks();
    if (!tw_sin_ready) tw_sin_init();
    for (i = 0; i < n; i++) {
        int32_t sum, xl, xr, ax;
        uint32_t j;
        voice_t *v;
        if (blk == 0u) {
            uint32_t q, z, act = 0;
            ev_drain();
            if (e_rec_clear) {
                for (q = 0; q < TW_RECN; q++) rec_note[q][0] = rec_note[q][1] = 0;
                e_rec_clear = 0;
            }
            if (e_play && (e_rec != REC_OFF || e_arp)) {
                step_acc += 32u;
                if (step_acc >= TW_STEP_LEN) {
                    step_acc -= TW_STEP_LEN;
                    on_tw_step();
                }
            }
            if (e_lfo) {
                lfo_ph += 535648u * 32u; /* ~5.5 Hz */
                vib_q15 = (sn(lfo_ph) * 45) >> 15; /* +/- ~25 cents */
            } else {
                vib_q15 = 0;
            }
            if (hm_s == 1u) {
                hm_n += 32u;
                if (hm_n >= HM_LEN) {
                    hm_s = 2u;
                    hm_g = 0;
                    stop_all();
                } else {
                    uint32_t u = ((HM_LEN - hm_n) * 190u) >> 10;
                    if (u > 32768u) u = 32768u;
                    hm_g = (int32_t)((u * u) >> 15);
                }
            }
            for (q = 0; q < NP; q++) {
                int32_t tg = (int32_t)(P[q] > 127u ? 127u : P[q]) << 16;
                ks[q] += (tg - ks[q]) >> 4;
                kq[q] = (int32_t)(((int64_t)ks[q] * 258) >> 16);
            }
            g_ratio_q16 = RAT_Q16[ratio_idx_from_kq(kq[0])];
            g_dev_q15 = 1024 + ((kq[1] * 7168) >> 15);
            {
                int32_t dms = 3000 - ((2700 * kq[2]) >> 15);
                if (dms < 200) dms = 200;
                g_dec_rt = RT((uint32_t)dms);
                g_sus_q15 = 8192 + ((kq[2] * 24576) >> 15);
            }
            g_vol_q15 = m15(kq[3], 29491);
            g_gain = (int32_t)(((int64_t)9830 * hm_g) >> 15);
            g_vol_gain = m15(g_gain, g_vol_q15);
            for (z = 0; z < NV; z++) {
                if (V[z].stage) {
                    int32_t ev = m15(V[z].e >> 15, V[z].a);
                    V[z].minc = (uint32_t)(((uint64_t)V[z].inc * g_ratio_q16) >> 16);
                    ui_v_env[z] = (uint8_t)((ev >> 7) > 255 ? 255 : (ev >> 7));
                    act++;
                } else {
                    ui_v_env[z] = 0;
                }
            }
            ui_v_active = (uint8_t)act;
            {
                int32_t pk = blk_peak >> 7;
                if (pk > 255) pk = 255;
                ui_peak = (uint8_t)pk;
                blk_peak = (blk_peak * 3) >> 2;
            }
            blk = 32u;
        }
        blk--;
        if (hm_s == 2u) {
            ui_scope[scope_wr & 63u] = 0;
            scope_wr++;
            continue;
        }
        sum = 0;
        for (j = 0; j < NV; j++) {
            int32_t m, off, s, env;
            uint32_t inc;
            v = &V[j];
            if (v->stage == 0u) continue;
            if (v->stage == 1u) {
                v->a += ATK_STEP;
                if (v->a >= 32768) { v->a = 32768; v->stage = 2u; }
            } else if (v->stage == 2u) {
                v->e -= (int32_t)(((int64_t)v->e * (int64_t)g_dec_rt) >> 24);
                if (v->e <= (g_sus_q15 << 15)) { v->e = g_sus_q15 << 15; v->stage = 3u; }
            } else if (v->stage == 4u) {
                v->e -= (int32_t)(((int64_t)v->e * (int64_t)REL_RT) >> 24);
            }
            if (--v->age == 0u || v->e < SIL) { v->stage = 0u; continue; }
            m = sn(v->mph);
            v->mph += v->minc;
            off = (m * g_dev_q15) >> 15;
            inc = v->inc;
            if (vib_q15) inc = (uint32_t)(((int64_t)inc * (32768 + vib_q15)) >> 15);
            v->cph += inc + ((uint32_t)off << 8);
            s = sn(v->cph);
            env = ((v->e >> 15) * v->a) >> 15;
            sum += (s * env) >> 15;
        }
        xl = sat16(tw_soft(m15(sum, g_vol_gain)));
        xr = xl;
        if (e_chorus) {
            uint32_t d;
            int32_t w;
            ch_lfo += 77800u; /* ~0.8 Hz */
            d = 320u + (uint32_t)((sn(ch_lfo) + 32768) >> 8);
            w = ch_buf[(ch_w - d) & CH_MASK];
            ch_buf[ch_w] = (int16_t)xl;
            ch_w = (ch_w + 1u) & CH_MASK;
            xl = sat16(xl + (w >> 1));
            xr = sat16(xr - (w >> 1));
        }
        ax = xl < 0 ? -xl : xl;
        if (ax > blk_peak) blk_peak = ax;
        if ((++scope_div & 7u) == 0u) {
            ui_scope[scope_wr & 63u] = (int16_t)xl;
            scope_wr++;
        }
        out[2u * i] += xl;
        out[2u * i + 1u] += xr;
    }
    t0 = fm1_ticks() - t0;
    if (t0 > load_peak) load_peak = t0;
}
/* @ENGINE_END */

/* =========================================================================
 * Deep Night-Synth Canvas Palette (anchored on TWOOP turquoise 0x471A)
 * ========================================================================= */
#define K_BG     RGB(8, 10, 26)
#define K_PANEL  RGB(18, 22, 48)
#define K_PANEL2 RGB(28, 34, 68)
#define K_LINE   RGB(44, 52, 92)
#define K_TEXT   RGB(236, 238, 252)
#define K_DIM    RGB(132, 140, 184)
#define K_CAR    RGB(66, 226, 214)   /* TWOOP turquoise (carrier) */
#define K_CAR_T  RGB(18, 66, 72)
#define K_MOD    RGB(245, 118, 200)  /* neon magenta (modulator) */
#define K_MOD_T  RGB(72, 26, 58)
#define K_AMB    RGB(250, 184, 86)   /* warm amber (decay / fade) */
#define K_AMB_T  RGB(76, 50, 22)
#define K_WHITE  RGB(255, 255, 255)

#define TW_HDR_H  28u
#define TW_MAIN_Y 28u
#define TW_MAIN_H 136u
#define TW_KNB_Y  164u
#define TW_KNB_H  76u

typedef struct {
    const char *name;
    uint8_t p[NP];
} tw_patch_t;

static const tw_patch_t PATCHES[TW_NPATCHES] = {
    {"INIT",  {64,  64,  64, 100}},
    {"BELL",  {96,  98,  38, 100}},
    {"BASS",  {32,  82,  85, 112}},
    {"GLASS", {127, 108, 28,  96}},
};

static const char *const VIEW_NAME[TW_NVIEWS] = {"FM SCOPE", "ENVELOPE", "KEYS"};
static const char *const KNOB_LABEL[NP] = {"RATIO", "DEPTH", "DECAY", "LEVEL"};

/* =========================================================================
 * Integer Canvas Graphics & Typography (tw_* prefixed, zero black boxes)
 * ========================================================================= */
static int32_t tw_sin8(int32_t idx) { return SIN256[(uint32_t)idx & 255u]; }
static int32_t tw_cos8(int32_t idx) { return SIN256[((uint32_t)idx + 64u) & 255u]; }

static uint16_t tw_mix(uint16_t c0, uint16_t c1, int32_t t16)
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

static void tw_disc(int32_t cx, int32_t cy, int32_t r, uint16_t c)
{
    int32_t dy, r2 = r * r;
    if (r <= 0) { cv_pset(cx, cy, c); return; }
    for (dy = -r; dy <= r; dy++) {
        int32_t dx = 0;
        while ((dx + 1) * (dx + 1) + dy * dy <= r2) dx++;
        cv_rect(cx - dx, cy + dy, dx * 2 + 1, 1, c);
    }
}

static void tw_ring(int32_t cx, int32_t cy, int32_t r, uint16_t c)
{
    int32_t i;
    for (i = 0; i < 48; i++) {
        int32_t a = (i * 256) / 48;
        int32_t px = cx + (tw_sin8(a) * r) / 32767;
        int32_t py = cy - (tw_cos8(a) * r) / 32767;
        cv_pset(px, py, c);
    }
}

static void tw_round(int32_t x, int32_t y, int32_t w, int32_t h, int32_t r, uint16_t c)
{
    int32_t j;
    if (w <= 0 || h <= 0) return;
    if (r <= 0) { cv_rect(x, y, w, h, c); return; }
    if (r * 2 > w) r = w / 2;
    if (r * 2 > h) r = h / 2;
    cv_rect(x, y + r, w, h - r * 2, c);
    for (j = 0; j < r; j++) {
        int32_t dy = r - j, dx = 0;
        while ((dx + 1) * (dx + 1) + dy * dy <= r * r) dx++;
        cv_rect(x + r - dx, y + j, w - 2 * (r - dx), 1, c);
        cv_rect(x + r - dx, y + h - 1 - j, w - 2 * (r - dx), 1, c);
    }
}

static uint32_t tw_glyph(const felucca_font_t *f, uint32_t ch)
{
    if (ch >= 'a' && ch <= 'z' && f->last < 'a') ch -= 32u;
    if (ch < f->first || ch > f->last || (ch >= 127u && ch < 160u)) ch = '?';
    return ch - f->first;
}

static int32_t tw_cv_text(int32_t x, int32_t y, const felucca_font_t *f, const char *s, uint16_t fg)
{
    uint32_t fr = (fg >> 11) & 31u, fg_g = (fg >> 5) & 63u, fb = fg & 31u;
    for (; *s; s++) {
        uint32_t gi = tw_glyph(f, (uint8_t)*s);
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

static void tw_cv_text_c(int32_t cx, int32_t y, const felucca_font_t *f, const char *s, uint16_t fg)
{
    tw_cv_text(cx - text_w(f, s) / 2, y, f, s, fg);
}

static const uint8_t *tw_micro_glyph(char ch)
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
    if (ch == '_') return G_UND;
    return G_SP;
}

static int32_t tw_micro_w(const char *s)
{
    int32_t n = 0;
    while (s[n]) n++;
    return n > 0 ? (n * 6 - 1) : 0;
}

static void tw_micro_text(int32_t x, int32_t y, const char *s, uint16_t c)
{
    for (; *s; s++, x += 6) {
        const uint8_t *g = tw_micro_glyph(*s);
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

static void tw_micro_text_c(int32_t cx, int32_t y, const char *s, uint16_t c)
{
    tw_micro_text(cx - tw_micro_w(s) / 2, y, s, c);
}

static void tw_arc(int32_t cx, int32_t cy, int32_t r, int32_t frac256,
                   uint16_t track, uint16_t fill, uint16_t thumb)
{
    int32_t i, va;
    if (frac256 < 0) frac256 = 0;
    if (frac256 > 256) frac256 = 256;
    va = 160 + (frac256 * 192) / 256;
    for (i = 0; i <= 48; i++) {
        int32_t a = 160 + i * 4;
        int32_t px = cx + (tw_sin8(a) * r) / 32767;
        int32_t py = cy - (tw_cos8(a) * r) / 32767;
        cv_rect(px - 1, py - 1, 3, 3, (a <= va) ? fill : track);
    }
    {
        int32_t tx = cx + (tw_sin8(va) * r) / 32767;
        int32_t ty = cy - (tw_cos8(va) * r) / 32767;
        tw_disc(tx, ty, 2, thumb);
    }
}

static uint32_t tw_hash(uint32_t h, uint32_t v) { return (h ^ v) * 16777619u; }

static void tw_fmt_u(uint32_t v, char *b)
{
    char t[10];
    int n = 0;
    do { t[n++] = (char)('0' + (v % 10u)); v /= 10u; } while (v && n < 8);
    while (n > 0) *b++ = t[--n];
    *b = 0;
}

static void tw_fmt_pct(uint32_t kv, char *b)
{
    uint32_t p = (kv * 100u + 63u) / 127u;
    tw_fmt_u(p, b);
    while (*b) b++;
    *b++ = '%';
    *b = 0;
}

static void tw_fmt_dec(uint32_t kv, char *b)
{
    uint32_t d10 = 30u - (kv * 27u) / 127u;
    if (d10 < 3u) d10 = 3u;
    *b++ = (char)('0' + d10 / 10u);
    *b++ = '.';
    *b++ = (char)('0' + d10 % 10u);
    *b++ = 's';
    *b = 0;
}

static void tw_fmt_knob(uint32_t k, uint32_t v, char *b)
{
    if (k == 0u) {
        const char *s = RAT_NAME[ratio_idx_from_knob(v)];
        int i = 0;
        while ((b[i] = s[i])) i++;
    } else if (k == 2u) {
        tw_fmt_dec(v, b);
    } else {
        tw_fmt_pct(v, b);
    }
}

/* =========================================================================
 * UI State & 3-Band Atomic Renderer (Header 28 / Main 136 / Knobs 76)
 * ========================================================================= */
static uint8_t ui_view = TW_V_SCOPE;
static uint8_t ui_patch = 0;
static uint8_t ui_kn[NP] = {64u, 64u, 64u, 100u};
static uint32_t ui_keys = 0;
static int8_t ui_touched = -1;
static uint32_t ui_touch_until = 0;
static uint32_t ui_msg_until = 0;
static char ui_msg[20] = "";
static uint32_t ui_sig_hdr = 0;
static uint32_t ui_sig_main = 0;
static uint32_t ui_sig_knb = 0;
static uint32_t ui_frame = 0;

static void tw_flash_msg(const char *s)
{
    int i = 0;
    while (s[i] && i < 19) { ui_msg[i] = s[i]; i++; }
    ui_msg[i] = 0;
    ui_msg_until = fm1_ms + 1300u;
    ui_sig_hdr = 0;
}

static void draw_header(void)
{
    uint32_t ri = ratio_idx_from_knob(ui_kn[0]);
    uint32_t act = ui_v_active;
    uint32_t hms = hm_s;
    int show_msg = (ui_msg[0] && (int32_t)(ui_msg_until - fm1_ms) > 0) ? 1 : 0;
    uint32_t h = tw_hash(2166136261u, ri | (act << 4) | (hms << 8) | ((uint32_t)ui_patch << 12) |
                         ((uint32_t)show_msg << 16) | ((uint32_t)e_rec << 18) | ((uint32_t)e_arp << 20));
    if (show_msg) h = tw_hash(h, (uint32_t)(ui_msg[0] | (ui_msg[1] << 8)) ^ ui_msg_until);
    if (h == ui_sig_hdr) return;
    ui_sig_hdr = h;

    cv_begin(240, TW_HDR_H, K_BG);
    cv_rect(0, (int32_t)TW_HDR_H - 1, 240, 1, hms == 1u ? K_AMB : K_LINE);

    /* Left pill */
    tw_round(6, 4, 62, 19, 6, hms == 1u ? K_AMB : K_CAR);
    tw_cv_text_c(37, 6, &FONT_S, "TWOOP", K_BG);

    /* Center label or toast */
    if (show_msg) {
        tw_cv_text(76, 6, &FONT_S, ui_msg, K_TEXT);
    } else {
        tw_micro_text(76, 11, PATCHES[ui_patch].name, K_TEXT);
        tw_micro_text(114, 11, RAT_NAME[ri], K_MOD);
        if (e_rec) {
            tw_micro_text(154, 11, (e_rec == REC_ARM) ? "REC" : "LOOP", (e_rec == REC_ARM) ? K_MOD : K_CAR);
        } else if (e_arp) {
            tw_micro_text(154, 11, "ARP", K_AMB);
        }
    }

    /* Right voice count + state lamp */
    {
        char vb[6];
        vb[0] = (char)('0' + (act <= NV ? act : NV));
        vb[1] = '/';
        vb[2] = '8';
        vb[3] = 0;
        tw_micro_text(196, 11, vb, act ? K_TEXT : K_DIM);
        tw_disc(226, 13, 4, (hms == 1u) ? K_AMB : (act ? K_CAR : K_LINE));
        if (act && hms == 0u) tw_disc(226, 13, 1, K_WHITE);
    }
    cv_blit(0, 0);
}

static void draw_main_scope(void)
{
    uint32_t ri = ratio_idx_from_knob(ui_kn[0]);
    uint32_t act = ui_v_active;
    uint32_t pk = ui_peak;
    int live = (act > 0u && pk > 2u) ? 1 : 0;
    int32_t i, px = 0, py = 0;
    uint16_t wave_c = (hm_s == 1u) ? K_AMB : (live ? K_CAR : tw_mix(K_CAR, K_TEXT, 4));

    /* Scope housing */
    tw_round(8, 6, 224, 96, 8, K_PANEL);
    /* Subtle scope graticule */
    for (i = 1; i <= 3; i++) {
        cv_rect(14, 18 + i * 19, 212, 1, (i == 2) ? K_LINE : tw_mix(K_PANEL, K_LINE, 6));
    }
    for (i = 1; i <= 5; i++) {
        cv_rect(14 + i * 35, 22, 1, 72, tw_mix(K_PANEL, K_LINE, 5));
    }

    /* Twin interlocking operator circles (M -> C) */
    {
        int32_t glow = live ? ((int32_t)pk * 16) / 255 : 6;
        uint16_t mc = tw_mix(K_MOD_T, K_MOD, (int32_t)((ui_kn[1] * 12u) / 127u) + 4);
        uint16_t cc = tw_mix(K_CAR_T, K_CAR, glow > 16 ? 16 : glow);
        tw_disc(26, 20, 7, mc);
        tw_ring(26, 20, 8, K_MOD);
        cv_rect(34, 20, 7, 1, K_DIM);
        tw_disc(48, 20, 7, cc);
        tw_ring(48, 20, 8, K_CAR);
        tw_micro_text(24, 17, "M", K_BG);
        tw_micro_text(46, 17, "C", K_BG);
    }
    {
        char info[16];
        int p = 0;
        const char *rn = RAT_NAME[ri];
        while (rn[p]) { info[p] = rn[p]; p++; }
        info[p++] = ' ';
        tw_fmt_pct(ui_kn[1], info + p);
        tw_micro_text(224 - tw_micro_w(info), 17, info, live ? K_CAR : K_DIM);
    }

    /* Oscilloscope trace: live captured waveform when playing, FM preview when idle */
    {
        int32_t dev_q15 = 1024 + (int32_t)((ui_kn[1] * 7168u) / 127u);
        uint32_t rat_q16 = RAT_Q16[ri];
        for (i = 0; i < 106; i++) {
            int32_t sy, y;
            if (live) {
                int32_t si = (i * 63) / 105;
                int32_t smp = ui_scope[si];
                sy = (smp * 30) / 18000;
            } else {
                uint32_t cph = (uint32_t)(i * 2) * (4294967295u / 106u) + ui_frame * 26000000u;
                uint32_t mph = (uint32_t)(((uint64_t)cph * rat_q16) >> 16);
                int32_t m = sn(mph);
                int32_t off = (int32_t)(((int64_t)m * dev_q15) >> 15);
                int32_t s = sn(cph + ((uint32_t)off << 8));
                sy = (s * 24) / 32767;
            }
            if (sy > 30) sy = 30;
            if (sy < -30) sy = -30;
            y = 58 - sy;
            if (i > 0) {
                cv_line(14 + (i - 1) * 2, py, 14 + i * 2, y, wave_c);
                cv_line(14 + (i - 1) * 2, py + 1, 14 + i * 2, y + 1, tw_mix(K_PANEL, wave_c, 6));
            }
            px = 14 + i * 2;
            py = y;
        }
        (void)px;
    }

    /* Bottom 8-voice polyphony activity rail */
    tw_round(8, 108, 224, 22, 6, K_PANEL);
    for (i = 0; i < (int32_t)NV; i++) {
        int32_t ox = 22 + i * 27;
        uint8_t ev = ui_v_env[i];
        uint16_t vc = (ev > 140) ? K_WHITE : (ev > 50) ? K_CAR : (ev > 8) ? K_MOD : K_PANEL2;
        tw_round(ox - 8, 113, 18, 12, 4, (ev > 8) ? tw_mix(K_PANEL2, K_CAR, ev / 16) : K_PANEL2);
        tw_disc(ox + 1, 119, (ev > 8) ? 3 : 2, vc);
    }
}

static void draw_main_env(void)
{
    int32_t i, px = 0, py = 0;
    uint32_t dec_x = 46u + ((127u - ui_kn[2]) * 52u) / 127u; /* longer decay = wider slope */
    int32_t sus_y = 86 - (int32_t)(((8192u + (ui_kn[2] * 24576u) / 127u) * 52u) / 32768u);

    /* Left card: live ADSR envelope curve */
    tw_round(8, 8, 134, 120, 8, K_PANEL);
    tw_micro_text(16, 15, "ADSR SHAPE", K_DIM);
    for (i = 1; i <= 3; i++) cv_rect(16, 26 + i * 16, 118, 1, tw_mix(K_PANEL, K_LINE, 5));
    /* Segment vertices: (18,86)->(34,34)->(dec_x,sus_y)->(110,sus_y)->(132,86) */
    for (i = 18; i <= 132; i++) {
        int32_t y;
        if (i <= 34) {
            y = 86 - ((i - 18) * 52) / 16;
        } else if (i <= (int32_t)dec_x) {
            int32_t span = (int32_t)dec_x - 34;
            y = 34 + (span > 0 ? ((sus_y - 34) * (i - 34)) / span : 0);
        } else if (i <= 110) {
            y = sus_y;
        } else {
            y = sus_y + ((86 - sus_y) * (i - 110)) / 22;
        }
        cv_rect(i, y, 1, 86 - y, tw_mix(K_PANEL, K_MOD, 4));
        if (i > 18) cv_line(i - 1, py, i, y, K_MOD);
        px = i;
        py = y;
    }
    (void)px;
    cv_rect(18, 86, 115, 1, K_LINE);
    tw_micro_text(22, 95, "A", K_CAR);
    tw_micro_text(44, 95, "D", K_MOD);
    tw_micro_text(82, 95, "S", K_AMB);
    tw_micro_text(118, 95, "R", K_DIM);
    {
        char db[16];
        tw_fmt_dec(ui_kn[2], db);
        tw_micro_text_c(75, 110, db, K_TEXT);
    }

    /* Right card: 8 per-voice vertical level meters */
    tw_round(148, 8, 84, 120, 8, K_PANEL);
    tw_micro_text_c(190, 15, "VOICES", K_DIM);
    for (i = 0; i < (int32_t)NV; i++) {
        int32_t bx = 156 + i * 9;
        int32_t fh = ((int32_t)ui_v_env[i] * 78) / 255;
        if (fh > 78) fh = 78;
        tw_round(bx, 30, 6, 78, 2, K_PANEL2);
        if (fh >= 2) {
            uint16_t fc = (fh > 54) ? K_CAR : K_MOD;
            tw_round(bx, 108 - fh, 6, fh, 2, fc);
        }
        {
            char num[2];
            num[0] = (char)('1' + i);
            num[1] = 0;
            tw_micro_text(bx + 1, 113, num, ui_v_env[i] > 8 ? K_TEXT : K_DIM);
        }
    }
}

static void draw_main_keys(void)
{
    static const uint8_t WKEYS[16] = {0, 2, 4, 5, 7, 9, 11, 12, 14, 16, 17, 19, 21, 23, 24, 26};
    static const uint8_t BKEYS[11] = {1, 3, 6, 8, 10, 13, 15, 18, 20, 22, 25};
    static const uint8_t BSLOT[11] = {0, 1, 3, 4, 5, 7, 8, 10, 11, 12, 14};
    static const char *const SC_NAME[3] = {"CHROM", "MAJOR", "PENT"};
    int32_t i;

    tw_round(8, 8, 224, 72, 8, K_PANEL);
    tw_micro_text(16, 15, "F3..G5 27 KEYS", K_DIM);
    tw_micro_text(224 - tw_micro_w(SC_NAME[e_scale < 3u ? e_scale : 0u]), 15, SC_NAME[e_scale < 3u ? e_scale : 0u], K_CAR);

    /* 16 white keys */
    for (i = 0; i < 16; i++) {
        int32_t kx = 16 + i * 13;
        int held = (int)((ui_keys >> WKEYS[i]) & 1u);
        tw_round(kx, 26, 11, 46, 2, held ? K_CAR : K_PANEL2);
    }
    /* 11 black keys overlaid */
    for (i = 0; i < 11; i++) {
        int32_t kx = 16 + BSLOT[i] * 13 + 7;
        int held = (int)((ui_keys >> BKEYS[i]) & 1u);
        tw_round(kx, 26, 9, 27, 2, held ? K_MOD : K_BG);
    }

    tw_round(8, 86, 70, 42, 6, K_PANEL);
    tw_micro_text_c(43, 93, "OCTAVE", K_DIM);
    {
        char ob[6];
        if (e_oct > 0) { ob[0] = '+'; ob[1] = (char)('0' + e_oct); ob[2] = 0; }
        else if (e_oct < 0) { ob[0] = '-'; ob[1] = (char)('0' - e_oct); ob[2] = 0; }
        else { ob[0] = '0'; ob[1] = 0; }
        tw_cv_text_c(43, 105, &FONT_S, ob, K_CAR);
    }

    tw_round(85, 86, 70, 42, 6, K_PANEL);
    tw_micro_text_c(120, 93, "MOD / FX", K_DIM);
    tw_micro_text(95, 109, e_lfo ? "LFO" : "lfo", e_lfo ? K_MOD : K_LINE);
    tw_micro_text(123, 109, e_chorus ? "CHOR" : "chor", e_chorus ? K_CAR : K_LINE);

    tw_round(162, 86, 70, 42, 6, K_PANEL);
    tw_micro_text_c(197, 93, e_rec == REC_ARM ? "REC" : (e_rec == REC_LOOP ? "LOOP" : "ARP/HLD"),
                    e_rec ? (e_rec == REC_ARM ? K_MOD : K_CAR) : K_DIM);
    tw_micro_text_c(197, 109, e_arp ? (e_hold ? "ARP+H" : "ARP") : (e_hold ? "HOLD" : PATCHES[ui_patch].name),
                    (e_arp || e_hold) ? K_AMB : K_MOD);
}

static void draw_main(void)
{
    if (ui_view == TW_V_KEYS) {
        uint32_t h = tw_hash(2166136261u, ui_keys ^ ((uint32_t)ui_patch << 27));
        h = tw_hash(h, (uint32_t)(e_oct + 2) | ((uint32_t)e_lfo << 4) | ((uint32_t)e_chorus << 5) |
                       ((uint32_t)e_arp << 6) | ((uint32_t)e_hold << 7) | ((uint32_t)e_scale << 8) | ((uint32_t)e_rec << 10));
        if (h == ui_sig_main) return;
        ui_sig_main = h;
    } else {
        ui_sig_main = 0;
    }

    cv_begin(240, TW_MAIN_H, K_BG);
    switch (ui_view) {
    case TW_V_SCOPE: draw_main_scope(); break;
    case TW_V_ENV:   draw_main_env();   break;
    case TW_V_KEYS:  draw_main_keys();  break;
    default:         draw_main_scope(); break;
    }
    cv_blit(0, TW_MAIN_Y);
}

static void draw_knobs(void)
{
    int i, hot_i = (ui_touched >= 0 && (int32_t)(ui_touch_until - fm1_ms) > 0) ? ui_touched : -1;
    uint32_t h = tw_hash(2166136261u, (uint32_t)ui_view | ((uint32_t)(hot_i + 1) << 8) | (hm_s << 16));
    for (i = 0; i < (int)NP; i++) h = tw_hash(h, ui_kn[i]);
    if (h == ui_sig_knb) return;
    ui_sig_knb = h;

    cv_begin(240, TW_KNB_H, K_BG);
    {
        int32_t dots_x = 216;
        const char *vn = VIEW_NAME[ui_view];
        int32_t title_x = dots_x - 6 - tw_micro_w(vn);
        cv_rect(6, 6, title_x - 10, 1, K_LINE);
        tw_micro_text(title_x, 3, vn, K_CAR);
        for (i = 0; i < (int)TW_NVIEWS; i++) {
            tw_disc(dots_x + i * 7 + 2, 6, 2, (i == (int)ui_view) ? K_CAR : K_LINE);
        }
    }

    for (i = 0; i < (int)NP; i++) {
        int32_t x = i * 60, cx = x + 30;
        int hot = (hot_i == i);
        int32_t frac = (int32_t)((ui_kn[i] * 256u) / 127u);
        uint16_t fill_c = hot ? K_MOD : (i == 1 ? K_MOD : (i == 2 ? K_AMB : K_CAR));
        char vb[16];

        if (i > 0) cv_rect(x, 16, 1, 54, K_LINE);
        if (hot) {
            tw_round(x + 3, 13, 54, 60, 6, K_PANEL2);
            cv_rect(x + 6, 13, 48, 2, fill_c);
        }
        tw_micro_text_c(cx, 17, KNOB_LABEL[i], hot ? K_TEXT : K_DIM);
        tw_arc(cx, 40, 12, frac, K_LINE, fill_c, K_WHITE);
        tw_fmt_knob((uint32_t)i, ui_kn[i], vb);
        tw_cv_text_c(cx, 56, &FONT_S, vb, hot ? fill_c : K_TEXT);
    }
    cv_blit(0, TW_KNB_Y);
}

static void ui_draw(void)
{
    draw_header();
    draw_main();
    draw_knobs();
}

static int32_t turn(uint32_t *t, int32_t e)
{
    int32_t step = (fm1_ms - *t < 90u || e > 1 || e < -1) ? 10 : 4;
    *t = fm1_ms;
    return step * e;
}

static void app_load_patch(uint32_t idx)
{
    uint32_t k;
    ui_patch = (uint8_t)(idx % TW_NPATCHES);
    for (k = 0; k < NP; k++) {
        ui_kn[k] = PATCHES[ui_patch].p[k];
        P[k] = ui_kn[k];
    }
    tw_flash_msg(PATCHES[ui_patch].name);
}

#define TW_SAVE_MAGIC 0x54574F36u
typedef struct {
    uint32_t magic;
    uint8_t kn[NP];
    uint8_t patch, scale, lfo, chorus;
    int8_t oct;
    uint8_t pad[3];
} tw_save_t;

static void tw_save_state(void)
{
    tw_save_t s;
    uint32_t k;
    s.magic = TW_SAVE_MAGIC;
    for (k = 0; k < NP; k++) s.kn[k] = ui_kn[k];
    s.patch = ui_patch;
    s.scale = e_scale;
    s.lfo = e_lfo;
    s.chorus = e_chorus;
    s.oct = e_oct;
    s.pad[0] = s.pad[1] = s.pad[2] = 0;
    (void)settings_save(&s, (uint32_t)sizeof s);
}

static void tw_load_state(void)
{
    tw_save_t s;
    uint32_t k;
    if (settings_load(&s, (uint32_t)sizeof s) == 0 && s.magic == TW_SAVE_MAGIC) {
        for (k = 0; k < NP; k++) {
            ui_kn[k] = s.kn[k] > 127u ? 127u : s.kn[k];
            P[k] = ui_kn[k];
        }
        ui_patch = s.patch % TW_NPATCHES;
        e_scale = s.scale % 3u;
        e_lfo = s.lfo ? 1u : 0u;
        e_chorus = s.chorus ? 1u : 0u;
        e_oct = (s.oct < -2) ? -2 : (s.oct > 2) ? 2 : s.oct;
    }
}

static void ui_update_leds(uint32_t keys)
{
    static uint32_t ui_sig_leds = 0xFFFFFFFFu;
    uint32_t k;
    uint32_t rec_lit = (e_rec == REC_LOOP) || (e_rec == REC_ARM && ((fm1_ms >> 8) & 1u));
    uint32_t h = (keys & 0x07FFFFFFu) ^ ((uint32_t)ui_view << 27) ^ ((uint32_t)e_lfo << 29) ^
                 ((uint32_t)e_chorus << 30) ^ ((uint32_t)e_arp << 31);
    uint32_t h2 = (uint32_t)e_hold | ((uint32_t)e_play << 1) | ((uint32_t)rec_lit << 2) |
                  ((uint32_t)e_scale << 3) | ((uint32_t)(e_oct + 2) << 5);
    h = tw_hash(h, h2);
    if (h == ui_sig_leds) return;
    ui_sig_leds = h;

    for (k = 0; k < NKEYS; k++) fm1_led_key(KEY_LED(k), (int)((keys >> k) & 1u));
    fm1_led_key(BTN_SEL, ui_view == TW_V_ENV);
    fm1_led_key(BTN_HOME, ui_view == TW_V_SCOPE);
    fm1_led_key(BTN_ENV, ui_view == TW_V_ENV);
    fm1_led_key(BTN_LFO, e_lfo);
    fm1_led_key(BTN_FX, e_chorus);
    fm1_led_key(BTN_ARP, e_arp);
    fm1_led_key(BTN_SEQ, e_hold);
    fm1_led_key(BTN_PLAY, e_play && (e_rec != REC_OFF || e_arp));
    fm1_led_key(BTN_REC, (int)rec_lit);
    fm1_led_key(BTN_GLO, e_scale != 0u);
    fm1_led_key(BTN_OCT_DOWN, e_oct < 0);
    fm1_led_key(BTN_OCT_UP, e_oct > 0);
}

#if !defined(DINGHY_HOST) && !defined(TWOOP_HOST_TEST)
static void tw_main_pace(uint32_t us)
{
    uint32_t start = fm1_ticks();
    uint32_t span = us * FM1_TICKS_PER_US;
    while ((uint32_t)(fm1_ticks() - start) < span)
        ;
}
#else
static void tw_main_pace(uint32_t us) { (void)us; }
#endif

static void app_main(void)
{
    uint32_t prev = 0, held_latched = 0, kt[NP], k, next_draw = 0;
    int32_t e;

    for (k = 0; k < NKEYS; k++) key_slot[k] = 255u;
    for (k = 0; k < NP; k++) {
        ui_kn[k] = (uint8_t)P[k];
        kt[k] = fm1_ms;
    }
    tw_load_state();
    ui_draw();

    for (;;) {
        uint32_t raw_keys, keys, down, up, b, rel;
        int busy_pass;
        platform_poll();

        raw_keys = fm1_in.notes & 0x07FFFFFFu;
        down = (raw_keys & ~prev) | fm1_input_note_edges();
        if (e_hold) {
            if (down) held_latched ^= down;
            keys = held_latched | raw_keys;
        } else {
            held_latched = 0;
            keys = raw_keys;
        }
        up = ui_keys & ~keys;
        prev = raw_keys;
        ui_keys = keys;
        for (k = 0; k < NKEYS; k++) {
            if (down >> k & 1u) ev_post(k);
            if (up >> k & 1u) ev_post(32u + k);
        }

        b = fm1_input_edges(&rel);
        busy_pass = (b || rel || down || up);

        if (b & (1u << BTN_HOME)) {
            e_arp = 0;
            e_hold = 0;
            held_latched = 0;
            if (e_rec == REC_LOOP) e_rec = REC_OFF;
            ev_post(EV_HOME);
            ui_view = TW_V_SCOPE;
            ui_sig_main = 0;
            tw_flash_msg("FADING OUT");
        }
        if (b & (1u << BTN_SEL)) {
            ui_view = (uint8_t)((ui_view + 1u) % TW_NVIEWS);
            ui_sig_main = 0;
            ui_sig_knb = 0;
        }
        if (b & (1u << BTN_ENV)) {
            ui_view = TW_V_ENV;
            ui_sig_main = 0;
            ui_sig_knb = 0;
        }
        if (b & (1u << BTN_LFO)) {
            e_lfo ^= 1u;
            ui_sig_main = 0;
            tw_flash_msg(e_lfo ? "LFO ON" : "LFO OFF");
        }
        if (b & (1u << BTN_FX)) {
            e_chorus ^= 1u;
            ui_sig_main = 0;
            tw_flash_msg(e_chorus ? "CHORUS ON" : "CHORUS OFF");
        }
        if (b & (1u << BTN_ARP)) {
            e_arp ^= 1u;
            if (e_arp && !e_play) e_play = 1u;
            ui_sig_main = 0;
            tw_flash_msg(e_arp ? "ARP ON" : "ARP OFF");
        }
        if (b & (1u << BTN_SEQ)) {
            e_hold ^= 1u;
            if (!e_hold) {
                for (k = 0; k < NKEYS; k++) if ((held_latched >> k & 1u) && !(raw_keys >> k & 1u)) ev_post(32u + k);
                held_latched = 0;
            } else {
                held_latched = raw_keys;
            }
            ui_sig_main = 0;
            tw_flash_msg(e_hold ? "HOLD ON" : "HOLD OFF");
        }
        if (b & (1u << BTN_PLAY)) {
            e_play ^= 1u;
            tw_flash_msg(e_play ? "PLAY" : "PAUSE");
        }
        if (b & (1u << BTN_REC)) {
            if (e_rec == REC_OFF) {
                e_rec_clear = 1u;
                e_rec = REC_ARM;
                e_play = 1u;
                tw_flash_msg("REC");
            } else if (e_rec == REC_ARM) {
                e_rec = REC_LOOP;
                tw_flash_msg("LOOP");
            } else {
                e_rec = REC_OFF;
                e_rec_clear = 1u;
                tw_flash_msg("LOOP OFF");
            }
            ui_sig_main = 0;
        }
        if (b & (1u << BTN_EDIT)) {
            if (e_rec != REC_OFF) {
                e_rec = REC_OFF;
                e_rec_clear = 1u;
                tw_flash_msg("CLR LOOP");
            } else {
                ui_view = TW_V_KEYS;
                ui_sig_knb = 0;
            }
            ui_sig_main = 0;
        }
        if (b & (1u << BTN_GLO)) {
            static const char *const SN[3] = {"CHROMATIC", "C MAJOR", "PENT MIN"};
            e_scale = (uint8_t)((e_scale + 1u) % 3u);
            ui_sig_main = 0;
            tw_flash_msg(SN[e_scale]);
        }
        if (b & (1u << BTN_SAVE)) {
            tw_save_state();
            tw_flash_msg("SAVED");
        }
        if (b & (1u << BTN_OCT_DOWN)) {
            if (e_oct > -2) e_oct = (int8_t)(e_oct - 1);
            ui_sig_main = 0;
            tw_flash_msg(e_oct == -2 ? "OCT -2" : e_oct == -1 ? "OCT -1" : e_oct == 0 ? "OCT 0" : "OCT +1");
        }
        if (b & (1u << BTN_OCT_UP)) {
            if (e_oct < 2) e_oct = (int8_t)(e_oct + 1);
            ui_sig_main = 0;
            tw_flash_msg(e_oct == 2 ? "OCT +2" : e_oct == 1 ? "OCT +1" : e_oct == 0 ? "OCT 0" : "OCT -1");
        }

        /* Drain all 7 encoders */
        e = fm1_enc_take(ENC_SELECT);
        if (e) {
            int32_t nv = ((int32_t)ui_view + e) % (int32_t)TW_NVIEWS;
            if (nv < 0) nv += (int32_t)TW_NVIEWS;
            ui_view = (uint8_t)nv;
            ui_sig_main = 0;
            ui_sig_knb = 0;
            busy_pass = 1;
        }

        e = fm1_enc_take(ENC_ALGORITHM);
        if (e) {
            int32_t ri = (int32_t)ratio_idx_from_knob(ui_kn[0]) + (e > 0 ? 1 : -1);
            if (ri < 0) ri = 0;
            if (ri > 4) ri = 4;
            ui_kn[0] = RAT_KNOB[ri];
            P[0] = ui_kn[0];
            ui_touched = 0;
            ui_touch_until = fm1_ms + 1100u;
            tw_flash_msg(RAT_NAME[ri]);
            busy_pass = 1;
        }

        e = fm1_enc_take(ENC_PRESETS);
        if (e) {
            int32_t pi = ((int32_t)ui_patch + e) % (int32_t)TW_NPATCHES;
            if (pi < 0) pi += (int32_t)TW_NPATCHES;
            app_load_patch((uint32_t)pi);
            busy_pass = 1;
        }

        for (k = 0; k < NP; k++) {
            if ((e = fm1_enc_take(ENC_KNOB1 + (int)k)) != 0) {
                int32_t x = (int32_t)ui_kn[k] + turn(&kt[k], e);
                ui_kn[k] = (uint8_t)(x < 0 ? 0 : x > 127 ? 127 : x);
                P[k] = ui_kn[k];
                ui_touched = (int8_t)k;
                ui_touch_until = fm1_ms + 1100u;
                busy_pass = 1;
            }
        }

        ui_update_leds(keys);

        if ((int32_t)(fm1_ms - next_draw) >= 0) {
            next_draw = fm1_ms + 100u;
            ui_frame++;
            ui_draw();
            busy_pass = 1;
        }
        if (!busy_pass) tw_main_pace(3000u);
    }
}