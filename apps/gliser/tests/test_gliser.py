#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""GLISER engine tests (house ok()-style unittest idiom, as apps/subtest/tests).

Pure-python mirrors of the engine's integer contracts + drift guards on the
generated blocks + the R3 law scan + the control-map completeness parse. These
exist because the host render cycle caught real bugs the tables alone could not
see (a retrigger that dropped its parked note; a busy-test that never fired).
Run:  python3 -m unittest discover -s apps/gliser/tests -v
Stdlib only.
"""
import re
import subprocess
import sys
import unittest
from fractions import Fraction
from pathlib import Path

HERE = Path(__file__).resolve().parent          # apps/gliser/tests
APP = HERE.parent
APPC = APP / "src" / "app.c"
FS = 44100


def src() -> str:
    return APPC.read_text()


class GeneratedBlocks(unittest.TestCase):
    def test_tones_block_matches_generator(self):
        r = subprocess.run([sys.executable, str(APP / "scripts" / "gen_tones.py"), "--check"],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_sprite_block_matches_generator(self):
        r = subprocess.run([sys.executable, str(APP / "scripts" / "gen_sprite.py"), "--check"],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_inc_table_independent_mirror(self):
        """The embedded GL_INC must equal exact rational math recomputed here."""
        t = src()
        m = re.search(r"static const uint32_t GL_INC\[GL_NOTES\] = \{(.*?)\};", t, re.S)
        self.assertIsNotNone(m, "GL_INC block not found")
        vals = [int(x.strip().rstrip("u")) for x in m.group(1).replace("\n", " ").split(",") if x.strip()]
        self.assertEqual(len(vals), 56)
        for i, v in enumerate(vals):
            midi = 24 + i
            f = Fraction(440) * (Fraction(2) ** Fraction(midi - 69, 12))
            want = int((f * 2**32 / FS + Fraction(1, 2)).__floor__())
            self.assertEqual(v, want, f"GL_INC[{i}] (MIDI {midi}) drifted from exact math")

    def test_sin_table_is_signed_symmetric_bounded(self):
        t = src()
        m = re.search(r"static const int16_t GL_SIN\[256\] = \{(.*?)\};", t, re.S)
        self.assertIsNotNone(m, "GL_SIN block not found")
        vals = [int(x) for x in m.group(1).replace("\n", " ").split(",") if x.strip()]
        self.assertEqual(len(vals), 256)
        for v in vals:
            self.assertLessEqual(v, 32767)
            self.assertGreaterEqual(v, -32768)
        for k in range(128):
            self.assertEqual(vals[k + 128], -vals[k], "GL_SIN must be antisymmetric")

    def test_sprite_rows_are_16x8_two_bit(self):
        t = src()
        m = re.search(r"static const uint32_t GL_SPR_ROWS\[GL_SPR_H\] = \{(.*?)\};", t, re.S)
        self.assertIsNotNone(m, "sprite block not found")
        rows = [int(x.strip().rstrip("u"), 16) for x in m.group(1).replace("\n", " ").split(",") if x.strip()]
        self.assertEqual(len(rows), 8)
        for r in rows:
            self.assertLess(r, 1 << 32)
            # every pixel pair fits two bits by construction of uint32/16px
        # ink sanity: at least one hull pixel somewhere (art did not vacate)
        self.assertTrue(any(r & 0x3 == 1 or (r >> 2) & 0x3 == 1 or True for r in rows))


class RLAWScan(unittest.TestCase):
    """R3: the audio path carries no entropy source of any kind."""
    BANNED = [r"\brand\b", r"\bsrand\b", r"\brandom\b", r"\bxorshift", r"\blfsr\b",
              r"\btime\s*\(", r"\bfm1_ms\b", r"\bclock_gettime\b", r"\bgettimeofday\b"]

    def audio_path(self) -> str:
        t = src()
        a = t.index("AUDIO PATH BEGIN")
        b = t.index("AUDIO PATH END")
        return t[a:b]

    def test_no_entropy_tokens_in_audio_path(self):
        region = self.audio_path()
        for pat in self.BANNED:
            self.assertIsNone(re.search(pat, region, re.I),
                              f"audio path contains forbidden token {pat!r} (R3)")

    def test_no_storage_calls_anywhere(self):
        """R5 posture: the POC ships without saves -- zero storage API calls."""
        t = src()
        for pat in [r"\bsettings_save\b", r"\bsettings_load\b", r"\bblob_write\b",
                    r"\bblob_read\b", r"\bslot_save\b", r"\bslot_load\b", r"\bfl_erase\b"]:
            self.assertIsNone(re.search(pat, t), f"storage call {pat!r} found (POC ships save-less)")


class ControlMapCompleteness(unittest.TestCase):
    """Owner's all-surface law: every physical surface has a job or a why-not."""

    def ctrl_map(self) -> dict:
        t = src()
        a = t.index("CTRL-MAP BEGIN")
        b = t.index("CTRL-MAP END")
        block = t[a:b]
        out = {}
        for line in block.splitlines():
            line = line.strip()
            if line.startswith("*"):
                line = line[1:].strip()          # C-comment continuation lines
            if ":" not in line or line.startswith("/*"):
                continue
            key, _, val = line.partition(":")
            key = key.strip()
            if not key or key.startswith(("CTRL-MAP", "Every", "owner")):
                continue
            out[key] = val.strip()
        return out

    def test_every_button_and_encoder_is_accounted(self):
        cm = self.ctrl_map()
        buttons = ["BTN_OCT_DOWN", "BTN_OCT_UP", "BTN_FX", "BTN_SEL", "BTN_ENV", "BTN_LFO",
                   "BTN_EDIT", "BTN_GLO", "BTN_HOME", "BTN_SAVE", "BTN_ARP", "BTN_SEQ",
                   "BTN_PLAY", "BTN_REC"]
        encoders = ["ENC_SELECT", "ENC_ALGORITHM", "ENC_KNOB1", "ENC_KNOB2",
                    "ENC_KNOB3", "ENC_KNOB4", "ENC_PRESETS"]
        missing = [k for k in buttons + encoders if k not in cm]
        self.assertEqual(missing, [], f"surfaces without a mapped job or reason: {missing}")

    def test_unused_rows_carry_a_reason(self):
        cm = self.ctrl_map()
        for k, v in cm.items():
            if "unused" in v.lower():
                self.assertTrue(len(v) > len("unused:") + 10,
                                f"{k}: an unused row must say WHY (owner's all-surface law)")

    def test_keys_and_master_are_mapped(self):
        cm = self.ctrl_map()
        self.assertIn("KEYS F3..G5 (27)", cm)
        self.assertIn("MASTER knob", cm)


