#!/usr/bin/env python3
"""Unit tests for the overlay builder's anchor-generation handling.

Covers tools/build_app.py: ANCHOR_GENERATIONS, detect_anchor_generation(),
patch_identities() and the patch_once() primitive. Run from the repo root:

    python3 -m unittest discover -s tests -v

The fixtures under tests/fixtures/anchor_generations/ are hand-made TEST DATA
(see their README.md): structurally exact anchor literals inside obviously
synthetic content. They prove the three contract legs:

  1. a LEGACY tree (subcore-v0.1/v0.2 literals) detects + patches clean;
  2. a MODERN tree (subcore-v0.3+ FM-1_07x literals) detects + patches clean;
  3. garbage / half-repointed / duplicated literals FAIL CLOSED (exit 3),
     never silently -- the fail-closed semantics the whole lockstep contract
     rests on (fm-1-subcore docs/APPS-INTERFACE.md "The seven patched
     literals").
"""

import contextlib
import io
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "tools"))

import build_app  # noqa: E402  (path juggling above must come first)

FIXTURES = REPO_ROOT / "tests" / "fixtures" / "anchor_generations"

# Obviously synthetic app.json values -- the patched output must depend ONLY
# on these, never on which generation the tree carried.
FAKE_META = {
    "board_prefix": "ZZ-1_99",
    "product": "ZZ-1_990",
    "data_family": "TEST",
    "screen_name": "TEST NAME",
    "screen_colour": "0xBEEF",
    "screen_colour2": "0xCAFE",
    "store_magic": "0xDEADBEEF",
}

DISPLAY = {"tools/build.py": "<fixture>/tools/build.py",
           "firmware/src/store.h": "<fixture>/firmware/src/store.h"}


def load_fixture(name):
    return (FIXTURES / name).read_text(encoding="utf-8")


def tree(build_name, store_name):
    return {"tools/build.py": load_fixture(build_name),
            "firmware/src/store.h": load_fixture(store_name)}


class DetectAnchorGenerationTest(unittest.TestCase):
    def test_legacy_tree_detected_as_first_generation(self):
        gi = build_app.detect_anchor_generation(
            tree("legacy_tools_build.py.txt", "legacy_store_h.txt"))
        self.assertEqual(gi, 0)
        self.assertIn("FM-1_94x", build_app.ANCHOR_GENERATIONS[gi]["label"])

    def test_modern_tree_detected_as_second_generation(self):
        gi = build_app.detect_anchor_generation(
            tree("modern_tools_build.py.txt", "modern_store_h.txt"))
        self.assertEqual(gi, 1)
        self.assertIn("FM-1_07x", build_app.ANCHOR_GENERATIONS[gi]["label"])

    def test_garbage_literal_fails_closed_exit3(self):
        err = io.StringIO()
        with self.assertRaises(SystemExit) as cm, contextlib.redirect_stderr(err):
            build_app.detect_anchor_generation(
                tree("garbage_tools_build.py.txt", "modern_store_h.txt"))
        self.assertEqual(cm.exception.code, 3)
        self.assertIn("NO known anchor generation", err.getvalue())
        # the report names every known PRODUCT form that was missed; the
        # garbage literal itself belongs to no generation, so it is not quoted
        self.assertIn("PRODUCT(dev)", err.getvalue())

    def test_half_repointed_tree_fails_closed_exit3(self):
        # gen-1 prefix mixed with gen-2 product: no single generation fits.
        err = io.StringIO()
        with self.assertRaises(SystemExit) as cm, contextlib.redirect_stderr(err):
            build_app.detect_anchor_generation(
                tree("halfmerge_tools_build.py.txt", "modern_store_h.txt"))
        self.assertEqual(cm.exception.code, 3)
        self.assertIn("NO known anchor generation", err.getvalue())

    def test_duplicated_anchor_fails_closed_exit3(self):
        err = io.StringIO()
        with self.assertRaises(SystemExit) as cm, contextlib.redirect_stderr(err):
            build_app.detect_anchor_generation(
                tree("dup_tools_build.py.txt", "modern_store_h.txt"))
        self.assertEqual(cm.exception.code, 3)
        self.assertIn("x2", err.getvalue())  # reports the doubled count

    def test_missing_tree_fails_closed_exit3(self):
        err = io.StringIO()
        with self.assertRaises(SystemExit) as cm, contextlib.redirect_stderr(err):
            build_app.detect_anchor_generation({})
        self.assertEqual(cm.exception.code, 3)

    def test_table_generations_are_distinguishable_and_wellformed(self):
        gens = build_app.ANCHOR_GENERATIONS
        self.assertGreaterEqual(len(gens), 2)
        labels = [g["label"] for g in gens]
        self.assertEqual(len(set(labels)), len(labels), "labels must be unique")
        ref_files = set(gens[0]["files"])
        ref_anchors = {rel: set(a) for rel, a in gens[0]["files"].items()}
        for g in gens[1:]:
            self.assertEqual(set(g["files"]), ref_files,
                             "every generation must cover the same files")
            for rel in ref_files:
                self.assertEqual(set(g["files"][rel]), ref_anchors[rel],
                                 f"generation {g['label']!r} must cover the "
                                 f"same anchors in {rel}")
        # every pair of generations must differ in at least one literal, or
        # detection could never be unambiguous
        for i in range(len(gens)):
            for j in range(i + 1, len(gens)):
                differs = any(
                    gens[i]["files"][rel][a] != gens[j]["files"][rel][a]
                    for rel in ref_files for a in ref_anchors[rel])
                self.assertTrue(differs,
                                f"generations {i} and {j} are indistinguishable")


