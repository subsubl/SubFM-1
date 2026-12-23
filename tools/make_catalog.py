#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 SubFM-1 contributors (Prometheus lab)
"""Catalog tooling for SubFM-1 (SPEC §6) + the identity collision gate (SPEC §11, R5).

Modes:
  make_catalog.py                        regenerate site/catalog.json from GitHub
                                         Releases + apps/*/app.json (entries appear
                                         only when a release exists; never advertise
                                         un-released builds)
  make_catalog.py --check-identities     scripted collision check of identity families
                                         against the LIVE hub catalog
                                         (thefirmwarehub.com/catalog.json, CC-BY-4.0)
                                         and its reserved list. Hard hit -> exit 1.
                                         Run before any release tag (SPEC §11) and
                                         from CI (app-release.yml gates on it).
  make_catalog.py --from-local           preview entries from build/*.fwsc into
                                         build/catalog.preview.json (never written to
                                         site/catalog.json: dev entries have no public
                                         URL and the schema demands http(s) artifacts)
  make_catalog.py --self-check FILE      validate a catalog file (also runs whenever
                                         one is generated); prefers tools/validate_catalog.py
                                         when present (frontend T5), else the built-in
                                         checker below.

Hub-catalog etiquette: the live catalog is fetched at most once per day (cached under
build/cache/ with a date stamp); --refresh forces a fetch, --catalog-file POINT uses a
given snapshot (e.g. research/deep/hub_catalog.json) offline. Attribution: individual
firmware listings keep their own licenses; our compilation is CC-BY-4.0.
"""
import argparse
import datetime as dt
import hashlib
import json
import os
import re
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HUB_CATALOG_URL = "https://thefirmwarehub.com/catalog.json"
CACHE_DIR = ROOT / "build" / "cache"
DEFAULT_REPO = "subsubl/SubFM-1"
SITE = ROOT / "site"
IDENTITY_RE = re.compile(r"^(FM-1_[0-9]{3}|SMK-37 [A-Za-z]+_[0-9]{3}|MKE-P37_[0-9]{3})$")
TAG_RE = re.compile(r"^(?P<appid>[a-z0-9][a-z0-9-]{1,30})-v(?P<ver>\d+\.\d+(?:\.\d+)?(?:-[0-9A-Za-z.-]+)?)$")


def die(msg, code=2):
    print(f"make_catalog: ERROR: {msg}", file=sys.stderr)
    sys.exit(code)


# ---------------------------------------------------------------- identities --

# Catch-all placeholder idents used across the hub by entries that never registered a
# concrete number (they match everything, so they block nothing by themselves).
GENERIC_CLAIM_RE = re.compile(r"^(?:FM-1|SMK[^_]*|MKE-P37)[_. ]{0,2}\\d\{?\d*[,}]?\d*\}?$|"
                              r"^FM-1_\\d\{\d+,\d*\}$|^FM-1_\\d\{\d+,\}$")


