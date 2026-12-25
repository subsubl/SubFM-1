#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Root-suite wiring for the GLISER overlay POC (GO-B wave).

Keeps the repo-root discovery honest about the new app WITHOUT duplicating the
app's own deep suite (apps/gliser/tests): here we assert the things the ROOT
must know -- the manifest validates, the engine is one C file over platform.c,
the generated-block drift guards pass, and the builder relay name matches the
Repo-A overlay profile vocabulary exactly.
"""
import json
import re
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "apps" / "gliser"


class GliserManifest(unittest.TestCase):
    def test_manifest_validates(self):
        r = subprocess.run([sys.executable, str(ROOT / "tools" / "app_manifest.py"),
                            "validate", "gliser"], capture_output=True, text=True, cwd=str(ROOT))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_engine_is_one_c_file(self):
        srcs = sorted(p.name for p in (APP / "src").iterdir())
        self.assertEqual(srcs, ["app.c"], f"single-file law broken: {srcs}")

    def test_generated_blocks_no_drift(self):
        for g in ("gen_tones.py", "gen_sprite.py"):
            r = subprocess.run([sys.executable, str(APP / "scripts" / g)],
                               capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, f"{g}: {r.stdout}{r.stderr}")

    def test_overlay_relay_name_matches_profile_vocab(self):
        """FM1_OVERLAY value == app id == Repo-A profile dir name (coordination law)."""
        aj = json.loads((APP / "app.json").read_text())
        self.assertEqual(aj["id"], "gliser")
        self.assertIn("FM1_OVERLAY=gliser", (APP / "TECHNICAL.md").read_text())
        m = re.search(r"firmware/overlays/gliser/", (APP / "TECHNICAL.md").read_text())
        self.assertIsNotNone(m, "TECHNICAL.md must name the Repo-A profile path")

    def test_description_length_and_voice(self):
        aj = json.loads((APP / "app.json").read_text())
        self.assertLessEqual(len(aj["description"]), 280)
        self.assertNotIn("glissand", json.dumps(aj).lower() + (APP / "README.md").read_text().lower(),
                         "withdrawn etymology leaked back in")


class GliserPersistenceWave(unittest.TestCase):
    """Root-level wiring for the persistence wave (R5 discharged): the things
    the ROOT must know without duplicating the app's deep suite -- provenance
    pin hygiene, manifest honesty, doc-sweep truthfulness, and the house
    format of the new probe script."""

    def test_engine_sha_pin_matches_source(self):
        """_provenance.engine_sha256 must equal the ACTUAL shipped app.c
        (previously manual hygiene per commit 05e9ff8; now enforced)."""
        import hashlib
        aj = json.loads((APP / "app.json").read_text())
        pin = aj["_provenance"]["engine_sha256"]
        actual = hashlib.sha256((APP / "src" / "app.c").read_bytes()).hexdigest()
        self.assertEqual(pin, actual,
                         "engine_sha256 provenance pin drifted from src/app.c -- "
                         "repin in the same commit as any engine edit")

    def test_manifest_declares_session_save_without_identity_drift(self):
        """Honest features entry + UNCHANGED schema-of-app fields: this wave
        performs NO version-publish/identity acts (fence law). The identity
        family itself was assigned by the owner hub-post directive (PR #19,
        FM-1_17x) -- this test pins THAT assignment so neither side drifts."""
        aj = json.loads((APP / "app.json").read_text())
        self.assertIn("session-save", aj["features"])
        self.assertEqual(aj["version"], "0.2", "version tracks the released single source of truth (owner release word 2026-12-25; no FURTHER publish acts)")
        self.assertEqual(aj["store_magic"], "0x474C5352", "'GLSR' anchor must not drift")
        self.assertEqual(aj["data_family"], "GLSR")
        self.assertEqual(aj["product"], "FM-1_170",
                         "assigned identity family FM-1_17x (PR #19) must not drift")
        self.assertEqual(aj["board_prefix"], "FM-1_17")
        note = aj["_provenance"]["persistence_note"]
        self.assertNotIn("WITHOUT saves", note,
                         "stale save-less posture leaked back into provenance")
        self.assertIn("settings_save", note)

    def test_docs_sweep_is_truthful(self):
        """TECHNICAL.md section 10 describes the SHIPPED architecture (sanctioned
        writer, silence gates, LED confirm) and the old 'would be a lie'
        posture is gone; README gains the SAVE row and drops 'does not save'."""
        tech = (APP / "TECHNICAL.md").read_text()
        sec10 = tech[tech.index("## 10."):tech.index("## 11.")]
        for token in ["settings_save", "settings_load", "GL-PERSIST", "fm1_led_key",
                      "ag_erase_gate_wait", "output_silent", "CRC-8", "dedupe"]:
            self.assertIn(token, sec10, f"section 10 must document {token!r}")
        # the OLD posture must be gone as an ASSERTION (quoting it as discharged
        # history inside section 10 is legitimate and expected):
        self.assertNotIn("**The POC ships WITHOUT saves.**", tech)
        self.assertNotIn("## 10. Persistence decision (R5)", tech)
        self.assertIn("## 10. Session persistence (R5 DISCHARGED)", tech)
        readme = (APP / "README.md").read_text()
        self.assertIn("**SAVE**", readme, "README control table must gain the SAVE row")
        self.assertNotIn("It does not save", readme)
        # the deliberately-unused list SHRINKS truthfully as features land:
        # SAVE landed in the persistence wave, REC landed in the G1 race-modes
        # wave (race clock), LFO landed in the S1 sound wave (modulation),
        # EDIT landed in the S2 pattern-bank wave (tool bench), ARP landed in
        # the S2 sound wave (acid line); the rest stay documented-unused until
        # they earn rows
        unused_line = next(l for l in readme.splitlines() if "deliberately do nothing" in l)
        for kept in ["SEQ"]:
            self.assertIn(kept, unused_line, f"{kept} must remain documented-unused")
        self.assertNotIn("SAVE", unused_line, "SAVE is mapped now -- the list must shrink")
        self.assertNotIn("REC", unused_line, "REC races now (G1) -- the list must shrink")
        self.assertNotIn("LFO", unused_line, "LFO modulates now (S1) -- the list must shrink")
        self.assertNotIn("EDIT", unused_line, "EDIT is the tool bench now (S2) -- the list must shrink")
        self.assertNotIn("ARP", unused_line, "ARP is the acid line now (S2) -- the list must shrink")
        self.assertIn("**REC**", readme, "README control table must gain the REC row")
        self.assertIn("**LFO**", readme, "README control table must gain the LFO row")
        self.assertIn("**ARP**", readme, "README control table must gain the ARP row")

    def test_persistence_probe_script_house_format(self):
        """House shot-script law: every event line carries an '<ms>' timestamp
        prefix (bare keywords are silently skipped by the host rig); the script
        ends with 'end' and exercises the SAVE surface (btn 9)."""
        p = APP / "scripts" / "z-gliser_persist.txt"
        self.assertTrue(p.exists(), "persistence probe script missing")
        events = [l for l in p.read_text().splitlines()
                  if l.strip() and not l.strip().startswith("#")]
        self.assertTrue(events)
        for line in events:
            self.assertRegex(line.strip(), r"^\d+\s+\S+",
                             f"event line lacks the '<ms>' prefix (silently skipped): {line!r}")
        self.assertTrue(events[-1].strip().endswith("end"))
        self.assertTrue(any("btn 9" in e for e in events), "script must exercise SAVE")


class GliserRaceWave(unittest.TestCase):
    """Root-level wiring for the G1 race-modes wave: the things the ROOT must
    know without duplicating the app's deep suite -- the new probe script's
    house format (<ms> prefixes, exercised surfaces) and manifest honesty about
    the shipped feature. Identity/version fields stay untouched: this wave
    performs NO publish acts (the gliser-v0.1 tag remains owner-gated and the
    merge-freeze holds this branch at draft-PR stage)."""

    def test_race_probe_script_house_format(self):
        p = APP / "scripts" / "z-gliser_race.txt"
        self.assertTrue(p.exists(), "race probe script missing")
        events = [l for l in p.read_text().splitlines()
                  if l.strip() and not l.strip().startswith("#")]
        self.assertTrue(events)
        for line in events:
            self.assertRegex(line.strip(), r"^\d+\s+\S+",
                             f"event line lacks the '<ms>' prefix (silently skipped): {line!r}")
        self.assertTrue(events[-1].strip().endswith("end"))
        # the surfaces the witnesses rely on must be exercised in-script:
        # REC arm (13), PLAY (12), HOME (8), SAVE (9), player notes via MIDI
        text = "\n".join(events)
        for needle in ("btn 13", "btn 12", "btn 8", "btn 9", "midi 0x90"):
            self.assertIn(needle, text, f"race script must exercise {needle!r}")

    def test_manifest_declares_ghost_races_without_identity_drift(self):
        aj = json.loads((APP / "app.json").read_text())
        self.assertIn("ghost-races", aj["features"],
                      "the shipped race feature must be an honest manifest row")
        self.assertEqual(aj["version"], "0.2", "version tracks the released single source of truth (owner release word 2026-12-25; no FURTHER publish acts)")
        self.assertEqual(aj["store_magic"], "0x474C5352", "'GLSR' anchor must not drift")
        self.assertEqual(aj["product"], "FM-1_170",
                         "assigned identity family FM-1_17x (PR #19) must not drift")


class GliserSoundWave(unittest.TestCase):
    """Root-level wiring for the S0+S1 sound wave: the things the ROOT must
    know without duplicating the app's deep suite -- the new probe/fixture
    scripts' house format (<ms> prefixes, exercised surfaces), the golden-audio
    fixtures committed with an intact manifest, and manifest honesty about the
    modulation feature. Identity/version fields stay untouched: NO publish acts
    in this wave (the gliser-v0.1 tag act already happened on trunk; nothing
    here re-tags or re-releases)."""

    def test_sound_wave_scripts_house_format(self):
        audio = APP / "scripts" / "z-gliser_audio.txt"
        mod = APP / "scripts" / "z-gliser_mod.txt"
        self.assertTrue(audio.exists(), "golden-audio phrase script missing")
        self.assertTrue(mod.exists(), "modulation witness script missing")
        for p, needles in ((audio, ("btn 12", "midi 0x90")),
                           (mod, ("btn 5", "btn 12", "midi 0x90"))):
            events = [l for l in p.read_text().splitlines()
                      if l.strip() and not l.strip().startswith("#")]
            self.assertTrue(events)
            for line in events:
                self.assertRegex(line.strip(), r"^\d+\s+\S+",
                                 f"{p.name}: event line lacks the '<ms>' prefix "
                                 f"(silently skipped): {line!r}")
            self.assertTrue(events[-1].strip().endswith("end"),
                            f"{p.name} must end with 'end'")
            text = "\n".join(events)
            for needle in needles:
                self.assertIn(needle, text, f"{p.name} must exercise {needle!r}")

    def test_golden_fixtures_committed_with_intact_manifest(self):
        """The checked-in WAV golden + its machine-written MANIFEST are part of
        the tree (the app suite proves sample-exact stability against them);
        the ROOT only asserts the artifacts exist and agree."""
        import hashlib
        golden = APP / "tests" / "golden" / "gliser_audio.wav"
        manifest = APP / "tests" / "golden" / "MANIFEST.txt"
        self.assertTrue(golden.exists(), "golden-audio fixture not committed")
        self.assertTrue(manifest.exists(), "golden MANIFEST not committed")
        line = next(l for l in manifest.read_text().splitlines()
                    if l.startswith("gliser_audio.wav"))
        fields = dict(kv.split("=", 1) for kv in line.split()[1:])
        self.assertEqual(hashlib.sha256(golden.read_bytes()).hexdigest(),
                         fields["sha256"], "golden wav drifted from its MANIFEST")

    def test_manifest_declares_lfo_modulation_without_identity_drift(self):
        aj = json.loads((APP / "app.json").read_text())
        self.assertIn("lfo-modulation", aj["features"],
                      "the shipped modulation feature must be an honest manifest row")
        self.assertEqual(aj["version"], "0.2", "version tracks the released single source of truth (owner release word 2026-12-25; no FURTHER publish acts)")
        self.assertEqual(aj["store_magic"], "0x474C5352", "'GLSR' anchor must not drift")
        self.assertEqual(aj["data_family"], "GLSR")
        self.assertEqual(aj["product"], "FM-1_170",
                         "assigned identity family FM-1_17x (PR #19) must not drift")
        note = aj["_provenance"].get("sound_wave_note", "")
        self.assertTrue(note, "the sound-wave provenance note must exist")
        self.assertIn("deferr", note.lower(),
                      "the schema-v3 persistence verdict (include OR defer) must "
                      "be written down, not improvised")


class GliserSliceWave(unittest.TestCase):
    """Root-level wiring for the P3 HYP-flavour sound slice: the things the
    ROOT must know without duplicating the app's deep suite -- the new witness
    script's house format (+ its isolation claim), manifest honesty about the
    two new sound features, and the ANNOUNCED golden re-baseline pair (the
    regen ritual demands the old/new shas be written down somewhere durable;
    the root enforces that the provenance announcement and the committed
    MANIFEST agree). Identity/version fields stay untouched: NO publish acts."""

    def test_slice_script_house_format_and_isolation(self):
        p = APP / "scripts" / "z-gliser_slice.txt"
        self.assertTrue(p.exists(), "HYP-slice witness script missing")
        events = [l for l in p.read_text().splitlines()
                  if l.strip() and not l.strip().startswith("#")]
        self.assertTrue(events)
        for line in events:
            self.assertRegex(line.strip(), r"^\d+\s+\S+",
                             f"{p.name}: event line lacks the '<ms>' prefix "
                             f"(silently skipped): {line!r}")
        self.assertTrue(events[-1].strip().endswith("end"),
                        f"{p.name} must end with 'end'")
        text = "\n".join(events)
        # surfaces the slice witness relies on: transport, KNOB2 sea taps,
        # player melody ...
        for needle in ("btn 12", "enc 3", "midi 0x90"):
            self.assertIn(needle, text, f"{p.name} must exercise {needle!r}")
        # ... and NOTHING that arms persistence or racing (the probe driver
        # asserts the same isolation at runtime; the root pins the script):
        for forbidden in ("btn 8", "btn 9", "btn 13"):
            self.assertNotIn(forbidden, text,
                             f"{p.name} must stay persistence/race-neutral "
                             f"(no {forbidden!r})")

    def test_manifest_declares_hyp_slice_without_identity_drift(self):
        aj = json.loads((APP / "app.json").read_text())
        for feat in ("grain-bed", "chord-drift"):
            self.assertIn(feat, aj["features"],
                          "the shipped slice features must be honest manifest rows")
        self.assertEqual(aj["version"], "0.2", "version tracks the released single source of truth (owner release word 2026-12-25; no FURTHER publish acts)")
        self.assertEqual(aj["store_magic"], "0x474C5352", "'GLSR' anchor must not drift")
        self.assertEqual(aj["data_family"], "GLSR")
        self.assertEqual(aj["product"], "FM-1_170",
                         "assigned identity family FM-1_17x must not drift")
        note = aj["_provenance"].get("hyp_slice_note", "")
        self.assertTrue(note, "the slice-wave provenance note must exist")
        self.assertIn("defer", note.lower(),
                      "the A3 + persistence deferral verdicts must be WRITTEN "
                      "DOWN, not improvised")

    def test_golden_rebaseline_pair_is_announced_and_consistent(self):
        """The regen ritual's documentation half: engine_source must announce
        the OLD->NEW golden sha pair, and the committed MANIFEST must carry
        the NEW sha (a silent golden update is a suite violation; an
        UNANNOUNCED one is worse)."""
        import hashlib
        aj = json.loads((APP / "app.json").read_text())
        src = aj["_provenance"]["engine_source"]
        m = re.search(r"old sha256 ([0-9a-f]{8})\.\.\. -> new ([0-9a-f]{8})\.\.\.", src)
        self.assertIsNotNone(m,
                             "engine_source must ANNOUNCE the golden re-baseline "
                             "pair (regen ritual, TECHNICAL.md 15.2)")
        manifest = APP / "tests" / "golden" / "MANIFEST.txt"
        line = next(l for l in manifest.read_text().splitlines()
                    if l.startswith("gliser_audio.wav"))
        fields = dict(kv.split("=", 1) for kv in line.split()[1:])
        self.assertTrue(fields["sha256"].startswith(m.group(2)),
                        "committed golden sha disagrees with the announced NEW sha")
        golden = APP / "tests" / "golden" / "gliser_audio.wav"
        self.assertEqual(hashlib.sha256(golden.read_bytes()).hexdigest(),
                         fields["sha256"], "golden wav drifted from its MANIFEST")


class GliserProgressWave(unittest.TestCase):
    """Root-level wiring for the G2 progression & scoring wave: the things
    the ROOT must know without duplicating the app's deep suite -- the new
    witness script's house format (<ms> prefixes, exercised surfaces), the
    WRITTEN-DOWN storage-stance verdict in the manifest (runtime-only deferral
    with the frozen-length figure, per the storage clause), and the doc-sweep
    truthfulness of the three new public surfaces. Identity/version fields stay
    untouched: NO publish acts (the owner-gated next drop awaits his call)."""

    def test_progression_script_house_format(self):
        p = APP / "scripts" / "z-gliser_prog.txt"
        self.assertTrue(p.exists(), "progression witness script missing")
        events = [l for l in p.read_text().splitlines()
                  if l.strip() and not l.strip().startswith("#")]
        self.assertTrue(events)
        for line in events:
            self.assertRegex(line.strip(), r"^\d+\s+\S+",
                             f"{p.name}: event line lacks the '<ms>' prefix "
                             f"(silently skipped): {line!r}")
        self.assertTrue(events[-1].strip().endswith("end"),
                        f"{p.name} must end with 'end'")
        # surfaces the witness relies on: transport arm/play, REC (race),
        # HOME (dock rhythm), SEL (page cycle), player notes, KNOB4 pattern
        # taps and shots for the pixel legs. Unlike the slice script this one
        # INTENTIONALLY carries persistence/race surfaces (it witnesses the
        # fin arithmetic and the dock rhythm); its isolation claim is the
        # double-run itself, asserted inside the probe driver.
        text = "\n".join(events)
        for needle in ("btn 12", "btn 13", "btn 8", "btn 3", "midi 0x90",
                       "enc 4", "shot"):
            self.assertIn(needle, text,
                          f"{p.name} must exercise {needle!r}")

    def test_manifest_declares_progression_with_written_storage_verdict(self):
        aj = json.loads((APP / "app.json").read_text())
        for feat in ("session-stats", "records-board", "milestone-unlocks"):
            self.assertIn(feat, aj["features"],
                          "the shipped progression features must be honest "
                          "manifest rows")
        self.assertEqual(aj["version"], "0.2", "version tracks the released single source of truth (owner release word 2026-12-25; no FURTHER publish acts)")
        self.assertEqual(aj["store_magic"], "0x474C5352", "'GLSR' anchor must not drift")
        self.assertEqual(aj["data_family"], "GLSR")
        self.assertEqual(aj["product"], "FM-1_170",
                         "assigned identity family FM-1_17x must not drift")
        note = aj["_provenance"].get("progression_note", "")
        self.assertTrue(note, "the progression-wave provenance note must exist")
        low = note.lower()
        self.assertIn("runtime-only", low,
                      "the STORAGE-STANCE verdict must be written down "
                      "(runtime-only + derived-from-existing-record), not "
                      "improvised mid-wave")
        self.assertIn("54", note,
                      "the frozen schema-v2 length figure must appear in the "
                      "verdict (the clause demands the stance be prominent)")
        src = aj["_provenance"]["engine_source"]
        self.assertIn("G2 progression wave", src,
                      "engine_source must announce the wave")
        self.assertIn("UNCHANGED", src[src.index("G2 progression wave"):],
                      "engine_source must state the golden-audio fixture was "
                      "NOT re-baselined by this wave")

    def test_docs_sweep_covers_the_new_surfaces(self):
        """README gains the musician-voice rows (SEL three pages + Keeping
        score section); TECHNICAL.md gains the engineering home with the
        prominent verdict; CREDITS.md cites the studied cadence shape."""
        readme = (APP / "README.md").read_text()
        sel_row = next(l for l in readme.splitlines() if l.startswith("| **SEL**"))
        self.assertIn("crossing log", sel_row.lower(),
                      "README control table must document the grown SEL job")
        self.assertIn("## Keeping score", readme,
                      "README must carry the musician-voice progression rows")
        tech = (APP / "TECHNICAL.md").read_text()
        self.assertIn("## 17. Progression & scoring", tech,
                      "TECHNICAL.md must carry the engineering home")
        v = tech[tech.index("### 17.6"):]
        v = v[:v.index("### 17.7")]
        self.assertIn("STORAGE-STANCE VERDICT", v,
                      "the verdict must be PROMINENT per the storage clause")
        self.assertIn("V3 DESIGN SKETCH", v,
                      "the deferred branch demands a documented v3 sketch")
        credits = (APP / "CREDITS.md").read_text()
        self.assertIn("Milestone-cadence shape", credits,
                      "CREDITS.md must cite the studied pattern where leaned on")


class GliserPatternWave(unittest.TestCase):
    """S2 pattern-bank wave root wiring (house idiom: mirror the G2 wave class
    -- script house format + manifest honesty without identity drift + docs
    sweep coverage). The deep bank/bench mirrors live in the app suite
    (PatternBank); here the ROOT only verifies the delivery contract."""

    def test_bank_script_house_format(self):
        p = APP / "scripts" / "z-gliser_bank.txt"
        self.assertTrue(p.exists(), "pattern-bank witness script missing")
        events = [l for l in p.read_text().splitlines()
                  if l.strip() and not l.strip().startswith("#")]
        self.assertTrue(events)
        for line in events:
            self.assertRegex(line.strip(), r"^\d+\s+\S+",
                             f"{p.name}: event line lacks the '<ms>' prefix "
                             f"(silently skipped): {line!r}")
        self.assertTrue(events[-1].strip().endswith("end"),
                        f"{p.name} must end with 'end'")
        # declared surfaces ONLY: transport, bench taps, race arm/refusal,
        # slot turn, dock (HOME = btn 8 per platform.c; SAVE = btn 9 is NOT
        # used -- the dock's arm-if-dirty path witnesses the write). No SEL
        # page cycles, no MIDI, no shots (audio+trace witness; pixel culture
        # belongs to the gear/livery legs). Its isolation claim is the
        # double-run itself, asserted inside the probe driver.
        text = "\n".join(events)
        for needle in ("btn 12", "btn 6", "btn 13", "enc 4", "btn 8"):
            self.assertIn(needle, text,
                          f"{p.name} must exercise {needle!r}")
        for stray in ("shot", "midi", "btn 3", "btn 9", "btn 5", "btn 10",
                      "btn 11"):
            self.assertNotIn(stray, text,
                             f"{p.name} declares surfaces it must not use: {stray!r}")

    def test_manifest_declares_pattern_bank_without_identity_drift(self):
        aj = json.loads((APP / "app.json").read_text())
        for feat in ("pattern-bank", "groove-tools"):
            self.assertIn(feat, aj["features"],
                          "the shipped S2 features must be honest manifest rows")
        self.assertEqual(aj["version"], "0.2", "version tracks the released single source of truth (owner release word 2026-12-25; no FURTHER publish acts)")
        self.assertEqual(aj["store_magic"], "0x474C5352", "'GLSR' anchor must not drift")
        self.assertEqual(aj["data_family"], "GLSR")
        self.assertEqual(aj["product"], "FM-1_170",
                         "assigned identity family FM-1_17x must not drift")
        note = aj["_provenance"].get("pattern_bank_note", "")
        self.assertTrue(note, "the S2-wave provenance note must exist")
        low = note.lower()
        self.assertIn("runtime-only", low,
                      "the STORAGE-STANCE verdict must be written down "
                      "(runtime-only), not improvised mid-wave")
        self.assertIn("54", note,
                      "the frozen schema-v2 length figure must appear in the "
                      "verdict (the clause demands the stance be prominent)")
        src = aj["_provenance"]["engine_source"]
        self.assertIn("S2 pattern-bank wave", src,
                      "engine_source must announce the wave")
        self.assertIn("UNCHANGED", src[src.index("S2 pattern-bank wave"):],
                      "engine_source must state the golden-audio fixture was "
                      "NOT re-baselined by this wave")

    def test_docs_sweep_covers_the_new_surfaces(self):
        """README gains the musician-voice rows (EDIT wheel + the shelf/tide
        section + the honesty-corner runtime statement); TECHNICAL.md gains
        the engineering home with the PROMINENT verdict; CREDITS.md cites the
        studied verb-family scope and the VARY adaptation WITH its divergence
        noted."""
        readme = (APP / "README.md").read_text()
        edit_row = next(l for l in readme.splitlines() if l.startswith("| **EDIT**"))
        self.assertIn("workbench", edit_row.lower(),
                      "README control table must document the EDIT job")
        self.assertIn("## A tune that keeps a few readings", readme,
                      "README must carry the musician-voice bank/tide rows")
        honesty = readme[readme.index("## Honesty corner"):]
        self.assertIn("workbench", honesty.lower(),
                      "the honesty corner must state what the bench does NOT keep")
        tech = (APP / "TECHNICAL.md").read_text()
        self.assertIn("## 18. Pattern bank + tool bench", tech,
                      "TECHNICAL.md must carry the engineering home")
        v = tech[tech.index("### 18.6"):]
        v = v[:v.index("### 18.7")]
        self.assertIn("STORAGE-STANCE VERDICT", v,
                      "the verdict must be PROMINENT per the storage clause")
        self.assertIn("RUNTIME-ONLY", v)
        self.assertIn("54", v, "the frozen length figure must appear in the verdict")
        credits = (APP / "CREDITS.md").read_text()
        self.assertIn("Fune study", credits,
                      "CREDITS.md must cite the studied verb-family scope")
        self.assertIn("VARY dice-discipline", credits,
                      "CREDITS.md must cite the DT rolling discipline where leaned on")


if __name__ == "__main__":
    unittest.main()
