/* SPDX-License-Identifier: GPL-3.0-only */
/* GLISER SOUND SYSTEM -- the coupled game-overlay proof engine (GO-B wave, 2026-12-24).
 *
 * GLISER is Slovene for speedboat (owner's word, final). Press PLAY and a small
 * internally-clocked tune runs on the kit transport; the boat crosses the water
 * ONE WAKE CELL PER BEAT, one cell faster when the music is busy. The music IS
 * the input device: the boat's state advances from what ACTUALLY sounded, never
 * from a wall clock guessing.
 *
 * THE FUSION CORE (patterns studied -- not copied -- from the fm1-scene-survey
 * dossiers, DT-DEEP-STUDY.md sections 1 and 5; re-implemented from principles,
 * zero code taken from any studied fork; see CREDITS.md):
 *   - the audio ISR publishes a fixed-size ring of per-sixteenth ACTIVITY
 *     BUCKETS (how many note events fired, an aggregate weight, sixteenth-in-bar,
 *     flags) from the kit transport's own ticks (kit_clock <-> dgq counterpart);
 *   - the main loop consumes the ring with a bounded catch-up walk and a
 *     "far behind: the latest only" clamp, so a slow frame degrades to dropped
 *     sixteenths, never to audio stalls and never to unbounded work;
 *   - game state (boat cell, eased position, wake trail, activity meter, pylon
 *     flashes) is derived ONLY from consumed buckets. Guarantee spine untouched:
 *     this engine reads the transport through the kit and writes NOTHING of the
 *     platform's audio contracts.
 *
 * Laws honoured (TECHNICAL.md carries the engineering split):
 *   R3  no RNG anywhere, and none in the audio path: const tables only, and the
 *       AUDIO-PATH marker block below is scan-tested for entropy tokens.
 *   R1  frame governor: dirty-flag repaints, a millisecond floor between field
 *       redraws, bounded canvas ops; worst-case tick cost MEASURED by the
 *       GLISER_UI_PROBE host build (scripts/probe_gliser.py).
 *   R5  persistence DISCHARGED (was: none): session parameters are stored
 *       through the platform's OWN silence-gated writer -- settings_save()/
 *       settings_load() only (scan-tested, confined to the GL-PERSIST block),
 *       which routes through platform.c's area_save/area_load: magic+length+
 *       CRC32 sector envelope, HEADER LAST (a cut save stays invalid), erase
 *       gated by ag_erase_gate_wait() on spine-era bases (bounded, WDT-fed).
 *       Main-loop only; dirty-flag + cooldown + whole-record dedupe honour
 *       the wear doctrine ("save when nothing plays, not on every knob
 *       step"). Boot refuses absent/foreign/corrupt/out-of-range records
 *       WHOLE and falls back to the compiled defaults -- never a crash-boot.
 *       Live crossing state (boat cell, in-race distance, wake) stays RAM-only
 *       by design; the ONE exception the G1 race-modes wave adds is the best-run
 *       GHOST records (schema v2, bounded storage, same gated writer chain --
 *       see the schema comments below and TECHNICAL.md section 14).
 *   C5  every ISR-visible change glides: floor-guarded slews everywhere, no
 *       instantaneous swaps of rendered parameters (retrigger dips to zero).
 *   P2  shed honoured in shape where the spine exists (GLISER_SPINE): the master
 *       mix fades out over the kill-fade frames through the platform's own
 *       ag_kill_fade_step, then resumes through the lane glides.
 *   Chip rules (docs/RULES.md): integers only, no float, no libgcc, no 64-bit
 *     intermediates in the engine (the mul64 erratum audit stays clean by
 *     construction); tables generated OFFLINE by scripts/gen_tones.py and
 *     scripts/gen_sprite.py ("build replaces boot").
 *
 * Dual-tree compatibility: this ONE file builds on a spine-era SubCore
 * (fm-1-subcore main, where the AG marks bind and the overlay gates judge the
 * declared profile firmware/overlays/gliser/) AND on older pins
 * (subcore-v0.3.x, where the marks and the spine simply do not exist and the
 * compat block below makes them inert). The builder relay is the environment:
 * FM1_OVERLAY=gliser flows through tools/build_app.py into the copied tree.
 */
#define APP_NAME "GLISER"
#include <stdint.h>
/* THE CANVAS CONTRACT, pinned by the app before platform.c gets its say (the
 * apps/subtest GUI-wave lesson, cited per attribution law: an unpinned CV_MAX
 * resolves differently per target and silently truncates tall strips). The sea
 * band is exactly one 240x64 strip; sky and pier are static paints. */
#define CV_MAX (240u * 64u)
static void app_idle(void);
static void clock_rt(uint32_t st);
static void gl_tick(uint32_t tick, uint32_t ofs);   /* defined in the AUDIO PATH block */
#define LCD_IDLE app_idle                           /* MIDI in while the DMA runs */
#define MIDI_RT_HOOK(st) clock_rt(st)               /* clock/transport as they arrive */
#define CLOCK_TICK(tick, ofs) gl_tick((tick), (ofs)) /* the publisher hook, in the ISR */
#if defined(GLISER_UI_PROBE) || defined(GLISER_DBG)
#include <stdio.h>                                 /* host-measurement/debug builds only;
                                                     * hoisted above GL-PERSIST so its DBG
                                                     * lines compile wherever they sit */
#endif
#if defined(GLISER_UI_PROBE)
/* S1 sound-wave witness hooks: audio-BLOCK cost including the modulation
 * paths, timed with the same CLOCK_MONOTONIC idiom as the draw-pass probe.
 * Prototypes live here (outside the AUDIO-PATH marker region); definitions
 * sit beside the other host-probe hooks at the foot of the file -- the
 * resident closure itself carries no timing tokens, so the R3 scan stays
 * strict and device builds compile all of this away entirely. */
void gl_audprobe_begin(void);
void gl_audprobe_end(void);
/* G2 progression-wave witness hooks: MAIN-LOOP logic cost -- panel input,
 * race supervision, ring consumption (INCLUDING the progression/scoring
 * consumption points) and the persistence poll -- timed per iteration with
 * the same idiom. Complements the draw-pass probe (UIPROBE frames): together
 * they cover every worker the wave added, scoring included, against the
 * 40 ms floor. Same placement law: prototypes here, definitions at the foot
 * of the file, zero timing tokens inside the resident closure. */
void gl_logicprobe_begin(void);
void gl_logicprobe_end(void);
#endif
#include "platform.c"
#include "kit_clock.h"                              /* tempo, transport, ticks: the kit facility ridden */

/* ---- Audio-Guarantee compat (dual-tree; additive, zero spine diffs) --------
 * On a spine-era base the AG marks bind on device builds and the shed helpers
 * exist; on older pins neither does. Here the marks fall back to inert (exactly
 * as ag_resident.h behaves without AG_RESIDE), and the P2 shed handshake is
 * compiled in ONLY where the spine is real AND we are on a device build --
 * host renders stay byte-invariant by construction, never by hope. */
#ifndef AG_RESIDENT
#define AG_RESIDENT
#endif
#if defined(AUDIO_GUARANTEE_H) && !defined(DINGHY_HOST)
#define GLISER_SPINE 1
#else
#define GLISER_SPINE 0
#endif

/* ===== GL-TONES BEGIN (generated by scripts/gen_tones.py; do not edit) ===== */
/* GL_INC: phase step per sample, index = MIDI note - 24 (C1..G5).
 * GL_SIN: one antisymmetric sine cycle, int16_t, +-32767 bound.
 * Both computed exactly offline (Fractions mirror in the app suite). */
#define GL_NOTES 56u

static const uint32_t GL_INC[GL_NOTES] = {
    3185015u, 3374406u, 3575058u, 3787642u, 4012867u, 4251485u, 4504291u, 4772130u,
    5055896u, 5356535u, 5675051u, 6012507u, 6370030u, 6748811u, 7150117u, 7575285u,
    8025735u, 8502970u, 9008582u, 9544261u, 10111792u, 10713070u, 11350103u, 12025015u,
    12740059u, 13497623u, 14300233u, 15150569u, 16051469u, 17005939u, 18017165u, 19088521u,
    20223584u, 21426141u, 22700205u, 24050030u, 25480119u, 26995246u, 28600467u, 30301139u,
    32102938u, 34011878u, 36034330u, 38177043u, 40447168u, 42852281u, 45400411u, 48100060u,
    50960238u, 53990491u, 57200933u, 60602278u, 64205876u, 68023757u, 72068660u, 76354085u,
};

static const int16_t GL_SIN[256] = {
    0, 804, 1608, 2410, 3212, 4011, 4808, 5602,
    6393, 7179, 7962, 8739, 9512, 10278, 11039, 11793,
    12539, 13279, 14010, 14732, 15446, 16151, 16846, 17530,
    18204, 18868, 19519, 20159, 20787, 21403, 22005, 22594,
    23170, 23731, 24279, 24811, 25329, 25832, 26319, 26790,
    27245, 27683, 28105, 28510, 28898, 29268, 29621, 29956,
    30273, 30571, 30852, 31113, 31356, 31580, 31785, 31971,
    32137, 32285, 32412, 32521, 32609, 32678, 32728, 32757,
    32767, 32757, 32728, 32678, 32609, 32521, 32412, 32285,
    32137, 31971, 31785, 31580, 31356, 31113, 30852, 30571,
    30273, 29956, 29621, 29268, 28898, 28510, 28105, 27683,
    27245, 26790, 26319, 25832, 25329, 24811, 24279, 23731,
    23170, 22594, 22005, 21403, 20787, 20159, 19519, 18868,
    18204, 17530, 16846, 16151, 15446, 14732, 14010, 13279,
    12539, 11793, 11039, 10278, 9512, 8739, 7962, 7179,
    6393, 5602, 4808, 4011, 3212, 2410, 1608, 804,
    0, -804, -1608, -2410, -3212, -4011, -4808, -5602,
    -6393, -7179, -7962, -8739, -9512, -10278, -11039, -11793,
    -12539, -13279, -14010, -14732, -15446, -16151, -16846, -17530,
    -18204, -18868, -19519, -20159, -20787, -21403, -22005, -22594,
    -23170, -23731, -24279, -24811, -25329, -25832, -26319, -26790,
    -27245, -27683, -28105, -28510, -28898, -29268, -29621, -29956,
    -30273, -30571, -30852, -31113, -31356, -31580, -31785, -31971,
    -32137, -32285, -32412, -32521, -32609, -32678, -32728, -32757,
    -32767, -32757, -32728, -32678, -32609, -32521, -32412, -32285,
    -32137, -31971, -31785, -31580, -31356, -31113, -30852, -30571,
    -30273, -29956, -29621, -29268, -28898, -28510, -28105, -27683,
    -27245, -26790, -26319, -25832, -25329, -24811, -24279, -23731,
    -23170, -22594, -22005, -21403, -20787, -20159, -19519, -18868,
    -18204, -17530, -16846, -16151, -15446, -14732, -14010, -13279,
    -12539, -11793, -11039, -10278, -9512, -8739, -7962, -7179,
    -6393, -5602, -4808, -4011, -3212, -2410, -1608, -804,
};
/* ===== GL-TONES END ===== */

/* ===== GL-SPRITE BEGIN (generated by scripts/gen_sprite.py; do not edit) ===== */
/* 16x8 boat, 2 bits a pixel, one uint32 a row, first pixel lowest;
 * runtime inks are palette-indirect (the C_* tokens in app.c).
 * GL_SPR_ROWS = the runner; GL_SPR_GHOST_ROWS = the ghost echo boat
 * (G1 race modes: persisted best runs replay as these echoes);
 * GL_SPR_ROWS_NIGHT = the NIGHT LIVERY unlock (G2 progression:
 * drawn only while the earned milestone stands). */
#define GL_SPR_W 16u
#define GL_SPR_H 8u

static const uint32_t GL_SPR_ROWS[GL_SPR_H] = {
    0x0000F000u,
    0x0003AC00u,
    0x0000AB00u,
    0x00F555C0u,
    0x0F555570u,
    0x00955580u,
    0x002AAA00u,
    0x00000000u,
};

static const uint32_t GL_SPR_GHOST_ROWS[GL_SPR_H] = {
    0x0000F000u,
    0x00030C00u,
    0x000C0300u,
    0x033000C0u,
    0x0C000030u,
    0x030000C0u,
    0x000AAA00u,
    0x00000000u,
};

static const uint32_t GL_SPR_ROWS_NIGHT[GL_SPR_H] = {
    0x0003C000u,
    0x0002B000u,
    0x0002AC00u,
    0x003E5700u,
    0x00F955F0u,
    0x0035555Cu,
    0x0002AAA0u,
    0x00000000u,
};
/* ===== GL-SPRITE END ===== */

/* ============================ tunables (owner-review surface) ============== */
#define GL_DRAW_FLOOR_MS 40u      /* frame governor: floor between full-field redraws    */
#define GL_REQ_N          8u      /* player-note request ring (main -> ISR, SPSC)        */
#define GLQ_N             8u      /* activity ring depth: consumer clamps at > GLQ_N-2   */
#define GL_BUSY_ON        6u      /* note EVENTS in a beat that earn the extra cell      */
#define GL_WAKE_N         6u      /* foam-trail cells kept                               */
#define GL_CELLS          15u     /* wake cells across the 240 px sea band (16 px each)  */
#define GL_TEMPO_LO       60u
#define GL_TEMPO_HI       180u
/* Persisted-parameter ceilings: the knob clamps in gl_panel() and the
 * GL-PERSIST record validator share THESE defines, so the writable range
 * and the accepted range cannot drift apart (one source of truth). */
#define GL_SEA_HI         4u    /* KNOB2 sea state 0..4        */
#define GL_PAT_HI         2u    /* KNOB3 pattern  0..2         */
#define GL_TRIM_HI        100u  /* KNOB4 lead trim 0..100 %    */
#define GL_OCT_HI         4u    /* OCT+- biased shift 0..4     */
#define GL_SKIN_HI        2u    /* SELECT water colour 0..2    */
#define GL_MUTE_HI        4u    /* ALGORITHM lane-mute 0..4    */
#define GL_NOTE_LO        24u     /* MIDI C1: the GL_INC window floor                    */
#define GL_NOTE_HI        79u     /* MIDI G5: the GL_INC window ceiling                  */
/* ---- race modes (G1 wave): the regatta law ----------------------------------
 * A race runs on the REGATTA pattern only, armed by REC: the countdown rides
 * the kit's own bars (tick domain, never a wall clock), the race itself is
 * GL_RACE_BARS bars long and finishes ON a bar edge, and the runner's
 * per-beat player-event stream is recorded for ghost-boat replay (schema v2
 * stores it -- GL_RACE_BARS therefore FIXES the persisted record length and
 * lives here beside the knobs it governs). Density is the difficulty feed
 * (the DT dossier Q8 lesson, studied-not-copied): a beat whose TOTAL events
 * (pattern + player) reach GL_RUSH_ON stirs whitewater -- one cell faster
 * AND a chop penalty at the finish. All arithmetic integer, O(1) per beat,
 * main-loop domain only: the audio path is untouched by this wave. */
#define GL_RACE_BARS      4u      /* race length in bars (bar-aligned finish) */
#define GL_RACE_BEATS     (GL_RACE_BARS * 4u)  /* beat boundaries per race = the
                                                * ghost stream length (schema v2
                                                * record length rides on this) */
#define GL_RUSH_ON        12u     /* beat event-density that stirs whitewater */
#define GL_CHOP_PEN       2u      /* score points lost per chop event         */
#define GL_SCORE_HI       999u    /* allow-list ceiling for a stored score    */
#define GL_GHOST_SLOTS    2u      /* ghost boats kept: BEST + most recent     */
#define GL_BANNER_MS      2500u   /* finish banner deadline (presentation)    */
/* ---- progression & scoring (G2 wave): session telemetry + derived gear ----
 * MASTERPLAN AXIS-A G2. Everything here is MAIN-LOOP DOMAIN over the fusion
 * core, exactly like the race modes: the audio ISR is untouched, no new
 * AG_RESIDENT symbol, and every counter CONSUMES the already-computed beat
 * quantities (density d, the shared law's step) WITHOUT feeding anything back
 * into the tick-domain streams -- the binding regression law (ghost-replay
 * determinism witnesses [5]/[6]) holds BY CONSTRUCTION, not by hope.
 *
 * SESSION STATS (RAM-only by the established doctrine: "a saved session
 * restores the SETUP, never the crossing" -- the LOG page telemetry obeys the
 * same rhythm as laps/beats: fresh crossing on every power-on and every dock,
 * reset at HOME alongside gl_beats/gl_laps):
 *   gl_stat_dist   wake cells crossed this session (saturating at the
 *                  display-bound GL_STAT_DIST_MAX, so the readout can never
 *                  overrun its box)
 *   gl_combo       current chain of consecutive busy beats; gl_combo_best the
 *                  session's longest. DENSITY-WEIGHTED: a busy beat (d >=
 *                  GL_BUSY_ON) adds one link, a WHITWATER beat (d >=
 *                  GL_RUSH_ON) adds one MORE (the chained squeeze is worth
 *                  double) -- saturated at GL_COMBO_CAP. A flat beat breaks
 *                  the chain. O(1) per beat, integer only.
 *   gl_stat_races  race finishes this session (saturating byte)
 *   gl_stat_delta  last finish's delta vs the STANDING best (signed; the
 *                  first-ever finish stores its score as the delta over
 *                  nothing, flagged gl_stat_first for honest display)
 *
 * RECORDS BOARD (the storage-stance heart of this wave): the board is a
 * READ-VIEW over the ALREADY-PERSISTED ghost records (schema v2 slots:
 * best score + signature ride flash through the existing silence-gated
 * chain). NO new persistence was added -- schema v2 stays FROZEN at 54 B
 * (suite-enforced), and the v3 extension this wave did NOT take is sketched
 * in TECHNICAL.md section 17 for a future schema-owning wave. Session stats
 * stay RAM-only; the records that matter (best runs) already persist.
 *
 * MILESTONE UNLOCKS (simple + honest economy, no dark patterns): gear is
 * DERIVED, never stored -- gl_gear_bits() is a PURE function of the standing
 * persisted best (gl_gh_score[0], gated on gl_gh_steps[0]), so earned gear
 * survives power-offs FOR FREE (the record it hangs off is what flash
 * already keeps) and a refused/corrupt record simply yields gear 0/2 (the
 * refusal culture extends to rewards: defaults stand). Thresholds sit under
 * the PROVABLE score ceiling (the app suite recomputes it from the pattern
 * tables: a perfect clean regatta = GL_RACE_BEATS * 2 = 32; whitewater
 * trades +1 cell for -2 points, so restraint is optimal and 32 is the max):
 *   bit0 GOLD WAKE     best >= GL_UNLOCK_WAKE  (the earned wake-trail ink)
 *   bit1 NIGHT LIVERY  best >= GL_UNLOCK_LIVERY (the perfect-four-bars
 *                       certificate: the alternate boat sprite table, drawn
 *                       within the gen_sprite marker discipline)
 * Both are VISUAL only: palette-indirect inks + the authored sprite table,
 * zero audio-path contact, zero golden-audio impact (the G2 wave leaves the
 * committed render phrase byte-identical -- witnessed). Grain-colour-family
 * unlocks were deliberately NOT shipped: the RAM-honesty precedent excludes
 * wider noise-state families, and an unlocked TEXTURE would touch the
 * resident closure + the headroom proofs for a taste the visuals already
 * carry (documented exclusion, TECHNICAL.md section 17). */
#define GL_STAT_DIST_MAX  99999u  /* session-distance saturation (5 digits)  */
#define GL_COMBO_CAP      999u    /* chain saturation (3-digit readouts)     */
#define GL_UNLOCK_WAKE    20u     /* GOLD WAKE: standing best at/above       */
#define GL_UNLOCK_LIVERY  32u     /* NIGHT LIVERY: the perfect four bars     */
#define GL_PAGE_N         3u      /* SEL HUD pages: meter / log / about      */
/* ---- pattern bank + tool bench (S2 wave): the living tune ------------------
 * MASTERPLAN AXIS-B S2. The bank puts each slot on a shelf of authored TAKES
 * (tier 0 = the classic groove, verbatim; tiers 1..2 = new melodic readings
 * of the SAME rhythmic frame). The three invariants that keep every binding
 * regression untouched are proved exhaustively by the app suite (PatternBank):
 *   (1) THE FLOOR STAYS: kick + hat rows are verbatim copies of tier 0 in
 *       every take -- evolution and earned tiers can never move a drum cell;
 *   (2) PER-BEAT COUNTS ARE IDENTICAL: every take preserves each lane's
 *       nonzero-event count IN EVERY BEAT (notes may move within their beat
 *       and change pitch inside the slot's pentatonic pool) -- so the density
 *       ladder, the busy/sprint thresholds, the race conservation identity
 *       (osum == d), the frozen pattern-beat table, ghost comparability, the
 *       stat chains and the 32-point ceiling certificate are TIER-INVARIANT
 *       BY CONSTRUCTION. The bank changes what you HEAR; the water law never
 *       notices. Chord drift composes on top (it transposes whatever notes
 *       the active take presents, counts included), so patterns and chords
 *       cannot fight: both operate inside the same clamp-proven window.
 *   (3) RUNTIME-ONLY STATE: take selection, evolution counters and the tool
 *       bench live in RAM / derive from the standing gear -- schema v2 stays
 *       FROZEN at 54 bytes and the persisted pat field keeps its exact
 *       meaning (which SLOT is selected). Verdict + rationale: section 18.6.
 *
 * EVOLUTION (activity-derived, tick domain): a heat counter charges on busy
 * beats (+2) and trickles on quiet ones (+1); when it reaches GL_EVO_COST the
 * bank steps to the next take INSIDE THE UNLOCKED SET and resets. Evolution
 * waits GL_EVO_INIT bars after the transport first runs (the golden-audio
 * phrase is ~2 bars: the committed fixture is untouched BY DESIGN -- verified
 * by regen COMPARE, no re-baseline ritual invoked), holds still while a race
 * machine is live (the race groove is the groove you chose), and stands still
 * entirely while the tool bench holds an edit (your work is never overwritten
 * by the tide).
 *
 * EARNED TIERS: take 2 (index 2) of every slot unlocks with GOLD WAKE
 * (gl_gear_bits() bit0, standing best >= GL_UNLOCK_WAKE) -- DERIVED, never
 * stored, monotone, refusal-safe (a corrupt/empty record yields gear 0: the
 * set is {take 0, take 1} and evolution simply never reaches take 2). Take 1
 * is open from the first power-on so the breathing starts immediately; the
 * earned tier is the progression payoff the masterplan asked for (Axis-A
 * milestones made audible on Axis-B). NIGHT LIVERY (bit1) stays the visual
 * certificate it shipped as -- documented here so the economy reads honestly.
 *
 * TOOL BENCH (EDIT, dead-button arc #3): a RAM working copy of the sounding
 * take plus five workshop verbs applied by tapping EDIT in a fixed cycle
 * (SHIFT phase-rotates the bar, REVERSE retrogrades it, HUMANIZE jitters
 * bass/lead pitches up to a semitone per press from our own fixed-seed
 * recurrence, FILL churns the last beat's percussion, RESET hands back the
 * factory take). Every verb is a bounded O(64) integer transform in the
 * MAIN-LOOP domain; the ISR only ever reads the finished copy through one
 * pointer select (no new resident symbols -- residency SET unchanged). The
 * bench refuses while a race machine is live (the water law is sacred), is
 * cleared by any groove change (slot turn, preset bundle, dock -- the bench
 * edits THE groove that sounds; change the groove and the bench empties),
 * and its state is performance-only: RAM, never saved (section 18.6). */
#define GL_TAKES          3u      /* authored takes per slot (tier 0..2)     */
#define GL_EVO_INIT       4u      /* bars of grace before the first evolution*/
#define GL_EVO_COST       12u     /* heat units to charge one evolution step */
#define GL_EVO_HEAT_MAX   64u     /* heat saturates (u16 headroom, no stack) */
#define GL_TOOLS_N        5u      /* bench verbs: SHIFT REVERSE HUM FILL RST */
#define GL_TOOL_SEED      0x3C6E95u /* bench recurrence seed (ours; canonical */
#define GL_TOOL_MUL       1664525u /* multiplier/increment pair, public-domain*/
#define GL_TOOL_ADD       1013904223u /* Numerical Recipes lineage, as cited */
/* ---- modulation (S1 sound wave): the shared LFO ----------------------------
 * ONE tick-domain LFO phase accumulator drives TWO destinations (design +
 * justification: TECHNICAL.md section 15.3): lead-lane VIBRATO -- phase
 * modulation, the LFO steering the lead's phase step with depth proportional
 * to the step, so the deviation is a constant ~+-53 cents at every pitch --
 * and a master TREMOLO, a downward-only amplitude pulse whose Q15
 * gain never rises above unity (the four-lane headroom math survives by
 * construction; dips only, never boosts). The rate rides the music's own grid:
 * GL_LFO_CYCLES_PER_BEAT cycles per beat, refetched per block from the kit's
 * clk_tempo (KNOB 1's job stays intact -- the LFO simply FOLLOWS the tempo,
 * documented dual-context behaviour, never a stolen job).
 *
 * Integer discipline + proven bounds (the app suite mirrors all three):
 *   vibrato term   ((inc >> GL_VIB_TOP_SHIFT) * lfo) >> GL_VIB_BOT_SHIFT
 *                  intermediate <= (76354085>>11)*32767 = 1.22e9 < 2^31;
 *                  total shift TOP+BOT == 15 (lfo Q15 full scale) + GL_VIB_SHIFT
 *   tremolo gain   32767 - (((32767 + lfo) * GL_TREM_DEPTH_Q15) >> 15)
 *                  in [32767 - 2*GL_TREM_DEPTH_Q15, 32767]  (downward-only)
 *   mix scale      s * gain, |s| <= ~28.7k post-trim => <= 9.4e8 < 2^31
 * R3 discipline: the LFO reads the SAME const GL_SIN table as every oscillator
 * and advances purely from clk_tempo + the sample count -- no RNG, no clock
 * read, TICK-DOMAIN deterministic by construction (double-run witnesses stay
 * byte-identical; witness 8 measures the mod-on/off spectral delta). */
#define GL_LFO_CYCLES_PER_BEAT 2u  /* musical rate law: two cycles per beat   */
#define GL_LFO_INC_K     3246u     /* per-BPM phase step: round(2^32 * cycles
                                    * BPM / (60 * 44100)) = 3246 (-0.012% off
                                    ideal; overflow-safe to BPM 1.3M)         */
#define GL_VIB_SHIFT     5u        /* vibrato depth law: inc >> 5 ~= +-53 cents
                                    * peak (comparable to the studied +-1/2-
                                    * semitone ceiling, our own constant)     */
#define GL_VIB_TOP_SHIFT 11u       /* overflow-split halves of the >>20 total */
#define GL_VIB_BOT_SHIFT 9u        /* 11 + 9 == 15 (lfo Q15) + GL_VIB_SHIFT   */
#define GL_TREM_DEPTH_Q15 4096u    /* tremolo dip depth, Q15: gain floor
                                    * 32767 - 2*4096 = 24575 (~0.75, -25%)    */

/* ---- HYP-flavour slice (P3 wave): grain bed + chord drift ------------------
 * Owner-directed contained slice of the studied HYP-1 sound architecture
 * (P3-INTEGRATION-BLUEPRINT.md path A, slice 1 = A1 + A2; A3 deferred,
 * section 16.4). ORIGINAL integer implementations informed by the studied
 * architecture -- no code or tables copied from the GPL-3.0 source (license
 * posture per item: CREDITS.md + section 16.5). Everything below lives in
 * EXISTING resident functions (gl_render / gl_tick / app_audio): zero new
 * AG_RESIDENT symbols, residency SET stays 17 names (device gate re-measures
 * the carve; section 16.3).
 *
 * TWO fixed-seed integer recurrences stand in for the studied noise engine:
 * the classic multiplier/increment pair (public-domain canonical constants,
 * Numerical-Recipes lineage -- the same family the studied engine uses, KB
 * section 2.5) is OUR instantiation with OUR seeds. Neither is an entropy
 * source: both states are pure functions of the render/tick history, so the
 * R3 law holds in strengthened form (no clock, no OS randomness, byte-identical
 * double-runs witnessed by probes 1/10). Token discipline: the audio-path
 * region names no banned entropy token, in code OR comments.
 *
 * A1 grain bed: white + pink-cascade + brown-depth + impulse-crackle (4 of
 * the studied 8 colour families -- subset rationale in section 16.2) mixed
 * into ONE texture layer under the lanes, shaped by TWO fixed-seed recurrences
 * and THREE floor-guarded envelopes (all slews reuse the resident gl_slew
 * primitive -> exact-zero arrival, no dead-zone stall). Level and grain
 * density ride the PERSISTED sea state (KNOB2 dual-context, documented in the
 * CTRL-MAP), and a kick-only pump ducks the bed downward-only (KB 2.5: the
 * pump ducks harder than the master duck -- our master carries no duck at
 * all, so a bed-only duck is strictly harder; the four-lane headroom proof
 * survives because pump and tremolo and shed can only REDUCE).
 * PROVEN bounds (app-suite SliceLaw simulates the exact expressions against
 * adversarial streams AND the algebraic arguments hold by induction):
 * |white| <= 32768; cascade stages are convex glides toward their input =>
 * |gp|,|gq| <= 32768 invariant from zero; brown's leaky recurrence has input
 * in [-2048,2047] and gain 64 => gr invariant on [-131072,131008]; crackle
 * <= 128 (envelope-scaled +-1..128); texture total <= 4736. Bed contribution
 * = (tex * ducked_env) >> 12 with ducked_env <= env <= L(sea) = 600+4*450 =
 * 2400 => |bed| <= 4736*2400>>12 = 2775, declared as GL_BED_MAX = 2800.
 * Headroom: the trimmed lane mix is ASYMMETRIC (arithmetic-shift floors bite
 * on the negative side): worst positive 28665 (kick 15999 + hat 5333 + bass
 * 15999 + lead 19999 = 57330, >>1); worst negative -28667 (kick -16000 +
 * hat -5334 + bass -16000 + lead -20000 = -57334, >>1). With the bed:
 * |mix+bed| <= 28667 + 2800 = 31467 < 32767 (margin 1300); tremolo product
 * 31467*32767 = 1.031e9 < 2^31; pump/tremolo/shed only reduce. Every
 * intermediate stays word-sized (checked per expression in SliceLaw).
 *
 * A2 chord drift: at each bar edge a tick-domain timer decides whether the
 * harmonic centre moves; the move draws from OWN weighted tables (near moves
 * favoured -- the studied weighted-progression principle, KB section 2.1,
 * re-expressed with our own integers and masks; no division anywhere). The
 * offset transposes the PATTERN bass+lead notes only (clamped into the note
 * window, rests preserved): kick/hat stay frozen ("the floor stays", KB
 * section 2.6) and PLAYER notes stay raw (expressive sovereignty). Event
 * COUNTS are invariant under pitch transposition, so the density ladder, the
 * race conservation identity and the ghost-replay arithmetic are untouched
 * by construction. Runtime-only: drift state is performance state (like the
 * boat cell), RAM-only by design -- schema stays v2/54 bytes (section 16.3).
 *
 * GLISER_NOSLICE: host-witness control build flag ONLY (probe driver; the
 * same culture as GLISER_UI_PROBE / GLISER_DBG -- never defined by the device
 * builder). It compiles the slice contribution to zero so witness 10 can pair
 * a control render against the slice render and measure the ingredients'
 * acoustic presence; device builds always take the GL_SLICE_ON path. */
#define GL_NZ_SEED       0x1F2E3D4Cu   /* texture-stream seed (ours)          */
#define GL_HR_SEED       0x5A6B7C8Du   /* event-stream seed (ours)            */
#define GL_NZ_MUL        1664525u      /* canonical LCG multiplier (public    */
#define GL_NZ_ADD        1013904223u   /*  constants; see note above)         */
#define GL_GRAIN_LVL_BASE 600u         /* bed envelope target at sea 0        */
#define GL_GRAIN_LVL_STEP 450u         /* per sea-state step (0..4 => <=2400) */
#define GL_BED_MAX      2800           /* PROVEN worst-case |bed contribution|*/
                                       /*  (tex<=4736 * env<=2400 >>12 = 2775) */
#define GL_IMP_LVL      4096u          /* impulse-crackle envelope ceiling    */
#define GL_PUMP_MAX     12000u         /* kick-pump envelope ceiling          */
#define GL_PUMP_DEPTH_Q15 24000u       /* downward-only duck depth (<=27% at  */
                                       /*  the ceiling; gain never rises)     */
#define GL_DRIFT_INIT     2u           /* bars of held centre before the FIRST */
                                       /*  harmonic move (then GL_DRIFT_TAB)  */
#define GL_DRIFT_TAB_SZ   4u           /* power-of-two: {2,2,4,2} via mask    */
#define GL_OFF_TAB_SZ     8u           /* power-of-two weighted offset table  */
/* Offset table values: {0,0,0,0,+3,-2,+5,-4} -- own weighting informed by
 * the studied near-move-favoured principle (P(hold)=1/2, small moves 1/4,
 * larger excursions 1/4); range [-4,+5] semitones keeps every transposed
 * pattern note inside the GL_INC window after the existing clamp. */
static const int8_t GL_OFF_TAB[GL_OFF_TAB_SZ] = { 0, 0, 0, 0, 3, -2, 5, -4 };
static const uint8_t GL_DRIFT_TAB[GL_DRIFT_TAB_SZ] = { 2, 2, 4, 2 };

/* ---- stage 1C gain-trim normalization (owner ear verdict, 2026-12-25) -------
 * The parity pairs in ~/workspace/sound-parity-artifacts/ measured the shipped
 * stage-1 engine ~+10 dB RMS hotter than the pinned hyp_host references (kick
 * 2835 vs 889, +10.1 dB). These DOWNWARD-ONLY Q15 trims level-match the A/B
 * pairs so the owner compares TIMBRE, not loudness. Every trim <= 32767, so
 * each headroom proof (VpHeadroomLedger worst-case ledger, tremolo unity cap,
 * shed fade) survives untouched -- trims can only shrink the worst case. The
 * walk methodology + measured target table live in TECHNICAL.md section 20 and
 * the artifacts README; the constants below are the SHIPPED end of that walk.
 * Per-source (not master) trims: the tonal bus, the grain bed, the kick and
 * the hats each carry their own number, so future ears can rebalance one
 * voice without touching the others. Defined OUTSIDE the GL_VP_DRUMS guard on
 * purpose: the tonal + bed sites serve the slice control builds too (NOVP and
 * NOSLICE renders stay compilable and level-consistent with the ship path). */
#define GL_TRIM_TONAL_Q15 10519u  /* tonal bus (four lanes post->>1): -9.7 dB */
#define GL_TRIM_BED_Q15   10519u  /* grain bed: -9.7 dB                       */
#define GL_TRIM_KICK_Q15  10519u  /* kick engine: -9.7 dB                     */
#define GL_TRIM_HAT_Q15   10519u  /* hat engine: -9.7 dB                      */

/* Slice ingredient gates (host-witness build flags ONLY -- the device builder
 * defines neither, so device builds always take the full-slice path):
 *   GLISER_NOSLICE     -> the ENTIRE slice compiles out (state included):
 *                         the control render IS the pre-slice engine, byte
 *                         for byte -- the strongest possible attribution base
 *   GLISER_NOSLICE_A2  -> chord drift off, grain bed on: state machinery
 *                         advances as usual, only A2's output contribution is
 *                         gated, so the pair isolates each ingredient's
 *                         acoustic footprint (probe witness 10) */
#if defined(GLISER_NOSLICE)
#define GL_SLICE_A1 0u
#define GL_SLICE_A2 0u
#elif defined(GLISER_NOSLICE_A2)
#define GL_SLICE_A1 1u
#define GL_SLICE_A2 0u
#else
#define GL_SLICE_A1 1u
#define GL_SLICE_A2 1u
#endif

/* ===== GL-SYNTH-TABLES BEGIN (generated by scripts/gen_synth_tables.py; do not edit) ===== */
/* Offline-exact Q15 mirrors of amb.c:766-773 svf_coefs (Zavalishin TPT,
 * tan-warp preweighted). Derivation + per-table authority citations:
 *   acid  : amb.c:2735 (k1), 2740 (fc clamp 50..14000 @ 60 Hz base),
 *           2740-2741 (stage2 = fc*1.15, k=1.2); bucket b <-> oct (b-16)/16.
 *   drone : amb.c:917 (reso_k=1.0), 2634-2635 (stage2 = fc*1.3, k=1.4),
 *           2636 (clamp 45..9000); bucket b <-> log2(fc/45)*16 = 4b (idx=>>2). */
