# Vendored: m-flasher web edition

| | |
| --- | --- |
| Upstream | [jvitkauskas/m-flasher](https://github.com/jvitkauskas/m-flasher) — `web/` directory (static WebMIDI flasher page) |
| Pinned commit | [`018e3de02f7395f576a5b49f183102e045d09535`](https://github.com/jvitkauskas/m-flasher/tree/018e3de02f7395f576a5b49f183102e045d09535) — “Merge pull request #104 from jvitkauskas/release-0.13.0”, 2026-12-20 |
| Vendored | 2026-12-23 (SubFM-1 task T7) |
| Licence | MIT, Copyright (c) 2026 Julius Vitkauskas — full text kept verbatim at [`LICENSE`](LICENSE); every upstream file keeps its `SPDX-License-Identifier: MIT` header |
| Attribution line (required on the page) | “Flasher: M-Flasher web edition by Julius Vitkauskas (MIT), modified by SubFM-1” — present in the footer of [`index.html`](index.html) |

## What was copied

The complete upstream `web/` tree **except** `web/README.md`, which was intentionally left out:
its “How it works” / “What it won’t do” / tested-firmware notes are quoted where users need them
—[`docs/RESCUE.md`](../../docs/RESCUE.md) quotes the known limits verbatim rather than letting
anyone rediscover them — and the page itself keeps upstream’s own “What this page can and can’t do”
details block unmodified. Everything else is byte-identical to the pinned commit unless listed
below:

- `index.html`, `app.js`, `style.css`
- `lib/{assets,firmware,formats,protocol,unit}.js`
- `assets/` — m-bootloader release `.fwsc` packages + `manifest.json` (hashes intact; the page
  re-checks them on every load per upstream behaviour)
- `test/` — `*.test.mjs` + `firmware.tsv`, runnable with `node --test test/*.test.mjs`

## Modifications (exhaustive — SPEC §9 rule: we may add UI, never remove a guard)

### New file

1. **`lib/catalog.js`** (SubFM-1, GPL-3.0-only — relabelled in the 2026-12-23 licensing wave; every upstream file and its SPDX header untouched) — SubFM-1 catalog loading (`../catalog.json` two levels up),
   mirror-first artifact URL selection (`artifact.urls` then `artifact.url`, deduplicated), and
   `fetchVerifiedBytes()`: fetch → SHA-256 via WebCrypto → compare against the catalog entry’s
   `sha256`; placeholder/all-zeroes hashes are refused outright; a mismatch across every listed URL
   throws naming each attempt and returns nothing. Nothing here talks to a device.

### New directory outside `web/`: `site/data/` (flagged deviation, test fixtures only)

2. Upstream’s own test “the manifest names each package by its hash…” resolves
   `../../data/bootloader-{fm1,smk37}.boot` — files that live in the upstream repo’s `data/`
   directory, outside `web/`. To keep the vendored tests **byte-identical and passing** (AC-11)
   without editing upstream, this repo reproduces the minimal sibling layout:
   `site/data/{bootloader-fm1.boot, bootloader-smk37.boot, NOTICE.md}` copied verbatim from the
   pinned commit. Provenance verified independently on 2026-12-23: both files are byte-identical
   (SHA-256 `9e6dd8b8…33393` / `01ff8ec6…37bb7`) to the m-bootloader **v3.1** release assets
   `fm1-uboot.boot` / `smk37-uboot.boot` per that release’s published SHA256SUMS. They are test
   fixtures — no runtime code loads them. Full details: [`site/data/SUBFM1-NOTE.md`](../data/SUBFM1-NOTE.md).
   This path is not in SPEC §3’s tree; it is flagged in the PR for sign-off or a SPEC amendment.

### `app.js` — additions only; every line above the marked block is upstream, unmodified

2. One import line for `lib/catalog.js` (top of file).
3. Appended block `// ==== SubFM-1 additions ====`: catalog section wiring (`initCatalog()`),
   `?fw=<id>` deep-link preselection, install gating (`catalogInstallGate()`), and
   `installFromCatalog()`. **Guard preservation:** catalog installs are handed to the *same*
   upstream code paths a local file would take — `installOnLoader(bytes)` when the unit is in its
   update loader, otherwise `applyPlan(planFirmware(session(), bytes))` — so upstream’s model
   checks, chip-key decryption refusals, factory-range overlaps, erase ordering, backup-first
   saving and confirm dialogs all still apply unchanged. A `MutationObserver` on `#action-list`
   keeps the catalog button’s enabled state in sync with upstream `render()`; no upstream function
   was edited, wrapped or overridden.
   - **NEW-1 fix (Talos final audit 2026-12-23, cosmetic):** the `?fw=<id>` deep-link
     confirmation used to be written straight to `#catalog-status` by `initCatalog()` and then
     overwritten by the trailing `refreshCatalogButtons()` call ("Connect the unit first." when
     no device is connected). The confirmation is now stored in a module-local `deepLinkNote`
     and *composed* with the gate warning inside `refreshCatalogButtons()` (both messages, one
     line), surviving every re-render until the user changes the picker manually (which clears
     it) or the gate opens. Rendering stays `textContent`-only (XSS-safe); the install gate,
     button-disable logic and all upstream guards are untouched. Verified in headless Chromium
     against a local copy of this directory: `?fw=twoop` with no MIDI device now reads
     "Deep link: TWOOP v0.1 preselected. Connect the unit first."; plain `/flasher/` behaviour
     unchanged; `node --test test/*.test.mjs` still 21 pass / 0 fail / 11 skipped.

### `index.html` — additive sections + one replaced paragraph

4. New `<section id="catalog" hidden>` picker (select, detail `<dl>`, install button, status line),
   shown only when `catalog.json` loads successfully; hidden-and-inert otherwise, leaving upstream
   flows untouched.
5. New `<footer class="subfm-footer">` with the required attribution + trademark disclaimer +
   rescue-guide link, plus a second paragraph naming the complementary Tier-2 route: the flasher
   writes to real devices, while each app’s pages open SubFM-1’s **self-hosted browser player**
   (`../play/`) — built on the fm1-emu runtime **vendored** at [`site/emu/`](../emu/VENDORED.md)
   (MIT © Joakim Eriksson), serving its verified package URL. (Owner directive 2026-12-23;
   supersedes this footer’s earlier “linked, never vendored” wording that deep-linked upstream’s
   `?package=&name=&embed=1` hook — contract re-verified against the vendored pin.)
6. The `#unsupported` section’s single paragraph was **replaced** (text only, structure kept):
   upstream said “Chrome, Edge, Brave or Firefox on a computer or Android… MIDIWeb on iOS”;
   SubFM-1 states the honest support matrix instead (Chromium-based desktop browsers only; no
   Firefox/Safari/mobile) and names the documented fallbacks (`tools/fm1_install.py`,
   M-Flasher desktop, rescue guide). Rationale: SPEC §9 “Browser-support honesty”. No detection
   logic changed — the `if (!navigator.requestMIDIAccess)` feature-detect in `app.js` is upstream’s,
   untouched.

### `style.css` — appended block only

7. Styles for `#catalog-status`, the catalog `<dl>`, and `.subfm-footer`. No upstream rule changed.

### Not modified (deliberately)

- `lib/protocol.js` — the `ALLOWED` command whitelist is upstream’s safety core; untouched.
- `lib/assets.js` — manifest sha256 checking of stage/bootloader packages; untouched.
- `lib/unit.js`, `lib/formats.js`, `lib/firmware.js` — untouched.
- `assets/*` — packages and `manifest.json` byte-identical to the pinned commit.
- `test/*` — upstream tests, untouched; they pass against the vendored copy (see below).

## Running the tests

```sh
node --test test/*.test.mjs     # from site/flasher/
```

Some upstream tests skip without `FLASHER_TEST_DATA=<dir with real .fwsc files>`; that is upstream
behaviour, not a SubFM-1 regression. The one test that needs the desktop-bundled bootloader files
resolves them at `../data/` — see modification #2 above; with `site/data/` present the vendored
suite runs green. Verified result of this exact command against the vendored copy at the pinned
commit (Node v22.24.0, 2026-12-23): **32 tests, 21 pass, 0 fail, 11 skipped** — identical to the
same command run in the pristine upstream checkout.

## Re-vendoring procedure

1. Fetch the new upstream commit; diff `web/` against this directory.
2. Re-apply the numbered modifications above (they are additive; conflicts should be rare).
3. Update the pinned-commit table at the top of this file and the register row in root
   [`LICENSING.md`](../../LICENSING.md).
4. Run `node --test test/*.test.mjs`; if upstream bumped `assets/`, re-verify `manifest.json`
   hashes match the packages (upstream tests check this too).
5. Prefer sending general improvements upstream as PRs (SPEC R7); keep SubFM-1-specific wiring
   (catalog/deep-link/attribution) here.