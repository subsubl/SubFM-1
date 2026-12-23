# Building SubFM-1 apps

Everything an app needs is in this repo: the pinned SubCore base (`firmware/subcore`,
git submodule), the overlay builder (`tools/build_app.py`), and the app itself
(`apps/<id>/`). One command produces an installable `.fwsc`.

## Prerequisites (once)

1. **Linux x86-64** (or Docker: every tool runs in a `linux/amd64` container via
   `JIELI_DOCKER=1`, image `debian:bookworm-slim`, override `JIELI_DOCKER_IMAGE`).
2. **Python 3.9+ with Pillow**: `pip3 install Pillow` (host-render tests convert
   PPM screens to PNG; packaging itself needs no Pillow).
3. **JieLi toolchain** (clang 4.0.1 for `pi32v2`, Linux x86-64 only):

       sh firmware/subcore/tools/get_toolchain.sh     # -> ~/.jieli/toolchain

   Downloads from `https://pkgman.jieliapp.com/s/linux-toolchain` (today it leads to
   `jieli-linux-toolchains-20260730.1.tar.xz` on Aliyun OSS).

   **Recorded tarball SHA-256 (T1b, measured 2026-12-23):**

       a1545cddbc451a06bac43eb5cd96d831470c42a97c5c0b1f98879a20fc7647bd

   Dual-source corroboration: the same value is independently pinned by
   `zvenson/fm1-build@v1` (`JIELI_SHA256`), the shared CI builder whose attestation
   earns the hub's "built from source" badge. `tools/build_app.py --check` compares
   a local tarball (`JIELI_TC_TARBALL=...`) against this pin; CI fails loudly on any
   drift (SPEC §7.3: different bits => fail, never silently rebuild).
4. **JieLi AC79 SDK** (Apache-2.0; only three files are consumed, none stored here):

       git clone --depth 1 --branch AC79NN_SDK_V1.2.1_2023-12-13 \
           https://gitee.com/Jieli-Tech/fw-AC79_AIoT_SDK.git ~/fw-AC79_AIoT_SDK

   Expected commit: `d179b4484759423312073f5fbb232501aa491047` (fm1-build asserts the
   same). The three pinned files and their SHA-256 (parsed live from the submodule's
   `tools/build.py` by `--check`, single source of truth):

       cpu/wl82/tools/uboot.boot        4e3b4c220dc96641cb5a723f41e68ce41d5261ae9434bb33fbd7f2c59976ded4
       cpu/wl82/tools/cfg_tool.bin      276579954f076886a6a7694f65dc71c034a63a2c204b76749065c0ac7b010d1b
       cpu/wl82/tools/cfg/eq_cfg_hw.bin 41167491bffed4651750719c973d2758adeb9021a5670d02d6a53c85ed80ea7d

   gitee drops connections intermittently — CI retries the clone 3x with sleeps; do
   the same by hand if it fails.
5. **Submodule**: `git submodule update --init --recursive` (or clone with
   `--recurse-submodules`). `build_app.py` detects an uninitialized submodule and
   prints this fix.

Environment overrides: `JIELI_TOOLCHAIN` (default `~/.jieli/toolchain`),
`AC79_SDK` (default `~/fw-AC79_AIoT_SDK`), `JIELI_TC_TARBALL` (for `--check` pin
comparison), `PYTHON`.

## Build

    git clone --recurse-submodules https://github.com/subsubl/SubFM-1
    cd SubFM-1
    python3 tools/build_app.py twoop                 # dev  -> build/twoop.fwsc (+ .sha256)
    python3 tools/build_app.py twoop --release 0.1   # rel  -> build/twoop-0.1.fwsc, identity FM-1_651
    python3 tools/build_app.py twoop --host-tests    # also renders WAV + screen PNGs natively (no hardware)
    python3 tools/build_app.py twoop --check         # prerequisites + pinned-hash assertion only

The builder (SPEC §5.2): materializes `build/ws/<id>/` (copy of the submodule +
your `src/app.c` overlaid onto the `firmware/src/dinghy.c` slot + identity
constants rewritten in the COPIED `tools/build.py`/`store.h`, each rewrite asserted
to match exactly once), runs the copied `build.sh`, renames outputs, computes
sha256, then **independently decodes the identity from the package bytes** and
checks the `FELUCCA-LOADER-1` mark — the build log's claim, the bytes, and
`app.json` must all agree or the build fails. `--host-tests` runs SubCore's
`tests/run_host.sh` on the overlaid engine (native `cc`; WAV + screen PNGs into
`build/host/<id>/`, which feed the site cards and hub submission). Every build also
emits `build/<id>/firmware.json` (fm1-base-schema manifest, interop with h1/AMB-1
hub submissions; `--no-firmware-json` to skip). Its optional `screenshot` field is
an absolute release-asset URL, emitted only when the build is an exact tag-release
context (`<appid>-v<X.Y>` ref inside Actions); otherwise the field is omitted
rather than guessed (AC-18). It must be set at emit time: `SHA256SUMS` and the
provenance attestation cover `firmware.json`'s digest, so any later rewrite would
break verification (Talos final-audit cosmetic C1-residual, fixed 2026-12-23).