static const int32_t GL_SYN_SVF_ACID[32][8] = {
    { 32654, 117, 0, 31687, 32606, 135, 1, 39322 },  /* bucket 0: fc=50.5 Hz */
    { 32633, 139, 1, 31687, 32575, 160, 1, 39322 },  /* bucket 1: fc=60.0 Hz */
    { 32607, 166, 1, 31687, 32539, 190, 1, 39322 },  /* bucket 2: fc=71.4 Hz */
    { 32576, 197, 1, 31687, 32495, 226, 2, 39322 },  /* bucket 3: fc=84.9 Hz */
    { 32540, 234, 2, 31687, 32444, 268, 2, 39322 },  /* bucket 4: fc=100.9 Hz */
    { 32497, 278, 2, 31687, 32383, 318, 3, 39322 },  /* bucket 5: fc=120.0 Hz */
    { 32446, 330, 3, 31687, 32310, 378, 4, 39322 },  /* bucket 6: fc=142.7 Hz */
    { 32385, 392, 5, 31687, 32224, 448, 6, 39322 },  /* bucket 7: fc=169.7 Hz */
    { 32312, 465, 7, 31687, 32122, 531, 9, 39322 },  /* bucket 8: fc=201.8 Hz */
    { 32226, 551, 9, 31687, 32001, 629, 12, 39322 },  /* bucket 9: fc=240.0 Hz */
    { 32123, 653, 13, 31687, 31857, 745, 17, 39322 },  /* bucket 10: fc=285.4 Hz */
    { 32001, 774, 19, 31687, 31686, 881, 25, 39322 },  /* bucket 11: fc=339.4 Hz */
    { 31856, 916, 26, 31687, 31484, 1041, 34, 39322 },  /* bucket 12: fc=403.6 Hz */
    { 31683, 1084, 37, 31687, 31245, 1229, 48, 39322 },  /* bucket 13: fc=480.0 Hz */
    { 31477, 1281, 52, 31687, 30961, 1449, 68, 39322 },  /* bucket 14: fc=570.8 Hz */
    { 31233, 1512, 73, 31687, 30627, 1705, 95, 39322 },  /* bucket 15: fc=678.8 Hz */
    { 30943, 1781, 103, 31687, 30233, 2002, 133, 39322 },  /* bucket 16: fc=807.3 Hz */
    { 30598, 2096, 144, 31687, 29768, 2346, 185, 39322 },  /* bucket 17: fc=960.0 Hz */
    { 30188, 2461, 201, 31687, 29222, 2741, 257, 39322 },  /* bucket 18: fc=1141.6 Hz */
    { 29702, 2882, 280, 31687, 28581, 3192, 357, 39322 },  /* bucket 19: fc=1357.6 Hz */
    { 29126, 3365, 389, 31687, 27832, 3703, 493, 39322 },  /* bucket 20: fc=1614.5 Hz */
    { 28444, 3915, 539, 31687, 26959, 4276, 678, 39322 },  /* bucket 21: fc=1920.0 Hz */
    { 27638, 4536, 744, 31687, 25946, 4911, 929, 39322 },  /* bucket 22: fc=2283.3 Hz */
    { 26689, 5228, 1024, 31687, 24776, 5604, 1268, 39322 },  /* bucket 23: fc=2715.3 Hz */
    { 25574, 5989, 1402, 31687, 23432, 6347, 1719, 39322 },  /* bucket 24: fc=3229.0 Hz */
    { 24272, 6810, 1911, 31687, 21899, 7126, 2319, 39322 },  /* bucket 25: fc=3840.0 Hz */
    { 22757, 7676, 2589, 31687, 20162, 7915, 3108, 39322 },  /* bucket 26: fc=4566.6 Hz */
    { 21006, 8558, 3486, 31687, 18210, 8682, 4139, 39322 },  /* bucket 27: fc=5430.6 Hz */
    { 18999, 9414, 4665, 31687, 16036, 9376, 5482, 39322 },  /* bucket 28: fc=6458.1 Hz */
    { 16718, 10183, 6203, 31687, 13635, 9924, 7223, 39322 },  /* bucket 29: fc=7680.0 Hz */
    { 14152, 10772, 8200, 31687, 11012, 10222, 9489, 39322 },  /* bucket 30: fc=9133.1 Hz */
    { 11303, 11042, 10787, 31687, 8184, 10100, 12464, 39322 },  /* bucket 31: fc=10861.2 Hz */
};
static const int32_t GL_SYN_SVF_DRONE[32][8] = {
    { 32663, 105, 0, 32768, 32577, 136, 1, 45875 },  /* bucket 0: fc=45.0 Hz */
    { 32643, 124, 0, 32768, 32541, 161, 1, 45875 },  /* bucket 1: fc=53.5 Hz */
    { 32619, 148, 1, 32768, 32499, 192, 1, 45875 },  /* bucket 2: fc=63.6 Hz */
    { 32591, 176, 1, 32768, 32448, 227, 2, 45875 },  /* bucket 3: fc=75.7 Hz */
    { 32558, 209, 1, 32768, 32388, 270, 2, 45875 },  /* bucket 4: fc=90.0 Hz */
    { 32518, 248, 2, 32768, 32316, 320, 3, 45875 },  /* bucket 5: fc=107.0 Hz */
    { 32471, 294, 3, 32768, 32232, 380, 4, 45875 },  /* bucket 6: fc=127.3 Hz */
    { 32415, 350, 4, 32768, 32131, 450, 6, 45875 },  /* bucket 7: fc=151.4 Hz */
    { 32348, 415, 5, 32768, 32012, 534, 9, 45875 },  /* bucket 8: fc=180.0 Hz */
    { 32268, 492, 8, 32768, 31871, 632, 13, 45875 },  /* bucket 9: fc=214.1 Hz */
    { 32174, 584, 11, 32768, 31704, 748, 18, 45875 },  /* bucket 10: fc=254.6 Hz */
    { 32062, 692, 15, 32768, 31506, 884, 25, 45875 },  /* bucket 11: fc=302.7 Hz */
    { 31928, 819, 21, 32768, 31273, 1043, 35, 45875 },  /* bucket 12: fc=360.0 Hz */
    { 31769, 969, 30, 32768, 30998, 1230, 49, 45875 },  /* bucket 13: fc=428.1 Hz */
    { 31581, 1146, 42, 32768, 30673, 1447, 68, 45875 },  /* bucket 14: fc=509.1 Hz */
    { 31356, 1353, 58, 32768, 30292, 1700, 95, 45875 },  /* bucket 15: fc=605.4 Hz */
    { 31090, 1596, 82, 32768, 29845, 1993, 133, 45875 },  /* bucket 16: fc=720.0 Hz */
    { 30774, 1879, 115, 32768, 29321, 2330, 185, 45875 },  /* bucket 17: fc=856.2 Hz */
    { 30399, 2209, 161, 32768, 28710, 2715, 257, 45875 },  /* bucket 18: fc=1018.2 Hz */
    { 29954, 2590, 224, 32768, 27999, 3153, 355, 45875 },  /* bucket 19: fc=1210.9 Hz */
    { 29427, 3029, 312, 32768, 27175, 3646, 489, 45875 },  /* bucket 20: fc=1440.0 Hz */
    { 28804, 3531, 433, 32768, 26225, 4194, 671, 45875 },  /* bucket 21: fc=1712.5 Hz */
    { 28068, 4101, 599, 32768, 25136, 4798, 916, 45875 },  /* bucket 22: fc=2036.5 Hz */
    { 27202, 4740, 826, 32768, 23894, 5451, 1243, 45875 },  /* bucket 23: fc=2421.8 Hz */
    { 26185, 5449, 1134, 32768, 22487, 6144, 1679, 45875 },  /* bucket 24: fc=2880.0 Hz */
    { 24996, 6223, 1549, 32768, 20907, 6863, 2253, 45875 },  /* bucket 25: fc=3424.9 Hz */
    { 23613, 7050, 2105, 32768, 19145, 7584, 3005, 45875 },  /* bucket 26: fc=4072.9 Hz */
    { 22012, 7912, 2844, 32768, 17197, 8277, 3983, 45875 },  /* bucket 27: fc=4843.6 Hz */
    { 20174, 8776, 3818, 32768, 15062, 8895, 5253, 45875 },  /* bucket 28: fc=5760.0 Hz */
    { 18079, 9596, 5093, 32768, 12742, 9376, 6899, 45875 },  /* bucket 29: fc=6849.8 Hz */
    { 15713, 10301, 6753, 32768, 10243, 9627, 9047, 45875 },  /* bucket 30: fc=8145.9 Hz */
    { 14226, 10617, 7924, 32768, 8729, 9611, 10583, 45875 },  /* bucket 31: fc=9000.0 Hz */
};
static const int8_t GL_SYN_LOG2F_Q4[56] = {  /* MIDI 24..79, log2(freq) in 1/16 octaves */
    81, 82, 83, 85, 86, 87, 89, 90, 91, 93, 94, 95, 97, 98, 99, 101, 102, 103, 105, 106, 107, 109, 110, 111, 113, 114, 115, 117, 118, 119, 121, 122, 123, 125, 126, 127, 129, 130, 131, 133, 134, 135, 137, 138, 139, 141, 142, 143, 145, 146, 147, 149, 150, 151, 153, 154 };
static const int32_t GL_SYN_VOWEL[8][8] = {
    { 32419, 739, 17, 14746, 32114, 1832, 105, 9830 },  /* vowel 0//voice 0: F1=320 F2=800 */
    { 32408, 761, 18, 14746, 32129, 1796, 100, 9830 },  /* vowel 0//voice 1: F1=330 F2=784 */
    { 32234, 1103, 38, 14746, 32019, 2056, 132, 9830 },  /* vowel 1//voice 0: F1=480 F2=900 */
    { 32217, 1135, 40, 14746, 32037, 2016, 127, 9830 },  /* vowel 1//voice 1: F1=494 F2=882 */
    { 31934, 1662, 87, 14746, 31832, 2477, 193, 9830 },  /* vowel 2//voice 0: F1=730 F2=1090 */
    { 31906, 1711, 92, 14746, 31854, 2429, 185, 9830 },  /* vowel 2//voice 1: F1=752 F2=1068 */
    { 32175, 1215, 46, 14746, 31003, 4087, 539, 9830 },  /* vowel 3//voice 0: F1=530 F2=1840 */
    { 32156, 1251, 49, 14746, 31047, 4010, 518, 9830 },  /* vowel 3//voice 1: F1=546 F2=1803 */
};
static const uint32_t GL_SYN_DRONE_INC[12][3] = {
    { 3168485, 3185015, 3201609 },  /* MIDI 24: -9/0/+9 cents (amb.c:2621-2623 verbatim) */
    { 3356893, 3374406, 3391986 },  /* MIDI 25: -9/0/+9 cents (amb.c:2621-2623 verbatim) */
    { 3556504, 3575058, 3593684 },  /* MIDI 26: -9/0/+9 cents (amb.c:2621-2623 verbatim) */
    { 3767984, 3787642, 3807376 },  /* MIDI 27: -9/0/+9 cents (amb.c:2621-2623 verbatim) */
    { 3992040, 4012867, 4033774 },  /* MIDI 28: -9/0/+9 cents (amb.c:2621-2623 verbatim) */
    { 4229420, 4251485, 4273635 },  /* MIDI 29: -9/0/+9 cents (amb.c:2621-2623 verbatim) */
    { 4480914, 4504291, 4527759 },  /* MIDI 30: -9/0/+9 cents (amb.c:2621-2623 verbatim) */
    { 4747363, 4772130, 4796993 },  /* MIDI 31: -9/0/+9 cents (amb.c:2621-2623 verbatim) */
    { 5029656, 5055896, 5082237 },  /* MIDI 32: -9/0/+9 cents (amb.c:2621-2623 verbatim) */
    { 5328735, 5356535, 5384443 },  /* MIDI 33: -9/0/+9 cents (amb.c:2621-2623 verbatim) */
    { 5645598, 5675051, 5704618 },  /* MIDI 34: -9/0/+9 cents (amb.c:2621-2623 verbatim) */
    { 5981303, 6012507, 6043833 },  /* MIDI 35: -9/0/+9 cents (amb.c:2621-2623 verbatim) */
};
static const uint8_t GL_SYN_DRONE_LOGW[12][3] = {
    { 22, 22, 22 },  /* MIDI 24: ceil-log2 edge widths (exact mini-BLEP) */
    { 22, 22, 22 },  /* MIDI 25: ceil-log2 edge widths (exact mini-BLEP) */
    { 22, 22, 22 },  /* MIDI 26: ceil-log2 edge widths (exact mini-BLEP) */
    { 22, 22, 22 },  /* MIDI 27: ceil-log2 edge widths (exact mini-BLEP) */
    { 22, 22, 22 },  /* MIDI 28: ceil-log2 edge widths (exact mini-BLEP) */
    { 23, 23, 23 },  /* MIDI 29: ceil-log2 edge widths (exact mini-BLEP) */
    { 23, 23, 23 },  /* MIDI 30: ceil-log2 edge widths (exact mini-BLEP) */
    { 23, 23, 23 },  /* MIDI 31: ceil-log2 edge widths (exact mini-BLEP) */
    { 23, 23, 23 },  /* MIDI 32: ceil-log2 edge widths (exact mini-BLEP) */
    { 23, 23, 23 },  /* MIDI 33: ceil-log2 edge widths (exact mini-BLEP) */
    { 23, 23, 23 },  /* MIDI 34: ceil-log2 edge widths (exact mini-BLEP) */
    { 23, 23, 23 },  /* MIDI 35: ceil-log2 edge widths (exact mini-BLEP) */
};
/* ===== GL-SYNTH-TABLES END ===== */

/* ---- VP wave gates (voice-parity wave, 2026-12-25) -------------------------
 * Same host-witness-control culture as the slice gates above: GLISER_NOVP is
 * a PROBE-driver flag ONLY (never defined by the device builder), so a paired
 * render can attribute the drum engines' acoustic presence ingredient by
 * ingredient. Device builds always take GL_VP_DRUMS=1. */
#if defined(GLISER_NOVP)
#define GL_VP_DRUMS 0u
#else
#define GL_VP_DRUMS 1u
#endif

/* ---- VP wave stage 2 gate: the synth layers (acid line et al). Same control
 * build culture as GLISER_NOVP -- GLISER_NOSYNTH compiles every synth block
 * out so the attribution witnesses can measure each ingredient separately
 * (control-build pattern > microsecond numbers). Device builds always take 1. */
#if defined(GLISER_NOSYNTH)
#define GL_VP_SYNTH 0u
#else
#define GL_VP_SYNTH 1u
#endif

/* ---- palette-indirect inks (theme-neutral; owner skinnable later) ----------
 * Screen RGB565 via the gfx RGB() macro. Every pixel routes through these
 * tokens, so a skin wave swaps values, not code. */
#define GLC_SKY_HI    RGB(96u, 160u, 220u)
#define GLC_SKY_LO    RGB(150u, 200u, 235u)
#define GLC_SUN       RGB(255u, 236u, 170u)
#define GLC_CLOUD     RGB(235u, 242u, 250u)
#define GLC_SEA_HI    RGB(28u, 92u, 148u)
#define GLC_SEA_MID   RGB(20u, 70u, 120u)
#define GLC_SEA_DEEP  RGB(12u, 48u, 92u)
#define GLC_FOAM      RGB(214u, 236u, 248u)
#define GLC_WOOD      RGB(122u, 84u, 52u)
#define GLC_WOOD_DK   RGB(84u, 56u, 36u)
#define GLC_HULL      RGB(238u, 240u, 244u)
#define GLC_DECK      RGB(214u, 96u, 60u)
#define GLC_SAIL      RGB(250u, 250u, 246u)
#define GLC_SPRAY     RGB(226u, 242u, 252u)
/* ghost echo-boat inks (G1): the same palette-indirect family -- a skin wave
 * swaps VALUES here, never code (water-colour interoperability by token) */
#define GLC_GHOST_HULL RGB(148u, 168u, 190u)
#define GLC_GHOST_DECK RGB(110u, 132u, 158u)
#define GLC_GHOST_SAIL RGB(196u, 210u, 224u)
/* G2 earned-gear inks (milestone unlocks; the same palette-indirect family --
 * a skin wave swaps VALUES here, never code). GOLD WAKE tints the freshest
 * foam cells of the wake trail; NIGHT LIVERY re-inks the runner sprite table
 * (GL_SPR_ROWS_NIGHT, authored in scripts/gen_sprite.py) in midnight indigo
 * hull + amber cabin strip + pale sail, so the earned boat reads as a
 * different boat at a glance. Both are derived from the standing persisted
 * best (gl_gear_bits) -- gear is never stored, it hangs off the record. */
#define GLC_WAKE_GOLD   RGB(255u, 206u,  84u)
#define GLC_NIGHT_HULL  RGB( 40u,  46u,  72u)
#define GLC_NIGHT_DECK  RGB(255u, 176u,  64u)
#define GLC_NIGHT_SAIL  RGB(216u, 226u, 246u)
#define GLC_PYLON     RGB(196u, 60u, 52u)
#define GLC_TEXT      RGB(238u, 242u, 246u)
#define GLC_DIM       RGB(120u, 138u, 156u)
#define GLC_LAMP_ON   RGB(255u, 214u, 90u)
#define GLC_LAMP_OFF  RGB(58u, 70u, 86u)
#define GLC_METER_HOT RGB(255u, 150u, 80u)
#define GLC_BG        RGB(8u, 12u, 20u)

/* ============================ player-request ring ==========================
 * Main loop WRITES the tail, the ISR CONSUMES the head at sixteenth boundaries:
 * single producer, single consumer, payload-before-index publish (the house
 * RULES.md:38 protocol shape). No lock, no race, no allocation. A full ring
 * drops the newest request (bounded loss, documented in TECHNICAL.md §4). */
typedef struct { uint8_t note; uint8_t vel; } gl_req_t;
static volatile gl_req_t gl_req[GL_REQ_N];
static volatile uint32_t gl_req_w;                  /* main-loop domain */
static volatile uint32_t gl_req_r;                  /* ISR domain: consumed in gl_tick */

/* ============================ the activity ring (fusion core) ==============
 * Buckets are 4 bytes; the ring is 8 deep = 32 B of .bss. Publisher: the ISR
 * (gl_tick) fills slot[pub % N], barriers, THEN bumps the index -- readers that
 * see a new index see the payload written before it. Consumer: the main loop
 * walks with a bounded catch-up and the latest-only clamp. Torn-slot safety:
 * the clamp keeps the cursor within GLQ_N-1 of the publish index, and a walk
 * finishes in microseconds against a sixteenth period of milliseconds, so a
 * slot is never read while being rewritten (TECHNICAL.md §4). */
typedef struct {
    uint8_t s16;      /* sixteenth-in-bar 0..15 */
    uint8_t on;       /* note EVENTS fired this sixteenth (saturating 0..255) */
    uint8_t w;        /* aggregate weight, saturating 255 (Q8-ish scale) */
    uint8_t flags;    /* bit0 downbeat, bit1 player event, bit2 accent */
} glq_bucket_t;
static volatile glq_bucket_t glq_b[GLQ_N];
static volatile uint32_t glq_pub;                   /* ISR domain: publish index */
static uint32_t glq_con;                            /* main-loop domain: consume cursor */

#ifndef RING_PUBLISH
#define RING_PUBLISH() __asm__ volatile("" ::: "memory")
#endif

/* ============================ the tune (const, original) ===================
 * Three 16-step patterns over four lanes, composed for this wave (A-minor-
 * pentatonic flavour); note 0 = rest. The density ladder IS the coupling
 * demonstration: HARBOR crawls, OPEN WATER cruises, REGATTA races -- measured
 * by the app suite's busy-test mirror (apps/gliser/tests/test_gliser.py).
 * Lane weights (MY scheme, original numbers): kick 72, bass 48, hat 24,
 * lead 96, player note 32+vel -- saturating at 255 per sixteenth. */
#define GL_L_KICK 0u
#define GL_L_HAT  1u
#define GL_L_BASS 2u
#define GL_L_LEAD 3u
#define GL_W_KICK 72u
#define GL_W_HAT  24u
#define GL_W_BASS 48u
#define GL_W_LEAD 96u

static const uint8_t GL_PAT_HARBOR[4][16] = {
    /* kick */ { 33, 0, 0, 0, 33, 0, 0, 0, 33, 0, 0, 0, 33, 0, 0, 0 },
    /* hat  */ {  0, 0, 0, 0,  0, 0, 0, 0,  0, 0, 0, 0,  0, 0, 0, 0 },
    /* bass */ { 45, 0, 0, 0,  0, 0, 0, 0, 41, 0, 0, 0,  0, 0, 0, 0 },
    /* lead */ { 69, 0, 0, 0,  0, 0, 0, 0, 72, 0, 0, 0,  0, 0, 0, 0 },
};
static const uint8_t GL_PAT_WATER[4][16] = {
    /* kick */ { 33, 0, 0, 0, 33, 0, 0, 0, 33, 0, 0, 0, 33, 0, 0, 0 },
    /* hat  */ {  0, 0, 24, 0,  0, 0, 24, 0,  0, 0, 24, 0,  0, 0, 24, 0 },
    /* bass */ { 45, 0, 0, 0, 45, 0, 0, 0, 41, 0, 0, 0, 43, 0, 0, 0 },
    /* lead */ { 69, 0, 0, 0, 72, 0, 0, 0, 74, 0, 0, 0, 76, 0, 0, 79 },
};
static const uint8_t GL_PAT_REGATTA[4][16] = {
    /* kick */ { 33, 0, 0, 0, 33, 0, 0, 0, 33, 0, 0, 0, 33, 0, 0, 0 },
    /* hat  */ { 24, 24, 24, 24, 24, 24, 24, 24, 24, 24, 24, 24, 24, 24, 24, 24 },
    /* bass */ { 45, 0, 45, 0, 45, 0, 41, 0, 41, 0, 41, 0, 43, 0, 43, 0 },
    /* lead */ { 69, 0, 72, 0, 74, 0, 76, 0, 79, 0, 76, 0, 74, 0, 72, 0 },
};
static const char *const GL_PAT_NAMES[3] = { "HARBOR", "OPEN WATER", "REGATTA" };

/* ---- pattern bank: authored takes per slot (S2 wave; section 18) ----------
 * Tier 0 of every slot IS the classic table above, referenced not copied --
 * the factory default state renders BYTE-IDENTICALLY to the pre-S2 engine
 * (every existing witness script runs the unchanged default path). Tiers 1
 * and 2 are new melodic readings of the SAME rhythmic frame, governed by
 * three invariants the app suite (PatternBank) proves exhaustively:
 *   FLOOR STAYS       kick + hat rows are verbatim copies of tier 0;
 *   COUNTS HOLD       every lane's nonzero-event count IN EVERY BEAT equals
 *                     tier 0's -- density ladder, sprint/busy thresholds,
 *                     race conservation, ghost trajectories, stat chains and
 *                     the 32-point ceiling certificate are TIER-INVARIANT by
 *                     construction (the bank changes what you HEAR; the
 *                     water law never notices);
 *   POOL DISCIPLINE   bass/lead notes stay inside the slot's tier-0 pitch
 *                     pool, so chord drift (A2) keeps re-voicing familiar
 *                     colours -- patterns and chords cannot fight.
 * Take 2 of every slot is the EARNED TIER: it unlocks with GOLD WAKE
 * (gl_gear_bits() bit0, standing best >= GL_UNLOCK_WAKE) -- DERIVED, never
 * stored, monotone, refusal-safe (a corrupt or empty record yields gear 0:
 * the unlocked set is {take 0, take 1} and evolution simply never reaches
 * take 2). NIGHT LIVERY (bit1) stays the visual certificate it shipped as.
 * RAM-honest: no wider texture families, no new resident symbols. */
static const uint8_t GL_TAKE_HARBOR_1[4][16] = {
    /* kick */ { 33, 0, 0, 0, 33, 0, 0, 0, 33, 0, 0, 0, 33, 0, 0, 0 },
    /* hat  */ {  0, 0, 0, 0,  0, 0, 0, 0,  0, 0, 0, 0,  0, 0, 0, 0 },
    /* bass */ { 0, 0, 41, 0,  0, 0, 0, 0,  0, 0, 45, 0,  0, 0, 0, 0 },
    /* lead */ { 0, 72, 0, 0,  0, 0, 0, 0,  0, 69, 0, 0,  0, 0, 0, 0 },
};
static const uint8_t GL_TAKE_HARBOR_2[4][16] = {
    /* kick */ { 33, 0, 0, 0, 33, 0, 0, 0, 33, 0, 0, 0, 33, 0, 0, 0 },
    /* hat  */ {  0, 0, 0, 0,  0, 0, 0, 0,  0, 0, 0, 0,  0, 0, 0, 0 },
    /* bass */ { 41, 0, 0, 0,  0, 0, 0, 0,  45, 0, 0, 0,  0, 0, 0, 0 },
    /* lead */ { 72, 0, 0, 0,  0, 0, 0, 0,  69, 0, 0, 0,  0, 0, 0, 0 },
};
static const uint8_t GL_TAKE_WATER_1[4][16] = {
    /* kick */ { 33, 0, 0, 0, 33, 0, 0, 0, 33, 0, 0, 0, 33, 0, 0, 0 },
    /* hat  */ {  0, 0, 24, 0,  0, 0, 24, 0,  0, 0, 24, 0,  0, 0, 24, 0 },
    /* bass */ { 45, 0, 0, 0, 43, 0, 0, 0, 41, 0, 0, 0, 43, 0, 0, 0 },
    /* lead */ { 72, 0, 0, 0, 74, 0, 0, 0, 76, 0, 0, 0, 79, 0, 0, 74 },
};
static const uint8_t GL_TAKE_WATER_2[4][16] = {
    /* kick */ { 33, 0, 0, 0, 33, 0, 0, 0, 33, 0, 0, 0, 33, 0, 0, 0 },
    /* hat  */ {  0, 0, 24, 0,  0, 0, 24, 0,  0, 0, 24, 0,  0, 0, 24, 0 },
    /* bass */ { 41, 0, 0, 0, 43, 0, 0, 0, 45, 0, 0, 0, 41, 0, 0, 0 },
    /* lead */ { 76, 0, 0, 0, 74, 0, 0, 0, 72, 0, 0, 0, 69, 0, 0, 72 },
};
static const uint8_t GL_TAKE_REGATTA_1[4][16] = {
    /* kick */ { 33, 0, 0, 0, 33, 0, 0, 0, 33, 0, 0, 0, 33, 0, 0, 0 },
    /* hat  */ { 24, 24, 24, 24, 24, 24, 24, 24, 24, 24, 24, 24, 24, 24, 24, 24 },
    /* bass */ { 0, 45, 0, 45, 0, 43, 0, 43, 0, 41, 0, 41, 0, 43, 0, 45 },
    /* lead */ { 74, 0, 76, 0, 79, 0, 76, 0, 72, 0, 74, 0, 76, 0, 79, 0 },
};
static const uint8_t GL_TAKE_REGATTA_2[4][16] = {
    /* kick */ { 33, 0, 0, 0, 33, 0, 0, 0, 33, 0, 0, 0, 33, 0, 0, 0 },
    /* hat  */ { 24, 24, 24, 24, 24, 24, 24, 24, 24, 24, 24, 24, 24, 24, 24, 24 },
    /* bass */ { 45, 0, 41, 0, 43, 0, 45, 0, 41, 0, 43, 0, 45, 0, 41, 0 },
    /* lead */ { 69, 0, 74, 0, 76, 0, 72, 0, 79, 0, 74, 0, 72, 0, 76, 0 },
};
/* THE BANK: [slot][take] -> grid. Tier 0 entries ARE the classic tables. */
static const uint8_t (*const GL_BANK[3][GL_TAKES])[16] = {
    { GL_PAT_HARBOR,   GL_TAKE_HARBOR_1,   GL_TAKE_HARBOR_2   },
    { GL_PAT_WATER,    GL_TAKE_WATER_1,    GL_TAKE_WATER_2    },
    { GL_PAT_REGATTA,  GL_TAKE_REGATTA_1,  GL_TAKE_REGATTA_2  },
};
/* Bench verb names (workshop register; TRACED at boot and per accepted tap
 * for the witnesses -- zero RENDERED wording, LAW #8: the feedback surface is
 * the audible transform plus the star tag on the tempo line, never a string
 * that waits on the system). One table, parsed by the suite. Guarded to match
 * its DBG-only consumers exactly: production builds carry no dead table. */
#ifdef GLISER_DBG
static const char *const GL_VERB_NAME[GL_TOOLS_N] = {
    "SHIFT", "REVERSE", "HUMANIZE", "FILL", "RESET"
};
#endif

/* ---- bank + bench runtime state (S2; RUNTIME-ONLY by the section 18.6
 * verdict -- NOTHING here joins the saved session; schema v2 stays frozen
 * at 54 bytes and the persisted pat field keeps its exact slot meaning) ---- */
static volatile uint8_t gl_take[3] = { 0, 0, 0 };  /* active take per slot: evolution writes, ISR reads */
static volatile uint8_t gl_bench_live = 0;         /* 1 while the bench holds a working copy (publish-after-payload: set AFTER gl_work_buf[idx] is written) */
static uint16_t gl_evo_heat = 0;                   /* evolution heat charge (main-loop domain) */
static uint16_t gl_evo_bars = 0;                   /* bars consumed while running (grace gate) */
static uint8_t gl_tool_next = 0;                   /* bench verb cursor (fixed cycle position) */
static uint32_t gl_tool_rng = GL_TOOL_SEED;        /* bench recurrence state (HUMANIZE jitter; ours) */
static volatile uint8_t gl_work_idx = 0;           /* which bench buffer is LIVE (0/1) */
static uint8_t gl_work_buf[2][4][16];              /* double-buffered working copy: verbs write
                                                     the INACTIVE buffer in place, then publish by
                                                     flipping the index (payload-before-flag, the
                                                     request-ring culture -- the ISR loads ONE
                                                     pointer per sixteenth, so a flip between
                                                     sixteenths is the only visible transition
                                                     and no torn grid can sound on any board) */

/* ============================ shared state (declared before use) =========== */
static volatile uint8_t gl_pat_sel = 1;             /* OPEN WATER default (KNOB 3) */
static volatile uint8_t gl_mute = 0;                /* ALGORITHM: 0 ALL, 1..4 = one lane muted */
static volatile uint8_t gl_oct_shift = 2;           /* BTN_OCT +/-: biased 0..4, 2 = middle */
static volatile uint8_t gl_lead_trim = 80;          /* KNOB 4: lead level percent 0..100 */
static volatile uint8_t gl_sustain = 0;             /* ENV held: the lead lane rings on */
static uint8_t gl_palette = 0;                      /* SELECT: three water skins */
static volatile uint8_t gl_sea_state = 2;               /* KNOB 2: shimmer rows 3..7
                                                         * (volatile since the P3 slice:
                                                         * the audio ISR now reads it for
                                                         * the grain-bed level/density) */
static uint8_t gl_hud_page = 0;                     /* SEL button: meter / about pages */
static uint8_t gl_fx_on = 1;                        /* FX button: spray + wake toggle */
static uint8_t gl_preset = 1;                       /* PRESETS: session bundle index */
static volatile uint8_t gl_mod_on = 0;              /* BTN_LFO: modulation engage (S1 sound wave).
                                                     * Main-loop-written, ISR-read (same culture as
                                                     * gl_pat_sel). Runtime-only BY DESIGN this wave:
                                                     * it deliberately does NOT join the saved session
                                                     * (schema-v3 persistence deferred with written
                                                     * rationale, TECHNICAL.md section 15.3) -- default
                                                     * OFF keeps every pre-S1 witness byte-stable. */

/* ---- boat + scenery state (main-loop domain, derived from buckets) -------- */
static uint16_t gl_cell;                            /* boat cell 0..GL_CELLS-1 */
static uint16_t gl_cell_x16;                        /* eased position in 1/16 px units */
static uint8_t gl_wake[GL_WAKE_N];                  /* foam trail: cell stamps, 0xFF empty */
static uint8_t gl_wake_i;
static uint8_t gl_busy;                             /* last beat earned the extra cell */
static uint16_t gl_onsum;                           /* note events accumulated in the beat */
static uint16_t gl_weight_avg;                      /* smoothed meter value 0..255 */
static uint32_t gl_beats;                           /* beats consumed (status readout) */
static uint32_t gl_laps;                            /* field crossings */
static uint8_t gl_flash_cell;                       /* pylon flash target cell (0 = none) */
static uint32_t gl_flash_until;                     /* fm1_ms deadline of the flash */
static uint8_t gl_s16_view;                         /* presentation mirror of last consumed sixteenth */
static uint8_t gl_started;                          /* PRESS PLAY plate until first start */
static uint32_t gl_draw_at;                         /* governor: earliest next field redraw */
static uint8_t gl_dirty_field = 1;
static uint8_t gl_dirty_hud = 1;
static uint32_t gl_prev_notes;                      /* key-edge detector (levels, own edges) */
static uint8_t gl_idle_ok;                          /* LCD_IDLE re-entry guard */

/* ---- race state (main-loop domain; G1 race-modes wave) ---------------------
 * The machine: IDLE -> (REC arms + transport runs + REGATTA selected) COUNTDOWN
 * -> RACING -> DONE -> IDLE. The countdown lasts AT LEAST three beats and the
 * start ALWAYS lands on a bar edge (the s16==0 downbeat bucket); the race runs
 * GL_RACE_BARS bars and its FINISH is the GL_RACE_BEATS-th beat boundary --
 * also bar-aligned by construction. Everything advances from consumed buckets
 * on the kit_clock cadence: tick domain only, zero wall clock in the advance
 * path (R2 by construction; fm1_ms appears ONLY in presentation deadlines and
 * DBG witnesses). A stop, a pattern change away from REGATTA, or a REC retap
 * VOIDS a live run: an unfinished race is NEVER stored. Committed ghosts live
 * in the GL-PERSIST storage mirrors; the playback mirrors below are pure
 * derived state (eased positions + live flags), RAM-only. */
#define GL_RS_IDLE   0u
#define GL_RS_COUNT  1u
#define GL_RS_RACE   2u
#define GL_RS_DONE   3u
static uint8_t gl_race_arm;                       /* REC intent (tap toggles)     */
static uint8_t gl_race_st;                        /* machine state                */
static uint8_t gl_race_cd;                        /* countdown beats remaining    */
static uint8_t gl_race_go;                        /* cd done: start at bar edge   */
static uint16_t gl_race_beats;                    /* beat boundaries raced        */
static uint16_t gl_race_dist;                     /* cells advanced this race     */
static uint8_t gl_race_chops;                     /* whitewater events            */
static uint8_t gl_pat_beats[4];                   /* pattern events per beat, frozen
                                                     at race start (a mid-race pat/
                                                     mute change voids the run, so
                                                     the frozen table cannot drift
                                                     from the law consuming it)   */
static uint8_t gl_rec_ply;                        /* player events accrued in the
                                                     current beat (saturating)    */
static uint8_t gl_rec_buf[GL_RACE_BEATS];         /* the run's stream being recorded */
static uint8_t gl_rec_step;                       /* stream write cursor          */
static uint8_t gl_rec_valid;                      /* recording legal this run     */
static uint8_t gl_chop_cell;                      /* last chop cell (visual)      */
static uint32_t gl_chop_until;                    /* chop burst deadline (presentation) */
static uint32_t gl_banner_until;                  /* finish banner deadline (presentation) */
static uint8_t gl_banner_best;                    /* banner shows NEW BEST        */
static uint16_t gl_banner_score;                  /* banner/score value           */
/* ghost playback mirrors: one eased position + live flag per slot */
static uint16_t gl_gx_cell[GL_GHOST_SLOTS];
static uint16_t gl_gx_x16[GL_GHOST_SLOTS];
static uint8_t gl_gx_live[GL_GHOST_SLOTS];

/* ---- progression state (G2 wave; main-loop domain, RAM-only) --------------
 * Session telemetry consumed from the beat quantities the fusion core already
 * computes (see the tunables block above for the full design note). Every
 * field here is derived-from-consumed-buckets or presentation; NONE of it
 * feeds back into the ring, the recorder streams or the ghost arithmetic --
 * the binding regression law holds by construction. Reset rhythm: power-on
 * (static initialisers ARE the defaults) and every HOME dock (alongside
 * gl_beats/gl_laps), so the LOG page always tells the truth about THIS
 * crossing. gl_stat_delta is a plain int16_t (the mission's signed-delta
 * readout; magnitude bounded by GL_SCORE_HI so no wrap is possible);
 * gl_stat_first flags "the standing best did not exist before this finish"
 * so the readout never claims a delta over nothing. */
static uint32_t gl_stat_dist;                        /* wake cells crossed    */
static uint16_t gl_combo;                            /* current busy chain    */
static uint16_t gl_combo_best;                       /* session's longest     */
static uint8_t  gl_stat_races;                       /* finishes this session */
static int16_t  gl_stat_delta;                       /* last vs standing best */
static uint8_t  gl_stat_first;                       /* delta-over-nothing    */

/* ---- CTRL-MAP BEGIN (machine-readable; the app suite parses this block) ----
 * Every physical surface gets a real job or an explicit documented why-not
 * (owner's all-surface law). Format: SURFACE: job | unused: reason
 * BTN_OCT_DOWN: lead octave down (biased shift, clamped to the note window)
 * BTN_OCT_UP: lead octave up (biased shift, clamped to the note window)
 * BTN_FX: spray/wake effects toggle
 * BTN_SEL: HUD page cycle -- GREW from two to three pages in the G2 progression wave: activity meter -> CROSSING LOG (session telemetry: distance crossed, beats, density-weighted chain + session top, race count + personal-best delta; plus the records-board headline -- the standing persisted best with its pattern context -- and the two earned-gear lamps) -> about. Turn cycles forward; every page stays reachable (all-surface law: the SEL job EXTENDED, no new button grab)
 * BTN_ENV: held = lead lane sustains (release ramp extended while held)
 * BTN_LFO: modulation engage (S1 sound wave -- dead-button arc #2 earned): tap toggles the shared LFO; lead-lane vibrato (phase modulation, ~+-53 cents, depth proportional to pitch) + master tremolo (downward-only soft pulse); rate follows KNOB 1 tempo at two cycles per beat; HUD lamp shows the engaged state; runtime-only this wave -- engagement deliberately does NOT join the saved session (schema-v3 deferral rationale: TECHNICAL.md section 15.3)
 * BTN_EDIT: tool bench (S2 pattern-bank wave -- dead-button arc #3 earned): tap cycles the five-verb workshop wheel SHIFT -> REVERSE -> HUMANIZE -> FILL -> RESET over a RAM working copy of the SOUNDING groove; first accepted tap seeds the copy, later taps carry the edit forward, RESET hands the factory take back; the star tag on the tempo line shows the bench holding; REFUSES while the race clock is armed or live (the record economy runs on registered grooves) and any groove change (KNOB 3 / PRESETS / dock) stands it down; runtime-only BY DESIGN -- none of it joins the saved session (schema v2 stays frozen; TECHNICAL.md section 18.6)
 * BTN_GLO: tap tempo (kit clock_tap; the tapped tempo joins the saved session)
 * BTN_HOME: stop the transport and bring the boat back to the dock; docking arms an automatic session save WHEN SOMETHING CHANGED (gates still rule the write); docking also ENDS any race in progress -- an unfinished run is never stored; since the G2 progression wave the session log (distance/beats/chain/race counters) DOCKS with the boat -- fresh crossing telemetry every power-on and every dock, while the persisted records and derived gear stand (they are records, not crossing state); since S2 docking also stands the tool bench down (it edits THE groove that sounds)
 * BTN_SAVE: save the session -- arms a commit that lands at the next silence window; the SAVE lamp glows while queued and pulses ONLY when the record truly landed (GL-PERSIST block, TECHNICAL.md section 10)
 * BTN_ARP: acid-line engage (S2 sound wave -- dead-button arc #4 earned): tap toggles the resonant SVF-cascade acid line over the groove; generative masks (length/density/chord-tone/scale-offset/octave/accent/slide/mutate draws off the seed-carried stream, amb.c:1095-1176 shapes), length rides the water slot (HARBOR 12 even-lock, OPEN WATER 7 ODD -- turns against the bar by construction, REGATTA 16), flavor rides it too (Organ/Saw/Driven-Squelch), note register folds C2..B2 (amb.c:1000 shape); slide-held steps glide pitch WITHOUT a new attack; hat fires raise the accent (links always-live while engaged -- documented decision, no P_LK_HAT surface); runtime-only BY DESIGN -- engagement deliberately does NOT join the saved session (schema-v3 deferral rationale: TECHNICAL.md section 20.4)
 * BTN_SEQ: drone-bed engage (S3 sound wave -- dead-button arc #5 earned): tap toggles the sustained three-saw drone bed under the groove -- detuned saws a few cents apart plus a sub-octave sine through two cascaded low-passes (the first resonant), the filter envelope breathing every 4 bars, a slow 16-bar LFO swimming the cutoff, the kick opening the filter on every hit (links always-live while engaged -- documented decision, no P_LINKS surface); the note rides the water slot's harmonic root folded down an octave into the C1..B1 register, flavor riding the slot (Warm/Saws/Grit); step-entry sequencing ITSELF stays out of the coupled-minimum proof -- the S2 bench (EDIT) carries the contained generative verbs instead, and widening into a full sequencer surface is a future wave's decision, not this one's; runtime-only BY DESIGN -- engagement deliberately does NOT join the saved session (schema-v3 deferral rationale: TECHNICAL.md section 20.5)
 * BTN_PLAY: transport start/stop (kit clock_toggle); stopping a LIVE race voids it at once
 * BTN_REC: arm/disarm the race clock (G1): on REGATTA, one tap = one attempt -- a countdown of at least three beats that ALWAYS starts on a bar edge, four bars of racing under the density-fed regatta law, then a bar-aligned finish; a complete run becomes a ghost boat (schema v2) and arms the gated save chain; a retap or a stop voids an unfinished run (never stored) and the armed intent dies with it -- a fresh attempt taps REC again; since S2 arming is REFUSED while the tool bench holds an edit (the record economy runs on registered grooves -- empty the bench first)
 * ENC_SELECT: palette cycle (three water skins, owner-brandable later; the chosen skin joins the saved session)
 * ENC_ALGORITHM: lane-mute cycle (ALL -> kick -> hat -> bass -> lead -> ALL; the mute state joins the saved session)
 * ENC_KNOB1: tempo 60..180 BPM (kit latches per beat: C5-safe; persisted; since S1 the LFO rate ALSO follows this tempo at two cycles per beat -- documented dual-context behaviour, the knob's own job unchanged)
 * ENC_KNOB2: sea state (shimmer rows + spray density; persisted; since the P3 slice the GRAIN BED's level AND onset density ALSO ride this state -- documented dual-context behaviour exactly like KNOB1/tempo-LFO in S1, the knob's own job unchanged; since the VP wave the KICK engine's drive ALSO rides it, 1.00..1.25x scaled by the slot's kit vector -- choppy water bites harder, second documented dual-context growth, the knob's own job still unchanged)
 * ENC_KNOB3: pattern select (HARBOR / OPEN WATER / REGATTA density ladder; persisted; REGATTA is the race pattern -- arm the race clock with REC; since S2 each slot ALSO carries its own shelf of authored takes -- evolution and the earned tier ride above the knob, its own job unchanged; since the VP wave each slot ALSO shapes its drum-kit flavor -- HARBOR->House, OPEN WATER->Techno, REGATTA->Hard, numeric vectors from the studied KITS table per CREDITS.md's posture row -- third documented dual-context growth, its own job still unchanged)
 * ENC_KNOB4: lead lane trim (level 0..100%; persisted)
 * ENC_PRESETS: session preset cycle (CALM / RUN / REGATTA bundles: pattern+tempo+octave; the bundles themselves stay in RAM, the parameters they set join the saved session)
 * KEYS F3..G5 (27): player lead-line notes, MIDI 53..79 one-to-one; each firing stamps the activity ring (the boat feels the player)
 * MASTER knob: platform volume (inherited; nothing to map)
 * MIDI-IN notes: same player path as the keys (folded into the 53..79 window); MIDI clock/START/STOP: kit_clock AUTO sync leads the same ticks the boat rides
 * MIDI-IN CC / pitch-bend: unused: no controller mapping this wave (documented exclusion; TECHNICAL.md section 6)
 * SMK-37 velocity/pads/wheels: unused on this board declaration (boards=[fm1]); the platform layer inherits them for a future SMK wave
 * CTRL-MAP END */

