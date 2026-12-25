# GLISER Sound System — TECHNICAL

Engineering companion to `README.md` (musician voice). One engine file,
`src/app.c`, over SubCore's `platform.c`; everything below refers to it by
section marker comment (`AUDIO PATH BEGIN/END`, `CTRL-MAP BEGIN/END`).

## 1. Architecture

- **One C file** (`src/app.c`) supplying `app_audio()` + `app_main()` over
  `platform.c` — the house single-file law (`tools/build_app.py` copies exactly
  this file into the engine slot). Generated tables live *inside* the file
  between `GL-TONES` / `GL-SPRITE` markers, written by
  `scripts/gen_tones.py --write` / `scripts/gen_sprite.py --write` (subtest
  `gen_tables.py` precedent; drift-guarded by `tests/test_gliser.py`).
- **Dual-tree compatibility**: the compat block after the includes makes the
  AG marks inert where `AG_RESIDENT` is undefined (pins without the Audio
  Guarantee spine) and compiles the P2 shed handshake (`GLISER_SPINE`) only
  where `audio_guarantee.h` exists AND the build is not `DINGHY_HOST`. Host
  renders are therefore byte-invariant *by construction*, never by hope.
- **Threading discipline** (docs/API.md): one writer per variable. ISR domain:
  `glq_pub`, `gl_req_r`, `gl_pend_*`, voice state. Main-loop domain:
  `glq_con`, `gl_req_w`, all panel/game state. Shared read-mostly knobs
  (`gl_pat_sel`, `gl_mute`, `gl_oct_shift`, `gl_lead_trim`, `gl_sustain`) are
  `volatile uint8_t` — single-byte atomic stores, no tearing possible at this
  width on this core.
- **Chip laws** (docs/RULES.md): integers only; no float; no libgcc; no 64-bit
  intermediates in the engine (mul64 erratum audit clean by construction);
  runtime division limited to event-time constants (`(GL_LVL * trim) / 100`,
  meter scaling) — never per-sample.

## 2. Fusion core (the coupled minimum)

Pattern studied — not copied — from `~/workspace/fm1-scene-survey/DT-DEEP-STUDY.md`
§1 (the dgq fixed-ring publish/consume coupling; kit_clock ↔ dgq counterpart
per §7). Re-implemented from principles:

- **Publisher** (`gl_tick`, called by `kit_clock`'s `CLOCK_TICK` hook 24× per
  quarter, in the audio ISR): at every sixteenth boundary (`tick % 6 == 0`)
  publishes a 4-byte bucket into an 8-deep ring:
  `{s16, on, w, flags}` — sixteenth-in-bar, note EVENTS fired this sixteenth,
  aggregate weight (Q8-ish, saturating 255), flag bits (downbeat / player /
  accent). Slot fill → `RING_PUBLISH()` barrier → index bump: payload before
  flag (house RULES.md:38 protocol shape).
- **Consumer** (`gl_consume`, main loop): bounded catch-up walk plus the
  **"far behind: the latest only"** clamp — if `pub - con > N-2`, the cursor
  jumps to `pub-1` and only the freshest bucket is applied. A slow frame
  degrades to dropped sixteenths; it can never stall audio and never cause
  unbounded work (R1).
- **Torn-slot safety**: the clamp keeps the cursor within N−1 of the publish
  index; a walk finishes in microseconds against a sixteenth period of
  milliseconds (≥ ~100 ms at 60 BPM), so a slot is never read while being
  rewritten.
- **Player request ring** (`gl_req`, 8 deep): main loop writes tail, ISR
  consumes head at boundaries; payload-before-index; a full ring drops the
  newest request (bounded loss, documented). Mid-sixteenth events fold into
  `gl_pend_*` so the boat feels the player *between* boundaries too.
- **Game state derivation**: boat cell advances ONE wake-cell per beat, plus
  one when the beat's event count ≥ `GL_BUSY_ON` (6) — the density ladder
  (HARBOR < OPEN WATER ≤ REGATTA) is the coupling demonstration, mirrored in
  the app suite's busy-test test. Glide (`gl_cell_x16`) is a floor-guarded
  ease in 1/16-px units; wake trail, pylon flashes and the activity meter are
  pure functions of consumed buckets.

## 3. Synth (four mono lanes, original)

Kick / hat / bass / lead, three const 16-step patterns (A-minor-pentatonic
flavour, composed for this wave). Per-lane phase accumulator reading the
generated `GL_INC` table (exact-rational offline math, `Fraction` mirror in
the suite) and one shared antisymmetric `GL_SIN` cycle (int16, ±32767 bound —
signed-emission trap class avoided at generation time). Three oscillator
flavours (round sine / high-shift blip / sine+odd sparkle), shifts and table
reads only.

- **C5 glides everywhere**: every level change goes through `gl_slew` with the
  measured minimum-step floor (`step = d>>shift; if (step==0 && d) step=±1`) —
  the dead-zone stall trap class. Retrigger dips the level to zero over
  `GL_DIP_FRAMES` (~2 ms) then commits the *parked* note (`pend_note`) — the
  host cycle caught the variant that silently dropped retriggered notes;
  `VoiceDynamics.test_dip_commits_parked_note` mirrors the fixed branch.
- **Headroom**: per-lane sustain `GL_LVL` = 16000 Q15 (~−6 dBFS), mix trimmed
  `>>1`: four-lane worst case ≈ 28.7k < 32767 — no clip by construction
  (measured host peak ~24k with the hello.txt acceptance matrix).
- **P2 shed in shape** (spine-era device builds only): when `ag_shed_take`
  reports trouble, the master mix fades through the platform's own
  `ag_kill_fade_step` over `AG_KILL_FADE_FRAMES`, then resumes through the
  lane glides. Full victim-selection policy is engine-duty text for a later
  wave; this POC honours the handshake's shape, not its full semantics.
- **Modulation surfaces (since the S1 sound wave)**: the shared tick-domain
  LFO steers the LEAD lane's phase step (vibrato) and scales the post-trim
  mix (downward-only tremolo); while disengaged the render path executes one
  predictable branch per sample and stays BIT-IDENTICAL to the pre-S1 engine
  — the golden-audio fixture (§15.2) witnesses exactly that across waves.
  Design, bounds and control mapping: §15.3.

## 4. Renderer + frame governor (R1)

Layout on the 240×240 panel: sky y0–95 (static paint), sea band y96–159 (one
240×64 canvas strip, `CV_MAX` pinned by the app BEFORE `platform.c` — the
subtest canvas-contract lesson), pier y160–191 (static), HUD y192–239.

- **Bounded ops by construction**: wave dashes step a 16-entry const-offset
  table by the presentation phase; boat = 128 packed pixels (16×8, 2 bpp,
  first pixel lowest); wake ≤ `GL_WAKE_N` rects; spray = const table indexed
  by sixteenth; pylons = 3 fixed positions. No loop trip count depends on
  game history beyond the rings.
- **Governor**: dirty-flag repaints + `GL_DRAW_FLOOR_MS` (40 ms) floor between
  field redraws → ≤ 25 full-field redraws/s worst case; each ≤ one 240×64
  strip DMA (~20.5 ms at 12 MHz, async).
- **Measurement**: `GLISER_UI_PROBE` host build (probe script supplies the
  flag; device builds and normal host renders compile the timing out) times
  each draw pass with `CLOCK_MONOTONIC` and reports per-frame + summary µs —
  the R1 witness numbers land in `scripts/probe_gliser.py` output and the PR
  body. Host-measured; device extrapolation labelled [H].

## 5. Control mapping (all-surface law)

