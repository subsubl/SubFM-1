# Licensing

SubFM-1 is a monorepo of community firmware for the M-VAVE FM-1 (and the inherited
SMK-37 board layer), a GitHub Pages hub, and tooling. Own code everywhere is GPL-3.0-only; the parts that are not ours keep their own licences:

| Part | Licence | Why |
| --- | --- | --- |
| `apps/` (every app firmware) and `firmware/subcore` | **GPL-3.0-only** (full text in [`LICENSE`](LICENSE)) | Everything here derives from the SubCore/Felucca/Dinghy family, which is GPL-3.0-only end to end (see below). Every `.fwsc` release must ship or point to complete corresponding source: the app directory plus the pinned SubCore commit. |
| `web/` (the Nuxt 4 hub tree; except nothing — both vendored runtimes live under `site/`) , `site/` (except the vendored flasher and the vendored player runtime) and `tools/` glue not derived from SubCore GPL code | **GPL-3.0-only** | Owner policy (2026-12-23): all own code in every SubFM tree is GPL-3.0-only, open for all. Full text: root [`LICENSE`](LICENSE). (This row was MIT before the licensing wave; see also the governance clause below.) |
| `site/flasher/` (vendored m-flasher web edition) | **MIT**, © 2026 Julius Vitkauskas — upstream licence retained at [`site/flasher/LICENSE`](site/flasher/LICENSE) | See the vendored-component register below. |
| `site/emu/` (vendored fm1-emu player runtime) | **MIT**, © 2026 Joakim Eriksson — upstream licence retained at [`site/emu/LICENSE`](site/emu/LICENSE); bundled Archivo font SIL OFL (`site/emu/fonts/OFL.txt`) | Byte-for-byte upstream’s CI build of a pinned commit, zero modifications; all SubFM-1 wrapper code lives outside it. See the vendored-component register below. |
| `tools/fm1_install.py` (when vendored from SubCore, with the build spine) | **GPL-3.0-only** — its header stays; it is never merged into other files | SPEC §10 rule 3. |
| `site/catalog.json` (the selection/compilation) | Data published **CC BY 4.0** (`"data_license": "CC-BY-4.0"` in the catalog header) | Firmware Hub precedent; individual firmware listings keep their own licences. |

No M-VAVE binary SDK artefact (`libfm1_engine.a`, `THIRD_PARTY.md` terms) is linked or
distributed anywhere in this repository: SubFM-1 apps build entirely on SubCore’s own
platform, so M-VAVE’s GPLv3 §7 linking exception is irrelevant to us
(SPEC §10 rules 1–2).

## Third-party components retain their own licences

Own code is GPL-3.0-only throughout; the components below are **not ours** and keep their
upstream licences, texts and attribution blocks byte-for-byte. Pins, hashes and modification
registers live in the vendored-component register below and each component’s `VENDORED.md`;
the human-readable project credit is [`docs/CREDITS.md`](docs/CREDITS.md).

