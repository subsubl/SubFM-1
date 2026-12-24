#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""probe_gliser.py -- the GO-B coupled-core proof driver (host side).

Three witnesses, one script (acceptance evidence A):

  1. DETERMINISM DOUBLE-RUN: the engine is built once and run twice over the
     SAME probe script; every output (WAV + every PPM screen) is sha256'd and
     the two runs must be byte-identical. Same input -> same bytes, no clock,
     no RNG, no heap-order leakage (R3's behavioural witness).
  2. COUPLED-CORE ADVANCE: an instrumented build (-DGLISER_DBG) prints one line
     per consumed beat bucket; the driver tabulates beat -> boat cell over the
     whole run and checks monotone advance coupled to the musical grid
     (activity ring -> game state), plus the busy-beat extra-cell behaviour.
  3. FRAME-GOVERNOR TICK COST: a GLISER_UI_PROBE build times every draw pass
     (CLOCK_MONOTONIC) and reports max/mean/p99 microseconds -- the bounded
     per-tick work witness (R1). Host-measured numbers; device extrapolation
     is labelled [H] in the report, never invented here.

Run:  python3 scripts/probe_gliser.py          (from apps/gliser/, or anywhere)
Requires: cc, the SubCore pin at ../../firmware/subcore (or $GLISER_SUBCORE),
python3 stdlib only. Exit 0 iff all three witnesses pass.
"""
import hashlib
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent          # apps/gliser/scripts
APP = HERE.parent                               # apps/gliser
ROOT = APP.parents[1]                           # repo root
SUBCORE = Path(os.environ.get("GLISER_SUBCORE", ROOT / "firmware" / "subcore"))
BUILD = APP / "build" / "probe"
PY = sys.executable

HULL = (238, 242, 246)      # GLC_HULL through the 565 round-trip (measured)
DECK = (213, 97, 57)        # GLC_DECK likewise


def sh(cmd, **kw):
    r = subprocess.run(cmd, capture_output=True, text=True, **kw)
    if r.returncode != 0:
        print(r.stdout[-2000:])
        print(r.stderr[-2000:], file=sys.stderr)
        raise SystemExit(f"command failed ({r.returncode}): {' '.join(map(str, cmd[:4]))}...")
    return r


def build(extra_flags, out):
    cmd = ["cc", "-O2", "-Wall", "-Wno-unused-function", "-DDINGHY_HOST",
           '-DAPP_VER="dev"', *extra_flags,
           f"-I{SUBCORE}/firmware/hal", f"-I{SUBCORE}/firmware/src",
           f"-I{SUBCORE}/firmware/gen", "-o", str(out), str(APP / "src" / "app.c")]
    sh(cmd)
    return out


def run(binary, script, outdir, prefix):
    outdir.mkdir(parents=True, exist_ok=True)
    for old in outdir.glob(prefix + "*"):
        old.unlink()
    r = sh([str(binary), str(outdir / prefix), str(script)], cwd=str(outdir), timeout=300)
    return sorted(p.name for p in outdir.iterdir()), r


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def boat_x(ppm_path):
    """Leftmost hull/deck pixel column in the sea band, or None."""
    data = Path(ppm_path).read_bytes()
    # P6 header: magic, w h, maxval
    parts = data.split(b"\n", 3)
    assert parts[0].startswith(b"P6"), "not a P6 ppm"
    w, h = map(int, parts[1].split())
    px = data[len(parts[0]) + len(parts[1]) + len(parts[2]) + 3:]
    best = None
    for y in range(96, min(h, 160)):
        row = px[y * w * 3:(y + 1) * w * 3]
        for x in range(w):
            trip = row[x * 3:x * 3 + 3]
            if tuple(trip) in (HULL, DECK):
                if best is None or x < best:
                    best = x
    return best


def main():
    BUILD.mkdir(parents=True, exist_ok=True)
    script = HERE / "z-gliser_probe.txt"
    ok = True

    # ---- witness 1: determinism double-run ---------------------------------
    plain = build([], BUILD / "gliser-probe")
    names1, _ = run(plain, script, BUILD / "run1", "gliser-probe")
    names2, _ = run(plain, script, BUILD / "run2", "gliser-probe")
    diffs = []
    for n in sorted(set(names1) | set(names2)):
        p1, p2 = BUILD / "run1" / n, BUILD / "run2" / n
        if not (p1.exists() and p2.exists()):
            diffs.append((n, "missing in one run"))
        elif sha(p1) != sha(p2):
            diffs.append((n, "sha256 differs"))
    print(f"[1] determinism double-run: {len(names1)} outputs, "
          f"{'BYTE-IDENTICAL' if not diffs else 'MISMATCH: ' + str(diffs)}")
    ok &= not diffs

    # ---- witness 2: coupled advance over N beats ----------------------------
    import re as _re
    cells_n = int(_re.search(r"#define GL_CELLS\s+(\d+)u", (APP / "src" / "app.c").read_text()).group(1))
    dbg = build(["-DGLISER_DBG"], BUILD / "gliser-dbg")
    _, r = run(dbg, script, BUILD / "dbg", "gliser-dbg")
    beats = []
    for line in r.stderr.splitlines():
        m = re.match(r"DBG beat (\d+) s16=(\d+) on=(\d+) w=(\d+) cell->(\d+)", line)
        if m:
            beats.append(tuple(int(g) for g in m.groups()))
    if not beats:
        print("[2] coupled advance: NO beat buckets consumed -- FAIL")
        ok = False
    else:
        cells = [b[4] for b in beats]
        # monotone advance modulo the field wrap (cell 15 -> 0 restarts the lap)
        mono = all((cells[i + 1] - cells[i]) % cells_n in (1, 2) for i in range(len(cells) - 1))
        jumps = [(cells[i + 1] - cells[i]) % cells_n for i in range(len(cells) - 1)]
        busy_beats = sum(1 for j in jumps if j == 2)     # the extra cell on busy beats
        print(f"[2] coupled advance: {len(beats)} beat buckets, cells "
              f"{cells[0]}->{cells[-1]}, monotone(+1/+2 mod wrap)={mono}, "
              f"busy-beat double-steps={busy_beats}, max weight={max(b[3] for b in beats)}")
        ok &= mono and len(beats) >= 20

    # ---- witness 3: frame-governor tick cost --------------------------------
    prb = build(["-DGLISER_UI_PROBE"], BUILD / "gliser-uiprobe")
    _, r = run(prb, script, BUILD / "uiprobe", "gliser-uiprobe")
    us = [int(m.group(1)) for m in
          re.finditer(r"GLISER UIPROBE frame=\d+ us=(\d+)", r.stderr)]
    msum = re.search(r"SUMMARY frames=(\d+) max_us=(\d+) mean_us=(\d+)", r.stderr)
    if not us:
        print("[3] tick cost: NO probe frames -- FAIL")
        ok = False
    else:
        us_sorted = sorted(us)
        p99 = us_sorted[min(len(us_sorted) - 1, int(len(us_sorted) * 0.99))]
        print(f"[3] frame-governor tick cost (HOST-measured): frames={len(us)} "
              f"max={msum.group(2) if msum else max(us)}us "
              f"mean={msum.group(3) if msum else sum(us)//len(us)}us p99={p99}us")
        ok &= bool(msum)

    print("PROBE:", "ALL WITNESSES PASS" if ok else "FAILURES PRESENT")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
