# Adding an app to SubFM-1

Two paths, same skills. Path A is for developers outside this repo (standalone
template repo); Path B lands an app IN SubFM-1. Seeded from SubCore's
`docs/MAKE-IT-YOURS.md` (c) zvenson et al., GPL-3.0-only — read it too; it covers
fork etiquette the monorepo path inherits.

## The model

An app is **one C file** laid over the pinned SubCore base: it supplies
`app_audio(int32_t *out, uint32_t n)` (audio ISR, stereo Q15 frames) and
`app_main(void)` (never returns; calls `platform_poll()` every few ms), and
`#include "platform.c"` once after defining `APP_NAME`. Everything else —
display, USB-MIDI/audio, storage, the update loader, the installer protocol —
comes from SubCore. Rules that will get your build rejected by SubCore's
checks: integer-only math (no FPU, no libgcc, no 64-bit division), `-Os`
(enforced; `-O2` babbles on USB-MIDI IN), register access only through `hal/`,
budgets: code ≤ 568 KB, RAM ≤ 96 KB, pool ≤ 336 KB, stack 24 KB. Full API:
`firmware/subcore/docs/API.md`; rules: `firmware/subcore/docs/RULES.md`.

## Path A — standalone (outside this repo)

    git clone https://github.com/subsubl/fm-1-subcore my-app   # or use it as a GitHub template
    cd my-app && git remote rename origin upstream
    # replace firmware/src/dinghy.c with your engine (keep the @ENGINE_BEGIN/@ENGINE_END
    # region swap disciplined), set PRODUCT/BOARD_PREFIX/DATA_FAMILY/SCREEN_* in tools/build.py,
    # give the fork its OWN STORE_MAGIC in firmware/src/store.h and its OWN logo.
    ./build.sh            # prerequisites: see docs/BUILDING.md

You own releases, identities, and branding outright. Nothing here depends on you.

## Path B — in the monorepo

1. **Prerequisites** once: `docs/BUILDING.md` (toolchain + SDK + Pillow).
2. **Scaffold** (`--identity` is REQUIRED — two digits, an unused family root):

       python3 tools/new_app.py scaffold myapp --identity FM-1_NN

   Omitting `--identity` fails with exit 2 and prints this exact usage (the tool
   teaches the fix rather than dumping bare argparse text). Creates `apps/myapp/`
   (app.json, src/app.c stub, README.md, placeholder
   logo.svg, scripts/hello.txt). Replace the stub engine and the placeholder
   logo with your own mark — SubCore rule: every fork/app carries its OWN logo;
   the designburg signet is not reused.
3. **Claim the identity** BEFORE any release tag:

       python3 tools/make_catalog.py --check-identities FM-1_NN0 FM-1_NN1 ... FM-1_NN9

   All shippable minors must come back FREE (exit 0), then add your row to
   `docs/IDENTITIES.md` (family, prefix, date, evidence) in the same PR. CI
   re-runs this check on every release and **fails closed** on a collision.
   Only minors 0–9 exist (SubCore's single-digit rule): if your roadmap passes
   0.9, claim an extended-form id via a SPEC §6 amendment first.
4. **Fill `apps/myapp/app.json`** — the ONLY place your metadata lives (identity
   fields, author, license, description, tags, min_subcore, channel). Missing or
   placeholder fields are a hard error; there are no silent defaults.
5. **Build & render** (no hardware needed):

       python3 tools/build_app.py myapp --host-tests

   Produces `build/myapp.fwsc` (+ `.sha256`, + `build/myapp/firmware.json`
   manifest) and WAV/screen-PNG renders in `build/host/myapp/`. Attach the best
   screen PNG to your PR (rename e.g. `apps/myapp/screen.png` — images under a
   declared app dir are part of the tree) and paste the sha256 in the PR body.
6. **PR**: branch `app/myapp/*`, title `app: add myapp`. The CI gate builds your
   app in dev mode + host tests + the identity collision check; no release side
   effects. Review: working engine (host render attached), honest metadata,
   GPL-3.0-only (apps deriving from SubCore are GPL — SPEC §10), credits line
   in app.json pointing at LICENSING.md lineage.
7. **Release** (after merge): bump `version` in app.json in the release PR, tag
   `myapp-vX.Y` on main → `.github/workflows/app-release.yml` builds through the
   shared attested builder (zvenson/fm1-build@v1), publishes a draft release
   (`.fwsc` + `SHA256SUMS` + `firmware.json` + screens), verifies checksums and
   the provenance attestation, then publishes. `catalog.yml` regenerates
   `site/catalog.json` with the real sha256 — entries appear only when a release
   exists. Until you have bench-verified on real hardware, keep
   `"channel": "beta"` (owner decision 2026-12-23) — the catalog and flasher
   label it honestly.

## Hardware bench (owner window, HANDOFF Q1)

Install on a real FM-1 via the web flasher or `tools/fm1_install.py`, record the
result in the release notes, and only then flip `channel` to `stable`. Newer
units carry a UC25HQ80 flash chip with community-reported compatibility caveats
(`docs/RESCUE.md`).

## Licensing quick reference (SPEC §10)

- Apps deriving from SubCore: **GPL-3.0-only**, complete corresponding source
  shipped/linked on every release (app dir + pinned submodule satisfy this).
- Never link M-VAVE's binary SDK (`libfm1_engine.a`); SubFM-1 apps build purely
  on SubCore's own platform.
- Site/tools glue: MIT (except vendored `tools/fm1_install.py`, GPL-3.0-only,
  header kept). Catalog compilation data: CC-BY-4.0.
- "M-VAVE", "FM-1", "SMK-37", "MKE-P37" are their owners' marks; every README
  and page footer carries the not-affiliated disclaimer.