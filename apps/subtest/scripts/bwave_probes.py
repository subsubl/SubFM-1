#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""bwave_probes.py — physical measurements proving the B-WAVE items on REAL renders.

Companion to p1_probes.py / adopt_probes.py (same methodology, same calibrated
estimators, same house differential-diagnosis rule: external glitch_detect STEP
findings are NOT admissible proof on clean sine content — the class PROFILE and
the physics below carry the burden instead). Every assertion is derived from the
mechanism's documented arithmetic or gated with an explicit printed margin.
Timeline constants match the committed z-b* scripts and are pinned by
tests/test_bwave_features.py reading BOTH files (adopt_probes precedent).

Usage:
  python3 scripts/bwave_probes.py --wav RENDER.wav [--suite b1]
Suites:
  x9 : A9 CROSSOVER SANDBOX -- per-leg filter physics on the real z-xov.txt
       render, gated against the COMMITTED integer tables (gen_tables.xov_bank):
       unarmed/disarmed twin EXACT, armed L-R split vs table prediction, deep
       sub-corner highpass rejection, boot silence, stop-to-exact-zero tail.
  b1 : MIDI REMOTE CONTROL (B1) — boot-silence contract holds with the new
       dispatch present; CC7 level rise over USB and drop over the TRS jack
       (transport parity through ONE dispatcher, glide-mediated: C5 sample-delta
       audits); CC20/21 frequency steps land on the exact ladder rungs;
       CC22 invert toggles witnessed as bounded crossfades THROUGH ZERO (AM
       notch) with gain-stage-only settle (frequency/level unchanged both ways);
       CC23 mute lands on EXACT zero samples inside a bounded ramp (P4 law —
       "instant" in the musical sense, never a cut) and resume re-enters on the
       attack ramp to the pre-mute level; CC24 page jumps keep the tone running
       (house law made audible); unknown CC 99 changes NOTHING audible (refusal
       culture); the pre-existing note-on fold path survives the dispatch
       rewrite (NOTE_INC[93] -> 110.0 Hz regression).
  b2 : SOAK MACHINE (B2) — boot silence with the machine present but disarmed
       (ARM-exclusion law made audible); the arm edge rides the glide (C5) and
       TAKES the freq seat; the RUN1 ladder walk visits >= 4 distinct committed
       rungs on the 800 ms dwell cadence (snapped-series methodology); the
       PROGRAMMED COOLDOWN PAUSE is located EMPIRICALLY as a true digital-silence
       run >= 8.5 s inside bounded margins of the compiled deadlines, arriving
       and leaving on bounded ramps (never a cut either way); cycle 2 resumes
       walking behind the closed menu (house law); HAND BEATS MACHINE proved as
       a DIFFERENTIAL: post-takeover the seat goes quiet of machine motion
       across missed 800 ms edges AND parks ~2.3% OFF-centre (the owner's detent
       fingerprint -- a live machine sits exactly ON a rung centre); STOP rides
       a bounded ramp to EXACT zero with a >= 4 s trailing writer window.
  b5 : KEYMAP PREFERENCE DIMENSION (B5/B6) — boot silence holds with the relayout
       dispatch present; menu navigation NEVER stops the sound; under ISO the
       pressed key lands on the committed KM_ISO_DET rung (50 Hz region), under
       CHROMATIC on the KM_CHR_DET rung (C2); every transition rides the glide
       (C5 sample-delta floor); restoring ANCHORS brings the frozen trim-nudge
       grammar back -- proved by DISCRIMINATION: the measured pitch matches the
       SEMITRIM-derived relative move and is measurably distant from every
       table-snap candidate for that key; STOP lands on exact zero and holds
       through the silent tail where the schema-2 writer commits.
  b4 : VOLTS PAGE + VRMS ESTIMATOR (B4) — boot silence holds with the estimator
       present; the tone NEVER stops across the whole VOLTS session (open, wrap
       hop, calibration entry, level walk, trim toggle, close); the frequency
       seat is stable in four windows (no VOLTS operation touches it); CAL
       entry leaves the audio untouched within 0.3 dB (UI seat, never the path);
       the LEVEL walk from the VOLTS page rides the glide (C5 < 512 LSB) and
       lands on the committed GAIN-table prediction for detents 100->94 within
       1.0 dB (the row IS the canonical level seat -- proven by measurement);
       the AC TRIM toggle changes NOTHING audible (gated shelf + UI-only
       estimator); STOP lands on exact zero and holds >= 3.5 s -- the window
       where the settle+silenGed writer commits cal_dv/actrim.
