#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 SubFM-1 contributors (Prometheus lab)
"""Overlay builder: apps/<id>/ + firmware/subcore -> build/<id>.fwsc (+ sha256).

SPEC §5.2. One app is one compilation unit laid over the pinned SubCore:

  1. read apps/<id>/app.json (identity + metadata; missing fields are a hard
     error listing every missing field -- no silent defaults for identities)
  2. materialize a workspace build/ws/<id>/: copy firmware/subcore, overlay
     apps/<id>/src/app.c onto the firmware/src/dinghy.c slot, rewrite the
     identity constants in the COPIED tools/build.py and firmware/src/store.h
     (every rewrite asserts its anchor matched exactly once across the
     builder's known generation forms -- ANCHOR_GENERATIONS below; a SubCore
     refactor, repoint, or half-merged tree fails loudly here instead of
     shipping the wrong identity)
  3. run the copied build.sh with JIELI_TOOLCHAIN / AC79_SDK from the env
     (SubCore defaults), passing --release through
  4. rename the outputs to build/<stem>[-<version>].fwsc, compute sha256,
     write build/<artifact>.sha256, print sizes and the identity
  5. VERIFY independently: decode the identity straight out of the package
     bytes (the marker scheme of SubCore's fm1pkg_make.ufw / fm1_install.
     product_of: 20 identity blocks of 0x30 B, one marker byte at 0x2F,
     char i present when marker != 0x7D, ord = (marker - i - 1) & 0xFF) and
     require the FELUCCA-LOADER-1 mark, so the vendored desktop installer
     accepts the result. The build log's claim, the bytes, and the expected
     identity must all agree or the build fails.
  6. --host-tests runs SubCore's tests/run_host.sh on the OVERLAID engine
     (native cc, no hardware): WAV + screen PNGs land in build/host/<id>/
  7. --check validates prerequisites without building (toolchain, SDK pinned
     hashes parsed from the submodule's own build.py, app.json completeness)

Modes:  build_app.py <id> [--release X.Y[.Z][-suf]] [--host-tests]
        build_app.py <id> --check
The builder never touches the submodule in place and never edits the repo
outside build/. It performs no network access.

After a successful build (and inside `--check`), an asset-budget gate measures
the app's OWN emitted UI asset tables -- summed from the SUBCORE-ASSET
provenance markers that tools/img2subcore.py embeds in every C snippet it
emits -- against the ratified q5 ceilings declared (optionally) in app.json
as "asset_budget" (defaults: fonts 24 / icons 8 / splash 16 / backdrop 32 KiB,
total 64). Over ceiling => loud failure, exit 6, per-class breakdown. A marker
declaring a licence class outside the accepted ledger (CC0 / ORIGINAL / OFL /
MIT-BSD-Apache-with-text) => loud failure, exit 7; each asset's licence class
is surfaced in the budget report (amendment: Learn-from-13 systemic-debt
finding -- SubFM-1 assets never join the all-rights-reserved debt).
Measurement contract + fixtures: docs/ADDING-AN-APP.md "Asset budget",
docs/PREVIEW-LOOP.md "Asset licence classes", tests/test_asset_budget.py.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import TypedDict

ROOT = Path(__file__).resolve().parents[1]
SUBCORE = ROOT / "firmware" / "subcore"
BUILD = ROOT / "build"
WS = BUILD / "ws"

TOOLCHAIN_SHA256 = "a1545cddbc451a06bac43eb5cd96d831470c42a97c5c0b1f98879a20fc7647bd"
# Recorded in docs/BUILDING.md (measured 2026-12-23 from
# pkgman.jieliapp.com/s/linux-toolchain -> jieli-linux-toolchains-20260730.1;
# independently corroborated by the zvenson/fm1-build@v1 pin). SPEC §7.3:
# if JieLi ever serves different bits, --check fails rather than rebuilds.
TOOLCHAIN_DIR_NAME = "jieli-linux-toolchains-20260730.1"

APP_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,30}$")
RELEASE_RE = re.compile(r"^(\d)\.(\d)(\.\d)?(-[A-Za-z0-9]+)?$")
LOADER_MARK = b"FELUCCA-LOADER-1"  # constant value from SubCore tools/fm1_install.py

BUILD_FIELDS = ["product", "board_prefix", "data_family", "screen_name",
                "screen_colour", "screen_colour2", "store_magic", "package_stem"]
META_FIELDS = ["name", "version", "author", "license", "description", "tags",
               "min_subcore", "channel"]

# --- Asset-budget gate (design-language WP-B, owner-ratified q5, 2026-12-23) --
# Ratified default ceilings: fonts 24 / icons 8 / splash 16 / backdrop 32 KiB,
# total 64 KiB -- grounded in the FM-1 UI graphics study section 4.3 ecosystem
# maxima (JIANT rejected 262 KB of pre-baked screens that overflowed the app
# region by 113,768 B; OberVave's ~31 KB RLE splash is the largest single UI
# asset that survived in the wild). NOTE, verbatim from the ratification: the
# per-class defaults sum to 80 while the ratified TOTAL is 64 -- both numbers
# are enforced literally (see effective_total_kb): with no declaration the
# 64 KiB total is the binding constraint; an app that DECLARES asset_budget
# owns its budget and its total becomes the sum of its effective ceilings.
# app.json MAY declare per-class overrides:
#
#     "asset_budget": {"fonts_kb": 24, "icons_kb": 8, "splash_kb": 16,
#                      "backdrop_kb": 32}          # any subset; rest default
#
# MEASUREMENT METHOD (documented contract): the gate sums the `bytes=` payload
# declared by the SUBCORE-ASSET provenance markers that tools/img2subcore.py
# embeds in every C snippet it emits, scanning the app's OWN tree
# (apps/<id>/**/*.c|h). SubCore base assets (e.g. the house font header) are
# base-owned, ship with every app identically, and are EXCLUDED by construction
# -- this gate measures what the app contributes, not what the base carries.
# Identical markers (same class/name/bytes/sha256) count once; a line that
# looks like a marker but does not parse is a hard error, never silently
# ignored. Over ceiling => exit 6 with a per-class breakdown. Unit-proven:
# tests/test_asset_budget.py (under/over/malformed fixtures).
ASSET_BUDGET_DEFAULTS_KB = {"fonts_kb": 24, "icons_kb": 8, "splash_kb": 16,
                            "backdrop_kb": 32}
# budget key -> converter asset class (img2subcore.py --class vocabulary)
ASSET_CLASS_FOR_BUDGET_KEY = {"fonts_kb": "font", "icons_kb": "icon",
                              "splash_kb": "splash", "backdrop_kb": "backdrop"}
ASSET_CLASSES = tuple(ASSET_CLASS_FOR_BUDGET_KEY.values())

# Overlay anchor generations (SubFM-1 <-> fm-1-subcore lockstep contract).
# The seven identity literals the builder patches are byte-exact AND
# value-embedded: the anchor string contains the SubCore default it replaces
# (fm-1-subcore docs/APPS-INTERFACE.md "The seven patched literals"). Apps pin
# SubCore by TAG, so one builder must serve trees from several eras: this table
# lists every known generation of the seven literals, OLDEST FIRST. A
# checked-out tree must fit EXACTLY ONE generation (every literal of it
# occurring exactly once); anything else -- unknown literal, moved constant,
# duplicated anchor, or a half-merged repoint -- fails loudly (exit 3), never
# silently.
# Repointing a SubCore default is a coordinated two-repo edit: the new value
# lands in fm-1-subcore tools/build.py AND a new generation is appended HERE,
# in the same window. Generations are never removed while a published app pin
# can still resolve to them. Unit-proven: tests/test_build_app_anchors.py.
class AnchorGeneration(TypedDict):
    label: str                      # human-readable era name (failure output)
    files: dict[str, dict[str, str]]  # relative path -> {anchor: literal}


ANCHOR_GENERATIONS: tuple[AnchorGeneration, ...] = (
    {
        "label": "subcore-v0.1..v0.2 placeholder family FM-1_94x",
        "files": {
            "tools/build.py": {
                "BOARD_PREFIX(fm1)": '"fm1": "FM-1_94"',
                "DATA_FAMILY":       'DATA_FAMILY = "TWOOP"',
                "SCREEN_NAME":       'SCREEN_NAME = "TWO OP"',
                "SCREEN_COLOUR":     "SCREEN_COLOUR = 0x471A",
                "SCREEN_COLOUR2":    "SCREEN_COLOUR2 = 0x755F",
                "PRODUCT(dev)":      'PRODUCT = "FM-1_940"',
            },
            "firmware/src/store.h": {
                "STORE_MAGIC": "#define STORE_MAGIC 0x54574F50u",
            },
        },
    },
    {
        "label": "subcore-v0.3+ owner-chosen family FM-1_07x (decision 2026-12-23)",
        "files": {
            "tools/build.py": {
                "BOARD_PREFIX(fm1)": '"fm1": "FM-1_07"',
                "DATA_FAMILY":       'DATA_FAMILY = "TWOOP"',
                "SCREEN_NAME":       'SCREEN_NAME = "TWO OP"',
                "SCREEN_COLOUR":     "SCREEN_COLOUR = 0x471A",
                "SCREEN_COLOUR2":    "SCREEN_COLOUR2 = 0x755F",
                "PRODUCT(dev)":      'PRODUCT = "FM-1_070"',
            },
            "firmware/src/store.h": {
                "STORE_MAGIC": "#define STORE_MAGIC 0x54574F50u",
            },
        },
    },
)


def die(msg, code=2):
    print(f"build_app: ERROR: {msg}", file=sys.stderr)
    sys.exit(code)


def fail(msg, code=4):
    print(f"build_app: VERIFY FAILED: {msg}", file=sys.stderr)
    sys.exit(code)


def load_app(app_id):
    d = ROOT / "apps" / app_id
    if not d.is_dir():
        die(f"no such app: apps/{app_id} (existing: "
            f"{', '.join(p.name for p in sorted((ROOT/'apps').iterdir()) if p.is_dir()) or 'none'})")
    if not APP_ID_RE.match(app_id) or app_id != d.name:
        die(f"app id {app_id!r} must match ^[a-z0-9][a-z0-9-]{{1,30}}$ and its directory name")
    aj = d / "app.json"
    if not aj.is_file():
        die(f"apps/{app_id}/app.json is missing -- it is the only place app metadata lives (SPEC §3)")
    try:
        meta = json.loads(aj.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        die(f"apps/{app_id}/app.json is not valid JSON: {e}")
    missing = [f for f in BUILD_FIELDS + META_FIELDS if f not in meta or meta[f] in ("", None, [], {})]
    bad = [f for f in BUILD_FIELDS + META_FIELDS
           if f in meta and isinstance(meta[f], str) and "REPLACE" in meta[f].upper()]
    if missing or bad:
        die(f"apps/{app_id}/app.json incomplete:\n"
            f"  missing/empty: {', '.join(missing) or '-'}\n"
            f"  unfilled placeholders: {', '.join(bad) or '-'}\n"
            f"  (identity fields must be real: see docs/IDENTITIES.md and docs/ADDING-AN-APP.md)")
    if meta["package_stem"] != app_id:
        die(f"package_stem {meta['package_stem']!r} must equal the app id {app_id!r} (anti-drift rule)")
    bp, prod = meta["board_prefix"], meta["product"]
    if not (prod.startswith(bp) and len(prod) == len(bp) + 1 and prod[-1].isdigit()):
        die(f"product {prod!r} must be board_prefix {bp!r} + one minor digit (SubCore rule)")
    if not re.fullmatch(r"[A-Z0-9]{1,7}", meta["data_family"]):
        die(f"data_family {meta['data_family']!r} must be 1-7 chars of A-Z 0-9 (SMK store owner tag)")
    for f in ("screen_colour", "screen_colour2", "store_magic"):
        try:
            int(str(meta[f]), 0)
        except ValueError:
            die(f"{f} {meta[f]!r} is not a number (try 0x471A)")
    # the package encoder forbids identities where (ord(c)+i+1)&0xFF == 0x7D
    for i, c in enumerate(prod):
        if (ord(c) + i + 1) & 0xFF == 0x7D:
            die(f"product {prod!r}: character {c!r} at position {i} collides with the "
                f"unused-marker byte 0x7D -- the FM-1 package format cannot encode it")
    # optional asset_budget (WP-B q5): validated here so EVERY mode fails on a
    # malformed declaration before any build work happens
    if "asset_budget" in meta:
        ab = meta["asset_budget"]
        if not isinstance(ab, dict):
            die(f"apps/{app_id}/app.json asset_budget must be an object like "
                f'{{"fonts_kb": 24, "icons_kb": 8, "splash_kb": 16, "backdrop_kb": 32}}')
        unknown = sorted(set(ab) - set(ASSET_BUDGET_DEFAULTS_KB))
        if unknown:
            die(f"apps/{app_id}/app.json asset_budget has unknown key(s) {unknown}; "
                f"known keys: {sorted(ASSET_BUDGET_DEFAULTS_KB)}")
        for k, v in sorted(ab.items()):
            if isinstance(v, bool) or not isinstance(v, int) or v < 0:
                die(f"apps/{app_id}/app.json asset_budget.{k} must be a non-negative "
                    f"integer (KiB), got {v!r}")
    return d, meta


def effective_asset_budget(meta):
    """Declared asset_budget merged over the ratified q5 defaults (24/8/16/32)."""
    eff = dict(ASSET_BUDGET_DEFAULTS_KB)
    eff.update(meta.get("asset_budget") or {})
    return eff


# Ratified q5 total default ceiling (KiB). Deliberately NOT derived from the
# per-class defaults: the ratified numbers sum to 80 while the ratified total
# is 64, and both are enforced literally -- see effective_total_kb().
ASSET_BUDGET_TOTAL_DEFAULT_KB = 64


def effective_total_kb(meta):
    """The total ceiling that binds for this app.

    No asset_budget declaration -> the ratified 64 KiB total binds (it is
    STRICTER than the 80 KiB sum of the per-class defaults, so the default
    posture is the conservative one). Any declaration -> the app owns its
    budget: the total becomes the sum of its effective per-class ceilings,
    so declaring higher per-class ceilings necessarily raises the total too.
    """
    if meta.get("asset_budget"):
        return sum(effective_asset_budget(meta).values())
    return ASSET_BUDGET_TOTAL_DEFAULT_KB


# Strict marker contract emitted by tools/img2subcore.py (and honourable by
# hand-authored tables -- see docs/ADDING-AN-APP.md "Asset budget"). Anything
# that merely LOOKS like a marker but fails this pattern is a hard error: the
# gate must never silently under-count an app's assets. The `license=` field
# is OPTIONAL in the pattern (pre-1.1 markers and hand-written tables predate
# it) but is surfaced per asset in the budget report; a DECLARED licence value
# outside ASSET_LICENSE_CLASSES fails closed (exit 7, distinct failure mode).
# Amendment source: Learn-from-13 systemic-debt finding -- the Felucca-lineage
# "all rights reserved, terms later" asset carve-out must never cross into
# SubFM-1; class table + rationale live in docs/PREVIEW-LOOP.md.
ASSET_MARKER_RE = re.compile(
    r"SUBCORE-ASSET\s+class=(font|icon|splash|backdrop)\s+"
    r"name=([A-Za-z_][A-Za-z0-9_]*)\s+bytes=(\d+)"
    r"(?:\s+license=(\S+))?")

# Accepted licence classes -- kept verbatim in sync with img2subcore.py
# LICENSE_CLASSES by tests/test_asset_budget.py::LicenceClassSyncTest.
ASSET_LICENSE_CLASSES = ("CC0", "ORIGINAL", "OFL", "MIT-BSD-Apache-with-text")


def scan_asset_markers(app_dir):
    """Scan the app's OWN tree (apps/<id>/**/*.c|h) for SUBCORE-ASSET markers.

    Returns (markers, problems): each marker is
    {class, name, bytes, sha256|None, file}; problems lists every line that
    contains SUBCORE-ASSET but does not satisfy ASSET_MARKER_RE (with file:line).
    Only the app tree is scanned -- the build workspace copies app.c verbatim
    into the SubCore slot, so scanning both would double-count; base-subcore
    asset headers are base-owned and deliberately out of scope (see the gate
    comment above ASSET_BUDGET_DEFAULTS_KB)."""
    markers, problems = [], []
    for path in sorted(app_dir.rglob("*")):
        if path.suffix not in (".c", ".h") or not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError as e:  # pragma: no cover -- unreadable source is exotic
            problems.append(f"{path}: unreadable ({e})")
            continue
        for lineno, line in enumerate(text.splitlines(), 1):
            if "SUBCORE-ASSET" not in line:
                continue
            m = ASSET_MARKER_RE.search(line)
            if not m:
                problems.append(f"{path.relative_to(app_dir)}:{lineno}: malformed "
                                f"SUBCORE-ASSET marker: {line.strip()[:120]}")
                continue
            sha = re.search(r"\bsha256=([0-9a-f]{64})\b", line)
            lic = re.search(r"\blicense=(\S+)", line)
            markers.append({"class": m.group(1), "name": m.group(2),
                            "bytes": int(m.group(3)),
                            "sha256": sha.group(1) if sha else None,
                            "license": lic.group(1) if lic else None,
                            "file": f"{path.relative_to(app_dir)}:{lineno}"})
    return markers, problems


def gate_asset_budget(app_id, meta, quiet=False):
    """Post-build asset-budget gate. Fails (exit 6) loud on any per-class or
    total over-ceiling, and on any malformed marker. Prints a per-class
    breakdown either way (compact on pass)."""
    app_dir = ROOT / "apps" / app_id
    markers, problems = scan_asset_markers(app_dir)
    if problems:
        fail("asset-budget gate: malformed SUBCORE-ASSET marker(s) in "
             f"apps/{app_id}/ -- the measurement contract is exact-or-error, "
             "never silent:\n  " + "\n  ".join(problems), 6)
    # Licence-ledger check (amendment, Learn-from-13 systemic-debt finding): a
    # DECLARED licence value outside the accepted classes fails closed with its
    # OWN exit code (7) -- deliberately distinct from size violations (6) and
    # from the converter's refusal (3). Undeclared markers (pre-amendment /
    # hand-authored tables) are surfaced, not blocked, with an advisory.
    lic_bad = [m for m in markers
               if m["license"] is not None and m["license"] not in ASSET_LICENSE_CLASSES]
    if lic_bad:
        fail(f"asset LICENCE gate FAILED for apps/{app_id}: declared licence class "
             "outside the attribution ledger\n"
             "  accepted classes (exactly): " + ", ".join(ASSET_LICENSE_CLASSES) + "\n"
             + "\n".join(f"  {m['file']}: name={m['name']} licence={m['license']!r}"
                         for m in lic_bad) + "\n"
             "Fix: re-source the art under an accepted class or re-declare it. The "
             "Felucca-lineage 'all rights reserved, licence terms will be published "
             "later' asset carve-out is systemic debt carried unresolved by nearly "
             "every fork (Learn-from-13 study); SubFM-1 assets never join it. "
             "Class table + rationale: docs/PREVIEW-LOOP.md.", 7)
    measured = {cls: 0 for cls in ASSET_CLASSES}
    seen = set()
    counted = []
    for m in markers:
        key = (m["class"], m["name"], m["bytes"], m["sha256"], m["license"])
        if key in seen:
            continue  # identical provenance (same paste in two files) counts once
        seen.add(key)
        counted.append(m)
        measured[m["class"]] += m["bytes"]
    eff = effective_asset_budget(meta)
    rows, violations = [], []
    for key in ASSET_BUDGET_DEFAULTS_KB:
        cls = ASSET_CLASS_FOR_BUDGET_KEY[key]
        ceil_b = eff[key] * 1024
        used = measured[cls]
        rows.append((cls, used, ceil_b))
        if used > ceil_b:
            violations.append(f"{cls}: {used:,} B measured vs {eff[key]} KiB "
                              f"({ceil_b:,} B) ceiling -- OVER by {used - ceil_b:,} B")
    total_ceil_kb = effective_total_kb(meta)
    total_ceil_b = total_ceil_kb * 1024
    total_used = sum(measured.values())
    if total_used > total_ceil_b:
        violations.append(f"TOTAL: {total_used:,} B vs {total_ceil_kb} KiB "
                          f"({total_ceil_b:,} B) ceiling -- OVER by "
                          f"{total_used - total_ceil_b:,} B")
    if not quiet:
        detail = ", ".join(f"{cls} {used / 1024:.1f}/{ceil_b // 1024} KiB"
                           for cls, used, ceil_b in rows)
        print(f"build_app: asset budget ({len(counted)} marker(s), apps/{app_id}/): "
              f"{detail} | total {total_used / 1024:.1f}/{total_ceil_kb} KiB")
        # per-asset surfacing: the licence class travels with every counted asset
        for m in counted:
            lic = m["license"] if m["license"] else "(undeclared)"
            print(f"build_app:   {m['class']:<8} {m['name']:<20} "
                  f"{m['bytes']:>9,} B  licence={lic:<26} [{m['file']}]")
        undecl = [m for m in counted if not m["license"]]
        if undecl:
            print(f"build_app: ADVISORY: {len(undecl)} marker(s) carry no licence= "
                  "declaration (pre-amendment or hand-authored) -- re-run them "
                  "through tools/img2subcore.py to stamp an accepted class "
                  "(" + ", ".join(ASSET_LICENSE_CLASSES) + ")")
    if violations:
        fail(f"asset-budget gate FAILED for apps/{app_id} "
             f"(ceilings: {' / '.join(f'{k} {v}' for k, v in eff.items())} KiB):\n"
             f"  " + "\n  ".join(violations) + "\n"
             "Fix: shrink the assets (img2subcore.py --rle helps run-heavy art), "
             "or declare a higher ceiling per class in app.json "
             '"asset_budget" (owner-ratified q5 defaults: fonts 24 / icons 8 / '
             "splash 16 / backdrop 32, total 64 KiB).", 6)
    return measured


def expected_identity(meta, release):
    """SubCore's rule: dev = board_prefix + '0'; release X.Y[.Z][-s] = prefix + minor."""
    if release is None:
        return meta["product"]
    m = RELEASE_RE.match(release)
    if not m:
        die(f"--release {release!r}: use X.Y, X.Y.Z or X.Y-suffix, one digit each "
            f"(the FM-1 identity has room for one minor digit)")
    return meta["board_prefix"] + m.group(2)


