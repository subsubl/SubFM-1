/* SPDX-License-Identifier: GPL-3.0-only */
/* SUBTEST: a precision subwoofer/LF test instrument on an FM-1 — five generators
 * (fixed sine, log sweep, burst, pink-ish noise, dual-tone IMD probe), numbers on
 * screen, every parameter change riding a glide or a ramp so nothing ever clicks.
 *
 * This generation (GUI perfection wave) adds, on top of the proven v0.1/v0.2 engine:
 *   - a full navigable menu (SEL opens/closes it; eight pages: MAIN monitoring,
 *     TONE, SWEEP, BURST, NOISE, IMD editors, DISPLAY prefs, INFO about-card) over
 *     the SAME hardware — sound never stops for the menu, every edit rides the same
 *     glide machinery as a knob turn (one canonical position array, no divergence);
 *   - TWO ANIMATED REACTIVE SPEAKERS on the MAIN page: original cabinet geometry
 *     whose cone excursion follows a fixed-point-smoothed envelope of the signal
 *     that is REALLY sounding (the ISR publishes peak numbers, the main loop draws —
 *     audio precedence, house law); bursts punch rings, silence settles into a slow
 *     idle breathe, ANIM OFF snaps every animation to its static composition;
 *   - the SubFM-1 house design language (site-palette tokens, chips, frame motif,
 *     HOUSE-RAMP footer, rolling-digit readout, opt-in backdrops) implemented
 *     in-app — see the HOUSE LOOK section's attribution banner for why and from whom.
 *
 *   KNOB 1   frequency: 20.0..200.0 Hz, log-spaced rungs with continuous traversal
 *   KNOB 2   level: -48..0 dB linear-in-dB scale, master-gain GLIDE between changes
 *   KNOB 3   pattern: SINE / SWEEP / BURST / NOISE / IMD (five zones over the knob)
 *   KNOB 4   the contextual knob: fine trim (+/-50 cents, SINE/IMD) | sweep duration
 *            (1.3..19.1 s, 10.0 s at mid) | burst cycles (1..16) | noise bandwidth
 *            (30 Hz..3 kHz corner, 100x over the knob)
 *   KEYS     the twelve white keys nudge frequency semitone-wise (each key carries
 *            its scale-degree offset from the bed centre, cumulative, clamped to
 *            +/-12 semitones; the resulting frequency is what the screen shows).
 *            PLAY = trigger/stop. HOME = silence-with-fade (and resets the trim).
 *   SEL      opens/closes the MENU (sound keeps running underneath). Inside the menu:
 *            KNOB1 cursor, KNOB2 adjust the selected row, KNOB3/KNOB4 page forward/back.
 *            The musician-facing table lives in README.md; the rationale in TECHNICAL.md.
 *   USB-MIDI REMOTE (B-wave, TECHNICAL.md §20.1): note-on triggers at the note folded into
 *            20..200 Hz; the ratified CC map (level / freq step / invert / mute / page) is
 *            served over USB-MIDI OR the TRS jack through ONE main-loop dispatcher. The host
 *            acceptance script never exercises this path.
 *
 * Audio-discipline posture (this app is a first-class consumer of the SubCore Audio
 * Guarantee, SUBWOOFER-MASTERPLAN.md §3): every ISR-visible parameter change rides a
 * glide or an exact-endpoint ramp implemented IN-APP below —
 *   P1  normal render-and-copy: app_audio() fills every frame of every half, always
 *       (the idle state writes explicit zeros; nothing is ever left unfilled).
 *   P2  shed-with-fade taste: pattern swaps dip the envelope over 8 ms and reset
 *       generator state ONLY at envelope zero; re-trigger is a dip-to-self.
 *       TODO(audio-phase-1): core shed_req helper replaces the local dip.
 *   P3  silence-while-free with faded re-entry: re-entry ramps up over ~10 ms (the
 *       policy floor is 2 ms; TWOOP's ATK_STEP constant, reused, with margin).
 *   P4  musical stop, never abrupt: every stop path is a bounded linear ramp to
 *       exact zero (release ~30 ms, HOME ~800 ms); nothing is ever cut.
 *   C5  click-free parameter plane: instantaneous swaps of ISR-visible state are a
 *       contract violation — audited by construction: assignments to the active
 *       envelopes / increment / filter state happen ONLY inside the primitive
 *       branches below or at envelope-zero moments (grep-auditable: "g_run",
 *       "g_lvl", "->inc", "->na", "->nc").
 *   E3  host-audit expectation: zero STEP findings across scripted knob moves — the
 *       per-sample gain glide is the obervave 3.7 / master_gain.h lineage.
 *       TODO(audio-phase-1): swap the local glide for the core master-gain helper.
 * Chip rules (docs/RULES.md): integers only, no float, no 64-bit division, -Os safe.
 * Erratum-aware inner loop (SILICON-AUDIO-DOCS.md §5): no mul64 among halfword loads
 * — the 16-bit tables (SIN/LADDER/SWEEPF/NBW/...) feed 32-bit arithmetic only; the
 * single u64 multiply lives in the display path at UI rate; popcnt is not used.
 * One 32-bit division exists at event time (fade-step setup), never per sample.
 * Tables are generated OFFLINE by scripts/gen_tables.py and embedded as const
 * (playbook §5.2, "build replaces boot") — stronger than boot-compute: no init
 * race, no RAM cost, regenerable + drift-checked by apps/subtest/tests.
 *
 * Setup SURVIVES power cycles (Workstream C settle+silenGed writer; B-wave schema-2 seats):
 * knobs, menu position, display choices, keymap pref, voltage calibration and soak program
 * preference come back exactly as left. The engine still boots SILENT whatever was saved --
 * the A5 safe-boot contract (sound only after an explicit owner action) -- and soak ARM /
 * live progress NEVER persist: unattended loud automation comes back OFF (A7 doctrine
 * extended; structural refusal in the record). EPOCH-1 records refuse loudly on the
 * schema-2 upgrade (factory defaults, INFO-reported, never silently wrong).
 * The MASTER knob is the platform's, as always.
 */
#define APP_NAME "SUBTEST"
/* THE CANVAS CONTRACT, pinned by the app before platform.c gets its say. Why (measured,
 * review round 2): SubCore resolves CV_MAX differently per target — tests/host.c (host
 * builds, included first by platform.c) falls back to 240x124, while platform.c's own
 * device fallback is 240x64, and gfx.c's cv_begin() SILENTLY CLAMPS an over-tall strip
 * (h = CV_MAX/w) instead of failing. The host renders therefore ran green while the
 * device would have truncated every glyph strip taller than 64 rows off the bottom.
 * One explicit define keeps host and device under ONE contract; the largest strip this
 * app draws is 240x88 (the SWEEP/BURST/NOISE page glyphs), so 88 rows is the floor with
 * headroom. Pool cost: 240*88*2 = 42,240 B of the 344,064 B ceiling (12.3 %) — budget
 * deltas documented in TECHNICAL.md §6. test_menu_math.py::DriftGuard audits every
 * cv_begin literal against this define so the two can never drift apart again. */
#ifndef CV_MAX
#define CV_MAX (240u * 88u)
#endif
static void app_idle(void) {}
#define LCD_IDLE app_idle
#include "platform.c"

/* @ENGINE_BEGIN */
#define NP 4u                                  /* the four knobs: freq, level, pattern, context */

/* ---- shared with the audio ISR: one writer each (docs/RULES.md concurrency) ---- */
static volatile uint32_t P[NP] = {61, 100, 10, 64};   /* knobs 0..127, main loop writes:
                                            60.5 Hz / -11.7 dB / SINE zone / mid context */
static volatile uint32_t pub_inc;                    /* the sounding phase increment (display source) */
static volatile uint32_t pub_state;                   /* bit0 run, bit1 fading, bit2 dip, bit3 midi-pitch,
                                       bit4 held (A1), bit5 subsonic latched (A7 -- the zone-status
                                       rail re-seats itself to the 1-15 Hz scale instead of lying
                                       with the audible 20-200 labels) */
static volatile uint32_t pub_semi;                    /* key trim, biased +12 (0..24) */
static volatile uint32_t pub_zone;                    /* pattern zone 0..4 */
static volatile uint32_t pub_amp;                     /* loudest |sample| of the last rendered half, Q15:
                                                         the screen's envelope source. The ISR LEAVES the
                                                         number, the main loop draws (house law: the ISR
                                                         never draws — kit_ui.h b.5 data-source rule). */
static volatile uint32_t pub_sw;                      /* sweep progress through the decade, milli (0..1000):
                                                         UI-rate numeric publish ONLY — no sample touched */
static volatile uint32_t pub_ph_deg;                  /* A3 the LATCHED degree seat (0..360) the
                                       engine is actually rendering -- the glyph shows THIS,
                                       never the mailbox wish, so screen and sound cannot
                                       disagree (house honesty law) */
static volatile uint32_t pub_ph_dmp;                  /* A3 the LATCHED R-leg delay in SAMPLES
                                       (0..2205; the ms/m/ft strip converts THIS) */
static volatile uint32_t pub_nul_num;                 /* A3 cancellation-meter RAW sums:
                                       num = SUM |L+R|, den = SUM (|L|+|R|), linear domain,
                                       accumulated per sample while the tool shapes a TONAL
                                       voice. Published SATURATED at 0xFFFFFFFF -- the sum
                                       cannot reach that bound for any realistic half (it
                                       would take >65535 samples in ONE half at full scale;
                                       disclosed, never silently wrapped). The PERCENT is
                                       computed by the glyph at UI rate with one guarded
                                       u32 division: the ISR path carries NO 64-bit
                                       division at all (the pi32v2 link has no __udivdi3 --
                                       proven by the first A3 build failing on exactly that
                                       symbol; house integer law honoured). Unarmed /
                                       non-tonal halves leave den == 0 -> flat empty bar
                                       (nothing to hunt). Proxy honesty: a guidance meter,
                                       never a measurement claim (voice-split law). */
static volatile uint32_t pub_nul_den;
static volatile uint32_t pub_mlact;                   /* B4: the MIDI CC7 LEVEL override latch
                                                         (e->ml_act, ISR-owned) published as its
                                                         OWN store -- NOT appended to pub_state:
                                                         the schema-2 suite pins the pub_state
                                                         expression verbatim ("| (e->sub ? 32u :
                                                         0u);"), and a dedicated volatile keeps
                                                         that contract byte-intact. Same A3
                                                         precedent: stores only, the sample path
                                                         above untouched, WAV sha continuity proof
                                                         covers the addition. The VOLTS-page
                                                         estimator mirrors the engine's level
                                                         composition order with it. */
static volatile uint32_t pub_rew_st;                   /* B3: REW tool state 0=OFF 1=RUNNING
                                                         2=DONE (own store, pub_mlact precedent:
                                                         pub_state stays PINNED, new truth gets
                                                         its OWN address). Store-only, UI-rate. */
static volatile uint32_t pub_rew_prog;                 /* B3: schedule progress, percent (0..100;
                                                         UI-rate 32-bit division, pub_sw precedent) */
static volatile uint32_t pub_bu;                      /* burst cycles completed this firing (the ISR's
                                                         exact phase-wrap counter, published as-is)      */
static volatile uint32_t load_peak;                   /* the longest app_audio call, in timer ticks */
static volatile uint32_t midi_inc_ovr, midi_lvl_ovr;  /* experimental MIDI mailboxes: main writes, ISR reads */
/* P1 wave flag mailboxes (R1/R2/R3/R5): single writer = main loop (UI rows), single reader =
 * ISR at block rate. Aligned u32 stores, house concurrency pattern (docs/RULES.md). They carry
 * SETUP STATE, not performance events: the polarity flip is glide-mediated inside the ISR
 * (C5), the band preset swaps filter state at envelope zero via EV_BAND (P2 taste). */
static volatile uint32_t flg_pol;                     /* polarity invert: 0 = normal, 1 = inverted   */
static volatile uint32_t flg_band;                    /* noise band preset: 0 FULL .. 3 XOVER        */
static volatile uint32_t flg_pink;                     /* A8 true pink: 0 = OFF (the ratified
                                       white-ish one-pole source, byte-identical path) .. 1 = ON
                                       (Voss-McCartney 16-source random walk replacing the
                                       uniform source INSIDE the same chain -- same domain,
                                       same pole, same crest stage with a per-anchor Q8 trim).
                                       Main-loop-owned; consumed dip-gated exactly like
                                       flg_band/flg_pulse: RUNNING -> start_dip same-zone,
                                       STOPPED -> silent land via zone_reset, everything else
                                       DEFERS (ST_REL resurrection rule verbatim). */
static volatile uint32_t flg_sub;                      /* A7 subsonic mechanical sweep: 0 = OFF
                                       (the ratified 20-200 Hz ladder, byte-identical path) ..
                                       1 = ON (KNOB1 walks the committed SUBLOG rungs,
                                       1.0..15.0 Hz, BELOW the audible floor by design).
                                       Main-loop-owned; consumed dip-gated exactly like
                                       flg_band/flg_pulse. SESSION-ONLY: the persisted flags
                                       byte is schema-saturated (A8 note), and a mode whose
                                       abuse can damage a driver must come back OFF after
                                       power loss -- safe-boot philosophy extended to the
                                       dangerous surface, documented in TECHNICAL.md. */
static volatile uint32_t flg_cta;                      /* A4 CTA-style packet family: 0 = OFF
                                       (byte-identical traditional path) .. 11 = member index
                                       into CTA_NOM/CTA_DET. Main-loop-owned; consumed
                                       dip-gated exactly like flg_sub/flg_tri. Selecting a
                                       member ALSO snaps KNOB1 to the member's detent AND
                                       walks the voice into BURST -- glide-mediated knob
                                       writes (BAND_SNAP / wk_arm precedent), one touch.
                                       SESSION-ONLY: the flags byte is schema-saturated
                                       (A8 note), boot comes back on the traditional voice.
                                       Engine priority when several modes are armed:
                                       cta > pulse > traditional (deterministic arbitration
                                       at the Z_BURST source site; disarming one hands the
                                       engine to the next armed mode at the envelope zero). */
static volatile uint32_t flg_rest;                     /* A4 rest-interval ladder index
                                       0..4 (CTA_REST_MS/CTA_REST_N): 0 = back-to-back
                                       packets (silent seams by Hann construction),
                                       100/200/400/800 ms of true silence between them.
                                       Same doctrine, same session-only rationale. */
static volatile uint32_t flg_ph_deg;                    /* A3 relative phase offset in DEGREES
                                       0..360 (1-degree steps; the committed PHASE_Q32[361]
                                       table indexes it directly). Main-loop-owned; consumed
                                       dip-gated exactly like band/pulse/pink/sub/tri/cta.
                                       SESSION-ONLY per the A4/A7 doctrine (flags byte
                                       schema-saturated; setup state comes back at defaults
                                       after power loss -- 0 deg = transparent). */
static volatile uint32_t flg_ph_arm;                    /* A3 tool arm: 0 = the ratified
                                       mono-dual fill (out[2i+1] == out[2i] EXACTLY -- the
                                       frozen-contract path by construction) .. 1 = the
                                       dual-leg instrument LIVE (L = reference leg,
                                       R = phase-offset + integer-delayed twin). Same
                                       session-only doctrine. */
static volatile uint32_t flg_soak_arm;                  /* B2 soak arm (MRK_FLAG aux 10):
                                       0 = OFF .. 1 = ARMED. SESSION-ONLY by the structural
                                       ARM-exclusion law proven in part 1: neither this flag
                                       nor ANY soak progress counter rides st_persist_t --
                                       an unattended loud automation comes back OFF after
                                       power loss (A7 danger-mode doctrine extended). The
                                       consumer is the main-loop soak stepper, NOT the
                                       engine: the machine commands only canonical owner
                                       channels (freq/zone seats, flg_band) and the
                                       ratified EV_MRESUME/EV_MMUTE events. */
static volatile uint32_t flg_rew_arm;                   /* B3 REW chirp arm (MRK_FLAG aux 11):
                                       0 = OFF .. 1 = ARMED. SAME session-only doctrine as
                                       flg_ph_arm (A3): a measurement stimulus must not outlive
                                       the session that asked for it -- power loss comes back
                                       OFF, structurally (nothing rides st_persist_t). The
                                       consumer is the ENGINE sample path (R leg only), latched
                                       dip-gated exactly like band/pulse/ph_on: the swap lands
                                       ONLY at envelope-zero moments. ONE automation master per
                                       leg: while the chirp owns the R leg, the A3 phase/delay
                                       tool yields (arbitration documented on-page + mirror-
                                       tested); arming either yields any walker/soak machine. */
static volatile uint32_t flg_xov_arm;                   /* A9: crossover sandbox arm
                                       (MRK_FLAG aux 12): 0 = OFF .. 1 = FILTERING. SAME
                                       session-only doctrine as flg_rew_arm (B3): a shaper
                                       must not outlive the session that armed it -- power
                                       loss comes back OFF, structurally (nothing rides
                                       st_persist_t). NO machine arbitration: XOV shapes
                                       whatever plays and owns NO source (§20.6). */
static volatile uint32_t flg_xov_fam;                   /* A9: family cell mirror (0..2:
                                       LR12/LR24/BW12) -- written ONLY by the MRK_CELL
                                       aux-5 branch, read ONLY dip-gated at the envelope
                                       zero (C5/P4: coefficient swaps never land mid-cycle). */
static volatile uint32_t flg_xov_cnr;                   /* A9: corner cell mirror (0..5:
                                       the committed 40..200 Hz grid) -- same doctrine. */
static uint16_t st_xov_fam;                             /* A9: session cells -- EPOCH stays
                                       2; the schema-2 record is FULL and 3u would need its
                                       own conversation (forward guard honoured). UI-side
                                       truth; the engine sees the mirrors above. */
static uint16_t st_xov_cnr;
static volatile uint32_t flg_ph_dly_ms;                 /* A3 integer delay on the R leg,
                                       0..50 ms. Sample conversion HALF-UP: n = (ms*44100
                                       + 500)/1000, clamped 2205 (< ring size 4096) --
                                       mirror-proved exhaustively in-suite
                                       (A3PhaseAlignment::test_delay_samples_exact): every
                                       ms in 0..50 lands on an exact integer sample count,
                                       the engine never guesses a fraction. */
static volatile uint32_t flg_tri;                      /* A7 waveform select: 0 = SINE (ratified)
                                       .. 1 = TRIANGLE (committed TRIA table, exact quarter
                                       peaks / zero crossings / antisymmetry gated at
                                       generation). Same consume doctrine, same session-only
                                       rationale. */
static volatile uint32_t flg_pulse;                    /* A2 polarity pulse train: 0 = OFF (the
                                       ratified counted burst, byte-identical path) .. 1 = ON
                                       (repeating ~1.5 Hz thump train). Main-loop-owned; the
                                       engine consumes it dip-gated exactly like flg_band:
                                       RUNNING -> start_dip same-zone (the swap lands at the
                                       ENVELOPE ZERO, P2 taste), STOPPED -> silent land via
                                       zone_reset, releases/dips/HOME fades DEFER (the ST_REL
                                       resurrection rule applies verbatim). */
static volatile uint32_t flg_ceil;                     /* A5 MAX OUTPUT CEILING: 0 = OFF (no clamp,
                                       frozen-path neutral) .. 7 = tightest step. Main-loop-owned;
                                       the ISR consumes it at block rate and clamps the ONE level
                                       glide target (g_lvl_tgt) -- every amplitude path (knob, MIDI
                                       CC7, noise crest comp, future A7 subsonic cap) rides the same
                                       per-sample g_lvl glide, so a clamp change is never a step (C5). */

#define Z_SINE 0u
#define Z_SWEEP 1u
#define Z_BURST 2u
#define Z_NOISE 3u
#define Z_IMD 4u
#define NZONES 5u

/* the FM-1 keyboard: the low row (the white keys). Bit n of fm1_in.notes = the n-th
 * semitone from the lowest key (bit 0 = F3 .. bit 26 = G5). The 12 first white keys:
 * bits 0 2 4 6 7 9 11 12 14 16 18 19. Their C-major degree offsets {0,2,4,5,7,9,11,
 * 12,14,16,17,19} minus 10 give each key its nudge quantum: the low keys pull the
 * frequency down, the high keys push it up, one press = one cumulative nudge. */
static const uint8_t KB[12] = {0, 2, 4, 6, 7, 9, 11, 12, 14, 16, 18, 19};
static const int8_t KDELTA[12] = {-10, -8, -6, -5, -3, -1, 1, 2, 3, 5, 7, 9};
#define NKEYS 12u

/* events: main loop is the only writer, the ISR the only reader (32-slot ring) */
#define EV_PLAY 64u
#define EV_HOME 65u
#define EV_MNOTE 66u
#define EV_MCC 69u
#define EV_CLRF 67u
#define EV_CLRL 68u
/* B-WAVE (B1): the two appended codes ride the SAME ring discipline (main writes,
 * ISR reads, 32 slots) -- append-only numbering, existing codes untouched. */
#define EV_MMUTE 70u    /* CC23>=64: mute request -> bounded release ramp (P4 law)   */
#define EV_MRESUME 71u  /* CC23<64:  resume request -> attack-ramp re-entry          */
static volatile uint32_t ev_q[32], ev_w, ev_r;
static void ev_post(uint32_t e)
{
    uint32_t w = ev_w;
    if (w - ev_r >= 31u) return;
    ev_q[w & 31u] = e;
    ev_w = w + 1u;
}

/* === BEGIN GENERATED TABLES (scripts/gen_tables.py — regenerate, do not hand-edit) === */
/* Values computed by scripts/gen_tables.py (host float reference math) and
 * embedded per docs/RULES.md + SILICON-AUDIO-DOCS.md §5.2. Regenerate with:
 *     python3 scripts/gen_tables.py --write      (verify: --check)
 * All tables are const (flash/XIP, no RAM). Frequencies are in 0.1 Hz units. */

static const int16_t SIN[512] = {
    0, 402, 804, 1206, 1608, 2009, 2410, 2811,
    3212, 3612, 4011, 4410, 4808, 5205, 5602, 5998,
    6393, 6786, 7179, 7571, 7962, 8351, 8739, 9126,
    9512, 9896, 10278, 10659, 11039, 11417, 11793, 12167,
    12539, 12910, 13279, 13645, 14010, 14372, 14732, 15090,
    15446, 15800, 16151, 16499, 16846, 17189, 17530, 17869,
    18204, 18537, 18868, 19195, 19519, 19841, 20159, 20475,
    20787, 21096, 21403, 21705, 22005, 22301, 22594, 22884,
    23170, 23452, 23731, 24007, 24279, 24547, 24811, 25072,
    25329, 25582, 25832, 26077, 26319, 26556, 26790, 27019,
    27245, 27466, 27683, 27896, 28105, 28310, 28510, 28706,
    28898, 29085, 29268, 29447, 29621, 29791, 29956, 30117,
    30273, 30424, 30571, 30714, 30852, 30985, 31113, 31237,
    31356, 31470, 31580, 31685, 31785, 31880, 31971, 32057,
    32137, 32213, 32285, 32351, 32412, 32469, 32521, 32567,
    32609, 32646, 32678, 32705, 32728, 32745, 32757, 32765,
    32767, 32765, 32757, 32745, 32728, 32705, 32678, 32646,
    32609, 32567, 32521, 32469, 32412, 32351, 32285, 32213,
    32137, 32057, 31971, 31880, 31785, 31685, 31580, 31470,
    31356, 31237, 31113, 30985, 30852, 30714, 30571, 30424,
    30273, 30117, 29956, 29791, 29621, 29447, 29268, 29085,
    28898, 28706, 28510, 28310, 28105, 27896, 27683, 27466,
    27245, 27019, 26790, 26556, 26319, 26077, 25832, 25582,
    25329, 25072, 24811, 24547, 24279, 24007, 23731, 23452,
    23170, 22884, 22594, 22301, 22005, 21705, 21403, 21096,
    20787, 20475, 20159, 19841, 19519, 19195, 18868, 18537,
    18204, 17869, 17530, 17189, 16846, 16499, 16151, 15800,
    15446, 15090, 14732, 14372, 14010, 13645, 13279, 12910,
    12539, 12167, 11793, 11417, 11039, 10659, 10278, 9896,
    9512, 9126, 8739, 8351, 7962, 7571, 7179, 6786,
    6393, 5998, 5602, 5205, 4808, 4410, 4011, 3612,
    3212, 2811, 2410, 2009, 1608, 1206, 804, 402,
    0, -402, -804, -1206, -1608, -2009, -2410, -2811,
    -3212, -3612, -4011, -4410, -4808, -5205, -5602, -5998,
    -6393, -6786, -7179, -7571, -7962, -8351, -8739, -9126,
    -9512, -9896, -10278, -10659, -11039, -11417, -11793, -12167,
    -12539, -12910, -13279, -13645, -14010, -14372, -14732, -15090,
    -15446, -15800, -16151, -16499, -16846, -17189, -17530, -17869,
    -18204, -18537, -18868, -19195, -19519, -19841, -20159, -20475,
    -20787, -21096, -21403, -21705, -22005, -22301, -22594, -22884,
    -23170, -23452, -23731, -24007, -24279, -24547, -24811, -25072,
    -25329, -25582, -25832, -26077, -26319, -26556, -26790, -27019,
    -27245, -27466, -27683, -27896, -28105, -28310, -28510, -28706,
    -28898, -29085, -29268, -29447, -29621, -29791, -29956, -30117,
    -30273, -30424, -30571, -30714, -30852, -30985, -31113, -31237,
    -31356, -31470, -31580, -31685, -31785, -31880, -31971, -32057,
    -32137, -32213, -32285, -32351, -32412, -32469, -32521, -32567,
    -32609, -32646, -32678, -32705, -32728, -32745, -32757, -32765,
    -32767, -32765, -32757, -32745, -32728, -32705, -32678, -32646,
    -32609, -32567, -32521, -32469, -32412, -32351, -32285, -32213,
    -32137, -32057, -31971, -31880, -31785, -31685, -31580, -31470,
    -31356, -31237, -31113, -30985, -30852, -30714, -30571, -30424,
    -30273, -30117, -29956, -29791, -29621, -29447, -29268, -29085,
    -28898, -28706, -28510, -28310, -28105, -27896, -27683, -27466,
    -27245, -27019, -26790, -26556, -26319, -26077, -25832, -25582,
    -25329, -25072, -24811, -24547, -24279, -24007, -23731, -23452,
    -23170, -22884, -22594, -22301, -22005, -21705, -21403, -21096,
    -20787, -20475, -20159, -19841, -19519, -19195, -18868, -18537,
    -18204, -17869, -17530, -17189, -16846, -16499, -16151, -15800,
    -15446, -15090, -14732, -14372, -14010, -13645, -13279, -12910,
    -12539, -12167, -11793, -11417, -11039, -10659, -10278, -9896,
    -9512, -9126, -8739, -8351, -7962, -7571, -7179, -6786,
    -6393, -5998, -5602, -5205, -4808, -4410, -4011, -3612,
    -3212, -2811, -2410, -2009, -1608, -1206, -804, -402
};
/* 512-point full-wave Q15 sine; linear interpolation (8-bit fraction). */

static const uint16_t LADDER[128] = {
    200, 204, 207, 211, 215, 219, 223, 227,
    231, 235, 240, 244, 249, 253, 258, 263,
    267, 272, 277, 282, 287, 293, 298, 303,
    309, 315, 320, 326, 332, 338, 345, 351,
    357, 364, 370, 377, 384, 391, 398, 406,
    413, 421, 428, 436, 444, 452, 461, 469,
    478, 486, 495, 504, 513, 523, 532, 542,
    552, 562, 572, 583, 594, 604, 615, 627,
    638, 650, 662, 674, 686, 699, 712, 725,
    738, 751, 765, 779, 793, 808, 823, 838,
    853, 869, 885, 901, 917, 934, 951, 968,
    986, 1004, 1023, 1041, 1060, 1080, 1099, 1120,
    1140, 1161, 1182, 1204, 1226, 1248, 1271, 1294,
    1318, 1342, 1367, 1392, 1417, 1443, 1470, 1496,
    1524, 1552, 1580, 1609, 1638, 1668, 1699, 1730,
    1762, 1794, 1827, 1860, 1894, 1929, 1964, 2000
};
/* KNOB1 log rungs, 20.0..200.0 Hz (128 log-spaced steps; the smoothed knob
 * position lerps between rungs = the fine traversal; ratio/step = 10^(1/127)). */

static const uint32_t SEMITRIM[25] = {
    16384, 17358, 18390, 19484,
    20643, 21870, 23170, 24548,
    26008, 27554, 29193, 30929,
    32768, 34716, 36781, 38968,
    41285, 43740, 46341, 49097,
    52016, 55109, 58386, 61858,
    65536
};
/* White-key nudge factors Q15: SEMITRIM[t+12] = 2^(t/12), t = -12..+12 semitones. */

static const uint16_t TRIM[128] = {
    31828, 31842, 31857, 31871, 31886, 31900, 31915, 31929,
    31944, 31958, 31973, 31988, 32002, 32017, 32031, 32046,
    32060, 32075, 32090, 32104, 32119, 32133, 32148, 32163,
    32177, 32192, 32207, 32221, 32236, 32251, 32265, 32280,
    32295, 32309, 32324, 32339, 32353, 32368, 32383, 32398,
    32412, 32427, 32442, 32457, 32471, 32486, 32501, 32516,
    32530, 32545, 32560, 32575, 32590, 32604, 32619, 32634,
    32649, 32664, 32679, 32694, 32708, 32723, 32738, 32753,
    32768, 32783, 32798, 32813, 32828, 32843, 32858, 32872,
    32887, 32902, 32917, 32932, 32947, 32962, 32977, 32992,
    33007, 33022, 33037, 33052, 33067, 33082, 33098, 33113,
    33128, 33143, 33158, 33173, 33188, 33203, 33218, 33233,
    33248, 33264, 33279, 33294, 33309, 33324, 33339, 33354,
    33370, 33385, 33400, 33415, 33430, 33446, 33461, 33476,
    33491, 33506, 33522, 33537, 33552, 33567, 33583, 33598,
    33613, 33629, 33644, 33659, 33675, 33690, 33705, 33721
};
/* KNOB4 fine trim (SINE/IMD): +/-50 cents over the knob, Q15; index 64 = unity. */

static const uint16_t SWEEPF[256] = {
    200, 202, 204, 205, 207, 209, 211, 213,
    215, 217, 219, 221, 223, 225, 227, 229,
    231, 233, 235, 237, 240, 242, 244, 246,
    248, 251, 253, 255, 258, 260, 262, 265,
    267, 269, 272, 274, 277, 279, 282, 284,
    287, 290, 292, 295, 298, 300, 303, 306,
    309, 311, 314, 317, 320, 323, 326, 329,
    332, 335, 338, 341, 344, 347, 350, 353,
    356, 360, 363, 366, 370, 373, 376, 380,
    383, 387, 390, 394, 397, 401, 404, 408,
    412, 416, 419, 423, 427, 431, 435, 439,
    443, 447, 451, 455, 459, 463, 467, 472,
    476, 480, 485, 489, 493, 498, 502, 507,
    512, 516, 521, 526, 530, 535, 540, 545,
    550, 555, 560, 565, 570, 575, 580, 586,
    591, 596, 602, 607, 613, 618, 624, 630,
    635, 641, 647, 653, 659, 665, 671, 677,
    683, 689, 695, 702, 708, 714, 721, 727,
    734, 741, 747, 754, 761, 768, 775, 782,
    789, 796, 803, 811, 818, 825, 833, 841,
    848, 856, 864, 871, 879, 887, 895, 904,
    912, 920, 928, 937, 945, 954, 962, 971,
    980, 989, 998, 1007, 1016, 1025, 1035, 1044,
    1053, 1063, 1073, 1082, 1092, 1102, 1112, 1122,
    1132, 1143, 1153, 1163, 1174, 1185, 1195, 1206,
    1217, 1228, 1239, 1251, 1262, 1273, 1285, 1297,
    1308, 1320, 1332, 1344, 1356, 1369, 1381, 1394,
    1406, 1419, 1432, 1445, 1458, 1471, 1485, 1498,
    1512, 1525, 1539, 1553, 1567, 1582, 1596, 1610,
    1625, 1640, 1655, 1670, 1685, 1700, 1715, 1731,
    1747, 1762, 1778, 1795, 1811, 1827, 1844, 1861,
    1877, 1895, 1912, 1929, 1947, 1964, 1982, 2000
};
/* Log-sweep rungs 20.0..200.0 Hz (one decade, 256 rungs; Q8 positions lerp). */

static const uint16_t GAIN[128] = {
    130, 136, 142, 149, 155, 162, 169, 177,
    185, 193, 202, 211, 220, 230, 240, 251,
    262, 273, 285, 298, 311, 325, 340, 355,
    371, 387, 404, 422, 441, 461, 481, 503,
    525, 548, 573, 598, 625, 653, 682, 712,
    744, 777, 811, 847, 885, 924, 965, 1008,
    1053, 1100, 1149, 1200, 1253, 1309, 1367, 1428,
    1492, 1558, 1627, 1700, 1775, 1854, 1937, 2023,
    2113, 2207, 2305, 2408, 2515, 2626, 2743, 2865,
    2993, 3126, 3265, 3410, 3562, 3720, 3886, 4058,
    4239, 4427, 4624, 4830, 5045, 5269, 5503, 5748,
    6004, 6271, 6550, 6841, 7145, 7463, 7795, 8142,
    8504, 8882, 9277, 9690, 10120, 10571, 11041, 11532,
    12045, 12580, 13140, 13724, 14334, 14972, 15638, 16333,
    17060, 17818, 18611, 19439, 20303, 21206, 22149, 23134,
    24163, 25238, 26360, 27533, 28757, 30036, 31372, 32767
};
static const int16_t DBX10[128] = {
    -480, -476, -472, -469, -465, -461, -457, -454,
    -450, -446, -442, -438, -435, -431, -427, -423,
    -420, -416, -412, -408, -404, -401, -397, -393,
    -389, -386, -382, -378, -374, -370, -367, -363,
    -359, -355, -351, -348, -344, -340, -336, -333,
    -329, -325, -321, -317, -314, -310, -306, -302,
    -299, -295, -291, -287, -283, -280, -276, -272,
    -268, -265, -261, -257, -253, -249, -246, -242,
    -238, -234, -231, -227, -223, -219, -215, -212,
    -208, -204, -200, -197, -193, -189, -185, -181,
    -178, -174, -170, -166, -163, -159, -155, -151,
    -147, -144, -140, -136, -132, -129, -125, -121,
    -117, -113, -110, -106, -102, -98, -94, -91,
    -87, -83, -79, -76, -72, -68, -64, -60,
    -57, -53, -49, -45, -42, -38, -34, -30,
    -26, -23, -19, -15, -11, -8, -4, 0
};
/* KNOB2: linear-in-dB scale -48..0 dB (Q15 gain + dB x10 readout). */

static const uint16_t NBW[128] = {
    140, 145, 150, 156, 162, 167, 174, 180,
    187, 194, 201, 208, 216, 224, 232, 240,
    249, 258, 268, 278, 288, 299, 310, 321,
    333, 345, 358, 371, 384, 398, 413, 428,
    444, 460, 477, 495, 513, 531, 551, 571,
    592, 614, 636, 659, 683, 708, 734, 761,
    789, 818, 847, 878, 910, 943, 978, 1013,
    1050, 1088, 1128, 1168, 1211, 1255, 1300, 1347,
    1396, 1446, 1498, 1552, 1608, 1666, 1726, 1788,
    1852, 1918, 1987, 2058, 2131, 2207, 2286, 2367,
    2451, 2538, 2628, 2721, 2817, 2916, 3019, 3125,
    3234, 3347, 3464, 3585, 3709, 3838, 3971, 4108,
    4249, 4395, 4546, 4701, 4861, 5026, 5196, 5371,
    5552, 5738, 5929, 6126, 6329, 6538, 6752, 6973,
    7200, 7433, 7673, 7919, 8171, 8430, 8696, 8969,
    9248, 9534, 9828, 10128, 10435, 10749, 11069, 11397
};
static const uint16_t COMPN[128] = {
    150, 147, 145, 142, 139, 137, 134, 132,
    130, 127, 125, 123, 120, 118, 116, 114,
    112, 110, 108, 106, 104, 102, 100, 99,
    97, 95, 93, 92, 90, 89, 87, 85,
    84, 82, 81, 79, 78, 77, 75, 74,
    73, 71, 70, 69, 68, 66, 65, 64,
    63, 62, 61, 59, 58, 57, 56, 55,
    54, 53, 52, 51, 50, 50, 49, 48,
    47, 46, 45, 44, 44, 43, 42, 41,
    41, 40, 39, 38, 38, 37, 36, 36,
    35, 35, 34, 33, 33, 32, 32, 31,
    30, 30, 29, 29, 28, 28, 27, 27,
    26, 26, 25, 25, 24, 24, 24, 23,
    23, 22, 22, 22, 21, 21, 20, 20,
    20, 19, 19, 19, 18, 18, 18, 17,
    17, 17, 16, 16, 16, 16, 15, 15
};
static const uint16_t FCHZ[128] = {
    30, 31, 32, 33, 35, 36, 37, 39,
    40, 42, 43, 45, 46, 48, 50, 52,
    54, 56, 58, 60, 62, 64, 67, 69,
    72, 74, 77, 80, 83, 86, 89, 92,
    96, 99, 103, 107, 111, 115, 119, 123,
    128, 133, 138, 143, 148, 153, 159, 165,
    171, 177, 184, 191, 198, 205, 213, 220,
    229, 237, 246, 255, 264, 274, 284, 295,
    305, 317, 328, 341, 353, 366, 380, 394,
    408, 423, 439, 455, 472, 489, 508, 526,
    546, 566, 587, 608, 631, 654, 678, 703,
    729, 756, 784, 813, 843, 874, 907, 940,
    975, 1011, 1048, 1087, 1127, 1169, 1212, 1257,
    1303, 1351, 1401, 1453, 1506, 1562, 1620, 1679,
    1741, 1806, 1872, 1942, 2013, 2088, 2165, 2245,
    2327, 2413, 2503, 2595, 2691, 2790, 2893, 3000
};
/* KNOB4 (noise): one-pole alpha (Q15, 30 Hz..3 kHz corner) + Q4 crest compensation
 * holding the RMS target at NOISE_RMS_Q15 across the bandwidth; FCHZ = corner Hz. */

static const uint32_t NOTE_INC[128] = {
    796254, 843601, 893765, 946911,
    1003217, 1062871, 1126073, 1193033,
    1263974, 1339134, 1418763, 1503127,
    1592507, 1687203, 1787529, 1893821,
    2006434, 2125742, 2252146, 2386065,
    2527948, 2678268, 2837526, 3006254,
    3185015, 3374406, 3575058, 3787642,
    4012867, 4251485, 4504291, 4772130,
    5055896, 5356535, 5675051, 6012507,
    6370030, 6748811, 7150117, 7575285,
    8025735, 8502970, 9008582, 9544261,
    10111792, 10713070, 11350103, 12025015,
    12740059, 13497623, 14300233, 15150569,
    16051469, 17005939, 18017165, 19088521,
    20223584, 21426141, 22700205, 24050030,
    25480119, 26995246, 28600467, 30301139,
    32102938, 34011878, 36034330, 38177043,
    40447168, 42852281, 45400411, 48100060,
    50960238, 53990491, 57200933, 60602278,
    64205876, 68023757, 72068660, 76354085,
    80894335, 85704563, 90800821, 96200119,
    101920476, 107980983, 114401866, 121204555,
    128411753, 136047513, 144137319, 152708170,
    161788671, 171409126, 181601643, 192400238,
    203840952, 215961966, 228803732, 242409110,
    256823506, 272095026, 288274639, 305416341,
    323577341, 342818251, 363203285, 384800477,
    407681904, 431923931, 457607465, 484818220,
    513647012, 544190053, 576549277, 610832681,
    647154683, 685636503, 726406571, 769600953,
    815363807, 863847862, 915214929, 969636441,
    1027294024, 1088380105, 1153098554, 1221665363
};
/* USB-MIDI note -> phase increment (experimental trigger; folded into the band). */

static const uint8_t EASING[17] = {
    0, 45, 84, 118, 147, 172, 193, 210, 223, 234, 242, 247, 251, 253, 255, 255, 255
};
/* Cubic ease-out LUT (attribution row 1 curve shape, values generated offline here):
 * st_ease(t) indexes it for the rolling readout's filmstrip; monotone, no overshoot. */

static const uint8_t LAD_RUNG[6] = {
    99, 76, 61, 38, 22, 0
};
/* R4/P1b drop-ladder rungs as KNOB1 detents: 120/80/60/40/30/20 Hz landed on the
 * nearest committed ladder rung (each within 1.5% of nominal — see invariants). */

static const uint8_t ARP_PAT[14] = {
    0, 22, 38, 61, 76, 99, 115,
    127, 115, 99, 76, 61, 38, 22
};
/* P1b arpeggio figure: octave/fifth stack 20-30-40-60-80-120-160-200 Hz walked up
 * then back down (14 steps, no repeated adjacent notes on the cyclic loop) — musical
 * arpeggiation of the sweep rungs. */

static const uint8_t SPEC_POS[24] = {
    0, 6, 11, 17, 22, 28, 33, 39,
    44, 50, 55, 61, 66, 72, 77, 83,
    88, 94, 99, 105, 110, 116, 121, 127
};
/* F1 spectrum bars: 24 log-spaced bin centres across the decade, as ladder detents. */

static const uint16_t BAND_HP_A[3] = {
    186, 93, 279
};
static const uint8_t BAND_SNAP[3] = {
    52, 19, 38
};
static const uint16_t BAND_ADJ[3] = {
    4590, 4946, 5134
};
/* R3/R5 noise-band presets (enum: 0=FULL legacy, 1=WOOFER 40-200, 2=DEEP 20-60,
 * 3=XOVER 60-120 Hz). BAND_HP_A = subtraction-form high-pass alpha Q15 (companion LP,
 * v = x - lp; states provably bounded, m15() idiom keeps products int-safe);
 * BAND_SNAP = KNOB4 detent each preset snaps to; BAND_ADJ = Q12 crest-compensation
 * correction DERIVED by integer-chain simulation of the exact engine chain (the HP
 * stage breaks COMPN's closed form; nc_tgt = (COMPN[k4]*BAND_ADJ[b]+2048)>>12 holds
 * the same NOISE_RMS_Q15 level target at every band — simulated RMS gated 7700..8600). */

static const uint16_t SPEC_LOBE[10] = {
    256, 160, 160, 80, 80, 32, 32, 8, 8, 0
};
/* F1 display lobe: Q8 weight per bin-distance d=0..9 around a pure tone's spectral line
 * — an ILLUSTRATIVE resolution skirt (display convention, not a measurement): monotone
 * non-increasing, zero from d=9, invariant-gated. Disclosed on-panel as 'what we send -
 * not your room' (voice-split law; mission F1 honesty label). */

static const int16_t CEIL_DBX10[8] = {
    0, -300, -240, -180, -120, -90, -60, -30
};
static const uint16_t CEIL_Q15[8] = {
    32767, 1036, 2067, 4125, 8231, 11626, 16422, 23197
};
/* A5 MAX OUTPUT CEILING labels (x10 dB; index 0 = OFF sentinel) + clamp gains:
 * index 0 = 32767 = 'no clamp' by construction, so the resting configuration is
 * byte-identical to the frozen contract. Every step <= GAIN[127]: the ceiling can
 * only LOWER the maximum, never raise it. Invariant-gated. */

static const uint16_t HANN[256] = {
    0, 5, 20, 45, 80, 124, 179, 243,
    317, 401, 495, 598, 711, 833, 965, 1106,
    1257, 1416, 1585, 1763, 1949, 2145, 2349, 2561,
    2782, 3011, 3249, 3494, 3747, 4008, 4276, 4552,
    4834, 5124, 5421, 5724, 6034, 6350, 6672, 7000,
    7334, 7673, 8018, 8367, 8722, 9081, 9444, 9812,
    10184, 10559, 10938, 11321, 11706, 12094, 12485, 12879,
    13274, 13671, 14070, 14470, 14872, 15274, 15677, 16081,
    16484, 16888, 17291, 17694, 18096, 18497, 18897, 19295,
    19691, 20085, 20477, 20867, 21254, 21638, 22019, 22396,
    22770, 23139, 23505, 23866, 24223, 24575, 24922, 25264,
    25601, 25932, 26257, 26576, 26889, 27195, 27495, 27789,
    28075, 28354, 28626, 28891, 29148, 29397, 29638, 29871,
    30096, 30313, 30521, 30721, 30912, 31094, 31267, 31432,
    31587, 31732, 31869, 31996, 32114, 32222, 32320, 32409,
    32488, 32557, 32617, 32666, 32706, 32736, 32756, 32766,
    32766, 32756, 32736, 32706, 32666, 32617, 32557, 32488,
    32409, 32320, 32222, 32114, 31996, 31869, 31732, 31587,
    31432, 31267, 31094, 30912, 30721, 30521, 30313, 30096,
    29871, 29638, 29397, 29148, 28891, 28626, 28354, 28075,
    27789, 27495, 27195, 26889, 26576, 26257, 25932, 25601,
    25264, 24922, 24575, 24223, 23866, 23505, 23139, 22770,
    22396, 22019, 21638, 21254, 20867, 20477, 20085, 19691,
    19295, 18897, 18497, 18096, 17694, 17291, 16888, 16484,
    16081, 15677, 15274, 14872, 14470, 14070, 13671, 13274,
    12879, 12485, 12094, 11706, 11321, 10938, 10559, 10184,
    9812, 9444, 9081, 8722, 8367, 8018, 7673, 7334,
    7000, 6672, 6350, 6034, 5724, 5421, 5124, 4834,
    4552, 4276, 4008, 3747, 3494, 3249, 3011, 2782,
    2561, 2349, 2145, 1949, 1763, 1585, 1416, 1257,
    1106, 965, 833, 711, 598, 495, 401, 317,
    243, 179, 124, 80, 45, 20, 5, 0
};
/* A4 CTA-style burst shaping: Hann window Q15, EXACT zero endpoints (musical stop
 * preserved), symmetric, single midpoint peak. Invariant-gated. */

/* A4 preferred-number LF study set (x10 Hz) + the KNOB1 detent each member snaps
 * to (BAND_SNAP precedent). House STUDY set styled after CTA-2010 practice — NEVER
 * a conformance claim (R10 honesty doctrine). Landing within 1.5% asserted. */
static const uint16_t CTA_NOM[11] = {
    200, 250, 315, 400, 500, 630,
    800, 1000, 1250, 1600, 2000
};
static const uint8_t CTA_DET[11] = {
    0, 12, 25, 38, 51, 63,
    76, 89, 101, 115, 127
};

static const uint16_t SUBLOG[128] = {
    10, 10, 10, 11, 11, 11, 11, 12,
    12, 12, 12, 13, 13, 13, 13, 14,
    14, 14, 15, 15, 15, 16, 16, 16,
    17, 17, 17, 18, 18, 19, 19, 19,
    20, 20, 21, 21, 22, 22, 22, 23,
    23, 24, 24, 25, 26, 26, 27, 27,
    28, 28, 29, 30, 30, 31, 32, 32,
    33, 34, 34, 35, 36, 37, 38, 38,
    39, 40, 41, 42, 43, 44, 44, 45,
    46, 47, 48, 49, 51, 52, 53, 54,
    55, 56, 57, 59, 60, 61, 63, 64,
    65, 67, 68, 70, 71, 73, 74, 76,
    77, 79, 81, 83, 84, 86, 88, 90,
    92, 94, 96, 98, 100, 102, 104, 107,
    109, 111, 114, 116, 119, 121, 124, 126,
    129, 132, 135, 138, 141, 144, 147, 150
};
/* A7 subsonic band rungs 1.0..15.0 Hz (0.1 Hz units), log-spaced; NON-DECREASING
 * by design (0.1 Hz quantum forces merged low rungs — disclosed, count gated). */

static const int16_t TRIA[512] = {
    0, 256, 512, 768, 1024, 1280, 1536, 1792,
    2048, 2304, 2560, 2816, 3072, 3328, 3584, 3840,
    4096, 4352, 4608, 4864, 5120, 5376, 5632, 5888,
    6144, 6400, 6656, 6912, 7168, 7424, 7680, 7936,
    8192, 8448, 8704, 8960, 9216, 9472, 9728, 9984,
    10240, 10496, 10752, 11008, 11264, 11520, 11776, 12032,
    12288, 12544, 12800, 13056, 13312, 13568, 13824, 14080,
    14336, 14592, 14848, 15104, 15360, 15616, 15872, 16128,
    16384, 16639, 16895, 17151, 17407, 17663, 17919, 18175,
    18431, 18687, 18943, 19199, 19455, 19711, 19967, 20223,
    20479, 20735, 20991, 21247, 21503, 21759, 22015, 22271,
    22527, 22783, 23039, 23295, 23551, 23807, 24063, 24319,
    24575, 24831, 25087, 25343, 25599, 25855, 26111, 26367,
    26623, 26879, 27135, 27391, 27647, 27903, 28159, 28415,
    28671, 28927, 29183, 29439, 29695, 29951, 30207, 30463,
    30719, 30975, 31231, 31487, 31743, 31999, 32255, 32511,
    32767, 32511, 32255, 31999, 31743, 31487, 31231, 30975,
    30719, 30463, 30207, 29951, 29695, 29439, 29183, 28927,
    28671, 28415, 28159, 27903, 27647, 27391, 27135, 26879,
    26623, 26367, 26111, 25855, 25599, 25343, 25087, 24831,
    24575, 24319, 24063, 23807, 23551, 23295, 23039, 22783,
    22527, 22271, 22015, 21759, 21503, 21247, 20991, 20735,
    20479, 20223, 19967, 19711, 19455, 19199, 18943, 18687,
    18431, 18175, 17919, 17663, 17407, 17151, 16895, 16639,
    16384, 16128, 15872, 15616, 15360, 15104, 14848, 14592,
    14336, 14080, 13824, 13568, 13312, 13056, 12800, 12544,
    12288, 12032, 11776, 11520, 11264, 11008, 10752, 10496,
    10240, 9984, 9728, 9472, 9216, 8960, 8704, 8448,
    8192, 7936, 7680, 7424, 7168, 6912, 6656, 6400,
    6144, 5888, 5632, 5376, 5120, 4864, 4608, 4352,
    4096, 3840, 3584, 3328, 3072, 2816, 2560, 2304,
    2048, 1792, 1536, 1280, 1024, 768, 512, 256,
    0, -256, -512, -768, -1024, -1280, -1536, -1792,
    -2048, -2304, -2560, -2816, -3072, -3328, -3584, -3840,
    -4096, -4352, -4608, -4864, -5120, -5376, -5632, -5888,
    -6144, -6400, -6656, -6912, -7168, -7424, -7680, -7936,
    -8192, -8448, -8704, -8960, -9216, -9472, -9728, -9984,
    -10240, -10496, -10752, -11008, -11264, -11520, -11776, -12032,
    -12288, -12544, -12800, -13056, -13312, -13568, -13824, -14080,
    -14336, -14592, -14848, -15104, -15360, -15616, -15872, -16128,
    -16384, -16639, -16895, -17151, -17407, -17663, -17919, -18175,
    -18431, -18687, -18943, -19199, -19455, -19711, -19967, -20223,
    -20479, -20735, -20991, -21247, -21503, -21759, -22015, -22271,
    -22527, -22783, -23039, -23295, -23551, -23807, -24063, -24319,
    -24575, -24831, -25087, -25343, -25599, -25855, -26111, -26367,
    -26623, -26879, -27135, -27391, -27647, -27903, -28159, -28415,
    -28671, -28927, -29183, -29439, -29695, -29951, -30207, -30463,
    -30719, -30975, -31231, -31487, -31743, -31999, -32255, -32511,
    -32767, -32511, -32255, -31999, -31743, -31487, -31231, -30975,
    -30719, -30463, -30207, -29951, -29695, -29439, -29183, -28927,
    -28671, -28415, -28159, -27903, -27647, -27391, -27135, -26879,
    -26623, -26367, -26111, -25855, -25599, -25343, -25087, -24831,
    -24575, -24319, -24063, -23807, -23551, -23295, -23039, -22783,
    -22527, -22271, -22015, -21759, -21503, -21247, -20991, -20735,
    -20479, -20223, -19967, -19711, -19455, -19199, -18943, -18687,
    -18431, -18175, -17919, -17663, -17407, -17151, -16895, -16639,
    -16384, -16128, -15872, -15616, -15360, -15104, -14848, -14592,
    -14336, -14080, -13824, -13568, -13312, -13056, -12800, -12544,
    -12288, -12032, -11776, -11520, -11264, -11008, -10752, -10496,
    -10240, -9984, -9728, -9472, -9216, -8960, -8704, -8448,
    -8192, -7936, -7680, -7424, -7168, -6912, -6656, -6400,
    -6144, -5888, -5632, -5376, -5120, -4864, -4608, -4352,
    -4096, -3840, -3584, -3328, -3072, -2816, -2560, -2304,
    -2048, -1792, -1536, -1280, -1024, -768, -512, -256
};
/* A7 triangle wave Q15 — SIN's drift-checked twin: exact quarter peaks (+/-32767),
 * exact zero crossings, antisymmetry within +/-1 LSB. New table => generated here
 * per docs/RULES.md, never hand-written. */

static const uint32_t PHASE_Q32[361] = {
    0, 11930465, 23860929, 35791394,
    47721859, 59652324, 71582788, 83513253,
    95443718, 107374182, 119304647, 131235112,
    143165577, 155096041, 167026506, 178956971,
    190887435, 202817900, 214748365, 226678830,
    238609294, 250539759, 262470224, 274400688,
    286331153, 298261618, 310192082, 322122547,
    334053012, 345983477, 357913941, 369844406,
    381774871, 393705335, 405635800, 417566265,
    429496730, 441427194, 453357659, 465288124,
    477218588, 489149053, 501079518, 513009983,
    524940447, 536870912, 548801377, 560731841,
    572662306, 584592771, 596523236, 608453700,
    620384165, 632314630, 644245094, 656175559,
    668106024, 680036489, 691966953, 703897418,
    715827883, 727758347, 739688812, 751619277,
    763549742, 775480206, 787410671, 799341136,
    811271600, 823202065, 835132530, 847062994,
    858993459, 870923924, 882854389, 894784853,
    906715318, 918645783, 930576247, 942506712,
    954437177, 966367642, 978298106, 990228571,
    1002159036, 1014089500, 1026019965, 1037950430,
    1049880895, 1061811359, 1073741824, 1085672289,
    1097602753, 1109533218, 1121463683, 1133394148,
    1145324612, 1157255077, 1169185542, 1181116006,
    1193046471, 1204976936, 1216907401, 1228837865,
    1240768330, 1252698795, 1264629259, 1276559724,
    1288490189, 1300420654, 1312351118, 1324281583,
    1336212048, 1348142512, 1360072977, 1372003442,
    1383933906, 1395864371, 1407794836, 1419725301,
    1431655765, 1443586230, 1455516695, 1467447159,
    1479377624, 1491308089, 1503238554, 1515169018,
    1527099483, 1539029948, 1550960412, 1562890877,
    1574821342, 1586751807, 1598682271, 1610612736,
    1622543201, 1634473665, 1646404130, 1658334595,
    1670265060, 1682195524, 1694125989, 1706056454,
    1717986918, 1729917383, 1741847848, 1753778313,
    1765708777, 1777639242, 1789569707, 1801500171,
    1813430636, 1825361101, 1837291566, 1849222030,
    1861152495, 1873082960, 1885013424, 1896943889,
    1908874354, 1920804818, 1932735283, 1944665748,
    1956596213, 1968526677, 1980457142, 1992387607,
    2004318071, 2016248536, 2028179001, 2040109466,
    2052039930, 2063970395, 2075900860, 2087831324,
    2099761789, 2111692254, 2123622719, 2135553183,
    2147483648, 2159414113, 2171344577, 2183275042,
    2195205507, 2207135972, 2219066436, 2230996901,
    2242927366, 2254857830, 2266788295, 2278718760,
    2290649225, 2302579689, 2314510154, 2326440619,
    2338371083, 2350301548, 2362232013, 2374162478,
    2386092942, 2398023407, 2409953872, 2421884336,
    2433814801, 2445745266, 2457675730, 2469606195,
    2481536660, 2493467125, 2505397589, 2517328054,
    2529258519, 2541188983, 2553119448, 2565049913,
    2576980378, 2588910842, 2600841307, 2612771772,
    2624702236, 2636632701, 2648563166, 2660493631,
    2672424095, 2684354560, 2696285025, 2708215489,
    2720145954, 2732076419, 2744006884, 2755937348,
    2767867813, 2779798278, 2791728742, 2803659207,
    2815589672, 2827520137, 2839450601, 2851381066,
    2863311531, 2875241995, 2887172460, 2899102925,
    2911033390, 2922963854, 2934894319, 2946824784,
    2958755248, 2970685713, 2982616178, 2994546642,
    3006477107, 3018407572, 3030338037, 3042268501,
    3054198966, 3066129431, 3078059895, 3089990360,
    3101920825, 3113851290, 3125781754, 3137712219,
    3149642684, 3161573148, 3173503613, 3185434078,
    3197364543, 3209295007, 3221225472, 3233155937,
    3245086401, 3257016866, 3268947331, 3280877796,
    3292808260, 3304738725, 3316669190, 3328599654,
    3340530119, 3352460584, 3364391049, 3376321513,
    3388251978, 3400182443, 3412112907, 3424043372,
    3435973837, 3447904302, 3459834766, 3471765231,
    3483695696, 3495626160, 3507556625, 3519487090,
    3531417554, 3543348019, 3555278484, 3567208949,
    3579139413, 3591069878, 3603000343, 3614930807,
    3626861272, 3638791737, 3650722202, 3662652666,
    3674583131, 3686513596, 3698444060, 3710374525,
    3722304990, 3734235455, 3746165919, 3758096384,
    3770026849, 3781957313, 3793887778, 3805818243,
    3817748708, 3829679172, 3841609637, 3853540102,
    3865470566, 3877401031, 3889331496, 3901261961,
    3913192425, 3925122890, 3937053355, 3948983819,
    3960914284, 3972844749, 3984775214, 3996705678,
    4008636143, 4020566608, 4032497072, 4044427537,
    4056358002, 4068288466, 4080218931, 4092149396,
    4104079861, 4116010325, 4127940790, 4139871255,
    4151801719, 4163732184, 4175662649, 4187593114,
    4199523578, 4211454043, 4223384508, 4235314972,
    4247245437, 4259175902, 4271106367, 4283036831,
    4294967296
};
/* A3 phase-offset table: degree (0..360) -> Q32 phase units. Max drift < 1 unit
 * (< 2^-31 of a cycle); strictly monotone; endpoints pinned. Invariant-gated. */

static const uint16_t VOSS_TRIM[17] = {
    76, 84, 95, 107, 120, 134, 152, 173, 195,
    219, 251, 287, 325, 361, 408, 472, 527
};
/* A8 true-pink trim ladder: per-anchor Q8 factor on the EXISTING nc stage
 * (nc_eff = (nc*VOSS_TRIM[(k4+4)>>3]+128)>>8; T=256 reproduces the ratified
 * formula EXACTLY). SIM-DERIVED against the exact engine chain over a cached
 * canonical Voss stream (BAND_ADJ precedent: 'the model IS the oracle'); anchor
 * landings gated into the SAME 7700..8600 RMS window the white/banded paths
 * hold. Source stays in the ratified +/-32768 domain, so every existing overflow
 * proof carries over unchanged. */

static const uint16_t KM_ISO_CENT[13] = {
    160, 200, 250, 315, 400, 500, 630,
    800, 1000, 1250, 1600, 2000, 2500
};
/* Runtime band-lookup: the 13 standard ISO centres (x10 Hz), identical to
 * ISO_CENTERS_X10 in gen_tables.py. The LED active-band predicate scans THIS
 * table at UI rate (bounded integer compares, zero floats). */

static const uint8_t KM_ISO_DET[27] = {
    0, 0, 0, 0, 0, 12, 12, 25, 25, 38, 38, 51, 51, 63,
    63, 76, 76, 89, 89, 101, 101, 115, 115, 127, 127, 127, 127
};
static const uint8_t KM_ISO_BAND[27] = {
    0, 0, 0, 1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 6,
    6, 7, 7, 8, 8, 9, 9, 10, 10, 11, 11, 12, 12
};
static const uint8_t KM_CHR_DET[27] = {
    0, 0, 0, 0, 2, 5, 8, 11, 14, 18, 21, 24, 27, 30,
    33, 37, 40, 43, 46, 49, 53, 56, 59, 62, 65, 69, 72
};
/* KM_CHR_FX carries the chromatic target frequencies for the PROBE/Test mirror
 * (single source of truth lives here); the device builds its group predicate from
 * KM_GRP_LO only, so the array is marked unused-on-device rather than carried dead
 * quietly. Append-only emission: removing the marker would be a silent schema change. */
static const uint16_t KM_CHR_FX[27]__attribute__((unused)) = {
    164, 173, 184, 194, 206, 218, 231, 245, 260,
    275, 291, 309, 327, 346, 367, 389, 412, 437,
    462, 490, 519, 550, 583, 617, 654, 693, 734
};
static const uint16_t KM_GRP_LO[3] = {
    164, 327, 654
};
/* B5/B6 KEYMAP relayout tables (preference dimension, ANCHORS default keeps the
 * shipped grammar byte-identical). KM_ISO_*: the 27 keys map monotonically onto the
 * 13 standard 1/3-octave centres (idx = k*13//27; every centre covered; redundancy
 * across adjacent keys disclosed, monotonicity IS the contract). Out-of-band centres
 * (16 Hz below the floor, 250 Hz above the ceiling) land on the BAND EDGE by
 * nearest-detent -- 5 keys, invariant-counted and stated on-page. KM_CHR_*: the 27
 * keys are the 27 semitones C0..D2 (A440 reference) for room-mode hunting; the 4
 * notes below the 20.0 Hz floor clamp to it (invariant-counted, disclosed). All
 * snap through the glide-mediated KN[0]/P[0] channel the anchors use (C5).
 * KM_GRP_LO: octave-group thresholds for the LED active-band glow predicate.
 * Every landing within one ladder rung of nominal; gates in invariants(). */

static const uint8_t ACTRIM_Q8[20] = {
    10, 29, 48, 67, 84, 100, 115, 128, 140, 151,
    161, 170, 178, 185, 191, 197, 202, 206, 210, 213
};
/* B4 <20 Hz AC-coupling compensation shelf, Q8 factors per 10-x10Hz bucket:
 * first-order high-pass MODEL (fc = 13.0 Hz, typical small-signal coupling corner),
 * AMPLITUDE domain (the estimate is voltage-like: sqrt of the power ratio), normalised
 * toward unity at the band ceiling. Monotone, bounded <=256. REACHABILITY disclosed:
 * consulted only when fx < 20.0 Hz, and the only sub-floor source is the A7 SUBLOG
 * ladder (top rung 15.0 Hz) -> buckets 0..14 are the live range (top ~191/256 = -2.4 dB
 * at 15 Hz, self-consistent with the corner model); 15..19 are monotone reserves.
 * The owner's real chain may differ: the row is a TOGGLE and the page says ESTIMATE,
 * never measurement. Approximation honesty per mission; mirror-proved in-suite. */

static const uint32_t CHIRP_INC[200] = {
    1957570, 1977048, 2006266, 2025744,
    2054961, 2074440, 2103657, 2123136,
    2152353, 2171831, 2201049, 2220527,
    2249745, 2278962, 2298440, 2327658,
    2356875, 2386093, 2405571, 2434789,
    2464006, 2493224, 2522441, 2551658,
    2580876, 2610093, 2639311, 2668528,
    2707485, 2736702, 2765920, 2795137,
    2834094, 2863311, 2902268, 2931486,
    2960703, 2999660, 3038616, 3067834,
    3106790, 3145747, 3174964, 3213921,
    3252878, 3291834, 3330791, 3369748,
    3408704, 3447661, 3486617, 3525574,
    3564531, 3603487, 3652183, 3691140,
    3730096, 3778792, 3817749, 3866445,
    3905401, 3954097, 4002793, 4041749,
    4090445, 4139141, 4187837, 4236532,
    4285228, 4333924, 4382620, 4441055,
    4489751, 4538446, 4596881, 4645577,
    4704012, 4752708, 4811143, 4859838,
    4918273, 4976708, 5035143, 5093578,
    5152013, 5210448, 5268883, 5337057,
    5395492, 5453927, 5522101, 5580536,
    5648710, 5716884, 5785058, 5853232,
    5911667, 5989581, 6057755, 6125929,
    6194103, 6262277, 6340190, 6408364,
    6486278, 6564191, 6642104, 6710278,
    6788191, 6875844, 6953757, 7031670,
    7109584, 7197236, 7275149, 7362802,
    7450454, 7538106, 7625759, 7713411,
    7801064, 7888716, 7976368, 8073760,
    8171152, 8258804, 8356196, 8453587,
    8550979, 8648370, 8755501, 8852893,
    8950284, 9057415, 9164546, 9271676,
    9378807, 9485938, 9593068, 9709938,
    9817069, 9933939, 10050809, 10167679,
    10284549, 10401418, 10518288, 10644897,
    10761767, 10888376, 11014985, 11141594,
    11277942, 11404551, 11531161, 11667509,
    11803857, 11940205, 12076553, 12222641,
    12358989, 12505076, 12651163, 12797251,
    12943338, 13089426, 13245252, 13401079,
    13556905, 13712732, 13868558, 14034124,
    14189950, 14355516, 14521081, 14686647,
    14861952, 15037257, 15202822, 15387866,
    15563171, 15738476, 15923520, 16108564,
    16293608, 16488391, 16673435, 16868218,
    17063001, 17257784, 17462307, 17666829,
    17871351, 18075874, 18280396, 18494657,
    18708919, 18923180, 19147181, 19371181
};
/* B3 REW-style exponential-sine-sweep schedule (feat/subtest-bwave part 2):
 * ONE decade 20.0 -> 200.0 Hz in CHIRP_NSEG equal-dwell segments; each entry is the
 * Q32 phase increment of the segment's GEOMETRIC-CENTRE frequency (x10 Hz units via
 * INC_X10_Q7). Piecewise-constant-per-segment is the integer-honest approximation of
 * the continuous log law -- no runtime pow/log (house law). Stair error bounded by
 * sqrt(rho)-1 = 0.577% at the centre choice (gated in invariants(); disclosed on-
 * page and to the probe). Total length CHIRP_TOTAL samples = exactly 4.0000 s at FS.
 * The engine walks this table on the R leg ONLY while the tool is armed; the L leg
 * is untouched BY CONSTRUCTION (probe proves bitwise identity, never assumes it).
 * CHIRP_FX carries the same centres in x10 Hz as the PROBE's float-oracle witness
 * (single source of truth lives here); unused-on-device is DISCLOSED, not silent. */

static const uint16_t CHIRP_FX[200]__attribute__((unused)) = {
    201, 203, 206, 208, 211, 213, 216, 218,
    221, 223, 226, 228, 231, 234, 236, 239,
    242, 245, 247, 250, 253, 256, 259, 262,
    265, 268, 271, 274, 278, 281, 284, 287,
    291, 294, 298, 301, 304, 308, 312, 315,
    319, 323, 326, 330, 334, 338, 342, 346,
    350, 354, 358, 362, 366, 370, 375, 379,
    383, 388, 392, 397, 401, 406, 411, 415,
    420, 425, 430, 435, 440, 445, 450, 456,
    461, 466, 472, 477, 483, 488, 494, 499,
    505, 511, 517, 523, 529, 535, 541, 548,
    554, 560, 567, 573, 580, 587, 594, 601,
    607, 615, 622, 629, 636, 643, 651, 658,
    666, 674, 682, 689, 697, 706, 714, 722,
    730, 739, 747, 756, 765, 774, 783, 792,
    801, 810, 819, 829, 839, 848, 858, 868,
    878, 888, 899, 909, 919, 930, 941, 952,
    963, 974, 985, 997, 1008, 1020, 1032, 1044,
    1056, 1068, 1080, 1093, 1105, 1118, 1131, 1144,
    1158, 1171, 1184, 1198, 1212, 1226, 1240, 1255,
    1269, 1284, 1299, 1314, 1329, 1344, 1360, 1376,
    1392, 1408, 1424, 1441, 1457, 1474, 1491, 1508,
    1526, 1544, 1561, 1580, 1598, 1616, 1635, 1654,
    1673, 1693, 1712, 1732, 1752, 1772, 1793, 1814,
    1835, 1856, 1877, 1899, 1921, 1943, 1966, 1989
};

static const int32_t XOV_LP_Q30[180] = {
    8669, 17338, 8669, -2135279807, 1061572659,
    1073741824, 0, 0, 0, 0,
    19450, 38901, 19450, -2129203795, 1055539772,
    1073741824, 0, 0, 0, 0,
    43578, 87156, 43578, -2120121889, 1046554377,
    1073741824, 0, 0, 0, 0,
    77146, 154292, 77146, -2111078226, 1037644985,
    1073741824, 0, 0, 0, 0,
    136381, 272763, 136381, -2099078940, 1025882642,
    1073741824, 0, 0, 0, 0,
    211910, 423821, 211910, -2087146312, 1014252130,
    1073741824, 0, 0, 0, 0,
    8683, 17367, 8683, -2138829710, 1065122620,
    8683, 17367, 8683, -2138829710, 1065122620,
    19499, 38997, 19499, -2134502827, 1060838998,
    19499, 38997, 19499, -2134502827, 1060838998,
    43740, 87481, 43740, -2128012708, 1054445845,
    43740, 87481, 43740, -2128012708, 1054445845,
    77527, 155055, 77527, -2121522935, 1048091221,
    77527, 155055, 77527, -2121522935, 1048091221,
    137278, 274555, 137278, -2112870635, 1039677921,
    137278, 274555, 137278, -2112870635, 1039677921,
    213644, 427288, 213644, -2104219405, 1031332157,
    213644, 427288, 213644, -2104219405, 1031332157,
    8683, 17367, 8683, -2138829710, 1065122620,
    1073741824, 0, 0, 0, 0,
    19499, 38997, 19499, -2134502827, 1060838998,
    1073741824, 0, 0, 0, 0,
    43740, 87481, 43740, -2128012708, 1054445845,
    1073741824, 0, 0, 0, 0,
    77527, 155055, 77527, -2121522935, 1048091221,
    1073741824, 0, 0, 0, 0,
    137278, 274555, 137278, -2112870635, 1039677921,
    1073741824, 0, 0, 0, 0,
    213644, 427288, 213644, -2104219405, 1031332157,
    1073741824, 0, 0, 0, 0
};
/* A9 XOV crossover bank (feat/subtest-bwave part 2): COMMITTED OFFLINE -- designed here (RBJ cookbook, float host math ONLY at design time), quantised to int32 Q30, then simulated SAMPLE-EXACTLY in integer arithmetic (xov_sim = the very DIRECT-FORM-I recursion this engine walks) against a float oracle. NO runtime float coefficient guessing (house law). Layout: family-major, corner-minor, fixed MAX-segment stride -- index ((fi*XOV_NCORN+ci)* XOV_NSECMAX+k)*5+j gives b0,b1,b2,a1,a2 of section k for family fi at corner ci; unused section slots carry the EXACT IDENTITY (b0=2^Q30, rest 0 => y=x), so a mis-index degrades to passthrough, never silence. Families: LR12 (one critically-damped Q=0.5 section == two cascaded first-order stages, 12 dB/oct), LR24 (two cascaded Butterworth sections, 24 dB/oct), BW12 (one Butterworth section, power-complementary comparator; its voltage sum is deliberately NOT flat -- disclosed, never hidden). Corner semantics: leg gain at the corner = Q^nseg (-6.02 dB both LR families / -3.01 dB BW12); quantisation fidelity and corner shift gated in xov_gates(). Complementarity laws ratified per family: LR = signed voltage-sum flatness (best sigma measured per corner, consistency across all six corners gated; winners disclosed as evidence), BW12 = power sum |LP|^2+|HP|^2 = 1. Signal domain: true-amplitude int samples; products fit int64 with margin (gated bounded over burst+impulse drives on the whole committed grid). */

static const int32_t XOV_HP_Q30[180] = {
    1067648573, -2135297145, 1067648573, -2135279807, 1061572659,
    1073741824, 0, 0, 0, 0,
    1064621348, -2129242696, 1064621348, -2129203795, 1055539772,
    1073741824, 0, 0, 0, 0,
    1060104523, -2120209045, 1060104523, -2120121889, 1046554377,
    1073741824, 0, 0, 0, 0,
    1055616259, -2111232518, 1055616259, -2111078226, 1037644985,
    1073741824, 0, 0, 0, 0,
    1049675852, -2099351703, 1049675852, -2099078940, 1025882642,
    1073741824, 0, 0, 0, 0,
    1043785066, -2087570133, 1043785066, -2087146312, 1014252130,
    1073741824, 0, 0, 0, 0,
    1069423538, -2138847077, 1069423538, -2138829710, 1065122620,
    1069423538, -2138847077, 1069423538, -2138829710, 1065122620,
    1067270912, -2134541825, 1067270912, -2134502827, 1060838998,
    1067270912, -2134541825, 1067270912, -2134502827, 1060838998,
    1064050094, -2128100189, 1064050094, -2128012708, 1054445845,
    1064050094, -2128100189, 1064050094, -2128012708, 1054445845,
    1060838995, -2121677990, 1060838995, -2121522935, 1048091221,
    1060838995, -2121677990, 1060838995, -2121522935, 1048091221,
    1056572595, -2113145190, 1056572595, -2112870635, 1039677921,
    1056572595, -2113145190, 1056572595, -2112870635, 1039677921,
    1052323346, -2104646693, 1052323346, -2104219405, 1031332157,
    1052323346, -2104646693, 1052323346, -2104219405, 1031332157,
    1069423538, -2138847077, 1069423538, -2138829710, 1065122620,
    1073741824, 0, 0, 0, 0,
    1067270912, -2134541825, 1067270912, -2134502827, 1060838998,
    1073741824, 0, 0, 0, 0,
    1064050094, -2128100189, 1064050094, -2128012708, 1054445845,
    1073741824, 0, 0, 0, 0,
    1060838995, -2121677990, 1060838995, -2121522935, 1048091221,
    1073741824, 0, 0, 0, 0,
    1056572595, -2113145190, 1056572595, -2112870635, 1039677921,
    1073741824, 0, 0, 0, 0,
    1052323346, -2104646693, 1052323346, -2104219405, 1031332157,
    1073741824, 0, 0, 0, 0
};
/* R-leg highpass chains -- same layout/semantics as XOV_LP_Q30 above. */

static const uint16_t XOV_CNR_X10[6] = {
    400, 600, 900, 1200, 1600, 2000
};
/* Committed corner grid, 0.1 Hz units: 40.0 / 60.0 / 90.0 / 120.0 / 160.0 / 200.0 Hz -- the sweepable span mandated by the mission. */

#define CHIRP_NSEG 200u       /* B3: committed segment count */
#define CHIRP_DWELL 882u     /* B3: samples per segment */
#define CHIRP_TOTAL 176400u     /* B3: = 4.0000 s * FS EXACTLY (no remainder) */
#define FX_LO 200u            /* band floor: 20.0 Hz in 0.1 Hz units */
#define FX_HI 2000u            /* band ceiling: 200.0 Hz */
#define INC_X10_Q7 1246612u    /* f_x10 * 2^32/(10*FS); rel. err 1.42e-07 */
#define INC_MIN 1947831u          /* phase increment of 20.0 Hz */
#define INC_MAX 19478312u          /* phase increment of 200.0 Hz */
#define DISP_INV 27563u        /* f_x10 = (inc*DISP_INV + 1<<27) >> 28 */
#define DISP_SHIFT 28
#define F2_INC 681740841u            /* 7000 Hz phase increment (IMD probe) */
#define IMD_A1_Q15 26214u    /* 4:1 amplitude ratio low:high */
#define IMD_A2_Q15 6553u
#define NOISE_SEED 2654435769u    /* fixed: reproducible host renders */
#define NOISE_RMS_Q15 8192              /* RMS target pre-gain (crest headroom) */
#define XOV_NFAM 3u            /* A9: families in the committed bank */
#define XOV_NCORN 6u           /* A9: corners per family */
#define XOV_NSECMAX 2u          /* A9: max biquad sections per family (stride) */
#define XOV_QSHIFT 30              /* A9: coefficient quantisation shift (Q30) */
#define XOV_SHIFTS 12               /* A9: state-domain guard bits (bootstrap headroom) */
/* === END GENERATED TABLES === */

/* A4 rest-interval ladder (hand-written scalars, DISCLOSED placement: these live OUTSIDE
 * the generated-tables block on purpose -- five literals with an exact derivation do not
 * earn a gen_tables family (scalar-constant precedent: A6's ST_ROOM_LO/HI/STEP)). They
 * ride here because the engine consumes them at packet boundaries and the neighbours
 * above are the ratified protection/noise constants.
 * Derivation (mirrored byte-for-byte in test_adopt_features.A4CtaBursts::
 * test_rest_ladder_exact): milliseconds 0 / 100 / 200 / 400 / 800; samples =
 * ms * 44100 / 1000 = ms * 441 / 10, and every member divides cleanly (integer-exact,
 * no rounding anywhere): 0 / 4410 / 8820 / 17640 / 35280.
 * Semantics: idx 0 = packets BACK-TO-BACK -- the Hann endpoints are EXACT zero
 * (HANN[0] == HANN[255] == 0, invariant-gated at generation), so the seam between
 * neighbouring packets is silent BY CONSTRUCTION, never a click; idx 1..4 insert true
 * silence (g_pat == 0 => m15(_, 0) == 0 exact => bit-exact zero renders, which is what
 * adopt_probes --suite a4 measures with strict-zero runs). */
static const uint32_t CTA_REST_MS[5] = {0, 100, 200, 400, 800};
static const uint32_t CTA_REST_N[5]  = {0, 4410, 8820, 17640, 35280};

/* B3 hand-written engine scalar, DISCLOSED placement (outside the generated-tables block,
   CTA_REST precedent): policy constant, not derived data. REW_XFADE is the R-leg
   crossfade length in SAMPLES (~23.2 ms at FS=44100): the Q10 position multiplied by
   32 is the EXACT Q15 blend weight (1024*32 = 32768), so no division ever touches the
   sample path (house integer law). Both directions use the SAME ramp: arm fades the
   chirp IN over the programme, completion/disarm fades it OUT to exact zero-weight --
   click-free by construction at both edges, with NO shared-envelope dip (the L leg is
   untouched byte-for-byte; probes_b3 witnesses that as array_equal, never assumes). */
#define REW_XFADE 1024u


/* ---- A3 delay-line pool: 4096 int16 = 8192 B static (.bss), disclosed against the
 * ~300 KB pool headroom (TECHNICAL.md §19). Power-of-two SIZE by design: mask indexing
 * keeps the ISR path division-free (house integer law), and 4096 > 2205 (the 50 ms
 * ceiling at 44.1 kHz) with room to spare. WHY STATIC AND NOT ag_pool: the v0.4 pool ring
 * is deliberately NOT adopted this wave (R1 pin deferral; §17.3 slstep equivalence carries
 * C5) -- a fixed .bss array is the honest smallest allocation-free footprint. */
#define A3_DLINE_N 4096u
#define A3_DLINE_M (A3_DLINE_N - 1u)
static int16_t a3_dline[A3_DLINE_N];

/* ---- engine state (ISR-private; the published volatiles above are the interface) */
typedef struct {
    uint32_t ph, ph2;               /* oscillators: main tone (+ 7 kHz IMD partner) */
    uint32_t inc, inc_tgt;          /* glided phase increment of the main tone */
    int32_t g_lvl, g_lvl_tgt;       /* KNOB2 gain, Q15, per-sample glide (C5) */
    int32_t g_run;                  /* run envelope Q15: attack / release / dip / HOME */
    int32_t g_pat;                  /* pattern envelope Q15: sweep fades, burst shaping */
    int32_t na, na_tgt;             /* noise one-pole alpha Q15, slewed (C5 strict) */
    int32_t nc, nc_tgt;             /* noise crest compensation Q4, slewed (C5 strict) */
    /* ---- P1 wave engine state (masterplan R1/R3/R5; all changes glide-mediated, C5) ---- */
    int32_t pol_g, pol_tgt;         /* R1 polarity crossfade gain Q15: rests at +32768 (m15 identity:
                                       m15(v,32768) == v exactly => the uninverted path is BYTE-IDENTICAL
                                       to the frozen contract by construction, not by luck); flips glide
                                       +32768 <-> -32768 through zero (short crossfade, no mid-cycle step) */
    uint8_t pink;                   /* A8 true-pink mode latched 0/1 (mailbox flg_pink, SAME
                                       dip-gated doctrine; zone_reset is the single latch point) */
    uint32_t vrng;                  /* A8 Voss source rng state (xorshift, seeded deterministically
                                       at zone_reset -- NOT shared with e->rng: the white path must
                                       stay byte-identical when pink is OFF, and mode flips never
                                       cross-contaminate either state) */
    uint16_t vsrc[16];              /* A8 the 16 random-walk sources, signed int16 domain */
    uint16_t vcnt, vprev;           /* A8 counter + previous counter (toggle-correct refresh:
                                       only CHANGED bits re-randomise their source) */
    int32_t vtot;                   /* A8 incremental running sum (|vsrc| <= 32768 x 16 => |vtot|
                                       <= 524288; x = vtot>>4 lands in +/-32768 EXACTLY like white) */
    uint16_t trim_q8;               /* A8 the solved per-anchor VOSS_TRIM factor latched at block
                                       rate: nc_eff = (nc*trim_q8+128)>>8, T=256 => nc EXACTLY
                                       (parity by construction; bounds proved at the use site) */
    uint8_t sub;                    /* A7 subsonic mode latched 0/1 (mailbox flg_sub, SAME
                                       dip-gated consume doctrine; SESSION-ONLY -- the flags
                                       byte is schema-saturated and a damage-risk mode must
                                       never auto-restore after power loss) */
    uint8_t tri;                    /* A7 triangle-wave latch 0/1 (mailbox flg_tri, same
                                       doctrine; sine remains the ratified default) */
    uint8_t cta;                    /* A4 CTA-style packet family: 0 = OFF (the ratified
                                       traditional counted burst OR the A2 pulse train,
                                       byte-identical paths) .. 11 = preset member index
                                       (mailbox flg_cta, SAME dip-gated doctrine; SESSION-
                                       ONLY -- flags byte saturated, boot comes back on the
                                       traditional voice) */
    uint8_t rest_idx;               /* A4 rest-ladder index 0..4 (mailbox flg_rest, clamped
                                       at the latch belt-and-braces) */
    uint32_t hann_q, hann_step;     /* A4 Hann window word: Q16 progress through HANN[256]
                                       and its per-sample increment (both re-derived ONCE
                                       per packet boundary from the live increment -- two
                                       u64 divisions per ~330 ms worst case, bounded,
                                       disclosed; same cost class as sweep_nsamples'
                                       per-block mul+div already in production) */
    uint32_t ph_off_q32;            /* A3 the latched degree offset as a Q32 phase word
                                       (PHASE_Q32[deg]); NO glide by design -- a phase step
                                       mid-cycle IS a click risk, so the dip doctrine owns
                                       it: changes land at the envelope zero, then snap.
                                       (C5 governs CONTINUOUS parameters; quantised setup
                                       seats ride the latch, precedent: rest_idx/band.) */
    uint16_t ph_deg_l;              /* A3 the latched degree seat (0..360) -- ONE TRUTH for
                                       the consumption comparison (never invert the Q32
                                       word to compare; honest integer state) */
    uint16_t dly_n;                 /* A3 integer delay on the R leg, in SAMPLES (0..2205;
                                       50 ms ceiling, ring headroom to boot) */
    uint16_t dline_wr;              /* A3 write cursor into the power-of-two ring */
    uint32_t dline_filled;          /* A3 samples written since the last zone_reset -- gates
                                       the warm-up: a delay longer than the fill outputs
                                       TRUE SILENCE (an empty line cannot echo), never
                                       stale audio from before the latch */
    uint8_t ph_on;                  /* A3 tool latch 0/1 (mailbox flg_ph_arm, SAME dip-gated
                                       doctrine; boot default 0 => frozen-contract path) */
    uint8_t rew_on;                 /* B3: REW chirp source engaged 0/1 (mailbox flg_rew_arm
                                       aux 11). ONE-SHOT: CHIRP_TOTAL samples consumed =>
                                       rew_done=1 and the source releases back to the
                                       transparent twin. Deliberately NOT dip-gated like
                                       ph_on: the chirp crossfades the R leg locally over
                                       REW_XFADE samples (see the sample path), so arm and
                                       disarm need NO shared-envelope excursion -- the L
                                       leg stays BYTE-EXACT through every edge, which is
                                       the premise of the mission's bitwise-identity
                                       witness. Disclosed deviation, mirror-tested. */
    uint8_t rew_done;               /* B3: one-shot completed latch (the mailbox falling to
                                       0 clears it: toggle off/on re-arms) */
    uint16_t rew_xf;                /* B3: R-leg crossfade position Q10, 0..REW_XFADE
                                       (0 = programme only, REW_XFADE = chirp only;
                                       position*32 is the EXACT Q15 weight) */
    uint32_t rew_ph;                /* B3: chirp phase accumulator (Q32, u32 wrap = phase
                                       wrap; reset to 0 at every arm edge => deterministic
                                       from-sample-0 sweep) */
    uint16_t rew_seg;               /* B3: current schedule segment 0..CHIRP_NSEG-1 */
    uint16_t rew_n;                 /* B3: samples consumed in the current segment */
    /* ---- A9 XOV crossover sandbox (latched at the envelope zero like every
     * shaping parameter -- C5/P4 doctrine; session-only, no persistence) ---- */
    uint8_t xov_on;                  /* 0/1: chains engaged (mailbox flg_xov_arm) */
    uint8_t xov_fam;                 /* family index 0..2 (LR12/LR24/BW12) */
    uint8_t xov_cnr;                 /* corner grid index 0..5 (40..200 Hz) */
    int32_t xst[2][2][4];            /* biquad states {x1,x2,y1,y2} per path; dim 2
                                        MUST equal the emitted XOV_NSECMAX (mirror-tested) */
    uint32_t pkt_len;               /* A4 packet length in samples (= 13 half-cycles =
                                       6.5 cycles; 0 = lazy-init pending, set on the first
                                       packet sample so the derivation ALWAYS sees the
                                       freshest increment) */
    uint8_t pulse;                  /* A2 pulse-train mode latched 0/1 (mailbox flg_pulse, SAME
                                       dip-gated consume doctrine as band: zone_reset is the single
                                       latch point on every envelope-zero path -- trigger, silent
                                       zone swap, dip completion) */
    uint8_t band;                   /* R3/R5 noise band preset latched 0..3 (mailbox flg_band, dip-gated:
                                       the swap lands ONLY at envelope-zero moments — zone_reset syncs
                                       it from the mailbox and clears nhp; running engines dip through,
                                       stopped ones land silently, in-flight transients defer) */
    int32_t nhp;                    /* band high-pass companion-LP state (subtraction form: v = x - nhp) */
    int32_t nahp, nahp_tgt;         /* band high-pass alpha Q15, slewed (C5 strict); 0 = FULL bypass */
    int32_t ks[NP];                 /* knobs, smoothed Q16 (block rate) */
    uint8_t st;                     /* ST_* */
    uint8_t zone, zone_next;        /* current pattern, pattern the dip is headed for */
    int8_t trim;                    /* key nudge trim, SIGNED semitones (-12..+12): zero-init is
                                       neutral, so a cold boot is on-pitch by construction */
    uint8_t mf_act, ml_act;         /* MIDI pitch / level overrides active (ISR-owned, set on
                                       event drain — every ISR-visible change stays event-mediated) */
    uint32_t sw_pos, sw_err, sw_den, sw_n, sw_top;  /* sweep: Bresenham position (Q8 of a
                                            decade), error accumulator, period in samples,
                                            samples since trigger, sample index of the top */
    uint32_t bu_wraps, bu_n, bu_tgt; /* burst: completed cycles, envelope samples, cycle target */
    uint8_t bu_ph;                  /* burst envelope phase: 0 rise, 1 hold, 2 fall */
    uint32_t hm_q8, hm_step;        /* HOME fade: Q15-envelope x256 accumulator + per-sample step */
    uint32_t dip_q8, dip_step;      /* pattern-swap dip: same machinery, 8 ms each way */
    uint32_t rng;                   /* noise PRNG state (xorshift32) */
    int32_t ny;                     /* noise filter state */
} eng_t;
static eng_t E;

#define ST_STOP 0u
#define ST_RUN 1u
#define ST_DIPO 2u
#define ST_DIPI 3u
#define ST_HOME 4u
#define ST_REL 5u
#define ST_FRZ 6u                   /* A1 freeze-on-rattle: the sweep trajectory clock
                                       parks mid-climb while the phase clock keeps the
                                       tone ringing at the EXACT held frequency. Entered
                                       only from ST_RUN in Z_SWEEP (PLAY press); left by
                                       PLAY (resume), HOME (fade -- global law), a zone
                                       change (dip-through lands ST_RUN), or a MIDI
                                       retrigger (dip-to-self). States are compared by ==
                                       and published through pub_state bits, so appending
                                       the value is append-safe. */

#define ATK_STEP 74                        /* 32768/441: the re-entry ramp reaches full in ~10 ms
                                              (P3 floor is 2 ms; TWOOP's attack constant, reused) */
#define REL_STEP 25                        /* the stop release: 32768/25 = 1311 samples = ~30 ms to exact 0 */
#define FI_STEP 25                         /* sweep fade-in step: ~30 ms (1311 samples) */
#define FO_STEP 9                          /* sweep fade-out step: ~83 ms (3641 samples) */
#define B_RISE 249                         /* burst envelope rise: 32768/249 = 132 samples = ~3 ms */
#define B_FALL 75                          /* burst envelope fall: 32768/75 = 437 samples = ~10 ms */
#define HM_LEN (800u * 44100u / 1000u)     /* HOME: 800 ms linear fade to exact zero */
/* A2 pulse-train constants (all integers, ISR-safe, no runtime division):
 *   period  29400 samples = 44100/1.5 EXACTLY -> 1.500 Hz, the middle of the owner's
 *           1-2 Hz spec (bounds proven: FS/2 < 29400 < FS).
 *   rise    step 149/sample: 32768/149 = 219.9 -> ~220 samples ~= 4.98 ms (FAST).
 *   decay   step 2/sample:   32768/2 = 16384 samples = 371.5 ms (SLOW), and 32768 is
 *           EVEN so the descent lands on EXACT zero (P4 landing doctrine, no remainder).
 *   rest    period - (rise+decay) ~= 12796 samples ~= 290 ms of true silence between
 *           thumps; the phase snap to 0-rising happens INSIDE the rest (g_pat == 0),
 *           i.e. at the envelope zero -> inaudible by construction (P2), and every
 *           pulse therefore BEGINS with its first half-cycle POSITIVE: the absolute
 *           polarity reference, repeated (R1 companion -- README musician language).
 *   Overflow audit: g_pat bounded [0,32768] by the clamps below; bu_n bounded by the
 *   period compare; no new products anywhere in the path. */
#define PP_RISE_STEP 149u
#define PP_FALL_STEP 2u
#define PP_PERIOD 29400u
#define DIP_LEN (8u * 44100u / 1000u)      /* pattern-swap dip: 8 ms each way */
#define INC_SLEW 12                        /* increment glide: >>12 => 4096 units/sample; a full-band
                                              jump ports over in ~130 ms, one rung in ~2 ms. Snap
                                              threshold = one slew step => residual < 4096 inc-units
                                              = < 0.042 Hz, below the 0.1 Hz display quantum */
#define LVL_SLEW 9                         /* gain glide: >>9 => tau ~11.6 ms; max 64 LSB/sample,
                                              far below the JUMP detection floor — knob steps cannot click */
#define COEF_SLEW 6                        /* noise coefficient slew: tau ~1.2 ms */
#define POL_SLEW 9                         /* R1 polarity crossfade slew: tau ~11.6 ms. First glide
                                              step is the largest: 65536>>9 = 128 LSB of gain per
                                              sample, so the gain-induced output excursion is bounded
                                              by |v|*128/32768 = |v|/256 <= 128 LSB at full scale —
                                              a QUARTER of the 512-LSB JUMP detection floor, and the
                                              gain itself is continuous (no mid-cycle sign step ever
                                              exists). Mirror-proved in the suites. */
#define SIL 2                              /* glide snap threshold: below this the value settles exactly */

#ifdef SUBTEST_TRACE
/* Host-only diagnostic harness (never compiled into a device or release build):
 * dumps engine state at events, state changes, and the head of each rendered half.
 * Build with: cc ... -DDINGTY_HOST -DSUBTEST_TRACE (see apps/subtest/README.md). */
#include <stdio.h>
static void tr_dump(const eng_t *e, const char *why)
{
    fprintf(stderr, "[tr %s] st=%u zone=%u trim=%d mf=%u ml=%u kn=[%d,%d,%d,%d] "
                    "inc=%u tgt=%u gp=%d gr=%d gl=%d na=%d nc=%d "
                    "sw=%u/%u/%u bu=%u/%u dip=%u/%u hm=%u rng=%08x ny=%d ph=%u ph2=%u "
                    "pol=%d bd=%u nhp=%d nah=%d\n",
            why, e->st, e->zone, e->trim, e->mf_act, e->ml_act,
            (int)(e->ks[0] >> 16), (int)(e->ks[1] >> 16), (int)(e->ks[2] >> 16), (int)(e->ks[3] >> 16),
            e->inc, e->inc_tgt, e->g_pat, e->g_run, e->g_lvl, e->na, e->nc,
            e->sw_pos, e->sw_den, e->sw_n, e->bu_wraps, e->bu_tgt,
            e->dip_q8, e->dip_step, e->hm_q8,
            e->rng, e->ny, e->ph, e->ph2,
            e->pol_g, e->band, e->nhp, e->nahp);
}
#endif

static int32_t sat16i(int32_t x) { return x > 32767 ? 32767 : x < -32767 ? -32767 : x; }
static int16_t sat16(int32_t x) { return (int16_t)sat16i(x); }

/* the sine: 512-point Q15 table, linear interpolation with an 8-bit fraction.
 * Adjacent-table deltas are slope-limited (~402 max), so the interpolated value
 * stays bounded by the table range: no clamp needed, and the whole per-sample
 * path is 32-bit (no mul64 anywhere near the halfword loads — erratum-aware). */
static int32_t sst_sin(uint32_t ph)
{
    uint32_t i = ph >> 23, f = (ph >> 15) & 255u;
    int32_t a = SIN[i], b = SIN[(i + 1u) & 511u];
    return a + (((b - a) * (int32_t)f) >> 8);
}

/* Q15 multiply; operands proven <= 32768 in magnitude at every call site, so the
 * product fits int32 (2^30). The int64 intermediate is the house TWOOP idiom —
 * cheap insurance on a 32-bit core, still integer-only per docs/RULES.md. */
static int32_t m15(int32_t a, int32_t b) { return (int32_t)(((int64_t)a * (int32_t)b) >> 15); }

/* Minimum-step slew rule — a measured necessity, not style: an integer right shift
 * truncates to ZERO once |error| < 2^shift, freezing any glide forever. The first
 * host render caught the master-gain stalled 511 LSB short of its target (and the
 * knob smoother landing one detent low, so the documented defaults never actually
 * played). A +/-1 floor step keeps convergence monotone into the snap window
 * (|d| < SIL snaps exact), which is what makes the click-free parameter plane of
 * AUDIO-GUARANTEE C5 actually terminate instead of asymptoting past audibility. */
static int32_t slstep(int32_t d, int32_t sh)
{
    int32_t st = d >> sh;
    if (st == 0 && d != 0) st = (d > 0) ? 1 : -1;
    return st;
}

/* ---- the contextual maps of KNOB4 ---- */
static uint32_t k4_settled(const eng_t *e)      /* the settled knob position, 0..127 */
{
    int32_t v = e->ks[3] >> 16;
    return (uint32_t)(v < 0 ? 0 : v > 127 ? 127 : v);
}
static uint32_t sweep_d127(uint32_t k4) { return 2422u - 18u * k4; }   /* duration x127 seconds:
                                             mid-knob = 1270/127 = 10.000 s exactly (masterplan default);
                                             ends of the knob: 19.07 s .. 1.07 s */
static uint32_t sweep_nsamples(uint32_t d127) { return (d127 * 44100u + 63u) / 127u; }  /* +-1 sample */
static uint32_t burst_cycles(uint32_t k4) { return 1u + (15u * k4) / 127u; }            /* 1..16 cycles */

/* ---- state transitions (all envelope-mediated: P2/P4 taste) ---- */
/* ===== A9 XOV: integer biquad walker (DIRECT-FORM-I, extended domain) =====
 * EXACT mirror of gen_tables.xov_sim: Q30 coefficients from the COMMITTED tables,
 * states in the <<XOV_SHIFTS domain (bootstrap headroom -- the plain domain
 * deadlocks at low corners: measured, fixed, gated in stage-1), round-half-up at
 * both steps. Overflow audit: |x| <= 32768 => x<<12 <= 2^27; |coef| <= 2^31;
 * products <= 2^58; five-term sum < 2^61 << 2^63 (int64 accumulator). State
 * bounds proven by the stage-1 gates (burst + impulse over the whole grid). */
#define XOV_S 12                     /* must equal gen_tables XOV_SHIFTS (mirrored) */
#define XOV_Q 30                     /* must equal gen_tables XOV_QSHIFT (mirrored) */
static const uint8_t XOV_NSEG_MIRROR[3] = {1, 2, 1};   /* mirrors gen_tables
                                      XOV_NSEG_PER_FAM {LR12, LR24, BW12} --
                                      mirror-tested in the suite */

static int32_t xov_step(int32_t x, const int32_t *c, int32_t *s)
{
    int64_t xs_ = (int64_t)x << XOV_S;
    int64_t acc = (int64_t)c[0] * xs_ + (int64_t)c[1] * s[0]
                + (int64_t)c[2] * s[1] - (int64_t)c[3] * s[2]
                - (int64_t)c[4] * s[3] + (1 << (XOV_Q - 1));
    int32_t yi = (int32_t)(acc >> XOV_Q);
    int32_t y = (int32_t)((yi + (1 << (XOV_S - 1))) >> XOV_S);
    s[1] = s[0]; s[0] = (int32_t)xs_;
    s[3] = s[2]; s[2] = yi;
    return y;
}

static int32_t xov_walk(const int32_t *cf, int32_t *st, int32_t x, uint8_t nseg)
{
    for (uint8_t k = 0; k < nseg; k++) x = xov_step(x, cf + 5 * k, st + 4 * k);
    return x;
}

static void xov_flush(eng_t *e)
{
    for (int p = 0; p < 2; p++)
        for (int k = 0; k < 2; k++)
            for (int j = 0; j < 4; j++) e->xst[p][k][j] = 0;
}

static void xov_latch(eng_t *e)
{
    e->xov_on = (uint8_t)(flg_xov_arm & 1u);
    e->xov_fam = (uint8_t)(flg_xov_fam & 3u);
    if (e->xov_fam > 2u) e->xov_fam = 2u;      /* belt-and-braces clamp (UI mx = 2) */
    e->xov_cnr = (uint8_t)(flg_xov_cnr & 7u);
    if (e->xov_cnr > 5u) e->xov_cnr = 5u;      /* belt-and-braces clamp (UI mx = 5) */
    xov_flush(e);   /* fresh deterministic start at EVERY latch (envelope zero) */
}

static void zone_reset(eng_t *e)
{
    e->ph = 0; e->ph2 = 0;
    /* A9: the XOV latch rides the SAME envelope-zero doctrine as band/pulse above --
     * coefficient swaps and state flushes land HERE, never mid-cycle (C5/P4). One
     * canonical sync point, every path (trigger, silent swap, dip completion). */
    xov_latch(e);
    e->sw_pos = 0; e->sw_err = 0; e->sw_n = 0; e->sw_top = 0xFFFFFFFFu;
    e->bu_wraps = 0; e->bu_n = 0; e->bu_ph = 0;
    e->rng = NOISE_SEED; e->ny = 0;          /* fixed seed: reproducible renders (README evidence) */
    e->nhp = 0;                              /* P1: band companion-LP state restarts clean per trigger */
    /* P1 band sync lands HERE (not at request time): zone_reset is the single envelope-zero
     * moment on every path -- trigger, silent zone swap, dip completion -- so the subtraction-
     * form handover (v = x - nhp) can never step. Band 0 keeps nhp unused: frozen-path neutral. */
    e->band = (uint8_t)(flg_band & 3u);
    /* A2: the pulse-mode latch rides the SAME envelope-zero doctrine as the band latch
     * above -- one canonical sync point, every path (trigger, silent swap, dip done). */
    e->pulse = (uint8_t)(flg_pulse & 1u);
    /* A8: the pink latch rides the same envelope-zero doctrine; the Voss machine restarts
     * from its canonical all-zero-start state with a deterministic seed derivation --
     * reproducible renders (fixed seed, fixed start), and the short pre-measure transient
     * is DISCLOSED in TECHNICAL.md rather than simulated away (gen_tables measured the
     * trims over the LAST 65536 samples of a 131072-sample run: one full counter cycle
     * after the transient -- the engine's window starts at zero like the model's). */
    e->pink = (uint8_t)(flg_pink & 1u);
    /* A7: sub/tri latches ride the same envelope-zero doctrine (one canonical sync
     * point: trigger, silent zone swap, dip completion). */
    e->sub = (uint8_t)(flg_sub & 1u);
    e->tri = (uint8_t)(flg_tri & 1u);
    /* A4: cta/rest latches ride the same envelope-zero doctrine. pkt_len = 0 arms the
     * LAZY INIT: the first packet sample derives the length+step from the increment as
     * it stands at that instant (zone_reset runs with e->inc already primed -- the
     * silent-state priming law -- so the derivation never sees a stale zero). */
    e->cta = (uint8_t)(flg_cta & 15u);
    e->rest_idx = (uint8_t)(flg_rest & 7u);
    if (e->rest_idx > 4u) e->rest_idx = 4u;     /* belt-and-braces clamp (UI mx = 4) */
    e->hann_q = 0; e->hann_step = 0; e->pkt_len = 0;
    /* A3: the phase-tool latches ride the same envelope-zero doctrine. The R twin reads
     * THIS oscillator at the offset seat (locked by construction -- zero drift possible);
     * the ring re-arms its fill counter to zero so a fresh run outputs TRUE SILENCE until
     * the delay budget is earned back, never stale audio from before the latch. */
    e->ph_on = (uint8_t)(flg_ph_arm & 1u);
    e->ph_deg_l = (uint16_t)(flg_ph_deg > 360u ? 360u : flg_ph_deg & 511u);
    e->ph_off_q32 = PHASE_Q32[e->ph_deg_l];
    e->dly_n = (uint16_t)((flg_ph_dly_ms * 44100u + 500u) / 1000u);   /* half-up */
    if (e->dly_n > 2205u) e->dly_n = 2205u;                           /* belt-and-braces */
    e->dline_wr = 0;
    e->dline_filled = 0;
    e->vrng = NOISE_SEED ^ 0x5A8C6A37u;      /* deterministic, distinct from the white seed */
    for (uint32_t q = 0; q < 16u; q++) e->vsrc[q] = 0;
    e->vcnt = 0; e->vprev = 0; e->vtot = 0;
    e->trim_q8 = 256;                        /* unity until the first block refresh lands */
}
static void begin_run(eng_t *e)
{
    zone_reset(e);
    /* the attack ramp climbs g_run from wherever it stands: from STOP that is 0 (fresh
     * start); resuming out of a HOME fade keeps the mid-fade value, so the re-entry
     * glides up instead of dropping (no discontinuity — P3) */
    e->g_pat = (e->zone == Z_SWEEP || e->zone == Z_BURST) ? 0 : 32768;
    e->st = ST_RUN;
}
static void start_home(eng_t *e)             /* capture where we are; fade linearly to exact 0 */
{
    if (e->g_run <= 0) return;
    e->st = ST_HOME;
    e->hm_q8 = (uint32_t)e->g_run << 8;
    e->hm_step = e->hm_q8 / HM_LEN + 1u;     /* one 32-bit division, at event time; +1 guarantees
                                                strict descent to exact zero */
}
static void start_dip(eng_t *e, uint8_t next)
{
    e->zone_next = next;
    e->st = ST_DIPO;
    e->dip_q8 = (uint32_t)(e->g_run > 0 ? e->g_run : 0) << 8;
    e->dip_step = e->dip_q8 / DIP_LEN + 1u;  /* Q8 units per sample; +1 => exact-zero endpoint */
}

static void ev_drain(eng_t *e)
{
    while (ev_r != ev_w) {
        uint32_t v = ev_q[ev_r & 31u];
        ev_r++;
#ifdef SUBTEST_TRACE
        fprintf(stderr, "[tr ev] code=%u (st before=%u)\n", v, e->st);
#endif
        if (v < NKEYS) {                     /* white-key nudge: cumulative semitone trim */
            int32_t t = (int32_t)e->trim + KDELTA[v];
            if (t < -12) t = -12;
            if (t > 12) t = 12;
            e->trim = (int8_t)t;
        } else if (v == EV_PLAY) {           /* trigger / stop toggle (+ A1 freeze) */
            if (e->st == ST_HOME) begin_run(e);                    /* resume ends the fade, glides up */
            else if (e->st == ST_STOP) begin_run(e);
            else if (e->st == ST_RUN) {
                /* A1 FREEZE-ON-RATTLE: while a sweep climbs, PLAY holds it RIGHT THERE --
                 * the owner heard the box complain at this frequency; the instrument stops
                 * the climb and lets them study the spot. Other zones keep the ratified
                 * release-ramp toggle (P4). The freeze is click-free BY CONSTRUCTION: the
                 * phase clock keeps advancing at the frozen increment (the tone never
                 * stops or steps), only the trajectory/envelope-pattern clocks park. */
                if (e->zone == Z_SWEEP) e->st = ST_FRZ;
                else e->st = ST_REL;                               /* release ramp, never a cut */
            } else if (e->st == ST_FRZ) e->st = ST_RUN;            /* second press: resume the climb */
            /* dips and releases are transients: presses there are ignored, by design */
        } else if (v == EV_HOME) {
            /* A1: HOME fades out from a freeze too -- the global law (HOME always wins)
             * outranks the held state; start_home captures the parked g_run and ramps
             * linearly to exact zero like every other fade. */
            if (e->st == ST_RUN || e->st == ST_REL || e->st == ST_FRZ) start_home(e);
        } else if (v == EV_MNOTE) {          /* experimental MIDI trigger: re-trigger at the new pitch */
            e->mf_act = 1;
            if (e->st == ST_HOME || e->st == ST_STOP) begin_run(e);
            else if (e->st == ST_RUN || e->st == ST_FRZ) start_dip(e, e->zone); /* dip-to-self:
                  reset at envelope zero. A1: a MIDI retrigger releases the freeze through
                  the SAME dip machinery -- the envelope-zero handover doctrine is untouched. */
        } else if (v == EV_MCC) e->ml_act = 1;                     /* CC7: level override until touched */
        else if (v == EV_MMUTE) {                                  /* B1: bounded release ramp -- P4 law.
                                                    "Instant" in the MUSICAL sense only: the ramp is bounded
                                                    (~30 ms at REL_STEP) and lands on EXACT zero; a true
                                                    zero-delay cut would be a click source, and this
                                                    instrument has none. FRZ->REL: mute outranks the A1
                                                    hold exactly as HOME does (global-silence parity). */
            if (e->st == ST_RUN || e->st == ST_FRZ) e->st = ST_REL;
        } else if (v == EV_MRESUME) {                              /* B1: attack-ramp re-entry from silence
                                                    only (STOP or mid-HOME-fade, the EV_PLAY resume
                                                    branch verbatim); mid-release/dip requests are
                                                    ignored -- transients own themselves. */
            if (e->st == ST_STOP || e->st == ST_HOME) begin_run(e);
        }
        else if (v == EV_CLRF) e->mf_act = 0;  /* the panel wins on touch */
        else if (v == EV_CLRL) e->ml_act = 0;
    }
}

/* ---- per-block coefficient refresh (playbook §5.1: control rate, never per sample) ---- */
static void block_update(eng_t *e)
{
    uint32_t q, k1, k2, k4, f, pos, i, fr, znew, lv;
    ev_drain(e);
    for (q = 0; q < NP; q++) {               /* knob smoothing, TWOOP's proven >>4-per-block */
        int32_t tg = (int32_t)(P[q] > 127u ? 127u : P[q]) << 16;
        e->ks[q] += slstep(tg - e->ks[q], 4);   /* min-step: settles EXACTLY on the detent */
    }
    /* pattern zone: a running engine dips through the swap; a stopped one swaps silently.
     * GUARD (measured, not stylistic): e->zone only changes when the dip COMPLETES, so on
     * the block after start_dip this condition is still true — without the dip-phase guard
     * the silent-swap else-branch re-fires MID-DIP and zone_reset() snaps the phase at
     * ~84% envelope (detector pass 2: a single 8510-LSB JUMP exactly at the zone change).
     * Requests arriving during a dip defer to its completion: one transition at a time. */
    k1 = (uint32_t)(e->ks[2] >> 16);
    if (k1 > 127u) k1 = 127u;
    znew = (k1 * NZONES) / 128u;             /* five zones over the knob; boundaries ~25.6 detents */
    if (znew != e->zone && e->st != ST_DIPO && e->st != ST_DIPI) {
        /* A1: a zone change while frozen dips through like a run -- turning KNOB3 out of
         * the sweep zone is owner intent to LEAVE the sweep, so the freeze releases
         * through the dip machinery and lands ST_RUN in the new zone (click-free, P2). */
        if (e->st == ST_RUN || e->st == ST_REL || e->st == ST_FRZ) start_dip(e, (uint8_t)znew);
        else { e->zone = (uint8_t)znew; zone_reset(e); }
    }
    k4 = k4_settled(e);
    k2 = (uint32_t)(e->ks[1] >> 16);
    if (k2 > 127u) k2 = 127u;
    /* frequency pipeline: log rungs lerped at Q8 (fine traversal between the rungs)
     * -> semitone trim -> fine trim (SINE/IMD only) -> clamp to the band -> phase
     * increment. u32 math throughout: 2000 * INC_X10_Q7 = 2.49e9 < 2^32, proven */
    pos = (uint32_t)(e->ks[0] >> 8);
    if (pos > (127u << 8)) pos = 127u << 8;
    i = pos >> 8;
    fr = pos & 255u;
    if (e->sub && e->zone == Z_SINE) {
        /* A7 SUBSONIC: KNOB1 walks the committed SUBLOG rungs (1.0..15.0 Hz in 0.1 Hz
         * units, log-spaced, NON-DECREASING -- merged low rungs disclosed at generation)
         * INSTEAD of the audible LADDER. Semitone/fine trims and the FX band clamp are
         * deliberately bypassed: the rungs are ABSOLUTE (the page says so), and the
         * band clamp exists to keep the AUDIBLE voices in 20..200 Hz -- subsonic lives
         * below that floor by design. Overflow audit: max rung 150 x INC_X10_Q7 1246612
         * = 1.87e8 << 2^31 (the ratified 2000 x constant = 2.49e9 proof shrinks). */
        uint32_t si = pos >> 8;
        if (si > 127u) si = 127u;
        f = (uint32_t)SUBLOG[si];
    } else {
        if (i > 126u) i = 126u;
        f = (uint32_t)LADDER[i] + (((uint32_t)LADDER[i + 1u] - (uint32_t)LADDER[i]) * fr >> 8);
        f = (f * SEMITRIM[e->trim + 12]) >> 15;
        if (e->zone == Z_SINE || e->zone == Z_IMD)
            f = (f * TRIM[k4]) >> 15;
        if (f < FX_LO) f = FX_LO;
        if (f > FX_HI) f = FX_HI;
    }
    uint32_t itgt = (f * INC_X10_Q7) >> 7;
    if (e->mf_act && midi_inc_ovr) itgt = midi_inc_ovr;   /* already folded into band by the main loop */
    e->inc_tgt = itgt;
    if (e->g_run <= 0) e->inc = e->inc_tgt;  /* silent-state priming: the increment tracks its
                                                target while nobody listens, so every trigger
                                                starts on-pitch with no glide-up whoop */
    /* level: the dB scale indexed by the settled knob; MIDI CC7 overrides while active */
    lv = k2;
    if (e->ml_act && midi_lvl_ovr <= 127u) lv = midi_lvl_ovr;
    e->g_lvl_tgt = GAIN[lv];
    /* A5 MAX OUTPUT CEILING: the ONE chokepoint every amplitude glide target passes through.
     * flg_ceil 0 = OFF leaves GAIN[lv] untouched (byte-identical frozen path by construction);
     * 1..7 clamp the target DOWN to the simulated-and-invariant-gated CEIL_Q15 step, and the
     * existing per-sample g_lvl glide carries the transition (C5 strict -- the clamp lands on
     * the TARGET, never on the moving value). The ceiling can only lower, never raise: every
     * CEIL_Q15 step <= GAIN[127] is asserted at generation time. A7's subsonic hard cap will
     * compose here as an additional min(), so the owner-set ceiling always wins over anything
     * a mode asks for. */
    {
        uint32_t ci = flg_ceil & 7u;
        if (ci && (uint32_t)e->g_lvl_tgt > (uint32_t)CEIL_Q15[ci])
            e->g_lvl_tgt = (int32_t)CEIL_Q15[ci];
    }
    /* A7 SUBSONIC HARD CAP: composes AFTER the owner ceiling -- both stages can only
     * LOWER the target, so the stricter of (owner choice, safety floor) always wins and
     * the owner-set ceiling is never overridden upward. Cap value = CEIL_Q15[2]
     * (-24 dBFS class), an invariant-gated committed step reused verbatim: ONE authority
     * for protection levels, no new constant to drift. The per-sample g_lvl glide
     * carries any transition (C5 strict). At 1-15 Hz excursion scales ~1/f^2 for a
     * displacement-limited driver, which is why this floor exists at all -- the on-page
     * guidance (cone centering / surround leak / port chuff) shares the duty. */
    if (e->sub && (uint32_t)e->g_lvl_tgt > (uint32_t)CEIL_Q15[2])
        e->g_lvl_tgt = (int32_t)CEIL_Q15[2];
    /* Sweep period recomputed EVERY block, ungated (measured: gating it on
     * zone==Z_SWEEP && st==ST_RUN left sw_den at its boot-zero through the first
     * dip-completion samples, and the catch-up loop below spun forever on den==0 —
     * a hung renderer caught by re-running the host script after the fix). The
     * control-rate cost is one mul+div per 32 samples; position/knob bending keeps
     * working exactly as documented (slope changes, phase stays continuous). */
    e->sw_den = sweep_nsamples(sweep_d127(k4));
    if (e->sw_den == 0) e->sw_den = 1u;          /* unreachable: d127 in [136,2422] -> den >= 47226 */
    e->bu_tgt = burst_cycles(k4);
    /* noise coefficient targets follow the bandwidth knob; the per-sample slew makes
     * the change a glide, never a step (C5 strict reading) */
    e->na_tgt = (int32_t)NBW[k4];
    /* ---- P1 wave control plane (R1 polarity / R3+R5 bands): mailboxes in, glides out ---- */
    e->pol_tgt = flg_pol ? -32768 : 32768;      /* ONE control, two states; the per-sample
                                                   crossfade carries every flip (C5 strict) */
    if (e->g_run <= 0) e->pol_g = e->pol_tgt;   /* silent-state priming: same doctrine as inc */
    /* R3/R5 band preset: the mailbox IS the canonical request; zone_reset syncs e->band at
     * the next envelope-zero moment. This block only decides WHEN that moment arrives:
     * a RUNNING engine dips through the swap (P2 taste, the EV_MNOTE dip-to-self precedent),
     * a STOPPED one lands silently, and every other state (releases, dips, HOME fades)
     * DEFERS — notably ST_REL must NOT dip, or tweaking a preset mid-release would
     * resurrect an engine the owner just stopped; it lands silently when the fade ends.
     * The condition re-checks every block and cannot restart a dip that is already flying. */
    if ((flg_band & 3u) != (uint32_t)e->band) {
        if (e->st == ST_RUN) start_dip(e, e->zone);
        else if (e->st == ST_STOP && e->g_run <= 0) { e->band = (uint8_t)(flg_band & 3u); e->nhp = 0; }
    }
    /* A2: identical doctrine for the pulse-train mailbox -- a RUNNING engine dips through
     * the mode swap (same-zone dip-to-self: the train arms/disarms at the envelope zero,
     * never mid-thump); a STOPPED one lands silently on the next trigger; releases, dips
     * and HOME fades DEFER (ST_REL must not resurrect a stopped engine -- band rule). */
    if ((flg_pulse & 1u) != (uint32_t)e->pulse) {
        if (e->st == ST_RUN) start_dip(e, e->zone);
        else if (e->st == ST_STOP && e->g_run <= 0) e->pulse = (uint8_t)(flg_pulse & 1u);
    }
    /* A8: identical doctrine for the true-pink mailbox (RUN dips through, STOPPED silent,
     * releases/dips/HOME fades DEFER). */
    if ((flg_pink & 1u) != (uint32_t)e->pink) {
        if (e->st == ST_RUN) start_dip(e, e->zone);
        else if (e->st == ST_STOP && e->g_run <= 0) e->pink = (uint8_t)(flg_pink & 1u);
    }
    /* A7: identical doctrine for the subsonic and triangle mailboxes (RUN dips through,
     * STOPPED silent, releases/dips/HOME fades DEFER). */
    if ((flg_sub & 1u) != (uint32_t)e->sub) {
        if (e->st == ST_RUN) start_dip(e, e->zone);
        else if (e->st == ST_STOP && e->g_run <= 0) e->sub = (uint8_t)(flg_sub & 1u);
    }
    if ((flg_tri & 1u) != (uint32_t)e->tri) {
        if (e->st == ST_RUN) start_dip(e, e->zone);
        else if (e->st == ST_STOP && e->g_run <= 0) e->tri = (uint8_t)(flg_tri & 1u);
    }
    /* A9: identical doctrine for the crossover sandbox (RUN dips through the swap,
     * STOPPED lands silently, releases/dips/HOME fades DEFER). Every leg of the
     * request -- arm, family, corner -- re-checks each block; the latch itself lives
     * in zone_reset (one canonical sync point). NOTE the deliberate contrast with
     * the REW arm site: XOV shapes whatever plays and owns NO source, so it yields
     * nothing and is yielded to by nobody (documented, §20.6). */
    if (((flg_xov_arm & 1u) != (uint32_t)e->xov_on)
        || ((flg_xov_fam & 3u) != (uint32_t)e->xov_fam)
        || ((flg_xov_cnr & 7u) != (uint32_t)e->xov_cnr)) {
        if (e->st == ST_RUN) start_dip(e, e->zone);
        else if (e->st == ST_STOP && e->g_run <= 0) xov_latch(e);
    }
    /* A4: identical doctrine for the packet-family and rest mailboxes (RUN dips through,
     * STOPPED silent, releases/dips/HOME fades DEFER). A preset change WHILE RUNNING dips
     * to the envelope zero and re-latches the new member there -- the frequency snap rides
     * the knob-smoother glide like any KNOB1 turn, so even the seat change is musical. */
    if ((flg_cta & 15u) != (uint32_t)e->cta) {
        if (e->st == ST_RUN) start_dip(e, e->zone);
        else if (e->st == ST_STOP && e->g_run <= 0) e->cta = (uint8_t)(flg_cta & 15u);
    }
    if ((flg_rest & 7u) != (uint32_t)e->rest_idx) {
        if (e->st == ST_RUN) start_dip(e, e->zone);
        else if (e->st == ST_STOP && e->g_run <= 0) {
            uint32_t rv = flg_rest & 7u;
            e->rest_idx = (uint8_t)(rv > 4u ? 4u : rv);
        }
    }
    /* B3: REW chirp arm -- DELIBERATELY NOT DIP-GATED (disclosed deviation from the
     * band/pulse/ph_on consume doctrine): every OTHER mailbox dips because a parameter
     * change is audible on BOTH legs and needs an envelope-zero landing; the chirp's
     * edges are owned entirely by the R-leg crossfade in the sample path (REW_XFADE),
     * which never touches the shared envelopes -- so dipping here would shake the L leg
     * at the arm edge and BREAK the mission's bitwise-identity witness (L byte-exact
     * unarmed-vs-armed). Instant latch, click-free by construction. Arming resets the
     * schedule to segment 0 / phase 0 / n 0 => deterministic from-sample-0 sweep;
     * disarming stops advancing (the fade-out ramp carries the release). Works from
     * ANY state incl. STOPPED (the idle branch simply does not run the sample path;
     * the ramp begins at the next trigger). */
    if ((flg_rew_arm & 1u) != (uint32_t)e->rew_on) {
        e->rew_on = (uint8_t)(flg_rew_arm & 1u);
        if (e->rew_on) {                    /* arm EDGE: fresh one-shot */
            e->rew_done = 0;
            e->rew_ph = 0; e->rew_seg = 0; e->rew_n = 0;
        }
    }
    /* done-latch hygiene: the mailbox falling to 0 clears rew_done so a toggle off/on
     * re-arms (one-shot per arm, re-armable by hand -- disclosed on-page). */
    if (!(flg_rew_arm & 1u)) e->rew_done = 0;
    /* A3: identical doctrine for the three phase-tool mailboxes. Degrees clamp 0..360 at
     * the latch (belt-and-braces; UI mx = 360); the delay converts to samples HALF-UP and
     * clamps below the ring size. Every change dips through and lands at the envelope
     * zero -- the comparison rides the dedicated latched-seat field (ph_deg_l), never an
     * inverted Q32 word: honest integer state, one truth. */
    if ((flg_ph_arm & 1u) != (uint32_t)e->ph_on) {
        if (e->st == ST_RUN) start_dip(e, e->zone);
        else if (e->st == ST_STOP && e->g_run <= 0) e->ph_on = (uint8_t)(flg_ph_arm & 1u);
    }
    {
        uint32_t dg = flg_ph_deg > 360u ? 360u : flg_ph_deg & 511u;
        if (dg != (uint32_t)e->ph_deg_l) {
            if (e->st == ST_RUN) start_dip(e, e->zone);
            else if (e->st == ST_STOP && e->g_run <= 0) {
                e->ph_deg_l = (uint16_t)dg;
                e->ph_off_q32 = PHASE_Q32[dg];
            }
        }
    }
    if ((uint16_t)((flg_ph_dly_ms * 44100u + 500u) / 1000u) != e->dly_n) {
        if (e->st == ST_RUN) start_dip(e, e->zone);
        else if (e->st == ST_STOP && e->g_run <= 0) {
            uint32_t dn = (flg_ph_dly_ms * 44100u + 500u) / 1000u;
            e->dly_n = (uint16_t)(dn > 2205u ? 2205u : dn);
        }
    }
    /* A8 trim index latched at CONTROL rate (never per sample): bucket centred on the
     * anchor, k4 in [0,127] => a in [0,16] -- exactly the 17-entry table's width. */
    e->trim_q8 = VOSS_TRIM[(k4 + 4u) >> 3];
    if (e->band) {
        e->nahp_tgt = (int32_t)BAND_HP_A[e->band - 1u];
        /* Crest correction for the high-pass stage: the subtraction-form HP breaks
         * COMPN's closed form, so the generator-derived BAND_ADJ factor restores the
         * same RMS target at every preset (simulation-gated by gen_tables invariants).
         * Product proof: COMPN <= 200 (Q4) x BAND_ADJ <= 5134 (Q12) + 2048 = 1.03M,
         * >> 12 => nc <= 251: int32-safe with three orders of magnitude to spare. */
        e->nc_tgt = (int32_t)(((uint32_t)COMPN[k4] * (uint32_t)BAND_ADJ[e->band - 1u] + 2048u) >> 12);
    } else {
        e->nahp_tgt = 0;
        e->nc_tgt = (int32_t)COMPN[k4];
    }
}

/* ================================================================================================================
 * The engine (the audio interrupt only). One source at a time, shaped by two envelopes:
 * g_run (trigger attack / release / dip / HOME) x g_pat (sweep fades, burst shaping),
 * then the glided level gain. Every path ends at exact zero; nothing is ever cut.
 * ============================================================================================================ */
static void app_audio(int32_t *out, uint32_t n)
{
    static uint32_t blk;
    uint32_t i, t0 = fm1_ticks(), amp_max = 0;
    /* A3 null-meter accumulators (UNSIGNED 64-bit: worst case n*65536 per half would brush
     * INT32_MAX for large n -- the m15 int64-idiom precedent covers the widening; the
     * publish divides ONCE per half, control rate) */
    uint64_t nul_acc = 0, nul_ref = 0;
    eng_t *e = &E;
#ifdef SUBTEST_TRACE
    uint32_t tr_half = 0;
    uint8_t tr_st = 255u, tr_zone = 255u;
#endif
    for (i = 0; i < n; i++) {
        int32_t s = 0, v, xr;                    /* A3: xr = the R leg (== v unless the
                                                   tool shapes a tonal voice) */
        uint32_t old;
        if (blk == 0) { block_update(e); blk = 32u; }
        blk--;
        /* --- envelopes first: they gate everything, including the idle early-out --- */
        if (e->st == ST_HOME) {                      /* linear fade to exact zero, Q8 accumulator */
            if (e->hm_q8 <= e->hm_step) {
                e->hm_q8 = 0; e->g_run = 0; e->st = ST_STOP; e->trim = 0;  /* fresh start after a fade */
            } else { e->hm_q8 -= e->hm_step; e->g_run = (int32_t)(e->hm_q8 >> 8); }
        } else if (e->st == ST_DIPO) {               /* dip out: 8 ms to exact zero, then swap */
            if (e->dip_q8 <= e->dip_step) {
                e->g_run = 0;
                e->zone = e->zone_next;
                zone_reset(e);
                e->g_pat = (e->zone == Z_SWEEP || e->zone == Z_BURST) ? 0 : 32768;
                e->inc = e->inc_tgt;                 /* state swap AT envelope zero (P2): snap here,
                                                        not up to 32 samples later — a stale increment
                                                        at non-zero amplitude would be a phase step */
                e->st = ST_DIPI;
                e->dip_q8 = 0;
                e->dip_step = (32768u << 8) / DIP_LEN + 1u;
            } else { e->dip_q8 -= e->dip_step; e->g_run = (int32_t)(e->dip_q8 >> 8); }
        } else if (e->st == ST_DIPI) {               /* dip in: 8 ms back to full, then run */
            if (e->dip_q8 >= (32768u << 8) - e->dip_step) { e->g_run = 32768; e->st = ST_RUN; }
            else { e->dip_q8 += e->dip_step; e->g_run = (int32_t)(e->dip_q8 >> 8); }
        } else if (e->st == ST_RUN) {                /* attack ramp on entry (P3: faded re-entry)
                                                     * A7: 4x gentler while subsonic is latched
                                                     * (~40 ms rise vs ~10 ms) -- the SKETCH's
                                                     * "soft-ramp": mechanical comfort at the
                                                     * bottom of the band, glide machinery
                                                     * untouched (same additive law, smaller
                                                     * step; bounds identical). */
            e->g_run += e->sub ? (ATK_STEP >> 2) : ATK_STEP;
            if (e->g_run > 32768) e->g_run = 32768;
        } else if (e->st == ST_REL) {                /* release: bounded linear ramp (P4) */
            e->g_run -= REL_STEP;
            if (e->g_run <= 0) { e->g_run = 0; e->st = ST_STOP; }
        } else if (e->st == ST_FRZ) {                /* A1: PARKED -- envelope holds exactly.
                                                     * No motion here is the behaviour: g_run
                                                     * and g_pat stand still, while the
                                                     * per-sample glides below (g_lvl, pol_g,
                                                     * inc) keep running because they are
                                                     * target-driven -- a ceiling or polarity
                                                     * tweak during a freeze still glides in
                                                     * smoothly onto the held tone. */
        }
        /* the level gain glides per sample (C5 / obervave 3.7 lineage; TODO audio-phase-1:
         * the core master-gain helper replaces this local glide when it lands) */
        {
            int32_t d = e->g_lvl_tgt - e->g_lvl;
            if (d > -SIL && d < SIL) e->g_lvl = e->g_lvl_tgt;
            else e->g_lvl += slstep(d, LVL_SLEW);
        }
        /* R1 polarity crossfade (C5 strict): the same minimum-step slew rule carries
         * every flip. pol_g rests at +32768 where m15(v, 32768) == v EXACTLY (the
         * product is a multiple of 2^15), so the resting path is byte-identical to
         * the frozen contract; flips traverse +32768 -> -32768 through zero as a
         * short crossfade (POL_SLEW 9: tau ~11.6 ms), never a mid-cycle sign step. */
        {
            int32_t d = e->pol_tgt - e->pol_g;
            if (d > -SIL && d < SIL) e->pol_g = e->pol_tgt;
            else e->pol_g += slstep(d, POL_SLEW);
        }
        if (e->st == ST_STOP && e->g_run <= 0) {     /* idle: explicit zeros, full fill (P1/P3) */
            /* B3: SILENT DRAIN -- output bytes are the explicit zeros below EITHER WAY
             * (the branch writes them unconditionally), so the frozen-contract path is
             * invariant BY CONSTRUCTION for every render that never arms REW (xf == 0:
             * the guard is false, zero cost). Its only job is convergence: a HOME/stop
             * racing the completion fade must not strand xf > 0 into the next session. */
            if (e->rew_xf) e->rew_xf--;
            out[2u * i] = 0;
            out[2u * i + 1u] = 0;
            continue;
        }
        /* the increment glides toward its target (pitch portamento; snap inside one slew
         * step — residual < 0.042 Hz, below the 0.1 Hz display quantum) */
        {
            int32_t d = (int32_t)(e->inc_tgt - e->inc);
            if (d > -(1 << INC_SLEW) && d < (1 << INC_SLEW)) e->inc = e->inc_tgt;
            else e->inc += (uint32_t)slstep(d, INC_SLEW);
        }
        /* --- the source, per zone --- */
        if (e->zone == Z_SWEEP) {
            /* Exact Bresenham through one decade: pos(n) = floor(65536*n/den), landing on
             * 65536 exactly at the end — the sweep endpoint is 200.0 Hz by construction,
             * integer-only, no runtime exponentiation. */
            /* Exact Bresenham with BOUNDED catch-up. Measured necessity: when the declared
             * duration is shorter than one decade-step (den < 65536, i.e. KNOB4 above
             * ~detent 123), a single subtraction per sample lets sw_err diverge and the
             * trajectory silently stretches to 65536 samples (unit test caught k4=127
             * running 1.49 s instead of its declared 1.07 s). Iteration count is bounded:
             * sw_err < den before the add (loop invariant), add is 65536, so the loop runs
             * at most 1 + floor(65535/den) <= 2 times over the table's den range
             * [47226, 841026] — provably finite, no runtime division, ISR-safe.
             * sw_den is never zero: block_update derives it from k4 in [0,127] ->
             * d127 in [136,2422] -> den >= 47226. */
            /* A1: under ST_FRZ the Bresenham position clock PARKS (sw_err/sw_pos frozen)
             * while everything below keeps computing from the static position -- the
             * increment is re-derived from the SAME p every sample, phase advances at
             * that frozen inc, and the tone rings ON at the exact held frequency.
             * Resume simply unparks: position, error accumulator and pattern clock
             * continue from precisely where the freeze caught them (integer state, no
             * drift, no re-entry transient). */
            if (e->st != ST_FRZ) {
                e->sw_err += 65536u;
                {   /* hard iteration cap: the proven bound is <= 2 for any legal den
                       (>= 47226 after the ungated block refresh), but a corrupted state
                       must degrade, never spin — three iterations cost nothing measurable */
                    uint32_t guard = 3u;
                    while (e->sw_err >= e->sw_den && guard-- > 0u) {
                        e->sw_err -= e->sw_den;
                        if (e->sw_pos < 65536u) e->sw_pos++;
                    }
                }
            }
            uint32_t p = e->sw_pos > 65536u ? 65536u : e->sw_pos;
            uint32_t ri = p >> 8, rf = p & 255u, nxt;
            if (ri > 255u) ri = 255u;
            nxt = ri < 255u ? ri + 1u : ri;
            uint32_t fs = (uint32_t)SWEEPF[ri] +
                          (((uint32_t)SWEEPF[nxt] - (uint32_t)SWEEPF[ri]) * rf >> 8);
            e->inc = (fs * INC_X10_Q7) >> 7;         /* the trajectory IS the ramp: no glide needed
                                                        (A1: under a freeze fs is recomputed from the
                                                        STATIC p every sample -- identical inc, uniform
                                                        phase advance, zero discontinuity) */
            e->ph += e->inc;
            s = sst_sin(e->ph);
            if (e->st != ST_FRZ) {                   /* A1: pattern clock parks with the position */
                e->sw_n++;
                if (p < 65536u) {                    /* fade-in, then hold at full */
                    uint32_t fi = e->sw_n * FI_STEP;
                    e->g_pat = (int32_t)(fi > 32768u ? 32768u : fi);
                } else {                             /* fade-out from the recorded top, then stop (P4) */
                    if (e->sw_top == 0xFFFFFFFFu) e->sw_top = e->sw_n;
                    /* signed math: one past the end of the fade, (samples-since-top)*FO_STEP
                     * exceeds 32768 — unsigned would wrap instead of landing on exact zero */
                    int32_t fo = 32768 - (int32_t)((e->sw_n - e->sw_top) * FO_STEP);
                    if (fo < 0) fo = 0;
                    e->g_pat = fo;
                    if (fo == 0) { e->g_run = 0; e->st = ST_STOP; }   /* the musical stop: exact zero */
                }
            }
        } else if (e->zone == Z_BURST) {
            old = e->ph;                             /* isolated cycles for polarity/transient tests */
            e->ph += e->inc;
            if (e->ph < old) e->bu_wraps++;          /* a phase wrap = one completed cycle (exact);
                                                       phase starts at 0 rising => the first
                                                       half-cycle is positive: absolute polarity
                                                       reference (README) */
            s = sst_sin(e->ph);
            e->bu_n++;
            if (e->cta) {                            /* ===== A4 CTA-STYLE PACKET FAMILY
                                                     * (flg_cta latched 1..11) =====
                                                     * Repeating Hann-windowed ~6.5-cycle
                                                     * tones at the standard LF study
                                                     * frequencies, separated by the
                                                     * selected rest. CLICK-FREE BY
                                                     * CONSTRUCTION: HANN[0] == HANN[255]
                                                     * == 0 EXACTLY (invariant-gated at
                                                     * generation), so every packet
                                                     * begins and ends at true silence and
                                                     * the rest interior is g_pat == 0
                                                     * (m15(_, 0) == 0 exact). Runs until
                                                     * the owner stops it -- the counted
                                                     * auto-stop belongs to the traditional
                                                     * mode only (A2 doctrine verbatim).
                                                     * Phase NEVER resets between packets
                                                     * (continuous oscillator, windowed
                                                     * amplitude) -- strictly gentler than
                                                     * the pulse train's phase snap.
                                                     * Priority: cta > pulse > traditional
                                                     * (this branch first; deterministic).
                                                     * Overflow audits: freq stays clamped
                                                     * 20..200 Hz in this zone, so inc in
                                                     * [INC_MIN, INC_MAX] and pkt_len in
                                                     * [13*2^31/INC_MAX, 13*2^31/INC_MIN]
                                                     * = [1433, 14332] (u32, huge margin);
                                                     * hann_step <= (256<<16)/1433 = 11707;
                                                     * hann_q <= (256<<16) + hann_step
                                                     * << INT32_MAX; the two u64 divisions
                                                     * happen ONCE per packet boundary
                                                     * (~3 per second worst case), bounded
                                                     * and disclosed. */
                if (e->bu_ph == 0) {                 /* PACKET: advance the Hann word */
                    if (e->pkt_len == 0u) {          /* lazy init from the LIVE increment */
                        if (e->inc == 0u) e->inc = 1u;   /* belt-and-braces (unreachable:
                                                             the band clamp keeps inc >=
                                                             INC_MIN in this zone) */
                        e->pkt_len = (uint32_t)(((uint64_t)13 << 31) / e->inc);
                        if (e->pkt_len == 0u) e->pkt_len = 1u;
                        e->hann_step = (uint32_t)(((uint64_t)256 << 16) / e->pkt_len);
                    }
                    e->hann_q += e->hann_step;
                    {
                        uint32_t hi = e->hann_q >> 16;
                        if (hi > 255u) hi = 255u;    /* clamp: HANN[255] == 0 EXACT */
                        e->g_pat = (int32_t)HANN[hi];
                    }
                    if (e->hann_q >= (256u << 16)) { /* packet complete: exact-zero seam */
                        e->g_pat = 0;
                        e->bu_ph = 1;
                        e->bu_n = 0;                 /* the rest counter starts fresh */
                    }
                } else {                             /* REST: true silence until deadline */
                    if (e->bu_n >= CTA_REST_N[e->rest_idx]) {
                        e->bu_n = 0;
                        e->hann_q = 0;
                        e->pkt_len = 0;              /* re-derive BOTH quantities from the
                                                         live increment at the NEXT packet
                                                         sample (fresh division, freshest
                                                         frequency -- the owner's trim stays
                                                         live exactly like the band doctrine) */
                        e->bu_ph = 0;
                    }
                }
            } else if (e->pulse) {                     /* ===== A2 PULSE TRAIN (flg_pulse latched) =====
                                                     * Repeating ~1.5 Hz thumps: FAST rise, SLOW
                                                     * decay, true-silence rest, then the phase
                                                     * re-fires at 0-rising WHILE g_pat == 0 (the
                                                     * snap sits inside the rest = at the envelope
                                                     * zero = inaudible, P2) so EVERY pulse starts
                                                     * positive-first. Runs until the owner stops
                                                     * it -- the counted-burst auto-stop belongs to
                                                     * the traditional mode only. */
                if (e->bu_ph == 0) {                 /* fast rise ~5 ms */
                    e->g_pat += (int32_t)PP_RISE_STEP;
                    if (e->g_pat >= 32768) { e->g_pat = 32768; e->bu_ph = 1; }
                } else if (e->bu_ph == 1) {          /* slow decay ~372 ms, EXACT-zero landing */
                    e->g_pat -= (int32_t)PP_FALL_STEP;
                    if (e->g_pat <= 0) { e->g_pat = 0; e->bu_ph = 2; }
                } else {                             /* rest: silence until the period boundary */
                    if (e->bu_n >= PP_PERIOD) {      /* one 32-bit compare, no division, ISR-safe */
                        e->ph = 0;                   /* phase snaps to 0-RISING here, inside the */
                        e->bu_wraps = 0;             /* silence (g_pat == 0): inaudible by       */
                        e->bu_n = 0;                 /* construction, and the next pulse's first  */
                        e->bu_ph = 0;                /* half-cycle is POSITIVE -- the absolute    */
                    }                                /* polarity reference, thump after thump.   */
                }
            } else {                                 /* ===== traditional counted burst (ratified,
                                                     * byte-identical path when flg_pulse == 0) === */
                if (e->bu_ph == 0) {                 /* rise ~3 ms */
                    e->g_pat += (int32_t)B_RISE;
                    if (e->g_pat >= 32768) { e->g_pat = 32768; e->bu_ph = 1; }
                } else if (e->bu_ph == 1) {          /* hold until the cycle target is met */
                    if (e->bu_wraps >= e->bu_tgt) e->bu_ph = 2;
                } else {                             /* fall ~10 ms, then the musical stop (P4) */
                    e->g_pat -= (int32_t)B_FALL;
                    if (e->g_pat <= 0) { e->g_pat = 0; e->g_run = 0; e->st = ST_STOP; }
                }
            }
        } else if (e->zone == Z_NOISE) {
            int32_t x;
            if (e->pink) {                           /* ===== A8 TRUE PINK (flg_pink latched) =====
                                                     * Voss-McCartney 16-source random walk, TOGGLE-
                                                     * CORRECT refresh: only the counter bits that
                                                     * CHANGED since the previous sample re-randomise
                                                     * their source (refreshing every set bit every
                                                     * sample collapses the spectrum toward white --
                                                     * caught by the RMS gate during derivation and
                                                     * discarded; the gen_tables simulation IS this
                                                     * machine, integer-for-integer). Domain: each
                                                     * source in [-32768, 32767], |vtot| <= 524288,
                                                     * x = vtot>>4 in [-32768, 32767] -- the SAME
                                                     * +/-32768 domain as white, so EVERY downstream
                                                     * overflow proof carries over unchanged. The
                                                     * trailing-zero scan is bounded by 16 iterations
                                                     * (one per changed counter bit), no division,
                                                     * ISR-safe. Deterministic: fixed seed derivation
                                                     * at zone_reset, fixed all-zero start state. */
                e->vcnt = (uint16_t)((e->vcnt + 1u) & 0xFFFFu);
                {
                    uint16_t d = (uint16_t)(e->vcnt ^ e->vprev);
                    e->vprev = e->vcnt;
                    /* Trailing-zero scan as a bounded 16-iteration ascending walk --
                     * integer-only, no builtin dependency, no division, and the SAME
                     * ascending refresh order as the gen_tables simulation ((d&-d)
                     * .bit_length()-1 processes set bits low-to-high), so the engine
                     * stream is bitwise-identical to the oracle that solved the trims. */
                    for (uint32_t b = 0u; b < 16u; b++) {
                        if (!(d & (uint16_t)(1u << b))) continue;
                        e->vrng ^= e->vrng << 13;
                        e->vrng ^= e->vrng >> 17;
                        e->vrng ^= e->vrng << 5;
                        int32_t nv = (int32_t)((e->vrng >> 16) & 0xFFFFu) - 32768;
                        e->vtot += nv - (int32_t)(int16_t)e->vsrc[b];
                        e->vsrc[b] = (uint16_t)(int16_t)nv;
                        d = (uint16_t)(d & (uint16_t)(uint16_t)~(uint16_t)(1u << b));
                    }
                }
                x = e->vtot >> 4;                    /* the ratified +/-32768 domain */
            } else {                                 /* ===== ratified white-ish source (OFF:
                                                     * byte-identical legacy path) ===== */
                e->rng ^= e->rng << 13;              /* xorshift32: period 2^32-1, fixed seed for
                                                       reproducible renders; NOT cryptographic —
                                                       documented as such in the README */
                e->rng ^= e->rng >> 17;
                e->rng ^= e->rng << 5;
                x = (int32_t)(e->rng >> 16) - 32768;         /* uniform [-32768, 32767] */
            }
            int32_t da = e->na_tgt - e->na;          /* coefficient glides (C5 strict) */
            if (da > -SIL && da < SIL) e->na = e->na_tgt;
            else e->na += slstep(da, COEF_SLEW);
            int32_t dc = e->nc_tgt - e->nc;
            if (dc > -SIL && dc < SIL) e->nc = e->nc_tgt;
            else e->nc += slstep(dc, COEF_SLEW);
            /* One-pole low-pass: the first-order approximation of pink-ish tilt that
             * masterplan G4 calls for, documented as approximate (a true 1/f needs
             * more than one pole; the measured spectrum in the README says what this
             * actually is). Overflow proof: the filter is a convex combination of past
             * inputs, so |ny| <= 32768 and |x - ny| <= 65535; 65535 * 32767 =
             * 2,147,385,345 < INT32_MAX with 98,302 to spare — the product fits int32.
             * P1 band presets (R3/R5) prepend a subtraction-form high-pass — a companion
             * one-pole tracks the programme and the DIFFERENCE passes: identical transfer
             * function to the pole form, states provably bounded (|nhp| <= 32768, hence
             * |vv| = |x - nhp| <= 65535, companion product carries the SAME 98,302-margin
             * proof as above). The widened second pole sees |vv - ny| <= 131070 (both
             * operands bounded by 65535), whose int32 product WOULD wrap (4.29e9 >
             * INT32_MAX) — so it routes through the house m15() int64 idiom instead;
             * its result <= 131066 fits int32, and ny stays a contraction bounded by
             * max|vv|. Band 0 runs the legacy literal expression below UNCHANGED: the
             * frozen-contract path is preserved by construction, and band transitions
             * only ever land at envelope-zero moments (zone_reset clears nhp beside the
             * band sync), so no state ever crosses over. */
            if (e->band) {
                /* coefficient glide FIRST (C5 strict): nahp rides the same slstep rule
                 * as na/nc — band switches land at envelope-zero, but the alpha itself
                 * still travels as a glide, never a step (stale-value carryover between
                 * presets is carried, not jumped) */
                int32_t dh = e->nahp_tgt - e->nahp;
                if (dh > -SIL && dh < SIL) e->nahp = e->nahp_tgt;
                else e->nahp += slstep(dh, COEF_SLEW);
                e->nhp += ((x - e->nhp) * e->nahp) >> 15;
                {
                    int32_t vv = x - e->nhp;                 /* |vv| <= 65535, proven above */
                    e->ny += m15(vv - e->ny, e->na);         /* int64 idiom: int32 would wrap */
                }
            } else {
                e->ny += ((x - e->ny) * e->na) >> 15;
            }
            /* Crest compensation restores the RMS target at every bandwidth
             * (generator-derived closed form, Q4; P1: BAND_ADJ-corrected for the
             * high-pass stage, simulation-gated by gen_tables invariants — the
             * runtime formula IS the simulated one, +/-1 Q4 rounding). Bound:
             * |ny| <= 65535 (banded) x nc <= 251 => 16.4M, comfortably int32;
             * FULL band keeps |ny| <= 32768 x nc <= 200 = 6.5M as before.
             * Post-compensation RMS ~8192 => 3-sigma crests ~24576 stay under
             * full scale: no clipping by construction at 0 dB. */
            /* A8 crest stage: nc_eff = (nc * T + 128) >> 8 with T = the latched per-anchor
             * VOSS_TRIM factor (Q8). T = 256 reproduces the ratified formula EXACTLY
             * ((nc*256+128)>>8 == nc for every nc -- parity by construction), so the white
             * path stays byte-identical even though this line now runs for both modes.
             * Bounds: nc <= 251 (banded, proven above) x T <= 527 => nc*T + 128 <= 132,415
             * (int32 by three orders); nc_eff <= 517; |ny| <= 65535 (banded) x 517 = 33.9M
             * < INT32_MAX with two orders to spare; FULL band |ny| <= 32768 x 517 = 16.9M.
             * Landings: gen_tables solves each anchor against THIS EXACT chain over the
             * cached canonical stream and gates every landing into the 7700..8600 RMS
             * window the white/banded paths hold (worst deviation 235.9 disclosed). */
            if (e->pink) {
                int32_t nc_eff = (int32_t)(((uint32_t)e->nc * e->trim_q8 + 128u) >> 8);
                s = (e->ny * nc_eff) >> 4;
            } else {
                s = (e->ny * e->nc) >> 4;
            }
        } else if (e->zone == Z_IMD) {
            /* Dual-tone intermodulation disclosure probe (SMPTE-style): f1 = the knob
             * frequency, f2 = 7 kHz fixed, amplitudes 4:1 low:high. Sum-order proof:
             * each term <= 26214 / 6554 after >>15, the sum <= 32768. */
            e->ph += e->inc;
            e->ph2 += F2_INC;
            s = m15(sst_sin(e->ph), (int32_t)IMD_A1_Q15) + m15(sst_sin(e->ph2), (int32_t)IMD_A2_Q15);
        } else {                                     /* Z_SINE: the reference tone */
            e->ph += e->inc;
            /* A7: triangle option -- direct-index the committed TRIA[512] (Q15, exact
             * quarter peaks +/-32767, exact zero crossings, antisymmetry within +/-1 LSB,
             * all gated at generation). Same phase word, same indexing seat as sst_sin's
             * coarse term, so frequency behaviour is IDENTICAL; operand bound <= 32767
             * keeps every downstream m15 proof intact. Sine remains the ratified default
             * (flg_tri 0 => byte-identical path). */
            s = e->tri ? (int32_t)TRIA[e->ph >> 23] : sst_sin(e->ph);
        }
        /* envelope composition: every intermediate is <= 32768 * 32768 >> 15 = 32768
         * (int32 safe by the m15 operand proof above). P1 adds the polarity gain:
         * |pol_g| <= 32768 keeps the same bound; m15's int64 intermediate absorbs the
         * product, and m15(v, 32768) == v EXACTLY makes the resting path transparent. */
        v = m15(s, e->g_pat);
        v = m15(v, e->g_run);
        v = m15(v, e->g_lvl);
        v = m15(v, e->pol_g);          /* R1: unity at rest (byte-identical), signed crossfade in flight */
        xr = v;                                        /* A3 default: the transparent twin */
        /* ===== A3 DUAL-LEG INSTRUMENT (flg_ph_arm latched 1, TONAL voices only) =====
         * THE SHARED-GENERATOR LAW IN ITS STRONGEST FORM: ONE oscillator (e->ph, advanced
         * by e->inc exactly as the ratified path does) read at TWO SEATS -- the reference
         * seat ph (L leg, unchanged bytes) and the offset seat ph + PHASE_Q32[deg] (R
         * leg). A locked read-side offset makes relative drift MATHEMATICALLY IMPOSSIBLE
         * (both seats share every inc glide, every trim, every wrap); a second free
         * accumulator could only ever drift FROM the first, so the read-side seat IS the
         * owner's 'shared generator' promise perfected. NOT an all-pass guess: the offset
         * is the committed PHASE_Q32[361] table applied to the same waveform family, and
         * the 1-degree quantum promised on-page is honoured to the letter (the seat moves
         * in exact table steps; changes land at the envelope zero via the dip doctrine).
         * Scope honesty: NOISE (rng-stateful source) and IMD (deliberate dual-tone sum)
         * fall back to the mono-dual fill while armed -- a phase offset on those seats
         * would be theatre; TECHNICAL.md says so, the page note implies it.
         * Delay: INTEGER-sample ring (power-of-two, mask-indexed -- division-free ISR
         * path), post-envelope transport delay (the acoustic analogy: a longer PATH, not
         * a different programme). Warm-up outputs TRUE SILENCE until the delay budget is
         * earned back (filled >= dly_n gate), never stale audio from before the latch.
         * UNARMED (or non-tonal): xr == v => out[2i+1] == out[2i] EXACTLY -> the frozen
         * WAV contract is invariant BY CONSTRUCTION, not by luck. Budget: one extra table
         * lookup + four m15 + ring ops per sample WHILE ARMED; unarmed cost is one
         * perfectly-predicted branch plus the transparent assignment. Overflow audits:
         * pr wraps u32 naturally (= phase wrap); v/xr stay <= 32768 through the m15 chain
         * (ratified operand proof); nul_ref per half <= n*65536 << 2^64. */
        if (e->ph_on && (e->zone == Z_SINE || e->zone == Z_SWEEP || e->zone == Z_BURST)) {
            uint32_t pr = e->ph + e->ph_off_q32;       /* locked offset seat (u32 wrap ok) */
            int32_t sr = e->tri ? (int32_t)TRIA[pr >> 23] : sst_sin(pr);
            int32_t vr = m15(sr, e->g_pat);            /* SAME envelopes, SAME gains: one
                                                          programme, two seats */
            vr = m15(vr, e->g_run);
            vr = m15(vr, e->g_lvl);
            vr = m15(vr, e->pol_g);
            a3_dline[e->dline_wr] = (int16_t)sat16(vr);
            uint32_t rd_idx = (e->dline_wr + A3_DLINE_N - e->dly_n) & A3_DLINE_M;
            /* gate: sample #k+1-d exists iff k >= d (filled counts BEFORE this sample's
             * increment) -- '>=' is exact; '>' would force one needless zero at d==0 and
             * the transparent state must be transparent FROM THE FIRST SAMPLE */
            xr = (e->dline_filled >= (uint32_t)e->dly_n) ? (int32_t)a3_dline[rd_idx] : 0;
            e->dline_wr = (uint16_t)((e->dline_wr + 1u) & A3_DLINE_M);
            if (e->dline_filled < A3_DLINE_N) e->dline_filled++;
            int32_t sm = v + xr;                       /* linear-domain cancellation terms */
            nul_acc += (uint64_t)(sm < 0 ? -sm : sm);
            nul_ref += (uint64_t)((v < 0 ? -v : v) + (xr < 0 ? -xr : xr));
        }
        /* ===== B3 REW CHIRP (R leg ONLY; one-shot log sweep 20.0 -> 200.0 Hz) =====
         * Arbitration: the chirp OWNS the R leg while engaged (rew_xf > 0 or rising);
         * the A3 tool yields its shaping for the duration (documented priority: a
         * measurement stimulus outranks an adjustment instrument -- TECHNICAL.md §20.5).
         * Crossfade, both directions, ONE ramp shape: xf counts UP toward REW_XFADE
         * while the source is engaged and DOWN while released; the blend weight is
         * EXACT: w = xf/REW_XFADE = xf/1024 (power-of-two => shift, no division).
         * Blend: xr = v + ((cv - v) * xf >> 10) with cv the chirp sample through the
         * SAME envelope chain as the programme (g_pat/g_run/g_lvl/pol_g -- one truth,
         * two seats, A3 precedent): convex combination => |xr| <= max(|v|,|cv|) <=
         * 32768 through sat16 (NO overshoot possible; endpoint-exact at xf = 0 and
         * xf = REW_XFADE; floor bias <= 1 LSB INSIDE the ~23 ms fades only -- disclosed).
         * Overflow audit: |cv - v| <= 65536, xf <= 1024 => product <= 2^26 << 2^31.
         * Schedule walk: seg advances every CHIRP_DWELL samples; on the last segment's
         * completion the source releases (rew_done = 1) and the fade-out ramp carries
         * it home -- click-free at BOTH edges BY CONSTRUCTION, no shared-envelope dip
         * anywhere => the L leg (v/xl/out[2i]) is untouched byte-for-byte. That is the
         * mission's bitwise-identity witness, proven empirically by probes_b3
         * (array_equal on the decoded L channel), never assumed. During the release
         * fade the PHASE keeps advancing at the frozen segment's increment: the tail
         * is a decaying TONE at the release frequency, not a decaying offset.
         * rew_ph wraps u32 naturally (= phase wrap); the m15 chain bounds every
         * product as ratified. Unarmed cost: one perfectly-predicted branch (xf == 0
         * steady) + the transparent assignment above => frozen-contract path invariant
         * BY CONSTRUCTION. */
        if (e->rew_xf || (e->rew_on && !e->rew_done)) {
            uint32_t inc = CHIRP_INC[e->rew_seg];
            uint32_t pr = e->rew_ph;
            int32_t cs = sst_sin(pr);                   /* same waveform family as the seats */
            int32_t cv = m15(cs, e->g_pat);              /* SAME envelopes, SAME gains */
            cv = m15(cv, e->g_run);
            cv = m15(cv, e->g_lvl);
            cv = m15(cv, e->pol_g);
            if (e->rew_on && !e->rew_done) {
                e->rew_ph = pr + inc;                    /* u32 wrap = phase wrap */
                if (++e->rew_n >= CHIRP_DWELL) {
                    e->rew_n = 0;
                    if (e->rew_seg + 1u < CHIRP_NSEG) e->rew_seg++;
                    else { e->rew_done = 1; }            /* one-shot complete: release */
                }
                if (e->rew_xf < REW_XFADE) e->rew_xf++;  /* fade IN */
            } else if (e->rew_xf > 0) {
                e->rew_ph = pr + inc;                    /* keep singing through the fade */
                e->rew_xf--;                             /* fade OUT */
            }
            xr = v + (((cv - v) * (int32_t)e->rew_xf) >> 10);
        }
        /* ===== A9 XOV crossover (committed integer biquads; L=LOWPASS, R=HIGHPASS)
         * Unarmed: ZERO cost beyond one perfectly-predicted branch -- v/xr pass
         * through byte-identical, so the frozen-contract path is invariant BY
         * CONSTRUCTION (hello.wav golden re-verified at delivery). Armed: the
         * programme walks the committed chains PER LEG (L lowpass, R highpass --
         * the ratified complementary topology; the sigma/polarity law is disclosed
         * in TECHNICAL.md §20.6). Detector taps UPSTREAM stay RAW by design (the
         * calibrated estimators see the unfiltered programme; this is a listening
         * sandbox, not a measurement path -- honest niche framing). Arbitration:
         * NONE needed -- XOV shapes whatever plays; it owns no source. Arm/family/
         * corner changes ride the dip-gated envelope-zero latch (C5). */
        if (e->xov_on) {
            uint32_t xb = ((uint32_t)e->xov_fam * XOV_NCORN + e->xov_cnr) * XOV_NSECMAX * 5u;
            /* (int32_t*) casts: xst[2][2][4] is contiguous; xov_walk walks it
             * as flat section rows (5-coef stride / 4-state stride). The cast
             * is layout-proven, not a hope -- mirror-tested below. */
            v = xov_walk(XOV_LP_Q30 + xb, (int32_t *)e->xst[0], v, XOV_NSEG_MIRROR[e->xov_fam]);
            xr = xov_walk(XOV_HP_Q30 + xb, (int32_t *)e->xst[1], xr, XOV_NSEG_MIRROR[e->xov_fam]);
        }
        {
            int16_t xl = sat16(v);
            /* A3: sat16 -- NOT a bare (int16_t) cast. The cast WRAPS at the full-scale
             * edge (32768 -> -32768) while sat16 CLAMPS (32768 -> 32767): the frozen-
             * contract audit caught exactly that difference on z-a4_cta (R leg diverging
             * from L wherever the envelope chain hits 32768). sat16(xr) keeps the twin
             * byte-identical to xl BY CONSTRUCTION whenever xr == v. */
            int16_t x16 = sat16(xr);                 /* == xl unless the tool shapes */
            {   /* envelope telemetry for the speakers: a max, nothing else. Two integer ops per
                 * sample; the value published below is what the MAIN loop smooths and draws —
                 * the audio path computes no pixels and knows nothing about them. A3 widens
                 * the max across BOTH legs while armed (unarmed: x16 == xl, the max is
                 * unchanged BY CONSTRUCTION -- the frozen telemetry path survives). */
                uint32_t av = (uint32_t)(xl < 0 ? -xl : xl);
                uint32_t bv = (uint32_t)(x16 < 0 ? -x16 : x16);
                if (bv > av) av = bv;
                if (av > amp_max) amp_max = av;
            }
#ifdef SUBTEST_TRACE
            if (i == 0u) tr_half++;
            if (e->st != tr_st || e->zone != tr_zone) {
                tr_st = e->st; tr_zone = e->zone;
                tr_dump(e, "state");
            }
            if ((tr_half <= 24u && i < 24u) || ((tr_half & 127u) == 0u && i == 0u))
                fprintf(stderr, "[sm h%u i%u] ph=%u inc=%u s=%d gp=%d gr=%d gl=%d v=%d xl=%d "
                                "st=%u zone=%u lvlT=%d incT=%u\n",
                        tr_half, i, e->ph, e->inc, s, e->g_pat, e->g_run, e->g_lvl, v, (int)xl,
                        e->st, e->zone, e->g_lvl_tgt, e->inc_tgt);
#endif
            out[2u * i] = xl;                        /* explicit full fill: every frame of
                                                        every half is written — overrun-safe
                                                        per contract, no partial fills.
                                                        A3: L stays the REFERENCE leg byte-
                                                        for-byte; R carries the twin (== L
                                                        when the tool is off -- frozen
                                                        contract by construction). */
            out[2u * i + 1u] = x16;
        }
    }
    /* publish for the screen (UI-rate consumers only; 32-bit stores are atomic here,
     * the same discipline TWOOP ships with) */
    pub_inc = e->inc;
    /* A1: a freeze publishes bit0 TOO -- sound is genuinely out (the chase lane, the
     * quiet-check and the walker-arm guard all key on bit0 and must see a held tone as
     * alive), PLUS bit4 (16) names the held state for the head word and ctx caption. */
    pub_state = (e->st == ST_RUN ? 1u : 0u)
              | ((e->st == ST_HOME || e->st == ST_REL) ? 2u : 0u)
              | ((e->st == ST_DIPO || e->st == ST_DIPI) ? 4u : 0u)
              | (e->mf_act ? 8u : 0u)
              | (e->st == ST_FRZ ? (1u | 16u) : 0u)
              | (e->sub ? 32u : 0u);
    pub_semi = (uint32_t)e->trim + 12u;      /* biased for the screen (0..24) */
    pub_zone = e->zone;
    pub_amp = amp_max;                       /* the speakers' raw material (main loop only) */
    /* A3 UI-rate publishes (stores only; the sample path above is untouched -- the WAV sha
     * continuity proof covers this addition): the LATCHED seats (never mailbox wishes) and
     * the cancellation meter. One u64 division per rendered half -- control rate, bounded. */
    pub_ph_deg = e->ph_deg_l;
    pub_ph_dmp = e->dly_n;
    /* raw sums, saturated -- the division lives in the glyph (UI rate, 32-bit) */
    pub_nul_num = (nul_acc > 0xFFFFFFFFull) ? 0xFFFFFFFFu : (uint32_t)nul_acc;
    pub_nul_den = (nul_ref > 0xFFFFFFFFull) ? 0xFFFFFFFFu : (uint32_t)nul_ref;
    /* Two more UI-rate numeric publishes for the zone-status rail (stores only; the sample
     * path above is untouched — the WAV sha continuity proof covers this addition): */
    pub_sw = (e->zone == Z_SWEEP) ? (e->sw_pos > 65536u ? 1000u : e->sw_pos * 1000u / 65536u) : 0u;
    pub_bu = e->bu_wraps;
    /* B4: the CC7 level latch, own store (see declaration). Store-only, UI-rate consumer. */
    pub_mlact = e->ml_act ? 1u : 0u;
    /* B3: REW tool state + schedule progress (stores only, UI-rate consumer on the
     * REW page; the sample path above is untouched -- WAV sha continuity proof covers
     * this addition, exactly as pub_mlact/pub_sw did). State: 0=OFF 1=RUNNING 2=DONE;
     * RUNNING reflects SOUNDING truth -- an armed tool parked in pure idle (transport
     * stopped mid-sweep) reads OFF, never a lying RUNNING (house honesty law). Progress
     * = segment*100/NSEG as a UI-rate 32-bit divide (compiler strength-reduces the
     * constant divisor; pub_sw precedent); DONE pins to 100 so the row never reads 99
     * beside a completed schedule. */
    pub_rew_st = e->rew_done ? 2u
               : ((e->rew_on && !(e->st == ST_STOP && e->g_run <= 0)) ? 1u : 0u);
    pub_rew_prog = e->rew_done ? 100u : ((uint32_t)e->rew_seg * 100u) / CHIRP_NSEG;
    t0 = fm1_ticks() - t0;                           /* load telemetry, TWOOP's pattern; note the
                                                       host stub's ticks are synthetic (README) */
    if (t0 > load_peak) load_peak = t0;
}
/* @ENGINE_END */

/* ================================================================================================================
 * THE HOUSE LOOK — the SubFM-1 design language, implemented IN-APP for this build.
 *
 * WHY IN-APP: the ratified kit header (fm-1-subcore firmware/src/kit_ui.h + docs/DESIGN-LANGUAGE.md,
 * merged in subcore PR#6) is NOT present in the pinned tree this app builds against (tag
 * subcore-v0.3.1 = a2860a4 predates that merge; no tag carries it). Rather than fork the pin, the
 * app carries its own implementation of the RATIFIED patterns — the attribution law made for
 * exactly this: kit/site motifs inspire PATTERNS, pixels are ours (DESIGN-LANGUAGE.md §8 register).
 *
 * WHAT IS BORROWED (patterns, cited per the register rows) vs OURS (everything below):
 *  - palette: the four 20-token tables are the SubFM-1 SITE's CSS vars quantised to RGB565
 *    (spec §1.1; the site is the SSOT — q1/q4 froze the house table verbatim; tests/test_menu_math.py
 *    re-derives them from site/css/site.css so phone and synth cannot drift apart). The derivation
 *    RECIPE (integer blends from a few seeds) is the Felucca-line method, attribution row 2.
 *  - frame motif / chip / three-band skeleton / VU-climb ramp / HOUSE-RAMP hairline / backdrops /
 *    scanlines / rolling digits: component PATTERNS per spec §2 + §4.3, each row of the attribution
 *    register cited at the component. NO pixel array, curve sample or coordinate table is copied
 *    from Skiff/Felucca/kit art — geometry here is original (computed procedurally at draw time or
 *    generated offline by scripts/gen_tables.py).
 *  - WCAG posture inherited: the same text pairs the kit measured (house TEXT/BG 16.87, DIM/BG 9.70,
 *    chip-label-on-tint 6.91 documented deviation carried by the accessibility palettes) — the
 *    recipes below reproduce those exact mixes (12 % tint fill, 30 % lit row, BG_DEEP footer well).
 *
 * AUDIO PRECEDENCE (non-negotiable, docs/RULES.md + AUDIO-GUARANTEE-SPEC): EVERYTHING in this section
 * runs in app_main() ONLY. The audio ISR publishes numbers (pub_inc/pub_state/pub_semi/pub_zone/pub_amp)
 * and never draws; pixels yield to sound always. Budget truth (spec §timing, rebased on the corrected
 * 12 MHz figure): a 240x64 strip is ~20.5 ms over SPI, a full frame ~77 ms; the reactive-speaker strip
 * (240x60 ~= 19.2 ms) is redrawn at <= 25 fps AND only when its quantised state actually moved —
 * at rest the SPI bus is quiet. If a frame would overrun, DROP it (skip the tick), never delay audio.
 * ============================================================================================================ */

/* ---- tokens: the site palette at panel resolution (spec §1.1; values frozen verbatim, q1/q4) ---- */
enum {
    ST_BG = 0,        /* --bg       deep-indigo near-black: the ground                      */
    ST_BG_DEEP,       /* --bg-deep  wells, recessed margins, footer legibility well          */
    ST_PANEL,         /* --panel    raised panels/cards, the header strip                    */
    ST_LINE,          /* --line     hairlines, borders, dividers                             */
    ST_TEXT,          /* --text     primary text (lavender white)                            */
    ST_DIM,           /* --dim      secondary text, inactive states                          */
    ST_MAGENTA,       /* --accent   CHANNEL-magenta: the ONE active thing                    */
    ST_CYAN,          /* --cyan     semantic-glow cyan: info/version/page chips — never loud */
    ST_SUN,           /* --sun      sunset-orange: heat — large/decorative only              */
    ST_PEACH,         /* --peach    dusk-ramp light stop                                     */
    ST_OK,            /* --ok       success/teal: the RUN lamp                               */
    ST_BAD,           /* --bad      rec/error pink (unused here; kept for token-order parity) */
    ST_CHROME,        /* --chrome   chrome-neutral: bezels, rim-light, the hardware voice    */
    ST_INK,           /* --accent-ink deep-plum ink ON bright accents                        */
    /* derived — the Felucca blend recipe on the house palette (attribution row 2; spec §1.2): */
    ST_SURF,          /* mix(BG, magenta 12 %) — selected menu rows, card fills              */
    ST_MID,           /* mix(BG, text 70 %)    — labels, units                               */
    ST_DIM2,          /* mix(BG, text 42 %)    — inactive, fixed-by-design values            */
    ST_RULE,          /* mix(BG, text 18 %)    — 1 px dividers, faint gauge track            */
    ST_SEL,           /* mix(BG, magenta 80 %) — selection / gauge fill                      */
    ST_TINT,          /* mix(BG, magenta 12 %) — faint theme area (chip-fill recipe; = SURF) */
    ST_TOK_N
};
enum { ST_PAL_HOUSE = 0, ST_PAL_GREY, ST_PAL_MONO, ST_PAL_PAPER, ST_NPAL };

/* Generated offline from the site CSS vars with the runtime's own integer quantisation
 * (RGB565 = (r>>3)<<11 | (g>>2)<<5 | (b>>3)); the house table is the ratified frozen value.
 * Grey/Mono/Paper are the WCAG-gated accessibility palettes (q4) — ours to tune (spec §5). */
static const uint16_t ST_PAL_TABLE[ST_NPAL][ST_TOK_N] = {
    { /* HOUSE — the live site's vars, verbatim (SSOT: site/css/site.css :root) */
        0x0843, 0x0022, 0x1086, 0x316A, 0xEF5F, 0xB59A, 0xFB78, 0x675F,
        0xFC87, 0xFDCE, 0x5F5A, 0xFD16, 0xCE5C, 0x1822, 0x20A5, 0xAD37,
        0x6B4F, 0x3188, 0xCAD4, 0x20A5 },
    { /* GREY — low-vision/bright-stage: every pair >= 7:1 (spec §5, post-repair values) */
        0x1082, 0x0841, 0x18E4, 0x39C8, 0xF79E, 0xA535, 0xCEFC, 0xDE76,
        0xD657, 0xBEB9, 0xFFFF, 0xBDD8, 0xAD56, 0x2945, 0x39E8, 0x6B6E,
        0x39C7, 0xBDF8, 0x2945, 0xE6BA },
    { /* MONO — maximum contrast greyscale */
        0x0000, 0x0000, 0x18C3, 0x4228, 0xFFFF, 0xA514, 0xFFFF, 0xD6BA,
        0xBDF7, 0xCE59, 0xC638, 0xFFFF, 0xB596, 0x0000, 0x18E3, 0xB596,
        0x6B4D, 0x2965, 0xCE79, 0x18E3 },
    { /* PAPER — bright-stage inversion */
        0xF79D, 0xE71A, 0xFFDE, 0xACF1, 0x1084, 0x41EA, 0x5867, 0x0A4A,
        0x59C0, 0x6A42, 0x0A45, 0x7884, 0x39C9, 0xF79D, 0xE6BA, 0x41EA,
        0x9492, 0xCE58, 0x79CB, 0xE6BA }
};
static uint16_t st_pal[ST_TOK_N];
#define st_tok(t) (st_pal[(t)])

static void st_pal_set(uint32_t id)                 /* q4: the DISPLAY menu's palette option */
{
    uint32_t k;
    const uint16_t *src = ST_PAL_TABLE[id % ST_NPAL];
    for (k = 0; k < ST_TOK_N; k++)
        st_pal[k] = src[k];
}

/* Semantic tone aliases (round-4 chip taxonomy, spec §1.1): colour is NEVER the only cue —
 * every coloured chip carries its words (Skiff rule 9, adopted verbatim as house law). */
#define ST_T_INFO    st_tok(ST_CYAN)                /* version / state-info: chips, page marks */
#define ST_T_CHANNEL st_tok(ST_MAGENTA)             /* the ONE active thing: zone, menu, cursor */
#define ST_T_WARN    st_tok(ST_SUN)                 /* heat: pulse rings, hot dust cap          */
#define ST_T_STRUCT  st_tok(ST_CHROME)              /* bezels, rim-light, screws                */

/* ---- integer colour maths: signed intermediates (unsigned wrap corrupts darkening) ---- */
static uint16_t st_mix(uint16_t a, uint16_t b, uint32_t num, uint32_t den)  /* a toward b by num/den */
{
    int32_t ar = (int32_t)(a >> 11), ag = (int32_t)((a >> 5) & 63u), ab = (int32_t)(a & 31u);
    int32_t br = (int32_t)(b >> 11), bg = (int32_t)((b >> 5) & 63u), bb = (int32_t)(b & 31u);
    int32_t r, g, bl;
    if (!den)
        den = 1;
    r = ar + (br - ar) * (int32_t)num / (int32_t)den;
    g = ag + (bg - ag) * (int32_t)num / (int32_t)den;
    bl = ab + (bb - ab) * (int32_t)num / (int32_t)den;
    return (uint16_t)(((uint32_t)r & 31u) << 11 | ((uint32_t)g & 63u) << 5 | ((uint32_t)bl & 31u));
}

/* cubic ease-out over Q8 (spec §4.1): entrances settle and NEVER overshoot; linear only for
 * continuous loops. Curve SHAPE adopted per attribution row 1 (a cubic function — not proprietary
 * art); the LUT is generated offline by scripts/gen_tables.py (EASING) like every other constant. */
static uint32_t st_ease(uint32_t t)
{
    if (t > 255u)
        t = 255u;
    return EASING[(t * 16u + 128u) / 255u];
}

/* ---- reduced motion (spec §4.4, mandatory equivalence): the ANIM OFF pref. Every animation's
 * result IS the static composition — rolls snap, the speaker duo freezes at the level it shows,
 * ambient motion halts. An OFF screen is a complete, designed picture, never a degraded stub. */
static uint8_t st_anim_off;
static void st_anim_off_set(uint32_t on) { st_anim_off = on ? 1u : 0u; }

/* ---- integer geometry toolkit (used by the backdrops below AND the speakers further down):
 * exact integer square root, midpoint-circle outlines, isqrt disc fills. Geometry without
 * shipped tables (JIANT "todo por codigo") and without float (RULES.md). */
static int32_t st_isqrt(uint32_t v)
{
    int32_t lo = 0, hi, mid;
    if (v == 0)
        return 0;
    hi = v < 32767u ? (int32_t)v : 32767;         /* sqrt(v) <= max(v, 32767) for v >= 1 */
    while (lo < hi) {
        mid = (lo + hi + 1) >> 1;
        if (mid * mid <= (int32_t)v)
            lo = mid;
        else
            hi = mid - 1;
    }
    return lo;
}
/* circle outline: the classic midpoint walk with 8-way symmetry — O(r) pixel plots, pure integer. */
static void st_circ(int32_t cx, int32_t cy, int32_t r, uint16_t c)
{
    int32_t x = r, y = 0, err = 1 - r;
    if (r <= 0)
        return;
    while (x >= y) {
        cv_pset(cx + x, cy + y, c); cv_pset(cx - x, cy + y, c);
        cv_pset(cx + x, cy - y, c); cv_pset(cx - x, cy - y, c);
        cv_pset(cx + y, cy + x, c); cv_pset(cx - y, cy + x, c);
        cv_pset(cx + y, cy - x, c); cv_pset(cx - y, cy - x, c);
        y++;
        if (err < 0)
            err += 2 * y + 1;
        else {
            x--;
            err += 2 * (y - x + 1);
        }
    }
}
/* filled disc: row spans from st_isqrt (2r+1 rows, each one sqrt — trivial at these radii). */
static void st_disc(int32_t cx, int32_t cy, int32_t r, uint16_t c)
{
    int32_t dy, hw;
    if (r <= 0)
        return;
    for (dy = -r; dy <= r; dy++) {
        hw = st_isqrt((uint32_t)(r * r - dy * dy));
        cv_rect(cx - hw, cy + dy, (uint32_t)hw * 2u + 1u, 1, c);
    }
}

/* session-only DISPLAY preferences (v0.1 honesty posture retained: NOTHING is persisted —
 * store.h stays untouched, zero anchor risk; a power-off restarts gentle. Persisting them is
 * future work, documented either way in TECHNICAL.md). Declared up here because the speaker
 * strip reads the backdrop choice; the DISPLAY menu writes them. */
static uint8_t ui_vals[3] = {1, 0, 0};   /* animation ON / backdrop SUBTLE / palette HOUSE */
/* ---- B-WAVE schema-2 setup seats (main-loop-owned; persisted through the st_persist_t
 * keymap/cal_dv/actrim/soak_prog fields -- see the struct comment for the epoch-2
 * doctrine: old field offsets never move, EPOCH-1 records refuse loudly, three refusal
 * layers kept). Defaults ARE the honest starting states: ANCHOR keymap (shipped
 * semantics), UNCALIBRATED voltage estimate (refuses to guess), AC shelf OFF, LADDER
 * soak program. None of the four ever feeds the ISR directly: st_keymap branches the
 * main-loop key dispatcher, st_cal_dv/st_actrim scale the main-loop estimate readout,
 * st_soak_prog selects the main-loop soak program. ARM state and live soak PROGRESS
 * are deliberately NOT seats here -- an unattended loud automation must come back OFF
 * after power loss (A7 danger-mode doctrine extended), so they exist nowhere in the
 * persisted record: a structural refusal no code path can violate by accident. */
static uint8_t  st_keymap = 0;      /* 0 ANCHORS | 1 ISO 1/3-octave | 2 CHROMATIC sub-bass */
static uint16_t st_cal_dv = 0;      /* multimeter calibration at the 50 Hz reference, decivolts;
                                       0 = UNCALIBRATED (the estimate displays that fact, never
                                       a guessed number -- refusal culture applied to physics) */
static uint8_t  st_actrim = 0;      /* <20 Hz modeled AC-coupling shelf compensation 0=OFF 1=ON
                                       (approximation honesty stated on-page; gen_tables curve) */
static uint8_t  st_soak_prog = 0;   /* soak program preference 0=LADDER 1=NOISE 2=MIXED (B2) */

/* ---- b.1 device-frame motif <- hero-exhibit bezel: the "physical instrument" cue. Content sits
 * in a recessed BG_DEEP well, rim-lit on top, plain below, LINE border outside. Drawn ONCE per
 * page-change into the canvas — never per frame (a handful of rect fills ahead of one blit). */
static void st_box(int32_t x, int32_t y, int32_t w, int32_t h, uint16_t c)   /* 1 px outline */
{
    cv_rect(x, y, w, 1, c);
    cv_rect(x, y + h - 1, w, 1, c);
    cv_rect(x, y, 1, h, c);
    cv_rect(x + w - 1, y, 1, h, c);
}
static void st_frame_motif(int32_t x, int32_t y, int32_t w, int32_t h)
{
    cv_rect(x - 2, y - 2, w + 4, 2, st_tok(ST_BG_DEEP));        /* top overhang shadow   */
    cv_rect(x - 2, y + h, w + 4, 2, st_tok(ST_BG_DEEP));        /* bottom rim (plain)    */
    cv_rect(x - 2, y, 2, h, st_tok(ST_BG_DEEP));
    cv_rect(x + w, y, 2, h, st_tok(ST_BG_DEEP));
    st_box(x - 3, y - 3, w + 6, h + 6, st_tok(ST_LINE));        /* border just outside   */
    cv_rect(x - 2, y - 2, w + 4, 1, st_mix(st_tok(ST_CHROME), st_tok(ST_BG), 30, 100));  /* rim-light */
}

/* ---- b.3 chip <- round-4 chip taxonomy: the most-reused component (state pills, encoder-job
 * labels, page marks). 1 px outline in the tone, fill = mix(BG, tone, 12 %) (the T_TINT recipe),
 * label in the tone, and the halo substitute: a 1 px brighter inner row on the top edge carries
 * the "lit" cue (no cheap glow primitive on this panel). Measured pair ratios carry over from the
 * kit's WCAG table because the mixes are the kit's mixes (house magenta-on-tint 6.91:1 is the
 * ratified documented deviation — spec §5). */
static int32_t st_chip_w(const char *label) { return text_w(&FONT_S, label) + 10; }
static void st_chip(int32_t x, int32_t y, int32_t w, int32_t h, const char *label, uint16_t tone)
{
    int32_t tw = text_w(&FONT_S, label), lx, ly;
    cv_rect(x, y, w, h, st_mix(st_tok(ST_BG), tone, 12, 100));
    st_box(x, y, w, h, tone);
    cv_rect(x + 1, y + 1, w - 2, 1, st_mix(tone, st_tok(ST_TEXT), 30, 100));   /* lit inner row */
    lx = x + (w - tw) / 2;
    ly = y + (h - (int32_t)FONT_S.h) / 2;
    if (lx < x + 2)
        lx = x + 2;
    if (ly < y + 2)
        ly = y + 2;
    cv_text(lx, ly, &FONT_S, label, tone);
}

/* ---- b.9 footer HOUSE-RAMP hairline <- the site --ramp exactly: accent -> sun 50 % -> cyan,
 * three stops, integer blend along it. Skiff's ne_rule draws this kind of 3-stop neon rule —
 * pattern inspiration, OUR stops (house tokens), our interpolation (attribution row 5). */
static uint16_t st_ramp_at(uint32_t x, uint32_t w)
{
    uint32_t t = w > 1u ? x * 1000u / (w - 1u) : 0u;            /* 0..1000; x,w <= 240: no overflow */
    if (t <= 500u)
        return st_mix(st_tok(ST_MAGENTA), st_tok(ST_SUN), t * 2u, 1000u);
    return st_mix(st_tok(ST_SUN), st_tok(ST_CYAN), (t - 500u) * 2u, 1000u);
}
static void st_ramp_h(int32_t y, uint32_t w)
{
    int32_t i;
    for (i = 0; i < (int32_t)w; i++)
        cv_pset(i, y, st_ramp_at((uint32_t)i, w));
}

/* ---- b.6..b.8 backdrops (opt-in per q3: subtle house accents are the DEFAULT; the committed
 * hero motifs are a per-screen choice, offered in the DISPLAY menu). Procedural integer lines —
 * the JIANT "todo por codigo" lesson: DRAW, don't ship tables (attribution row 11). Circles come
 * from st_isqrt (below), stripes are a procedural widening-gap rule, star positions are our own
 * deterministic scatter arithmetic (deliberately NOT any borrowed coordinate table). */
enum { ST_BD_NONE = 0, ST_BD_GRID = 1, ST_BD_DUSK = 2, ST_BD_SUN = 4 };

static void st_bd_dusk(int32_t x, int32_t y, int32_t w, int32_t h)   /* the vertical sunset ramp */
{
    int32_t r;
    for (r = 0; r < h; r++) {
        uint32_t t = h > 1 ? (uint32_t)r * 100u / (uint32_t)(h - 1) : 0u;   /* 0..100 top->bottom */
        uint16_t c;
        if (t <= 40u)
            c = st_mix(st_tok(ST_PEACH), st_tok(ST_SUN), t * 2u + 1u, 81u);
        else if (t <= 75u)
            c = st_mix(st_tok(ST_SUN), st_tok(ST_MAGENTA), (t - 40u) * 2u + 1u, 71u);
        else
            c = st_mix(st_tok(ST_MAGENTA), st_tok(ST_BG), (t - 75u) * 4u + 1u, 101u);
        cv_rect(x, y + r, w, 1, c);
    }
}
static void st_bd_sun(int32_t cx, int32_t cy, int32_t R)             /* the striped sun, drawn not baked */
{
    int32_t dy, hw;
    /* dark rim first (BG_DEEP, two passes): without it the sun's own sunset ramp camouflages
     * against the dusk sky behind it — measured: the first fit rendered an invisible disc.
     * The rim makes the round silhouette read on ANY sky (sticker technique, our geometry). */
    st_circ(cx, cy, R + 2, st_tok(ST_BG_DEEP));
    st_circ(cx, cy, R + 1, st_tok(ST_BG_DEEP));
    for (dy = -R; dy <= R; dy++) {
        hw = st_isqrt((uint32_t)(R * R - dy * dy));                  /* integer circle: isqrt, no table */
        if (dy >= 6 && ((dy - 6) % 5) < ((dy - 6) / 5) + 1)
            continue;                                                /* stripe gaps, widening downward */
        {
            uint32_t t = (uint32_t)(dy + R) * 100u / (uint32_t)(2 * R);
            uint16_t c = t <= 50u ? st_mix(st_tok(ST_PEACH), st_tok(ST_SUN), t * 2u, 100u)
                                  : st_mix(st_tok(ST_SUN), st_tok(ST_MAGENTA), (t - 50u) * 2u, 100u);
            if (hw > 0)
                cv_rect(cx - hw, cy + dy, (uint32_t)hw * 2u + 1u, 1, c);
        }
    }
}
static void st_bd_grid(int32_t x, int32_t y, int32_t w, int32_t h)   /* the grid-horizon floor */
{
    int32_t cx = x + w / 2, hy = y + h / 2, hl = y + h - 1 - hy, i, j, sx;
    uint16_t faint = st_mix(st_tok(ST_BG), st_tok(ST_CHROME), 16, 100);
    for (i = -6; i <= 6; i++)                                        /* rays from the vanishing point */
        cv_line(cx, hy, cx + i * (w / 12), y + h - 1, faint);
    for (j = 0; j < 12; j++) {                                       /* rungs: perspective-spaced     */
        uint32_t u = (uint32_t)j * 1000u;
        uint32_t q = u * u / 1000u;                                  /* quadratic => closer toward the */
        int32_t ry = hy + (int32_t)((uint32_t)hl * q / 1000u);       /* viewer; static (no drift opted */
        uint32_t pct = 6u + u * 34u / 1000u;                         /* in for v0.x — the speakers are */
        uint16_t c = st_mix(st_tok(ST_BG), st_tok(ST_CHROME), pct, 100u);   /* the motion story)      */
        if (pct < 14u) {                                             /* ordered-dither the faintest rungs */
            for (sx = x; sx < x + w; sx++)                           /* (checker dropout kills 565     */
                if (((sx + ry) & 1) == 0)                            /*  banding — study §3.2 gap #2)  */
                    cv_pset(sx, ry, c);
        } else {
            cv_rect(x, ry, w, 1, c);
        }
    }
}
static void st_backdrop(uint32_t style, int32_t x, int32_t y, int32_t w, int32_t h)
{
    if (style & ST_BD_DUSK)
        st_bd_dusk(x, y, w, h);
    if (style & ST_BD_SUN) {
        if (!(style & ST_BD_DUSK))
            st_bd_dusk(x, y, w, h);                                  /* the sun sits ON a dusk sky */
        st_bd_sun(x + w / 2, y + h * 2 / 5, 13);
    }
    if (style & ST_BD_GRID)
        st_bd_grid(x, y, w, h);
}

/* ---- b.7 scanline texture <- every-Nth-row dimming (period-appropriate, cheap). Mechanism
 * pattern from CUdGEL's row conversion (reference row 12; vendor-lineage CODE never enters);
 * house treatment q2 RATIFIED: scanlines ON for BACKDROPS/visualisers only, OFF for text-dense
 * bands (legibility floor + the site's moire caution). Call AFTER the backdrop, BEFORE content. */
static void st_scanlines(int32_t y0, int32_t y1, uint32_t n, uint32_t dim_pct)
{
    int32_t y, x;
    uint32_t keep = dim_pct > 90u ? 10u : 100u - dim_pct;
    if (!n)
        n = 3u;
    for (y = y0; y < y1 && y < (int32_t)cv_h; y++) {
        if (y < 0 || (uint32_t)(y - y0) % n != n - 1u)
            continue;
        for (x = 0; x < (int32_t)cv_w; x++) {
            uint32_t idx = (uint32_t)y * cv_w + (uint32_t)x;
            uint16_t c = swap16(cv_px[idx]);
            uint32_t r = (c >> 11) * keep / 100u, g = ((c >> 5) & 63u) * keep / 100u, b = (c & 31u) * keep / 100u;
            cv_px[idx] = swap16((uint16_t)((r << 11) | (g << 5) | b));
        }
    }
}

/* ---- c.3 rolling-digit readout: the signature "beautiful FM-1" move (spec §4.3), owned here as
 * an in-app primitive. Rules ADAPTED per attribution row 1 (Felucca, GPL-3.0-only): 9 frames
 * (~135 ms at the ~15 ms main-loop frame), ones place first, each place one frame later, ALL
 * ending together ON A FRAME EQUAL TO THE STATIC RENDER; retarget mid-roll; snap to static when a
 * change lands within 3 frames (~45 ms), when the shape/length changes, or on page change. The
 * static branch IS cv_text — equality is by construction, and the filmstrip's last frame plots
 * every place at its landed offset (off = 32 => rows land at gy), i.e. the same pixels cv_text
 * would draw (verified visually on the host renders; the golden-hash technique is row 7).
 * Tabular FONT_L (Share Tech Mono 32 px, q6): uniform 16 px advance verified in the font header
 * (FONT_L_ADV all 16), ink inside the cell — places never bleed. THE ISR NEVER DRAWS: tick from
 * the main loop, on a wall-clock gate (fm1_ms), so host and device agree frame-for-frame. */
#define ST_ROLL_FRAMES 9u
#define ST_ROLL_SNAP   3u
#define ST_ROLL_LEN    16
typedef struct {
    char cur[ST_ROLL_LEN + 1];          /* the value now shown (settled)   */
    char prev[ST_ROLL_LEN + 1];         /* the value it rolled from        */
    uint8_t nd, np;                     /* lengths of cur / prev           */
    uint8_t span;                       /* highest staggered place index   */
    uint16_t frame, total;              /* ticks elapsed / ticks this roll */
    uint8_t active;
} st_roll_t;
static st_roll_t st_roll;

static void st_scpy(char *d, const char *s, uint32_t n)   /* n bytes + NUL; no libc string deps */
{
    uint32_t k;
    for (k = 0; k < n; k++)
        d[k] = s[k];
    d[n] = 0;
}
static uint32_t st_slen(const char *s, uint32_t max)
{
    uint32_t n = 0;
    while (n < max && s[n])
        n++;
    return n;
}
static uint32_t st_seq(const char *a, const char *b, uint32_t n)
{
    uint32_t k;
    for (k = 0; k < n; k++)
        if (a[k] != b[k])
            return 0;
    return 1;
}

/* Set the field's value. 1 = a roll started; 0 = nothing moved OR it snapped straight to static
 * (ANIM OFF, length/shape change, retarget inside the snap window, or an empty field at boot). */
static int32_t st_roll_set(const char *value)
{
    uint32_t k, n, hi = 0;
    n = st_slen(value, ST_ROLL_LEN);
    if (n == st_roll.nd && n == st_roll.np && st_seq(st_roll.cur, value, n))
        return 0;                                          /* nothing moved */
    if (st_anim_off || st_roll.nd == 0 || n != st_roll.nd ||
        (st_roll.active && st_roll.frame <= (uint16_t)ST_ROLL_SNAP)) {
        st_scpy(st_roll.cur, value, n);
        st_roll.nd = (uint8_t)n;
        st_scpy(st_roll.prev, st_roll.cur, n);
        st_roll.np = (uint8_t)n;
        st_roll.span = 0;
        st_roll.frame = 0;
        st_roll.total = 0;
        st_roll.active = 0;
        return 0;
    }
    st_scpy(st_roll.prev, st_roll.cur, st_roll.nd < n ? st_roll.nd : n);   /* prev -> cur, ones first */
    st_roll.np = (uint8_t)(st_roll.nd < n ? st_roll.nd : n);
    st_scpy(st_roll.cur, value, n);
    st_roll.nd = (uint8_t)n;
    for (k = 0; k < n; k++) {                              /* stagger = place index from the RIGHT */
        uint32_t place = n - 1u - k;
        char oc = place < (uint32_t)st_roll.np ? st_roll.prev[(uint32_t)st_roll.np - 1u - place] : 0;
        if (oc != st_roll.cur[k] && place > hi)
            hi = place;                                    /* last place that actually moves */
    }
    st_roll.span = (uint8_t)hi;
    st_roll.total = (uint16_t)(ST_ROLL_FRAMES + hi);
    st_roll.frame = 0;
    st_roll.active = 1;
    return 1;
}
static void st_roll_snap(void)                             /* page change / instant settle */
{
    st_roll.np = st_roll.nd;
    st_scpy(st_roll.prev, st_roll.cur, st_roll.nd);
    st_roll.active = 0;
    st_roll.frame = 0;
    st_roll.total = 0;
    st_roll.span = 0;
}
/* Step the animation. Call ONCE per wall-clock-gated pass (~16 ms => 9 frames ~= 135 ms). Under
 * budget pressure SKIP the tick — pixels never block sound; the roll just takes a pass longer.
 * Frame counts 1..total: the frame AT total has every place fully landed (film offset 32) and IS
 * the static composition; the NEXT tick settles the field. */
static void st_roll_tick(void)
{
    if (st_roll.active) {
        st_roll.frame++;
        if (st_roll.frame > st_roll.total) {
            st_scpy(st_roll.prev, st_roll.cur, st_roll.nd);
            st_roll.np = st_roll.nd;
            st_roll.active = 0;
            st_roll.frame = 0;
            st_roll.total = 0;
            st_roll.span = 0;
        }
    }
}
static int32_t st_roll_active(void) { return (int32_t)st_roll.active; }
static void st_roll_init(void)
{
    st_roll.cur[0] = 0;
    st_roll.prev[0] = 0;
    st_roll.nd = 0;
    st_roll.np = 0;
    st_roll.span = 0;
    st_roll.frame = 0;
    st_roll.total = 0;
    st_roll.active = 0;
}

/* One glyph row of a face, alpha-blended exactly like cv_text (4-bit nibbles, 16-step ramp).
 * CONTRACT: y_screen is the SCREEN ROW where glyph row `gy` lands — the caller carries the row
 * (static paths pass y+gy, the filmstrip passes y+vr); this helper only picks the data row and
 * plots it. (Caught in vision-check: passing bare y collapsed all 32 rows onto one line — the
 * filmstrip call sites were right, the static sub-branches were not; fixed here for good.)
 * The pen math x - pad + gx matches cv_text exactly, so the roll's landed frame and the static
 * render cannot disagree. */
static void st_glyph_row(const felucca_font_t *f, uint32_t gi, int32_t x, int32_t y_screen,
                         int32_t gy, const uint16_t *ramp)
{
    uint32_t w = f->bw[gi], bpr = (w + 1u) / 2u, gx;
    const uint8_t *gd = f->data + f->off[gi] + (uint32_t)gy * bpr;
    for (gx = 0; gx < w; gx++) {
        uint32_t v = gd[gx / 2u];
        v = (gx & 1u) ? (v & 15u) : (v >> 4);
        if (v)
            cv_pset(x - (int32_t)f->pad + (int32_t)gx, y_screen, ramp[v]);
    }
}
/* Draw the field. x_right = right edge of the readout (places lay out right-to-left, tabular
 * 16 px), y = top of the 32 px cell band, c = ink, bg = what animated cells clear to (the roll
 * OWNS its strip: clip-to-value-strip law). Returns the left edge. Inactive / ANIM OFF: the plain
 * static render — the roll's last frame produces THESE EXACT PIXELS (by construction, above). */
static int32_t st_roll_draw(int32_t x_right, int32_t y, uint16_t c, uint16_t bg)
{
    uint32_t k, a;
    uint16_t ramp[16];
    uint32_t r = c >> 11, g = (c >> 5) & 63u, b = c & 31u;
    int32_t n = (int32_t)st_roll.nd, x_left;
    if (n <= 0)
        return x_right;
    x_left = x_right - n * 16;
    for (a = 0; a < 16u; a++)                              /* cv_text's ramp, rebuilt per call */
        ramp[a] = (uint16_t)(((r * a / 15u) << 11) | ((g * a / 15u) << 5) | (b * a / 15u));
    if (!st_roll.active || st_anim_off) {
        cv_text(x_left, y, &FONT_L, st_roll.cur, c);
        return x_left;
    }
    for (k = 0; k < (uint32_t)n; k++) {
        int32_t cx = x_left + k * 16;                      /* place k from the LEFT */
        uint32_t stagger = (uint32_t)n - 1u - (uint32_t)k; /* place index from the RIGHT */
        uint32_t pk, tq, gi;
        int32_t off, gy, vr;
        char nc = st_roll.cur[k];
        char oc = stagger < (uint32_t)st_roll.np ? st_roll.prev[(uint32_t)st_roll.np - 1u - stagger] : 0;
        if (oc == nc) {                                    /* unchanged place: static, no film */
            cv_rect(cx, y, 16, 32, bg);
            if (nc) {
                gi = glyph(&FONT_L, (uint8_t)nc);
                for (gy = 0; gy < (int32_t)FONT_L.h; gy++)
                    st_glyph_row(&FONT_L, gi, cx, y + gy, gy, ramp);   /* row-carried: y+gy */
            }
            continue;
        }
        if (st_roll.frame <= stagger) {                    /* this place has not started yet */
            cv_rect(cx, y, 16, 32, bg);
            if (oc) {
                gi = glyph(&FONT_L, (uint8_t)oc);
                for (gy = 0; gy < (int32_t)FONT_L.h; gy++)
                    st_glyph_row(&FONT_L, gi, cx, y + gy, gy, ramp);   /* row-carried: y+gy */
            }
            continue;
        }
        pk = st_roll.frame - stagger;
        if (pk > (uint32_t)ST_ROLL_FRAMES)
            pk = (uint32_t)ST_ROLL_FRAMES;
        tq = pk * 255u / (uint32_t)ST_ROLL_FRAMES;
        off = (int32_t)((st_ease(tq) * 32u + 128u) / 255u);   /* 0..32 px film offset */
        cv_rect(cx, y, 16, 32, bg);                        /* the cell IS the clip */
        /* filmstrip: old glyph on film rows 0..31, new on 32..63; the viewport shows film rows
         * [off, off+32) — old exits up, new enters from below. At off = 32 the new glyph lands
         * at rows [gy] — exactly the static composition. */
        if (oc) {
            gi = glyph(&FONT_L, (uint8_t)oc);
            for (gy = 0; gy < (int32_t)FONT_L.h; gy++) {
                vr = gy - off;
                if (vr >= 0 && vr < 32)
                    st_glyph_row(&FONT_L, gi, cx, y + vr, gy, ramp);
            }
        }
        if (nc) {
            gi = glyph(&FONT_L, (uint8_t)nc);
            for (gy = 0; gy < (int32_t)FONT_L.h; gy++) {
                vr = 32 + gy - off;
                if (vr >= 0 && vr < 32)
                    st_glyph_row(&FONT_L, gi, cx, y + vr, gy, ramp);
            }
        }
    }
    return x_left;
}

/* ================================================================================================================
 * THE TWO SPEAKERS — original geometry, reactive to what the engine is REALLY doing.
 *
 * Design law (owner directive): the cones visualise the signal — louder/bigger low end => deeper
 * swing; bursts => punch rings; silence => settled cones with a slow idle breathe. Two stylised
 * cabinets flank the readout's lower band; every pixel is drawn from integer geometry written
 * here (midpoint circles, isqrt discs, procedural stripes) — the synthwave cabinet vocabulary is
 * cited as pattern inspiration only (attribution row 5: "our own pixel drawings", honoured).
 *
 * Signal path (audio precedence, house law 1 + 4): the ISR publishes pub_amp = the loudest |sample|
 * of each rendered half (two integer ops per sample, no drawing, no allocation). THIS loop eases
 * toward it with fixed-point attack/release and the slstep minimum-step floor (the measured dead-
 * zone trap: a bare >> shift stalls forever short of target — the engine's own glide machinery
 * proved it, the speaker envelope proves it again here, mirrored in tests/test_menu_math.py).
 * Attack /4 per tick: the cone answers almost at once. Release /16 per tick plus a linear pull
 * near silence: the deep, slow settle that makes low end feel heavy. Burst onsets cross the
 * threshold between ticks => a punch ring spawns (3 slots, 6-tick life, expanding + fading).
 * At rest: a triangle-wave breathe (<= 2 px) keeps the cabinets alive without ever moving a
 * numeral. ANIM OFF: the envelope snaps to target, no rings, no breathe — the static composition.
 *
 * Cost truth [E — arithmetic from the corrected 12 MHz budget; device timing is owner-bench V5]:
 * the duo lives in ONE 240x60 strip ~= 19.2 ms of SPI when redrawn; redraws are gated to <= 25 fps
 * AND to quantised-state changes (envelope step 8 milli, breathe px, ring ages), so a steady tone
 * or silence costs ZERO bus traffic after settling. Audio never waits: the strip blit is async
 * (LCD_IDLE keeps input alive through the DMA) and every tick is droppable.
 * ============================================================================================================ */

#define SPK_TICK_MS   40u      /* the duo's ceiling: 25 fps (house: live regions <= 30 fps)     */
#define SPK_ATK_SH    2u       /* attack /4 per tick                                            */
#define SPK_REL_SH    4u       /* release /16 per tick — the slow settle                        */
#define SPK_PULSE_TR  150u     /* rising-edge threshold (milli) that spawns a punch ring:
                                  ~-16 dB — a real hit at any musical level crosses it, a
                                  quiet room tone does not (measured against the default
                                  -10.2 dB tone: its envelope sits near 310 milli)         */
#define SPK_COOLDOWN  4u       /* ticks between punches                                         */
#define SPK_PULSE_LIFE 8u      /* ticks a punch ring lives (r3: 6->8 — measured: at life 6 the
                                  ring died before the faded-state sample shot could catch it;
                                  the escape tail needs room to read WHILE outside the cabinet) */
#define SPK_PULSE_RMAX 64      /* radius cap: hold-at-max-then-dissolve past this (r3 measured:
                                  uncapped r76+ arcs from the two cones collide across the 30 px
                                  gap and merge into a washed band that reads as noise)        */
#define SPK_CAB_W     84       /* cabinet geometry (ours): two 84x56 cabinets in the 240x60 strip,
                                  leaving a 30 px sky gap between them — measured fit: the striped
                                  sun (R 13) reads as a round silhouette ONLY inside that gap
                                  (first build: a wider pair buried the sun's limbs behind the
                                  cabinets and it read as a column — vision-checked)             */
#define SPK_CAB_H     56
#define SPK_CONE_R    20       /* surround radius; the furniture ring the glow rides on     */
#define SPK_DISC_R0   8        /* driver disc at rest; the ladder below climbs to 18 px at
                                  full scale — review r3 D1: FOUR visibly distinct rungs
                                  (8/11/14/18 at the probe-measured envelope levels
                                  0/308/520/1000 milli), chunky steps ARE the cue            */
#define SPK_LADDER_MID 520     /* the piecewise knee: disc 8->14 across [0,520), 14->18 above */
#define SPK_GLOW_ON   200      /* rim tier 1 (ember onset, ~ -17 dB): the DEFAULT tone level
                                  (~308 milli) sits INSIDE this tier — rest carries NO rim,
                                  playing always shows onset (review r3 D1: graded rungs)     */
#define SPK_T2_ON     450      /* rim tier 2: 2 px thick, clearly-present ember (mid ~520)    */
#define SPK_T3_ON     750      /* rim tier 3: near-pure SUN + halo ring + thickened passes    */
#define SPK_CORE_ON   900      /* white-hot cap core: ONLY the 0.0 dB ceiling reaches it —
                                  a distinct step AT the top of the scale, not a slope end    */

static uint32_t st_env;                    /* smoothed envelope, 0..1000 milli of full scale.
                                              LINEAR metering from here to pixels (house VU-column
                                              discipline: meters are linear, entrances ease — the
                                              first build shaped this through the cubic ease-out
                                              and SATURATED: by the default -10 dB tone (~310
                                              milli) the visual was already at 67 %, compressing
                                              the whole musical range into 1-2 px steps (measured;
                                              TECHNICAL.md G9). Raw milli drives geometry AND colour
                                              directly now; EASING stays the roll filmstrip's curve. */
static uint32_t st_tgt_prev;               /* previous tick's target (rising-edge detector)     */
static uint32_t st_cool;                   /* punch-ring cooldown, in ticks                     */
static uint32_t st_breath;                 /* idle-breathe phase 0..63 (triangle period)        */
static uint8_t st_palive[3], st_paage[3];  /* punch rings: live flag + age in ticks             */

/* The envelope tick — MAIN LOOP ONLY, wall-clock gated by the caller (SPK_TICK_MS). */
static void st_speaker_tick(void)
{
    uint32_t target = pub_amp * 1000u / 32768u;    /* u32: pub_amp <= 32768 -> <= 32,768,000 */
    uint32_t i;
    if (st_anim_off) {                             /* reduced motion: the static picture IS the level */
        st_env = target;
        st_tgt_prev = target;
    } else {
        int32_t d = (int32_t)target - (int32_t)st_env;
        if (d != 0) {
            int32_t st = slstep(d, d > 0 ? (int32_t)SPK_ATK_SH : (int32_t)SPK_REL_SH);
            if (d < 0 && st_env < 256u)
                st -= 6;                           /* linear pull near silence: bounded settle */
            {
                int32_t nv = (int32_t)st_env + st;
                if (nv < 0)
                    nv = 0;
                if (nv > 1000)
                    nv = 1000;
                st_env = (uint32_t)nv;
            }
        }
        /* punch rings on rising edges — a burst's first cycle lifts the envelope clean over the
         * threshold between ticks, so the ring lands with the hit; cooldown keeps noise crests from
         * machine-gunning rings. */
        if (st_cool)
            st_cool--;
        if (st_tgt_prev < SPK_PULSE_TR && target >= SPK_PULSE_TR && !st_cool) {
            for (i = 0; i < 3u; i++)
                if (!st_palive[i]) {
                    st_palive[i] = 1;
                    st_paage[i] = 0;
                    break;
                }
            st_cool = SPK_COOLDOWN;
        }
        st_tgt_prev = target;
        for (i = 0; i < 3u; i++)
            if (st_palive[i] && ++st_paage[i] > SPK_PULSE_LIFE)
                st_palive[i] = 0;
        /* idle breathe: the phase advances only while the cones are near rest, so playback never
         * fights the signal; the amplitude gate below hides any frozen phase on re-entry. */
        if (st_env < 80u)
            st_breath = (st_breath + 1u) & 63u;
    }
}
static uint32_t st_breath_px(void)                /* 0..2 px, only at rest, never under ANIM OFF */
{
    uint32_t tri;
    if (st_anim_off || st_env >= 80u)
        return 0;
    tri = st_breath < 32u ? st_breath : 63u - st_breath;
    return tri >> 4;
}
static uint32_t st_pulse_sig(void)                /* packed ring state for the redraw gate */
{
    uint32_t s = 0;
    uint32_t i;
    for (i = 0; i < 3u; i++)
        s |= (uint32_t)(st_palive[i] ? (st_paage[i] + 1u) : 0) << (i * 4u);
    return s;
}

/* One cabinet at (x, y) in strip coordinates: bezel (frame-motif pattern), panel face, corner
 * screws (the hardware voice), a vent slot, and the driver: surround furniture, a FILLED disc
 * whose mass scales with level, a dust cap that heats, the tiered orange glow, and any live
 * punch rings (which spill past the bezel — the glow escaping the cabinet is the point).
 * exc = 0..1000 raw smoothed envelope (LINEAR metering — see st_env); br = breathe px.
 * Colour maths note (caught in review): every st_mix() fraction here is num/den <= 1 — an
 * over-scaled numerator wraps the RGB mask fields and paints garbage (measured: the first
 * build's cones came out cyan from exc*6/100 = 60x overshoot). Percentages stay percentages. */
static void st_cab(int32_t x, int32_t y, uint32_t exc, uint32_t br, uint32_t flash)
{
    int32_t cx = x + SPK_CAB_W / 2, cy = y + 27, i;
    uint32_t r_disc, r_cap, fade;
    int32_t thick, halo_r;
    uint16_t c_fill, c_cap, gc, hc;
    /* bezel: recessed well + outside border + top rim-light (b.1 pattern, our numbers).
     * `flash` = a punch ring is at birth-age <= 1: the cabinet ITSELF lights up (border in
     * SUN) — review r3: with the ring alone, a burst hit scored 1/10 'just happened' because
     * the envelope-driven cone stack owns the same radial neighbourhood; the striking-body
     * flash is the unmistakable event register (and it costs zero extra strips: one token
     * swap inside the existing bezel draw). */
    cv_rect(x - 2, y - 2, SPK_CAB_W + 4, 2, st_tok(ST_BG_DEEP));
    cv_rect(x - 2, y + SPK_CAB_H, SPK_CAB_W + 4, 2, st_tok(ST_BG_DEEP));
    cv_rect(x - 2, y, 2, SPK_CAB_H, st_tok(ST_BG_DEEP));
    cv_rect(x + SPK_CAB_W, y, 2, SPK_CAB_H, st_tok(ST_BG_DEEP));
    st_box(x - 3, y - 3, SPK_CAB_W + 6, SPK_CAB_H + 6,
           flash ? st_tok(ST_SUN) : st_tok(ST_LINE));
    cv_rect(x - 2, y - 2, SPK_CAB_W + 4, 1, st_mix(st_tok(ST_CHROME), st_tok(ST_BG), 30, 100));
    /* face + screws + vent */
    cv_rect(x, y, SPK_CAB_W, SPK_CAB_H, st_tok(ST_PANEL));
    for (i = 0; i < 4; i++)
        cv_rect(x + 3 + (i & 1) * (SPK_CAB_W - 8), y + 3 + (i >> 1) * (SPK_CAB_H - 8), 2, 2,
                st_mix(st_tok(ST_CHROME), st_tok(ST_BG), 40, 100));
    cv_rect(x + (SPK_CAB_W - 36) / 2, y + 50, 36, 3, st_tok(ST_BG_DEEP));   /* centred vent slot */
    /* the driver — GRADED LADDER (owner review r3, D1): filled-disc mass on a piecewise ramp
     * hitting FOUR visibly distinct rungs at the probe-measured envelope levels — 8 px at
     * rest, 11 at the default -10 dB tone (~308 milli), 14 at mid (~520), 18 at the 0 dB
     * ceiling (~1000). Rim luminance is STAGED IN HARD TIERS (ember onset 200 — the default
     * tone ALWAYS shows onset, so rest-vs-playing never collapses; 2 px-thick ember from 450;
     * near-pure SUN + halo from 750), and the cap carries a white-hot CORE step at >=900 that
     * ONLY the ceiling reaches. Silence = small cool disc, NO rim, dim cap. Every adjacent
     * rung differs in radius AND light AND colour — the gradient survives whole-frame
     * classification, neutral eyes, and the cabinet-mask audit table alike. */
    st_circ(cx, cy, SPK_CONE_R, st_mix(st_tok(ST_LINE), st_tok(ST_CHROME), 25, 100));   /* surround */
    r_disc = (exc < SPK_LADDER_MID)
               ? (SPK_DISC_R0 + exc * 3u / 260u)                       /* 8 -> 14 over [0,520)  */
               : (14u + (exc - SPK_LADDER_MID) / 120u);                /* 14 -> 18 over [520,..] */
    r_disc += br;
    r_cap  = 3u + exc * 7u / 1000u + br;
    /* fill warmth: mildly quadratic emphasis (review r3 D1: the MID rung must already read
     * warm-magenta, not save all the saturation for the ceiling). ~25 % at the default tone,
     * ~46 % at mid, saturated at the 0 dB ceiling. All integer; exc*exc*20 <= 2e7 fits u32. */
    c_fill = st_mix(st_tok(ST_LINE), st_tok(ST_MAGENTA),
                    exc * 80u / 1000u + exc * exc * 20u / 1000000u > 100u ? 100u
                          : exc * 80u / 1000u + exc * exc * 20u / 1000000u,
                    100u);
    st_disc(cx, cy, (int32_t)r_disc, c_fill);                                          /* the mass */
    st_circ(cx, cy, (int32_t)r_disc, st_mix(c_fill, st_tok(ST_TEXT), 30, 100));        /* silhouette */
    if (exc < SPK_CORE_ON)
        c_cap = exc < 200u ? st_tok(ST_DIM2)
                           : st_mix(st_tok(ST_DIM2), st_tok(ST_SUN), (exc - 200u) * 100u / 700u, 100u);
    else
        c_cap = st_mix(st_tok(ST_SUN), st_tok(ST_TEXT), (exc - SPK_CORE_ON) * 100u / 100u, 100u);
                                                                 /* the ceiling's white-hot step */
    st_disc(cx, cy, (int32_t)r_cap, c_cap);                                            /* cap */
    if (exc >= SPK_GLOW_ON) {                                                /* staged rim glow */
        thick = 1; halo_r = 0; hc = 0;
        if (exc < SPK_T2_ON) {
            fade = 60u - (exc - SPK_GLOW_ON) * 15u / 250u;         /* tier 1: 60 -> 45 % thin   */
        } else if (exc < SPK_T3_ON) {
            fade  = 40u - (exc - SPK_T2_ON) * 12u / 300u;          /* tier 2: 40 -> 28 %, thick */
            thick = 2;
        } else {
            fade  = 24u - (exc - SPK_T3_ON) * 16u / 250u;          /* tier 3: 24 -> 8 %, blazing */
            thick = 2;
            halo_r = SPK_CONE_R + 3;
            hc = st_mix(st_tok(ST_SUN), st_tok(ST_BG), 45u - (exc - SPK_T3_ON) * 30u / 250u, 100u);
        }
        gc = st_mix(st_tok(ST_SUN), st_tok(ST_BG), fade, 100u);
        st_circ(cx, cy, SPK_CONE_R, gc);
        if (thick >= 2)
            st_circ(cx, cy, SPK_CONE_R + 1, gc);                   /* the thickness IS the tier */
        if (halo_r)
            st_circ(cx, cy, halo_r, hc);                           /* halo rides outside the rim */
    }
    /* punch rings: expand 8 px/tick up to SPK_PULSE_RMAX, then HOLD and dissolve (fade
     * age*8); drawn last so they ride over everything. Review r3 tuned these by probe-
     * measured lifecycle dumps + neutral-vision verdicts on each candidate frame:
     *   - YOUNG rings (age <= 2) get the event treatment: THREE passes of thickness plus a
     *     BG_DEEP separation groove on the outer edge (the sun's proven sticker technique,
     *     G7) — a fresh ring must never read as part of the 1-px furniture stack; measured:
     *     thin early rings were scored "brackets/decoration, 2/10" while the sound was
     *     still RUNNING, which is backwards for a hit cue;
     *   - mid-life (age 3..5) keeps two passes; the tail (age > 5) goes thin and single;
     *   - fade age*8 (was *12): at *12 the age-7 ring hit 84 % fade — physically present,
     *     perceptually gone; the aftermath exhibit needs a VISIBLE tail;
     *   - radius cap 64: uncapped r76+ arcs from the two cones collide across the 30 px gap
     *     and merge into a washed band (measured) — hold-at-max-then-dissolve stays legible. */
    for (i = 0; i < 3; i++)
        if (st_palive[i]) {
            uint16_t pc = st_mix(st_tok(ST_SUN), st_tok(ST_BG), st_paage[i] * 8u, 100u);
            int32_t pr = SPK_CONE_R + 6 + (int32_t)st_paage[i] * 8;   /* born 6 px CLEAR of the
                                                                          surround: review r3 measured
                                  the merge — during a burst the envelope peaks per cycle (~715
                                  milli -> cone r15 + tier-2 ember at r20-21), and a ring born at
                                  r28 sat 7 px off the ember, so the whole stack collapsed into
                                  one 'driver motif' read (vision verdict 1/10). Real air between
                                  event and furniture is what makes it read as an event.       */
            if (pr > (int32_t)SPK_PULSE_RMAX)
                pr = (int32_t)SPK_PULSE_RMAX;
            if (st_paage[i] <= 2u) {
                st_circ(cx, cy, pr + 3, st_tok(ST_BG_DEEP));         /* the groove: separation */
                st_circ(cx, cy, pr, pc);
                st_circ(cx, cy, pr + 1, pc);
                st_circ(cx, cy, pr + 2, pc);                         /* 3-px event band      */
            } else {
                st_circ(cx, cy, pr, pc);
                if (st_paage[i] <= 5u)
                    st_circ(cx, cy, pr + 1, pc);                     /* mid-life body        */
            }
        }
}

/* The duo strip: one 240x60 canvas (the device pool's biggest comfortable strip), backdrop per
 * the DISPLAY choice underneath (q3: subtle default; grid/dusk+sun opt-in), scanlines over the
 * backdrop ONLY (q2), cabinets on top. Blit target: screen y = 88. */
static void st_draw_speakers(void)
{
    cv_begin(240, 60, st_tok(ST_BG));
    if (ui_vals[1] == 1) {                                   /* GRID */
        st_backdrop(ST_BD_GRID, 0, 0, 240, 60);
        st_scanlines(0, 60, 3, 28);
    } else if (ui_vals[1] == 2) {                            /* DUSK + SUN (the hero, opt-in) */
        st_backdrop(ST_BD_DUSK | ST_BD_SUN, 0, 0, 240, 60);
        st_scanlines(0, 60, 3, 28);
    }
    /* the acoustic-axis tie (review r3 nit: the 30 px central gap read as dead space) — a
       faint hairline + centre dot linking the cabinets at cone-centre height, drawn UNDER
       them so any backdrop still reads around it; bounded experiment, revert if it jars */
    cv_line(105, 29, 134, 29, st_mix(st_tok(ST_BG), st_tok(ST_LINE), 60, 100));
    cv_rect(119, 28, 3, 3, st_mix(st_tok(ST_BG), st_tok(ST_CHROME), 50, 100));
    {   /* the strike-flash gate: any punch ring while its band is at FULL thickness
           (birth-age <= 2, same window as the 3-pass band) lights both cabinets. Measured
           lesson: gating at age<=1 alone missed the exhibit shot by ONE tick of phase luck
           (probe: age 1 at 10340, age 2 at 10380) — the flash window must cover the whole
           event-band life, not a lucky instant. */
        uint32_t fl = 0, j;
        for (j = 0; j < 3u; j++)
            if (st_palive[j] && st_paage[j] <= 2u)
                fl = 1;
        st_cab(18, 2, st_env, st_breath_px(), fl);
        st_cab(138, 2, st_env, st_breath_px(), fl);
    }
    cv_blit(0, 88);
}

/* centre-x helper: SIGNED maths + floor clamp. Latent-bug audit (found by pixel-scanning the
 * rendered pages): every "(240u - w) / 2u" in this file underflows catastrophically once w > 240
 * (unsigned wrap -> the text lands off-canvas and vanishes silently — measured: three menu note
 * lines were invisible exactly when their string exceeded the panel). Signed + clamped from here
 * on; an over-long string degrades to left-aligned-clipped, never to nothing. */
static int32_t st_center_x(uint32_t w)
{
    int32_t x = ((int32_t)240 - (int32_t)w) / 2;
    return x < 2 ? 2 : x;
}

/* ---- tiny manual formatters: no libc dependency in the drawing path (kept from v0.1 verbatim —
   proven by the vision-checked screens; the sign-slot lesson is encoded in fmt cents below) ---- */
static uint32_t slen(const char *s) { uint32_t n = 0; while (s[n]) n++; return n; }
static void scat(char *b, const char *s)
{
    uint32_t j = slen(b), i = 0;
    while (s[i]) { b[j + i] = s[i]; i++; }
    b[j + i] = 0;
}
static void fmt_u(char *b, uint32_t v)              /* plain integer, no leading zeros */
{
    char tmp[8];
    int t = 0;
    if (v == 0) tmp[t++] = '0';
    while (v) { tmp[t++] = (char)('0' + v % 10u); v /= 10u; }
    tmp[t] = 0;
    int j = 0;
    while (t > 0) b[j++] = tmp[--t];
    b[j] = 0;
}
static void fmt_fx10(char *b, uint32_t fx10)        /* "60.5" style: tenths-of-Hz in, fixed point out */
{
    char tmp[8];
    uint32_t ip = fx10 / 10u;
    b[0] = 0;                                       /* scat() scans b: it MUST be terminated first */
    fmt_u(tmp, ip);
    scat(b, tmp);
    scat(b, ".");
    tmp[0] = (char)('0' + fx10 % 10u);
    tmp[1] = 0;
    scat(b, tmp);
}
static void fmt_dbx10(char *b, int32_t v10)        /* "-12.3" / "0.0" style, from dB x10 */
{
    char tmp[8];
    uint32_t a = (uint32_t)(v10 < 0 ? -v10 : v10);
    b[0] = 0;                                       /* ditto: terminate before the first scat() */
    if (v10 < 0) scat(b, "-");
    fmt_u(tmp, a / 10u);
    scat(b, tmp);
    scat(b, ".");
    tmp[0] = (char)('0' + a % 10u);
    tmp[1] = 0;
    scat(b, tmp);
}

/* ---- the menu model: eight pages over the existing hardware. Pure data + pure rules (the nav
   maths is mirrored by tests/test_menu_math.py; the C side stays declarative so the two cannot
   drift silently — the drift guard re-reads these literals from this file).

   Hardware map (rationale in TECHNICAL.md; the musician table lives in README.md):
     KNOB1  frequency on the play layer; CURSOR inside the menu (one row per detent, clamped)
     KNOB2  level on the play layer;    ADJUST the selected row (detent = one step)
     KNOB3  pattern zone on the play layer; PAGE FORWARD in the menu (wraps; one hop per detent)
     KNOB4  contextual on the play layer;  PAGE BACK in the menu (wraps)
     WHITE KEYS  cumulative semitone nudge — everywhere, menu or not (the ISR owns the trim)
     PLAY  trigger/stop — everywhere (sound is never held by the menu)
     HOME  silence-with-fade — everywhere (global transport behaviour, unchanged from v0.1)
     SEL   opens/closes the menu (the ONE menu key; sound keeps running underneath)
     MASTER  the platform's, as always (USB output trim; never routed to the app)

   Deliberate deviations from the proposed IA, each justified (TECHNICAL.md §menu):
     - SWEEP exposes DURATION only: the band 20..200 Hz is one decade BY CONSTRUCTION (the exact
       endpoint claim is a headline measurement; a start/end knob would trade it away).
     - BURST exposes CYCLES only: the engine auto-stops after the count (an interval/repeat param
       would be new engine surface; PLAY retriggers — documented, not invented).
     - IMD exposes F1 (linked to the frequency knob — one canonical position, no divergence),
       FINE, and the two FIXED facts (ratio 4:1, f2 7 kHz): the probe's disclosure value IS its
       fixedness — variable ratio would confound DUT products. Fixed rows take the cursor but
       refuse edits (visible "(FIXED)" — refusal is a designed state, not a bug).
     - No SOURCE/zone row: KNOB3 remains the single canonical zone control (one control, one job;
       the menu tunes, the play layer chooses what to tune). */
enum { MRK_KNOB = 0, MRK_UI = 1, MRK_FIX = 2,
       MRK_FLAG = 3,
       MRK_CELL = 4,
       MRK_SEAT = 5,
       MRK_READ = 6 };        /* B4 appended (APPEND-ONLY: existing values unchanged):
                                   a LIVE READOUT row -- displays a computed value through
                                   its formatter but is NOT a control: ui_adjust has no
                                   branch for it, so edits fall through and refuse (the
                                   CALIB-page refusal doctrine, verbatim). Value colour
                                   follows normal rows (it is information, not a muted
                                   fixed label). The seat registry (ui_adjust branch) keeps
                                   its part-1 aux namespaces: aux 0 keymap / 1 actrim /
                                   2 soak_prog / 3 cal_dv. Append-only discipline: existing
                                   values and namespaces unchanged. A6: session-only calculator cells (aux = index into
                                   st_room_cm below). Append-only discipline: existing
                                   values unchanged. P1: engine-setup rows owning a mailbox (aux 0 = polarity
                                 flg_pol max 1 | aux 1 = band flg_band max 3). Writes are
                                 main-loop-only; the ISR consumes mailboxes at block rate with
                                 glide mediation (C5), so nothing here touches audio state. */
enum { MFMT_DB = 0, MFMT_CTS, MFMT_DUR, MFMT_CYC, MFMT_BW, MFMT_FQ, MFMT_MOV, MFMT_BDP, MFMT_PAL, MFMT_FIX,
       MFMT_INV, MFMT_BAND, MFMT_CEIL, MFMT_PULSE, MFMT_COLOUR, MFMT_MTR,
       MFMT_SUB, MFMT_SUBWAVE, MFMT_CTA, MFMT_REST, MFMT_PHDEG, MFMT_PHDLY,
       MFMT_ARM,
       MFMT_KEYMAP,
       MFMT_VRMSEST, MFMT_CALDV, MFMT_ACTRM,
       MFMT_SOAKPROG, MFMT_SOAKARM, MFMT_SOAKLEFT, MFMT_SOAKCYC,
       MFMT_REWARM, MFMT_REWST, MFMT_REWPRG,
       MFMT_XOVARM, MFMT_XOVFAM, MFMT_XOVCNR };   /* B4 additions (APPEND-ONLY: existing
                                   values unchanged): live Vrms estimate / calibration
                                   entry / AC-trim toggle. B2 additions (APPEND-ONLY): soak
                                   program name / arm state / phase countdown / cycle count.
                                   B3 additions (APPEND-ONLY): REW arm state / tool state
                                   (OFF-RUNNING-DONE) / schedule progress percent.
                                   B-wave appends further formatters as their features land. */
/* P1 additions
                                   appended (existing values unchanged): polarity degrees / noise-band
                                   preset name. Adoption wave appends MFMT_CEIL (A5 output-ceiling
                                   step name), MFMT_PULSE (A2 thump-train state), MFMT_COLOUR
                                   (A8 noise source method), MFMT_MTR (A6 room dimension in
                                   metres), MFMT_SUB / MFMT_SUBWAVE (A7 subsonic mode + wave
                                   select), MFMT_CTA / MFMT_REST (A4 preset member name +
                                   rest-interval name) -- same discipline. B-wave appends
                                   MFMT_KEYMAP (B5/B6 preference name); further B-wave
                                   formatters append as their features land. */
typedef struct {
    const char *label;
    uint8_t kind;
    uint8_t aux;                    /* MRK_KNOB: knob index | MRK_UI: ui_vals index | MRK_FIX: - */
    uint8_t fmt;
    const char *fixval;             /* MRK_FIX only: the value string, verbatim */
} st_row_t;
typedef struct {
    const char *name;
    const st_row_t *rows;
    uint8_t n;
    const char *note;               /* the contextual line under the rows (NULL = none) */
} st_page_t;

/* ---- A6 ROOM-MODE CALCULATOR (owner-steer item; pure offline page) ----
 * Session-only dimension cells in CENTIMETRES (range 200..1000 = 2.0..10.0 m,
 * step 5 cm per detent). NOT persisted, deliberately: room dimensions are a
 * measurement-session input, not an owner setup preference -- keeping them out
 * of the record avoids ANY schema surgery while the flags byte is saturated
 * (EPOCH stays 1; no owner setup is ever wiped on upgrade). Defaults are a
 * sane rectangular room. Every formula is INTEGER-ONLY and mirrored exactly
 * in tests/test_adopt_features.py (A6RoomModes::test_mode_math_mirror):
 *   axial mode  f1 = c / (2L), c = 343 m/s (STATED ON-PAGE in the note strip)
 *             => f_x10 = round(171500 / L_cm)     [171500 = 343*10*100/2]
 *   wavelength  lam = c/f = 2L EXACTLY (identity; displayed for trust)
 *   quarter-wave cancellation distance = lam/4 = L/2 (identity)
 *   nearest anchor: min |f_x10 - anchor_x10| over the upper-register keys
 *   {20,40,80,120,200} Hz, reported when within max(10% of anchor, 5 x10Hz).
 * Overflow audit: 2*171500 + L_cm <= 344000 << INT32_MAX; 2*L_cm <= 2000;
 * no division by zero (L_cm >= 200 by clamp); all loops bounded (5 anchors). */
#define ST_ROOM_LO 200u
#define ST_ROOM_HI 1000u
#define ST_ROOM_STEP 5u
static uint16_t st_room_cm[3] = {400u, 500u, 260u};   /* LEN / WID / HGT defaults (cm) */
/* A3 phase-tool session cells (MAIN-loop owned, mirrored straight into the volatile
 * mailboxes the engine consumes dip-gated -- the room-calculator pattern extended, not
 * reinvented). Defaults 0 deg / 0 ms = the ratified transparent state (armed-but-zero is
 * BIT-IDENTICAL to unarmed: probe-proved, see adopt_probes --suite a3). */
static uint16_t st_ph_deg = 0u;                       /* relative offset, 1-degree steps */
static uint16_t st_ph_dly = 0u;                       /* R-leg delay, ms steps, 0..50 */

static int32_t st_room_f_x10(uint32_t l_cm)           /* axial mode f1, x10 Hz, rounded */
{
    return (int32_t)((2u * 171500u + l_cm) / (2u * l_cm));
}
static const int32_t ST_ANCHOR_X10[5] = {200, 400, 800, 1200, 2000};  /* 20/40/80/120/200 Hz */

static int32_t st_room_anchor_if_close_x10(uint32_t l_cm)
{
    int32_t f = st_room_f_x10(l_cm);
    int32_t best = -1, bestd = 0x7FFFFFFF;
    uint32_t i;
    for (i = 0; i < 5u; i++) {
        int32_t a = ST_ANCHOR_X10[i];
        int32_t d = f > a ? f - a : a - f;
        int32_t tol = a / 10;                          /* 10% of the anchor */
        if (tol < 5) tol = 5;                          /* floor: 0.5 Hz */
        if (d <= tol && d < bestd) { bestd = d; best = a; }
    }
    return best;                                        /* -1 = none close */
}

static const st_row_t ROWS_TONE[] = {
    {"LEVEL",     MRK_KNOB, 1, MFMT_DB,  0},
    {"FINE TRIM", MRK_KNOB, 3, MFMT_CTS, 0},
    {"CEILING",   MRK_FLAG, 2, MFMT_CEIL, 0},   /* A5: max-output protection step (mailbox
                                                   flg_ceil 0=OFF..7). Third row => the fader
                                                   glyph below was recomposed to the freed band
                                                   (P1 noise-glyph respace precedent). */
};
static const st_row_t ROWS_SWEEP[] = {
    {"DURATION", MRK_KNOB, 3, MFMT_DUR, 0},
};
static const st_row_t ROWS_BURST[] = {
    {"CYCLES", MRK_KNOB, 3, MFMT_CYC, 0},
    {"PULSE",  MRK_FLAG, 3, MFMT_PULSE, 0},  /* A2: the thump train (mailbox flg_pulse). Second
                                                row => note strip moves down 32 px and the burst
                                                glyph was recomposed into the freed band (A5
                                                TONE-glyph respace precedent). */
};
static const st_row_t ROWS_NOISE[] = {
    {"BAND",      MRK_FLAG, 1, MFMT_BAND, 0},     /* R5: presets weave the researched edges INTO
                                                     the page; BANDWIDTH below stays live to trim */
    {"BANDWIDTH", MRK_KNOB, 3, MFMT_BW, 0},
    {"COLOUR",    MRK_FLAG, 4, MFMT_COLOUR, 0},   /* A8: white-ish <-> true pink (mailbox flg_pink).
                                                     Third row => note strip moves down 32 px and
                                                     the noise glyph was recomposed into the freed
                                                     band (A5/A2 respace precedent). */
};
static const st_row_t ROWS_IMD[] = {
    {"F1 TONE",   MRK_KNOB, 0, MFMT_FQ,  0},
    {"FINE TRIM", MRK_KNOB, 3, MFMT_CTS, 0},
    {"RATIO",     MRK_FIX, 255, MFMT_FIX, "4 : 1 (FIXED)"},
    {"F2",        MRK_FIX, 255, MFMT_FIX, "7.0 kHz (FIXED)"},
};
static const st_row_t ROWS_DISPLAY[] = {
    {"ANIMATION", MRK_UI, 0, MFMT_MOV, 0},
    {"BACKDROP",  MRK_UI, 1, MFMT_BDP, 0},
    {"PALETTE",   MRK_UI, 2, MFMT_PAL, 0},
    {"KEYMAP",    MRK_SEAT, 0, MFMT_KEYMAP, 0},   /* B5/B6: the keyboard's personality --
                                                     ANCHORS (the shipped grammar, DEFAULT),
                                                     ISO 1/3-octave centres for matching an
                                                     analyser's bands, or CHROMATIC C0..D2 for
                                                     hunting the notes that excite room modes.
                                                     Fourth row => note strip moves down 32 px
                                                     and the thumbnails were recomposed into
                                                     the freed band (A5/A2/A8 respace precedent);
                                                     when a relayout mode is active the note
                                                     strip DYNAMICALLY states the clamp truth
                                                     (dynamic-note precedent, TONE advice line). */
};
/* ---- P1 wave-guide pages (R1/R2/R3+R8/R7). APPENDED after INFO on purpose: persisted
 * ui_page values 0..7 keep their meaning across the upgrade (append-only ordering doctrine,
 * same reason DISPLAY precedes INFO in v0.3). Row geometry: label left at x=12, value
 * right-aligned ending at 228; every literal here is width-audited against FONT_S advance
 * (~7.5 px/char measured) so label and value can never collide or overflow the panel. ---- */
static const st_row_t ROWS_POLARITY[] = {
    {"TONE AT",  MRK_KNOB, 0,   MFMT_FQ,  0},   /* linked to the frequency knob: one canonical
                                                   position, no divergence (IMD F1 precedent) */
    {"METHOD",   MRK_FIX, 255, MFMT_FIX, "SINE AT CROSSOVER"},
    {"POLARITY", MRK_FLAG, 0,   MFMT_INV,  0},  /* THE one control (R1): 0 / 180 degrees */
    {"TEST",     MRK_FIX, 255, MFMT_FIX, "LOUDER SIDE WINS"},
};
static const st_row_t ROWS_PHASE[] = {
    {"TONE AT", MRK_KNOB, 0,   MFMT_FQ,  0},
    {"INVERT",  MRK_FLAG, 0,   MFMT_INV,  0},   /* same mailbox as the POLARITY page: one
                                                   canonical state, two views, no divergence */
    {"THEN",    MRK_FIX, 255, MFMT_FIX, "A/B WHILE PLAYING"},
    {"RULE",    MRK_FIX, 255, MFMT_FIX, "FULLEST SOUND WINS"},
};
static const st_row_t ROWS_CALIB[] = {
    {"1 MAINS", MRK_FIX, 255, MFMT_FIX, "80 dB C-SLOW"},     /* mains-first level target */
    {"2 SEAT",  MRK_FIX, 255, MFMT_FIX, "MEASURE AT SEAT"},  /* listening position, phone meter */
    {"3 SUB",   MRK_FIX, 255, MFMT_FIX, "MATCH THEN TRIM"},  /* sub trim relative to matched mains */
    {"4 MATH",  MRK_FIX, 255, MFMT_FIX, "0.5 MS = 17 CM"},   /* R8 cheat-sheet: sound ≈ 343 m/s */
};
static const st_row_t ROWS_CRAWL[] = {
    {"1 PLACE", MRK_FIX, 255, MFMT_FIX, "SUB AT YOUR SEAT"},
    {"2 MUSIC", MRK_FIX, 255, MFMT_FIX, "BASS YOU KNOW WELL"},
    {"3 CRAWL", MRK_FIX, 255, MFMT_FIX, "FLOOR NEAR THE SUB"},
    {"4 KEEP",  MRK_FIX, 255, MFMT_FIX, "MOVE SUB THERE"},
};
static const st_row_t ROWS_ROOM[] = {
    {"LENGTH",    MRK_CELL, 0, MFMT_MTR, 0},   /* A6: dial the room; the glyph answers with
                                                  the three axial modes, wavelengths and
                                                  quarter-wave distances (session-only). */
    {"WIDTH",     MRK_CELL, 1, MFMT_MTR, 0},
    {"HEIGHT",    MRK_CELL, 2, MFMT_MTR, 0},
};
static const st_row_t ROWS_SUB[] = {
    {"MODE",      MRK_FLAG, 5, MFMT_SUB, 0},       /* A7: subsonic arm (mailbox flg_sub;
                                                      session-only, comes back OFF at boot) */
    {"WAVE",      MRK_FLAG, 6, MFMT_SUBWAVE, 0},   /* A7: SINE <-> TRIANGLE (flg_tri) */
    {"CAP",       MRK_FIX, 255, MFMT_FIX, "-24 dB (FIXED)"},  /* the hard floor, stated --
                                                      honesty row: the protection is real
                                                      and not owner-adjustable upward */
};
static const st_row_t ROWS_ALIGN[] = {
    {"TOOL",      MRK_FLAG, 9, MFMT_ARM, 0},         /* A3: arm the dual-leg instrument
                                                       (mailbox flg_ph_arm; OFF = the
                                                       ratified mono-dual fill -- which is
                                                       also the frozen-contract path) */
    {"OFFSET",    MRK_CELL, 3, MFMT_PHDEG, 0},       /* A3: relative phase 0..360 deg in
                                                       ONE-DEGREE steps (the shared-
                                                       generator law; glyph answers with
                                                       the live null bar to hunt) */
    {"DELAY",     MRK_CELL, 4, MFMT_PHDLY, 0},       /* A3: R-leg integer delay 0..50 ms
                                                       (sample-accurate; glyph shows the
                                                       ms/m/ft strip with c = 343 stated
                                                       in the page note) */
};
/* ---- B4 VOLTS page (feat/subtest-bwave part 2): the estimate readout. FOUR rows at
 * the 32 px pitch (IMD precedent: rows fill the page, no glyph). Row kinds follow the
 * append-only seat registry ratified in part 1: the two MRK_SEAT rows claim the EXISTING
 * aux slots (3 = st_cal_dv decivolt entry, 1 = st_actrim shelf toggle) -- no new seat
 * machinery, no schema growth. The ESTIMATE row is a READOUT: kind MRK_READ (appended
 * to the row-kind enum in the SAME commit) has NO ui_adjust branch => edits refuse, the
 * CALIB-page refusal doctrine verbatim. Unlike MRK_FIX its value keeps the normal row
 * colour: it is LIVE information (it moves with the calibration and the commanded
 * level), not a muted fixed label -- DIM2 would read as "dead", and it is not.
 * The LEVEL row is the same MRK_KNOB aux 1 channel the TONE page uses (one canonical
 * level seat, glide-mediated): the exact dBFS beside the estimate. */
static const st_row_t ROWS_VOLTS[] = {
    {"ESTIMATE", MRK_READ,  255, MFMT_VRMSEST, 0},   /* live Vrms estimate from the
                                                         calibration-scaled amplitude;
                                                         "UNCAL" while cal_dv == 0 (the
                                                         refusal state: it never guesses) */
    {"LEVEL",    MRK_KNOB, 1,   MFMT_DB,      0},     /* exact commanded dBFS (DBX10 scale;
                                                         linear-in-dB ratified convention) */
    {"CAL 50HZ", MRK_SEAT, 3,   MFMT_CALDV,   0},     /* B4: one-time multimeter entry,
                                                         decivolts at the 50 Hz reference
                                                         played at FULL level (mx 600 =
                                                         60.0 V gate, step 1 dV) */
    {"AC TRIM",  MRK_SEAT, 1,   MFMT_ACTRM,   0},     /* B4: <20 Hz modeled AC-coupling
                                                         shelf OFF/ON; the approximation
                                                         is stated in the page note */
};
/* ---- B2 SOAK page (feat/subtest-bwave part 2): unattended endurance automation.
 * FOUR rows at the 32 px pitch (IMD/VOLTS precedent: rows fill the page, no glyph).
 * Row kinds follow the append-only registries ratified in parts 1-2: PROGRAM binds the
 * EXISTING schema-2 seat aux slot (2 = st_soak_prog, persisted -- a SETUP choice); ARM
 * extends the mailbox namespace at aux 10 (flg_soak_arm, SESSION-ONLY by the structural
 * ARM-exclusion law: power loss comes back OFF, proven structurally in-suite); LEFT and
 * CYCLES are READOUTS of kind MRK_READ (no ui_adjust branch => edits refuse by absence,
 * the CALIB-page refusal doctrine verbatim -- they display machine state, never take it).
 * The countdown is the phase deadline minus now, formatted as S.s seconds while a RUN or
 * COOL phase is live; the cycle counter counts completed RUN->COOL->RUN cycles. Both are
 * main-loop statics rendered at UI rate -- zero ISR contact, zero sample-path effect. */
static const st_row_t ROWS_SOAK[] = {
    {"PROGRAM", MRK_SEAT, 2,   MFMT_SOAKPROG, 0},     /* B2: LADDER / NOISE / MIXED
                                                         (persisted preference, seat aux 2) */
    {"ARM",     MRK_FLAG, 10,  MFMT_SOAKARM,  0},     /* B2: OFF / ARMED -- session-only
                                                         mailbox flg_soak_arm (aux 10) */
    {"LEFT",    MRK_READ, 255, MFMT_SOAKLEFT, 0},     /* live phase countdown "12.3s"
                                                         (readout: refuses edits) */
    {"CYCLES",  MRK_READ, 255, MFMT_SOAKCYC,  0},     /* completed cycles this session
                                                         (readout: refuses edits) */
};
/* B3 REW page rows: FOUR rows at the 32 px pitch (VOLTS/SOAK precedent: rows fill the
 * page, no glyph). The tool is a ONE-SHOT measurement stimulus on the R leg ONLY --
 * musician language throughout (voice-split law); the honest niche framing ("pairs with
 * room-analysis software you run separately") lives in the README + page note, never
 * overpromised on-device. */
static const st_row_t ROWS_REW[] = {
    {"ARM",   MRK_FLAG, 11,  MFMT_REWARM, 0},     /* B3: OFF / ARMED -- session-only mailbox
                                                     flg_rew_arm (aux 11), same ARM-exclusion
                                                     doctrine as the soak: power loss comes
                                                     back OFF, structurally. */
    {"STATE", MRK_READ, 255, MFMT_REWST,  0},     /* OFF / RUNNING / DONE -- engine truth via
                                                     pub_rew_st (readout: refuses edits) */
    {"PROG",  MRK_READ, 255, MFMT_REWPRG, 0},     /* schedule percent 0..100 via pub_rew_prog
                                                     (readout: refuses edits; "IDLE" at rest) */
    {"SPAN",  MRK_FIX,  255, MFMT_FIX,    "20 TO 200 HZ"},   /* the committed decade, stated
                                                     as fact -- the schedule table IS the span */
};
/* A9: the crossover sandbox rows -- FOUR rows like every recent page append (the
 * 32 px pitch x ~6-row geometry keeps four comfortable; the LAW row carries the
 * honest disclosure IN MUSICIAN LANGUAGE). Session-only cells (aux 5/6), arm is a
 * session mailbox (aux 12): power loss comes back OFF, structurally. */
static const st_row_t ROWS_XOV[] = {
    {"ARM",    MRK_FLAG, 12,  MFMT_XOVARM, 0},     /* A9: OFF / FILTERING -- session-only
                                                     mailbox flg_xov_arm (aux 12); the
                                                     ARM-exclusion doctrine extended to
                                                     shapers: power loss returns OFF. */
    {"FAMILY", MRK_CELL, 5,   MFMT_XOVFAM, 0},     /* A9: LR12 / LR24 / BW12 -- session
                                                     cell aux 5, dip-gated consumption */
    {"CORNER", MRK_CELL, 6,   MFMT_XOVCNR, 0},     /* A9: the committed 40..200 Hz grid
                                                     (session cell aux 6; the Hz string
                                                     reads the emitted table -- single
                                                     source of truth) */
    {"LAW",    MRK_FIX,  255, MFMT_FIX,    "LP LEFT - HP RIGHT"},  /* the complementary
                                                     topology stated on-page; while ARMED
                                                     the note strip says FILTERING BOTH
                                                     LEGS (width-audited) */
};
static const st_row_t ROWS_CTA[] = {
    {"PRESET",    MRK_FLAG, 7, MFMT_CTA, 0},        /* A4: the eleven-member study family
                                                       (mailbox flg_cta). Selecting a member
                                                       snaps KNOB1 to its detent AND walks the
                                                       voice into BURST -- one touch, both
                                                       glide-mediated (BAND_SNAP/wk_arm
                                                       precedent). Deselecting (OFF) leaves
                                                       the owner's seats untouched (no yank
                                                       back -- the band doctrine verbatim).
                                                       Session-only: boot comes back OFF. */
    {"REST",      MRK_FLAG, 8, MFMT_REST, 0},       /* A4: silence between packets (flg_rest;
                                                       0 = back-to-back, seams silent by the
                                                       exact-zero Hann endpoints) */
    {"WINDOW",    MRK_FIX, 255, MFMT_FIX, "HANN ~6.5 CYCLES"},  /* the shaping, stated --
                                                       honesty row: what the packets ARE */
};
enum { PG_MAIN = 0, PG_TONE, PG_SWEEP, PG_BURST, PG_NOISE, PG_IMD, PG_DISPLAY, PG_INFO,
       PG_POLARITY, PG_PHASE, PG_CALIB, PG_CRAWL, PG_ROOM, PG_SUB, PG_CTA, PG_ALIGN, PG_VOLTS, PG_SOAK, PG_REW, PG_XOV, NPAGES };
/* B4 appended PG_VOLTS at the TAIL (append-only law: persisted ui_page 0..16 keep their
 * meaning; the tail grew, nothing was inserted). The enum body is kept on contiguous
 * lines ON PURPOSE: the tail-literal guards in test_p1_features.py / test_adopt_features.py
 * bind the ratified tail string verbatim, so every legal grow rewrites those literals in
 * the SAME commit (authorized-drift culture) instead of silently rotting. A3/A6/A7/A4
 * history lives in the PAGES[] comments below. */
static const st_page_t PAGES[NPAGES] = {
    {"MAIN",      0,             0, 0},
    {"TONE",      ROWS_TONE,     (uint8_t)(sizeof ROWS_TONE / sizeof ROWS_TONE[0]),
                                     "Fine trim acts on SINE and IMD"},
    {"SWEEP",     ROWS_SWEEP,    (uint8_t)(sizeof ROWS_SWEEP / sizeof ROWS_SWEEP[0]),
                                     "Band fixed: 20 - 200 Hz"},
    {"BURST",     ROWS_BURST,    (uint8_t)(sizeof ROWS_BURST / sizeof ROWS_BURST[0]),
                                     "PULSE trains till stopped"},
    {"NOISE",     ROWS_NOISE,    (uint8_t)(sizeof ROWS_NOISE / sizeof ROWS_NOISE[0]),
                                     "Presets set edges; trim stays"},
    {"IMD",       ROWS_IMD,      (uint8_t)(sizeof ROWS_IMD / sizeof ROWS_IMD[0]),
                                     "What you hear is your sub"},
    {"DISPLAY",   ROWS_DISPLAY,  (uint8_t)(sizeof ROWS_DISPLAY / sizeof ROWS_DISPLAY[0]),
                                     "Off draws still pictures"},
    {"INFO",      0,             0, 0},
    {"POLARITY",  ROWS_POLARITY, (uint8_t)(sizeof ROWS_POLARITY / sizeof ROWS_POLARITY[0]),
                                     "A one-minute wire check"},
    {"PHASE",     ROWS_PHASE,    (uint8_t)(sizeof ROWS_PHASE / sizeof ROWS_PHASE[0]),
                                     "Crossover first, then A/B it"},
    {"CALIB",     ROWS_CALIB,    (uint8_t)(sizeof ROWS_CALIB / sizeof ROWS_CALIB[0]),
                                     "We make sound; phone measures"},
    {"CRAWL",     ROWS_CRAWL,    (uint8_t)(sizeof ROWS_CRAWL / sizeof ROWS_CRAWL[0]),
                                     "You are the mic tonight"},
    {"ROOM",      ROWS_ROOM,     (uint8_t)(sizeof ROWS_ROOM / sizeof ROWS_ROOM[0]),
                                     "Sound speed 343 m/s"},   /* A6 APPEND */
    {"SUB",       ROWS_SUB,      (uint8_t)(sizeof ROWS_SUB / sizeof ROWS_SUB[0]),
                                     "Stop if anything rides or rubs"},   /* A7 APPEND */
    {"CTA",       ROWS_CTA,      (uint8_t)(sizeof ROWS_CTA / sizeof ROWS_CTA[0]),
                                     "Study set, not conformance"},   /* A4 APPEND */
    {"ALIGN",     ROWS_ALIGN,    (uint8_t)(sizeof ROWS_ALIGN / sizeof ROWS_ALIGN[0]),
                                     "C = 343 M/S - FLAT BAR CANCELS"},   /* A3 APPEND -- the note
                                     STATES THE CONVENTION on-page (c = 343 m/s, R8 parity) and
                                     names the hunt target */
    {"VOLTS",     ROWS_VOLTS,    (uint8_t)(sizeof ROWS_VOLTS / sizeof ROWS_VOLTS[0]),
                                     "EST FROM ONE CAL AT 50HZ"},          /* B4 APPEND -- last
                                     slot, matching the enum: persisted ui_page 0..16 keep their
                                     meaning; the tail grew. The base note names the procedure
                                     (one multimeter calibration at the 50 Hz reference); while
                                     the modeled shelf is engaged the strip is REPLACED by the
                                     approximation disclosure below -- honesty on-page, never
                                     buried in docs. */
    {"SOAK",      ROWS_SOAK,     (uint8_t)(sizeof ROWS_SOAK / sizeof ROWS_SOAK[0]),
                                     "PAUSES PROTECT THE SUB"},            /* B2 APPEND -- new
                                     tail slot: persisted ui_page 0..17 keep their meaning. The
                                     base note states WHY the machine pauses (the programmed
                                     cooldown rests protect the driver -- mission honesty); while
                                     armed the strip is REPLACED by the cadence disclosure below. */
    {"REW",       ROWS_REW,      (uint8_t)(sizeof ROWS_REW / sizeof ROWS_REW[0]),
                                     "FOR YOUR ROOM SOFTWARE"},            /* B3 APPEND -- new
                                     tail slot: persisted ui_page 0..18 keep their meaning. The
                                     base note carries the honest niche framing IN MUSICIAN
                                     LANGUAGE (this pairs with room-analysis software you run
                                     separately -- it is a stimulus, not a measurement); while
                                     RUNNING the strip is REPLACED by the R-leg disclosure. */
    {"XOV",       ROWS_XOV,     (uint8_t)(sizeof ROWS_XOV / sizeof ROWS_XOV[0]),
                                     "SHAPE THE BASS, NOT MEASURE IT"},          /* A9 APPEND --
                                     new tail slot: persisted ui_page 0..19 keep their meaning.
                                     The base note is the honest niche framing in musician
                                     language: this sandbox SHAPES what you hear (a listening
                                     tool for taste), it does not MEASURE your room (that is
                                     the REW page's job with external software). */
};

static uint8_t menu_on, ui_page, ui_cur;
static uint8_t ui_dirty, force_repaint, readout_dirty;
static uint8_t KN[NP];                          /* the panel positions: one canonical array — */
                                                 /* play layer and menu rows write the SAME kn/cells */

/* ---- P1b walkers (owner-approved joy-features; matrix rows ARP/SEQ parked -> LIVE) ----
 * BTN_ARP arpeggiates the octave/fifth figure across the sweep rungs; BTN_SEQ steps the drop
 * ladder 120->80->60->40->30->20 Hz with a dwell per rung (R4). Both are MAIN-LOOP automation
 * writing KN[0]/P[0] through the SAME glide-mediated channel the band anchors use: every
 * transition rides INC_SLEW portamento -- nothing is ever stepped into the audio path (C5;
 * detector-proved by the z-p1_walkers host script). Hand beats machine: any panel takeover
 * (key held, freq knob, TONE AT edit, HOME, zone drift, engine stop) disarms the walk --
 * deterministic priority, documented in TECHNICAL.md §walkers. LED chase rides the existing
 * sweep-chase lane verbatim (one resource, one master -- the arbitration doctrine). Timing:
 * fixed sane defaults; this instrument has no tempo surface and adding one would be new
 * engine/UI territory (the BURST-row rationale applies). SEQ is ONE-SHOT (the descent ends
 * holding the bottom rung until the owner acts -- nothing is ever cut, P4 taste); ARP cycles
 * until cancelled. Persistence interplay: KN[0] churn during a walk keeps resetting the
 * settle window, so coalescing writes NOTHING mid-walk and exactly once after it lands. */
#define WK_SEQ_MS 800u      /* per-rung dwell on the drop ladder (6 rungs ~ 4.8 s descent) */
#define WK_ARP_MS 150u      /* arpeggio step (~2.1 s per 14-step figure cycle) */
static uint8_t wk_mode;             /* 0 idle | 1 seq (drop ladder) | 2 arp (figure) */
static uint8_t wk_step;             /* index into the active pattern */
static uint32_t wk_t_next;          /* fm1_ms deadline of the next step */
static uint32_t wk_arm_ms;          /* arm timestamp: grace window for dip + trigger latency */
static volatile uint32_t pub_wk;    /* (mode << 8) | detent -- published for the LED chase lane */

/* B3 ARBITRATION HELPER: releasing the REW measurement stimulus is a MAIN-LOOP action
 * (mailbox write + UI dirty), symmetrical with wk_disarm()/soak_disarm(). Called at the
 * walker-arm and soak-arm sites (one sound source at a time -- a timing reference
 * deconvolves against the SILENCE of every other source) and at HOME (global stop law).
 * The engine-side fade-out is owned by the sample-path crossfade (REW_XFADE): this only
 * drops the mailbox, never touches audio state directly. Defined ABOVE its first caller
 * (wk_arm) deliberately -- C single-pass compilation. */
static void rew_release(void)
{
    if (flg_rew_arm & 1u) {
        flg_rew_arm = 0;
        ui_dirty = 1;
    }
}

static void wk_disarm(void)
{
    wk_mode = 0;
    pub_wk = 0;                       /* release the chase lane */
}
static void wk_arm(uint32_t mode)
{
    const uint8_t *pat;
    uint32_t dwell;
    if (wk_mode == mode) { wk_disarm(); return; }        /* re-press toggles off */
    pat = mode == 1 ? LAD_RUNG : ARP_PAT;
    dwell = mode == 1 ? WK_SEQ_MS : WK_ARP_MS;
    rew_release();                                          /* B3 ONE SOURCE AT A TIME: arming
                                         the walk yields any REW measurement burst (the
                                         reverse holds at the REW arm site -- arbitration
                                         doctrine, mirrored in-suite). Toggle-off re-press
                                         returns above BEFORE this line: cancelling the walk
                                         never disturbs a quiet session. */
    wk_mode = (uint8_t)mode;
    wk_step = 0;
    wk_arm_ms = fm1_ms;
    /* Land on SINE first when elsewhere: the pattern-knob write goes through the SAME
     * machinery a KNOB3 turn uses -- the engine dips through the swap click-free (P2). */
    if (pub_zone != Z_SINE) { KN[2] = 10; P[2] = 10; }
    if (!(pub_state & 1u)) ev_post(EV_PLAY);   /* stopped: start the tone so the walk is audible
                                                  at once. EV_PLAY from STOP only begins run --
                                                  never posted while running, so it cannot stop. */
    ev_post(EV_CLRF);                          /* MIDI pitch override yields to the panel */
    KN[0] = pat[0]; P[0] = pat[0];             /* first rung sounds immediately... */
    pub_wk = (mode << 8) | pat[0];
    wk_t_next = fm1_ms + dwell;                /* ...and its dwell starts now */
    force_repaint = 1;                         /* header chip / readout follow zone+freq */
}

/* ---- B2 SOAK MACHINE (feat/subtest-bwave part 2): unattended endurance automation.
 * DOCTRINE (ratified here, recorded in TECHNICAL.md §20.4):
 *  - The stepper is MAIN-LOOP ONLY, wall-clock gated like the P1b walkers: two integer
 *    comparisons per pass, ZERO blocking work. platform_poll() feeds the 8 s watchdog
 *    every main-loop iteration REGARDLESS of soak state -- the machine can never starve
 *    it (mission law: "NEVER starve watchdog/idle path").
 *  - Audio precedence law: the machine commands ONLY canonical owner channels -- the
 *    glide-mediated KN/P seats and the dip-gated mailboxes (flg_band) -- plus the
 *    ratified EV_PLAY/EV_CLRF/EV_MMUTE/EV_MRESUME events. It NEVER touches ISR state,
 *    never steps anything into the audio path (C5: every transition rides INC_SLEW or
 *    lands at an envelope zero), and the engine keeps precedence: any owner action
 *    disarms it instantly (hand beats machine, deterministic priority below).
 *  - Programmed cooldown pauses: each RUN segment ends with EV_MMUTE (bounded release
 *    ramp to EXACT zero -- P4 law, the B1-ratified machinery reused verbatim), holds
 *    SOAK_COOL_MS of programmed rest, then EV_MRESUME (attack-ramp re-entry) starts the
 *    next cycle. The rest IS the feature: it protects the driver and it is what makes
 *    the session unattended-safe. Disclosed on-page (armed note) and in README.
 *  - ARM-EXCLUSION (part-1 structural law, kept): neither flg_soak_arm nor ANY progress
 *    counter (phase/step/cycle/deadlines) rides st_persist_t -- power loss comes back
 *    OFF (A7 danger-mode doctrine extended to automation). The scan-test proof in
 *    test_bwave_features.py::SchemaTwoPersistence covers the record; the B2 source
 *    guards extend it to the new statics.
 *  - Persistence interplay: the PROGRAM preference (st_soak_prog, schema-2 seat) IS
 *    persisted -- it is a SETUP choice, not progress. KN[0] churn during a soak keeps
 *    resetting the settle window, so coalescing writes NOTHING mid-session and exactly
 *    once after it ends (walker precedent, verbatim).
 * Cadence (compiled ratification, no tempo surface exists on this instrument -- the
 * BURST-row rationale applies): RUN 20 s / COOL 10 s per cycle, until the owner stops.
 * Programs: LADDER = cyclic drop-ladder walk (committed LAD_RUNG rungs, committed
 * WK_SEQ_MS dwell); NOISE = band-preset sweep (flg_band 0..3, dip-gated swaps, 2.5 s
 * per band); MIXED = alternating LADDER / NOISE segments. */
#define SOAK_RUN_MS   20000u   /* stimulus segment length */
#define SOAK_COOL_MS  10000u   /* programmed cooldown pause between cycles */
#define SOAK_BAND_MS   2500u   /* NOISE/MIXED-noise band dwell */
#define SOAK_GRACE_MS   400u   /* engine-stop grace: owner stopped it, don't fight */
enum { SOAK_IDLE = 0, SOAK_RUN = 1, SOAK_COOL = 2 };
static uint8_t  soak_phase;               /* SOAK_IDLE / SOAK_RUN / SOAK_COOL */
static uint8_t  soak_prog;                /* latched program at arm (0 LADDER..) */
static uint8_t  soak_step;                /* sub-step index inside the segment */
static uint32_t soak_t_next;              /* fm1_ms deadline of the NEXT phase change */
static uint32_t soak_t_sub;               /* fm1_ms deadline of the next sub-step */
static uint32_t soak_run_ms;              /* fm1_ms stamp of current RUN start (grace) */
static uint32_t soak_cyc;                 /* completed cycles (displayed, session-only) */
static uint32_t soak_prev_arm;            /* edge-detect shadow of flg_soak_arm */

static void soak_disarm(void)
{
    soak_phase = SOAK_IDLE;
    flg_soak_arm = 0;                     /* the row shows OFF: hand beats machine, visibly */
    ui_dirty = 1;
}

/* B2 ARBITRATION HELPER: the one-call hand-beats-machine yield used where the
 * B5/B6 relayout-branch channel discipline applies (that branch is guard-scanned
 * for raw mailbox tokens -- keeping the flg_ read HERE preserves the discipline
 * VERBATIM while the keymap guard PINS this helper's presence, so deleting the
 * arbitration fails the suite instead of passing by absence). Same law as the
 * sanctioned wk_disarm() yield one line below: a key landing under ISO/CHROMATIC
 * is the owner's hand on the freq channel; the soak yields instantly. */
static void soak_yield_if_armed(void)
{
    if (flg_soak_arm & 1u) soak_disarm();
}

/* Which family the CURRENT segment belongs to (MIXED alternates by cycle parity). */
static uint8_t soak_noise_seg(void)
{
    return (uint8_t)(soak_prog == 1u || (soak_prog == 2u && (soak_cyc & 1u)));
}

static uint32_t soak_dwell(void)
{
    return soak_noise_seg() ? SOAK_BAND_MS : WK_SEQ_MS;
}

/* Write the seat/mailbox state for the current sub-step of the current program.
 * Canonical channels ONLY (doctrine above); glide/dip mediation is the engine's job. */
static void soak_apply(void)
{
    if (soak_noise_seg()) {
        /* NOISE-family segment: zone to NOISE, band preset stepped. The corner trim
         * (context seat) is deliberately NOT snapped -- the soak commands BANDS, the
         * owner's trim stays theirs (BAND_SNAP-snap is the row's job, not the machine's). */
        if (pub_zone != Z_NOISE) { KN[2] = 90; P[2] = 90; }   /* pattern-seat detent for Z_NOISE */
        flg_band = (uint32_t)(soak_step & 3u);                /* dip-gated swap at envelope zero */
    } else {
        /* LADDER-family segment: zone to SINE, committed rung walk */
        if (pub_zone != Z_SINE) { KN[2] = 10; P[2] = 10; }    /* wk_arm precedent, verbatim */
        KN[0] = LAD_RUNG[soak_step % 6u]; P[0] = KN[0];
        ev_post(EV_CLRF);                                     /* panel wins on touch (anchor) */
    }
}

/* One main-loop pass. `keys` is the held-key bitmap (takeover source #1). */
static void soak_tick(uint32_t keys)
{
    uint32_t arm = flg_soak_arm & 1u;
    /* --- arm edge detection (row toggle ON/OFF; session-only flag) --- */
    if (arm && !soak_prev_arm) {
        soak_prog = (uint8_t)(st_soak_prog % 3u);             /* latch the persisted preference */
        soak_phase = SOAK_RUN;
        soak_step = 0;
        soak_cyc = 0;
        soak_run_ms = fm1_ms;
        soak_t_next = fm1_ms + SOAK_RUN_MS;
        if (!(pub_state & 1u)) ev_post(EV_PLAY);              /* stopped: start so it is audible
                                                                 at once (EV_PLAY from STOP only
                                                                 begins run -- wk precedent) */
        ev_post(EV_CLRF);
        wk_disarm();                                          /* ONE automation master: arming
                                                                 the soak yields any walker (the
                                                                 arbitration doctrine -- both
                                                                 machines would otherwise fight
                                                                 over KN[0]) */
        rew_release();                                        /* B3: ...and any REW measurement
                                                                 burst (one sound source at a
                                                                 time -- same doctrine, mirrored
                                                                 at the walker-arm and REW-arm
                                                                 sites; guard-pinned) */
        soak_apply();                                         /* step 0 lands AT the arm edge */
        soak_t_sub = fm1_ms + soak_dwell();
        force_repaint = 1;
    } else if (!arm && soak_prev_arm) {
        soak_disarm();                                        /* owner toggled the row OFF */
    }
    soak_prev_arm = arm;
    if (!arm) return;                                         /* IDLE: nothing to serve */

    /* --- takeover: deterministic priority (hand beats machine, always) --- */
    if (keys) { soak_disarm(); return; }
    if (soak_phase == SOAK_RUN && !(pub_state & 1u) &&
        fm1_ms - soak_run_ms > SOAK_GRACE_MS) { soak_disarm(); return; }

    /* --- phase machine --- */
    if (fm1_ms >= soak_t_next) {
        if (soak_phase == SOAK_RUN) {
            ev_post(EV_MMUTE);                                /* bounded ramp to EXACT zero (P4) */
            soak_phase = SOAK_COOL;
            soak_t_next = fm1_ms + SOAK_COOL_MS;
        } else {                                              /* COOL -> next RUN cycle */
            ev_post(EV_MRESUME);                              /* attack-ramp re-entry */
            soak_cyc++;
            soak_phase = SOAK_RUN;
            soak_step = 0;                                    /* each cycle restarts its walk */
            soak_run_ms = fm1_ms;
            soak_t_next = fm1_ms + SOAK_RUN_MS;
            soak_apply();                                     /* step 0 lands AT the resume edge */
            soak_t_sub = fm1_ms + soak_dwell();
        }
        ui_dirty = 1;
        force_repaint = 1;
    }
    if (soak_phase == SOAK_RUN && fm1_ms >= soak_t_sub) {
        soak_step++;
        soak_t_sub = fm1_ms + soak_dwell();
        soak_apply();
        ui_dirty = 1;
    }
}

/* ---- STATE RECORDING (Workstream C, 2026-12-23): minimal honest persistence ----
 * Remembers the operator's setup across power cycles. Platform facts VERIFIED from
 * firmware/subcore platform.c + store.h (read, not assumed): settings_save/load wrap
 * area_save/area_load with STORE_MAGIC (per-app isolated), a [magic][len][crc32] header
 * written LAST -- "a cut save stays invalid" (power-cut safety, free); CRC32+magic+len
 * validation on load returns -1 and leaves the caller's buffer untouched (corruption
 * refusal is free); one 4 KiB sector at SETTINGS_AT, SECTOR_MAX = 4084 payload bytes;
 * NOR flash ~100k erase cycles per sector. Writes are BOTH debounce-settle-gated AND
 * engine-silence-gated, so the ~50 ms erase (interrupts off) never overlaps rendering:
 * never click, never brick. Epoch field refuses stale schema cleanly on upgrade. */
#define ST_PERSIST_EPOCH   2u        /* schema version; a bump makes older data refuse -> defaults */
#define ST_PERSIST_SETTLE_MS 2000u   /* quiet-after-last-change before a write may land */
enum { ST_P_FACTORY = 0, ST_P_RESTORED, ST_P_REFUSED };  /* boot-recall outcome (INFO reports it) */
typedef struct {
    uint32_t epoch;                  /* ST_PERSIST_EPOCH; mismatch => refuse => factory defaults */
    uint8_t  kn[NP];                 /* freq / level / pattern / context detent positions */
    uint8_t  ui_page;                /* last menu page */
    uint8_t  ui_cur;                 /* cursor row within that page */
    uint8_t  ui_vals[3];             /* animation / backdrop / palette */
    /* P1 wave setup: bit0 = polarity invert (R1), bits1-2 = noise band preset (R3/R5,
     * 0=FULL..3=XOVER). ADOPTION WAVE (A5): bits3-5 = output-ceiling index (0=OFF..7),
     * bits6-7 = zero (future). The field was 'reserved' (zero-filled);
     * EPOCH stays 1 on purpose: a v0.3 record reads back as flags=0 = normal polarity +
     * FULL band + ceiling OFF = exactly its legacy behaviour, so upgrading never wipes an
     * owner's saved setup. New firmware writing flags into the old byte position is equally
     * readable by old firmware (it ignores the byte) — forward-compatible by layout. */
    uint8_t  flags;                  /* bit0 polarity, bits1-2 band, bits3-5 ceiling, bit6 pulse
                                        (A2), bit7 true-pink (A8). ADOPTION-WAVE NOTE: with bit 7
                                        allocated the flags byte is SCHEMA-SATURATED -- every bit
                                        carries meaning, so further flag extensions require an
                                        EPOCH bump (or new struct fields within the 16-byte
                                        alignment); the refusal-on-corruption doctrine is unchanged
                                        (CRC32+magic+length still gate everything). */
    /* ---- B-WAVE schema 2 (EPOCH 1 -> 2): the flags byte was saturated, so the
     * mission-directed extensions ride NEW FIELDS, appended after flags. Layout law:
     * old field offsets never move (forward-compatible by layout, same doctrine as
     * the flags byte itself). An EPOCH-1 record is REFUSED on boot -> factory defaults
     * (loud, INFO-reported, never silently wrong) -- the three-refusal-layer culture is
     * kept verbatim: [1] magic+len+crc32 structural gate (free, platform store.h),
     * [2] epoch gate (below), [3] per-field range gates (below). Wear math unchanged:
     * the settle+silenGed writer cadence governs erase cycles (~100k/sector NOR life),
     * and record growth 16 -> 20 bytes is irrelevant to cycle count (one erase per
     * write regardless of payload size, SECTOR_MAX 4084 >> 20). */
    uint8_t  keymap;                 /* B5/B6: 0 = ANCHORS (shipped semantics, DEFAULT),
                                        1 = ISO 1/3-octave relayout, 2 = CHROMATIC sub-bass */
    uint16_t cal_dv;                 /* B4: multimeter calibration, DECIVOLTS at the 50 Hz
                                        reference tone (0 = UNCALIBRATED: the estimate
                                        refuses to guess -- honesty state, displayed as such) */
    uint8_t  actrim;                 /* B4: <20 Hz AC-coupling shelf compensation 0=OFF 1=ON
                                        (modeled curve; approximation stated on-page) */
    uint8_t  soak_prog;              /* B2: selected soak program 0=LADDER 1=NOISE 2=MIXED.
                                        PROGRAM PREFERENCE persists; live PROGRESS and ARM
                                        NEVER do -- an unattended loud automation must come
                                        back OFF after power loss (A7 danger-mode doctrine
                                        extended: refusal layer 3 keeps arm out of the record
                                        structurally, so no code path can persist it by accident) */
} st_persist_t;                      /* 19 bytes of fields (20 with struct alignment) << SECTOR_MAX */
static uint8_t  st_persist_state = ST_P_FACTORY;   /* recall outcome; REFUSED is the loud diagnostic */
static uint8_t  st_persist_force = 0;             /* SAVE-button request: skip settle, still silence-gated */
static st_persist_t st_committed;                 /* last state written to flash (settle baseline) */
static st_persist_t st_prev_live;                 /* previous poll's live state (change detector) */
static uint32_t st_last_change = 0;               /* fm1_ms when the live state last moved */
static uint32_t st_t_persist = 0;                 /* writer gate clock */
/* epoch + range validity: out-of-band or stale data is REFUSED (-> defaults), never applied */
static uint8_t st_persist_valid(const st_persist_t *r)
{
    uint32_t j;
    if (r->epoch != ST_PERSIST_EPOCH) return 0;
    for (j = 0; j < NP; j++) if (r->kn[j] > 127u) return 0;
    if (r->ui_page >= NPAGES) return 0;
    if (PAGES[r->ui_page].n == 0) { if (r->ui_cur != 0u) return 0; }
    else if (r->ui_cur >= PAGES[r->ui_page].n) return 0;
    if (r->ui_vals[0] > 1u) return 0;             /* animation on/off           */
    if (r->ui_vals[1] > 2u) return 0;             /* backdrop SUBTLE/GRID/DUSK  */
    if (r->ui_vals[2] > 3u) return 0;             /* palette HOUSE/GREY/MONO/PAPER */
    /* B-WAVE schema-2 range layer (refusal layer 3 of 3): every new field gated;
     * out-of-band data REFUSES the whole record -> factory defaults, loud (INFO),
     * never clipped-and-applied. cal_dv ceiling 600 = 60.0 V: any plausible meter
     * reading at any plausible chain fits; garbage refuses. */
    if (r->keymap > 2u) return 0;                 /* ANCHORS / ISO / CHROMATIC        */
    if (r->cal_dv > 600u) return 0;               /* decivolts, 60.0 V ceiling        */
    if (r->actrim > 1u) return 0;                 /* shelf OFF / ON                   */
    if (r->soak_prog > 2u) return 0;              /* LADDER / NOISE / MIXED           */
    /* A8: the flags byte is schema-saturated (all 8 bits carry meaning: pol / band /
     * ceiling / pulse / pink), so EVERY byte value is a legal combination -- the
     * structural checks above (epoch, length, CRC) remain the only refusals. The
     * migration doctrine holds verbatim: a v0.3 record (flags <= 7) reads back as
     * normal polarity + FULL band + ceiling OFF + traditional burst + WHITE-ISH
     * noise = exactly its legacy behaviour. */
    return 1;
}
/* gather the live setup into a record (main-loop-only callers; never ISR) */
static void st_persist_pack(st_persist_t *r)
{
    uint32_t j;
    r->epoch = ST_PERSIST_EPOCH;
    for (j = 0; j < NP; j++) r->kn[j] = KN[j];
    r->ui_page = ui_page;
    r->ui_cur  = ui_cur;
    for (j = 0; j < 3; j++) r->ui_vals[j] = ui_vals[j];
    /* P1: pack the live wave setup into the flags byte (mailboxes are main-loop-owned).
     * A5 extends the same byte: bits3-5 carry the ceiling index. st_persist_same compares
     * the whole byte, so a ceiling tweak is a settle-window reset like any other change. */
    r->flags = (uint8_t)((flg_pol & 1u) | ((flg_band & 3u) << 1) | ((flg_ceil & 7u) << 3)
                       | ((flg_pulse & 1u) << 6) | ((flg_pink & 1u) << 7));
    /* B-WAVE schema-2 seats: appended fields, gathered exactly like the rest. The
     * settle window resets on any of them moving (st_persist_same compares all four),
     * so a calibration tweak or keymap flip coalesces through the SAME writer cadence
     * as every other change -- wear math untouched. ARM/progress are not here because
     * they are not in the record at all (structural refusal, see the seat declaration). */
    r->keymap = (uint8_t)st_keymap;
    r->cal_dv = st_cal_dv;
    r->actrim = (uint8_t)st_actrim;
    r->soak_prog = (uint8_t)st_soak_prog;
}
/* field-wise equality (no libc dependency assumed beyond what platform.c already pulls) */
static uint8_t st_persist_same(const st_persist_t *a, const st_persist_t *b)
{
    uint32_t j;
    if (a->epoch != b->epoch || a->ui_page != b->ui_page || a->ui_cur != b->ui_cur || a->flags != b->flags)
        return 0;
    if (a->keymap != b->keymap || a->cal_dv != b->cal_dv || a->actrim != b->actrim
        || a->soak_prog != b->soak_prog)
        return 0;                                 /* B-wave seats move the settle window like any change */
    for (j = 0; j < NP; j++) if (a->kn[j] != b->kn[j]) return 0;
    for (j = 0; j < 3; j++) if (a->ui_vals[j] != b->ui_vals[j]) return 0;
    return 1;
}

/* the readout string for a frequency in 0.1 Hz units (shared by MAIN + the IMD F1 row) */
static uint32_t st_fx_now(void)
{
    return (uint32_t)(((uint64_t)pub_inc * DISP_INV + (1u << 27)) >> DISP_SHIFT);
}

/* ---- B4 VRMS ESTIMATOR (UI rate only; ZERO ISR contact, ZERO audio-path effect) ----
 * Model (ratified here, registered in TECHNICAL §20.3): the owner measures terminal
 * voltage ONCE with a multimeter -- the 50 Hz reference tone played at FULL level
 * (detent 127) -- and enters the reading in decivolts through the CAL 50HZ seat.
 * Thereafter the instrument scales that calibration by the COMMANDED amplitude ratio:
 * the estimate lives in the command domain (GAIN table, ceiling/sub caps, MIDI CC7
 * override -- every stage that decides what the renderer is ASKED for), so the readout
 * is stable, deterministic and exactly mirror-testable. Transient envelope ramps are
 * deliberately NOT tracked (disclosed limitation: this is a commanded-level estimate,
 * not an oscilloscope). est_cdV = cal_dv * 10 * g_eff / GAIN[127]: at the calibration
 * point (detent 127, no caps, no MIDI) this equals cal_dv * 10 EXACTLY -- the estimate
 * reproduces the entered reading BY CONSTRUCTION. Units: centivolts (0.01 V) for a
 * one-decimal volts display; max 6000 => "60.0 V".
 * AC-trim shelf: when engaged AND the sounding frequency sits below the band floor
 * (reachable ONLY through the A7 SUBLOG ladder, top rung 15.0 Hz), the estimate is
 * multiplied by ACTRIM_Q8[bucket]/256 -- a FIRST-ORDER 13 Hz COUPLING MODEL in the
 * amplitude domain, an approximation stated on-page, never a measurement.
 * Overflow audit (numbers machine-verified): cal_dv <= 600 (range gate), g_eff <= GAIN[127] = 32767 =>
 * 600*10*32767 + 16383 = 196,618,383 < 2^31; quotient <= 6000 fits uint32; the
 * division is 32-BIT (the A3-proved __udivdi3 ban honoured: uint64 MULTIPLY only,
 * the house m15 idiom, cast down before the divide). Shelf stage: 6000*256+128 =
 * 1,536,128 << 2^31 trivially bounded. UNCALIBRATED (cal_dv == 0) is the refusal state: the formatter
 * prints "UNCAL" and NEVER guesses a number. */
static uint32_t st_vrms_est_cdV(void)
{
    uint32_t g, ci, cdV, fx, b;
    if (st_cal_dv == 0u) return 0u;                       /* UNCAL sentinel */
    g = GAIN[KN[1] > 127u ? 127u : KN[1]];                /* commanded Q15 gain */
    if (pub_mlact && midi_lvl_ovr <= 127u)                 /* B1: CC7 override active -- the */
        g = GAIN[midi_lvl_ovr];                           /* engine's OWN latch, published */
    ci = flg_ceil & 7u;                                   /* A5 ceiling composes AFTER, */
    if (ci && g > CEIL_Q15[ci]) g = CEIL_Q15[ci];         /* stricter wins -- the engine's */
    if ((flg_sub & 1u) && g > CEIL_Q15[2]) g = CEIL_Q15[2];  /* own composition order verbatim */
    {   /* the u64 product is PROVEN < 2^31 above, so the cast is lossless and the
         * divide stays 32-BIT -- the __udivdi3 ban forbids 64-bit DIVISION, not
         * 64-bit MULTIPLY; same discipline as the A3 nul-meter (saturate/prove in
         * wide, divide narrow). */
        uint64_t num = (uint64_t)st_cal_dv * 10u * g + (uint64_t)(GAIN[127] / 2u);
        cdV = (uint32_t)num / (uint32_t)GAIN[127];
    }
    fx = st_fx_now();
    if ((st_actrim & 1u) != 0u && fx < FX_LO) {           /* sub-floor only (A7 reachability) */
        /* Bucket mapping RATIFIED BY PART-1's disclosure (gen_tables ACTRIM_Q8 comment +
         * invariant actrim_top_reachable_sane): bucket b = (fx_x10 - 1) / 10, so bucket 0
         * covers 0.1..1.0 Hz and the TOP SUBLOG rung 15.0 Hz (150 x10Hz) lands on bucket
         * 14 -> factor 191/256 = -2.4 dB, exactly the disclosed live-range top. (A plain
         * fx/10 floor would land 15.0 Hz on bucket 15 and contradict the ratified text.)
         * fx >= 1 always in practice (SUBLOG min rung = 10 x10Hz); the guard below is
         * belt-and-braces for fx == 0. Buckets 15..19 are monotone reserves, unreachable. */
        b = (fx > 0u) ? (fx - 1u) / 10u : 0u;
        if (b > 19u) b = 19u;                             /* defensive clamp */
        cdV = (cdV * ACTRIM_Q8[b] + 128u) >> 8;
    }
    return cdV;
}

/* row value strings — every readout the menu can show (buffers are caller-sized >= 16) */
static void st_row_value(const st_row_t *row, char *buf)
{
    uint32_t fx;
    buf[0] = 0;
    switch (row->fmt) {
    case MFMT_DB:
        fmt_dbx10(buf, DBX10[KN[row->aux]]);
        scat(buf, " dB");                                 /* unit casing unified: lowercase d */
        break;
    case MFMT_CTS: {
        int32_t ct = ((int32_t)KN[row->aux] - 64) * 100 / 127;   /* cents, for the readout */
        char tmp[8];
        scat(buf, ct < 0 ? "-" : "+");    /* explicit sign, always: a '0' in the sign slot once
                                             rendered as garbled "00CT" — vision-checked lesson */
        fmt_u(tmp, (uint32_t)(ct < 0 ? -ct : ct));
        scat(buf, tmp);
        scat(buf, " CENTS");                 /* spelled out: "+0 CT" read ambiguously (review r1) */
        break;
    }
    case MFMT_DUR: {
        uint32_t d127 = sweep_d127(KN[row->aux]);
        char tmp[8];
        fmt_fx10(tmp, d127 / 127u * 10u + (d127 * 10u / 127u) % 10u);
        scat(buf, tmp);
        scat(buf, " S");
        break;
    }
    case MFMT_CYC:
        fmt_u(buf, burst_cycles(KN[row->aux]));
        break;
    case MFMT_BW:
        fmt_u(buf, FCHZ[KN[row->aux]]);
        scat(buf, " Hz");
        break;
    case MFMT_FQ:
        fx = st_fx_now();
        fmt_fx10(buf, fx);
        scat(buf, " Hz");
        break;
    case MFMT_INV:                                    /* R1: the ONE control, in degrees */
        scat(buf, flg_pol ? "180 DEG" : "0 DEG");
        break;
    case MFMT_BAND: {                                 /* R3/R5: preset names (edges documented
                                                         in the page note + TECHNICAL/README) */
        static const char *const band_names[4] = {"FULL", "WOOFER", "DEEP", "XOVER"};
        scat(buf, band_names[flg_band & 3u]);
        break;
    }
    case MFMT_CEIL: {                                 /* A5: OFF or the dB step name (-30.0 .. -3.0) */
        uint32_t ci = flg_ceil & 7u;
        if (!ci) {
            scat(buf, "OFF");
        } else {
            fmt_dbx10(buf, CEIL_DBX10[ci]);
            scat(buf, " dB");
        }
        break;
    }
    case MFMT_PULSE: {                                /* A2: train state + the honest rate */
        if (!(flg_pulse & 1u)) scat(buf, "OFF");
        else scat(buf, "ON 1.5 HZ");
        break;
    }
    case MFMT_COLOUR: {                               /* A8: the honest method label ships
                                                         on the row (owner law: whichever
                                                         method wins, label it) */
        if (!(flg_pink & 1u)) scat(buf, "WHITE-ISH (ONE-POLE)");
        else scat(buf, "TRUE PINK (VOSS)");
        break;
    }
    case MFMT_MTR: {                                  /* A6: room dimension in metres, TWO
                                                         decimals (5 cm dial steps deserve
                                                         honest precision: 4.05 M, never a
                                                         truncated 4.0 that lies) */
        uint32_t cm = st_room_cm[row->aux];
        fmt_u(buf, cm / 100u);
        scat(buf, ".");
        {
            uint32_t t1 = (cm % 100u) / 10u, t2 = cm % 10u;
            /* fmt_u OVERWRITES from its argument -- the house append idiom is
             * fmt_u(dst + slen(dst), v) (the head-chip page counter uses it too).
             * A bare fmt_u(buf, ...) after scat() erases what was written so far
             * (vision caught exactly that: every row read "0 M"). */
            fmt_u(buf + slen(buf), t1);
            fmt_u(buf + slen(buf), t2);
        }
        scat(buf, " M");
        break;
    }
    case MFMT_SUB:                                       /* A7: subsonic arm state */
        scat(buf, (flg_sub & 1u) ? "ON 1-15 HZ" : "OFF");
        break;
    case MFMT_SUBWAVE:                                   /* A7: waveform select */
        scat(buf, (flg_tri & 1u) ? "TRIANGLE" : "SINE");
        break;
    case MFMT_CTA: {                                      /* A4: preset member name.
                                         CTA_NOM is x10 Hz; every member renders as whole
                                         Hz or X.5 Hz (315 -> "31.5 HZ"), buffer >= 12
                                         covers the worst "200 HZ" + NUL with room. */
        uint32_t v = flg_cta & 15u;
        if (v == 0u || v > 11u) { scat(buf, "OFF"); break; }
        uint32_t nom = CTA_NOM[v - 1u];
        fmt_u(buf, nom / 10u);
        if (nom % 10u == 5u) scat(buf, ".5");
        scat(buf, " Hz");          /* DriftGuard pins lower-case units (review r1) */
        break;
    }
    case MFMT_PHDEG:                                      /* A3: offset in degrees */
        fmt_u(buf, st_ph_deg);
        scat(buf, " deg");
        break;
    case MFMT_PHDLY:                                      /* A3: R-leg delay in ms */
        fmt_u(buf, st_ph_dly);
        scat(buf, " ms");
        break;
    case MFMT_ARM:                                        /* A3: tool arm state */
        scat(buf, (flg_ph_arm & 1u) ? "ARMED" : "OFF");
        break;
    case MFMT_REST: {                                     /* A4: rest-interval name.
                                         Buffer discipline: callers are sized >= 16, so the
                                         shipped string stays <= 6 chars ("800 MS"); the
                                         back-to-back seam semantics live in the ROWS_CTA
                                         comment + TECHNICAL, not in a 21-char overflow. */
        uint32_t v = flg_rest & 7u;
        if (v > 4u) v = 4u;
        fmt_u(buf, CTA_REST_MS[v]);
        scat(buf, " MS");
        break;
    }
    case MFMT_MOV:
        scat(buf, ui_vals[0] ? "ON" : "OFF");
        break;
    case MFMT_BDP:
        scat(buf, ui_vals[1] == 0 ? "SUBTLE" : ui_vals[1] == 1 ? "GRID" : "DUSK + SUN");
        break;
    case MFMT_PAL:
        scat(buf, ui_vals[2] == 0 ? "HOUSE" : ui_vals[2] == 1 ? "GREY"
                                 : ui_vals[2] == 2 ? "MONO" : "PAPER");
        break;
    case MFMT_KEYMAP:                                        /* B5/B6: preference name.
                                         Buffer discipline: callers are sized >= 16, longest
                                         string stays <= 11 chars ("ISO 1/3 OCT"). */
        scat(buf, st_keymap == 0u ? "ANCHORS" : st_keymap == 1u ? "ISO 1/3 OCT" : "CHROMATIC");
        break;
    case MFMT_VRMSEST: {                                     /* B4: the live terminal-voltage
                                         estimate. UNCAL (cal_dv == 0) is the refusal state --
                                         the instrument NEVER guesses a number it did not calibrate
                                         (same doctrine as the ARM-exclusion refusals). With a
                                         calibration stored: "X.Y V", centivolts -> one decimal.
                                         Overflow/bounds: cdV <= 6000 => "60.0 V" = 6 chars + NUL
                                         <= 16-byte caller buffers. */
        if (st_cal_dv == 0u) { scat(buf, "UNCAL"); break; }
        {
            uint32_t cdV = st_vrms_est_cdV();
            char frac[4];
            fmt_u(buf, cdV / 100u);
            scat(buf, ".");
            fmt_u(frac, (cdV / 10u) % 10u);
            scat(buf, frac);
            scat(buf, " V");
        }
        break;
    }
    case MFMT_CALDV: {                                       /* B4: the stored calibration,
                                         echoed in volts ("12.3 V") so the owner reads back what
                                         the meter said; 0 stays the honest "UNCAL". Max
                                         "60.0 V" (the 600 dV range gate) = 6 chars + NUL. */
        if (st_cal_dv == 0u) { scat(buf, "UNCAL"); break; }
        {
            char frac[4];
            fmt_u(buf, st_cal_dv / 10u);
            scat(buf, ".");
            fmt_u(frac, st_cal_dv % 10u);
            scat(buf, frac);
            scat(buf, " V");
        }
        break;
    }
    case MFMT_ACTRM:                                         /* B4: the modeled AC-coupling
                                         shelf toggle. The APPROXIMATION disclosure rides the
                                         note strip (st_draw_menu_page) exactly while it is
                                         engaged -- on-page honesty, keymap-clamp precedent. */
        scat(buf, (st_actrim & 1u) ? "ON" : "OFF");
        break;
    case MFMT_SOAKPROG:                                      /* B2: the persisted soak program
                                         preference (seat aux 2). Names only -- the machine
                                         latches it at the ARM edge, never mid-session. */
        scat(buf, st_soak_prog == 0 ? "LADDER" : st_soak_prog == 1 ? "NOISE" : "MIXED");
        break;
    case MFMT_SOAKARM:                                       /* B2: arm state. OFF/ARMED from
                                         the session-only mailbox; the countdown row carries
                                         the live phase detail. Buffer discipline: <= 5 chars
                                         against >= 16-byte callers. */
        scat(buf, (flg_soak_arm & 1u) ? "ARMED" : "OFF");
        break;
    case MFMT_SOAKLEFT: {                                    /* B2: live phase countdown, S.s
                                         seconds -- the phase deadline minus now, clamped at
                                         zero (a late render never shows negative time). IDLE
                                         reads "IDLE"; COOL counts the programmed rest down.
                                         Integer tenths: (ms/100)/10 formatting, no float. */
        if (!(flg_soak_arm & 1u)) { scat(buf, "IDLE"); }
        else {
            uint32_t left_ms = (soak_t_next > fm1_ms) ? (soak_t_next - fm1_ms) : 0u;
            char tmp[8];
            /* seconds.tenths in fx10 form: whole = ms/1000, tenth = (ms/100)%10 */
            fmt_fx10(tmp, (left_ms / 1000u) * 10u + (left_ms / 100u) % 10u);
            if (soak_phase == SOAK_COOL) scat(buf, "R");     /* rest countdown marker */
            scat(buf, tmp);
            scat(buf, "s");
        }
        break;
    }
    case MFMT_SOAKCYC:                                       /* B2: completed cycles this
                                         session (RUN->COOL->RUN counted at each resume).
                                         Session-only by the ARM-exclusion law. */
        fmt_u(buf, soak_cyc);
        break;
    case MFMT_REWARM:                                        /* B3: OFF / ARMED -- mailbox
                                         truth (flg_rew_arm aux 11). Session-only by the
                                         ARM-exclusion law: power loss comes back OFF. */
        scat(buf, (flg_rew_arm & 1u) ? "ARMED" : "OFF");
        break;
    case MFMT_REWST:                                         /* B3: engine truth via the
                                         published store: OFF / RUNNING / DONE. The one-shot
                                         completes into DONE and stays there until the hand
                                         toggles ARM off/on (re-armable by hand, disclosed). */
        scat(buf, pub_rew_st == 2u ? "DONE" : (pub_rew_st == 1u ? "RUNNING" : "OFF"));
        break;
    case MFMT_REWPRG:                                        /* B3: schedule percent, UI-rate
                                         store (pub_rew_prog). At rest the row says IDLE --
                                         never a stale number. */
        if (pub_rew_st == 0u) scat(buf, "IDLE");
        else { fmt_u(buf, pub_rew_prog); scat(buf, "%"); }
        break;
    case MFMT_XOVARM:                                        /* A9: OFF / FILTERING --
                                         mailbox truth at UI rate */
        scat(buf, (flg_xov_arm & 1u) ? "FILTERING" : "OFF");
        break;
    case MFMT_XOVFAM: {                                      /* A9: family name from
                                         the session cell (clamped: the UI mx gates
                                         it; the clamp is belt-and-braces) */
        static const char *const XF[3] = {"LR12", "LR24", "BW12"};
        scat(buf, XF[st_xov_fam > 2u ? 2u : st_xov_fam]);
        break;
    }
    case MFMT_XOVCNR:                                        /* A9: corner, Hz -- the
                                         committed grid is the SINGLE SOURCE OF TRUTH
                                         (XOV_CNR_X10 emitted by gen_tables) */
        fmt_u(buf, (uint32_t)(XOV_CNR_X10[st_xov_cnr > 5u ? 5u : st_xov_cnr] / 10u));
        scat(buf, " Hz");                          /* review-r1 unit-casing law: Hz lower-case */
        break;
    default:
        scat(buf, row->fixval ? row->fixval : "");
        break;
    }
}

/* KNOB2 semantics on the selected row. Knob-backed rows write the SAME canonical positions the
 * play layer uses (kn/ -> P[]), so engine glides carry every edit (C5 audited: assignments to
 * ISR-visible state still happen only through P[] from the main loop, and the ISR smooths them).
 * Enum rows clamp at their ends (no wrap — deterministic, testable); fixed rows refuse. */
static void ui_adjust(int32_t delta)
{
    const st_page_t *pg = &PAGES[ui_page];
    const st_row_t *row;
    uint32_t s, mx;
    if (pg->n == 0 || ui_cur >= pg->n)
        return;
    row = &pg->rows[ui_cur];
    if (row->kind == MRK_KNOB) {
        int32_t x = (int32_t)KN[row->aux] + delta;
        if (x < 0) x = 0;
        if (x > 127) x = 127;
        KN[row->aux] = (uint8_t)x;
        P[row->aux] = (uint32_t)x;
        if (row->aux == 0) ev_post(EV_CLRF);        /* the panel wins on touch: MIDI pitch off */
        if (row->aux == 0 && wk_mode) wk_disarm();  /* TONE AT / F1 TONE edits are freq takeovers */
        if (row->aux == 0 && (flg_soak_arm & 1u)) soak_disarm();  /* B2: same law -- a seat edit
                                                 is the owner's hand on the freq control; BOTH
                                                 automation masters yield (one master doctrine) */
        if (row->aux == 1) ev_post(EV_CLRL);        /* MIDI level off */
        ui_dirty = 1;
    } else if (row->kind == MRK_UI) {
        s = row->aux;
        mx = s == 0 ? 1u : s == 1 ? 2u : 3u;
        {
            int32_t v = (int32_t)ui_vals[s] + delta;
            if (v < 0) v = 0;
            if (v > (int32_t)mx) v = (int32_t)mx;
            if ((uint32_t)v != ui_vals[s]) {
                ui_vals[s] = (uint8_t)v;
                if (s == 0)
                    st_anim_off_set(ui_vals[0] ? 0u : 1u);   /* the pref hooks every animation */
                if (s == 2)
                    st_pal_set(ui_vals[2]);                  /* the whole page follows for free */
                force_repaint = 1;                           /* palette/backdrop/motion repaint all */
            }
        }
    } else if (row->kind == MRK_FLAG) {
        /* P1 wave-setup rows: main-loop-owned mailboxes. The engine consumes them at block
         * rate with glide mediation (C5 strict); this branch never touches audio state.
         * Band selection ALSO snaps the context knob to the preset's top edge -- glide-mediated
         * like any knob write (upper-register-anchor precedent), so the preset lands BOTH
         * researched edges; trimming KNOB4 afterwards stays live. Preset FULL leaves the
         * user's corner untouched (no yank back). */
        /* A5/A2/A8/A7/A4: aux selects the mailbox -- 0 polarity (max 1), 1 band (max 3),
         * 2 ceiling (max 7), 3 pulse train (max 1), 4 true pink (max 1), 5 subsonic
         * (max 1), 6 triangle wave (max 1), 7 CTA preset (max 11), 8 rest ladder (max 4).
         * One dispatch, NINE mailboxes; the engine-side consumption doctrine is identical
         * for all of them (block-rate consume, glide or dip mediation, boot-silent landing). */
        uint32_t cur = row->aux == 0 ? flg_pol : row->aux == 1 ? flg_band
                   : row->aux == 2 ? flg_ceil : row->aux == 3 ? flg_pulse
                   : row->aux == 4 ? flg_pink : row->aux == 5 ? flg_sub
                   : row->aux == 6 ? flg_tri : row->aux == 7 ? flg_cta
                   : row->aux == 8 ? flg_rest : row->aux == 9 ? flg_ph_arm
                   : row->aux == 10 ? flg_soak_arm
                   : row->aux == 11 ? flg_rew_arm
                   : row->aux == 12 ? flg_xov_arm : flg_ph_arm;
        uint32_t mx  = row->aux == 0 ? 1u : row->aux == 1 ? 3u
                   : row->aux == 2 ? 7u : row->aux == 7 ? 11u
                   : row->aux == 8 ? 4u : 1u;
        int32_t v = (int32_t)cur + delta;
        if (v < 0) v = 0;
        if (v > (int32_t)mx) v = (int32_t)mx;
        if ((uint32_t)v != cur) {
            if (row->aux == 0) {
                flg_pol = (uint32_t)v;
            } else if (row->aux == 1) {
                flg_band = (uint32_t)v;
                if (v) { KN[3] = (uint8_t)BAND_SNAP[v - 1u]; P[3] = (uint32_t)BAND_SNAP[v - 1u]; }
                /* B2 ARBITRATION: the NOISE-family soak segment COMMANDS flg_band every
                 * sub-step -- an owner band edit while a noise segment is live is a hand
                 * on a machine channel, so the machine yields (hand beats machine). A
                 * ladder-segment edit does NOT collide (the mailbox is inert in SINE
                 * zone): the owner's choice stands until the program's next noise cycle. */
                if (v && (flg_soak_arm & 1u) && soak_noise_seg()) soak_disarm();
            } else if (row->aux == 2) {
                flg_ceil = (uint32_t)v;
            } else if (row->aux == 3) {
                flg_pulse = (uint32_t)v;
            } else if (row->aux == 4) {
                flg_pink = (uint32_t)v;
            } else if (row->aux == 5) {
                flg_sub = (uint32_t)v;
            } else if (row->aux == 6) {
                flg_tri = (uint32_t)v;
            } else if (row->aux == 7) {
                flg_cta = (uint32_t)v;
                if (v) {                              /* member selected: snap the tone to
                                                         the member's detent AND walk the
                                                         voice into BURST -- glide-mediated
                                                         knob writes (BAND_SNAP / wk_arm
                                                         precedent); znew = 65*5/128 = 2 =
                                                         Z_BURST. v == 0 leaves the owner's
                                                         seats untouched (no yank back). */
                    KN[0] = (uint8_t)CTA_DET[v - 1u];
                    P[0] = (uint32_t)CTA_DET[v - 1u];
                    KN[2] = 65; P[2] = 65;
                    /* B2 ARBITRATION: member selection forces zone BURST AND snaps the freq
                     * seat -- both are machine channels under ANY soak program, so the
                     * machine yields (v == 0 leaves the seats untouched: no collision, no
                     * disarm -- the band doctrine verbatim). */
                    if (flg_soak_arm & 1u) soak_disarm();
                }
            } else if (row->aux == 8) {
                flg_rest = (uint32_t)v;
            } else if (row->aux == 9) {
                flg_ph_arm = (uint32_t)v;          /* aux 9: the A3 tool arm */
            } else if (row->aux == 10) {
                flg_soak_arm = (uint32_t)v;        /* aux 10: B2 soak arm -- APPEND-ONLY
                                                     extension of the mailbox namespace */
            } else if (row->aux == 11) {
                flg_rew_arm = (uint32_t)v;         /* aux 11: B3 REW arm -- APPEND-ONLY
                                                     extension; unlisted aux beyond 11 REFUSES
                                                     rather than guesses (stranger-controller
                                                     law). ARBITRATION (documented, §20.5):
                                                     arming the measurement stimulus yields
                                                     EVERY other sound-source machine -- one
                                                     stimulus at a time, because a timing
                                                     reference deconvolves against SILENCE of
                                                     every other source. The reverse holds at
                                                     the walker/soak arm sites (rew_release()).
                                                     Seat edits (freq/zone/etc.) do NOT yield
                                                     the chirp: it overlays the R leg and the
                                                     L programme continues untouched BY DESIGN
                                                     (the bitwise-identity witness proves it). */
                if (v) { wk_disarm(); soak_disarm(); }
            } else if (row->aux == 12) {
                flg_xov_arm = (uint32_t)v;         /* aux 12: A9 crossover arm --
                                                     APPEND-ONLY extension (namespace
                                                     now 0..12; unlisted beyond REFUSES
                                                     rather than guesses -- stranger-
                                                     controller law). NO machine
                                                     arbitration: XOV is a SHAPER, not
                                                     a sound source -- it never owns a
                                                     channel, so walkers/soak/REW run
                                                     through it (documented contrast
                                                     with aux 11, §20.6). */
            }
            ui_dirty = 1;
        }
    } else if (row->kind == MRK_CELL && (row->aux == 3u || row->aux == 4u)) {
        /* A3: the cell namespace EXTENDS past the room trio (aux 0..2 stay ROOM --
         * append-only discipline): aux 3 = phase degrees (step 1 DEGREE -- the owner's
         * 1-degree promise, mx 360), aux 4 = delay ms (step 1, mx 50). Both mirror into
         * the engine mailboxes; the engine's dip-gated consumption carries the musicality
         * (C5 doctrine: a phase/delay change lands at the envelope zero, never mid-cycle).
         * NOTE the deliberate asymmetry vs ROOM: room dims step 5 cm because a centimetre
         * is below the dial's resolution worth having; a DEGREE is the instrument's own
         * published quantum and must move one-to-one. */
        uint16_t *cell = row->aux == 3u ? &st_ph_deg : &st_ph_dly;
        uint32_t mx = row->aux == 3u ? 360u : 50u;
        int32_t v = (int32_t)*cell + delta;           /* step 1: the 1-degree promise */
        if (v < 0) v = 0;
        if ((uint32_t)v > mx) v = (int32_t)mx;
        if ((uint32_t)v != *cell) {
            *cell = (uint16_t)v;
            if (row->aux == 3u) flg_ph_deg = (uint32_t)v;
            else flg_ph_dly_ms = (uint32_t)v;
        }
    } else if (row->kind == MRK_CELL && (row->aux == 5u || row->aux == 6u)) {
        /* A9: the cell namespace EXTENDS past the phase pair (aux 0..2 room, 3..4
         * phase -- append-only discipline): aux 5 = crossover FAMILY (mx 2:
         * LR12/LR24/BW12), aux 6 = CORNER index (mx 5: the 40..200 Hz grid). Step 1
         * per detent = the next member (dial-resolution law). Both mirror into the
         * engine mailboxes; consumption is dip-gated at the envelope zero (C5/P4:
         * a coefficient swap never lands mid-cycle). NO persistence (session input;
         * EPOCH stays 2 -- the schema-2 record is FULL, and 3u would need its own
         * conversation: forward guard honoured). */
        uint16_t *cell = row->aux == 5u ? &st_xov_fam : &st_xov_cnr;
        uint32_t mx = row->aux == 5u ? 2u : 5u;
        int32_t v = (int32_t)*cell + delta;
        if (v < 0) v = 0;
        if ((uint32_t)v > mx) v = (int32_t)mx;
        if ((uint32_t)v != *cell) {
            *cell = (uint16_t)v;
            if (row->aux == 5u) flg_xov_fam = (uint32_t)v;
            else flg_xov_cnr = (uint32_t)v;
        }
    } else if (row->kind == MRK_CELL && row->aux <= 2u) {
        /* A6: session-only calculator cells (room dimensions). Step 5 cm per detent
         * (delta is already folded to +/-1 by the nav rule), clamped to the legal
         * room range. NO engine contact, NO persistence (documented choice: dims are
         * session input, the flags byte is saturated, EPOCH stays 1).
         * A9 HARDENING: this branch now binds aux <= 2 EXPLICITLY -- a stray
         * future aux beyond the XOV pair falls through EVERY branch and
         * refuses (stranger-controller law); it can never index st_room_cm
         * out of bounds. Append-only discipline: aux 0..2 unchanged. */
        int32_t v = (int32_t)st_room_cm[row->aux] + delta * (int32_t)ST_ROOM_STEP;
        if (v < (int32_t)ST_ROOM_LO) v = (int32_t)ST_ROOM_LO;
        if (v > (int32_t)ST_ROOM_HI) v = (int32_t)ST_ROOM_HI;
        if ((uint32_t)v != (uint32_t)st_room_cm[row->aux]) {
            st_room_cm[row->aux] = (uint16_t)v;
            ui_dirty = 1;
        }
    } else if (row->kind == MRK_SEAT) {
        /* B-WAVE schema-2 PREFERENCE SEATS (st_persist_t: keymap/cal_dv/actrim/soak_prog).
         * Seat registry (append-only): aux 0 = st_keymap (mx 2: ANCHORS / ISO / CHROMATIC);
         * aux 1 = st_actrim (mx 1); aux 2 = st_soak_prog (mx 2); aux 3 = st_cal_dv (mx 600,
         * step 1 decivolt -- calibration is a once-ever act: exact meter entry beats dial
         * comfort). Each branch writes its OWN typed seat, clamped to its legal range;
         * consumers read the seat at their own rate (key dispatcher / estimate formatter /
         * soak machine) -- this branch never touches audio state. Unlisted aux REFUSES
         * rather than guesses (the stranger-controller law, applied in-menu). The settle-
         * gated writer coalesces every edit through the SAME cadence as any other change
         * (st_persist_same compares all four seats). */
        int32_t v;
        if (row->aux == 0u) {                       /* st_keymap: B5/B6 dimension */
            v = (int32_t)st_keymap + delta;
            if (v < 0) v = 0;
            if (v > 2) v = 2;
            if ((uint32_t)v != st_keymap) { st_keymap = (uint8_t)v; ui_dirty = 1; }
        } else if (row->aux == 1u) {                /* st_actrim: B4 shelf toggle */
            v = (int32_t)st_actrim + delta;
            if (v < 0) v = 0;
            if (v > 1) v = 1;
            if ((uint32_t)v != st_actrim) { st_actrim = (uint8_t)v; ui_dirty = 1; }
        } else if (row->aux == 2u) {                /* st_soak_prog: B2 program */
            v = (int32_t)st_soak_prog + delta;
            if (v < 0) v = 0;
            if (v > 2) v = 2;
            if ((uint32_t)v != st_soak_prog) { st_soak_prog = (uint8_t)v; ui_dirty = 1; }
        } else if (row->aux == 3u) {                /* st_cal_dv: B4 decivolt entry */
            v = (int32_t)st_cal_dv + delta;
            if (v < 0) v = 0;
            if (v > 600) v = 600;
            if ((uint32_t)v != st_cal_dv) { st_cal_dv = (uint16_t)v; ui_dirty = 1; }
        }
    }
    /* MRK_FIX: refusal is the designed behaviour (nothing to do) */
}

/* menu navigation — one detent, one intention (magnitude folded to a single step: a fast spin
 * delivers repeated detents from the hardware, each its own hop; the host script and the unit
 * mirror agree on this rule exactly). */
static void ui_nav(uint32_t knob, int32_t delta)
{
    const st_page_t *pg = &PAGES[ui_page];
    if (knob == 0) {                                    /* KNOB1: cursor within the page */
        if (pg->n) {
            int32_t c = (int32_t)ui_cur + delta;
            if (c < 0) c = 0;
            if (c > (int32_t)pg->n - 1) c = (int32_t)pg->n - 1;
            if ((uint32_t)c != ui_cur) {
                ui_cur = (uint8_t)c;
                ui_dirty = 1;
            }
        }
    } else if (knob == 1) {                             /* KNOB2: adjust the selected row */
        ui_adjust(delta > 0 ? 1 : delta < 0 ? -1 : 0);
    } else {                                            /* KNOB3 page forward / KNOB4 page back */
        uint32_t np = knob == 2 ? ui_page + 1u : ui_page + NPAGES - 1u;
        ui_page = (uint8_t)(np % NPAGES);
        ui_cur = 0;                                     /* cursor resets on page change (rule) */
        force_repaint = 1;
    }
}

/* ---- page rendering ---- */
static const char *ZONE_NAME[NZONES] = {"SINE", "SWEEP", "BURST", "NOISE", "IMD"};
#define SPLASH_MS 1200u        /* the start screen: ~1.2 s, the panel polled throughout */
#define PAL_AMBER_BASE 1u      /* gfx.c's PALETTES[] index — kept ONLY as the base's crash-screen
                                  guard (the base never initialises pal[]); the app's own look is
                                  the house token table above, which the DISPLAY menu can swap. */

/* header band: title + (zone chip | MENU + page chips) + state pill + state WORD. The pill is an
 * unlabelled lamp in the chip cue-language; the word beside it carries the meaning, because
 * colour is never the only cue (house law). State tones: RUN = ok-teal, FADE = dim half-lamp,
 * SWAP (dip) = sun, STOP = dim outline. */
static void st_draw_head(uint32_t zone, uint32_t state)
{
    char word[12], num[8];
    uint32_t ww, cw, mw, xr = 218u;
    uint16_t tone;
    cv_begin(240, 28, st_tok(ST_PANEL));
    cv_text(6, 6, &FONT_S, "SUBTEST", st_tok(ST_TEXT));
    word[0] = 0;
    if (state & 4u) { scat(word, "SWAP"); tone = st_tok(ST_SUN); }
    else if (state & 16u) { scat(word, "HOLD"); tone = st_tok(ST_SEL); }   /* A1 freeze */
    else if (state & 1u) { scat(word, "RUN"); tone = st_tok(ST_OK); }
    else if (state & 2u) { scat(word, "FADE"); tone = st_tok(ST_DIM); }
    else { scat(word, "STOP"); tone = st_tok(ST_DIM2); }
    /* the pill, far right — SOLID-FILL cue language, both ends (owner review r3, D3: an
     * UNLABelled outline read as "checkbox unchecked = maybe running" in neutral judgement —
     * the off state needed its own unmistakable body). Language: RUNNING = solid ok-teal
     * block; SWAP = solid sun block; FADE = half-lit (top solid, bottom dim ground);
     * STOPPED = RECESSED DARK BLOCK (BG_DEEP fill + dimmed border — a lamp you can see is
     * OFF). The word beside the lamp still carries the meaning; colour is never the only
     * cue (house law). */
    if (state & 4u) {
        cv_rect(222, 8, 12, 12, st_tok(ST_SUN));
    } else if (state & 16u) {
        cv_rect(222, 8, 12, 12, st_tok(ST_SEL));      /* A1 HOLD: solid magenta block */
    } else if (state & 1u) {
        cv_rect(222, 8, 12, 12, st_tok(ST_OK));
    } else if (state & 2u) {
        cv_rect(222, 8, 12, 12, st_mix(st_tok(ST_BG), st_tok(ST_DIM), 15, 100));
        cv_rect(222, 8, 12, 6, st_tok(ST_DIM));
        st_box(222, 8, 12, 12, st_mix(st_tok(ST_DIM), st_tok(ST_BG), 35, 100));
    } else {
        cv_rect(222, 8, 12, 12, st_tok(ST_BG_DEEP));
        st_box(222, 8, 12, 12, st_mix(st_tok(ST_LINE), st_tok(ST_BG), 30, 100));
    }
    ww = (uint32_t)text_w(&FONT_S, word);
    cv_text((int32_t)xr - (int32_t)ww, 6, &FONT_S, word, tone);
    xr -= ww + (menu_on ? 5u : 8u);
    if (menu_on) {
        num[0] = 0;
        fmt_u(num, ui_page + 1u);
        scat(num, "/");
        fmt_u(num + slen(num), NPAGES);
        cw = (uint32_t)st_chip_w((const char *)num);
        xr -= cw + 4u;
        st_chip((int32_t)xr, 5, (int32_t)cw, 18, (const char *)num, ST_T_INFO);
        mw = (uint32_t)st_chip_w("MENU");
        xr -= mw + 4u;
        st_chip((int32_t)xr, 5, (int32_t)mw, 18, "MENU", ST_T_CHANNEL);
    } else {
        cw = (uint32_t)st_chip_w(ZONE_NAME[(zone < NZONES) ? zone : 0]);
        xr -= cw;
        st_chip((int32_t)xr, 5, (int32_t)cw, 18, ZONE_NAME[(zone < NZONES) ? zone : 0], ST_T_CHANNEL);
    }
    cv_rect(0, 27, 240, 1, st_tok(ST_RULE));                         /* the band's hairline */
    cv_blit(0, 0);
}
/* footer band: HOUSE-RAMP hairline + the hint in a BG_DEEP well with a RULE rim (legibility
 * floor: DIM text clears >= 7:1 on EVERY screen, even over a bright backdrop — spec §2 b.9).
 * The caller picks a hint that fits; st_draw_foot measures and refuses to overflow. */
static void st_draw_foot(const char *hint)
{
    int32_t tw = text_w(&FONT_S, hint), bx;
    cv_begin(240, 34, st_tok(ST_BG));
    st_ramp_h(0, 240);
    if (tw > 224) {
        cv_blit(0, 206);
        return;                                                      /* never overflow the well */
    }
    bx = (240 - tw) / 2 - 6;
    cv_rect(bx, 6, tw + 12, (int32_t)FONT_S.h + 4, st_tok(ST_BG_DEEP));
    st_box(bx, 6, tw + 12, (int32_t)FONT_S.h + 4, st_tok(ST_RULE));
    cv_text((240 - tw) / 2, 8, &FONT_S, hint, st_tok(ST_DIM));
    cv_blit(0, 206);
}
/* the big readout: rolling FONT_L numerals + HZ, centred as a group. Value updates arrive via
 * st_update_readout() (roll rules live there); this draws whatever state the field is in. */
static void st_draw_readout(void)
{
    char num[10];
    uint32_t n, grp, xl, xr, hw;
    fmt_fx10(num, st_fx_now());
    n = slen(num);
    hw = (uint32_t)text_w(&FONT_S, "Hz");
    grp = n * 16u + 6u + hw;
    xl = (uint32_t)st_center_x(grp);
    xr = xl + n * 16u;
    cv_begin(240, 40, st_tok(ST_BG));
    st_roll_draw((int32_t)xr, 4, st_tok(ST_TEXT), st_tok(ST_BG));
    cv_text((int32_t)xr + 6, 20, &FONT_S, "Hz", st_tok(ST_MID));   /* unit label lifted with the
                                                                       other secondary grays (r3) */
    cv_blit(0, 30);
}
/* refresh the readout's value from the published increment (call on change, throttled upstream) */
static void st_update_readout(void)
{
    char num[10];
    fmt_fx10(num, st_fx_now());
    st_roll_set(num);
    readout_dirty = 1;
}
/* the level strip: dB readout + fader (slot / SEL fill / TEXT cap pattern). Review r3 nit:
 * the bar must be VERIFIABLE against the number — so the fill is SEGMENTED (9 px blocks,
 * 2 px gaps; each segment ~2.9 dB) and five graduation ticks mark the -48/-36/-24/-12/0 dB
 * quarters under the track. A filled-to-the-third-tick bar reads "-24-ish dB" and the printed
 * number confirms or corrects it — instrument honesty, not decoration.
 * Review r3 D3 second half: while the engine is SILENT the fill drops to a dim HOLD tint
 * (mix SEL->BG 35 %) — the meter keeps telling you the SETTING (numbers never move, the
 * printed dB stays full-bright) but stops screaming "active": a proof-matrix rest frame must
 * not contradict its own label. Running = full SEL fill + TEXT cap, exactly as before. */
static void st_draw_level(uint32_t kn1, uint32_t active)
{
    char db[12];
    uint32_t fw, s;
    uint16_t c_fill = active ? st_tok(ST_SEL) : st_mix(st_tok(ST_SEL), st_tok(ST_BG), 60, 100);
    uint16_t c_tip  = active ? st_tok(ST_TEXT) : st_mix(st_tok(ST_TEXT), st_tok(ST_BG), 60, 100);
    fmt_dbx10(db, DBX10[kn1]);
    scat(db, " dB");
    cv_begin(240, 16, st_tok(ST_BG));
    cv_text(8, 0, &FONT_S, db, st_tok(ST_TEXT));
    cv_rect(84, 5, 148, 6, st_tok(ST_BG_DEEP));
    st_box(84, 5, 148, 6, st_tok(ST_RULE));
    fw = kn1 * 148u / 127u;
    if (fw > 1u) {
        for (s = 0; s + 1u < fw; s += 9u) {                    /* segmented fill */
            uint32_t sw = (fw - 1u - s) > 7u ? 7u : (fw - 1u - s);
            cv_rect((int32_t)(85 + s), 6, (int32_t)sw, 4, c_fill);
        }
        cv_rect(84 + (int32_t)fw - 2, 5, 2, 6, c_tip);
    }
    for (s = 0; s <= 4u; s++)                                  /* quarter graduations */
        cv_rect((int32_t)(84 + 37 * s) - (s ? 1 : 0), 12, 2, 3, st_tok(ST_RULE));
    cv_blit(0, 72);
}
/* the contextual line (zone-specific KNOB4 job + the nudge trim + the MIDI marker) — logic kept
 * verbatim from the v0.1 screen (vision-checked strings), repositioned for the new layout. */
static void st_draw_context(uint32_t zone, uint32_t k4, uint32_t semi, uint32_t state)
{
    char line[28], tmp[8];
    line[0] = 0;
    if (state & 16u) {
        scat(line, "SWEEP HELD");                      /* A1: the held state, named */
    } else if (state & 8u) {
        scat(line, "MIDI PITCH");
    } else if ((pub_wk >> 8) == 1u) {
        /* ITEM-0 vision round 2: name the descent in words -- the triangle alone was
         * judged easy to miss. Static per-arm text (the rung cadence lives in the
         * readout + rail rungs), so the ctx gate below keys on ARM state, not steps. */
        scat(line, "SEQ DESCENDING");
    } else if ((pub_wk >> 8) == 2u) {
        scat(line, "ARP FIGURE");
    } else if (zone == Z_SWEEP) {
        uint32_t d127 = sweep_d127(k4);
        scat(line, "DUR ");
        fmt_fx10(tmp, d127 / 127u * 10u + (d127 * 10u / 127u) % 10u);
        scat(line, tmp);
        scat(line, " S");
    } else if (zone == Z_BURST) {
        scat(line, "CYC ");
        fmt_u(tmp, burst_cycles(k4));
        scat(line, tmp);
    } else if (zone == Z_NOISE) {
        scat(line, "BW ");
        fmt_u(tmp, FCHZ[k4]);
        scat(line, tmp);
        scat(line, " Hz");
    } else {
        int32_t ct = ((int32_t)k4 - 64) * 100 / 127;
        scat(line, "FINE ");
        tmp[0] = ct < 0 ? '-' : '+';
        tmp[1] = 0;
        scat(line, tmp);
        fmt_u(tmp, (uint32_t)(ct < 0 ? -ct : ct));
        scat(line, tmp);
        scat(line, " CENTS");     /* spelled out: the old "+0CT" tail read ambiguously (review r1).
                                     Font-metric reality check: FONT_S covers ASCII 32..126, so
                                     both the lowercase-friendly "CT" alternatives and plain
                                     caps were available — spelling the unit beats recasing it. */
    }
    if (semi != 12u) {
        int32_t t = (int32_t)semi - 12;
        uint32_t at = (uint32_t)(t < 0 ? -t : t);
        scat(line, "  T");
        tmp[0] = (char)(t < 0 ? '-' : '+');
        tmp[1] = 0;
        scat(line, tmp);
        fmt_u(tmp, at);
        scat(line, tmp);
    }
    cv_begin(240, 18, st_tok(ST_BG));
    {
        uint32_t lw = (uint32_t)text_w(&FONT_S, line);
        cv_text(st_center_x(lw), 1, &FONT_S, line, st_tok(ST_MID));   /* lifted one gray step
                                                                         (review r3: secondary-gray
                                                                         discipline — MID token, not
                                                                         an ad-hoc colour; WCAG floor
                                                                         retained: MID sits between
                                                                         ratified DIM 9.70 and TEXT
                                                                         16.87 on the house ground) */
    }
    cv_blit(0, 150);
}
/* ---- the zone-status rail (blit y170): owner review r1 called the v0.1 knob mirrors
 * "unlabeled placeholders" — four identical faint bars that said nothing. Replaced by live,
 * zone-meaningful content: ONE gauge family, five meanings, each answering "what is happening
 * NOW" for the voice that is playing:
 *   SINE  : band position across 20..200 Hz on the LOG scale the KNOB1 ladder traverses
 *           (ITEM-0 adoption wave: the handle used to ride a LINEAR frequency mapping, which
 *           read as inconsistent beside the printed 20/50/100/200 row and the log ladder the
 *           knob itself walks — vision review scored the frame 6/10 on exactly this. The
 *           landmark ticks 50/100 now sit at their true log positions; while the SEQ drop
 *           ladder walks, six rung ticks + a direction arrow mark the descent as a ladder)
 *   SWEEP : sweep progress through the decade (live pub_sw — the ISR's exact counter)
 *   BURST : cycle counter n/N as segmented bars (live pub_bu — phase wraps, exact)
 *   NOISE : corner position across the 100x span — linear-in-knob IS log-in-corner here
 *           because the NBW table is log-spaced, so the bar tells the truth about spectrum
 *   IMD   : the probe's fixed 4:1 balance made visible (LO 80 % / HI 20 % bars)
 * Redraw gates extend the MAIN-body gating (page-aware): zone / k4 / fx / pub_sw / pub_bu
 * / walker-state (bit 19 of the stq tuple: arm/disarm edges without an fx change). */
static void st_edge_label(const char *s, int32_t x, int32_t y)
{
    cv_text(x, y, &FONT_S, s, st_tok(ST_MID));               /* lifted one gray step (r1) */
}
static void st_gauge_bar(int32_t x, int32_t y, int32_t w, uint32_t pos_milli)
{
    int32_t mx;
    cv_rect(x, y, w, 6, st_tok(ST_BG_DEEP));
    st_box(x, y, w, 6, st_tok(ST_RULE));
    mx = x + (int32_t)(w * (pos_milli > 1000u ? 1000u : pos_milli) / 1000u);
    if (mx > x + w - 3)
        mx = x + w - 3;
    cv_rect(mx, y - 2, 3, 10, st_tok(ST_MAGENTA));           /* the marker: active thing = magenta */
}
/* ITEM-0 (adoption wave): the SINE gauge is a LOG-POSITION gauge — the same scale the
 * KNOB1 ladder traverses, so equal detents are equal handle steps and the handle agrees
 * with the readout under the log reading the printed 20/50/100/200 row invites (vision
 * review 6/10: a linear handle read as "wrong place" next to a log-looking scale).
 * Integer inverse of the LADDER table: bracketing-rung scan + rounded Q8 lerp, UI rate
 * only (precedent: st_spec_centre's 24-iteration scan). Overflow audit: (i*256+fr) <=
 * 127*256+255 = 32767; *1000 = 32,767,000 < 2^32; divisor 32512 = 127*256 exact.
 * Mirror-proved in tests/test_adopt_features.py (monotone, endpoints, 60.8 Hz -> 482). */
/* A7 companion mapper: sub-mode frequency (10..150 x10Hz) -> rail position in milli.
 * Mirrors the ENGINE's own walk: KNOB1 Q8 position selects rung si = pos>>8, so the
 * honest UI inverse finds the smallest rung whose value is >= fx and seats it at
 * si*1000/127. Merged low rungs collapse to the same seat (disclosed at generation);
 * the bounded <=128-iteration scan is the same cost class as st_fx_to_pos_milli's. */
static uint32_t st_sub_fx_to_pos_milli(uint32_t fx_x10)
{
    uint32_t i;
    if (fx_x10 <= (uint32_t)SUBLOG[0]) return 0u;
    if (fx_x10 >= (uint32_t)SUBLOG[127]) return 1000u;
    for (i = 0; i < 128u; i++)
        if ((uint32_t)SUBLOG[i] >= fx_x10) break;
    return i * 1000u / 127u;
}
static uint32_t st_fx_to_pos_milli(uint32_t fx_x10)
{
    uint32_t i, fr, j;
    if (fx_x10 <= LADDER[0]) return 0u;
    if (fx_x10 >= LADDER[127]) return 1000u;
    for (i = 0; i < 126u; i++)
        if (fx_x10 < LADDER[i + 1u]) break;
    {
        uint32_t span = LADDER[i + 1u] - LADDER[i];          /* strictly increasing: span >= 1 */
        fr = span ? ((fx_x10 - LADDER[i]) * 256u + span / 2u) / span : 0u;
        if (fr > 255u) fr = 255u;
        j = (i * 256u + fr) * 1000u;
        return j / 32512u;
    }
}
/* ITEM-0: the SEQ drop-ladder reads as a LADDER — six rung ticks at the log positions of
 * the committed LAD_RUNG landings plus a direction cue at the track's low end. VISION
 * ROUND 2 (defects fixed): (1) the UPCOMING rungs — the descent's destination side, below
 * the sounding frequency — burn SUN while visited rungs recede to a dim amber echo; the
 * first cut lit VISITED rungs bright and reviewers read those trailing bars as stray
 * target markers competing with the live handle. (2) the direction cue grew from a thin
 * 2-segment "<" (read as decoration) to a filled triangle pointing AT 20 Hz, the
 * descent's terminus. ARP walks the same rungs as a figure (no single travel direction)
 * -> rungs without the triangle. Pure function of published state (fx + caller's mode
 * flag): anim-off equivalence by construction, redraw gated by the wk-state term (bit
 * 19) added to the rail tuple. */
static void st_draw_seq_rungs(uint32_t fx_x10, uint8_t arrow)
{
    uint32_t j;
    int32_t x, i, hh;
    for (j = 0; j < 6u; j++) {
        uint32_t fxj = LADDER[LAD_RUNG[j]];
        x = 36 + (int32_t)(168u * st_fx_to_pos_milli(fxj) / 1000u);
        cv_rect(x - 1, 17, 2, 12, fxj < fx_x10 ? st_tok(ST_SUN)
                                               : st_mix(st_tok(ST_SUN), st_tok(ST_BG), 55, 100));
    }
    if (!arrow)
        return;
    /* filled triangle, integer column stack (no floats): apex x23/y23, base x33 spanning
     * y18..28; clear of the track box (x36) and of the "20" label row above */
    for (i = 0; i <= 10; i++) {
        hh = i * 5 / 10;                              /* 0..5 half-height, grows rightward */
        cv_rect(23 + i, 23 - hh, 1, 2 * hh + 1, st_tok(ST_SUN));
    }
}
/* ---- F1 spectrum-during-sweep: the ANALYTIC model of what the engine outputs ----
 * Mission honesty law, on-panel and here: bars are driven by taps OFF THE ENGINE'S OWN
 * GENERATED SIGNAL (published increment + smoothed envelope), never by a room measurement --
 * the panel says 'WHAT WE SEND'. A pure tone is ONE spectral line; SPEC_LOBE (generator-
 * gated display convention) draws an illustrative resolution skirt so the peak reads as a
 * peak. PURE function of published state: no animation clock, no hidden easing -- ANIM-OFF
 * equivalence holds by construction (anim-off snaps st_env; identical state => identical
 * bars), and the suites mirror it. Cost census [E]: two call surfaces (status rail while a
 * sweep runs; SWEEP-page glyph under the 100 ms poll); <= 25 fps ceiling inherited from the
 * existing throttles; SPI blit geometry UNCHANGED (same canvas sizes as before) -- added
 * work is ~27 canvas rects per redraw, CPU-side only, negligible against the blit budget. */
static uint32_t st_spec_centre(uint32_t fx_x10)
{
    /* nearest of the 24 log-spaced bins to the sounding frequency (UI-rate linear scan:
     * 24 light iterations, negligible against the blit-bound budget) */
    uint32_t best = 0, bd = 0xFFFFFFFFu, j, e;
    for (j = 0; j < 24u; j++) {
        uint32_t f = LADDER[SPEC_POS[j]];
        e = f > fx_x10 ? f - fx_x10 : fx_x10 - f;
        if (e < bd) { bd = e; best = j; }
    }
    return best;
}
static uint32_t st_spec_bar_px(uint32_t bin, uint32_t hmax, uint32_t centre, uint32_t env_milli)
{
    uint32_t d = bin > centre ? bin - centre : centre - bin;   /* bin-index distance */
    uint32_t w = d < 10u ? SPEC_LOBE[d] : 0u;                  /* Q8 lobe weight */
    /* Display gain x4 (TWO measured vision rounds): the published envelope rides pub_amp's
     * scale -- at the gentle default level st_env sits near ~155 milli, not the ~310 the
     * raw-amplitude arithmetic suggests -- so unboosted (x1) peak bars stood ~3 px on the
     * 36 px rail and x2 still left them ~5-6 px: legible to nobody (both reviews said so
     * plainly, frame-by-frame). An RTA's vertical axis auto-ranges too; the honesty lives
     * in WHAT WE SEND (the content IS the engine's own signal) and in the pure-state inputs
     * (shape tracks the envelope faithfully at any level; anim-off equivalence untouched:
     * env 0 -> h 0 either way). The cap makes loud content clamp at hmax -- saturated
     * columns are meaningful, never overflowing. Overflow proof: env <= 1000, hmax <= 56,
     * w*4 <= 1024 => product <= 57.3M << 2^32. */
    uint32_t h = env_milli * hmax * w * 4u / (1000u * 256u);
    return h > hmax ? hmax : h;
}
static void st_spec_bars(uint32_t x0, uint32_t base_y, uint32_t hmax, uint32_t centre,
                         uint32_t env_milli)
{
    uint32_t i;
    for (i = 0; i < 24u; i++) {
        uint32_t h = st_spec_bar_px(i, hmax, centre, env_milli);
        int32_t x = (int32_t)(x0 + i * 8u);                    /* pitch 8, width 6: 2 px gaps */
        if (h) cv_rect(x, (int32_t)base_y - (int32_t)h, 6, (int32_t)h,
                       i == centre ? st_tok(ST_SUN)                          /* the peak: position */
                                   : st_mix(st_tok(ST_CYAN), st_tok(ST_BG), 30, 100));
        else    cv_rect(x, (int32_t)base_y - 1, 6, 1, st_tok(ST_RULE));      /* presence stub */
    }
}
static void st_draw_status(uint32_t zone, uint32_t k4)
{
    cv_begin(240, 36, st_tok(ST_BG));
    if (zone == Z_SWEEP && (pub_state & 1u)) {
        /* F1 spectrum-during-sweep: while the sweep RUNS, the progress gauge gives way to
         * the analytic bar spectrum -- the tallest bar IS the position (what the gauge said
         * numerically, the picture says energetically). Stopped sweeps fall back to the
         * ratified gauge below: evolution confined to the live moment. Honesty micro-label
         * rides the label row ('WHAT WE SEND' -- full disclosure lives on the SWEEP-page
         * caption + README); edge numbers stay (review r3: every tick carries its number).
         * Heights are a pure function of published state: anim-off equivalence by
         * construction. Redraw cadence inherited: the 50 ms drawn_stq throttle below. */
        uint32_t fx = st_fx_now(), centre = st_spec_centre(fx);
        st_edge_label("20", 8, 0);
        st_edge_label("200", 240 - (int32_t)text_w(&FONT_S, "200") - 8, 0);
        {
            const char *lbl = "WHAT WE SEND";
            uint32_t lw = (uint32_t)text_w(&FONT_S, lbl);
            cv_text((int32_t)((240 - (int32_t)lw) / 2), 0, &FONT_S, lbl, st_tok(ST_MID));
        }
        st_spec_bars(12, 34, 18, centre, st_env);
    } else if (zone == Z_BURST) {
        char line[12], tmp[6];
        uint32_t tgt = burst_cycles(k4), n = pub_bu > tgt ? tgt : pub_bu, i;
        uint32_t lw, seg_w;
        line[0] = 0;
        fmt_u(tmp, n); scat(line, tmp);
        scat(line, " / "); fmt_u(tmp, tgt); scat(line, tmp);
        /* bare "n / N" here: the context line above already carries the SET count ("CYC 8") —
         * stacking two "CYC ..." lines read as a duplicate (owner review round 2). */
        lw = (uint32_t)text_w(&FONT_S, line);
        cv_text((int32_t)((240 - (int32_t)lw) / 2), 0, &FONT_S, line, st_tok(ST_TEXT));
        seg_w = 168u / tgt;                                  /* segmented progress bars */
        for (i = 0; i < tgt; i++)
            cv_rect((int32_t)(36 + i * seg_w), 20, (int32_t)(seg_w - (seg_w > 3u ? 2u : 0u)), 8,
                    i < n ? st_mix(st_tok(ST_BG), st_tok(ST_MAGENTA), 65, 100) : st_tok(ST_RULE));
    } else if (zone == Z_IMD) {
        cv_text(10, 1, &FONT_S, "LO", st_tok(ST_MID));       /* the fixed 4:1 balance, visible */
        cv_rect(36, 4, 168, 8, st_tok(ST_BG_DEEP));
        st_box(36, 4, 168, 8, st_tok(ST_RULE));
        cv_rect(37, 5, (166 * 80) / 100, 6, st_mix(st_tok(ST_BG), st_tok(ST_MAGENTA), 70, 100));
        cv_text(10, 19, &FONT_S, "HI", st_tok(ST_MID));
        cv_rect(36, 22, 168, 8, st_tok(ST_BG_DEEP));
        st_box(36, 22, 168, 8, st_tok(ST_RULE));
        cv_rect(37, 23, (166 * 20) / 100, 6, st_mix(st_tok(ST_BG), st_tok(ST_CYAN), 70, 100));
    } else {
        uint32_t pos;
        const char *lo_s, *hi_s;
        if (zone == Z_SINE && (pub_state & 32u))
                                   { pos = st_sub_fx_to_pos_milli(st_fx_now()); lo_s = "1";  hi_s = "15"; }
        else if (zone == Z_SINE)   { pos = st_fx_to_pos_milli(st_fx_now());      lo_s = "20"; hi_s = "200"; }
        else if (zone == Z_SWEEP) { pos = pub_sw;                                lo_s = "20"; hi_s = "200"; }
        else                     { pos = k4 * 1000u / 127u;                     lo_s = "30"; hi_s = "3 kHz"; }
        if (pos > 1000u)
            pos = 1000u;
        /* label row on top, gauge below (review r3 nit: every tick now carries its number —
         * the old unlabelled landmark ticks were flagged as unmapped) */
        st_edge_label(lo_s, 8, 0);
        st_edge_label(hi_s, 240 - (int32_t)text_w(&FONT_S, hi_s) - 8, 0);
        st_gauge_bar(36, 20, 168, pos);
        if (zone == Z_SINE) {                              /* musical landmarks 50 / 100 Hz */
            /* ITEM-0: landmarks sit at their TRUE LOG positions now (the handle rides the
             * same log scale): 50 Hz -> 398 milli -> x102, 100 Hz -> 699 milli -> x153.
             * The old linear seats (x64/x110) contradicted the log ladder the knob walks. */
            int32_t x50  = 36 + (int32_t)(168u * st_fx_to_pos_milli(500u) / 1000u);
            int32_t x100 = 36 + (int32_t)(168u * st_fx_to_pos_milli(1000u) / 1000u);
            cv_rect(x50 - 1, 18, 2, 10, st_tok(ST_RULE));
            cv_rect(x100 - 1, 18, 2, 10, st_tok(ST_RULE));
            cv_text(x50 - (int32_t)(text_w(&FONT_S, "50") / 2), 0, &FONT_S, "50", st_tok(ST_MID));
            cv_text(x100 - (int32_t)(text_w(&FONT_S, "100") / 2), 0, &FONT_S, "100", st_tok(ST_MID));
            /* ITEM-0: while a walker sounds, the drop ladder is DRAWN as a ladder: six rung
             * ticks at the committed LAD_RUNG log positions (visited = SUN, ahead = RULE) and,
             * for the SEQ descent only, a direction arrow toward 20 Hz. ARP walks the same
             * rungs as a figure (no single travel direction) -> rungs without the arrow. */
            if (pub_wk)
                st_draw_seq_rungs(st_fx_now(), (uint8_t)((pub_wk >> 8) == 1u));
        }
    }
    cv_blit(0, 170);
}

/* ---- per-page contextual glyphs (owner review r1: editor pages wasted ~50 % of the canvas).
 * One small procedural illustration under each page's note line — integer drawing only, no new
 * baked data, house taxonomy colours (scope traces = CYAN, settings accent = MAGENTA/SUN).
 * Every strip clears the footer ramp (y206) with room to spare. */
/* R6 mode-hunting guidance, keyed to the band actually being sounded (st_fx_now reads the
 * engine's published increment, so trim/MIDI/pattern changes move it too). Human placement
 * and blending advice only — NEVER a measurement claim (voice-split law; research digest:
 * deep-end placement sensitivity, the 40-90 Hz narrow-boom hunting zone, mid-bass seat
 * distance, localizable upper bass must be blended, not heard). */
static const char *st_advice_for(uint32_t fx)      /* fx in 0.1 Hz units */
{
    if (fx < 350u)  return "Deep end: small moves count";
    if (fx < 900u)  return "Boom zone: try a new spot";
    if (fx < 1400u) return "Check your seat distance";
    return "Localizable: blend it in";
}
static void st_glyph_tone(void)                  /* TONE: fader mirror + the band-keyed advice.
                                                    A5 RESPACE: the page grew a third row (CEILING),
                                                    so the note strip moved down 32 px and this glyph
                                                    was recomposed into the freed 48 px band at y=156
                                                    (P1 noise-glyph respace precedent: same canvas,
                                                    same elements, tighter rhythm — nothing dropped). */
{
    uint32_t fw = KN[1] * 154u / 127u;
    char db[12];
    uint32_t dw;
    cv_begin(240, 48, st_tok(ST_BG));
    st_edge_label("-48", 6, 1);                              /* the track's own scale ends */
    st_edge_label("0 dB", 196, 1);
    cv_rect(36, 4, 154, 8, st_tok(ST_BG_DEEP));
    st_box(36, 4, 154, 8, st_tok(ST_RULE));
    if (fw > 1u) {
        cv_rect(37, 5, (int32_t)fw - 1, 6, st_tok(ST_SEL));
        cv_rect(36 + (int32_t)fw - 2, 4, 2, 8, st_tok(ST_TEXT));
    }
    fmt_dbx10(db, DBX10[KN[1]]);
    scat(db, " dB");
    dw = (uint32_t)text_w(&FONT_S, db);
    cv_text((int32_t)((240 - (int32_t)dw) / 2), 17, &FONT_S, db, st_tok(ST_MID));
    {
        const char *adv = st_advice_for(st_fx_now());
        uint32_t aw = (uint32_t)text_w(&FONT_S, adv);
        cv_text((int32_t)((240 - (int32_t)aw) / 2), 33, &FONT_S, adv, st_tok(ST_MID));
    }
    cv_blit(0, 156);                                          /* A5: under the 3-row note strip,
                                                                 clear of the footer ramp at 206 */
}
static void st_glyph_sweep(void)                 /* SWEEP: the log-trajectory curve + live dot */
{
    int32_t i, px = 0, py = 0, idx, gy;
    cv_begin(240, 88, st_tok(ST_BG));
    /* faint scope graticule first (r2 review: the rising curve leaves its upper-left triangle
     * empty — reference lines give the void meaning, instrument-language not decoration) */
    for (gy = 1; gy <= 3; gy++)
        cv_line(30, 78 - gy * 16, 210, 78 - gy * 16, st_mix(st_tok(ST_BG), st_tok(ST_LINE), 45, 100));
    cv_line(156, 14, 156, 78, st_mix(st_tok(ST_BG), st_tok(ST_LINE), 35, 100));   /* ~100 Hz */
    for (i = 0; i < 128; i += 8) {                /* 16 chords across the engine's own ladder */
        int32_t x = 30 + (int32_t)i * 180 / 127;
        int32_t y = 78 - (int32_t)((LADDER[i] - 200u) * 64u / 1800u);
        if (i)
            cv_line(px, py, x, y, st_tok(ST_CYAN));
        px = x; py = y;
    }
    idx = (int32_t)(pub_sw * 127u / 1000u);       /* the dot rides the curve exactly */
    cv_rect(30 + (int32_t)idx * 180 / 127 - 1,
            78 - (int32_t)((LADDER[idx] - 200u) * 64u / 1800u) - 1, 3, 3, st_tok(ST_SUN));
    /* F1: the analytic spectrum rises from the baseline IN FRONT OF the trajectory ghost --
     * the curve stays as the map (ratified furniture), the bars are the energy now; the peak
     * bar (SUN) marks the sounding frequency, unlit bins carry a 1 px presence stub (burst-
     * segment precedent). Caption discloses the model on-panel: WHAT WE SEND -- never a room
     * claim (mission honesty law; voice-split). Edge labels re-seated clear of the bar field.
     * Pure-state inputs => anim-off equivalence by construction (see st_spec_bar_px). */
    {
        uint32_t fx = st_fx_now(), centre = st_spec_centre(fx);
        const char *cap = "WHAT WE SEND";
        uint32_t cw = (uint32_t)text_w(&FONT_S, cap);
        cv_text((int32_t)((240 - (int32_t)cw) / 2), 0, &FONT_S, cap, st_tok(ST_MID));
        st_spec_bars(24, 78, 56, centre, st_env);
    }
    st_edge_label("20", 2, 66);
    st_edge_label("200", 216, 6);
    cv_blit(0, 96);
}
static void st_glyph_burst(void)                 /* BURST: live counter + chunky segmented bars */
{
    uint32_t tgt = burst_cycles(KN[3]), n = pub_bu > tgt ? tgt : pub_bu, i;
    char line[8], tmp[6];
    uint32_t lw, seg_w;
    cv_begin(240, 76, st_tok(ST_BG));              /* A2 respace: 88 -> 76 (see blit comment) */
    line[0] = 0;                                   /* "n / N" centred — the LIVE count, riding
                                                       pub_bu through the 100 ms menu poll: the
                                                       page answers "what is happening NOW" even
                                                       from inside the menu (review r2: hollow
                                                       circles said nothing when idle) */
    fmt_u(tmp, n); scat(line, tmp);
    scat(line, " / "); fmt_u(tmp, tgt); scat(line, tmp);
    lw = (uint32_t)text_w(&FONT_L, line);          /* FONT_L: the LIVE count is this page's
                                                       primary numeral — the house typographic
                                                       role allows exactly one big readout per
                                                       screen, and an editor page has none
                                                       otherwise (review r2: the S-size counter
                                                       left the band reading hollow) */
    cv_text((int32_t)((240 - (int32_t)lw) / 2), 2, &FONT_L, line, st_tok(ST_TEXT));
    seg_w = 168u / tgt;                            /* chunky bars; UNLIT segments carry presence
                                                       (LINE tint, not bare ground — r2) */
    for (i = 0; i < tgt; i++)
        cv_rect((int32_t)(36 + i * seg_w), 44, (int32_t)(seg_w - (seg_w > 3u ? 2u : 0u)), 12,
                i < n ? st_mix(st_tok(ST_BG), st_tok(ST_MAGENTA), 65, 100)
                      : st_mix(st_tok(ST_BG), st_tok(ST_LINE), 45, 100));
    cv_line(60, 66, 204, 66, st_mix(st_tok(ST_BG), st_tok(ST_RULE), 60, 100));
                                                       /* the quiet AFTER the count: a faint rule
                                                          carrying the eye down to the footer (r2:
                                                          content must reach the band's bottom like
                                                          the TONE fader does, or the pool reads as
                                                          under-use — measured twice now). A2 RESPACE:
                                                          the PULSE row moved the note strip to
                                                          y104..120, so the canvas compressed
                                                          88 -> 76 and the blit moved 96 -> 124
                                                          (bottom 200, clear of the footer ramp
                                                          at 206) — same elements, tighter rhythm. */
    cv_blit(0, 124);                               /* tucked under the note; leftover pools above
                                                       the footer as margin, not a hole */
}
static void st_glyph_noise(void)                 /* NOISE: the tilt wedge + corner column */
{
    /* P1 respace: the BAND row pushed the note to y104..120, so the old 88-tall wedge at
     * y96 painted over it. Same illustrative maths, compressed span (baseline 78 -> 58),
     * blitted at y124: clears the note above and the footer ramp (y206) below.
     * A8 RESPACE: the COLOUR row pushed the note to y136..152, so the wedge was recomposed
     * into the freed 48 px band at y=156 (canvas 64 -> 48, baseline 58 -> 42, descent span
     * 46 -> 32) -- same illustrative maths, tighter rhythm, nothing dropped (A5 TONE /
     * A2 BURST respace precedent). Bottom 204, clear of the footer ramp at 206. */
    uint32_t k4 = KN[3];
    int32_t mx = 30 + (int32_t)k4 * 180 / 127;
    int32_t my = 6 + (int32_t)(k4 * 32 / 127);           /* the illustrative descent, same maths */
    cv_begin(240, 48, st_tok(ST_BG));
    cv_line(30, 42, 210, 42, st_tok(ST_RULE));           /* baseline */
    cv_line(30, 6, 210, 42, st_tok(ST_CYAN));            /* one-pole tilt, illustrative */
    cv_rect(mx, my, 2, 42 - my, st_tok(ST_SUN));         /* where the corner sits */
    st_edge_label("30", 12, 34);
    st_edge_label("3 kHz", 192, 0);
    cv_blit(0, 156);
}
/* Width audit (FONT_S ~7.5 px/char measured in-app), worst case over the full
 * legal range (2.00..10.00 m): label 3ch -> ends 29 | metres "10.00 M" 7ch @36
 * -> ends 89 | mode "85.8 HZ" 7ch @94 -> ends 147 | lambda "20.0M" 5ch @150
 * -> ends 188 | qw "5.0M" 4ch @190 -> ends 220 | chip 6px @224 -> ends 230.
 * Every seat clears the next; nothing crosses x=236. */
static void st_glyph_room(void)                  /* A6 ROOM: the three axial-mode answers.
                                                    Columns: dim | metres | mode Hz | lambda |
                                                    quarter-wave distance, plus a SOLID SUN
                                                    chip + SUN-tinted numbers when the mode
                                                    sits within 10% of an upper-register KEY
                                                    anchor (the tap-you-can-use highlight;
                                                    solid-fill cue language AND tint -- the
                                                    WORD-free chip is backed by the note
                                                    strip "DOT=KEY WITHIN 10%", so colour is
                                                    never the only cue). Integer maths only,
                                                    straight off the committed helpers; the
                                                    mirror test re-derives every digit shown. */
{
    static const char diml[3][4] = {{'L', 'E', 'N', 0}, {'W', 'I', 'D', 0}, {'H', 'G', 'T', 0}};
    char num[16];
    uint32_t i;
    int32_t y;
    cv_begin(240, 48, st_tok(ST_BG));
    for (i = 0; i < 3u; i++) {
        uint32_t cm = st_room_cm[i];
        int32_t f = st_room_f_x10(cm);
        int32_t an = st_room_anchor_if_close_x10(cm);
        uint32_t lm = 2u * cm / 10u;                    /* lambda = 2L exactly (x10 m) */
        uint32_t qm = cm / 20u;                         /* quarter-wave = L/2 (x10 m)  */
        y = (int32_t)(i * 16);
        cv_text(6, y, &FONT_S, diml[i], st_tok(ST_MID));
        /* metres, TWO decimals (5 cm dial steps deserve honest precision) */
        num[0] = 0;
        fmt_u(num, cm / 100u); scat(num, ".");
        { uint32_t t1 = (cm % 100u) / 10u, t2 = cm % 10u;
          fmt_u(num + slen(num), t1); fmt_u(num + slen(num), t2); }
        scat(num, " M");
        cv_text(36, y, &FONT_S, num, st_tok(ST_TEXT));
        /* axial mode f1 = c/2L (c=343 stated on-page), one decimal */
        num[0] = 0;
        fmt_u(num, (uint32_t)(f / 10)); scat(num, ".");
        { uint32_t t = (uint32_t)(f % 10); fmt_u(num + slen(num), t); }
        scat(num, " HZ");
        cv_text(94, y, &FONT_S, num, an >= 0 ? st_tok(ST_SUN) : st_tok(ST_TEXT));
        /* wavelength identity lam = 2L (displayed for trust; compact seat) */
        num[0] = 0;
        fmt_u(num, lm / 10u); scat(num, ".");
        { uint32_t t = lm % 10u; fmt_u(num + slen(num), t); }
        scat(num, "M");
        cv_text(150, y, &FONT_S, num, st_tok(ST_TEXT));
        /* quarter-wave cancellation distance = L/2 (compact seat) */
        num[0] = 0;
        fmt_u(num, qm / 10u); scat(num, ".");
        { uint32_t t = qm % 10u; fmt_u(num + slen(num), t); }
        scat(num, "M");
        cv_text(190, y, &FONT_S, num, st_tok(ST_TEXT));
        if (an >= 0)
            cv_rect(224, y + 2, 6, 8, st_tok(ST_SUN));   /* the highlight chip */
    }
    cv_blit(0, 156);                                          /* under the 3-row note strip,
                                                                 clear of the footer ramp */
}
/* Width audit (FONT_S ~7.5 px/char): 30 chars max -> 225 px from x=6 -> ends 231 <= 236.
 * Three guidance lines at the proven 16 px pitch (A6 room glyph geometry), blitted under
 * the 3-row note strip, clear of the footer ramp. STATIC on purpose: safety text must not
 * animate; the live state lives in the row values above it. */
static void st_glyph_sub(void)
{
    static const char *guid[3] = {
        "CONE STRAIGHT AT REST. NO RUB.",
        "SLOW 1-5 HZ: LISTEN FOR LEAK",
        "PORTS: CHUFF SHOULD FADE >10"
    };
    uint32_t g;
    cv_begin(240, 48, st_tok(ST_BG));
    for (g = 0; g < 3u; g++)
        cv_text(6, (int32_t)(g * 16), &FONT_S, guid[g], st_tok(ST_MID));
    cv_blit(0, 156);
}
/* Width audit (FONT_S ~7.5 px/char): caption "PICK ONE: IT SNAPS AND PLAYS" = 28 chars
 * -> 210 px from x=4 -> ends 214 <= 236 (the audit limit). Tick ruler: 11 members across
 * x=30..210 (pitch 18), selected member SOLID SUN (the taxonomy's destination-side cue),
 * unselected RULE-dim; end labels "20"/"200" bracket the family; blitted under the 3-row
 * note strip, clear of the footer ramp (A6/A7 geometry). STATIC on purpose -- the preset
 * ruler is a map, not a motion. */
static void st_glyph_cta(void)
{
    uint32_t v = flg_cta & 15u;
    uint32_t i;
    cv_begin(240, 48, st_tok(ST_BG));
    cv_line(30, 30, 210, 30, st_tok(ST_RULE));                  /* the family baseline */
    for (i = 0; i < 11u; i++) {
        int32_t x = 30 + (int32_t)i * 18;
        if (v == i + 1u) cv_rect(x - 2, 22, 5, 16, st_tok(ST_SUN));   /* the selected member */
        else cv_rect(x - 1, 26, 2, 8, st_mix(st_tok(ST_RULE), st_tok(ST_BG), 40, 100));
    }
    st_edge_label("20", 10, 24);
    st_edge_label("200", 218, 24);
    cv_text(4, 2, &FONT_S, "PICK ONE: IT SNAPS AND PLAYS", st_tok(ST_MID));
    cv_blit(0, 156);
}
/* Width audit (FONT_S ~7.5 px/char): the strip reads e.g. "12 MS = 4.12 M = 13.5 FT" --
 * worst case "50 MS = 17.15 M = 56.2 FT" = 25 chars -> 188 px from x=4 -> ends 192 <= 236.
 * The bar spans x=6..234 (228 px) at y=34..40; percent marks under it are three 2-char
 * labels ("0", "50", "100") anchored left/centre/right of the bar -- each <= 15 px, no
 * overlap with the bar itself. Blit geometry identical to A6/A7/A4 (y=156, clear of the
 * footer ramp). THE BAR IS LIVE: pub_ph_null rides the poll cadence below, so the hunt
 * target (flat bar = cancelled legs) is visible WHILE turning OFFSET -- the whole point
 * of a deepest-null tool is that you cannot aim it from a frozen picture. */
static void st_glyph_align(void)
{
    uint32_t dmp = pub_ph_dmp;                       /* latched samples (engine truth) */
    /* CANCELLATION PERCENT off the raw ISR sums -- ONE guarded u32 division per redraw
     * (UI rate; identical discipline to A4's control-rate packet-boundary math -- the ISR
     * itself publishes raw saturated sums and carries no division beyond masks/shifts).
     * cancel = (den - num)*100/den, by the triangle inequality |L+R| <= |L|+|R| the
     * numerator never goes negative, so cancel lives in [0,100]:
     *   cancel =   0% -> the legs are IDENTICAL (fully constructive) -> bar FULL magenta
     *   cancel = 100% -> the legs cancel EXACTLY (the deepest null -- the hunt's target)
     *                  -> bar FLAT/empty, exactly what the page note names.
     * Unarmed or a NON-TONAL voice leaves den == 0 -> nul = 0 -> FULL bar, which is the
     * honest read: L and R are the same signal, so there is nothing cancelling. Proxy
     * honesty: a guidance meter for hunting, never a measurement claim (voice-split law). */
    uint32_t num = pub_nul_num, den = pub_nul_den;
    /* OVERFLOW-SAFE RATIO (house integer law -- no 64-bit anything): scale BOTH operands
     * down by halving until den <= 2^24, so (den-num)*100 fits u32 with room (2^24*100 =
     * 1.68e9 < 4.29e9). Bounded scan, never more than 8 iterations (den enters below
     * 2^32); each halving perturbs the ratio by < 2^-24 relative -- invisible against a
     * 100-step display. Saturation at publish makes num <= den hold by construction, and
     * the triangle inequality makes den-num >= 0 mathematically; the clip below covers
     * the rounding edge only. */
    while (den > (1u << 24)) { den >>= 1; num >>= 1; }
    uint32_t nul = den ? ((den - num) * 100u + den / 2u) / den : 0u;   /* half-up percent */
    if (nul > 100u) nul = 100u;                                /* sat clip (rounding edge) */
    /* ms <-> samples <-> metres <-> feet, ALL integer, c = 343 m/s stated on the page
     * note. Conversion mirrors test_delay_samples_exact exactly: ms = round(smp*1000/44100)
     * rendered as the ROW value would be; metres = smp*343/44100 with 2 decimals carried
     * as hundredths-of-metre (integer); feet = metres*3.28084 approximated by
     * ft10 = m_hundredths * 328 / 100 (0.3% honesty band disclosed in TECHNICAL.md). */
    /* conversions (all half-up, overflow-audited against dmp <= 2205):
     *   ms  = (dmp*100 + 2205) / 4410      -- EXACTLY the mirror proved in-suite
     *                                            (A3PhaseAlignment::test_delay_samples_exact)
     *   m_h = (dmp*343*100 + 22050) / 44100 -- hundredths of metre, c = 343 m/s stated on-page
     *   ft10 = (m_h*328 + 500) / 1000       -- tenths of foot, 0.3% honesty band disclosed */
    uint32_t ms = (dmp * 100u + 2205u) / 4410u;
    uint32_t m_h = (dmp * 343u * 100u + 22050u) / 44100u;
    uint32_t ft10 = (m_h * 328u + 500u) / 1000u;
    char buf[32];                                     /* worst case "50 MS = 17.15 M = 56.3 FT"
                                                         = 25 chars + NUL; bounds are exact by
                                                         construction (ms<=50, m_h<=1715,
                                                         ft10<=563) -- no clip needed, none
                                                         claimed */
    cv_begin(240, 48, st_tok(ST_BG));
    /* APPEND IDIOM (house law): fmt_u OVERWRITES from its argument -- every write after
     * the first must ride fmt_u(buf + slen(buf), v) or the prefix vanishes (the ROOM
     * formatter's four-site bug, never repeated here) */
    fmt_u(buf, ms);
    scat(buf, " MS = ");
    fmt_u(buf + slen(buf), m_h / 100u);
    scat(buf, ".");
    fmt_u(buf + slen(buf), m_h % 100u);
    scat(buf, " M = ");
    fmt_u(buf + slen(buf), ft10 / 10u);
    scat(buf, ".");
    fmt_u(buf + slen(buf), ft10 % 10u);
    scat(buf, " FT");
    cv_text(4, 2, &FONT_S, buf, st_tok(ST_MID));
    /* the null bar: full width = the reference magnitude; the FILLED part shrinks toward
     * zero as the legs cancel. Filled = (100 - nul)% of span, MAGENTA (the taxonomy's
     * active-thing colour); the empty remainder stays RULE-dim so the frame never lies
     * about its extent. A flat bar (nul ~ 100 => filled ~ 0) IS the target -- the page
     * note says exactly that. Geometry: conversion text y=2..~10, bar y=24..30, scale
     * labels y=34..~42 -- everything inside the 48 px strip (FONT_S ~8 px tall; the old
     * y=42 placement would have run 2 px past the blit edge -- caught pre-build). */
    cv_rect(6, 24, 228, 6, st_mix(st_tok(ST_RULE), st_tok(ST_BG), 40, 100));
    {
        uint32_t filled = (100u - (nul > 100u ? 100u : nul)) * 228u / 100u;
        if (filled) cv_rect(6, 24, filled, 6, st_tok(ST_MAGENTA));
    }
    cv_text(6, 34, &FONT_S, "0", st_tok(ST_DIM));
    cv_text(117, 34, &FONT_S, "50", st_tok(ST_DIM));
    /* x=212, NOT 222: "100" is ~22 px wide at FONT_S -- 222 ran the final glyph past the
     * 240 px edge (vision-review catch on dinghy-12900); 212 ends at ~234, inside the
     * 236 px audit limit */
    cv_text(212, 34, &FONT_S, "100", st_tok(ST_DIM));
    cv_blit(0, 156);
}
static void st_glyph_display(void)               /* DISPLAY: backdrop thumbnails, active framed.
                                                    B5/B6: KEYMAP made this the FOURTH row -> the
                                                    note strip moved down 32 px and these
                                                    thumbnails were recomposed into the freed
                                                    18 px band @186..204 (A5/A2/A8 respace
                                                    precedent: identity preserved, scale
                                                    reduced -- SUBTLE ground / GRID horizon+
                                                    rays / DUSK gradient+disc, active frame
                                                    magenta exactly as before). */
{
    int32_t i, x;
    uint32_t r;
    cv_begin(240, 18, st_tok(ST_BG));
    for (i = 0; i < 3; i++) {
        x = 40 + i * 58;
        if (i == 0) {                                    /* SUBTLE: plain ground */
            cv_rect(x, 2, 44, 14, st_tok(ST_BG_DEEP));
        } else if (i == 1) {                             /* GRID: horizon + rays */
            cv_line(x, 9, x + 44, 9, st_mix(st_tok(ST_CYAN), st_tok(ST_BG), 40, 100));
            cv_line(x + 22, 2, x, 16, st_mix(st_tok(ST_CYAN), st_tok(ST_BG), 55, 100));
            cv_line(x + 22, 2, x + 44, 16, st_mix(st_tok(ST_CYAN), st_tok(ST_BG), 55, 100));
        } else {                                         /* DUSK + SUN: gradient sliver + disc */
            for (r = 0; r < 14; r += 2)
                cv_rect(x, 2 + (int32_t)r, 44, 2,
                        st_mix(st_tok(ST_PEACH), st_tok(ST_MAGENTA), r * 100 / 14, 100));
            st_disc(x + 22, 9, 3, st_tok(ST_SUN));
        }
        st_box(x - 1, 1, 46, 16,
               (uint32_t)i == ui_vals[1] ? st_tok(ST_MAGENTA) : st_tok(ST_RULE));
    }
    cv_blit(0, 186);
}
/* one editor row: selected = stronger magenta-tinted band (22 % — one step up from SURF's 12 %,
 * owner review r1: the old band read too faint at arm's length) + magenta tick + TEXT value;
 * unselected = MID label + MID value (lifted one gray step, r1); fixed rows wear their refusal
 * as design ((FIXED) in the value, DIM2 ink — deliberately quieter than anything editable).
 * Geometry: 26 px box on a 32 px pitch (r1: even out the rhythm, use the vertical canvas). */
static void st_draw_row(uint32_t i, uint32_t y)
{
    const st_page_t *pg = &PAGES[ui_page];
    const st_row_t *row = &pg->rows[i];
    char val[24];
    uint32_t vw;
    st_row_value(row, val);
    vw = (uint32_t)text_w(&FONT_S, val);
    cv_begin(240, 26, st_tok(ST_BG));
    if (i == ui_cur) {
        cv_rect(4, 0, 232, 26, st_mix(st_tok(ST_BG), st_tok(ST_MAGENTA), 22, 100));
        cv_rect(4, 0, 3, 26, st_tok(ST_MAGENTA));
    }
    cv_text(12, 5, &FONT_S, row->label, i == ui_cur ? st_tok(ST_TEXT) : st_tok(ST_MID));
    cv_text((int32_t)(228 - (int32_t)vw), 5, &FONT_S, val,
            row->kind == MRK_FIX ? st_tok(ST_DIM2)
                                 : i == ui_cur ? st_tok(ST_TEXT) : st_tok(ST_MID));
    cv_blit(0, (uint32_t)y);
}
/* the INFO card: about + the support identity. Built from direct lcd fills (the card ground and
 * its bezel are solid rects — no canvas needed) + text strips cleared to the card colour. */
static void st_draw_info(void)
{
    int32_t x0 = 16, y0 = 36, w = 208, h = 168;
    lcd_fill((uint32_t)x0, (uint32_t)y0, (uint32_t)w, (uint32_t)h, st_tok(ST_PANEL));
    lcd_fill((uint32_t)x0 - 2, (uint32_t)y0 - 2, (uint32_t)w + 4, 2, st_tok(ST_BG_DEEP));
    lcd_fill((uint32_t)x0 - 2, (uint32_t)y0 + h, (uint32_t)w + 4, 2, st_tok(ST_BG_DEEP));
    lcd_fill((uint32_t)x0 - 2, (uint32_t)y0, 2, (uint32_t)h, st_tok(ST_BG_DEEP));
    lcd_fill((uint32_t)x0 + w, (uint32_t)y0, 2, (uint32_t)h, st_tok(ST_BG_DEEP));
    lcd_fill((uint32_t)x0 - 3, (uint32_t)y0 - 3, (uint32_t)w + 6, 1, st_tok(ST_LINE));
    lcd_fill((uint32_t)x0 - 3, (uint32_t)y0 + h + 2, (uint32_t)w + 6, 1, st_tok(ST_LINE));
    lcd_fill((uint32_t)x0 - 3, (uint32_t)y0 - 3, 1, (uint32_t)h + 6, st_tok(ST_LINE));
    lcd_fill((uint32_t)x0 + w + 2, (uint32_t)y0 - 3, 1, (uint32_t)h + 6, st_tok(ST_LINE));
    lcd_fill((uint32_t)x0 - 2, (uint32_t)y0 - 2, (uint32_t)w + 4, 1,
             st_mix(st_tok(ST_CHROME), st_tok(ST_BG), 30, 100));
    /* title + two resting mini-cones (the duo at rest — the product, introduced) */
    cv_begin(240, 36, st_tok(ST_PANEL));
    {
        uint32_t tw = (uint32_t)text_w(&FONT_L, "SUBTEST");
        cv_text(st_center_x(tw), 2, &FONT_L, "SUBTEST", st_tok(ST_TEXT));
        st_circ(38, 18, 12, st_mix(st_tok(ST_LINE), st_tok(ST_CHROME), 25, 100));
        st_disc(38, 18, 4, st_tok(ST_DIM2));
        st_circ(202, 18, 12, st_mix(st_tok(ST_LINE), st_tok(ST_CHROME), 25, 100));
        st_disc(202, 18, 4, st_tok(ST_DIM2));
    }
    cv_blit(0, 52);
    cv_begin(240, 18, st_tok(ST_PANEL));
    {
        uint32_t vw = (uint32_t)text_w(&FONT_S, APP_VER);
        cv_text(st_center_x(vw), 1, &FONT_S, APP_VER, ST_T_INFO);
    }
    cv_blit(0, 96);
    /* P1 R9 protection honesty: the two attribution strips merge into one (both facts kept:
     * SubCore credit + GPL-3.0 licence; LICENSING.md carries the full detail) to free a band
     * for the duty advisory. Width-audited: 20 chars at FONT_S keeps clear of the card bezel
     * with room to spare -- verified on the rendered frame, not assumed. */
    cv_begin(240, 18, st_tok(ST_PANEL));
    {
        const char *s = "ON SUBCORE - GPL-3.0";
        uint32_t sw = (uint32_t)text_w(&FONT_S, s);
        cv_text(st_center_x(sw), 1, &FONT_S, s, st_tok(ST_MID));   /* lifted one gray step (r1) */
    }
    cv_blit(0, 120);
    cv_begin(240, 18, st_tok(ST_PANEL));
    {
        /* R9 duty advisory: sustained tones and noise are operator-monitored BY DESIGN (this
         * is a test instrument -- calibration listening legitimately runs minutes); the timed
         * voices carry hard caps already (sweep <= 19.07 s by construction, burst auto-stops
         * after <= 16 cycles). This line states the thermal responsibility plainly; the full
         * policy lives in README (musician voice) + TECHNICAL.md §protection. Advisory register:
         * ST_MID like the other standing lines -- the WARN token stays reserved for abnormal
         * states (REFUSED recall), proportionate culture. */
        const char *s = "GIVE DRIVERS A REST";
        uint32_t sw = (uint32_t)text_w(&FONT_S, s);
        cv_text(st_center_x(sw), 1, &FONT_S, s, st_tok(ST_MID));
    }
    cv_blit(0, 140);
    cv_begin(240, 18, st_tok(ST_PANEL));
    {
        /* the identity string for support conversations: stamped WITH the release act, never
         * silently (docs/IDENTITIES.md minor-digit rule; duty flagged in TECHNICAL.md §identity).
         * v0.2 shipped FM-1_652; this act re-points to FM-1_653 at tag subtest-v0.3. */
        const char *s = "SUPPORT ID FM-1_654";
        uint32_t sw = (uint32_t)text_w(&FONT_S, s);
        cv_text(st_center_x(sw), 1, &FONT_S, s, st_tok(ST_MID));
    }
    cv_blit(0, 162);
    cv_begin(240, 16, st_tok(ST_PANEL));
    {
        /* Workstream C: the honest setup-recall outcome, reported distinctly so an absent or
         * corrupt saved state is NEVER a silent wrong-state (house exit-family culture). RESTORED
         * and FACTORY are neutral notes; REFUSED wears the warning token -- loud, but proportionate
         * (a config fallback is not a fatal error, so no crash-screen alarm). Mechanism lives in
         * TECHNICAL.md §persistence; this is plain instrument voice. */
        const char *s = st_persist_state == ST_P_RESTORED ? "SETUP RESTORED"
                      : st_persist_state == ST_P_REFUSED  ? "SAVED DATA UNREADABLE"
                                                          : "FACTORY DEFAULTS";
        uint32_t tw = (uint32_t)text_w(&FONT_S, s);
        cv_text(st_center_x(tw), 0, &FONT_S, s,
                st_persist_state == ST_P_REFUSED ? ST_T_WARN : st_tok(ST_MID));
    }
    cv_blit(0, 186);
}
/* the MAIN body — shared by the play layer and menu page 1 (monitoring): readout, level, the
 * duo, context, status rail. Bands sit at fixed y so partial updates stay cheap. */
static void st_draw_main_body(void)
{
    st_draw_readout();
    st_draw_level(KN[1], pub_state & 1u);
    st_draw_speakers();
    st_draw_context(pub_zone, KN[3], pub_semi, pub_state);
    st_draw_status(pub_zone, KN[3]);
}
static void st_draw_menu_page(void)
{
    const st_page_t *pg = &PAGES[ui_page];
    uint32_t i;
    st_draw_head(pub_zone, pub_state);
    if (ui_page == PG_MAIN) {
        st_draw_main_body();
        st_draw_foot("K1 ROW   K2 SET   K3/K4 PAGE");
        return;
    }
    if (ui_page == PG_INFO) {
        st_draw_info();
        st_draw_foot("SEL EXIT");
        return;
    }
    for (i = 0; i < pg->n; i++)
        st_draw_row(i, 34u + i * 32u);                  /* 32 px pitch (r1: even rhythm, full canvas) */
    if (pg->note) {
        cv_begin(240, 16, st_tok(ST_BG));
        {
            /* B5/B6: when the owner reinterprets the keyboard, the note strip SPEAKS THE
             * CONSEQUENCE (clamp disclosures -- honesty on-page, not buried in docs). Both
             * strings stay <= 26 chars, width-audited against FONT_S ~7.5 px/char at 240 px;
             * ALL-CAPS matches the ALIGN note precedent for technical statements. */
            const char *note = pg->note;
            if (ui_page == PG_DISPLAY && st_keymap == 1u) note = "16+250 LAND ON BAND EDGES";
            if (ui_page == PG_DISPLAY && st_keymap == 2u) note = "LOW 4 NOTES CLAMP TO 20 HZ";
            /* B4: while the modeled AC-coupling shelf is engaged, the VOLTS strip SAYS SO --
             * the <20 Hz trim curve is a first-order 13 Hz MODEL, an approximation, never a
             * measurement of the owner's real chain (mission honesty law; keymap-clamp
             * precedent for state-dependent disclosures). Width-audited: 24 chars x ~7.5 px
             * = ~180 px < 240 px canvas, same budget as the base note. */
            if (ui_page == PG_VOLTS && (st_actrim & 1u)) note = "SUB-20HZ TRIM IS A MODEL";
            /* B2: while the soak machine is armed, the strip discloses the CADENCE it is
             * running (the programmed rest is part of the feature, stated on-page like the
             * B4 model disclosure). Width-audited: 18 chars x ~7.5 px = ~135 px < 240 px. */
            if (ui_page == PG_SOAK && (flg_soak_arm & 1u)) note = "RUN 20S - REST 10S";
            /* B3: while the REW sweep is RUNNING the strip discloses WHERE the stimulus
             * lives (R leg only -- the honest framing the base note carries). Width-audited:
             * 22 chars x ~7.5 px = ~165 px < 240 px. */
            if (ui_page == PG_REW && pub_rew_st == 1u) note = "SWEEPING RIGHT CHANNEL";
            /* A9: while the crossover is armed the strip discloses that BOTH legs
             * are being shaped (the topology itself lives on the LAW row). Width-
             * audited: 19 chars x ~7.5 px = ~143 px < 240 px. */
            if (ui_page == PG_XOV && (flg_xov_arm & 1u)) note = "FILTERING BOTH LEGS";
            uint32_t nw = (uint32_t)text_w(&FONT_S, note);
            /* ST_MID: describing text lifted one house-gray step above DIM (owner review r1 —
             * DIM-on-BG read faint at 240 px). DIM2 stays reserved for the deliberately-muted
             * refusal signal on fixed rows. Sentence case with proper units (Hz/kHz/dB): the
             * panel voice reads calmer than ALL-CAPS shout at this size. */
            cv_text(st_center_x(nw), 0, &FONT_S, note, st_tok(ST_MID));
        }
        cv_blit(0, 34u + pg->n * 32u + 6u);
    }
    switch (ui_page) {                                  /* contextual glyphs (r1: fill the band) */
    case PG_TONE:    st_glyph_tone();    break;         /* fader mirror @132..188   */
    case PG_SWEEP:   st_glyph_sweep();   break;         /* log curve + live dot     */
    case PG_BURST:   st_glyph_burst();   break;         /* beads + the quiet after  */
    case PG_NOISE:   st_glyph_noise();   break;         /* tilt wedge + corner      */
    case PG_ROOM:    st_glyph_room();    break;         /* A6: axial-mode answers  */
    case PG_SUB:     st_glyph_sub();     break;         /* A7: safety guidance     */
    case PG_CTA:     st_glyph_cta();     break;         /* A4: preset family ruler */
    case PG_ALIGN:   st_glyph_align();   break;         /* A3: null bar + delay strip */
    case PG_DISPLAY: st_glyph_display(); break;         /* backdrop thumbnails      */
    default: break;   /* IMD: four rows at 32 px pitch already fill the page        */
    }
    st_draw_foot("K1 ROW   K2 SET   K3/K4 PAGE");
}
/* full repaint of whatever is on screen (page flips, palette swaps, menu toggles, boot) */
static void st_force_paint(void)
{
    lcd_fill(0, 0, 240, 240, st_tok(ST_BG));
    if (menu_on)
        st_draw_menu_page();
    else {
        st_draw_head(pub_zone, pub_state);
        st_draw_main_body();
        st_draw_foot("PLAY RUN SEL MENU HOME FADE");
    }
    lcd_sync();
}
static void splash(void)
{
    uint32_t t0 = fm1_ms;
    lcd_fill(0, 0, 240, 240, st_tok(ST_BG));
    cv_begin(240, 36, st_tok(ST_BG));
    {
        uint32_t tw = (uint32_t)text_w(&FONT_L, "SUBTEST");
        cv_text(st_center_x(tw), 2, &FONT_L, "SUBTEST", st_tok(ST_TEXT));
        st_circ(40, 18, 13, st_mix(st_tok(ST_LINE), st_tok(ST_CHROME), 25, 100));
        st_disc(40, 18, 4, st_tok(ST_DIM2));
        st_circ(200, 18, 13, st_mix(st_tok(ST_LINE), st_tok(ST_CHROME), 25, 100));
        st_disc(200, 18, 4, st_tok(ST_DIM2));
    }
    cv_blit(0, 70);
    cv_begin(240, 20, st_tok(ST_BG));
    {
        uint32_t vw = (uint32_t)text_w(&FONT_S, APP_VER);
        cv_text(st_center_x(vw), 2, &FONT_S, APP_VER, st_tok(ST_DIM));
    }
    cv_blit(0, 116);
    cv_begin(240, 20, st_tok(ST_BG));
    {
        const char *hint = "PLAY RUN   SEL MENU";
        uint32_t hw = (uint32_t)text_w(&FONT_S, hint);
        cv_text(st_center_x(hw), 2, &FONT_S, hint, st_tok(ST_DIM2));
    }
    cv_blit(0, 146);
    lcd_sync();
    while (fm1_ms - t0 < SPLASH_MS)
        platform_poll();
    lcd_fill(0, 0, 240, 240, st_tok(ST_BG));
    lcd_sync();
}

/* ---- the main loop: the operator's setup is remembered across power cycles (Workstream C --
   recall at boot, debounce-settle + silence-gated writes below); the engine owns the clock;
   this loop owns the panel and posts intentions through the event ring. ALL animation ticks hang
   off fm1_ms wall-clock gates (host and device agree frame-for-frame; a dropped tick only ever
   slows a picture, never the sound). */
static void app_main(void)
{
    uint32_t prev = 0, k;
    uint32_t drawn_zone = ~0u, drawn_state = ~0u, drawn_fx = ~0u, drawn_lvl = ~0u, drawn_ctx = ~0u,
            drawn_page = ~0u, drawn_stq = ~0u, drawn_run = ~0u;
    uint32_t t_freq = 0, t_lvl = 0, t_spk = 0, t_roll = 0, t_menu = 0, t_status = 0, t_menu_poll = 0;
    uint32_t spk_sig = ~0u;
    int32_t e_;

    lcd_fill(0, 0, 240, 240, st_tok(ST_BG)); lcd_sync();   /* first of all: the night indigo wipes */
    /* STATE RECALL (Workstream C): restore the operator's last setup, or fall back to the
     * compiled defaults with a distinct, honest outcome -- house culture is never a silent
     * wrong-state. settings_load validates magic+len+crc32 and returns -1 on absent/corrupt,
     * leaving `rec` untouched; the epoch + range check then refuses stale/out-of-band data too.
     * Absent (first run) and REFUSED (unreadable) both land on factory defaults; they differ
     * only in what the INFO page reports. A valid record is applied to KN/P/ui_* before the
     * palette + motion hooks so the recalled prefs take effect on the very first frame. */
    {
        st_persist_t rec;
        int rc = settings_load(&rec, sizeof rec);
        if (rc == 0 && st_persist_valid(&rec)) {
            uint32_t j;
            for (j = 0; j < NP; j++) { KN[j] = rec.kn[j]; P[j] = rec.kn[j]; }
            ui_page = rec.ui_page;
            ui_cur  = rec.ui_cur;
            for (j = 0; j < 3; j++) ui_vals[j] = rec.ui_vals[j];
            /* P1 wave setup recall: mailboxes are main-loop-owned; landing them here means
             * the engine's first block_update sees the recalled polarity/band/ceiling before
             * any sound exists. A v0.3 record reads flags=0 => normal polarity + FULL band +
             * ceiling OFF => legacy behaviour.
             *
             * ===== A5 SAFE-BOOT-SILENT CONTRACT (formalised this wave) =====
             * This recall path writes PARAMETERS ONLY. It must NEVER post EV_PLAY, call
             * begin_run(), start_home(), or touch eng_t: the engine zero-initialises to
             * ST_STOP with g_run = 0, so power-on is silent whatever the saved setup was,
             * and sound exists only after an explicit owner action (PLAY, or a walker arm
             * from STOP). Contractualised three ways: (1) this comment + the README
             * musician-language sentence; (2) a source-guard test scanning this region for
             * forbidden calls (tests/test_adopt_features.py); (3) runtime proof -- every
             * host render begins with exact-zero samples until the script's first trigger
             * (the z-a5 probe asserts leading silence on a fresh render). Downgrade story:
             * an older firmware refusing flags>0x07 lands on factory defaults -- loud,
             * never silently wrong (house culture). */
            flg_pol  = rec.flags & 1u;
            flg_band = (rec.flags >> 1) & 3u;
            flg_ceil = (rec.flags >> 3) & 7u;
            flg_pulse = (rec.flags >> 6) & 1u;      /* A2 */
            flg_pink = (rec.flags >> 7) & 1u;       /* A8 */
            /* B-WAVE schema-2 seats land here too -- PARAMETERS ONLY, same contract:
             * a recalled keymap/calibration/shelf/soak-preference changes what the
             * instrument WILL do when operated, never that it IS sounding. The soak
             * ARM is not recalled because it was never recorded (structural refusal). */
            st_keymap = rec.keymap;
            st_cal_dv = rec.cal_dv;
            st_actrim = rec.actrim;
            st_soak_prog = rec.soak_prog;
            st_persist_state = ST_P_RESTORED;
        } else {
            for (k = 0; k < NP; k++) KN[k] = (uint8_t)P[k];   /* the compiled gentle defaults */
            flg_pol = 0; flg_band = 0; flg_ceil = 0; flg_pulse = 0; flg_pink = 0; /* factory: normal
                                      polarity, FULL band, ceiling OFF, traditional burst, white-ish
                                      noise (A2/A8 byte-transparent defaults) */
            st_keymap = 0; st_cal_dv = 0; st_actrim = 0; st_soak_prog = 0;   /* B-wave factory: ANCHORS
                                      semantics, UNCALIBRATED estimate (refuses to guess), shelf OFF,
                                      LADDER program -- the honest starting states, every one */
            st_persist_state = (rc == 0) ? ST_P_REFUSED : ST_P_FACTORY;
        }
        st_persist_pack(&st_committed);               /* seed the settle baseline: no gratuitous first write */
        st_prev_live = st_committed;
    }
    st_anim_off_set(ui_vals[0] ? 0u : 1u);                   /* the recalled motion pref hooks every animation */
    st_pal_set(ui_vals[2]);                                  /* the house palette at boot (recalled or default) */
    palette_set(PAL_AMBER_BASE);                             /* the base's crash-screen guard only */
    fm1_led_key(BTN_PLAY, 0); fm1_led_key(BTN_HOME, 0); fm1_led_key(BTN_FX, 0); fm1_led_key(BTN_SEL, 0);

    splash();
    st_roll_init();
    st_update_readout();
    force_repaint = 1;

    for (;;) {
        uint32_t keys, down, b, rel, udown;
        static uint32_t prev_nstate = 0;          /* upper-register hold state (edge detect) */
        static uint32_t prev_km = 0;              /* B5/B6: full-matrix hold state (relayout edge detect) */
        uint32_t nt_all = fm1_in.notes;           /* bits 0..26 = F3..G5 (full panel truth) */
        platform_poll();

        { uint32_t j; keys = 0;                   /* the ratified 12 white keys: cumulative semitone trim */
          for (j = 0; j < NKEYS; j++) if (nt_all >> KB[j] & 1u) keys |= 1u << j; }
        down = keys & ~prev;
        prev = keys;
        if (st_keymap != 0u) {
            /* ---- B5/B6 RELAYOUT MODES (KEYMAP preference dimension, schema-2 seat) ----
             * ISO(1)/CHROMATIC(2) claim the FULL 27-key matrix as ABSOLUTE frequency
             * selectors: each rising edge snaps KN[0]/P[0] to the committed detent table
             * through the SAME glide-mediated channel the upper-register anchors use
             * (C5: nothing is ever stepped into the audio path), posts EV_CLRF (the
             * ladder wins on touch, anchor precedent) and yields any walker (hand beats
             * machine, encoder-drain law). Redundant neighbouring keys (shared ISO
             * centres, disclosed) repeat their landing -- deterministic, idempotent per
             * edge. The shipped ANCHORS grammar runs byte-identical whenever the
             * preference is 0: the frozen hello.wav contract lives entirely inside the
             * else branch below (drift-guarded in tests/test_bwave_features.py::KeymapPref).
             * Out-of-band landings clamp to the band edge and the note strip SPEAKS IT
             * (dynamic-note precedent, TONE advice line). */
            uint32_t rise27 = nt_all & ~prev_km;
            prev_km = nt_all;
            for (k = 0; k < 27u; k++)
                if (rise27 >> k & 1u) {
                    uint8_t det = (uint8_t)(st_keymap == 1u ? KM_ISO_DET[k] : KM_CHR_DET[k]);
                    KN[0] = det;
                    P[0] = (uint32_t)det;
                    ev_post(EV_CLRF);
                    force_repaint = 1;
                }
            if (rise27 && wk_mode) wk_disarm();
            if (rise27) soak_yield_if_armed();   /* B2: full-matrix hand yield via the
                                                 * guarded helper (channel discipline) */
        } else {
            /* the shipped ANCHORS grammar, VERBATIM below (frozen WAV-sha contract) */
        for (k = 0; k < NKEYS; k++)
            if (down >> k & 1u) ev_post(k);       /* the nudge goes to the ISR, which owns trim (UNCHANGED) */

        /* ---- KEYS MATRIX (scope A' 2026-12-23): the upper register C#5..G5 (bits 20..26) are
         * instrument shortcuts. Main-loop P[]/KN[] writes ONLY -> glide-mediated exactly like a
         * knob turn (C5 contract); NEVER posted to ev_q (no ISR-audio-event codes invented).
         * The 12-white nudge grammar above is byte-identical (frozen WAV-sha contract).
         * The 8 lower blacks are documented intentionally-unused (TECHNICAL.md §keys): chromatic
         * neighbours between the mapped whites; a separate trim quantum would fork the ratified
         * +/-12-semitone KDELTA grammar without sub-semitone engine support inside this footprint,
         * and an anchor cluster there would duplicate the upper-register shortcuts. Their LEDs
         * stay dark: no phantom affordance. No silent omission -- 27/27 keys accounted. */
        { uint32_t UP = 0x07F00000u;              /* bits 20..26 = C#5 D5 D#5 E5 F5 F#5 G5 */
          uint32_t held_up = nt_all & UP, rise = held_up & ~prev_nstate;
          prev_nstate = held_up;
          udown = rise >> 20;                     /* bit0=C#5 ... bit6=G5 */
          if (udown & 1u) { KN[0] = 0;   P[0] = 0;   ev_post(EV_CLRF); force_repaint = 1; } /* 20 Hz anchor  */
          if (udown & 2u) { KN[0] = 38;  P[0] = 38;  ev_post(EV_CLRF); force_repaint = 1; } /* 40 Hz anchor  */
          if (udown & 4u) { KN[0] = 76;  P[0] = 76;  ev_post(EV_CLRF); force_repaint = 1; } /* 80 Hz anchor  */
          if (udown & 8u) { KN[0] = 99;  P[0] = 99;  ev_post(EV_CLRF); force_repaint = 1; } /* 120 Hz anchor */
          if (udown & 16u){ KN[0] = 127; P[0] = 127; ev_post(EV_CLRF); force_repaint = 1; } /* 200 Hz anchor */
          if (udown & 32u){ int32_t x = (int32_t)KN[3] - 1; KN[3] = (uint8_t)(x < 0 ? 0 : x); P[3] = KN[3]; force_repaint = 1; } /* context step down  */
          if (udown & 64u){ int32_t x = (int32_t)KN[3] + 1; KN[3] = (uint8_t)(x > 127 ? 127 : x); P[3] = KN[3]; force_repaint = 1; } /* context step up */
        }
        }   /* end ANCHORS-mode frozen grammar (B5/B6 relayout branches take precedence above) */

        b = fm1_input_edges(&rel);
        if (b & (1u << BTN_PLAY)) { ev_post(EV_PLAY);
            /* B2 ARBITRATION: an explicit PLAY press is owner transport intent -- it
             * disarms the soak machine too (stop-during-run yields via the engine-stop
             * grace path as well; this edge also covers stop-during-COOL, where the
             * engine is silent BY DESIGN and the grace path cannot see it). Hand beats
             * machine, deterministically, at the earliest possible pass. */
            if (flg_soak_arm & 1u) soak_disarm(); }    /* trigger / stop — everywhere, menu or not */
        if (b & (1u << BTN_HOME)) { ev_post(EV_HOME); wk_disarm(); soak_disarm(); rew_release(); } /* silence-with-fade — global;
                                            the walk AND the soak machine AND the REW stimulus die with it
                                            (global law, no exceptions -- an unattended automation or a
                                            measurement burst must never outlive an explicit owner stop) */
        if (b & (1u << BTN_SEL)) {                     /* the ONE menu key: sound keeps running */
            menu_on = (uint8_t)(menu_on ? 0u : 1u);
            st_roll_snap();                            /* page change snaps the readout (c.3 rule) */
            force_repaint = 1;
        }
        /* Scope addition A' 2026-12-23: context-aware jobs for remaining buttons.
         * Each gets real job OR documented intentionally-unused row (TECHNICAL.md).
         * Parked list respected: no polarity/spectrum/bassdrop/calibration/state-recording-UX.
         * NOTE: these are main-loop/UI actions, NOT ISR-audio events -> handled directly,
         *       not posted to ev_q (which is ISR-consumed for audio-state changes only). */
        if (b & (1u << BTN_OCT_DOWN)) {               /* freq -> low-band anchor (~20 Hz = KN0=0) */
            KN[0] = 0; P[0] = 0; ev_post(EV_CLRF);   /* panel wins on touch; glide carries transition */
            force_repaint = 1;
        }
        if (b & (1u << BTN_OCT_UP)) {                 /* freq -> high-band anchor (~200 Hz = KN0=127) */
            KN[0] = 127; P[0] = 127; ev_post(EV_CLRF);
            force_repaint = 1;
        }
        if (b & (1u << BTN_EDIT)) {                   /* deep-link: jump to the voice you're hearing */
            /* Zone -> editor page is 1:1 in order (Z_SINE..Z_IMD -> PG_TONE..PG_IMD), so the
             * editor page = pub_zone + 1. Opens the menu if closed (sound keeps running -- house
             * law) and lands the cursor on that voice's first row. Distinct from SEL (toggle):
             * EDIT always targets the CURRENT voice. R2: real job, not a stub. */
            menu_on = 1;
            ui_page = (uint8_t)(pub_zone + 1u);
            ui_cur = 0;
            st_roll_snap();
            force_repaint = 1;
        }
        if (b & (1u << BTN_GLO)) {                    /* panel backlight toggle (R2: real job) */
            /* fm1_led_bg[] selects positions; fm1_led_bg_ns the pulse width (0 = off). Uniform
             * key-bed wash keeps the printed labels readable in the dark -- exactly this HAL
             * layer's stated purpose (hal/fm1_input.h "the backlight (menu LIGHTS)"). Device-real:
             * the FM-1 has this layer; the host renderer has no physical panel, so the toggle is
             * device-functional / host-inert BY NATURE OF THE RIG (host.c cannot stub fm1_led_bg
             * without editing the submodule -- out of footprint). State + code path are
             * drift-guarded in tests via source-text assertion. fm1_led_bg_ns is a volatile u16
             * the TIMER4 ISR reads; a single aligned main-loop store is atomic against it. */
            static uint8_t glo_on = 0;
            glo_on = (uint8_t)(glo_on ? 0u : 1u);
#ifndef DINGHY_HOST
            { uint32_t p; for (p = 0; p < FM1_NCOL; p++) fm1_led_bg[p] = 0xFFu; }
            fm1_led_bg_ns = glo_on ? 1500u : 0u;
#endif
            force_repaint = 1;
        }
        if (b & (1u << BTN_SAVE)) {                   /* manual flush: request a persist write now (R2: real job) */
            /* Sets the forced-save request; the settle-gated writer (main loop, below) honours
             * it at the next engine-silent moment. Even a manual save waits for quiet: the ~50 ms
             * flash erase runs with interrupts off and must never overlap audio rendering (never
             * click). Honest limitation, documented in TECHNICAL.md §persistence: a setup changed
             * continuously WHILE playing is not written until the instrument goes silent. */
            st_persist_force = 1;
        }
        if ((b & (1u << BTN_ARP)) && !(b & (1u << BTN_HOME))) {
            if (flg_soak_arm & 1u) soak_disarm();   /* ARBITRATION: hand beats machine -- arming a
                                                       walker while the soak is armed yields the
                                                       soak FIRST (last hand action wins, symmetric
                                                       with the soak arm edge yielding walkers) */
            wk_arm(2); }                            /* P1b LIVE: arpeggiated
                                            figure over the rungs (HOME in the same pass wins --
                                            global law, no resurrection via a queued EV_PLAY) */
        if ((b & (1u << BTN_SEQ)) && !(b & (1u << BTN_HOME))) {
            if (flg_soak_arm & 1u) soak_disarm();   /* same arbitration, verbatim */
            wk_arm(1); }                            /* P1b LIVE: the drop
                                            ladder 120 -> 20 Hz, dwell per rung, chase-marked */
        /* Intentionally-unused buttons (documented rationale in TECHNICAL.md §buttons):
         * BTN_ENV(4):   envelope editing parked per owner masterplan ratification pending
         * BTN_LFO(5):   modulation source research-driven; not in measurement-instrument scope
         * BTN_REC(13):  USB audio class is output-only; no capture path exists on FM-1
         * BTN_FX(2):    effects processing contaminates calibrated stimulus; reserved for future wave
         * P1b update: ARP(10)/SEQ(11) LEFT the parked list -- owner-approved joy-features now
         * carry real walking jobs above (matrix rows rewritten; doctrine in §walkers).
         * No silent omission: every physical control accounted for above or here. */

        /* ---- FIELD-BUG FIX 2026-12-23: defensive all-seven encoder drain ----
         * Root cause: v0.3 drained only ENC_KNOB1..4 (ids 2..5). Owner field report
         * confirmed "Only Master volume works" because FM-1 panel wires SELECT/ALGORITHM/
         * PRESETS to ids 0/1/6, whose detents accumulated unread in fm1_in.enc_steps[].
         * Fix: drain ALL SEVEN ids every pass, route via static alias matrix below.
         * Works whether panel populates KNOB slots, SELECT/ALG/PRESET slots, or any mix.
         * Routing preserves v0.3 UX intent (freq/level/pattern/context) under unknown
         * wiring; additive redundancy safe when multiple ids map to same logical knob.
         * Device-probe script shipped separately for owner verification on real hardware. */
        {
            int32_t deltas[NP] = {0};
            uint32_t eid;
            /* Drain all seven encoders (FM1_NENC=7 per hal/fm1_input.h). Literal used
             * because host-test builds include tests/host.c (HOST_NENC) not the HAL header. */
            for (eid = 0; eid < 7u; eid++) {
                int32_t s = fm1_enc_take(eid);
                uint32_t logical;
                if (s == 0) continue;
                /* Explicit routing matrix: physical encoder id -> logical knob index.
                 * LEGACY PRESERVED EXACTLY: id2->freq(KN0), id3->level(KN1), id4->pattern(KN2),
                 * id5->context(KN3) — host scripts (hello/menu_tour/reactivity) and the frozen
                 * WAV-sha contract depend on this; aliases ADD coverage for panels that wire
                 * SELECT/ALGORITHM/PRESETS instead (owner field-report hypothesis). Additive
                 * accumulation makes redundant mappings safe. Each entry documented. */
                switch (eid) {
                    case ENC_SELECT:    logical = 0; break;  /* freq     (alias for alt-wired panels) */
                    case ENC_ALGORITHM: logical = 1; break;  /* level    (alias)                       */
                    case ENC_KNOB1:     logical = 0; break;  /* freq     (LEGACY v0.3 semantics)       */
                    case ENC_KNOB2:     logical = 1; break;  /* level    (LEGACY)                      */
                    case ENC_KNOB3:     logical = 2; break;  /* pattern  (LEGACY)                      */
                    case ENC_KNOB4:     logical = 3; break;  /* context  (LEGACY)                      */
                    case ENC_PRESETS:   logical = 2; break;  /* pattern  (alias)                       */
                    default:            logical = NP; break; /* out-of-range guard: skip safely        */
                }
                if (logical < NP) deltas[logical] += s;
            }
            for (k = 0; k < NP; k++) {
                if ((e_ = deltas[k]) == 0) continue;
                if (!menu_on) {
                    if (k == 0 && wk_mode) wk_disarm();   /* hand beats machine: a freq-knob turn
                                                             cancels the walk (the owner's own edit
                                                             then applies on top, glide-mediated) */
                    if (k == 0 && (flg_soak_arm & 1u)) soak_disarm();  /* B2: same law, verbatim --
                                                     a freq-knob turn during a soak session is owner
                                                     intent to take over; the machine yields at once */
                    if (k == 2 && (flg_soak_arm & 1u)) soak_disarm();  /* B2: KNOB3 is the ZONE seat --
                                                     both machine families command it (SINE or NOISE),
                                                     so a zone-knob turn is likewise a hand on a
                                                     machine channel. The walk's zone-drift disarm is
                                                     the precedent extended to the soak. */
                    int32_t x = (int32_t)KN[k] + e_;   /* fixed 1-detent = 1 unit: deterministic
                                                           for measurement (README deviation note);
                                                           TWOOP's velocity scaling deliberately absent */
                    KN[k] = (uint8_t)(x < 0 ? 0 : x > 127 ? 127 : x);
                    P[k] = KN[k];
                    if (k == 0) ev_post(EV_CLRF);      /* the panel wins on touch: MIDI pitch off */
                    if (k == 1) ev_post(EV_CLRL);     /* MIDI level off */
                } else {
                    ui_nav(k, e_);
                }
            }
        }

        /* ---- P1b walker step machine (doctrine at wk_arm above) ----
         * Wall-clock gated; every takeover condition disarms BEFORE the next write can happen
         * (deterministic priority: keys held > engine/zone state > dwell expiry). The grace
         * window covers zone-dip + trigger latency (< 200 ms measured budget: dip 16 ms +
         * attack ramp + block-rate publishes), so arming from another zone never self-cancels
         * before the swap completes. Hand beats machine, always. */
        if (wk_mode) {
            if (keys || (fm1_ms - wk_arm_ms > 200u &&
                         (!(pub_state & 1u) || pub_zone != Z_SINE))) {
                wk_disarm();
            } else if (fm1_ms >= wk_t_next) {
                const uint8_t *pat = wk_mode == 1 ? LAD_RUNG : ARP_PAT;
                uint32_t n = wk_mode == 1 ? 6u : 14u;
                if (wk_mode == 1 && wk_step + 1u >= n) {
                    /* one-shot descent complete: the tone HOLDS at the bottom rung until the
                     * owner acts -- nothing is ever cut (P4 taste), the chase lane releases */
                    wk_disarm();
                } else {
                    wk_step = (uint8_t)((wk_step + 1u) % n);
                    KN[0] = pat[wk_step]; P[0] = pat[wk_step];
                    ev_post(EV_CLRF);                  /* panel wins on touch (anchor precedent) */
                    pub_wk = ((uint32_t)wk_mode << 8) | pat[wk_step];
                    wk_t_next = fm1_ms + (wk_mode == 1 ? WK_SEQ_MS : WK_ARP_MS);
                }
            }
        }

        /* ---- B2 SOAK machine step (doctrine at soak_tick above). ONE call site, main-loop
         * only, AFTER the walker block so an armed walk disarms cleanly on the same pass if
         * arbitration fired; wall-clock gated, zero blocking work -- platform_poll() has
         * already fed the watchdog this iteration, so the idle path can NEVER be starved
         * (mission law). `keys` is the held-key bitmap: takeover source #1, verbatim. */
        soak_tick(keys);

#ifndef SUBTEST_NO_MIDI
        /* ---- B1 MIDI REMOTE CONTROL (owner-unparked candidate; the documented CC map).
         * CONSUMPTION LAW: midi_get is called HERE, in the main loop, and NOWHERE else --
         * never in ISR context (the platform polls the TRS jack at 2 kHz into a queue;
         * the app drains it at its own pace). Both REAL transports feed this ONE
         * dispatcher: USB-MIDI (class-compliant) and the TRS MIDI IN jack. There is NO
         * BLE MIDI on this platform and none is attempted anywhere (masterplan F3 law).
         * OMNI-CHANNEL by design: a single-purpose instrument answers whatever the
         * listening position sends (documented deviation from multi-client practice;
         * rationale in TECHNICAL.md §B1).
         *
         * CC MAP (ratified set; append-only discipline -- unknown CCs are IGNORED,
         * never guessed at, so a stranger's controller cannot mutate state by accident):
         *   CC 7  LEVEL     0..127 -> master-gain override that RIDES THE GLIDE (C5:
         *                   midi_lvl_ovr -> g_lvl_tgt slew; any panel touch cancels it
         *                   via EV_CLRL). Pre-existing v0.1 path, PROMOTED to documented.
         *   CC 20 FREQ DN   one detent down per message (fold law: magnitude never
         *                   stacks; a held key delivering repeats = repeated steps).
         *   CC 21 FREQ UP   one detent up per message. Both walk the canonical KN[0]/P[0]
         *                   seat the encoder walks -> the engine's increment glide carries
         *                   every transition (C5), the walker yields (hand beats machine,
         *                   encoder-drain precedent), and the ladder wins over any stale
         *                   note override (EV_CLRF, panel-touch semantics verbatim).
         *   CC 22 INVERT    TOGGLE polarity/invert -- never absolute, so one momentary
         *                   switch from the couch flips A/B. Writes the ONE canonical
         *                   mailbox flg_pol that the POLARITY and PHASE pages share (no
         *                   divergence possible); the engine crossfades pol_g through
         *                   zero at block rate (C5) and the persist writer settles it
         *                   like any other setup change.
         *   CC 23 MUTE      d2 >= 64 -> mute request; d2 < 64 -> resume. "Instant" in
         *                   the MUSICAL sense only: the ISR answer is a bounded release
         *                   ramp to EXACT zero (P4 law -- a zero-delay cut would be a
         *                   click source and this instrument has none), resume is the
         *                   attack-ramp re-entry from silence. The walker keeps its
         *                   schedule through a mute (transport state is independent of
         *                   automation state; documented, not coupled).
         *   CC 24 PAGE      d2 % NPAGES -> jump the menu to that page and OPEN it (a
         *                   remote jump that is invisible is useless; sound keeps
         *                   running -- house law). Cursor resets and the readout snaps
         *                   exactly like the SEL page-change rule. Modulo the LIVE
         *                   enum: this job can never strand on a stale page count.
         *   note-on (vel>0) the pre-existing experimental trigger, UNCHANGED: folds the
         *                   note into the band by octave shifts and re-triggers.
         * Concurrency: every job writes MAIN-LOOP-owned state only (canonical KN/P
         * seats, setup mailboxes, UI vars) or posts event-ring codes -- byte-identical
         * discipline to the panel handlers above. Zero ISR-path pixel/LED writes;
         * audio precedence untouched (the ISR knows nothing this block exists). */
        {
            uint8_t st_, d1, d2;
            while (midi_get(&st_, &d1, &d2)) {
                uint8_t type = (uint8_t)(st_ & 0xF0u);
                if (type == 0x90u && d2 != 0) {
                    uint32_t inc_ = NOTE_INC[d1 & 127u];
                    while (inc_ > INC_MAX) inc_ >>= 1;
                    while (inc_ < INC_MIN) inc_ <<= 1;
                    midi_inc_ovr = inc_;
                    ev_post(EV_MNOTE);
                } else if (type == 0xB0u) {
                    if (d1 == 7u) {                            /* LEVEL: rides the glide */
                        midi_lvl_ovr = d2 & 127u;
                        ev_post(EV_MCC);
                    } else if (d1 == 20u || d1 == 21u) {       /* FREQ STEP ±1 detent   */
                        int32_t x = (int32_t)KN[0] + (d1 == 21u ? 1 : -1);
                        if (x < 0) x = 0;
                        if (x > 127) x = 127;
                        if ((uint32_t)x != KN[0]) {
                            if (wk_mode) wk_disarm();          /* hand beats machine    */
                            if (flg_soak_arm & 1u) soak_disarm();  /* B2: a remote freq step
                                                                      is owner intent too -- the
                                                                      soak machine yields (the
                                                                      panel-knob precedent above,
                                                                      extended to the wire) */
                            KN[0] = (uint8_t)x;
                            P[0] = (uint32_t)x;                /* glide-mediated (C5)   */
                            ev_post(EV_CLRF);                  /* the ladder wins on touch */
                            force_repaint = 1;
                        }
                    } else if (d1 == 22u) {                    /* INVERT: toggle, never absolute */
                        flg_pol = flg_pol ? 0u : 1u;
                        force_repaint = 1;
                    } else if (d1 == 23u) {                    /* MUTE / RESUME         */
                        ev_post((d2 >= 64u) ? EV_MMUTE : EV_MRESUME);
                    } else if (d1 == 24u) {                    /* PAGE: modulo the LIVE enum */
                        ui_page = (uint8_t)(d2 % NPAGES);
                        ui_cur = 0;
                        menu_on = 1;                           /* the jump SHOWS       */
                        st_roll_snap();                        /* c.3 rule, SEL parity */
                        force_repaint = 1;
                    }
                    /* unknown CC: ignored -- no silent state changes (above) */
                }
            }
        }
#endif

        /* ---- PANEL LED CHOREOGRAPHY (Workstream B', scope addition 2026-12-23) ----
         * NON-RGB doctrine is owner law: the FM-1 has mono matrix LEDs in three intensity layers
         * (bright fm1_led, glow fm1_led_dim ~1/24, backlight fm1_led_bg); no colour, no per-pixel
         * fade. Every effect below rides those layers ONLY. Every write is a main-loop array bit-op
         * (the HAL scanner consumes them at the column rate -- no SPI bus cost, unlike the screen),
         * and ZERO writes touch the ISR or audio path: audio precedence stays intact. Per-effect
         * budget (array writes per pass) is reported in TECHNICAL.md §led-budget. */
        {
            uint32_t i;
            uint8_t chasing;
            /* RUN pulse: the PLAY lamp breathes on an integer duty while the engine runs -- louder
             * signal => denser duty => brighter PERCEIVED level (a mono LED cannot fade, so duty IS
             * the brightness cue). Stopped => dark. Phase derives from fm1_ms so host and device
             * agree frame-for-frame (house law). This also carries the LEVEL readout: the raw-column
             * level strip was reclassified into this duty because the 27-key matrix is committed to
             * the sweep chase / held-key display below -- one resource, one master (rationale logged). */
            if (pub_state & 1u) {
                uint32_t phase = (fm1_ms / 25u) & 7u;          /* 8-step cycle, 25 ms granularity */
                uint32_t duty  = 1u + (st_env * 6u / 1000u);   /* 1..7 of 8 steps lit, level-scaled */
                fm1_led_key(BTN_PLAY, (int)(phase < duty));
            } else {
                fm1_led_key(BTN_PLAY, 0);
            }
            /* Sweep chase: while a SWEEP sounds, one lit key walks the 27-note matrix in step with
             * the published sweep progress -- the panel mirrors what the ear hears. It claims the key
             * LEDs for its duration; the held-key display yields (arbitration: chase is time-critical
             * motion, held-keys are static affordance -- documented in TECHNICAL.md §led-effects).
             * P1b: the walkers ride THIS lane verbatim while they sound (one resource, one master --
             * same arbitration). Walker detent -> key span uses the instrument's own mapping grammar
             * (keys mirror knob detents, upper-register precedent): idx = detent*27/127, clamped.
             * Budget unchanged: 27 array writes per frame either way; zero ISR-path writes. */
            chasing = (uint8_t)(((pub_zone == Z_SWEEP) || wk_mode) && (pub_state & 1u));
            if (chasing) {
                uint32_t idx = wk_mode ? (pub_wk & 0xFFu) * 27u / 127u
                                       : pub_sw * 27u / 1000u;
                if (idx > 26u) idx = 26u;
                for (i = 0; i < 27u; i++) fm1_led_key(KEY_LED(14u + i), (int)(i == idx));
            } else if (st_keymap == 0u) {
                for (i = 0; i < NKEYS; i++)                    /* the held white keys light under the fingers */
                    fm1_led_key(KEY_LED(KB[i]), (int)(keys >> i & 1u));
            } else {
                /* B5/B6 relayout modes claim the FULL 27-key matrix (full-surface rule):
                 * bright lane = pressed keys (<=27 writes, chase arbitration UNTOUCHED --
                 * this branch only runs when NOT chasing). Glow lane (separate mono layer,
                 * NON-RGB owner law): the ACTIVE-BAND indicator dims every key sharing the
                 * sounding frequency's neighbourhood -- nearest ISO centre (mode 1, bounded
                 * scan of KM_ISO_CENT) or octave group (mode 2, KM_GRP_LO thresholds).
                 * Budget: <=27 bright + <=27 glow per pass ONLY while a relayout mode is
                 * active; ANCHORS mode writes zero key-glows (SEL landmark only -- shipped
                 * behaviour byte-identical). Held keys suppress their own glow (bright wins
                 * the cell; the glow means 'band-mate at rest'). */
                uint32_t fx = st_fx_now(), grp = 0u, bnd = 0u, best = 0x7FFFFFFFu, j;
                if (st_keymap == 1u) {
                    for (j = 0; j < 13u; j++) {
                        uint32_t d = fx > KM_ISO_CENT[j] ? fx - KM_ISO_CENT[j]
                                                         : KM_ISO_CENT[j] - fx;
                        if (d < best) { best = d; bnd = j; }
                    }
                } else {
                    grp = fx >= KM_GRP_LO[2] ? 2u : fx >= KM_GRP_LO[1] ? 1u : 0u;
                }
                for (i = 0; i < 27u; i++) {
                    int held = (int)(nt_all >> i & 1u);
                    fm1_led_key(KEY_LED(14u + i), held);
                    int mate = st_keymap == 1u ? (KM_ISO_BAND[i] == bnd)
                                               : ((i / 12u) == grp);
                    fm1_led_key_glow(KEY_LED(14u + i), (int)(mate && !held));
                }
            }
            /* Menu landmark: SEL glows on the dim layer while the menu is open -- a capability-honest
             * "you are in the menu" beacon. FM-1 rows render on-screen and the matrix carries no
             * per-row LED, so the landmark signals menu ENGAGEMENT, not a specific row (recorded in
             * TECHNICAL.md §led-effects). The glow layer coexists with the bright RUN pulse. */
            fm1_led_key_glow(BTN_SEL, (int)menu_on);
        }

        /* ---- STATE RECORDING writer (Workstream C): debounce-settle + engine-silence gated.
         * Once the live setup has been QUIET for SETTLE_MS and the engine is idle (run/fade/dip
         * clear -- pub_state bits 0..2), write it once. The ~50 ms erase (interrupts off) therefore
         * never overlaps audio rendering: never click, never brick. Change detection compares against
         * the PREVIOUS poll, so a continuously-moving knob keeps resetting the settle window (that
         * coalescing bounds flash wear to <= one write per settling action; math in TECHNICAL.md).
         * SAVE sets st_persist_force to skip the settle wait -- still silence-gated. A failed write
         * simply retries at the next settle; it never blocks the instrument. */
        if (fm1_ms - st_t_persist >= 200u) {
            st_t_persist = fm1_ms;
            st_persist_t live;
            uint8_t quiet = (uint8_t)((pub_state & 0x7u) == 0u);
            st_persist_pack(&live);
            if (!st_persist_same(&live, &st_prev_live)) {
                st_prev_live = live;
                st_last_change = fm1_ms;                 /* real movement resets the settle window */
            }
            if (!st_persist_same(&live, &st_committed) && quiet &&
                (st_persist_force || fm1_ms - st_last_change >= ST_PERSIST_SETTLE_MS)) {
                if (settings_save(&live, sizeof live) == 0) {
                    st_committed = live;
                }
                st_persist_force = 0;                    /* honoured or declined: drop the request either way */
            }
        }

        /* ---- the screen: wall-clock gates, redraw-on-change, SPI-bounded (RULES.md: a full
           screen is ~77 ms over SPI at 12 MHz — draw only what moved) ---- */
        if (force_repaint) {
            force_repaint = 0;
            ui_dirty = 0;
            drawn_zone = ~0u; drawn_state = ~0u; drawn_fx = ~0u; drawn_lvl = ~0u; drawn_ctx = ~0u;
            drawn_page = ~0u;
            drawn_stq = ~0u;
            drawn_run = ~0u;
            spk_sig = ~0u;
            st_force_paint();
        }
        if (fm1_ms - t_spk >= SPK_TICK_MS) {           /* the duo: <= 25 fps, change-gated */
            t_spk = fm1_ms;
            st_speaker_tick();
            if (!menu_on || ui_page == PG_MAIN) {
                uint32_t sig = (st_env >> 3) | (st_breath_px() << 12) | (st_pulse_sig() << 16);
                if (sig != spk_sig) {
                    spk_sig = sig;
                    st_draw_speakers();
                }
            }
        }
        if (fm1_ms - t_roll >= 16u) {                  /* the roll: ~16 ms frames (c.3 timing) */
            t_roll = fm1_ms;
            st_roll_tick();
            if ((!menu_on || ui_page == PG_MAIN) && (st_roll_active() || readout_dirty)) {
                readout_dirty = 0;
                st_draw_readout();
            }
        }
        /* head: every page carries it (mode-aware inside); the state word follows the engine */
        /* A1: mask widened 15 -> 31 so the HOLD bit (16) repaints the head on
         * freeze/resume edges (bits 1,2,4,8,16 are all live state words). */
        if (pub_zone != drawn_zone || (pub_state & 31u) != (drawn_state & 31u)) {
            drawn_zone = pub_zone; drawn_state = pub_state;
            st_draw_head(pub_zone, pub_state);
        }
        /* the MAIN-body components (readout / level / context / status rail) exist ONLY on the
         * play layer and menu page 1. Gating them here is what keeps an editor page clean —
         * caught in vision-check round 1: un-gated, these gates re-fired their strips onto the
         * TONE and INFO pages right after a forced repaint reset the drawn-caches (stale
         * components bled through the new page). Pixels follow the page, always. */
        if (!menu_on || ui_page == PG_MAIN) {
            uint32_t fx = st_fx_now();
            if (fx != drawn_fx && fm1_ms - t_freq >= 50u) {   /* >= 50 ms: readable, SPI-bounded */
                drawn_fx = fx; t_freq = fm1_ms;
                st_update_readout();
            }
            if ((KN[1] != drawn_lvl || ((pub_state & 1u) ? 1u : 0u) != drawn_run) &&
                fm1_ms - t_lvl >= 80u) {           /* knob OR run-state: the silent HOLD dim
                                                      must flip with the engine, not lag it */
                drawn_lvl = KN[1]; drawn_run = (pub_state & 1u) ? 1u : 0u; t_lvl = fm1_ms;
                st_draw_level(KN[1], drawn_run);
            }
            {
                /* ITEM-0: walker-arm term (pub_wk>>8) joins the ctx gate so the
                 * "SEQ DESCENDING" / "ARP FIGURE" caption repaints on arm AND disarm
                 * edges -- the zone/k4/semi/midi terms alone would miss a walk arming
                 * without any of those changing. */
                /* A1: the hold bit joins the ctx tuple so the "SWEEP HELD" caption
                 * repaints on BOTH freeze and resume edges. */
                uint32_t ctx = (pub_zone << 24) | ((pub_wk >> 8) << 21) | (KN[3] << 8)
                             | (pub_semi & 0xFFu) | ((pub_state & 8u) ? 1u : 0u)
                             | ((pub_state & 16u) ? 2u : 0u);
                if (ctx != drawn_ctx) { drawn_ctx = ctx; st_draw_context(pub_zone, KN[3], pub_semi, pub_state); }
            }
            {   /* the status rail follows EVERY live source it can show: zone, k4, frequency
                   (quantised 0.8 Hz — marker granularity exceeds any perceptible move), sweep
                   progress and burst cycles (quantised; both change at event rate anyway).
                   One tuple, one throttle: no strip ever redraws for nothing. */
                uint32_t stq = (pub_zone << 28) | ((uint32_t)KN[3] << 20) | ((fx >> 3) << 8)
                             | ((pub_sw >> 6) & 0xFu) | ((pub_bu & 0xFu) << 4)
                             | ((st_env >> 7) << 16)   /* P1/F1: level quantum rides the tuple so
                                                         spectrum-bar height changes reach the
                                                         rail even when fx stands still. Bits:
                                                         0-3 sweep progress, 4-7 burst cycles,
                                                         8-15 freq, 16-18 env (19 walker-state --
                                                         ITEM-0: arm/disarm edges of the drop
                                                         ladder must redraw the rung ticks even
                                                         when no other field moved; 20-27 knob,
                                                         28-31 zone) */
                             | ((pub_wk != 0u) ? (1u << 19) : 0u);
                if (stq != drawn_stq && fm1_ms - t_status >= 50u) {
                    drawn_stq = stq; t_status = fm1_ms;
                    st_draw_status(pub_zone, KN[3]);
                }
            }
        }
        /* slow live poll for the SWEEP/BURST menu glyphs (their counters ride pub_sw/pub_bu;
         * a 100 ms cadence keeps the picture alive without SPI chatter — deterministic on the
         * host because every gate derives from fm1_ms). P1: the TONE page joins the cadence
         * WHILE A TONE RUNS — its R6 advice line keys to the sounding frequency, and trim /
         * MIDI / anchor changes do not dirty the UI themselves, so the poll keeps the guidance
         * honest against what the owner actually hears. B4: the VOLTS page joins the SAME
         * cadence while running -- its estimate keys to pub_inc (frequency -> shelf bucket)
         * and to the CC7 level latch, neither of which dirties the UI by itself. */
        if (menu_on && (ui_page == PG_SWEEP || ui_page == PG_BURST || wk_mode ||
                        (ui_page == PG_TONE && (pub_state & 1u)) ||
                        (ui_page == PG_ALIGN && (flg_ph_arm & 1u)) ||
                        (ui_page == PG_VOLTS && (pub_state & 1u)) ||
                        /* B2: the SOAK page's countdown row keys to the machine's phase
                         * deadlines, which do not dirty the UI by themselves -- same 100 ms
                         * cadence while ARMED (IDLE shows the static "IDLE" readout). */
                        (ui_page == PG_SOAK && (flg_soak_arm & 1u)) ||
                        /* B3: the REW page's STATE/PROG rows key to engine publishes that do
                         * not dirty the UI themselves -- same 100 ms cadence while RUNNING or
                         * DONE (OFF shows the static readouts). */
                        (ui_page == PG_REW && pub_rew_st != 0u)) &&
            fm1_ms - t_menu_poll >= 100u) {
            t_menu_poll = fm1_ms;
            ui_dirty = 1;
        }
        if (menu_on && (ui_dirty || ui_page != drawn_page) && fm1_ms - t_menu >= 40u) {
            t_menu = fm1_ms;
            ui_dirty = 0;
            drawn_page = ui_page;
            st_draw_menu_page();
        } else if (!menu_on) {
            drawn_page = 0;
        }
    }
}