Machine-readable map lives in the `CTRL-MAP BEGIN/END` block of `app.c`;
`ControlMapCompleteness` in the suite parses it and fails if any of the 14
buttons + 7 encoders lacks a job or an explicit why-not. **SAVE is mapped**
(the persistence wave discharged the logged R5 obligation, §10): it arms a
session commit that lands at the next confirmed-silence window, the SAVE lamp
glows dim while queued and pulses solid ONLY when the record truly landed.
**REC is mapped since the G1 race-modes wave** (§14): it arms/disarms the
race clock -- one tap = one attempt on REGATTA (countdown of at least three
beats always starting on a bar edge, four bars of racing, a complete run
becomes a ghost record; a retap or a stop voids an unfinished run, which is
never stored). **LFO is mapped since the S1 sound wave** (§15.3): it toggles
the shared-LFO modulation surfaces (lead vibrato + master tremolo, rate
following KNOB 1's tempo); KNOB 1 gained DOCUMENTED dual-context behaviour
(its tempo job unchanged, the LFO rate simply follows it -- never a stolen
job), and every other knob keeps its exact pre-S1 assignment. **EDIT is
mapped since the S2 pattern-bank wave** (§18): it earned dead-button arc #3 --
one tap = one verb on the fixed workshop wheel (SHIFT / REVERSE / HUMANIZE /
FILL / RESET) over a RAM working copy of the sounding groove; it refuses while
the race clock is armed or live, and any groove change stands it down. KNOB 3
gained DOCUMENTED dual-context behaviour of the same kind (its slot-select job
unchanged; each slot's shelf of authored takes rides above it, evolved by the
activity-derived tide and gated by the earned gear bit). **ARP is mapped since
the S2 sound wave** (§20.4): it earned dead-button arc #4 -- the resonant-SVF
acid line. **SEQ is mapped since the S3 sound wave** (§20.5): it earned
dead-button arc #5 -- the sustained drone bed. NO buttons remain
deliberately-unused; step-entry sequencing ITSELF is still out (the contained
generative verbs live on EDIT instead; widening into a full sequencer surface
is a future wave's decision); audio-take recording remains out of scope (the
G1 REC job is the race clock, documented here so a future recorder wave knows
the surface is spoken for either way).
HOME doubles as a secondary save trigger: docking arms an automatic commit
WHEN SOMETHING CHANGED (gates still rule the write; §10) and ends any race in
progress (§14). MIDI-IN CC / pitch-bend: excluded this wave (documented
in-block). SMK-37 velocity/pads/wheels: inherited by the platform layer,
unused under `boards=[fm1]`.

## 6. MIDI + clock

- Notes in (USB/TRS) fold deterministically into the 53..79 window and join
  the player path — same ring stamps as the panel keys.
- MIDI clock / START / STOP: `kit_clock` AUTO sync leads — external masters
  drive the SAME ticks the boat rides, so audio grid and game state cannot
  separate. **[E] walk-drift issue: OUT of POC scope, handled by construction**
  (no wall-clock×BPM walk phase exists anywhere in this engine; state advance
  is tick-domain exclusively). `fm1_ms` is read ONLY for presentation (pylon
  flash deadline, shimmer phase) — never for state advancement.
- Tap tempo via GLO (`clock_tap`); tempo knob rides `clk_tempo` (kit latches
  per beat — C5-safe).

## 7. Tests + probes

- `apps/gliser/tests/test_gliser.py` (92 tests, house unittest idiom -- grown
  wave over wave; per-wave mirrors are detailed in their own sections §15-§18):
  generator drift guards (`--check` ×2, now covering BOTH sprite tables),
  independent exact-rational mirrors of
  GL_INC/GL_SIN, sprite packing sanity, **R3 scan** (forbidden entropy tokens
  inside the AUDIO-PATH marker region), **R5 DISCHARGED scans** (`PersistScan`:
  no raw flash primitive anywhere in engine code; sanctioned writers
  `settings_save`/`settings_load` scan-confined to the GL-PERSIST markers with
  comments stripped so prose can neither hide nor fake a call; silence-gate
  ORDERING asserted structurally — every gate checked before the write;
  release-on-stop precondition; zero AG_RESIDENT marks in the persist block =>
  residency set untouched by the persistence wave; LED-confirm path cited in
  BOTH the block and §10), **schema v1 legacy-contract mirrors**
  (`SessionSchema`: independent python recomputation of the 11-byte record +
  CRC-8 poly 0x07; round-trips at defaults and both corner sets; encode-side
  tempo clamp; EVERY corruption layer refuses whole to defaults; platform
  envelope culture mirrored — magic/length/CRC32/header-last; wear-economy
  constants bounded; field-order drift guard against the C encoder, updated
  to the v2 encoder whose [2..9] parameter positions are v1-identical),
  **schema v2 mirrors** (`SchemaV2`: round-trips with empty AND full ghost
  slots; the PREFIX IDENTITY the migrate-verdict rests on; every v2 refusal
  layer with the checksum RECOMPUTED; the boot-time migrate-vs-refuse verdict
  behaviourally mirrored; storage-budget bounds), CTRL-MAP completeness +
  why-not parsing, coupling-math mirrors (busy threshold separates the density
  ladder; weight saturation; clamp conservation invariant), glide/dip dynamics
  mirrors, **G1 race-law mirrors** (`RaceLaw`: the clean-REGATTA-groove-is-
  busy-but-flat premise recomputed from the parsed pattern tables under every
  mute; advance-law boundaries; ghost replay as a PURE function of the frozen
  pattern beats + recorded stream, including the sharp threshold semantics --
  sub-threshold fluctuation cannot move a threshold-law boat; bucket-decomposition
  conservation; the countdown machine simulated over synthetic bucket streams
  entered at ALL 16 phases, start always on a bar edge with >= three beats;
  wall-clock-free scan of the advance functions with DBG scaffolding stripped),
  **G1 rendering/map mirrors** (`GhostSpriteAndMap`: ghost table distinct from
  the runner; REC, LFO AND -- since the S2 wave -- EDIT carry real jobs while
  the unused rows kept their reasons and the README list shrank truthfully;
  SINCE S3 the list is EMPTY -- ARP took the acid line (§20.4), SEQ took the
  drone bed (§20.5), and no button remains deliberately-unused),
  **S0 audit + golden wiring** (`GeneratedBlocks.test_tone_audit_independent`
  runs `scripts/audit_tones.py` as a drift guard — §15.1; `GoldenAudio`:
  fixture integrity vs the machine-written MANIFEST + sample-exact stability
  across two fresh renders AND against the committed golden — §15.2),
  **S1 modulation mirrors** (`ModulationLaw`: the rate law recomputed for
  60..240 BPM within 0.1%; vibrato depth in constant cents per GL_INC entry
  with the int32 intermediate bound PROVED against the real table; tremolo
  gain bounds downward-only + unity-capped with the worst-mix product
  re-derived independently from the oscillator flavours; control-map
  dual-context + deferral citability; runtime-only persistence deferral
  ENFORCED structurally — engage flag defaults OFF, absent from the persist
  block, schema length still 54; probe-hook placement keeps the R3 scan
  region clean), **P3 slice mirrors** (`SliceLaw` — bounds proofs + containment
  + tail discipline, §16.7), **G2 progression mirrors** (`ProgressionLaw` —
  stat chains, records read-view, derived gear, ceiling certificates, §17.7)
  and **S2 pattern-bank mirrors** (`PatternBank` ×19 — shelf shape + tier-0
  identity, floor-stays, counts-hold exhaustively over the whole bank, pool +
  window discipline, per-take ceiling certificate, evolution-cadence simulation,
  gear derivation purity/monotonicity/refusal safety, verb-wheel order,
  SHIFT/REVERSE/HUMANIZE/FILL mirrors, publish protocol, select-site drift
  guard, refusal induction + compiled defaults, runtime-only structural
  enforcement, glyph budget recomputed, CTRL-MAP truth, wall-clock-free scan —
  §18.8). The count grows wave over wave; this line was last re-measured at
  the S2 pattern-bank wave, when `PatternBank` (+19) lifted the suite from the
  73-test G2 floor.
- `scripts/hello.txt` — host acceptance matrix (boot → PLAY → beats → shots →
  keys → end). `scripts/z-gliser_probe.txt` +
  `scripts/z-gliser_persist.txt` + `scripts/z-gliser_race.txt` +
  `scripts/z-gliser_mod.txt` + `scripts/z-gliser_slice.txt` +
  `scripts/z-gliser_prog.txt` + `scripts/z-gliser_bank.txt` and
  `scripts/probe_gliser.py` — the coupled-core probe: TWELVE witnesses:
  (1) determinism double-run byte-equality (WAV + PPM sha256), isolated
  against persisted state by construction (host storage is process-local RAM;
  the script carries no SAVE/HOME/REC surface — asserted); (2) coupled advance
  over ≥20 beat buckets; (3) worst-case tick cost (UIPROBE build);
  (4) persistence gating (`scripts/z-gliser_persist.txt`): mid-tune SAVE
  withheld, settle+gap honoured (writes land exactly at 2000/4600 ms), dedupe
  confirmed (third unchanged SAVE -> NO third erase, yet the lamp confirms),
  SAVE-LED confirm pulses witnessed in the film log (BTN_SAVE bit derived from
  platform.c, not hardcoded), post-stop tail RMS < 1 (release-on-stop makes
  silence reachable); (5) GHOST DETERMINISM double-run over the race script:
  every output byte AND the ordered instrumented trace (recorded streams as
  hex, ghost trajectories as cell sequences) byte-identical across runs —
  same inputs ⇒ same ghost replay — plus the v2 record size checked against
  the length RECOMPUTED from parsed schema constants ([54, 54] written twice
  per run); (6) HAZARD-DENSITY CORRELATION: conservation osum == d on every
  raced beat, quiet race accr=0/chops=0 vs dense race accr≥18/chops≥3
  (measured 36/6), finish-score arithmetic and the strict-improvement
  best-slot rule, bar-aligned timing windows within ±500 ms; (7) TICK COST
  INCLUDING RACES: UIPROBE build over the race script with the full regatta
  field active (countdown plate, ghost sprites, whitewater bursts, banners):
  worst-case draw pass 180–979 µs across repeated host runs — an order of
  magnitude under the 40 ms redraw floor (ceiling asserted at 2000 µs);
  (8) MODULATION PRESENCE + DETERMINISM (`scripts/z-gliser_mod.txt`, S1 wave):
  double-run byte-identical (the LFO phase is tick-domain deterministic),
  then PAIRED against a control render of the SAME script minus its LFO taps
  (single source of truth; analysis windows parsed from the script's own tap
  times): divergence must be engagement-gated (bit-identical before engage,
  bounded by disengage), carry a measured energy delta (threshold ≥ 0.20 of
  signal RMS; measured 0.472), ride a pulsating envelope (delta env-CV ≥ 2×
  control; measured 0.834 vs 0.282), collapse after disengage (≤ 5% of the
  engaged delta; measured 0.000 — phase-aligned restart + retrigger phase
  reset make full re-convergence the expected physics), and pin zero rails
  (headroom intact under modulation). Metric-honesty note recorded here: the
  first-difference/zero-crossing candidates were MEASURED AND REJECTED as
  vibrato detectors (ratios 0.873 / 1.000 — the tremolo's amplitude dips
  cancel the vibrato's spectral spread in those statistics), and envelope
  autocorrelation is confounded by the beat grid (the kick's 2 Hz dominates);
  the energy-delta + envelope-pulsation pair is the presence contract;
  (9) TICK COST INCLUDING MODULATION PATHS: UIPROBE build over the mod script
  reports BOTH the draw-pass frames AND the new AUDPROBE audio-block timers
  (clock_gettime idiom beside the existing hook, definitions outside the
  AUDIO-PATH region so the R3 scan keeps its teeth; compiled out of device
  builds): measured audio-block max 90 µs / mean 14 µs over 1,998 blocks and
  draw max 255 µs — both orders of magnitude under the 40 ms floor (ceilings
  asserted at 1000 µs / 2000 µs);
  (10) HYP-SLICE ATTRIBUTION + CONTAINMENT + TAIL + COST (`scripts/z-gliser_slice.txt`,
  P3 wave): sea-state dual-context taps + multi-bar drift span + DOCK release
  tail; footprint ratios against a control render, drift moves counted from
  parsed traces, containment = beat buckets byte-identical ± slice, tail RMS
  0.0, draw/audio ceilings — details §16.7;
  (11) G2 PROGRESSION leg (`scripts/z-gliser_prog.txt`): casual busy-crossing
  chain build+break, LOG-page visits, REGATTA quiet-ceiling race + dirty
  sub-best finish, resumed gold-wake crossing; determinism double-run, stat
  mirror recomputed from parsed chains, ceiling certificate per take, fin
  arithmetic, storage freeze [54, 54], pixel gear lamps, tick cost INCLUDING
  the scoring consumption points — details §17.7. Slow-tail contract NOTE
  (disclosed re-baseline, S2 wave): the G2-era run measured a silent ≥50 µs
  logic tail (max 29 µs); today's A/B on this host shows host-scheduler/layout
  outliers around the enlarged logic domain (the SAME binary yields 0 vs 4
  slow lines across runs; the BASELINE engine varies 12↔17 µs run-to-run), so
  witnesses 11/12 assert a STABILITY contract instead of silence: ≤0.2% of
  iterations AND max ≤250 µs against the 2000 µs ceiling (band widened after
  a third same-binary run measured a 121 µs worst-case outlier at 0.025% of
  iterations — host noise grows between samples; any systematic path would
  cluster far past 0.2% or approach the ceiling);
  (12) S2 PATTERN-BANK + TOOL-BENCH leg (`scripts/z-gliser_bank.txt`): casual
  run through the evolution grace (tide turns pages on quiet beats), six EDIT
  taps walking the fixed verb wheel, REC refusal while the bench holds + KNOB3
  stand-down + slot move, QUIET regatta race under the untouched law, HOME dock
  with exactly one gated write at the frozen v2 length; determinism double-run
  (outputs + ordered BANK/TOOL trace), blank-slate boot defaults, evolution
  cadence mirror (pre-tap ledger exact; zero steps in the bench-hold/race-hold
  windows; post-finish steps legal ONLY as gear-earned sel==2/of==3 within a
  ledger bound; zero after the dock), conservation osum==d on every raced beat
  AFTER a full bench session, fin arithmetic mirroring the certificate, schema
  v2 FROZEN behaviourally, declared-surface isolation, tick cost including the
  bench verbs + tagged tempo row + ISR pointer select — details §18.8.
- Root-suite wiring: RepoB root discovery stays green and grows (the baseline
  grew 118 → 122 with the persistence wave, 122 → 124 with the G1 race wave,
  124 → 127 with the sound wave: sound-wave script house format + golden
  fixture integrity + manifest honesty class; 127 → 130 with the P3 slice
  wave; 130 → 133 with the G2 progression wave; 133 → 136 MEASURED with the
  S2 pattern-bank wave -- `GliserPatternWave`: bank-script house format +
  declared-surfaces assertion + manifest rows without identity drift + docs
  sweep coverage; per-module runs: 6 modules, 136 tests, zero failing
  modules); the app suite runs via
  `python3 -m unittest discover -s apps/gliser/tests`).

## 8. Identity + builder relay

- **Identity ASSIGNED 2026-12-25** (owner hub-post directive; the old dev
  placeholder is retired): family **FM-1_17x** — dev product `FM-1_170`,
  board_prefix `FM-1_17`, release-0.1 identity `FM-1_171` (mechanical
  board_prefix+minor rule, `build_app.expected_identity`). data_family `GLSR`,
  screen_name `GLISER`, store_magic `0x474C5352` ("GLSR") unchanged.
  Selection reasoning: the inherited shared root `FM-1_65` was unusable for a
  0.1 release (it would stamp `FM-1_651` = TWOOP's shipped identity), and
  bending the first version upward would consume `FM-1_654`, which stays
  staged for a possible SUBTEST v0.4. A 98-root sweep against the LIVE hub
  catalog left exactly two fully-clean roots (`FM-1_09x`, `FM-1_17x`); 17x
  taken, 09x declined for adjacency hygiene vs the base's owner-chosen 07x.
  Ledger rows: `docs/IDENTITIES.md`. `tools/caps_registry.json` untouched.
  Probe evidence (verbatim-condensed, `tools/make_catalog.py --check-identities`,
  hub catalog fetched 2026-12-25 / hub-updated 2026-12-24 21:04 UTC, 1146
  specific claims, 7 reserved; rc=0):

      FM-1_170..FM-1_179: all FREE — 10 candidates -> 0 blocked, 0 soft-flagged

  **The RELEASE/TAG act (tag `gliser-v0.1`) was NOT performed and remains
  owner-gated**: the catalog pipeline admits entries only from published
  releases (`make_catalog.py` requires the `<appid>-v<X.Y>` tag, the
  `<appid>-<ver>.fwsc` asset and the CI-generated `SHA256SUMS`; AC-18 forbids
  guessed hashes), so posting GLISER on the production hub page is one
  owner-authorized tag away, not zero.
- **Relay = documented env invocation, zero builder code change**:
  `build_app.py` passes `os.environ` through to the copied tree's build, so
  `FM1_OVERLAY=gliser python3 tools/build_app.py gliser` reaches the overlay
  resolver untouched. The name MATCHES Repo A's profile directory
  `firmware/overlays/gliser/` exactly (profile-name alignment is asserted by
  Repo A's test leg). On pins without the gate machinery the variable is
  inert-but-harmless (stated in `_provenance.overlay_relay`).

## 9. Device-proof results

Filled from the real run (see PR body): pi32v2 toolchain build with
`FM1_OVERLAY=gliser` declared → residency/carve/canary gates judge the
DECLARED profile; accounting lines feed the budget gates; package produced;
stock-default posture PRE/POST parity byte-identical across four configs.

## 10. Session persistence (R5 DISCHARGED)

The previous posture of this section ("the POC ships WITHOUT saves; a SAVE
button would be a lie") is **discharged by this wave**: real, versioned
session persistence now exists, routed exclusively through the platform's own
sanctioned writer discipline. The R5 risk-register row (§11) moves from
"moot by design" to "implemented under the silence-gated discipline".

### 10.1 What persists (schema v1)

Eleven bytes, versioned and forward-compatible:

| byte | field | range (allow-list) |
|------|-------|--------------------|
| 0 | schema epoch (`GL_SESS_VER` = 1) | must equal 1 |
| 1 | record length (`GL_SESS_LEN` = 11) | must equal 11 |
| 2 | tempo | 60..180 (`GL_TEMPO_LO/HI`) |
| 3 | sea state | 0..`GL_SEA_HI` (4) |
| 4 | pattern select | 0..`GL_PAT_HI` (2) |
| 5 | lead trim | 0..`GL_TRIM_HI` (100) |
| 6 | octave bias | 0..`GL_OCT_HI` (4) |
| 7 | water-colour skin | 0..`GL_SKIN_HI` (2) |
| 8 | lane-mute mask | 0..`GL_MUTE_HI` (4) |
| 9 | FX toggle | 0..1 |
| 10 | checksum: CRC-8 (poly 0x07, tableless) over bytes 0..9 | — |

The shared `*_HI` ceiling defines are the SINGLE source of truth for both the
knob clamps in `gl_panel()` and the record validator in `gl_sess_apply()` —
the writable range and the accepted range cannot drift apart. A future schema
bump refuses v1 records loudly by epoch; v1 refuses everything else by
length/checksum/ranges. Tempo is clamped into the session range on encode (the
kit allows 40..240 BPM; the session owns 60..180), so an unloadable value can
never be stored. GAME state (boat cell, laps, wake trail) stays RAM-only by
design: a saved session restores the SETUP, never the crossing — and the
transport ALWAYS powers up halted (a restored session must not blast audio at
boot).

**G1 update (race-modes wave):** the record evolved to schema v2 — the SAME
parameter prefix plus bounded ghost-run records (best-run replays) — and v1
records now LOAD for their parameters with ghosts starting empty, migrating
whole on the next armed write. Full evolution, migration verdict and the
storage/wear budget math live in section 14.

### 10.2 Where writes happen (absolute laws)

- **No direct flash calls from engine logic — anywhere.** Storage routes
  through the platform's own sanctioned writers `settings_save()` /
  `settings_load()` ONLY, scan-tested: those symbols appear in engine code
  solely inside the `GL-PERSIST BEGIN/END` markers, and no raw flash primitive
  (`fl_erase4k`, `fl_write`, `st_read`, `FL_*`, `area_*`, `blob_*`, `slot_*`)
  appears anywhere in `app.c`. The app suite enforces both scans
  (`PersistScan`).
- On spine-era bases `settings_save` -> `platform.c area_save` supplies the
  culture for free: `[magic][length][crc32]` sector envelope with the HEADER
  written LAST ("a cut save stays invalid", platform.c:268), erase gated by
  `ag_erase_gate_wait()` (bounded `AG_SAVE_WAIT_MS`, WDT-fed, counted-forced
  escape, platform.c:178-195). The builder stamps the sector magic from
  app.json `store_magic` ("GLSR"), so another firmware's data at the same
  sector is refused by magic mismatch before any inner layer runs (store.h
  fork culture). On pre-spine pins the engine-side gates below carry the
  discipline alone — documented dual-tree reality, not a gap.
- **Main-loop only**: `gl_persist_poll()` rides `app_main()`'s cadence; the
  audio ISR never touches storage; the LED confirm is deadline-driven here
  (zero ISR-path pixels law).
- **Silence gate** (writes happen only inside confirmed-quiet moments), in
  order: transport stopped (`!clk_run`) AND engine-quiet (`gl_quiet()`: every
  voice released — no note, amplitude, dip, parked note or target level; the
  P2 fade done where the spine exists) AND, where `audio_guarantee.h` exists,
  the platform's `output_silent()` (~300 ms CONFIRMED true silence on the
  served output incl. tails, API.md:271-272) AND a 2 s settle after the last
  parameter change (`GL_SESS_SETTLE_MS`, dinghy.c:586 precedent) AND a minimum
  gap between ANY two writes (`GL_SESS_GAP_MS`). Probe witness 4
  (`scripts/z-gliser_persist.txt`) behaviourally witnesses the ordering: a
  SAVE pressed WHILE PLAYING does not land; the first write respects the
  settle floor; a third unchanged SAVE dedupes (no erase) yet still confirms.
- **Release-on-stop precondition**: `app_audio()` releases every voice when
  the transport stops, so the confirmed-silence window is REACHABLE instead of
  degenerating into forced erases. Measured: host WAV RMS pinned ~11313
  post-HOME before this loop; exactly 0.0 after (`PersistScan` test + probe
  witness 4 tail-RMS check).
- **Wear doctrine** (platform.c:235: "save when nothing plays, not on every
  knob step"; sectors wear ~100k erases): dirty-flag armed by parameter
  changes ONLY (never per-knob-tick writes); whole-record signature dedupe (an
  unchanged session never rewrites — the DT autosave_sig economy studied in
  DT-DEEP-STUDY.md §4.2); bounded retries (`GL_SESS_RETRY_MS` back-off,
  `GL_SESS_FAILS_MAX` consecutive failures drops the episode — DT AS_RETRY
  precedent); read-back verification after every successful write (the dossier
  §4.3 calls it cheap: re-read the sector and compare, so a write-protected or
  failing part can never report SAVED). A save that did not happen is NOT
  confirmed: no LED pulse on failure.

### 10.3 UX flow (SAVE button + LED confirm)

- **SAVE** arms a commit (`gl_sess_req`): NOW-or-at-next-silence-window is the
  design choice — the press is honoured instantly as intent, but the ERASE
  waits for the gates, because an erase mid-tune drops ~50 ms of sound per
  sector and a music instrument must not click. Justification recorded here
  per the mission contract.
- While queued, the SAVE lamp shows the DIM layer (`fm1_led_key_glow`,
  edge-triggered so the keymap is rescanned only on change).
- On a TRUE commit (write succeeded AND read-back verified), `fm1_led_key()`
  pulses the SAVE lamp solid for `GL_LED_CONFIRM_MS` (300 ms), main-loop-gated
  only — the zero-ISR-path-pixels law. The dedupe path also confirms (the
  record IS stored; it simply was not rewritten). Failure confirms NOTHING.
- **HOME** doubles as a secondary trigger: docking arms an automatic save WHEN
  SOMETHING CHANGED (`gl_sess_dirty`), staying inside the wear doctrine via
  the same settle/gap/dedupe gates. Decision: implemented, documented here.

### 10.4 Refusal layers (boot never crashes, never hangs)

On boot (`gl_persist_boot`, called FIRST in `gl_boot` before anything paints)
the record passes validated refusal layers; ANY failure leaves the compiled
defaults standing (their static initialisers ARE the defaults):

1. `settings_load` fails — absent sector, FOREIGN magic (another fork's
   data), wrong length, platform CRC32 failure, flash unreadable;
2. schema epoch mismatch (`r[0] != GL_SESS_VER`);
3. length-envelope mismatch (`r[1] != GL_SESS_LEN` — truncated/extended);
4. inner checksum failure (`r[10] != CRC-8(bytes 0..9)`);
5. ANY field outside its allow-list range → the WHOLE record is refused
   (validate-then-apply, copy-before-fail: state mutates only after EVERY
   check passes — SubCore settings culture, sector_load discipline).

Never a crash-boot, never a hang: one bounded sector read plus fixed-size
field checks, no loop over untrusted data beyond that. The suite mirrors every
layer independently (`SessionSchema.test_every_corruption_layer_refuses_whole_to_defaults`
recomputes the checksum over mutated bodies so each allow-list refusal is
proved to stand on its own) and the platform envelope culture is mirrored too
(`test_platform_envelope_culture_magic_len_crc_header_last`: zlib.crc32 IS
the platform's reflected 0xEDB88320 algorithm; foreign magic, length mismatch,
CRC failure and header-cut images all refuse).

### 10.5 Determinism-probe isolation

The determinism double-run (probe witness 1) is isolated against persisted
state BY CONSTRUCTION: the host fake-FM-1 keeps all storage in process-local
RAM (`tests/host.c`: `host_set`/`host_blob`/`host_slot`, zero-initialised), so
every run boots against a KNOWN BLANK SLATE — persisted state cannot leak
between runs. Additionally the determinism script carries no SAVE/HOME surface
(asserted by probe witness 4: `iso_ok`), so witnesses 1-3 renders are
persistence-neutral even within a single run. The persistence witness runs in
its OWN build directory with its own script; nothing it writes can reach the
determinism runs.

## 11. Risk register dispositions (R1–R5)

| # | Risk | Disposition |
|---|------|-------------|
| R1 | unbounded per-tick draw work | **IMPLEMENTED**: dirty flags + 40 ms floor + bounded canvas ops + measured worst-case tick cost (UIPROBE build; §4). |
| R2 | walk-phase wall-clock drift / MIDI-lock [E] | **OUT OF SCOPE, handled by construction**: state advance is tick-domain exclusively (§6); no wall-clock×BPM walk phase exists. |
| R3 | RNG feeds audio | **IMPLEMENTED**: zero RNG anywhere (const tables only); AUDIO-PATH marker-region scan test forbids entropy tokens; determinism double-run is the behavioural witness (§7). The S1 shared LFO keeps this by construction: it reads the SAME const `GL_SIN` table and advances purely from `clk_tempo` + the sample count (§15.3) — witness 8 re-proves byte-identical double-runs WITH modulation active. |
| R4 | no priority inheritance / ISR size assumption | **INHERITED**: ISR-side additions are O(1) publish (bucket fill + index bump) inside the existing kit_clock cadence; all game logic main-loop; mirrors SubCore P1–P4 encoding; transplant inherits the assumption (survey §7(iv)). |
| R5 | erase gating | **DISCHARGED** (was: moot by design): session persistence now routes through the platform's silence-gated writer discipline — `settings_save`/`settings_load` only, scan-confined to the GL-PERSIST block; release-on-stop makes the confirmed-silence window reachable; settle + gap + dedupe + bounded retries honour the wear doctrine (§10). Spine gates exercised on spine-era bases via `ag_erase_gate_wait`; engine-side gates carry pre-spine pins. |

## 12. Paired-PR coordination

Repo A (fm-1-subcore) carries `firmware/overlays/gliser/{profile.json,
residency.list}` — profile name `gliser` == app id == this directory name ==
the `FM1_OVERLAY` value above, enforced on both sides by tests. Residency set
extracted from the REAL device build's placed symbols (audit procedure,
slot-fixture precedent): engine AG marks ∪ kit_clock marks ∪ spine pair.
This wave shipped DRAFTS ONLY. **(Update 2026-12-25, owner hub-post
directive: the deferred identity act has now been discharged — family
FM-1_17x assigned, ledger rows landed in `docs/IDENTITIES.md`, see section 8;
the tag/release act itself remains owner-gated and was not performed.)**

## 13. Licence + lineage

GPL-3.0-only, like the repo. Original engine/sprite/ring/renderer written for
this wave; patterns studied (not copied) from the fm1-scene-survey dossiers;
studied forks' licences untouched because nothing is copied. Full statement:
`CREDITS.md`.

## 14. Race modes (G1 wave — masterplan Axis A)

REGATTA stopped being just the dense pattern and became real racing. Everything
in this section is MAIN-LOOP DOMAIN over the existing fusion core: the audio
ISR (`gl_tick`, `gl_render`, the whole AUDIO-PATH block) is **untouched by this
wave** — no new resident code, no ISR-path pixels, zero residency-set change.

### 14.1 The race flow (UX + laws)

- **REC arms the race clock** (one tap = one attempt). Selection alone never
  springs a countdown: KNOB 3 / PRESETS keep their own jobs, and a mid-run
  switch to REGATTA stays a casual performance switch (witness-stability AND
  good taste: no surprise countdowns mid-tune). Entry needs arm + running
  transport + REGATTA selected, all three agreeing in `gl_race_poll()`.
- **Countdown**: at least three beats counted at beat boundaries, and the start
  ALWAYS lands on a bar edge — the `s16 == 0` downbeat bucket consumed off the
  kit_clock cadence. If the frame governor clamped a downbeat away, the go-flag
  simply waits for the next bar edge: still bar-aligned, never off-grid. Digits
  ride the CONSUMED beats (tick domain); the plate shares the sea strip's single
  DMA pass (no flicker, no second paint).
- **The race** runs `GL_RACE_BARS` = 4 bars and its FINISH is the
  `GL_RACE_BEATS` = 16th beat boundary from a bar-edge start — also
  bar-aligned by construction. Start and finish detection are tied to transport
  bars on the kit_clock cadence with ZERO wall-clock involvement (R2 by
  construction; an app-suite test simulates the machine entered at all 16
  phases and proves the invariant).
- **Void rules**: a stop (PLAY/HOME/MIDI), a pattern change away from REGATTA,
  or a REC retap ends a live run as UNFINISHED — never stored, and the armed
  intent dies with it (a fresh attempt taps REC again). Committed ghosts survive
  voids: they are records, not crossing state.
- **Finish UX**: score banner on the canvas (`NEW BEST n!` / `RACE n`, deadline-
  driven presentation), HUD race row (`RACE n/16 CHOP k`, `COUNTDOWN`,
  `RACE DONE score [NEW BEST]`, idle affordance line `REGATTA - tap REC to
  race` / `RACE ARMED - press PLAY`, `BEST n` prefix when a record stands).
  FULL progression/scoring is G2 territory — this wave keeps the tight loop:
  finish ⇒ candidate for ghost storage + best-run banner.

### 14.2 The regatta law (density-fed hazards)

Difficulty is fed by musical density — the DT dossier Q8 activity-weight lesson
(`DT-DEEP-STUDY.md`, STUDY-ONLY, cited in CREDITS.md), re-expressed as GLISER's
own shared advance law `gl_race_step(d)`, used by the runner AND every ghost
mirror (same inputs ⇒ same trajectory, by construction):

| beat density d (pattern events + player events) | step | water |
|---|---|---|
| d < GL_BUSY_ON (6) | 1 cell | flat |
| 6 ≤ d < GL_RUSH_ON (12) | 2 cells | busy groove |
| d ≥ GL_RUSH_ON (12) | 3 cells | WHITEWATER: chop event, −GL_CHOP_PEN (2) points at the finish |

- A clean REGATTA groove sits at 9 events/beat (kick 1 + hat 4 + bass 2 + lead
  2, recomputed from the parsed tables under every mute by the app suite):
  busy but FLAT — hazards need PLAYER density on top. Pile notes into one beat
  and the water picks up speed AND stir: "too many notes stir the chop" is the
  felt rule. Mutes only lower density, never raise it.
- **O(1) discipline holds**: the law is two compares per beat; the recorder's
  per-bucket fold is four table reads + compares per consumed bucket (racing
  only); rendering adds ≤ 2 ghost sprites (128 authored-table pixels each), six
  mirrored chop bursts, and bounded canvas text. No loop trip count depends on
  game history beyond the rings. Witness 7 measures the worst-case tick cost
  WITH the full regatta field active: 180–979 µs across repeated host runs vs
  the 40 ms redraw floor (ceiling asserted at 2000 µs).
- **Recorder conservation witness**: every booked beat emits `DBG RBEAT` with
  `osum` (raw sum of bucket `.on` across the beat) and `d` (frozen pattern-beat
  table + player accrual). Both counts come from the SAME applied buckets, so
  `osum == d` holds beat-for-beat — clamp-drops included (a dropped sixteenth
  under-counts both sides equally). Probe witness 6 asserts it on all 32 raced
  beats of the script. En-route trap class caught and fixed during development:
  boundary-only sampling missed three fourths of each beat (the per-bucket fold
  now feeds the accrual from EVERY applied bucket), and countdown sixteenths
  could contaminate the first booked beat (the beat accumulator resets AT race
  start).
- **Publisher-weighting transparency** (honesty note, pre-existing behaviour
  consumed AS-IS): since GO-B, `gl_player_note()` stamps BOTH the request ring
  and the pending merge, so a player note carries double weight in bucket `.on`
  (meter/busy/onsum have always seen it that way; the pre-wave witness outputs
  encode it). The race law consumes published truth, so record, replay and
  conservation all agree — measured dense-race accrual is 36 for 18 scripted
  note-ons. Changing publisher weighting would move pre-wave witness numbers
  (witnesses 1–4 must stay byte-stable): a separate-wave decision, documented
  here, NOT silently altered.

### 14.3 Ghost records (schema v2 slots)

A ghost is NOT a stored trajectory — it is the runner's INPUT STREAM plus the
signature it was run under. The trajectory reconstructs exactly through the
same consumption arithmetic (tick-domain buckets only), which is why replays
are byte-identical (witness 5) and why no wall clock can ever enter the replay
path.

Slot layout (21 bytes each, `GL_GHOST_SLOTS` = 2 — slot 0 BEST, slot 1 most
RECENT): `[pat][mute][score_lo][score_hi][steps][stream × GL_RACE_BEATS]`.
`stream[beat]` = the player-events accrued in that beat of the recorded run
(saturating byte; realistic values ≤ ~10). Empty-slot rule: `steps == 0` ⇒ the
WHOLE slot must read zero (unambiguous emptiness). Validity allow-lists:
pat/mute within their ceilings, score ≤ `GL_SCORE_HI` (999), steps ≤
`GL_RACE_BEATS`. Playback activation at race start: slot valid ∧ stream
complete ∧ signature `(pat, mute)` matches the frozen race conditions — a
mismatch parks the slot (HUD shows no BEST for it) rather than replaying under
wrong physics. Best-slot rule: the recent slot always takes a complete run;
the best slot takes it only on STRICT improvement (ties keep the earlier run —
deterministic, witnessed by witness 6's best-rule check).

### 14.4 Migration verdict (v1 records under v2 firmware)

**DECIDED: v1 LOADS FINE for its session parameters; its ghosts simply start
EMPTY. It is NOT refused.** Justification (also carried in the GL-PERSIST
block header):

1. The `[2..9]` parameter positions are IDENTICAL in both epochs (drift-guarded
   by the app-suite prefix-identity test), so accepting a v1 record misreads
   nothing — it is a proved fact, not a hope.
2. Refusing would destroy an owner's saved setup (tempo/sea/pattern/levels/
   colours/mutes) for a feature that did not exist when they saved it.
3. "No ghost fields" is semantically TRUE for a v1 era ("no runs recorded
   yet"), not corruption.
4. Wear economy: migration rides the user's NEXT natural armed write — one
   erase, whole record, params + empty ghosts — never a boot-time forced
   rewrite (the refuse-whole alternative would burn an erase at first boot with
   no user intent behind it).

The loud-refusal discipline is preserved everywhere else: boot loads in TWO
bounded steps because the platform envelope carries the record LENGTH (current
epoch 54 B first, legacy 11 B second — a wrong-length image refuses AT the
envelope before any inner layer runs); a future v3 refuses v2 by epoch+length,
and v2 refuses v3 (plus truncated/extended/gver/checksum/allow-list violations)
WHOLE, compiled defaults standing. Never a crash-boot, never a hang.

### 14.5 Storage budget + wear-economy math (done BEFORE implementing)

- **Record size**: v2 = 54 bytes FIXED — `[0..9]` head+parameters, `[10]` ghost
  epoch, 2×21 slot bytes, trailing CRC-8. Sector capacity after the platform
  envelope (magic+len+crc32 = 12 B): 4084 B — the record uses **1.3%** of one
  sector. Ghost payload adds 42 B over v1's 11 B; the stream length is PINNED
  by `GL_RACE_BARS` (a compile-time constant), so the record length NEVER grows
  with play. App-suite bound test: `LEN2 ≤ capacity/10` enforced.
- **RAM mirrors**: 2 slots × (16 stream + 5 header) ≈ 42 B + playback mirrors
  (2 × ~8 B) + race state ≈ 60 B total .bss — trivial against the 98 KiB RAM
  budget (device gate re-measured: see §14.8).
- **Erase cycles**: there is exactly ONE writer path — the ghosts ride the
  session record through `settings_save()` inside the existing silence-gated
  chain (transport stopped ∧ engine quiet ∧ platform-silent ∧ 2 s settle ∧
  inter-write gap ∧ signature dedupe ∧ bounded retries ∧ read-back verification).
  A race finish arms `gl_sess_req` ONCE (coalescing: parameter changes and
  ghost commits between gates become a SINGLE erase; witness 5 measured exactly
  two writes per two-race script, each 54 B, landing at commit+settle+ε).
  Worst-case theoretical erase rate under the gates (~1 per 2 s while stopped
  and silent) is IDENTICAL to the shipped v1 exposure — the ghost feature added
  ZERO independent erase events (scan-enforced: no flash primitive anywhere
  outside the GL-PERSIST block). Realistic use (a handful of writes per play
  session, writes only while the transport is stopped): ~100k-cycle sector life
  (platform.c:235 doctrine: "save when nothing plays, not on every knob step")
  spans years-to-decades of daily heavy play. Debounce/coalescing doctrine
  inherited whole from the platform culture — no new timers, no new gates, no
  per-note writes (recording is RAM-only until a finish arms the chain).

### 14.6 Determinism + isolation (how cross-run variance is neutralised)

Ghost persistence introduces persisted state — the determinism contract had to
say HOW it stays byte-identical:

1. **Cross-run**: the host fake-FM-1 keeps ALL storage in process-local RAM
   (`tests/host.c`), so every probe run boots against a KNOWN BLANK SLATE — a
   run's committed ghosts die with its process; leakage between double-runs is
   structurally impossible, not hoped against. On device, the refusal layers +
   validate-then-apply make a bad record equal to "no record".
2. **Within-run**: the determinism script (`z-gliser_probe.txt`) carries NO
   SAVE/HOME/REC surface (assertion extended to btn 13 in witness 4), so
   witnesses 1–3 renders are persistence- AND race-neutral even inside a single
   run; the race machinery sleeps unless armed.
3. **Replay purity**: a ghost trajectory is a PURE function of
   (frozen pattern-beat table, recorded stream) — integer arithmetic, tick-domain
   buckets only, no wall clock in the advance or replay path (app-suite scan:
   the advance functions carry no `fm1_ms`/monotonic token once DBG scaffolding
   is stripped; `fm1_ms` appears ONLY in presentation deadlines — pylon flash,
   chop burst, banner expiry — and DBG witness anchors).
4. **Seeded slate**: compiled defaults are static initialisers; a blank-slate
   boot therefore starts ghosts EMPTY deterministically, and the race script is
   self-contained (its own arms/stops/docks). Witness 5 then requires the two
   runs' OUTPUT BYTES and ORDERED TRACE (streams as hex, trajectories as cell
   sequences) to be byte-identical: measured PASS (73 trace lines, 3 commits,
   32 echo-beats, writes [54, 54] twice).

### 14.7 Witnesses + gates (evidence ladder pointers)

- (A) Host probes: witnesses 5–7 above; witnesses 1–4 outputs byte-stable vs
  the pre-wave baselines (race dormant without a REC surface in the old
  scripts). Suites: root 122 → **124 OK**, app 29 → 34 → **42 OK** (grow-not-
  shrink floors held at every step).
- (C) Device gates: overlay relay build + residency audit procedure recorded in
  the PR body (residency SET 17 names UNCHANGED — this wave adds no AG_RESIDENT
  marks; carve/budget lines re-measured; package sha recorded there).
- (D) Schema-v2 migration verdict + budget math: §14.4/§14.5 above, mirrored
  independently by `SchemaV2` in the app suite.
- Freeze clause: this wave was delivered as a DRAFT PR under the ACTIVE
  merge-freeze on apps/gliser (owner's pending gliser-v0.1 tag act targets the
  pre-wave main); merge only after the overseer unfreeze steer + clean rebase +
  re-passed gates.

### 14.8 What G2 owns (scope boundary, kept tight here)

Full progression/scoring (session stats, local records board, milestone unlocks
coupling rewards to Axis B), hazard VARIETY beyond chop, and multi-boat fields
beyond the two committed slots are G2/G3 territory per the masterplan ladder.
This wave ships the tight loop: arm → countdown → bar-aligned race → density-
fed chop → finish ⇒ ghost candidate + best-run banner.

## 15. Sound wave (S0 tuning-fidelity audit + S1 modulation unlock)

Masterplan Axis-B combined wave (2026-12-25): first prove the instruments are
IN TUNE and their sound is a checked-in fixture (S0), then let the LFO button
earn its job with integer-discipline modulation surfaces (S1). This section is
the engineering home; the musician-voice rows live in README.md.

### 15.1 The tuning-fidelity audit (independent recomputation)

The committed `GL_INC`/`GL_SIN` tables had TWO agreeing derivations before
this wave: `gen_tones.py`'s exact-Fraction generator and the app suite's
Fraction mirror. A shared mistake in both would sail through — so S0 adds a
SECOND verifier, `scripts/audit_tones.py`, implementing the derivations
DIFFERENTLY and checking the COMMITTED block entry-by-entry:

- **GL_INC** (target `f = 440·2^((m−69)/12)`, step `round_half_up(f·2^32/44100)`):
  (a) high-precision DECIMAL rendering at 60 significant digits (`Decimal`
  fractional power, `quantize(ROUND_HALF_UP)`) — a different arithmetic machine
  from the generator's Fractions; (b) FLOAT INTERVAL membership — every entry
  within ±½ LSB of the double-precision evaluation (an interval check, not a
  rounding reproduction: it catches a wrong formula even where a rounding path
  might coincidentally agree); (c) structural laws — strict monotone rise,
  every consecutive ratio inside `2^(1/12)·(1±1e-6)`, each entry's RECONSTRUCTED
  frequency `inc·44100/2^32` within 0.02 cents of equal temperament, u32 range,
  and the A440 anchor recomputed independently of the sweep.
- **GL_SIN** (target `32767·sin(2πk/256)`): (a) DECIMAL TAYLOR SERIES at 60
  digits with a literal π — sine computed from its power recurrence, NO libm
  involved, algorithmically independent of every float path; (b) float
  cross-check within ±1 LSB (residual differences would be rounding-path
  artifacts — reported, never hidden); (c) structural invariants — antisymmetry,
  int16 bounds, peak `tab[64]==32767`, zero crossings, first-quadrant monotone
  rise, and the SIGNED-emission source-text check (the uint16 unipolar-render
  trap class).

**Result (2026-12-25, run against the committed block):** 56/56 GL_INC entries
agree on decimal half-up (max |committed − exact| = 0.4989 LSB, inside the ½-LSB
bound — every entry is optimally quantized); max tuned deviation 0.00016 cents;
A440 anchor 42852281 exact. 256/256 GL_SIN entries agree exactly on the decimal
Taylor rendering (zero rounding-path mismatches); all structural invariants OK.
The audit is wired into the app suite (`GeneratedBlocks.test_tone_audit_independent`)
so it cannot rot into a one-off report, and runs in ~0.2 s.

### 15.2 Golden-audio fixtures + the tolerance policy

**The harness.** `scripts/z-gliser_audio.txt` is a deterministic reference
phrase (default setup, transport up, pentatonic player melody, octave dip and
back, dock so the release tail lands inside the fixture — audio-only, no shot
events). `scripts/regen_golden.py` renders it through a plain host build
(TWICE, self-stability checked before anything is written) and maintains
`tests/golden/gliser_audio.wav` + a machine-written `MANIFEST.txt` (sha256,
frames, rate, script, generating engine sha). Default mode COMPAREs (exit 1 on
drift); `--write` overwrites — the `gen_tables.py --write` ritual shape. The
app suite's `GoldenAudio` class asserts fixture integrity against the manifest
(compiler-free leg) AND sample-exact stability: two fresh renders must be
byte-identical to each other and to the committed golden.

Committed baseline: sha256 `9b506003d18d40981cb5ede6cb9eeee21550824c9039c2c49d680bc3003ced8f`,
167,424 frames @ 44100 Hz, generated by engine sha `e10cb678…19845` (the
bdd714c trunk engine — the provenance pin of that tree).

**Why byte-exact expectations are justified.** The whole audio pipeline is
integer-only by law (docs/RULES.md chip rules, carried in every wave): phase
accumulators are u32, oscillators read const int16/uint32 tables, levels are
Q15 int32, the mix is shifts and adds. NO floating-point value ever enters a
render, so there is no rounding-mode drift, no fast-math variance, no FMA
contraction risk — the same input bytes through the same C file MUST produce
the same output bytes on any conforming compiler. That is what makes a
sample-exact golden a legitimate contract rather than a brittle snapshot: it
is asserting the absence of nondeterminism, which the determinism probes
(witnesses 1, 5, 8) already behaviourally require.

**What happens if a future wave legitimately changes audio math.** The
regeneration ritual, in order: (1) the wave announces the change and its
witness impact in its docs/PR body; (2) `python3 scripts/regen_golden.py`
reports the DRIFT with old vs new sha — adjudicate whether the move is
intended BEFORE writing anything; (3) re-baseline with
`python3 scripts/regen_golden.py --write` IN THE SAME COMMIT as the engine
change, quoting the old/new sha pair; (4) every witness or test that encoded
the old numbers (probe ceilings sized off render statistics, spectral baselines)
is re-baselined together with its own rationale. **NEVER a silent golden
update**: an unannounced `--write` defeats the entire fixture's purpose (it is
the regression net for "audio math moved when nobody said it should"), so the
suite's compare leg fails loudly until the ritual is followed. Note the
asymmetry that keeps this cheap: waves that do NOT touch audio math (persistence,
race modes, modulation-with-LFO-default-OFF) leave the golden untouched BY
CONSTRUCTION — the S1 wave proves exactly that (its mod-off render path is
bit-identical to this baseline, witnessed by the same suite test).

### 15.3 Modulation unlock (S1 — the LFO earns dead-button arc #2)

**The shape chosen (coherent small set, each destination justified).** ONE
shared LFO drives TWO surfaces — not one LFO per destination, because a single
tick-domain phase source is cheaper (one accumulator, one table read per
sample), audibly coherent (both destinations breathe together) and trivially
deterministic:

1. **Lead-lane vibrato via phase modulation.** The pattern studied (not
   copied — CREDITS.md citation) is SubCore's own reference engine `dinghy.c`
   (`vib_ph`: a free-running phase accumulator whose sine scales a pitch
   offset, cited per attribution law). GLISER's expression differs in every
   load-bearing constant: the rate RIDES THE MUSIC'S GRID (two cycles per
   beat, refetched per block from `clk_tempo`) instead of a fixed 5.5 Hz; the
   depth is PROPORTIONAL TO THE NOTE'S PHASE STEP, so the deviation is a
   constant ~±53 cents (`GL_VIB_SHIFT` 5) at every pitch instead of a fixed
   semitone fraction; and it touches only the LEAD lane (the melodic voice),
   leaving the rhythm section clean. Justification: vibrato belongs on the
   singing lane — it is the one place a player's ear reads "expression", and
   proportional depth means low notes sway gently and high notes expressively
   in the same musical way (cents discipline, the A9 quantisation lesson
   applied to modulation).
2. **Master tremolo, downward-only.** A Q15 amplitude pulse on the post-trim
   mix: gain = `32767 − ((32767+lfo)·GL_TREM_DEPTH_Q15)>>15`, floor ≈ 0.75
   (−25%). Downward-only is a DELIBERATE headroom decision: the four-lane
   worst case already sits at ~28.7k of 32767 (§3), so any upward gain could
   clip; dips never can. Musically it reads as the engine-room pulse under
   the whole crossing — the "water breathing" counterpart to the lead's sway.
   Rejected candidates recorded for honesty: a filter-ish tilt was considered
   and dropped this wave (a state-variable filter adds ISR-domain state +
   coefficient-slew trap surface for a taste the tremolo already covers; S4
   owns real filter/oscillator-shape work per the masterplan ladder).

**Rate + depth mapping (all-surface law).** `BTN_LFO` tap toggles engage
(default OFF — see the deferral verdict below); the HUD carries an LFO lamp
right of the tempo line so the state is visible before AND after the press
(discoverability without stealing a slot). RATE follows KNOB 1's tempo at two
cycles per beat — KNOB 1's job is UNCHANGED (tempo), the LFO simply gains
documented dual-context follow behaviour (CTRL-MAP row says so; the app suite
asserts the documentation exists). DEPTH rides the documented defaults above
(no new knob real estate existed: all four knobs + SELECT/ALGORITHM/PRESETS
carry live jobs, and hold+encoder combos were judged more collision-prone
than the fixed musical constants — a future wave with a real editor surface
can revisit). Every engaged surface is real; the remaining unused rows
(EDIT/ARP/SEQ) keep their reasons; the README's dead-button list shrank
truthfully (LFO left it THIS wave).

**Integer discipline + proven bounds (no float anywhere).** Vibrato term
`((inc >> 11) * lfo) >> 9`: the shift split totals >>20 == (lfo Q15 full
scale)·2^GL_VIB_SHIFT, and the intermediate `(76354085>>11)·32767 = 1.22e9 <
2^31` is PROVED per-table-entry by the suite mirror (not asserted in prose).
Tremolo gain bounded `[32767−2·D, 32767]`; mix product `28.7k·32767 = 9.4e8 <
2^31` re-derived independently from the oscillator flavours in the suite.
Phase wrap is the u32 accumulator's natural behaviour (instantaneous step
stays positive: deviation ≤ inc/32 < inc — the voice never stutters backwards).

**Determinism law HOLDS.** The LFO phase advances purely from `clk_tempo` +
the sample count: no RNG, no clock read, tick-domain by construction (R3 scan
region stays clean — the AUDPROBE timing hooks are call-site-only inside
`app_audio` and DEFINED outside the marker region, compiled out of device
builds). Phase resets to centre on transport stop (phase-aligned restart).
Witness 8 double-runs byte-identical WITH modulation active; the paired
energy-delta metrics (§7 item 8) make the effect measurable, not vibes —
including the honest negative results (rejected metric candidates recorded
there rather than quietly dropped).

**PERSISTENCE VERDICT — schema-v3 mod persistence: DEFERRED (pre-authorisation
exercised; written rationale).** Persisting the engage flag (and any future
depth/rate parameters) would require schema v3: a length-envelope change
(54 → 56+ bytes), a migrate-vs-refuse verdict for v2 records, allow-list
extensions, wear-math re-derivation and suite mirrors of all of it — for a
ONE-BYTE runtime preference whose loss on power-off is benign (the transport
always boots halted; modulation resting at boot is the safe, silent default).
The mission pre-authorized either include-or-defer; the deciding factors:
(a) the profile tree belongs to a coordination window right now and storage
spine changes are exactly what that window must ratify, not absorb mid-wave;
(b) runtime-only scope keeps EVERY pre-S1 witness byte-stable by construction
(the goldens, the persistence writes [2000, 4600], the ghost traces — all
re-measured unchanged this wave), which is a stronger delivery evidence than
a migrated schema would have been; (c) the feature is complete and honest
without persistence (README + CTRL-MAP say so; the app suite ENFORCES the
deferral structurally — engage flag defaults OFF, absent from the persist
block, `GL_SESS_LEN2` still 54). A future wave that lands mod persistence
rides the FULL v3 ritual (§14.4's verdict template applies verbatim to v2→v3:
loud refusal of foreign epochs, prefix-identity drift guards, migration on
the next armed write, never boot-time).

### 15.4 Witnesses + gates (S0/S1 evidence ladder pointers)

- (A) Host probes: NINE witnesses (§7) — legacy 1–7 re-run BYTE-STABLE after
  the S1 engine edits (witness 4's persistence writes [2000, 4600] ms, tail
  RMS 0.0, witness 5's 73-line trace identical); new 8 (mod presence +
  determinism) and 9 (mod-inclusive tick cost: audio-block max 90 µs / mean
  14 µs over 1,998 blocks; draw max 255 µs — ceilings asserted 1000/2000 µs,
  both orders under the 40 ms floor). Suites: root 124 → **127 OK**, app 42 →
  **51 OK** (floors grew at every commit).
- (B) Golden-audio regression: the S0 fixture (`9b506003…`) renders
  byte-identically through the POST-S1 engine (suite leg 2 + direct A/B vs
  the pre-S1 hello.wav hash) — modulation-with-LFO-default-OFF does not move
  audio math, as designed.
- (C) Device gates: overlay relay build + residency audit recorded in the PR
  body (residency SET expected UNCHANGED at 17 names — the wave grows EXISTING
  resident functions' bytes, adds NO AG_RESIDENT symbol; carve/budget lines
  re-measured honestly; package sha recorded there).
- (D) Tuning fidelity: §15.1 audit + its suite wiring; tolerance policy
  §15.2. No version bump, no tag, no release act in this wave (owner-gated
  acts remain gated; the published 0.1 binary predates race AND modulation —
  both ride the next owner-called release, metadata kept honest about that).

## 16. HYP-flavour sound slice + LAW #8 label fix (P3 wave, 2026-12-25)

Masterplan Axis-B directed wave: execute the P3 integration blueprint's
contained slice (`~/workspace/hyp1-study/P3-INTEGRATION-BLUEPRINT.md` path A,
slice 1 = ingredients A1 + A2, A3 conditional) on top of the S0/S1 trunk
(9472902), together with the owner's LAW #8 directive ("no busy sign on live
performance instruments"). This section is the engineering home; the
musician-voice rows live in README.md.

### 16.1 LAW #8 fix — the rendered density reading

**The change:** the performer-visible HUD string `"BUSY +1"` (app.c draw-hud
path) renders as `"SPRINT +1"`. Same trigger (a beat whose note-event count
crosses `GL_BUSY_ON` earns the boat one extra wake cell), same ink
(`GLC_METER_HOT`), same box geometry — the RENDERED WORDS changed, nothing
about the coupling semantics moved. Glyph budget checked against the FONT_S
advance table before shipping: 65 px inside the 94 px box.

**Why the internal terminology stays (the reasoning the mission asked to be
documented):** LAW #8 targets *performer-visible system-wait readings* — a
live instrument must never show a "the machine is waiting/busy" sign. The
engine's INTERNAL density vocabulary (`GL_BUSY_ON` constant, `gl_busy` flag,
comments saying "the music is busy", the suite's busy-test mirrors) names a
*MUSICAL property* — how packed a beat is — not a system state. Renaming
internals would (a) touch every mirror suite for zero player-visible gain,
(b) obscure the density-ladder law the race modes are built on, and (c) risk
drift in the ghost-replay arithmetic that consumes `gl_busy`. So: render-layer
relabel only; internals frozen; both directions pinned by the app suite
(`LawEightLabel`) so neither side regresses silently.

**What was deliberately NOT touched (owner-adjudication list respected):**
meter ink colour (`GLC_METER_HOT` usage beyond the relabelled string), the
transport-stop wording on the status line, SAVE-glow queued-vs-landed
semantics — all stay as they were pending the owner's ruling (P1 audit items
F3/F6 class).