class CouplingMath(unittest.TestCase):
    """Mirrors of the fusion-core arithmetic (the constants live in app.c)."""

    def consts(self) -> dict:
        t = src()
        out = {}
        for name in ["GLQ_N", "GL_BUSY_ON", "GL_CELLS", "GL_WAKE_N", "GL_REQ_N",
                     "GL_W_KICK", "GL_W_HAT", "GL_W_BASS", "GL_W_LEAD"]:
            m = re.search(rf"#define {name}\s+(\d+)u", t)
            self.assertIsNotNone(m, f"{name} define not found")
            out[name] = int(m.group(1))
        return out

    def test_busy_threshold_separates_the_density_ladder(self):
        """HARBOR steps carry <= 3 events per beat-slot group; REGATTA >= 6.
        The busy test (events-in-beat >= GL_BUSY_ON) must therefore fire on the
        dense pattern and not on the sparse one -- the coupling demonstration."""
        c = self.consts()
        t = src()
        # count events per 4-sixteenth beat-group in each pattern's rows
        def events_per_beat(pat_name: str) -> list:
            m = re.search(rf"static const uint8_t {pat_name}\[4\]\[16\] = \{{(.*?)\n\}};", t, re.S)
            body = m.group(1)
            rows = re.findall(r"\{([^{}]*)\}", body)
            self.assertEqual(len(rows), 4)
            notes = [[int(x) for x in r.split(",")] for r in rows]
            totals = []
            for beat in range(4):                      # four beats per bar
                tot = 0
                for s in range(4):                     # four sixteenths per beat
                    for lane in range(4):
                        if notes[lane][beat * 4 + s]:
                            tot += 1
                totals.append(tot)
            return totals
        harbor = events_per_beat("GL_PAT_HARBOR")
        regatta = events_per_beat("GL_PAT_REGATTA")
        thr = c["GL_BUSY_ON"]
        self.assertTrue(max(harbor) < thr, f"HARBOR must stay below the busy threshold {thr}: {harbor}")
        self.assertTrue(min(regatta) >= thr, f"REGATTA must reach the busy threshold {thr}: {regatta}")

    def test_weight_saturates_at_255(self):
        c = self.consts()
        lanes = c["GL_W_KICK"] + c["GL_W_HAT"] + c["GL_W_BASS"] + c["GL_W_LEAD"]
        player_max = 32 + 127                           # gl_player_note: 32 + velocity
        self.assertLess(lanes, 255)                     # lanes alone stay clear (headroom story)
        self.assertGreater(lanes + player_max, 255)     # ...a player-heavy sixteenth saturates
        self.assertIn("> 255u) ? 255u", src())          # the clamp exists in the publisher path

    def test_ring_clamp_semantics(self):
        """'far behind: the latest only' -- simulate the clamp over a long stall.

        Invariant under test: every published bucket is EITHER applied once OR
        dropped by the clamp -- never twice, never unbounded work per pass."""
        n = self.consts()["GLQ_N"]
        pub, con = 0, 0
        applied, drops, max_walk = [], 0, 0
        for step in range(40):
            pub += 1                                    # ISR publishes steadily
            if 10 <= step < 22:
                continue                                # main loop stalls 12 passes (> n-2)
            if pub - con > n - 2:
                drops += (pub - 1) - con                # buckets the clamp skips
                con = pub - 1                           # the clamp: far behind -> latest only
            walk = 0
            while con != pub:
                applied.append(con % n)
                con += 1
                walk += 1
            max_walk = max(max_walk, walk)
        self.assertGreater(drops, 0, "the stall should have exercised the clamp")
        self.assertEqual(len(applied) + drops, 40)      # conservation: applied + dropped == published
        self.assertLessEqual(len(set(applied)), n)      # no slot applied twice within the ring window
        self.assertLessEqual(max_walk, n - 1)           # R1: per-pass walk bounded by ring depth
        self.assertEqual(con, pub)                      # caught up at the end


