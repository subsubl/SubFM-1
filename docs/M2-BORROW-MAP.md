# M2 Borrow Map — HYBRID-A structure borrowing, SubFM-1 side

Status of every BEST-BASE-MEMO M2 ("design language lands + declarative layer")
structure as of this branch (`feat/m2-structures`, base f8b6487+). Hybrid-A rule
in force: **borrow structures and conventions, not code** — anything borrowed at
code level must carry its license header verbatim (memo §5.4), and nothing here
borrows code. Hard scope rule for this wave: **SubFM-1 only** — the Audio
Phase-1 builder is mid-flight in `fm-1-subcore`, so all subcore-side M2 items are
PARKED on the board until that merge lands.

Origins studied locally: `~/workspace/SubFM-1-base-study/scratch/{fm1-base,
felucca-bsp,Fune,dinghy}` clones + `research/learn-from-13-study.md` dossiers
and `research/ecosystem-recon.md`. Memo: `~/workspace/SubFM-1-base-study/
BEST-BASE-MEMO.md` §M2 (:159-166).

| M2 structure | Origin citation | Status here | Next action |
|---|---|---|---|
| **Declarative config** (one commented per-app config drives build + hub manifest) | fm1-base `template/fm1.toml` (:1-22); parser "the little TOML a firmware needs" `tools/build.py:518` (`parse_conf`, :521); field semantics `docs/FIRMWARE-JSON.md` (:3-20, :52 REQUIRED release keys, :56-66 tags/features closed vocabularies, :88-95 screenshot rules); schema `docs/firmware.schema.json`; wild consumption: h1 `research/deep/h1_fm1.toml` (font_trim/font_pack/cpu2_fallback/usb_serial/lcd_panel…), AMB-1 `research/deep/amb_fm1.toml`, examples `include`/`o2`/`sd`/`wifi`; recon §4.2 (`ecosystem-recon.md:149-155`) | **implemented-here** (safe slice): `tools/app_manifest.py` validate/normalize/emit-manifest over `apps/<id>/app.json` — optional `boards` (validated vs LIVE catalog.schema.json enum), `features` kebab convention, new `screenshots` + `assets` ledger cross-checked both directions against the budget gate's own scanner; docs section in `ADDING-AN-APP.md`; 28 unit tests incl. refusal paths | Owner review; if the hub wants our exports, point consumer tooling at `build/<id>/firmware.interop.json`. `make_catalog.py` surfacing of `screenshots`/`assets` stays FLAGGED (emitter alignment, house rule) — not wired. |
| **Profiler hooks** (ISR span profiler head; publish ISR headroom % every CI run) | melodee `firmware/src/audio_profile.h:8-59`, mirrored with attribution; dossier `learn-from-13-study.md:313-322` + adoption row :781; steering citation: BEST-BASE-MEMO M1 item 2 (:154) — *"span-profiler head (melodee-style, mirrored with attribution) + host unit tests before the Phase-1 audio spine grows"*; memo §Audio Phase-1 ordering note (:136-146 context) | **absorbed-into-Phase-1-pending**: profiler head rides the fm-1-subcore Audio Phase-1 spine (steering order: phase spine first, instrumentation mirrors melodee alongside it); no SubFM-1-side hook exists or is wanted — our CI has no audio ISR to profile. Board PARKED until Phase-1 merges (scope rule 1) | After Phase-1 merge in fm-1-subcore: mirror the span-profiler head with attribution, add host unit tests, then surface headroom % in the subcore CI report. Re-evaluate whether SubFM-1 hub pages want to display it. |
| **Golden-hash CI** (committed golden baselines; byte-identical rebuilds; pixel-identity animation-endpoint goldens) | jangada `ci.yml:24-26` re-run-compare byte-identical builds (dossier :788); Skiff `golden.txt`/`ui_golden/target_budget.txt` baseline discipline (:58, :542-546); ghoulbox pixel-identity animation-endpoint goldens `ui_test.c:2167,2303` (:694-695, :940); kit-ui PR#6 UI-golden harness = the fm-1-subcore-side vehicle (memo M2 item 1, :160); OUR existing precedent: img2subcore round-trip + golden-hash checks (`tests/test_img2subcore.py`) already gate asset bytes deterministically | **parked-deps-on-Phase-1** for the *animation/UI* golden extension: the render rigs (kit-ui host-sim goldens, PPM capture) live subcore-side and are entangled with the Phase-1 audio/UI boundary work. The *asset-byte* golden part is ALREADY implemented-here via the converter suite + licence ledger | After kit-ui PR#6 + Phase-1 land: extend `tests/test_img2subcore.py`-style goldens to rendered kit-screen PNG hashes (PREVIEW-LOOP strips are natural candidates), and wire a second-build byte-compare into the app-release workflow IF owner approves workflow edits (workflows untouched this wave). |
| **Sliced-erase discipline** (erase in slices interleaved with audio windows; suspend/resume protocol during erase) | felucca-bsp `chip/fm1_flash_api.h:36-38,51-62` (FLS_SUSPEND 0x75h / FLS_RESUME 0x7Ah windows; FLS_SLICE_US ≥200µs quiet-time requirement; UC25HQ80-family erratum caveat) + `chip/fm1_flash_slice.h`; dossier `learn-from-13-study.md:547` (Felucca's silent-moment service interleaves writes into audio dropouts; check_erase_order.py sibling family :539); memo M2 item 3 (:162): sector-at-a-time erase routed through the tail-aware silent-moment gate | **parked-deps-on-Phase-1**: this is fm-1-subcore firmware territory (flash driver + audio deadline scheduler). Zero SubFM-1-side surface — we ship no firmware. HARD SCOPE RULE 1 forbids touching it while Phase-1 is mid-flight | Parked on board. When Phase-1 merges: route any future SubFM-1 flash-touching tooling guidance through the same silent-moment discipline; do NOT vendor felucca-bsp code without the MPL-2.0 header + attribution line verbatim (memo §5.4). |

## What this wave deliberately did NOT borrow

- fm1-base's **closed tag/feature vocabularies** (`FIRMWARE-JSON.md:56-66`):
  adopting them would refuse existing SubFM-1 apps (additive-only rule). Our
  vocabulary stays open; `validate` enforces only casing hygiene on `features`.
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