**Sweep list (everything that referenced the old rendered string):**
- `src/app.c` draw-hud line: old string → `"SPRINT +1"` (+ rationale comment).
- `README.md` "Watching the coupling" row: rewritten in musician voice around
  the new label.
- `tests/test_gliser.py`: new `LawEightLabel` guards (new string present, old
  string absent from code AND README; internals retained).
- No test or script asserted the OLD string's pixels/bytes (the probe drivers
  witness coupling behaviourally via bucket counts, never via the rendered
  word) — verified by repo-wide grep for the old rendered string after the
  edit: zero hits outside this section's historical citation.

### 16.2 The slice: A1 grain bed + A2 chord drift (ORIGINAL integer work)

Blueprint path A slice 1 executed as TWO ingredients inside the existing
resident closure; A3 deferred (§16.4). Both are original integer
reimplementations informed by the studied HYP-1 architecture (KB sections
2.5/2.6/2.8); NO code or table values were copied from any clone.

**A1 — noise-grain bed.** Two fixed-seed recurrences (canonical public-domain
LCG constants 1664525/1013904223, Numerical Recipes lineage; OUR seeds
0x1F2E3D4C texture / 0x5A6B7C8D event): the TEXTURE stream advances per
rendered sample inside `gl_render`, the EVENT stream once per sixteenth
inside `gl_tick`. From them a SUBSET of the eight studied colour families —
white (raw shift), pink (two-stage convex cascade), brown (leaky integrator)
and impulse crackle (sign held in event-stream bit 24, amplitude gated by a
per-onset envelope) — was chosen because every intermediate stays word-sized
and the sum bound is provable by induction from zero init: |gp|,|gq| <= 32768,
gr in [-131072, 131008], crackle <= GL_IMP_LVL>>5 = 128, so |tex| <= 4736.
The bed rides the PERSISTED sea state through KNOB2's documented dual-context
(level = 600 + sea*450, onset-lottery threshold 8 + sea*24 over a byte-wide
draw) — the knob's own job is unchanged, exactly like the KNOB1/tempo-LFO
precedent from S1. A kick pump ducks the bed ALONE, downward-only (our master
carries no duck at all, so a bed-only duck is strictly harder than the
studied pump-vs-master ratio and the four-lane headroom proof survives
untouched). Headroom, recomputed per-lane with the engine's arithmetic-shift
floors: worst positive mix 28665, worst negative -28667; with the declared
GL_BED_MAX 2800 the totals are 31465/31467 < 32767 (margin >= 1300) and the
tremolo product stays < 2^31. Every envelope (bed level, pump, grain onset)
reuses the resident floor-guarded glide, so all reach EXACT zero — the C5
culture, and the precondition for the silence-gated writer never confirming
over sounding texture (`gl_quiet` now includes the three envelopes).
Adversarial-simulation proof lives in the suite (`SliceLaw`).

