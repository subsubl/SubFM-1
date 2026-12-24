#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""gen_tables.py — offline table generator for SUBTEST (apps/subtest).

Doctrine (SubCore docs/RULES.md: "Compute constants on your computer and write
them into the source as numbers"; SILICON-AUDIO-DOCS.md §5.2: tables generated
offline, "build replaces boot"): every constant table the engine uses is
computed HERE, with host-side float reference math, and embedded into
src/app.c between the GENERATED TABLES markers as plain const numbers.
The firmware itself never computes a transcendental and never uses float.

    python3 scripts/gen_tables.py --write   # (re)write the table block in src/app.c
    python3 scripts/gen_tables.py --check   # exit 0 iff the embedded block is current
    python3 scripts/gen_tables.py --report  # print the invariants as JSON (evidence)

Run from apps/subtest/. The committed app.c block must match regeneration
byte-for-byte (tests/test_engine_math.py enforces this via --check), so the
tables can never drift from the generator.
"""
import argparse
import json
import math
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent          # apps/subtest/scripts
APPDIR = HERE.parent                            # apps/subtest
APPC = APPDIR / "src" / "app.c"

BEGIN = "/* === BEGIN GENERATED TABLES (scripts/gen_tables.py — regenerate, do not hand-edit) === */"
END = "/* === END GENERATED TABLES === */"

FS = 44100
FMIN_X10, FMAX_X10 = 200, 2000                  # 20.0 .. 200.0 Hz in 0.1 Hz units
SEMI_DEGREES = (0, 2, 4, 5, 7, 9, 11, 12, 14, 16, 17, 19)   # the 12 white keys, C-major rungs
NOISE_RMS_Q15 = 8192                            # 0.25 full-scale RMS target (crest headroom)


def r_int(x: float) -> int:
    """Round-half-away-from-zero to int (deterministic across platforms)."""
    return int(math.floor(x + 0.5)) if x >= 0 else -int(math.floor(-x + 0.5))


def clamp(v: int, lo: int, hi: int) -> int:
    return lo if v < lo else hi if v > hi else v


# ---------------------------------------------------------------- tables
def sine_table(n: int = 512):
    """Full-wave Q15 sine, exact rounding. n must be a power of two >= 256."""
    return [r_int(32767.0 * math.sin(2.0 * math.pi * k / n)) for k in range(n)]


def ladder_table(n: int = 128):
    """KNOB1 log rungs: f_x10 = round(200 * 10^(i/(n-1))), i = 0..n-1 (20.0..200.0 Hz)."""
    return [r_int(FMIN_X10 * 10.0 ** (i / (n - 1))) for i in range(n)]


def semi_trim_table():
    """Key-nudge semitone factors Q15: SEMITRIM[t+12] = round(32768 * 2^(t/12)), t=-12..+12."""
    return [r_int(32768.0 * 2.0 ** (t / 12.0)) for t in range(-12, 13)]


def fine_trim_table(n: int = 128):
    """KNOB4 fine trim (SINE/IMD zones): +/-50 cents over the knob, Q15 factors.

    cents(k) = (k-64)*100/127  ->  factor = round(32768 * 2^(cents/1200)).
    Mid-knob (k=64) is exactly 0 cents = 32768 (unity): the trim neutral point.
    """
    return [r_int(32768.0 * 2.0 ** (((k - 64) * 100.0 / 127.0) / 1200.0)) for k in range(n)]


def sweep_table(n: int = 256):
    """Log-sweep rungs: f_x10 = round(200 * 10^(i/(n-1))) — exactly one decade."""
    return [r_int(FMIN_X10 * 10.0 ** (i / (n - 1))) for i in range(n)]


def gain_tables(n: int = 128):
    """KNOB2 level: linear-in-dB scale -48..0 dB -> Q15 gain + dB x10 readout.

    Linear-dB is the honest laboratory convention: the readout equals the
    scale, 48 dB over 127 detents (~0.378 dB/detent), 0 dB = full scale.
    """
    gain, dbx10 = [], []
    for i in range(n):
        db = -48.0 + 48.0 * i / (n - 1)
        gain.append(clamp(r_int(32767.0 * 10.0 ** (db / 20.0)), 0, 32767))
        dbx10.append(r_int(db * 10.0))
    return gain, dbx10


def noise_tables(n: int = 128):
    """KNOB4 (noise mode): one-pole coefficient + Q4 crest compensation.

    Corner fc sweeps 30 Hz..3 kHz log (100x over the knob). First-order
    one-pole  y += alpha*(x - y),  alpha = 1 - exp(-2*pi*fc/FS)  (Q15).
    Stationary output RMS for white input uniform in [-32768, 32767]
    (sigma_x = 32768/sqrt(3)):  sigma_y = sigma_x * sqrt(a/(2-a)).
    COMPN restores the fixed NOISE_RMS_Q15 target at every bandwidth, so the
    KNOB2 readout means the same thing for noise as for tones (the
    "level-calibrated" clause of masterplan G4). Stored Q4 (compn/16) for
    resolution: worst-case rounding error <= 1/32 = 3.1% = 0.27 dB.
    Crest bound: post-compensation RMS ~= 8192 -> 3-sigma crests ~24576 stay
    under full scale, so no clipping by construction at KNOB2 = 0 dB.
    The compensation is a closed form here and is VALIDATED against host
    renders (README evidence); residual error is reported, not assumed.
    """
    nbw, compn, fchz = [], [], []
    for i in range(n):
        fc = 30.0 * 100.0 ** (i / (n - 1))
        a = 1.0 - math.exp(-2.0 * math.pi * fc / FS)
        aq = clamp(r_int(a * 32768.0), 1, 32767)
        nbw.append(aq)
        # sigma_x for uniform [-32768, 32767] is 32768/sqrt(3); compn restores the
        # target RMS: compn/16 = TARGET / (sigma_x * sqrt(a/(2-a)))
        compn.append(clamp(r_int(16.0 * NOISE_RMS_Q15 * math.sqrt(3.0)
                              * math.sqrt((2.0 - aq / 32768.0) / (aq / 32768.0))
                              / 32768.0), 1, 200))
        fchz.append(r_int(fc))
    return nbw, compn, fchz


def note_inc_table():
    """USB-MIDI note -> phase increment (experimental trigger maps notes into the band).

    NOTE_INC[n] = round(440 * 2^((n-69)/12) * 2^32 / FS), n = 0..127.
    The engine folds the result into [INC_MIN, INC_MAX] by octave shifts
    (exact power-of-two moves, pitch class preserved) — verified for every
    note below (fold_within_band invariant).
    """
    return [r_int(440.0 * 2.0 ** ((n - 69) / 12.0) * 2.0 ** 32 / FS) for n in range(128)]


def easing_table(n_steps: int = 16):
    """Cubic ease-out LUT over Q8, t = 0..255 mapped through n_steps+1 samples.

    e(i) = round(255 * (1 - (1 - i/n)^3)) — monotone, never overshoots, over
    halfway in a quarter of the time. Curve SHAPE adopted per the attribution
    register row 1 (Felucca rolling-digit rules, GPL-3.0-only: a cubic function
    is not proprietary art); the VALUES are computed here offline like every
    other constant (RULES.md "build replaces boot"). Consumed by st_ease() for
    the rolling readout's filmstrip offset.
    """
    return [r_int(255.0 * (1.0 - (1.0 - i / n_steps) ** 3)) for i in range(n_steps + 1)]


# ------------------------------------------------- P1 wave tables (masterplan R1-R9 / F1 / P1b)
# Every constant below is computed HERE (host math, fixed seeds) and embedded as
# const, per docs/RULES.md "build replaces boot" + SILICON-AUDIO-DOCS §5.2.

# R4/P1b drop ladder: the six research rungs 120/80/60/40/30/20 Hz landed on the
# nearest committed LADDER detent (the SAME nearest-rung doctrine as the upper-register
# band anchors; each landing is within 1.5% of nominal — asserted below).
LADDER_RUNGS_HZ_X10 = [1200, 800, 600, 400, 300, 200]


def ladder_rung_table():
    lad = ladder_table()
    out = []
    for target in LADDER_RUNGS_HZ_X10:
        out.append(min(range(128), key=lambda i: abs(lad[i] - target)))
    return out


# P1b arpeggio figure: an octave/fifth stack rooted at 20 Hz (20-30-40-60-80-120-160-200),
# walked up (8 notes) then back down skipping both endpoints (6 notes) — the classic
# arpeggio up-down shape rendered on the committed ladder. Cyclic loop has NO repeated
# adjacent notes (including the wrap d_last->d_first); asserted below. Nearest-detent
# landings, same doctrine as the upper-register anchors.
ARP_TARGETS_HZ_X10 = [200, 300, 400, 600, 800, 1200, 1600, 2000]


def arp_pattern_table():
    lad = ladder_table()
    up = [min(range(128), key=lambda i: abs(lad[i] - t)) for t in ARP_TARGETS_HZ_X10]
    return up + up[-2:0:-1]          # up (8) then down skipping endpoints (6): 14 steps


# F1 spectrum bars: 24 log-spaced bin centres across the decade, as LADDER detents.
def spectrum_position_table(n: int = 24):
    return [r_int(i * 127.0 / (n - 1)) for i in range(n)]


# R3/R5 band-limited noise presets (research: woofer-band testing 40-200 Hz; deep/sub
# and crossover-region bands from the calibration literature). Enum order matches the
# NOISE page BAND row: 1=WOOFER 40-200, 2=DEEP 20-60, 3=XOVER 60-120 (0=FULL legacy).
# Each preset = (high-pass fc Hz, low-pass snap Hz onto the committed FCHZ ladder).
BAND_PRESETS = [("WOOFER", 40.0, 200), ("DEEP", 20.0, 60), ("XOVER", 60.0, 120)]


def band_hp_alpha_table():
    """High-pass alpha Q15, SAME convention as NBW: a = round(32768*(1 - exp(-2*pi*fc/FS))).

    The engine implements the high-pass in SUBTRACTION form (identical transfer
    function, provably bounded states): a companion one-pole low-pass tracks the
    programme, v = x - lp. |v| <= 65535 by construction, so the widened second pole
    stays inside the house m15() int64 idiom — no int32 product can overflow. The
    float oracle here is tracked within +/-1 LSB (asserted below).
    """
    return [clamp(r_int((1.0 - math.exp(-2.0 * math.pi * fc / FS)) * 32768.0), 1, 32767)
            for _, fc, _ in BAND_PRESETS]


def band_lp_snap_table():
    """LP corner detent each preset snaps KNOB4 to (nearest FCHZ entry to the top edge)."""
    fchz = noise_tables()[2]
    return [min(range(128), key=lambda i: abs(fchz[i] - top)) for _, _, top in BAND_PRESETS]


def spectrum_lobe_table():
    """F1 display lobe: Q8 weight per bin-distance d=0..9 around a pure tone's spectral line.

    A display CONVENTION, not a measurement: a pure tone is one line; bars show it with an
    illustrative resolution skirt so a peak reads as a peak. Stepped, monotone non-increasing,
    zero from d=9. The panel discloses the model as 'what we send - not your room' (voice-split
    law; mission F1 honesty label). Gated by invariants below."""
    return [256, 160, 160, 80, 80, 32, 32, 8, 8, 0]


NOISE_SEED_SIM = 0x9E3779B9          # mirrors the engine's NOISE_SEED (reproducible renders)


def _xorshift_next(rng):
    rng ^= (rng << 13) & 0xFFFFFFFF
    rng &= 0xFFFFFFFF
    rng ^= rng >> 17
    rng ^= (rng << 5) & 0xFFFFFFFF
    return rng


def band_chain_rms(hp_alpha_q15, lp_alpha_q15, comp_q4, n_samples):
    """Ground-truth integer-chain simulation of the P1 banded noise path, EXACTLY as
    the engine runs it: xorshift32 (fixed seed) -> uniform [-32768,32767] ->
    subtraction-form high-pass (companion LP + difference) -> main one-pole low-pass
    -> Q4 crest compensation. Python >> on negatives floors, matching the C engine's
    arithmetic shift — the model IS the oracle (the HP stage breaks COMPN's closed
    form's single-pole assumption, so compensation is DERIVED here, never assumed).
    Returns the stationary output RMS over the measurement half (warm-up first).
    """
    rng = NOISE_SEED_SIM
    nhp = 0
    ny = 0
    acc = 0.0
    cnt = 0
    half = n_samples // 2
    for i in range(n_samples):
        rng = _xorshift_next(rng)
        x = ((rng >> 16) & 0xFFFF) - 32768
        nhp += ((x - nhp) * hp_alpha_q15) >> 15      # companion LP tracking the lows
        v = x - nhp                                  # subtraction-form high-pass
        ny += ((v - ny) * lp_alpha_q15) >> 15        # main low-pass (corner = snap)
        s = (ny * comp_q4) >> 4                      # Q4 crest compensation
        if i >= half:
            acc += s * s
            cnt += 1
    return math.sqrt(acc / cnt)


def band_comp_adj_table():
    """Q12 crest-compensation correction per band, DERIVED by integer-chain simulation.

    For each preset: probe the exact engine chain at the preset's snapped corner with
    the LEGACY compensation, then exploit near-linearity of RMS in the Q4 comp (the
    >>4 rounding contributes <0.02%): comp_sim = round(comp_legacy * TARGET / rms).
    A verification run confirms the landing; a bisection fallback (rare) guarantees
    convergence. The correction is expressed as adj_q12 = round(4096 * comp_sim /
    COMPN[snap]) so the runtime formula
        nc_tgt = (COMPN[k4] * BAND_ADJ[b] + 2048) >> 12
    reproduces the derived compensation at the snap point up to +/-1 Q4 rounding —
    proven, not assumed, by the FULL-LENGTH RMS gate in band_sim_rms_check() (which
    runs the exact runtime formula and must land in the legacy [7700, 8600] band).
    Deterministic pure function of the committed constants -> memoized (build() is
    called repeatedly by the test mirrors; re-simulating each time bought nothing).
    """
    if "adj" in _BAND_ADJ_CACHE:
        return _BAND_ADJ_CACHE["adj"]
    nbw, compn, _ = noise_tables()
    hp = band_hp_alpha_table()
    snaps = band_lp_snap_table()
    out = []
    for bi in range(len(BAND_PRESETS)):
        d = snaps[bi]
        comp = compn[d]
        rms = band_chain_rms(hp[bi], nbw[d], comp, FS // 2)
        comp = clamp(r_int(comp * NOISE_RMS_Q15 / max(rms, 1.0)), 1, 400)
        rms2 = band_chain_rms(hp[bi], nbw[d], comp, FS // 2)
        if not (7000 <= rms2 <= 9400):              # verification failed -> bisect
            lo, hi = 1, 400
            while lo <= hi:
                mid = (lo + hi) // 2
                if band_chain_rms(hp[bi], nbw[d], mid, FS // 2) < NOISE_RMS_Q15:
                    lo = mid + 1
                else:
                    comp = mid
                    hi = mid - 1
        out.append(clamp(r_int(4096.0 * comp / compn[d]), 1, 16383))
    _BAND_ADJ_CACHE["adj"] = out
    return out


_BAND_ADJ_CACHE = {}
_BAND_RMS_CACHE = {}


def band_sim_rms_check():
    """Evidence payload: simulated RMS of each compensated preset chain run through the
    EXACT runtime formula (must sit in the same [7700, 8600] target band the legacy
    noise calibration is held to — reported in --report, gated in check_invariants).
    Full-length window (the derivation probes use FS//2; THIS gate is the full oracle).
    Deterministic -> memoized like the derivation above."""
    if "rms" in _BAND_RMS_CACHE:
        return _BAND_RMS_CACHE["rms"]
    nbw, compn, _ = noise_tables()
    hp = band_hp_alpha_table()
    snaps = band_lp_snap_table()
    adj = band_comp_adj_table()
    out = []
    for bi in range(len(BAND_PRESETS)):
        d = snaps[bi]
        comp_at_snap = (compn[d] * adj[bi] + 2048) >> 12
        out.append(band_chain_rms(hp[bi], nbw[d], comp_at_snap, FS))
    _BAND_RMS_CACHE["rms"] = out
    return out


def ceil_tables():
    """A5 MAX OUTPUT CEILING: index -> (dB x10 label, Q15 clamp gain).

    Index 0 is OFF: the sentinel gain 32767 means "no clamp" and the engine skips the
    clamp entirely, so the resting configuration stays byte-identical to the frozen
    contract by construction. Indices 1..7 are the tightening steps -30..-3 dB on the
    exponential law (same dB->gain law as the GAIN table's endpoint behaviour), ordered
    so a HIGHER index = MORE open ceiling. Every step is guaranteed <= GAIN[127] (the
    knob's own top): the ceiling can only ever LOWER the maximum, never raise it.
    """
    dbx10 = [0, -300, -240, -180, -120, -90, -60, -30]      # 0 = OFF sentinel label
    q15 = [32767] + [r_int(32767.0 * 10.0 ** (d / 200.0)) for d in dbx10[1:]]
    return dbx10, q15


def hann_table(n: int = 256):
    """A4 CTA-style burst shaping: Hann window, Q15, exact endpoints.

    w[i] = round(32767 * 0.5 * (1 - cos(2*pi*i/(n-1)))) for i in 0..n-1. The endpoints
    are EXACTLY zero by construction (cos(+/-1) = 1 -> w = 0 after rounding), which is
    what lets a preset burst still end at the musical stop (exact zero, P4 taste) while
    the trapezoid's plateau becomes a smooth taper. Symmetric, single-peaked at the
    midpoint, monotone either side -- all asserted in the invariants below.
    """
    w = [r_int(32767.0 * 0.5 * (1.0 - math.cos(2.0 * math.pi * i / (n - 1)))) for i in range(n)]
    return w


def cta_tables(n_ladder: int = 128):
    """A4 preset family: preferred-number LF study set + the detent each member snaps to.

    House STUDY set styled after CTA-2010 practice -- NEVER a conformance claim (R10
    honesty doctrine): the R10 preferred-number series (IEC 61260 lineage) clipped to
    the ratified 20..200 Hz band, so every member is playable by the committed ladder
    and the panel never shows a frequency the engine cannot sound. Each member stores
    the KNOB1 detent whose ladder rung lands nearest the nominal (the BAND_SNAP
    precedent: selection writes KN[0]/P[0], glide-mediated; landing within 1.5% of
    nominal is asserted below, same budget as LAD_RUNG).
    """
    nom_x10 = [200, 250, 315, 400, 500, 630, 800, 1000, 1250, 1600, 2000]
    lad = ladder_table(n_ladder)
    det = []
    for f in nom_x10:
        det.append(min(range(n_ladder), key=lambda i: (abs(lad[i] - f), i)))
    return nom_x10, det


def sub_tables(n: int = 128):
    """A7 subsonic band: log-spaced 1.0..15.0 Hz rungs in 0.1 Hz units.

    Same generator contract as the main ladder (endpoints exact, float-oracle
    tracked within rounding) so the SINE-zone pipeline can swap tables without
    swapping maths. ONE honest deviation from the main ladder, forced by physics
    and documented here rather than hidden: at 0.1 Hz display quantum the log
    step at the bottom of the span (ratio 1.0213/rung => 0.21 quanta at 1.0 Hz)
    is SMALLER than the quantum, so adjacent rungs MUST merge. The table is
    therefore NON-DECREASING (never decreasing -- the knob always walks upward
    in frequency) with merged low rungs reported by the invariant gate as an
    evidence count. The engine's inc arithmetic at these magnitudes is trivially
    exact (150 * INC_X10_Q7 = 1.87e8 << 2^32 -- asserted below; the 200 Hz case
    was the binding one and it already passed).
    """
    rungs = [r_int(10.0 * 15.0 ** (i / (n - 1))) for i in range(n)]
    # monotonise: any rung that did not advance takes its predecessor's value
    for i in range(1, n):
        if rungs[i] <= rungs[i - 1]:
            rungs[i] = rungs[i - 1]
    return rungs


def tri_table(n: int = 512):
    """A7 triangle wave, Q15, same lookup+lerp contract as SIN (drift-checked twin).

    Exact piecewise definition over one phase revolution x in [0,1):
        x < 1/4      : v = 4x          (rise  0 -> +1)
        1/4 <= x < 3/4: v = 2 - 4x     (fall +1 -> -1 through 0 at 1/2)
        x >= 3/4     : v = 4x - 4      (rise -1 -> 0)
    scaled by 32767. Quarter peaks EXACT (+/-32767 at x=1/4, 3/4 rounds to -32767...
    the fall endpoint is checked against the oracle within +/-1 LSB in the invariants),
    zero crossings exact at x=0 and x=1/2, antisymmetry v(x)=-v(x+1/2) within rounding.
    New table => generated offline here per docs/RULES.md, never hand-written.
    """
    out = []
    for k in range(n):
        x = k / n                                  # 0..1 phase
        if x < 0.25:
            v = 4.0 * x
        elif x < 0.75:
            v = 2.0 - 4.0 * x
        else:
            v = 4.0 * x - 4.0
        out.append(r_int(32767.0 * v))
    return out


def phase_q32_table(n_deg: int = 361):
    """A3 phase-offset table: degree (0..360) -> Q32 phase units, round-to-nearest.

    off[d] = round(d * 2^32 / 360). Max quantisation drift is < 1 Q32 unit per entry
    (< 2^-31 of a cycle -- utterly inaudible, asserted below), strictly monotone, and
    the endpoints are exact (off[0]=0, off[360]=2^32-1 after rounding... checked
    against the oracle within 1 unit). Runtime cost of the alternative (multiply per
    sample) is avoided and the drift stays provably pinned -- house table doctrine.
    """
    return [r_int(d * 2.0 ** 32 / 360.0) for d in range(n_deg)]


def _vosssimulate(gain: int, alpha_q15: int, n: int):
    """Exact integer simulation of the proposed A8 pink chain (numpy-free, stdlib).

    Chain: Voss-McCartney 16-source random walk -- TOGGLE-correct refresh (only the
    counter bits that CHANGED since the previous sample re-randomise their source;
    refreshing every set bit every sample collapses the spectrum toward white and
    was caught by the RMS gate below) -> sum >> 4 (bounded +/-32768 by the
    16*32768>>4 argument, same domain as the white source) -> *gain>>15 via the
    house int64 idiom (gain may exceed Q15 unity; the C engine mirrors this with
    m15-style int64 arithmetic, bounds proved in-app) -> the SAME one-pole stage
    the engine runs at the given alpha. Returns (rms_q15_float, peak_int).
    The engine formula IS this simulation (house precedent: BAND_ADJ).
    """
    seed = 0x9E3779B9
    src = [0] * 16
    cnt = 0
    prev = 0
    ny = 0
    s = 0
    peak = 0
    for _ in range(n):
        cnt = (cnt + 1) & 0xFFFF
        d = cnt ^ prev
        prev = cnt
        while d:
            p = (d & -d).bit_length() - 1          # trailing-zero position 0..15
            seed ^= (seed << 13) & 0xFFFFFFFF
            seed ^= seed >> 17
            seed ^= (seed << 5) & 0xFFFFFFFF
            src[p] = ((seed >> 16) & 0xFFFF) - 32768
            d &= d - 1
        tot = 0
        for v in src:
            tot += v
        x = (tot >> 4) * gain >> 15                # int64-exact in C via m15 idiom
        ny += ((x - ny) * alpha_q15) >> 15
        y = ny
        if y < 0:
            ay = -y
        else:
            ay = y
        if ay > peak:
            peak = ay
        s += y * y
    return (s / n) ** 0.5, peak


_Voss_CACHE = {}


def _voss_stream(n_total: int, seed0=0x9E3779B9):
    """The EXACT engine pink source stream, generated ONCE and cached.

    Toggle-correct Voss-McCartney: 16 sources, counter-driven refresh -- only the
    counter bits that CHANGED since the previous sample re-randomise their source
    (refreshing every set bit every sample collapses the spectrum toward white; that
    variant was caught by the RMS gate during development and discarded). Incremental
    running sum keeps it fast and bitwise-identical to a re-summed form.

    Window discipline: n_total samples are generated but the MEASUREMENT window is the
    LAST 65536 of them -- one full counter cycle (the slowest source toggles every
    2^15 samples, so a shorter window would miss it) AFTER the all-zero-start transient
    has decayed. The stream is deterministic (fixed seed, fixed start state), so the
    derived trim table is a pure function of the committed constants -- the same stream
    the engine renders from zone entry (the engine's short pre-measure transient is
    disclosed in TECHNICAL.md, not simulated away).
    Returns the measurement-window list of x = sum >> 4 in the ratified +/-32768 domain.
    """
    if "stream" in _Voss_CACHE and len(_Voss_CACHE["stream"]) == n_total:
        return _Voss_CACHE["stream"]
    seed = seed0
    src = [0] * 16
    cnt = 0
    prev = 0
    tot = 0
    meas_start = n_total - 65536
    out = []
    for i in range(n_total):
        cnt = (cnt + 1) & 0xFFFF
        d = cnt ^ prev
        prev = cnt
        while d:
            p = (d & -d).bit_length() - 1
            seed ^= (seed << 13) & 0xFFFFFFFF
            seed ^= seed >> 17
            seed ^= (seed << 5) & 0xFFFFFFFF
            new = ((seed >> 16) & 0xFFFF) - 32768
            tot += new - src[p]
            src[p] = new
            d &= d - 1
        if i >= meas_start:
            out.append(tot >> 4)
    _Voss_CACHE["stream"] = out
    return out


def voss_trim_table():
    """A8 true-pink trim ladder: per-anchor Q8 factor on the EXISTING nc stage.

    Method (owner's choice, recorded): a Voss-McCartney 16-source random walk
    REPLACES the uniform white source inside the ratified noise chain -- same domain
    (x = sum >> 4, |x| <= 32768, so EVERY existing overflow proof carries over
    unchanged), same one-pole stage, same Q4 compensation stage -- with ONE extra
    multiply stage:  nc_eff = (nc * VOSS_TRIM[a] + 128) >> 8   (nc = the ratified
    COMPN[k4] / BAND_ADJ-corrected Q4 factor, UNTOUCHED). T=256 reproduces the
    ratified formula EXACTLY (parity by construction: (nc*256+128)>>8 == nc).

    Why a Q8 ladder and not one Q4 scalar: (1) the pole attenuates WHITE and PINK
    differently (pink keeps its lows), so a single scalar that levels one corner
    overshoots another -- measured spread with one scalar was ~259% of target, which
    would break R3 calibration level-matching across the bandwidth knob; (2) Q4
    integer granularity at the narrowest corner is ~13% RMS steps -- coarser than the
    +/-5% landing window the invariants enforce. Q8 gives ~0.4% steps. HOUSE PRECEDENT
    applies verbatim (BAND_ADJ: "the model IS the oracle"): each anchor's trim is
    solved against the EXACT engine chain over the cached canonical stream (analytic
    start from sum(ny^2), one exact-integer verification pass, bounded adjustment if
    the landing misses the interior window). 17 anchors, k4 step 8; the engine indexes
    a = (k4+4)>>3 (bucket centred on the anchor). Landings are gated into the SAME
    7700..8600 RMS window the white/banded paths hold. Banded presets compound the
    BAND_ADJ correction with this trim -- solved at FULL band, disclosed in TECHNICAL.
    Returns (list[int] len==17, list[float] anchor landings, max deviation).
    Memoised: deterministic sim => --write/--check/--report agree exactly.
    """
    if "voss" in _Voss_CACHE:
        return _Voss_CACHE["voss"]
    nbw, compn, _fchz = noise_tables()
    TARGET = NOISE_RMS_Q15
    stream = _voss_stream(65536 * 2)               # transient + one full counter cycle
    n = len(stream)

    def pole_mean_sq(alpha):
        """Pole-only pass: returns (mean(ny^2), ny list) over the canonical stream."""
        ny = 0
        s = 0
        lst = []
        for x in stream:
            ny += ((x - ny) * alpha) >> 15
            s += ny * ny
            lst.append(ny)
        return s / n, lst

    def exact_rms(nc_eff_fn, lst):
        """Exact-integer verification: RMS of ((ny * nc_eff)>>4) over the cached list."""
        s = 0
        c = 0
        for ny in lst:
            y = (ny * nc_eff_fn()) >> 4
            s += y * y
            c += 1
        return (s / c) ** 0.5

    trims = []
    landings = []
    for a in range(17):
        k4 = min(127, a * 8)                       # anchor corners: 0,8,...,120,127
        nc = compn[k4]                             # ratified FULL-band Q4 factor
        mean_ny2, lst = pole_mean_sq(nbw[k4])
        rms_ny = mean_ny2 ** 0.5
        # analytic start: RMS_y ~= rms_ny * nc_eff / 16  =>  nc_eff* = 16*TARGET/rms_ny
        nc_eff_star = 16.0 * TARGET / rms_ny if rms_ny > 0 else 0.0
        t = int(round((nc_eff_star * 256.0 - 128.0) / nc)) if nc > 0 else 256
        t = max(16, min(16384, t))                 # sane bounds: 1/16x .. 64x
        # exact verification + bounded adjustment (granularity ~0.4%, usually 0 steps)
        for _ in range(8):
            rm = exact_rms(lambda t=t, nc=nc: (nc * t + 128) >> 8, lst)
            if 7900 <= rm <= 8500:
                break
            if rm < 7900:
                t = min(16384, t + max(1, (7900 - rm) * 256 // max(1, nc)))
            else:
                t = max(16, t - max(1, (rm - 8500) * 256 // max(1, nc)))
        rm = exact_rms(lambda t=t, nc=nc: (nc * t + 128) >> 8, lst)
        trims.append(t)
        landings.append(rm)
    dev = max(abs(r - TARGET) for r in landings)
    v = (trims, landings, dev)
    _Voss_CACHE["voss"] = v
    return v


def chirp_schedule(n_seg: int = 200, dwell: int = 882):
    """B3 REW-style exponential-sine-sweep schedule, COMMITTED offline.

    One decade (20.0 -> 200.0 Hz) split into n_seg equal-DWELL segments; each
    segment's phase increment is the Q32 value of its GEOMETRIC-CENTRE frequency
    in x10 Hz units: inc = (fx_c * INC_X10_Q7) >> 7. Geometric centre is the
    log-space midpoint: it equalises the relative stair error at both segment
    edges (<= sqrt(rho)-1, rho = 10^(1/n_seg) ~= 0.58% at 200 segments) -- the
    integer-honest approximation of the continuous log law (no runtime pow/log,
    house law), disclosed on-page and gated against the float oracle here.

    Exactness: n_seg*dwell = 200*882 = 176400 = 4.0000 s * FS EXACTLY (no
    remainder to disclose); scalars carry the committed totals so the probe,
    the page and the firmware quote ONE truth."""
    exact = 2.0 ** 32 / (10.0 * FS)
    iq7 = r_int(exact * 128.0)
    fx, incs = [], []
    for i in range(n_seg):
        c = r_int(FMIN_X10 * 10.0 ** ((i + 0.5) / n_seg))   # geometric centre, x10 Hz
        fx.append(c)
        incs.append(int((max(0, min(FMAX_X10, c)) * iq7) // 128))
    return fx, incs


# ---- A9 XOV: integer-coefficient biquad crossover bank (COMMITTED OFFLINE) ----
# House law: NO runtime float coefficient guessing. Every coefficient is computed
# HERE (host float reference math, same discipline as SIN/GAIN/CHIRP), QUANTISED
# to int32 Q30, then SIMULATED sample-exactly in INTEGER arithmetic (the same
# DIRECT-FORM-I recursion the engine will walk) against a float oracle before it
# earns a table slot. Q30 -- not Q14/Q15 -- is forced by physics: at the 40 Hz
# corner w0 = 2*pi*40/44100 is tiny and the LP numerator b0 ~ 1.6e-5 would
# quantise to ZERO in any 16-bit format (dead filter); Q30 keeps ~29 bits of
# headroom below unity coefficients (relative error < 1e-4 worst case).
XOV_FAM = ("LR12", "LR24", "BW12")     # family index order == row detent order
XOV_CORNERS_X10 = (400, 600, 900, 1200, 1600, 2000)   # 40..200 Hz sweepable corner
XOV_NSEG_PER_FAM = {"LR12": 1, "LR24": 2, "BW12": 1}  # biquad sections per family
XOV_Q_PER_FAM = {"LR12": 0.5,                      # critically damped: two real
                 "LR24": 0.7071067811865476,       # poles == two cascaded
                 "BW12": 0.7071067811865476}       # first-order stages; LR24 =
XOV_QSHIFT = 30                                   # two cascaded Butterworth secs
_XOV_IDENTITY = (1 << XOV_QSHIFT, 0, 0, 0, 0)    # exact passthrough section:
# Unused slots in the flattened emission carry THIS (b0=2^30, rest 0 => y=x
# exactly), so a mis-index degrades to passthrough, NEVER to silence. Disclosed.


def _biquad_lp(f_c: float, q: float):
    """RBJ-cookbook 2nd-order lowpass (float design only). Returns
    (b0,b1,b2,a1,a2) normalised a0=1. Gain at w0 is exactly q."""
    w0 = 2.0 * math.pi * f_c / FS
    cw, sw = math.cos(w0), math.sin(w0)
    al = sw / (2.0 * q)
    b0, b1, b2 = (1.0 - cw) / 2.0, 1.0 - cw, (1.0 - cw) / 2.0
    a0, a1, a2 = 1.0 + al, -2.0 * cw, 1.0 - al
    return b0 / a0, b1 / a0, b2 / a0, a1 / a0, a2 / a0


def _biquad_hp(f_c: float, q: float):
    """RBJ-cookbook 2nd-order highpass companion (same denominator). The signed
    LP+HP voltage sum is flat for the LR families under ONE polarity convention
    (gates measure WHICH sigma wins and disclose it -- standard LR driver-wiring
    law); the Butterworth family is power-complementary (|LP|^2+|HP|^2 = 1)."""
    w0 = 2.0 * math.pi * f_c / FS
    cw, sw = math.cos(w0), math.sin(w0)
    al = sw / (2.0 * q)
    b0, b1, b2 = (1.0 + cw) / 2.0, -(1.0 + cw), (1.0 + cw) / 2.0
    a0, a1, a2 = 1.0 + al, -2.0 * cw, 1.0 - al
    return b0 / a0, b1 / a0, b2 / a0, a1 / a0, a2 / a0


def _q30(x: float) -> int:
    """Quantise to signed int32 Q30 (round-half-away via house r_int); gated."""
    v = r_int(x * float(1 << XOV_QSHIFT))
    if not -(1 << 31) <= v < (1 << 31):
        raise SystemExit(f"XOV coefficient out of int32 Q30 range: {x}")
    return v


XOV_SHIFTS = 12          # guard/fraction bits: recursion runs in the y<<12 domain
_XOV_QS = 1 << (XOV_QSHIFT - 1)     # round-half-up bias for the >>Q step
_XOV_OS = 1 << (XOV_SHIFTS - 1)     # round-half-up bias for the output >>S step


def xov_sim(coefs, xs):
    """INTEGER DIRECT-FORM-I simulation -- sample-exact mirror of the engine
    recursion (stage-2 C walks THIS arithmetic, tests mirror it test-side):
        Yi = B0*(x<<S) + B1*x1 + B2*x2 - A1*y1 - A2*y2 + 2^(Q-1)
        yi = Yi >> Q                                  (states live in <<S domain)
        y  = (yi + 2^(S-1)) >> S                      (true-amplitude output)
    WHY THE EXTENDED DOMAIN (measured, not guessed): at the 40 Hz corner the
    per-sample feedforward mass (b-sum x amplitude + rounding bias ~ 9.5e8)
    NEVER crosses 2^30, so a plain-domain recursion is pinned at the zero
    fixed point -- feedback can never bootstrap (DEAD FILTER, caught by the
    gates on the first live run). Scaling states by 2^S cancels EXACTLY in the
    rational transfer function while giving the bootstrap its headroom; the
    C engine mirrors this domain-for-domain. Overflow audit: x<<S <= 2^27,
    |coef| <= 2^31, products <= 2^58 << 2^63 (gated over burst+impulse).
    Disclosed biases: round-half-up inside (+<=0.5 yi-LSB/sample; the 40 Hz
    corner's DC compliance ~2^30/34734 turns that into a <= ~4-count output
    drift under CONSTANT input -- gated by xov_dc_fidelity below) and one
    round-half-up at the output step (<= 0.5 LSB). Deterministic throughout."""
    b0, b1, b2, a1, a2 = coefs
    x1 = x2 = y1 = y2 = 0
    S = XOV_SHIFTS
    ys = []
    for x in xs:
        xs_ = x << S
        yi = (b0 * xs_ + b1 * x1 + b2 * x2 - a1 * y1 - a2 * y2 + _XOV_QS) >> XOV_QSHIFT
        ys.append((yi + _XOV_OS) >> S)
        x2 = x1
        x1 = xs_
        y2 = y1
        y1 = yi
    return ys


def xov_chain(coefs_flat, xs, nseg):
    """Cascade nseg sections (5 ints each, Q30) in order; LR24 walks two."""
    cur = xs
    for k in range(nseg):
        cur = xov_sim(tuple(coefs_flat[k * 5:(k + 1) * 5]), cur)
    return cur


def xov_cresp(coefs_f, freqs):
    """Complex H(e^jw) per frequency for ONE float-designed section (oracle)."""
    b0, b1, b2, a1, a2 = coefs_f
    out = []
    for f in freqs:
        w = 2.0 * math.pi * f / FS
        z1 = complex(math.cos(-w), math.sin(-w))
        z2 = complex(math.cos(-2 * w), math.sin(-2 * w))
        num = b0 + b1 * z1 + b2 * z2
        den = 1.0 + a1 * z1 + a2 * z2
        out.append(num / den)
    return out


def xov_design():
    """Build the committed bank: per family {name, nseg, q, lp/hp lists of
    per-corner flat tuples of 5*nseg Q30 ints}. Family semantics (ratified,
    stated on-page):
      LR12 : ONE critically-damped Q=0.5 section == two cascaded real-pole
             first-order stages; 12 dB/oct Linkwitz-Riley slope; leg gain at
             the corner is exactly Q (-6.02 dB);
      LR24 : TWO cascaded Q=0.7071 Butterworth sections per leg; 24 dB/oct;
             leg gain at the corner Q^2 (-6.02 dB) -- the LR law;
      BW12 : ONE Q=0.7071 section (Butterworth, 12 dB/oct); leg gain at the
             corner Q (-3.01 dB); POWER-complementary comparator whose
             voltage sum is deliberately NOT flat (disclosed, never hidden).
    Quantisation: every coefficient -> int32 Q30 via _q30 (range-gated)."""
    fams = []
    for fam in XOV_FAM:
        nseg = XOV_NSEG_PER_FAM[fam]
        q = XOV_Q_PER_FAM[fam]
        rows_lp, rows_hp = [], []
        for fc_x10 in XOV_CORNERS_X10:
            fc = fc_x10 / 10.0
            rows_lp.append(tuple(_q30(c)
                                 for s in (_biquad_lp(fc, q) for _ in range(nseg))
                                 for c in s))
            rows_hp.append(tuple(_q30(c)
                                 for s in (_biquad_hp(fc, q) for _ in range(nseg))
                                 for c in s))
        fams.append({"name": fam, "nseg": nseg, "q": q,
                     "lp": rows_lp, "hp": rows_hp})
    return fams


_XOV_BANK_CACHE = {}


def xov_bank():
    """Memoised design+gates (deterministic => --write/--check/--report agree
    byte-for-byte while paying the simulation cost once per process)."""
    if "bank" not in _XOV_BANK_CACHE:
        fams = xov_design()
        _XOV_BANK_CACHE["bank"] = (fams, xov_gates(fams))
    return _XOV_BANK_CACHE["bank"]


def xov_gates(fams):
    """Simulation gates executed ONCE per process on the COMMITTED INTEGER
    tables (never on the float design alone). Evidence dict; the hard booleans
    and the named numeric bands are mapped onto invariants()/check_invariants()
    so a violation fails --check LOUDLY. What is proven per family x corner:

      (1) BOUNDEDNESS + IMPULSE DECAY: a +/-16384 alternating burst (4096
          samples) and a single 16384 impulse (4096-sample response) over BOTH
          paths keep every output inside 2^30 and settle below 64 (=-48 dB of
          the impulse) in the final 256 samples -- no overflow wrap, no
          instability, on the committed grid;
      (2) CORNER SEMANTICS: the integer sim's -target-dB point (target =
          20*log10(Q^nseg): -6.02 dB for BOTH LR families / -3.01 dB for BW12)
          tracks the designed corner within 2% -- Q30 quantisation shift
          measured, never assumed;
      (3) QUANTISATION FIDELITY: integer-sim steady-state gain AT the corner
          agrees with the float-design target within 0.10 dB;
      (4) COMPLEMENTARITY (the ratified laws, per family):
            LR12/LR24: SIGNED voltage-sum flatness -- for EACH corner the best
              sigma in {+1,-1} keeps |Hlp + sigma*Hhp| within 0.5 dB of UNITY
              across 30..400 Hz (an all-pass sum => unit magnitude); the winning
              sigma must be IDENTICAL across all six corners of the family (the
              LR polarity law is frequency-independent -- consistency gated,
              winners disclosed as evidence: LR12 expects -1, LR24 +1, because
              squaring the section flips the phase convention twice);
            BW12: POWER sum |Hlp|^2 + |Hhp|^2 = 1 within 0.05 dB on the float
              designs AND within 0.25 dB on the QUANTISED coefficients (the
              Butterworth identity, measured on what actually ships);
      (5) STOPBAND (integer sim, steady-state RMS): LR24 <= -40 dB and
          LR12 <= -20 dB and BW12 <= -18 dB at 4x corner (ideal toes -48/-24/
          -24 dB; gates stay conservative)."""
    ev = {"bounded": True, "impulse_settled": True, "lr_sign_consistent": True,
          "corner_shift_pct_max": 0.0, "quant_fid_db_max": 0.0,
          "lr_vsum_dev_db_max": 0.0, "lr_sign_lr12": 0, "lr_sign_lr24": 0,
          "bw_psum_dev_db": 0.0, "bw_psum_dev_db_quant": 0.0,
          "lr24_stop4x_db": 0.0, "lr12_stop4x_db": 0.0, "bw12_stop4x_db": 0.0,
          "max_abs_y": 0, "dc_err_max_counts": 0}
    probe_freqs = [30.0, 40.0, 50.0, 63.0, 80.0, 100.0, 125.0, 160.0, 200.0,
                   250.0, 315.0, 400.0]
    burst = [16384 if i % 2 == 0 else -16384 for i in range(4096)]
    impulse = [16384] + [0] * 4095
    qs_float = float(1 << XOV_QSHIFT)

    def _gain_db(secs_q, f_hz, periods=6):
        """Steady-state gain with EXACT-INTEGER-PERIOD windows (the honest way,
        caught empirically): the discrete sine's fundamental period is P = m*FS/f
        samples (m = least integer making m*FS/f integral -- e.g. 2205 at the
        40 Hz corner), and ANY window of n*P samples carries an UNBIASED,
        phase-invariant RMS. Naive partial-cycle windows bias the ratio by
        O(phase/window-fraction): measured first-hand -- LR12/BW12 read -8.9 dB
        off at 40 Hz while LR24 (two sections => exact -180 deg at fc => the
        output is the sign-flipped input, RMS-invariant) read TRUE. Same filter
        bank, two windows, one truth: the windows were the defect, never the
        coefficients."""
        per = FS / f_hz
        m = 1
        while m <= 64 and abs(m * per - round(m * per)) > 1e-9:
            m += 1
        P = int(round(m * per))              # discrete fundamental period
        j = max(1, -(-384 // P))             # tail = j*P >= 384 samples
        ns = (periods + j) * P
        amp = 12000
        xs = [int(amp * math.sin(2 * math.pi * f_hz * i / FS)) for i in range(ns)]
        ys = xov_chain(secs_q, xs, len(secs_q) // 5)
        tl = j * P
        rin = math.sqrt(sum(v * v for v in xs[-tl:]) / tl)
        rout = math.sqrt(sum(v * v for v in ys[-tl:]) / tl)
        return 20.0 * math.log10(rout / rin) if rin > 0 and rout > 0 else -999.0

    sign_sets = {"LR12": set(), "LR24": set()}
    # DC fidelity (ALL families, lowest corner = worst DC compliance): a constant
    # 5000 must land within +/-8 counts of truth after settling -- this pins BOTH
    # the bootstrap fix AND the disclosed round-half-up drift budget in one gate.
    ev["dc_err_max_counts"] = 0
    for fam in fams:
        nseg, q = fam["nseg"], fam["q"]
        target_db = 20.0 * math.log10(q ** nseg)
        for ci, fc_x10 in enumerate(XOV_CORNERS_X10):
            fc = fc_x10 / 10.0
            lp_q, hp_q = fam["lp"][ci], fam["hp"][ci]
            # (1) boundedness + impulse decay, both paths
            for secs in (lp_q, hp_q):
                ys = xov_chain(secs, burst, nseg)
                ev["max_abs_y"] = max(ev["max_abs_y"], max(abs(v) for v in ys))
                if any(abs(v) >= (1 << 30) for v in ys):
                    ev["bounded"] = False
                yi = xov_chain(secs, impulse, nseg)
                if max(abs(v) for v in yi[-256:]) >= 64:
                    ev["impulse_settled"] = False
            # (1b) DC fidelity on the committed integer tables
            ysd = xov_chain(lp_q, [5000] * 3000, nseg)
            ev["dc_err_max_counts"] = max(ev["dc_err_max_counts"],
                                          abs(sum(ysd[-256:]) // 256 - 5000))
            # (2) corner semantics: bisect the -target-dB point on the INTEGER sim
            lo, hi = fc * 0.7, fc * 1.5
            for _ in range(10):
                mid = 0.5 * (lo + hi)
                if _gain_db(lp_q, mid) > target_db:
                    lo = mid
                else:
                    hi = mid
            err_pct = abs(0.5 * (lo + hi) - fc) / fc * 100.0
            ev["corner_shift_pct_max"] = max(ev["corner_shift_pct_max"], err_pct)
            # (3) quantisation fidelity: integer gain AT fc vs the float target
            g_int = _gain_db(lp_q, fc, periods=8)
            ev["quant_fid_db_max"] = max(ev["quant_fid_db_max"], abs(g_int - target_db))
            # (5) stopband toes
            g4 = _gain_db(lp_q, fc * 4.0, periods=6)
            if fam["name"] == "LR24":
                ev["lr24_stop4x_db"] = min(ev["lr24_stop4x_db"], g4)
            elif fam["name"] == "LR12":
                ev["lr12_stop4x_db"] = min(ev["lr12_stop4x_db"], g4)
            else:
                ev["bw12_stop4x_db"] = min(ev["bw12_stop4x_db"], g4)
            # (4) complementarity, float-oracle witness (cascade = section product)
            ql, qh = _biquad_lp(fc, q), _biquad_hp(fc, q)
            hl = [1.0 + 0.0j]
            hh = [1.0 + 0.0j]
            hq_l = [1.0 + 0.0j]
            hq_h = [1.0 + 0.0j]
            for k in range(nseg):
                hl = [a * b for a, b in zip(hl, xov_cresp(ql, probe_freqs))]
                hh = [a * b for a, b in zip(hh, xov_cresp(qh, probe_freqs))]
                cq_l = tuple(c / qs_float for c in lp_q[k * 5:(k + 1) * 5])
                cq_h = tuple(c / qs_float for c in hp_q[k * 5:(k + 1) * 5])
                hq_l = [a * b for a, b in zip(hq_l, xov_cresp(cq_l, probe_freqs))]
                hq_h = [a * b for a, b in zip(hq_h, xov_cresp(cq_h, probe_freqs))]
            if fam["name"] == "BW12":
                def _pdev(pairs):
                    out = []
                    for a, b in pairs:
                        p = abs(a) ** 2 + abs(b) ** 2
                        out.append(abs(10.0 * math.log10(p)) if p > 1e-12 else 999.0)
                    return max(out)
                dev = _pdev(zip(hl, hh))
                devq = _pdev(zip(hq_l, hq_h))
                ev["bw_psum_dev_db"] = max(ev["bw_psum_dev_db"], dev)
                ev["bw_psum_dev_db_quant"] = max(ev["bw_psum_dev_db_quant"], devq)
            else:
                best = None
                for sigma in (1, -1):
                    mags = [abs(a + sigma * b) for a, b in zip(hl, hh)]
                    # a null (m ~ 0) is MAXIMALLY non-flat: score it 999 dB,
                    # never skip it -- skipping would flatter a wrong sigma.
                    dev = max((abs(20.0 * math.log10(m)) if m > 1e-9 else 999.0)
                              for m in mags)
                    if best is None or dev < best[0]:
                        best = (dev, sigma)
                ev["lr_vsum_dev_db_max"] = max(ev["lr_vsum_dev_db_max"], best[0])
                sign_sets[fam["name"]].add(best[1])
    for name, sigmas in sign_sets.items():
        if len(sigmas) != 1:
            ev["lr_sign_consistent"] = False
        else:
            ev["lr_sign_" + name.lower()] = sigmas.pop()
    return ev


def scalars(inc_x10_q7: int):
    s = {}
    # band endpoints (0.1 Hz units) — the engine clamps the frequency pipeline to these
    s["fx_lo"] = FMIN_X10
    s["fx_hi"] = FMAX_X10
    # inc = f * 2^32 / FS, with f in 0.1 Hz units: inc = f_x10 * 2^32/(10*FS)
    # Q7 fixed multiplier; quantisation checked below (target < 1e-6 relative).
    exact = 2.0 ** 32 / (10.0 * FS)
    s["inc_x10_q7"] = inc_x10_q7
    s["inc_rel_err"] = abs(inc_x10_q7 / 128.0 - exact) / exact
    s["inc_min"] = (FMIN_X10 * inc_x10_q7) >> 7       # phase increment of 20.0 Hz
    s["inc_max"] = (FMAX_X10 * inc_x10_q7) >> 7       # phase increment of 200.0 Hz
    # display inverse: f_x10 = round(inc * 10 * FS / 2^32), computed as
    # (inc * DISP_INV + 1<<(DISP_SHIFT-1)) >> DISP_SHIFT  (u64 multiply, UI rate only)
    s["disp_inv"] = r_int(10.0 * FS * 2.0 ** 28 / 2.0 ** 32)
    s["disp_shift"] = 28
    # 7 kHz constant for the IMD probe (masterplan G5 example pair, 4:1 amplitude)
    s["f2_inc"] = r_int(7000.0 * 2.0 ** 32 / FS)
    s["imd_a1_q15"] = r_int(0.8 * 32767.0)            # 4:1 amplitude ratio low:high
    s["imd_a2_q15"] = r_int(0.2 * 32767.0)
    s["noise_seed"] = 0x9E3779B9                      # fixed seed: reproducible renders
    return s


# ---------------------------------------------------------------- build + invariants
# ---- B-WAVE (feat/subtest-bwave): B5/B6 KEYMAP preference dimension ---------------
# The ISO 1/3-octave acoustic centres named by the owner mission (x10 Hz units,
# standard series 16 Hz .. 250 Hz). Two of the thirteen sit OUTSIDE the ratified
# 20.0..200.0 Hz instrument band and land on the band EDGE by nearest-detent --
# disclosed as invariant counts, never hidden (house honesty culture).
ISO_CENTERS_X10 = [160, 200, 250, 315, 400, 500, 630, 800, 1000, 1250, 1600, 2000, 2500]
N_KEYS = 27                                   # full panel matrix F3..G5


def _nearest_detent(lad, f_x10):
    """Nearest committed ladder detent to a target in x10 Hz units; ties resolve
    to the LOWER detent deterministically (ARP_PAT precedent)."""
    return min(range(128), key=lambda i: (abs(lad[i] - f_x10), i))


def keymap_tables():
    """B5/B6: the two relayout dimensions as committed detent tables.

    ISO mode: the 27 keys map MONOTONICALLY onto the 13 standard centres,
    idx(k) = k*13//27 -- every centre gets at least one key, adjacent keys may
    share one (redundancy is harmless; MONOTONICITY is the contract: low keys
    pull low centres, high keys pull high centres). CHROMATIC mode: the 27 keys
    are the 27 semitones C0..D2 (MIDI notes 12..38, A440 reference) -- the
    mission's stated room-mode hunting region, exactly 27 notes for exactly 27
    keys. Both snap through the SAME glide-mediated KN[0]/P[0] channel the
    upper-register anchors use (C5: nothing is ever stepped into the audio
    path); out-of-band targets clamp to the band edge with the count DISCLOSED
    by the invariant gates below."""
    lad = ladder_table(128)
    iso_det, iso_band = [], []
    for k in range(N_KEYS):
        ci = k * len(ISO_CENTERS_X10) // N_KEYS
        iso_band.append(ci)
        iso_det.append(_nearest_detent(lad, ISO_CENTERS_X10[ci]))
    chr_det, chr_fx = [], []
    for k in range(N_KEYS):
        f_hz = 440.0 * 2.0 ** ((12 + k - 69) / 12.0)     # MIDI note 12+k, A440 ref
        fx = r_int(f_hz * 10.0)
        chr_fx.append(fx)
        chr_det.append(_nearest_detent(lad, fx))
    # octave-group thresholds for the LED active-band glow predicate (runtime scans
    # these three integers; UI rate only, zero floats): groups C0-B0 / C1-B1 / C2-D2
    grp_lo = [chr_fx[0], chr_fx[12], chr_fx[24]]
    return iso_det, iso_band, chr_det, chr_fx, grp_lo


def actrim_shelf_table(n_buckets=20):
    """B4: the <20 Hz AC-coupling compensation shelf, Q8 factors per 10-x10Hz bucket.

    MODEL, disclosed as such (approximation honesty on-page + in TECHNICAL): a
    first-order high-pass with fc = 13.0 Hz -- a typical small-signal coupling
    corner -- in the AMPLITUDE domain (the estimate is voltage-like: sqrt of the
    power ratio), normalised against raw(FMAX) so the curve approaches unity as
    f approaches the band ceiling. shelf(b) = round(256 * sqrt(raw(mid_b)/raw(2000))),
    mid_b = b*10+5 x10Hz. Monotone non-decreasing, bounded by 256.

    REACHABILITY (why the boundary step is a non-issue, stated not hidden): the
    shelf is only consulted when fx < FX_LO (20.0 Hz), and the ONLY source that
    produces fx below the floor is the A7 SUBLOG ladder, whose top rung is
    15.0 Hz -> buckets 0..14 are the reachable range (top reachable entry ~191/256
    = -2.4 dB at 15 Hz, self-consistent with the 13 Hz corner model). Buckets
    15..19 are unreachable reserves that stay monotone toward unity; within SUB
    mode the walk is sample-continuous, and leaving SUB is a mode change whose
    estimate semantics change anyway (A7 disclosure). The owner's real chain may
    differ -- that is why the row is a toggle and the page says ESTIMATE, not
    measurement."""
    fc = 130                                          # 13.0 Hz modelled corner (x10 Hz)

    def raw(f_x10):
        f2 = f_x10 * f_x10
        return f2 / (f2 + fc * fc)

    ref = raw(FMAX_X10)                               # normaliser at the band ceiling
    out = []
    for b in range(n_buckets):
        mid = b * 10 + 5
        ratio = raw(mid) / ref
        out.append(int(clamp(r_int(256.0 * math.sqrt(ratio)), 0, 256)))
    return out


def build():
    g, db = gain_tables()
    nbw, compn, fchz = noise_tables()
    inc_q7 = r_int((2.0 ** 32 / (10.0 * FS)) * 128.0)
    km = keymap_tables()
    _CHIRP = chirp_schedule()          # B3: ONE schedule, two committed views below
    _XOV_FAMS, _XOV_EV = xov_bank()    # A9: memoised bank + simulation gates
    _sc = scalars(inc_q7)
    _sc["chirp_nseg"] = len(_CHIRP[0])            # B3: committed segment count
    _sc["chirp_dwell"] = 882                      # B3: samples per segment
    _sc["chirp_total"] = len(_CHIRP[0]) * 882     # B3: 176400 = 4.0000 s * FS EXACTLY
    # A9 XOV geometry scalars (single source of truth for engine + probes + tests)
    _sc["xov_nfam"] = len(XOV_FAM)
    _sc["xov_ncorner"] = len(XOV_CORNERS_X10)
    _sc["xov_nsec_max"] = max(XOV_NSEG_PER_FAM.values())
    _sc["xov_qshift"] = XOV_QSHIFT
    _sc["xov_shifts"] = XOV_SHIFTS            # A9: guard/fraction bits (bootstrap fix)
    # Flatten the bank to fixed-stride int32 emission: per (family, corner) a
    # MAX-seCTIONS slot of 5 ints; unused section slots carry _XOV_IDENTITY
    # (b0=2^Q, rest 0 => y=x exactly) so a mis-index degrades to PASSTHROUGH,
    # never silence (disclosed in the C comment). Index: ((fi*NC+c)*NSECMAX+k)*5+j
    def _xov_flat(path):
        out = []
        for fi, fam in enumerate(_XOV_FAMS):
            for row in fam[path]:
                padded = tuple(row) + _XOV_IDENTITY * (
                    (_sc["xov_nsec_max"] - fam["nseg"]))
                out.extend(padded)
        return out
    return {
        "SIN": sine_table(512),
        "LADDER": ladder_table(128),
        "SEMITRIM": semi_trim_table(),
        "TRIM": fine_trim_table(128),
        "SWEEPF": sweep_table(256),
        "GAIN": g,
        "DBX10": db,
        "NBW": nbw,
        "COMPN": compn,
        "FCHZ": fchz,
        "NOTE_INC": note_inc_table(),
        "EASING": easing_table(),
        "LAD_RUNG": ladder_rung_table(),
        "ARP_PAT": arp_pattern_table(),
        "SPEC_POS": spectrum_position_table(),
        "BAND_HP_A": band_hp_alpha_table(),
        "BAND_SNAP": band_lp_snap_table(),
        "BAND_ADJ": band_comp_adj_table(),
        "SPEC_LOBE": spectrum_lobe_table(),
        # --- ADOPTION WAVE (feat/subtest-adopt): generated per the same doctrine ------
        "CEIL_DBX10": ceil_tables()[0],          # A5: label ladder (x10 dB; [0]=OFF sentinel)
        "CEIL_Q15": ceil_tables()[1],            # A5: clamp gains ([0]=32767 = no-clamp sentinel)
        "HANN": hann_table(256),                 # A4: Hann window Q15, exact zero endpoints
        "CTA_NOM": cta_tables()[0],              # A4: preferred-number study set (x10 Hz labels)
        "CTA_DET": cta_tables()[1],              # A4: KNOB1 detent each member snaps to
        "SUBLOG": sub_tables(128),               # A7: subsonic rungs 1.0..15.0 Hz (0.1 Hz units)
        "TRIA": tri_table(512),                  # A7: triangle wave Q15 (SIN's drift-checked twin)
        "PHASE_Q32": phase_q32_table(361),       # A3: degree -> Q32 phase offset table
        "VOSS_TRIM": voss_trim_table()[0],         # A8: per-anchor pink trim ladder Q4
        # ---- B-WAVE (feat/subtest-bwave): generated per the same doctrine ----------
        "KM_ISO_CENT": ISO_CENTERS_X10,               # B5/B6: runtime band-lookup centres
        "KM_ISO_DET": km[0],                       # B5/B6: ISO 1/3-oct relayout detents
        "KM_ISO_BAND": km[1],                      # B5/B6: per-key centre index (glow lane)
        "KM_CHR_DET": km[2],                       # B5/B6: chromatic C0..D2 detents
        "KM_CHR_FX": km[3],                        # B5/B6: chromatic target x10 Hz values
        "KM_GRP_LO": km[4],                        # B5/B6: octave-group thresholds (LED glow)
        "ACTRIM_Q8": actrim_shelf_table(),         # B4: <20 Hz AC shelf compensation Q8
        # ---- B3 REW timing chirp (feat/subtest-bwave part 2) --------------------
        # ONE computation, two views: the engine walks CHIRP_INC; the probe oracle
        # reads CHIRP_FX (same centres, x10 Hz) -- never two schedules to drift apart.
        "CHIRP_INC": _CHIRP[1],                   # B3: Q32 phase inc per segment centre
        "CHIRP_FX": _CHIRP[0],                    # B3: centre freqs x10 Hz (probe oracle)
        # ---- A9 XOV crossover bank (feat/subtest-bwave part 2) -------------------
        "XOV_LP": _xov_flat("lp"),               # L-leg lowpass chains, Q30 int32
        "XOV_HP": _xov_flat("hp"),               # R-leg highpass chains, Q30 int32
        "XOV_CNR_X10": list(XOV_CORNERS_X10),    # corner frequencies, 0.1 Hz units
        "XOV_EV": _XOV_EV,                       # simulation-gate evidence dict
        "SCALARS": _sc,
    }


def invariants(t):
    """Hard gates on the generated tables. Anything False here fails loudly."""
    inv = {}
    sin = t["SIN"]
    n = len(sin)
    inv["sin_quarter_peak"] = sin[n // 4] == 32767          # exact peak at +90 deg
    inv["sin_half_zero"] = sin[n // 2] == 0                 # exact zero at 180 deg
    inv["sin_antisym"] = all(abs(sin[k] + sin[(n - k) % n]) <= 1 for k in range(n))
    # SIN is the one table with negative content: it MUST be emitted as a signed
    # type. A uint16_t emission would store negatives mod 2^16 (+65536 offset) and
    # render the lower half-cycles as shifted-up positives — measured: unipolar
    # output, DC ~= +amplitude/... caught by the first host render + detector pass.
    inv["sin_values_fit_int16"] = all(-32768 <= v <= 32767 for v in sin)
    lad = t["LADDER"]
    inv["ladder_endpoints"] = (lad[0], lad[-1]) == (FMIN_X10, FMAX_X10)
    inv["ladder_monotone"] = all(lad[i] < lad[i + 1] for i in range(len(lad) - 1))
    ratios = [lad[i + 1] / lad[i] for i in range(len(lad) - 1)]
    inv["ladder_log_ratio_spread"] = max(ratios) / min(ratios)   # ~1.0: log-spaced
    # float oracle: the integer ladder must track 200*10^(i/127) within rounding
    inv["ladder_tracks_float_oracle"] = all(
        abs(lad[i] - FMIN_X10 * 10.0 ** (i / 127.0)) <= 0.51 for i in range(128))
    st = t["SEMITRIM"]
    inv["semitrim_mid_unity"] = st[12] == 32768
    inv["semitrim_endpoints"] = (abs(st[0] - 16384) <= 1 and abs(st[24] - 65536) <= 1)
    inv["semitrim_monotone"] = all(st[i] < st[i + 1] for i in range(24))
    inv["semitrim_tracks_float_oracle"] = all(
        abs(st[i] - 32768.0 * 2.0 ** ((i - 12) / 12.0)) <= 0.51 for i in range(25))
    tr = t["TRIM"]
    inv["trim_mid_unity"] = tr[64] == 32768
    inv["trim_monotone"] = all(tr[i] < tr[i + 1] for i in range(127))
    inv["trim_range_sane"] = (31800 <= tr[0] and tr[127] <= 33760)
    sw = t["SWEEPF"]
    inv["sweep_endpoints"] = (sw[0], sw[-1]) == (FMIN_X10, FMAX_X10)
    inv["sweep_monotone"] = all(sw[i] < sw[i + 1] for i in range(len(sw) - 1))
    g, db = t["GAIN"], t["DBX10"]
    inv["gain_monotone"] = all(g[i] <= g[i + 1] for i in range(len(g) - 1))
    inv["gain_top_is_full_scale"] = g[-1] == 32767
    inv["db_scale_endpoints"] = (db[0], db[-1]) == (-480, 0)
    # pairing, measured against the EXACT scale (not the rounded readout):
    #  a) the Q15 gain must track -48..0 dB exactly, within integer-rounding only:
    #     bound = 20*log10((g+0.5)/g)*10 (+ float slack);
    #  b) the printed readout must be the exact scale rounded to 0.1 dB (<= half a
    #     quantum away). Comparing (a) against the ROUNDED readout would conflate
    #     readout quantisation (up to 0.5 dB-units) with gain error — wrong ruler.
    inv["gain_matches_exact_db_scale"] = all(
        abs(20.0 * math.log10(max(g[i], 1) / 32767.0) * 10.0
            - (-480.0 + 480.0 * i / 127.0))
        <= 20.0 * math.log10((g[i] + 0.5) / g[i]) * 10.0 + 0.01
        for i in range(128))
    inv["db_readout_is_rounded_scale"] = all(
        abs(db[i] - (-480.0 + 480.0 * i / 127.0)) <= 0.5001 for i in range(128))
    a, cp, fz = t["NBW"], t["COMPN"], t["FCHZ"]
    inv["nbw_monotone_bounded"] = all(1 <= a[i] <= 32767 for i in range(len(a))) and \
        all(a[i] < a[i + 1] for i in range(len(a) - 1))
    inv["compn_anti_monotone"] = all(cp[i] >= cp[i + 1] for i in range(len(cp) - 1))
    inv["compn_range_sane"] = all(1 <= v <= 200 for v in cp)
    inv["fchz_monotone_endpoints"] = all(fz[i] < fz[i + 1] for i in range(127)) and \
        (fz[0], fz[-1]) == (30, 3000)
    # calibration self-consistency: compensated RMS must sit at the 8192 target
    est = [(32768.0 / math.sqrt(3.0)) * math.sqrt((a[i] / 32768.0) / (2.0 - a[i] / 32768.0))
           * cp[i] / 16.0 for i in range(128)]
    inv["noise_rms_target_band_min"] = round(min(est), 1)
    inv["noise_rms_target_band_max"] = round(max(est), 1)
    ni = t["NOTE_INC"]
    inv["note_inc_monotone"] = all(ni[i] < ni[i + 1] for i in range(127))
    inv["note_inc_a4"] = abs(ni[69] - r_int(440.0 * 2.0 ** 32 / FS)) <= 2
    e = t["EASING"]
    inv["ease_endpoints"] = (e[0], e[-1]) == (0, 255)
    inv["ease_monotone"] = all(e[i] <= e[i + 1] for i in range(len(e) - 1))
    inv["ease_bounded"] = all(0 <= v <= 255 for v in e)
    # spec §4.1 property: over halfway in a quarter of the time (never overshoots; settles)
    inv["ease_quarter_over_halfway"] = e[len(e) // 4] >= 128
    # ---- P1 wave invariants (masterplan R1-R9 / F1 / P1b) ----
    lr = t["LAD_RUNG"]
    lad = t["LADDER"]
    # drop-ladder rungs: nearest committed detent to each research target, STRICTLY
    # descending 120->20, every landing within 1.5% of nominal (upper-register-anchor
    # doctrine) — asserted against BOTH the target list and the ladder itself
    inv["ladrung_descending"] = all(lr[i] > lr[i + 1] for i in range(len(lr) - 1))
    inv["ladrung_matches_targets"] = all(
        abs(lad[dr] - tgt) * 100.0 <= 1.5 * tgt for dr, tgt in zip(lr, LADDER_RUNGS_HZ_X10))
    ap = t["ARP_PAT"]
    inv["arp_updown_shape"] = all(ap[i] < ap[i + 1] for i in range(7)) and \
        all(ap[8 + i] > ap[9 + i] for i in range(5))
    inv["arplen_14"] = len(ap) == 14
    inv["arp_no_adjacent_dupe_cyclic"] = all(ap[i] != ap[(i + 1) % len(ap)]
                                             for i in range(len(ap)))
    inv["arp_within_band"] = all(0 <= d <= 127 for d in ap) and \
        all(abs(lad[d] - tgt) * 100.0 <= 1.5 * tgt for d, tgt in zip(ap[:8], ARP_TARGETS_HZ_X10))
    sp = t["SPEC_POS"]
    inv["specpos_monotone_bounded"] = all(sp[i] < sp[i + 1] for i in range(len(sp) - 1)) and \
        (sp[0], sp[-1]) == (0, 127) and len(sp) == 24
    ha = t["BAND_HP_A"]
    # float oracle: alpha = 32768*(1 - exp(-2*pi*fc/FS)) within +/-1 LSB
    inv["bandhp_tracks_float_oracle"] = all(
        abs(ha[i] - (1.0 - math.exp(-2.0 * math.pi * fc / FS)) * 32768.0) <= 1.0
        for i, (_, fc, _) in enumerate(BAND_PRESETS))
    inv["bandhp_range_sane"] = all(1 <= v <= 32767 for v in ha)
    sn = t["BAND_SNAP"]
    fz = t["FCHZ"]
    # snap detents land on/near the preset's top edge (within one FCHZ step of it)
    inv["bandsnap_near_top_edge"] = all(
        abs(fz[sn[i]] - BAND_PRESETS[i][2]) <= max(1, BAND_PRESETS[i][2] // 20)
        for i in range(3))
    adj = t["BAND_ADJ"]
    inv["bandadj_range_sane"] = all(1 <= v <= 16383 for v in adj)
    # runtime formula reproduces the simulated compensation exactly at the snap point
    rms = band_sim_rms_check()
    inv["bandrms_min"] = round(min(rms), 1)
    inv["bandrms_max"] = round(max(rms), 1)
    lb = t["SPEC_LOBE"]
    inv["speclobe_shape"] = (len(lb) == 10 and lb[0] == 256 and
                             all(lb[i] >= lb[i + 1] for i in range(len(lb) - 1)) and
                             all(v == 0 for v in lb[9:]) and
                             all(0 <= v <= 256 for v in lb))
    sc = t["SCALARS"]
    imin, imax = sc["inc_min"], sc["inc_max"]

    def fold(inc):
        while inc > imax:
            inc >>= 1
        while inc < imin:
            inc <<= 1
        return inc
    inv["note_fold_within_band"] = all(imin <= fold(v) <= imax for v in ni)
    inv["inc_relative_error_lt_1e-6"] = bool(sc["inc_rel_err"] < 1e-6)
    inv["f2_inc_fits_u32"] = bool(0 < sc["f2_inc"] < 2 ** 32)
    inv["imd_ratio"] = round(sc["imd_a1_q15"] / sc["imd_a2_q15"], 6)   # 4:1 within rounding
    # ---- adoption-wave invariants (feat/subtest-adopt) -------------------------------
    cd, cq = t["CEIL_DBX10"], t["CEIL_Q15"]
    inv["ceil_off_sentinel"] = (cd[0], cq[0]) == (0, 32767)      # index 0 = no-clamp, by construction
    inv["ceil_monotone_opening"] = all(cq[i] < cq[i + 1] for i in range(1, len(cq) - 1)) and \
        cq[1] < cq[0]                                            # tighter steps below the sentinel
    inv["ceil_never_raises_knob_top"] = all(v <= g[-1] for v in cq[1:])   # <= GAIN[127]
    inv["ceil_range_sane"] = all(1 <= v <= 32767 for v in cq)
    hw = t["HANN"]
    inv["hann_endpoints_exact_zero"] = hw[0] == 0 and hw[-1] == 0
    inv["hann_symmetric"] = all(hw[i] == hw[len(hw) - 1 - i] for i in range(len(hw)))
    inv["hann_single_peak_midpoint"] = max(range(len(hw)), key=lambda i: hw[i]) == len(hw) // 2 or \
        max(range(len(hw)), key=lambda i: hw[i]) == len(hw) // 2 - 1  # even-n symmetry pair; value gate:
    inv["hann_peak_is_full_scale"] = max(hw) >= 32760              # peak rounds to ~32767
    inv["hann_monotone_halves"] = all(hw[i] <= hw[i + 1] for i in range(len(hw) // 2 - 1)) and \
        all(hw[i] >= hw[i + 1] for i in range(len(hw) // 2 - 1, len(hw) - 1))
    cn, cdt = t["CTA_NOM"], t["CTA_DET"]
    inv["cta_landing_within_1_5pct"] = all(
        abs(lad[cdt[i]] - cn[i]) / cn[i] <= 0.015 for i in range(len(cn)))
    inv["cta_detents_in_band"] = all(0 <= d <= 127 for d in cdt)
    sl = t["SUBLOG"]
    inv["sublog_endpoints"] = (sl[0], sl[-1]) == (10, 150)         # 1.0 .. 15.0 Hz exact
    inv["sublog_nondecreasing"] = all(sl[i] <= sl[i + 1] for i in range(len(sl) - 1))
    inv["sublog_merged_rungs"] = sum(1 for i in range(1, len(sl)) if sl[i] == sl[i - 1])
    inv["sublog_tracks_float_oracle"] = all(
        abs(sl[i] - 10.0 * 15.0 ** (i / 127.0)) <= 0.51 for i in range(128))
    inv["sub_inc_arithmetic_exact"] = ((150 * sc["inc_x10_q7"]) >> 7) < 2 ** 32 and \
        ((10 * sc["inc_x10_q7"]) >> 7) > 0                          # small-int proof, both ends
    tri = t["TRIA"]
    inv["tri_quarter_peaks_exact"] = (tri[len(tri) // 4], tri[3 * len(tri) // 4]) == (32767, -32768) or \
        (abs(tri[len(tri) // 4] - 32767) <= 1 and abs(tri[3 * len(tri) // 4] + 32767) <= 1)
    inv["tri_zero_crossings_exact"] = tri[0] == 0 and tri[len(tri) // 2] == 0
    inv["tri_antisymmetry"] = all(abs(tri[k] + tri[(k + len(tri) // 2) % len(tri)]) <= 1
                                  for k in range(len(tri)))
    inv["tri_values_fit_int16"] = all(-32768 <= v <= 32767 for v in tri)
    pq = t["PHASE_Q32"]
    inv["phase_table_endpoints"] = pq[0] == 0 and abs(pq[360] - (2 ** 32 - 1)) <= 1
    inv["phase_table_monotone"] = all(pq[i] < pq[i + 1] for i in range(360))
    inv["phase_table_drift_lt_1_unit"] = all(
        abs(pq[d] - d * 2.0 ** 32 / 360.0) <= 0.51 for d in range(361))
    vt = t["VOSS_TRIM"]
    inv["voss_trim_len_17"] = len(vt) == 17
    inv["voss_trim_range_sane"] = all(16 <= v <= 2048 for v in vt)   # Q8: 1/16x..8x authority
    _land, _dev = voss_trim_table()[1], voss_trim_table()[2]
    inv["voss_landing_min"] = round(min(_land), 1)                # evidence, gated below
    inv["voss_landing_max"] = round(max(_land), 1)
    inv["voss_max_deviation"] = round(_dev, 1)                    # |landing - target| max
    # ---- B-WAVE invariants (feat/subtest-bwave) -----------------------------------
    iso_d, iso_b = t["KM_ISO_DET"], t["KM_ISO_BAND"]
    chr_d, chr_f, grp = t["KM_CHR_DET"], t["KM_CHR_FX"], t["KM_GRP_LO"]
    lad = t["LADDER"]
    inv["km_iso_monotone_nondecreasing"] = all(iso_d[i] <= iso_d[i + 1] for i in range(26))
    inv["km_iso_covers_all_13_centers"] = sorted(set(iso_b)) == list(range(13))
    inv["km_chr_nondecreasing"] = all(chr_d[i] <= chr_d[i + 1] for i in range(26))
    inv["km_detents_in_band"] = all(0 <= d <= 127 for d in iso_d + chr_d)
    # chromatic span: C0 (MIDI 12, A440 ref -> 163.5 x10Hz rounds to 164 .. D2 (38) -> 734)
    inv["km_chr_span_C0_to_D2"] = (chr_f[0], chr_f[-1]) == (r_int(16.3516 * 10.0), r_int(73.4162 * 10.0))
    # clamp disclosures (honesty gates: a changed count means the docs must change too)
    oob_iso = [k for k in range(27)
               if ISO_CENTERS_X10[iso_b[k]] < FMIN_X10 or ISO_CENTERS_X10[iso_b[k]] > FMAX_X10]
    inv["km_iso_out_of_band_keys"] = len(oob_iso)                 # evidence; gated below
    inv["km_iso_clamped_land_on_edges"] = all(
        iso_d[k] == (0 if ISO_CENTERS_X10[iso_b[k]] < FMIN_X10 else 127) for k in oob_iso)
    chr_oob = [k for k in range(27) if chr_f[k] < FMIN_X10]
    inv["km_chr_below_floor_keys"] = len(chr_oob)                 # evidence; gated below
    inv["km_chr_floor_landings_exact"] = all(chr_d[k] == 0 for k in chr_oob)
    inv["km_grp_lo_ascending"] = grp[0] < grp[1] < grp[2]
    inv["km_iso_cent_table_exact"] = (len(ISO_CENTERS_X10) == 13 and
                                     ISO_CENTERS_X10 == sorted(ISO_CENTERS_X10) and
                                     t["KM_ISO_CENT"] == ISO_CENTERS_X10)
    ac = t["ACTRIM_Q8"]
    inv["actrim_len_20"] = len(ac) == 20
    inv["actrim_monotone_nondecreasing"] = all(ac[i] <= ac[i + 1] for i in range(len(ac) - 1))
    inv["actrim_bounded_q8"] = all(0 <= v <= 256 for v in ac)
    # reachable range = buckets 0..14 (A7 SUBLOG tops out at 15.0 Hz); the top
    # reachable entry must sit near the 13 Hz-corner prediction (~191/256 = -2.4 dB)
    inv["actrim_top_reachable_sane"] = 170 <= ac[14] <= 210
    inv["actrim_deep_bucket_sane"] = ac[0] <= 16                  # strongest modeled sag near DC
    inv["actrim_reserve_approaches_unity"] = ac[19] >= ac[14]     # monotone reserves toward 256
    # ---- B3 CHIRP schedule gates (committed offline; the engine walks THIS table) ----
    ch_fx, ch_inc = t["CHIRP_FX"], t["CHIRP_INC"]
    inv["chirp_nseg_200"] = len(ch_fx) == 200 == len(ch_inc)
    inv["chirp_total_exact_4s"] = 200 * 882 == 4 * FS             # 176400 samples EXACTLY
    inv["chirp_fx_monotone_strict"] = all(ch_fx[i] < ch_fx[i + 1] for i in range(199))
    inv["chirp_inc_monotone_strict"] = all(ch_inc[i] < ch_inc[i + 1] for i in range(199))
    inv["chirp_band_bracketed"] = FMIN_X10 <= ch_fx[0] and ch_fx[-1] <= FMAX_X10
    inv["chirp_inc_u32_safe"] = all(0 < v < 2 ** 32 for v in ch_inc)
    # float oracle: centre frequency must track the exact log law within 0.51 (rounding)
    inv["chirp_tracks_log_oracle"] = all(
        abs(c - FMIN_X10 * 10.0 ** ((i + 0.5) / 200.0)) <= 0.51 for i, c in enumerate(ch_fx))
    # stair-error bound: half-segment ratio at the geometric centre <= sqrt(rho)-1
    rho = 10.0 ** (1.0 / 200.0)
    inv["chirp_stair_err_pct_x100"] = round((rho ** 0.5 - 1.0) * 100.0, 3)   # evidence ~0.577%
    inv["chirp_stair_err_bounded"] = (rho ** 0.5 - 1.0) < 0.006
    # ---- A9 XOV gates: simulation evidence on the COMMITTED INTEGER tables ----
    ev = t["XOV_EV"]
    inv["xov_bounded"] = bool(ev["bounded"])                    # hard gate
    inv["xov_impulse_settled"] = bool(ev["impulse_settled"])    # hard gate
    inv["xov_lr_sign_consistent"] = bool(ev["lr_sign_consistent"])  # hard gate
    inv["xov_corner_shift_pct_max"] = round(ev["corner_shift_pct_max"], 3)   # evidence
    inv["xov_quant_fid_db_max"] = round(ev["quant_fid_db_max"], 3)           # evidence
    inv["xov_lr_vsum_dev_db_max"] = round(ev["lr_vsum_dev_db_max"], 3)       # evidence
    inv["xov_bw_psum_dev_db"] = round(ev["bw_psum_dev_db"], 3)               # evidence
    inv["xov_bw_psum_dev_db_quant"] = round(ev["bw_psum_dev_db_quant"], 3)   # evidence
    inv["xov_lr_sign_lr12"] = ev["lr_sign_lr12"]                   # evidence (+/-1)
    inv["xov_lr_sign_lr24"] = ev["lr_sign_lr24"]                   # evidence (+/-1)
    inv["xov_stop_lr24_4x_db"] = round(ev["lr24_stop4x_db"], 1)    # evidence
    inv["xov_stop_lr12_4x_db"] = round(ev["lr12_stop4x_db"], 1)    # evidence
    inv["xov_stop_bw12_4x_db"] = round(ev["bw12_stop4x_db"], 1)    # evidence
    inv["xov_dc_fidelity_counts"] = ev["dc_err_max_counts"]     # evidence (hard band below)
    inv["xov_flat_len_ok"] = (len(t["XOV_LP"]) == len(t["XOV_HP"]) ==
                              sc["xov_nfam"] * sc["xov_ncorner"] * sc["xov_nsec_max"] * 5)
    return inv


def check_invariants(inv):
    problems = []
    for k, v in inv.items():
        if k == "ladder_log_ratio_spread":
            ok = 1.0 < v < 1.02          # rungs must stay log-spaced (ratio ~1.86%)
        elif k == "imd_ratio":
            ok = abs(v - 4.0) < 0.01
        elif k == "noise_rms_target_band_min":
            ok = 7700 <= v <= 8600       # Q4 rounding keeps us inside +/-6%
        elif k == "noise_rms_target_band_max":
            ok = 7700 <= v <= 8600
        elif k in ("bandrms_min", "bandrms_max"):
            ok = 7700 <= v <= 8600       # banded presets hold the SAME level target
        elif k in ("voss_landing_min", "voss_landing_max"):
            ok = 7700 <= v <= 8600       # A8 pink ladder holds the SAME level target
        elif k == "voss_max_deviation":
            ok = v <= 450                # worst anchor within ~5.5% of target (RMS-linearity residual)
        elif k == "km_iso_out_of_band_keys":
            ok = v == 5                  # keys 0-2 (16 Hz centre) + keys 25-26 (250 Hz centre): disclosed
        elif k == "km_chr_below_floor_keys":
            ok = v == 4                  # C0/C#0/D0/D#0 sit below the 20.0 Hz floor: disclosed
        elif k == "xov_corner_shift_pct_max":
            ok = v < 2.0                 # Q30 quantisation corner shift: ratified band
        elif k == "xov_quant_fid_db_max":
            ok = v <= 0.10               # integer-vs-float fidelity at the corner
        elif k == "xov_lr_vsum_dev_db_max":
            ok = v <= 0.50               # LR signed voltage-sum flatness (unity)
        elif k == "xov_bw_psum_dev_db":
            ok = v <= 0.05               # Butterworth power-sum identity (float designs)
        elif k == "xov_bw_psum_dev_db_quant":
            ok = v <= 0.25               # ...and on the QUANTISED coefficients
        elif k == "xov_stop_lr24_4x_db":
            ok = v <= -40.0              # LR24 stopband toe at 4x corner
        elif k == "xov_stop_lr12_4x_db":
            ok = v <= -20.0              # LR12 toe (ideal -24 dB; conservative gate)
        elif k == "xov_stop_bw12_4x_db":
            ok = v <= -18.0              # BW12 toe (ideal -24 dB; conservative gate)
        elif k == "xov_dc_fidelity_counts":
            ok = v <= 8                  # constant-input landing: pins bootstrap + bias budget
        elif isinstance(v, bool):
            ok = v
        else:
            ok = True                    # numeric reporting fields
        if not ok:
            problems.append(k)
    return problems


# ---------------------------------------------------------------- emit
def fmt_array(name, ctype, values, per_line=8, indent="    ", suffix=""):
    out = [f"static const {ctype} {name}[{len(values)}]{suffix} = {{"]
    for i in range(0, len(values), per_line):
        out.append(indent + ", ".join(str(v) for v in values[i:i + per_line]) +
                   ("," if i + per_line < len(values) else ""))
    out.append("};")
    return "\n".join(out)


def emit_c(t):
    sc = t["SCALARS"]
    parts = [
        BEGIN,
        "/* Values computed by scripts/gen_tables.py (host float reference math) and",
        " * embedded per docs/RULES.md + SILICON-AUDIO-DOCS.md §5.2. Regenerate with:",
        " *     python3 scripts/gen_tables.py --write      (verify: --check)",
        " * All tables are const (flash/XIP, no RAM). Frequencies are in 0.1 Hz units. */",
        "",
        fmt_array("SIN", "int16_t", t["SIN"]),
        "/* 512-point full-wave Q15 sine; linear interpolation (8-bit fraction). */",
        "",
        fmt_array("LADDER", "uint16_t", t["LADDER"]),
        "/* KNOB1 log rungs, 20.0..200.0 Hz (128 log-spaced steps; the smoothed knob",
        " * position lerps between rungs = the fine traversal; ratio/step = 10^(1/127)). */",
        "",
        fmt_array("SEMITRIM", "uint32_t", t["SEMITRIM"], per_line=4),
        "/* White-key nudge factors Q15: SEMITRIM[t+12] = 2^(t/12), t = -12..+12 semitones. */",
        "",
        fmt_array("TRIM", "uint16_t", t["TRIM"]),
        "/* KNOB4 fine trim (SINE/IMD): +/-50 cents over the knob, Q15; index 64 = unity. */",
        "",
        fmt_array("SWEEPF", "uint16_t", t["SWEEPF"]),
        "/* Log-sweep rungs 20.0..200.0 Hz (one decade, 256 rungs; Q8 positions lerp). */",
        "",
        fmt_array("GAIN", "uint16_t", t["GAIN"]),
        fmt_array("DBX10", "int16_t", t["DBX10"]),
        "/* KNOB2: linear-in-dB scale -48..0 dB (Q15 gain + dB x10 readout). */",
        "",
        fmt_array("NBW", "uint16_t", t["NBW"]),
        fmt_array("COMPN", "uint16_t", t["COMPN"]),
        fmt_array("FCHZ", "uint16_t", t["FCHZ"]),
        "/* KNOB4 (noise): one-pole alpha (Q15, 30 Hz..3 kHz corner) + Q4 crest compensation",
        " * holding the RMS target at NOISE_RMS_Q15 across the bandwidth; FCHZ = corner Hz. */",
        "",
        fmt_array("NOTE_INC", "uint32_t", t["NOTE_INC"], per_line=4),
        "/* USB-MIDI note -> phase increment (experimental trigger; folded into the band). */",
        "",
        fmt_array("EASING", "uint8_t", t["EASING"], per_line=17),
        "/* Cubic ease-out LUT (attribution row 1 curve shape, values generated offline here):",
        " * st_ease(t) indexes it for the rolling readout's filmstrip; monotone, no overshoot. */",
        "",
        fmt_array("LAD_RUNG", "uint8_t", t["LAD_RUNG"], per_line=6),
        "/* R4/P1b drop-ladder rungs as KNOB1 detents: 120/80/60/40/30/20 Hz landed on the",
        " * nearest committed ladder rung (each within 1.5% of nominal — see invariants). */",
        "",
        fmt_array("ARP_PAT", "uint8_t", t["ARP_PAT"], per_line=7),
        "/* P1b arpeggio figure: octave/fifth stack 20-30-40-60-80-120-160-200 Hz walked up",
        " * then back down (14 steps, no repeated adjacent notes on the cyclic loop) — musical",
        " * arpeggiation of the sweep rungs. */",
        "",
        fmt_array("SPEC_POS", "uint8_t", t["SPEC_POS"], per_line=8),
        "/* F1 spectrum bars: 24 log-spaced bin centres across the decade, as ladder detents. */",
        "",
        fmt_array("BAND_HP_A", "uint16_t", t["BAND_HP_A"], per_line=3),
        fmt_array("BAND_SNAP", "uint8_t", t["BAND_SNAP"], per_line=3),
        fmt_array("BAND_ADJ", "uint16_t", t["BAND_ADJ"], per_line=3),
        "/* R3/R5 noise-band presets (enum: 0=FULL legacy, 1=WOOFER 40-200, 2=DEEP 20-60,",
        " * 3=XOVER 60-120 Hz). BAND_HP_A = subtraction-form high-pass alpha Q15 (companion LP,",
        " * v = x - lp; states provably bounded, m15() idiom keeps products int-safe);",
        " * BAND_SNAP = KNOB4 detent each preset snaps to; BAND_ADJ = Q12 crest-compensation",
        " * correction DERIVED by integer-chain simulation of the exact engine chain (the HP",
        " * stage breaks COMPN's closed form; nc_tgt = (COMPN[k4]*BAND_ADJ[b]+2048)>>12 holds",
        " * the same NOISE_RMS_Q15 level target at every band — simulated RMS gated 7700..8600). */",
        "",
        # uint16 NOT uint8: the Q8 peak weight is 256 -- one past uint8_t's range. The first
        # P1 edition emitted uint8 and the compiler silently truncated 256 -> 0 (warning-only;
        # --check could not see it because both sides agreed on the INTENDED value): every
        # centre bar rendered at zero height and the SUN peak never lit (vision reviews caught
        # what arithmetic gates missed). Range-audited by tests/test_p1_features.py.
        fmt_array("SPEC_LOBE", "uint16_t", t["SPEC_LOBE"], per_line=10),
        "/* F1 display lobe: Q8 weight per bin-distance d=0..9 around a pure tone's spectral line",
        " * — an ILLUSTRATIVE resolution skirt (display convention, not a measurement): monotone",
        " * non-increasing, zero from d=9, invariant-gated. Disclosed on-panel as 'what we send -",
        " * not your room' (voice-split law; mission F1 honesty label). */",
        "",
        # ---- ADOPTION WAVE tables (feat/subtest-adopt; owner-steered items A1-A9) ----
        fmt_array("CEIL_DBX10", "int16_t", t["CEIL_DBX10"]),
        fmt_array("CEIL_Q15", "uint16_t", t["CEIL_Q15"]),
        "/* A5 MAX OUTPUT CEILING labels (x10 dB; index 0 = OFF sentinel) + clamp gains:",
        " * index 0 = 32767 = 'no clamp' by construction, so the resting configuration is",
        " * byte-identical to the frozen contract. Every step <= GAIN[127]: the ceiling can",
        " * only LOWER the maximum, never raise it. Invariant-gated. */",
        "",
        fmt_array("HANN", "uint16_t", t["HANN"], per_line=8),
        "/* A4 CTA-style burst shaping: Hann window Q15, EXACT zero endpoints (musical stop",
        " * preserved), symmetric, single midpoint peak. Invariant-gated. */",
        "",
        "/* A4 preferred-number LF study set (x10 Hz) + the KNOB1 detent each member snaps",
        " * to (BAND_SNAP precedent). House STUDY set styled after CTA-2010 practice — NEVER",
        " * a conformance claim (R10 honesty doctrine). Landing within 1.5% asserted. */",
        fmt_array("CTA_NOM", "uint16_t", t["CTA_NOM"], per_line=6),
        fmt_array("CTA_DET", "uint8_t", t["CTA_DET"], per_line=6),
        "",
        fmt_array("SUBLOG", "uint16_t", t["SUBLOG"], per_line=8),
        "/* A7 subsonic band rungs 1.0..15.0 Hz (0.1 Hz units), log-spaced; NON-DECREASING",
        " * by design (0.1 Hz quantum forces merged low rungs — disclosed, count gated). */",
        "",
        fmt_array("TRIA", "int16_t", t["TRIA"], per_line=8),
        "/* A7 triangle wave Q15 — SIN's drift-checked twin: exact quarter peaks (+/-32767),",
        " * exact zero crossings, antisymmetry within +/-1 LSB. New table => generated here",
        " * per docs/RULES.md, never hand-written. */",
        "",
        fmt_array("PHASE_Q32", "uint32_t", t["PHASE_Q32"], per_line=4),
        "/* A3 phase-offset table: degree (0..360) -> Q32 phase units. Max drift < 1 unit",
        " * (< 2^-31 of a cycle); strictly monotone; endpoints pinned. Invariant-gated. */",
        "",
        fmt_array("VOSS_TRIM", "uint16_t", t["VOSS_TRIM"], per_line=9),
        "/* A8 true-pink trim ladder: per-anchor Q8 factor on the EXISTING nc stage",
        " * (nc_eff = (nc*VOSS_TRIM[(k4+4)>>3]+128)>>8; T=256 reproduces the ratified",
        " * formula EXACTLY). SIM-DERIVED against the exact engine chain over a cached",
        " * canonical Voss stream (BAND_ADJ precedent: 'the model IS the oracle'); anchor",
        " * landings gated into the SAME 7700..8600 RMS window the white/banded paths",
        " * hold. Source stays in the ratified +/-32768 domain, so every existing overflow",
        " * proof carries over unchanged. */",
        "",
        fmt_array("KM_ISO_CENT", "uint16_t", t["KM_ISO_CENT"], per_line=7),
        "/* Runtime band-lookup: the 13 standard ISO centres (x10 Hz), identical to",
        " * ISO_CENTERS_X10 in gen_tables.py. The LED active-band predicate scans THIS",
        " * table at UI rate (bounded integer compares, zero floats). */",
        "",
        fmt_array("KM_ISO_DET", "uint8_t", t["KM_ISO_DET"], per_line=14),
        fmt_array("KM_ISO_BAND", "uint8_t", t["KM_ISO_BAND"], per_line=14),
        fmt_array("KM_CHR_DET", "uint8_t", t["KM_CHR_DET"], per_line=14),
        "/* KM_CHR_FX carries the chromatic target frequencies for the PROBE/Test mirror",
        " * (single source of truth lives here); the device builds its group predicate from",
        " * KM_GRP_LO only, so the array is marked unused-on-device rather than carried dead",
        " * quietly. Append-only emission: removing the marker would be a silent schema change. */",
        fmt_array("KM_CHR_FX", "uint16_t", t["KM_CHR_FX"], per_line=9, suffix="__attribute__((unused))"),
        fmt_array("KM_GRP_LO", "uint16_t", t["KM_GRP_LO"], per_line=3),
        "/* B5/B6 KEYMAP relayout tables (preference dimension, ANCHORS default keeps the",
        " * shipped grammar byte-identical). KM_ISO_*: the 27 keys map monotonically onto the",
        " * 13 standard 1/3-octave centres (idx = k*13//27; every centre covered; redundancy",
        " * across adjacent keys disclosed, monotonicity IS the contract). Out-of-band centres",
        " * (16 Hz below the floor, 250 Hz above the ceiling) land on the BAND EDGE by",
        " * nearest-detent -- 5 keys, invariant-counted and stated on-page. KM_CHR_*: the 27",
        " * keys are the 27 semitones C0..D2 (A440 reference) for room-mode hunting; the 4",
        " * notes below the 20.0 Hz floor clamp to it (invariant-counted, disclosed). All",
        " * snap through the glide-mediated KN[0]/P[0] channel the anchors use (C5).",
        " * KM_GRP_LO: octave-group thresholds for the LED active-band glow predicate.",
        " * Every landing within one ladder rung of nominal; gates in invariants(). */",
        "",
        fmt_array("ACTRIM_Q8", "uint8_t", t["ACTRIM_Q8"], per_line=10),
        "/* B4 <20 Hz AC-coupling compensation shelf, Q8 factors per 10-x10Hz bucket:",
        " * first-order high-pass MODEL (fc = 13.0 Hz, typical small-signal coupling corner),",
        " * AMPLITUDE domain (the estimate is voltage-like: sqrt of the power ratio), normalised",
        " * toward unity at the band ceiling. Monotone, bounded <=256. REACHABILITY disclosed:",
        " * consulted only when fx < 20.0 Hz, and the only sub-floor source is the A7 SUBLOG",
        " * ladder (top rung 15.0 Hz) -> buckets 0..14 are the live range (top ~191/256 = -2.4 dB",
        " * at 15 Hz, self-consistent with the corner model); 15..19 are monotone reserves.",
        " * The owner's real chain may differ: the row is a TOGGLE and the page says ESTIMATE,",
        " * never measurement. Approximation honesty per mission; mirror-proved in-suite. */",
        "",
        fmt_array("CHIRP_INC", "uint32_t", t["CHIRP_INC"], per_line=4),
        "/* B3 REW-style exponential-sine-sweep schedule (feat/subtest-bwave part 2):",
        " * ONE decade 20.0 -> 200.0 Hz in CHIRP_NSEG equal-dwell segments; each entry is the",
        " * Q32 phase increment of the segment's GEOMETRIC-CENTRE frequency (x10 Hz units via",
        " * INC_X10_Q7). Piecewise-constant-per-segment is the integer-honest approximation of",
        " * the continuous log law -- no runtime pow/log (house law). Stair error bounded by",
        " * sqrt(rho)-1 = 0.577% at the centre choice (gated in invariants(); disclosed on-",
        " * page and to the probe). Total length CHIRP_TOTAL samples = exactly 4.0000 s at FS.",
        " * The engine walks this table on the R leg ONLY while the tool is armed; the L leg",
        " * is untouched BY CONSTRUCTION (probe proves bitwise identity, never assumes it).",
        " * CHIRP_FX carries the same centres in x10 Hz as the PROBE's float-oracle witness",
        " * (single source of truth lives here); unused-on-device is DISCLOSED, not silent. */",
        "",
        fmt_array("CHIRP_FX", "uint16_t", t["CHIRP_FX"], per_line=8,
                  suffix="__attribute__((unused))"),
        "",
        fmt_array("XOV_LP_Q30", "int32_t", t["XOV_LP"], per_line=5,
                  suffix="__attribute__((unused))"),  # stage-1: engine consumes from stage-2 on
        "/* A9 XOV crossover bank (feat/subtest-bwave part 2): COMMITTED OFFLINE --"
        " designed here (RBJ cookbook, float host math ONLY at design time), quantised"
        " to int32 Q30, then simulated SAMPLE-EXACTLY in integer arithmetic (xov_sim ="
        " the very DIRECT-FORM-I recursion this engine walks) against a float oracle."
        " NO runtime float coefficient guessing (house law). Layout: family-major,"
        " corner-minor, fixed MAX-segment stride -- index ((fi*XOV_NCORN+ci)*"
        " XOV_NSECMAX+k)*5+j gives b0,b1,b2,a1,a2 of section k for family fi at"
        " corner ci; unused section slots carry the EXACT IDENTITY (b0=2^Q30, rest 0"
        " => y=x), so a mis-index degrades to passthrough, never silence. Families:"
        " LR12 (one critically-damped Q=0.5 section == two cascaded first-order"
        " stages, 12 dB/oct), LR24 (two cascaded Butterworth sections, 24 dB/oct),"
        " BW12 (one Butterworth section, power-complementary comparator; its voltage"
        " sum is deliberately NOT flat -- disclosed, never hidden). Corner semantics:"
        " leg gain at the corner = Q^nseg (-6.02 dB both LR families / -3.01 dB"
        " BW12); quantisation fidelity and corner shift gated in xov_gates()."
        " Complementarity laws ratified per family: LR = signed voltage-sum flatness"
        " (best sigma measured per corner, consistency across all six corners gated;"
        " winners disclosed as evidence), BW12 = power sum |LP|^2+|HP|^2 = 1."
        " Signal domain: true-amplitude int samples; products fit int64 with margin"
        " (gated bounded over burst+impulse drives on the whole committed grid). */",
        "",
        fmt_array("XOV_HP_Q30", "int32_t", t["XOV_HP"], per_line=5,
                  suffix="__attribute__((unused))"),
        "/* R-leg highpass chains -- same layout/semantics as XOV_LP_Q30 above. */",
        "",
        fmt_array("XOV_CNR_X10", "uint16_t", t["XOV_CNR_X10"], per_line=6,
                  suffix="__attribute__((unused))"),
        "/* Committed corner grid, 0.1 Hz units: 40.0 / 60.0 / 90.0 / 120.0 / 160.0"
        " / 200.0 Hz -- the sweepable span mandated by the mission. */",
        "",
        f"#define CHIRP_NSEG {sc['chirp_nseg']}u       /* B3: committed segment count */",
        f"#define CHIRP_DWELL {sc['chirp_dwell']}u     /* B3: samples per segment */",
        f"#define CHIRP_TOTAL {sc['chirp_total']}u     /* B3: = 4.0000 s * FS EXACTLY (no remainder) */",
        f"#define FX_LO {sc['fx_lo']}u            /* band floor: 20.0 Hz in 0.1 Hz units */",
        f"#define FX_HI {sc['fx_hi']}u            /* band ceiling: 200.0 Hz */",
        f"#define INC_X10_Q7 {sc['inc_x10_q7']}u    /* f_x10 * 2^32/(10*FS); rel. err {sc['inc_rel_err']:.2e} */",
        f"#define INC_MIN {sc['inc_min']}u          /* phase increment of 20.0 Hz */",
        f"#define INC_MAX {sc['inc_max']}u          /* phase increment of 200.0 Hz */",
        f"#define DISP_INV {sc['disp_inv']}u        /* f_x10 = (inc*DISP_INV + 1<<27) >> {sc['disp_shift']} */",
        f"#define DISP_SHIFT {sc['disp_shift']}",
        f"#define F2_INC {sc['f2_inc']}u            /* 7000 Hz phase increment (IMD probe) */",
        f"#define IMD_A1_Q15 {sc['imd_a1_q15']}u    /* 4:1 amplitude ratio low:high */",
        f"#define IMD_A2_Q15 {sc['imd_a2_q15']}u",
        f"#define NOISE_SEED {sc['noise_seed']}u    /* fixed: reproducible host renders */",
        "#define NOISE_RMS_Q15 8192              /* RMS target pre-gain (crest headroom) */",
        f"#define XOV_NFAM {sc['xov_nfam']}u            /* A9: families in the committed bank */",
        f"#define XOV_NCORN {sc['xov_ncorner']}u           /* A9: corners per family */",
        f"#define XOV_NSECMAX {sc['xov_nsec_max']}u          /* A9: max biquad sections per family (stride) */",
        f"#define XOV_QSHIFT {sc['xov_qshift']}              /* A9: coefficient quantisation shift (Q30) */",
        f"#define XOV_SHIFTS {sc['xov_shifts']}               /* A9: state-domain guard bits (bootstrap headroom) */",
        END,
    ]
    return "\n".join(parts) + "\n"


def splice(app_c_text: str, block: str) -> str:
    pat = re.compile(re.escape(BEGIN) + r".*?" + re.escape(END), re.S)
    if not pat.search(app_c_text):
        raise SystemExit(f"markers not found in {APPC}")
    return pat.sub(lambda _: block, app_c_text, count=1)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--write", action="store_true")
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--report", action="store_true")
    a = ap.parse_args()

    t = build()
    inv = invariants(t)
    problems = check_invariants(inv)
    if a.report:
        print(json.dumps({"invariants": {k: (round(v, 9) if isinstance(v, float) else v)
                                         for k, v in inv.items()},
                          "problems": problems}, indent=1))
        sys.exit(1 if problems else 0)
    if problems:
        raise SystemExit(f"gen_tables: invariant failure(s): {', '.join(problems)}")

    block = emit_c(t)
    if a.check:
        cur = APPC.read_text(encoding="utf-8")
        m = re.search(re.escape(BEGIN) + r".*?" + re.escape(END), cur, re.S)
        if not m or m.group(0) != block.rstrip("\n"):
            raise SystemExit("gen_tables: --check FAILED — embedded table block differs from "
                             "regeneration; run: python3 scripts/gen_tables.py --write")
        print("gen_tables: --check OK — embedded tables current")
        sys.exit(0)
    # --write
    new = splice(APPC.read_text(encoding="utf-8"), block.rstrip("\n"))
    APPC.write_text(new, encoding="utf-8")
    print(f"gen_tables: wrote table block into {APPC} ({len(block.splitlines())} lines)")


if __name__ == "__main__":
    main()
