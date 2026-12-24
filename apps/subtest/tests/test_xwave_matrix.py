#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""SUBTEST x-wave control/persistence/LED-matrix unit tests (the owner-field-report wave).

Pure-python mirrors of the integer contracts the firmware carries for:
  * the defensive all-seven encoder drain + alias routing matrix (field-bug fix),
  * the upper-register key shortcuts (band anchors landed on the committed LADDER,
    context steps) and the 27/27 key accounting,
  * state recording (persist record layout, epoch + range refusal truth table,
    settle/wear arithmetic),
  * the panel LED choreography duty/phase/chase arithmetic (NON-RGB, mono layers).

Same house pattern as test_engine_math.py / test_menu_math.py: every measured bug
becomes a regression test for the next child; the C side stays declarative and these
literals must not move silently. Drift guards read src/app.c as source text so a
refactor that drops a mapping or reorders the routing fails loudly here.
Run:  python3 -m unittest discover -s apps/subtest/tests -v
Stdlib only; numpy NOT required.
"""
import json
import re
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
APP = HERE.parent
ROOT = APP.parents[1]                      # apps/subtest/tests -> apps/subtest -> apps -> root
sys.path.insert(0, str(APP / "scripts"))
import gen_tables as gt                    # noqa: E402  (single source of truth for the tables)

APPC = (APP / "src" / "app.c").read_text(encoding="utf-8")
META = json.loads((APP / "app.json").read_text(encoding="utf-8"))

# --- shared constants mirrored from the firmware -------------------------------------------
NP = 4                                     # knobs: freq / level / pattern / context
# P1 appended four wave-guide pages AFTER INFO (persisted ui_page 0..7 keep their meaning):
# MAIN TONE SWEEP BURST NOISE IMD DISPLAY INFO | POLARITY PHASE CALIB CRAWL
NPAGES = 12
PAGE_ROWS = {0: 0, 1: 2, 2: 1, 3: 1, 4: 2, 5: 4, 6: 3, 7: 0,
             8: 4, 9: 4, 10: 4, 11: 4}   # PAGES[].n in order (NOISE gained the BAND row)
# B-WAVE schema-2: the epoch is parsed LIVE from source (frozen-literal trap law).
# The bump 1 -> 2 is mission-directed work (B4 calibration / B5-B6 keymap / B2 soak
# preference seats; the flags byte was schema-saturated by A8). The mirror follows
# the source; test_epoch_constant_and_diagnostic_strings_in_source STILL pins the
# literal so every future bump forces an explicit conversation. Note: PAGE_ROWS/NPAGES
# above are the X-WAVE-era historical snapshot (12 pages); the live enum truth is
# parsed in tests/test_bwave_features.py::parse_page_enum (append-only anchors asserted).
ST_PERSIST_EPOCH = int(re.search(r"#define ST_PERSIST_EPOCH\s+(\d+)u", APPC).group(1))
ST_PERSIST_SETTLE_MS = 2000


def c_div(n, d):
    """C integer division: truncation toward zero (Python // floors)."""
    q = abs(n) // abs(d)
    return q if (n >= 0) == (d >= 0) else -q


class EncoderRoutingMatrix(unittest.TestCase):
    """The field-bug fix: ALL SEVEN encoder ids drained, routed by an explicit alias table.

    Root cause (owner field report 2026-12-23): v0.3 drained only ENC_KNOB1..4 (ids 2..5);
    a panel wiring SELECT/ALGORITHM/PRESETS to ids 0/1/6 left their detents unread forever
    ('only the Master volume works'). The fix drains 0..6 and routes via a static matrix that
    PRESERVES the legacy v0.3 semantics exactly (frozen WAV-sha contract) while ADDING aliases.
    """

    # physical id -> logical knob index (freq=0, level=1, pattern=2, context=3)
    ROUTING = {
        0: 0,   # ENC_SELECT    -> freq     (alias)
        1: 1,   # ENC_ALGORITHM -> level    (alias)
        2: 0,   # ENC_KNOB1     -> freq     (LEGACY)
        3: 1,   # ENC_KNOB2     -> level    (LEGACY)
        4: 2,   # ENC_KNOB3     -> pattern  (LEGACY)
        5: 3,   # ENC_KNOB4     -> context  (LEGACY)
        6: 2,   # ENC_PRESETS   -> pattern  (alias)
    }

    def test_legacy_semantics_preserved(self):
        """ids 2..5 keep their exact v0.3 roles -- the frozen WAV-sha contract depends on it."""
        self.assertEqual((self.ROUTING[2], self.ROUTING[3], self.ROUTING[4], self.ROUTING[5]),
                         (0, 1, 2, 3), "legacy KNOB1..4 -> freq/level/pattern/context MUST hold")

    def test_aliases_cover_select_algorithm_presets(self):
        """The three previously-dead ids now reach real functions."""
        self.assertEqual((self.ROUTING[0], self.ROUTING[1], self.ROUTING[6]), (0, 1, 2))

    def test_routing_targets_in_range(self):
        for eid, logical in self.ROUTING.items():
            self.assertLess(logical, NP, "encoder %d routes out of the knob array" % eid)

    def test_drain_covers_all_seven_ids(self):
        """The drain loop must walk 0..6 (literal 7 bound), not just the legacy 2..5."""
        self.assertIn("for (eid = 0; eid < 7u; eid++)", APPC,
                      "the all-seven encoder drain regressed -- ids 0/1/6 would go unread again")
        self.assertIn("fm1_enc_take(eid)", APPC)

    def test_every_id_has_an_explicit_case(self):
        """No silent omission: each physical id appears as a named case in the routing switch."""
        for name in ("ENC_SELECT", "ENC_ALGORITHM", "ENC_KNOB1", "ENC_KNOB2",
                     "ENC_KNOB3", "ENC_KNOB4", "ENC_PRESETS"):
            self.assertIn("case %s:" % name, APPC, "routing switch missing case %s" % name)

    def test_additive_accumulation_is_safe(self):
        """Multiple ids mapping to one knob accumulate (redundant panels stay coherent)."""
        self.assertIn("deltas[logical] += s;", APPC)
        # two ids -> same logical knob is allowed and sums
        freq_sources = [e for e, l in self.ROUTING.items() if l == 0]
        self.assertGreaterEqual(len(freq_sources), 2, "freq should have legacy + alias sources")


class UpperRegisterKeys(unittest.TestCase):
    """Scope A': the 15 formerly-unmapped keys are accounted; the 7 upper-register shortcuts
    land frequency band anchors on the COMMITTED LADDER and step the context knob. Main-loop
    P[]/KN[] writes only (glide-mediated like a knob turn); never posted to ev_q."""

    ANCHOR_HZ = [20, 40, 80, 120, 200]          # the five band anchors, in ascending-key order
    ANCHOR_POS = [0, 38, 76, 99, 127]           # KN[0] positions hardcoded in app.c
    UP_MASK = 0x07F00000                          # note bits 20..26 = C#5 D5 D#5 E5 F5 F#5 G5

    def setUp(self):
        self.lad = gt.build()["LADDER"]           # 0.1 Hz units, log 200..2000, len 128

    def test_mask_is_bits_20_through_26(self):
        self.assertEqual(self.UP_MASK, sum(1 << b for b in range(20, 27)))
        self.assertIn("0x07F00000u", APPC)

    def test_anchor_positions_are_nearest_ladder_rungs(self):
        """Each hardcoded anchor position is the NEAREST LADDER rung to its target frequency."""
        for hz, pos in zip(self.ANCHOR_HZ, self.ANCHOR_POS):
            target = hz * 10                                   # 0.1 Hz units
            nearest = min(range(len(self.lad)), key=lambda i: abs(self.lad[i] - target))
            self.assertEqual(nearest, pos,
                             "%d Hz anchor: app.c uses KN0=%d but nearest rung is %d" % (hz, pos, nearest))

    def test_anchors_within_one_and_a_half_percent_of_target(self):
        """Landing is approximate by design (a band anchor, not a calibrated tone): assert the
        realised frequency stays inside 1.5% so the shortcut is musically honest."""
        for hz, pos in zip(self.ANCHOR_HZ, self.ANCHOR_POS):
            realised = self.lad[pos] / 10.0
            self.assertLess(abs(realised - hz) / hz, 0.015,
                            "%d Hz anchor lands at %.2f Hz (>1.5%% off)" % (hz, realised))

    def test_anchor_literals_present_in_source(self):
        for pos in self.ANCHOR_POS:
            self.assertRegex(APPC, r"KN\[0\] = %d;\s*P\[0\] = %d;" % (pos, pos),
                             "band-anchor KN0/P0=%d assignment missing" % pos)

    def test_context_steps_clamp_to_byte_range(self):
        """F#5/G5 nudge KN[3] by -1/+1 with a 0..127 clamp (same band as every other knob)."""
        def step(v, d):
            return max(0, min(127, v + d))
        self.assertEqual(step(0, -1), 0)
        self.assertEqual(step(127, 1), 127)
        self.assertEqual(step(64, 1), 65)
        self.assertIn("int32_t x = (int32_t)KN[3] - 1;", APPC)
        self.assertIn("int32_t x = (int32_t)KN[3] + 1;", APPC)

    def test_white_key_nudge_path_unchanged(self):
        """The ratified 12-white cumulative trim grammar is byte-identical (frozen contract)."""
        self.assertIn("if (down >> k & 1u) ev_post(k);", APPC)
        self.assertIn("static const uint8_t KB[12]", APPC)

    def test_twentyseven_keys_accounted(self):
        """12 whites (nudge) + 7 upper shortcuts + 8 documented-unused blacks = 27."""
        self.assertEqual(12 + 7 + 8, 27)
        # the eight lower blacks are named as intentionally unused in the comment block
        self.assertIn("8 lower blacks", APPC)
        self.assertIn("no phantom affordance", APPC)


class PersistenceContract(unittest.TestCase):
    """Workstream C: record layout, epoch + range refusal truth table, settle/wear arithmetic.

    Platform facts are verified from subcore platform.c/store.h (CRC32+magic+len validation,
    header-last atomicity, ~100k-cycle NOR wear); these tests mirror the APP-side contract.
    """

    def _rec(self, epoch=ST_PERSIST_EPOCH, kn=(61, 100, 10, 64), ui_page=0, ui_cur=0,
             ui_vals=(1, 0, 0), flags=0, keymap=0, cal_dv=0, actrim=0, soak_prog=0):
        return {"epoch": epoch, "kn": list(kn), "ui_page": ui_page, "ui_cur": ui_cur,
                "ui_vals": list(ui_vals), "flags": flags,
                "keymap": keymap, "cal_dv": cal_dv, "actrim": actrim, "soak_prog": soak_prog}

    def _valid(self, r):
        """Mirror of st_persist_valid() -- the refusal truth table."""
        if r["epoch"] != ST_PERSIST_EPOCH:
            return False
        for v in r["kn"]:
            if v > 127:
                return False
        p = r["ui_page"]
        if p >= NPAGES:
            return False
        n = PAGE_ROWS[p]
        if n == 0:
            if r["ui_cur"] != 0:
                return False
        elif r["ui_cur"] >= n:
            return False
        if r["ui_vals"][0] > 1:
            return False
        if r["ui_vals"][1] > 2:
            return False
        if r["ui_vals"][2] > 3:
            return False
        # B-WAVE schema-2 range layer (refusal layer 3): mirrors st_persist_valid()'s
        # new-field gates exactly (exhaustive proofs live in test_bwave_features.py).
        if r.get("keymap", 0) > 2:
            return False                  # ANCHORS / ISO / CHROMATIC
        if r.get("cal_dv", 0) > 600:
            return False                  # decivolts, 60.0 V ceiling
        if r.get("actrim", 0) > 1:
            return False                  # shelf OFF / ON
        if r.get("soak_prog", 0) > 2:
            return False                  # LADDER / NOISE / MIXED
        if r.get("flags", 0) > 0x07:      # P1: bits 3-7 must be zero (band <= 3, pol <= 1)
            return False                  # NOTE: historical P1-era lens kept self-consistent;
        return True                       # the LIVE app.c saturates the flags byte (A8 doctrine,
                                          # canonical truth in tests/test_adopt_features.py)

    def test_default_record_is_valid(self):
        self.assertTrue(self._valid(self._rec()))

    def test_stale_epoch_refused(self):
        """A schema bump must refuse older data cleanly -> factory defaults, never applied."""
        self.assertFalse(self._valid(self._rec(epoch=ST_PERSIST_EPOCH - 1)))
        self.assertFalse(self._valid(self._rec(epoch=ST_PERSIST_EPOCH + 1)))

    def test_out_of_range_knob_refused(self):
        self.assertFalse(self._valid(self._rec(kn=(128, 0, 0, 0))))
        self.assertFalse(self._valid(self._rec(kn=(0, 0, 0, 255))))
        self.assertTrue(self._valid(self._rec(kn=(127, 127, 127, 127))))

    def test_page_and_cursor_bounds(self):
        self.assertFalse(self._valid(self._rec(ui_page=NPAGES)))       # page out of table
        self.assertFalse(self._valid(self._rec(ui_page=1, ui_cur=2)))  # TONE has 2 rows (0..1)
        self.assertTrue(self._valid(self._rec(ui_page=1, ui_cur=1)))
        self.assertFalse(self._valid(self._rec(ui_page=5, ui_cur=4)))  # IMD has 4 rows (0..3)

    def test_empty_page_requires_zero_cursor(self):
        """MAIN(0)/INFO(7) have no rows: only ui_cur==0 is valid there."""
        self.assertFalse(self._valid(self._rec(ui_page=0, ui_cur=1)))
        self.assertTrue(self._valid(self._rec(ui_page=0, ui_cur=0)))
        self.assertTrue(self._valid(self._rec(ui_page=7, ui_cur=0)))

    def test_display_pref_bounds(self):
        self.assertFalse(self._valid(self._rec(ui_vals=(2, 0, 0))))    # animation > 1
        self.assertFalse(self._valid(self._rec(ui_vals=(0, 3, 0))))    # backdrop > 2
        self.assertFalse(self._valid(self._rec(ui_vals=(0, 0, 4))))    # palette > 3
        self.assertTrue(self._valid(self._rec(ui_vals=(0, 2, 3))))     # all at max

    def test_p1_flags_bounds_and_legacy_compat(self):
        """The reserved byte became the wave-setup flags (bit0 polarity invert, bits1-2 band
        preset). EPOCH stays 1 ON PURPOSE: a v0.3 record reads back flags=0 = normal polarity
        + FULL band = exactly its legacy behaviour, so upgrading never wipes an owner's saved
        setup; garbage beyond bit 2 refuses like any out-of-band field. The decode mirror pins
        the pack-side formula (pol & 1) | ((band & 3) << 1) over every legal combination."""
        self.assertTrue(self._valid(self._rec(flags=0)))        # legacy record / factory default
        self.assertTrue(self._valid(self._rec(flags=0x07)))    # all defined bits set: inverted + XOVER
        self.assertFalse(self._valid(self._rec(flags=0x08)))   # bit 3 must be zero
        self.assertFalse(self._valid(self._rec(flags=0xFF)))
        for pol in (0, 1):
            for band in (0, 1, 2, 3):
                f = pol | (band << 1)
                self.assertEqual(f & 1, pol)                    # decode: polarity bit
                self.assertEqual((f >> 1) & 3, band)            # decode: band field
                self.assertLessEqual(f, 0x07)                   # nothing spills into future bits

    def test_record_fits_sector_payload(self):
        """Schema-2 record: 19 defined bytes (20 with struct alignment -- u32 epoch leads,
        cal_dv 2-byte aligned) << SECTOR_MAX (4084). B-wave appended four fields AFTER
        flags (old offsets never move within schema 2); wear math untouched: one erase per
        write regardless of payload size, and the settle+silenGed cadence is unchanged."""
        size = 4 + NP + 1 + 1 + 3 + 1 + 1 + 2 + 1 + 1   # epoch,kn,page,cur,vals,flags,keymap,cal_dv,actrim,soak_prog
        self.assertEqual(size, 19)
        self.assertLess(size, 4096 - 12)

    def test_settle_wear_arithmetic(self):
        """Coalescing bounds flash wear: writes only after SETTLE_MS of quiet, <=1 per settling
        action. Worst-case continuous-fiddling ceiling and realistic lifespan are both stated."""
        sector_cycles = 100_000                                       # NOR flash spec (verified fact)
        # absolute pathological ceiling: a distinct settle every SETTLE_MS, 24/7
        max_per_day = 86_400_000 // ST_PERSIST_SETTLE_MS              # ms in a day / settle
        self.assertEqual(max_per_day, 43_200)
        days_at_ceiling = sector_cycles / max_per_day
        self.assertGreater(days_at_ceiling, 2.0, "even the absurd ceiling should outlast 2 days")
        # realistic: a few dozen discrete settles per day -> decades
        realistic_per_day = 50
        self.assertGreater(sector_cycles / realistic_per_day, 365 * 5,
                           "realistic wear should outlive five years")

    def test_epoch_constant_and_diagnostic_strings_in_source(self):
        # B-WAVE: the pin moved 1u -> 2u ON PURPOSE (owner mission directive: struct
        # extension via EPOCH bump + old-record migration refusal + wear-math upkeep).
        # The literal stays pinned so the NEXT bump also forces an explicit conversation.
        self.assertIn("#define ST_PERSIST_EPOCH   2u", APPC)
        self.assertIn("#define ST_PERSIST_SETTLE_MS 2000u", APPC)
        for s in ("SETUP RESTORED", "SAVED DATA UNREADABLE", "FACTORY DEFAULTS"):
            self.assertIn('"%s"' % s, APPC, "INFO diagnostic string %r missing" % s)

    def test_writer_is_silence_gated(self):
        """The erase (~50 ms, IRQs off) must never overlap rendering: gate on engine idle."""
        self.assertIn("(pub_state & 0x7u) == 0u", APPC)               # run/fade/dip all clear
        self.assertIn("settings_save(&live, sizeof live)", APPC)
        self.assertIn("settings_load(&rec, sizeof rec)", APPC)

    def test_force_write_still_silence_gated(self):
        """SAVE forces past the SETTLE wait but NEVER past the silence gate (never click)."""
        self.assertIn("st_persist_force", APPC)
        # the save condition combines force OR settle, AND'd with quiet
        self.assertRegex(APPC, r"quiet &&\s*\(st_persist_force \|\| fm1_ms - st_last_change")


class LedChoreographyArithmetic(unittest.TestCase):
    """Workstream B': NON-RGB mono-layer effects expressed as integer duty/phase/chase maths.
    Every value bounded; audio path untouched (these are panel bit-ops only)."""

    def test_run_pulse_duty_in_range(self):
        """duty = 1 + st_env*6/1000 over st_env in [0,1000] -> [1,7] of an 8-step cycle."""
        for env in (0, 80, 308, 520, 900, 1000):
            duty = 1 + (env * 6 // 1000)
            self.assertGreaterEqual(duty, 1)
            self.assertLessEqual(duty, 7)
        self.assertEqual(1 + (0 * 6 // 1000), 1)        # silence: faintest pulse
        self.assertEqual(1 + (1000 * 6 // 1000), 7)     # full scale: brightest pulse (never 8=solid)

    def test_run_phase_bounded(self):
        for ms in (0, 25, 100, 199, 200, 1000, 12345):
            phase = (ms // 25) & 7
            self.assertGreaterEqual(phase, 0)
            self.assertLessEqual(phase, 7)

    def test_sweep_chase_index_bounded(self):
        """idx = pub_sw*27/1000 over pub_sw in [0,1000] -> [0,26] (the 27-note matrix)."""
        for sw in (0, 1, 500, 999, 1000):
            idx = min(sw * 27 // 1000, 26)
            self.assertGreaterEqual(idx, 0)
            self.assertLessEqual(idx, 26)
        self.assertEqual(min(1000 * 27 // 1000, 26), 26)
        self.assertEqual(min(0 * 27 // 1000, 26), 0)

    def test_key_led_ids_span_the_matrix(self):
        """KEY_LED(14+i) for i in 0..26 addresses note-key LED ids 14..40 (27 keys)."""
        ids = [14 + i for i in range(27)]
        self.assertEqual((ids[0], ids[-1]), (14, 40))
        self.assertIn("KEY_LED(14u + i)", APPC)

    def test_no_rgb_promise(self):
        """Owner law: FM-1 LEDs are mono. No RGB/channel colour API may appear in the app."""
        low = APPC.lower()
        for banned in ("ws2812", "padled_set", "rgb(", "_rgb", "neopixel"):
            self.assertNotIn(banned, low, "RGB-class surface leaked into a mono-LED app")

    def test_menu_landmark_uses_glow_layer(self):
        """SEL menu beacon rides the dim/glow layer (coexists with the bright RUN pulse)."""
        self.assertIn("fm1_led_key_glow(BTN_SEL,", APPC)


class AcceptanceRenderStability(unittest.TestCase):
    """build_app.py selects sorted(scripts/*.txt)[0] as THE acceptance render (tools/ is
    untouchable). hello.txt MUST stay alphabetically first or the frozen WAV-sha contract
    silently switches to whichever script sorts before it -- exactly the regression the
    encoder_probe insertion caused mid-wave. Guard it."""

    def test_hello_is_first_acceptance_script(self):
        txts = sorted(p.name for p in (APP / "scripts").glob("*.txt"))
        self.assertEqual(txts[0], "hello.txt",
                         "hello.txt must sort first for build_app.py to render it as acceptance; "
                         "got %r first" % (txts[0] if txts else None))

    def test_supplementary_scripts_sort_after_hello(self):
        txts = sorted(p.name for p in (APP / "scripts").glob("*.txt"))
        self.assertIn("hello.txt", txts)
        for name in txts[1:]:
            self.assertGreater(name, "hello.txt")


class ManifestHygiene(unittest.TestCase):
    """Catalog-gate parity lives in this footprint too: the public description/tagline are
    length-capped and free of mechanism jargon (voice-split doctrine)."""

    def test_description_within_catalog_limit(self):
        self.assertLessEqual(len(META["description"]), 280,
                             "app.json description exceeds the catalog schema maxLength 280")

    def test_tagline_present_and_short(self):
        self.assertTrue(META.get("tagline"))
        self.assertLessEqual(len(META["tagline"]), 80)

    def test_min_subcore_pins_v031(self):
        """R1: pin-defer ruling keeps the app declared against subcore-v0.3.1 (pin a2860a4)."""
        self.assertIn("subcore-v0.3.1", META["min_subcore"])


if __name__ == "__main__":
    unittest.main()
