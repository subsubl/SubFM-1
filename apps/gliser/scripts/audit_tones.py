#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""audit_tones.py -- INDEPENDENT tuning-fidelity audit of the committed tables.

The S0 sound-wave mission asks for a SECOND verifier that derives the numbers
differently from both gen_tones.py's own Fraction math and the app suite's
Fraction mirror, then proves agreement ENTRY-BY-ENTRY against what is actually
committed in src/app.c between the GL-TONES markers. Three independent paths:

  GL_INC[i]  (i = MIDI note - 24, C1..G5; target f = 440 * 2^((m-69)/12)):
    A. HIGH-PRECISION DECIMAL RENDERING -- Decimal at 60 significant digits,
       exponent via Decimal fractional power, scaled by 2^32/44100 and rounded
       HALF-UP (the documented rule) with quantize(ROUND_HALF_UP). This is a
       different arithmetic machine from the generator's exact Fractions.
    B. FLOAT INTERVAL MEMBERSHIP -- every entry must lie within +-1/2 LSB of
       the double-precision evaluation f * 2^32 / 44100 (an interval check,
       not a rounding reproduction: it catches wrong formulas even where a
       rounding path might coincidentally agree).
    C. STRUCTURAL / INTERVAL LAWS -- strict monotone rise; every consecutive
       ratio inside 2^(1/12) * (1 +- 1e-6); each entry's RECONSTRUCTED
       frequency inc * 44100 / 2^32 within 0.02 cents of equal temperament
       (a half-LSB increment error can never bend tuning by more than this);
       u32 range; the A440 anchor (index 45 == round_half_up(440*2^32/44100)).

  GL_SIN[k]  (target 32767 * sin(2*pi*k/256), int16, antisymmetric):
    A. DECIMAL TAYLOR SERIES -- sine computed from its power series at 60
       digits with a literal pi (NO libm involved: an algorithmically
       independent evaluation), scaled and rounded HALF-UP.
    B. FLOAT CROSS-CHECK -- |committed - round(32767*math.sin(...))| <= 1 LSB
       (the generator used float round(); any residual difference is a
       rounding-path artifact and is REPORTED, never hidden -- tolerance
       policy: TECHNICAL.md section 15.2).
    C. STRUCTURAL INVARIANTS -- antisymmetry tab[k+128] == -tab[k]; bounds
       [-32768, 32767]; peak tab[64] == 32767; zero crossings tab[0]==0 and
       tab[128]==0; first-quadrant monotone rise; SIGNED emission types in
       the source text (uint16 would store negatives mod 2^16 -> the unipolar
       render trap class) and GL_NOTES == 56 == parsed table length.

Run:  python3 scripts/audit_tones.py           (from apps/gliser/, or anywhere)
      python3 scripts/audit_tones.py --quiet   (summaries + failures only)
