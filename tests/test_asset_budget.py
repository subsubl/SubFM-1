#!/usr/bin/env python3
"""Unit tests for the asset-budget gate in tools/build_app.py (WP-B B2).

Run from the repo root:

    python3 -m unittest discover -s tests -v

Covers, purely in python against hand-made fixtures under
tests/fixtures/asset_budget/ (obviously synthetic payloads -- see
tests/fixtures/README.md):

  1. the ratified q5 defaults (fonts 24 / icons 8 / splash 16 / backdrop 32,
     total 64 KiB) and their agreement with img2subcore.py's report ceilings
     (drift guard between converter and gate);
  2. marker scanning: exact-contract parsing, duplicate-provenance counting
     once, and the exact-or-error rule for malformed markers;
  3. threshold comparisons: under-ceiling passes and returns the per-class
     measurement; over-ceiling on ONE class fails exit 6; over-ceiling on the
     TOTAL only (every class individually under) also fails exit 6;
  4. app.json asset_budget declaration handling: merges over defaults,
     rejects non-object / unknown-key / non-negative-integer violations in
     load_app (exit 2) BEFORE any build work.

The negative controls are the acceptance evidence for B2: an over-ceiling
fixture tree makes gate_asset_budget() raise SystemExit(6) with a per-class
breakdown naming the offending class; the under-ceiling tree passes.
"""

import contextlib
import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "tools"))

import build_app  # noqa: E402  (path juggling above must come first)

FIXTURES = REPO_ROOT / "tests" / "fixtures" / "asset_budget"

# Obviously synthetic identity -- never a real claimed identity (SPEC AC-18).
FAKE_APP_ID = "assetprobe"
FAKE_META = {
    "product": "ZZ-1_990", "board_prefix": "ZZ-1_99", "data_family": "TEST",
    "screen_name": "TEST NAME", "screen_colour": "0xBEEF",
    "screen_colour2": "0xCAFE", "store_magic": "0xDEADBEEF",
    "package_stem": FAKE_APP_ID,
    "name": "ASSETPROBE", "version": "0.1", "author": "test", "license": "GPL-3.0-only",
    "description": "fixture app for gate tests", "tags": ["test"],
    "min_subcore": "subcore-v0.1", "channel": "dev",
}


class RepoScratch(unittest.TestCase):
    """Builds a throwaway repo skeleton (ROOT/apps/<id>) around fixtures."""

    def make_repo(self, header_names=(), app_json_extra=None, subdir=""):
        tmp = Path(tempfile.mkdtemp(prefix="subfm1-gate-"))
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        apps = tmp / "apps" / FAKE_APP_ID / subdir
        apps.mkdir(parents=True)
        for name in header_names:
            shutil.copyfile(FIXTURES / name, apps / name)
        meta = dict(FAKE_META)
        if app_json_extra:
            meta.update(app_json_extra)
        (tmp / "apps" / FAKE_APP_ID / "app.json").write_text(json.dumps(meta))
        return tmp

    def gate(self, tmp, meta_extra=None, headers=()):
        """Run load_app + gate_asset_budget against a scratch repo (meta comes
        from the app.json ON DISK -- the declaration path is exercised too)."""
        old_root = build_app.ROOT
        build_app.ROOT = tmp
        out, err = io.StringIO(), io.StringIO()
        code = 0
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                _, meta = build_app.load_app(FAKE_APP_ID)
                if meta_extra:
                    meta.update(meta_extra)
                build_app.gate_asset_budget(FAKE_APP_ID, meta)
        except SystemExit as e:
            code = e.code or 0
        finally:
            build_app.ROOT = old_root
        return code, out.getvalue(), err.getvalue()


