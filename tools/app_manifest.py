#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 SubFM-1 contributors (Prometheus lab)
"""app_manifest.py -- normalizer/validator/emitter for apps/<id>/app.json (M2 slice).

Borrows the STRUCTURE of fm1-base's declarative config (charlesvestal/fm1-base
`template/fm1.toml`, parsed by `tools/build.py:parse_conf` -- "the little TOML a
firmware needs" -- whose keys drive the build AND generate the hub-facing
`firmware.json`, docs/FIRMWARE-JSON.md; consumed in the wild by h1, AMB-1 and
the fm1-base examples, dossier: research/deep/{h1,amb}_fm1.toml, ecosystem-recon
section 4.2). Our carrier config stays `apps/<id>/app.json` (JSON, richer
catalog superset per docs/CATALOG.md); this tool adds NO second config file.

Scope discipline (BEST-BASE-MEMO M2 item 2, "borrowed convention, our
implementation"): a STUDIED SLICE, not a framework. Three subcommands:

    python3 tools/app_manifest.py validate   <app_id>   # app.json completeness
                                                         # + optional-field audit
    python3 tools/app_manifest.py normalize  <app_id> [--out F] [--check]
                                                         # canonical deterministic
                                                         # serialization (diffable)
    python3 tools/app_manifest.py emit-manifest <app_id> [--out F]
                                                         # firmware.json-COMPATIBLE
                                                         # interop subset (schema 1,
                                                         # fm1-base docs/
                                                         # FIRMWARE-JSON.md), written
                                                         # to build/<id>/
                                                         # firmware.interop.json --
                                                         # deliberately NOT
                                                         # firmware.json, which
                                                         # build_app.py owns with
                                                         # its absolute-URL contract

OPTIONAL app.json fields introduced here (additive-only rule holds: absent =>
default behaviour, existing consumers never see them; malformed => loud refusal,
never silent):

  boards        (existing) validated against the LIVE enum in
                docs/catalog.schema.json (SSOT, no drifted copy): fm1,
                smk37-pro, smk37-elite, mke-p37.
  features      (existing) open vocabulary (hub-facing descriptors such as
                "host-render-tested"); fm1-base's CLOSED feature enum is
                deliberately NOT adopted -- it would refuse existing apps.
                Convention enforced: lowercase kebab-case tokens.
  screenshots   (NEW, optional) repo-relative PNG paths for hub/gallery cards,
                rules mirrored from fm1-base docs/FIRMWARE-JSON.md (no "..",
                no leading "/", letters/digits/./_/- segments, must end .png,
                file must exist). Feeds the candidate site-gallery ingestion
                documented in docs/PREVIEW-LOOP.md; catalog surfacing is a
                flagged make_catalog.py emitter-alignment item, NOT wired here.
  assets        (NEW, optional) declarative asset ledger -- the single source
                of truth for what the app ships: [{"name": ..., "class": ...,
                "bytes": ..., "license_class": ...}, ...]. Opt-in strictness:
                when `assets` is ABSENT nothing is checked (legacy apps keep
                the marker-scan advisory path); when PRESENT, every entry must
                match a real SUBCORE-ASSET marker scanned from the tree via
                build_app.scan_asset_markers (one implementation, zero drift),
                and every scanned marker must be declared. Declared-but-not-
                measured or measured-but-undeclared => refusal, exit 3.
                License vocabulary comes from build_app.ASSET_LICENSE_CLASSES
                (the CC0/ORIGINAL/OFL/MIT-BSD-Apache-with-text ledger from the
                WP-B amendment).

Exit codes (distinct family, house culture -- loud and never confused):
  0 success; 2 validation/input error (schema, paths, enum, description);
  3 asset-ledger mismatch (declared vs measured markers); 4 emit-manifest
  contract violation (interop schema constraints).

Stdlib only (no Pillow needed here). Unit-proven: tests/test_app_manifest.py
with obviously-fake fixtures under tests/fixtures/app_manifest/.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import build_app  # noqa: E402  (shared gate implementations: scan + ledger)

TOOL_VERSION = "1.0"

EXIT_OK = 0
EXIT_VALIDATION = 2
EXIT_LEDGER = 3
EXIT_EMIT = 4

# Board id -> display model name (fm1-base firmware.json hardware.models uses
# display names, e.g. "FM-1"; our app.json boards use catalog ids).
BOARD_MODELS = {"fm1": "FM-1", "smk37-pro": "SMK-37 Pro",
                "smk37-elite": "SMK-37 Elite", "mke-p37": "MKE-P37"}

SCREENSHOT_RE = re.compile(r"^[A-Za-z0-9._-]+(/[A-Za-z0-9._-]+)*\.png$")
FEATURE_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")
DESCRIPTION_MAX = 600  # fm1-base docs/firmware.schema.json maxLength


def die(msg: str, code: int = EXIT_VALIDATION) -> None:
    print(f"app_manifest: ERROR: {msg}", file=sys.stderr)
    sys.exit(code)


def warn(msg: str) -> None:
    print(f"app_manifest: ADVISORY: {msg}", file=sys.stderr)


def load_meta(app_id: str) -> dict:
    """Read apps/<id>/app.json. Required-field completeness is delegated to
    build_app.load_app (single source of truth for the identity contract);
    here we only need the raw mapping for optional-field auditing."""
    path = ROOT / "apps" / app_id / "app.json"
    if not path.is_file():
        die(f"no apps/{app_id}/app.json")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        die(f"apps/{app_id}/app.json invalid JSON: {e}")


def board_enum() -> list:
    """The board vocabulary, read LIVE from docs/catalog.schema.json (SSOT)."""
    schema_path = ROOT / "docs" / "catalog.schema.json"
    try:
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
        enum = schema["properties"]["firmwares"]["items"]["properties"]["boards"]["items"]["enum"]
    except (OSError, json.JSONDecodeError, KeyError) as e:
        die(f"cannot read the board enum SSOT from {schema_path}: {e}")
    if not isinstance(enum, list) or not enum:
        die(f"{schema_path}: boards enum missing or empty")
    return enum


def validate_optional_fields(app_id: str, meta: dict) -> dict:
    """Audit the OPTIONAL fields (additive layer). Returns
    {"problems": [...shape/schema issues...], "ledger": [...cross-check
    mismatches between the declared assets ledger and the measured tree...]};
    empty lists == clean. Ledger mismatches get their own exit family (3)."""
    problems = []
    ledger = []
    app_dir = ROOT / "apps" / app_id

    # --- boards (existing field; validate against the live catalog enum) ---
    boards = meta.get("boards")
    if boards is not None:
        enum = board_enum()
        if not isinstance(boards, list) or not boards:
            problems.append(f"boards must be a non-empty list, got {boards!r}")
        else:
            for b in boards:
                if b not in enum:
                    problems.append(f"boards: {b!r} is not a known board "
                                    f"(catalog.schema.json enum: {enum})")

    # --- features (open vocabulary; kebab-case convention) ------------------
    features = meta.get("features")
    if features is not None:
        if not isinstance(features, list):
            problems.append(f"features must be a list, got {features!r}")
        else:
            for f in features:
                if not isinstance(f, str) or not FEATURE_RE.match(f):
                    problems.append(f"features: {f!r} violates the lowercase "
                                    "kebab-case convention (e.g. 'host-render-tested')")

    # --- description hygiene (fm1-base schema constraints, early-checked) ----
    desc = meta.get("description")
    if isinstance(desc, str):
        if len(desc) > DESCRIPTION_MAX:
            problems.append(f"description is {len(desc)} chars; the interop "
                            f"contract caps it at {DESCRIPTION_MAX}")
        if "\n" in desc:
            problems.append("description must be a single line (interop contract)")

    # --- screenshots (NEW optional; rules mirrored from FIRMWARE-JSON.md) ----
    shots = meta.get("screenshots")
    if shots is not None:
        if not isinstance(shots, list):
            problems.append(f"screenshots must be a list, got {shots!r}")
        else:
            for s in shots:
                if not isinstance(s, str):
                    problems.append(f"screenshots: {s!r} is not a string path")
                    continue
                if s.startswith("/") or ".." in s.split("/"):
                    problems.append(f"screenshots: {s!r} must be repo-relative "
                                    "with no '..' and no leading '/'")
                elif not SCREENSHOT_RE.match(s):
                    problems.append(f"screenshots: {s!r} must be a .png path "
                                    "of letters/digits/./_/- segments")
                elif not (app_dir / s).is_file():
                    problems.append(f"screenshots: {s!r} does not exist under "
                                    f"apps/{app_id}/")

    # --- assets ledger (NEW optional; opt-in strictness, cross-checked) ------
    assets = meta.get("assets")
    if assets is not None:
        if not isinstance(assets, list):
            problems.append(f"assets must be a list, got {assets!r}")
        else:
            shape, cross = _audit_asset_ledger(app_dir, assets)
            problems.extend(shape)
            ledger.extend(cross)

    return {"problems": problems, "ledger": ledger}


def _audit_asset_ledger(app_dir: Path, assets: list) -> tuple:
    """Returns (shape_problems, ledger_problems): shape = malformed declarations
    (exit-2 family); ledger = disagreements with the MEASURED tree, scanned by
    the SAME build_app.scan_asset_markers the budget gate uses (one
    implementation, zero drift -- exit-3 family)."""
    shape, ledger = [], []
    license_vocab = set(build_app.ASSET_LICENSE_CLASSES)
    class_vocab = set(build_app.ASSET_CLASSES)
    declared = {}
    for i, a in enumerate(assets):
        if not isinstance(a, dict):
            shape.append(f"assets[{i}] must be an object, got {a!r}")
            continue
        missing = [k for k in ("name", "class", "bytes", "license_class") if k not in a]
        if missing:
            shape.append(f"assets[{i}] missing key(s) {missing} "
                         "(required: name, class, bytes, license_class)")
            continue
        if a["class"] not in class_vocab:
            shape.append(f"assets[{i}]: class {a['class']!r} not in {sorted(class_vocab)}")
        if a["license_class"] not in license_vocab:
            shape.append(f"assets[{i}]: license_class {a['license_class']!r} not in "
                         f"the attribution ledger {sorted(license_vocab)}")
        if not isinstance(a["bytes"], int) or isinstance(a["bytes"], bool) or a["bytes"] < 0:
            shape.append(f"assets[{i}]: bytes must be a non-negative integer, "
                         f"got {a['bytes']!r}")
        key = (a.get("class"), a.get("name"))
        if key in declared:
            shape.append(f"assets[{i}]: duplicate (class,name) {key}")
        declared[key] = a

    try:
        markers, marker_problems = build_app.scan_asset_markers(app_dir)
    except Exception as e:  # pragma: no cover -- exotic FS failure
        shape.append(f"asset scan failed: {e}")
        markers = []
    for p in marker_problems:
        shape.append(f"malformed marker in tree: {p}")
    measured = {(m["class"], m["name"]): m for m in markers}

    for key, a in declared.items():
        m = measured.get(key)
        if m is None:
            ledger.append(f"assets declares {key[1]!r} (class {key[0]!r}) but no "
                          "SUBCORE-ASSET marker for it exists in the tree -- "
                          "declare what you ship, or ship what you declare")
        elif isinstance(a["bytes"], int) and not isinstance(a["bytes"], bool) \
                and m["bytes"] != a["bytes"]:
            ledger.append(f"assets[{a['name']!r}]: declared {a['bytes']} B but the "
                          f"marker measures {m['bytes']} B ({m['file']})")
        elif m["license"] != a["license_class"]:
            ledger.append(f"assets[{a['name']!r}]: declared license_class "
                          f"{a['license_class']!r} but the marker carries "
                          f"{m['license']!r} ({m['file']})")
    for key, m in measured.items():
        if key not in declared:
            ledger.append(f"tree ships SUBCORE-ASSET {m['name']!r} (class "
                          f"{m['class']!r}, {m['file']}) that app.json assets "
                          "does not declare -- the ledger is the single source "
                          "of truth once you opt in")
    return shape, ledger


# Canonical key order for normalize: required identity first (as documented in
# docs/ADDING-AN-APP.md), then metadata, then optional extensions, provenance
# last. Anything unknown keeps alphabetical position after the knowns so a typo
# in a NEW field is visible in diffs instead of vanishing.
CANONICAL_ORDER = (
    ["id", "name", "version", "author", "license", "description", "tagline",
     "tags", "min_subcore", "channel", "product", "board_prefix", "data_family",
     "screen_name", "screen_colour", "screen_colour2", "store_magic",
     "package_stem", "boards", "source", "homepage", "credits", "features",
     "asset_budget", "screenshots", "assets"]
)


def canonical_meta(meta: dict) -> dict:
    ordered = {}
    for k in CANONICAL_ORDER:
        if k in meta:
            ordered[k] = meta[k]
    for k in sorted(set(meta) - set(CANONICAL_ORDER)):
        ordered[k] = meta[k]
    return ordered


def cmd_validate(app_id: str) -> int:
    # base identity contract via the builder's own loader (single source of
    # truth; build_app.ROOT is file-relative so it is already correct here).
    # It exits 2 on missing/placeholder/broken identity fields.
    _, meta = build_app.load_app(app_id)
    audit = validate_optional_fields(app_id, meta)
    for p in audit["problems"]:
        print(f"app_manifest: PROBLEM apps/{app_id}/app.json: {p}", file=sys.stderr)
    if audit["problems"]:
        die(f"apps/{app_id}/app.json has {len(audit['problems'])} validation "
            "problem(s) (fix above; refusal is loud BY DESIGN -- additive rule: "
            "absent optional fields never fail, malformed ones always do)",
            EXIT_VALIDATION)
    for l in audit["ledger"]:
        print(f"app_manifest: LEDGER MISMATCH apps/{app_id}: {l}", file=sys.stderr)
    if audit["ledger"]:
        die(f"apps/{app_id}/app.json assets ledger disagrees with the measured "
            f"tree ({len(audit['ledger'])} mismatch(es)); declared bytes/license "
            "must equal what the SUBCORE-ASSET markers actually carry",
            EXIT_LEDGER)
    decl = ("assets ledger: declared+verified against tree" if meta.get("assets")
            else "assets ledger: not declared (advisory marker path)")
    print(f"app_manifest: apps/{app_id}/app.json VALID "
          f"(boards={meta.get('boards', ['<unset>'])}, features="
          f"{len(meta.get('features') or [])}, screenshots="
          f"{len(meta.get('screenshots') or [])}, {decl})")
    return EXIT_OK


def cmd_normalize(app_id: str, out: str | None = None, check: bool = False) -> int:
    meta = load_meta(app_id)
    text = json.dumps(canonical_meta(meta), indent=2, ensure_ascii=False) + "\n"
    path = ROOT / "apps" / app_id / "app.json"
    if check:
        current = path.read_text(encoding="utf-8")
        if current != text:
            die(f"apps/{app_id}/app.json is not in canonical form; run "
                "'python3 tools/app_manifest.py normalize {app_id}' and commit "
                "the result (deterministic serialization keeps diffs honest)",
                EXIT_VALIDATION)
        print(f"app_manifest: apps/{app_id}/app.json canonical ✓")
        return EXIT_OK
    if out:
        dest = Path(out)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(text, encoding="utf-8")
        print(f"app_manifest: wrote {dest} ({len(text.encode('utf-8')):,} B)")
    else:
        sys.stdout.write(text)
    return EXIT_OK


def emit_manifest(app_id: str, meta: dict) -> dict:
    """Build the firmware.json-COMPATIBLE interop subset (fm1-base schema 1).
    Every constraint below is taken from fm1-base docs/firmware.schema.json +
    docs/FIRMWARE-JSON.md so hub/consumer tooling can read our exports."""
    def need(key):
        v = meta.get(key)
        if v in (None, "", []):
            die(f"emit-manifest: app.json lacks required interop field {key!r}",
                EXIT_EMIT)
        if not isinstance(v, (str, list)):
            die(f"emit-manifest: app.json field {key!r} must be a string or list, "
                f"got {type(v).__name__}", EXIT_EMIT)
        return v

    doc = {
        "schema": 1,
        "id": need("id"),
        "name": need("name"),
        "author": need("author"),
        "license": need("license"),
        "tagline": meta.get("tagline", ""),
        "description": need("description"),
        # tags pass through verbatim: OUR vocabulary is open (docs/
        # catalog.schema.json: "engine/type vocabulary (open)"); fm1-base's
        # CLOSED tag enum is deliberately NOT enforced here -- consumers that
        # need it filter on their side. Flagged in the PR body, not silently
        # rewritten (never fabricate metadata).
        "tags": list(need("tags")),
        "source": meta.get("source", ""),
        "site": meta.get("homepage", ""),
        "hardware": {
            "models": [BOARD_MODELS[b] for b in (meta.get("boards") or ["fm1"])
                       if b in BOARD_MODELS],
            "features": list(meta.get("features") or []),
        },
        "credits": meta.get("credits", ""),
    }
    if meta.get("screenshots"):
        doc["screenshot"] = meta["screenshots"][0]
    # interop contract checks (schema 1): description bounds, https URLs,
    # screenshot path rules, unique tags
    d = doc["description"]
    if not isinstance(d, str) or not d or len(d) > DESCRIPTION_MAX \
            or "\n" in d:
        die("emit-manifest: description must be 1..%d chars, single line"
            % DESCRIPTION_MAX, EXIT_EMIT)
    for url_key in ("source", "site"):
        u = doc[url_key]
        if not isinstance(u, str):
            die(f"emit-manifest: {url_key} must be a string URL, got "
                f"{type(u).__name__}", EXIT_EMIT)
        if u and not u.startswith("https://"):
            die(f"emit-manifest: {url_key} must be an https:// URL, got {u!r}",
                EXIT_EMIT)
    shot = doc.get("screenshot")
    if shot is not None and (not isinstance(shot, str)
                             or not SCREENSHOT_RE.match(shot)):
        die(f"emit-manifest: screenshot {shot!r} violates the repo-relative "
            ".png path rules", EXIT_EMIT)
    if len(set(doc["tags"])) != len(doc["tags"]):
        die("emit-manifest: tags must be unique", EXIT_EMIT)
    if not doc["hardware"]["models"]:
        die("emit-manifest: cannot derive hardware.models from boards "
            f"{meta.get('boards')!r}", EXIT_EMIT)
    return doc


def cmd_emit_manifest(app_id: str, out: str | None) -> int:
    meta = load_meta(app_id)
    doc = emit_manifest(app_id, meta)
    text = json.dumps(doc, indent=2, ensure_ascii=False) + "\n"
    dest = Path(out) if out else ROOT / "build" / app_id / "firmware.interop.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(text, encoding="utf-8")
    print(f"app_manifest: wrote {dest} ({len(text.encode('utf-8')):,} B, "
          f"schema {doc['schema']} interop subset; the attested build manifest "
          "build/<id>/firmware.json remains build_app.py's contract)")
    return EXIT_OK


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        description="Normalize/validate/emit apps/<id>/app.json manifests "
                    "(M2 declarative-config slice; see module docstring).")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p_val = sub.add_parser("validate", help="audit required + optional fields")
    p_val.add_argument("app_id")
    p_norm = sub.add_parser("normalize", help="canonical deterministic serialization")
    p_norm.add_argument("app_id")
    p_norm.add_argument("--out", help="write here instead of stdout")
    p_norm.add_argument("--check", action="store_true",
                        help="refuse (exit 2) if the file is not canonical")
    p_emit = sub.add_parser("emit-manifest",
                           help="firmware.json-compatible interop subset")
    p_emit.add_argument("app_id")
    p_emit.add_argument("--out", help="destination (default: build/<id>/firmware.interop.json)")
    a = ap.parse_args(argv)
    if a.cmd == "validate":
        return cmd_validate(a.app_id)
    if a.cmd == "normalize":
        return cmd_normalize(a.app_id, a.out, a.check)
    return cmd_emit_manifest(a.app_id, a.out)


if __name__ == "__main__":
    sys.exit(main())