/* ============================ AUDIO PATH BEGIN =============================
 * R3 LAW BLOCK: everything the audio ISR touches lives between these markers.
 * Scan-tested (apps/gliser/tests/test_gliser.py): no RNG token, no wall-clock
 * read, no flash, no screen. Integer arithmetic only; every function in the
 * resident closure carries the AG_RESIDENT mark so a spine-era device build
 * places the whole closure inside .audio_text (set equality with the declared
 * profile's residency.list is then enforced by the unchanged gate logic). */

AG_RESIDENT static int32_t gl_slew(int32_t cur, int32_t tgt, uint32_t shift)
{   /* floor-guarded glide: never stalls in the dead zone (measured trap class) */
    int32_t d = tgt - cur, step = d >> shift;
    if (step == 0 && d != 0) step = (d > 0) ? 1 : -1;
    return cur + step;
}

/* Lane voice state (ISR domain only). One mono voice per lane: retrigger dips
 * the level to zero (~2 ms) then commits the NEW note -- C5 by construction, no
 * clicks, no voice-steal policy needed at four mono lanes. */
typedef struct {
    uint32_t ph;                          /* phase accumulator (wraps by itself) */
    uint32_t inc;                         /* phase step per sample, from GL_INC */
    int32_t  amp;                         /* current level, Q15 */
    int32_t  amp_tgt;                     /* level target: 0 released, sustain otherwise */
    uint8_t  note;                        /* sounding note (0 = released) */
    uint8_t  dip;                         /* retrigger dip countdown (frames) */
    uint8_t  pend_note;                   /* note committed when the dip ends (0 = none) */
    uint16_t pend_lvl;                    /* its level, Q15 */
    uint8_t  wave;                        /* oscillator flavour: 0 round, 1 blip, 2 lead */
} gl_voice_t;
static gl_voice_t gl_v[4];
#define GL_LVL 16000                      /* sustain level per lane, Q15 (~-6 dBFS):
                                          * four-lane worst case stays under full scale
                                          * after the >>1 mix trim (headroom math:
                                          * TECHNICAL.md §3) */
#define GL_DIP_FRAMES 88                  /* ~2 ms retrigger dip at 44.1 kHz */

AG_RESIDENT static int32_t gl_osc(const gl_voice_t *v, uint32_t ph)
{   /* original flavours, shifts and table reads only -- no division, no float */
    int32_t s;
    switch (v->wave) {
    case 0:  s = GL_SIN[ph >> 24]; break;                              /* round: kick/bass */
    case 1:  s = GL_SIN[(ph >> 21) & 255u] / 3; break;                 /* metallic blip: hat */
    default: s = GL_SIN[ph >> 24] + (GL_SIN[(ph * 3u) >> 24] >> 2); break; /* lead: sine + odd sparkle */
    }
    return s;
}

AG_RESIDENT static uint8_t gl_shift_note(uint8_t note, uint8_t bias)
{   /* biased octave shift (BTN_OCT / presets): 2 = middle, clamped into the
     * GL_INC window -- never wrapped, never out of table range */
    int32_t n = (int32_t)note + ((int32_t)bias - 2) * 12;
    if (n < (int32_t)GL_NOTE_LO) n = GL_NOTE_LO;
    if (n > (int32_t)GL_NOTE_HI) n = GL_NOTE_HI;
    return (uint8_t)n;
}

AG_RESIDENT static void gl_voice_off(gl_voice_t *v)
{   v->note = 0; v->pend_note = 0; v->amp_tgt = 0; }

AG_RESIDENT static void gl_voice_on(gl_voice_t *v, uint8_t note, uint8_t wave, uint32_t lvl)
{   /* retrigger: dip first (C5), payload before the note flag; notes outside the
     * GL_INC window are refused (rest). A busy voice parks the new note and
     * commits it when the dip reaches zero -- nothing is ever dropped silently. */
    v->wave = wave;
    if (note < GL_NOTE_LO || note > GL_NOTE_HI) { gl_voice_off(v); return; }
    if (v->note || v->dip) {
        v->dip = GL_DIP_FRAMES;
        v->pend_note = note;
        v->pend_lvl = (uint16_t)lvl;
        v->note = 0;
        v->amp_tgt = 0;
        return;
    }
    v->note = note;
    v->inc = GL_INC[note - GL_NOTE_LO];
    v->ph = 0;
    v->amp_tgt = (int32_t)lvl;
}

#if GLISER_SPINE
static uint32_t gl_shed_left;                     /* P2 fade-out frames remaining */
#endif

/* ---- the shared LFO (S1 sound wave; ISR domain only) -----------------------
 * One phase accumulator, advanced per rendered sample WHILE ENGAGED: phase
 * spans 2^32 per cycle and reads through the SAME const GL_SIN table as every
 * oscillator -- no new entropy source, no clock read, R3 holds by construction.
 * gl_lfo_inc is refetched per block from the kit's own clk_tempo (volatile,
 * written main-loop by KNOB 1 / presets / tap): the modulation rides the
 * music's grid at GL_LFO_CYCLES_PER_BEAT cycles per beat. The engage flag is
 * main-loop-written (gl_panel); while disengaged NOTHING below executes beyond
 * one predictable branch -- the mod-off render path stays bit-identical to the
 * pre-S1 engine (the golden-audio fixture witnesses exactly that). */
static uint32_t gl_lfo_ph;                           /* LFO phase (ISR domain) */
static uint32_t gl_lfo_inc;                          /* per-sample step, from clk_tempo */

/* ---- HYP-slice state (P3 wave; ISR domain only, section 16.2) --------------
 * TWO fixed-seed recurrences stand in for the studied noise engine (KB 2.5):
 * the texture stream (advanced once per RENDERED SAMPLE inside gl_render) and
 * the event stream (advanced once per SIXTEENTH inside gl_tick). Neither is an
 * entropy source -- both states are pure functions of the render/tick history,
 * so double-run witnesses stay byte-identical (R3 strengthened form: no clock
 * read, no OS variability, seed-carried by construction). The envelope states
 * are volatile because the main-loop quiet-check reads them (same aligned-load
 * culture as the voice-state cast there); the stream/drift states never leave
 * the ISR.
 * Bounds on every quantity below are proven in the app suite's SliceLaw
 * mirrors (adversarial simulation of the exact expressions) and summarized in
 * the tunables block. */
static uint32_t gl_nz = GL_NZ_SEED;                      /* texture-stream state */
static uint32_t gl_hr = GL_HR_SEED;                      /* event-stream state   */
static int32_t  gl_gp, gl_gq;                         /* pink-cascade states   */
static int32_t  gl_gr;                                /* brown-depth state     */
static volatile int32_t gl_bed_env;                   /* bed envelope (slewed) */
static volatile int32_t gl_pump_env;                  /* kick-pump envelope    */
static volatile int32_t gl_imp_env;                   /* crackle-grain envelope*/
static int8_t   gl_drift_off;                         /* harmonic-centre offset*/
static uint8_t  gl_drift_bars = (uint8_t)GL_DRIFT_INIT;/* bars left until move */
static uint32_t gl_bar_ct;                            /* bars consumed (trace) */

#if GL_VP_DRUMS
/* ---- VP wave: drum-synthesis engines (voice-parity wave, 2026-12-25) -------
 * HYP-class drum voices in THIS engine's integer discipline. The signal-flow
 * math mirrors the pinned study clone fm1-HYP1 @ 825bf72 app/dsp/amb.c
 * (GPL-3.0-only; the credits line of record lives in CREDITS.md):
 *   kick  -- sine sweeping from k_start x its note down to the note
 *            (amb.c:1312-1323), click transient with ~2 ms fall (amb.c:3084,
 *            3104), rumble = slow envelope minus fast one over low-passed
 *            noise plus a note-rate sine (amb.c:3085-3093), soft-knee drive
 *            (concept amb.c:3095 fm_tanhf; curve ORIGINAL piecewise here),
 *            sidechain duck set on every hit (amb.c:1321-1322), applied to
 *            the tonal bus only, recovery ~3 sixteenths (amb.c:1750,
 *            3139-3151; the grain bed keeps its OWN pump -- amb.c:3152-3156
 *            ducks noise harder than the mix, same doctrine as slice A1);
 *   hats  -- four squares at the TR-808 inharmonic ratios 304.4/369.6/522.7/
 *            800 Hz (amb.c:983 HAT_INC, verbatim ratios) times the kit metal
 *            factor, plus kit noise through a Chamberlin SVF high-pass
 *            (amb.c:2938-2943), attack softening + exponential decay
 *            (amb.c:2948-2949); closed-hit re-fire resets the voice (the
 *            studied choke needs two hat lanes; this bank has one --
 *            documented exclusion);
 *   kits  -- parameter vectors whose NUMERIC values are verbatim from
 *            KITS[8] (amb.c:581-614: Hypno/House/Techno/Acid/Break/Minimal/
 *            Hard/808, names amb.c:159). Slot shapes the flavor:
 *            HARBOR->House, WATER->Techno, REGATTA->Hard. Kick duck depth
 *            = min(0.55 x kit.duck, 0.85) exactly as amb.c:3130; crush is
 *            the studied hold-and-step bit-crush of the drums' own addition
 *            (amb.c:3160-3180), Hard 0.25 / Break 0.6 only.
 * DELIBERATELY UNUSED here (truthful list, TECHNICAL.md VP section): snare /
 * clap / perc lanes (this bank has four lanes: kick/hat/bass/lead), break-
 * CHOP ghost hits and rolls (amb.c:1412,1452-1475 -- they would move the
 * published event COUNTS the race economy's conservation identity depends
 * on; witnesses [5]/[6] stay byte-stable by construction), swing sample-
 * exact waits (no swing surface exists yet), open-hat lane + choke.
 * PRECISION DOC (the owner's "same math" law): every exponential-family
 * constant is computed OFFLINE at full precision into Q24/Q32 integers
 * (RULES.md "compute constants on your computer"); per-sample ops keep
 * guard bits (int64 products wherever magnitude demands -- multiplication
 * is legal, 64-bit DIVISION never appears). Coefficient refresh rides
 * control-rate boundaries (per fire event, per tick, per block), the
 * studied architecture's own chunking lesson (amb.c:441-476 threading,
 * 32-sample coefficient refreshes amb.c:2628,2743). Float-native remains
 * FEASIBLE on pi32v2 silicon (measured 2026-12-25: JieLi clang 4.0.1
 * -target pi32v2 compiles float and pulls __addsf3/__mulsf3/__floatsisf,
 * all present in the AC79 SDK libcompiler_rt.a which fm1-base links --
 * build.py:671); SubCore's no-float rule stands until a platform act, so
 * this wave ships the integer re-expression with offline-exact coefficients
 * and documents the float path as the owner-gated option. */
typedef struct {
    uint32_t ph;          /* Q32-turns phase (gl_v culture)                  */
    int32_t  inc;         /* current pitch step Q32; glides toward inc_end   */
    int32_t  inc_end;     /* the note's exact-rational step (GL_INC entry)   */
    int32_t  amp;         /* Q15 amplitude envelope (exponential per sample) */
    int32_t  adec;        /* Q24 multiplicative decay, per kit               */
    int32_t  att;         /* Q15 attack softening (rises 0.25/sample)        */
    int32_t  ck;          /* Q15 click amount (~2 ms fall, amb.c:3104)       */
    int32_t  cka;         /* Q15 click level, per kit                        */
    int32_t  r1, r2;      /* Q15 rumble slow/fast envelopes (init k_rumble)  */
    int32_t  rl1, rl2;    /* Q15 rumble noise-follow states (0.012 poles)    */
    uint32_t rp;          /* Q32 rumble note-sine phase                      */
    int32_t  kdrop;       /* Q15 pitch-drop glide coefficient, per kit       */
    int32_t  kdrv;        /* Q12 drive gain, kit x sea-state modulation      */
    int32_t  knorm;       /* Q15 drive normalisation, per kit (amb.c:3079)   */
    int32_t  krum;        /* Q15 rumble amount (0: the rumble path sleeps)   */
    uint8_t  on;          /* engine active                                   */
} gl_kick_t;
typedef struct {
    uint32_t mph[4];      /* the four square phases, Q32 turns               */
    uint8_t  hkit;        /* kit row into GL_KIT_HINC (set at fire + block)  */
    int32_t  x1, x2;      /* Chamberlin SVF states, Q15                      */
    int32_t  hpq;         /* SVF coefficient Q15: 0.72 fixed (no tune knob   */
                          /* exists here; amb.c's clamp band never exceeds   */
                          /* 1.1 only WITH a tune surface -- ours cannot)    */
    int32_t  amp;         /* Q15 envelope                                    */
    int32_t  adec;        /* Q24 decay, per kit                              */
    int32_t  att;         /* Q15 attack softening (0.3 rise, amb.c:2949)     */
    int32_t  hnoise;      /* Q15 noise mix, per kit                          */
    uint8_t  on;
} gl_hat_t;
/* Kick envelope decay + hat decay: exp(-6.9 / ((k_dec0 + k_dec1 x 0.5) x SR))
 * and exp(-6.9 / ((0.015 + 0.1 x 0.5) x h_dec x SR)) at the FIXED decay
 * midpoint 0.5 (GLISER has no per-lane Decay surface yet -- truthful list);
 * SR = 44100. Q24 keeps the long tails exact where Q15 would drift ~9%
 * over 1000 samples (the measured quantisation trap class, blueprint R2). */
static const int32_t GL_KIT_ADEC24[8] = {
    16772217, 16772842, 16770123, 16771112, 16769141, 16766925, 16771251, 16774830 };
static const int32_t GL_KIT_ADECH24[8] = {
    16736880, 16740543, 16719623, 16732404, 16710043, 16696641, 16726811, 16726811 };
/* Hat metal increments: round(ratio x h_metal / SR x 2^32), ratios verbatim
 * from amb.c:983 {304.4, 369.6, 522.7, 800.0}; h_metal verbatim per kit. */
static const uint32_t GL_KIT_HINC[8][4] = {
    { 29645987u,  35995916u,  50906562u,  77913239u },  /* Hypno  x1.0  */
    { 37057484u,  44994895u,  63633203u,  97391549u },  /* House x1.25 */
    { 45951280u,  55793670u,  78905172u, 120765520u },  /* Techno x1.55*/
    { 29645987u,  35995916u,  50906562u,  77913239u },  /* Acid  x1.0  */
    { 38539784u,  46794691u,  66178531u, 101287211u },  /* Break x1.3  */
    { 41504382u,  50394283u,  71269187u, 109078535u },  /* Minimal x1.4*/
    { 23716790u,  28796733u,  40725250u,  62330591u },  /* Hard  x0.8  */
    { 34092886u,  41395304u,  58542547u,  89600225u },  /* 808   x1.15 */
};
/* Remaining kit fields, verbatim numerics -> house Q formats (derivations
 * mirrored independently in the app suite's KitTableDerivation test):
 * k_start Q8 | k_drop Q15 | k_click Q15 | k_drive Q12 | norm Q15
 * (0.85/min(1+0.25(d-1),1.6)) | k_rumble Q15 | h_noise Q15 | duck Q15
 * (min(0.55x,0.85)) | crush Q8. */
static const int32_t GL_KIT_KSTART[8] = { 1280, 819, 1792, 1024, 1536, 1024, 2048, 563 };
static const int32_t GL_KIT_KDROP[8]  = { 52, 36, 79, 46, 72, 59, 92, 23 };
static const int32_t GL_KIT_CKA[8]    = { 8192, 3932, 13107, 11469, 14746, 16384, 19661, 2621 };
static const int32_t GL_KIT_KDRV[8]   = { 4096, 2458, 6554, 5120, 10240, 4096, 13107, 2048 };
static const int32_t GL_KIT_KNORM[8]  = { 27853, 30948, 24220, 26214, 20257, 27853, 17970, 31832 };
static const int32_t GL_KIT_KRUM[8]   = { 0, 0, 19661, 0, 6554, 0, 29491, 0 };
static const int32_t GL_KIT_HNOISE[8] = { 19661, 29491, 11469, 19661, 32768, 9830, 26214, 16384 };
static const int32_t GL_KIT_DUCK[8]   = { 18022, 22528, 19825, 18022, 18022, 25231, 23429, 20726 };
static const uint8_t GL_KIT_CRUSHQ8[8]= { 0, 0, 0, 0, 154, 0, 64, 0 };
/* Slot -> kit flavor (musical naming stays musical; zero new HUD strings):
 * HARBOR's round wake gets House, OPEN WATER's rolling groove gets Techno
 * (the rumble+drive signature), REGATTA's industrial race gets Hard. */
static const uint8_t GL_SLOT_KIT[3] = { 1, 2, 6 };
#define GL_VP_KICK_LVL 13000   /* Q15 bus budget for the kick (proven bound  */
                               /* below: clip 20480 x norm x lvl >> 2x double */
                               /* shift <= 7900)                             */
#define GL_VP_HAT_LVL   9000   /* Q15 bus budget for the hats (<= 4505)      */
#define GL_MIX_GAIN_Q15 16384  /* post-sum unity trim: worst-case ledger     */
                               /* 31998 lanes + 2775 bed + 12400 drums       */
                               /* = 47173 x 0.5 = 23586 < 32767 EXACT,       */
                               /* mirror-proven in the app suite's           */
                               /* VpHeadroomLedger test. Downstream tremolo  */
                               /* and shed fades stay downward-only.         */
static gl_kick_t gl_kick;
static gl_hat_t  gl_hat;
static volatile int32_t gl_duck_q24;   /* sidechain env: 1<<24 at a kick hit */
static int32_t gl_duck_dec_q24;        /* recovery coefficient, per tick     */
static uint8_t gl_kit_idx;             /* per-block kit snapshot (ISR-local) */
static uint8_t gl_crush_cnt;           /* crush hold counter                 */
static int32_t gl_crush_held;          /* crush held sample                  */
#endif /* GL_VP_DRUMS */

/* ===================== VP wave stages 2-4: synth layers ====================
 * RAM MATH -- SHOWN BEFORE IMPLEMENTATION (wave directive):
 *   gl_acid_t    64 B  (3 phases Q32, inc/inc_t/amp/amp_t/env/edec/acc,
 *                       gate_left, s[4] TPT states Q15, note/flavor/sliding/on)
 *   masks        42 B  (gate/accent/slide u16 x3 = 6, off/oct i8 x32 = 32,
 *                       pos/len u8 x2 = 2, anchor u8 = 1, sel-seen u8 = 1)
 *   mask stream  4 B   (gl_ar, own seed -- same footprint class as gl_hr)
 *   --> stage 2 growth ~110 B .data/.bss: RAM prior 19184 -> ~19294 EXPECTED
 *       (measured at the device gate; pool stays FLAT 43008; carve .audio_text
 *       grows with code, disclosed there vs prior 3940; image likewise).
 *   Tables (GL_SYN_SVF_ACID 1 KiB, flavor rows) are CONST -- flash/rodata,
 *   never RAM/pool. Schema v2 UNTOUCHED: engagement flags are runtime-only
 *   (same verdict culture as S1 LFO / S2 bench; TECHNICAL.md section 20.4).
 * Citations of record (pinned clone fm1-HYP1 @825bf72, app/dsp/amb.c):
 *   masks/steps  amb.c:1096-1176 (ac_roll/ac_publish/ac_regrow/ac_mutate/
 *                  acid_step: densities, +0.3 step-0 bias, chord-tone 0.8,
 *                  oct 0.55-zero, accent 0.3, slide x0.007, mutate at loop end)
 *   note register amb.c:997-1004 (acid_note fold; base register C2..B2)
 *   voice/render  amb.c:2727-2858 (render_acid: 32-sample control-rate refresh
 *                  amb.c:2743 chunking lesson, cutoff oct expression, k1 =
 *                  1.45-1.38*res amb.c:2735, stage2 fc*1.15 k=1.2, squelch
 *                  drive between stages, ~4 ms edges amb.c:2843, slide glide
 *                  ~50 ms amb.c:2749, velocity 120/90 amb.c:1160 midi vel)
 *   TPT SVF       amb.c:766-781 (svf_coefs tan-warp + svf_lp Zavalishin)
 *   BLEP saw      amb.c:902-913 (concept studied; OUR integer re-expression
 *                  uses a PHASE-normalised edge width (1/8 turn) instead of
 *                  amb.c's per-sample dt -- documented deviation, no division)
 * ============================================================================ */
#if GL_VP_SYNTH

#define GL_SYN_AR_SEED    0x3D4E5F60u  /* mask-stream seed (ours; NR canon)   */
/* Authored parameters -- GLISER has no per-parameter surfaces for these; the
 * truths go on the deliberately-unused list (TECHNICAL.md section 20.4).
 * Midpoint culture, same verdict as the kit-decay 0.5 (section 19). */
#define GL_SYN_LEN_HARBOR  12u   /* round wake: even lock to the bar          */
#define GL_SYN_LEN_WATER    7u   /* rolling water: ODD -- turns against the
                                  * 16-step bar by construction (polyrhythm,
                                  * wave directive); the showcase signature   */
#define GL_SYN_LEN_REGATTA 16u   /* industrial race: locked to the bar        */
#define GL_SYN_DENS     141u   /* 0.55 x 256 = 140.8 -> 141 (Q8 thresholds)  */
#define GL_SYN_DENS_HI  218u   /* step-0 bias: min(0.55+0.3, 1.0) x 256      */
#define GL_SYN_CHORD    205u   /* 0.8 x 256 = 204.8                          */
#define GL_SYN_OCTZ     141u   /* octave zero: 0.55 x 256                    */
#define GL_SYN_ACCP     77u    /* accent: 0.3 x 256 = 76.8                   */
#define GL_SYN_SLIDEP    90u   /* slide: SLIDE authored 50 -> 50x0.007=0.35  */
#define GL_SYN_MUTP      32u   /* mutate: MUT authored 40 -> 40x0.0025=0.10  */
                               /* + 0.05 x evolve; evolve proxy authored 0.5 */
                               /* midpoint (no evolve surface) -> p=0.125    */
#define GL_SYN_DEGN      6u    /* chord-tone degrees: 2*irand(6) family      */
/* Degree table: 2*{0..5} semitone stack over the anchor (ADAPTED from
 * amb.c's scale steps[]: GLISER carries no scale engine; ORIGINAL integers
 * under the KB 2.x pool-principle, cited not copied). */
static const int8_t GL_SYN_DEG[8] = { 0, 2, 4, 6, 8, 10, 12, 14 };
/* Envelope decay constants (offline-exact, derivations in the generator's
 * sibling script scratch/synconsts.py -- mirrored in the app suite):
 *   dec midpoint 0.3394 s = 0.06 x 2^(50x0.05)  (P_AC_DEC authored 50)
 *   edec = exp(-6.9 x 32 / (dec x SR)) Q24      (amb.c:1163 shape)
 *   accent variant x0.6 decay (amb.c:1163): 0.2036 s */
#define GL_SYN_EDEC_Q24     16531544
#define GL_SYN_EDEC_ACC_Q24 16369765
#define GL_SYN_GLIDE_Q15    39      /* 0.0012 slide glide rate (amb.c:2749)  */
#define GL_SYN_EDGE_Q15     197     /* 0.006 amplitude edge ~4 ms (amb.c:2843)*/
/* Velocity mapping: amb.c:2736 vel = 0.75 + 0.5*accamt*acc with acc in {0,1}
 * (accamt authored 0.5, midpoint) -> normal 0.75, accent 1.0. The midi(0x93,
 * n, acc?120:90) velocities at amb.c:1160 are the MIDI-OUT message -- GLISER
 * carries no MIDI-out leg here, so the AUDIO gain carries the accent weight.
 * Continuous in acc (the hat-link amount lands BETWEEN the two poles):
 *   vel_q15 = 24576 + ((acc_q15 * 8191) >> 15)   -> 0.75 .. 1.0, one mul-shift */
#define GL_SYN_VEL_N_Q15    24576   /* 0.75 x 32768                          */
#define GL_SYN_VEL_SPAN_Q15 8191    /* 1.0 - 0.75 in Q15                     */
#define GL_SYN_LKHAT_Q15    19661   /* hat-link accent ADDS to accent value  */
                                    /* (amb.c:1158 shape; amount authored    */
                                    /* 0.6 -- no P_LK_HAT surface, truthful) */
#define GL_SYN_BASE_Q4      53      /* cutoff base 3.3125 oct above 60 Hz    */
                                    /* (P_AC_CUT authored 50 -> x0.066)      */
#define GL_SYN_ENVMOD_Q4    48      /* envelope sweep 3.0 oct (P_AC_ENV 50   */
                                    /* -> x0.06)                             */
#define GL_SYN_ACC_PUSH_Q4  16      /* accent cutoff push: amb.c:2739's two  */
                                    /* accent terms (envmod*(1+accamt*acc)   */
                                    /* and 1.2*accamt*acc*env) MERGED into   */
                                    /* one authored push, documented         */
                                    /* deviation -- GLISER has no P_AC_ACC   */
                                    /* surface; accamt folded into the push  */
#define GL_SYN_ACID_LVL      5000   /* Q15 bus budget -- PROVISIONAL pending */
                                    /* the measured level walk vs hyp-renders/ */
                                    /* acid.wav (TECHNICAL.md section 20.4).  */
                                    /* BOUND CHAIN (final, per flavor; the    */
                                    /* simultaneous worst is DRIVEN+accent):  */
                                    /*  1. osc raw <= 62260 DECLARED (Organ   */
                                    /*     drawbar sum .95+.475+.285+.19      */
                                    /*     verbatim amb.c:2817; Sub 55705,    */
                                    /*     Square 45926, Fifth 43007 all      */
                                    /*     smaller; the BLEP-ish edge blend    */
                                    /*     never exceeds the raw ramp +-32768) */
                                    /*  2. prescale >>2 into the filter       */
                                    /*     domain (<= 15565) so EVERY Q15-coef */
                                    /*     x state product stays < 2^31 under  */
                                    /*     the +/-32767 state clamp: largest   */
                                    /*     real LP coefficient 32768 x 55522   */
                                    /*     (stage-2 v3 worst) = 1.8e9 (16%     */
                                    /*     margin); the two-product sums split */
                                    /*     shift so no intermediate doubles it */
                                    /*  3. the stage-1 ring NEVER reaches the  */
                                    /*     drive raw: the resident soft-knee   */
                                    /*     asymptote +-20480 caps it before    */
                                    /*     normalisation (amb.c:2836 tanh and  */
                                    /*     /min(adrv,1.3) mirrored)            */
                                    /*  4. stage-2 output CLAMPED +-32767      */
                                    /*     (declared safety net; bites only on */
                                    /*     resonance transients that would    */
                                    /*     clip downstream anyway)             */
                                    /*  => worst chain: 32767 x amp(unity)     */
                                    /*     x vel_a(unity) -> (t>>3)xg>>12 with */
                                    /*     g<=47514 (Driven 1.45 verbatim)     */
                                    /*     x LVL 5000  =>  |contribution|      */
                                    /*     <= 7248 (staged-exact; the suite's  */
                                    /*     ledger mirror computes it from these */
                                    /*     same parsed constants)              */
                                    /* SHIPPED ledger (post-trim sums, parsed   */
                                    /* from app.c by the mirror): 15145 pre-acid */
                                    /* + 7248 acid = 22393; x GL_MIX_GAIN 0.5   */
                                    /* => OUT 11196 < 32767 EXACT (66% margin), */
                                    /* inside the documented 24000 planning     */
                                    /* band. Duck, tremolo and shed fades are   */
                                    /* all downward-only: acid shrinks under    */
                                    /* them, never grows. Every staged          */
                                    /* intermediate verified < 2^31 by the      */
                                    /* AcidVoiceBounds adversarial sim.         */
/* Flavor rows: (drive-gain Q12 = (1.6+1.5xres)xadrv @ res 0.35, normalise
 * Q15 = 1/min(adrv,1.3) (amb.c:2836), level g Q15 VERBATIM from ACID_SOUND
 * amb.c:653-666, osc kind). Osc kinds: 0 saw, 1 square, 2 sub (saw + square
 * an octave down), 3 bleep (sine), 4 fifth (saw + a 3/2 slave), 5 organ
 * (drawbars). Subset of the studied 16 as RAM/CPU allows (directive):
 * Sync/Pluck/PWM/Chip/Trance/Bell/Laser/Fold excluded -- truthful-list
 * entry with reasons in TECHNICAL.md section 20.4. The FIFTH slave runs at
 * an EXACT 3/2 (shift) instead of amb.c's 1.49831 (a 0.24% detune,
 * inaudible in flavour, zero multiplication sites) -- documented deviation. */
#define GL_SYN_F_SAW 0
#define GL_SYN_F_SQR 1
#define GL_SYN_F_SUB 2
#define GL_SYN_F_BLEEP 3
#define GL_SYN_F_FIFTH 4
#define GL_SYN_F_ORGAN 5
typedef struct {
    int32_t drv_q12;    /* drive gain between the stages (Q12)               */
    int32_t nrm_q15;    /* /min(adrv,1.3) normalisation (Q15)                */
    int32_t g_q15;      /* flavour level, verbatim numerics (Q15)            */
    uint8_t osc;
} gl_syn_flavor_t;
static const gl_syn_flavor_t GL_SYN_ACID_FLAVOR[7] = {
    {  8704, 32768, 32768, GL_SYN_F_SAW   },  /* Saw    adrv 1.0  g 1.0  */
    {  8704, 32768, 32768, GL_SYN_F_SQR   },  /* Square adrv 1.0  g 1.0  */
    { 13056, 25206, 47514, GL_SYN_F_SAW   },  /* Driven adrv 1.5  g 1.45 */
    {  9574, 29789, 31130, GL_SYN_F_SUB   },  /* Sub    adrv 1.1  g 0.95 */
    {  7834, 36409, 27853, GL_SYN_F_BLEEP },  /* Bleep  adrv 0.9  g 0.85 */
    {  9574, 29789, 27853, GL_SYN_F_FIFTH },  /* Fifth  adrv 1.1  g 0.85 */
    {  8704, 32768, 31130, GL_SYN_F_ORGAN },  /* Organ  adrv 1.0  g 0.95 */
};
/* Slot -> flavor row (musical naming: HARBOR's round wake gets warm
 * drawbar Organ, OPEN WATER's rolling groove the classic Saw, REGATTA's
 * industrial race the driven 1.5x Squelch). Slot->length above tells rest. */
static const uint8_t GL_SYN_SLOT_FLAVOR[3] = { 6u, 0u, 2u };
/* Slot -> mask length (sixteenths) and note anchor (the C2..B2 register home,
 * amb.c:1000 "the root: C2 .. B2"; anchors are AUTHORED per slot -- musical
 * naming, D2/C2/E2 -- GLISER carries no chord engine, truthful list). */
static const uint8_t GL_SYN_SLOT_LEN[3]    = { GL_SYN_LEN_HARBOR, GL_SYN_LEN_WATER,
                                               GL_SYN_LEN_REGATTA };
static const uint8_t GL_SYN_SLOT_ANCHOR[3] = { 38u, 36u, 40u };

typedef struct {
    uint32_t ph;        /* carrier phase, Q32 turns                          */
    uint32_t ps;        /* secondary phase (sub square / fifth slave), Q32   */
    int32_t  inc;       /* current increment, Q32 turns/sample               */
    int32_t  inc_t;     /* glide target                                      */
    int32_t  amp;       /* Q15 amplitude envelope                            */
    int32_t  amp_t;     /* Q15 target                                        */
    int32_t  env;       /* Q15 cutoff envelope                               */
    int32_t  edec;      /* Q24 envelope decay (normal or accent variant)     */
    int32_t  acc;       /* Q15 accent amount (0 | velocity-accent | lk)      */
    int32_t  gate_left; /* samples of gate remaining; -1 = slide-held        */
    int32_t  s[4];      /* two TPT SVF states (Q15-ish), stages 1 and 2      */
    uint8_t  cb;        /* cutoff bucket 0..31 (refreshed every 32 samples)  */
    uint8_t  note;      /* sounding note (GL_INC window)                     */
    uint8_t  flavor;    /* row into GL_SYN_ACID_FLAVOR                       */
    uint8_t  sliding;   /* glide WITHOUT a new attack (amb.c:1149)           */
    uint8_t  on;        /* voice active                                      */
} gl_acid_t;
static gl_acid_t gl_acid;
static volatile uint8_t gl_acid_on = 0;   /* BTN_ARP engage (dead-button arc
                                           * #4 earned; main-loop write, ISR
                                           * read -- same culture as gl_mod_on;
                                           * runtime-only BY DESIGN)          */
static uint16_t gl_ac_gate, gl_ac_accent, gl_ac_slide;   /* the masks        */
static int8_t   gl_ac_off[16];             /* per-step scale offsets          */
static int8_t   gl_ac_oct[16];             /* per-step octave draws           */
static uint8_t  gl_ac_pos, gl_ac_len;      /* step cursor / length            */
static uint8_t  gl_ac_anchor;              /* harmonic anchor (C2..B2 base)   */
static uint8_t  gl_ac_sel_seen = 255u;     /* regrow sentinel (slot/engage)   */
static uint32_t gl_ar = GL_SYN_AR_SEED;    /* mask stream (tick-domain only)  */

/* Regrow / roll macros -- INLINE ONLY (no new resident symbols; residency
 * SET stays 17/17). Bit-fields are DISJOINT slices of one advance (the
 * gl_hr documentation precedent, gl_tick): gate/off from the first, the
 * rest from a second advance; LCG cross-byte correlation is weak in the
 * high bytes and the streams are seed-carried (determinism intact). */
#define GL_AC_ADV() (gl_ar = gl_ar * GL_NZ_MUL + GL_NZ_ADD)
#define GL_AC_ROLL(ST)                                                    \
    do {                                                                  \
        GL_AC_ADV();                                                      \
        uint8_t r0 = (uint8_t)(gl_ar >> 16);                              \
        uint8_t r1 = (uint8_t)(gl_ar >> 24);                              \
        gl_ac_gate = (r0 < ((ST) == 0u ? GL_SYN_DENS_HI : GL_SYN_DENS))   \
                   ? (uint16_t)(gl_ac_gate | (1u << (ST)))                \
                   : (uint16_t)(gl_ac_gate & ~(uint16_t)(1u << (ST)));    \
        gl_ac_off[ST] = (int8_t)(r1 < GL_SYN_CHORD                        \
                   ? GL_SYN_DEG[(r0) & 7u]                                \
                   : (int8_t)(r1 % 12u));                                 \
        GL_AC_ADV();                                                      \
        uint8_t r2 = (uint8_t)(gl_ar >> 16);                              \
        uint8_t r3 = (uint8_t)(gl_ar >> 24);                              \
        gl_ac_oct[ST] = (int8_t)(r2 < GL_SYN_OCTZ                         \
                   ? 0 : (int8_t)(1u + (r2 % 3u)));                       \
        gl_ac_accent = (r3 < GL_SYN_ACCP)                                 \
                   ? (uint16_t)(gl_ac_accent | (1u << (ST)))              \
                   : (uint16_t)(gl_ac_accent & ~(uint16_t)(1u << (ST)));  \
        gl_ac_slide = ((gl_ar >> 8) < GL_SYN_SLIDEP)                      \
                   ? (uint16_t)(gl_ac_slide | (1u << (ST)))               \
                   : (uint16_t)(gl_ac_slide & ~(uint16_t)(1u << (ST)));   \
    } while (0)
#define GL_AC_REGROW()                                                    \
    do {                                                                  \
        gl_ac_gate = 0; gl_ac_accent = 0; gl_ac_slide = 0;                \
        for (uint8_t _st = 0u; _st < 16u; _st++) GL_AC_ROLL(_st);         \
    } while (0)