class DefaultsTest(unittest.TestCase):
    def test_q5_defaults_verbatim(self):
        self.assertEqual(build_app.ASSET_BUDGET_DEFAULTS_KB,
                         {"fonts_kb": 24, "icons_kb": 8, "splash_kb": 16,
                          "backdrop_kb": 32})
        # Ratified literals, verbatim: the per-class numbers sum to 80 while
        # the ratified TOTAL ceiling is 64 -- both carried as-is (the total is
        # the stricter binding constraint unless an app declares its own
        # budget; see effective_total_kb + test_total_binding_rule).
        self.assertEqual(sum(build_app.ASSET_BUDGET_DEFAULTS_KB.values()), 80)
        self.assertEqual(build_app.ASSET_BUDGET_TOTAL_DEFAULT_KB, 64)

    def test_class_vocabulary_matches_converter(self):
        self.assertEqual(build_app.ASSET_CLASSES,
                         ("font", "icon", "splash", "backdrop"))
        self.assertEqual(build_app.ASSET_CLASS_FOR_BUDGET_KEY,
                         {"fonts_kb": "font", "icons_kb": "icon",
                          "splash_kb": "splash", "backdrop_kb": "backdrop"})

    def test_no_drift_between_gate_and_converter_ceilings(self):
        # The converter's size report and the build gate must grade against
        # the SAME numbers forever (owner-ratified q5, 2026-12-23). Both tools
        # carry the ratified literals verbatim -- including the fact that the
        # per-class defaults sum to 80 while the ratified TOTAL is 64 (both
        # enforced literally; see build_app.effective_total_kb).
        try:
            import img2subcore
        except ImportError:
            self.skipTest("Pillow unavailable -- converter import skipped")
        mapped = {cls: build_app.ASSET_BUDGET_DEFAULTS_KB[f"{plural}_kb"]
                  for cls, plural in (("font", "fonts"), ("icon", "icons"),
                                      ("splash", "splash"), ("backdrop", "backdrop"))}
        self.assertEqual(img2subcore.CEILINGS_KB, mapped)
        self.assertEqual(sum(mapped.values()), 80)          # ratified literals
        self.assertEqual(img2subcore.TOTAL_CEILING_KB, 64)  # ratified total
        self.assertEqual(build_app.ASSET_BUDGET_TOTAL_DEFAULT_KB,
                         img2subcore.TOTAL_CEILING_KB)

    def test_effective_budget_merges_over_defaults(self):
        eff = build_app.effective_asset_budget({})
        self.assertEqual(eff, build_app.ASSET_BUDGET_DEFAULTS_KB)
        eff = build_app.effective_asset_budget(
            {"asset_budget": {"backdrop_kb": 48, "icons_kb": 4}})
        self.assertEqual(eff["backdrop_kb"], 48)
        self.assertEqual(eff["icons_kb"], 4)
        self.assertEqual(eff["fonts_kb"], 24)   # untouched key keeps default
        self.assertEqual(eff["splash_kb"], 16)

    def test_total_binding_rule(self):
        # No declaration -> the ratified 64 KiB total binds (STRICTER than the
        # 80 KiB sum of per-class defaults: conservative by default).
        self.assertEqual(build_app.effective_total_kb({}), 64)
        # Any declaration -> the app owns its budget; total = sum of effective
        # per-class ceilings (declaring higher necessarily raises the total).
        self.assertEqual(build_app.effective_total_kb(
            {"asset_budget": {"backdrop_kb": 64}}), 24 + 8 + 16 + 64)
        self.assertEqual(build_app.effective_total_kb(
            {"asset_budget": {"fonts_kb": 0, "icons_kb": 0,
                              "splash_kb": 0, "backdrop_kb": 0}}), 0)


class ScanTest(RepoScratch):
    def test_under_ceiling_scans_clean(self):
        tmp = self.make_repo(["under_ceiling.h"])
        old_root = build_app.ROOT
        build_app.ROOT = tmp
        try:
            markers, problems = build_app.scan_asset_markers(
                tmp / "apps" / FAKE_APP_ID)
        finally:
            build_app.ROOT = old_root
        self.assertEqual(problems, [])
        self.assertEqual(len(markers), 4)
        by_class = {}
        for m in markers:
            by_class[m["class"]] = by_class.get(m["class"], 0) + m["bytes"]
        self.assertEqual(by_class, {"font": 8192, "icon": 4096,
                                    "splash": 8192, "backdrop": 16384})
        self.assertTrue(all(m["sha256"] for m in markers),
                        "fixture markers must carry provenance sha256")

    def test_duplicate_provenance_counts_once(self):
        tmp = self.make_repo(["dup_a.h", "dup_b.h"])
        old_root = build_app.ROOT
        build_app.ROOT = tmp
        try:
            markers, problems = build_app.scan_asset_markers(
                tmp / "apps" / FAKE_APP_ID)
            code, out, err = self.gate(tmp, headers=("dup_a.h", "dup_b.h"))
        finally:
            build_app.ROOT = old_root
        self.assertEqual(problems, [])
        self.assertEqual(len(markers), 2, "scanner sees both pastes ...")
        self.assertEqual(code, 0, "... but identical provenance counts once")
        self.assertIn("icon 2.0/8 KiB", out)  # 2048 B counted, not 4096 B

    def test_malformed_marker_is_exact_or_error(self):
        tmp = self.make_repo(["malformed.h"])
        old_root = build_app.ROOT
        build_app.ROOT = tmp
        try:
            markers, problems = build_app.scan_asset_markers(
                tmp / "apps" / FAKE_APP_ID)
        finally:
            build_app.ROOT = old_root
        # three bad lines reported with file:line; the ONE well-formed line
        # is still collected (the file as a whole is rejected by the gate)
        self.assertEqual(len(problems), 3)
        self.assertTrue(all(p.startswith("malformed.h:") for p in problems))
        self.assertEqual(len(markers), 1)
        self.assertEqual(markers[0]["name"], "OK_LINE")


