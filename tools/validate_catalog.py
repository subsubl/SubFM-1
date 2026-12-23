#!/usr/bin/env python3
"""Validate a SubFM-1 catalog.json against docs/catalog.schema.json (SPEC §6).

Used by CI (catalog.yml) and locally:

    python3 tools/validate_catalog.py                 # validates site/catalog.json
    python3 tools/validate_catalog.py path/to/other.json [...]
    python3 tools/validate_catalog.py --schema docs/catalog.schema.json site/catalog.json

Zero dependencies (Python stdlib only). The schema walker implements the subset of
JSON Schema draft 2020-12 that docs/catalog.schema.json actually uses:
type, const, enum, required, properties, items, pattern, minLength, maxLength,
minimum, maximum, minItems, maxItems, format (date-time, uri). Keywords outside
that subset are ignored rather than guessed at; if the schema grows one, extend
_walk below (and this docstring) in the same PR. One run reports EVERY problem
found, not just the first.

Beyond the schema, two SPEC-mandated semantic checks reject placeholder data:

  * an all-zeroes SHA-256 is refused ("NEVER commit a fabricated hash", SPEC §6);
  * duplicate firmware ids are refused (a catalog key must be unique).

`format: uri` is enforced as an absolute URI (scheme required); `artifact.url`
additionally must be http/https (SPEC §6: immutable artifact URLs, release or mirror).

Exit codes: 0 = valid; 1 = validation problems (or unreadable/malformed catalog);
2 = usage error (missing file, bad arguments).
"""

from __future__ import annotations

import argparse
import datetime as _dt
import json
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SCHEMA = REPO_ROOT / "docs" / "catalog.schema.json"
DEFAULT_CATALOG = REPO_ROOT / "site" / "catalog.json"

_URI_RE = re.compile(r"^[A-Za-z][A-Za-z0-9+.\-]*:")
_ZERO_HASH_RE = re.compile(r"^0{64}$")


class Problem:
    """A validation failure carrying its JSON path."""

    def __init__(self, path: str, message: str):
        self.path = path
        self.message = message


# ---------------------------------------------------------------- type helpers

_TYPE_TABLE = {
    "object": lambda v: isinstance(v, dict),
    "array": lambda v: isinstance(v, list),
    "string": lambda v: isinstance(v, str),
    # JSON Schema: booleans are NOT integers/numbers.
    "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
    "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
    "boolean": lambda v: isinstance(v, bool),
    "null": lambda v: v is None,
}


def _json_type(value) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "array"
    if isinstance(value, dict):
        return "object"
    return type(value).__name__


def _check_format(value: str, fmt: str, path: str, problems: list) -> None:
    if fmt == "date-time":
        try:
            _dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            problems.append(Problem(path, f"'{value}' is not an ISO-8601 date-time"))
    elif fmt == "uri":
        if not _URI_RE.match(value):
            problems.append(Problem(
                path, f"'{value}' is not an absolute URI (a scheme such as https:// is required)"))


# ---------------------------------------------------------------- schema walking

def _walk(value, schema, path: str, problems: list) -> None:
    """Validate `value` against `schema`, appending every problem found."""
    if not isinstance(schema, dict):
        return
    if "type" in schema:
        expected = schema["type"]
        names = expected if isinstance(expected, list) else [expected]
        if not any(_TYPE_TABLE[n](value) for n in names):
            problems.append(Problem(path, f"expected type {'|'.join(names)}, got {_json_type(value)}"))
            return  # cannot descend into a value of the wrong type
    if "const" in schema and value != schema["const"]:
        problems.append(Problem(path, f"expected const {schema['const']!r}, got {value!r}"))
        return
    if "enum" in schema and value not in schema["enum"]:
        problems.append(Problem(path, f"{value!r} is not one of {schema['enum']}"))
        return
    if isinstance(value, str):
        if "pattern" in schema and not re.search(schema["pattern"], value):
            problems.append(Problem(path, f"'{value}' does not match pattern {schema['pattern']!r}"))
        if "maxLength" in schema and len(value) > schema["maxLength"]:
            problems.append(Problem(path, f"string of {len(value)} chars exceeds maxLength {schema['maxLength']}"))
        if "minLength" in schema and len(value) < schema["minLength"]:
            problems.append(Problem(path, f"string of {len(value)} chars is below minLength {schema['minLength']}"))
        if "format" in schema:
            _check_format(value, schema["format"], path, problems)
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in schema and value < schema["minimum"]:
            problems.append(Problem(path, f"{value} is below the minimum {schema['minimum']}"))
        if "maximum" in schema and value > schema["maximum"]:
            problems.append(Problem(path, f"{value} is above the maximum {schema['maximum']}"))
    if isinstance(value, dict):
        for req in schema.get("required", []):
            if req not in value:
                problems.append(Problem(path, f"missing required property '{req}'"))
        props = schema.get("properties", {})
        for key, sub in value.items():
            if key in props:  # additionalProperties: true — unknown keys pass through
                _walk(sub, props[key], f"{path}.{key}", problems)
    if isinstance(value, list):
        if "minItems" in schema and len(value) < schema["minItems"]:
            problems.append(Problem(path, f"array has {len(value)} items, minItems is {schema['minItems']}"))
        if "maxItems" in schema and len(value) > schema["maxItems"]:
            problems.append(Problem(path, f"array has {len(value)} items, maxItems is {schema['maxItems']}"))
        items = schema.get("items")
        if isinstance(items, dict):
            for i, item in enumerate(value):
                _walk(item, items, f"{path}[{i}]", problems)


# ---------------------------------------------------------------- semantic checks

