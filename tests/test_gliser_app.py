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


if __name__ == "__main__":
    unittest.main()