def load_hub_catalog(args):
    """Live catalog with a once-per-day cache; --catalog-file for offline snapshots."""
    if args.catalog_file:
        p = Path(args.catalog_file)
        if not p.is_file():
            die(f"--catalog-file {p} does not exist")
        return json.loads(p.read_text(encoding="utf-8")), f"snapshot {p}"
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    today = dt.date.today().isoformat()
    cache = CACHE_DIR / f"hub-catalog-{today}.json"
    src = None
    if cache.is_file() and not args.refresh:
        cat = json.loads(cache.read_text(encoding="utf-8"))
        src = f"cache {cache.name} (fetched {cat.get('updated', '?')})"
    else:
        print(f"make_catalog: fetching {HUB_CATALOG_URL} (once-per-day etiquette)")
        req = urllib.request.Request(HUB_CATALOG_URL, headers={"User-Agent": "SubFM-1 catalog tool (contact: subsubl@gmail.com)"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                raw = r.read()
        except OSError as e:
            die(f"hub catalog unreachable ({e}); retry later, or pass --catalog-file with a snapshot "
                f"(release gating fails closed on purpose: SPEC R5)", 3)
        cat = json.loads(raw)
        cache.write_bytes(raw)
        src = f"live fetch ({cat.get('updated', '?')})"
    return cat, src


def split_claims(cat):
    specific, generic = [], []
    for e in cat.get("firmwares", []):
        nm = e.get("name") or e.get("id") or "?"
        for k in ("ident", "product", "identity"):
            v = e.get(k)
            if isinstance(v, str) and v:
                (generic if GENERIC_CLAIM_RE.match(v) else specific).append((nm, k, v))
    return sorted(set(specific)), sorted(set(generic))


def probe(cand, specific, reserved, raw_text):
    hard, soft = [], []
    for nm, k, v in specific:
        try:
            if re.search(v, cand):
                hard.append(f"{nm}[{k}={v}]")
        except re.error:
            if v == cand:
                hard.append(f"{nm}[{k}=exact]")
    for nm, v in reserved:
        try:
            if v and re.search(v, cand):
                hard.append(f"RESERVED:{nm}")
        except re.error:
            pass
    if cand in raw_text:
        soft.append("prefix-adjacency: the string occurs inside another entry's longer id")
    return hard, soft


def cmd_check_identities(args):
    cat, src = load_hub_catalog(args)
    specific, generic = split_claims(cat)
    reserved = [(r.get("name", "?"), r.get("ident", "")) for r in cat.get("reserved", [])]
    raw_text = json.dumps(cat)
    cands = list(args.check_identities or [])
    if not cands:
        # derive from every app's board_prefix: dev minor 0 + shippable minors 1-9
        for ad in sorted((ROOT / "apps").iterdir()) if (ROOT / "apps").is_dir() else []:
            aj = ad / "app.json"
            if aj.is_file():
                try:
                    bp = json.loads(aj.read_text(encoding="utf-8")).get("board_prefix", "")
                except json.JSONDecodeError:
                    continue
                if bp:
                    cands += [f"{bp}{i}" for i in range(10)]
    if not cands:
        die("no identities given and no apps/*/app.json board_prefix found")
    print(f"make_catalog: hub catalog source: {src}")
    print(f"make_catalog: {len(specific)} specific claims, {len(generic)} generic-placeholder "
          f"claims (non-exclusive, reported only), {len(reserved)} reserved entries")
    blocked = warned = 0
    for c in cands:
        if not IDENTITY_RE.match(c):
            print(f"  {c}: SKIP (not a valid catalog identity shape)")
            continue
        hard, soft = probe(c, specific, reserved, raw_text)
        if hard:
            blocked += 1
            print(f"  {c}: BLOCKED by {'; '.join(hard[:4])}")
        elif soft:
            warned += 1
            print(f"  {c}: free (SOFT: {'; '.join(soft)})")
        else:
            print(f"  {c}: FREE")
    if generic:
        n_near = sum(1 for _, _, v in generic if v.startswith("FM-1_") and re.fullmatch(r"FM-1_.{0,3}\\d.*", v))
        print(f"note: {len(generic)} entries carry catch-all idents like FM-1_\\d{{3,8}}; they are "
              f"placeholders (they match every identity), so they neither grant nor block a claim. "
              f"If the hub ever enforces them exclusively, re-run this check with the hub maintainers.")
    print(f"make_catalog: {len(cands)} candidates -> {blocked} blocked, {warned} soft-flagged")
    sys.exit(1 if blocked else 0)


# ------------------------------------------------------------------ catalog --

def gh_api(path, token=None):
    url = f"https://api.github.com/{path}"
    req = urllib.request.Request(url, headers={
        "Accept": "application/vnd.github+json",
        "User-Agent": "SubFM-1 catalog tool",
        **({"Authorization": f"Bearer {token}"} if token else {})})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())


def app_metadata():
    metas = {}
    apps = ROOT / "apps"
    if not apps.is_dir():
        return metas
    for ad in sorted(apps.iterdir()):
        aj = ad / "app.json"
        if aj.is_file():
            try:
                m = json.loads(aj.read_text(encoding="utf-8"))
            except json.JSONDecodeError as e:
                die(f"apps/{ad.name}/app.json invalid JSON: {e}")
            metas[ad.name] = m
    return metas


def releases_for(repo):
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    rels = []
    page = 1
    while True:
        batch = gh_api(f"repos/{repo}/releases?per_page=100&page={page}", token)
        if not batch:
            break
        rels += batch
        page += 1
    return rels


def entry_from_release(rel, metas, repo):
    tag = rel["tag_name"]
    m = TAG_RE.match(tag)
    if not m or m["appid"] not in metas:
        return None
    appid, ver = m["appid"], m["ver"]
    meta = metas[appid]  # this app's metadata (caller passes the whole apps map)
    want = f"{appid}-{ver}.fwsc"
    assets = {a["name"]: a for a in rel.get("assets", [])}
    if want not in assets:
        print(f"make_catalog: skip {tag}: no {want} asset")
        return None
    fwsc = assets[want]
    sha = None
    sums_name = "SHA256SUMS"
    if sums_name in assets:  # authoritative hash from the CI-generated checksums asset
        token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
        req = urllib.request.Request(assets[sums_name]["browser_download_url"],
                                     headers={"User-Agent": "SubFM-1 catalog tool"})
        with urllib.request.urlopen(req, timeout=120) as r:
            for line in r.read().decode().splitlines():
                parts = line.split()
                # Entries may carry a path prefix (fm1-build's artifact layout ships
                # "build/release-assets/<name>"); match on the basename. fm1-build
                # refuses duplicate basenames in one package set, so this is unique.
                if len(parts) == 2 and parts[1].lstrip("*").rsplit("/", 1)[-1] == want:
                    sha = parts[0]
    if not sha:
        die(f"{tag}: cannot establish sha256 for {want} (SHA256SUMS asset missing/unparsable); "
            f"refusing to guess (AC-18: no fabricated hashes)")
    if not re.fullmatch(r"[0-9a-f]{64}", sha or ""):
        die(f"{tag}: malformed sha256 {sha!r}")
    urls = [f"https://subsubl.github.io/SubFM-1/fw/{want}", fwsc["browser_download_url"]]
    ident = None
    if "firmware.json" in assets:  # build-generated manifest carries the verified identity
        token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
        req = urllib.request.Request(assets["firmware.json"]["browser_download_url"],
                                     headers={"User-Agent": "SubFM-1 catalog tool"})
        with urllib.request.urlopen(req, timeout=120) as r:
            fj = json.loads(r.read())
        ident = fj.get("identity")
        if fj.get("sha256") and fj["sha256"] != sha:
            die(f"{tag}: firmware.json sha256 {fj['sha256']} != SHA256SUMS {sha}")
    if not ident:
        bp = meta.get("board_prefix", "")
        minor = re.match(r"\d+\.(\d)", ver)
        ident = (bp + minor.group(1)) if bp and minor else None
    entry = {
        "id": appid,
        "name": meta.get("name", appid),
        "version": ver,
        "author": meta.get("author", ""),
        "license": meta.get("license", ""),
        "description": meta.get("description", ""),
        "tags": meta.get("tags", []),
        "artifact": {
            "url": fwsc["browser_download_url"],
            "urls": urls,
            "sha256": sha,
            "size_bytes": fwsc["size"],
            "format": "fwsc",
        },
        "identity": ident,
        "min_subcore": meta.get("min_subcore", ""),
        "boards": meta.get("boards", ["fm1"]),
        "source": meta.get("source", f"https://github.com/{repo}/tree/main/apps/{appid}"),
        "channel": meta.get("channel", "stable"),
    }
    if meta.get("homepage"):
        entry["homepage"] = meta["homepage"]
    if meta.get("notes"):
        entry["notes"] = meta["notes"]
    return entry


def local_preview():
    """--from-local: preview build artifacts; never touches site/catalog.json."""
    entries = []
    for fw in sorted((ROOT / "build").glob("*.fwsc")) if (ROOT / "build").is_dir() else []:
        side = Path(str(fw) + ".sha256")
        sha = side.read_text().split()[0] if side.is_file() else hashlib.sha256(fw.read_bytes()).hexdigest()
        stem = fw.stem
        appid = stem.split("-")[0]
        ver = stem[len(appid) + 1:] if "-" in stem else "dev"
        entries.append({"file": fw.name, "sha256": sha, "size_bytes": fw.stat().st_size,
                        "identity_guess": stem, "channel": "dev", "version": ver, "app": appid})
    out = ROOT / "build" / "catalog.preview.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"note": "PREVIEW ONLY - local builds, not published; dev entries "
                                       "have no public URL and are never committed to site/catalog.json",
                               "entries": entries}, indent=2) + "\n", encoding="utf-8")
    print(f"make_catalog: wrote preview {out} ({len(entries)} local artifacts)")


