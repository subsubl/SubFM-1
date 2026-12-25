#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""regen_golden.py -- the golden-audio fixture ritual (S0 sound wave).

The committed WAV under tests/golden/ is a SAMPLE-EXACT reference render of
scripts/z-gliser_audio.txt through the engine. This tool is the ONLY sanctioned
way it changes (house discipline: "regenerate, do not hand-edit" -- the same
ritual shape as gen_tables.py / gen_tones.py --write in apps/subtest):

  python3 scripts/regen_golden.py           # render + COMPARE vs committed
                                            # (exit 1 on any drift: a diff here
                                            #  means the engine's audio math
                                            #  moved -- adjudicate BEFORE
                                            #  re-baselining, never silently)
  python3 scripts/regen_golden.py --write   # render + OVERWRITE the golden
                                            # and rewrite MANIFEST.txt

Re-baselining rule (TECHNICAL.md section 15.2 tolerance policy): a golden may
be regenerated ONLY when a wave legitimately changes audio math, and the
regeneration must be announced in the wave's docs + PR body with the old/new
sha pair. Witnesses that encode the old numbers are re-baselined in the SAME
commit, with their own rationale. A silent golden update is a suite violation.

Build flags mirror probe_gliser.py's plain build exactly (-DDINGHY_HOST, no
probe/debug defines), so the golden tracks what the acceptance renders see.
ENV HYGIENE: run repo tooling with `env -u PYTHONPATH -u VIRTUAL_ENV
-u PYTHONHOME` and a /usr/bin-first PATH (the agent-venv Pillow-leak law).

Stdlib only. Exit 0 iff the render matches the committed golden (or --write
succeeded); exit 1 on drift; exit 2 on missing prerequisites.
"""
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

HERE = Path(__file__).resolve().parent          # apps/gliser/scripts
APP = HERE.parent                               # apps/gliser
ROOT = APP.parents[1]                           # repo root
SUBCORE = Path(os.environ.get("GLISER_SUBCORE", ROOT / "firmware" / "subcore"))
GOLDEN_DIR = APP / "tests" / "golden"
SCRIPT = HERE / "z-gliser_audio.txt"


def die(msg, code):
    print(f"regen_golden: {msg}", file=sys.stderr)
    raise SystemExit(code)


def build(out_bin):
    if shutil.which("cc") is None:
        die("no C compiler (cc) on PATH -- cannot render the golden", 2)
    cmd = ["cc", "-O2", "-Wall", "-Wno-unused-function", "-DDINGHY_HOST",
           '-DAPP_VER="dev"',
           f"-I{SUBCORE}/firmware/hal", f"-I{SUBCORE}/firmware/src",
           f"-I{SUBCORE}/firmware/gen", "-o", str(out_bin),
           str(APP / "src" / "app.c")]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    if r.returncode != 0:
        die(f"host build failed rc={r.returncode}\n{r.stdout[-2000:]}\n{r.stderr[-2000:]}", 2)


def render(binary, outdir, prefix):
    outdir.mkdir(parents=True, exist_ok=True)
    r = subprocess.run([str(binary), prefix, str(SCRIPT)],
                       cwd=str(outdir), capture_output=True, text=True, timeout=300)
    if r.returncode != 0:
        die(f"render failed rc={r.returncode}\n{r.stdout[-1500:]}\n{r.stderr[-1500:]}", 2)
    wav = outdir / f"{prefix}.wav"
    if not wav.exists():
        die("render produced no WAV", 2)
    return wav


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def frames_of(path):
    with wave.open(str(path)) as w:
        return w.getnframes(), w.getframerate()


def main():
    write = "--write" in sys.argv
    golden = GOLDEN_DIR / "gliser_audio.wav"
    manifest = GOLDEN_DIR / "MANIFEST.txt"
    with tempfile.TemporaryDirectory(prefix="gliser-golden-") as td:
        td = Path(td)
        binary = td / "gliser-golden"
        build(binary)
        # render TWICE even in --write mode: the fixture contract is that the
        # phrase is sample-exact stable across repeated renders; a self-
        # unstable render must never become the golden.
        w1 = render(binary, td / "r1", "g1")
        w2 = render(binary, td / "r2", "g2")
        if sha(w1) != sha(w2):
            die("INTERNAL: repeated renders of the SAME binary differ -- "
                "the engine is not sample-exact stable; fix that before "
                "touching any golden", 1)
        n_frames, rate = frames_of(w1)
        fresh_sha = sha(w1)
        print(f"regen_golden: fresh render sha256 {fresh_sha}")
        print(f"regen_golden: frames {n_frames} @ {rate} Hz, script {SCRIPT.name}")
        if write:
            GOLDEN_DIR.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(w1, golden)
            engine_sha = sha(APP / "src" / "app.c")
            manifest.write_text(
                "# GLISER golden-audio fixtures -- machine-written by "
                "scripts/regen_golden.py --write.\n"
                "# Regeneration ritual + tolerance policy: TECHNICAL.md "
                "section 15.2. Never hand-edit.\n"
                f"gliser_audio.wav sha256={fresh_sha} frames={n_frames} "
                f"rate={rate} script=scripts/{SCRIPT.name} "
                f"engine_sha256_at_generation={engine_sha}\n")
            print(f"regen_golden: WROTE {golden} ({golden.stat().st_size} B) "
                  f"+ rewrote MANIFEST.txt")
            return 0
        # compare mode: the committed golden must still match this render
        if not golden.exists():
            die(f"committed golden missing ({golden}) -- run --write once to "
                "create it, then commit", 2)
        comp_sha = sha(golden)
        comp_frames, _ = frames_of(golden)
        if comp_sha == fresh_sha and comp_frames == n_frames:
            print(f"regen_golden: COMPARE OK -- committed golden matches the "
                  f"fresh render byte-for-byte ({comp_sha[:16]}...)")
            return 0
        print(f"regen_golden: DRIFT -- committed {comp_sha[:16]}... "
              f"({comp_frames} frames) vs fresh {fresh_sha[:16]}... "
              f"({n_frames} frames)", file=sys.stderr)
        print("regen_golden: the engine's audio math MOVED. Adjudicate per the "
              "tolerance policy (TECHNICAL.md 15.2): announce old/new shas, "
              "re-baseline witnesses in the same commit, NEVER silent.",
              file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())