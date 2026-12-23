#!/usr/bin/env python3
"""SUBTEST engine-math unit tests (additive; masterplan V-ladder support for T3/T4).

Pure-python mirrors of the engine's integer contracts, driven from the SAME
generated tables the firmware embeds (scripts/gen_tables.py = single source of
truth). These tests exist because the first host-render/detector cycle caught
three real engine bugs that table-level invariants alone could not see:
  1. uint16_t emission of the signed sine table (mod-2^16 wrap -> unipolar render),
  2. slew glides stalling when |error| < 2^shift (fixed by the slstep +/-1 floor),
  3. knob smoothing undershoot landing one detent low (documented defaults never played).
Each regression class gets a mirror test here. Run:
  python3 -m unittest discover -s apps/subtest/tests -v
Stdlib only (math/unittest/subprocess); numpy NOT required.
"""
import math
import subprocess
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
APP = HERE.parent
sys.path.insert(0, str(APP / "scripts"))
import gen_tables as gt  # noqa: E402

FS = 44100


class TableIntegrity(unittest.TestCase):
    def test_embedded_tables_match_generator(self):
        """Drift guard: the block embedded in src/app.c must equal a fresh regeneration."""
        r = subprocess.run([sys.executable, str(APP / "scripts" / "gen_tables.py"), "--check"],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_sine_table_is_signed_and_symmetric(self):
        t = gt.build()
        sin = t["SIN"]
        self.assertTrue(all(-32768 <= v <= 32767 for v in sin),
                        "SIN must fit int16_t — a uint emission wraps negatives mod 2^16")
        n = len(sin)
        for k in range(n):
            self.assertLessEqual(abs(sin[k] + sin[(n - k) % n]), 1,
                                 "antisymmetry broken at %d" % k)
        self.assertEqual(sin[n // 4], 32767)
        self.assertEqual(sin[n // 2], 0)


class FrequencyPipeline(unittest.TestCase):
    def setUp(self):
        t = gt.build()
        self.t = t
        sc = t["SCALARS"]
        self.LADDER = t["LADDER"]
        self.INC_Q7 = sc["inc_x10_q7"]
        self.FX_LO, self.FX_HI = sc["fx_lo"], sc["fx_hi"]

    def inc_of(self, fx10):
        return (fx10 * self.INC_Q7) >> 7

    def hz(self, inc):
        return inc * FS / 2.0 ** 32

    def test_band_endpoints_map_to_20_and_200_hz(self):
        for fx, want in ((self.FX_LO, 20.0), (self.FX_HI, 200.0)):
            got = self.hz(self.inc_of(fx))
            self.assertLess(abs(got - want) / want, 0.002,
                            "endpoint %d x10Hz renders %.3f Hz" % (fx, got))

    def test_display_inverse_roundtrip_within_one_quantum(self):
        """The screen shows inc back as 0.1-Hz digits; roundtrip error must stay <= 1 quantum."""
        disp_inv = round(10.0 * FS * 2.0 ** 28 / 2.0 ** 32)
        for fx in self.LADDER:
            inc = self.inc_of(fx)
            back = (inc * disp_inv + (1 << 27)) >> 28
            self.assertLessEqual(abs(back - fx), 1,
                                 "ladder %d x10Hz roundtrips to %d" % (fx, back))

    def test_ladder_monotone_in_band(self):
        lad = self.LADDER
        self.assertTrue(all(lad[i] < lad[i + 1] for i in range(len(lad) - 1)))
        self.assertEqual((lad[0], lad[-1]), (gt.FMIN_X10, gt.FMAX_X10))


class SweepBresenham(unittest.TestCase):
    """Mirror of the engine's exact-counter decade traversal (integer-only, no runtime exp)."""

    @staticmethod
    def nsamples(d127):
        return (d127 * FS + 63) // 127

    @staticmethod
    def d127(k4):
        return 2422 - 18 * k4          # duration curve: 2422..136 ms-range units

    def run_traj(self, den_list):
        """den_list: per-sample denominators (constant per segment); returns positions.
        Mirrors the engine's bounded catch-up loop (proven <= 2 subtractions/sample)."""
        pos, err, out = 0, 0, []
        for den in den_list:
            err += 65536
            iters = 0
            while err >= den:
                err -= den
                iters += 1
                if pos < 65536:
                    pos += 1
                assert iters <= 2, "catch-up exceeded the proven bound"
            out.append(pos)
        return out

    def test_reaches_endpoint_exactly_at_declared_duration(self):
        """Every detent — including the fast ones where den < 65536 — must land on
        position 65536 at EXACTLY its declared sample count (stretch-bug regression:
        single-subtraction Bresenham ran k4=127 for 65536 samples instead of 47226)."""
        for k4 in (0, 64, 97, 123, 124, 126, 127):
            den = self.nsamples(self.d127(k4))
            pos = 0
            err = 0
            n = 0
            while pos < 65536 and n < den + 64:
                err += 65536
                while err >= den:
                    err -= den
                    pos += 1
                n += 1
            self.assertEqual(pos, 65536, "k4=%d never lands on the endpoint" % k4)
            self.assertEqual(n, den, "k4=%d lands at %d samples, declared %d (stretch?)" % (k4, n, den))

    def test_catch_up_iterations_are_bounded_by_two(self):
        """Prove the ISR-safety claim across the whole den range the table can produce."""
        for k4 in range(128):
            den = self.nsamples(self.d127(k4))
            err = 0
            for _ in range(500):
                err += 65536
                iters = 0
                while err >= den:
                    err -= den
                    iters += 1
                self.assertLessEqual(iters, 2, "k4=%d den=%d took %d subtractions" % (k4, den, iters))
                self.assertLess(err, den)

    def test_mid_run_den_change_keeps_position_continuous(self):
        """The KNOB4 bend: changing the denominator mid-sweep must not jump position."""
        den_a, den_b = self.nsamples(self.d127(127)), self.nsamples(self.d127(97))
        pos = err = 0
        half = 5000
        for i in range(half):                      # segment A
            err += 65536
            if err >= den_a:
                err -= den_a
                pos += 1
        pos_at_switch = pos
        for i in range(200000):                    # segment B (coarser)
            err += 65536
            if err >= den_b:
                err -= den_b
                pos += 1
            if pos >= 65536:
                break
        self.assertLessEqual(pos, 65536)
        self.assertGreater(pos, pos_at_switch, "trajectory must advance after the bend")

    def test_step_per_sample_never_exceeds_one_rung(self):
        for den in (self.nsamples(self.d127(k)) for k in (0, 64, 127)):
            self.assertLess(65536.0 / den, 2.0,
                            "den=%d would need >1 rung step per sample" % den)


class SlewConvergence(unittest.TestCase):
    """Mirror of slstep(): the minimum-step rule that fixed the stalled-glide bug."""

    @staticmethod
    def slstep(d, sh):
        st = d >> sh
        if st == 0 and d != 0:
            st = 1 if d > 0 else -1
        return st

    def test_converges_monotonically_without_overshoot(self):
        for sh in (4, 6, 9, 12):
            for d0 in (-100000, -5000, -513, -511, -64, -63, -2, -1,
                       1, 2, 63, 64, 511, 513, 5000, 100000):
                x, target, steps = 0, d0, 0
                prev_err = abs(d0)
                while abs(target - x) >= 2 and steps < 10_000_000:
                    x += self.slstep(target - x, sh)
                    err = abs(target - x)
                    self.assertLessEqual(err, prev_err, "non-monotone approach at sh=%d d0=%d" % (sh, d0))
                    prev_err = err
                    steps += 1
                self.assertLess(abs(target - x), 2, "never reached the snap window (sh=%d d0=%d)" % (sh, d0))

    def test_dead_zone_can_no_longer_stall(self):
        """The measured bug: |d|=511 with >>9 gives 0 forever. slstep must move it."""
        self.assertNotEqual(self.slstep(511, 9), 0)
        self.assertNotEqual(self.slstep(-511, 9), 0)
        self.assertEqual(self.slstep(0, 9), 0)


class NoiseModel(unittest.TestCase):
    def test_compensation_targets_the_rms_band_at_every_corner(self):
        """Closed form: sigma_y * compn/16 == NOISE_RMS_Q15 within Q4 rounding (+/-3.5%)."""
        t = gt.build()
        nbw, compn = t["NBW"], t["COMPN"]
        sigma_x = 32768.0 / math.sqrt(3.0)          # uniform [-32768, 32767] drive
        for k, (a, c) in enumerate(zip(nbw, compn)):
            af = a / 32768.0
            sigma_y = sigma_x * math.sqrt(af / (2.0 - af))
            est = sigma_y * c / 16.0
            self.assertLess(abs(est - gt.NOISE_RMS_Q15) / gt.NOISE_RMS_Q15, 0.04,
                            "corner %d: predicted RMS %.0f off target" % (k, est))
            self.assertTrue(1 <= c <= 200, "compn[%d]=%d outside clamp" % (k, c))

    def test_corners_span_the_documented_band(self):
        t = gt.build()
        fchz = t["FCHZ"]
        self.assertEqual(fchz[0], 30)
        self.assertEqual(fchz[-1], 3000)
        self.assertTrue(all(fchz[i] <= fchz[i + 1] for i in range(len(fchz) - 1)))


class ZoneMap(unittest.TestCase):
    def test_five_zones_with_exact_boundaries(self):
        zones = [(k * 5) // 128 for k in range(128)]
        bounds = [k for k in range(1, 128) if zones[k] != zones[k - 1]]
        self.assertEqual(bounds, [26, 52, 77, 103],
                         "zone boundaries moved — hello.txt/spectral windows assume these")
        self.assertEqual(zones[0], 0)
        self.assertEqual(zones[127], 4)


if __name__ == "__main__":
    unittest.main(verbosity=2)
