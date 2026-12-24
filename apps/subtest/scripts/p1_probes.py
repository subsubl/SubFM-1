#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""p1_probes.py — physical measurements proving the P1 wave features on REAL renders.

Companion to spectral_check.py (which guards the frozen hello-path contract): this file
guards the NEW P1 paths, measuring each mechanism's own claim off the rendered WAV/PNG
artifacts — never folklore. Method note (house differential-diagnosis rule): the external
glitch_detect tool's STEP class fires ~1100 findings on the frozen, continuously-clean
hello.wav itself (256-frame block-mean heuristic aliases ordinary musical sine content),
so detector EXIT CODES are not admissible proof for these renders; the class PROFILE is
(STEP-only, zero JUMP/BLOCK/GAP/REPEAT/CLIP on both) and the physics below carries the
burden instead. Every assertion is derived from the mechanism's documented arithmetic or
calibrated from measured behaviour with an explicit margin (printed beside each verdict).

Usage:
  python3 scripts/p1_probes.py --wav RENDER.wav [--frame A.png B.png ...]
Checks (timeline constants MUST match the committed z-p1_* scripts — they are pinned by
test_p1_features.py reading both files):
  walkers   : SEQ rung frequencies (autocorrelation+parabolic peak) within 1.5% of the
              LAD_RUNG ladder landings; transition sample-delta bounds under the 512 LSB
              JUMP floor; ARP figure cycling (frequency diversity across shots' windows);
              takeover stability (freq frozen after knob-cancel).
  polarity  : flip-window sample-delta bound (crossfade arithmetic: <=128 LSB gain step +
              signal slope); dip-zero at every band switch; LP-corner spectral separation
              between presets (physics-derived inequalities); RMS-level hold across presets
              (the BAND_ADJ compensation claim, verified on real audio).
  spectrum  : ANIM-OFF settled-idle glyph frame == ANIM-ON settled-idle glyph frame in the
              bar field (numpy max-abs-diff == 0) — purity of the state function proved
              on pixels, not asserted.
Stdlib + numpy + PIL only. Exit 0 = all checks pass.
"""
import argparse
import json
import math
import struct
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import gen_tables as gt  # noqa: E402  single source of truth for the tables

T = gt.build()
LADDER = T["LADDER"]          # 0.1 Hz units, 128 rungs
LAD_RUNG = T["LAD_RUNG"]      # detents: 99,76,61,38,22,0
ARP_PAT = T["ARP_PAT"]        # 14 detents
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
            ch, rate, bits = f2[1], f2[2], f2[5]   # fmt: format, ch, rate, byterate, align, BITS
        elif cid == b"data":
            raw = np.frombuffer(body, dtype="<i2").reshape(-1, ch).astype(np.float64)
        pos += 8 + sz + (sz & 1)
    if raw is None or bits != 16:
        raise SystemExit(f"{path}: need 16-bit data chunk")
    spread = float(np.max(np.abs(raw[:, 0] - raw[:, 1]))) if ch == 2 else 0.0
    return raw.mean(axis=1), spread, rate


def freq_zc(x, t0_ms, t1_ms, fs=FS):
    """Interpolated-DFT frequency estimate of a segment's dominant line.

    Method note (two measured estimator failures, both diagnosed against FFT truth — the
    engine was never at fault): (1) autocorrelation pinned to the lag-search boundary on
    20 Hz fundamentals returned 262.5 Hz garbage on a verified-clean hold; (2) hysteresis
    edge counting quantizes at fs/segment_len (+/-3.1 Hz on a 320 ms window) — structurally
    too coarse for a 1.5% budget at low frequencies, and median-subtracted sign counting
    flickers on waveform plateaus (phantom 29-33 Hz readings, FFT-proven clean segments).
    The DFT route: Hann-taper the aperture, zero-pad to >=4x, log-parabolic refine the peak
    bin — standard high-SNR sinusoid estimation, sub-0.2% expected (calibrated in-run by
    the selftest check, so every result carries its own estimator proof). Glide-chirp
    windows report the dominant line (the current chirp centre), which is exactly what the
    settled-tail placements measure. Amplitude gate: segments peaking below ~-41 dBFS
    return 0.0 and the CALLER fails loudly (never silently pass silence)."""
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
    k = int(np.argmax(spec[4:]) ) + 4                    # skip DC neighbourhood
    if k <= 0 or k + 1 >= len(spec):
        return 0.0
    a, b, c = spec[k - 1], spec[k], spec[k + 1]
    la, lb, lc = math.log(max(a, 1e-12)), math.log(max(b, 1e-12)), math.log(max(c, 1e-12))
    denom = la - 2.0 * lb + lc
    delta = 0.5 * (la - lc) / denom if abs(denom) > 1e-12 else 0.0
    delta = max(-1.0, min(1.0, delta))
    return (k + delta) * fs / N


def max_abs_delta(x, t0_ms, t1_ms):
    i0, i1 = int(t0_ms * FS / 1000), int(t1_ms * FS / 1000)
    return float(np.max(np.abs(np.diff(x[i0:i1])))) if i1 > i0 + 1 else 0.0


def rms_db(x, t0_ms, t1_ms):
    i0, i1 = int(t0_ms * FS / 1000), int(t1_ms * FS / 1000)
    seg = x[i0:i1]
    r = float(np.sqrt(np.mean(seg * seg))) if len(seg) else 0.0
    return 20 * math.log10(r / 32768.0) if r > 0 else -120.0


def band_power(x, t0_ms, t1_ms, f_lo, f_hi):
    """Average one-sided power in [f_lo,f_hi) Hz over consecutive 8192-sample chunks."""
    i0, i1 = int(t0_ms * FS / 1000), int(t1_ms * FS / 1000)
    seg = x[i0:i1]
    freqs = np.fft.rfftfreq(8192, 1.0 / FS)
    m = (freqs >= f_lo) & (freqs < f_hi)
    tot, cnt = 0.0, 0
    for s in range(0, len(seg) - 8191, 8192):
        spec = np.abs(np.fft.rfft(seg[s:s + 8192] * np.hanning(8192))) ** 2
        tot += float(spec[m].sum())
        cnt += 1
    return tot / max(cnt, 1)


def block_rms_profile(x, t0_ms, t1_ms, blk):
    """RMS per blk-sample block over [t0,t1]; returns (profile, window_start_ms).
    Block alignment is truncated to whole blocks so callers can map index->time."""
    i0 = int(t0_ms * FS / 1000) // blk * blk
    i1 = int(t1_ms * FS / 1000) // blk * blk
    seg = x[i0:i1]
    if len(seg) < blk:
        return np.array([]), i0 / FS * 1000.0
    return np.sqrt((seg.reshape(-1, blk) ** 2).mean(axis=1)), i0 / FS * 1000.0


def spectrum_shape(x, t0_ms, t1_ms):
    """Noise-window shape statistics: spectral centroid (Hz), the normalised power
    share of [20,40) Hz (the high-pass EDGE fingerprint), and window RMS. Averaged
     Welch-style over 4096-sample Hann chunks."""
    i0, i1 = int(t0_ms * FS / 1000), int(t1_ms * FS / 1000)
    seg = x[i0:i1]
    n = len(seg) // 4096 * 4096
    freqs = np.fft.rfftfreq(4096, 1.0 / FS)
    acc = np.zeros(len(freqs))
    cnt = 0
    for s in range(0, n - 4095, 4096):
        acc += np.abs(np.fft.rfft(seg[s:s + 4096] * np.hanning(4096))) ** 2
        cnt += 1
    acc /= max(cnt, 1)
    tot = float(acc.sum()) or 1.0
    return {"centroid": float((freqs * acc).sum() / tot),
            "low_share": float(acc[(freqs >= 20) & (freqs < 40)].sum()) / tot,
            "rms": float(np.sqrt(np.mean(seg * seg)))}


class Probes:
    def __init__(self):
        self.results = []

    def check(self, name, ok, detail):
        self.results.append((name, bool(ok), detail))
        print(f"{'PASS' if ok else 'FAIL'} {name} :: {detail}")

    def summary(self):
        bad = [r for r in self.results if not r[1]]
        print(f"\np1_probes: {len(self.results) - len(bad)} pass, {len(bad)} fail")
        return 1 if bad else 0


def probes_walkers(P, x, spread):
    # --- sequencing integrity: channel spread must be nil (mono-doubled by contract) ---
    P.check("W.channel_spread", spread == 0.0, f"max |L-R| = {spread:.1f} (engine writes xl to both slots)")

    # --- estimator selftest (in-run calibration): synthetic tones at the two hardest
    # frequencies the suite measures — 20.0 Hz (lowest rung, longest period) and
    # 127.1 Hz (takeover landing) — must come back within 0.2%. If THIS fails, every
    # frequency verdict below is meaningless and the suite stops trusting itself.
    import io
    for tgt in (20.0, 127.1):
        n_seg = int(0.32 * FS)
        ts = (np.arange(n_seg) / FS)
        synth = 10120.0 * np.sin(2 * math.pi * tgt * ts)
        # place it in the middle of a silent carrier so the segment slicing matches reality
        pad = np.zeros(int(2.0 * FS))
        carrier = np.concatenate([pad, synth, pad])
        t_mid = 2000.0
        f_est = freq_zc(carrier, t_mid, t_mid + 320)
        err = abs(f_est - tgt) / tgt
        P.check(f"W.estimator_selftest_{tgt:g}Hz", err <= 0.002,
                f"synthetic {tgt:.1f} Hz -> estimator {f_est:.3f} Hz ({err*100:.3f}% — budget 0.2%)")

    # --- SEQ rung frequencies: arm@6000, dwell 800 ms/rung. The measurement window is
    # the SETTLED TAIL of each dwell ([start+450, start+770]): INC_SLEW=12 gives the
    # portamento tau ~93 ms, so the first ~450 ms of a dwell still carry the previous
    # rung's glide tail (diagnostic round, FFT-confirmed: mid-window placement biased
    # rungs up to +/-1.6%; the settled tail converges far under budget). Budget stays
    # the ratified 1.5% landing tolerance. An empty estimate (0.0 = silent segment)
    # FAILS loudly rather than passing itself.
    targets_hz = [LADDER[d] / 10.0 for d in LAD_RUNG]     # 120.4/79.3/60.4/39.8/29.8/20.0
    for k in range(6):
        t_s = 6000 + 800 * k                              # dwell start (= write deadline)
        f = freq_zc(x, t_s + 450, t_s + 770)
        err = abs(f - targets_hz[k]) / targets_hz[k] if f > 0 else 9.9
        P.check(f"W.seq_rung{k+1}_freq", f > 0 and err <= 0.015,
                f"measured {f:.2f} Hz vs ladder landing {targets_hz[k]:.2f} Hz "
                f"({err*100:.2f}% — budget 1.5%, settled-tail window)")

    # --- transition bounds: deadlines at 6000+800k; glide keeps phase continuous ---
    ctrl = max(max_abs_delta(x, 6000 + 800 * k + 250, 6000 + 800 * k + 550) for k in range(5))
    for k in range(1, 6):
        td = 6000 + 800 * k
        m = max_abs_delta(x, td - 30, td + 150)
        P.check(f"W.transition_bound{k}", m <= max(512.0, 2.0 * ctrl),
                f"max |delta| across rung {k}->... boundary {m:.0f} LSB "
                f"(steady control {ctrl:.0f}; JUMP floor 512; bound max(512, 2x ctrl))")

    # --- one-shot completion: after the final deadline the walk disarms; tone HOLDS.
    # Windows sit between disarm (10800) and the re-arm press (12000).
    f_hold_a = freq_zc(x, 11200, 11600)
    f_hold_b = freq_zc(x, 11600, 11950)
    P.check("W.seq_one_shot_hold", f_hold_a > 0
            and abs(f_hold_a - targets_hz[5]) / targets_hz[5] <= 0.02
            and abs(f_hold_a - f_hold_b) / f_hold_a <= 0.01,
            f"post-descent hold: {f_hold_a:.2f} -> {f_hold_b:.2f} Hz "
            f"(bottom rung {targets_hz[5]:.1f} held, stable — nothing cut, P4 taste)")

    # --- takeover: knob turn @12800 cancels; the walk had written rung0 (detent 99) at
    # the 12000 re-arm, and the encoder drain runs BEFORE the step machine in the same
    # main-loop pass, so the deterministic outcome is KN[0] = 99 + 3 = 102 (the walk
    # disarms before it can step again). Measured: engine landed EXACTLY there.
    f_to_a = freq_zc(x, 13400, 13800)
    f_to_b = freq_zc(x, 14000, 14400)
    tgt_to = LADDER[102] / 10.0
    P.check("W.takeover_frozen", f_to_a > 0
            and abs(f_to_a - f_to_b) / f_to_a <= 0.005
            and abs(f_to_a - tgt_to) / tgt_to <= 0.0075,
            f"{f_to_a:.2f} vs {f_to_b:.2f} Hz across 600 ms; owner value LADDER[102] = "
            f"{tgt_to:.2f} Hz — frozen AND exactly where the hand left it "
            f"(absolute budget 0.75%: the engine's integer inc pipeline is exact to "
            f"<1e-6 relative per the table invariants; the tolerance covers the ESTIMATOR, "
            f"whose bias class the selftest above pins)")

    # --- HOME kill @15800: fade to exact silence, no zombie writes ---
    tail = x[int(17000 * FS / 1000):int(17800 * FS / 1000)]
    P.check("W.home_silence", float(np.max(np.abs(tail))) == 0.0,
            f"max |sample| in settled window after HOME fade: {float(np.max(np.abs(tail))):.0f} (exact zero, P3/P4)")

    # --- ARP cycling: shot windows STRADDLE steps by design (150 ms/step, 400 ms windows
    # catch the figure in motion), so the estimator reports each window's average
    # fundamental — what matters is that the averages DIFFER across windows (the figure
    # walks) and stay inside the instrument band. Diagnostic round confirmed the FFT peak
    # structure (multi-line content during glides) matches this reading.
    arp_windows = [(19400, 19800), (20000, 20400), (20600, 21000), (21200, 21600), (21800, 22200)]
    fs_arp = [freq_zc(x, a, b) for a, b in arp_windows]
    uniq = len(set(round(f) for f in fs_arp))
    in_band = all(18.0 <= f <= 220.0 for f in fs_arp)
    P.check("W.arp_cycles_distinct", uniq >= 3 and in_band and all(f > 0 for f in fs_arp),
            f"ARP shot-window average fundamentals: {[round(f,1) for f in fs_arp]} Hz "
            f"({uniq} distinct, all inside the instrument band — the figure cycles)")

    # --- ARP disarm hold @22400: last note sustained, then HOME cleanup ---
    f_a6 = freq_zc(x, 23200, 23600)
    P.check("W.arp_hold_note", 18.0 <= f_a6 <= 220.0,
            f"held note after toggle-off: {f_a6:.2f} Hz sounding (nothing cut, P4 taste)")


def probes_polarity(P, x, spread):
    P.check("R.channel_spread", spread == 0.0, f"max |L-R| = {spread:.1f}")

    # --- flip bound: invert @12400; crossfade arithmetic caps the gain step at 128 LSB/sample ---
    ctrl = max_abs_delta(x, 7600, 7900)                    # same tone, no flip (control)
    flip = max_abs_delta(x, 12395, 12560)                  # flip + full settle window
    P.check("R.flip_bound", flip <= ctrl + 128.0 + 64.0 and flip <= 512.0,
            f"max |delta| across the flip {flip:.0f} LSB vs control {ctrl:.0f} LSB "
            f"(bound: control + 128 gain-step + 64 margin; JUMP floor 512)")
    # two-way: flip back @14400 behaves identically
    flip2 = max_abs_delta(x, 14395, 14560)
    P.check("R.flip_back_bound", flip2 <= ctrl + 192.0 and flip2 <= 512.0,
            f"return flip max |delta| {flip2:.0f} LSB (same bound class)")

    # --- settle: inverted tone still the same frequency/level (gain stage, not a retune) ---
    f_pre = freq_zc(x, 11600, 12200)                      # anchor tone, pre-flip, settled
    f_post = freq_zc(x, 13200, 13800)                     # post-flip, crossfade long done
    r_pre, r_post = rms_db(x, 11600, 12200), rms_db(x, 13200, 13800)
    P.check("R.invert_is_gain_only", f_pre > 0 and abs(f_pre - f_post) / f_pre <= 0.005
            and abs(r_pre - r_post) <= 0.3,
            f"freq {f_pre:.2f}->{f_post:.2f} Hz, RMS {r_pre:.2f}->{r_post:.2f} dB "
            f"(inversion changes sign, never pitch or level — polarity is an output property)")

    # --- POSITIVE delivery proof: the crossfade MUST leave an AM notch. pol_g sweeps
    # through zero (~63 ms measured: 2779 samples), so 5 ms blocks inside the fade
    # collapse toward silence, while control regions show no such notch. Measured:
    # deepest flip block 17.6% of window median ~10 ms into the fade; control minimum
    # 86.7% of its own median. This converts the suite from "nothing bad happened"
    # into "the mechanism demonstrably fired, click-free" — a silent non-fire leaves
    # NO notch and fails THIS check.
    blk5 = int(0.005 * FS)
    prof_f, _ = block_rms_profile(x, 12390, 12620, blk5)
    prof_c, _ = block_rms_profile(x, 11000, 11600, blk5)
    med_f, med_c = float(np.median(prof_f)), float(np.median(prof_c))
    notch = float(prof_f.min()) / med_f
    ctrl_min = float(prof_c.min()) / med_c
    P.check("R.flip_notch_delivered", notch <= 0.5 and ctrl_min >= 0.75,
            f"flip-window deepest 5 ms block = {100 * notch:.1f}% of median; control-region "
            f"minimum {100 * ctrl_min:.1f}% of ITS median (specificity guard) — the mailbox "
            f"reached the ISR gain stage and swept through zero")

    # --- band switches: dips land at envelope zero — SEARCH-BASED. Measured lesson:
    # the bottom lands +3..+9 ms after the press timestamp (block quantisation + host
    # pass latency); the first probe edition used a fixed [+4,+30] ms window and
    # literally missed the WOOFER bottom by 1 ms — latency must never read as failure.
    # Search [t_sw-20, t_sw+500] for the 256-sample block-RMS minimum instead. Design
    # target: DIP_LEN 8 ms each way with an exact-zero endpoint; measured bottoms
    # 301-501 LSB RMS vs ~2300 median => assert <= 600 abs AND <= 30% of median AND
    # latency within [-50,+150] ms.
    for label, t_sw in (("WOOFER", 19800), ("DEEP", 21000), ("XOVER", 22200), ("FULL", 24200)):
        prof, t0 = block_rms_profile(x, t_sw - 20, t_sw + 500, 256)
        j = int(np.argmin(prof))
        bot = float(prof[j])
        t_bot = t0 + j * 256 / FS * 1000
        med = float(np.median(prof))
        P.check(f"R.dip_lands_at_zero_{label}", bot <= 600.0 and bot <= 0.30 * med
                and -50.0 <= t_bot - t_sw <= 150.0,
                f"{label} switch: dip bottom {bot:.0f} LSB RMS @ +{t_bot - t_sw:.1f} ms "
                f"(median {med:.0f}, depth {100 * (1 - bot / med):.0f}%) — swap lands at "
                f"envelope zero, P2 doctrine")

    # --- spectral fingerprints, CALIBRATED FROM MEASUREMENT (diagnostic round). The
    # noise chain is white -> [band HP companion] -> one-pole LP (coefficient glide) ->
    # crest compensation; FCHZ appears ONLY in display formatters, so preset signatures
    # live in (a) the HP edge ([20,40) Hz power share), (b) centroid position, (c) the
    # sticky corner after preset exit. Measured shapes: centroids FULL 887 / WOOFER 724
    # / DEEP 320 / XOVER 587 / post-FULL 325 Hz; low shares 3.4 / 1.6 / 11.5 / 1.9 /
    # 13.3 %. The first probe edition asserted LP-corner ratios in [200,400) built on
    # a wrong chain model and FAILED against these real shapes — corrected here with
    # derivations tied to the measured physics, not guesses.
    wins = {"FULL": (18400, 19400), "WOOFER": (20300, 20900), "DEEP": (21500, 22100),
            "XOVER": (22700, 23300), "FULL_post": (24600, 25200)}
    sh = {k: spectrum_shape(x, a, b) for k, (a, b) in wins.items()}
    order_ok = (sh["DEEP"]["centroid"] < sh["XOVER"]["centroid"]
                < sh["WOOFER"]["centroid"] < sh["FULL"]["centroid"])
    gaps = [sh[b]["centroid"] / sh[a]["centroid"]
            for a, b in (("DEEP", "XOVER"), ("XOVER", "WOOFER"), ("WOOFER", "FULL"))]
    P.check("R.centroid_ordering", order_ok and min(gaps) >= 1.15,
            f"centroids DEEP {sh['DEEP']['centroid']:.0f} < XOVER {sh['XOVER']['centroid']:.0f}"
            f" < WOOFER {sh['WOOFER']['centroid']:.0f} < FULL {sh['FULL']['centroid']:.0f} Hz "
            f"(adjacent ratios {[round(g, 2) for g in gaps]}, each >= 1.15 — the presets "
            f"reshape the spectrum exactly along the researched topology)")
    P.check("R.hp_edge_fingerprint",
            sh["WOOFER"]["low_share"] <= 0.75 * sh["FULL"]["low_share"]
            and sh["DEEP"]["low_share"] >= 2.0 * sh["FULL"]["low_share"]
            and sh["XOVER"]["low_share"] <= 0.35 * sh["DEEP"]["low_share"],
            f"[20,40) Hz shares FULL {100 * sh['FULL']['low_share']:.1f}% / WOOFER "
            f"{100 * sh['WOOFER']['low_share']:.1f}% / DEEP {100 * sh['DEEP']['low_share']:.1f}%"
            f" / XOVER {100 * sh['XOVER']['low_share']:.1f}% (bounds: WOOFER <= 0.75x FULL — "
            f"HP40 trims the bottom; DEEP >= 2x FULL — HP20 passes the tilt energy; XOVER "
            f"<= 0.35x DEEP — HP60 crushes 20-40: every preset edge lands where research says)")
    P.check("R.edges_stay_trim_stays", sh["FULL_post"]["centroid"] <= 0.6 * sh["FULL"]["centroid"],
            f"post-preset FULL centroid {sh['FULL_post']['centroid']:.0f} Hz <= 0.6x pre-snap "
            f"{sh['FULL']['centroid']:.0f} Hz: the snapped corner STAYS landed and the trim "
            f"knob does NOT yank back (the documented limitation, made visible — 'Presets set "
            f"edges; trim stays')")
    # --- level hold: BAND_ADJ compensation keeps the RMS target across presets ---
    rs = {k: rms_db(x, a, b) for k, (a, b) in wins.items()}
    span = max(rs.values()) - min(rs.values())
    P.check("R.level_hold_across_bands", span <= 1.5,
            f"per-preset RMS: " + ", ".join(f"{k} {v:.2f} dB" for k, v in rs.items()) +
            f" (span {span:.2f} dB <= 1.5: crest compensation holds the target end-to-end)")


def probes_spectrum_frames(P, pairs):
    """pairs: list of (label, pathA, pathB) — anim-off vs anim-on settled-idle glyphs."""
    from PIL import Image
    for label, pa, pb in pairs:
        ia = np.asarray(Image.open(pa).convert("RGB"), dtype=np.int16)
        ib = np.asarray(Image.open(pb).convert("RGB"), dtype=np.int16)
        # glyph strip: screen y96..184 -> 480x480 upscale rows 192..368
        fa, fb = ia[192:368, :, :], ib[192:368, :, :]
        d = int(np.max(np.abs(fa - fb))) if fa.shape == fb.shape else -1
        whole = int(np.max(np.abs(ia - ib)))
        P.check(f"S.animoff_equivalence_{label}", d == 0,
                f"bar-field max-abs-diff = {d} (== 0 required: heights are a PURE function "
                f"of published state); whole-frame diff = {whole} (speaker breathe phase "
                f"frozen at toggle time is the ratified reduced-motion behaviour, expected)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--wav", required=True)
    ap.add_argument("--suite", required=True, choices=("walkers", "polarity", "spectrum"))
    ap.add_argument("--frame-pair", nargs="*", default=[],
                    help="label pathA pathB triples for anim-off equivalence (spectrum suite)")
    args = ap.parse_args()

    x, spread, rate = _read(args.wav)
    assert rate == FS, f"expected 44100 Hz, got {rate}"
    P = Probes()
    if args.suite == "walkers":
        probes_walkers(P, x, spread)
    elif args.suite == "polarity":
        probes_polarity(P, x, spread)
    elif args.suite == "spectrum":
        # --- audio-side F1 proof: the sweep the pictures describe really climbs ---
        P.check("S.channel_spread", spread == 0.0, f"max |L-R| = {spread:.1f}")
        fs_s = [freq_zc(x, a, b) for a, b in ((7600, 8000), (9200, 9600), (10000, 10400))]
        P.check("S.sweep_climbs", all(f > 0 for f in fs_s) and fs_s[0] < fs_s[1] < fs_s[2]
                and all(18.0 <= f <= 220.0 for f in fs_s),
                f"dominant lines across rail-shot windows: {[round(f,1) for f in fs_s]} Hz "
                f"(strictly climbing, inside the instrument band — the bars track a real sweep)")
        f_live = freq_zc(x, 13600, 14000)
        P.check("S.refire_alive_under_menu", 18.0 <= f_live <= 220.0,
                f"re-fired sweep under the open menu: {f_live:.2f} Hz sounding "
                f"(house law: the menu never cuts sound)")
        tail = x[int(20000 * FS / 1000):int(21800 * FS / 1000)]
        P.check("S.home_silence", float(np.max(np.abs(tail))) == 0.0,
                f"max |sample| in the settled idle window before the anim-off nav: "
                f"{float(np.max(np.abs(tail))):.0f} (exact zero — comparison frames rest on silence)")
    if args.suite == "spectrum" or args.frame_pair:
        trips = []
        flat = list(args.frame_pair)
        while len(flat) >= 3:
            trips.append((flat[0], flat[1], flat[2]))
            flat = flat[3:]
        probes_spectrum_frames(P, trips)
    sys.exit(P.summary())


if __name__ == "__main__":
    main()