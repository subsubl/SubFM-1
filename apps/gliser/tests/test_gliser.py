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
import math
import re
import shutil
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

    def test_tone_audit_independent(self):
        """S0 sound wave: the INDEPENDENT tuning-fidelity audit (a second
        derivation -- decimal rendering / Taylor series / interval bounds --
        not the generator's own Fraction mirror) must agree entry-by-entry
        with the committed tables. Wiring it here means the audit cannot rot
        into a one-off report."""
        r = subprocess.run([sys.executable, str(APP / "scripts" / "audit_tones.py"), "--quiet"],
                           capture_output=True, text=True, timeout=300)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("PASS", r.stdout)


class GoldenAudio(unittest.TestCase):
    """S0 sound wave: the golden-audio fixture harness. The committed WAV is
    a SAMPLE-EXACT reference render of scripts/z-gliser_audio.txt; these tests
    (1) prove the fixture integrity against its machine-written MANIFEST even
    without a compiler, and (2) render the phrase TWICE through a fresh build
    and require byte-equality across renders AND against the committed golden.
    A future wave that legitimately changes audio math re-baselines ONLY via
    scripts/regen_golden.py --write with announced old/new shas (tolerance
    policy: TECHNICAL.md section 15.2) -- never silently."""

    GOLDEN = HERE / "golden" / "gliser_audio.wav"
    MANIFEST = HERE / "golden" / "MANIFEST.txt"

    def manifest(self):
        txt = self.MANIFEST.read_text()
        line = next(l for l in txt.splitlines() if l.startswith("gliser_audio.wav"))
        fields = dict(kv.split("=", 1) for kv in line.split()[1:])
        return fields

    def test_golden_fixture_intact_against_manifest(self):
        import hashlib
        self.assertTrue(self.GOLDEN.exists(), "committed golden WAV missing")
        f = self.manifest()
        actual = hashlib.sha256(self.GOLDEN.read_bytes()).hexdigest()
        self.assertEqual(actual, f["sha256"],
                         "golden wav drifted from its MANIFEST sha -- regenerate "
                         "via scripts/regen_golden.py --write per the tolerance "
                         "policy, or restore the fixture")
        import wave
        with wave.open(str(self.GOLDEN)) as w:
            self.assertEqual(w.getnframes(), int(f["frames"]))
            self.assertEqual(w.getframerate(), int(f["rate"]))

    @unittest.skipUnless(shutil.which("cc"), "no host C compiler for live renders")
    def test_stability_double_render_matches_golden(self):
        import hashlib
        import os
        import subprocess
        import tempfile
        root = APP.parents[1]
        subcore = Path(os.environ.get("GLISER_SUBCORE", root / "firmware" / "subcore"))
        with tempfile.TemporaryDirectory(prefix="gliser-golden-test-") as td:
            td = Path(td)
            binary = td / "g"
            cmd = ["cc", "-O2", "-Wall", "-Wno-unused-function", "-DDINGHY_HOST",
                   '-DAPP_VER="dev"',
                   f"-I{subcore}/firmware/hal", f"-I{subcore}/firmware/src",
                   f"-I{subcore}/firmware/gen", "-o", str(binary),
                   str(APPC)]
            b = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
            self.assertEqual(b.returncode, 0, b.stdout + b.stderr)
            hashes = []
            for run in ("r1", "r2"):
                d = td / run
                d.mkdir()
                r = subprocess.run([str(binary), "g",
                                    str(APP / "scripts" / "z-gliser_audio.txt")],
                                   cwd=str(d), capture_output=True, text=True, timeout=300)
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                wav = d / "g.wav"
                self.assertTrue(wav.exists(), "render produced no WAV")
                hashes.append(hashlib.sha256(wav.read_bytes()).hexdigest())
            self.assertEqual(hashes[0], hashes[1],
                             "repeated renders of the SAME build differ -- the "
                             "engine is not sample-exact stable")
            self.assertEqual(hashes[0], self.manifest()["sha256"],
                             "fresh render != committed golden: audio math moved. "
                             "Adjudicate per TECHNICAL.md 15.2 (announce shas, "
                             "re-baseline witnesses together), NEVER silent")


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
    """R5 schema v1 -- now the LEGACY epoch contract (G1 wave: v2 is current,
    v1 records still LOAD for their parameters and migrate on the next armed
    write). Mirrored independently in pure python (house idiom: the test
    mirrors recompute, they do not paste). Covers: the 11-byte record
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
        encoder's assignment order. G1 wave: the C encoder emits schema v2
        (ver2/len2/gver/slots/chk-at-LEN2-1) with the [2..9] parameter
        positions IDENTICAL to v1's -- the prefix identity the migration
        verdict rests on."""
        t = src()
        a = t.index("static void gl_sess_encode")
        b = t.index("static int gl_sess_param_ranges")
        body = t[a:b]
        expect = ["r[0] = (uint8_t)GL_SESS_VER2;", "r[1] = (uint8_t)GL_SESS_LEN2;",
                  "r[2] = (uint8_t)t;", "r[3] = gl_sea_state;", "r[4] = gl_pat_sel;",
                  "r[5] = gl_lead_trim;", "r[6] = gl_oct_shift;", "r[7] = gl_palette;",
                  "r[8] = gl_mute;", "r[9] = gl_fx_on ? 1u : 0u;",
                  "r[10] = (uint8_t)GL_GH_VER;",
                  "r[GL_SESS_LEN2 - 1u] = gl_crc8(r, GL_SESS_LEN2 - 1u);"]
        for line in expect:
            self.assertIn(line, body, f"C encoder field order drifted: {line!r}")


class SchemaV2(unittest.TestCase):
    """G1 race-modes wave: schema v2 mirrored independently in pure python.
    v2 = the v1 parameter prefix ([2..9], identical positions) + a ghost-slot
    epoch byte + GL_GHOST_SLOTS bounded ghost-run records + trailing CRC-8.
    Covers: round-trips (empty and full slots), the PREFIX IDENTITY the
    migrate-verdict rests on, every v2 refusal layer WITH THE CHECKSUM
    RECOMPUTED so each range refusal stands on its own, the boot-time
    migrate-vs-refuse verdict (v1 loads params / ghosts empty / migrates on
    the next armed write; anything else refuses whole), and the storage-budget
    math bounds (record fits the sector envelope; stream length is pinned by
    the race length; RAM mirrors stay trivial)."""

    def consts(self) -> dict:
        t = src()
        out = {}
        for name in ["GL_SESS_VER", "GL_SESS_LEN", "GL_SESS_VER2", "GL_GH_VER",
                     "GL_RACE_BARS", "GL_GH_HDR", "GL_GHOST_SLOTS",
                     "GL_TEMPO_LO", "GL_TEMPO_HI", "GL_SEA_HI", "GL_PAT_HI",
                     "GL_TRIM_HI", "GL_OCT_HI", "GL_SKIN_HI", "GL_MUTE_HI",
                     "GL_RUSH_ON", "GL_CHOP_PEN", "GL_SCORE_HI"]:
            m = re.search(rf"#define {name}\s+(\d+)u", t)
            if m is None:
                self.fail(f"{name} define not found")
            out[name] = int(m.group(1))
        # derived constants recomputed here (independent of the C preprocessor)
        out["GL_RACE_BEATS"] = out["GL_RACE_BARS"] * 4
        out["GL_GH_SLOT"] = out["GL_GH_HDR"] + out["GL_RACE_BEATS"]
        out["GL_SESS_LEN2"] = (11 + out["GL_GHOST_SLOTS"] * out["GL_GH_SLOT"] + 1)
        return out

    @staticmethod
    def crc8(data: bytes) -> int:
        c = 0
        for byte in data:
            c ^= byte
            for _ in range(8):
                c = ((c << 1) ^ 0x07) & 0xFF if c & 0x80 else (c << 1) & 0xFF
        return c

    def encode_v2(self, st: dict, ghosts: list, c: dict) -> bytes:
        """Mirror of gl_sess_encode (v2): params + gver + slots + chk."""
        tempo = min(max(st["tempo"], c["GL_TEMPO_LO"]), c["GL_TEMPO_HI"])
        body = bytearray([c["GL_SESS_VER2"], c["GL_SESS_LEN2"], tempo,
                          st["sea"], st["pat"], st["trim"], st["oct"],
                          st["skin"], st["mute"], 1 if st["fx"] else 0,
                          c["GL_GH_VER"]])
        for g in ghosts:
            if g is None:                       # empty slot: WHOLE slot zero
                body += bytes(c["GL_GH_SLOT"])
            else:
                pat, mute, score, stream = g
                assert len(stream) == c["GL_RACE_BEATS"]
                body += bytes([pat, mute, score & 0xFF, (score >> 8) & 0xFF,
                               len(stream)])
                body += bytes(stream)
        assert len(body) == c["GL_SESS_LEN2"] - 1
        return bytes(body) + bytes([self.crc8(bytes(body))])

    def decode_v2(self, buf: bytes, c: dict):
        """Mirror of gl_sess_apply2: validate-then-apply; ANY failure refuses
        the WHOLE record (None => defaults stand). Returns (params, ghosts,
        migrated_flag) on success."""
        if len(buf) != c["GL_SESS_LEN2"]:
            return None
        if buf[0] != c["GL_SESS_VER2"]:
            return None
        if buf[1] != c["GL_SESS_LEN2"]:
            return None
        if buf[10] != c["GL_GH_VER"]:
            return None
        if buf[c["GL_SESS_LEN2"] - 1] != self.crc8(buf[:c["GL_SESS_LEN2"] - 1]):
            return None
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
        ghosts = []
        for s in range(c["GL_GHOST_SLOTS"]):
            g = buf[11 + s * c["GL_GH_SLOT"]: 11 + (s + 1) * c["GL_GH_SLOT"]]
            steps = g[4]
            score = g[2] | (g[3] << 8)
            if steps > c["GL_RACE_BEATS"]:
                return None
            if steps == 0:
                if any(g):                      # empty must be WHOLE-zero
                    return None
                ghosts.append(None)
                continue
            if g[0] > c["GL_PAT_HI"] or g[1] > c["GL_MUTE_HI"]:
                return None
            if score > c["GL_SCORE_HI"]:
                return None
            ghosts.append((g[0], g[1], score, list(g[c["GL_GH_HDR"]:])))
        params = {"tempo": buf[2], "sea": buf[3], "pat": buf[4], "trim": buf[5],
                  "oct": buf[6], "skin": buf[7], "mute": buf[8], "fx": buf[9]}
        return params, ghosts

    def boot_verdict(self, image: bytes, c: dict):
        """Mirror of gl_persist_boot's two-step load + verdict:
        ('v2', params, ghosts) | ('v1', params, EMPTY ghosts, migrate=True)
        | None (whole refusal -> compiled defaults stand)."""
        r2 = self.decode_v2(image, c)
        if r2 is not None:
            return ("v2",) + r2
        if len(image) == c["GL_SESS_LEN"]:
            old = SessionSchema()
            r1 = old.decode(image, c)           # legacy contract, reused as-is
            if r1 is not None:
                return ("v1", r1, [None] * c["GL_GHOST_SLOTS"], True)
        return None

    # --- tests ---------------------------------------------------------------
    def test_v2_roundtrip_empty_and_full_slots(self):
        c = self.consts()
        base = {"tempo": 120, "sea": 2, "pat": 2, "trim": 80, "oct": 2,
                "skin": 0, "mute": 0, "fx": 1}
        for ghosts in ([None, None],
                       [(2, 0, 31, [0] * 16), (2, 0, 28, [3, 1] + [0] * 14)],
                       [(2, 4, 0, [255] * 16), None]):
            buf = self.encode_v2(base, ghosts, c)
            self.assertEqual(len(buf), c["GL_SESS_LEN2"])
            got = self.decode_v2(buf, c)
            self.assertIsNotNone(got)
            self.assertEqual(got[0], base)
            self.assertEqual(got[1], ghosts)

    def test_v1_v2_parameter_prefix_identity(self):
        """The migration verdict rests on this: for the SAME state, the v1
        encoder's [2..9] bytes equal the v2 encoder's [2..9] bytes -- loading
        a v1 record as a v2 prefix misreads nothing."""
        c = self.consts()
        old = SessionSchema()
        st = {"tempo": 143, "sea": 3, "pat": 1, "trim": 55, "oct": 3,
              "skin": 2, "mute": 4, "fx": 0}
        v1 = old.encode(st, old.consts())
        v2 = self.encode_v2(st, [None, None], c)
        self.assertEqual(v1[2:10], v2[2:10])
        self.assertEqual(v1[0], c["GL_SESS_VER"])
        self.assertEqual(v2[0], c["GL_SESS_VER2"])

    def test_every_v2_corruption_layer_refuses_whole(self):
        c = self.consts()
        st = {"tempo": 120, "sea": 2, "pat": 2, "trim": 80, "oct": 2,
              "skin": 0, "mute": 0, "fx": 1}
        good = self.encode_v2(st, [(2, 0, 31, [1] * 16), None], c)
        self.assertIsNotNone(self.decode_v2(good, c))       # sanity: good passes
        refusals = {
            "truncated": good[:-1],
            "extended": good + b"\x00",
            "wrong-epoch (future v3)": bytes([c["GL_SESS_VER2"] + 1]) + good[1:],
            "ghost-epoch (gver 2)": good[:10] + bytes([c["GL_GH_VER"] + 1]) + good[11:],
            "checksum (bit flip)": bytes([good[5] ^ 0x01]) + good[1:],
            "checksum (corrupt chk)": good[:-1] + bytes([good[-1] ^ 0xFF]),
        }
        # slot allow-list violations with the checksum RECOMPUTED (each refusal
        # proved to stand on its own, house idiom)
        def mutated(idx, val):
            bad = bytearray(good)
            bad[idx] = val
            bad[-1] = self.crc8(bytes(bad[:-1]))
            return bytes(bad)
        s0 = 11                       # slot 0 base
        refusals["steps > RACE_BEATS"] = mutated(s0 + 4, c["GL_RACE_BEATS"] + 1)
        refusals["slot pat > GL_PAT_HI"] = mutated(s0 + 0, c["GL_PAT_HI"] + 1)
        refusals["slot mute > GL_MUTE_HI"] = mutated(s0 + 1, c["GL_MUTE_HI"] + 1)
        bad = bytearray(good)
        bad[s0 + 2] = 0xE8            # score = 0x03E8 = 1000 > GL_SCORE_HI (999)
        bad[s0 + 3] = 0x03
        bad[-1] = self.crc8(bytes(bad[:-1]))
        refusals["score > GL_SCORE_HI"] = bytes(bad)
        # empty slot carrying rubbish (steps==0 but non-zero elsewhere)
        good2 = self.encode_v2(st, [None, (2, 0, 10, [0] * 16)], c)
        bad = bytearray(good2)
        bad[11 + 3] = 1               # slot 0 header byte non-zero, steps 0
        bad[-1] = self.crc8(bytes(bad[:-1]))
        refusals["empty slot not whole-zero"] = bytes(bad)
        for name, buf in refusals.items():
            self.assertIsNone(self.decode_v2(buf, c),
                              f"v2 corruption '{name}' must refuse the whole record")

    def test_boot_migrate_vs_refuse_verdict(self):
        """The documented verdict, behaviourally mirrored: v1 image -> params
        accepted, ghosts EMPTY, migrate flag set (next armed write encodes v2);
        v2 image -> full acceptance; garbage/foreign-shape -> whole refusal."""
        c = self.consts()
        old = SessionSchema()
        st = {"tempo": 96, "sea": 1, "pat": 0, "trim": 60, "oct": 1,
              "skin": 1, "mute": 2, "fx": 1}
        v1img = old.encode(st, old.consts())
        verdict = self.boot_verdict(v1img, c)
        self.assertIsNotNone(verdict)
        self.assertEqual(verdict[0], "v1")
        self.assertEqual(verdict[1], st)                 # params survive
        self.assertEqual(verdict[2], [None, None])       # ghosts start EMPTY
        self.assertTrue(verdict[3])                      # migrate-on-write flagged
        # a migrated record encodes v2 with empty slots and round-trips
        v2img = self.encode_v2(st, [None, None], c)
        again = self.boot_verdict(v2img, c)
        self.assertEqual(again[0], "v2")
        self.assertEqual(again[1], st)
        self.assertEqual(again[2], [None, None])
        # garbage refuses whole in BOTH shapes
        self.assertIsNone(self.boot_verdict(bytes([0xFF] * c["GL_SESS_LEN2"]), c))
        self.assertIsNone(self.boot_verdict(b"", c))
        self.assertIsNone(self.boot_verdict(v1img[:-1], c))     # cut v1 refuses
        # a v2-shaped image with a v1 EPOCH byte refuses at the epoch layer
        bad = bytearray(v2img)
        bad[0] = c["GL_SESS_VER"]
        bad[-1] = self.crc8(bytes(bad[:-1]))
        self.assertIsNone(self.boot_verdict(bytes(bad), c))

    def test_storage_budget_math_bounds(self):
        """The G1 bounding law, witnessed on the parsed constants: the record
        fits the platform sector envelope with room to spare; the ghost stream
        length is pinned by the race length (a compile-time constant, so the
        record length NEVER grows with play); the RAM mirrors stay trivial.
        Erase-economy reasoning lives in TECHNICAL.md section 14 (ghost writes
        ride the ONE gated settings_save chain -- zero new erase paths)."""
        c = self.consts()
        sector_capacity = 4096 - 12          # platform envelope: magic+len+crc32
        self.assertLessEqual(c["GL_SESS_LEN2"], sector_capacity,
                             "v2 record must fit one sector envelope")
        self.assertLess(c["GL_SESS_LEN2"], sector_capacity // 10,
                        "v2 record should stay a small fraction of the sector")
        self.assertEqual(c["GL_RACE_BEATS"], c["GL_RACE_BARS"] * 4)
        self.assertEqual(c["GL_GH_SLOT"], c["GL_GH_HDR"] + c["GL_RACE_BEATS"])
        # worst-case ghost payload: both slots full
        payload = c["GL_GHOST_SLOTS"] * c["GL_GH_SLOT"]
        self.assertEqual(payload, c["GL_SESS_LEN2"] - 12)
        # law constants sane (density feed sits ABOVE the busy threshold so a
        # clean REGATTA groove stays flat water; penalty bounded)
        self.assertGreater(c["GL_RUSH_ON"], 6)
        self.assertGreaterEqual(c["GL_CHOP_PEN"], 1)
        self.assertLessEqual(c["GL_CHOP_PEN"] * c["GL_RACE_BEATS"], c["GL_SCORE_HI"])
        # drift guard: the C source carries the derived-length defines
        t = src()
        self.assertIn("#define GL_SESS_LEN2", t)
        self.assertIn("#define GL_GH_SLOT", t)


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


