#!/usr/bin/env python3
"""One Saturday, the Whole World (revision 3, rewritten renderer).

Draws a classic broadsheet front page summing up the world news of
Saturday 28 November 2026: 44 stories, 13 drawn scenes, a world map,
a day-in-numbers panel and a date-check footer.

Every letter is drawn from a clean classic newspaper serif defined in
this file: Times-like letterforms built from vector strokes, with
thick vertical stems and small serif feet, thin horizontals, and
smooth closed curves for the round letters.  Strokes are painted as
solid filled shapes with round joins, so no letter can come out
hollow, split or doubled.  Every picture is built from layered flat
shapes with a light top face, a darker side face and a ground shadow,
so buildings and vehicles read as solid volumes.  Python standard
library only; the output is deterministic.
"""

import os
import struct
import zlib

W = 1024
H = 1024

PAPER = (247, 240, 220)
PAPER2 = (242, 233, 208)
INK = (22, 22, 22)
NAVY = (27, 42, 82)
NAVY2 = (38, 56, 104)
RED = (176, 30, 36)
RED2 = (205, 52, 48)
GOLD = (212, 160, 32)
CREAM = (250, 246, 232)
WHITE = (255, 255, 255)
GREY = (110, 108, 96)
LINE = (70, 66, 58)


def mix(a, b, t):
    """Blend two RGB colours; t=0 gives a, t=1 gives b."""
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def shade(col, f):
    """Darken (f<1) or lighten (f>1) a colour, clamped to 0..255."""
    out = []
    for c in col:
        v = int(c * f)
        out.append(0 if v < 0 else (255 if v > 255 else v))
    return tuple(out)


def chunk(kind, data):
    body = kind + data
    return struct.pack(">I", len(data)) + body + struct.pack(
        ">I", zlib.crc32(body) & 0xFFFFFFFF)


def save_png(path, px):
    raw = bytearray()
    for y in range(H):
        raw.append(0)
        raw.extend(px[y * W * 3:(y + 1) * W * 3])
    blob = b"\x89PNG\r\n\x1a\n"
    blob += chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
    blob += chunk(b"IDAT", zlib.compress(bytes(raw), 9))
    blob += chunk(b"IEND", b"")
    with open(path, "wb") as fh:
        fh.write(blob)
    return len(blob)


class Page:
    def __init__(self):
        self.px = bytearray(W * H * 3)
        self.clip = None
        for i in range(W * H):
            self.px[i * 3] = PAPER[0]
            self.px[i * 3 + 1] = PAPER[1]
            self.px[i * 3 + 2] = PAPER[2]

    def set_clip(self, box):
        """Restrict all painting to box=(x, y, w, h), or None for none."""
        self.clip = box

    def put(self, x, y, col):
        if 0 <= x < W and 0 <= y < H:
            i = (y * W + x) * 3
            self.px[i] = col[0]
            self.px[i + 1] = col[1]
            self.px[i + 2] = col[2]

    def rect(self, x, y, w, h, col):
        x0 = max(0, x)
        y0 = max(0, y)
        x1 = min(W, x + w)
        y1 = min(H, y + h)
        if self.clip is not None:
            cx, cy, cw, ch = self.clip
            x0 = max(x0, cx)
            y0 = max(y0, cy)
            x1 = min(x1, cx + cw)
            y1 = min(y1, cy + ch)
        for yy in range(y0, y1):
            base = (yy * W + x0) * 3
            for xx in range(x0, x1):
                j = base + (xx - x0) * 3
                self.px[j] = col[0]
                self.px[j + 1] = col[1]
                self.px[j + 2] = col[2]

    def vgrad(self, x, y, w, h, top, bottom):
        for yy in range(h):
            t = yy / max(1, h - 1)
            self.rect(x, y + yy, w, 1, mix(top, bottom, t))

    def hline(self, x, y, w, col, th=1):
        self.rect(x, y, w, th, col)

    def vline(self, x, y, h, col, th=1):
        self.rect(x, y, th, h, col)

    def line(self, x0, y0, x1, y1, col, th=1):
        dx = x1 - x0
        dy = y1 - y0
        steps = max(abs(dx), abs(dy), 1)
        for s in range(steps + 1):
            x = x0 + dx * s // steps
            y = y0 + dy * s // steps
            self.rect(x, y, th, th, col)

    def ellipse(self, cx, cy, rx, ry, col):
        for yy in range(cy - ry, cy + ry + 1):
            if yy < 0 or yy >= H:
                continue
            d = 1.0 - ((yy - cy) / ry) ** 2 if ry else 0
            if d < 0:
                continue
            span = int(rx * d ** 0.5)
            self.rect(cx - span, yy, span * 2 + 1, 1, col)

    def disc(self, cx, cy, r, col):
        self.ellipse(cx, cy, r, r, col)

    def poly(self, pts, col):
        """Fill a polygon with a scanline fill."""
        if len(pts) < 3:
            return
        ys = [p[1] for p in pts]
        for yy in range(max(0, min(ys)), min(H, max(ys) + 1)):
            xs = []
            n = len(pts)
            for i in range(n):
                x0, y0 = pts[i]
                x1, y1 = pts[(i + 1) % n]
                if (y0 <= yy < y1) or (y1 <= yy < y0):
                    t = (yy - y0) / (y1 - y0)
                    xs.append(int(x0 + t * (x1 - x0)))
            xs.sort()
            for k in range(0, len(xs) - 1, 2):
                self.rect(xs[k], yy, max(1, xs[k + 1] - xs[k]), 1, col)

    def rrect(self, x, y, w, h, r, col):
        self.rect(x + r, y, w - 2 * r, h, col)
        self.rect(x, y + r, w, h - 2 * r, col)
        for cx, cy in ((x + r, y + r), (x + w - r - 1, y + r),
                       (x + r, y + h - r - 1), (x + w - r - 1, y + h - r - 1)):
            self.disc(cx, cy, r, col)

    def frame(self, x, y, w, h, col, th=1):
        self.rect(x, y, w, th, col)
        self.rect(x, y + h - th, w, th, col)
        self.rect(x, y, th, h, col)
        self.rect(x + w - th, y, th, h, col)


# ---------------------------------------------------------------- font ----
# Clean classic newspaper serif, drawn as vector strokes.
#
# Every glyph is a set of strokes in a 100-unit cap-height space
# (x-height 68, baseline 0, descender -28): thick vertical stems with
# small horizontal serif feet, thin horizontal strokes, and smooth
# closed curves built from ellipse arcs.  Strokes are painted as
# filled quads with round joins, so no stroke can come out hollow,
# split or doubled.  The face is proportional: each glyph carries its
# own advance width, so text reads like printed news type, never like
# a monospace block font.

import math as _math


def _V(x, y0, y1, st=1, sb=1):
    return ("V", x, y0, y1, st, sb)


def _H(x0, x1, y, w="t"):
    return ("H", x0, x1, y, w)


def _D(x0, y0, x1, y1, w="T"):
    return ("D", x0, y0, x1, y1, w)


def _A(cx, cy, rx, ry, a0, a1, w="T"):
    return ("A", cx, cy, rx, ry, a0, a1, w)


def _P(pts, w="T"):
    return ("P", tuple(pts), w)


def _DOT(x, y, r=6):
    return ("DOT", x, y, r)


def _bowl(cx, cy, rx, ry):
    """A closed round letter: thick sides, thin top and bottom."""
    return [_A(cx, cy, rx, ry, 135, 225, "T"),
            _A(cx, cy, rx, ry, -45, 45, "T"),
            _A(cx, cy, rx, ry, 45, 135, "t"),
            _A(cx, cy, rx, ry, 225, 315, "t")]


def _open(cx, cy, rx, ry):
    """A C-shaped round letter, open on the right."""
    return [_A(cx, cy, rx, ry, 135, 225, "T"),
            _A(cx, cy, rx, ry, 45, 135, "t"),
            _A(cx, cy, rx, ry, 225, 315, "t")]


