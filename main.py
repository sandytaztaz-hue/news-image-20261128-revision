#!/usr/bin/env python3
# News broadsheet for Saturday 28 November 2026.
# Draws the whole page with the Python standard library only and writes
# it to the output directory as entry.png. No network, no files read.
import os
import struct
import zlib

W = 1024
H = 1024


def C(h):
    return (int(h[1:3], 16), int(h[3:5], 16), int(h[5:7], 16))


CREAM = C("#f8f3e6")
PAPER = C("#fdfaf1")
INK = C("#1c1a16")
SOFTINK = C("#3d3a33")
NAVY = C("#14264e")
NAVY2 = C("#1e3a6e")
RED = C("#b31b1b")
RED2 = C("#d42a2a")
GOLD = C("#b8860b")
LINE = C("#8a8378")
FAINT = C("#d8d0bd")
WHITE = C("#ffffff")
BLACK = C("#111111")
SKY = C("#bcd8ea")
SKYDEEP = C("#7fb0d8")
SEA = C("#a9cbe4")
GRASS = C("#8fae6b")
GROUND = C("#d9c9a3")

REG = {
    "EUROPE": C("#2b5fc7"),
    "MIDDLE EAST": C("#c2410c"),
    "LATIN AM.": C("#1d7a3d"),
    "N. AMERICA": C("#6d28d9"),
    "E. ASIA": C("#0f766e"),
    "AFRICA": C("#a16207"),
    "SE ASIA": C("#be185d"),
    "OCEANIA": C("#0e7490"),
    "S. ASIA": C("#b91c1c"),
    "WORLD": C("#475569"),
    "AMERICA": C("#6d28d9"),
}

TAGCOL = {
    "REPORTED": C("#b31b1b"),
    "CONFIRMED": C("#1d7a3d"),
    "CLAIM": C("#b45309"),
    "OFFICIAL": C("#2b5fc7"),
}


