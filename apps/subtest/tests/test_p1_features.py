#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""SUBTEST P1-feature mirror tests (P1b walkers / F1 spectrum / R1-R5 guides wave).

The same house pattern as test_menu_math.py and test_xwave_matrix.py: every contract the
P1 code carries gets a pure-python mirror or a source-text guard, so drift between the
firmware, the committed tables, the host scripts and the probe suite fails HERE first.
Each measured bug from the P1 development round became a regression test for the next
child (see the class docstrings for the provenance notes). Run:
    python3 -m unittest discover -s apps/subtest/tests -v
Stdlib only; numpy NOT required (the numpy/PIL measurements live in scripts/p1_probes.py
and run as part of the gate, not inside unittest).
"""
import math
import re
import sys
import unittest
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
APP = HERE.parent
ROOT = APP.parents[1]                      # repo root
sys.path.insert(0, str(APP / "scripts"))
import gen_tables as gt                    # noqa: E402  single source of truth

APPC = (APP / "src" / "app.c").read_text(encoding="utf-8")
SCRIPTS = APP / "scripts"
T = gt.build()


def script_events(name):
    """Normalised event strings from a host script ('6000 btn 11' style); comments
    stripped, blank lines skipped. Returns (events_list, raw_lines)."""
    evs = []
    for line in (SCRIPTS / name).read_text(encoding="utf-8").splitlines():
        body = line.split("#", 1)[0].strip()
        if body:
            evs.append(" ".join(body.split()))
    return evs


class AcceptanceRenderPick(unittest.TestCase):
    """build_app.py renders sorted(scripts/*.txt)[0] as THE frozen-contract artifact.
    Every P1 addition must sort AFTER hello.txt or it silently hijacks the acceptance
    render -- the mission names this trap explicitly, so the pick is asserted here."""

    def test_hello_txt_is_the_acceptance_pick(self):
        names = sorted(p.name for p in SCRIPTS.glob("*.txt"))
        self.assertEqual(names[0], "hello.txt",
                         f"acceptance render hijacked: first script sorts as {names[0]!r}")

    def test_p1_scripts_sort_after_hello(self):
        names = sorted(p.name for p in SCRIPTS.glob("*.txt"))
        p1 = [n for n in names if n.startswith("z-p1_")]
        self.assertEqual(len(p1), 3, f"expected 3 z-p1_* scripts, found {p1}")
        for n in p1:
            self.assertGreater(names.index(n), names.index("hello.txt"))


class ScriptTimelineAnchors(unittest.TestCase):
    """p1_probes.py hard-codes measurement windows against script event timestamps.
    These anchors pin both sides together: edit a script timestamp without updating the
    probes (or vice versa) and THIS fails first, loudly."""

    WALKERS = {"6000 btn 11", "12000 btn 11", "12800 enc 2 3", "15000 btn 11",
               "15800 btn 8", "19000 btn 10", "22400 btn 10", "24000 btn 8", "25000 end"}
    SPECTRUM = {"6000 enc 5 42", "6400 enc 4 16", "7000 btn 12", "11400 btn 3",
                  "13000 btn 12", "15000 btn 8", "24000 enc 3 -1", "26800 end",
                  "7600 shot", "8400 shot", "9200 shot", "10000 shot", "10600 shot",
                  "12600 shot", "13600 shot", "14200 shot", "22000 shot", "26200 shot"}
    POLARITY = {"6000 keys 0x400000", "6400 keys 0x0", "6800 btn 12", "12000 enc 2 2",
                   "12400 enc 3 1", "14400 enc 3 -1", "17200 enc 4 68", "18600 btn 3",
                   "19000 btn 6", "19800 enc 3 1", "21000 enc 3 1", "22200 enc 3 1",
                   "23400 enc 3 1", "24200 enc 3 -3", "25400 btn 8", "26400 end"}

    def _check(self, name, anchors):
        evs = set(script_events(name))
        missing = anchors - evs
        self.assertFalse(missing, f"{name}: probe anchor events missing/moved: {sorted(missing)}")
        ts = [int(e.split()[0]) for e in evs]
        self.assertTrue(all(t >= 6000 for t in ts), f"{name}: event before the 6000 ms floor")
        self.assertIn(max(evs, key=lambda e: int(e.split()[0]))[-3:], "end",
                      f"{name}: script does not terminate with 'end'")

    def test_walkers_anchors(self):
        self._check("z-p1_walkers.txt", self.WALKERS)

    def test_spectrum_anchors(self):
        self._check("z-p1_spectrum.txt", self.SPECTRUM)

    def test_polarity_anchors(self):
        self._check("z-p1_polarity.txt", self.POLARITY)


class TableMirrors(unittest.TestCase):
    """Independent recomputation of the P1 table contracts from gen_tables -- the
    firmware consumes these between the BEGIN/END markers; a regeneration that changes
    semantics (not just rounding) must fail here AND at gen_tables --check."""

    def test_lad_rung_lands_research_targets(self):
        targets = (120.0, 80.0, 60.0, 40.0, 30.0, 20.0)     # the ratified drop ladder
        best = [min(range(128), key=lambda d: abs(T["LADDER"][d] / 10.0 - f)) for f in targets]
        self.assertEqual(list(T["LAD_RUNG"]), best,
                         "LAD_RUNG is not the argmin detent set of the research targets")
        self.assertEqual(sorted(T["LAD_RUNG"], reverse=True), list(T["LAD_RUNG"]),
                         "ladder rungs must descend monotonically")
        for f, d in zip(targets, T["LAD_RUNG"]):
            err = abs(T["LADDER"][d] / 10.0 - f) / f
            self.assertLessEqual(err, 0.015, f"rung {f} Hz lands {err*100:.2f}% off (> 1.5%)")

    def test_arp_pattern_structure(self):
        pat = T["ARP_PAT"]
        self.assertEqual(len(pat), 14)
        self.assertTrue(all(0 <= v <= 127 for v in pat))
        cnt = Counter(pat)
        self.assertEqual(cnt[0], 1, "figure starts at the bottom rung exactly once")
        self.assertEqual(cnt[max(pat)], 1, "figure peaks exactly once")
        for v, c in cnt.items():
            self.assertIn(c, (1, 2), f"detent {v} appears {c}x (shape contract broken)")
        self.assertEqual(pat[:8], sorted(pat[:8]), "first half must rise to the peak (idx 7)")
        self.assertEqual(pat[7:], sorted(pat[7:], reverse=True), "second half must fall")
        for i in range(14):                                  # cyclic adjacency rule
            self.assertNotEqual(pat[i], pat[(i + 1) % 14], "adjacent duplicate steps")

    def test_spec_pos_grid(self):
        sp = T["SPEC_POS"]
        self.assertEqual(len(sp), 24)
        self.assertEqual(sp[0], 0)
        self.assertEqual(sp[-1], 127)
        self.assertEqual(sorted(set(sp)), sp, "bin grid must be strictly increasing")

    def test_spec_lobe_shape(self):
        w = T["SPEC_LOBE"]
        self.assertEqual(len(w), 10)
        self.assertEqual(w[0], 256, "peak bin weight is full scale (Q8)")
        for i in range(9):
            self.assertGreaterEqual(w[i], w[i + 1], "lobe must be non-increasing outward")
            if i < 8:
                self.assertGreater(w[i], 0, "lobe support must be positive inside d<=8")
        self.assertEqual(w[9], 0, "lobe vanishes at d=9 (st_spec_bars masks d<10)")

    def test_band_alpha_matches_one_pole_formula(self):
        # a ~= 2*pi*fc*32768/fs for the small alphas involved; mirrors +-1 LSB rounding
        for fc, a in zip((40, 20, 60), T["BAND_HP_A"]):
            expect = round(2 * math.pi * fc * 32768 / 44100)
            self.assertLessEqual(abs(a - expect), 1, f"HP alpha for {fc} Hz drifted: {a} vs {expect}")

    def test_band_snap_corners_land_preset_edges(self):
        edges = (200, 60, 120)                               # WOOFER / DEEP / XOVER top edges
        for snap, edge in zip(T["BAND_SNAP"], edges):
            corner = T["FCHZ"][snap]
            self.assertLessEqual(abs(corner - edge), 3,
                                 f"snap detent {snap} gives {corner} Hz, edge is {edge} (> 3 Hz)")

    def test_crest_compensation_bound(self):
        # runtime formula nc = (COMPN[k4]*BAND_ADJ[b] + 2048) >> 12; documented bound 251
        nc_max = (max(T["COMPN"]) * max(T["BAND_ADJ"]) + 2048) >> 12
        self.assertLessEqual(nc_max, 251, f"nc bound grew to {nc_max} (> 251 documented)")
        self.assertLess(T["COMPN"].__len__(), 1 << 16)       # int32 product sanity by size


class StqTupleLayout(unittest.TestCase):
    """The drawn_stq throttle tuple packs six fields into one uint32. A P1 edit once put
    the env quantum ON TOP of the progress nibble (collision shipped-to-disk caught in
    review before build). This test re-derives the bit map from the source expression and
    asserts the fields cannot overlap -- any future repack must keep them disjoint."""

    EXPECTED_TERMS = ("(pub_zone << 28)", "((uint32_t)KN[3] << 20)", "((fx >> 3) << 8)",
                      "((pub_sw >> 6) & 0xFu)", "((pub_bu & 0xFu) << 4)",
                      "((st_env >> 7) << 16)")
    FIELDS = (("zone", 28, 4), ("knob", 20, 8), ("freq", 8, 8), ("progress", 0, 4),
              ("burst", 4, 4), ("env", 16, 3))

    def test_all_terms_present(self):
        m = re.search(r"uint32_t stq = ([^;]+);", APPC, re.DOTALL)
        self.assertIsNotNone(m, "stq assignment not found in app.c")
        expr = " ".join(m.group(1).split())
        for term in self.EXPECTED_TERMS:
            self.assertIn(term, expr, f"stq field term {term!r} missing/changed")

    def test_fields_do_not_overlap(self):
        used = set()
        for name, shift, width in self.FIELDS:
            bits = set(range(shift, shift + width))
            clash = used & bits
            self.assertFalse(clash, f"stq field {name} overlaps bits {sorted(clash)}")
            used |= bits
        self.assertTrue(used <= set(range(32)))


class SourceGuards(unittest.TestCase):
    """Text-level contracts between the matrices, the walker implementation and the
    docs voice: cheap, loud, and they catch silent regressions in either direction."""

    def test_arp_seq_are_live_not_parked(self):
        self.assertIn("wk_arm(2)", APPC, "BTN_ARP handler missing")
        self.assertIn("wk_arm(1)", APPC, "BTN_SEQ handler missing")
        self.assertIn("LEFT the parked list", APPC, "matrix rationale update missing")
        self.assertNotIn("BTN_ARP(10):  arpeggiator implies sequencer", APPC,
                         "stale parked row survived for ARP")
        self.assertNotIn("BTN_SEQ(11):  sequencer same rationale", APPC,
                         "stale parked row survived for SEQ")

    def test_honesty_label_on_both_spectrum_surfaces(self):
        self.assertGreaterEqual(APPC.count("WHAT WE SEND"), 2,
                                "rail + glyph caption must both carry the honesty label")

    def test_declaration_order_walkers_and_spectra(self):
        self.assertLess(APPC.index("static uint8_t KN[NP]"), APPC.index("#define WK_SEQ_MS"),
                        "walker block must sit after its KN[] dependency")
        self.assertLess(APPC.index("static uint32_t st_spec_centre"),
                        APPC.index("static void st_draw_status(uint32_t zone"),
                        "spectrum helpers must precede their caller")
        self.assertLess(APPC.index("#define POL_SLEW 9"), APPC.index("e->pol_g += slstep"),
                        "POL_SLEW define must precede the crossfade glide")

    def test_page_enum_append_only(self):
        order = ["PG_INFO,", "PG_POLARITY,", "PG_PHASE,", "PG_CALIB,", "PG_CRAWL,", "NPAGES }"]
        idx = [APPC.index(tok) for tok in order]
        self.assertEqual(idx, sorted(idx),
                         "P1 pages were appended out of order -- persisted ui_page meanings "
                         "would shift (append-only law)")

    def test_mailboxes_and_takeover_hooks(self):
        for token in ("flg_pol", "flg_band", "if (k == 0 && wk_mode) wk_disarm();",
                      "row->aux == 0 && wk_mode", "(pub_wk & 0xFFu) * 27u / 127u",
                      "ui_page == PG_BURST || wk_mode ||", "wk_arm_ms"):
            self.assertIn(token, APPC, f"P1 hook missing: {token!r}")

    def test_advice_strings_keyed_to_observed_band(self):
        m = re.search(r"st_advice_for\(uint32_t fx\)(.*?)\n\}", APPC, re.DOTALL)
        self.assertIsNotNone(m, "st_advice_for not found")
        quoted = re.findall(r'"([^"]{12,})"', m.group(1))
        self.assertGreaterEqual(len(quoted), 4,
                                f"R6 advice needs >=4 distinct human-guidance strings, got {quoted}")
        self.assertIn("st_advice_for(st_fx_now())", APPC, "advice line not wired to the live frequency")


if __name__ == "__main__":
    unittest.main()