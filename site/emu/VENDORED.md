# Vendored: fm1-emu web player (deployed build)

| | |
| --- | --- |
| Upstream | [joakimeriksson/fm1-emu](https://github.com/joakimeriksson/fm1-emu) — "Emulator for the M-VAVE FM-1 pocket synth: runs its firmwares unchanged in the browser and natively" |
| Pinned commit | [`e8efd2af90113f96818f20a825807b8f816643ed`](https://github.com/joakimeriksson/fm1-emu/tree/e8efd2af90113f96818f20a825807b8f816643ed) (master, 2026-12-22, "Merge pull request #313 from jvitkauskas/pi32v2-llvm-trap") |
| Nearest release tag | `v0.6.1` = [`c782d1ea02d02b65b957e5b54378220f407d2886`](https://github.com/joakimeriksson/fm1-emu/tree/c782d1ea02d02b65b957e5b54378220f407d2886) (2026-12-21). The tag→pin compare touches 10 files, **none under `web/`** — the web sources at the pin are identical to the v0.6.1 tag. Releases ship **no** prebuilt web artifacts (native binaries + DAW plugins only), so the vendored set is upstream's own CI-built Pages deployment of that commit, not a hand build. |
| Artifact source | Official GitHub Pages deployment of the pin: workflow run **51151240368** ("Test and deploy", conclusion **success**, head `e8efd2af`, 2026-12-22T20:03Z) → deployment **8770271803**. Files downloaded from `https://joakimeriksson.github.io/fm1-emu/` on 2026-12-23. |
| Licence | MIT, Copyright (c) 2026 Joakim Eriksson — full text kept verbatim at [`LICENSE`](LICENSE) (sha256 `de303af17a9bed9ac5ab105f33ef72b3aa5c658d30132d13609db45f7fc7f257`, identical at the tag and the pin). Bundled headline font Archivo is SIL OFL — its [`fonts/OFL.txt`](fonts/OFL.txt) is kept beside it. |
| Vendored | 2026-12-23 (owner-directed self-hosted-player workstream; supersedes the previous "linked, not vendored" deep-link integration — see root [`LICENSING.md`](../../LICENSING.md)) |
| Modifications | **NONE.** Zero upstream files edited; no `.patch` files needed. All SubFM-1 code lives *outside* this directory: the chassis route ([`site/play/index.html`](../play/index.html)), its glue ([`site/js/play.js`](../js/play.js)), and chassis CSS in [`site/css/site.css`](../css/site.css). |

## What was copied (inventory)

The flat runtime set their `web/build.sh` emits into `_site/`, plus the two
sibling catalog JSONs their `main.js` fetches unconditionally at boot (added
post-E2E 2026-12-23 — see the provenance note under the table), minus the
deliberately excluded siblings below. Raw totals: **5,422,183 B (≈5.17 MiB)**
for the 16 artifact files; the whole directory with `LICENSE` + this file is
recomputed after any edit with `du -sb site/emu` (was ≈5.18 MiB at this revision).

| File | Bytes | sha256 (first 12) | Role |
| --- | ---: | --- | --- |
| `index.html` | 33,974 | `f708a8a35e39` | The player page (its `[data-embed]` mode is what `/play/` iframe-loads) |
| `style.css` | 31,958 | `91d7530854ae` | Upstream player styling (authoritative inside the frame; we never override it) |
| `main.js` | 82,357 | `ea5aae231f77` | Boot/loader/UI controller (`linkedFirmware()` consumes `?package=`/`&name=`/`&embed=1`) |
| `fwsc.js` | 12,788 | `a63a02a72921` | `.fwsc` unpacker + package fetch (8 MiB cap) + Firmware Hub catalog probe |
| `persistence.js` | 8,040 | `2c15655e5e68` | IndexedDB save store (per-package flash saves) |
| `tryout.js` | 3,869 | `732789c6d116` | `?flash=`/`?script=` try-out session support (unused by us) |
| `worklet.js` | 14,489 | `33fabc20a8b8` | AudioWorklet processor "fm1" (loaded via `addModule`; needs a secure context) |
| `jit.js` | 1,819 | `0ed468667f66` | WASM-JIT host side (shipped by their build; the worklet carries its own copy) |
| `panel3d.js` | 13,272 | `b35b03724d9b` | Optional 3D view (dynamic import on the 3D toggle only) |
| `firmwares.json` | 288,095 | `ceb7d4ed6746` | Upstream's 203-firmware catalog (**required** — unguarded boot fetch) |
| `fm1_web.wasm` | 3,938,699 | `d82d6bb172bf` | The emulator core (Rust → wasm32; pi32v2 CPU, screen, audio) |
| `fm1.glb` | 867,536 | `4cbda1f6b5f5` | 3D model for the optional 3D view |
| `fonts/archivo-latin.woff2` | 90,096 | `4c98b9d490d1` | Headline face (SIL OFL; `OFL.txt` kept beside it) |
| `fonts/OFL.txt` | 4,388 | `108b4e57c9c7` | Font licence text |
| `shots/shots.json` | 17,332 | `0016b0ee6f2d` | Metadata for upstream's thumbnail wall — `main.js` fetches it unconditionally at boot (errors try/caught). Vendored so the fetch resolves on our surfaces instead of 404-ing in the console; the `.webp` images themselves stay excluded (wall is `display:none` under `[data-embed]`). |
| `smk37/firmwares.json` | 13,471 | `82c6c82d14bc` | SMK-37 board catalog feeding the FM-1↔SMK-37 twin cross-links — same unconditional-boot-fetch story. The sibling *page* (`smk37/index.html`) stays excluded (out of scope: FM-1 apps). |

**Provenance of the two added JSONs (check 3):** downloaded from the same
deployment as everything above AND compared against the repository blobs at the
pin via the GitHub contents API — byte-identical both ways
(`shots/shots.json` sha256 `0016b0ee6f2d04e8874cd6e17e55b0a12447f29d43874187d92af4e33820138b`;
`smk37/firmwares.json` sha256 `82c6c82d14bcf6ec7702b5742dbeefb10e783c30dd783de2795366e52bad45a3`).
They are plain source files (their build applies no transforms to JSON), so the
repo-blob equality is the stronger proof. Motivation: headless E2E on the `/play/`
chassis showed these two 404s were the only console errors on the route; at
~30.8 kB total they are cheaper to vendor than to explain.

Full sha256 of every file: regenerate with `find site/emu -type f | sort | xargs sha256sum`
after any refresh (procedure below).

## Provenance & equivalence proof (how we know these bytes are upstream's)

Two independent checks were run on 2026-12-23 (method kept so a refresh can re-prove):

1. **Source reproduction.** Fresh shallow clone of upstream at the pin
   (`e8efd2af`), then ran *upstream's own* build transforms over a copy of
   `web/`: `node web/release.mjs <out>/index.html` (version blocks from
   `Cargo.toml` 0.6.1 + `docs/releases/v0.6.1.md`) and
   `node web/stamp.mjs e8efd2a <out>` (the `?v=e8efd2a` cache-bust suffixes on
   every internal reference). Result: **13/13 reproducible files byte-identical**
   (sha256 equality) to the deployed bytes downloaded above. The stamped query
   strings are preserved verbatim in this directory — they are harmless on static
   hosting and keep upstream's mixed-build protection semantics.
2. **CI artifact match.** Downloaded the `github-pages` artifact of run 51151240368
   (the deployment that is live upstream) and compared `fm1_web.wasm`:
   **byte-identical** (`d82d6bb172bf275e89789dadee47adde7afa291c14cd643cd9e59b49ee3830bd`,
   3,938,699 B) to the deployed copy vendored here. The wasm therefore provably
   comes from upstream's CI build of the pin, tested by their pipeline (cargo unit
   tests for `fm1-isa/core/soc/web/map`, browser regression tests with "no test may
   skip", wasm-JIT-vs-interpreter audio byte-equality, and page smoke tests that
   boot a real firmware to audio + screen and sound a MIDI note — all green in that
   run). We did **not** re-run their Rust/cargo suites locally; claims above are
   scoped to what this repo actually executed (equivalence reproduction, our glue
   unit tests, headless boot verification recorded in the PR).

## Deliberate exclusions (and why)

Not vendored, each verified guarded or embed-invisible in `main.js`/`index.html`:

- `shots/*.webp` — the 203-firmware thumbnail wall (multi-MB). Only the
  *metadata* (`shots/shots.json`, vendored above) is needed to satisfy the boot
  fetch; the library/wall sections are `display:none` under `[data-embed]`, so
  no thumbnail is ever requested on a supported surface. Images stay upstream.
- `smk37/index.html`, `smk37/og.png` — the sibling SMK-37 board page (nav-hidden
  under embed; out of scope — this hub is FM-1 apps). Its firmware *list*
  (`smk37/firmwares.json`) is vendored above because `main.js` fetches it at
  boot regardless of visibility.
- `dev/` — developer page. Nav link lives in the header, hidden under `[data-embed]`.
- `fm1-sid/` — FM-1 SID player sibling product. Same: nav-hidden in embed mode.
- `og.png` — social-preview image referenced by an **absolute**
  `joakimeriksson.github.io` URL in their `<meta og:image>`; inert inside an iframe
  and for our own share metadata (the `/play/` route carries its own). Original
  stays upstream.
- `fm1-emu-report.pdf` — their technical report, linked from the guide/footer
  sections hidden under `[data-embed]`. Available upstream.

**Consequence (honest limitation):** opening `site/emu/index.html` *directly*
(full-page mode, not through `/play/`) shows a working emulator and catalog, but a
few nav links dead-end (dev/, smk37/, fm1-sid/, report PDF). That mode is **not a
supported surface** — the supported surfaces are the `/play/` chassis and the
app-page inline embeds, both of which load `index.html?…&embed=1`, where every
excluded reference is hidden or guarded. Upstream's own page remains reachable at
`joakimeriksson.github.io/fm1-emu` for the full experience.

## External runtime dependencies (observed in the artifact set, left unmodified)

1. **Firmware Hub catalog probe** — `fwsc.js` `hubNewcomers()` fetches
   `https://thefirmwarehub.com/` catalog data on boot to list firmwares missing
   from the local catalog. It is raced against a 3 s timeout and every failure is
   caught → the page proceeds without it. We do not use the probe's results
   (embedded view hides the catalog); it is upstream behaviour we inherit, noted
   for transparency.
2. **three.js r0.170.0 from cdn.jsdelivr.net** — imported **only** when a visitor
   clicks the 3D-view toggle (`panel3d.js` dynamic import chain). Core 2D playback
   never touches it; offline, only that optional toggle fails.
3. **The `?package=` URL we hand it** — in production this is our own same-origin
   Pages mirror (`https://subsubl.github.io/SubFM-1/fw/…`, CORS `*` verified);
   nothing else is fetched unless a user browses upstream's catalog in full-page
   mode (hidden in embed mode — the firmware `<select>` is display-none there, so
   author-site downloads cannot trigger from our surfaces).

No analytics/telemetry scripts were observed in the vendored set (the complete
local-reference inventory of `index.html`/`main.js` is enumerated above).

## Storage & privacy note

`persistence.js` writes per-package flash saves to **IndexedDB under our origin**
(`subsubl.github.io` when played from the live site) — browser-local, no server
side, keyed by package hash. Worth stating on the page (done: `/play/` credits
panel).

## Input surface (accessibility documentation)

Computer keyboard: piano row `A W S E D F T G Y H U J K O L P ; '` = C4–F5
(their `PIANO` map), `Z`/`X` octave, `Space` PLAY (Shift+Space variants per board),
arrow keys + `,`/`.` encoder turns, `Escape` unsticks held keys, digits `1`–`8`
analog pads (SMK-37 board only). Optional **Web MIDI IN** (Chrome/Edge/Firefox;
asked for once an input is picked). Touch/pointer on the panel canvas and big
screen. Their in-frame hint bar documents these to the visitor; our chassis
credits panel repeats the essentials.

## Refresh procedure

1. Pick a new upstream tag/commit; confirm its Pages deployment (Actions run
   "Test and deploy", success) and note the run/deployment IDs.
2. Prefer downloading the **deployed bytes** (as done here) — or rebuild from
   source with their `web/build.sh` (needs Rust + `wasm32-unknown-unknown` target
   + node for `release.mjs`/`stamp.mjs`) and re-run the equivalence reproduction
   (step "Provenance" above) so the wasm is still CI-matchable.
3. Re-check the contract surface you rely on: `linkedFirmware()` (https-only
   absolute `?package=` URL, `&name=` label, `&embed=1` device-only view), the
   unguarded boot fetches (`firmwares.json`, `fm1_web.wasm`, module graph), and
   which fetches stay guarded.
4. Update this file: pin table, inventory hashes/sizes, exclusion list, run IDs.
   Update the [`LICENSING.md`](../../LICENSING.md) vendored-register row.
5. Re-run: `node --check` on all SubFM-1 JS, `node --test tests/test_play.mjs`,
   the full suite battery, and the headless `/play/?fw=<id>` boot verification.
6. Never edit files inside `site/emu/` — adaptations belong in the wrapper
   (`site/play/`, `site/js/play.js`, chassis CSS). If an unavoidable patch ever
   arises, it goes in a separate documented `.patch` file listed here, mirroring
   the m-flasher vendoring rules.