class Canvas:
    def __init__(self, w, h, bg):
        self.w = w
        self.h = h
        self.px = bytearray(w * h * 3)
        self.fill(0, 0, w, h, bg)

    def set(self, x, y, col):
        if 0 <= x < self.w and 0 <= y < self.h:
            i = (y * self.w + x) * 3
            self.px[i] = col[0]
            self.px[i + 1] = col[1]
            self.px[i + 2] = col[2]

    def fill(self, x, y, w, h, col):
        x0 = max(0, x)
        y0 = max(0, y)
        x1 = min(self.w, x + w)
        y1 = min(self.h, y + h)
        if x1 <= x0 or y1 <= y0:
            return
        r, g, b = col
        for yy in range(y0, y1):
            base = (yy * self.w + x0) * 3
            for xx in range(x0, x1):
                i = base + (xx - x0) * 3
                self.px[i] = r
                self.px[i + 1] = g
                self.px[i + 2] = b

    def vgrad(self, x, y, w, h, top, bot):
        for yy in range(h):
            t = yy / max(1, h - 1)
            col = (
                int(top[0] + (bot[0] - top[0]) * t),
                int(top[1] + (bot[1] - top[1]) * t),
                int(top[2] + (bot[2] - top[2]) * t),
            )
            self.fill(x, y + yy, w, 1, col)

    def hline(self, x, y, w, col, th=1):
        self.fill(x, y, w, th, col)

    def vline(self, x, y, h, col, th=1):
        self.fill(x, y, th, h, col)

    def rect(self, x, y, w, h, col, border=None):
        self.fill(x, y, w, h, col)
        if border is not None:
            self.hline(x, y, w, border)
            self.hline(x, y + h - 1, w, border)
            self.vline(x, y, h, border)
            self.vline(x + w - 1, y, h, border)

    def disc(self, cx, cy, r, col):
        r = int(r)
        if r <= 0:
            self.set(cx, cy, col)
            return
        for dy in range(-r, r + 1):
            dx = int((r * r - dy * dy) ** 0.5)
            for xx in range(cx - dx, cx + dx + 1):
                self.set(xx, cy + dy, col)

    def circle(self, cx, cy, r, col):
        self.disc(cx, cy, r, col)

    def ring(self, cx, cy, r, col, th=2):
        for a in range(0, 360, 2):
            import math
            rad = a * 3.14159265 / 180.0
            self.disc(int(cx + r * math.cos(rad)), int(cy + r * math.sin(rad)), th // 2 + 1, col)

    def line(self, x0, y0, x1, y1, th, col):
        import math
        dx = x1 - x0
        dy = y1 - y0
        steps = int(max(abs(dx), abs(dy)) * 2) + 1
        if steps < 1:
            steps = 1
        rad = int(th / 2)
        for s in range(steps + 1):
            t = s / steps
            px = int(x0 + dx * t)
            py = int(y0 + dy * t)
            if rad <= 0:
                self.set(px, py, col)
            else:
                self.disc(px, py, rad, col)

    def poly(self, pts, col):
        if len(pts) < 3:
            return
        ys = [p[1] for p in pts]
        y0, y1 = max(0, min(ys)), min(self.h - 1, max(ys))
        n = len(pts)
        for yy in range(y0, y1 + 1):
            xs = []
            for i in range(n):
                x0, ya = pts[i]
                x1, yb = pts[(i + 1) % n]
                if (ya <= yy < yb) or (yb <= yy < ya):
                    if yb != ya:
                        xs.append(x0 + (yy - ya) * (x1 - x0) / (yb - ya))
            xs.sort()
            for k in range(0, len(xs) - 1, 2):
                xa = int(max(0, xs[k]))
                xb = int(min(self.w - 1, xs[k + 1]))
                for xx in range(xa, xb + 1):
                    self.set(xx, yy, col)


def shade(col, f):
    return (
        max(0, min(255, int(col[0] * f))),
        max(0, min(255, int(col[1] * f))),
        max(0, min(255, int(col[2] * f))),
    )


def blend(a, b, t):
    return (
        int(a[0] + (b[0] - a[0]) * t),
        int(a[1] + (b[1] - a[1]) * t),
        int(a[2] + (b[2] - a[2]) * t),
    )


def write_png(cv, path):
    raw = bytearray()
    stride = cv.w * 3
    for y in range(cv.h):
        raw.append(0)
        raw += cv.px[y * stride:(y + 1) * stride]
    comp = zlib.compress(bytes(raw), 6)

    def chunk(tag, data):
        out = struct.pack(">I", len(data)) + tag + data
        out += struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        return out

    ihdr = struct.pack(">IIBBBBB", cv.w, cv.h, 8, 2, 0, 0, 0)
    data = b"\x89PNG\r\n\x1a\n"
    data += chunk(b"IHDR", ihdr)
    data += chunk(b"IDAT", comp)
    data += chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(data)
    return len(data)


# ---------------------------------------------------------------- font
# A hand-built stroke serif. Grid: x 0..10, y 0..14, baseline 12,
# cap top 2, x-height top 5, descender 14. Each glyph: (width, strokes)
# where strokes is "x0,y0,x1,y1,w|x0,y0,x1,y1,w|...". Vertical stems get
# serif feet from the renderer; verticals are drawn heavier than
# horizontals, like a Times face.
GLYPHS = {}

def _g(ch, w, s):
    GLYPHS[ch] = (w, s)

_g("A", 10, "0,12 5,2 1.8|5,2 10,12 1.8|2.6,8 7.4,8 1.0")
_g("B", 9, "0,12 0,2 1.8|0,2 6,2 1.0|6,2 9,4 1.2|9,4 9,6 1.2|9,6 6,7 1.0|6,7 0,7 1.0|0,7 7,7 1.0|7,7 9,9 1.2|9,9 9,11 1.2|9,11 6,12 1.0|6,12 0,12 1.0")
_g("C", 9, "8,3 5,2 1.2|5,2 2,3 1.2|2,3 1,6 1.4|1,6 1,9 1.4|1,9 3,12 1.2|3,12 7,12 1.2|7,12 8,11 1.2")
_g("D", 10, "0,12 0,2 1.8|0,2 6,2 1.0|6,2 9,4 1.2|9,4 9,9 1.2|9,9 7,12 1.2|7,12 0,12 1.0")
_g("E", 8, "0,12 0,2 1.8|0,2 8,2 1.0|0,7 6,7 1.0|0,12 8,12 1.0")
_g("F", 8, "0,12 0,2 1.8|0,2 8,2 1.0|0,7 6,7 1.0")
_g("G", 10, "8,3 5,2 1.2|5,2 2,3 1.2|2,3 1,6 1.4|1,6 1,9 1.4|1,9 3,12 1.2|3,12 7,12 1.2|7,12 9,10 1.2|9,10 9,7 1.2|9,7 5,7 1.0")
_g("H", 10, "0,12 0,2 1.8|10,12 10,2 1.8|0,7 10,7 1.0")
_g("I", 5, "2,12 2,2 1.8|0,2 4,2 1.0|0,12 4,12 1.0")
_g("J", 7, "5,2 7,2 1.0|7,2 7,11 1.6|7,11 5,12 1.2|5,12 2,12 1.2|2,12 1,10 1.2")
_g("K", 9, "0,12 0,2 1.8|9,2 1,7 1.4|3,6 9,12 1.4")
_g("L", 8, "0,12 0,2 1.8|0,12 8,12 1.0")
_g("M", 12, "0,12 0,2 1.8|0,2 6,8 1.4|6,8 12,2 1.4|12,2 12,12 1.8")
_g("N", 10, "0,12 0,2 1.8|0,2 10,12 1.4|10,12 10,2 1.8")
_g("O", 10, "3,2 7,2 1.2|7,2 9,4 1.4|9,4 9,9 1.4|9,9 7,12 1.2|7,12 3,12 1.2|3,12 1,10 1.4|1,10 1,5 1.4|1,5 3,2 1.2")
_g("P", 9, "0,12 0,2 1.8|0,2 6,2 1.0|6,2 9,4 1.2|9,4 9,6 1.2|9,6 6,7 1.0|6,7 0,7 1.0")
_g("Q", 10, "3,2 7,2 1.2|7,2 9,4 1.4|9,4 9,9 1.4|9,9 7,12 1.2|7,12 3,12 1.2|3,12 1,10 1.4|1,10 1,5 1.4|1,5 3,2 1.2|6,9 10,13 1.2")
_g("R", 9, "0,12 0,2 1.8|0,2 6,2 1.0|6,2 9,4 1.2|9,4 9,6 1.2|9,6 6,7 1.0|6,7 0,7 1.0|5,7 9,12 1.4")
_g("S", 9, "8,3 5,2 1.2|5,2 2,3 1.2|2,3 1,5 1.4|1,5 3,7 1.2|3,7 8,7 1.0|8,7 9,9 1.4|9,9 8,11 1.2|8,11 5,12 1.2|5,12 2,12 1.2")
_g("T", 9, "4,12 4,2 1.8|0,2 9,2 1.0")
_g("U", 10, "0,2 0,10 1.8|0,10 2,12 1.2|2,12 8,12 1.2|8,12 10,10 1.2|10,10 10,2 1.8")
_g("V", 10, "0,2 5,12 1.6|5,12 10,2 1.6")
_g("W", 13, "0,2 3,12 1.6|3,12 6,5 1.4|6,5 9,12 1.4|9,12 13,2 1.6")
_g("X", 10, "0,2 10,12 1.5|10,2 0,12 1.5")
_g("Y", 10, "0,2 5,7 1.5|10,2 5,7 1.5|5,7 5,12 1.8")
_g("Z", 9, "0,2 9,2 1.0|9,2 0,12 1.4|0,12 9,12 1.0")
_g("0", 10, "3,2 7,2 1.2|7,2 9,4 1.4|9,4 9,9 1.4|9,9 7,12 1.2|7,12 3,12 1.2|3,12 1,10 1.4|1,10 1,5 1.4|1,5 3,2 1.2")
_g("1", 6, "3,12 3,2 1.8|1,5 3,2 1.2|1,12 5,12 1.0")
_g("2", 9, "1,4 3,2 1.2|3,2 7,2 1.2|7,2 9,4 1.2|9,4 9,6 1.2|9,6 1,12 1.4|1,12 9,12 1.0")
_g("3", 9, "1,3 4,2 1.2|4,2 7,2 1.2|7,2 9,4 1.2|9,4 8,6 1.2|8,6 6,7 1.0|6,7 9,8 1.2|9,8 9,10 1.2|9,10 7,12 1.2|7,12 3,12 1.2")
_g("4", 9, "7,2 7,12 1.8|1,9 8,9 1.0|1,9 7,2 1.4")
_g("5", 9, "9,2 1,2 1.0|1,2 1,6 1.6|1,6 7,6 1.0|7,6 9,8 1.2|9,8 9,11 1.2|9,11 6,12 1.2|6,12 2,12 1.2")
_g("6", 9, "8,3 5,2 1.2|5,2 2,4 1.2|2,4 1,7 1.4|1,7 1,10 1.4|1,10 3,12 1.2|3,12 7,12 1.2|7,12 9,10 1.2|9,10 9,8 1.2|9,8 6,7 1.0|6,7 2,7 1.0")
_g("7", 9, "1,2 9,2 1.0|9,2 3,12 1.4")
_g("8", 9, "3,3 5,2 1.2|5,2 7,3 1.2|7,3 8,5 1.2|8,5 6,7 1.0|6,7 8,9 1.2|8,9 8,11 1.2|8,11 5,12 1.2|5,12 3,12 1.2|3,12 1,10 1.2|1,10 1,8 1.2|1,8 3,7 1.0|3,7 1,5 1.2|1,5 2,3 1.2")
_g("9", 9, "2,11 5,12 1.2|5,12 8,10 1.2|8,10 9,7 1.4|9,7 9,4 1.4|9,4 7,2 1.2|7,2 3,2 1.2|3,2 1,4 1.2|1,4 1,6 1.2|1,6 4,7 1.0|4,7 8,7 1.0")

_g("a", 9, "2,6 4,5 1.2|4,5 7,5 1.2|7,5 9,7 1.2|9,7 9,12 1.4|9,12 6,12 1.2|6,12 1,12 1.2|1,12 1,9 1.4|1,9 2,6 1.2|1,9 8,9 1.0")
_g("b", 9, "1,12 1,2 1.8|1,9 4,5 1.2|4,5 7,5 1.2|7,5 9,7 1.2|9,7 9,10 1.2|9,10 7,12 1.2|7,12 4,12 1.2|4,12 1,12 1.2")
_g("c", 8, "7,6 5,5 1.2|5,5 2,6 1.2|2,6 1,9 1.4|1,9 3,12 1.2|3,12 7,12 1.2")
_g("d", 9, "8,12 8,2 1.8|8,9 5,5 1.2|5,5 2,5 1.2|2,5 1,7 1.2|1,7 1,10 1.2|1,10 3,12 1.2|3,12 6,12 1.2|6,12 8,12 1.2")
_g("e", 9, "7,9 6,5 1.2|6,5 3,5 1.2|3,5 1,7 1.4|1,7 1,10 1.4|1,10 3,12 1.2|3,12 7,12 1.2|7,12 8,11 1.2|1,9 8,9 1.0")
_g("f", 6, "4,12 4,2 1.6|4,2 6,1 1.2|6,1 7,2 1.2|1,7 6,7 1.0")
_g("g", 9, "8,12 8,5 1.6|8,9 5,5 1.2|5,5 2,5 1.2|2,5 1,7 1.2|1,7 1,10 1.2|1,10 3,12 1.2|3,12 6,12 1.2|6,12 8,12 1.2|8,12 8,14 1.4|8,14 5,14 1.2|5,14 2,14 1.2")
_g("h", 9, "1,12 1,2 1.8|1,9 1,7 1.4|1,7 4,5 1.2|4,5 7,5 1.2|7,5 8,7 1.2|8,7 8,12 1.6")
_g("i", 4, "2,12 2,5 1.8|1,2 3,2 1.6")
_g("j", 5, "3,12 3,5 1.8|3,12 3,14 1.4|3,14 1,14 1.2|2,2 4,2 1.6")
_g("k", 9, "1,12 1,2 1.8|8,5 2,8 1.4|3,7 8,12 1.4")
_g("l", 4, "2,12 2,2 1.8")
_g("m", 13, "1,12 1,5 1.8|1,8 3,5 1.2|3,5 5,5 1.2|5,5 7,7 1.2|7,7 7,12 1.6|7,8 9,5 1.2|9,5 11,5 1.2|11,5 12,7 1.2|12,7 12,12 1.6")
_g("n", 9, "1,12 1,5 1.8|1,8 3,5 1.2|3,5 6,5 1.2|6,5 8,7 1.2|8,7 8,12 1.6")
_g("o", 9, "3,5 6,5 1.2|6,5 8,7 1.2|8,7 8,10 1.2|8,10 6,12 1.2|6,12 3,12 1.2|3,12 1,10 1.2|1,10 1,7 1.2|1,7 3,5 1.2")
_g("p", 9, "1,14 1,5 1.8|1,9 4,5 1.2|4,5 7,5 1.2|7,5 9,7 1.2|9,7 9,10 1.2|9,10 7,12 1.2|7,12 4,12 1.2|4,12 1,12 1.2")
_g("q", 9, "8,14 8,5 1.8|8,9 5,5 1.2|5,5 2,5 1.2|2,5 1,7 1.2|1,7 1,10 1.2|1,10 3,12 1.2|3,12 6,12 1.2|6,12 8,12 1.2")
_g("r", 7, "1,12 1,5 1.8|1,8 3,5 1.2|3,5 6,5 1.2|6,5 7,6 1.2")
_g("s", 8, "7,6 5,5 1.2|5,5 2,6 1.2|2,6 1,8 1.2|1,8 3,9 1.0|3,9 7,9 1.0|7,9 8,11 1.2|8,11 6,12 1.2|6,12 3,12 1.2")
_g("t", 6, "3,12 3,2 1.6|1,7 5,7 1.0|3,12 5,12 1.2")
_g("u", 9, "1,5 1,10 1.6|1,10 3,12 1.2|3,12 6,12 1.2|6,12 8,10 1.2|8,10 8,5 1.6")
_g("v", 9, "1,5 4,12 1.4|4,12 8,5 1.4")
_g("w", 13, "1,5 3,12 1.4|3,12 6,7 1.2|6,7 9,12 1.4|9,12 12,5 1.4")
_g("x", 9, "1,5 8,12 1.4|8,5 1,12 1.4")
_g("y", 9, "1,5 4,12 1.4|4,12 8,5 1.4|4,12 4,14 1.4|4,14 2,14 1.2")
_g("z", 8, "1,5 8,5 1.0|8,5 1,12 1.4|1,12 8,12 1.0")
_g(".", 4, "1,11 3,11 1.8|1,12 3,12 1.8")
_g(",", 4, "1,11 3,11 1.8|2,12 1,14 1.2")
_g(":", 4, "1,6 3,6 1.8|1,11 3,11 1.8")
_g(";", 4, "1,6 3,6 1.8|1,11 3,11 1.8|2,12 1,14 1.2")
_g("'", 4, "2,2 3,5 1.4")
_g("\u2019", 4, "2,2 3,5 1.4")
_g('"', 7, "1,2 2,5 1.4|4,2 5,5 1.4")
_g("\u201c", 7, "1,2 2,5 1.4|4,2 5,5 1.4")
_g("\u201d", 7, "1,2 2,5 1.4|4,2 5,5 1.4")
_g("!", 4, "2,2 2,9 1.8|1,11 3,11 1.8")
_g("?", 8, "2,5 4,2 1.2|4,2 7,3 1.2|7,3 7,5 1.2|7,5 5,7 1.2|5,7 4,8 1.2|4,8 4,9 1.4|3,11 5,11 1.8")
_g("(", 5, "4,2 2,4 1.2|2,4 1,7 1.4|1,7 2,10 1.4|2,10 4,12 1.2")
_g(")", 5, "1,2 3,4 1.2|3,4 4,7 1.4|4,7 3,10 1.4|3,10 1,12 1.2")
_g("-", 8, "1,7 7,7 1.0")
_g("\u2013", 10, "1,7 9,7 1.0")
_g("\u2014", 10, "0,7 10,7 1.2")
_g("\u00b7", 4, "1,6 3,6 1.8|1,7 3,7 1.8")
_g("/", 8, "7,2 1,12 1.2")
_g("%", 11, "1,3 3,3 1.6|8,10 10,10 1.6|9,2 2,12 1.2")
_g("$", 9, "8,3 5,2 1.2|5,2 2,3 1.2|2,3 1,5 1.2|1,5 3,7 1.0|3,7 8,7 1.0|8,7 9,9 1.2|9,9 8,11 1.2|8,11 5,12 1.2|5,12 2,12 1.2|4,1 4,13 1.0")
_g("&", 10, "8,3 5,2 1.2|5,2 2,4 1.2|2,4 2,7 1.2|2,7 5,9 1.2|5,9 9,12 1.4|9,12 9,10 1.2|9,10 4,6 1.2|4,6 1,9 1.2|1,9 1,11 1.2|1,11 3,12 1.2")
_g("+", 9, "4,3 4,11 1.2|1,7 8,7 1.2")
_g("=", 9, "1,5 8,5 1.0|1,9 8,9 1.0")
_g("*", 8, "4,2 4,12 1.0|1,4 7,10 1.0|7,4 1,10 1.0")
_g("_", 9, "0,13 9,13 1.0")
_g("#", 10, "3,2 2,12 1.0|7,2 6,12 1.0|1,5 9,5 1.0|0,9 8,9 1.0")
_g("@", 11, "8,4 6,2 1.2|6,2 3,3 1.2|3,3 2,6 1.2|2,6 2,10 1.2|2,10 4,12 1.2|4,12 8,12 1.2|8,12 9,10 1.2|9,10 9,7 1.2|9,7 7,7 1.0|7,7 7,10 1.0|7,10 5,10 1.0")
_g("~", 9, "1,8 3,6 1.2|3,6 5,8 1.2|5,8 7,6 1.2|7,6 8,8 1.2")
_g("<", 8, "7,2 2,7 1.2|2,7 7,12 1.2")
_g(">", 8, "2,2 7,7 1.2|7,7 2,12 1.2")
_g("[", 5, "4,2 1,2 1.0|1,2 1,12 1.4|1,12 4,12 1.0")
_g("]", 5, "1,2 4,2 1.0|4,2 4,12 1.4|4,12 1,12 1.0")
_g(" ", 4, "")
_g("\u00e1", 9, "2,6 4,5 1.2|4,5 7,5 1.2|7,5 9,7 1.2|9,7 9,12 1.4|9,12 6,12 1.2|6,12 1,12 1.2|1,12 1,9 1.4|1,9 2,6 1.2|1,9 8,9 1.0|6,1 8,0 1.0")
_g("\u00ed", 4, "2,12 2,5 1.8|1,2 3,2 1.6|2,1 4,0 1.0")
_g("\u00f3", 9, "3,5 6,5 1.2|6,5 8,7 1.2|8,7 8,10 1.2|8,10 6,12 1.2|6,12 3,12 1.2|3,12 1,10 1.2|1,10 1,7 1.2|1,7 3,5 1.2|6,1 8,0 1.0")
_g("\u00e9", 9, "7,9 6,5 1.2|6,5 3,5 1.2|3,5 1,7 1.4|1,7 1,10 1.4|1,10 3,12 1.2|3,12 7,12 1.2|7,12 8,11 1.2|1,9 8,9 1.0|6,1 8,0 1.0")

# Parsed strokes: char -> (advance_units, [(x0,y0,x1,y1,w), ...])
PARSED = {}
for _ch, (_w, _s) in GLYPHS.items():
    _segs = []
    if _s:
        for _part in _s.split("|"):
            _a = _part.replace(",", " ").split()
            _segs.append((float(_a[0]), float(_a[1]), float(_a[2]), float(_a[3]), float(_a[4])))
    PARSED[_ch] = (_w, _segs)
del _g


def text_width(s, size, bold=False):
    sc = size / 14.0
    total = 0.0
    for ch in s:
        w, _ = PARSED.get(ch, PARSED.get("?", (8, [])))
        total += w * sc * 0.92 + size * 0.055
    return total - (size * 0.055 if s else 0.0)


def fit_size(s, size, max_w, bold=False, floor=8.0):
    while size > floor and text_width(s, size, bold) > max_w:
        size -= 0.5
    return size


def draw_text(cv, x, ytop, s, size, col, bold=False, align="l"):
    sc = size / 14.0
    wtot = text_width(s, size, bold)
    if align == "c":
        x = x - wtot / 2.0
    elif align == "r":
        x = x - wtot
    cx = x
    bm = 1.45 if bold else 1.0
    for ch in s:
        w, segs = PARSED.get(ch, PARSED.get("?", (8, [])))
        for (x0, y0, x1, y1, wdt) in segs:
            px0 = cx + x0 * sc * 0.92
            py0 = ytop + y0 * sc
            px1 = cx + x1 * sc * 0.92
            py1 = ytop + y1 * sc
            th = max(1.0, wdt * sc * bm)
            cv.line(int(round(px0)), int(round(py0)), int(round(px1)), int(round(py1)), th, col)
            if bold:
                cv.line(int(round(px0)) + 1, int(round(py0)), int(round(px1)) + 1, int(round(py1)), th * 0.7, col)
            # serif feet on tall vertical stems
            if abs(x0 - x1) < 0.01 and abs(y1 - y0) >= 6:
                for yy in (y0, y1):
                    if yy in (2.0, 12.0):
                        sy = ytop + yy * sc
                        cv.line(int(round(cx + (x0 - 1.7) * sc * 0.92)), int(round(sy)),
                                int(round(cx + (x0 + 1.7) * sc * 0.92)), int(round(sy)),
                                max(1.0, wdt * sc * 0.55 * bm), col)
        cx += w * sc * 0.92 + size * 0.055
    return wtot


def wrap_text(s, size, max_w, bold=False):
    words = s.split(" ")
    lines = []
    cur = ""
    for wd in words:
        trial = (cur + " " + wd).strip()
        if text_width(trial, size, bold) <= max_w or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = wd
    if cur:
        lines.append(cur)
    return lines


def draw_para(cv, x, ytop, s, size, max_w, col, bold=False, leading=None):
    if leading is None:
        leading = size + 2.5
    y = ytop
    for ln in wrap_text(s, size, max_w, bold):
        draw_text(cv, x, y, ln, size, col, bold)
        y += leading
    return y


# ---------------------------------------------------------------- scenes
def sky(cv, x, y, w, h, top, bot):
    cv.vgrad(x, y, w, h, top, bot)


def ground(cv, x, y, w, h, top, bot):
    cv.vgrad(x, y, w, h, top, bot)


def shadow(cv, x, y, w, h=5):
    cv.fill(x, y, w, h, C("#000000"))


def building3d(cv, x, yb, w, h, d, front, side, top, roof=None):
    # soft shadow under the volume
    cv.fill(x + 2, yb - 1, w + d, 4, shade(GROUND, 0.55))
    # side face (right, darker)
    cv.poly([(x + w, yb - h), (x + w + d, yb - h - d // 2),
             (x + w + d, yb - d // 2), (x + w, yb)], side)
    # top face (lighter)
    cv.poly([(x, yb - h), (x + d, yb - h - d // 2),
             (x + w + d, yb - h - d // 2), (x + w, yb - h)], top)
    # front face
    cv.fill(x, yb - h, w, h, front)
    # white highlight on the top front edge
    cv.hline(x, yb - h, w, WHITE, 1)
    if roof is not None:
        cv.fill(x - 3, yb - h - 5, w + 6, 5, roof)
        cv.poly([(x + w + 3, yb - h - 5), (x + w + 3 + d, yb - h - 5 - d // 2),
                 (x + w + 3 + d, yb - h - d // 2), (x + w + 3, yb - h)], shade(roof, 0.6))
        cv.poly([(x - 3, yb - h - 5), (x - 3 + d, yb - h - 5 - d // 2),
                 (x + w + 3 + d, yb - h - 5 - d // 2), (x + w + 3, yb - h - 5)],
                shade(roof, 1.25))


def windows(cv, x, y, cols, rows, cw, ch, gap, col):
    for r in range(rows):
        for c in range(cols):
            cv.fill(x + c * (cw + gap), y + r * (ch + gap), cw, ch, col)


def tree(cv, x, yb, s, trunk=C("#7a5230"), leaf=C("#2f7a3d")):
    cv.fill(x, yb - int(6 * s), max(2, int(2 * s)), int(6 * s), trunk)
    cv.circle(x + int(1 * s), yb - int(9 * s), int(4 * s), leaf)
    cv.circle(x + int(4 * s), yb - int(7 * s), int(3 * s), shade(leaf, 1.25))


def person(cv, x, yb, s, col):
    cv.circle(x, yb - int(8 * s), max(1, int(2 * s)), C("#e8b98a"))
    cv.fill(x - int(2 * s), yb - int(6 * s), int(4 * s), int(6 * s), col)


def cloud(cv, x, y, w, col=WHITE):
    cv.circle(x, y, w // 4, col)
    cv.circle(x + w // 3, y - 2, w // 3, col)
    cv.circle(x + 2 * w // 3, y, w // 4, col)
    cv.fill(x, y, w, w // 4, col)


def smoke(cv, x, y, r):
    cv.circle(x, y, r, C("#cfc8bb"))
    cv.circle(x + r // 2, y - r, int(r * 0.8), C("#b9b2a4"))
    cv.circle(x - r // 2, y - int(r * 1.6), int(r * 0.7), C("#9d968a"))


def burst(cv, cx, cy, r, col):
    for k in range(8):
        import math
        a = k * 3.14159265 / 4.0
        cv.line(cx, cy, int(cx + r * math.cos(a)), int(cy + r * math.sin(a)), 3, col)
    cv.circle(cx, cy, max(2, r // 3), WHITE)


def scene_kunar(cv, x, y, w, h):
    sky(cv, x, y, w, h, C("#a8c8e8"), C("#f2e3c2"))
    cv.poly([(x, y + h - 18), (x + w // 3, y + 22), (x + 2 * w // 3, y + h - 18)], C("#9aa78f"))
    cv.poly([(x + w // 2, y + h - 18), (x + 5 * w // 6, y + 30), (x + w, y + h - 18)], C("#8a9782"))
    ground(cv, x, y + h - 18, w, 18, C("#cbb98d"), C("#a8935f"))
    building3d(cv, x + 12, y + h - 18, 62, 34, 10, WHITE, C("#c9c2b2"), C("#f4efe2"), roof=C("#b31b1b"))
    cv.fill(x + 22, y + h - 40, 8, 12, C("#2b5fc7"))
    cv.fill(x + 38, y + h - 40, 8, 12, C("#2b5fc7"))
    building3d(cv, x + 92, y + h - 18, 30, 18, 8, C("#a97e4f"), C("#7d5a33"), C("#c9a06b"))
    smoke(cv, x + 108, y + 26, 7)
    person(cv, x + 26, y + h - 18, 1.0, C("#b31b1b"))
    person(cv, x + 60, y + h - 18, 1.0, C("#2b5fc7"))
    tree(cv, x + w - 22, y + h - 18, 1.2)


def scene_taipei(cv, x, y, w, h):
    sky(cv, x, y, w, h, C("#5f8fc4"), C("#f6d9a8"))
    cv.circle(x + w - 26, y + 16, 9, C("#fff2c0"))
    ground(cv, x, y + h - 16, w, 16, C("#7d8a99"), C("#4d5a68"))
    building3d(cv, x + 8, y + h - 16, 26, 42, 8, C("#3a5a7d"), C("#22364e"), C("#6d93b8"))
    building3d(cv, x + 46, y + h - 16, 34, 66, 10, C("#2f6db3"), C("#1c4470"), C("#7fb0d8"))
    building3d(cv, x + 92, y + h - 16, 26, 50, 8, C("#4a7a9e"), C("#2c4a63"), C("#8ab4d4"))
    building3d(cv, x + 128, y + h - 16, 30, 36, 8, C("#33506e"), C("#1e3045"), C("#5d84a8"))
    windows(cv, x + 52, y + h - 76, 3, 6, 5, 4, 4, C("#ffe9a8"))
    windows(cv, x + 14, y + h - 52, 2, 4, 5, 4, 4, C("#cfe4f7"))
    cv.poly([(x + 58, y + h - 82), (x + 63, y + h - 94), (x + 68, y + h - 82)], C("#d42a2a"))


def scene_melbourne(cv, x, y, w, h):
    sky(cv, x, y, w, h, C("#8fb8dd"), C("#f7e8c8"))
    cloud(cv, x + 12, y + 12, 34)
    cloud(cv, x + w - 52, y + 8, 30)
    ground(cv, x, y + h - 16, w, 16, C("#7fae5e"), C("#4d7a35"))
    building3d(cv, x + 26, y + h - 16, 110, 38, 10, C("#e8ddc0"), C("#b3a67f"), C("#f8f1dc"))
    cv.fill(x + 34, y + h - 44, 6, 28, C("#8a7a55"))
    cv.fill(x + 58, y + h - 44, 6, 28, C("#8a7a55"))
    cv.fill(x + 82, y + h - 44, 6, 28, C("#8a7a55"))
    cv.fill(x + 106, y + h - 44, 6, 28, C("#8a7a55"))
    cv.poly([(x + 66, y + h - 62), (x + 76, y + h - 54), (x + 86, y + h - 62)], C("#b31b1b"))
    cv.vline(x + 76, y + 14, h - 68, C("#5a4a30"), 2)
    cv.poly([(x + 76, y + 14), (x + 92, y + 19), (x + 76, y + 24)], C("#1c4d8f"))
    tree(cv, x + 8, y + h - 16, 1.3)
    tree(cv, x + w - 14, y + h - 16, 1.1)
    person(cv, x + 52, y + h - 16, 1.0, C("#1d7a3d"))
    person(cv, x + 120, y + h - 16, 1.0, C("#b31b1b"))


def scene_magway(cv, x, y, w, h):
    sky(cv, x, y, w, h, C("#e8a56b"), C("#f7d9a8"))
    cv.circle(x + w - 24, y + 14, 10, C("#fff0b8"))
    ground(cv, x, y + h - 16, w, 16, C("#b98d55"), C("#8a6535"))
    building3d(cv, x + 14, y + h - 16, 56, 30, 9, WHITE, C("#c9c2b2"), C("#f4efe2"), roof=C("#c2410c"))
    building3d(cv, x + 86, y + h - 16, 48, 36, 9, C("#e8d9a8"), C("#b3a06b"), C("#f7ecc8"), roof=C("#d4a017"))
    cv.poly([(x + 100, y + h - 52), (x + 110, y + h - 62), (x + 120, y + h - 52)], C("#d4a017"))
    smoke(cv, x + 40, y + 22, 6)
    smoke(cv, x + 110, y + 30, 5)
    tree(cv, x + w - 16, y + h - 16, 1.2)
    person(cv, x + 30, y + h - 16, 1.0, C("#7a3d1d"))


def scene_kyiv(cv, x, y, w, h):
    sky(cv, x, y, w, h, C("#0d1b33"), C("#274b73"))
    for sx, sy in [(12, 12), (40, 8), (90, 14), (130, 8), (160, 18), (60, 22), (110, 26)]:
        cv.circle(x + sx, y + sy, 1, WHITE)
    cv.circle(x + w - 24, y + 14, 8, C("#f2ead0"))
    ground(cv, x, y + h - 14, w, 14, C("#1c2a3d"), C("#0d1626"))
    building3d(cv, x + 10, y + h - 14, 30, 40, 8, C("#22344f"), C("#101c2e"), C("#3a5578"))
    building3d(cv, x + 52, y + h - 14, 26, 56, 8, C("#1a2a42"), C("#0d1626"), C("#33496b"))
    building3d(cv, x + 90, y + h - 14, 34, 46, 8, C("#22344f"), C("#101c2e"), C("#3a5578"))
    building3d(cv, x + 136, y + h - 14, 28, 34, 8, C("#1a2a42"), C("#0d1626"), C("#33496b"))
    windows(cv, x + 16, y + h - 48, 2, 4, 5, 4, 4, C("#ffd76b"))
    windows(cv, x + 58, y + h - 64, 2, 5, 5, 4, 4, C("#ffd76b"))
    windows(cv, x + 96, y + h - 54, 3, 4, 5, 4, 4, C("#ffd76b"))
    burst(cv, x + w // 2, y + 30, 14, C("#ffd23e"))
    for dx, dy in [(30, 44), (120, 38), (150, 48)]:
        cv.circle(x + dx, y + dy, 2, C("#ff5a3c"))


def scene_gaza(cv, x, y, w, h):
    sky(cv, x, y, w, h, C("#bcd0de"), C("#f2e8d2"))
    cloud(cv, x + 10, y + 10, 32)
    ground(cv, x, y + h - 16, w, 16, C("#c9b183"), C("#9a8257"))
    building3d(cv, x + 30, y + h - 16, 84, 40, 10, WHITE, C("#c9c2b2"), C("#f4efe2"))
    cv.fill(x + 62, y + h - 52, 20, 12, C("#b31b1b"))
    cv.fill(x + 68, y + h - 56, 8, 20, C("#b31b1b"))
    cv.fill(x + 40, y + h - 34, 10, 18, C("#2b5fc7"))
    cv.fill(x + 92, y + h - 34, 10, 18, C("#2b5fc7"))
    tree(cv, x + 12, y + h - 16, 1.3, leaf=C("#5d7a3a"))
    tree(cv, x + w - 16, y + h - 16, 1.1, leaf=C("#5d7a3a"))
    person(cv, x + 56, y + h - 16, 1.0, C("#333333"))
    person(cv, x + 66, y + h - 16, 1.0, C("#555555"))
    person(cv, x + 76, y + h - 16, 1.0, C("#333333"))


def scene_riyadh(cv, x, y, w, h):
    sky(cv, x, y, w, h, C("#c97b4a"), C("#f7cf9a"))
    cv.circle(x + 24, y + 14, 9, C("#fff0b8"))
    ground(cv, x, y + h - 14, w, 14, C("#8a7a5a"), C("#5d4f38"))
    building3d(cv, x + 12, y + h - 14, 26, 48, 8, C("#6b5a44"), C("#453a2c"), C("#9a8871"))
    building3d(cv, x + 48, y + h - 14, 30, 66, 9, C("#7d6a4e"), C("#4e4130"), C("#ab9878"))
    building3d(cv, x + 88, y + h - 14, 26, 54, 8, C("#6b5a44"), C("#453a2c"), C("#9a8871"))
    building3d(cv, x + 124, y + h - 14, 30, 40, 8, C("#7d6a4e"), C("#4e4130"), C("#ab9878"))
    windows(cv, x + 54, y + h - 74, 3, 6, 5, 4, 4, C("#ffe9a8"))
    cv.line(x + 20, y + 40, x + 90, y + 16, 2, WHITE)
    burst(cv, x + 96, y + 16, 12, C("#ffd23e"))
    cv.circle(x + 24, y + 38, 2, C("#ff5a3c"))


def scene_ny_shop(cv, x, y, w, h):
    sky(cv, x, y, w, h, C("#7fb0d8"), C("#f7e3b0"))
    ground(cv, x, y + h - 14, w, 14, C("#8a8378"), C("#5d574e"))
    building3d(cv, x + 8, y + h - 14, 24, 46, 7, C("#5a6a7d"), C("#35424f"), C("#8aa0b5"))
    building3d(cv, x + 128, y + h - 14, 26, 52, 7, C("#5a6a7d"), C("#35424f"), C("#8aa0b5"))
    building3d(cv, x + 44, y + h - 14, 72, 34, 9, C("#e8e0cc"), C("#b3a888"), C("#f8f1dc"))
    cv.poly([(x + 44, y + h - 48), (x + 58, y + h - 40), (x + 72, y + h - 48)], C("#b31b1b"))
    cv.poly([(x + 72, y + h - 48), (x + 86, y + h - 40), (x + 100, y + h - 48)], C("#b31b1b"))
    cv.poly([(x + 100, y + h - 48), (x + 116, y + h - 40), (x + 130, y + h - 48)], C("#b31b1b"))
    cv.fill(x + 52, y + h - 34, 16, 20, C("#2b5fc7"))
    cv.fill(x + 76, y + h - 34, 16, 20, C("#d42a2a"))
    cv.fill(x + 100, y + h - 34, 16, 20, C("#1d7a3d"))
    # rising bars
    bx = x + 44
    for i, bh in enumerate([8, 13, 18, 24]):
        cv.fill(bx + i * 18, y + 30 - bh, 12, bh, [C("#2b5fc7"), C("#1d7a3d"), C("#d4a017"), C("#b31b1b")][i])
    cv.line(x + 42, y + 30, x + 118, y + 4, 2, C("#b31b1b"))


def scene_entebbe(cv, x, y, w, h):
    sky(cv, x, y, w, h, C("#8fc4e8"), C("#e8f2d8"))
    cv.poly([(x, y + h - 20), (x + w // 4, y + 30), (x + w // 2, y + h - 20)], C("#7fae5e"))
    cv.poly([(x + w // 2, y + h - 20), (x + 3 * w // 4, y + 24), (x + w, y + h - 20)], C("#6a9a4e"))
    ground(cv, x, y + h - 20, w, 20, C("#7fae5e"), C("#4d7a35"))
    cv.fill(x, y + h - 26, w, 6, C("#5a9ac4"))
    building3d(cv, x + 40, y + h - 26, 76, 36, 9, WHITE, C("#c9c2b2"), C("#f4efe2"))
    cv.fill(x + 70, y + h - 56, 16, 10, C("#1d7a3d"))
    cv.fill(x + 76, y + h - 62, 4, 6, C("#1d7a3d"))
    cv.fill(x + 50, y + h - 44, 10, 18, C("#2b5fc7"))
    cv.fill(x + 92, y + h - 44, 10, 18, C("#2b5fc7"))
    tree(cv, x + 14, y + h - 26, 1.3)
    tree(cv, x + w - 18, y + h - 26, 1.1)
    person(cv, x + 66, y + h - 26, 1.0, C("#1d7a3d"))


def scene_falklands(cv, x, y, w, h):
    sky(cv, x, y, w, h, C("#9cc0dc"), C("#f2e3c2"))
    cloud(cv, x + 8, y + 8, 30)
    ground(cv, x, y + h - 22, w, 22, C("#3f7a9e"), C("#2a5578"))
    cv.hline(x, y + h - 22, w, C("#cfe4f2"), 2)
    # cliffs left
    cv.poly([(x, y + h - 22), (x, y + 44), (x + 34, y + h - 22)], C("#8a9782"))
    cv.poly([(x + 6, y + 52), (x + 20, y + 44), (x + 30, y + 54)], C("#6a7a62"))
    # oil platform
    cv.line(x + 86, y + h - 22, x + 80, y + 34, 3, C("#5a4a30"))
    cv.line(x + 130, y + h - 22, x + 136, y + 34, 3, C("#5a4a30"))
    cv.line(x + 80, y + 34, x + 136, y + 34, 3, C("#5a4a30"))
    building3d(cv, x + 78, y + 34, 60, 12, 8, C("#d4a017"), C("#8a6a10"), C("#f2cd5e"))
    cv.line(x + 100, y + 34, x + 96, y + 12, 3, C("#7a5230"))
    cv.line(x + 100, y + 12, x + 122, y + 12, 2, C("#7a5230"))
    cv.line(x + 122, y + 12, x + 118, y + 30, 2, C("#7a5230"))
    cv.circle(x + 150, y + h - 14, 3, C("#ffffff"))
    cv.circle(x + 60, y + h - 10, 3, C("#ffffff"))


def scene_crete(cv, x, y, w, h):
    sky(cv, x, y, w, h, C("#7fb0d8"), C("#f7e8c8"))
    cv.circle(x + w - 22, y + 12, 8, C("#fff2c0"))
    ground(cv, x, y + h - 26, w, 26, C("#3f8ab8"), C("#2a6a94"))
    cv.hline(x, y + h - 26, w, C("#cfe4f2"), 2)
    # boat 1
    cv.poly([(x + 18, y + h - 26), (x + 26, y + h - 14), (x + 66, y + h - 14), (x + 74, y + h - 26)], C("#b31b1b"))
    cv.fill(x + 30, y + h - 38, 28, 12, WHITE)
    cv.fill(x + 36, y + h - 36, 8, 8, C("#2b5fc7"))
    cv.vline(x + 44, y + h - 52, 14, C("#5a4a30"), 2)
    cv.poly([(x + 44, y + h - 52), (x + 58, y + h - 44), (x + 44, y + h - 42)], WHITE)
    # boat 2
    cv.poly([(x + 96, y + h - 22), (x + 102, y + h - 12), (x + 138, y + h - 12), (x + 144, y + h - 22)], C("#d4a017"))
    cv.fill(x + 106, y + h - 32, 22, 10, WHITE)
    cv.circle(x + 84, y + h - 10, 3, C("#ff7a3c"))
    cv.circle(x + 116, y + h - 8, 3, C("#ff7a3c"))
    person(cv, x + 40, y + h - 38, 0.8, C("#1d7a3d"))


def scene_parade(cv, x, y, w, h):
    sky(cv, x, y, w, h, C("#8fc4e8"), C("#f7e3b0"))
    ground(cv, x, y + h - 12, w, 12, C("#8a8378"), C("#5d574e"))
    building3d(cv, x + 6, y + h - 12, 22, 44, 7, C("#7d6a5a"), C("#4e4136"), C("#ab9878"))
    building3d(cv, x + 142, y + h - 12, 22, 50, 7, C("#5a6a7d"), C("#35424f"), C("#8aa0b5"))
    # big balloons
    cv.circle(x + 62, y + 26, 16, C("#ff7a3c"))
    cv.circle(x + 62, y + 26, 16, C("#ff7a3c"))
    cv.poly([(x + 62, y + 42), (x + 56, y + 56), (x + 68, y + 56)], C("#ff7a3c"))
    cv.circle(x + 108, y + 20, 12, C("#2b5fc7"))
    cv.circle(x + 108, y + 20, 5, WHITE)
    cv.line(x + 62, y + 56, x + 62, y + h - 12, 1, C("#8a8378"))
    cv.line(x + 108, y + 32, x + 108, y + h - 12, 1, C("#8a8378"))
    for px, py, pc in [(20, 12, C("#d42a2a")), (40, 8, C("#1d7a3d")), (140, 10, C("#d4a017")), (156, 16, C("#b31b1b"))]:
        cv.circle(x + px, y + py, 2, pc)
    person(cv, x + 40, y + h - 12, 1.0, C("#b31b1b"))
    person(cv, x + 80, y + h - 12, 1.0, C("#2b5fc7"))
    person(cv, x + 120, y + h - 12, 1.0, C("#1d7a3d"))


def scene_peru(cv, x, y, w, h):
    sky(cv, x, y, w, h, C("#8fb8dd"), C("#f7e8c8"))
    cv.poly([(x, y + h - 18), (x + w // 4, y + 18), (x + w // 2, y + h - 18)], C("#7d8a99"))
    cv.poly([(x + w // 3, y + h - 18), (x + 2 * w // 3, y + 8), (x + w, y + h - 18)], C("#9aa78f"))
    cv.poly([(x + w // 4 - 12, y + 28), (x + w // 4, y + 18), (x + w // 4 + 12, y + 28)], WHITE)
    cv.poly([(x + 2 * w // 3 - 14, y + 20), (x + 2 * w // 3, y + 8), (x + 2 * w // 3 + 14, y + 20)], WHITE)
    ground(cv, x, y + h - 18, w, 18, C("#7fae5e"), C("#4d7a35"))
    # helicopter
    hx, hy = x + w // 2 - 20, y + 26
    cv.line(hx - 8, hy - 6, hx + 48, hy - 6, 2, C("#333333"))
    cv.fill(hx, hy, 34, 14, C("#1d7a3d"))
    cv.fill(hx + 34, hy + 4, 22, 5, C("#1d7a3d"))
    cv.poly([(hx + 34, hy + 4), (hx + 56, hy - 8), (hx + 56, hy + 2), (hx + 34, hy + 9)], C("#2f8a4d"))
    cv.circle(hx + 8, hy + 7, 5, C("#bfe0f2"))
    cv.line(hx + 4, hy + 14, hx + 4, hy + 20, 2, C("#333333"))
    cv.line(hx + 26, hy + 14, hx + 26, hy + 20, 2, C("#333333"))
    tree(cv, x + 12, y + h - 18, 1.2)
    tree(cv, x + w - 16, y + h - 18, 1.0)


# ---------------------------------------------------------------- data
CHIPS = [("EUROPE", 9), ("MIDDLE EAST", 6), ("LATIN AM.", 6), ("N. AMERICA", 5),
         ("E. ASIA", 4), ("AFRICA", 4), ("SE ASIA", 3), ("OCEANIA", 3),
         ("S. ASIA", 2), ("WORLD", 2)]

UTC_ENTRIES = [
    ("01:24", "Houthi missile intercepted"),
    ("04:33", "Kunar depot blast"),
    ("06:29", "Drones hit Kyiv"),
    ("09:42", "Myanmar strike reported"),
    ("11:30", "Kerch bridge attacked"),
    ("13:30", "Albanian lands in Mexico City"),
]

HEROES = [
    dict(num=1, region="S. ASIA", kicker="KUNAR \u00b7 DISASTER",
         head="Blast beside Afghan school kills 10 students",
         body="A mining-explosives depot beside a middle school in Asadabad blew up on Saturday.",
         why="Officials blame depot carelessness",
         source="BBC \u00b7 NPR", tag="REPORTED", badge="10 DEAD \u00b7 110 HURT",
         scene=scene_kunar),
    dict(num=2, region="E. ASIA", kicker="TAIPEI \u00b7 ELECTION",
         head="Taiwan opposition holds Taipei as ruling party gains",
         body="The KMT kept Taipei and New Taipei; the DPP nearly doubled its seats.",
         why="The DPP nearly doubled its seats",
         source="THE GUARDIAN", tag="CONFIRMED", badge="KMT HOLDS TAIPEI",
         scene=scene_taipei),
    dict(num=3, region="OCEANIA", kicker="MELBOURNE \u00b7 ELECTION",
         head="Labor loses Victoria after 12 years",
         body="Coalition wins a majority; Premier Ben Carroll concedes and loses his seat.",
         why="Coalition wins a majority",
         source="THE GUARDIAN", tag="CONFIRMED", badge="LABOR OUT \u00b7 12 YRS",
         scene=scene_melbourne),
]

MEDIUMS = [
    dict(num=4, region="SE ASIA", kicker="MAGWAY \u00b7 WAR",
         head="Myanmar airstrike on school kills at least 30",
         body="Four 500-pound bombs hit a school and monastery, the opposition said on Saturday.",
         source="REUTERS", tag="REPORTED", badge="30+ DEAD", scene=scene_magway),
    dict(num=5, region="EUROPE", kicker="KYIV \u00b7 WAR",
         head="Russia says it downed 1,246 Ukrainian drones",
         body="Moscow claims a near-record night; Ukraine reports nine killed, Kyiv hit.",
         source="REUTERS", tag="CLAIM", badge="1,246 DOWNED \u2014 CLAIM", scene=scene_kyiv),
    dict(num=6, region="MIDDLE EAST", kicker="GAZA CITY \u00b7 WAR",
         head="Funerals for two MSF guards killed in Gaza strike",
         body="Mourners bury two watchmen; MSF says the clinic was marked, Israel says Hamas.",
         source="AP", tag="REPORTED", badge="MSF CLINIC HIT", scene=scene_gaza),
    dict(num=7, region="MIDDLE EAST", kicker="RIYADH \u00b7 WAR",
         head="Saudi intercepts Houthi missile over Riyadh",
         body="A ballistic missile was also downed; strikes on Sanaa wounded at least 15.",
         source="AP", tag="REPORTED", badge="MISSILE INTERCEPTED", scene=scene_riyadh),
    dict(num=8, region="N. AMERICA", kicker="NEW YORK \u00b7 BUSINESS",
         head="Black Friday online spend hits record $13.1bn",
         body="Adobe counts Friday's online takings up 11.1%, beating its $12.9bn forecast.",
         source="REUTERS", tag="CONFIRMED", badge="$13.1BN", scene=scene_ny_shop),
    dict(num=9, region="AFRICA", kicker="ENTEBBE \u00b7 HEALTH",
         head="Uganda starts Africa's first mRNA Ebola trial",
         body="Targeting Bundibugyo Ebola, which has no licensed vaccine, with Moderna.",
         source="AL JAZEERA", tag="OFFICIAL", badge="FIRST mRNA TRIAL", scene=scene_entebbe),
    dict(num=10, region="LATIN AM.", kicker="FALKLANDS \u00b7 LAW",
         head="Tribunal rejects Argentina bid to halt oil drilling",
         body="Voted 18\u20133 it has no say over sovereignty, clearing the Sea Lion oil field.",
         source="REUTERS", tag="OFFICIAL", badge="TRIBUNAL 18\u20133", scene=scene_falklands),
    dict(num=11, region="EUROPE", kicker="CRETE \u00b7 MIGRATION",
         head="Greece rescues about 1,000 off Crete in a day",
         body="Two boats retrieved and 41 rescued at Gavdos in dozen operations.",
         source="REUTERS", tag="OFFICIAL", badge="~1,000 RESCUED", scene=scene_crete),
    dict(num=12, region="N. AMERICA", kicker="NEW YORK \u00b7 CULTURE",
         head="100th Macy's parade finally marches, two days late",
         body="Delayed by Thursday's storm, a first in 100 years, it stepped off on Saturday.",
         source="AP", tag="CONFIRMED", badge="100TH PARADE", scene=scene_parade),
    dict(num=13, region="LATIN AM.", kicker="PERU \u00b7 DISASTER",
         head="Peruvian military helicopter crash kills eight",
         body="It crashed on a rescue mission in a coca region; the pilot alone survived.",
         source="BBC", tag="REPORTED", badge="8 DEAD", scene=scene_peru),
]

# (number, region key, full line)
ALSO = [
    (14, "N. AMERICA", "AMERICA \u00b7 New York: US stocks leave 7,000,000 without power (BBC)"),
    (15, "N. AMERICA", "San Francisco: OpenAI countersues Apple over inside secrets (BBC)"),
    (16, "N. AMERICA", "Los Angeles: M5.0 quake strikes off Manhattan Beach (USGS)"),
    (17, "LATIN AM.", "Bras\u00edlia: Lula picks banker Trabuco as finance minister (La Naci\u00f3n)"),
    (18, "LATIN AM.", "Caracas: Venezuela to repeal opposition ban law (Al Jazeera)"),
    (19, "LATIN AM.", "Mexico City: Albanian lands after Costa Rica banned him (Reuters)"),
    (20, "LATIN AM.", "Buenos Aires: Senate bans gambling ads in 72-vote law (MercoPress)"),
    (21, "EUROPE", "EUROPE \u00b7 Paris: 44,500 march as protest turnout falls (Reuters)"),
    (22, "EUROPE", "Tirana: Students-led protest turns violent (Reuters)"),
    (23, "EUROPE", "Brussels: EU summit ends with no budget deal (CNBC)"),
    (24, "EUROPE", "London: Energy bills to rise 26% in January (BBC)"),
    (25, "EUROPE", "EUROPE \u00b7 Paris: S&P cuts France outlook to negative (Reuters)"),
    (26, "EUROPE", "Madrid: Spain pauses on the eve of Sunday's vote (Reuters)"),
    (27, "MIDDLE EAST", "Jerusalem: Netanyahu offers Elgar's first term (Reuters)"),
    (28, "MIDDLE EAST", "Kuwait: Italy and Kuwait blame Iran for drone deaths (ANSA)"),
    (29, "MIDDLE EAST", "Baghdad: Iran urges Iraq to reject US interference (Reuters)"),
    (30, "MIDDLE EAST", "Doha: Russell takes Qatar Grand Prix pole (Formula 1)"),
    (31, "MIDDLE EAST", "Paris: Eight nations urge Palestine in elections (Reuters)"),
    (32, "AFRICA", "AFRICA \u00b7 Lubango: Uganda to pull troops from E. DR Congo (France 24)"),
    (33, "AFRICA", "Bissau: Junta delays elections to 2028 (Africanews)"),
    (34, "AFRICA", "Algiers: Algeria votes locally, 29.1% turnout (APS)"),
    (35, "S. ASIA", "Tiruvannamalai: Karthigai Deepam lit under count necklaces (PTI)"),
    (36, "SE ASIA", "Bangkok: Thailand to ban Myanmar mining chemicals (Reuters)"),
    (37, "SE ASIA", "Ream: Chinese radar spotted at Cambodian naval base (SCMP)"),
    (38, "E. ASIA", "E. ASIA \u00b7 Shanghai: Composite jumps 3.73%, Hang Seng up 2.1% (CNBC)"),
    (39, "E. ASIA", "Tokyo: Births rise for first time in 11 years (Japan Times)"),
    (40, "E. ASIA", "Gwangju: South Korea breaks ground on major AI centre (Yonhap)"),
    (41, "OCEANIA", "Christchurch: Akash Deep five-for, NZ out for 356 (Sportsstar)"),
    (42, "OCEANIA", "Canberra: Matildas beat Colombia 3\u20131 in Coffs's 150th (ABC)"),
    (43, "WORLD", "WORLD \u00b7 Geneva: Gukesh\u2013Sindarov Game 4 drawn, 2\u20132 (Sportsstar)"),
    (44, "WORLD", "Davis Cup: Spain beat Britain, reach final (AP)"),
]

NUMBERS = [
    ("1,246", "drones Russia says it downed overnight"),
    ("$13.1bn", "US Black Friday online spend, a record"),
    ("110", "hurt in the Kunar school blast"),
    ("~1,000", "rescued off Crete in a single day"),
    ("$91", "Brent crude"),
    ("12 yrs", "Labor rule in Victoria ends"),
]

DATECHECK = [
    "US strikes Pacific Anchor Fri 27 Nov",
    "Kenya cult verdict Fri 27 Nov",
    "Germany EU budget Fri 27 Nov",
    "ICJ Rohingya ruling 21 Nov",
    "$6.3bn crypto theft 29 Oct",
    "Norse Atlantic filing Fri 27 Nov",
    "Mercury sunk off FL by a storm in Nov",
    "Niger attack Fri 21 Nov",
]

HOWSURE = [
    ("OFFICIAL", "an authority's own word on count"),
    ("CONFIRMED", "two or more sources"),
    ("REPORTED", "one named outlet"),
    ("CLAIM", "one side's word, unverified"),
]

MAP_LEGEND = ("1 Asadabad \u00b7 2 Taipei \u00b7 3 Melbourne \u00b7 4 Magway \u00b7 5 Kyiv \u00b7 "
              "6 Gaza City \u00b7 7 Riyadh \u00b7 8 New York \u00b7 9 Entebbe \u00b7 10 Falklands \u00b7 "
              "11 Crete \u00b7 12 New York \u00b7 13 Peru")

PINS = [
    (1, 71.1, 34.9), (2, 121.6, 25.0), (3, 145.0, -37.8), (4, 94.9, 20.1),
    (5, 30.5, 50.4), (6, 34.5, 31.5), (7, 46.7, 24.6), (8, -74.0, 40.7),
    (9, 32.5, 0.1), (10, -58.5, -51.7), (11, 25.1, 35.3), (12, -84.0, 42.0),
    (13, -75.0, -12.0),
]


def num_badge(cv, x, y, n, col, r=8):
    cv.circle(x + r, y + r, r, col)
    cv.circle(x + r, y + r, r, col)
    s = str(n)
    fs = 11 if len(s) == 1 else (9 if len(s) == 2 else 8)
    tw = text_width(s, fs, True)
    draw_text(cv, x + r - tw / 2, y + r - fs * 0.42, s, fs, WHITE, True)


def tag_chip(cv, x, y, s, col, size=8.5):
    tw = text_width(s, size, True)
    w = int(tw) + 10
    cv.rect(x, y, w, 12, WHITE, border=col)
    draw_text(cv, x + 5, y + 1.5, s, size, col, True)
    return w


def draw_map(cv, x, y, w, h):
    cv.rect(x, y, w, h, C("#dcebf5"), border=LINE)
    # ocean
    cv.vgrad(x + 1, y + 1, w - 2, h - 2, C("#c3d9ec"), C("#a9cbe4"))

    def proj(lon, lat):
        px = x + 1 + (lon + 180.0) / 360.0 * (w - 2)
        py = y + 1 + (85.0 - lat) / 145.0 * (h - 2)
        return (int(px), int(py))

    def fill_poly(ll, col):
        cv.poly([proj(lo, la) for lo, la in ll], col)

    NA = C("#b5d9a8")
    SA = C("#f2c98f")
    EU = C("#a8c4ea")
    AF = C("#e8d27a")
    AS = C("#c9b8d9")
    AU = C("#a8ddd3")
    fill_poly([(-168, 66), (-165, 60), (-158, 58), (-152, 60), (-140, 60), (-135, 58),
               (-130, 54), (-125, 49), (-124, 42), (-120, 34), (-114, 29), (-110, 24),
               (-105, 20), (-97, 16), (-94, 17), (-90, 14), (-86, 12), (-83, 9),
               (-79, 9), (-81, 13), (-84, 16), (-87, 21), (-90, 21), (-91, 19),
               (-96, 19), (-97, 26), (-93, 30), (-89, 30), (-84, 30), (-81, 25),
               (-80, 32), (-76, 35), (-74, 40), (-70, 42), (-68, 45), (-65, 44),
               (-60, 47), (-55, 47), (-60, 50), (-64, 58), (-68, 58), (-72, 62),
               (-78, 62), (-85, 66), (-92, 66), (-95, 69), (-110, 68), (-125, 70),
               (-140, 70), (-155, 71), (-165, 68)], NA)
    fill_poly([(-58, 64), (-52, 60), (-43, 60), (-40, 64), (-32, 68), (-25, 70),
               (-20, 74), (-25, 76), (-40, 80), (-58, 76), (-68, 76), (-68, 70),
               (-60, 66)], EU)
    fill_poly([(-79, 9), (-77, 4), (-80, -3), (-81, -6), (-77, -12), (-72, -18),
               (-70, -23), (-70, -30), (-72, -37), (-73, -44), (-74, -50), (-70, -54),
               (-66, -55), (-65, -45), (-62, -41), (-58, -38), (-57, -30), (-48, -28),
               (-41, -23), (-39, -17), (-35, -9), (-35, -6), (-40, -3), (-44, -2),
               (-50, 0), (-53, 4), (-58, 6), (-62, 9), (-68, 11), (-72, 12), (-77, 8)], SA)
    fill_poly([(-10, 37), (-9, 43), (-2, 48), (0, 50), (2, 51), (5, 53), (8, 55),
               (8, 57), (10, 59), (12, 60), (18, 62), (20, 65), (25, 70), (30, 70),
               (35, 68), (40, 68), (42, 66), (38, 62), (35, 60), (30, 60), (28, 58),
               (24, 58), (20, 55), (24, 52), (28, 50), (30, 48), (28, 46), (30, 44),
               (28, 42), (23, 40), (22, 38), (19, 42), (15, 44), (12, 44), (8, 44),
               (3, 43), (0, 40), (-2, 37), (-6, 36)], EU)
    fill_poly([(-5, 50), (-3, 53), (-5, 56), (-3, 58), (-1, 57), (0, 53), (1, 51)], EU)
    fill_poly([(-6, 35), (-10, 31), (-15, 27), (-17, 21), (-17, 15), (-15, 11),
               (-12, 8), (-8, 5), (-4, 5), (0, 6), (6, 4), (9, 4), (9, 0), (12, -2),
               (13, -6), (12, -10), (13, -15), (12, -18), (14, -22), (15, -27),
               (18, -30), (20, -35), (26, -34), (32, -29), (35, -24), (40, -16),
               (40, -11), (42, -4), (46, 0), (51, 2), (51, 10), (48, 11), (44, 11),
               (40, 15), (38, 18), (37, 22), (34, 27), (32, 31), (25, 32), (19, 33),
               (11, 34), (10, 37), (5, 37), (0, 36), (-6, 35)], AF)
    fill_poly([(44, -16), (47, -15), (50, -17), (49, -20), (47, -24), (44, -25),
               (43, -21)], C("#d9c27a"))
    # Siberia / Central Asia base, then regional overlays
    fill_poly([(32, 60), (40, 62), (50, 64), (60, 66), (70, 68), (80, 70), (90, 72),
               (100, 74), (110, 74), (120, 73), (130, 72), (140, 72), (150, 70),
               (160, 69), (170, 67), (178, 65), (178, 62), (170, 60), (160, 60),
               (150, 60), (140, 58), (135, 52), (130, 50), (125, 48), (120, 46),
               (115, 44), (110, 42), (105, 40), (100, 38), (95, 36), (90, 34),
               (85, 32), (80, 30), (75, 28), (72, 26), (70, 24), (68, 24), (70, 28),
               (72, 32), (75, 36), (78, 40), (80, 45), (85, 48), (90, 50), (95, 52),
               (100, 54), (105, 56), (110, 58), (115, 60), (120, 62), (125, 64),
               (130, 66), (135, 68), (140, 70), (145, 71), (150, 71), (155, 70),
               (160, 69), (165, 67), (170, 66), (175, 65)], AS)
    fill_poly([(35, 32), (39, 32), (43, 29), (45, 25), (48, 24), (52, 23), (55, 22),
               (58, 22), (59, 25), (57, 27), (54, 28), (52, 27), (50, 29), (48, 30),
               (45, 30), (42, 31), (39, 31), (36, 32)], C("#f2b28f"))
    fill_poly([(68, 24), (70, 20), (72, 20), (74, 16), (76, 10), (78, 8), (80, 10),
               (80, 15), (82, 17), (85, 19), (88, 22), (89, 22), (86, 24), (82, 24),
               (78, 26), (74, 27), (70, 26)], C("#f2a0a0"))
    fill_poly([(92, 22), (95, 20), (97, 16), (98, 12), (100, 8), (101, 6), (103, 2),
               (104, 1), (105, 3), (103, 7), (100, 10), (98, 14), (96, 17), (94, 19),
               (92, 21)], C("#f2a8c8"))
    fill_poly([(114, 1), (117, -1), (118, -3), (116, -4), (113, -2), (112, 0)], C("#f2a8c8"))
    fill_poly([(102, -2), (104, -4), (106, -6), (104, -6), (101, -4), (100, -2)], C("#f2a8c8"))
    fill_poly([(139, -2), (141, -4), (143, -6), (146, -8), (144, -9), (141, -7),
               (139, -5), (137, -3)], C("#f2a8c8"))
    fill_poly([(92, 22), (95, 25), (98, 28), (100, 30), (102, 32), (105, 32),
               (108, 30), (110, 28), (112, 25), (114, 22), (116, 22), (118, 25),
               (120, 28), (121, 32), (122, 35), (124, 38), (126, 40), (128, 42),
               (130, 44), (132, 45), (135, 44), (138, 44), (140, 42), (142, 44),
               (141, 46), (138, 48), (135, 50), (132, 52), (130, 54), (128, 55),
               (126, 54), (124, 52), (122, 50), (120, 48), (118, 46), (116, 44),
               (114, 42), (112, 40), (110, 38), (108, 36), (106, 34), (104, 32),
               (102, 30), (100, 28), (98, 26), (95, 24), (92, 22)], C("#a8ddd3"))
    fill_poly([(130, 31), (132, 33), (134, 34), (136, 35), (138, 35), (140, 36),
               (141, 38), (141, 41), (140, 44), (139, 41), (137, 38), (134, 35),
               (131, 33)], C("#a8ddd3"))
    fill_poly([(114, -22), (114, -30), (116, -35), (120, -34), (124, -33), (129, -32),
               (132, -32), (135, -35), (138, -35), (140, -38), (145, -38), (147, -39),
               (150, -37), (153, -32), (153, -27), (150, -22), (146, -19), (142, -15),
               (142, -11), (139, -14), (136, -12), (135, -15), (132, -12), (130, -13),
               (126, -14), (122, -17), (118, -20), (114, -22)], AU)
    fill_poly([(167, -45), (170, -42), (173, -40), (175, -38), (177, -38), (175, -41),
               (172, -43), (168, -46)], AU)
    # pins
    for n, lon, lat in PINS:
        px, py = proj(lon, lat)
        cv.circle(px, py, 8, RED2)
        cv.circle(px, py, 8, RED2)
        s = str(n)
        fs = 10 if len(s) == 1 else 8
        tw = text_width(s, fs, True)
        draw_text(cv, px - tw / 2, py - fs * 0.42, s, fs, WHITE, True)


# ---------------------------------------------------------------- layout
MARGIN = 8
CW = W - 2 * MARGIN


def draw_chips(cv, y):
    size = 11.0
    while size > 8.0:
        tot = 0
        for name, n in CHIPS:
            tot += text_width(name + " " + str(n), size, True) + 18 + 5
        if tot - 5 <= CW:
            break
        size -= 0.5
    x = MARGIN
    for name, n in CHIPS:
        label = name + " " + str(n)
        w = int(text_width(label, size, True)) + 18
        cv.fill(x, y, w, 17, REG[name])
        draw_text(cv, x + 9, y + 4.5, label, size, WHITE, True)
        x += w + 5
    return size


def draw_utc_strip(cv, y):
    cv.fill(0, y, W, 16, NAVY)
    parts = [t + " " + s for t, s in UTC_ENTRIES]
    text = "SATURDAY IN UTC \u00b7 " + " \u00b7 ".join(parts)
    size = 11.0
    while size > 8.0 and text_width(text, size, True) > W - 16:
        size -= 0.5
    draw_text(cv, W / 2, y + 3.5, text, size, WHITE, True, align="c")


def draw_hero(cv, x, y, w, h, st):
    cv.rect(x, y, w, h, PAPER, border=LINE)
    sx, sy, sw, sh = x + 6, y + 6, w - 12, 80
    st["scene"](cv, sx, sy, sw, sh)
    cv.hline(sx, sy, sw, LINE)
    cv.vline(sx, sy, sh, LINE)
    cv.vline(sx + sw - 1, sy, sh, LINE)
    cv.hline(sx, sy + sh - 1, sw, LINE)
    num_badge(cv, sx + 3, sy + 3, st["num"], RED2, r=10)
    bw = int(text_width(st["badge"], 9, True)) + 12
    cv.fill(sx + sw - bw - 3, sy + 3, bw, 13, NAVY)
    draw_text(cv, sx + sw - bw - 3 + 6, sy + 5.5, st["badge"], 9, WHITE, True)
    ty = sy + sh + 6
    draw_text(cv, x + 6, ty, st["kicker"], 11, RED, True)
    hy = ty + 14
    lines = wrap_text(st["head"], 15, w - 12, True)[:2]
    for ln in lines:
        draw_text(cv, x + 6, hy, ln, 15, INK, True)
        hy += 16.5
    by = hy + 1
    for ln in wrap_text(st["body"], 11, w - 12)[:3]:
        draw_text(cv, x + 6, by, ln, 11, SOFTINK)
        by += 12.5
    wy = y + h - 36
    prefix = "WHY IT MATTERS: "
    wlines = wrap_text(prefix + st["why"], 11, w - 12)[:2]
    for li, ln in enumerate(wlines):
        if li == 0 and ln.startswith(prefix):
            pw = text_width(prefix, 11, True)
            draw_text(cv, x + 6, wy, prefix, 11, RED, True)
            draw_text(cv, x + 6 + pw, wy, ln[len(prefix):], 11, INK)
        else:
            draw_text(cv, x + 6, wy, ln, 11, INK)
        wy += 12.5
    sy2 = y + h - 11
    draw_text(cv, x + 6, sy2, st["source"], 9.5, SOFTINK, True)
    tw = int(text_width(st["tag"], 8.5, True)) + 10
    tag_chip(cv, x + w - 6 - tw, sy2 - 1, st["tag"], TAGCOL[st["tag"]])


def draw_medium(cv, x, y, w, h, st):
    cv.rect(x, y, w, h, PAPER, border=LINE)
    sx, sy, sw, sh = x + 5, y + 4, w - 10, 42
    st["scene"](cv, sx, sy, sw, sh)
    cv.hline(sx, sy + sh - 1, sw, LINE)
    num_badge(cv, sx + 2, sy + 2, st["num"], RED2, r=8)
    bw = int(text_width(st["badge"], 8, True)) + 10
    cv.fill(sx + sw - bw - 2, sy + 2, bw, 11, NAVY)
    draw_text(cv, sx + sw - bw - 2 + 5, sy + 4, st["badge"], 8, WHITE, True)
    ty = sy + sh + 4
    draw_text(cv, x + 5, ty, st["kicker"], 10, RED, True)
    hy = ty + 12
    for ln in wrap_text(st["head"], 12.5, w - 10, True)[:2]:
        draw_text(cv, x + 5, hy, ln, 12.5, INK, True)
        hy += 14
    by = hy + 1
    for ln in wrap_text(st["body"], 11, w - 10)[:3]:
        draw_text(cv, x + 5, by, ln, 11, SOFTINK)
        by += 12
    sy2 = y + h - 11
    draw_text(cv, x + 5, sy2, st["source"], 9, SOFTINK, True)
    tw = int(text_width(st["tag"], 8.5, True)) + 10
    tag_chip(cv, x + w - 5 - tw, sy2 - 1, st["tag"], TAGCOL[st["tag"]])


def draw_numbers(cv, x, y, w, h):
    cv.rect(x, y, w, h, NAVY, border=NAVY2)
    draw_text(cv, x + 8, y + 6, "THE DAY IN NUMBERS", 12, C("#ffd76b"), True)
    cv.hline(x + 8, y + 22, w - 16, C("#3a5578"))
    iy = y + 27
    for big, label in NUMBERS:
        draw_text(cv, x + 8, iy, big, 15, C("#ffd76b"), True)
        draw_text(cv, x + 8, iy + 16, label, 10, WHITE)
        iy += 28
    # mini bar chart: Black Friday record
    by = y + h - 16
    bars = [6, 9, 12, 15, 19]
    bx = x + 10
    for i, bh in enumerate(bars):
        cv.fill(bx + i * 20, by + 20 - bh, 12, bh, C("#4a90d9"))
    cv.line(bx, by + 20 - 6, bx + 4 * 20 + 12, by + 20 - 19, 2, RED2)
    draw_text(cv, bx + 5 * 20 + 4, by + 4, "$13.1BN", 10, C("#ffd76b"), True)


def draw_also(cv, y, h):
    cv.fill(MARGIN, y, CW, 16, RED)
    draw_text(cv, MARGIN + 8, y + 3.5, "ALSO ON SATURDAY 28 NOVEMBER \u2014 31 MORE STORIES, BY REGION",
              11.5, WHITE, True)
    rows = h - 18
    rh = rows / 16.0
    col_w = (CW - 8) // 2
    for idx, (n, region, text) in enumerate(ALSO):
        if idx < 16:
            cx = MARGIN
            ry = y + 18 + idx * rh
        else:
            cx = MARGIN + col_w + 8
            ry = y + 18 + (idx - 16) * rh
        col = REG[region]
        cv.fill(cx, int(ry), 4, int(rh) - 1, col)
        cv.fill(cx + 4, int(ry), col_w - 4, int(rh) - 1, blend(PAPER, col, 0.10))
        bw = 17
        cv.fill(cx + 6, int(ry) + 1, bw, 10, col)
        s = str(n)
        fs = 9
        tw = text_width(s, fs, True)
        draw_text(cv, cx + 6 + (bw - tw) / 2, int(ry) + 2.5, s, fs, WHITE, True)
        draw_text(cv, cx + 6 + bw + 4, int(ry) + 0.5, text, 12, INK)


def draw_bottom(cv, y, h):
    # ---- map, left
    mw = 636
    draw_text(cv, MARGIN, y, "WHERE IT HAPPENED", 12, INK, True)
    draw_text(cv, MARGIN + mw, y + 2, "pins = pictured stories", 9.5, SOFTINK, align="r")
    map_y = y + 16
    map_h = 104
    draw_map(cv, MARGIN, map_y, mw, map_h)
    ly = map_y + map_h + 5
    for ln in wrap_text(MAP_LEGEND, 10.5, mw):
        draw_text(cv, MARGIN, ly, ln, 10.5, SOFTINK)
        ly += 12.5
    # ---- right column
    rx = MARGIN + mw + 8
    rw = W - MARGIN - rx
    # DATE CHECK
    cv.rect(rx, y, rw, 92, PAPER, border=LINE)
    cv.fill(rx, y, rw, 15, NAVY)
    draw_text(cv, rx + 6, y + 3, "DATE CHECK \u2014 NOT ON THIS PAGE", 10.5, WHITE, True)
    cw2 = (rw - 12) // 2
    for i, item in enumerate(DATECHECK):
        col_i = 0 if i < 4 else 1
        row_i = i % 4
        ix = rx + 6 + col_i * (cw2 + 4)
        iy = y + 18 + row_i * 19
        for ln in wrap_text(item, 9, cw2)[:2]:
            draw_text(cv, ix, iy, ln, 9, SOFTINK)
            iy += 10
    # HOW SURE
    hy = y + 94
    hh = h - 94
    cv.rect(rx, hy, rw, hh, PAPER, border=LINE)
    cv.fill(rx, hy, rw, 14, RED)
    draw_text(cv, rx + 6, hy + 2.5, "HOW SURE", 11, WHITE, True)
    iy = hy + 17
    for tag, definition in HOWSURE:
        tw = text_width(tag, 9.5, True)
        draw_text(cv, rx + 6, iy, tag, 9.5, TAGCOL[tag], True)
        draw_text(cv, rx + 6 + tw + 5, iy, definition, 10, SOFTINK)
        iy += 10.5
    iy += 1
    for ln in wrap_text("Every story happened on or was first reported on Saturday "
                        "28 November 2026 (UTC). Sources are drawn, not printed.",
                        10, rw - 12):
        draw_text(cv, rx + 6, iy, ln, 10, INK)
        iy += 10.5


def main():
    cv = Canvas(W, H, CREAM)
    # top line strip
    cv.fill(0, 0, W, 16, NAVY)
    top = ("THE WORLD IN ONE DAY \u00b7 44 STORIES \u00b7 10 REGIONS \u00b7 13 DRAWN SCENES "
           "\u00b7 18 SOURCES \u2014 EVERY ONE FROM SATURDAY 28 NOVEMBER 2026")
    ts = fit_size(top, 10.5, W - 12, True, floor=8.0)
    draw_text(cv, W / 2, 3.5, top, ts, WHITE, True, align="c")
    # masthead
    draw_text(cv, W / 2, 19, "Saturday 28 November 2026", 40, INK, True, align="c")
    draw_text(cv, W / 2, 63,
              "A blast beside an Afghan school kills 10 \u00b7 Taiwan and Victoria vote "
              "\u00b7 Black Friday takings hit a record $13.1bn",
              13, RED, True, align="c")
    draw_chips(cv, 79)
    draw_utc_strip(cv, 98)
    # heroes + numbers sidebar
    hero_w = 248
    hy, hh = 116, 214
    for i, st in enumerate(HEROES):
        draw_hero(cv, MARGIN + i * (hero_w + 8), hy, hero_w, hh, st)
    draw_numbers(cv, MARGIN + 3 * (hero_w + 8), hy, W - MARGIN - (MARGIN + 3 * (hero_w + 8)), hh)
    # mediums, two rows of five
    med_w = (CW - 4 * 6) // 5
    my1, mh = 334, 140
    for i, st in enumerate(MEDIUMS[:5]):
        draw_medium(cv, MARGIN + i * (med_w + 6), my1, med_w, mh, st)
    my2 = 478
    for i, st in enumerate(MEDIUMS[5:]):
        draw_medium(cv, MARGIN + i * (med_w + 6), my2, med_w, mh, st)
    # ALSO
    draw_also(cv, 622, 204)
    # STILL TO COME
    sy = 828
    cv.hline(MARGIN, sy, CW, LINE)
    still = ("STILL TO COME (UTC): Spain votes Sun 29 Nov \u00b7 Estonia closes Russia "
             "crossings 1 Dec \u00b7 Thailand mining-chemical ban 30 Nov")
    draw_text(cv, MARGIN, sy + 3, "STILL TO COME (UTC):", 11.5, RED, True)
    lab_w = text_width("STILL TO COME (UTC):", 11.5, True)
    draw_text(cv, MARGIN + lab_w + 5, sy + 3,
              "Spain votes Sun 29 Nov \u00b7 Estonia closes Russia crossings 1 Dec \u00b7 "
              "Thailand mining-chemical ban 30 Nov", 11.5, INK)
    cv.hline(MARGIN, sy + 16, CW, LINE)
    # bottom: map + date check + how sure
    draw_bottom(cv, 846, 176)
    outdir = os.environ.get("MAKEFUN_OUTPUT_DIR")
    if not outdir:
        if os.path.isdir("/output"):
            outdir = "/output"
        else:
            outdir = "out"
            os.makedirs(outdir, exist_ok=True)
    path = os.path.join(outdir, "entry.png")
    n = write_png(cv, path)
    print("wrote", path, n, "bytes")


if __name__ == "__main__":
    main()