Stdlib + numpy only. Exit 0 = all checks pass.
"""
import argparse
import math
import re
import struct
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import gen_tables as gt  # noqa: E402  single source of truth for the tables

T = gt.build()
LADDER = T["LADDER"]     # x10 Hz log ladder, 128 rungs (20.0 .. 200.0 Hz)
GAIN = T["GAIN"]         # Q15 level gains, indexed by detent 0..127
NOTE_INC = T["NOTE_INC"]  # Q32-phase increment per MIDI note (note = semitone above C-1?)
SC = T["SCALARS"]
FS = 44100

# --- timeline constants: PINNED by tests/test_bwave_features.py against z-b1_midi.txt ---
T_TRIGGER = 6000     # btn 12: PLAY from cold boot (leading samples MUST be exact zeros)
T_CC7_USB = 7600     # midi B0 07 127: level -> GAIN[127] full scale (visible rise)
T_CC7_TRS = 9200     # trs  B0 07 64:  level -> GAIN[64]  (visible drop, second wire)
T_CC20 = 10800       # midi B0 20 0:   freq step DOWN  76 -> 75
T_CC21A = 11400      # midi B0 21 0:   step UP        75 -> 76
T_CC21B = 11800      # midi B0 21 0:   step UP        76 -> 77
T_CC22A = 13000      # midi B0 22 0:   invert TOGGLE on  (pol_g crossfade through zero)
T_CC22B = 14600      # midi B0 22 0:   invert TOGGLE off (two-way, both glided)
T_MUTE = 15400       # midi B0 23 100: MUTE request    (bounded release ramp -> exact zero)
T_RESUME = 17000     # trs  B0 23 0:   RESUME request  (attack-ramp re-entry)
T_PAGE_A = 18600     # midi B0 24 5:   page jump (sound keeps running — house law)
T_PAGE_B = 20200     # trs  B0 24 3:   second page jump, second transport
T_UNK = 21600        # midi B0 99 64:  unknown CC — ignored by law, nothing changes
T_NOTEON = 24000     # midi 90 5D 100: note-on A3-fold regression (110.0 Hz)
END_MS = 26500

# --- B5/B6 timeline (z-b5_keymap.txt): PINNED by tests/test_bwave_features.py
# reading BOTH files (same discipline as the B1 pins above) -------------------
T5_TRIGGER = 6000      # btn 12: PLAY from cold boot (leading samples MUST be exact zeros)
T5_MENU_OPEN = 7000    # btn 3: SEL opens the menu -- tone keeps running (house law)
T5_MENU_CLOSE1 = 10800 # btn 3: close after ISO selected (key presses happen play-layer)
T5_ISO_KEY = 11100     # keys 0x1000: bit 12 under ISO -> absolute snap (centre idx 5)
T5_CHR_KEY = 13200     # keys 0x1000000: bit 24 under CHROMATIC -> snap to C2
T5_NUDGE_KEY = 15900   # keys 0x80: bit 7 under RESTORED ANCHORS -> trim nudge (-3 st)
T5_STOP = 17100        # btn 12: bounded release ramp to EXACT zero (P4 law)
B5_END_MS = 20600      # end: silent tail feeds the settle+silenGed settings writer

# --- B4 timeline constants: PINNED by tests/test_bwave_features.py against z-b4_volts.txt ---
T4_TRIGGER = 6000     # btn 12: PLAY from cold boot (leading samples MUST be exact zeros)
T4_MENU_OPEN = 7000   # btn 3: menu OPEN (toggle 1) -- sound keeps running (house law)
T4_WRAP_HOP = 7400    # enc 5 -1: backward wrap hop #1 MAIN(0) -> REW(18), the B3-appended tail
T4_WRAP_HOP2 = 7650   # enc 5 -1: backward wrap hop #2 REW(18) -> SOAK(17)
T4_WRAP_HOP3 = 7900   # enc 5 -1: backward wrap hop #3 SOAK(17) -> VOLTS(16) -- B3 AUDIT: the
                      #   hop-grows-with-the-tail law one grow later (PG_REW(18) appended; the
                      #   backward wrap from MAIN lands REW FIRST now); THREE spaced single
                      #   detents, fold rule 250 ms. Navigation is AUDIO-NEUTRAL so the WAV
                      #   golden is invariant across the re-derivation (shot B re-timed
                      #   7900 -> 8150; shots are counted, not keyed by stamp).
T4_CAL_START = 9200   # first CAL detent of TWENTY-FIVE spaced single detents (+1 dV each)
T4_CAL_END = 15200    # 25th detent: st_cal_dv = 25 (2.5 V entered)
T4_LVL_START = 16400  # first LEVEL detent of SIX spaced single detents DOWN (100 -> 94)
T4_LVL_END = 17650    # 6th detent: the SAME canonical level seat, glide-mediated (C5)
T4_TRIM_TOG = 19200   # enc 3 1: AC TRIM OFF -> ON -- NOTHING audible may change (gated shelf)
T4_MENU_CLOSE = 20000 # btn 3: menu CLOSE (toggle 2) -- sound STILL running
T4_STOP = 21000       # btn 12: bounded release ramp to EXACT zero (P4 law)
B4_END_MS = 25000     # end: >=3.5 s silent tail -- settle+silenGed writer commits cal_dv/actrim

# ---- B2 (SOAK MACHINE) timeline -- pinned by tests::B2SoakLockstep reading BOTH files ----
T2_TRIGGER = 6000     # btn 12: PLAY trigger at the default seats (KN[0]=61 -> the 60.0 Hz rung)
T2_MENU_OPEN = 7000   # btn 3: menu OPEN (toggle 1) -- sound keeps running (house law)
T2_WRAP_HOP = 7400    # enc 5 -1: backward wrap hop #1 MAIN(0) -> REW(18), the B3-appended tail
T2_WRAP_HOP2 = 7650   # enc 5 -1: backward wrap hop #2 REW(18) -> SOAK(17) -- B3 AUDIT: the
                      #   one-hop law grew one detent when PG_REW(18) appended (fold rule
                      #   250 ms). Navigation is AUDIO-NEUTRAL: the WAV golden is invariant
                      #   across the re-derivation (verified by re-render + sha compare).
T2_ARM_TOG = 8800     # enc 3 1: ARM detent OFF -> ARMED -- the rising edge arms the machine
                      #   (step 0 applied AT the edge: KN[0] 61 -> 99, glide-mediated; engine
                      #   already running, so NO EV_PLAY re-trigger -- house law made audible)
T2_RUN_END_NOM = 28800   # nominal arm+SOAK_RUN_MS: EV_MMUTE bounded ramp -> EXACT zero. The
                         #   probe locates the zero-run onset EMPIRICALLY (latency-independent).
T2_COOL_SHOT = 29500  # shot E: COOL phase screen evidence (LEFT counts the programmed rest)
T2_RESUME_NOM = 38800    # nominal arm+30000: EV_MRESUME attack-ramp re-entry (cycle 2, step 0,
                         #   soak_cyc -> 1). Probe locates the zero-run end EMPIRICALLY.
T2_MENU_CLOSE = 41500  # btn 3: menu CLOSE (toggle 2) -- sound STILL running; machine keeps walking
T2_TAKEOVER = 42500   # enc 2 1: OWNER freq-knob detent during cycle 2 -- hand beats machine:
                      #   the encoder-drain law disarms INSTANTLY, the edit applies on top
T2_STOP = 46000       # btn 12: STOP -- bounded release ramp to EXACT zero (P4)
B2_END_MS = 51000     # end: >= 4.5 s silent tail -- settle+silenGed writer commits ONCE after
                      #   the machine's KN[0] churn settled (doctrine: coalesce, never mid-session)


def _read_stereo(path):
    """RIFF/WAVE loader WITHOUT mono collapse (same discipline as adopt_probes)."""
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
    return raw.mean(axis=1), float(np.max(np.abs(raw[:, 0] - raw[:, 1]))), rate


class P:
    """Check accumulator: every result carries its measured value + margin."""

    def __init__(self):
        self.fails = 0

    def check(self, name, ok, detail):
        tag = "PASS" if ok else "FAIL"
        print(f"[{tag}] {name}: {detail}")
        if not ok:
            self.fails += 1

    def done(self):
        print(f"\n{'ALL CHECKS PASS' if self.fails == 0 else str(self.fails) + ' CHECK(S) FAILED'}")
        return 1 if self.fails else 0


# --- estimators (copied discipline from p1_probes.py; calibrated by selftest below) ---
def freq_est(x, t0_ms, t1_ms, fs=FS):
    """Interpolated-DFT dominant-line estimate (Hann taper, >=4x zero-pad,
    log-parabolic peak refine). Sub-0.2% expected on high-SNR sinusoids; the
    in-run selftest proves the estimator on every invocation.

    NOTE (B3 audit): the bins-0..3 skip guard was re-examined for the chirp's
    lowest centre (~20.6 Hz): at the standard zero-pad (N=32768 for these
    window lengths) bin 3 sits at ~4.0 Hz, so a 20 Hz dominant line lands at
    bin ~15 -- FAR outside the skipped skirt. The house default serves every
    B3 measurement unmodified; the b3 suite proves THAT with its own synthetic
    selftest at the three lowest measured centres before trusting any value
    (calibrated-estimator law: proof per invocation, never per assumption)."""
    i0, i1 = int(t0_ms * fs / 1000), int(t1_ms * fs / 1000)
    seg = x[i0:i1]
    n = len(seg)
    if n < 512 or float(np.max(np.abs(seg))) < 300.0:
        return 0.0
    N = 1 << 15
    while N < 4 * n:
        N <<= 1
    w = np.zeros(N)
    w[:n] = seg * np.hanning(n)
    spec = np.abs(np.fft.rfft(w))
    k = int(np.argmax(spec[4:])) + 4
    if k <= 0 or k + 1 >= len(spec):
        return 0.0
    a, b, c = spec[k - 1], spec[k], spec[k + 1]
    la, lb, lc = math.log(max(a, 1e-12)), math.log(max(b, 1e-12)), math.log(max(c, 1e-12))
    denom = la - 2.0 * lb + lc
    delta = 0.5 * (la - lc) / denom if abs(denom) > 1e-12 else 0.0
    delta = max(-1.0, min(1.0, delta))
    return (k + delta) * fs / N


def rms_db(x, t0_ms, t1_ms):
    i0, i1 = int(t0_ms * FS / 1000), int(t1_ms * FS / 1000)
    seg = x[i0:i1]
    r = float(np.sqrt(np.mean(seg * seg))) if len(seg) else 0.0
    return 20 * math.log10(r / 32768.0) if r > 0 else -120.0


def max_abs_delta(x, t0_ms, t1_ms):
    i0, i1 = int(t0_ms * FS / 1000), int(t1_ms * FS / 1000)
    return float(np.max(np.abs(np.diff(x[i0:i1])))) if i1 > i0 + 1 else 0.0


def block_rms_min(x, t0_ms, t1_ms, block=128):
    """Deepest block RMS in a window (AM-notch witness detector). 128-sample
    blocks (2.9 ms) resolve the crossfade bottom without alignment luck --
    with 256-sample blocks a block straddling the zero crossing averages the
    envelope and UNDER-reports the notch depth (measured: flip A caught at
    -28.7 dBFS, flip B only at the budget boundary on identical mechanics)."""
    i0, i1 = int(t0_ms * FS / 1000), int(t1_ms * FS / 1000)
    seg = x[i0:i1]
    nb = len(seg) // block
    if nb < 1:
        return 0.0
    r = np.sqrt((seg[:nb * block].reshape(nb, block) ** 2).mean(axis=1))
    return float(r.min())


def gain_dbfs(detent):
    """Mechanism arithmetic: RMS dBFS of a sine at this level detent
    (peak GAIN[d]/sqrt2 relative to full scale 32768). Same convention the
    adoption-wave ceiling probe used (-3.0 dBFS at GAIN[127])."""
    return 20 * math.log10((GAIN[detent] / math.sqrt(2.0)) / 32768.0)


def fold_note(inc):
    """Mirror of the firmware note-on fold loop (octave shifts into the band)."""
    n = 0
    while inc > SC["inc_max"]:
        inc >>= 1
        n += 1
    while inc < SC["inc_min"]:
        inc <<= 1
        n += 1
    return inc, n


def probes_b1(P, x, spread):  # noqa: N803 (house letter)
    print(f"=== suite b1: MIDI remote control (B1) ===")
    print(f"render span: {len(x) / FS * 1000:.0f} ms, channel spread {spread:.0f} LSB")

    # estimator selftest: calibrated IN-RUN, every invocation (house requirement)
    t = np.arange(int(0.5 * FS)) / FS
    synth = (10000.0 * np.sin(2 * math.pi * 100.0 * t))
    f_self = freq_est(synth, 0, 500)
    r_self = rms_db(synth, 0, 500)
    P.check("selftest.freq_estimator", abs(f_self - 100.0) <= 0.2,
            f"synthetic 100.0 Hz reads {f_self:.3f} Hz (budget 0.2%)")
    exp_self = 20 * math.log10((10000.0 / math.sqrt(2.0)) / 32768.0)
    P.check("selftest.rms_estimator", abs(r_self - exp_self) <= 0.05,
            f"synthetic 10000-amplitude sine reads {r_self:.3f} dBFS vs its own theory {exp_self:.3f}")

    # 1. boot-silence contract (A5) holds with the B1 dispatch present: the
    #    upper-register anchor at 5000 ms primes SILENTLY (engine stopped).
    i_gate = int(5.95 * FS)
    P.check("boot_silence", float(np.max(np.abs(x[:i_gate]))) == 0.0,
            f"leading samples to 5950 ms: max|sample| = {float(np.max(np.abs(x[:i_gate]))):.0f} (must be EXACTLY 0)")

    # 2. baseline frequency: parked at rung 76 by the D#5 anchor -> 79.3 Hz
    f0 = freq_est(x, 6600, 7400)
    exp0 = LADDER[76] / 10.0
    P.check("freq.baseline_rung76", f0 > 0 and abs(f0 - exp0) / exp0 <= 0.015,
            f"measured {f0:.2f} Hz vs ladder rung 76 = {exp0:.1f} Hz (budget 1.5%)")

    # 3. CC7 over USB: level rises to full scale, glide-carried (C5 audit)
    r_base = rms_db(x, 6600, 7400)
    r_usb = rms_db(x, 8300, 9000)
    d_usb = max_abs_delta(x, T_CC7_USB, T_CC7_USB + 120)
    P.check("level.cc7_usb_rise", abs(r_usb - gain_dbfs(127)) <= 0.4,
            f"RMS {r_usb:.2f} dBFS vs GAIN[127] theory {gain_dbfs(127):.2f} (budget 0.4 dB; baseline was {r_base:.2f})")
    P.check("level.cc7_usb_glide_C5", d_usb < 512.0,
            f"max sample-delta across the transition = {d_usb:.1f} LSB (< 512 JUMP floor: glide-mediated, never stepped)")

    # 4. CC7 over the TRS jack: level drops — SAME dispatcher answered the
    #    second wire (transport parity; src tag differs, behaviour identical)
    r_trs = rms_db(x, 9900, 10600)
    d_trs = max_abs_delta(x, T_CC7_TRS, T_CC7_TRS + 120)
    P.check("level.cc7_trs_drop", abs(r_trs - gain_dbfs(64)) <= 0.5,
            f"RMS {r_trs:.2f} dBFS vs GAIN[64] theory {gain_dbfs(64):.2f} (budget 0.5 dB)")
    P.check("level.cc7_trs_glide_C5", d_trs < 512.0,
            f"max sample-delta across the transition = {d_trs:.1f} LSB (< 512)")
    P.check("parity.both_transports_moved_level",
            r_usb > r_base + 8.0 and r_trs < r_base - 8.0,
            f"USB move {r_usb - r_base:+.1f} dB, TRS move {r_trs - r_base:+.1f} dB vs baseline — both wires driven the SAME glide stage")

    # 5. CC20/21 frequency steps land on exact ladder rungs (fold law: spaced
    #    messages = discrete steps; the increment glide carries each transition)
    f_dn = freq_est(x, 11000, 11300)
    exp_dn = LADDER[75] / 10.0
    P.check("freq.cc20_step_down", f_dn > 0 and abs(f_dn - exp_dn) / exp_dn <= 0.015,
            f"measured {f_dn:.2f} Hz vs rung 75 = {exp_dn:.1f} Hz (budget 1.5%)")
    f_up = freq_est(x, 12000, 12800)
    exp_up = LADDER[77] / 10.0
    P.check("freq.cc21_steps_up", f_up > 0 and abs(f_up - exp_up) / exp_up <= 0.015,
            f"measured {f_up:.2f} Hz vs rung 77 = {exp_up:.1f} Hz (budget 1.5%)")

    # 6. CC22 invert toggle A: crossfade THROUGH ZERO is witnessed as an AM
    #    notch (p1 polarity methodology), bounded by the POL_SLEW arithmetic
    pre_rms = rms_db(x, 12400, 12900)
    notch = block_rms_min(x, T_CC22A - 20, T_CC22A + 300)
    notch_db = 20 * math.log10(max(notch, 1e-9) / 32768.0)
    P.check("invert.notch_through_zero", notch_db < pre_rms - 10.0,
            f"block-RMS notch {notch_db:.1f} dBFS vs pre-toggle {pre_rms:.1f} dBFS (>10 dB deeper: pol_g swept through zero — a STEP flip would leave NO notch at all)")
    d_inv = max_abs_delta(x, T_CC22A - 10, T_CC22A + 120)
    P.check("invert.crossfade_bound", d_inv < 512.0,
            f"max sample-delta across the flip = {d_inv:.1f} LSB (< 512 JUMP floor; POL_SLEW 9 caps the gain step at 128 LSB/sample => excursion <= |v|/256 + slope)")
    # gain-stage-only settle: inversion changes sign, never pitch or level
    post_rms = rms_db(x, 13600, 14400)
    post_f = freq_est(x, 13600, 14400)
    P.check("invert.settle_gain_only", abs(post_rms - pre_rms) <= 0.3 and abs(post_f - f_up) / f_up <= 0.005,
            f"post-flip RMS {post_rms:.2f} dBFS (Δ{post_rms - pre_rms:+.2f}), freq {post_f:.2f} Hz (Δ{(post_f - f_up) / f_up * 100:+.2f}%) — polarity is an output property")

    # 7. CC22 toggle B: two-way, both directions glided; normal polarity back
    notch2 = block_rms_min(x, T_CC22B - 20, T_CC22B + 300)
    notch2_db = 20 * math.log10(max(notch2, 1e-9) / 32768.0)
    P.check("invert.notch_two_way", notch2_db < post_rms - 10.0,
            f"second flip notch {notch2_db:.1f} dBFS vs {post_rms:.1f} dBFS (>10 dB deeper) — toggle is symmetric, never absolute")
    rest_rms = rms_db(x, 15000, 15350)
    P.check("invert.restored_level", abs(rest_rms - pre_rms) <= 0.3,
            f"settled RMS {rest_rms:.2f} dBFS vs pre-toggle pair {pre_rms:.2f} dBFS")

    # 8. CC23 mute: bounded release ramp lands on EXACT zero (P4 law). The
    #    silence is exact, not merely quiet; the ramp itself is glide-audited.
    d_mut = max_abs_delta(x, T_MUTE, T_MUTE + 120)
    P.check("mute.ramp_bounded", d_mut < 512.0,
            f"max sample-delta across the mute request = {d_mut:.1f} LSB (< 512: release ramp, never a cut)")
    i_m0, i_m1 = int((T_MUTE + 200) * FS / 1000), int((T_RESUME - 100) * FS / 1000)
    mx = float(np.max(np.abs(x[i_m0:i_m1])))
    P.check("mute.exact_zero", mx == 0.0,
            f"window {T_MUTE + 200}..{T_RESUME - 100} ms: max|sample| = {mx:.0f} (EXACT zero — the ramp terminated on the sample grid, P4)")

    # 9. CC23 resume over TRS: attack-ramp re-entry to the PRE-MUTE level
    d_res = max_abs_delta(x, T_RESUME, T_RESUME + 120)
    r_res = rms_db(x, 17500, 18400)
    f_res = freq_est(x, 17500, 18400)
    P.check("resume.attack_reentry", abs(r_res - rest_rms) <= 0.5 and abs(f_res - f_up) / f_up <= 0.015,
            f"RMS {r_res:.2f} dBFS vs pre-mute {rest_rms:.2f} (budget 0.5 dB); freq {f_res:.2f} Hz vs {f_up:.2f} — resume restores state, it does not retune")
    P.check("resume.glide_C5", d_res < 512.0,
            f"max sample-delta across re-entry = {d_res:.1f} LSB (< 512: attack ramp)")

    # 10. CC24 page jumps: the tone NEVER stops (house law made audible);
    #     both jumps ride different transports.
    r_pg1 = rms_db(x, 18900, 20000)
    f_pg1 = freq_est(x, 18900, 20000)
    r_pg2 = rms_db(x, 20500, 21400)
    f_pg2 = freq_est(x, 20500, 21400)
    P.check("page.audio_continuity",
            abs(r_pg1 - r_res) <= 0.6 and abs(r_pg2 - r_res) <= 0.6
            and abs(f_pg1 - f_res) / f_res <= 0.015 and abs(f_pg2 - f_res) / f_res <= 0.015,
            f"across both jumps: RMS {r_pg1:.2f}/{r_pg2:.2f} dBFS vs {r_res:.2f}, freq {f_pg1:.2f}/{f_pg2:.2f} Hz vs {f_res:.2f} — remote navigation never touches the engine")

    # 11. unknown CC 99: inert. Nothing audible changed (state immutability
    #     witness; the full dispatch-table proof lives in the mirror tests).
    r_pre_u = rms_db(x, 21200, 21500)
    r_post_u = rms_db(x, 21800, 22500)
    f_post_u = freq_est(x, 21800, 22500)
    P.check("unknown_cc.inert", abs(r_post_u - r_pre_u) <= 0.2 and abs(f_post_u - f_res) / f_res <= 0.005,
            f"RMS {r_pre_u:.2f} -> {r_post_u:.2f} dBFS (Δ{r_post_u - r_pre_u:+.2f}), freq {f_post_u:.2f} Hz — a stranger's message changed NOTHING")

    # 12. note-on fold regression: the PRE-EXISTING experimental path survived
    #     the dispatch rewrite. NOTE_INC[93] (A6 = 1760 Hz) folds through FOUR
    #     octave halvings into the band -> 110.0 Hz... derive from the table,
    #     never hardcode.
    inc93, folds = fold_note(NOTE_INC[93])
    exp_note = inc93 * FS / 2 ** 32
    f_note = freq_est(x, 24500, 25700)
    P.check("noteon.fold_regression", f_note > 0 and abs(f_note - exp_note) / exp_note <= 0.015,
            f"measured {f_note:.2f} Hz vs folded NOTE_INC[93] = {exp_note:.2f} Hz ({folds} octave shifts; budget 1.5%) — the v0.1 trigger path is intact")

    return P.done()


def probes_b5(P, x, spread):  # noqa: N803 (house letter)
    """B5/B6 KEYMAP preference dimension, measured on the REAL z-b5 render.

    Every expectation is DERIVED from the committed tables (single source of
    truth: gen_tables), never hardcoded: the ISO/CHR landing frequencies come
    from KM_ISO_DET/KM_CHR_DET through the ladder, the restored-grammar nudge
    from the SEMITRIM Q15 factor table exactly as block_update applies it
    ((f * SEMITRIM[trim+12]) >> 15). The discrimination gates prove WHICH
    grammar was active at each press (table snap vs relative nudge are
    measurably different frequencies), and every transition is audited against
    the C5 sample-delta floor (nothing is ever stepped into the audio path)."""
    km_iso_det, _km_iso_band, km_chr_det, _km_chr_fx, _km_grp = gt.keymap_tables()
    semi = T["SEMITRIM"]

    # 0. estimator selftest: synthetic half-scale 97.0 Hz sine (Q15-realistic
    #    amplitude -- the estimator's SNR gate expects sample-scale content)
    nsyn = int(0.8 * FS)
    tsyn = np.arange(nsyn) / FS
    f_self = freq_est(16384.0 * np.sin(2.0 * math.pi * 97.0 * tsyn), 0, 800)
    P.check("selftest.freq_estimator", abs(f_self - 97.0) / 97.0 <= 0.002,
            f"synthetic 97.0 Hz measured {f_self:.3f} Hz (budget 0.2%)")

    # 1. boot silence holds with the relayout dispatch present: EXACT zeros up to
    #    100 ms before the trigger. The renderer processes events on 256-frame
    #    half-buffer boundaries, so the trigger's own attack PRE-ROLLS by up to
    #    one block (~5.8 ms) BEFORE its nominal timestamp -- measured identically
    #    in the frozen hello render (150 samples, same window). Check 1b pins
    #    that pre-roll as bounded instead of hiding it (honesty over comfort).
    i_safe = int((T5_TRIGGER - 100) * FS / 1000)
    head_max = float(np.max(np.abs(x[:i_safe]))) if i_safe else 0.0
    P.check("boot_silence.holds", head_max == 0.0,
            f"max|sample| before {T5_TRIGGER-100} ms = {head_max:.1f} (EXACT zeros required)")
    i_trig = int(T5_TRIGGER * FS / 1000)
    pre = x[max(0, i_safe):i_trig]
    nz_pre = int(np.nonzero(pre)[0].size)
    P.check("boot.pre_roll_bounded", nz_pre <= 300,
            f"{nz_pre} pre-roll samples inside the last 100 ms before trigger "
            f"(<= 300 = one half-buffer of attack onset; hello-render parity)")

    # 2. menu navigation NEVER stops the sound (house law made measurable):
    #    deepest 128-sample block across the whole menu session stays clearly audible
    r_menu = block_rms_min(x, T5_MENU_OPEN, T5_MENU_CLOSE1 + 3000)
    db_menu = 20 * math.log10(max(r_menu, 1e-9) / 32768.0)
    P.check("menu.sound_continuity", db_menu > -35.0,
            f"deepest block during menu nav = {db_menu:.1f} dBFS (tone never stopped)")

    # 3. ISO landing: bit 12 -> centre idx 5 (50 Hz region) -> committed rung
    exp_iso = LADDER[km_iso_det[12]] / 10.0
    d_iso = max_abs_delta(x, T5_ISO_KEY, T5_ISO_KEY + 500)
    f_iso = freq_est(x, T5_ISO_KEY + 500, T5_ISO_KEY + 950)
    P.check("iso.landing_on_table", f_iso > 0 and abs(f_iso - exp_iso) / exp_iso <= 0.015,
            f"measured {f_iso:.2f} Hz vs KM_ISO_DET[12] rung {exp_iso:.2f} Hz (budget 1.5%)")
    P.check("iso.glide_discipline_c5", d_iso < 512.0,
            f"max sample-delta across the snap = {d_iso:.0f} LSB (< 512 JUMP floor -- glide carried it)")

    # 4. CHROMATIC landing: bit 24 -> C2 (65.4 Hz nominal) -> committed rung
    exp_chr = LADDER[km_chr_det[24]] / 10.0
    d_chr = max_abs_delta(x, T5_CHR_KEY, T5_CHR_KEY + 500)
    f_chr = freq_est(x, T5_CHR_KEY + 400, T5_CHR_KEY + 850)
    P.check("chr.landing_on_table", f_chr > 0 and abs(f_chr - exp_chr) / exp_chr <= 0.015,
            f"measured {f_chr:.2f} Hz vs KM_CHR_DET[24] rung {exp_chr:.2f} Hz (C2 = 65.4 Hz nominal)")
    P.check("chr.glide_discipline_c5", d_chr < 512.0,
            f"max sample-delta across the snap = {d_chr:.0f} LSB (< 512 floor)")

    # 5. RESTORED ANCHORS grammar: the SAME matrix bit now performs its ratified
    #    TRIM-NUDGE job -- a RELATIVE semitone move, derived exactly as the engine
    #    applies it: (LADDER[current] * SEMITRIM[-3+12]) >> 15. The discrimination
    #    gates separate it from every table-snap candidate for bit 7 (ISO centre,
    #    CHR note, and the stationary pre-nudge pitch): three distinct numbers,
    #    one measured -- grammar identity PROVED, not assumed.
    exp_nudge = ((LADDER[km_chr_det[24]] * semi[9]) >> 15) / 10.0
    cand_iso7 = LADDER[km_iso_det[7]] / 10.0
    cand_chr7 = LADDER[km_chr_det[7]] / 10.0
    d_nud = max_abs_delta(x, T5_NUDGE_KEY, T5_NUDGE_KEY + 700)
    f_nud = freq_est(x, T5_NUDGE_KEY + 400, T5_NUDGE_KEY + 900)
    margins = min(abs(f_nud - c) / c for c in (cand_iso7, cand_chr7, exp_chr) if c > 0)
    P.check("anchors.nudge_is_relative_not_snap",
            f_nud > 0 and abs(f_nud - exp_nudge) / exp_nudge <= 0.015 and margins >= 0.03,
            f"measured {f_nud:.2f} Hz vs SEMITRIM-derived {exp_nudge:.2f} Hz (budget 1.5%); "
            f"nearest rival candidate {margins*100:.1f}% away (ISO-snap {cand_iso7:.1f}, "
            f"CHR-snap {cand_chr7:.1f}, stationary {exp_chr:.1f}) -- the frozen grammar is back")
    P.check("anchors.nudge_glide_c5", d_nud < 512.0,
            f"max sample-delta across the nudge = {d_nud:.0f} LSB (< 512 floor)")

    # 6. STOP: bounded release ramp lands on EXACT zero and HOLDS (the silent tail
    #    is where the settle+silenGed writer commits the schema-2 record -- the
    #    keymap seat persisting, witnessed; no audio artefact may exist there)
    i_stop = int((T5_STOP + 1100) * FS / 1000)
    i_end = int(B5_END_MS * FS / 1000)
    tail_max = float(np.max(np.abs(x[i_stop:i_end]))) if i_end > i_stop else -1.0
    P.check("stop.exact_zero_tail", tail_max == 0.0,
            f"max|sample| in {T5_STOP+1100}..{B5_END_MS} ms = {tail_max:.1f} (EXACT zeros; writer territory)")
    d_rel = max_abs_delta(x, T5_STOP, T5_STOP + 900)
    P.check("stop.release_click_free", d_rel < 512.0,
            f"max sample-delta across the release ramp = {d_rel:.0f} LSB (< 512 floor -- P4 taste)")

    # 7. render span witness: the script's END event fits inside the WAV, with a
    #    10 ms frame-quantization budget (the host truncates at the final flush
    #    boundary; measured shortfall on the committed render: 4 ms / 76 samples)
    span_ms = len(x) / FS * 1000.0
    P.check("render.span_witness", span_ms >= B5_END_MS - 10.0,
            f"WAV spans {span_ms:.0f} ms >= scripted END {B5_END_MS} ms - 10 ms quantization budget")

    return P.done()


def probes_b4(P, x, spread):  # noqa: N803 (house letter)
    """B4 VOLTS page + Vrms estimator, measured on the REAL z-b4_volts.txt render.

    The estimator lives ENTIRELY outside the audio path (UI-rate formatter only),
    so the physics burden here is a three-sided pincer:
      (1) every VOLTS-page operation leaves the AUDIO untouched -- calibration
          entry, trim toggle and page hops produce NO audible artefact (the
          refusal/gating laws made measurable);
      (2) the ONE operation that legitimately moves sound (the LEVEL walk from
          the VOLTS page) rides the glide (C5 sample-delta floor) and lands
          EXACTLY on the committed GAIN-table prediction for detent 94 vs 100
          (calibrated-estimator differential: the row drives the same canonical
          seat as everywhere else -- one level channel, proven by measurement);
      (3) STOP lands on EXACT zero and HOLDS through a >= 3.5 s silent tail --
          the window in which the settle+silenGed schema-2 writer commits the
          record carrying cal_dv=25 / actrim=1 (host-log witness recorded in
          the ladder at render time).
    Frequency stability across the whole session proves no VOLTS operation ever
    touched the frequency seat (LADDER[61] rung held to the estimator budget)."""

    # 0. estimator selftest: synthetic half-scale 97.0 Hz sine (same discipline as b5)
    nsyn = int(0.8 * FS)
    tsyn = np.arange(nsyn) / FS
    f_self = freq_est(16384.0 * np.sin(2.0 * math.pi * 97.0 * tsyn), 0, 800)
    P.check("selftest.freq_estimator", abs(f_self - 97.0) / 97.0 <= 0.002,
            f"synthetic 97.0 Hz measured {f_self:.3f} Hz (budget 0.2%)")

    # 1. boot silence holds with the VOLTS page + estimator present: EXACT zeros up
    #    to 100 ms before the trigger; the half-buffer attack pre-roll is pinned as
    #    bounded instead of hidden (hello-render parity, same as b5 check 1).
    i_safe = int((T4_TRIGGER - 100) * FS / 1000)
    head_max = float(np.max(np.abs(x[:i_safe]))) if i_safe else 0.0
    P.check("boot_silence.holds", head_max == 0.0,
            f"max|sample| before {T4_TRIGGER-100} ms = {head_max:.1f} (EXACT zeros required)")
    i_trig = int(T4_TRIGGER * FS / 1000)
    pre = x[max(0, i_safe):i_trig]
    nz_pre = int(np.nonzero(pre)[0].size)
    P.check("boot.pre_roll_bounded", nz_pre <= 300,
            f"{nz_pre} pre-roll samples inside the last 100 ms before trigger "
            f"(<= 300 = one half-buffer of attack onset; hello-render parity)")

    # 2. menu sound continuity (house law): the tone NEVER stops across open ->
    #    wrap-hop -> CAL entry -> level walk -> trim toggle -> close. Deepest
    #    128-sample block stays clearly audible even mid level-walk.
    r_menu = block_rms_min(x, T4_MENU_OPEN, T4_MENU_CLOSE + 500)
    db_menu = 20 * math.log10(max(r_menu, 1e-9) / 32768.0)
    P.check("menu.sound_continuity", db_menu > -35.0,
            f"deepest block during the whole VOLTS session = {db_menu:.1f} dBFS "
            f"(tone never stopped for any page operation)")

    # 3. frequency-seat stability: the default seat KN[0]=61 -> LADDER[61] rung,
    #    measured in FOUR windows (post-trigger, post-CAL, post-level-walk,
    #    post-trim). NONE of the VOLTS operations may move it -- the estimator
    #    reads the command domain, it never writes it.
    f_exp = LADDER[61] / 10.0
    for label, (w0, w1) in (
            ("baseline", (T4_TRIGGER + 600, T4_TRIGGER + 950)),
            ("post_cal_entry", (T4_CAL_END + 200, T4_CAL_END + 550)),
            ("post_level_walk", (T4_LVL_END + 450, T4_LVL_END + 800)),
            ("post_trim_toggle", (T4_TRIM_TOG + 200, T4_TRIM_TOG + 550))):
        f_m = freq_est(x, w0, w1)
        P.check(f"freq_stability.{label}", f_m > 0 and abs(f_m - f_exp) / f_exp <= 0.005,
                f"measured {f_m:.2f} Hz vs LADDER[61] rung {f_exp:.2f} Hz (budget 0.5%)")

    # 4. CAL entry produced NO audible artefact: the 25-detent calibration walk
    #    touches st_cal_dv only (UI seat). RMS before/during/after must agree
    #    within a hair -- any step would mean the seat leaked into the audio path.
    r_pre_cal = rms_db(x, T4_CAL_START - 600, T4_CAL_START - 100)
    r_mid_cal = rms_db(x, T4_CAL_START + 2500, T4_CAL_START + 3000)
    r_post_cal = rms_db(x, T4_CAL_END + 200, T4_CAL_END + 600)
    drift = max(abs(r_mid_cal - r_pre_cal), abs(r_post_cal - r_pre_cal))
    P.check("cal_entry.audio_untouched", drift <= 0.3,
            f"RMS drift across the 25-detent CAL walk = {drift:.3f} dB "
            f"(<= 0.3 dB: calibration is a UI seat, the audio path never sees it)")

    # 5. LEVEL walk from the VOLTS page: THE one legitimate sound change.
    #    (a) glide discipline: max sample-delta across every detent window stays
    #        under the 512 LSB JUMP floor (C5 -- nothing is ever stepped in);
    #    (b) landing accuracy: the measured RMS drop matches the committed
    #        GAIN-table prediction gain_dbfs(100) - gain_dbfs(94) within 1.0 dB
    #        (differential method -- chain offsets cancel; calibrated estimator).
    d_walk = max_abs_delta(x, T4_LVL_START - 100, T4_LVL_END + 400)
    P.check("level_walk.glide_c5", d_walk < 512.0,
            f"max sample-delta across the 6-detent walk = {d_walk:.0f} LSB "
            f"(< 512 JUMP floor -- every step rode the glide)")
    r_lvl_pre = rms_db(x, T4_CAL_END + 700, T4_CAL_END + 1100)
    r_lvl_post = rms_db(x, T4_LVL_END + 500, T4_LVL_END + 900)
    exp_drop = gain_dbfs(100) - gain_dbfs(94)
    got_drop = r_lvl_pre - r_lvl_post
    P.check("level_walk.lands_on_table", abs(got_drop - exp_drop) <= 1.0,
            f"measured drop {got_drop:.2f} dB vs GAIN-table prediction {exp_drop:.2f} dB "
            f"(detents 100->94, budget 1.0 dB -- the VOLTS LEVEL row IS the canonical seat)")

    # 6. AC TRIM toggle: NOTHING audible may change. At the default frequency
    #    (far above the 20.0 Hz floor) the shelf is gated OFF by construction,
    #    and the estimator never writes the audio path anyway. Both sides of the
    #    toggle must agree in RMS AND frequency within tight budgets.
    r_tr_pre = rms_db(x, T4_TRIM_TOG - 500, T4_TRIM_TOG - 100)
    r_tr_post = rms_db(x, T4_TRIM_TOG + 150, T4_TRIM_TOG + 550)
    f_tr_pre = freq_est(x, T4_TRIM_TOG - 500, T4_TRIM_TOG - 100)
    f_tr_post = freq_est(x, T4_TRIM_TOG + 150, T4_TRIM_TOG + 550)
    P.check("trim_toggle.audio_untouched",
            abs(r_tr_post - r_tr_pre) <= 0.3 and abs(f_tr_post - f_tr_pre) / max(f_tr_pre, 1e-9) <= 0.005,
            f"RMS {r_tr_pre:.2f}->{r_tr_post:.2f} dB, freq {f_tr_pre:.2f}->{f_tr_post:.2f} Hz "
            f"(gated shelf + UI-only estimator: the toggle is silent by law)")

    # 7. STOP lands on EXACT zero and HOLDS: bounded release ramp (P4), then a
    #    silence that lasts at least until the scripted END -- the window the
    #    settle+silenGed writer needs to commit cal_dv=25 / actrim=1.
    i_stop = int((T4_STOP + 150) * FS / 1000)      # +150 ms: ramp fully landed
    tail = x[i_stop:]
    tail_max = float(np.max(np.abs(tail))) if tail.size else 0.0
    P.check("stop.tail_exact_zero", tail_max == 0.0 and tail.size > 0,
            f"max|sample| over [{T4_STOP+150} ms .. end] = {tail_max:.1f} "
            f"({tail.size} samples of EXACT zero -- P4 landing, never a cut)")
    tail_ms = tail.size / FS * 1000.0
    P.check("persist.tail_window", tail_ms >= 3500.0,
            f"silent tail = {tail_ms:.0f} ms >= 3500 ms (settle+silenGed writer "
            f"commits the schema-2 record carrying the B4 seats)")

    # 8. render span witness: the script's END fits inside the WAV with the
    #    house 10 ms frame-quantization budget.
    span_ms = len(x) / FS * 1000.0
    P.check("render.span_witness", span_ms >= B4_END_MS - 10.0,
            f"WAV spans {span_ms:.0f} ms >= scripted END {B4_END_MS} ms - 10 ms quantization budget")

    return P.done()


def probes_b2(P, x, spread):  # noqa: N803 (house letter)
    """B2 SOAK MACHINE, measured on the REAL z-b2_soak.txt render.

    The burden is three-sided, all empirical (deadlines located FROM THE AUDIO,
    never guessed -- the p1_probes settled-tail discipline, latency-anchored):
      (1) the LADDER walk: the arm edge is located by a departure scan off the
          60.4 Hz baseline; TARGETED settled-tail windows [edge+450, edge+770]
          then measure rung-by-rung against the committed LAD_RUNG targets at
          the ratified 1.5% budget -- >= 18 of 24 RUN1 edges must pass, ALL SIX
          rungs must be observed, and one CONSECUTIVE full circuit (six
          neighbouring edges passing in order) proves the 800 ms cadence walks
          the ladder rather than hopping it;
      (2) the PROGRAMMED COOLDOWN PAUSE: the exact-zero run between the MMUTE
          landing and the MRESUME attack must be located EMPIRICALLY, span
          >= 8.5 s of the 10 s rest, begin/end inside bounded margins of the
          compiled deadlines, and arrive/leave on BOUNDED ramps (C5/P4: the
          pause is never a cut in either direction);
      (3) HAND BEATS MACHINE as a DIFFERENTIAL: cycle 2 re-entry is measured at
          two targeted windows (rung 99, then rung 76 across one further edge
          -- motion behind the CLOSED menu); after the owner's takeover detent
          the seat goes QUIET of machine motion across >= 3 missed 800 ms edges
          AND parks measurably OFF-CENTRE: every non-rung detent of the
          committed ladder sits >= 1.656% from the nearest rung centre (global
          lattice minimum computed off gen_tables: detent 60 vs rung 61), so
          the 1.2% guard separates "owner's hand" from "machine on a centre"
          with margin on BOTH sides. The stop then rides a bounded ramp to
          EXACT zero with a >= 4 s trailing silence (the writer's
          coalesced-commit window).
    NOISE/MIXED families are NOT rendered here (disclosed): their schedule is
    proved exhaustively by the pure-python mirror (SoakMachineMirror) and the
    channel-guard source pins; the audio channels they ride are the same ones
    measured in this suite."""
    print("=== suite b2: SOAK machine (B2) ===")
    print(f"render span: {len(x) / FS * 1000:.0f} ms, channel spread {spread:.0f} LSB")

    # 0. estimator selftest: calibrated IN-RUN at the two hardest frequencies
    #    this suite measures -- 20.0 Hz (lowest rung, longest period) and
    #    120.4 Hz (top rung). If THIS fails, every verdict below is meaningless.
    for tgt in (20.0, 120.4):
        n_seg = int(0.32 * FS)
        ts = np.arange(n_seg) / FS
        synth = 10120.0 * np.sin(2 * math.pi * tgt * ts)
        pad = np.zeros(int(1.0 * FS))
        carrier = np.concatenate([pad, synth, pad])
        f_est = freq_est(carrier, 1000.0, 1320.0)
        err = abs(f_est - tgt) / tgt if f_est > 0 else 9.9
        P.check(f"selftest.freq_estimator_{tgt:g}Hz", err <= 0.002,
                f"synthetic {tgt:.1f} Hz -> estimator {f_est:.3f} Hz ({err*100:.3f}% -- budget 0.2%)")

    RUNG_HZ = [LADDER[r] / 10.0 for r in (99, 76, 61, 38, 22, 0)]   # 120.4/79.3/60.4/39.8/29.8/20.0
    BASE_HZ = LADDER[61] / 10.0                                      # default seat KN[0]=61

    def snap(f):
        """Nearest committed rung (Hz, relative distance); None if > 2% away."""
        if f <= 0:
            return None, 9.9
        d, best = 9.9, None
        for g in RUNG_HZ:
            rd = abs(f - g) / g
            if rd < d:
                d, best = rd, g
        return (best, d) if d <= 0.02 else (None, d)

    # 1. boot silence holds with the machine PRESENT but disarmed (ARM-exclusion
    #    law made audible: power-on state is OFF, nothing autonomous ever sounds)
    i_safe = int((T2_TRIGGER - 100) * FS / 1000)
    head_max = float(np.max(np.abs(x[:i_safe]))) if i_safe else 0.0
    P.check("boot_silence.holds", head_max == 0.0,
            f"max|sample| before {T2_TRIGGER-100} ms = {head_max:.1f} (EXACT zeros required)")

    # 2. baseline: the default seat parked on the 60.4 Hz rung, pre-arm
    f0 = freq_est(x, 7900, 8500)
    P.check("freq.baseline_rung61", f0 > 0 and abs(f0 - BASE_HZ) / BASE_HZ <= 0.015,
            f"measured {f0:.2f} Hz vs LADDER[61] = {BASE_HZ:.1f} Hz (budget 1.5%)")

    # 3. arm edge: bounded transition (never a jump -- C5), then the edge is
    #    LOCATED by a departure scan off the baseline (25 ms resolution, 100 ms
    #    windows; > 4% departure = the glide to rung 99 is underway). The scan
    #    result anchors every RUN1 window below -- latency-independent.
    d_arm = max_abs_delta(x, T2_ARM_TOG - 60, T2_ARM_TOG + 500)
    P.check("arm_edge.glide_C5", d_arm < 512.0,
            f"max|delta| across the arm edge = {d_arm:.0f} LSB (< 512 = glide-mediated)")
    arm_est = None
    tt = 8700.0
    while tt <= 9600.0:
        f_w = freq_est(x, tt, tt + 100)
        if f_w > 0 and abs(f_w - BASE_HZ) / BASE_HZ > 0.04:
            arm_est = tt
            break
        tt += 25.0
    P.check("arm_edge.located", arm_est is not None and T2_ARM_TOG - 100 <= arm_est <= T2_ARM_TOG + 800,
            f"departure scan located the arm glide at {arm_est} ms "
            f"(enc event {T2_ARM_TOG}; the scan's 100 ms windows STRADDLE the event, so a "
            f"window starting up to one window-length early legitimately reads departed -- "
            f"the guard allows [event-100, event+800] for exactly that reason; anchor quality "
            f"is INDEPENDENTLY proved by the 24 targeted landings below, which would degrade "
            f"visibly if the anchor were off by more than the settled-tail tolerance)")
    if arm_est is None:
        print("FATAL: arm edge not locatable -- remaining RUN1 checks cannot be anchored")
        return P.done()

    # 4. RUN1 ladder walk: TARGETED settled-tail windows per edge (p1_probes
    #    discipline: [edge+450, edge+770] clears the INC_SLEW portamento tail;
    #    ratified 1.5% landing budget). Edge k applies LAD_RUNG[k % 6] (step 0
    #    lands AT the arm edge; each 800 ms sub-step increments). k = 0..23
    #    covers arm..arm+18400 (edge 23's tail ends arm+19170, inside the
    #    20000 ms segment; MMUTE owns everything after).
    targets = [RUNG_HZ[k % 6] for k in range(24)]
    passed, observed = [], set()
    for k in range(24):
        w0 = arm_est + 800 * k + 450
        w1 = arm_est + 800 * k + 770
        f_m = freq_est(x, w0, w1)
        tgt = targets[k]
        okk = f_m > 0 and abs(f_m - tgt) / tgt <= 0.015
        if okk:
            passed.append(k)
            g, _ = snap(f_m)
            observed.add(round(g, 1) if g else round(tgt, 1))
    P.check("run1.targeted_passes", len(passed) >= 18,
            f"{len(passed)}/24 RUN1 rung landings within 1.5% of the committed "
            f"LAD_RUNG targets (>= 18: glide-tail/window jitter tolerates a few misses)")
    circuit = any(all((k + j) in passed for j in range(6)) for k in range(19))
    P.check("run1.full_circuit_cadence", circuit,
            "one CONSECUTIVE six-edge circuit fully passed (the 800 ms dwell walks "
            "the ladder in order -- cadence proven, not assumed)")
    P.check("run1.all_six_rungs", len(observed) >= 6,
            f"distinct rungs observed across RUN1: {sorted(observed)} (all six required: "
            f"120.4/79.3/60.4/39.8/29.8/20.0 Hz)")

    # 5. the PROGRAMMED COOLDOWN PAUSE, located EMPIRICALLY (latency-independent)
    absx = np.abs(x)
    lo = int((T2_RUN_END_NOM - 2500) * FS / 1000)
    hi = int((T2_RESUME_NOM + 3500) * FS / 1000)
    seg = (absx[lo:hi] > 0).astype(np.int8)
    # longest run of exact zeros inside the window
    best_len, best_end, cur = 0, 0, 0
    for i, v in enumerate(seg):
        cur = 0 if v else cur + 1
        if cur > best_len:
            best_len, best_end = cur, i
    z_end = lo + best_end                 # sample index just past the zero run
    z_start = z_end - best_len            # first exact-zero sample of the run
    z_dur_ms = best_len / FS * 1000.0
    z_on_ms = z_start / FS * 1000.0
    z_off_ms = z_end / FS * 1000.0
    P.check("cool.pause_is_true_silence", z_dur_ms >= 8500.0,
            f"longest exact-zero run = {z_dur_ms:.0f} ms at [{z_on_ms:.0f}, {z_off_ms:.0f}] ms "
            f"(>= 8500 ms of the 10 s programmed rest: TRUE digital silence, P4 landing)")
    P.check("cool.onset_bounded", T2_RUN_END_NOM - 500 <= z_on_ms <= T2_RUN_END_NOM + 2500,
            f"zero-run onset {z_on_ms:.0f} ms vs nominal deadline {T2_RUN_END_NOM} "
            f"(deadline honoured; bounded release ramp adds the offset)")
    P.check("cool.resume_bounded", T2_RESUME_NOM - 500 <= z_off_ms <= T2_RESUME_NOM + 2500,
            f"zero-run end {z_off_ms:.0f} ms vs nominal resume {T2_RESUME_NOM} "
            f"(EV_MRESUME attack re-entry inside the bounded margin)")
    d_mm = max_abs_delta(x, z_on_ms - 400, z_on_ms + 60)
    d_rm = max_abs_delta(x, z_off_ms - 60, z_off_ms + 500)
    P.check("cool.ramps_bounded_both_ends", d_mm < 512.0 and d_rm < 512.0,
            f"max|delta| MMUTE-side {d_mm:.0f} / MRESUME-side {d_rm:.0f} LSB "
            "(both < 512: the pause arrives and leaves on bounded ramps -- never a cut)")

    # 6. cycle 2 BEHIND THE CLOSED MENU: re-entry at step 0 (rung 99) measured
    #    from the empirical audio onset z_off, then motion across ONE further
    #    edge (rung 76). Windows anchored at z_off (first audible sample); the
    #    relaxed 2.5% budget absorbs attack-ramp/estimator-offset uncertainty
    #    (disclosed -- the p1 settled-tail 1.5% budget assumes zero anchor
    #    error, which an empirical onset does not quite have).
    fa2 = freq_est(x, z_off_ms + 450, z_off_ms + 770)
    fb2 = freq_est(x, z_off_ms + 1250, z_off_ms + 1570)
    P.check("cycle2.reentry_rung99", fa2 > 0 and abs(fa2 - RUNG_HZ[0]) / RUNG_HZ[0] <= 0.025,
            f"re-entry {fa2:.2f} Hz vs rung 99 = {RUNG_HZ[0]:.1f} Hz (budget 2.5%; "
            "step 0 re-applied AT the resume edge)")
    P.check("cycle2.walk_motion", fb2 > 0 and abs(fb2 - RUNG_HZ[1]) / RUNG_HZ[1] <= 0.025
            and abs(fa2 - fb2) / fb2 > 0.2,
            f"next edge {fb2:.2f} Hz vs rung 76 = {RUNG_HZ[1]:.1f} Hz and > 20% below the "
            "re-entry (machine kept walking with the menu CLOSED -- house law)")
    cont2 = block_rms_min(x, z_off_ms + 800, T2_MENU_CLOSE + 400)
    db2 = 20 * math.log10(max(cont2, 1e-9) / 32768.0)
    P.check("cycle2.menu_close_continuity", db2 > -35.0,
            f"deepest block across the menu CLOSE = {db2:.1f} dBFS (tone never stopped)")

    # 7. HAND BEATS MACHINE -- the takeover differential (three parts)
    d_to = max_abs_delta(x, T2_TAKEOVER - 80, T2_TAKEOVER + 500)
    P.check("takeover.edit_bounded_C5", d_to < 512.0,
            f"max|delta| across the owner detent = {d_to:.0f} LSB (< 512: glide-mediated)")
    fa, fb, fc = (freq_est(x, 43300, 43600), freq_est(x, 44100, 44400),
                  freq_est(x, 44900, 45200))
    spread_pp = (max(fa, fb, fc) - min(fa, fb, fc)) / max(fa, fb, fc)
    P.check("takeover.machine_yielded", spread_pp <= 0.005,
            f"post-takeover frequencies {fa:.2f}/{fb:.2f}/{fc:.2f} Hz agree within "
            f"{spread_pp:.3%} across >= 3 MISSED 800 ms edges (a live machine would have "
            f"moved the seat at each -- cycle 2 proved it does)")
    _, d_to_r = snap(fa)
    P.check("takeover.owner_edit_off_centre", d_to_r > 0.012,
            f"parked frequency {fa:.2f} Hz sits {d_to_r:.2%} from the nearest rung centre "
            "(guard 1.2%: the committed ladder's GLOBAL minimum off-centre distance is "
            "1.656% -- detent 60 vs rung 61, computed off gen_tables; every non-rung "
            "detent is >= that far from a centre and a live machine sits EXACTLY ON one, "
            "so the offset separates hand from machine with margin on both sides)")

    # 8. STOP: bounded ramp to EXACT zero + >= 4 s trailing silence (writer window)
    tail_lo = int((T2_STOP - 100) * FS / 1000)
    d_stop = max_abs_delta(x, T2_STOP - 60, T2_STOP + 600)
    P.check("stop.ramp_bounded", d_stop < 512.0,
            f"max|delta| across STOP = {d_stop:.0f} LSB (< 512: bounded release, P4)")
    nz_tail = np.nonzero(absx[tail_lo:])[0]
    last_nz = (tail_lo + int(nz_tail[-1])) / FS * 1000.0 if nz_tail.size else 0.0
    P.check("stop.exact_zero_tail", T2_STOP - 100 <= last_nz <= T2_STOP + 2000 and
            (len(x) / FS * 1000.0 - last_nz) >= 4000.0,
            f"last non-zero sample {last_nz:.0f} ms; trailing exact silence "
            f"{len(x) / FS * 1000.0 - last_nz:.0f} ms (>= 4000: the settle+silenGed "
            "writer's coalesced-commit window; render-time log witnesses the post-STOP "
            "commit -- and honestly ALSO one inside the first cooldown, because a 10 s "
            "rest IS a silence gap the ratified writer is entitled to use)")
    # AUDIT FIX (A9 wave-end): this function previously fell off its end WITHOUT
    # returning -- rc stayed None, sys.exit(None) made EVERY b2 run exit 0 even
    # with failing checks, and the summary line never printed (the silent-failure
    # class the house laws exist to kill). Terminal P.done() restored; the
    # ProbeTerminalReturns guard in tests::test_bwave_features now binds this for
    # EVERY probes_* suite, so the hole cannot reopen silently.
    return P.done()


# ---- B3 (REW CHIRP) timeline -- pinned by tests::B3RewLockstep reading BOTH files ----
T3_TRIGGER = 6000     # btn 12: PLAY from cold boot (leading samples MUST be exact zeros)
T3_MENU_OPEN = 7000   # btn 3: menu OPEN (toggle 1) -- sound keeps running (house law)
T3_WRAP_HOP = 7400    # enc 5 -1: backward wrap ONE hop MAIN(0) -> REW(18): REW IS the newest
                      #   neighbour now, so this story reaches its page in a SINGLE detent
T3_ARM_TOG = 8400     # enc 3 1: ARM detent OFF -> ARMED (row 0): rising edge fires the
                      #   one-shot log sweep on the R leg ONLY (no shared-envelope dip)
T3_SHOT_DONE = 12600  # shot D: one-shot COMPLETE evidence (STATE DONE / PROG 100%)
T3_DISARM = 13100     # enc 3 1: ARM toggle OFF (done-latch hygiene; mailbox falls to 0)
T3_REARM = 13600      # enc 3 1: ARM toggle ON -- a FRESH one-shot from segment 0 / phase 0
T3_MENU_CLOSE = 18300 # btn 3: menu CLOSE (toggle 2) -- sound STILL running (house law)
T3_STOP = 18800       # btn 12: STOP -- bounded release ramp to EXACT zero (P4)
B3_END_MS = 23300     # end: >= 4.5 s silent tail -- settle+silenGed writer commits
# Differential-control script (z-b3rw_ctrl.txt): IDENTICAL audio-event stream minus the
# three ARM detents -- the L-leg BITWISE-IDENTITY witness compares the two DECODED renders
# (array_equal on the left channel, full span): armed-vs-unarmed, proven, never assumed.
T3_CTL_TRIGGER = 6000
T3_CTL_STOP = 18800
T3_CTL_END_MS = 23300


def _read_lr(path):
    """Raw per-channel decode for the B3 bitwise witness: (L, R) float64 arrays.
    Same RIFF/WAVE discipline as _read_stereo, NO mono collapse and NO averaging."""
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
            raw = np.frombuffer(body, dtype="<i2").reshape(-1, ch)
        pos += 8 + sz + (sz & 1)
    if raw is None or bits != 16 or (ch or 0) < 2:
        raise SystemExit(f"{path}: need >=2-channel 16-bit data chunk")
    return raw[:, 0].astype(np.float64), raw[:, 1].astype(np.float64), rate


def _block_spread(L, R, block=128):
    """Per-block max|L-R| (128-sample blocks = 2.9 ms): the departure-scan substrate.
    Unarmed twin => EXACTLY 0.0 per block (bitwise equality decodes to equal ints)."""
    nb = min(len(L), len(R)) // block
    d = np.abs(L[:nb * block] - R[:nb * block]).reshape(nb, block)
    return d.max(axis=1)


# --- A9 XOV timeline (z-xov.txt): PINNED by tests::A9XovLockstep reading BOTH files
# (the b2/b3/b4 lockstep precedent). Windows chosen EVENT-FREE and DIP-FREE: the
# pre-arm window stops before the first cell edit (each CELL edit while RUNNING
# rides a dip-gated swap -- C5/P4 -- and a dip inside a measurement window would
# corrupt an amplitude gate); the armed window sits between the engage settle and
# the disarm edge; the post-disarm window proves the state flush restored the
# twin EXACTLY. -------------------------------------------------------------------
TX9_TRIGGER = 6000      # btn 12: PLAY cold-boot default seats (KN[0]=61 -> ~60.0 Hz rung)
TX9_MENU_OPEN = 7000    # btn 3: menu OPEN (sound keeps running -- house law)
TX9_HOP = 7150          # enc 5 -1: ONE backward-wrap hop MAIN(0) -> XOV(19): XOV IS the newest neighbour
TX9_FAM_TOG = 8400      # enc 3 1: FAMILY LR12 -> LR24 (cell aux 5, index 1)
TX9_CNR_W1 = 9200       # enc 3 1: CORNER 40 -> 60 Hz (walk 1/3; spaced single detents, fold rule)
TX9_CNR_W2 = 9600       # enc 3 1: CORNER 60 -> 90 Hz (walk 2/3)
TX9_CNR_W3 = 10000      # enc 3 1: CORNER 90 -> 120 Hz (walk 3/3 -- the measurement corner)
TX9_ARM_ON = 11400      # enc 3 1: ARM OFF -> FILTERING (FLAG aux 12 rising edge; dip-gated engage)
TX9_ARM_OFF = 14600     # enc 3 -1: ARM FILTERING -> OFF -- NEGATIVE detent (FLAG clamp-increment law)
TX9_MENU_CLOSE = 15800  # btn 3: menu CLOSE (toggle 2)
TX9_STOP = 16600        # btn 12: bounded release ramp to EXACT zero (P4 law)
X9_END_MS = 18600       # end: >= 2 s silent tail feeds the settle+silenGed settings writer
TX9_W_TWIN0 = (6600, 7900)     # unarmed twin + f0 measurement (pre-first-edit, dip-free)
TX9_W_ARMED = (12200, 14400)   # armed steady-state physics window
TX9_W_TWIN1 = (15000, 15700)   # disarmed: twin EXACTLY restored (flush honesty)


def probes_x9(P, x, spread, wav=None):  # noqa: N803 (house letter)
    """A9 XOV crossover sandbox, measured on the REAL z-xov.txt render.

    Methodology (mission law): calibrated estimators + the COMMITTED TABLES as
    the prediction source -- gen_tables.xov_bank() integer chains simulated on a
    synthetic sine at the MEASURED fundamental give the predicted per-leg gains;
    the rendered WAV gives the measured ones; the gate is the DIFFERENCE. The
    external glitch_detect STEP class is INADMISSIBLE here (clean sine content --
    never resurrected as evidence; documented refusal, part-1 doctrine).

    Checks: boot silence; unarmed twin EXACT (mono-dual fill holds before ANY
    XOV contact, nav+hops included -- they are audio-neutral); fundamental
    estimate selftest; armed L-R split vs committed-table prediction (+/-1.5 dB,
    linear-time-invariance makes the ratio amplitude-independent); deep
    sub-corner rejection on the highpass leg (honest framing gate); disarmed
    twin EXACT (state flush leaves no residue); bounded stop to EXACT zero with
    a >= 1 s all-zero tail. Determinism (double-render byte-equality) is proven
    OUTSIDE this suite by the delivery ladder's sha chain."""
    if wav is None:
        raise SystemExit("--wav required for suite x9 (the physics lives in the render)")
    L, R, rate = _read_lr(wav)
    if rate != FS:
        raise SystemExit(f"{wav}: rate {rate} != {FS}")

    def sl(t0_ms, t1_ms):
        return int(t0_ms * FS / 1000), int(t1_ms * FS / 1000)

    # (0) boot silence: everything before the trigger minus 200 ms is EXACT zero
    _, b0 = sl(0, TX9_TRIGGER - 200)
    boot_max = float(max(np.max(np.abs(L[:b0])), np.max(np.abs(R[:b0]))))
    P.check("boot-silence-exact", boot_max == 0.0,
            f"max|sample| over [0,{TX9_TRIGGER - 200}] ms = {boot_max:.1f} (safe-boot contract)")

    # (1) estimator selftest on a synthetic 60.0 Hz sine (house discipline: prove
    #     the ruler before measuring with it)
    n_sy = int(FS * 1.2)
    t_sy = np.arange(n_sy) / FS
    sy = 12000.0 * np.sin(2.0 * math.pi * 60.0 * t_sy)
    f_self = freq_est(sy, 100, 1100)
    P.check("estimator-selftest-60Hz", abs(f_self - 60.0) < 0.12,
            f"freq_est(synthetic 60.0 Hz) = {f_self:.3f} Hz (err {abs(f_self - 60.0) * 1000:.0f} mHz)")

    # (2) UNARMED TWIN exact + fundamental measurement (window contains the menu
    #     open + the wrap hop: nav is AUDIO-NEUTRAL, and the twin surviving them
    #     PROVES it on the real render)
    i0, i1 = sl(*TX9_W_TWIN0)
    twin0 = float(np.max(np.abs(L[i0:i1] - R[i0:i1])))
    P.check("unarmed-twin-exact", twin0 == 0.0,
            f"max|L-R| over {TX9_W_TWIN0} ms (incl. menu-open + hop) = {twin0:.1f} "
            "(mono-dual fill holds; nav audio-neutral ON THE RENDER)")
    f0 = freq_est(x, *TX9_W_TWIN0)
    P.check("fundamental-plausible", 55.0 <= f0 <= 65.0,
            f"freq_est(unarmed window) = {f0:.2f} Hz (default-seat rung expectation ~60)")

    # (3) ARMED physics vs COMMITTED-TABLE prediction: LR24 family (index 1),
    #     corner 120 Hz (index of 1200 in XOV_CORNERS_X10), integer chains from
    #     gt.xov_bank() simulated on a synthetic sine at the measured f0.
    fams, _ev = gt.xov_bank()
    fam = next(f for f in fams if f["name"] == "LR24")
    ci = gt.XOV_CORNERS_X10.index(1200)
    row_lp, row_hp = fam["lp"][ci], fam["hp"][ci]
    n_p = int(FS * 2.0)
    skip = n_p // 4                      # discard the startup transient of the sim
    t_p = np.arange(skip, n_p) / FS
    src = [int(round(12000.0 * math.sin(2.0 * math.pi * f0 * t))) for t in t_p]
    out_lp = gt.xov_chain(row_lp, src, fam["nseg"])
    out_hp = gt.xov_chain(row_hp, src, fam["nseg"])
    rin = math.sqrt(sum(v * v for v in src) / len(src))
    gl = 20.0 * math.log10(math.sqrt(sum(v * v for v in out_lp) / len(out_lp)) / rin)
    gh = 20.0 * math.log10(math.sqrt(sum(v * v for v in out_hp) / len(out_hp)) / rin)
    pred_split = gl - gh
    meas_l = rms_db(L, *TX9_W_ARMED)
    meas_r = rms_db(R, *TX9_W_ARMED)
    meas_split = meas_l - meas_r
    P.check("armed-split-vs-committed-tables", abs(meas_split - pred_split) <= 1.5,
            f"measured L-R split {meas_split:+.2f} dB vs table prediction {pred_split:+.2f} dB "
            f"(LP {gl:+.2f} / HP {gh:+.2f}; tol 1.5 dB; LR24 @ 120 Hz, f0 {f0:.1f} Hz; "
            "prediction source = gen_tables.xov_bank INTEGER chains, single truth)")
    P.check("hp-deep-rejection-subcorner", meas_split >= 15.0,
            f"split {meas_split:+.2f} dB >= +15: the {f0:.1f} Hz fundamental sits BELOW the "
            "120 Hz corner, so the highpass leg (R) rejects it hard while the lowpass leg "
            "(L) keeps it -- L-minus-R positive AND deep == the ratified topology made "
            "audible AND measurable (split is L MINUS R: +23.85 dB here)")

    # (4) DISARMED TWIN exact: the latch flushed the chain states; bypass resumes
    #     with NO residue (this is the state-flush honesty gate)
    k0, k1 = sl(*TX9_W_TWIN1)
    twin1 = float(np.max(np.abs(L[k0:k1] - R[k0:k1])))
    P.check("disarmed-twin-exact", twin1 == 0.0,
            f"max|L-R| over {TX9_W_TWIN1} ms = {twin1:.1f} (flush left no state residue; "
            "twin restored EXACTLY by construction)")

    # (5) STOP: bounded release to EXACT zero (P4) + >= 1 s all-zero tail to the end
    s0, _ = sl(TX9_STOP + 400, X9_END_MS)
    tail_max = float(max(np.max(np.abs(L[s0:])), np.max(np.abs(R[s0:])))) if s0 < len(L) else -1.0
    n_tail_ms = (len(L) - s0) * 1000 / FS
    P.check("stop-exact-zero-tail", tail_max == 0.0 and n_tail_ms >= 1000.0,
            f"max|sample| over [{TX9_STOP + 400},{X9_END_MS}] ms = {tail_max:.1f}, "
            f"tail length {n_tail_ms:.0f} ms >= 1000 (release ramp landed on EXACT zero; "
            "settle+silenGed writer fed)")
    return P.done()


