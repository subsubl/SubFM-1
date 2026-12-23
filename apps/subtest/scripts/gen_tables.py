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
def build():
    g, db = gain_tables()
    nbw, compn, fchz = noise_tables()
    inc_q7 = r_int((2.0 ** 32 / (10.0 * FS)) * 128.0)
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
        "SCALARS": scalars(inc_q7),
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
        elif isinstance(v, bool):
            ok = v
        else:
            ok = True                    # numeric reporting fields
        if not ok:
            problems.append(k)
    return problems


# ---------------------------------------------------------------- emit
def fmt_array(name, ctype, values, per_line=8, indent="    "):
    out = [f"static const {ctype} {name}[{len(values)}] = {{"]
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
