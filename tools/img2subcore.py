#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 SubFM-1 contributors (Prometheus lab)
"""img2subcore.py -- PNG -> RGB565 C-table converter for SubFM-1 / SubCore UI assets.

Closes tooling gap #2 of the FM-1 UI graphics study (design-language research
input `fm1-ui-graphics-study.md` section 3.2): no generic image -> RGB565
C-table converter with dithering existed anywhere in the ecosystem -- every
repo hand-rolled its own (OberVave `make_logo.py`, SLOOP `gen_logo.py`, Skiff
`gen_sprites.py`, Felucca `gen_aa_font.py`). The RLE *format* adopted here
(palette table + (run, palette-index) pairs) follows the OberVave/SLOOP
precedent; this encoder is our own (attribution register row 9). Gap #1 (no
shared palette tooling) is addressed by mirroring the site palette below.

Conversion contract (design-language draft section 5a.1, site-derived):

    RGB565 = (r >> 3) << 11 | (g >> 2) << 5 | (b >> 3)

`site/css/site.css` `:root` custom properties are the single source of truth
for the house palette; HOUSE_PALETTE below mirrors them and is unit-checked
against the stylesheet itself (tests/test_img2subcore.py), so phone and panel
can never drift apart silently.

Why dithering exists (study section 3.2 gap #2 / section 4.x): RGB565 keeps
5/6/5 bits, so smooth gradients BAND visibly without dither. `--dither`
offers Floyd-Steinberg error diffusion (`floyd`) and an 8x8 Bayer ordered
dither (`noise`, deterministic -- no RNG, so golden hashes stay stable).
The tool detects gradient-rich input and prints the standing recommendation
when `--dither none` would band.

Usage:

    python3 tools/img2subcore.py art.png --license-class CLASS [--rle]
            [--dither none|floyd|noise] [--name IDENT]
            [--class font|icon|splash|backdrop] [--out FILE]
            [--background 0a0918]

--license-class is REQUIRED and the accepted classes are exactly:

    CC0                        public-domain dedication (SLOOP CC0-kit precedent)
    ORIGINAL                   our own work (house-palette-derived art authored here)
    OFL                        SIL Open Font License 1.1 (Terminus precedent)
    MIT-BSD-Apache-with-text   permissive MIT/BSD/Apache-2.0 material whose
                               copyright notice + full licence text travel with it

A MISSING or UNACCEPTABLE class is refused with a distinct error exit (3,
"LICENSE REFUSAL") -- a separate failure mode from size-ceiling warnings,
which stay exit 0. Rationale: the Felucca-lineage repos all inherited an
"all rights reserved, licence terms will be published later" asset carve-out
that their forks have carried unresolved for 12+ weeks (Learn-from-13 study,
systemic-debt finding). SubFM-1 bakes the CC0-or-original rule into the
pipeline so our assets never join that debt; docs/PREVIEW-LOOP.md carries the
class table and the attribution-ledger reasoning.

stdout receives a paste-ready C snippet (include guard, tables, and a
`SUBCORE-ASSET` provenance marker line -- now carrying `license=<CLASS>` --
consumed by the build_app.py asset-budget gate). The size report (payload
bytes, KiB, % of the class ceiling and of the 64 KiB total default ceiling,
per-class breakdown, licence class) and advisories go to STDERR, so stdout
stays pipeable. Being over a ceiling is a LOUD WARNING here, not an error --
enforcement lives in the build gate (`tools/build_app.py`, exit 6), so
exploratory conversions never dead-end. Licence refusal, by contrast, is
never exploratory-passable: no snippet is emitted without a declared class.

Stdlib + Pillow only. Tested against Pillow 13.0.0; API surface used:
open / convert / paste / getdata / getpalette / quantize / save.
"""
from __future__ import annotations

import argparse
import hashlib
import re
import sys
from pathlib import Path

TOOL_VERSION = "1.1"