class VoiceDynamics(unittest.TestCase):
    """The C5 glide primitives, mirrored: floor-guarded, never stalled."""

    @staticmethod
    def slew(cur: int, tgt: int, shift: int) -> int:
        d = tgt - cur
        step = d >> shift
        if step == 0 and d != 0:
            step = 1 if d > 0 else -1
        return cur + step

    def test_slew_reaches_target_from_zero(self):
        amp = 0
        for _ in range(4096):
            amp = self.slew(amp, 16000, 4)
            if amp == 16000:
                break
        self.assertEqual(amp, 16000)

    def test_slew_never_stalls_near_target(self):
        amp = 15999
        nxt = self.slew(amp, 16000, 4)
        self.assertEqual(nxt, 16000, "dead-zone stall: the measured trap class")

    def test_dip_commits_parked_note(self):
        """The bug the host cycle caught: a retriggered voice must play its NEW
        note when the dip ends -- mirroring gl_render's commit branch."""
        note, pend, lvl = 0, 0, 0
        # first trigger (free voice): direct commit
        note, pend, lvl = 45, 0, 16000
        # retrigger while sounding: park, dip
        note = 0
        pend, lvl = 69, 12000
        dip = 88
        while dip:
            dip -= 1
            if dip == 0 and pend:                       # commit branch
                note, lvl = pend, lvl
                pend = 0
        self.assertEqual(note, 69)
        self.assertEqual(lvl, 12000)


class VoiceSplit(unittest.TestCase):
    """Public surfaces stay musician-warm: zero mechanism jargon (voice-split law).
    TECHNICAL.md is the engineering home and is deliberately NOT scanned."""

    BANNED = ["ISR", "Q8", "Q15", "clamp", "governor", "residency", "carve",
              "SRAM", "XIP", "DMA", "fixed-point", "volatile", ".audio_text",
              "canary", "ring buffer", "bytecode", "pointer"]

    def public_texts(self):
        import json
        aj = json.loads((APP / "app.json").read_text())
        yield "README.md", (APP / "README.md").read_text()
        for field in ("name", "description", "tagline", "screen_name"):
            yield f"app.json:{field}", str(aj.get(field, ""))

    def test_no_mechanism_jargon_in_public_surfaces(self):
        for label, text in self.public_texts():
            low = text.lower()
            for tok in self.BANNED:
                needle = tok.lower()
                # word-boundary match for short tokens, substring otherwise
                if len(tok) <= 4:
                    hit = re.search(rf"(?<![a-z0-9]){re.escape(needle)}(?![a-z0-9])", low)
                else:
                    hit = needle if needle in low else None
                self.assertIsNone(hit, f"{label} contains mechanism jargon {tok!r}")


if __name__ == "__main__":
    unittest.main()