/* ---- DRONE BED state (stage 3; amb.c:914-933 bass struct + render_bass
 * 2601-2724 mirror, integer Q-format re-expression). THREE detuned saws
 * (-9/0/+9 cents, ratios VERBATIM amb.c:2621-2623 via GL_SYN_DRONE_INC) +
 * a sub-octave sine (sp advances at i1/2, amb.c:2694) through TWO cascaded
 * TPT low-passes -- the FIRST resonant (GL_SYN_SVF_DRONE stage1 k=1.0, the
 * amb.c:928 static-init reso_k; the P_DR_RES-derived 0.879 variant is a
 * documented exclusion, no Reso surface here) -- then the light drive
 * (POST-cascade per amb.c:2712, UNLIKE the acid's between-stages squelch:
 * shared resident soft-knee curve, own gains). Envelope: linear attack over
 * de_atk_s(25)=0.0447 s (amb.c:166,3253-3257), exponential decay
 * de_dec_s(55)=1.1926 s (amb.c:167,3259), retriggered every 4 bars
 * (AUTHORED from TRIG_BARS {0,1,2,4,8,0}, amb.c:1408-1430 -- GLISER carries
 * no chord engine, so the per-chord trigger folds onto the bar tide) and on
 * regrow. Note = the slot's harmonic anchor folded DOWN an octave into the
 * C1..B1 register home (anchors 38/36/40 -> 26/24/28, all inside the
 * GL_SYN_DRONE_INC window), glided at the studied 0.6 s time constant
 * (GLIDE_K, amb.c:929 + 2616). Kick opens the filter: lk envelope set on
 * every kick hit (amb.c:1362 vel-capture shape, vel AUTHORED 0.9), decaying
 * exp(-n/(tau*SR)) tau=0.10 s (amb.c:3235 with P_LK_KICK=50 -> ak=0.5),
 * pushing the cutoff up to +2.0 octaves (amb.c:2633 with the same 0.5).
 * LFO: DEFAULT 16-BAR sine on the cutoff (directive; ladder
 * LFO_RATE_BEATS{1..128} amb.c:144, index 6 = 64 beats; lfo_step law
 * amb.c:752 re-expressed as a per-block refetched Q32 increment, the
 * gl_lfo_inc culture). P_BASSOCT +/-3, the other LFO shapes/targets, the
 * duck/motion/brk/arcm cutoff couplings, bass_vol/lv (AUTHORED 1.0) and the
 * Reese/Hoover +-24c pair, Pulse width-wander, FM/Metal sine_any+mph,
 * Square, Fifths and Sync slave-reset oscillators are DELIBERATELY UNUSED
 * (truthful list, TECHNICAL.md section 20.5). Engagement = BTN_SEQ
 * (dead-button arc #5 earned), runtime-only BY DESIGN (schema v2 frozen).
 *
 * RAM MATH (shown before implementation, house law): the struct below is
 * 12 (ph[3]) + 4 (sph) + 4 (note_q8) + 4 (tgt_q8) + 4 (amp) + 4 (env) +
 * 4 (lk) + 16 (s[4]) + 4 (cb/flavor/on/env_up packed) + 4 (lfo_ph) = 60 B;
 * plus gl_drone_on/glp_sel_seen/glp_tb16/glp_drun_seen = 4 B of globals and
 * the per-block lfo increment refetch (register). Prior RAM .data+.bss
 * 19184 -> EXPECTED ~19248 (+64 B incl. alignment padding); POOL stays FLAT
 * 43008 (nothing allocates from the pool); tables are CONST (flash/carve
 * side, measured at the device gate). ZERO new AG_RESIDENT marks: everything
 * expands inline in the render/tick/quiet-word/panel paths -- the residency
 * SET stays 17/17.
 * GL_KIT_ADEC24 / acid-edec precedent -- accumulating quantities, exact long
 * tails): the Q24 filter-envelope decay AND the Q24 kick-link decay (chip-law
 * declared-site total grows 10 -> 12, disclosed in the PR + suite pin); every
 * other product is int32-proven in the bound chain below. */
typedef struct {
    uint32_t ph[3];     /* the three detuned saw phases, Q32 turns          */
    uint32_t sph;       /* sub-octave sine phase, Q32 (advances at i1/2)    */
    int32_t  note_q8;   /* current glide note, Q8 semitones (absolute)      */
    int32_t  tgt_q8;    /* target note, Q8 semitones                        */
    int32_t  amp;       /* Q15 amplitude envelope                           */
    int32_t  env;       /* Q15 filter envelope (0..32767 = 0..1)            */
    int32_t  lk;        /* Q15 kick-link envelope                           */
    int32_t  s[4];      /* two TPT SVF states, stages 1 and 2               */
    uint8_t  cb;        /* cutoff bucket 0..31 (refreshed every 32 samples) */
    uint8_t  flavor;    /* row into GL_SYN_DRONE_FLAVOR                     */
    uint8_t  on;        /* voice active                                     */
    uint8_t  env_up;    /* envelope attacking                               */
    uint32_t lfo_ph;    /* LFO phase, Q32 (per-sample advance)              */
} gl_drone_t;
static gl_drone_t gl_drone;
static volatile uint8_t gl_drone_on = 0;  /* BTN_SEQ engage (dead-button arc
                                          * #5 earned; main-loop write, ISR
                                          * read -- same culture as gl_acid_on;
                                          * runtime-only BY DESIGN)          */
static uint8_t glp_sel_seen = 255u;       /* regrow sentinel (slot/engage)   */
static uint8_t glp_tb16;                  /* sixteenth tide for the 4-bar
                                          * envelope retrigger (tick domain) */
static uint8_t glp_drun_seen;             /* transport-rise sentinel: the bed
                                          * re-grows when the clock comes back
                                          * up (stop kills it through the
                                          * exact-zero arrival; a dead bed
                                          * must NOT stay dead across a
                                          * restart -- event-culture parity
                                          * with the kick engine)          */
static uint32_t glp_lfo_inc;              /* per-sample LFO step, refetched
                                          * per block from clk_tempo (the
                                          * gl_lfo_inc culture; multiply-only,
                                          * no 64-bit division)              */

/* Flavour rows: the DRONE_SOUND subset (amb.c:635-648) that fits RAM/CPU,
 * quantised OFFLINE-EXACT (scratch/synconsts2.py, Decimal ROUND_HALF_UP;
 * drift-guarded in the app suite). Fields: saw/sub levels Q15, drive gain
 * Q12 (= q12(1.4 x DS->drive, amb.c:2608 dest!=3 branch)), level g Q15
 * (= q15(0.36 x DS->g / min(1+0.15x(drive-1),1.3), amb.c:2611 with
 * bass_vol/lv AUTHORED 1.0 -- no surfaces), cutoff offset Q4 octaves, osc
 * kind (0 = triple-saw+sub default path amb.c:2695-2697, 1 = DO_SINE
 * amb.c:2680-2682, 2 = DO_ORGAN drawbars amb.c:2676-2678). Verbatim
 * numerics per row: Saws {.4,.55,1.0,0,1.0} amb.c:636; Warm {.3,.75,.8,
 * -.4,1.0}; Grit {.45,.5,2.2,-.3,1.0}; Rumble {.12,1.0,2.6,-1.0,.95}
 * amb.c:640; Bright {.45,.4,1.2,1.2,.85} amb.c:647; Sub {DO_SINE,.6,.5,
 * 1.3,0,1.05} amb.c:646; Organ {DO_ORGAN,.45,.5,1.0,.6,.9} amb.c:643.
 * gmax = 12161 (Warm) drives the bound chain below. */
typedef struct {
    int32_t saw_q15;
    int32_t sub_q15;
    int32_t drv_q12;
    int32_t g_q15;
    int8_t  cut_q4;
    uint8_t osc;
} gl_syn_drone_flavor_t;
static const gl_syn_drone_flavor_t GL_SYN_DRONE_FLAVOR[7] = {
    { 13107, 18022,  5734, 11796,   0, 0 },  /* Saws  (default triple)      */
    {  9830, 24576,  4588, 12161,  -6, 0 },  /* Warm                                */
    { 14746, 16384, 12616,  9997,  -5, 0 },  /* Grit                              */
    {  3932, 32768, 14909,  9038, -16, 0 },  /* Rumble (techno sub)                */
    { 14746, 13107,  6881,  9735,  19, 0 },  /* Bright (filter open)               */
    { 19661, 16384,  7455, 11853,   0, 1 },  /* Sub    (DO_SINE)                   */
    { 14746, 16384,  5734, 10617,  10, 2 },  /* Organ  (DO_ORGAN drawbars)         */
};
/* Slot -> flavour (musical naming): HARBOR's round wake gets Warm, OPEN
 * WATER's rolling groove the classic Saws triple, REGATTA's industrial race
 * the driven Grit. Rows 3..6 (Rumble/Bright/Sub/Organ) ride as the studied
 * subset for future tier acts -- documented, not silently dropped. */
static const uint8_t GL_SYN_SLOT_DRONE_FLAVOR[3] = { 1u, 0u, 2u };

/* Constants -- every one OFFLINE-EXACT (scratch/synconsts2.py; the suite
 * mirrors each derivation):
 *  DRONE_ATK_CHUNK_Q15 532   linear env attack step per 32-sample chunk:
 *                            round(32767 x 32 / (de_atk_s(25) x SR)),
 *                            de_atk_s(v)=0.01x2^(v x 0.0864) (amb.c:166),
 *                            v=25 default (amb.c:36) -> 0.0447 s
 *  DRONE_EDEC_Q24      16706927  per-32-chunk decay multiplier:
 *                            round(2^24 x exp(-6.9 x 32 / (de_dec_s(55) x
 *                            SR))), de_dec_s(v)=0.05x2^(v x 0.0832)
 *                            (amb.c:167), v=55 default -> 1.1926 s; the
 *                            -6.9x n law is amb.c:3259 verbatim
 *  DRONE_GLIDE_Q24     634   note-glide coefficient: round(2^24 x GLIDE_K),
 *                            GLIDE_K = 1/(0.6 x EN_SR) (amb.c:929); the
 *                            per-sample approach note_q8 += ((tgt-note) x
 *                            634)>>24 mirrors amb.c:2616 (min(n x K,1)
 *                            folds to the per-sample limit; |delta| <=
 *                            48x256 x 634 = 7.8e6 << 2^31)
 *  DRONE_AMPK_Q24      12681 / DRONE_RELP_Q24 1268  amplitude edges:
 *                            round(2^24 x 1/(tau x SR)) with tau 0.03 s
 *                            attack / 0.3 s release -- the STUDIED
 *                            RESPONSIVE branches (bass.play / P_DR_MAN,
 *                            amb.c:2611) authored for the button engage;
 *                            the generative 2.0/4.0 s swells belong to the
 *                            piece-driven context GLISER lacks (and would
 *                            strand the quiet word for ~25 s)
 *  DRONE_LKVEL_Q15     29491 kick-link capture level: q15(0.9) AUTHORED
 *                            (GLISER cells carry no velocity dimension)
 *  DRONE_LKEDEC_Q24    16655917  per-32-chunk link decay: round(2^24 x
 *                            exp(-32/(tau x SR))), tau = 0.04+0.12 x 0.5
 *                            = 0.10 s (amb.c:3235, P_LK_KICK=50 -> ak=0.5
 *                            -- the law carries NO -6.9 factor, unlike the
 *                            filter envelope)
 *  DRONE_LKPUSH_Q4     32   cutoff push per unit link: 2.0 octaves x 16
 *                            (amb.c:2633: 4.0 x P_LK_KICK(0.5) x lk)
 *  DRONE_CUTBASE_Q4    30   base cutoff: (P_DR_CUT 45 x 0.075 - 1.5) x 16
 *                            (amb.c:34 + 2630) = 1.875 octaves
 *  DRONE_DEAMT_Q4      22   envelope amount: 4 x P_DE_AMT(35 -> 0.35) x
 *                            env x 16 (amb.c:36 + 2631) = 1.4 x env
 *  DRONE_LFODEPTH_Q4   22   LFO cutoff depth: 2.5 x P_DL_DEPTH(55 -> 0.55)
 *                            x 16 (amb.c:38 + 2631 dest==0) = 1.375 oct
 *  DRONE_TBARS16       64   envelope retrigger tide: 4 bars x 16
 *                            sixteenths (AUTHORED TRIG_BARS entry)
 *  DRONE_LVLMUL_Q15    5000 bus level PROVISIONAL pending the measured
 *                            walk vs hyp-renders/build.wav (same culture
 *                            as GL_SYN_ACID_LVL); bound-chain step 5 */
#define GL_SYN_DRONE_ATK_CHUNK_Q15 532
#define GL_SYN_DRONE_EDEC_Q24      16706927
#define GL_SYN_DRONE_GLIDE_Q24     634
#define GL_SYN_DRONE_AMPK_Q24      12681
#define GL_SYN_DRONE_RELP_Q24      1268
#define GL_SYN_DRONE_LKVEL_Q15     29491
#define GL_SYN_DRONE_LKEDEC_Q24    16655917
#define GL_SYN_DRONE_LKPUSH_Q4     32
#define GL_SYN_DRONE_CUTBASE_Q4    30
#define GL_SYN_DRONE_DEAMT_Q4      22
#define GL_SYN_DRONE_LFODEPTH_Q4   22
#define GL_SYN_DRONE_TBARS16       64u
#define GL_SYN_DRONE_LVL           5000
/* LFO increment constant: per-sample Q32 phase step = clk_tempo x K >> 16
 * with K = round-half-up(2^48 / (661500 x 4 x 64)) -- cycle = 64 beats =
 * 256 sixteenths = sl x 4 x LFO_RATE_BEATS[6] samples (amb.c:752 + 144),
 * sl = 661500/bpm samples per sixteenth. Multiply-only per block (the
 * gl_lfo_inc culture); drift-guarded in the suite. */
#define GL_SYN_DRONE_LFOINC_K      1662149u
/* BOUND CHAIN (proven in the suite's StageThreeDroneLaw, every intermediate
 * < 2^31): oscillator raw <= 3 saws x 1.25 FS overshoot x saw_max(0.45 ->
 * 14746) + sub x 1.0 FS x sub_max(1.0 -> 32768) = Grit worst 2.1875 FS =
 * 71682 q15 -> prescale >>2 (<= 17921) -> TPT states clamped +-32767 ->
 * largest real coefficient 32663 x 32767 = 1.07e9 and 10617 x (17921+
 * 32767) = 5.4e8, both < 2^31 -> stage-2 output clamped +-32767 -> drive
 * knee asymptote +-20480 caps the ring BEFORE the level (amb.c:2712 tanh
 * concept, resident curve ORIGINAL) -> x g_q15 (gmax 12161): 20480 x
 * 12161 >> 15 = 7600 -> x amp (unity): <= 7600 -> x DRONE_LVL 5000 >> 15
 * = 1159 contribution ceiling; the shipped ledger becomes 22393 + 1159 =
 * 23552 pre-trim, x GL_MIX_GAIN 0.5 => OUT 11776 < 32767 EXACT (24000
 * planning band held; VpHeadroomLedger mirror pin updated). */

#endif /* GL_VP_SYNTH */

AG_RESIDENT static void gl_render(int32_t *out, uint32_t n)
{   /* the mix: four mono lanes added into the zeroed stereo buffer (L = R),
     * trimmed >>1 for four-lane headroom; under a shed request the master mix
     * fades through the platform's own kill-fade helper, then resumes. With
     * the LFO engaged the lead lane carries vibrato and the master carries a
     * downward-only tremolo (bounds proven in the tunables block above). */
    uint32_t i;
    uint32_t k;
#if GLISER_SPINE
    if (!gl_shed_left && ag_shed_take(&ag_ring))
        gl_shed_left = AG_KILL_FADE_FRAMES;       /* P2 in shape: the ladder asked */
#endif
    gl_lfo_inc = clk_tempo * GL_LFO_INC_K;         /* per-block rate refetch: two cycles per beat */
#if GL_VP_DRUMS
    {   /* VP per-block control-rate snapshot (the chunking lesson, amb.c:441-
         * 476): kit flavor follows the pattern slot with gl_tick's EXACT
         * defensive clamp (the suite pins both sites so the mirror can never
         * diverge); sea state scales the kick drive 1.00..1.25x -- KNOB 2's
         * grown dual-context job (CTRL-MAP row says so). */
        uint8_t vp_sel = gl_pat_sel;
        if (vp_sel > GL_PAT_HI) vp_sel = 1u;
        gl_kit_idx = GL_SLOT_KIT[vp_sel];
        uint32_t vp_sea = gl_sea_state;
        if (vp_sea > GL_SEA_HI) vp_sea = GL_SEA_HI;
        gl_kick.kdrv = (int32_t)(((int64_t)GL_KIT_KDRV[gl_kit_idx]
                                  * (int32_t)(16384u + 1024u * vp_sea)) >> 14);
        gl_hat.hkit = gl_kit_idx;
        gl_hat.adec = GL_KIT_ADECH24[gl_kit_idx];
        gl_hat.hnoise = GL_KIT_HNOISE[gl_kit_idx];
    }
#endif
    for (i = 0; i < n; i++) {
        int32_t s = 0;
        int32_t lfo = 0;                           /* the shared mod signal; 0 while disengaged */
        if (gl_mod_on) {
            gl_lfo_ph += gl_lfo_inc;
            lfo = GL_SIN[gl_lfo_ph >> 24];
        }
#if GL_SLICE_A1 || GL_VP_DRUMS
        /* ONE texture recurrence per rendered sample, hoisted so the grain bed
         * (slice A1) and the VP drum engines share a single noise stream --
         * the studied architecture's own one-global-noise doctrine
         * (amb.c:980 `static uint32_t noise`, advanced by every consumer).
         * The per-sample SEQUENCE is unchanged from the pre-VP engine (one
         * draw, same order), so the A1 bed stays bit-identical. */
        gl_nz = gl_nz * GL_NZ_MUL + GL_NZ_ADD;
#endif
        int32_t nzq = 0;
#if GL_SLICE_A1 || GL_VP_DRUMS
        nzq = (int32_t)(gl_nz >> 16) - 32768;      /* [-32768, 32767] Q15-ish */
#endif
        for (k = 0; k < 4u; k++) {
            gl_voice_t *v = &gl_v[k];
            if (v->dip) {                                 /* retrigger dip: level to zero */
                v->amp = gl_slew(v->amp, 0, 3);
                if (--v->dip == 0) {
                    v->amp = 0;
                    if (v->pend_note) {                   /* commit the parked note */
                        v->note = v->pend_note;
                        v->inc = GL_INC[v->pend_note - GL_NOTE_LO];
                        v->ph = 0;
                        v->amp_tgt = (int32_t)v->pend_lvl;
                        v->pend_note = 0;
                    } else v->amp_tgt = 0;
                }
            } else if (v->note) {
                v->amp = gl_slew(v->amp, v->amp_tgt, 4); /* attack/release glide, floored */
                s += (gl_osc(v, v->ph) * v->amp) >> 15;
                if (gl_mod_on && k == GL_L_LEAD) {
                    /* VIBRATO: the LFO steers the lead's phase step. Depth is
                     * proportional to the step (a constant ~+-53 cents at every
                     * pitch); the shift split (>>11 then >>9 == >>20 total ==
                     * lfo Q15 full scale * 2^GL_VIB_SHIFT) keeps the intermediate
                     * product under 2^31 -- bound mirrored in the app suite. */
                    v->ph += v->inc + (int32_t)(((int32_t)(v->inc >> GL_VIB_TOP_SHIFT) * lfo)
                                                >> GL_VIB_BOT_SHIFT);
                } else {
                    v->ph += v->inc;
                }
            } else if (v->amp) {
                v->amp = gl_slew(v->amp, 0, 4);           /* released: fade out, then rest */
            }
        }
        s >>= 1;                                         /* four-lane headroom trim */
#if GL_VP_DRUMS || GL_SLICE_A1
        /* stage 1C gain-trim normalization: the tonal bus carries its own
         * DOWNWARD-ONLY Q15 trim (owner ear verdict -- level-matched A/B pairs;
         * derivation + measured walk: TECHNICAL.md section 20). Applied here,
         * before the duck, so every downstream proof only sees a smaller bus. */
        s = (s * (int32_t)GL_TRIM_TONAL_Q15) >> 15;
#endif
#if GL_VP_DRUMS
        {   /* sidechain: the kick pushes the tonal bus down, briefly -- the
             * studied shape (amb.c:3139-3151): gain built from the env BEFORE
             * its decay, downward-only so every headroom proof survives
             * untouched; the grain bed bypasses this duck and keeps its OWN
             * pump (amb.c:3152-3156 ducks noise harder than the mix), and the
             * drum engines ride under neither duck -- they ARE its cause. */
            int32_t dgain = 32767
                          - ((GL_KIT_DUCK[gl_kit_idx] * (gl_duck_q24 >> 9)) >> 15);
            s = (s * dgain) >> 15;
            gl_duck_q24 = (int32_t)(((int64_t)gl_duck_q24 * gl_duck_dec_q24) >> 24);
        }
#endif
#if GL_SLICE_A1
        {   /* HYP slice A1: the grain bed -- a bounded noise-grain texture
             * UNDER the lanes (KB 2.5, re-expressed as ORIGINAL integer
             * code; bounds proven in the tunables block + SliceLaw:
             * |bed| <= GL_BED_MAX keeps 28667 + 2800 = 31467 < 32767). Added
             * pre-tremolo so the master pulse breathes WITH the bed
             * (one coherent destination), and pre-shed so the P2 fade
             * silences it too. Every envelope reuses the resident
             * floor-guarded glide -> exact-zero arrival, C5-safe. */
            uint32_t sea = gl_sea_state;                 /* volatile: ISR reads */
            int32_t lvl, duck_q15, ducked, tex, wht, crk;
            if (sea > GL_SEA_HI) sea = GL_SEA_HI;        /* defensive clamp */
            lvl = (int32_t)(GL_GRAIN_LVL_BASE + sea * GL_GRAIN_LVL_STEP);
            gl_bed_env = gl_slew(gl_bed_env, clk_run ? lvl : 0, 6);
            gl_pump_env = gl_slew(gl_pump_env, 0, 10);   /* ~218 ms pump tail */
            gl_imp_env = gl_slew(gl_imp_env, 0, 5);      /* ~6 ms grains      */
            wht = nzq;                                  /* the hoisted shared draw */
            gl_gp += (wht - gl_gp) >> 5;                 /* pink cascade stage 1 */
            gl_gq += (gl_gp - gl_gq) >> 6;               /* pink cascade stage 2 */
            gl_gr += (wht >> 4) - (gl_gr >> 6);          /* brown depth         */
            /* crackle: envelope-scaled spark, sign held per sixteenth by the
             * event stream (bit 24 -- disjoint from the onset/offset/interval
             * bit-fields documented in gl_tick) */
            crk = (((gl_hr >> 24) & 1u) ? 1 : -1) * (int32_t)(gl_imp_env >> 5);
            tex = (wht >> 4) + (gl_gp >> 5) + (gl_gq >> 6)
                + (gl_gr >> 7) + crk;                    /* |tex| <= 4736       */
            duck_q15 = (int32_t)(((uint32_t)gl_pump_env * GL_PUMP_DEPTH_Q15) >> 15);
            ducked = gl_bed_env - ((gl_bed_env * duck_q15) >> 15); /* downward-only */
            s += ((((tex * ducked) >> 12) * (int32_t)GL_TRIM_BED_Q15) >> 15); /* stage 1C trim */
        }
#endif
#if GL_VP_SYNTH
        {   /* ---- ACID LINE voice (stage 2; per-sample render body of
             * amb.c:2727-2858 render_acid, integer Q-format re-expression).
             * Placed AFTER the bed and BEFORE the VP post-sum GMIX trim so
             * the proven x0.5 unity trim covers it: shipped ledger becomes
             * 15145 pre-acid + <=7248 acid = 22393; x0.5 => OUT 11196 <
             * 32767 EXACT (VpHeadroomLedger mirror, suite -- acid term
             * included, 24000 planning band held). Rides
             * under NO duck, exactly like the drums -- they ARE its cause.
             * Zero new resident symbols: everything expands inline here;
             * the ONE int64 site is the Q24 envelope decay (the GL_KIT_ADEC24
             * precedent -- accumulating quantity, exact long tails).
             * Filter-domain protocol (bound-proven in the tunables block):
             * oscillator <= 62258 declared -> prescale >>2 (<= 15565) ->
             * TPT SVF states clamped +-32767 -> every coef x state product
             * < 2^31 with the largest real table coefficient 14246; the
             * inter-stage soft-knee caps the stage-1 ring at +-20480 BEFORE
             * stage 2 ever sees it; output chain staged (>>3 pre-gain) so no
             * intermediate exceeds int32. */
            const uint8_t acid_run = (uint8_t)((gl_acid_on && clk_run) ? 1u : 0u);
            if (!acid_run) gl_acid.amp_t = 0;     /* stop/disengage release  */
            if (gl_acid.on || gl_acid.amp || gl_acid.env) {
                const gl_syn_flavor_t *F = &GL_SYN_ACID_FLAVOR[gl_acid.flavor];
                /* control-rate chunk (amb.c:2743 !(j&31) lesson): envelope
                 * decay + cutoff bucket refresh every 32 samples */
                if ((i & 31u) == 0u) {
                    gl_acid.env = (int32_t)(((int64_t)gl_acid.env * gl_acid.edec) >> 24);
                    int32_t p1 = (int32_t)((GL_SYN_ACC_PUSH_Q4 * gl_acid.acc) >> 15);
                    int32_t oc = GL_SYN_BASE_Q4
                               + (int32_t)((GL_SYN_ENVMOD_Q4 * gl_acid.env) >> 15)
                               + (int32_t)((p1 * gl_acid.env) >> 15);
                    int32_t bk = (oc + 4) >> 2;   /* table: q4 = -4 + 4b */
                    if (bk < 0) bk = 0; else if (bk > 31) bk = 31;
                    gl_acid.cb = (uint8_t)bk;
                }
                const int32_t *r1 = &GL_SYN_SVF_ACID[gl_acid.cb][0];
                const int32_t *r2 = &GL_SYN_SVF_ACID[gl_acid.cb][4];
                /* --- oscillator (subset of the studied 16; integer, shift
                 * and table-read only; bounds proven in the tunables block) */
                int32_t ox;
                uint32_t ph = gl_acid.ph;
                switch (F->osc) {
                case GL_SYN_F_ORGAN: {            /* drawbars 8' 4' 2 2/3' 2' */
                    int32_t p24 = (int32_t)ph >> 24;
                    ox = (((int32_t)GL_SIN[p24 & 255] * 31130)
                          + ((int32_t)GL_SIN[(p24 * 2) & 255] * 15565)
                          + ((int32_t)GL_SIN[(p24 * 3) & 255] * 9339)
                          + ((int32_t)GL_SIN[(p24 * 4) & 255] * 6226)) >> 15;
                    break;
                }
                case GL_SYN_F_BLEEP:              /* sine x 1.3 (amb.c:2806) */
                    ox = ((int32_t)GL_SIN[(ph >> 24) & 255] * 42598) >> 15;
                    break;
                case GL_SYN_F_SUB: {              /* saw + 0.7 square an octave down */
                    int32_t b = (int32_t)((ph >> 16) & 0xFFFFFFFFu) - 32768;
                    if (ph < 0x20000000u) {
                        int32_t x = (int32_t)(ph >> 14);
                        b += 32768 - ((x << 1) - ((x * x) >> 15));
                    } else if (ph >= 0xE0000000u) {
                        int32_t ww = 32768 - (int32_t)((0xFFFFFFFFu - ph) >> 14);
                        b -= (ww * ww) >> 15;
                    }
                    int32_t sq = ((gl_acid.ps & 0x80000000u) ? -22937 : 22937);
                    ox = b + sq;
                    break;
                }
                case GL_SYN_F_FIFTH: {            /* 0.75 x (saw + 0.75 saw@3/2) */
                    int32_t b = (int32_t)((ph >> 16) & 0xFFFFFFFFu) - 32768;
                    int32_t c = (int32_t)((gl_acid.ps >> 16) & 0xFFFFFFFFu) - 32768;
                    if (ph < 0x20000000u) { int32_t x = (int32_t)(ph >> 14);
                        b += 32768 - ((x << 1) - ((x * x) >> 15)); }
                    else if (ph >= 0xE0000000u) { int32_t ww = 32768 - (int32_t)((0xFFFFFFFFu - ph) >> 14);
                        b -= (ww * ww) >> 15; }
                    if (gl_acid.ps < 0x20000000u) { int32_t x = (int32_t)(gl_acid.ps >> 14);
                        c += 32768 - ((x << 1) - ((x * x) >> 15)); }
                    else if (gl_acid.ps >= 0xE0000000u) { int32_t ww = 32768 - (int32_t)((0xFFFFFFFFu - gl_acid.ps) >> 14);
                        c -= (ww * ww) >> 15; }
                    ox = ((b + ((c * 24576) >> 15)) * 24576) >> 15;
                    break;
                }
                case GL_SYN_F_SQR: {              /* 0.7 x (saw(ph) - saw(ph+1/2)) */
                    uint32_t p2 = ph ^ 0x80000000u;
                    int32_t a = (int32_t)((ph >> 16) & 0xFFFFFFFFu) - 32768;
                    int32_t d = (int32_t)((p2 >> 16) & 0xFFFFFFFFu) - 32768;
                    if (ph < 0x20000000u) { int32_t x = (int32_t)(ph >> 14);
                        a += 32768 - ((x << 1) - ((x * x) >> 15)); }
                    else if (ph >= 0xE0000000u) { int32_t ww = 32768 - (int32_t)((0xFFFFFFFFu - ph) >> 14);
                        a -= (ww * ww) >> 15; }
                    if (p2 < 0x20000000u) { int32_t x = (int32_t)(p2 >> 14);
                        d += 32768 - ((x << 1) - ((x * x) >> 15)); }
                    else if (p2 >= 0xE0000000u) { int32_t ww = 32768 - (int32_t)((0xFFFFFFFFu - p2) >> 14);
                        d -= (ww * ww) >> 15; }
                    ox = ((a - d) * 22938) >> 15;
                    break;
                }
                default: {                        /* GL_SYN_F_SAW: the BLEP-ish saw */
                    int32_t b = (int32_t)((ph >> 16) & 0xFFFFFFFFu) - 32768;
                    if (ph < 0x20000000u) {
                        int32_t x = (int32_t)(ph >> 14);
                        b += 32768 - ((x << 1) - ((x * x) >> 15));
                    } else if (ph >= 0xE0000000u) {
                        int32_t ww = 32768 - (int32_t)((0xFFFFFFFFu - ph) >> 14);
                        b -= (ww * ww) >> 15;
                    }
                    ox = b;
                    break;
                    }
                }
                /* --- gate countdown + slide glide (amb.c:2749, 2754-2757) */
                if (gl_acid.gate_left > 0 && --gl_acid.gate_left == 0)
                    gl_acid.amp_t = 0;
                if (gl_acid.sliding)
                    gl_acid.inc += ((gl_acid.inc_t - gl_acid.inc) * GL_SYN_GLIDE_Q15) >> 15;
                else
                    gl_acid.inc = gl_acid.inc_t;
                /* --- phases */
                gl_acid.ph = ph + (uint32_t)gl_acid.inc;
                if (F->osc == GL_SYN_F_SUB)
                    gl_acid.ps += (uint32_t)(gl_acid.inc >> 1);
                else if (F->osc == GL_SYN_F_FIFTH)
                    gl_acid.ps += (uint32_t)(gl_acid.inc + (gl_acid.inc >> 1));
                /* --- TPT SVF stage 1 (Zavalishin, amb.c:775-781 mirror) */
                int32_t xp = ox >> 2;             /* prescale into filter domain */
                int32_t v3 = xp - gl_acid.s[1];
                int32_t v1 = ((r1[0] * gl_acid.s[0]) >> 15) + ((r1[1] * v3) >> 15);
                int32_t v2 = gl_acid.s[1] + ((r1[1] * gl_acid.s[0]) >> 15)
                           + ((r1[2] * v3) >> 15);
                int32_t n0 = (v1 << 1) - gl_acid.s[0];
                int32_t n1 = (v2 << 1) - gl_acid.s[1];
                if (n0 > 32767) n0 = 32767; else if (n0 < -32768) n0 = -32768;
                if (n1 > 32767) n1 = 32767; else if (n1 < -32768) n1 = -32768;
                gl_acid.s[0] = n0; gl_acid.s[1] = n1;
                /* --- the squelch: driven BETWEEN the two stages (amb.c:2836;
                 * tanh CONCEPT studied, resident soft-knee curve ORIGINAL --
                 * the kick's own curve, shared shape, own gains) */
                int32_t u = (v2 * F->drv_q12) >> 12;
                int32_t aa = u < 0 ? -u : u, oo;
                if (aa <= 12288) oo = u;
                else {
                    int32_t dd = aa - 12288, cc = dd - (dd >> 2);
                    if (cc > 8192) cc = 8192;
                    oo = u < 0 ? -(12288 + cc) : 12288 + cc;
                }
                int32_t y1 = (oo * F->nrm_q15) >> 15;
                /* --- TPT SVF stage 2 */
                v3 = y1 - gl_acid.s[3];
                v1 = ((r2[0] * gl_acid.s[2]) >> 15) + ((r2[1] * v3) >> 15);
                v2 = gl_acid.s[3] + ((r2[1] * gl_acid.s[2]) >> 15)
                   + ((r2[2] * v3) >> 15);
                n0 = (v1 << 1) - gl_acid.s[2];
                n1 = (v2 << 1) - gl_acid.s[3];
                if (n0 > 32767) n0 = 32767; else if (n0 < -32768) n0 = -32768;
                if (n1 > 32767) n1 = 32767; else if (n1 < -32768) n1 = -32768;
                gl_acid.s[2] = n0; gl_acid.s[3] = n1;
                /* --- output clamp (bound-chain step 4: the resonance safety
                 * net -- proven |contribution| <= 7260 in the tunables block) */
                if (v2 > 32767) v2 = 32767; else if (v2 < -32768) v2 = -32768;
                /* --- amplitude edge ~4 ms (amb.c:2843) + velocity + level;
                 * staged: (t>>3)*g>>12 stands in for (t*g)>>15 (<= 7 LSB
                 * loss, keeps every intermediate far below 2^31) */
                gl_acid.amp += ((gl_acid.amp_t - gl_acid.amp) * GL_SYN_EDGE_Q15) >> 15;
                int32_t vel = GL_SYN_VEL_N_Q15
                            + ((gl_acid.acc * GL_SYN_VEL_SPAN_Q15) >> 15);
                int32_t t = (v2 * gl_acid.amp) >> 15;
                t = (t * vel) >> 15;
                t = ((t >> 3) * F->g_q15) >> 12;
                s += (t * GL_SYN_ACID_LVL) >> 15;
                /* --- exact-zero arrival (C5 culture; keeps the persistence
                 * silence word honest -- tail RMS witnesses stay 0.0). The
                 * gate cursor clears too: a frozen positive gate_left (ticks
                 * halt with the transport) must never strand the quiet word
                 * -- or the gated save chain -- forever. */
                if (gl_acid.amp_t == 0 && gl_acid.amp < 64 && gl_acid.env < 64) {
                    gl_acid.on = 0;
                    gl_acid.amp = 0;
                    gl_acid.env = 0;
                    gl_acid.gate_left = 0;
                }
            }
        }
#endif
#if GL_VP_SYNTH
        {   /* ---- DRONE BED voice (stage 3; per-sample render body of
             * amb.c:2601-2724 render_bass, integer Q-format re-expression).
             * Placed AFTER the acid line and BEFORE the VP post-sum GMIX
             * trim so the proven x0.5 unity trim covers it: shipped ledger
             * becomes 22393 + <=1159 drone = 23552 pre-trim; x0.5 => OUT
             * 11776 < 32767 EXACT (VpHeadroomLedger mirror, suite -- drone
             * term included, 24000 planning band held). Rides under NO duck
             * (the duck/motion/brk/arcm cutoff couplings are documented
             * exclusions; the kick's role here is the FILTER-OPEN link,
             * amb.c:2633+3235, adopted). Zero new resident symbols:
             * everything expands inline here; the TWO new int64 sites are
             * the Q24 envelope decay + Q24 kick-link decay (GL_KIT_ADEC24
             * precedent). Filter-domain protocol (bound-proven in the
             * tunables block): oscillator <= 71682 declared (Grit worst) ->
             * prescale >>2 (<= 17921) -> TPT SVF states clamped +-32767 ->
             * every coef x state product < 2^31 -> stage-2 output clamped
             * +-32767 -> drive knee asymptote +-20480 caps the ring BEFORE
             * the level (POST-cascade per amb.c:2712, UNLIKE the acid's
             * between-stages squelch) -> x g_q15 -> x amp -> x LVL. */
            const uint8_t drone_run = (uint8_t)((gl_drone_on && clk_run) ? 1u : 0u);
            if (gl_drone.on || gl_drone.amp || gl_drone.env || gl_drone.lk) {
                const gl_syn_drone_flavor_t *D = &GL_SYN_DRONE_FLAVOR[gl_drone.flavor];
                /* control-rate chunk (amb.c:2627 !(j&31) lesson): envelopes,
                 * link decay, cutoff bucket + LFO-inc refetch every 32 */
                if ((i & 31u) == 0u) {
                    /* the filter envelope: linear attack (amb.c:3253-3257),
                     * then exponential decay carrying the -6.9x n law
                     * (amb.c:3259) as a Q24 per-chunk multiplier */
                    if (gl_drone.env_up) {
                        gl_drone.env += GL_SYN_DRONE_ATK_CHUNK_Q15;
                        if (gl_drone.env >= 32767) {
                            gl_drone.env = 32767;
                            gl_drone.env_up = 0;
                        }
                    } else {
                        gl_drone.env = (int32_t)(((int64_t)gl_drone.env
                                                 * GL_SYN_DRONE_EDEC_Q24) >> 24);
                    }
                    /* the kick-link envelope: exp(-n/(tau x SR)) per chunk
                     * (amb.c:3235, tau 0.10 s authored) -- NO -6.9 factor */
                    if (gl_drone.lk)
                        gl_drone.lk = (int32_t)(((int64_t)gl_drone.lk
                                                 * GL_SYN_DRONE_LKEDEC_Q24) >> 24);
                    /* LFO: per-sample Q32 sine phase, increment refetched
                     * from the kit tempo (the gl_lfo_inc culture; cycle =
                     * 64 beats = 16 bars, LFO_RATE_BEATS[6] amb.c:144) */
                    glp_lfo_inc = (clk_tempo * GL_SYN_DRONE_LFOINC_K) >> 16;
                    /* the cutoff expression (amb.c:2629-2633 minus the
                     * excluded couplings), in Q4 octaves: base + flavour
                     * offset + LFO depth + envelope amount + link push;
                     * bucket = (16 log2(fc/45)) >> 2 via the LOG2F table */
                    {
                        int32_t nv = (gl_drone.note_q8 + 128) >> 8;
                        if (nv < 24) nv = 24; else if (nv > 35) nv = 35;
                        int32_t lv = (int32_t)GL_SIN[(gl_drone.lfo_ph >> 24) & 255];
                        int32_t oc = GL_SYN_DRONE_CUTBASE_Q4 + D->cut_q4
                                   + ((GL_SYN_DRONE_LFODEPTH_Q4 * lv) >> 15)
                                   + ((GL_SYN_DRONE_DEAMT_Q4 * gl_drone.env) >> 15)
                                   + ((GL_SYN_DRONE_LKPUSH_Q4 * gl_drone.lk) >> 15);
                        int32_t q = (int32_t)GL_SYN_LOG2F_Q4[nv - 24] - 88 + 16 + oc;
                        int32_t bk = q >> 2;
                        if (bk < 0) bk = 0; else if (bk > 31) bk = 31;
                        gl_drone.cb = (uint8_t)bk;
                    }
                }
                const int32_t *r1 = &GL_SYN_SVF_DRONE[gl_drone.cb][0];
                const int32_t *r2 = &GL_SYN_SVF_DRONE[gl_drone.cb][4];
                /* --- the note glides at the studied 0.6 s time constant
                 * (amb.c:929 GLIDE_K + 2616; per-sample limit of the
                 * min(n x K, 1) law; |delta| x 634 <= 7.8e6 << 2^31) */
                gl_drone.note_q8 += ((gl_drone.tgt_q8 - gl_drone.note_q8)
                                     * GL_SYN_DRONE_GLIDE_Q24) >> 24;
                int32_t nv = (gl_drone.note_q8 + 128) >> 8;
                if (nv < 24) nv = 24; else if (nv > 35) nv = 35;
                uint8_t row = (uint8_t)(nv - 24);
                /* --- oscillator (subset of the studied DO_* family;
                 * integer shift/table-read only; bounds proven above) */
                int32_t ox;
                switch (D->osc) {
                case 1: {                       /* DO_SINE (amb.c:2680-2682):
                         * (sine(p1) + 0.15 sine(2 p1)) x dsaw x 1.8 */
                    int32_t p1 = (int32_t)gl_drone.ph[1];
                    int32_t s1 = (int32_t)GL_SIN[(p1 >> 24) & 255];
                    int32_t s2 = (int32_t)GL_SIN[((p1 >> 23) & 255)];
                    int32_t core = s1 + ((s2 * 4915) >> 15);   /* 0.15 Q15 */
                    ox = ((core * D->saw_q15) >> 15);
                    ox = (ox * 58982) >> 15;                   /* 1.8 Q15  */
                    break;
                }
                case 2: {                       /* DO_ORGAN (amb.c:2676-2678):
                         * drawbars 1, 1/2, 1/3, 1/5 x dsaw x 1.5 */
                    int32_t p1 = (int32_t)gl_drone.ph[1];
                    int32_t core = (int32_t)GL_SIN[(p1 >> 24) & 255]
                                 + (((int32_t)GL_SIN[((p1 >> 23) & 255)] * 16384) >> 15)
                                 + (((int32_t)GL_SIN[(((p1 * 3u) >> 24) & 255)] * 10813) >> 15)
                                 + (((int32_t)GL_SIN[(((p1 * 4u) >> 24) & 255)] * 6554) >> 15);
                    ox = ((core * D->saw_q15) >> 15);
                    ox = (ox * 49152) >> 15;                   /* 1.5 Q15  */
                    break;
                }
                default: {                      /* the default path (amb.c:
                         * 2695-2697): THREE BLEP-corrected saws a few cents
                         * apart + the sub-octave sine. Integer mini-BLEP:
                         * amb.c:902-913's x = t/dt re-expressed as a shift
                         * over the W = 2^LOGW >= inc edge zone (the studied
                         * polynomials mirrored VERBATIM; the zone stretch is
                         * the documented deviation, gen_synth_tables.py) */
                    int32_t y0, y1, y2;
                    uint32_t p0 = gl_drone.ph[0], p1 = gl_drone.ph[1],
                             p2 = gl_drone.ph[2];
                    uint32_t w0 = 1u << GL_SYN_DRONE_LOGW[row][0];
                    uint32_t w1 = 1u << GL_SYN_DRONE_LOGW[row][1];
                    uint32_t w2 = 1u << GL_SYN_DRONE_LOGW[row][2];
                    y0 = (int32_t)(p0 >> 16) - 32768;
                    y1 = (int32_t)(p1 >> 16) - 32768;
                    y2 = (int32_t)(p2 >> 16) - 32768;
                    if (p0 < w0) {
                        int32_t x = (int32_t)(p0 >> (GL_SYN_DRONE_LOGW[row][0] - 15));
                        y0 -= (x << 1) - ((x * x) >> 15) - 32768;
                    } else if (p0 >= 0xFFFFFFFFu - (w0 - 1u)) {
                        int32_t x = -((int32_t)((0xFFFFFFFFu - p0)
                                         >> (GL_SYN_DRONE_LOGW[row][0] - 15)));
                        y0 -= ((x * x) >> 15) + (x << 1) + 32768;
                    }
                    if (p1 < w1) {
                        int32_t x = (int32_t)(p1 >> (GL_SYN_DRONE_LOGW[row][1] - 15));
                        y1 -= (x << 1) - ((x * x) >> 15) - 32768;
                    } else if (p1 >= 0xFFFFFFFFu - (w1 - 1u)) {
                        int32_t x = -((int32_t)((0xFFFFFFFFu - p1)
                                         >> (GL_SYN_DRONE_LOGW[row][1] - 15)));
                        y1 -= ((x * x) >> 15) + (x << 1) + 32768;
                    }
                    if (p2 < w2) {
                        int32_t x = (int32_t)(p2 >> (GL_SYN_DRONE_LOGW[row][2] - 15));
                        y2 -= (x << 1) - ((x * x) >> 15) - 32768;
                    } else if (p2 >= 0xFFFFFFFFu - (w2 - 1u)) {
                        int32_t x = -((int32_t)((0xFFFFFFFFu - p2)
                                         >> (GL_SYN_DRONE_LOGW[row][2] - 15)));
                        y2 -= ((x * x) >> 15) + (x << 1) + 32768;
                    }
                    ox = (((y0 + y1 + y2) * D->saw_q15) >> 15);
                    break;
                }
                }
                /* phase advance happens for EVERY flavour (amb.c:2692-2700
                 * advances p0/p1/p2/sp unconditionally after the switch);
                 * Q32 wraparound IS the mod-1 turn (no clamp branches).
                 * The sub runs at HALF the centre increment (amb.c:2694
                 * sp += i1 x 0.5; the >>1 truncation drifts <= 2^-32
                 * turns/sample -- inaudible, documented). The LFO phase
                 * advances per sample between the control-rate refetches. */
                gl_drone.ph[0] += GL_SYN_DRONE_INC[row][0];
                gl_drone.ph[1] += GL_SYN_DRONE_INC[row][1];
                gl_drone.ph[2] += GL_SYN_DRONE_INC[row][2];
                gl_drone.sph += GL_SYN_DRONE_INC[row][1] >> 1;
                gl_drone.lfo_ph += glp_lfo_inc;
                /* the sub-octave sine rides EVERY flavour (amb.c:2694) */
                ox += ((int32_t)GL_SIN[(gl_drone.sph >> 24) & 255]
                       * D->sub_q15) >> 15;
                /* --- TPT SVF stage 1 (Zavalishin, amb.c:775-781 mirror;
                 * the FIRST stage is the resonant one, k=1.0 table side) */
                int32_t xp = ox >> 2;             /* prescale into filter domain */
                int32_t v3 = xp - gl_drone.s[1];
                int32_t v1 = ((r1[0] * gl_drone.s[0]) >> 15) + ((r1[1] * v3) >> 15);
                int32_t v2 = gl_drone.s[1] + ((r1[1] * gl_drone.s[0]) >> 15)
                           + ((r1[2] * v3) >> 15);
                int32_t n0 = (v1 << 1) - gl_drone.s[0];
                int32_t n1 = (v2 << 1) - gl_drone.s[1];
                if (n0 > 32767) n0 = 32767; else if (n0 < -32768) n0 = -32768;
                if (n1 > 32767) n1 = 32767; else if (n1 < -32768) n1 = -32768;
                gl_drone.s[0] = n0; gl_drone.s[1] = n1;
                /* --- TPT SVF stage 2 (fc x 1.3, k = 1.4 table side,
                 * amb.c:2635) */
                v3 = v2 - gl_drone.s[3];
                v1 = ((r2[0] * gl_drone.s[2]) >> 15) + ((r2[1] * v3) >> 15);
                v2 = gl_drone.s[3] + ((r2[1] * gl_drone.s[2]) >> 15)
                   + ((r2[2] * v3) >> 15);
                n0 = (v1 << 1) - gl_drone.s[2];
                n1 = (v2 << 1) - gl_drone.s[3];
                if (n0 > 32767) n0 = 32767; else if (n0 < -32768) n0 = -32768;
                if (n1 > 32767) n1 = 32767; else if (n1 < -32768) n1 = -32768;
                gl_drone.s[2] = n0; gl_drone.s[3] = n1;
                /* --- output clamp (bound-chain step 4: the resonance safety
                 * net -- proven |contribution| <= 1159 in the tunables block) */
                if (v2 > 32767) v2 = 32767; else if (v2 < -32768) v2 = -32768;
                /* --- the light drive POST-cascade (amb.c:2712 tanh CONCEPT
                 * studied, resident soft-knee curve ORIGINAL -- the kick's
                 * own curve, shared shape, own gains), then amplitude edge
                 * + level; staged so no intermediate exceeds int32 */
                int32_t u = (v2 * D->drv_q12) >> 12;
                int32_t aa = u < 0 ? -u : u, oo;
                if (aa <= 12288) oo = u;
                else {
                    int32_t dd = aa - 12288, cc = dd - (dd >> 2);
                    if (cc > 8192) cc = 8192;
                    oo = u < 0 ? -(12288 + cc) : 12288 + cc;
                }
                int32_t t = (oo * D->g_q15) >> 15;
                /* the amplitude edge: the STUDIED RESPONSIVE branches
                 * (amb.c:2611 bass.play 0.03 s / P_DR_MAN 0.3 s) authored
                 * for the button engage -- the generative 2.0/4.0 s swells
                 * belong to the piece-driven context GLISER lacks */
                int32_t tgt = (uint8_t)(drone_run && gl_drone.on) ? 32767 : 0;
                gl_drone.amp += ((tgt - gl_drone.amp)
                                 * (tgt > gl_drone.amp ? GL_SYN_DRONE_AMPK_Q24
                                                       : GL_SYN_DRONE_RELP_Q24)) >> 24;
                t = (t * gl_drone.amp) >> 15;
                s += (t * GL_SYN_DRONE_LVL) >> 15;
                /* --- exact-zero arrival (C5 culture; keeps the persistence
                 * silence word honest -- tail RMS witnesses stay 0.0) */
                if (tgt == 0 && gl_drone.amp < 64 && gl_drone.env < 64
                    && gl_drone.lk < 64) {
                    gl_drone.on = 0;
                    gl_drone.amp = 0;
                    gl_drone.env = 0;
                    gl_drone.lk = 0;
                }
            }
        }
#endif
#if GL_VP_DRUMS
        {   /* VP drum engines (citations in the state block above): kick +
             * hats ride OVER the bed and UNDER no duck; the kit crush
             * (Hard/Break only) hold-and-steps the drums' own addition as
             * amb.c:3160-3180 does. Stopped transport releases both engines
             * through the same floor-guarded glide culture as the lanes (C5:
             * exact-zero arrival, no click -- the persistence silence gate
             * stays honest). */
            int32_t kd = 0, hd = 0, dsum, dmix;
            if (gl_kick.on) {
                int32_t body = ((int32_t)GL_SIN[gl_kick.ph >> 24] * gl_kick.amp) >> 15;
                body = (body * gl_kick.att) >> 15;               /* attack softening */
                body += (((gl_kick.ck * gl_kick.cka) >> 15) * nzq) >> 15;  /* the click */
                if (gl_kick.krum) {                              /* slow minus fast */
                    gl_kick.rl1 += ((nzq - gl_kick.rl1) * 393) >> 15;
                    gl_kick.rl2 += ((gl_kick.rl1 - gl_kick.rl2) * 393) >> 15;
                    int32_t rt = (int32_t)(((int64_t)(gl_kick.r1 - gl_kick.r2)
                        * (gl_kick.rl2 * 3 + (GL_SIN[gl_kick.rp >> 24] >> 1))) >> 15);
                    // stage 1C character refinement: the INTERMEDIATE +-6000
                    // rumble clamp is REMOVED -- the studied architecture has
                    // none (amb.c:3085-3093 adds the rumble straight into the
                    // body; saturation lives in the drive, amb.c:3095 fm_tanhf,
                    // mirrored here by the soft-knee curve whose +-20480
                    // asymptote keeps the VpHeadroomLedger proof untouched).
                    // The +-24000 body clip below remains the hard bound, and
                    // the rt product is int64-guarded exactly as before (zero
                    // new chip-law sites). Measured effect: sub:low energy
                    // ratio in the kick window walks toward the reference's
                    // (TECHNICAL.md section 20 witness table).
                    body += rt;
                    gl_kick.r1 = (int32_t)(((int64_t)gl_kick.r1 * 65527) >> 16); /* ~0.35 s */
                    gl_kick.r2 = (int32_t)(((int64_t)gl_kick.r2 * 65438) >> 16); /* ~35 ms  */
                    gl_kick.rp += gl_kick.inc_end;               /* note-rate sine */
                }
                if (body > 24000) body = 24000; else if (body < -24000) body = -24000;
                {   /* soft-knee drive: linear to +-12288, quarter-slope beyond,
                     * asymptote +-20480 -- bounded, monotone, odd-symmetric.
                     * The tanh CONCEPT is studied (amb.c:3095); the curve is
                     * ORIGINAL integer here (no libm on this platform). */
                    int32_t u = (body * gl_kick.kdrv) >> 12;
                    int32_t a = u < 0 ? -u : u, o;
                    if (a <= 12288) o = u;
                    else {
                        int32_t d = a - 12288, c = d - (d >> 2);
                        if (c > 8192) c = 8192;
                        o = u < 0 ? -(12288 + c) : 12288 + c;
                    }
                    kd = ((o * gl_kick.knorm) >> 15) * GL_VP_KICK_LVL >> 15;
                    kd = (kd * (int32_t)GL_TRIM_KICK_Q15) >> 15; /* stage 1C trim */
                }
                if (!clk_run) gl_kick.amp = gl_slew(gl_kick.amp, 0, 4);
                gl_kick.ph += (uint32_t)gl_kick.inc;
                gl_kick.inc += (int32_t)(((int64_t)(gl_kick.inc_end - gl_kick.inc)
                                          * gl_kick.kdrop) >> 15);   /* the drop */
                gl_kick.amp = (int32_t)(((int64_t)gl_kick.amp * gl_kick.adec) >> 24);
                gl_kick.att += (32767 - gl_kick.att) >> 2;
                gl_kick.ck = (int32_t)(((int64_t)gl_kick.ck * 32277) >> 15);
                if (gl_kick.amp < 64 && gl_kick.ck < 64
                    && gl_kick.r1 - gl_kick.r2 < 64 && gl_kick.r2 - gl_kick.r1 < 64) {
                    gl_kick.on = 0;                              /* exact arrival */
                    gl_kick.amp = 0;
                    gl_kick.ck = 0;
                }
            }
            if (gl_hat.on) {
                int32_t metal = 0, inx, bpc, hpv;
                uint32_t j2;
                for (j2 = 0; j2 < 4u; j2++) {
                    gl_hat.mph[j2] += GL_KIT_HINC[gl_hat.hkit][j2];
                    metal += (gl_hat.mph[j2] & 0x80000000u) ? -8191 : 8191;
                }
                inx = metal + ((nzq * gl_hat.hnoise) >> 15);
                if (inx > 32767) inx = 32767; else if (inx < -32768) inx = -32768;
                bpc = inx - gl_hat.x2 - ((gl_hat.x1 * 26214) >> 15);  /* Chamberlin HP */
                if (bpc > 32767) bpc = 32767; else if (bpc < -32768) bpc = -32768;
                gl_hat.x1 += (bpc * gl_hat.hpq) >> 15;
                gl_hat.x2 += (gl_hat.x1 * gl_hat.hpq) >> 15;
                if (gl_hat.x1 > 32767) gl_hat.x1 = 32767; else if (gl_hat.x1 < -32767) gl_hat.x1 = -32767;
                if (gl_hat.x2 > 32767) gl_hat.x2 = 32767; else if (gl_hat.x2 < -32767) gl_hat.x2 = -32767;
                hpv = bpc;
                if (hpv > 16384) hpv = 16384; else if (hpv < -16384) hpv = -16384;
                hd = ((((hpv * gl_hat.amp) >> 15) * gl_hat.att) >> 15) * GL_VP_HAT_LVL >> 15;
                hd = (hd * (int32_t)GL_TRIM_HAT_Q15) >> 15;     /* stage 1C trim */
                if (!clk_run) gl_hat.amp = gl_slew(gl_hat.amp, 0, 4);
                gl_hat.amp = (int32_t)(((int64_t)gl_hat.amp * gl_hat.adec) >> 24);
                gl_hat.att += ((32767 - gl_hat.att) * 9830) >> 15;
                if (gl_hat.amp < 64) { gl_hat.on = 0; gl_hat.amp = 0; }
            }
            dsum = kd + hd;
            dmix = dsum;
            {
                uint8_t cq = GL_KIT_CRUSHQ8[gl_kit_idx];
                if (cq) {   /* hold-and-step, amb.c:3163-3179 shape: hold = 2 +
                               crush x 4 samples (q8 math matches their float
                               floor exactly for 0.25/0.6), 24 levels across
                               full scale, mix toward the held value by crush */
                    if (++gl_crush_cnt >= (uint8_t)(2u + (cq >> 6))) {
                        gl_crush_cnt = 0;
                        int32_t ix = dsum + 32768;
                        if (ix < 0) ix = 0;
                        if (ix > 65535) ix = 65535;
                        gl_crush_held = ((ix * 24) >> 16) * 2730 - 32767;
                    }
                    dmix = dsum + (((gl_crush_held - dsum) * ((int32_t)cq << 7)) >> 15);
                }
            }
            s += dmix;
            /* post-sum unity trim: the ledger above is proven EXACT in the
             * suite's VpHeadroomLedger (worst 23591 < 32767, 28% margin) */
            s = (s * (int32_t)GL_MIX_GAIN_Q15) >> 15;
        }
#endif
        if (gl_mod_on) {
            /* TREMOLO: downward-only amplitude pulse -- the Q15 gain never rises
             * above unity, so the four-lane headroom math (~28.7k worst case <
             * 32767) survives untouched; dips only, never boosts. */
            s = (s * (int32_t)(32767 - (((32767 + lfo) * (int32_t)GL_TREM_DEPTH_Q15) >> 15))) >> 15;
        }
#if GLISER_SPINE
        if (gl_shed_left) {
            int32_t g = ag_kill_fade_step(GL_LVL, gl_shed_left--);
            s = (s * g) >> 15;                           /* the P2 fade, platform-shaped */
        }
#endif
        out[2u * i] += s;
        out[2u * i + 1u] += s;
    }
}

