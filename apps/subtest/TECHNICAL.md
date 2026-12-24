# SUBTEST — TECHNICAL.md

The engineering surface of apps/subtest. The musician-facing guide lives in `README.md`;
this file carries everything structural: control-routing rationale, menu state machine,
speaker-animation architecture, budget math, verification ledgers with verbatim outputs,
bug-class forensics, attribution and identity governance. Voice-split rule for this wave:
**mechanism words live here and in code comments; benefit words live in the README and in
`app.json`'s description/tagline** (those two fields feed `catalog.json` → site cards +
play-page copy on the next catalog regeneration — flagged, not edited here).

Status of this branch (`feat/subtest-xwave`, continuing the GUI wave): the GUI waves are
complete AND all three owner review rounds were delivered — round 2 fixed the reactive-speaker CRITICAL verdict (measured proof
matrix, §15); round 3 made acceptance OBJECTIVE: committed cabinet-mask audit tooling
(`scripts/pxaudit.py`) with pre/post tables showing monotonic graded growth (+34.3/+49.6/
+64.9 %) and family staging, duplicate frame retired (D2), idle-frame physics made honest
(D3: idle-hold semantics + hold-dim meter + recessed off-lamp), hero nits closed, punch-ring
event register rebuilt by probe measurement (1/10 → 8/10 neutral verdict). The **x-wave** (owner
real-hardware field report) then adopted the FULL panel — all seven encoders drained and routed
(§1a–1b), every button and key bound to a real job or an explicit documented why-not (§1c–1d),
state recording across power cycles (§17.1), and mono-layer LED choreography (§17.2); the audio
path stayed byte-identical throughout (§17.6). All host proofs
green on the final binary; device channel still `beta` pending owner-bench V5 (now including the
field-report verification asks in §13). No
tag/release/publish act was performed from this branch (§12); the subcore-v0.4 pin bump is
DEFERRED per overseer ruling R1 (§17.3).

---

## 1. Hardware map & control routing (rationale)

