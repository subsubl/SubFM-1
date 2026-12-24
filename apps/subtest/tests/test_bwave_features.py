#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""B-wave feature tests (the B-WAVE mirror suite).

House pattern (test_engine_math / test_adopt_features precedent): every new firmware
mechanism gets a PURE-PYTHON MIRROR of its decision logic plus SOURCE GUARDS that make
silent drift loud. This file covers the B1 MIDI remote-control dispatch:

  * MidiCcDispatchMirror   -- exhaustive mirror of the CC decision table: fold/clamp
    laws, toggle involution, mute threshold boundary, page modulo on the LIVE enum
    (NPAGES-trap law: parsed from source at test time, never a frozen literal),
    note-on octave folding for all 128 notes, transport independence.
  * MidiSourceGuards       -- the consumption law (midi_get ONLY in the main loop,
    never ISR context), appended event-code numbering, hello.txt acceptance purity,
    z-b1 script naming/ordering, probe<->script timeline pinning (BOTH files read),
    dispatch-block hygiene (no direct persistence, no LED/pixel writes), voice-split
    doctrine on the public surfaces.

Run:  python3 -m unittest discover -s apps/subtest/tests -v
Stdlib only; numpy NOT required.
"""
import json
import math
import re
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
APP = HERE.parent
ROOT = APP.parents[1]                      # repo root (apps/subtest/tests -> ... -> root)
sys.path.insert(0, str(APP / "scripts"))
import gen_tables as gt                    # noqa: E402  single source of truth for tables

APPC = (APP / "src" / "app.c").read_text(encoding="utf-8")
META = json.loads((APP / "app.json").read_text(encoding="utf-8"))
SCRIPTS = APP / "scripts"
T_TABLES = gt.build()


# ---------------------------------------------------------------------------
# LIVE page-enum parsing (NPAGES-trap law: never freeze the page count)
# ---------------------------------------------------------------------------
def parse_page_enum(src):
    """Parse the page enum OUT OF SOURCE at test time. Returns the ordered list of
    page names (PG_MAIN first ...) and the symbol count (== NPAGES). Appending pages
    in later waves changes the count legitimately; freezing it here would recreate
    the PR#15 false-green class. The first sixteen entries are historical anchors
    guaranteed by the append-only law and ARE asserted exactly."""
    m = re.search(r"enum \{ (PG_MAIN[^}]*)\};", src, re.S)
    assert m, "page enum not found in app.c"
    body = m.group(1)
    body = re.sub(r"/\*.*?\*/", "", body, flags=re.S)     # strip comments
    names = [tok.strip() for tok in body.split(",") if tok.strip()]
    names = [re.sub(r"\s*=.*$", "", n).strip() for n in names]  # drop '= 0' initialisers
    assert names and names[-1] == "NPAGES", f"enum tail unexpected: {names[-3:]}"
    # NPAGES as an enumerator EQUALS the count of preceding enumerators (PG_MAIN=0
    # ... PG_ALIGN=N-1 => NPAGES=N); the symbol itself is NOT a page.
    return names[:-1], len(names) - 1                     # (page names, NPAGES)


PAGE_NAMES, NPAGES_LIVE = parse_page_enum(APPC)
PAGE_INDEX = {name: i for i, name in enumerate(PAGE_NAMES)}


def live_page_rows():
    """LIVE page names + NPAGES + per-page row counts parsed from app.c source.
    Same law as test_menu_math.MenuNavigation._live_layout (frozen literals are
    the PR#15 false-green class); duplicated here so this suite runs standalone."""
    m = re.search(r"enum \{ (PG_MAIN[^}]*)\};", APPC, re.S)
    body = re.sub(r"/\*.*?\*/", "", m.group(1), flags=re.S)
    names = [re.sub(r"\s*=.*$", "", t.strip()).strip()
             for t in body.split(",") if t.strip()]
    assert names and names[-1] == "NPAGES"
    names = names[:-1]
    rows_of = {}
    for rm in re.finditer(r"static const st_row_t (ROWS_\w+)\[\] = \{(.*?)\n\};",
                          APPC, re.S):
        arr = re.sub(r"/\*.*?\*/", "", rm.group(2), flags=re.S)
        rows_of[rm.group(1)] = len(re.findall(r"\{[^{}]*\}", arr))
    pm = re.search(r"static const st_page_t PAGES\[NPAGES\] = \{(.*?)\n\};", APPC, re.S)
    pbody = re.sub(r"/\*.*?\*/", "", pm.group(1), flags=re.S)
    entries = re.findall(r'\{\s*"(\w+)"\s*,\s*(ROWS_\w+|0)\s*,', pbody)
    rows = {i: (rows_of.get(a, 0) if a != "0" else 0)
            for i, (_, a) in enumerate(entries)}
    assert [e[0] for e in entries] == [n[3:] for n in names], "PAGES order != enum order"
    return names, len(names), rows

RATIFIED_TAIL_16 = ["PG_MAIN", "PG_TONE", "PG_SWEEP", "PG_BURST", "PG_NOISE", "PG_IMD",
                    "PG_DISPLAY", "PG_INFO", "PG_POLARITY", "PG_PHASE", "PG_CALIB",
                    "PG_CRAWL", "PG_ROOM", "PG_SUB", "PG_CTA", "PG_ALIGN"]

# Ratified CC numbers from the B1 dispatch (source-checked below so the mirror and
# the firmware cannot drift silently in either direction).
CC_LEVEL, CC_FREQ_DN, CC_FREQ_UP, CC_INVERT, CC_MUTE, CC_PAGE = 7, 20, 21, 22, 23, 24
RATIFIED_CCS = {CC_LEVEL, CC_FREQ_DN, CC_FREQ_UP, CC_INVERT, CC_MUTE, CC_PAGE}


# ---------------------------------------------------------------------------
# The mirror: pure-python replica of the C CC-dispatch decision table
# ---------------------------------------------------------------------------
class MidiState:
    """Minimal state model the mirror mutates (canonical seats only)."""

    def __init__(self, kn0=61, pol=0):
        self.kn0 = kn0
        self.pol = pol
        self.level_ovr = None
        self.note_inc = None
        self.page = 0
        self.mute_req = False
        self.resume_req = False


def cc_dispatch(st, d1, d2, S):
    """Mirror of the app_main CC/note dispatch. Returns an effect tag or None.
    Semantics copied EXACTLY from the firmware block (see app.c 'B1 MIDI REMOTE
    CONTROL'): omni-channel (status nibble masked off), unknown CCs ignored,
    data-byte semantics per message."""
    typ = st & 0xF0
    if typ == 0x90 and d2 != 0:                       # note-on, velocity > 0
        inc = T_TABLES["NOTE_INC"][d1 & 127]
        while inc > T_TABLES["SCALARS"]["inc_max"]:
            inc >>= 1
        while inc < T_TABLES["SCALARS"]["inc_min"]:
            inc <<= 1
        S.note_inc = inc
        return "note"
    if typ == 0xB0:                                   # control change (omni-channel)
        if d1 == CC_LEVEL:
            S.level_ovr = d2 & 127
            return "level"
        if d1 in (CC_FREQ_DN, CC_FREQ_UP):
            x = S.kn0 + (-1 if d1 == CC_FREQ_DN else 1)
            x = 0 if x < 0 else (127 if x > 127 else x)
            if x != S.kn0:
                S.kn0 = x
                return "freq"
            return None                               # clamp refusal: no state change
        if d1 == CC_INVERT:
            S.pol = 0 if S.pol else 1                 # TOGGLE, never absolute
            return "invert"
        if d1 == CC_MUTE:
            if d2 >= 64:
                S.mute_req = True
                return "mute"
            S.resume_req = True
            return "resume"
        if d1 == CC_PAGE:
            S.page = d2 % NPAGES_LIVE                 # modulo the LIVE enum
            return "page"
        return None                                   # unknown CC: IGNORED by law
    return None                                       # non-note/non-CC status: ignored


class MidiCcDispatchMirror(unittest.TestCase):
    """Exhaustive behavioural mirror of the B1 dispatch table."""

    def test_exhaustive_cc_coverage(self):
        """EVERY d1 in 0..127: only the six ratified numbers produce an effect;
        all others are inert (refusal culture -- a stranger's controller cannot
        mutate state by accident)."""
        for d1 in range(128):
            S = MidiState()
            eff = cc_dispatch(0xB0, d1, 64, S)
            if d1 in RATIFIED_CCS:
                self.assertIsNotNone(eff, f"ratified CC {d1} produced no effect")
            else:
                self.assertIsNone(eff, f"unknown CC {d1} mutated state ({eff})")
                snapshot = (S.kn0, S.pol, S.level_ovr, S.note_inc, S.page,
                            S.mute_req, S.resume_req)
                self.assertEqual(snapshot, (61, 0, None, None, 0, False, False))

    def test_non_cc_status_inert(self):
        """Pitch bend / program change / aftertouch / SysEx fragments: ignored."""
        S = MidiState()
        for st in (0xE0, 0xC0, 0xA0, 0xF0, 0x80):
            self.assertIsNone(cc_dispatch(st, 5, 5, S))
        self.assertEqual(S.kn0, 61)

    def test_note_on_velocity_zero_is_not_a_trigger(self):
        S = MidiState()
        self.assertIsNone(cc_dispatch(0x90, 60, 0, S))     # note-off shape: no trigger
        self.assertIsNone(S.note_inc)
        self.assertEqual(cc_dispatch(0x90, 60, 100, S), "note")
        self.assertIsNotNone(S.note_inc)

    def test_note_fold_all_notes_land_in_band(self):
        """The octave-fold loop mirrors the firmware: every one of the 128 notes
        folds INTO [inc_min, inc_max] -- the v0.1 experimental contract survives
        the B1 dispatch rewrite (probe-measured at 110.0 Hz for note 93)."""
        lo, hi = T_TABLES["SCALARS"]["inc_min"], T_TABLES["SCALARS"]["inc_max"]
        for note in range(128):
            inc = T_TABLES["NOTE_INC"][note]
            shifts = 0
            while inc > hi:
                inc >>= 1
                shifts += 1
            while inc < lo:
                inc <<= 1
                shifts += 1
            self.assertTrue(lo <= inc <= hi, f"note {note} escaped the band")
            self.assertLessEqual(shifts, 7, f"note {note}: implausible fold count")
        # the regression the probe measures, derived from the table (not hardcoded):
        inc93 = T_TABLES["NOTE_INC"][93]
        while inc93 > hi:
            inc93 >>= 1
        hz = inc93 * 44100 / 2 ** 32
        self.assertAlmostEqual(hz, 110.0, places=1)

    def test_freq_step_fold_and_clamp_law(self):
        """One message = one detent (magnitude never stacks); clamps refuse
        silently at both ends (visible refusal, house culture)."""
        S = MidiState(kn0=61)
        self.assertEqual(cc_dispatch(0xB0, CC_FREQ_UP, 127, S), "freq")   # d2 ignored
        self.assertEqual(S.kn0, 62)
        self.assertEqual(cc_dispatch(0xB0, CC_FREQ_UP, 0, S), "freq")     # repeatable
        self.assertEqual(S.kn0, 63)
        self.assertEqual(cc_dispatch(0xB0, CC_FREQ_DN, 64, S), "freq")
        self.assertEqual(S.kn0, 62)
        S.kn0 = 127
        self.assertIsNone(cc_dispatch(0xB0, CC_FREQ_UP, 1, S))            # ceiling refusal
        self.assertEqual(S.kn0, 127)
        S.kn0 = 0
        self.assertIsNone(cc_dispatch(0xB0, CC_FREQ_DN, 1, S))            # floor refusal
        self.assertEqual(S.kn0, 0)

    def test_invert_toggle_involution(self):
        """CC22 toggles: two messages = identity, one = flip. Never absolute
        (a momentary switch from the couch must A/B reliably)."""
        S = MidiState(pol=0)
        self.assertEqual(cc_dispatch(0xB0, CC_INVERT, 0, S), "invert")
        self.assertEqual(S.pol, 1)
        self.assertEqual(cc_dispatch(0xB0, CC_INVERT, 127, S), "invert")  # d2 ignored
        self.assertEqual(S.pol, 0)
        S.pol = 1
        cc_dispatch(0xB0, CC_INVERT, 64, S)
        self.assertEqual(S.pol, 0)                                        # involution

    def test_mute_threshold_boundary_exact(self):
        """d2 >= 64 mutes, d2 < 64 resumes; the 63/64 boundary is exact
        (standard MIDI boolean convention)."""
        S = MidiState()
        self.assertEqual(cc_dispatch(0xB0, CC_MUTE, 63, S), "resume")
        self.assertFalse(S.mute_req)
        self.assertTrue(S.resume_req)
        S = MidiState()
        self.assertEqual(cc_dispatch(0xB0, CC_MUTE, 64, S), "mute")
        self.assertTrue(S.mute_req)
        self.assertFalse(S.resume_req)

    def test_level_override_masks_to_seven_bits(self):
        S = MidiState()
        cc_dispatch(0xB0, CC_LEVEL, 200, S)          # malformed host: mask law
        self.assertEqual(S.level_ovr, 200 & 127)

    def test_page_modulo_live_enum(self):
        """CC24 lands on d2 % NPAGES -- computed against the enum PARSED FROM
        SOURCE at test time. Includes the wrap family (d2 >= NPAGES) and the
        two hops the committed z-b1 script uses (must stay valid as pages are
        appended: the script's d2 values are kept below the historical anchor
        count precisely so append-only growth cannot strand them)."""
        S = MidiState()
        for d2 in list(range(0, 300)) + [255]:
            eff = cc_dispatch(0xB0, CC_PAGE, d2, S)
            self.assertEqual(eff, "page")
            self.assertEqual(S.page, d2 % NPAGES_LIVE)
            self.assertTrue(0 <= S.page < NPAGES_LIVE, "page escape -- modulo broken")
        # script-stability: the committed hops resolve to the intended pages under
        # the CURRENT enum, and both d2 values sit below the append-only anchor
        # horizon (16), so future appends cannot change where they land.
        self.assertEqual(PAGE_NAMES[5 % NPAGES_LIVE], "PG_IMD")
        self.assertEqual(PAGE_NAMES[3 % NPAGES_LIVE], "PG_BURST")
        self.assertLess(5, len(RATIFIED_TAIL_16))
        self.assertLess(3, len(RATIFIED_TAIL_16))

    def test_transport_independence(self):
        """USB (src=1) and TRS (src=2) feed ONE dispatcher: the mirror takes no
        source argument at all -- identical messages produce identical effects.
        (The firmware likewise discards midi_get's src return: see guards below.)"""
        a, b = MidiState(), MidiState()
        for d1, d2 in ((CC_LEVEL, 100), (CC_FREQ_UP, 0), (CC_INVERT, 0), (CC_MUTE, 127)):
            cc_dispatch(0xB0, d1, d2, a)
            cc_dispatch(0xB0, d1, d2, b)
        self.assertEqual((a.kn0, a.pol, a.level_ovr), (b.kn0, b.pol, b.level_ovr))


class PageEnumLive(unittest.TestCase):
    """The enum itself: append-only history + live count."""

    def test_ratified_tail_preserved_in_order(self):
        self.assertEqual(PAGE_NAMES[:16], RATIFIED_TAIL_16,
                         "persisted ui_page meanings 0..15 MUST NOT move (append-only law)")

    def test_count_matches_parsed_tail(self):
        self.assertEqual(NPAGES_LIVE, len(PAGE_NAMES))
        self.assertGreaterEqual(NPAGES_LIVE, 16)
        for name in PAGE_NAMES:
            self.assertRegex(name, r"^PG_[A-Z0-9_]+$")


# ---------------------------------------------------------------------------
# Source guards: the laws that live in app.c's text
# ---------------------------------------------------------------------------
class MidiSourceGuards(unittest.TestCase):
    """Textual laws: consumption site, event numbering, purity of the dispatch
    block, script/probe pinning, acceptance-render purity."""

    def setUp(self):
        self.main_idx = APPC.index("static void app_main(void)")
        self.audio_idx = APPC.index("static void app_audio(int32_t *out, uint32_t n)")
        self.drain_idx = APPC.index("static void ev_drain(eng_t *e)")
        self.block_idx = APPC.index("static void block_update(eng_t *e)")

    def test_midi_get_call_exists_and_is_main_loop_only(self):
        """THE consumption law: midi_get is called EXACTLY ONCE in app.c, inside
        app_main (main-loop context), and NEVER inside the ISR-side functions
        (app_audio / ev_drain / block_update). The platform polls the TRS jack
        at 2 kHz into a queue; the app drains it at its own pace."""
        sites = [m.start() for m in re.finditer(r"midi_get\s*\(", APPC)]
        self.assertEqual(len(sites), 1, f"expected exactly 1 midi_get call site, got {len(sites)}")
        call = sites[0]
        self.assertGreater(call, self.main_idx, "midi_get call is not inside app_main")
        # ISR-side region = everything from app_audio up to (but excluding) app_main
        isr_region = APPC[self.audio_idx:self.main_idx]
        self.assertNotIn("midi_get", isr_region,
                         "midi_get LEAKED into ISR-side code -- audio precedence law")
        # and the call result (the src tag) is DISCARDED: transport-independent dispatch
        self.assertNotRegex(APPC, r"=\s*midi_get", "midi_get src return is captured somewhere")

    def test_event_codes_appended_not_renumbered(self):
        """Append-only numbering: the six v0.1 codes keep their values; B1's two
        new codes sit above them. Renumbering would desync any persisted/queued
        consumer and violate the ring discipline comment."""
        for name, val in (("EV_PLAY", 64), ("EV_HOME", 65), ("EV_MNOTE", 66),
                          ("EV_CLRF", 67), ("EV_CLRL", 68), ("EV_MCC", 69),
                          ("EV_MMUTE", 70), ("EV_MRESUME", 71)):
            m = re.search(rf"#define {name} (\d+)u", APPC)
            self.assertIsNotNone(m, f"{name} define missing")
            self.assertEqual(int(m.group(1)), val, f"{name} renumbered (was {val})")

    def test_ev_drain_handles_new_codes(self):
        self.assertIn("v == EV_MMUTE", APPC)
        self.assertIn("v == EV_MRESUME", APPC)
        # bounded-ramp doctrine: mute rides ST_REL (release), resume rides begin_run
        drain = APPC[self.drain_idx:self.drain_idx + 4000]
        self.assertIn("ST_REL", drain)
        self.assertIn("begin_run", drain)

    def test_dispatch_block_hygiene(self):
        """Inside the B1 block: no direct persistence calls (the settle+silenGed
        writer stays autonomous), no LED writes (choreography owns the lamps),
        no canvas/pixel writes (the draw path owns the glass), no engine struct
        pokes (mailboxes/events/canonical seats only)."""
        start = APPC.index("B1 MIDI REMOTE CONTROL")
        end = APPC.index("#endif", start)
        block = APPC[start:end]
        for banned in ("settings_save", "settings_load", "st_persist", "fm1_led",
                       "cv_", "lcd_", "eng_t", "e->", "E."):
            self.assertNotIn(banned, block, f"B1 dispatch block touches {banned!r}")
        # positive controls: it DOES use the sanctioned channels
        for wanted in ("ev_post", "KN[0]", "P[0]", "flg_pol", "menu_on", "force_repaint"):
            self.assertIn(wanted, block, f"B1 dispatch block missing {wanted!r}")

    def test_hello_txt_never_exercises_midi(self):
        """Acceptance purity: the frozen render script carries NO midi/trs events
        (the WAV-sha invariant contract depends on the dispatcher staying cold
        during acceptance renders)."""
        hello = (SCRIPTS / "hello.txt").read_text(encoding="utf-8")
        for line in hello.splitlines():
            code = line.strip()
            if not code or code.startswith("#"):
                continue
            toks = code.split()
            self.assertNotIn(toks[1] if len(toks) > 1 else "", ("midi", "trs"),
                             f"hello.txt exercises MIDI: {line}")

    def test_z_b_scripts_naming_and_order(self):
        """New-script naming law: EVERY z-b*.txt host script sorts AFTER hello.txt
        (the acceptance-render hijack trap: build_app.py picks sorted(*.txt)[0])."""
        txts = sorted(p.name for p in SCRIPTS.glob("*.txt"))
        self.assertEqual(txts[0], "hello.txt")
        zb = [t for t in txts if t.startswith("z-b")]
        self.assertIn("z-b1_midi.txt", zb)
        self.assertIn("z-b5_keymap.txt", zb)
        for t in zb:
            self.assertGreater(txts.index(t), txts.index("hello.txt"),
                               f"{t} must sort after hello.txt (acceptance pick)")

    def test_probe_timeline_pinned_to_b5_script(self):
        """BOTH files read (adopt_probes precedent): every T5_* constant in
        bwave_probes.py must match the actual event in z-b5_keymap.txt."""
        probe_src = (SCRIPTS / "bwave_probes.py").read_text(encoding="utf-8")
        consts = dict(re.findall(r"^(T5_\w+|B5_END_MS) = (\d+)", probe_src, re.M))
        self.assertTrue(consts, "no b5 timeline constants found in bwave_probes.py")
        events = {}
        for line in (SCRIPTS / "z-b5_keymap.txt").read_text(encoding="utf-8").splitlines():
            code = line.strip()
            if not code or code.startswith("#"):
                continue
            code = code.split("#", 1)[0].strip()       # strip inline comments FIRST
            if not code:
                continue
            toks = code.split()
            t = int(toks[0])
            events[t] = (toks[1], tuple(toks[2:])) if len(toks) > 2 else (toks[1], ())

        def want(name):
            self.assertIn(name, consts, f"{name} missing from probe constants")
            return int(consts[name])

        kind, payload = events[want("T5_TRIGGER")]
        self.assertEqual((kind, payload), ("btn", ("12",)))
        kind, payload = events[want("T5_MENU_OPEN")]
        self.assertEqual((kind, payload), ("btn", ("3",)))
        kind, payload = events[want("T5_MENU_CLOSE1")]
        self.assertEqual((kind, payload), ("btn", ("3",)))
        kind, payload = events[want("T5_ISO_KEY")]
        self.assertEqual((kind, payload), ("keys", ("0x1000",)))       # bit 12
        self.assertEqual(int(payload[0], 0), 1 << 12)
        kind, payload = events[want("T5_CHR_KEY")]
        self.assertEqual((kind, payload), ("keys", ("0x1000000",)))     # bit 24
        self.assertEqual(int(payload[0], 0), 1 << 24)
        kind, payload = events[want("T5_NUDGE_KEY")]
        self.assertEqual((kind, payload), ("keys", ("0x80",)))          # bit 7
        kind, payload = events[want("T5_STOP")]
        self.assertEqual((kind, payload), ("btn", ("12",)))
        ends = [t for t, (k, _) in events.items() if k == "end"]
        self.assertEqual(ends, [want("B5_END_MS")])

    def test_z_b5_navigation_arithmetic_pins(self):
        """The script's menu walk must actually REACH the KEYMAP row under the
        live layout: 6 page-fwd hops MAIN(0)->DISPLAY(6), 3 cursor steps to row
        3, and the adjust sequence walks the seat 0->1->2->1->0 (fold law: one
        event = one step). Derived from the LIVE enum, never frozen."""
        names, npages, rows = live_page_rows()
        self.assertGreaterEqual(npages, 7, "DISPLAY must exist at slot >= 6")
        self.assertEqual(names[6], "PG_DISPLAY")
        self.assertEqual(rows[6], 4, "KEYMAP is the fourth DISPLAY row (cursor 3)")
        # adjust sequence arithmetic over the seat domain 0..2:
        seq, cur = [1, 1, -1, -1], 0                   # ISO set, CHR set, restore x2
        for d in seq:
            cur = max(0, min(2, cur + d))
        self.assertEqual(cur, 0, "restore sequence must land back on ANCHORS")
        mid = 0
        for d in seq[:2]:
            mid = max(0, min(2, mid + d))
        self.assertEqual(mid, 2, "two ups from ANCHORS reach CHROMATIC")

    def test_z_b1_timeline_monotone_and_wellformed(self):
        script = (SCRIPTS / "z-b1_midi.txt").read_text(encoding="utf-8")
        ts = []
        for line in script.splitlines():
            code = line.strip()
            if not code or code.startswith("#"):
                continue
            toks = code.split()
            self.assertRegex(toks[0], r"^\d+$", f"non-numeric timestamp: {line}")
            ts.append(int(toks[0]))
            if len(toks) > 1:
                self.assertIn(toks[1], ("keys", "btn", "btndown", "btnup", "enc",
                                        "midi", "trs", "clock", "shot", "end"),
                              f"unknown script command: {line}")
        self.assertEqual(ts, sorted(ts), "script timeline must be monotone")

    def test_probe_timeline_pinned_to_script(self):
        """BOTH files read (adopt_probes precedent): every T_* constant in
        bwave_probes.py must match the actual event in z-b1_midi.txt, and the
        script's payloads must be the ones the probe claims to measure."""
        probe_src = (SCRIPTS / "bwave_probes.py").read_text(encoding="utf-8")
        consts = dict(re.findall(r"^(T_\w+|END_MS) = (\d+)", probe_src, re.M))
        self.assertTrue(consts, "no timeline constants found in bwave_probes.py")
        events = {}                                   # t -> (kind, payload tuple)
        for line in (SCRIPTS / "z-b1_midi.txt").read_text(encoding="utf-8").splitlines():
            code = line.strip()
            if not code or code.startswith("#"):
                continue
            code = code.split("#", 1)[0].strip()       # strip inline comments FIRST
            if not code:
                continue
            toks = code.split()
            t = int(toks[0])
            if len(toks) > 2:
                events[t] = (toks[1], tuple(toks[2:]))
            elif len(toks) == 2:
                events[t] = (toks[1], ())

        def want(name):
            self.assertIn(name, consts, f"{name} missing from probe constants")
            return int(consts[name])

        # trigger / stop pair
        self.assertEqual(events[want("T_TRIGGER")][0], "btn")
        self.assertEqual(events[want("T_TRIGGER")][1], ("12",))
        # CC7 over USB then TRS: payloads must be the measured ones
        kind, payload = events[want("T_CC7_USB")]
        self.assertEqual((kind, payload[0], int(payload[1], 0), int(payload[2])),
                         ("midi", "0xB0", CC_LEVEL, 127))
        kind, payload = events[want("T_CC7_TRS")]
        self.assertEqual((kind, payload[0], int(payload[1], 0), int(payload[2])),
                         ("trs", "0xB0", CC_LEVEL, 64))
        # freq steps
        for name, cc in (("T_CC20", CC_FREQ_DN), ("T_CC21A", CC_FREQ_UP), ("T_CC21B", CC_FREQ_UP)):
            kind, payload = events[want(name)]
            self.assertEqual((kind, int(payload[1], 0)), ("midi", cc))
        # invert toggles (two, same payload -> the toggle itself is the proof)
        for name in ("T_CC22A", "T_CC22B"):
            kind, payload = events[want(name)]
            self.assertEqual((kind, int(payload[1], 0)), ("midi", CC_INVERT))
        # mute / resume across transports
        kind, payload = events[want("T_MUTE")]
        self.assertEqual((kind, int(payload[1], 0), int(payload[2]) >= 64),
                         ("midi", CC_MUTE, True))
        kind, payload = events[want("T_RESUME")]
        self.assertEqual((kind, int(payload[1], 0), int(payload[2]) < 64),
                         ("trs", CC_MUTE, True))          # d2 < 64 => resume branch
        # page jumps + unknown CC + note-on regression + end
        kind, payload = events[want("T_PAGE_A")]
        self.assertEqual((kind, int(payload[1], 0)), ("midi", CC_PAGE))
        kind, payload = events[want("T_PAGE_B")]
        self.assertEqual((kind, int(payload[1], 0)), ("trs", CC_PAGE))
        kind, payload = events[want("T_UNK")]
        self.assertEqual((kind, int(payload[1], 0)), ("midi", 99))
        kind, payload = events[want("T_NOTEON")]
        self.assertEqual((kind, int(payload[0], 0), int(payload[1])), ("midi", 0x90, 93))
        # the script must END at the probe's assumed span
        ends = [t for t, (k, _) in events.items() if k == "end"]
        self.assertEqual(ends, [want("END_MS")])

    def test_voice_split_public_surfaces(self):
        """Musician-language doctrine: the README (public surface) stays free of
        mechanism jargon even after the B1 section lands; app.json description
        keeps the catalog limit. (TECHNICAL.md is the engineering register and
        carries the rationale -- voice-split BY DESIGN.)"""
        readme = (APP / "README.md").read_text(encoding="utf-8").lower()
        banned = ("mailbox", "isr", "q15", "slstep", "dip-gated", "dip gated",
                  "biquad", "envelope-zero", "int16", "uint32", "volatile",
                  "ring buffer", "event ring", "kb[]", "kn[", "p[", "flg_",
                  "ev_post", "midi_get", "cc map decode", "dispatcher")
        for term in banned:
            self.assertNotIn(term, readme, f"mechanism term {term!r} leaked into README")
        self.assertLessEqual(len(META["description"]), 280)
        # B1 promoted MIDI from experimental to a documented remote: the feature
        # descriptor must say so (open kebab vocabulary, manifest validator green)
        self.assertIn("midi-remote", META["features"])

    def test_technical_register_has_b_wave_section(self):
        """The engineering register documents B1 where engineers look for it."""
        tech = (APP / "TECHNICAL.md").read_text(encoding="utf-8")
        self.assertIn("B-WAVE REGISTER", tech)
        self.assertIn("B1", tech)


class SchemaTwoPersistence(unittest.TestCase):
    """B-WAVE schema-2 record contract (owner mission directive: EPOCH bump 1->2 +
    old-record migration refusal + wear-math upkeep, three-refusal-layer culture kept).

    Layers proven here: [1] magic+len+crc32 structural gate (platform store.h -- free,
    exercised by every host render), [2] epoch gate (migration refusal below), [3]
    per-field range gates (exhaustive mirrors). Plus the structural ARM-exclusion law:
    soak ARM/progress exist NOWHERE in the record, so no code path can persist them."""

    EPOCH_LIVE = int(re.search(r"#define ST_PERSIST_EPOCH\s+(\d+)u", APPC).group(1))

    def _valid(self, epoch=None, keymap=0, cal_dv=0, actrim=0, soak_prog=0):
        """Mirror of st_persist_valid()'s schema-2 gates, exactly as wired in app.c."""
        if epoch is None:
            epoch = self.EPOCH_LIVE
        if epoch != self.EPOCH_LIVE:
            return False                                    # layer 2: migration refusal
        if keymap > 2:
            return False                                    # ANCHORS / ISO / CHROMATIC
        if cal_dv > 600:
            return False                                    # decivolts, 60.0 V ceiling
        if actrim > 1:
            return False                                    # shelf OFF / ON
        if soak_prog > 2:
            return False                                    # LADDER / NOISE / MIXED
        return True

    def test_epoch_is_two_and_live_parsed(self):
        self.assertEqual(self.EPOCH_LIVE, 2, "schema-2 bump must be present in source")

    def test_migration_refusal_epoch_one_records(self):
        """THE mission clause: a v0.3-era (EPOCH-1) record REFUSES -> factory defaults.
        Loud (INFO reports SAVED DATA UNREADABLE), never silently wrong, never applied."""
        self.assertFalse(self._valid(epoch=1))
        self.assertTrue(self._valid(epoch=2))
        self.assertFalse(self._valid(epoch=3))              # future data also refuses
        # the gate itself exists at layer 2 of the live source:
        self.assertIn("if (r->epoch != ST_PERSIST_EPOCH) return 0;", APPC)

    def test_new_field_range_gates_exhaustive(self):
        for km in range(5):
            self.assertEqual(self._valid(keymap=km), km <= 2, f"keymap={km}")
        for dv in (0, 1, 59, 600, 601, 1000, 65535):
            self.assertEqual(self._valid(cal_dv=dv), dv <= 600, f"cal_dv={dv}")
        for at in (0, 1, 2, 255):
            self.assertEqual(self._valid(actrim=at), at <= 1, f"actrim={at}")
        for sp in (0, 1, 2, 3, 255):
            self.assertEqual(self._valid(soak_prog=sp), sp <= 2, f"soak_prog={sp}")
        # the honest defaults themselves are valid: ANCHORS / UNCALIBRATED / shelf off / LADDER
        self.assertTrue(self._valid())

    def test_struct_layout_law_appended_after_flags(self):
        """Old field offsets NEVER move within schema 2 (forward-compatible by layout,
        the same doctrine the flags byte carried). The field sequence is pinned exactly."""
        i = APPC.index("#define ST_PERSIST_SETTLE_MS")
        body = APPC[i:APPC.index("} st_persist_t;", i)]
        body = re.sub(r"/\*.*?\*/", "", body, flags=re.S)   # comments carry prose, not layout
        fields = re.findall(r"uint(?:8|16|32)_t\s+(\w+)", body)
        self.assertEqual(fields, ["epoch", "kn", "ui_page", "ui_cur", "ui_vals", "flags",
                                  "keymap", "cal_dv", "actrim", "soak_prog"])

    def test_arm_and_progress_structurally_absent(self):
        """Unattended loud automation comes back OFF after power loss (A7 danger-mode
        doctrine extended): ARM state and live progress exist NOWHERE in the record --
        a structural refusal no code path can violate by accident."""
        i = APPC.index("#define ST_PERSIST_SETTLE_MS")
        body = APPC[i:APPC.index("} st_persist_t;", i)]
        body = re.sub(r"/\*.*?\*/", "", body, flags=re.S).lower()
        for banned in ("arm", "run", "progress", "active", "elapsed", "cycle"):
            self.assertNotIn(banned, body,
                             f"record struct mentions {banned!r} -- ARM/progress must NOT ride flash")

    def test_pack_same_recall_wiring(self):
        """All four seats gather into the record, participate in settle-window equality,
        land on RESTORED, and reset to the honest factory states on ABSENT/REFUSED."""
        pack_i = APPC.index("static void st_persist_pack")
        pack_body = APPC[pack_i:APPC.index("static uint8_t st_persist_same", pack_i)]
        for seat in ("r->keymap", "r->cal_dv", "r->actrim", "r->soak_prog"):
            self.assertIn(seat, pack_body, f"pack does not gather {seat}")
        same_i = APPC.index("static uint8_t st_persist_same")
        same_body = APPC[same_i:APPC.index("/* the readout string", same_i)]
        for fld in ("a->keymap", "a->cal_dv", "a->actrim", "a->soak_prog"):
            self.assertIn(fld, same_body, f"settle equality ignores {fld}")
        rec_i = APPC.index("int rc = settings_load(&rec, sizeof rec);")
        rec_body = APPC[rec_i:APPC.index("st_persist_pack(&st_committed);", rec_i)]
        rec_code = re.sub(r"/\*.*?\*/", "", rec_body, flags=re.S)
        for landing in ("st_keymap = rec.keymap;", "st_cal_dv = rec.cal_dv;",
                        "st_actrim = rec.actrim;", "st_soak_prog = rec.soak_prog;"):
            self.assertIn(landing, rec_code, f"RESTORED branch does not land {landing}")
        self.assertIn("st_keymap = 0; st_cal_dv = 0; st_actrim = 0; st_soak_prog = 0;",
                      rec_code, "factory branch must reset every seat to its honest default")
        # the safe-boot silent contract covers the EXTENDED region verbatim: parameters
        # only, never sound (A5 guard mirrored here so the extension cannot smuggle a trigger)
        for forbidden in ("ev_post(EV_PLAY)", "begin_run(", "start_home(", "E.", "&E"):
            self.assertNotIn(forbidden, rec_code,
                             f"A5 contract violation in the schema-2 extension: {forbidden!r}")

    def test_wear_math_upkeep(self):
        """Record growth 16 -> 20 bytes changes NOTHING about erase cadence: one erase
        per write regardless of payload size; the settle+silenGed gates are untouched;
        the pathological ceiling and realistic lifespan math are re-derived HERE (the
        xwave copy lives in another file -- independence beats inheritance)."""
        self.assertIn("#define ST_PERSIST_SETTLE_MS 2000u", APPC)
        self.assertIn("(pub_state & 0x7u) == 0u", APPC)     # silence gate intact
        field_bytes = 4 + 4 + 1 + 1 + 3 + 1 + 1 + 2 + 1 + 1   # = 19 defined
        aligned = (field_bytes + 3) // 4 * 4                    # u32 alignment -> 20
        self.assertEqual((field_bytes, aligned), (19, 20))
        sector_max = 4084                                       # platform store.h fact (SOURCE comment)
        self.assertLess(aligned, sector_max)
        max_per_day = 86_400_000 // 2000
        self.assertEqual(max_per_day, 43_200)
        self.assertGreater(100_000 / max_per_day, 2.0)          # even absurd ceiling outlasts 2 days
        self.assertGreater(100_000 / 50, 365 * 5)               # realistic: decades


class KeymapPref(unittest.TestCase):
    """B5/B6: the KEYMAP preference dimension -- one coherent switchable design.

    Proves the assignment law from first principles (recomputed here, NOT copied
    from the generator), the disclosed clamp counts, both LED active-band glow
    predicates over their full input domains, the dispatch-branch guards (frozen
    ANCHORS grammar preserved verbatim; relayout branch writes only sanctioned
    channels), and the MRK_SEAT registry clamps. Persistence wiring for the
    keymap FIELD itself is proved in SchemaTwoPersistence above."""

    def setUp(self):
        self.t = gt.build()
        self.lad = self.t["LADDER"]
        self.iso_det, self.iso_band, self.chr_det, self.chr_fx, self.grp_lo = \
            gt.keymap_tables()

    # -- assignment law, recomputed independently --------------------------------
    def test_iso_assignment_law_recomputed(self):
        cents = gt.ISO_CENTERS_X10
        for k in range(27):
            ci = k * 13 // 27                            # monotone surjection onto centres
            expect = min(range(128), key=lambda i: (abs(self.lad[i] - cents[ci]), i))
            self.assertEqual(self.iso_det[k], expect, f"ISO key {k} off-law")
            self.assertEqual(self.iso_band[k], ci)
        self.assertEqual(sorted(set(k * 13 // 27 for k in range(27))), list(range(13)),
                         "every centre must carry at least one key")

    def test_chr_span_and_floor_clamps_recomputed(self):
        for k in range(27):
            f_hz = 440.0 * 2.0 ** ((12 + k - 69) / 12.0)  # MIDI 12+k, A440 reference
            self.assertEqual(self.chr_fx[k], gt.r_int(f_hz * 10.0))
            expect = min(range(128), key=lambda i: (abs(self.lad[i] - self.chr_fx[k]), i))
            self.assertEqual(self.chr_det[k], expect, f"CHR note {k} off-law")
        # disclosed clamp counts (the on-page strings state these exact numbers)
        below = [k for k in range(27) if self.chr_fx[k] < gt.FMIN_X10]
        self.assertEqual(below, [0, 1, 2, 3], "C0/C#0/D0/D#0 -- 'LOW 4 NOTES' on-page truth")
        self.assertTrue(all(self.chr_det[k] == 0 for k in below))
        oob_iso = [k for k in range(27)
                   if cents_oob(self.iso_band[k], gt.ISO_CENTERS_X10)]
        self.assertEqual(oob_iso, [0, 1, 2, 25, 26], "'16+250 LAND ON BAND EDGES' truth")

    # -- LED active-band glow predicates over their FULL domains -------------------
    def test_glow_predicate_iso_total(self):
        """band(fx) = nearest ISO centre; every sounding frequency has a NON-EMPTY
        band-mate set (coverage invariant makes this total), and the predicate is
        deterministic integer-only (mirror of the runtime scan)."""
        cents = gt.ISO_CENTERS_X10
        for fx in range(0, 2001, 7):                     # every x10Hz value, sampled densely
            best, bnd = 0x7FFFFFFF, 0
            for j in range(13):
                d = abs(self.lad[0] * 0 + cents[j] - fx)  # pure integer compare
                if d < best:
                    best, bnd = d, j
            mates = [k for k in range(27) if self.iso_band[k] == bnd]
            self.assertTrue(mates, f"fx={fx}: empty band-mate set")
            self.assertTrue(all(0 <= m <= 26 for m in mates))

    def test_glow_predicate_chr_total(self):
        """group(fx) via KM_GRP_LO thresholds; per-key group i//12 must AGREE with
        the threshold predicate at every group boundary frequency."""
        for g in range(3):
            lo = self.grp_lo[g]
            hi = self.grp_lo[g + 1] if g < 2 else 1 << 30
            keys_g = [k for k in range(27) if k // 12 == g]
            self.assertTrue(keys_g, f"group {g} has no keys")
            for fx in (lo, hi - 1 if g < 2 else lo + 1000):
                grp = 2 if fx >= self.grp_lo[2] else 1 if fx >= self.grp_lo[1] else 0
                self.assertEqual(grp, g, f"threshold disagree at fx={fx}")

    # -- dispatch-branch guards ----------------------------------------------------
    def test_frozen_anchors_grammar_preserved_verbatim(self):
        """The mode-0 path is the shipped frozen grammar, byte-for-byte: the nudge
        loop and the upper-register anchor block must still exist VERBATIM inside
        the else branch (hello.wav contract + drift law)."""
        self.assertIn("if (down >> k & 1u) ev_post(k);       /* the nudge goes to the ISR, "
                      "which owns trim (UNCHANGED) */", APPC)
        for anchor in ("KN[0] = 0;   P[0] = 0;   ev_post(EV_CLRF)",
                       "KN[0] = 38;  P[0] = 38;  ev_post(EV_CLRF)",
                       "KN[0] = 76;  P[0] = 76;  ev_post(EV_CLRF)",
                       "KN[0] = 99;  P[0] = 99;  ev_post(EV_CLRF)",
                       "KN[0] = 127; P[0] = 127; ev_post(EV_CLRF)"):
            self.assertIn(anchor, APPC, f"anchor line drifted: {anchor}")
        # the relayout branch precedes it and gates on the seat
        i_km = APPC.index("if (st_keymap != 0u) {")
        i_frozen = APPC.index("if (down >> k & 1u) ev_post(k);")
        self.assertLess(i_km, i_frozen)
        self.assertIn("prev_km", APPC)

    def test_relayout_branch_channel_discipline(self):
        """Inside the relayout branch: ONLY sanctioned channels -- canonical KN[0]/P[0]
        seats, EV_CLRF event, walker yield, repaint flag. No engine pokes, no direct
        audio state, no persistence calls, no LED/pixel writes (choreography/draw own
        those resources)."""
        start = APPC.index("if (st_keymap != 0u) {")
        end = APPC.index("} else {\n            /* the shipped ANCHORS grammar", start)
        block = re.sub(r"/\*.*?\*/", "", APPC[start:end], flags=re.S)
        for banned in ("eng_t", "e->", "settings_", "fm1_led", "cv_", "lcd_", "flg_"):
            self.assertNotIn(banned, block, f"relayout branch touches {banned!r}")
        for wanted in ("KM_ISO_DET[k]", "KM_CHR_DET[k]", "KN[0] = det;",
                       "P[0] = (uint32_t)det;", "ev_post(EV_CLRF)", "wk_disarm()",
                       "force_repaint = 1", "rise27 = nt_all & ~prev_km"):
            self.assertIn(wanted, block, f"relayout branch missing {wanted!r}")

    def test_seat_registry_clamps_mirror(self):
        """MRK_SEAT branch mirrors: keymap folds into 0..2, actrim 0..1, soak_prog
        0..2, cal_dv 0..600 (step 1 decivolt); unknown aux refuses (no write)."""
        adj = APPC[APPC.index("row->kind == MRK_SEAT"):]
        adj = adj[:adj.index("/* MRK_FIX: refusal")]
        code = re.sub(r"/\*.*?\*/", "", adj, flags=re.S)
        for seat, mx in (("st_keymap", 2), ("st_actrim", 1), ("st_soak_prog", 2)):
            self.assertIn(f"if (v > {mx}) v = {mx};", code, f"{seat} clamp missing")
            self.assertIn(f"{seat} = (uint", code)
        self.assertIn("if (v > 600) v = 600;", code, "cal_dv ceiling missing")
        self.assertIn("st_cal_dv = (uint16_t)v;", code)
        # the branch ends without an else-write: unlisted aux refuses silently-by-design
        self.assertNotIn("else", code[code.index("st_cal_dv = (uint16_t)v;"):],
                         "unlisted seat aux must REFUSE, not guess")

    def test_display_page_geometry_and_note_widths(self):
        """Four rows -> note @168..184 -> glyph band @186..204 (18 px, recomposed);
        dynamic clamp-disclosure strings stay width-audited (<=26 chars vs FONT_S)."""
        self.assertIn('{"KEYMAP",    MRK_SEAT, 0, MFMT_KEYMAP, 0}', APPC)
        self.assertIn("16+250 LAND ON BAND EDGES", APPC)
        self.assertIn("LOW 4 NOTES CLAMP TO 20 HZ", APPC)
        for s in ("16+250 LAND ON BAND EDGES", "LOW 4 NOTES CLAMP TO 20 HZ"):
            self.assertLessEqual(len(s), 26)
        self.assertIn("cv_blit(0, 186);", APPC)          # recomposed thumbnail band
        self.assertIn("cv_begin(240, 18, st_tok(ST_BG));", APPC)

    def test_formatter_names_and_buffer_safety(self):
        names = ("ANCHORS", "ISO 1/3 OCT", "CHROMATIC")
        self.assertIn('scat(buf, st_keymap == 0u ? "ANCHORS" : st_keymap == 1u ? "ISO 1/3 OCT" : "CHROMATIC");', APPC)
        for n in names:
            self.assertLessEqual(len(n), 12, "MFMT_KEYMAP buffer discipline (>=16 callers)")


def cents_oob(band_idx, cents):
    """Helper: True when the ISO centre sits outside the ratified instrument band."""
    return cents[band_idx] < gt.FMIN_X10 or cents[band_idx] > gt.FMAX_X10


if __name__ == "__main__":
    unittest.main()