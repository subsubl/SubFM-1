# M-VAVE FM-1 Firmware Ecosystem Recon

Date: 2026-12-23 · Author: Daedalus (THE LAB) · Companion to `spec/SPEC.md` v1.0 + `HANDOFF.md`

**Sources (all fetched/verified today, nothing assumed):**

- Cached homepage of thefirmwarehub.com (838 KB, 563 parsed firmware cards) → parsed to
  `research/../.hermes/cache/web/hub_entries.json` (parser: `parse_hub.py`, kept for audit).
- Live `https://thefirmwarehub.com/catalog.json` (machine-readable, CC-BY-4.0, updated
  2026-12-23 00:30 UTC, 565 entries) → `research/deep/hub_catalog.json`.
- `gh api` metadata + file trees + workflows + release assets for 26 repos →
  `research/repos/*.json` and `research/deep/*` (raw files, workflows, manifests).
- Web search for the two firmwares absent from the hub card parse (CUdGEL, FRASIL).

Every number below comes from those artifacts. Where something could not be verified it is
marked *(unverified)*.

---

## 1. Ecosystem shape (the numbers)

From the parsed hub listing (563 cards) and the live catalog (565 entries):

| Metric | Value | Source |
| --- | --- | --- |
| Listed firmwares | 563 cards / 565 catalog entries ("All 566 firmwares" header) | cached page; `hub_catalog.json` |
| Total installs accounted | 208,031 | sum over cards |
| Top-15 share of installs | 56.2 % | computed |
| Licenses | GPL-3.0 ×405, MPL-2.0 ×105, MIT ×24, unstated ×18, AGPL-3.0 ×4, rest ≤2 each → GPL-family 414 (73.5 %) | `Counter` over cards |
| Rated entries | 447, mean rating 4.53 | computed |
| Hub sync cadence | "checks every night for new releases" (Dinghy MAKE-IT-YOURS §5); catalog updates several times a day ("The Hub's catalog changes every few hours" — fm1-emu `tools/hub_catalog.mjs` header) | cached page; fm1-emu source |
| Lineage declarations | catalog `base` arrays: **dinghy ×95** (+`dinghy:true` ×99), felucca ×17, sloop ×7, hortator ×3, x0x ×2, amb ×2, tonitor ×2; 407 entries declare none | `hub_catalog.json` |
| Identity conventions | two families coexist: legacy `FM-1_9NN` (900 SLOOP, 91N Felucca, 93N/940 sloopDX, 97N zp12, 98N Doom, 99N Dinghy) **and** newer extended `FM-1_<prefix><version>` e.g. h1 `FM-1_481` dev `FM-1_48100` / release `FM-1_481XXYYZZ`, AMB-1 `FM-1_7`/`FM-1_7XXYYZZ`, blop `FM-1_9401xxxx`, aurora `FM-1_9441126`, sillage `FM-1_9462xx`, freitakt `FM-1_94726`, bytemania `FM-1_943` | catalog `ident`/`product` fields; h1/AMB `fm1.toml`; Dinghy MAKE-IT-YOURS §3 |
| Collision registry | the hub catalog carries a `reserved` array (name → ident regex), e.g. QUADRO `FM-1_520[1-9]\d{4}|FM-1_520`, M-WORM `FM-1_239300`, FM1 DRUM OS `FM-1_1337` | `hub_catalog.json.reserved` |
| "TWOOP"/"SubCore" presence | **absent** from hub catalog and cards (searched) | grep over catalog + cards |

Reading: the ecosystem is GPL-dominated, head-heavy (top 3 ≈ 26 % of installs), consolidating
around **two platform lineages** — the Felucca→SLOOP→Dinghy/OberVave family (GPL) and the
newer **fm1-base + felucca-bsp** pair (MPL-2.0, Charles Vestal + Leo Kuroshita) — plus a
minority on M-VAVE's official `fm1_open` SDK (e.g. CUdGEL). ~100 of 565 firmwares (≈18 %)
declare Dinghy as their base: the "small template platform" model is the ecosystem's winning
architecture, and it is the same shape as our SubCore.

---

## 2. Comparative table — top firmwares by installs & rating

Sorted by hub installs (card data). Stars/forks/pushed = `gh api` today. "Base arch" = how the
code is factored (see §3). Packaging column = what the latest GitHub release actually attaches.