def decode_identity(raw):
    """Decode the package identity from the bytes (fm1_install.product_of scheme)."""
    if len(raw) < 20 * 0x30:
        return None
    out = []
    for i in range(20):
        m = raw[i * 0x30 + 0x2F]
        if m != 0x7D:
            out.append(chr((m - i - 1) & 0xFF))
    return "".join(out)


def patch_once(text, old, new, what, path):
    n = text.count(old)
    if n != 1:
        fail(f"{path}: anchor for {what} matched {n} times (expected exactly 1). "
             f"SubCore moved or duplicated the constant -- update the anchor in tools/build_app.py. "
             f"Anchor: {old!r}", 3)
    return text.replace(old, new)


def detect_anchor_generation(file_texts):
    """Return the index into ANCHOR_GENERATIONS of the ONE generation whose
    literals ALL occur exactly once in {relative path: text}.

    Fail closed (exit 3) when no generation fits -- unknown, moved, duplicated
    or half-merged literals -- or when the table is ambiguous (several fit,
    which can only happen if two generations share every literal)."""
    fits = []
    reports = []
    for gi, gen in enumerate(ANCHOR_GENERATIONS):
        bad = []
        for rel, anchors in gen["files"].items():
            body = file_texts.get(rel, "")
            for what, literal in anchors.items():
                n = body.count(literal)
                if n != 1:
                    bad.append(f"{rel}: {what} {literal!r} x{n} (expected 1)")
        if bad:
            reports.append((gi, gen["label"], bad))
        else:
            fits.append(gi)
    if len(fits) == 1:
        return fits[0]
    if not fits:
        lines = [f"  gen #{gi} [{label}] " + "; ".join(bad[:4])
                 + ("; ..." if len(bad) > 4 else "")
                 for gi, label, bad in reports]
        fail("the checked-out SubCore tree fits NO known anchor generation "
             "(every literal of exactly one generation must occur exactly "
             "once).\n" + "\n".join(lines) +
             "\nSubCore moved, renamed, duplicated or half-repointed the "
             "identity constants outside a coordinated window -- update "
             "ANCHOR_GENERATIONS in tools/build_app.py in the same window "
             "(docs/BUILDING.md, Anchor generations).", 3)
    fail(f"the SubCore tree fits MULTIPLE anchor generations {fits} -- the "
         "ANCHOR_GENERATIONS table is ambiguous (generations must differ in "
         "at least one literal each); fix the table in tools/build_app.py.", 3)


