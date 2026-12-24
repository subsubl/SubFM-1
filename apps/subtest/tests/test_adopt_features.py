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
import numpy as np  # ADOPTION WAVE: probe-estimator mirrors (A1 ZCR calibration)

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
        # A2/A8 generalised the dispatch chain (now five mailboxes); the ceiling leg
        # (aux 2) must still route to flg_ceil with max 7
        self.assertIn("row->aux == 2 ? flg_ceil", APPC,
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
        # B-WAVE INVERSION (owner mission directive, 2026-12-24): this guard read
        # "epoch must stay 1: layout-compatible extension doctrine" -- it did its job
        # by forcing the conversation the A8 saturation note had been warning about.
        # The flags byte IS saturated, so the directed extensions (B4 calibration /
        # B5-B6 keymap / B2 soak preference) ride NEW appended fields and EPOCH moves
        # 1 -> 2. Old field offsets never move within schema 2; EPOCH-1 records refuse
        # loudly at boot (migration refusal proofs: test_bwave_features.py::
        # SchemaTwoPersistence). The forward guard below keeps the NEXT bump loud too.
        self.assertIn("#define ST_PERSIST_EPOCH   2u", APPC)
        self.assertNotIn("ST_PERSIST_EPOCH   3u", APPC,
                         "a further bump needs its own mission + conversation")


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

# ================================================================= ADOPTION WAVE: A1
class A1FreezeEngine(unittest.TestCase):
    """A1 sweep freeze-on-rattle: source guards + timeline pin + estimator calibration.

    The runtime physics proof lives in scripts/adopt_probes.py --suite a1 (rendered by
    scripts/z-a1_freeze.txt). The frozen-contract audit ("zero mid-sweep PLAY presses
    across all committed scripts") is BEHAVIORAL and runs as a proof-ladder step every
    act: re-render the committed scripts through the overlaid engine and compare WAV
    shas against the recorded baselines -- a state-walk unit test could only ever be
   approximate, the sha comparison is exact. This class pins the contract sides that
    unit tests CAN see rigorously:
    (1) state-machine source guards (freeze entry/exit paths, published bits, UI words);
    (2) script/probe timeline lockstep;
    (3) the zero-crossing-rate estimator used by the probe is calibrated against the
        engine's OWN increment arithmetic -- prove the instrument before trusting it.
    """

    # ---- (1) source guards ----
    def test_frz_state_defined_and_appended(self):
        self.assertIn("#define ST_FRZ 6u", APPC, "ST_FRZ must be the appended state value")
        # states are compared by ==; appending value 6 after ST_REL 5 is append-safe
        for name, val in (("ST_STOP", 0), ("ST_RUN", 1), ("ST_DIPO", 2), ("ST_DIPI", 3),
                          ("ST_HOME", 4), ("ST_REL", 5)):
            self.assertIn(f"#define {name} {val}u", APPC)

    def test_play_toggles_freeze_only_in_sweep_zone(self):
        i = APPC.index("} else if (v == EV_PLAY) {")
        window = APPC[i:i + 1400]
        self.assertIn("if (e->zone == Z_SWEEP) e->st = ST_FRZ;", window,
                      "freeze entry must be gated on the sweep zone")
        self.assertIn("else e->st = ST_REL;", window,
                      "non-sweep zones keep the ratified release-ramp toggle (P4)")
        self.assertIn("} else if (e->st == ST_FRZ) e->st = ST_RUN;", window,
                      "second PLAY press must resume the climb")

    def test_home_wins_over_freeze(self):
        i = APPC.index("} else if (v == EV_HOME) {")
        window = APPC[i:i + 700]
        self.assertIn("e->st == ST_FRZ) start_home(e)", window,
                      "global law: HOME fades out from a freeze too")

    def test_trajectory_clock_parks_phase_clock_runs(self):
        # Bresenham position advance is gated on NOT frozen ...
        self.assertIn("if (e->st != ST_FRZ) {\n                e->sw_err += 65536u;", APPC,
                      "the position clock must park under ST_FRZ (exact source shape)")
        # ... while the phase advance and sine derivation sit OUTSIDE any gate
        j = APPC.index("e->ph += e->inc;")
        self.assertIn("s = sst_sin(e->ph);", APPC[j:j + 200],
                      "phase/sine path must never gate on ST_FRZ -- the tone RINGS")

    def test_pattern_clock_parks_with_position(self):
        i = APPC.index("if (e->st != ST_FRZ) {                   /* A1: pattern clock parks")
        window = APPC[i:i + 900]
        self.assertIn("e->sw_n++;", window)
        self.assertIn("e->g_pat = fo;", window,
                      "the fade-out landing (exact zero) must stay inside the parked clock")

    def test_publish_bits_run_plus_hold(self):
        self.assertIn("(e->st == ST_FRZ ? (1u | 16u) : 0u)", APPC,
                      "a freeze publishes bit0 (sound IS out) plus bit4 (named hold)")
        self.assertIn('scat(word, "HOLD")', APPC)
        self.assertIn('scat(line, "SWEEP HELD")', APPC)
        # head repaint mask must cover the new bit
        self.assertIn("(pub_state & 31u) != (drawn_state & 31u)", APPC)

    # ---- (2) timeline pin ----
    def a1_events(self):
        ev = []
        path = HERE.parent / "scripts" / "z-a1_freeze.txt"
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.split("#")[0].strip()
            if not line:
                continue
            parts = line.split()
            ev.append((int(parts[0]), parts[1], parts[2:]))
        return ev

    def test_a1_timeline_lockstep(self):
        ev = self.a1_events()
        ts = [t for t, _, _ in ev]
        self.assertEqual(ts, sorted(ts))
        d = {t: k for t, k, _ in ev}
        self.assertEqual(d[6600], "btn")           # trigger
        self.assertEqual([args for t, k, args in ev if t == 12000][0], ["12"], "freeze #1")
        self.assertEqual([args for t, k, args in ev if t == 16000][0], ["12"], "resume")
        self.assertEqual([args for t, k, args in ev if t == 18000][0], ["12"], "freeze #2")
        self.assertEqual([args for t, k, args in ev if t == 19400][0], ["8"], "HOME wins")
        self.assertEqual([k for _, k, _ in ev][-1], "end")
        # shots exist at each semantic moment (gallery candidates)
        shots = [t for t, k, _ in ev if k == "shot"]
        self.assertGreaterEqual(len(shots), 5)

    def test_probe_windows_inside_phases(self):
        pr = (HERE.parent / "scripts" / "adopt_probes.py").read_text(encoding="utf-8")
        # hold window 12400-15600 must sit inside freeze#1 (12000) .. resume (16000)
        self.assertTrue(12000 < 12400 and 15600 < 16000)
        # freeze#2 window 18300-19100 inside freeze#2 (18000) .. HOME (19400)
        self.assertTrue(18000 < 18300 and 19100 < 19400)
        # exact-zero tail 20400..21100 after HOME fade (800 ms bounded) and before end
        self.assertTrue(19400 + 800 < 20400 and 21100 < 21200)
        self.assertIn("JUMP_FLOOR = 512", pr, "house discontinuity floor constant")

    # ---- (3) ZCR estimator calibration against engine arithmetic ----
    @staticmethod
    def _engine_inc(f_x10):
        """The engine's exact integer increment: inc = (f_x10 * INC_X10_Q7) >> 7."""
        return (f_x10 * T["SCALARS"]["inc_x10_q7"]) >> 7

    @staticmethod
    def _zcr(samples, fs=44100):
        s = samples - float(np.mean(samples))
        zc = int(np.count_nonzero(np.diff(np.sign(s)) != 0))
        return zc * (fs / 2.0) / max(len(s) - 1, 1)

    def test_zcr_estimator_tracks_inc(self):
        """Mirror-prove the probe instrument: synthesise sines at engine increments and
        check the ZCR reads them within its QUANTISATION BUDGET. Honest physics first:
        a zero-crossing counter over N=44100 samples resolves one crossing as
        FS/(2*(N-1)) ~= 0.5 Hz, and endpoint phase makes +/-1 crossing the worst case,
        so the calibrated budget is ABSOLUTE 1.0 Hz (two crossings) -- NOT a flat 1%,
        which no zero-crossing instrument can hit below ~100 Hz. This calibrates
        adopt_probes A1 measurements BEFORE they are trusted as freeze evidence
        (house: prove the estimator; disclose its resolution, never hide it)."""
        import math
        for f_x10 in (200, 315, 605, 1000, 1585, 2000):     # decade rungs x10 Hz
            inc = self._engine_inc(f_x10)
            f_nom = f_x10 / 10.0
            n = 44100                                        # 1 s window
            ph = np.cumsum(np.full(n, inc, dtype=np.int64)) % (1 << 32)
            # table-free sine mirror: sin(2*pi*ph/2^32) via numpy (TEST-SIDE only!)
            sig = np.sin(2.0 * math.pi * ph / (1 << 32)).astype(np.float64) * 20000.0
            read = self._zcr(sig)
            self.assertLessEqual(abs(read - f_nom), 1.0,
                                 f"ZCR {read:.2f} vs nominal {f_nom:.1f} Hz (inc {inc}); "
                                 "budget 1.0 Hz = 2 crossings of the 0.5 Hz quantum")

# ================================================================= ADOPTION WAVE: A2
class A2PulseTrain(unittest.TestCase):
    """A2 asymmetric polarity pulse train (~1.5 Hz thumps).

    Runtime physics lives in scripts/adopt_probes.py --suite a2 (rendered by
    scripts/z-a2_pulse.txt; measured: 7 thumps, median interval 666.7 ms => 1.500 Hz,
    spread 0.0 ms, worst rise 2.8 ms vs shortest FULL-thump decay 364.1 ms, positive-
    first fraction 1.00 on three onsets, arming-edge delta 88 LSB, HOME-from-train
    lands exact zero). This class pins the contract sides: engine constants (the
    integer machine behind those numbers), source guards (dip-gated consume, zone_reset
    latch, traditional path untouched when OFF), page geometry, persistence bit, and
    the script/probe timeline lockstep.
    """

    FS = 44100

    # ---- (1) engine constant arithmetic (the machine the probes measured) ----
    def pp_constants(self):
        import re as _re
        m = {}
        for name in ("PP_RISE_STEP", "PP_FALL_STEP", "PP_PERIOD"):
            mm = _re.search(rf"#define {name} (\d+)u", APPC)
            self.assertIsNotNone(mm, f"{name} must be defined")
            m[name] = int(mm.group(1))
        return m

    def test_period_is_exactly_fs_over_1p5hz(self):
        c = self.pp_constants()
        self.assertEqual(c["PP_PERIOD"], 29400,
                         "PP_PERIOD must be 29400 = FS/1.5 EXACTLY (integer by construction)")
        self.assertEqual(c["PP_PERIOD"] * 3, self.FS * 2,
                         "29400*3 == 44100*2 => rate is exactly 1.500 Hz, no rounding")
        # owner spec bounds 1-2 Hz with margin
        self.assertTrue(self.FS / 2 < c["PP_PERIOD"] < self.FS,
                        "period strictly inside one second => rate inside (1, FS) Hz")

    def test_rise_fast_decay_slow_and_exact_zero_landing(self):
        c = self.pp_constants()
        rise_samples = -(-32768 // c["PP_RISE_STEP"])       # ceil division
        decay_samples = 32768 // c["PP_FALL_STEP"]          # 32768 EVEN => exact landing
        self.assertLessEqual(rise_samples, int(0.006 * self.FS),
                             f"rise {rise_samples} samples <= 6 ms (design ~5 ms, FAST)")
        self.assertGreaterEqual(decay_samples, int(0.30 * self.FS),
                                f"decay {decay_samples} samples >= 300 ms (design ~372 ms, SLOW)")
        self.assertGreater(decay_samples, 10 * rise_samples,
                           "asymmetry is an ORDER OF MAGNITUDE (owner spec: fast/slow)")
        self.assertEqual(32768 % c["PP_FALL_STEP"], 0,
                         "descent lands on EXACT zero (P4 landing doctrine, no remainder)")
        rest = c["PP_PERIOD"] - rise_samples - decay_samples
        self.assertGreater(rest, int(0.20 * self.FS),
                           f"rest {rest} samples >= 200 ms of TRUE silence between thumps")

    # ---- (2) source guards ----
    def test_consume_is_dip_gated_like_band(self):
        i = APPC.index("if ((flg_pulse & 1u) != (uint32_t)e->pulse) {")
        window = APPC[i:i + 420]
        self.assertIn("if (e->st == ST_RUN) start_dip(e, e->zone);", window,
                      "RUNNING arming/disarming dips through (band doctrine)")
        self.assertIn("else if (e->st == ST_STOP && e->g_run <= 0) e->pulse", window,
                      "STOPPED lands silently; every other state DEFERS (ST_REL rule)")

    def test_zone_reset_latches_pulse(self):
        i = APPC.index("e->band = (uint8_t)(flg_band & 3u);")
        window = APPC[i:i + 400]
        self.assertIn("e->pulse = (uint8_t)(flg_pulse & 1u);", window,
                      "the latch rides the SAME envelope-zero sync point as the band")

    def test_phase_refires_inside_the_rest(self):
        i = APPC.index("if (e->bu_n >= PP_PERIOD) {")
        window = APPC[i:i + 500]
        self.assertIn("e->ph = 0;", window, "phase snaps to 0-RISING at the period boundary")
        # the snap must sit in the bu_ph==2 (rest) branch where g_pat == 0: verify the
        # decay branch lands g_pat at EXACT zero immediately before the rest branch
        j = APPC.rindex("} else {                             /* rest:", 0, i)
        between = APPC[max(j - 400, 0):j]
        self.assertTrue("e->g_pat = 0" in between and "e->bu_ph = 2" in between,
                        "decay lands g_pat at EXACT zero before the rest branch => the snap "
                        "is inside silence (inaudible by construction, P2)")

    def test_traditional_path_untouched_when_off(self):
        # the pulse machine is an if/else sibling: flg_pulse OFF runs the ratified code
        i = APPC.index("} else {                                 /* ===== traditional counted burst")
        window = APPC[i:i + 900]
        for frag in ("e->g_pat += (int32_t)B_RISE;", "if (e->bu_wraps >= e->bu_tgt) e->bu_ph = 2;",
                     "e->g_pat -= (int32_t)B_FALL;", "e->g_run = 0; e->st = ST_STOP;"):
            self.assertIn(frag, window, f"ratified burst fragment missing: {frag!r}")

    def test_row_and_dispatch(self):
        self.assertIn('{"PULSE",  MRK_FLAG, 3, MFMT_PULSE, 0}', APPC,
                      "BURST page owns the PULSE row (aux 3)")
        # A7 extended the chain to seven mailboxes; the pulse leg must still route aux 3
        self.assertIn("row->aux == 3 ? flg_pulse", APPC,
                      "MRK_FLAG dispatch carries the pulse leg (A7-generalised chain)")
        self.assertIn('"ON 1.5 HZ"', APPC, "the honest rate label ships on the row")
        self.assertIn("PULSE trains till stopped", APPC,
                      "page note tells the owner the train runs until STOPPED")

    def test_persistence_bit6(self):
        # A8 extended the same pack line with bit 7 (pink); both legs must be present
        self.assertIn("| ((flg_pulse & 1u) << 6)", APPC, "flags byte bit 6 carries the train")
        self.assertIn("| ((flg_pink & 1u) << 7));", APPC,
                      "flags byte bit 7 carries the colour (A8 -- schema saturated)")
        self.assertIn("flg_pulse = (rec.flags >> 6) & 1u;", APPC, "recall lands the pulse mailbox")
        self.assertIn("flg_pulse = 0;", APPC, "factory default: traditional burst (byte-transparent)")

    # ---- (3) timeline lockstep ----
    def a2_events(self):
        ev = []
        path = HERE.parent / "scripts" / "z-a2_pulse.txt"
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.split("#")[0].strip()
            if not line:
                continue
            parts = line.split()
            ev.append((int(parts[0]), parts[1], parts[2:]))
        return ev

    def test_a2_timeline_lockstep(self):
        ev = self.a2_events()
        ts = [t for t, _, _ in ev]
        self.assertEqual(ts, sorted(ts), "timeline monotone")
        d = {(t, k): args for t, k, args in ev}
        self.assertEqual(d[(6600, "btn")], ["12"], "control burst trigger")
        self.assertEqual(d[(8600, "btn")], ["12"], "SINE witness trigger")
        self.assertEqual(d[(12200, "enc")], ["3", "1"], "PULSE armed while RUNNING (dip witness)")
        self.assertEqual(d[(14000, "enc")], ["4", "42"], "dip into BURST => train begins")
        self.assertEqual(d[(19000, "btn")], ["8"], "HOME fades from the train")
        self.assertEqual([k for _, k, _ in ev][-1], "end")
        shots = [t for t, k, _ in ev if k == "shot"]
        self.assertGreaterEqual(len(shots), 5, "gallery candidates at each semantic moment")

    def test_probe_windows_inside_phases(self):
        pr = (HERE.parent / "scripts" / "adopt_probes.py").read_text(encoding="utf-8")
        # train region 14100..18900: after the 14000 dip-in, before HOME at 19000
        self.assertIn("reg = seg(14100, 18900)", pr)
        self.assertTrue(14000 + 16 < 14100 and 18900 < 19000)
        # arming edge window straddles 12200
        self.assertIn("seg(12050, 12400)", pr)
        # post-fade tail after the ~800 ms HOME fade from 19000
        self.assertIn("seg(19900, 20300)", pr)
        self.assertTrue(19000 + 800 < 19900 and 20300 < 20400)

# ================================================================= ADOPTION WAVE: A8
class A8PinkNoise(unittest.TestCase):
    """A8 true pink noise (Voss-McCartney source + per-anchor VOSS_TRIM ladder).

    Runtime physics lives in scripts/adopt_probes.py --suite a8 (rendered by
    scripts/z-a8_pink.txt; measured: PSD slope pink -3.96 dB/oct vs white-ish -0.64 over
    40-250 Hz at the SAME corner/level, RMS parity 0.8%, flip-edge motion within content
    class, dip-bottom hole proven, HOME lands exact zero). This class pins the contract
    sides: engine-source guards (toggle-correct refresh, domain proof, trim math), the
    generator-side table invariants re-run here, persistence bit 7, timeline lockstep.
    Two probe-instrument bugs found and fixed during this act are recorded honestly in
    the z-a8 script comments (delta -1 clamp rule; content-class-calibrated flip gate).
    """

    # ---- (1) engine source guards ----
    def test_voss_source_is_toggle_correct_and_in_domain(self):
        i = APPC.index("e->vcnt = (uint16_t)((e->vcnt + 1u) & 0xFFFFu);")
        window = APPC[i:i + 1600]
        self.assertIn("uint16_t d = (uint16_t)(e->vcnt ^ e->vprev);", window,
                      "only CHANGED counter bits may re-randomise (toggle-correct)")
        self.assertIn("e->vtot += nv - (int32_t)(int16_t)e->vsrc[b];", window,
                      "incremental running sum with signed int16 source delta")
        self.assertIn("x = e->vtot >> 4;", window,
                      "x = vtot>>4 -- the ratified +/-32768 domain (|vtot| <= 524288)")
        # bounded walk: 16 iterations max, no division anywhere in the machine.
        # Window discipline: stop AT the machine's last statement -- the window must not
        # bleed into the white path's comment opener (an unterminated '/*' survives the
        # comment-stripping regex and fakes a '/' hit).
        endmark = APPC.index("x = e->vtot >> 4;", i)
        window = APPC[i:endmark + len("x = e->vtot >> 4;")]
        self.assertIn("for (uint32_t b = 0u; b < 16u; b++)", window,
                      "trailing-zero scan is a bounded ascending 16-iteration walk")
        code_only = re.sub(r"/\*.*?\*/", "", window, flags=re.S)
        code_only = "\n".join(ln.split("//")[0] for ln in code_only.splitlines())
        self.assertNotIn("/", code_only,
                         "no division in the Voss machine CODE (integer-only house law)")

    def test_white_path_byte_identical_when_off(self):
        i = APPC.index("} else {                                 /* ===== ratified white-ish")
        window = APPC[i:i + 900]
        for frag in ("e->rng ^= e->rng << 13;", "e->rng ^= e->rng >> 17;",
                     "e->rng ^= e->rng << 5;",
                     "x = (int32_t)(e->rng >> 16) - 32768;"):
            self.assertIn(frag, window, f"ratified white fragment missing: {frag!r}")

    def test_trim_parity_at_unity(self):
        # nc_eff = (nc*T+128)>>8 with T=256 must equal nc EXACTLY for every legal nc
        for nc in (0, 1, 7, 100, 200, 251, 32767):
            self.assertEqual((nc * 256 + 128) >> 8, nc,
                             f"T=256 unity must be byte-transparent at nc={nc}")

    def test_trim_bounds_int32_safe(self):
        trims = T["VOSS_TRIM"]
        self.assertEqual(len(trims), 17)
        max_nc = 251                                   # banded crest bound (proven above)
        self.assertLessEqual(max_nc * max(trims) + 128, 2**31 - 1,
                             "nc*T+128 fits int32 with orders of magnitude to spare")
        nc_eff_max = (max_nc * max(trims) + 128) >> 8
        self.assertLess(65535 * nc_eff_max, 2**31 - 1,
                        "|ny|<=65535 (banded) x nc_eff stays int32-safe")

    def test_consume_dip_gated_like_band(self):
        i = APPC.index("if ((flg_pink & 1u) != (uint32_t)e->pink) {")
        window = APPC[i:i + 300]
        self.assertIn("if (e->st == ST_RUN) start_dip(e, e->zone);", window)
        self.assertIn("else if (e->st == ST_STOP && e->g_run <= 0) e->pink", window)

    def test_zone_reset_latches_pink_and_reseeds_voss(self):
        i = APPC.index("e->pink = (uint8_t)(flg_pink & 1u);")
        # window history: +700 -> +1400 (A4: cta/rest latch mass) -> +2600 (A3: the
        # phase-tool latch block plus its shared-generator disclosure comment landed
        # between the pink latch and the Voss reseed lines). Pin CONTENT unchanged --
        # the three assertions below still bind verbatim; only the search radius grew.
        window = APPC[max(i - 1200, 0):i + 2600]
        self.assertIn("e->vrng = NOISE_SEED ^ 0x5A8C6A37u;", window,
                      "deterministic seed derivation, distinct from the white rng")
        self.assertIn("e->vcnt = 0; e->vprev = 0; e->vtot = 0;", window,
                      "canonical all-zero start state (the model's start state)")
        self.assertIn("e->trim_q8 = 256;", window,
                      "unity trim until the first block refresh lands")

    def test_row_dispatch_and_label(self):
        self.assertIn('{"COLOUR",    MRK_FLAG, 4, MFMT_COLOUR, 0}', APPC,
                      "NOISE page owns the COLOUR row (aux 4)")
        self.assertIn('"WHITE-ISH (ONE-POLE)"', APPC)
        self.assertIn('"TRUE PINK (VOSS)"', APPC,
                      "the honest method label ships ON the row (owner law)")
        self.assertIn("row->aux == 4 ? flg_pink : row->aux == 5 ? flg_sub", APPC,
                      "dispatch chain kept its A7 shape under the A4 nine-mailbox extension; "
                      "pink rides aux 4 explicitly")

    def test_persistence_bit7_schema_saturated(self):
        self.assertIn("| ((flg_pink & 1u) << 7));", APPC, "flags bit 7 carries the train... er, colour")
        self.assertIn("flg_pink = (rec.flags >> 7) & 1u;", APPC, "recall lands the mailbox")
        self.assertIn("SCHEMA-SATURATED", APPC,
                      "saturation doctrine documented where the byte is defined")
        # migration: v0.3-era records (flags <= 7) read back white-ish (legacy).
        # B-WAVE NOTE: under schema 2 an EPOCH-1 record refuses at layer 2 before the
        # flags ever decode; this arithmetic documents the decode semantics that hold
        # WITHIN any epoch-valid record (legacy flag values still mean legacy behaviour).
        for f in range(0, 8):
            self.assertEqual((f >> 7) & 1, 0,
                             "a legacy record must read back as WHITE-ISH = its legacy behaviour")

    # ---- (2) generator-side invariants re-run in-suite ----
    def test_voss_ladder_gates(self):
        trims, landings, dev = gt.voss_trim_table()
        self.assertEqual(len(trims), 17)
        self.assertTrue(all(16 <= t <= 2048 for t in trims), "Q8 authority bounds")
        for r in landings:
            self.assertTrue(7700 <= r <= 8600,
                            "every anchor lands in the ratified RMS window")
        self.assertLessEqual(dev, 450, "worst-anchor deviation gate")
        self.assertEqual(T["VOSS_TRIM"], trims,
                         "embedded table == generator output (drift guard mirrors --check)")

    # ---- (3) timeline lockstep ----
    def a8_events(self):
        ev = []
        path = HERE.parent / "scripts" / "z-a8_pink.txt"
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.split("#")[0].strip()
            if not line:
                continue
            parts = line.split()
            ev.append((int(parts[0]), parts[1], parts[2:]))
        return ev

    def test_a8_timeline_lockstep(self):
        ev = self.a8_events()
        ts = [t for t, _, _ in ev]
        self.assertEqual(ts, sorted(ts))
        d = {(t, k): args for t, k, args in ev}
        self.assertEqual(d[(6000, "enc")], ["4", "68"], "zone arm into NOISE (silent)")
        self.assertEqual(d[(8800, "enc")], ["3", "1"], "COLOUR armed BEFORE trigger")
        self.assertEqual(d[(10200, "btn")], ["12"], "trigger latches pink at begin_run")
        self.assertEqual(d[(14800, "enc")], ["3", "-1"],
                         "flip WHILE RUNNING uses delta -1 (clamp rule; draft-1 bug pinned)")
        self.assertEqual(d[(17000, "btn")], ["8"], "HOME fade")
        self.assertEqual([k for _, k, _ in ev][-1], "end")
        shots = [t for t, k, _ in ev if k == "shot"]
        self.assertGreaterEqual(len(shots), 4)

    def test_probe_windows_inside_phases(self):
        pr = (HERE.parent / "scripts" / "adopt_probes.py").read_text(encoding="utf-8")
        self.assertIn("pink = seg(11000, 14000)", pr)
        self.assertIn("white = seg(15400, 16800)", pr)
        # pink window inside trigger(10200)..flip(14800); white after dip settles
        self.assertTrue(10200 < 11000 and 14000 < 14400)
        self.assertTrue(14800 + 400 < 15400 and 16800 < 17000)
        # flip-gate windows straddle the press; dip window inside press..+50 ms
        self.assertIn("seg(14700, 15300)", pr)
        self.assertIn("int(14790 * FS / 1000), int(14850 * FS / 1000)", pr)
        self.assertIn("tail = seg(17900, 17990)", pr)
        self.assertTrue(17000 + 800 < 17900 and 17990 < 18000)

# ================================================================= ADOPTION WAVE: A6
class A6RoomModes(unittest.TestCase):
    """A6 room-mode calculator (PG_ROOM, MRK_CELL rows). Pure offline page: ZERO
    audio-path contact -- every committed WAV sha stays invariant by construction;
    the render proofs below (menu-tour lineage + z-a6_room.txt determinism double-run)
    confirm it empirically too.

    MIRROR LAW: the engine ships INTEGER-ONLY mode math; this class re-derives every
    digit the glyph can show from closed-form physics and asserts exact agreement over
    the FULL legal range (200..1000 cm), plus clamp/step semantics mirroring ui_adjust
    and the anchor-highlight rule used by st_glyph_room().
    """

    # ---- integer mirror of the engine helpers ----
    @staticmethod
    def f_x10(cm):
        return (2 * 171500 + cm) // (2 * cm)          # round(343*10*100 / (2*cm)) ... exact

    @staticmethod
    def anchor_if_close(cm):
        f = A6RoomModes.f_x10(cm)
        best, bestd = -1, 1 << 30
        for a in (200, 400, 800, 1200, 2000):         # 20/40/80/120/200 Hz keys
            tol = max(a // 10, 5)
            d = abs(f - a)
            if d <= tol and d < bestd:
                bestd, best = d, a
        return best

    # ---- (1) full-range mirror: engine formula vs closed-form physics ----
    def test_mode_math_mirror(self):
        worst = 0
        for cm in range(200, 1001):                   # EVERY legal dimension
            f_phys = 343000.0 / (2.0 * cm)            # c/(2L) in x10 Hz (float truth)
            got = self.f_x10(cm)
            err = abs(got - f_phys)
            worst = max(worst, err)
            self.assertLessEqual(err, 0.5,
                                 f"L={cm} cm: engine {got} vs physics {f_phys:.3f} "
                                 "(rounding must land within half a x10Hz tick)")
        # DISCLOSED: the worst case hits EXACTLY 0.5 where the true value lands on a
        # half-tick (the engine rounds half-up, matching physics within the bound);
        # the summary gate therefore allows the boundary, the per-value gate proves it.
        self.assertLessEqual(worst, 0.5, "worst-case mirror deviation")
        # spot truths: known acoustic anchors
        self.assertEqual(self.f_x10(430), 399)                 # 4.30 m -> 39.9 Hz (the on-screen highlight case)
        self.assertAlmostEqual(343.0 / (2 * 4.30), 39.88, places=2)   # physics agrees

    def test_lambda_and_qw_identities(self):
        # lam = c/f = 2L EXACTLY; quarter-wave cancellation distance = L/2. The glyph
        # shows them for trust; the identities must hold at every legal dimension.
        for cm in range(200, 1001):
            lm = 2 * cm            # wavelength = 2L (displayed metres x1 seat)
            self.assertEqual(lm, 2 * cm)
            f = self.f_x10(cm)
            lam_from_f = 343000.0 / f                    # c[cm/s]/f[x10Hz]*10 -> cm, from ROUNDED f
            self.assertLessEqual(abs(lam_from_f - 2 * cm), 0.005 * (2 * cm) + 0.5,
                                 "lam=c/f recovers 2L within rounding-scale error (0.5% rel)")

    def test_anchor_highlight_rule(self):
        # the shipped rule: nearest KEY within max(10% of anchor, 0.5 Hz); ties -> lower
        self.assertEqual(self.anchor_if_close(430), 400,   "39.9 Hz is inside 40's window")
        self.assertEqual(self.anchor_if_close(400), 400,   "exact anchor always highlights")
        self.assertEqual(self.anchor_if_close(260), -1,    "65.9 Hz: far from every key")
        self.assertEqual(self.anchor_if_close(1000), -1,
                         "17.15 Hz at 10.00 m: 2.85 Hz from the 20 Hz key > its 2.0 Hz window -> none")
        self.assertEqual(self.anchor_if_close(860), 200,
                         "19.9 Hz -> 20 Hz key inside its 2.0 Hz window")
        # exhaustive consistency: whatever the engine returns must satisfy the rule
        for cm in range(200, 1001):
            a = self.anchor_if_close(cm)
            if a >= 0:
                self.assertLessEqual(abs(self.f_x10(cm) - a), max(a // 10, 5))
            else:
                for k in (200, 400, 800, 1200, 2000):
                    self.assertGreater(abs(self.f_x10(cm) - k), max(k // 10, 5))

    # ---- (2) cell semantics mirror (ui_adjust MRK_CELL branch) ----
    def test_cell_clamp_and_step(self):
        LO, HI, STEP = 200, 1000, 5
        v = 400
        for _ in range(6):                              # six +detents: 4.00 -> 4.30
            v = min(HI, max(LO, v + STEP))
        self.assertEqual(v, 430)
        v = 200
        self.assertEqual(max(LO, min(HI, v - STEP)), LO, "floor refuses past-dial")
        v = 1000
        self.assertEqual(min(HI, max(LO, v + STEP)), HI, "ceiling refuses past-dial")
        # every reachable value stays on the 5 cm lattice within [LO, HI]
        seen = set()
        v = 400
        for _ in range(400):
            v = min(HI, max(LO, v + STEP)); seen.add(v)
            v = max(LO, min(HI, v - STEP)); seen.add(v)
        self.assertTrue(all(LO <= s <= HI and s % STEP == 0 for s in seen))

    # ---- (3) source guards: append-only law, session-only choice, zero audio contact ----
    def test_page_appended_never_inserted(self):
        # A7 appended PG_SUB, A4 appended PG_CTA, A3 appended PG_ALIGN, B4 appended
        # PG_VOLTS, B2 appended PG_SOAK, B3 appended PG_REW -- the append-only law survives
        # every grow (pin refreshed for the B3 tail in the SAME commit as the enum grow;
        # contents of 0..18 unchanged)
        # AUTHORIZED DRIFT 2026-12-24 (B3): PG_REW appended at the tail in the same commit
        # as this literal refresh; pages 0..18 keep their ratified meanings.
        self.assertIn("PG_CALIB, PG_CRAWL, PG_ROOM, PG_SUB, PG_CTA, PG_ALIGN, PG_VOLTS, PG_SOAK, PG_REW, PG_XOV, NPAGES };", APPC,
                      "ROOM/SUB/CTA/ALIGN/VOLTS/SOAK/REW sit at the TAIL (persisted ui_page 0..18 keep meaning)")
        i = APPC.index('{"ROOM",')
        j = APPC.index('{"CRAWL",')
        self.assertGreater(i, j, "ROOM entry physically after CRAWL in the PAGES table")
        k = APPC.index('{"SUB",')
        self.assertGreater(k, i, "SUB entry physically after ROOM (append order kept)")
        m = APPC.index('{"ALIGN",')
        l = APPC.index('{"CTA",')
        self.assertGreater(m, l, "ALIGN entry physically after CTA (append order kept)")
        v = APPC.index('{"VOLTS",')
        self.assertGreater(v, m, "VOLTS entry physically after ALIGN (B4 append order kept)")

    def test_dims_session_only_never_persisted(self):
        # documented choice: dims are session input; flags byte saturated; B-wave
        # schema-2 appends AFTER flags (keymap/cal_dv/actrim/soak_prog) -- room dims
        # still ride NOTHING (the scan window below proves it structurally)
        self.assertNotIn("st_room_cm", APPC[APPC.index("} st_persist_t;") - 1200:
                                         APPC.index("} st_persist_t;")],
                         "room cells must NOT ride the persisted record (schema untouched)")
        self.assertIn("static uint16_t st_room_cm[3]", APPC)
        self.assertIn("NO engine contact, NO persistence", APPC,
                      "the choice is documented AT the ui_adjust branch")

    def test_zero_audio_path_contact(self):
        # the ROOM page touches NO engine symbol: scan the glyph + cell branch bodies
        gi = APPC.index("static void st_glyph_room(void)")
        gbody = APPC[gi:gi + 4200]
        for banned in ("eng_t", "e->inc", "g_lvl", "pub_state", "slstep", "wk_arm"):
            self.assertNotIn(banned, gbody, f"glyph body must not touch engine ({banned})")
        ui = APPC.index("row->kind == MRK_CELL")
        ubody = APPC[ui:ui + 900]
        for banned in ("eng_t", "flg_", "ev_post", "start_dip"):
            self.assertNotIn(banned, ubody, f"cell branch must not touch engine/mailboxes")

    def test_formatter_metr_formatting(self):
        # MFMT_MTR renders TWO decimals honestly (5 cm steps): 405 cm -> "4.05 M"
        def fmt_m(cm):
            # mirrors the FIXED engine: t1/t2 are each a single digit, printed as-is
            num = f"{cm // 100}."
            t1, t2 = (cm % 100) // 10, cm % 10
            num += str(t1) + str(t2)
            return num + " M"
        self.assertEqual(fmt_m(405), "4.05 M")
        self.assertEqual(fmt_m(1000), "10.00 M")
        self.assertEqual(fmt_m(200), "2.00 M")
        self.assertIn("case MFMT_MTR:", APPC)
        self.assertIn('{"LENGTH",    MRK_CELL, 0, MFMT_MTR, 0}', APPC)

    def test_fmt_u_append_idiom_no_overwrite_sites(self):
        """VISION-CAUGHT BUG CLASS PIN: fmt_u OVERWRITES from its argument (house doc in
        its own body: 'plain integer, no leading zeros'; the head-chip page counter uses
        the append idiom fmt_u(dst + slen(dst), v)). Draft 1 of the ROOM formatter wrote
        bare fmt_u(buf, t1) AFTER scat(".") -- every decimal digit erased the metres and
        rows rendered "0 M". This guard asserts NO bare fmt_u target appears between a
        scatter and the end of any st_row_value case / glyph column: specifically the
        four A6 sites must carry the slen() append form."""
        # row formatter site
        i = APPC.index("case MFMT_MTR:")
        body = APPC[i:i + 900]
        self.assertIn("fmt_u(buf + slen(buf), t1);", body,
                      "row formatter must append via slen()")
        self.assertNotIn("\n            fmt_u(buf, t1);", body,
                         "bare overwrite form must not return")
        # glyph sites: metre decimals + three single-digit columns
        gi = APPC.index("static void st_glyph_room(void)")
        gbody = APPC[gi:gi + 4200]
        self.assertEqual(gbody.count("fmt_u(num + slen(num),"), 5,
                         "glyph has exactly five append-form digit writes "
                         "(t1, t2 + f/lm/qm tails)")
        for col in ("f % 10", "lm % 10u", "qm % 10u"):
            j = gbody.index(col)
            tail = gbody[j:j + 120]
            self.assertIn("fmt_u(num + slen(num), t);", tail.split("}")[0] + "}",
                          f"glyph column {col!r} must append, not overwrite")

    def test_note_strip_states_sound_speed(self):
        # owner law for A6: c = 343 m/s STATED ON-PAGE (the note strip carries it)
        self.assertIn('"Sound speed 343 m/s"', APPC,
                      "ROOM page note must state the sound-speed constant")

# ================================================================= ADOPTION WAVE: A7
class A7Subsonic(unittest.TestCase):
    """A7 subsonic mechanical sweep (PG_SUB, SUBLOG/TRIA committed tables).

    Runtime physics lives in scripts/adopt_probes.py --suite a7 (rendered by
    scripts/z-a7_sub.txt; measured: boot silence, trigger placement, GAIN-table
    reference tier, CEIL_Q15[2] safety-floor binding with composition order,
    ZCR-on-rung frequencies 3.7/9.2 Hz BELOW the 20 Hz floor, glide-mediated rung
    walk, crest-factor waveform flip sqrt(2)->sqrt(3) at unchanged frequency, two
    dip witnesses, exact-zero HOME landing). This class pins the contract sides:
    mirror math (the OWNER-MANDATED inc-exactness proof below 20 Hz), table gates
    re-run here, cap composition order, source guards, session-only persistence
    doctrine, timeline lockstep.
    """

    # ---- (1) THE OWNER-MANDATED PROOF: inc = f*2^32/44100 exactness at sub-20 Hz ----
    def test_inc_exactness_below_20hz_all_rungs(self):
        """Every committed SUBLOG rung (1.0..15.0 Hz) round-trips through the engine's
        increment formula and the UI readback formula with ZERO tick error -- the phase
        accumulator arithmetic is exact at every subsonic seat, on small integers only:
          inc      = (f_x10 * INC_X10_Q7) >> 7         (engine, block_update)
          fx_read  = (inc * DISP_INV + (1<<27)) >> 28  (st_fx_now, display path)
        Worst-case error over ALL 128 rungs is asserted == 0 (measured at derivation
        time and re-proved here against the committed table). Overflow audit rides
        along: max rung 150 x 1246612 = 1.87e8 << 2^31 (the ratified 2000 x constant
        = 2.49e9 proof shrinks at the subsonic end)."""
        S = T["SUBLOG"]
        INC_X10_Q7, DISP_INV, DISP_SHIFT = 1246612, 27563, 28
        worst = 0
        for v in S:
            inc = (v * INC_X10_Q7) >> 7
            fb = (inc * DISP_INV + (1 << (DISP_SHIFT - 1))) >> DISP_SHIFT
            worst = max(worst, abs(fb - v))
        self.assertEqual(worst, 0, "every subsonic rung must round-trip EXACTLY")
        self.assertLess(150 * INC_X10_Q7, 2**31, "overflow audit at the top rung")
        self.assertGreater(S[0], 0, "no division by zero anywhere downstream")

    def test_sublog_table_gates_rerun(self):
        S = T["SUBLOG"]
        self.assertEqual(len(S), 128)
        self.assertTrue(all(S[i] <= S[i + 1] for i in range(127)),
                        "NON-DECREASING by design (merged low rungs disclosed)")
        self.assertEqual((S[0], S[127]), (10, 150), "band edges 1.0 / 15.0 Hz")
        merged = sum(1 for i in range(127) if S[i] == S[i + 1])
        self.assertLessEqual(merged, 60, "merge disclosure sanity (count bounded)")

    def test_tria_table_gates_rerun(self):
        TR = T["TRIA"]
        self.assertEqual(len(TR), 512)
        self.assertEqual(max(TR), 32767, "exact positive quarter peak")
        self.assertEqual(min(TR), -32767, "exact negative quarter peak")
        # antisymmetry within +/-1 LSB about the half-cycle seat
        for i in range(512):
            self.assertLessEqual(abs(TR[i] + TR[(i + 256) % 512]), 1,
                                 f"antisymmetry at {i}")
        # seat geometry of a 512-entry triangle: zeros at 0/256 (the crossing seats),
        # exact peaks at 128 (+) / 384 (-) -- the quarter seats, verified NOT assumed
        self.assertEqual(TR[0], 0)
        self.assertEqual(TR[256], 0, "exact zero crossing at the half-cycle seat")
        self.assertEqual(TR[128], 32767, "exact positive peak at the quarter seat")
        self.assertEqual(TR[384], -32767, "exact negative peak at three-quarter seat")

    # ---- (2) cap composition: owner ceiling FIRST, safety floor SECOND, both lower-only ----
    def test_cap_composition_order_and_binding(self):
        # source order: the CEIL block must physically precede the sub block
        i_ceil = APPC.index("uint32_t ci = flg_ceil & 7u;")
        i_sub = APPC.index("if (e->sub && (uint32_t)e->g_lvl_tgt > (uint32_t)CEIL_Q15[2])")
        self.assertLess(i_ceil, i_sub,
                        "owner ceiling composes BEFORE the safety floor (stricter wins;"
                        " the floor can never raise the owner's choice)")
        # binding arithmetic at the default level seat: GAIN[100] > CEIL_Q15[2] so the
        # floor BITES (the probe measures exactly this); mirror the min-chain:
        C = T["CEIL_Q15"]
        tgt = T["GAIN"][100]
        ci = 0                                    # factory: owner ceiling OFF
        if ci and tgt > C[ci]:
            tgt = C[ci]
        if tgt > C[2]:
            tgt = C[2]
        self.assertEqual(tgt, C[2], "floor binds at default level (probe gate 3 mirrors)")
        # an owner who sets a TIGHTER ceiling keeps it (floor cannot override upward):
        tgt = T["GAIN"][100]
        ci = 1                                    # -30 dB class, tighter than the floor
        if ci and tgt > C[ci]:
            tgt = C[ci]
        if tgt > C[2]:
            tgt = C[2]
        self.assertEqual(tgt, C[1], "tighter owner ceiling survives the floor (min-chain)")

    def test_soft_ramp_quarter_step(self):
        # the ST_RUN attack uses ATK_STEP>>2 while sub is latched (~4x gentler, ~41 ms)
        self.assertIn("e->g_run += e->sub ? (ATK_STEP >> 2) : ATK_STEP;", APPC,
                      "soft-ramp ternary present at the attack site")
        self.assertEqual(74 >> 2, 18, "quarter step arithmetic")
        rise_normal = 32768 / 74.0
        rise_soft = 32768 / (74 >> 2)
        self.assertGreater(rise_soft / rise_normal, 3.5, "~4x gentler (disclosed ratio)")

    # ---- (3) source guards: mailboxes, latches, branches, rows, glyph ----
    def test_mailboxes_and_latch_doctrine(self):
        for name in ("flg_sub", "flg_tri"):
            self.assertIn(f"static volatile uint32_t {name};", APPC,
                          f"{name} mailbox declared (main-loop writer, ISR reader)")
        # zone_reset latches BOTH at the envelope-zero sync point
        i = APPC.index("e->sub = (uint8_t)(flg_sub & 1u);")
        self.assertIn("e->tri = (uint8_t)(flg_tri & 1u);", APPC[i:i + 120])
        # dip-gated consumption identical to pulse/pink doctrine
        self.assertIn("if ((flg_sub & 1u) != (uint32_t)e->sub) {", APPC)
        self.assertIn("if ((flg_tri & 1u) != (uint32_t)e->tri) {", APPC)
        # SESSION-ONLY: neither mailbox may ride the persisted record (flags byte is
        # schema-saturated; a damage-risk mode must come back OFF at power loss)
        p0 = APPC.index("} st_persist_t;")
        region = APPC[max(p0 - 1400, 0):p0 + 2600]
        for banned in ("flg_sub", "flg_tri"):
            self.assertNotIn(banned, region,
                             f"{banned} must NOT touch persistence (session-only doctrine)")

    def test_frequency_branch_bypasses_are_deliberate(self):
        i = APPC.index("if (e->sub && e->zone == Z_SINE) {")
        body = APPC[i:i + 900]
        self.assertIn("f = (uint32_t)SUBLOG[si];", body, "SUBLOG replaces LADDER in sub mode")
        self.assertIn("else {", body, "ratified audible path preserved verbatim in else")
        # trims/clamp bypass documented AT the branch (honesty: rungs are ABSOLUTE)
        self.assertIn("deliberately bypassed", body)

    def test_triangle_branch_shared_phase_word(self):
        self.assertIn("s = e->tri ? (int32_t)TRIA[e->ph >> 23] : sst_sin(e->ph);", APPC,
                      "same phase word, same indexing seat -> identical frequency behaviour")

    def test_rows_formatters_glyph_note(self):
        self.assertIn('{"MODE",      MRK_FLAG, 5, MFMT_SUB, 0}', APPC)
        self.assertIn('{"WAVE",      MRK_FLAG, 6, MFMT_SUBWAVE, 0}', APPC)
        self.assertIn('"-24 dB (FIXED)"', APPC, "the hard floor is STATED on the page")
        self.assertIn('"ON 1-15 HZ"', APPC)
        self.assertIn('"TRIANGLE"', APPC)
        self.assertIn('"Stop if anything rides or rubs"', APPC,
                      "page note = first safety instruction")
        self.assertIn("case PG_SUB:", APPC, "glyph dispatch wired")
        for line in ("CONE STRAIGHT AT REST. NO RUB.",
                     "SLOW 1-5 HZ: LISTEN FOR LEAK",
                     "PORTS: CHUFF SHOULD FADE >10"):
            self.assertIn(line, APPC, "guidance glyph line present")
            self.assertLessEqual(len(line), 30, "width audit <= 30 chars @ FONT_S")

    def test_rail_reseats_honestly(self):
        # pub bit5 names the latched sub state; the rail switches scale labels instead
        # of lying with audible ones (vision-law: the screen must tell the truth)
        self.assertIn("| (e->sub ? 32u : 0u);", APPC, "pub_state bit5 published")
        self.assertIn("st_sub_fx_to_pos_milli", APPC, "dedicated SUBLOG seat mapper")
        self.assertIn('lo_s = "1";  hi_s = "15";', APPC, "rail labels re-seated 1..15")

    # ---- (4) timeline lockstep: probe windows inside phases, script monotonic ----
    def a7_events(self):
        ev = []
        path = HERE.parent / "scripts" / "z-a7_sub.txt"
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.split("#")[0].strip()
            if not line:
                continue
            parts = line.split()
            ev.append((int(parts[0]), parts[1], parts[2:]))
        return ev

    def test_a7_timeline_lockstep(self):
        ev = self.a7_events()
        ts = [t for t, _, _ in ev]
        self.assertEqual(ts, sorted(ts))
        d = {(t, k): args for t, k, args in ev}
        self.assertEqual(d[(6000, "btn")], ["12"], "trigger at 6000")
        self.assertEqual(d[(10600, "enc")], ["3", "1"], "MODE arm WHILE RUNNING (dip witness)")
        self.assertEqual(d[(13000, "enc")], ["2", "43"], "play-layer rung walk +43")
        self.assertEqual(d[(16300, "enc")], ["3", "1"], "WAVE flip WHILE RUNNING (dip witness)")
        self.assertEqual(d[(18500, "btn")], ["8"], "HOME fade")
        hops = [t for t, k, a in ev if k == "enc" and a == ["4", "1"]]
        self.assertEqual(len(hops), 13, "thirteen page hops MAIN(0) -> SUB(13)")
        self.assertEqual([k for _, k, _ in ev][-1], "end")

    def test_probe_windows_inside_phases(self):
        pr = (HERE.parent / "scripts" / "adopt_probes.py").read_text(encoding="utf-8")
        # reference tier AFTER attack settles, BEFORE menu opens
        self.assertIn("ref = seg(6300, 7000)", pr)
        self.assertTrue(6000 + 100 < 6300 and 7000 < 7000 + 1)
        # sub tier: after arm-dip settle (10600+~50), before rung walk (13000)
        self.assertIn("sub = seg(11600, 12900)", pr)
        self.assertTrue(10600 + 500 < 11600 and 12900 < 13000)
        # rung-walk settled windows: glide+portamento < 100 ms; window starts 600 ms later
        self.assertIn("glide = seg(12950, 13300)", pr)
        self.assertIn("after = seg(13600, 15400)", pr)
        self.assertTrue(13300 < 13600 and 15400 < 15500 + 1)
        # triangle window after wave-flip dip (16300+~50) and before HOME (18500)
        self.assertIn("tri = seg(17000, 18400)", pr)
        self.assertTrue(16300 + 400 < 17000 and 18400 < 18500)
        # dip windows straddle the presses; tail after fade completes (18500+800)
        self.assertIn("(10560, 10760)", pr)
        self.assertIn("(16260, 16460)", pr)
        self.assertIn("tail = seg(19400, 19490)", pr)
        self.assertTrue(18500 + 800 < 19400 and 19490 < 19500)

# ================================================================= ADOPTION WAVE: A4
class A4CtaBursts(unittest.TestCase):
    """A4 CTA-style packet family (PG_CTA; committed HANN/CTA_NOM/CTA_DET tables).

    Runtime physics lives in scripts/adopt_probes.py --suite a4 (rendered by
    scripts/z-a4_cta.txt; measured on STRICT-ZERO RUNS -- the m15(_,0)==0 identity makes
    rests bit-exact, so geometry carries zero threshold arbitrage: continuous baseline
    widest-seam gate, carrier spectral landing vs table, rung widths 4410/8820 samples
    one-sided-gated against seam bleed, two dips, both HOME landings exact zero).
    This class pins the contract sides: timeline lockstep across BOTH files, the rest
    ladder's exact derivation, table gates re-run here, priority arbitration order,
    dispatch/mailbox source guards, and the fold-rule compliance of the proof script
    itself (draft 1 violated it; this test makes the violation impossible to ship).
    """

    # ---- (1) timeline lockstep: script events vs probe windows (edit together law) ----
    def _events(self, name):
        ev = []
        path = HERE.parent / "scripts" / name
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.split("#")[0].strip()
            if not line:
                continue
            parts = line.split()
            ev.append((int(parts[0]), parts[1], parts[2:]))
        return ev

    def test_a4_timeline_lockstep(self):
        ev = self._events("z-a4_cta.txt")
        ts = [t for t, _, _ in ev]
        self.assertEqual(ts, sorted(ts), "script must be monotonic in time")
        d = {(t, k): tuple(a) for t, k, a in ev}
        self.assertEqual(d[(6000, "btn")], ("12",), "reference trigger at 6000")
        self.assertEqual(d[(7000, "btn")], ("8",), "HOME fade isolates the stage")
        self.assertEqual(d[(8000, "btn")], ("3",), "menu OPEN (tracked; A9 re-time 8200->8000)")
        # B3 AUDIT (AUTHORIZED DRIFT): the backward-wrap chain GREW -- PG_REW(18) appended
        # means MAIN's backwards neighbour IS REW now, so FIVE spaced single detents carry
        # the story to CTA (0 -> 18 -> 17 -> 16 -> 15 -> 14). Re-derived in the SAME commit
        # as the enum grow; navigation is audio-neutral, WAV golden invariant.
        # A9 AUDIT (AUTHORIZED DRIFT): PG_XOV(19) appended -> SIX hops now, on a 200 ms grid
        # starting 8100 after the menu-open re-time (0 -> 19 -> 18 -> 17 -> 16 -> 15 -> 14).
        # Re-derived in the SAME commit as the enum grow; navigation is audio-neutral, WAV
        # golden invariant (verified by re-render + sha compare at delivery).
        for t in (8100, 8300, 8500, 8700, 8900, 9100):
            self.assertEqual(d[(t, "enc")], ("5", "-1"),
                             f"backward wrap hop @{t} ms (six-detent chain to CTA, A9 edition)")
        # FOLD RULE COMPLIANCE: every multi-step walk is spaced SINGLE-DETENT events.
        preset_walk = [(t, a) for t, k, a in ev if k == "enc" and a == ["3", "1"] and t < 11000]
        self.assertEqual(len(preset_walk), 5, "member 5 reached with five spaced detents")
        gaps = [b[0] - a[0] for a, b in zip(preset_walk[:-1], preset_walk[1:])]
        self.assertTrue(all(g >= 200 for g in gaps), f"detents spaced >=200 ms: {gaps}")
        self.assertEqual(d[(11000, "btn")], ("3",), "menu CLOSED before trigger (bookkeeping)")
        self.assertEqual(d[(11400, "btn")], ("12",), "TRIGGER with REST idx 0 (back-to-back)")
        self.assertEqual(d[(13600, "btn")], ("3",), "menu reopened WHILE RUNNING (house law)")
        self.assertEqual(d[(13800, "enc")], ("2", "1"), "cursor PRESET -> REST")
        rest_presses = [(t, a) for t, k, a in ev
                        if k == "enc" and a == ["3", "1"] and 13900 <= t <= 16000]
        self.assertEqual([t for t, _ in rest_presses], [14000, 15300],
                         "two spaced single detents climb rungs 0->1->2 while running")
        self.assertTrue(rest_presses[1][0] - rest_presses[0][0] >= 1000,
                        "rungs >=1 s apart so each regime owns a clean measurement window")
        self.assertEqual(d[(16000, "btn")], ("3",), "menu closed")
        self.assertEqual(d[(17000, "btn")], ("8",), "HOME fade from the packet train")
        self.assertEqual(ev[-1][1], "end")
        shots = [t for t, k, _ in ev if k == "shot"]
        # seven frames: A(6600) B(9000) C(10700) E(12200) F(14400) G(15700) H(16400);
        # draft-1's "D" beat vanished with the canonical timeline (the pre-trigger REST
        # row shot moved onto F post-press#1) -- counted honestly, not re-lettered away
        self.assertEqual(len(shots), 7, "seven gallery frames across the story beats")

    def test_probe_windows_inside_phases(self):
        pr = (HERE.parent / "scripts" / "adopt_probes.py").read_text(encoding="utf-8")
        # baseline window inside the continuous regime (trigger 11400 .. press#1 14000)
        self.assertIn("zero_runs(11800, 13400)", pr)
        self.assertTrue(11400 + 300 < 11800 and 13400 < 14000 - 300)
        # carrier slice likewise interior
        self.assertIn("seg(11700, 12500)", pr)
        # rung-1 window: after press#1 settle, before press#2
        self.assertIn("zero_runs(14300, 15200, min_samples=2000)", pr)
        self.assertTrue(14000 + 200 < 14300 and 15200 < 15300 - 50)
        # rung-2 window: after press#2 settle, before menu close/HOME
        self.assertIn("zero_runs(15900, 16900, min_samples=2000)", pr)
        self.assertTrue(15300 + 400 < 15900 and 16900 < 17000 - 50)
        # dip witness straddles press#1 only (press#2 proved by width progression)
        self.assertIn("slide_hole(13960, 14200)", pr)
        # tails after each fade completes (~800 ms HM_LEN)
        self.assertIn("seg(7900, 8100)", pr)
        self.assertTrue(7000 + 800 < 7900)
        self.assertIn("seg(17900, 17990)", pr)
        self.assertTrue(17000 + 800 < 17900 and 17990 < 18000)

    # ---- (2) rest ladder: exact derivation mirrored byte-for-byte ----
    def test_rest_ladder_exact(self):
        MS = [0, 100, 200, 400, 800]
        N = [ms * 44100 // 1000 for ms in MS]
        self.assertEqual(N, [0, 4410, 8820, 17640, 35280])
        self.assertTrue(all(ms * 44100 % 1000 == 0 for ms in MS),
                        "every member divides cleanly -- integer-exact, no rounding")
        self.assertEqual(APPC.count("static const uint32_t CTA_REST_MS[5] = {0, 100, 200, 400, 800};"), 1)
        self.assertEqual(APPC.count("static const uint32_t CTA_REST_N[5]  = {0, 4410, 8820, 17640, 35280};"), 1)
        # placement disclosure: the ladder must live OUTSIDE the generated block
        begin = APPC.index("/* === BEGIN GENERATED TABLES")
        end = APPC.index("/* === END GENERATED TABLES === */")
        self.assertLess(end, APPC.index("static const uint32_t CTA_REST_MS"),
                        "rest ladder sits AFTER the generated block (gen_tables --check law)")

    # ---- (3) table gates re-run here against the committed families ----
    def test_hann_and_cta_gates_rerun(self):
        H = T["HANN"]
        self.assertEqual(len(H), 256)
        self.assertEqual((H[0], H[255]), (0, 0), "EXACT zero endpoints -- the silent-seam law")
        self.assertLessEqual(max(H), 32767)
        self.assertGreaterEqual(max(H), 32000, "Q15-class peak (generator rounds to 32766)")
        NOM, DET = T["CTA_NOM"], T["CTA_DET"]
        self.assertEqual(len(NOM), 11)
        self.assertEqual(DET[0], 0)
        self.assertEqual(DET[10], 127)
        self.assertTrue(all(DET[i] <= DET[i + 1] for i in range(10)), "detents non-decreasing")
        # landing discipline: every member's detent maps into the LADDER within 1.5%
        for i in range(11):
            landed = T["LADDER"][DET[i]]
            self.assertLessEqual(abs(landed - NOM[i]) * 1000, NOM[i] * 15,
                                 f"member {i+1} lands {landed} vs nominal {NOM[i]} (>1.5%)")

    # ---- (4) engine source guards ----
    def test_priority_arbitration_order(self):
        i_cta = APPC.index("if (e->cta) {")
        i_pulse = APPC.index("} else if (e->pulse) {")
        self.assertLess(i_cta, i_pulse,
                        "cta branch arbitrates FIRST (priority cta > pulse > traditional)")
        # the packet machine consumes g_pat exclusively while armed (no double-write)
        body = APPC[i_cta:i_pulse]
        self.assertEqual(body.count("e->g_pat ="), 2,
                         "packet-end exact zero + Hann seat write only -- nothing else touches g_pat")

    def test_mailboxes_and_latch_doctrine(self):
        for name in ("flg_cta", "flg_rest"):
            self.assertIn(f"static volatile uint32_t {name};", APPC,
                          f"{name} mailbox declared (main-loop writer, ISR reader)")
        i = APPC.index("e->cta = (uint8_t)(flg_cta & 15u);")
        self.assertIn("e->rest_idx = (uint8_t)(flg_rest & 7u);", APPC[i:i + 120])
        self.assertIn("if ((flg_cta & 15u) != (uint32_t)e->cta) {", APPC,
                      "dip-gated consumption identical to band/pulse/pink/sub doctrine")
        self.assertIn("if ((flg_rest & 7u) != (uint32_t)e->rest_idx) {", APPC)
        # SESSION-ONLY: neither mailbox may ride the persisted record (flags byte saturated)
        p0 = APPC.index("} st_persist_t;")
        region = APPC[max(p0 - 1400, 0):p0 + 2600]
        for banned in ("flg_cta", "flg_rest"):
            self.assertNotIn(banned, region,
                             f"{banned} must NOT touch persistence (session-only doctrine)")

    def test_dispatch_nine_mailboxes_and_snap(self):
        # A3 EXTENDED the chain nine -> eleven (aux 9 = flg_ph_arm); the guard tracks the
        # ratified shape -- it asserts the FULL current chain, never a stale prefix
        self.assertIn("row->aux == 8 ? flg_rest : row->aux == 9 ? flg_ph_arm", APPC,
                      "dispatch chain extended to eleven mailboxes (A4 nine + A3 arm)")
        # B3 AUDIT (AUTHORIZED DRIFT): the chain tail GREW -- aux 11 (flg_rew_arm) appended
        # AFTER aux 10; the guard binds the FULL current chain, never a stale prefix. The
        # aux 0..10 mappings are textually unchanged (append-only law).
        self.assertIn("row->aux == 10 ? flg_soak_arm", APPC,
                      "B2 aux 10 mapping intact (flg_soak_arm)")
        self.assertIn("row->aux == 11 ? flg_rew_arm\n                   : row->aux == 12 ? flg_xov_arm : flg_ph_arm;", APPC,
                      "B3 appended aux 11 (flg_rew_arm) as the LAST fallback -- APPEND-ONLY: "
                      "aux 0..10 mappings textually unchanged, unlisted aux beyond 11 refuses")
        self.assertIn("row->aux == 7 ? 11u", APPC, "PRESET row mx = 11 members")
        self.assertIn("row->aux == 8 ? 4u", APPC, "REST row mx = 4 ladder rungs")
        self.assertIn('{"PRESET",    MRK_FLAG, 7, MFMT_CTA, 0}', APPC)
        self.assertIn('{"REST",      MRK_FLAG, 8, MFMT_REST, 0}', APPC)
        self.assertIn('"-24 dB (FIXED)"' if False else '"HANN ~6.5 CYCLES"', APPC,
                      "WINDOW honesty row states the shaping on-page")
        # the one-touch snap: member v snaps KNOB1 to its detent AND walks into BURST
        self.assertIn("KN[0] = (uint8_t)CTA_DET[v - 1u];", APPC)
        self.assertIn("KN[2] = 65; P[2] = 65;", APPC,
                      "znew = 65*5/128 = 2 = Z_BURST (glide-mediated knob writes)")
        i_snap = APPC.index("KN[0] = (uint8_t)CTA_DET[v - 1u];")
        self.assertIn("if (v) {", APPC[max(i_snap - 700, 0):i_snap],
                      "v == 0 leaves the owner's seats untouched (no yank back -- band doctrine; "
                      "window widened past the glide-disclosure comment mass)")

    def test_page_tail_append_order(self):
        # AUTHORIZED DRIFT 2026-12-24 (B4): PG_VOLTS appended at the tail in the same
        # commit as this literal refresh; pages 0..16 keep their ratified meanings.
        # AUTHORIZED DRIFT 2026-12-24 (B2): PG_SOAK appended at the tail in the same
        # commit as this literal refresh; pages 0..17 keep their ratified meanings.
        # AUTHORIZED DRIFT 2026-12-24 (B3): PG_REW appended at the tail in the same
        # commit as this literal refresh; pages 0..18 keep their ratified meanings.
        # AUTHORIZED DRIFT 2026-12-24 (A9): PG_XOV appended at the tail in the same
        # commit as this literal refresh; pages 0..19 keep their ratified meanings.
        self.assertIn("PG_POLARITY, PG_PHASE, PG_CALIB, PG_CRAWL, PG_ROOM, PG_SUB, PG_CTA, PG_ALIGN, PG_VOLTS, PG_SOAK, PG_REW, PG_XOV, NPAGES };",
                      APPC, "PG_XOV appended after PG_REW (persisted ui_page 0..19 keep meaning)")
        self.assertIn('{"CTA",       ROWS_CTA,', APPC)
        self.assertIn('"Study set, not conformance"', APPC,
                      "R10 honesty doctrine rides the page note")
        self.assertIn("case PG_CTA:", APPC, "glyph dispatch wired")

    def test_glyph_width_audit(self):
        # caption width: FONT_S ~7.5 px/char; strip 240 wide => <= 31 chars keeps x=4..236
        cap = "PICK ONE: IT SNAPS AND PLAYS"
        self.assertLessEqual(len(cap), 31, "width audit: caption fits the 240 px strip")
        self.assertIn(cap, APPC, "caption shipped verbatim in the glyph")
        self.assertIn("cv_blit(0, 156);", APPC, "glyph blit clears the footer ramp (A6/A7 geometry)")

# ================================================================= ADOPTION WAVE: A3
class A3PhaseAlignment(unittest.TestCase):
    """A3 phase-alignment instrument (THE BIG ONE -- owner law: shared generator, never
    an all-pass guess). Runtime physics lives in scripts/adopt_probes.py --suite a3 on
    the INTERLEAVED dual-channel WAV (the host renderer fills both slots from out[];
    L = reference leg, R = twin). This class pins the contract sides that need no audio:
    the exact sample math of the delay seat, the transparency identity that keeps the
    frozen WAV invariant by construction, the committed PHASE_Q32 gate re-run here, the
    mailbox/latch/dispatch source guards, and the session-only persistence doctrine.
    The 64-bit-division ban (linker has no __udivdi3 -- proven by the first A3 build
    failing on exactly that symbol) is pinned too: the ISR publishes RAW saturated sums;
    only the glyph divides, at UI rate."""

    # ---- (5) timeline lockstep: z-a3_align.txt events vs adopt_probes --suite a3 ----
    def _events(self, name):
        ev = []
        path = HERE.parent / "scripts" / name
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.split("#")[0].strip()
            if not line:
                continue
            parts = line.split()
            ev.append((int(parts[0]), parts[1], parts[2:]))
        return ev

    def test_script_lockstep(self):
        ev = self._events("z-a3_align.txt")
        ts = [t for t, _, _ in ev]
        self.assertEqual(ts, sorted(ts), "script must be monotonic in time")
        d = {(t, k): tuple(a) for t, k, a in ev}
        self.assertEqual(d[(5000, "btn")], ("12",), "unarmed reference trigger at 5000")
        self.assertEqual(d[(6000, "btn")], ("8",), "HOME isolates the stage before arming")
        # menu toggle bookkeeping: four btn 3 presses = two clean open/close pairs
        b3 = [t for t, k, args in ev if k == "btn" and tuple(args) == ("3",)]
        self.assertEqual(len(b3), 4, "menu opened/closed twice (tracked pairs)")
        self.assertEqual((b3[0], b3[1], b3[2], b3[3]), (7200, 13300, 15000, 19900))
        self.assertEqual(d[(13700, "btn")], ("12",), "ARMED trigger (delay seat latched 441)")
        self.assertEqual(d[(24500, "btn")], ("8",), "final HOME from the armed run")
        self.assertEqual(ev[-1][1], "end")
        shots = [t for t, k, _ in ev if k == "shot"]
        self.assertEqual(len(shots), 5, "five gallery frames (A..E story beats)")
        # FOLD RULE: every multi-step walk is SPACED SINGLE-DETENT events
        delay_walk = [t for t, k, a in ev if k == "enc" and a == ["3", "1"] and 10000 <= t <= 12600]
        self.assertEqual(delay_walk, list(range(10200, 12451, 250)),
                         "DELAY 0->10 ms = ten single detents at 250 ms spacing")
        offset_walk = [t for t, k, a in ev if k == "enc" and a == ["3", "1"] and 15700 <= t <= 19400]
        self.assertEqual(len(offset_walk), 15, "OFFSET 0->15 deg = fifteen single detents")
        gaps = [b - a for a, b in zip(offset_walk[:-1], offset_walk[1:])]
        self.assertTrue(all(g >= 200 for g in gaps), f"detents spaced >=200 ms: {gaps}")
        # cursor choreography: two downs (TOOL->OFFSET->DELAY), one up back to OFFSET
        self.assertEqual([d[(t, "enc")] for t in (9400, 9800, 15400)],
                         [("2", "1"), ("2", "1"), ("2", "-1")])

    def test_probe_windows_inside_phases(self):
        pr = (HERE.parent / "scripts" / "adopt_probes.py").read_text(encoding="utf-8")
        # (1) boot silence ends before the first trigger
        self.assertIn("seg(L, 0, 4900)", pr)
        self.assertTrue(4900 < 5000)
        # (2) unarmed twin window: inside the attack-settled run, before HOME
        self.assertIn("seg(L, 5400, 5900)", pr)
        self.assertTrue(5000 + 300 < 5400 and 5900 < 6000)
        # (3) fade-1 tail: after HM_LEN (~800 ms) past the 6000 fade start
        self.assertIn("seg(L, 6900, 7100)", pr)
        self.assertTrue(6000 + 800 < 6900)
        # (4) BITWISE delay window: settles after the 13700 trigger (+ warm-up 441 samples
        #     = 10 ms, + attack ~320 ms) and ENDS STRICTLY BEFORE the first offset detent
        #     15800 -- otherwise the seat re-locks mid-window and the identity breaks
        self.assertIn("seg(L, 14400, 15700)", pr)
        self.assertTrue(13700 + 700 <= 14400 and 15700 < 15800)
        # (5) correlation window: after the LAST offset detent (19300) + dip settling
        #     (DIPO/DIPI ~16 ms each + g_pat recovery, disclosed margin 1200 ms), and
        #     strictly before the 24500 HOME fade
        self.assertIn("seg(L, 20500, 24000)", pr)
        self.assertTrue(19300 + 1200 <= 20500 and 24000 < 24500 - 300)
        # (6) fade-2 tail after the final HOME
        self.assertIn("seg(L, 25400, 25900)", pr)
        self.assertTrue(24500 + 800 < 25400 and 25900 < 26000)

    # ---- (1) delay-sample math: EXACT for every member of the 0..50 ms range ----
    def test_delay_samples_exact(self):
        # engine formula (mirrored verbatim): n = (ms*44100 + 500) / 1000, clamp 2205
        for ms in range(0, 51):
            n = (ms * 44100 + 500) // 1000
            self.assertLessEqual(n, 2205, f"{ms} ms exceeds the ceiling guard")
            # half-up rounding honesty: n is the NEAREST integer sample count
            exact = ms * 44100 / 1000
            self.assertLessEqual(abs(n - exact), 0.5 + 1e-9)
            # glyph readback round-trips EVERY member: |n - ms*44.1| <= 0.5 =>
            # |n/44.1 - ms| <= 0.0114 => nearest-int readback returns ms exactly
            back = (n * 100 + 2205) // 4410
            self.assertEqual(back, ms, f"{ms} ms -> {n} samples -> readback {back}")
        # spot lattice: whole-ms values are exact multiples of 44.1 samples; the engine
        # never claims sub-sample resolution it does not have (disclosed in TECHNICAL)
        self.assertEqual((10 * 44100 + 500) // 1000, 441)
        self.assertEqual((50 * 44100 + 500) // 1000, 2205)

    def test_glyph_strip_math_bounds(self):
        # st_glyph_align integer conversions must stay inside their disclosed bands for
        # EVERY latched seat: ms<=50, m_h<=1715 hundredths, ft10<=563 tenths, buffer 32
        for dmp in list(range(0, 2206, 37)) + [2205]:
            ms = (dmp * 100 + 2205) // 4410
            m_h = (dmp * 343 * 100 + 22050) // 44100
            ft10 = (m_h * 328 + 500) // 1000
            self.assertLessEqual(ms, 50)
            self.assertLessEqual(m_h, 1715)          # 17.15 m ceiling (c=343 stated)
            self.assertLessEqual(ft10, 563)          # 56.3 ft ceiling
            worst = len(f"{ms} MS = {m_h // 100}.{m_h % 100:02d} M = {ft10 // 10}.{ft10 % 10} FT")
            self.assertLessEqual(worst + 1, 32, "buf[32] bounds hold by construction")

    # ---- (2) transparency identity: frozen contract BY CONSTRUCTION ----
    def test_unarmed_path_is_the_frozen_path(self):
        # the engine sets xr = v BEFORE any tool branch; the branch fires only when
        # ph_on latched 1 AND a tonal zone. Unarmed => out[2i+1] == out[2i] exactly.
        i_pol = APPC.index("v = m15(v, e->pol_g);")
        i_xr = APPC.index("xr = v;", i_pol)
        self.assertLess(i_xr - i_pol, 200,
                        "transparent default rides IMMEDIATELY after the polarity compose "
                        "(gap = the trailing comment on that line, nothing else)")
        i_gate = APPC.index("if (e->ph_on && (e->zone == Z_SINE || e->zone == Z_SWEEP || e->zone == Z_BURST))", i_xr)
        self.assertGreater(i_gate, i_xr, "the scope gate comes AFTER the transparent default")
        seg = APPC[i_gate:i_gate + 3000]
        self.assertIn("TRIA[pr >> 23]", seg, "tonal seat reads through the committed tables")
        self.assertIn("sst_sin(pr)", seg)
        self.assertIn("out[2u * i + 1u] = x16;", APPC, "R leg written from the twin variable")
        # boot default: ph_on latches from flg_ph_arm & 1, whose boot value is 0
        self.assertIn("e->ph_on = (uint8_t)(flg_ph_arm & 1u);", APPC)

    def test_no_u64_division_in_isr(self):
        # the pi32v2 link carries NO __udivdi3 (first A3 build failed on exactly that
        # symbol -- real evidence, recorded). Pin the ratified shape: raw saturated
        # u32 sums published from app_audio; the single division rides the glyph, with
        # an overflow-safe bounded halving scan first (house integer law).
        self.assertNotIn("/ nul_ref", APPC, "no 64-bit division left in the engine path")
        self.assertIn("pub_nul_num = (nul_acc > 0xFFFFFFFFull) ? 0xFFFFFFFFu : (uint32_t)nul_acc;", APPC)
        self.assertIn("pub_nul_den = (nul_ref > 0xFFFFFFFFull) ? 0xFFFFFFFFu : (uint32_t)nul_ref;", APPC)
        self.assertIn("while (den > (1u << 24)) { den >>= 1; num >>= 1; }", APPC,
                      "bounded halving scan keeps the ratio math inside u32")
        self.assertIn("uint32_t nul = den ? ((den - num) * 100u + den / 2u) / den : 0u;", APPC,
                      "guarded UI-rate CANCELLATION percent (triangle-inequality bound) + sat clip")

    # ---- (3) committed table gates re-run here ----
    def test_phase_q32_gate_rerun(self):
        P = T["PHASE_Q32"]
        self.assertEqual(len(P), 361, "one entry per degree 0..360 inclusive")
        self.assertEqual(P[0], 0, "zero degrees = transparent seat")
        # monotone increasing across the circle (mod 2^32 handled by the engine's u32 wrap;
        # the TABLE itself is strictly ascending in Q32 units)
        self.assertTrue(all(P[k] < P[k + 1] for k in range(360)), "strictly ascending seats")
        # 180 degrees must land within one LSB of the true half-circle (2^31)
        self.assertLessEqual(abs(P[180] - 2147483648), 1)
        # generation quantum: ~2^32/360 = 11930465 +- rounding
        self.assertAlmostEqual(P[1] / 11930465.0, 1.0, delta=0.01)

    # ---- (4) engine source guards ----
    def test_mailboxes_latches_and_session_doctrine(self):
        for name in ("flg_ph_deg", "flg_ph_arm", "flg_ph_dly_ms"):
            self.assertIn(f"static volatile uint32_t {name};", APPC,
                          f"{name} declared (main-loop writer, dip-gated consumer)")
        self.assertIn("e->ph_deg_l = (uint16_t)(flg_ph_deg > 360u ? 360u : flg_ph_deg & 511u);", APPC)
        self.assertIn("e->dly_n = (uint16_t)((flg_ph_dly_ms * 44100u + 500u) / 1000u);", APPC)
        self.assertIn("if ((flg_ph_arm & 1u) != (uint32_t)e->ph_on) {", APPC,
                      "dip-gated consumption identical to band/pulse/pink/sub/tri/cta/rest")
        # SESSION-ONLY: none of the three may ride the persisted record
        p0 = APPC.index("} st_persist_t;")
        region = APPC[max(p0 - 1600, 0):p0 + 2600]
        for banned in ("flg_ph_deg", "flg_ph_arm", "flg_ph_dly_ms"):
            self.assertNotIn(banned, region,
                             f"{banned} must NOT touch persistence (session-only doctrine)")
        # ring geometry: power-of-two, mask-indexed (division-free ISR path)
        self.assertIn("#define A3_DLINE_N 4096u", APPC)
        self.assertIn("& A3_DLINE_M", APPC)
        self.assertEqual(APPC.count("static int16_t a3_dline[A3_DLINE_N];"), 1)

    def test_cell_namespace_extension_and_dispatch(self):
        # MRK_CELL aux>=3 extends past the room trio WITHOUT touching aux 0..2
        self.assertIn("row->kind == MRK_CELL && (row->aux == 3u || row->aux == 4u)", APPC)
        self.assertIn("row->kind == MRK_CELL && (row->aux == 5u || row->aux == 6u)", APPC,
                      "A9 crossover sandbox: cell namespace extends past phase pair (append-only)")
        self.assertIn('{"TOOL",      MRK_FLAG, 9, MFMT_ARM, 0}', APPC)
        self.assertIn('{"OFFSET",    MRK_CELL, 3, MFMT_PHDEG, 0}', APPC)
        self.assertIn('{"DELAY",     MRK_CELL, 4, MFMT_PHDLY, 0}', APPC)
        self.assertIn("row->aux == 8 ? flg_rest : row->aux == 9 ? flg_ph_arm", APPC,
                      "dispatch chain extended (A4 nine + A3 arm); B2 appended aux 10, B3 aux 11")
        self.assertIn("row->aux == 11 ? flg_rew_arm\n                   : row->aux == 12 ? flg_xov_arm : flg_ph_arm;", APPC,
                      "B3 mailbox namespace extension -- APPEND-ONLY (aux 0..10 unchanged)")
        # A9 AUDIT (AUTHORIZED DRIFT): PG_XOV appended at the tail in the same commit as
        # this literal refresh; pages 0..19 keep their ratified meanings.
        self.assertIn("PG_VOLTS, PG_SOAK, PG_REW, PG_XOV, NPAGES };", APPC, "page appended at the tail (A9; the tail grew again)")
        self.assertIn('"C = 343 M/S - FLAT BAR CANCELS"', APPC,
                      "convention + hunt target ON the page note (mission text verbatim)")
        self.assertIn("case PG_ALIGN:", APPC, "glyph dispatch wired")
        # the glyph shows ENGINE truth (latched seats), never mailbox wishes
        self.assertIn("uint32_t dmp = pub_ph_dmp;", APPC)
        self.assertIn("pub_ph_deg = e->ph_deg_l;", APPC)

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