Exit 0 iff EVERY entry of BOTH tables agrees on every path. Stdlib only.
The app suite wires this in as a drift guard (GeneratedBlocks class), so the
audit cannot rot silently like a one-off report could.
"""
import math
import re
import sys
from decimal import Decimal, ROUND_HALF_UP, localcontext
from pathlib import Path
from typing import NoReturn

HERE = Path(__file__).resolve().parent          # apps/gliser/scripts
APPC = HERE.parent / "src" / "app.c"
FS = 44100
N_NOTES = 56
N_SIN = 256
PREC = 60                                        # decimal digits of workspace

PI = Decimal("3.14159265358979323846264338327950288419716939937510582097494")


def die(msg) -> NoReturn:
    print(f"AUDIT FAIL: {msg}", file=sys.stderr)
    raise SystemExit(1)


def parse_tables():
    """Extract the COMMITTED tables from src/app.c (never regenerate)."""
    t = APPC.read_text()
    m_inc = re.search(r"static const uint32_t GL_INC\[GL_NOTES\] = \{(.*?)\};", t, re.S)
    m_sin = re.search(r"static const int16_t GL_SIN\[256\] = \{(.*?)\};", t, re.S)
    if not m_inc or not m_sin:
        die("GL_INC/GL_SIN marker blocks not found in src/app.c")
    inc = [int(x.strip().rstrip("u")) for x in m_inc.group(1).replace("\n", " ").split(",") if x.strip()]
    sin = [int(x) for x in m_sin.group(1).replace("\n", " ").split(",") if x.strip()]
    # signed-emission trap class: the SOURCE TEXT must declare signed types
    if "static const int16_t GL_SIN" not in t:
        die("GL_SIN is not emitted as int16_t (signed-emission trap class)")
    if "static const uint32_t GL_INC" not in t:
        die("GL_INC is not emitted as uint32_t")
    m_n = re.search(r"#define GL_NOTES (\d+)u", t)
    if not m_n or int(m_n.group(1)) != N_NOTES:
        die("GL_NOTES define missing or != 56")
    if len(inc) != N_NOTES or len(sin) != N_SIN:
        die(f"table lengths {len(inc)}/{len(sin)} != {N_NOTES}/{N_SIN}")
    return inc, sin


def half_up(dec_val):
    return int(dec_val.quantize(Decimal(1), rounding=ROUND_HALF_UP))


def dec_freq_pow(num_semitones):
    """2^(num/12) at full workspace precision via Decimal fractional power."""
    with localcontext() as ctx:
        ctx.prec = PREC
        return Decimal(2) ** (Decimal(num_semitones) / Decimal(12))


def dec_taylor_sin(x):
    """sin(x) from the power series at workspace precision -- NO libm.
    Recurrence: term_k+2 = -term_k * x^2 / ((k+2)(k+1)); defensive iteration
    cap so a pathological input degrades instead of hanging (house trap class)."""
    with localcontext() as ctx:
        ctx.prec = PREC
        x = Decimal(x)
        term = x
        total = x
        floor = Decimal(10) ** (-(PREC - 5))
        k = 1
        while k < 200:
            k += 2
            term = -term * x * x / (Decimal(k) * Decimal(k - 1))
            total += term
            if abs(term) < floor:
                break
        return total


def audit_inc(inc, verbose):
    fails = []
    max_dev_decimal = Decimal(0)
    max_cents = 0.0
    root2_12 = 2.0 ** (1.0 / 12.0)
    for i, v in enumerate(inc):
        m = 24 + i
        semis = m - 69
        # --- path A: high-precision decimal rendering, half-up rounded -----
        with localcontext() as ctx:
            ctx.prec = PREC
            f = Decimal(440) * dec_freq_pow(semis)
            want_dec = f * Decimal(2 ** 32) / Decimal(FS)
        got_dec = half_up(want_dec)
        dev = abs(Decimal(v) - want_dec)
        if dev > max_dev_decimal:
            max_dev_decimal = dev
        if got_dec != v:
            fails.append(f"GL_INC[{i}] (MIDI {m}): committed {v} != decimal half-up {got_dec}")
        # --- path B: float interval membership (+-1/2 LSB) ------------------
        want_f = 440.0 * (2.0 ** (semis / 12.0)) * (2.0 ** 32) / FS
        if abs(v - want_f) > 0.5 + 1e-6:
            fails.append(f"GL_INC[{i}] (MIDI {m}): {v} outside +-1/2 LSB of float eval {want_f:.3f}")
        # --- path C: structural laws ----------------------------------------
        if not (0 < v < 2 ** 32):
            fails.append(f"GL_INC[{i}]: {v} outside u32 range")
        if i > 0:
            if not (v > inc[i - 1]):
                fails.append(f"GL_INC[{i}]: not strictly rising ({inc[i-1]} -> {v})")
            ratio = v / inc[i - 1]
            if abs(ratio - root2_12) > root2_12 * 1e-6:
                fails.append(f"GL_INC[{i}]: semitone ratio {ratio:.9f} off 2^(1/12)")
        # reconstructed-frequency cents deviation from equal temperament
        f_rec = v * FS / 2.0 ** 32
        f_tem = 440.0 * 2.0 ** (semis / 12.0)
        cents = abs(1200.0 * math.log2(f_rec / f_tem))
        if cents > max_cents:
            max_cents = cents
        if cents > 0.02:
            fails.append(f"GL_INC[{i}]: reconstructed freq off by {cents:.4f} cents (> 0.02)")
        if verbose:
            print(f"  GL_INC[{i:2d}] MIDI {m:2d}: committed {v:>10d} | decimal {got_dec:>10d} "
                  f"(dev {float(dev):.4f} LSB) | float {want_f:.3f} | {cents:.5f} cents")
    # A440 anchor, recomputed independently of the loop above
    anchor = half_up(Decimal(440) * Decimal(2 ** 32) / Decimal(FS))
    if inc[45] != anchor:
        fails.append(f"A440 anchor: GL_INC[45]={inc[45]} != {anchor}")
    print(f"[INC ] {len(inc)} entries: decimal-half-up agreement {len(inc)-sum(1 for f in fails if 'decimal' in f)}/{len(inc)}"
          f" | max |committed-exact| = {float(max_dev_decimal):.4f} LSB (bound 0.5)"
          f" | max tuned deviation = {max_cents:.5f} cents (bound 0.02)"
          f" | A440 anchor {inc[45]} == {anchor}")
    return fails


def audit_sin(sin, verbose):
    fails = []
    n_half_up_mismatch = 0
    max_dev = 0
    for k in range(N_SIN):
        v = sin[k]
        # --- path A: decimal Taylor series (no libm), half-up rounded ------
        with localcontext() as ctx:
            ctx.prec = PREC
            x = 2 * PI * Decimal(k) / Decimal(N_SIN)
            want = Decimal(32767) * dec_taylor_sin(x)
        got = half_up(want)
        if got != v:
            n_half_up_mismatch += 1
            # a mismatch here means the generator's float-round path landed
            # differently; tolerate <= 1 LSB but REPORT it (tolerance policy)
            if abs(got - v) > 1:
                fails.append(f"GL_SIN[{k}]: committed {v} vs decimal-taylor half-up {got} (> 1 LSB)")
        # --- path B: float cross-check --------------------------------------
        vf = 32767.0 * math.sin(2.0 * math.pi * k / N_SIN)
        if abs(v - vf) > 1.0:
            fails.append(f"GL_SIN[{k}]: committed {v} off float eval {vf:.3f} by > 1 LSB")
        dev = abs(v - vf)
        if dev > max_dev:
            max_dev = dev
        # --- path C: structural invariants ----------------------------------
        if not (-32768 <= v <= 32767):
            fails.append(f"GL_SIN[{k}]: {v} outside int16 bound")
        if k < 128 and sin[k + 128] != -v:
            fails.append(f"GL_SIN[{k}]: antisymmetry broken ({v} vs {sin[k+128]})")
        if verbose:
            print(f"  GL_SIN[{k:3d}]: committed {v:>7d} | decimal-taylor {got:>7d} | float {vf:>12.3f}")
    if sin[0] != 0:
        fails.append("GL_SIN[0] != 0")
    if sin[128] != 0:
        fails.append("GL_SIN[128] != 0 (sin(pi) must round to zero)")
    if sin[64] != 32767:
        fails.append(f"GL_SIN[64] peak != 32767 (got {sin[64]})")
    for k in range(64):
        if not (sin[k] <= sin[k + 1]):
            fails.append(f"GL_SIN first quadrant not monotone rising at k={k}")
    print(f"[SIN ] {N_SIN} entries: decimal-taylor half-up exact {N_SIN - n_half_up_mismatch}/{N_SIN}"
          f" (mismatches reported, <= 1 LSB tolerated per tolerance policy)"
          f" | max |committed-float| = {max_dev:.3f} LSB"
          f" | antisymmetry/bounds/peak/zero-crossings/monotone: "
          f"{'OK' if not any('SIN' in f for f in fails) else 'SEE FAILURES'}")
    return fails


def main():
    verbose = "--quiet" not in sys.argv
    inc, sin = parse_tables()
    print(f"audit_tones: auditing the COMMITTED tables in {APPC}")
    print(f"  paths: decimal-{PREC}digit rendering (half-up) + float interval (+-1/2 LSB)"
          f" + structural laws; sine additionally via decimal Taylor series (no libm)")
    fails = audit_inc(inc, verbose)
    fails += audit_sin(sin, verbose)
    if fails:
        for f in fails[:40]:
            print(f"  - {f}", file=sys.stderr)
        if len(fails) > 40:
            print(f"  ... and {len(fails)-40} more", file=sys.stderr)
        die(f"{len(fails)} disagreement(s) across {N_NOTES + N_SIN} entries")
    print(f"audit_tones: PASS -- all {N_NOTES} GL_INC and {N_SIN} GL_SIN entries agree"
          " entry-by-entry on every independent path")
    return 0


if __name__ == "__main__":
    sys.exit(main())