class PatchIdentitiesTest(unittest.TestCase):
    def patch(self, build_name, store_name):
        out, label = build_app.patch_identities(
            tree(build_name, store_name), FAKE_META, DISPLAY)
        return out, label

    def test_legacy_fixture_patches_clean(self):
        out, label = self.patch("legacy_tools_build.py.txt", "legacy_store_h.txt")
        bp, sh = out["tools/build.py"], out["firmware/src/store.h"]
        self.assertIn('"fm1": "ZZ-1_99"', bp)
        self.assertIn('PRODUCT = "ZZ-1_990"', bp)
        self.assertIn('DATA_FAMILY = "TEST"', bp)
        self.assertIn('SCREEN_NAME = "TEST NAME"', bp)
        self.assertIn("SCREEN_COLOUR = 0xBEEF", bp)
        self.assertIn("SCREEN_COLOUR2 = 0xCAFE", bp)
        self.assertIn("#define STORE_MAGIC 0xDEADBEEFu", sh)
        # no anchor literal survives
        for dead in ('"fm1": "FM-1_94"', 'PRODUCT = "FM-1_940"',
                     'DATA_FAMILY = "TWOOP"', 'SCREEN_NAME = "TWO OP"',
                     "SCREEN_COLOUR = 0x471A", "SCREEN_COLOUR2 = 0x755F",
                     "#define STORE_MAGIC 0x54574F50u"):
            self.assertNotIn(dead, bp + sh)
        self.assertIn("FM-1_94x", label)

    def test_modern_fixture_patches_clean(self):
        out, label = self.patch("modern_tools_build.py.txt", "modern_store_h.txt")
        bp, sh = out["tools/build.py"], out["firmware/src/store.h"]
        self.assertIn('"fm1": "ZZ-1_99"', bp)
        self.assertIn('PRODUCT = "ZZ-1_990"', bp)
        self.assertIn("#define STORE_MAGIC 0xDEADBEEFu", sh)
        for dead in ('"fm1": "FM-1_07"', 'PRODUCT = "FM-1_070"',
                     'DATA_FAMILY = "TWOOP"', "#define STORE_MAGIC 0x54574F50u"):
            self.assertNotIn(dead, bp + sh)
        self.assertIn("FM-1_07x", label)

    def test_patched_output_is_generation_independent(self):
        # THE backward-compatibility invariant: the same app.json produces the
        # same identity substitutions whether the tree is legacy or modern.
        legacy_bp = self.patch("legacy_tools_build.py.txt", "legacy_store_h.txt")[0]["tools/build.py"]
        modern_bp = self.patch("modern_tools_build.py.txt", "modern_store_h.txt")[0]["tools/build.py"]
        identity_lines = lambda t: sorted(  # noqa: E731
            ln for ln in t.splitlines()
            if any(k in ln for k in ("BOARD_PREFIX", "DATA_FAMILY", "SCREEN_NAME",
                                     "SCREEN_COLOUR", "PRODUCT")))
        self.assertEqual(identity_lines(legacy_bp), identity_lines(modern_bp))

    def test_garbage_fixture_fails_closed_through_patch(self):
        err = io.StringIO()
        with self.assertRaises(SystemExit) as cm, contextlib.redirect_stderr(err):
            self.patch("garbage_tools_build.py.txt", "modern_store_h.txt")
        self.assertEqual(cm.exception.code, 3)

    def test_halfmerge_fixture_fails_closed_through_patch(self):
        err = io.StringIO()
        with self.assertRaises(SystemExit) as cm, contextlib.redirect_stderr(err):
            self.patch("halfmerge_tools_build.py.txt", "modern_store_h.txt")
        self.assertEqual(cm.exception.code, 3)

    def test_dup_fixture_fails_closed_through_patch(self):
        err = io.StringIO()
        with self.assertRaises(SystemExit) as cm, contextlib.redirect_stderr(err):
            self.patch("dup_tools_build.py.txt", "modern_store_h.txt")
        self.assertEqual(cm.exception.code, 3)


class PatchOncePrimitiveTest(unittest.TestCase):
    """patch_once keeps its original single-literal fail-closed semantics."""

    def test_single_occurrence_replaces(self):
        self.assertEqual(build_app.patch_once("a X b", "X", "Y", "t", "p"), "a Y b")

    def test_zero_or_multiple_occurrences_exit3(self):
        for text in ("a b", "X X"):
            err = io.StringIO()
            with self.assertRaises(SystemExit) as cm, contextlib.redirect_stderr(err):
                build_app.patch_once(text, "X", "Y", "anchor", "p")
            self.assertEqual(cm.exception.code, 3)
            self.assertIn("expected exactly 1", err.getvalue())


if __name__ == "__main__":
    unittest.main()