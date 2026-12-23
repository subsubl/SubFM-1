# Credits — the people and projects behind SubFM-1

SubFM-1 did not appear out of thin air. Every app in this repository stands on a chain of
open work — platforms, emulators, flashers, fonts, patterns and plain good ideas — and the
least this project can do is name every maker and say plainly what we took.

This page is the gratitude ledger: project-level credit, warm and exact, no line-number
apparatus. The legal instrument — copyright rows, pins, licence texts, the vendored
registers — stays in [`LICENSING.md`](../LICENSING.md); the structure-borrow board with its
parked items lives in [`M2-BORROW-MAP.md`](M2-BORROW-MAP.md). Precise line-level provenance
for everything here sits in internal research dossiers.

**How to read the STATUS tag on each entry**

- `code-derived` — we ship code, bytes or assets from this project (licence rows in LICENSING.md).
- `pattern-inspiration` — we studied the approach and built our own; nothing copied.
- `convention-borrowed` — we adopted a habit, format or idiom; no code involved.
- `dependency` — used at build time or runtime under its own terms, never absorbed.
- `reference-studied` — we read it to understand the ecosystem; nothing taken.

## The platform family — what our firmware stands on

- **Felucca** — Leo Kuroshita (@kurogedelic), Hügelton Instruments —
  <https://github.com/hugelton/Felucca> — GPL-3.0-only.
  *What we took:* the platform spine every SubFM-1 app rides — HAL, update loader, graphics,
  USB/OTA stack — plus the rolling-digit animation rules, the theme-token derivation recipe
  and the AA-font pipeline concept (the last studied, not yet adopted). The whole family
  tree starts here. — `code-derived`, see LICENSING.md.

- **SLOOP** — isod89 — <https://github.com/isod89/sloop-fm1> — GPL-3.0-only.
  *What we took:* the FM-1 bring-up changes carried through the chain, and — with OberVave —
  the RLE-plus-palette splash format our `img2subcore.py` encoder writes (the format follows
  their precedent; the encoder itself is ours). — `code-derived`.

- **OberVave** — zvenson — <https://github.com/zvenson/obervave> — GPL-3.0-only.
  *What we took:* storage (blobs, slots), the LCD_IDLE async-redraw pattern, the SMK-37
  wiring, the kit headers later synced into SubCore, the CI workflow shape, and the
  loader-screen look as executed. — `code-derived`.

- **Dinghy** — zvenson, with the ARP-WAV lineage of wav0902 —
  <https://github.com/zvenson/dinghy>, <https://github.com/wav0902/arp-wav> (formerly
  wav-fm1) — GPL-3.0-only.
  *What we took:* the app-shaped base — engine slot, host-test mode, docs habits — and the
  ARP-WAV demo lineage SubCore's neutral engine comes from. — `code-derived`.

- **SMK-37 board layer & kit** — M. Geisler (genkigenki) —
  <https://github.com/genkigenki/sloop-fm1> (branch `smk37`),
  <https://github.com/genkigenki/fm1-to-smk37> — GPL-3.0-only.
  *What we took:* the reference port that made SMK-37 boards work — board layer, flash map,
  packaging and install tooling. — `code-derived`.

- **The TRS-MIDI ring** — ChanceTheMaker (Felucca [Salt] 0.9-salt14), found for the family
  by keremimo (Kerem Kilic — also of melodee, credited below).
  *What we took:* the ring-buffer technique, read by content into `midi_uart.c`.
  — `code-derived`, see LICENSING.md.

- **FM-1 Mirror screen module** — Patrick F. Kellogg —
  <https://github.com/pfkellogg/fm1-mirror> (the repo now renders as `fm1-big-screen`) — MIT.
  *What we took:* his screen-mirror module, synced into the SubCore base; its MIT licence
  and copyright travel with it, untouched. — `code-derived` via SubCore.

## The web pieces we vendored — their licences, kept byte-for-byte

- **fm1-emu** — Joakim Eriksson — <https://github.com/joakimeriksson/fm1-emu> — MIT.
  *What we took:* the entire browser player runtime, vendored byte-for-byte from upstream's
  own CI build at a pinned commit (zero modifications) into `site/emu/`. Our chassis,
  catalog resolution and credits wrap around it; the runtime, its licence text and its
  bundled Archivo font stay exactly upstream's. — `code-derived`, see the vendored register
  in LICENSING.md and `site/emu/VENDORED.md`.