def patch_identities(file_texts, meta, display):
    """Rewrite the seven identity anchors in the COPIED SubCore texts with
    this app's app.json values.

    Generation-aware: detect_anchor_generation() picks the ONE known
    generation the tree fits, then each of that generation's literals is
    patched exactly-once through patch_once(). The substituted VALUES always
    come from meta -- the generation only decides WHICH literals to find, so
    apps pinned to older SubCore tags build exactly as before.

    file_texts: {relative path: text}; display: {relative path: path shown in
    failure messages}. Returns (patched {relative path: text}, label)."""
    gi = detect_anchor_generation(file_texts)
    gen = ANCHOR_GENERATIONS[gi]
    c1 = int(str(meta["screen_colour"]), 0)
    c2 = int(str(meta["screen_colour2"]), 0)
    magic = int(str(meta["store_magic"]), 0)
    repl = {
        "BOARD_PREFIX(fm1)": f'"fm1": "{meta["board_prefix"]}"',
        "DATA_FAMILY":       f'DATA_FAMILY = "{meta["data_family"]}"',
        "SCREEN_NAME":       f'SCREEN_NAME = "{meta["screen_name"]}"',
        "SCREEN_COLOUR":     f"SCREEN_COLOUR = 0x{c1:04X}",
        "SCREEN_COLOUR2":    f"SCREEN_COLOUR2 = 0x{c2:04X}",
        "PRODUCT(dev)":      f'PRODUCT = "{meta["product"]}"',
        "STORE_MAGIC":       f"#define STORE_MAGIC 0x{magic & 0xFFFFFFFF:08X}u",
    }
    out = {}
    for rel, anchors in gen["files"].items():
        text = file_texts[rel]
        for what, literal in anchors.items():
            text = patch_once(text, literal, repl[what], what, display[rel])
        out[rel] = text
    return out, gen["label"]


