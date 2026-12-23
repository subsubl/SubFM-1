#!/usr/bin/env python3
"""SUBTEST cabinet-mask pixel audit — the objective reactivity metric (owner review round 3).

WHY: whole-frame channel classification let static chrome (meter, digits, chips) dominate
the signal, so a graded speaker ladder could measure flat while the eye saw the gradient —
and two different states could measure identical under one naming scheme. This tool masks
to the DRIVER WINDOWS ONLY (everything else excluded by construction) and prints the
committed audit table format used in TECHNICAL.md section 15. Stdlib-only PNG reader
(zlib + struct; 8-bit RGB/RGBA non-interlaced — exactly what the host pipeline saves),
so the table is re-measurable anywhere, no environment assumptions.

MASK (device coords, 240x240 panel; multiply by 2 for the 480x480 renders):
    two driver windows, one per cone, centred (cx, cy) = (60, 117) and (180, 117):
        |x - cx| <= 24   and   cy - 24 <= y <= cy + 20
    -> image-coord rectangles: (72,186)-(168,274) and (312,186)-(408,274) inclusive.
    The window EXCLUDES bezel/screws/vent (furniture constant across frames), includes
    surround ring, disc, cap, rim tiers and the halo (r23 < 24); punch rings live OUTSIDE
    the windows BY DESIGN (the glow escaping the cabinet is the point) — the pulse pair is
    therefore audited with whole-strip deltas, not this ladder metric.

CLASSIFIER (per pixel, documented so the numbers are reproducible, not vibes):
    ground   : within tolerance of the strip BG token  -> NOT lit
    panel    : navy cabinet-face family                -> NOT lit
    W white  : min(r,g,b) >= 200                      (white-hot cap core)
    O orange : r >= 150, g <= 120, b <= 120, r-max(g,b) >= 40   (ember/punch family)
    M magenta: r >= 150, b >= 120, g <= 120           (disc fill / halo family)
    P other  : everything else lit                    (dark-cool chroma at rest)
    LIT = W+O+M+P. Exit criterion (TECHNICAL.md 15): monotonic graded growth across the
    ladder rungs with NO adjacent pair differing by less than ~25 %.

USAGE:  python3 pxaudit.py react-1-idle.png react-2-defaults.png ... (any order; the
        printed table follows argument order — pass ladder frames in ladder order for
        the growth column). Renders come from scripts/menu_tour.txt / reactivity.txt via
        the established host pipeline (tests/host.* + tools/build_app.py --host-tests).
"""
import struct
import sys
import zlib

WINDOWS = [(72, 186, 168, 274), (312, 186, 408, 274)]


def read_png(path):
    """Minimal stdlib PNG reader: 8-bit RGB(A), non-interlaced. Returns (w, h, get)."""
    data = open(path, "rb").read()
    assert data[:8] == b"\x89PNG\r\n\x1a\n", "not a PNG: %s" % path
    pos, idat, w = 8, [], None
    while pos < len(data):
        ln, typ = struct.unpack(">I4s", data[pos:pos + 8])
        chunk = data[pos + 8:pos + 8 + ln]
        if typ == b"IHDR":
            w, h, depth, ctype = struct.unpack(">IIBB", chunk[:10])
            assert depth == 8 and ctype in (2, 6), "need 8-bit RGB/RGBA"
            nch = 3 if ctype == 2 else 4
        elif typ == b"IDAT":
            idat.append(chunk)
        elif typ == b"IEND":
            break
        pos += 12 + ln
    raw = zlib.decompress(b"".join(idat))
    stride = w * nch
    out = bytearray(h * stride)
    prev = bytearray(stride)
    p = 0
    for y in range(h):
        f = raw[p]
        p += 1
        line = bytearray(raw[p:p + stride])
        p += stride
        if f == 1:
            for i in range(nch, stride):
                line[i] = (line[i] + line[i - nch]) & 255
        elif f == 2:
            for i in range(stride):
                line[i] = (line[i] + prev[i]) & 255
        elif f == 3:
            for i in range(stride):
                a = line[i - nch] if i >= nch else 0
                line[i] = (line[i] + ((a + prev[i]) >> 1)) & 255
        elif f == 4:
            for i in range(stride):
                a = line[i - nch] if i >= nch else 0
                b = prev[i]
                c = prev[i - nch] if i >= nch else 0
                pa, pb, pc = abs(b - c), abs(a - c), abs(a + b - 2 * c)
                pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                line[i] = (line[i] + pr) & 255
        out[y * stride:(y + 1) * stride] = line
        prev = line

    def get(x, y):
        o = y * stride + x * nch
        return out[o], out[o + 1], out[o + 2]
    return w, h, get


def classify(c):
    r, g, b = c
    if abs(r - 8) <= 10 and abs(g - 8) <= 10 and abs(b - 24) <= 12:
        return None                       # strip ground
    if b > r and b > 35 and r < 45 and g < 40:
        return None                       # cabinet face (panel navy)
    if min(r, g, b) >= 200:
        return "W"
    if r >= 150 and g <= 120 and b <= 120 and r - max(g, b) >= 40:
        return "O"
    if r >= 150 and b >= 120 and g <= 120:
        return "M"
    return "P"


def audit(path):
    w, h, get = read_png(path)
    counts = {"W": 0, "O": 0, "M": 0, "P": 0}
    for (x0, y0, x1, y1) in WINDOWS:
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                k = classify(get(x, y))
                if k:
                    counts[k] += 1
    return sum(counts.values()), counts


def main(argv):
    paths = argv[1:]
    if not paths:
        print(__doc__)
        return 1
    print("%-28s %7s %6s %6s %6s %6s   growth-vs-prev"
          % ("frame", "LIT", "W", "O", "M", "P"))
    prev = None
    for p in paths:
        lit, c = audit(p)
        g = "" if prev is None else "%+.1f%%" % ((lit - prev) * 100.0 / prev)
        name = p.split("/")[-1]
        print("%-28s %7d %6d %6d %6d %6d   %s"
              % (name, lit, c["W"], c["O"], c["M"], c["P"], g))
        prev = lit
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