AG_RESIDENT static void gl_pub(uint32_t s16, uint8_t on, uint8_t w, uint8_t flags)
{   /* the publisher: slot fill, barrier, THEN index bump (payload before flag) */
    volatile glq_bucket_t *b = &glq_b[glq_pub % GLQ_N];
    b->s16 = (uint8_t)s16;
    b->on = on;
    b->w = w;
    b->flags = flags;
    RING_PUBLISH();
    glq_pub++;
}

/* Player-note bookkeeping stamped between boundaries so the boat feels the
 * player MID-sixteenth too (weights and counts saturate; a pending merge can
 * never overflow the ring because publishing happens only at boundaries). */
static volatile uint8_t gl_pend_on;
static volatile uint8_t gl_pend_w;
static volatile uint8_t gl_pend_flags;

AG_RESIDENT static void gl_tick(uint32_t tick, uint32_t ofs)
{   /* called by kit_clock 24 times a quarter, in the ISR: the song AND the
     * publisher hang off the transport's own ticks -- no new timing infra. */
    (void)ofs;
    if (tick % 6u != 0u) return;                    /* act on sixteenth boundaries only */
    uint32_t s16 = (tick / 6u) & 15u;
#if GL_VP_DRUMS
    {   /* duck recovery coefficient, refreshed at the control rate (one tick =
         * one sixteenth): exp(-4/(3 x step_len)) linearised at Q24 -- error
         * < 2 LSB across the whole tempo range (measured offline); the divisor
         * is PROVEN nonzero: KNOB 1 clamps 60..180 BPM -> step_len >= 3675
         * samples, and the defensive clamp holds even against a corrupted
         * latch (RULES.md: test your divisors). */
        uint32_t bpm = clk_tempo;
        if (bpm < 60u) bpm = 60u;
        if (bpm > 180u) bpm = 180u;
        uint32_t sl = 661500u / bpm;                 /* a sixteenth, in samples */
        gl_duck_dec_q24 = (int32_t)(16777216u - ((4u * 16777216u) / (3u * sl)));
    }
#endif
    uint8_t sel = gl_pat_sel;
    if (sel > 2u) sel = 1u;                         /* defensive: always a real pattern */
    /* S2 bank select: the bench working copy wins while it holds an edit
     * (publish-after-payload: gl_bench_live is set AFTER the copy lands, so
     * seeing it live guarantees the payload is complete -- same culture as
     * the request ring); otherwise the slot's evolved take, clamped into
     * the authored shelf. ONE pointer load either way; no calls from here.
     * DRIFT-GUARDED: gl_pat_on (main loop) carries the SAME expression --
     * the app suite pins both sites so the mirror can never diverge from
     * what the ISR fires (conservation identity osum == d depends on it). */
    uint8_t tk = gl_take[sel];
    if (tk >= GL_TAKES) tk = 0u;                    /* defensive: always an authored take */
    const uint8_t (*p)[16] = gl_bench_live
                           ? (const uint8_t (*)[16])gl_work_buf[gl_work_idx]
                           : GL_BANK[sel][tk];
    const uint8_t *pk = p[GL_L_KICK];
    const uint8_t *ph = p[GL_L_HAT];
    const uint8_t *pb = p[GL_L_BASS];
    const uint8_t *pl = p[GL_L_LEAD];
    uint8_t on = 0, w = 0, flags = 0;
#if GL_SLICE_A1 || GL_SLICE_A2
    {   /* HYP slice event stream: ONE fixed-seed recurrence advanced per
         * sixteenth (pure function of tick history -- R3 strengthened form,
         * no clock read). Bit-fields are DISJOINT by design:
         *   [7:0]   reserved          [15:8]  grain-onset lottery
         *   [18:16] offset-table idx  [20:19] drift-interval idx
         * [23:21] reserved          [24]    crackle-sign hold (gl_render)
         * Under GLISER_NOSLICE this whole block compiles out (control = the
         * pre-slice engine); under GLISER_NOSLICE_A2 it still advances so
         * witness 10 can attribute each ingredient separately. */
        uint32_t sea = gl_sea_state;
        if (sea > GL_SEA_HI) sea = GL_SEA_HI;        /* defensive clamp */
        gl_hr = gl_hr * GL_NZ_MUL + GL_NZ_ADD;
        /* grain onsets: density rides the persisted sea state (KNOB2
         * dual-context, documented in the CTRL-MAP). Calm water sprinkles;
         * choppy water crackles. Each onset re-arms the grain envelope;
         * gl_render slews it down to EXACT zero (floor-guarded, C5). */
        if (((gl_hr >> 8) & 0xFFu) < (8u + sea * 24u))
            gl_imp_env = (int32_t)GL_IMP_LVL;
    }
#endif
#if GL_SLICE_A2
    if ((s16 & 15u) == 0u) {                         /* bar edge: drift timer */
        gl_bar_ct++;
        if (gl_drift_bars == 0u) {
            /* weighted near-move draw: OWN integer tables (KB 2.1 principle
             * re-expressed -- no division, masks only; P(hold)=1/2, small
             * moves 1/4, larger excursions 1/4). The harmonic centre moves
             * under the loop instead of sitting on one chord forever. */
            gl_drift_off = GL_OFF_TAB[(gl_hr >> 16) & (GL_OFF_TAB_SZ - 1u)];
            gl_drift_bars = GL_DRIFT_TAB[(gl_hr >> 19) & (GL_DRIFT_TAB_SZ - 1u)];
#ifdef GLISER_DBG
            fprintf(stderr, "DBG DRIFT bar=%lu off=%d next=%u\n",
                    (unsigned long)gl_bar_ct, (int)gl_drift_off,
                    (unsigned)gl_drift_bars);
#endif
        } else {
            gl_drift_bars--;
        }
    }
#endif
    /* consume player requests at the boundary (payload-before-index protocol) */
    while (gl_req_r != gl_req_w) {
        gl_req_t r = gl_req[gl_req_r % GL_REQ_N];
        gl_req_r++;
        gl_voice_on(&gl_v[GL_L_LEAD], gl_shift_note(r.note, gl_oct_shift), 2,
                    (GL_LVL * gl_lead_trim) / 100u);
        on = (on < 255u) ? (uint8_t)(on + 1u) : on;
        uint32_t wa = 32u + r.vel;
        w = (uint8_t)((w + wa > 255u) ? 255u : w + wa);
        flags |= 2u;                                /* bit1: player event */
    }
    /* lane triggers from the pattern step (mute cycle skips a lane's fires) */
    uint8_t kn = pk[s16], hn = ph[s16], bn = pb[s16], ln = pl[s16];
#if GL_VP_SYNTH
    /* hat-link flag for the acid line (amb.c:1157-1159 shape: a hat THIS
     * step raises the accent; links_on() has no GLISER surface, so the link
     * is always live while the acid line is engaged -- documented decision) */
    uint8_t acid_lk = (uint8_t)((hn && gl_mute != 2u) ? 1u : 0u);
#endif
#if GL_SLICE_A2
    if (gl_drift_off) {                             /* HYP slice A2: the harmonic
                                                     * centre transposes the
                                                     * PATTERN bass+lead notes
                                                     * only -- kick/hat stay
                                                     * frozen ("the floor stays",
                                                     * KB 2.6) and PLAYER notes
                                                     * stay raw (expressive
                                                     * sovereignty). Rests stay
                                                     * rests and the clamp range
                                                     * [GL_NOTE_LO, GL_NOTE_HI]
                                                     * excludes 0, so NONZERO
                                                     * COUNTS are invariant:
                                                     * the density ladder, the
                                                     * race conservation identity
                                                     * and the ghost-replay
                                                     * arithmetic are untouched
                                                     * by construction. */
        int32_t t;
        if (bn) {
            t = (int32_t)bn + gl_drift_off;
            if (t < (int32_t)GL_NOTE_LO) t = (int32_t)GL_NOTE_LO;
            if (t > (int32_t)GL_NOTE_HI) t = (int32_t)GL_NOTE_HI;
            bn = (uint8_t)t;
        }
        if (ln) {
            t = (int32_t)ln + gl_drift_off;
            if (t < (int32_t)GL_NOTE_LO) t = (int32_t)GL_NOTE_LO;
            if (t > (int32_t)GL_NOTE_HI) t = (int32_t)GL_NOTE_HI;
            ln = (uint8_t)t;
        }
    }
#endif
    if (kn && gl_mute != 1u) {
#if GL_VP_DRUMS
        {   /* VP kick fire (amb.c:1302-1323 shape): the sweep starts at k_start
             * x the pattern note's EXACT-rational increment (GL_INC) and glides
             * down to it; click, rumble envelopes and drive coefficients load
             * from the slot's kit vector; the sidechain duck arms. The
             * publisher lines below are UNTOUCHED -- event counts invariant,
             * race witnesses [5]/[6] byte-stable by construction. */
            uint8_t kit = GL_SLOT_KIT[sel];          /* sel: defensively clamped above */
            if (kn >= GL_NOTE_LO && kn <= GL_NOTE_HI) {
                int32_t binc = (int32_t)GL_INC[kn - GL_NOTE_LO];
                gl_kick.ph = 0;
                gl_kick.inc_end = binc;
                gl_kick.inc = (binc * GL_KIT_KSTART[kit]) >> 8;
                gl_kick.amp = 32767;
                gl_kick.adec = GL_KIT_ADEC24[kit];
                gl_kick.att = 0;
                gl_kick.ck = 32767;
                gl_kick.cka = GL_KIT_CKA[kit];
                gl_kick.r1 = GL_KIT_KRUM[kit];
                gl_kick.r2 = GL_KIT_KRUM[kit];
                gl_kick.rl1 = 0;
                gl_kick.rl2 = 0;
                gl_kick.rp = 0;
                gl_kick.kdrop = GL_KIT_KDROP[kit];
                gl_kick.knorm = GL_KIT_KNORM[kit];
                gl_kick.krum = GL_KIT_KRUM[kit];
                gl_kick.on = 1;
                gl_duck_q24 = (int32_t)1 << 24;      /* sidechain hit (amb.c:1321) */
#if GL_VP_SYNTH
                /* the kick OPENS the drone filter (stage 3; amb.c:1362
                 * vel-capture shape lk = max(lk, vel) -- vel AUTHORED 0.9
                 * -> Q15 29491 since GLISER cells carry no velocity
                 * dimension). Links always-live while the bed is engaged
                 * AND voiced -- documented decision, no P_LINKS surface
                 * (same culture as the acid's hat-link accents). */
                if (gl_drone_on && gl_drone.on
                    && gl_drone.lk < GL_SYN_DRONE_LKVEL_Q15)
                    gl_drone.lk = GL_SYN_DRONE_LKVEL_Q15;
#endif
            }
        }
#else
        gl_voice_on(&gl_v[GL_L_KICK], kn, 0, GL_LVL);
#endif
#if GL_SLICE_A1
        gl_pump_env = (int32_t)GL_PUMP_MAX;         /* KB 2.5: the kick pumps --
                                                     * the bed's OWN duck. Since the
                                                     * VP wave the tonal bus also
                                                     * carries the studied sidechain
                                                     * (amb.c:3139-3151), so the bed
                                                     * remains the harder-ducked
                                                     * surface, as studied. */
#endif
        on = (on < 255u) ? (uint8_t)(on + 1u) : on;
        w = (uint8_t)((w + GL_W_KICK > 255u) ? 255u : w + GL_W_KICK);
    }
    if (hn && gl_mute != 2u) {
#if GL_VP_DRUMS
        {   /* VP hat fire: the kit metal speaks (four TR-808-ratio squares +
             * kit noise through the Chamberlin HP); per-step HAT PITCH is a
             * documented exclusion -- this bank has no tune surface, and the
             * studied hats are kit-metal too (amb.c:983,2932-2936). Re-fire
             * resets in place; the attack softening hides the edge (C5 by
             * construction, amb.c:2949 culture). */
            uint8_t kit = GL_SLOT_KIT[sel];
            uint32_t j2;
            for (j2 = 0; j2 < 4u; j2++)
                gl_hat.mph[j2] = 0;
            gl_hat.x1 = 0;
            gl_hat.x2 = 0;
            gl_hat.hpq = 23593;                      /* 0.72 fixed, Q15 */
            gl_hat.amp = 32767;
            gl_hat.adec = GL_KIT_ADECH24[kit];
            gl_hat.att = 0;
            gl_hat.hnoise = GL_KIT_HNOISE[kit];
            gl_hat.hkit = kit;
            gl_hat.on = 1;
        }
#else
        gl_voice_on(&gl_v[GL_L_HAT], (uint8_t)(hn + 24u), 1, GL_LVL);
#endif
        on = (on < 255u) ? (uint8_t)(on + 1u) : on;
        w = (uint8_t)((w + GL_W_HAT > 255u) ? 255u : w + GL_W_HAT);
    }
    if (bn && gl_mute != 3u) {
        gl_voice_on(&gl_v[GL_L_BASS], bn, 0, GL_LVL);
        on = (on < 255u) ? (uint8_t)(on + 1u) : on;
        w = (uint8_t)((w + GL_W_BASS > 255u) ? 255u : w + GL_W_BASS);
    }
    if (ln && gl_mute != 4u) {
        gl_voice_on(&gl_v[GL_L_LEAD], gl_shift_note(ln, gl_oct_shift), 2,
                    (GL_LVL * gl_lead_trim) / 100u);
        on = (on < 255u) ? (uint8_t)(on + 1u) : on;
        w = (uint8_t)((w + GL_W_LEAD > 255u) ? 255u : w + GL_W_LEAD);
        if ((s16 & 7u) == 0u) flags |= 4u;          /* bit2: accent on the beat */
    }
#if GL_VP_SYNTH
    {   /* ---- ACID LINE step machine (stage 2; amb.c:1141-1176 acid_step
         * mirror, TICK DOMAIN ONLY -- zero per-sample work here). Engagement
         * is BTN_ARP (dead-button arc #4 earned); runtime-only BY DESIGN
         * (schema v2 frozen; TECHNICAL.md section 20.5). Publisher lines are
         * untouched: event counts invariant, regressions [5]/[6] byte-stable
         * by construction, and the default-DISALLOWED engage flag keeps every
         * pre-stage witness byte-identical until someone earns the line. */
        if (!gl_acid_on) {
            gl_acid.amp_t = 0;                  /* release culture: the edge */
            gl_acid.gate_left = 0;              /* slew in gl_render carries */
        } else {
            /* regrow sentinel: slot switch or fresh engage re-rolls the masks
             * (amb.c:1128-1130 ac_regrow shape; lengths come from the slot
             * table -- HARBOR 12 even-lock, OPEN WATER 7 ODD (turns against
             * the bar by construction: the polyrhythm signature), REGATTA 16) */
            if (gl_ac_sel_seen != sel) {
                gl_ac_sel_seen = sel;
                gl_ac_len = GL_SYN_SLOT_LEN[sel];
                gl_ac_anchor = GL_SYN_SLOT_ANCHOR[sel];
                gl_acid.flavor = GL_SYN_SLOT_FLAVOR[sel];
                gl_ac_pos = 0;
                GL_AC_REGROW();
            }
            uint8_t st = gl_ac_pos;
            uint8_t len = gl_ac_len;
            uint8_t prev = (uint8_t)((st + len - 1u) % len);
            uint16_t m = (uint16_t)(1u << st);
            if (gl_ac_gate & m) {                       /* a gated step */
                int32_t n = (int32_t)gl_ac_anchor + gl_ac_off[st]
                             + 12 * (int32_t)gl_ac_oct[st];
                /* fold C2..B2 (amb.c:1000-1003 shape; the register home the
                 * wave directive names) -- bounds-proven inside GL_INC */
                while (n > 47) n -= 12;
                while (n < 36) n += 12;
                int32_t nt = (int32_t)GL_INC[(uint8_t)(n - GL_NOTE_LO)];
                uint8_t slid = (uint8_t)(((gl_ac_slide >> prev) & 1u)
                                      && ((gl_ac_gate >> prev) & 1u)
                                      && (gl_acid.amp_t > 0));
                gl_acid.inc_t = nt;
                if (!slid) {                            /* new note: env again */
                    gl_acid.inc = nt;
                    gl_acid.env = 32767;
                    int32_t acc = ((gl_ac_accent & m) ? 32767 : 0);
                    if (acid_lk && acc < GL_SYN_LKHAT_Q15)
                        acc = GL_SYN_LKHAT_Q15;          /* hat-link raises it */
                    gl_acid.acc = acc;
                    gl_acid.amp_t = 32767;
                    gl_acid.edec = acc ? GL_SYN_EDEC_ACC_Q24 : GL_SYN_EDEC_Q24;
                    gl_acid.note = (uint8_t)n;
                    gl_acid.on = 1;
                }
                gl_acid.sliding = slid;
                /* gate: 0.55 x step_len samples (amb.c:1164); step_len from
                 * the SAME tempo clamp as the duck-recovery coefficient above
                 * (drift-guarded: the suite pins both expressions) */
                uint32_t bpm = clk_tempo;
                if (bpm < 60u) bpm = 60u;
                if (bpm > 180u) bpm = 180u;
                uint32_t sl = 661500u / bpm;
                gl_acid.gate_left = ((gl_ac_slide & m)
                                     ? -1                     /* slide-held  */
                                     : (int32_t)((sl * 18022u) >> 15));
                                    /* u32 product proven safe: sl <= 11025
                                     * (60 BPM floor) x 18022 = 198,692,550 <
                                     * 2^31 -- NO 64-bit site needed, chip-law
                                     * budget untouched (baseline had zero
                                     * uint64 casts; keeps it that way) */
#ifdef GLISER_DBG
                fprintf(stderr, "DBG ACID st=%u n=%u slid=%u acc=%d lk=%u\n",
                        (unsigned)st, (unsigned)n, (unsigned)slid,
                        (int)gl_acid.acc, (unsigned)acid_lk);
#endif
            } else if (gl_acid.gate_left < 0) {  /* slide into a rest: let go */
                gl_acid.gate_left = 0;
                gl_acid.amp_t = 0;
            }
            if (++gl_ac_pos >= len) {           /* loop end: MUTATE re-rolls */
                gl_ac_pos = 0;
                /* p = MUT x 0.0025 + 0.05 x evolve (amb.c:1132-1139); MUT
                 * authored 40, evolve proxy authored 0.5 midpoint (no evolve
                 * surface) -> p = 0.125 -> byte threshold 32/256 */
                for (uint8_t ms = 0u; ms < len; ms++) {
                    GL_AC_ADV();
                    if (((uint8_t)(gl_ar >> 16)) < GL_SYN_MUTP)
                        GL_AC_ROLL(ms);
                }
            }
        }
    }
#endif
#if GL_VP_SYNTH
    {   /* ---- DRONE BED step machine (stage 3; TICK DOMAIN ONLY -- zero
         * per-sample work here; the render body carries the voice). The
         * bed is NOT mask-generative: it rides the slot's harmonic root
         * (amb.c:1051 bass_to(chord root) shape folded onto GLISER's
         * anchor-as-root culture) and breathes on the bar tide. Engagement
         * is BTN_SEQ (dead-button arc #5 earned); runtime-only BY DESIGN
         * (schema v2 frozen; TECHNICAL.md section 20.4). Publisher lines
         * untouched: event counts invariant, regressions [5]/[6]
         * byte-stable by construction; the default-DISALLOWED engage flag
         * keeps every pre-stage witness byte-identical until someone earns
         * the line. */
        if (gl_drone_on) {
            uint8_t rise = (uint8_t)((clk_run && !glp_drun_seen) ? 1u : 0u);
            glp_drun_seen = clk_run ? 1u : 0u;
            if (glp_sel_seen != sel || rise) {
                glp_sel_seen = sel;
                gl_drone.flavor = GL_SYN_SLOT_DRONE_FLAVOR[sel];
                /* the note: slot anchor folded DOWN one octave into the
                 * C1..B1 home (anchors 38/36/40 -> 26/24/28, all inside
                 * the GL_SYN_DRONE_INC window); Q8 semitones absolute */
                gl_drone.tgt_q8 = (int32_t)(GL_SYN_SLOT_ANCHOR[sel] - 12) * 256;
                if (!gl_drone.on) {
                    /* fresh grow: snap the note (amb.c:2104 bass.note =
                     * bass.target on a new press) and breathe the envelope
                     * in (amb.c:1091 env_up = 1 on each chord -- the
                     * chord-fold trigger) */
                    gl_drone.on = 1;
                    gl_drone.note_q8 = gl_drone.tgt_q8;
                }
                gl_drone.env_up = 1;
                glp_tb16 = 0;
            } else if (++glp_tb16 >= GL_SYN_DRONE_TBARS16) {
                /* the bar-tide retrigger: every 4 bars (AUTHORED TRIG_BARS
                 * entry -- amb.c:1408-1430 folds the per-chord trigger onto
                 * the bar clock because GLISER carries no chord engine) */
                glp_tb16 = 0;
                if (gl_drone.on)
                    gl_drone.env_up = 1;
            }
        }
    }
#endif
    if ((s16 & 15u) == 0u) flags |= 1u;             /* bit0: downbeat */
    /* merge mid-sixteenth player events since the last boundary */
    on = (uint8_t)((on + gl_pend_on > 255u) ? 255u : on + gl_pend_on);
    w = (uint8_t)((w + gl_pend_w > 255u) ? 255u : w + gl_pend_w);
    flags |= gl_pend_flags;
    gl_pend_on = 0; gl_pend_w = 0; gl_pend_flags = 0;
    gl_pub(s16, on, w, flags);
    /* gates: hats and the lead ring one sixteenth past their step (simple,
     * musical); the ENV hold extends the lead's ring; kicks/basses are retrigger
     * dipped one-shots already. Muted lanes stay silent. */
#if GL_VP_DRUMS
    /* VP: the hat engine exponential-decays per its kit vector (a drum-machine
     * hat, amb.c:2948 culture) -- the old pattern-gap choke on the dormant
     * legacy hat voice is retired with it; the lead gate below is unchanged. */
#else
    if (!ph[s16] && gl_v[GL_L_HAT].note && gl_mute != 2u) gl_voice_off(&gl_v[GL_L_HAT]);
#endif
    if (!pl[s16] && gl_v[GL_L_LEAD].note && !gl_sustain && !(flags & 2u))
        gl_voice_off(&gl_v[GL_L_LEAD]);
}

