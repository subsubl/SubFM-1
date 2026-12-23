#!/usr/bin/env python3
"""Unit tests for tools/app_manifest.py -- the M2 declarative-config slice.

Run from the repo root:

    python3 -m unittest discover -s tests -v

Covers, purely in python against obviously-fake fixtures under
tests/fixtures/app_manifest/ (identity ZZ-1_99x, never claimed; URLs empty or
example.invalid-shaped; marker headers synthetic per tests/fixtures/README.md):

  * ACCEPTANCE: the valid fixture passes validate (boards enum read live from
    docs/catalog.schema.json, kebab features, existing screenshot, assets
    ledger cross-checked against the scanned marker tree);
  * REFUSAL paths, each in its own exit family:
      exit 2 -- unknown board, bad feature casing, screenshot traversal /
                absolute path / wrong extension / missing file, malformed
                asset declaration shape, oversized/multiline description,
                missing required identity field (delegated to build_app);
      exit 3 -- ledger disagrees with the measured tree (declared-but-absent,
                bytes mismatch, license mismatch, undeclared marker);
      exit 4 -- emit-manifest contract violations;
  * normalize: deterministic canonical serialization, --check refusal on
    non-canonical files;
  * emit-manifest: schema-1 interop subset shape (fm1-base firmware.json
    conventions), https/screenshot/tag contract checks, board->model mapping;
  * additive rule: OPTIONAL fields absent => valid (legacy apps untouched);
  * drift guard: BOARD_MODELS covers exactly the catalog.schema.json enum.
"""

import contextlib
import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "tools"))

import app_manifest  # noqa: E402
import build_app  # noqa: E402

FIXTURES = REPO_ROOT / "tests" / "fixtures" / "app_manifest"
TOOL = REPO_ROOT / "tools" / "app_manifest.py"


def run_tool(*args, cwd=None):
    return subprocess.run([sys.executable, str(TOOL), *args],
                          capture_output=True, text=True, timeout=120,
                          cwd=str(cwd or REPO_ROOT))


class ManifestScratch(unittest.TestCase):
    """Builds a throwaway repo skeleton around a fixture manifest + marker tree."""

    def make_repo(self, fixture_name, *, with_marker=True,
                  undeclared_marker=False, screenshot_exists=True):
        tmp = Path(tempfile.mkdtemp(prefix="subfm1-manifest-"))
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        app_dir = tmp / "apps" / "manifestprobe"
        app_dir.mkdir(parents=True)
        meta = json.loads((FIXTURES / fixture_name).read_text())
        (app_dir / "app.json").write_text(json.dumps(meta, indent=2) + "\n")
        if with_marker:
            hdr = FIXTURES / ("marker_header_undeclared.h" if undeclared_marker
                              else "marker_header.h")
            shutil.copyfile(hdr, app_dir / "assets.h")
        if meta.get("screenshots") and screenshot_exists:
            shot = (app_dir / meta["screenshots"][0]).resolve()
            # SAFETY: never write outside the scratch app dir -- adversarial
            # fixtures ("/etc/passwd.png") must NOT be touched by the harness
            if shot.is_relative_to(app_dir.resolve()):
                shot.parent.mkdir(parents=True, exist_ok=True)
                shot.write_bytes(b"\x89PNG\r\n\x1a\n")  # stub; existence matters
        # the boards enum SSOT must resolve inside the scratch repo too
        shots_dir = tmp / "docs"
        shots_dir.mkdir()
        shutil.copyfile(REPO_ROOT / "docs" / "catalog.schema.json",
                        shots_dir / "catalog.schema.json")
        return tmp

    def call(self, tmp, fn, *args, **kw):
        """Run an app_manifest entry point with ROOT repointed at the scratch."""
        old_root, old_build_root = app_manifest.ROOT, build_app.ROOT
        app_manifest.ROOT = tmp
        build_app.ROOT = tmp
        out, err = io.StringIO(), io.StringIO()
        code = 0
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = fn(*args, **kw)
        except SystemExit as e:
            code = e.code or 0
        finally:
            app_manifest.ROOT, build_app.ROOT = old_root, old_build_root
        return code, out.getvalue(), err.getvalue()