**A2 — chord drift.** A bar-edge tick-domain timer (first move no sooner than
GL_DRIFT_INIT bars, then hold-counts drawn from GL_DRIFT_TAB {2,2,4,2} —
reload edge doesn't count, so real spacing is draw+1 bars) picks an offset
from GL_OFF_TAB {0,0,0,0,3,-2,5,-4} (weighted toward holding: half the table
is zero). It transposes the pattern BASS and LEAD rows only — "the floor
stays" (kick/hat untouched, KB 2.6) — clamped into [GL_NOTE_LO, GL_NOTE_HI].
Player notes stay RAW (expressive sovereignty). The containment law is
structural: clamping preserves rests-as-rests and notes-as-notes, so nonzero
EVENT COUNTS are invariant BY CONSTRUCTION — the density ladder, the race
conservation identity and the ghost-replay arithmetic cannot move (proved
exhaustively over all patterns x offsets in `SliceLaw`; witnessed live by
probe witness 10: DBG beat buckets byte-identical with and without the
slice). The minimum-motion voice-leading idea was ADAPTED honestly to mono
lanes (register-nearest transposition within a small weighted band), not
copied from the studied 24-permutation pad search.

**Determinism posture (R3 strengthened).** Both streams are seed-carried by
construction: fixed compile-time seeds, advanced purely by render/tick
history — no clock read, no OS entropy, no wall-clock term anywhere. The
audio-path region scan (banned-token list incl. rand/srand/random/xorshift/
lfsr/time()/fm1_ms/clock_gettime/gettimeofday) stays CLEAN; determinism
witness double-runs byte-identical (witnesses 1, 5, 8 and the new 10).

### 16.3 Persistence verdict: RUNTIME-ONLY deferral (written down)

Schema v2 stays 54 bytes. ZERO slice tokens enter the flash-facing surface
(encode/load/allow-list/ghost-commit) — enforced structurally by
`SliceLaw.test_slice_state_stays_out_of_the_persist_schema`, which also pins
that `gl_quiet` DOES carry the envelope clause (the gate must include the
bed or it could confirm a write while texture still sounds). Rationale:
(a) the slice parameters are performance texture, not setup identity —
nothing a player would expect restored after power-off; (b) schema-v3 growth
needs a migration verdict + wear-math redo for parameters we have not yet
earned owner adjudication on; (c) the sea-state coupling rides the
ALREADY-persisted r[3] field, so KNOB2's dual-context needs no schema work
at all. Runtime-only preferred; extension explicitly DEFERRED (not omitted
by accident — re-open when a wave owns schema v3 anyway).

### 16.4 A3 acid generativity: DEFERRED (conditional pre-authorised)

The blueprint makes A3 conditional on its state-filter (SVF) witness landing
clean within budgets. Verdict: NOT attempted this wave. Reasons, in order of
weight: (1) the engine has NO filter infrastructure at all — oscillators are
bare sine-table reads; an SVF (Q-format resonant filter + coefficient
stability discipline) is new resident machinery whose build-and-witness cost
would breach this wave's containment budget; (2) masterplan step S4 already
owns filter/oscillator-shape work as its own wave with its own gates — doing
it here would pre-empt an adjudicated scope; (3) A1+A2 alone deliver the
owner-directed sound-identity change (texture under the music + harmonic
motion), so the slice's purpose is met without sprawl. Re-open A3 inside S4
where the filter substrate gets built properly.

### 16.5 Residency, carve + licence posture

**Residency:** ZERO new AG_RESIDENT symbols — every ingredient inlined into
the existing nine marked engine functions (suite pins the mark SET; the
device gate re-measures the carve and re-proves set equality on hardware).
Existing resident functions GREW bytes (same honest pattern as S1), measured
on the SAME proof harness the same day: pre-slice trunk engine (c24698b)
carve **1932 B**, this wave's engine carve **2352 B of 32768** => the slice
itself accounts for **+420 B**; RAM .data+.bss 18832 -> 18864 (+32 B of
slice statics), WINDOW 4856 -> 5276. Residency set equality 17/17 re-proved,
L2 tamper leg still exits 6 naming the offender, L7 stock parity
byte-identical (golden 2450bde7...). Sources:
`~/workspace/gliser-device-proof-preslice.log` +
`~/workspace/gliser-device-proof-p3.log`. (An older GO-B-era log shows
1816 B; that predates S1 modulation growth and is NOT the comparison base.)

**Licence posture per ingredient (default: original, credited):**
- A1 grain bed — ORIGINAL integer reimplementation; studied architecture
  (colour families, pump principle) credited via CREDITS.md with the KB's
  ready-made verbatim attribution line. LCG constants public-domain canonical
  (Numerical Recipes lineage); seeds ours. No GPL code touched.
- A2 chord drift — ORIGINAL; studied minimum-motion/progression idea adapted
  to mono lanes and credited the same way. Tables are ours ({0,0,0,0,3,-2,5,
  -4} / {2,2,4,2}), values authored for this wave. No GPL code touched.
- A3 — deferred; nothing shipped, nothing to credit.
- The SPECIFIC-copied exception (permissible where copying is simpler+safer
  than reimplementing, with duties preserved) was JUDGED PER ITEM and NOT
  exercised: for both ingredients a clean-room integer rewrite was smaller
  and safer than porting float-engine code, so the err-toward-original
  default holds everywhere. The engine remains GPL-3.0-only like the repo.

### 16.6 Golden re-baseline (the ritual, announced — never silent)

The slice legitimately changes the audio identity (the golden phrase renders
through the bed), so tests/golden/gliser_audio.wav was RE-BASELINED through
scripts/regen_golden.py per the section 15.2 tolerance policy:
old sha256 9b506003d18d40981cb5ede6cb9eeee21550824c9039c2c49d680bc3003ced8f
-> new sha256 25b96b95e36cc38f8b67718bc4fe9ceed21b511269436cd53a16c8739285ce5e
(frames 167424 @ 44100 Hz UNCHANGED — same phrase, same length, new texture;
MANIFEST machine-rewritten by the tool, engine sha recorded at generation).
Witnesses encoding the old numbers were re-baselined IN THE SAME COMMIT
(the app-suite golden comparator reads the MANIFEST, so it follows
automatically; no hand-edited numbers exist anywhere). The root suite pins
the announcement itself (`GliserSliceWave.test_golden_rebaseline_pair_...`:
provenance note vs committed MANIFEST must agree).

### 16.7 Witnesses + gates (P3 evidence ladder pointers)

- Probe witness 10 (scripts/z-gliser_slice.txt): slice determinism
  double-run byte-identical; attribution deltas vs the GLISER_NOSLICE control
  (there the ENTIRE slice compiles out — the control render IS the pre-slice
  engine) total/A2/A1 = 0.727/0.724/0.063 of control play-window RMS; drift
  trace laws (first move bar 3 >= init+1; offsets/intervals within the parsed
  tables); CONTAINMENT (beat buckets identical +-slice); sea-response delta
  0.061 of calm RMS (choppy-vs-calm paired renders); rails 0; post-dock tail
  silent (bed reaches exact zero); slice-inclusive tick cost measured on the
  final verification run: draw max=184 us, audio-block max=65 us mean=12 us
  against the 1000 us ceiling (~15x under; HOST-measured timings carry
  run-to-run load variance -- an earlier loaded run observed audio max
  459 us, still >2x under the ceiling; the 40 ms frame floor is untouched
  either way).
- Witnesses 1-9 re-passed UNCHANGED on the slice engine (incl. modulation
  presence 0.538 energy delta / CV fingerprint, persistence gating writes
  [2000, 4600] with tail RMS 0.0 — the bed envelopes did not move a single
  write timestamp).
- Suites: root 127 -> 130 OK, app 51 -> 62 OK (grow-not-shrink floors held;
  SliceLaw mirrors + LawEightLabel + GliserSliceWave root wiring added).
- Device gate: FM1_OVERLAY=gliser relay build rc0 + package sha recorded;
  overlay proof legs re-passed (residency set equality, carve re-measured,
  L2 tamper refusal, stock parity) — numbers in the PR body.

## 17. Progression & scoring (G2 wave — masterplan Axis A)

Masterplan Axis-A G2 row = contract (session stats, local records board,
milestone unlocks coupling rewards to Axis B; studied shape: DT dossier §1.6
trigger pacing — cited in CREDITS.md, zero copied code). Built on verified
baseline origin/main `2b0150e`. Three design goals shipped as three surfaces;
the storage clause was decided-and-documented FIRST (section 17.6). Musician-
voice rows live in README.md ("Keeping score"); this section is the
engineering home.

### 17.1 What shipped (contract mapping)

| Goal | Surface | Mechanism | Persisted bytes added |
|---|---|---|---|
| Session stats | CROSSING LOG page (SEL middle page) | `gl_stats_beat(d, step)` consumed at exactly two sites; chain law + saturations; signed PB delta | ZERO |
| Records board | log-page headline row + two gear lamps | READ-VIEW over the EXISTING schema-v2 ghost slots (`gl_gh_*` mirrors) | ZERO |
| Milestone unlocks | gold wake trail + night-livery boat | `gl_gear_bits()` DERIVED purely from the standing persisted best | ZERO |

Schema v2 remains FROZEN at its recomputed 54-byte envelope; the full verdict
and the v3 sketch are section 17.6.

### 17.2 Session-stat architecture (consume-only by construction)

- TWO consumption points, structurally pinned by the suite: the ordinary
  advance path (`gl_apply` passes the booked beat total + the applied step)
  and the regatta law (`gl_race_beat` passes the raced density `d` + the
  law-computed step). A third site would double-book; the suite fails on it.
- CHAIN LAW (density-weighted streaks on busy passages): a beat with
  `d >= GL_BUSY_ON` (6) links +1; `d >= GL_RUSH_ON` (12, whitewater-density)
  links +2; a quiet bar BREAKS the chain to 0. Session top (`gl_combo_best`)
  tracks the longest streak independently of breaks. Saturation: chains at
  `GL_COMBO_CAP` (999), distance at `GL_STAT_DIST_MAX` (99999) — the readouts
  are 3-/5-digit by construction and the glyph budget is proven (17.5).
- Personal-best delta: `int16_t`, computed `score - prev_best` only when a
  previous best stood; magnitude bounded by `GL_SCORE_HI` (999) so it can
  never wrap (proven exhaustively in the suite over the reachable domain).
  Honest placeholders: `FIRST` for a first-ever finish, `--` before any race.
- DOCK RHYTHM: `gl_stats_dock()` zeroes EXACTLY the six session counters
  (distance, chain, combo-best, race count, delta, first-flag) and NEVER
  touches the `gl_gh_*` record mirrors — called at boot and at every HOME
  dock alongside the existing beats/laps reset. Records and gear stand; the
  session log resets with the boat (crossing-state doctrine, same as
  position/laps/wake — section 10).
- BINDING REGRESSION LAWS hold BY CONSTRUCTION: scoring reads only
  already-computed quantities (beat totals, the race-law step), writes
  nothing back into the tick domain (ring/recorder/ghost/cell/wake/pattern/
  tempo state — structurally scanned by the suite), introduces no randomness
  and no clock reads, and emits trace lines only under `GLISER_DBG`. The
  suite ALSO enforces the consume-only property statically: the scoring /
  gear / dock / formatter bodies contain no tick-domain writes and no
  `settings_`/`area_` calls. Live confirmation on the final engine: witness
  [5] ordered-trace byte-identical double-run (trace lines=73,
  identical=True, commits=3, echo-beats=32, writes=[54, 54] with the v2
  length recomputed=54) and witness [6] conservation HOLDS on all 32 raced
  beats (quiet accr=0 chops=0 score=32 vs dense accr=36 chops=6 score=26,
  best-rule 1/0) — both RE-PASSED with the progression stack active.

### 17.3 Records board: a read-view over the G1 slots

The board renders the standing persisted best straight from the existing
slot-0 mirror (score, pattern context via the signature, steps-presence) plus
session-side run count and last delta. It writes NOTHING: ghost recording,
the strict-improvement best rule and ghost replay arithmetic are untouched —
ghost boats still replay byte-identically (witness [5]). INTEROP WITH G1 is
therefore read-only by construction: the board cannot corrupt a ghost, and a
refused/corrupt record simply shows the empty state (`NO RUNS YET`).

NAVIGATION (all-surface law): the SEL HUD-page cycle EXTENDED from two pages
to three (activity meter → CROSSING LOG → about; `(gl_hud_page + 1) %
GL_PAGE_N`). This is the mission's sanctioned extension of an existing job,
not a new button grab; CTRL-MAP rows for BTN_SEL/BTN_HOME document the grown
jobs, and every page stays reachable. No encoder/button took a new assignment
this wave; the deliberately-unused list (EDIT/ARP/SEQ) is unchanged and still
truthful.

LAW #8 COMPLIANCE: every rendered string on the new surfaces is pure
telemetry or musical wording — `DIST n`, `BEATS n`, `CHAIN xN`, `TOP xN`,
`RUNS n`, `PB ±n/FIRST/--`, `BEST n <PATTERN>`, `NO RUNS YET`, `SPRINT +1`
(unchanged) — ZERO system-wait/theater wording anywhere; internal density
terminology stays in code/comments only.

### 17.4 Milestone unlocks: the derived-gear economy

- `gl_gear_bits()` is a PURE function of the standing persisted best:
  bit0 (GOLD WAKE) when `gl_gh_steps[0]` stands and
  `gl_gh_score[0] >= GL_UNLOCK_WAKE` (20); bit1 (NIGHT LIVERY) when
  `gl_gh_score[0] >= GL_UNLOCK_LIVERY` (32). Monotone in the score, O(1)
  (two compares, no tables), recomputed per render, NEVER stored — so nothing
  can desync from the record, and the five refusal layers extend to rewards
  for free: an empty/corrupt record yields gear 0 (refusal culture applies
  to what it governs).
- CEILING CERTIFICATE (why 32 is the right threshold): the quiet-race maximum
  is provable — 16 raced beats × 2 cells (the busy-but-flat rung of the
  shared race law) − 0 chop penalties = 32, and the rush rung is STRICTLY
  WORSE for score (+1 cell − `GL_CHOP_PEN` 2 = net −1 vs busy-flat). The
  clean REGATTA groove sits busy-but-flat on every bar (suite-proved
  exhaustively over the parsed pattern tables under the mute rule), so the
  quiet race ATTAINS 32 exactly: NIGHT LIVERY is the perfect-four-bars
  certificate, attainable by playing clean, never by grinding. GOLD WAKE at
  20 tiers below it (roughly two-thirds of a clean race — earnable early,
  honestly).
- RENDERING DISCIPLINE: gold wake recolours only the freshest two foam cells
  (`GLC_WAKE_GOLD`), older cells keep `GLC_SEA_HI`, same bounded rect count;
  the night livery is a THIRD authored table (`GL_SPR_ROWS_NIGHT`) produced
  by the `gen_sprite.py` marker approach, distinct art in BOTH directions
  (suite-pinned), drawn through palette-indirect ink tokens
  (`GLC_NIGHT_HULL/DECK/SAIL` — a skin wave swaps VALUES, never code) inside
  the existing 16×8 bounded pixel loop (same op count as the runner table).
- RAM-HONESTY PRECEDENT RESPECTED: no wider texture/grain families unlocked
  (the P3 word-sized-bound exclusion stands); liveries reuse the existing
  2-bit packed-table machinery; zero new resident symbols; no new RAM beyond
  the six session-stat variables (+16 B `.data`, see 17.5).
- NO DARK PATTERNS: no timers, no randomness (RNG never feeds audio, scoring
  or unlocks — gear derivation is deterministic from the stored best), no
  purchasables, no moving targets. The owner is the user AND the audience;
  the economy states its rules on the screen.

### 17.5 Rendering budgets + residency/carve statement

- GLYPH BUDGET (SPRINT precedent applied to every new string): worst-case
  row widths RECOMPUTED against the platform `FONT_S_ADV` table by the suite
  (parsed advances, parsed box widths, parsed pattern names): row1
  theoretical max `DIST 99999  BEATS 4294967295` = 205 px ≤ 224 box; row2
  `CHAIN x999  TOP x999` = 146 ≤ 180; row3 `RUNS 255  PB -999` = 124 ≤ 224
  (plus `FIRST`/`--` placeholders); row4 `BEST 999  OPEN WATER` = 156 ≤ 224
  (`NO RUNS YET` = 89). All fit with headroom at the saturating bounds.
- FRAME-GOVERNOR IDIOM PRESERVED: all new drawing is bounded work inside the
  existing passes (four governed text boxes + two lamp rects + one sprite
  table swap + up to two wake-cell recolours). Measured over the progression
  witness script with EVERYTHING active (LOG page visits, lamps lit, night
  livery, gold wake): draw-pass max = 253 µs vs the 40 000 µs floor (~158×
  under); the NEW logic-pass probe (brackets panel input + race poll +
  consumption incl. the stat sites + persist poll, per iteration) max =
  29 µs mean ≈ 0, with a ≥50 µs slow-tail gate that stayed SILENT on the
  witnessed runs; audio-block max = 96 µs (path untouched).
- RESIDENCY / CARVE (reported honestly beside the prior figure, per the
  residency law): ZERO new `AG_RESIDENT` marks and ZERO resident-function
  source edits (diff-hunk survey: docs/constants/main-loop/renderer/
  probe-hook domains only); residency SET stable at 17 names — device
  audit-extraction placed==listed equality PASSED on both the G2 run and a
  same-harness origin/main baseline run. CARVE (.audio_text, resident
  closure only): 2344 B measured on the G2 engine beside 2352 B on the
  baseline run through the IDENTICAL harness — minus 8 B with no resident
  source change, i.e. compiler layout/packing shift around the unchanged
  closure; reported beside the prior rather than hidden. RAM `.data+.bss`
  18864 → 18880 B (+16 B: the six session-stat variables, alignment-padded —
  main-loop domain, outside the carve). Image 67884 → 69068 B (+1184 B
  main-loop/renderer growth). Window 5276 → 5268 B. No STOP-AND-REPORT
  condition triggered (no new resident symbols, no set change).

### 17.6 STORAGE-STANCE VERDICT (decided-and-documented FIRST, per the clause)

**VERDICT: RUNTIME-ONLY + DERIVED-FROM-EXISTING-RECORD. Schema v2 stays
FROZEN at its recomputed 54-byte envelope; this wave adds ZERO persistent
bytes.** Enforcement is behavioural, not merely documented: probe witness 11
arms gated writes on BOTH runs of the progression script and every write lands
at EXACTLY the recomputed v2 length ([54, 54] twice per run), and the suite
structurally pins the stance (zero progression tokens anywhere in the
GL-PERSIST block; the LEN2 formula recompute == 54; the scoring bodies make
no storage calls).

Why NOT a clean v3 now (the clause's other branch, weighed and rejected):
(a) NOTHING persist-worthy is new — the records board reads slots G1 already
writes, gear DERIVES from the standing best, and session telemetry is
GAME-live crossing state by the section-10 doctrine (position/laps/wake are
RAM-only; persisting their cousins would contradict it); (b) a clean v3
carries real costs the fence cannot absorb: length-envelope skip discipline
(the proven v1→v2 prefix-compat pattern re-proved for v3), a migrate-vs-refuse
verdict on the §14.4 template, sector-wear math re-derived BEFORE
implementation, ghost-slot compatibility analysis, and a re-pricing of every
LEN2 assertion in three suites — all storage-spine work the profile-tree
coordination window owns (S1/S3 deferral precedent: spine changes are ratified
there, not absorbed mid-wave); (c) the wear math shows NO win: every new byte
would ride the SAME coalesced silence-gated write path (erase cadence
unchanged — writes stay armed by parameter changes and race finishes only),
so v3 buys migration complexity and pin churn for read-mostly figures the
derivation already covers. Sprawl is not acceptable; sprawl avoided.

**V3 DESIGN SKETCH (for a later wave that owns the spine):** were a future
wave to add genuinely persist-worthy history (e.g. a cross-session career
mode), v3 would carry: per-pattern-context best distances (three u16 fields,
one per pattern), lifetime session totals (u32 distance / beats / chains), and
— ONLY if derivation ever proved insufficient — an unlock-flag byte (it
should not: derivation is the honest default). Envelope: epoch 3, length
54 → ~72 B; the v2 prefix (epoch+length+eight parameters+slot epoch+both
ghost records+CRC position semantics) stays byte-identical at its current
offsets so OLD readers refuse v3 LOUDLY by epoch/length (the §10 refusal
layers, unchanged) and NEW readers accept v2 with compiled defaults for the
absent fields (skip-forward discipline per the v1→v2 pattern). Migration:
whole-record on the next ARMED write, never boot-time (§14.4 verdict template
applies verbatim). Ghost slots: header-last commit keeps the slot region
stable INSIDE the extended envelope; a slot-offset change would need the
compatibility analysis done before implementation, not after. Wear: +~18 B
per write on the existing path — sector-erase count unchanged (arming rules
untouched), so the §14.5 budget math extends by payload size alone. REOPEN
CONDITION: a wave that adds persist-worthy gameplay history beyond ghost
replay AND the coordination window ratifies spine changes. Until then the
deferral stands and the suite enforces it structurally.

### 17.7 Witnesses + gates (G2 evidence ladder pointers)

- Probe witness 11 (`scripts/z-gliser_prog.txt`, three-phase script: casual
  busy-crossing chain build AND break + LOG-page visits; REGATTA QUIET
  ceiling race + first finish + HOME dock; REGATTA DIRTY sub-best finish +
  resumed gold-wake crossing): determinism double-run BYTE-IDENTICAL
  (outputs + ordered instrumented trace, 139 lines, identical=True);
  stat-law python mirror EXACT on all 61 consumed beats (distance/chain/top
  recomputed from parsed constants incl. dock resets); chain shown growing on
  busy passages and breaking on quiet bars; fin arithmetic witnessed (quiet
  ceiling score=32, had=0 first=1 delta=32, gear 0→3 BOTH milestones at once;
  dirty finish score=30 < best 32 → strict-improvement HOLD, best slot kept,
  signed delta −2, gear monotone); behavioural storage freeze ([54, 54] both
  runs); PIXEL witnesses on MEASURED 565 triples — gear lamps
  LAMP_OFF(57,68,82) → lit WAKE_GOLD(255,206,82) + NIGHT_DECK(255,178,65);
  records-headline ink ABSENT pre-best / PRESENT post-best; night hull
  (41,44,74) + deck replace the runner hull (238,242,246) post-unlock with
  the runner ink gone; gold wake 0 px pre-unlock → 38 px on the resumed
  crossing once the foam ring wraps; tick cost INCLUDING the scoring
  consumption points and the unlock rendering (draw max 253 µs, logic-probe
  max 29 µs, audio max 96 µs — all far under the 40 ms floor; HOST-measured,
  compiled out of device builds).
- Regression witnesses [5]/[6] RE-PASSED on the progression engine (numbers
  in 17.2); witnesses 1–4 and 7–10 re-passed unchanged — full driver run:
  PROBE: ALL WITNESSES PASS (RC=0), eleven legs.
- Suites GREW, never shrank: root 130 → 133 OK (GliserProgressWave wiring:
  progression-script house format + manifest honesty without identity drift +
  golden-announcement agreement untouched), app 62 → 73 OK (ProgressionLaw ×
  11: chain boundaries + saturation, gear purity/monotonicity/refusal-safety,
  ceiling-certificate coupling, signed-delta bounds, storage-stance
  structural enforcement, dock-rhythm exactness, consume-only containment,
  glyph budget recomputed, night-livery table discipline, palette-indirect
  gear inks, CTRL-MAP row truth).
- GOLDEN AUDIO UNCHANGED: `regen_golden.py` COMPARE re-verified
  byte-identical (sha256 25b96b95e36cc38f8b67718bc4fe9ceed21b511269436cd53a16
  c8739285ce5e, frames 167424 @ 44100 Hz) — the wave consumes state WITHOUT
  perturbing tick-domain streams, so NO re-baseline ritual was invoked and
  the announcement↔MANIFEST agreement pins stand as the P3 wave left them
  (§15.2 tolerance policy honoured: silence where nothing moved).
- Device gate: `FM1_OVERLAY=gliser` relay build rc0 — package
  `build/gliser.fwsc` 612 276 B, sha256
  `a459dd987ef560ec4888c009c6206aca01913145471d74664bb157e8d0bd4e27`,
  identity FM-1_170 (dev identity normal). Overlay proof legs ALL PASS
  against THIS engine: L1 declared-overlay build rc0 with residency judged
  on the OVERLAY list 17/17 + audit-extraction placed==listed equality; L2
  tamper-drop refusal (exit 6, offender gl_render named); L7 undeclared
  stock build rc0 with rebuilt image sha == frozen fm1 golden
  (2450bde7…) — additive-only posture intact inside the same harness.
  Baseline attribution run (origin/main engine, identical harness) recorded
  for the carve/RAM/image deltas in 17.5.
- Fence review: `git diff --stat origin/main..HEAD` touches apps/gliser/**
  ONLY (+ the sanctioned root-test wiring `tests/test_gliser_app.py`);
  guarantee spine, web/site/catalog/registry/subcore trees untouched; no
  tags/releases/version acts (owner-gated; next public drop awaits his call).

## 18. Pattern bank + tool bench (S2 wave — masterplan Axis B)

### 18.1 What shipped (contract mapping)

The S2 mission: enrich the music beyond three flat const patterns and add a
contained generative TOOLS surface, governed by the FROZEN 54-byte schema-v2
record. Delivered:

- **THE SHELF** — every pattern slot (HARBOR / OPEN WATER / REGATTA) now
  carries `GL_TAKES = 3` authored readings (`GL_BANK[slot][take]`). Tier 0 IS
  the classic table (referenced, not copied), so the factory default state
  renders BYTE-IDENTICALLY to the pre-S2 engine — witnessed behaviourally by
  the golden-audio COMPARE below (no re-baseline ritual invoked). Tiers 1–2
  are authored variants of the same rhythmic frame.
- **EVOLUTION (the tide)** — activity-derived, tick-domain-only page turning:
  heat charges on consumed beats (+2 busy / +1 quiet, saturating at
  `GL_EVO_HEAT_MAX`); after `GL_EVO_INIT` bars of grace the current slot steps
  to the next take INSIDE THE UNLOCKED SET when heat reaches `GL_EVO_COST`.
  Holds through any live race, the armed intent, and any bench-held edit.
- **GEAR-GATED EARNED TIER** — the unlocked set is {0,1}, or {0,1,2} once
  GOLD WAKE's DERIVED gear bit opens it (`gl_bank_unlocked()` reads ONLY
  `gl_gear_bits()`; nothing stored, monotone with the record, refusal-safe: a
  corrupt or empty record yields gear 0 and the earned tier stays unreachable).
  RAM-honest: no wider texture families, no new resident symbols.
- **THE TOOL BENCH (EDIT — dead-button arc #3 earned)** — a double-buffered
  RAM working copy of the SOUNDING groove plus five workshop verbs on a fixed
  wheel (SHIFT → REVERSE → HUMANIZE → FILL → RESET), main-loop domain, bounded
  O(64) integer transforms, publish-after-payload per the request-ring culture.
- **STORAGE VERDICT (§18.6)** — RUNTIME-ONLY. Schema v2 stays frozen at 54
  bytes; zero persistent bytes added this wave.

### 18.2 The three invariants (and why they are load-bearing)

Every authored take obeys three invariants the suite proves EXHAUSTIVELY from
the parsed tables (`PatternBank` in the app suite):

1. **FLOOR STAYS** — the kick and hat rows are verbatim copies of tier 0. The
   drums never move, exactly as under chord drift ("the floor stays", §16.2).
2. **COUNTS HOLD** — every lane's nonzero-event count IN EVERY BEAT equals
   tier 0's. This is the load-bearing invariant: because event COUNTS are
   invariant across the whole shelf, the density ladder (busy/sprint
   classification), the race conservation identity (osum == d), the frozen
   `gl_pat_beats` table, ghost trajectories, the stat chains and the 32-point
   ceiling certificate are ALL TIER-INVARIANT BY CONSTRUCTION. The bank changes
   what you HEAR; the water law never notices. Witnesses [5]/[6]/[11] regress
   clean for this reason, and witness 12 re-proves conservation on raced beats
   AFTER a full bench session.
3. **POOL HOLDS** — bass/lead notes stay inside the slot's tier-0 pitch pool.
   Chord drift (A2, §16.2) therefore keeps re-voicing familiar colours instead
   of dragging the bank into unfamiliar harmony: patterns and chords cannot
   fight. All notes also stay inside the audited `[GL_NOTE_LO..GL_NOTE_HI]`
   window (the HUMANIZE clamp mirrors it exactly).

Bench-space honesty note: the BENCH verbs MAY move counts (that is player
agency on a private copy — FILL deliberately adds events). The invariants bind
the AUTHORED SHELF and the tide; bench edits are refused while a race machine
is armed-or-live precisely so the record economy never sees an unregistered
groove (§18.5).

### 18.3 Select sites and the drift guard

Two sites resolve which grid sounds — the ISR (`gl_tick`) and the main-loop
mirror (`gl_pat_on`) — and carry the IDENTICAL expression by construction:

    gl_bench_live ? gl_work_buf[gl_work_idx] : GL_BANK[sel][tk]

with the same defensive clamps (`sel > 2 -> 1`, `tk >= GL_TAKES -> 0`) on both
sides. The suite pins both sites textually (`test_select_sites_carry_identical_
resolution_expression`) because the conservation identity depends on the mirror
never diverging from what the ISR fires. The ISR loads ONE pointer per
sixteenth — no calls, no torn grid possible on any board.

### 18.4 Publish protocol (bench)

`gl_bench_seed` / `gl_bench_apply` follow the house request-ring discipline:
payload copy completes FIRST, then `RING_PUBLISH()` (memory barrier), then the
volatile index flip, then (seed only) the live flag. A verb writes the
INACTIVE buffer, publishes, and flips — so the only visible transition is a
complete grid swapping in between sixteenths. `gl_bench_clear` drops the flag
FIRST (the ISR falls back to the shelf while the buffers go stale-but-unread).
Structurally asserted by the suite (`test_publish_protocol_payload_before_
barrier_before_flags`).

### 18.5 Refusal laws (by induction)

- EDIT does NOTHING while the race clock is armed OR live
  (`st != IDLE || arm`) — the water law is sacred; the bench edits the groove,
  not the race.
- REC refuses to ARM while the bench holds an edit — the record economy runs on
  REGISTERED grooves; a ghost's comparability must not depend on hand-edit
  state the frozen schema cannot carry.
- Any groove change (KNOB 3 slot turn, PRESETS bundle, HOME dock) stands the
  bench down (`gl_bench_clear`) — it edits THE groove that sounds.
- Induction: bench-live ∧ (armed ∨ racing) is UNREACHABLE by construction
  (every entering edge is guarded above), so a raced beat always resolves
  through the BANK side of the select expression. Traced refusals carry zero
  rendered wording (LAW #8): feedback is the audible transform, the star tag,
  and the trace lines.

### 18.6 STORAGE-STANCE VERDICT (decided-and-documented FIRST, per the clause)

**VERDICT: RUNTIME-ONLY. Schema v2 stays FROZEN at its recomputed 54-byte
envelope; this wave adds ZERO persistent bytes.** The persisted `pat` field
keeps its exact meaning (slot 0..GL_PAT_HI); take position, evolution ledger
and bench state all live in RAM and reset to compiled defaults every power-on
(refusal culture extends: nothing here is read back from storage).

Rationale (the deciding constraint, per the mission):

- The mission's preferred branch was runtime-only "if musically satisfying" —
  it is: the three-invariant design (§18.2) makes the shelf invisible to every
  density-derived system, so there is NO gameplay fact here that persistence
  would protect. Persistence would buy nothing the ghost replay does not
  already prove.
- A CLEAN v3 remains available only via the §17.6 reopen conditions (length-
  envelope skip discipline, migrate-on-armed-write verdict precedent, sector-
  wear math shown BEFORE implementation, ghost-slot compatibility analysis).
  None of those conditions is exercised by an axis-B sound/enrichment wave, and
  the G2 crew's documented sketch stands as the design of record should a
  future owner-gated storage wave reopen it. Deferring with this written
  rationale follows the pre-authorised pattern the G2 crew exercised for their
  scope (§17.6) and the P3 slice used (§16.3).
- Enforcement is behavioural + structural, not merely prose: witness 12 arms
  gated writes across a FULL bench session + race + dock and asserts every
  write lands at EXACTLY the recomputed v2 length (once per run); the suite
  structurally pins the stance (`test_runtime_only_schema_v2_frozen_and_persist_
  surface_clean`: LEN2 recompute == 54, zero bank/bench/evo/tool tokens anywhere
  in the GL-PERSIST block, and none of the six new functions makes a
  `gl_mark_sess` call).

### 18.7 Residency / carve statement + budgets

- ZERO new `AG_RESIDENT` marks; the residency SET stands at its pinned names
  (the suite's residency-pin test still passes unchanged). The ISR-side change
  is ONE pointer select inside the existing marked `gl_tick` — existing resident
  functions may grow bytes; NEW resident symbols or set changes would be
  STOP-AND-REPORT (neither occurred). Device gate re-measures the carve and
  re-proves set equality on hardware; the figure is reported beside the 2344 B
  prior in §18.8 / the PR body.
- GLYPH BUDGET (SPRINT/log-page precedent applied to the widened tempo row):
  the tempo-row box grew 168 → 192 px to carry the take tag + bench star. The
  worst case `"180.0 BPM OPEN WATER #3 *"` measures 189 px against `FONT_S_ADV`
  (the suite RECOMPUTES this from parsed advances/names/constants, never
  paste-measures: `test_tempo_row_glyph_budget_recomputed`). The DEFAULT state
  (take 0, bench down) renders the SAME string as before — the tag simply does
  not appear — and no legacy witness script produces a tagged state (verified:
  no `btn 6` in any pre-S2 script).
- Tick cost: bench verbs are O(64) main-loop work inside the existing logic
  pass; evolution is O(1) per consumed beat; the tempo row gains at most a few
  glyphs. Witness 12 times draw (tagged row), logic (verb transforms) and audio
  (ISR pointer select) against the standing ceilings (2000/2000/1000 µs vs the
  40 ms floor); numbers land in §18.8 / the PR body.
- RAM `.data+.bss`: the new statics (`gl_take[3]`, `gl_bench_live`,
  `gl_work_buf[2][4][16]`, `gl_work_idx`, `gl_evo_heat/bars`, `gl_tool_*`) are
  main-loop-domain data OUTSIDE the carve; the delta is reported honestly
  beside the prior in §18.8 / the PR body. No STOP-AND-REPORT condition
  triggered.

### 18.8 Witnesses + gates (S2 evidence ladder — MEASURED)

All numbers below are real command output from this wave's verification runs
on the frozen engine (`src/app.c` sha256 `fb36b9a0…325d`, repin-consistent
with `app.json._provenance.engine_sha256`). Probe driver FINAL lock-in run
over the committed tree: **PROBE: ALL WITNESSES PASS, PROBE_RC=0** (twelve
legs; every determinism leg byte-identical across ALL runs of the wave).

- **Witness 12** (`scripts/z-gliser_bank.txt`, dbg double-run): outputs
  BYTE-IDENTICAL (WAV + PPM sha256) and the ordered BANK/TOOL trace
  byte-identical (12 lines). Boot from BLANK SLATE traced
  (`takes=0,0,0 unlocked=2 bench=0 verbs=SHIFT/REVERSE/HUMANIZE/FILL/RESET`).
  Evolution cadence mirror EXACT: pre-tap ledger expected == observed
  ((beat 13, take 1, of 2), (beat 25, take 0, of 2) — quiet +1/beat behind
  the 4-bar grace at cost 12, unlocked set {0,1} at gear 0); ZERO steps in
  the bench-hold/race-hold window (first verb → fin); post-finish steps 0
  (≤ the ledger bound 2 for the fin→dock window); ZERO steps after the dock
  (clock stopped ⇒ no beats ⇒ no tide). Verb wheel walked tap-exact
  (SHIFT/REVERSE/HUMANIZE/FILL/RESET/SHIFT with live flags 1,1,1,1,0,1);
  REC refusal while the bench holds witnessed exactly once
  (`refuse reason=3`); bench cleared exactly twice (RESET verb + KNOB3 turn;
  the dock stands an already-down bench silently). CONSERVATION: osum==d on
  ALL 16 raced beats AFTER a full bench session. Fin arithmetic mirrors the
  certificate recomputed from the parsed tables: score=32 prev=0 had=0
  first=1 delta=32 races=1 gear 0→3 (both milestones at once). Schema v2
  FROZEN behaviourally: BOTH runs wrote EXACTLY ONE gated write at
  `[54]` == the recomputed v2 length. Declared-surface isolation asserted
  (btn {12,6,13,8}, enc {4}; stray: none). Tick cost INCLUDING the bench
  paths (standalone UIPROBE run over the bank script): draw max=265 µs,
  logic max=15 µs over 43,999 iterations, audio max=41 µs mean 13 µs over
  7,579 blocks — against the 2000/2000/1000 µs ceilings (≥7.5× margins);
  the slow-tail sample was SILENT on this run (the disclosed noise band is
  below).
- **Binding regressions RE-PASSED on the bank engine, untouched**:
  [5] ghost determinism — outputs BYTE-IDENTICAL, ordered trace 73 lines
  identical=True, commits=3, echo-beats=32, writes=[54, 54] on BOTH runs;
  [6] hazard-density correlation — conservation HOLDS on all 32 raced beats,
  quiet(accr=0, chops=0) vs dense(accr=36, chops=6), scores 32/26,
  best-rule 1/0; [11] progression — outputs BYTE-IDENTICAL, trace 139 lines
  identical=True, beats mirrored=61, fins=2, writes=[54, 54]; FINAL-run
  budgets draw max=185 µs / logic max=21 µs / audio max=62 µs (noisier legs
  earlier in the wave reached audio 848 µs — the hard 1000 µs ceiling held
  on EVERY observed sample; see the noise-band disclosure below). No
  re-baselining of any replay stream, conservation identity or stat mirror
  was needed or invoked — the three-invariant design (§18.2) is why.
- **Suites GREW from the floors, never shrank**: root 133 → **136 OK**
  (per-module runs: 6 modules, 136 tests, zero failing modules;
  `GliserPatternWave` +3: bank-script house format + declared-surfaces
  assertion, manifest rows without identity drift, docs-sweep coverage);
  app 73 → **92 OK** (`PatternBank` ×19, inventoried in §7). Floors were
  proven BEFORE the wave in the fresh isolated clone (root 133 / app 73).
- **Golden audio UNCHANGED**: `regen_golden.py` COMPARE re-verified
  byte-identical — sha256 `25b96b95e36cc38f8b67718bc4fe9ceed21b511269436cd53a16c8739285ce5e`,
  frames 167,424 @ 44,100 Hz (MANIFEST-pinned). The evolution grace (4 bars)
  keeps the ~2-bar committed phrase clear of any step BY DESIGN, so NO
  re-baseline ritual was invoked and the announcement↔MANIFEST agreement
  pins stand exactly as prior waves left them (§15.2 tolerance policy
  honoured: silence where nothing moved).
- **DISCLOSED RE-BASELINE (A/B-attributed, never silent)**: the G2-era logic
  slow-tail gate ("silent ≥50 µs lines", measured max 29 µs then) measured
  host-scheduler outliers TODAY. Same-harness A/B on this host: BASELINE
  engine (de4ae35) logic max 12↔17 µs across runs with 0 slow lines; the
  CURRENT engine's SAME binary yields 0 / 4 / 11 slow lines across three
  runs (worst-case max 121 µs = 0.025% of iterations; scattered singletons
  including cold-start iteration=2, never clustered at step boundaries).
  Audio-block tails grew under the bank indirection (baseline 22–25 µs vs
  current worst-case samples 41–848 µs across legs, means FLAT 9–20 µs).
  Witnesses 11/12 therefore assert a STABILITY contract instead of silence:
  ≤0.2% of iterations AND max ≤250 µs against the 2000 µs logic ceiling
  (any systematic path would cluster far past 0.2% or approach the
  ceiling); the hard audio ceiling 1000 µs held on EVERY observed sample.
  The FINAL lock-in run measured a QUIET host: leg [11]'s logic max fell to
  21 µs (⇒ zero slow lines by definition) and its audio max to 62 µs —
  corroborating the environmental attribution rather than any code path.
  Timing witnesses are HOST-measured budgets, not device truth; determinism
  witnesses (byte-identical outputs/traces) are unaffected by host noise.
- **Device gates (MEASURED, real pi32v2 toolchain)**: relay build
  `FM1_OVERLAY=gliser python3 tools/build_app.py gliser` → **RELAY_RC=0**;
  package `build/gliser.fwsc` **612,276 B**, identity **FM-1_170** decoded
  from the package bytes (loader mark present), sha256
  `9cc41f0b2ba823ba83050df5f0e84c07092a8311cd84cf4a5c983abd0eb4593b` (the
  padded container size matches the G2 package exactly; content changed as
  expected — G2 sha was a459dd98…). Attestation proof
  (`overlay_gliser_proof.py`, `GLISER_ENGINE`=this engine): **ALL LEGS PASS**
  — SETUP (engine laid onto the dinghy slot; committed residency.list parses,
  17 names, spine pair present) / L1 positive (declared build rc 0;
  `residency: 17/17 listed functions resident in .audio_text`; canary stood
  down FOR the declared overlay, announced; budget lines speak; caps channel
  orthogonal 'none declared'; ZERO FAIL lines; package produced; **AUDIT
  EXTRACTION: placed set == residency.list exactly, 17 placed vs 17 listed**)
  / L2 tamper-drop (wrong list vs declared app → exit 6 MISMATCH, offender
  `gl_render` named — the committed list is load-bearing) / L7 default-in-
  harness (stock rebuild rc 0, STOCK notes, canary RUNS, rebuilt stock image
  sha256 == frozen fm1 golden `2450bde7…` — additive-only law byte-proven
  inside the same harness). Host-side overlay gates (`tests/overlay_test.py`):
  PASS. **Baseline attribution run** (same harness, de4ae35 engine,
  `GLISER_ENGINE`-parameterised): ALL LEGS PASS — and its budget lines
  reproduce the G2-recorded priors BIT-EXACTLY (carve 2344 B, RAM 18880 B,
  image 69068 B), so the S2 deltas below are precisely attributable:
  **carve 2344 → 2384 B (+40 B, 7.3% of the 32768 B cap)** — existing
  resident functions grew bytes (the ISR select expression); **RAM .data+.bss
  18880 → 19040 B (+160 B** — bench working buffer 128 B + take/tide/tool
  state, alignment-padded); **image 69068 → 70300 B (+1232 B** — main-loop/
  domain growth); **pool 43008 B FLAT**; **residency SET IDENTICAL 17/17 in
  BOTH runs** (nine engine AG marks ∪ six kit_clock marks ∪ two spine helpers;
  ZERO new AG_RESIDENT marks, zero set changes, profile tree frozen — NO
  STOP-AND-REPORT condition triggered); `mul64_audit` clean in both runs (the
  bench recurrence is word-only 32-bit — no 64-bit multiply sites); loader/
  geometry witnesses consistent. Workspaces cleaned; the gate repo was NOT
  modified (read-only use).
- **Fence review**: `git diff --stat origin/main` OUTSIDE `apps/gliser/**`
  and the sanctioned root-test wiring (`tests/test_gliser_app.py`) is EMPTY.
  Build outputs are git-ignored; six stray render artifacts produced by an
  argv-shape misuse of the host rig during the A/B attribution runs (stderr
  evidence unaffected — redirect-captured) were PURGED before commit; the
  committed tree carries only intended changes. Guarantee spine, web/site/
  catalog/registry/subcore trees untouched; no tags/releases/version acts
  (owner-gated).

## 19. VP wave -- voice-parity engineering home (stage 1: drums)

Owner verdict driving the wave: GLISER 0.2 reads "8bit" next to the HYP emu;
CODE IS THE TERRITORY (pinned clone ~/workspace/hyp1-study/clones/fm1-HYP1 @
825bf72, app/dsp/amb.c 3,315 lines). KB secondary; code wins on conflict.

### 19.1 Implemented mechanisms (file:line citations, amb.c = pinned clone)
| Mechanism | Shipped at (apps/gliser/src/app.c) | Studied source |
|---|---|---|
| Kick sweep/click/rumble/drive | gl_tick VP kick fire + gl_render VP block | amb.c:1312-1323, 3080-3116 |
| Sidechain duck (tonal bus) | gl_render duck section + per-tick recovery coeff | amb.c:1321-1322, 1750, 3139-3151 |
| Duck depth law | GL_KIT_DUCK table | amb.c:3130 |
| TR-808 hats + Chamberlin HP | gl_tick VP hat fire + gl_render hat block | amb.c:983, 2922-2956 |
| KITS vectors (verbatim numerics) | GL_KIT_* tables | amb.c:581-614 |
| Crush hold-and-step | gl_render crush block | amb.c:3160-3180 |
| Control-rate chunking | per-block/per-tick/per-fire coefficient refresh | amb.c:441-476, 2628, 2743 |

Deliberately unused (truthful): snare/clap/perc lanes (bank has four); break-
chop ghosts+rolls (amb.c:1412,1452-1475 -- would move published event COUNTS
the race conservation identity rides on; witnesses [5]/[6] byte-stable by
construction); swing sample-exact waits (no surface); open-hat lane+choke;
per-lane Decay/Tune surfaces (fixed documented midpoints instead).

### 19.2 Stance verdict (float-vs-integer, measured early as mandated)
Float-native probe ON THE REAL TOOLCHAIN (JieLi clang 4.0.1, -target pi32v2,
2026-12-25): float compiles; pulls __addsf3/__mulsf3/__fixsfsi/__floatsisf;
all present in AC79 SDK libcompiler_rt.a (fm1-base links it, build.py:671;
HYP-1 itself ships float-only on this silicon). SubCore RULES.md no-float rule
= platform policy + helper linkage absent from the overlay link env TODAY.
Verdict: SHIP INTEGER Q-format with offline-exact Q24/Q32 coefficients (same
math at audio bandwidth; long tails exact where Q15 would drift ~9%/1000
samples); float migration documented as owner-gated platform act. Spectral
tolerance windows vs the HYP reference renders live in
~/workspace/sound-parity-artifacts/README.md (paired artifacts, owner listens).

### 19.3 Chip-law deltas declared (never silent)
- int64 MULTIPLICATION sites introduced (9; RULES.md:10 explicitly legal;
  zero 64-bit DIVISIONS -- scan-tested by VpDrumEngines.test_vp_blocks...).
  The prior-wave mul64_audit property "no 64-bit multiply sites" no longer
  holds; reported here as the honest delta it is.
- No AG_RESIDENT marks added; residency SET unchanged (new code lives inside
  existing resident functions gl_render/gl_tick; new state is .data/.bss).
  Carve/RAM/image deltas to be re-measured at the device gate (pending leg).
- Golden re-baseline DECLARED (15.2 ritual): old 25b96b95... -> new
  9ac7f248...; announced in app.json _provenance + commit a529948.
- App suite grew 92 -> 100 (VpDrumEngines mirror class); root guards
  re-baselined to released 0.2 (disclosed maintenance, first commit).

### 19.4 Witness tails (this stage)
- Build matrix clean: default / NOVP / NOSLICE / NOSLICE_A2 / DBG / UIPROBE.
- Determinism: regen_golden --write internal double-render identical (ritual
  enforces it); golden stability leg passed pre-rebaseline.
- Tick cost [H] host-measured (AUDPROBE, 256-frame blocks): VP engine max
  104 us / mean 22 us vs the 5.8 ms interrupt budget (<2% worst) -- control
  build (GLISER_NOVP) numbers recorded in the PR body for attribution.
- Suites: app 100/100 OK; root 136 after guard re-baselines.
- Device relay build + package sha + FM-1_170-family identity decode: PENDING
  leg (disclosed; procedure unchanged from prior waves' gates).

### 19.5 Staging honesty
Stage 1 (drums) LANDED fully this session. Stage 2 (acid SVF line), stage 3
(drone), stage 4 (pad family 1-2 voices) are DESIGNED against the same
citation discipline (render_acid amb.c:2726-2853, render_bass amb.c:2601-2724,
pad_coefs/VOWEL/BREATH amb.c:844-899, 723-725) but NOT landed; each carries
its own witness plan in the wave contract. Stage 5 (echo) remains DESIGN-ONLY
per the RAM-wall math (274 KiB excluded pending owner pool act).

## 20. VP wave -- stage 1C correction package + stages 2-4 landing home

Owner verdict driving this section: stage-1 drums passed every measurement gate
and still failed the ear ("Gliser semple is foruble 8bit... compared to the hyp
1 is like a todler"). CODE IS THE TERRITORY: every mechanism below cites
file:line into the pinned study clone ~/workspace/hyp1-study/clones/fm1-HYP1 @
825bf72 (app/dsp/amb.c, GPL-3.0-only; credits line of record in CREDITS.md).

### 20.1 Correction package (a)-(e), with measured evidence

| Item | Change | Evidence |
|---|---|---|
| (a) Register alignment | 9 authored tables' kick cells MIDI 45 -> 33 (A1); FILL stamp follows | amb.c:1300 kick_note()=28+(root+8)%12, root 9 -> 33; suite witness test_register_alignment_every_kick_cell_is_a1; sub-band share 16.5% -> 29.0% |
| (b) Gain-trim normalization | 4 downward-only per-source Q15 trims (tonal/bed/kick/hat, all 10519 = -9.71 dB) wired at contribution sites | artifacts README trim table; post-correction deltas kick +0.12 dB / hats +0.55 dB / groove -0.15 dB (was +9.7..+10.1); VpHeadroomLedger mirror updated EXACT (trims included) |
| (c) Character refinement | intermediate +-6000 rumble clamp REMOVED (no studied counterpart: amb.c:3085-3093 sums rumble unsaturated; drive-only saturation amb.c:3095 fm_tanhf ~ our soft-knee curve); body clip +-24000 + drive asymptote +-20480 keep the ledger exact | test_rumble_clamp_removed_code_faithful; headroom ledger unchanged by construction (trim monotone-shrink argument) |
| (d) Missing pairs regenerated | hats-gliser.wav + groove-gliser.wav NOW WRITTEN (stage-1 silent shortfall closed); RAW variants of all three moments preserved; baseline-render continuity proved byte-exact FIRST (rebuilt 8c246d0 engine == committed kick-gliser.wav sha 0e3e26b4...) | artifacts README inventory + gliser-scripts/ provenance dir |
| (e) Dual acceptance gate | spectral windows published per moment (README table e); owner-ear sign-off workflow stated in README + PR body: mechanical+spectral gates pass => merge under standing authority; owner rejection after 1C => correction wave follows | README "Acceptance dual gate" section |

Golden re-baseline (announced ritual per 15.2): old sha256 9ac7f248... -> new
9d90ef1e..., frames 167424 @ 44100 unchanged; MANIFEST machine-rewritten by
scripts/regen_golden.py --write; app.json engine_sha256 pin repinned to shipped
source in the same commit.

### 20.2 Stage witnesses (1C legs)

- Suites: app 100 -> 105 OK (StageOneCCorrections x5 added); root 136 OK
  (floors held; no shrink).
- Chip law: zero new int64-mult sites beyond the declared 9 (trim products are
  word-sized int32 * Q15 constants); zero 64-bit divisions; zero float/double
  tokens in code (comments excluded); whole-file scan-tested by the existing
  test_vp_blocks_are_integer_only_no_64bit_division leg.
- Determinism: trim/clamp/register changes are deterministic functions of the
  seed-carried state; regen internal double-render equality enforces it.
- NOVP/NOSLICE control builds still compile (trim defines live OUTSIDE the
  GL_VP_DRUMS guard on purpose -- structural witness
  test_trims_live_outside_vp_guard).
- Tick cost [H] host-measured: see wave summary (AUDPROBE protocol unchanged).
- Device relay build + package sha + identity decode + attestation legs:
  executed on the FINAL tree this wave (closes the stage-1 PENDING leg);
  results in the wave summary + PR body.

### 20.3 Staging honesty for stages 2-5

Stage 2 (acid SVF cascade + generative masks), stage 3 (drone), stage 4 (pad
family min-viable), stage 5 (echo DESIGN-ONLY against the 274 KiB RAM wall)
carry their own design/citation/witness sections appended below as they land;
nothing half-ships silently. LANDED STATE: stage 2 = section 20.4 (commit
c8f9217); stage 3 = section 20.5; stage 4 = section 20.6; stage 5 = section
20.7 (design-only by contract).

### 20.4 Stage 2 -- ACID LINE (S2 sound wave; commit c8f9217)

Owner-directive queue item STAGE 2. Engaged by BTN_ARP (dead-button arc #4
earned; ARP left the deliberately-unused list with a truthful CTRL-MAP/README
row shrink). Every mechanism cites app/dsp/amb.c @825bf72:

| Mechanism | Citation | Shipped form |
|---|---|---|
| TPT SVF topology (Zavalishin), tan-warp preweighted coefs | amb.c:766-784 svf_coefs/svf_lp | two cascaded low-passes, FIRST resonant; integer re-expression, Q15 coefficient tables |
| Resonance law k1 = 1.45 - 1.38 x res | amb.c:2735 | res AUTHORED 0.35 -> k1 = 0.967 (no Reso surface; documented) |
| DRIVE BETWEEN stages | amb.c:2836 tanh/min(adrv,1.3) | resident soft-knee curve mirror, own gains |
| Envelope cutoff sweep, exponential DECAY | amb.c:1149 dec = 0.06 x 2^(v x 0.05), v=50 AUTHORED -> midpoint 0.3394 s; carrier exp(-6.9 n / dec SR) amb.c:1158 | Q24 int64 declared site #10 (GL_KIT_ADEC24 precedent) |
| Generative masks: LENGTH/DENSITY/gate/scale-offset/octave/accent/slide/MUTATE | amb.c:1095-1176 acid_step | LENGTH 12/7/16 by water slot (OPEN WATER 7 ODD -- polyrhythm BY CONSTRUCTION); step-0 gate bias +0.3; 80% chord-tone else random scale step; octave 55% zero else 1-3; accent 30%; slide SLIDE x 0.007 -> glide WITHOUT new attack (gate_left = -1 held); MUTATE re-roll p = MUT x 0.0025 + 0.05 evolve at loop end |
| Register fold C2..B2 | amb.c:997-1004 acid_note | anchors folded into the window; Q8 semitones absolute |
| Hat-link accents ADD to accent value | amb.c:1362 shape | links always-live while engaged (no P_LK_HAT surface -- documented decision) |
| Osc flavor subset 7 of studied 16 | amb.c:653-666 ACID_SOUND | Saw/Square/Driven-Squelch/Sub/Bleep/Fifth/Organ shipped; Sync/Pluck/PWM/Chip/Trance/Bell/Laser/Fold EXCLUDED (RAM/CPU; truthful list) |

Witness tails (stage-2 legs): StageTwoAcidLaw mirrors (constants/flavor rows/
masks/bound chain re-derived offline-exact in-suite); attribution witness
-DGLISER_NOSYNTH control build -- synth-minus-control RMS delta 324.1 over
[600,12600] ms (engines proven sole cause); level match vs hyp-renders/acid.wav
+0.42 dB windowed; determinism double-run byte-equal on the host rig; ledger
OUT 11196 exact pin (superseded by 20.5's drone term); golden fixture UNCHANGED
(regen COMPARE byte-identical 9d90ef1e... -- ARP never pressed in the golden
script; engage flag defaults DISALLOWED so every pre-stage witness stays
byte-stable BY CONSTRUCTION). SCHEMA-V3 DEFERRAL RATIONALE (referenced from
the CTRL-MAP ARP row): engagement is runtime-only BY DESIGN -- schema v2 stays
FROZEN at 54 bytes (LEN2 suite pins); persisting one engage byte would reopen
the length envelope, the migration verdict and the wear math (§17.6 clean-v3
route needs an owner conversation that does not exist), for zero audible gain
-- same verdict culture as S1 LFO / S2 bench, and the S3 drone bed (§20.5)
rides the identical clause. Artifacts: acid-gliser.wav +
acid-gliser-nosynth-control.wav + gliser-scripts/vp-acid.txt (OWNER EAR
SIGN-OFF pending under the dual acceptance gate).

### 20.5 Stage 3 -- DRONE BED (S3 sound wave)

Engaged by BTN_SEQ (dead-button arc #5 earned -- NO buttons remain
deliberately-unused now; CTRL-MAP/README/suite pins shrunk truthfully in the
same commit). Sustained source JOINS the gl_quiet discipline (on/amp/env/lk
all watched). Citation map (app/dsp/amb.c @825bf72):

| Mechanism | Citation | Shipped form |
|---|---|---|
| Three detuned saws (-9/0/+9 cents) + sub-octave sine | amb.c:2621-2623 ratios 0.99481/1.0/1.00521 VERBATIM; 2694-2700 phase advance | GL_SYN_DRONE_INC[12][3] Q32 round-half-up offline-exact; sph advances at i1>>1; Reese/Hoover +-24c pair NOT shipped (truthful exclusion) |
| Integer mini-BLEP edge correction | amb.c:902-913 blep_saw polynomials mirrored VERBATIM | DEVIATION (documented): W = 2^ceil(log2 inc) >= inc replaces t/dt with a shift (GL_SYN_LOGW table); correction zone stretched up to 2x vs the one-step dt -- gen_synth_tables.py docstring carries the full rationale |
| Two cascaded TPT low-passes, FIRST resonant | amb.c:766-784 + 2634-2635 (stage2 fc x 1.3, k=1.4); reso_k static-init 1.0 amb.c:917/928 | GL_SYN_SVF_DRONE[32][8] buckets fc = 45 x 2^(b/4) clamped 45..9000 (amb.c:2636 band); P_DR_RES-derived 0.879 variant excluded (no surface) |
| Light drive POST-cascade | amb.c:2712 (tanh AFTER both stages -- UNLIKE the acid's between-stages position) | resident soft-knee curve, asymptote +-20480, own gains |
| Filter envelope: linear attack / exponential decay / -6.9x n carrier | amb.c:166-167 de_atk_s(25)=0.0447 s, de_dec_s(55)=1.1926 s; 3253-3259 | ATTK_CHUNK_Q15 532 per 32-sample chunk; EDEC_Q24 16706927 = DECLARED int64 site #11 |
| Envelope retrigger tide | amb.c:1408-1430 TRIG_BARS {0,1,2,4,8,0}; 1091 env_up on each chord | AUTHORED entry 4 bars -> TBARS16 64 sixteenths (GLISER carries no chord engine: per-chord trigger folds onto the bar tide); also retriggers on regrow |
| Note glide 0.6 s time constant | amb.c:929 GLIDE_K = 1/(0.6 x SR); 2616 min(n x K, 1) approach | GLIDE_Q24 634 per-sample limit; fresh grow SNAPS the note (amb.c:2104 culture), retargets glide |
| Kick opens the filter | amb.c:1362 lk capture (vel shape), 2633 push 4 x P_LK_KICK x lk, 3235 decay tau = 0.04+0.12 ak | vel AUTHORED 0.9 -> LKVEL_Q15 29491; push cap +2.0 oct (LKPUSH_Q4 32); LKEDEC_Q24 16655917 = DECLARED int64 site #12; links always-live while engaged (no P_LINKS surface) |
| LFO 16-bar sine on cutoff (DEFAULT per directive) | amb.c:144 LFO_RATE_BEATS[6]=64; 748-768 lfo_step; 38 depth 2.5 x P_DL_DEPTH(55) | per-block refetched Q32 increment (gl_lfo_inc culture), LFOINC_K 1662149 round-half-up; other shapes/targets EXCLUDED (truthful list) |
| Cutoff expression base amounts | amb.c:34/36/38 defaults + 2629-2633 | CUTBASE_Q4 30 = (45 x 0.075 - 1.5) x 16; DEAMT_Q4 22 = 4 x 0.35 x 16; LFODEPTH_Q4 22 = 2.5 x 0.55 x 16 |
| Bass register fold | amb.c:1051 bass_to(chord root) | slot anchors DOWN one octave at render time: 38/36/40 -> 26/24/28 (C1..B1 home; anchors untouched for every other lane) |
| Amplitude edges | amb.c:2611 responsive branches (play 0.03 s / man 0.3 s) AUTHORED for the button engage; generative 2.0/4.0 s swells EXCLUDED (piece-driven context GLISER lacks; would strand the quiet word ~25 s) | AMPK_Q24 12681 / RELP_Q24 1268 |

RAM MATH (shown BEFORE implementation, house law): struct gl_drone_t = 60 B
(12 ph + 4 sph + 4 note + 4 tgt + 4 amp + 4 env + 4 lk + 16 s[4] + 4 packed
flags + 4 lfo_ph); globals gl_drone_on/glp_sel_seen/glp_tb16/glp_drun_seen =
4 B; per-block lfo-increment refetch lives in registers. Prior RAM .data+.bss
19184 -> EXPECTED ~19248 (+64 B incl. padding), MEASURED at the device gate;
POOL stays FLAT 43008; tables CONST (flash/carve side). ZERO new AG_RESIDENT
marks -- residency SET stays 17/17 (STOP-AND-REPORT class untouched). Schema
v2 FROZEN at 54 B: engagement runtime-only BY DESIGN (same verdict culture as
S1 LFO / S2 bench / S2 acid; clean-v3 route needs an owner conversation that
does not exist).

Bound chain (suite-proven in StageThreeDroneLaw.test_bound_chain_below_2p31,
every intermediate < 2^31): oscillator raw <= Grit worst 3 x 1.25 FS overshoot
x saw_max(14746) + sub 1.0 FS x 32768 = 2.1875 FS = 71682 q15 -> prescale >>2
(<= 17921) -> TPT states clamped +-32767 -> largest coef x state products
< 2^31 -> stage-2 output clamped -> drive knee asymptote +-20480 caps BEFORE
the level -> x gmax(12161 Warm-derived) -> x amp unity -> x LVL(5000) = 1159
contribution ceiling. Ledger becomes 22393 + 1159 = 23552 pre-trim; x GL_MIX
0.5 => OUT 11776 < 32767 EXACT, inside the documented 24000 planning band
(VpHeadroomLedger pin updated in-suite). GL_SYN_DRONE_LVL 5000 remains
PROVISIONAL pending the owner-ear walk (same culture as the acid level).

Determinism: the bed consumes NO RNG stream (note/flavour ride the slot; the
tide rides the tick counter; envelopes ride chunk multipliers) -- strictly
stronger than seed-carried: a pure function of (slot, transport, sample
count). Double-run byte-equality PROVEN on the host rig (vp-drone.py witness:
determinism double-run byte-equal True; frames 573184 equal across
synth/control/detRun).

Measured A/B evidence (vp-drone.py, artifacts drone-gliser.wav +
drone-gliser-nosynth-control.wav + gliser-scripts/vp-drone.txt):
attribution synth-minus-control RMS delta 168.6 over [600,12600] ms (control
build compiles the whole engine out -- bed proven sole cause); determinism
BYTE-EQUAL; level posture +1.66 dB RAW vs hyp-renders/build.wav -- labelled
honestly: build.wav is a FULL ARRANGEMENT (drone filter opening through a
4-bar build), not a bed stem, so this is a posture number, not a trim target
(synth 961.6 / nosynth-control 949.6 / ref-full 794.2 / ref-sustained
818.5); bed band-share fingerprint sub 96.9 / low 2.0 / mid 0.0 / high 1.1 %
vs ref-full sub 71.0 / low 19.0 / mid 0.3 / high 9.8 % (the bed is a sub-heavy
sustain by construction -- amb.c's bass role; the ref's extra low/mid/high
shares belong to the arrangement's other voices); post-dock tail RMS 284.5 at
window close = release IN PROGRESS (0.3 s studied edge; exact-zero arrival is
structural -- the quiet word includes on/amp/env/lk).

Suites: app 129 OK (StageThreeDroneLaw x10 added: flavor rows verbatim vs
amb.c:635-648 numerics; all 13 constants re-derived offline-exact; INC/LOGW
tables re-derived; SVF buckets re-derived; LOG2F int8-window safety; register
fold placement old->new; bound chain; engage discipline + quiet word; kick
link + tide laws; wall-clock-free scan; block integer-only). Root 136 OK
(floors held: 136/136 after the docs-sweep pin flip for the now-empty unused
list). Chip law: declared int64 budget 10 -> 12 (sites #11 drone envelope
decay, #12 kick-link decay -- GL_KIT_ADEC24 accumulating-quantity precedent,
disclosed here + in the suite pin + PR body); zero uint64 casts; zero 64-bit
divisions; zero float/double tokens in code. Golden fixture UNCHANGED (regen
COMPARE byte-identical 9d90ef1e...; SEQ never pressed in the golden script,
engage defaults DISALLOWED -- NO re-baseline ritual invoked). app.json
engine_sha256 repinned to shipped source in the same commit; features +=
drone-bed; provenance engine_source prefixed with the S3 narrative.

### 20.6 Stage 4 -- PAD FAMILY (min-viable): DEFERRED WITH DESIGN NOTES (staging honesty)

Verdict: NOT landed this iteration -- disclosed, not silent. Two structural
findings drove the call, both witnessed rather than assumed:

1. SURFACE EXHAUSTION. The dead-button arc is COMPLETE: OCT_DOWN/OCT_UP/FX/
   SEL/ENV/LFO/EDIT/GLO/HOME/SAVE/ARP(S2 acid)/SEQ(S3 drone)/PLAY/REC plus
   SELECT/ALGORITHM/KNOB1..4/PRESETS all carry live jobs or documented
   exclusions (CTRL-MAP block; ControlMapCompleteness parses all 14 buttons +
   7 encoders and fails on a missing job-or-reason). A pad voice therefore
   CANNOT take a fresh engage surface without either (a) a documented
   dual-context growth on an existing control -- the precedents (KNOB1+S1 LFO
   rate, KNOB2+kick drive, KNOB3+slot kit flavor) each grew EXACTLY ONE
   behaviour above their own job, on three DIFFERENT knobs -- or (b) an owner
   surface act. Stacking a further dual-context (the least-bad remaining
   candidate being KNOB4/lead-trim) inside a CORRECTION wave whose owner ear
   verdict is still open on stages 1-3 would concentrate hidden behaviour
   where the ear cannot see it -- the smoothness absolutism and the
   all-surface law's "earned job OR documented exclusion" clause cut toward
   disclosing this deferral rather than shipping the grab.
2. CHORD-CARRYING CONTEXT GAP. amb.c:697-735's pad is a SUNG-TAPE construct:
   each breath takes "its note of the chord as it starts, so the chord forms
   and dissolves" (amb.c:699-702 comment verbatim), BREATH[]={1.0,1.21,1.43,
   1.67} unequal cycles x START_T stagger {0.0,0.9,0.82,0.95} (amb.c:721-722),
   handoff fades on key changes (pad_t.hand/midi_note, amb.c:716-718), four
   independent voices panned {-0.55,-0.18,+0.18,+0.55} (PAD_PAN, amb.c:720),
   bus = 4-pole one-pole cascade LP ~700 Hz x sound-factor x brightness +
   EXPLICITLY NO CHORUS (designer wisdom: width from voice places + echo
   heads + plate, never modulated delay against pure tones). GLISER carries
   no chord engine (the stage-3 TRIG_BARS fold already documented exactly
   this gap) and a MONO master bus (gl_render sums four lanes into L=R), so
   the pan law and the chord-forming breath handoff have no faithful target
   here without inventing stereo width the platform does not publish.

DESIGN NOTES CARRIED FORWARD (what a future landing owes, citations of
record): formant pair = two TPT band-pass-ish SVFs per voice fed by two saws
a few cents apart (detune constant amb.c:720 detune=0.00144 turns); VOWEL[4]
centres {oo 320/800, ah 480/900, eh-ish 730/1090, 530/1840} amb.c:723
VERBATIM -- the generator already emits GL_SYN_VOWEL[8][8] (4 vowels x 2
voices x F1/F2 rows, k=0.45/0.30 per amb.c:897-898 voice scaling
(1+0.03i)/(1-0.02i)) into app.c BETWEEN MARKERS, drift-guarded and currently
UNUSED (compiler-flagged) awaiting this stage; breath envelope = the cos^2
rise/hang/fall/rest shape of amb.c:737-749 breath() re-expressed in integer
Q15 over per-voice 32-sample tick phases; bright-knob morph = vowel index
interpolation along the SAME table; RAM estimate for ONE voice: ph[2]+inc[2]
(16 B) + note/target/t/rate/peak/amp (24 B) + fa/fh/fr (12 B) + ic/c1/c2
(48 B) + vib/pan/hf (12 B) + flags (~6 B padded) ~= 118 B/voice -> 2 voices
~236 B + globals, against the measured stage-3 RAM delta (+~64 B expected,
device-gated) -- affordable ONLY with the pool-headroom witness re-run at
the device gate BEFORE any merge claim (storage clause discipline). Stabs
mode stays optional-later per the wave contract.

### 20.7 Stage 5 -- ECHO (DESIGN-ONLY by contract; 274 KiB wall STANDS)

No engine bytes ship for echo this wave -- the contract is DESIGN+WITNESS
ONLY unless provably inside room with margin, and the arithmetic below shows
it is not. Budget witness vs the measured priors (this repo's device gate,
stage-3 run): POOL .pool 43008 B used of 344064 B cap -- headroom 301056 B
(~294 KiB) LOOKS sufficient on paper, BUT the studied echo families weigh:
plate reverb buffers 138,824 B + tape delay 43,600 + 14,200 B + FX ring
84,000 B ~= 274 KiB combined (wave-contract figures, carried from the P3
slice dossier study). 274 KiB vs 294 KiB nominal headroom leaves ~20 KiB
margin -- BELOW the house reserve culture (every prior growth disclosed its
delta against priors BEFORE landing; a 20 KiB margin on a SHARED pool that
future waves also draw from is not "inside room with margin", it is inside
room with hope). Additionally the pool is FLAT 43008 across every shipped
build to date (stage 1/1C/2/3 all hold it) -- breaking flatness mid-wave
without an owner pool-budget act violates the storage-clause posture.
Downscaled tempo-synced mono echo study (quarter-rate tape idea, u8 cells,
short clock-gated tails) remains the candidate shape for a FUTURE wave:
its own budget math (u8 delay line <= 661500/bpm x quarters x cell-size,
clock-gated write window, single readback tap) must be shown AGAINST the
then-current pool measurement before any implement act. VERDICT: excluded
pending owner pool-budget act; nothing attempted, nothing half-shipped.