AG_RESIDENT static void app_audio(int32_t *out, uint32_t n)
{   /* the platform's contract, unchanged: fill n stereo frames. The transport
     * runs FIRST (its ticks publish the activity buckets), then the mix.
     * Stopped transport SILENCES: every voice is released through the same
     * floor-guarded glides (C5-safe, no clicks), so a stop reaches true
     * silence -- the precondition for the persistence wave's silence-gated
     * writer (TECHNICAL.md section 10). Without this the lanes that were
     * sounding at the stop edge would hold their level forever (measured:
     * RMS pinned post-HOME), and the confirmed-silence gate could only ever
     * expire into the platform's forced-erase escape. Idempotent per block;
     * inlined here (no new symbol) so the residency set is untouched.
     * S1 sound wave: the shared LFO restarts PHASE-ALIGNED after a stop (a
     * re-engaged vibrato always begins from its centre), and under the
     * GLISER_UI_PROBE host-measurement build the whole block is timed --
     * modulation paths included (witness 9); device builds compile the
     * timing hooks away entirely. */
#if defined(GLISER_UI_PROBE)
    gl_audprobe_begin();
#endif
    clock_audio(n);
    if (!clk_run) {
        uint32_t k;
        gl_lfo_ph = 0;                              /* S1: phase-aligned restart */
#if GL_SLICE_A2
        gl_drift_off = 0;                           /* P3 slice: the harmonic   */
        gl_drift_bars = (uint8_t)GL_DRIFT_INIT;     /*  centre re-centres per   */
#endif                                             /*  run -- phase-aligned     */
        for (k = 0; k < 4u; k++) {                  /*  restart, S1 culture)    */
            gl_v[k].note = 0;
            gl_v[k].pend_note = 0;
            gl_v[k].dip = 0;
            gl_v[k].amp_tgt = 0;
        }
        /* NOTE: the grain-bed envelopes (gl_bed_env / gl_pump_env /
         * gl_imp_env) are deliberately NOT hard-zeroed here -- gl_render
         * slews them to their floor through the same resident floor-guarded
         * glide as the voice releases (C5: no step discontinuity, no click;
         * exact-zero arrival keeps the engine's quiet-word honest and the
         * tail-RMS witness at 0.0). The VP drum engines self-release inside
         * gl_render the same way (per-sample floor-guarded slew while
         * !clk_run, exact-zero cutoff), so the stop reaches true silence
         * with the engines included -- measured in the wave's silence-gate
         * witness tails. */
    }
    gl_render(out, n);
#if defined(GLISER_UI_PROBE)
    gl_audprobe_end();
#endif
}

/* ============================= AUDIO PATH END =============================== */

/* ============================ GL-PERSIST BEGIN ==============================
 * Session persistence (R5 discharged; the architecture lives in TECHNICAL.md
 * section 10, the G1 race-mode evolution in section 14). The eight session
 * parameters that make a setup recognisable -- tempo, sea state, pattern, lead
 * trim, octave bias, water colour, lane mute, FX toggle -- survive a power-off,
 * and since the G1 wave so do the bounded BEST-RUN GHOST RECORDS (schema v2).
 * The LIVE crossing state (boat cell, in-race distance, wake trail) stays
 * RAM-only by design: a saved session restores the SETUP and the record of
 * your best runs, never a mid-race position, and the transport ALWAYS powers
 * up halted (a restored session must not blast audio at boot).
 *
 * LAWS honoured here (absolute):
 *  - NO direct flash calls from engine logic, anywhere in this file: writes
 *    route through the platform's OWN sanctioned writers settings_save()/
 *    settings_load() (scan-tested: those symbols appear ONLY inside these
 *    markers; fl_erase4k/fl_write/st_read appear nowhere). On spine-era bases
 *    settings_save -> platform.c area_save gives the culture for free:
 *    [magic][length][crc32] sector envelope, HEADER LAST ("a cut save stays
 *    invalid", platform.c:268), erase gated by ag_erase_gate_wait() (bounded
 *    AG_SAVE_WAIT_MS, WDT-fed, counted-forced escape, platform.c:178-195).
 *    The builder stamps the sector magic from app.json store_magic ("GLSR"),
 *    so another firmware's data at the same sector is refused by magic
 *    mismatch before any of the layers below run (store.h fork culture).
 *  - Main-loop only: gl_persist_poll() rides app_main()'s cadence; the audio
 *    ISR never touches storage; the LED confirm is deadline-driven HERE
 *    (zero ISR-path pixels law).
 *  - Silence gate (the write may only happen inside a confirmed-quiet
 *    moment): engine-quiet (every voice released -- no note, amplitude, dip,
 *    parked note or target level; the P2 fade done where the spine exists)
 *    AND transport stopped AND, where audio_guarantee.h exists, the
 *    platform's output_silent() (~300 ms CONFIRMED true silence on the
 *    served output incl. tails, API.md:271-272). Stopped transport silences
 *    the lanes (app_audio release-on-stop), so the window is REACHABLE
 *    instead of degenerating into forced erases. Pre-spine bases carry the
 *    engine-side gate alone -- documented dual-tree reality, not a gap.
 *  - Wear doctrine (platform.c:235: "save when nothing plays, not on every
 *    knob step"; sectors wear ~100k erases): dirty-flag armed by parameter
 *    changes ONLY (never per-knob-tick writes), 2 s settle after the last
 *    change (dinghy.c:586 precedent), whole-record signature dedupe (an
 *    unchanged session never rewrites -- the DT autosave_sig economy studied
 *    in DT-DEEP-STUDY.md section 4.2), a minimum gap between ANY two writes,
 *    and bounded retries: a failed write backs off GL_SESS_RETRY_MS and gives
 *    up the episode after GL_SESS_FAILS_MAX consecutive failures (DT
 *    AS_RETRY precedent). A save that did not happen is NOT confirmed: no
 *    LED pulse on failure.
 *  - Refusal culture on boot (SubCore settings culture: magic-tagged records,
 *    area_load/sector_load discipline, copy-before-fail): absent record,
 *    foreign magic, bad length, platform CRC32 failure, schema-epoch
 *    mismatch, inner-checksum failure, or ANY field outside its allow-list
 *    range => the WHOLE record is refused and the compiled defaults stand.
 *    Never a crash-boot, never a hang: one bounded sector read plus
 *    fixed-size field checks, no loop over untrusted data beyond that.
 *
 * Schema v1 -- 11 bytes, versioned for forward compatibility:
 *   [0]  ver  = GL_SESS_VER (1)          [1]  len  = GL_SESS_LEN (11)
 *   [2]  tempo   60..GL_TEMPO_HI         [3]  sea    0..GL_SEA_HI
 *   [4]  pat     0..GL_PAT_HI            [5]  trim   0..GL_TRIM_HI
 *   [6]  oct     0..GL_OCT_HI            [7]  skin   0..GL_SKIN_HI
 *   [8]  mute    0..GL_MUTE_HI           [9]  fx     0..1
 *   [10] chk: CRC-8 (poly 0x07, tableless) over bytes [0..9]
 *
 * Schema v2 (G1 race-modes wave) -- 54 bytes, the SAME parameter prefix plus
 * bounded ghost-run records; this is what every write emits from now on:
 *   [0]  ver  = GL_SESS_VER2 (2)         [1]  len  = GL_SESS_LEN2 (54)
 *   [2..9] the eight session parameters -- IDENTICAL positions and meanings
 *          as v1 (the prefix identity is drift-guarded by the app suite, so
 *          "v1 loads as a v2 prefix" is a proved fact, not a hope)
 *   [10] gver = GL_GH_VER (1): the ghost-slot layout epoch
 *   [11 + s*GL_GH_SLOT ..] per slot s (GL_GHOST_SLOTS of them, GL_GH_SLOT =
 *          GL_GH_HDR + GL_RACE_BEATS bytes each):
 *          [pat][mute][score_lo][score_hi][steps][stream x GL_RACE_BEATS]
 *          -- stream[beat] = the runner's PLAYER note events accrued in that
 *          beat of the recorded run (a saturating 0..255 byte; realistic
 *          values <= ~10). The boat trajectory itself is NEVER stored: it is
 *          reconstructed deterministically by replaying the stream through
 *          the same consumption arithmetic (tick domain only, R2 by
 *          construction -- no wall clock anywhere in the replay path).
 *   [GL_SESS_LEN2-1] chk: CRC-8 over bytes [0 .. LEN2-2]
 * Empty slot rule: steps == 0 => the WHOLE slot must read zero (unambiguous
 * emptiness). Valid slot allow-lists: pat <= GL_PAT_HI, mute <= GL_MUTE_HI,
 * score <= GL_SCORE_HI, steps <= GL_RACE_BEATS.
 *
 * MIGRATE-VS-REFUSE verdict for v1 records (decided + justified here and in
 * TECHNICAL.md section 14): a v1 record LOADS FINE for its session parameters
 * and its ghosts simply start EMPTY -- it is NOT refused. Reasons: (a) the
 * [2..9] prefix means exactly the same things in both epochs, so accepting
 * it misreads nothing; (b) refusing would destroy an owner's saved setup for
 * a feature that did not exist when they saved it; (c) "no ghost fields" is
 * semantically TRUE for a v1 era ("no runs recorded yet"), not corrupt; (d)
 * wear economy: migration rides the user's NEXT natural armed write (one
 * erase, whole record), never a boot-time forced rewrite. Everything else
 * keeps the loud-refusal discipline: a future v3 refuses v2 by epoch+length,
 * v2 refuses v3 (and any truncated/extended/checksum-bad/out-of-range image)
 * WHOLE, compiled defaults standing. The platform envelope carries the
 * record LENGTH, so boot loads in two bounded steps: current epoch (54 B)
 * first, legacy epoch (11 B) second -- a wrong-length request refuses at the
 * envelope BEFORE any inner layer runs, which is exactly the culture we want.
 * The app suite mirrors this layout independently
 * (apps/gliser/tests/test_gliser.py) and drift-guards every constant against
 * THIS source.
 */
#define GL_SESS_VER         1u    /* legacy epoch: v1 records still LOAD (migrate) */
#define GL_SESS_LEN         11u   /* legacy v1 record length                      */
#define GL_SESS_VER2        2u    /* current epoch: params + ghost-run records    */
#define GL_GH_VER           1u    /* ghost-slot layout epoch                      */
#define GL_GH_HDR           5u    /* slot header: pat, mute, score_lo, score_hi, steps */
#define GL_GH_SLOT          (GL_GH_HDR + GL_RACE_BEATS)             /* 21 B per ghost */
#define GL_SESS_LEN2        (11u + GL_GHOST_SLOTS * GL_GH_SLOT + 1u) /* 54 B */
#define GL_SESS_SETTLE_MS   2000u   /* quiet period after the last change   */
#define GL_SESS_GAP_MS      2000u   /* min gap between ANY two writes       */
#define GL_SESS_RETRY_MS    1000u   /* back-off after a failed write        */
#define GL_SESS_FAILS_MAX   5u      /* consecutive failures -> drop episode */
#define GL_LED_CONFIRM_MS   300u    /* solid SAVE-LED pulse on a commit     */

static uint8_t gl_sess_buf[GL_SESS_LEN2];  /* canonical mirror of the accepted record */
static uint8_t gl_cand[GL_SESS_LEN2];      /* encode target for the next attempt      */
static uint8_t gl_sess_n;                  /* accepted record length: 11 (v1) | 54 (v2) */
static uint8_t gl_sess_v1;                 /* a v1 record stands: the next armed write
                                            * migrates it to v2 whole (params ride
                                            * along; ghosts start EMPTY)              */
static uint8_t gl_sess_have;              /* a record is loaded/written this power-on */
static uint8_t gl_sess_dirty;             /* parameters changed since the last write  */
static uint8_t gl_sess_req;               /* SAVE/HOME/race-finish armed a commit     */
static uint8_t gl_sess_fails;             /* consecutive failed-write counter          */
static uint32_t gl_t_change;              /* fm1_ms of the last parameter change       */
static uint32_t gl_t_written;             /* fm1_ms of the last successful write       */
static uint32_t gl_t_retry;               /* fm1_ms before which a failure is not retried */
static uint32_t gl_led_until;             /* SAVE-LED confirm-pulse deadline           */

/* ---- ghost storage mirrors (committed run records; the playback side lives
 * in the main-loop race block). One writer culture: these mutate ONLY via
 * gl_ghost_commit() at a race finish and gl_persist_boot(), and they leave
 * flash ONLY through gl_sess_encode() inside the gated chain below -- the
 * ghosts ride the session record, so there is exactly ONE writer, ONE gate
 * chain and ZERO new erase paths (wear-economy math: TECHNICAL.md section 14). */
static uint8_t gl_gh_stream[GL_GHOST_SLOTS][GL_RACE_BEATS];  /* player events per beat */
static uint8_t gl_gh_pat[GL_GHOST_SLOTS];                   /* signature: pattern     */
static uint8_t gl_gh_mute[GL_GHOST_SLOTS];                  /* signature: lane mute   */
static uint16_t gl_gh_score[GL_GHOST_SLOTS];                /* final score            */
static uint8_t gl_gh_steps[GL_GHOST_SLOTS];                 /* beats recorded (0=empty)*/
static uint8_t gl_gh_have;                                  /* bit i: slot i valid    */

static void gl_mark_sess(void)            /* every parameter mutation funnels here */
{
    gl_sess_dirty = 1;
    gl_t_change = fm1_ms;
}

static uint8_t gl_crc8(const uint8_t *p, uint32_t n)
{   /* tableless CRC-8 poly 0x07 -- the platform's tableless-crc32 culture,
     * one exponent smaller; event-time cost only (~88 iterations per encode) */
    uint8_t c = 0;
    uint32_t i, b;
    for (i = 0; i < n; i++) {
        c ^= p[i];
        for (b = 0; b < 8u; b++)
            c = (c & 0x80u) ? (uint8_t)((c << 1) ^ 0x07u) : (uint8_t)(c << 1);
    }
    return c;
}

static void gl_sess_encode(uint8_t *r)
{   /* live state -> canonical record (ALWAYS schema v2 from this wave on:
     * a standing v1 record migrates on the next armed write, whole record,
     * one erase -- never a boot-time rewrite). Tempo is clamped into the
     * record range on the way out (the kit allows 40..240; the session owns
     * 60..180). The [2..9] parameter positions are IDENTICAL to v1's. */
    uint32_t t = clk_tempo;
    uint32_t s;
    if (t < GL_TEMPO_LO) t = GL_TEMPO_LO;
    if (t > GL_TEMPO_HI) t = GL_TEMPO_HI;
    r[0] = (uint8_t)GL_SESS_VER2;
    r[1] = (uint8_t)GL_SESS_LEN2;
    r[2] = (uint8_t)t;
    r[3] = gl_sea_state;
    r[4] = gl_pat_sel;
    r[5] = gl_lead_trim;
    r[6] = gl_oct_shift;
    r[7] = gl_palette;
    r[8] = gl_mute;
    r[9] = gl_fx_on ? 1u : 0u;
    r[10] = (uint8_t)GL_GH_VER;
    for (s = 0; s < GL_GHOST_SLOTS; s++) {
        uint8_t *g = r + 11u + s * GL_GH_SLOT;
        uint32_t i;
        if (gl_gh_steps[s]) {                    /* a committed run rides along */
            g[0] = gl_gh_pat[s];
            g[1] = gl_gh_mute[s];
            g[2] = (uint8_t)(gl_gh_score[s] & 0xFFu);
            g[3] = (uint8_t)(gl_gh_score[s] >> 8);
            g[4] = gl_gh_steps[s];
            for (i = 0; i < GL_RACE_BEATS; i++) g[GL_GH_HDR + i] = gl_gh_stream[s][i];
        } else {                                 /* empty slot: WHOLE slot zero */
            for (i = 0; i < GL_GH_SLOT; i++) g[i] = 0;
        }
    }
    r[GL_SESS_LEN2 - 1u] = gl_crc8(r, GL_SESS_LEN2 - 1u);
}

static int gl_sess_param_ranges(const uint8_t *r)
{   /* the eight allow-list checks shared by BOTH epochs (same ranges, same
     * single-source-of-truth *_HI defines as the knob clamps) */
    if (r[2] < GL_TEMPO_LO || r[2] > GL_TEMPO_HI) return -1;
    if (r[3] > GL_SEA_HI)  return -1;
    if (r[4] > GL_PAT_HI)  return -1;
    if (r[5] > GL_TRIM_HI) return -1;
    if (r[6] > GL_OCT_HI)  return -1;
    if (r[7] > GL_SKIN_HI) return -1;
    if (r[8] > GL_MUTE_HI) return -1;
    if (r[9] > 1u)         return -1;
    return 0;
}

static int gl_sess_apply1(const uint8_t *r)
{   /* LEGACY v1 acceptance (migration verdict, block header): parameters only,
     * ghosts start EMPTY. Validate-then-apply (copy-before-fail culture).
     * 0 = accepted, -1 = whole record refused. */
    if (r[0] != (uint8_t)GL_SESS_VER) return -1;               /* schema epoch   */
    if (r[1] != (uint8_t)GL_SESS_LEN) return -1;               /* truncated/extd */
    if (r[10] != gl_crc8(r, GL_SESS_LEN - 1u)) return -1;      /* inner checksum */
    if (gl_sess_param_ranges(r)) return -1;
    clk_tempo = r[2];
    gl_sea_state = r[3];
    gl_pat_sel = r[4];
    gl_lead_trim = r[5];
    gl_oct_shift = r[6];
    gl_palette = r[7];
    gl_mute = r[8];
    gl_fx_on = r[9];
    return 0;
}

static int gl_sess_apply2(const uint8_t *r)
{   /* CURRENT v2 acceptance: params (prefix-identical to v1) + ghost slots.
     * Every check runs BEFORE any mutation (validate-then-apply). */
    uint32_t s;
    if (r[0] != (uint8_t)GL_SESS_VER2) return -1;              /* schema epoch   */
    if (r[1] != (uint8_t)GL_SESS_LEN2) return -1;              /* truncated/extd */
    if (r[10] != (uint8_t)GL_GH_VER)   return -1;              /* ghost epoch    */
    if (r[GL_SESS_LEN2 - 1u] != gl_crc8(r, GL_SESS_LEN2 - 1u))
        return -1;                                             /* inner checksum */
    if (gl_sess_param_ranges(r)) return -1;
    for (s = 0; s < GL_GHOST_SLOTS; s++) {
        const uint8_t *g = r + 11u + s * GL_GH_SLOT;
        uint32_t k;
        uint32_t steps = g[4];
        uint32_t score = (uint32_t)g[2] | ((uint32_t)g[3] << 8);
        if (steps > GL_RACE_BEATS) return -1;                  /* allow-lists:  */
        if (steps == 0u) {
            for (k = 0; k < GL_GH_SLOT; k++)                   /* empty => whole zero */
                if (g[k]) return -1;
            continue;
        }
        if (g[0] > GL_PAT_HI)  return -1;
        if (g[1] > GL_MUTE_HI) return -1;
        if (score > GL_SCORE_HI) return -1;
        /* stream bytes are raw player-event counts saturated at 255 by the
         * recorder itself: bounded by construction, so the LENGTH, signature
         * and checksum layers above carry the refusal discipline (a per-byte
         * range check on a uint8_t could never fire and would only add noise) */
    }
    /* every check passed -- now mutate (and only now) */
    clk_tempo = r[2];
    gl_sea_state = r[3];
    gl_pat_sel = r[4];
    gl_lead_trim = r[5];
    gl_oct_shift = r[6];
    gl_palette = r[7];
    gl_mute = r[8];
    gl_fx_on = r[9];
    gl_gh_have = 0;
    for (s = 0; s < GL_GHOST_SLOTS; s++) {
        const uint8_t *g = r + 11u + s * GL_GH_SLOT;
        uint32_t i;
        if (!g[4]) continue;                                   /* empty slot */
        for (i = 0; i < GL_RACE_BEATS; i++) gl_gh_stream[s][i] = g[GL_GH_HDR + i];
        gl_gh_pat[s] = g[0];
        gl_gh_mute[s] = g[1];
        gl_gh_score[s] = (uint16_t)((uint32_t)g[2] | ((uint32_t)g[3] << 8));
        gl_gh_steps[s] = (uint8_t)g[4];
        gl_gh_have |= (uint8_t)(1u << s);
    }
    return 0;
}

static void gl_ghost_commit(uint8_t slot, uint8_t pat, uint8_t mute,
                            uint16_t score, const uint8_t *stream, uint8_t steps)
{   /* the ONE door into ghost storage (called at a race finish, main-loop
     * domain): bounded refusal of nonsense first, then the RAM mirrors. The
     * mirrors reach flash ONLY through the gated encode/poll chain below. */
    uint32_t i;
    if (slot >= GL_GHOST_SLOTS || steps > GL_RACE_BEATS || score > GL_SCORE_HI)
        return;
    if (!steps) return;                        /* an unfinished run is never stored */
    for (i = 0; i < GL_RACE_BEATS; i++) gl_gh_stream[slot][i] = stream[i];
    gl_gh_pat[slot] = pat;
    gl_gh_mute[slot] = mute;
    gl_gh_score[slot] = score;
    gl_gh_steps[slot] = steps;
    gl_gh_have |= (uint8_t)(1u << slot);
#ifdef GLISER_DBG
    fprintf(stderr, "DBG GHOST commit slot=%u pat=%u mute=%u score=%u steps=%u stream=",
            (unsigned)slot, (unsigned)pat, (unsigned)mute,
            (unsigned)score, (unsigned)steps);
    for (i = 0; i < GL_RACE_BEATS; i++) fprintf(stderr, "%02X", gl_gh_stream[slot][i]);
    fprintf(stderr, "\n");
#endif
}

static void gl_persist_boot(void)
{   /* boot-time load, called from gl_boot() BEFORE the first paint so a
     * restored session paints correctly. Any refusal leaves the compiled
     * defaults standing (their static initialisers ARE the defaults).
     * TWO BOUNDED LOAD STEPS because the platform envelope carries the
     * record LENGTH: current epoch (v2, 54 B) first, legacy epoch (v1, 11 B)
     * second -- a wrong-length image refuses at the envelope before any
     * inner layer runs. A v1 acceptance marks gl_sess_v1: the NEXT armed
     * write migrates the record to v2 whole (params ride along, ghosts
     * empty); nothing is rewritten at boot, ever. */
    uint8_t r[GL_SESS_LEN2] = {0};   /* zeroed: keeps the two-step load provably
                                      * initialised for the compiler too (the
                                      * writers fill it on success only) */
    uint32_t i;
    gl_sess_have = 0; gl_sess_dirty = 0; gl_sess_req = 0; gl_sess_fails = 0;
    gl_sess_n = 0; gl_sess_v1 = 0;
    gl_t_written = 0; gl_t_retry = 0; gl_led_until = 0;
    if (settings_load(r, sizeof r)) {                       /* v2 attempt */
        if (settings_load(r, GL_SESS_LEN)) {                /* legacy v1 probe */
            if (gl_sess_apply1(r) == 0) {
                for (i = 0; i < GL_SESS_LEN; i++) gl_sess_buf[i] = r[i];
                gl_sess_n = (uint8_t)GL_SESS_LEN;
                gl_sess_v1 = 1;                             /* migrate-on-write flag */
                gl_sess_have = 1;
#ifdef GLISER_DBG
                fprintf(stderr, "DBG PERSIST boot v1-migrate\n");
#endif
            }
            return;
        }
        return;    /* absent/foreign/corrupt in BOTH shapes: defaults stand */
    }
    if (gl_sess_apply2(r)) return;           /* epoch/gver/checksum/range refusal */
    for (i = 0; i < GL_SESS_LEN2; i++) gl_sess_buf[i] = r[i];
    gl_sess_n = (uint8_t)GL_SESS_LEN2;
    gl_sess_have = 1;
#ifdef GLISER_DBG
    fprintf(stderr, "DBG PERSIST boot %s\n", gl_sess_v1 ? "v1-migrate" : "v2");
#endif
}

#if GLISER_SPINE
#define GL_SILENT_OK() output_silent()   /* platform's word: ~300 ms confirmed */
#else
#define GL_SILENT_OK() 1                 /* pre-spine bases: the engine-side gate
                                         * (quiet + stopped + settle) carries it alone */
#endif

static int gl_quiet(void)
{   /* the engine's word (dinghy.c:292 quiet() shape, my own expression):
     * nothing sounds, not even a release, dip, parked note, target level or
     * P2 fade. gl_v[] is ISR-written and this is its FIRST main-loop reader:
     * the volatile-qualified cast forces fresh loads every poll (no cached
     * copies across the settings_save call boundary) WITHOUT touching the
     * resident struct definition -- zero carve/residency impact. Aligned
     * 32-bit/8-bit loads are atomic on this core (house RULES.md:38 premise,
     * the dinghy.c voice[] precedent); a stale read can only DEFER the write
     * one pass -- the poll repeats until every domain agrees. */
    const volatile gl_voice_t *v;
    uint32_t k;
    for (k = 0; k < 4u; k++) {
        v = &gl_v[k];
        if (v->note || v->amp || v->dip || v->pend_note || v->amp_tgt) return 0;
    }
#if GL_SLICE_A1 || GL_SLICE_A2
    if (gl_bed_env || gl_pump_env || gl_imp_env) return 0; /* P3 slice: the
                                              * grain-bed envelopes are still
                                              * gliding to their floor -- the
                                              * engine's word must include
                                              * them or the silence-gated
                                              * writer could confirm while
                                              * texture still sounds. Same
                                              * aligned-load premise as above. */
#endif
#if GLISER_SPINE
    if (gl_shed_left) return 0;             /* the P2 fade is still running */
#endif
#if GL_VP_SYNTH
    {   /* S2 sound wave: the acid line is a SUSTAINED source (step machine +
         * envelope tails outlive any single sample), so it JOINS the quiet
         * discipline like the grain-bed envelopes above -- the engine's word
         * must include it or the silence-gated writer could confirm while a
         * slide-held note still rings. Aligned 32-bit/8-bit loads, same
         * volatile-cast premise as gl_v[] (RULES.md:38): fresh loads every
         * poll, resident struct untouched, zero carve/residency impact.
         * gate_left != 0 covers the slide-held sentinel (-1) AND a live
         * countdown; amp_t catches the release edge mid-slew. */
        const volatile gl_acid_t *a = &gl_acid;
        if (a->on || a->amp || a->amp_t || a->env || a->gate_left) return 0;
        {   /* S3 sound wave: the drone bed is a SUSTAINED source too (its
             * envelope tails, the kick-link tail and the glide cursor all
             * outlive any single sample), so it JOINS the quiet discipline
             * exactly like the acid line above -- the engine's word must
             * include it or the silence-gated writer could confirm while a
             * bar-tide retrigger still rings. Aligned loads, same
             * volatile-cast premise (RULES.md:38): fresh loads every poll,
             * resident struct untouched, zero carve/residency impact. */
            const volatile gl_drone_t *d = &gl_drone;
            if (d->on || d->amp || d->env || d->lk) return 0;
        }
    }
#endif
    return 1;
}

static void gl_persist_poll(void)
{   /* main-loop persistence cadence: confirm-pulse deadline, queued-glow,
     * then the gate chain. Every gate must agree before a single byte is
     * erased -- the same "both words must agree" culture as dinghy.c:586. */
    static uint8_t glow_driven;                  /* edge-triggered: the dim
                                                    layer is written only on change */
    uint8_t want = gl_sess_req ? 1u : 0u;
    if (want != glow_driven) {
        glow_driven = want;
        fm1_led_key_glow(BTN_SAVE, want);        /* queued = dim layer */
    }
    if (gl_led_until && fm1_ms >= gl_led_until) {
        gl_led_until = 0;
        fm1_led_key(BTN_SAVE, 0);                     /* pulse ends */
    }
    if (!gl_sess_req) return;
    if (fm1_ms < gl_t_retry) return;                  /* bounded retry back-off */
    if (clk_run) return;                              /* the tune may still sound */
    if (!gl_quiet()) return;                          /* engine's word */
    if (!GL_SILENT_OK()) return;                      /* platform's word (spine era) */
    if (fm1_ms - gl_t_change < GL_SESS_SETTLE_MS) return;      /* settle after change */
    if (gl_sess_have && fm1_ms - gl_t_written < GL_SESS_GAP_MS) return; /* wear throttle */
    gl_sess_encode(gl_cand);
    if (gl_sess_have && gl_sess_n == GL_SESS_LEN2) {   /* signature dedupe: an
                                                         unchanged session never rewrites.
                                                         A standing v1 record can NEVER
                                                         dedupe against a v2 candidate
                                                         (different shape by design): it
                                                         falls through to the migrating
                                                         write below -- one erase, whole
                                                         record, params + empty ghosts. */
        uint32_t i, same = 1;
        for (i = 0; i < GL_SESS_LEN2; i++)
            if (gl_cand[i] != gl_sess_buf[i]) { same = 0; break; }
        if (same) {
            /* already stored -- confirm (truthfully: the record IS in flash /
             * RAM), burn no erase, move no wear timestamp */
            gl_sess_req = 0; gl_sess_dirty = 0;
            gl_led_until = fm1_ms + GL_LED_CONFIRM_MS;
            fm1_led_key(BTN_SAVE, 1);
            return;
        }
    }
    if (settings_save(gl_cand, GL_SESS_LEN2)) {
        /* the write failed (worn/absent flash): back off, bounded episodes,
         * and NEVER confirm a save that did not happen */
        if (++gl_sess_fails >= GL_SESS_FAILS_MAX) { gl_sess_req = 0; gl_sess_dirty = 0; }
        else gl_t_retry = fm1_ms + GL_SESS_RETRY_MS;
        return;
    }
    /* read-back verification (the Dungeon-Tracker dossier section 4.3 calls it
     * cheap -- adopt): re-read the sector and compare, so a write-protected or
     * failing part can never report SAVED. A mismatch counts as a failure. */
    {
        uint8_t rb[GL_SESS_LEN2];
        uint32_t i, same = 1;
        if (settings_load(rb, sizeof rb)) same = 0;
        else
            for (i = 0; i < GL_SESS_LEN2; i++)
                if (rb[i] != gl_cand[i]) { same = 0; break; }
        if (!same) {
            if (++gl_sess_fails >= GL_SESS_FAILS_MAX) { gl_sess_req = 0; gl_sess_dirty = 0; }
            else gl_t_retry = fm1_ms + GL_SESS_RETRY_MS;
            return;
        }
    }
    {
        uint32_t i;
        for (i = 0; i < GL_SESS_LEN2; i++) gl_sess_buf[i] = gl_cand[i];
    }
    gl_sess_n = (uint8_t)GL_SESS_LEN2;
    gl_sess_v1 = 0;                                   /* migrated (or was v2 all along) */
    gl_sess_have = 1;
    gl_sess_req = 0;
    gl_sess_dirty = 0;
    gl_sess_fails = 0;
    gl_t_written = fm1_ms;
    gl_led_until = fm1_ms + GL_LED_CONFIRM_MS;
    fm1_led_key(BTN_SAVE, 1);                         /* confirm pulse begins */
#ifdef GLISER_DBG
    fprintf(stderr, "DBG PERSIST saved %lu ms\n", (unsigned long)fm1_ms);
#endif
}
/* ============================= GL-PERSIST END ================================ */

/* ============================ main-loop domain ============================== */
/* Everything here is derived from consumed buckets; the only wall-clock reads
 * (fm1_ms) are PRESENTATION: the pylon-flash deadline and the shimmer phase.
 * State ADVANCEMENT never reads a clock (TECHNICAL.md §6: events come from
 * ticks, smoothing is pixels). */

static uint32_t gl_ms(void) { return fm1_ms; }
static void gl_mark_field(void) { gl_dirty_field = 1; }
static void gl_mark_hud(void) { gl_dirty_hud = 1; }

/* ---- house string idiom: the chip has no printf; digits go out by hand
 * (the dinghy.c put/put_u pattern, studied-not-copied, main-loop domain only) */
static char *gl_put(char *p, const char *a) { while (*a) *p++ = *a++; *p = 0; return p; }
static char *gl_put_u(char *p, uint32_t v)
{
    char b[10];
    uint32_t n = 0;
    do { b[n++] = (char)('0' + v % 10u); v /= 10u; } while (v);
    while (n) *p++ = b[--n];
    *p = 0;
    return p;
}
static char *gl_put_i(char *p, int32_t v)
{   /* G2: signed readouts (the personal-best delta). Magnitude bounded by
     * GL_SCORE_HI, so the negation can never wrap; '-' only, house style. */
    if (v < 0) { *p++ = '-'; v = -v; }
    return gl_put_u(p, (uint32_t)v);
}

/* ================== PROGRESSION & SCORING (G2 wave) =========================
 * Session telemetry, the records board and the milestone gear. Everything
 * here is MAIN-LOOP DOMAIN: the counters CONSUME the beat quantities the
 * fusion core already computes (density d, the shared law's step) and never
 * write anything the ring, the recorder streams or the ghost arithmetic read
 * -- the binding regression law (ghost-replay determinism, witnesses [5]/[6])
 * holds BY CONSTRUCTION. Full design note: the tunables block above and
 * TECHNICAL.md section 17.
 *
 * STORAGE STANCE (decided + documented BEFORE implementing, per the wave
 * contract): schema v2 stays FROZEN at 54 bytes. The records board is a
 * READ-VIEW over the ALREADY-persisted ghost slots; session stats stay
 * RAM-only by the established doctrine ("a saved session restores the SETUP,
 * never the crossing"); milestone gear is DERIVED from the persisted best --
 * durable across power-offs for free, because the record it hangs off is
 * what flash already keeps. The schema-v3 extension this wave deliberately
 * did NOT take is sketched in TECHNICAL.md section 17 for a future
 * schema-owning wave. Enforced structurally by the app suite (no progression
 * token enters the GL-PERSIST block; GL_SESS_LEN2 stays 54). */

static uint8_t gl_gear_bits(void)
{   /* DERIVED gear, never stored: a PURE function of the standing persisted
     * best record (slot 0). Refusal culture extends to rewards -- a v1-era
     * record (ghosts empty) or a refused/corrupt image yields gear 0/2,
     * compiled defaults standing. O(1): two compares, no tables. */
    uint8_t g = 0;
    if (gl_gh_steps[0]) {                          /* a best run stands at all */
        if (gl_gh_score[0] >= GL_UNLOCK_WAKE)   g |= 1u;   /* GOLD WAKE    */
        if (gl_gh_score[0] >= GL_UNLOCK_LIVERY) g |= 2u;   /* NIGHT LIVERY */
    }
    return g;
}

static void gl_stats_beat(uint16_t d, uint16_t step)
{   /* ONE consumption point per booked beat, BOTH advance paths (the ordinary
     * coupled advance AND the regatta law) -- same quantities, same weights:
     * distance saturates at the display bound; the chain is DENSITY-WEIGHTED
     * (a busy beat d >= GL_BUSY_ON adds one link; a WHITWATER beat
     * d >= GL_RUSH_ON adds one MORE -- the chained squeeze is worth double);
     * a flat beat breaks the chain. Saturating, O(1), integer only. The step
     * passed in is the ONE the advance actually took, so the log can never
     * disagree with the water. */
    uint32_t nd = gl_stat_dist + step;
    gl_stat_dist = (nd > GL_STAT_DIST_MAX) ? GL_STAT_DIST_MAX : nd;
    if (d >= GL_BUSY_ON) {
        uint32_t nc = (uint32_t)gl_combo + 1u + ((d >= GL_RUSH_ON) ? 1u : 0u);
        gl_combo = (nc > GL_COMBO_CAP) ? (uint16_t)GL_COMBO_CAP : (uint16_t)nc;
        if (gl_combo > gl_combo_best) gl_combo_best = gl_combo;
    } else {
        gl_combo = 0;
    }
#ifdef GLISER_DBG
    /* witness leg: one line per consumed beat, carrying the EXACT quantities
     * the law saw -- the probe driver recomputes the whole distance/chain
     * trajectory from these pairs in python and requires a match (behavioural
     * mirror of the weighting/saturation laws, not a paste of the C). */
    fprintf(stderr, "DBG PROG beat d=%u step=%u dist=%u chain=%u top=%u\n",
            (unsigned)d, (unsigned)step, (unsigned)gl_stat_dist,
            (unsigned)gl_combo, (unsigned)gl_combo_best);
#endif
}

static void gl_stats_dock(void)
{   /* the dock rhythm: session telemetry follows the crossing (HOME resets
     * gl_beats/gl_laps today; the G2 counters join them). RECORDS never dock
     * -- the persisted best, its ghost and the derived gear stand forever
     * (they are records, not crossing state; same doctrine as G1's voids). */
    gl_stat_dist = 0;
    gl_combo = 0;
    gl_combo_best = 0;
    gl_stat_races = 0;
    gl_stat_delta = 0;
    gl_stat_first = 0;
}

/* ================== THE PATTERN BANK + TOOL BENCH (S2 wave) =================
 * MAIN-LOOP DOMAIN throughout: every function below derives from consumed
 * buckets or button edges, integer arithmetic only, bounded trips, ZERO wall
 * clock in any advance path (R2 by construction) and ZERO new resident marks
 * (the residency SET stands at 17; the ISR side of this wave is ONE pointer
 * select inside the existing gl_tick -- no new symbols, no new calls).
 *
 * THE SHELF: gl_take[slot] indexes GL_BANK[slot][take]. Tier 0 IS the classic
 * table (referenced, not copied) so the factory default state renders
 * BYTE-IDENTICALLY to the pre-S2 engine. Tiers 1..2 are authored readings of
 * the same rhythmic frame under three invariants the app suite (PatternBank)
 * proves exhaustively from the parsed tables:
 *   FLOOR STAYS   kick + hat rows verbatim copies of tier 0;
 *   COUNTS HOLD   every lane's nonzero-event count IN EVERY BEAT equals
 *                 tier 0's -- so the density ladder, sprint/busy thresholds,
 *                 race conservation (osum == d), frozen pat_beats, ghost
 *                 trajectories, stat chains and the 32-point ceiling
 *                 certificate are TIER-INVARIANT BY CONSTRUCTION. The bank
 *                 changes what you HEAR; the water law never notices;
 *   POOL HOLDS    bass/lead notes stay inside the slot's tier-0 pitch pool,
 *                 so chord drift (A2) keeps re-voicing familiar colours --
 *                 patterns and chords cannot fight.
 *
 * EVOLUTION (activity-derived, tick domain): heat charges on every consumed
 * beat while the transport runs and the machine is idle (+2 busy, +1 quiet,
 * saturating); bars count the same way for the grace gate. When heat reaches
 * GL_EVO_COST and GL_EVO_INIT bars have been consumed, the CURRENT slot steps
 * to the next take INSIDE THE UNLOCKED SET (size 2, or 3 once GOLD WAKE's
 * derived gear bit opens the earned tier -- DERIVED from the standing best via
 * gl_gear_bits(), NEVER stored, monotone, refusal-safe: a corrupt or empty
 * record yields gear 0 and the set stays {0,1}). Evolution HOLDS while a race
 * machine is live (the race groove is the groove you chose) and while the bench
 * holds an edit (your work is never overwritten by the tide). The golden-audio
 * phrase is ~2 bars against a 4-bar grace: the committed fixture is untouched
 * BY DESIGN -- verified by regen COMPARE, no re-baseline ritual invoked.
 *
 * THE BENCH (EDIT, dead-button arc #3 earned): a double-buffered RAM working
 * copy of the sounding grid plus five workshop verbs on a fixed wheel
 * (SHIFT / REVERSE / HUMANIZE / FILL / RESET). Publish-after-payload per the
 * request-ring culture: a verb fills the INACTIVE buffer, publishes through a
 * memory barrier, then flips the volatile index -- the ISR loads ONE pointer
 * per sixteenth, so no torn grid can sound on any board. Refusals: EDIT does
 * nothing while a race machine is live (the water law is sacred), and REC
 * refuses to arm while the bench holds an edit (the record economy runs on
 * REGISTERED grooves -- a ghost's comparability must not depend on hand-edit
 * state the frozen schema cannot carry). Clears: any groove change (KNOB 3
 * slot turn, PRESETS bundle, HOME dock) empties the bench -- it edits THE
 * groove that sounds. Runtime-only BY DESIGN (section 18.6 verdict): none of
 * this state joins the saved session; schema v2 stays frozen at 54 bytes. */