def builtin_validate(cat):
    errs = []
    if cat.get("schema_version") != 1:
        errs.append("schema_version must be 1")
    if not isinstance(cat.get("firmwares"), list):
        errs.append("firmwares must be a list")
    seen = set()
    for e in cat.get("firmwares", []):
        eid = e.get("id", "?")
        if eid in seen:
            errs.append(f"duplicate id {eid}")
        seen.add(eid)
        for f in ("id", "name", "version", "author", "license", "description", "tags",
                  "artifact", "identity", "min_subcore", "source"):
            if f not in e:
                errs.append(f"{eid}: missing required field {f}")
        a = e.get("artifact", {})
        sha = str(a.get("sha256", ""))
        if not re.fullmatch(r"[0-9a-f]{64}", sha) or sha == "0" * 64:
            errs.append(f"{eid}: sha256 must be 64 hex chars and not all-zeroes (got {sha!r})")
        if not isinstance(a.get("size_bytes"), int) or a.get("size_bytes", 0) < 1:
            errs.append(f"{eid}: size_bytes must be >= 1")
        u = a.get("url", "")
        if not u.startswith(("http://", "https://")):
            errs.append(f"{eid}: artifact.url must be http(s)")
        if not IDENTITY_RE.match(str(e.get("identity", ""))):
            errs.append(f"{eid}: identity {e.get('identity')!r} outside the allowed shapes")
    return errs