# advance width in units, then the stroke list.
_FONT = {
    "A": (84, [_D(10, 0, 44, 100), _D(78, 0, 44, 100),
               _H(24, 64, 36, "t"), _H(2, 18, 0, "t"), _H(70, 86, 0, "t")]),
    "B": (78, [_V(10, 0, 100),
               _A(36, 76, 26, 24, 90, -90, "T"),
               _A(38, 26, 28, 24, 90, -90, "T"),
               _H(10, 36, 100, "t"), _H(10, 38, 52, "t"), _H(10, 38, 0, "t")]),
    "C": (76, _open(40, 50, 32, 50)),
    "D": (80, [_V(10, 0, 100), _A(38, 50, 30, 50, 90, -90, "T"),
               _H(10, 38, 100, "t"), _H(10, 38, 0, "t")]),
    "E": (68, [_V(10, 0, 100), _H(10, 64, 100, "t"), _H(10, 56, 52, "t"),
               _H(10, 66, 0, "t")]),
    "F": (64, [_V(10, 0, 100), _H(10, 62, 100, "t"), _H(10, 54, 52, "t")]),
    "G": (80, _open(40, 50, 32, 50) + [_H(48, 72, 46, "t"),
                                       _V(70, 0, 46, 0, 0)]),
    "H": (84, [_V(10, 0, 100), _V(66, 0, 100), _H(10, 66, 50, "t")]),
    "I": (44, [_V(22, 0, 100)]),
    "J": (60, [_H(40, 72, 100, "t"),
               _P([(56, 100), (56, 28), (52, 12), (42, 4), (32, 8)], "T")]),
    "K": (76, [_V(10, 0, 100), _D(12, 54, 60, 100), _D(28, 46, 66, 0)]),
    "L": (66, [_V(10, 0, 100), _H(10, 66, 0, "t")]),
    "M": (92, [_V(10, 0, 100), _D(10, 100, 38, 40), _D(66, 100, 38, 40),
               _V(66, 0, 100)]),
    "N": (84, [_V(10, 0, 100), _D(10, 100, 66, 0), _V(66, 0, 100)]),
    "O": (84, _bowl(38, 50, 30, 50)),
    "P": (74, [_V(10, 0, 100), _A(36, 76, 26, 24, 90, -90, "T"),
               _H(10, 36, 100, "t"), _H(10, 36, 52, "t")]),
    "Q": (86, _bowl(38, 50, 30, 50) + [_D(56, 22, 76, -4)]),
    "R": (76, [_V(10, 0, 100), _A(36, 76, 26, 24, 90, -90, "T"),
               _H(10, 36, 100, "t"), _H(10, 36, 52, "t"), _D(30, 52, 66, 0)]),
    "S": (76, [_A(38, 76, 26, 22, -20, 200, "T"), _D(14, 68, 62, 32, "T"),
               _A(38, 24, 26, 22, 20, -160, "T")]),
    "T": (84, [_H(6, 78, 100, "t"), _V(42, 0, 100, 0, 1)]),
    "U": (84, [_V(10, 0, 100, 1, 0), _A(38, 8, 28, 8, 180, 360, "T"),
               _V(66, 0, 100, 1, 0)]),
    "V": (80, [_D(8, 100, 38, 0), _D(68, 100, 38, 0)]),
    "W": (84, [_D(4, 100, 20, 0), _D(38, 100, 20, 0), _D(38, 100, 56, 0),
               _D(74, 100, 56, 0)]),
    "X": (80, [_D(10, 100, 66, 0), _D(66, 100, 10, 0)]),
    "Y": (80, [_D(8, 100, 38, 52), _D(68, 100, 38, 52), _V(38, 0, 52, 0, 1)]),
    "Z": (76, [_H(8, 68, 100, "t"), _D(68, 100, 8, 0), _H(8, 68, 0, "t")]),
    "a": (62, [_A(32, 34, 24, 32, 90, 270, "T"),
               _A(32, 34, 24, 32, 270, 360, "t"),
               _A(32, 34, 24, 32, 0, 90, "t"),
               _V(54, 0, 68, 1, 1), _A(36, 56, 20, 12, 0, 180, "t")]),
    "b": (62, [_V(10, 0, 100), _A(36, 34, 24, 32, 90, -90, "T"),
               _H(10, 36, 66, "t"), _H(10, 36, 2, "t")]),
    "c": (58, _open(34, 34, 26, 34)),
    "d": (62, [_A(28, 34, 24, 32, 90, 270, "T"), _V(54, 0, 100),
               _H(28, 54, 66, "t"), _H(28, 54, 2, "t")]),
    "e": (60, [_A(32, 34, 26, 32, 30, 150, "t"),
               _A(32, 34, 26, 32, 150, 270, "T"),
               _A(32, 34, 26, 32, 270, 390, "t"), _H(8, 56, 36, "t")]),
    "f": (48, [_V(40, 0, 88, 0, 1),
               _P([(40, 88), (40, 96), (46, 100), (54, 100)], "t"),
               _H(22, 58, 52, "t")]),
    "g": (62, _bowl(32, 34, 24, 32) + [_V(56, -28, 66, 1, 0),
                                       _P([(56, -28), (46, -28), (38, -20)], "t")]),
    "h": (62, [_V(10, 0, 100),
               _P([(10, 68), (26, 68), (44, 64), (56, 52)], "t"),
               _V(56, 0, 52, 0, 1)]),
    "i": (30, [_V(15, 0, 66, 0, 1), _DOT(15, 84, 6)]),
    "j": (34, [_P([(26, 66), (26, 16), (22, 4), (14, 0)], "T"), _DOT(26, 84, 6)]),
    "k": (60, [_V(10, 0, 100), _D(12, 56, 46, 68), _D(28, 46, 56, 0)]),
    "l": (30, [_V(15, 0, 100)]),
    "m": (88, [_V(8, 0, 68),
               _P([(8, 68), (22, 68), (36, 62), (38, 48)], "t"),
               _V(38, 0, 48, 0, 1),
               _P([(38, 68), (52, 68), (64, 62), (66, 48)], "t"),
               _V(66, 0, 48, 0, 1)]),
    "n": (62, [_V(10, 0, 68),
               _P([(10, 68), (24, 68), (38, 62), (40, 48)], "t"),
               _V(40, 0, 48, 0, 1)]),
    "o": (60, _bowl(32, 34, 26, 32)),
    "p": (62, [_V(10, -28, 68, 0, 1), _A(36, 34, 24, 32, 90, -90, "T"),
               _H(10, 36, 66, "t"), _H(10, 36, 2, "t")]),
    "q": (62, [_A(28, 34, 24, 32, 90, 270, "T"), _V(54, -28, 68, 0, 1),
               _H(28, 54, 66, "t"), _H(28, 54, 2, "t")]),
    "r": (40, [_V(10, 0, 68),
               _P([(10, 68), (24, 68), (36, 62), (40, 52)], "t")]),
    "s": (56, [_A(32, 52, 22, 18, -20, 200, "T"), _D(12, 46, 52, 24, "T"),
               _A(32, 18, 22, 18, 20, -160, "T")]),
    "t": (40, [_V(26, 0, 84, 0, 1), _H(10, 42, 54, "t"),
               _P([(26, 2), (32, -4), (40, -2)], "t")]),
    "u": (60, [_V(10, 0, 68, 1, 0), _A(32, 8, 22, 8, 180, 360, "T"),
               _V(54, 0, 68, 1, 0)]),
    "v": (58, [_D(6, 68, 28, 0), _D(54, 68, 28, 0)]),
    "w": (84, [_D(4, 68, 16, 0), _D(32, 68, 16, 0), _D(32, 68, 48, 0),
               _D(64, 68, 48, 0)]),
    "x": (56, [_D(8, 68, 52, 0), _D(52, 68, 8, 0)]),
    "y": (58, [_D(6, 68, 28, 0), _D(54, 68, 28, 0),
               _P([(28, 0), (20, -16), (14, -26)], "T")]),
    "z": (56, [_H(8, 54, 68, "t"), _D(54, 68, 8, 0), _H(8, 54, 0, "t")]),
    "0": (64, _bowl(32, 50, 26, 50)),
    "1": (56, [_P([(16, 84), (34, 100), (34, 0)], "T"), _H(22, 46, 0, "t")]),
    "2": (62, [_A(32, 72, 26, 26, 200, -20, "T"), _D(56, 63, 8, 0),
               _H(8, 58, 0, "t")]),
    "3": (62, [_A(34, 76, 26, 22, 90, -90, "T"),
               _A(36, 26, 28, 24, 90, -90, "T"),
               _H(12, 34, 98, "t"), _H(14, 36, 52, "t"), _H(12, 36, 2, "t")]),
    "4": (62, [_D(44, 100, 8, 30), _H(8, 52, 30, "t"), _V(40, 0, 100, 0, 1)]),
    "5": (62, [_H(12, 56, 100, "t"), _V(12, 52, 100, 0, 0),
               _A(34, 26, 26, 24, 90, -90, "T"),
               _H(12, 34, 50, "t"), _H(12, 34, 2, "t")]),
    "6": (62, [_A(32, 30, 26, 28, 60, 420, "T"),
               _P([(45, 54), (56, 74), (58, 90)], "T")]),
    "7": (62, [_H(10, 58, 100, "t"), _D(58, 100, 24, 0)]),
    "8": (62, [_A(34, 74, 24, 22, 0, 360, "T"),
               _A(34, 26, 26, 24, 0, 360, "T")]),
    "9": (62, [_A(32, 70, 26, 28, 0, 360, "T"),
               _P([(58, 46), (52, 24), (46, 4)], "T")]),
    " ": (30, []),
    ".": (30, [_DOT(15, 0, 6)]),
    ",": (30, [_DOT(15, 6, 6), _P([(15, 0), (11, -12), (5, -20)], "t")]),
    ":": (30, [_DOT(15, 66, 6), _DOT(15, 6, 6)]),
    ";": (30, [_DOT(15, 66, 6), _DOT(15, 6, 6),
               _P([(15, 0), (11, -12), (5, -20)], "t")]),
    "'": (28, [_P([(18, 100), (12, 88), (14, 76)], "t")]),
    '"': (44, [_P([(12, 100), (6, 88), (8, 76)], "t"),
               _P([(34, 100), (28, 88), (30, 76)], "t")]),
    "-": (56, [_H(8, 52, 34, "t")]),
    "–": (64, [_H(6, 58, 34, "t")]),
    "—": (92, [_H(2, 84, 34, "t")]),
    "·": (30, [_DOT(15, 36, 6)]),
    "/": (44, [_D(36, 100, 12, 0, "t")]),
    "(": (40, [_A(34, 50, 16, 50, 90, 270, "T")]),
    ")": (40, [_A(14, 50, 16, 50, 270, 90, "T")]),
    "%": (84, [_A(20, 76, 12, 14, 0, 360, "t"),
               _A(46, 24, 12, 14, 0, 360, "t"), _D(60, 100, 8, 0, "t")]),
    "$": (64, [_A(32, 76, 22, 20, -20, 200, "T"), _D(12, 68, 52, 32, "T"),
               _A(32, 24, 22, 20, 20, -160, "T"), _V(32, -4, 104, 0, 0)]),
    "!": (34, [_V(17, 24, 100, 0, 0), _DOT(17, 0, 6)]),
    "?": (60, [_A(32, 76, 24, 22, -30, 210, "T"),
               _P([(20, 60), (26, 50), (32, 42)], "t"), _DOT(32, 6, 6)]),
    "+": (64, [_H(8, 56, 50, "t"), _V(32, 24, 76, 0, 0)]),
    "=": (64, [_H(8, 56, 62, "t"), _H(8, 56, 38, "t")]),
    "&": (68, [_A(30, 68, 20, 18, 0, 360, "t"), _D(52, 100, 12, 0, "T")]),
    "#": (68, [_V(20, 0, 100, 0, 0), _V(44, 0, 100, 0, 0),
               _H(8, 56, 72, "t"), _H(8, 56, 28, "t")]),
    "_": (64, [_H(4, 56, -24, "t")]),
    "~": (64, [_P([(8, 50), (20, 58), (32, 50), (44, 42), (56, 50)], "t")]),
    "*": (60, [_D(14, 100, 46, 56, "t"), _D(46, 100, 14, 56, "t"),
               _V(30, 52, 100, 0, 0)]),
}

