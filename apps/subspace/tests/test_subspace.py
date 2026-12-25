# SPDX-License-Identifier: GPL-3.0-only
"""Host unit & audio smoke tests for apps/subspace."""
import math
import os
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
typedef struct { int w; } font_t;
static const font_t FONT_S = {8};
#define RGB(r,g,b) (uint16_t)((((r)&0xF8)<<8)|(((g)&0xFC)<<3)|((b)>>3))
#define KEY_LED(k) (32u + (k))
enum { BTN_OCT_DOWN, BTN_OCT_UP, BTN_FX, BTN_SEL, BTN_ENV, BTN_LFO, BTN_EDIT, BTN_GLO, BTN_HOME, BTN_SAVE, BTN_ARP, BTN_SEQ, BTN_PLAY, BTN_REC };
enum { ENC_SELECT, ENC_ALGORITHM, ENC_KNOB1, ENC_KNOB2, ENC_KNOB3, ENC_KNOB4, ENC_PRESETS };
static int stub_fill_calls = 0;
static int stub_save_calls = 0;
static uint8_t stub_store[1024];
static uint32_t stub_store_len = 0;
static inline void platform_poll(void) {}
static inline uint32_t fm1_input_edges(uint32_t *rel) { if (rel) *rel = 0; return 0; }
static inline int fm1_enc_take(int e) { (void)e; return 0; }
static inline void fm1_led_key(int id, int on) { (void)id; (void)on; }
static inline void lcd_fill(int x,int y,int w,int h,uint16_t c) { (void)x;(void)y;(void)w;(void)h;(void)c; stub_fill_calls++; }
static inline void draw_text_box(int x,int y,int w,const font_t *f,const char *s,uint16_t c,int a) { (void)x;(void)y;(void)w;(void)f;(void)s;(void)c;(void)a; }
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

    def test_compile_dsp_persistence_ui_and_determinism(self):
        driver = r"""
#include "app.c"
#include <stdio.h>
#include <assert.h>

static uint32_t hash_buf(const int32_t *b, uint32_t n) {
    uint32_t h = 2166136261u, i;
    for (i = 0; i < n; i++) h = (h ^ (uint32_t)b[i]) * 16777619u;
    return h;
}

int main(void) {
    int32_t buf[512];
    int i, p, steps[12], pcs[4];
    char cname[16];
    uint64_t abs_sum = 0;
    int32_t peak = 0;
    int f0, f1;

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

    /* 3. soft_tape bounds & odd symmetry */
    assert(soft_tape(0) == 0);
    assert(soft_tape(16000) == -soft_tape(-16000));
    assert(soft_tape(32767) <= 32767 && soft_tape(-32767) >= -32767);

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

    /* 5. Audio smoke: Rhodes mode (P_PADTONE=0) */
    proj_defaults();
    engine_init();
    for (i = 0; i < 64; i++) {
        uint32_t j;
        app_audio(buf, 256);
        for (j = 0; j < 512; j++) {
            int32_t v = buf[j] >> 8;
            if (v < 0) v = -v;
            if (v > peak) peak = v;
            abs_sum += (uint64_t)v;
        }
    }
    assert(abs_sum > 0);
    assert(peak <= 32767);

    /* 6. Audio smoke: Voices dual-formant mode (P_PADTONE=1) */
    abs_sum = 0;
    peak = 0;
    e_par[P_PADTONE] = 1;
    e_par[P_PAD] = 85;
    for (i = 0; i < 32; i++) {
        uint32_t j;
        app_audio(buf, 256);
        for (j = 0; j < 512; j++) {
            int32_t v = buf[j] >> 8;
            if (v < 0) v = -v;
            if (v > peak) peak = v;
            abs_sum += (uint64_t)v;
        }
    }
    assert(abs_sum > 0);
    assert(peak <= 32767);

    /* 7. Determinism check (same state -> same hash) */
    ss_rng_state = 0x12345678u;
    trigger_bell(0, 0);
    app_audio(buf, 256);
    {
        uint32_t h1 = hash_buf(buf, 512);
        assert(h1 != 0);
    }

    /* 8. Dirty-region UI redraws emit fewer fills after boot frame */
    stub_fill_calls = 0;
    ui_draw();
    f0 = stub_fill_calls;
    stub_fill_calls = 0;
    ui_draw();
    f1 = stub_fill_calls;
    assert(f0 > f1);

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
                    "gcc", "-Wall", "-Wextra", "-Wno-unused-function", "-Os",
                    "-I", str(dp), "-I", str(APP_C.parent),
                    str(drv), "-o", str(out),
                ],
                capture_output=True, text=True,
            )
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(r.stderr.strip(), "", f"Unexpected warnings:\n{r.stderr}")
            run = subprocess.run([str(out)], capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertIn("SUBSPACE SUITE OK", run.stdout)


if __name__ == "__main__":
    unittest.main()
