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
                       "force_repaint = 1", "rise27 = nt_all & ~prev_km",
                       # B2 PIN (authorized drift, same-commit culture): the full-matrix hand
                       # yield must be PRESENT. It routes through soak_yield_if_armed() so the
                       # branch keeps zero raw flg_ tokens -- deleting the arbitration now
                       # FAILS this guard instead of passing by absence (false-green law).
                       "soak_yield_if_armed()"):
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


# ---------------------------------------------------------------------------
# B4: the VOLTS page + Vrms estimator -- pure-python mirror of st_vrms_est_cdV
# ---------------------------------------------------------------------------
def volts_est_cdV(t, cal_dv, kn1, mlact, ovr, ceil_idx, sub, fx_x10, actrim):
    """EXACT integer mirror of st_vrms_est_cdV() in app.c (command-domain model).

    Every stage in the engine's own composition order, verbatim:
      CC7 latch -> A5 ceiling (stricter wins) -> A7 subsonic cap -> scale by
      GAIN ratio (round-half-up via +ref/2, 32-bit divide) -> ACTRIM shelf
      (only when engaged AND sub-floor, bucket = (fx-1)/10, Q8 half-up).
    Returns centivolts (0.01 V); 0 doubles as the UNCAL sentinel (cal_dv == 0).
    """
    gain, ceil_q15, actrim_q8 = t["GAIN"], t["CEIL_Q15"], t["ACTRIM_Q8"]
    ref = gain[127]                                     # == 32767, invariant-gated
    if cal_dv == 0:
        return 0                                        # UNCAL: refusal, never guesses
    g = gain[kn1 if kn1 <= 127 else 127]
    if mlact and ovr <= 127:
        g = gain[ovr]
    ci = ceil_idx & 7
    if ci and g > ceil_q15[ci]:
        g = ceil_q15[ci]
    if sub and g > ceil_q15[2]:
        g = ceil_q15[2]
    num = cal_dv * 10 * g + ref // 2                    # u64 product, PROVEN < 2^31
    cdV = num // ref                                    # non-negative => C-trunc == floor
    if actrim and fx_x10 < gt.FMIN_X10:                 # FX_LO == 200 (20.0 Hz)
        b = (fx_x10 - 1) // 10 if fx_x10 > 0 else 0
        if b > 19:
            b = 19
        cdV = (cdV * actrim_q8[b] + 128) >> 8
    return cdV


