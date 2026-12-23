# SUBTEST — precision subwoofer/LF test instrument for FM-1 (v0.1, beta)

An overlay app for [SubFM-1](https://github.com/subsubl/SubFM-1) / M-VAVE FM-1: five calibrated
low-frequency test generators with the numbers on screen, and every parameter change riding a
glide or ramp so nothing ever clicks. Working title owned by the project owner (renames are
pre-tag free; all strings are centralized in `app.json`).

Binding plan: [`SUBWOOFER-MASTERPLAN.md`](https://github.com/subsubl/SubFM-1/blob/main/plans/SUBWOOFER-MASTERPLAN.md)
(concept, generators G1–G5, controls, screen, budget math, verification ladder V1–V5, AC-S criteria).
This README is the bench card: what was built, what was *measured*, and what remains.

**Status: T1+T2 complete and verified on host (V1–V4 green). Channel `beta` until proven on real
hardware (V5, owner bench).** No tag, no release, no identity publication happened from this work.

---

## 1. What it does — generators G1–G5 (masterplan §2)

| Zone (KNOB3) | Generator | Measured behavior (host render, see §6) |
|---|---|---|
| SINE | Log-spaced sine 20.0–200.0 Hz, 128 rungs + Q8 intra-rung lerp; ±12-semitone cumulative trim via white keys; ±50-cent fine trim (KNOB4) | fundamental within 0.02% of table-exact value; THD+N −116.3 dB; crest exactly √2; DC ≈ 0 |
| SWEEP | Full log sweep 20→200 Hz, exact-counter Bresenham over one decade; duration 1.07–19.07 s (default 10.0 s); mid-run knob bends change slope, position/phase stay continuous; fade-in/out ramps; musical stop at the top | endpoint lands on 200.0 Hz by construction (measured 200.01); trajectory points within 3.5% of the log model |
| BURST | Ramped impulse train: envelope rise ~3 ms, N isolated cycles (1–16 via KNOB4), fall ~10 ms, then exact-zero stop; **absolute polarity reference: first half-cycle is positive** (the dot on the logo mark) | measured freq within 0.3% of prediction; cycle count exact (trace `bu=12/12`); first quarter-cycle mean +9457 (positive-first ✓); silence exact after auto-stop |
| NOISE | Pink-*ish* noise: documented integer first-order approximation — uniform xorshift32 drive through a slewn one-pole low-pass, corner 30 Hz–3 kHz (100×) via KNOB4; crest compensation holds a fixed RMS target across all corners | RMS 3015 vs closed-form prediction 3011 (0.13%); band-power tilt decreases upward as a one-pole must. *Not* true 1/f — one pole, documented as approximate per masterplan G4 |
| IMD | Dual-tone probe: f1 (the knob frequency, semitone+fine trimmed) + 7000 Hz exact, fixed 4:1 amplitude ratio (Q15 gains 26214:6553), linear chain — any intermodulation products come from the device under test, not the firmware | f1 measured exact to prediction (28.20 Hz); f2 = 6999.97 Hz; ratio 12.18 dB vs 12.04 design (Δ0.14 dB < 0.5 tol) |

Controls: KNOB1 frequency (log ladder + glide portamento), KNOB2 level (−48…0 dB, Q15 gain table,
per-sample master-gain glide), KNOB3 pattern zone (five zones, boundaries at detents 26/52/77/103),
KNOB4 contextual (fine trim / sweep duration / burst cycles / noise corner). White keys = cumulative
semitone trim (±12, clamped, persists until HOME). PLAY toggles run; HOME = silence-with-fade
(~800 ms bounded ramp to exact zero, then trim resets). Optional **experimental USB-MIDI** trigger
(note→frequency folded into the band, CC7→level) guarded so host tests never depend on it — the
acceptance script (`scripts/hello.txt`) deliberately never exercises it (masterplan D3 default kept).

Screen: big frequency numeral + HZ unit, dB-ish level bar, pattern name, state glyph (filled =
running, half = fading, outline = stopped), contextual KNOB4 line, four knob tracks — drawn through
platform gfx/lcd calls only, using the **existing palette tokens** (`gfx.c` semantic slots
`C_HI/C_AMB/C_GRAY/C_DIM/C_LINE` over the night-blue house ground). The base never initializes
`pal[]`, so `app_main` selects the amber ramp once at boot (matches the loader-screen identity
colour); a future COLOR menu overrides freely. Canvas strips stay ≤ 60 rows (platform pool is
240×64). Redraw-on-change with throttles (RULES.md: a full screen is 115 KB over SPI).

**Storage: none in v0.1** (masterplan decision — keeps `store.h` untouched, zero anchor risk).
Consequence for the Audio Guarantee contract: C4's `output_silent()` erase-routing obligation does
not apply to this app; everything else rides the P-policy mapping below.

## 2. Audio Guarantee compliance (fm-1-subcore `docs/APPS-INTERFACE.md` + AUDIO-GUARANTEE-SPEC)

- **C5 click-free parameter plane**: every ISR-visible parameter (gain, increment, noise coefficients,
  envelopes, zone swaps) changes only through glides/ramps/dips; instantaneous swaps happen exclusively
  at envelope zero (pattern-swap dip; re-trigger is a dip-to-self). Grep-auditable: assignments to
  active envelopes/inc/filters occur only inside primitive branches. Local Q15 primitives carry
  `TODO(audio-phase-1)` comments where core helpers will replace them when Phase-1 lands.
- **P1** idle = explicit zeros, full fill of every frame of every half (overrun-safe `app_audio()`
  loop per contract; no partial fills, no dependence on buffer history).
- **P3/P4** starvation semantics: HOME and auto-stops fade to **exact zero** with bounded ramps
  (measured max sample-delta during fade: 2320 < 4096 bound); re-entry from faded state ramps up
  (faded re-entry ≥ 2 ms requirement comfortably met by the 10 ms attack). No raw hard-edged zeros
  anywhere — the detector's GAP class stays clean (verified, §6).
- **Underrun policy**: the engine renders ahead-of-demand inside each half and the platform handles
  shedding; this app never blocks, never allocates per-sample, and its worst-case per-sample work is
  bounded (the sweep catch-up loop is provably ≤ 2 iterations — unit-tested across the whole den range).

## 3. Identity mechanics (read carefully before any tag)

- `app.json` declares `product: FM-1_650` — the **dev-build identity**. SubCore's `tools/build.py`
  derives identities mechanically: dev builds carry `board_prefix + "0"` (= `FM-1_65`, the shared,
  never-published dev slot — TWOOP ships the same dev identity; adjacency is inert per
  `docs/IDENTITIES.md`), and `--release X.Y` yields `board_prefix + Y`. Verified against package
  bytes: this app's dev package decodes to `FM-1_650` from the loader-mark block (§6 V2).
- **The reserved id `FM-1_652` (masterplan §3) lands when the first release is cut as `--release 0.2`**
  (identity minor = release minor digit). This mapping is flagged for T5 release choreography:
  `app.json` version reads `0.1` (engine scope), so either the first tag is `0.2`, or the owner
  renumbers/re-allocates at tag time. Do not tag without re-running the probe (§7 notes).
- `STORE_MAGIC 0x5250E66E` — derived with `new_app.py`'s formula for id `subtest`; distinct from
  TWOOP's `0x54574F50` by construction (settings can never cross-read).
- `min_subcore: subcore-v0.1` = the committed submodule pin (`b55d31c`). The engine is written to the
  v0.1/v0.2 common API surface and is verified building **and** host-rendering against BOTH the pinned
  v0.1 tree and the fm1-dev `subcore-v0.2`-era tree (`d4fa121`). The gitlink bump is a coordinated-wave
  act and was deliberately NOT committed here (masterplan sequences it after the identity-lockstep wave).

## 4. Build & reproduce (exact commands used, including environment workarounds)

```sh
# device build + host render + identity verification (one command):
cd ~/workspace/SubFM-1-app
env -u PYTHONPATH -u PYTHONHOME \
  PATH="$HOME/.hermes/installs/<install>/environments/<env>/venv/bin:$PATH" \
  python3 tools/build_app.py subtest --host-tests
# outputs: build/subtest.fwsc (+ .sha256), build/subtest/firmware.json,
#          build/host/subtest/{subtest.wav, subtest-screen-*.png}

# discontinuity audit (validated tool, SubFM-1-audio):
env -u PYTHONPATH -u PYTHONHOME python3 ~/workspace/SubFM-1-audio/glitch_detect.py \
  build/host/subtest/subtest.wav --json

# spectral verification (this app's own checker, mirrors the engine pipeline from the tables):
cd apps/subtest && env -u PYTHONPATH -u PYTHONHOME python3 scripts/spectral_check.py \
  ../../build/host/subtest/subtest.wav --json /tmp/spectral.json

# constant-table drift guard + unit suites:
python3 scripts/gen_tables.py --check                      # embedded block == fresh regeneration
python3 -m unittest discover -s apps/subtest/tests         # 14 engine-math mirror tests
python3 -m unittest discover -s tests                      # repo-root suite, unaffected (20/20)
```

Honest tooling notes (no fabrication, no shortcuts):

- **Environment**: the Hermes-managed venv python (3.14) has working Pillow but no numpy; the system
  python (3.13) has numpy 2.5.2 but a leaked `PYTHONPATH` makes its PIL import fail (`_imaging`
  mismatch). Builds/host-tests therefore ran with the venv python on PATH and `PYTHONPATH`/`PYTHONHOME`
  unset; detector/checker/tests ran on the clean system python. `scipy` is absent — `spectral_check.py`
  uses numpy rfft + parabolic peak interpolation only (nothing scipy-shaped is needed).
- The host compile flag is **`-DDINGHY_HOST`** (Dinghy lineage). Typing `-DDINGTY_HOST` silently takes
  platform.c's device branch and fails with `csync` assembler errors — cost an hour of archaeology;
  byte-compare guard names before trusting a "define isn't working" mystery.
- Trace harness: `cc ... -DSUBTEST_TRACE` builds the engine with stderr diagnostics (event dequeues,
  state-change dumps, per-sample heads of halves). Never compiled into device or release builds; it
  caught three of the five bugs below. Repro pattern: scratch-mirror the submodule tree, overlay
  `src/app.c` onto `firmware/src/dinghy.c`, run `tests/run_host.sh` with your script.

## 5. Constant tables (`scripts/gen_tables.py`)

Offline float reference math embedded between GENERATED-TABLES markers as `const` per RULES.md and
SILICON-AUDIO-DOCS §5.2 ("build replaces boot") — the firmware computes no transcendentals at runtime.
`--check` verifies the embedded block equals a fresh regeneration (byte-level drift guard, wired into
the unit suite). 33+ invariants gate every write: sine antisymmetry/peak, ladder endpoints &
monotonicity, gain↔dB pairing measured against the EXACT scale (two separate bounds: Q15 rounding and
readout quantization — comparing against the rounded readout conflates rulers, a calibration lesson),
noise crest-compensation band targets, semitone-fold equivalence, sweep-endpoint integrality, and
`sin_values_fit_int16` (see bug F1 below). Regenerate only via `--write`; never hand-edit the block.

## 6. Verification ledger (real runs, real outputs — nothing simulated)

All numbers below come from the artifact built against the **pinned** submodule tree (`subcore-v0.1`,
`b55d31c`) on 2026-12-23.

### V1 — build guards: GREEN
```
ok  .ram_text: 916 insns, no calls
ok  image 62940 B of 581564; RAM .data+.bss 12320 B of 98304; pool 30720 B of 344064
ok  register access: hal/ only (src/, loader/ clean)
```

### V2 — full build + package identity: GREEN
- `build/subtest.fwsc` — **611,892 B**, sha256
  `7e9bdc402291487a0079c83e7da314693bb220a08968883b11224432c02790a4`
- `build_app: verified identity 'FM-1_650' decoded from the package bytes; loader mark present`
- Earlier identical-verdict builds against the materialized `subcore-v0.2`-era tree (`d4fa121`)
  confirm dual-tree compatibility (that era produced sha `afaeb1ed…`/`7ab2a103…` pre-final-fixes;
  the pinned-tree artifact above is authoritative).
- Gitlink untouched throughout: `git ls-files -s firmware/subcore` → `160000 b55d31c…` unchanged;
  parent repo status shows only the additive `apps/subtest/`.

### V3 — host render + spectral verification: GREEN (21/21 checks)
Render: `build/host/subtest/subtest.wav` — 7,972,908 B, 1,993,216 frames (45.2 s), stereo 16-bit
44.1 kHz, sha256 prefix `0c3bee8e…`; 12 screen PNGs beside it. Driver script: `scripts/hello.txt`
(panels only; MIDI path deliberately never exercised; every knob move spaced so glides settle —
the detector then sees glide-mediated transitions, never steps). Representative measurements
(full JSON: rerun `spectral_check.py`):

- SINE default: 60.390 Hz measured vs 60.400 table-exact (0.017%); peak amplitude **exactly**
  GAIN[100] = 10120; crest 1.414 = √2; DC −8.7 LSB-mean; worst harmonic 2–8 at **−116.3 dB** rel.
  fundamental (limit −55; 512-pt lerp theory ~−84 — measured far better).
- Trimmed SINE (net −1 semitone): 49.269 vs 49.300 predicted; level peak exactly GAIN[104] = 12045.
- Sweep: 21.33 Hz @ t=16.0 (trajectory tol 5%), 65.84 @ 20.9 (3.5%), endpoint plateau **200.01 Hz**
  (exactness claim); vision-checked screen at 16.6 s reads 23.7 Hz — matching 20·10^0.075 to 0.1 Hz.
- Burst: 27.78 vs 27.70 Hz (0.3%), onset detected 34.006 s, first-quarter mean **+9457** (positive
  polarity reference holds), auto-stop tail max = **0** (exact zero).
- Noise: RMS 3015 vs compensated closed-form 3011 (0.13%); FFT band power below-corner [253,506 Hz]
  1.17e14 vs above [2022,4044 Hz] 1.16e14 — decreases as a one-pole must (near-parity is physically
  correct here: integrated band width compensates the 1 kHz-corner rolloff; the check compares
  powers, not PSDs).
- IMD: f1 28.20 Hz = prediction exact; f2 6999.97 vs 7000.00; amplitude ratio 12.18 dB vs 12.04
  design (Δ0.14 dB). Linear chain ⇒ products in a DUT come from the DUT.
- HOME fade: max sample-delta 2320 (bounded ramp, no step); post-fade max = **0** (exact zero).
- Pre-trigger silence 5.90–5.995 s: max = **0** (idle writes exact zeros; an early transient seen in
  the first buggy build disappeared with the fixes — see F1/F2).

### V4 — discontinuity detector (dogfooded early, as the task demands): GREEN with adjudications
`glitch_detect.py` verdict progression across the session (each pass real, each fix real):

| Pass | Engine state | Verdict |
|---|---|---|
| 1 | first correct-looking build | JUMP 14396, BLOCK 242, STEP 2 → **F1+F2 found** (below) |
| 2 | after F1/F2 fixes | JUMP **2**, BLOCK 0, STEP 1160 → **F3 found** (dip race) |
| 3 | after F3 fix | STEP 1162 only — defect classes all zero |
| final (pinned tree) | shipped engine | **STEP 1130 only; JUMP/BLOCK/GAP/REPEAT/CLIP = 0** |

**STEP adjudication (documented judgment, per the detector's own docs):** STEP flags adjacent
256-sample block-mean shifts > 4096 with both halves non-silent. For sustained content below
~172 Hz (period > one analysis block — the entire purpose of this instrument), a partial-cycle
block mean swings up to ±0.81·A as phase walks the block grid; at A ≈ 10–12 kLSB that exceeds the
threshold without any edit or discontinuity. Evidence these are beats, not defects: heavy clusters
sit in **zero-event steady-tone windows** (e.g., 184 STEPs at t=18–20 s during a pure sweep pass —
no script event nearby); values oscillate in sign (`10323→415`, `−10674→282`) instead of shifting
monotonically; and every class that targets true discontinuities (JUMP/BLOCK/GAP/REPEAT/CLIP) is
clean. The detector was validated on musical fixtures whose fundamentals sit above the artifact
zone; LF test material sits inside it by design. Adjudication: accepted, with the physical account
above as the record. (Residual genuine-transition STEPs at fast knob/key events are expected too:
smooth ≠ stationary, and a 2 ms trim portamento re-phases the beat pattern within a block.)

GAP note: intentional silences (between segments, post-fade) all have ramped edges (attack/release/
dip/HOME), so they never present as hard-edged gaps; P3's faded-re-entry requirement is respected.

### V5 — device verification: PENDING (owner bench)
Channel stays `beta` until: USB-Audio enumeration on real hardware, knob latency/feel, WDT behavior
under sustained render, the experimental MIDI path (never host-provable by design), and audible
confirmation of the polarity/burst behavior at level. See §9 for the suggested protocol.

## 7. Bench-card notes (archived evidence)

**Identity collision probe (AC-S2), run 2026-12-23, verbatim output** — `python3 tools/make_catalog.py
--check-identities FM-1_652` from `SubFM-1-sys` (read-only; offline via today's hub cache):

```
make_catalog: hub catalog source: cache hub-catalog-2026-12-23.json (fetched 2026-12-23 01:21 UTC)
make_catalog: 1110 specific claims, 22 generic-placeholder claims (non-exclusive, reported only), 7 reserved entries
  FM-1_652: FREE
note: 22 entries carry catch-all idents like FM-1_\d{3,8}; they are placeholders (they match every identity), so they neither grant nor block a claim. If the hub ever enforces them exclusively, re-run this check with the hub maintainers.
make_catalog: 1 candidates -> 0 blocked, 0 soft-flagged
```

Exit code 0. **This is a candidate probe, not a claim**: re-run at tag time (catalog moves daily);
publication requires the owner's identity-lockstep wave.

**Provenance hashes (files as frozen for commit):**

| File | sha256 |
|---|---|
| `src/app.c` | `f8bcf9ed2c00a0d90ba40d2497d6b9232c6365b8a2410560baeae248639c966c` |
| `logo.svg` | `7c6867becebd765d7427b3eeb88813f5965b0e15b64bb97c3021a2b35d0952c5` |
| `scripts/hello.txt` | `d2758785444c656358c2e8c2d86f4ee130acaee68837c4192bd3959a148fddf3` |
| `scripts/gen_tables.py` | `40fbf7926e2c3b1449d6d6367c42e9dc11532231f2b12abee36f3174a56421ec` |
| `scripts/spectral_check.py` | `4a4c79cb1f0e946a6d2fcd9e0afb6fd971f2b793aaa7e0fb63f760993c4dde5b` |
| `tests/test_engine_math.py` | `4c3ad03a87c77acb2107cf0664ef386dcd9b192e2c33855264a6574aee933984` |
| `screen.png` (representative render, SINE page) | `f95efca237918893486c57723886f3d7e7bb89e170dd4c73fed46d4689f48303` — copied from `build/host/subtest/subtest-screen-6800.png` |

**Vision checks (character-level, rendered screens):** SINE page reads `SINE`, `60.4 HZ`, `-10.2`,
`FINE +0CT`, filled state glyph, four knob tracks at 48/79/8/50% — all matching engine state
(detents 61/100/10/64; GAIN[100] = −10.2 dB). Sweep page reads `SWEEP`, `23.7 HZ`, `-8.7`,
`DUR 10.0 S T-1` — the numeral matches the log-trajectory prediction to 0.1 Hz. No garbled or
clipped text remains (an early `FINE 00CT` sign-slot artifact was found by vision check and fixed;
`+0CT` is the intended constant-width cents readout).

## 8. Dogfood forensics — five real bugs measurement caught (and the regression cover for each)

Nothing here was known a priori; every row is symptom → detection method → root cause → fix → cover.

| # | Symptom (measured) | Caught by | Root cause | Fix | Regression cover |
|---|---|---|---|---|---|
| F1 | Whole render unipolar: min pinned to 0, DC +9132, amplitude ≈ 1.8×, h3 > h1, period intact | Detector pass 1 (JUMP 14396) + waveform dump + differential diagnosis vs TWOOP render on the same rig | `SIN` emitted as `uint16_t` but initialized with negative Q15 values → stored mod 2¹⁶ (+65536 offset) → lower half-cycles rendered as shifted-up positives | Emit `int16_t`; generator invariant `sin_values_fit_int16` | `TableIntegrity.test_sine_table_is_signed_and_symmetric`; W1 crest/DC/amplitude checks |
| F2 | Master gain stalled 511 LSB short of target; knobs settled one detent low (documented defaults never actually played) | `SUBTEST_TRACE` state dumps (`gl=9179 lvlT=9690`, `kn=[60,99,9,63]`) | Integer slew `d >> shift` truncates to **zero** when \|error\| < 2^shift — glide freezes forever; same class in knob smoother | `slstep()`: ±1 minimum-step floor → monotone convergence into the snap window, applied at all four glide sites + knob smoothing | `SlewConvergence` (2 property tests incl. the exact measured dead-zone values) |
| F3 | Single 8510-LSB JUMP exactly at the running zone-change (both channels), signal cut at ~84% envelope | Detector pass 2 + sample-level waveform dump around the jump frame | Zone-swap race: `e->zone` updates only at dip completion, so the block right after `start_dip` re-fired the condition and fell into the **silent-swap** branch mid-dip → `zone_reset()` snapped phase at non-zero envelope | Guard zone detection during `ST_DIPO/ST_DIPI` (requests defer to dip completion; one transition at a time) | Detector re-run (JUMP 2→0); comment records the measurement |
| F4 | Fast sweeps ran ~39% longer than declared (k4≥124: 1.49 s instead of 1.07 s); top four KNOB4 detents did nothing new | Unit-test mirror of the Bresenham contract (`test_reaches_endpoint_exactly_at_declared_duration`) | Single-subtraction Bresenham diverges when per-sample increment (65536) exceeds `den` → position rate caps at 1 rung/sample → trajectory stretches to 65536 samples | Bounded catch-up loop, proven ≤ 2 iterations over the table's den range; test asserts exact landing sample count for k4 ∈ {0,64,97,123,124,126,127} | `SweepBresenham` (3 tests incl. iteration-bound proof across all 128 detents) |
| F5 | Host renderer **hung** (timeout-killed; no wav rewritten) after F4's fix | Timeout-gated fast verify harness | The catch-up `while` met `sw_den == 0`: the refresh was gated on `zone==Z_SWEEP && st==ST_RUN`, so the first samples after a dip-completion swap ran on the boot-zero value; old single-subtraction code degraded benignly (≤31-sample crawl — which is why the pre-fix render passed tolerance checks!), the new loop spun forever | Ungate the per-block refresh (valid from the first block; cost = one mul+div per 32 samples) + hard 3-iteration cap so corrupted states degrade, never spin | Full-render timeout gate in the verify flow; comment records the hang |

Meta-lesson recorded for the playbook: **tolerance-based audio checks can hide real defects** (F5's
precursor crawled ≤ 31 rungs — inside W3's 3.5% tolerance). Exact-count assertions (unit tests) and
structural invariants (generator gates) caught what ears-and-tolerances missed.

Suite status: `apps/subtest/tests` 14/14 OK; repo-root `tests` discovery 20/20 OK (additive, unaffected);
`gen_tables.py --check` green at freeze.

## 9. Remaining T3/T4 work (verifier children — not done here)

1. **V5 device protocol** (owner bench): flash `build/subtest.fwsc` (identity FM-1_650 dev package);
   verify USB-Audio enumeration + format negotiation; exercise knobs/keys against this README's
   measured expectations; listen for the burst polarity reference (first half-cycle positive) against
   a polarity-known connected sub; run the experimental MIDI path (host can't prove it by design);
   observe WDT behavior under sustained render; then flip channel off `beta` per owner decision.
2. **Release choreography (T5)**: first tag as `--release 0.2` to land identity `FM-1_652` (§3), OR
   owner renumbers; re-run `make_catalog.py --check-identities FM-1_652` at tag time (catalog is daily);
   coordinate the submodule-pin wave (v0.1 → v0.2+) together with the identity-lockstep — both are
   tracked-pointer acts outside this additive branch.
3. **Site/catalog integration**: firmware.json sidecar is produced (`build/subtest/firmware.json`);
   site listing + `screen.png` placement follow the twoop pattern once the owner approves naming.
4. **Phase-1 core helper adoption**: replace local Q15 glides/dips with the core shed-with-fade and
   master-gain helpers when they land (TODO tags mark every substitution point).
5. **Optional EXP-1-style device perf harness**: measure real ISR headroom with the sweep catch-up
   active at k4=127 (host budgets are green; device confirmation is the honest last mile).
6. **Stress-script variants** for future detector runs (e.g., rapid zone-hopping to hammer the dip
   deferral path; MIDI spam within the experimental guard).

## 10. Lineage & license

Built on SubCore (fm-1-subcore), inheriting the Felucca → SLOOP → Dinghy lineage: platform (C) Leo
Kuroshita / Hugelton Instruments; SLOOP changes (C) isod89; Dinghy/OberVave (C) zvenson. Loader-screen
idea by Skiff/illuminus5. Terminus font ter-u16n (C) Elias Hanzer, SIL OFL 1.1. JieLi SDK components
(Apache-2.0) are build-time only; no M-VAVE binary SDK is linked, per house rule.

The SUBTEST engine, constant tables, spectral checker, unit tests, and mark are **original work**
(C) 2026 SUBTEST contributors (Prometheus lab) — GPL-3.0-only, like the rest of SubFM-1 apps.
Logo is original geometry (waveform-in-circle; the designburg signet is not reused). Not affiliated
with M-VAVE; "FM-1" refers to compatible hardware. See `LICENSING.md` at the repo root for the full
matrix. Trademarks belong to their owners; this project is a community effort.