static uint8_t gl_bank_unlocked(void)
{   /* the unlocked-set size for the CURRENT slot: 2 open shelves, +1 earned
     * tier once GOLD WAKE (derived gear bit0) opens it. Pure derivation off
     * the standing best -- O(1), no storage, monotone with the record. */
    return (uint8_t)(2u + ((gl_gear_bits() & 1u) ? 1u : 0u));
}

static void gl_bench_seed(void)
{   /* first EDIT press of a visit: pull the SOUNDING grid (resolved exactly
     * like the two select sites -- bench is dead by definition here, so the
     * bank side) into the INACTIVE buffer. Payload BEFORE the barrier BEFORE
     * the flags: the ISR can only ever see a complete grid. */
    uint8_t sel = gl_pat_sel;
    if (sel > 2u) sel = 1u;                         /* defensive: always real */
    uint8_t tk = gl_take[sel];
    if (tk >= GL_TAKES) tk = 0u;                    /* defensive: always authored */
    const uint8_t (*src)[16] = GL_BANK[sel][tk];
    uint8_t *dst = &gl_work_buf[gl_work_idx ^ 1u][0][0];
    const uint8_t *sp = &src[0][0];
    for (uint32_t i = 0; i < 64u; i++) dst[i] = sp[i];   /* bounded: 64 cells */
    RING_PUBLISH();                                 /* payload complete first */
    gl_work_idx ^= 1u;                              /* then the flip ...        */
    gl_bench_live = 1;                              /* ... then the flag       */
}

static void gl_bench_clear(void)
{   /* any groove change empties the bench: the working copy edits THE groove
     * that sounded; change the groove and the bench stands down. Sound returns
     * to the bank side of the select immediately (flag first: the ISR falls
     * back to the shelf while the buffers go stale-but-unread). */
    if (gl_bench_live) {
#ifdef GLISER_DBG
        /* conditional: traced ONLY when the bench actually stood down, so the
         * everyday groove-turn stays trace-silent for the legacy witnesses */
        fprintf(stderr, "DBG TOOL clear\n");
#endif
        gl_bench_live = 0;
    }
}

static void gl_bench_apply(uint8_t v)
{   /* apply verb v to the LIVE grid, publishing through the inactive buffer.
     * Bounded O(64) integer transforms, main-loop domain, no wall clock.
     * Wheel (fixed order, documented in CTRL-MAP + section 18):
     *   0 SHIFT    -- phase-shift the bar one beat left (melody slides
     *                 against the floor; period-4 drum grids survive intact)
     *   1 REVERSE  -- retrograde every row (the studied tape trick)
     *   2 HUMANIZE -- jitter bass/lead pitches by up to +/-1 semitone from our
     *                 own fixed-seed recurrence (DR-VARY discipline adapted:
     *                 rolls re-derive from the CURRENT copy each press, and
     *                 the NOTE WINDOW clamp keeps every nudge inside the
     *                 audited range; drums untouched -- the floor stays)
     *   3 FILL     -- stamp the last beat's pickup: a ghost kick on the "and"
     *                 of 4 and 16th pushes into the downbeat (counts may move:
     *                 bench space is player agency, race space is law)
     *   4 RESET    -- hand the factory take back (bench stands down) */
    if (v == 4u) { gl_bench_clear(); return; }      /* RESET needs no copy    */
    uint8_t src_i = gl_work_idx, dst_i = (uint8_t)(src_i ^ 1u);
    uint8_t *dp = &gl_work_buf[dst_i][0][0];
    const uint8_t *sp = &gl_work_buf[src_i][0][0];
    for (uint32_t i = 0; i < 64u; i++) dp[i] = sp[i];   /* carry the edit forward */
    switch (v) {
    case 0u:                                        /* SHIFT: rotate left 4   */
        for (uint32_t l = 0; l < 4u; l++) {
            uint8_t tmp[16];                        /* bounded stack row      */
            for (uint32_t s = 0; s < 16u; s++) tmp[s] = gl_work_buf[dst_i][l][(s + 4u) & 15u];
            for (uint32_t s = 0; s < 16u; s++) gl_work_buf[dst_i][l][s] = tmp[s];
        }
        break;
    case 1u:                                        /* REVERSE: retrograde    */
        for (uint32_t l = 0; l < 4u; l++)
            for (uint32_t s = 0; s < 8u; s++) {
                uint8_t t = gl_work_buf[dst_i][l][s];
                gl_work_buf[dst_i][l][s] = gl_work_buf[dst_i][l][15u - s];
                gl_work_buf[dst_i][l][15u - s] = t;
            }
        break;
    case 2u:                                        /* HUMANIZE: +/-1 semitone*/
        for (uint32_t l = GL_L_BASS; l <= GL_L_LEAD; l++)
            for (uint32_t s = 0; s < 16u; s++) {
                uint8_t n = gl_work_buf[dst_i][l][s];
                if (!n) continue;                   /* rests stay rests       */
                gl_tool_rng = gl_tool_rng * GL_TOOL_MUL + GL_TOOL_ADD;
                int32_t t = (int32_t)n + (int32_t)((gl_tool_rng >> 24u) % 3u) - 1;
                if (t < (int32_t)GL_NOTE_LO) t = (int32_t)GL_NOTE_LO;
                if (t > (int32_t)GL_NOTE_HI) t = (int32_t)GL_NOTE_HI;
                gl_work_buf[dst_i][l][s] = (uint8_t)t;
            }
        break;
    default:                                        /* 3 FILL: last-beat stamp*/
        gl_work_buf[dst_i][GL_L_KICK][14u] = 33u;   /* ghost snap on the "and" -- registered to the parity kick's A1 home (stage 1C) */
        gl_work_buf[dst_i][GL_L_HAT][13u]  = 24u;   /* 16th push ...          */
        gl_work_buf[dst_i][GL_L_HAT][15u]  = 24u;   /* ... into the downbeat  */
        break;
    }
    RING_PUBLISH();                                 /* payload complete first */
    gl_work_idx = dst_i;                            /* then the flip; the     */
}                                                   /* live flag stays 1     */

static void gl_evo_beat(uint8_t busy)
{   /* the evolution charge point: ONE call per consumed beat while the tide
     * is allowed to move (transport running, machine idle, bench standing
     * down -- the caller gates). O(1): two adds, one modulo, zero allocations.
     * Cadence: GL_EVO_COST heat units per step (+2 busy / +1 quiet beats),
     * GL_EVO_INIT bars of grace before the FIRST breath (golden-phrase
     * protection), step lands inside the unlocked set (earned tier included
     * once GOLD WAKE's derived bit opens it). */
    if (gl_evo_heat < GL_EVO_HEAT_MAX) {
        gl_evo_heat = (uint16_t)(gl_evo_heat + (busy ? 2u : 1u));
        if (gl_evo_heat > GL_EVO_HEAT_MAX) gl_evo_heat = GL_EVO_HEAT_MAX;
    }
    if (gl_evo_bars < GL_EVO_INIT || gl_evo_heat < GL_EVO_COST) return;
    uint8_t sel = gl_pat_sel;
    if (sel > 2u) sel = 1u;                         /* defensive: always real */
    uint8_t tk = gl_take[sel];
    if (tk >= GL_TAKES) tk = 0u;                    /* defensive: always authored */
    uint8_t n = gl_bank_unlocked();                 /* 2 or 3, derived live   */
    gl_take[sel] = (uint8_t)((tk + 1u) % n);        /* the tide turns the tune*/
    gl_evo_heat = 0;                                /* fresh charge for the next */
#ifdef GLISER_DBG
    fprintf(stderr, "DBG BANK evo sel=%u take=%u of %u\n",
            (unsigned)sel, (unsigned)gl_take[sel], (unsigned)n);
#endif
    gl_mark_hud();                                  /* the tag shows the state */
}

static void gl_evo_bar(void)
{   /* the grace meter: ONE call per consumed downbeat while the transport
     * runs (the caller gates). Saturating counter; only ever compared against
     * GL_EVO_INIT, so the cap is purely hygiene. */
    if (gl_evo_bars < 1000u) gl_evo_bars++;
}

/* ======================= THE REGATTA LAW (G1 race modes) ====================
 * Everything below is MAIN-LOOP DOMAIN: derived from consumed buckets on the
 * kit_clock cadence, integer arithmetic, O(1) per beat, zero wall clock in any
 * advance path (R2 by construction). The audio path (ISR) is untouched by this
 * wave -- no new resident code, no ISR-path pixels.
 *
 * DENSITY IS THE DIFFICULTY FEED (the DT dossier Q8 lesson, studied-not-copied
 * and cited in CREDITS.md): a beat's TOTAL event count -- pattern events plus
 * PLAYER events actually sounded -- decides the water. Clean REGATTA groove
 * (9 events/beat at the default setup) stays flat: busy (+1 cell) but under
 * GL_RUSH_ON, so no whitewater. Pile extra notes into one beat and the total
 * reaches GL_RUSH_ON: the water picks up a cell of speed AND stirs whitewater
 * (a chop event costing GL_CHOP_PEN points at the finish). Difficulty literally
 * fed by musical density; the player feels it as "too many notes stir the chop".
 */

static uint8_t gl_pat_on(uint8_t s16)
{   /* pattern-note EVENTS fired at this sixteenth under the current mute --
     * the main-loop mirror of the ISR's lane gating (gl_tick fires kick/hat/
     * bass/lead with the same mute skips). Event-time cost: four table reads
     * + compares per consumed bucket DURING A RACE ONLY. Drift-guarded three
     * ways: the app suite recomputes it from the parsed pattern tables, the
     * probe's conservation witness checks pat + player == bucket.on every
     * raced beat, and a mid-race change of pattern or mute VOIDS the run (the
     * frozen gl_pat_beats table cannot drift from the law consuming it). */
    uint8_t sel = gl_pat_sel;
    if (sel > 2u) sel = 1u;                         /* defensive: always real */
    /* S2 bank select -- THE SAME expression as the ISR site in gl_tick
     * (drift-guarded three ways: suite pins both sites, the conservation
     * witness checks pat + player == bucket.on every raced beat, and a
     * mid-race change of pattern/mute/take/bench VOIDS or REFUSES the run,
     * so the frozen gl_pat_beats table cannot drift from the law consuming
     * it). Bench edits are refused while a race machine is live, so a raced
     * beat ALWAYS resolves through the bank side of this expression. */
    uint8_t tk = gl_take[sel];
    if (tk >= GL_TAKES) tk = 0u;
    const uint8_t (*p)[16] = gl_bench_live
                           ? (const uint8_t (*)[16])gl_work_buf[gl_work_idx]
                           : GL_BANK[sel][tk];
    uint8_t n = 0;
    if (p[GL_L_KICK][s16] && gl_mute != 1u) n++;
    if (p[GL_L_HAT][s16]  && gl_mute != 2u) n++;
    if (p[GL_L_BASS][s16] && gl_mute != 3u) n++;
    if (p[GL_L_LEAD][s16] && gl_mute != 4u) n++;
    return n;
}

static uint16_t gl_race_step(uint16_t d, uint8_t *chop)
{   /* the shared advance law (runner AND every ghost mirror -- same inputs,
     * same trajectory, by construction): one cell per beat; +1 when the beat's
     * density earns busy (the existing GL_BUSY_ON ladder threshold); +1 more
     * when TOTAL density reaches GL_RUSH_ON -- and that same stir costs
     * GL_CHOP_PEN points at the finish. O(1): two compares, no tables. */
    uint16_t s = 1u;
    *chop = 0u;
    if (d >= GL_BUSY_ON) s = 2u;
    if (d >= GL_RUSH_ON) { s = 3u; *chop = 1u; }
    return s;
}

static void gl_race_void(void)
{   /* a run ended unfinished (stop / pattern left / REC retap): NEVER stored.
     * The armed intent dies WITH the run -- "one tap = one attempt" means a
     * fresh REC tap starts a fresh attempt (an auto-rearm would make one tap
     * fire repeatedly across stops). Committed ghosts survive (they are
     * records, not crossing state); the playback mirrors park. */
    gl_race_st = GL_RS_IDLE;
    gl_race_arm = 0;
    gl_race_cd = 0; gl_race_go = 0; gl_race_beats = 0;
    gl_rec_ply = 0; gl_rec_valid = 0;
    for (uint32_t i = 0; i < GL_GHOST_SLOTS; i++) gl_gx_live[i] = 0;
    gl_mark_field(); gl_mark_hud();
}

static void gl_race_start(void)
{   /* bar edge reached with the countdown done: the run begins. Boat back to
     * the dock; recording on; the pattern-event-per-beat table FROZEN under
     * the current (pat, mute). Ghost slots whose signature matches AND whose
     * stream is COMPLETE go live as echo boats. */
    uint32_t b, s;
    gl_race_st = GL_RS_RACE;
    gl_race_beats = 0; gl_race_dist = 0; gl_race_chops = 0;
    gl_race_cd = 0; gl_race_go = 0;
    gl_rec_ply = 0; gl_rec_step = 0; gl_rec_valid = 1;
    gl_onsum = 0;                                  /* the beat accumulator starts
                                                     * clean AT the race start (a
                                                     * countdown sixteenth folding
                                                     * in would contaminate the
                                                     * first booked beat) */
    gl_cell = 0; gl_cell_x16 = 0;
    gl_wake_i = 0;
    for (s = 0; s < GL_WAKE_N; s++) gl_wake[s] = 0xFF;
    for (b = 0; b < 4u; b++) {                 /* frozen: 4 beats x 4 sixteenths */
        uint32_t sum = 0;
        for (s = 0; s < 4u; s++) sum += gl_pat_on((uint8_t)(b * 4u + s));
        gl_pat_beats[b] = (uint8_t)sum;
    }
    for (s = 0; s < GL_GHOST_SLOTS; s++) {
        gl_gx_live[s] = (uint8_t)((gl_gh_have & (1u << s)) &&
                                  gl_gh_steps[s] == GL_RACE_BEATS &&
                                  gl_gh_pat[s] == gl_pat_sel &&
                                  gl_gh_mute[s] == gl_mute);
        gl_gx_cell[s] = 0; gl_gx_x16[s] = 0;
    }
#ifdef GLISER_DBG
    fprintf(stderr, "DBG RACE start ms=%lu pat=%u mute=%u pb=%u,%u,%u,%u live=%u%u\n",
            (unsigned long)fm1_ms, (unsigned)gl_pat_sel, (unsigned)gl_mute,
            (unsigned)gl_pat_beats[0], (unsigned)gl_pat_beats[1],
            (unsigned)gl_pat_beats[2], (unsigned)gl_pat_beats[3],
            (unsigned)gl_gx_live[0], (unsigned)gl_gx_live[1]);
#endif
    gl_mark_field(); gl_mark_hud();
}

static void gl_race_finish(void)
{   /* the GL_RACE_BEATS-th beat boundary: the bar-aligned FINISH (four bars
     * from a bar-edge start). Score = distance advanced minus the chop
     * penalty, floored at zero. Ghost candidacy: the MOST-RECENT slot (1)
     * always takes a complete run; the BEST slot (0) takes it only on a STRICT
     * improvement (ties keep the earlier run -- deterministic). Any landing
     * arms the EXISTING silence-gated save chain (gl_mark_sess + gl_sess_req):
     * one writer, one gate chain, ZERO new erase paths -- a save that does not
     * land confirms nothing; the RAM record stands either way.
     * G2 additions (consumption-only, AFTER the record logic above): the
     * session's race counter ticks, and the personal-best delta is measured
     * against the STANDING best captured BEFORE this finish's commits move
     * it (no prior best => gl_stat_first, and the delta reads as the score
     * itself rather than a fictional comparison over nothing). */
    uint16_t score, pen;
    uint8_t recorded = gl_rec_valid;
    uint8_t had_best = (uint8_t)(gl_gh_steps[0] != 0u);      /* BEFORE commits */
    uint16_t prev_best = gl_gh_score[0];                     /* standing best  */
#ifdef GLISER_DBG
    uint8_t gear_before = gl_gear_bits();                    /* derived gear   */
#endif
    gl_race_st = GL_RS_DONE;
    gl_race_arm = 0;                           /* one tap = one attempt */
    gl_banner_best = 0u;                       /* fresh banner each finish   */
    pen = (uint16_t)(GL_CHOP_PEN * gl_race_chops);
    score = (gl_race_dist > pen) ? (uint16_t)(gl_race_dist - pen) : 0u;
    gl_banner_score = score;
    gl_banner_until = gl_ms() + GL_BANNER_MS;  /* presentation deadline only */
    if (recorded && gl_rec_step == GL_RACE_BEATS) {
        gl_ghost_commit(1u, gl_pat_sel, gl_mute, score, gl_rec_buf,
                        (uint8_t)GL_RACE_BEATS);
        if (!gl_gh_steps[0] || score > gl_gh_score[0]) {
            gl_ghost_commit(0u, gl_pat_sel, gl_mute, score, gl_rec_buf,
                            (uint8_t)GL_RACE_BEATS);
            gl_banner_best = 1u;
        }
        gl_mark_sess();                        /* the record changed: dirty  */
        gl_sess_req = 1;                       /* the gated chain carries it */
        gl_sess_fails = 0;
        /* G2: a COMPLETE finish counts toward the session log. An unfinished
         * or unaired record never reaches here as stored, so the counter and
         * the delta ride the same completeness rule as the ghosts themselves. */
        if (gl_stat_races < 255u) gl_stat_races++;
        gl_stat_first = had_best ? 0u : 1u;
        gl_stat_delta = (int16_t)((int32_t)score
                                  - (had_best ? (int32_t)prev_best : 0));
#ifdef GLISER_DBG
        fprintf(stderr, "DBG PROG fin score=%u prev=%u had=%u first=%u delta=%d races=%u gear=%u>%u\n",
                (unsigned)score, (unsigned)prev_best, (unsigned)had_best,
                (unsigned)gl_stat_first, (int)gl_stat_delta,
                (unsigned)gl_stat_races, (unsigned)gear_before,
                (unsigned)gl_gear_bits());
#endif
    }
    gl_rec_valid = 0;
#ifdef GLISER_DBG
    fprintf(stderr, "DBG RACE finish ms=%lu dist=%u chops=%u score=%u best=%u rec=%u\n",
            (unsigned long)fm1_ms, (unsigned)gl_race_dist, (unsigned)gl_race_chops,
            (unsigned)score, (unsigned)gl_banner_best, (unsigned)recorded);
#endif
    gl_mark_field(); gl_mark_hud();
}

static void gl_race_beat(uint16_t beat_on)
{   /* ONE beat boundary of a live race (replaces the ordinary advance while
     * racing). The player accrual (gl_rec_ply) has been fed by EVERY applied
     * bucket of this beat (see the per-bucket fold in gl_apply); here the beat
     * is BOOKED: stream byte out, accrual reset, the shared law runs on TOTAL
     * density d = frozen pattern beats + accrued player events, ghost echoes
     * replay their recorded streams through the SAME law, then the FINISH is
     * checked. CONSERVATION WITNESS (probe, per beat): beat_on (the raw sum of
     * bucket .on values across the beat) MUST equal d -- both counts come from
     * the same applied buckets (pattern mirror + player remainder), so the
     * identity holds beat-for-beat, clamp-drops included (a dropped sixteenth
     * under-counts BOTH sides equally). */
    uint16_t d;
    uint8_t chop = 0u;
    uint16_t step;
    uint32_t gs;
    d = (uint16_t)((uint32_t)gl_pat_beats[gl_race_beats & 3u] + gl_rec_ply);
#ifdef GLISER_DBG
    fprintf(stderr, "DBG RBEAT rb=%u patb=%u accr=%u osum=%u d=%u\n",
            (unsigned)gl_race_beats, (unsigned)gl_pat_beats[gl_race_beats & 3u],
            (unsigned)gl_rec_ply, (unsigned)beat_on, (unsigned)d);
#endif
    if (gl_rec_valid && gl_rec_step < GL_RACE_BEATS)
        gl_rec_buf[gl_rec_step] = gl_rec_ply;
    gl_rec_step++;
    gl_rec_ply = 0;                             /* the beat is booked: the
                                                 * accrual restarts clean (a
                                                 * leak across beats would feed
                                                 * the law ever-growing density) */
    step = gl_race_step(d, &chop);
    /* G2 consumption point: the raced beat feeds the session telemetry with
     * the SAME quantities the law just computed (density d, the step taken).
     * Read-only w.r.t. everything above -- the recorder stream was already
     * booked, the ghost echoes are unaffected, the ring is untouched. */
    gl_stats_beat(d, step);
    gl_race_dist = (uint16_t)(gl_race_dist + step);
    if (chop) {
        gl_race_chops++;
        gl_chop_cell = (uint8_t)gl_cell;
        gl_chop_until = gl_ms() + 500u;        /* presentation deadline only */
    }
    for (gs = 0; gs < GL_GHOST_SLOTS; gs++) {
        uint8_t gchop = 0;
        uint16_t gstep, gc;
        if (!gl_gx_live[gs]) continue;
        d = (uint16_t)((uint32_t)gl_pat_beats[gl_race_beats & 3u]
                       + gl_gh_stream[gs][gl_race_beats]);
        gstep = gl_race_step(d, &gchop);       /* the echo's own turbulence is
                                                * its history's; the score was
                                                * settled when it was recorded */
        gc = (uint16_t)(gl_gx_cell[gs] + gstep);
        if (gc >= GL_CELLS) gc = (uint16_t)(gc - GL_CELLS);
        gl_gx_cell[gs] = gc;
#ifdef GLISER_DBG
        fprintf(stderr, "DBG GRACE slot=%u rb=%u d=%u cell=%u\n",
                (unsigned)gs, (unsigned)gl_race_beats, (unsigned)d,
                (unsigned)gl_gx_cell[gs]);
#endif
    }
    gl_race_beats++;
    if (gl_race_beats >= GL_RACE_BEATS) gl_race_finish();
    gl_mark_field();
    gl_mark_hud();
}

static void gl_race_poll(void)
{   /* race supervision on the main-loop cadence (between panel and consume):
     * entry, aborts, post-finish housekeeping. The fm1_ms read in the DONE
     * branch is PRESENTATION housekeeping (banner expiry) -- never state
     * advancement; the race itself lives and dies on consumed buckets. */
    if (gl_race_st == GL_RS_IDLE && gl_race_arm && clk_run && gl_pat_sel == 2u) {
        gl_race_st = GL_RS_COUNT;
        gl_race_cd = 3u;                       /* at least three beats ... */
        gl_race_go = 0;
        gl_rec_step = 0;
        gl_mark_hud();
    }
    if (gl_race_st == GL_RS_IDLE) return;
    if (!clk_run) { gl_race_void(); return; }              /* a stop voids */
    if (gl_pat_sel != 2u) { gl_race_void(); return; }      /* pattern left  */
    if (gl_race_st == GL_RS_DONE && gl_banner_until && fm1_ms >= gl_banner_until) {
        gl_banner_until = 0;
        gl_race_st = GL_RS_IDLE;                            /* banner done  */
        for (uint32_t i = 0; i < GL_GHOST_SLOTS; i++) gl_gx_live[i] = 0;
        gl_mark_hud();
    }
}

/* ---- the sea band renderer (canvas 240x64, blitted at y=96) -----------------
 * Bounded by construction: wave dashes step a const-offset table by the
 * presentation phase, the boat is GL_SPR_W*GL_SPR_H = 128 packed pixels, the
 * wake trail is at most GL_WAKE_N rects, the spray is a const table indexed by
 * the sixteenth. No loop trip count depends on game history beyond the rings. */
static const uint8_t GL_WAVE_OFF[16] = { 0, 13, 29, 41, 58, 66, 81, 97,
                                         110, 128, 141, 155, 170, 183, 199, 213 };
static const uint8_t GL_SPRAY_DX[8] = { 2, 5, 3, 7, 4, 6, 2, 5 };
static const uint8_t GL_SPRAY_DY[8] = { 1, 2, 0, 3, 1, 2, 3, 0 };
/* whitewater burst offsets (G1): mirrored pairs around the struck cell */
static const uint8_t GL_CHOP_DX[6] = { 0, 2, 4, 5, 3, 1 };
static const uint8_t GL_CHOP_DY[6] = { 0, 2, 1, 3, 4, 2 };

static void gl_draw_sea(uint32_t phase_ms)
{
    uint32_t sea_phase = (phase_ms / 24u) & 15u;    /* shimmer step: presentation only */
    uint32_t i, y, x;
    cv_begin(240, 64, GLC_SEA_DEEP);
    /* water bands: horizon lightens, depths darken (palette-indirect tokens) */
    cv_rect(0, 0, 240, 10, GLC_SEA_HI);
    cv_rect(0, 10, 240, 18, GLC_SEA_MID);
    cv_rect(0, 28, 240, 36, GLC_SEA_DEEP);
    cv_line(0, 0, 239, 0, GLC_FOAM);                  /* horizon sparkle */
    /* shimmer dashes: sea state scales how many rows participate (3..7) */
    uint32_t rows = 3u + gl_sea_state;
    for (i = 0; i < rows; i++) {
        uint32_t dy = 12u + i * 7u;
        uint32_t off = GL_WAVE_OFF[(i + sea_phase) & 15u];
        cv_rect((off + i * 5u) % 220u, dy, 14u + i, 1u, GLC_SEA_HI);
        cv_rect((off + 120u + i * 5u) % 220u, dy + 2u, 9u, 1u, GLC_FOAM);
    }
    /* pylons every five cells; the lap-crossing pylon flashes on the downbeat */
    for (i = 4; i < GL_CELLS; i += 5) {
        uint32_t px = i * 16u + 6u;
        uint16_t pc = (gl_flash_cell == (uint8_t)i && gl_ms() < gl_flash_until)
                      ? GLC_LAMP_ON : GLC_PYLON;
        cv_rect(px, 40u, 3u, 14u, GLC_WOOD_DK);
        cv_rect(px - 1u, 38u, 5u, 3u, pc);
    }
    /* wake foam trail: recent cells, fading with age. G2: the GOLD WAKE
     * milestone (derived gear bit0) tints the freshest cells -- palette-
     * indirect ink swap, same bounded rect count as always. */
    uint8_t gear = gl_gear_bits();                  /* O(1), derived, main loop */
    if (gl_fx_on) {
        for (i = 0; i < GL_WAKE_N; i++) {
            uint8_t c = gl_wake[(gl_wake_i + 1u + i) % GL_WAKE_N];
            if (c == 0xFFu) continue;
            uint32_t wx = (uint32_t)c * 16u + 2u;
            uint16_t fresh_ink = (i < 2u)
                             ? ((gear & 1u) ? GLC_WAKE_GOLD : GLC_FOAM)
                             : GLC_SEA_HI;
            cv_rect(wx, 52u + (i & 1u), 10u - i, 2u, fresh_ink);
        }
    }
    /* ghost echo boats (G1): persisted best runs replayed through the same
     * law as derived sprite positions -- bounded by construction (<=
     * GL_GHOST_SLOTS sprites, authored-table pixels only, staggered rows so
     * the field never occludes the runner). Inks are palette-indirect
     * (GLC_GHOST_*): a skin wave swaps values here, never code. */
    for (uint32_t gs = 0; gs < GL_GHOST_SLOTS; gs++) {
        uint32_t gx, gy, y, x, row;
        if (!gl_gx_live[gs]) continue;
        gx = gl_gx_x16[gs] >> 4;                  /* 1/16 px -> px */
        if (gx > 239u - GL_SPR_W) gx = 239u - GL_SPR_W;
        gy = 30u + gs * 7u;
        for (y = 0; y < GL_SPR_H; y++) {
            row = GL_SPR_GHOST_ROWS[y];
            for (x = 0; x < GL_SPR_W; x++) {
                uint32_t ink = (row >> (2u * x)) & 3u;
                if (!ink) continue;
                uint16_t c = (ink == 1u) ? GLC_GHOST_HULL
                            : (ink == 2u) ? GLC_GHOST_DECK : GLC_GHOST_SAIL;
                cv_pset((int32_t)gx + (int32_t)x, (int32_t)gy + (int32_t)y, c);
            }
        }
    }
    /* the boat: packed sprite rows, palette-indirect inks, eased x position.
     * G2: the NIGHT LIVERY milestone (derived gear bit1) swaps the authored
     * sprite TABLE (GL_SPR_ROWS_NIGHT, gen_sprite marker discipline) and the
     * ink triple -- same 16x8 bounded pixel loop, same op count, different
     * art: the earned boat reads as a different boat at a glance. bx/by stay
     * at function scope: the spray burst below rides the same coordinates. */
    const uint32_t *spr_rows = (gear & 2u) ? GL_SPR_ROWS_NIGHT : GL_SPR_ROWS;
    uint32_t bx = gl_cell_x16 >> 4;                 /* 1/16 px -> px */
    if (bx > 239u - GL_SPR_W) bx = 239u - GL_SPR_W;
    uint32_t by = 44u;
    for (y = 0; y < GL_SPR_H; y++) {
        uint32_t row = spr_rows[y];
        for (x = 0; x < GL_SPR_W; x++) {
            uint32_t ink = (row >> (2u * x)) & 3u;
            if (!ink) continue;
            uint16_t c;
            if (gear & 2u) {
                c = (ink == 1u) ? GLC_NIGHT_HULL
                  : (ink == 2u) ? GLC_NIGHT_DECK : GLC_NIGHT_SAIL;
            } else {
                c = (ink == 1u) ? GLC_HULL
                  : (ink == 2u) ? GLC_DECK : GLC_SAIL;
            }
            cv_pset((int32_t)bx + (int32_t)x, (int32_t)by + (int32_t)y, c);
        }
    }
    /* spray burst on busy beats: const offsets keyed by the sixteenth, no RNG */
    if (gl_fx_on && gl_busy && (gl_s16_view & 3u) == 0u) {
        for (i = 0; i < 6u; i++) {
            cv_pset((int32_t)bx + (int32_t)(GL_SPRAY_DX[i & 7u] * 2u),
                    (int32_t)by + 6u - (int32_t)GL_SPRAY_DY[i & 7u], GLC_SPRAY);
        }
    }
    /* whitewater burst on a chop beat (G1): const offsets around the struck
     * cell, deadline-driven presentation only -- the pylon-flash precedent
     * class. Bounded: six mirrored pairs, no history-dependent trip counts. */
    if (gl_chop_until && gl_ms() < gl_chop_until) {
        uint32_t cx = (uint32_t)gl_chop_cell * 16u + 8u;
        if (cx > 233u) cx = 233u;
        for (i = 0; i < 6u; i++) {
            cv_pset((int32_t)cx + (int32_t)GL_CHOP_DX[i] - 3,
                    (int32_t)46u - (int32_t)GL_CHOP_DY[i], GLC_FOAM);
            cv_pset((int32_t)cx - (int32_t)GL_CHOP_DX[i] + 3,
                    (int32_t)48u - (int32_t)GL_CHOP_DY[i], GLC_SPRAY);
        }
    }
    /* countdown plate (G1): the bar-aligned start announcement -- digits ride
     * the CONSUMED beats (tick domain), canvas text shares the sea strip's
     * one DMA pass (no flicker, no second paint) */
    if (gl_race_st == GL_RS_COUNT) {
        static const char *const CDIG[4] = { "", "1", "2", "3" };
        const char *cs = gl_race_go ? "GO!"
                       : ((gl_race_cd > 3u) ? "" : CDIG[gl_race_cd]);
        if (*cs) {
            int32_t tw = (int32_t)text_w(&FONT_L, cs);
            int32_t tx = ((int32_t)240u - tw) / 2;
            if (tx < 0) tx = 0;
            cv_text(tx, 16, &FONT_L, cs, GLC_TEXT);
        }
    }
    /* finish banner (G1): best-run headline on the canvas, deadline-driven */
    if (gl_race_st == GL_RS_DONE && gl_banner_until && gl_ms() < gl_banner_until) {
        char bbuf[24];
        char *q = bbuf;
        int32_t tw, tx;
        q = gl_put(q, gl_banner_best ? "NEW BEST " : "RACE ");
        q = gl_put_u(q, gl_banner_score);
        tw = (int32_t)text_w(&FONT_L, bbuf);
        tx = ((int32_t)240u - tw) / 2;
        if (tx < 0) tx = 0;
        cv_text(tx, 16, &FONT_L, bbuf, gl_banner_best ? GLC_LAMP_ON : GLC_TEXT);
    }
    /* PRESS PLAY plate on the canvas until the transport has played once
     * (the studied precedent, original wording; canvas text so the plate and
     * the field share one DMA strip -- no flicker, no second paint pass) */
    if (!gl_started) {
        int32_t tw = (int32_t)text_w(&FONT_L, "PRESS PLAY");
        int32_t tx = ((int32_t)240u - tw) / 2;
        if (tx < 0) tx = 0;
        cv_text(tx, 24, &FONT_L, "PRESS PLAY", GLC_TEXT);
    }
    cv_blit(0, 96);
}

/* ---- sky + pier statics (repainted only on palette change / boot) ---------- */
static void gl_paint_sky(void)
{
    lcd_fill(0, 0, 240, 96, GLC_SKY_HI);
    lcd_fill(0, 56, 240, 40, GLC_SKY_LO);
    /* sun + two cloud stacks: original geometry, rects only */
    uint32_t y, hw;
    for (y = 8u; y < 30u; y++) {
        hw = (y < 19u) ? (y - 8u) : (30u - y - 1u);
        if (hw) lcd_fill(196u - hw, y, hw * 2u, 1u, GLC_SUN);
    }
    lcd_fill(24u, 18u, 46u, 4u, GLC_CLOUD);
    lcd_fill(34u, 14u, 30u, 4u, GLC_CLOUD);
    lcd_fill(96u, 34u, 54u, 4u, GLC_CLOUD);
    lcd_fill(108u, 30u, 32u, 4u, GLC_CLOUD);
    /* pier: planks + mooring posts at the foot of the sea band */
    lcd_fill(0, 160, 240, 32, GLC_WOOD);
    for (uint32_t x = 0; x < 240u; x += 16u) lcd_fill(x, 160, 1u, 32u, GLC_WOOD_DK);
    lcd_fill(0, 160, 240, 2u, GLC_WOOD_DK);
    lcd_fill(10u, 150, 6u, 12u, GLC_WOOD_DK);
    lcd_fill(222u, 150, 6u, 12u, GLC_WOOD_DK);
}

/* ---- HUD (48 rows at y=192): meter, beat lamps, status, lane mutes --------- */
static void gl_draw_hud(void)
{
    lcd_fill(0, 192, 240, 48, GLC_BG);
    char buf[48], *q;                              /* race-aware rows fit (G1) */
    /* activity meter: the smoothed bucket weight, 0..255 -> a 120 px bar */
    uint32_t mw = (gl_weight_avg * 120u) / 255u;
    lcd_fill(8, 198, 120, 8, GLC_LAMP_OFF);
    lcd_fill(8, 198, mw, 8, (mw > 96u) ? GLC_METER_HOT : GLC_FOAM);
    draw_text_box(134, 196, 100, &FONT_S, "ACTIVITY", GLC_DIM, 0);
    /* beat lamps: four dots, the consumed beat lights */
    uint32_t beat = gl_beats & 3u;
    for (uint32_t b = 0; b < 4u; b++)
        lcd_fill(8u + b * 12u, 212u, 8u, 8u, (b == beat) ? GLC_LAMP_ON : GLC_LAMP_OFF);
    /* tempo + pattern line -- S2: the shelf tag rides here. "#2"/"#3" marks
     * an authored take above the factory reading (studio convention: take 1
     * is the factory shelf, untagged); "*" marks the tool bench holding a
     * hand edit. Box widened 168 -> 192 px: the worst case "180.0 BPM OPEN
     * WATER #3 *" measures 189 px against FONT_S_ADV (the suite recomputes
     * this, never paste-measures); the wider band is the house idiom --
     * every governed row carries its box. The DEFAULT state (take 0, bench
     * down) renders the SAME string as before: the tag simply does not
     * appear, and no witness script ever produces a tagged state. */
    uint32_t bpm10 = clock_bpm10();
    q = gl_put_u(buf, bpm10 / 10u);
    *q++ = '.'; *q++ = (char)('0' + bpm10 % 10u);
    q = gl_put(q, " BPM ");
    q = gl_put(q, GL_PAT_NAMES[gl_pat_sel]);
    uint8_t tk = gl_take[gl_pat_sel];
    if (tk >= GL_TAKES) tk = 0u;                      /* defensive: always authored */
    if (tk) { *q++ = ' '; *q++ = '#'; *q++ = (char)('0' + tk + 1u); }
    if (gl_bench_live) { *q++ = ' '; *q++ = '*'; }
    draw_text_box(8, 222, 192, &FONT_S, buf, GLC_TEXT, 0);
    /* transport + position line (race-aware: the regatta wears the same row;
     * box widened to carry a BEST prefix) */
    if (gl_race_st == GL_RS_COUNT) {
        draw_text_box(8, 231, 224, &FONT_S, "COUNTDOWN - start on the bar", GLC_LAMP_ON, 0);
    } else if (gl_race_st == GL_RS_RACE) {
        q = gl_put(buf, "RACE ");
        q = gl_put_u(q, gl_race_beats);
        q = gl_put(q, "/");
        q = gl_put_u(q, (uint32_t)GL_RACE_BEATS);
        q = gl_put(q, " CHOP ");
        q = gl_put_u(q, gl_race_chops);
        draw_text_box(8, 231, 224, &FONT_S, buf, GLC_TEXT, 0);
    } else if (gl_race_st == GL_RS_DONE) {
        q = gl_put(buf, "RACE DONE ");
        q = gl_put_u(q, gl_banner_score);
        if (gl_banner_best) q = gl_put(q, " NEW BEST");
        draw_text_box(8, 231, 224, &FONT_S, buf, GLC_LAMP_ON, 0);
    } else if (gl_pat_sel == 2u) {
        /* REGATTA selected, machine idle: the affordance line (all-surface
         * law -- REC's job made visible before it is pressed) */
        q = gl_put(buf, gl_race_arm ? "RACE ARMED - press PLAY"
                                    : "REGATTA - tap REC to race");
        draw_text_box(8, 231, 224, &FONT_S, buf,
                      gl_race_arm ? GLC_LAMP_ON : GLC_DIM, 0);
    } else {
        if (gl_gh_steps[0]) {
            q = gl_put(buf, "BEST ");
            q = gl_put_u(q, gl_gh_score[0]);
            q = gl_put(q, "  ");
        }
        q = gl_put(q, clk_run ? "RUN " : "HALT");
        q = gl_put(q, "cell ");
        q = gl_put_u(q, gl_cell);
        *q++ = '/';
        q = gl_put_u(q, GL_CELLS);
        q = gl_put(q, " lap ");
        q = gl_put_u(q, gl_laps);
        draw_text_box(8, 231, 224, &FONT_S, buf, GLC_DIM, 0);
    }
    /* lane mute indicators: K H B L, lit = that lane muted */
    static const char LANE_CH[4] = { 'K', 'H', 'B', 'L' };
    for (uint32_t k = 0; k < 4u; k++) {
        uint16_t lc = (gl_mute == k + 1u) ? GLC_LAMP_ON : GLC_LAMP_OFF;
        lcd_fill(200u + k * 10u, 198u, 8u, 8u, lc);
        char ch[2] = { LANE_CH[k], 0 };
        draw_text_box(200u + k * 10u, 208u, 8, &FONT_S, ch, GLC_DIM, 0);
    }
    /* LAW #8 (owner, 2026-12-25): no busy sign on a live performance
     * instrument. The RENDERED reading is performance language -- the boat
     * sprints an extra cell when the beat earns it. INTERNAL density
     * terminology (GL_BUSY_ON, gl_busy, "the music is busy") deliberately
     * stays: the law targets performer-visible system-wait readings, not
     * engineering vocabulary (TECHNICAL.md section 16.1). Meter ink colour
     * is untouched -- that semantic sits on the owner-adjudication list. */
    if (gl_busy) draw_text_box(140, 212, 94, &FONT_S, "SPRINT +1", GLC_METER_HOT, 0);
    /* S1 modulation lamp (discoverability: the LFO's state visible before and
     * after the press -- all-surface law). Right of the tempo line, beside the
     * mute lamps column; two bounded fills + one short text box, governor-safe
     * (witness 7/9 re-measure the draw pass with it in place). */
    lcd_fill(228u, 222u, 8u, 8u, gl_mod_on ? GLC_LAMP_ON : GLC_LAMP_OFF);
    draw_text_box(200u, 222, 26, &FONT_S, "LFO",
                  gl_mod_on ? GLC_TEXT : GLC_DIM, 0);
}

