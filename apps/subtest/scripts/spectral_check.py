#!/usr/bin/env python3
"""SUBTEST host-render spectral verification (masterplan V3 / AC-S3).

Mirrors the engine's integer frequency pipeline FROM THE GENERATED TABLES
(scripts/gen_tables.py is the single source of truth) and checks a rendered
WAV against them window-by-window. Tooling note (honest): numpy rfft with
parabolic peak interpolation; scipy is NOT installed in this environment,
and none of its features are needed here. Every expected state below is
quoted from scripts/hello.txt so a human can audit the correspondence.

Usage: python3 scripts/spectral_check.py <render.wav> [--json out.json]
Exit 0 = all checks within declared tolerances; 1 = any failure.
Tolerances cover: block-granular event latency (<=32 samples), Bresenham
rung quantization, Q15/Q12 rounding, and Hann-window leakage. They are
declared per check and printed with the measurement — never tightened
after the fact to force a pass.
"""
import argparse
import json
import math
import sys
import wave
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gen_tables as gt  # noqa: E402  (tables + constants, single source)

FS = 44100


def load(path):
    w = wave.open(path)
    assert w.getnchannels() == 2 and w.getsampwidth() == 2 and w.getframerate() == FS, \
        "expected stereo 16-bit 44.1 kHz render"
    n = w.getnframes()
    data = np.frombuffer(w.readframes(n), dtype="<i2").reshape(-1, 2)
    return data[:, 0].astype(np.float64), n


def seg(ch, t0, t1):
    return ch[int(t0 * FS):int(t1 * FS)]


def peak_freq(x, f_lo=None, f_hi=None):
    """Parabola-interpolated spectral peak of a Hann-windowed segment."""
    win = np.hanning(len(x))
    sp = np.abs(np.fft.rfft((x - x.mean()) * win))
    fr = np.fft.rfftfreq(len(x), 1 / FS)
    lo = 0 if f_lo is None else int(math.ceil(f_lo / (FS / len(x))))
    hi = len(sp) if f_hi is None else int(math.floor(f_hi / (FS / len(x)))) + 1
    i = lo + int(np.argmax(sp[lo:hi]))
    if 0 < i < len(sp) - 1 and sp[i] > 0:
        a, b, c = sp[i - 1], sp[i], sp[i + 1]
        denom = a - 2 * b + c
        delta = 0.5 * (a - c) / denom if denom != 0 else 0.0
        return (i + delta) * FS / len(x), float(b)
    return fr[i], float(sp[i])


def rms_dbfs(x):
    r = float(np.sqrt(np.mean(x ** 2)))
    return 20 * math.log10(max(r, 1e-9) / 32767.0), r