def make_workspace(app_id, meta):
    ws = WS / app_id
    if ws.exists():
        shutil.rmtree(ws)
    ws.parent.mkdir(parents=True, exist_ok=True)
    if not (SUBCORE / "firmware" / "src" / "platform.c").is_file():
        die("firmware/subcore is not initialized -- run:\n"
            "    git submodule update --init --recursive\n"
            "(or clone with --recurse-submodules; SPEC §4)", 2)
    src = ROOT / "apps" / app_id / "src" / "app.c"
    if not src.is_file():
        die(f"apps/{app_id}/src/app.c is missing -- an app is one C file supplying "
            f"app_audio() + app_main() over SubCore's platform.c (SubCore docs/API.md)")
    shutil.copytree(SUBCORE, ws, ignore=shutil.ignore_patterns(
        ".git", "build", "__pycache__", "*.pyc", ".venv", "node_modules"))
    # the overlay: the app engine replaces the reference engine in its slot
    shutil.copyfile(src, ws / "firmware" / "src" / "dinghy.c")
    # identity constants in the COPIED build.py (never the submodule in place);
    # generation-aware: the copied tree must fit exactly one ANCHOR_GENERATIONS
    # entry -- older pinned tags keep their literals, newer ones the repointed
    # defaults (see the table's comment and docs/BUILDING.md)
    bp = ws / "tools" / "build.py"
    sh = ws / "firmware" / "src" / "store.h"
    rels = ("tools/build.py", "firmware/src/store.h")
    texts, gen_label = patch_identities(
        {rel: (ws / rel).read_text(encoding="utf-8") for rel in rels},
        meta, {rel: str(ws / rel) for rel in rels})
    bp.write_text(texts["tools/build.py"], encoding="utf-8")
    # per-app store magic so settings never cross-read between apps (HANDOFF §4)
    sh.write_text(texts["firmware/src/store.h"], encoding="utf-8")
    print(f"build_app: anchor generation: {gen_label}")
    return ws


