# SUBTEST — TECHNICAL.md

The engineering surface of apps/subtest. The musician-facing guide lives in `README.md`;
this file carries everything structural: control-routing rationale, menu state machine,
speaker-animation architecture, budget math, verification ledgers with verbatim outputs,
bug-class forensics, attribution and identity governance. Voice-split rule for this wave:
**mechanism words live here and in code comments; benefit words live in the README and in
`app.json`'s description/tagline** (those two fields feed `catalog.json` → site cards +
play-page copy on the next catalog regeneration — flagged, not edited here).

Status of this branch (`feat/subtest-gui`): GUI waves complete AND all three owner review
rounds delivered — round 2 fixed the reactive-speaker CRITICAL verdict (measured proof
matrix, §15); round 3 made acceptance OBJECTIVE: committed cabinet-mask audit tooling
(`scripts/pxaudit.py`) with pre/post tables showing monotonic graded growth (+34.3/+49.6/
+64.9 %) and family staging, duplicate frame retired (D2), idle-frame physics made honest
(D3: idle-hold semantics + hold-dim meter + recessed off-lamp), hero nits closed, punch-ring
event register rebuilt by probe measurement (1/10 → 8/10 neutral verdict). All host proofs
green on the final binary; device channel still `beta` pending owner-bench V5. No
tag/release/publish act was performed from this branch (§12).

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

### 2a. The zone-status rail (replaces the v0.1 knob mirrors)

Review round 1 called the four unlabeled position-mirror sliders "placeholders — they read
as decoration, not information". Replaced by ONE gauge family with five zone meanings, each
answering "what is happening NOW" for the voice playing (owner-suggested content realised):

