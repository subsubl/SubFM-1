# M2 Borrow Map — HYBRID-A structure borrowing, SubFM-1 side

Status of every BEST-BASE-MEMO M2 ("design language lands + declarative layer")
structure (written on `feat/m2-structures`; humanized in the 2026-12-23 licensing
wave). Hybrid-A rule in force: **borrow structures and conventions, not code** —
anything borrowed at code level must carry its license header verbatim, and
nothing here borrows code. Hard scope rule for this wave: **SubFM-1 only** — the
Audio Phase-1 builder is mid-flight in `fm-1-subcore`, so all subcore-side M2
items are PARKED on the board until that merge lands.

Precise line-level provenance lives in internal research dossiers (the learn-from-13
study, the ecosystem recon, the best-base memo); this public map names origins at
project level. The human-facing ledger — who made each origin and what we took —
is [`CREDITS.md`](CREDITS.md).

| M2 structure | Origin (project level) | Status here | Next action |
|---|---|---|---|
| **Declarative config** (one commented per-app config drives build + hub manifest) | **fm1-base** (Charles Vestal) — the "little config a firmware needs" structure: its parser, field semantics, schema and screenshot rules; seen consumed in the wild by **h1** (Jake Handy) and **AMB-1** (ecosystem recon §4.2) | **implemented-here** (safe slice): `tools/app_manifest.py` validate/normalize/emit-manifest over `apps/<id>/app.json` — optional `boards` (validated vs the LIVE catalog.schema.json enum), `features` kebab convention, new `screenshots` + `assets` ledger cross-checked both directions against the budget gate's own scanner; docs section in `ADDING-AN-APP.md`; refusal paths unit-tested | Owner review; if the hub wants our exports, point consumer tooling at `build/<id>/firmware.interop.json`. `make_catalog.py` surfacing of `screenshots`/`assets` stays FLAGGED (emitter alignment, house rule) — not wired. |
| **Profiler hooks** (ISR span profiler head; publish ISR headroom % every CI run) | **melodee** (Kerem Kilic / keremimo) — the span-profiler head with peak-held histogram, mirrored with attribution; steering order from the best-base memo: phase spine first, instrumentation alongside it | **absorbed-into-Phase-1-pending**: the profiler head rides the fm-1-subcore Audio Phase-1 spine; no SubFM-1-side hook exists or is wanted — our CI has no audio ISR to profile. Board PARKED until Phase-1 merges (scope rule 1) | After Phase-1 merge in fm-1-subcore: mirror the span-profiler head with attribution, add host unit tests, then surface headroom % in the subcore CI report. Re-evaluate whether SubFM-1 hub pages want to display it. |
| **Golden-hash CI** (committed golden baselines; byte-identical rebuilds; pixel-identity animation-endpoint goldens) | **jangada** (zednaked) — byte-identical second-build compare in CI; **Skiff** (illuminus5) — golden baselines + target-budget files; **ghoulbox** (Jason Persinger) — pixel-identity animation-endpoint goldens; the kit-ui UI-golden harness is the fm-1-subcore-side vehicle. OUR existing precedent: img2subcore round-trip + golden-hash checks already gate asset bytes deterministically | **parked-deps-on-Phase-1** for the *animation/UI* golden extension: the render rigs (kit-ui host-sim goldens, PPM capture) live subcore-side and are entangled with the Phase-1 audio/UI boundary work. The *asset-byte* golden part is ALREADY implemented-here via the converter suite + licence ledger | After kit-ui + Phase-1 land: extend the converter-suite goldens to rendered kit-screen PNG hashes (PREVIEW-LOOP strips are natural candidates), and wire a second-build byte-compare into the app-release workflow IF owner approves workflow edits (workflows untouched this wave). |
| **Sliced-erase discipline** (erase in slices interleaved with audio windows; suspend/resume protocol during erase) | **felucca-bsp** (Hügelton Instruments) — the suspend/resume erase windows (FLS_SUSPEND / FLS_RESUME opcodes, a ≥200 µs quiet-time floor per slice, UC25HQ80-family erratum caveat) and the silent-moment service that interleaves writes into audio dropouts; sector-at-a-time erase routed through the tail-aware silent-moment gate | **parked-deps-on-Phase-1**: this is fm-1-subcore firmware territory (flash driver + audio deadline scheduler). Zero SubFM-1-side surface — we ship no firmware. HARD SCOPE RULE 1 forbids touching it while Phase-1 is mid-flight | Parked on board. When Phase-1 merges: route any future SubFM-1 flash-touching tooling guidance through the same silent-moment discipline; do NOT vendor felucca-bsp code without the MPL-2.0 header + attribution line verbatim. |

## What this wave deliberately did NOT borrow

- fm1-base's **closed tag/feature vocabularies**: adopting them would refuse
  existing SubFM-1 apps (additive-only rule). Our vocabulary stays open; `validate`
  enforces only casing hygiene on `features`.
- A **second config file** (`fm1.toml` proper): our carrier stays `app.json`.
  Emitting an fm1-compatible export exists behind `emit-manifest` because it is
  cheap once the model exists — input side stays one file.
- fm1-base's **build-flag semantics** (`ble=`/`wifi=`/`o2=` drive their CMake
  feature matrix): SubFM-1 anchors are frozen by design (WP-B); app-level build
  composition is SubCore's business, not the hub's.
- Any **code**, anywhere: structures and conventions only (Hybrid-A).

## Suite state at delivery

root unittest 113 OK (85 baseline + 28 new `test_app_manifest`), md node suite
13/13, play node suite 13/13, flasher baseline 21 pass / 0 fail / 11 skipped
(parity), py_compile clean, workflows untouched, `make_catalog.py` untouched
(emitter-alignment flags live in the PR body per house rule).