def run_build(ws, release):
    cmd = ["sh", "build.sh"] + (["--release", release] if release else [])
    env = dict(os.environ)
    env.setdefault("JIELI_TOOLCHAIN", str(Path.home() / ".jieli" / "toolchain"))
    env.setdefault("AC79_SDK", str(Path.home() / "fw-AC79_AIoT_SDK"))
    print(f"build_app: running in workspace: {' '.join(cmd)}")
    r = subprocess.run(cmd, cwd=ws, env=env, stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, text=True)
    sys.stdout.write(r.stdout)
    if r.returncode != 0:
        fail(f"SubCore build.sh exited {r.returncode} (see output above)", 3)
    m = re.search(r"identity (\S+)", r.stdout)
    return m.group(1) if m else None


def collect_artifacts(app_id, meta, release):
    ws_build = WS / app_id / "build"
    stem = meta["package_stem"]
    name = f"{stem}-{release}.fwsc" if release else f"{stem}.fwsc"
    produced = ws_build / (f"dinghy-{release}.fwsc" if release else "dinghy.fwsc")
    if not produced.is_file():
        # SubCore names packages dinghy*.fwsc; the overlay renames at the end
        cands = sorted(ws_build.glob("dinghy*.fwsc"))
        if not cands:
            fail(f"no package produced in {ws_build}", 3)
        produced = cands[-1]
    out = BUILD / name
    BUILD.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(produced, out)
    bin_src = ws_build / "dinghy.bin"
    if bin_src.is_file():
        shutil.copyfile(bin_src, BUILD / f"{stem}.bin")
    raw = out.read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    sidecar = Path(str(out) + ".sha256")
    sidecar.write_text(f"{sha}  {out.name}\n", encoding="utf-8")
    return out, sha, raw


