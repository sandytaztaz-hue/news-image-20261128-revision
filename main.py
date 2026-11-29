#!/usr/bin/env python3
"""One Saturday, the Whole World.

A program that draws a single 1024x1024 broadsheet image summing up the
world news of Saturday 28 November 2026 and writes it to /output/entry.png.

Standard library only. No network, no clock, no randomness, no system
fonts: every letterform is a vector outline authored here, every picture
is a layered vector scene, and the whole page is rendered with
supersampling and box-downsampled so every edge is smooth. Running the
program twice writes byte-identical output.
"""

import math
import os
import struct
import sys
import zlib

W = 1024
H = 1024
SS = 2  # supersampling factor


# ---------------------------------------------------------------- canvas

def _rgb(hexcol):
    return (int(hexcol[0:2], 16), int(hexcol[2:4], 16), int(hexcol[4:6], 16))


INK = _rgb("1a1a1a")
PAPER = _rgb("f7f1e3")
PAPER2 = _rgb("f2ead6")
NAVY = _rgb("1d2b4a")
NAVY2 = _rgb("16223c")
RED = _rgb("b3271e")
RED2 = _rgb("8f1d16")
WHITE = _rgb("ffffff")
GREY = _rgb("6b6558")
RULE = _rgb("3a352c")


class Canvas:
    def __init__(self, w, h, ss):
        self.w = w
        self.h = h
        self.ss = ss
        self.pw = w * ss
        self.ph = h * ss
        self.buf = bytearray(self.pw * self.ph * 3)

    def _px(self, x, y):
        return (int(y) * self.pw + int(x)) * 3

    def fill(self, color):
        row = bytes(color) * self.pw
        for y in range(self.ph):
            off = y * self.pw * 3
            self.buf[off:off + len(row)] = row

    def rect(self, x, y, w, h, color):
        x0 = max(0, int(math.floor(x * self.ss)))
        y0 = max(0, int(math.floor(y * self.ss)))
        x1 = min(self.pw, int(math.ceil((x + w) * self.ss)))
        y1 = min(self.ph, int(math.ceil((y + h) * self.ss)))
        if x1 <= x0 or y1 <= y0:
            return
        row = bytes(color) * (x1 - x0)
        stride = self.pw * 3
        for yy in range(y0, y1):
            off = yy * stride + x0 * 3
            self.buf[off:off + len(row)] = row

    def vgrad(self, x, y, w, h, top, bot):
        """Vertical gradient rectangle."""
        y0 = max(0, int(math.floor(y * self.ss)))
        y1 = min(self.ph, int(math.ceil((y + h) * self.ss)))
        x0 = max(0, int(math.floor(x * self.ss)))
        x1 = min(self.pw, int(math.ceil((x + w) * self.ss)))
        if x1 <= x0 or y1 <= y0:
            return
        span = max(1, y1 - y0 - 1)
        stride = self.pw * 3
        for yy in range(y0, y1):
            t = (yy - y0) / span
            c = tuple(int(top[i] + (bot[i] - top[i]) * t) for i in range(3))
            row = bytes(c) * (x1 - x0)
            off = yy * stride + x0 * 3
            self.buf[off:off + len(row)] = row

    def hline(self, x, y, w, color, th=1.0):
        self.rect(x, y, w, th, color)

    def vline(self, x, y, h, color, th=1.0):
        self.rect(x, y, th, h, color)

    def circle(self, cx, cy, r, color):
        r *= self.ss
        cx *= self.ss
        cy *= self.ss
        x0 = max(0, int(math.floor(cx - r)))
        x1 = min(self.pw - 1, int(math.ceil(cx + r)))
        y0 = max(0, int(math.floor(cy - r)))
        y1 = min(self.ph - 1, int(math.ceil(cy + r)))
        rr = r * r
        stride = self.pw * 3
        for yy in range(y0, y1 + 1):
            dy = yy + 0.5 - cy
            dx = math.sqrt(max(0.0, rr - dy * dy))
            xa = max(x0, int(math.ceil(cx - dx)))
            xb = min(x1, int(math.floor(cx + dx)))
            if xb < xa:
                continue
            off = yy * stride + xa * 3
            self.buf[off:off + (xb - xa + 1) * 3] = bytes(color) * (xb - xa + 1)

    def ring(self, cx, cy, r, color, th=1.0):
        self.circle(cx, cy, r, color)
        self.circle(cx, cy, max(0.1, r - th), PAPER)

    def poly(self, pts, color):
        """Fill a polygon; pts are (x, y) in final-page coordinates."""
        sp = [(x * self.ss, y * self.ss) for (x, y) in pts]
        if len(sp) < 3:
            return
        ys = [p[1] for p in sp]
        y0 = max(0, int(math.floor(min(ys))))
        y1 = min(self.ph - 1, int(math.ceil(max(ys))))
        stride = self.pw * 3
        n = len(sp)
        for yy in range(y0, y1 + 1):
            yc = yy + 0.5
            xs = []
            for i in range(n):
                x1, y1p = sp[i]
                x2, y2p = sp[(i + 1) % n]
                if (y1p <= yc < y2p) or (y2p <= yc < y1p):
                    t = (yc - y1p) / (y2p - y1p)
                    xs.append(x1 + t * (x2 - x1))
            if len(xs) < 2:
                continue
            xs.sort()
            for k in range(0, len(xs) - 1, 2):
                xa = max(0, int(math.ceil(xs[k])))
                xb = min(self.pw - 1, int(math.floor(xs[k + 1])))
                if xb < xa:
                    continue
                off = yy * stride + xa * 3
                self.buf[off:off + (xb - xa + 1) * 3] = bytes(color) * (xb - xa + 1)

    def thick_line(self, x1, y1, x2, y2, w, color):
        """A stroked segment with round caps."""
        if w <= 0:
            return
        dx = x2 - x1
        dy = y2 - y1
        ln = math.hypot(dx, dy)
        if ln < 0.01:
            self.circle(x1, y1, w / 2.0, color)
            return
        nx = -dy / ln * w / 2.0
        ny = dx / ln * w / 2.0
        self.poly([(x1 + nx, y1 + ny), (x2 + nx, y2 + ny),
                   (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)], color)
        self.circle(x1, y1, w / 2.0, color)
        self.circle(x2, y2, w / 2.0, color)

    def downsample(self):
        """Box-average the supersampled buffer to final size."""
        out = bytearray(W * H * 3)
        pw3 = self.pw * 3
        for y in range(H):
            for x in range(W):
                s0 = s1 = s2 = 0
                for dy in range(SS):
                    base = ((y * SS + dy) * self.pw + x * SS) * 3
                    for dx in range(SS):
                        o = base + dx * 3
                        s0 += self.buf[o]
                        s1 += self.buf[o + 1]
                        s2 += self.buf[o + 2]
                n = SS * SS
                o = (y * W + x) * 3
                out[o] = (s0 + n // 2) // n
                out[o + 1] = (s1 + n // 2) // n
                out[o + 2] = (s2 + n // 2) // n
        return out


def write_png(path, pixels, w, h):
    raw = bytearray()
    stride = w * 3
    for y in range(h):
        raw.append(0)
        raw += pixels[y * stride:(y + 1) * stride]
    comp = zlib.compress(bytes(raw), 6)

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        c += struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        return c

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", ihdr)
    png += chunk(b"IDAT", comp)
    png += chunk(b"IEND", b"")
    with open(path, "wb") as fh:
        fh.write(png)
    return len(png)


# ---------------------------------------------------------------- font
# Letterforms are authored here as strokes on a 60-wide, 72-tall grid:
# cap top y=8, x-height top y=24, baseline y=56, descender y=70.
# A stroke is a polyline with a width class: T thick, t thin, m medium.
# Arcs are written as A(cx, cy, rx, ry, a0, a1, w) with angles in degrees,
# 0 = east, increasing clockwise (y grows downwards), and are expanded
# into polylines. The serif face adds a short foot tick at the top and
# bottom ends of thick vertical stems; the sans face does not.

def _arc_pts(cx, cy, rx, ry, a0, a1):
    steps = max(4, int(abs(a1 - a0) / 9.0) + 1)
    pts = []
    for i in range(steps + 1):
        a = math.radians(a0 + (a1 - a0) * i / steps)
        pts.append((cx + rx * math.cos(a), cy + ry * math.sin(a)))
    return pts


def _expand(elements):
    out = []
    for el in elements:
        if el[0] == "A":
            _, (cx, cy, rx, ry, a0, a1), w = el
            out.append((_arc_pts(cx, cy, rx, ry, a0, a1), w))
        elif el[0] == "L":
            _, pts, w = el
            out.append((pts, w))
        elif el[0] == "D":
            _, (x, y, r), w = el
            out.append(([(x, y)], ("dot", r)))
    return out


def _glyph(adv, elements):
    return (adv, _expand(elements))


# stroke-width classes in grid units, per face
_SERIF_W = {"T": 8.5, "t": 4.5, "m": 7.0}
_SANS_W = {"T": 8.0, "t": 7.5, "m": 8.0}

GLYPHS = {}
_G = GLYPHS

_G["A"] = _glyph(60, [("L", [(8, 56), (30, 8), (52, 56)], "T"),
                      ("L", [(17, 40), (43, 40)], "t")])
_G["B"] = _glyph(58, [("L", [(8, 8), (8, 56)], "T"),
                      ("L", [(8, 8), (30, 8)], "t"),
                      ("A", (30, 20, 22, 12, -90, 90), "m"),
                      ("L", [(8, 32), (30, 32)], "t"),
                      ("A", (30, 44, 24, 12, -90, 90), "m"),
                      ("L", [(8, 56), (30, 56)], "t")])
_G["C"] = _glyph(56, [("A", (30, 32, 24, 24, 50, 310), "T")])
_G["D"] = _glyph(60, [("L", [(8, 8), (8, 56)], "T"),
                      ("L", [(8, 8), (30, 8)], "t"),
                      ("A", (30, 32, 24, 24, -90, 90), "T"),
                      ("L", [(8, 56), (30, 56)], "t")])
_G["E"] = _glyph(54, [("L", [(8, 8), (8, 56)], "T"),
                      ("L", [(8, 8), (48, 8)], "t"),
                      ("L", [(8, 32), (40, 32)], "t"),
                      ("L", [(8, 56), (48, 56)], "t")])
_G["F"] = _glyph(52, [("L", [(8, 8), (8, 56)], "T"),
                      ("L", [(8, 8), (48, 8)], "t"),
                      ("L", [(8, 32), (40, 32)], "t")])
_G["G"] = _glyph(58, [("A", (30, 32, 24, 24, 45, 315), "T"),
                      ("L", [(30, 32), (52, 32)], "t"),
                      ("L", [(52, 32), (52, 48)], "m")])
_G["H"] = _glyph(60, [("L", [(8, 8), (8, 56)], "T"),
                      ("L", [(52, 8), (52, 56)], "T"),
                      ("L", [(8, 32), (52, 32)], "t")])
_G["I"] = _glyph(30, [("L", [(15, 8), (15, 56)], "T"),
                      ("L", [(6, 8), (24, 8)], "t"),
                      ("L", [(6, 56), (24, 56)], "t")])
_G["J"] = _glyph(50, [("L", [(36, 8), (36, 48)], "T"),
                      ("A", (22, 44, 14, 12, 0, 180), "T")])
_G["K"] = _glyph(58, [("L", [(8, 8), (8, 56)], "T"),
                      ("L", [(50, 8), (10, 32)], "T"),
                      ("L", [(16, 26), (50, 56)], "T")])
_G["L"] = _glyph(52, [("L", [(8, 8), (8, 56)], "T"),
                      ("L", [(8, 56), (48, 56)], "t")])
_G["M"] = _glyph(66, [("L", [(6, 8), (6, 56)], "T"),
                      ("L", [(6, 8), (33, 40)], "T"),
                      ("L", [(33, 40), (60, 8)], "T"),
                      ("L", [(60, 8), (60, 56)], "T")])
_G["N"] = _glyph(60, [("L", [(8, 8), (8, 56)], "T"),
                      ("L", [(8, 8), (52, 56)], "T"),
                      ("L", [(52, 8), (52, 56)], "T")])
_G["O"] = _glyph(60, [("A", (30, 32, 24, 24, 0, 360), "T")])
_G["P"] = _glyph(56, [("L", [(8, 8), (8, 56)], "T"),
                      ("L", [(8, 8), (30, 8)], "t"),
                      ("A", (30, 20, 22, 12, -90, 90), "T"),
                      ("L", [(8, 32), (30, 32)], "t")])
_G["Q"] = _glyph(60, [("A", (30, 32, 24, 24, 0, 360), "T"),
                      ("L", [(40, 44), (54, 58)], "T")])
_G["R"] = _glyph(58, [("L", [(8, 8), (8, 56)], "T"),
                      ("L", [(8, 8), (30, 8)], "t"),
                      ("A", (30, 20, 22, 12, -90, 90), "T"),
                      ("L", [(8, 32), (30, 32)], "t"),
                      ("L", [(28, 32), (52, 56)], "T")])
_G["S"] = _glyph(56, [("L", [(44, 10), (30, 8), (16, 14), (12, 22),
                          (18, 30), (34, 34), (46, 40), (48, 48),
                          (40, 54), (26, 56), (14, 52)], "T")])
_G["T"] = _glyph(56, [("L", [(6, 8), (50, 8)], "t"),
                      ("L", [(28, 8), (28, 56)], "T")])
_G["U"] = _glyph(58, [("L", [(8, 8), (8, 44)], "T"),
                      ("A", (30, 44, 22, 12, 0, 180), "T"),
                      ("L", [(52, 8), (52, 44)], "T")])
_G["V"] = _glyph(56, [("L", [(6, 8), (28, 56)], "T"),
                      ("L", [(28, 56), (50, 8)], "T")])
_G["W"] = _glyph(78, [("L", [(4, 8), (14, 56)], "T"),
                      ("L", [(14, 56), (26, 20)], "T"),
                      ("L", [(26, 20), (38, 56)], "T"),
                      ("L", [(38, 56), (52, 20)], "T"),
                      ("L", [(52, 20), (62, 56)], "T"),
                      ("L", [(62, 56), (74, 8)], "T")])
_G["X"] = _glyph(56, [("L", [(8, 8), (52, 56)], "T"),
                      ("L", [(52, 8), (8, 56)], "T")])
_G["Y"] = _glyph(56, [("L", [(6, 8), (28, 34)], "T"),
                      ("L", [(50, 8), (28, 34)], "T"),
                      ("L", [(28, 34), (28, 56)], "T")])
_G["Z"] = _glyph(54, [("L", [(8, 8), (48, 8)], "t"),
                      ("L", [(48, 8), (8, 56)], "T"),
                      ("L", [(8, 56), (48, 56)], "t")])

_G["0"] = _glyph(54, [("A", (27, 32, 20, 24, 0, 360), "T")])
_G["1"] = _glyph(52, [("L", [(34, 12), (34, 56)], "T"),
                      ("L", [(20, 22), (34, 12)], "t"),
                      ("L", [(14, 56), (44, 56)], "t")])
_G["2"] = _glyph(54, [("A", (28, 20, 20, 13, 200, 400), "T"),
                      ("L", [(46, 28), (12, 56)], "T"),
                      ("L", [(12, 56), (46, 56)], "t")])
_G["3"] = _glyph(54, [("L", [(14, 8), (32, 8)], "t"),
                      ("A", (30, 20, 19, 12, 300, 480), "T"),
                      ("A", (30, 44, 21, 12, 300, 480), "T"),
                      ("L", [(14, 56), (34, 56)], "t")])
_G["4"] = _glyph(54, [("L", [(38, 8), (14, 40)], "T"),
                      ("L", [(10, 40), (44, 40)], "t"),
                      ("L", [(38, 8), (38, 56)], "T")])
_G["5"] = _glyph(54, [("L", [(12, 8), (44, 8)], "t"),
                      ("L", [(12, 8), (12, 32)], "T"),
                      ("L", [(12, 32), (30, 32)], "t"),
                      ("A", (30, 44, 20, 12, 270, 450), "T")])
_G["6"] = _glyph(54, [("L", [(42, 12), (26, 34)], "T"),
                      ("A", (28, 42, 18, 14, 0, 360), "T")])
_G["7"] = _glyph(52, [("L", [(10, 8), (48, 8)], "t"),
                      ("L", [(48, 8), (20, 56)], "T")])
_G["8"] = _glyph(54, [("A", (27, 20, 17, 12, 0, 360), "T"),
                      ("A", (27, 44, 20, 12, 0, 360), "T")])
_G["9"] = _glyph(54, [("A", (27, 22, 18, 14, 0, 360), "T"),
                      ("L", [(45, 12), (29, 56)], "T")])

_G["a"] = _glyph(52, [("A", (24, 40, 17, 15, 0, 360), "m"),
                      ("L", [(42, 24), (42, 56)], "T"),
                      ("L", [(24, 24), (42, 24)], "t")])
_G["b"] = _glyph(52, [("L", [(10, 8), (10, 56)], "T"),
                      ("A", (28, 40, 17, 15, 0, 360), "m")])
_G["c"] = _glyph(50, [("A", (28, 40, 18, 16, 55, 305), "m")])
_G["d"] = _glyph(52, [("A", (24, 40, 17, 15, 0, 360), "m"),
                      ("L", [(42, 8), (42, 56)], "T")])
_G["e"] = _glyph(52, [("A", (28, 42, 18, 14, 30, 330), "m"),
                      ("L", [(10, 40), (46, 40)], "t")])
_G["f"] = _glyph(38, [("L", [(28, 56), (28, 16)], "T"),
                      ("A", (28, 16, 10, 8, 180, 360), "m"),
                      ("L", [(14, 32), (40, 32)], "t")])
_G["g"] = _glyph(52, [("A", (26, 40, 17, 15, 0, 360), "m"),
                      ("L", [(44, 24), (44, 56)], "T"),
                      ("A", (30, 56, 14, 12, 0, 180), "m")])
_G["h"] = _glyph(52, [("L", [(10, 8), (10, 56)], "T"),
                      ("A", (28, 40, 18, 16, 180, 360), "m"),
                      ("L", [(46, 40), (46, 56)], "T")])
_G["i"] = _glyph(28, [("L", [(20, 28), (20, 56)], "T"),
                      ("D", (20, 16, 4), "m")])
_G["j"] = _glyph(40, [("L", [(34, 28), (34, 62)], "T"),
                      ("A", (24, 58, 10, 8, 0, 180), "m"),
                      ("D", (34, 16, 4), "m")])
_G["k"] = _glyph(50, [("L", [(10, 8), (10, 56)], "T"),
                      ("L", [(44, 26), (14, 40)], "T"),
                      ("L", [(20, 36), (44, 56)], "T")])
_G["l"] = _glyph(28, [("L", [(20, 8), (20, 56)], "T")])
_G["m"] = _glyph(64, [("L", [(8, 24), (8, 56)], "T"),
                      ("A", (20, 40, 12, 16, 180, 360), "m"),
                      ("L", [(32, 40), (32, 56)], "T"),
                      ("A", (44, 40, 12, 16, 180, 360), "m"),
                      ("L", [(56, 40), (56, 56)], "T")])
_G["n"] = _glyph(52, [("L", [(8, 24), (8, 56)], "T"),
                      ("A", (26, 40, 18, 16, 180, 360), "m"),
                      ("L", [(44, 40), (44, 56)], "T")])
_G["o"] = _glyph(52, [("A", (26, 40, 18, 16, 0, 360), "m")])
_G["p"] = _glyph(52, [("L", [(10, 24), (10, 70)], "T"),
                      ("A", (28, 40, 17, 15, 0, 360), "m")])
_G["q"] = _glyph(52, [("A", (24, 40, 17, 15, 0, 360), "m"),
                      ("L", [(42, 24), (42, 70)], "T")])
_G["r"] = _glyph(40, [("L", [(10, 24), (10, 56)], "T"),
                      ("A", (26, 38, 15, 13, 180, 330), "m"),
                      ("L", [(40, 30), (40, 48)], "m")])
_G["s"] = _glyph(50, [("L", [(40, 26), (28, 24), (16, 30), (14, 38),
                          (20, 44), (32, 46), (42, 50), (40, 54),
                          (30, 56), (18, 54)], "m")])
_G["t"] = _glyph(40, [("L", [(24, 14), (24, 56)], "T"),
                      ("L", [(12, 30), (38, 30)], "t"),
                      ("L", [(24, 56), (34, 56)], "t")])
_G["u"] = _glyph(52, [("L", [(10, 24), (10, 48)], "T"),
                      ("A", (26, 48, 16, 10, 0, 180), "m"),
                      ("L", [(42, 24), (42, 56)], "T")])
_G["v"] = _glyph(50, [("L", [(8, 24), (25, 56)], "T"),
                      ("L", [(25, 56), (42, 24)], "T")])
_G["w"] = _glyph(66, [("L", [(6, 24), (16, 56)], "T"),
                      ("L", [(16, 56), (26, 24)], "T"),
                      ("L", [(26, 24), (36, 56)], "T"),
                      ("L", [(36, 56), (46, 24)], "T"),
                      ("L", [(46, 24), (56, 56)], "T"),
                      ("L", [(56, 56), (62, 24)], "T")])
_G["x"] = _glyph(50, [("L", [(8, 24), (44, 56)], "T"),
                      ("L", [(44, 24), (8, 56)], "T")])
_G["y"] = _glyph(50, [("L", [(8, 24), (24, 52)], "T"),
                      ("L", [(42, 24), (24, 52)], "T"),
                      ("L", [(24, 52), (14, 70)], "T")])
_G["z"] = _glyph(50, [("L", [(10, 24), (44, 24)], "t"),
                      ("L", [(44, 24), (10, 56)], "T"),
                      ("L", [(10, 56), (44, 56)], "t")])

_G[" "] = _glyph(20, [])
_G["."] = _glyph(24, [("D", (20, 52, 4), "m")])
_G[","] = _glyph(24, [("D", (20, 52, 4), "m"),
                      ("L", [(20, 56), (14, 64)], "m")])
_G[":"] = _glyph(24, [("D", (20, 28, 4), "m"), ("D", (20, 50, 4), "m")])
_G[";"] = _glyph(24, [("D", (20, 28, 4), "m"), ("D", (20, 50, 4), "m"),
                      ("L", [(20, 54), (14, 62)], "m")])
_G["'"] = _glyph(22, [("L", [(22, 10), (16, 24)], "m")])
_G["-"] = _glyph(52, [("L", [(8, 38), (44, 38)], "m")])
_G["\u2013"] = _glyph(54, [("L", [(6, 38), (48, 38)], "m")])
_G["\u2014"] = _glyph(60, [("L", [(4, 38), (56, 38)], "m")])
_G["\u00b7"] = _glyph(26, [("D", (13, 38, 4), "m")])
_G["\u2022"] = _glyph(28, [("D", (14, 36, 5), "m")])
_G["/"] = _glyph(40, [("L", [(38, 8), (14, 56)], "m")])
_G["("] = _glyph(30, [("A", (28, 32, 14, 24, 100, 260), "m")])
_G[")"] = _glyph(30, [("A", (2, 32, 14, 24, 280, 440), "m")])
_G["%"] = _glyph(64, [("D", (16, 18, 7), "m"), ("D", (40, 46, 7), "m"),
                      ("L", [(46, 10), (10, 54)], "m")])
_G["$"] = _glyph(56, [("L", [(44, 10), (30, 8), (16, 14), (12, 22),
                          (18, 30), (34, 34), (46, 40), (48, 48),
                          (40, 54), (26, 56), (14, 52)], "T"),
                      ("L", [(28, 4), (28, 60)], "m")])
_G["!"] = _glyph(26, [("L", [(20, 8), (20, 44)], "T"),
                      ("D", (20, 52, 4), "m")])
_G["?"] = _glyph(52, [("A", (26, 20, 16, 12, 180, 360), "m"),
                      ("L", [(40, 28), (28, 40)], "m"),
                      ("L", [(28, 40), (28, 48)], "m"),
                      ("D", (28, 54, 4), "m")])
_G["+"] = _glyph(52, [("L", [(26, 14), (26, 50)], "m"),
                      ("L", [(8, 32), (44, 32)], "m")])
_G["="] = _glyph(52, [("L", [(8, 26), (44, 26)], "m"),
                      ("L", [(8, 44), (44, 44)], "m")])
_G["~"] = _glyph(52, [("A", (18, 38, 10, 7, 180, 360), "m"),
                      ("A", (36, 38, 10, 7, 0, 180), "m")])
_G["\u00b0"] = _glyph(26, [("A", (13, 14, 6, 6, 0, 360), "m")])
_G['"'] = _glyph(34, [("L", [(16, 8), (12, 20)], "m"),
                      ("L", [(30, 8), (26, 20)], "m")])
_G["["] = _glyph(30, [("L", [(26, 8), (10, 8)], "t"),
                      ("L", [(10, 8), (10, 56)], "T"),
                      ("L", [(10, 56), (26, 56)], "t")])
_G["]"] = _glyph(30, [("L", [(4, 8), (20, 8)], "t"),
                      ("L", [(20, 8), (20, 56)], "T"),
                      ("L", [(20, 56), (4, 56)], "t")])
_G["\u00e9"] = _glyph(52, [("A", (28, 42, 18, 14, 30, 330), "m"),
                           ("L", [(10, 40), (46, 40)], "t"),
                           ("L", [(34, 4), (42, 12)], "m")])

EM = 72.0
BASELINE = 56.0


def text_width(s, size, face):
    sc = size / EM
    total = 0.0
    for ch in s:
        if ch not in GLYPHS:
            raise ValueError("no glyph for %r" % ch)
        total += GLYPHS[ch][0] * sc
    return total


def _draw_glyph(cv, ch, x, ytop, size, face, color, slant):
    adv, strokes = GLYPHS[ch]
    sc = size / EM
    widths = _SERIF_W if face == "serif" else _SANS_W
    base_y = ytop + BASELINE * sc
    for pts, w in strokes:
        if w[0] == "dot":
            r = w[1]
            cx = x + pts[0][0] * sc
            cy = ytop + pts[0][1] * sc
            if slant:
                cx += slant * (base_y - cy)
            cv.circle(cx, cy, max(0.6, r * sc), color)
            continue
        wp = widths[w] * sc
        if size < 13:
            wp = max(wp, 0.95)
        tp = []
        for (gx, gy) in pts:
            px = x + gx * sc
            py = ytop + gy * sc
            if slant:
                px += slant * (base_y - py)
            tp.append((px, py))
        for i in range(len(tp) - 1):
            cv.thick_line(tp[i][0], tp[i][1], tp[i + 1][0], tp[i + 1][1],
                          wp, color)
        if face == "serif" and w == "T":
            # foot tick only where a thick stroke meets the cap line or
            # the baseline with a near-vertical segment (a real stem)
            ends = []
            if len(tp) >= 2:
                ends.append((tp[0], tp[1]))
                ends.append((tp[-1], tp[-2]))
            for (px, py), (qx, qy) in ends:
                gx = (px - x) / sc
                gy = (py - ytop) / sc
                if abs(gy - 8.0) < 1.5 or abs(gy - 56.0) < 1.5:
                    if abs(px - qx) < 0.3 * abs(py - qy):
                        cv.thick_line(px - 6.0 * sc, py, px + 6.0 * sc, py,
                                      max(0.7, wp * 0.5), color)


def draw_text(cv, x, ytop, s, size, face, color, slant=0.0):
    """Draw one line; ytop is the top of the em box. Returns width used."""
    sc = size / EM
    cx = x
    for ch in s:
        if ch not in GLYPHS:
            raise ValueError("no glyph for %r" % ch)
        if ch != " ":
            _draw_glyph(cv, ch, cx, ytop, size, face, color, slant)
        cx += GLYPHS[ch][0] * sc
    return cx - x


def draw_text_right(cv, xright, ytop, s, size, face, color, slant=0.0):
    w = text_width(s, size, face)
    return draw_text(cv, xright - w, ytop, s, size, face, color, slant)


def draw_text_center(cv, xcenter, ytop, s, size, face, color, slant=0.0):
    w = text_width(s, size, face)
    return draw_text(cv, xcenter - w / 2.0, ytop, s, size, face, color, slant)


def wrap_text(s, size, face, width):
    """Greedy word wrap; raises if a single word cannot fit."""
    words = s.split(" ")
    lines = []
    cur = ""
    for wd in words:
        trial = wd if not cur else cur + " " + wd
        if text_width(trial, size, face) <= width:
            cur = trial
        elif not cur:
            raise ValueError("word too wide for box: %r" % wd)
        else:
            lines.append(cur)
            cur = wd
            if text_width(cur, size, face) > width:
                raise ValueError("word too wide for box: %r" % wd)
    if cur:
        lines.append(cur)
    return lines


def draw_wrapped(cv, x, ytop, s, size, face, color, width, leading,
                 max_lines=None, slant=0.0):
    lines = wrap_text(s, size, face, width)
    if max_lines is not None and len(lines) > max_lines:
        raise ValueError("text needs %d lines, max %d: %r"
                         % (len(lines), max_lines, s))
    y = ytop
    for ln in lines:
        draw_text(cv, x, y, ln, size, face, color, slant)
        y += leading
    return y


# ---------------------------------------------------------------- scenes
# Each scene draws inside a rectangle (x, y, w, h) using a local grid
# u in 0..100, v in 0..60, so the same scene works at hero and panel size.

class Scene:
    def __init__(self, cv, x, y, w, h):
        self.cv = cv
        self.x = x
        self.y = y
        self.w = w
        self.h = h

    def X(self, u):
        return self.x + u / 100.0 * self.w

    def Y(self, v):
        return self.y + v / 60.0 * self.h

    def W(self, u):
        return u / 100.0 * self.w

    def rect(self, u, v, wu, hv, color):
        self.cv.rect(self.X(u), self.Y(v), self.W(wu), hv / 60.0 * self.h,
                     color)

    def grad(self, u, v, wu, hv, top, bot):
        self.cv.vgrad(self.X(u), self.Y(v), self.W(wu), hv / 60.0 * self.h,
                      top, bot)

    def poly(self, pts, color):
        self.cv.poly([(self.X(u), self.Y(v)) for (u, v) in pts], color)

    def circle(self, u, v, r, color):
        self.cv.circle(self.X(u), self.Y(v), r / 100.0 * self.w, color)

    def line(self, u1, v1, u2, v2, w, color):
        self.cv.thick_line(self.X(u1), self.Y(v1), self.X(u2), self.Y(v2),
                           w / 100.0 * self.w, color)

    def building(self, u, v, wu, hv, color, win, lit=False):
        self.rect(u, v, wu, hv, color)
        cols = max(1, int(wu // 9))
        rows = max(1, int(hv // 9))
        for ci in range(cols):
            for ri in range(rows):
                wx = u + 2 + ci * (wu - 4) / cols
                wy = v + 2 + ri * (hv - 4) / rows
                wc = win
                if lit and (ci * 7 + ri * 3) % 4 == 0:
                    wc = _rgb("ffd76a")
                self.rect(wx, wy, (wu - 4) / cols * 0.45,
                          (hv - 4) / rows * 0.5, wc)

    def person(self, u, v, s, shirt, skin=_rgb("c98d64")):
        self.circle(u, v - 2.2 * s, 1.6 * s, skin)
        self.poly([(u - 1.8 * s, v + 5 * s), (u + 1.8 * s, v + 5 * s),
                   (u + 1.2 * s, v), (u - 1.2 * s, v)], shirt)
        self.line(u - 0.8 * s, v + 5 * s, u - 1.2 * s, v + 9 * s, 0.9 * s,
                  _rgb("2e2a24"))
        self.line(u + 0.8 * s, v + 5 * s, u + 1.2 * s, v + 9 * s, 0.9 * s,
                  _rgb("2e2a24"))

    def tree(self, u, v, s, leaf=_rgb("3d7a3a")):
        self.rect(u - 0.5 * s, v, 1.0 * s, 3.5 * s, _rgb("6b4a2a"))
        self.circle(u, v - 2.5 * s, 3.2 * s, leaf)
        self.circle(u - 2 * s, v - 0.8 * s, 2.2 * s, leaf)
        self.circle(u + 2 * s, v - 0.8 * s, 2.2 * s, leaf)

    def burst(self, u, v, r, core=_rgb("ffd23e")):
        pts = []
        for i in range(16):
            ang = math.pi * i / 8.0
            rr = r if i % 2 == 0 else r * 0.45
            pts.append((u + rr * math.cos(ang), v + rr * math.sin(ang) * 0.6))
        self.poly(pts, _rgb("f07b1d"))
        self.circle(u, v, r * 0.5, core)
        self.circle(u, v, r * 0.25, _rgb("fff3b0"))

    def smoke(self, u, v, r):
        for (du, dv, rr, c) in ((-1.6, -1.0, 0.9, _rgb("8a8a86")),
                                (0.0, -2.0, 1.1, _rgb("a5a5a0")),
                                (1.6, -1.2, 0.9, _rgb("8a8a86")),
                                (0.2, -3.4, 0.8, _rgb("c2c2bd"))):
            self.circle(u + du * r, v + dv * r, rr * r, c)


SKY = _rgb("a8c8e0")
SKY2 = _rgb("d8e6ef")
NIGHT = _rgb("141c33")
NIGHT2 = _rgb("232c4d")
SAND = _rgb("cbb489")
GRASS = _rgb("7fae62")
GRASS2 = _rgb("5d8f47")
SEA = _rgb("5b9bc4")
SEA2 = _rgb("3f7ea8")


def scene_kunar(sc):
    sc.grad(0, 0, 100, 60, _rgb("bcd6ea"), _rgb("e8dfc8"))
    sc.poly([(0, 34), (18, 14), (34, 34), (52, 20), (70, 34), (100, 26),
             (100, 60), (0, 60)], _rgb("8fa3b8"))
    sc.poly([(0, 40), (100, 38), (100, 60), (0, 60)], _rgb("c9b184"))
    sc.rect(14, 26, 34, 14, _rgb("f2e6c4"))
    sc.poly([(12, 26), (48, 26), (40, 18), (20, 18)], _rgb("a83c2a"))
    for wx in (18, 26, 34, 42):
        sc.rect(wx, 30, 4, 5, _rgb("7a9ab0"))
    sc.rect(56, 30, 16, 10, _rgb("5c5348"))
    sc.poly([(56, 30), (72, 30), (66, 24), (60, 24)], _rgb("3d362e"))
    sc.burst(80, 28, 7)
    sc.smoke(80, 24, 3.2)
    sc.person(24, 46, 1.0, _rgb("3b6ea5"))
    sc.person(32, 47, 1.0, _rgb("b3543f"))
    sc.tree(6, 40, 1.0)


def scene_magway(sc):
    sc.grad(0, 0, 100, 60, _rgb("bcd6ea"), _rgb("e6e2c2"))
    sc.poly([(0, 30), (100, 28), (100, 60), (0, 60)], GRASS)
    sc.poly([(0, 44), (100, 42), (100, 60), (0, 60)], GRASS2)
    sc.rect(10, 30, 22, 12, _rgb("f2e6c4"))
    sc.poly([(9, 30), (33, 30), (28, 24), (14, 24)], _rgb("8a6d3b"))
    sc.rect(58, 26, 26, 16, _rgb("e8d9a8"))
    sc.poly([(56, 26), (86, 26), (80, 18), (62, 18)], _rgb("c9973f"))
    sc.poly([(60, 18), (82, 18), (76, 11), (66, 11)], _rgb("c9973f"))
    sc.rect(70, 4, 3, 7, _rgb("8a6d3b"))
    sc.line(40, 10, 62, 14, 2.2, _rgb("3a3a3a"))
    sc.poly([(48, 11), (55, 21), (51, 21), (46, 12)], _rgb("3a3a3a"))
    sc.poly([(40, 10), (44, 3), (47, 10)], _rgb("3a3a3a"))
    sc.poly([(56, 12), (62, 14), (60, 17), (55, 14)], _rgb("3a3a3a"))
    sc.burst(42, 34, 6)
    sc.smoke(42, 30, 2.8)
    sc.person(24, 50, 1.0, _rgb("7a4a8a"))
    sc.person(90, 50, 1.0, _rgb("3b6ea5"))


def scene_kyiv(sc):
    sc.grad(0, 0, 100, 60, NIGHT, NIGHT2)
    for (sx, sy) in ((8, 8), (22, 5), (38, 9), (55, 6), (70, 10), (86, 5),
                     (92, 14), (12, 16), (64, 16)):
        sc.circle(sx, sy, 0.7, _rgb("ffe9a8"))
    sc.circle(84, 10, 4.5, _rgb("f2ead6"))
    sc.building(2, 34, 12, 26, _rgb("1c2440"), _rgb("2c3a5e"), lit=True)
    sc.building(16, 28, 10, 32, _rgb("232c4d"), _rgb("2c3a5e"), lit=True)
    sc.building(28, 38, 14, 22, _rgb("1c2440"), _rgb("2c3a5e"), lit=True)
    sc.building(44, 30, 10, 30, _rgb("232c4d"), _rgb("2c3a5e"), lit=True)
    sc.building(56, 36, 12, 24, _rgb("1c2440"), _rgb("2c3a5e"), lit=True)
    sc.building(70, 32, 11, 28, _rgb("232c4d"), _rgb("2c3a5e"), lit=True)
    sc.building(83, 38, 15, 22, _rgb("1c2440"), _rgb("2c3a5e"), lit=True)
    sc.line(6, 12, 46, 34, 0.7, _rgb("ffd76a"))
    sc.line(46, 34, 74, 16, 0.7, _rgb("ffd76a"))
    sc.line(74, 16, 96, 30, 0.7, _rgb("ffd76a"))
    sc.poly([(44, 31), (48, 34), (44, 37), (40, 34)], _rgb("e8e8e8"))
    sc.poly([(72, 13), (76, 16), (72, 19), (68, 16)], _rgb("e8e8e8"))
    sc.burst(58, 40, 6)


def scene_taipei(sc):
    sc.grad(0, 0, 100, 60, _rgb("bcd6ea"), _rgb("e8e2c8"))
    sc.building(2, 40, 12, 20, _rgb("8fa3b8"), _rgb("6b8296"))
    sc.building(16, 46, 12, 14, _rgb("7a94a8"), _rgb("5d7488"))
    for i in range(6):
        wu = 16 - i * 1.6
        sc.rect(40 - wu / 2, 10 + i * 7, wu, 6, _rgb("2f5d8a"))
        sc.rect(40 - wu / 2 - 1.5, 10 + i * 7 + 5.4, wu + 3, 1.2,
                _rgb("7fb2d9"))
    sc.rect(36, 52, 8, 8, _rgb("2f5d8a"))
    sc.building(62, 42, 12, 18, _rgb("8fa3b8"), _rgb("6b8296"))
    sc.building(76, 36, 12, 24, _rgb("7a94a8"), _rgb("5d7488"))
    sc.building(90, 46, 9, 14, _rgb("8fa3b8"), _rgb("6b8296"))
    sc.poly([(0, 60), (100, 60), (100, 54), (0, 54)], _rgb("9a9a92"))
    sc.rect(24, 44, 16, 10, _rgb("f2f2ea"))
    sc.rect(24, 44, 16, 2.5, _rgb("b3271e"))
    sc.line(27, 52, 31, 48, 1.2, _rgb("b3271e"))
    sc.line(31, 48, 37, 54, 1.2, _rgb("b3271e"))


def scene_melbourne(sc):
    sc.grad(0, 0, 100, 60, _rgb("bcd6ea"), _rgb("e8e2c8"))
    sc.building(70, 38, 12, 22, _rgb("8fa3b8"), _rgb("6b8296"))
    sc.building(84, 32, 12, 28, _rgb("7a94a8"), _rgb("5d7488"))
    sc.rect(6, 30, 52, 24, _rgb("e8dcc0"))
    sc.poly([(6, 30), (58, 30), (50, 20), (14, 20)], _rgb("c9b184"))
    sc.circle(32, 19, 5.5, _rgb("8a6d3b"))
    sc.rect(26, 22, 12, 2, _rgb("8a6d3b"))
    for cx in (12, 21, 30, 39, 48):
        sc.rect(cx, 34, 3, 16, _rgb("f7f1e3"))
    sc.rect(28, 50, 8, 4, _rgb("8a1f1a"))
    sc.poly([(0, 60), (100, 60), (100, 54), (0, 54)], GRASS2)
    sc.rect(62, 44, 14, 10, _rgb("f2f2ea"))
    sc.line(65, 51, 68, 48, 1.2, _rgb("b3271e"))
    sc.line(68, 48, 73, 53, 1.2, _rgb("b3271e"))


def scene_gaza(sc):
    sc.grad(0, 0, 100, 60, _rgb("d8c9a8"), _rgb("e8dcc0"))
    sc.building(2, 36, 12, 24, _rgb("b8a888"), _rgb("8a7a5e"))
    sc.rect(18, 30, 34, 24, _rgb("f2f2ea"))
    sc.rect(18, 30, 34, 4, _rgb("c9c9c0"))
    sc.rect(30, 38, 10, 8, _rgb("b3271e"))
    sc.rect(33, 35, 4, 14, _rgb("b3271e"))
    sc.rect(56, 34, 16, 20, _rgb("c9b184"))
    sc.rect(74, 40, 14, 14, _rgb("b8a888"))
    sc.poly([(0, 60), (100, 60), (100, 54), (0, 54)], _rgb("9a8a72"))
    sc.rect(60, 48, 26, 6, _rgb("f2f2ea"))
    sc.rect(60, 48, 26, 2, _rgb("b3271e"))
    sc.circle(66, 57, 1.6, _rgb("2e2a24"))
    sc.circle(80, 57, 1.6, _rgb("2e2a24"))
    sc.person(24, 50, 1.0, _rgb("2e2a24"))
    sc.person(30, 51, 1.0, _rgb("5c5348"))
    sc.person(36, 50, 1.0, _rgb("2e2a24"))


def scene_riyadh(sc):
    sc.grad(0, 0, 100, 60, _rgb("3a2a4d"), _rgb("e08a4d"))
    sc.circle(82, 12, 5, _rgb("f2c98a"))
    sc.building(4, 36, 12, 24, _rgb("4a3a5e"), _rgb("6b5a7e"))
    sc.building(18, 42, 10, 18, _rgb("3a2e4e"), _rgb("5c4a6e"))
    sc.poly([(34, 60), (34, 16), (46, 10), (58, 16), (58, 60)],
            _rgb("2e2440"))
    sc.poly([(40, 52), (40, 24), (46, 20), (52, 24), (52, 52)],
            _rgb("e08a4d"))
    sc.building(62, 34, 12, 26, _rgb("4a3a5e"), _rgb("6b5a7e"), lit=True)
    sc.building(76, 40, 12, 20, _rgb("3a2e4e"), _rgb("5c4a6e"))
    sc.building(90, 44, 9, 16, _rgb("4a3a5e"), _rgb("6b5a7e"))
    sc.line(8, 10, 52, 26, 0.8, _rgb("ffe9a8"))
    sc.poly([(50, 23), (55, 26), (50, 29), (46, 26)], _rgb("e8e8e8"))
    sc.burst(56, 26, 5)
    sc.line(20, 60, 30, 30, 0.5, _rgb("ffe9a8"))
    sc.line(80, 60, 74, 32, 0.5, _rgb("ffe9a8"))


def scene_blackfriday(sc):
    sc.grad(0, 0, 100, 60, _rgb("d8e6ef"), _rgb("f2e6c4"))
    sc.rect(4, 26, 28, 28, _rgb("7a2a20"))
    sc.rect(4, 26, 28, 6, _rgb("b3271e"))
    for wx in (8, 16, 24):
        sc.rect(wx, 36, 5, 8, _rgb("ffd76a"))
    sc.rect(36, 30, 28, 24, _rgb("2f5d8a"))
    sc.rect(36, 30, 28, 6, _rgb("ffd23e"))
    for wx in (40, 48, 56):
        sc.rect(wx, 40, 5, 8, _rgb("d8e6ef"))
    sc.rect(68, 34, 28, 20, _rgb("3d7a3a"))
    sc.rect(70, 38, 6, 12, _rgb("ffd23e"))
    sc.rect(79, 38, 6, 12, _rgb("ffd23e"))
    sc.rect(88, 38, 6, 12, _rgb("ffd23e"))
    sc.poly([(0, 60), (100, 60), (100, 54), (0, 54)], _rgb("8a8a86"))
    sc.rect(20, 48, 8, 6, _rgb("b3271e"))
    sc.rect(46, 48, 8, 6, _rgb("2f5d8a"))
    sc.rect(72, 48, 8, 6, _rgb("ffd23e"))
    sc.line(10, 54, 30, 44, 1.0, _rgb("b3271e"))
    sc.line(30, 44, 52, 36, 1.0, _rgb("b3271e"))
    sc.line(52, 36, 78, 20, 1.0, _rgb("b3271e"))
    sc.line(78, 20, 94, 12, 1.0, _rgb("b3271e"))


def scene_entebbe(sc):
    sc.grad(0, 0, 100, 60, _rgb("bcd6ea"), _rgb("e6e2c2"))
    sc.poly([(0, 44), (100, 42), (100, 60), (0, 60)], GRASS)
    sc.rect(8, 28, 30, 18, _rgb("f2f2ea"))
    sc.poly([(6, 28), (40, 28), (34, 20), (12, 20)], _rgb("3d7a3a"))
    sc.rect(20, 34, 6, 5, _rgb("b3271e"))
    sc.rect(22, 32, 2, 9, _rgb("b3271e"))
    for wx in (12, 30):
        sc.rect(wx, 36, 4, 5, _rgb("7a9ab0"))
    sc.rect(48, 34, 10, 14, _rgb("bcd6ea"))
    sc.rect(51, 28, 4, 6, _rgb("2f5d8a"))
    sc.circle(72, 22, 5, _rgb("c94f4f"))
    for a in range(0, 360, 45):
        r = math.radians(a)
        sc.line(72 + 5 * math.cos(r), 22 + 5 * math.sin(r) * 0.6,
                72 + 8 * math.cos(r), 22 + 8 * math.sin(r) * 0.6, 0.8,
                _rgb("c94f4f"))
    sc.circle(84, 34, 4, _rgb("c94f4f"))
    for a in range(0, 360, 60):
        r = math.radians(a)
        sc.line(84 + 4 * math.cos(r), 34 + 4 * math.sin(r) * 0.6,
                84 + 6.5 * math.cos(r), 34 + 6.5 * math.sin(r) * 0.6, 0.7,
                _rgb("c94f4f"))
    sc.tree(92, 46, 1.0)
    sc.person(44, 50, 1.0, _rgb("f2f2ea"))


def scene_falklands(sc):
    sc.grad(0, 0, 100, 60, _rgb("bcd6ea"), _rgb("d8e6ef"))
    sc.poly([(0, 34), (30, 28), (60, 34), (100, 30), (100, 60), (0, 60)],
            SEA)
    for wy in (38, 46, 54):
        for wx in range(0, 100, 12):
            sc.line(wx, wy, wx + 6, wy, 0.8, _rgb("d8e6ef"))
    sc.poly([(0, 60), (34, 60), (30, 46), (8, 46)], GRASS2)
    sc.rect(56, 22, 30, 5, _rgb("c96a1e"))
    sc.rect(60, 27, 3, 12, _rgb("8a4b1f"))
    sc.rect(79, 27, 3, 12, _rgb("8a4b1f"))
    sc.rect(66, 12, 4, 10, _rgb("5c5348"))
    sc.rect(66, 8, 10, 4, _rgb("5c5348"))
    sc.rect(70, 27, 6, 4, _rgb("f2f2ea"))
    for (px, py) in ((12, 54), (20, 56)):
        sc.circle(px, py, 2.2, _rgb("1a1a1a"))
        sc.circle(px + 0.6, py + 0.6, 1.4, _rgb("f2f2ea"))
        sc.poly([(px + 1.8, py - 1.6), (px + 3.2, py - 1.0),
                 (px + 1.8, py - 0.4)], _rgb("e08a4d"))


def scene_crete(sc):
    sc.grad(0, 0, 100, 60, _rgb("bcd6ea"), _rgb("e8e2c8"))
    sc.circle(84, 10, 5, _rgb("ffd76a"))
    sc.poly([(0, 40), (100, 38), (100, 60), (0, 60)], SEA)
    for wy in (44, 52):
        for wx in range(0, 100, 12):
            sc.line(wx, wy, wx + 6, wy, 0.8, _rgb("d8e6ef"))
    sc.poly([(0, 60), (26, 60), (22, 44), (6, 44)], _rgb("b8a888"))
    sc.rect(34, 30, 34, 9, _rgb("f2f2ea"))
    sc.rect(34, 30, 34, 2.5, _rgb("2f5d8a"))
    sc.rect(40, 24, 6, 6, _rgb("f2f2ea"))
    sc.rect(52, 20, 3, 10, _rgb("8a8a86"))
    sc.rect(72, 42, 18, 5, _rgb("e08a4d"))
    sc.rect(72, 42, 18, 1.5, _rgb("f2f2ea"))
    sc.person(76, 40, 0.9, _rgb("b3271e"))
    sc.person(82, 40, 0.9, _rgb("2f5d8a"))
    sc.circle(50, 14, 1.2, _rgb("3a3a3a"))
    sc.rect(44, 15, 12, 1.2, _rgb("3a3a3a"))
    sc.line(44, 15, 40, 20, 0.8, _rgb("3a3a3a"))
    sc.line(56, 15, 60, 20, 0.8, _rgb("3a3a3a"))


def scene_parade(sc):
    sc.grad(0, 0, 100, 60, _rgb("a8c8e0"), _rgb("e8e2c8"))
    sc.building(2, 38, 12, 22, _rgb("8fa3b8"), _rgb("6b8296"))
    sc.building(16, 44, 10, 16, _rgb("7a94a8"), _rgb("5d7488"))
    sc.building(76, 36, 12, 24, _rgb("8fa3b8"), _rgb("6b8296"))
    sc.building(90, 44, 9, 16, _rgb("7a94a8"), _rgb("5d7488"))
    sc.poly([(0, 60), (100, 60), (100, 54), (0, 54)], _rgb("9a9a92"))
    star = []
    for i in range(10):
        ang = -math.pi / 2 + math.pi * i / 5.0
        rr = 9 if i % 2 == 0 else 4
        star.append((50 + rr * math.cos(ang), 16 + rr * math.sin(ang) * 0.6))
    sc.poly(star, _rgb("ffd23e"))
    sc.line(46, 24, 42, 40, 0.6, _rgb("5c5348"))
    sc.line(54, 24, 58, 40, 0.6, _rgb("5c5348"))
    sc.rect(34, 42, 16, 8, _rgb("b3271e"))
    sc.rect(52, 42, 16, 8, _rgb("2f5d8a"))
    sc.rect(36, 44, 4, 4, _rgb("ffd23e"))
    sc.rect(54, 44, 4, 4, _rgb("ffd23e"))
    for (cx, cy, c) in ((10, 12, _rgb("b3271e")), (22, 8, _rgb("2f5d8a")),
                        (70, 10, _rgb("ffd23e")), (88, 14, _rgb("b3271e")),
                        (30, 20, _rgb("3d7a3a")), (64, 20, _rgb("b3271e"))):
        sc.circle(cx, cy, 1.0, c)
    sc.person(24, 54, 0.9, _rgb("3b6ea5"))
    sc.person(76, 54, 0.9, _rgb("b3543f"))


def scene_peru(sc):
    sc.grad(0, 0, 100, 60, _rgb("bcd6ea"), _rgb("e8dfc8"))
    sc.poly([(0, 40), (26, 16), (52, 40), (74, 22), (100, 40), (100, 60),
             (0, 60)], _rgb("5d8f47"))
    sc.poly([(0, 48), (30, 30), (60, 48), (100, 36), (100, 60), (0, 60)],
            _rgb("3d7a3a"))
    sc.poly([(0, 60), (100, 60), (100, 54), (0, 54)], _rgb("7a9a5c"))
    sc.smoke(70, 40, 3.0)
    sc.rect(34, 24, 30, 7, _rgb("b3271e"))
    sc.rect(64, 26, 8, 5, _rgb("8f1d16"))
    sc.rect(40, 20, 12, 5, _rgb("f2f2ea"))
    sc.rect(30, 24, 5, 6, _rgb("2f5d8a"))
    sc.rect(28, 21, 44, 1.4, _rgb("3a3a3a"))
    sc.circle(34, 31, 1.4, _rgb("2e2a24"))
    sc.circle(60, 31, 1.4, _rgb("2e2a24"))
    sc.line(36, 32, 34, 38, 0.8, _rgb("3a3a3a"))
    sc.line(58, 32, 60, 38, 0.8, _rgb("3a3a3a"))
    sc.tree(10, 54, 1.1)
    sc.tree(88, 54, 1.1)


SCENES = {
    "kunar": scene_kunar, "magway": scene_magway, "kyiv": scene_kyiv,
    "taipei": scene_taipei, "melbourne": scene_melbourne,
    "gaza": scene_gaza, "riyadh": scene_riyadh,
    "blackfriday": scene_blackfriday, "entebbe": scene_entebbe,
    "falklands": scene_falklands, "crete": scene_crete,
    "parade": scene_parade, "peru": scene_peru,
}


# ---------------------------------------------------------------- content
# All wording, numbers and sources were read from the three leading
# entries for Saturday 28 November 2026; where they disagree the
# rank-1 entry governs. 44 stories in all: 13 pictured, 31 listed.

ADV_FIX = {
    "A": 56, "B": 56, "C": 54, "D": 56, "E": 52, "F": 52, "G": 56,
    "H": 56, "I": 30, "J": 44, "K": 54, "L": 52, "M": 62, "N": 56,
    "O": 56, "P": 54, "Q": 56, "R": 56, "S": 52, "T": 54, "U": 56,
    "V": 54, "W": 74, "X": 56, "Y": 54, "Z": 52,
    "0": 50, "1": 48, "2": 50, "3": 52, "4": 50, "5": 52, "6": 50,
    "7": 50, "8": 50, "9": 50,
    "a": 44, "b": 48, "c": 48, "d": 46, "e": 48, "f": 42, "g": 48,
    "h": 48, "i": 26, "j": 38, "k": 48, "l": 26, "m": 58, "n": 48,
    "o": 48, "p": 48, "q": 46, "r": 44, "s": 46, "t": 40, "u": 46,
    "v": 46, "w": 60, "x": 48, "y": 46, "z": 48,
    " ": 18, ".": 22, ",": 22, ":": 22, ";": 22, "'": 20, "-": 40,
    "\u2013": 48, "\u2014": 56, "\u00b7": 20, "\u2022": 24, "/": 36,
    "(": 28, ")": 28, "%": 58, "$": 52, "!": 24, "?": 48, "+": 48,
    "=": 48, "~": 46, "\u00b0": 22, '"': 30, "[": 26, "]": 26,
    "\u00e9": 48,
}
for _ch, _adv in ADV_FIX.items():
    GLYPHS[_ch] = (_adv, GLYPHS[_ch][1])

REGION_COLORS = {
    "EUROPE": _rgb("2b5ea7"), "MIDDLE EAST": _rgb("8a4b1f"),
    "LATIN AM.": _rgb("c96a1e"), "N. AMERICA": _rgb("b3271e"),
    "E. ASIA": _rgb("7a3fa0"), "AFRICA": _rgb("a67c00"),
    "S. ASIA": _rgb("a01c5c"), "SE ASIA": _rgb("0e7a6b"),
    "OCEANIA": _rgb("3a9e4f"), "WORLD": _rgb("4a4a4a"),
}
# chips sum to 44
CHIPS = [("EUROPE", 9), ("MIDDLE EAST", 6), ("LATIN AM.", 6),
         ("N. AMERICA", 5), ("E. ASIA", 4), ("AFRICA", 4),
         ("SE ASIA", 3), ("OCEANIA", 3), ("S. ASIA", 2), ("WORLD", 2)]

UTC_STRIP = ("01:24 Houthi missile intercepted \u00b7 04:33 Kunar depot "
             "blast \u00b7 06:19 Drones hit Kyiv \u00b7 09:42 Myanmar strike "
             "reported \u00b7 11:30 Kerch bridge attacked \u00b7 16:30 "
             "Albanese lands in Mexico City")

TAG_COLORS = {"OFFICIAL": _rgb("2e7d32"), "CONFIRMED": NAVY,
              "REPORTED": _rgb("a67c00"), "CLAIM": RED}

HEROES = [
    {"num": 1, "place": "KUNAR", "field": "DISASTER", "scene": "kunar",
     "stat": "10 DEAD \u00b7 110 HURT",
     "headline": "Blast beside Afghan school kills 10 students",
     "summary": "A mining-explosives depot beside a middle school in "
                "Asadabad blew up on Saturday.",
     "why": "Officials blame depot carelessness.",
     "source": "BBC \u00b7 NPR", "tag": "REPORTED"},
    {"num": 2, "place": "TAIPEI", "field": "ELECTION", "scene": "taipei",
     "stat": "KMT HOLDS TAIPEI",
     "headline": "Taiwan opposition holds Taipei as ruling party gains",
     "summary": "The KMT kept Taipei and New Taipei; the DPP nearly "
                "doubled its seats.",
     "why": "The DPP nearly doubled its seats.",
     "source": "THE GUARDIAN", "tag": "CONFIRMED"},
    {"num": 3, "place": "MELBOURNE", "field": "ELECTION",
     "scene": "melbourne", "stat": "LABOR OUT \u00b7 12 YRS",
     "headline": "Labor loses Victoria after 12 years",
     "summary": "Coalition wins a majority; Premier Ben Carroll "
                "concedes and loses his seat.",
     "why": "Coalition wins a majority.",
     "source": "THE GUARDIAN", "tag": "CONFIRMED"},
]

MEDIUMS = [
    {"num": 4, "place": "MAGWAY", "field": "WAR", "scene": "magway",
     "stat": "30+ DEAD",
     "headline": "Myanmar airstrike on school kills at least 30",
     "summary": "Four 500-pound bombs hit a school and monastery, "
                "the opposition said on Saturday.",
     "why": "Reported Saturday; toll unverified.",
     "source": "REUTERS", "tag": "REPORTED"},
    {"num": 5, "place": "KYIV", "field": "WAR", "scene": "kyiv",
     "stat": "1,246 DOWNED \u2014 CLAIM",
     "headline": "Russia says it downed 1,246 Ukrainian drones",
     "summary": "Moscow claims a near-record night; Ukraine reports "
                "nine killed, Kyiv hit.",
     "why": "Ukraine also hit three refineries.",
     "source": "REUTERS", "tag": "CLAIM"},
    {"num": 6, "place": "GAZA CITY", "field": "WAR", "scene": "gaza",
     "stat": "MSF CLINIC HIT",
     "headline": "Funerals for two MSF guards killed in Gaza strike",
     "summary": "Mourners bury two watchmen; MSF says the clinic was "
                "marked, Israel says Hamas.",
     "source": "AP", "tag": "REPORTED"},
    {"num": 7, "place": "RIYADH", "field": "WAR", "scene": "riyadh",
     "stat": "MISSILE INTERCEPTED",
     "headline": "Saudi intercepts Houthi missile aimed at Riyadh",
     "summary": "A ballistic missile was also downed; strikes on "
                "Sanaa wounded at least 15.",
     "source": "AP", "tag": "REPORTED"},
    {"num": 8, "place": "NEW YORK", "field": "BUSINESS",
     "scene": "blackfriday", "stat": "$13.1BN",
     "headline": "Black Friday online spend hits record $13.1bn",
     "summary": "Adobe counts Friday\u2019s online takings up 11.1%, "
                "beating its $12.9bn forecast.",
     "source": "REUTERS", "tag": "CONFIRMED"},
    {"num": 9, "place": "ENTEBBE", "field": "HEALTH", "scene": "entebbe",
     "stat": "FIRST mRNA TRIAL",
     "headline": "Uganda starts Africa\u2019s first mRNA Ebola trial",
     "summary": "Targeting Bundibugyo Ebola, which has no licensed "
                "vaccine, with Moderna.",
     "source": "AL JAZEERA", "tag": "OFFICIAL"},
    {"num": 10, "place": "FALKLANDS", "field": "LAW", "scene": "falklands",
     "stat": "TRIBUNAL 18\u20133",
     "headline": "Tribunal rejects Argentina bid to halt oil drilling",
     "summary": "Voted 18\u20133 it has no say over sovereignty, clearing "
                "the Sea Lion oil project.",
     "source": "REUTERS", "tag": "OFFICIAL"},
    {"num": 11, "place": "CRETE", "field": "MIGRATION", "scene": "crete",
     "stat": "~1,000 RESCUED",
     "headline": "Greece rescues about 1,000 off Crete in a day",
     "summary": "Two bodies retrieved and 41 rescued at Gavdos in a "
                "dozen operations.",
     "source": "REUTERS", "tag": "OFFICIAL"},
    {"num": 12, "place": "NEW YORK", "field": "CULTURE", "scene": "parade",
     "stat": "100TH PARADE",
     "headline": "100th Macy\u2019s parade finally marches, two days late",
     "summary": "Delayed by Thursday\u2019s storm, a first in 100 years, "
                "it stepped off Saturday.",
     "source": "AP", "tag": "CONFIRMED"},
    {"num": 13, "place": "PERU", "field": "DISASTER", "scene": "peru",
     "stat": "8 DEAD",
     "headline": "Peruvian military helicopter crash kills eight",
     "summary": "It crashed on a rescue mission in a coca region; "
                "the pilot alone survived.",
     "source": "BBC", "tag": "REPORTED"},
]

NUMBERS = [
    ("1,246", "drones Russia says it downed overnight"),
    ("$13.1bn", "US Black Friday online spend, a record"),
    ("110", "wounded in the Kunar school blast"),
    ("~1,000", "rescued off Crete in a single day"),
    ("$91", "Brent crude, near a barrel"),
    ("12 yrs", "Labor rule in Victoria ends"),
]

ALSO = [
    (14, "N. AMERICA \u00b7 New York \u2014 US storms leave 700,000 "
         "without power (BBC)"),
    (15, "San Francisco \u2014 OpenAI countersues Apple over trade "
         "secrets (BBC)"),
    (16, "Los Angeles \u2014 M5.0 quake strikes off Manhattan Beach "
         "(USGS)"),
    (17, "Bras\u00edlia \u2014 Lula picks banker Trabuco as finance "
         "minister (La Naci\u00f3n)"),
    (18, "Caracas \u2014 Venezuela to repeal opposition ban law "
         "(Al Jazeera)"),
    (19, "Mexico City \u2014 Albanese lands after Costa Rica barred her "
         "(Reuters)"),
    (20, "Buenos Aires \u2014 Senate bans gambling ads in 72-vote law "
         "(MercoPress)"),
    (21, "EUROPE \u00b7 Paris \u2014 44,500 march as protest turnout falls "
         "(Reuters)"),
    (22, "Tirana \u2014 Student-led protest turns violent (Reuters)"),
    (23, "Brussels \u2014 EU summit ends with no budget deal (CNBC)"),
    (24, "London \u2014 Energy bills to rise 26% in January (BBC)"),
    (25, "EUROPE \u00b7 Paris \u2014 S&P cuts France outlook to negative "
         "(France 24)"),
    (26, "Madrid \u2014 Spain pauses on the eve of Sunday\u2019s vote "
         "(Reuters)"),
    (27, "Jerusalem \u2014 Netanyahu offers Eisenkot first turn "
         "(Reuters)"),
    (28, "Kuwait \u2014 Italy and Kuwait blame Iran for drone deaths "
         "(ANSA)"),
    (29, "Baghdad \u2014 Iran urges Iraq to reject US interference "
         "(Reuters)"),
    (30, "Doha \u2014 Russell takes Qatar Grand Prix pole (Formula 1)"),
    (31, "Paris \u2014 Eight nations urge Palestinian elections "
         "(Reuters)"),
    (32, "AFRICA \u00b7 Lubero \u2014 Uganda to pull troops from E. DR "
         "Congo (France 24)"),
    (33, "Bissau \u2014 Junta delays elections to 2028 (Africanews)"),
    (34, "Algiers \u2014 Algeria votes locally, 21.9% turnout (APS)"),
    (35, "Tiruvannamalai \u2014 Karthigai Deepam lit under court "
         "receivers (PTI)"),
    (36, "Bangkok \u2014 Thailand to ban Myanmar mining chemicals "
         "(Reuters)"),
    (37, "Ream \u2014 Chinese radar spotted at Cambodia naval base "
         "(SCMP)"),
    (38, "E. ASIA \u00b7 Shanghai \u2014 Composite jumps 3.73%, Hang Seng "
         "up 2.1% (CNBC)"),
    (39, "Tokyo \u2014 Births rise for first time in 11 years "
         "(Japan Times)"),
    (40, "Gangwon \u2014 South Korea breaks ground on major AI centre "
         "(Yonhap)"),
    (41, "Christchurch \u2014 Akash Deep five-for, NZ out for 356 "
         "(Sportstar)"),
    (42, "Canberra \u2014 Matildas beat Colombia 3-1 in Catley\u2019s "
         "150th (ABC)"),
    (43, "WORLD \u00b7 Geneva \u2014 Gukesh\u2013Sindarov Game 4 drawn, 2-2 "
         "(Sportstar)"),
    (44, "Davis Cup \u2014 Spain beat Britain, reach final (AP)"),
]

MAP_PINS = [
    (1, "Asadabad", 67, 16), (2, "Taipei", 82.5, 20.3),
    (3, "Melbourne", 87, 44), (4, "Magway", 74, 21),
    (5, "Kyiv", 56, 10), (6, "Gaza City", 58, 18),
    (7, "Riyadh", 62, 22), (8, "New York", 27, 14),
    (9, "Entebbe", 56, 30), (10, "Falklands", 33, 49.5),
    (11, "Crete", 54.2, 17.1), (12, "New York", 23, 13),
    (13, "Peru", 27, 35),
]

STILL_TO_COME = ("Spain votes Sun 29 Nov \u00b7 Estonia closes Russia "
                 "crossings 1 Dec \u00b7 Thailand mining-chemical ban "
                 "Mon 30 Nov")

DATE_CHECK = ("Left out, from an earlier day: US disables Pacific Archer "
              "Fri 27 Nov \u00b7 Kenya cult verdict Fri 27 Nov \u00b7 "
              "Germany EUR556bn budget Fri 27 Nov \u00b7 ICJ Rohingya "
              "ruling 21 Nov \u00b7 $6.3bn crypto theft 29 Oct \u00b7 Norse "
              "Atlantic filing Fri 27 Nov \u00b7 Merkury sunk off Libya "
              "earlier in Nov \u00b7 Niger attack Fri 27 Nov")

HOW_SURE = ("HOW SURE: OFFICIAL an authority\u2019s own word or count "
            "\u00b7 CONFIRMED wire or two sources \u00b7 REPORTED one "
            "named outlet \u00b7 CLAIM one side\u2019s word, unverified "
            "\u2014 Every story happened or was first reported on "
            "Saturday 28 November 2026 (UTC). Scenes are drawn, not "
            "photographed.")


# ---------------------------------------------------------------- layout

GLYPHS["\u2019"] = (20, GLYPHS["'"][1])
GLYPHS["\u00f3"] = (48, GLYPHS["o"][1] +
                    [([(34, 4), (42, 12)], "m")])
GLYPHS["\u00ed"] = (26, GLYPHS["i"][1] +
                    [([(14, 4), (22, 12)], "m")])
GLYPHS["&"] = _glyph(52, [("A", (26, 22, 13, 10, 0, 360), "m"),
                          ("L", [(36, 28), (16, 52)], "m"),
                          ("L", [(16, 52), (40, 52)], "m")])


def _box(cv, x, y, w, h):
    cv.hline(x, y, w, INK, 1.0)
    cv.hline(x, y + h - 1, w, INK, 1.0)
    cv.vline(x, y, h, INK, 1.0)
    cv.vline(x + w - 1, y, h, INK, 1.0)


def _pill(cv, x, y, s, size, bg, fg=WHITE):
    w = text_width(s, size, "sans") + 10
    h = size + 6
    cv.rect(x, y, w, h, bg)
    draw_text(cv, x + 5, y + 3, s, size, "sans", fg)
    return w


def _tag(cv, xright, y, tag, size=8.0):
    w = text_width(tag, size, "sans") + 10
    h = size + 6
    cv.rect(xright - w, y, w, h, TAG_COLORS[tag])
    draw_text(cv, xright - w + 5, y + 3, tag, size, "sans", WHITE)
    return w


def _badge(cv, cx, cy, num, r=10.0):
    cv.circle(cx, cy, r, RED)
    cv.circle(cx, cy, r - 1.4, _rgb("d84a35"))
    s = str(num)
    draw_text_center(cv, cx, cy - 5.5, s, 11.0, "sans", WHITE)


def _labeled(cv, x, y, label, text, size, width, leading, max_lines,
             label_color):
    lw = text_width(label + " ", size, "sans")
    lines = wrap_text(text, size, "sans", width - lw)
    if len(lines) > max_lines:
        raise ValueError("labeled text needs %d lines, max %d: %r"
                         % (len(lines), max_lines, text))
    draw_text(cv, x, y, label + " ", size, "sans", label_color)
    for i, ln in enumerate(lines):
        xx = x + lw if i == 0 else x
        draw_text(cv, xx, y + i * leading, ln, size, "sans", INK)
    return y + len(lines) * leading


PLACE_COLORS = {1: _rgb("a01c5c"), 2: _rgb("7a3fa0"), 3: _rgb("3a9e4f"),
                4: _rgb("0e7a6b"), 5: _rgb("2b5ea7"), 6: _rgb("8a4b1f"),
                7: _rgb("8a4b1f"), 8: _rgb("b3271e"), 9: _rgb("a67c00"),
                10: _rgb("c96a1e"), 11: _rgb("2b5ea7"),
                12: _rgb("b3271e"), 13: _rgb("c96a1e")}


def _panel(cv, x, y, w, h, st, img_h, head_size, head_lead, sum_size,
           sum_lead, place_size, sum_max=2):
    _box(cv, x, y, w, h)
    cv.rect(x + 1, y + 1, w - 2, img_h, PAPER2)
    sc = Scene(cv, x + 1, y + 1, w - 2, img_h)
    SCENES[st["scene"]](sc)
    _badge(cv, x + 13, y + 13, st["num"])
    sw = text_width(st["stat"], 9.0, "sans") + 10
    cv.rect(x + w - sw - 4, y + 5, sw, 15, _rgb("1a1a1a"))
    draw_text(cv, x + w - sw + 1, y + 8, st["stat"], 9.0, "sans", WHITE)
    py = y + img_h + 5
    place = st["place"] + " \u00b7 " + st["field"]
    draw_text(cv, x + 6, py, place, place_size, "sans",
              PLACE_COLORS[st["num"]])
    hy = py + place_size + 5
    end = draw_wrapped(cv, x + 6, hy, st["headline"], head_size, "serif",
                       INK, w - 12, head_lead, max_lines=2)
    sy = end + 2
    send = draw_wrapped(cv, x + 6, sy, st["summary"], sum_size, "sans",
                        _rgb("3a352c"), w - 12, sum_lead, max_lines=sum_max)
    return send


def _hero(cv, x, y, w, h, st):
    send = _panel(cv, x, y, w, h, st, 70, 15.0, 17.0, 8.5, 10.5, 9.0)
    wy = send + 3
    _labeled(cv, x + 6, wy, "WHY IT MATTERS", st["why"], 8.0, w - 12,
             10.0, 1, RED)
    by = y + h - 12
    draw_text(cv, x + 6, by, st["source"], 8.0, "sans", GREY)
    _tag(cv, x + w - 6, by - 3, st["tag"], 8.0)


def _medium(cv, x, y, w, h, st):
    _panel(cv, x, y, w, h, st, 62, 12.0, 14.0, 8.0, 10.0, 8.5, sum_max=3)
    by = y + h - 12
    draw_text(cv, x + 6, by, st["source"], 8.0, "sans", GREY)
    _tag(cv, x + w - 6, by - 3, st["tag"], 8.0)


def _numbers(cv, x, y, w, h):
    cv.rect(x, y, w, h, NAVY)
    draw_text(cv, x + 8, y + 7, "THE DAY IN NUMBERS", 12.0, "sans", WHITE)
    cv.hline(x + 8, y + 24, w - 16, _rgb("5a6a8a"), 1.0)
    iy = y + 27
    for big, lab in NUMBERS:
        draw_text(cv, x + 8, iy, big, 15.0, "serif", WHITE)
        draw_wrapped(cv, x + 8, iy + 14, lab, 8.0, "sans",
                     _rgb("c8d2e4"), w - 16, 10.0, max_lines=1)
        iy += 24
    if iy > y + h + 1:
        raise ValueError("numbers sidebar overflow")


def _chips(cv, x, y, w):
    total = 0.0
    parts = []
    for label, n in CHIPS:
        s = "%s %d" % (label, n)
        tw = text_width(s, 11.0, "sans") + 16
        parts.append((s, tw))
        total += tw
    gap = (w - total) / (len(parts) - 1)
    cx = x
    for (s, tw), (label, _n) in zip(parts, CHIPS):
        cv.rect(cx, y, tw, 20, REGION_COLORS[label])
        draw_text(cv, cx + 8, y + 4.5, s, 11.0, "sans", WHITE)
        cx += tw + gap


def _map(cv, x, y, w, h):
    cv.rect(x, y, w, h, _rgb("dce9f2"))
    _box(cv, x, y, w, h)
    # continents, in map-local 0..100 by 0..52 space
    def mx(u):
        return x + 6 + u / 100.0 * (w - 12)

    def my(v):
        return y + 4 + v / 52.0 * (h - 8)

    def land(pts):
        cv.poly([(mx(u), my(v)) for (u, v) in pts], _rgb("b9c9a4"))

    land([(1, 4), (6, 2), (17, 2), (24, 4), (31, 8), (32, 11), (28, 13),
          (25, 20), (22, 22), (23, 24), (25, 27), (20, 23), (16, 19),
          (13, 14), (12, 10), (8, 6)])                          # N America
    land([(26, 26), (33, 28), (37, 33), (34, 41), (31, 45), (28, 50),
          (27, 48), (27, 38), (26, 35), (25, 30)])               # S America
    land([(44, 13), (45, 16), (49, 15), (52, 14), (54, 15), (57, 13),
          (58, 9), (57, 5), (53, 2), (49, 5), (47, 9), (45, 11)])
                                                                 # Europe
    land([(46, 16), (48, 15), (50, 15), (56, 18), (58, 21), (61, 26),
          (58, 32), (56, 40), (53, 44), (51, 37), (43, 24), (44, 18)])
                                                                 # Africa
    land([(55, 17), (58, 14), (60, 13), (64, 6), (67, 1), (92, 2),
          (95, 7), (90, 11), (84, 14), (81, 14), (81, 20), (77, 25),
          (76, 29), (70, 27), (66, 21), (64, 21), (60, 24), (59, 19)])
                                                                 # Asia
    land([(79, 39), (84, 35), (88, 38), (90, 41), (89, 45), (86, 45),
          (79, 44), (79, 40)])                                   # Australia
    land([(81.8, 19.3), (83.2, 19.3), (83.2, 21.3), (81.8, 21.3)])
                                                                 # Taiwan
    land([(53, 16.5), (55.5, 16.5), (55.5, 17.8), (53, 17.8)])
                                                                 # Crete
    land([(32, 48.8), (34, 48.8), (34, 50.3), (32, 50.3)])
                                                                 # Falklands
    for (num, _name, u, v) in MAP_PINS:
        px = mx(u)
        py = my(v)
        cv.circle(px, py, 6.5, RED)
        s = str(num)
        draw_text_center(cv, px, py - 3.5, s, 8.0, "sans", WHITE)


def build():
    cv = Canvas(W, H, SS)
    cv.fill(PAPER)
    mx = 10
    cw = W - 20

    # top strip
    cv.rect(mx, 8, cw, 20, NAVY)
    draw_text(cv, mx + 8, 12, "THE WORLD IN ONE DAY", 11.0, "sans", WHITE)
    right = ("44 STORIES \u00b7 10 REGIONS \u00b7 13 DRAWN SCENES \u00b7 "
             "18 SOURCES \u2014 EVERY ONE FROM SATURDAY 28 NOVEMBER 2026")
    draw_text_right(cv, mx + cw - 8, 12, right, 11.0, "sans", WHITE)

    # masthead
    size = 66.0
    while text_width("Saturday 28 November 2026", size, "serif") > cw:
        size -= 1.0
    draw_text_center(cv, W / 2.0, 32, "Saturday 28 November 2026", size,
                     "serif", INK)
    draw_text_center(cv, W / 2.0, 100,
                     "A blast beside an Afghan school kills 10 \u00b7 "
                     "Taiwan and Victoria vote \u00b7 Black Friday takings "
                     "hit a record $13.1bn",
                     16.5, "serif", RED, slant=0.16)

    # region chips
    _chips(cv, mx, 122, cw)

    # UTC strip
    cv.rect(mx, 146, cw, 20, NAVY)
    draw_text(cv, mx + 8, 151, "SATURDAY IN UTC \u2014 " + UTC_STRIP, 8.5,
              "sans", WHITE)

    # heroes + numbers sidebar
    hy, hh = 170, 174
    hw = 256
    for i, st in enumerate(HEROES):
        _hero(cv, mx + i * (hw + 6), hy, hw, hh, st)
    _numbers(cv, mx + 3 * (hw + 6), hy, 218, hh)

    # medium rows
    mw = 196
    for r in range(2):
        for c in range(5):
            st = MEDIUMS[r * 5 + c]
            _medium(cv, mx + c * (mw + 6), 348 + r * 164, mw, 160, st)

    # also section
    ay = 698
    draw_text(cv, mx, 678,
              "ALSO ON SATURDAY 28 NOVEMBER \u2014 31 MORE STORIES, "
              "BY REGION", 14.0, "serif", INK)
    cv.hline(mx, ay - 2, cw, INK, 1.0)
    cols = [ALSO[0:11], ALSO[11:21], ALSO[21:31]]
    colx = [mx, mx + 340, mx + 680]
    for ci, items in enumerate(cols):
        yy = ay + 4
        for num, text in items:
            tag = str(num) + " "
            tw = text_width(tag, 8.0, "sans")
            draw_text(cv, colx[ci], yy, tag, 8.0, "sans", RED)
            if text_width(text, 8.0, "sans") > 324 - tw:
                raise ValueError("also line too wide: %r" % text)
            draw_text(cv, colx[ci] + tw, yy, text, 8.0, "sans", INK)
            yy += 13.5
        if yy > 852:
            raise ValueError("also column overflow")

    # bottom band: map left, still-to-come / date check / how sure right
    by = 852
    draw_text(cv, mx, by, "WHERE IT HAPPENED", 12.0, "serif", INK)
    draw_text(cv, mx + 150, by + 2, "pins = pictured stories", 8.0, "sans",
              GREY)
    _map(cv, mx, by + 16, 470, 108)
    ly = by + 130
    legend = ("1 Asadabad \u00b7 2 Taipei \u00b7 3 Melbourne \u00b7 4 Magway "
              "\u00b7 5 Kyiv \u00b7 6 Gaza City \u00b7 7 Riyadh \u00b7 "
              "8 New York \u00b7 9 Entebbe \u00b7 10 Falklands \u00b7 "
              "11 Crete \u00b7 12 New York \u00b7 13 Peru")
    draw_wrapped(cv, mx, ly, legend, 8.0, "sans", _rgb("3a352c"), 470,
                 10.0, max_lines=2)

    rx = 496
    rw = W - 10 - rx
    draw_text(cv, rx, by, "STILL TO COME (UTC)", 11.0, "sans", RED)
    draw_wrapped(cv, rx, by + 15, STILL_TO_COME, 8.5, "sans", INK, rw,
                 11.0, max_lines=2)
    dy = by + 44
    cv.rect(rx, dy - 4, rw, 58, _rgb("fbe9e4"))
    cv.hline(rx, dy - 4, rw, RED, 1.0)
    cv.hline(rx, dy + 53, rw, RED, 1.0)
    cv.vline(rx, dy - 4, 58, RED, 1.0)
    cv.vline(rx + rw - 1, dy - 4, 58, RED, 1.0)
    draw_text(cv, rx + 4, dy, "DATE CHECK \u2014 NOT ON THIS PAGE", 11.0,
              "sans", RED)
    draw_wrapped(cv, rx + 4, dy + 15, DATE_CHECK, 8.0, "sans", INK, rw - 8,
                 10.0, max_lines=3)
    fy = by + 112
    draw_wrapped(cv, rx, fy, HOW_SURE, 7.5, "sans", _rgb("3a352c"), rw,
                 9.5, max_lines=3)
    cv.hline(mx, H - 8, cw, INK, 1.0)
    return cv


def main():
    outdir = "/output"
    os.makedirs(outdir, exist_ok=True)
    cv = build()
    pixels = cv.downsample()
    path = os.path.join(outdir, "entry.png")
    nbytes = write_png(path, pixels, W, H)
    if nbytes > 1048576:
        raise ValueError("entry.png too large: %d bytes" % nbytes)
    print("wrote %s %dx%d %d bytes" % (path, W, H, nbytes))


if __name__ == "__main__":
    main()