| Component | Where | Upstream licence (retained) |
| --- | --- | --- |
| m-flasher web edition (browser flasher) | `site/flasher/` | MIT, © 2026 Julius Vitkauskas — [jvitkauskas/m-flasher](https://github.com/jvitkauskas/m-flasher), pinned `018e3de`; text at `site/flasher/LICENSE`. Our additions are SubFM-1 code: the standalone `lib/catalog.js` is GPL-3.0-only; the additive block inside `app.js` stays within the upstream MIT-licensed file (attribution and guards untouched). |
| fm1-emu player runtime | `site/emu/` | MIT, © 2026 Joakim Eriksson — [joakimeriksson/fm1-emu](https://github.com/joakimeriksson/fm1-emu), pinned `e8efd2af`, byte-for-byte, zero modifications; text at `site/emu/LICENSE`; bundled Archivo font SIL OFL (`site/emu/fonts/OFL.txt`). |
| m-bootloader test fixtures | `site/data/` | MIT, © 2026 Julius Vitkauskas — [jvitkauskas/m-bootloader](https://github.com/jvitkauskas/m-bootloader) v3.1 release assets; upstream `NOTICE.md` kept verbatim; fixtures only, nothing loads them at runtime. |
| Device & house fonts | via `firmware/subcore` | Terminus 8×16 (SIL OFL 1.1, `assets/fonts/Terminus-LICENSE.txt` in SubCore); house faces Fira Sans + Share Tech Mono (SIL OFL 1.1, design-language decision q1) rendered into SubCore’s `firmware/gen/felucca_font.h`; Share Tech Mono’s OFL text at SubCore `firmware/gen/OFL-ShareTechMono.txt`. |
| FM-1 Mirror screen module | via `firmware/subcore` | MIT, © 2026 Patrick F. Kellogg — `firmware/src/screen_mirror/` in SubCore; its licence travels with the module. |
| JieLi AC79 SDK | build-time input only | Apache-2.0 — [gitee.com/Jieli-Tech/fw-AC79_AIoT_SDK](https://gitee.com/Jieli-Tech/fw-AC79_AIoT_SDK); read from the builder’s checkout at build time, never stored in this tree. |

## Who made what

*(The lineage below is copied from [`fm-1-subcore`’s LICENSING.md](https://github.com/subsubl/fm-1-subcore/blob/main/LICENSING.md) — the platform every SubFM-1 app rides on — and kept verbatim.)*

| | |
| --- | --- |
| The platform: `firmware/hal/`, `firmware/loader/`, `crt0.S`, `app.ld`, `firmware/src/` (`usb.c`, `ota.c`, `recovery.c`, `lcd.c`, `gfx.c`, `libc.c`, `bootguard.h`, `uac_fir.h`), `tools/` | Copyright (C) 2026 Leo Kuroshita (@kurogedelic), Hügelton Instruments ([Felucca](https://github.com/hugelton/Felucca)), with the changes of [SLOOP](https://github.com/isod89/sloop-fm1) (isod89) |
| The SMK-37 board layer: `firmware/hal/smk_input.h`, `fm1_flash_map.h`, the SMK-37 parts of `fm1_cc.h`, `fm1_flash.h`, `fm1_lcd_hw.h`, `lcd.c`, `ota.c`, `bootguard.h`, `firmware/loader/`, `tools/fm1pkg_make.py`, `tools/fm1_install.py`, `tools/build.py`; `firmware/src/smk_wheel.h`; `tests/ota_test.c`, `ldr_test.c`, `install_test.py`, `smk_wheel_test.c`, `smk_pkg_test.py` | Copyright (C) 2026 M. Geisler (genkigenki/makkuro), from [genkigenki/sloop-fm1](https://github.com/genkigenki/sloop-fm1) branch `smk37` (the reference port of the [fm1-to-smk37](https://github.com/genkigenki/fm1-to-smk37) kit) |
| The TRS MIDI IN `firmware/src/midi_uart.c` | Felucca's, as sloopDX carries it, with the ring read by content from Felucca [Salt] 0.9-salt14 by ChanceTheMaker (found by keremimo) |
| The update loader's screen: `firmware/loader/ldr_screen.c`, `tests/ldr_screen_test.c` | Copyright (C) 2026 zvenson (from OberVave, the Firmware Hub's look); the idea, a loader that draws, its 5 x 7 letters and the order of things from [Skiff](https://github.com/illuminus5/skiff) by illuminus5, GPL-3.0 |
| From OberVave: the storage (blobs, slots), `LCD_IDLE`, the SMK-37 wiring of `platform.c`, `store.h`, the pad event queue in `smk_input.h`, `tests/smk_flash_test.c`, `tests/run_tests.sh`, the CI workflow | Copyright (C) 2026 zvenson |
| The app `firmware/src/dinghy.c`, the wiring `platform.c`, the host mode `tests/`, the docs | zvenson |

The chain an app stands on, oldest first: **Felucca** (Leo Kuroshita / Hügelton
Instruments) → **SLOOP** (isod89) → **OberVave** (zvenson) → **Dinghy** (wav0902 /
zvenson) → the apps of this repo. The whole family is GPL-3.0(-only).

## TWOOP (first app, migrated from fm-1-subcore)

*(Copied verbatim from fm-1-subcore’s LICENSING.md.)*

Copyright (C) 2026 TWOOP contributors (Prometheus lab), for the changes listed below; everything inherited stays
under the copyrights and licences above. TWOOP is GPL-3.0-only, like Dinghy.

Changes from Dinghy: the app engine in `firmware/src/dinghy.c` was replaced — the ARP WAV demo became TWOOP, an
eight-voice two-operator FM synth — and the identity strings changed (`APP_NAME`, `tools/build.py`'s BOARD_PREFIX /
DATA_FAMILY / SCREEN_NAME / SCREEN_COLOUR, `store.h`'s STORE_MAGIC / DATA_FAMILY fallbacks). The splash was shortened
to ~1.5 s and the screens reduced to one page; settings persistence was dropped for v0.1. Package and binary filenames
are unchanged (`dinghy.c`, `dinghy.fwsc`). `assets/logo.svg` in this tree is the fork's own mark — two overlapping
circles, carrier and modulator — per the rule above that a fork uses its own logo; `assets/logo.png` remains the
Dinghy signet and is untouched. `tests/scripts/hello.txt` and this fork's README came with the change.

In SubFM-1, TWOOP lives under `apps/twoop/` (engine in `apps/twoop/src/app.c`) and builds over the pinned
`firmware/subcore`; fm-1-subcore keeps building standalone with its own reference engine.

## Third-party material

| What | Licence | Where |
| --- | --- | --- |
| Terminus font 8x16 (ter-u16n), rendered into `firmware/gen/felucca_font.h` | SIL OFL 1.1 | `assets/fonts/Terminus-LICENSE.txt` (in fm-1-subcore) |
| JieLi AC79 SDK: `uboot.boot`, `cfg_tool.bin`, `eq_cfg_hw.bin` are read from your SDK checkout at build time and placed in the package; no SDK files are in this tree | Apache-2.0 | <https://gitee.com/Jieli-Tech/fw-AC79_AIoT_SDK> |

## Vendored-component register

Everything vendored into this repo, with pin and licence, per SPEC §10 rule 6:

| Component | Upstream | Licence | Pin | Vendored | Modifications |
| --- | --- | --- | --- | --- | --- |
| **m-flasher web edition** — the browser flasher at `site/flasher/` | [jvitkauskas/m-flasher](https://github.com/jvitkauskas/m-flasher), `web/` directory | MIT, Copyright (c) 2026 Julius Vitkauskas (text kept at `site/flasher/LICENSE`) | commit [`018e3de02f7395f576a5b49f183102e045d09535`](https://github.com/jvitkauskas/m-flasher/tree/018e3de02f7395f576a5b49f183102e045d09535) (2026-12-20) | 2026-12-23 | Catalog picker (reads our `catalog.json`), SHA-256 pre-install verification of catalog entries, `?fw=<id>` deep links, WebMIDI feature-detection fallback text. Full list: [`site/flasher/VENDORED.md`](site/flasher/VENDORED.md). All upstream safety guards untouched. Upstream’s `web/README.md` was left out of the vendored tree; its known-limits text is quoted in [`docs/RESCUE.md`](docs/RESCUE.md) instead. |
| **fm1-emu web player** — the self-hosted browser player runtime at `site/emu/` | [joakimeriksson/fm1-emu](https://github.com/joakimeriksson/fm1-emu) — upstream’s CI-built Pages deployment (run 51151240368, success) of the pinned commit | MIT, Copyright (c) 2026 Joakim Eriksson (text kept at `site/emu/LICENSE`; bundled Archivo font is SIL OFL, `site/emu/fonts/OFL.txt` kept beside it) | commit [`e8efd2af90113f96818f20a825807b8f816643ed`](https://github.com/joakimeriksson/fm1-emu/tree/e8efd2af90113f96818f20a825807b8f816643ed) (2026-12-22; web sources identical to tag `v0.6.1`) — deployed bytes proven byte-identical to a source reproduction through upstream’s own `release.mjs`+`stamp.mjs`, and the wasm byte-identical to upstream’s CI artifact | 2026-12-23 | **NONE — zero modifications.** The complete artifact set is byte-for-byte upstream’s; every SubFM-1 adaptation (the `/play/` chassis route, glue, CSS) lives *outside* `site/emu/`. Inventory, equivalence proofs, exclusions, external-runtime-dependency notes and refresh procedure: [`site/emu/VENDORED.md`](site/emu/VENDORED.md). Supersedes the previous “linked, not vendored” deep-link integration (owner directive, 2026-12-23); opt-out per app still honoured via the catalog’s `emulator_fallback: false`. |
| **SubCore platform** — `firmware/subcore` git submodule | [subsubl/fm-1-subcore](https://github.com/subsubl/fm-1-subcore) (fork carrying `upstream` = wav0902/wav-fm1) | GPL-3.0-only | Pinned to a tagged SubCore release by the systems side (task T1); see `git submodule status` | — | Never edited inside SubFM-1; bumps are dedicated `subcore: bump to <tag>` PRs (SPEC §11). |
| **`tools/fm1_install.py`** (desktop fallback installer) | SubCore `tools/` | GPL-3.0-only — header kept | Lands with the build spine (task T2/T6) | — | Kept as a separate file, never merged into other files. |

Fonts for site iconography: none borrowed — the site uses its own simple SVG/CSS marks
(Fukiai/MIT fonts deliberately avoided, SPEC §10 rule 6). The hub mark (`site/img/logo.svg`)
is original work of this repo, GPL-3.0-only.

## Linked components (referenced at runtime, never copied into this repo)

| Component | Upstream | Licence | How we use it |
| --- | --- | --- | --- |
| — none currently — | | | The former **fm1-emu** entry moved UP to the vendored register on 2026-12-23 (owner-directed self-hosted player): its runtime now lives at `site/emu/` under its own MIT licence, with full provenance. Its upstream project page remains linked for credit from `/play/`, the app pages and this register. |

Adding more third-party *links* here keeps the vendored register above the only place where
outside code enters the tree — a deliberate license-hygiene line (SPEC §9/§10).

## The logo

The designburg signet (Copyright (C) designburg, all rights reserved, not under the GPL)
marks upstream Dinghy/SubCore itself; it is **not** reused here. Each app carries its own
logo (`apps/<id>/logo.svg`), per the SubCore rule that a fork uses its own mark. The site’s
own graphic marks are original work of this repo, released under GPL-3.0-only.

## Trademarks

"M-VAVE", "FM-1", "SMK-37" and "MKE-P37" belong to their owners. "Felucca" and "Hügelton
Instruments" are names of Hügelton Instruments. SubFM-1 and its apps are **not made or
endorsed by M-VAVE or any other hardware owner**; every page and README carries this
disclaimer. Product names appear only to identify the hardware they run on.

## Site and tools licence (GPL-3.0-only)

Except where noted above (vendored flasher = upstream MIT © Julius Vitkauskas; vendored
player runtime = upstream MIT © Joakim Eriksson, both retained byte-for-byte at their
`VENDORED.md` registers; `tools/fm1_install.py` = GPL-3.0-only from SubCore), everything
under `site/` and `tools/` in this repository is:

```
SPDX-License-Identifier: GPL-3.0-only
Copyright (C) 2026 SubFM-1 contributors
```

The full GNU General Public License version 3 text is the root [`LICENSE`](LICENSE) —
byte-identical to the canonical copy in [`fm-1-subcore`](https://github.com/subsubl/fm-1-subcore/blob/main/LICENSE).
This replaces the former MIT grant for own code (owner policy, 2026-12-23); third-party
components keep their own licences untouched.

**Governance clause.** No closed-source code is accepted into any SubFM tree;
closed-source behaviors are rewritten originally from observation, credited to open
precedents. Every such precedent is named in [`docs/CREDITS.md`](docs/CREDITS.md) —
the human gratitude ledger for this repository.