def verify_package(out, sha, raw, meta, release):
    ident = decode_identity(raw)
    if ident is None:
        fail(f"{out.name}: too short to carry identity blocks ({len(raw)} B)")
    want = expected_identity(meta, release)
    if ident != want:
        fail(f"{out.name}: package bytes carry identity {ident!r}, expected {want!r} "
             f"(board_prefix {meta['board_prefix']!r}) -- refusing to certify a mismatch")
    if LOADER_MARK not in raw:
        fail(f"{out.name}: no {LOADER_MARK.decode()} mark -- the vendored desktop "
             f"installer (tools/fm1_install.py) will refuse this package")
    print(f"build_app: verified identity {ident!r} decoded from the package bytes; "
          f"loader mark present; sha256 {sha}; {len(raw)} B")
    return ident


def host_tests(app_id, meta, release):
    ws = WS / app_id
    script_dirs = ROOT / "apps" / app_id / "scripts"
    script = None
    if script_dirs.is_dir():
        txts = sorted(script_dirs.glob("*.txt"))
        if txts:
            script = str(txts[0])
    env = dict(os.environ)
    env["APP_VER"] = release or meta.get("version", "dev")
    cmd = ["sh", "tests/run_host.sh"] + ([script] if script else [])
    print(f"build_app: host render: {' '.join(cmd)}" + (" (no script)" if not script else ""))
    r = subprocess.run(cmd, cwd=ws, env=env, stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, text=True)
    sys.stdout.write(r.stdout)
    if r.returncode != 0:
        fail("tests/run_host.sh failed (see output above)", 3)
    host_dir = BUILD / "host" / app_id
    if host_dir.exists():
        shutil.rmtree(host_dir)
    host_dir.mkdir(parents=True)
    stem = meta["package_stem"]
    got_wav = got_png = 0
    for p in sorted((ws / "build" / "host").glob("*")):
        if p.suffix == ".wav":
            shutil.copyfile(p, host_dir / f"{stem}.wav")
            got_wav += 1
        elif p.suffix == ".png":
            ms = re.sub(r"\D", "", p.stem.split("-")[-1]) or "0"
            shutil.copyfile(p, host_dir / f"{stem}-screen-{ms}.png")
            got_png += 1
    if not got_wav or not got_png:
        fail(f"host render produced {got_wav} WAV / {got_png} PNG (need >=1 each) in "
             f"{ws / 'build' / 'host'}", 3)
    print(f"build_app: host tests OK -> {host_dir}/ ({got_wav} wav, {got_png} screen png)")
    return host_dir