# --- asset licence classes (amendment: Learn-from-13 systemic-debt finding) ----
# Every asset crossing into SubFM-1 must declare one of these at conversion
# time; anything else is refused (exit 3, "LICENSE REFUSAL"). The forbidden
# default in the ecosystem is the Felucca-lineage carve-out: "all rights
# reserved, licence terms will be published later" -- inherited by nearly
# every downstream fork and unresolved for 12+ weeks (research/
# learn-from-13-study.md). SubFM-1 assets never join that debt. Kept in sync
# with tools/build_app.py ASSET_LICENSE_CLASSES by a unit test.
LICENSE_CLASSES = ("CC0", "ORIGINAL", "OFL", "MIT-BSD-Apache-with-text")
LICENSE_GLOSSES = {
    "CC0": "public-domain dedication",
    "ORIGINAL": "our own work (SubFM-1 authored)",
    "OFL": "SIL Open Font License 1.1",
    "MIT-BSD-Apache-with-text": "permissive MIT/BSD/Apache-2.0 with text kept",
}
LICENSE_REFUSAL_EXIT = 3  # distinct from input errors (2) and size warnings (0)

try:
    from PIL import Image
except ImportError:  # pragma: no cover -- environment guard, message teaches the fix
    print("img2subcore: ERROR: Pillow is required (pip3 install Pillow); "
          "see docs/BUILDING.md prerequisites", file=sys.stderr)
    sys.exit(2)

# --- house palette ---------------------------------------------------------
# Mirrors site/css/site.css :root (fetched values, 2026-12-23). Hex strings are
# the SSOT transcription; the unit test re-derives them from the stylesheet.
HOUSE_PALETTE = {
    "SUB_BG":       "#0a0918",
    "SUB_BG_DEEP":  "#060512",
    "SUB_PANEL":    "#161331",
    "SUB_LINE":     "#322c55",
    "SUB_TEXT":     "#edeafc",
    "SUB_DIM":      "#b6b0d4",
    "SUB_MAGENTA":  "#ff6ec7",
    "SUB_CYAN":     "#67e8f9",
    "SUB_SUN":      "#fb923c",
    "SUB_PEACH":    "#fdba74",
    "SUB_OK":       "#5eead4",
    "SUB_BAD":      "#ffa1b4",
    "SUB_CHROME":   "#cfcbe6",
    "SUB_INK":      "#1c0616",
}

# Ratified q5 ceilings (design-language plan, owner-ratified 2026-12-23):
# total 64 KiB -- fonts 24 / icons 8 / splash 16 / backdrop 32. Kept in sync
# with tools/build_app.py ASSET_BUDGET_DEFAULTS_KB by a unit test.
CEILINGS_KB = {"font": 24, "icon": 8, "splash": 16, "backdrop": 32}
TOTAL_CEILING_KB = 64
CLASS_CHOICES = ("font", "icon", "splash", "backdrop")

# 8x8 Bayer matrix (ordered dither thresholds, 0..63).
BAYER8 = (
    (0, 32, 8, 40, 2, 34, 10, 42),
    (48, 16, 56, 24, 50, 18, 58, 26),
    (12, 44, 4, 36, 14, 46, 6, 38),
    (60, 28, 52, 20, 62, 30, 54, 22),
    (3, 35, 11, 43, 1, 33, 9, 41),
    (51, 19, 59, 27, 49, 17, 57, 25),
    (15, 47, 7, 39, 13, 45, 5, 37),
    (63, 31, 55, 23, 61, 29, 53, 21),
)


def die(msg: str, code: int = 2) -> None:
    print(f"img2subcore: ERROR: {msg}", file=sys.stderr)
    sys.exit(code)