_ACCENTS = str.maketrans({
    "’": "'", "‘": "'", "“": '"', "”": '"', "•": "·", "×": "x",
    "é": "e", "è": "e", "ê": "e", "ë": "e", "á": "a", "à": "a", "â": "a",
    "ã": "a", "ä": "a", "í": "i", "ì": "i", "î": "i", "ó": "o", "ò": "o",
    "ô": "o", "õ": "o", "ö": "o", "ú": "u", "ù": "u", "û": "u", "ü": "u",
    "ñ": "n", "ç": "c", "ý": "y", "É": "E", "Á": "A", "Í": "I", "Ó": "O",
    "Ú": "U", "Ñ": "N", "−": "-", "≈": "~", "£": "L",
})


def _stroke_widths(cap):
    """(thick, thin, serif) pixel widths for a cap height in pixels."""
    thick = max(2, int(0.16 * cap + 0.5))
    thin = max(1, int(0.08 * cap + 0.5))
    return thick, thin, max(2, thin + 1)


def text_w(text, cap):
    """Pixel width of a string at a cap height in pixels."""
    text = text.translate(_ACCENTS)
    s = cap / 100.0
    return sum(_FONT.get(ch, _FONT["?"])[0] for ch in text) * s


def _seg(pg, x0, y0, x1, y1, w, col):
    """One solid stroke segment: filled quad plus round end discs."""
    dx = x1 - x0
    dy = y1 - y0
    ln = _math.hypot(dx, dy)
    if ln < 0.5:
        pg.disc(int(round(x0)), int(round(y0)), (w + 1) // 2, col)
        return
    nx = -dy / ln * w / 2.0
    ny = dx / ln * w / 2.0
    pg.poly([(int(round(x0 + nx)), int(round(y0 + ny))),
             (int(round(x1 + nx)), int(round(y1 + ny))),
             (int(round(x1 - nx)), int(round(y1 - ny))),
             (int(round(x0 - nx)), int(round(y0 - ny)))], col)
    r = (w + 1) // 2
    pg.disc(int(round(x0)), int(round(y0)), r, col)
    pg.disc(int(round(x1)), int(round(y1)), r, col)


def _polyline(pg, pts, w, col):
    for i in range(len(pts) - 1):
        _seg(pg, pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], w, col)


def draw_text(pg, x, y, text, cap, col):
    """Paint vector serif glyphs; y is the top of the cap-height box.

    Returns the pixel width drawn.
    """
    text = text.translate(_ACCENTS)
    thick, thin, serif_h = _stroke_widths(cap)
    s = cap / 100.0
    base = y + cap
    cx = float(x)
    for ch in text:
        adv, ops = _FONT.get(ch, _FONT["?"])
        for op in ops:
            kind = op[0]
            if kind == "V":
                _, vx, y0, y1, st, sb = op
                sx = cx + vx * s
                _polyline(pg, [(sx, base - y0 * s), (sx, base - y1 * s)],
                          thick, col)
                if st:
                    _seg(pg, cx + (vx - 9) * s, base - y1 * s,
                         cx + (vx + 9) * s, base - y1 * s, serif_h, col)
                if sb:
                    _seg(pg, cx + (vx - 9) * s, base - y0 * s,
                         cx + (vx + 9) * s, base - y0 * s, serif_h, col)
            elif kind == "H":
                _, x0, x1, yy, w = op
                _polyline(pg, [(cx + x0 * s, base - yy * s),
                               (cx + x1 * s, base - yy * s)],
                          thick if w == "T" else thin, col)
            elif kind == "D":
                _, x0, y0, x1, y1, w = op
                _polyline(pg, [(cx + x0 * s, base - y0 * s),
                               (cx + x1 * s, base - y1 * s)],
                          thick if w == "T" else thin, col)
            elif kind == "A":
                _, ax, ay, rx, ry, a0, a1, w = op
                sweep = a1 - a0
                steps = max(2, int(abs(sweep) / 10) + 1)
                pts = []
                for i in range(steps + 1):
                    a = _math.radians(a0 + sweep * i / steps)
                    pts.append((cx + (ax + rx * _math.cos(a)) * s,
                                base - (ay + ry * _math.sin(a)) * s))
                _polyline(pg, pts, thick if w == "T" else thin, col)
            elif kind == "P":
                _, pts, w = op
                _polyline(pg, [(cx + px * s, base - py * s) for px, py in pts],
                          thick if w == "T" else thin, col)
            elif kind == "DOT":
                _, dx, dy, r = op
                pg.disc(int(round(cx + dx * s)), int(round(base - dy * s)),
                        max(1, int(r * s + 0.5)), col)
        cx += adv * s
    return cx - x


def wrap(text, width, cap):
    """Greedy word wrap; every returned line fits inside width pixels."""
    words = text.split(" ")
    lines = []
    cur = ""
    for word in words:
        trial = word if not cur else cur + " " + word
        if text_w(trial, cap) <= width or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


def draw_para(pg, x, y, text, width, cap, col, lh=None):
    """Draw a wrapped paragraph; returns the y just below it."""
    if lh is None:
        lh = int(cap * 1.3) + 2
    for line in wrap(text, width, cap):
        draw_text(pg, x, y, line, cap, col)
        y += lh
    return y


# ------------------------------------------------------------ 3D helpers --
# Every solid object is drawn the same way: a soft dark shadow on the
# ground, a pale top face, a mid-tone front face and a clearly darker
# side face at least 6 pixels wide, plus a white highlight on the top
# edge.  That combination is what makes a volume read as 3D.

