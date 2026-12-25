# GLISER Sound System — credits & lineage

## Originality statement

The GLISER engine (`src/app.c`), the boat sprite art, the activity-ring
coupling, the renderer and all documentation in this directory are ORIGINAL
work written for the GO-B prototype wave (2026-12-24, Prometheus lab). No
code, art data or table values were taken from, or substantially paraphrased
from, any studied fork — Dungeon-Tracker, Felucca, GhoulBox, Surf-Sloop or
any other catalogued FM-1 firmware. The studied repositories served as STUDY
material only: patterns were read, understood and re-implemented from
principles. Consequently no third-party licence obligation attaches to any
file here beyond this repo's own GPL-3.0-only terms.

## Lineage note (patterns consulted, code not copied)

- Coupling pattern (fixed-size ring, ISR publishes per-sixteenth activity
  buckets, consumer clamps "far behind: latest only", RAM-only game state):
  studied from `~/workspace/fm1-scene-survey/DT-DEEP-STUDY.md` §1 (Dungeon
  Tracker dossier) and re-expressed as GLISER's own `glq_*` ring.
- Density-fed difficulty (G1 race modes): chop/whitewater events weighted by
  the musical-activity buckets the engine already publishes — "a denser
  passage is harder water" — studied from the same dossier's Q8 activity-weight
  coupling and re-expressed as GLISER's own regatta law (`gl_race_step`,
  original thresholds). Zero code taken from any studied fork.
- Ghost-replay discipline (G1): best-run records store the runner's INPUT
  stream, and trajectories reconstruct through the same consumption arithmetic
  (tick domain only, no wall clock in the replay path) — original design for
  this wave; the §1 fixed-ring study is what makes reconstruction exact by
  construction. The ghost echo sprite is an authored ASCII reduction of the
  runner art through the same offline-generator discipline (§5 above).
- Modulation pattern (S1 sound wave): the free-running LFO phase accumulator
  whose sine scales a pitch offset (`vib_ph` + mod-wheel vibrato in SubCore's
  own reference engine `firmware/src/dinghy.c`, Dinghy/OberVave lineage —
  credits below) was STUDIED as the shape of phase-modulation vibrato and
  re-expressed as GLISER's own shared-LFO design: rate rides the kit tempo at
  two cycles per beat (dinghy uses a fixed 5.5 Hz), depth is proportional to
  each note's phase step (constant ~±53 cents at every pitch; dinghy uses a
  fixed ±½-seitone wheel scale), one accumulator drives TWO destinations
  (lead vibrato + downward-only master tremolo), tick-domain deterministic.
  Zero code taken from dinghy.c — the citation is the pattern, per the
  attribution law.
- Sprite discipline (authored ASCII → packed bit-table, offline generator with
  drift guard): studied from the same dossier §5 and implemented as
  `scripts/gen_sprite.py`.
- HYP-flavour sound slice (P3 wave): the noise-grain bed (colour families,
  kick-pump ducking principle) and the bar-edge chord drift (harmonic motion
  under a static drum floor; minimum-motion voice-leading adapted to mono
  lanes) were STUDIED from the fm1-HYP1 dissection
  (`~/workspace/hyp1-study/HYP1-KB.md` sections 2.5/2.6/2.8 +
  `P3-INTEGRATION-BLUEPRINT.md` path A) and re-implemented as ORIGINAL
  integer code: our own recurrences/seeds, our own offset/interval tables,
  our own bounds proofs. NO code, no table values and no algorithm text was
  copied from fm1-HYP1 (GPL-3.0-only) or any clone — so no derivation duties
  attach; the studied lineage is credited anyway per the owner's clone order:
  *"A RedtailWorks fork of AMB-1 by Charles Vestal, built on fm1-base and
  felucca-bsp, from Felucca by Leo Kuroshita (Hügelton Instruments)."*
  (credits line of record, carried verbatim from the KB). The LCG constants
  used by the grain streams (1664525 / 1013904223) are canonical
  public-domain numerics (Numerical Recipes lineage); the seeds are ours.
  Licence-posture detail per ingredient: TECHNICAL.md section 16.5.