static void gl_draw_about(void)
{
    lcd_fill(0, 192, 240, 48, GLC_BG);
    draw_text_box(8, 196, 224, &FONT_S, "GLISER SOUND SYSTEM", GLC_TEXT, 0);
    draw_text_box(8, 208, 224, &FONT_S, "a coupled overlay proof on SubCore", GLC_DIM, 0);
    draw_text_box(8, 220, 224, &FONT_S, "the tune drives the boat", GLC_FOAM, 0);
    draw_text_box(8, 231, 224, &FONT_S, "v0.1 POC -- drafts only", GLC_DIM, 0);
}

/* ---- the CROSSING LOG page (G2 progression wave; SEL page 1 of 3) ---------
 * Pure telemetry in the musician's register (law #8: zero system-wait wording
 * anywhere on this page -- every readout is a number about the water, the
 * music or the record). Four bounded rows, same geometry discipline as the
 * other pages (worst-case string widths checked against the FONT_S budget the
 * existing 25-char rows already prove -- see TECHNICAL.md section 17):
 *   DIST <cells>  BEATS <n>   -- this crossing so far (resets at the dock,
 *                                like laps and beats: the log tells the truth
 *                                about THIS crossing)
 *   CHAIN x<n>  TOP x<m>  [..]-- the density-weighted streak running now and
 *                                the session's longest (a whitewater beat is
 *                                worth two links) + the two earned-gear lamps
 *                                at the right margin (gold = GOLD WAKE, amber
 *                                = NIGHT LIVERY; both lit ONLY while the
 *                                standing persisted best earns them)
 *   RUNS <n>  PB <d>          -- finished races and the personal-best delta
 *                                of the last one ("FIRST" when no record
 *                                stood before it; "--" before the first race)
 *   BEST <score>  <PATTERN>   -- the RECORDS BOARD headline: the standing
 *                                persisted best with its pattern context (a
 *                                READ-VIEW over the ghost slot -- schema v2
 *                                stays frozen at 54 B; nothing new is stored),
 *                                or "NO RUNS YET" before the first finish
 * Governor-safe: four fixed text boxes + two fixed 8x8 fills, no history-
 * dependent trip counts (witness 11 re-measures the draw pass with this page
 * live). */
static void gl_draw_log(void)
{
    lcd_fill(0, 192, 240, 48, GLC_BG);
    char buf[40], *q;
    uint8_t gear = gl_gear_bits();
    /* row 1: session crossing telemetry */
    q = gl_put(buf, "DIST "); q = gl_put_u(q, gl_stat_dist);
    q = gl_put(q, "  BEATS "); q = gl_put_u(q, gl_beats);
    draw_text_box(8, 196, 224, &FONT_S, buf, GLC_TEXT, 0);
    /* row 2: density-weighted chains + the earned-gear lamps */
    q = gl_put(buf, "CHAIN x"); q = gl_put_u(q, gl_combo);
    q = gl_put(q, "  TOP x"); q = gl_put_u(q, gl_combo_best);
    draw_text_box(8, 208, 180, &FONT_S, buf, GLC_TEXT, 0);
    lcd_fill(196, 208, 8, 8, (gear & 1u) ? GLC_WAKE_GOLD  : GLC_LAMP_OFF);
    lcd_fill(210, 208, 8, 8, (gear & 2u) ? GLC_NIGHT_DECK : GLC_LAMP_OFF);
    /* row 3: race log + personal-best delta (signed; honest placeholders) */
    q = gl_put(buf, "RUNS "); q = gl_put_u(q, gl_stat_races);
    q = gl_put(q, "  PB ");
    if (!gl_stat_races)     q = gl_put(q, "--");
    else if (gl_stat_first) q = gl_put(q, "FIRST");
    else                    q = gl_put_i(q, gl_stat_delta);
    draw_text_box(8, 220, 224, &FONT_S, buf, GLC_FOAM, 0);
    /* row 4: records-board headline (full width: the pattern names are the
     * long pole -- "BEST 999  OPEN WATER" stays inside the proven 25-char
     * budget of the existing status rows). Defensive pattern clamp: the
     * loader allow-list guarantees 0..GL_PAT_HI, but a read out of
     * GL_PAT_NAMES must stay impossible BY CONSTRUCTION too (gl_pat_on
     * culture). Empty state renders dim: an empty board should not shout. */
    if (gl_gh_steps[0]) {
        uint8_t bp = gl_gh_pat[0];
        if (bp > GL_PAT_HI) bp = 0;
        q = gl_put(buf, "BEST "); q = gl_put_u(q, gl_gh_score[0]);
        q = gl_put(q, "  "); q = gl_put(q, GL_PAT_NAMES[bp]);
        draw_text_box(8, 231, 224, &FONT_S, buf, GLC_LAMP_ON, 0);
    } else {
        draw_text_box(8, 231, 224, &FONT_S, "NO RUNS YET", GLC_DIM, 0);
    }
}

/* ---- the governed draw pass (R1 frame governor) ----------------------------
 * Dirty flags + a millisecond floor between field redraws + bounded ops. Under
 * GLISER_UI_PROBE (host-measurement builds only, scripts/probe_gliser.py) the
 * whole pass is timed and reported per frame; device builds and normal host
 * renders compile the timing out entirely. (stdio.h for the DBG traces was
 * hoisted above GL-PERSIST at the top of the file.) */
#if defined(GLISER_UI_PROBE)
#include <time.h>
long gl_probe_now_ns(void);
void gl_probe_frame_done(uint32_t us);
#endif

static void gl_draw_body(void)
{
    uint32_t now = gl_ms();
    if (gl_dirty_field && now >= gl_draw_at) {
        gl_draw_sea(now);
        gl_draw_at = now + GL_DRAW_FLOOR_MS;        /* governor floor */
        gl_dirty_field = 0;
    }
    if (gl_dirty_hud) {
        /* G2: three governed pages on the SEL cycle -- 0: activity meter,
         * 1: crossing log (session telemetry + records board), 2: about.
         * Dispatch is a fixed two-compare ladder: bounded, governor-safe. */
        if (gl_hud_page == 1u)     gl_draw_log();
        else if (gl_hud_page == 2u) gl_draw_about();
        else                        gl_draw_hud();
        gl_dirty_hud = 0;
    }
}

static void gl_draw(void)
{
#if defined(GLISER_UI_PROBE)
    long t0 = gl_probe_now_ns();
    gl_draw_body();
    gl_probe_frame_done((uint32_t)((gl_probe_now_ns() - t0) / 1000));
#else
    gl_draw_body();
#endif
}

/* ---- panel handling (main-loop domain) ------------------------------------- */
static void gl_player_note(uint8_t midi_note, uint8_t vel)
{   /* park a request for the ISR boundary: payload BEFORE the index bump */
    if (gl_req_w - gl_req_r >= GL_REQ_N) return;    /* full: drop the newest (bounded) */
    gl_req[gl_req_w % GL_REQ_N].note = midi_note;
    gl_req[gl_req_w % GL_REQ_N].vel = vel;
    RING_PUBLISH();
    gl_req_w++;
    /* mid-sixteenth stamps fold into the pending bucket so the boat feels the
     * player BETWEEN boundaries too (counts and weights saturate) */
    gl_pend_on = (gl_pend_on < 255u) ? (uint8_t)(gl_pend_on + 1u) : 255u;
    uint32_t wadd = 32u + vel;
    gl_pend_w = (uint8_t)((gl_pend_w + wadd > 255u) ? 255u : gl_pend_w + wadd);
    gl_pend_flags |= 2u;
    gl_mark_field();
}

static uint8_t gl_fold_note(uint8_t m)
{   /* fold any MIDI note into the panel-key window 53..79 deterministically */
    uint32_t k = ((uint32_t)m % 27u + 27u) % 27u;
    return (uint8_t)(53u + k);
}

static void gl_panel(void)
{
    uint32_t rel;
    uint32_t pressed = fm1_input_edges(&rel);
    uint32_t notes = fm1_in.notes;
    uint32_t down = notes & ~gl_prev_notes;
    gl_prev_notes = notes;
    /* keys: 27 one-to-one with MIDI 53..79; player notes feed the ring */
    for (uint32_t k = 0; k < 27u; k++) {
        if (down & (1u << k)) gl_player_note((uint8_t)(53u + k), 100);
        fm1_led_key(KEY_LED(k), (notes >> k) & 1u);
    }
    /* encoders */
    int32_t d;
    if ((d = fm1_enc_take(ENC_KNOB1)) != 0) {
        int32_t t = (int32_t)clk_tempo + d * 2;
        if (t < (int32_t)GL_TEMPO_LO) t = GL_TEMPO_LO;
        if (t > (int32_t)GL_TEMPO_HI) t = GL_TEMPO_HI;
        clk_tempo = (uint32_t)t;                    /* kit latches per beat: C5-safe */
        gl_mark_hud();
        gl_mark_sess();                             /* persisted: tempo */
    }
    if ((d = fm1_enc_take(ENC_KNOB2)) != 0) {
        int32_t s = (int32_t)gl_sea_state + d;
        if (s < 0) s = 0;
        if (s > (int32_t)GL_SEA_HI) s = (int32_t)GL_SEA_HI;
        gl_sea_state = (uint8_t)s;
        gl_mark_field();
        gl_mark_sess();                             /* persisted: sea state */
    }
    if ((d = fm1_enc_take(ENC_KNOB3)) != 0) {
        int32_t p = (int32_t)gl_pat_sel + (d > 0 ? 1 : -1);
        if (p < 0) p = (int32_t)GL_PAT_HI;
        if (p > (int32_t)GL_PAT_HI) p = 0;
        gl_pat_sel = (uint8_t)p;
        gl_bench_clear();                             /* S2: a groove change empties
                                                 the bench -- it edits THE groove
                                                 that sounds, and this just changed */
        gl_mark_hud();
        gl_mark_sess();                             /* persisted: pattern */
    }
    if ((d = fm1_enc_take(ENC_KNOB4)) != 0) {
        int32_t tr = (int32_t)gl_lead_trim + d * 5;
        if (tr < 0) tr = 0;
        if (tr > (int32_t)GL_TRIM_HI) tr = (int32_t)GL_TRIM_HI;
        gl_lead_trim = (uint8_t)tr;
        gl_mark_hud();
        gl_mark_sess();                             /* persisted: lead trim */
    }
    if ((d = fm1_enc_take(ENC_SELECT)) != 0) {
        gl_palette = (uint8_t)((gl_palette + (d > 0 ? 1u : 2u)) % (GL_SKIN_HI + 1u));
        gl_paint_sky();                             /* skins repaint the statics */
        gl_mark_field();
        gl_mark_sess();                             /* persisted: water colour */
    }
    if ((d = fm1_enc_take(ENC_ALGORITHM)) != 0) {
        /* mute cycle over five states: ALL -> kick -> hat -> bass -> lead -> ALL */
        int32_t m = ((int32_t)gl_mute + d) % (int32_t)(GL_MUTE_HI + 1u);
        if (m < 0) m += (int32_t)(GL_MUTE_HI + 1u);
        gl_mute = (uint8_t)m;
        gl_mark_hud();
        gl_mark_sess();                             /* persisted: lane mute */
    }
    if ((d = fm1_enc_take(ENC_PRESETS)) != 0) {
        /* RAM-only session bundles: pattern + tempo + octave. The bundles
         * themselves live in RAM; the parameters they set join the saved
         * session like any other change. */
        static const uint8_t PRE_SET[3][3] = {
            { 0, 96, 1 },                           /* CALM:    harbor, 96 BPM, -1 oct */
            { 1, 120, 2 },                          /* RUN:     open water, 120 BPM */
            { 2, 150, 3 },                          /* REGATTA: regatta, 150 BPM, +1 oct */
        };
        int32_t p = (int32_t)gl_preset + (d > 0 ? 1 : -1);
        if (p < 0) p = 2;
        if (p > 2) p = 0;
        gl_preset = (uint8_t)p;
        gl_pat_sel = PRE_SET[gl_preset][0];
        clk_tempo = PRE_SET[gl_preset][1];
        gl_oct_shift = PRE_SET[gl_preset][2];
        gl_bench_clear();                             /* S2: bundles change the groove
                                                 -> the bench stands down with it */
        gl_mark_hud();
        gl_mark_sess();                             /* persisted: bundle parameters */
    }
    /* buttons */
    if (pressed & (1u << BTN_PLAY)) {
        /* stopping a LIVE race voids it at once (an unfinished run is never
         * stored); starting one leaves entry to gl_race_poll (arm + RUN +
         * REGATTA must all agree before the countdown begins) */
        if (clk_run && gl_race_st != GL_RS_IDLE) gl_race_void();
        clock_toggle(); gl_mark_hud();
    }
    if (pressed & (1u << BTN_REC)) {
        /* race clock arm/disarm (G1): ONE TAP = ONE ATTEMPT on REGATTA.
         * Tapping while a run is LIVE voids it; tapping while armed-and-idle
         * disarms; tapping while idle arms -- the countdown itself waits for
         * the transport to run AND REGATTA to be selected (no surprise
         * countdown mid-performance: KNOB 3 / PRESETS keep their own jobs). */
        if (gl_race_arm || gl_race_st != GL_RS_IDLE) {
            gl_race_arm = 0;
            if (gl_race_st != GL_RS_IDLE) gl_race_void();
        } else if (gl_bench_live) {
            /* refusal: the record economy runs on REGISTERED grooves -- a
             * ghost's comparability must not depend on hand-edit state the
             * frozen schema cannot carry. Empty the bench (RESET, or any
             * groove change) before arming the clock. Traced, never
             * theatrical (LAW #8): the star on the tempo line already tells
             * the story the refusal cannot. */
#ifdef GLISER_DBG
            fprintf(stderr, "DBG TOOL refuse reason=3\n");
#endif
        } else {
            gl_race_arm = 1;
        }
        gl_mark_hud();
    }
    if (pressed & (1u << BTN_HOME)) {
        clock_stop();
        gl_race_void();                            /* docking ends any race (never stored) */
#ifdef GLISER_DBG
        /* traced BEFORE any reset so the witness sees the session as it stood
         * at the dock (stats and beats included -- gl_stats_dock below is the
         * only place they move afterwards) */
        fprintf(stderr, "DBG PROG dock dist=%u beat=%lu chain=%u top=%u races=%u\n",
                (unsigned)gl_stat_dist, (unsigned long)gl_beats,
                (unsigned)gl_combo, (unsigned)gl_combo_best,
                (unsigned)gl_stat_races);
#endif
        gl_cell = 0; gl_cell_x16 = 0; gl_laps = 0; gl_beats = 0;
        gl_wake_i = 0;
        for (uint32_t i = 0; i < GL_WAKE_N; i++) gl_wake[i] = 0xFF;
        gl_stats_dock();                           /* G2: the session log docks with the boat */
        gl_bench_clear();                             /* S2: docking stands the bench down too */
        gl_mark_field(); gl_mark_hud();
        /* secondary trigger (TECHNICAL.md section 10): docking is the natural
         * end of a session, so arm an automatic save WHEN SOMETHING CHANGED.
         * The usual gates still rule the write: silence, settle, gap throttle
         * and signature dedupe keep it inside the wear doctrine. A finished
         * race's ghost commit counts as "something changed" too. */
        if (gl_sess_dirty) gl_sess_req = 1;
    }
    if (pressed & (1u << BTN_GLO)) { clock_tap(); gl_mark_hud(); gl_mark_sess(); }
    if (pressed & (1u << BTN_FX)) { gl_fx_on ^= 1u; gl_mark_field(); gl_mark_sess(); }
    if (pressed & (1u << BTN_LFO)) {
        /* S1 sound wave: modulation engage/disengage -- dead-button arc #2
         * earned. Main-loop write, ISR read (volatile; same culture as
         * gl_pat_sel). NO gl_mark_sess(): runtime-only BY DESIGN this wave
         * (TECHNICAL.md section 15.3 deferral verdict -- the LFO's sway lives
         * for the current power-on; schema-v3 persistence was pre-authorized
         * as a documented deferral and judged not-worth-the-sprawl here). */
        gl_mod_on ^= 1u;
        gl_mark_hud();                             /* the lamp shows the state */
    }
#if GL_VP_SYNTH
    if (pressed & (1u << BTN_ARP)) {
        /* S2 sound wave: acid-line engage/disengage -- dead-button arc #4
         * earned (the arpeggiator surface was ALWAYS going to belong to a
         * synth engine; this wave the engine arrived). Main-loop write, ISR
         * read (volatile; same culture as gl_mod_on/gl_pat_sel). Disengage
         * releases through the amplitude edge (never a hard cut); re-engage
         * re-grows the masks from the seed-carried stream (the regrow
         * sentinel catches the slot/engage change in gl_tick). Runtime-only
         * BY DESIGN: NO gl_mark_sess() -- schema v2 stays frozen (same
         * deferral verdict culture as S1 LFO / S2 bench; TECHNICAL.md
         * section 20.4). Feedback is the audible line + these traces -- zero
         * rendered wording (LAW #8). */
        gl_acid_on ^= 1u;
        gl_ac_sel_seen = 255u;                 /* force a fresh regrow either way */
#ifdef GLISER_DBG
        fprintf(stderr, "DBG ACID %s\n", gl_acid_on ? "on" : "off");
#endif
    }
#else
    /* GLISER_NOSYNTH control build: the synth engine (and its engage state)
     * is compiled out, so ARP reverts to its pre-S2 do-nothing behaviour --
     * exactly the attribution control the pattern demands. */
#endif
#if GL_VP_SYNTH
    if (pressed & (1u << BTN_SEQ)) {
        /* S3 sound wave: drone-bed engage/disengage -- dead-button arc #5
         * earned (the sequencer surface was ALWAYS going to belong to a
         * sustained voice engine; this wave the bed arrived, and step-entry
         * sequencing itself stays out -- the bench carries the contained
         * generative verbs instead). Main-loop write, ISR read (volatile;
         * same culture as gl_acid_on). Disengage releases through the
         * amplitude edge (never a hard cut); re-engage forces a fresh
         * regrow (sentinel) so the bed re-roots on the CURRENT slot and
         * breathes in. Runtime-only BY DESIGN: NO gl_mark_sess() -- schema
         * v2 stays frozen (same deferral verdict culture as S1 LFO / S2
         * bench / S2 acid; TECHNICAL.md section 20.5). Feedback is the
         * audible bed + these traces -- zero rendered wording (LAW #8). */
        gl_drone_on ^= 1u;
        glp_sel_seen = 255u;                 /* force a fresh regrow either way */
#ifdef GLISER_DBG
        fprintf(stderr, "DBG DRONE %s\n", gl_drone_on ? "on" : "off");
#endif
    }
#else
    /* GLISER_NOSYNTH control build: the synth engine (and its engage state)
     * is compiled out, so SEQ reverts to its pre-S3 do-nothing behaviour --
     * exactly the attribution control the pattern demands. */
#endif
    if (pressed & (1u << BTN_EDIT)) {
        /* S2 tool bench (dead-button arc #3 earned): ONE TAP = ONE VERB on a
         * fixed wheel (SHIFT -> REVERSE -> HUMANIZE -> FILL -> RESET, then the
         * wheel turns over). Refusal law: while a race machine is LIVE the tap
         * does nothing -- the water law is sacred and the bench edits the
         * groove, not the race. First accepted tap SEEDS the working copy from
         * the sounding grid; later taps carry the edit forward. Runtime-only
         * BY DESIGN (section 18.6 verdict): NO gl_mark_sess(), schema v2 stays
         * frozen, and any groove change (KNOB 3 / PRESETS / dock) stands the
         * bench down. Feedback is the audible transform + the star tag on the
         * tempo line + these traces -- zero rendered wording (LAW #8). */
        if (gl_race_st != GL_RS_IDLE || gl_race_arm) {
#ifdef GLISER_DBG
            fprintf(stderr, "DBG TOOL refuse st=%u arm=%u\n",
                    (unsigned)gl_race_st, (unsigned)gl_race_arm);
#endif
        } else {
            uint8_t v = gl_tool_next;
            if (!gl_bench_live) gl_bench_seed();      /* first tap: pull the grid */
            gl_bench_apply(v);                        /* transform + publish       */
            gl_tool_next = (uint8_t)((v + 1u) % GL_TOOLS_N);   /* the wheel turns  */
            gl_mark_hud();                            /* the star shows the state  */
#ifdef GLISER_DBG
            fprintf(stderr, "DBG TOOL verb=%s sel=%u take=%u live=%u\n",
                    GL_VERB_NAME[v], (unsigned)gl_pat_sel,
                    (unsigned)gl_take[gl_pat_sel > 2u ? 1u : gl_pat_sel],
                    (unsigned)gl_bench_live);
#endif
        }
    }
    if (pressed & (1u << BTN_SEL)) {
        /* G2: the page cycle GREW from two to three (meter / crossing log /
         * about) -- the mission's sanctioned extension of the SEL job rather
         * than a new button grab. Every page stays reachable in two taps. */
        gl_hud_page = (uint8_t)((gl_hud_page + 1u) % GL_PAGE_N);
        gl_mark_hud();
    }
    if (pressed & (1u << BTN_OCT_DOWN) && gl_oct_shift > 0u) { gl_oct_shift--; gl_mark_sess(); }
    if (pressed & (1u << BTN_OCT_UP) && gl_oct_shift < (uint8_t)GL_OCT_HI) { gl_oct_shift++; gl_mark_sess(); }
    if (pressed & (1u << BTN_SAVE)) {
        /* the SAVE button arms an explicit commit. The write itself still
         * waits for the silence gates (never mid-tune) and the LED answers
         * with a pulse ONLY when the record truly landed -- a queued save
         * shows the dim layer while it waits. */
        gl_sess_req = 1;
        gl_sess_fails = 0;                          /* a fresh intent: new retry budget */
    }
    /* holds */
    gl_sustain = (fm1_in.buttons & (1u << BTN_ENV)) ? 1u : 0u;
    /* MIDI-IN: notes join the player path; clock/transport arrive via the kit hook */
    uint8_t st, d1, d2;
    while (midi_get(&st, &d1, &d2)) {
        if ((st & 0xF0u) == 0x90u && d2) gl_player_note(gl_fold_note(d1), d2);
        /* CC / bend / program-change: documented exclusions this wave */
    }
}

/* ---- ring consumption: the bounded walk with the latest-only clamp --------- */
static void gl_apply(const glq_bucket_t *b)
{
    gl_s16_view = b->s16;
    /* countdown supervision (tick domain): at least three beats counted at
     * beat boundaries, and the start ALWAYS lands on a bar edge -- the
     * downbeat bucket (flags bit0, s16 == 0). If the governor clamped the
     * downbeat away, the go-flag simply waits for the next bar edge: still
     * bar-aligned, never off-grid (R1 degradation story, same as any dropped
     * sixteenth). */
    if (gl_race_st == GL_RS_COUNT && clk_run) {
        if ((b->s16 & 3u) == 3u) {                 /* beat boundary */
            if (gl_race_cd) gl_race_cd--;
            if (!gl_race_cd) gl_race_go = 1;
            gl_mark_hud();
        }
        if ((b->flags & 1u) && gl_race_go) gl_race_start();
    }
    /* meter: smooth the bucket weight (presentation of the coupling) */
    gl_weight_avg = (uint16_t)(((uint32_t)gl_weight_avg * 3u + (uint32_t)b->w) / 4u);
    /* the busy test counts NOTE EVENTS across the beat: density of what
     * actually sounded earns the extra cell (the density ladder demonstration) */
    gl_onsum = (uint16_t)(gl_onsum + b->on);
    /* per-bucket race fold (G1): EVERY applied bucket of a live race contributes
     * its player-events remainder (bucket .on minus the pattern mirror at this
     * sixteenth) to the beat accrual -- sampling only at beat boundaries would
     * miss three fourths of the beat (measured trap class, caught by the
     * burst-density smoke witness). O(1): one table-read helper, bounded. */
    if (gl_race_st == GL_RS_RACE && clk_run) {
        uint8_t pon = gl_pat_on(b->s16);
        uint8_t ply = (b->on > pon) ? (uint8_t)(b->on - pon) : 0u;
        gl_rec_ply = (uint8_t)((gl_rec_ply + ply > 255u) ? 255u
                                                         : (uint8_t)(gl_rec_ply + ply));
    }
    if ((b->s16 & 3u) == 3u) {                      /* beat boundary: every 4th sixteenth */
        uint16_t beat_on = gl_onsum;                /* raw beat total BEFORE the
                                                     * reset: the race law's
                                                     * conservation witness side */
        gl_busy = (gl_onsum >= GL_BUSY_ON) ? 1u : 0u;
        gl_onsum = 0;
        gl_beats++;
#ifdef GLISER_DBG
        fprintf(stderr, "DBG beat %lu s16=%u on=%u w=%u cell->%u\n",
                (unsigned long)gl_beats, b->s16, b->on, b->w,
                (unsigned)(gl_cell + 1u + gl_busy));
#endif
        /* S2 evolution charge point: the tide moves only on ELIGIBLE beats --
         * transport running, machine idle AND UNARMED, bench standing down
         * (section 18). O(1) per consumed beat; holds through any live race
         * (the race groove is the groove you chose), through the armed intent
         * (the clock is already promised), and through any bench-held edit
         * (your work is never overwritten by the tide). */
        if (clk_run && gl_race_st == GL_RS_IDLE && !gl_race_arm && !gl_bench_live)
            gl_evo_beat(gl_busy);
        if (gl_race_st == GL_RS_RACE && clk_run) {
            /* THE REGATTA LAW replaces the ordinary advance while racing
             * (density-fed; O(1) per beat; ghost echoes replay with it) */
            gl_race_beat(beat_on);
        } else {
            /* the coupled advance: ONE cell per beat, PLUS one when the music was busy */
            uint16_t step = (uint16_t)(1u + gl_busy);
            /* G2 consumption point (ordinary crossing): same quantities as the
             * race path -- the beat's raw event total (beat_on) and the step
             * the boat actually took. Density-weighted chain + saturating
             * distance; nothing downstream reads these counters back. */
            gl_stats_beat(beat_on, step);
            uint16_t nc = (uint16_t)(gl_cell + step);
            if (nc >= GL_CELLS) {
                nc = 0;
                gl_cell_x16 = 0;                       /* back to the dock: snap, no rewind glide */
                gl_laps++;
                gl_flash_cell = 4;                      /* the lap pylon flashes */
                gl_flash_until = gl_ms() + 400u;        /* presentation deadline only */
            }
            gl_cell = nc;
            gl_wake[gl_wake_i] = (uint8_t)gl_cell;      /* foam trail stamp */
            gl_wake_i = (uint8_t)((gl_wake_i + 1u) % GL_WAKE_N);
            gl_mark_field();
            gl_mark_hud();
        }
    }
    if (b->flags & 1u) {
        /* S2 grace meter: ONE bar counted per consumed downbeat while the
         * transport runs -- any state (a live race pauses the STEP, not the
         * clock of experience). Saturating counter; section 18. */
        if (clk_run) gl_evo_bar();
        gl_mark_hud();                              /* downbeat: lamps move */
    }
}

static void gl_consume(void)
{
    uint32_t now = glq_pub;
    /* far behind: the latest only -- clamp the cursor so the walk stays bounded
     * (the studied catch-up semantics, my own expression of them): intermediate
     * sixteenths are dropped, the freshest bucket is still applied */
    if (now - glq_con > GLQ_N - 2u) {
#ifdef GLISER_DBG
        { static uint32_t cl; cl++;
          fprintf(stderr, "DBG CLAMP %lu pub=%lu con=%lu\n",
                  (unsigned long)cl, (unsigned long)now, (unsigned long)glq_con); }
#endif
        glq_con = now - 1u;
    }
    while (glq_con != now) {
        glq_bucket_t b = glq_b[glq_con % GLQ_N];   /* snapshot: the clamp bounds staleness */
        gl_apply(&b);
        glq_con++;
    }
    if (clk_run) gl_started = 1;
    /* eased position: floor-guarded approach toward the cell target (pixels
     * only; the same glide primitive shape as the audio plane, inlined here so
     * NO main-loop code calls into the resident closure -- the XIP->SRAM edge
     * stays exactly where the platform put it) */
    int32_t tgt = (int32_t)gl_cell * 256;          /* cell -> 16 px -> 1/16 px units */
    int32_t cur = (int32_t)gl_cell_x16;
    int32_t dd = tgt - cur, stp = dd >> 5;
    if (stp == 0 && dd != 0) stp = (dd > 0) ? 1 : -1;
    gl_cell_x16 = (uint16_t)(cur + stp);
    if (gl_cell_x16 != (uint16_t)tgt) gl_mark_field();
    else if (gl_fx_on && clk_run) gl_mark_field();  /* shimmer animates: keep the field alive */
    /* ghost echo boats glide on the SAME primitive (inlined here exactly like
     * the runner's ease above -- no main-loop code calls into the resident
     * closure; the XIP->SRAM edge stays where the platform put it) */
    for (uint32_t gs = 0; gs < GL_GHOST_SLOTS; gs++) {
        int32_t gtgt, gcur, gdd, gstp;
        if (!gl_gx_live[gs]) continue;
        gtgt = (int32_t)gl_gx_cell[gs] * 256;
        gcur = (int32_t)gl_gx_x16[gs];
        gdd = gtgt - gcur; gstp = gdd >> 5;
        if (gstp == 0 && gdd != 0) gstp = (gdd > 0) ? 1 : -1;
        gl_gx_x16[gs] = (uint16_t)(gcur + gstp);
        if (gl_gx_x16[gs] != (uint16_t)gtgt) gl_mark_field();
    }
}

/* ============================ boot + main =================================== */
static void gl_boot(void)
{
    gl_persist_boot();                              /* FIRST: a valid record overwrites the
                                                     * compiled defaults before anything paints;
                                                     * any refusal leaves them standing */
#ifdef GLISER_DBG
    fprintf(stderr, "DBG PROG boot best=%u steps=%u pat=%u mute=%u gear=%u\n",
            (unsigned)gl_gh_score[0], (unsigned)gl_gh_steps[0],
            (unsigned)gl_gh_pat[0], (unsigned)gl_gh_mute[0],
            (unsigned)gl_gear_bits());
    /* S2 bank state at power-on: compiled defaults stand until proven
     * otherwise (refusal culture extends -- nothing here is read back from
     * storage; the shelf, the tide and the wheel all start fresh). */
    fprintf(stderr, "DBG BANK boot takes=%u,%u,%u unlocked=%u bench=%u verbs=%s/%s/%s/%s/%s\n",
            (unsigned)gl_take[0], (unsigned)gl_take[1], (unsigned)gl_take[2],
            (unsigned)gl_bank_unlocked(), (unsigned)gl_bench_live,
            GL_VERB_NAME[0], GL_VERB_NAME[1], GL_VERB_NAME[2],
            GL_VERB_NAME[3], GL_VERB_NAME[4]);
#endif
    lcd_fill(0, 0, 240, 240, GLC_BG);
    gl_paint_sky();
    lcd_fill(0, 96, 240, 64, GLC_SEA_DEEP);
    gl_draw_sea(0);
    for (uint32_t i = 0; i < GL_WAKE_N; i++) gl_wake[i] = 0xFF;
    gl_draw_hud();
    if (!gl_sess_have) clk_tempo = 120;             /* OPEN WATER default tempo, unless restored */
}

static void app_main(void)
{
    gl_boot();
    for (;;) {
        platform_poll();                            /* watchdog, USB, MASTER: the cadence law */
        clock_poll();                               /* a master that went quiet gives the tempo back */
        gl_idle_ok = 0;
#if defined(GLISER_UI_PROBE)
        gl_logicprobe_begin();                      /* G2: time the logic pass (input +
                                                     * race supervision + consumption incl.
                                                     * scoring + persistence poll) per iteration */
#endif
        gl_panel();
        gl_race_poll();                             /* race entry/abort supervision (between
                                                     panel and consume: a pattern or transport
                                                     change is actioned BEFORE any bucket applies) */
        gl_consume();
        gl_persist_poll();                          /* session persistence: gates + commit + LED
                                                     * confirm deadline (main-loop domain only) */
#if defined(GLISER_UI_PROBE)
        gl_logicprobe_end();
#endif
        gl_idle_ok = 1;                             /* MIDI may be serviced during our DMA */
        gl_draw();
        gl_idle_ok = 0;
    }
}

/* LCD_IDLE: service the MIDI queue while the panel DMA runs (guarded against
 * re-entry inside our own drawing -- the platform draws too). */
static void app_idle(void)
{
    if (!gl_idle_ok) return;
    uint8_t st, d1, d2;
    while (midi_get(&st, &d1, &d2)) {
        if ((st & 0xF0u) == 0x90u && d2) gl_player_note(gl_fold_note(d1), d2);
    }
}

/* ============================ host probe hooks ==============================
 * Compiled ONLY into the GLISER_UI_PROBE host build (scripts/probe_gliser.py):
 * a monotonic clock read and a per-frame cost sink. Never in device builds;
 * never in normal host renders (the flag is absent there, so this block and the
 * #if in gl_draw both vanish -- host acceptance WAVs stay byte-invariant). */
#if defined(GLISER_UI_PROBE)
long gl_probe_now_ns(void)
{
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (long)ts.tv_sec * 1000000000L + (long)ts.tv_nsec;
}
static uint32_t gl_probe_n, gl_probe_max_us, gl_probe_sum_us;
void gl_probe_frame_done(uint32_t us)
{
    gl_probe_n++;
    if (us > gl_probe_max_us) gl_probe_max_us = us;
    gl_probe_sum_us += us;
    fprintf(stderr, "GLISER UIPROBE frame=%u us=%u\n", gl_probe_n, us);
}
__attribute__((destructor)) static void gl_probe_summary(void)
{
    if (gl_probe_n)
        fprintf(stderr, "GLISER UIPROBE SUMMARY frames=%u max_us=%u mean_us=%u\n",
                gl_probe_n, gl_probe_max_us, gl_probe_sum_us / gl_probe_n);
}
/* S1 sound-wave witness 9: AUDIO-BLOCK cost including the modulation paths --
 * same host-measurement idiom as the draw-pass probe above (CLOCK_MONOTONIC via
 * gl_probe_now_ns), compiled out of device builds and normal host renders
 * entirely. Definitions live OUTSIDE the AUDIO-PATH marker region on purpose:
 * the resident closure carries no timing tokens (the R3 scan stays strict);
 * app_audio merely calls the two hooks under the same build flag. */
static uint64_t gl_aud_n;
static uint32_t gl_aud_max_us, gl_aud_sum_us;
static long gl_aud_t0_ns;
void gl_audprobe_begin(void) { gl_aud_t0_ns = gl_probe_now_ns(); }
void gl_audprobe_end(void)
{
    uint32_t us = (uint32_t)((gl_probe_now_ns() - gl_aud_t0_ns) / 1000);
    gl_aud_n++;
    if (us > gl_aud_max_us) gl_aud_max_us = us;
    gl_aud_sum_us += us;
}
__attribute__((destructor)) static void gl_audprobe_summary(void)
{
    if (gl_aud_n)
        fprintf(stderr, "GLISER AUDPROBE SUMMARY blocks=%llu max_us=%u mean_us=%u\n",
                (unsigned long long)gl_aud_n, gl_aud_max_us,
                (uint32_t)(gl_aud_sum_us / gl_aud_n));
}
/* G2 progression-wave witness hooks: MAIN-LOOP logic cost -- panel input,
 * race supervision, ring consumption (scoring/stat consumption points inside)
 * and the persistence poll -- per iteration, same CLOCK_MONOTONIC idiom as
 * the other two probes. Definitions live OUTSIDE the AUDIO-PATH marker region
 * like their siblings: the resident closure carries no timing tokens (the R3
 * scan stays strict) and device builds compile all of this away entirely. */
static uint64_t gl_log_n;
static uint32_t gl_log_max_us, gl_log_sum_us;
static long gl_log_t0_ns;
void gl_logicprobe_begin(void) { gl_log_t0_ns = gl_probe_now_ns(); }
void gl_logicprobe_end(void)
{
    uint32_t us = (uint32_t)((gl_probe_now_ns() - gl_log_t0_ns) / 1000);
    gl_log_n++;
    if (us > gl_log_max_us) gl_log_max_us = us;
    gl_log_sum_us += us;
    /* slow-tail gate: the SUMMARY max bounds every sample (so p99 <= max by
     * definition), but a visible tail line turns any future regression into
     * a named iteration instead of a summary archaeology dig. Threshold 50 us
     * sits ~5x above the measured worst case (11 us) -- it stays silent in
     * healthy runs by construction. */
    if (us >= 50u)
        fprintf(stderr, "GLISER LOGICPROBE slow iteration=%llu us=%u\n",
                (unsigned long long)gl_log_n, us);
}
__attribute__((destructor)) static void gl_logicprobe_summary(void)
{
    if (gl_log_n)
        fprintf(stderr, "GLISER LOGICPROBE SUMMARY iterations=%llu max_us=%u mean_us=%u\n",
                (unsigned long long)gl_log_n, gl_log_max_us,
                (uint32_t)(gl_log_sum_us / gl_log_n));
}
#endif