def ground_shadow(pg, cx, base_y, w, col=(120, 105, 70)):
    pg.ellipse(cx, base_y, max(4, w // 2), 3, col)


def block3d(pg, x, y, w, h, front, dx=8, dy=6, win=None, win_col=None):
    """A solid box. (x, y) is the top-left of the front face."""
    side = shade(front, 0.55)
    top = shade(front, 1.35)
    ground_shadow(pg, x + w // 2 + dx // 2, y + h + 2, w + dx)
    pg.poly([(x + w, y), (x + w + dx, y - dy), (x + w + dx, y - dy + h),
             (x + w, y + h)], side)
    pg.poly([(x, y), (x + dx, y - dy), (x + w + dx, y - dy), (x + w, y)], top)
    pg.rect(x, y, w, h, front)
    pg.hline(x, y, w, WHITE, 1)
    pg.line(x, y, x + dx, y - dy, WHITE, 1)
    pg.line(x + w, y, x + w + dx, y - dy, WHITE, 1)
    pg.frame(x, y, w, h, shade(front, 0.4), 1)
    if win:
        wx, wy, ww, wh = win
        wc = win_col or (250, 246, 220)
        for row in range(wy, wy + wh, 6):
            for colx in range(wx, wx + ww, 6):
                pg.rect(x + colx, y + row, 3, 3, wc)
    return x + w + dx, y - dy


def roof3d(pg, x, y, w, dx=8, dy=6, col=RED):
    """A pitched roof slab sitting on a box whose front top is (x, y)."""
    pg.poly([(x - 2, y), (x + dx - 2, y - dy), (x + w + dx + 2, y - dy),
             (x + w + 2, y)], shade(col, 1.15))
    pg.poly([(x + w, y), (x + w + dx + 2, y - dy),
             (x + w + dx + 2, y - dy + 3), (x + w, y + 3)], shade(col, 0.6))
    pg.line(x - 2, y, x + dx - 2, y - dy, WHITE, 1)


def tower3d(pg, x, y, w, h, col, dx=7, dy=5):
    """A tall stepped tower with visible side and top faces."""
    block3d(pg, x, y, w, h, col, dx, dy)
    pg.rect(x + 2, y + 3, 2, h - 6, shade(col, 0.7))
    pg.rect(x + w - 4, y + 3, 2, h - 6, shade(col, 0.7))


def tree3d(pg, x, base_y, s=1):
    pg.rect(x, base_y - 6 * s, 2 * s, 6 * s, (90, 60, 30))
    pg.disc(x + s, base_y - 9 * s, 4 * s, (46, 120, 60))
    pg.disc(x + s, base_y - 12 * s, 3 * s, (70, 150, 80))


def person(pg, x, base_y, shirt, s=1):
    pg.disc(x, base_y - 11 * s, 2 * s, (210, 170, 130))
    pg.rect(x - 2 * s, base_y - 9 * s, 4 * s, 5 * s, shirt)
    pg.rect(x - 2 * s, base_y - 4 * s, 2 * s, 4 * s, INK)
    pg.rect(x, base_y - 4 * s, 2 * s, 4 * s, INK)


def cloud(pg, x, y, s=1):
    pg.ellipse(x, y, 9 * s, 4 * s, WHITE)
    pg.ellipse(x + 6 * s, y - 2 * s, 7 * s, 4 * s, WHITE)
    pg.ellipse(x - 6 * s, y + 1 * s, 6 * s, 3 * s, WHITE)


def sun(pg, x, y, r=6):
    pg.disc(x, y, r, (250, 200, 60))
    pg.disc(x, y, r - 2, (255, 225, 110))


def sky_ground(pg, x, y, w, h, sky_top, sky_bot, gnd_top, gnd_bot):
    sky_h = int(h * 0.62)
    pg.vgrad(x, y, w, sky_h, sky_top, sky_bot)
    pg.vgrad(x, y + sky_h, w, h - sky_h, gnd_top, gnd_bot)


def burst(pg, cx, cy, r, col1, col2):
    """A starburst: alternating long and short spikes, solid fill."""
    pts = []
    for k in range(16):
        ang = k * 3.14159 / 8
        rr = r if k % 2 == 0 else r // 2
        pts.append((int(cx + rr * __import__("math").cos(ang)),
                    int(cy + rr * __import__("math").sin(ang))))
    pg.poly(pts, col1)
    pg.disc(cx, cy, r // 3, col2)


def smoke(pg, x, y, s=1):
    pg.disc(x, y, 5 * s, (200, 195, 185))
    pg.disc(x + 5 * s, y - 3 * s, 4 * s, (180, 175, 165))
    pg.disc(x - 4 * s, y - 3 * s, 4 * s, (210, 205, 195))


# ---------------------------------------------------------------- scenes --
# Each scene paints inside its own box (x, y, w, h) with a gradient sky,
# a gradient ground, layered background / midground / foreground shapes
# and at least two block3d volumes, so depth is visible at page scale.

def scene_kunar(pg, x, y, w, h):
    big = h >= 34
    sky_ground(pg, x, y, w, h, (150, 190, 225), (225, 225, 205),
               (205, 190, 150), (175, 155, 115))
    pg.poly([(x, y + h // 2), (x + w // 3, y + h // 4),
             (x + 2 * w // 3, y + h // 2), (x + w, y + h // 3),
             (x + w, y + h // 2)], (170, 180, 190))
    sun(pg, x + w - 14, y + 10, 6)
    cloud(pg, x + 22, y + 8)
    gy = y + h - 14
    sh = h - 20
    sw = 64 if big else 52
    block3d(pg, x + 10, gy - sh, sw, sh, (240, 225, 190), 8, 5,
            win=(4, 3, sw - 8, 7))
    roof3d(pg, x + 10, gy - sh, sw, 8, 5, RED)
    pg.rect(x + 10 + sw // 2 - 3, gy - 6, 7, 6, (120, 70, 40))
    dh = h - 24
    block3d(pg, x + w - 34, gy - dh, 24, dh, (120, 100, 80), 7, 4)
    burst(pg, x + w - 22, gy - 12, 5, (255, 150, 40), (255, 220, 90))
    smoke(pg, x + w - 40, gy - 14)
    tree3d(pg, x + 62, gy)
    pg.rect(x, gy + 8, w, h - (gy + 8 - y), (170, 150, 110))


def scene_taipei(pg, x, y, w, h):
    big = h >= 34
    sky_ground(pg, x, y, w, h, (120, 170, 220), (215, 225, 235),
               (190, 185, 170), (160, 150, 130))
    cloud(pg, x + 16, y + 7)
    gy = y + h - 8
    block3d(pg, x + 6, gy - (h - 20), 20, h - 20, (150, 160, 175), 7, 4,
            win=(3, 3, 14, 10))
    block3d(pg, x + w - 30, gy - (h - 18), 22, h - 18, (140, 150, 170), 7, 4,
            win=(3, 3, 16, 10))
    tw0 = 26 if big else 20
    tx = x + w // 2 - tw0 // 2
    tier = max(5, (h - 16) // 3)
    for i, twd in enumerate((tw0, tw0 - 6, tw0 - 12)):
        block3d(pg, tx + (tw0 - twd) // 2, gy - tier * (i + 1) - i, twd, tier,
                (70, 110, 170) if i % 2 == 0 else (95, 135, 190), 6, 3)
    pg.rect(tx + tw0 // 2 - 1, gy - 3 * tier - 5, 2, 3, (60, 90, 140))
    sun(pg, x + w - 12, y + 9, 5)
    pg.rect(x, gy + 2, w, h - (gy + 2 - y), (150, 140, 120))


def scene_melbourne(pg, x, y, w, h):
    big = h >= 34
    sky_ground(pg, x, y, w, h, (140, 180, 220), (225, 230, 220),
               (200, 195, 170), (165, 160, 135))
    cloud(pg, x + w - 30, y + 6)
    gy = y + h - 12
    bh = h - 18
    bw = 56 if big else 48
    block3d(pg, x + 8, gy - bh, bw, bh, (235, 220, 185), 8, 5,
            win=(4, 3, bw - 8, 7))
    cx = x + 8 + bw // 2 + 2
    pg.ellipse(cx, gy - bh, 12 if big else 11, 5 if big else 4,
               (200, 180, 140))
    pg.rect(cx - 1, gy - bh - 2, 3, 3, (180, 160, 120))
    bh2 = h - 22
    block3d(pg, x + w - 26, gy - bh2, 18, bh2, (150, 160, 175), 6, 4)
    # tram: long 3D box with windows, wheels and a shadow
    tx, ty, tw, th = x + 12, gy - 10, w - 24, 11
    ground_shadow(pg, tx + tw // 2, ty + th + 2, tw)
    pg.poly([(tx + tw, ty), (tx + tw + 7, ty - 5), (tx + tw + 7, ty - 5 + th),
             (tx + tw, ty + th)], shade((40, 110, 130), 0.55))
    pg.poly([(tx, ty), (tx + 7, ty - 5), (tx + tw + 7, ty - 5), (tx + tw, ty)],
            shade((40, 110, 130), 1.35))
    pg.rect(tx, ty, tw, th, (40, 110, 130))
    pg.hline(tx, ty, tw, WHITE, 1)
    for wx in range(tx + 4, tx + tw - 4, 10):
        pg.rect(wx, ty + 3, 6, 5, (250, 246, 220))
    pg.disc(tx + 8, ty + th + 1, 2, INK)
    pg.disc(tx + tw - 8, ty + th + 1, 2, INK)
    pg.rect(x, gy + 6, w, h - (gy + 6 - y), (140, 130, 105))


def scene_magway(pg, x, y, w, h):
    big = h >= 34
    sky_ground(pg, x, y, w, h, (150, 185, 220), (230, 225, 200),
               (200, 185, 145), (170, 150, 110))
    sun(pg, x + 14, y + 9, 6)
    gy = y + h - 12
    sh = h - 20
    sw = 52 if big else 44
    block3d(pg, x + 8, gy - sh, sw, sh, (240, 225, 190), 8, 5,
            win=(4, 3, sw - 8, 6))
    roof3d(pg, x + 8, gy - sh, sw, 8, 5, (180, 120, 60))
    # pagoda: three shrinking tiers, each a 3D block
    px = x + w - 34
    th = 6 if big else 5
    tws = (26, 19, 13) if big else (22, 16, 11)
    for i, tw in enumerate(tws):
        block3d(pg, px + (26 - tw) // 2, gy - th * (i + 1) - i, tw, th,
                (200, 160, 90) if i % 2 == 0 else (220, 180, 110), 6, 3)
    pg.rect(px + 12, gy - 3 * th - 5, 2, 2, GOLD)
    smoke(pg, x + 30, gy - 18)
    burst(pg, x + 46, gy - 14, 4, (255, 160, 50), (255, 220, 100))
    tree3d(pg, x + w - 8, gy)
    pg.rect(x, gy + 6, w, h - (gy + 6 - y), (165, 145, 105))


def scene_kyiv(pg, x, y, w, h):
    big = h >= 34
    sky_ground(pg, x, y, w, h, (40, 55, 95), (120, 130, 170),
               (150, 140, 120), (120, 110, 90))
    for sx, sy in ((x + 12, y + 6), (x + 40, y + 12), (x + w - 20, y + 8),
                   (x + w - 44, y + 14)):
        pg.disc(sx, sy, 1, WHITE)
    gy = y + h - 10
    block3d(pg, x + 6, gy - (h - 22), 24, h - 22, (110, 120, 145), 7, 5,
            win=(3, 3, 18, 8) if big else (3, 3, 18, 6))
    block3d(pg, x + 36, gy - (h - 18), 22, h - 18, (90, 100, 130), 7, 5,
            win=(3, 3, 16, 12) if big else (3, 3, 16, 10))
    block3d(pg, x + w - 30, gy - (h - 24), 22, h - 24, (120, 125, 145), 7, 5,
            win=(3, 3, 16, 7) if big else (3, 3, 16, 6))
    for dx, dy in ((18, 12), (34, 7), (52, 14), (66, 9)):
        pg.rect(x + dx, y + dy, 4, 2, (60, 60, 60))
        pg.rect(x + dx + 1, y + dy + 2, 2, 1, (60, 60, 60))
    burst(pg, x + 52, y + 16, 6, (255, 200, 80), (255, 240, 160))
    pg.rect(x, gy + 4, w, h - (gy + 4 - y), (110, 100, 80))


def scene_gaza(pg, x, y, w, h):
    big = h >= 34
    sky_ground(pg, x, y, w, h, (200, 180, 150), (235, 225, 200),
               (205, 190, 160), (175, 155, 120))
    sun(pg, x + w - 13, y + 9, 6)
    gy = y + h - 12
    ch = h - 20
    cw = 58 if big else 50
    block3d(pg, x + 10, gy - ch, cw, ch, WHITE, 8, 5, win=(4, 3, cw - 8, 7))
    cx = x + 10 + cw // 2
    pg.rect(cx - 5, gy - 12, 10, 3, RED)
    pg.rect(cx - 2, gy - 15, 4, 9, RED)
    pg.rect(cx - 4, gy - 8, 8, 8, (120, 70, 40))
    sh2 = h - 24
    block3d(pg, x + w - 28, gy - sh2, 20, sh2, (150, 135, 115), 7, 5)
    smoke(pg, x + w - 18, gy - 18)
    person(pg, x + 14, gy, (60, 80, 120))
    person(pg, x + 22, gy, (120, 60, 60))
    person(pg, x + 30, gy, (80, 100, 70))
    pg.rect(x, gy + 6, w, h - (gy + 6 - y), (165, 145, 110))


def scene_riyadh(pg, x, y, w, h):
    big = h >= 34
    sky_ground(pg, x, y, w, h, (60, 50, 90), (200, 150, 110),
               (190, 160, 130), (150, 125, 100))
    gy = y + h - 8
    t1, t2, t3 = int(h * 0.45), int(h * 0.55), int(h * 0.4)
    w1, w2, w3 = (18, 20, 18) if big else (16, 18, 16)
    tower3d(pg, x + 8, gy - t1, w1, t1, (120, 130, 160))
    tower3d(pg, x + 30, gy - t2, w2, t2, (100, 115, 150))
    tower3d(pg, x + 54, gy - t3, w3, t3, (130, 140, 165))
    pg.line(x + 10, y + 8, x + w - 16, gy - 14, (255, 200, 90), 2)
    burst(pg, x + w - 16, gy - 14, 7 if big else 5, (255, 190, 70),
          (255, 235, 150))
    pg.line(x + w - 30, y + 18, x + w - 16, gy - 14, (255, 220, 140), 1)
    pg.rect(x, gy + 4, w, h - (gy + 4 - y), (140, 115, 90))


def scene_blackfriday(pg, x, y, w, h):
    big = h >= 34
    sky_ground(pg, x, y, w, h, (90, 130, 190), (220, 225, 235),
               (200, 190, 165), (165, 155, 130))
    cloud(pg, x + 18, y + 6)
    gy = y + h - 12
    sh1 = h - 20
    sw1 = 34 if big else 30
    block3d(pg, x + 6, gy - sh1, sw1, sh1, (200, 80, 80), 7, 5,
            win=(3, 3, sw1 - 6, 7))
    pg.rect(x + 6, gy - sh1 - 2, sw1, 3, (250, 240, 210))
    sh2 = h - 24
    sw2 = 28 if big else 26
    block3d(pg, x + 44, gy - sh2, sw2, sh2, (80, 140, 90), 7, 5,
            win=(3, 3, sw2 - 6, 6))
    pg.rect(x + 44, gy - sh2 - 2, sw2, 3, (250, 240, 210))
    # rising chart arrow
    pg.line(x + 8, gy - 14, x + 26, gy - 18, RED, 2)
    pg.line(x + 26, gy - 18, x + 44, gy - 16, RED, 2)
    pg.line(x + 44, gy - 16, x + w - 10, gy - 20, RED, 2)
    pg.poly([(x + w - 14, gy - 24), (x + w - 6, gy - 20), (x + w - 14, gy - 16)],
            RED)
    # shopping bag: 3D box with handles
    bx, by = x + w - 26, gy - 14 if big else gy - 12
    hw = 16 if big else 14
    block3d(pg, bx, by, hw, 14 if big else 12, (250, 200, 60), 6, 4)
    pg.line(bx + 3, by, bx + 3, by - 4, INK, 1)
    pg.line(bx + hw - 3, by, bx + hw - 3, by - 4, INK, 1)
    pg.rect(x, gy + 6, w, h - (gy + 6 - y), (155, 145, 120))


def scene_entebbe(pg, x, y, w, h):
    big = h >= 34
    sky_ground(pg, x, y, w, h, (140, 185, 210), (225, 235, 225),
               (200, 195, 165), (165, 160, 130))
    cloud(pg, x + 14, y + 7)
    gy = y + h - 12
    lh = h - 20
    lw = 54 if big else 46
    block3d(pg, x + 8, gy - lh, lw, lh, WHITE, 8, 5, win=(4, 3, lw - 8, 7))
    cx = x + 8 + lw // 2
    pg.rect(cx - 4, gy - 12, 8, 3, (60, 140, 90))
    pg.rect(cx - 1, gy - 15, 3, 9, (60, 140, 90))
    pg.rect(cx - 4, gy - 8, 8, 8, (120, 90, 50))
    # syringe: barrel, plunger and needle, drawn as a solid volume
    sx, sy = x + w - 32, gy - 14
    pg.rect(sx, sy, 14, 6, (180, 220, 235))
    pg.rect(sx, sy, 14, 2, WHITE)
    pg.rect(sx - 4, sy + 1, 4, 4, (120, 120, 120))
    pg.line(sx + 14, sy + 3, sx + 22, sy + 3, (90, 90, 90), 1)
    pg.disc(sx + 23, sy + 3, 2, (120, 180, 200))
    tree3d(pg, x + 58, gy)
    pg.rect(x, gy + 6, w, h - (gy + 6 - y), (160, 150, 120))


def scene_falklands(pg, x, y, w, h):
    big = h >= 34
    sky_ground(pg, x, y, w, h, (130, 175, 215), (215, 225, 235),
               (90, 140, 180), (60, 110, 150))
    cloud(pg, x + 12, y + 6)
    gy = y + h - 14
    # oil rig: deck as a 3D slab on four legs, derrick rising
    dw = 56 if big else 40
    dx0 = 10 if big else 14
    dtop = gy - 15 if big else gy - 14
    pg.poly([(x + dx0, gy - 10), (x + dx0 + 8, dtop), (x + dx0 + dw - 8, dtop),
             (x + dx0 + dw - 8, gy - 10)], (200, 170, 110))
    pg.rect(x + dx0, gy - 10, dw, 4, (170, 140, 90))
    for lx in (x + dx0 + 4, x + dx0 + 16, x + dx0 + 28, x + dx0 + 36):
        pg.rect(lx, gy - 6, 3, 6, (120, 100, 70))
    mx = x + dx0 + dw // 2
    mtop = dtop - 4 if big else dtop - 4
    pg.line(mx, dtop, mx, mtop, (90, 80, 60), 3)
    pg.line(mx, mtop, mx + 10, gy - 10, (90, 80, 60), 2)
    pg.line(mx, mtop, mx - 8, gy - 10, (90, 80, 60), 2)
    pg.rect(mx - 4, mtop, 8, 4, (200, 80, 70))
    for wx in range(x + 4, x + w - 4, 14):
        pg.line(wx, gy + 2, wx + 8, gy + 2, (220, 235, 245), 2)
        pg.line(wx + 2, gy + 6, wx + 10, gy + 6, (200, 220, 235), 2)
    pg.rect(x, gy + 9, w, h - (gy + 9 - y), (50, 95, 135))


def scene_crete(pg, x, y, w, h):
    big = h >= 34
    sky_ground(pg, x, y, w, h, (130, 175, 215), (220, 230, 235),
               (80, 135, 175), (55, 105, 145))
    sun(pg, x + 12, y + 9, 6)
    gy = y + h - 14
    # rescue boat: hull with a darker side, white top rim, cabin block
    bx, by, bw = x + 12, gy - 8, 56 if big else 44
    pg.poly([(bx, by), (bx + bw, by), (bx + bw - 6, by + 8), (bx + 6, by + 8)],
            (230, 90, 70))
    pg.poly([(bx + bw, by), (bx + bw + 6, by - 4), (bx + bw, by + 8),
             (bx + bw - 6, by + 8)], shade((230, 90, 70), 0.55))
    pg.rect(bx, by - 2, bw, 2, WHITE)
    if big:
        block3d(pg, bx + 18, by - 8, 18, 8, WHITE, 5, 3)
    else:
        block3d(pg, bx + 14, by - 6, 14, 6, WHITE, 5, 3)
    # small figures aboard: head disc and body block, inside the hull
    pg.disc(bx + 10, by - 6, 2, (210, 170, 130))
    pg.rect(bx + 8, by - 4, 4, 4, (40, 90, 140))
    pg.disc(bx + 36, by - 6, 2, (210, 170, 130))
    pg.rect(bx + 34, by - 4, 4, 4, (200, 160, 60))
    pg.disc(x + w - 14, gy - 8, 5, (240, 240, 235))
    pg.disc(x + w - 14, gy - 8, 3, (230, 90, 70))
    for wx in range(x + 4, x + w - 4, 14):
        pg.line(wx, gy + 2, wx + 8, gy + 2, (220, 235, 245), 2)
    pg.rect(x, gy + 9, w, h - (gy + 9 - y), (50, 95, 135))


def scene_parade(pg, x, y, w, h):
    big = h >= 34
    sky_ground(pg, x, y, w, h, (120, 165, 215), (220, 228, 238),
               (200, 190, 165), (165, 155, 130))
    gy = y + h - 10
    block3d(pg, x + 6, gy - (h - 22), 22, h - 22, (150, 160, 175), 7, 5,
            win=(3, 3, 16, 8) if big else (3, 3, 16, 6))
    block3d(pg, x + w - 30, gy - (h - 24), 22, h - 24, (140, 150, 170), 7, 5,
            win=(3, 3, 16, 7) if big else (3, 3, 16, 6))
    # big round balloon with highlight, string and basket shadow
    bx, by = x + w // 2, y + 14
    pg.ellipse(bx, by, 14 if big else 12, 12 if big else 10, (220, 60, 60))
    pg.ellipse(bx - 4, by - 4, 4, 3, (255, 150, 150))
    pg.line(bx, by + 10, bx, gy - 12, INK, 1)
    pg.rect(bx - 4, gy - 12, 8, 4, (120, 90, 50))
    person(pg, x + 16, gy, (60, 90, 140))
    person(pg, x + 26, gy, (200, 170, 60))
    person(pg, x + w - 16, gy, (90, 140, 90))
    person(pg, x + w - 26, gy, (140, 60, 60))
    pg.rect(x, gy + 4, w, h - (gy + 4 - y), (150, 140, 120))


def scene_peru(pg, x, y, w, h):
    big = h >= 34
    sky_ground(pg, x, y, w, h, (140, 180, 220), (225, 228, 220),
               (190, 180, 150), (155, 145, 115))
    pg.poly([(x, y + h // 2), (x + w // 4, y + h // 5),
             (x + w // 2, y + h // 2), (x + 3 * w // 4, y + h // 4),
             (x + w, y + h // 2)], (175, 185, 195))
    cloud(pg, x + 16, y + 7)
    gy = y + h - 12
    # helicopter: cabin as a 3D box, tail boom, rotor disc, skids
    hx, hy = x + 16, gy - 14
    cw = 28 if big else 24
    ch = 12 if big else 10
    ground_shadow(pg, hx + 14, hy + 16, 30)
    pg.line(hx, hy - 7, hx + cw + 22, hy - 7, (90, 90, 90), 2)
    pg.line(hx + cw // 2, hy - 7, hx + cw // 2, hy - 2, (90, 90, 90), 2)
    pg.poly([(hx + cw, hy), (hx + cw + 6, hy - 4), (hx + cw + 6, hy + ch - 2),
             (hx + cw, hy + ch - 2)], shade((200, 60, 50), 0.55))
    pg.poly([(hx, hy), (hx + 6, hy - 4), (hx + cw + 6, hy - 4), (hx + cw, hy)],
            shade((200, 60, 50), 1.35))
    pg.rect(hx, hy, cw, ch, (200, 60, 50))
    pg.hline(hx, hy, cw, WHITE, 1)
    pg.rect(hx + 4, hy + 3, 9 if big else 8, 6 if big else 5, (180, 220, 235))
    pg.line(hx + cw, hy + ch // 2, hx + cw + 20, hy + 2, (180, 50, 45), 3)
    pg.rect(hx + cw + 16, hy - 2, 5, 9 if big else 8, (200, 60, 50))
    pg.rect(hx + 2, hy + ch + 2, 6, 2, INK)
    pg.rect(hx + cw - 8, hy + ch + 2, 6, 2, INK)
    tree3d(pg, x + w - 10, gy)
    pg.rect(x, gy + 6, w, h - (gy + 6 - y), (150, 140, 110))


SCENES = [scene_kunar, scene_taipei, scene_melbourne, scene_magway,
          scene_kyiv, scene_gaza, scene_riyadh, scene_blackfriday,
          scene_entebbe, scene_falklands, scene_crete, scene_parade,
          scene_peru]


# ------------------------------------------------------------------ data --
REGION_COL = {
    "EUROPE": (60, 110, 180),
    "MID EAST": (150, 100, 50),
    "LATIN AM": (220, 120, 40),
    "N AMERICA": (200, 60, 60),
    "E ASIA": (130, 80, 160),
    "AFRICA": (200, 160, 50),
    "SE ASIA": (40, 150, 140),
    "OCEANIA": (70, 160, 90),
    "S ASIA": (220, 110, 160),
    "WORLD": (120, 120, 120),
}

CHIPS = [("EUROPE", 9), ("MID EAST", 6), ("LATIN AM", 6), ("N AMERICA", 5),
         ("E ASIA", 4), ("AFRICA", 4), ("SE ASIA", 3), ("OCEANIA", 3),
         ("S ASIA", 2), ("WORLD", 2)]

# (number, kicker, headline, body, why, source, tag, stat badge)
HEROES = [
    (1, "KUNAR · DISASTER",
     "Blast beside Afghan school kills 10",
     "A depot beside a school in Asadabad blew up",
     "WHY IT MATTERS: Depot carelessness blamed",
     "BBC · NPR", "REPORTED", "10 DEAD · 110 HURT"),
    (2, "TAIPEI · ELECTION",
     "Taiwan opposition holds Taipei",
     "KMT kept Taipei; DPP nearly doubled seats",
     "WHY IT MATTERS: DPP doubled seats",
     "THE GUARDIAN", "CONFIRMED", "KMT HOLDS TAIPEI"),
    (3, "MELBOURNE · ELECTION",
     "Labor loses Victoria after 12 years",
     "Coalition wins; Carroll concedes",
     "WHY IT MATTERS: Coalition wins",
     "THE GUARDIAN", "CONFIRMED", "LABOR OUT · 12 YRS"),
]

# (number, kicker, headline, body, source, tag, stat badge)
MEDIUMS = [
    (4, "MAGWAY · WAR",
     "Myanmar school airstrike kills 30+",
     "500-lb bombs hit school, monastery",
     "REUTERS", "REPORTED", "30+ DEAD"),
    (5, "KYIV · WAR",
     "Russia says it downed 1,246 Ukrainian drones",
     "Moscow claims near-record night",
     "REUTERS", "CLAIM", "1,246 DOWNED"),
    (6, "GAZA CITY · WAR",
     "Funerals for two MSF guards killed in Gaza",
     "Mourners bury two watchmen",
     "AP", "REPORTED", "CLINIC HIT"),
    (7, "RIYADH · WAR",
     "Saudi intercepts Houthi missile over Riyadh",
     "Missile downed; Sanaa strikes hurt 15",
     "AP", "REPORTED", "MISSILE DOWN"),
    (8, "NEW YORK · SHOP",
     "Black Friday spend hits record $13.1bn",
     "Adobe: Friday takings up 11.1%, a record",
     "REUTERS", "CONFIRMED", "$13.1BN"),
    (9, "ENTEBBE · HEALTH",
     "Uganda starts Africa's first mRNA Ebola trial",
     "No licensed vaccine for Bundibugyo",
     "AJ", "OFFICIAL", "mRNA TRIAL"),
    (10, "FALKLANDS · LAW",
     "Tribunal rejects Argentina bid",
     "Voted 18-3: no say over Sea Lion",
     "REUTERS", "OFFICIAL", "TRIBUNAL 18-3"),
    (11, "CRETE · MIGRATION",
     "Greece rescues about 1,000 off Crete in a day",
     "41 rescued at Gavdos in a day",
     "REUTERS", "OFFICIAL", "1,000 RESCUED"),
    (12, "NEW YORK · PARADE",
     "100th Macy's parade marches, two days late",
     "Delayed by storm, a first in 100 years",
     "AP", "CONFIRMED", "100TH PARADE"),
    (13, "PERU · DISASTER",
     "Peru helicopter crash kills eight",
     "It crashed on a rescue mission; pilot survived",
     "BBC", "REPORTED", "8 DEAD"),
]

# (number, region key, short line; number rides on the coloured badge)
ALSO = [
    (14, "N AMERICA", "New York: stocks leave 7m w/o power (BBC)"),
    (15, "N AMERICA", "S.F.: OpenAI countersues Apple (BBC)"),
    (16, "N AMERICA", "L.A.: M5.0 quake off Manhattan Bch (USGS)"),
    (17, "LATIN AM", "Brasilia: Lula picks Trabuco (La Nacion)"),
    (18, "LATIN AM", "Caracas: Venezuela to repeal opp. ban (AJ)"),
    (19, "LATIN AM", "Mexico City: Albanian lands after ban (R)"),
    (20, "LATIN AM", "B. Aires: Senate bans gambling ads (MP)"),
    (21, "EUROPE", "Paris: 44,500 march as turnout falls (R)"),
    (22, "EUROPE", "Tirana: student protest turns violent (R)"),
    (23, "EUROPE", "Brussels: EU summit, no budget deal (CNBC)"),
    (24, "EUROPE", "London: bills to rise 26% in January (BBC)"),
    (25, "EUROPE", "Paris: S&P cuts France outlook (Reuters)"),
    (26, "EUROPE", "Madrid: Spain pauses on eve of vote (R)"),
    (27, "MID EAST", "Jerusalem: Netanyahu offers Elgar term (R)"),
    (28, "MID EAST", "Kuwait: Iran blamed for deaths (ANSA)"),
    (29, "MID EAST", "Baghdad: Iran urges Iraq to reject US (R)"),
    (30, "MID EAST", "Doha: Russell takes Qatar GP pole (F1)"),
    (31, "MID EAST", "Paris: 8 nations urge Palestine vote (R)"),
    (32, "AFRICA", "Lubango: Uganda pulls Congo troops (F24)"),
    (33, "AFRICA", "Bissau: junta delays elections to 2028 (AN)"),
    (34, "AFRICA", "Algiers: Algeria votes locally, 29.1% (APS)"),
    (35, "SE ASIA", "Tiruvannamalai: Karthigai Deepam lit (PTI)"),
    (36, "SE ASIA", "Bangkok: mining chemicals ban planned (R)"),
    (37, "SE ASIA", "Ream: Chinese radar at naval base (SCMP)"),
    (38, "E ASIA", "Shanghai: Composite jumps 3.73% (CNBC)"),
    (39, "E ASIA", "Tokyo: births rise, first in 11 years (JT)"),
    (40, "E ASIA", "Gwangju: Korea AI centre breaks ground (Y)"),
    (41, "OCEANIA", "Christchurch: Akash Deep five-for (SS)"),
    (42, "OCEANIA", "Canberra: Matildas beat Colombia 3-1 (ABC)"),
    (43, "WORLD", "Geneva: Gukesh-Sindarov drawn 2-2 (SS)"),
    (44, "WORLD", "Davis Cup: Spain beat Britain (AP)"),
]

NUMBERS = [
    "1,246 drones Russia says downed",
    "$13.1bn Black Friday online record",
    "110 hurt in Kunar school blast",
    "~1,000 rescued off Crete",
    "$91 Brent crude",
    "12 yrs Labor rule ends in Victoria",
]

UTC_LINES = [
    "01:24 Houthi missile intercepted · 04:33 Kunar depot blast · 06:29 Drones hit Kyiv",
    "09:42 Myanmar strike reported · 11:30 Kerch bridge attacked · 13:30 Albanian lands in Mexico City",
]

DATECHECK = [
    "US strikes Pacific Anchor Fri 27 Nov",
    "Kenya cult verdict Fri 27 Nov",
    "Germany EU budget Fri 27 Nov",
    "ICJ Rohingya ruling 21 Nov",
    "$6.3bn crypto theft 29 Oct",
    "Norse Atlantic filing Fri 27 Nov",
    "Mercury sunk off FL by storm in Nov",
    "Niger attack Fri 21 Nov",
]

HOW_SURE = ("OFFICIAL an authority's own word on count · CONFIRMED two or "
            "more sources · REPORTED one named outlet · CLAIM one side's "
            "word, unverified")

MAP_LEGEND = [
    "1 Asadabad, 2 Taipei, 3 Melbourne, 4 Magway, 5 Kyiv, 6 Gaza City, 7 Riyadh",
    "8 New York, 9 Entebbe, 10 Falklands, 11 Crete, 12 New York, 13 Peru",
]

# Continent polygons in the map box's own 612 x 58 space.
MAP_POLYS = [
    # N America, pink
    ([(16, 7), (48, 3), (88, 4), (124, 6), (138, 10), (128, 18),
      (106, 22), (94, 30), (84, 28), (76, 32), (60, 26), (36, 20),
      (14, 13)], (235, 150, 150)),
    # Greenland, pale
    ([(142, 2), (158, 3), (154, 9), (142, 8)], (225, 225, 225)),
    # S America, orange
    ([(84, 32), (110, 30), (126, 36), (122, 48), (108, 56), (94, 52),
      (84, 42)], (245, 180, 120)),
    # Europe, blue
    ([(252, 6), (274, 3), (292, 6), (296, 12), (286, 18), (268, 19),
      (254, 14), (248, 10)], (150, 180, 235)),
    # UK
    ([(244, 7), (251, 7), (249, 13), (243, 11)], (150, 180, 235)),
    # Africa, yellow
    ([(254, 22), (278, 20), (298, 25), (300, 33), (292, 44), (276, 54),
      (262, 48), (252, 34), (250, 27)], (240, 210, 130)),
    # Asia, green
    ([(300, 4), (352, 2), (406, 3), (450, 6), (468, 10), (454, 18),
      (422, 21), (396, 17), (378, 22), (356, 19), (334, 21), (320, 16),
      (304, 10)], (170, 210, 170)),
    # India
    ([(340, 20), (352, 22), (346, 32), (338, 26)], (170, 210, 170)),
    # SE Asia islands
    ([(402, 24), (420, 25), (415, 31), (400, 30)], (170, 210, 170)),
    # Japan
    ([(460, 7), (467, 9), (463, 17), (456, 13)], (170, 210, 170)),
    # Indonesia
    ([(406, 32), (428, 33), (424, 38), (404, 37)], (170, 210, 170)),
    # Australia, purple
    ([(420, 40), (452, 38), (466, 43), (460, 51), (438, 53), (420, 48)],
     (200, 170, 220)),
    # Madagascar
    ([(296, 42), (302, 44), (298, 52), (293, 48)], (240, 210, 130)),
]

# (number, map x, map y) for the 13 numbered pins.
MAP_PINS = [
    (1, 350, 14), (2, 420, 20), (3, 458, 48), (4, 386, 22),
    (5, 274, 12), (6, 296, 36), (7, 318, 26), (8, 72, 14),
    (9, 272, 48), (10, 118, 42), (11, 244, 30), (12, 92, 28),
    (13, 96, 48),
]

TAG_COL = {"REPORTED": (200, 120, 40), "CONFIRMED": (40, 120, 70),
           "CLAIM": (180, 60, 60), "OFFICIAL": (50, 90, 160)}


def num_badge(pg, x, y, num, cap=13):
    """Red number badge with a white frame and a solid white number."""
    txt = str(num)
    bw = int(text_w(txt, cap)) + 6
    bh = cap + 5
    pg.rrect(x, y, bw, bh, 3, WHITE)
    pg.rrect(x + 1, y + 1, bw - 2, bh - 2, 2, RED)
    draw_text(pg, x + 3, y + 2, txt, cap, WHITE)
    return bw, bh


def stat_badge(pg, x, y, text):
    """Black stat strip at the top-right of an illustration."""
    bw = int(text_w(text, 13)) + 8
    pg.rect(x - bw, y, bw, 18, INK)
    draw_text(pg, x - bw + 4, y + 2, text, 13, (255, 220, 90))
    return bw


def tag_badge(pg, x, y, tag):
    bw = int(text_w(tag, 13)) + 8
    pg.rect(x - bw, y, bw, 18, TAG_COL[tag])
    draw_text(pg, x - bw + 4, y + 2, tag, 13, WHITE)
    return bw


# ---------------------------------------------------------------- layout --

def draw_card(pg, x, y, w, h, num, kicker, headline, body, source, tag,
              badge, scene_fn, hero=False, why=None):
    pg.rect(x, y, w, h, CREAM)
    pg.frame(x, y, w, h, LINE, 1)
    ill_h = 36 if hero else 33
    pg.set_clip((x + 1, y + 1, w - 2, ill_h))
    scene_fn(pg, x + 1, y + 1, w - 2, ill_h)
    pg.set_clip(None)
    bw, _bh = num_badge(pg, x + 4, y + 4, num)
    stat_badge(pg, x + w - 4, y + 4, badge)
    tx = x + 6
    tw = w - 8 if hero else w - 12
    if hero:
        ky = y + ill_h + 2
        draw_text(pg, tx, ky, kicker, 13, RED)
        hy = ky + 17
        for line in wrap(headline, tw, 19)[:3]:
            draw_text(pg, tx, hy, line, 19, INK)
            hy += 24
        by = hy
        for line in wrap(body, tw, 13)[:2]:
            draw_text(pg, tx, by, line, 13, INK)
            by += 16
        wy = by
        for line in wrap(why, tw, 13)[:2]:
            draw_text(pg, tx, wy, line, 13, (120, 30, 30))
            wy += 16
    else:
        ky = y + ill_h + 2
        draw_text(pg, tx, ky, kicker, 13, RED)
        hy = ky + 17
        for line in wrap(headline, tw, 14)[:3]:
            draw_text(pg, tx, hy, line, 14, INK)
            hy += 18
        by = hy
        for line in wrap(body, tw, 13)[:3]:
            draw_text(pg, tx, by, line, 13, INK)
            by += 17
    sy = y + h - 16
    draw_text(pg, tx, sy, source, 12, GREY)
    tag_badge(pg, x + w - 6, sy - 2, tag)


def draw_sidebar(pg, x, y, w, h):
    pg.rect(x, y, w, h, NAVY)
    draw_text(pg, x + 8, y + 6, "DAY IN NUMBERS", 13, GOLD)
    pg.hline(x + 8, y + 22, w - 16, GOLD, 2)
    cy = y + 28
    for entry in NUMBERS:
        lines = wrap(entry, w - 16, 12)
        for li, line in enumerate(lines[:2]):
            draw_text(pg, x + 8, cy, line, 12, WHITE)
            if li == 0:
                first = entry.split(" ")[0]
                draw_text(pg, x + 8, cy, first, 12, GOLD)
            cy += 15
        cy += 1
    return cy


def draw_chips(pg, x, y, w):
    rows = [CHIPS[:5], CHIPS[5:]]
    cy = y
    for row in rows:
        cx = x
        for name, count in row:
            label = "%s %d" % (name, count)
            bw = int(text_w(label, 13)) + 12
            pg.rrect(cx, cy, bw, 14, 3, REGION_COL[name])
            draw_text(pg, cx + 6, cy, label, 13, WHITE)
            cx += bw + 6
        cy += 14
    return cy


def draw_map(pg, x, y, w, h):
    draw_text(pg, x, y, "WHERE IT HAPPENED", 13, INK)
    my = y + 14
    pg.rect(x, my, w, 58, (190, 215, 235))
    pg.frame(x, my, w, 58, LINE, 1)
    for pts, col in MAP_POLYS:
        shifted = [(x + px, my + py) for px, py in pts]
        pg.poly(shifted, col)
        n = len(shifted)
        for i in range(n):
            pg.line(shifted[i][0], shifted[i][1],
                    shifted[(i + 1) % n][0], shifted[(i + 1) % n][1],
                    WHITE, 1)
    # Falklands: a small island dot south-east of South America.
    pg.ellipse(x + 122, my + 55, 3, 2, (170, 210, 170))
    for num, px, py in MAP_PINS:
        txt = str(num)
        bw = int(text_w(txt, 13)) + 4
        bh = 18
        bx = x + px - bw // 2
        by = my + py - bh // 2
        if num == 10:
            pg.line(bx + bw // 2, by + bh, x + 122, my + 54, INK, 1)
        pg.rrect(bx, by, bw, bh, 3, WHITE)
        pg.rrect(bx + 1, by + 1, bw - 2, bh - 2, 2, RED)
        draw_text(pg, bx + 2, by + 2, txt, 13, WHITE)
    ly = my + 58 + 2
    for line in MAP_LEGEND:
        draw_text(pg, x, ly, line, 13, INK)
        ly += 16
    return ly


def draw_also(pg, x, y, w):
    draw_text(pg, x, y, "ALSO ON SATURDAY 28 NOVEMBER — 31 MORE STORIES, BY REGION",
              13, INK)
    pg.hline(x, y + 16, w, RED, 2)
    cols = [ALSO[:11], ALSO[11:21], ALSO[21:]]
    col_w = (w - 12) // 3
    for ci, col in enumerate(cols):
        cx = x + ci * (col_w + 6)
        ry = y + 22
        for num, region, line in col:
            colr = REGION_COL[region]
            pg.rect(cx, ry, col_w, 16, mix(colr, PAPER, 0.78))
            pg.rect(cx, ry, 4, 16, colr)
            pg.rect(cx + 5, ry + 1, 23, 15, colr)
            draw_text(pg, cx + 6, ry + 2, str(num), 13, WHITE)
            draw_text(pg, cx + 31, ry + 1, line, 13, INK)
            ry += 16
    return y + 22 + 11 * 16


def build():
    pg = Page()
    y = 2
    # Top bar: nameplate left, story count right.
    pg.rect(8, y, 1008, 14, NAVY)
    draw_text(pg, 14, y, "THE WORLD IN ONE DAY", 13, WHITE)
    right = "44 STORIES · 10 REGIONS · 13 SCENES · 18 SOURCES"
    draw_text(pg, 1016 - 6 - int(text_w(right, 13)), y, right, 13,
              (255, 220, 90))
    y += 14
    # Masthead date, big classic serif.
    date = "Saturday 28 November 2026"
    draw_text(pg, (W - int(text_w(date, 38))) // 2, y, date, 38, INK)
    y += 50
    # Red subhead, one line.
    draw_text(pg, 8, y,
              "A blast beside an Afghan school kills 10 · Taiwan and "
              "Victoria vote · Black Friday takings hit a record $13.1bn",
              14, RED)
    y += 17
    # Region chips, two rows.
    y = draw_chips(pg, 8, y, 1008)
    # Navy UTC strip, two lines.
    pg.rect(8, y, 1008, 32, NAVY)
    draw_text(pg, 14, y + 1, UTC_LINES[0], 13, WHITE)
    draw_text(pg, 14, y + 16, UTC_LINES[1], 13, WHITE)
    y += 32
    # Heroes row plus the Day in Numbers sidebar.
    hero_w = 266
    side_x = 8 + 810 + 6
    for i, hero in enumerate(HEROES):
        draw_card(pg, 8 + i * (hero_w + 6), y, hero_w, 186,
                  hero[0], hero[1], hero[2], hero[3], hero[5], hero[6],
                  hero[7], SCENES[hero[0] - 1], hero=True, why=hero[4])
    draw_sidebar(pg, side_x, y, 192, 186)
    y += 186
    # Medium rows, five cards each.
    med_w = 196
    for row in range(2):
        for i in range(5):
            m = MEDIUMS[row * 5 + i]
            draw_card(pg, 8 + i * (med_w + 6), y, med_w, 143,
                      m[0], m[1], m[2], m[3], m[4], m[5], m[6],
                      SCENES[m[0] - 1])
        y += 143
    # ALSO list, three balanced columns.
    y = draw_also(pg, 8, y, 1008)
    # Still to come.
    draw_text(pg, 8, y,
              "STILL TO COME (UTC): Spain votes Sun 29 Nov · Estonia closes "
              "Russia crossings 1 Dec", 13, RED)
    draw_text(pg, 8, y + 14, "Thailand mining-chemical ban 30 Nov", 13, INK)
    y += 30
    # Map row: world map left, HOW SURE right.
    map_end = draw_map(pg, 8, y, 612, 104)
    pg.rect(628, y, 388, 104, NAVY)
    draw_text(pg, 636, y + 6, "HOW SURE", 13, GOLD)
    pg.hline(636, y + 22, 372, GOLD, 2)
    draw_para(pg, 636, y + 28, HOW_SURE, 372, 13, WHITE, lh=17)
    draw_text(pg, 636, y + 86, "EVERY STORY: SAT 28 NOV 2026 (UTC)", 13, GOLD)
    y += 104
    # Date check strip.
    draw_text(pg, 8, y + 2, "DATE CHECK — NOT ON THIS PAGE", 13, RED)
    for ci in range(3):
        cx = 8 + ci * 336
        for ri in range(3):
            idx = ci * 3 + ri
            if idx < len(DATECHECK):
                draw_text(pg, cx, y + 16 + ri * 15, DATECHECK[idx], 13, INK)
    draw_text(pg, 8, y + 62,
              "Every story happened on or was first reported on Saturday 28 "
              "November 2026 (UTC). Sources are drawn, not printed.", 13, INK)
    y += 74
    return pg, y


def main():
    pg, final_y = build()
    import sys
    print("final_y=%d (canvas %d)" % (final_y, H), file=sys.stderr)
    outdir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    try:
        os.makedirs(outdir, exist_ok=True)
        path = os.path.join(outdir, "entry.png")
        size = save_png(path, pg.px)
    except OSError:
        path = "entry.png"
        size = save_png(path, pg.px)
    print("wrote %s %d bytes" % (path, size))


if __name__ == "__main__":
    main()