def release_screenshot_url(app_id, release, png_name):
    """Absolute release-asset URL for a host-test screen render -- but ONLY
    when every element is provably exact (AC-18: never invent a URL that may
    not exist). Requirements, all fail-closed:

      * this is a --release build (a version tag <appid>-v<X.Y> is the only
        thing app-release.yml publishes releases from),
      * the build runs inside GitHub Actions on a tag ref (GITHUB_REF starts
        with refs/tags/), and
      * the ambient tag equals <appid>-v<release> exactly.

    The URL itself uses the same canonical repo/host constants as the
    install/site/source fields above (immune to any cross-repo reusable-
    workflow context ambiguity; a fork gets the identical treatment as
    those fields). Asset naming is exact because app-release.yml copies the
    host renders FLAT into the release (build/host/<id>/*.png ->
    release-assets/), beside firmware.json itself. No workflow or pin changes:
    ambient env is only READ as a context gate -- the fm1-build@v1 pin and its
    build:/test: channel stay byte-untouched (M4 invariant). Fixes Talos
    final-audit cosmetic C1-residual: the old "./host/<id>/..." path was
    build-relative and meaningless once firmware.json ships as a release asset.
    Any doubt -> None, and the caller omits the field with a printed note."""
    if not release:
        return None
    if os.environ.get("GITHUB_ACTIONS") != "true":
        return None
    ref = os.environ.get("GITHUB_REF", "")
    if not ref.startswith("refs/tags/"):
        return None
    tag = os.environ.get("GITHUB_REF_NAME") or ref[len("refs/tags/"):]
    if tag != f"{app_id}-v{release}":
        return None
    return (f"https://github.com/subsubl/SubFM-1"
            f"/releases/download/{tag}/{png_name}")


