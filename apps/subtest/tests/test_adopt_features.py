#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""test_adopt_features.py — ADOPTION-WAVE proofs (owner-steer items A1-A9 + ITEM-0).

Companion to test_p1_features.py: same mirror discipline (pure python importing the
SAME generated tables as the firmware via scripts/gen_tables.py), same source-guard
pattern for contracts that live between the matrices and the engine. Every test here
earned its place by mirroring arithmetic that ships in src/app.c — a caught bug becomes
a regression test for the next child (house rule). Run:
    cd apps/subtest && python3 -m unittest discover -s tests -p 'test_*.py'
"""
import re
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
APPC = (HERE.parent / "src" / "app.c").read_text(encoding="utf-8")
sys.path.insert(0, str(HERE.parent / "scripts"))
import gen_tables as gt  # noqa: E402  single source of truth for the tables

T = gt.build()
LADDER = T["LADDER"]          # 0.1 Hz units, 128 log rungs, 200..2000
LAD_RUNG = T["LAD_RUNG"]      # detents 99,76,61,38,22,0


def c_div(a, b):
    """C unsigned division (truncating) — the mirror of the firmware's / operator."""
    return a // b


# ============================================================== ITEM-0 (seq legibility)
class Item0LogGauge(unittest.TestCase):
    """ITEM-0: the SINE status-rail gauge rides the LOG scale (st_fx_to_pos_milli),
    landmark ticks sit at their true log positions, and the SEQ walk draws the ladder
    (six rung ticks + direction arrow). Vision review had scored the old linear-handle
    frame 6/10 for handle/readout inconsistency beside the printed 20/50/100/200 row."""

    def fx_to_pos_milli(self, fx_x10):
        """Exact mirror of st_fx_to_pos_milli() in app.c (bracket scan + rounded Q8 lerp)."""
        if fx_x10 <= LADDER[0]:
            return 0
        if fx_x10 >= LADDER[127]:
            return 1000
        for i in range(126):
            if fx_x10 < LADDER[i + 1]:
                break
        span = LADDER[i + 1] - LADDER[i]
        fr = c_div((fx_x10 - LADDER[i]) * 256 + span // 2, span) if span else 0
        if fr > 255:
            fr = 255
        return c_div((i * 256 + fr) * 1000, 32512)

    def test_endpoints_and_monotonicity(self):
        f = self.fx_to_pos_milli
        self.assertEqual(f(0), 0)
        self.assertEqual(f(LADDER[0]), 0)          # 20.0 Hz -> left end
        self.assertEqual(f(LADDER[127]), 1000)     # 200.0 Hz -> right end
        self.assertEqual(f(99999), 1000)           # past the top clamps
        vals = [f(x) for x in range(0, 2001, 7)]
        self.assertTrue(all(vals[i] <= vals[i + 1] for i in range(len(vals) - 1)),
                        "gauge must never move backwards as frequency rises")

    def test_known_landmarks_match_the_drawn_ticks(self):
        """The 50/100 Hz landmark ticks are drawn at st_fx_to_pos_milli(500/1000):
        50 Hz -> 398 milli (x102), 100 Hz -> 699 milli (x153). Cross-checked against
        the closed-form log ruler they represent (independent second ruler)."""
        import math
        f = self.fx_to_pos_milli
        self.assertEqual(f(500), 398)
        self.assertEqual(f(1000), 699)
        for fx in (300, 500, 800, 1000, 1500):
            ideal = 1000.0 * math.log10(fx / 200.0)     # exact log decade position
            self.assertLessEqual(abs(f(fx) - ideal), 6.0,
                                 f"{fx}: gauge {f(fx)} vs ideal {ideal:.1f} (>6 milli)")

    def test_the_reviewed_frame_reading(self):
        """The exact case vision flagged: 60.8 Hz must read BETWEEN the 50 and 100
        landmarks (log-true position ~482 milli), not out at the linear-scale seat."""
        p = self.fx_to_pos_milli(608)
        self.assertLess(p, self.fx_to_pos_milli(1000))
        self.assertGreater(p, self.fx_to_pos_milli(500))
        self.assertTrue(470 <= p <= 495, f"60.8 Hz seat {p} outside the log-true band")

    def test_seq_rung_positions_are_the_committed_landings(self):
        """The six SEQ rung ticks land on the committed LAD_RUNG detents' frequencies;
        VISION ROUND 2 colouring: UPCOMING rungs (fxj < sounding freq -- the descent's
        destination side) burn SUN, visited rungs recede to a dim amber echo, so the
        bright bars always sit between the handle and 20 Hz (where the walk is going)."""
        rung_fx = [LADDER[d] for d in LAD_RUNG]
        self.assertEqual(rung_fx, sorted(rung_fx, reverse=True))   # descent order
        pos = [self.fx_to_pos_milli(f) for f in rung_fx]
        self.assertTrue(all(pos[i] >= pos[i + 1] for i in range(5)),
                        "rung ticks must descend left-to-right with the ladder")
        # colour split mirrors the C expression fxj < fx_x10 ? SUN : dim-echo
        def colour(fxj, fx):
            return "SUN" if fxj < fx else "ECHO"
        mid = 604                                   # ~60.4 Hz, mid-descent
        self.assertEqual([colour(f, mid) for f in rung_fx],
                         ["ECHO", "ECHO", "ECHO", "SUN", "SUN", "SUN"])
        self.assertEqual(colour(rung_fx[-1], rung_fx[-1]), "ECHO",
                         "at the bottom rung every rung is visited -> all echo")

    def test_direction_cue_and_caption_guards(self):
        """VISION ROUND 2: the thin '<' chevron was replaced by a filled integer-column
        triangle pointing at 20 Hz, and the walk is NAMED IN WORDS on the context line
        ('SEQ DESCENDING' / 'ARP FIGURE') with the ctx gate carrying the arm state."""
        self.assertIn("cv_rect(23 + i, 23 - hh, 1, 2 * hh + 1, st_tok(ST_SUN));", APPC,
                      "filled-triangle direction cue missing")
        self.assertNotIn('cv_line(xj + 4, 19, xj, 23', APPC,
                         "old thin chevron must be gone")
        self.assertIn('scat(line, "SEQ DESCENDING");', APPC)
        self.assertIn('scat(line, "ARP FIGURE");', APPC)
        self.assertIn("((pub_wk >> 8) << 21)", APPC,
                      "ctx gate must carry the walker-arm term or the caption never repaints")

    def test_source_guards(self):
        self.assertIn("static uint32_t st_fx_to_pos_milli(uint32_t fx_x10)", APPC)
        self.assertIn("static void st_draw_seq_rungs(uint32_t fx_x10, uint8_t arrow)", APPC)
        self.assertIn("pos = st_fx_to_pos_milli(st_fx_now());", APPC,
                      "SINE rail must ride the log gauge")
        self.assertIn("st_fx_to_pos_milli(500u)", APPC, "50 Hz landmark must be log-seated")
        self.assertIn("st_fx_to_pos_milli(1000u)", APPC, "100 Hz landmark must be log-seated")
        self.assertIn("if (pub_wk)\n                st_draw_seq_rungs", APPC,
                      "walker rungs must draw while a walk sounds")
        self.assertIn("((pub_wk != 0u) ? (1u << 19) : 0u)", APPC,
                      "stq tuple must carry the walker-state term (bit 19)")
        # the old linear seats are gone
        self.assertNotIn("(st_fx_now() - 200u) * 1000u / 1800u", APPC)
        self.assertNotIn("300u * 168u / 1800u", APPC)


# ============================================================ acceptance-render pick law
class AcceptanceRenderPick(unittest.TestCase):
    """House law re-proved for the adoption wave: sorted(scripts/*.txt)[0] must STILL
    be hello.txt (build_app.py picks it as the acceptance render); every new z-a*
    proof script sorts AFTER it."""

    def test_hello_txt_is_still_the_pick(self):
        txts = sorted(p.name for p in (HERE.parent / "scripts").glob("*.txt"))
        self.assertEqual(txts[0], "hello.txt")

    def test_adopt_scripts_sort_after_hello(self):
        txts = sorted(p.name for p in (HERE.parent / "scripts").glob("*.txt"))
        for name in txts:
            if name.startswith("z-a"):
                self.assertGreater(name, "hello.txt",
                                   f"{name} would hijack the acceptance render")


if __name__ == "__main__":
    unittest.main(verbosity=2)
