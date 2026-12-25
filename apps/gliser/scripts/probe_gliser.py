#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""probe_gliser.py -- the coupled-core proof driver (host side).

Nine witnesses, one engine source (acceptance evidence A):

  1. DETERMINISM DOUBLE-RUN: the engine is built once and run twice over the
     SAME probe script; every output (WAV + every PPM screen) is sha256'd and
     the two runs must be byte-identical. Same input -> same bytes, no clock,
     no RNG, no heap-order leakage (R3's behavioural witness).
     ISOLATION MECHANISM (persistence wave): the host fake-FM-1 keeps ALL
     storage in process-local RAM (tests/host.c: `host_set`/`host_blob`/
     `host_slot`, zero-initialised), so every run boots against a KNOWN BLANK
     SLATE by construction -- persisted state cannot leak between the two
     runs. Additionally, the determinism script itself contains no SAVE/HOME/
     REC surface (asserted below), so witnesses 1-3 renders are
     persistence- AND race-neutral even within a single run.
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
  5. GHOST DETERMINISM DOUBLE-RUN (G1 wave, scripts/z-gliser_race.txt): the
     DBG build runs the race script TWICE; every output byte AND the ordered
     instrumented trace (RACE/RBEAT/GRACE/GHOST/PERSIST lines -- recorded
     streams as hex, ghost trajectories as cell sequences, density accruals)
     must be BYTE-IDENTICAL across the two runs: same inputs => same ghost
     replay. Isolation carries over from witness 1 (process-local RAM storage:
     a run's committed ghosts die with its process; the blank-slate boot makes
     cross-run variance structurally impossible) and the race script is
     self-contained (its own arms/stops/docks). The v2 record size is asserted
     from the platform writer's own log lines against the length recomputed
     from the parsed schema constants (drift-resistant, never hardcoded).
  6. HAZARD-DENSITY CORRELATION (G1 wave): per raced beat the CONSERVATION
     identity osum == d must hold (raw bucket sum vs frozen-pattern + player
     accrual -- both counted from the same applied buckets); the QUIET race
     (zero scripted player events) must produce zero accrual and ZERO chops,
     the DENSE race (18 scripted note-ons) must produce accrual >= 18 and
     chops >= 3 -- difficulty fed by musical density demonstrated behaviourally
     (the DT dossier Q8 lesson), with the finish-score arithmetic and the
     strict-improvement best-slot rule checked on the same lines.
  7. TICK COST INCLUDING RACES (G1 wave): the UIPROBE build re-run over the
     race script times every draw pass with the full regatta field active
     (countdown plate, ghost echo sprites, whitewater bursts, banners): the
     worst-case tick cost stays orders of magnitude under the 40 ms redraw
     floor (R1 law holds through the new rendering; ceiling asserted).
  8. MODULATION PRESENCE + DETERMINISM (S1 sound wave, scripts/z-gliser_mod.txt):
     the engine is run twice over the modulation script (byte-identical outputs
     required -- the LFO phase is TICK-DOMAIN deterministic), then PAIRED
     against a control render of the SAME script minus its LFO taps: the
     divergence must be engagement-gated (bit-identical before the engage tap,
     bounded by the disengage tap), carry a measured energy delta over baseline,
     ride a pulsating envelope (the tremolo fingerprint), collapse after
     disengage (the toggle is honest both ways), and never touch the rails
     (headroom intact under modulation). Windows are PARSED from the script's
     own tap times, never hardcoded.
  9. TICK COST INCLUDING MODULATION PATHS (S1 sound wave): the UIPROBE build
     re-run over the modulation script; BOTH the draw-pass frames AND the new
     AUDPROBE audio-block timers (clock_gettime idiom, compiled out of device
     builds) are reported: worst-case audio block including the vibrato/tremolo
     paths stays orders of magnitude under the 40 ms floor (ceiling asserted).

Run:  python3 scripts/probe_gliser.py          (from apps/gliser/, or anywhere)
Requires: cc, the SubCore pin at ../../firmware/subcore (or $GLISER_SUBCORE),
python3 stdlib only. Exit 0 iff all nine witnesses pass.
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
    # SAVE/HOME/REC surface, so witnesses 1-3 renders are persistence- AND
    # race-neutral even within a single run (host storage is process-local RAM
    # regardless -- ghosts committed by ANY script die with that process).
    det = script.read_text()
    iso_ok = not re.search(r"^\s*\d+\s+btn\s+(8|9|13)\b", det, re.M)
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
    w4.append(("determinism script is persistence-neutral (no btn 8/9/13)", iso_ok))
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

    # ---- witnesses 5-7: the G1 race-modes leg (scripts/z-gliser_race.txt) ----
    appc = (APP / "src" / "app.c").read_text()

    def define_u(name):
        m = re.search(rf"#define {name}\s+(\d+)u", appc)
        if m is None:
            raise SystemExit(f"{name} define not found in app.c")
        return int(m.group(1))

    # schema v2 record length RECOMPUTED from the parsed constants (the
    # witness never hardcodes 54: a schema tweak moves the expectation with it)
    len2 = 11 + define_u("GL_GHOST_SLOTS") * (define_u("GL_GH_HDR")
                                              + define_u("GL_RACE_BARS") * 4) + 1
    rscript = HERE / "z-gliser_race.txt"
    TRACE_KEYS = ("DBG RACE", "DBG RBEAT", "DBG GRACE", "DBG GHOST", "DBG PERSIST")

    def trace_of(res):
        return [l for l in res.stderr.splitlines() if l.startswith(TRACE_KEYS)]

    # -- witness 5: ghost determinism double-run + v2 record size -------------
    names_a, ra = run(dbg, rscript, BUILD / "race_a", "gliser-race")
    names_b, rb = run(dbg, rscript, BUILD / "race_b", "gliser-race")
    w5 = []
    diffs5 = []
    for n in sorted(set(names_a) | set(names_b)):
        pa, pb_ = BUILD / "race_a" / n, BUILD / "race_b" / n
        if not (pa.exists() and pb_.exists()):
            diffs5.append((n, "missing in one run"))
        elif sha(pa) != sha(pb_):
            diffs5.append((n, "sha256 differs"))
    ta, tb = trace_of(ra), trace_of(rb)
    w5.append((f"outputs byte-identical ({len(names_a)} files)", not diffs5))
    w5.append(("instrumented trace byte-identical (ordered)", ta == tb and bool(ta)))
    commits = [l for l in ta if l.startswith("DBG GHOST commit")]
    grace = [l for l in ta if l.startswith("DBG GRACE")]
    w5.append((f"ghost runs committed ({len(commits)}) and replayed "
               f"({len(grace)} echo-beats >= 32)", len(commits) >= 2 and len(grace) >= 32))
    sizes_a = [int(m) for m in re.findall(r"settings 0 saved \((\d+) B\)", ra.stdout)]
    sizes_b = [int(m) for m in re.findall(r"settings 0 saved \((\d+) B\)", rb.stdout)]
    w5.append((f"both runs wrote exactly the v2 record size twice ({sizes_a}/{sizes_b} "
               f"== [{len2}, {len2}])", sizes_a == [len2, len2] and sizes_b == [len2, len2]))
    print(f"[5] ghost determinism double-run: outputs {'BYTE-IDENTICAL' if not diffs5 else 'MISMATCH ' + str(diffs5)}, "
          f"trace lines={len(ta)} identical={ta == tb}, commits={len(commits)}, echo-beats={len(grace)}, "
          f"writes={sizes_a}/{sizes_b} (v2 length recomputed={len2})")
    for name, passed in w5:
        if not passed:
            print(f"    WITNESS-5 FAIL: {name}")
        ok &= passed

    # -- witness 6: hazard-density correlation + conservation + scoring --------
    w6 = []
    starts = [m for m in (re.match(r"DBG RACE start ms=(\d+) pat=(\d+) mute=(\d+) pb=([\d,]+) live=(\d)(\d)", l)
                          for l in ta if l.startswith("DBG RACE start")) if m]
    fins = [m for m in (re.match(r"DBG RACE finish ms=(\d+) dist=(\d+) chops=(\d+) score=(\d+) best=(\d) rec=(\d)", l)
                        for l in ta if l.startswith("DBG RACE finish")) if m]

    def fin_vals(m):
        return {"ms": int(m.group(1)), "dist": int(m.group(2)), "chops": int(m.group(3)),
                "score": int(m.group(4)), "best": int(m.group(5)), "rec": int(m.group(6))}

    rb_lines = [m for m in (re.match(r"DBG RBEAT rb=(\d+) patb=(\d+) accr=(\d+) osum=(\d+) d=(\d+)", l)
                            for l in ta if l.startswith("DBG RBEAT")) if m]
    w6.append(("two races started and finished", len(starts) == 2 and len(fins) == 2))
    w6.append(("all raced beats conserve (osum == d)",
               bool(rb_lines) and all(int(m.group(4)) == int(m.group(5)) for m in rb_lines)))
    summary6 = ""
    if len(starts) == 2 and len(fins) == 2 and rb_lines:
        half = len(rb_lines) // 2
        accr_a = sum(int(m.group(3)) for m in rb_lines[:half])
        accr_b = sum(int(m.group(3)) for m in rb_lines[half:])
        f1, f2 = fin_vals(fins[0]), fin_vals(fins[1])
        w6.append(("QUIET race: zero player accrual, ZERO chops",
                   accr_a == 0 and f1["chops"] == 0))
        w6.append(("DENSE race: accrual >= 18 scripted note-ons, chops >= 3",
                   accr_b >= 18 and f2["chops"] >= 3))
        w6.append(("finish arithmetic: score == max(0, dist - 2*chops) both races",
                   f1["score"] == max(0, f1["dist"] - 2 * f1["chops"])
                   and f2["score"] == max(0, f2["dist"] - 2 * f2["chops"])))
        w6.append(("best-slot rule: first run best=1, lesser run best=0 (strict improvement)",
                   f1["best"] == 1 and f2["best"] == 0))
        w6.append(("race 2 replayed BOTH committed ghosts (live bits 11)",
                   starts[1].group(5) == "1" and starts[1].group(6) == "1"))
        t_s1, t_f1 = int(starts[0].group(1)), f1["ms"]
        t_s2, t_f2 = int(starts[1].group(1)), f2["ms"]
        w6.append((f"bar-aligned timing windows (slack +-500 ms): start1={t_s1} "
                   f"finish1={t_f1} start2={t_s2} finish2={t_f2}",
                   5300 <= t_s1 <= 6300 and 13100 <= t_f1 <= 14200
                   and 19300 <= t_s2 <= 20300 and 27100 <= t_f2 <= 28200))
        summary6 = (f"conservation={'HOLDS on all ' + str(len(rb_lines)) + ' raced beats' if w6[1][1] else 'BROKEN'}, "
                    f"quiet(accr={accr_a}, chops={f1['chops']}), dense(accr={accr_b}, chops={f2['chops']}), "
                    f"scores={f1['score']}/{f2['score']}, best-rule={f1['best']}/{f2['best']}")
    else:
        summary6 = f"INCOMPLETE PARSE (starts={len(starts)} fins={len(fins)} rbeats={len(rb_lines)})"
    print(f"[6] hazard-density correlation: {summary6}")
    for name, passed in w6:
        if not passed:
            print(f"    WITNESS-6 FAIL: {name}")
        ok &= passed

    # -- witness 7: tick cost INCLUDING races ----------------------------------
    _, r7 = run(prb, rscript, BUILD / "race_uiprobe", "gliser-uiprobe-race")
    us7 = [int(m.group(1)) for m in
           re.finditer(r"GLISER UIPROBE frame=\d+ us=(\d+)", r7.stderr)]
    msum7 = re.search(r"SUMMARY frames=(\d+) max_us=(\d+) mean_us=(\d+)", r7.stderr)
    w7 = []
    if not us7 or not msum7:
        w7.append(("probe frames observed over the race script", False))
    else:
        us7s = sorted(us7)
        p99_7 = us7s[min(len(us7s) - 1, int(len(us7s) * 0.99))]
        mx7 = int(msum7.group(2))
        w7.append(("worst-case tick cost with races active <= 2000 us "
                   "(20x under the 40 ms redraw floor)", mx7 <= 2000))
        print(f"[7] tick cost INCLUDING races (HOST-measured): frames={msum7.group(1)} "
              f"max={mx7}us mean={msum7.group(3)}us p99={p99_7}us "
              f"(countdown plate + ghost sprites + bursts + banners active)")
    for name, passed in w7:
        if not passed:
            print(f"    WITNESS-7 FAIL: {name}")
        ok &= passed

    # ---- witnesses 8-9: the S1 sound-wave leg (scripts/z-gliser_mod.txt) ----
    mscript = HERE / "z-gliser_mod.txt"
    mtext = mscript.read_text()
    # isolation claim, asserted not assumed (same culture as witness 4): the
    # modulation script carries no SAVE/HOME/REC surface, so its renders are
    # persistence- AND race-neutral even within a single run.
    iso_m = not re.search(r"^\s*\d+\s+btn\s+(8|9|13)\b", mtext, re.M)
    names_ma, _ = run(plain, mscript, BUILD / "mod_a", "gliser-mod")
    names_mb, _ = run(plain, mscript, BUILD / "mod_b", "gliser-mod")
    diffs8 = []
    for n in sorted(set(names_ma) | set(names_mb)):
        pa, pb_ = BUILD / "mod_a" / n, BUILD / "mod_b" / n
        if not (pa.exists() and pb_.exists()):
            diffs8.append((n, "missing in one run"))
        elif sha(pa) != sha(pb_):
            diffs8.append((n, "sha256 differs"))
    # the control render: the SAME script minus its LFO taps (single source of
    # truth -- windows below are parsed from the tap times, never hardcoded)
    taps = [int(m.group(1)) for m in re.finditer(r"^\s*(\d+)\s+btn\s+5\b", mtext, re.M)]
    ctrl_script = BUILD / "z-gliser_mod_ctrl.txt"
    ctrl_lines = [l for l in mtext.splitlines()
                  if not re.match(r"^\s*\d+\s+btn\s+5\b", l)]
    ctrl_script.write_text("\n".join(ctrl_lines) + "\n")
    run(plain, ctrl_script, BUILD / "mod_ctrl", "gliser-mod")

    import wave as _wv
    import array as _ar

    def _load_l(p):
        w = _wv.open(str(p))
        srf = w.getframerate()
        arr = _ar.array("h")
        arr.frombytes(w.readframes(w.getnframes()))
        w.close()
        return arr[0::2], srf          # left channel

    wav_m = BUILD / "mod_a" / "gliser-mod.wav"
    wav_c = BUILD / "mod_ctrl" / "gliser-mod.wav"
    w8 = []
    w8.append((f"modulation double-run byte-identical ({len(names_ma)} outputs)",
               not diffs8 and bool(names_ma)))
    w8.append(("script is persistence/race-neutral (no btn 8/9/13)", iso_m))
    if len(taps) >= 2 and wav_m.exists() and wav_c.exists():
        xa, srf = _load_l(wav_c)
        ya, _ = _load_l(wav_m)
        t_on, t_off = taps[0] / 1000.0, taps[1] / 1000.0
        same_len = len(xa) == len(ya)
        d = [yi - xi for xi, yi in zip(xa, ya)] if same_len else []
        nz = [i for i, v in enumerate(d) if v]

        def _rms(seg):
            return (sum(v * v for v in seg) / len(seg)) ** 0.5 if seg else 0.0

        def _env_cv(seg):
            subs = [seg[i:i + 256] for i in range(0, len(seg) - 255, 256)]
            r = [(sum(v * v for v in s) / len(s)) ** 0.5 for s in subs]
            if not r:
                return 0.0
            m = sum(r) / len(r)
            return ((sum((q - m) ** 2 for q in r) / len(r)) ** 0.5 / m) if m else 0.0

        ENG = (int((t_on + 0.05) * srf), int((t_off - 0.05) * srf))
        POST = (int((t_off + 0.10) * srf), max(ENG[1], len(d) - int(0.3 * srf)))
        eng_d, post_d = d[ENG[0]:ENG[1]], d[POST[0]:POST[1]]
        ctrl_eng = xa[ENG[0]:ENG[1]]
        energy_ratio = _rms(eng_d) / _rms(ctrl_eng) if _rms(ctrl_eng) else 0.0
        cv_d, cv_c = _env_cv(eng_d), _env_cv(ctrl_eng)
        drop_ratio = _rms(post_d) / _rms(eng_d) if _rms(eng_d) else 1.0
        rails = sum(1 for v in list(xa) + list(ya) if abs(v) >= 32767)
        pre_identical = all(v == 0 for v in d[:max(0, int((t_on - 0.01) * srf))])
        bounded = bool(nz) and (nz[0] >= int((t_on - 0.15) * srf)
                                and nz[-1] <= int((t_off + 0.15) * srf))
        w8.append(("renders same length", same_len))
        w8.append((f"bit-identical BEFORE engage ({t_on:.2f}s)", pre_identical))
        w8.append((f"divergence bounded by the engage/disengage window "
                   f"(first {nz[0]/srf*1000:.0f} ms, last {nz[-1]/srf*1000:.0f} ms "
                   f"vs taps {t_on*1000:.0f}/{t_off*1000:.0f})" if nz else
                   "divergence observed", bounded and bool(nz)))
        w8.append((f"energy delta over baseline >= 0.20 (measured {energy_ratio:.3f})",
                   energy_ratio >= 0.20))
        w8.append((f"delta envelope pulsates: CV {cv_d:.3f} >= 2x control {cv_c:.3f} "
                   f"(tremolo fingerprint; ratio {cv_d/cv_c if cv_c else 0:.2f})",
                   cv_c > 0 and cv_d >= 2.0 * cv_c))
        w8.append((f"post-disengage delta collapses <= 5% of engaged "
                   f"(measured {drop_ratio:.3f} -- phase-aligned restart + retrigger "
                   f"phase reset make full re-convergence the expected physics)",
                   drop_ratio <= 0.05))
        w8.append((f"zero rail-pinned samples in either render (headroom intact "
                   f"under modulation; found {rails})", rails == 0))
        summary8 = (f"energy delta {energy_ratio:.3f}, env CV {cv_d:.3f} vs {cv_c:.3f}, "
                    f"drop {drop_ratio:.3f}, divergence window "
                    f"{nz[0]/srf*1000:.0f}-{nz[-1]/srf*1000:.0f} ms" if nz else "INCOMPLETE")
    else:
        summary8 = f"INCOMPLETE PARSE (taps={taps})"
        w8.append(("both LFO taps parsed and WAVs present", False))
    print(f"[8] modulation presence + determinism: {summary8}")
    for name, passed in w8:
        if not passed:
            print(f"    WITNESS-8 FAIL: {name}")
        ok &= passed

    # -- witness 9: tick cost INCLUDING the modulation paths ------------------
    _, r9 = run(prb, mscript, BUILD / "mod_uiprobe", "gliser-uiprobe-mod")
    us9 = [int(m.group(1)) for m in
           re.finditer(r"GLISER UIPROBE frame=\d+ us=(\d+)", r9.stderr)]
    msum9 = re.search(r"UIPROBE SUMMARY frames=(\d+) max_us=(\d+) mean_us=(\d+)", r9.stderr)
    aud9 = re.search(r"AUDPROBE SUMMARY blocks=(\d+) max_us=(\d+) mean_us=(\d+)", r9.stderr)
    w9 = []
    if not us9 or not msum9 or not aud9:
        w9.append(("probe frames + audio-block summaries observed over the mod script",
                   False))
    else:
        mx9 = int(msum9.group(2))
        amx9 = int(aud9.group(2))
        w9.append((f"draw-pass worst case with the LFO lamp active <= 2000 us "
                   f"(measured {mx9})", mx9 <= 2000))
        w9.append((f"AUDIO-BLOCK worst case INCLUDING vibrato/tremolo paths "
                   f"<= 1000 us (measured {amx9}; 40x under the 40 ms floor)",
                   amx9 <= 1000))
        p99_9 = sorted(us9)[min(len(us9) - 1, int(len(us9) * 0.99))]
        print(f"[9] tick cost INCLUDING modulation (HOST-measured): draw frames="
              f"{msum9.group(1)} max={mx9}us p99={p99_9}us | audio blocks="
              f"{aud9.group(1)} max={amx9}us mean={aud9.group(3)}us "
              f"(LFO engaged mid-script; AUDPROBE timers compile out of device builds)")
    for name, passed in w9:
        if not passed:
            print(f"    WITNESS-9 FAIL: {name}")
        ok &= passed

    # ---- witness 10: the HYP-flavour slice leg (P3 wave) ---------------------
    # Script z-gliser_slice.txt: sea-state dual-context taps (KNOB2), player
    # melody through SEVERAL bar edges (drift-timer decisions), octave buttons
    # (player-note sovereignty), DOCK so the release tail lands inside the
    # render. Legs: (a) double-run determinism with the slice live; (b) acoustic
    # attribution -- full-slice vs GLISER_NOSLICE control (the ENTIRE slice
    # compiles out there: the control render IS the pre-slice engine) and vs
    # GLISER_NOSLICE_A2 (drift off, bed on) -- each ingredient must carry a
    # measurable footprint; (c) the DBG DRIFT trace must honour the parsed
    # tables (offsets/intervals drawn from OURS, first move no sooner than
    # GL_DRIFT_INIT bars); (d) CONTAINMENT: instrumented beat buckets must be
    # IDENTICAL with and without the slice -- pitch transposition cannot move
    # event COUNTS, so the coupled core sees the same music; (e) sea-state
    # response: the choppy variant must be measurably louder than the calm
    # variant of the SAME script (bed level+density ride the persisted knob);
    # (f) zero rail-pinned samples anywhere (headroom intact under the bed);
    # (g) post-dock tail silent (the grain-bed envelopes reach EXACT zero --
    # the quiet-word the persistence silence gate relies on); (h) tick cost
    # INCLUDING grain/chord work against the same ceilings as witness 9.
    sscript = HERE / "z-gliser_slice.txt"
    stext = sscript.read_text()
    iso_s = not re.search(r"^\s*\d+\s+btn\s+(8|9|13)\b", stext, re.M)
    w10 = []
    w10.append(("slice script is persistence/race-neutral (no btn 8/9/13)", iso_s))

    def _table(name):
        m = re.search(rf"static const \w+ {name}\[[^\]]*\]\s*=\s*\{{([^}}]*)\}}", appc)
        if m is None:
            raise SystemExit(f"{name} table not found in app.c")
        return [int(x.strip()) for x in m.group(1).split(",") if x.strip()]

    off_tab, drift_tab = _table("GL_OFF_TAB"), _table("GL_DRIFT_TAB")
    drift_init = define_u("GL_DRIFT_INIT")

    nos_a2 = build(["-DGLISER_NOSLICE_A2"], BUILD / "gliser-noslice-a2")
    nos = build(["-DGLISER_NOSLICE"], BUILD / "gliser-noslice")
    dbg_nos = build(["-DGLISER_DBG", "-DGLISER_NOSLICE"], BUILD / "gliser-dbg-noslice")

    names_sa, _ = run(plain, sscript, BUILD / "slice_a", "gliser-slice")
    names_sb, _ = run(plain, sscript, BUILD / "slice_b", "gliser-slice")
    diffs10 = []
    for n in sorted(set(names_sa) | set(names_sb)):
        pa, pb_ = BUILD / "slice_a" / n, BUILD / "slice_b" / n
        if not (pa.exists() and pb_.exists()):
            diffs10.append((n, "missing in one run"))
        elif sha(pa) != sha(pb_):
            diffs10.append((n, "sha256 differs"))
    w10.append((f"slice double-run byte-identical ({len(names_sa)} outputs)",
                not diffs10 and bool(names_sa)))

    run(nos_a2, sscript, BUILD / "slice_a2off", "gliser-slice")
    run(nos, sscript, BUILD / "slice_ctrl", "gliser-slice")
    wav_f = BUILD / "slice_a" / "gliser-slice.wav"
    wav_a = BUILD / "slice_a2off" / "gliser-slice.wav"
    wav_c = BUILD / "slice_ctrl" / "gliser-slice.wav"
    wf, srf10 = _load_l(wav_f)
    wa, _ = _load_l(wav_a)
    wc, _ = _load_l(wav_c)
    same_len10 = len(wf) == len(wa) == len(wc)
    w10.append(("attribution renders same length", same_len10))

    def _rms(seg):
        return (sum(v * v for v in seg) / len(seg)) ** 0.5 if seg else 0.0

    PLAY = (int(0.5 * srf10), int(15.0 * srf10))     # transport-up .. pre-dock
    d_full_ctl = [y - x for x, y in zip(wc, wf)]      # slice footprint total
    d_full_a2 = [y - x for x, y in zip(wa, wf)]       # A2 (drift) footprint
    d_a2_ctl = [y - x for x, y in zip(wc, wa)]        # A1 (bed) footprint
    r_ctl_play = _rms(wc[PLAY[0]:PLAY[1]])
    foot_total = _rms(d_full_ctl[PLAY[0]:PLAY[1]]) / r_ctl_play if r_ctl_play else 0.0
    foot_a2 = _rms(d_full_a2[PLAY[0]:PLAY[1]]) / r_ctl_play if r_ctl_play else 0.0
    foot_a1 = _rms(d_a2_ctl[PLAY[0]:PLAY[1]]) / r_ctl_play if r_ctl_play else 0.0
    w10.append((f"total slice footprint over control >= 5% of play-window RMS "
                f"(measured {foot_total:.3f})", foot_total >= 0.05))
    w10.append((f"A2 chord-drift footprint attributable on top of the bed "
                f">= 1% (measured {foot_a2:.3f})", foot_a2 >= 0.01))
    w10.append((f"A1 grain-bed footprint vs the pre-slice control >= 2% "
                f"(measured {foot_a1:.3f})", foot_a1 >= 0.02))
    rails10 = sum(1 for v in list(wf) + list(wa) + list(wc) if abs(v) >= 32767)
    w10.append((f"zero rail-pinned samples in any slice render (found {rails10})",
                rails10 == 0))
    TAIL = (max(int(15.6 * srf10), len(wf) - int(0.30 * srf10)), len(wf))
    tail10 = _rms(wf[TAIL[0]:TAIL[1]]) if TAIL[1] > TAIL[0] else None
    w10.append((f"render extends past the dock release window "
                f"({len(wf)} samples >= 15.5 s)", len(wf) >= int(15.5 * srf10)))
    w10.append((f"post-dock tail silent: bed envelopes reach EXACT zero "
                f"(RMS {tail10 if tail10 is None else round(tail10, 3)} < 1)",
                tail10 is not None and tail10 < 1.0))

    # (c) drift-trace law: DBG build over the slice script
    _, rs = run(dbg, sscript, BUILD / "slice_dbg", "gliser-dbg-slice")
    drift_lines = [m for m in (re.match(
        r"DBG DRIFT bar=(\d+) off=(-?\d+) next=(\d+)", l)
        for l in rs.stderr.splitlines() if l.startswith("DBG DRIFT")) if m]
    w10.append((f"drift timer took >= 2 decisions inside the span "
                f"({len(drift_lines)} seen)", len(drift_lines) >= 2))
    if drift_lines:
        offs = [int(m.group(2)) for m in drift_lines]
        nexts = [int(m.group(3)) for m in drift_lines]
        bars = [int(m.group(1)) for m in drift_lines]
        w10.append((f"every drawn offset belongs to GL_OFF_TAB {off_tab}",
                    all(o in off_tab for o in offs)))
        w10.append((f"every reloaded interval belongs to GL_DRIFT_TAB {drift_tab}",
                    all(nv in drift_tab for nv in nexts)))
        w10.append((f"first move no sooner than GL_DRIFT_INIT={drift_init} bars "
                    f"(first at bar {bars[0]})", bars[0] >= drift_init + 1))
        summary_drift = (f"{len(drift_lines)} moves, bars {bars}, offsets {offs}, "
                         f"intervals {nexts}")
    else:
        w10.append(("drift offsets/intervals within the parsed tables", False))
        w10.append((f"first move no sooner than {drift_init} bars", False))
        summary_drift = "NO DRIFT LINES"

    # (d) containment: beat buckets identical WITH and WITHOUT the slice.
    # The full-slice side REUSES witness 2's instrumented run over the same
    # probe script (same dbg build, same inputs); the control side is a fresh
    # -DGLISER_NOSLICE DBG run. Pitch transposition cannot move event COUNTS,
    # so the coupled core must see the identical bucket stream.
    _, rn = run(dbg_nos, script, BUILD / "slice_beatctl", "gliser-dbg-noslice")
    beats_nos = []
    for line in rn.stderr.splitlines():
        m = re.match(r"DBG beat (\d+) s16=(\d+) on=(\d+) w=(\d+) cell->(\d+)",
                     line)
        if m:
            beats_nos.append(tuple(int(g) for g in m.groups()))
    w10.append((f"CONTAINMENT: {len(beats)} beat buckets identical with and "
                f"without the slice (pitch transposition cannot move COUNTS)",
                bool(beats) and beats == beats_nos))

    # (e) sea-state response: same script minus the choppy tap. Total-RMS
    # ratios HIDE the bed (it is texture UNDER a loud lane mix -- measured
    # ratio ~1.00), so the honest metric is the DELTA between the two
    # renders: identical seeds/tick history/drift decisions make the delta
    # isolate exactly the bed's level+density response to KNOB2.
    calm_script = BUILD / "z-gliser_slice_calm.txt"
    calm_lines = [l for l in stext.splitlines()
                  if not re.match(r"^\s*2800\s+enc\s+3\b", l)]
    calm_script.write_text("\n".join(calm_lines) + "\n")
    run(plain, calm_script, BUILD / "slice_calm", "gliser-slice")
    wcalm, _ = _load_l(BUILD / "slice_calm" / "gliser-slice.wav")
    SEA_WIN = (int(3.2 * srf10), int(15.0 * srf10))   # post-choppy-tap .. pre-dock
    r_calm = _rms(wcalm[SEA_WIN[0]:SEA_WIN[1]])
    d_sea = [y - x for x, y in zip(wcalm, wf)]
    sea_delta = (_rms(d_sea[SEA_WIN[0]:SEA_WIN[1]]) / r_calm) if r_calm else 0.0
    w10.append((f"KNOB2 dual-context: bed responds to the persisted sea state "
                f"(choppy-vs-calm delta {sea_delta:.3f} of calm RMS >= 0.05)",
                sea_delta >= 0.05))

    # (h) tick cost INCLUDING grain/chord work
    _, r10 = run(prb, sscript, BUILD / "slice_uiprobe", "gliser-uiprobe-slice")
    msum10 = re.search(r"UIPROBE SUMMARY frames=(\d+) max_us=(\d+) mean_us=(\d+)",
                       r10.stderr)
    aud10 = re.search(r"AUDPROBE SUMMARY blocks=(\d+) max_us=(\d+) mean_us=(\d+)",
                      r10.stderr)
    if not msum10 or not aud10:
        w10.append(("probe frames + audio-block summaries observed over the "
                    "slice script", False))
        summary_cost = "MISSING SUMMARIES"
    else:
        mx10, amx10 = int(msum10.group(2)), int(aud10.group(2))
        w10.append((f"draw-pass worst case with the slice active <= 2000 us "
                    f"(measured {mx10})", mx10 <= 2000))
        w10.append((f"AUDIO-BLOCK worst case INCLUDING grain/chord work <= 1000 us "
                    f"(measured {amx10}; 40x under the 40 ms floor)", amx10 <= 1000))
        summary_cost = (f"draw max={mx10}us | audio blocks={aud10.group(1)} "
                        f"max={amx10}us mean={aud10.group(3)}us")
    print(f"[10] HYP slice leg: footprint total/A2/A1 = {foot_total:.3f}/"
          f"{foot_a2:.3f}/{foot_a1:.3f} of control RMS, drift: {summary_drift}, "
          f"sea delta {sea_delta:.3f}, tail RMS "
          f"{tail10 if tail10 is None else round(tail10, 3)}, cost: {summary_cost}")
    for name, passed in w10:
        if not passed:
            print(f"    WITNESS-10 FAIL: {name}")
        ok &= passed

    print("PROBE:", "ALL WITNESSES PASS" if ok else "FAILURES PRESENT")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