| # | Firmware (maker) | Installs (wk) | Rating | Lic | Repo (stars/forks, pushed) | Base arch | Build system | CI | Web tooling | Latest release assets |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | **SLOOP 2.8.5** (isod89) | 25,042 (+2,885) | 4.3 (212) | GPL-3.0 | `isod89/sloop-fm1` (1057★/168f, 11-04) | Monolith on Felucca platform | `build.sh`→`tools/build.py` + Windows `.ps1` | **none** (manual releases) | Browser editor `web/editor.html` (966 KB single-file editor shipped as release asset; shares `EDITOR_PROTOCOL.md`/`fm1ota.js`/`fm1pkg.js` family); hub "Play in browser" | `sloop-2.8.5.fwsc`, `sloop-editor-2.8.5.html` |
| 2 | **JIANT FM 10.9.60** (juanjiant-bit) | 16,689 (+1,646) | 4.5 (233) | GPL-3.0 | `juanjiant-bit/JIANT` (321★/38f, 12-22; **GitHub fork of hugelton/Felucca**) | Monolith fork | `build.sh`; `ports/`, `android/`, `rescue/` dirs | **16 workflows** (emulator, quarantine channel, split-beta, MPC-live, site-backup, Android…) | GitHub-Pages project site + editor; MPC port samples; `jiant-fm.json` manifest | Channel-tagged prereleases (`.zip` + `.zip.sha256`); **no stable `releases/latest`** (all pre-release tags) |
| 3 | **Skiff 2.8** (illuminus5) | 12,379 (+1,233) | 4.5 (114) | GPL-3.0 | `illuminus5/skiff` (266★/57f, 12-12) | Felucca fork ("most of Felucca 1.6.1 brought over") | `build.sh` + `wsl-build.sh` | none found in `.github/workflows` | `web/editor.html` + `web/emu/` + `web/learn/` + `fm1backup.js`(+`test_backup.mjs`); `DESIGN.md`, `SMK37.md` | Per-board `.fwsc` (fm1 + 3× SMK-37 variants) + `.zip` |
| 4 | **Felucca 1.8.6** (hugelton / Leo Kuroshita) | 8,243 (+699) | 4.5 (79) | GPL-3.0 | `hugelton/Felucca` (**860★/275f**, 12-22; "v1 Legacy — Successor: Fune") | The platform original; BSP now extracted to `hugelton/felucca-bsp` (**MPL-2.0**, 30★) | `build.sh`→`tools/build.py` | none in-repo | `webapp/editor/` on Pages | `felucca-1.8.6.fwsc`, `-app.bin`, **`-source.tar.gz` (6 MB, correlative source in-release)** |
| 5 | **AMB-1 1.3.3** (Charles Vestal) | 7,342 (+711) | 4.6 (111) | **MPL-2.0** | `charlesvestal/fm1-amb` (177★/37f, 11-29) | **`app/` (app.c+`fm1.toml`) + `base/` submodule → `charlesvestal/fm1-base` → `base/bsp` → `felucca-bsp`** | root `build.sh` → `base/tools/build.py`; `firmware.json` generated | `release.yml` → **`zvenson/fm1-build@v1` reusable workflow** (attested) | Pages site + `/emu/` browser emulator (from fm1-base) | `.fwsc`, `-app.bin`, `.rfm1` (iOS RemoteFM1 format), `firmware.json`, `SHA256SUMS` |
| 6 | **FMini-1 2.6.0** (Ruppert) | 7,117 (+843) | **4.8 (143)** | GPL-3.0 | `ruppert/fmini-1` (70★/19f, 12-06) | Felucca-family (Minimoog emu, 12-voice, USB audio) | `build.sh`; `smk37-port.yaml`; `CLAUDE.md` present | `installer.yml` only | Pages site + `/emu/` | Per-board `.fwsc` ×4; no SHA256SUMS |
| 7 | **OberVave 4.0** (zvenson) | 5,918 (+479) | 4.8 (96) | GPL-3.0 | `zvenson/obervave` (84★/19f, 12-13) | Felucca platform carried forward; `docs/API.md`+`RULES.md`+`MAKE-IT-YOURS.md` (SubCore's contract ancestor); `kit` ideas source | `build.sh`→`tools/build.py`; `fmhub.json`; `video/` | `release.yml` | hub Play-in-browser | Per-board `.fwsc` **+ unversioned alias assets** (`obervave-smk37.fwsc`) + `SHA256SUMS` |
| 8 | **Mutable Dreams 2.5** (Kid Bunka) | 5,344 (+523) | 4.7 (78) | GPL-3.0 | `kidbee85-beep/mutable-dreams` (54★/6f, 12-10) | `app/`+`base/` (fm1-base-style) | `build.sh`; **repo root is flat-committed artifacts** (anti-pattern, see §4.7) | none | Standalone HTML player/editor (`Mutable-Dreams-2.5.html#device-editor`), PDF guides, srt/vtt | Installer-Kit `.zip`, Source `.zip`, Release-Qualification `.txt`, `SHA256-2.5.txt`, `RELEASE-BUILD-2.5.json`, `.fwsc` |
| 9 | **CoralFlower 8.1** (FicusFicusov) | 4,950 (+565) | 4.8 (66) | GPL-3.0 | `FicusFicusov/CoralFlower` (46★/25f, 12-21) | "after ChoralRoot FM-1 and Felucca"; single-unit `firmware/src/coralflower.c` | `build.sh`→`tools/build.py --gen-only`; pinned `PYTHON/PILLOW/FONTTOOLS` versions in CI env | `check.yml` (**fresh clone builds without toolchain**), `pages.yml`, `release.yml` | headless emulator plays a script in CI | `.fwsc`, `-app.bin`, **`LICENSE` + `LICENSES.zip` + `LICENSING.md` shipped in release**, `SHA256SUMS` |
| 10 | **X0X 1.3.1** (Charles Vestal) | 4,857 (+393) | 4.5 (61) | GPL-3.0 | `charlesvestal/fm1-x0x` (287★/48f, 12-19; "A fork of Felucca") | Felucca fork + `host/` native host build | `build.sh`; `host/build_host.sh`+`x0x_host.c` | `release.yml` → fm1-build | — | `.fwsc`, `-app.bin`, `SHA256SUMS` |
| 11 | **FRASIL 3.5** (Styves Goupil) | 4,191 (+429) | 4.8 (100) | **MPL-2.0** | `styvesgoupil/frasil` (32★, 12-08; site frasilsynth.com) | **`app/` + `engine/` + `base/` submodule → own `styvesgoupil/fm1-base` fork (branch `frasil`)** | `build.sh`; `VERSION` file; `RELEASING.md`; bilingual `README.fr.md` | (workflows not enumerated) |frasilsynth.com; `firmware.json`+`fmhub.json` | Per-board `.fwsc` ×4 + `.rfm1` |
| 12 | **Clipper 1.3.1** (isod89) | 4,117 (+316) | 4.7 (63) | GPL-3.0 | `isod89/clipper-fm1` (103★/20f, 11-04; "from SLOOP, based on Felucca") | SLOOP derivative | `build.sh` + **Windows-first**: `build-clipper.ps1`, `INSTALL-CLIPPER.bat`, `OPEN-EDITOR.bat`, `PUBLISH-GITHUB.bat`, `QUICKSTART.md`, French docs | none | Single-file `clipper-editor-1.3.1.html` (861 KB) as release asset; SLOOP editor family | `.fwsc`, editor HTML, **5 MB demo WAV** |
| 13 | **GR!MM 3.0** (GRiMMBIENT) | 3,940 (+418) | 4.7 (52) | GPL-3.0 | `GRiMMBIENT/grimm` (76★/16f, 11-30) | standalone (Felucca-family tools) | `build.sh`; `MANUAL.md`; `fmhub.json`; `LICENSES/` | none | hub Play-in-browser; GitHub-Pages hub page | `grimm.fwsc` (unversioned name!), **PDF manual (1 MB)** |
| 14 | **Melodee 1.6.1** (keremimo) | 3,410 (—) | 4.7 (68) | GPL-3.0 | `keremimo/melodee` (247★/61f, 12-08) | Felucca-family; dual-core audio pioneer (cited by X0X LICENSING) | `build.sh`; **`AGENTS.md`**; 60+ `tools/` scripts (audio contract/perf/BLE probes) | `emulator.yml`, **`nightly.yml`** (nightly branch→Pages; cached toolchain key `jieli-linux-sdk-d179b448-v1`), `release.yml` | emulator on Pages | **`fm1-recover-*` cross-platform recovery binaries ×4**, `BUILD_INFO.json` (4.8 KB), `licenses.zip`, `SHA256SUMS`, `.fwsc`+`-app.bin`+`-res.bin`; pre-release chain `v1.6.0-rc.1…8`, `v2.0.0-beta.1` |
| 15 | **h1 0.4.0** (Jake Handy) | 3,387 (**+788 — fastest riser in top-15**) | **4.9 (99) — highest rated** | **MIT** *(their declaration; sits on GPL/MPL chain — see §4.6)* | `jakehandy/h1` (74★/19f, 11-27) | **`app/`(app.c+`app.h`+`fm1.toml`+`hw/`+`web/`) + `core/`(DSP lib) + `port/{host,rfm1}` + `base/` submodule → `charlesvestal/fm1-base`; `dist/` committed `.rfm1`** | root `build.sh` → `base/tools/build.py`; `fm1.toml` declarative config; build emits `firmware.json` | **best-in-class**: `ci.yml` (host job w/o toolchain + firmware job; fuzz `run_fuzz.sh 8`; one-core fallback build `FM1B_CPU2=0`; `.sym`/`.dis` artifacts; "-test" pre-release package from CHANGELOG) + `release.yml` (prepare job: **tag==CHANGELOG-top==dist-version guard**, draft-first, "Refusing to rebuild a public release"; then **`zvenson/fm1-build@v1`**) | Pages `fm1-browser-simulator/?fw=h1`; `app/web/` | `.fwsc`, `-app.bin`, `firmware.json`, `SHA256SUMS` |

Named-in-mission extras (smaller on the hub, high influence):

| Firmware | Installs | Rating | Notes |
| --- | --- | --- | --- |
| **zp12 3.0** (zvenson) | 657 | 4.1 (16) | SP-12 sampler; `sim/`, `vibe/` dirs; `CLAUDE.md`; no GH workflow; hosted at zp12.designburgapps.com (own editor); identity regex `FM-1_97[0-689]` |
| **sloopDX 4.0.2** (zvenson) | 713 | 4.0 (9) | GitHub **fork** carrying SLOOP lineage; `build.yml`; releases named `felucca-4.0.2.fwsc` (identity drift between name and content — cautionary); dx7.designburgapps.com |
| **Dinghy 0.6.1** (zvenson) | 28 | 4.0 (4) | Low installs, **huge influence: 95 catalog entries declare `base=["dinghy"]`**. "The smallest firmware… to build your own on": `firmware/src/dinghy.c` (~450-line sine) + `platform.c` + `kit_*.h` take-what-you-need headers; `docs/API.md`/`MAKE-IT-YOURS.md`/`RULES.md`/`NEWER-FM1-SCREEN.md`; release.yml builds all 4 boards + attests; SHA256SUMS |
| **ARP WAV 09 / wav-fm1** (Wav.09.02) | 54 | 5.0 (4) | `wav0902/wav-fm1` now redirects to `wav0902/arp-wav`; releases still publish `dinghy-1.1.0*.fwsc` assets (naming/identity confusion in the wild); workflows `acid.yml`/`mutant.yml`/`release.yml` (variant builds) |
| **CUdGEL 1.2.0** (VoXTECH) | *not hub-listed* (listed by altstrument.org instead) | — | `voxmnemonic/CUdGEL` (0★, pushed 12-22). Built on **M-VAVE's official `fm1_open` V14 SDK** — the other lineage. Ship `THIRD_PARTY.md`+`LICENSING.md`+`SHA256SUMS.txt` in-release; **keeps the stock update protocol so M-Flasher and M-VAVE Workbench can always reach it** (rescue-compat norm); warns its saves occupy the stock sample area; "not yet confirmed on every FM-1 hardware revision" honesty |
| **ChoralRoot 0.47** (Quixotic7) | 3,228 | 4.3 (50) | chord machine; parallel `-smk37` tag series; `recovery-20261009/` dir (named recovery artifacts); ships LICENSE+LICENSES.zip+LICENSING.md (28 KB!) in-release; `pages.yml`+`release.yml` |

Ecosystem infrastructure (not firmwares, but load-bearing):

| Project | What | Why it matters to us |
| --- | --- | --- |
| **`zvenson/fm1-build`** (MIT, 1★, pushed 12-14) | ONE shared reusable GitHub Action: 3 least-privilege jobs (build read-only → attest → release), toolchain SHA-256 checked, Pillow hash-pinned, actions SHA-pinned, **zizmor** workflow audit on every push; the hub awards its **"Built from source" badge only for attestations from a hub-reviewed tag** (currently `v1`; README documents `v2`) | h1, AMB-1, X0X et al. consume it. Our `app-release.yml` should call it instead of reimplementing (see §5 A2) |
| **`charlesvestal/fm1-base`** (MPL-2.0, 65★/67f) + **`hugelton/felucca-bsp`** (MPL-2.0, 30★) | The competing "shared base": platform + host simulator + browser emulator + `template/` + `examples/`; optional features as `fm1.toml` flags (ble/wifi/link/cpu2/usb-audio/stems…); **`tools/toolchain.lock`** pins toolchain/SDK/Node/osv-scanner/fm1-reader by SHA-256 + `uv.lock` hash-pins Python; macOS builds sandboxed in containers; **build refuses `link=true` unless `licence="GPL-3.0-only"`** (license-aware build) | The strongest precedent for our SubCore-sharing decision; also proof that MPL bases let apps pick any license (h1=MIT, AMB/MPL, FRASIL/MPL) while GPL-lineage apps stay GPL |
| **`joakimeriksson/fm1-emu`** (MIT, 427★/103f, pushed *today*) | Rust emulator (JIT + interpreter agreeing by test) running real `.fwsc` unchanged in browser/native/VST; consumes the hub's `catalog.json` daily via `tools/catalog_refresh.py`: fetches/plays what changed, **holds back broken firmwares, measures min-clock floors, proposes results as one PR a human merges** | Precedent for catalog consumers AND for our `catalog.yml` design (PR-mode vs direct-commit); its `SKIP` map documents why firmwares are held back (crash PCs, no-audio) — the honesty style we should mirror in catalog `notes` |
| **`jvitkauskas/m-bootloader`** (MIT, 107★, pushed 12-22) | Open bootloader: verify-before-boot, recovery menu, key-combo download mode, install/backup over USB-MIDI; releases stage assets (`fm1-uboot.boot`, `stage*.fwsc`, `SHA256SUMS`) per board | Our vendored flasher's asset provider; confirms the rescue route we document |
| **`jvitkauskas/m-flasher`** (MIT per LICENSE file — GitHub API reports NOASSERTION; verified in SPEC §9) | Rust desktop + static `web/` WebMIDI flasher; v0.13.0 ships deb/rpm/dmg/windows matrix | Vendored into our `site/flasher/` per D2 |
| Community indexes | `cicloid/awesome-fm-1` (126★ curated list), `altstrument.org` (second catalog site), `2bbb/fm1-firmware-collection` (script-generated CATALOG.md), `ekim-pl/android-fm1-flasher` (Android WebMIDI flasher, 11★) | Alternate distribution surfaces; being listed by them costs nothing extra if our catalog is standard-shaped |

---

## 3. Architecture patterns found (mission item 4)

Four recurring factoring styles, ranked by closeness to SubFM-1's "shared SubCore + overlay app":

**A. App-dir + base-submodule (closest to ours).** `app/` holds the whole instrument
(`app.c`, `app.h`, declarative `fm1.toml`, optional `hw/`, `web/`), `base/` is a git submodule
of a shared platform repo, root `build.sh` is 5–10 lines delegating to `base/tools/build.py`,
and the build **generates `firmware.json` from `fm1.toml`** for hub consumption. Practitioners:
h1, AMB-1, FRASIL (which forks fm1-base itself, branch-pinned), Mutable Dreams, Polly-lineage.
*What to copy:* the `fm1.toml`-style single config file (ours: `apps/<id>/app.json` — same idea,
keep JSON for catalog interop), build-generated hub manifests, host simulator + browser
emulator shipping *inside the base*, `template/` + `examples/` dirs, `dist/` committed
simulator artifact with a CI version-consistency guard.
*What not to copy:* fm1-base's large flag surface (BLE/WiFi/Link/stems/mirror/SD…) — our
SubCore is deliberately one compilation unit (`app_audio()`+`app_main()` over `platform.c`);
importing flag complexity would violate our thin-overlay decision (SPEC §4).

**B. Thin template platform with take-away headers.** Dinghy (zvenson): one ~450-line
`dinghy.c` on a documented `platform.c`; shared basics arrive as `kit_*.h` headers you
"#include what you need" — no build flags. `MAKE-IT-YOURS.md` is the canonical fork guide
(template → rename → `APP_NAME` → identity → `./build.sh --release` → tag → hub listing →
credits). ~100 downstream repos declare it as base. *This is literally our SubCore's shape
(SPEC §4 contract matches Dinghy's API.md verbatim).* Copy: the kit-header idea for optional
features (vs fm1-base's flags), and MAKE-IT-YOURS as the seed of our `docs/ADDING-AN-APP.md`.

**C. Monolith forks of a full firmware.** SLOOP→Clipper, Felucca→Skiff/X0X/JIANT,
Felucca→OberVave/Dinghy-platform-carriers. Fastest to power (SLOOP, Skiff, JIANT are the
install leaders) but: merged upstream history, duplicated platform, identity/version drift
(sloopDX ships `felucca-4.0.2.fwsc`), 200+ open issues on SLOOP, no CI on the biggest one.
Lesson: popularity ≠ healthy factoring; our monorepo exists precisely to avoid this class.

**D. Official-SDK line.** CUdGEL on `m-vave/fm1_open` V14: different toolchain story,
proprietary binary engine linkage, but excellent rescue-compat norms (keep stock protocol
reachable; ship THIRD_PARTY.md). We deliberately stay off this lineage (SPEC §2/§10) — but
should steal its "M-Flasher and the vendor workbench can always reach your firmware"
guarantee as a rescue-page criterion, since it costs us nothing (we flash through the stock
update route already).

---

## 4. Patterns worth adopting, with evidence

### 4.1 Shared, hub-reviewed CI builder (`zvenson/fm1-build`)
The hub's "Built from source" badge (catalog field `provCheck`) is granted only for packages
attested by this workflow at a reviewed tag. It enforces: build job read-only, attest job
signs, release job writes; toolchain SHA-256 checked; Pillow pinned by hash; every action
SHA-pinned; zizmor audits the workflow itself. Adopted by h1, AMB-1, X0X, Polly…
→ **Action:** rewrite our `app-release.yml` §7.1 steps 3–8 as a call to
`zvenson/fm1-build/.github/workflows/build.yml@<hub-reviewed-tag>` (the hub recognises only
tags it has reviewed — currently `v1`; the README's usage example already shows `v2`), with
`build: python3 tools/build_app.py
<appid> --release …`, `packages: build/*.fwsc`, keeping our submodule-init inside the build
command (AMB-1's release.yml shows the exact submodule workaround: the builder checks out
*without* submodules, so the build step runs `git submodule update --init --recursive`).
Our own caching/pinning work (§7.3) then lives inside `build_app.py`, not the workflow.

### 4.2 Declarative app config + generated hub manifest (`fm1.toml` → `firmware.json`)
h1/AMB/FRASIL keep one commented config per app; the build writes `firmware.json`
(schema: `id,name,author,license,tagline,description,tags,install,site,source,screenshot,
hardware{models,flash,features},credits`) and it is attached to every release. Mutable
Dreams' `fmhub.json` even carries `version`, `identity` and `sha256` inline.
→ **Action:** `tools/build_app.py` gains `--emit-firmware-json` writing
`build/<id>/firmware.json` from `apps/<id>/app.json`; `make_catalog.py` reads those emitted
files (never hand-written metadata); attach `firmware.json` to releases. Keep our richer
`catalog.json` as the superset; emit fm1-base-schema JSON as the interop subset. (Both
schemas already agree on ~10 field names — alignment is nearly free.)

### 4.3 Release hygiene guards (h1's prepare job, born of incident #46)
Before building: tag must equal CHANGELOG.md's top section and the committed `dist/*.rfm1`
version, or nothing builds; release is created as **draft first**; a public release is never
rebuilt ("Refusing to rebuild a public release"); `-test` suffixed packages let you bench the
exact release bits before tagging. Mutable Dreams/Melodee attach `SHA256-<ver>.txt`,
`RELEASE-BUILD-<ver>.json`, `BUILD_INFO.json`, qualification reports.
→ **Action:** add to `app-release.yml`: (a) version triple-guard (tag == app.json version ==
changelog heading), (b) draft-first + refuse-rebuild logic (copy h1/AMB prepare job),
(c) SHA256SUMS always, (d) a bench-notes section in release notes where Q1's hardware owner
records device tests (matches AC-3/AC-8's "bench test recorded in release notes").

### 4.4 Host-test culture (universal among the well-run repos)
Every serious repo runs hardware-free tests in CI: Skiff has ~100 host test C files incl.
`fuzz_ed/proj/smp`, `golden.txt` + `ui_golden.txt` UI-regression baselines, `cpu_baseline.txt`
performance floors, `target_budget.py/.txt` size budgets; SLOOP similarly (`editor_fuzz`,
`soak_test`, `preview_test.mjs`); h1 adds an 8-second ASan/UBSan fuzz hunt per PR
(`tests/run_fuzz.sh 8`) and uploads `.sym`/`.dis` artifacts for crash triage; CoralFlower's
`check.yml` proves a *fresh clone builds with no toolchain at all* (gen-only + ARM-target
compile + headless-emulator script playback); Melodee has audio-contract and adversarial
performance scripts. SubCore already has `tests/run_host.sh` + `run_tests.sh` — we inherit
this correctly (SPEC §5.3).
→ **Action:** extend our PR gate (§7.1) with: fuzz smoke (port h1's `run_fuzz.sh` pattern to
SubCore tests), golden-file UI baselines committed per app (feeds site screenshots *and*
regression detection), size-budget baseline files (`target_budget.txt` style) so budget
 regressions are diffs, not just failures, and `.sym` upload on firmware-job failure.

### 4.5 Toolchain pinning done properly (`fm1-base/tools/toolchain.lock`)
fm1-base pins toolchain tarball, the three SDK files, Node, osv-scanner and fm1-reader by
SHA-256/commit in a lockfile checked before unpacking; fm1-build independently verifies the
toolchain SHA. Our SPEC §7.3 says "pin what we get on first successful CI run" — weaker.
→ **Action:** promote to a committed `tools/toolchain.lock` (same spirit as SubCore's pinned
3-file SDK hashes in `tools/build.py`), validated by `build_app.py --check`; CI asserts it
before unpacking caches. This upgrades R1/R2 mitigations from prose to mechanism.

### 4.6 Licensing practice in the wild
- FELUCCA-family is uniformly GPL-3.0(-only); LICENSING.md is near-universal; X0X's is the
  gold standard: a per-directory provenance table naming every ported DSP, its origin repo,
  its licence, and even "used with the author's permission (that repository carries no
  licence file)".
- The MPL route (fm1-base/felucca-bsp/MPL apps) exists and lets apps choose licences —
  h1 declares MIT atop that chain. That is *their* compliant choice; our SubCore lineage is
  GPL-3.0-only end-to-end (SPEC §10), so our apps stay GPL. Do not read h1 as precedent for
  relaunching SubFM apps under permissive terms.
- In-release license bundling is a real norm: Felucca ships `-source.tar.gz`; CoralFlower,
  ChoralRoot, Melodee, CUdGEL attach LICENSE/LICENSES.zip/LICENSING.md/THIRD_PARTY.md to the
  release itself.
- The hub's own catalog is CC-BY-4.0 **with terms**: attribution string required, card texts
  belong to makers, and *"Read this file at most once a day"* — a rate-limit etiquette we
  should mirror when consuming it.
→ **Action:** (a) adopt X0X-style provenance tables in our `LICENSING.md`; (b) add
LICENSE+LICENSING.md (or source tarball pointer) to every release asset set — strengthens
AC-13/R9 mechanically; (c) `docs/CATALOG.md` records the hub's CC-BY terms + once-a-day
polling rule for any future hub-catalog consumption.

### 4.7 Anti-patterns to avoid (each observed)
1. **Mutable Dreams' flat repo root**: dozens of zips/PDFs/PNGs/logs/`.srt` committed at top
   level, four BUILDING-*.md versions, `build-rel.log` in git. Our SPEC §3 tree discipline
   (generated content = only `site/catalog.json`) is right; keep it.
2. **Unversioned release asset names** (GR!MM `grimm.fwsc`, OberVave alias assets): breaks
   the hub's "packages never change under a name" invariant our catalog mirrors (§6 mirror
   policy). Always `<id>-<version>.fwsc`.
3. **Identity/name drift** (sloopDX shipping `felucca-4.0.2.fwsc`; wav0902 shipping
   `dinghy-1.1.0.fwsc` from `arp-wav`): package stem, identity and repo name must agree —
   validate in CI (cheap assert in `build_app.py`).
4. **Workflow sprawl** (JIANT's 16 workflows, channel/quarantine machinery, zero stable
   releases/latest): three workflows (release/catalog/pages) is enough for v1; channels can
   come later via the catalog `channel` field we already specced.
5. **No CI on the install leaders** (SLOOP 25k installs, Skiff 12k: manual releases, no
   Actions): popular ≠ trustworthy supply chain. Our attestation+catalog story is a genuine
   differentiator; market it in the README.
6. Committing `CLAUDE.md`/`AGENTS.md` (Melodee, Ruppert, OberVave, zp12, dxsloop, CUdGEL) is
   an emerging convention for AI-assisted maintenance → add an `AGENTS.md` to SubFM-1 root.

### 4.8 Community norms (rescue, honesty, listings)
- **Backup-first everywhere**: Skiff 2.0's card tells upgraders to back up/convert on its own
  page first; SLOOP test-build notes say "back up first"; m-bootloader/m-flasher institutionalize
  backup over USB-MIDI. Our `/rescue/` (AC-12) matches; add CUdGEL's criterion: *the stock
  update route must remain reachable from any SubFM firmware* (we satisfy this by flashing via
  the M-VAVE updater — say so explicitly on the page).
- **Honest test-level labels**: JIANT's hub text literally reads "Not yet tested much on a real
  FM-1"; Dinghy's README grades each claim ("tested on the host… built for all boards so far",
  "0.3 was tested on the FM-1: install, MIDI in, USB audio…"); CUdGEL disclaims hardware
  revisions. → Map to catalog `channel` + `notes`: introduce note vocabulary
  `host-tested` / `bench-verified` / `hardware-caveat:<UC25HQ80|newer-screen>` (the newer
  FM-1 screen/flash-chip saga is documented in Dinghy's `NEWER-FM1-SCREEN.md` and h1's
  `lcd_panel` fix — cite both on our rescue page).
- **Getting listed** (Dinghy MAKE-IT-YOURS §5, confirmed against hub behavior): public GPL
  source + GitHub releases with `.fwsc` + a host-test screenshot + ask via the hub's card
  (HANDOFF Q3b: email zven@thefirmwarehub.com). Optionally publish `fmhub.json` in-repo — the
  hub ingests it (catalog `fmhub` field shows embedded `what/kind/play/editor` from makers'
  repos). Zero cost, do it (see A3).
- **Identity collisions are handled by a hub-side `reserved` list**, and `ident` fields may be
  regexes covering version ranges. There is still no formal registry ("look at the hub, and
  ask" — MAKE-IT-YOURS). → Upgrade our `docs/IDENTITIES.md` plan: a scripted check in
  `make_catalog.py --check-identities` that diffs our claimed identities against the live
  catalog's `ident`+`product`+`reserved` fields, and offer the hub a PR adding SubFM's
  identity to `reserved`.

---

## 5. Best practices we adopt → concrete actions (traceable)

| # | Practice (source project) | Concrete action for SubFM-1 | Touches |
|---|---|---|---|
| A1 | Broaden identity model; two conventions coexist (fm1-base/h1/AMB extended ids; hub `ident` regexes; `reserved` list) | Amend SPEC §6 identity pattern to `^(FM-1_[0-9]{3}\|FM-1_[0-9]{5,10}\|SMK-37 …\|MKE-P37_…)$`; add optional `ident_range` field; Q2 recommendation: claim an **extended-form** number (like h1's `FM-1_481…` scheme) rather than a bare `94N` — evidence shows 943/944/946/947-prefix territory already populated (bytemania, aurora, sillage, freitakt) and extended forms encode version mechanically | SPEC §6, §11; docs/IDENTITIES.md |
| A2 | Shared hub-reviewed builder earns "Built from source" badge (zvenson/fm1-build; consumed by h1, AMB-1, X0X) | Replace bespoke build/attest/release steps in `app-release.yml` with `uses: zvenson/fm1-build/.github/workflows/build.yml@v1` (the tag the hub currently reviews; a `v2` tag exists in the repo — ask zvenson before moving); keep submodule init + toolchain.lock check inside the `build:` input (AMB-1's submodule workaround); retain `softprops/action-gh-release` only if fm1-build's release job proves insufficient | SPEC §7.1 (steps 3–8), HANDOFF T6 |
| A3 | Build-generated hub manifests (`firmware.json` via fm1-base; `fmhub.json` ingested by hub catalog) | `build_app.py --emit-firmware-json`; attach to releases; `make_catalog.py` consumes emitted JSON as app-metadata source of truth (supersedes reading app.json twice); publish `fmhub.json` per app for hub ingestion | SPEC §5.2, §6; tools/* |
| A4 | Version triple-guard + draft-first + never-rebuild-public (h1 prepare job, incident #46) | Port h1/AMB `prepare` job verbatim into `app-release.yml` (tag == app.json/changelog version; `gh release create --draft`; refuse rebuild); bench `-test` package step before tagging | SPEC §7.1, §11; AC-8 |
| A5 | Fuzz + golden-file + budget-baseline host tests (h1 `run_fuzz.sh`, Skiff `golden.txt`/`target_budget.txt`, CoralFlower toolchain-free `check.yml`) | PR gate gains: ASan/UBSan fuzz smoke on app code, committed per-app UI golden baselines (double as site screenshots), size-budget baseline files diffed on change, toolchain-free "fresh clone compiles" job | SPEC §5.3, §7.1 PR gate; AC-6 |
| A6 | Lockfile-pinned toolchain (fm1-base `toolchain.lock`; fm1-build SHA checks) | Commit `tools/toolchain.lock` (toolchain tarball SHA-256 + SDK 3-file SHAs + Pillow hash); `build_app.py --check` asserts before use; CI cache keys derive from it | SPEC §5.1, §7.3; R1/R2 |
| A7 | Provenance-table LICENSING + in-release license bundling (X0X LICENSING.md; Felucca source tarball; CoralFlower/ChoralRoot release assets) | LICENSING.md adopts X0X table format; release checklist requires LICENSE/LICENSING.md (or source-archive link) among assets; CI step asserts it (mechanizes R9) | SPEC §10; AC-13 |
| A8 | Catalog-etiquette + consumer precedent (hub CC-BY terms "read at most once a day"; fm1-emu `catalog_refresh.py` PR-flow, hold-backs, min-clock floors) | `docs/CATALOG.md`: document hub polling etiquette; evaluate fm1-emu-style PR-mode regeneration for `catalog.yml` (safer than bot-pushes-to-main; HANDOFF Q3 token question dissolves); catalog `notes` vocabulary for hold-backs/test-levels | SPEC §6, §7.1; docs/CATALOG.md |
| A9 | Rescue-compat norm: stock route always reachable + honest test labels (CUdGEL; Dinghy NEWER-FM1-SCREEN.md; h1 lcd_panel) | `/rescue/` adds: "M-Flasher + stock updater can always reach this firmware" statement; note vocabulary `host-tested/bench-verified/hardware-caveat`; cite Dinghy's newer-screen doc + h1's panel fix for the UC25HQ80/newer-panel saga | SPEC §8 `/rescue/`; AC-12 |
| A10 | Kit-header optional features + template/examples dirs (Dinghy `kit_*.h`; fm1-base `template/`,`examples/`) | `docs/ADDING-AN-APP.md` seeds from Dinghy MAKE-IT-YOURS; SubCore exposes optional `kit` headers (backup/mirror/clock-sync already exist there per Dinghy 0.6 notes) rather than build flags; ship `tools/new_app.py` scaffold producing a Dinghy-template-shaped app dir | SPEC §4, docs/* |
| A11 | AGENTS.md convention (Melodee, Ruppert, zp12, CUdGEL) | Add root `AGENTS.md` describing the tree rules, build commands, budget rules for AI assistants/humans alike | repo root |

---

## 6. Top-5 takeaways

1. **Our architecture is the ecosystem's convergent winner — with a rival to interoperate
   with.** ~100/565 firmwares declare Dinghy-as-base; the newest wave (h1, AMB-1, FRASIL,
   Mutable Dreams) uses app-dir + base-submodule + declarative config + generated
   `firmware.json`. SubFM-1's SubCore-submodule + `apps/<id>/` overlay is the same shape.
   Concretely: adopt `fm1.toml`-style emitted manifests and consider fm1-base-schema
   interop (A3) so fm1-emu, the hub, and base-lineage tools can consume us for free.
2. **Stop hand-rolling CI: ride `zvenson/fm1-build`.** The hub's trust signal ("Built from
   source" badge, `provCheck`) is granted only by this shared, SHA-pinned, zizmor-audited,
   least-privilege builder, and it already solves our two scariest risks (uncontrolled
   toolchain/SDK downloads) with SHA checks. Our spec's bespoke §7.1 pipeline should become a
   thin wrapper around it (A2), keeping our overlay logic in `build_app.py`.
3. **Identity strategy needs revising before first release (answers HANDOFF Q2).** The
   `94N` block is no longer clean (943 bytemania, 944-aurora, 946-sillage, 947-freitakt in
   the live catalog), extended `FM-1_<prefix><version>` ids are the new convention, and the
   hub maintains a machine-readable `reserved` list. Recommend: claim an extended-form
   identity, broaden SPEC §6's regex, script a collision check against the live catalog, and
   offer the hub a `reserved` entry (A1, A8).
4. **Release/process hygiene is where the community visibly varies — and where we can be
   best-in-class cheaply.** Leaders by installs (SLOOP, Skiff) have *no CI*; the trusted
   middle (h1, AMB, CoralFlower, Melodee) converges on: draft-first releases, version
   triple-guards, SHA256SUMS, attestation, license bundling, fuzz+golden host tests, honest
   test-level labeling. Every one of these is a small, precedented addition to our spec
   (A4, A5, A7, A9) — together they make SubFM-1 releases the most verifiable in the
   ecosystem, which is exactly the hub's currency.
5. **Backup-first + rescue-compatibility is the community's moral contract, and it's cheap
   for us.** Every respected project leads with backup guidance, documents the boot-crash
   route, and (CUdGEL's rule) keeps the stock/vendor update path reachable. Our `/rescue/`
   page and m-bootloader/m-flasher vendoring already align; add the explicit
   stock-route-reachable guarantee and the hardware-caveat vocabulary (UC25HQ80, newer
   panels) sourced from Dinghy/h1 docs (A9).

### SPEC.md changes recommended (consolidated)
- §6: broaden `identity` pattern; add optional `ident_range`; add `data_license` polling-etiquette note; catalog `notes` vocabulary for test levels.
- §7.1: `app-release.yml` delegates to `zvenson/fm1-build@v1` (hub-reviewed tag; retain submodule + lockfile logic in `build:` input); add prepare-job guards (A4).
- §5.1/§7.3: replace "pin on first run" with committed `tools/toolchain.lock` (A6).
- §5.2: `build_app.py` gains `--emit-firmware-json` (A3) and stem/identity consistency assert (§4.7.3).
- §8/rescue: stock-route-reachable guarantee + caveat vocabulary (A9).
- §11: identity ledger upgraded to scripted hub-catalog diff + `reserved` PR (A1).
- Root: add `AGENTS.md` (A11); LICENSING.md format → X0X provenance table (A7).

---

## Appendix — evidence index

- Hub cards parse: `~/.hermes/cache/web/hub_entries.json` (+ `parse_hub.py`).
- Live hub catalog: `research/deep/hub_catalog.json` (CC-BY-4.0; `reserved`, `base`, `ident`,
  `provCheck` fields inspected directly).
- Repo metadata/trees/releases: `research/repos/<owner>__<repo>.json` (26 repos).
- Raw artifacts (workflows, `fm1.toml`s, `firmware.json`s, build scripts, LICENSING tables,
  Dinghy API/MAKE-IT-YOURS, fm1-build README+workflow, fm1-emu `hub_catalog.mjs`):
  `research/deep/*`.
- Key external facts: fm1-build badge policy (fm1-build README, quoted above); hub listing
  process (Dinghy `docs/MAKE-IT-YOURS.md` §5, fetched); CUdGEL/altstrument listing gap (web
  search, 2026-12-23); JIANT is a GitHub fork of `hugelton/Felucca` (`gh api` `.source`).