class GateThresholdTest(RepoScratch):
    def test_under_ceiling_passes_with_breakdown(self):
        tmp = self.make_repo(["under_ceiling.h"])
        code, out, err = self.gate(tmp, headers=("under_ceiling.h",))
        self.assertEqual(code, 0, err)
        # per-class breakdown printed on success too (visibility, not silence)
        self.assertIn("asset budget (4 marker(s)", out)
        self.assertIn("font 8.0/24 KiB", out)
        self.assertIn("icon 4.0/8 KiB", out)
        self.assertIn("splash 8.0/16 KiB", out)
        self.assertIn("backdrop 16.0/32 KiB", out)
        self.assertIn("total 36.0/64 KiB", out)
        self.assertNotIn("FAILED", err)

    def test_negative_control_one_class_over_exits_6(self):
        # backdrop 40000 B > 32 KiB ceiling; every other class + total fine.
        tmp = self.make_repo(["over_class.h"])
        code, out, err = self.gate(tmp, headers=("over_class.h",))
        self.assertEqual(code, 6)
        self.assertIn("asset-budget gate FAILED", err)
        self.assertIn("backdrop: 40,000 B measured vs 32 KiB", err)
        self.assertIn("OVER by 7,232 B", err)
        self.assertNotIn("TOTAL:", err, "total is fine here -- only the class violated")
        self.assertIn("--rle", err, "failure text must teach the fix")

    def test_negative_control_total_only_over_exits_6(self):
        # 20+7+15+30 KiB: every class individually UNDER its ceiling, but the
        # 72 KiB sum exceeds the 64 KiB total -> still a loud failure.
        tmp = self.make_repo(["over_total.h"])
        code, out, err = self.gate(tmp, headers=("over_total.h",))
        self.assertEqual(code, 6)
        self.assertIn("TOTAL: 73,728 B vs 64 KiB", err)
        self.assertIn("OVER by 8,192 B", err)
        for cls in ("font:", "icon:", "splash:", "backdrop:"):
            self.assertNotIn(cls + " ", err.split("TOTAL:")[0],
                             f"{cls} must NOT be reported over individually")

    def test_negative_control_declared_override_raises_the_bar(self):
        # Same over_class fixture, but app.json declares backdrop_kb: 64 ->
        # 40000 B is now UNDER the declared ceiling and the gate passes.
        tmp = self.make_repo(["over_class.h"],
                             app_json_extra={"asset_budget": {"backdrop_kb": 64}})
        code, out, err = self.gate(tmp, headers=("over_class.h",))
        self.assertEqual(code, 0, err)
        self.assertIn("backdrop 39.1/64 KiB", out)

    def test_malformed_marker_fails_closed_exit_6(self):
        tmp = self.make_repo(["malformed.h"])
        code, out, err = self.gate(tmp, headers=("malformed.h",))
        self.assertEqual(code, 6)
        self.assertIn("malformed SUBCORE-ASSET marker", err)
        self.assertIn("never silent", err)

    def test_no_assets_passes_silently_of_measure(self):
        # An app with zero markers (like every current SubFM-1 app) measures
        # zeros and passes -- additive rule: existing apps are unaffected.
        tmp = self.make_repo([])
        code, out, err = self.gate(tmp)
        self.assertEqual(code, 0, err)
        self.assertIn("total 0.0/64 KiB", out)


class DeclarationValidationTest(RepoScratch):
    """load_app must reject malformed asset_budget declarations BEFORE builds."""

    def run_load(self, extra):
        tmp = self.make_repo([], app_json_extra=extra)
        old_root = build_app.ROOT
        build_app.ROOT = tmp
        err = io.StringIO()
        code = 0
        try:
            with contextlib.redirect_stderr(err):
                build_app.load_app(FAKE_APP_ID)
        except SystemExit as e:
            code = e.code or 0
        finally:
            build_app.ROOT = old_root
        return code, err.getvalue()

    def test_absent_declaration_is_fine(self):
        code, err = self.run_load(None)
        self.assertEqual(code, 0, err)

    def test_valid_partial_declaration_is_fine(self):
        code, err = self.run_load({"asset_budget": {"fonts_kb": 32}})
        self.assertEqual(code, 0, err)

    def test_non_object_rejected(self):
        code, err = self.run_load({"asset_budget": [24, 8, 16, 32]})
        self.assertEqual(code, 2)
        self.assertIn("must be an object", err)

    def test_unknown_key_rejected(self):
        code, err = self.run_load({"asset_budget": {"sample_kb": 8}})
        self.assertEqual(code, 2)
        self.assertIn("unknown key(s) ['sample_kb']", err)

    def test_negative_and_non_integer_rejected(self):
        for bad in ({"fonts_kb": -1}, {"fonts_kb": 12.5}, {"fonts_kb": "24"},
                    {"fonts_kb": True}):
            code, err = self.run_load({"asset_budget": bad})
            self.assertEqual(code, 2, f"{bad} must be rejected")
            self.assertIn("non-negative integer", err)

    def test_zero_ceiling_allowed_but_gates_any_asset(self):
        # A 0 KiB declaration is legal (an app that ships NO art of a class);
        # combined with the under_ceiling fixture it must fail loudly.
        tmp = self.make_repo(["under_ceiling.h"],
                             app_json_extra={"asset_budget": {"fonts_kb": 0}})
        code, out, err = self.gate(tmp, headers=("under_ceiling.h",))
        self.assertEqual(code, 6)
        self.assertIn("font: 8,192 B measured vs 0 KiB", err)