def validate_license_class(lc: str | None) -> str:
    """Amendment gate (Learn-from-13 systemic-debt finding): every asset must
    declare its licence class up front. MISSING or UNACCEPTABLE => distinct
    refusal (exit 3, 'LICENSE REFUSAL'), never a silent pass and never the
    size-violation failure mode. Returns the validated class."""
    if lc is None or not str(lc).strip():
        print(
            "img2subcore: LICENSE REFUSAL: no --license-class declared.\n"
            "  Every asset entering SubFM-1 must carry a licence class:\n"
            + "".join(f"    {c:<26} {LICENSE_GLOSSES[c]}\n" for c in LICENSE_CLASSES)
            + "  Why: the Felucca-lineage repos inherited an 'all rights reserved,\n"
            "  licence terms will be published later' asset carve-out that their forks\n"
            "  carried unresolved (Learn-from-13 study, systemic-debt finding).\n"
            "  SubFM-1 assets never join that debt. See docs/PREVIEW-LOOP.md.",
            file=sys.stderr)
        sys.exit(LICENSE_REFUSAL_EXIT)
    if lc not in LICENSE_CLASSES:
        print(
            f"img2subcore: LICENSE REFUSAL: --license-class {lc!r} is not accepted.\n"
            "  Accepted classes (exactly):\n"
            + "".join(f"    {c:<26} {LICENSE_GLOSSES[c]}\n" for c in LICENSE_CLASSES)
            + "  An all-rights-reserved / 'terms later' provenance is refused BY\n"
            "  DESIGN -- it is the systemic debt every Felucca-lineage fork carries\n"
            "  (Learn-from-13 study). See docs/PREVIEW-LOOP.md.",
            file=sys.stderr)
        sys.exit(LICENSE_REFUSAL_EXIT)
    return lc


def rgb565(r: int, g: int, b: int) -> int:
    """The house conversion (draft section 5a.1): truncate 8->5/6/5 bits."""
    return ((r >> 3) << 11) | ((g >> 2) << 5) | (b >> 3)


def dequant565(v: int) -> tuple:
    """Canonical 565 -> 888 bit-replication expansion (diagnostics only)."""
    r5 = (v >> 11) & 0x1F
    g6 = (v >> 5) & 0x3F
    b5 = v & 0x1F
    return ((r5 << 3) | (r5 >> 2), (g6 << 2) | (g6 >> 4), (b5 << 3) | (b5 >> 2))


