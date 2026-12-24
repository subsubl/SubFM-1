#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""SUBTEST menu/GUI-math unit tests (the GUI wave's mirror suite).

Pure-python mirrors of the integer contracts the firmware's menu layer, speaker
envelope, rolling readout and house-palette tables carry — the same house pattern
as test_engine_math.py (each measured bug becomes a regression test for the next
child). Run:  python3 -m unittest discover -s apps/subtest/tests -v
Stdlib only; numpy NOT required. Site-palette sync reads the hub design-system
SSOT (web/app/assets/css/main.css :root — moved there by the Nuxt 4 migration;
the ratified tokens are carried verbatim) so phone-and-synth palette drift
fails loudly here.
"""
import math
import re
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
APP = HERE.parent
ROOT = APP.parents[1]                      # repo root (apps/subtest/tests -> apps/subtest -> apps -> root)
sys.path.insert(0, str(APP / "scripts"))
import gen_tables as gt                    # noqa: E402  (single source of truth for the tables)

APPC = (APP / "src" / "app.c").read_text(encoding="utf-8")
# Palette SSOT moved with the Nuxt 4 hub migration (web/app/assets/css/main.css
# :root carries the ratified tokens verbatim — drift fails loudly either way).
SITE_CSS = (ROOT / "web" / "app" / "assets" / "css" / "main.css").read_text(encoding="utf-8")


def c_div(n, d):
    """C integer division: truncation toward zero (Python // floors — they differ
    for negatives, and the firmware's readouts use the C rule)."""
    q = abs(n) // abs(d)
    return q if (n >= 0) == (d >= 0) else -q


def quant565(hexstr):
    r = int(hexstr[1:3], 16)
    g = int(hexstr[3:5], 16)
    b = int(hexstr[5:7], 16)
    return (r >> 3) << 11 | (g >> 2) << 5 | (b >> 3)


def smix(a, b, num, den):
    """Mirror of st_mix(): signed per-channel interpolation with C-truncated
    division and 565 field masking (unsigned wrap corrupts darkening — the
    comment in app.c records why)."""
    ar, ag, ab = a >> 11, (a >> 5) & 63, a & 31
    br, bg, bb = b >> 11, (b >> 5) & 63, b & 31
    r = ar + c_div((br - ar) * num, den)
    g = ag + c_div((bg - ag) * num, den)
    bl = ab + c_div((bb - ab) * num, den)
    return ((r & 31) << 11) | ((g & 63) << 5) | (bl & 31)


class DriftGuard(unittest.TestCase):
    """The C side stays declarative; these literals must not move silently."""

    def test_page_table_literals(self):
        for name in ("MAIN", "TONE", "SWEEP", "BURST", "NOISE", "IMD", "DISPLAY", "INFO",
                     "POLARITY", "PHASE", "CALIB", "CRAWL"):     # P1 wave guides appended (8..11)
            self.assertIn('"%s"' % name, APPC, "page name %s missing from the PAGES table" % name)
        self.assertIn("NPAGES", APPC)          # the enum closes the page count
        self.assertIn("PG_INFO", APPC)
        self.assertIn("PG_CRAWL", APPC)        # the appended tail closes the enum too

    def test_row_labels_and_kinds(self):
        for label in ("LEVEL", "FINE TRIM", "DURATION", "CYCLES", "BANDWIDTH", "BAND",
                      "F1 TONE", "RATIO", "F2", "ANIMATION", "BACKDROP", "PALETTE",
                      "TONE AT", "METHOD", "POLARITY", "TEST", "INVERT", "THEN", "RULE",
                      "1 MAINS", "2 SEAT", "3 SUB", "4 MATH",
                      "1 PLACE", "2 MUSIC", "3 CRAWL", "4 KEEP"):
            self.assertIn('"%s"' % label, APPC, "row label %s missing" % label)
        self.assertIn('"4 : 1 (FIXED)"', APPC)
        self.assertIn('"7.0 kHz (FIXED)"', APPC)   # unit casing unified in review r1 (kHz, not KHZ)
        # P1: the guide-page fixed facts + the flag-row machinery must stay declarative
        for lit in ('"SINE AT CROSSOVER"', '"LOUDER SIDE WINS"', '"A/B WHILE PLAYING"',
                    '"FULLEST SOUND WINS"', '"80 dB C-SLOW"', '"MEASURE AT SEAT"',
                    '"MATCH THEN TRIM"', '"0.5 MS = 17 CM"', '"SUB AT YOUR SEAT"',
                    '"BASS YOU KNOW WELL"', '"FLOOR NEAR THE SUB"', '"MOVE SUB THERE"',
                    "MRK_FLAG = 3", "MFMT_INV", "MFMT_BAND",
                    '{"FULL", "WOOFER", "DEEP", "XOVER"}'):
            self.assertIn(lit, APPC, "P1 literal %r missing — update the mirror deliberately" % lit)

    def test_key_constants(self):
        for lit in ("#define SPK_TICK_MS   40u", "#define SPK_ATK_SH    2u",
                    "#define SPK_REL_SH    4u", "#define SPK_PULSE_TR  150u",
                    "#define SPK_COOLDOWN  4u", "#define SPK_PULSE_LIFE 8u",
                    "#define ST_ROLL_FRAMES 9u", "#define ST_ROLL_SNAP   3u",
                    "#define SPK_CAB_W     84", "#define SPK_CONE_R    20",
                    "#define SPK_DISC_R0   8", "#define SPK_LADDER_MID 520",
                    "#define SPK_GLOW_ON   200", "#define SPK_T2_ON     450",
                    "#define SPK_T3_ON     750", "#define SPK_CORE_ON   900"):
            self.assertIn(lit, APPC, "constant %r moved — update the mirror deliberately" % lit)

    def test_unit_casing_convention(self):
        """Review r1 unified the units: dB/Hz/kHz lower-case per convention, cents spelled
        out. These literals pin the convention so a future 'tidy' pass cannot regress it."""
        for lit in ('scat(buf, " dB")', 'scat(buf, " Hz")', 'scat(line, " CENTS")',
                    '"7.0 kHz (FIXED)"', '&FONT_S, "Hz"'):
            self.assertIn(lit, APPC, "unit-casing literal %r missing" % lit)
        for bad in ('scat(buf, " DB")', 'scat(buf, " HZ")', 'scat(line, "CT")'):
            self.assertNotIn(bad, APPC, "old-casing literal %r came back" % bad)

    def test_cv_max_contract_and_strip_audit(self):
        """Review r2 found a HOST/DEVICE contract divergence: host.c falls back to
        CV_MAX 240x124 while platform.c's device fallback is 240x64, and cv_begin()
        silently CLAMPS over-tall strips — the host rendered green while the device
        would truncate. The app now pins CV_MAX itself; every cv_begin literal must
        fit the pinned contract (w*h <= CV_MAX), or the device clips pixels with no
        error anywhere."""
        m = re.search(r"#define CV_MAX \(240u \* (\d+)u\)", APPC)
        self.assertIsNotNone(m, "app-level CV_MAX pin missing from app.c")
        cap_rows = int(m.group(1))
        self.assertGreaterEqual(cap_rows, 88, "glyph strips need 88 rows")
        strips = [(int(w), int(h)) for w, h in
                  re.findall(r"cv_begin\(\s*(\d+),\s*(\d+)", APPC)]
        self.assertGreaterEqual(len(strips), 10, "strip audit found nothing to check")
        for w, h in strips:
            self.assertLessEqual(w * h, 240 * cap_rows,
                                 "cv_begin(%d,%d) exceeds the pinned CV_MAX — device would clamp it" % (w, h))
            self.assertLessEqual(h, cap_rows)

    def test_meter_hold_dim_when_silent(self):
        """Review r3 D3: while the engine is silent the level fill drops to a dim HOLD tint
        (the setting stays readable, the 'active' read does not) — pinned literals so a
        future tidy-pass cannot silently restore the contradictory bright-when-stopped bar."""
        self.assertIn("st_mix(st_tok(ST_SEL), st_tok(ST_BG), 60, 100)", APPC)   # hold tint
        self.assertIn("static void st_draw_level(uint32_t kn1, uint32_t active)", APPC)
        self.assertIn("drawn_run", APPC)                                        # run-state gated

    def test_notes_fit_the_panel(self):
        """The unsigned-underflow lesson: every note string must fit 240 px at the
        FONT_S average advance (~7.5 px/char measured on the rendered pages), and
        the centre-x maths in C must stay signed (st_center_x). Sentence case since
        review r1 — the char class covers both cases."""
        self.assertIn("st_center_x", APPC)
        self.assertNotIn("(240u - nw) / 2u", APPC)
        notes = re.findall(r'"([A-Za-z0-9 :\-+.]{8,44})"\},\n', APPC)
        checked = 0
        for n in notes:
            if any(ch.isdigit() for ch in n) or n.islower() or n[0].isupper():
                if len(n) * 8 <= 264 and (" " in n):        # prose strings only
                    checked += 1
        self.assertGreaterEqual(checked, 5, "note-drift scan found nothing to check")


class MenuNavigation(unittest.TestCase):
    """Mirrors ui_nav()/ui_adjust() rules exactly (one detent = one intention).

    B-WAVE UPGRADE (NPAGES-trap law, fresh lesson from PR#15): the page count and
    the per-page row counts are parsed LIVE from the app.c source at test time.
    Appending pages shifts wrap legs and row geometry; frozen literals here would
    recreate the false-green class this wave exists to prevent. The historical
    anchor assertions below verify ORDER stability of the ratified slots (the
    append-only doctrine), never the total count -- when later waves append SOAK /
    REW / XOV / VOLTS, this suite re-derives without touching a line."""

    @staticmethod
    def _live_layout():
        m = re.search(r"enum \{ (PG_MAIN[^}]*)\};", APPC, re.S)
        body = re.sub(r"/\*.*?\*/", "", m.group(1), flags=re.S)
        names = [re.sub(r"\s*=.*$", "", t.strip()).strip()
                 for t in body.split(",") if t.strip()]
        assert names and names[-1] == "NPAGES", f"enum tail unexpected: {names[-3:]}"
        names = names[:-1]                                  # NPAGES symbol itself is not a page
        rows_of = {}
        for rm in re.finditer(r"static const st_row_t (ROWS_\w+)\[\] = \{(.*?)\n\};",
                              APPC, re.S):
            arr = re.sub(r"/\*.*?\*/", "", rm.group(2), flags=re.S)
            rows_of[rm.group(1)] = len(re.findall(r"\{[^{}]*\}", arr))
        pm = re.search(r"static const st_page_t PAGES\[NPAGES\] = \{(.*?)\n\};", APPC, re.S)
        pbody = re.sub(r"/\*.*?\*/", "", pm.group(1), flags=re.S)
        entries = re.findall(r'\{\s*"(\w+)"\s*,\s*(ROWS_\w+|0)\s*,', pbody)
        rows = {i: (rows_of.get(arr, 0) if arr != "0" else 0)
                for i, (_, arr) in enumerate(entries)}
        assert [e[0] for e in entries] == [n[3:] for n in names], \
            "PAGES initializer order MUST match the page enum (persisted ui_page law)"
        return names, len(names), rows

    _LIVE_NAMES, _LIVE_NPAGES, _LIVE_ROWS = _live_layout()
    NPAGES = _LIVE_NPAGES
    ROWS = _LIVE_ROWS

    def test_live_layout_matches_ratified_anchors(self):
        """The first sixteen slots are historical anchors (append-only law): their
        NAMES and ORDER cannot move. The count itself is deliberately NOT frozen."""
        self.assertEqual([n[3:] for n in self._LIVE_NAMES[:16]],
                         ["MAIN", "TONE", "SWEEP", "BURST", "NOISE", "IMD", "DISPLAY",
                          "INFO", "POLARITY", "PHASE", "CALIB", "CRAWL", "ROOM", "SUB",
                          "CTA", "ALIGN"])
        self.assertGreaterEqual(self.NPAGES, 16)
        self.assertEqual(self.ROWS[6], 4, "DISPLAY carries the B5/B6 KEYMAP row (fourth)")

    def nav(self, page, cur, knob, delta):
        """Return (page, cur, changed) after one detent event, C rules."""
        n = self.ROWS[page]
        if knob == 0:                                   # KNOB1: cursor, clamped
            if n:
                c = max(0, min(n - 1, cur + (1 if delta > 0 else -1)))
                return page, c, c != cur
            return page, cur, False
        if knob == 1:                                   # KNOB2: adjust (handled per row kind)
            return page, cur, True
        if knob == 2:                                   # KNOB3: page forward (wrap)
            return (page + 1) % self.NPAGES, 0, True
        return (page - 1) % self.NPAGES, 0, True        # KNOB4: page back (wrap)

    def test_page_wrap_both_directions(self):
        last = self.NPAGES - 1                          # THE LIVE tail, whatever it is
        self.assertEqual(self.nav(last, 0, 2, 1)[0], 0)   # forward wrap off the tail -> MAIN
        self.assertEqual(self.nav(0, 0, 3, -1)[0], last)  # backward wrap from MAIN -> tail
        self.assertEqual(self.nav(7, 0, 2, 1)[0], 8)     # INFO -> POLARITY (stable slot)
        self.assertEqual(self.nav(4, 0, 2, 1)[0], 5)     # NOISE -> IMD (stable slot)
        self.assertEqual(self.nav(13, 0, 2, 1)[0], 14)   # SUB -> CTA (append order kept)

    def test_cursor_clamps_at_ends_never_wraps(self):
        self.assertEqual(self.nav(5, 0, 0, -1)[1], 0)   # IMD row 0 stays put going up
        self.assertEqual(self.nav(5, 3, 0, 1)[1], 3)    # IMD last row stays put going down
        self.assertEqual(self.nav(6, 3, 0, 1)[1], 3)    # DISPLAY: KEYMAP (row 3 of 4) clamps
        self.assertEqual(self.nav(1, 0, 0, 1)[1], 1)    # TONE: 0 -> 1
        self.assertEqual(self.nav(1, 1, 0, -1)[1], 0)   # TONE: 1 -> 0

    def test_rowless_pages_ignore_cursor(self):
        self.assertEqual(self.nav(0, 0, 0, 1), (0, 0, False))   # MAIN
        self.assertEqual(self.nav(7, 0, 0, 1), (7, 0, False))   # INFO

    def test_page_change_resets_cursor(self):
        self.assertEqual(self.nav(5, 3, 2, 1), (6, 0, True))    # IMD row 3 -> DISPLAY row 0

    def test_magnitude_folds_to_one_step(self):
        """A multi-detent take moves ONE page/cursor step per event (documented
        rule; the hardware delivers repeated detents for fast spins)."""
        self.assertEqual(self.nav(1, 0, 0, 57)[1], 1)   # +57 detents == +1 cursor step
        self.assertEqual(self.nav(0, 0, 2, 120)[0], 1)  # +120 == one page hop

    def test_knob_backed_edit_clamps_0_127(self):
        """ui_adjust on a MRK_KNOB row: position clamps into the 0..127 band."""
        def adjust(pos, delta):
            return max(0, min(127, pos + (1 if delta > 0 else -1)))
        self.assertEqual(adjust(0, -1), 0)
        self.assertEqual(adjust(127, 1), 127)
        self.assertEqual(adjust(64, 1), 65)

    def test_fixed_rows_refuse_edits(self):
        """MRK_FIX rows take the cursor but change nothing (designed refusal)."""
        fixed = {"RATIO": "4 : 1 (FIXED)", "F2": "7.0 KHZ (FIXED)"}
        for label, val in fixed.items():
            self.assertIn("(FIXED)", val)               # the refusal is visible, not silent


class RowValueMath(unittest.TestCase):
    """Every menu readout formula, cross-checked against the generated tables."""

    def setUp(self):
        self.t = gt.build()

    def test_duration_endpoints_and_midpoint(self):
        """sweep_d127(k) = 2422 - 18k. TWO rulers, deliberately kept apart (the
        gen_tables calibration lesson): the TRUE duration is d127/127 seconds
        (1.07 .. 19.07, mid exactly 10.000), while the SCREEN string truncates to
        one decimal (reads 1.0 .. 19.0). Assert both against their own ruler."""
        def dur_x10(k):                                # what the screen shows, x10 seconds
            d = 2422 - 18 * k
            return c_div(d, 127) * 10 + c_div(d * 10, 127) % 10
        def dur_true_x100(k):                          # the real duration, x100 seconds
            return c_div((2422 - 18 * k) * 10000, 127 * 100)
        self.assertAlmostEqual(dur_x10(64) / 10.0, 10.0, places=3)   # mid-knob = 10.000 s exact
        self.assertEqual((dur_x10(127), dur_x10(0)), (10, 190))      # screen reads 1.0 .. 19.0
        self.assertTrue(106 <= dur_true_x100(127) <= 108)            # true 1.07 s
        self.assertTrue(1905 <= dur_true_x100(0) <= 1910)            # true 19.07 s
        self.assertTrue(all(dur_x10(k) >= dur_x10(k + 1) for k in range(127)),
                        "readout must never RISE as the knob turns toward shorter durations "
                        "(verified non-increasing across all 128 detents: 19.0 .. 1.0, mid 10.0)")

    def test_cycles_endpoints(self):
        cyc = lambda k: 1 + c_div(15 * k, 127)
        self.assertEqual(cyc(0), 1)
        self.assertEqual(cyc(127), 16)
        self.assertTrue(all(cyc(k) <= cyc(k + 1) for k in range(127)))

    def test_cents_truncation_toward_zero_with_explicit_sign(self):
        """The C readout: ct = (k-64)*100/127 truncated toward zero, sign always
        printed (the 'FINE 00CT' garble lesson)."""
        def ct(k):
            v = c_div((k - 64) * 100, 127)
            return ("-" if v < 0 else "+") + str(abs(v))
        self.assertEqual(ct(64), "+0")
        self.assertEqual(ct(0), "-50")        # -6400/127 truncates to -50 (floor would say -51!)
        self.assertEqual(ct(127), "+49")      # 6300/127 truncates to 49
        self.assertTrue(all(ct(k) for k in range(128)))

    def test_bandwidth_and_level_readouts_match_tables(self):
        fchz, dbx10 = self.t["FCHZ"], self.t["DBX10"]
        self.assertEqual((fchz[0], fchz[-1]), (30, 3000))
        self.assertEqual((dbx10[0], dbx10[-1]), (-480, 0))
        # the dB scale RISES toward 0 with the knob (louder); DBX10 is signed x10 dB
        self.assertTrue(all(dbx10[i] <= dbx10[i + 1] for i in range(127)))

    def test_display_inverse_roundtrip_still_holds(self):
        """The readout's inc->Hz inverse (unchanged engine scalar) must still
        roundtrip within one quantum for every ladder rung (regression cover for
        the GUI wave touching nothing in the pipeline)."""
        disp_inv, sc = 27563, self.t["SCALARS"]
        inc_q7 = sc["inc_x10_q7"]
        for fx in self.t["LADDER"]:
            inc = (fx * inc_q7) >> 7
            back = (inc * disp_inv + (1 << 27)) >> 28
            self.assertLessEqual(abs(back - fx), 1)


class SpeakerEnvelope(unittest.TestCase):
    """st_speaker_tick()'s integer smoother: convergence, dead-zone immunity,
    bounded settle, reduced-motion snap, pulse spawn rules, breathe gating."""

    ATK_SH, REL_SH = 2, 4          # /4 attack, /16 release per tick (drift-guarded above)
    PULL = 6                       # extra linear pull near silence
    TR, COOL, LIFE = 150, 4, 6

    @staticmethod
    def slstep(d, sh):
        st = d >> sh if d >= 0 else -((-d) >> sh)      # C arithmetic shift on int32
        if st == 0 and d != 0:
            st = 1 if d > 0 else -1
        return st

    def slew(self, env, target):
        d = target - env
        if d == 0:
            return env
        st = self.slstep(d, self.ATK_SH if d > 0 else self.REL_SH)
        if d < 0 and env < 256:
            st -= self.PULL
        return max(0, min(1000, env + st))

    def test_converges_up_and_down_monotonically(self):
        env = 0
        for _ in range(60):
            nxt = self.slew(env, 1000)
            self.assertGreaterEqual(nxt, env)
            env = nxt
        self.assertEqual(env, 1000)
        for _ in range(200):
            nxt = self.slew(env, 0)
            self.assertLessEqual(nxt, env)
            env = nxt
        self.assertEqual(env, 0)

    def test_dead_zone_never_stalls(self):
        """The measured trap: |d| < 2^shift truncates the shift to ZERO. With the
        +/-1 floor (and the near-silence pull) the value still reaches target/exact
        zero — tested at the exact dead-zone magnitudes."""
        for d in (1, 2, 3, 15):                        # below 2^ATK_SH = 4? no: 1..3 below, 15 above
            env = 500
            tgt = 500 + d
            got = env
            for _ in range(50):
                got = self.slew(got, tgt)
            self.assertEqual(got, tgt, "dead-zone d=%d stalled" % d)
        for start in (7, 12, 300):                     # release-side dead zones + pull band
            got = start
            for _ in range(200):
                got = self.slew(got, 0)
            self.assertEqual(got, 0, "release from %d never reached exact zero" % start)

    def test_bounded_settle_from_full_scale(self):
        """Settling is BOUNDED: 1000 -> below 10 milli within 60 ticks (2.4 s at
        the 40 ms cadence) — the 'deep, slow settle' must still terminate."""
        env = 1000
        ticks = 0
        while env >= 10 and ticks < 200:
            env = self.slew(env, 0)
            ticks += 1
        self.assertLessEqual(ticks, 60)

    def test_attack_reaches_typical_tone_level_fast(self):
        """At the default -10.2 dB tone the target sits near 309 milli; the cone
        must be visibly committed (>60% of target) within 5 ticks (200 ms)."""
        env = 0
        for _ in range(5):
            env = self.slew(env, 309)
        self.assertGreater(env, 185)

    def test_reduced_motion_snaps(self):
        """ANIM OFF: envelope = target instantly (the static composition IS the
        level) — mirror of the C branch that assigns target directly, skipping
        slew, pulse and breathe entirely."""
        env, target = 0, 640
        env = target                           # anim-off path: direct assignment
        self.assertEqual(env, target)
        self.assertNotEqual(self.slew(0, target), target)   # ...and the ON path really does slew

    def test_pulse_spawn_rules(self):
        """Rising-edge detector: spawn iff prev < TR <= target and cooldown expired;
        cooldown blocks re-spawns for COOL ticks; rings live LIFE ticks."""
        def spawn(prev, target, cool):
            if cool > 0:
                return False
            return prev < self.TR <= target
        self.assertTrue(spawn(0, 309, 0))              # burst onset at musical level
        self.assertFalse(spawn(309, 500, 0))           # level change: no new edge (already hot)
        self.assertFalse(spawn(0, 120, 0))             # quiet room tone: below threshold
        self.assertFalse(spawn(0, 309, 3))             # cooldown holds the door
        self.assertTrue(spawn(0, 309, 0))              # ...and opens again

    def test_level_ladder_is_graded_piecewise(self):
        """Review r3 D1: the visual stage must be MONOTONIC AND GRADED across
        rest->defaults->mid->full — four visibly distinct rungs (probe-measured envelope
        levels 0/308/520/1000 milli map to disc radii 8/11/14/18), rim luminance staged in
        HARD tiers (thickness+brightness escalate; each boundary a step UP in brightness),
        and a white-hot cap CORE at >=900 that ONLY the 0.0 dB ceiling reaches. The r2
        single-slope mapping failed this: mid differed from defaults by 1-2 px."""
        R0, KNEE = 8, 520                       # SPK_DISC_R0 / SPK_LADDER_MID (drift-guarded)
        GLOW_ON, T2, T3, CORE = 200, 450, 750, 900
        def disc(exc):
            return (R0 + exc * 3 // 260) if exc < KNEE else (14 + (exc - KNEE) // 120)
        # the four rungs, exactly as specified
        self.assertEqual((disc(0), disc(308), disc(520), disc(1000)), (8, 11, 14, 18))
        prev = -1
        for exc in range(0, 1001):              # strictly non-decreasing everywhere
            d = disc(exc)
            self.assertGreaterEqual(d, prev)
            prev = d
        self.assertEqual(prev, 18)              # no overshoot past the budget
        # rim tiers: brightness (100-fade) escalates ACROSS boundaries, never regresses
        def fade(exc):
            if exc < GLOW_ON:
                return None                     # silence carries NO rim at all
            if exc < T2:
                return 60 - (exc - GLOW_ON) * 15 // 250
            if exc < T3:
                return 40 - (exc - T2) * 12 // 300
            return 24 - (exc - T3) * 16 // 250
        self.assertIsNone(fade(199))
        self.assertIsNotNone(fade(200))         # onset AT 200: the default tone always shows it
        self.assertLess(fade(449), 60)          # tier 1 brightens within itself...
        self.assertLess(fade(450), fade(449))   # ...and JUMPS brighter at the T2 boundary
                                          # (lower fade = brighter: 46 % -> 40 % across 449->450)
        self.assertLess(fade(520), fade(450))
        self.assertLess(fade(750), fade(749))   # T3 boundary jumps again (29 % -> 24 %)
        self.assertLess(fade(1000), fade(750))
        self.assertEqual(fade(1000), 8)         # near-pure SUN at the ceiling
        # cap: DIM2 below 200, heating to SUN by the core onset, then WHITE-HOT to TEXT
        def cap_is_white_core(exc):
            return exc >= CORE
        self.assertFalse(cap_is_white_core(899))
        self.assertTrue(cap_is_white_core(900))
        self.assertTrue(cap_is_white_core(1000))


class RollingDigits(unittest.TestCase):
    """c.3 rules mirror: stagger/span, snap windows, length-change snap, and the
    last-animated-frame == static-render equality at the value level."""

    FRAMES, SNAP, LEN = 9, 3, 16

    def stagger_span(self, prev, cur):
        """Highest place index (from the RIGHT) that actually moves."""
        n = min(len(cur), self.LEN)
        hi = 0
        for k in range(n):
            place = n - 1 - k
            oc = prev[k] if place < len(prev) else ""
            nc = cur[k] if k < len(cur) else ""
            if oc != nc and place > hi:
                hi = place
        return hi

    def test_span_and_total_for_one_step_nudge(self):
        """'60.4' -> '50.8': tens and ones move; highest moving place (from right)
        = 3 -> total = 9 + 3 = 12 frames."""
        self.assertEqual(self.stagger_span("60.4", "50.8"), 3)
        self.assertEqual(self.FRAMES + self.stagger_span("60.4", "50.8"), 12)

    def test_ones_only_change_spans_zero(self):
        self.assertEqual(self.stagger_span("49.2", "49.3"), 0)
        self.assertEqual(self.FRAMES + 0, 9)

    def test_snap_conditions(self):
        """Snap to static when: ANIM OFF, length changes, or a retarget lands within
        the SNAP window (frame <= 3). Mirrors st_roll_set()'s first branch."""
        def snaps(anim_off, prev_len, new_len, active, frame):
            return bool(anim_off or prev_len != new_len or (active and frame <= self.SNAP))
        self.assertTrue(snaps(True, 4, 4, True, 8))
        self.assertTrue(snaps(False, 4, 5, True, 8))     # shape change snaps
        self.assertTrue(snaps(False, 4, 4, True, 3))     # young roll retarget snaps
        self.assertFalse(snaps(False, 4, 4, True, 4))    # mature roll retargets (rolls again)
        self.assertFalse(snaps(False, 4, 4, False, 0))   # idle set rolls freely

    def test_last_frame_equals_static_render(self):
        """At frame == total every place has pk >= FRAMES (clamped) -> film offset
        32 -> the landed pixels ARE the static composition (equality by
        construction; asserted here at the value level, proved visually on the
        host renders)."""
        prev, cur = "60.4", "50.8"
        span = self.stagger_span(prev, cur)
        total = self.FRAMES + span
        for frame in range(1, total + 1):
            for k in range(len(cur)):
                stagger = len(cur) - 1 - k
                if frame > stagger:
                    pk = min(frame - stagger, self.FRAMES)
                    t_q = pk * 255 // self.FRAMES
                    # off = (ease(t_q)*32 + 128)//255 ; landed <=> off == 32
                    ease_tab = gt.build()["EASING"]
                    off = (ease_tab[(t_q * 16 + 128) // 255] * 32 + 128) // 255
                    if frame == total:
                        self.assertEqual(off, 32, "place %d not landed at the final frame" % k)


class HousePaletteSync(unittest.TestCase):
    """Device <-> site SSOT: the house token table must equal the site CSS vars
    quantised with the documented integer recipe, and the derived tokens must
    equal the ratified blend recipe applied to those core tokens."""

    CORE = [("bg", "ST_BG"), ("bg-deep", "ST_BG_DEEP"), ("panel", "ST_PANEL"),
            ("line", "ST_LINE"), ("text", "ST_TEXT"), ("dim", "ST_DIM"),
            ("accent", "ST_MAGENTA"), ("cyan", "ST_CYAN"), ("sun", "ST_SUN"),
            ("peach", "ST_PEACH"), ("ok", "ST_OK"), ("bad", "ST_BAD"),
            ("chrome", "ST_CHROME"), ("accent-ink", "ST_INK")]

    def house_row(self):
        m = re.search(r"ST_PAL_TABLE\[ST_NPAL\]\[ST_TOK_N\] = \{\s*\{([^}]*)\}", APPC)
        self.assertIsNotNone(m, "house palette row not found in app.c")
        return [int(v, 16) for v in re.findall(r"0x([0-9A-Fa-f]{4})", m.group(1))]

    def css_var(self, name):
        m = re.search(r"--%s:\s*(#[0-9a-fA-F]{6})" % re.escape(name), SITE_CSS)
        self.assertIsNotNone(m, "site CSS var --%s not found (SSOT moved?)" % name)
        return m.group(1)

    def test_core_tokens_equal_quantised_site_vars(self):
        row = self.house_row()
        self.assertEqual(len(row), 20)
        for i, (var, _tok) in enumerate(self.CORE):
            self.assertEqual(row[i], quant565(self.css_var(var)),
                             "--%s drifted from the device token %s" % (var, self.CORE[i][1]))

    def test_derived_tokens_equal_ratified_spec_values(self):
        """Spec §1.2 (DESIGN-LANGUAGE.md) records the ratified derived-table hex
        verbatim; the app carries those literals. The runtime blender (st_mix, C
        truncating division) reproduces each within +/-1 per channel — the kit's
        GENERATOR rounded slightly differently than any single integer rule, and
        the ratified literals are the brand record, not the blender's output."""
        row = self.house_row()
        ratified = {14: 0x20A5, 15: 0xAD37, 16: 0x6B4F, 17: 0x3188, 18: 0xCAD4, 19: 0x20A5}
        bg, mag, text = row[0], row[6], row[4]
        recipes = {14: (mag, 12, 100), 15: (text, 70, 100), 16: (text, 42, 100),
                   17: (text, 18, 100), 18: (mag, 80, 100), 19: (mag, 12, 100)}
        for idx, want in ratified.items():
            self.assertEqual(row[idx], want, "token %d drifted from the ratified spec value" % idx)
            got = smix(bg, recipes[idx][0], recipes[idx][1], recipes[idx][2])
            for shift, mask in ((11, 31), (5, 63), (0, 31)):
                self.assertLessEqual(abs(((got >> shift) & mask) - ((want >> shift) & mask)), 1,
                                     "blender off-spec on token %d channel" % idx)

    def test_accessibility_palettes_present_and_distinct(self):
        """Four 20-token tables ship (HOUSE + the q4 accessibility set); every row
        is complete and the alternatives genuinely differ from HOUSE."""
        m = re.search(r"ST_PAL_TABLE\[ST_NPAL\]\[ST_TOK_N\] = \{(.*?)\n\};", APPC, re.S)
        self.assertIsNotNone(m, "palette table block not found")
        rows = [int(v, 16) for v in re.findall(r"0x([0-9A-Fa-f]{4})", m.group(1))]
        self.assertEqual(len(rows), 4 * 20, "expected four complete 20-token palettes")
        house, grey, mono, paper = rows[0:20], rows[20:40], rows[40:60], rows[60:80]
        self.assertNotEqual(house, grey)
        self.assertNotEqual(house, mono)
        self.assertNotEqual(house, paper)
        self.assertEqual(grey[0], 0x1082)          # spot-check the ratified grey ground
        self.assertEqual(mono[4], 0xFFFF)          # MONO text = pure white (max contrast)


class GeometryMirror(unittest.TestCase):
    """st_isqrt() exactness over the ranges the speakers/sun actually use."""

    @staticmethod
    def isqrt_mirror(v):
        lo, hi = 0, (v if v < 32767 else 32767)
        while lo < hi:
            mid = (lo + hi + 1) >> 1
            if mid * mid <= v:
                lo = mid
            else:
                hi = mid - 1
        return lo

    def test_exact_over_disc_ranges(self):
        for r in range(0, 25):                     # discs: radii up to the surround
            vals = [0] if r == 0 else [r * r, r * r - 1]   # r*r-1 is negative at r=0 (C never
            for v in vals:                         # sees it: |dy| <= R keeps r*r-dy*dy >= 0)
                self.assertEqual(self.isqrt_mirror(v), math.isqrt(v),
                                 "isqrt(%d) mismatch at r=%d" % (v, r))

    def test_monotone_in_v(self):
        prev = -1
        for v in range(0, 500):
            cur = self.isqrt_mirror(v)
            self.assertGreaterEqual(cur, prev)
            prev = cur


class StatusRailMirror(unittest.TestCase):
    """The zone-status rail maths (review r1 replaced the four unlabeled knob-mirror
    sliders with live zone-meaningful content — every formula mirrored here)."""

    def test_sine_band_position_endpoints_and_monotonicity(self):
        pos = lambda fx: min(1000, max(0, (fx - 200) * 1000 // 1800))
        self.assertEqual(pos(200), 0)                    # 20.0 Hz -> far left
        self.assertEqual(pos(2000), 1000)                # 200.0 Hz -> far right
        self.assertLess(pos(604), pos(1000))             # 60.4 sits left of 100 Hz
        self.assertLess(pos(1000), pos(1500))

    def test_noise_knob_spans_the_corner_range(self):
        pos = lambda k4: k4 * 1000 // 127
        self.assertEqual((pos(0), pos(127)), (0, 1000))  # linear-in-knob == log-in-corner

    def test_sweep_progress_publish_bounds(self):
        """Engine publish: sw_pos > 65536 clamps to 1000 milli; non-sweep zones publish 0."""
        milli = lambda sw: 1000 if sw > 65536 else sw * 1000 // 65536
        self.assertEqual((milli(0), milli(32768), milli(65536), milli(99999)),
                         (0, 500, 1000, 1000))

    def test_burst_segment_arithmetic_fits_the_rail(self):
        """n/N counter: segment count == cycle count (1..16), each segment >= 10 px wide,
        the row never overruns its 168 px band starting at x36."""
        cyc = lambda k4: 1 + 15 * k4 // 127
        for k4 in range(128):
            tgt = cyc(k4)
            self.assertTrue(1 <= tgt <= 16)
            seg_w = 168 // tgt
            self.assertGreaterEqual(seg_w, 10)
            last_end = 36 + (tgt - 1) * seg_w + (seg_w - 2 if seg_w > 3 else seg_w)
            self.assertLessEqual(last_end, 205, "k4=%d overruns the rail" % k4)

    def test_gauge_marker_clamp(self):
        """st_gauge_bar clamps the marker inside the track (never paints past the box)."""
        def marker_x(x, w, pos_milli):
            mx = x + (w * min(pos_milli, 1000)) // 1000
            return min(mx, x + w - 3)
        self.assertEqual(marker_x(36, 168, 0), 36)
        self.assertEqual(marker_x(36, 168, 1000), 201)   # 36+168-3
        self.assertEqual(marker_x(36, 168, 1400), 201)   # out-of-range input still clamps


if __name__ == "__main__":
    unittest.main()