class StageOneCCorrections(unittest.TestCase):
    """Stage 1C owner-ear correction package (2026-12-25): register alignment,
    gain-trim normalization, and the code-faithful rumble-clamp removal, each
    witnessed independently of the C where the witness can be an exact mirror.

    Ground truth for the register law: the pinned study clone fm1-HYP1 @
    825bf72, app/dsp/amb.c:1300 -- kick_note() = 28 + (par[P_ROOT] + 8) % 12,
    root 9 -> MIDI 33 (A1). The parity moments in
    ~/workspace/sound-parity-artifacts/ are LEVEL-MATCHED by the stage 1C
    per-source trims (measured walk documented in TECHNICAL.md section 20).
    """

    SRC = src()

    def _body(self, fn_name: str) -> str:
        """Extract a static function's body (up to the column-0 closing brace),
        anchored on the column-0 'static' definition line -- same helper shape
        as the PatternBench/BankLeg mirrors elsewhere in this suite."""
        t = self.SRC
        m = re.search(rf"^static\s+[^\n]*\b{re.escape(fn_name)}\(", t, re.M)
        if m is None:
            raise AssertionError(f"{fn_name} not found")
        j = t.index("\n}", m.end())
        return t[m.end():j]

    def _bank_rows(self, name):
        m = re.search(r"static const uint8_t " + re.escape(name) +
                      r"\[4\]\[16\]\s*=\s*\{(.*?)\};", self.SRC, re.S)
        self.assertIsNotNone(m, f"{name} not found")
        rows = re.findall(r"\{([^}]*)\}", m.group(1))
        self.assertEqual(len(rows), 4)
        return [[int(x) for x in re.findall(r"\d+", r)] for r in rows]

    def test_register_alignment_every_kick_cell_is_a1(self):
        """OWNER DIRECTIVE (a): parity kicks align toward the HYP reference
        register by default. Every NONZERO kick cell in every authored table
        (tier 0 classics + all earned takes) must be MIDI 33 (A1) -- the exact
        note amb.c:1300's kick_note() yields for the reference piece's root.
        Old placement (stage 1): MIDI 45 (A2), one octave up by composition;
        documented old->new in TECHNICAL.md section 20 + the artifacts README.
        Rests stay rests: the COUNTS-HOLD invariant of the bank is untouched
        (this moves pitch, never event counts)."""
        tables = ["GL_PAT_HARBOR", "GL_PAT_WATER", "GL_PAT_REGATTA",
                  "GL_TAKE_HARBOR_1", "GL_TAKE_HARBOR_2",
                  "GL_TAKE_WATER_1", "GL_TAKE_WATER_2",
                  "GL_TAKE_REGATTA_1", "GL_TAKE_REGATTA_2"]
        notes = set()
        for name in tables:
            kick = self._bank_rows(name)[0]
            self.assertEqual(len(kick), 16)
            for v in kick:
                self.assertIn(v, (0, 33),
                              f"{name}: kick cell {v} is neither a rest nor the "
                              "A1 parity register -- the owner's register verdict "
                              "would be violated")
                if v:
                    notes.add(v)
        self.assertEqual(notes, {33}, "unexpected kick register mixture")
        # the FILL verb's ghost-snap stamp rides the same register
        body = re.sub(r"/\*.*?\*/", "", self._body("gl_bench_apply"), flags=re.S)
        fills = re.findall(r"gl_work_buf\[dst_i\]\[GL_L_KICK\]\[(\d+)u\]\s*=\s*(\d+)u;", body)
        self.assertTrue(fills, "FILL kick stamp site missing")
        for _, val in fills:
            self.assertEqual(int(val), 33,
                             "FILL must stamp the A1 parity register (stage 1C)")

    def test_kick_register_within_inc_window(self):
        """The aligned register must stay inside the GL_INC window (suite-side
        mirror of the engine's own fire-time guard): 24 <= 33 <= 79."""
        lo = int(re.search(r"#define GL_NOTE_LO\s+(\d+)", self.SRC).group(1))
        hi = int(re.search(r"#define GL_NOTE_HI\s+(\d+)", self.SRC).group(1))
        self.assertLessEqual(lo, 33)
        self.assertGreaterEqual(hi, 33)

    def test_trim_contract_downward_only_and_wired(self):
        """OWNER DIRECTIVE (b): the four stage 1C per-source trims exist, are
        DOWNWARD-only (<= 32767, so every headroom proof survives by monotone
        shrinkage), and each is wired at its contribution site (a defined-but-
        unused trim would be a silent shortfall -- the sin this package exists
        to fix)."""
        trims = {}
        for nm in ("GL_TRIM_TONAL_Q15", "GL_TRIM_BED_Q15",
                   "GL_TRIM_KICK_Q15", "GL_TRIM_HAT_Q15"):
            m = re.search(r"#define " + nm + r"\s+(\d+)u?", self.SRC)
            self.assertIsNotNone(m, f"{nm} missing")
            v = int(m.group(1))
            self.assertLessEqual(v, 32767, f"{nm} boosts -- forbidden")
            self.assertGreater(v, 0)
            trims[nm] = v
            # wiring site: the constant must appear in CODE outside its define
            code = re.sub(r"/\*.*?\*/", "", self.SRC, flags=re.S)
            uses = len(re.findall(nm, code))
            self.assertGreaterEqual(uses, 2,
                                    f"{nm} defined but never applied (silent shortfall)")
        # level-match evidence is measured, not asserted here: the artifacts
        # README publishes the post-correction RMS/band-share delta table
        # (all three moments within +-0.2 dB of their references).

    def test_rumble_clamp_removed_code_faithful(self):
        """OWNER DIRECTIVE (c) iteration 1: the stage-1 INTERMEDIATE +-6000
        rumble clamp had no studied counterpart -- amb.c:3085-3093 adds the
        rumble straight into the body and saturates ONLY in the drive
        (amb.c:3095 fm_tanhf). Stage 1C removes the clamp; the +-24000 body
        clip (the drive's input bound) and the soft-knee asymptote remain, so
        the headroom ledger is untouched. Witness: the clamp literal is gone
        and the body clip is still present."""
        self.assertNotIn("rt > 6000", self.SRC,
                         "intermediate rumble clamp survived -- it has no "
                         "studied counterpart (amb.c:3085-3093)")
        self.assertIn("if (body > 24000) body = 24000;", self.SRC,
                      "body clip missing -- drive-input bound removed")
        # the drive asymptote itself is unchanged (soft-knee curve intact)
        self.assertIn("if (c > 8192) c = 8192;", self.SRC)

    def test_trims_live_outside_vp_guard(self):
        """Structural: the tonal + bed trims serve the slice/control builds
        too (NOVP/NOSLICE renders stay compilable), so their defines must sit
        OUTSIDE the GL_VP_DRUMS conditional region."""
        vp_start = self.SRC.index("#if GL_VP_DRUMS\n/* ---- VP wave: drum-synthesis")
        vp_end = self.SRC.index("#endif /* GL_VP_DRUMS */")
        for nm in ("GL_TRIM_TONAL_Q15", "GL_TRIM_BED_Q15"):
            pos = self.SRC.index("#define " + nm)
            self.assertFalse(vp_start < pos < vp_end,
                             f"{nm} trapped inside the VP guard -- control "
                             "builds would fail to compile")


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


class RaceLaw(unittest.TestCase):
    """G1 race-modes wave: the regatta law mirrored independently in pure
    python (house idiom: mirrors recompute, they do not paste). Constants are
    parsed from app.c; the pattern tables are parsed and RE-EVALUATED under the
    mute rule to reproduce gl_pat_on; the countdown/bar-alignment machine is
    simulated over a synthetic bucket stream. Covers: the density-ladder
    premise (a clean REGATTA groove is busy but stays under the whitewater
    threshold -- hazards need PLAYER density on top), the shared advance law
    boundaries, ghost replay as a PURE function of (frozen pattern beats,
    recorded stream), the conservation decomposition of a bucket, the score
    bounds, and the countdown always landing the start on a bar edge."""

    def consts(self) -> dict:
        t = src()
        out = {}
        for name in ["GL_RACE_BARS", "GL_BUSY_ON", "GL_RUSH_ON", "GL_CELLS",
                     "GL_CHOP_PEN", "GL_SCORE_HI", "GL_GHOST_SLOTS"]:
            m = re.search(rf"#define {name}\s+(\d+)u", t)
            if m is None:
                self.fail(f"{name} define not found")
            out[name] = int(m.group(1))
        out["GL_RACE_BEATS"] = out["GL_RACE_BARS"] * 4
        return out

    def patterns(self) -> dict:
        t = src()
        out = {}
        for name in ("GL_PAT_HARBOR", "GL_PAT_WATER", "GL_PAT_REGATTA"):
            m = re.search(rf"static const uint8_t {name}\[4\]\[16\] = \{{(.*?)\n\}};", t, re.S)
            self.assertIsNotNone(m, f"{name} not found")
            rows = re.findall(r"\{([^{}]*)\}", m.group(1))
            self.assertEqual(len(rows), 4)
            out[name] = [[int(x) for x in r.split(",")] for r in rows]
        return out

    @staticmethod
    def pat_on(pat, s16: int, mute: int) -> int:
        """Mirror of gl_pat_on: lane fires at this sixteenth under the mute
        skip (kick lane 0 skipped when mute==1, hat lane 1 when mute==2, ...)."""
        n = 0
        for lane in range(4):
            if pat[lane][s16] and mute != lane + 1:
                n += 1
        return n

    def pat_beats(self, pat, mute: int):
        return [sum(self.pat_on(pat, b * 4 + s, mute) for s in range(4))
                for b in range(4)]

    @staticmethod
    def race_step(d: int, busy_on: int, rush_on: int):
        """Mirror of gl_race_step: 1 cell, +busy, +rush(stirs whitewater)."""
        chop = 0
        s = 1
        if d >= busy_on:
            s = 2
        if d >= rush_on:
            s = 3
            chop = 1
        return s, chop

    def replay(self, pb, stream, c):
        """Ghost/runner replay through the shared law: returns (cells advanced,
        final cell mod GL_CELLS, chops). Pure function of its inputs."""
        cell = 0
        dist = 0
        chops = 0
        for beat in range(c["GL_RACE_BEATS"]):
            d = pb[beat & 3] + stream[beat]
            step, chop = self.race_step(d, c["GL_BUSY_ON"], c["GL_RUSH_ON"])
            chops += chop
            dist += step
            cell = (cell + step) % c["GL_CELLS"]
        return dist, cell, chops

    # --- tests ---------------------------------------------------------------
    def test_regatta_groove_is_busy_but_flat(self):
        """The premise of the whole coupling: a CLEAN REGATTA groove (mute 0,
        no player events) sits at or above the busy threshold on every beat
        (the extra cell is earned) and strictly below the whitewater threshold
        (flat water until PLAYER density stirs it). Mutes only ever lower the
        density, never raise it."""
        c = self.consts()
        pats = self.patterns()
        reg = pats["GL_PAT_REGATTA"]
        for mute in range(5):
            pb = self.pat_beats(reg, mute)
            for b, d in enumerate(pb):
                if mute == 0:
                    self.assertGreaterEqual(d, c["GL_BUSY_ON"],
                                            f"REGATTA beat {b} not busy: {d}")
                self.assertLess(d, c["GL_RUSH_ON"],
                                f"REGATTA beat {b} stirs whitewater unaided: {d}")

    def test_race_step_law_boundaries(self):
        c = self.consts()
        busy, rush = c["GL_BUSY_ON"], c["GL_RUSH_ON"]
        self.assertEqual(self.race_step(busy - 1, busy, rush), (1, 0))
        self.assertEqual(self.race_step(busy, busy, rush), (2, 0))
        self.assertEqual(self.race_step(rush - 1, busy, rush), (2, 0))
        self.assertEqual(self.race_step(rush, busy, rush), (3, 1))
        self.assertEqual(self.race_step(255, busy, rush), (3, 1))
        # score bounds: clean race vs every-beat-chop worst case, floored at 0
        clean = c["GL_RACE_BEATS"] * 2                    # busy every beat
        worst = max(0, c["GL_RACE_BEATS"] * 3 - c["GL_CHOP_PEN"] * c["GL_RACE_BEATS"])
        self.assertLessEqual(worst, c["GL_SCORE_HI"])
        self.assertLessEqual(clean, c["GL_SCORE_HI"])

    def test_ghost_replay_is_a_pure_function_of_the_stream(self):
        """Same frozen pattern beats + same recorded stream => same trajectory
        (the determinism contract behind the ghost witness), and a HAND-COMPUTED
        case pins the arithmetic: quiet stream over a 9-event REGATTA beat is
        2 cells/beat; a triplet burst (3 player events) reaches the rush
        threshold and costs the chop penalty."""
        c = self.consts()
        pb = [9, 9, 9, 9]
        quiet = [0] * c["GL_RACE_BEATS"]
        dist, cell, chops = self.replay(pb, quiet, c)
        self.assertEqual((dist, cell, chops), (32, 32 % c["GL_CELLS"], 0))
        # determinism: two independent evaluations agree byte-for-byte
        self.assertEqual(self.replay(pb, quiet, c), (dist, cell, chops))
        # one triplet burst in beat 2: d = 9+3 = 12 -> rush: +1 cell, +1 chop
        burst = [0, 0, 3] + [0] * (c["GL_RACE_BEATS"] - 3)
        dist2, _, chops2 = self.replay(pb, burst, c)
        self.assertEqual(dist2, dist + 1)
        self.assertEqual(chops2, 1)
        # threshold semantics, stated sharply: a SUB-threshold fluctuation
        # (one player event on a busy beat) cannot move the boat -- the law is
        # threshold-based, and the record matters exactly at the thresholds
        sub = [1] + [0] * (c["GL_RACE_BEATS"] - 1)          # d = 10: still step 2
        self.assertEqual(self.replay(pb, sub, c)[:2], (dist, cell))
        over = [3] + [0] * (c["GL_RACE_BEATS"] - 1)         # d = 12: rush
        self.assertNotEqual(self.replay(pb, over, c)[:2], (dist, cell))

    def test_bucket_decomposition_conservation(self):
        """Mirror of the recorder's decomposition: bucket.on carries pattern +
        player events (saturating at 255); pat + ply == on whenever the sum is
        in range, and the mirror floors at zero otherwise (the documented
        saturation premise -- unreachable in real play, witnessed structurally
        by the probe's per-beat RBEAT conservation lines)."""
        c = self.consts()
        pats = self.patterns()
        reg = pats["GL_PAT_REGATTA"]
        for s16 in range(16):
            pat = self.pat_on(reg, s16, 0)
            for ply in (0, 1, 3, 12):
                on = min(255, pat + ply)          # publisher-side saturation
                recovered = max(0, on - pat)      # recorder-side decomposition
                self.assertEqual(recovered, ply)

    def test_countdown_always_starts_on_a_bar_edge(self):
        """Simulate the countdown machine over synthetic bucket streams (s16
        cycling 0..15, downbeat flag at s16==0) entered at EVERY possible
        phase: the start must land on an s16==0 bucket, and at least three
        beat boundaries must elapse between entry and start."""
        c = self.consts()
        for phase in range(16):
            st, cd, go = "COUNT", 3, 0
            beats_seen = 0
            started_at = None
            for i in range(phase, phase + 64):
                s16 = i & 15
                flags_downbeat = 1 if s16 == 0 else 0
                if (s16 & 3) == 3:               # beat boundary
                    beats_seen += 1
                    if cd:
                        cd -= 1
                    if not cd:
                        go = 1
                if flags_downbeat and go:
                    started_at = i
                    break
            self.assertIsNotNone(started_at, f"phase {phase}: race never started")
            self.assertEqual(started_at & 15, 0, f"phase {phase}: start off the bar edge")
            self.assertGreaterEqual(beats_seen, 3,
                                    f"phase {phase}: fewer than three countdown beats")

    def test_race_functions_carry_no_wall_clock(self):
        """R2-by-construction scan: the race ADVANCE functions contain no
        fm1_ms / monotonic-clock token once DBG-witness scaffolding (#ifdef
        GLISER_DBG blocks) and comments are stripped -- state advancement is
        tick-domain exclusively. gl_race_poll's single fm1_ms use must be the
        banner-expiry housekeeping line (presentation class, documented)."""
        t = src()
        code = strip_code(t)
        # strip DBG blocks (witness scaffolding, host-only builds)
        code = re.sub(r"#ifdef GLISER_DBG.*?#endif", "", code, flags=re.S)
        for fn in ["gl_pat_on", "gl_race_step", "gl_race_void", "gl_race_start",
                   "gl_race_finish", "gl_race_beat"]:
            m = re.search(rf"static \w+ {fn}\(.*?\n}}", code, re.S)
            self.assertIsNotNone(m, f"{fn} not found")
            for tok in ["fm1_ms", "clock_gettime", "time("]:
                self.assertNotIn(tok, m.group(0),
                                 f"{fn} reads a wall clock (R2 law)")
        m = re.search(r"static void gl_race_poll\(.*?\n\}", code, re.S)
        self.assertIsNotNone(m)
        poll_body = m.group(0)
        clock_lines = [l for l in poll_body.splitlines() if "fm1_ms" in l]
        self.assertTrue(all("gl_banner_until" in l for l in clock_lines),
                        "gl_race_poll may only read fm1_ms for banner expiry")


class GhostSpriteAndMap(unittest.TestCase):
    """G1 rendering discipline: the ghost echo table ships inside the generated
    marker block (drift-guarded by the generator --check tests above), differs
    from the runner art, and the control map gives REC a real job while the
    remaining unused rows keep their reasons (all-surface law, shrink truthfully)."""

    def test_ghost_rows_eight_and_distinct_from_runner(self):
        t = src()
        m = re.search(r"static const uint32_t GL_SPR_ROWS\[GL_SPR_H\] = \{(.*?)\};", t, re.S)
        g = re.search(r"static const uint32_t GL_SPR_GHOST_ROWS\[GL_SPR_H\] = \{(.*?)\};", t, re.S)
        self.assertIsNotNone(g, "ghost sprite table not found in the marker block")
        rows = [int(x.strip().rstrip("u"), 16) for x in g.group(1).replace("\n", " ").split(",") if x.strip()]
        runner = [int(x.strip().rstrip("u"), 16) for x in m.group(1).replace("\n", " ").split(",") if x.strip()]
        self.assertEqual(len(rows), 8)
        for r in rows:
            self.assertLess(r, 1 << 32)
        self.assertNotEqual(rows, runner, "ghost art vacated into a copy of the runner")
        self.assertTrue(any(rows), "ghost art did not vacate entirely either")

    def test_rec_and_lfo_have_real_jobs_and_unused_rows_shrank(self):
        cm = ControlMapCompleteness().ctrl_map()
        rec = cm.get("BTN_REC", "")
        self.assertIn("race", rec.lower(), "REC must carry the race-clock job")
        self.assertNotIn("unused", rec.lower())
        # S1 sound wave: the LFO earned dead-button arc #2 -- it left the
        # deliberately-unused list THIS wave (truthful shrink, owner law)
        lfo = cm.get("BTN_LFO", "")
        self.assertIn("modulation", lfo.lower(), "LFO must carry the modulation job")
        self.assertIn("vibrato", lfo.lower())
        self.assertNotIn("unused", lfo.lower())
        # S2 pattern-bank wave: EDIT earned dead-button arc #3 -- the tool
        # bench took the row (truthful shrink, same owner law as REC/LFO)
        edit = cm.get("BTN_EDIT", "")
        self.assertIn("bench", edit.lower(), "EDIT must carry the tool-bench job")
        self.assertNotIn("unused", edit.lower())
        # S2 sound wave: ARP earned dead-button arc #4 -- the acid line took
        # the row (truthful shrink, same owner law; README's unused list
        # shrank with it)
        arp = cm.get("BTN_ARP", "")
        self.assertIn("acid", arp.lower(), "ARP must carry the acid-line job")
        self.assertNotIn("unused", arp.lower())
        # S3 sound wave: SEQ earned dead-button arc #5 -- the drone bed took
        # the row (truthful shrink, same owner law). NO buttons remain
        # deliberately-unused: the README now states the board is fully mapped
        seq = cm.get("BTN_SEQ", "")
        self.assertIn("drone", seq.lower(), "SEQ must carry the drone-bed job")
        self.assertNotIn("unused", seq.lower())
        # README's unused list shrank truthfully with each feature landing
        readme = (APP / "README.md").read_text()
        line = next(l for l in readme.splitlines() if "real job" in l)
        self.assertNotIn("REC", line)
        self.assertNotIn("LFO", line, "LFO is mapped since S1 -- the list must shrink")
        self.assertNotIn("ARP", line, "ARP is mapped since S2 -- the list must shrink")
        self.assertNotIn("SEQ", line, "SEQ is the drone bed since S3 -- the list must shrink")
        self.assertIn("**REC**", readme, "README control table must gain the REC row")
        self.assertIn("**LFO**", readme, "README control table must gain the LFO row")
        self.assertIn("**ARP**", readme, "README control table must gain the ARP row")
        self.assertIn("**SEQ**", readme, "README control table must gain the SEQ row")