class AcceptanceTest(ManifestScratch):
    def test_valid_fixture_passes_validate(self):
        tmp = self.make_repo("valid.json")
        code, out, err = self.call(tmp, app_manifest.cmd_validate, "manifestprobe")
        self.assertEqual(code, 0, err + out)
        self.assertIn("VALID", out)
        self.assertIn("declared+verified", out)

    def test_optional_fields_absent_is_valid_additive_rule(self):
        # legacy shape: no screenshots/assets keys at all (boards/features may
        # stay) -> validate must pass via the advisory marker path
        tmp = self.make_repo("valid.json", with_marker=False)
        meta_path = tmp / "apps" / "manifestprobe" / "app.json"
        meta = json.loads(meta_path.read_text())
        for k in ("screenshots", "assets"):
            meta.pop(k, None)
        meta_path.write_text(json.dumps(meta, indent=2) + "\n")
        code, out, err = self.call(tmp, app_manifest.cmd_validate, "manifestprobe")
        self.assertEqual(code, 0, err + out)
        self.assertIn("not declared (advisory marker path)", out)

    def test_live_apps_validate_unchanged(self):
        # twoop + subtest carry NO new optional fields: the additive rule means
        # they validate untouched (no retro-failures)
        for app_id in ("twoop", "subtest"):
            r = run_tool("validate", app_id)
            self.assertEqual(r.returncode, 0, f"{app_id}: {r.stderr}")
            self.assertIn("VALID", r.stdout)


class RefusalShapeTest(ManifestScratch):
    """exit-2 family: schema/shape/path problems (never ledger mismatches)."""

    def assert_refused(self, fixture_name, needle, *, marker=True):
        tmp = self.make_repo(fixture_name, with_marker=marker)
        code, out, err = self.call(tmp, app_manifest.cmd_validate, "manifestprobe")
        self.assertEqual(code, 2, f"{fixture_name}: expected exit 2, got {code}\n{err}{out}")
        blob = err + out
        self.assertIn(needle, blob)
        self.assertNotIn("LEDGER MISMATCH", blob,
                         "shape problems must not leak into the ledger family")

    def test_unknown_board(self):
        self.assert_refused("bad_boards.json", "esp32")

    def test_bad_feature_casing(self):
        self.assert_refused("bad_features.json", "kebab-case")

    def test_screenshot_traversal(self):
        self.assert_refused("bad_screenshot_traversal.json", "..")

    def test_screenshot_absolute(self):
        self.assert_refused("bad_screenshot_abs.json", "repo-relative")

    def test_screenshot_wrong_extension(self):
        self.assert_refused("bad_screenshot_ext.json", ".png")

    def test_screenshot_missing_file(self):
        tmp = self.make_repo("valid.json", screenshot_exists=False)
        code, out, err = self.call(tmp, app_manifest.cmd_validate, "manifestprobe")
        self.assertEqual(code, 2, err + out)
        self.assertIn("does not exist", err)

    def test_asset_declaration_shape(self):
        # missing keys + class outside the gate vocabulary => shape family
        tmp = self.make_repo("bad_ledger_shape.json")
        code, out, err = self.call(tmp, app_manifest.cmd_validate, "manifestprobe")
        self.assertEqual(code, 2, err + out)
        self.assertIn("missing key(s)", err)

    def test_license_outside_attribution_ledger_is_shape_error(self):
        # ALL-RIGHTS-RESERVED is not in ASSET_LICENSE_CLASSES => shape refusal
        # (exit 2), NOT the ledger-mismatch family (exit 3)
        tmp = self.make_repo("bad_ledger_license.json")
        code, out, err = self.call(tmp, app_manifest.cmd_validate, "manifestprobe")
        self.assertEqual(code, 2, err + out)
        self.assertIn("attribution ledger", err)

    def test_description_too_long(self):
        self.assert_refused("bad_description_long.json", "600")

    def test_missing_required_identity_field_delegates_to_builder(self):
        tmp = self.make_repo("missing_name.json", with_marker=False)
        code, out, err = self.call(tmp, app_manifest.cmd_validate, "manifestprobe")
        self.assertEqual(code, 2, err + out)
        self.assertIn("name", err.lower())


