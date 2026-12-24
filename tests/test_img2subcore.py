#!/usr/bin/env python3
"""Unit tests for tools/img2subcore.py — the PNG->RGB565 C-table converter.

Run from the repo root:

    python3 -m unittest discover -s tests -v

Pure-python where possible (conversion math, size-report math, RLE codec,
gradient heuristic); image-producing tests build their inputs with Pillow at
run time (no binary fixtures committed) and skip cleanly if Pillow is absent.

The round-trip proofs here are the acceptance evidence for WP-B B1:
  * RAW round trip: emitted C array is parsed back and reproduces the
    RGB565 codes exactly (lossless at the 565 level);
  * RLE round trip: emitted PAL/RLE tables are decoded by a tiny consumer
    and reproduce every pixel code exactly when the palette is exact;
  * dithered variants (floyd/noise) are LOSSY BY DESIGN against the source:
    the pipeline stays lossless (parse-back == dithered codes) while the
    max-channel-error stat quantifies the distance to the source;
  * KIT-SCREEN proof: a grid-horizon gradient mock rendered with PIL is
    converted, reconstructed and compared code-for-code.

Palette vectors are the ratified house values from the design-language draft
section 5a.1 (SUBCORE-DESIGN-LANGUAGE-DRAFT.md, owner-ratified 2026-12-23),
and HOUSE_PALETTE is checked against site/css/site.css :root — the site is
the single source of truth for the palette (gap #1 closure).
"""

import contextlib
import io
import random
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "tools"))

try:
    import PIL  # noqa: F401
    HAS_PILLOW = True
except ImportError:
    HAS_PILLOW = False

import img2subcore as i2s  # noqa: E402  (path juggling above must come first)

TOOL = REPO_ROOT / "tools" / "img2subcore.py"
# Palette SSOT moved with the Nuxt 4 hub migration (web/app/assets/css/main.css
# :root carries the ratified tokens verbatim — drift fails loudly either way).
SITE_CSS = REPO_ROOT / "web" / "app" / "assets" / "css" / "main.css"

# Ratified 565 values, design-language draft section 5a.1 (token -> hex -> 565).
DRAFT_VECTORS = {
    "SUB_BG":      ("#0a0918", 0x0843),
    "SUB_BG_DEEP": ("#060512", 0x0022),
    "SUB_PANEL":   ("#161331", 0x1086),
    "SUB_LINE":    ("#322c55", 0x316A),
    "SUB_TEXT":    ("#edeafc", 0xEF5F),
    "SUB_DIM":     ("#b6b0d4", 0xB59A),
    "SUB_MAGENTA": ("#ff6ec7", 0xFB78),
    "SUB_CYAN":    ("#67e8f9", 0x675F),
    "SUB_SUN":     ("#fb923c", 0xFC87),
    "SUB_PEACH":   ("#fdba74", 0xFDCE),
    "SUB_OK":      ("#5eead4", 0x5F5A),
    "SUB_BAD":     ("#ffa1b4", 0xFD16),
    "SUB_CHROME":  ("#cfcbe6", 0xCE5C),
    "SUB_INK":     ("#1c0616", 0x1822),
}

CSS_VAR_FOR_TOKEN = {
    "SUB_BG": "bg", "SUB_BG_DEEP": "bg-deep", "SUB_PANEL": "panel",
    "SUB_LINE": "line", "SUB_TEXT": "text", "SUB_DIM": "dim",
    "SUB_MAGENTA": "accent", "SUB_INK": "accent-ink", "SUB_CYAN": "cyan",
    "SUB_SUN": "sun", "SUB_PEACH": "peach", "SUB_OK": "ok", "SUB_BAD": "bad",
    "SUB_CHROME": "chrome",
}


