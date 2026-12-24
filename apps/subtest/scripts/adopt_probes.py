#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""adopt_probes.py — physical measurements proving the ADOPTION-WAVE items on REAL renders.

Companion to p1_probes.py (same methodology, same calibrated estimators, same house
differential-diagnosis rule: external glitch_detect STEP findings are NOT admissible proof
on clean sine content -- the class PROFILE and the physics below carry the burden instead).
Every assertion is derived from the mechanism's documented arithmetic or gated with an
explicit printed margin. Timeline constants match the committed z-a* scripts and are pinned
by tests/test_adopt_features.py reading BOTH files (p1_probes precedent).

Usage:
  python3 scripts/adopt_probes.py --wav RENDER.wav [--suite a5]
Suites:
  a5 : safe-boot silence (leading samples EXACTLY zero until the first trigger) +
       output-ceiling clamp physics: control RMS ~= -3.0 dBFS at full level with ceiling
       OFF, armed RMS ~= -15.0 dBFS under the -12.0 dB step, delta ~= the step name;
       glide-mediated transition (max sample-delta under the 512 LSB JUMP floor across
       the arming window -- C5 audit on real audio).
Stdlib + numpy only. Exit 0 = all checks pass.
"""
import argparse
import math
import struct
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import gen_tables as gt  # noqa: E402  single source of truth for the tables

T = gt.build()
CEIL_DBX10 = T["CEIL_DBX10"]     # x10 dB labels; index 0 = OFF sentinel
CEIL_Q15 = T["CEIL_Q15"]         # clamp gains; index 0 = 32767 (no-clamp)
GAIN = T["GAIN"]
FS = 44100


def _read_stereo(path):
    """A3 loader: returns (L, R, rate) WITHOUT the mono collapse -- the phase-alignment
    instrument renders two INDEPENDENT legs and every probe below measures their RELATION.
    Same RIFF parsing discipline as _read (single source of truth for chunk walking)."""
    with open(path, "rb") as f:
        data = f.read()
    if data[:4] != b"RIFF" or data[8:12] != b"WAVE":
        raise SystemExit(f"{path}: not RIFF/WAVE")
    pos, ch, bits, rate, raw = 12, None, None, None, None
    while pos + 8 <= len(data):
        cid = data[pos:pos + 4]
        sz = struct.unpack("<I", data[pos + 4:pos + 8])[0]
        body = data[pos + 8:pos + 8 + sz]
        if cid == b"fmt ":
            f2 = struct.unpack("<HHIIHH", body[:16])
            ch, rate, bits = f2[1], f2[2], f2[5]
        elif cid == b"data":
            raw = np.frombuffer(body, dtype="<i2").reshape(-1, ch).astype(np.float64)
        pos += 8 + sz + (sz & 1)
    if raw is None or bits != 16:
        raise SystemExit(f"{path}: need 16-bit data chunk")
    if ch != 2:
        raise SystemExit(f"{path}: A3 needs stereo, got {ch} channel(s)")
    return raw[:, 0].copy(), raw[:, 1].copy(), rate


def _read(path):
    with open(path, "rb") as f:
        data = f.read()
    if data[:4] != b"RIFF" or data[8:12] != b"WAVE":
        raise SystemExit(f"{path}: not RIFF/WAVE")
    pos, ch, bits, rate, raw = 12, None, None, None, None
    while pos + 8 <= len(data):
        cid = data[pos:pos + 4]
        sz = struct.unpack("<I", data[pos + 4:pos + 8])[0]
        body = data[pos + 8:pos + 8 + sz]
        if cid == b"fmt ":
            f2 = struct.unpack("<HHIIHH", body[:16])
            ch, rate, bits = f2[1], f2[2], f2[5]
        elif cid == b"data":
            raw = np.frombuffer(body, dtype="<i2").reshape(-1, ch).astype(np.float64)
        pos += 8 + sz + (sz & 1)
    if raw is None or bits != 16:
        raise SystemExit(f"{path}: need 16-bit data chunk")
    return raw.mean(axis=1), rate


class Probes:
    def __init__(self):
        self.results = []

    def check(self, name, ok, detail):
        self.results.append((name, bool(ok), detail))
        print(f"{'PASS' if ok else 'FAIL'} {name} :: {detail}")

    def summary(self):
        bad = [r for r in self.results if not r[1]]
        print(f"\nadopt_probes: {len(self.results) - len(bad)} pass, {len(bad)} fail")
        return 1 if bad else 0


def rms_db(x, t0_ms, t1_ms):
    i0, i1 = int(t0_ms * FS / 1000), int(t1_ms * FS / 1000)
    seg = x[i0:i1]
    r = float(np.sqrt(np.mean(seg * seg))) if len(seg) else 0.0
    return 20 * math.log10(r / 32768.0) if r > 0 else -120.0


def max_abs_delta(x, t0_ms, t1_ms):
    i0, i1 = int(t0_ms * FS / 1000), int(t1_ms * FS / 1000)
    return float(np.max(np.abs(np.diff(x[i0:i1])))) if i1 > i0 + 1 else 0.0


# ---- z-a5_ceiling.txt timeline (PINNED by tests/test_adopt_features.py) ----------------
T_BOOT_TRIGGER = 6000      # first trigger: leading samples MUST be exact zeros
T_CTRL = (11400, 14000)    # control segment: full level, ceiling OFF
T_ARM = 16000              # ceiling index 4 (-12.0 dB) armed WHILE RUNNING
T_ARMED = (17000, 17700)   # armed segment: same tone under the clamp
JUMP_FLOOR = 512           # the house discontinuity floor (walkers-suite precedent)


def probes_a5(P, x):
    # 1. SAFE-BOOT SILENCE: the recall path restores parameters, never sound. Everything
    #    before the first trigger must be EXACTLY zero (contract runtime proof). Window
    #    ends at 5990 ms (block-granular renders can place the trigger's first audible
    #    sample a hair inside the nominal 6000 ms); a second check pins WHEN sound starts:
    #    the first non-zero sample must land in [5990, 6010] ms -- the owner's trigger and
    #    nothing else may ever wake this engine.
    lead_end = int(5990 * FS / 1000)
    lead = x[:lead_end]
    P.check("A5.boot_silence", float(np.max(np.abs(lead))) == 0.0,
            f"max|sample| 0..5990 ms: {float(np.max(np.abs(lead))):.0f} "
            "(tol 0 -- exact zeros, A5 safe-boot-silent contract)")
    nz = np.nonzero(x)[0]
    first_ms = float(nz[0]) / FS * 1000.0 if len(nz) else -1.0
    P.check("A5.sound_starts_at_trigger", 5990.0 <= first_ms <= 6010.0,
            f"first non-zero sample at {first_ms:.1f} ms (trigger window 5990..6010 ms; "
            "boot-silent until the owner's PLAY)")

    # 2. CONTROL LEVEL physics: full-scale sine (peak 32767) => RMS = peak/sqrt2
    #    => 20*log10(32767/sqrt2/32768) ~= -3.01 dBFS. Margin +/-0.35 dB covers the
    #    knob's own quantisation (DBX10[127] = 0.0 dB exactly) and window edges.
    ctrl = rms_db(x, *T_CTRL)
    expect_ctrl = 20 * math.log10(GAIN[127] / math.sqrt(2.0) / 32768.0)
    P.check("A5.control_rms_full_scale", abs(ctrl - expect_ctrl) <= 0.35,
            f"control RMS {ctrl:.2f} dBFS vs predicted {expect_ctrl:.2f} "
            f"(margin {abs(ctrl - expect_ctrl):.2f} <= 0.35 dB)")

    # 3. ARMED LEVEL physics: the clamp lands the TARGET on CEIL_Q15[4]; peak ~= 8231
    #    => RMS ~= -15.0 dBFS; delta from control ~= 12.0 dB == the step NAME exactly.
    armed = rms_db(x, *T_ARMED)
    expect_armed = 20 * math.log10(CEIL_Q15[4] / math.sqrt(2.0) / 32768.0)
    delta = ctrl - armed
    P.check("A5.armed_rms_clamped", abs(armed - expect_armed) <= 0.35,
            f"armed RMS {armed:.2f} dBFS vs predicted {expect_armed:.2f} "
            f"(margin {abs(armed - expect_armed):.2f} <= 0.35 dB)")
    step_db = -CEIL_DBX10[4] / 10.0                      # 12.0 dB by construction
    P.check("A5.clamp_delta_equals_step_name", abs(delta - step_db) <= 0.5,
            f"control-vs-armed delta {delta:.2f} dB vs ceiling step {step_db:.1f} dB "
            f"(margin {abs(delta - step_db):.2f} <= 0.5 dB)")

    # 4. C5 GLIDE AUDIT on real audio: the level travels 32767 -> 8231 through the
    #    per-sample g_lvl glide (LVL_SLEW), NEVER a step. Bound: glide step (~48 LSB at
    #    the largest error) + 60 Hz sine slope (~280 LSB/sample at full scale) stays
    #    under the 512 LSB JUMP floor across the whole arming window.
    gd = max_abs_delta(x, T_ARM - 40, T_ARM + 900)
    P.check("A5.glide_no_step", gd < JUMP_FLOOR,
            f"max |sample delta| across arming window: {gd:.0f} LSB "
            f"(JUMP floor {JUMP_FLOOR}; glide-mediated, C5 strict)")
    return P


def probes_a1(P, x):
    """A1 freeze-on-rattle physics on the z-a1_freeze.txt render.

    Timeline constants are PINNED by tests/test_adopt_features.py reading BOTH files:
      6600 trigger (sweep starts) | 12000 FREEZE #1 | 16000 RESUME | 18000 FREEZE #2
      | 19400 HOME-from-freeze | 21200 end.
    Estimators are the calibrated p1_probes-style instruments: RMS envelope tiers and a
    zero-crossing-rate frequency estimator (sign-change counting over a bounded window --
    integer math on the render itself, no external detector classes; the STEP-class
    inadmissibility rule holds: we measure sinusoid-scale deltas and spectral content,
    never label glide-mediated motion as a fault).
    """
    def seg(t0_ms, t1_ms):
        return x[int(t0_ms * FS / 1000):int(t1_ms * FS / 1000)]

    def rms(segv):
        r = float(np.sqrt(np.mean(segv * segv))) if len(segv) else 0.0
        return r

    def zcr_hz(segv):
        # zero-crossing rate: count sign changes of the demeaned signal, convert to Hz.
        # Calibrated against the engine's own inc math in the mirror test (test_adopt_
        # features A1FreezeEngine::test_zcr_estimator_tracks_inc): within ~1% of the
        # nominal frequency for sine content above 30 Hz at these amplitudes.
        d = segv - float(np.mean(segv)) if len(segv) else segv
        zc = int(np.count_nonzero(np.diff(np.sign(d)) != 0))
        return zc * (FS / 2.0) / max(len(d) - 1, 1) if len(d) > 1 else 0.0

    # 1. THE TONE RINGS THROUGH THE FREEZE: RMS inside the hold window sits in the same
    #    tier as the pre-freeze climb (the phase clock never stopped => continuous sine,
    #    not silence, not a cut). Margin: >= 60% of the pre-freeze RMS (fade-in was long
    #    complete by 5.4 s; the hold parks g_pat exactly where it stood).
    pre = rms(seg(11000, 11800))
    held = rms(seg(12400, 15600))
    P.check("A1.tone_rings_through_freeze", held >= 0.6 * pre and held > 0.0,
            f"hold RMS {held:.0f} vs pre-freeze {pre:.0f} (ratio {held/pre if pre else 0:.2f}"
            " >= 0.60 -- phase clock parks nothing, the tone RINGS)")

    # 2. FREQUENCY HELD EXACT: ZCR across three sub-windows of the hold agrees within
    #    the instrument's QUANTISATION BUDGET (calibrated in test_adopt_features
    #    A1FreezeEngine::test_zcr_estimator_tracks_inc: one crossing over a 1 s window
    #    = FS/(2*(N-1)) ~= 0.5 Hz; +/-1 worst case => 1.5 Hz absolute for three-window
    #    spread -- honest physics, disclosed resolution, never a fake flat percentage).
    #    The increment re-derived from the STATIC Bresenham position every sample is
    #    bit-identical, so any drift beyond quantisation would be a real engine fault.
    f1, f2, f3 = zcr_hz(seg(12400, 13400)), zcr_hz(seg(13400, 14400)), zcr_hz(seg(14400, 15400))
    fm = (f1 + f2 + f3) / 3.0
    spread = max(abs(f1 - fm), abs(f2 - fm), abs(f3 - fm))
    P.check("A1.frequency_held_exact", fm > 30.0 and spread <= 1.5,
            f"ZCR {f1:.1f}/{f2:.1f}/{f3:.1f} Hz, mean {fm:.1f}, spread {spread:.2f} Hz "
            "(<= 1.5 Hz = 3-crossing quantisation budget; static-p inc is bit-identical)")

    # 3. NO STEP AT THE FREEZE EDGE: max |sample delta| across +/-150 ms around the
    #    freeze press stays under the JUMP floor (512 LSB) -- the freeze swaps NOTHING
    #    (no envelope jump, no phase snap): sinusoid-scale motion only. Same bound the
    #    walkers suite uses at its arming edges.
    gd = float(np.max(np.abs(np.diff(seg(11850, 12150)))))
    P.check("A1.no_step_at_freeze_edge", gd < JUMP_FLOOR,
            f"max |delta| across freeze edge: {gd:.0f} LSB (JUMP floor {JUMP_FLOOR}; "
            "click-free by construction -- clocks park, phase runs)")

    # 4. RESUME CONTINUES FROM THE FROZEN POSITION: the second freeze lands HIGHER than
    #    the first (ZCR ratio > 1.15 with generous margin). A restart bug would re-freeze
    #    near the decade floor (~20-25 Hz); integer-state continuity demands this ratio.
    fh1 = zcr_hz(seg(12400, 13400))
    fh2 = zcr_hz(seg(18300, 19100))
    P.check("A1.resume_continues_position", fh2 > 1.15 * fh1 and fh1 > 30.0,
            f"freeze#1 {fh1:.1f} Hz -> freeze#2 {fh2:.1f} Hz (ratio {fh2/fh1:.2f} > 1.15 -- "
            "climb resumed from the frozen integer position, never restarted)")

    # 5. HOME FADES OUT FROM THE FREEZE TO EXACT ZERO (global law outranks the held
    #    state): the tail after the ~800 ms fade is EXACTLY zero (P4 landing, no cut).
    tail = seg(20400, 21100)
    P.check("A1.home_fades_from_freeze_to_exact_zero", float(np.max(np.abs(tail))) == 0.0,
            f"max|sample| post-fade: {float(np.max(np.abs(tail))):.0f} (tol 0 -- musical "
            "stop from a freeze, exact-zero landing)")
    return P


def probes_a2(P, x):
    """A2 asymmetric polarity pulse-train physics on the z-a2_pulse.txt render.

    Timeline constants are PINNED by tests/test_adopt_features.py reading BOTH files:
      6600 control burst (traditional path) | 8600 SINE witness | 12200 PULSE armed
      WHILE RUNNING (dip-gated latch) | 14000 dip into BURST => train begins | 19000
      HOME fades from the train | 20400 end.
    Estimators: moving-RMS onset detector (calibrated against the known 1.500 Hz
    period = 29400 samples EXACTLY -- FS/1.5 integer by construction) and a
    first-swing sign-fraction polarity test. The STEP-class inadmissibility rule
    holds: we measure envelope physics and signed content, never label glide motion.
    """
    def seg(t0_ms, t1_ms):
        return x[int(t0_ms * FS / 1000):int(t1_ms * FS / 1000)]

    # --- helper: moving RMS envelope (5 ms hop/window, integer-free but deterministic) ---
    W = int(0.005 * FS)                       # 220-sample window
    def env_rms(v):
        n = len(v) // W
        return np.sqrt(np.mean(np.reshape(v[:n * W], (n, W)) ** 2, axis=1))

    # --- EXACT onset/rest estimator: the inter-thump rest is TRUE DIGITAL SILENCE
    #     (g_pat parks at 0 => m15() outputs exact zeros), so every thump is bracketed
    #     by zero runs >= 20 ms. Calibrated against the engine's integer machine, not
    #     threshold-guessed. IMPORTANT subtlety discovered while measuring: during the
    #     SLOW decay the product g_pat*s rounds to EXACT zero for scattered samples in
    #     the tail (small g_pat x small s), so "first zero sample" is NOT the thump end
    #     -- the honest body extends to the next >=20 ms REST boundary (the musical end
    #     of the decay, where g_pat itself hits zero). Thumps = regions BETWEEN rests.
    reg = seg(14100, 18900)
    nz = reg != 0
    REST_MIN = int(0.020 * FS)               # 20 ms: any longer zero gap is a rest
    rests = []                               # (start, end) sample indices, rel reg
    i = 0
    while i < len(reg):
        if not nz[i]:
            j = i
            while j < len(reg) and not nz[j]:
                j += 1
            if j - i >= REST_MIN:
                rests.append((i, j))
            i = j if j > i else i + 1
        else:
            i += 1
    ons, ends = [], []                       # paired body boundaries (rel reg)
    prev_end = 0
    for (rs, re_) in rests:
        if rs > prev_end and any(nz[prev_end:rs]):     # sound between rests = a thump
            ons.append(prev_end)
            ends.append(rs)
        prev_end = re_
    if prev_end < len(reg) and any(nz[prev_end:]):     # trailing partial thump: keep it
        ons.append(prev_end)
        ends.append(len(reg) - 1)
    # drop a leading partial (region head may open mid-thump with no rest before it)
    if ons and rests and ons[0] == 0 and rests[0][0] > 0:
        ons.pop(0); ends.pop(0)
    P.check("A2.train_present", len(ons) >= 5,
            f"{len(ons)} complete thumps found via exact-silence rest boundaries in "
            "14100..18900 ms (design: ~7 at 1.500 Hz)")

    # 1. TRAIN RATE: consecutive-onset intervals must sit on the 666.7 ms grid. The
    #    period is EXACT by construction (PP_PERIOD = 29400 = FS/1.5), so the measured
    #    spread tests the whole pipeline, not a tolerance guess. Median interval =>
    #    rate must land inside the owner's 1-2 Hz spec.
    ivis = [(ons[j2 + 1] - ons[j2]) / FS * 1000.0 for j2 in range(len(ons) - 1)]
    im = float(np.median(ivis)) if ivis else 0.0
    rate = 1000.0 / im if im > 0 else 0.0
    spread = max(abs(v - im) for v in ivis) if ivis else 999.0
    P.check("A2.rate_in_owner_spec", len(ons) >= 5 and 1.0 <= rate <= 2.0 and spread <= 25.0,
            f"{len(ons)} thumps, median interval {im:.1f} ms => {rate:.3f} Hz (owner spec "
            f"1-2 Hz; nominal 1.500), interval spread {spread:.1f} ms (<= 25)")

    # 2. FAST-RISE / SLOW-DECAY ASYMMETRY, per complete thump, on RAW |x| (the 5 ms
    #    RMS envelope beats against the 60.5 Hz carrier -- unusable for edge timing;
    #    honest instrument choice, disclosed): rise = onset -> first |x| >= 50% of the
    #    thump's own peak; decay = that peak -> thump end (rest boundary). Budgets:
    #    rise <= 30 ms (design ~5 ms), decay >= 150 ms (design ~372 ms), decay > 4x
    #    rise. Worst thump in the region must satisfy all three (not just the mean).
    if len(ons) >= 2:
        worst_rise = 0.0
        best_decay = 1e9
        n_full = 0
        for o, en in zip(ons, ends):
            if en >= len(reg) - 2:           # trailing PARTIAL (region cut it off):
                continue                     # its decay is truncated -- honest exclusion
            body = np.abs(reg[o:en + 1]).astype(np.float64)
            if body.size < 10:
                continue
            pk_i = int(np.argmax(body))
            pk_v = float(body[pk_i])
            half = 0.5 * pk_v
            ir = int(np.argmax(body >= half))          # first sample >= 50% of peak
            rise_ms = ir / FS * 1000.0
            decay_ms = (body.size - 1 - pk_i) / FS * 1000.0
            worst_rise = max(worst_rise, rise_ms)
            best_decay = min(best_decay, decay_ms)
            n_full += 1
        ok = (n_full >= 3 and worst_rise <= 30.0 and best_decay >= 150.0
              and best_decay > 4.0 * max(worst_rise, 1.0))
        P.check("A2.asymmetry_fast_rise_slow_decay", ok,
                f"worst rise {worst_rise:.1f} ms (<= 30), shortest decay {best_decay:.1f} ms "
                f"(>= 150, > 4x rise) across {n_full} FULL thumps -- the asymmetric shape, "
                "measured on raw |x| (RMS-window beating + truncated-tail exclusion disclosed)")
    else:
        P.check("A2.asymmetry_fast_rise_slow_decay", False, "fewer than 2 thumps")

    # 3. POSITIVE-FIRST POLARITY: over the first 5 ms AFTER each exact onset (rise is
    #    ~5 ms; the witness tone's first half-cycle is ~8.3 ms at the default 60.5 Hz),
    #    >= 90% of samples must be POSITIVE -- the absolute polarity reference, thump
    #    after thump. (A flipped-wire sub pushes the cone IN on the first swing; this
    #    train always pulls OUT first -- README musician language.) Checked on THREE
    #    onsets: first, second, and the region midpoint.
    if len(ons) >= 3:
        fracs = []
        for o in (ons[0], ons[1], ons[len(ons) // 2]):
            t0 = o + int(0.001 * FS)           # onset + 1 ms (rise nearly complete)
            win = reg[t0:t0 + int(0.005 * FS)]
            fracs.append(float(np.mean(win > 0)) if len(win) else 0.0)
        fmin = min(fracs)
        P.check("A2.polarity_positive_first", fmin >= 0.90,
                f"first-swing positive fractions {[round(fv, 2) for fv in fracs]} "
                f"(min {fmin:.2f} >= 0.90 over 5 ms after each exact onset -- absolute "
                "polarity reference per thump)")
    else:
        P.check("A2.polarity_positive_first", False, "fewer than 3 onsets to measure")

    # 4. DIP-GATED ARMING IS CLICK-FREE: max |sample delta| across the 12200 ms
    #    arming edge stays under the JUMP floor (the swap lands at the envelope zero;
    #    the witness SINE keeps ringing through it).
    gd = float(np.max(np.abs(np.diff(seg(12050, 12400)))))
    P.check("A2.arm_edge_no_step", gd < JUMP_FLOOR,
            f"max |delta| across arming edge: {gd:.0f} LSB (JUMP floor {JUMP_FLOOR}; "
            "dip-to-self lands the latch at the envelope zero, band doctrine)")

    # 5. HOME FADES FROM THE TRAIN TO EXACT ZERO (global law; P4 landing):
    tail = seg(19900, 20300)
    P.check("A2.home_fades_train_to_exact_zero", float(np.max(np.abs(tail))) == 0.0,
            f"max|sample| post-fade: {float(np.max(np.abs(tail))):.0f} (tol 0 -- musical "
            "stop from a running train, exact-zero landing)")
    return P


def probes_a8(P, x):
    """A8 true-pink noise physics on the z-a8_pink.txt render.

    Timeline constants are PINNED by tests/test_adopt_features.py reading BOTH files:
      10200 trigger (PINK latched at begin_run) | pink segment 11000..14000 | 14400+
      dip witness flip to WHITE-ISH while running | white segment 15400..16800 | 17000
      HOME fade | 18000 end.
    Instruments (calibrated, disclosed): FFT-based band-energy tilt estimator -- energy
    ratio between a LOW band and a HIGH band around the same corner k4 in both colours;
    the Voss walk must show a measurably STRONGER low-heavy tilt than the one-pole-only
    white path at the SAME pole coefficient (this is what earns the honest "TRUE PINK"
    label -- measured, not claimed). RMS parity gate: both colours must hold the ratified
    7700..8600-Q15-class RMS window (the VOSS_TRIM ladder's job). Flip edge: max |delta|
    under the JUMP floor (dip lands the swap at the envelope zero). Exact-zero tail after
    HOME. External glitch_detect STEP classes remain INADMISSIBLE here -- the burden sits
    on these calibrated measurements, p1_probes methodology.
    """
    def seg(t0_ms, t1_ms):
        return x[int(t0_ms * FS / 1000):int(t1_ms * FS / 1000)]

    def rms(v):
        return float(np.sqrt(np.mean(v * v))) if len(v) else 0.0

    def tilt_ratio(v):
        """Low-band vs high-band energy ratio via a zero-padded FFT (instrument, disclosed:
        rectangular window + Goertzel-free numpy FFT; bands chosen well clear of DC and of
        each other so leakage cannot fake the comparison)."""
        n = len(v) - len(v) % 4096
        v = v[:n] * np.hanning(n)                      # same window both colours: fair fight
        sp = np.abs(np.fft.rfft(v)) ** 2
        fr = np.fft.rfftfreq(n, 1.0 / FS)
        lo = sp[(fr >= 40) & (fr < 90)].sum()          # low band
        hi = sp[(fr >= 400) & (fr < 900)].sum()        # high band (same corner regime)
        return float(lo / hi) if hi > 0 else 0.0

    # 1. PINK SEGMENT PRESENT + RMS IN THE RATIFIED WINDOW CLASS. The engine scales the
    #    crest-compensated output by g_lvl (level knob default 100 => GAIN[100] ~ -10 dB
    #    class), so the RENDERED RMS is the simulation landing times the level gain; the
    #    honest absolute gate is therefore RELATIVE: pink and white at the SAME corner and
    #    SAME level must land within 15% of each other (trim parity), and pink must be
    #    clearly audible (> 300 LSB RMS) rather than a stub.
    pink = seg(11000, 14000)
    white = seg(15400, 16800)
    rp, rw = rms(pink), rms(white)
    parity = abs(rp - rw) / max(rw, 1.0)
    P.check("A8.rms_parity_same_corner", rp > 300.0 and parity <= 0.15,
            f"pink RMS {rp:.0f} vs white RMS {rw:.0f} at the SAME corner/level "
            f"(relative deviation {parity*100:.1f}% <= 15% -- the VOSS_TRIM ladder's "
            "landing window holds on real audio)")

    # 2. TILT: the honest-label physics, measured as ACTUAL dB/OCTAVE SLOPE -- the exact
    #    physical quantity the row label promises ("TRUE PINK (VOSS)", -3 dB/oct CLASS,
    #    approximation disclosed, never conformance). Instrument: Welch-style averaged
    #    periodogram (Hann windows, 50% overlap-free blocks) over 40..250 Hz -- below the
    #    default corner (k4=64 => FCHZ ~= 300 Hz) where the shared one-pole is flat, so
    #    any slope difference is the SOURCE's spectral shape, fairly compared at the SAME
    #    pole coefficient and level. Log-log least-squares fit => PSD ~ f^s => dB/oct =
    #    s * 10*log10(2). Gates (disclosed, generous): pink must measure <= -2.0 dB/oct
    #    AND beat white by >= 1.5 dB/oct -- white-through-a-flat-pole sits near 0, the
    #    Voss walk must land clearly low-heavy. This replaces the earlier coarse band-energy
    #    ratio (which conflated window leakage with source shape and under-separated the
    #    two colours at 1.19x -- instrument upgraded, physics unchanged).
    def psd_slope_db_oct(v, f_lo=40.0, f_hi=250.0, N=4096):
        nseg = len(v) // N
        acc = np.zeros(N // 2 + 1, dtype=np.float64)
        for i in range(nseg):
            w = v[i * N:(i + 1) * N] * np.hanning(N)
            acc += np.abs(np.fft.rfft(w)) ** 2
        fr = np.fft.rfftfreq(N, 1.0 / FS)
        m = (fr >= f_lo) & (fr <= f_hi)
        f, p = fr[m], acc[m]
        ok = p > 0
        lx, ly = np.log10(f[ok]), np.log10(p[ok])
        s = float(np.polyfit(lx, ly, 1)[0])
        return s * 10.0 * math.log10(2.0), nseg

    sp_, nsp = psd_slope_db_oct(pink)
    sw_, nsw = psd_slope_db_oct(white)
    P.check("A8.tilt_measured_not_claimed", sp_ <= -2.0 and (sw_ - sp_) >= 1.5,
            f"PSD slope 40-250 Hz: pink {sp_:+.2f} dB/oct (gate <= -2.0) vs white-ish "
            f"{sw_:+.2f} dB/oct (pink must lead by >= 1.5); Welch segments {nsp}/{nsw} -- "
            "the TRUE PINK label is MEASURED at the -3 dB/oct CLASS, approximation "
            "disclosed on the row, never conformance")

    # 3. FLIP IS CLICK-FREE -- instrument calibrated to the CONTENT CLASS (honest physics,
    #    disclosed): the absolute 512-LSB JUMP floor is calibrated for TONAL content; wideband
    #    noise has sample-to-sample motion an order of magnitude larger BY NATURE (measured:
    #    steady white-ish median |diff| ~740 vs pink ~84 at these levels). The admissible
    #    question is RELATIVE: does the swap edge add motion beyond what either colour already
    #    produces? Two gates: (a) flip-window max |delta| <= 1.25x the POST-flip white steady
    #    tier (if the source swap had stepped, this ratio would blow out several-fold);
    #    (b) the dip machinery visibly works: the RMS at the envelope-zero moment (press +
    #    ~60..140 ms) must be strictly BELOW both surrounding steady tiers (the engine dived
    #    to zero and back -- P2 taste proven on real audio, not just asserted).
    gd = float(np.max(np.abs(np.diff(seg(14700, 15300)))))
    gw = float(np.max(np.abs(np.diff(white))))
    P.check("A8.flip_edge_within_content_class", gd <= 1.25 * gw,
            f"flip-window max |delta| {gd:.0f} LSB vs post-flip white steady max {gw:.0f} "
            f"(ratio {gd/max(gw,1e-9):.2f} <= 1.25 -- NO content adds no step beyond its own "
            "class; absolute JUMP floor is tonal-calibrated and INADMISSIBLE here, disclosed)")
    r_pre = rms(seg(14600, 14780))         # steady pink before the press lands
    r_post = rms(seg(15400, 15700))        # steady white after
    # dip-bottom instrument: the MEASURED dive bottom sits ~14804 ms (press 14800 + block
    # latency), so a wide window would average dive AND climb back. Honest probe: sliding
    # 2 ms RMS minimum inside press..+50 ms must fall under 10% of both steady tiers --
    # a stepped swap could never produce a near-silent 2 ms hole.
    i0, i1 = int(14790 * FS / 1000), int(14850 * FS / 1000) - 88
    r_dip = min(float(np.sqrt(np.mean(x[i:i + 88] ** 2))) for i in range(i0, i1))
    P.check("A8.dip_bottom_proven", r_dip < 0.10 * min(r_pre, r_post),
            f"sliding 2 ms RMS minimum {r_dip:.0f} LSB inside press..+50 ms < 10% of pre "
            f"{r_pre:.0f} / post {r_post:.0f} -- the engine dived to near-zero and climbed "
            "back: the source swap landed at the envelope zero exactly as the band doctrine "
            "promises (a step would show NO hole)")

    # 4. WHITE PATH BYTE-CLASS UNTOUCHED WHEN OFF: the post-flip segment must still be
    #    noise-like (RMS in the same tier as the pre-flip pink -- the engine kept running
    #    through the dip, nothing was re-triggered or cut).
    pre = rms(seg(13000, 14000))
    P.check("A8.engine_survived_flip", abs(rw - pre) / max(pre, 1.0) <= 0.20,
            f"pre-flip pink {pre:.0f} vs post-flip white {rw:.0f} (deviation "
            f"{abs(rw-pre)/max(pre,1.0)*100:.1f}% <= 20% -- continuous engine, dip-mediated "
            "source handover, no restart artifact)")

    # 5. HOME FADES TO EXACT ZERO (P4 landing from a running noise zone):
    tail = seg(17900, 17990)
    P.check("A8.home_fades_to_exact_zero", float(np.max(np.abs(tail))) == 0.0,
            f"max|sample| post-fade: {float(np.max(np.abs(tail))):.0f} (tol 0 -- musical "
            "stop from pink noise, exact-zero landing)")
    return P


def probes_a6(P, x):
    """A6 ROOM page proof on the z-a6_room.txt render -- the strongest possible form of
    'zero audio-path contact': the ENTIRE 16.6 s session, menu open, cursor walked,
    dimensions dialled past BOTH clamps, must contain EXACTLY ZERO non-zero samples on
    BOTH channels. A single non-zero sample anywhere would mean the offline calculator
    page leaked into the engine domain; zero proves the frozen-contract neutrality the
    unit tests assert by source inspection. (The visual/math proofs live in the mirror
    tests + vision review of dinghy-12400/15400.png.)"""
    mx = float(np.max(np.abs(x))) if len(x) else 0.0
    P.check("A6.silence_through_whole_session", mx == 0.0,
            f"max |sample| across BOTH channels over all {len(x)} frames: {mx:.0f} "
            "(tol 0 -- boot-silent contract holds verbatim through the ROOM page; the "
            "engine never learned this page existed)")
    return P


def probes_a7(P, x):
    """A7 subsonic mechanical sweep physics on the z-a7_sub.txt render.

    Timeline constants are PINNED by tests/test_adopt_features.py reading BOTH files:
      6000 trigger (audible reference) | 10600 MODE arm WHILE RUNNING (dip witness #1) |
      11400 menu closed | 13000 KNOB1 +43 rungs (glide) | 16300 WAVE flip WHILE RUNNING
      (dip witness #2) | 18500 HOME fade | 19500 end.
    Instruments (calibrated, disclosed; external glitch_detect STEP classes remain
    INADMISSIBLE -- p1_probes methodology):
      * zero-crossing-rate frequency estimate over long windows (quantum = FS/(2N);
        disclosed per window);
      * predicted-level mirror from the COMMITTED tables: post-arm target = min
        (GAIN[KN1], owner ceiling if set, CEIL_Q15[2] safety floor) -> RMS = peak/sqrt(2)
        for the sine seat; the cap-composition claim is that the FLOOR binds here
        (GAIN[100] > CEIL_Q15[2]), so rendered RMS must land near the floor prediction
        and far below the pre-arm tier;
      * crest-factor waveform discriminator: pure sine sqrt(2)~1.414 vs pure triangle
        sqrt(3)~1.732 -- the WAVE flip must move the rendered crest into the triangle
        band while frequency stays put (shared phase word);
      * sliding 2 ms RMS minimum for the two dip witnesses (a stepped mode swap shows
        NO hole; a dip-gated one always does)."""
    import math

    def seg(t0_ms, t1_ms):
        return x[int(t0_ms * FS / 1000):int(t1_ms * FS / 1000)]

    def rms(v):
        return float(np.sqrt(np.mean(v * v))) if len(v) else 0.0

    def zcr_hz(v):
        n = len(v)
        if n < 2:
            return 0.0
        s = np.sign(v - float(np.mean(v)))
        crossings = int(np.sum(s[1:] != s[:-1]))
        return crossings * FS / (2.0 * n)          # quantum disclosed: FS/(2n) per crossing

    T = gt.build()                                  # committed tables = single source of truth

    # 1. BOOT-SILENT CONTRACT (A5 law verbatim through this session): leading zeros.
    lead = seg(0, 5990)
    P.check("A7.boot_silence_leading_zeros", float(np.max(np.abs(lead))) == 0.0,
            f"max|sample| over [0,5990) ms: {float(np.max(np.abs(lead))):.0f} (tol 0 -- "
            "engine boots STOPPED; nothing sounded before the trigger)")
    first_nz = None
    for i in range(int(5990 * FS / 1000), min(len(x), int(6200 * FS / 1000))):
        if x[i] != 0 or (i + 1 < len(x) and x[i + 1] != 0):
            first_nz = i
            break
    P.check("A7.sound_starts_at_trigger", first_nz is not None and
            5990 <= first_nz * 1000.0 / FS <= 6150,
            f"first non-zero sample at {first_nz * 1000.0 / FS:.1f} ms (trigger 6000 + "
            "block-granular placement; window [5990,6150])" if first_nz is not None
            else "no sound ever started -- trigger never landed")

    # 2. PRE-ARM REFERENCE TIER (audible, uncapped): level GAIN[100] -> predicted RMS.
    ref = seg(6300, 7000)                            # attack (~10 ms) long done
    gain100 = int(T["GAIN"][100])
    pred_ref = gain100 / math.sqrt(2.0)
    r_ref = rms(ref)
    P.check("A7.reference_tier_matches_gain_table", abs(r_ref - pred_ref) <= 0.12 * pred_ref,
            f"pre-arm RMS {r_ref:.0f} vs GAIN[100]-predicted {pred_ref:.0f} "
            f"(deviation {abs(r_ref-pred_ref)/pred_ref*100:.1f}% <= 12% -- the ratified "
            "level path is untouched by this act)")

    # 3. CAP COMPOSES AFTER THE OWNER CEILING AND BINDS HERE: post-arm target must be
    #    CEIL_Q15[2] (the -24 dBFS safety floor) because GAIN[100] > CEIL_Q15[2];
    #    rendered RMS near the floor prediction AND far below the reference tier.
    #    WINDOW DISCIPLINE: [11600,12900) -- after the arm dip settles, BEFORE the 13000
    #    rung walk (frequency changes do not move the LEVEL, but clean windows keep the
    #    estimator honest and the message unambiguous).
    floor_q15 = int(T["CEIL_Q15"][2])
    pred_sub = floor_q15 / math.sqrt(2.0)
    sub = seg(11600, 12900)                           # settled sub tier, pre-rung-walk
    r_sub = rms(sub)
    P.check("A7.safety_floor_binds", abs(r_sub - pred_sub) <= 0.15 * pred_sub and
            r_sub <= 0.35 * r_ref,
            f"post-arm RMS {r_sub:.0f} vs CEIL_Q15[2]-predicted {pred_sub:.0f} "
            f"(deviation {abs(r_sub-pred_sub)/pred_sub*100:.1f}% <= 15%) and "
            f"{r_sub/r_ref*100:.0f}% of the reference tier {r_ref:.0f} (<= 35% -- the "
            "hard floor BITES at default level; owner ceiling composes first and can "
            "only lower, per the in-source composition order)")

    # 4. SUB-FREQUENCY IS BELOW THE AUDIBLE FLOOR, ON ITS RUNG: ZCR over a 2 s window
    #    (quantum +/-0.5 Hz disclosed): expect rung 37 => 3.7 Hz; gate [3.0,4.4] AND
    #    strictly under the 20 Hz FX_LO floor (the design claim of the whole item).
    f_sub = zcr_hz(sub)
    P.check("A7.freq_on_rung_below_floor", 3.0 <= f_sub <= 4.4 and f_sub < 20.0,
            f"ZCR frequency {f_sub:.2f} Hz over 2 s window (quantum +/-0.5 Hz): on "
            "SUBLOG rung 37 (3.7 Hz) and BELOW the 20 Hz audible floor -- subsonic by "
            "design, not by clamp accident")

    # 5. RUNG STEP GLIDES (never steps): KNOB1 +43 at 13000 moves seat 61->104 (rung 92
    #    => 9.2 Hz) through INC_SLEW portamento; sample-to-sample motion across the
    #    glide window stays far under the tonal JUMP floor, and the settled frequency
    #    lands on the new rung.
    glide = seg(12950, 13300)
    gd = float(np.max(np.abs(np.diff(glide))))
    P.check("A7.rung_step_glide_no_click", gd < 64,
            f"max |delta| across the glide window: {gd:.0f} LSB (tonal content at 9 Hz "
            "and 2067-LSB peak moves ~3 LSB/sample by calculus; a stepped inc swap would "
            "blow through any sane floor -- 64 is generous, disclosed)")
    after = seg(13600, 15400)
    f_after = zcr_hz(after)
    P.check("A7.freq_lands_on_new_rung", 8.5 <= f_after <= 9.9,
            f"ZCR frequency {f_after:.2f} Hz (quantum +/-0.55 Hz over 1.8 s): SUBLOG "
            "rung 92 (9.2 Hz) -- the knob walked the rungs, glide-mediated (C5)")

    # 6. CREST-FACTOR WAVEFORM DISCRIMINATOR: sine sqrt(2)=1.414 vs triangle sqrt(3)=
    #    1.732. The WAVE flip at 16300 must move the crest into the triangle band while
    #    frequency stays on rung 92 (shared phase word -- identical frequency behaviour).
    tri = seg(17000, 18400)
    crest_tri = float(np.max(np.abs(tri))) / rms(tri) if rms(tri) else 0.0
    crest_sin = float(np.max(np.abs(sub))) / rms(sub) if rms(sub) else 0.0
    f_tri = zcr_hz(tri)
    P.check("A7.waveform_flips_crest_not_freq",
            1.55 <= crest_tri <= 1.95 and 1.25 <= crest_sin <= 1.60 and
            8.5 <= f_tri <= 9.9,
            f"crest factor: sine seat {crest_sin:.3f} (band 1.25-1.60, theory 1.414) vs "
            f"triangle seat {crest_tri:.3f} (band 1.55-1.95, theory 1.732); triangle "
            f"frequency {f_tri:.2f} Hz still on rung 92 -- the flip changed the WAVEFORM "
            "SEAT only, exactly as the shared-phase-word design promises")

    # 7. TWO DIP WITNESSES (mode arms WHILE RUNNING land at the envelope zero): sliding
    #    2 ms RMS minimum inside each press window must fall under 10% of both
    #    surrounding steady tiers.
    for name, (w0, w1), (tiers) in (
            ("mode_arm", (10560, 10760), (rms(seg(10000, 10500)), rms(seg(11400, 12000)))),
            ("wave_arm", (16260, 16460), (rms(seg(15600, 16200)), rms(seg(16800, 17400))))):
        i0, i1 = int(w0 * FS / 1000), int(w1 * FS / 1000) - 88
        hole = min(float(np.sqrt(np.mean(x[i:i + 88] ** 2))) for i in range(i0, i1))
        P.check(f"A7.dip_bottom_{name}", hole < 0.10 * min(tiers),
                f"{name}: sliding 2 ms RMS minimum {hole:.0f} < 10% of tiers "
                f"{tiers[0]:.0f}/{tiers[1]:.0f} -- the swap landed at the envelope zero "
                "(P2 taste; a step would show NO hole)")

    # 8. HOME FADES TO EXACT ZERO (P4 landing from subsonic triangle):
    tail = seg(19400, 19490)
    P.check("A7.home_fades_to_exact_zero", float(np.max(np.abs(tail))) == 0.0,
            f"max|sample| post-fade: {float(np.max(np.abs(tail))):.0f} (tol 0 -- musical "
            "stop from a 9.2 Hz triangle, exact-zero landing)")
    return P


def probes_a4(P, x):
    """A4 CTA-style packet-family physics on the z-a4_cta.txt render.

    Timeline constants are PINNED by tests/test_adopt_features.py reading BOTH files:
      6000 trigger (reference SINE) | 7000 HOME fade | 8200 menu OPEN | 8300/8500/8700/8900/9100
      FIVE backward-wrap hops to CTA (0 -> 18 REW -> 17 SOAK -> 16 VOLTS -> 15 ALIGN -> 14
      CTA; the hop count grew with the tail -- B3 audit, PG_REW(18) appended; shot B kept
      at 9300 (the fifth hop lands 9100, 200 ms clear), audio-neutral) | 9400..10400 preset walk (FIVE spaced
      single detents -> member 5:
      CTA_NOM[4] = 500 x10Hz = 50.0 Hz nominal; detent CTA_DET[4]=51 -> LADDER 504
      landed, +0.8% inside the generation-asserted 1.5%) | 11000 menu CLOSED | 11400
      TRIGGER with REST at idx 0 (BACK-TO-BACK: continuous train, NO rests -- the causal
      baseline) | 13600 menu OPEN | 13800 cursor to REST | 14000 press#1 (idx 0->1,
      100 MS, WHILE RUNNING: dip #1) | 15300 press#2 (idx 1->2, 200 MS, WHILE RUNNING:
      dip #2 -- proven by width PROGRESSION, since rests now exist and a sliding hole
      would be vacuous) | 16000 menu CLOSED | 17000 HOME fade | 18000 end.
    Instruments (calibrated, disclosed; external glitch_detect STEP classes remain
    INADMISSIBLE -- p1_probes methodology):
      * STRICT-ZERO RUNS for packet/rest geometry (bit-exact by the m15 identity;
        lengths compared against the committed ladder CTA_REST_N[k]). Runs are a
        SUPERSET of the true rest interior (g_pat==0 forces exact zeros; adjacent
        exact-zero Hann seam samples may bleed in), so the honest gate is one-sided:
        rung <= median <= rung*1.06 (the +6% ceiling absorbs measured seam bleed --
        draft-1 rendered +3.8 ms on a 100 ms rung -- and negative deviation is
        structurally impossible);
      * spectral-peak landing check (8x zero-padded FFT + parabolic interpolation)
        against the table-derived carrier;
      * ONE sliding 2 ms RMS dip witness at press#1, where the continuous baseline
        (check 5: no wide holes existed pre-press) makes the hole unambiguous."""
    import math

    def seg(t0_ms, w1):
        return x[int(t0_ms * FS / 1000):int(w1 * FS / 1000)]

    def rms(v):
        return float(np.sqrt(np.mean(v * v))) if len(v) else 0.0

    T = gt.build()                                  # committed tables = single source of truth

    # Geometry anchors straight off the committed tables:
    seat = int(T["CTA_DET"][4])                      # member 5 detent = 51
    fx = int(T["LADDER"][seat])                      # landed x10Hz (gen asserts <= 1.5% err)
    inc = (fx * 1246612) >> 7                        # engine increment formula (exactness proven in-suite)
    pkt_n = (13 << 31) // inc                        # 6.5 cycles in samples
    pkt_ms = pkt_n * 1000.0 / FS
    carrier = fx / 10.0                              # 50.4 Hz
    rung1 = 100 * 44100 // 1000                      # CTA_REST_N[1] = 4410 samples
    rung2 = 200 * 44100 // 1000                      # CTA_REST_N[2] = 8820 samples

    xi = x.astype(np.int64)                          # exact-zero tests need integers

    def zero_runs(w0_ms, w1_ms, min_samples=1):
        """Maximal runs of x == 0 inside [w0,w1) as absolute (start,end) sample spans."""
        i0, i1 = int(w0_ms * FS / 1000), int(w1_ms * FS / 1000)
        s = xi[i0:i1]
        z = (s == 0)
        d = np.diff(z.astype(np.int8))
        starts = list(np.flatnonzero(d == 1) + 1)
        ends = list(np.flatnonzero(d == -1) + 1)
        if z[0]:
            starts = [0] + starts
        if z[-1]:
            ends = ends + [len(z)]
        return [(i0 + a, i0 + b) for a, b in zip(starts, ends) if b - a >= min_samples]

    # 1. BOOT-SILENT CONTRACT (A5 law verbatim through this act): leading zeros.
    lead = seg(0, 5990)
    P.check("A4.boot_silence_leading_zeros", float(np.max(np.abs(lead))) == 0.0,
            f"max|sample| over [0,5990) ms: {float(np.max(np.abs(lead))):.0f} (tol 0 -- "
            "engine boots STOPPED; nothing sounded before the trigger)")

    # 2. REFERENCE TIER (ratified SINE at defaults): level GAIN[100] -> predicted RMS.
    ref = seg(6300, 6900)
    pred_ref = int(T["GAIN"][100]) / math.sqrt(2.0)
    r_ref = rms(ref)
    P.check("A4.reference_tier", abs(r_ref - pred_ref) <= 0.12 * pred_ref,
            f"pre-story RMS {r_ref:.0f} vs GAIN[100]-predicted {pred_ref:.0f} "
            f"(deviation {abs(r_ref-pred_ref)/pred_ref*100:.1f}% <= 12% -- ratified path "
            "untouched by this act)")

    # 3. FIRST HOME FADE lands EXACT ZERO (P4, from the plain reference tone).
    tail0 = seg(7900, 8100)
    P.check("A4.home_fades_exact_zero", float(np.max(np.abs(tail0))) == 0.0,
            f"max|sample| after first fade (started 7000): {float(np.max(np.abs(tail0))):.0f}"
            " (tol 0)")

    # 4. CARRIER LANDING: spectral peak of a clean interior slice must sit on the
    #    table-derived carrier (parabolic interpolation resolves well below one bin;
    #    SEMITRIM/TRIM at default seats are unity -- verified off the tables).
    sl = seg(11700, 12500).astype(np.float64)
    N = len(sl) * 8
    sp = np.abs(np.fft.rfft(sl * np.hanning(len(sl)), n=N))
    fr = np.fft.rfftfreq(N, 1.0 / FS)
    k = int(np.argmax(sp))
    a0, a1, a2 = sp[k - 1], sp[k], sp[k + 1]
    den = a0 - 2.0 * a1 + a2
    fk = fr[k] + (0.5 * (a0 - a2) / den) * (fr[1] - fr[0]) if den != 0 else fr[k]
    P.check("A4.carrier_lands_on_member5", abs(fk - carrier) <= 0.015 * carrier,
            f"spectral peak {fk:.2f} Hz vs table-derived {carrier:.2f} Hz (LADDER seat "
            f"{seat}; deviation {abs(fk-carrier)/carrier*100:.2f}% <= 1.5% -- the preset's "
            "detent snap landed the carrier exactly where the committed table says)")

    # 5. CONTINUOUS REGIME BASELINE (REST idx 0, back-to-back, [11800,13400)): the
    #    widest strict-zero run must be SEAM-sized (repeated HANN[0] seats at each
    #    packet head + the exact-zero transitions; ~50 samples expected). Gate 250
    #    samples (5.7 ms) -- >=17x narrower than the rung-1 gap, so causality is
    #    untouched even if seam physics runs a little wide (honest-deviation policy:
    #    recalibrate ONCE from measurement with the reason disclosed, never silently).
    cont = zero_runs(11800, 13400)
    widest_pre = max((b - a) for a, b in cont) if cont else 0
    P.check("A4.back_to_back_has_no_rests", widest_pre < 250,
            f"widest strict-zero run in [11800,13400): {widest_pre} samples "
            f"({widest_pre*1000.0/FS:.2f} ms < 5.7 ms seam gate) -- the REST=0 train is "
            f"CONTINUOUS (packet length {pkt_ms:.1f} ms from inc={inc}, 13 half-cycles); "
            "its only silences are the exact-zero Hann seams")

    # 6. DIP WITNESS #1 (press at 14000, running, mid-continuous-train): sliding 2 ms
    #    RMS minimum under 10% of the continuous tier. Pre-press baseline (check 5)
    #    proved NO wide holes existed, so this hole is the dip landing -- or the first
    #    ladder gap arriving at the same instant; BOTH are envelope-zero landings, and
    #    check 7 carries the causal load (a 4410-wide gap that did not exist before).
    def slide_hole(w0_ms, w1_ms):
        i0, i1 = int(w0_ms * FS / 1000), int(w1_ms * FS / 1000) - 88
        return min(float(np.sqrt(np.mean(xi[i:i + 88].astype(np.float64) ** 2)))
                   for i in range(i0, i1))
    tier_cont = rms(seg(12000, 13400))
    hole1 = slide_hole(13960, 14200)
    P.check("A4.dip_bottom_preset_flip", hole1 < 0.10 * tier_cont,
            f"dip 1 (press 14000): sliding 2 ms RMS minimum {hole1:.0f} < 10% of "
            f"continuous tier {tier_cont:.0f} -- the ladder change landed at the envelope "
            "zero (P2 taste; baseline check 5 proved no wide holes existed pre-press)")

    # 7. RUNG-1 REGIME (REST idx 1 = 100 MS = 4410 samples): strict-zero runs in
    #    [14300,15200) -- AFTER press#1, BEFORE press#2 -- must cluster on the rung.
    #    One-sided gate (runs are supersets of the rest interior): rung <= median <=
    #    rung*1.06; class membership likewise [rung, rung*1.10].
    r1 = zero_runs(14300, 15200, min_samples=2000)
    lens1 = sorted(b - a for a, b in r1)
    cls1 = [v for v in lens1 if rung1 <= v <= int(rung1 * 1.10)]
    med1 = float(np.median(cls1)) if cls1 else 0.0     # median over CLASSIFIED runs only:
                                                       # window-edge partials can neither
                                                       # enter the class nor drag the stat
    P.check("A4.rung1_gap_width_matches_ladder", len(cls1) >= 2 and
            rung1 <= med1 <= rung1 * 1.06,
            f"rung 1 (100 MS): {len(cls1)} zero-runs of the 4410-sample class in "
            f"[14300,15200), median {med1:.0f} samples = {med1*1000.0/FS:.1f} ms vs "
            f"committed CTA_REST_N[1]={rung1} (gate [{rung1}, {int(rung1*1.06)}] -- "
            "one-sided: seam bleed can only LENGTHEN runs; structural negatives "
            "impossible) -- the gaps came from NOTHING (baseline check 5), exactly one "
            "ladder rung wide, on real audio")

    # 8. RUNG-2 REGIME (REST idx 2 = 200 MS = 8820 samples): after press#2 (15300) the
    #    runs in [15900,16900) must sit on the SECOND rung -- width PROGRESSION is the
    #    dip-#2 proof (a sliding hole would be vacuous now that rests exist; an 8820-wide
    #    run cannot arise from the 4410-wide rung-1 state). Sanity ceiling: no runaway.
    r2 = zero_runs(15900, 16900, min_samples=2000)
    lens2 = sorted(b - a for a, b in r2)
    cls2 = [v for v in lens2 if rung2 <= v <= int(rung2 * 1.10)]
    med2 = float(np.median(cls2)) if cls2 else 0.0     # classified-only median (rung-1
    wide2 = max(lens2) if lens2 else 0                 # parity; sanity ceiling reads ALL)
    P.check("A4.rung2_gap_width_matches_ladder", len(cls2) >= 2 and
            rung2 <= med2 <= rung2 * 1.06 and wide2 < 12000,
            f"rung 2 (200 MS): {len(cls2)} zero-runs of the 8820-sample class in "
            f"[15900,16900), median "
            f"{med2:.0f} samples = {med2*1000.0/FS:.1f} ms vs committed CTA_REST_N[2]="
            f"{rung2} (gate [{rung2}, {int(rung2*1.06)}]; widest {wide2} < 12000 sanity) "
            "-- TWO rungs climbed, each landing at the envelope zero, each width proving "
            "itself on the render")

    # 9. FINAL HOME FADE lands EXACT ZERO (from the packet train; fade started 17000).
    tail1 = seg(17900, 17990)
    P.check("A4.home_fades_exact_zero_final", float(np.max(np.abs(tail1))) == 0.0,
            f"max|sample| after final fade: {float(np.max(np.abs(tail1))):.0f} (tol 0 -- "
            "musical stop from a Hann packet train)")
    return P


def probes_a3(P, L, R):
    """A3 phase-alignment instrument on REAL dual-channel renders (z-a3_align.txt).

    Measured quantities and their calibrated estimators (p1_probes methodology; external
    glitch_detect STEP classes remain INADMISSIBLE on clean tonal content):
      * TWIN IDENTITY (unarmed): max|L-R| must be EXACTLY 0.0 while a tone runs unarmed --
        the frozen-contract path audible (out[2i+1] == out[2i] by construction).
      * BITWISE DELAY (armed, offset 0): xr[n] == xl[n-D] EXACTLY, D=441 samples (10 ms,
        half-up exact: 10*44100/1000 = 441). Same programme, pure transport delay =>
        sample-accurate integer delay proven to the LAST LSB, tolerance 0.
      * CORRELATION (armed, offset 15 deg): rho(L,R) = cos(theta - 2*pi*f*D/FS) where
        theta = PHASE_Q32[15]/2^32*2pi and f is ESTIMATED from the render itself by
        zero-crossing rate over the measurement window (quantum = FS/(2N), disclosed per
        run); the delay term dominates at 60 Hz-class tones, so a naive cos(15 deg) gate
        would be physics-free guessing. Gate: |rho_meas - rho_pred| <= 0.02.
      * FADES: every HOME fade ends in EXACT zero on BOTH legs (musical stop law).
    Timeline constants pinned by tests/test_adopt_features.A3PhaseAlignment::test_script_lockstep.
    """
    def seg(x, t0_ms, t1_ms):
        i0, i1 = int(t0_ms * FS / 1000), int(t1_ms * FS / 1000)
        return x[i0:i1]

    # (1) boot silence, BOTH legs: the safe-boot policy predates A3 and must survive it
    lead = max(float(np.max(np.abs(seg(L, 0, 4900)))), float(np.max(np.abs(seg(R, 0, 4900)))))
    P.check("A3.boot_silence_both_legs", lead == 0.0,
            f"max|sample| over [0,4900) ms: L/R combined {lead:.0f} (tol 0 -- engine starts STOPPED)")

    # (2) UNARMED TWIN IDENTITY on real audio: trigger 5000, unarmed baseline run
    # Window starts 5400: the attack ramp (~ATK_STEP per 32-sample block => ~320 ms
    #     to full scale) must be DONE before the loudness gate means anything; the twin
    #     identity itself holds at every ramp sample (same bytes either way).
    bl, br = seg(L, 5400, 5900), seg(R, 5400, 5900)
    twin = float(np.max(np.abs(bl - br)))
    loud = float(np.sqrt(np.mean(bl * bl)))
    P.check("A3.unarmed_twin_bit_identical", twin == 0.0 and loud > 1000.0,
            f"max|L-R| unarmed: {twin:.0f} (tol 0); baseline RMS {loud:.0f} LSB (sound really runs)")

    # (3) first HOME fade -> exact zero BOTH legs (fade 6000, HM_LEN ~800 ms)
    h1 = max(float(np.max(np.abs(seg(L, 6900, 7100)))), float(np.max(np.abs(seg(R, 6900, 7100)))))
    P.check("A3.home_fade1_exact_zero_both", h1 == 0.0,
            f"max|sample| after fade 1: {h1:.0f} (tol 0)")

    # (4) ARMED BITWISE DELAY: trigger 13700 with D=441 samples, offset still 0 deg.
    #     Window [14400,15700): after warm-up (441 samples = 10 ms) + attack settle, and
    #     STRICTLY BEFORE the first offset detent (15800) which would re-lock the seat.
    wl, wr_ = seg(L, 14400, 15700), seg(R, 14400, 15700)
    D = 441
    cmp_l, cmp_r = wl[:-D], wr_[D:]                      # align: R[n] vs L[n-D]
    ident = float(np.max(np.abs(cmp_l - cmp_r))) if len(cmp_l) else 999999.0
    rms_a = float(np.sqrt(np.mean(cmp_l * cmp_l)))
    P.check("A3.delay_bitwise_exact", ident == 0.0 and rms_a > 1000.0,
            f"max|R[n]-L[n-441]| armed@0deg: {ident:.0f} LSB (tol 0 = sample-accurate); "
            f"window RMS {rms_a:.0f} LSB (tone really sounding)")

    # (5) ARMED CORRELATION at 15 deg: fifteen single-detent presses 15800..19300 (250 ms
    #     apart, fold-rule compliant), dips landing at envelope zeros; measure AFTER the
    #     last dip settles: [20500, 24000).
    ml, mr = seg(L, 20500, 24000), seg(R, 20500, 24000)
    n = len(ml)
    # FREQUENCY ESTIMATOR (upgraded mid-wave, disclosed): the first cut used zero-crossing
    # rate; on THIS render ZCR undercounted (exact-zero samples at steep slopes break the
    # sign-change tally -- 7 such samples measured) giving f_hat 59.43 Hz where two
    # independent sub-bin estimators (parabolic-interpolated FFT peak AND complex
    # demodulation + least-squares phase fit) agree on 60.39..60.40 Hz. The phase model is
    # sensitive at ~3.6 deg per Hz through the w*D term, so estimator quality IS the
    # measurement. Ratified estimator: parabolic interpolation on the Hann-windowed
    # magnitude spectrum around the peak (classical sub-bin refinement; quantum << ZCR's).
    win = np.hanning(n)
    spec = np.abs(np.fft.rfft(ml * win))
    freqs = np.fft.rfftfreq(n, 1.0 / FS)
    ip = int(np.argmax(spec))
    a_, b_, c_ = spec[ip - 1], spec[ip], spec[ip + 1]
    den_ = a_ - 2.0 * b_ + c_
    delta_ = 0.5 * (a_ - c_) / den_ if den_ != 0.0 else 0.0
    f_hat = freqs[ip] + delta_ * (FS / n)                # parabolic-interpolated peak
    q_zc = FS / n                                        # disclosed bin quantum
    # predicted correlation: phase diff = theta - 2*pi*f*D/FS (R reads seat ph+theta AND
    # arrives D samples late; the delay term dominates at this frequency class)
    theta = T["PHASE_Q32"][15] / 2.0**32 * 2.0 * math.pi
    rho_pred = math.cos(theta - 2.0 * math.pi * f_hat * D / FS)
    ml_c = ml - ml.mean()
    mr_c = mr - mr.mean()
    denom = math.sqrt(float(np.sum(ml_c * ml_c)) * float(np.sum(mr_c * mr_c)))
    rho_meas = float(np.sum(ml_c * mr_c)) / denom if denom > 0 else 0.0
    err = abs(rho_meas - rho_pred)
    P.check("A3.correlation_at_15deg", err <= 0.02 and n > 100000,
            f"rho_meas {rho_meas:+.4f} vs rho_pred {rho_pred:+.4f} (theta=15deg, f_hat "
            f"{f_hat:.3f} Hz, parabolic-FFT estimator, bin quantum {q_zc:.3f} Hz, D=441; "
            f"gate |err| <= 0.02, achieved {err:.4f}, n={n})")

    # (6) final HOME fade (24500) -> exact zero BOTH legs
    h2 = max(float(np.max(np.abs(seg(L, 25400, 25900)))), float(np.max(np.abs(seg(R, 25400, 25900)))))
    P.check("A3.home_fade2_exact_zero_both", h2 == 0.0,
            f"max|sample| after final fade: {h2:.0f} (tol 0 -- musical stop, both legs)")
    return P


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--wav", required=True)
    ap.add_argument("--suite", required=True,
                    choices=("a5", "a1", "a2", "a8", "a6", "a7", "a4", "a3"))
    args = ap.parse_args()
    if args.suite == "a3":
        Lc, Rc, rate = _read_stereo(args.wav)
        if rate != FS:
            raise SystemExit(f"{args.wav}: expected {FS} Hz, got {rate}")
        sys.exit(probes_a3(Probes(), Lc, Rc).summary())
    x, rate = _read(args.wav)
    if rate != FS:
        raise SystemExit(f"{args.wav}: expected {FS} Hz, got {rate}")
    P = Probes()
    if args.suite == "a5":
        probes_a5(P, x)
    elif args.suite == "a1":
        probes_a1(P, x)
    elif args.suite == "a2":
        probes_a2(P, x)
    elif args.suite == "a8":
        probes_a8(P, x)
    elif args.suite == "a6":
        probes_a6(P, x)
    elif args.suite == "a7":
        probes_a7(P, x)
    elif args.suite == "a4":
        probes_a4(P, x)
    sys.exit(P.summary())


if __name__ == "__main__":
    main()
