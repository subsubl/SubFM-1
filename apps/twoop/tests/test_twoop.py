# SPDX-License-Identifier: GPL-3.0-only
"""Host unit & audio tests for apps/twoop."""
import math
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
APP_C = ROOT / "apps" / "twoop" / "src" / "app.c"

STUB_PLATFORM = r"""
#pragma once
#include <stdint.h>
#include <string.h>
typedef struct { uint32_t notes, buttons; } fm1_in_t;
static fm1_in_t fm1_in;
static volatile uint32_t fm1_ms = 0;
static inline uint32_t fm1_ticks(void) { return fm1_ms * 24000u; }

typedef struct {
    uint8_t h, pad, first, last;
    const uint8_t *adv, *bw;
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
    0xF8,0x8F,0xF0,0x0F,0xAA,0x55,0xCC,0x33,
    0xF8,0x8F,0xF0,0x0F,0xAA,0x55,0xCC,0x33
};
static const felucca_font_t FONT_S = {2, 0, 32, 126, STUB_ADV, STUB_BW, STUB_OFF, STUB_DATA};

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

static inline uint16_t swap16(uint32_t c) { return (uint16_t)(((c >> 8) & 0xFFu) | ((c & 0xFFu) << 8)); }
static inline void cv_begin(uint32_t w, uint32_t h, uint16_t bg) {
    uint32_t i, n;
    if (w * h > CV_MAX) h = CV_MAX / w;
    cv_w = w; cv_h = h; n = w * h;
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
static uint8_t tw_stub_store[64];
static uint32_t tw_stub_len = 0;
static inline int settings_load(void *p, uint32_t n) {
    if (tw_stub_len != n) return -1;
    memcpy(p, tw_stub_store, n);
    return 0;
}
static inline int settings_save(const void *p, uint32_t n) {
    if (n > sizeof(tw_stub_store)) return -1;
    memcpy(tw_stub_store, p, n);
    tw_stub_len = n;
    return 0;
}
"""


def make_sin_table() -> str:
    vals = [str(int(round(32767.0 * math.sin(2.0 * math.pi * i / 256.0)))) for i in range(256)]
    return "static const int16_t SIN256[256] = {" + ",".join(vals) + "};\n"