FM-1 panel inventory available to an overlay app (CORRECTED for the x-wave — see §1a):
**7 quadrature encoders** (ids 0..6), **14 buttons** (ids 0..13), **27 note keys** (bits 0..26
= F3..G5), mono matrix LEDs in three intensity layers, USB-MIDI in, MASTER pot (platform's).
Every physical control is now bound to a real job or carries an explicit documented why-not
row — no silent omission (owner directive + overseer ruling R2).

### 1a. FIELD-BUG root cause & fix evidence (owner report 2026-12-23)

Owner tested SUBTEST v0.3 on a real FM-1: *"Only the Master volume works. The rest i didn't
test."* Static truth from `hal/fm1_input.h` (read, not guessed): `FM1_NENC = 7`, and the
quadrature decoder runs for **all seven** encoder slots every frame regardless of app usage
(`fm1_in.enc_steps[e]` accumulates for e = 0..6 unconditionally; `fm1_enc_take(e)` drains one).
v0.3 drained **only** `ENC_KNOB1..4` (ids 2..5). A panel that wires its physical rotaries to
`ENC_SELECT`(0) / `ENC_ALGORITHM`(1) / `ENC_PRESETS`(6) therefore left those detents queued
forever and never read — while MASTER worked because it is a **platform-side ADC pot** applied
as volume entirely outside the input matrix. Fix: drain **all seven** ids every main-loop pass
and route via an explicit alias matrix (§1b) that PRESERVES the legacy v0.3 semantics exactly
(frozen WAV-sha contract) while making ids 0/1/6 live. Evidence: build green (identity FM-1_650),
host WAV sha256 `0c3bee8e…` unchanged, 35 drift-guard tests (`tests/test_xwave_matrix.py`),
`scripts/panel_probe.txt` drives enc 0..6 on the host rig, `scripts/xwave_controls.txt` proves
the new paths run + vision-checked. Owner device probe: turn each rotary and watch the readout —
every knob now moves its axis (the defensive drain is wiring-agnostic).

### 1b. Encoder routing matrix (all SEVEN ids drained every pass)

| id | HAL name | routed logical axis | status |
|---|---|---|---|
| 0 | ENC_SELECT | frequency | **LIVE** — drained + aliased (was dead pre-fix) |
| 1 | ENC_ALGORITHM | level | **LIVE** — drained + aliased (was dead pre-fix) |
| 2 | ENC_KNOB1 | frequency (log ladder, glided portamento) | **LIVE** — legacy primary |
| 3 | ENC_KNOB2 | level −48..0 dB | **LIVE** — legacy |
| 4 | ENC_KNOB3 | pattern zone (five 25.6-detent bands: SINE 0–25, SWEEP 26–51, BURST 52–77, NOISE 78–102, IMD 103–127) | **LIVE** — legacy |
| 5 | ENC_KNOB4 | contextual per zone (fine trim ±50 ct / duration / cycles / bandwidth) | **LIVE** — legacy |
| 6 | ENC_PRESETS | pattern zone | **LIVE** — drained + aliased (was dead pre-fix) |

In the MENU layer the same axes become navigation (axis 0 = cursor, axis 1 = adjust row,
axes 2/3 = page forward/back), reusing the SAME canonical `KN[]`→`P[]` array so engine glides
carry every edit and play/menu states can never diverge. The alias mapping is additive: several
physical ids may target one axis (redundant panels stay coherent); legacy ids 2..5 keep their
EXACT v0.3 roles so the frozen audio render is bit-identical. Mirrored by
`tests/test_xwave_matrix.py::EncoderRoutingMatrix`.

### 1c. Button matrix (all FOURTEEN ids: real job or documented why-not)

| id | button | job | status |
|---|---|---|---|
| 0 | OCT_DOWN | frequency → low-band anchor (~20 Hz, KN0=0) | **LIVE** |
| 1 | OCT_UP | frequency → high-band anchor (~200 Hz, KN0=127) | **LIVE** |
| 2 | FX | — | **UNUSED**: effects processing would contaminate the calibrated stimulus this instrument exists to measure; reserved for a future wave |
| 3 | SEL | menu open / close (toggle); sound keeps running | **LIVE** (unchanged) |
| 4 | ENV | — | **UNUSED**: envelope editing is parked pending owner masterplan ratification |
| 5 | LFO | — | **UNUSED**: a modulation source is research-driven generator semantics, out of a measurement instrument's scope |
| 6 | EDIT | deep-link: jump to the SOUNDING voice's editor page (zone→page is 1:1, `ui_page = pub_zone+1`); opens the menu, sound keeps running | **LIVE** |
| 7 | GLO | panel backlight toggle via the HAL backlight layer (`fm1_led_bg`/`fm1_led_bg_ns`) — device-real ("labels readable in the dark"); host-inert by nature of the rig (no physical panel) | **LIVE** |
| 8 | HOME | silence-with-fade (~800 ms bounded ramp; trim resets at exact zero); global law | **LIVE** (unchanged) |
| 9 | SAVE | manual persist flush — requests a state write at the next engine-silent moment (settle + silence gated; never clicks) | **LIVE** |
| 10 | ARP | **LIVE (P1b)**: arpeggiated figure over the sweep rungs — cycles the committed 14-step octave/fifth pattern (`ARP_PAT`) across the drop-ladder detents at 150 ms/step while a SINE sounds; re-press toggles off (tone holds the last figure note); every step rides the glide channel (`KN[0]/P[0]`, hand-beats-machine takeover). Owner-approved joy-feature; rationale + doctrine in §18.1 | **LIVE** |
| 11 | SEQ | **LIVE (P1b)**: the drop-ladder walk — steps 120→80→60→40→30→20 Hz (`LAD_RUNG`) with an 800 ms dwell per rung, LED chase marking position on the ratified sweep-chase lane; one-shot (descent ends HOLDING the bottom rung until the owner acts — nothing is ever cut). Same takeover laws as ARP. §18.1 | **LIVE** |
| 12 | PLAY | trigger / stop toggle; global | **LIVE** (unchanged) |
| 13 | REC | — | **UNUSED**: the FM-1 USB-audio class is output-only — there is no capture path on this hardware |

10 LIVE + 4 documented-why-not = 14/14 accounted (P1b moved ARP/SEQ off the parked list —
owner-approved joy-features with real jobs; the x-wave "arpeggiator implies a sequencer
engine" rationale died with the engines that made it true: the walkers synthesize their own
sequencing, main-loop only, zero new ISR surface). MAIN-loop handlers write `KN[]`/`P[]`/UI state
directly (glide-mediated like a knob turn); none posts an ISR-audio event code, so the audio
event protocol is untouched. Mirrored by `UpperRegisterKeys` / source-text guards /
`test_p1_features.py::SourceGuards` (both directions: handlers present AND stale parked rows gone).

### 1d. Key matrix (all TWENTY-SEVEN keys: role or documented why-not)

| group | bits (note) | role | status |
|---|---|---|---|
| 12 white keys | 0,2,4,6,7,9,11,12,14,16,18,19 (F3 G3 A3 B3 C4 D4 E4 F4 G4 A4 B4 C5) | cumulative semitone nudge ±12 (ISR-owned trim) — the ratified grammar, byte-identical | **LIVE** (unchanged) |
| upper-register shortcut | 20..26 (C#5 D5 D#5 E5 F5 F#5 G5) | five band anchors land KN0 on the nearest committed-LADDER rung to **20 / 40 / 80 / 120 / 200 Hz** (positions 0/38/76/99/127, within 1.5%); F#5/G5 step the context knob ∓1 | **LIVE** |
| 8 lower black keys | 1,3,5,8,10,13,15,17 (F#3 G#3 A#3 C#4 D#4 F#4 G#4 A#4) | — | **UNUSED**: chromatic neighbours between the mapped whites; a separate trim quantum would fork the ratified ±12-semitone KDELTA grammar without sub-semitone engine support inside this footprint, and an anchor cluster there would duplicate the upper-register shortcuts. Their LEDs stay dark — no phantom affordance |

12 + 7 + 8 = 27/27 accounted. Upper-register handlers are main-loop `KN[]`/`P[]` writes only
(glide-mediated, C5 contract); the white-key nudge path is byte-identical (frozen contract).
Mirrored by `tests/test_xwave_matrix.py::UpperRegisterKeys`.

MASTER stays the **platform's** USB-output trim — never routed to the app and never
double-managed: the app's level axis (KNOB2 / logical axis 1) sits below it, so a recalled
level can never fight the global output pot. (§1b encoder axes and §1c buttons are the app's;
MASTER is above both.)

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

`docs/screens/*.png` (**19 files, 209,606 B total**) — host-rendered by the established
pipeline (run_host.sh PPM → 2× NEAREST PNG), from the FINAL round-3 binary of this branch
(tour script `scripts/menu_tour.txt` + proof script `scripts/reactivity.txt`; both
sha-deterministic, §8.7 double-run). Per-file sha256 prefixes are recorded in the commit
history. These double as site-gallery material later (one render, two consumers — kit
precedent). Committed set: hero-main, speakers-attack (glow-ignition timing),
roll-midflight, burst-pulse, settled-breath, menu-tone, menu-imd, menu-display, menu-info,
anim-off, backdrop-dusk-sun, backdrop-grid, palette-grey, and the six-frame reactivity
proof sequence react-1-idle … react-6-pulse-old (§15). Round-3 retirements/rename (D2/D3):
`speakers-loud.png` REMOVED (duplicate content under a distinct state name) and
`react-1-rest.png` → `react-1-idle.png` (honest IDLE-HOLD label). **X-wave**: `menu-info.png`
regenerated — the INFO card now carries the setup-recall diagnostic line (§17.1); re-rendering
menu_tour + reactivity on the new binary proved the other 18 frames PIXEL-IDENTICAL (§17.4), so
the set stays coherent at 19 files. `screen.png`
(= hero-main, catalog representative-render convention) refreshed with the set. README
embeds ten of them with relative refs that render on GitHub and points at the full gallery.
Objective re-measurement tooling: `scripts/pxaudit.py` (§15 — stdlib-only, mask + classifier
committed alongside the frames they audit).

**P1 wave (§18.5/§18.4)**: the set grew to **27 files / 320,693 B**. Eight frames were
legitimately REGENERATED from the final-binary tour render (page-chip denominator /8→/12,
the TONE-page advice line, the INFO-card respace, palette quantisation; eleven others proved
PIXEL-IDENTICAL and were kept — regenerate-only-what-moved), and eight were ADDED:
`menu-polarity`, `menu-phase`, `menu-calib`, `menu-crawl` (the guide pages), `spectrum-rail`
+ `sweep-glyph-live` (F1, both carrying the WHAT WE SEND honesty label), `seq-descent` (the
P1b ladder walk mid-descent) and `noise-bands` (BAND=WOOFER live). The wrap-law incident
that invalidated the mid-tour annotations is told in §18.5; `TourNavigation` now guards the
class permanently. Critical vision self-assessment of every addition: 8/8 ready, zero
rejects (§18.4).

**Adoption wave (Item-0, folded-in backlog polish)**: twelve frames legitimately REGENERATED on the Item-0 binary — the
SINE-zone status rail moved from a LINEAR handle seat to the log scale the printed
20/50/100/200 row invites (`st_fx_to_pos_milli`, the integer inverse of the committed
LADDER), the 50/100 Hz landmark ticks re-seated to their true log positions (x102/x153),
and the SEQ walker descent now draws its six LAD_RUNG rungs + a filled direction triangle +
the "SEQ DESCENDING" caption. Every mover's numpy diff was verified RAIL-CONFINED (bbox
y344..397 only — speaker/readout pixels untouched; pxaudit ladder reproduces exactly
+34.3/+49.6/+64.9%). Provenance note found the hard way: the P1-era documentation renders
were made through `tests/run_host.sh` directly, whose APP_VER default is **"dev"** — the
committed INFO card visibly carries that token, so the adoption-wave gallery renders match
that convention (rendering with the release version string would fake a one-word mover on
menu-info alone). Set: **27 files / 321,014 B**.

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
   **X-WAVE field-report verification (owner bench, §1a/§17):** turn each of the seven rotary
   encoders and confirm every one moves its axis (the defensive-drain fix is wiring-agnostic —
   `scripts/panel_probe.txt` mirrors this on the host rig); power-cycle to confirm the setup is
   remembered (§17.1) and that a deliberately corrupted settings sector falls back to defaults with
   the loud INFO diagnostic (`SAVED DATA UNREADABLE`); check GLO backlight visibility and the RUN
   pulse / sweep chase readability on the real mono panel (§17.2).
2. **Release choreography (T5, owner)**: §12 duties (identity probe, ledger row, SUPPORT ID
   string re-point) — none are this branch's acts.
3. **Phase-1 core helpers — PIN DEFERRED (R1, §17.3)**: the subcore-v0.4 bump is deferred because
   its post-link device gates (residency + layout canary) structurally assume the stock dinghy
   engine and reject every overlay; those gate inputs live outside this footprint. The
   TODO(audio-phase-1) tags therefore stay as documented-inert annotations: the in-app `slstep`
   slew is shape-identical to `ag_slew` and already carries the C5 per-sample glide contract on
   every parameter path, so nothing is blocked today. Wiring `master_gain.h` awaits the coordinated
   base-side window (overlay-aware residency exemption OR builder-side per-app residency list —
   owner-decided backlog).
4. **Persistence — SHIPPED app-side this wave (§17.1)**: minimal honest state recording (knobs,
   menu page/cursor, display prefs) with settle + silence-gated writes through `settings_save`,
   epoch + range + CRC refusal, and wear-bounded coalescing. The former "future coordinated
   store-contract wave" posture is superseded for THIS scope; cross-app slot/blob sample storage
   remains a separate concern should samples ever need it.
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

## 17. X-WAVE addendum (owner field report → full-panel adoption; 2026-12-23)

This wave answers the owner's real-hardware report (*"Only the Master volume works"*) plus the
directive that the app **use every physical control** and keep **LEDs responsive**. Everything
below landed inside `apps/subtest/**` only (footprint honoured); no submodule / tools / site edit.
Control matrices are in §1a–1d; this section carries the mechanism the matrices point at.

### 17.1 State recording — design, storage facts, wear math, gating (§1c SAVE, §13 item 4)

The instrument now **remembers the operator's setup between power cycles**. Platform facts were
READ from subcore `platform.c` + `store.h`, not assumed:

- `settings_save`/`settings_load` wrap `area_save`/`area_load` with `STORE_MAGIC` (per-app
  isolated — a cut save from another firmware cannot be read back as ours). Payload region: one
  4 KiB sector at `SETTINGS_AT`, `SECTOR_MAX = 4084` usable bytes. The record is **14 bytes**
  (`st_persist_t`: epoch u32 + kn[4] + ui_page + ui_cur + ui_vals[3] + reserved; 16 with struct
  alignment) — three orders of magnitude under the sector limit.
- **Corruption refusal is free**: `area_load` validates `[magic][len][crc32]` and returns -1 on
  ANY mismatch, leaving the caller's buffer untouched. On top of that the app refuses a stale
  `epoch` (schema bump ⇒ older data cleanly rejected ⇒ factory defaults) and range-checks every
  field (knob ≤127, page < NPAGES, cursor within the page's rows, display prefs within their
  enums). Three independent refusal layers; an out-of-band or truncated record can never be applied.
- **Power-cut safety is free**: `area_save` writes the payload FIRST and the header LAST — the
  source comment is literal, *"the header last: a cut save stays invalid."* An interrupted save
  leaves magic/len/crc inconsistent, so the next boot refuses it and falls back to defaults. No
  app-side journaling needed.
- **Wear math**: NOR flash is rated ~100,000 erase cycles per sector (the figure cited in the
  platform comment). Writes are **debounce-settle gated** (`ST_PERSIST_SETTLE_MS = 2000`: the live
  state must be QUIET for 2 s after the last change) AND **coalesced** (change detection compares
  against the previous poll, so a continuously-moving knob keeps resetting the settle window — at
  most one write per settling action). Worst-case ceiling (a NEW distinct settled state every 2 s,
  24/7) = 43,200 writes/day ⇒ ≥2.3 days even under absurd continuous fiddling that no human
  produces; a realistic ~50 discrete setup settles/day ⇒ ≥5.5 years minimum, and ordinary use
  (occasional re-tuning) lands in decades. One sector, one app's magic: wear is bounded and slow.
- **Gating policy (never click, never brick)**: the erase runs ~50 ms with interrupts OFF, so a
  write may only land when the engine is SILENT (`pub_state` run/fade/dip all clear). A setup
  changed *while playing* is therefore written at the next quiet moment — an honest limitation,
  stated plainly, not hidden. `SAVE` (btn 9) forces past the settle wait but NEVER past the
  silence gate. A failed write simply retries at the next settle; it never blocks the instrument.
- **Boot recall + loud diagnostic**: at power-on the record is loaded and validated BEFORE the
  palette/motion hooks; a valid record restores knobs, menu page/cursor and display prefs, three
  distinct outcomes reported on the INFO page — `SETUP RESTORED` / `FACTORY DEFAULTS` (first run)
  / `SAVED DATA UNREADABLE` (refused, wears the warning token). House exit-family culture: an
  absent or corrupt state is NEVER a silent wrong-state; the diagnostic is loud but proportionate
  (a config fallback is not a fatal error, so no crash-screen alarm).

### 17.2 Panel LED choreography — NON-RGB capability honesty + budget (§1c GLO, RUN, sweep)

**Owner law: the FM-1 LEDs are NOT RGB.** They are mono matrix LEDs in three intensity layers —
bright (`fm1_led`), glow (`fm1_led_dim`, ~1/24 brightness via `fm1_led_key_glow`), and backlight
(`fm1_led_bg` + `fm1_led_bg_ns`). The 16 WS2812-class RGB pads (`lcd.c:197`, SPI1 group B PC10)
are **SMK-37 Pro only** and are never promised here. Every effect is expressed through those
layers ONLY; perceived brightness comes from integer duty and layer choice, never fabricated fade.

| effect | layer / id | writes per main-loop pass | active when |
|---|---|---|---|
| RUN pulse (level-aware) | bright, PLAY btn (id 12) | 1 | always; duty = 1..7 of 8 steps from `st_env` while running |
| sweep chase | bright, key ids 14..40 | 27 | only `pub_zone == Z_SWEEP && running` |
| held-key display | bright, key ids via `KB[]` | ≤12 | when not chasing (yields to the chase — arbitration logged) |
| menu landmark | glow, SEL btn (id 3) | 1 | `menu_on` |
| backlight toggle (GLO) | bg, all columns | 11 (device only) | on toggle press |

Steady state on MAIN ≈ 14 array bit-ops/pass (RUN 1 + held-keys ≤12 + menu glow 1); ≤28 during a
sweep chase. **Every write is a main-loop array bit-op** — the HAL scanner consumes them at the
column rate, so there is NO SPI bus cost (unlike the screen) and ZERO writes touch the ISR or the
audio path: audio precedence stays intact (pixels/LEDs never precede sound). Budget measured into
the build (image/RAM below); no per-tick allocation.

Two honest reclassifications (R2 allows a real job OR an explicit why-not; these are real jobs
whose naive form is physically impossible on this hardware, so the capability-honest equivalent is
documented rather than faked):
- **Level brightness** was specified as a raw-column strip; the same 27-key matrix is already
  committed to the sweep chase / held-key display (one resource, one master), so level is folded
  into the RUN-pulse DUTY (louder ⇒ denser pulse ⇒ brighter perceived level). Equivalent cue, no
  resource collision.
- **Menu-row selection glow** cannot mark a specific row: FM-1 rows render on-screen and the
  matrix carries no per-row LED. The SEL-button glow beacon therefore signals menu ENGAGEMENT (an
  honest "you are in the menu" landmark), not a row index.

### 17.3 Pin-deferral ruling (R1) + glide equivalence (TODO(audio-phase-1))

**Ruling: the subcore-v0.4 pin bump is DEFERRED** (overseer decision). Empirical evidence captured
on the probe tree: building ANY overlay app against v0.4 fails its POST-LINK device gates —
`residency_check` demands 16 dinghy-internal functions present and placed (renamed / inlined-away
marks fail loudly) and `check_layout_canary` reports `UNDOCUMENTED LAYOUT SHIFT (11 entries)`
against the stock-dinghy geometry baseline. Both gate inputs live in the submodule
(`tools/build.py`, `audio_residency.list`, `layout_canary_baseline.json`) — OUTSIDE this footprint
— and an overlay replaces `dinghy.c` wholesale taking its job, so those gates structurally assume
the stock engine. The CI PR gate (`--check` + `--host-tests`) is UNAFFECTED (both bypass the
build.sh gates); a tagged release WOULD break for both apps until base support lands. Decision:
keep the pin at **a2860a4 (subcore-v0.3.1)**; do NOT attempt out-of-footprint changes to unlock it.

**Glide equivalence argument** (why the C5 contract is honoured WITHOUT the v0.4 header): the
`TODO(audio-phase-1)` markers anticipated core master-gain / shed-with-fade helpers
(`master_gain.h`, OberVave-lineage, per-sample C5 contract: no instantaneous level swap visible to
the ISR). Those APIs are unreachable on the shipping pin (absent from v0.3.1; bumping breaks device
builds per above). The app ALREADY implements the ratified pattern in-app: `slstep()` is the
minimum-step, floor-guarded slew whose SHAPE is identical to `ag_slew` — the floor guard prevents
the stall class when `|error| < 2^shift` and guarantees it settles EXACTLY on target — and EVERY
parameter-change path rides it (knobs, menu edits, band anchors, context steps, zone swaps via the
dip, burst/sweep transitions): per-sample glide, exact endpoints, idle writes explicit zeros.
Attribution to the OberVave/SLOOP lineage is cited in-source. So C5 is satisfied today; wiring
`master_gain.h` is queued behind the coordinated window (base-side overlay-aware residency
exemption OR builder-side per-app residency list — owner-decided backlog). The markers stay as
documented-inert annotations recording the intended adoption when it becomes reachable.

### 17.4 Refreshed verification ladder (x-wave binary — real runs, condensed verbatim)

- **Audio WAV sha256 `0c3bee8e99e87fefcc309f62f15b5372157ba288f526f64ce2da911857c41a0a`** — the
  frozen fingerprint, UNCHANGED across every commit of this wave (§17.6).
- `gen_tables.py --check`: **OK — embedded tables current**.
- `pxaudit.py` on react-1..6 (committed gallery frames): LIT 3076 → 4132 (**+34.3%**) → 6180
  (**+49.6%**) → 10188 (**+64.9%**) → 6948 (−31.8%) → 6948 (+0.0%). Monotonic graded growth
  REPRODUCES the §15 committed tables exactly — the speaker pixels are byte-identical (§17.5).
- `spectral_check.py` on the hello render: **21 pass, 0 fail** (windows W0 pre-trigger silence,
  W1 sine freq/THD −116 dB/crest/DC, W2 trimmed sine, W3 sweep start/mid/200.0 Hz endpoint, W4
  burst freq + polarity-positive-first + auto-stop exact zero, W5 noise RMS + tilt, W6 IMD F1/F2
  7000 Hz + 4:1 ratio, W7 HOME bounded ramp + exact zero). Detectors zero-defect.
- **Determinism double-run**: two full `build_app.py subtest --host-tests` runs produced
  byte-identical output — 13 artifacts (1 wav + 12 png), `diff` empty, WAV sha `0c3bee8e…` in both.
- Suites: **subtest 89 OK** (54 prior + 35 new `test_xwave_matrix.py`); **repo 113 OK**.
- Gallery: re-rendered menu_tour + reactivity on the NEW binary and pixel-diffed every committed
  frame — **18 of 19 PIXEL-IDENTICAL** (max channel diff 0), only `menu-info.png` moved (the INFO
  diagnostic line; diff 181 confined to the new bottom row). Regenerated; count stays 19 (§11).
- Voice-split grep over public surfaces: `app.json` {name, description, tagline} = **0 mechanism
  hits** (description 263 chars ≤ 280 catalog cap); README = 2 matches on an aggressive term list,
  both inspected-and-benign (required GPL/SubCore lineage attribution; the "*Engineers: … lives in
  TECHNICAL.md*" signpost that IS the voice-split boundary). No mechanism explanation leaks into
  benefit surfaces.
- `xwave_controls.txt` runtime proof: exit 0, no fault/assert/trap, wav + 13 screens; vision-checked
  — the C#5 anchor shot reads exactly **20.0 Hz** with the band slider at the left landmark, and
  the EDIT shot shows the MENU-headed TONE page (LEVEL −10.2 dB selected, FINE TRIM +0 CENTS) with
  RUN still lit (sound kept running per house law).

### 17.5 Budget deltas (measured, x-wave binary vs the v0.3.1 GUI-wave baseline)

Real `build_app.py` log lines (identity FM-1_650 dev package, 612,263 B):

| metric | GUI-wave baseline | x-wave | delta | budget |
|---|---|---|---|---|
| image (.text+.rodata+.data) | 73,084 B | **74,916 B** | +1,832 | of 581,564 |
| RAM (.data+.bss) | 14,496 B | **18,672 B** | +4,176 | of 98,304 |
| pool | 42,240 B | **42,240 B** | **0** | of 344,064 |
| asset budget (font/icon/splash/backdrop) | 0.0 KiB | **0.0 KiB** | 0 | of 64 KiB |

`.ram_text` 916 insns, no calls; loader image 10,552 B; carve/window unchanged. **Attribution,
honestly**: the growth is x-wave FEATURE code (persistence statics + record structs, the key/button
main-loop handlers, LED choreography, the INFO diagnostic string) — NOT glide adoption. The pool
delta is ZERO because no v0.4 `ag_pool` ring is adopted (pin deferred per R1; the `slstep`
equivalence of §17.3 carries the C5 glide contract in-app). All metrics sit well inside their
budget gates; the build reports `ok` on every line.

### 17.6 WAV-sha invariance statement (exact)

The host-rendered audio acceptance artifact is **byte-identical across every commit of this wave**:
sha256 `0c3bee8e99e87fefcc309f62f15b5372157ba288f526f64ce2da911857c41a0a` — 1,993,216 frames,
2 channels, 44.1 kHz, 16-bit, 7,972,908 bytes — the same frozen fingerprint recorded since the
GUI wave. This is PROOF the audio engine is untouched: every x-wave addition (the all-seven encoder
drain + routing, the upper-register key shortcuts, the button jobs, persistence, the LED
choreography) lives in the main loop / panel layer and NONE of it reaches the per-sample render
path. The white-key nudge grammar, the frequency ladder, the glide machinery and the detector
ladder all consume the same bytes (spectral_check 21/0 re-confirms on this binary). The single
screen-pixel change in the whole wave is the INFO-page diagnostic line (§17.4); audio is invariant.

---

## 18. P1 WAVE ADDENDUM (masterplan phases P1 + P1b; delivered on `feat/subtest-p1`)

Scope: ratified masterplan v2 — research features R1-R9, F1 spectrum-during-sweep, and the
owner-approved joy-features (P1b: ARP/SEQ walkers replacing their parked why-not rows).
Version stays 0.3; dev identity FM-1_650; no tag/release/publish acts taken (mission law).
Every claim below re-measures from committed files; the numbers land in §18.4 at delivery.

### 18.1 Walkers (P1b) — doctrine

Owner ruling (§6.3 of the masterplan record): joy-features wanted, scheduled AFTER core,
riding existing machinery. Delivered exactly that shape:

* **Constants**: `WK_SEQ_MS = 800` (six rungs ≈ 4.8 s descent), `WK_ARP_MS = 150`
  (~2.1 s per 14-step figure cycle). Patterns come from the committed tables
  (`LAD_RUNG` = {99,76,61,38,22,0} detents → 120.4/79.3/60.4/39.8/29.8/20.0 Hz, each
  within the ratified 1.5% landing budget of its research target; `ARP_PAT` = octave/fifth
  palindrome, cyclic, no adjacent duplicates) — generator-gated, single source of truth.
* **Audio precedence (C5 strict)**: the automation writes ONLY `KN[0]/P[0]` — the same
  glide-mediated channel a knob turn or band-anchor press uses. Every rung transition
  therefore rides the portamento; nothing is ever stepped into the audio path, and zero
  ISR surface was added (main-loop only). Measured landings off the rendered WAVs:
  ≤ 0.11 % from table targets (probe suite §18.3).
* **Priority / takeover laws (deterministic order)**: keys held > engine-stop or zone-drift
  (with a 200 ms grace window covering dip + trigger latency, so arming from another zone
  never self-cancels mid-swap) > dwell expiry. HOME disarms inside the global fade; a freq
  -knob turn cancels; TONE AT / F1 edits cancel; re-press toggles off; ARP/SEQ pressed in
  the same pass as HOME loses (HOME wins — no queued-EV_PLAY resurrection path).
* **Semantics taste**: SEQ is ONE-SHOT — the descent ends HOLDING the bottom rung until
  the owner acts (nothing is ever cut; P4 taste). ARP cycles until cancelled, holding the
  last figure note. Arming from STOP posts EV_PLAY exactly once (it is never posted while
  running, so it cannot stop a sounding engine); arming from another zone lands on SINE via
  the existing pattern-knob dip machinery.
* **LEDs**: the walk rides the RATIFIED sweep-chase lane verbatim (`idx = detent·27/127`,
  clamped) — one resource, one master; the documented arbitration (chase is time-critical
  motion, held-keys static affordance) is unchanged. Budget: 27 array writes/frame either
  way; zero ISR-path pixels/LED writes; mono three-layer doctrine untouched (no RGB anywhere).
* **Persistence interplay**: `KN[0]` churn resets the settle window, so the coalesced writer
  persists nothing mid-walk and exactly once afterwards — by construction, not by luck.

### 18.2 Spectrum-during-sweep (F1) — model, honesty, cost

* **What it is**: an ANALYTIC bar spectrum driven by taps off the engine's OWN generated
  signal — the published increment-derived frequency plus the smoothed envelope (`st_env`).
  Two surfaces: the status rail REPLACES the progress gauge only while a SWEEP RUNS (the
  tallest bar IS the position; stopped sweeps fall back to the ratified gauge — evolution
  confined to the live moment), and the SWEEP-page glyph raises bars in front of the
  trajectory ghost (curve and dot kept as the map; edge labels reseated clear).
* **Honesty label**: both surfaces carry `WHAT WE SEND` on-panel; README and this register
  disclose the model in plain words. It is never a room measurement and never implies one
  (mission F1 law; voice-split: mechanism terms stay here, benefit words live upstream).
* **Model**: 24 log-spaced bins (`SPEC_POS`), Q8 illustrative lobe (`SPEC_LOBE`: support
  d ≤ 8, monotone non-increasing, zero from d = 9 — invariant-gated). Display gain ×4 with
  an `hmax` cap, calibrated across THREE measured vision rounds: the published envelope
  rides `pub_amp`'s scale (≈155 milli at the gentle default level, not the ≈310 raw
  arithmetic suggests), so unboosted peak bars stood ~3 px on the 36 px rail — "legible to
  nobody", twice, verbatim. An RTA's vertical axis auto-ranges too; the honesty lives in
  WHAT WE SEND and in the pure-state inputs. The cap makes loud content saturate
  meaningfully, never overflow (proof: env ≤ 1000 · hmax ≤ 56 · w·4 ≤ 1024 ⇒ 57.3 M « 2³²).
* **Truncation history (kept as a lesson, guarded by tests)**: the first emission declared
  `uint8_t` for a Q8 peak weight of 256 — one past range. The compiler truncated 256 → 0
  with a warning nobody read; centre bars rendered at zero height and the SUN peak never
  lit. `gen_tables --check` could not see it (both sides agreed on the INTENDED value); the
  Python mirrors read generator ints. Fixed to `uint16_t`; `test_p1_features.py` now sweeps
  EVERY emitted static table against its declared C type, closing the blind spot system-wide.
* **Anim-off equivalence**: bar heights are a PURE function of published state (no animation
  clock, no easing table enters the model) — proved on pixels, not asserted: settled-idle
  glyph frames under ANIM ON vs OFF differ by max-abs-diff == 0 across the WHOLE frame
  (speaker breathe phase included; the freeze-at-toggle is the ratified reduced-motion
  behaviour). Mirrored by the suites.
* **Tuple plumbing**: the redraw-throttle tuple gained the env quantum in previously FREE
  bits 16-18 (collision-audited field-by-field; `StqTupleLayout` test guards the bit map —
  an earlier draft had stacked it onto the progress nibble and review caught it pre-build).
* **Cost census [E]** (estimated, host rig cannot measure device frame time — stated as such,
  not upgraded to [H]): two call surfaces under the EXISTING throttles (rail redraw ≥ 50 ms;
  glyph poll ≤ 100 ms) ⇒ ≤ 25 fps ceiling inherited; SPI blit geometry unchanged (same canvas
  sizes as the gauges they augment); added work ≈ 27 canvas rects per redraw, CPU-side,
  negligible against the blit-bound budget (~77 ms full screen at 12 MHz).

### 18.3 Proof-methodology update — what the detector regime forced

The external `glitch_detect` tool's STEP class fires ~1130 findings on the frozen,
continuously-clean `hello.wav` ITSELF (its 256-frame block-mean heuristic aliases ordinary
musical sine content — measured this wave, side by side with the P1 renders: hello 1130,
walkers 660, BOTH step-only with zero JUMP/BLOCK/GAP/REPEAT/CLIP pipeline classes). Detector
exit codes are therefore NOT admissible proof for these renders. The physics moved into
`scripts/p1_probes.py` instead — three suites (walkers 19 checks, spectrum 5, polarity 13),
every assertion calibrated from a diagnostic round against FFT truth. The road there is
documented in-code because each failure taught something: autocorrelation pinned to the lag
boundary on 20 Hz fundamentals; median-subtracted sign counting flickering on waveform
plateaus (phantom 29-33 Hz on a verified-clean hold); hysteresis edge-counting quantizing at
±3.1 Hz (too coarse for a 1.5 % budget); fixed measurement windows missing a dip bottom by
1 ms (latency must never read as failure — search-based now); spectral ratios built on a
wrong chain model replaced by MEASURED fingerprints (centroid ordering, HP-edge shares,
sticky-corner, level-hold span). The final estimator (interpolated DFT, Hann aperture,
zero-padded, log-parabolic refined) carries an IN-RUN synthetic selftest, so every result
ships with its own calibration proof. Positive-delivery proofs complement the bounds: the
polarity flip must leave an AM crossfade notch (measured 18 % of median vs 86.7 % control
specificity) — a silent non-fire FAILS the suite instead of passing vacuously.

### 18.4 Refreshed ladder numbers (delivery gate, 2026-12-24)

* **Frozen contract (EXACT statement)**: host-rendered `hello.wav` sha256
  `0c3bee8e99e87fefcc309f62f15b5372157ba288f526f64ce2da911857c41a0a` — **INVARIANT** across
  every build in this wave (engine core, UI wave, walkers+spectrum, the F1 legibility fixes
  including the uint16 table regen, and the delivery gate). No feature this wave touches the
  hello-path audio; eight independent rebuilds agree bit-for-bit.
* **Device package**: `build/subtest.fwsc` 612,263 B / 597.9 KiB, identity **FM-1_650**
  (loader mark verified from the package bytes), sha256
  `db63a36cc927a89f611796c300e9111d6486ae27a42c94ec7eab223611865d0f` (final gate).
* **Budget deltas (real build-log line, attributed)**: `ok image 77452 B of 581564;
  RAM .data+.bss 18704 B of 98304; pool 42240 B of 344064`. Vs the x-wave baseline
  (74,916 / 18,672 / 42,240): **image +2,536 B** (P1 engine/UI/walker/spectrum code +
  regenerated tables), **RAM +32 B** (`eng_t` polarity/band fields, walker state, `pub_wk`),
  **pool UNCHANGED**. Asset-budget gate verdict: ok on all three.
* **spectral_check**: 21 pass / 0 fail. **gen_tables --check**: OK (embedded tables current).
* **Suites**: subtest 89 → **113 OK**; repo suite **113 OK** (untouched — footprint law).
* **p1_probes on the FINAL renders**: walkers **19/19**, spectrum **5/5** (including the
  anim-off whole-frame equivalence pair from the final-era archive), polarity **13/13**.
* **Determinism chains** (multi-run byte-equality, house law): `z-p1_walkers` sha256
  `d691d8ff8a0e4f325dc796be13986e2db353ac60d5eaea06c819badc79adf134` identical across
  **3** renders (spanning every display-only edit); `z-p1_spectrum` sha256
  `142c9ce946f833839e922b811a48abc97732d2ec03f70356b16694f916c89eb2` identical across
  **5** renders (gain x1/x2/x4 + the uint16 regen + final); `z-p1_polarity` sha256
  `6095e15e0c7009de1ccb77c73b2f3584d753934136c88ae7dfbeaf34e96293bc` identical across
  **2** renders. `menu_tour`/`reactivity`: committed frames re-rendered on the final binary
  prove 11 pixel-identical / 8 legitimate movers (§18.5).
* **pxaudit** (27-frame gallery, sorted order): the react ladder values are IDENTICAL to the
  x-wave baseline (3076 / 4132 / 6180 / 10188 / 6948 / 6948) — the speaker-proof sequence is
  re-proved at pixel-class level; the full table ships in the PR body; the eight new frames
  were audited alongside (range 1054-4132 LIT, all P-class dominant, palette-grey the known
  W-304 outlier by design).
* **Gallery delta**: 8 regenerated (classes: chip denominator /8→/12, TONE advice line,
  INFO respace, palette quantisation — per-pair old-vs-new max-abs-diff measured: 239 or
  214) + 8 added (`menu-polarity`, `menu-phase`, `menu-calib`, `menu-crawl`, `spectrum-rail`,
  `sweep-glyph-live`, `seq-descent`, `noise-bands`) = **27 files / 320,693 B**. Vision
  self-assessment of the additions: **8/8 ready, zero rejects** (critical review montage,
  one round). Sources: final-binary renders from wiped directories (provenance isolated).

### 18.5 The wrap-law incident (gallery audit → tour repair → permanent guard)

The house gallery method (numpy max-abs-diff of every committed frame vs fresh renders)
showed eight movers — but three of them (anim-off, dusk-sun, grid) differed by ~40 % of
pixels, far beyond any expected class. Root cause hunt ran through two FALSE hypotheses
(an encoder misroute; a scheduling race) before od-level byte inspection of the script ended
it: `menu_tour.txt`'s middle section was written under EIGHT-page arithmetic ("one hop past
INFO wraps to MAIN"), and C3 grew the table to TWELVE (INFO+1 = POLARITY). Shots P/Q/R
silently captured guide pages while every later annotation coincidentally re-aligned — a bug
class pixel diffs cannot name. Film-mode encoder-position logging plus a four-pulse
micro-experiment proved input routing clean (host/app innocent). Repair: every multi-page
move re-expressed as explicit single-detent hops (fold law: one detent = one intention),
SIM-VERIFIED BEFORE APPLYING with a ui_nav-semantics simulator (0/25 shot mismatches,
0 adjusts off their assumed page), then promoted to `TourNavigation` as a permanent mirror
guard. The other five movers were legitimate (chip denominator /8→/12, TONE advice line,
INFO respace, palette/gain classes) and regenerated from the final binary; eleven frames
proved PIXEL-IDENTICAL and were kept untouched (regenerate-only-what-moved law).

### 18.6 Owner-steer intake (received during P1; adopted AFTER core, never compromising it)

Owner directive: adopt list A1-A9 lands AFTER the ratified core is complete and ladder-green;
if scope pressure hits, CORE SHIPS and adopted-item status is reported honestly per item.
Platform facts accepted as overseer-verified against fm-1-subcore `docs/API.md` + `app.c`:
(F1) `app_audio` out-buffer interleaved L/R, 44.1 kHz, 256-frame halves (~5.8 ms), Q15
add-to ±32767, DAC −6 dB under FS — channels MAY be written independently; (F2) contract is
Q15/Q23-free (any "Q23"/"CS4344 24-bit" prose ignored; API.md rules); (F3) NO BLE MIDI on
this platform (USB-MIDI class-compliant + TRS jack 31250 baud/2 kHz poll + `kit_midi.h`
basics only — BLE attempted nowhere, promised nowhere); (F4) no stock 16-step sequencer
exists to repurpose (this wave's P1b SEQ synthesizes its own sequencing ✓ shipped).

| Item | Disposition | Design sketch recorded |
|---|---|---|
| A1 sweep freeze-on-rattle | ADOPTED — queued post-core | PLAY-key hold semantics refinement freezing the sweep at the rattle frequency with big readout; audit confirmed ZERO mid-sweep PLAY presses across all committed scripts ⇒ frozen-contract safe |
| A2 polarity pulse | ADOPTED — queued | asymmetric 1-2 Hz fast-rise/slow-decay train complementing R1's sine method; needs burst-style envelope infra + detector/probe proof |
| A3 phase-alignment instrumented | ADOPTED — queued (largest) | shared-generator second accumulator, continuous relative shift 0-360° in 1° steps (NOT an all-pass guess) + sample-accurate integer delay 0-50 ms shown in ms/m/ft (c = 343 m/s convention on-page); dual-channel per F1; deepest-null hunt UX; delay-line RAM ≈ 8.8 KB/channel vs ~300 KB pool headroom |
| A4 CTA-2010-style bursts | ADOPTED — queued | Hann-windowed ~6.5-cycle preset family on the BURST page, adjustable rests; click-safe by construction; transients still proved through detectors/probes |
| A5 safe-boot + output ceiling | ADOPTED — queued | boot-silence property VERIFIED BY CONSTRUCTION this wave: the persistence restore path writes only KN/P/UI state and never posts EV_PLAY — the engine starts STOPPED until explicit play; configurable max-output ceiling (dBFS) clamping every glide target, coherent with A7 caps and R9 warnings |
| A6 room-mode calculator | ADOPTED — queued | pure offline integer-math page: f = c/2L axial modes for dialled L×W×H, wavelengths, quarter-wave cancellation distances, nearest band-anchor/key highlight; mirror-tested |
| A7 subsonic mechanical sweep | ADOPTED — queued | 1-15 Hz soft-ramped sine/triangle BELOW the floor, hard-wired to the A5 ceiling + damage warning; cone-centering/surround-leak/portable-Fb guidance; inc = f·2³²/44100 exactness to be PROVED (small ints) |
| A8 true pink noise | ADOPTED — queued | −3 dB/oct option sharing the filter infrastructure; implementation choice open (LFSR-shaped or biquad-filtered white); ships labeled honestly whichever method wins |
| A9 crossover sandbox | CONDITIONAL — gated behind A3 landing cleanly, never blocking | complementary digital LR12/LR24/BW12, LP on L + HP on R, sweepable corner 40-200 Hz, audition points before programming external DSP/AVR |

REJECTED-FOR-YOU (owner-decided; recorded so nobody rebuilds them): BLE MIDI anything (F3
fiction); the 115 KB-framebuffer memory model (strip architecture + timing truth stands);
"repurpose the stock sequencer" (F4 fiction); Q23 prose (F2); chromatic-note key mode +
ISO 1/3-octave key relayout (backlogged candidates, NOT mid-P1 churn); YouTube-link
citations anywhere public. Status obligation honoured: this PR delivers the CORE; all nine
adopted items are queued with designs recorded above, none started on-platform beyond the
verification notes (A5's boot-silence inspection is the sole exception, and it changed
nothing — it documented what was already true).

### 18.8 Honest-limitations register (this wave)

* Rail-spectrum peak reads modest at panel scale (amber peak present, subtle in stills on
  the 36 px rail; the glyph surface is the showcase) — accepted after three vision rounds;
  further gain would compress level dynamics, which the cap already protects.
* "Presets set edges; trim stays": band presets snap KNOB4 to the preset's edge; returning
  to FULL does NOT yank the corner back. Documented on-page and visible in probe evidence
  (`R.edges_stay_trim_stays`).
* GLO backlight toggle: device-functional, host-inert BY NATURE OF THE RIG (host.c cannot
  stub `fm1_led_bg` without touching the submodule — out of footprint).
* Detector-regime caveat (§18.3) applies to any future renders judged with the external
  glitch_detect STEP class.
* Identity governance untouched: build/dev identity stays FM-1_650 per mission; the INFO
  card's SUPPORT ID string shows the released v0.3 identity (FM-1_653). No tag acts taken.
* F1 cost census is [E] (estimated), never [H]: the host rig cannot measure device frame
  time; worst case bounded by unchanged SPI geometry + existing throttles.



## 19. ADOPTION-WAVE REGISTER (`feat/subtest-adopt`; owner-steered items A1–A9 + folded-in Item-0)

Status obligation (§18.6): CORE shipped ratified at `a6fab18`; this branch lands the queued
adopt list on top, item by item, each with real run output — never simulated. House laws
hold throughout: frozen hello.wav sha INVARIANT (exact statement per act below), audio paths
mailbox-gated default-off, every parameter change rides slstep glide (C5), zero ISR-path
pixel/LED writes, footprint strictly `apps/subtest/**`.

### Item-0 — seq-descent legibility (folded-in backlog polish; DONE)

Vision review had scored the printed `seq-descent` frame 6/10: the SINE rail handle rode a
LINEAR frequency mapping that contradicted the log-looking 20/50/100/200 row it sat under.
Fixes, all UI-rate integer drawing (engine untouched):

* `st_fx_to_pos_milli(fx_x10)` — exact integer inverse of the committed LADDER (bracketing
  scan + rounded Q8 lerp); overflow-audited in-source; mirror-proved monotone/endpoints/
  landmarks in `tests/test_adopt_features.py`. The handle AND the 50/100 Hz landmark ticks
  now sit at true log positions (x102/x153; were x64/x110).
* SEQ walker descent draws its ladder: six rung ticks at the committed LAD_RUNG log seats
  (UPCOMING side burns SUN, visited recedes to a dim amber echo — vision round 2 corrected
  the first cut's bright-visited scheme, which read as stray target markers), plus a filled
  integer-column triangle pointing AT 20 Hz (SEQ only; ARP walks the rungs as a figure ->
  no triangle), plus a "SEQ DESCENDING"/"ARP FIGURE" caption on the context line with the
  walker-arm term `(pub_wk >> 8) << 21` added to the ctx repaint gate.
* Rail redraw tuple gained bit 19 = walker-state so arm/disarm edges repaint without an fx
  change; anim-off equivalence holds by construction (pure function of published state).

Proofs (verbatim-condensed): build guards `ok image 77832 B of 581564; RAM .data+.bss
18704 B of 98304; pool 42240 B of 344064` (vs a6fab18 baseline 77452/18704/42240:
**image +380 B, RAM ±0, pool ±0**); suites subtest **121 OK** / repo **113 OK**; frozen
hello.wav sha256 `0c3bee8e99e87fefcc309f62f15b5372157ba288f526f64ce2da911857c41a0a`
**INVARIANT**; pxaudit react ladder reproduces EXACTLY (3076 → 4132 **+34.3%** → 6180
**+49.6%** → 10188 **+64.9%** → 6948 → 6948); determinism double-runs byte-equal for
z-p1_walkers/spectrum/polarity shas (unchanged from the P1 register: d691d8ff…/142c9ce9…/
6095e15e…); p1_probes walkers 19/19, spectrum 4/4 (+frame pairs), polarity 13/13;
spectral_check 21 pass / 0 fail; gen_tables --check OK. Gallery coherence: numpy best-match
of all 27 committed frames vs fresh APP_VER=dev renders — 15 pixel-identical kept, 12
rail-confined movers regenerated from their semantic sources (seq-descent ← z-p1_walkers
dinghy-8000), post-regen re-diff **27/27 IDENTICAL, 0 movers**; set now 27 files /
321,014 B. Vision self-assessment round 2 of the regenerated frame: all four queried
features present and correct, ladder legibility improved, remaining nits are palette-level
(handle magenta vs rungs amber is the house taxonomy: active-thing=magenta, destination
side=SUN) — accepted, documented here rather than churned.


### A1 — sweep freeze-on-rattle (ADOPTION WAVE; DONE)

Owner-steer item from §18.6: PLAY-key hold semantics that freeze a climbing sweep at the
frequency where the box complained, with the big readout holding that exact frequency.

* Engine: appended state `ST_FRZ 6u` (states compare by ==, publish via pub_state bits —
  append-safe). `EV_PLAY` during `ST_RUN` in `Z_SWEEP` enters the freeze; every other zone
  keeps the ratified release-ramp toggle (P4 untouched). Second press resumes. The freeze is
  click-free BY CONSTRUCTION, not by mediation: under `ST_FRZ` the Bresenham position clock
  (`sw_err`/`sw_pos`) and the pattern clock (`sw_n`/`g_pat`) park, while the phase clock keeps
  advancing at the increment re-derived EVERY SAMPLE from the static position — bit-identical
  inc, uniform phase advance, tone rings ON at the held frequency. Resume unparks the clocks;
  integer state continues from precisely where the freeze caught it (no drift, no re-entry
  transient). Exits: PLAY (resume), HOME (fade — global law outranks the held state), zone
  change (dips through like a run, lands ST_RUN), MIDI retrigger (dip-to-self).
* Publish/UI: a freeze sets pub_state bit0 TOO (sound IS out — chase lane, quiet-check and
  walker-arm guard all key on bit0 and must see a held tone as alive) plus bit4 (16) naming
  the hold. Head word `HOLD` with a solid magenta lamp block (taxonomy: active-thing colour,
  solid-fill cue language; the WORD carries the meaning — colour never sole cue). Ctx caption
  `SWEEP HELD`. Repaint masks widened (head 15→31, ctx tuple +hold term) so freeze/resume
  edges repaint. No LED-path changes: NON-RGB doctrine untouched, zero ISR writes added.
* Frozen-contract audit (BEHAVIOURAL, this act): re-rendered hello / z-p1_walkers /
  z-p1_spectrum / z-p1_polarity through the current engine — ALL FOUR WAV SHAS IDENTICAL to
  their recorded baselines (grep audit first confirmed zero mid-sweep PLAY presses in any
  committed script; the sha comparison is the rigorous proof). Frozen hello.wav sha256
  `0c3bee8e99e87fefcc309f62f15b5372157ba288f526f64ce2da911857c41a0a` **INVARIANT**.

Proofs (verbatim-condensed): `scripts/z-a1_freeze.txt` renders 934,912 frames; probes
`adopt_probes.py --suite a1` **5/5 PASS** — tone rings through the freeze (hold RMS 7155 vs
pre-freeze 7154, ratio 1.00 ≥ 0.60); frequency held exact (ZCR 70.0/69.5/70.0 Hz, spread
0.33 Hz ≤ 1.5 Hz quantisation budget — estimator CALIBRATED against the engine's own inc
arithmetic first, mirror test `test_zcr_estimator_tracks_inc`, budget disclosed as absolute
1.0 Hz because no zero-crossing instrument hits 1% below ~100 Hz); no step at the freeze edge
(max |delta| 101 LSB « 512 JUMP floor); resume continues position (freeze#1 70.0 Hz →
freeze#2 110.6 Hz, ratio 1.58 > 1.15 — a restart bug would land near the decade floor);
HOME fades from the freeze to EXACT zero (max|sample| 0 post-fade). Determinism double-run
byte-equal: sha256 `2e01d13eff44cfb425b781b5ce501a07e5d7348210c3e114bfe2f397de8a44b9` (both
runs). Suites: subtest **142 OK** (+9 A1 tests: source guards, timeline lockstep, estimator
calibration) / repo **113 OK**. Budgets vs a6fab18 baseline: image **78240 B** of 581564
(A5 +248, A1 +160 — engine/UI code only), RAM .data+.bss **18704 ±0**, pool **42240 ±0**.
Matrix diff: PLAY gains a job ONLY in the SWEEP zone while running (freeze/resume); its
STOP-trigger and non-sweep release roles are unchanged — documented in the README controls
table (musician language) and here.


### A2 — asymmetric polarity pulse train (ADOPTION WAVE; DONE)

Owner-steer item from §18.6: an asymmetric 1–2 Hz fast-rise/slow-decay thump train
complementing R1's sine method, on burst-style envelope machinery, proved through
detectors/probes rather than claimed.

* Engine: new main-loop-owned mailbox `flg_pulse` (0 = OFF — the ratified counted burst,
  byte-identical path by construction; 1 = ON — repeating ~1.5 Hz train). Consumption is
  dip-gated EXACTLY like `flg_band`: RUNNING arms/disarms through same-zone `start_dip`
  (the mode latch lands at the ENVELOPE ZERO via `zone_reset`, never mid-thump), STOPPED
  lands silently, releases/dips/HOME fades DEFER (the ST_REL-resurrection rule verbatim).
* The machine (`PP_*` constants, all integers, ISR-safe, no runtime division): period
  29400 samples = FS/1.5 EXACTLY (rate 1.500 Hz, the middle of the owner's 1–2 Hz spec);
  rise step 149/sample (~220 samples ≈ 5 ms, FAST); decay step 2/sample (16384 samples ≈
  372 ms, SLOW; 32768 even => descent lands on EXACT zero, P4 doctrine); rest ≈ 290 ms of
  TRUE digital silence (g_pat parks at 0 => m15() outputs exact zeros). At each period
  boundary the phase snaps to 0-RISING *inside the rest* — i.e. at the envelope zero,
  inaudible by construction (P2) — so EVERY thump begins with its first half-cycle
  POSITIVE: the absolute polarity reference, repeated (R1 companion; README musician
  language). Runs until the owner stops it (the counted-burst auto-stop belongs to the
  traditional mode only); HOME fades out from a running train (global law). Overflow
  audit: g_pat bounded [0,32768] by clamps; bu_n bounded by the period compare; no new
  products in the path.
* UI: BURST page gains the PULSE row (`{"PULSE", MRK_FLAG, 3, MFMT_PULSE, 0}`, value
  "OFF"/"ON 1.5 HZ" — the honest rate label ships on the row); page note becomes "PULSE
  trains till stopped"; the burst glyph was recomposed into the freed band (canvas 88→76,
  blit 96→124 — A5 TONE-glyph respace precedent; bottom 200, clear of the footer ramp at
  206). MRK_FLAG dispatch generalised to four mailboxes (aux 0 pol / 1 band / 2 ceiling /
  3 pulse). Persistence: flags byte bit 6 carries the train; validation widened exactly one
  bit (refuse > 0x7F); v0.3 records read back pulse OFF = legacy behaviour; EPOCH stays 1.
  NON-RGB doctrine untouched; zero ISR writes added.

Proofs (verbatim-condensed): `scripts/z-a2_pulse.txt` renders 899,584 frames; probes
`adopt_probes.py --suite a2` **6/6 PASS** — 7 complete thumps found via exact-silence rest
boundaries (the estimator is calibrated against the engine's integer machine, and the
measurement honestly excludes the region-cut trailing partial thump); median interval
666.7 ms => **1.500 Hz**, spread **0.0 ms**; worst rise **2.8 ms** vs shortest FULL-thump
decay **364.1 ms** (>4× asymmetry, measured on raw |x| — the 5 ms RMS envelope beats
against the 60.5 Hz carrier, disclosed instrument choice); positive-first fraction
**1.00/1.00/1.00** on three onsets (absolute polarity per thump); arming-edge delta
**88 LSB** « 512 JUMP floor (dip-to-self lands the latch at the envelope zero); HOME-from-
train lands EXACT zero. Estimator subtlety discovered while measuring and documented in
source: during the slow decay the product rounds to exact zero for scattered tail samples,
so thump bodies extend to the next ≥20 ms REST boundary, not the first zero sample.
Determinism double-run byte-equal: sha256
`264d4a90e664436708d4eadd1da10e5e75bdf56fa2491088d00f5fc534171062` (both runs; probes
re-passed 6/6 on the second run's WAV). Frozen-contract
audit BEHAVIOURAL: hello / z-p1_walkers / z-p1_spectrum / z-p1_polarity / z-a1_freeze
re-rendered through the current engine — ALL FIVE WAV SHAs IDENTICAL to their recorded
baselines; frozen hello.wav sha256
`0c3bee8e99e87fefcc309f62f15b5372157ba288f526f64ce2da911857c41a0a` **INVARIANT**.
Suites: subtest **152 OK** (+10 A2 tests: constant arithmetic, source guards incl. the
traditional-path-untouched sibling check, page geometry, persistence bit, timeline
lockstep) / repo **113 OK**. Budgets vs a6fab18 baseline (guard line this act): image
**78484 B** of 581564 (A5 +248, A1 +160, A2 +244 — engine/UI code only), RAM .data+.bss
**18720 B** of 98304 (baseline 18704: **+16 B** = the `eng_t.pulse` field plus struct
alignment padding — attributed, disclosed), pool **42240 B** ±0. Matrix diff: BURST KNOB4
keeps CYCLES (traditional mode); the new PULSE row is in-menu KNOB2 territory; PLAY/HOME
roles unchanged (HOME now also fades a running train — same global law, exercised by the
probe). README gains two musician-language passages (voices table BURST row; guided
check-up Polarity bullet — "feel it" thump train, OUT-first cone push, runs till stopped,
HOME fades gently).


### A8 — true pink noise, Voss-McCartney source (ADOPTION WAVE; DONE)

Owner-steer item from §18.6: a −3 dB/oct-class noise option for the R3/R5 calibration
procedures, implementation choice ours, labelled honestly whichever method wins. Choice
recorded per owner law: **Voss-McCartney 16-source random walk REPLACING the uniform white
source inside the ratified chain** (not a biquad re-shaping of white) — same ±32768 domain
(x = vtot>>4, |vtot| ≤ 524288), same one-pole stage, same Q4 crest stage with ONE extra
per-anchor multiply, so EVERY existing overflow proof carries over unchanged.

* Engine: new mailbox `flg_pink` (0 = OFF — the ratified white-ish literal source,
  byte-identical path asserted by test; 1 = ON). Consumption dip-gated exactly like
  `flg_band`/`flg_pulse` (RUN dips through, STOPPED silent, everything else DEFERS);
  `zone_reset` latches it AND reseeds the Voss machine to its canonical all-zero start
  state (`vrng = NOISE_SEED ^ 0x5A8C6A37` — deterministic, distinct from the white rng so
  neither mode can cross-contaminate the other's state). Toggle-correct refresh: only the
  counter bits that CHANGED since the previous sample re-randomise their source (the
  every-set-bit variant collapses toward white — caught by the RMS gate during derivation
  and discarded). Trailing-zero scan = bounded ascending 16-iteration walk: integer-only,
  no builtin, no division, same refresh ORDER as the gen_tables simulation — the engine
  stream is bitwise-identical to the oracle that solved the trims (house precedent:
  BAND_ADJ "the model IS the oracle"). Trim ladder: `nc_eff = (nc*VOSS_TRIM[(k4+4)>>3]
  + 128) >> 8`, T=256 reproduces the ratified formula EXACTLY (parity by construction,
  unit-tested); bounds proven in-source (nc ≤ 251 × T ≤ 527 → int32 with orders to spare;
  |ny| ≤ 65535 × nc_eff ≤ 517 → 33.9M < INT32_MAX). Landings gated into the ratified
  7700..8600 RMS window per anchor (worst deviation 235.9 disclosed at generation time).
* UI: NOISE page gains the COLOUR row (`MRK_FLAG aux 4`; values "WHITE-ISH (ONE-POLE)" /
  "TRUE PINK (VOSS)" — the honest method label ships ON the row); note strip moves down,
  wedge glyph recomposed into the freed band (canvas 64→48 @ y156, A5/A2 respace
  precedent). MRK_FLAG dispatch now five mailboxes. Persistence: flags bit 7 — the byte is
  now **SCHEMA-SATURATED** (every bit meaningful; further flag extensions need an EPOCH
  bump or new fields within the 16-byte alignment; refusal-on-corruption doctrine
  unchanged). v0.3 records read back WHITE-ISH = legacy behaviour. NON-RGB untouched;
  zero ISR writes added.

Proof ladder (verbatim-condensed): `scripts/z-a8_pink.txt` renders 793,600 frames; probes
`adopt_probes.py --suite a8` **6/6 PASS** — RMS parity at the SAME corner/level: pink 2533
vs white-ish 2554 LSB (deviation 0.8% ≤ 15%); tilt MEASURED not claimed: Welch-periodogram
PSD slope 40–250 Hz (below the k4=64 corner where the shared pole is flat) = pink
**−3.96 dB/oct** vs white-ish **−0.64** — the TRUE PINK label earns its place at the
−3 dB/oct CLASS, approximation disclosed on the row, never conformance; flip-edge motion
within content class (max |delta| 1556 LSB vs post-flip white steady max 1581 — ratio
0.98; the absolute 512-LSB JUMP floor is tonal-calibrated and INADMISSIBLE on wideband
noise, disclosed in probe comments); dip-bottom hole PROVEN (sliding 2 ms RMS minimum
inside press..+50 ms falls under 10% of both steady tiers — a stepped swap shows NO hole);
engine survived the running flip (pre/post RMS deviation 3.2% ≤ 20%); HOME lands EXACT
zero. TWO probe-instrument bugs found-and-fixed during this act are recorded honestly in
the z-a8 script comments: (1) draft 1 used delta +1 on an ON flag — the clamp rule makes
it a no-op, and the probe CAUGHT it (both "colours" measured the same tilt); (2) the first
flip gate mis-calibrated the tonal JUMP floor onto noise content (recalibrated relative,
see above). Determinism double-run byte-equal: sha256
`c27dfaf1b31d8d5fd66f79a384bfdcb1bb45d6cd9333fd66697ca219257c74f7` (probes re-passed 6/6
on run 2's WAV). Frozen-contract audit BEHAVIOURAL: hello / z-p1_walkers / z-p1_spectrum /
z-p1_polarity / z-a1_freeze / z-a2_pulse re-rendered through the current engine — ALL SIX
WAV SHAs IDENTICAL to recorded baselines; frozen hello.wav sha256
`0c3bee8e99e87fefcc309f62f15b5372157ba288f526f64ce2da911857c41a0a` **INVARIANT**.
Suites: subtest **163 OK** (+11 A8 tests; three earlier-act source-string pins updated
where later acts legitimately reshaped shared lines — recorded here, not silently) / repo
**113 OK**. Budgets vs a6fab18 baseline (guard line this act): image **78892 B** of 581564
(A5 +248, A1 +160, A2 +244, A8 +408), RAM .data+.bss **18784 B** of 98304 (baseline
18704: **+80 B** = eng_t pink/Voss state (vrng, vsrc[16], vcnt/vprev, vtot, trim_q8,
pink) + struct padding — attributed, disclosed), pool **42240 B** ±0. Matrix diff: NOISE
KNOB4 keeps BANDWIDTH; the new COLOUR row is in-menu KNOB2 territory; PAGE-NOTE geometry
unchanged ("Presets set edges; trim stays" still true). README gains musician-language
colours paragraph (no mechanism names — voice-split grep clean: "(the Voss method)" was
caught and removed pre-commit).


### A6 — room-mode calculator page (ADOPTION WAVE; DONE)

Owner-steer item from §18.6: dial L×W×H via encoders (fixed-point/integers, mirror-tested)
→ axial modes f=c/2L for all three dims, wavelengths λ, quarter-wave cancellation distances,
highlight the closest existing band anchor/key to tap. c = 343 m/s STATED ON-PAGE (note
strip "Sound speed 343 m/s"). Pure offline/UI page: **ZERO audio-path contact** — frozen-contract
neutrality by construction, proven empirically below.

* Engine surface: new row kind `MRK_CELL` (enum APPEND — existing values unchanged), session-only
  dimension cells `st_room_cm[3]` in centimetres (range 200..1000 = 2.00..10.00 m, step 5 cm per
  detent, clamp both ends). NOT persisted — documented choice at the ui_adjust branch: dims are
  session input, the flags byte is schema-saturated (A8), and keeping them out of the record means
  EPOCH stays 1 and no owner setup is ever touched. Integer mode math in committed helpers:
  `st_room_f_x10(cm) = (2*171500 + cm)/(2*cm)` (round-to-half-up of c/(2L); overflow audit
  344000 << INT32_MAX, no division by zero by clamp), `ST_ANCHOR_X10[5] = {200,400,800,1200,2000}`
  (the upper-register keys), `st_room_anchor_if_close_x10()` = nearest key within max(10% of
  anchor, 0.5 Hz), ties toward lower. Glyph columns: dim | metres (TWO decimals — 5 cm steps
  deserve honest precision) | mode Hz | λ (=2L identity, displayed for trust) | quarter-wave
  (=L/2), with a SOLID SUN chip + amber-tinted numbers when a key lands close (non-RGB doctrine:
  single amber fill, word-free chip backed by the on-page note — colour never the only cue).
* UI: PG_ROOM appended at the TAIL of the page enum and PAGES table (append-only law: persisted
  ui_page 0..12 keep their meaning; head chip now reads n/13). Row dispatch generalised: the
  MRK_FLAG chain now carries five mailboxes, MRK_CELL rides its own branch. Matrix diff: KNOB1
  walks three rows, KNOB2 dials the selected dimension (one step per event, magnitude folds),
  KNOB3/4 page — every physical control keeps or gains a job; nothing lost.

Proof ladder (verbatim-condensed): mirror tests re-derive EVERY digit over the FULL legal range
— `A6RoomModes::test_mode_math_mirror` checks the engine formula against closed-form physics
f=343000/(2L) at ALL 801 legal dimensions (worst deviation EXACTLY 0.5 x10Hz where the true
value lands on a half-tick — disclosed boundary case, rounding half-up matches physics within
the bound); `test_lambda_and_qw_identities` proves λ=c/f recovers 2L within 0.5% rel everywhere
and qw=L/2 exactly; `test_anchor_highlight_rule` spot-truths 430 cm→400 Hz window ON, 260 cm OFF,
1000 cm OFF (17.15 Hz is 2.85 Hz from the 20 Hz key > its 2.0 Hz window), 860 cm→ON, plus an
exhaustive rule-consistency sweep; `test_cell_clamp_and_step` proves floor/ceiling refusal and
the 5 cm lattice; source guards pin append-only ordering, session-only choice (cells absent from
the persist record region), ZERO engine-symbol contact in glyph+branch bodies, the MFMT_MTR
formatter truth-table, and the on-page sound-speed statement. Render proofs: z-a6_room.txt
(731,904 frames) drives the full page walk incl. BOTH clamps (twelve single-step-down events pin
HEIGHT at 2.00 m floor, one past-floor event refused) — probe suite `a6` asserts max|sample|
across BOTH channels over the WHOLE session == 0 EXACTLY (boot-silence contract holds verbatim;
the engine never learned this page existed). Determinism double-run byte-equal: sha256
`cdd7732dc09c9bc350a5ed05287f4cabb38649e7ca584c6b3633ff33b3300650`. Frozen-contract audit
BEHAVIOURAL after the app.c change: hello / z-p1_walkers / z-p1_spectrum / z-p1_polarity /
z-a1_freeze / z-a2_pulse / z-a5_ceiling / z-a8_pink re-rendered — ALL EIGHT WAV SHAs IDENTICAL
to recorded baselines; frozen hello.wav sha256
`0c3bee8e99e87fefcc309f62f15b5372157ba288f526f64ce2da911857c41a0a` **INVARIANT**. Suites:
subtest **173 OK** (+10 A6 tests incl. two earlier pins deliberately updated for the new tail:
`test_enum_tail_is_thirteen_pages`, MenuNavigation NPAGES=13/ROWS+wrap assertions) / repo
**113 OK**. Budgets vs a6fab18 baseline: image **79740 B** of 581564 (A6 delta +848 vs post-A8
78892: page table + formatter + glyph + helpers), RAM .data+.bss **18816 B** of 98304 (+32 B =
st_room_cm[3] + anchor table padding — attributed), pool **42240 B** ±0. `gen_tables --check`
OK (A6 needs NO generated constants — pure integer arithmetic stated in-source). Gallery: ROOM
frames rendered from the final binary (dinghy-11200/12400/13600/15400/15800.png) — committed
set regeneration deferred to the wave-end gallery pass (only moved frames regenerate). TWO bugs
caught during the act are recorded honestly: (1) the first-draft zero-pad formatter lines printed
double digits ("4.0005 M") — removed, digits are single-valued; (2) VISION REVIEW of the rendered
frame caught the deeper `fmt_u` overwrite bug (bare fmt_u after scat erases prior writes → rows
rendered "0 M"); fixed with the house append idiom `fmt_u(dst + slen(dst), v)` at all five sites
and pinned permanently by `test_fmt_u_append_idiom_no_overwrite_sites`. Vision self-assessment
(post-fix, dinghy-12400/15400): LENGTH 4.30 M / WIDTH 5.00 M / HEIGHT 2.60 M rows legible;
glyph grid LEN 4.30 M·39.9 HZ(amber)+chip · 8.6M · 2.1M, WID 5.00·34.3·10.0·2.5, HGT 2.60·66.0·
5.2·1.3 — every number matches the mirror-test derivations (39.9≈343/8.6, 34.3=343/10, 66.0≈
343/5.2); floor shot HGT 2.00·85.8(amber)·4.0·1.0 correct; zero overlap/clipping/corruption;
head reads 13/13. Voice-split: README gains musician-language ROOM paragraph ("what does my
room want?", amber-row explanation, honesty line "arithmetic, not magic and not a measurement");
page inventory refreshed eight→thirteen with the guide pages named; no mechanism terms on the
public surface (grep clean pre-commit).


### A7 — subsonic mechanical sweep with hard safety floor (ADOPTION WAVE; DONE)

Owner-steer item from §18.6: 1–15 Hz soft-ramped sine/triangle BELOW the audible floor,
hard-wired to the A5 ceiling + on-page damage warning; cone-centering / surround-leak /
port-chuff guidance; inc = f·2³²/44100 exactness PROVED on small integers. New page
PG_SUB appended at the tail (append-only law; persisted ui_page 0..13 keep meaning; head
chip n/14), rows MODE / WAVE / CAP, note strip "Stop if anything rides or rubs" (the
first safety instruction IS the page note), glyph = three static guidance lines at the
proven 16 px pitch (A6 geometry precedent; STATIC on purpose — safety text must not
animate; width audit ≤30 chars @ FONT_S ≈ 225 px from x=6).

* Engine: two new session-only mailboxes `flg_sub` / `flg_tri` (volatile u32, main-loop
  writer / ISR block-rate reader, house concurrency pattern). CONSUMPTION DOCTRINE
  identical to band/pulse/pink: RUNNING -> start_dip same-zone (swap lands at the
  envelope zero), STOPPED -> silent land via zone_reset, releases/dips/HOME fades DEFER.
  Latches `e->sub`/`e->tri` at zone_reset (the single canonical envelope-zero sync
  point). Frequency pipeline: when `e->sub && zone==Z_SINE`, KNOB1 walks the committed
  SUBLOG[128] rungs (1.0..15.0 Hz, 0.1 Hz units, log-spaced, NON-DECREASING by design —
  merged low rungs disclosed at generation) INSTEAD of the audible LADDER; semitone/fine
  trims and the FX band clamp are deliberately bypassed AT the branch (rungs are
  ABSOLUTE — documented in-source; the clamp exists to keep AUDIBLE voices in 20..200 Hz
  and subsonic lives below that floor BY DESIGN). Waveform: `s = e->tri ? TRIA[ph>>23]
  : sst_sin(ph)` — same phase word, same indexing seat as the sine's coarse term, so
  frequency behaviour is IDENTICAL and only the waveform seat changes; operand bound
  ≤32767 keeps every downstream m15 proof intact. SOFT RAMP: the ST_RUN attack step is
  `e->sub ? ATK_STEP>>2 : ATK_STEP` (~41 ms vs ~10 ms rise; additive law untouched,
  bounds identical). HARD CAP composes AFTER the owner-ceiling block at the A5 chokepoint:
  `if (e->sub && g_lvl_tgt > CEIL_Q15[2]) g_lvl_tgt = CEIL_Q15[2]` — both stages can
  only LOWER, so the stricter of (owner choice, −24 dBFS safety floor) always wins and
  the owner-set ceiling is never overridden upward (composition order pinned by test).
  Cap value reuses invariant-gated CEIL_Q15[2] verbatim: ONE authority for protection
  levels, no new constant to drift. Overflow audit shrinks at this end: max rung 150 ×
  INC_X10_Q7 = 1.87e8 « 2^31 (vs the ratified 2000×constant = 2.49e9 proof).
* SESSION-ONLY persistence doctrine (documented at declaration + tested): the flags byte
  is schema-saturated (A8), and a damage-risk mode must come back OFF after power loss —
  safe-boot philosophy extended to the dangerous surface. Neither mailbox touches the
  persist record region (source-guard asserted).
* Rail honesty: pub_state bit5 publishes the latched sub state; the zone-status rail
  re-seats to its own scale (labels "1"/"15" via st_sub_fx_to_pos_milli, the bounded
  mirror of the engine's rung walk) instead of lying with the audible 20–200 labels.
* Matrix diff: PG_SUB gives KNOB1 (play-layer frequency: SUBLOG walk), KNOB2 (in-menu
  adjust: MODE/WAVE), KNOB3/4 (page nav) their jobs; every other control unchanged.

Proof ladder (verbatim-condensed): OWNER-MANDATED EXACTNESS PROOF first —
`test_inc_exactness_below_20hz_all_rungs`: every one of the 128 committed SUBLOG rungs
round-trips through inc=(f×1246612)>>7 and the display readback (inc×27563+2²⁷)>>28
with WORST-CASE ERROR == 0 (re-proved against the committed table in-suite); SUBLOG/
TRIA table gates re-run here (monotonicity, band edges, merge-count bound; triangle
antisymmetry ±1 LSB, exact ±32767 peaks at the quarter seats, zeros at 0/256 — my first
draft asserted the peak seat wrong and the TABLE caught ME, corrected in-test). Render
proof z-a7_sub.txt (859,904 frames): probes `adopt_probes.py --suite a7` **11/11 PASS** —
boot silence leading zeros exact; sound starts at trigger (5996.6 ms); pre-arm reference
tier RMS 7143 vs GAIN[100]-predicted 7156 (0.2% ≤ 12% — ratified level path untouched);
SAFETY FLOOR BINDS: post-arm RMS 1474 vs CEIL_Q15[2]-predicted 1462 (0.9% ≤ 15%) and 21%
of the reference tier (≤35%); ZCR frequencies ON RUNG and BELOW THE FLOOR: 3.46 Hz (rung
37, quantum ±0.5 disclosed) then 9.17 Hz after the +43-detent glide walk (rung 92; glide
window max |delta| 3 LSB « 64 — C5 portamento proven on real audio); CREST-FACTOR
waveform discriminator: sine seat 1.402 (theory √2=1.414, band 1.25–1.60) vs triangle
seat 1.733 (theory √3=1.732, band 1.55–1.95) at UNCHANGED frequency 9.29 Hz — the flip
changed the waveform seat only, exactly as the shared-phase-word design promises; BOTH
dip witnesses proven (sliding 2 ms RMS minima 28 and 14 LSB < 10% of surrounding tiers —
mode arm AND wave arm landed at the envelope zero); HOME fades to EXACT zero from the
triangle. Determinism double-run byte-equal: sha256
`03e6720fb17b82e3c7653e732c22af1291c871c935919e82fa7bf9863ccb7511`. Frozen-contract
audit BEHAVIOURAL after the app.c change: hello / walkers / spectrum / polarity / a1 /
a2 / a5 / a8 re-rendered — ALL EIGHT WAV SHAs IDENTICAL to recorded baselines; z-a6_room
regression IDENTICAL (cdd7732d…); frozen hello.wav sha256
`0c3bee8e99e87fefcc309f62f15b5372157ba288f526f64ce2da911857c41a0a` **INVARIANT**.
Suites: subtest **185 OK** (+12 A7 tests; four earlier pins deliberately updated where
later acts reshaped shared truth: thirteen→fourteen-page enum assertion, MenuNavigation
NPAGES=14/ROWS incl. the wave's added rows, wrap assertions, dispatch-chain shape pins
for A2/A8) / repo **113 OK**. Budgets vs a6fab18 baseline: image **81856 B** of 581564
(A7 delta **+2116** vs post-A6 79740: mailboxes + frequency/waveform branches + page
rows + glyph + rail mapper + formatters), RAM .data+.bss **18816 B** of 98304 (**+0 B**
vs post-A6 — the eng_t sub/tri latches landed inside existing struct padding; A6's +32
stands as the wave's last RAM growth), pool **42240 B** ±0. `gen_tables --check` OK
(SUBLOG/TRIA already committed in the table layer; A7 consumed them, generated nothing
new). Vision self-assessment (dinghy-10200):
head chips clean (MENU, 14/14, RUN indicator — sound kept running through the menu per
house law), rows MODE=OFF / WAVE=SINE / CAP=-24 dB (FIXED) legible, note strip + all
three guidance lines verbatim, ZERO overlap/clipping/corruption. README gains musician-
language SUB paragraph ("feel the room before you hear it", protections stated, quit
instruction) + page inventory fourteen; voice-split clean. Gallery set regeneration
deferred to the wave-end pass (only moved frames regenerate).


### A4 — CTA-2010-style standardized packet family (ADOPTION WAVE; DONE)

Owner-steer item from §18.6: Hann-windowed ~6.5-cycle tones at standard LF test freqs +
adjustable rest intervals as a BURST-page preset family, click-free by construction. New
page PG_CTA appended at the tail (append-only law; persisted ui_page 0..14 keep meaning;
head chip n/15), rows PRESET / REST / WINDOW ("HANN ~6.5 CYCLES" honesty row), page note
"Study set, not conformance" (R10 doctrine on-page), glyph = static tick ruler (11 members
x=30+i*18 pitch 18, end labels 20/200, selected member SOLID SUN — taxonomy's destination
cue; width-audited caption ≤31 chars). Consumed committed table-layer families verbatim:
HANN[256] (Q15, EXACT zero endpoints — invariant-gated at generation), CTA_NOM[11]
(preferred numbers 200..2000 x10Hz), CTA_DET[11] (each member's landing detent; every
member lands within the generation-asserted 1.5% — re-proved in-suite this act).

* Engine: two new SESSION-ONLY mailboxes `flg_cta` (0 = OFF .. 11 = member) / `flg_rest`
  (ladder idx 0..4), consumed under the identical dip-gated doctrine as band/pulse/pink/
  sub/tri (RUN dips through -> swap lands at envelope zero; STOPPED silent; releases/dips/
  HOME fades DEFER); zone_reset latches e->cta/e->rest_idx at the single canonical sync
  point (belt-and-braces clamp idx > 4). PACKET MACHINE inside Z_BURST with deterministic
  priority arbitration cta > pulse > traditional (branch order pinned by test): each
  packet = 13 half-cycles = 6.5 cycles, length derived ONCE per packet boundary from the
  LIVE increment (pkt_len = (13<<31)/inc; hann word Q16 progress over HANN[256]; both u64
  divisions happen once per ~129-329 ms worst case — bounded, disclosed, same cost class
  as the sweep path's per-block mul+div already in production). Click-free BY
  CONSTRUCTION: HANN[0] == HANN[255] == 0 EXACTLY, so every seam is bit-exact silence;
  rest interiors are g_pat == 0 => m15(_,0)==0 exact => zero renders (what the probes
  measure with strict-zero runs). Phase NEVER resets between packets (continuous
  oscillator, windowed amplitude — strictly gentler than the pulse train's phase snap).
  One-touch selection: choosing member v snaps KNOB1 to CTA_DET[v-1] AND walks the voice
  into BURST (KN[2]=65 -> znew = 65*5/128 = 2), glide-mediated knob writes (BAND_SNAP /
  wk_arm precedent); v==0 leaves the owner's seats untouched (no yank back — band
  doctrine verbatim). Runs until the owner acts (counted auto-stop belongs to the
  traditional mode only — A2 doctrine). Overflow audits: inc clamped 20..200 Hz in this
  zone => pkt_len in [1433, 14332] u32 (huge margin); hann_q <= (256<<16)+step << INT32_MAX.
* Rest ladder: hand-written scalars OUTSIDE the generated block (disclosed placement —
  five literals with an exact derivation do not earn a gen_tables family; scalar-constant
  precedent A6 ST_ROOM_*): ms {0,100,200,400,800} -> samples = ms*44100/1000 = ms*441/10,
  every member divides cleanly ({0,4410,8820,17640,35280}, mirror-proved in-suite).
  idx 0 = back-to-back with silent seams by Hann construction.
* Session-only persistence doctrine: flags byte schema-saturated (A8 note) and these are
  SETUP STATE — boot comes back on the traditional voice/OFF (source-guard asserted:
  neither mailbox touches the persist region).
* Matrix diff: PG_CTA gives KNOB1 (play-layer freq seat after preset snap), KNOB2 (in-menu
  adjust: PRESET walk / REST ladder), KNOB3/KNOB4 (page nav incl. the backward wrap that
  the proof script exercises live) their jobs; BURST page keeps PULSE (priority documented).

Proof ladder (verbatim-condensed): Render z-a4_cta.txt (793,600 frames) folded-rule
compliant (FIVE spaced single detents walk PRESET OFF->5; two spaced detents climb REST
0->1->2 WHILE RUNNING; every toggle tracked) after draft-1's fold violations were caught
LOUDLY by the probes themselves (bulk "enc 3 5" folded to +1 => measured carrier 20.0 Hz =
member 1, rests 103.8 ms = idx 1; plus an untracked menu toggle sent press#2 to the
play-layer level knob — both fixed, both lessons recorded in the script header). Probes
`adopt_probes.py --suite a4` **9/9 PASS** on STRICT-ZERO-RUN instrumentation (m15 identity
=> rests bit-exact; zero threshold arbitrage): boot silence exact; reference tier RMS 7143
vs GAIN[100]-predicted 7156 (0.2%); first HOME fade exact zero; CARRIER LANDS: spectral
peak 50.40 Hz vs table-derived 50.40 Hz (deviation 0.00% — LADDER seat 51); CONTINUOUS
BASELINE widest zero-run 73 samples (1.66 ms) < 250 gate — REST=0 train provably has NO
rests; DIP #1 sliding 2 ms RMS minimum 0 < 10% of tier 4338; RUNG 1 median 4467 samples
(101.3 ms) inside one-sided gate [4410, 4674] — gaps appeared FROM NOTHING exactly one
rung wide; RUNG 2 median 8866 samples (201.0 ms) inside [8820, 9349], widest 8866 < 12000
sanity — width PROGRESSION proves dip #2 without vacuous-hole ambiguity; final HOME fade
exact zero. Determinism double-run byte-equal sha256
`feb9def8b3ce3578ff7cc07a27b4a4ef44df119a8ccffb848576f86df5af0b87`. Frozen-contract audit
BEHAVIOURAL after the app.c change: hello / walkers / spectrum / polarity / a1 / a2 / a5 /
a6 / a7 / a8 re-rendered — ALL TEN WAV SHAs IDENTICAL to recorded baselines; frozen
hello.wav sha256 `0c3bee8e99e87fefcc309f62f15b5372157ba288f526f64ce2da911857c41a0a`
**INVARIANT**. Suites: subtest **194 OK** (+9 A4 tests: timeline lockstep across BOTH
script and probe files incl. fold-rule compliance of the script itself, probe-window
phase discipline, rest-ladder exactness + outside-generated-block placement, HANN/CTA
table gates re-run, priority-arbitration source order, mailbox/latch/dispatch guards,
glyph width audit) / repo **113 OK**; `gen_tables --check` OK after the hand-written
ladder was moved out of the generated block (regeneration delta confirmed line-by-line
via difflib BEFORE relocating — whitespace-only mismatch otherwise). Budgets vs a6fab18
baseline: image **83360 B** of 581564 (A4 delta **+1504** vs post-A7 81856: mailboxes +
packet machine + page rows + glyph + formatters + dispatch extension), RAM .data+.bss
**18848 B** of 98304 (**+32 B** vs post-A7 18816: eng_t cta/rest_idx latches + Hann-word
state landed at struct padding edge — attributed), pool **42240 B** ±0. Package
sha256 `05c41a348484b12b8a23de34e57d913e4e6a0e1c6e2704aac74d2ad50dec91d3` (612,263 B /
597.9 KiB, FM-1_650). Vision self-assessment (dinghy-10700): head chips clean (MENU /
15/15 / STOP pre-trigger — engine correctly stopped), rows PRESET=50 Hz (selected) /
REST=0 MS / WINDOW=HANN ~6.5 CYCLES, note strip + caption verbatim, ZERO overlap/clipping;
tick-ruler pixel census (raw PPM, no PIL): all **11 ticks present at designed positions**
x=30+i*18, tick 5 SOLID SUN (255,145,57) at x=102, others dim RULE-mix — vision model
initially miscounted 9-10; ground-truth census wins (recorded honestly). Frame dinghy-
14400 post-press#1: RUN indicator while menu open (house law visible on-screen), REST row
redrawn "100 MS" live. Gallery regeneration deferred to the wave-end pass (only moved
frames regenerate). README gains musician-language CTA paragraph + page inventory fifteen;
voice-split clean (no mechanism terms on public surfaces).


### A3 — THE phase-alignment instrument (ADOPTION WAVE; DONE; owner law satisfied verbatim)

Owner-steer item from §18.6 ("THE BIG ONE"): identical signal BOTH channels, continuous
relative phase shifter 0–360° in 1° steps via a phase-offset SECOND ACCUMULATOR reading a
shared generator/envelope — explicitly NOT all-pass guessing — plus sample-accurate
integer delay 0–50 ms displayed in ms AND metres AND feet (c = 343 m/s stated on-page),
deepest-null hunt UX, delay-line RAM reported from pool headroom. New page PG_ALIGN
appended at the tail (append-only law; persisted ui_page 0..15 keep meaning; head chip
n/16), rows TOOL/OFFSET/DELAY, note "C = 343 M/S - FLAT BAR CANCELS" (convention + hunt
target ON the page), glyph = conversion strip + live cancellation bar (scale 0/50/100,
magenta fill shrinking as the legs cancel; flat = target). Session cells st_ph_deg/
st_ph_dly mirror into volatile mailboxes flg_ph_arm/flg_ph_deg/flg_ph_dly_ms consumed
dip-gated exactly like band/pulse/pink/sub/tri/cta/rest (RUN -> start_dip; STOPPED+silent
-> latch; releases/HOME fades DEFER). MRK_CELL namespace EXTENDED (aux >= 3 past the room
trio; aux 0..2 untouched): OFFSET steps 1 DEGREE per detent (the owner's published quantum,
one-to-one), DELAY steps 1 ms. Flags byte stays schema-saturated; all three mailboxes are
SESSION-ONLY (power cycle returns the ratified transparent state).

* Engine core (app_audio, per sample): `xr = v` BEFORE any branch => unarmed (default and
  EVERY frozen script) renders out[2i+1] == out[2i] EXACTLY -> frozen WAV contract
  invariant BY CONSTRUCTION. Armed + TONAL zone (Z_SINE/Z_SWEEP/Z_BURST incl. A7 triangle
  and A4 packets -- same oscillator seat): the R leg reads source(ph + PHASE_Q32[deg]).
  DESIGN LOCK: one accumulator read at two seats makes relative drift MATHEMATICALLY
  IMPOSSIBLE (both seats share every inc glide, trim, wrap) -- the strongest form of the
  shared-generator law; a second free-running accumulator could only DRIFT from the first,
  so the read-side seat IS the promise perfected. Scope honesty: Z_NOISE (rng-stateful)
  and Z_IMD (deliberate dual-tone sum) fall back to mono-dual while armed -- offsetting
  those seats would be theatre; disclosed here and implied by the page. Delay: INTEGER
  sample ring, power-of-two 4096 entries = 8192 B static .bss (mask indexing keeps the ISR
  division-free; 4096 > 2205 = the 50 ms ceiling); post-envelope transport delay (a longer
  PATH, not a different programme); warm-up outputs TRUE SILENCE until filled >= dly_n
  (never stale audio from before the latch). Overflow audits inline: pr wraps u32 (= phase
  wrap); nul sums are uint64 accumulators published SATURATED u32 (bound n*65536 disclosed);
  the single percentage division rides the GLYPH at UI rate behind a bounded halving scan
  (den >>= 1 until <= 2^24, never more than 8 iterations) -- the pi32v2 link carries NO
  __udivdi3 (PROVEN: the first A3 build failed on exactly that symbol; house integer law
  honoured; 32-bit div at control/UI rate is the A4 precedent).
* Telemetry honesty: amp_max widens across BOTH legs while armed (unarmed x16 == xl so the
  max is unchanged by construction); pub_ph_null semantics fixed MID-ACT after the raw-sum
  direction was caught inverted by self-review before any render shipped: cancel =
  (den-num)*100/den, triangle-inequality-bound, 100 = exact cancellation (flat bar = the
  hunt target named in the page note), 0 = identical legs (full bar). Unarmed/non-tonal
  leaves den == 0 -> full bar = honest "nothing cancelling".
* Three bugs CAUGHT AND FIXED pre-delivery (disclosed per honest-deviation policy, each
  with its catcher named): (1) glyph ms conversion was written off-by-ten (dmp*10/4410
  would print "5 MS" for a real 50 ms seat) -- caught by writing the suite mirror FIRST
  (test_delay_samples_exact round-trips all 51 members through the readback formula);
  (2) null-bar direction inversion (see above) -- caught by reasoning about the raw-sum
  ratio before rendering; (3) `(int16_t)xr` bare cast WRAPS at the full-scale edge where
  sat16 CLAMPS (32768 -> -32768 vs 32767): the frozen-contract audit caught it on
  z-a4_cta (R leg diverging wherever the envelope chain touches 32768) -- now sat16(xr),
  twin identity by construction. Plus one UI catch from vision review: the "100" scale
  label at x=222 clipped the right edge (~22 px wide at FONT_S) -> moved to x=212
  (ends ~234, inside the 236 px audit limit), verified re-rendered.
* PROOF SCRIPT incident (house-style loud failure, third time): z-a4_cta.txt's backward
  wrap hop "page 0 -> 14 (CTA)" silently became "page 0 -> 15 (ALIGN)" when PG_ALIGN was
  appended -- the append-only law grew the tail under a FROZEN script. The audit's
  z-a4 baseline check flagged it (delta at frame 502569 = 11396 ms, right after the old
  single-hop landed wrong). Fix: TWO spaced single detents (8600: 0->15, 8850: 15->14),
  fold-rule compliant, comment discloses the drift; z-a4 re-rendered BYTE-EQUAL to its
  recorded baseline feb9def8... afterwards. Lesson recorded: every tail-append must sweep
  navigation-dependent scripts (z-a3 does its own single-hop-to-tail deliberately and is
  unaffected).

Proof ladder (verbatim-condensed, final binary sha256 4f8467a436b91f5b8c5e70fa4eeede0d25c072433e1ad9b1fc6541b85c11c461, 612,263 B / 597.9 KiB, FM-1_650):
- Render z-a3_align.txt (1,146,368 frames): fold-rule compliant throughout (TEN spaced
  detents walk DELAY 0->10 ms; FIFTEEN spaced detents walk OFFSET 0->15 deg WHILE RUNNING
  so every press dips-and-lands musical; every btn-3 toggle tracked; KNOB4 backward hop
  exercises the append-order wrap law LIVE 0->15). Probes `adopt_probes.py --suite a3`
  **6/6 PASS** on DUAL-CHANNEL physics (new _read_stereo loader -- no mono collapse):
  boot silence exact on both legs; UNARMED TWIN BIT-IDENTICAL max|L-R| = 0 LSB while a
  tone runs at RMS 7155 (frozen path audible); HOME fade 1 exact zero both legs; ARMED
  BITWISE DELAY max|R[n]-L[n-441]| = 0 LSB over [14400,15700) (same programme, pure
  transport delay -> sample-accuracy proven to the last LSB); CORRELATION AT 15 DEG
  rho_meas -0.9242 vs rho_pred -0.9246, achieved error 0.0003 against gate 0.02
  (estimator upgraded mid-wave and DISCLOSED in-code: ZCR undercounted 7 exact-zero
  samples giving f_hat 59.43 Hz where parabolic-FFT and complex-demodulation estimators
  agree on 60.39..60.40; the phase model is sensitive at ~3.6 deg per Hz through the
  w*D term, so estimator quality IS the measurement; bin quantum 0.286 Hz disclosed);
  final HOME fade exact zero both legs.
- Frozen-contract audit BEHAVIOURAL on the final binary: hello / walkers / spectrum /
  polarity / a1 / a2 / a4 / a5 / a6 / a7 / a8 re-rendered -- ALL ELEVEN WAV SHAs IDENTICAL
  to recorded baselines (z-a4 after the two-hop script fix); frozen hello.wav sha256
  0c3bee8e99e87fefcc309f62f15b5372157ba288f526f64ce2da911857c41a0a **INVARIANT**.
- Determinism double-run of z-a3 byte-equal sha256
  1ee3dd751a87ddddb29d3ce4c19fa3fa017d2cb387023987e29c997fefb8cc1f (recorded as the new
  baseline pair).
- Suites: subtest **203 OK** (+9 A3 tests: exact delay-sample math over all 51 ms members
  incl. readback round-trip; glyph-strip bounds over every latched seat; transparency
  identity guards; NO-u64-division-in-ISR pin with the linker evidence quoted; PHASE_Q32
  gates re-run (361 entries, P[0]=0, strictly ascending, P[180] within 1 LSB of 2^31);
  mailbox/latch/dispatch/session-doctrine guards; cell-namespace + dispatch pins; script
  lockstep across BOTH files incl. fold-rule compliance; probe-window phase discipline) /
  repo **113 OK**; `gen_tables --check` OK (PHASE_Q32 already committed by the table
  layer -- A3 consumes it, adds nothing hand-written to the generated block).
- Budgets vs a6fab18 baseline: image **86176 B** of 581564 (A3 delta **+2816** vs post-A4
  83360: mailboxes + eng_t latches + dual-leg core + glyph + formatter cases + dispatch
  extension), RAM .data+.bss **27088 B** of 98304 (**+8240**: the 8192 B delay ring +
  latches/publishes/cells at the struct edge), pool **42240 B** ±0 (static .bss choice
  disclosed: ag_pool v0.4 ring deliberately NOT adopted this wave per R1 pin deferral).
- Vision self-assessment (critical, expected deltas described): dinghy-12900 (menu OPEN,
  engine stopped): chips SUBTEST/MENU/16/16/STOP correct (16 = new tail count), rows
  TOOL=ARMED/OFFSET=0 deg/DELAY=10 ms with DELAY selected, strip "C = 343 M/S - FLAT BAR
  CANCELS", conversion "10 MS = 3.43 M = 11.3 FT" VERIFIED arithmetically (441 samples =
  10.0 ms; 441*343/44100 = 3.43 m; 3.43*3.28084 = 11.25 -> "11.3" ft within the
  disclosed 0.3% truncation band), bar FULL magenta = honest "no cancellation yet" (tool
  armed but silent: den==0 -> nul=0 -> full span -- semantics documented in-code), scale
  labels 0/50/100 present; ONE defect found and fixed (right-edge clip on "100"). 
  dinghy-19500 (post-walk, menu open WHILE RUNNING): RUN indicator visible (house law made
  visible), OFFSET=15 deg selected, bar fill ~1/8 magenta consistent with deep partial
  cancellation at 15 deg + 441-sample delay (rho -0.92 measured on audio), "100" fully
  visible post-fix, zero overlap/clipping/garbling anywhere. Gallery regeneration deferred
  to the wave-end pass (only moved frames regenerate; ALIGN frames are NEW pages -- they
  join the gallery set there, committed tables updated then).
- Matrix diff: PG_ALIGN gives KNOB1 (cursor), KNOB2 (OFFSET/DELAY adjust), KNOB3/KNOB4
  (page nav incl. the live backward-wrap exercise) their jobs; the R LEG itself gains a
  permanent job on every tonal voice while armed (and the L leg keeps the reference bytes
  untouched). Voice-split: README gains musician-language ALIGN paragraph only ("line your
  sub up by ear and eye", three-way distance display, flatten-the-bar hunt, session-only
  honesty); zero mechanism terms on public surfaces (accumulator/Q32/dip-gate vocabulary
  stays in TECHNICAL/app.c comments); app.json untouched; non-RGB doctrine respected (all
  cues are LCD palette colours + text, no LED writes anywhere in the act).


### Wave-end coherence pass — tour-navigation re-derivation + gallery coherence (ADOPTION WAVE; DONE)

**Incident (found at wave end, fixed before delivery).** The adoption wave appended four
tail pages (A6 ROOM, A7 SUB, A4 CTA, A3 ALIGN — append-only law intact; persisted
ui_page 0..11 keep meaning), growing NPAGES 12 -> 16. `menu_tour.txt`'s multi-hop legs
were derived under modulo-twelve arithmetic: every "leg home" assumed CRAWL(11)+1 wraps
to MAIN(0). Under sixteen pages those legs silently land in the new tail — the navigation
simulation over the committed script proved **9 of 25 shots on wrong pages** (P->ROOM not
MAIN, Q->POLARITY, R->NOISE, S->CALIB, T->CRAWL, V->ROOM, W->SUB, X->CTA, Y->ALIGN) and
six middle-section KNOB2 adjusts firing off the DISPLAY page they assume. The
`TourNavigation` guard could not see it: its `NPAGES = 12` constant was frozen at write
time while its sibling test in the same class pinned the NEW sixteen-page enum tail — the
classic false-green pair. Detected only by the wave-end numpy pixel-diff (guide/backdrop
frames differing far beyond their head-chip denominator), never by the suite.

**Fixes.** (1) Every tour leg re-derived under modulo-sixteen: the DISPLAY->MAIN returns
are now six KNOB4 BACKWARD hops (6-6=0), and the closing wrap walks FORWARD through
ROOM/SUB/CTA/ALIGN (11+5=16=0 mod 16) so the tour itself exercises the new tail; every
hop comment carries its arithmetic; fold law unchanged (one detent = one hop; magnitude
never stacks). (2) `TourNavigation.NPAGES` now PARSES the live PG_* enum out of `app.c`
(`re.search("enum \{ PG_MAIN = 0,(.*?)NPAGES \}")`, token count + 1) — any future
tail-append fails the guard BEFORE any renderer runs. Navigation simulation over the
re-derived script: **0 drifted shots, 0 page violations under NPAGES=16**; suites subtest
**203 OK** / repo **113 OK**.

**Gallery coherence (house numpy-diff method).** All seven script families rendered on the
delivered binary (menu_tour 27 shots, reactivity 8, z-p1_walkers 19, z-p1_spectrum 12,
hello 12, xwave_controls 13, panel_probe 18) and every committed frame matched to its
CANONICAL SEMANTIC SOURCE — not to the numerically nearest render (blind best-match
falsely pairs proof-script frames with splash screens; the source map is ground truth).
Result: **13 frames PIXEL-IDENTICAL and KEPT** — including `seq-descent` <- z-p1_walkers
dinghy-8000 (maxdiff 0: Item-0's log-scale rail survived the whole wave untouched) and
`spectrum-rail` <- z-p1_spectrum dinghy-9200 (maxdiff 0) — and **14 legitimately MOVED,
REGENERATED**: twelve head-band-only (page-counter chip `n/12` -> `n/16`), `menu-tone`
BODY mover (A5's `CEILING ... OFF` row inserted between FINE TRIM and the hint; slider
glyph displaced down accordingly — vision-verified: fill ~79% for -10.2 dB on the -48..0
scale, handle at the fill boundary, zero clipping/overlap), `noise-bands` BODY mover (A8's
honest-method caption `COLOUR  WHITE-ISH (ONE-POLE)` added above the band-edge glyph —
vision-verified coherent, no collisions; the right-aligned `3 kHz` corner readout predates
this pass and is accepted as-is, not a regression). Canonical sources: tour frames <-
menu_tour shots J/N/O/T/V/W/X/Y/P/Q/R/S; `sweep-glyph-live` <- z-p1_spectrum dinghy-13600
(S7 glyph LIVE); `noise-bands` <- z-p1_polarity dinghy-20200 (P10 BAND=WOOFER live).
Regeneration used the house conversion verbatim (PPM -> 480x480 NEAREST -> PNG,
run_host.sh line-for-line). **Post-regen re-diff: 27/27 IDENTICAL, 0 movers.** The set is
now **27 files / 323,917 B** (was 321,014 B; moved-set delta +2,903 B). Vision
self-assessments of the regenerated bodies: `menu-tone` PASS (rows `LEVEL -10.2 dB`
selected / `FINE TRIM +0 CENTS` / `CEILING OFF`; captions "Fine trim acts on SINE and
IMD" and "Boom zone: try a new spot"; footer `K1 ROW K2 SET K3/K4 PAGE`), `noise-bands`
PASS with the accepted nit above. Earlier-in-wave A3 visual proofs (ALIGN page frames
dinghy-12900/19500 incl. the right-edge label clip found-and-fixed) stand as registered
in the A3 entry.

**Frozen-contract restatement (post-pass).** No engine file was touched by this pass
(`src/app.c` unchanged since the A3 commit) — audio bytes provably unaffected; re-render
of `hello.txt` on the delivered binary reproduces sha256
`0c3bee8e99e87fefcc309f62f15b5372157ba288f526f64ce2da911857c41a0a` **INVARIANT**. The
eight-suite adoption battery re-ran green on the delivered binary: a5 6/6, a1 5/5, a2
6/6, a8 6/6, a6 1/1, a7 11/11, a4 9/9, a3 6/6 (probe counts per suite register). pxaudit
react ladder reproduces the register exactly (3076 -> 4132 **+34.3%** -> 6180 **+49.6%**
-> 10188 **+64.9%** -> 6948 -> 6948, monotonic rise then plateau). `gen_tables --check`
OK. Voice-split grep on public surfaces: zero mechanism terms in README (musician
language only); `app.json` untouched through the whole wave.

**A9 status (conditional item — queued, NOT simulated).** Gate condition SATISFIED: A3
landed cleanly (commit 237ae48; probes 6/6 including the bitwise-delay witness
max|R[n]-L[n-441]|=0 LSB; frozen audit 11/11 IDENTICAL; suites green). Implementation
DEFERRED to the next builder window under the owner's scope-pressure clause ("if scope
pressure hits, CORE SHIPS and adopted-item status is reported honestly per item"): a
compliant A9 needs the full integer-coefficient pipeline (gen_tables family designing
LR12/LR24/BW12 across the 40-200 Hz corner range, Q-format mirror-proved), dual-state
filter engine paths with dip-gated corner mailboxes, a dedicated probe suite measuring
actual rendered magnitude/phase response, and fresh budget attribution — none of which
can be rushed to house standard without risking the delivered contracts. Zero impact on
shipped core; the §18.6 design sketch remains the build spec.


## 20. B-WAVE REGISTER (`feat/subtest-bwave`; owner unparked ALL deferred candidates)

Owner ruling 2026-12-24 ("No need to park anything, finish it all during night"): the
B-wave implements B1–B6 plus A9 on top of post-merge main (bc122bf), under every house
law. Items land one commit at a time; each carries its own proof ladder. This register
records design rationale per item; measurements live in the PR body and are reproducible
from the committed scripts.

### 20.1 B1 — MIDI remote control over the real transports (USB-MIDI + TRS jack)

**Design.** One dispatcher in `app_main` drains `midi_get()` at the main-loop rate and
routes both REAL platform surfaces into it: USB-MIDI (class-compliant) and the TRS MIDI
IN jack (31250 baud, polled at 2 kHz by the platform). There is NO BLE MIDI on this
platform (masterplan F3, overseer-verified against fm-1-subcore docs/API.md) and none is
attempted anywhere in this tree. The src return tag (1=USB, 2=TRS) is deliberately
DISCARDED: transport-independent dispatch is the point — the listening position should
not care which wire is hot. Omni-channel by design (status channel nibble masked off):
a single-purpose instrument answers whatever the couch sends; multi-client channel
routing would be a footgun here, not a feature. Documented deviation, stated loudly.

**Ratified CC map** (append-only discipline; unknown numbers are IGNORED, never guessed
— refusal culture so a stranger's controller cannot mutate state by accident):

| Message | Job | Engine path | C5 story |
| --- | --- | --- | --- |
| note-on vel>0 | trigger + fold into 20–200 Hz (pre-existing v0.1 path, UNCHANGED) | `EV_MNOTE` mailbox | increment glide |
| CC 7 | level override 0..127 | `EV_MCC` → `g_lvl_tgt` | master-gain glide (rides it) |
| CC 20/21 | freq step ∓1 detent per message (fold law: magnitude never stacks; clamps refuse silently) | canonical `KN[0]/P[0]` seat + `EV_CLRF` (ladder wins on touch, anchor precedent) + walker yields (`wk_disarm`, encoder-drain precedent) | increment glide carries every transition |
| CC 22 | polarity/invert TOGGLE (never absolute — one momentary switch must A/B reliably) | the ONE canonical `flg_pol` mailbox shared by POLARITY+PHASE pages (no divergence possible) | `pol_g` crossfade through zero, bounded (POL_SLEW arithmetic) |
| CC 23 ≥64 / <64 | mute request / resume request | new appended codes `EV_MMUTE`(70)/`EV_MRESUME`(71) on the same 32-slot ring | "instant" in the MUSICAL sense only: bounded release ramp (~30 ms at REL_STEP) landing on EXACT zero, then attack-ramp re-entry. A zero-delay cut would be a click source (P4 law); the probe measures exact-zero samples inside the mute window |
| CC 24 | page jump = `d2 % NPAGES` (modulo the LIVE enum — the NPAGES-trap law; script hops kept below the append-only horizon so growth cannot strand them) | UI vars + menu opens + `st_roll_snap` (SEL parity) | n/a (UI); sound never stops (house law) |

**Concurrency law.** Every job writes MAIN-LOOP-owned state only (canonical KN/P seats,
setup mailboxes, UI vars) or posts event-ring codes — byte-identical discipline to the
panel handlers. Zero ISR-path pixel/LED writes; audio precedence untouched (the ISR knows
nothing this block exists). Source-guarded in `tests/test_bwave_features.py`: exactly one
`midi_get` call site, inside `app_main`, never inside the ISR-side region; dispatch block
contains no persistence/LED/canvas/engine-struct tokens.

**What the host rig CAN and CANNOT simulate (honest report).** `tests/host.c` queues
arbitrary messages on BOTH surfaces at timed events (`T midi ST D1 D2` src=1, `T trs …`
src=2) — so dispatch logic, transport parity, and the full audio response ARE rig-provable
(committed `scripts/z-b1_midi.txt` exercises every ratified job plus an unknown-CC inert
witness; `scripts/bwave_probes.py --suite b1` measures 23 checks on the real WAV, all
passing, estimator self-tested in-run). What the rig CANNOT simulate: USB enumeration
latency, TRS baud-level/opto-isolation signalling, controller hardware quirks (velocity
curves, aftertouch, SysEx beyond the 3-byte queue slot), MIDI thru/merge chains, real
poll jitter vs the 2 kHz platform poll. Those are DEVICE-LEVEL behaviours and are
deferred to the bench WITH THAT STATEMENT — nothing about them is claimed proven here.
One rig fact worth recording: host.c parses script data bytes with `%u` (decimal only) —
hex literals like `0x07` silently become 0; the committed script uses decimal payloads
and the pinning test enforces it.

**Budget attribution.** Image +192 B (86,176 → 86,368 of 581,564); RAM .data+.bss
unchanged 27,088 of 98,304; pool unchanged 42,240 of 344,064. Frozen hello.wav sha256
INVARIANT across the whole B1 change (re-measured after every render): the dispatcher is
cold during acceptance renders (hello.txt carries no MIDI events — purity-guarded in the
suite). Package identity FM-1_650 (dev) unchanged; version stays 0.3; no tag acts.

### 20.2 B5+B6 — KEYMAP preference dimension (ONE coherent switchable design)

**Design decision (builder's call, ratified here).** B5 (chromatic sub-bass notes)
and B6 (ISO 1/3-octave relayout) are not two features but two VALUES of one
preference dimension, shipped as a single row on DISPLAY (`KEYMAP`, fourth row,
new `MRK_SEAT` row kind appending the kind enum after `MRK_CELL`) writing the
schema-2 `st_keymap` seat: {0 = ANCHORS (DEFAULT, shipped semantics), 1 = ISO,
2 = CHROMATIC}. One row, one persisted field, one drift-guard surface — instead of
two parallel mechanisms that could disagree. The registry extends append-only
(aux 1 actrim / 2 soak_prog / 3 cal_dv serve B4/B2 in their own commits; unlisted
aux REFUSES rather than guesses).

**Frozen-grammar law.** Mode 0 runs the shipped grammar BYTE-IDENTICALLY: the
relayout branch gates on `st_keymap != 0` and the entire white-key nudge + upper-
register anchor block lives verbatim in the else path. Proofs: frozen hello.wav
sha256 `0c3bee8e…41a0a` re-measured INVARIANT after the change; the z-b1 MIDI
proof render re-rendered at `f0694933…c54` INVARIANT (regression gate through the
whole stack); source guards pin the anchor lines and the branch ordering.

**Relayout semantics.** ISO(1)/CHROMATIC(2) claim the FULL 27-key matrix as
ABSOLUTE frequency selectors: rising edge → committed detent table → KN[0]/P[0]
through the SAME glide-mediated channel the anchors use (C5), EV_CLRF posted
(ladder wins on touch), walkers yielded (hand beats machine). Tables are
gen_tables-family artifacts (`keymap_tables()`: idx(k)=k*13//27 monotone
surjection onto the 13 standard centres; chromatic = MIDI 12..38 from the A440
reference), invariant-gated: monotonicity, full centre coverage, disclosed clamp
counts (ISO: 5 keys — 16 Hz centre below floor, 250 Hz above ceiling, landing on
band edges; CHR: 4 keys C0..D#0 clamped to the 20 Hz floor), span endpoints exact.
The ON-PAGE note strip states both clamp truths dynamically (≤26-char strings,
width-audited; TONE advice-line precedent).

**LED language (NON-RGB owner law).** Relayout modes extend the held-key bright
lane to all 27 bits (≤27 writes/pass, chase arbitration untouched) and add an
ACTIVE-BAND indicator on the separate mono glow layer: ISO glows keys sharing the
nearest-centre band of the sounding frequency (bounded scan of KM_ISO_CENT),
chromatic glows the octave group (KM_GRP_LO thresholds). Budget delta reported
honestly: ANCHORS mode writes ZERO key-glows (SEL landmark only — shipped
behaviour byte-identical); relayout adds ≤27 glow writes/pass. Held keys suppress
their own glow (bright wins the cell).

**Host-rig proof (z-b5_keymap.txt + bwave_probes --suite b5, ALL 13 PASS).** Real
render measurements: ISO bit-12 lands 50.40 Hz vs table rung 50.40 Hz (exact);
CHR bit-24 lands 64.97 vs 65.00 Hz; restored-ANCHORS nudge measures 54.60 Hz =
SEMITRIM-derived ((LADDER×SEMITRIM[9])>>15) with the nearest rival snap candidate
16.0% away — grammar identity PROVED by discrimination, not assumed. Every
transition audited against the C5 floor (max sample-delta 87/94/93/66 LSB < 512).
Menu navigation never stops the sound (deepest block −21.9 dBFS). Boot silence
exact to trigger−100 ms; the renderer's half-buffer attack PRE-ROLL (150 samples,
hello-render parity) is pinned as bounded rather than hidden. STOP tail EXACT
zero; host log witnessed `settings 0 saved (20 B)` at 17201 ms — the schema-2
record committing in the silent tail, persistence end-to-end. Double-render
determinism: sha256 `a5074121…90bf5` BYTE-EQUAL ×2.

**Suite infrastructure.** test_menu_math.MenuNavigation upgraded to LIVE parsing
of NPAGES + per-page row counts from source (NPAGES-trap law; the stale NPAGES=15
mirror would have false-greened the moment pages appended). test_bwave_features
gains KeymapPref (assignment law recomputed independently, glow predicates total
over their domains, dispatch-branch channel discipline, seat clamps, geometry +
note widths) and BOTH-FILES timeline pins for the b5 constants. Suites: 244 OK
(subtest) + 113 OK (repo); gen_tables --check OK. Image 87,312 B (+1,136 vs
baseline; tables + dispatch + rows), RAM/pool unchanged, FM-1_650 intact.

### 20.3 B4 — VOLTS page: one-point multimeter calibration + Vrms estimate readout

**Design decision (builder's call, ratified here).** The part-1 seat registry
reserved `st_cal_dv` (aux 3) and `st_actrim` (aux 1) for exactly this commit; B4
consumes them WITHOUT schema growth — no new persisted fields, no new seat
machinery. One new PAGE appended at the enum tail (`PG_VOLTS`, NPAGES 16→17;
persisted ui_page 0..16 keep their meaning), four rows at the 32 px pitch (IMD
precedent: rows fill the page, no glyph):

- **ESTIMATE** — kind `MRK_READ` (appended to the row-kind enum at value 6,
  APPEND-ONLY): a LIVE READOUT with NO `ui_adjust` branch — edits refuse by
  absence, the CALIB-page refusal doctrine verbatim. Unlike `MRK_FIX` its value
  keeps the normal row colour: it is information that moves, not a muted label.
- **LEVEL** — the SAME `MRK_KNOB aux 1` canonical seat the TONE page uses
  (exact commanded dBFS beside the estimate; one level channel, proven by
  measurement in the b4 suite, check `level_walk.lands_on_table`).
- **CAL 50HZ** — `MRK_SEAT aux 3`: one-time multimeter entry, step 1 dV, gate
  mx 600 (60.0 V ceiling, range layer refuses out-of-band records loudly).
- **AC TRIM** — `MRK_SEAT aux 1`: modeled <20 Hz coupling shelf OFF/ON.

**Estimator model (command domain, integer-only, UI rate).**
`est_cdV = cal_dv * 10 * g_eff / GAIN[127]`, where `g_eff` mirrors the engine's
OWN level composition order verbatim: CC7 latch (`pub_mlact && midi_lvl_ovr <=
127`) → A5 ceiling (`flg_ceil & 7`, stricter wins) → A7 subsonic cap
(`CEIL_Q15[2]`). At the calibration point (detent 127, no caps, no MIDI) the
estimate equals `cal_dv * 10` EXACTLY — the entered reading reproduced BY
CONSTRUCTION. Units: centivolts, displayed one-decimal ("12.3 V", max "60.0 V").
`cal_dv == 0` is the UNCAL REFUSAL state: the formatter prints "UNCAL" and
never guesses. Transient envelope ramps are deliberately NOT tracked (disclosed
limitation: a commanded-level estimate, not an oscilloscope).

**Overflow audit (machine-verified, mirrored in-suite over the whole domain):**
cal_dv ≤ 600, g_eff ≤ 32767 ⇒ numerator ≤ 600*10*32767 + 16383 = 196,618,383
< 2^31; quotient ≤ 6000 fits uint32; the u64 product is CAST DOWN before the
divide so the division stays 32-BIT (the A3-proved `__udivdi3` ban forbids 64-bit
DIVISION, not 64-bit MULTIPLY — same saturate-wide/divide-narrow discipline as
the A3 nul-meter). Shelf stage: 6000*256+128 = 1,536,128, trivially bounded.

**ACTRIM shelf application + bucket mapping.** Applied ONLY when engaged AND
`fx < FX_LO` (20.0 Hz — reachable solely through the A7 SUBLOG ladder). Bucket
law ratified against part-1's own disclosure text: `b = (fx_x10 - 1) / 10`, so
bucket 0 covers 0.1..1.0 Hz and the TOP rung 15.0 Hz lands on bucket 14 →
factor 191/256 = −2.4 dB, exactly the invariant-gated `actrim_top_reachable_sane`
entry (a plain `fx/10` floor would land 15.0 Hz on bucket 15 and contradict the
ratified text — caught during implementation, fixed before commit). Buckets
15..19 are monotone reserves, unreachable. The approximation is stated ON-PAGE:
while the trim is engaged the note strip reads "SUB-20HZ TRIM IS A MODEL"
(width-audited, keymap-clamp-disclosure precedent); base note names the
procedure ("EST FROM ONE CAL AT 50HZ").

**Concurrency law.** The estimator runs at UI rate inside the row formatter —
ZERO ISR contact, ZERO sample-path effect (proved structurally in-suite:
exactly one call site, inside `st_row_value`; audio region clean). The CC7 latch
needed publishing: `pub_mlact` is a DEDICATED volatile store (A3 stores-only
precedent) rather than a pub_state bit append — the schema-2 suite pins the
pub_state expression verbatim, and a dedicated store keeps that contract
byte-intact. The VOLTS page joins the existing 100 ms slow-poll cadence WHILE
RUNNING (TONE-page precedent) so the live estimate tracks frequency/CC7 changes
that do not dirty the UI themselves.

**Frozen-contract coherence fixes riding THIS commit (first page append).**
The NPAGES-trap audit re-derived every navigation-dependent surface under the
live enum (17 pages): tail-literal guards refreshed with authorization comments
(test_p1_features.py::test_enum_tail_is_fifteen_pages, test_adopt_features.py
x3); z-a3's single backward-wrap hop became TWO spaced detents (0→16→15, the
z-a4 precedent one grow later); z-a4's TWO-hop CTA walk became THREE
(0→16→15→14, pinned 8600 event preserved, all downstream timestamps untouched);
menu_tour's retired "15+1=16=0 (mod 16)" wrap beat re-derived as a seventeen-
page leg WITH a new VOLTS shot beat (Z @35550) and the close/finale re-timed
(U @36150, end @36600) — SHOT_INTENT follows (the stale 35700 entry DELETED,
not left to pass by absence). README: the stale "sixteen pages" control-table
cell de-numbered; VOLTS guide section added in musician language (both voice-
split ban-lists honored, verified in-suite). All frozen baselines held: hello
render sha256 0c3bee8e… INVARIANT; z-b1 regression render f0694933…c54
BYTE-IDENTICAL; z-b5 determinism a5074121…90bf5 BYTE-IDENTICAL (both re-rendered
post-append and probe-verified).

**Proof ladder (verbatim-condensed).** `scripts/z-b4_volts.txt` (naming law:
sorts AFTER hello.txt; acceptance pick intact): trigger → menu open → ONE
backward wrap hop onto VOLTS (newest-neighbour law) → UNCAL refusal witnessed →
25 spaced single detents enter cal_dv=25 (fold rule) → ESTIMATE flips live →
6-detent LEVEL walk (canonical seat, glide) → AC TRIM toggle (note-strip
disclosure; NOTHING audible changes — gated shelf + UI-only estimator) → close
→ STOP → ≥3.5 s silent tail where the settle+silenGed writer commits
cal_dv=25/actrim=1 (host-log witness: "settings 0 saved (20 B)" @21201 ms,
identical across both renders). Determinism: double-render BYTE-EQUAL, sha256
`f27eae9edae10ac2c5399fca2519ae40203f10430e1ff3978f7054998f44b46d` ×2, render
logs identical. Probes `bwave_probes.py --suite b4` on the real render:
**15/15 PASS** — selftest 97.000 Hz; boot exact zeros (150-sample pre-roll
bounded, hello parity); menu continuity −22.7 dBFS deepest block; frequency
seat 60.40 Hz in ALL FOUR windows vs LADDER[61] (0.5% budget); CAL-entry RMS
drift 0.027 dB (≤0.3); LEVEL-walk glide delta 88 LSB (<512 JUMP floor) and
measured drop 2.28 dB vs GAIN-table prediction 2.27 dB (≤1.0); trim toggle
silent (RMS −15.48→−15.48, freq 60.40→60.40); stop tail EXACT zero over
169,621 samples; tail window 3846 ms ≥ 3500; span witness 24996 ms ≥ END−10.
Suites: **263 OK (subtest: +19 = VrmsEstimateMirror 8 + VoltsPageGuards 8 +
B4VoltsLockstep 3) + 113 OK (repo)**; gen_tables --check OK (no new tables —
the estimator consumes the part-1 generated ACTRIM_Q8/GAIN/CEIL_Q15 verbatim).
Budget attribution vs the 87,312-B baseline: image **87,872 B (+560**: page +
rows + formatters + estimator + publish**)**, RAM .data+.bss **27,104 B —
reported UNCHANGED by the budget tool across both builds** (the dedicated
`pub_mlact` store is a 4-byte .bss addition absorbed within the tool's reported
granularity; stated as-measured, not explained away), pool 42,240 B
unchanged**. Package 612,263 B identity FM-1_650 (sha moved with content, as
any code change does); version stays 0.3; app.json description 263 ≤ 280
preserved; no tag/release acts.

### 20.4 B2 — SOAK: unattended endurance automation (machine + cooldown pauses + [E] runtime notes)

**Design decision (builder's call, ratified here).** B2 consumes the schema-2 seat
`st_soak_prog` (aux 2, reserved in part-1) WITHOUT further schema growth, and appends
ONE page at the enum tail (`PG_SOAK`, NPAGES 17→18; persisted ui_page 0..17 keep their
meaning — every frozen-nav surface re-derived IN THIS SAME COMMIT: z-b4 gained a second
backward hop (its ONE-hop wrap law now lands on SOAK), z-a3 gained hop #1 at 7400 ms,
z-a4 gained hop #4 at 9100 ms with shot B re-timed 9000→9300, menu_tour's retired
"16+1≡0 (mod 17)" wrap beat became a SOAK visit + shot (AA — the alphabet is exhausted,
the millisecond IS the identity) + "17+1≡0 (mod 18)" wrap, SHOT_INTENT's stale 36150
entry DELETED not left to pass by absence). Navigation is AUDIO-NEUTRAL: all four
regression goldens re-rendered BYTE-IDENTICAL in this commit (z-b1 f0694933…, z-b4
f27eae9e…, z-b5 a5074121…) — the re-derivation moved screens, never sound.

**The machine.** Main-loop-only stepper `soak_tick(keys)`, wall-clock gated like the
P1b walkers (two integer comparisons per pass, ZERO blocking work — the 8 s watchdog
feed `platform_poll()` runs EVERY iteration regardless of soak state, structurally
guaranteed by `SoakPageGuards.test_watchdog_structure_no_blocking_in_machine` +
`test_single_call_site_and_unconditional_poll`: banned-token scan of the function body
plus poll-before-machine index ordering). Cadence compiled-ratified, disclosed on-page
while armed ("RUN 20S - REST 10S", width-audited ≤26 chars): RUN 20 000 ms / COOL
10 000 ms; LADDER-family dwell WK_SEQ_MS 800 ms (committed LAD_RUNG rungs, CYCLIC —
unlike the walker's one-shot hold-at-bottom, disclosed difference); NOISE-family dwell
SOAK_BAND_MS 2500 ms (flg_band = step & 3, dip-gated swaps, zone snap KN[2]=90 when
leaving other zones; the owner's corner trim is NEVER snapped — BAND_SNAP-snap is the
row's job). Programs: 0 LADDER / 1 NOISE / 2 MIXED (parity alternation by completed
cycle, `soak_cyc & 1`). Cooldown pauses reuse the B1-ratified machinery VERBATIM:
RUN end posts EV_MMUTE (bounded release ramp landing on EXACT zero — P4), COOL holds
programmed rest, resume posts EV_MRESUME (attack-ramp re-entry) — the rest IS the
feature (driver protection + unattended safety), never a gap in the doctrine.

**Arbitration (hand beats machine, at EVERY owner channel).** Arm-edge latches the
persisted preference (`st_soak_prog % 3`) and yields any walker (one automation master,
arming soak disarms walk); the reverse also holds (ARP/SEQ arming yields soak FIRST).
Disarm triggers: keys held; engine stopped > 400 ms grace during RUN (owner stop);
freq-knob turn (encoder drain, k==0 — walker precedent verbatim); ZONE-knob turn
(k==2 — both families command the zone seat); TONE AT / F1 TONE seat edit (aux 0);
band-row edit WHILE a noise segment is live (the mailbox is a machine channel then; a
ladder-segment edit does not collide — disclosed asymmetry); CTA member selection
(v != 0 forces zone BURST + snaps the freq seat — collision under ANY program);
MIDI CC20/21 remote freq step (the wire is owner intent too — panel-knob precedent
extended); ISO/CHROMATIC key landings via `soak_yield_if_armed()` (routed through the
helper so the B5/B6 relayout-branch channel-discipline guard keeps ZERO raw flg_
tokens AND now PINS the helper's presence — deleting the arbitration FAILS the suite
instead of passing by absence); PLAY press (covers stop-during-COOL, where the engine
is silent BY DESIGN and the grace path cannot see it); HOME (global silence law, no
exceptions). Row OFF toggle disarms visibly (ARM reads OFF — hand beats machine,
visibly).

**ARM-exclusion (part-1 structural law, extended).** Neither `flg_soak_arm` nor ANY
progress counter (phase/step/cycle/deadlines/run-stamp/arm-shadow) rides `st_persist_t`
or pack()/recall(): power loss comes back OFF — an unattended loud automation must be
asked for, every time (A7 danger-mode doctrine extended). The PROGRAM PREFERENCE does
persist (setup choice, not progress). Proved structurally by
`SoakPageGuards.test_arm_exclusion_scan_extension` (struct-body + pack-body forbidden-
token scans beside the positive `r->soak_prog` pin).

**Countdown UI.** LEFT row (`MRK_READ` — refuses edits by absence, CALIB doctrine):
"IDLE" disarmed; else integer-tenths phase deadline minus now (`(ms/1000)*10 +
(ms/100)%10` through `fmt_fx10`, clamped at zero — a late render never shows negative
time), "R"-marked during COOL (the programmed rest counting down IS visible). CYCLES
row: completed RUN→COOL→RUN cycles, session-only. The 100 ms poll gate covers the
armed countdown (deadlines do not dirty the UI themselves). Persistence interplay:
KN[0] churn during a session keeps resetting the settle window — the writer coalesces
to silence gaps (render-time log witness: one commit inside the first COOL — a 10 s
rest IS a legitimate silence gap the ratified writer may use — and one after STOP).

**Proof ladder (real renders, calibrated-estimator methodology).** Script
`scripts/z-b2_soak.txt` (pinned lockstep BOTH-files by `B2SoakLockstep`): trigger →
menu open → ONE backward wrap hop onto SOAK (newest-neighbour law) → arm detent →
full cycle witnessed → menu close mid-cycle-2 → owner takeover detent → STOP → ≥4.5 s
silent tail. Suite `--suite b2` (probes_b2, 21 checks, ALL PASS on render sha
446a9d19…): estimator selftests at the two hardest frequencies (20.0/120.4 Hz, ≤0.2%);
boot silence EXACT zeros; baseline rung61 60.40 Hz; arm edge glide-bounded (174 LSB
< 512 — C5); arm edge LOCATED empirically by departure scan (latency-independent
anchor); **24/24 RUN1 targeted settled-tail rung landings within the ratified 1.5%
budget**, one CONSECUTIVE six-edge circuit fully passed, all six rungs observed
(120.4/79.3/60.4/39.8/29.8/20.0 Hz); **cooldown pause located EMPIRICALLY: longest
exact-zero run 9967 ms at [28828, 38795] ms** (≥8500 required; onset/end inside bounded
margins of the compiled deadlines 28800/38800; both ramps bounded 174 LSB — the pause
arrives and leaves on ramps, never a cut either way); cycle-2 re-entry at rung 99
(120.40 Hz) then motion to rung 76 (79.34 Hz) BEHIND THE CLOSED MENU (house law);
menu-close continuity −23.8 dBFS deepest block; **takeover differential**: post-detent
frequencies agree within 0.000% across ≥3 MISSED 800 ms edges AND park at 30.30 Hz —
1.68% off the nearest rung centre against a 1.2% guard whose floor is the committed
ladder's GLOBAL minimum off-centre distance (1.656%, detent 60 vs rung 61, computed
off gen_tables): a live machine sits EXACTLY on a centre, the hand cannot — the offset
IS the fingerprint; STOP ramp bounded (45 LSB), trailing exact silence 4968 ms.
Determinism: double-render byte-equality (446a9d19… ×2). NOISE/MIXED families are NOT
rendered (disclosed): schedule proved exhaustively by the pure-python mirror
(`SoakMachineMirror`: exact deadlines, cyclic rung walk, band sweep, MIXED parity,
takeover priority, grace window, countdown-formatter arithmetic pinned against the C
source literal) + the channel-guard source pins; they ride the SAME canonical channels
measured here.

**Battery/runtime planning notes [E]** (estimated, host rig cannot measure device
current draw — stated as such, cost-census convention): the FM-1 class carries a
~2000 mAh-pack; at the default gentle level and moderate duty the soak cadence (67%
acoustic duty incl. rests) is unattended-safe for hours-scale sessions [E]. The honest
figure depends on commanded level and the speaker's draw; README states it as an
estimate with the meter-wins rule, never as a measurement. Device confirmation owed
(V-series bench), exactly like the VOLTS calibration entry.

**Budget attribution** vs the 87,312-B part-1 baseline: image **89,536 B (+2,224**:
machine + page + rows + formatters + arbitration hooks + statics**)**, RAM .data+.bss
**27,136 B** (+32 vs the B4-era 27,104 as reported by the budget tool — soak statics
absorbed within reported granularity; stated as-measured), pool **42,240 B unchanged**.
Package 612,263 B identity FM-1_650 (sha 6234a095… moved with content, as any code
change does); version stays 0.3; app.json description 263 ≤ 280 preserved verbatim;
features list preserved; no tag/release acts. Frozen hello.wav contract re-verified
INVARIANT on the FINAL tree: sha256
0c3bee8e99e87fefcc309f62f15b5372157ba288f526f64ce2da911857c41a0a (1,993,216 frames).

### 20.5 B3 — REW: R-leg measurement chirp, bitwise-identity witness, differential-control proof

**Design decision (builder's call, ratified here).** B3 appends ONE page at the enum
tail (`PG_REW`, NPAGES 18→19; persisted ui_page 0..18 keep their meaning — every
frozen-nav surface re-derived IN THIS SAME COMMIT: z-b2's wrap law gained hop #2 at
7650 ms (its ONE-hop beat now lands REW first), z-b4 went TWO hops (7400/7650) with
shot B re-timed 7900→8150 (shots are counted, not keyed by stamp), z-a3 FOUR spaced
hops (7300/7500/7700/7900), z-a4 FIVE (8300/8500/8700/8900/9100, shot B kept at 9300
= fifth hop 200 ms clear), menu_tour's wrap section became the nineteen-page edition
("18 + 1 = 19 = 0 (mod 19)", landings mod the LIVE enum). Navigation is audio-neutral:
proven, not assumed — the four regression goldens re-rendered BYTE-IDENTICAL after the
re-derivations (z-b1 f0694933…c54 / z-b2 446a9d19…99f6 / z-b4 f27eae9e…46d / z-b5
a5074121…bf5, each sha-compared against its registered golden).

**Schedule (committed offline; gen_tables family, single computation two views).**
`chirp_schedule(200 segments, 882-sample dwell)` walks a geometric decade 20.0→200.0 Hz:
per-segment Q32 phase increments `inc = (fx_c * INC_X10_Q7) >> 7` at log-space midpoint
centres (equalises relative stair error at both segment edges). Gates (all asserted in
gen_tables, `--check` enforced): 200×882 = 176,400 samples = 4.0000 s × FS EXACTLY;
fx AND inc strictly monotone; band bracketed by FMIN/FMAX; stair error bounded 0.577%
(ratified < 0.6%); u32-safe increments (max-phase audit). The engine walks `CHIRP_INC`;
the probe oracle reads `CHIRP_FX` (same centres, x10 Hz) — never two schedules to drift
apart. Emission marks `CHIRP_FX __attribute__((unused))` (oracle view only; disclosed).

**Sample path (R leg ONLY; L leg structurally untouched).** At full engagement
(xf == REW_XFADE = 1024) the convex blend `xr = v + ((cv − v) * xf >> 10)` is
ENDPOINT-EXACT: weight 1024/1024 ⇒ xr == cv bitwise; overflow audited
(|cv − v| ≤ 65,536 × xf ≤ 1,024 ⇒ product ≤ 2^26, int-safe). Release fade keeps the
source singing at the frozen segment's increment (decaying tone, not decaying offset);
idle-STOP silent-drain converges a stranded xf so the frozen contract (out[2i+1] ==
out[2i]) holds BY CONSTRUCTION for every non-chirp render, at zero cost when xf == 0.

**DISCLOSED DEVIATION (arm latch NOT dip-gated).** Every other mailbox rides the shared
start_dip envelope excursion because a parameter change is audible on BOTH legs. The
chirp's edges are owned ENTIRELY by the R-leg crossfade, which never touches the shared
envelopes — dipping would shake the L leg at the arm edge and DESTROY the mission's
bitwise-identity witness. The latch is therefore instant (fresh schedule from sample 0,
deterministic; works from ANY state including STOPPED). This is a deliberate, documented
exception to the consume doctrine, not an oversight.

**Arbitration (ONE source at a time; six closures mirrored).** Arming the chirp yields
walkers AND soak (`wk_disarm(); soak_disarm();` at the aux-11 write branch — a timing
reference deconvolves against the SILENCE of every other source); arming either machine
yields the chirp (`rew_release()` at wk_arm and the soak-arm site); BTN_HOME releases
all three (global-stop census: rew_release call sites = 3, guard-pinned). Mailbox namespace
appended aux 11 = flg_rew_arm (LAST fallback in the read chain; unlisted aux beyond 11
REFUSES — stranger-controller law). ARM state and progress counters are SESSION-ONLY:
power loss returns the tool OFF (ARM-exclusion doctrine extended; structural scan-test
family covers the new statics). Publish stores `pub_rew_st` (OFF/RUNNING/DONE — sounding
truth: an armed tool parked in pure idle reads OFF, never a lying RUNNING) and
`pub_rew_prog` (seg×100/NSEG; DONE pinned to 100, never 99 beside a finished schedule).

**THE MISSION WITNESS (proven bitwise, never assumed).** `scripts/z-b3rw_ctrl.txt` is
`z-b3_rew.txt` with EXACTLY THREE events removed (the ARM detents at 8400/13100/13600 —
structural diff pinned by tests::B3RewLockstep reading BOTH files). Rendered unarmed,
its decoded LEFT channel compares against the armed render's via
`np.array_equal(L_armed, L_ctrl)` over the full 1,027,328-sample span: **True**. The
witness is non-vacuous by paired checks: R channels bitwise-EQUAL before the arm edge
(nothing fired early), R channels bitwise-DIFFER inside the first sweep (the stimulus
really fired), control spread max|L−R| == 0.0 EXACTLY over its whole span (the identical
audio stream never splits without an arm). Determinism chains: armed ×2 =
96c43ec29c688d4385e7c4283886f1c4d7808218f6e8dc0ee45655a82e72b2e2; control ×2 =
b68f6718260fc280d3e78814f579cdfce0a08e178af34ed6fcad48d7831029b5. Note the forensic
detail: the CONTROL render was byte-stable across the armed script's one revision (the
clamp-increment disarm fix below changed no control event), while the armed render moved
exactly once — the differential is surgical.

**PROBE-CAUGHT FINDING (fixed in the same ladder, culture intact).** The first probe run
failed re-arm: FLAG rows CLAMP-INCREMENT (`v = cur + delta`, mx = 1), so the scripted
"+1" disarm was a silent NO-OP at cur == mx — the way back down is a NEGATIVE detent
(`enc 3 -1`). Script fixed, lockstep pins the DIRECTION permanently (arm UP / disarm
DOWN / re-arm UP), finding recorded here so the next child doesn't rediscover it.

**Two-pillar spectral proof (honest methodology; limits stated ON THE PROBE).** A
single 882-sample segment holds LESS THAN ONE CYCLE below ~105 Hz (20.6 Hz × 19 ms =
0.41 cycles) — no windowed-DFT estimator resolves sub-cycle content, and pretending
otherwise would be fabricated precision. PILLAR A: per-segment DFT tracking at the four
HIGH-band centres where ≥ 2 cycles fit (segs 145/160/175/190; windows anchored in SAMPLE
space to the sample-exact arm edge, inset 20 samples from boundaries): tracks CHIRP_FX
within 0.54% worst (budget 0.6% = estimator selftest share < 0.3% measured 0.180% +
window-edge leakage). PILLAR B: EXACT CYCLE INTEGRAL — rising zero-crossings over the
fully-engaged span ARE the phase-walk's cycles (endpoint-exact blend), compared against
OVERLAP-WEIGHTED table expectation Σ cinc[i]×overlap/2³²: measured 307 vs expected 307.3
(0.3 off; tolerance ±4 models the structural ±1-per-edge floor, disclosed). Quarter-
monotonic rise with the same overlap weighting: 27.3 → 48.6 → 85.0 → 149.8 Hz measured
vs 27.3/48.2/85.2/150.4 table — strictly rising, |cycles off| ≤ 2 per quarter. Estimator
selftests run on EVERY invocation (house discipline) at 1 kHz AND the four measured
centre frequencies through identical window shapes. One-shot completion: spread returns
to EXACT 0.0 at 12,425.6 ms vs nominal 12,399.8 (gate ±300 ms for the ~23 ms release
fade); re-arm replays the SAME committed schedule (seg-160 freq delta 0.00% between
sweeps); STOP lands on EXACT zeros on BOTH channels (P4); boot silence exact. Suite b3:
15/15 PASS on the real renders. Latency gates carry the block-quantisation law honestly:
mailbox consumption sits at audio-block boundaries which can PRECEDE the event stamp
(measured −0.2 ms and −4.7 ms; gate −16..+400 ms).

**Screens (vision-self-assessed, critically).** Seven named shots A..G per render.
Arm-vs-control SCREEN PARITY proven by sha: splash ×2, A-play-baseline, B-rew-idle,
G-play-postclose BITWISE IDENTICAL armed-vs-control (navigation/menu frames never touch
the sound story); the four mid-sweep frames DIFF exactly where designed. Self-scores:
B-rew-idle 5/5 (ARM OFF / STATE OFF / PROG IDLE / SPAN 20 TO 200 HZ; note "FOR YOUR
ROOM SOFTWARE" — the honest niche framing lives ON the page; page counter 19/19 confirms
LIVE NPAGES parsing; footer legend intact; zero clipping), C-rew-running 5/5 (ARM ARMED /
STATE RUNNING / PROG 10% / note strip switched to "SWEEPING RIGHT CHANNEL" — the on-page
disclosure of WHICH side is working), D-rew-done 5/5 (STATE DONE / PROG 100% pinned),
D-control counterpart 5/5 (OFF/OFF/IDLE — never armed, exactly the differential). All
frames: highlight on ARM row, values right-aligned, no overlaps/clipping/missing elements.
Expected deltas described, not assumed: running→done flips STATE and pins PROG; control
counterparts stay at the factory triple in every mid-sweep frame.

**Budget attribution** vs the 87,312-B part-1 baseline: image **91,120 B (+3,808 total;
+1,584 over the B2-era 89,536 — engine fields + consume latch + blend + publish stores +
page/rows/formatters + mailbox tail + hooks)**, RAM .data+.bss **27,152 B** (+16 vs the
B2-era 27,136 — the eng_t B3 fields; stated as-measured), pool **42,240 B unchanged**.
Package 612,263 B identity FM-1_650 (sha 31a807b2…7b11 moved with content, as any code
change does); version stays 0.3; app.json description 263 ≤ 280 preserved verbatim;
features list preserved; no tag/release acts. Frozen hello.wav contract re-verified
INVARIANT on the FINAL tree (--host-tests): sha256
0c3bee8e99e87fefcc309f62f15b5372157ba288f526f64ce2da911857c41a0a (1,993,216 frames).
Suites: subtest **289 OK** (285 + 4 B3 lockstep/wiring tests) · repo **113 OK** ·
gen_tables `--check` OK · regression probe suites b1/b2/b4/b5 ALL PASS on fresh renders.

### 20.6 A9 — XOV crossover sandbox: engine wiring, page, cascade re-derivation, physics proofs

Stage 1 (commit `89cc1a3`) delivered the offline pipeline and its gates: RBJ designs for
three families (LR12 one critically-damped section Q=0.5; LR24 two cascaded Butterworth
sections; BW12 one Butterworth section, power-complementary comparator whose voltage sum
is deliberately NOT flat — disclosed, never hidden), six corners 40–200 Hz, Q30 int32
quantisation (16-bit is physically impossible here: the LP numerator b0 ≈ 1.6e-5 at the
40 Hz corner would quantise to ZERO — a dead filter), integer DF-I simulation in an
extended <<12 state domain (round-half-up at both steps; the plain-domain recursion has
an exact-zero fixed point at low corners — the bootstrap-deadlock gate caught it), and
exact-integer-period gain windows (P = m·FS/f samples; partial-cycle windows are formally
phase-biased — a MEASUREMENT defect, caught empirically at −8.9 dB off target on LR12/BW12
at 40 Hz while LR24 accidentally read near-correct). Complementarity witnesses at design
time: LR signed-sum deviation 3.8e-11 dB (sign ±1 per theory), BW12 power-sum 1.9e-11.
Stage 1 shipped the tables DORMANT (`__attribute__((unused))`): image unchanged at
91,120 B, package sha unchanged — cost deferred, attributed at consumption.

Stage 2 (this commit) wakes the bank and wires it:

- **Sample path**: when armed, each leg walks its committed chain per sample
  (`xov_walk(XOV_LP_Q30 + xb, …)` left, `XOV_HP_Q30 + xb, …` right — the ratified
  complementary topology, printed on-page as LP LEFT - HP RIGHT). Unarmed: one
  predictable branch, `v`/`xr` pass through untouched ⇒ the frozen hello.wav contract is
  INVARIANT BY CONSTRUCTION and was re-verified on the final tree. The `(int32_t *)` casts
  at the call sites are layout-proven (the `[2][2][4]` state arrays are contiguous;
  `xov_walk` reads flat section rows) — clang treats the mismatch as an ERROR on the host
  path, so the cast is compile-checked, not hoped.
- **Consume discipline**: arm/family/corner ride ONE dip-gated envelope-zero latch
  (`xov_latch` in `zone_reset` + control-rate request): RUNNING dips through, STOPPED
  lands silently, releases/dips/HOME defer; chain states FLUSH at every latch (the x9
  twin-exact gates prove no residue). Mailboxes `flg_xov_arm/fam/cnr` are SESSION-only
  (aux 12 extends the FLAG namespace; unlisted aux beyond 12 refuses — stranger-controller
  law); cells `st_xov_fam/st_xov_cnr` are session (aux 5/6 extend MRK_CELL; EPOCH stays 2 —
  the schema-2 record is FULL and 3u would need its own conversation: forward guard
  honoured). Power loss comes back OFF, structurally — the ARM-exclusion doctrine extended
  to shapers. Arbitration contrast with REW, documented on-page: XOV shapes whatever is
  playing, owns NO source, yields nothing and is yielded to by nobody.
- **Hardening found en route**: the ROOM cell branch now binds `aux <= 2` explicitly (a
  stray future aux falls through every branch and refuses instead of indexing
  `st_room_cm` out of bounds); the corner formatter obeys the review-r1 unit-casing law
  (`" Hz"` lower-case — DriftGuard caught the violation on first write, fixed in the same
  commit; the guard demonstrably binds).

**Nav cascade re-derived IN THE SAME COMMIT as the enum grow** (hop-grows-with-the-tail
precedent, now four grows deep: ALIGN←VOLTS←SOAK←REW←XOV). NPAGES 19→20; every backward
wrap grid grew: z-b2/z-b3/z-b3ctrl/z-b4 gained hop #0 @7150 (existing audio timestamps
UNTOUCHED); z-a3 gained hop #5 @8100 with shot B retimed 8000→8300 (screen-only); z-a4
re-opened @8000 with a SIX-hop 200 ms grid 8100..9100 (shot @9300 and the preset walk
@9400+ untouched); menu_tour gained the XOV beat @36600 and the TWENTY-page wrap edition
(19+1=20=0 mod 20), U/close/end re-timed. Evidence that navigation stayed AUDIO-NEUTRAL
and the re-derivations were MANDATORY (not cosmetic):

- All six z-b* golden WAVs re-rendered BYTE-IDENTICAL *despite the inserted hops*
  (f0694933… / 446a9d19… / 96c43ec2… / b68f6718… / f27eae9e… / a5074121…) — the hops move
  pixels, never samples.
- menu_tour old-vs-new: overlap prefix IDENTICAL sample-for-sample; the +174 ms length
  delta is exactly the re-timed tail.
- z-a3/z-a4 old-script-under-new-engine diffs localise EXACTLY at the trigger stamps
  (13699.8 ms ARMED / 11395.2 ms REST) and nowhere before: the stale hop counts walk the
  WRONG page under the grown enum (documented failure mode — "a stale hop count walks the
  WRONG page's rows"), which is why the same-commit re-derivation law exists.

**Physics proof (suite x9, `scripts/z-xov.txt`)** — methodology per mission law:
calibrated estimators + the COMMITTED TABLES as prediction source (never a separate
model); the external glitch_detect STEP class is INADMISSIBLE on clean sine content and
was not resurrected. Story: default-seat tone (~60.4 Hz measured) → menu → ONE backward
hop onto XOV(19) → FAMILY LR12→LR24 → CORNER walked 40→60→90→120 Hz (spaced single
detents, fold rule) → ARM (dip-gated engage) → steady window → DISARM via NEGATIVE detent
(the FLAG clamp-increment law) → close → stop. Eight gates, ALL PASS on the real render:
boot silence exact; estimator selftest 60.000 Hz (0 mHz err); UNARMED twin exact
(including across the menu-open + hop — nav neutrality PROVEN on the render); armed
L−R split **+23.85 dB measured vs +23.25 dB predicted from the integer chains** (tol
1.5 dB; LP −0.56 / HP −23.81 — textbook 24 dB/oct × log₂(120/60.4)); deep sub-corner
rejection ≥ +15 dB; DISARMED twin exact (flush honesty); stop-to-exact-zero tail ≥ 1 s
(1599 ms measured). Determinism: double-render byte-equality `7558cd27…` ×2.
Lockstep: `A9XovLockstep` pins every TX9_*/X9_END_MS constant against z-xov.txt reading
BOTH files (fold rule, ARM edge polarity ±1, even toggle bookkeeping, tail budget);
`XovMirrorGuards` binds the hand-written `XOV_NSEG_MIRROR{1,2,1}` to gen_tables and
freezes family order. Wiring guard refreshed (choices tuple grew to six suites —
append-only applied to the test surface too).

**Budget attribution** (corrected decomposition; the stage-2 commit message mislabelled
the delta as "+2,312 vs part-1" — forward-corrected here, no history rewritten): image
**93,424 B** of 581,564 = 87,312 (part-1 verified baseline) + 3,808 (B4+B2+B3 work, as
recorded in §20.5) + **2,304 (A9 wake-up: XOV tables consumed + engine code + page +
formatters + mirrors)**; RAM .data+.bss **27,236 B** of 98,304 (+84 over the B3-era
27,152: eng_t fields + state arrays + mailboxes/cells); pool **42,240 B unchanged**.
Package 612,263 B identity FM-1_650 sha256
d6c4a8a6ca7cbff42ac7b714b3854b8490fdbac87251c9b7ba2fb52af2e60268 (content moved, as any
code change does); version stays 0.3; app.json description 263 ≤ 280 preserved verbatim;
features list preserved; no tag/release acts. Frozen hello.wav contract re-verified
INVARIANT on the FINAL tree (--host-tests): sha256
0c3bee8e99e87fefcc309f62f15b5372157ba288f526f64ce2da911857c41a0a. Suites: subtest
**298 OK** (289 + A9 lockstep/mirror/wiring tests) · repo suite OK · gen_tables `--check`
OK · probe suites b1/b2/b3(+ctl)/b4/b5/x9 ALL PASS on fresh renders · adopt a3/a4 PASS on
re-derived renders (delivery ladder).

**Wave-end coherence pass (rides this append, per the mission law).** Gallery census moved
27 files / 321,014 B -> **31 files / 380,285 B**. Method: numpy max-abs-diff of EVERY
committed frame against its CANONICAL SEMANTIC source (the sec 11/17.4 register + tour shot
labels -- never blind min-distance pairing; fresh renders made through run_host.sh with the
host screen-accumulation trap eliminated by wiping build/host between scripts). Result:
**13 IDENTICAL kept untouched** (hero-main, speakers-attack, burst-pulse, roll-midflight,
settled-breath, seq-descent, spectrum-rail, react-1..6 -- the speaker physics and the P1
proof frames are byte-stable across the whole B-wave), **14 MOVED regenerated** (twelve
head-band-only chip movers `n/16`->`n/20`-class at bbox y10..45, maxdiff 222-255; plus
menu-display and palette-grey BODY movers carrying the part-1 KEYMAP row that the earlier
waves never re-committed -- vision-verified: KEYMAP ANCHORS row present, chip 7/20, zero
clipping/overlap), **4 ADDED** (menu-volts@35550, menu-soak@35900, menu-rew@36250,
menu-xov@36600 -- each commit foreshadowed its beat as a gallery candidate). Post-regen
re-diff convention holds: movers only, identicals never touched. Vision self-assessments
(new visuals, critical method): menu-xov PASS -- chip reads **20/20** under the LIVE enum
(on-screen proof of the appended tail), rows ARM OFF (selected) / FAMILY LR12 / CORNER
"40 Hz" (unit-casing law visible on-page) / LAW "LP LEFT - HP RIGHT", note strip "SHAPE
THE BASS, NOT MEASURE IT", footer key legend intact, no clipping; one accepted nit -- the
LAW value renders dimmer than the editable rows (it is MRK_FIX, non-adjustable: the dimness
is honest state language, not a regression). menu-display PASS as above. pxaudit react
ladder reproduces the register EXACTLY on the committed frames (3076 -> 4132 +34.3% ->
6180 +49.6% -> 10188 +64.9% -> 6948 -> 6948 plateau). Tour legs re-derived mod the NEW
NPAGES from the LIVE enum (the SHOT_INTENT guard parses both files; stale literals deleted,
not left to coincide). Two PRE-EXISTING anomalies recorded, NOT silently fixed (outside
this wave's mover set, owner/docs territory): `apps/subtest/screen.png` diverges from
hero-main by 6360 px identically against HEAD and against the fresh render (predates this
branch); `_provenance.gui_tour_sha256` lags every feature-wave edit of menu_tour.txt (all
three prior B-wave commits left it; refresh belongs to the release/doc wave). Voice-split
grep on public surfaces: ZERO mechanism terms in README (the XOV paragraph written in
musician language -- "shape the bass instead of measuring it"); app.json description still
263 <= 280 verbatim; features list preserved.

## Identity-probe archive

### FM-1_653 (subtest v0.3 release act, 2026-12-23T20:38:26Z)
- Command: `tools/make_catalog.py --check-identities FM-1_653` (live hub catalog fetch)
- Verdict: **FM-1_653: FREE** — rc=0; 0 blocked, 0 soft-flagged
- Catalog stats at probe: 1122 specific claims, 22 generic-placeholder claims (catch-alls
  like `FM-1_\d{3,8}` are non-exclusive — they neither grant nor block a claim), 7 reserved entries.
- If the hub ever enforces catch-alls exclusively, re-run with hub maintainers before reuse.