def validate_file(path):
    cat = json.loads(Path(path).read_text(encoding="utf-8"))
    validator = ROOT / "tools" / "validate_catalog.py"
    if validator.is_file():
        import subprocess
        r = subprocess.run([sys.executable, str(validator), str(path)], cwd=ROOT)
        if r.returncode != 0:
            die(f"{path}: tools/validate_catalog.py exited {r.returncode}")
        print(f"make_catalog: {path} validated by tools/validate_catalog.py")
        return cat
    errs = builtin_validate(cat)
    if errs:
        for e in errs:
            print(f"make_catalog: INVALID: {e}", file=sys.stderr)
        sys.exit(1)
    print(f"make_catalog: {path} passed built-in validation "
          f"(tools/validate_catalog.py not present on this branch yet)")
    return cat


def cmd_generate(args):
    repo = args.repo or DEFAULT_REPO
    metas = app_metadata()
    if not metas:
        die("no apps/*/app.json found; nothing to catalog")
    rels = releases_for(repo)
    print(f"make_catalog: {len(rels)} releases on {repo}; {len(metas)} apps declared")
    firmwares, skipped = [], []
    for rel in sorted(rels, key=lambda r: r.get("published_at") or "", reverse=True):
        if rel.get("draft"):
            skipped.append((rel["tag_name"], "draft"))
            continue
        e = entry_from_release(rel, metas, repo)
        if e:
            firmwares.append(e)
        else:
            m = TAG_RE.match(rel["tag_name"] or "")
            if m and m["appid"] in metas:
                skipped.append((rel["tag_name"], "no package asset"))
    # newest-first per app: keep only the latest version of each app id
    best = {}
    for e in firmwares:
        cur = best.get(e["id"])
        if cur is None or tuple(map(int, re.findall(r"\d+", e["version"])[:3])) > \
                           tuple(map(int, re.findall(r"\d+", cur["version"])[:3])):
            best[e["id"]] = e
    firmwares = sorted(best.values(), key=lambda e: e["id"])
    # Anti-churn: if the previous catalog on disk has the SAME firmwares array, keep
    # its `updated` stamp -- otherwise the daily cron would commit a timestamp-only
    # diff every night (and pages would redeploy for nothing).
    updated = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    try:
        prev = json.loads((SITE / "catalog.json").read_text(encoding="utf-8"))
        if prev.get("firmwares") == firmwares and prev.get("updated"):
            updated = prev["updated"]
    except (OSError, json.JSONDecodeError):
        pass
    cat = {
        "schema_version": 1,
        "updated": updated,
        "generator": "tools/make_catalog.py",
        "data_license": "CC-BY-4.0",
        "firmwares": firmwares,
    }
    SITE.mkdir(parents=True, exist_ok=True)
    out = SITE / "catalog.json"
    out.write_text(json.dumps(cat, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"make_catalog: wrote {out} ({len(firmwares)} entries"
          + (f"; skipped: {skipped}" if skipped else "") + ")")
    validate_file(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check-identities", nargs="*", metavar="ID",
                    help="collision-check identities (default: every apps/*/app.json family)")
    ap.add_argument("--from-local", action="store_true",
                    help="preview local build/*.fwsc into build/catalog.preview.json")
    ap.add_argument("--self-check", metavar="FILE", help="validate a catalog file and exit")
    ap.add_argument("--repo", help=f"GitHub repo to read releases from (default {DEFAULT_REPO})")
    ap.add_argument("--refresh", action="store_true", help="force-refresh the cached hub catalog")
    ap.add_argument("--catalog-file", help="use this hub-catalog snapshot instead of fetching")
    a = ap.parse_args()
    if a.self_check:
        validate_file(a.self_check)
        return
    if a.check_identities is not None:
        cmd_check_identities(a)
        return
    if a.from_local:
        local_preview()
        return
    cmd_generate(a)


if __name__ == "__main__":
    main()