def _semantic_checks(catalog: dict) -> list:
    """SPEC-mandated checks beyond the schema itself (placeholder-data rejection)."""
    problems: list = []
    firmwares = catalog.get("firmwares")
    if not isinstance(firmwares, list):
        return problems
    seen: dict = {}
    for i, entry in enumerate(firmwares):
        if not isinstance(entry, dict):
            continue
        fid = entry.get("id")
        if isinstance(fid, str):
            if fid in seen:
                problems.append(Problem(
                    f"$.firmwares[{i}].id",
                    f"duplicate firmware id '{fid}' (first seen at firmwares[{seen[fid]}]); "
                    "catalog keys must be unique",
                ))
            else:
                seen[fid] = i
        artifact = entry.get("artifact")
        if isinstance(artifact, dict):
            sha = artifact.get("sha256")
            if isinstance(sha, str) and _ZERO_HASH_RE.match(sha):
                problems.append(Problem(
                    f"$.firmwares[{i}].artifact.sha256",
                    "all-zeroes SHA-256 is a placeholder, not a hash "
                    "(SPEC §6: never commit a fabricated hash)",
                ))
            url = artifact.get("url")
            if isinstance(url, str) and url and not re.match(r"^https?://", url):
                problems.append(Problem(
                    f"$.firmwares[{i}].artifact.url",
                    f"'{url}' is not an http(s) URL; artifact.url must be an immutable "
                    "release or mirror URL (SPEC §6)",
                ))
            for plural in ("urls",):
                candidates = artifact.get(plural)
                if isinstance(candidates, list):
                    for j, candidate in enumerate(candidates):
                        if isinstance(candidate, str) and candidate and not re.match(r"^https?://", candidate):
                            problems.append(Problem(
                                f"$.firmwares[{i}].artifact.{plural}[{j}]",
                                f"'{candidate}' is not an http(s) URL; mirror URLs must be fetchable "
                                "over http(s) (SPEC §6 mirror-first policy)",
                            ))
        # Browser-play fields (SubFM-1 two-tier browser-run architecture): when present
        # they must be absolute https URLs — the hub is served over HTTPS (mixed content
        # would be blocked) and the fm1-emu ?package= hook itself refuses non-https
        # (verified: fm1-emu web/main.js linkedFirmware(), 2026-12-23).
        for key in ("play_url", "sim_url"):
            value = entry.get(key)
            if isinstance(value, str) and value and not value.startswith("https://"):
                problems.append(Problem(
                    f"$.firmwares[{i}].{key}",
                    f"'{value}' is not an https:// URL; play/sim links are opened from an "
                    "HTTPS page and must not be mixed-content-blocked",
                ))
        # Gallery screenshots (app-page carousel / home-card art): same https rule.
        shots = entry.get("screenshots")
        if isinstance(shots, list):
            for j, shot in enumerate(shots):
                if isinstance(shot, str) and shot and not shot.startswith("https://"):
                    problems.append(Problem(
                        f"$.firmwares[{i}].screenshots[{j}]",
                        f"'{shot}' is not an https:// URL; screenshots load on an HTTPS "
                        "page and must not be mixed-content-blocked",
                    ))
        # Provenance hints: ci_run must be https when present (walker already
        # enforces the type/format; this keeps the semantic bar consistent).
        prov = entry.get("provenance")
        if isinstance(prov, dict):
            ci_run = prov.get("ci_run")
            if isinstance(ci_run, str) and ci_run and not ci_run.startswith("https://"):
                problems.append(Problem(
                    f"$.firmwares[{i}].provenance.ci_run",
                    f"'{ci_run}' is not an https:// URL",
                ))
    return problems


# ---------------------------------------------------------------- driver

def validate(catalog_path: Path, schema_path: Path, quiet: bool = False) -> int:
    try:
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"error: cannot read schema {schema_path}: {exc}", file=sys.stderr)
        return 2
    try:
        text = catalog_path.read_text(encoding="utf-8")
    except OSError as exc:
        print(f"error: cannot read {catalog_path}: {exc}", file=sys.stderr)
        return 2
    try:
        catalog = json.loads(text)
    except json.JSONDecodeError as exc:
        print(f"{catalog_path}: FAILED — 1 problem(s)")
        print(f"  $: not valid JSON: {exc}")
        return 1

    problems: list = []
    if not isinstance(catalog, dict):
        problems.append(Problem("$", "top level must be a JSON object"))
    else:
        _walk(catalog, schema, "$", problems)
        problems.extend(_semantic_checks(catalog))

    if problems:
        print(f"{catalog_path}: FAILED — {len(problems)} problem(s)")
        for prob in problems:
            print(f"  {prob.path}: {prob.message}")
        return 1
    if not quiet:
        count = len(catalog.get("firmwares", []))
        noun = "entry" if count == 1 else "entries"
        print(f"{catalog_path}: OK — {count} firmware {noun} valid (schema: {schema_path})")
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("catalogs", nargs="*", type=Path,
                        help=f"catalog.json path(s) [default: {DEFAULT_CATALOG.relative_to(REPO_ROOT)}]")
    parser.add_argument("--schema", type=Path, default=DEFAULT_SCHEMA,
                        help=f"JSON Schema path [default: {DEFAULT_SCHEMA.relative_to(REPO_ROOT)}]")
    parser.add_argument("--quiet", "-q", action="store_true", help="print nothing on success")
    args = parser.parse_args(argv)

    catalogs = args.catalogs or [DEFAULT_CATALOG]
    worst = 0
    for catalog in catalogs:
        worst = max(worst, validate(catalog, args.schema, quiet=args.quiet))
    return worst


if __name__ == "__main__":
    sys.exit(main())