- **m-flasher (web edition)** — Julius Vitkauskas — <https://github.com/jvitkauskas/m-flasher> — MIT.
  *What we took:* the static WebMIDI flasher, vendored at a pinned commit into
  `site/flasher/`; we added a catalog picker, SHA-256 pre-install verification and deep
  links — additions only, every upstream safety guard intact, upstream files and SPDX
  headers untouched. Our own glue file (`lib/catalog.js`) is GPL-3.0-only. — `code-derived`,
  see `site/flasher/VENDORED.md`.

- **m-bootloader** — Julius Vitkauskas — <https://github.com/jvitkauskas/m-bootloader> — MIT.
  *What we took:* the v3.1 bootloader and loader binaries as hash-verified test fixtures
  under `site/data/` (checked against the release's SHA256SUMS; upstream's own bundled-files
  notice kept verbatim). Fixtures only — nothing loads them at runtime. — `code-derived`.

## Fonts & type — SIL OFL, kept as OFL

- **Terminus 8×16** — via the SubCore/Dinghy lineage; licence text in SubCore's
  `assets/fonts/`. *What we took:* the bitmap face rendered into the family font header.
  — `code-derived`, see LICENSING.md.

- **Fira Sans** — the house label face (design-language decision q1), rendered into
  SubCore's font header and reaching SubFM-1 builds through the pinned submodule; its OFL
  text vendoring is tracked SubCore-side. — `code-derived` (asset).

- **Share Tech Mono** — © 2012 Carrois Type Design (Ralph du Carrois) — the house numeral
  face (q1); OFL text vendored in SubCore at `firmware/gen/OFL-ShareTechMono.txt`.
  — `code-derived` (asset).

- **Archivo** — © 2020 The Archivo Project Authors (Omnibus-Type) — travels inside the
  vendored fm1-emu runtime; its `fonts/OFL.txt` is kept beside it. — `code-derived` (asset).

## Build-time dependency

- **JieLi AC79 AIoT SDK** — JieLi Technology —
  <https://gitee.com/Jieli-Tech/fw-AC79_AIoT_SDK> — Apache-2.0.
  *What we took:* nothing stored — the SDK is read from the builder's checkout at build
  time and placed into packages; no SDK file ever lives in this tree, and no M-VAVE binary
  SDK artefact is linked anywhere. — `dependency` (build-time only).

## Patterns & ideas — studied deeply, implemented originally

- **Skiff** — illuminus5 — <https://github.com/illuminus5/skiff> — GPL-3.0-only.
  *What we took:* the idea of a loader that draws (before USB even starts), the ordering of
  its 5×7 letters, the synthwave motif vocabulary (striped sun, grid floor, neon rules),
  the DESIGN.md-as-spec culture, and golden-hash UI-regression discipline. We draw original
  pixels and write original code — never Skiff's arrays. (The loader screen as shipped is
  OberVave's execution, credited above and in LICENSING.md.) — `pattern-inspiration`.

- **melodee** — Kerem Kilic (keremimo, Ellic Studio) —
  <https://github.com/keremimo/melodee> — GPL-3.0-only (a modified Felucca; keeps
  Felucca's licensing).
  *What we took:* the ISR span-profiler head with its peak-held histogram — slated to be
  mirrored with attribution when the Audio Phase-1 spine lands — and the attribute-ledger
  hygiene example (dual-copyright headers, credit-at-commit discipline). — `pattern-inspiration`.

- **jangada** — zednaked — <https://github.com/zednaked/jangada>.
  *What we took:* the band-scaling insight — conditional UAC bands sized to the render
  half, with derivation comments — and the byte-reproducibility second-build CI gate idea.
  — `pattern-inspiration`.

- **fm1-base** — Charles Vestal — <https://github.com/charlesvestal/fm1-base> — MPL-2.0.
  *What we took:* the STRUCTURE of declarative config — one commented per-app file driving
  build and hub manifest together — implemented here as `app_manifest.py` over `app.json`.
  No code crossed; MPL-2.0 would apply to any future code-level borrow (header +
  attribution verbatim). — `pattern-inspiration`.