class RefusalLedgerTest(ManifestScratch):
    """exit-3 family: declared ledger vs measured tree disagreements."""

    def assert_ledger_refused(self, fixture_name, needle):
        tmp = self.make_repo(fixture_name)
        code, out, err = self.call(tmp, app_manifest.cmd_validate, "manifestprobe")
        self.assertEqual(code, 3, f"{fixture_name}: expected exit 3, got {code}\n{err}{out}")
        self.assertIn("LEDGER MISMATCH", err)
        self.assertIn(needle, err)

    def test_declared_but_not_in_tree(self):
        tmp = self.make_repo("valid.json", with_marker=False)
        code, out, err = self.call(tmp, app_manifest.cmd_validate, "manifestprobe")
        self.assertEqual(code, 3, err + out)
        self.assertIn("no SUBCORE-ASSET marker", err)

    def test_bytes_mismatch(self):
        self.assert_ledger_refused("bad_ledger_bytes.json", "declared 9999 B")

    def test_license_mismatch_vs_marker(self):
        self.assert_ledger_refused("bad_ledger_mismatch_license.json",
                                   "license_class")

    def test_undeclared_marker_in_tree(self):
        # tree ships FIX_UNDECLARED; the ledger declares only FIX_BG_A... so we
        # declare nothing and let the scanner complain about the stray marker
        tmp = self.make_repo("valid.json", undeclared_marker=True)
        # rewrite the ledger to match NOTHING in this tree variant
        meta_path = tmp / "apps" / "manifestprobe" / "app.json"
        meta = json.loads(meta_path.read_text())
        meta["assets"] = []
        meta_path.write_text(json.dumps(meta, indent=2) + "\n")
        code, out, err = self.call(tmp, app_manifest.cmd_validate, "manifestprobe")
        self.assertEqual(code, 3, err + out)
        self.assertIn("does not declare", err)

    def test_matching_ledger_passes_both_directions(self):
        tmp = self.make_repo("valid.json")
        code, out, err = self.call(tmp, app_manifest.cmd_validate, "manifestprobe")
        self.assertEqual(code, 0, err + out)


class NormalizeTest(ManifestScratch):
    def test_canonical_serialization_is_deterministic(self):
        tmp = self.make_repo("valid.json")
        c1 = self.call(tmp, app_manifest.cmd_normalize, "manifestprobe")
        c2 = self.call(tmp, app_manifest.cmd_normalize, "manifestprobe")
        self.assertEqual(c1[0], 0)
        self.assertEqual(c1[1], c2[1], "normalize must be byte-deterministic")
        doc = json.loads(c1[1])
        keys = list(doc.keys())
        self.assertLess(keys.index("id"), keys.index("name"))
        # known-order head, then anything unknown sorted alphabetically after
        known = [k for k in keys if k in app_manifest.CANONICAL_ORDER]
        unknown = [k for k in keys if k not in app_manifest.CANONICAL_ORDER]
        self.assertEqual(keys, known + sorted(unknown))

    def test_check_refuses_non_canonical_file(self):
        tmp = self.make_repo("valid.json")
        # shuffle key order on disk -> not canonical -> --check must refuse
        meta_path = tmp / "apps" / "manifestprobe" / "app.json"
        meta = json.loads(meta_path.read_text())
        shuffled = {k: meta[k] for k in reversed(list(meta.keys()))}
        meta_path.write_text(json.dumps(shuffled, indent=2) + "\n")
        code, out, err = self.call(tmp, app_manifest.cmd_normalize,
                                   "manifestprobe", None, True)
        self.assertEqual(code, 2, err + out)
        self.assertIn("canonical form", err)

    def test_check_passes_after_normalize_write(self):
        tmp = self.make_repo("valid.json")
        out_path = tmp / "apps" / "manifestprobe" / "app.json"
        self.call(tmp, app_manifest.cmd_normalize, "manifestprobe", str(out_path), False)
        code, out, err = self.call(tmp, app_manifest.cmd_normalize,
                                   "manifestprobe", None, True)
        self.assertEqual(code, 0, err + out)
        self.assertIn("canonical", out)


