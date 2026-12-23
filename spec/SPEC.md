# SubFM-1 — Master Technical Specification

Version: 1.0 (draft for audit) · Date: 2026-12-23 · Author: Daedalus (THE LAB)
Status line for implementers: this document is binding. Anything not specified here is
free; anything specified here changes only by amending this file in a PR.

Repositories in play:

| Repo | Role | State (verified 2026-12-23 via `gh`) |
| --- | --- | --- |
| `subsubl/SubFM-1` | NEW monorepo: apps + flasher + catalog + Pages site + CI | public, empty |
| `subsubl/fm-1-subcore` | Shared SubCore base firmware (fork of `wav0902/wav-fm1`, carries the TWOOP v0.1 app) | public, fork flag true, license `GPL-3.0` detected, default branch `main`, HEAD `b55d31c` "TWOOP v0.1…" |
| Local working copy | `/home/hermes/workspace/fm1-dev` (= clone of `fm-1-subcore`, remotes `origin`=subsubl, `upstream`=wav0902/wav-fm1) | exists, built tree present |

---

## 1. Goals

1. A monorepo (`SubFM-1`) where **every app firmware builds on the same SubCore**
   (`subsubl/fm-1-subcore`), mechanically: one command builds any app, any app produces an
   installable `.fwsc`, any release lands in a machine-readable catalog.
2. A **GitHub Pages hub** (`site/`) that lists the apps, embeds an **open-source WebMIDI
   flasher**, publishes `catalog.json`, and carries backup/rescue guidance. It must be usable
   by humans today and consumable by other tools/hubs mechanically (the pattern set by
   `thefirmwarehub.com`: catalog-driven, SHA-256-verified packages, nightly-style updates).
3. **App developers outside this repo** can build on SubCore: documented path to take
   `fm-1-subcore` alone (template/fork), plus a path to contribute an app back into `SubFM-1`.
4. **Honest CI**: real `.fwsc` builds on GitHub Actions producing release artifacts + SHA-256,
   catalog regeneration, Pages deployment — with explicit fallbacks where the toolchain is
   fragile (see §7; verified: the toolchain *can* run on GitHub CI, proven by the existing
   `release.yml` in the SubCore working copy, but two external download sources are risk
   points and must be cached/mirrored).
5. License-correct lineage kept visible everywhere (`LICENSING.md` pattern inherited from
   SubCore).

## 2. Non-goals

- Not a replacement for `thefirmwarehub.com`; we aim to be *listable by it* and compatible
  with its conventions (identity strings `FM-1_9NN`, GitHub-release artifacts, attestations),
  not to re-implement its whole listing backend.
- No device-side code changes to the stock M-VAVE firmware; we flash through the existing
  M-VAVE update route (running firmware stages an updater loader) and/or the community
  `m-bootloader` route. Nothing in SubFM-1 talks to M-VAVE servers.
- No mobile/web-bluetooth story; USB-MIDI WebMIDI only (with documented desktop fallbacks).
- No proprietary components: nothing from `m-vave/fm1_open`'s binary SDK (`libfm1_engine.a`)
  is linked by any SubFM-1 app (see §10 licensing analysis). We never distribute M-VAVE
  stock firmware binaries beyond what individual users legitimately obtain themselves.
- No accounts, no server-side state, no analytics on the Pages site. Static only.
- SMK-37 support is inherited for free from SubCore but is **not** a goal of SubFM-1 v1;
  catalog entries for SMK-37 boards are schema-legal but out of scope for the first release.

## 3. Final repository file tree (exact paths)

Paths below are authoritative. `→` marks generated or vendored content.

```
SubFM-1/
├── README.md                          # project overview, quick start, badges, links
├── LICENSE                            # full GPL-3.0-only text (applies to firmware trees; see LICENSING.md for scope)
├── LICENSING.md                       # who made what, third-party material, trademark notices, vendored-component register
├── .gitignore                         # build/, __pycache__/, .venv/, node-free
├── .gitmodules                        # firmware/subcore → https://github.com/subsubl/fm-1-subcore
├── HANDOFF.md                         # decisions, open questions, execution order (companion doc to this spec)
├── spec/
│   └── SPEC.md                        # THIS FILE
├── docs/
│   ├── BUILDING.md                    # local build prerequisites + commands (derived from SubCore docs/RULES.md, MAKE-IT-YOURS.md)
│   ├── ADDING-AN-APP.md               # how an external developer creates an app on SubCore (template-repo path + monorepo path)
│   ├── CATALOG.md                     # catalog.json contract, consumption examples (curl/jq), CORS notes
│   └── RESCUE.md                      # backup + unbrick guidance (same content as site/rescue/, single source)
├── apps/
│   └── twoop/                         # FIRST app: moved in from fm-1-subcore (see §5.4 migration note)
│       ├── app.json                   # app identity/metadata — the ONLY place app metadata lives
│       ├── src/
│       │   └── app.c                  # the engine (replaces SubCore's firmware/src/dinghy.c at build time)
│       ├── logo.svg                   # app logo (forks must carry their own mark; SubCore rule)
│       └── README.md                  # controls table, screenshots
├── firmware/
│   └── subcore/                       # GIT SUBMODULE → subsubl/fm-1-subcore, pinned to a tagged release
├── tools/
│   ├── build_app.py                   # overlay builder: apps/<id> + firmware/subcore → build/<id>.fwsc (+sha256)
│   ├── new_app.py                     # scaffolds apps/<id>/ from a template (app.json, src/app.c stub, README)
│   ├── make_catalog.py                # scans GitHub releases (+local artifacts) → site/catalog.json with sha256
│   ├── validate_catalog.py            # JSON-Schema validation of site/catalog.json (used in CI and locally)
│   └── fm1_install.py                 # DESKTOP fallback installer, vendored from SubCore tools/ (GPL-3.0-only header kept)
├── site/                              # = GitHub Pages root (deployed by .github/workflows/pages.yml)
│   ├── .nojekyll
│   ├── index.html                     # hub landing: hero, app card grid, filter by tag, flasher entry point
│   ├── catalog.json                   # GENERATED by tools/make_catalog.py, committed on release events
│   ├── css/site.css
│   ├── js/site.js                     # renders cards from catalog.json; feature-detects WebMIDI
│   ├── app/<id>/index.html            # per-app detail page (card expansion: controls, changelog, install button)
│   ├── flasher/                       # VENDORED from jvitkauskas/m-flasher `web/` at a pinned commit (MIT)
│   │   ├── index.html
│   │   ├── app.js
│   │   ├── style.css
│   │   ├── lib/{assets,firmware,formats,protocol,unit}.js
│   │   ├── assets/                    # m-bootloader release .fwsc files + stage-*.fwsc + manifest.json (sha256-checked by the page)
│   │   ├── test/                      # *.test.mjs from upstream (kept; runnable with node --test)
│   │   └── VENDORED.md                # provenance: upstream repo, commit, date, license, what was modified (catalog wiring)
│   ├── rescue/index.html              # backup & rescue guidance (rendered from docs/RESCUE.md content; see §8)
│   └── img/                           # site images incl. per-app screenshots (host-test PNGs)
└── .github/
    ├── workflows/
    │   ├── app-release.yml            # on tag <appid>-vX.Y.Z: build that app, test, release .fwsc + SHA256SUMS, attest
    │   ├── catalog.yml                # on release published / weekly cron: regenerate + validate + commit site/catalog.json
    │   └── pages.yml                  # on push to main touching site/ (and after catalog.yml): deploy GitHub Pages
    └── PULL_REQUEST_TEMPLATE.md
```

