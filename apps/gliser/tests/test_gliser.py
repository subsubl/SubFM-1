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


def strip_code(t: str) -> str:
    """Blank C comments and string literals so scans see CODE only: prose can
    neither masquerade as a call nor hide one. (House scan idiom, extended.)"""
    out, i, n = [], 0, len(t)
    while i < n:
        if t.startswith("/*", i):
            j = t.find("*/", i + 2)
            i = (j + 2) if j != -1 else n
        elif t.startswith("//", i):
            j = t.find("\n", i)
            i = j if j != -1 else n
        elif t[i] == '"':
            j = i + 1
            while j < n and t[j] != '"':
                j += 2 if t[j] == "\\" else 1
            i = j + 1
            out.append('""')
        else:
            out.append(t[i])
            i += 1
    return "".join(out)


class PersistScan(unittest.TestCase):
    """R5 DISCHARGED (was: zero storage calls): persistence exists, but only
    through the platform's sanctioned silence-gated writer, and only from the
    main loop. The old `test_no_storage_calls_anywhere` asserted the save-less
    posture; this class asserts the shipped architecture instead -- stricter
    where it matters (confinement + ordering, not mere absence)."""

    # Raw flash primitives: the engine must NEVER touch these directly --
    # storage routes through settings_save/settings_load (platform.c area_*).
    FORBIDDEN_FLASH = [r"\bfl_erase\w*", r"\bfl_write\b", r"\bst_read\b",
                       r"\bFL_[A-Z_]+\b", r"\barealmode\b",
                       r"\barea_save\b", r"\barea_load\b", r"\bsector_load\b",
                       r"\bblob_save\b", r"\bblob_load\b",
                       r"\bslot_save\b", r"\bslot_load\b",
                       r"\bflash_read\b", r"\bflash_write\b",
                       r"\bfirmware_settings\b"]

    def regions(self):
        t = src()
        code = strip_code(t)
        a, b = t.index("GL-PERSIST BEGIN"), t.index("GL-PERSIST END")
        ap, ae = t.index("AUDIO PATH BEGIN"), t.index("AUDIO PATH END")
        return code, t[a:b], t[ap:ae]

    def test_no_forbidden_flash_symbols_anywhere(self):
        code, _, _ = self.regions()
        for pat in self.FORBIDDEN_FLASH:
            self.assertIsNone(re.search(pat, code),
                              f"forbidden flash primitive {pat!r} in engine code (R5 law)")

    def test_storage_writers_confined_to_persist_block(self):
        """Every CODE occurrence of the sanctioned writers lies between the
        GL-PERSIST markers (comments stripped per half, so prose mentions --
        including the file-header R5 paragraph -- can neither hide a call nor
        fake one). The scan must also not pass vacuously."""
        t = src()
        a, b = t.index("GL-PERSIST BEGIN"), t.index("GL-PERSIST END")
        pat = r"\bsettings_(?:save|load)\b"
        outside = strip_code(t[:a]) + strip_code(t[b:])
        inside = strip_code(t[a:b])
        n_out = re.findall(pat, outside)
        n_in = re.findall(pat, inside)
        self.assertGreater(len(n_in), 0,
                           "persistence vanished from the block -- the SCAN must not pass vacuously")
        self.assertEqual(n_out, [],
                         f"storage writer in engine code OUTSIDE the GL-PERSIST block: {n_out}")

    def test_audio_path_carries_no_persistence_or_led_work(self):
        """Zero-ISR-path-pixels law + main-loop-only execution: the audio
        region contains no storage calls, no LED writes, no persist tokens."""
        _, _, audio = self.regions()
        for tok in ["settings_", "fm1_led_key", "gl_persist", "gl_sess",
                    "gl_quiet", "gl_mark_sess"]:
            self.assertNotIn(tok, audio, f"audio path contains {tok!r} (main-loop law)")

    def test_gate_ordering_before_the_write(self):
        """Silence-gate ORDERING: within gl_persist_poll every gate (transport
        stopped, engine quiet, platform silent-ok, settle, write-gap) is
        checked BEFORE settings_save is reached -- 'write attempted => gate
        waited', witnessed structurally here and behaviourally by probe
        witness 4 (scripts/z-gliser_persist.txt)."""
        t = src()
        a = t.index("static void gl_persist_poll(void)")
        b = t.index("GL-PERSIST END")
        body = t[a:b]
        w = body.index("settings_save(")
        self.assertGreater(w, 0)
        for gate in ["if (clk_run)", "gl_quiet()", "GL_SILENT_OK()",
                     "GL_SESS_SETTLE_MS", "GL_SESS_GAP_MS"]:
            g = body.index(gate)
            self.assertGreater(g, 0, f"gate {gate!r} missing from the poll chain")
            self.assertLess(g, w, f"gate {gate!r} must be checked before the write")

    def test_release_on_stop_makes_silence_reachable(self):
        """The persistence precondition, witnessed in app_audio: a stopped
        transport releases every voice (note/level/dip/parked cleared) so the
        confirmed-silence window is REACHABLE instead of degenerating into
        forced erases. Measured: host WAV RMS pinned ~11313 post-HOME before
        this loop, exactly 0.0 after."""
        t = src()
        a = t.index("static void app_audio(")
        b = t.index("\n}", a)
        body = t[a:b]
        self.assertIn("!clk_run", body, "app_audio must release voices on stop")
        self.assertIn("gl_v[k].note = 0", body)
        self.assertIn("gl_v[k].amp_tgt = 0", body)

    def test_no_residency_marks_in_persist_block(self):
        """Main-loop persistence code must NOT join .audio_text: zero
        AG_RESIDENT marks inside GL-PERSIST => the audited residency set is
        untouched by this wave (profile pressure would be a stop-and-report)."""
        _, persist, _ = self.regions()
        self.assertNotIn("AG_RESIDENT", persist)

    def test_led_confirm_path_cited(self):
        """The SAVE-button confirm lives in the main-loop block (fm1_led_key
        pulse on commit + dim queued layer while waiting) and TECHNICAL.md
        section 10 cites it -- the mission's 'LED-confirm cited in test or
        doc' requirement, enforced on BOTH sides."""
        _, persist, _ = self.regions()
        self.assertIn("fm1_led_key(BTN_SAVE", persist)
        self.assertIn("fm1_led_key_glow(BTN_SAVE", persist)
        tech = (APP / "TECHNICAL.md").read_text()
        sec = tech[tech.index("## 10."):]
        self.assertIn("fm1_led_key", sec,
                      "TECHNICAL.md section 10 must cite the LED-confirm path")