class TwoopTests(unittest.TestCase):
    def test_static_subcore_laws(self):
        src = APP_C.read_text(encoding="utf-8")
        nc = re.sub(r"/\*.*?\*/", "", src, flags=re.S)
        nc = re.sub(r"//.*", "", nc)
        self.assertEqual(re.findall(r"\b(float|double)\b", nc), [])
        self.assertIsNone(re.search(r"\b__asm", nc))
        for enc in ("ENC_SELECT", "ENC_ALGORITHM", "ENC_PRESETS", "ENC_KNOB1"):
            self.assertIn(enc, nc, f"Missing encoder drain for {enc}")
        cv_pos = src.find("#define CV_MAX (240u * 136u)")
        inc_pos = src.find('#include "platform.c"')
        self.assertGreater(cv_pos, -1)
        self.assertGreater(inc_pos, cv_pos)
        self.assertIsNone(re.search(r"out\[[^\]]+\]\s*[+]?=.*<<\s*8", nc))

    def test_compile_dsp_views_and_caching(self):
        driver = r"""
#include "app.c"
#include <stdio.h>
#include <assert.h>

int main(void) {
    int32_t buf[512];
    uint32_t i, j;
    int32_t peak = 0, clipped = 0;

    /* 1. Boot-race safety: calling app_audio immediately outputs clean silence */
    memset(buf, 0, sizeof(buf));
    app_audio(buf, 256);
    for (j = 0; j < 512; j++) assert(buf[j] == 0);

    /* 2. All 5 ratios + 4-note chord stay unclipped (raw Q15) */
    for (i = 0; i < 5; i++) {
        int b;
        P[0] = RAT_KNOB[i];
        P[1] = 100;
        P[3] = 110;
        ev_post(0); ev_post(2); ev_post(4); ev_post(7);
        peak = 0; clipped = 0;
        for (b = 0; b < 40; b++) {
            memset(buf, 0, sizeof(buf));
            app_audio(buf, 256);
            for (j = 0; j < 512; j++) {
                int32_t v = buf[j] < 0 ? -buf[j] : buf[j];
                if (v > peak) peak = v;
                if (v >= 32760) clipped++;
            }
        }
        printf("RATIO %u (%s): peak=%d clipped=%d active=%u\n", i, RAT_NAME[i], peak, clipped, ui_v_active);
        assert(peak > 1000 && clipped == 0);
        ev_post(32); ev_post(34); ev_post(36); ev_post(39);
    }

    /* 3. HOME 4s fade-out reaches silence */
    ev_post(EV_HOME);
    for (i = 0; i < 800; i++) {
        memset(buf, 0, sizeof(buf));
        app_audio(buf, 256);
    }
    assert(hm_s == 2u);
    memset(buf, 0, sizeof(buf));
    app_audio(buf, 256);
    for (j = 0; j < 512; j++) assert(buf[j] == 0);

    /* 4. All 3 views + dirty-hash caching */
    for (i = 0; i < TW_NVIEWS; i++) {
        ui_view = (uint8_t)i;
        ui_sig_hdr = ui_sig_main = ui_sig_knb = 0;
        stub_blit_calls = 0;
        ui_draw();
        assert(stub_blit_calls == 3);
    }
    /* Second draw on static KEYS skips all 3 blits */
    ui_view = TW_V_KEYS;
    ui_sig_hdr = ui_sig_main = ui_sig_knb = 0;
    stub_blit_calls = 0;
    ui_draw();
    assert(stub_blit_calls == 3);
    stub_blit_calls = 0;
    ui_draw();
    assert(stub_blit_calls == 0);

    /* 5. All 27 keys, LFO, chorus, scale snap, phrase recorder & arpeggiator */
    {
        uint32_t idx;
        for (idx = 0; idx < 256u; idx++) assert(sn(idx << 24) == SIN256[idx]);
        for (idx = 0; idx < NKEYS; idx++) {
            uint32_t m = tw_snap_midi(idx, 0, 1);
            assert(m >= 12u && m <= 108u);
        }
        e_lfo = 1; e_chorus = 1; e_rec = REC_ARM;
        for (idx = 0; idx < 27u; idx += 3u) ev_post(idx);
        for (i = 0; i < 40; i++) {
            memset(buf, 0, sizeof(buf));
            app_audio(buf, 256);
            for (j = 0; j < 512; j++) {
                int32_t v = buf[j] < 0 ? -buf[j] : buf[j];
                assert(v <= 32767);
            }
        }
        e_rec = REC_LOOP; e_arp = 1;
        for (i = 0; i < 40; i++) {
            memset(buf, 0, sizeof(buf));
            app_audio(buf, 256);
        }
        e_rec = REC_OFF; e_rec_clear = 1; e_arp = 0; e_lfo = 0; e_chorus = 0;
        app_audio(buf, 256);
        tw_save_state();
        ui_patch = 2;
        tw_load_state();
        ui_update_leds(0x15u);
    }

    puts("TWOOP SUITE OK");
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
                    "gcc", "-DTWOOP_HOST_TEST=1", "-Wall", "-Wextra", "-Wno-unused-function", "-Os",
                    "-I", str(dp), "-I", str(APP_C.parent), str(drv), "-o", str(out),
                ],
                capture_output=True, text=True,
            )
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(r.stderr.strip(), "", f"Unexpected warnings:\n{r.stderr}")
            run = subprocess.run([str(out)], capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, f"{run.stdout}\n{run.stderr}")
            self.assertIn("TWOOP SUITE OK", run.stdout)
            print("\n" + run.stdout.strip())


if __name__ == "__main__":
    unittest.main()