- **felucca-bsp** — Hügelton Instruments — <https://github.com/hugelton/felucca-bsp> — MPL-2.0.
  *What we took:* the sliced-erase discipline — erase in suspend/resume windows interleaved
  with audio, quiet-time floors respected. Parked SubCore-side (Phase-1 territory); no code
  crosses without the MPL-2.0 header + attribution verbatim. — `pattern-inspiration`.

- **ghoulbox** — Jason Persinger —
  <https://github.com/jasonpersinger/ghoulbox-fm1-dungeon-synth>.
  *What we took:* the toolchain-free host-CI shape with pinned generator dependencies, and
  the field-hardened storage-fallback habit. — `convention-borrowed`.

- **h1** — Jake Handy — <https://github.com/jakehandy/h1>.
  *What we took:* measured ST7789V register sequences for the newer FM-1 screens (credited
  in SubCore's docs), a wild consumption example of fm1-base-style declarative config, and
  the tile-diff-present idea (studied, not adopted). Caution honoured: h1 declares MIT atop
  a GPL/MPL chain — that is their compliant choice, not a precedent for permissive
  relaunch; our code stays GPL-3.0-only. — `pattern-inspiration`.

- **JIANT** — <https://github.com/juanjiant-bit/JIANT> — GPL-3.0-only.
  *What we took:* the measured budget argument — all code over pre-baked screens — behind
  our asset-ceiling defaults. — `convention-borrowed` (reference argument).

- **CUdGEL** — voxmnemonic — <https://github.com/voxmnemonic/CUdGEL>.
  *What we took:* the odd-row scanline-dimming constant as a pattern only. Its vendor-SDK
  lineage is a different family; no code from it enters SubCore. — `pattern-inspiration`.

- **Floop** — DenisMtfl — <https://github.com/DenisMtfl/Floop> — GPL-3.0-only.
  *What we took:* the immediate-mode tile renderer architecture as inspiration for
  host/device parity (not adopted in v0.1). — `pattern-inspiration`.

- **X0X** — Charles Vestal — <https://github.com/charlesvestal/fm1-x0x>.
  *What we took:* the per-directory provenance-table FORMAT as the model for our
  attribution registers. — `convention-borrowed`.

## Hub & community conventions

- **The Firmware Hub** — zvenson & community — <https://thefirmwarehub.com>.
  *What we took:* the catalog idioms — machine-readable catalog, SHA-256 provenance per
  artifact, released-builds-only listings, and the CC-BY-4.0 compilation precedent for
  catalog data. — `convention-borrowed`.

- **Fune** — Hügelton Instruments — <https://github.com/hugelton/Fune>.
  *What we took:* the lessons of a legacy-successor transition (status banners,
  carrier-over backup rituals) while planning SubCore's purification — we took the lesson,
  not code. — `convention-borrowed`.

## Respected neighbours — studied, nothing taken

During ecosystem reconnaissance we read and learned from, without taking code or bytes:
**pi32v2-isa / pi32v2-llvm / pi32v2-rust** (Julius Vitkauskas) — the machine-readable ISA
tables and open toolchain research that demystified the chip; **quarkslab/ghidra-jieli** —
Ghidra SLEIGH specs for the family; **AL-255/FM-1-RE** — stock-firmware reverse-engineering
corpus; **kagaimiq/jl-uboot-tool** — mask-ROM recovery flashing;
**ParkWardRR/pi32v2-toolchain-macos** — Apple-Silicon toolchain cross-checks;
**amitv87/fw-AC79_AIoT_SDK** — the SDK datasheet mirror; **m-vave/fm1_open** — the official
open release, studied at its GPLv3+§7-exception boundary (we link none of its binaries);
**shcherbakov7/m-wave-fm1-browser-emulator**, **utopick/fm1-pocket**,
**simonjohansson/fm1-emulator** — the emulator landscape surveyed before choosing fm1-emu;
**zvenson/fm1-build** — the shared CI-action pattern. — `reference-studied`.

## Repaying the debt

If this repository helps you: fork it openly, keep the copyright lines, and send your
improvements back where they started — the makers above benefit more from your bug reports
and pull requests than from our thanks. And if a credit is missing or misstated here,
please open an issue; this ledger is meant to be exact.

*Compiled December 2026 from LICENSING.md, the design-language attribution register, the
learn-from-13 and UI-graphics studies, the vendored-component registers, and the
repository's own commit history.*