LICENCE_FIXTURES = REPO_ROOT / "tests" / "fixtures" / "asset_license"


class LicenceLedgerGateTest(RepoScratch):
    """Amendment (Learn-from-13 systemic-debt finding): the gate surfaces the
    licence class per asset and fails CLOSED (exit 7 -- distinct from size
    violations' exit 6) on any DECLARED class outside the attribution ledger."""

    def scratch_with(self, header_name):
        tmp = self.make_repo([])
        shutil.copyfile(LICENCE_FIXTURES / header_name,
                        tmp / "apps" / FAKE_APP_ID / header_name)
        return tmp

    def test_accepted_classes_pass_and_surface_per_asset(self):
        tmp = self.scratch_with("accepted_all.h")
        code, out, err = self.gate(tmp)
        self.assertEqual(code, 0, err)
        # every accepted class travels with its asset in the report
        for lic in ("OFL", "CC0", "MIT-BSD-Apache-with-text", "ORIGINAL"):
            self.assertIn(f"licence={lic}", out, f"{lic} not surfaced per asset")
        self.assertNotIn("ADVISORY", out, "all declared -> no undeclared advisory")

    def test_declared_unacceptable_fails_closed_exit7(self):
        tmp = self.scratch_with("refused_debt.h")
        code, out, err = self.gate(tmp)
        self.assertEqual(code, 7)
        blob = out + err
        self.assertIn("LICENCE gate FAILED", blob)
        self.assertIn("ALL-RIGHTS-RESERVED", blob)
        self.assertIn("TERMS-LATER", blob)
        # names the accepted ledger and points at the rationale doc
        self.assertIn("CC0", blob)
        self.assertIn("docs/PREVIEW-LOOP.md", blob)
        # DISTINCT from the size-violation failure mode:
        self.assertNotIn("OVER by", blob)
        self.assertNotIn("asset-budget gate FAILED", blob)

    def test_valid_licence_over_size_is_still_exit6_not_7(self):
        # CC0-declared backdrop of 40,000 B: size violation ONLY -> exit 6.
        # Proves the two failure modes never mask each other.
        tmp = self.scratch_with("valid_licence_over_size.h")
        code, out, err = self.gate(tmp)
        self.assertEqual(code, 6)
        blob = out + err
        self.assertIn("backdrop: 40,000 B measured vs 32 KiB", blob)
        self.assertNotIn("LICENCE gate FAILED", blob)

    def test_undeclared_legacy_marker_advises_not_blocks(self):
        # Pre-amendment hand-authored tables: surfaced with an advisory, but
        # the build is not blocked (additive rule -- no retroactive failures).
        tmp = self.scratch_with("legacy_undeclared.h")
        code, out, err = self.gate(tmp)
        self.assertEqual(code, 0, err)
        self.assertIn("(undeclared)", out)
        self.assertIn("ADVISORY", out)
        self.assertIn("img2subcore.py", out)

    def test_licence_class_vocabulary_synced_between_tools(self):
        try:
            import img2subcore
        except ImportError:
            self.skipTest("Pillow unavailable -- converter import skipped")
        self.assertEqual(build_app.ASSET_LICENSE_CLASSES, img2subcore.LICENSE_CLASSES)
        self.assertEqual(set(build_app.ASSET_LICENSE_CLASSES),
                         set(img2subcore.LICENSE_GLOSSES))

    def test_marker_regex_tolerates_missing_and_captures_license(self):
        m = build_app.ASSET_MARKER_RE.search(
            "SUBCORE-ASSET class=icon name=X bytes=64 license=CC0 src=a.png")
        self.assertIsNotNone(m)
        self.assertEqual(m.group(4), "CC0")
        m2 = build_app.ASSET_MARKER_RE.search(
            "SUBCORE-ASSET class=icon name=X bytes=64 src=a.png")
        self.assertIsNotNone(m2, "pre-amendment markers must still parse")
        self.assertIsNone(m2.group(4))


if __name__ == "__main__":
    unittest.main()
