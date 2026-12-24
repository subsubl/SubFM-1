# SubFM-1

**Community firmware hub + open web flasher for the M-VAVE FM-1.**

One monorepo where every app firmware builds on the same [SubCore](https://github.com/subsubl/fm-1-subcore) base, any app produces an installable `.fwsc` package, and every release lands in a machine-readable catalog (`site/catalog.json`) with SHA-256 provenance — consumable by humans on the Pages hub and by other tools/hubs mechanically.

> **Status:** the repository is young. The site, catalog schema, validator and vendored web flasher are here now; the CI build spine (workflows, `build_app.py`, catalog emitter) lives alongside on the systems side. Entries appear in the catalog automatically when CI publishes a tagged release, with SHA-256 provenance taken from the build output — the hub lists released builds only, never placeholders or unreleased work.

## What's in the box

| Path | What it is |
| --- | --- |
| [`apps/`](apps/) | One directory per app: `app.json` identity, `src/app.c` engine, own logo. The only place an app lives. |
| `firmware/subcore` | Git submodule → `subsubl/fm-1-subcore`, pinned to a tagged release. Every app overlays onto it at build time. |
| [`web/`](web/) | The GitHub Pages hub: Nuxt 4 + Vue 3 + Tailwind static export (`pnpm generate` → `pnpm assemble` → `web/dist-site/`, deployed by `.github/workflows/pages.yml`). One design system, template-driven app shells derived from the catalog, vendored runtimes mounted byte-intact (`site/emu` → `/emu/`, `site/flasher` → `/flasher-core/`). |
| [`site/`](site/) | Pipeline-side hub data: `catalog.json` (generated + validated by `tools/`, committed by the Catalog bot), the vendored flasher (`site/flasher/`) and player runtime (`site/emu/`) sources, attribution fixtures (`site/data/`). Not uploaded directly any more — the workflow assembles them into the deploy artifact. |
| [`tools/`](tools/) | Overlay builder, image→RGB565 asset converter (`img2subcore.py`), scaffolder, catalog maker/validator, desktop fallback installer. |
| [`docs/`](docs/) | Building, adding an app (incl. the optional `asset_budget` ceilings), the catalog contract, rescue guidance, the preview loop, the catalog JSON Schema. |
| [`tests/fixtures/`](tests/fixtures/) | Hand-made fixture catalogs for the validator. Fixture data is obviously fake and never presented as real. |

## Quick start (developer)

```sh
git clone --recurse-submodules https://github.com/subsubl/SubFM-1
cd SubFM-1
# one-time prerequisites (full list: docs/BUILDING.md):
pip3 install Pillow
sh firmware/subcore/tools/get_toolchain.sh            # JieLi toolchain → ~/.jieli/toolchain
git clone --depth 1 --branch AC79NN_SDK_V1.2.1_2023-12-13 \
    https://gitee.com/Jieli-Tech/fw-AC79_AIoT_SDK.git ~/fw-AC79_AIoT_SDK
python3 tools/build_app.py twoop                      # dev build → build/twoop.fwsc (+ .sha256)
```

Builds need Linux x86-64 (or Docker on macOS/Windows — see `docs/BUILDING.md`). Then install over USB with `python3 tools/fm1_install.py build/twoop.fwsc`, or use the web flasher below.

**External developers:** you don't have to live in this monorepo. Take `fm-1-subcore` alone (it is template-ready), build your engine the same way, and contribute it back as `apps/<your-app>/` — the path is documented in [`docs/ADDING-AN-APP.md`](docs/ADDING-AN-APP.md).

## The hub & the web flasher

The site at `https://subsubl.github.io/SubFM-1/` (built from [`web/`](web/) by CI — Nuxt 4 static export assembled with the byte-intact vendored mounts from `site/`) lists apps from `catalog.json`, verifies every package's SHA-256 before anything is written to a device, and embeds an open-source browser flasher.

**Flasher: [M-Flasher web edition](https://github.com/jvitkauskas/m-flasher) by Julius Vitkauskas (MIT), vendored at a pinned commit and modified by SubFM-1** (catalog picker, SHA-256 pre-install verification of catalog entries, `?fw=<id>` deep links). Every upstream safety guard is preserved; see [`site/flasher/VENDORED.md`](site/flasher/VENDORED.md).

### Browser support — read this before blaming the cable

Web MIDI works in **Chromium-based desktop browsers** (Chrome, Edge, and Brave/Opera class) on Windows, macOS and Linux, served over HTTPS or from `localhost`. **There is no Firefox or Safari support, and no mobile support.** If your browser lacks `navigator.requestMIDIAccess`, the flasher says so and points you at the desktop fallbacks:

- `tools/fm1_install.py` (vendored from SubCore, GPL-3.0-only) — desktop USB installer
- [M-Flasher on a computer](https://github.com/jvitkauskas/m-flasher) — desktop app, also the route for a unit that won't start
- [the hub's rescue guide](https://subsubl.github.io/SubFM-1/rescue/) (`web/app/pages/rescue.vue`, mirroring [`docs/RESCUE.md`](docs/RESCUE.md)) — backup & unbrick guidance, including the OCT- power-on USB-rescue route

### Playing without hardware (two tiers)

Every app can also be **run fully in your browser**, like the Firmware Hub does — no synth on the desk:

1. **Per-app sim (`play_url` / `sim_url` in the catalog):** a browser-playable link per app; our own WASM sims (built from the same C sources by CI, OberVave-pattern) land here as `sim_url` fields once the sim workstream ships. Cards show **▶ Play in browser** whenever either field exists.
2. **Full-image emulation (self-hosted player):** every app card and detail page offers **▶ Play in browser** through SubFM-1's own self-hosted player (`/play/?fw=<id>`, `web/app/pages/play.vue`) — the actual `.fwsc` image running under chip-level emulation, fetched same-origin from our SHA-256-verified mirror. The player runtime is [fm1-emu](https://github.com/joakimeriksson/fm1-emu) (MIT © Joakim Eriksson), **vendored byte-for-byte** from upstream's CI build of a pinned commit at [`site/emu/`](site/emu/VENDORED.md) (zero modifications; provenance + licence recorded there and in [`LICENSING.md`](LICENSING.md)); our chassis, catalog resolution and credits are SubFM-1's. Apps may opt out with `"emulator_fallback": false`.

The web flasher and the browser player are complementary: the flasher **writes to a real device** (SHA-256-checked, backup first); the player **runs the image in the browser**.

## The catalog

`site/catalog.json` is the manifest: one entry per released app with id, version, author, SPDX licence, tags, artifact URL + SHA-256 + size, device identity string, minimum SubCore pin, source link and channel. Schema: [`docs/catalog.schema.json`](docs/catalog.schema.json); consumption examples (`curl | jq`): [`docs/CATALOG.md`](docs/CATALOG.md). The compilation is published CC BY 4.0 (`"data_license"` header key); each firmware keeps its own licence. Packages are mirrored under `site/fw/` at deploy time because browsers are often blocked from fetching GitHub release assets cross-origin — the mirror is listed first, and the SHA-256 covers whichever copy you fetch.

Validate any catalog (CI does this too):

```sh
python3 tools/validate_catalog.py site/catalog.json
```

The validator rejects placeholder data: all-zeroes SHA-256, zero sizes, malformed identities. Fixtures under `tests/fixtures/` exercise both pass and fail paths with obviously fake values.

## First app: TWOOP

**Two-operator FM, eight voices — the smallest thing that makes FM on an FM-1.** Four knobs, no menus, nothing saved between power-offs; host-testable without hardware (`tests/run_host.sh`). Details live on its hub page ([`/app/twoop/`](https://subsubl.github.io/SubFM-1/app/twoop/), template-driven from the catalog); v0.1 is released and listed in the catalog. Identity family: `FM-1_65x` (dev `FM-1_650`, releases `FM-1_651`–`FM-1_659`; see [`docs/IDENTITIES.md`](docs/IDENTITIES.md)).

## Licensing

- **Apps & firmware:** GPL-3.0-only (every app derives from SubCore; releases must ship or point to complete corresponding source — app dir + pinned SubCore commit).
- **Site & tools glue:** GPL-3.0-only as well — owner policy (2026-12-23) puts all own code in every SubFM tree under the GPL, open for all. Exceptions kept separate: the vendored flasher stays upstream-MIT (© Julius Vitkauskas), the vendored player runtime stays upstream-MIT (© Joakim Eriksson), and `tools/fm1_install.py` stays GPL-3.0-only vendored from SubCore. No closed-source code is accepted into any SubFM tree.
- **Catalog compilation (`site/catalog.json`):** data, CC BY 4.0. Individual listings keep their own licences.
- Full attribution, the vendored-component register and trademark notices: [`LICENSING.md`](LICENSING.md). Every open-source project we took parts from — code, patterns or conventions — is credited, warmly and at project level, in [`docs/CREDITS.md`](docs/CREDITS.md). Root [`LICENSE`](LICENSE) is the full GPL-3.0-only text.

No M-VAVE binary SDK component is linked anywhere in this repo.

## Lineage (credits kept visible everywhere)

Felucca — Leo Kuroshita / Hügelton Instruments · SLOOP — isod89 · OberVave — zvenson · Dinghy — wav0902/zvenson · SMK-37 board layer — M. Geisler (genkigenki) · loader-screen idea — Skiff/illuminus5 · TWOOP — Prometheus lab. Terminus font: SIL OFL 1.1. JieLi AC79 SDK: Apache-2.0, consumed at build time only, never stored here. Verbatim tables: [`LICENSING.md`](LICENSING.md).

## Disclaimer

SubFM-1 is a community project. **"M-VAVE", "FM-1", "SMK-37" and "MKE-P37" belong to their owners; this project is not made or endorsed by them.** Installing firmware is at your own risk: always back up first, and read [the hub's rescue guide](https://subsubl.github.io/SubFM-1/rescue/) before you flash anything.