def hex565(token_hex: str) -> int:
    h = token_hex.lstrip("#")
    return rgb565(int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def derive_name(path: Path) -> str:
    n = re.sub(r"[^A-Za-z0-9]", "_", path.stem).upper()
    if not n or n[0].isdigit():
        n = "_" + n
    return n


def _pixels(im):
    """Pixel sequence across Pillow versions: get_flattened_data() on 13+,
    getdata() before (deprecated there -- silenced so builds stay clean)."""
    fn = getattr(im, "get_flattened_data", None)
    if callable(fn):
        return list(fn())
    import warnings
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        return list(im.getdata())


def load_pixels(path: Path, background: str) -> tuple:
    """Open a PNG (any mode), composite alpha over --background, return (w, h, px)."""
    try:
        im = Image.open(path)
        im.load()
    except Exception as e:  # noqa: BLE001 -- Pillow raises many types; teach, don't trace
        die(f"cannot open {path}: {e}")
    br = int(background[0:2], 16)
    bg = int(background[2:4], 16)
    bb = int(background[4:6], 16)
    if im.mode in ("RGBA", "LA", "PA") or (im.mode == "P" and "transparency" in im.info):
        im = im.convert("RGBA")
        base = Image.new("RGB", im.size, (br, bg, bb))
        base.paste(im, mask=im.split()[-1])
        im = base
    else:
        im = im.convert("RGB")
    w, h = im.size
    return w, h, _pixels(im)


# --- dithering --------------------------------------------------------------

def dither_none(px: list, w: int = 0, h: int = 0) -> list:
    return [tuple(p) for p in px]


def dither_floyd(px: list, w: int, h: int) -> list:
    """Floyd-Steinberg error diffusion. Deterministic: fixed scan order, no RNG.

    The diffused error is measured against the DEQUANTISED 565 value (the
    colour the panel will actually show), not against the rounded integer --
    measuring against the integer would make the diffusion a no-op on integer
    sources (unit-proven in tests/test_img2subcore.py)."""
    buf = [[float(c) for c in p] for p in px]
    out = []
    for y in range(h):
        for x in range(w):
            i = y * w + x
            old = buf[i]
            new = [min(255, max(0, int(round(old[c])))) for c in range(3)]
            out.append(tuple(new))
            # error = what we asked for minus what 565 can actually deliver
            q = dequant565(rgb565(new[0], new[1], new[2]))
            err = [old[c] - q[c] for c in range(3)]
            if any(err):
                # (x+1,y) 7/16 | (x-1,y+1) 3/16 | (x,y+1) 5/16 | (x+1,y+1) 1/16
                spread = ((x + 1, y, 7), (x - 1, y + 1, 3), (x, y + 1, 5), (x + 1, y + 1, 1))
                for sx, sy, num in spread:
                    if 0 <= sx < w and 0 <= sy < h:
                        j = sy * w + sx
                        f = num / 16.0
                        for c in range(3):
                            buf[j][c] += err[c] * f
    return out


def dither_noise(px: list, w: int, h: int) -> list:
    """8x8 Bayer ordered dither. Deterministic (no RNG): golden-hash friendly."""
    out = []
    for y in range(h):
        for x in range(w):
            r, g, b = px[y * w + x]
            t = BAYER8[y % 8][x % 8] / 64.0 - 0.5  # -0.5 .. +~0.48
            r2 = min(255, max(0, int(r + t * 8 + 0.5)))
            g2 = min(255, max(0, int(g + t * 4 + 0.5)))
            b2 = min(255, max(0, int(b + t * 8 + 0.5)))
            out.append((r2, g2, b2))
    return out


DITHERS = {"none": dither_none, "floyd": dither_floyd, "noise": dither_noise}


def to565(px: list) -> list:
    return [rgb565(r, g, b) for (r, g, b) in px]


# --- palette + RLE ----------------------------------------------------------

def quantize_via_pillow(px8: list, w: int, h: int, max_colors: int = 256):
    """Median-cut quantisation for colour-rich images. Returns (pal565, indices, exact?)."""
    im = Image.new("RGB", (w, h))
    im.putdata(px8)
    q = im.quantize(colors=max_colors, method=Image.Quantize.MEDIANCUT)
    pal_flat = q.getpalette()[: max_colors * 3]
    npal = len(pal_flat) // 3
    pal565 = [rgb565(pal_flat[i * 3], pal_flat[i * 3 + 1], pal_flat[i * 3 + 2])
              for i in range(npal)]
    return pal565, _pixels(q), False


def rle_encode(indices: list, run_cap: int = 0xFFFF):
    """Run-length encode a flat index stream; runs longer than run_cap are split."""
    runs = []
    start = 0
    cur = indices[0] if indices else 0
    for i in range(1, len(indices) + 1):
        if i == len(indices) or indices[i] != cur or (i - start) >= run_cap:
            runs.append((i - start, cur))
            if i < len(indices):
                start = i
                cur = indices[i]
    return runs


# --- gradient-band awareness -------------------------------------------------

# A "gentle step" is an adjacent-pixel pair (horizontal OR vertical) whose worst
# channel delta is in 1..GENTLE_MAX: the signature of a smooth ramp being
# quantised. Flat areas give delta 0 (no banding risk); hard edges/noise give
# big deltas. Density of gentle steps over ALL adjacent pairs is the
# gradient-richness score. Calibrated (tests/test_img2subcore.py): flat colour
# 0.0; pure vertical ramp ~0.5 (its horizontal pairs are delta-0 by nature);
# the grid-horizon kit mock ~0.27; hard-edge/noise art stays well below the
# 0.25 advisory threshold.
GENTLE_MAX = 24
GRADIENT_DENSITY_THRESHOLD = 0.25


def gradient_analysis(px: list, w: int, h: int):
    """Return (density, gentle_fraction_of_pairs). Density = gentle steps /
    all adjacent pairs (both directions). Bidirectional on purpose: a vertical
    dusk ramp is horizontal-uniform per row, so a row-only scan would miss it."""
    gentle = total = 0
    for y in range(h):
        base = y * w
        for x in range(w - 1):
            a, b = px[base + x], px[base + x + 1]
            total += 1
            d = max(abs(a[0] - b[0]), abs(a[1] - b[1]), abs(a[2] - b[2]))
            if 0 < d <= GENTLE_MAX:
                gentle += 1
    for x in range(w):
        for y in range(h - 1):
            a, b = px[y * w + x], px[(y + 1) * w + x]
            total += 1
            d = max(abs(a[0] - b[0]), abs(a[1] - b[1]), abs(a[2] - b[2]))
            if 0 < d <= GENTLE_MAX:
                gentle += 1
    density = gentle / total if total else 0.0
    return density


def banding_advice(density: float, dither: str):
    """Standing recommendation line (None when nothing to advise)."""
    if dither == "none" and density >= GRADIENT_DENSITY_THRESHOLD:
        return (f"ADVISORY: gradient-rich input detected (gentle-step density "
                f"{density:.2f} >= {GRADIENT_DENSITY_THRESHOLD}); RGB565 gradients "
                f"band without dither -- recommend --dither floyd (photo-ish art) "
                f"or --dither noise (deterministic 8x8 Bayer ordered dither, "
                f"golden-hash safe). [study section 3.2 gap #2]")
    return None


# --- size report -------------------------------------------------------------

def size_report(payload_bytes: int, klass: str, raw_bytes: int | None = None):
    """Pure math for the report: KiB, % of class ceiling, % of the 64 KiB total,
    per-class breakdown context. Returned as a dict so tests can assert math."""
    kb = payload_bytes / 1024.0
    ceil_kb = CEILINGS_KB[klass]
    return {
        "bytes": payload_bytes,
        "kib": kb,
        "class": klass,
        "class_ceiling_kb": ceil_kb,
        "pct_of_class": (kb / ceil_kb * 100.0) if ceil_kb else 0.0,
        "pct_of_total": kb / TOTAL_CEILING_KB * 100.0,
        "over_class": payload_bytes > ceil_kb * 1024,
        "over_total": payload_bytes > TOTAL_CEILING_KB * 1024,
        "ceilings_kb": dict(CEILINGS_KB),
        "total_ceiling_kb": TOTAL_CEILING_KB,
        "rle_inflation_pct": (None if not raw_bytes else
                              (payload_bytes - raw_bytes) / raw_bytes * 100.0),
    }


def max_channel_error(src_px: list, codes565: list) -> int:
    """Worst per-channel |source - dequant(decoded565)| across the image.
    Metric definition is documented in the module docstring of the tests; the
    canonical bit-replication expansion carries a small inherent bias (<=7 R/B,
    <=3 G) even for exactly-representable colours."""
    worst = 0
    for (r, g, b), v in zip(src_px, codes565):
        r8, g8, b8 = dequant565(v)
        worst = max(worst, abs(r - r8), abs(g - g8), abs(b - b8))
    return worst


# --- C emission ---------------------------------------------------------------

def emit_c(name: str, w: int, h: int, codes565: list, pal565: list | None,
           runs: list | None, marker: str) -> str:
    lines = []
    lines.append("/* Generated by tools/img2subcore.py %s -- do not edit by hand." % TOOL_VERSION)
    lines.append(" * %s" % marker)
    lines.append(" */")
    lines.append("#ifndef %s_H" % name)
    lines.append("#define %s_H" % name)
    lines.append("")
    lines.append("#include <stdint.h>")
    lines.append("")
    lines.append("#define %s_W %d" % (name, w))
    lines.append("#define %s_H_PX %d" % (name, h))
    lines.append("")
    if pal565 is None:
        lines.append("static const uint16_t %s_PX[%d * %d] = {" % (name, w, h))
        for i in range(0, len(codes565), 12):
            chunk = codes565[i:i + 12]
            lines.append("    " + ", ".join("0x%04X" % c for c in chunk) + ",")
        lines.append("};")
    else:
        assert pal565 is not None and runs is not None
        lines.append("#define %s_NPAL %d" % (name, len(pal565)))
        lines.append("#define %s_NRLE %d" % (name, len(runs)))
        lines.append("")
        lines.append("static const uint16_t %s_PAL[%s_NPAL] = {" % (name, name))
        for i in range(0, len(pal565), 12):
            chunk = pal565[i:i + 12]
            lines.append("    " + ", ".join("0x%04X" % c for c in chunk) + ",")
        lines.append("};")
        lines.append("")
        lines.append("/* Row-major (run, palette-index) pairs; run <= 65535. */")
        lines.append("static const uint16_t %s_RLE[][2] = {" % name)
        for i in range(0, len(runs), 8):
            chunk = runs[i:i + 8]
            lines.append("    " + ", ".join("{ %d, %d }" % (rn, ix) for rn, ix in chunk) + ",")
        lines.append("};")
    lines.append("")
    lines.append("#endif /* %s_H */" % name)
    return "\n".join(lines) + "\n"


def make_marker(klass: str, name: str, nbytes: int, src: Path, sha: str,
                dither: str, rle: bool, license_class: str) -> str:
    return (f"SUBCORE-ASSET class={klass} name={name} bytes={nbytes} "
            f"license={license_class} "
            f"src={src.name} sha256={sha} dither={dither} "
            f"rle={'on' if rle else 'off'} gen=img2subcore.py/{TOOL_VERSION}")


# --- pipeline ------------------------------------------------------------------

def convert(path: Path, dither: str, klass: str, name: str | None,
            use_rle: bool, background: str, license_class: str | None = None) -> tuple:
    """Full pipeline; returns (c_text, report_dict). Raises SystemExit on bad input.

    license_class is validated FIRST (amendment gate): a missing/unacceptable
    class refuses with exit 3 before any pixel work happens -- the refusal is
    a distinct failure mode from size-ceiling warnings (which stay exit 0)."""
    license_class = validate_license_class(license_class)
    if not path.is_file():
        die(f"no such file: {path}")
    name = name or derive_name(path)
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name):
        die(f"--name {name!r} is not a valid C identifier")
    w, h, src_px = load_pixels(path, background)
    dithered = DITHERS[dither](src_px, w, h)
    codes = to565(dithered)
    src_sha = hashlib.sha256(path.read_bytes()).hexdigest()

    pal = runs = None
    exact = True
    nruns = 0
    raw_payload = 2 * w * h
    if use_rle:
        uniq = list(dict.fromkeys(codes))
        if len(uniq) <= 256:
            idx_map = {v: i for i, v in enumerate(uniq)}
            pal = uniq
            indices = [idx_map[v] for v in codes]
        else:
            pal, indices, _ = quantize_via_pillow(dithered, w, h)
            exact = False
        runs = rle_encode(indices)
        nruns = len(runs)
        payload = 2 * len(pal) + 4 * len(runs)
    else:
        payload = raw_payload

    report = size_report(payload, klass, raw_payload if use_rle else None)
    report.update({
        "w": w, "h": h, "name": name, "dither": dither, "rle": use_rle,
        "npal": len(pal) if pal else 0, "nruns": nruns,
        "exact_palette": exact if use_rle else None,
        # Uniform metric: worst per-channel |source - dequant(code)|. With
        # --dither none this exposes the inherent 5/6/5 truncation bias (<=7);
        # dithered variants add diffusion error on top (lossy BY DESIGN).
        "max_channel_error": max_channel_error(src_px, codes),
        "gradient_density": gradient_analysis(src_px, w, h),
        "sha256": src_sha, "src": str(path),
        "license_class": license_class,
    })

    marker = make_marker(klass, name, payload, path, src_sha, dither, use_rle,
                         license_class)
    c_text = emit_c(name, w, h, codes, pal, runs, marker)
    return c_text, report


