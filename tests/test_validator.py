#!/usr/bin/env python3
"""Unit tests for tools/validate_catalog.py against tests/fixtures/.

Run from the repo root:

    python3 -m unittest discover -s tests -v

The fixtures are hand-made TEST DATA (see tests/fixtures/README.md): fake URLs on
example.invalid, hashes that are real SHA-256 digests of marker strings rather than
of any firmware. These tests assert the validator's behaviour, never present the
fixture data as real (SPEC §13 AC-18).
"""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
VALIDATOR = REPO_ROOT / "tools" / "validate_catalog.py"
FIXTURES = REPO_ROOT / "tests" / "fixtures"
SCHEMA = REPO_ROOT / "docs" / "catalog.schema.json"


def run_validator(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(VALIDATOR), *args],
        capture_output=True, text=True, timeout=60,
    )


class ValidatorTestCases(unittest.TestCase):
    def setUp(self):
        self.assertTrue(VALIDATOR.is_file(), f"missing {VALIDATOR}")
        self.assertTrue(SCHEMA.is_file(), f"missing {SCHEMA}")

    # ---- happy paths ----------------------------------------------------

    def test_valid_fixture_passes(self):
        result = run_validator(str(FIXTURES / "catalog.valid.json"))
        self.assertEqual(result.returncode, 0, msg=result.stdout + result.stderr)
        self.assertIn("OK", result.stdout)
        self.assertIn("2 firmware entries", result.stdout)

    def test_default_target_is_site_catalog(self):
        # The committed site catalog must validate at any time — its firmware
        # count changes on every release (CI-regenerated), so never hard-code it.
        result = run_validator()
        self.assertEqual(result.returncode, 0, msg=result.stdout + result.stderr)
        self.assertIn("site/catalog.json", result.stdout)
        self.assertIn("OK", result.stdout)

    def test_quiet_mode_prints_nothing_on_success(self):
        result = run_validator("--quiet", str(FIXTURES / "catalog.valid.json"))
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.strip(), "")

    def test_multiple_files_reports_worst_exit(self):
        result = run_validator(
            str(FIXTURES / "catalog.valid.json"),
            str(FIXTURES / "catalog.zero-hash.json"),
        )
        self.assertEqual(result.returncode, 1)
        self.assertIn("OK", result.stdout)
        self.assertIn("FAILED", result.stdout)

    # ---- SPEC-mandated rejections ----------------------------------------

    def test_zeroed_hash_is_rejected(self):
        """SPEC §6: 'validate_catalog.py rejects sha256 of all-zeroes'."""
        result = run_validator(str(FIXTURES / "catalog.zero-hash.json"))
        self.assertEqual(result.returncode, 1)
        self.assertIn("all-zeroes SHA-256", result.stdout)
        self.assertIn("placeholder", result.stdout)

    def test_zero_size_is_rejected(self):
        result = run_validator(_mutate({"size_bytes": 0}))
        self.assertEqual(result.returncode, 1)
        self.assertIn("minimum", result.stdout + result.stderr)

    def test_duplicate_ids_are_rejected(self):
        result = run_validator(str(FIXTURES / "catalog.broken.json"))
        self.assertEqual(result.returncode, 1)
        self.assertIn("duplicate firmware id", result.stdout)

    def test_non_http_artifact_url_is_rejected(self):
        result = run_validator(str(FIXTURES / "catalog.broken.json"))
        self.assertEqual(result.returncode, 1)
        out = result.stdout
        self.assertIn("ftp://", out)
        self.assertIn("http(s)", out)

    # ---- schema-level failures -------------------------------------------

    def test_broken_fixture_fails_with_every_problem_reported(self):
        result = run_validator(str(FIXTURES / "catalog.broken.json"))
        self.assertEqual(result.returncode, 1)
        out = result.stdout
        # Every family of deliberate violation must be named in one run:
        for needle in (
            "expected const 1",       # schema_version: 2
            "not an ISO-8601",        # updated: "not-a-date"
            "does not match pattern", # id / version / identity / sha256 patterns
            "minItems",               # tags: []
            "below the minimum",      # size_bytes: 0
            "is not one of",          # boards: ["amiga"], format: "zip"
            "missing required property 'min_subcore'",
            "not an absolute URI",    # source without scheme
            "ftp://",                 # non-http artifact URL (semantic check)
            "duplicate firmware id",  # fixture-two twice (semantic check)
        ):
            self.assertIn(needle, out, f"missing problem report containing {needle!r}")
        # And it should be a lot of them — one run, every mistake.
        self.assertGreaterEqual(out.count("\n  $"), 10)

    def test_missing_required_field_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "catalog.json"
            doc = json.loads((FIXTURES / "catalog.valid.json").read_text())
            del doc["firmwares"][0]["min_subcore"]
            path.write_text(json.dumps(doc))
            result = run_validator(str(path))
            self.assertEqual(result.returncode, 1)
            self.assertIn("min_subcore", result.stdout)

    def test_malformed_json_is_reported_not_crashed(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "catalog.json"
            path.write_text("{ this is not json")
            result = run_validator(str(path))
            self.assertEqual(result.returncode, 1)
            self.assertIn("not valid JSON", result.stdout)

    def test_missing_file_exits_2(self):
        result = run_validator("/nonexistent/catalog.json")
        self.assertEqual(result.returncode, 2)

    def test_relative_uri_is_rejected(self):
        result = run_validator(_mutate({"url": "/relative/path.fwsc"}))
        self.assertEqual(result.returncode, 1)
        self.assertIn("absolute URI", result.stdout)

    # ---- browser-play fields (two-tier architecture, 2026-12-23 course correction) ----

    def test_play_fields_present_and_valid_pass(self):
        # catalog.valid.json's second entry carries play_url/sim_url/emulator_fallback;
        # the whole file must still validate (fields are OPTIONAL and additive).
        result = run_validator(str(FIXTURES / "catalog.valid.json"))
        self.assertEqual(result.returncode, 0, msg=result.stdout + result.stderr)

    def test_non_https_play_url_is_rejected(self):
        result = run_validator(_entry_mutate({"play_url": "http://insecure.example/x"}))
        self.assertEqual(result.returncode, 1)
        self.assertIn("not an https:// URL", result.stdout)

    def test_non_https_sim_url_is_rejected(self):
        result = run_validator(_entry_mutate({"sim_url": "/sim/local"}))
        self.assertEqual(result.returncode, 1)
        self.assertIn("not an https:// URL", result.stdout)

    def test_emulator_fallback_must_be_boolean(self):
        result = run_validator(_entry_mutate({"emulator_fallback": "yes"}))
        self.assertEqual(result.returncode, 1)
        self.assertIn("expected type boolean", result.stdout)

    # ---- gallery screenshots + provenance hints (M3 sweep fix, 2026-12-23) ----

    def test_screenshots_and_provenance_present_and_valid_pass(self):
        # catalog.valid.json's second entry carries screenshots[]/provenance;
        # the whole file must still validate (fields are OPTIONAL and additive).
        result = run_validator(str(FIXTURES / "catalog.valid.json"))
        self.assertEqual(result.returncode, 0, msg=result.stdout + result.stderr)

    def test_non_https_screenshot_is_rejected(self):
        result = run_validator(_entry_mutate({"screenshots": ["http://insecure.example/screen.png"]}))
        self.assertEqual(result.returncode, 1)
        self.assertIn("not an https:// URL", result.stdout)
        self.assertIn("screenshots[0]", result.stdout)

    def test_non_https_provenance_ci_run_is_rejected(self):
        result = run_validator(_entry_mutate({"provenance": {"ci_run": "ftp://example.invalid/run/1"}}))
        self.assertEqual(result.returncode, 1)
        self.assertIn("not an https:// URL", result.stdout)


def _entry_mutate(entry_changes: dict) -> str:
    """Write a temp catalog = valid fixture's FIRST entry with top-level fields changed."""
    doc = json.loads((FIXTURES / "catalog.valid.json").read_text())
    doc["firmwares"][0].update(entry_changes)
    tmp = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False)
    tmp.write(json.dumps(doc))
    tmp.close()
    return tmp.name


def _mutate(entry_changes: dict) -> str:
    """Write a temp catalog = valid fixture with one artifact field changed."""
    doc = json.loads((FIXTURES / "catalog.valid.json").read_text())
    doc["firmwares"][0]["artifact"].update(entry_changes)
    tmp = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False)
    tmp.write(json.dumps(doc))
    tmp.close()
    return tmp.name


if __name__ == "__main__":
    unittest.main()