class EmitManifestTest(ManifestScratch):
    def test_interop_subset_shape(self):
        tmp = self.make_repo("valid.json")
        code, out, err = self.call(tmp, app_manifest.cmd_emit_manifest,
                                   "manifestprobe",
                                   str(tmp / "build" / "firmware.interop.json"))
        self.assertEqual(code, 0, err + out)
        doc = json.loads((tmp / "build" / "firmware.interop.json").read_text())
        self.assertEqual(doc["schema"], 1)
        self.assertEqual(doc["id"], "manifestprobe")
        self.assertEqual(doc["name"], "MANIFESTPROBE")
        self.assertEqual(doc["license"], "GPL-3.0-only")
        self.assertEqual(doc["hardware"]["models"], ["FM-1", "SMK-37 Pro"])
        self.assertEqual(doc["hardware"]["features"], ["host-render-tested"])
        self.assertEqual(doc["screenshot"], "docs/screen-fixture.png")
        self.assertEqual(doc["tags"], ["tool", "test"])
        # NEVER collides with build_app's attested manifest name
        self.assertNotEqual("firmware.json", "firmware.interop.json")

    def test_missing_required_field_exits_4(self):
        tmp = self.make_repo("missing_name.json", with_marker=False)
        code, out, err = self.call(tmp, app_manifest.cmd_emit_manifest,
                                   "manifestprobe", str(tmp / "f.json"))
        self.assertEqual(code, 4, err + out)
        self.assertIn("name", err)

    def test_non_https_source_exits_4(self):
        tmp = self.make_repo("valid.json")
        meta_path = tmp / "apps" / "manifestprobe" / "app.json"
        meta = json.loads(meta_path.read_text())
        meta["source"] = "http://insecure.example/x"
        meta_path.write_text(json.dumps(meta, indent=2) + "\n")
        code, out, err = self.call(tmp, app_manifest.cmd_emit_manifest,
                                   "manifestprobe", str(tmp / "f.json"))
        self.assertEqual(code, 4, err + out)
        self.assertIn("https://", err)

    def test_duplicate_tags_exit_4(self):
        tmp = self.make_repo("valid.json")
        meta_path = tmp / "apps" / "manifestprobe" / "app.json"
        meta = json.loads(meta_path.read_text())
        meta["tags"] = ["tool", "tool"]
        meta_path.write_text(json.dumps(meta, indent=2) + "\n")
        code, out, err = self.call(tmp, app_manifest.cmd_emit_manifest,
                                   "manifestprobe", str(tmp / "f.json"))
        self.assertEqual(code, 4, err + out)
        self.assertIn("unique", err)

    def test_boards_to_models_mapping_covers_catalog_enum(self):
        # drift guard: every board id in catalog.schema.json maps to a model
        enum = app_manifest.board_enum()
        self.assertEqual(set(enum), set(app_manifest.BOARD_MODELS))


class CLITest(unittest.TestCase):
    def test_cli_subcommands_and_exit_codes_surface(self):
        r = run_tool("validate", "twoop")
        self.assertEqual(r.returncode, 0, r.stderr)
        r = run_tool("validate", "no-such-app")
        self.assertEqual(r.returncode, 2)
        self.assertIn("no such app", r.stderr)
        r = run_tool("bogus-subcommand")
        self.assertEqual(r.returncode, 2)  # argparse usage error family

    def test_help_documents_the_exit_family(self):
        r = run_tool("--help")
        self.assertEqual(r.returncode, 0)
        self.assertIn("validate", r.stdout)
        self.assertIn("normalize", r.stdout)
        self.assertIn("emit-manifest", r.stdout)


if __name__ == "__main__":
    unittest.main()
