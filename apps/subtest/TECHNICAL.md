# SUBTEST — TECHNICAL.md

The engineering surface of apps/subtest. The musician-facing guide lives in `README.md`;
this file carries everything structural: control-routing rationale, menu state machine,
speaker-animation architecture, budget math, verification ledgers with verbatim outputs,
bug-class forensics, attribution and identity governance. Voice-split rule for this wave:
**mechanism words live here and in code comments; benefit words live in the README and in
`app.json`'s description/tagline** (those two fields feed `catalog.json` → site cards +
play-page copy on the next catalog regeneration — flagged, not edited here).

Status of this branch (`feat/subtest-gui`): GUI wave complete, all host proofs green,
device channel still `beta` pending owner-bench V5. No tag/release/publish act was
performed from this branch (§12).

---

## 1. Hardware map & control routing (rationale)

FM-1 panel inventory available to an overlay app: 4 knobs (ENC_KNOB1..4 = ids 2..5),
14 buttons, 27 note keys (12 white keys mapped), LEDs, USB-MIDI in, MASTER pot (platform's).

| Control | Play layer | Menu layer | Why routed this way |
|---|---|---|---|
| KNOB1 (id 2) | frequency (log ladder, glided portamento) | cursor down/up within page rows | frequency is the instrument's primary axis on the performance surface; inside the menu the same detent becomes a navigation step — one physical unit, one mental model per layer |
| KNOB2 (id 3) | level −48..0 dB | adjust selected row (one detent = one step, magnitude folded) | level is the secondary performance axis; row-editing reuses the SAME canonical position array (`KN[]`→`P[]`), so engine glides carry every edit and play/menu states can never diverge |
| KNOB3 (id 4) | pattern zone (five 25.6-detent bands: SINE 0–25, SWEEP 26–51, BURST 52–77, NOISE 78–102, IMD 103–127) | page forward (wraps) | zone stays a single canonical control (no SOURCE row in the menu — one control, one job; the menu tunes, the play layer chooses what to tune) |
| KNOB4 (id 5) | contextual per zone (fine trim ±50 ct / duration / cycles / bandwidth) | page back (wraps) | contextual knob unchanged on the performance surface; symmetric paging pairs naturally with KNOB3 |
| White keys (12) | cumulative semitone nudge ±12 (ISR-owned trim) | identical (global) | trim is transport-adjacent behaviour; gating it per layer would create two sources of truth |
| PLAY (btn 12) | trigger/stop toggle | identical (global) | sound is never held by the menu — audio precedence extends to input semantics |
| HOME (btn 8) | silence-with-fade (~800 ms bounded ramp; trim resets at exact zero) | identical (global); ignored while already silent (a fade needs something to fade) | unchanged v0.1 contract; the "ignored while silent" case is existing engine behaviour, documented not changed |
| SEL (btn 3) | opens the menu | closes it | ONE menu key keeps the mapping learnable; toggle semantics need no extra confirm |
| ENC_SELECT(0)/ALGORITHM(1)/PRESETS(6), OCT±, FX, ENV, LFO, EDIT, GLO, SAVE, ARP, SEQ, REC | unused | unused | deliberately unbound: fewer surprises, no collisions with platform expectations; documented here so future waves don't have to guess |
| MASTER | platform's USB-output trim | platform's | as always; never routed to the app |

Determinism rules (mirrored by `tests/test_menu_math.py::MenuNavigation`):
- one encoder take = one intention (magnitude folds to a single step; fast spins deliver
  repeated takes from the hardware, each its own hop);
- cursor clamps at page ends (never wraps within a page); pages wrap forward/back;
- cursor resets to row 0 on every page change;
- MRK_FIX rows accept the cursor and refuse edits (visible `(FIXED)` — refusal is designed);
- enum rows clamp at their ends (no wrap — deterministic, testable).

## 2. Menu IA & state machine

Eight pages (`PAGES[]`, declarative const table — the C side stays data, the Python mirror
stays rules, `DriftGuard` tests tie them together):

```
MAIN(0)      monitoring: readout + duo + body        rows: 0   (body shared with play layer)
TONE(1)      LEVEL[knob1]  FINE TRIM[knob3]          note: FOR SINE AND IMD ONLY
SWEEP(2)     DURATION[knob3]                         note: BAND FIXED: 20 - 200 HZ
BURST(3)     CYCLES[knob3]                           note: STOPS AFTER THE COUNT
NOISE(4)     BANDWIDTH[knob3]                        note: CORNER FROM 30 HZ TO 3 KHZ
IMD(5)       F1 TONE[knob0]  FINE TRIM[knob3]
             RATIO[fix "4 : 1 (FIXED)"]  F2[fix "7.0 KHZ (FIXED)"]
             note: WHAT YOU HEAR IS YOUR SUB
DISPLAY(6)   ANIMATION[ui0]  BACKDROP[ui1]  PALETTE[ui2]
             note: OFF DRAWS STILL PICTURES
INFO(7)      about card (no rows): name/version, built-on line, licence line, support id
```

Deviations from the proposed IA, each justified:
- **SWEEP exposes DURATION only.** The band 20..200 Hz is one decade BY CONSTRUCTION (the
  exact-endpoint Bresenham claim is a headline measurement — endpoint lands on 200.0 Hz by
  construction; measured 200.01). Start/end knobs would trade that away for nothing musical:
  the sweep's job is walking the whole band.
- **BURST exposes CYCLES only.** The engine auto-stops after the count (exact cycle counter,
  phase-wrap counting). An interval/repeat parameter would be new engine surface; PLAY
  retriggers — documented in the page note, not invented.
- **IMD exposes F1 (linked to the frequency knob — one canonical position via `KN[0]`),
  FINE, and the two fixed facts.** The probe's disclosure value IS its fixedness: ratio 4:1
  and f2 = 7 kHz exact are what make intermodulation products attributable to the DUT.
- **No persistence** (v0.1 honesty posture retained): DISPLAY choices are session-only;
  `store.h` stays untouched → zero anchor risk; knobs restart gentle; engine boots SILENT.
  Proving trivial+safe persistence was NOT attempted this wave (documented either way, per
  directive): it would touch the store contract, the boot path, and every app's settings
  expectations — coordinated-wave work, not an app-side add.

State transitions (all event-mediated through the existing 32-slot ring; main loop writes,
ISR drains — unchanged v0.1 discipline): SEL toggles `menu_on` + snaps the rolling readout
(c.3 page-change rule) + forces a full repaint; knob takes route by layer; row edits post
EV_CLRF/EV_CLRL when they touch frequency/level (panel-touch wins over MIDI overrides —
same semantics as play-layer touches).

## 3. Two reactive speakers — architecture & audio precedence

### 3.1 Signal path (numbers up, pixels never)

The audio ISR publishes **`pub_amp` = max |sample| of each rendered half** (Q15). That is
the entire ISR-side addition: two integer ops per sample (abs + compare), one volatile
store per half. No drawing, no allocation, no float, no branches into UI state. The main
loop alone smooths, eases and draws — kit law 1 ("THE ISR NEVER DRAWS") and law 4 (audio
precedence) honoured by construction: every pixel path hangs off `fm1_ms` wall-clock gates
in `app_main()`, and every tick is droppable (a skipped tick slows a picture, never sound).

Envelope chain (main loop, ≤25 fps cadence, `SPK_TICK_MS 40`):

```
pub_amp ──► target (milli, 0..1000)
              │  attack /4 per tick (SPK_ATK_SH 2) — the cone answers almost at once
              │  release /16 per tick (SPK_REL_SH 4) + linear pull (−6/tick below 256)
              │  slstep minimum-step floor at BOTH ends (the measured dead-zone trap:
              │  a bare >> shift truncates to zero once |d| < 2^shift and stalls forever —
              │  the engine's own glide machinery proved it in v0.1; mirrored + property-
              │  tested in test_menu_math.py::SpeakerEnvelope)
              ▼
          st_env (raw, milli) ──► breathe gate (< 80 milli), pulse threshold (rising edge)
              │
              │  visual shaping: st_envv = EASE(st_env·255/1000)·1000/255  (house cubic
              │  ease-out, motion law c.1: entrances settle fast, never overshoot)
              ▼
          st_envv ──► ring radii (11..20 / 7..12), cap radius (4..9), colour warmth
                      (LINE→MAGENTA ≤ 60 %), cap heat (DIM2→SUN above 250)
```

Why the eased visual stage exists (measured, not aesthetic): at the default −10.2 dB tone
the raw envelope sits near 310 milli; unmapped, that moves the mid ring ~1 px — invisible.
Through the house ease curve it reads as a real swing (>500 visual milli at that level).
Raw stays the truth for the breathe/pulse gates so physics never lies about levels.

- **Punch rings**: rising edge across `SPK_PULSE_TR 150` milli (≈ −16 dB: a real hit at any
  musical level crosses it; a quiet room tone does not — calibrated against the default
  tone's measured 310) with `SPK_COOLDOWN 4` ticks between spawns; 3 slots, `SPK_PULSE_LIFE
  6` ticks; radius grows 6 px/tick past the surround, two-pass thickness, fades 10 %/tick
  toward BG. A burst's first cycle lifts the envelope clean over the threshold between
  ticks, so the ring lands with the hit. First build shipped a 1 px ring fading 14 %/tick:
  measured invisible at age 3 (vision-checked) — thickness + slower fade are the fix, with
  the failure recorded in the comment.
- **Idle breathe**: triangle-wave phase (0..63) advancing only while `st_env < 80`; amplitude
  ≤ 2 px added to the inner rings/cap; frozen-phase on re-entry hidden by the same gate.
- **Reduced motion**: `ANIMATION OFF` (DISPLAY row 0) ⇒ envelope snaps to target instantly,
  no rings, no breathe, rolls snap — the static composition IS the level (spec §4.4
  equivalence; screenshot-proved: `docs/screens/anim-off.png`).
- **Redraw gating**: strip redrawn only when the quantised signature changes
  (`st_envv>>4 | breathe<<12 | pulse-age pack<<16`) or a forced repaint asks — a steady
  tone or silence costs ZERO SPI traffic after settling.

### 3.2 Geometry (original pixels; vocabulary cited, art never copied)

Two stylised cabinets (84×56 each, 30 px sky gap between — gap sized so the opt-in striped
sun reads as a round silhouette inside it; first fit buried the sun's limbs behind wider
cabinets and vision caught it reading as a column), each drawn from integer primitives this
file defines: midpoint-circle outlines (8-way symmetry, O(r)), isqrt disc fills, procedural
stripe gaps. No borrowed coordinate tables anywhere (attribution register row 5 law: "our
own pixel drawings"; JIANT row 11: draw, don't ship tables). Cabinet furniture: recessed
BG_DEEP well + LINE border + CHROME rim-light (frame-motif pattern b.1), PANEL face, four
corner screws (hardware voice), centred vent slot. Colours come exclusively from the ratified
token table (§4).

### 3.3 Cost truth [E — arithmetic from the corrected 12 MHz budget; device timing is owner-bench V5]

- Duo strip = one 240×60 canvas ≈ 19.2 ms of SPI at 12 MHz when redrawn (strip truth from
  fm-1-subcore docs/API.md rebased figure: 240×64 ≈ 20.5 ms; full frame ≈ 77 ms).
- Cadence ceiling 25 fps + change-gating ⇒ worst-case sustained bus use during noisy
  content ≈ 19.2 ms per 40 ms window; steady tones/silence settle to zero traffic.
- Audio never waits: blits are async (LCD_IDLE keeps input alive through DMA); every tick
  droppable; no render pass ever runs inside `app_audio()` or any ISR path (grep-auditable:
  all `st_*`/`cv_*` calls live below `app_main`).
- Host-render cost is not timed on this rig (host has no SPI); the figures above are
  arithmetic [E], flagged for device confirmation in V5. `load_peak` telemetry (engine's
  existing timer-tick peak) remains available for the device pass.

RAM/.data additions vs the pre-GUI build: token table 40 B + roll field ~60 B + speaker
state ~24 B + menu/UI flags ~12 B + KN 4 B (+ compiler padding) — consistent with the
measured .data+.bss delta of +2,160 B (§6). Pool usage unchanged (canvas strips stay within
the pre-existing 240×64 device pool; largest new strip 240×60).

## 4. House design language — adoption, discrepancy, attribution

**Discrepancy (recorded, not silently resolved):** the ratified kit header
(`firmware/src/kit_ui.h` + `docs/DESIGN-LANGUAGE.md`, fm-1-subcore PR#6, commit 515d22f
merged as 5e0b533) is NOT present in the pinned tree: tag `subcore-v0.3.1` (= a2860a4,
PR#4 merge) predates that merge, and no tag in the repository carries kit_ui.h (verified
via `git ls-tree` across all tags; main @ 5e0b533 carries it, untagged). The pin bump this
branch makes therefore unlocks the v0.3.1-era tree (kit_backup/clock/link/midi/mirror
headers, UAC hotfix, corrected ST7789 init) but NOT the kit header itself. Resolution per
the attribution law ("kit/site motifs inspire PATTERNS, pixels are ours"): the app carries
its own implementation of the ratified patterns in `src/app.c` (HOUSE LOOK section), citing
each register row at each component. When a tagged SubCore ships kit_ui.h, this section can
migrate to `#include "kit_ui.h"` with near-zero churn (same token names, same recipes).

Adopted components (patterns; our code): 20-token palette set (site CSS vars quantised,
q1/q4 frozen house table + GREY/MONO/PAPER accessibility palettes), `st_mix` integer
blender (Felucca derivation recipe, row 2), frame motif (row b.1), chips (round-4 taxonomy,
row b.3), three-band skeleton header/footer with HOUSE-RAMP hairline (site `--ramp` stops
accent→sun→cyan; Skiff ne_rule pattern, row 5), segmented-climb vocabulary informating the
cone treatment (Skiff ne_vu pattern, row 5), backdrops GRID/DUSK/SUN procedural (JIANT row
11), scanlines every-3rd-row dimming on backdrops only (q2 ratified; CUdGEL row 12
mechanism pattern), rolling-digit readout (Felucca c.3 rules, row 1: 9 frames, ones place
first, stagger, snap windows ≤3 frames / length change / page change, last frame == static
render), cubic ease-out LUT (row 1 curve shape; values generated offline by
`scripts/gen_tables.py` like every other constant), reduced-motion equivalence (spec §4.4).

**Palette ↔ site sync governance:** `tests/test_menu_math.py::HousePaletteSync` re-derives
the 14 core tokens from `site/css/site.css` `:root` vars with the documented quantisation
`(r>>3)<<11|(g>>2)<<5|(b>>3)` and fails on ANY drift (phone-and-synth one brand, q1/q4:
site CSS vars are the SSOT, house table frozen verbatim). Derived tokens are asserted
against the ratified spec §1.2 literals (SURF 0x20A5, MID 0xAD37, DIM2 0x6B4F, RULE 0x3188,
SEL 0xCAD4, TINT 0x20A5) with the runtime blender reproducing each within ±1/channel — the
kit's generator rounded slightly differently than any single integer rule; the ratified
literals are the brand record, the blender is the runtime tool. WCAG posture inherited:
house TEXT/BG 16.87, DIM/BG 9.70 (ratified ≥7:1 standard); the one documented deviation
(magenta chip label on its 12 % tint, 6.91:1) is carried verbatim from the kit's measured
table and remains covered by the accessibility palettes (q4). This wave's measured nudge:
menu-note ink moved DIM2→DIM (describing text deserves the ratified secondary role; on the
GREY palette DIM2-on-BG read faint in vision-check).

Asset-budget ledger: **0 SUBCORE-ASSET markers** (gate reports `total 0.0/64 KiB`). Baked
data inventory (hand-authored/generated consts, not img2subcore output — same posture as the
kit's own 244 B precedent): `ST_PAL_TABLE` 4×20×2 B = 160 B, `EASING` 17 B, plus RAM-side
roll/speaker/menu state (§3.3). FONT_L_DATA (24,576 B) was already referenced by the v0.1
screens and lands in the image identically before/after this wave. New assets would require
licence-class markers per the converter/gate contract — none were created.

## 5. Engine continuity proof (the audio path is UNTOUCHED — verified, not asserted)

The GUI wave added exactly one thing inside `app_audio()`: the per-half `pub_amp` maximum
(two integer ops/sample) + its publication beside the existing UI-rate volatiles. Every
sample-level arithmetic path, envelope, glide, dip, fade and table is byte-identical to the
v0.1/v0.2 engine. Proof: **the host-render WAV sha256 is unchanged across the whole wave** —
`0c3bee8e99e87fefcc309f62f15b5372157ba288f526f64ce2da911857c41a0a` — reproduced by the
official builder on BOTH pins (scratch iteration builds and the final v0.3.1 build alike).
Consequence: every prior audio measurement (spectral 21/21, detector profile, polarity
reference, noise RMS calibration, IMD ratios) carries over BYTE-FOR-BYTE; they were re-run
anyway this wave (§8) because "re-prove" is the standard.

## 6. Budget math — before/after the pin bump + GUI wave (real build-log lines)

| Quantity | Ceiling | Before (v0.1 pin, pre-GUI) | After (v0.3.1 pin, post-GUI) | Δ / headroom |
|---|---|---|---|---|
| XIP image | 581,564 B | 62,940 B | **70,552 B** | +7,612 B (GUI wave); 12.1 % of ceiling |
| RAM .data+.bss | 98,304 B | 12,320 B | **14,480 B** | +2,160 B; 14.7 % of ceiling |
| Canvas pool | 344,064 B | 30,720 B | **30,720 B** | unchanged (static cv_px allocation; largest new strip 240×60 fits) |
| Loader image | (base-side) | 10,096 B | 10,552 B | +456 B — v0.3.1's ldr_screen.c, NOT app growth |
| Package (.fwsc) | — | 611,892 B | **612,263 B** | sha256 `a4641725f1287d271048ebd464b51cde24f20321e22b020b22ee9a122033a270` |
| Asset gate | 64 KiB total | 0 markers | **0 markers** | 0.0 KiB used; palette/EASING consts documented §4 |
| Stack | 24 KiB | (link-clean) | (link-clean) | deepest new chain app_main→menu page→row→value ≈ « 1 KiB frames |

Kit-style adoption grows code (+7.6 KB text) — the ceilings do not bind anywhere near; no
optimisation pressure this wave. Guard lines verbatim from the final build:
`ok  image 70552 B of 581564; RAM .data+.bss 14480 B of 98304; pool 30720 B of 344064`.

## 7. Pin bump & generation coexistence

- Gitlink: `firmware/subcore` b55d31c (subcore-v0.1) → **a2860a4 (tag subcore-v0.3.1)**;
  `app.json min_subcore` → `subcore-v0.3.1`. `.gitmodules` URL unchanged (no edit needed).
- Anchor generations (`tools/build_app.py`, read-only reference): the v0.3.1 tree fits
  EXACTLY ONE generation — gen #1 "subcore-v0.3+ owner-chosen family FM-1_07x" (builder
  printed `anchor generation: subcore-v0.3+ owner-chosen family FM-1_07x` on every build
  this wave); the old pin fits gen #0. Both remain in the table; neither removed.
- **twoop coexistence proven both directions**: `build_app.py twoop --check` passed on the
  OLD pin BEFORE the bump (verbatim tail: `[PASS] app.json complete + identities consistent
  -- product FM-1_650, stem twoop, family TWOOP` / `build_app: all prerequisites OK`), and
  AFTER the bump twoop still fully builds + host-renders on the shared v0.3.1 tree
  (image 56,524 B; package 612,276 B sha256 `ed03b489ac0fb62d4a47b8d25763ac8b177c77a282dcd19febaa53b0550e43a1`;
  `host tests OK -> build/host/twoop/ (1 wav, 3 screen png)`). twoop's own declarations
  (app.json, gitlink expectations) untouched — its `min_subcore: subcore-v0.1` stays a
  declaration of what it was written against, while the generation table lets the shared
  checkout serve it. Platform-surface stability evidence: `platform.c`, `gfx.c`, `store.h`,
  `tests/host.c` are byte-identical between b55d31c and a2860a4 (diff-verified; host.c's
  +3 lines are an ifdef'd MIDI-RT hook, off by default).
- What v0.3.1 DID bring to this app: corrected ST7789 init sequence (lcd.c — newer panels
  stop coming out washed out/blank), UAC ring-band hotfix lineage, kit_clock/link/midi/
  backup/mirror headers (available, not required by this app), APPS-INTERFACE.md era docs.

## 8. Verification ladder (this wave — real runs, condensed verbatim)

Harness: venv python 3.14 (Pillow 13.0.0) on PATH with `PYTHONPATH`/`PYTHONHOME` unset for
build/host steps; clean system python 3.13 (numpy 2.5.2) for analysis; host compile flag
`-DDINGHY_HOST` (the Dinghy-lineage spelling — `-DDINGTY_HOST` silently takes the device
branch and dies in csync assembler errors; recorded again for the next child).

1. **Build guards (new pin)** — GREEN: `ok  image 70552 B of 581564; RAM .data+.bss 14480 B
   of 98304; pool 30720 B of 344064`; loader image 10,552 B; register-access check clean.
2. **Package identity** — `build_app: verified identity 'FM-1_650' decoded from the package
   bytes; loader mark present` (dev identity mechanics §12).
3. **Audio continuity** — WAV sha256 `0c3bee8e…` identical pre/post wave (§5).
4. **Spectral checker** — `spectral_check: 21 pass, 0 fail` on the final artifact (W1 sine
   purity/crest/DC, W3 sweep trajectory + endpoint, W4 burst polarity/count/exact-stop,
   W5/W6 noise RMS + tilt, W6 IMD ratios, W7 HOME bounded ramp max|delta| 2320 < 4096 +
   exact-zero-after, W0 pre-trigger silence max 0). Full JSON: rerun
   `scripts/spectral_check.py ../../build/host/subtest/subtest.wav --json …`.
5. **Discontinuity detector — acceptance matrix (hello.txt, unchanged since v0.1)**:
   counts `{STEP: 1130}` — IDENTICAL to the archived pre-GUI baseline (same wav bytes ⇒
   same adjudicated profile; STEP = block-grid beat artifact class for sustained sub-172 Hz
   content, adjudicated in the v0.1 ledger §V4 with zero-event clusters + sign-alternating
   values + all true-defect classes clean). JUMP/BLOCK/GAP/REPEAT/CLIP = **0**.
6. **Discontinuity detector — NEW script matrix (menu_tour.txt, this wave's GUI tour)**:
   counts `{STEP: 72, REPEAT: 2}`; JUMP/BLOCK/GAP/CLIP = **0**. REPEAT adjudication
   (documented, never silenced): BOTH findings are the SAME physical event (frame 554040,
   t = 12.563 s, chan 0 + chan 1 — mono content): a run of 21 identical consecutive samples
   at ±395 LSB during the HOME fade's final decay. Direct sample dump shows the signature
   plateau of a quantised sine PEAK under a slow linear envelope: flanks 393→394→**395×21**
   →394→393; surrounding envelope windows decay smoothly (peak 596 → 515 → 395 → 273 →
   149 across ±800-frame windows). Physics: at 50.7 Hz the phase step is ≈0.00725 rad, so
   curvature near the peak changes the sample by ≈0.01 LSB/sample, and the fade's own decay
   removes ≈0.011 LSB/sample — both below the 0.5 LSB rounding threshold, so adjacent
   samples legitimately quantise equal for ~21 frames. REPEAT targets stuck-buffer/half-replay
   signatures (long fixed-value runs decoupled from signal structure); this run is bounded
   (21 < the 16-floor's intent scale), amplitude-tracks the fade curve, appears exactly ONCE
   per 32.6 s render, and the acceptance-matrix wav (same engine, different fade timing)
   shows zero such runs — timing luck, not state. Verdict: accepted, physics on record.
7. **Renderer determinism** — double-run sha equality at BOTH levels: (a) two independent
   official builder runs → identical wav + all 12 hello PNGs byte-equal (package sha
   `a4641725…` reproduced); (b) two tour renders of the final binary → all 24 artifacts
   (23 PPM/PNG + wav) byte-equal. All animation clocks derive from `fm1_ms` wall-gates, so
   host renders are frame-exact reproducible.
8. **Unit suites** — `apps/subtest/tests`: **46/46 OK** (14 engine-mirror tests unchanged +
   32 new GUI-wave mirror tests: drift guards, menu navigation rules, row-value maths incl.
   the two-ruler duration lesson, envelope smoother convergence/dead-zone/bounded-settle/
   pulse rules/ease monotonicity, rolling-digit stagger/snap/last-frame==static, palette↔site
   CSS sync + ratified derived literals + four-palette completeness, isqrt exactness).
   Repo-root suite: **85/85 OK** (baseline held; md/play node suites unaffected — no
   tools/, docs/ shared files touched). `gen_tables.py --check` green (EASING extension
   gated by 4 new invariants: endpoints, monotone, bounded, quarter-over-halfway).
9. **Vision checks (character-level, per house practice)** — every committed screen read
   back digit-by-digit; seven real defects caught this way (§9). Screens rendered at 2×
   NEAREST from the host pipeline (convention: run_host.sh PPM→PNG).

## 9. GUI-wave forensics — bugs measurement caught (symptom → detection → root cause → fix → cover)

| # | Symptom | Caught by | Root cause | Fix | Cover |
|---|---|---|---|---|---|
| G1 | Readout showed one digit + ghost slivers instead of "49.3" | vision-check + framebuffer ASCII-art | glyph-row emitter contract violated: static sub-branches passed bare `y` (not `y+gy`) — all 32 glyph rows collapsed onto ONE screen row; filmstrip call sites were right, which is why only the animating place rendered | row-carried plotting (`y+gy`) in both static branches; CONTRACT comment at the emitter | every landed readout vision-checked across 15+ screens; `RollingDigits.test_last_frame_equals_static_render` |
| G2 | Cone rings painted garbage cyan instead of warming magenta | reasoning audit + vision ("cyan? expected magenta-warm") | `st_mix(LINE, MAGENTA, exc*6, 100)` — num/den up to 60× overshoot; RGB mask fields wrapped | every excursion-driven mix rescaled to true percentages (`exc*3/50` per 100 etc.); audit comment: "percentages stay percentages" | `test_visual_envelope_is_monotone_in_raw` bounds the chain; vision re-check |
| G3 | Burst punch rings never spawned at musical levels | probe trace of spawn state | threshold 500 milli ≈ −7 dB sat ABOVE the default tone's 310-milli envelope | threshold → 150 milli (≈ −16 dB) with the measured rationale in-comment | `test_pulse_spawn_rules` encodes threshold/cooldown/edge logic |
| G4 | Editor/INFO pages showed leftover MAIN-body strips (level text, tracks over the card) | vision-check ("stray bars", "support id covered") | partial-update gates weren't page-aware: after a forced repaint reset the drawn-caches, every gate re-fired its component onto whatever page was current | gates wrapped in `!menu_on \|\| ui_page == PG_MAIN`; comment records the bleed mechanism | vision re-check of J/T/N/O pages clean |
| G5 | Menu note lines invisible on 3 of 6 pages (exactly the long ones) | pixel-band scanning (ink-per-row probes) | unsigned centre-x underflow: `(240u - nw)/2u` wraps when the string exceeds 240 px → text plotted off-canvas, silently; short strings (TONE) survived, proving the mechanism | signed + clamped `st_center_x()` everywhere (11 sites converted by audited regex); notes shortened to fit with margin | `DriftGuard.test_notes_fit_the_panel` scans note literals + asserts the signed helper |
| G6 | Striped sun read as a rectangular column | vision zoom | sun R20 centred in a 20 px cabinet gap — limbs occluded by cabinets; visible sliver had no silhouette | cabinets narrowed 92→84 (30 px gap), sun R13 fits fully inside; geometry comment records the measured fit | vision re-check: "round sun disc … clearly visible" |
| G7 | Sun still invisible after fitting | vision zoom | self-camouflage: the sun's own peach→sun→magenta ramp matched the dusk sky behind it hue-for-hue | dark rim (BG_DEEP, two circle passes) before the fill — sticker technique, reads on any sky | vision re-check clean |
| G8 | Footer hint missing on wide strings | vision ("no footer text") | width-refusal path fired (string > 224 px well allowance) — graceful but silent | hints shortened to fit; refusal kept as the safety net | vision re-check: hints legible on play + menu footers |
| P1 | Tour script aimed at SWEEP instead of BURST (+26 detents copied from hello.txt's sweep demo; zones are five 25.6-detent bands) | F-shot vision ("chip says SWEEP") | script-authoring error, not firmware: detent 36 lands in SWEEP's band | tour corrected to +50 (detent 60 ∈ BURST); band table documented in-script | detector/probe traces confirmed engine zone logic correct throughout |

Process lesson carried from v0.1 and re-applied: tolerance-free, exact-count assertions plus
pixel-level truth (ASCII-art / ink-band scans) catch what eyes-on-PNG miss; every fix above
was found by MEASUREMENT (vision, pixel probes, or instrumented traces), never by inspection.

## 10. Constant-table doctrine (extended, unchanged in kind)

`scripts/gen_tables.py` remains the single source of truth for embedded constants (RULES.md
"compute on your computer", SILICON-AUDIO-DOCS §5.2 "build replaces boot"). This wave adds
`EASING[17]` (cubic ease-out LUT — curve SHAPE adopted per attribution row 1, VALUES
generated offline here; consumed by `st_ease()` for the roll filmstrip and the speaker's
visual shaping) with four invariants (endpoints 0/255, monotone, bounded, quarter-over-
halfway ≥128). `--check` remains wired into the unit suite (drift guard). Speaker geometry
ships NO tables by design (§3.2 — drawn, not baked). Existing tables byte-identical (the
generator's emission order places EASING after NOTE_INC; regeneration verified by --check).

## 11. Screens & gallery material

`docs/screens/*.png` (12 files, 126,280 B total) — host-rendered by the established
pipeline (run_host.sh PPM → 2× NEAREST PNG), from the FINAL binary of this branch
(tour script `scripts/menu_tour.txt`, whose 24 artifacts are sha-deterministic §8.7).
Per-file sha256 prefixes recorded at commit time in the bench-card history below; these
double as site-gallery material later (kit precedent: one render, two consumers). Committed
set: hero-main, speakers-attack, speakers-loud, roll-midflight, burst-pulse,
settled-breath, menu-tone, menu-imd, menu-display, anim-off, backdrop-dusk-sun, menu-info.
`screen.png` (app-root representative render, catalog convention) = hero-main.

## 12. Identity governance (read before any tag — carries forward from v0.1 §3)

- Dev builds carry `board_prefix + "0"` = **FM-1_650** (shared, never-published dev slot;
  TWOOP ships the same dev identity; adjacency inert per docs/IDENTITIES.md). The INFO page
  displays this string for support conversations; a release act must re-point it WITH the
  release (comment in `st_draw_info()` records the duty).
- The v0.2 beta released under **FM-1_652** (owner directive; identity minor = release
  minor digit, board_prefix FM-1_65 rule). NOTE: `docs/IDENTITIES.md` in THIS tree still
  reads "pending first release" for subtest — the ledger line lags the release wave;
  reconciling it belongs to the owner/docs wave (outside this branch's footprint).
- **Future v0.3 will stamp FM-1_653** (same rule). At that tag time, REQUIRED (flagged,
  not done here): re-run `python3 tools/make_catalog.py --check-identities FM-1_653`
  (daily hub catalog; probe ≠ claim), update the docs/IDENTITIES.md claimed-families row,
  and coordinate the registry/probe wave per the IDENTITIES.md pattern. No tag/release/
  publish action was performed from this branch.
- `STORE_MAGIC 0x5250E66E` unchanged; store.h untouched (no persistence, §2).

## 13. Remaining work (unchanged posture, updated list)

1. **V5 device protocol (owner bench)**: flash `build/subtest.fwsc` (FM-1_650 dev package);
   USB-Audio enumeration + format negotiation; knob feel/latency; WDT under sustained
   render; NEW: the [E]-flagged speaker-cost figures (§3.3) on real SPI at 12 MHz; the
   experimental MIDI path (never host-provable by design); audible burst-polarity reference
   against a polarity-known sub; then flip channel off `beta` per owner decision.
2. **Release choreography (T5, owner)**: §12 duties (identity probe, ledger row, SUPPORT ID
   string re-point) — none are this branch's acts.
3. **Phase-1 core helpers**: TODO(audio-phase-1) tags still mark where core shed-with-fade /
   master-gain helpers replace local Q15 primitives when they land (engine side untouched
   this wave, so the tags stand exactly as v0.1 left them).
4. **Persistence (future, coordinated)**: if DISPLAY preferences ever ship stored, it is a
   store-contract wave (settings slot semantics, erase routing, cross-app hygiene) — not an
   app-side add (posture §2).
5. **Stress-script variants** for future detector runs (rapid zone-hopping to hammer dip
   deferral; MIDI spam within the experimental guard) — carried from v0.1 §9.6.

## 14. Lineage & license (engineering register)

Built on SubCore (fm-1-subcore), inheriting Felucca → SLOOP → Dinghy → OberVave lineage:
platform (C) Leo Kuroshita / Hugelton Instruments; SLOOP changes (C) isod89;
Dinghy/OberVave (C) zvenson. Loader-screen idea by Skiff/illuminus5. Faces: Fira Sans +
Share Tech Mono (SIL OFL 1.1, Elias Hanzer et al.); JieLi SDK components (Apache-2.0) are
build-time only. SUBTEST engine, tables, spectral checker, unit suites, mark, and THIS
wave's UI layer are original work (C) 2026 SUBTEST contributors (Prometheus lab) —
GPL-3.0-only. Attribution register rows cited inline at every borrowed pattern (§4);
laundering guardrail honoured: no copied arrays, curves or coordinates from
Skiff/Felucca/kit art — vocabulary and technique only, each row cited. See repo-root
LICENSING.md for the full matrix. Not affiliated with M-VAVE; "FM-1" refers to compatible
hardware; trademarks belong to their owners.
