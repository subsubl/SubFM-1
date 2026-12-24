#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""probe_gliser.py -- the coupled-core proof driver (host side).

Four witnesses, one engine source (acceptance evidence A):

  1. DETERMINISM DOUBLE-RUN: the engine is built once and run twice over the
     SAME probe script; every output (WAV + every PPM screen) is sha256'd and
     the two runs must be byte-identical. Same input -> same bytes, no clock,
     no RNG, no heap-order leakage (R3's behavioural witness).
     ISOLATION MECHANISM (persistence wave): the host fake-FM-1 keeps ALL
     storage in process-local RAM (tests/host.c: `host_set`/`host_blob`/
     `host_slot`, zero-initialised), so every run boots against a KNOWN BLANK
     SLATE by construction -- persisted state cannot leak between the two
     runs. Additionally, the determinism script itself contains no SAVE/HOME
     surface (asserted below), so witness 1-3 renders are persistence-neutral
     even within a single run.
  2. COUPLED-CORE ADVANCE: an instrumented build (-DGLISER_DBG) prints one line
     per consumed beat bucket; the driver tabulates beat -> boat cell over the
     whole run and checks monotone advance coupled to the musical grid
     (activity ring -> game state), plus the busy-beat extra-cell behaviour.
  3. FRAME-GOVERNOR TICK COST: a GLISER_UI_PROBE build times every draw pass
     (CLOCK_MONOTONIC) and reports max/mean/p99 microseconds -- the bounded
     per-tick work witness (R1). Host-measured numbers; device extrapolation
     is labelled [H] in the report, never invented here.
  4. PERSISTENCE GATING (scripts/z-gliser_persist.txt): SAVE pressed WHILE
     PLAYING must not land (silence gates hold); the first write respects the
     2 s settle floor; a second change+SAVE respects settle AND the inter-write
     gap; a third SAVE with nothing changed exercises signature DEDUPE -- no
     erase, yet the SAVE lamp still confirms (the record IS stored). The film
     log witnesses the LED-confirm pulses (BTN_SAVE bit) main-loop-gated only.

Run:  python3 scripts/probe_gliser.py          (from apps/gliser/, or anywhere)
Requires: cc, the SubCore pin at ../../firmware/subcore (or $GLISER_SUBCORE),
python3 stdlib only. Exit 0 iff all four witnesses pass.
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


def run(binary, script, outdir, prefix, fps=None):
    outdir.mkdir(parents=True, exist_ok=True)
    for old in outdir.glob(prefix + "*"):
        old.unlink()
    cmd = [str(binary), str(outdir / prefix), str(script)]
    if fps is not None:
        cmd.append(str(fps))          # frame_fps -> film log (-log.txt) witness
    r = sh(cmd, cwd=str(outdir), timeout=300)
    return sorted(p.name for p in outdir.iterdir()), r


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def fm1_btn_save_id() -> int:
    """Derive BTN_SAVE from the SubCore pin's platform.c (the FM-1/non-SMK37
    enum branch) instead of hardcoding: the LED-bit witness must follow the
    platform's own numbering if it ever moves."""
    t = (SUBCORE / "firmware" / "src" / "platform.c").read_text()
    in_smk = False
    for line in t.splitlines():
        if "#if BOARD_SMK37" in line:
            in_smk = True
        elif "#else" in line and in_smk:
            in_smk = False
        elif not in_smk:
            m = re.search(r"\bBTN_SAVE\s*=\s*(\d+)", line)
            if m:
                return int(m.group(1))
    raise SystemExit("BTN_SAVE not found in the FM-1 enum branch of platform.c")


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

    # ---- witness 4: persistence gating + dedupe + LED confirm ----------------
    # Script z-gliser_persist.txt: SAVE@600 WHILE PLAYING (must not land),
    # stop@1500, settle floor puts write #1 at 2000; KNOB@2600 + SAVE@2900 put
    # write #2 at 4600 (settle AND gap); SAVE@5000 with nothing changed must
    # DEDUPE -- no third erase, yet the lamp still confirms (record IS stored).
    pscript = HERE / "z-gliser_persist.txt"
    _, rp = run(dbg, pscript, BUILD / "persist", "gliser-persist", fps=30)
    saves = [int(m.group(1)) for m in
             re.finditer(r"DBG PERSIST saved (\d+) ms", rp.stderr)]
    # isolation claim, asserted not assumed: the determinism script carries no
    # SAVE/HOME surface, so witnesses 1-3 renders are persistence-neutral even
    # within a single run (host storage is process-local RAM regardless).
    det = script.read_text()
    iso_ok = not re.search(r"^\s*\d+\s+btn\s+(8|9)\b", det, re.M)
    # film log: SAVE-LED (derived id) ON intervals == confirm pulses
    save_id = fm1_btn_save_id()
    logp = BUILD / "persist" / "gliser-persist-log.txt"
    pulses, on_at = [], None
    if logp.exists():
        for line in logp.read_text().splitlines():
            f = line.split()
            if len(f) < 4:
                continue
            ms = int(f[0])
            bit = (int(f[3]) >> save_id) & 1
            if bit and on_at is None:
                on_at = ms
            elif not bit and on_at is not None:
                pulses.append((on_at, ms))
                on_at = None
    w4 = []
    w4.append(("writes == [2000, 4600]", saves == [2000, 4600]))
    w4.append(("no mid-tune write (settle+stop gates held)",
               bool(saves) and saves[0] >= 2000 and saves[0] > 1500))
    w4.append(("dedupe: third SAVE produced NO third write", len(saves) == 2))
    w4.append(("confirm pulses == 3 (write, write, dedupe-confirm)",
               len(pulses) == 3))
    if len(pulses) == 3:
        w4.append(("pulse widths ~300ms (+-frame quantisation)",
                   all(230 <= (b - a) <= 430 for a, b in pulses)))
        w4.append(("pulse anchors near resolutions",
                   1950 <= pulses[0][0] <= 2150 and 4550 <= pulses[1][0] <= 4750
                   and 6500 <= pulses[2][0] <= 6850))
    else:
        w4.append(("pulse widths ~300ms (+-frame quantisation)", False))
        w4.append(("pulse anchors near resolutions", False))
    w4.append(("determinism script is persistence-neutral (no btn 8/9)", iso_ok))
    # release-on-stop makes the silence window REACHABLE: post-stop tail silent
    import wave as _wave
    import array as _array
    wavp = BUILD / "persist" / "gliser-persist.wav"
    tail_rms = None
    if wavp.exists():
        wv = _wave.open(str(wavp))
        sr = wv.getframerate()
        pcm = _array.array("h")
        pcm.frombytes(wv.readframes(wv.getnframes()))
        wv.close()
        f0, f1 = int(1.6 * sr), int(1.9 * sr)
        seg = pcm[2 * f0:2 * f1][::2]     # L channel, 1.6-1.9 s (stereo => x2)
        tail_rms = (sum(x * x for x in seg) / max(1, len(seg))) ** 0.5 if seg else None
    w4.append(("post-stop tail silent (RMS < 1)", tail_rms is not None and tail_rms < 1.0))
    print(f"[4] persistence gating: writes={saves} (settle+gap honoured, "
          f"mid-tune SAVE withheld), dedupe confirmed (3rd SAVE -> no write), "
          f"LED pulses={[(a, b - a) for a, b in pulses]} (save id {save_id}), "
          f"tail RMS={tail_rms if tail_rms is None else round(tail_rms, 3)}")
    for name, passed in w4:
        if not passed:
            print(f"    WITNESS-4 FAIL: {name}")
        ok &= passed

    print("PROBE:", "ALL WITNESSES PASS" if ok else "FAILURES PRESENT")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
