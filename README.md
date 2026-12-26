# SubFM-1

**Open-source firmware, browser emulator, and Web MIDI flasher for the M-VAVE FM-1.**

Every app in this monorepo builds on the shared [SubCore](https://github.com/subsubl/fm-1-subcore) base, produces a SHA-256-verified `.fwsc` package, runs in the self-hosted browser emulator, and publishes automatically to [`site/catalog.json`](site/catalog.json) and GitHub Pages: **https://subsubl.github.io/SubFM-1/**.

## Apps

| App | Version | Identity | What it does | Links |
| --- | --- | --- | --- | --- |
| **[SubSpace](apps/subspace/)** | `0.9` (beta) | `FM-1_34x` | Deep-space generative ambient machine with 27 live scale-snapped piano keys and a persistent 32-step phrase recorder, ported 1:1 from [AMB-1](https://github.com/charlesvestal/fm1-amb) — 7-page canvas GUI with piece-reactive pseudo-3D UFO SpeedBoat voyage, Dattorro plate reverb, octave-up shimmer, 5.6 s dual-head tape loop, Echoplex slap, 8 pieces, Euclidean pulse, freeze. | [Hub](https://subsubl.github.io/SubFM-1/app/subspace/) · [Play](https://subsubl.github.io/SubFM-1/play/?fw=subspace) |
| **[SUBTEST](apps/subtest/)** | `0.4` (beta) | `FM-1_65x` | Precision subwoofer & LF test instrument — calibrated sines, sweeps, polarity bursts, noise, dual-tone distortion probes, 20-page menu, reactive dual-speaker metering. | [Hub](https://subsubl.github.io/SubFM-1/app/subtest/) · [Play](https://subsubl.github.io/SubFM-1/play/?fw=subtest) |
| **[GLISER Sound System](apps/gliser/)** | `0.2` (beta) | `FM-1_17x` | Coupled rhythm game-synth overlay — a speedboat rides your tune, with regatta racing, ghost replays, acid bass, drone bed, grain bed, chord drift, pattern bank, and silence-gated save. | [Hub](https://subsubl.github.io/SubFM-1/app/gliser/) · [Play](https://subsubl.github.io/SubFM-1/play/?fw=gliser) |
| **[TWOOP](apps/twoop/)** | `0.6` (beta) | `FM-1_65x` | Two-operator FM synth, 8 voices — all 27 keys, 3-view canvas GUI with live FM oscilloscope, ADSR curve, 8 voice meters, 32-step phrase recorder, arpeggiator, Hold/Latch, vibrato LFO, stereo chorus, scale snap, flash save. | [Hub](https://subsubl.github.io/SubFM-1/app/twoop/) · [Play](https://subsubl.github.io/SubFM-1/play/?fw=twoop) |

> All current releases are `channel: beta` (host-render tested in CI; pending physical hardware bench verification).

## Play, flash, and rescue

- **Play without hardware:** open any **Play** link above to run the actual `.fwsc` release image in your browser via the vendored [fm1-emu](https://github.com/joakimeriksson/fm1-emu) runtime (MIT © Joakim Eriksson, [`site/emu/VENDORED.md`](site/emu/VENDORED.md)).
- **Flash over USB MIDI:** use the [web flasher](https://subsubl.github.io/SubFM-1/flasher/) (vendored [M-Flasher web edition](https://github.com/jvitkauskas/m-flasher), MIT © Julius Vitkauskas, [`site/flasher/VENDORED.md`](site/flasher/VENDORED.md)). Web MIDI requires a **Chromium desktop browser** (Chrome, Edge, Brave, Opera) over HTTPS or `localhost`. No Firefox, Safari, or mobile support.
- **Desktop fallbacks & rescue:**
  - `python3 tools/fm1_install.py <package>.fwsc` (USB installer vendored from SubCore, GPL-3.0-only)
  - [M-Flasher desktop](https://github.com/jvitkauskas/m-flasher) for full backups and unbricking
  - **Always back up first.** Hold **OCT−** at power-on for USB rescue — read the [rescue guide](https://subsubl.github.io/SubFM-1/rescue/) ([`docs/RESCUE.md`](docs/RESCUE.md)).

## Repository layout

| Path | Purpose |
| --- | --- |
| [`apps/`](apps/) | One directory per firmware: `app.json` identity, `src/app.c`, scripts, tests, curated `docs/screens/`. |
| `firmware/subcore` | Git submodule → [`subsubl/fm-1-subcore`](https://github.com/subsubl/fm-1-subcore). Every app overlays onto it at build time. |
| [`web/`](web/) | GitHub Pages hub (Nuxt 4 + Vue 3 + Tailwind static export assembled with byte-intact `site/emu/` and `site/flasher/`). |
| [`site/`](site/) | Generated + validated [`catalog.json`](site/catalog.json), vendored emulator/flasher sources, attribution data. |
| [`tools/`](tools/) | Overlay builder (`build_app.py`), asset converter (`img2subcore.py`), manifest & catalog validators, desktop installer. |
| [`docs/`](docs/) | [`BUILDING.md`](docs/BUILDING.md), [`ADDING-AN-APP.md`](docs/ADDING-AN-APP.md), [`IDENTITIES.md`](docs/IDENTITIES.md), [`CATALOG.md`](docs/CATALOG.md), [`RESCUE.md`](docs/RESCUE.md). |

## Build from source

Requires Linux x86-64 (or Docker on macOS/Windows — see [`docs/BUILDING.md`](docs/BUILDING.md)).

```sh
git clone --recurse-submodules https://github.com/subsubl/SubFM-1
cd SubFM-1
pip3 install Pillow
sh firmware/subcore/tools/get_toolchain.sh            # JieLi pi32v2 toolchain -> ~/.jieli/toolchain
git clone --depth 1 --branch AC79NN_SDK_V1.2.1_2023-12-13 \
    https://gitee.com/Jieli-Tech/fw-AC79_AIoT_SDK.git ~/fw-AC79_AIoT_SDK

python3 tools/build_app.py subspace --host-tests      # -> build/subspace.fwsc + build/host/subspace/
python3 tools/validate_catalog.py site/catalog.json   # validate catalog schema & hashes
```

External contributors can build directly on `fm-1-subcore` and submit apps under `apps/<id>/` — see [`docs/ADDING-AN-APP.md`](docs/ADDING-AN-APP.md).

## Catalog

[`site/catalog.json`](site/catalog.json) is regenerated and validated automatically on every tagged release (CC BY 4.0 data licence; schema in [`docs/catalog.schema.json`](docs/catalog.schema.json); consumption examples in [`docs/CATALOG.md`](docs/CATALOG.md)). Packages are mirrored same-origin under `/fw/` at deploy time and verified by SHA-256 before flashing.

## Licensing & lineage

- **Own apps, firmware, tools, and site code:** **GPL-3.0-only** ([`LICENSE`](LICENSE)).
- **Catalog compilation (`site/catalog.json`):** CC BY 4.0.
- **Vendored components (kept separate under upstream licences):** M-Flasher web edition (MIT © Julius Vitkauskas), fm1-emu (MIT © Joakim Eriksson), `tools/fm1_install.py` (GPL-3.0-only, from SubCore).
- **Lineage:** Felucca (Leo Kuroshita / Hügelton Instruments) → SLOOP (isod89) → OberVave & Dinghy (zvenson / wav0902) → SubCore (`subsubl`) → SubFM-1. SubSpace ported from AMB-1 (Charles Vestal, MPL-2.0). SMK-37 board layer: M. Geisler (genkigenki). Loader-screen idea: Skiff / illuminus5. Terminus font: SIL OFL 1.1. JieLi AC79 SDK: Apache-2.0 (build-time only). Full register: [`LICENSING.md`](LICENSING.md) & [`docs/CREDITS.md`](docs/CREDITS.md).

## Disclaimer

SubFM-1 is a community project, **not made or endorsed by M-VAVE**. "M-VAVE", "FM-1", "SMK-37", and "MKE-P37" belong to their owners. Flashing firmware is at your own risk: always back up first and read the [rescue guide](https://subsubl.github.io/SubFM-1/rescue/).