def volts_fmt(cdV):
    """Mirror of the MFMT_VRMSEST / MFMT_CALDV display formatting."""
    return "{}.{:.0f} V".format(cdV // 100, (cdV // 10) % 10)


class VrmsEstimateMirror(unittest.TestCase):
    """B4 estimator physics: recomputed here from the GENERATED tables, never
    copied from firmware constants. Covers the calibration-point identity,
    monotonicity, the ceiling/sub/MIDI composition order (stricter wins, caps
    never raise), the ACTRIM shelf gating + bucket law over its whole reachable
    domain, the UNCAL refusal state, and the overflow/bounds audit that makes
    the 32-bit-divide claim true."""

    def setUp(self):
        self.t = gt.build()
        self.gain = self.t["GAIN"]

    def test_calibration_point_identity(self):
        """At the calibration point (detent 127, no caps/MIDI/shelf) the estimate
        reproduces the entered reading EXACTLY -- by construction, the whole
        point of a one-point calibration."""
        for cal in (1, 7, 123, 345, 600):
            est = volts_est_cdV(self.t, cal, 127, 0, 0, 0, 0, 500, 0)
            self.assertEqual(est, cal * 10, f"cal {cal} dV must read back exactly")
            self.assertEqual(volts_fmt(est), "{}.{} V".format(cal // 10, cal % 10))

    def test_level_monotonicity(self):
        """Voltage is proportional to commanded amplitude: the estimate must be
        monotone non-decreasing across the level detents (GAIN table is the
        ladder; any inversion would be a firmware/table bug)."""
        prev = -1
        for lv in range(128):
            est = volts_est_cdV(self.t, 200, lv, 0, 0, 0, 0, 500, 0)
            self.assertGreaterEqual(est, prev, f"estimate inverted at detent {lv}")
            prev = est
        # endpoint sanity: detent 0 is the quietest rung, detent 127 full scale
        self.assertLess(volts_est_cdV(self.t, 200, 0, 0, 0, 0, 0, 500, 0),
                        volts_est_cdV(self.t, 200, 127, 0, 0, 0, 0, 500, 0))

    def test_ceiling_never_raises_and_sub_cap_composes(self):
        """A5/A7 composition order verbatim: caps only LOWER the estimate; the
        owner ceiling applies first, the subsonic cap second (stricter wins)."""
        base = volts_est_cdV(self.t, 300, 127, 0, 0, 0, 0, 500, 0)
        for ci in range(8):
            e = volts_est_cdV(self.t, 300, 127, 0, 0, ci, 0, 500, 0)
            self.assertLessEqual(e, base, f"ceiling idx {ci} RAISED the estimate")
            if self.t["CEIL_Q15"][ci] >= self.gain[127]:
                self.assertEqual(e, base, "a ceiling at/above full scale must be inert")
        # sub cap: composes AFTER the owner ceiling, value CEIL_Q15[2], never raises
        e_sub = volts_est_cdV(self.t, 300, 127, 0, 0, 0, 1, 500, 0)
        self.assertLessEqual(e_sub, base)
        e_both = volts_est_cdV(self.t, 300, 127, 0, 0, 7, 1, 500, 0)
        e_own = volts_est_cdV(self.t, 300, 127, 0, 0, 7, 0, 500, 0)
        self.assertLessEqual(e_both, e_own, "sub cap must lower further, never raise")
        # a HIGH owner ceiling (idx 7 near full scale) + sub => sub decides
        if self.t["CEIL_Q15"][7] > self.t["CEIL_Q15"][2]:
            self.assertLessEqual(e_both,
                                 volts_est_cdV(self.t, 300, 127, 0, 0, 2, 1, 500, 0))

    def test_midi_cc7_override_law(self):
        """The engine's OWN latch semantics mirrored: override applies only while
        latched AND in range; an out-of-range value falls back to the knob; the
        panel seat still governs when the latch is off (EV_CLRL doctrine)."""
        knob_lv, midi_lv = 100, 127
        e_knob = volts_est_cdV(self.t, 150, knob_lv, 0, 0, 0, 0, 500, 0)
        e_ovr = volts_est_cdV(self.t, 150, knob_lv, 1, midi_lv, 0, 0, 500, 0)
        self.assertNotEqual(e_knob, e_ovr, "CC7 override must move the estimate")
        self.assertEqual(e_ovr, volts_est_cdV(self.t, 150, midi_lv, 0, 0, 0, 0, 500, 0),
                         "latched override == the knob seat at the same detent")
        # out-of-range mailbox value: ignored (engine reads midi_lvl_ovr <= 127)
        e_bad = volts_est_cdV(self.t, 150, knob_lv, 1, 999, 0, 0, 500, 0)
        self.assertEqual(e_bad, e_knob, "ovr > 127 must fall back to the knob")
        # latch OFF: mailbox value irrelevant even if present
        e_off = volts_est_cdV(self.t, 150, knob_lv, 0, midi_lv, 0, 0, 500, 0)
        self.assertEqual(e_off, e_knob)

    def test_actrim_shelf_gating_and_bucket_law(self):
        """Shelf engages ONLY when toggled AND sub-floor; the bucket law is the
        part-1 ratified mapping (fx-1)/10 -- top SUBLOG rung 15.0 Hz lands on
        bucket 14 (factor 191/256), NOT bucket 15. Above the floor: untouched."""
        cal, lv = 256, 127
        e_plain = volts_est_cdV(self.t, cal, lv, 0, 0, 0, 0, 500, 0)
        # engaged + audible frequency => NO change (gating law)
        self.assertEqual(volts_est_cdV(self.t, cal, lv, 0, 0, 0, 0, 500, 1), e_plain)
        # disengaged + sub-floor => NO change
        self.assertEqual(volts_est_cdV(self.t, cal, lv, 0, 0, 0, 0, 150, 0), e_plain)
        # boundary: fx == FX_LO (20.0 Hz) is NOT sub-floor => untouched
        self.assertEqual(volts_est_cdV(self.t, cal, lv, 0, 0, 0, 0, gt.FMIN_X10, 1), e_plain)
        ac = self.t["ACTRIM_Q8"]
        # every reachable SUBLOG rung: factor must match the ratified table entry
        for rung in self.t["SUBLOG"]:
            got = volts_est_cdV(self.t, cal, lv, 0, 0, 0, 0, rung, 1)
            b = (rung - 1) // 10
            expect = (e_plain * ac[b] + 128) >> 8
            self.assertEqual(got, expect, f"rung {rung} bucket law broken")
        # the disclosed top: 15.0 Hz => bucket 14 => 191/256 (-2.4 dB class)
        self.assertEqual(ac[14], 191)
        top = volts_est_cdV(self.t, cal, lv, 0, 0, 0, 0, 150, 1)
        self.assertAlmostEqual(top / e_plain, 191 / 256, delta=0.005)
        # monotone non-decreasing in frequency across the live range (physical:
        # coupling sag shrinks as f rises toward the corner)
        seq = [volts_est_cdV(self.t, cal, lv, 0, 0, 0, 0, r, 1)
               for r in self.t["SUBLOG"]]
        self.assertEqual(seq, sorted(seq), "shelf must be monotone in frequency")

    def test_uncal_refusal_state(self):
        """cal_dv == 0 is the refusal state: the estimator returns the sentinel
        and the formatter prints UNCAL -- it NEVER guesses a number."""
        self.assertEqual(volts_est_cdV(self.t, 0, 127, 1, 127, 7, 1, 10, 1), 0)
        self.assertIn('"UNCAL"', APPC, "refusal string must exist in the formatter")

    def test_overflow_bounds_audit(self):
        """The 32-bit-divide claim, machine-checked over the WHOLE input domain:
        numerator < 2^31, quotient <= 6000, displayed string <= 7 chars (the
        caller buffers are >= 16; house discipline is <= 15 + NUL)."""
        worst_num = 600 * 10 * self.gain[127] + self.gain[127] // 2
        self.assertLess(worst_num, 2 ** 31)
        for cal in (0, 1, 60, 345, 600):
            for lv in range(0, 128, 13):
                for ci in (0, 3, 7):
                    for sub in (0, 1):
                        for fx in (0, 10, 150, 199, 200, 2000):
                            for act in (0, 1):
                                est = volts_est_cdV(self.t, cal, lv, 0, 0, ci, sub, fx, act)
                                self.assertLessEqual(est, 6000, "quotient bound blown")
                                s = volts_fmt(est) if cal else "UNCAL"
                                self.assertLessEqual(len(s), 7, f"display too wide: {s}")

    def test_full_scale_display_string(self):
        """600 dV entered + full level => '60.0 V' exactly (the range gate's
        ceiling, readable on-page)."""
        est = volts_est_cdV(self.t, 600, 127, 0, 0, 0, 0, 500, 0)
        self.assertEqual(est, 6000)
        self.assertEqual(volts_fmt(est), "60.0 V")


class VoltsPageGuards(unittest.TestCase):
    """Source guards for the B4 page: make silent drift loud. Everything here
    binds literals/structure in app.c that the mirror above depends on."""

    def test_page_appended_at_tail_with_rows_and_note(self):
        # AUTHORIZED DRIFT 2026-12-24 (B2): PG_SOAK appended after PG_VOLTS in the same
        # commit as this literal refresh; VOLTS keeps its ratified slot and rows/note.
        # AUTHORIZED DRIFT 2026-12-24 (B3): PG_REW appended after PG_SOAK in the same
        # commit; VOLTS/SOAK keep their ratified slots and rows/notes; pages 0..18 unchanged.
        # A9 AUDIT (AUTHORIZED DRIFT): PG_XOV appended at the tail in the same commit as
        # this literal refresh; pages 0..19 keep their ratified meanings.
        self.assertIn("PG_ALIGN, PG_VOLTS, PG_SOAK, PG_REW, PG_XOV, NPAGES };", APPC)
        self.assertIn('{"VOLTS",     ROWS_VOLTS,', APPC)
        self.assertIn('"EST FROM ONE CAL AT 50HZ"', APPC,
                      "procedure note on-page (musician language, width-audited)")
        i_volts = APPC.index('{"VOLTS",')
        i_align = APPC.index('{"ALIGN",')
        self.assertGreater(i_volts, i_align, "PAGES table order mirrors the enum")
        # B3: the REW entry sits at the NEW tail, physically after SOAK (append-only law)
        self.assertIn('{"REW",       ROWS_REW,', APPC)
        i_rew = APPC.index('{"REW",')
        i_soak = APPC.index('{"SOAK",')
        self.assertGreater(i_rew, i_soak, "REW entry physically after SOAK in the PAGES table")

    def test_row_literals_and_seat_registry_binding(self):
        self.assertIn('{"ESTIMATE", MRK_READ,  255, MFMT_VRMSEST, 0}', APPC)
        self.assertIn('{"LEVEL",    MRK_KNOB, 1,   MFMT_DB,      0}', APPC)
        self.assertIn('{"CAL 50HZ", MRK_SEAT, 3,   MFMT_CALDV,   0}', APPC)
        self.assertIn('{"AC TRIM",  MRK_SEAT, 1,   MFMT_ACTRM,   0}', APPC)
        # the seat rows bind the PART-1 registry slots verbatim (aux 3 = cal_dv,
        # aux 1 = actrim) -- the dispatch branches must still carry those clamps
        self.assertIn("} else if (row->aux == 3u) {                /* st_cal_dv: B4 decivolt entry */", APPC)
        self.assertIn("if (v > 600) v = 600;", APPC)
        self.assertIn("} else if (row->aux == 1u) {                /* st_actrim: B4 shelf toggle */", APPC)
        self.assertIn("if (v > 1) v = 1;", APPC)

    def test_mrk_read_is_append_only_and_refuses_edits(self):
        m = re.search(r"enum \{ (MRK_KNOB = 0.*?)\};", APPC, re.S)
        if m is None:
            self.fail("row-kind enum not found in app.c")
        body = re.sub(r"/\*.*?\*/", "", m.group(1), flags=re.S)
        names = [tok.strip() for tok in body.split(",") if tok.strip()]
        names = [re.sub(r"\s*=.*$", "", n).strip() for n in names]
        self.assertEqual(names[:6], ["MRK_KNOB", "MRK_UI", "MRK_FIX", "MRK_FLAG",
                                     "MRK_CELL", "MRK_SEAT"], "existing kinds unchanged")
        self.assertEqual(names[6], "MRK_READ", "B4 kind appended at value 6")
        # refusal by ABSENCE: ui_adjust must have no MRK_READ branch (the CALIB
        # doctrine -- unknown kinds fall through and do nothing)
        ua = APPC[APPC.index("static void ui_adjust"):APPC.index("static void ui_nav")]
        self.assertNotIn("MRK_READ", ua, "ESTIMATE row must refuse edits structurally")

    def test_formatter_append_only_and_disclosure_strings(self):
        m = re.search(r"enum \{ (MFMT_DB = 0.*?)\};", APPC, re.S)
        if m is None:
            self.fail("formatter enum not found in app.c")
        body = re.sub(r"/\*.*?\*/", "", m.group(1), flags=re.S)
        names = [tok.strip() for tok in body.split(",") if tok.strip()]
        names = [re.sub(r"\s*=.*$", "", n).strip() for n in names]
        # B3 AUDIT (AUTHORIZED DRIFT): the tail GREW AGAIN -- three REW formatters appended
        # AFTER the B2 quartet (append-only law: every earlier slot keeps its meaning).
        # The guard binds the FULL current tail, never a stale prefix.
        # A9 AUDIT (AUTHORIZED DRIFT): the tail GREW AGAIN -- three XOV formatters appended
        # AFTER the REW trio (append-only law: every earlier slot keeps its meaning). The
        # guard binds the FULL current tail, never a stale prefix.
        self.assertEqual(names[-14], "MFMT_KEYMAP", "part-1 tail intact (KEYMAP last of part 1)")
        self.assertEqual(names[-13:-10], ["MFMT_VRMSEST", "MFMT_CALDV", "MFMT_ACTRM"],
                         "B4 formatters appended after the part-1 tail")
        self.assertEqual(names[-10:-6], ["MFMT_SOAKPROG", "MFMT_SOAKARM", "MFMT_SOAKLEFT",
                                         "MFMT_SOAKCYC"],
                         "B2 formatters appended after the B4 trio (APPEND-ONLY)")
        self.assertEqual(names[-6:-3], ["MFMT_REWARM", "MFMT_REWST", "MFMT_REWPRG"],
                         "B3 formatters appended after the B2 quartet (APPEND-ONLY)")
        self.assertEqual(names[-3:], ["MFMT_XOVARM", "MFMT_XOVFAM", "MFMT_XOVCNR"],
                         "A9 formatters appended after the B3 trio (APPEND-ONLY)")
        self.assertIn('"UNCAL"', APPC)
        self.assertIn('"SUB-20HZ TRIM IS A MODEL"', APPC,
                      "approximation disclosure rides the note strip while engaged")
        self.assertLessEqual(len("SUB-20HZ TRIM IS A MODEL"), 26)
        self.assertLessEqual(len("EST FROM ONE CAL AT 50HZ"), 26)

    def test_estimator_is_ui_rate_zero_isr_contact(self):
        """The estimator is called from EXACTLY one place (the row formatter,
        draw path) -- never from app_audio/block_update/the dispatch blocks."""
        calls = [m.start() for m in re.finditer(r"st_vrms_est_cdV\(", APPC)]
        self.assertEqual(len(calls), 2, "definition + one call site only")
        callee_site = calls[1]
        self.assertGreater(callee_site, APPC.index("static void st_row_value"),
                           "the single call must live inside st_row_value")
        audio_region = APPC[APPC.index("static void app_audio"):APPC.index("/* @ENGINE_END */")]
        self.assertNotIn("st_vrms_est_cdV", audio_region)
        # the publish itself is store-only, inside the UI-rate publish block
        # (anchors: the publish walk starts at pub_inc and ends at the load
        # telemetry line -- "t0 = fm1_ticks() - t0;" is unique to that block)
        pub_region = APPC[APPC.index("pub_inc = e->inc;"):APPC.index("t0 = fm1_ticks() - t0;")]
        self.assertIn("pub_mlact = e->ml_act ? 1u : 0u;", pub_region)
        self.assertNotIn("pub_mlact = ", audio_region.replace("pub_mlact = e->ml_act ? 1u : 0u;", ""))

    def test_poll_gate_includes_volts_while_running(self):
        self.assertIn("(ui_page == PG_VOLTS && (pub_state & 1u))", APPC,
                      "live estimate joins the 100 ms cadence WHILE RUNNING")

    def test_persist_range_gates_cover_the_seats(self):
        self.assertIn("if (r->cal_dv > 600u) return 0;", APPC)
        self.assertIn("if (r->actrim > 1u) return 0;", APPC)
        self.assertIn("r->cal_dv = st_cal_dv;", APPC)
        self.assertIn("r->actrim = (uint8_t)st_actrim;", APPC)
        self.assertIn("a->cal_dv != b->cal_dv", APPC, "settle-change detector watches cal")
        self.assertIn("a->actrim != b->actrim", APPC)

    def test_voice_split_public_surfaces(self):
        """README describes the page in musician language; zero mechanism terms
        on public surfaces (house voice-split law)."""
        readme = (APP / "README.md").read_text(encoding="utf-8").lower()
        self.assertIn("volts", readme, "the page must be introduced to players")
        for banned in ("q8", "q15", "isr", "mailbox", "mrk_", "mfmt", "st_cal_dv",
                       "st_actrim", "pub_mlact", "centivolt"):
            self.assertNotIn(banned, readme, f"mechanism term '{banned}' leaked to README")
        desc = META.get("description", "")
        self.assertLessEqual(len(desc), 280, "app.json description budget preserved")


class B4VoltsLockstep(unittest.TestCase):
    """BOTH files read (b5 lockstep precedent): every T4_*/B4_END_MS constant in
    bwave_probes.py must match the actual event in z-b4_volts.txt, and the two
    multi-detent walks must obey the FOLD RULE (spaced SINGLE detents). Edit
    together, always -- a moved timestamp without the probe (or vice versa)
    fails HERE first, loudly."""

    def _script_events(self):
        events = {}
        order = []
        for line in (SCRIPTS / "z-b4_volts.txt").read_text(encoding="utf-8").splitlines():
            code = line.strip()
            if not code or code.startswith("#"):
                continue
            code = code.split("#", 1)[0].strip()
            if not code:
                continue
            toks = code.split()
            t = int(toks[0])
            kind = toks[1]
            payload = tuple(toks[2:])
            events[t] = (kind, payload)
            order.append((t, kind, payload))
        return events, order

    def setUp(self):
        self.probe_src = (SCRIPTS / "bwave_probes.py").read_text(encoding="utf-8")
        self.consts = dict(re.findall(r"^(T4_\w+|B4_END_MS) = (\d+)", self.probe_src, re.M))
        self.events, self.order = self._script_events()

    def want(self, name):
        self.assertIn(name, self.consts, f"{name} missing from probe constants")
        return int(self.consts[name])

    def test_every_t4_constant_pins_a_real_event(self):
        checks = {
            "T4_TRIGGER": ("btn", ("12",)),
            "T4_MENU_OPEN": ("btn", ("3",)),
            "T4_WRAP_HOP": ("enc", ("5", "-1")),
            "T4_WRAP_HOP2": ("enc", ("5", "-1")),   # B2 AUDIT: hop #2 SOAK(17)->VOLTS(16);
                                                    #   the one-hop law re-derived one grow later
            "T4_WRAP_HOP3": ("enc", ("5", "-1")),   # B3 AUDIT: hop #3 SOAK(17)->VOLTS(16) --
                                                    #   PG_REW(18) appended, the backward wrap
                                                    #   from MAIN now lands REW first; THREE
                                                    #   spaced single detents carry the story to
                                                    #   VOLTS (0 -> 18 -> 17 -> 16). Navigation
                                                    #   is AUDIO-NEUTRAL: the WAV golden is
                                                    #   invariant across this re-derivation.
            "T4_CAL_START": ("enc", ("3", "1")),
            "T4_CAL_END": ("enc", ("3", "1")),
            "T4_LVL_START": ("enc", ("3", "-1")),
            "T4_LVL_END": ("enc", ("3", "-1")),
            "T4_TRIM_TOG": ("enc", ("3", "1")),
            "T4_MENU_CLOSE": ("btn", ("3",)),
            "T4_STOP": ("btn", ("12",)),
        }
        for name, (kind, payload) in checks.items():
            t = self.want(name)
            self.assertEqual(self.events.get(t), (kind, payload),
                             f"{name}={t} ms does not carry {kind} {payload}")
        ends = [t for t, (k, _) in self.events.items() if k == "end"]
        self.assertEqual(ends, [self.want("B4_END_MS")],
                         "the script must END exactly at B4_END_MS")

    def test_fold_rule_both_walks_are_spaced_single_detents(self):
        ts = sorted(self.events)
        cal_walk = [t for t in ts if self.events[t] == ("enc", ("3", "1"))
                    and self.want("T4_CAL_START") <= t <= self.want("T4_CAL_END")]
        self.assertEqual(len(cal_walk), 25, "CAL entry = TWENTY-FIVE single detents (+1 dV each)")
        gaps = [b - a for a, b in zip(cal_walk[:-1], cal_walk[1:])]
        self.assertTrue(all(g >= 200 for g in gaps), f"CAL detents spaced >=200 ms: {gaps}")
        lvl_walk = [t for t in ts if self.events[t] == ("enc", ("3", "-1"))
                    and self.want("T4_LVL_START") <= t <= self.want("T4_LVL_END")]
        self.assertEqual(len(lvl_walk), 6, "LEVEL walk = SIX single detents down (100 -> 94)")
        gaps = [b - a for a, b in zip(lvl_walk[:-1], lvl_walk[1:])]
        self.assertTrue(all(g >= 200 for g in gaps), f"LEVEL detents spaced >=200 ms: {gaps}")

    def test_menu_toggle_bookkeeping_and_story_shape(self):
        b3 = sorted(t for t, (k, p) in self.events.items() if k == "btn" and p == ("3",))
        self.assertEqual(len(b3), 2, "menu opened/closed exactly once each (tracked pair)")
        self.assertEqual(b3, [self.want("T4_MENU_OPEN"), self.want("T4_MENU_CLOSE")])
        shots = sorted(t for t, (k, _) in self.events.items() if k == "shot")
        self.assertEqual(len(shots), 6, "six gallery frames A..F across the story beats")
        # monotonic timeline
        self.assertEqual(sorted(self.events), list(self.events), "script monotonic in time")
        # the wrap hops land ONE detent per hop before the tail's page enum grows again:
        # MAIN(0) backwards == PG_REW == NPAGES-1 under the LIVE enum (NPAGES-trap law).
        # B2 AUDIT: z-b4's navigation was re-derived in the SAME commit as that grow --
        # TWO backward hops carried it to VOLTS(16). B3 AUDIT (AUTHORIZED DRIFT): PG_REW(18)
        # appended -> THREE backward hops now (0 -> 18 -> 17 -> 16), re-derived in the SAME
        # commit; navigation is audio-neutral, so the recorded WAV golden is invariant
        # across the re-derivation (verified by re-render + sha compare at delivery).
        m = re.search(r"enum \{ PG_MAIN = 0,(.*?)NPAGES \}", APPC, re.S)
        if m is None:
            self.fail("page enum not found")
        npages = len([tok for tok in re.sub(r"/\*.*?\*/", "", m.group(1), flags=re.S).split(",")
                      if tok.strip()]) + 1
        self.assertIn("PG_VOLTS", APPC)
        self.assertEqual(npages, 20, "A9 made the table TWENTY pages (live parse; "
                         "AUTHORIZED DRIFT: the B3-era literal said NINETEEN -- refreshed in "
                         "the same commit as the PG_XOV append, per the drift-guard culture)")
        # probe windows must sit inside their phases (no window may straddle an event)
        self.assertLess(self.want("T4_CAL_START"), self.want("T4_CAL_END"))
        self.assertLess(self.want("T4_LVL_START"), self.want("T4_LVL_END"))
        self.assertLess(self.want("T4_CAL_END"), self.want("T4_LVL_START"),
                        "CAL walk completes before the LEVEL walk begins")
        self.assertLess(self.want("T4_LVL_END"), self.want("T4_TRIM_TOG"),
                        "LEVEL walk settles before the trim toggle")
        self.assertLess(self.want("T4_TRIM_TOG"), self.want("T4_MENU_CLOSE"))
        self.assertGreater(self.want("B4_END_MS"), self.want("T4_STOP") + 3500,
                           "silent tail >= 3.5 s for the settle+silenGed writer")


# ---------------------------------------------------------------------------
# B2: SOAK MACHINE (unattended endurance automation) -- mirror + guards + lockstep
# ---------------------------------------------------------------------------
def _soak_consts():
    """Parse the compiled soak cadence OUT OF SOURCE (never frozen literals for
    BEHAVIOUR), then pin the ratified VALUES separately (cadence law: no tempo
    surface exists on this instrument -- the BURST-row rationale applies -- so
    the compiled integers ARE the ratification and must stay loud if edited)."""
    out = {}
    for name in ("SOAK_RUN_MS", "SOAK_COOL_MS", "SOAK_BAND_MS", "SOAK_GRACE_MS"):
        m = re.search(r"#define\s+%s\s+(\d+)u" % name, APPC)
        assert m, f"{name} define not found"
        out[name] = int(m.group(1))
    m = re.search(r"#define\s+WK_SEQ_MS\s+(\d+)u", APPC)
    assert m, "WK_SEQ_MS define not found"
    out["WK_SEQ_MS"] = int(m.group(1))
    return out


class SoakMachineMirror(unittest.TestCase):
    """PURE-PYTHON mirror of soak_tick's decision logic (house pattern: every
    firmware mechanism gets an exhaustive mirror beside its source guards).

    Mirrored laws: arm-edge latch (program % 3), phase machine RUN->COOL->RUN
    with EXACT compiled deadlines, cycle counting at each resume, cyclic rung
    walk LAD_RUNG[step % 6] on the WK_SEQ_MS dwell, NOISE band sweep step & 3
    on the SOAK_BAND_MS dwell with the zone snap, MIXED parity alternation by
    cycle, takeover priority (keys > engine-stop grace > deadline expiry), and
    the countdown formatter arithmetic (integer tenths, R marker, clamp)."""

    @classmethod
    def setUpClass(cls):
        cls.C = _soak_consts()

    def _simulate(self, prog, arm_ms, horizon_ms, keys_at=(), stop_after=None):
        """Run the phase machine forward; return (events, final_state).
        events: list of (t_ms, kind, payload) for arm/sub-step/RUN-end/COOL-end/resume/disarm."""
        C = self.C
        run, cool = C["SOAK_RUN_MS"], C["SOAK_COOL_MS"]
        lad_dwell, noise_dwell = C["WK_SEQ_MS"], C["SOAK_BAND_MS"]
        lad_rung = [99, 76, 61, 38, 22, 0]          # committed LAD_RUNG (guard below pins it)
        ev = []
        prog = prog % 3
        st = {"phase": "RUN", "step": 0, "cyc": 0, "prog": prog,
              "t_next": arm_ms + run,
              "t_sub": arm_ms + (noise_dwell if (prog == 1 or (prog == 2 and (0 & 1))) else lad_dwell),
              "disarmed": False}
        noise_seg = lambda cyc: (st["prog"] == 1) or (st["prog"] == 2 and (cyc & 1))
        dwell = lambda: noise_dwell if noise_seg(st["cyc"]) else lad_dwell
        ev.append((arm_ms, "arm", prog))
        ev.append((arm_ms, "apply", lad_rung[st["step"] % 6] if not noise_seg(st["cyc"]) else ("band", st["step"] & 3)))
        t = arm_ms
        keys_set = set(keys_at)
        while t < horizon_ms and not st["disarmed"]:
            t += 1
            if t in keys_set:
                st["disarmed"] = True
                ev.append((t, "disarm", "keys"))
                break
            if stop_after is not None and t >= stop_after and st["phase"] == "RUN":
                # engine stopped by owner: grace window, then disarm (mirror of the C order)
                if t - stop_after > C["SOAK_GRACE_MS"]:
                    st["disarmed"] = True
                    ev.append((t, "disarm", "engine-stop-grace"))
                    break
            if t >= st["t_next"]:
                if st["phase"] == "RUN":
                    ev.append((t, "mmute", None))
                    st["phase"] = "COOL"
                    st["t_next"] = t + cool
                else:
                    ev.append((t, "mresume", None))
                    st["cyc"] += 1
                    st["phase"] = "RUN"
                    st["step"] = 0
                    st["t_next"] = t + run
                    st["t_sub"] = t + dwell()
                    ev.append((t, "apply", lad_rung[0] if not noise_seg(st["cyc"]) else ("band", 0)))
            if st["phase"] == "RUN" and t >= st["t_sub"]:
                st["step"] += 1
                st["t_sub"] = t + dwell()
                payload = lad_rung[st["step"] % 6] if not noise_seg(st["cyc"]) else ("band", st["step"] & 3)
                ev.append((t, "apply", payload))
        return ev, st

    def test_ratified_cadence_values(self):
        # AUTHORIZED PIN (not drift): the compiled integers ARE the ratification.
        self.assertEqual(self.C, {"SOAK_RUN_MS": 20000, "SOAK_COOL_MS": 10000,
                                  "SOAK_BAND_MS": 2500, "SOAK_GRACE_MS": 400,
                                  "WK_SEQ_MS": 800},
                         "compiled soak cadence changed -- this mirror's deadlines and the "
                         "on-page disclosure ('RUN 20S - REST 10S') must be re-derived WITH it")

    def test_ladder_deadlines_exact(self):
        ev, st = self._simulate(0, 1000, 1000 + 3 * 30000 + 500)
        ends = [t for t, k, _ in ev if k == "mmute"]
        resumes = [t for t, k, _ in ev if k == "mresume"]
        self.assertEqual(ends, [21000, 51000, 81000], "RUN segments end at arm+20000+30000k EXACTLY")
        self.assertEqual(resumes, [31000, 61000, 91000], "COOL holds exactly 10000 ms")
        self.assertEqual(st["cyc"], 3, "cycle counter ticks once per resume")

    def test_ladder_rung_walk_cyclic(self):
        ev, _ = self._simulate(0, 0, 20000)
        rungs = [p for _, k, p in ev if k == "apply"]     # "arm" events carry the program, not a rung
        self.assertEqual(rungs[:8], [99, 76, 61, 38, 22, 0, 99, 76],
                         "cyclic drop-ladder walk LAD_RUNG[step % 6] (soak REPEATS its circuit "
                         "-- unlike the walker's one-shot hold-at-bottom; disclosed difference)")

    def test_noise_band_sweep_and_zone_snap(self):
        # horizon 17400: captures exactly the seven applications through the
        # 15000 ms edge (the loop body can fire AT t == horizon -- kept clear)
        ev, _ = self._simulate(1, 0, 17400)
        bands = [p[1] for _, k, p in ev if k == "apply" and isinstance(p, tuple)]
        self.assertEqual(bands, [0, 1, 2, 3, 0, 1, 2], "NOISE family sweeps flg_band = step & 3 "
                         "on the 2500 ms dwell (zone snap KN[2]=90 mirrors the C channel law)")

    def test_mixed_parity_alternation(self):
        ev, _ = self._simulate(2, 0, 3 * 30000 + 1000)
        # cycle 0 (even): ladder family; cycle 1 (odd): noise; cycle 2: ladder again
        first_applies = [p for _, k, p in ev if k == "apply"][:3]
        self.assertTrue(all(isinstance(x, int) for x in first_applies), "MIXED cycle 0 = LADDER family")
        res1 = [t for t, k, _ in ev if k == "mresume"][0]
        after = [p for t, k, p in ev if k == "apply" and t >= res1][:3]
        self.assertTrue(all(isinstance(x, tuple) for x in after), "MIXED cycle 1 = NOISE family (cyc & 1)")

    def test_takeover_priority_keys_beat_deadline(self):
        # keys held ONE ms before the RUN deadline still disarm FIRST (priority order
        # mirrored from the C: the keys check precedes the phase machine entirely)
        ev, st = self._simulate(0, 0, 25000, keys_at=(19999,))
        kinds = [k for _, k, _ in ev]
        self.assertNotIn("mmute", kinds, "no MMUTE posted -- the hand got there first")
        self.assertEqual(kinds[-1], "disarm")
        self.assertEqual(ev[-1][2], "keys")
        self.assertTrue(st["disarmed"])

    def test_grace_window_engine_stop(self):
        ev, _ = self._simulate(0, 0, 25000, stop_after=5000)
        d = [(t, p) for t, k, p in ev if k == "disarm"]
        self.assertEqual(d, [(5401, "engine-stop-grace")],
                         "owner engine-stop disarms only AFTER the 400 ms grace (trigger-latency "
                         "cover; verbatim walker precedent)")

    def test_countdown_formatter_mirror(self):
        # mirror of MFMT_SOAKLEFT's integer-tenths arithmetic + fmt_fx10 contract
        def fmt(left_ms, cool=False, armed=True):
            if not armed:
                return "IDLE"
            left_ms = max(left_ms, 0)                      # clamp: a late render never shows negative
            v = (left_ms // 1000) * 10 + (left_ms // 100) % 10
            s = f"{v // 10}.{v % 10}s"
            return ("R" + s) if cool else s
        self.assertEqual(fmt(20000), "20.0s")
        self.assertEqual(fmt(19950), "19.9s")
        self.assertEqual(fmt(10000, cool=True), "R10.0s")
        self.assertEqual(fmt(999), "0.9s")
        self.assertEqual(fmt(100), "0.1s")
        self.assertEqual(fmt(99), "0.0s")
        self.assertEqual(fmt(0), "0.0s")
        self.assertEqual(fmt(-5, cool=True), "R0.0s")
        self.assertEqual(fmt(12345, armed=False), "IDLE")
        # the C source must carry EXACTLY this arithmetic (drift between mirror and
        # firmware fails HERE, loudly)
        self.assertIn("(left_ms / 1000u) * 10u + (left_ms / 100u) % 10u", APPC)
        self.assertIn('if (soak_phase == SOAK_COOL) scat(buf, "R");', APPC)


class SoakPageGuards(unittest.TestCase):
    """SOURCE GUARDS: the page/rows/formatters/wiring/arbitration/watchdog-structure
    laws that silent drift would otherwise eat. False-green discipline: guards BIND
    presence AND shape (wanted-literals), never absence alone."""

    def test_rows_soak_literal(self):
        blk = APPC[APPC.index("static const st_row_t ROWS_SOAK[]"):APPC.index("static const st_row_t ROWS_CTA[]")]
        for lit in ('{"PROGRAM", MRK_SEAT, 2,', '{"ARM",     MRK_FLAG, 10,',
                    '{"LEFT",    MRK_READ, 255,', '{"CYCLES",  MRK_READ, 255,'):
            self.assertIn(lit, blk, f"ROWS_SOAK row drifted: {lit}")
        self.assertEqual(blk.count("MRK_ROW"), 0)

    def test_pages_entry_appended_after_volts(self):
        i_volts = APPC.index('{"VOLTS",')
        i_soak = APPC.index('{"SOAK",      ROWS_SOAK,')
        self.assertGreater(i_soak, i_volts, "SOAK page entry must sit AFTER VOLTS (append-only)")
        self.assertIn('"PAUSES PROTECT THE SUB"', APPC)

    def test_mailbox_chain_append_only(self):
        # B3 AUDIT (AUTHORIZED DRIFT): the chain tail GREW AGAIN -- aux 11 (flg_rew_arm)
        # appended AFTER aux 10; the guard binds the FULL current chain, never a stale
        # prefix. The aux 0..10 mappings are textually unchanged (append-only law).
        self.assertIn("row->aux == 10 ? flg_soak_arm", APPC,
                      "read chain: aux 10 mapping intact (flg_soak_arm)")
        i9 = APPC.index("row->aux == 9 ? flg_ph_arm")
        i10 = APPC.index("row->aux == 10 ? flg_soak_arm")
        i11 = APPC.index("row->aux == 11 ? flg_rew_arm")
        self.assertLess(i9, i10, "append-only ORDER: aux 9 precedes aux 10 in the chain")
        self.assertLess(i10, i11, "append-only ORDER: aux 10 precedes aux 11 (B3 tail)")
        # A9 AUDIT (AUTHORIZED DRIFT): the chain tail GREW AGAIN -- aux 12 (flg_xov_arm)
        # appended AFTER aux 11; aux 0..11 mappings textually unchanged (append-only law).
        i12 = APPC.index("row->aux == 12 ? flg_xov_arm")
        self.assertLess(i11, i12, "append-only ORDER: aux 11 precedes aux 12 (A9 tail)")
        self.assertIn("row->aux == 11 ? flg_rew_arm\n                   : row->aux == 12 ? flg_xov_arm : flg_ph_arm;", APPC,
                      "read chain: aux 12 appended as the LAST fallback (unlisted aux beyond 12 refuses)")
        self.assertIn("} else if (row->aux == 10) {", APPC,
                      "write branch appended (B2)")
        self.assertIn("} else if (row->aux == 11) {", APPC,
                      "write branch appended (B3)")
        self.assertIn("} else if (row->aux == 12) {", APPC,
                      "write branch appended (A9); unlisted aux beyond 12 REFUSES (stranger-controller law)")

    def test_formatters_bodies(self):
        self.assertIn('scat(buf, st_soak_prog == 0 ? "LADDER" : st_soak_prog == 1 ? "NOISE" : "MIXED");', APPC)
        self.assertIn('scat(buf, (flg_soak_arm & 1u) ? "ARMED" : "OFF");', APPC)
        self.assertIn('if (!(flg_soak_arm & 1u)) { scat(buf, "IDLE"); }', APPC)
        self.assertIn("case MFMT_SOAKCYC:", APPC)

    def test_note_disclosure_width_audit(self):
        self.assertIn('note = "RUN 20S - REST 10S";', APPC)
        self.assertLessEqual(len("RUN 20S - REST 10S"), 26, "note-strip width budget (FONT_S ~7.5 px/char, 240 px canvas)")
        self.assertLessEqual(len("PAUSES PROTECT THE SUB"), 26)

    def test_poll_gate_includes_soak_armed(self):
        # B3 AUDIT (AUTHORIZED DRIFT): the gate grew a second clause -- the REW page's
        # STATE/PROG rows key to engine publishes that do not dirty the UI themselves.
        self.assertIn("(ui_page == PG_SOAK && (flg_soak_arm & 1u)) ||", APPC,
                      "100 ms poll gate must cover the armed countdown row (deadlines do not dirty the UI)")
        self.assertIn("(ui_page == PG_REW && pub_rew_st != 0u)) &&", APPC,
                      "...and the REW state/progress rows while RUNNING or DONE (B3)")

    def test_watchdog_structure_no_blocking_in_machine(self):
        body = APPC[APPC.index("static void soak_tick(uint32_t keys)"):APPC.index("/* ---- STATE RECORDING")]
        for banned in ("while", "for (", "delay", "settings_", "lcd_", "cv_", "fm1_led", "area_"):
            self.assertNotIn(banned, body, f"soak_tick touches {banned!r} -- the machine is two integer "
                                           "comparisons per pass; anything blocking starves the 8 s watchdog")
        # allowed vocabulary sanity: the body may post events and yield walkers only
        self.assertIn("ev_post(EV_MMUTE)", body)
        self.assertIn("ev_post(EV_MRESUME)", body)
        self.assertIn("wk_disarm()", body)

    def test_single_call_site_and_unconditional_poll(self):
        self.assertEqual(APPC.count("soak_tick(keys)"), 1, "ONE main-loop call site (dispatcher law)")
        i_loop = APPC.index("for (;;) {\n        uint32_t keys")
        i_poll = APPC.rindex("platform_poll();", 0, APPC.index("soak_tick(keys)"))
        i_tick = APPC.index("soak_tick(keys)")
        self.assertGreater(i_poll, i_loop, "the watchdog feed sits INSIDE the main loop, every iteration,")
        self.assertLess(i_poll, i_tick, "BEFORE the machine runs -- soak state can never gate it")

    def test_arbitration_hooks_present(self):
        # hand beats machine, at EVERY owner channel (each hook carries its law-comment).
        # B3 AUDIT (AUTHORIZED DRIFT): the HOME literal GREW -- rew_release() joined the
        # global-stop yield (an explicit owner stop must never leave a measurement burst
        # alive); the hook census below counts the B3 yields at the walker-arm and
        # soak-arm sites plus the REW arm site's own yield of both machines.
        for lit in ("if (b & (1u << BTN_HOME)) { ev_post(EV_HOME); wk_disarm(); soak_disarm(); rew_release(); }",
                    "if (row->aux == 0 && (flg_soak_arm & 1u)) soak_disarm();",
                    "if (v && (flg_soak_arm & 1u) && soak_noise_seg()) soak_disarm();",
                    "if (k == 0 && (flg_soak_arm & 1u)) soak_disarm();",
                    "if (k == 2 && (flg_soak_arm & 1u)) soak_disarm();",
                    "if (rise27) soak_yield_if_armed();",
                    "if (flg_soak_arm & 1u) soak_disarm();  /* B2: a remote freq step"):
            self.assertIn(lit, APPC, f"arbitration hook missing/drifted: {lit}")
        # ARP/SEQ arming yields the soak FIRST (one automation master)
        self.assertGreater(APPC.count("soak_disarm()"), 6, "hook census grew -- recount the arbitration matrix")
        # B3: ONE SOURCE AT A TIME -- the REW arm site yields both machines, and both
        # machine-arm sites yield the REW stimulus (symmetric doctrine, guard-pinned)
        self.assertIn("if (v) { wk_disarm(); soak_disarm(); }", APPC,
                      "REW arm site yields walkers/soak (measurement stimulus is the only sound source)")
        self.assertEqual(APPC.count("rew_release();"), 3,
                         "rew_release CALL-site census: HOME (global stop) + wk_arm + soak-arm -- "
                         "every machine-arm and global-stop site yields the stimulus (the helper DEF "
                         "line carries no parens-call and is not counted)")

    def test_arm_exclusion_scan_extension(self):
        # part-1 structural law extended to the B2 statics: ARM state and ALL progress
        # counters stay OUT of the record structurally -- power loss comes back OFF.
        seg = APPC[APPC.index("typedef struct {", APPC.index("#define ST_PERSIST_EPOCH")):
                   APPC.index("static uint8_t  st_persist_state")]
        for banned in ("soak_arm", "soak_phase", "soak_step", "soak_cyc", "soak_t_next",
                       "soak_t_sub", "soak_run_ms", "soak_prev_arm"):
            self.assertNotIn(banned, seg, f"{banned} rode into st_persist_t -- ARM-EXCLUSION violated")
        pack = APPC[APPC.index("static void st_persist_pack"):APPC.index("static void st_persist_pack") + 2200]
        self.assertIn("r->soak_prog = (uint8_t)st_soak_prog;", pack,
                      "the PROGRAM PREFERENCE persists (setup choice); live progress never does")
        for banned in ("flg_soak_arm", "soak_phase", "soak_cyc"):
            self.assertNotIn(banned, pack, f"pack() wrote {banned} -- ARM-EXCLUSION violated")


class B2SoakLockstep(unittest.TestCase):
    """TIMELINE LOCKSTEP: z-b2_soak.txt <-> scripts/bwave_probes.py --suite b2
    (BOTH files read; edit together, always). Adopt-probes precedent."""

    @classmethod
    def setUpClass(cls):
        cls.script = (SCRIPTS / "z-b2_soak.txt").read_text(encoding="utf-8")
        cls.probe_src = (SCRIPTS / "bwave_probes.py").read_text(encoding="utf-8")
        cls.events = {}
        for line in cls.script.splitlines():
            if line.strip().startswith("#") or not line.strip():
                continue
            m = re.match(r"^(\d+)\s+(\w+)\s*(.*?)\s*(?:#.*)?$", line)
            if m:
                cls.events[int(m.group(1))] = (m.group(2), m.group(3).split())
        cls.consts = dict(re.findall(r"^(T2_\w+|B2_END_MS)\s*=\s*(\d+)", cls.probe_src, re.M))
        cls.consts = {k: int(v) for k, v in cls.consts.items()}

    def want(self, name):
        self.assertIn(name, self.consts, f"probe constant {name} missing")
        return self.consts[name]

    def test_constants_match_script_events(self):
        self.assertEqual(self.events[self.want("T2_TRIGGER")], ("btn", ["12"]))
        self.assertEqual(self.events[self.want("T2_MENU_OPEN")], ("btn", ["3"]))
        self.assertEqual(self.events[self.want("T2_WRAP_HOP")], ("enc", ["5", "-1"]))
        self.assertEqual(self.events[self.want("T2_ARM_TOG")], ("enc", ["3", "1"]))
        self.assertEqual(self.events[self.want("T2_MENU_CLOSE")], ("btn", ["3"]))
        self.assertEqual(self.events[self.want("T2_TAKEOVER")], ("enc", ["2", "1"]))
        self.assertEqual(self.events[self.want("T2_STOP")], ("btn", ["12"]))

    def test_cadence_cross_check(self):
        C = _soak_consts()
        self.assertEqual(self.want("T2_RUN_END_NOM"), self.want("T2_ARM_TOG") + C["SOAK_RUN_MS"],
                         "nominal RUN-end = arm edge + compiled SOAK_RUN_MS")
        self.assertEqual(self.want("T2_RESUME_NOM"), self.want("T2_RUN_END_NOM") + C["SOAK_COOL_MS"],
                         "nominal resume = RUN-end + compiled SOAK_COOL_MS (the probe locates both EMPIRICALLY)")

    def test_monotonic_and_bookkeeping(self):
        ts = sorted(self.events)
        self.assertEqual(ts, sorted(set(ts)))
        opens = sum(1 for t, (k, a) in self.events.items() if k == "btn" and a == ["3"])
        self.assertEqual(opens, 2, "menu toggles tracked: open + close (even bookkeeping)")
        shots = [t for t, (k, _) in self.events.items() if k == "shot"]
        self.assertEqual(len(shots), 7, "seven screen frames: A..G (B2 evidence ladder)")
        self.assertGreaterEqual(self.want("B2_END_MS") - self.want("T2_STOP"), 4500,
                                "silent tail >= 4.5 s for the settle+silenGed writer")
        # fold rule: the ARM toggle and the takeover are SINGLE detents (args are
        # [enc-id, detents...] -- the LAST entry is the detent count; no multi-step
        # walks exist in this story)
        self.assertEqual(self.events[self.want("T2_ARM_TOG")][1][-1], "1")
        self.assertEqual(self.events[self.want("T2_TAKEOVER")][1][-1], "1")

    def test_probe_suite_wired(self):
        # B3 AUDIT (AUTHORIZED DRIFT): the choices tuple GREW -- "b3" joined the suites.
        # A9 AUDIT (AUTHORIZED DRIFT): the tuple GREW AGAIN -- "x9" (crossover-sandbox
        # physics suite) appended AFTER b5; earlier entries keep names/meanings.
        self.assertIn('choices=("b1", "b2", "b3", "b4", "b5", "x9")', self.probe_src)
        self.assertIn("rc = probes_x9(p, x, spread, args.wav)", self.probe_src)
        self.assertIn("def probes_x9(", self.probe_src)
        self.assertIn("rc = probes_b2(p, x, spread)", self.probe_src)
        self.assertIn("def probes_b2(", self.probe_src)

    def test_b3_suite_wired(self):
        """B3 additions to the same wiring contract: the b3 dispatch, the probes_b3
        definition, the --ctl differential argument, and the L-leg witness call."""
        self.assertIn("rc = probes_b3(p, x, spread, args.ctl, args.wav)", self.probe_src)
        self.assertIn("def probes_b3(", self.probe_src)
        self.assertIn('--ctl", default=None', self.probe_src.replace("ap.add_argument(", ""))
        self.assertIn("L-leg-bitwise-identity", self.probe_src,
                      "the mission witness check must exist in the probe source")
        self.assertIn("np.array_equal(L, LC)", self.probe_src,
                      "the witness must be array_equal on DECODED channels, never assumed")


class B3RewLockstep(unittest.TestCase):
    """TIMELINE LOCKSTEP: z-b3_rew.txt + z-b3rw_ctrl.txt <-> scripts/bwave_probes.py
    --suite b3 (BOTH files read; edit together, always). The CONTROL script's structural
    diff vs the ARMED story is pinned event-by-event: identical audio stream minus the
    three ARM detents -- that is the premise of the bitwise-identity witness."""

    @classmethod
    def setUpClass(cls):
        cls.script = (SCRIPTS / "z-b3_rew.txt").read_text(encoding="utf-8")
        cls.ctrl = (SCRIPTS / "z-b3rw_ctrl.txt").read_text(encoding="utf-8")
        cls.probe_src = (SCRIPTS / "bwave_probes.py").read_text(encoding="utf-8")
        cls.events = {}
        for line in cls.script.splitlines():
            if line.strip().startswith("#") or not line.strip():
                continue
            m = re.match(r"^(\d+)\s+(\w+)\s*(.*?)\s*(?:#.*)?$", line)
            if m:
                cls.events[int(m.group(1))] = (m.group(2), m.group(3).split())
        cls.consts = dict(re.findall(r"^(T3_\w+|B3_END_MS)\s*=\s*(\d+)", cls.probe_src, re.M))
        cls.consts = {k: int(v) for k, v in cls.consts.items()}

    def want(self, name):
        self.assertIn(name, self.consts, f"probe constant {name} missing")
        return self.consts[name]

    def test_constants_match_script_events(self):
        self.assertEqual(self.events[self.want("T3_TRIGGER")], ("btn", ["12"]))
        self.assertEqual(self.events[self.want("T3_MENU_OPEN")], ("btn", ["3"]))
        self.assertEqual(self.events[self.want("T3_WRAP_HOP")], ("enc", ["5", "-1"]),
                         "ONE hop reaches REW: it IS the newest neighbour now")
        self.assertEqual(self.events[self.want("T3_ARM_TOG")], ("enc", ["3", "1"]))
        # B3 FINDING (probe-caught, script-fixed in the SAME ladder): FLAG rows are
        # CLAMP-INCREMENT (v = cur + delta, mx = 1) -- the way BACK to disarmed is a
        # NEGATIVE detent. An "+1" disarm would be a silent NO-OP at cur==mx.
        self.assertEqual(self.events[self.want("T3_DISARM")], ("enc", ["3", "-1"]),
                         "disarm is a NEGATIVE single detent (clamp-increment law)")
        self.assertEqual(self.events[self.want("T3_REARM")], ("enc", ["3", "1"]))
        self.assertEqual(self.events[self.want("T3_MENU_CLOSE")], ("btn", ["3"]))
        self.assertEqual(self.events[self.want("T3_STOP")], ("btn", ["12"]))

    def test_control_script_is_armed_story_minus_three_detents(self):
        """The witness premise, pinned: every AUDIO-bearing timestamp exists in BOTH
        scripts with the SAME kind/payload; the armed script's ONLY extra events are the
        three ARM detents (8400/13100/13600 enc 3 1). Anything else diverging would make
        array_equal(L_armed, L_ctrl) a vacuous comparison."""
        ctrl_events = {}
        for line in self.ctrl.splitlines():
            if line.strip().startswith("#") or not line.strip():
                continue
            m = re.match(r"^(\d+)\s+(\w+)\s*(.*?)\s*(?:#.*)?$", line)
            if m:
                ctrl_events[int(m.group(1))] = (m.group(2), m.group(3).split())
        arm_togs = {self.want("T3_ARM_TOG"), self.want("T3_DISARM"), self.want("T3_REARM")}
        extra = set(self.events) - set(ctrl_events)
        self.assertEqual(extra, arm_togs,
                         "the armed story's EXTRA events over the control are EXACTLY the "
                         "three ARM detents (no stray audio-bearing event may ride along)")
        missing = set(ctrl_events) - set(self.events)
        self.assertFalse(missing, f"control has events the armed story lacks: {sorted(missing)}")
        for t in sorted(set(ctrl_events) & set(self.events)):
            self.assertEqual(self.events[t], ctrl_events[t],
                             f"shared event @{t} ms differs between armed story and control")
        # the control must NEVER carry an ARM detent payload under any other stamp
        for t, (kind, args) in ctrl_events.items():
            if kind == "enc":
                self.assertNotIn(("3", "1"), (args[0], args[-1]) if len(args) >= 2 else (),
                                 f"control enc event @{t} looks like an adjust detent")

    def test_monotonic_and_bookkeeping(self):
        ts = sorted(self.events)
        self.assertEqual(ts, sorted(set(ts)))
        opens = sum(1 for t, (k, a) in self.events.items() if k == "btn" and a == ["3"])
        self.assertEqual(opens, 2, "menu toggles tracked: open + close (even bookkeeping)")
        shots = [t for t, (k, _) in self.events.items() if k == "shot"]
        self.assertEqual(len(shots), 7, "seven screen frames: A..G (B3 evidence ladder)")
        self.assertGreaterEqual(self.want("B3_END_MS") - self.want("T3_STOP"), 4000,
                                "silent tail >= 4 s for the settle+silenGed writer")
        # fold rule: the three ARM toggles are SINGLE detents; the direction pin is
        # part of the clamp-increment finding above (arm UP, disarm DOWN, re-arm UP)
        self.assertEqual(self.events[self.want("T3_ARM_TOG")][1][-1], "1",
                         "T3_ARM_TOG: single-detent discipline (UP)")
        self.assertEqual(self.events[self.want("T3_DISARM")][1][-1], "-1",
                         "T3_DISARM: single-detent discipline (DOWN -- clamp-increment law)")
        self.assertEqual(self.events[self.want("T3_REARM")][1][-1], "1",
                         "T3_REARM: single-detent discipline (UP)")
        # single-source-of-truth binding: the probe reads the schedule geometry from
        # the gen_tables SCALARS, never from frozen literals
        self.assertIn('SC["chirp_nseg"]', self.probe_src)
        self.assertIn('SC["chirp_dwell"]', self.probe_src)
        gt_src = (SCRIPTS / "gen_tables.py").read_text(encoding="utf-8")
        self.assertIn("chirp_total", gt_src, "gen_tables must emit the chirp scalars")


def cents_oob(band_idx, cents):
    """Helper: True when the ISO centre sits outside the ratified instrument band."""
    return cents[band_idx] < gt.FMIN_X10 or cents[band_idx] > gt.FMAX_X10


class A9XovLockstep(unittest.TestCase):
    """BOTH files read (b2/b3/b4 lockstep precedent): every TX9_*/X9_END_MS
    constant in bwave_probes.py must match the actual event in z-xov.txt, the
    CORNER walk must obey the FOLD RULE (spaced SINGLE detents), the ARM edge
    pair must be (+1 rising, -1 falling -- the FLAG clamp-increment law), menu
    toggles even, and the stop-to-end gap must leave the silent tail the writer
    needs. Edit together, always."""

    def _script_events(self):
        events = {}
        order = []
        for line in (SCRIPTS / "z-xov.txt").read_text(encoding="utf-8").splitlines():
            code = line.strip()
            if not code or code.startswith("#"):
                continue
            code = code.split("#", 1)[0].strip()
            if not code:
                continue
            toks = code.split()
            t = int(toks[0])
            kind = toks[1]
            payload = tuple(toks[2:])
            events[t] = (kind, payload)
            order.append((t, kind, payload))
        return events, order

    def setUp(self):
        self.probe_src = (SCRIPTS / "bwave_probes.py").read_text(encoding="utf-8")
        self.consts = dict(re.findall(r"^(TX9_\w+|X9_END_MS) = (\d+)", self.probe_src, re.M))
        self.events, self.order = self._script_events()

    def want(self, name):
        self.assertIn(name, self.consts, f"{name} missing from probe constants")
        return int(self.consts[name])

    def test_every_tx9_constant_pins_a_real_event(self):
        checks = {
            "TX9_TRIGGER": ("btn", ("12",)),
            "TX9_MENU_OPEN": ("btn", ("3",)),
            "TX9_HOP": ("enc", ("5", "-1")),          # ONE backward hop onto XOV(19)
            "TX9_FAM_TOG": ("enc", ("3", "1")),       # FAMILY cell +1 (LR12 -> LR24)
            "TX9_CNR_W1": ("enc", ("3", "1")),        # CORNER walk 40 -> 60
            "TX9_CNR_W2": ("enc", ("3", "1")),        # CORNER walk 60 -> 90
            "TX9_CNR_W3": ("enc", ("3", "1")),        # CORNER walk 90 -> 120
            "TX9_ARM_ON": ("enc", ("3", "1")),        # FLAG aux 12 rising edge (mx=1)
            "TX9_ARM_OFF": ("enc", ("3", "-1")),      # NEGATIVE detent (clamp-increment law)
            "TX9_MENU_CLOSE": ("btn", ("3",)),
            "TX9_STOP": ("btn", ("12",)),
            "X9_END_MS": ("end", ()),
        }
        for name, (kind, payload) in checks.items():
            t = self.want(name)
            self.assertIn(t, self.events, f"{name}={t} ms absent from z-xov.txt")
            self.assertEqual(self.events[t], (kind, payload),
                             f"{name}@{t}: probe pins {kind} {payload}, script carries "
                             f"{self.events[t]}")

    def test_timeline_monotone_and_complete(self):
        ts = [t for t, _, _ in self.order]
        self.assertEqual(ts, sorted(set(ts)), "event stamps strictly increasing, no dups")
        self.assertLess(self.want("TX9_TRIGGER"), self.want("TX9_MENU_OPEN"))
        self.assertLess(self.want("TX9_MENU_OPEN"), self.want("TX9_HOP"))
        self.assertLess(self.want("TX9_HOP"), self.want("TX9_FAM_TOG"))
        self.assertLess(self.want("TX9_ARM_OFF"), self.want("TX9_MENU_CLOSE"))
        self.assertLess(self.want("TX9_MENU_CLOSE"), self.want("TX9_STOP"))
        self.assertLess(self.want("TX9_STOP"), self.want("X9_END_MS"))

    def test_corner_walk_obes_fold_rule(self):
        w = (self.want("TX9_CNR_W1"), self.want("TX9_CNR_W2"), self.want("TX9_CNR_W3"))
        for a, b in zip(w, w[1:]):
            self.assertGreaterEqual(b - a, 250,
                                    f"corner walk spacing {b - a} ms below the 250 ms fold-rule floor")

    def test_menu_toggles_even_and_arm_edge_polarity(self):
        toggles = sum(1 for _, k, pl in self.order if k == "btn" and pl == ("3",))
        self.assertEqual(toggles % 2, 0, "menu toggles tracked: open + close (even bookkeeping)")
        arm_on, arm_off = self.want("TX9_ARM_ON"), self.want("TX9_ARM_OFF")
        self.assertEqual(self.events[arm_on][1], ("3", "1"), "ARM rising edge is +1")
        self.assertEqual(self.events[arm_off][1], ("3", "-1"),
                         "ARM falling edge is -1 (FLAG rows CLAMP-INCREMENT: mx=1 comes back DOWN)")

    def test_silent_tail_budget(self):
        gap = self.want("X9_END_MS") - self.want("TX9_STOP")
        self.assertGreaterEqual(gap, 1500,
                                f"stop->end gap {gap} ms must feed the settle+silenGed writer")

    def test_probe_source_carries_the_x9_gates(self):
        for needle in ("armed-split-vs-committed-tables", "hp-deep-rejection-subcorner",
                       "disarmed-twin-exact", "unarmed-twin-exact", "boot-silence-exact",
                       "estimator-selftest-60Hz", "stop-exact-zero-tail"):
            self.assertIn('P.check("' + needle + '"', self.probe_src,
                          f"x9 gate {needle} present in the probe source")


class XovMirrorGuards(unittest.TestCase):
    """The hand-written mirrors in app.c must agree with gen_tables (single truth):
    section counts per family. Drift here silently desynchronises engine from
    tables -- caught HERE first. (Corner grid + Q30 coefficients are EMITTED from
    gen_tables into app.c between the GENERATED TABLES markers, so they cannot
    drift by construction; --check enforces byte-equality.)"""

    def test_nseg_mirror_matches_gen_tables(self):
        m = re.search(r"XOV_NSEG_MIRROR\[3\] = \{([^}]*)\}", APPC)
        self.assertIsNotNone(m, "XOV_NSEG_MIRROR literal found in app.c")
        c_vals = [int(v.strip()) for v in m.group(1).split(",")]
        gt_vals = [gt.XOV_NSEG_PER_FAM[name] for name in gt.XOV_FAM]
        self.assertEqual(c_vals, gt_vals,
                         "engine section-count mirror == gen_tables per-family sections")

    def test_family_order_frozen(self):
        self.assertEqual(list(gt.XOV_FAM), ["LR12", "LR24", "BW12"],
                         "family order frozen (append-only: never reorder)")

    def test_emitted_corner_table_covers_the_grid(self):
        blk = APPC[APPC.index("XOV_CNR_X10"):APPC.index("XOV_CNR_X10") + 400]
        for cnr in gt.XOV_CORNERS_X10:
            self.assertIn(str(cnr), blk, f"corner {cnr} (x10) in the emitted CNR table region")


class ProbeTerminalReturns(unittest.TestCase):
    """AUDIT GUARD (found the hard way at A9 wave-end): probes_b2 fell off its
    end without `return P.done()` -- rc stayed None, sys.exit(None) exited 0 even
    with FAILING checks, and the ALL-CHECKS summary never printed. The silent-
    failure class is now structurally impossible: EVERY probes_* suite function
    in bwave_probes.py must terminate in `return P.done()` (AST-proved, not grep
    hoped), and main() must exit with that rc."""

    def setUp(self):
        self.src = (SCRIPTS / "bwave_probes.py").read_text(encoding="utf-8")
        self.tree = self._parse(self.src)

    @staticmethod
    def _parse(src):
        import ast
        return ast.parse(src)

    def _funcs(self):
        import ast
        return [n for n in ast.walk(self.tree)
                if isinstance(n, ast.FunctionDef) and n.name.startswith("probes_")]

    def test_every_probe_suite_terminates_in_done(self):
        import ast
        funcs = self._funcs()
        self.assertGreaterEqual(len(funcs), 6,
                                "all six suites (b1..b5 + x9) present as functions")
        for fn in funcs:
            body = fn.body
            # skip nested defs/helpers: only top-level statements of THIS function
            last = None
            for stmt in body:
                if isinstance(stmt, (ast.FunctionDef, ast.ClassDef)):
                    continue
                last = stmt
            self.assertIsNotNone(last, f"{fn.name} has no terminus")
            ok = (isinstance(last, ast.Return) and isinstance(last.value, ast.Call)
                  and isinstance(last.value.func, ast.Attribute)
                  and last.value.func.attr == "done")
            self.assertTrue(ok,
                            f"{fn.name} does NOT terminate in `return P.done()` -- "
                            "a fall-off-end makes sys.exit(rc=None) exit 0 even with "
                            "failing checks (the silent-failure class)")

    def test_main_exits_with_probe_rc(self):
        self.assertIn("sys.exit(rc)", self.src,
                      "main() must propagate the suite rc to the exit code")


if __name__ == "__main__":
    unittest.main()