- Chip deltas / conversion plan / risk register R1–R5 framing:
  `DT-DEEP-STUDY.md` §6–§7 and `REPORT.md` §7.
- Milestone-cadence shape (G2 progression wave): the STUDIED pattern is the
  dossier §1.6 boss/level-up/floor-descent trigger structure — rewards gated
  by honest progress thresholds rather than grind time, a celebration at the
  moment of earning ("LEVEL UP: Ln"), and rewards that couple to identity
  (the stairs / the floor effect travel WITH the player). Re-expressed as
  GLISER's own derived-gear economy: two fixed score thresholds over the
  standing persisted best (gold wake at 20, night livery at 32 == the provable
  quiet-race ceiling), gear DERIVED at render time and never stored, session
  telemetry RAM-only by crossing-state doctrine. Zero code, tables or values
  copied from Dungeon-Tracker; the citation is the cadence shape, per the
  attribution law.
- Empty-lane claim: the scene survey established [V-absence, 2026-12-24] that
  no speedboat-named/themed app exists among the 583 catalogued FM-1
  firmwares; nearest neighbour SURF SLOOP (a surf game riding music waves) was
  consulted as SURVEY DATA ONLY — its name and concept appear in our records,
  no code or assets from it appear here.
- Canvas-contract lesson (pin strip height before platform.c): the repo's own
  `apps/subtest` GUI-wave record, cited per attribution law.
- Pattern-bank scope + refusal culture (S2 pattern-bank wave): the Fune study
  KB (`~/workspace/fune-study/FUNE-KB.md`) was consulted STUDY-ONLY for two
  things: its sequencer feature list (step-grid editing, per-step values,
  fill/humanize-style transformations) informed WHICH generative verbs are
  worth a contained surface on a coupled-minimum instrument (shift / reverse /
  retune / fill / hand-back -- implemented as original integer transforms), and
  its KRSG record-culture notes (identifiers-not-indices, untrusted-load
  refusal, commit-record-last durability) shaped the refusal-safe derivation
  discipline this wave re-expressed: the earned take tier is DERIVED from the
  standing persisted best through the existing gear function (never stored, so
  it can never desync), and every new state defaults to compiled values that
  stand until proven otherwise. Zero code, tables or values copied; the Fune
  upstream is MPL-2.0 and was read, not linked. The bench recurrence reuses the
  SAME canonical public-domain multiplier/increment pair already cited above
  for the grain streams (Numerical Recipes lineage), with our own seed.
- VARY dice-discipline adaptation (S2): Dungeon-Tracker dossier's rolling
  discipline ("every roll starts from the ORIGINAL so rolling never drifts",
  DT-DEEP-STUDY.md) was studied for the HUMANIZE verb and adapted with an
  honest divergence noted here rather than hidden: GLISER's bench jitter
  re-derives from the CURRENT working copy each press, bounded to ±1 semitone
  per cell, clamped into the audited note window, with drums untouched and
  RESET handing the factory take back -- because bench space is player agency
  (bounded cumulative semantics) while race space refuses edits outright
  (TECHNICAL.md §18.5). The citation is the discipline shape, per the
  attribution law; zero code copied.

## Platform lineage (inherited, verbatim credits)

Built on SubCore (fm-1-subcore), inheriting the Felucca → SLOOP → Dinghy
lineage: platform (C) Leo Kuroshita / Hügelton Instruments; SLOOP changes
(C) isod89; Dinghy/OberVave (C) zvenson. Loader-screen idea by
Skiff/illuminus5. Terminus font ter-u16n (C) Elias Hanzer, SIL OFL 1.1.
Kit facilities (kit_clock transport/ticks) are SubCore's, unmodified.

