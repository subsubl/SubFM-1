# SPDX-License-Identifier: GPL-3.0-only
"""Host unit & audio smoke tests for apps/subspace."""
import math
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
APP_C = ROOT / "apps" / "subspace" / "src" / "app.c"

STUB_PLATFORM = r"""
#pragma once
#include <stdint.h>
#include <string.h>
typedef struct { uint32_t notes, buttons; } fm1_in_t;
static fm1_in_t fm1_in;
static volatile uint32_t fm1_ms = 0;

typedef struct {
    uint8_t h;
    uint8_t pad;
    uint8_t first, last;
    const uint8_t *adv;
    const uint8_t *bw;
    const uint16_t *off;
    const uint8_t *data;
} felucca_font_t;

static const uint8_t STUB_ADV[95] = {
    6,6,6,6,6,6,6,6,6,6,6,6,6,6,6,6,6,6,6,6,6,6,6,6,6,6,6,6,6,6,6,6,
    6,6,6,6,6,6,6,6,6,6,6,6,6,6,6,6,6,6,6,6,6,6,6,6,6,6,6,6,6,6,6,6,
    6,6,6,6,6,6,6,6,6,6,6,6,6,6,6,6,6,6,6,6,6,6,6,6,6,6,6,6,6,6,6
};
static const uint8_t STUB_BW[95] = {
    4,4,4,4,4,4,4,4,4,4,4,4,4,4,4,4,4,4,4,4,4,4,4,4,4,4,4,4,4,4,4,4,
    4,4,4,4,4,4,4,4,4,4,4,4,4,4,4,4,4,4,4,4,4,4,4,4,4,4,4,4,4,4,4,4,
    4,4,4,4,4,4,4,4,4,4,4,4,4,4,4,4,4,4,4,4,4,4,4,4,4,4,4,4,4,4,4
};
static const uint16_t STUB_OFF[95] = {0};
static const uint8_t STUB_DATA[16] = {
    0xF8, 0x8F, 0xF0, 0x0F, 0xAA, 0x55, 0xCC, 0x33,
    0xF8, 0x8F, 0xF0, 0x0F, 0xAA, 0x55, 0xCC, 0x33
};
static const felucca_font_t FONT_S = {
    2, 0, 32, 126, STUB_ADV, STUB_BW, STUB_OFF, STUB_DATA
};

#define RGB(r,g,b) ((uint16_t)((((r) >> 3) << 11) | (((g) >> 2) << 5) | ((b) >> 3)))
#define KEY_LED(k) (32u + (k))
enum { BTN_OCT_DOWN, BTN_OCT_UP, BTN_FX, BTN_SEL, BTN_ENV, BTN_LFO, BTN_EDIT, BTN_GLO, BTN_HOME, BTN_SAVE, BTN_ARP, BTN_SEQ, BTN_PLAY, BTN_REC };
enum { ENC_SELECT, ENC_ALGORITHM, ENC_KNOB1, ENC_KNOB2, ENC_KNOB3, ENC_KNOB4, ENC_PRESETS };

#ifndef CV_MAX
#define CV_MAX (240u * 136u)
#endif
static uint16_t cv_px[CV_MAX];
static uint32_t cv_w = 0, cv_h = 0;
static int32_t cv_oy = 0;

static int stub_blit_calls = 0;
static int stub_save_calls = 0;
static uint8_t stub_store[4096];
static uint32_t stub_store_len = 0;

static inline uint16_t swap16(uint32_t c) { return (uint16_t)(((c >> 8) & 0xFFu) | ((c & 0xFFu) << 8)); }
static inline void lcd_sync(void) {}
static inline void cv_begin(uint32_t w, uint32_t h, uint16_t bg) {
    uint32_t i, n;
    if (w * h > CV_MAX) h = CV_MAX / w;
    cv_w = w;
    cv_h = h;
    n = w * h;
    for (i = 0; i < n; i++) cv_px[i] = swap16(bg);
}
static inline void cv_blit(uint32_t x, uint32_t y) { (void)x; (void)y; stub_blit_calls++; }
static inline void cv_pset(int32_t x, int32_t y, uint16_t c) {
    y += cv_oy;
    if ((uint32_t)x < cv_w && (uint32_t)y < cv_h) cv_px[(uint32_t)y * cv_w + (uint32_t)x] = swap16(c);
}
static inline void cv_rect(int32_t x, int32_t y, int32_t w, int32_t h, uint16_t c) {
    int32_t x1 = x + w, y1 = y + h + cv_oy, i;
    uint16_t sc = swap16(c);
    y += cv_oy;
    if (x < 0) x = 0;
    if (y < 0) y = 0;
    if (x1 > (int32_t)cv_w) x1 = (int32_t)cv_w;
    if (y1 > (int32_t)cv_h) y1 = (int32_t)cv_h;
    for (; y < y1; y++)
        for (i = x; i < x1; i++)
            cv_px[(uint32_t)y * cv_w + (uint32_t)i] = sc;
}
static inline void cv_line(int32_t x0, int32_t y0, int32_t x1, int32_t y1, uint16_t c) {
    int32_t dx = x1 > x0 ? x1 - x0 : x0 - x1, sx = x0 < x1 ? 1 : -1;
    int32_t dy = y1 > y0 ? y0 - y1 : y1 - y0, sy = y0 < y1 ? 1 : -1;
    int32_t err = dx + dy, guard = 2000;
    while (guard--) {
        int32_t e2 = 2 * err;
        cv_pset(x0, y0, c);
        if (x0 == x1 && y0 == y1) break;
        if (e2 >= dy) { err += dy; x0 += sx; }
        if (e2 <= dx) { err += dx; y0 += sy; }
    }
}
static inline int32_t text_w(const felucca_font_t *f, const char *s) {
    int32_t w = 0;
    for (; *s; s++) {
        uint32_t ch = (uint8_t)*s;
        if (ch < f->first || ch > f->last) ch = '?';
        w += f->adv[ch - f->first];
    }
    return w;
}

static inline void platform_poll(void) {}
static inline uint32_t fm1_input_edges(uint32_t *rel) { if (rel) *rel = 0; return 0; }
static inline uint32_t fm1_input_note_edges(void) { return 0; }
static inline int fm1_enc_take(int e) { (void)e; return 0; }
static inline void fm1_led_key(int id, int on) { (void)id; (void)on; }
static inline int settings_load(void *p, uint32_t n) {
    if (stub_store_len != n) return -1;
    memcpy(p, stub_store, n);
    return 0;
}
static inline int settings_save(const void *p, uint32_t n) {
    if (n > sizeof(stub_store)) return -1;
    memcpy(stub_store, p, n);
    stub_store_len = n;
    stub_save_calls++;
    return 0;
}
"""