| Zone | Rail content | Live source |
|---|---|---|
| SINE | band-position gauge 20..200 Hz (linear scale) + landmark ticks at 50/100 Hz | `pub_inc` via the display inverse |
| SWEEP | sweep-progress gauge through the decade | `pub_sw` (new ISR publish: `sw_pos` normalised 0..1000 milli) |
| BURST | `n / N` counter + segmented bars (1..16 segments, exact widths ≥ 10 px) | `pub_bu` (new ISR publish: the engine's phase-wrap counter as-is) |
| NOISE | corner-position gauge across the 100× span — linear-in-knob IS log-in-corner because NBW is log-spaced | `KN[3]` |
| IMD | the probe's fixed 4:1 balance drawn as LO 80 % / HI 20 % bars ("a measurement you can't see is a measurement you can't trust") | constant by design |

Both new publishes are **stores-only** (two integer ops per half beside `pub_amp`; zero
sample-path arithmetic touched) — proven by the WAV sha continuity check re-running green
through the official device-toolchain build (§5). Redraw gating extends the page-aware
MAIN-body gate: one tuple (zone / k4 / fx÷8 / pub_sw÷64 / pub_bu), one 50 ms throttle — no
strip ever redraws for nothing. Editor pages carry their own live context instead: per-page
glyph strips (TONE fader mirror, SWEEP log-curve with a dot riding the engine's LADDER via
`pub_sw`, BURST FONT_L live counter + chunky segments via `pub_bu` under a 100 ms menu poll,
NOISE tilt-wedge with the corner column, DISPLAY backdrop thumbnails with the active one
framed) — all procedural integer drawing, zero new baked data (§10 ledger unchanged).

## 3. Two reactive speakers — architecture & audio precedence

### 3.1 Signal path (numbers up, pixels never)

The audio ISR publishes **`pub_amp` = max |sample| of each rendered half** (Q15). That is
the entire ISR-side addition: two integer ops per sample (abs + compare), one volatile
store per half. No drawing, no allocation, no float, no branches into UI state. The main
loop alone smooths, eases and draws — kit law 1 ("THE ISR NEVER DRAWS") and law 4 (audio
precedence) honoured by construction: every pixel path hangs off `fm1_ms` wall-clock gates
in `app_main()`, and every tick is droppable (a skipped tick slows a picture, never sound).

Envelope chain (main loop, ≤25 fps cadence, `SPK_TICK_MS 40`) — **linear metering since
review round 2** (house VU-column discipline: meters are linear, entrances ease):

```
pub_amp ──► target (milli, 0..1000)
              │  attack /4 per tick (SPK_ATK_SH 2) — the cone answers almost at once
              │  release /16 per tick (SPK_REL_SH 4) + linear pull (−6/tick below 256)
              │  slstep minimum-step floor at BOTH ends (the measured dead-zone trap:
              │  a bare >> shift truncates to zero once |d| < 2^shift and stalls forever —
              │  the engine's own glide machinery proved it in v0.1; mirrored + property-
              │  tested in test_menu_math.py::SpeakerEnvelope)
              ▼
          st_env (raw milli) ── drives GEOMETRY, COLOUR and LIGHT directly (round-3 GRADED
                                ladder — §15 is the objective audit):
                                disc radius   piecewise 8 -> 14 over [0,520) then 14 -> 18
                                              (knee SPK_LADDER_MID 520): rungs 8/11/14/18 at
                                              the probe-measured levels 0/308/520/1000
                                fill          LINE -> MAGENTA, mildly quadratic (~25 % at the
                                              default tone, ~46 % at mid, saturated at ceiling)
                                cap           3 .. 10 px; heat DIM2 -> SUN above 200; WHITE-HOT
                                              CORE step to TEXT at >= 900 (ceiling-only)
                                rim glow      HARD tiers with boundary steps: ember onset >= 200
                                              (thin, fade 60->45 %); 2-px thick ember >= 450
                                              (fade 40->28 %); near-pure SUN + halo ring >= 750
                                              (fade 24->8 %)
                                breathe gate  < 80 milli; pulse trigger: rising edge >= 150
```

Why LINEAR (measured, owner-reviewed — this was the round-1 CRITICAL defect): the first
build shaped the visual stage through the house cubic ease-out (motion law c.1). The curve
SATURATED: by the default −10 dB tone (~310 milli raw) the visual envelope was already at
67 %, so the entire musical range −10..0 dB compressed into 1–2 px of ring-radius travel
(probe-measured: sustain r_mid 17 vs loud 18). Compounding it, the "cone" was drawn as
1-px midpoint-circle OUTLINES on a flat dark face — no mass change for the eye to track —
and no level-scaled luminance channel existed at all. Owner verdict on the committed
frames: *"speakers do NOT read as reactive … mapping broken or driven at near-zero depth."*
The pipeline itself was proven healthy first (probe dumps: pub_amp reached the draw routine
with usable magnitude at every shot timestamp — 16089 LSB at −5.7 dB, envelope tracked,
radii computed); the fault was mapping curve + chosen channel, not plumbing. Round 2
replacement: filled-disc mass scaling ±10 px, two-stage colour journey, tiered orange rim
glow, chunkier punch rings (8 px/tick, two-pass thickness while young, fade 12 %/tick).
Neutral-judgement vision re-checks then read rest as *"flat and static"* and full scale as
*"vivid, fully lit … clearly a higher-energy state than a quiet idle"* — the gradient is
now legible without code (proof matrix: §15). EASING remains the roll filmstrip's curve
(its proper home); the speaker stage no longer uses it.

- **Punch rings**: rising edge across `SPK_PULSE_TR 150` milli (≈ −16 dB: a real hit at any
  musical level crosses it; a quiet room tone does not — calibrated against the default
  tone's measured 310) with `SPK_COOLDOWN 4` ticks between spawns; 3 slots, `SPK_PULSE_LIFE
  6` ticks; radius grows **8 px/tick** past the surround, **two passes thick while age ≤ 2**
  (young = hot), fades 12 %/tick toward BG. First build shipped a 1 px ring at 6 px/tick
  fading 14 %/tick: measured invisible across consecutive frames (owner review round 2);
  thickness + slower expansion + slower fade are the fix, recorded in the code comment.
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
roll/speaker/menu state (§3.3). Review round 2 added **zero** new baked data (the status
rail and every glyph strip are procedural drawing; the two new ISR publishes are scalars).
FONT_L_DATA (24,576 B) was already referenced by the v0.1 screens and lands in the image
identically before/after this wave. New assets would require licence-class markers per the
converter/gate contract — none were created.

**Migration path to shared kit_ui.h (board-tracked):** when the next SubCore tag ships
`kit_ui.h` + `docs/DESIGN-LANGUAGE.md` (the PR#6 merge that no current tag contains), this
app's HOUSE LOOK section migrates to `#include "kit_ui.h"` — token names, recipes and the
frozen palette literals already match the kit spec verbatim, so the migration is near-zero
churn. Tracked as a coordination item, NOT done from an app branch (a pin bump carrying the
header is a coordinated-wave act; see §7).

## 5. Engine continuity proof (the audio path is UNTOUCHED — verified, not asserted)

The GUI waves added exactly three things inside `app_audio()`: the per-half `pub_amp`
maximum (two integer ops/sample) and — review round 2, for the zone-status rail — the
`pub_sw` sweep-progress normalisation and the `pub_bu` phase-wrap counter passthrough. All
three are **UI-rate numeric stores beside the existing volatiles**; no sample arithmetic,
no envelope, glide, dip, fade or table was touched. Proof: **the host-render WAV sha256 is
unchanged across every wave and iteration** — `0c3bee8e99e87fefcc309f62f15b5372157ba288f526f64ce2da911857c41a0a`
— reproduced by the official device-toolchain builder on BOTH pins, in round 1 AND in both
round-2 runs (§8.1 determinism double-run carries the same sha). Consequence: every prior
audio measurement (spectral 21/21, detector profiles, polarity reference, noise RMS
calibration, IMD ratios) carries over BYTE-FOR-BYTE; they were re-run anyway this wave
because "re-prove" is the standard.

## 6. Budget math — before/after the pin bump + GUI wave (real build-log lines)

| Quantity | Ceiling | Pre-wave (v0.1 pin) | Round 1 (v0.3.1) | Rounds 2–3 FINAL (pinned CV_MAX) | Headroom |
|---|---|---|---|---|---|
| XIP image | 581,564 B | 62,940 B | 70,552 B | **73,008 B** | +10,068 total; 12.6 % used (r3's graded ladder/tiers/meter/rail/flash code: +496 B over r2) |
| RAM .data+.bss | 98,304 B | 12,320 B | 14,480 B | **14,496 B** | +2,176; 14.7 % (r2 adds pub_sw/pub_bu + locals = +16 B; r3 adds ZERO state — flash/ladder are pure drawing) |
| Canvas pool | 344,064 B | 30,720 B | 30,720 B | **42,240 B** | r2 pins `CV_MAX (240u*88u)` app-side (§9 G10: device fallback was 64 rows and cv_begin CLAMPS silently — the pin makes host/device one contract); 12.3 % used |
| Loader image | (base-side) | 10,096 B | 10,552 B | 10,552 B | +456 B — v0.3.1's ldr_screen.c, NOT app growth |
| Package (.fwsc) | — | 611,892 B | 612,263 B (`a4641725…`) | **612,263 B (`3daefb42…`)** | same size across all rounds; bytes differ (layout constants) |
| Asset gate | 64 KiB total | 0 markers | 0 markers | **0 markers** | palette/EASING consts documented §4; rounds 2–3 added zero baked data |
| Stack | 24 KiB | (link-clean) | (link-clean) | (link-clean) | deepest new chain app_main→menu page→row→value ≈ « 1 KiB frames |

Final-build guard lines verbatim:
`ok  image 73008 B of 581564; RAM .data+.bss 14496 B of 98304; pool 42240 B of 344064`.

Kit-style adoption + the three review rounds grow code (+10.1 KB text total) — the ceilings
do not bind anywhere near; no optimisation pressure this wave.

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

1. **Build guards (final, round-3 binary)** — GREEN: `ok  image 73008 B of 581564;
   RAM .data+.bss 14496 B of 98304; pool 42240 B of 344064`; loader image 10,552 B;
   register-access check clean (`hal/ only`).
2. **Package identity** — `build_app: verified identity 'FM-1_650' decoded from the package
   bytes; loader mark present` (dev identity mechanics §12); final package sha256
   `3daefb42bb96b3965b7bc9d4b86dc6390a449d6913220a03c938491f4ad8c49f`, 612,263 B.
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
7. **Renderer determinism** — double-run sha equality at BOTH levels, re-proven on the
   final round-3 binary: (a) two independent official builder runs → identical wav + all 12
   hello PNGs byte-equal (final package sha `3daefb42…` reproduced); (b) two scratch renders
   of the final binary (tour + reactivity scripts) → all artifacts byte-equal. Post-change
   committed-screen spot checks re-converted frames matched the committed files byte-for-byte
   at every round boundary. Every animation clock derives from `fm1_ms` wall-gates ⇒
   frame-exact reproducible hosts.
8. **Unit suites** — `apps/subtest/tests`: **54/54 OK** (14 engine-mirror tests unchanged +
   40 GUI-wave mirror tests: drift guards incl. the CV_MAX strip audit + unit-casing pins +
   the r3 constant set (ladder knee/tier onsets/core/ring life/cap) + hold-dim meter pin,
   menu navigation rules, row-value maths incl. the two-ruler duration lesson, envelope
   smoother convergence/dead-zone/bounded-settle/pulse rules + the GRADED piecewise level
   ladder (§15) with tier-boundary brightness steps, rolling-digit stagger/snap/last-frame
   ==static, palette↔site CSS sync + ratified derived literals + four-palette completeness,
   status-rail formulas, gauge-marker clamps, isqrt exactness). Repo-root suite: **85/85 OK**
   (baseline held; md/play node suites unaffected — no tools/, docs/ shared files touched).
   `gen_tables.py --check` green (rounds 2–3 added no tables).
9. **Vision checks** — round 1 used LEADING questions ("is the ring larger?") and over-rated
   the frames; round 2 re-checked every committed screen under NEUTRAL descriptions plus
   pixel-ground-truth probes where vision disagreed with arithmetic (the BURST segment count:
   vision said 7, measurement says 8). Round 3 added the OBJECTIVE layer: the committed
   cabinet-mask audit tool (§15, `scripts/pxaudit.py`) whose pre/post tables are the exit
   evidence, neutral-question self-scores per frame recorded there, and probe-measured
   lifecycle dumps behind every punch-ring constant. Screens render at 2× NEAREST from the
   host pipeline (run_host.sh PPM→PNG convention).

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
| G9 | **CRITICAL (owner r2): reactive speakers did not READ as reactive** — committed loud/attack frames showed flush cones, static rings, no glow, no perceptible delta vs idle | owner eyes-on review of committed screens; then probe dumps + neutral-vision re-judgement | THREE compounding causes, all measured: (1) ease-out visual stage SATURATED — raw 308 milli (−10 dB default) mapped to envv 674/1000, so −10..0 dB compressed into 1–2 px radius travel (probe: sustain r_mid 17 vs loud 18); (2) wrong channel — "cone" was 1-px midpoint-circle OUTLINES on a flat face: no mass change for the eye; (3) no level-scaled luminance channel at all | LINEAR metering (VU-column discipline) + filled-disc mass 8..18 px (±10 full-scale) + two-stage colour journey + tiered orange rim glow (ember ≥250 → bright 2-px → halo+thickness ≥700) + chunkier punch rings (8 px/tick, thick while young); attack shot retimed 6100→6400 to the glow-IGNITION moment (+100 ms is near-rest BY PHYSICS — probe-measured) | §15 proof matrix (measured per-pair deltas); neutral-vision verdicts flipped: rest *"flat and static"*, full *"vivid, fully lit … clearly higher-energy"*; `test_level_mapping_is_linear_and_chunky` |
| G10 | Device-side truncation lurking behind green host renders | budget-table refresh arithmetic (pool 30,720 B = exactly 240×64×2 exposed it) | HOST/DEVICE contract divergence: tests/host.c falls back to CV_MAX 240×124 (host builds include it first), platform.c's device fallback is 240×64, and gfx.c's cv_begin() SILENTLY CLAMPS over-tall strips (h = CV_MAX/w) — r2's 240×88 glyph strips rendered whole on host but would truncate off the bottom on device | app pins `#define CV_MAX (240u*88u)` before platform.c (one contract, both targets; pool 30,720→42,240 B = 12.3 % of ceiling); committed screens verified byte-identical post-pin (host clamp never fired) | `DriftGuard.test_cv_max_contract_and_strip_audit` parses every cv_begin literal against the pinned define — this class can't recur silently |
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

`docs/screens/*.png` (**19 files, 208,270 B total**) — host-rendered by the established
pipeline (run_host.sh PPM → 2× NEAREST PNG), from the FINAL round-3 binary of this branch
(tour script `scripts/menu_tour.txt` + proof script `scripts/reactivity.txt`; both
sha-deterministic, §8.7 double-run). Per-file sha256 prefixes are recorded in the commit
history. These double as site-gallery material later (one render, two consumers — kit
precedent). Committed set: hero-main, speakers-attack (glow-ignition timing),
roll-midflight, burst-pulse, settled-breath, menu-tone, menu-imd, menu-display, menu-info,
anim-off, backdrop-dusk-sun, backdrop-grid, palette-grey, and the six-frame reactivity
proof sequence react-1-idle … react-6-pulse-old (§15). Round-3 retirements/rename (D2/D3):
`speakers-loud.png` REMOVED (duplicate content under a distinct state name) and
`react-1-rest.png` → `react-1-idle.png` (honest IDLE-HOLD label). `screen.png`
(= hero-main, catalog representative-render convention) refreshed with the set. README
embeds ten of them with relative refs that render on GitHub and points at the full gallery.
Objective re-measurement tooling: `scripts/pxaudit.py` (§15 — stdlib-only, mask + classifier
committed alongside the frames they audit).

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

## 15. Reactivity proof matrix & cabinet-mask audit (owner review rounds 2–3)

ONE scene (`scripts/reactivity.txt`, sha-recorded in app.json provenance), SIX committed
frames (`docs/screens/react-*.png`). Round 2 established the visual gradient; round 3 made
it **objectively auditable**: the measurement tool is COMMITTED (`scripts/pxaudit.py`,
stdlib-only PNG reader — anyone can re-measure the shipped files anywhere), and its mask +
classifier rules live in that file's docstring as the canonical definition:

**Mask** (device coords on the 240×240 panel; ×2 for the 480×480 renders): two driver
windows per cone at centre (cx,cy) = (60,117)/(180,117), `|x−cx| ≤ 24`, `cy−24 ≤ y ≤ cy+20`
→ image rectangles (72,186)–(168,274) and (312,186)–(408,274). Furniture (bezel/screws/vent)
is excluded by construction; the window includes surround ring, disc, cap, rim tiers and halo.
**Classifier**: ground/panel → not lit; else W (min ≥ 200), O (r ≥ 150 ∧ g,b ≤ 120 ∧
r−max(g,b) ≥ 40), M (r ≥ 150 ∧ b ≥ 120 ∧ g ≤ 120), P (rest). LIT = W+O+M+P.

**Audit table — r2 frames (git 4f4d960) measured with the committed tool:**

| Frame | LIT | W | O | M | P | growth |
|---|---|---|---|---|---|---|
| react-1-rest | 3076 | 0 | 0 | 0 | 3076 | — |
| react-2-defaults | 4484 | 0 | 0 | 0 | 4484 | +45.8 % |
| react-3-mid | 6180 | 0 | 0 | 0 | 6180 | +37.8 % |
| react-4-full | 10188 | 0 | 0 | 4864 | 5324 | +64.9 % |

**Audit table — r3 FINAL frames (committed set):**

| Frame | LIT | W | O | M | P | growth |
|---|---|---|---|---|---|---|
| react-1-idle | 3076 | 0 | 0 | 0 | 3076 | — |
| react-2-defaults | 4132 | 0 | 0 | 0 | 4132 | **+34.3 %** |
| react-3-mid | 6180 | 0 | **1692** | 0 | 4488 | **+49.6 %** |
| react-4-full | 10188 | **2024** | 0 | **4864** | 3300 | **+64.9 %** |

Exit criterion met: monotonic graded growth, NO adjacent pair under ~25 %. The honest
reading of BOTH tables: r2's LIT ladder was already monotonic *under this mask* — the flat
gradient the owner saw came from whole-frame classification, where meter/digits/chips
dominate and the speaker delta hides in one bucket. What r3 changes objectively is the
**family staging** (r2 showed no orange and no white until full-scale; r3 stages O-family
ember at mid and a W-family white-hot core AT the ceiling) plus geometry restaging: the disc
ramp is now piecewise (knee at `SPK_LADDER_MID` 520) so the probe-measured envelope levels
0/308/520/1000 land on distinct rungs **8/11/14/18 px** (r2 linear gave 8/11/13/18); rim
luminance is staged in HARD tiers with boundary steps (onset 200 → default tone always shows
ember; 450 → 2-px thick ember; 750 → near-pure SUN + halo + extra pass; fades within tiers
monotone, boundaries step BRIGHTER: 46→40 % and 29→24 %); the cap carries a white-hot CORE
step at ≥ 900 that ONLY the 0 dB ceiling reaches. Fill warmth went mildly quadratic (~25 %
at defaults, ~46 % at mid, saturated at ceiling). Every rung differs in radius AND light AND
colour.

**Pulse-pair methodology (whole-strip deltas, NOT the driver-window ladder** — punch rings
live OUTSIDE the ±24 px windows by design; the glow escaping the cabinet is the point**):**
ring lifecycle is probe-verified (`[qr]` dumps every 20 ms across the burst window): spawn
tick ≤ 10340 after the trigger's rising edge, +8 px/tick radius held at `SPK_PULSE_RMAX` 64
(hold-at-max-then-dissolve — uncapped arcs from the two cones collide across the 30 px gap
and merge into a washed band, measured), fade `age*8` toward BG (at the old `age*12` the
age-7 exhibit hit 84 % fade: physically present, perceptually gone), life 8 ticks
(`SPK_PULSE_LIFE`, death ≈ 10660 ms). Event treatment while the band is at full thickness
(age ≤ 2): THREE passes + a BG_DEEP separation groove on the outer edge (the sun's proven
sticker technique, G7) + birth radius offset 6 px clear of the surround — measured why: a
ring born inside the envelope-driven stack (burst peaks lift the cone to r15 + tier-2 ember
at r20-21 per cycle) collapsed into one "driver motif" read (neutral verdict 1/10). PLUS the
cabinet strike-flash: both bezels draw in SUN while any ring is age ≤ 2 — the gate window
must cover the WHOLE event-band life, because gating at age ≤ 1 alone missed the exhibit
shot by ONE tick of phase luck (probe: age 1 @ 10340, age 2 @ 10380; measured flash ink:
young frame 64 warm px, every other frame 0 — event-exclusive by construction). Final pair:
young whole-strip LIT 11332 vs old 9476 (**−16.4 % decay**), old ring capped/faded/thin past
the bezels while the burst audio auto-stopped at ~10465 ms — sound ended, light keeps telling.

**Frame semantics (D3 resolution):** react-1-**idle** (renamed from react-1-rest) is the
pre-trigger IDLE HOLD: cones settled at rest, level meter in its DIM hold tint (mix SEL→BG
60 %, printed dB unchanged), status lamp a RECESSED DARK BLOCK (new off-language: an outline
alone read as "checkbox unchecked = maybe running" in neutral judgement). Meter-vs-cone
semantics, documented here once for all surfaces: **meters carry the SETTING (instant,
truthful about the knobs); cones carry the SIGNAL (smoothed, decays with release physics).**
A stopped instrument therefore shows held settings + settled cones + dark lamp — three
mutually consistent silence cues. hero-main regenerated consistently (playing frame: bright
meter + solid teal lamp + ember-rung cone).

**ANIM OFF equivalence**: contract unchanged (DISPLAY row 0 snaps envelope = target, no
rings, no breathe, rolls snap); `anim-off.png` re-committed from the final binary and
neutral-re-checked: *"no expanding punch rings, no partial arcs, no half-drawn or clipped
geometry … nothing looks broken or mid-animation."*

**Neutral self-scores (round-3 method — description questions, not leading ones):**
idle 8/10 ("stopped/idle-ready… dark unlit square decided it"), defaults 9/10 ("present but
moderate", thin ember onset visible), mid 8/10 ("clearly loud" vs idle mental model, thick
ember + big disc), full 7/10 overall with DECISIVE state answer ("maximum energy… brightest
rim/halo/most saturated magenta" + white core confirmed; deductions are whole-screen
crispness at 240-px source scale — residual-aesthetic class → board backlog per the round's
rules), pulse-young 8/10 ("lit orange halos + highlighted borders + RUN + pegged meter fire
together"), pulse-old 7/10 ("aftermath… barely-visible edge fragments signal decay"), hero
8/10 (all four nit fixes verified: segmented meter + graduations, labelled rail 20/50/100/200,
axis tie reads intentional, secondary grays lifted).

**Segment-count lesson** (methodology, recorded in §8.9): neutral vision twice counted
SEVEN BURST rail segments; objective pixel-run measurement found EIGHT 19-px blocks at
21-px pitch. When vision and arithmetic disagree, measure the framebuffer — and note WHY
vision erred: unlit segments at LINE-45 % tint on near-black are genuinely hard to count
at 2× zoom, which is itself why the rail uses tinted-unlit (not bare ground) segments.

## 16. Review-round decisions log (owner-directed; r1 polish + r2 fixes)

**Round 1 (polish list):** (1) four unlabeled slider mirrors read as placeholders → replaced
by the zone-status rail (§2a) + per-page contextual glyphs; (2) "FINE +0CT" ambiguous →
"FINE +0 CENTS" spelled out — font-metric reality check recorded at the emission site
(FONT_S covers ASCII 32..126, so spelling the unit beats recasing it; ±glyph is NOT in the
font and stays out); (3) editor pages wasted ~50 % vertical canvas → 32-px row pitch on
26-px boxes, note tucked under the rows, glyph strips filling the free band, scope graticule
behind the sweep curve (reference lines give the empty triangle instrument-meaning);
(4) secondary-text contrast failed at 240 px → notes/values/INFO lines lifted ONE house-gray
step (DIM2/DIM → MID); fixed rows deliberately stay DIM2 — the refusal signal must read
quieter than anything editable; footer hint untouched (its DIM-on-BG_DEEP well pair is a
ratified measured combination); (5) selected-row band strengthened one step (SURF's 12 % →
22 % magenta mix — a COMPONENT choice; the frozen token table is not touched); (6) unit
casing unified (dB/Hz/kHz, sentence-case notes) and PINNED by
`DriftGuard.test_unit_casing_convention` so a future tidy-pass cannot regress it. Row
rhythm evened by the uniform pitch.

**Round 2 (beyond the G9 CRITICAL fix):** RUN/SWAP lamp → SOLID-FILL cue language (the old
1-px "lit inner row" read as an *unchecked checkbox* in neutral judgement; a filled block
reads LIT at a glance; STOP stays an unlit outline; the word beside the lamp still carries
the meaning — colour is never the only cue, house law). BURST context/rail de-duplication
(the setting "CYC 8" lives in the context line; the rail shows the bare live "n / N").
BURST page counter promoted to FONT_L — the page's primary numeral (house typography allows
exactly one big readout per screen; an editor page had none). TONE fader widened with its
own scale-end labels (−48 / 0 dB). Attack frame retimed to glow ignition (physics: +100 ms
after trigger IS near-rest — probe-measured; the honest transient frame is the ignition one).
kit_ui.h migration path recorded as board-tracked coordination (§4). CV_MAX contract pinned
app-side after G10 exposed the host/device divergence (§9).

House design-language stayed intact throughout: tokens frozen, recipes ratified, palette
sync-tested against the site SSOT, attribution cited per component — nothing copied,
everything adapted.

**Round 3 (objective acceptance — D1/D2/D3 + hero nits):**
- **D1 graded ladder**: piecewise disc ramp (knee 520) → rungs 8/11/14/18 at the
  probe-measured envelope levels; rim luminance staged in hard tiers with boundary steps
  (onset 200 / thick 450 / blazing+halo 750); white-hot cap CORE step ≥ 900 (ceiling-only);
  mildly quadratic fill (~25/46/saturated %). Exit evidence: committed cabinet-mask audit
  tables (pxaudit.py) with monotonic growth +34.3/+49.6/+64.9 % and family staging P→O@mid
  →W-core@full (§15). Honest finding recorded there: r2's LIT ladder already passed the
  growth criterion under the mask — the flat read came from whole-frame classification;
  the durable fix is the committed objective table + the staging above.
- **D2 duplicate retire**: `speakers-loud.png` (statistically identical profile to
  react-3-mid under the reviewer's classifier) REMOVED, not re-dressed — the loud-energy
  story lives in react-3-mid/react-4-full; no two committed screens claim different states
  under one naming scheme any more. Set: 19 renders.
- **D3 idle-frame physics consistency**: renamed react-1-rest → **react-1-idle** (IDLE HOLD),
  plus three mutually-consistent silence cues built into the render itself: meter DIM hold
  tint (setting kept, activity not claimed), RECESSED DARK status lamp (an outline alone read
  as "unchecked = maybe running"), settled cones. Meter-vs-cone semantics documented once
  (§15): meters carry the SETTING, cones carry the SIGNAL. hero-main regenerated consistently.
- **Hero nits**: meter segmented (9-px blocks) + five quarter graduation ticks (-48/-36/-24/
  -12/0 dB — the bar is now verifiable against the number); rail landmark ticks LABELLED
  (20/50/100/200 above the SINE gauge — unmapped ticks were flagged, so every tick carries
  its number or it's gone); central dead-space tied with a faint axis hairline + node dot
  between the cabinets (reads intentional in neutral judgement); secondary grays lifted one
  house step via the MID TOKEN only (context line, Hz unit — no ad-hoc colours, WCAG floor
  retained: MID sits between ratified DIM 9.70 and TEXT 16.87 on the house ground).
- **Punch-ring event register** (found by neutral vision during D1 work, fixed by probe +
  measurement): young bands get 3-pass thickness + BG_DEEP separation groove + 6-px birth
  clearance from the surround; cabinets strike-flash (SUN bezels) while any band is at full
  thickness (age ≤ 2 window — gating narrower missed the exhibit shot by one tick of phase
  luck, measured); ring life 6→8 ticks, fade age*12→age*8 (perceptual tail), radius cap 64
  hold-and-dissolve (uncapped collision across the gap measured as washed noise). Verdict
  went 1/10 → 8/10 "a punch/hit just happened" on the retimed young frame (§15).
- Frozen surfaces honoured: menu IA, generators, AUDIO PATH (wav sha `0c3bee8e…` invariant
  through every r3 iteration — all changes are main-loop drawing), budgets discipline,
  ANIM-OFF equivalence (re-proved), voice-split zero-hit rule (re-audited after this wave).

## Identity-probe archive

### FM-1_653 (subtest v0.3 release act, 2026-12-23T20:38:26Z)
- Command: `tools/make_catalog.py --check-identities FM-1_653` (live hub catalog fetch)
- Verdict: **FM-1_653: FREE** — rc=0; 0 blocked, 0 soft-flagged
- Catalog stats at probe: 1122 specific claims, 22 generic-placeholder claims (catch-alls
  like `FM-1_\d{3,8}` are non-exclusive — they neither grant nor block a claim), 7 reserved entries.
- If the hub ever enforces catch-alls exclusively, re-run with hub maintainers before reuse.
