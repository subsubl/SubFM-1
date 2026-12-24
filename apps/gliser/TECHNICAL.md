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
buttons + 7 encoders lacks a job or an explicit why-not. Intentionally unused:
LFO, EDIT, SAVE, ARP, SEQ, REC (each with reason in the block — no editor, no
arpeggiator, no sequencer editing, and no storage in this wave, so those
buttons would promise what does not exist). MIDI-IN CC / pitch-bend: excluded
this wave (documented in-block). SMK-37 velocity/pads/wheels: inherited by the
platform layer, unused under `boards=[fm1]`.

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

- `apps/gliser/tests/test_gliser.py` (16 tests, house unittest idiom):
  generator drift guards (`--check` ×2), independent exact-rational mirrors of
  GL_INC/GL_SIN, sprite packing sanity, **R3 scan** (forbidden entropy tokens
  inside the AUDIO-PATH marker region), **R5 scan** (zero storage calls),
  CTRL-MAP completeness + why-not parsing, coupling-math mirrors (busy
  threshold separates the density ladder; weight saturation; clamp
  conservation invariant), glide/dip dynamics mirrors.
- `scripts/hello.txt` — host acceptance matrix (boot → PLAY → beats → shots →
  keys → end). `scripts/z-gliser_probe.txt`
  + `scripts/probe_gliser.py` — the coupled-core probe: double-run
  byte-equality (WAV + PPM sha256) + worst-case tick cost (UIPROBE build).
- Root-suite wiring: RepoB root discovery stays green (113 baseline grows via
  the root-level manifest test added in this wave; the app suite runs via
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

## 10. Persistence decision (R5)

**The POC ships WITHOUT saves.** Zero storage calls in `app.c` (scan-tested).
Why: (a) the coupled-minimum proof needs none — game state is RAM-only by
design, exactly the studied DT pattern; (b) erase/save gating routes through
the guarantee spine's silence-gate paths (`ag_erase_gate_wait` etc.), and
exercising that machinery is a separate, riskier wave; (c) a SAVE button that
promised persistence would be a lie. If a later wave adds storage, it routes
through the existing gates — obligation recorded here, not implemented here.

## 11. Risk register dispositions (R1–R5)

| # | Risk | Disposition |
|---|------|-------------|
| R1 | unbounded per-tick draw work | **IMPLEMENTED**: dirty flags + 40 ms floor + bounded canvas ops + measured worst-case tick cost (UIPROBE build; §4). |
| R2 | walk-phase wall-clock drift / MIDI-lock [E] | **OUT OF SCOPE, handled by construction**: state advance is tick-domain exclusively (§6); no wall-clock×BPM walk phase exists. |
| R3 | RNG feeds audio | **IMPLEMENTED**: zero RNG anywhere (const tables only); AUDIO-PATH marker-region scan test forbids entropy tokens; determinism double-run is the behavioural witness (§7). |
| R4 | no priority inheritance / ISR size assumption | **INHERITED**: ISR-side additions are O(1) publish (bucket fill + index bump) inside the existing kit_clock cadence; all game logic main-loop; mirrors SubCore P1–P4 encoding; transplant inherits the assumption (survey §7(iv)). |
| R5 | erase gating | **MOOT BY DESIGN**: zero storage calls (§10); spine gates never exercised; future-storage obligation recorded. |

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