Rules:

- `apps/<id>/` is the ONLY place an app lives. No app code anywhere else. `id` matches
  `[a-z0-9][a-z0-9-]{1,30}` and equals the directory name.
- `firmware/subcore/` is never edited inside `SubFM-1`; changes to SubCore happen in
  `subsubl/fm-1-subcore` and are pulled in by bumping the submodule pointer.
- `site/flasher/` is upstream code plus exactly the modifications listed in its
  `VENDORED.md`; diffs against upstream must remain reviewable.
- Generated content committed to the repo: `site/catalog.json` only (so Pages serving needs
  no build step). Everything else under `site/` is hand-authored static files.

## 4. SubCore-sharing mechanism — DECISION: git submodule (+ thin overlay convention)

**Decision.** `firmware/subcore` is a **git submodule** of `subsubl/fm-1-subcore`, pinned to a
tagged SubCore release (first pin: the `v0.1`-equivalent tag; if `fm-1-subcore` has no tag
yet, cut `subcore-v0.1` at HEAD `b55d31c` first — implementer task T1). App builds overlay the
app's `src/app.c` onto the submodule tree at build time (§5.2).

**Why submodule, not subtree:**

- *Version pinning is the product.* Every app must declare `min_subcore` in the catalog
  (§6). A submodule commit pointer + tag gives an immutable, diffable pin that CI and the
  catalog can reference exactly; a subtree flattens history and loses the "which base exactly"
  answer unless we invent our own bookkeeping anyway.
- *No history duplication / no sync pain.* SubCore evolves independently (it already tracks
  `upstream` wav0902/wav-fm1 and the Felucca→SLOOP→Dinghy→OberVave chain). Subtree merges
  would drag ~2 commits of unrelated firmware history into every app branch and make
  upstream merges conflict-prone; submodules keep the two histories pristine.
- *External developers benefit.* Someone outside `SubFM-1` can `git clone
  github.com/subsubl/fm-1-subcore` (or use it as a GitHub template, per SubCore's
  `docs/MAKE-IT-YOURS.md`) and build standalone; the submodule adds nothing they must learn.
  The monorepo path and the standalone path share the same overlay convention, so skills
  transfer.
- *Tooling maturity.* `git submodule update --init --recursive`, GitHub's submodule checkout
  in Actions (`submodules: recursive`), and Dependabot/renovate-style pointer bumps are
  standard; subtree sync scripts are not.

**Why not pure overlay-build (no VCS integration):** an overlay-only scheme (apps reference
SubCore by URL at build time) has no reproducible pin, breaks offline/air-gapped builds, and
makes "which SubCore did this .fwsc come from" unknowable — fatal for a catalog whose whole
point is SHA-256-verifiable provenance.

**Cost accepted (stated honestly):** contributors must run `git submodule update --init`
(or clone `--recurse-submodules`); CI must pass `submodules: recursive`. Mitigation:
`tools/build_app.py` detects an uninitialized submodule and prints the exact fix command.

**Contract exposed by SubCore (must hold; verified in working copy):** an app is effectively
one compilation unit — `firmware/src/dinghy.c` includes `firmware/src/platform.c` and supplies
`app_audio()` + `app_main()` (SubCore `docs/API.md`). Build knobs live in `tools/build.py`
(`PRODUCT` identity, `BOARD_PREFIX`, `DATA_FAMILY`, `SCREEN_NAME`, `SCREEN_COLOUR`, package
filenames). The overlay therefore swaps one C file and overrides identity constants — it does
NOT fork the platform.

## 5. Build pipeline design

### 5.1 Toolchain findings (from `fm1-dev/build.sh`, `tools/build.py`, `tools/get_toolchain.sh`, `.github/workflows/release.yml`)

Required to build any app:

1. **Python 3 + Pillow** (host scripts, package making).
2. **JieLi toolchain**: clang 4.0.1 for `pi32v2`, **Linux x86-64 only**, downloaded by
   `tools/get_toolchain.sh` from `https://pkgman.jieliapp.com/s/linux-toolchain` (tar.xz),
   installed to `$JIELI_TOOLCHAIN` (default `~/.jieli/toolchain`). On macOS/Windows (or when
   `JIELI_DOCKER=1`) every tool runs in a `linux/amd64` container (`debian:bookworm-slim`,
   overridable via `JIELI_DOCKER_IMAGE`).
3. **JieLi AC79 SDK**: shallow clone of `https://gitee.com/Jieli-Tech/fw-AC79_AIoT_SDK.git`
   branch `AC79NN_SDK_V1.2.1_2023-12-13` into `$AC79_SDK` (default `~/fw-AC79_AIoT_SDK`).
   Only three files are consumed, and their SHA-256 are **pinned in `tools/build.py`**
   (`uboot.boot`, `cfg_tool.bin`, `cfg/eq_cfg_hw.bin`); the SDK is Apache-2.0 and no SDK
   files live in our tree. gitee drops connections intermittently — the existing workflow
   already retries the clone 3× with sleeps.