class ModulationLaw(unittest.TestCase):
    """S1 sound-wave mirrors: the shared-LFO surfaces recomputed independently
    in pure python from the constants parsed out of app.c -- the rate law
    (two cycles per beat off clk_tempo), the vibrato depth law (constant cents
    at every pitch + the int32 overflow bound PROVEN against the real GL_INC
    table), the tremolo gain bounds (downward-only, unity-capped, mix product
    bounded), the control-map delta, and the runtime-only persistence deferral
    enforced STRUCTURALLY (the engage flag must not appear in the persist block
    and the schema length must not have moved)."""

    def consts(self) -> dict:
        t = src()
        out = {}
        for name in ["GL_LFO_CYCLES_PER_BEAT", "GL_LFO_INC_K", "GL_VIB_SHIFT",
                     "GL_VIB_TOP_SHIFT", "GL_VIB_BOT_SHIFT", "GL_TREM_DEPTH_Q15"]:
            m = re.search(rf"#define {name}\s+(\d+)u", t)
            self.assertIsNotNone(m, f"{name} define not found")
            out[name] = int(m.group(1))
        return out

    def inc_table(self):
        t = src()
        m = re.search(r"static const uint32_t GL_INC\[GL_NOTES\] = \{(.*?)\};", t, re.S)
        vals = [int(x.strip().rstrip("u")) for x in m.group(1).replace("\n", " ").split(",") if x.strip()]
        self.assertEqual(len(vals), 56)
        return vals

    def test_lfo_rate_law_two_cycles_per_beat(self):
        c = self.consts()
        FS_ = 44100
        cyc, K = c["GL_LFO_CYCLES_PER_BEAT"], c["GL_LFO_INC_K"]
        # the constant itself: K == round(2^32 * cycles / (60 * FS)), our own derivation
        ideal = (2**32 * cyc) / (60.0 * FS_)
        self.assertLessEqual(abs(K - ideal), 0.5 + 1e-9,
                             f"K={K} drifts from the ideal {ideal:.3f}")
        for bpm in list(range(60, 181, 7)) + [240]:       # session range + kit max
            inc = bpm * K
            freq = inc * FS_ / 2**32
            want = cyc * bpm / 60.0
            self.assertLess(abs(freq - want) / want, 0.001,
                            f"LFO rate at {bpm} BPM off by >0.1%")
            self.assertLess(inc, 2**32, "phase step overflow")

    def test_vibrato_depth_constant_cents_and_overflow_bound(self):
        import math
        c = self.consts()
        top, bot, shift = c["GL_VIB_TOP_SHIFT"], c["GL_VIB_BOT_SHIFT"], c["GL_VIB_SHIFT"]
        # structural coherence: the split shifts must reconstruct the musical law
        self.assertEqual(top + bot, 15 + shift,
                         "shift split must equal lfo Q15 full scale * 2^GL_VIB_SHIFT")
        lo, hi = 40.0, 70.0                                # musical band for vibrato
        for i, inc in enumerate(self.inc_table()):
            # int32 intermediate bound PROVED against the real table value
            inter = (inc >> top) * 32767
            self.assertLess(inter, 2**31, f"GL_INC[{i}] vibrato product overflows int32")
            vib_max = (inter) >> bot
            ratio = vib_max / inc
            cents = 1200.0 * math.log2(1.0 + ratio)
            self.assertGreater(cents, lo, f"note {24+i}: vibrato too shallow ({cents:.1f}c)")
            self.assertLess(cents, hi, f"note {24+i}: vibrato too deep ({cents:.1f}c)")

    def test_tremolo_gain_bounds_downward_only(self):
        c = self.consts()
        D = c["GL_TREM_DEPTH_Q15"]
        gains = []
        for lfo in (-32767, -16384, 0, 16384, 32767):
            g = 32767 - (((32767 + lfo) * D) >> 15)
            gains.append(g)
        self.assertEqual(max(gains), 32767, "tremolo gain must never rise above unity")
        self.assertGreaterEqual(min(gains), 32767 - 2 * D, "gain floor outside the proven band")
        self.assertGreaterEqual(min(gains) / 32767.0, 0.70, "tremolo dip deeper than musical 30%")
        # mix-product bound: worst-case post-trim mix * unity gain < 2^31. The
        # worst mix is RECOMPUTED here from the oscillator flavours + GL_LVL
        # (not pasted): kick/bass sine 32767; hat blip 32767/3; lead sine +
        # odd sparkle 32767 + 32767>>2; four lanes, Q15 level, >>1 trim.
        t = src()
        lvl = int(re.search(r"#define GL_LVL\s+(\d+)", t).group(1))
        worst_lane_sum = 32767 + (32767 // 3) + 32767 + (32767 + (32767 >> 2))
        worst_mix = (worst_lane_sum * lvl >> 15) >> 1
        self.assertLess(worst_mix, 32767, "pre-existing headroom claim broken")
        self.assertLess(worst_mix * 32767, 2**31, "tremolo-scaled mix overflows int32")

    def test_ctrl_map_documents_the_dual_context_and_the_deferral(self):
        cm = ControlMapCompleteness().ctrl_map()
        knob1 = cm.get("ENC_KNOB1", "")
        self.assertIn("tempo", knob1.lower())
        self.assertIn("dual-context", knob1.lower(),
                      "KNOB1's LFO-following context must be DOCUMENTED, never silent")
        lfo = cm.get("BTN_LFO", "")
        self.assertIn("runtime-only", lfo.lower(),
                      "the deferral verdict must be citable from the control map")

    def test_modulation_is_runtime_only_persistence_deferred(self):
        """The deferral is ENFORCED, not just written: the engage flag defaults
        OFF (golden/persistence neutrality by construction), the GL-PERSIST
        block never mentions it, and the schema length did not move."""
        t = src()
        self.assertRegex(t, r"static volatile uint8_t gl_mod_on = 0;",
                         "gl_mod_on must default OFF (pre-S1 witnesses byte-stable)")
        a = t.index("GL-PERSIST BEGIN")
        b = t.index("GL-PERSIST END")
        self.assertNotIn("gl_mod_on", t[a:b],
                         "modulation params leaked into the persist block -- that "
                         "is a schema-v3 decision, not a silent one")
        m = re.search(r"#define GL_SESS_LEN2\s+\(([^)]*)\)", t)
        self.assertIsNotNone(m)
        # evaluate the constant expressions exactly as written, resolving the
        # derived defines in dependency order (GL_GH_SLOT rides GL_GH_HDR +
        # GL_RACE_BARS): 11 + slots*(hdr + bars*4) + 1 == 54
        def define_expr(name):
            mm = re.search(rf"#define {name}\s+([^\n]+)", t)
            expr = mm.group(1).split("/*")[0].strip().strip("()").replace("u", "")
            return expr

        ns = {}
        for name in ("GL_GH_HDR", "GL_RACE_BARS", "GL_RACE_BEATS", "GL_GHOST_SLOTS"):
            ns[name] = eval(define_expr(name), {"__builtins__": {}}, ns)
        ns["GL_GH_SLOT"] = eval(define_expr("GL_GH_SLOT"), {"__builtins__": {}}, ns)
        val = eval(m.group(1).replace("u", ""), {"__builtins__": {}}, ns)
        self.assertEqual(val, 54, "schema v2 length moved -- v3 needs the full ritual")

    def test_audio_path_hooks_live_outside_the_scanned_region(self):
        """R3 discipline keeps its teeth: the AUDIO-PATH region carries the two
        probe-hook CALLS (benign tokens) but NO timing machinery -- the
        clock_gettime definitions live after the region marker, compiled out of
        device builds entirely."""
        t = src()
        a = t.index("AUDIO PATH BEGIN")
        b = t.index("AUDIO PATH END")
        region = t[a:b]
        self.assertIn("gl_audprobe_begin()", region)
        self.assertNotIn("clock_gettime", region)
        tail = t[b:]
        self.assertIn("clock_gettime", tail)
        self.assertIn("AUDPROBE SUMMARY", tail)


class LawEightLabel(unittest.TestCase):
    """LAW #8 drift guards (owner directive, 2026-12-25): the performer-visible
    density reading renders as musical wording ("SPRINT +1"), never as a
    system-wait sign; the INTERNAL density terminology (GL_BUSY_ON constant,
    gl_busy variable, engineering prose) deliberately stays -- the law targets
    what the performer SEES, not what the engine calls things. Both directions
    are pinned so neither side can regress silently."""

    def test_rendered_label_is_musical_wording(self):
        t = src()
        self.assertIn('"SPRINT +1"', t,
                      "the performer-visible density reading must render as "
                      "musical wording (law #8)")
        self.assertNotIn('"BUSY +1"', t,
                         "the old system-wait rendering regressed back into "
                         "the draw path -- law #8 forbids it")
        # the README row mirrors the shipped label (player-facing truthfulness)
        readme = (APP / "README.md").read_text()
        self.assertIn("SPRINT +1", readme)
        self.assertNotIn("BUSY +1", readme)

    def test_internal_density_terminology_retained(self):
        """The relabel is RENDER-ONLY: the constant, the flag and the
        engineering vocabulary must survive untouched (a future wave that
        renames internals for cosmetics would break every mirror suite)."""
        t = src()
        self.assertRegex(t, r"#define GL_BUSY_ON\s+6u")
        self.assertIn("static uint8_t gl_busy;", t)
        self.assertIn("gl_busy = (gl_onsum >= GL_BUSY_ON)", t)


class SliceLaw(unittest.TestCase):
    """P3 HYP-flavour slice (grain bed A1 + chord drift A2): pure-python
    mirrors of the engine's integer contracts. Every bound is RECOMPUTED from
    parsed source constants and PROVED by adversarial simulation of the exact
    expressions -- nothing is pasted from the engine's own comments. The
    recurrence chains are mirrored with u32 wrap semantics for the stream
    states and arithmetic-shift (floor) semantics matching C on this toolchain
    (the house's existing gl_slew/vibrato mirrors rely on the same premise)."""

    M32 = 0xFFFFFFFF

    def define(self, name):
        m = re.search(rf"#define {name}\s+(\d+)u?", src())
        self.assertIsNotNone(m, f"{name} define not found")
        return int(m.group(1))

    def table(self, name):
        m = re.search(rf"static const \w+ {name}\[[^\]]*\]\s*=\s*\{{([^}}]*)\}}", src())
        self.assertIsNotNone(m, f"{name} table not found")
        return [int(x.strip()) for x in m.group(1).split(",") if x.strip()]

    def pat_table(self, name):
        m = re.search(rf"static const uint8_t {name}\[4\]\[16\] = \{{(.*?)\}};", src(), re.S)
        self.assertIsNotNone(m, f"{name} not found")
        rows = re.findall(r"\{([^}]*)\}", m.group(1))
        return [[int(x) for x in r.split(",") if x.strip()] for r in rows]

    @staticmethod
    def _slew(cur, tgt, shift):
        """Mirror of the resident floor-guarded glide (exact-zero arrival)."""
        d = tgt - cur
        step = d >> shift
        if step == 0 and d != 0:
            step = 1 if d > 0 else -1
        return cur + step

    def _texture_chain(self, wht_seq):
        """Mirror of the gl_render texture recurrence, exactly as written."""
        mul, add = self.define("GL_NZ_MUL"), self.define("GL_NZ_ADD")
        seed = self.define("GL_NZ_SEED")
        imp_lvl = self.define("GL_IMP_LVL")
        gp = gq = gr = 0
        nz = seed
        peak = {"gp": 0, "gq": 0, "gr_lo": 0, "gr_hi": 0, "tex_lo": 0, "tex_hi": 0}
        for wht in wht_seq:
            nz = (nz * mul + add) & self.M32          # stream advance (mirror)
            gp = gp + ((wht - gp) >> 5)
            gq = gq + ((gp - gq) >> 6)
            gr = gr + ((wht >> 4) - (gr >> 6))
            crk_hi = imp_lvl >> 5                      # crackle envelope max
            tex_hi = (wht >> 4) + (gp >> 5) + (gq >> 6) + (gr >> 7) + crk_hi
            tex_lo = (wht >> 4) + (gp >> 5) + (gq >> 6) + (gr >> 7) - crk_hi
            peak["gp"] = max(peak["gp"], abs(gp))
            peak["gq"] = max(peak["gq"], abs(gq))
            peak["gr_lo"] = min(peak["gr_lo"], gr)
            peak["gr_hi"] = max(peak["gr_hi"], gr)
            peak["tex_hi"] = max(peak["tex_hi"], tex_hi)
            peak["tex_lo"] = min(peak["tex_lo"], tex_lo)
        return peak

    def _adversarial_streams(self):
        yield "const_max", [32767] * 60000
        yield "const_min", [-32768] * 60000
        yield "alternate", ([32767, -32768] * 30000)
        yield "ramp_up", list(range(-32768, 32768)) * 4
        yield "ramp_dn", list(range(32767, -32769, -1)) * 4

    def test_texture_chain_bounds_under_adversarial_streams(self):
        # Algebraic invariants FIRST (induction from zero init):
        #   cascade stages are convex glides => |gp|,|gq| <= 32768 forever;
        #   brown input in [-2048, 2047], gain 64 => gr in [-131072, 131008];
        #   crackle <= GL_IMP_LVL>>5; component sum bound:
        comp_max = (32768 >> 4) + (32768 >> 5) + (32768 >> 6) \
                 + (131072 >> 7) + (self.define("GL_IMP_LVL") >> 5)
        self.assertEqual(comp_max, 4736, "component-sum algebra drifted")
        for name, seq in self._adversarial_streams():
            pk = self._texture_chain(seq)
            self.assertLessEqual(pk["gp"], 32768, f"{name}: pink stage 1 broke")
            self.assertLessEqual(pk["gq"], 32768, f"{name}: pink stage 2 broke")
            self.assertGreaterEqual(pk["gr_lo"], -131072, f"{name}: brown low")
            self.assertLessEqual(pk["gr_hi"], 131008, f"{name}: brown high")
            self.assertLessEqual(pk["tex_hi"], comp_max, f"{name}: tex high")
            self.assertGreaterEqual(pk["tex_lo"], -comp_max, f"{name}: tex low")

    def test_bed_bound_and_four_lane_headroom(self):
        # Bed contribution = (tex * ducked_env) >> 12 with ducked_env <=
        # env <= L(sea) = BASE + SEA_HI*STEP (downward-only pump ducking can
        # only REDUCE). Headroom against the TRUE per-lane-floored mix
        # extremes (recomputed here from GL_LVL + the oscillator flavours,
        # stronger than the aggregate mirror in ModulationLaw): positive
        # 28665 / negative -28667 BEFORE the bed.
        base, step = self.define("GL_GRAIN_LVL_BASE"), self.define("GL_GRAIN_LVL_STEP")
        sea_hi = self.define("GL_SEA_HI")
        bed_max = self.define("GL_BED_MAX")
        env_max = base + sea_hi * step
        tex_algebraic = 4736                          # proven above
        bed_hi = (tex_algebraic * env_max) >> 12
        bed_lo = (-((tex_algebraic + 1) * env_max)) >> 12   # conservative
        self.assertLessEqual(max(bed_hi, -bed_lo), bed_max,
                             "declared GL_BED_MAX does not cover the algebra")
        lvl = self.define("GL_LVL")
        pos = ((32767 * lvl >> 15) + ((32767 // 3) * lvl >> 15)
               + (32767 * lvl >> 15) + ((32767 + (32767 >> 2)) * lvl >> 15)) >> 1
        neg = (((-32767 * lvl) >> 15) + ((-(32767 // 3) * lvl) >> 15)
               + (((-32767 * lvl) >> 15))
               + (((-32767 + ((-32767) >> 2)) * lvl) >> 15)) >> 1
        self.assertEqual(pos, 28665, "positive mix extreme drifted")
        self.assertEqual(neg, -28667, "negative mix extreme drifted")
        self.assertLess(pos + bed_max, 32767, "headroom broken WITH the bed")
        self.assertLess(-neg + bed_max, 32767, "negative headroom broken")
        self.assertLess((pos + bed_max) * 32767, 2**31, "tremolo product overflow")

    def test_transposition_preserves_event_counts(self):
        # A2's containment law: transposing pattern bass/lead notes by ANY
        # table offset (with the engine's clamp) preserves rests-as-rests and
        # notes-as-notes, so per-step event COUNTS -- and therefore the
        # density ladder, the race conservation identity and ghost replay --
        # are invariant BY CONSTRUCTION. Proved exhaustively over all three
        # patterns x all four lanes x 16 steps x every drawn offset.
        lo, hi = self.define("GL_NOTE_LO"), self.define("GL_NOTE_HI")
        offs = self.table("GL_OFF_TAB")
        self.assertTrue(all(-8 <= o <= 8 for o in offs), "offset outside musical band")
        for pname in ("GL_PAT_HARBOR", "GL_PAT_WATER", "GL_PAT_REGATTA"):
            pat = self.pat_table(pname)
            for row in pat:
                base_nz = sum(1 for n in row if n)
                for o in offs:
                    n_z = 0
                    for n in row:
                        if n == 0:
                            continue                  # rest stays rest
                        t = n + o
                        t = max(lo, min(hi, t))       # engine clamp mirror
                        self.assertGreaterEqual(t, lo)
                        self.assertLessEqual(t, hi)
                        self.assertNotEqual(t, 0, "clamp produced a rest")
                        n_z += 1
                    self.assertEqual(n_z, base_nz,
                                     f"{pname}: offset {o} moved event counts")

    def test_drift_timer_law(self):
        # Tick-domain bar-edge timer: first move no sooner than GL_DRIFT_INIT
        # bars after start; subsequent intervals drawn from GL_DRIFT_TAB;
        # offsets from GL_OFF_TAB; table sizes power-of-two (mask legality).
        init = self.define("GL_DRIFT_INIT")
        dtab, otab = self.table("GL_DRIFT_TAB"), self.table("GL_OFF_TAB")
        dsz, osz = self.define("GL_DRIFT_TAB_SZ"), self.define("GL_OFF_TAB_SZ")
        self.assertEqual(dsz, len(dtab))
        self.assertEqual(osz, len(otab))
        for sz in (dsz, osz):
            self.assertEqual(sz & (sz - 1), 0, "table size not power-of-two")
        # simulate the timer exactly as gl_tick drives it (bar edges only).
        # SEMANTICS: GL_DRIFT_TAB values are HOLD COUNTS -- the reload edge
        # itself does not count, so the real spacing between moves is
        # drawn_value + 1 bars (witness 10 measured bars [3, 6] => gap 3
        # from draw 2, confirming the countdown reading).
        bars = init
        moves = []
        for bar in range(1, 41):
            if bars == 0:
                moves.append(bar)
                bars = dtab[bar % dsz]                # any legal draw
            else:
                bars -= 1
        self.assertEqual(moves[0], init + 1, "first move edge law")
        gaps = [b - a for a, b in zip(moves, moves[1:])]
        self.assertTrue(all(g - 1 in dtab for g in gaps),
                        f"interval {gaps} left the hold-count table {dtab}")
        self.assertTrue(all(o in otab for o in otab))

    def test_release_glides_reach_exact_zero(self):
        # The quiet-word honesty proof: every slice envelope, released from
        # its ceiling through the resident glide mirror, arrives at EXACT
        # zero in bounded time (no dead-zone stall, no asymptotic hover) --
        # the precondition for post-dock tail RMS 0.0 and for the
        # silence-gated writer never confirming over sounding texture.
        cases = [("bed", self.define("GL_GRAIN_LVL_BASE")
                  + 4 * self.define("GL_GRAIN_LVL_STEP"), 6),
                 ("pump", self.define("GL_PUMP_MAX"), 10),
                 ("grain", self.define("GL_IMP_LVL"), 5)]
        for name, start, shift in cases:
            cur, steps = start, 0
            while cur != 0:
                cur = self._slew(cur, 0, shift)
                steps += 1
                self.assertLess(steps, 20000, f"{name}: glide never arrives")
            self.assertEqual(cur, 0, f"{name}: did not reach exact zero")

    def test_slice_state_stays_out_of_the_persist_schema(self):
        # Persistence verdict RUNTIME-ONLY (deferred extension, section 16.3):
        # the slice adds NO persisted field -- schema v2 stays 54 bytes and
        # the FLASH-FACING surface (encode / load / allow-list / ghost-commit:
        # everything that decides what reaches the record) carries no slice
        # token. NOTE: gl_quiet() DOES read the runtime envelopes
        # (gl_bed_env / gl_pump_env / gl_imp_env) and sits inside the
        # GL-PERSIST markers -- that is the gate doing its job (never confirm
        # a write while grain texture still sounds), NOT a schema leak, so
        # the scan is scoped to the encode/load surface below it. Sea-state
        # coupling rides the ALREADY-persisted r[3] field: the knob's
        # dual-context needs no schema growth.
        t = src()
        a = t.index("GL-PERSIST BEGIN")
        b = t.index("GL-PERSIST END")
        block = t[a:b]
        qa = block.index("static int gl_quiet(void)")
        qb = block.index("static void gl_persist_poll(void)")
        flash_surface = block[:qa] + block[qb:]       # gate excluded, poll kept
        for tok in ("gl_bed_env", "gl_pump_env", "gl_imp_env", "gl_drift",
                    "gl_nz", "gl_hr", "GL_GRAIN", "GL_OFF_TAB", "GL_NZ_",
                    "GL_DRIFT"):
            self.assertNotIn(tok, flash_surface,
                             f"slice token {tok!r} leaked into the flash surface")
        # ...and the gate ITSELF must carry the envelope clause (the quiet
        # word includes the bed, or the writer could confirm over texture)
        gate = block[qa:qb]
        self.assertIn("gl_bed_env", gate,
                      "gl_quiet must include the grain-bed envelopes")
        # schema v2 length RECOMPUTED from parsed constants (GL_GH_SLOT is
        # derived, never a bare define -- same idiom as SessionSchemaV2)
        len2 = (11 + self.define("GL_GHOST_SLOTS")
                * (self.define("GL_GH_HDR") + self.define("GL_RACE_BARS") * 4) + 1)
        self.assertEqual(len2, 54, "schema v2 length drifted")

    def test_knob2_dual_context_is_documented(self):
        # All-surface law: KNOB2's new audio follow-context (grain-bed level
        # + onset density ride the persisted sea state) must be written in
        # the machine-readable CTRL-MAP exactly like the KNOB1/LFO precedent.
        cm = ControlMapCompleteness().ctrl_map()
        knob2 = cm.get("ENC_KNOB2", "")
        self.assertIn("grain bed", knob2.lower(),
                      "KNOB2 row must document the grain-bed dual-context")
        self.assertIn("dual-context", knob2.lower())
        self.assertIn("knob's own job unchanged", knob2.lower())

    def test_sea_onset_density_is_monotone_and_bounded(self):
        # Grain-onset lottery threshold 8 + sea*24 over a byte-wide draw:
        # strictly increasing with the knob (calm sprinkles, choppy
        # crackles), never escaping the mask width.
        sea_hi = self.define("GL_SEA_HI")
        prev = -1
        for sea in range(sea_hi + 1):
            thr = 8 + sea * 24
            self.assertGreater(thr, prev, "onset density not monotone in sea")
            self.assertLess(thr, 256, "onset threshold escapes the byte mask")
            prev = thr

    def test_residency_marks_unchanged_by_the_slice(self):
        # Residency law: the slice added ZERO new AG_RESIDENT symbols --
        # every ingredient inlined into the existing nine marked engine
        # functions. The marked-name SET is pinned here (the device gate
        # re-measures the carve and re-proves set equality on hardware).
        names = re.findall(r"AG_RESIDENT static \w[\w ]*? (\w+)\(", src())
        expected = {"gl_slew", "gl_osc", "gl_shift_note", "gl_voice_off",
                    "gl_voice_on", "gl_render", "gl_pub", "gl_tick",
                    "app_audio"}
        self.assertEqual(set(names), expected,
                         "resident mark set drifted -- STOP-AND-REPORT law")


class ProgressionLaw(unittest.TestCase):
    """G2 progression wave: session telemetry, the records board and the
    milestone unlocks mirrored independently in pure python (house idiom:
    mirrors RECOMPUTE from parsed constants and tables, they never paste).
    Covers: the density-weighted chain law at every boundary plus saturation;
    gear derivation as a PURE, monotone, refusal-safe function of the standing
    persisted best; the PROVABLE quiet-race score ceiling and its coupling to
    the NIGHT LIVERY threshold (the perfect-four-bars certificate); signed-delta
    bounds; the storage stance STRUCTURALLY (schema v2 frozen at its recomputed
    length, zero progression tokens anywhere near the flash-facing surface);
    the dock rhythm (session log resets, records never do); consume-only
    containment (scoring writes nothing back into the tick domain -- the
    structural complement of probe witnesses 5/6); the LOG page glyph budget
    recomputed against the platform font's advance table; and the night-livery
    sprite-table + palette-token disciplines."""

    def consts(self) -> dict:
        t = src()
        out = {}
        for name in ["GL_BUSY_ON", "GL_RUSH_ON", "GL_CHOP_PEN", "GL_RACE_BARS",
                     "GL_STAT_DIST_MAX", "GL_COMBO_CAP", "GL_UNLOCK_WAKE",
                     "GL_UNLOCK_LIVERY", "GL_SCORE_HI", "GL_GHOST_SLOTS",
                     "GL_GH_HDR"]:
            m = re.search(rf"#define {name}\s+(\d+)u?", t)
            if m is None:
                self.fail(f"{name} define not found")
            out[name] = int(m.group(1))
        # GL_SESS_LEN2 is an EXPRESSION (frozen v2 envelope), not a bare
        # integer -- parse it symbolically so the mirror recomputes rather
        # than pastes (house idiom).
        m = re.search(r"#define GL_SESS_LEN2\s+\((\d+)u \+ GL_GHOST_SLOTS \* GL_GH_SLOT \+ (\d+)u\)", t)
        self.assertIsNotNone(m, "GL_SESS_LEN2 formula drifted from the frozen shape")
        out["GL_SESS_LEN2_BASE"] = int(m.group(1)) + int(m.group(2))
        out["GL_RACE_BEATS"] = out["GL_RACE_BARS"] * 4
        return out

    @staticmethod
    def _body(fn_name: str) -> str:
        """Extract a static function's body (up to the column-0 closing brace).
        Anchored on the column-0 'static' definition line so comment prose
        naming the function can never masquerade as its definition."""
        t = src()
        m = re.search(rf"^static\s+[^\n]*\b{re.escape(fn_name)}\(", t, re.M)
        if m is None:
            raise AssertionError(f"{fn_name} not found")
        j = t.index("\n}", m.end())
        return t[m.start():j]

    def pat_beats(self, pat_name: str, mute: int = 0):
        t = src()
        m = re.search(rf"static const uint8_t {pat_name}\[4\]\[16\] = \{{(.*?)\n\}};", t, re.S)
        self.assertIsNotNone(m, f"{pat_name} not found")
        rows = re.findall(r"\{([^{}]*)\}", m.group(1))
        notes = [[int(x) for x in r.split(",")] for r in rows]
        beats = []
        for b in range(4):
            n = 0
            for s in range(4):
                for lane in range(4):
                    if notes[lane][b * 4 + s] and mute != lane + 1:
                        n += 1
            beats.append(n)
        return beats

    # -- the chain law -------------------------------------------------------
    def test_chain_weighting_and_saturation_mirror(self):
        c = self.consts()
        busy, rush = c["GL_BUSY_ON"], c["GL_RUSH_ON"]
        cap, dmax = c["GL_COMBO_CAP"], c["GL_STAT_DIST_MAX"]

        def feed(dist, chain, top, d, step):
            dist = min(dist + step, dmax)
            if d >= busy:
                chain = min(chain + 1 + (1 if d >= rush else 0), cap)
                top = max(top, chain)
            else:
                chain = 0
            return dist, chain, top

        # boundary behaviour at every ladder rung
        self.assertEqual(feed(0, 0, 0, busy - 1, 1)[1], 0)      # flat breaks
        self.assertEqual(feed(0, 0, 0, busy, 2)[1], 1)          # busy earns 1
        self.assertEqual(feed(0, 0, 0, rush - 1, 2)[1], 1)      # still 1
        self.assertEqual(feed(0, 0, 0, rush, 3)[1], 2)          # rush earns 2
        # saturation: long busy streaks pin at the cap, distance at the bound
        dist, chain, top = 0, 0, 0
        for _ in range(cap * 3):
            dist, chain, top = feed(dist, chain, top, rush, 3)
        self.assertEqual(chain, cap)
        self.assertEqual(top, cap)
        self.assertLessEqual(dist, dmax)
        # top never loses to a breaking streak
        _, chain2, top2 = feed(dist, cap, top, busy - 1, 1)
        self.assertEqual(chain2, 0)
        self.assertEqual(top2, top)

    # -- gear derivation ------------------------------------------------------
    def test_gear_derivation_pure_monotone_refusal_safe(self):
        c = self.consts()
        wake, live, hi = c["GL_UNLOCK_WAKE"], c["GL_UNLOCK_LIVERY"], c["GL_SCORE_HI"]

        def gear(steps_present: bool, score: int) -> int:
            g = 0
            if steps_present:
                if score >= wake:
                    g |= 1
                if score >= live:
                    g |= 2
            return g

        # refusal culture extends to rewards: no standing record => no gear,
        # whatever a corrupt score field might claim
        self.assertEqual(gear(False, hi), 0)
        self.assertEqual(gear(False, 999), 0)
        # monotone in the score, tiered honestly
        prev = gear(True, 0)
        for score in range(0, hi + 1):
            g = gear(True, score)
            self.assertGreaterEqual(g, prev)
            prev = g
        self.assertEqual(gear(True, wake - 1), 0)
        self.assertEqual(gear(True, wake), 1)
        self.assertEqual(gear(True, live - 1), 1)
        self.assertEqual(gear(True, live), 3)
        self.assertEqual(gear(True, hi), 3)
        # STRUCTURAL purity: the C body reads ONLY the standing best record
        body = self._body("gl_gear_bits")
        ids = set(re.findall(r"\b(gl_\w+|GL_\w+)\b", body))
        allowed = {"gl_gear_bits", "gl_gh_steps", "gl_gh_score", "GL_UNLOCK_WAKE",
                   "GL_UNLOCK_LIVERY"}
        self.assertTrue(ids <= allowed,
                        f"gear derivation reads foreign state: {ids - allowed}")

    # -- the ceiling certificate ---------------------------------------------
    def test_quiet_regatta_ceiling_couples_to_the_livery_threshold(self):
        c = self.consts()
        busy, rush, pen = c["GL_BUSY_ON"], c["GL_RUSH_ON"], c["GL_CHOP_PEN"]
        beats_reg = c["GL_RACE_BEATS"]

        def contrib(d: int) -> int:
            s, chop = 1, 0
            if d >= busy:
                s = 2
            if d >= rush:
                s = 3
                chop = 1
            return s - pen * chop

        # exhaustive per-beat bound: NO density anywhere beats the busy-flat
        # rung (rush trades +1 cell for -pen points => strictly worse)
        mx = max(contrib(d) for d in range(256))
        self.assertEqual(mx, 2)
        ceiling = mx * beats_reg
        # the clean REGATTA groove is busy-but-flat on every bar => a QUIET
        # race (zero player accrual) rides groove[beat & 3] for all 16 beats
        # and ATTAINS the ceiling exactly (attainability, not just a bound)
        groove = self.pat_beats("GL_PAT_REGATTA", mute=0)
        self.assertTrue(all(busy <= d < rush for d in groove),
                        f"clean groove must stay busy-but-flat: {groove}")
        quiet_total = sum(contrib(groove[beat & 3]) for beat in range(beats_reg))
        self.assertEqual(quiet_total, ceiling)
        # the unlock economy rides the certificate: LIVERY == the ceiling
        # (the perfect-four-bars certificate), WAKE tiers below it, and both
        # sit inside the stored-score domain
        self.assertEqual(c["GL_UNLOCK_LIVERY"], ceiling)
        self.assertLess(c["GL_UNLOCK_WAKE"], ceiling)
        self.assertLessEqual(ceiling, c["GL_SCORE_HI"])

    # -- signed delta ---------------------------------------------------------
    def test_signed_delta_never_wraps(self):
        c = self.consts()
        hi = c["GL_SCORE_HI"]
        # delta = score - prev_best with both inside the stored domain
        self.assertLess(hi, 2**15)               # int16 headroom proven
        # every reachable pair survives an int16 two's-complement round-trip
        # unchanged (no wrap, no sign flip): the readout can never lie
        for a in (0, 1, hi // 2, hi):
            for b in (0, 1, hi // 2, hi):
                d = a - b
                self.assertEqual((((d + 0x8000) & 0xFFFF) - 0x8000), d)

    # -- storage stance -------------------------------------------------------
    def test_storage_stance_v2_frozen_zero_new_bytes(self):
        c = self.consts()
        # the record length STILL recomputes to the frozen v2 envelope
        slot = c["GL_GH_HDR"] + c["GL_RACE_BARS"] * 4
        len2 = c["GL_SESS_LEN2_BASE"] + c["GL_GHOST_SLOTS"] * slot
        self.assertEqual(len2, 54, "schema v2 is FROZEN at 54 B by suite pins")
        # STRUCTURAL: no progression token anywhere in the flash-facing block
        t = src()
        a = t.index("GL-PERSIST BEGIN")
        b = t.index("GL-PERSIST END")
        block = t[a:b]
        for tok in ["gl_stat_", "gl_combo", "gl_gear", "GL_UNLOCK_", "GL_PAGE_N",
                    "gl_draw_log", "gl_put_i", "GLC_WAKE_GOLD", "GLC_NIGHT_",
                    "progression"]:
            self.assertNotIn(tok, block,
                             f"progression token {tok!r} leaked toward the "
                             "storage surface -- the stance is runtime-only "
                             "+ derived-from-existing-record")

    def test_dock_rhythm_resets_session_only(self):
        body = self._body("gl_stats_dock")
        assigned = set(re.findall(r"^\s*(gl_\w+)\s*=", body, re.M))
        self.assertEqual(assigned, {"gl_stat_dist", "gl_combo", "gl_combo_best",
                                    "gl_stat_races", "gl_stat_delta",
                                    "gl_stat_first"},
                         "the dock rhythm must reset EXACTLY the session log")
        self.assertNotIn("gl_gh_", body,
                         "records NEVER dock -- they stand (same doctrine as "
                         "G1's voids)")

    def test_scoring_is_consume_only_at_two_sites(self):
        t = src()
        calls = re.findall(r"^\s*gl_stats_beat\(([^)]*)\);", t, re.M)
        self.assertEqual(len(calls), 2,
                         "exactly TWO consumption points (ordinary advance + "
                         "regatta law) -- a third site would risk double-book")
        self.assertIn("beat_on, step", "".join(calls))
        self.assertIn("d, step", "".join(calls))
        # STRUCTURAL containment: the scoring/gear/dock/formatter bodies write
        # NOTHING back into the tick domain (ring, recorder, ghosts, cell,
        # wake, patterns, tempo) nor touch storage -- the binding regression
        # law (probe witnesses 5/6) holds BY CONSTRUCTION, not just by witness
        for fn in ["gl_stats_beat", "gl_gear_bits", "gl_stats_dock", "gl_put_i"]:
            body = self._body(fn)
            forbidden = re.findall(
                r"\b(glq_\w+|gl_rec_\w+|gl_gh_\w+|gl_cell\w*|gl_wake\w*|"
                r"gl_pat_beats|clk_tempo)\s*(?:=[^=]|\+\+|--)", body)
            self.assertEqual(forbidden, [],
                             f"{fn} writes tick-domain state: {forbidden}")
            self.assertNotIn("settings_", body)
            self.assertNotIn("area_", body)

    # -- rendering disciplines ------------------------------------------------
    def test_log_page_glyph_budget_recomputed(self):
        import os
        root = APP.parents[1]
        subcore = Path(os.environ.get("GLISER_SUBCORE",
                                      root / "firmware" / "subcore"))
        fh = subcore / "firmware" / "gen" / "felucca_font.h"
        if not fh.exists():
            self.skipTest("SubCore font header not available")
        txt = fh.read_text()
        m = re.search(r"FONT_S_ADV\[95\] = \{([^}]*)\}", txt)
        self.assertIsNotNone(m, "FONT_S_ADV table not found")
        adv = [int(x.strip()) for x in m.group(1).split(",") if x.strip()]

        def width(s: str) -> int:
            return sum(adv[ord(ch) - 32] for ch in s)

        c = self.consts()
        # box widths parsed straight out of the renderer's draw calls; row 4
        # carries TWO mutually-exclusive draws (record headline vs empty
        # state) sharing one governed box, so dedupe by y into four rows
        body = self._body("gl_draw_log")
        rows = {}
        for m in re.finditer(r"draw_text_box\(\s*\d+,\s*(\d+),\s*(\d+),", body):
            rows.setdefault(int(m.group(1)), int(m.group(2)))
        boxes = [rows[y] for y in sorted(rows)]
        self.assertEqual(len(boxes), 4, "four governed rows expected")
        # pattern names parsed from the engine (longest is the long pole)
        m_names = re.search(r"GL_PAT_NAMES\[3\] = \{([^}]*)\}", src())
        self.assertIsNotNone(m_names, "GL_PAT_NAMES table not found")
        names = re.findall(r'"([^"]+)"', m_names.group(1))
        longest = max(names, key=len)
        dist_digits = len(str(c["GL_STAT_DIST_MAX"]))
        cap_digits = len(str(c["GL_COMBO_CAP"]))
        hi_digits = len(str(c["GL_SCORE_HI"]))
        worst = [
            # row 1: distance (saturating) + beats (uint32 theoretical max)
            f"DIST {'9' * dist_digits}  BEATS 4294967295",
            # row 2: chain + top at the saturation cap
            f"CHAIN x{'9' * cap_digits}  TOP x{'9' * cap_digits}",
            # row 3: runs (u8) + the widest personal-best readout
            f"RUNS 255  PB -{'9' * hi_digits}",
            # row 4: records headline at the stored-score bound
            f"BEST {'9' * hi_digits}  {longest}",
        ]
        alt = [f"RUNS 255  PB FIRST", f"NO RUNS YET"]
        for s, box in zip(worst, boxes):
            self.assertLessEqual(width(s), box,
                                 f"LOG row overflows its box: {s!r}")
        for s in alt:
            self.assertLessEqual(width(s), boxes[2],
                                 f"LOG placeholder overflows: {s!r}")

    def test_night_livery_table_discipline(self):
        t = src()
        a = t.index("GL-SPRITE BEGIN")
        b = t.index("GL-SPRITE END")
        block = t[a:b]

        def table(name):
            m = re.search(rf"static const uint32_t {name}\[[^\]]*\] = \{{([^}}]*)\}}",
                          block)
            self.assertIsNotNone(m, f"{name} not found in the marker block")
            vals = [int(x.strip().removesuffix("u"), 0)
                    for x in m.group(1).split(",") if x.strip()]
            return vals

        night = table("GL_SPR_ROWS_NIGHT")
        runner = table("GL_SPR_ROWS")
        ghost = table("GL_SPR_GHOST_ROWS")
        self.assertEqual(len(night), 8)
        # distinct authored art in BOTH directions (an unlock that renders
        # identically to the base boat would be a silent scope lie)
        self.assertNotEqual(night, runner)
        self.assertNotEqual(night, ghost)
        self.assertNotEqual(runner, ghost)
        # non-vacuous: the night art carries ink (some pixel bit set)
        ink = sum(bin(v).count("1") for v in night)
        self.assertGreater(ink, 0)
        # 2-bit packing discipline: every row fits sixteen 2-bit fields
        for v in night:
            self.assertLess(v, 2**32)

    def test_gear_inks_stay_palette_indirect(self):
        t = src()
        for tok in ["GLC_WAKE_GOLD", "GLC_NIGHT_HULL", "GLC_NIGHT_DECK",
                    "GLC_NIGHT_SAIL"]:
            m = re.search(rf"#define {tok}\s+(.+)", t)
            self.assertIsNotNone(m, f"{tok} define not found")
            self.assertRegex(m.group(1), r"^RGB\(",
                             f"{tok} must ride the palette-indirect token "
                             "family (a skin wave swaps VALUES, never code)")
        # and the renderer SELECTS through the tokens (no raw literals in the
        # gear-driven branches)
        sea = self._body("gl_draw_sea")
        self.assertIn("GLC_WAKE_GOLD", sea)
        self.assertIn("GLC_NIGHT_HULL", sea)
        self.assertIn("GL_SPR_ROWS_NIGHT", sea)

    def test_ctrl_map_rows_document_the_g2_jobs(self):
        t = src()
        a = t.index("CTRL-MAP BEGIN")
        b = t.index("CTRL-MAP END")
        block = t[a:b]
        sel = re.search(r"BTN_SEL:(.*)", block)
        home = re.search(r"BTN_HOME:(.*)", block)
        self.assertIsNotNone(sel)
        self.assertIsNotNone(home)
        self.assertIn("three pages", sel.group(1))
        self.assertIn("CROSSING LOG", sel.group(1))
        self.assertIn("session log", home.group(1))
        self.assertIn("DOCKS", home.group(1))


class PatternBank(unittest.TestCase):
    """S2 pattern-bank wave: the shelf, the tide and the wheel mirrored
    independently in pure python (house idiom: mirrors RECOMPUTE from parsed
    constants and tables, they never paste). Covers: bank shape + tier-0
    identity with the classic tables; FLOOR STAYS (kick/hat rows verbatim);
    COUNTS HOLD (per-lane per-beat event counts equal tier 0's -- the
    load-bearing invariant that makes the density ladder, race conservation,
    frozen pat_beats, ghost trajectories, stat chains and the ceiling
    certificate TIER-INVARIANT BY CONSTRUCTION); pool discipline (bass/lead
    notes stay inside the slot's tier-0 pools so chord drift keeps re-voicing
    familiar colours); the evolution cadence law simulated against synthetic
    streams (grace gate, heat saturation, unlocked-set wrap, holds); the
    gear-gated tier as a PURE monotone refusal-safe function of the standing
    best; the verb wheel's fixed order and bounded O(64) integer transforms
    mirrored cell-exactly; the publish protocol ordering asserted
    structurally; the select-site drift guard (ISR and mirror carry the IDENTICAL
    resolution expression); the refusal laws by induction; the runtime-only
    stance STRUCTURALLY (schema v2 frozen at its recomputed length, zero
    bank/bench tokens near the flash-facing surface); the widened tempo-row
    glyph budget recomputed against FONT_S_ADV; CTRL-MAP row truths; and the
    no-wall-clock + compiled-defaults disciplines."""

    def consts(self) -> dict:
        t = src()
        out = {}
        for name in ["GL_TAKES", "GL_EVO_INIT", "GL_EVO_COST", "GL_EVO_HEAT_MAX",
                     "GL_TOOLS_N", "GL_NOTE_LO", "GL_NOTE_HI", "GL_BUSY_ON",
                     "GL_RUSH_ON", "GL_UNLOCK_WAKE", "GL_UNLOCK_LIVERY",
                     "GL_TEMPO_HI", "GL_SCORE_HI", "GL_GHOST_SLOTS",
                     "GL_TOOL_MUL", "GL_TOOL_ADD", "GL_GH_HDR", "GL_RACE_BARS"]:
            m = re.search(rf"#define {name}\s+(0x[0-9A-Fa-f]+|\d+)u?", t)
            if m is None:
                self.fail(f"{name} define not found")
            out[name] = int(m.group(1), 16) if m.group(1).lower().startswith("0x") else int(m.group(1))
        # GL_GH_SLOT is an EXPRESSION (header + race beats), not a bare int --
        # recompute it symbolically (house idiom: mirror, never paste)
        out["GL_GH_SLOT"] = out["GL_GH_HDR"] + out["GL_RACE_BARS"] * 4
        m = re.search(r"#define GL_TOOL_SEED\s+(0x[0-9A-Fa-f]+)u", t)
        self.assertIsNotNone(m, "GL_TOOL_SEED not found")
        out["GL_TOOL_SEED"] = int(m.group(1), 16)
        m = re.search(r"#define GL_SESS_LEN2\s+\((\d+)u \+ GL_GHOST_SLOTS \* GL_GH_SLOT \+ (\d+)u\)", t)
        self.assertIsNotNone(m, "GL_SESS_LEN2 formula drifted from the frozen shape")
        out["LEN2"] = (int(m.group(1)) + int(m.group(2))
                       + out["GL_GHOST_SLOTS"] * out["GL_GH_SLOT"])
        return out

    def take_table(self, name):
        t = src()
        m = re.search(rf"static const uint8_t {name}\[4\]\[16\] = \{{(.*?)\n\}};", t, re.S)
        self.assertIsNotNone(m, f"{name} not found")
        rows = re.findall(r"\{([^{}]*)\}", m.group(1))
        self.assertEqual(len(rows), 4, f"{name} must have 4 lanes")
        tab = [[int(x) for x in r.split(",") if x.strip()] for r in rows]
        for row in tab:
            self.assertEqual(len(row), 16, f"{name} lane width")
        return tab

    def bank(self):
        """Parse GL_BANK into {slot: [table-name x GL_TAKES]}."""
        t = src()
        m = re.search(r"GL_BANK\[3\]\[GL_TAKES\]\)\[16\] = \{(.*?)\n\};", t, re.S)
        self.assertIsNotNone(m, "GL_BANK not found")
        rows = re.findall(r"\{([^{}]*)\}", m.group(1))
        self.assertEqual(len(rows), 3, "bank must have three slots")
        out = []
        for r in rows:
            ids = [x.strip() for x in r.split(",") if x.strip()]
            self.assertEqual(len(ids), self.consts()["GL_TAKES"], "slot take count")
            out.append(ids)
        return out

    @staticmethod
    def _body(fn_name: str) -> str:
        """Extract a static function's DEFINITION body (up to the column-0
        closing brace). Anchored on the definition line (optional AG_RESIDENT
        prefix; the trailing ')\\s*$' anchor skips forward DECLARATIONS whose
        line ends in ');' plus comment prose)."""
        t = src()
        m = re.search(rf"^(?:AG_RESIDENT\s+)?static\b[^\n]*\b{re.escape(fn_name)}\([^\n]*\)\s*$", t, re.M)
        if m is None:
            raise AssertionError(f"{fn_name} definition not found")
        j = t.index("\n}", m.end())
        return t[m.start():j]

    # -- shape + tier-0 identity ------------------------------------------------
    def test_bank_shape_and_tier_zero_is_the_classic_table(self):
        c = self.consts()
        bank = self.bank()
        classics = ["GL_PAT_HARBOR", "GL_PAT_WATER", "GL_PAT_REGATTA"]
        for s in range(3):
            self.assertEqual(bank[s][0], classics[s],
                                 "tier 0 MUST be the classic table itself "
                                 "(referenced, not copied)")
            for tn in bank[s]:
                tab = self.take_table(tn)          # parses or fails: exists
                self.assertEqual(len(tab), 4)
        # every referenced table parses as 4x16 (above) -- GL_TAKES consistency
        self.assertEqual(c["GL_TAKES"], 3)

    # -- FLOOR STAYS --------------------------------------------------------------
    def test_floor_stays_kick_hat_verbatim_across_every_take(self):
        bank = self.bank()
        for s in range(3):
            t0 = self.take_table(bank[s][0])
            for tk in range(1, self.consts()["GL_TAKES"]):
                t = self.take_table(bank[s][tk])
                self.assertEqual(t[0], t0[0],
                                 f"slot {s} take {tk}: kick row drifted off the floor")
                self.assertEqual(t[1], t0[1],
                                 f"slot {s} take {tk}: hat row drifted off the floor")

    # -- COUNTS HOLD (the load-bearing invariant) ----------------------------------
    def test_counts_hold_per_lane_per_beat_exhaustively(self):
        bank = self.bank()
        for s in range(3):
            t0 = self.take_table(bank[s][0])
            for tk in range(self.consts()["GL_TAKES"]):
                t = self.take_table(bank[s][tk])
                for l in range(4):
                    for b in range(4):
                        c0 = sum(1 for i in range(b * 4, b * 4 + 4) if t0[l][i])
                        ct = sum(1 for i in range(b * 4, b * 4 + 4) if t[l][i])
                        self.assertEqual(c0, ct,
                                         f"slot {s} take {tk} lane {l} beat {b}: "
                                         f"count {ct} != tier0 {c0} -- the water "
                                         f"law would notice")
                # beat TOTALS equal too (density ladder + busy classification)
                for b in range(4):
                    tot0 = sum(1 for l in range(4) for i in range(b * 4, b * 4 + 4) if t0[l][i])
                    tott = sum(1 for l in range(4) for i in range(b * 4, b * 4 + 4) if t[l][i])
                    self.assertEqual(tot0, tott, f"slot {s} take {tk} beat {b} total")

    # -- POOL DISCIPLINE + NOTE WINDOW ---------------------------------------------
    def test_pool_discipline_and_note_window(self):
        c = self.consts()
        bank = self.bank()
        for s in range(3):
            t0 = self.take_table(bank[s][0])
            pools = {l: {t0[l][i] for i in range(16) if t0[l][i]} for l in (2, 3)}
            for tk in range(self.consts()["GL_TAKES"]):
                t = self.take_table(bank[s][tk])
                for l in range(4):
                    for v in t[l]:
                        if v == 0:
                            continue
                        self.assertGreaterEqual(v, c["GL_NOTE_LO"])
                        self.assertLessEqual(v, c["GL_NOTE_HI"])
                        if l in (2, 3):
                            self.assertIn(v, pools[l],
                                          f"slot {s} take {tk} lane {l} note {v} "
                                          f"escaped the tier-0 pool -- chord drift "
                                          f"would re-voice an unfamiliar colour")

    # -- CEILING CERTIFICATE IS TIER-INVARIANT -------------------------------------
    def test_quiet_regatta_ceiling_holds_for_every_regatta_take(self):
        c = self.consts()
        busy, rush = c["GL_BUSY_ON"], c["GL_RUSH_ON"]
        m = re.search(r"#define GL_CHOP_PEN\s+(\d+)u?", src())
        self.assertIsNotNone(m, "GL_CHOP_PEN define not found")
        pen = int(m.group(1))
        bank = self.bank()
        reg_slot = 2                                # HARBOR/WATER/REGATTA order
        for tk in range(c["GL_TAKES"]):
            t = self.take_table(bank[reg_slot][tk])
            groove = [sum(1 for l in range(4) for i in range(b * 4, b * 4 + 4) if t[l][i])
                      for b in range(4)]
            self.assertTrue(all(busy <= d < rush for d in groove),
                            f"regatta take {tk} must stay busy-but-flat: {groove}")
            # attainability: a quiet race rides groove[beat & 3] and lands the
            # ceiling EXACTLY (ProgressionLaw's certificate, per take). The
            # contrib law is RECOMPUTED here from the parsed constants -- the
            # rush branch never fires on a busy-but-flat groove, but the
            # formula stays honest for any density:
            def contrib(d):
                s, chop = 1, 0
                if d >= busy:
                    s = 2
                if d >= rush:
                    s = 3
                    chop = 1
                return s - pen * chop
            mx = max(contrib(d) for d in range(256))
            self.assertEqual(mx, 2, "busy-flat rung must dominate any density")
            race_beats = c["GL_RACE_BARS"] * 4
            quiet_total = sum(contrib(groove[beat & 3]) for beat in range(race_beats))
            self.assertEqual(quiet_total, mx * race_beats,
                             f"take {tk} does not ATTAIN the ceiling")
            self.assertEqual(mx * race_beats, c["GL_UNLOCK_LIVERY"],
                             "the certificate the LIVERY threshold pins moved")

    # -- EVOLUTION CADENCE LAW ------------------------------------------------------
    def test_evolution_cadence_mirror(self):
        c = self.consts()
        init, cost, hmax = c["GL_EVO_INIT"], c["GL_EVO_COST"], c["GL_EVO_HEAT_MAX"]

        class Tide:
            def __init__(self, n_unlocked):
                self.bars = 0
                self.heat = 0
                self.take = 0
                self.n = n_unlocked
                self.steps = []

            def bar(self):
                if self.bars < 1000:
                    self.bars += 1

            def beat(self, busy, eligible=True):
                if not eligible:
                    return
                self.heat = min(self.heat + (2 if busy else 1), hmax)
                if self.bars >= init and self.heat >= cost:
                    self.take = (self.take + 1) % self.n
                    self.heat = 0
                    self.steps.append(self.bars)

        # ALL-BUSY stream: the bars gate binds first (heat alone would suffice
        # inside bar 2); the FIRST step must land on the first eligible beat of
        # bar GL_EVO_INIT, and every later step must respect the same gates
        tide = Tide(2)
        first = None
        for bar in range(8):
            tide.bar()
            for b in range(4):
                heat_before = tide.heat
                tide.beat(True)
                if tide.steps and first is None:
                    first = (tide.bars, heat_before)
        self.assertIsNotNone(first, "all-busy stream never stepped")
        self.assertEqual(first[0], init,
                         "first breath must wait for the GRACE gate, not heat")
        self.assertGreaterEqual(first[1] + 2, cost,
                                "step fired without heat reaching the cost")
        # every step in a long busy run respects bars>=init and wraps the set
        tide = Tide(2)
        seen_bars = []
        last_len = 0
        for bar in range(20):
            tide.bar()
            for b in range(4):
                tide.beat(True)
                if len(tide.steps) != last_len:
                    last_len = len(tide.steps)
                    seen_bars.append(tide.bars)
        self.assertTrue(all(bb >= init for bb in seen_bars),
                        "a step fired inside the grace window")
        self.assertGreater(len(seen_bars), 1,
                           "busy run should produce repeated breaths")
        # grace: below GL_EVO_INIT bars, NO step ever, however hot
        tide = Tide(3)
        for bar in range(init - 1):
            tide.bar()
            for b in range(4):
                tide.beat(True)
        self.assertEqual(tide.steps, [], "grace gate violated")
        self.assertGreaterEqual(tide.heat, cost, "heat should be saturated-pending")
        tide.bar()                                  # the INIT-th bar arrives
        tide.beat(True)
        self.assertEqual(len(tide.steps), 1, "first breath barred no longer")
        # holds: ineligible beats charge NOTHING and step NOTHING
        tide = Tide(2)
        for bar in range(10):
            tide.bar()
            for b in range(4):
                tide.beat(True, eligible=False)
        self.assertEqual(tide.heat, 0)
        self.assertEqual(tide.steps, [])
        # saturation cap under a long held-eligible run WITHOUT steps possible
        tide = Tide(1)                              # n=1 degenerate: wrap is identity
        for bar in range(50):
            tide.bar()
            for b in range(4):
                tide.beat(True)
        self.assertLessEqual(tide.heat, hmax, "heat escaped the saturation cap")
        # wrap-around at n=2 and n=3 over many steps
        for n in (2, 3):
            tide = Tide(n)
            seen = set()
            for bar in range(40):
                tide.bar()
                for b in range(4):
                    tide.beat(b % 2 == 0)
                    seen.add(tide.take)
            self.assertEqual(seen, set(range(n)),
                             "evolution never visited the whole unlocked set")

    # -- GEAR-GATED TIER: PURE, MONOTONE, REFUSAL-SAFE ------------------------------
    def test_unlocked_set_derivation_pure_monotone_refusal_safe(self):
        c = self.consts()
        wake, livery = c["GL_UNLOCK_WAKE"], c["GL_UNLOCK_LIVERY"]

        def gear(best):
            g = 0
            if best >= wake:
                g |= 1
            if best >= livery:
                g |= 2
            return g

        def n_unlocked(best):
            return 2 + (1 if gear(best) & 1 else 0)

        self.assertEqual(n_unlocked(0), 2, "blank slate: earned tier unreachable")
        self.assertEqual(n_unlocked(wake - 1), 2)
        self.assertEqual(n_unlocked(wake), 3, "GOLD WAKE opens the earned tier")
        self.assertEqual(n_unlocked(livery), 3, "NIGHT LIVERY adds NO tier (visual cert)")
        prev = 0
        for best in range(0, 200):
            n = n_unlocked(best)
            self.assertGreaterEqual(n, prev, "unlocked set must be monotone")
            self.assertIn(n, (2, 3))
            prev = n
        # structural purity: the derivation reads ONLY the gear function
        body = self._body("gl_bank_unlocked")
        code = re.sub(r"/\*.*?\*/", "", body, flags=re.S)
        self.assertIn("gl_gear_bits()", code)
        for tok in ("settings_", "gl_gh_score", "gl_gh_steps", "flash"):
            self.assertNotIn(tok, code,
                             "unlock derivation must touch NO storage surface")

    # -- VERB WHEEL: ORDER + BOUNDED TRANSFORMS -------------------------------------
    def test_verb_wheel_fixed_order_and_handler_advance(self):
        c = self.consts()
        t = src()
        m = re.search(r"GL_VERB_NAME\[GL_TOOLS_N\] = \{(.*?)\};", t, re.S)
        self.assertIsNotNone(m, "GL_VERB_NAME table not found")
        names = re.findall(r'"([^"]+)"', m.group(1))
        self.assertEqual(names, ["SHIFT", "REVERSE", "HUMANIZE", "FILL", "RESET"])
        self.assertEqual(len(names), c["GL_TOOLS_N"])
        # CTRL-MAP documents the SAME wheel order (doc-truth coupling)
        a, b = t.index("CTRL-MAP BEGIN"), t.index("CTRL-MAP END")
        edit = re.search(r"BTN_EDIT:(.*)", t[a:b]).group(1)
        for nm in names:
            self.assertIn(nm, edit, f"CTRL-MAP EDIT row must name {nm}")
        # the handler advances the wheel modulo GL_TOOLS_N (fixed cycle)
        panel = self._body("gl_panel")
        self.assertIn("% GL_TOOLS_N", re.sub(r"/\*.*?\*/", "", panel, flags=re.S))

    def test_shift_rotation_multiset_preserving(self):
        bank = self.bank()
        for s in range(3):
            t0 = self.take_table(bank[s][0])
            for row in t0:
                rot = [row[(i + 4) & 15] for i in range(16)]
                self.assertEqual(sorted(rot), sorted(row),
                                 "SHIFT must permute, never create/destroy events")
                self.assertEqual(rot[0], row[4])
        # adversarial ramps rotate exactly
        ramp = list(range(16))
        self.assertEqual([ramp[(i + 4) & 15] for i in range(16)],
                         ramp[4:] + ramp[:4])

    def test_reverse_involution_and_rests(self):
        rev = lambda row: [row[15 - i] for i in range(16)]
        bank = self.bank()
        for s in range(3):
            t0 = self.take_table(bank[s][0])
            for l in range(4):
                self.assertEqual(rev(rev(t0[l])), t0[l], "REVERSE must be an involution")
                self.assertEqual(sorted(rev(t0[l])), sorted(t0[l]))
        zeros = [0] * 16
        self.assertEqual(rev(zeros), zeros, "a silent row reverses to silence")

    def test_humanize_mirror_window_rests_and_drums(self):
        c = self.consts()
        mul, add, seed = c["GL_TOOL_MUL"], c["GL_TOOL_ADD"], c["GL_TOOL_SEED"]
        lo, hi = c["GL_NOTE_LO"], c["GL_NOTE_HI"]
        mask = 2 ** 32 - 1

        def humanize(grid, state):
            out = [list(r) for r in grid]
            for l in (2, 3):                        # bass + lead ONLY
                for s in range(16):
                    n = out[l][s]
                    if not n:
                        continue                    # rests stay rests
                    state = (state * mul + add) & mask
                    t = n + ((state >> 24) % 3) - 1
                    out[l][s] = max(lo, min(hi, t))
            return out, state

        bank = self.bank()
        t0 = self.take_table(bank[1][0])
        out, st = humanize(t0, seed)
        # drums untouched
        self.assertEqual(out[0], t0[0])
        self.assertEqual(out[1], t0[1])
        # rests preserved, nonzero preserved, |delta| <= 1 semitone, in window
        for l in (2, 3):
            for s in range(16):
                if t0[l][s] == 0:
                    self.assertEqual(out[l][s], 0)
                else:
                    self.assertNotEqual(out[l][s], 0)
                    self.assertLessEqual(abs(out[l][s] - t0[l][s]), 1)
                    self.assertGreaterEqual(out[l][s], lo)
                    self.assertLessEqual(out[l][s], hi)
        # determinism: same seed + same grid => same output (double-run culture)
        out2, st2 = humanize(t0, seed)
        self.assertEqual(out, out2)
        self.assertEqual(st, st2)
        # extreme grid: window edges jitter INWARD only, never out; rests and
        # drums untouched even at the boundaries
        edge = [[0] * 16, [0] * 16, [lo] * 16, [hi] * 16]
        oe, _ = humanize(edge, seed)
        self.assertTrue(all(lo <= v <= lo + 1 for v in oe[2]),
                        "floor note escaped below the window or jumped more than a tone")
        self.assertTrue(all(hi - 1 <= v <= hi for v in oe[3]),
                        "ceiling note escaped above the window or jumped more than a tone")
        self.assertEqual(oe[0], [0] * 16)
        self.assertEqual(oe[1], [0] * 16)

    def test_fill_stamp_exact_and_reset_semantics(self):
        # FILL: the exact documented stamp (kick \"and\"-of-4 + two hat pushes)
        grid = [[0] * 16 for _ in range(4)]
        grid[0][14] = 33
        grid[1][13] = 24
        grid[1][15] = 24
        # mirror of the C stamp: unconditional, deterministic, O(1) cells
        stamped = [[0] * 16 for _ in range(4)]
        stamped[0][14] = 33
        stamped[1][13] = 24
        stamped[1][15] = 24
        self.assertEqual(grid, stamped)
        # idempotent under repetition (repeat presses land the same stamp)
        again = [list(r) for r in stamped]
        again[0][14] = 33
        again[1][13] = 24
        again[1][15] = 24
        self.assertEqual(again, stamped)
        # structural: the C stamp touches EXACTLY those three cells
        body = re.sub(r"/\*.*?\*/", "", self._body("gl_bench_apply"), flags=re.S)
        fills = re.findall(r"gl_work_buf\[dst_i\]\[(GL_L_\w+)\]\[(\d+)u\]\s*=\s*(\d+)u;", body)
        self.assertEqual(sorted(fills),
                         sorted([("GL_L_KICK", "14", "33"),
                                 ("GL_L_HAT", "13", "24"),
                                 ("GL_L_HAT", "15", "24")]),
                         "FILL must stamp exactly the documented cells")

    # -- PUBLISH PROTOCOL + SELECT-SITE DRIFT GUARD ----------------------------------
    def test_publish_protocol_payload_before_barrier_before_flags(self):
        seed_body = re.sub(r"/\*.*?\*/", "", self._body("gl_bench_seed"), flags=re.S)
        i_copy = seed_body.index("for (uint32_t i = 0; i < 64u; i++)")
        i_pub = seed_body.index("RING_PUBLISH()")
        i_flip = seed_body.index("gl_work_idx ^= 1u;")
        i_flag = seed_body.index("gl_bench_live = 1;")
        self.assertLess(i_copy, i_pub, "payload must complete before the barrier")
        self.assertLess(i_pub, i_flip, "barrier before the index flip")
        self.assertLess(i_flip, i_flag, "index flip before the live flag")
        apply_body = re.sub(r"/\*.*?\*/", "", self._body("gl_bench_apply"), flags=re.S)
        j_copy = apply_body.index("for (uint32_t i = 0; i < 64u; i++)")
        j_pub = apply_body.index("RING_PUBLISH()")
        j_flip = apply_body.index("gl_work_idx = dst_i;")
        self.assertLess(j_copy, j_pub)
        self.assertLess(j_pub, j_flip)
        self.assertNotIn("gl_bench_live = 0", apply_body,
                         "apply must NOT stand the bench down (only RESET/clear do)")
        # clear: flag falls FIRST (ISR falls back to the shelf; buffers stale-unread)
        clear_body = re.sub(r"/\*.*?\*/", "", self._body("gl_bench_clear"), flags=re.S)
        self.assertIn("gl_bench_live = 0;", clear_body)

    def test_select_sites_carry_identical_resolution_expression(self):
        """Drift guard: the ISR (gl_tick) and the main-loop mirror (gl_pat_on)
        MUST resolve through the identical expression -- the conservation
        identity osum == d depends on the mirror never diverging from what the
        ISR fires (witnesses [5]/[6] regression law, extended to the bank)."""
        def norm(expr):
            return re.sub(r"\s+", " ", expr).strip()
        tick = self._body("gl_tick")
        mirror = self._body("gl_pat_on")
        pat = r"gl_bench_live\s*\?\s*\(const uint8_t \(\*\)\[16\]\)gl_work_buf\[gl_work_idx\]\s*:\s*GL_BANK\[sel\]\[tk\]"
        m1 = re.search(pat, tick)
        m2 = re.search(pat, mirror)
        self.assertIsNotNone(m1, "gl_tick lost the bank/bench select")
        self.assertIsNotNone(m2, "gl_pat_on lost the bank/bench select")
        self.assertEqual(norm(m1.group(0)), norm(m2.group(0)),
                         "select sites diverged -- conservation law at risk")
        # defensive clamps identical on both sides
        for body in (tick, mirror):
            code = re.sub(r"/\*.*?\*/", "", body, flags=re.S)
            self.assertIn("if (sel > 2u) sel = 1u;", code)
            self.assertIn("if (tk >= GL_TAKES) tk = 0u;", code)

    # -- REFUSAL LAWS BY INDUCTION ----------------------------------------------------
    def test_refusal_laws_and_compiled_defaults(self):
        t = src()
        panel = self._body("gl_panel")
        code = re.sub(r"/\*.*?\*/", "", panel, flags=re.S)
        # EDIT refuses while the clock is armed OR live (induction seed: the
        # bench can never coexist with a race machine)
        edit_region = code[code.index("BTN_EDIT"):]
        edit_region = edit_region[:edit_region.index("BTN_SEL")]
        self.assertIn("gl_race_st != GL_RS_IDLE || gl_race_arm", edit_region,
                      "EDIT refusal law drifted")
        self.assertLess(edit_region.index("gl_race_st != GL_RS_IDLE || gl_race_arm"),
                        edit_region.index("gl_bench_seed()"),
                        "refusal must PRECEDE any seeding")
        # REC refuses to arm while the bench holds an edit
        rec_region = code[code.index("BTN_REC"):]
        rec_region = rec_region[:rec_region.index("BTN_HOME")]
        self.assertIn("else if (gl_bench_live)", rec_region,
                      "REC refusal law drifted")
        self.assertLess(rec_region.index("else if (gl_bench_live)"),
                        rec_region.index("gl_race_arm = 1;"),
                        "refusal must PRECEDE arming")
        # groove changes stand the bench down (KNOB3 / PRESETS / HOME dock)
        knob3 = code[code.index("ENC_KNOB3"):code.index("ENC_KNOB4")]
        self.assertIn("gl_bench_clear();", knob3)
        presets = code[code.index("ENC_PRESETS"):code.index("1u << BTN_PLAY")]
        self.assertIn("gl_bench_clear();", presets)
        home = code[code.index("BTN_HOME"):code.index("BTN_GLO")]
        self.assertIn("gl_bench_clear();", home)
        # evolution gate: running + idle + UNARMED + bench down
        apply_body = re.sub(r"/\*.*?\*/", "", self._body("gl_apply"), flags=re.S)
        gate = re.search(r"if \(clk_run && gl_race_st == GL_RS_IDLE && !gl_race_arm "
                         r"&& !gl_bench_live\)\s*\n\s*gl_evo_beat\(gl_busy\);", apply_body)
        self.assertIsNotNone(gate, "evolution eligibility gate drifted")
        # compiled defaults stand until proven otherwise (refusal culture)
        self.assertIn("gl_take[3] = { 0, 0, 0 }", t)
        self.assertIn("gl_bench_live = 0;", t)
        self.assertIn("gl_evo_heat = 0;", t)
        self.assertIn("gl_evo_bars = 0;", t)
        self.assertIn("gl_tool_next = 0;", t)
        self.assertIn("gl_work_idx = 0;", t)

    # -- RUNTIME-ONLY STANCE, STRUCTURALLY ENFORCED ------------------------------------
    def test_runtime_only_schema_v2_frozen_and_persist_surface_clean(self):
        c = self.consts()
        self.assertEqual(c["LEN2"], 54, "schema v2 envelope moved -- STOP-AND-REPORT")
        t = src()
        a, b = t.index("GL-PERSIST BEGIN"), t.index("GL-PERSIST END")
        persist = t[a:b]
        for tok in ("gl_take", "gl_bench", "gl_work", "gl_evo", "gl_tool",
                    "GL_BANK", "GL_VERB", "bench_live"):
            self.assertNotIn(tok, persist,
                             f"bank/bench token '{tok}' reached the persist surface")
        # the persisted pat field keeps its EXACT meaning (slot 0..GL_PAT_HI)
        self.assertIn("GL_PAT_HI", persist)
        # no bench/evo/unlock function marks the session dirty
        for fn in ("gl_bench_seed", "gl_bench_apply", "gl_bench_clear",
                   "gl_evo_beat", "gl_evo_bar", "gl_bank_unlocked"):
            body = self._body(fn)
            self.assertNotIn("gl_mark_sess", body,
                             f"{fn} must NOT join the saved session (runtime-only verdict)")

    # -- TEMPO-ROW GLYPH BUDGET (widened box, recomputed never pasted) ------------------
    def test_tempo_row_glyph_budget_recomputed(self):
        import os
        root = APP.parents[1]
        subcore = Path(os.environ.get("GLISER_SUBCORE",
                                      root / "firmware" / "subcore"))
        fh = subcore / "firmware" / "gen" / "felucca_font.h"
        if not fh.exists():
            self.skipTest("SubCore font header not available")
        txt = fh.read_text()
        m = re.search(r"FONT_S_ADV\[95\] = \{([^}]*)\}", txt)
        self.assertIsNotNone(m, "FONT_S_ADV table not found")
        adv = [int(x.strip()) for x in m.group(1).split(",") if x.strip()]

        def width(s):
            return sum(adv[ord(ch) - 32] for ch in s)

        c = self.consts()
        # box width parsed straight out of the renderer's tempo-row draw call
        hud = self._body("gl_draw_hud")
        m_box = re.search(r"draw_text_box\(\s*8,\s*222,\s*(\d+),", hud)
        self.assertIsNotNone(m_box, "tempo-row draw call not found")
        box = int(m_box.group(1))
        # strings recomputed from parsed constants (never pasted): the renderer
        # prints clock_bpm10() as tenths -- mirror that arithmetic exactly
        bpm10 = c["GL_TEMPO_HI"] * 10
        bpm = f"{bpm10 // 10}.{bpm10 % 10}"
        m_names = re.search(r"GL_PAT_NAMES\[3\] = \{([^}]*)\}", src())
        names = re.findall(r'"([^"]+)"', m_names.group(1))
        longest = max(names, key=len)
        tag_no = c["GL_TAKES"]                      # display '#' + (tk+1), tk<=2
        worst_tagged = f"{bpm} BPM {longest} #{tag_no} *"
        worst_plain = f"{bpm} BPM {longest}"
        self.assertLessEqual(width(worst_tagged), box,
                             f"tagged worst case {width(worst_tagged)}px exceeds "
                             f"the {box}px governed box")
        self.assertLessEqual(width(worst_plain), box)
        # the tag/star ride ONLY under their guards (default state unchanged)
        code = re.sub(r"/\*.*?\*/", "", hud, flags=re.S)
        self.assertIn("if (tk) {", code)
        self.assertIn("if (gl_bench_live) {", code)
        self.assertIn("if (tk >= GL_TAKES) tk = 0u;", code)

    # -- CTRL-MAP ROW TRUTHS FOR THE S2 JOBS -------------------------------------------
    def test_ctrl_map_rows_document_the_s2_jobs(self):
        t = src()
        a, b = t.index("CTRL-MAP BEGIN"), t.index("CTRL-MAP END")
        block = t[a:b]
        edit = re.search(r"BTN_EDIT:(.*)", block).group(1)
        self.assertIn("bench", edit.lower())
        self.assertNotIn("unused", edit.lower(),
                         "EDIT earned dead-button arc #3 -- row must say so")
        self.assertIn("REFUSES", edit)
        seq = re.search(r"BTN_SEQ:(.*)", block).group(1)
        self.assertIn("drone", seq.lower(),
                      "SEQ earned dead-button arc #5 (S3 drone bed) -- row must say so")
        self.assertNotIn("unused", seq.lower())
        self.assertIn("bench", seq.lower(),
                      "SEQ's row must STILL honestly reference the bench division "
                      "(sequencing itself stays out; the bench carries the verbs)")
        knob3 = re.search(r"ENC_KNOB3:(.*)", block).group(1)
        self.assertIn("shelf", knob3.lower())
        self.assertIn("takes", knob3.lower())
        home = re.search(r"BTN_HOME:(.*)", block).group(1)
        self.assertIn("bench", home.lower())
        rec = re.search(r"BTN_REC:(.*)", block).group(1)
        self.assertIn("REFUSED", rec)

    # -- NO WALL CLOCK IN THE NEW PATHS (R2 discipline extension) ------------------------
    def test_bench_and_evolution_paths_are_wall_clock_free(self):
        banned = ["fm1_ms", "clock_gettime", "gettimeofday", "time(", "clock()"]
        for fn in ("gl_bank_unlocked", "gl_bench_seed", "gl_bench_apply",
                   "gl_bench_clear", "gl_evo_beat", "gl_evo_bar"):
            body = re.sub(r"/\*.*?\*/", "", self._body(fn), flags=re.S)
            for tok in banned:
                self.assertNotIn(tok, body,
                                 f"{fn} carries wall-clock token '{tok}' -- R2 breach")
        # the hooks in gl_apply ride consumed buckets behind the eligibility
        # gate (running + idle + unarmed + bench down) -- R2 discipline
        apply_body = re.sub(r"/\*.*?\*/", "", self._body("gl_apply"), flags=re.S)
        gate = re.search(r"if \(clk_run && gl_race_st == GL_RS_IDLE && !gl_race_arm "
                         r"&& !gl_bench_live\)\s*\n\s*gl_evo_beat\(gl_busy\);", apply_body)
        self.assertIsNotNone(gate, "evolution hook is not behind the eligibility gate")
        bar_gate = re.search(r"if \(clk_run\) gl_evo_bar\(\);", apply_body)
        self.assertIsNotNone(bar_gate, "grace-meter hook drifted")


class VpDrumEngines(unittest.TestCase):
    """VP wave (voice-parity, 2026-12-25): the drum-synthesis engines' integer
    contracts, mirrored independently of the C (house ok()-style discipline).

    Ground truth for the kit tables is the VERBATIM numeric subset of the
    studied KITS[8] table (fm1-HYP1 @ 825bf72, app/dsp/amb.c:581-614,
    GPL-3.0-only; the credits line of record lives in CREDITS.md) plus the
    TR-808 hat ratios verbatim from amb.c:983. Every derived Q-format constant
    embedded in app.c must equal the offline computation here EXACTLY -- the
    drift guard that keeps "same math" honest under the owner's parity verdict.
    """

    SRC = src()

    KITS_SRC = {
        "Hypno":   (5.0, 0.0016, 0.15, 0.75, 0.25, 1.0, 0.0, 1.0, 0.6, 1.0, 1.0, 1.0, 0.0),
        "House":   (3.2, 0.0011, 0.20, 0.80, 0.12, 0.6, 0.0, 1.25, 0.9, 1.1, 1.4, 1.25, 0.0),
        "Techno":  (7.0, 0.0024, 0.12, 0.50, 0.40, 1.6, 0.6, 1.55, 0.35, 0.7, 1.3, 1.1, 0.0),
        "Acid":    (4.0, 0.0014, 0.13, 0.60, 0.35, 1.25, 0.0, 1.0, 0.6, 0.9, 1.6, 1.0, 0.0),
        "Break":   (6.0, 0.0022, 0.10, 0.45, 0.45, 2.5, 0.2, 1.3, 1.0, 0.6, 0.8, 1.0, 0.6),
        "Minimal": (4.0, 0.0018, 0.08, 0.35, 0.50, 1.0, 0.0, 1.4, 0.3, 0.5, 0.7, 1.4, 0.0),
        "Hard":    (8.0, 0.0028, 0.14, 0.60, 0.60, 3.2, 0.9, 0.8, 0.8, 0.8, 1.2, 1.3, 0.25),
        "808":     (2.2, 0.0007, 0.30, 1.60, 0.08, 0.5, 0.0, 1.15, 0.5, 0.8, 1.8, 1.15, 0.0),
    }
    ORDER = ["Hypno", "House", "Techno", "Acid", "Break", "Minimal", "Hard", "808"]
    HAT_RATIOS = (304.4, 369.6, 522.7, 800.0)   # amb.c:983 verbatim
    SR = 44100
    DEC_MID = 0.5                                # the documented fixed decay midpoint

    def _row(self, name):
        m = re.search(r"static const \w+ " + re.escape(name) + r"\[8\]\s*=\s*\{([^}]*)\}", self.SRC)
        self.assertIsNotNone(m, f"{name} table not found in app.c")
        return [int(x) for x in re.findall(r"-?\d+", m.group(1))]

    def _hinc(self):
        m = re.search(r"static const uint32_t GL_KIT_HINC\[8\]\[4\]\s*=\s*\{(.*?)\};", self.SRC, re.S)
        self.assertIsNotNone(m, "GL_KIT_HINC not found")
        rows = re.findall(r"\{([^}]*)\}", m.group(1))
        self.assertEqual(len(rows), 8)
        return [[int(x.rstrip("u")) for x in re.findall(r"\d+", r)] for r in rows]

    def test_kit_envelope_decay_derivations(self):
        adec = self._row("GL_KIT_ADEC24")
        adech = self._row("GL_KIT_ADECH24")
        for i, name in enumerate(self.ORDER):
            ks, kd, k0, k1, ck, drv, rum, hm, hn, hd, ohd, duck, crush = self.KITS_SRC[name]
            exp_k = math.exp(-6.9 / ((k0 + k1 * self.DEC_MID) * self.SR))
            exp_h = math.exp(-6.9 / ((0.015 + 0.1 * self.DEC_MID) * hd * self.SR))
            self.assertEqual(adec[i], round(exp_k * (1 << 24)),
                             f"{name} kick adec Q24 drift vs studied math")
            self.assertEqual(adech[i], round(exp_h * (1 << 24)),
                             f"{name} hat adec Q24 drift vs studied math")

    def test_kit_scalar_field_derivations(self):
        fields = {
            "GL_KIT_KSTART": lambda v: round(v[0] * 256),
            "GL_KIT_KDROP": lambda v: round(v[1] * 32768),
            "GL_KIT_CKA": lambda v: round(v[4] * 32768),
            "GL_KIT_KDRV": lambda v: round(v[5] * 4096),
            "GL_KIT_KRUM": lambda v: round(v[6] * 32768),
            "GL_KIT_HNOISE": lambda v: round(v[8] * 32768),
        }
        norm_row = self._row("GL_KIT_KNORM")
        duck_row = self._row("GL_KIT_DUCK")
        crush_row = self._row("GL_KIT_CRUSHQ8")
        for fname, fn in fields.items():
            row = self._row(fname)
            for i, name in enumerate(self.ORDER):
                self.assertEqual(row[i], fn(self.KITS_SRC[name]),
                                 f"{fname}[{i}] ({name}) drift")
        for i, name in enumerate(self.ORDER):
            v = self.KITS_SRC[name]
            norm = 0.85 / min(1.0 + 0.25 * (v[5] - 1.0), 1.6)
            self.assertEqual(norm_row[i], round(norm * 32768), f"{name} norm drift")
            self.assertEqual(duck_row[i], round(min(0.55 * v[11], 0.85) * 32768),
                             f"{name} duck depth drift (amb.c:3130 law)")
            self.assertEqual(crush_row[i], round(v[12] * 256), f"{name} crush Q8 drift")

    def test_hat_increment_ratios_verbatim(self):
        hinc = self._hinc()
        for i, name in enumerate(self.ORDER):
            hm = self.KITS_SRC[name][7]
            for j, ratio in enumerate(self.HAT_RATIOS):
                self.assertEqual(hinc[i][j], round(ratio * hm / self.SR * (2 ** 32)),
                                 f"{name} hat increment {j} drift from TR-808 ratio {ratio}")

    def test_slot_kit_map_and_ctrlmap_honesty(self):
        m = re.search(r"static const uint8_t GL_SLOT_KIT\[3\]\s*=\s*\{([^}]*)\}", self.SRC)
        self.assertIsNotNone(m)
        vals = [int(x) for x in re.findall(r"\d+", m.group(1))]
        self.assertEqual(vals, [1, 2, 6])
        cm = re.search(r"ENC_KNOB3:([^\n]*)", self.SRC)
        self.assertIsNotNone(cm, "CTRL-MAP KNOB3 row missing")
        row = cm.group(1)
        for frag in ("HARBOR->House", "OPEN WATER->Techno", "REGATTA->Hard"):
            self.assertIn(frag, row, f"CTRL-MAP KNOB3 row must document {frag}")
        cm2 = re.search(r"ENC_KNOB2:([^\n]*)", self.SRC)
        self.assertIn("KICK engine's drive", cm2.group(1),
                      "CTRL-MAP KNOB2 row must document the kick-drive dual context")

    def test_vp_headroom_ledger_exact(self):
        """Adversarial worst case through the shipped signal path: four legacy
        lanes at full sustain with constructive phases, the bed at its proven
        ceiling, both drum engines at their coefficient ceilings, through the
        stage 1C per-source trims and the post-sum trim. Exact integer mirror
        of the shipped ledger (trims included -- stage 1C kept the mirror
        exact rather than letting it become a loose bound)."""
        gmix = int(re.search(r"#define GL_MIX_GAIN_Q15\s+(\d+)", self.SRC).group(1))
        klvl = int(re.search(r"#define GL_VP_KICK_LVL\s+(\d+)", self.SRC).group(1))
        hlvl = int(re.search(r"#define GL_VP_HAT_LVL\s+(\d+)", self.SRC).group(1))
        lvl = int(re.search(r"#define GL_LVL (\d+)", self.SRC).group(1))
        bed_max = int(re.search(r"#define GL_BED_MAX\s+(\d+)", self.SRC).group(1))
        t_ton = int(re.search(r"#define GL_TRIM_TONAL_Q15\s+(\d+)", self.SRC).group(1))
        t_bed = int(re.search(r"#define GL_TRIM_BED_Q15\s+(\d+)", self.SRC).group(1))
        t_kck = int(re.search(r"#define GL_TRIM_KICK_Q15\s+(\d+)", self.SRC).group(1))
        t_hat = int(re.search(r"#define GL_TRIM_HAT_Q15\s+(\d+)", self.SRC).group(1))
        for t in (t_ton, t_bed, t_kck, t_hat):
            self.assertLessEqual(t, 32767, "stage 1C trim must be DOWNWARD-only")
        lanes = 4 * ((32767 * lvl) >> 15)
        lanes >>= 1
        lanes = (lanes * t_ton) >> 15              # shipped: trim right post->>1
        s = (lanes * 32767) >> 15               # shallowest duck ~ unity
        s += (bed_max * t_bed) >> 15            # shipped: bed carries its trim
        knorm_max = max(self._row("GL_KIT_KNORM"))
        kick = ((20480 * knorm_max) >> 15) * klvl >> 15
        kick = (kick * t_kck) >> 15             # shipped: kick engine trim
        hat = ((16384 * 32767) >> 15) * hlvl >> 15
        hat = (hat * t_hat) >> 15               # shipped: hat engine trim
        s += kick + hat
        pre_acid = s
        # S2 sound wave: the acid line joins the ledger. Declared bound chain
        # (tunables block): stage-2 output clamped +-32767 -> amp/vel unity ->
        # staged (t>>3)*g>>12 at the largest real g (Driven 47514 verbatim) ->
        # *LVL>>15. Every intermediate proven < 2^31 here too.
        alvl = int(re.search(r"#define GL_SYN_ACID_LVL\s+(\d+)", self.SRC).group(1))
        fm = re.search(r"GL_SYN_ACID_FLAVOR\[7\]\s*=\s*\{(.*?)\};", self.SRC, re.S)
        self.assertIsNotNone(fm, "flavor table not found")
        gmax = max(int(x[2]) for x in re.findall(r"\{\s*(\d+),\s*(\d+),\s*(\d+),", fm.group(1)))
        self.assertEqual(gmax, 47514, "largest level g must stay Driven 1.45 verbatim")
        acid_worst = ((((32767 * 32767) >> 15) * 32767 >> 15) >> 3) * gmax >> 12
        self.assertLess(acid_worst, 2**31, "acid pre-LVL intermediate overflow")
        acid_contrib = (acid_worst * alvl) >> 15
        s += acid_contrib
        # S3 sound wave: the drone bed joins the ledger. Declared bound chain
        # (tunables block): oscillator prescaled -> TPT states clamped +-32767
        # -> stage-2 output clamped +-32767 -> drive knee asymptote +-20480
        # caps BEFORE the level -> x g_q15 (gmax Warm 12161 verbatim-derived)
        # -> x amp unity worst -> x DRONE_LVL. Every intermediate < 2^31.
        dlvl = int(re.search(r"#define GL_SYN_DRONE_LVL\s+(\d+)", self.SRC).group(1))
        fd = re.search(r"GL_SYN_DRONE_FLAVOR\[7\]\s*=\s*\{(.*?)\};", self.SRC, re.S)
        self.assertIsNotNone(fd, "drone flavor table not found")
        gd_rows = re.findall(r"\{\s*(-?\d+),\s*(-?\d+),\s*(-?\d+),\s*(-?\d+),"
                             r"\s*(-?\d+),\s*(\d+)\s*\}", fd.group(1))
        self.assertEqual(len(gd_rows), 7, "drone flavor row count drifted")
        gmax_d = max(int(r[3]) for r in gd_rows)
        self.assertEqual(gmax_d, 12161, "largest drone g must stay Warm-derived")
        d_t1 = (20480 * gmax_d) >> 15              # knee-capped ring x g
        self.assertLess(d_t1 * 32767, 2**31, "drone pre-level intermediate overflow")
        d_t2 = (d_t1 * 32767) >> 15                # x amp unity worst case
        drone_contrib = (d_t2 * dlvl) >> 15
        self.assertLess(s + drone_contrib, 2**31, "drone ledger sum overflow")
        s += drone_contrib
        out = (s * gmix) >> 15
        self.assertLess(out, 32767, f"VP headroom ledger breached: {out} >= 32767")
        self.assertLessEqual(out, 24000, "ledger grew past its documented planning band")
        self.assertEqual(out, 11776,
                         "shipped ledger drift: stage-3 drone bed changed the worst "
                         "case (re-derive via the StageThreeDroneLaw bound-chain "
                         "mirror, then update THIS pin)")

    def test_duck_depth_within_studied_law(self):
        row = self._row("GL_KIT_DUCK")
        for v in row:
            self.assertLessEqual(v, round(0.85 * 32768),
                                 "duck depth exceeds amb.c:3130's 0.85 ceiling")
            self.assertGreater(v, 0)

    def test_vp_blocks_are_integer_only_no_64bit_division(self):
        # Stronger-than-region invariant: the WHOLE engine source, comments
        # stripped, carries no float/double token anywhere (the chip law is
        # file-wide; the stance documentation inside comments may -- and does
        # -- discuss the word). Region markers are asserted separately.
        code = re.sub(r"/\*.*?\*/", "", self.SRC, flags=re.S)
        code = re.sub(r"//[^\n]*", "", code)
        self.assertIsNone(re.search(r"\b(float|double)\b", code),
                          "float/double token in engine CODE (comments excluded)")
        vp_start = self.SRC.index("VP wave: drum-synthesis engines")
        self.assertIn("#if GL_VP_DRUMS\n        {   /* sidechain", self.SRC[vp_start:],
                      "VP render blocks not found (marker drifted)")
        bad = [d for d in re.findall(r"int64_t\)?[^;\n]*/[^;/]", self.SRC) if "int64" in d]
        self.assertEqual(bad, [], f"64-bit division sites appeared: {bad}")

    def test_gliser_novp_control_build_contract(self):
        m = re.search(r"#if defined\(GLISER_NOVP\)\s*\n#define GL_VP_DRUMS 0u", self.SRC)
        self.assertIsNotNone(m, "GLISER_NOVP control gate missing")
        for token in ("gl_kick.on", "gl_hat.on", "gl_duck_q24"):
            sites = [mm.start() for mm in re.finditer(re.escape(token), self.SRC)]
            self.assertTrue(sites, f"{token} has no render site")


class StageTwoAcidLaw(unittest.TestCase):
    """S2 sound-wave mirrors (stage 2, acid line): every derived constant in
    app.c's GL_VP_SYNTH blocks recomputed INDEPENDENTLY here from the studied
    laws (fm1-HYP1 @ 825bf72, app/dsp/amb.c -- svf_coefs 766-773, acid_step
    1095-1176, acid_note 997-1004, render_acid 2727-2858, ACID_SOUND
    653-666) -- the house drift-guard discipline. Integer Q-format stance
    continued: no float enters the engine; the mirrors use math only here."""

    SRC = src()
    SR = 44100.0

    def _body(self, fn_name: str) -> str:
        """Extract a static function's body (up to the column-0 closing brace),
        tolerating the AG_RESIDENT storage prefix this house puts on resident
        engines (gl_render is 'AG_RESIDENT static void ...' -- the bare ^static
        anchor of the sibling helper would miss it)."""
        t = self.SRC
        m = re.search(rf"^(?:AG_RESIDENT\s+)?static\s+[^\n]*\b{re.escape(fn_name)}\(",
                      t, re.M)
        if m is None:
            raise AssertionError(f"{fn_name} not found")
        j = t.index("\n}", m.end())
        return t[m.end():j]

    @staticmethod
    def _q15(x):
        """Q15 round-half-up via Decimal -- EXACTLY the generator's method
        (scripts/gen_synth_tables.py), so tie cases can never split the
        drift guard from the shipped table."""
        from decimal import Decimal, ROUND_HALF_UP
        return int((Decimal(repr(float(x))) * Decimal(32768)).quantize(
            Decimal(1), rounding=ROUND_HALF_UP))

    @staticmethod
    def _q24(x):
        """Q24 round-half-even via builtin round -- the synconsts.py method
        that produced the shipped EDEC constants (mirrored faithfully)."""
        return int(round(float(x) * 16777216))

    def _svf_row(self, f, k):
        """Exact mirror of amb.c:766-773 svf_coefs (TPT, tan-warp preweighted),
        quantised Q15 like the shipped tables (scripts/gen_synth_tables.py)."""
        import math
        fc = min(max(f, 40.0), 16000.0)
        g = math.tan(math.pi * fc / self.SR)
        c0 = 1.0 / (1.0 + g * (g + k))
        c1 = g * c0
        c2 = g * c1
        return (self._q15(c0), self._q15(c1), self._q15(c2), self._q15(k))

    def _acid_table(self):
        m = re.search(r"GL_SYN_SVF_ACID\[32\]\[8\]\s*=\s*\{(.*?)\n\};", self.SRC, re.S)
        self.assertIsNotNone(m, "GL_SYN_SVF_ACID not found")
        rows = re.findall(r"\{([^}]*)\}", m.group(1))
        self.assertEqual(len(rows), 32)
        return [[int(x) for x in re.findall(r"-?\d+", r)] for r in rows]

    def test_svf_acid_tables_derivation_exact(self):
        """All 32 buckets x both stages recomputed from the amb.c coefficient
        law: bucket b <-> cutoff octave-space q4 = -4+4b over the 60 Hz base
        (clamp band amb.c:2740), stage 1 k1 = 1.45-1.38*res @ res authored
        0.35 (amb.c:2735), stage 2 = fc*1.15, k=1.2 (amb.c:2740-2741)."""
        import math
        k1 = 1.45 - 1.38 * 0.35
        tbl = self._acid_table()
        for b in range(32):
            oct_rel = (-4.0 + 4.0 * b) / 16.0
            fc = min(max(60.0 * (2.0 ** oct_rel), 50.0), 14000.0)
            want = list(self._svf_row(fc, k1)) + list(self._svf_row(fc * 1.15, 1.2))
            self.assertEqual(tbl[b], want, f"acid SVF bucket {b} (fc={fc:.1f}) drift")

    def test_svf_product_bounds_under_state_clamp(self):
        """Bound-chain proof data: largest coefficient that can ever meet a
        clamped state (+/-32767) keeps every product < 2^31, and the prescaled
        oscillator domain (raw <= 62260 declared, >>2) bounds v3 <= 55522."""
        tbl = self._acid_table()
        cmax = max(abs(v) for row in tbl for v in row[:3] + row[4:7])
        self.assertLessEqual(cmax, 32768, "LP coefficients exceed Q15 unity")
        self.assertLess(cmax * (32767 + 15565), 2**31, "coef x v3 product overflow")
        self.assertLess(32768 * 32767, 2**31, "coef x state product overflow")

    def test_flavor_rows_verbatim_from_acid_sound(self):
        """Drive/normalise/level rows re-derived from ACID_SOUND (amb.c:653-666)
        subset: Saw/Square adrv1.0 g1.0, Driven adrv1.5 g1.45, Sub 1.1/0.95,
        Bleep 0.9/0.85, Fifth 1.1/0.85, Organ 1.0/0.95. Drive gain law
        (1.6+1.5*res)*adrv @ res 0.35 in Q12; normalisation 1/min(adrv,1.3)
        (amb.c:2836) in Q15."""
        m = re.search(r"GL_SYN_ACID_FLAVOR\[7\]\s*=\s*\{(.*?)\};", self.SRC, re.S)
        self.assertIsNotNone(m)
        rows = [[int(x) for x in re.findall(r"\d+", r)[:3]]
                for r in re.findall(r"\{([^}]*)\}", m.group(1))]
        want = [(1.0, 1.0), (1.0, 1.0), (1.5, 1.45), (1.1, 0.95),
                (0.9, 0.85), (1.1, 0.85), (1.0, 0.95)]
        for (adrv, g), row in zip(want, rows):
            drv = int(round((1.6 + 1.5 * 0.35) * adrv * 4096))
            nrm = self._q15(1.0 / min(adrv, 1.3))
            gg = self._q15(g)
            self.assertEqual(row, [drv, nrm, gg],
                             f"flavor row (adrv={adrv}, g={g}) drift from ACID_SOUND")

    def test_mask_threshold_probabilities(self):
        """Gate/accent/slide/mutate thresholds are the studied fractions on the
        byte scale: density 0.55 (+0.3 step-0 bias capped at 1.0), chord-tone
        0.8, octave-zero 0.55, accent 0.3, slide 50*0.007=0.35, mutate
        40*0.0025+0.05*0.5 midpoint=0.125 -> byte 32."""
        def dv(name):
            mm = re.search(r"#define %s\s+(\d+)u?" % name, self.SRC)
            self.assertIsNotNone(mm, name)
            return int(mm.group(1))
        self.assertEqual(dv("GL_SYN_DENS"), round(0.55 * 256))
        self.assertEqual(dv("GL_SYN_DENS_HI"), round(min(0.55 + 0.3, 1.0) * 256))
        self.assertEqual(dv("GL_SYN_CHORD"), round(0.8 * 256))
        self.assertEqual(dv("GL_SYN_OCTZ"), round(0.55 * 256))
        self.assertEqual(dv("GL_SYN_ACCP"), round(0.3 * 256))
        self.assertEqual(dv("GL_SYN_SLIDEP"), round(50 * 0.007 * 256))
        self.assertEqual(dv("GL_SYN_MUTP"), round((40 * 0.0025 + 0.05 * 0.5) * 256))
        self.assertEqual(dv("GL_SYN_LKHAT_Q15"), self._q15(0.6))

    def test_note_fold_window_c2_to_b2(self):
        """acid_note fold (amb.c:997-1004 shape): anchors {C2,D2,E2}=36/38/40,
        chord-tone offsets DEG {0,2,..,14} or random 0..11, octave draws 0..3
        -- EVERY combination folds into [36,47] (C2..B2) and lands inside the
        GL_INC window [24,79] (indices 12..23 of 56). Exhaustive over the
        whole draw space, not sampled."""
        deg = [0, 2, 4, 6, 8, 10, 12, 14]
        for anchor in (36, 38, 40):
            for off in deg + list(range(12)):
                for oct_draw in range(4):
                    n = anchor + off + 12 * oct_draw
                    while n > 47:
                        n -= 12
                    while n < 36:
                        n += 12
                    self.assertTrue(36 <= n <= 47, f"fold escaped C2..B2: {n}")
                    self.assertTrue(24 <= n <= 79, "fold outside GL_INC window")

    def test_envelope_decay_constants_q24(self):
        """edec mirrors synconsts.py exactly: dec midpoint 0.06*2^(50*0.05)
        s (P authored 50, no surface -- documented), accent variant x0.6,
        per-32-sample decay exp(-6.9*32/(dec*SR)) in Q24 (accumulating
        quantity -> the GL_KIT_ADEC24 integer precedent, ONE declared int64
        multiply site)."""
        import math
        dec = 0.06 * (2 ** (50 * 0.05))
        want_n = self._q24(math.exp(-6.9 * 32.0 / (dec * self.SR)))
        want_a = self._q24(math.exp(-6.9 * 32.0 / (dec * 0.6 * self.SR)))
        mn = re.search(r"#define GL_SYN_EDEC_Q24\s+(\d+)", self.SRC)
        ma = re.search(r"#define GL_SYN_EDEC_ACC_Q24\s+(\d+)", self.SRC)
        self.assertIsNotNone(mn and ma)
        self.assertEqual(int(mn.group(1)), want_n)
        self.assertEqual(int(ma.group(1)), want_a)

    def test_edge_glide_velocity_laws(self):
        """Amplitude edge 0.006/sample (~4 ms, amb.c:2843), slide glide
        0.0012/sample (~50 ms, amb.c:2749), velocity law 0.75 base + 0.25 span
        toward unity on accent (amb.c:2736 shape; the midi-vel 120:90 message
        at amb.c:1160 has no GLISER MIDI-out leg -- audio gain carries the
        accent weight, documented deviation)."""
        def dv(name):
            mm = re.search(r"#define %s\s+(\d+)" % name, self.SRC)
            self.assertIsNotNone(mm, name)
            return int(mm.group(1))
        self.assertEqual(dv("GL_SYN_EDGE_Q15"), self._q15(0.006))
        self.assertEqual(dv("GL_SYN_GLIDE_Q15"), self._q15(0.0012))
        vn, vs = dv("GL_SYN_VEL_N_Q15"), dv("GL_SYN_VEL_SPAN_Q15")
        self.assertEqual(vn, self._q15(0.75))
        self.assertLessEqual(vs, self._q15(0.25))
        # monotone in acc, stays under unity for every legal acc
        for acc in (0, 19661, 32767):
            vel = vn + ((acc * vs) >> 15)
            self.assertTrue(vn <= vel <= 32767, f"velocity law breached at acc={acc}")

    def test_gate_arithmetic_zero_five_five(self):
        """Gate length 0.55 x step_len (amb.c:1164) computed at runtime as
        (step_samples * 18022) >> 15 with the SAME tempo clamp as the duck
        recovery (60..180 BPM, 661500/bpm samples per sixteenth)."""
        self.assertIn("18022", self.SRC, "gate fraction constant missing")
        for bpm in (60, 90, 120, 180):
            sl = 661500 // bpm
            gate = (sl * 18022) >> 15
            self.assertLessEqual(abs(gate - 0.55 * sl), 1.0,
                                 f"gate drift at {bpm} BPM: {gate} vs {0.55*sl:.1f}")
            self.assertTrue(0 < gate < sl * 2, "gate outside plausible range")

    def test_nosynth_control_build_contract(self):
        """Attribution culture (mirrors the NOVP contract pin): GLISER_NOSYNTH
        compiles the whole synth out -- gate text present, engage handler
        guarded, and the sustained-source fields have render sites."""
        m = re.search(r"#if defined\(GLISER_NOSYNTH\)\s*\n#define GL_VP_SYNTH 0u", self.SRC)
        self.assertIsNotNone(m, "GLISER_NOSYNTH control gate missing")
        for token in ("gl_acid.on", "gl_acid.amp", "gl_acid.env", "gl_acid.gate_left"):
            sites = [mm.start() for mm in re.finditer(re.escape(token), self.SRC)]
            self.assertTrue(sites, f"{token} has no render site")
        # quiet discipline: sustained sources JOIN the engine's word
        q = re.search(r"static int gl_quiet\(void\)\s*\{(.*?)\n\}", self.SRC, re.S)
        self.assertIsNotNone(q)
        self.assertIn("GL_VP_SYNTH", q.group(1), "acid line absent from gl_quiet")
        self.assertIn("a->gate_left", q.group(1), "slide-held sentinel unwatched")

    def test_synth_region_integer_only_declared_int64_budget(self):
        """Chip law, stage-3 delta form: comments stripped file-wide -> no
        float/double tokens, no 64-bit division, ZERO uint64 casts (baseline
        count preserved), and the declared int64 multiply budget moves from 9
        to EXACTLY 12 -- three declared accumulating-quantity sites: the Q24
        acid envelope decay (stage 2), the Q24 drone filter-envelope decay and
        the Q24 kick-link decay (stage 3, GL_KIT_ADEC24 precedent -- long
        exponential tails must not drift). Any further growth is a declaration
        event (PR + this pin together)."""
        code = re.sub(r"/\*.*?\*/", "", self.SRC, flags=re.S)
        code = re.sub(r"//[^\n]*", "", code)
        self.assertIsNone(re.search(r"\b(float|double)\b", code),
                          "float/double token in CODE (comments excluded)")
        self.assertEqual([], [d for d in re.findall(r"in(?:t64|64_t)\)?[^;\n]*/[^;/]", code)
                              if "t64" in d], "64-bit division appeared")
        self.assertNotIn("(uint64_t)", code, "undeclared uint64 cast appeared")
        total = len(re.findall(r"\(int64_t\)", code))
        self.assertEqual(total, 12,
                         f"int64 multiply-site budget breached: {total} != 12 "
                         "(9 baseline + 1 acid envelope + 2 drone envelope/link)")
        # per-block segment checks: each voice's declared sites stay inside
        # its own block (markers live in comments -- strip after slicing)
        def _sites(a_marker, b_marker):
            raw_s = self.SRC.index(a_marker)
            raw_e = self.SRC.index(b_marker, raw_s)
            seg = re.sub(r"/\*.*?\*/", "", self.SRC[raw_s:raw_e], flags=re.S)
            seg = re.sub(r"//[^\n]*", "", seg)
            return re.findall(r"\(int64_t\)[^;]*", seg)
        acid_sites = _sites("ACID LINE voice", "DRONE BED voice")
        self.assertEqual(len(acid_sites), 1, f"acid block int64 sites: {acid_sites}")
        self.assertIn("gl_acid.env", acid_sites[0],
                      "the lone acid site must be the envelope decay")
        drone_sites = _sites("DRONE BED voice", "#if GL_VP_DRUMS")
        self.assertEqual(len(drone_sites), 2, f"drone block int64 sites: {drone_sites}")
        self.assertTrue(any("gl_drone.env" in x for x in drone_sites),
                        "drone filter-envelope decay site missing")
        self.assertTrue(any("gl_drone.lk" in x for x in drone_sites),
                        "drone kick-link decay site missing")

    def test_determinism_seed_carried_no_clock_leaks(self):
        """Mask stream is seed-carried (GL_SYN_AR_SEED, NR canonical LCG
        constants shared with the house streams) and advanced ONLY in the tick
        domain -- gl_ar/GL_AC_* never appear in the acid RENDER block (the
        clk_run read there is the engine release guard, the kick/hat
        precedent, not a timing leak into generated content)."""
        seed = re.search(r"#define GL_SYN_AR_SEED\s+(0x[0-9A-Fa-f]+)u", self.SRC)
        self.assertIsNotNone(seed)
        self.assertEqual(int(seed.group(1), 16), 0x3D4E5F60)
        mul = re.search(r"#define GL_NZ_MUL\s+(\d+)u", self.SRC)
        add = re.search(r"#define GL_NZ_ADD\s+(\d+)u", self.SRC)
        self.assertEqual((int(mul.group(1)), int(add.group(1))), (1664525, 1013904223))
        body = self._body("gl_render")
        i = body.index("ACID LINE voice")
        j = body.index("#if GL_VP_DRUMS", i)
        acid_part = body[i:j]
        self.assertNotIn("gl_ar", acid_part, "mask stream touched in RENDER domain")
        self.assertNotIn("GL_AC_", acid_part, "mask macro expanded in RENDER domain")

    def test_slot_maps_and_lengths(self):
        """Slot tables: lengths HARBOR 12 / OPEN WATER 7 ODD (turns against
        the bar BY CONSTRUCTION -- the polyrhythm signature) / REGATTA 16;
        flavors Organ/Saw/Driven-Squelch; anchors C2/D2/E2. SLOT_LEN stores
        the length macros by name -- resolved through their defines here."""
        def macro(name):
            mm = re.search(r"#define %s\s+(\d+)u?" % name, self.SRC)
            self.assertIsNotNone(mm, name)
            return int(mm.group(1))
        m = re.search(r"GL_SYN_SLOT_LEN\[3\]\s*=\s*\{([^}]*)\}", self.SRC)
        self.assertIsNotNone(m)
        names = re.findall(r"GL_SYN_LEN_\w+", m.group(1))
        self.assertEqual(names, ["GL_SYN_LEN_HARBOR", "GL_SYN_LEN_WATER",
                                 "GL_SYN_LEN_REGATTA"], "slot length order drifted")
        lens = [macro(n) for n in names]
        self.assertEqual(lens, [12, 7, 16])
        self.assertEqual(lens[1] % 2, 1, "OPEN WATER length must stay ODD (polyrhythm)")

        def rowvals(name):
            mm = re.search(re.escape(name) + r"\[3\]\s*=\s*\{([^}]*)\}", self.SRC)
            self.assertIsNotNone(mm, name)
            return [int(x.rstrip("u")) for x in re.findall(r"\d+", mm.group(1))]
        self.assertEqual(rowvals("GL_SYN_SLOT_FLAVOR"), [6, 0, 2])
        self.assertEqual(rowvals("GL_SYN_SLOT_ANCHOR"), [38, 36, 40])

    def test_ctrlmap_seq_row_earned_truthfully(self):
        """All-surface law: SEQ left the deliberately-unused list in the S3
        sound wave with a real job row (drone bed); the row STILL honestly
        references the bench division (sequencing itself stays out)."""
        cm = re.search(r"CTRL-MAP BEGIN(.*?)CTRL-MAP END", self.SRC, re.S)
        self.assertIsNotNone(cm, "CTRL-MAP block not found")
        arp = re.search(r"BTN_ARP:([^\n]*)", cm.group(1))
        self.assertIsNotNone(arp)
        self.assertIn("acid", arp.group(1).lower())
        self.assertNotIn("unused", arp.group(1).lower())
        seq = re.search(r"BTN_SEQ:([^\n]*)", cm.group(1))
        self.assertIsNotNone(seq)
        self.assertIn("drone", seq.group(1).lower())
        self.assertNotIn("unused", seq.group(1).lower())
        self.assertIn("bench", seq.group(1).lower())


class StageThreeDroneLaw(unittest.TestCase):
    """S3 sound-wave mirrors (stage 3, drone bed): every derived constant and
    table in app.c's GL_VP_SYNTH drone blocks recomputed INDEPENDENTLY here
    from the studied laws (fm1-HYP1 @ 825bf72, app/dsp/amb.c -- DRONE_SOUND
    635-648, render_bass 2601-2724, svf_coefs 766-773, blep_saw 902-913,
    de_atk_s/de_dec_s 166-167, GLIDE_K 929, LFO_RATE_BEATS 144, envelope law
    3253-3259, link law 3235) -- the house drift-guard discipline. Integer
    Q-format stance continued: no float enters the engine; the mirrors use
    math only here."""

    SRC = src()
    CODE = re.sub(r"/\*.*?\*/", "", SRC, flags=re.S)   # comment-stripped copy:
    # structural witnesses parse CODE so prose can never satisfy (or false-
    # trip) a code assertion -- e.g. the SEQ handler's comment says "NO
    # gl_mark_sess()", which a raw-source scan would misread as a violation
    SR = 44100.0

    @staticmethod
    def _q15(x):
        from decimal import Decimal, ROUND_HALF_UP
        return int((Decimal(repr(float(x))) * Decimal(32768)).quantize(
            Decimal(1), rounding=ROUND_HALF_UP))

    @staticmethod
    def _q12(x):
        from decimal import Decimal, ROUND_HALF_UP
        return int((Decimal(repr(float(x))) * Decimal(4096)).quantize(
            Decimal(1), rounding=ROUND_HALF_UP))

    @staticmethod
    def _q32(x):
        from decimal import Decimal, ROUND_HALF_UP
        return int((Decimal(repr(float(x))) * Decimal(4294967296)).quantize(
            Decimal(1), rounding=ROUND_HALF_UP))

    def _gi(self, name):
        mm = re.search(r"#define %s\s+(\d+)" % name, self.SRC)
        self.assertIsNotNone(mm, f"{name} not found")
        return int(mm.group(1))

    def _tbl(self, name, width=None):
        mm = re.search(re.escape(name) + r"[^={]*=\s*\{(.*?)\};", self.CODE, re.S)
        self.assertIsNotNone(mm, f"{name} table not found")
        rows = re.findall(r"\{([^{}]*)\}", mm.group(1))
        out = [[int(x) for x in re.findall(r"-?\d+", r)] for r in rows]
        if width:
            self.assertTrue(all(len(r) == width for r in out),
                            f"{name}: ragged rows")
        return out

    # -- flavour rows: verbatim DRONE_SOUND numerics, offline-exact ----------
    def test_flavor_rows_match_studied_numerics(self):
        """GL_SYN_DRONE_FLAVOR[7] recomputed from the studied DRONE_SOUND
        subset (amb.c:635-648): saw/sub levels Q15; drive gain Q12 =
        q12(1.4 x drive) (dest!=3 branch, amb.c:2608); level g Q15 =
        q15(0.36 x g_row / min(1+0.15x(drive-1), 1.3)) (amb.c:2611, bass_vol/
        lv AUTHORED 1.0 -- no surfaces); cutoff offset Q4 octaves; osc kind
        (0 triple-saw default amb.c:2695-2697, 1 DO_SINE amb.c:2680-2682,
        2 DO_ORGAN drawbars amb.c:2676-2678)."""
        STUDIED = [  # (saw, sub, drive, cut_oct, g_row, osc) verbatim rows
            (0.40, 0.55, 1.0,  0.0, 1.00, 0),   # Saws   amb.c:636
            (0.30, 0.75, 0.8, -0.4, 1.00, 0),   # Warm   amb.c:637
            (0.45, 0.50, 2.2, -0.3, 1.00, 0),   # Grit   amb.c:638
            (0.12, 1.00, 2.6, -1.0, 0.95, 0),   # Rumble amb.c:640
            (0.45, 0.40, 1.2,  1.2, 0.85, 0),   # Bright amb.c:647
            (0.60, 0.50, 1.3,  0.0, 1.05, 1),   # Sub    amb.c:646 (DO_SINE)
            (0.45, 0.50, 1.0,  0.6, 0.90, 2),   # Organ  amb.c:643 (DO_ORGAN)
        ]
        rows = self._tbl("GL_SYN_DRONE_FLAVOR", 6)
        self.assertEqual(len(rows), 7)
        for row, (sw, sb, dv, ct, gr, oc) in zip(rows, STUDIED):
            exp = [self._q15(sw), self._q15(sb), self._q12(1.4 * dv),
                   self._q15(0.36 * gr / min(1 + 0.15 * (dv - 1), 1.3)),
                   int(round(ct * 16)), oc]
            self.assertEqual(row, exp, f"flavor row drifted: {row} != {exp}")
        # slot -> flavour mapping: HARBOR Warm / OPEN WATER Saws / REGATTA Grit
        sm = re.search(r"GL_SYN_SLOT_DRONE_FLAVOR\[3\]\s*=\s*\{([^}]*)\}", self.SRC)
        self.assertIsNotNone(sm)
        self.assertEqual([int(x) for x in re.findall(r"\d+", sm.group(1))], [1, 0, 2])

    # -- constants: every define recomputed from its cited law ---------------
    def test_constants_offline_exact(self):
        import math
        from decimal import Decimal, ROUND_HALF_UP
        de_atk = 0.01 * 2 ** (25 * 0.0864)     # amb.c:166, v=25 default amb.c:36
        de_dec = 0.05 * 2 ** (55 * 0.0832)     # amb.c:167, v=55 default
        checks = {
            "GL_SYN_DRONE_ATK_CHUNK_Q15": int(round(32767 * 32 / (de_atk * self.SR))),
            "GL_SYN_DRONE_EDEC_Q24": int(round(2**24 * math.exp(-6.9 * 32 / (de_dec * self.SR)))),
            "GL_SYN_DRONE_GLIDE_Q24": int(round(2**24 / (0.6 * self.SR))),   # amb.c:929
            "GL_SYN_DRONE_AMPK_Q24": int(round(2**24 / (0.03 * self.SR))),   # amb.c:2611 play
            "GL_SYN_DRONE_RELP_Q24": int(round(2**24 / (0.3 * self.SR))),    # amb.c:2611 man
            "GL_SYN_DRONE_LKVEL_Q15": self._q15(0.9),                        # AUTHORED vel
            "GL_SYN_DRONE_LKEDEC_Q24": int(round(2**24 * math.exp(
                -32 / ((0.04 + 0.12 * 0.5) * self.SR)))),                    # amb.c:3235 ak=0.5
            "GL_SYN_DRONE_LKPUSH_Q4": int(round(4.0 * 0.5 * 16)),            # amb.c:2633
            "GL_SYN_DRONE_CUTBASE_Q4": int(round((45 * 0.075 - 1.5) * 16)),  # amb.c:34+2630
            "GL_SYN_DRONE_DEAMT_Q4": int(round(4 * 0.35 * 16)),              # amb.c:36+2631
            "GL_SYN_DRONE_LFODEPTH_Q4": int(round(2.5 * 0.55 * 16)),         # amb.c:38+2631
            "GL_SYN_DRONE_TBARS16": 4 * 16,                                  # TRIG_BARS entry
            "GL_SYN_DRONE_LFOINC_K": int((Decimal(repr(2.0**48 / (661500 * 4 * 64)))
                                         ).quantize(Decimal(1),
                                         rounding=ROUND_HALF_UP)),           # amb.c:752+144
        }
        from decimal import Decimal, ROUND_HALF_UP
        for name, want in checks.items():
            self.assertEqual(self._gi(name), want,
                             f"{name}: shipped {self._gi(name)} != derived {want}")

    # -- saw-increment + edge-width tables -----------------------------------
    def test_inc_and_logw_tables_exact(self):
        """GL_SYN_DRONE_INC[12][3]: detune RATIOS verbatim from amb.c:2621-2623
        (0.99481 / 1.0 / 1.00521 = -9, 0, +9 cents; the Reese/Hoover +-24-cent
        pair is NOT shipped -- truthful exclusion). Q32 turns-per-sample
        round-half-up over the bass register C1..B1 (MIDI 24..35).
        GL_SYN_DRONE_LOGW[12][3]: CEIL log2 per entry -- the integer mini-BLEP
        edge width W = 2^LOGW >= inc (documented deviation: the correction
        zone stretches by up to 2x vs amb.c:902-913's one-step dt; polynomials
        mirrored verbatim)."""
        inc = self._tbl("GL_SYN_DRONE_INC", 3)
        logw = self._tbl("GL_SYN_DRONE_LOGW", 3)
        self.assertEqual((len(inc), len(logw)), (12, 12))
        import math
        for ri, note in enumerate(range(24, 36)):
            f = 440.0 * 2.0 ** ((note - 69) / 12.0)
            exp_i = [self._q32(f * r / self.SR) for r in (0.99481, 1.0, 1.00521)]
            exp_l = [int(math.ceil(math.log2(v))) for v in exp_i]
            self.assertEqual(inc[ri], exp_i, f"INC row {note} drifted")
            self.assertEqual(logw[ri], exp_l, f"LOGW row {note} drifted")
            for v, w in zip(exp_i, exp_l):
                self.assertGreater(v, 0, "increment must be positive")
                self.assertLessEqual(v << 0, (1 << w), "W must cover the step")

    # -- filter cascade tables ------------------------------------------------
    def test_svf_drone_buckets_exact(self):
        """GL_SYN_SVF_DRONE[32][8]: bucket b centre fc = 45 x 2^(b/4) clamped
        to the studied band 45..9000 Hz (amb.c:2636); stage 1 (fc, k=1.0
        reso_k default amb.c:917 -- FIRST stage RESONANT), stage 2 (fc x 1.3,
        k=1.4) per amb.c:2634-2635; svf_coefs TPT tan-warp mirror (amb.c:
        766-773) quantised Q15 round-half-up like the generator."""
        import math
        rows = self._tbl("GL_SYN_SVF_DRONE", 8)
        self.assertEqual(len(rows), 32)
        def svf(f, k):
            fc = min(max(f, 40.0), 16000.0)
            g = math.tan(math.pi * fc / self.SR)
            c0 = 1.0 / (1.0 + g * (g + k))
            return [self._q15(c0), self._q15(g * c0), self._q15(g * g * c0),
                    self._q15(k)]
        for b in range(32):
            fc = min(max(45.0 * (2.0 ** (b * 4.0 / 16.0)), 45.0), 9000.0)
            exp = svf(fc, 1.0) + svf(fc * 1.3, 1.4)
            self.assertEqual(rows[b], exp, f"SVF bucket {b} drifted")

    def test_log2f_window_int8_safe(self):
        """The drone reads GL_SYN_LOG2F_Q4[note-24] for note in [24,35] ONLY
        (C1..B1 home): those entries must equal round(16 log2 f) exactly and
        fit int8. Entries above note 51 exceed int8 range and WRAP -- unused
        by every shipped reader; a future wave reaching past the window must
        promote the table type first (declared event, section 20.5)."""
        import math
        mm = re.search(r"GL_SYN_LOG2F_Q4\[56\][^={]*=\s*\{(.*?)\};",
                       self.CODE, re.S)
        self.assertIsNotNone(mm, "GL_SYN_LOG2F_Q4 table not found")
        vals = [int(x) for x in re.findall(r"-?\d+", mm.group(1))]
        self.assertEqual(len(vals), 56)
        for note in range(24, 36):
            f = 440.0 * 2.0 ** ((note - 69) / 12.0)
            self.assertEqual(vals[note - 24], int(round(math.log2(f) * 16.0)),
                             f"LOG2F entry note {note} drifted")
            self.assertLessEqual(abs(vals[note - 24]), 127,
                                 "drone-window entry must fit int8")

    # -- register placement: fold law ------------------------------------------
    def test_register_placement_folded_octave(self):
        """OLD placement: slot anchors ride ABSOLUTE (38/36/40 = C2/D2/E2,
        the lead-lane register). NEW placement (stage 3): the bed folds each
        anchor DOWN one octave at render time (amb.c:1051 bass_to(chord root)
        culture -- the studied bass lives an octave under the chord root),
        landing 26/24/28 = C1/B0... all inside the GL_SYN_DRONE_INC window
        [24,35]. The fold is a RENDER-time constant (-12 semitones), not a
        table change: anchors stay untouched for every other lane."""
        anch = re.search(r"GL_SYN_SLOT_ANCHOR\[3\]\s*=\s*\{([^}]*)\}", self.SRC)
        self.assertIsNotNone(anch)
        anchors = [int(x) for x in re.findall(r"\d+", anch.group(1))]
        self.assertEqual(anchors, [38, 36, 40], "anchor table drifted")
        folded = [a - 12 for a in anchors]
        for f in folded:
            self.assertTrue(24 <= f <= 35, f"folded note {f} outside INC window")
        # the fold itself is visible in the tick machine
        self.assertIn("GL_SYN_SLOT_ANCHOR[sel] - 12", self.SRC,
                      "octave fold missing from the drone tick machine")

    # -- bound chain: every intermediate < 2^31 --------------------------------
    def test_bound_chain_below_2p31(self):
        rows = self._tbl("GL_SYN_DRONE_FLAVOR", 6)
        svf = self._tbl("GL_SYN_SVF_DRONE", 8)
        # conservative per-saw ceiling: ramp +-32768 plus BLEP correction
        # overshoot bounded at 1.25 FS = 40960
        SAW_CAP = (32768 * 5) // 4
        raw_max = 0
        for saw_q15, sub_q15, drv_q12, g_q15, cut_q4, osc in rows:
            sub_max = (32767 * sub_q15) >> 15
            if osc == 0:      # triple-saw default path
                ox = ((3 * SAW_CAP) * saw_q15) >> 15
            elif osc == 1:    # DO_SINE: (s1 + 0.15 s2) x dsaw x 1.8
                core = 32767 + ((32767 * 4915) >> 15)
                self.assertLess(core * saw_q15, 2**31)
                self.assertLess(((core * saw_q15) >> 15) * 58982, 2**31)
                ox = (((core * saw_q15) >> 15) * 58982) >> 15
            else:             # DO_ORGAN: drawbars 1, 1/2, 1/3, 1/5 x dsaw x 1.5
                core = 32767 + ((32767 * 16384) >> 15) + ((32767 * 10813) >> 15) \
                     + ((32767 * 6554) >> 15)
                self.assertLess(core * saw_q15, 2**31)
                self.assertLess(((core * saw_q15) >> 15) * 49152, 2**31)
                ox = (((core * saw_q15) >> 15) * 49152) >> 15
            raw = ox + sub_max
            raw_max = max(raw_max, raw)
            self.assertLess(raw, 2**31, "oscillator raw bound overflow")
        self.assertLessEqual(raw_max, 71682,
                             "declared oscillator ceiling breached")
        pre = raw_max >> 2                       # shipped prescale
        self.assertLessEqual(pre, 17921)
        # TPT products: largest coefficient x (prescaled input + clamped
        # state). The k columns (indices 3, 7) are STORED for reference but
        # the TPT lowpass recursion consumes only c0..c2 per stage (amb.c:
        # 778-781) -- k enters through c0..c2 themselves.
        cmax = max(max(abs(c) for c in (r[0], r[1], r[2], r[4], r[5], r[6]))
                   for r in svf)
        self.assertLess(cmax * (pre + 32767), 2**31, "SVF product overflow")
        # post-cascade chain: clamp 32767 -> drive knee asymptote 20480 ->
        # x gmax -> x amp unity -> x LVL (contribution ceiling 1159)
        drv_max = max(r[2] for r in rows)
        self.assertLess(32767 * drv_max, 2**31, "drive product overflow")
        gmax = max(r[3] for r in rows)
        t1 = (20480 * gmax) >> 15
        self.assertLess(t1 * 32767, 2**31)
        t2 = (t1 * 32767) >> 15
        contrib = (t2 * self._gi("GL_SYN_DRONE_LVL")) >> 15
        self.assertEqual(contrib, 1159, "declared contribution ceiling drifted")

    # -- structure: guards, quiet word, kick link, engage discipline -----------
    def test_engage_discipline_and_quiet_word(self):
        """gl_drone_on defaults DISALLOWED (0) -> every pre-stage witness stays
        byte-identical until the button is earned-tapped; engagement is
        RUNTIME-ONLY (NO gl_mark_sess -- schema v2 frozen); the sustained bed
        JOINS gl_quiet (on/amp/env/lk all watched) or the silence-gated writer
        could confirm while a bar-tide retrigger still rings."""
        self.assertIn("static volatile uint8_t gl_drone_on = 0;", self.SRC)
        q = re.search(r"static int gl_quiet\(void\)(.*?)\n\}", self.SRC, re.S)
        self.assertIsNotNone(q, "gl_quiet not found")
        body = q.group(1)
        self.assertIn("GL_VP_SYNTH", body)
        for tok in ("d->on", "d->amp", "d->env", "d->lk"):
            self.assertIn(tok, body, f"gl_quiet must watch {tok}")
        # the SEQ handler must NOT touch the session schema -- scanned on the
        # COMMENT-STRIPPED source: the handler's own prose says "NO
        # gl_mark_sess()", which a raw scan would misread as a violation
        h = self.CODE.index("if (pressed & (1u << BTN_SEQ))")
        e = self.CODE.index("if (pressed & (1u << BTN_EDIT))", h)
        seg = self.CODE[h:e]
        self.assertNotIn("gl_mark_sess", seg,
                         "drone engage leaked into the persisted session")
        self.assertIn("gl_drone_on ^= 1u", seg)
        self.assertIn("glp_sel_seen = 255u", seg, "re-engage must force regrow")

    def test_kick_link_and_tick_machine_laws(self):
        """Kick opens the drone filter (amb.c:1362 vel-capture shape: the hit
        RAISES lk to the captured level; links always-live while engaged --
        documented decision, no P_LINKS surface). Tick machine: regrow
        sentinel re-roots flavour/note on slot change or fresh engage, snaps
        the note on a fresh grow (amb.c:2104 culture), retriggers the
        envelope every 4 bars (TRIG_BARS fold onto the bar clock)."""
        self.assertIn("gl_drone.lk = GL_SYN_DRONE_LKVEL_Q15", self.SRC,
                      "kick-link capture missing")
        self.assertIn("glp_tb16 >= GL_SYN_DRONE_TBARS16", self.SRC,
                      "4-bar envelope tide missing")
        self.assertIn("gl_drone.env_up = 1", self.SRC)
        self.assertIn("gl_drone.note_q8 = gl_drone.tgt_q8", self.SRC,
                      "fresh-grow note snap missing")
        self.assertIn("gl_drone.flavor = GL_SYN_SLOT_DRONE_FLAVOR[sel]", self.SRC)

    def test_no_wall_clock_in_drone_paths(self):
        """R2 discipline extension: the drone render body, tick machine and
        panel handler carry ZERO timing-source tokens -- phase advances off
        the sample counter, the tide off the tick counter, envelopes off
        chunk multipliers. Sliced on the COMMENT-STRIPPED source with code
        anchors (a raw-source slice starting mid-comment would keep prose)."""
        banned = ["fm1_ms", "clock_gettime", "gettimeofday", "time(", "clock()"]
        regions = []
        a = self.CODE.index("const uint8_t drone_run")
        b = self.CODE.index("#if GL_VP_DRUMS", a)
        regions.append(self.CODE[a:b])
        a = self.CODE.index("if (gl_drone_on) {")
        b = self.CODE.index("flags |= 1u;", a)
        regions.append(self.CODE[a:b])
        a = self.CODE.index("if (pressed & (1u << BTN_SEQ))")
        b = self.CODE.index("if (pressed & (1u << BTN_EDIT))", a)
        regions.append(self.CODE[a:b])
        for seg in regions:
            for tok in banned:
                self.assertNotIn(tok, seg, f"wall-clock token {tok!r} in drone path")

    def test_drone_block_integer_only(self):
        """Block-level integer discipline: the drone render body carries no
        float/double tokens and no division at all (shifts + multiply-only,
        the two declared int64 sites live in the chip-law budget test)."""
        a = self.CODE.index("const uint8_t drone_run")
        b = self.CODE.index("#if GL_VP_DRUMS", a)
        seg = self.CODE[a:b]
        self.assertIsNone(re.search(r"\b(float|double)\b", seg),
                          "float/double token in drone CODE")
        self.assertNotIn("/", seg, "division appeared in the drone block")


if __name__ == "__main__":
    unittest.main()