def emit_firmware_json(app_id, meta, ident, out, sha, host_dir, release=None):
    fw = {
        "schema": 1,
        "id": app_id,
        "name": meta["name"],
        "author": meta["author"],
        "license": meta["license"],
        "tagline": meta.get("tagline") or meta["description"].split(". ")[0][:100],
        "description": meta["description"],
        "tags": meta["tags"],
        "install": f"https://subsubl.github.io/SubFM-1/flasher/?fw={app_id}",
        "site": meta.get("homepage", "https://subsubl.github.io/SubFM-1/"),
        "source": meta.get("source", f"https://github.com/subsubl/SubFM-1/tree/main/apps/{app_id}"),
        "hardware": {"models": ["FM-1"], "features": meta.get("features", [])},
        "credits": meta.get("credits", ""),
        "version": meta["version"],
        "identity": ident,
        "sha256": sha,
        "size_bytes": out.stat().st_size,
        "min_subcore": meta["min_subcore"],
        "channel": meta["channel"],
    }
    if meta.get("screenshot"):
        fw["screenshot"] = meta["screenshot"]
    elif host_dir:
        # Cosmetic C1-residual fix (Talos final audit 2026-12-23): emit an
        # absolute, resolvable release-asset URL when (and only when) this is
        # the tag-release build context; otherwise OMIT the field rather than
        # ship the old build-relative "./host/<id>/..." path, which resolves
        # nowhere once firmware.json is served as a release asset (AC-18:
        # no plausible-but-unverifiable data). The release carries the screens
        # flat beside this manifest, so the URL above is exact.
        pngs = sorted(host_dir.glob(f"{app_id}-screen-*.png"))
        if pngs:
            url = release_screenshot_url(app_id, release, pngs[0].name)
            if url:
                fw["screenshot"] = url
            else:
                print(f"build_app: note: not an exact tag-release context; screenshot "
                      f"field omitted from firmware.json (local renders stay in {host_dir}/)")
    d = BUILD / app_id
    d.mkdir(parents=True, exist_ok=True)
    p = d / "firmware.json"
    p.write_text(json.dumps(fw, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"build_app: firmware manifest -> {p} (fm1-base schema subset, interop with h1/AMB-1)")
    return p


def sdk_pins():
    """Parse SDK_SHA256 from the submodule's own tools/build.py (single source of truth)."""
    t = (SUBCORE / "tools" / "build.py").read_text(encoding="utf-8")
    m = re.search(r"SDK_SHA256\s*=\s*\{(.*?)\}", t, re.S)
    if not m:
        return None
    return dict(re.findall(r'"([^"]+)"\s*:\s*"([0-9a-f]{64})"', m.group(1)))


def check_mode(app_id, meta):
    ok = True

    def row(name, good, detail=""):
        nonlocal ok
        ok = ok and good
        print(f"  [{'PASS' if good else 'FAIL'}] {name}{(' -- ' + detail) if detail else ''}")

    print("build_app: prerequisite check (no build performed)")
    try:
        import PIL  # noqa: F401
        row("Pillow importable", True, PIL.__version__)
    except ImportError:
        row("Pillow importable", False, "pip3 install Pillow")
    tc = Path(os.environ.get("JIELI_TOOLCHAIN", Path.home() / ".jieli" / "toolchain"))
    clang = tc / "pi32v2" / "bin" / "clang"
    row("JieLi toolchain clang present", clang.is_file() and os.access(clang, os.X_OK), str(tc))
    if clang.is_file():
        try:
            v = subprocess.run([str(clang), "--version"], capture_output=True, text=True, timeout=30)
            row("toolchain responds", v.returncode == 0, (v.stdout or v.stderr).splitlines()[0][:80])
        except Exception as e:  # noqa: BLE001
            row("toolchain responds", False, str(e))
    tc_real = Path(os.path.realpath(tc))
    row(f"toolchain dir is {TOOLCHAIN_DIR_NAME}", TOOLCHAIN_DIR_NAME in str(tc_real), str(tc_real))
    tb = os.environ.get("JIELI_TC_TARBALL")
    if tb and Path(tb).is_file():
        h = hashlib.sha256(Path(tb).read_bytes()).hexdigest()
        row("toolchain tarball sha256 == recorded pin", h == TOOLCHAIN_SHA256, h)
    else:
        row("toolchain tarball sha256 == recorded pin", True,
            f"skipped (set JIELI_TC_TARBALL to check; recorded pin {TOOLCHAIN_SHA256[:16]}...)")
    sdk = Path(os.environ.get("AC79_SDK", Path.home() / "fw-AC79_AIoT_SDK"))
    pins = sdk_pins()
    if pins is None:
        row("SDK_SHA256 pins parsed from SubCore build.py", False, str(SUBCORE / "tools" / "build.py"))
    else:
        row("SDK_SHA256 pins parsed from SubCore build.py", True, f"{len(pins)} files")
        for rel, want in sorted(pins.items()):
            f = sdk / "cpu" / "wl82" / "tools" / rel   # SubCore fm1pkg_make.sdk_file() resolution
            if not f.is_file():
                row(f"SDK file {rel}", False, f"missing ({sdk})")
                continue
            got = hashlib.sha256(f.read_bytes()).hexdigest()
            row(f"SDK file {rel} sha256", got == want, f"{got[:16]}... vs pin {want[:16]}...")
    row("submodule initialized", (SUBCORE / "firmware" / "src" / "platform.c").is_file(),
        "" if (SUBCORE / "firmware" / "src" / "platform.c").is_file()
        else "git submodule update --init --recursive")
    row("app.json complete + identities consistent", True,
        f"product {meta['product']}, stem {meta['package_stem']}, family {meta['data_family']}")
    # asset-budget + licence-ledger pre-check: the marker scan is
    # build-independent, so --check surfaces over-ceiling art, malformed
    # markers, and unacceptable declared licence classes before compile time
    try:
        gate_asset_budget(app_id, meta, quiet=True)
        row("asset budget within ceilings", True,
            f"{effective_total_kb(meta)} KiB total ceiling binding")
    except SystemExit as e:
        if e.code in (6, 7):
            row("asset budget within ceilings", False, "see build_app output above")
        else:
            raise
    if not ok:
        sys.exit(5)
    print("build_app: all prerequisites OK")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("app_id", help="app directory under apps/ (e.g. twoop)")
    ap.add_argument("--release", metavar="X.Y[.Z][-suf]",
                    help="release build: identity becomes board_prefix + minor digit, "
                         "package becomes build/<stem>-<version>.fwsc")
    ap.add_argument("--host-tests", action="store_true",
                    help="after building, render the engine natively (WAV + screen PNGs)")
    ap.add_argument("--check", action="store_true", help="validate prerequisites only, do not build")
    ap.add_argument("--no-firmware-json", action="store_true",
                    help="skip emitting build/<id>/firmware.json (fm1-base interop manifest)")
    ap.add_argument("--keep-ws", action="store_true", help="keep the workspace for inspection")
    a = ap.parse_args()

    app_dir, meta = load_app(a.app_id)
    if a.check:
        check_mode(a.app_id, meta)
        return
    ident_want = expected_identity(meta, a.release)
    ws = make_workspace(a.app_id, meta)
    logged = run_build(ws, a.release)
    out, sha, raw = collect_artifacts(a.app_id, meta, a.release)
    ident = verify_package(out, sha, raw, meta, a.release)
    if logged is not None and logged != ident:
        fail(f"build log claims identity {logged!r} but the package bytes carry {ident!r}")
    # post-build asset-budget gate (WP-B q5): measures the app's own emitted
    # asset tables from SUBCORE-ASSET provenance markers; exit 6 over ceiling
    gate_asset_budget(a.app_id, meta)
    host_dir = host_tests(a.app_id, meta, a.release) if a.host_tests else None
    if not a.no_firmware_json:
        emit_firmware_json(a.app_id, meta, ident, out, sha, host_dir, a.release)
    if not a.keep_ws:
        shutil.rmtree(ws, ignore_errors=True)
    kb = out.stat().st_size / 1024
    print(f"build_app: DONE  {out}  ({len(raw)} B / {kb:.1f} KiB)  identity {ident}"
          f"  sha256 {sha}")
    print(f"build_app:       {Path(str(out) + '.sha256')}")


if __name__ == "__main__":
    main()