Verified locally 2026-12-23: `twoop.fwsc` = 611,892 B, identity `FM-1_650`,
sha256 `a4ac7a71ec0c169ee40249325b2a9a5efcb3e7153ff75ba3728e313d95136eeb`;
`twoop-0.1.fwsc` identity `FM-1_651`, sha256
`dd4da991a86d3382399d7e514eb0d1c0e6e20630751332726ea0e0c7c4d391e5`; two
independent dev builds produced byte-identical sha256 (deterministic given the
same inputs — pinned toolchain, pinned SDK, no timestamps in the package).

Budgets enforced at build time by SubCore (fail early): code+const <= 568 KB (XIP),
RAM `.data`+`.bss` <= 96 KB, `.pool` <= 336 KB, stack 24 KB. `-Os` is mandatory
(with `-O2` the FM-1's USB-MIDI IN babbled — OberVave history). Integer-only math,
no 64-bit division, register access hal/-only (SubCore `docs/RULES.md`).

## Install

Web flasher (Chrome/Edge desktop, HTTPS): the SubFM-1 site's `/flasher/` page, or
deep link `?fw=twoop`. Desktop fallback (any OS with Python + pyusb/mido):

    python3 tools/fm1_install.py build/twoop-0.1.fwsc     # vendored from SubCore, GPL-3.0-only

Back up your device first (see `docs/RESCUE.md`). Always verify the SHA-256 of what
you downloaded against the catalog/release `SHA256SUMS` — the flasher does this for
you; by hand: `sha256sum -c`.

## New apps

    python3 tools/new_app.py scaffold myapp --identity FM-1_NN   # --identity REQUIRED

See `docs/ADDING-AN-APP.md` (full path incl. identity claiming and releases) and
`docs/IDENTITIES.md` (the identity ledger).

## CI

`.github/workflows/app-release.yml` builds tagged releases through the shared,
SHA-pinned builder `zvenson/fm1-build@v1` (resolved pin
`5ba8c359b1744cc53c4530b15eff52d0d5c1255b`, drift-alerted in CI; it SHA-checks the
same toolchain tarball and asserts the same SDK commit as above). Attestations from
that reviewed tag earn the Firmware Hub "built from source" badge. Pull requests
running the gate build affected apps in dev mode + host tests (no release side
effects); toolchain/SDK are cached per SPEC §7.1.

**Runner-verified upstream reachability (T1b, 2026-12-23, dry run
[51223043252](https://github.com/subsubl/SubFM-1/actions/runs/51223043252)):**
from a GitHub-hosted runner, `pkgman.jieliapp.com/s/linux-toolchain` answers
HTTP 200 and redirects to
`jl-update.oss-cn-shenzhen.aliyuncs.com/jieli-linux-toolchains-20260730.1.tar.xz`
(the exact URL fm1-build pins), and the gitee SDK tag
`AC79NN_SDK_V1.2.1_2023-12-13` resolves (tag object `b02c8c93`). The `reachability`
job re-probes both on every run and records the results in the run summary.
(The first dry run initially reported gitee FAIL — root cause was the probe itself
using `ls-remote --heads`, which never matches tags; fixed in `cc5ffb2`. Genuine
gitee flakiness is handled by the 3x-retry convention inherited from fm1-build.)

**Cross-machine determinism, proven:** the CI-built `twoop.fwsc` from that runner
run is byte-identical (sha256 `a4ac7a71ec0c169ee40249325b2a9a5efcb3e7153ff75ba3728e313d95136eeb`)
to the same package built locally on a different machine with independently fetched
toolchain + SDK. Same inputs => same bytes, everywhere.

**Local-build fallback (SPEC §7.4.1).** If gitee/pkgman/GitHub Actions are ever all
unavailable: any contributor with the prerequisites above produces byte-identical
artifacts (determinism verified locally *and* cross-machine, above), publishes via
the GitHub UI/web release with the printed SHA-256, and `catalog.yml` picks the
release up on its next run. A dedicated rolling `latest` mirror release (§7.4.2)
and a self-hosted runner (§7.4.3, owner option) remain documented escape hatches.

## Negative tests & verification evidence (AC-9)

`docs/VERIFY-EVIDENCE.md` is the recorded-evidence home: executed negative tests
(tampered toolchain tarball, deliberately-wrong expected hash, corrupted SDK
file — all fail closed with exit 5), the forced-cache-miss cold-build proof
(fresh pkgman download → pin check → fresh extract → byte-identical build),
the workflow injection audit (every `${{ }}` in executed script text, with
dispositions), the scaffolder rehearsal, and the full suite re-run table. Each
entry carries its exact command, verbatim output excerpt and exit code; copy
any command block to reproduce.