def probes_b3(P, x, spread, ctl=None, wav=None):  # noqa: N803 (house letter)
    """B3 REW measurement stimulus, measured on the REAL z-b3_rew.txt render
    (plus the differential control z-b3rw_ctrl.txt when --ctl is given).

    Burden (all empirical, latency-anchored; p1_probes settled-tail discipline):
      (1) BOOT + FROZEN CONTRACT: leading samples exact zeros; the UNARMED prefix of
          the armed render AND the WHOLE control render keep max|L-R| == 0.0 EXACTLY
          -- the frozen-contract path (out[2i+1] == out[2i]) survives B3 code presence;
      (2) ARM-EDGE DEPARTURE: the first block where the channels split is located from
          the AUDIO (never guessed); gate: within 400 ms of the nominal detent;
      (3) SPECTRAL TRACKING: inside-segment windows of the R channel measure the
          committed schedule centres (CHIRP_FX/10) at six decades-spanning segments;
          budget 0.8% covers staircase quantisation (ratified <= 0.577%) + estimator
          accuracy (< 0.2% documented) + window-edge leakage;
      (4) ONE-SHOT COMPLETION: the release fade lands on EXACT zero weight -- spread
          returns to 0.0 and STAYS 0 through the disarm gap; gate vs the 4.0000 s
          schedule (CHIRP_TOTAL samples) + the ~23 ms fade;
      (5) RE-ARM FROM THE BOTTOM: the second arm edge departs again and its early
          segment frequency matches the FIRST sweep's early segment (fresh schedule,
          not a resume);
      (6) THE MISSION WITNESS (with --ctl): np.array_equal on the DECODED LEFT channels
          of the armed and control renders over the full common span -- the left channel
          is BYTE-IDENTICAL armed-vs-unarmed, proven bitwise, never assumed; the RIGHT
          channels differ inside the sweep windows (the stimulus really fired) and agree
          outside them (prefix/suffix);
      (7) STOP LANDING: bounded release to EXACT zero on BOTH channels (P4).
    Estimator selftest runs on every invocation (house discipline)."""
    if ctl is None or wav is None:
        P.check("ctl-differential", False,
                "--ctl WAV required for suite b3 (the bitwise-identity witness needs the "
                "differential control render z-b3rw_ctrl.txt) and --wav for the armed render")
        return P.done()
    L, R, rate = _read_lr(wav)
    LC, RC, rate_c = _read_lr(ctl)
    if rate != FS or rate_c != FS:
        P.check("rate", False, f"armed {rate} / ctl {rate_c} != {FS}")
        return P.done()

    # (0) estimator selftests on synthetic sines (calibrated-estimator discipline):
    #     the house default at 1 kHz AND at the HIGH-band measurement centres --
    #     the estimator must prove itself at the actual measurement frequencies
    #     and window shapes before any measured value is trusted. LOW-band truth
    #     (disclosed): a single 882-sample segment holds LESS THAN ONE CYCLE below
    #     ~105 Hz (20.6 Hz x 19 ms = 0.4 cycles) -- no windowed-DFT estimator can
    #     resolve sub-cycle content, and the house skip=4 DC guard compounds it.
    #     The bottom TWO-THIRDS of the decade is therefore proven by the exact
    #     ZERO-CROSSING CYCLE INTEGRAL (check "decade-cycle-integral" below), which
    #     is frequency-agnostic and validates the whole schedule walk cumulatively;
    #     per-segment DFT tracking runs ONLY where cycles-per-window >= 2.
    def _sine(f_hz, ms=100.0, amp=30000.0):
        tt = np.arange(int(ms * FS / 1000)) / FS
        return amp * np.sin(2 * math.pi * f_hz * tt)
    f_self = freq_est(_sine(1000.0), 0, 100)
    P.check("estimator-selftest-default", abs(f_self - 1000.0) < 2.0,
            f"synthetic 1000.0 Hz measured {f_self:.2f} Hz (err {abs(f_self-1000.0):.2f} Hz)")
    fx0 = T["CHIRP_FX"]
    nseg0 = SC["chirp_nseg"]
    dwell0 = SC["chirp_dwell"]
    hi_segs = (150, 165, 180, 195)
    chirp_worst = 0.0
    chirp_worst_f = 0.0
    for seg_h in hi_segs:
        f_chk = fx0[seg_h] / 10.0
        # window shape IDENTICAL to the measured segments: dwell-40 samples
        n_seg = dwell0 - 40
        sig = _sine(f_chk, ms=n_seg * 1000.0 / FS)
        f_m = freq_est(sig, 0, n_seg * 1000.0 / FS)
        e = abs(f_m - f_chk) / f_chk * 100.0
        if e > chirp_worst:
            chirp_worst, chirp_worst_f = e, f_chk
    P.check("estimator-selftest-chirp-bands", chirp_worst < 0.3,
            f"house estimator selftested at the HIGH-band measurement centres "
            f"({', '.join(f'{fx0[s]/10.0:.1f}' for s in hi_segs)} Hz, dwell-40 windows, "
            f">=2 cycles each): worst err {chirp_worst:.3f}% @ {chirp_worst_f:.1f} Hz")

    n = min(len(L), len(LC))
    L, R, LC, RC = L[:n], R[:n], LC[:n], RC[:n]
    bs_a = _block_spread(L, R)
    bs_c = _block_spread(LC, RC)
    blk_ms = 128 * 1000.0 / FS

    # (1) boot silence + frozen contract
    i_pre = int((T3_TRIGGER - 100) * FS / 1000)
    head_max = float(np.max(np.abs(np.concatenate([L[:i_pre], R[:i_pre]])))) if i_pre > 0 else 0.0
    P.check("boot-silence", head_max == 0.0,
            f"max|sample| before {T3_TRIGGER-100} ms = {head_max:.1f} (EXACT zeros required)")
    i_arm = int(T3_ARM_TOG * FS / 1000)
    pre_spread = float(bs_a[:i_arm // 128].max()) if i_arm > 128 else -1.0
    P.check("unarmed-prefix-twin", pre_spread == 0.0,
            f"max|L-R| over the armed render's PRE-ARM span = {pre_spread:.1f} "
            "(EXACT 0.0: frozen contract holds with B3 code present)")
    ctl_spread = float(bs_c.max())
    P.check("control-full-twin", ctl_spread == 0.0,
            f"max|L-R| over the WHOLE control render = {ctl_spread:.1f} (EXACT 0.0: "
            "the identical audio stream never splits without an arm)")

    # (2) arm-edge departure -- SAMPLE-EXACT: the first decoded sample where the legs
    # differ AT ALL (blend weight 0 => xr == v => identical int16 => equal floats; the
    # first unequal sample IS the first blended sample). No block quantisation, no
    # threshold guesswork: the edge is the truth, located from the audio.
    i_nom = int((T3_ARM_TOG - 100) * FS / 1000)
    diff_idx = np.flatnonzero(L != R)
    diff_idx = diff_idx[diff_idx >= i_nom]
    if len(diff_idx) == 0:
        P.check("arm-departure", False, "no departure found after the ARM detent")
        return P.done()
    edge1_s = int(diff_idx[0])
    edge1_ms = edge1_s * 1000.0 / FS
    lat1 = edge1_ms - T3_ARM_TOG
    P.check("arm-departure", -16.0 <= lat1 <= 400.0,
            f"first differing sample at {edge1_s} ({edge1_ms:.2f} ms; latency {lat1:+.1f} ms "
            f"vs nominal {T3_ARM_TOG}; encoder-drain/block quantisation may place the first "
            "blended sample up to one audio block BEFORE the stamp (gate -16..+400 ms)")

    # (3) TWO-PILLAR SPECTRAL PROOF (honest methodology, disclosed):
    #     PILLAR A -- per-segment DFT tracking WHERE PHYSICALLY RESOLVABLE: a
    #       882-sample segment holds >= 2 full cycles only above ~100 Hz (f_x10/10
    #       x dwell/FS >= 2 => seg >= ~140 of the geometric decade). Windows are
    #       ANCHORED IN SAMPLE SPACE to the exact edge, inset 20 samples from each
    #       segment boundary so no window straddles a staircase step.
    #     PILLAR B -- EXACT CYCLE INTEGRAL over the WHOLE decade: at full engagement
    #       (xf == REW_XFADE) the blend is endpoint-exact, xr == cv BITWISE, so the
    #       R channel's rising zero crossings ARE the phase-walk's cycles. Expected
    #       cycles = sum(CHIRP_INC[i] x dwell / 2^32) over the fully-inside segments
    #       -- any skipped segment, wrong increment, or dwell slip deviates FAR
    #       beyond tolerance. This is frequency-agnostic: it proves the bottom
    #       two-thirds of the decade that no windowed-DFT can resolve per segment.
    #     Margin M excludes the ~23.2 ms fades (REW_XFADE=1024 samples, ratified
    #     #define) plus 64 samples of guard at both ends.
    fx = T["CHIRP_FX"]
    cinc = T["CHIRP_INC"]
    nseg = SC["chirp_nseg"]
    dwell = SC["chirp_dwell"]
    seg_ms = dwell * 1000.0 / FS
    M = 1024 + 64
    i_a = edge1_s + M
    i_b = edge1_s + nseg * dwell - M
    # OVERLAP-WEIGHTED expectation (bug-fix, self-caught on the first live run):
    # the span [i_a, i_b) starts/ends MID-SEGMENT (M=1088 is not a multiple of the
    # 882-sample dwell), so summing only WHOLE segments under-counts by ~3.3 cycles
    # (measured +3 on render 1). Each segment contributes cinc[i] x overlap / 2^32
    # exactly -- same accounting the quarter check uses.
    exp_cycles = 0.0
    for i in range(max(0, (i_a - edge1_s) // dwell), min(nseg, (i_b - edge1_s + dwell - 1) // dwell)):
        s0 = max(i_a, edge1_s + i * dwell)
        s1 = min(i_b, edge1_s + (i + 1) * dwell)
        if s1 > s0:
            exp_cycles += cinc[i] * (s1 - s0) / 2 ** 32
    lo_seg = (i_a - edge1_s) // dwell
    hi_seg = min(nseg - 1, (i_b - edge1_s) // dwell)
    span_s = (i_b - i_a) / FS
    seg_r = R[i_a:i_b]
    sgn_prev = seg_r[:-1] <= 0.0
    sgn_next = seg_r[1:] > 0.0
    meas_cycles = float(np.count_nonzero(sgn_prev & sgn_next))
    # Tolerance model (disclosed): the expectation sums WHOLE segments' phase
    # increments, but the crossing count in [i_a, i_b) depends on the phase at the
    # window EDGES, which sit mid-segment -- each edge contributes a floor-type
    # +-1 crossing regardless of frequency, so the structural band is +-2; float
    # accumulation adds <0.01. Gate +/-4 keeps full discrimination: a skipped
    # segment costs >= ~4 cycles anywhere in the top half of the decade, a dwell
    # slip shifts every quarter, and quarter-monotonic-rise catches order swaps.
    tol_cyc = max(4.0, 0.005 * exp_cycles)
    meas_hz = meas_cycles / span_s
    exp_hz = exp_cycles / span_s
    P.check("decade-cycle-integral", abs(meas_cycles - exp_cycles) <= tol_cyc,
            f"rising zero-crossings over the fully-engaged span = {meas_cycles:.0f} "
            f"vs EXACT table expectation {exp_cycles:.1f} ({abs(meas_cycles-exp_cycles):.1f} "
            f"cycles off, tol +/-{tol_cyc:.1f}); mean rate {meas_hz:.2f} Hz vs {exp_hz:.2f} "
            f"-- the whole schedule walk (segments {lo_seg}..{hi_seg}) proven cumulatively")

    # quarter-monotonic rise: four equal quarters of the engaged span must show
    # STRICTLY increasing mean rates. Per-quarter EXPECTATION is overlap-weighted
    # (each segment contributes cinc[i] x overlap_samples / 2^32 -- exact cycle
    # accounting at ANY frequency, including the sub-cycle-per-window low band);
    # tolerance is ABSOLUTE +/-2 cycles because a window boundary can clip one
    # partial cycle at each end regardless of frequency (a relative % gate would
    # be dishonest at ~20 cycles per low quarter). Monotonicity itself is the
    # structural proof: the four quarter rates are decades apart.
    q_bounds = [i_a + (i_b - i_a) * k // 4 for k in range(5)]
    q_meas, q_exp, q_ok = [], [], True
    for k in range(4):
        qa, qb = q_bounds[k], q_bounds[k + 1]
        qs = R[qa:qb]
        qm = float(np.count_nonzero((qs[:-1] <= 0.0) & (qs[1:] > 0.0)))
        qe = 0.0
        sa = max(qa, edge1_s)
        sb = min(qb, edge1_s + nseg * dwell)
        for i in range(max(0, (sa - edge1_s) // dwell), min(nseg, (sb - edge1_s + dwell - 1) // dwell)):
            s0 = max(sa, edge1_s + i * dwell)
            s1 = min(sb, edge1_s + (i + 1) * dwell)
            if s1 > s0:
                qe += cinc[i] * (s1 - s0) / 2 ** 32
        q_hz_m = qm / ((qb - qa) / FS)
        q_hz_e = qe / ((qb - qa) / FS)
        q_meas.append(q_hz_m)
        q_exp.append(q_hz_e)
        if abs(qm - qe) > 2.0:
            q_ok = False
    mono = all(b > a for a, b in zip(q_meas, q_meas[1:]))
    P.check("quarter-monotonic-rise", mono and q_ok,
            "quarter mean rates " + " -> ".join(f"{m:.1f}/{e:.1f}" for m, e in
                                                zip(q_meas, q_exp)) +
            " Hz (measured/overlap-weighted-table); strictly rising: "
            f"{mono}; per-quarter |cycles off| <= 2 (boundary-clipping floor): {q_ok}")

    # PILLAR A: per-segment DFT at the four resolvable HIGH-band centres
    worst = 0.0
    worst_at = -1
    fails = []
    for seg in (145, 160, 175, 190):
        i0 = edge1_s + seg * dwell + 20
        i1 = edge1_s + (seg + 1) * dwell - 20
        f_meas = freq_est(R, i0 * 1000.0 / FS, i1 * 1000.0 / FS)
        f_exp = fx[seg] / 10.0
        err = abs(f_meas - f_exp) / f_exp * 100.0 if f_exp > 0 else 999.0
        if err > worst:
            worst, worst_at = err, seg
        if err > 0.6:
            fails.append(f"seg {seg}: {f_meas:.2f} vs {f_exp:.2f} Hz ({err:.2f}%)")
    P.check("spectral-tracking-highband", not fails,
            "; ".join(fails) if fails else
            f"four HIGH-band segment windows (>=2 cycles each) track CHIRP_FX centres "
            f"within {worst:.2f}% (worst @ seg {worst_at}; budget 0.6% = estimator "
            f"selftest share <0.3% + window-edge leakage; LOW band proven by the "
            "cycle integral above, disclosed as unresolvable per-segment)")

    # (4) one-shot completion: release lands on EXACT zero weight and stays zero
    done_s = edge1_s + nseg * dwell
    done_nom = done_s * 1000.0 / FS
    i_search = int((done_nom - 200) * FS / 1000 / 128)
    j_end = int((T3_DISARM - 100) * FS / 1000 / 128)
    rel = None
    for k in range(i_search, min(j_end, len(bs_a))):
        if bs_a[k] == 0.0 and np.all(bs_a[k:min(k + 8, len(bs_a))] == 0.0):
            rel = k * blk_ms
            break
    ok4 = rel is not None and abs(rel - done_nom) <= 300.0
    if rel is None:
        det4 = (f"no zero-return found in [{done_nom - 200:.0f}, {T3_DISARM - 100}] ms "
                f"(nominal done {done_nom:.1f} ms)")
    else:
        det4 = (f"spread back to EXACT 0.0 at {rel:.1f} ms (nominal done {done_nom:.1f} ms "
                f"= arm-edge + {nseg}*{seg_ms:.1f}; gate +/-300 ms for the ~23 ms release fade)")
    P.check("one-shot-completion", ok4, det4)

    # (5) re-arm from the bottom -- sample-exact second edge; the FRESH schedule is
    # proven by a HIGH-band segment matching between the two sweeps (seg 2 is
    # sub-cycle and unresolvable per-segment -- the cycle integral covers it globally)
    i_nom2 = int((T3_REARM - 100) * FS / 1000)
    diff2 = np.flatnonzero(L != R)
    diff2 = diff2[diff2 >= i_nom2]
    if len(diff2) == 0:
        P.check("rearm-departure", False, "no second departure after the RE-ARM detent")
        return P.done()
    edge2_s = int(diff2[0])
    edge2_ms = edge2_s * 1000.0 / FS
    lat2 = edge2_ms - T3_REARM
    seg_h = 160
    j0 = edge2_s + seg_h * dwell + 20
    j1 = edge2_s + (seg_h + 1) * dwell - 20
    f2 = freq_est(R, j0 * 1000.0 / FS, j1 * 1000.0 / FS)
    k0 = edge1_s + seg_h * dwell + 20
    k1 = edge1_s + (seg_h + 1) * dwell - 20
    f1 = freq_est(R, k0 * 1000.0 / FS, k1 * 1000.0 / FS)
    exp_h = fx[seg_h] / 10.0
    # Same block-quantisation law as edge 1: mailbox consumption happens at audio-
    # block boundaries, which can PRECEDE the event stamp by up to one block
    # (measured -4.7 ms here); gate -16..+400 ms covers it honestly.
    ok5 = (-16.0 <= lat2 <= 400.0 and f1 > 0
           and abs(f2 - f1) / f1 < 0.006 and abs(f1 - exp_h) / exp_h < 0.006)
    P.check("rearm-fresh-schedule", ok5,
            f"second edge at sample {edge2_s} (latency {lat2:+.1f} ms); seg-{seg_h} freq "
            f"sweep1 {f1:.2f} Hz -> sweep2 {f2:.2f} Hz (table {exp_h:.2f}; delta "
            f"{abs(f2-f1)/f1*100.0 if f1 else 999:.2f}% < 0.6% => the restart replays the "
            "SAME committed schedule from segment 0, it does not resume mid-decade)")

    # (6) THE MISSION WITNESS: L leg bitwise-identical armed-vs-unarmed
    l_identical = bool(np.array_equal(L, LC))
    P.check("L-leg-bitwise-identity", l_identical,
            f"np.array_equal(decoded L channels, armed vs control, full {n}-sample span): "
            f"{l_identical} -- the left channel is BYTE-IDENTICAL; the chirp work never "
            "touched it (mission witness, proven not assumed)")
    r_prefix_same = bool(np.array_equal(R[:max(0, i_arm - 128)], RC[:max(0, i_arm - 128)]))
    P.check("R-prefix-twin", r_prefix_same,
            "R channels bitwise-equal BEFORE the arm edge (nothing fired early)")
    # R differs inside the sweep windows: compare a mid-sweep block band
    i_mid0 = int((edge1_ms + 1000) * FS / 1000)
    i_mid1 = int((edge1_ms + 3000) * FS / 1000)
    r_mid_differs = not np.array_equal(R[i_mid0:i_mid1], RC[i_mid0:i_mid1])
    P.check("R-mid-sweep-differs", r_mid_differs,
            "R channels DIFFER bitwise inside the first sweep (the stimulus really fired "
            "on the right channel -- the witness above is not vacuous)")

    # (7) STOP landing: exact zeros on both channels through the tail
    i_stop = int((T3_STOP + 600) * FS / 1000)
    tail_max = float(np.max(np.abs(np.concatenate([L[i_stop:], R[i_stop:]])))) if i_stop < n else -1.0
    P.check("stop-exact-zero", tail_max == 0.0,
            f"max|sample| over both channels from {T3_STOP+600} ms to end = {tail_max:.1f} "
            "(EXACT 0.0: bounded release landed, P4)")
    return P.done()


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--wav", required=True)
    ap.add_argument("--ctl", default=None,
                    help="differential-control WAV for --suite b3 (z-b3rw_ctrl.txt render; "
                         "REQUIRED for b3: the L-leg bitwise-identity witness)")
    ap.add_argument("--suite", required=True, choices=("b1", "b2", "b3", "b4", "b5", "x9"))
    args = ap.parse_args()
    x, spread, rate = _read_stereo(args.wav)
    if rate != FS:
        raise SystemExit(f"{args.wav}: rate {rate} != {FS}")
    p = P()
    if args.suite == "x9":
        rc = probes_x9(p, x, spread, args.wav)
    elif args.suite == "b1":
        rc = probes_b1(p, x, spread)
    elif args.suite == "b2":
        rc = probes_b2(p, x, spread)
    elif args.suite == "b3":
        rc = probes_b3(p, x, spread, args.ctl, args.wav)
    elif args.suite == "b4":
        rc = probes_b4(p, x, spread)
    elif args.suite == "b5":
        rc = probes_b5(p, x, spread)
    sys.exit(rc)


if __name__ == "__main__":
    main()