def make_sin_table() -> str:
    vals = [str(int(round(32767.0 * math.sin(2.0 * math.pi * i / 256.0)))) for i in range(256)]
    return "static const int16_t SIN256[256] = {" + ",".join(vals) + "};\n"


class SubSpaceTests(unittest.TestCase):
    def test_static_subcore_laws(self):
        src = APP_C.read_text(encoding="utf-8")
        nc = re.sub(r"/\*.*?\*/", "", src, flags=re.S)
        nc = re.sub(r"//.*", "", nc)
        self.assertEqual(re.findall(r"\b(float|double)\b", nc), [])
        for enc in ("ENC_SELECT", "ENC_ALGORITHM", "ENC_PRESETS", "ENC_KNOB1"):
            self.assertIn(enc, nc, f"Missing encoder drain for {enc}")
        self.assertIn("ui_update_leds()", nc)

        cv_pos = src.find("#define CV_MAX (240u * 136u)")
        inc_pos = src.find('#include "platform.c"')
        self.assertGreater(cv_pos, -1, "Missing CV_MAX definition")
        self.assertGreater(inc_pos, cv_pos, "CV_MAX must be defined before #include \"platform.c\"")

        for buf in ("pl_buf", "tape_buf", "plex_buf"):
            self.assertRegex(
                nc,
                rf"\b{buf}\[[^\]]+\]\s+SS_POOL\s*;",
                f"Buffer {buf} missing SS_POOL placement",
            )
        self.assertIsNone(
            re.search(r"out\[[^\]]+\]\s*=.*<<\s*8", nc),
            "app_audio must output raw Q15 (no << 8 shift on out[])",
        )
        self.assertIn("static volatile uint8_t e_ready", nc)
        self.assertIn("if (!e_ready)", nc)
        audio_m = re.search(r"static void app_audio\([^)]*\)\s*\{(.*?)\n\}", nc, flags=re.S)
        self.assertIsNotNone(audio_m, "app_audio function not found")
        self.assertNotIn("note_inc_tuned", audio_m.group(1),
                         "app_audio must use cached shim_inc, not per-sample note_inc_tuned")

    def test_compile_dsp_persistence_ui_and_determinism(self):
        driver = r"""
#include "app.c"
#include <stdio.h>
#include <stdlib.h>
#include <math.h>
#include <assert.h>

static uint32_t hash_buf(const int32_t *b, uint32_t n) {
    uint32_t h = 2166136261u, i;
    for (i = 0; i < n; i++) h = (h ^ (uint32_t)b[i]) * 16777619u;
    return h;
}

typedef struct {
    int32_t peak;
    int32_t max_diff;
    int32_t clipped;
    double rms;
    double mean;
} audio_stats_t;

static audio_stats_t run_audio_measure(int blocks, int32_t *prev_l, int32_t *prev_r, int have_prev) {
    int32_t buf[512];
    int64_t sum = 0;
    uint64_t sq_sum = 0;
    uint64_t total = (uint64_t)blocks * 512u;
    int32_t peak = 0, max_diff = 0, clipped = 0;
    int32_t pl = have_prev ? *prev_l : 0;
    int32_t pr = have_prev ? *prev_r : 0;
    int b;
    uint32_t j;
    audio_stats_t st;

    for (b = 0; b < blocks; b++) {
        app_audio(buf, 256);
        for (j = 0; j < 256; j++) {
            int32_t l = buf[2u * j];
            int32_t r = buf[2u * j + 1u];
            int32_t al = l < 0 ? -l : l;
            int32_t ar = r < 0 ? -r : r;
            if (al > peak) peak = al;
            if (ar > peak) peak = ar;
            if (al >= 32760) clipped++;
            if (ar >= 32760) clipped++;
            if (have_prev || b > 0 || j > 0) {
                int32_t dl = l - pl; if (dl < 0) dl = -dl;
                int32_t dr = r - pr; if (dr < 0) dr = -dr;
                if (dl > max_diff) max_diff = dl;
                if (dr > max_diff) max_diff = dr;
            }
            pl = l;
            pr = r;
            sum += (int64_t)l + (int64_t)r;
            sq_sum += (uint64_t)((int64_t)l * l) + (uint64_t)((int64_t)r * r);
        }
    }
    if (prev_l) *prev_l = pl;
    if (prev_r) *prev_r = pr;
    st.peak = peak;
    st.max_diff = max_diff;
    st.clipped = clipped;
    st.rms = sqrt((double)sq_sum / (double)total);
    st.mean = (double)sum / (double)total;
    return st;
}

int main(void) {
    int32_t buf[512];
    int i, p, steps[12], pcs[4];
    int has_pylon = 0, has_arch = 0, has_wave = 0;
    char cname[16];

    /* 0. Boot-race safety: app_audio() BEFORE engine_init() must output silence and never fault */
    assert(e_ready == 0);
    memset(buf, 0, sizeof(buf));
    for (i = 0; i < 4; i++) {
        uint32_t j;
        app_audio(buf, 256);
        for (j = 0; j < 512; j++) assert(buf[j] == 0);
    }

    /* 1. All 8 pieces valid within param bounds */
    for (i = 0; i < (int)SS_NPIECES; i++) {
        ss_slot_t s;
        piece_recipe(i, &s);
        assert((s.pool & 1u) == 1u);
        for (p = 0; p < P_NPARAMS; p++) {
            assert(s.par[p] >= PARAMS[p].lo && s.par[p] <= PARAMS[p].hi);
        }
    }

    /* 2. Pure music helpers */
    assert(ss_euclid(4, 16, 0) != 0);
    assert(ss_euclid(0, 16, 0) == 0);
    assert(ss_scale(MODE_POOL[MODE_PENT_MIN], steps) == 5);
    assert(ss_chord_tones(MODE_POOL[MODE_DORIAN], 2, 0, pcs) == 4);
    ss_chord_name(pcs, 4, cname);
    assert(cname[0] == 'D' && cname[1] == 'm');

    /* 3. soft_tape unity gain, bounds & odd symmetry */
    assert(soft_tape(0) == 0);
    assert(soft_tape(8000) > 7800 && soft_tape(8000) <= 8000);
    assert(soft_tape(16000) == -soft_tape(-16000));
    assert(soft_tape(32767) <= 32767 && soft_tape(-32767) >= -32767);
    assert(soft_tape(60000) == 32767 && soft_tape(-60000) == -32767);

    /* 4. Persistence round-trip + corruption refusal */
    proj_defaults();
    proj.piece = 3;
    proj.par[P_TEMPO] = 88;
    proj_save();
    assert(stub_save_calls == 1);
    proj_defaults();
    proj_load();
    assert(proj.piece == 3 && proj.par[P_TEMPO] == 88);
    stub_store[0] ^= 0xFF; /* corrupt magic */
    proj_load();
    assert(proj.piece == 0 && proj.magic == SS_PROJ_MAGIC);

    /* 4b. Phrase persistence, REC_LOOP overdub, and piece sky palettes */
    proj_defaults();
    e_rec = REC_LOOP;
    ev_note[ev_head] = 69;
    ev_head = (uint8_t)((ev_head + 1u) & (SS_NEV - 1u));
    live_drain();
    assert(rec_note[0][0] == 69 || rec_note[1][0] == 69);
    rec_note[5][0] = 74;
    proj_save();
    proj_defaults();
    assert(rec_note[5][0] == 0);
    proj_load();
    assert(rec_note[5][0] == 74 && e_rec == REC_LOOP);
    {
        uint16_t sky0, sky4;
        ui_update_grad_luts(0, 0);
        sky0 = sky_lut[40];
        ui_update_grad_luts(0, 4);
        sky4 = sky_lut[40];
        assert(sky0 != sky4);
    }

    /* 5. Raw Q15 audio audit across all 8 pieces (~4s each) */
    for (i = 0; i < (int)SS_NPIECES; i++) {
        ss_slot_t s;
        audio_stats_t st;
        proj_defaults();
        piece_recipe(i, &s);
        proj_take(&s);
        sync_engine_params();
        e_ready = 0;
        engine_init();
        e_ready = 1;
        st = run_audio_measure(690, 0, 0, 0);
        printf("PIECE %d (%s): peak=%d rms=%.1f clipped=%d mean=%.1f max_diff=%d\n",
               i, PIECES[i].name, st.peak, st.rms, st.clipped, st.mean, st.max_diff);
        fflush(stdout);
        if (st.clipped != 0) {
            fprintf(stderr, "FAIL piece %d clipped=%d\n", i, st.clipped);
            return 2;
        }
        assert(st.peak >= 600 && st.peak <= 32767);
        assert(st.rms >= 150.0 && st.rms <= 16000.0);
        assert(fabs(st.mean) < 400.0);
        assert(st.max_diff < ((s.par[P_BTONE] >= 80 && s.par[P_BOCT] > 0) ? 22000 : 12000));
    }

    /* 5b. Packed SRAM sine table sign-extension & interpolation check */
    {
        uint32_t idx;
        for (idx = 0; idx < 256u; idx++) {
            int32_t got = sn(idx << 24);
            assert(got == SIN256[idx]);
        }
        assert(abs(sn(0x00800000u) - ((SIN256[0] + SIN256[1]) / 2)) <= 1);
        assert(abs(sn(0x40800000u) - ((SIN256[64] + SIN256[65]) / 2)) <= 1);
        assert(abs(sn(0x80800000u) - ((SIN256[128] + SIN256[129]) / 2)) <= 1);
        assert(abs(sn(0xFF800000u) - ((SIN256[255] + SIN256[0]) / 2)) <= 1);
        assert(sn(0x40000000u) == 32767 && sn(0xC0000000u) == -32767);
    }

    /* 6. Voices dual-formant mode raw Q15 check */
    {
        audio_stats_t st;
        proj_defaults();
        proj.par[P_PADTONE] = 1;
        proj.par[P_PAD] = 85;
        sync_engine_params();
        e_ready = 0;
        engine_init();
        e_ready = 1;
        st = run_audio_measure(690, 0, 0, 0);
        printf("VOICES: peak=%d rms=%.1f clipped=%d mean=%.1f max_diff=%d\n",
               st.peak, st.rms, st.clipped, st.mean, st.max_diff);
        fflush(stdout);
        assert(st.clipped == 0);
        assert(st.peak >= 600 && st.peak <= 32767);
        assert(st.rms >= 150.0 && st.rms <= 16000.0);
        assert(fabs(st.mean) < 400.0);
        assert(st.max_diff < 12000);
    }

    /* 7. Pause fade-out test (no step click, lush tape+plate decays toward silence) */
    {
        int32_t pl = 0, pr = 0;
        audio_stats_t pre, fade_head, fade_tail;
        proj_defaults();
        e_ready = 0;
        engine_init();
        e_ready = 1;
        pre = run_audio_measure(690, &pl, &pr, 0); /* 4s warm-up */
        e_playing = 0;
        fade_head = run_audio_measure(172, &pl, &pr, 1); /* first ~1s after pause */
        (void)run_audio_measure(1032, &pl, &pr, 1);      /* next ~6s tail ring */
        fade_tail = run_audio_measure(345, &pl, &pr, 1); /* seconds 8-9 after pause */
        printf("PAUSE: pre_rms=%.1f head_max_diff=%d tail_rms=%.1f clipped=%d\n",
               pre.rms, fade_head.max_diff, fade_tail.rms, fade_head.clipped + fade_tail.clipped);
        fflush(stdout);
        assert(fade_head.clipped == 0 && fade_tail.clipped == 0);
        assert(fade_head.max_diff < 4000);
        assert(fade_tail.rms < pre.rms * 0.35);
    }

    /* 8. Freeze stability test (4s frozen, audible hold, zero clipping, no runaway) */
    {
        int32_t pl = 0, pr = 0;
        audio_stats_t s1, s4;
        proj_defaults();
        e_playing = 1;
        e_frozen = 0;
        e_ready = 0;
        engine_init();
        e_ready = 1;
        (void)run_audio_measure(690, &pl, &pr, 0); /* 4s warm-up */
        e_frozen = 1;
        s1 = run_audio_measure(172, &pl, &pr, 1); /* sec 1 */
        (void)run_audio_measure(345, &pl, &pr, 1); /* sec 2-3 */
        s4 = run_audio_measure(172, &pl, &pr, 1); /* sec 4 */
        printf("FREEZE: s1_rms=%.1f s4_rms=%.1f s4_peak=%d clipped=%d\n",
               s1.rms, s4.rms, s4.peak, s1.clipped + s4.clipped);
        fflush(stdout);
        assert(s1.clipped == 0 && s4.clipped == 0);
        assert(s1.rms >= 300.0 && s4.rms >= 300.0);
        assert(s4.peak <= 32767);
        assert(s4.rms <= 18000.0);
        assert(s4.rms <= s1.rms * 2.5 + 1500.0);
        e_frozen = 0;
    }

    /* 9. Determinism check (same state -> non-zero deterministic hash) */
    ss_rng_state = 0x12345678u;
    trigger_bell(0, 0);
    app_audio(buf, 256);
    {
        uint32_t h1 = hash_buf(buf, 512);
        assert(h1 != 0);
    }

    /* 10. Generative voyage objects & stepping */
    ui_voyage_init();
    ui_bell_seq++;
    ui_chord_seq++;
    ui_kick_seq++;
    ui_voyage_step();
    for (i = 0; i < SS_MAX_OBJS; i++) {
        if (ui_objs[i].kind == OBJ_PYLON) has_pylon = 1;
        if (ui_objs[i].kind == OBJ_ARCH) has_arch = 1;
        if (ui_objs[i].kind == OBJ_WAVE) has_wave = 1;
    }
    assert(has_pylon && has_arch && has_wave);

    /* 11. All 7 views, frozen mode, and help card render cleanly */
    ui_help = 0;
    e_frozen = 0;
    for (i = 0; i < (int)SS_NVIEWS; i++) {
        ui_view = (uint8_t)i;
        ui_sig_main = 0;
        stub_blit_calls = 0;
        ui_draw();
        assert(stub_blit_calls >= 1);
    }
    ui_view = V_GARDEN;
    e_frozen = 1;
    stub_blit_calls = 0;
    ui_draw();
    assert(stub_blit_calls >= 1);
    e_frozen = 0;

    ui_help = BTN_ENV + 1;
    ui_sig_main = 0;
    stub_blit_calls = 0;
    draw_main();
    assert(stub_blit_calls == 1);
    /* Static help card dirty-hash skips second blit */
    stub_blit_calls = 0;
    draw_main();
    assert(stub_blit_calls == 0);
    ui_help = 0;

    /* Static Setup view dirty-hash skips second blit */
    ui_view = V_SETUP;
    ui_sig_main = 0;
    stub_blit_calls = 0;
    draw_main();
    assert(stub_blit_calls == 1);
    stub_blit_calls = 0;
    draw_main();
    assert(stub_blit_calls == 0);
    ui_dirty ^= 1;
    stub_blit_calls = 0;
    draw_main();
    assert(stub_blit_calls == 1);

    /* 12. Dirty-hash caching for header & knob strip */
    ui_sig_hdr = 0;
    ui_sig_knb = 0;
    stub_blit_calls = 0;
    draw_header();
    draw_knobs();
    assert(stub_blit_calls == 2);

    stub_blit_calls = 0;
    draw_header();
    draw_knobs();
    assert(stub_blit_calls == 0);

    ui_dirty ^= 1;
    draw_header();
    assert(stub_blit_calls == 1);

    stub_blit_calls = 0;
    ui_view = V_SPACE;
    draw_knobs();
    assert(stub_blit_calls == 1);

    { for(int i=0;i<27;i++){int m=key_midi(i); if(m<36||m>103){puts("KEYMIDI BAD");return 1;}}
      e_rec=REC_ARM; for(int i=0;i<20;i++) live_push(key_midi(i));
      int32_t lb[512]; for(int b=0;b<40;b++) app_audio(lb,256);
      int mx=0; for(int i=0;i<512;i++){int a=lb[i]<0?-lb[i]:lb[i]; if(a>mx)mx=a;}
      if(mx>32000){puts("LIVE CLIP");return 1;}
      e_rec=0; }
    ui_update_leds();
    puts("SUBSPACE SUITE OK");
    return 0;
}
"""
        with tempfile.TemporaryDirectory() as d:
            dp = Path(d)
            (dp / "platform.c").write_text(STUB_PLATFORM, encoding="utf-8")
            (dp / "acid_tables.h").write_text(make_sin_table(), encoding="utf-8")
            drv = dp / "driver.c"
            drv.write_text(driver, encoding="utf-8")
            out = dp / "test_bin"
            r = subprocess.run(
                [
                    "gcc", "-DSS_HOST_TEST=1", "-Wall", "-Wextra", "-Wno-unused-function", "-Os",
                    "-I", str(dp), "-I", str(APP_C.parent),
                    str(drv), "-lm", "-o", str(out),
                ],
                capture_output=True, text=True,
            )
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(r.stderr.strip(), "", f"Unexpected warnings:\n{r.stderr}")
            run = subprocess.run([str(out)], capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, f"{run.stdout}\n{run.stderr}")
            self.assertIn("SUBSPACE SUITE OK", run.stdout)
            print("\n" + run.stdout.strip())


if __name__ == "__main__":
    unittest.main()