4. **Enforced budgets/guards** (build fails above them): code+const ≤ 568 KB (XIP), RAM
   `.data`+`.bss` ≤ 96 KB, `.pool` ≤ 336 KB, stack 24 KB; `-Os` mandatory (with `-O2` the
   FM-1's USB-MIDI IN babbled — recorded in OberVave history and API.md); integer-only math,
   no 64-bit division, no ROM calls, hal-only register access (docs/RULES.md).

**Can this run in GitHub CI? YES — proven, with caveats.** The SubCore repo's existing
`.github/workflows/release.yml` runs exactly this pipeline on `ubuntu-latest` (x86-64 Linux):
`sh tools/get_toolchain.sh` → gitee clone with retries → `build.sh` ×4 boards →
`tests/run_tests.sh` → release upload + `actions/attest-build-provenance`. So the honest
statement is: *the toolchain works on GitHub CI today*; the risks are (a) `pkgman.jieliapp.com`
availability/integrity, (b) gitee flakiness/rate-limits, (c) both being third parties we don't
control. Mitigations are mandatory in our CI (§7.3): cache the toolchain tarball and SDK
checkout keyed by SHA; fail loudly with the pinned-hash mismatch rather than building against
drifted inputs; document the local-build-and-upload-release fallback (§7.4).

### 5.2 Local build (any developer)

```sh
git clone --recurse-submodules https://github.com/subsubl/SubFM-1   # or: git submodule update --init
cd SubFM-1
# one-time prerequisites (documented in docs/BUILDING.md):
pip3 install Pillow
sh firmware/subcore/tools/get_toolchain.sh            # → ~/.jieli/toolchain
git clone --depth 1 --branch AC79NN_SDK_V1.2.1_2023-12-13 \
    https://gitee.com/Jieli-Tech/fw-AC79_AIoT_SDK.git ~/fw-AC79_AIoT_SDK
python3 tools/build_app.py twoop                      # dev build  → build/twoop.fwsc + build/twoop.fwsc.sha256
python3 tools/build_app.py twoop --release 0.2        # release build, identity per app.json
python3 tools/build_app.py twoop --host-tests         # also runs the app's host render (WAV + screen PNGs)
```

`tools/build_app.py` algorithm (deterministic, no network):

1. Read `apps/<id>/app.json` (§6 field subset used at build time: `product`, `board_prefix`,
   `data_family`, `screen_name`, `screen_colour`, `store_magic`, `package_stem`).
2. Materialize a build workspace `build/ws/<id>/`: copy `firmware/subcore` (read-only ref) +
   overlay `apps/<id>/src/app.c` → `firmware/src/dinghy.c` slot (i.e., the app engine replaces
   the reference engine exactly as MAKE-IT-YOURS.md prescribes), rewrite the identity constants
   in the copied `tools/build.py` from `app.json` (single well-defined edit point; never edit
   the submodule in place).
3. Invoke the copied `build.sh` with `JIELI_TOOLCHAIN`/`AC79_SDK` from env (defaults per
   SubCore). Rename outputs to `build/<id>.fwsc` / `build/<id>-<version>.fwsc`.
4. Compute and write `build/<artifact>.sha256`; print sizes and the identity string.
5. `--host-tests`: run SubCore's `tests/run_host.sh` with the app script
   (`apps/<id>/scripts/*.txt`, optional) → WAV + screen PNGs into `build/host/<id>/` (these
   PNGs feed the site cards and the hub submission).

If `app.json` is absent or incomplete → hard error listing missing fields (fail fast, no
silent defaults for identity values).

### 5.3 Host verification without hardware (inherited, keep using it)

SubCore ships a host mode that runs the same `app.c` on the desktop (`tests/host.c`,
`tests/run_host.sh`) producing WAV + screen PNGs, plus a hardware-free test suite
(`tests/run_tests.sh`: flash-map guards, OTA/update-path, package layout, installer). These
run in CI on every app PR touching that app (fast, no toolchain needed for host mode beyond
a native `cc`; the full `.fwsc` build job needs the toolchain steps of §5.1).

### 5.4 First-app migration note

`apps/twoop/` is seeded from the SubCore working copy's current app: `firmware/src/dinghy.c`
(TWOOP v0.1 engine) → `apps/twoop/src/app.c`; identity constants currently hardcoded in
`fm1-dev/tools/build.py` (`PRODUCT="FM-1_940"`, `DATA_FAMILY="TWOOP"`, `SCREEN_NAME="TWO OP"`,
colours `0x471A`/`0x755F`) → `apps/twoop/app.json`. After migration, `fm-1-subcore` keeps
building standalone (its own `dinghy.c` stays as the reference/"hello world" engine); the
monorepo app is the shipped artifact. Do not delete anything from `fm-1-subcore`.

## 6. `catalog.json` — the firmware manifest

Location: `site/catalog.json` (served by Pages with `Access-Control-Allow-Origin: *` —
GitHub Pages sends this by default for same-origin; cross-origin consumers on other domains
fetch it fine because Pages does not restrict GETs; document in docs/CATALOG.md).

Top-level object:

```json
{
  "schema_version": 1,
  "updated": "2026-12-23T12:00:00Z",
  "generator": "tools/make_catalog.py",
  "firmwares": [ /* entries below */ ]
}
```

Entry schema (JSON Schema draft 2020-12, normative file: `docs/catalog.schema.json` is
embedded in this section and materialized by implementers at that path):

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "$id": "https://subsubl.github.io/SubFM-1/catalog.schema.json",
  "title": "SubFM-1 firmware catalog",
  "type": "object",
  "required": ["schema_version", "updated", "firmwares"],
  "properties": {
    "schema_version": { "const": 1 },
    "updated": { "type": "string", "format": "date-time" },
    "generator": { "type": "string" },
    "firmwares": {
      "type": "array",
      "items": {
        "type": "object",
        "required": ["id", "name", "version", "author", "license", "description",
                     "tags", "artifact", "identity", "min_subcore", "source"],
        "properties": {
          "id":          { "type": "string", "pattern": "^[a-z0-9][a-z0-9-]{1,30}$" },
          "name":        { "type": "string", "maxLength": 60 },
          "version":     { "type": "string", "pattern": "^\\d+\\.\\d+(\\.\\d+)?(-[0-9A-Za-z.-]+)?$" },
          "author":      { "type": "string", "maxLength": 80 },
          "license":     { "type": "string", "description": "SPDX identifier, e.g. GPL-3.0-only" },
          "description": { "type": "string", "maxLength": 280 },
          "tags": {
            "type": "array", "minItems": 1, "items": { "type": "string" },
            "description": "engine/type vocabulary (open): synth, groovebox, sampler, game, tool, port, demo, fm, wav …"
          },
          "artifact": {
            "type": "object",
            "required": ["url", "sha256", "size_bytes", "format"],
            "properties": {
              "url":        { "type": "string", "format": "uri" },
              "sha256":     { "type": "string", "pattern": "^[0-9a-f]{64}$" },
              "size_bytes": { "type": "integer", "minimum": 1 },
              "format":     { "const": "fwsc" }
            }
          },
          "identity":    { "type": "string", "pattern": "^(FM-1_[0-9]{3}|SMK-37 [A-Za-z]+_[0-9]{3}|MKE-P37_[0-9]{3})$" },
          "min_subcore": { "type": "string", "description": "fm-1-subcore tag or 40-hex commit the app was built against" },
          "boards":      { "type": "array", "items": { "enum": ["fm1", "smk37-pro", "smk37-elite", "mke-p37"] }, "default": ["fm1"] },
          "source":      { "type": "string", "format": "uri", "description": "repository URL for this app's source" },
          "homepage":    { "type": "string", "format": "uri" },
          "screenshot":  { "type": "string", "format": "uri" },
          "channel":     { "enum": ["stable", "beta", "dev"], "default": "stable" },
          "notes":       { "type": "string", "maxLength": 500 }
        },
        "additionalProperties": true
      }
    }
  },
  "additionalProperties": true
}
```

Consumption rules (normative for site.js and any external consumer):

- `artifact.url` MUST be an absolute URL to an immutable artifact: prefer the
  GitHub-release asset URL of the SubFM-1 release `…/releases/download/<tag>/<file>.fwsc`.
  Mirroring policy: like the Firmware Hub, browsers may be blocked from fetching GitHub
  release assets cross-origin, so the site ALSO mirrors every listed package under
  `site/fw/<id>-<version>.fwsc` and lists the mirror first in `artifact.urls` (optional
  plural key allowed by `additionalProperties: true`); `sha256` covers whichever copy is
  fetched (identical bytes).
- Consumers MUST verify SHA-256 before writing anything to a device. The flasher UI enforces
  this (vendored m-flasher web already checks its own `assets/manifest.json`; we extend it to
  check catalog entries — §9).
- `min_subcore` lets a consumer warn when a user's running firmware predates required
  platform features; comparison is by SemVer when the value is a tag, else equality on commit.
- Regeneration: `tools/make_catalog.py` reads (a) `apps/*/app.json` for metadata, (b) the
  GitHub Releases API for published artifacts + tags + sha256, (c) local `build/*.fwsc` when
  run with `--from-local`. Entries appear only when a release exists (never advertise
  un-released builds except under `"channel": "dev"` with explicit `--include-dev`).

Worked example entry (first catalog, after T5 completes):

```json
{
  "id": "twoop",
  "name": "TWOOP",
  "version": "0.1",
  "author": "Prometheus lab / subsubl",
  "license": "GPL-3.0-only",
  "description": "Two-operator FM, eight voices — the smallest thing that makes FM on an FM-1.",
  "tags": ["synth", "fm", "two-op"],
  "artifact": {
    "url": "https://github.com/subsubl/SubFM-1/releases/download/twoop-v0.1/twoop-0.1.fwsc",
    "sha256": "<sha256 of the built package — filled by CI, NEVER hand-written>",
    "size_bytes": 0,
    "format": "fwsc"
  },
  "identity": "FM-1_941",
  "min_subcore": "subcore-v0.1",
  "boards": ["fm1"],
  "source": "https://github.com/subsubl/SubFM-1/tree/main/apps/twoop",
  "homepage": "https://subsubl.github.io/SubFM-1/app/twoop/",
  "screenshot": "https://subsubl.github.io/SubFM-1/img/twoop-screen.png",
  "channel": "stable"
}
```

(Placeholder zeros above are illustrative; CI fills real values. Never commit a fabricated
hash — `validate_catalog.py` rejects `sha256` of all-zeroes and `size_bytes` 0.)

## 7. CI design (GitHub Actions)

### 7.1 Workflows

**`app-release.yml`** — triggers: `push.tags: ['*-v*']` (tag form `<appid>-vX.Y.Z`, e.g.
`twoop-v0.2.0`) and `workflow_dispatch` with input `app` + `version`.

Steps (job `build`, `runs-on: ubuntu-latest`, permissions `contents: write`,
`id-token: write`, `attestations: write`):

1. `actions/checkout@v4` with `submodules: recursive`.
2. `actions/setup-python@v5` (3.x) + `pip install Pillow`.
3. Restore toolchain cache: `actions/cache` key
   `jieli-tc-${{ hashFiles('firmware/subcore/tools/get_toolchain.sh') }}-v1` over
   `~/.jieli`; on miss run `sh firmware/subcore/tools/get_toolchain.sh` and verify the
   extracted tree contains `pi32v2/bin/clang`.
4. Restore SDK cache: key `ac79-sdk-AC79NN_SDK_V1.2.1_2023-12-13-v1` over
   `~/fw-AC79_AIoT_SDK`; on miss, clone from gitee with the existing 3× retry loop; then
   assert the three pinned SHA-256 values in `firmware/subcore/tools/build.py` match the
   files on disk (hard fail otherwise).
5. `python3 tools/build_app.py <appid>` (dev build sanity) + host tests where applicable.
6. Tag-only: `python3 tools/build_app.py <appid> --release X.Y[.Z]` →
   `build/<appid>-X.Y.fwsc`; `(cd build && sha256sum <appid>*.fwsc > SHA256SUMS)`.
7. `actions/upload-artifact@v4` (always, for debugging) +
   `actions/attest-build-provenance@v2` on the release files (tags only).
8. `softprops/action-gh-release@v2` (tags only) attaching `build/<appid>-*.fwsc` +
   `SHA256SUMS`, generated notes.

PR gate (`pull_request` paths `apps/**`, `firmware/**`, `tools/**`): build the affected app(s)
in dev mode + run `tests/run_tests.sh` equivalents; no release side effects.

**`catalog.yml`** — triggers: `release: types: [published]`, plus `schedule: cron
'17 4 * * *'` (daily reconcile), plus `workflow_dispatch`. Steps: checkout (with submodules),
run `make_catalog.py` → `validate_catalog.py` → if changed, commit `site/catalog.json` to
`main` with `[skip ci]` marker in message (or use a bot PAT / `GITHUB_TOKEN` push; document
whichever the owner provisions — see HANDOFF open question Q3 if token choice blocks).

**`pages.yml`** — standard GitHub Pages deployment via Actions: on `push` to `main` when
`site/**` changed (and on `workflow_run` completion of `catalog.yml`): sync `site/` (including
mirrored `site/fw/*.fwsc` from release assets) as the artifact and deploy with
`actions/upload-pages-artifact` + `actions/deploy-pages`. Environment: `github-pages`.

### 7.2 What CI proves per release

For every tagged app release, CI output must include: the `.fwsc`, its SHA-256, a build
provenance attestation signed by GitHub, and (where host scripts exist) the host-render WAV
+ screen PNGs attached as release assets or referenced by the catalog `screenshot`.

### 7.3 Honest risk notes for CI (mandatory reading for the systems implementer)

- `pkgman.jieliapp.com` and `gitee.com` are external, uncontrolled, occasionally down or
  slow. Cache aggressively (§7.1 steps 3–4) and treat cache misses as expected-with-retry,
  not as failures.
- The toolchain tarball is not checksummed by JieLi publicly; we pin what we get on first
  successful CI run: record its SHA-256 in `docs/BUILDING.md` and have `build_app.py --check`
  compare. If JieLi ever serves different bits, CI must fail, not silently rebuild.
- GitHub-hosted runners are x86-64 Linux → native path works; no Docker-in-CI needed (but
  `JIELI_DOCKER=1` remains available for parity testing).
- Attestations require `id-token: write` and public repos; they degrade gracefully (warning)
  if org policy blocks OIDC — the release still uploads, catalog still validates hashes.

### 7.4 Fallbacks (specify in docs, implement as documented procedures, not extra code)

1. **Local build + manual release**: any contributor with the toolchain (§5.1) can produce
   identical artifacts (`build_app.py` is deterministic given the same inputs); publish via
   the GitHub UI/web release with the printed SHA-256; `catalog.yml` picks it up on its next
   run. This is the escape hatch if gitee/pkgman/GHA are all unavailable.
2. **Artifact mirror**: if release assets exceed or break Pages mirroring, serve packages
   from a dedicated `SubFM-1-packages` release (rolling `latest` tag) — decision deferred,
   schema already allows multiple URLs per entry.
3. **Self-hosted runner** (owner option, not assumed): a home/Linux box with the toolchain
   preinstalled removes both external-download risks; workflows need only a `runs-on` label
   change.

## 8. Pages site — information architecture

Base URL: `https://subsubl.github.io/SubFM-1/` (Pages source: GitHub Actions, §7.1).

| Route | Content | Behavior |
| --- | --- | --- |
| `/` (`site/index.html`) | Hub landing: project statement ("community firmware hub + open web flasher for the M-VAVE FM-1"), app-card grid rendered from `catalog.json`, tag filters (client-side), prominent **Flash & Backup** panel, footer: lineage credits + license + "not affiliated with M-VAVE" | Zero build step; vanilla HTML/CSS/JS; `catalog.json` fetched same-origin; graceful message if fetch fails |
| `/app/<id>/` | Per-app detail: description, controls, screenshot (host-test PNG), changelog (release notes), Install button → deep-link into the flasher with `?fw=<id>`, Source/Homepage links, sha256 display | Static pages generated by hand (or by a tiny `tools/make_catalog.py --pages` stretch goal); flasher deep-link handled by vendored app.js extension |
| `/flasher/` | The embedded WebMIDI flasher (vendored m-flasher web, §9): pick device → backup first (guided) → install from catalog dropdown or local file → progress → verify | Full WebMIDI flow; catalog entries loadable by URL; sha256 verification before any write; m-bootloader/stage assets served from `flasher/assets/` with manifest hashes |
| `/rescue/` | Backup & rescue guidance: ALWAYS back up before flashing (community norm); how to back up (flasher / m-flasher desktop / M-UPGRADE); what to do on boot-crash (FM-1 auto-rescue: hold OCT- at power-on, USB rescue, updater only); newer-flash-chip (UC25HQ80) compatibility caveat surfaced from community reports; links to m-bootloader + m-flasher | Rendered from `docs/RESCUE.md`; plain HTML |
| `/catalog.json` | The manifest (§6) | Committed + regenerated by CI; consumers: this site, other hubs, emulators (fm1-emu precedent reads third-party catalogs the same way) |
| `/fw/<file>.fwsc` | Mirrored release packages | Copied from GitHub releases during `pages.yml`; each name immutable (packages never change under a name — hub precedent) |

App-card minimum data (rendered): name, version, author, license badge, tags, one-line
description, screenshot, Install (→ `/flasher/?fw=<id>`), Source link. Cards omit nothing
required by §6; extra fields are ignored by the renderer.

Accessibility/perf budget: no frameworks, no bundlers; total JS < 60 KB gzipped including
vendored flasher libs; Lighthouse ≥ 90 on the landing page (acceptance criterion).

## 9. Flasher — DECISION: vendor `jvitkauskas/m-flasher` web edition (MIT)

**Selection matrix (evaluated 2026-12-23):**

| Candidate | License (verified) | Verdict |
| --- | --- | --- |
| `jvitkauskas/m-flasher` — desktop (Rust) + **`web/` static WebMIDI page** | **MIT** (LICENSE file read via API) | **CHOSEN.** The only candidate that is both permissively licensed AND already ships a no-build-step static browser flasher: MIDI-mode + stage-package flows, package format handling, sha256-checked `assets/manifest.json`, m-bootloader spec §11.6/§11.7 commands, byte-compared against desktop on real FM-1/SMK-37 in Chromium, `node --test` suites included. |
| `aroum/fm1-custom-fw` (`fm1_flasher.py`, protocol docs) | **No LICENSE file** (API returns null) | Rejected as code base: all-rights-reserved; cannot legally vendor. Valuable as *reference reading* for the SysEx protocol (its `REVERSE_ENGINEERING.md`); cite in docs, copy nothing. |
| `isod89/sloop-fm1` `web/` (fm1ota.js, fm1pkg.js editor/installer) | GPL-3.0 | Rejected for the site core: GPL would infect our site JS choices and its code targets the Felucca-family editor flow, not generic backup/restore/bootloader flashing. Reference-reading only. |
| M-VAVE official web workbench (`open.m-vave.com/fm1-workbench`) + `m-vave/fm1_open` | Proprietary service; repo = "Other" (GPLv3 app source **+ binary-SDK linking exception**, SDK binaries proprietary, `THIRD_PARTY.md`) | Rejected: closed service we cannot vendor or self-host; also ties us to M-VAVE infrastructure, contradicting the open-hub goal. Its existence validates the SysEx protocol we already implement via SubCore's updater route. |

**Integration plan:**

1. Vendor `m-flasher` `web/` at a pinned commit into `site/flasher/` (copy, not submodule —
   the site must be deployable as plain static files). Record upstream repo, commit SHA,
   vendor date, and the exhaustive list of our modifications in `site/flasher/VENDORED.md`.
   Keep the MIT `LICENSE` file and copyright headers verbatim; keep `VENDORED.md` attribution
   in the repo-root `LICENSING.md` vendored-component register.
2. Keep upstream's safety model untouched: ALLOWED-command whitelist in `lib/protocol.js`,
   manifest sha256 checks in `assets/manifest.json`, backup-before-write flow, erase-ordering
   guarantees. **We may add UI, never remove a guard.**
3. Our modification (small, isolated, documented): teach `app.js`/`lib/firmware.js` to load
   `../catalog.json`, offer catalog entries (with mirror-first URLs) in the firmware picker,
   verify the entry's `sha256` against the downloaded bytes before enabling Install, and honor
   `?fw=<id>` deep links from app cards. Upstream local-file install path stays intact.
4. Assets: upstream `web/assets/` contains m-bootloader release packages (`m-bootloader-*.fwsc`,
   `stage-*.fwsc`, `manifest.json`). Vendored as-is with hashes intact; if upstream bumps
   them, re-vendor + re-run `node --test web/test/`.
5. Attribution obligations satisfied by: MIT license text retained, copyright notice in
   README + LICENSING.md, "Flasher: M-Flasher web edition by Julius Vitkauskas (MIT),
   modified by SubFM-1" line on the flasher page footer.

**Browser-support honesty (goes on the page and in README):** Web MIDI = Chromium-based
desktop browsers (Chrome, Edge; also Brave/Opera class) on Windows/macOS/Linux; **no
Firefox/Safari support**, no mobile. HTTPS or `localhost` required (GitHub Pages is HTTPS ✓).
Fallbacks surfaced in UI: desktop `tools/fm1_install.py` (vendored from SubCore, GPL-3.0-only)
and m-flasher desktop app; the rescue page explains the USB-rescue route for a unit that won't
start.

## 10. Licensing analysis and rules

Verified facts (2026-12-23):

- `fm-1-subcore` / working copy: **GPL-3.0-only throughout** (`LICENSE` = full GPLv3 text;
  `LICENSING.md` attributes: platform © Leo Kuroshita / Hügelton Instruments (Felucca), SLOOP
  changes © isod89, SMK-37 board layer © M. Geisler (genkigenki), loader screen © zvenson,
  app/docs © zvenson; TWOOP fork © 2026 TWOOP contributors (Prometheus lab)). Terminus font
  ter-u16n: SIL OFL 1.1. JieLi AC79 SDK: Apache-2.0, only three binaries consumed at build
  time, none stored in-tree. Logo signet: designburg, all rights reserved (forks use own logo).
- Upstream `wav0902/wav-fm1` (Dinghy): GPL-3.0-only — the chain Dinghy→TWOOP inherits; the
  whole Felucca/SLOOP/Dinghy/OberVave family is GPL-3.0(-only).
- `m-vave/fm1_open`: "Other" — APP sources GPLv3 **plus a GPLv3 §7 linking exception** allowing
  linkage with the proprietary FM1 binary SDK (`libfm1_engine.a`, `THIRD_PARTY.md` terms);
  SDK binaries are separately licensed, source not supplied.

**Rules for SubFM-1 (binding):**

1. **Any app whose code derives from SubCore (all of ours will) is GPL-3.0-only.** Correlative
   source obligations apply to `.fwsc` distribution: every release must ship/point to complete
   corresponding source (the monorepo app dir + pinned submodule satisfy this; release notes
   must link both).
2. **Do not link M-VAVE's binary SDK.** SubFM-1 apps build entirely on SubCore's own
   platform; the §7 linking exception is therefore irrelevant to us and we avoid propagating
   `THIRD_PARTY.md` conditions. If a future app ever needs `libfm1_engine.a`, that app leaves
   this catalog's "open" guarantee and requires explicit owner sign-off (out of scope v1).
3. **Site + tools code**: **GPL-3.0-only** for everything under `site/` (except vendored
   components, which keep their upstream licences byte-for-byte) and `tools/` glue. Owner
   policy wave 2026-12-23 supersedes the former MIT choice — "open for all"; the governance
   clause lives in root LICENSING.md (no closed-source code is accepted into any SubFM
   tree). Exception: `tools/fm1_install.py` is vendored GPL-3.0-only from SubCore — keep its
   header and license; it stays a separate file.
4. **Data, not code**: `catalog.json` (selection/compilation) may be published **CC BY 4.0**
   (precedent: the Firmware Hub licenses its catalog compilation CC BY 4.0); individual
   firmware listings keep their own licenses. State this in the catalog header comment key
   (`"data_license": "CC-BY-4.0"`).
5. **Trademarks**: "M-VAVE", "FM-1", "SMK-37", "MKE-P37" belong to their owners; every README
   and page footer carries the SubCore-style disclaimer ("not made or endorsed by…"). Each app
   carries its own logo (SubCore rule); the designburg signet is NOT reused.
6. Root `LICENSING.md` maintains the vendored-component register: SubCore lineage, m-flasher
   web (MIT, commit), Terminus font (OFL, via SubCore), gitee SDK (Apache-2.0, build-time
   only), Fukiai/MIT fonts if any site iconography borrows them (avoid; use own SVG).

## 11. Branch & release workflow

- **Branches**: `main` (protected: PR + green CI required; no direct pushes except the
  catalog bot commit path in §7.1), short-lived `feat/*`, `fix/*`, `app/<id>/*` branches.
- **SubCore bumps**: PR titled `subcore: bump to <tag>` changing only the submodule pointer +
  a line in `LICENSING.md`/changelog noting what moved. Every app's `min_subcore` in
  `app.json` is reviewed in the same PR if behavior-affecting.
- **App releases**: tag `<appid>-vX.Y.Z` on `main` → `app-release.yml` (§7.1) builds, tests,
  attests, publishes the GitHub release, then `catalog.yml` regenerates the catalog. Version
  in `app.json` is bumped in the same PR that prepares the release (single source of truth).
- **Identity discipline**: each app owns one `FM-1_9NN` identity prefix family (TWOOP =
  `94N`); new apps pick unused numbers and record the claim in `docs/IDENTITIES.md` (the
  community has no registry — MAKE-IT-YOURS.md says "look at the hub and ask"; we at least
  keep an in-repo ledger and cross-check thefirmwarehub.com catalog at release time).
- **Hotfixes**: patch tag `<appid>-vX.Y.(Z+1)`; never re-tag or overwrite a published release
  (immutability is a catalog guarantee).
- **Pages**: deploys from `main` only; `/flasher/` updates ride the same deploy (no separate
  channel in v1).

## 12. Risks & mitigations (consolidated)

| # | Risk | Severity | Mitigation (owner of mitigation) |
| --- | --- | --- | --- |
| R1 | JieLi toolchain source (`pkgman.jieliapp.com`) unavailable/changed | High | Cache + first-run SHA pinning (§7.3); local-build fallback (§7.4.1); optional self-hosted runner (§7.4.3) |
| R2 | gitee SDK clone flaky/blocked from CI IPs | Med | 3× retry (existing pattern), cache, pinned 3-file SHA assertion; fallback: pre-seeded cache artifact in repo releases |
| R3 | WebMIDI is Chromium-only; Firefox/Safari/mobile users stranded | Med (UX) | Feature detection + explicit fallback UI (desktop installer, m-flasher desktop, rescue page); never imply universal support |
| R4 | 1 MiB flash constraints: app ≤ ~568 KB code budget; big apps (samples/songs) hit slots/store limits; newer units' UC25HQ80 flash chip reportedly incompatible with some community firmwares | Med | SubCore budgets enforce at build time (fail early); catalog `notes` field + rescue page carry the chip caveat; host tests catch regressions before hardware |
| R5 | Identity collisions (`FM-1_9NN`) with other community firmwares confuse installers/hub | Med | `docs/IDENTITIES.md` ledger + hub-catalog cross-check step in release PR checklist |
| R6 | Catalog drift (stale sha256/version vs releases) | Low | Daily reconcile cron + release-triggered regeneration; validator rejects zeroed hashes |
| R7 | Vendored flasher diverges from upstream (unreviewable forks) | Low | `VENDORED.md` exhaustive diff list; upstream pull requests preferred; re-vendor procedure documented |
| R8 | GitHub Pages rate/size limits if mirroring many packages | Low | Packages are ~600–700 KB; Pages soft limits far above; §7.4.2 mirror escape hatch |
| R9 | GPL compliance slip (missing source pointers on releases) | Med | Release checklist + CI step asserting release notes contain source links (stretch: automated check in `make_catalog.py`) |

## 13. Acceptance criteria (numbered — final audit uses this list)

Each criterion is checkable by reading the repo/CI output; "AC-n" references in HANDOFF.md
map here.

1. **AC-1** `SubFM-1` contains exactly the tree in §3 (no stray paths; `git ls-files` matches, modulo images/assets added under declared dirs).
2. **AC-2** `firmware/subcore` is a git submodule pointing at `subsubl/fm-1-subcore`, pinned to a tag (≥ `subcore-v0.1`); `git submodule status` shows the pinned commit; cloning with `--recurse-submodules` yields a buildable tree.
3. **AC-3** `python3 tools/build_app.py twoop` on a machine meeting §5.1 produces `build/twoop.fwsc` whose SHA-256 matches `build/twoop.fwsc.sha256`, and the package installs on a real FM-1 via the normal M-VAVE update route (bench test recorded in the release notes).
4. **AC-4** `python3 tools/build_app.py twoop --release X.Y` produces `build/twoop-X.Y.fwsc` carrying identity `FM-1_94Y` per `app.json` (verified by `--info` on device or by package inspection).
5. **AC-5** `tools/new_app.py scaffold demo` creates a passing skeleton app: `build_app.py demo` succeeds and `demo.fwsc` installs (demo app may be removed afterwards, but the scaffolder and its docs stay).
6. **AC-6** Host verification works without hardware: `build_app.py twoop --host-tests` emits WAV + screen PNG(s); PNGs are committed/referenced for the site card.
7. **AC-7** `site/catalog.json` validates against the §6 schema (`tools/validate_catalog.py` exits 0), contains ≥ 1 entry with real (non-placeholder) `sha256`/`size_bytes`/`artifact.url` reachable by HTTP 200, and `min_subcore` naming a real SubCore tag/commit.
8. **AC-8** A tagged release (`twoop-v<ver>`) causes: GitHub release with `.fwsc` + `SHA256SUMS` attached; provenance attestation present; `catalog.yml` commit updating `site/catalog.json` with the new entry; Pages redeploy showing the new version on `/` and `/app/twoop/`.
9. **AC-9** CI runs on `ubuntu-latest` with toolchain+SDK caching per §7.1; a forced cache-miss run still succeeds (retry logic works); a corrupted-SDK run fails with the pinned-hash error (negative test recorded once).
10. **AC-10** `/flasher/` loads on Chrome/Edge desktop over HTTPS, lists catalog entries, refuses to install on sha256 mismatch (deliberately corrupted copy test), and offers the documented desktop fallbacks when `navigator.requestMIDIAccess` is absent.
11. **AC-11** Vendored flasher carries: upstream MIT LICENSE, `VENDORED.md` with commit SHA + modification list, footer attribution; `node --test site/flasher/test/*.test.mjs` passes on the vendored copy.
12. **AC-12** `/rescue/` page exists, states backup-first norm, describes the OCT- power-on USB-rescue route, and mentions the UC25HQ80 newer-flash-chip caveat with a link to community reports.
13. **AC-13** Licensing: root `LICENSE` (GPL-3.0-only), `LICENSING.md` with lineage table + vendored register + trademark disclaimers; every app release's notes link complete corresponding source (app dir + pinned submodule commit); no M-VAVE binary-SDK artifact anywhere in the tree (`git ls-files | grep -i 'libfm1_engine\|THIRD_PARTY'` empty).
14. **AC-14** `catalog.json` exposes `data_license: CC-BY-4.0` and per-entry licenses; `docs/CATALOG.md` shows a working `curl | jq` consumption example and states the CORS/mirror policy.
15. **AC-15** External-developer path documented and rehearsed once: clone `fm-1-subcore` standalone, build its reference engine via its own `build.sh`, and follow `docs/ADDING-AN-APP.md` to land an app in `SubFM-1/apps/` via PR (recorded as an issue/PR trail).
16. **AC-16** Lighthouse ≥ 90 (performance + accessibility) on `/`; landing page works with JavaScript disabled except the flasher section (cards render server-side-static or degrade with a clear message).
17. **AC-17** `README.md` states: goals, quick start (clone w/ submodules → build → install), WebMIDI browser support limits, license summary, lineage credits, disclaimer.
18. **AC-18** No fabricated data anywhere: every sha256/size/version in catalog + docs came from actual build output or release API responses (audit spot-checks three values end-to-end).

---

*End of specification. Amendments require a PR editing this file with a rationale block.*

---

## Addendum — tree ratifications, single-source-of-truth decision & errata
### (ratified 2026-12-23 by owner/orchestrator)

> Appended in response to the independent verification report
> (`SubFM-1-verify/VERIFICATION-REPORT.md`, defects M6/M7/C5). This addendum is
> strictly ADDITIVE: nothing in §§1–13 above was rewritten, edited or deleted.
> Future changes to ratified paths follow the same rule as always — a PR editing
> this file with a rationale block.

### A. Paths ratified beyond the §3 tree

**A.1 — delivered extras (ratified here):**

| Path | One-line justification |
|------|------------------------|
| `spec/` | home of this SPEC; the directory also holds a `HANDOFF.md` mirror — see decision B below |
| `research/` | `ecosystem-recon.md` + `technical-deep-dive.md`: the research trail behind decisions D1–D7 and the identity course-correction; kept for auditability, never deployed |
| `tests/` | `test_validator.py` + `fixtures/`: the unit suite for `tools/validate_catalog.py` sanctioned by HANDOFF T5; every fixture is obviously fake and documented as such (fixtures README) |
| `site/data/` | `bootloader-fm1.boot`, `bootloader-smk37.boot` + upstream `NOTICE.md` + `SUBFM1-NOTE.md`: the m-bootloader v3.1 (MIT) fixture set for flasher tests; hashes independently verified byte-identical against the upstream release SHA256SUMS; the deviation is flagged in-repo (`SUBFM1-NOTE.md`) and owner-signed per mission context; nothing loads these files at runtime |
| `docs/VERIFY-EVIDENCE.md` | the executed negative-test / audit / rehearsal evidence record AC-9 requires (commands + verbatim outputs + exit codes); created by the verify-minors work order |

**A.2 — paths other SPEC sections already mandate but the §3 tree omits
(ratified here so §3 stops contradicting §6/§9/§11):**

| Path | Mandated by |
|------|-------------|
| `docs/IDENTITIES.md` | §11 — the identity ledger (claims, evidence, collision-gate usage) |
| `docs/catalog.schema.json` | §6 — the JSON Schema `make_catalog.py`/CI validate against |
| `site/flasher/LICENSE` | §9 — vendoring hygiene: upstream MIT license beside the vendored code |
| `apps/twoop/screen.png`, `apps/twoop/scripts/hello.txt` | AC-1's assets-under-a-declared-app-dir clause; host-render evidence feeding the site card (§8/AC-6) |

No §3 path was removed by this addendum; the tree above stands as written, with
these paths added to it.

### B. Single-source-of-truth decision: HANDOFF.md

Three copies of `HANDOFF.md` exist and are byte-identical
(sha256 `a3250c0010875e3ee1ec3728446fa4bd4c63c391ef80f2879843a07b2027fa07`,
verified 2026-12-23):

1. **repo-root `HANDOFF.md` — CANONICAL.** This is where §3's tree places it and
   where every in-repo reference resolves.
2. `spec/HANDOFF.md` — a redundant in-repo mirror introduced while seeding the
   master documents. **Recommendation: delete it in a future owner-approved
   cleanup PR.** It is NOT deleted here: this addendum deletes nothing, and a
   deletion deserves its own reviewable change.
3. `~/workspace/SubFM-1/HANDOFF.md` (outside the repo) — the drafting master
   used during execution. **Demoted to convenience mirror:** edits go to the
   repo-root copy via PR first; the workspace copy is refreshed FROM the repo,
   never the reverse.

Rule of thumb: *the repository root copy is the only authoritative HANDOFF;
mirrors are downstream.*

### C. Errata & supersessions (text above unchanged; these clarify intent)

- **AC-5 erratum.** The literal command `tools/new_app.py scaffold demo` cannot
  work as written: the scaffolder requires the identity root. True invocation:
  `python3 tools/new_app.py scaffold demo --identity FM-1_NN` where NN is an
  UNUSED two-digit root (check first with
  `python3 tools/make_catalog.py --check-identities FM-1_NN0 … FM-1_NN9`).
  `new_app.py` now exits 2 printing exactly this guidance when the flag is
  omitted (commit `5f3e627`); AC-5's substance — the skeleton builds and
  installs once its metadata placeholders are filled — is unchanged.
- **Identity examples superseded.** §6's worked example and AC-4's `FM-1_941` /
  `FM-1_94Y` predate the owner-directed course-correction: the `FM-1_94x` block
  is taken on the live hub catalog (sloopDX, Bytemania; named claimants and
  evidence in `docs/IDENTITIES.md`). The shipped family is `FM-1_65x`
  (TWOOP releases as `FM-1_651`). AC-4's operative clause — identity per
  `app.json` — is unchanged and holds.
- **§7.1 build delegation superseded.** Delivery delegates the actual build to
  the reviewed, attested `zvenson/fm1-build@v1` reusable workflow (recorded pin
  `5ba8c359b1744cc53c4530b15eff52d0d5c1255b` + a drift-alert job) instead of
  running §7.1's steps inline; adds three jobs beyond spec (identity collision
  gate, builder-pin drift alert, T1b upstream-reachability probe). Functional
  requirements are unchanged; the reusable-workflow input boundary is audited
  in `docs/VERIFY-EVIDENCE.md` §1.
- **Catalog schema extensions.** `play_url` / `sim_url` / `emulator_fallback`
  are optional entry fields legal under §6's `additionalProperties: true`;
  `docs/catalog.schema.json` documents them. The §6 required-set is unchanged.

*End of addendum.*