def print_report(rep: dict, adv: str | None) -> None:
    p = lambda *a: print(*a, file=sys.stderr)  # noqa: E731
    p(f"img2subcore: {rep['src']} {rep['w']}x{rep['h']} -> {rep['name']} "
      f"(class={rep['class']}, licence={rep.get('license_class', '?')}, "
      f"dither={rep['dither']}, rle={'on' if rep['rle'] else 'off'})")
    p(f"  licence class: {rep.get('license_class', '?')} -- "
      f"{LICENSE_GLOSSES.get(rep.get('license_class'), 'declared at conversion')} "
      f"(attribution ledger: SubFM-1 assets never join the all-rights-reserved debt)")
    p(f"  payload: {rep['bytes']:,} B = {rep['kib']:.1f} KiB")
    verdict = "OVER" if rep["over_class"] else "within"
    p(f"  class ceiling ({rep['class']}): {rep['class_ceiling_kb']} KiB -> "
      f"{verdict} ({rep['pct_of_class']:.1f}% of ceiling)")
    p(f"  total default ceiling: {rep['total_ceiling_kb']} KiB -> "
      f"{rep['pct_of_total']:.1f}% used by this asset")
    p("  ceilings (KiB): " + " / ".join(f"{k} {v}" for k, v in rep["ceilings_kb"].items())
      + f" / total {rep['total_ceiling_kb']}")
    if rep["rle"]:
        pal_note = ("exact palette" if rep["exact_palette"] else
                    "QUANTISED palette (>256 colours -- lossy, second quantisation stage)")
        p(f"  RLE: {rep['npal']} palette entries, {rep['nruns']} runs -- {pal_note}")
        if rep["rle_inflation_pct"] is not None:
            infl = rep["rle_inflation_pct"]
            if infl > 0:
                p(f"  ADVISORY: RLE payload is {infl:.0f}% LARGER than raw RGB565 "
                  f"(too much colour variety for runs) -- consider --rle off or fewer colours")
    p(f"  max channel error vs source: {rep['max_channel_error']}/255 "
      f"({'dithered -- lossy BY DESIGN' if rep['dither'] != 'none' else 'inherent 5/6/5 truncation bias'}; "
      f"RGB565 keeps 5/6/5 bits)")
    if rep["gradient_density"] >= GRADIENT_DENSITY_THRESHOLD:
        p(f"  gradient density: {rep['gradient_density']:.2f} "
          f"(banding-advisory threshold {GRADIENT_DENSITY_THRESHOLD})")
    if adv:
        p("  " + adv)
    if rep["over_class"] or rep["over_total"]:
        p(f"  WARNING: over the {rep['class']} ceiling "
          f"({'and total' if rep['over_total'] else ''}) -- the build_app.py asset "
          f"gate will FAIL this app at build time (exit 6) unless app.json declares "
          f"a higher asset_budget")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        description="PNG -> RGB565 C-table converter (SubFM-1 design-language tooling).",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="Ceilings are the ratified q5 defaults (fonts 24 / icons 8 / splash 16 "
               "/ backdrop 32, total 64 KiB); per-app overrides live in app.json "
               "asset_budget and are enforced by tools/build_app.py.")
    ap.add_argument("png", help="input PNG (any size; alpha composited over --background)")
    ap.add_argument("--license-class", dest="license_class", metavar="CLASS",
                    help="REQUIRED provenance declaration for this asset; accepted "
                         "exactly: CC0 | ORIGINAL | OFL | MIT-BSD-Apache-with-text. "
                         "Missing/unacceptable => LICENSE REFUSAL, exit 3 (distinct "
                         "from size-ceiling warnings). See docs/PREVIEW-LOOP.md.")
    ap.add_argument("--rle", action="store_true",
                    help="emit palette + (run,index) RLE tables instead of a raw pixel array")
    ap.add_argument("--dither", choices=("none", "floyd", "noise"), default="none",
                    help="none (default), floyd (Floyd-Steinberg), noise (deterministic "
                         "8x8 Bayer ordered dither)")
    ap.add_argument("--name", help="C identifier for the tables (default: filename, uppercased)")
    ap.add_argument("--class", dest="klass", choices=CLASS_CHOICES, default="icon",
                    help="asset class -> which ceiling the size report grades against "
                         "(default: icon)")
    ap.add_argument("--out", metavar="FILE", help="write the C snippet to FILE (default: stdout)")
    ap.add_argument("--background", default=HOUSE_PALETTE["SUB_BG"].lstrip("#"),
                    metavar="RRGGBB", help="alpha composite background (default: house SUB_BG 0a0918)")
    a = ap.parse_args(argv)

    if not re.fullmatch(r"[0-9a-fA-F]{6}", a.background):
        die(f"--background {a.background!r} must be 6 hex digits (RRGGBB)")

    c_text, rep = convert(Path(a.png), a.dither, a.klass, a.name, a.rle, a.background,
                          a.license_class)
    adv = banding_advice(rep["gradient_density"], a.dither)

    if a.out:
        out = Path(a.out)
        out.write_text(c_text, encoding="utf-8")
        print(f"img2subcore: wrote {out} ({len(c_text.encode('utf-8')):,} B of C source)",
              file=sys.stderr)
    else:
        sys.stdout.write(c_text)

    print_report(rep, adv)
    return 0


if __name__ == "__main__":
    sys.exit(main())