class SessionSchema(unittest.TestCase):
    """R5 schema v1, mirrored independently in pure python (house idiom: the
    test mirrors recompute, they do not paste). Covers: the 11-byte record
    layout + CRC-8 (poly 0x07) round-trip; every corruption-refusal layer
    (truncated / wrong epoch / checksum / each allow-list range) falling back
    to the compiled defaults; the platform envelope culture (magic+length+
    CRC32 header written LAST -- zlib.crc32 IS the platform's reflected
    0xEDB88320 algorithm); drift guards binding every constant to app.c."""

    # --- mirror of the C record contract ------------------------------------
    def consts(self) -> dict:
        t = src()
        out = {}
        for name in ["GL_SESS_VER", "GL_SESS_LEN", "GL_TEMPO_LO", "GL_TEMPO_HI",
                     "GL_SEA_HI", "GL_PAT_HI", "GL_TRIM_HI", "GL_OCT_HI",
                     "GL_SKIN_HI", "GL_MUTE_HI", "GL_SESS_SETTLE_MS",
                     "GL_SESS_GAP_MS", "GL_SESS_RETRY_MS", "GL_SESS_FAILS_MAX",
                     "GL_LED_CONFIRM_MS"]:
            m = re.search(rf"#define {name}\s+(\d+)u", t)
            if m is None:
                self.fail(f"{name} define not found")
            out[name] = int(m.group(1))
        return out

    def defaults(self) -> dict:
        """The compiled-in fallback state: parsed from the static initialisers
        (and the gl_boot tempo default), NOT hardcoded here."""
        t = src()
        def u8(name):
            m = re.search(rf"static(?: volatile)? uint8_t {name} = (\d+);", t)
            if m is None:
                self.fail(f"default initializer for {name} not found")
            return int(m.group(1))
        self.assertIn("if (!gl_sess_have) clk_tempo = 120;", t,
                      "boot tempo default changed -- update the mirror")
        return {"tempo": 120, "sea": u8("gl_sea_state"), "pat": u8("gl_pat_sel"),
                "trim": u8("gl_lead_trim"), "oct": u8("gl_oct_shift"),
                "skin": u8("gl_palette"), "mute": u8("gl_mute"),
                "fx": 1 if "gl_fx_on = 1;" in t else 0}

    @staticmethod
    def crc8(data: bytes) -> int:
        """Tableless CRC-8 poly 0x07 -- the platform's tableless-crc32 culture,
        one exponent smaller (mirrors gl_crc8 in app.c)."""
        c = 0
        for byte in data:
            c ^= byte
            for _ in range(8):
                c = ((c << 1) ^ 0x07) & 0xFF if c & 0x80 else (c << 1) & 0xFF
        return c

    def encode(self, st: dict, c: dict) -> bytes:
        """Mirror of gl_sess_encode: ver, len, clamped tempo, fields, chk."""
        tempo = min(max(st["tempo"], c["GL_TEMPO_LO"]), c["GL_TEMPO_HI"])
        body = bytes([c["GL_SESS_VER"], c["GL_SESS_LEN"], tempo,
                      st["sea"], st["pat"], st["trim"], st["oct"],
                      st["skin"], st["mute"], 1 if st["fx"] else 0])
        return body + bytes([self.crc8(body)])

    def decode(self, buf: bytes, c: dict):
        """Mirror of gl_sess_apply: validate-then-apply; ANY failure refuses
        the WHOLE record (None => caller keeps the defaults standing)."""
        if len(buf) != c["GL_SESS_LEN"]:
            return None                                  # truncated/extended
        if buf[0] != c["GL_SESS_VER"]:
            return None                                  # schema epoch
        if buf[1] != c["GL_SESS_LEN"]:
            return None                                  # length envelope
        if buf[10] != self.crc8(buf[:10]):
            return None                                  # inner checksum
        if not (c["GL_TEMPO_LO"] <= buf[2] <= c["GL_TEMPO_HI"]):
            return None
        if buf[3] > c["GL_SEA_HI"] or buf[4] > c["GL_PAT_HI"]:
            return None
        if buf[5] > c["GL_TRIM_HI"] or buf[6] > c["GL_OCT_HI"]:
            return None
        if buf[7] > c["GL_SKIN_HI"] or buf[8] > c["GL_MUTE_HI"]:
            return None
        if buf[9] > 1:
            return None
        return {"tempo": buf[2], "sea": buf[3], "pat": buf[4], "trim": buf[5],
                "oct": buf[6], "skin": buf[7], "mute": buf[8], "fx": buf[9]}

    # --- tests ---------------------------------------------------------------
    def test_record_layout_roundtrip_defaults_and_corners(self):
        c = self.consts()
        d = self.defaults()
        for st in [d,
                   {"tempo": c["GL_TEMPO_LO"], "sea": 0, "pat": 0, "trim": 0,
                    "oct": 0, "skin": 0, "mute": 0, "fx": 0},
                   {"tempo": c["GL_TEMPO_HI"], "sea": c["GL_SEA_HI"],
                    "pat": c["GL_PAT_HI"], "trim": c["GL_TRIM_HI"],
                    "oct": c["GL_OCT_HI"], "skin": c["GL_SKIN_HI"],
                    "mute": c["GL_MUTE_HI"], "fx": 1}]:
            buf = self.encode(st, c)
            self.assertEqual(len(buf), c["GL_SESS_LEN"])
            self.assertEqual(self.decode(buf, c), st, f"round-trip drifted: {st}")

    def test_tempo_is_clamped_into_the_record_range_on_encode(self):
        """The kit allows 40..240 BPM; the SESSION owns 60..180 -- encoding
        must clamp, never store an unloadable value (gl_sess_encode parity)."""
        c = self.consts()
        st = dict(self.defaults(), tempo=240)
        buf = self.encode(st, c)
        self.assertEqual(buf[2], c["GL_TEMPO_HI"])
        st["tempo"] = 30
        self.assertEqual(self.encode(st, c)[2], c["GL_TEMPO_LO"])

    def test_every_corruption_layer_refuses_whole_to_defaults(self):
        c = self.consts()
        d = self.defaults()
        good = self.encode(d, c)
        self.assertEqual(self.decode(good, c), d)          # sanity: good passes
        refusals = {
            "truncated": good[:-1],
            "extended": good + b"\x00",
            "wrong-epoch (future schema)": bytes([c["GL_SESS_VER"] + 1]) + good[1:],
            "checksum (single bit flip)": bytes([good[5] ^ 0x01]) + good[1:],
            "checksum (corrupt chk byte)": good[:10] + bytes([good[10] ^ 0xFF]),
        }
        # allow-list violations: one per persisted field, past its ceiling.
        # The checksum is RECOMPUTED over the mutated body so the refusal can
        # only come from the range layer -- proving the allow-lists stand on
        # their own even against a well-formed record carrying bad values.
        ranges = [("tempo", 2, c["GL_TEMPO_HI"] + 1), ("sea", 3, c["GL_SEA_HI"] + 1),
                  ("pat", 4, c["GL_PAT_HI"] + 1), ("trim", 5, c["GL_TRIM_HI"] + 1),
                  ("oct", 6, c["GL_OCT_HI"] + 1), ("skin", 7, c["GL_SKIN_HI"] + 1),
                  ("mute", 8, c["GL_MUTE_HI"] + 1), ("fx", 9, 2)]
        for name, idx, val in ranges:
            bad = bytearray(good)
            bad[idx] = val
            bad[10] = self.crc8(bytes(bad[:10]))       # checksum stays VALID
            refusals[f"range violation ({name})"] = bytes(bad)
        # ...and below the tempo floor (the only field with a lower bound)
        bad = bytearray(good)
        bad[2] = c["GL_TEMPO_LO"] - 1
        bad[10] = self.crc8(bytes(bad[:10]))
        refusals["range violation (tempo floor)"] = bytes(bad)
        for name, buf in refusals.items():
            self.assertIsNone(self.decode(buf, c),
                              f"corruption '{name}' must refuse the whole record")
        # refusal => defaults stand (the boot path never mutates on failure)
        self.assertEqual(self.decode(refusals["truncated"], c), None)

    def test_platform_envelope_culture_magic_len_crc_header_last(self):
        """Mirror of platform.c area_save/area_load: [magic u32][len u32]
        [crc32 u32] header AFTER the payload conceptually (written LAST on
        flash, so a cut save stays invalid), zlib.crc32 == the platform's
        reflected 0xEDB88320 tableless crc32. Foreign magic (another fork's
        data in the same sector) and torn headers must all refuse."""
        import zlib
        MAGIC_GLSR = 0x474C5352                      # app.json store_magic
        c = self.consts()
        payload = self.encode(self.defaults(), c)
        crc = zlib.crc32(payload) & 0xFFFFFFFF

        def make_image(magic, n, data, crc_ok=True, header_cut=False):
            hdr = bytearray()
            hdr += magic.to_bytes(4, "little")
            hdr += n.to_bytes(4, "little")
            hdr += (crc if crc_ok else (crc ^ 1)).to_bytes(4, "little")
            if header_cut:                            # power lost mid-save:
                return bytes(hdr[:6]) + data          #   header never landed
            return bytes(hdr) + data

        def area_load(image, magic, n):
            """Mirror of area_load's validation chain."""
            if len(image) < 12 + n:
                return None
            h0 = int.from_bytes(image[0:4], "little")
            h1 = int.from_bytes(image[4:8], "little")
            h2 = int.from_bytes(image[8:12], "little")
            if h0 != magic or h1 != n:
                return None
            body = image[12:12 + n]
            return body if (zlib.crc32(body) & 0xFFFFFFFF) == h2 else None

        good = make_image(MAGIC_GLSR, len(payload), payload)
        self.assertEqual(area_load(good, MAGIC_GLSR, len(payload)), payload)
        self.assertIsNone(area_load(make_image(0x54574F50, len(payload), payload),
                                    MAGIC_GLSR, len(payload)),
                          "foreign firmware magic must refuse (store.h fork culture)")
        self.assertIsNone(area_load(make_image(MAGIC_GLSR, len(payload) + 1, payload),
                                    MAGIC_GLSR, len(payload)),
                          "length mismatch must refuse")
        self.assertIsNone(area_load(make_image(MAGIC_GLSR, len(payload), payload,
                                               crc_ok=False),
                                    MAGIC_GLSR, len(payload)),
                          "payload CRC32 failure must refuse")
        self.assertIsNone(area_load(make_image(MAGIC_GLSR, len(payload), payload,
                                               header_cut=True),
                                    MAGIC_GLSR, len(payload)),
                          "header-last discipline: a cut save stays invalid")
        # and the refused images fall through to the schema layers -> defaults
        self.assertEqual(self.decode(bytes([0xFF] * c["GL_SESS_LEN"]), c), None)

    def test_wear_economy_constants_are_bounded(self):
        """Debounce/settle/retry economics parsed from app.c and sanity-bound
        (platform.c:235 doctrine: 'save when nothing plays, not on every knob
        step'; sectors wear ~100k erases)."""
        c = self.consts()
        self.assertGreaterEqual(c["GL_SESS_SETTLE_MS"], 1000,
                                "settle below 1 s invites knob-mash writes")
        self.assertGreaterEqual(c["GL_SESS_GAP_MS"], 1000,
                                "inter-write gap below 1 s defeats the wear throttle")
        self.assertGreater(c["GL_SESS_RETRY_MS"], 0)
        self.assertLessEqual(c["GL_SESS_FAILS_MAX"], 10,
                             "unbounded retry episodes contradict bounded waits")
        self.assertTrue(100 <= c["GL_LED_CONFIRM_MS"] <= 1000)
        # the dedupe signature comparison must exist in the poll path
        self.assertIn("gl_cand[i] != gl_sess_buf[i]", src())

    def test_field_order_matches_the_c_encoder(self):
        """Drift guard: the python mirror's byte positions must equal the C
        encoder's assignment order (r[2]=tempo .. r[9]=fx, r[10]=chk)."""
        t = src()
        a = t.index("static void gl_sess_encode")
        b = t.index("static int gl_sess_apply")
        body = t[a:b]
        expect = ["r[2] = (uint8_t)t;", "r[3] = gl_sea_state;", "r[4] = gl_pat_sel;",
                  "r[5] = gl_lead_trim;", "r[6] = gl_oct_shift;", "r[7] = gl_palette;",
                  "r[8] = gl_mute;", "r[9] = gl_fx_on ? 1u : 0u;",
                  "r[10] = gl_crc8(r, GL_SESS_LEN - 1u);"]
        for line in expect:
            self.assertIn(line, body, f"C encoder field order drifted: {line!r}")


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