GLISER engine, sprite, ring coupling and renderer: (C) 2026 GLISER
contributors (Prometheus lab / subsubl), GPL-3.0-only like the repository.

## Name

GLISER is the Slovene word for speedboat (the owner's clarification of
2026-12-24: literal, not decorative). Display name: "GLISER Sound System".

## VP wave (voice-parity, 2026-12-25) -- HYP-1/AMB-1 lineage posture

Governance amendment logged by the overseer: law #3 originality yields to the
owner parity directive for HYP-1/AMB-1-lineage elements where licenses permit.
HYP-1 is GPL-3.0-only; this repo is GPL-3.0-only -> merge/vendoring compatible
WITH the duties below. Credits line of record (fm1.toml, VERBATIM):

    "A RedtailWorks fork of AMB-1 by Charles Vestal, built on fm1-base and
    felucca-bsp, from Felucca by Leo Kuroshita (Hugelton Instruments)."

Per-item posture table (stage 1 -- drum synthesis):
| Item | Posture | Source citation |
|---|---|---|
| KITS[8] parameter vectors (numeric subset used) | COPIED VERBATIM (derivation pointless) | fm1-HYP1@825bf72 app/dsp/amb.c:581-614 |
| Hat metal ratios 304.4/369.6/522.7/800 Hz | COPIED VERBATIM | amb.c:983 |
| Kick signal flow (sweep/click/rumble/drive/duck) | ADAPTED algorithm, ORIGINAL integer re-expression | amb.c:1312-1323, 3080-3116, 1321-1322, 3139-3151 |
| Hats signal flow (4 squares + noise + Chamberlin HP) | ADAPTED algorithm, ORIGINAL integer re-expression | amb.c:2922-2956 |
| Crush hold-and-step | ADAPTED algorithm, ORIGINAL integer re-expression | amb.c:3160-3180 |
| Duck depth law min(0.55x,0.85) | COPIED VERBATIM (numeric law) | amb.c:3130 |
| Soft-knee drive curve | ORIGINAL (tanh CONCEPT studied only) | concept amb.c:3095 |
| base/ MPL-2.0 files | NOT vendored (none individually required) | LICENSING.md / fm1-base |