def make_kit_screen(size=120):
    """Grid-horizon gradient mock rendered with PIL (synthetic TEST ART, not
    a kit_ui.h render): dusk-sky vertical ramp + sun disc + perspective grid.
    Deterministic drawing -- no RNG anywhere."""
    from PIL import Image, ImageDraw
    W = H = size
    hy = int(H * 0.62)  # horizon
    im = Image.new("RGB", (W, H))
    px = im.load()
    top = (0x06, 0x05, 0x12)     # SUB_BG_DEEP
    mag = (0xFF, 0x6E, 0xC7)     # SUB_MAGENTA
    bg = (0x0A, 0x09, 0x18)      # SUB_BG
    for y in range(H):
        if y < hy:
            t = (y / max(1, hy - 1)) ** 1.6
            c = tuple(int(top[k] + (mag[k] - top[k]) * t) for k in range(3))
        else:
            c = bg
        for x in range(W):
            px[x, y] = c
    d = ImageDraw.Draw(im)
    cx = W // 2
    d.ellipse([cx - W // 8, hy - H // 5, cx + W // 8, hy], fill=(0xFB, 0x92, 0x3C))
    for i in range(-6, 7):
        d.line([(cx, hy), (cx + i * W // 7, H - 1)], fill=(0x32, 0x2C, 0x55))
    for k in range(1, 10):
        y = hy + int((H - hy) * (k / 9) ** 1.8)
        d.line([(0, y), (W, y)], fill=(0x67, 0xE8, 0xF9) if k % 4 == 0 else (0x32, 0x2C, 0x55))
    d.line([(0, hy), (W, hy)], fill=mag)
    return im


def parse_raw_codes(c_text):
    """Tiny consumer: pull the uint16 words back out of an emitted RAW table."""
    m = re.search(r"_PX\[[^\]]*\]\s*=\s*\{(.*?)\};", c_text, re.S)
    assert m, "no RAW pixel array in emitted C"
    return [int(w, 16) for w in re.findall(r"0x([0-9A-Fa-f]{4})", m.group(1))]


def parse_rle(c_text):
    """Tiny consumer: decode emitted PAL + RLE pair tables back to codes."""
    pm = re.search(r"_PAL\[[^\]]*\]\s*=\s*\{(.*?)\};", c_text, re.S)
    rm = re.search(r"_RLE\[\]\[2\]\s*=\s*\{(.*?)\};", c_text, re.S)
    assert pm and rm, "no PAL/RLE tables in emitted C"
    pal = [int(w, 16) for w in re.findall(r"0x([0-9A-Fa-f]{4})", pm.group(1))]
    runs = [(int(a), int(b)) for a, b in re.findall(r"\{\s*(\d+),\s*(\d+)\s*\}", rm.group(1))]
    codes = []
    for run, idx in runs:
        codes.extend([pal[idx]] * run)
    return pal, runs, codes


def run_tool(args, cwd=None):
    return subprocess.run([sys.executable, str(TOOL), *args],
                          capture_output=True, text=True, timeout=120,
                          cwd=str(cwd or REPO_ROOT))


@unittest.skipUnless(HAS_PILLOW, "Pillow not installed")
class ConversionMathTest(unittest.TestCase):
    def test_draft_vectors_exact(self):
        for token, (hexval, want565) in DRAFT_VECTORS.items():
            h = hexval.lstrip("#")
            got = i2s.rgb565(int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))
            self.assertEqual(got, want565,
                             f"{token} {hexval} -> 0x{got:04X}, draft says 0x{want565:04X}")

    def test_house_palette_matches_site_css_root(self):
        # The site stylesheet is the SSOT; the converter's embedded palette
        # must never drift from it (gap #1: one palette, phone and panel).
        self.assertTrue(SITE_CSS.is_file(), f"missing {SITE_CSS}")
        css = SITE_CSS.read_text(encoding="utf-8")
        found = dict(re.findall(r"--([a-z0-9-]+):\s*(#[0-9A-Fa-f]{6})", css))
        self.assertTrue(found, "no :root hex custom properties parsed from site.css")
        checked = 0
        for token, var in CSS_VAR_FOR_TOKEN.items():
            self.assertIn(var, found, f"site.css lacks --{var}")
            self.assertEqual(i2s.HOUSE_PALETTE[token].lower(), found[var].lower(),
                             f"{token} drifted from site.css --{var}")
            checked += 1
        self.assertEqual(checked, len(DRAFT_VECTORS))

    def test_dequant_quant_is_identity_on_all_codes(self):
        # Every 565 code survives expand-then-requantise unchanged: the
        # diagnostics metric can never invent error where none exists.
        for c in range(0x10000):
            r8, g8, b8 = i2s.dequant565(c)
            self.assertEqual(i2s.rgb565(r8, g8, b8), c, f"code 0x{c:04X} not stable")

    def test_max_channel_error_bounded_under_no_dither(self):
        rnd = random.Random(1234)  # seeded: reproducible test data
        px = [(rnd.randrange(256), rnd.randrange(256), rnd.randrange(256))
              for _ in range(500)]
        codes = i2s.to565(px)
        worst = i2s.max_channel_error(px, codes)
        self.assertLessEqual(worst, 7)  # theory: R/B <= 7, G <= 3 truncation bias

    def test_rle_codec_roundtrip_and_run_cap(self):
        rnd = random.Random(99)
        idx = [rnd.randrange(5) for _ in range(5000)]
        # force long homogeneous stretches
        idx += [2] * 5000 + idx[:100]
        runs = i2s.rle_encode(idx, run_cap=1000)
        self.assertTrue(all(0 < run <= 1000 for run, _ in runs), "run cap violated")
        decoded = []
        for run, ix in runs:
            decoded.extend([ix] * run)
        self.assertEqual(decoded, idx)
        # uncap-ed encoding of a constant stream splits at the default cap
        runs2 = i2s.rle_encode([7] * 70000)
        self.assertTrue(all(run <= 0xFFFF for run, _ in runs2))
        self.assertGreater(len(runs2), 1)

    def test_size_report_math(self):
        rep = i2s.size_report(8 * 1024, "icon")
        self.assertEqual(rep["kib"], 8.0)
        self.assertAlmostEqual(rep["pct_of_class"], 100.0)
        self.assertFalse(rep["over_class"])
        rep = i2s.size_report(8 * 1024 + 1, "icon")
        self.assertTrue(rep["over_class"], "one byte over the ceiling must flag OVER")
        rep = i2s.size_report(64 * 1024, "backdrop")
        self.assertAlmostEqual(rep["pct_of_total"], 100.0)
        rep = i2s.size_report(12000, "splash", raw_bytes=10000)
        self.assertAlmostEqual(rep["rle_inflation_pct"], 20.0)
        self.assertIsNone(i2s.size_report(100, "font", raw_bytes=None)["rle_inflation_pct"])
        # ratified q5 ceilings, verbatim
        self.assertEqual(rep["ceilings_kb"], {"font": 24, "icon": 8, "splash": 16, "backdrop": 32})
        self.assertEqual(rep["total_ceiling_kb"], 64)


@unittest.skipUnless(HAS_PILLOW, "Pillow not installed")
class GradientAwarenessTest(unittest.TestCase):
    def test_flat_colour_has_zero_density_and_no_advisory(self):
        from PIL import Image
        im = Image.new("RGB", (32, 32), (0x0A, 0x09, 0x18))
        dens = i2s.gradient_analysis(i2s._pixels(im), 32, 32)
        self.assertEqual(dens, 0.0)
        self.assertIsNone(i2s.banding_advice(dens, "none"))

    def test_vertical_ramp_is_flagged_with_recommendation(self):
        from PIL import Image
        im = Image.new("RGB", (16, 64))
        px = im.load()
        for y in range(64):
            for x in range(16):
                px[x, y] = (y * 3, y * 2, y * 4)  # smooth ramp, deltas <= 4
        dens = i2s.gradient_analysis(i2s._pixels(im), 16, 64)
        self.assertGreaterEqual(dens, i2s.GRADIENT_DENSITY_THRESHOLD)
        adv = i2s.banding_advice(dens, "none")
        self.assertIsNotNone(adv)
        self.assertIn("ADVISORY", adv)
        self.assertIn("--dither", adv)
        # dither applied -> no advisory (lossiness is reported via the stat instead)
        self.assertIsNone(i2s.banding_advice(dens, "floyd"))
        self.assertIsNone(i2s.banding_advice(dens, "noise"))

    def test_hard_edge_checkerboard_stays_below_threshold(self):
        from PIL import Image
        im = Image.new("RGB", (64, 64))
        px = im.load()
        for y in range(64):
            for x in range(64):
                px[x, y] = (0xFF, 0xFF, 0xFF) if ((x // 8 + y // 8) % 2) else (0x0A, 0x09, 0x18)
        dens = i2s.gradient_analysis(i2s._pixels(im), 64, 64)
        self.assertLess(dens, i2s.GRADIENT_DENSITY_THRESHOLD)
        self.assertIsNone(i2s.banding_advice(dens, "none"))

    def test_dither_modes_are_deterministic_and_effective(self):
        from PIL import Image
        im = make_kit_screen(64)
        w, h = im.size
        src = i2s._pixels(im)
        f1 = i2s.dither_floyd(src, w, h)
        f2 = i2s.dither_floyd(list(src), w, h)
        n1 = i2s.dither_noise(src, w, h)
        n2 = i2s.dither_noise(list(src), w, h)
        self.assertEqual(f1, f2, "floyd must be deterministic (golden hashes)")
        self.assertEqual(n1, n2, "noise must be deterministic (golden hashes)")
        plain = i2s.to565(i2s.dither_none(src, w, h))
        f_codes, n_codes = i2s.to565(f1), i2s.to565(n1)
        diff_f = sum(1 for a, b in zip(f_codes, plain) if a != b)
        diff_n = sum(1 for a, b in zip(n_codes, plain) if a != b)
        self.assertGreater(diff_f, 0, "floyd changed nothing on a gradient?")
        self.assertGreater(diff_n, 0, "noise changed nothing on a gradient?")
        # dithered stats stay sane on synthetic kit art (post-FS-fix observed:
        # floyd 9, noise 10 at 64px; bound is generous on purpose)
        self.assertLessEqual(i2s.max_channel_error(src, i2s.to565(f1)), 32)
        self.assertLessEqual(i2s.max_channel_error(src, i2s.to565(n1)), 32)


@unittest.skipUnless(HAS_PILLOW, "Pillow not installed")
class RoundTripProofTest(unittest.TestCase):
    """The B1 acceptance evidence: convert -> parse back -> identical bytes."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.png = Path(self.tmp.name) / "kit_screen.png"
        make_kit_screen(120).save(self.png)

    def test_raw_roundtrip_reproduces_codes_exactly(self):
        w, h, src = i2s.load_pixels(self.png, "0a0918")
        c_text, rep = i2s.convert(self.png, "none", "backdrop", None, False, "0a0918", "ORIGINAL")
        codes = i2s.to565(i2s.dither_none(src, w, h))
        self.assertEqual(parse_raw_codes(c_text), codes,
                         "RAW parse-back diverged from the conversion")
        self.assertEqual(rep["bytes"], 2 * w * h)
        self.assertIn("SUBCORE-ASSET class=backdrop", c_text)
        self.assertIn("license=ORIGINAL", c_text)
        self.assertIn(f"sha256={rep['sha256']}", c_text)

    def test_rle_roundtrip_with_exact_palette(self):
        w, h, src = i2s.load_pixels(self.png, "0a0918")
        codes = i2s.to565(i2s.dither_none(src, w, h))
        c_text, rep = i2s.convert(self.png, "none", "backdrop", None, True, "0a0918", "ORIGINAL")
        self.assertTrue(rep["exact_palette"], "mock art should fit an exact palette")
        pal, runs, decoded = parse_rle(c_text)
        self.assertEqual(decoded, codes, "RLE parse-back diverged (lossless contract broken)")
        self.assertEqual(rep["bytes"], 2 * len(pal) + 4 * len(runs))
        self.assertLess(len(pal), 256)
        # the emitted C must be smaller than the raw table for run-heavy art
        self.assertLessEqual(rep["bytes"], 2 * w * h)

    def test_rle_shrinks_kit_screen_or_advises(self):
        _, rep = i2s.convert(self.png, "none", "backdrop", None, True, "0a0918", "ORIGINAL")
        raw = 2 * rep["w"] * rep["h"]
        if rep["bytes"] < raw:
            self.assertLess(rep["rle_inflation_pct"], 0.0)
        else:
            # inflation path must have been surfaced by the reporter, not hidden
            self.assertGreater(rep["rle_inflation_pct"], 0.0)

    def test_dithered_variants_lossless_pipeline_lossy_source(self):
        w, h, src = i2s.load_pixels(self.png, "0a0918")
        for mode in ("floyd", "noise"):
            c_text, rep = i2s.convert(self.png, mode, "splash", None, False, "0a0918", "ORIGINAL")
            dithered = i2s.dither_none(i2s.DITHERS[mode](src, w, h), w, h)
            codes = i2s.to565(dithered)
            self.assertEqual(parse_raw_codes(c_text), codes,
                             f"{mode}: pipeline must be lossless over its own output")
            self.assertGreater(rep["max_channel_error"], 0,
                               f"{mode}: stat must quantify distance to source")
            self.assertLessEqual(rep["max_channel_error"], 32)
            # dithering must visibly change the gradient region (not a no-op)
            plain = i2s.to565(src)
            self.assertNotEqual(codes, plain)

    def test_cli_smoke_and_error_paths(self):
        r = run_tool([str(self.png), "--license-class", "ORIGINAL", "--class", "splash", "--name", "KIT_SCREEN"])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("#ifndef KIT_SCREEN_H", r.stdout)
        self.assertIn("static const uint16_t KIT_SCREEN_PX[120 * 120]", r.stdout)
        self.assertIn("SUBCORE-ASSET class=splash name=KIT_SCREEN", r.stdout)
        self.assertIn("license=ORIGINAL", r.stdout)
        self.assertIn("payload:", r.stderr)
        self.assertIn("class ceiling (splash): 16 KiB", r.stderr)
        # --out writes the same snippet to a file
        out = Path(self.tmp.name) / "kit.h"
        r2 = run_tool([str(self.png), "--license-class", "ORIGINAL", "--class", "splash",
                       "--name", "KIT_SCREEN", "--out", str(out)])
        self.assertEqual(r2.returncode, 0, r2.stderr)
        self.assertEqual(out.read_text(encoding="utf-8"), r.stdout)
        # bad inputs fail loudly with exit 2
        bad = run_tool([str(self.png), "--license-class", "ORIGINAL", "--background", "xyz"])
        self.assertEqual(bad.returncode, 2)
        self.assertIn("ERROR", bad.stderr)
        missing = run_tool([str(Path(self.tmp.name) / "nope.png"), "--license-class", "ORIGINAL"])
        self.assertEqual(missing.returncode, 2)
        badname = run_tool([str(self.png), "--license-class", "ORIGINAL", "--name", "9bad"])
        self.assertEqual(badname.returncode, 2)
        self.assertIn("not a valid C identifier", badname.stderr)

    def test_cli_rle_emission_shape(self):
        r = run_tool([str(self.png), "--license-class", "CC0", "--rle", "--class", "backdrop", "--name", "KIT_BG"])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("#define KIT_BG_NPAL", r.stdout)
        self.assertIn("static const uint16_t KIT_BG_RLE[][2]", r.stdout)
        self.assertIn("exact palette", r.stderr)


@unittest.skipUnless(HAS_PILLOW, "Pillow not installed")
class LicenceClassEnforcementTest(unittest.TestCase):
    """Amendment (Learn-from-13 systemic-debt finding): the converter refuses
    assets without an acceptable licence-class declaration -- a DISTINCT
    failure mode (exit 3, 'LICENSE REFUSAL') from size-ceiling warnings
    (exit 0) and from plain input errors (exit 2)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.png = Path(self.tmp.name) / "art.png"
        make_kit_screen(32).save(self.png)

    # --- refusal path -------------------------------------------------------
    def test_missing_flag_refuses_exit3(self):
        r = run_tool([str(self.png)])
        self.assertEqual(r.returncode, 3, r.stderr)
        self.assertIn("LICENSE REFUSAL", r.stderr)
        self.assertNotIn("SUBCORE-ASSET", r.stdout, "no snippet may be emitted")
        # teaches the fix: lists every accepted class
        for cls in i2s.LICENSE_CLASSES:
            self.assertIn(cls, r.stderr)

    def test_unacceptable_classes_refused_exit3(self):
        for bad in ("ALL-RIGHTS-RESERVED", "TERMS-LATER", "PROPRIETARY",
                    "cc0", "CC-BY-NC", "", "   "):
            r = run_tool([str(self.png), "--license-class", bad])
            self.assertEqual(r.returncode, 3, f"{bad!r} must refuse, got {r.returncode}")
            self.assertIn("LICENSE REFUSAL", r.stderr)
            self.assertNotIn("SUBCORE-ASSET", r.stdout)

    def test_refusal_precedes_input_validation(self):
        # licence check runs FIRST: even a nonexistent input refuses on licence
        r = run_tool([str(Path(self.tmp.name) / "ghost.png")])
        self.assertEqual(r.returncode, 3)
        self.assertIn("LICENSE REFUSAL", r.stderr)

    def test_unit_validate_raises_systemexit3(self):
        for bad in (None, "", "ALL-RIGHTS-RESERVED"):
            with self.assertRaises(SystemExit) as ctx:
                i2s.validate_license_class(bad)
            self.assertEqual(ctx.exception.code, 3)
        self.assertEqual(i2s.validate_license_class("CC0"), "CC0")

    # --- acceptance path: every accepted class converts ---------------------
    def test_every_accepted_class_passes_and_stamps_marker(self):
        for cls in i2s.LICENSE_CLASSES:
            r = run_tool([str(self.png), "--license-class", cls,
                          "--class", "icon", "--name", "LIC_TEST"])
            self.assertEqual(r.returncode, 0, f"{cls}: {r.stderr}")
            self.assertIn(f"license={cls}", r.stdout)
            self.assertIn(f"licence={cls}", r.stderr)
            self.assertIn("attribution ledger", r.stderr)

    def test_convert_api_carries_license_into_report(self):
        _, rep = i2s.convert(self.png, "none", "icon", None, False, "0a0918", "OFL")
        self.assertEqual(rep["license_class"], "OFL")

    # --- distinctness from size-ceiling failures ----------------------------
    def test_size_overage_is_warning_not_refusal(self):
        # a 240x240 raw table blows the 8 KiB icon ceiling -> still exit 0
        big = Path(self.tmp.name) / "big.png"
        make_kit_screen(240).save(big)
        r = run_tool([str(big), "--license-class", "ORIGINAL", "--class", "icon"])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("WARNING: over the icon ceiling", r.stderr)
        self.assertNotIn("LICENSE REFUSAL", r.stderr)
        self.assertIn("SUBCORE-ASSET class=icon", r.stdout)

    def test_distinct_exit_codes_family(self):
        # 2 = input error, 3 = licence refusal, 0 (+WARNING) = size overage
        r_bg = run_tool([str(self.png), "--license-class", "ORIGINAL",
                         "--background", "zzz"])
        self.assertEqual(r_bg.returncode, 2)
        self.assertIn("ERROR", r_bg.stderr)
        self.assertNotIn("LICENSE REFUSAL", r_bg.stderr)


if __name__ == "__main__":
    unittest.main()