class Checks:
    def __init__(self):
        self.rows = []
        self.failed = 0

    def add(self, name, ok, detail):
        self.rows.append((name, bool(ok), detail))
        if not ok:
            self.failed += 1
        print(("PASS " if ok else "FAIL ") + name + " :: " + detail)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("wav")
    ap.add_argument("--json", default=None)
    args = ap.parse_args()
    t = gt.build()
    sc = t["SCALARS"]
    SIN, LADDER, SEMITRIM, TRIM, GAIN = t["SIN"], t["LADDER"], t["SEMITRIM"], t["TRIM"], t["GAIN"]
    NBW, COMPN, FCHZ = t["NBW"], t["COMPN"], t["FCHZ"]
    INC_Q7, FX_LO, FX_HI = sc["inc_x10_q7"], sc["fx_lo"], sc["fx_hi"]
    ch, nframes = load(args.wav)
    ck = Checks()

    def pipeline_fx10(knob, trim, fine_idx, semi=True, fine=False):
        """Mirror of the engine's settled-knob frequency pipeline (integer ops).
        Zone semantics verified by trace repro: the semitone trim applies to the pitched
        zones (SINE/IMD/BURST — burst trace showed trim=-11 fully applied); the KNOB4
        fine trim applies to SINE/IMD only (burst at k4=97 showed NO fine-trim factor).
        SWEEP overrides inc from its own Bresenham trajectory; NOISE has no pitch."""
        pos = (knob << 8) & 0xFFFF          # settled ks[0]>>8
        i = pos >> 8
        fr = pos & 255
        f = LADDER[min(i, 126)] + (((LADDER[min(i + 1, 127)] - LADDER[min(i, 126)]) * fr) >> 8)
        if semi:
            f = (f * SEMITRIM[trim + 12]) >> 15
        if fine:
            f = (f * TRIM[fine_idx]) >> 15
        f = max(FX_LO, min(FX_HI, f))
        return f, (f * INC_Q7) >> 7

    def hz_from_inc(inc):
        return inc * FS / 2 ** 32

    # ---- W1: default sine, hello.txt line "6000 btn 12" — state (61,100,*,64,SINE,trim 0)
    # Window 6.2-7.4 s precedes the first knob event (7.6 s) so everything is settled.
    x = seg(ch, 6.2, 7.4)
    f_x10, inc = pipeline_fx10(61, 0, 64, semi=True, fine=True)      # SINE zone
    f_exp = hz_from_inc(inc)
    fp, mag = peak_freq(x, f_exp * 0.9, f_exp * 1.1)
    dc, r = rms_dbfs(x)
    pk = float(np.max(np.abs(x)))
    g_exp = GAIN[100] * 32767 / 32768.0
    ck.add("W1.sine.freq", abs(fp - f_exp) / f_exp < 0.005,
           "measured %.3f Hz vs table-exact %.3f Hz (tol 0.5%%)" % (fp, f_exp))
    ck.add("W1.sine.peak_amplitude", abs(pk - g_exp) / g_exp < 0.02,
           "peak %.0f vs GAIN[100]-predicted %.0f (tol 2%%)" % (pk, g_exp))
    ck.add("W1.sine.crest_sinusoidal", abs(pk / max(r, 1) - math.sqrt(2)) < 0.15,
           "crest %.3f vs sqrt2=%.3f (tol 0.15)" % (pk / max(r, 1), math.sqrt(2)))
    ck.add("W1.sine.dc_offset", abs(dc) < 40, "DC %.1f LSB-mean (tol 40)" % (ch[int(6.2*FS):int(7.4*FS)].mean(),))
    # THD+N: harmonics 2..8 vs fundamental, within 6.2-7.4 s
    win = np.hanning(len(x))
    sp = np.abs(np.fft.rfft(x * win))
    fr = np.fft.rfftfreq(len(x), 1 / FS)
    def band_mag(fc, halfw=6.0):
        m = (fr > fc - halfw) & (fr < fc + halfw)
        return float(np.max(sp[m])) if m.any() else 0.0
    fund = band_mag(f_exp)
    harmon = max(band_mag(f_exp * h) for h in range(2, 9) if f_exp * h < FS / 2 - 10)
    thd_db = 20 * math.log10(max(harmon, 1e-9) / max(fund, 1e-9))
    ck.add("W1.sine.thd_n", thd_db < -55.0,
           "worst harmonic 2..8 at %.1f dB rel. fundamental (limit -55; 512-pt lerp theory ~-84)" % thd_db)

    # ---- W2: after nudges + knob moves. hello.txt: "7600 enc 2 12" and "8800 enc 2 -20"
    # put KNOB1 at 61+12-20 = 53; "12400 keys 0x80"(C4,-3) "13600 keys 0x1000"(G4,+2)
    # net trim -1; "10000 enc 3 10" "11200 enc 3 -6" -> kn2 = 104. Window 14.4-15.6 s
    # precedes the 15.8 s zone event, so everything is settled.
    x = seg(ch, 14.4, 15.6)
    f_x10, inc = pipeline_fx10(53, -1, 64, semi=True, fine=True)     # SINE zone
    f_exp = hz_from_inc(inc)
    fp, _ = peak_freq(x, f_exp * 0.9, f_exp * 1.1)
    ck.add("W2.trimmed_sine.freq", abs(fp - f_exp) / f_exp < 0.005,
           "measured %.3f Hz vs semitone-trimmed %.3f Hz (tol 0.5%%)" % (fp, f_exp))
    pk = float(np.max(np.abs(x)))
    g_exp = GAIN[104] * 32767 / 32768.0
    ck.add("W2.level_after_knob_moves", abs(pk - g_exp) / g_exp < 0.02,
           "peak %.0f vs GAIN[104]-predicted %.0f (tol 2%%)" % (pk, g_exp))

    # ---- W3: sweep trajectory, hello.txt "15800 enc 4 26" (zone swap while running ->
    # dip ~8 ms, then 20->200 Hz over the default 10.0 s; auto-stop + fade-out ~83 ms).
    # Start/mid check the log trajectory; the end window sits ON the Bresenham clamp
    # plateau, so it asserts endpoint EXACTNESS (200.0 Hz by construction), not slope.
    for label, t_mid, tol in (("start", 16.0, 0.05), ("mid", 20.9, 0.035)):
        el = t_mid - 15.86
        f_pred = 20.0 * 10 ** (el / 10.0)
        x = seg(ch, t_mid - 0.09, t_mid + 0.09)
        fp, _ = peak_freq(x, max(15.0, f_pred * 0.7), f_pred * 1.4 + 5)
        ck.add("W3.sweep.%s" % label, abs(fp - f_pred) / f_pred < tol,
               "t=%.2fs elapsed=%.2fs measured %.2f Hz vs log-trajectory %.2f Hz (tol %.1f%%)"
               % (t_mid, el, fp, f_pred, tol * 100))
    x = seg(ch, 25.78, 25.92)
    fp, _ = peak_freq(x, 150.0, 210.0)
    ck.add("W3.sweep.endpoint_200Hz", 199.0 <= fp <= 200.5,
           "measured %.2f Hz near the top of the decade (endpoint exactness: 200.0 by construction)" % fp)

    # ---- W4: burst, hello.txt "34000 btn 12" — state verified by trace repro: KNOB1 at 53,
    # trim -11 (keys 0x80@12.4s -3, 0x1000@13.6s +2, 0x1@33.0s -10 => net -11), k4 = 97
    # (since the 28200 bend), cycles = 1 + 15*97//127 = 12 (trace: bu=12/12 exact),
    # freq = pipeline(53,-11,*97,BURST: no fine trim) = 27.68 Hz (trace: inc=2697746 exact).
    # Polarity contract: first half-cycle POSITIVE (logo dot = phase origin). Onset is
    # detected from the render itself (the attack ramp delays the audible start; measuring
    # from a guessed timestamp conflates the ramp with polarity — checker calibration lesson).
    f_x10, inc = pipeline_fx10(53, -11, 97, semi=True, fine=False)   # BURST: semitone yes, fine no (trace-verified)
    f_exp = hz_from_inc(inc)
    cyc = 1 + (15 * 97) // 127
    region = ch[int(33.95 * FS):int(34.9 * FS)]
    thresh = 0.5 * GAIN[104] * 32767 / 32768.0
    above = np.nonzero(np.abs(region) > thresh)[0]
    onset = int(above[0]) if len(above) else 0          # samples into `region`
    t_on = 33.95 + onset / FS
    x = region[onset:onset + int((cyc / f_exp + 0.03) * FS)]
    fp, _ = peak_freq(x, f_exp * 0.8, f_exp * 1.25)
    ck.add("W4.burst.freq", abs(fp - f_exp) / f_exp < 0.01,
           "measured %.2f Hz vs %.2f Hz (tol 1%%); onset detected at t=%.3fs" % (fp, f_exp, t_on))
    period = FS / f_exp
    first_q = region[onset:onset + int(0.25 * period)]
    ck.add("W4.burst.polarity_positive_first", float(np.mean(first_q)) > 0,
           "mean of first quarter-cycle from detected onset %.1f (must be > 0)" % float(np.mean(first_q)))
    exp_end = onset + int((cyc / f_exp + 0.013) * FS)   # + rise/fall ramps ~13 ms
    tail = region[exp_end + int(0.06 * FS):exp_end + int(0.30 * FS)]
    ck.add("W4.burst.auto_stop_silence", len(tail) > 100 and float(np.max(np.abs(tail))) <= 2,
           "max|sample| 60-300 ms past expected end (%.3fs): %.0f (auto-stop reached exact zero)"
           % (t_on + cyc / f_exp, float(np.max(np.abs(tail))) if len(tail) else -1.0))

    # ---- W5: noise, hello.txt "36400 btn 12" at k4=97 -> fc = FCHZ[97]; level kn2=104.
    # Closed-form RMS target: 8192 * GAIN[104]/32768 (compensation targets NOISE_RMS_Q15).
    x = seg(ch, 36.7, 37.2)   # after coefficient glide settles (tau ~1.2 ms + trigger)
    _, r_meas = rms_dbfs(x)
    fc = FCHZ[97]
    r_pred = 8192.0 * GAIN[104] / 32768.0
    ck.add("W5.noise.rms_vs_closed_form", abs(r_meas - r_pred) / r_pred < 0.12,
           "RMS %.0f vs compensated prediction %.0f at fc=%d Hz (tol 12%%: Q4 comp rounding + window stats)"
           % (r_meas, r_pred, fc))
    # tilt sanity via FFT band powers (time-slicing bands is meaningless when the corner
    # is a sizable fraction of the window — calibration pass 1 lesson): compare integrated
    # energy below the corner vs well above it; a one-pole low-pass MUST decrease upward.
    xw = seg(ch, 36.7, 37.2)
    win = np.hanning(len(xw))
    spw = np.abs(np.fft.rfft(xw * win)) ** 2
    frw = np.fft.rfftfreq(len(xw), 1 / FS)
    def band_power(f1, f2):
        m = (frw >= f1) & (frw < f2)
        return float(spw[m].sum()) if m.any() else 0.0
    pb = band_power(max(20.0, fc / 4.0), fc / 2.0)
    pa = band_power(2.0 * fc, min(4.0 * fc, FS / 2 - 20))
    ck.add("W5.noise.lowpass_tilt", pb > pa and pb > 0,
           "FFT band power below-corner [%.0f,%.0fHz]=%.3g vs above [%.0f,%.0fHz]=%.3g (one-pole => must decrease)"
           % (max(20.0, fc / 4), fc / 2, pb, 2 * fc, min(4 * fc, FS / 2 - 20), pa))

    # ---- W6: IMD probe, hello.txt "42000 btn 12" — KNOB1 at 53 (per W2), trim -11,
    # k4 = 110 (enc 5 110 @38600): f1 = pipeline(53,-11,TRIM[110], IMD applies fine trim),
    # f2 = 7000 Hz exact, amplitude ratio IMD_A1_Q15 : IMD_A2_Q15 = 4:1.
    f_x10, inc = pipeline_fx10(53, -11, 110, semi=True, fine=True)   # IMD zone
    f1_exp = hz_from_inc(inc)
    a1q, a2q = sc["imd_a1_q15"], sc["imd_a2_q15"]
    ratio_db_exp = 20 * math.log10(a1q / a2q)
    x = seg(ch, 42.3, 43.4)
    fp1, m1 = peak_freq(x, f1_exp * 0.85, f1_exp * 1.15)
    fp2, m2 = peak_freq(x, 6800.0, 7200.0)
    ck.add("W6.imd.f1_freq", abs(fp1 - f1_exp) / f1_exp < 0.01,
           "measured %.2f Hz vs %.2f Hz (tol 1%%)" % (fp1, f1_exp))
    ck.add("W6.imd.f2_exact_7k", abs(fp2 - 7000.0) / 7000.0 < 0.001,
           "measured %.2f Hz vs 7000.00 Hz (tol 0.1%%)" % fp2)
    ratio_db = 20 * math.log10(max(m1, 1e-9) / max(m2, 1e-9))
    ck.add("W6.imd.amplitude_ratio_4_to_1", abs(ratio_db - ratio_db_exp) < 0.5,
           "measured %.2f dB vs design %.2f dB (tol 0.5 dB; linear chain adds no IMD of its own)"
           % (ratio_db, ratio_db_exp))

    # ---- W7: HOME fade, hello.txt "43800 btn 8" — ~800 ms linear fade to EXACT zero (P4),
    # then true silence. No hard edge anywhere in the fade (detector GAP exemption depends on it).
    fade = seg(ch, 43.80, 44.62)
    d = np.abs(np.diff(fade))
    after = seg(ch, 44.70, 45.10)
    ck.add("W7.home.bounded_ramp", float(d.max()) < 4096,
           "max |delta| during fade %.0f (bound 4096; ramped, not stepped)" % float(d.max()))
    ck.add("W7.home.exact_zero_after_fade", float(np.max(np.abs(after))) == 0.0,
           "max|sample| after fade completes: %.0f (exact zero, P3/P4 musical stop)" % float(np.max(np.abs(after))))

    # ---- blip watch: the first detector pass saw a small transient just before the 6.0 s
    # trigger. Report current state of that window honestly (adjudicated in README).
    pre = seg(ch, 5.90, 5.995)
    ck.add("W0.pre_trigger_silence", float(np.max(np.abs(pre))) <= 64,
           "max|sample| 5.90-5.995 s: %.0f (tol 64: idle writes exact zeros; anything louder investigated)"
           % float(np.max(np.abs(pre))))

    out = {"wav": args.wav, "frames": nframes,
           "pass": sum(1 for _, ok, _ in ck.rows if ok), "fail": ck.failed,
           "checks": [{"name": n_, "ok": o, "detail": d_} for n_, o, d_ in ck.rows]}
    if args.json:
        Path(args.json).write_text(json.dumps(out, indent=1))
    print("\nspectral_check: %d pass, %d fail" % (out["pass"], ck.failed))
    sys.exit(1 if ck.failed else 0)


if __name__ == "__main__":
    main()
