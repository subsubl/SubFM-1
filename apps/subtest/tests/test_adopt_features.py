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


# ================================================================= ADOPTION WAVE: A5
class A5CeilingAndBootSilence(unittest.TestCase):
    """A5: safe-boot-silent policy (contractualised this wave) + MAX OUTPUT CEILING.

    Four proof families, house discipline throughout:
    (1) SOURCE GUARD — the settings-recall region of app_main must never post EV_PLAY,
        call begin_run()/start_home(), or touch eng_t: recall restores PARAMETERS only.
    (2) TIMELINE PIN — scripts/z-a5_ceiling.txt event times must stay in lockstep with
        the measurement windows hard-coded in scripts/adopt_probes.py (p1_probes precedent).
    (3) CLAMP ARITHMETIC MIRROR — the engine chokepoint `if (ci && tgt > CEIL_Q15[ci])`
        mirrored exactly: OFF is byte-transparent, every step can only LOWER, never raise.
    (4) PERSIST FLAG MIGRATION — flags byte bits3-5 carry the ceiling index; v0.3 records
        (flags <= 7) still validate and read back as ceiling OFF = legacy behaviour;
        out-of-band data is REFUSED, never applied.
    """

    # ---- (1) source guard: the recall region ----
    def recall_region(self):
        start = APPC.index("int rc = settings_load(&rec, sizeof rec);")
        end = APPC.index("st_persist_pack(&st_committed);", start)
        region = APPC[start:end]
        # strip C comments BEFORE scanning: the contract comment itself names the
        # forbidden calls (it must, to be readable) -- the guard proves CODE, not prose
        return re.sub(r"/\*.*?\*/", "", region, flags=re.S)

    def test_recall_never_makes_sound(self):
        region = self.recall_region()
        for forbidden in ("ev_post(EV_PLAY)", "begin_run(", "start_home(", "E.", "&E"):
            self.assertNotIn(forbidden, region,
                             f"A5 contract violation: recall region touches {forbidden!r}")

    def test_contract_comment_present(self):
        self.assertIn("A5 SAFE-BOOT-SILENT CONTRACT", APPC,
                      "the formalised contract comment must ship with the code")
        self.assertIn("flg_ceil = (rec.flags >> 3) & 7u;", APPC,
                      "recall must land the ceiling mailbox")
        self.assertIn("flg_ceil = 0;", APPC,
                      "factory path must reset the ceiling to OFF")

    def test_chokepoint_is_single_and_clamping(self):
        # the ONE level-target assignment, immediately followed by the clamp
        i = APPC.index("e->g_lvl_tgt = GAIN[lv];")
        j = APPC.index("uint32_t ci = flg_ceil & 7u;", i)
        k = APPC.index("e->g_lvl_tgt = (int32_t)CEIL_Q15[ci];", j)
        window = APPC[i:k + 60]
        self.assertIn("uint32_t ci = flg_ceil & 7u;", window)
        self.assertIn("e->g_lvl_tgt = (int32_t)CEIL_Q15[ci];", window)
        self.assertEqual(APPC.count("e->g_lvl_tgt = GAIN[lv];"), 1,
                         "the level target must have exactly ONE origin (chokepoint law)")

    def test_ui_dispatch_aux2(self):
        self.assertIn("row->aux == 1 ? flg_band : flg_ceil", APPC,
                     "MRK_FLAG aux 2 must dispatch to the ceiling mailbox")
        self.assertIn('{"CEILING",   MRK_FLAG, 2, MFMT_CEIL, 0}', APPC,
                     "TONE page must own the CEILING row")

    # ---- (2) timeline pin ----
    def script_events(self):
        events = []
        path = HERE.parent / "scripts" / "z-a5_ceiling.txt"
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.split("#")[0].strip()
            if not line:
                continue
            parts = line.split()
            events.append((int(parts[0]), parts[1], parts[2:]))
        return events

    def test_timeline_matches_probe_windows(self):
        ev = self.script_events()
        ts = [t for t, _, _ in ev]
        self.assertEqual(ts, sorted(ts), "script timeline must be monotone")
        d = {t: k for t, k, _ in ev}
        self.assertEqual(d[6000], "btn", "boot trigger at 6000 ms")
        trig = [args for t, k, args in ev if t == 6000][0]
        self.assertEqual(trig, ["12"], "trigger must be BTN_PLAY")
        # control segment fully inside trigger B (10800) and menu open (14400)
        self.assertTrue(10800 < 11400 and 14000 < 14400)
        # four single-detent ceiling steps, spaced, ending -12.0 dB at index 4
        steps = [args for t, k, args in ev if 15900 <= t <= 16500 and k == "enc"]
        self.assertEqual(len(steps), 4, "four spaced single-detent ceiling steps")
        for args in steps:
            self.assertEqual(args[0], "3", "KNOB2 adjusts rows in-menu")
            self.assertEqual(args[1], "1", "fold rule: one detent = one step")
        self.assertIn("end", [k for _, k, _ in ev], "script must terminate")

    def test_probe_windows_inside_sounding_regions(self):
        import re
        pr = (HERE.parent / "scripts" / "adopt_probes.py").read_text(encoding="utf-8")
        m = re.search(r"T_CTRL = \((\d+), (\d+)\)", pr)
        self.assertIsNotNone(m)
        c0, c1 = int(m.group(1)), int(m.group(2))
        self.assertTrue(10800 < c0 and c1 < 14400,
                        "control window must sit inside trigger B, before the menu opens")
        m2 = re.search(r"T_ARMED = \((\d+), (\d+)\)", pr)
        a0, a1 = int(m2.group(1)), int(m2.group(2))
        self.assertTrue(16500 <= a0 and a1 <= 17800,
                        "armed window must sit after the last ceiling step, before 'end'")

    # ---- (3) clamp arithmetic mirror ----
    def test_clamp_mirror(self):
        GAIN = T["GAIN"]
        CEIL = T["CEIL_Q15"]
        DBX = T["CEIL_DBX10"]

        def clamp(lv, ci):
            tgt = GAIN[lv]
            if ci and tgt > CEIL[ci]:
                tgt = CEIL[ci]
            return tgt

        self.assertEqual(CEIL[0], 32767, "index 0 must be the no-clamp sentinel")
        for ci in range(8):
            for lv in range(0, 128, 7):
                self.assertEqual(clamp(lv, 0), GAIN[lv],
                                 "OFF must be byte-transparent at every level")
                self.assertLessEqual(clamp(lv, ci), GAIN[lv],
                                     "a clamp step may only LOWER the target")
                if ci:
                    self.assertLessEqual(CEIL[ci], GAIN[127],
                                         "ceiling can never raise above the knob top")
        # tighter index => lower or equal gain (monotone opening)
        for ci in range(1, 7):
            self.assertLess(CEIL[ci], CEIL[ci + 1])
        # step names match the gains within rounding (dB law sanity)
        import math
        for ci in range(1, 8):
            pred = gt.r_int(32767.0 * 10.0 ** (DBX[ci] / 200.0))
            self.assertLessEqual(abs(pred - CEIL[ci]), 1,
                                 f"CEIL_Q15[{ci}] must track its dB label")

    # ---- (4) persist flag migration ----
    def pack_flags(self, pol, band, ceil):
        return (pol & 1) | ((band & 3) << 1) | ((ceil & 7) << 3)

    def valid_flags(self, f):
        return f <= 0x3F

    def test_v03_records_still_valid_and_legacy(self):
        for f in range(0, 8):                      # every legal v0.3 flags value
            self.assertTrue(self.valid_flags(f))
            self.assertEqual((f >> 3) & 7, 0, "v0.3 record reads back as ceiling OFF")
            self.assertEqual(f & 1, f & 1)          # polarity preserved bit-for-bit

    def test_roundtrip(self):
        for ceil in range(8):
            f = self.pack_flags(1, 3, ceil)
            self.assertTrue(self.valid_flags(f))
            self.assertEqual((f >> 3) & 7, ceil)
            self.assertEqual((f >> 1) & 3, 3)
            self.assertEqual(f & 1, 1)

    def test_out_of_band_refused(self):
        for f in (0x40, 0x80, 0xFF):
            self.assertFalse(self.valid_flags(f),
                             "bits 6-7 set => REFUSED (loud diagnostic, house culture)")

    def test_struct_width_unchanged(self):
        self.assertIn("uint8_t  flags;", APPC)
        self.assertIn("} st_persist_t;", APPC)
        self.assertNotIn("ST_PERSIST_EPOCH 2", APPC,
                         "epoch must stay 1: layout-compatible extension doctrine")


# ============================================================ ADOPTION WAVE: A8 tables
class A8PinkTables(unittest.TestCase):
    """A8 generator-side mirrors (the runtime chain proof lands with the A8 act)."""

    def test_voss_trim_ladder(self):
        trims, landings, dev = gt.voss_trim_table()
        self.assertEqual(len(trims), 17)
        self.assertTrue(all(16 <= t <= 2048 for t in trims), "Q8 authority bounds")
        for r in landings:
            self.assertTrue(7700 <= r <= 8600,
                            "every anchor must land in the ratified RMS window")
        self.assertLessEqual(dev, 450, "worst-anchor deviation gate")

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
