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


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--wav", required=True)
    ap.add_argument("--suite", required=True, choices=("a5",))
    args = ap.parse_args()
    x, rate = _read(args.wav)
    if rate != FS:
        raise SystemExit(f"{args.wav}: expected {FS} Hz, got {rate}")
    P = Probes()
    if args.suite == "a5":
        probes_a5(P, x)
    sys.exit(P.summary())


if __name__ == "__main__":
    main()