Per-item posture additions (stage 1C -- owner-ear correction package):
| Item | Posture | Source citation |
|---|---|---|
| Kick register law (parity cells authored at MIDI 33/A1) | ADAPTED numeric law (formula studied; value derived for GLISER's root framing, documented old->new placement) | amb.c:1300 kick_note() |
| Rumble summed UNSATURATED into the body (intermediate clamp removed); saturation only in drive | CODE-FOLLOWING correction (studied architecture has no intermediate clamp) | amb.c:3085-3093 vs 3095 |
| Gain-trim normalization constants (4x Q15 downward-only) | ORIGINAL measured values (house trim history; no borrowed numerics) | n/a -- measurement walk, artifacts README |

Per-item posture additions (stage 2 -- acid line, S2 sound wave):
| Item | Posture | Source citation |
|---|---|---|
| ACID_SOUND flavor numerics subset (Organ/Saw/Driven-Squelch rows: levels, sweep amounts, gate fractions) | COPIED VERBATIM (numeric identity table under GPL-3.0<->GPL-3.0; credits line above governs) | fm1-HYP1@825bf72 app/dsp/amb.c:653-666 |
| Generative mask laws (LENGTH/DENSITY/gate/scale-offset/octave/accent/slide/MUTATE probabilities + step-0 bias) | ADAPTED numeric laws (probabilities studied verbatim; folded onto GLISER's slot/anchor/seal culture) | amb.c:1095-1176 |
| acid_note register fold C2..B2 | ADAPTED numeric law | amb.c:997-1004 |
| Resonance k1 = 1.45 - 1.38 x res | COPIED VERBATIM (numeric law) | amb.c:2735 |
| Envelope decay midpoint law 0.06 x 2^(v x 0.05) + the -6.9x n decay carrier | COPIED VERBATIM (numeric law; v AUTHORED 50 of the studied default 40, no surface -- documented) | amb.c:1149, 1158 |
| Hat-link accent ADD-to-accent behavior | ADAPTED (links always-live while engaged; no P_LK_HAT surface) | amb.c:1362 shape |

Per-item posture additions (stage 3 -- drone bed, S3 sound wave):
| Item | Posture | Source citation |
|---|---|---|
| DRONE_SOUND flavor numerics subset (Saws/Warm/Grit/Rumble/Bright/Sub/Organ rows) | COPIED VERBATIM (numeric identity table under GPL-3.0<->GPL-3.0) | fm1-HYP1@825bf72 app/dsp/amb.c:635-648 |
| Detune ratios 0.99481 / 1.0 / 1.00521 (-9/0/+9 cents triple-saw) | COPIED VERBATIM (Reese/Hoover wider +-24c pair studied, NOT shipped -- truthful exclusion) | amb.c:2621-2623 |
| blep_saw edge-correction polynomials (integer mini-BLEP re-expression; W = 2^ceil(log2 inc) shift replaces t/dt; zone-stretch deviation DOCUMENTED) | ADAPTED algorithm, polynomials mirrored VERBATIM, re-expression ORIGINAL integer | amb.c:902-913 |
| Two-cascade TPT SVF (FIRST resonant k=reso_k default 1.0; stage 2 fc x 1.3, k=1.4) | ADAPTED algorithm (Zavalishin/TPT topology studied; ORIGINAL integer re-expression + offline-exact Q15 tables) | amb.c:766-784, 2634-2635, 917 |
| Filter-envelope laws de_atk_s(v)=0.01x2^(v x 0.0864) / de_dec_s(v)=0.05x2^(v x 0.0832) + the -6.9x n exponential-decay carrier | COPIED VERBATIM (numeric laws; v defaults AUTHORED 25/55, no surfaces) | amb.c:166-167, 3253-3259 |
| Note glide time constant 0.6 s (GLIDE_K = 1/(0.6 x SR)) | COPIED VERBATIM (numeric law) | amb.c:929, 2616 |
| Kick->drone-filter-open link (capture shape + push law 4 x P_LK_KICK x lk + exp decay tau = 0.04+0.12 x ak) | ADAPTED (vel AUTHORED 0.9 -- GLISER cells carry no velocity dimension; links always-live while engaged, no P_LINKS surface) | amb.c:1362, 2633, 3235 |
| LFO 16-bar sine on cutoff (LFO_RATE_BEATS[6]=64; depth 2.5 x P_DL_DEPTH) | ADAPTED numeric law (rate index + depth law studied; single default destination shipped) | amb.c:144, 748-768, 38 |
| Envelope retrigger tide (TRIG_BARS entry 4 bars folded onto the bar clock -- GLISER carries no chord engine) | ADAPTED (per-chord trigger collapsed to bar tide; AUTHORED entry from the studied ladder {0,1,2,4,8,0}) | amb.c:1408-1430 |
| Bass register fold: slot anchors DOWN one octave at render time (38/36/40 -> 26/24/28) | ADAPTED (bass_to(chord-root) culture re-expressed over GLISER's anchor-as-root tables) | amb.c:1051 |
| Amplitude edges (responsive branches 0.03 s attack / 0.3 s release AUTHORED for the button engage; generative 2.0/4.0 s swells excluded -- piece-driven context GLISER lacks) | ADAPTED numeric law (both branches studied; selection documented) | amb.c:2611 |
Study-only (concepts never code, law #3 unchanged): DT/KRSG/NR/GrooveOS/
KICK-RUNNER lineages. LICENSE notices preserved per copied item per GPL-3.0
§4; corresponding source = this repository at the merge commit.
