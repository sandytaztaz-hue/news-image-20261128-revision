#!/usr/bin/env python3
"""Sum 28 rev2 fix9: one-page broadsheet for Saturday 28 November 2026.

Rebuilt from prose. Stdlib only. Self-written PNG writer. Deterministic.
Every letterform is a vector outline authored here; every picture is a
layered vector scene drawn on a 3x supersampled canvas.

SPACING CONTRACT (the fix9 fix): every glyph advances by exactly its ink
width plus ONE fixed tracking value, identical for every letter. The word
space is ONE fixed width, clearly wider than any intra-word gap. There is
no kerning, no justification, no per-glyph spacing tweak anywhere. Text is
wrapped only at word spaces, never inside a word. That is what keeps every
word whole and every word separated by exactly one clear space.
"""
import math
import os
import struct
import sys
import zlib

SS = 3                    # supersample factor
W, H = 1024, 1024         # final size
SW, SH = W * SS, H * SS   # supersampled size

CREAM = (247, 240, 220)
INK = (20, 18, 16)
RED = (178, 30, 28)
NAVY = (24, 38, 94)
PAPER = (255, 253, 246)

# ---------------------------------------------------------------- canvas
class Canvas:
    def __init__(self):
        self.px = bytearray(SW * SH * 3)
        self.clip = (0, 0, SW, SH)   # supersampled clip rect
        self.fill_rect(0, 0, W, H, CREAM)

    def _idx(self, x, y):
        return (y * SW + x) * 3

    def fill_rect(self, x0, y0, x1, y1, col):
        """Rect in final-pixel floats; clipped to canvas + current clip."""
        cx0, cy0, cx1, cy1 = self.clip
        a = max(int(math.floor(x0 * SS)), cx0)
        b = max(int(math.floor(y0 * SS)), cy0)
        c = min(int(math.ceil(x1 * SS)), cx1)
        d = min(int(math.ceil(y1 * SS)), cy1)
        if c <= a or d <= b:
            return
        r, g, bl = col
        for y in range(b, d):
            i = self._idx(a, y)
            for x in range(a, c):
                self.px[i] = r
                self.px[i + 1] = g
                self.px[i + 2] = bl
                i += 3

    def poly(self, pts, col):
        """Fill one polygon (final-pixel floats) with the nonzero rule."""
        self.polys([pts], col)

    def polys(self, contours, col):
        """Fill several contours together with the nonzero rule, so a
        hole contour (opposite winding) punches a real counter out of a
        solid contour. This is what makes O, 0, 8, a, e, g work."""
        contours = [c for c in contours if len(c) >= 3]
        if not contours:
            return
        sx = [[p[0] * SS for p in pts] for pts in contours]
        sy = [[p[1] * SS for p in pts] for pts in contours]
        ylo = max(int(math.floor(min(min(v) for v in sy))), self.clip[1])
        yhi = min(int(math.ceil(max(max(v) for v in sy))), self.clip[3])
        if yhi <= ylo:
            return
        r, g, bl = col
        edges = []
        for k in range(len(contours)):
            n = len(contours[k])
            for i in range(n):
                x0, y0 = sx[k][i], sy[k][i]
                x1, y1 = sx[k][(i + 1) % n], sy[k][(i + 1) % n]
                if y0 == y1:
                    continue
                edges.append((x0, y0, x1, y1))
        for y in range(ylo, yhi):
            yc = y + 0.5
            cross = []
            for (x0, y0, x1, y1) in edges:
                if (y0 <= yc < y1) or (y1 <= yc < y0):
                    xi = x0 + (yc - y0) * (x1 - x0) / (y1 - y0)
                    cross.append((xi, 1 if y1 > y0 else -1))
            if not cross:
                continue
            cross.sort(key=lambda t: t[0])
            wind = 0
            for k in range(len(cross) - 1):
                wind += cross[k][1]
                if wind != 0:
                    a = max(int(math.floor(cross[k][0])), self.clip[0])
                    b = min(int(math.ceil(cross[k + 1][0])), self.clip[2])
                    if b > a:
                        i = self._idx(a, y)
                        for x in range(a, b):
                            self.px[i] = r
                            self.px[i + 1] = g
                            self.px[i + 2] = bl
                            i += 3

    def circle(self, cx, cy, rad, col):
        n = max(16, int(rad * 4))
        pts = [(cx + rad * math.cos(2 * math.pi * i / n),
                cy + rad * math.sin(2 * math.pi * i / n)) for i in range(n)]
        self.poly(pts, col)

    def ellipse(self, cx, cy, rx, ry, col, n=28):
        pts = [(cx + rx * math.cos(2 * math.pi * i / n),
                cy + ry * math.sin(2 * math.pi * i / n)) for i in range(n)]
        self.poly(pts, col)

    def vgrad(self, x0, y0, x1, y1, top, bot, steps=28):
        for i in range(steps):
            t0 = i / steps
            t1 = (i + 1) / steps
            col = tuple(int(top[k] + (bot[k] - top[k]) * (t0 + t1) / 2)
                        for k in range(3))
            self.fill_rect(x0, y0 + (y1 - y0) * t0, x1, y0 + (y1 - y0) * t1,
                           col)

    def hgrad(self, x0, y0, x1, y1, left, right, steps=28):
        for i in range(steps):
            t0 = i / steps
            t1 = (i + 1) / steps
            col = tuple(int(left[k] + (right[k] - left[k]) * (t0 + t1) / 2)
                        for k in range(3))
            self.fill_rect(x0 + (x1 - x0) * t0, y0, x0 + (x1 - x0) * t1, y1,
                           col)

    def frame(self, x0, y0, x1, y1, col, t=1.5):
        self.fill_rect(x0, y0, x1, y0 + t, col)
        self.fill_rect(x0, y1 - t, x1, y1, col)
        self.fill_rect(x0, y0, x0 + t, y1, col)
        self.fill_rect(x1 - t, y0, x1, y1, col)

    def downsample(self):
        out = bytearray(W * H * 3)
        for y in range(H):
            for x in range(W):
                r = g = b = 0
                for dy in range(SS):
                    base = ((y * SS + dy) * SW + x * SS) * 3
                    for dx in range(SS):
                        i = base + dx * 3
                        r += self.px[i]
                        g += self.px[i + 1]
                        b += self.px[i + 2]
                o = (y * W + x) * 3
                out[o] = r // 9
                out[o + 1] = g // 9
                out[o + 2] = b // 9
        return out


def write_png(path, rgb):
    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        c += struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        return c

    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(bytes(raw), 9))
    png += chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(png)


def mix(c1, c2, t):
    return tuple(int(c1[k] + (c2[k] - c1[k]) * t) for k in range(3))


def shade(col, f):
    """f<1 darkens, f>1 lightens."""
    return tuple(max(0, min(255, int(v * f))) for v in col)

# ---------------------------------------------------------------- font
# Font units: cap height 10, baseline y=0, up is negative, descender to +3.5.
# A glyph is (ink_width_units, [contours]); every contour is clockwise on
# screen (positive signed area in y-down coords) except holes, which are
# reversed. All solid contours share one winding so overlaps union cleanly
# under the nonzero fill; holes punch cleanly.
# TRACK_U is the ONE fixed tracking added to every glyph advance.
# SPACE_U is the ONE fixed word-space width (>= 2x tracking).
TRACK_U = 1.3
SPACE_U = 4.2


def _area(pts):
    s = 0.0
    for i in range(len(pts)):
        x0, y0 = pts[i]
        x1, y1 = pts[(i + 1) % len(pts)]
        s += x0 * y1 - x1 * y0
    return s * 0.5


def C(pts):
    """Clockwise-normalised contour (solid)."""
    pts = list(pts)
    if _area(pts) < 0:
        pts.reverse()
    return pts


def HOLE(pts):
    """Hole contour: opposite winding to a solid."""
    pts = list(pts)
    if _area(pts) > 0:
        pts.reverse()
    return pts


def R(x0, y0, x1, y1):
    return C([(x0, y0), (x1, y0), (x1, y1), (x0, y1)])


def ELL(cx, cy, rx, ry, n=26):
    return C([(cx + rx * math.cos(2 * math.pi * i / n),
               cy + ry * math.sin(2 * math.pi * i / n)) for i in range(n)])


def ELH(cx, cy, rx, ry, n=26):
    return HOLE([(cx + rx * math.cos(2 * math.pi * i / n),
               cy + ry * math.sin(2 * math.pi * i / n)) for i in range(n)])


def ARCBAND(cx, cy, rx, ry, t, a0, a1, n=18):
    """Thick arc band, angles in degrees, y-down (0=east, 90=south).
    Works for a1>a0 (clockwise) and a1<a0 (counter-clockwise)."""
    steps = max(4, int(abs(a1 - a0) / 12))
    outer = [(cx + rx * math.cos(math.radians(a0 + (a1 - a0) * i / steps)),
              cy + ry * math.sin(math.radians(a0 + (a1 - a0) * i / steps)))
             for i in range(steps + 1)]
    inner = [(cx + (rx - t) * math.cos(math.radians(a1 - (a1 - a0) * i / steps)),
              cy + (ry - t) * math.sin(math.radians(a1 - (a1 - a0) * i / steps)))
             for i in range(steps + 1)]
    return C(outer + inner)


def TLINE(x0, y0, x1, y1, w):
    """Thick straight segment as a clockwise polygon."""
    dx, dy = x1 - x0, y1 - y0
    ln = math.hypot(dx, dy) or 1.0
    nx, ny = -dy / ln * w / 2.0, dx / ln * w / 2.0
    return C([(x0 - nx, y0 - ny), (x1 - nx, y1 - ny),
              (x1 + nx, y1 + ny), (x0 + nx, y0 + ny)])


def STEM(x, y0, y1, w=1.7, stop=True, sbot=True):
    """Vertical stem with serif feet. x is the stem centre."""
    out = [R(x - w / 2, y0, x + w / 2, y1)]
    if stop:
        out.append(R(x - w / 2 - 0.9, y0, x + w / 2 + 0.9, y0 + 1.0))
    if sbot:
        out.append(R(x - w / 2 - 0.9, y1 - 1.0, x + w / 2 + 0.9, y1))
    return out


SW_ = 1.7  # main stem width

# ---- capitals (top -10, baseline 0) ----
GLYPHS = {}


def _g(ch, w, contours):
    GLYPHS[ch] = (w, contours)


_g("A", 8.6, [TLINE(4.3, -9.8, 0.7, 0, SW_), TLINE(4.3, -9.8, 7.9, 0, SW_),
              R(2.5, -4.4, 6.1, -3.0), R(0.0, -0.9, 1.8, 0),
              R(6.8, -0.9, 8.6, 0)])
_g("B", 7.6, STEM(1.55, -10, 0) + [
    R(1.6, -10, 6.2, -8.5), R(1.6, -5.6, 5.8, -4.4), R(1.6, -1.5, 6.2, 0),
    ARCBAND(2.0, -7.4, 4.9, 2.6, 1.5, -90, 90),
    ARCBAND(2.0, -2.8, 5.0, 2.8, 1.5, -90, 90)])
_g("C", 7.8, [ARCBAND(4.2, -5.0, 3.8, 5.0, SW_, 55, 305),
              R(5.6, -10, 7.6, -8.8), R(5.6, -1.2, 7.6, 0)])
_g("D", 8.0, STEM(1.55, -10, 0) + [
    R(1.6, -10, 6.0, -8.5), R(1.6, -1.5, 6.0, 0),
    ARCBAND(2.0, -5.0, 5.6, 5.0, 1.6, -90, 90)])
_g("E", 7.2, STEM(1.55, -10, 0) + [
    R(1.6, -10, 7.2, -8.5), R(1.6, -5.7, 6.4, -4.3), R(1.6, -1.5, 7.2, 0)])
_g("F", 6.8, STEM(1.55, -10, 0) + [
    R(1.6, -10, 6.8, -8.5), R(1.6, -5.7, 6.0, -4.3)])
_g("G", 8.2, [ARCBAND(4.3, -5.0, 3.9, 5.0, SW_, 55, 305),
              R(5.6, -10, 7.6, -8.8), R(5.6, -1.2, 7.6, 0),
              R(4.6, -5.8, 8.0, -4.4), R(6.7, -5.8, 8.0, 0)])
_g("H", 8.0, STEM(1.55, -10, 0) + STEM(6.45, -10, 0) +
   [R(2.4, -5.7, 5.6, -4.3)])
_g("I", 3.6, STEM(1.8, -10, 0))
_g("J", 6.0, STEM(4.6, -10, -1.0, sbot=False) + [
    ARCBAND(3.6, -1.0, 2.8, 2.2, 1.6, 0, 180)])
_g("K", 8.2, STEM(1.55, -10, 0) + [
    TLINE(3.0, -4.6, 7.6, -10, SW_), TLINE(3.6, -4.6, 8.0, 0, SW_),
    R(6.9, -0.9, 8.2, 0), R(6.7, -10, 8.0, -9.0)])
_g("L", 6.8, STEM(1.55, -10, 0) + [R(1.6, -1.5, 6.8, 0)])
_g("M", 10.6, STEM(1.55, -10, 0) + STEM(9.05, -10, 0) + [
    TLINE(1.55, -10, 5.3, -3.4, 1.6), TLINE(9.05, -10, 5.3, -3.4, 1.6)])
_g("N", 8.4, STEM(1.55, -10, 0) + STEM(6.85, -10, 0) + [
    TLINE(2.4, -10, 6.0, 0, 1.6)])
_g("O", 8.4, [ELL(4.2, -5.0, 4.2, 5.0), ELH(4.2, -5.0, 2.5, 3.3)])
_g("P", 7.4, STEM(1.55, -10, 0) + [
    R(1.6, -10, 6.0, -8.5), R(1.6, -5.6, 5.4, -4.4),
    ARCBAND(2.0, -7.4, 4.8, 2.6, 1.5, -90, 90)])
_g("Q", 8.4, [ELL(4.2, -5.0, 4.2, 5.0), ELH(4.2, -5.0, 2.5, 3.3),
              TLINE(5.6, -1.6, 8.2, 1.2, 1.4)])
_g("R", 7.8, STEM(1.55, -10, 0) + [
    R(1.6, -10, 6.0, -8.5), R(1.6, -5.6, 5.4, -4.4),
    ARCBAND(2.0, -7.4, 4.8, 2.6, 1.5, -90, 90),
    TLINE(3.4, -4.8, 7.6, 0, 1.6)])
# S: two stacked curves joined by a short middle sweep (down-right, the
# opposite direction to a 2's long diagonal). No flat base, no long diagonal.
_g("S", 7.8, [ARCBAND(3.9, -7.5, 3.5, 2.5, 1.6, 25, -205),
              ARCBAND(3.9, -2.5, 3.5, 2.5, 1.6, -25, 205),
              TLINE(0.9, -6.3, 7.0, -3.7, 1.6)])
_g("T", 7.6, [R(0, -10, 7.6, -8.5)] + STEM(3.8, -9.2, 0, stop=False))
_g("U", 8.0, STEM(1.55, -10, -0.6, sbot=False) + STEM(6.45, -10, -0.6, sbot=False) + [
    ARCBAND(4.0, -1.0, 3.2, 2.2, 1.6, 0, 180)])
_g("V", 8.4, [TLINE(0.9, -10, 4.2, 0, SW_), TLINE(7.5, -10, 4.2, 0, SW_),
              R(0.1, -10, 1.9, -9.0), R(6.5, -10, 8.3, -9.0)])
_g("W", 11.6, [TLINE(0.9, -10, 3.0, 0, 1.6), TLINE(5.8, -10, 3.0, 0, 1.6),
               TLINE(5.8, -10, 8.6, 0, 1.6), TLINE(10.7, -10, 8.6, 0, 1.6)])
_g("X", 8.2, [TLINE(0.8, -10, 7.4, 0, SW_), TLINE(7.4, -10, 0.8, 0, SW_),
              R(0.1, -10, 1.7, -9.0), R(6.5, -10, 8.1, -9.0),
              R(0.1, -1.0, 1.7, 0), R(6.5, -1.0, 8.1, 0)])
_g("Y", 8.0, [TLINE(0.9, -10, 4.0, -4.2, SW_), TLINE(7.1, -10, 4.0, -4.2, SW_)] +
   STEM(4.0, -4.6, 0, stop=False))
_g("Z", 7.6, [R(0, -10, 7.6, -8.5), TLINE(7.0, -9.2, 0.6, -0.8, 1.6),
              R(0, -1.5, 7.6, 0)])

# ---- digits: 2 = curved hook at top ONLY + straight diagonal + flat base.
# S and 2 are unmistakably different. 5 is not like S (flat top + stem).
# 1 has a slanted tick and a base serif; 0 is narrower than O.
_g("0", 7.2, [ELL(3.6, -5.0, 3.6, 5.0), ELH(3.6, -5.0, 2.0, 3.4)])
_g("1", 5.0, [TLINE(1.6, -8.0, 3.6, -10, 1.6)] +
   STEM(3.6, -10, 0, w=1.8, stop=False) + [R(1.2, -1.0, 5.0, 0)])
_g("2", 7.6, [ARCBAND(3.8, -7.0, 3.4, 3.0, SW_, 180, 360),
              R(0.1, -7.9, 1.4, -5.8),
              TLINE(7.2, -7.0, 1.0, -0.8, SW_), R(0.6, -1.5, 7.4, 0)])
_g("3", 7.6, [ARCBAND(2.2, -7.4, 4.6, 2.6, 1.6, -90, 90),
              ARCBAND(2.2, -2.6, 4.8, 2.6, 1.6, -90, 90)])
_g("4", 7.8, [TLINE(5.6, -10, 0.8, -2.6, 1.6), R(0.6, -3.6, 7.2, -2.2)] +
   STEM(6.4, -10, 0, w=1.8, stop=False))
_g("5", 7.6, [R(0.6, -10, 7.2, -8.5), R(0.6, -10, 2.3, -5.0),
              ARCBAND(3.9, -2.6, 3.4, 2.6, 1.6, -90, 210)])
_g("6", 7.6, [ELL(3.8, -2.7, 3.3, 2.7), ELH(3.8, -2.7, 1.8, 1.4),
              TLINE(6.4, -9.9, 1.4, -2.8, 1.6), R(5.2, -10, 7.0, -8.6)])
_g("7", 7.4, [R(0.4, -10, 7.4, -8.5), TLINE(6.8, -9.2, 2.2, 0, SW_)])
_g("8", 7.8, [ELL(3.9, -7.4, 3.2, 2.6), ELH(3.9, -7.4, 1.7, 1.3),
              ELL(3.9, -2.6, 3.5, 2.6), ELH(3.9, -2.6, 1.9, 1.3)])
_g("9", 7.6, [ELL(3.8, -7.3, 3.3, 2.7), ELH(3.8, -7.3, 1.8, 1.4),
              TLINE(1.2, -0.1, 6.6, -7.0, 1.6), R(0.8, -10, 2.6, -8.6)])

# ---- lowercase (x-height 7, ascender -10, descender +3) ----
_g("a", 7.0, [ELL(3.4, -3.5, 3.2, 3.5), ELH(3.4, -3.5, 1.7, 2.0),
              R(5.9, -7.2, 7.0, 0), R(5.3, -7.4, 7.0, -6.4)])
_g("b", 6.8, [R(0.7, -10, 2.4, 0), R(0.0, -10, 3.1, -9.0),
              R(0.0, -1.0, 3.1, 0), ELL(4.2, -3.5, 2.8, 3.5),
              ELH(4.2, -3.5, 1.4, 2.0)])
_g("c", 6.6, [ARCBAND(3.5, -3.5, 3.1, 3.5, 1.5, 55, 305),
              R(5.0, -7.0, 6.6, -6.0), R(5.0, -1.0, 6.6, 0)])
_g("d", 6.8, [ELL(2.9, -3.5, 2.7, 3.5), ELH(2.9, -3.5, 1.3, 2.0),
              R(5.2, -10, 6.8, 0), R(4.5, -10, 6.8, -9.0),
              R(4.5, -1.0, 6.8, 0)])
_g("e", 6.6, [ELL(3.3, -3.5, 3.1, 3.5), ELH(3.3, -3.8, 1.7, 1.9),
              R(0.2, -4.3, 6.4, -2.9)])
_g("f", 5.2, [R(1.6, -10, 3.2, 0),
              ARCBAND(2.4, -8.2, 2.2, 1.8, 1.5, 180, 360),
              R(0.6, -6.6, 5.2, -5.4)])
_g("g", 7.0, [ELL(3.4, -3.5, 3.2, 3.5), ELH(3.4, -3.5, 1.7, 2.0),
              R(5.9, -7.0, 7.0, -0.5), R(5.6, -7.2, 7.0, -6.2),
              ARCBAND(3.6, 0.0, 3.0, 2.8, 1.5, -10, 190)])
_g("h", 7.0, [R(0.7, -10, 2.4, 0), R(0.0, -10, 3.1, -9.0),
              R(0.0, -1.0, 3.1, 0),
              ARCBAND(4.4, -3.0, 2.6, 4.0, 1.5, 180, 360),
              R(5.6, -6.4, 7.0, 0), R(5.0, -1.0, 7.0, 0)])
_g("i", 3.0, [R(0.9, -9.6, 2.1, -8.4), R(0.7, -7.0, 2.3, 0),
              R(0.1, -0.9, 2.9, 0)])
_g("j", 3.4, [R(1.1, -9.6, 2.3, -8.4), R(1.1, -7.0, 2.5, -0.6),
              ARCBAND(1.8, -0.4, 1.6, 2.0, 1.4, 0, 160)])
_g("k", 7.0, [R(0.7, -10, 2.4, 0), R(0.0, -10, 3.1, -9.0),
              R(0.0, -1.0, 3.1, 0), TLINE(3.0, -3.6, 6.4, -7.0, 1.5),
              TLINE(3.6, -3.6, 6.8, 0, 1.5)])
_g("l", 3.2, [R(0.7, -10, 2.3, 0), R(0.1, -0.9, 3.1, 0)])
_g("m", 10.6, [R(0.7, -7, 2.4, 0), R(0.0, -7, 3.1, -6.0),
               R(0.0, -1.0, 3.1, 0),
               ARCBAND(4.5, -3.0, 2.5, 4.0, 1.5, 180, 360),
               R(5.9, -6.4, 7.3, 0), R(5.3, -1.0, 7.3, 0),
               ARCBAND(8.3, -3.0, 2.3, 4.0, 1.5, 180, 360),
               R(9.3, -6.4, 10.6, 0), R(9.3, -1.0, 10.6, 0)])
_g("n", 7.0, [R(0.7, -7, 2.4, 0), R(0.0, -7, 3.1, -6.0),
              R(0.0, -1.0, 3.1, 0),
              ARCBAND(4.4, -3.0, 2.6, 4.0, 1.5, 180, 360),
              R(5.6, -6.4, 7.0, 0), R(5.0, -1.0, 7.0, 0)])
_g("o", 6.8, [ELL(3.4, -3.5, 3.2, 3.5), ELH(3.4, -3.5, 1.7, 2.0)])
_g("p", 6.8, [R(0.7, -7, 2.4, 3.2), R(0.0, -7, 3.1, -6.0),
              R(0.1, 2.3, 2.9, 3.2), ELL(4.2, -3.5, 2.8, 3.5),
              ELH(4.2, -3.5, 1.4, 2.0)])
_g("q", 6.8, [ELL(2.9, -3.5, 2.7, 3.5), ELH(2.9, -3.5, 1.3, 2.0),
              R(5.2, -7, 6.8, 3.2), R(4.5, -7, 6.8, -6.0),
              R(5.0, 2.3, 6.8, 3.2)])
_g("r", 4.6, [R(0.7, -7, 2.4, 0), R(0.0, -7, 3.1, -6.0),
              R(0.0, -1.0, 3.1, 0),
              ARCBAND(2.4, -4.6, 2.2, 2.4, 1.5, 180, 330)])
_g("s", 6.4, [ARCBAND(3.2, -5.3, 2.9, 1.9, 1.4, 25, -205),
              ARCBAND(3.2, -1.8, 2.9, 1.9, 1.4, -25, 205),
              TLINE(0.7, -4.4, 5.7, -2.7, 1.4)])
_g("t", 4.6, [R(1.3, -9, 2.9, 0), R(0.2, -5.6, 4.6, -4.4),
              R(1.3, -1.0, 4.2, 0)])
_g("u", 7.0, [R(0.7, -7, 2.3, -0.8), R(0.0, -7, 3.0, -6.0),
              ARCBAND(3.9, -1.2, 2.4, 2.0, 1.5, 0, 180),
              R(5.6, -7, 7.0, 0), R(5.0, -1.0, 7.0, 0)])
_g("v", 7.2, [TLINE(0.7, -7, 3.6, 0, 1.5), TLINE(6.5, -7, 3.6, 0, 1.5)])
_g("w", 10.0, [TLINE(0.6, -7, 2.6, 0, 1.4), TLINE(5.0, -7, 2.6, 0, 1.4),
               TLINE(5.0, -7, 7.4, 0, 1.4), TLINE(9.4, -7, 7.4, 0, 1.4)])
_g("x", 6.8, [TLINE(0.7, -7, 6.1, 0, 1.5), TLINE(6.1, -7, 0.7, 0, 1.5)])
_g("y", 7.0, [TLINE(0.7, -7, 3.5, -1.6, 1.5), TLINE(6.3, -7, 3.5, -1.6, 1.5),
              TLINE(3.5, -1.6, 1.6, 3.0, 1.5)])
_g("z", 6.4, [R(0.4, -7, 6.4, -5.7), TLINE(5.9, -6.3, 0.9, -0.7, 1.4),
              R(0.4, -1.3, 6.4, 0)])

# ---- punctuation ----
_g(".", 3.0, [ELL(1.5, -0.6, 0.8, 0.7)])
_g(",", 3.0, [ELL(1.5, -0.6, 0.8, 0.7), TLINE(1.9, -0.2, 0.9, 2.2, 1.1)])
_g(":", 3.0, [ELL(1.5, -7.6, 0.8, 0.8), ELL(1.5, -0.6, 0.8, 0.8)])
_g(";", 3.0, [ELL(1.5, -7.6, 0.8, 0.8), ELL(1.5, -0.6, 0.8, 0.7),
              TLINE(1.9, -0.2, 0.9, 2.2, 1.1)])
_g("!", 3.2, [R(1.0, -10, 2.2, -3.0), ELL(1.6, -1.0, 0.8, 0.9)])
_g("?", 6.4, [ARCBAND(3.2, -7.4, 2.8, 2.6, 1.5, 150, 390),
              TLINE(5.6, -6.1, 3.4, -3.4, 1.5), R(2.6, -3.6, 3.8, -2.4),
              ELL(3.2, -1.0, 0.8, 0.9)])
_g("'", 2.6, [TLINE(1.6, -10, 0.9, -6.8, 1.3)])
_g("\u2019", 2.6, [TLINE(1.6, -10, 0.9, -6.8, 1.3)])
_g('"', 5.0, [TLINE(1.6, -10, 0.9, -6.8, 1.3),
              TLINE(4.2, -10, 3.5, -6.8, 1.3)])
_g("-", 4.0, [R(0.4, -4.6, 3.6, -3.4)])
_g("\u2013", 6.0, [R(0.4, -4.6, 5.6, -3.4)])
_g("\u2014", 8.0, [R(0.4, -4.6, 7.6, -3.4)])
_g("\u2022", 5.0, [ELL(2.5, -5.0, 1.7, 1.7)])
_g("(", 4.0, [ARCBAND(4.6, -5.0, 3.4, 5.0, 1.4, 110, 250)])
_g(")", 4.0, [ARCBAND(-0.6, -5.0, 3.4, 5.0, 1.4, -70, 70)])
_g("$", 7.6, [ARCBAND(3.9, -7.5, 3.5, 2.5, 1.6, 25, -205),
              ARCBAND(3.9, -2.5, 3.5, 2.5, 1.6, -25, 205),
              TLINE(0.9, -6.3, 7.0, -3.7, 1.6), R(3.4, -10.6, 4.2, 0.6)])
_g("%", 10.0, [ELL(2.6, -8.0, 2.2, 2.2), ELH(2.6, -8.0, 1.0, 1.0),
               ELL(7.4, -2.0, 2.2, 2.2), ELH(7.4, -2.0, 1.0, 1.0),
               TLINE(8.6, -10, 1.4, 0, 1.4)])
_g("&", 8.0, [ELL(3.6, -7.2, 2.4, 2.4), ELH(3.6, -7.2, 1.2, 1.2),
              TLINE(5.6, -5.2, 1.2, 0, 1.5),
              ARCBAND(4.0, -2.4, 3.0, 2.4, 1.5, -40, 200)])
_g("/", 5.0, [TLINE(1.0, 0.5, 4.0, -10.5, 1.5)])
_g("+", 7.0, [R(0.8, -6.6, 6.2, -3.4), R(2.8, -8.6, 4.2, -1.4)])
_g("=", 7.0, [R(0.8, -7.2, 6.2, -5.8), R(0.8, -4.2, 6.2, -2.8)])
_g("#", 8.0, [R(2.2, -10, 3.4, 0), R(5.0, -10, 6.2, 0),
              R(0.6, -7.6, 7.4, -6.2), R(0.6, -3.8, 7.4, -2.4)])
_g("*", 6.0, [R(2.5, -10, 3.5, -1.0), TLINE(0.4, -8.6, 5.6, -2.4, 1.2),
              TLINE(5.6, -8.6, 0.4, -2.4, 1.2)])
_g(" ", 0.0, [])


def glyph_advance(ch):
    """Advance in font units: ink width + the ONE fixed tracking."""
    if ch == " ":
        return SPACE_U
    g = GLYPHS.get(ch)
    if g is None:
        return 6.0 + TRACK_U
    return g[0] + TRACK_U


def check_glyphs():
    """Verify every glyph's ink stays inside [0, width]; report drift."""
    bad = []
    for ch, (w, contours) in sorted(GLYPHS.items()):
        for pts in contours:
            xs = [p[0] for p in pts]
            ys = [p[1] for p in pts]
            if min(xs) < -0.6 or max(xs) > w + 0.6 or min(ys) < -11.2 \
                    or max(ys) > 3.6:
                bad.append((ch, round(min(xs), 2), round(max(xs), 2), w,
                            round(min(ys), 2), round(max(ys), 2)))
    return bad

# ---------------------------------------------------------------- text
def text_width(text, cap):
    """Width in final px, using exactly the fixed advances."""
    unit = cap / 10.0
    return sum(glyph_advance(ch) for ch in text) * unit


def draw_text(cv, x, baseline, cap, col, text, bold=False):
    """Draw text; pen advances by the fixed per-glyph advance only.
    Returns the x position after the last glyph."""
    unit = cap / 10.0
    pen = x
    offs = [(0.0, 0.0), (0.5, 0.0)] if bold else [(0.0, 0.0)]
    for ch in text:
        if ch == " ":
            pen += SPACE_U * unit
            continue
        g = GLYPHS.get(ch)
        if g is None:
            pen += glyph_advance(ch) * unit
            continue
        w, contours = g
        for (ox, oy) in offs:
            cv.polys([[(pen + (px + ox) * unit, baseline + (py + oy) * unit)
                       for (px, py) in pts] for pts in contours], col)
        pen += (w + TRACK_U) * unit
    return pen


def draw_centered(cv, cx, baseline, cap, col, text, bold=False):
    draw_text(cv, cx - text_width(text, cap) / 2.0, baseline, cap, col,
              text, bold=bold)


def fit_cap(text, max_cap, max_w, min_cap=4.0):
    """Largest cap height (<= max_cap) that fits max_w, using fixed advances."""
    cap = max_cap
    while cap > min_cap and text_width(text, cap) > max_w:
        cap -= 0.25
    return cap


def wrap(text, max_w, cap):
    """Greedy word wrap; breaks ONLY at spaces, never inside a word."""
    unit = cap / 10.0
    words = text.split(" ")
    lines, cur = [], ""
    for wd in words:
        trial = wd if not cur else cur + " " + wd
        if text_width(trial, cap) <= max_w or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = wd
    if cur:
        lines.append(cur)
    return lines


def draw_para(cv, x, y_top, max_w, cap, col, text, lh=None, bold=False):
    """Draw wrapped paragraph; returns y just below the last line."""
    lh = lh or cap * 1.32
    lines = wrap(text, max_w, cap)
    y = y_top
    for ln in lines:
        draw_text(cv, x, y + cap, cap, col, ln, bold=bold)
        y += lh
    return y


# ---------------------------------------------------------------- 3D art
def shadow_ellipse(cv, cx, cy, rx, ry, col=(0, 0, 0)):
    cv.ellipse(cx, cy, rx, ry, col)


def building(cv, x, y_base, w, h, front, side, roof=None, windows=None,
             win_col=(255, 240, 170), side_w=7.0):
    """A 3D block: front face, darker side face, roof, lit windows,
    a cast shadow and a highlight strip on the front's left edge."""
    shadow_ellipse(cv, x + w / 2 + 2, y_base + 2, w * 0.62, 3.0)
    # side face (darker), at least 6px wide
    cv.poly([(x + w, y_base - h), (x + w + side_w, y_base - h - side_w * 0.55),
             (x + w + side_w, y_base - side_w * 0.55), (x + w, y_base)],
            side)
    # roof
    if roof is not None:
        cv.poly([(x, y_base - h), (x + w, y_base - h),
                 (x + w + side_w, y_base - h - side_w * 0.55),
                 (x + side_w, y_base - h - side_w * 0.55)], roof)
    # front face with vertical gradient shading
    cv.vgrad(x, y_base - h, x + w, y_base, front, shade(front, 0.82), 10)
    # highlight strip on the front's lit edge
    cv.fill_rect(x + 1.5, y_base - h + 2, x + 4.5, y_base - 2,
                 shade(front, 1.25))
    if windows:
        cols, rows, ww, wh, gx, gy = windows
        for r in range(rows):
            for c in range(cols):
                wx = x + gx + c * (ww + gx)
                wy = y_base - h + gy + r * (wh + gy)
                if wx + ww <= x + w - 3 and wy + wh <= y_base - 3:
                    cv.fill_rect(wx, wy, wx + ww, wy + wh, win_col)


def tree(cv, x, y_base, s=1.0):
    cv.fill_rect(x - 1.2 * s, y_base - 8 * s, x + 1.2 * s, y_base,
                 (110, 70, 40))
    cv.circle(x, y_base - 11 * s, 5.5 * s, (46, 140, 70))
    cv.circle(x - 3.5 * s, y_base - 8 * s, 4.0 * s, (60, 165, 85))
    cv.circle(x + 3.5 * s, y_base - 8 * s, 4.0 * s, (38, 120, 60))
    cv.circle(x - 1.5 * s, y_base - 13 * s, 3.0 * s, (90, 190, 110))


def person(cv, x, y_base, shirt, pants=(30, 30, 40), s=1.0):
    cv.circle(x, y_base - 13 * s, 2.6 * s, (232, 190, 150))
    cv.fill_rect(x - 2.2 * s, y_base - 10.5 * s, x + 2.2 * s, y_base - 4 * s,
                 shirt)
    cv.fill_rect(x - 2.0 * s, y_base - 4 * s, x - 0.2 * s, y_base, pants)
    cv.fill_rect(x + 0.2 * s, y_base - 4 * s, x + 2.0 * s, y_base, pants)


def sun(cv, x, y, r=9.0):
    cv.circle(x, y, r + 3.5, (255, 225, 120))
    cv.circle(x, y, r, (255, 205, 60))
    cv.circle(x - r * 0.3, y - r * 0.3, r * 0.45, (255, 240, 170))


def cloud_burst(cv, x, y, s=1.0):
    cv.circle(x, y, 9 * s, (90, 90, 95))
    cv.circle(x - 8 * s, y + 3 * s, 7 * s, (110, 110, 115))
    cv.circle(x + 8 * s, y + 3 * s, 7 * s, (105, 105, 110))
    cv.circle(x, y + 2 * s, 6 * s, (255, 170, 40))
    cv.circle(x - 3 * s, y + 4 * s, 4 * s, (255, 205, 90))
    cv.circle(x + 3 * s, y + 4 * s, 4 * s, (255, 190, 60))

# ---------------------------------------------------------------- scenes
def _clip(cv, x, y, w, h):
    old = cv.clip
    cv.clip = (int(x * SS), int(y * SS), int((x + w) * SS),
               int((y + h) * SS))
    return old


def _sky(cv, x, y, w, h, top, bot, ground_col, gy=0.78):
    cv.vgrad(x, y, x + w, y + h * gy, top, bot, 14)
    cv.fill_rect(x, y + h * gy, x + w, y + h, ground_col)


def scene_kunar(cv, x, y, w, h):
    old = _clip(cv, x, y, w, h)
    _sky(cv, x, y, w, h, (168, 208, 238), (214, 232, 244), (140, 190, 110))
    sun(cv, x + 26, y + 16, 8)
    building(cv, x + 12, y + h * 0.80, 62, 34, (238, 222, 170),
             (190, 168, 120), roof=(196, 60, 55),
             windows=(4, 2, 6, 7, 5, 6))
    building(cv, x + 78, y + h * 0.80, 46, 26, (222, 214, 198),
             (175, 168, 150), roof=(120, 120, 125),
             windows=(3, 2, 5, 6, 5, 5))
    cloud_burst(cv, x + w - 30, y + 34, 1.0)
    tree(cv, x + w - 62, y + h * 0.80, 0.9)
    person(cv, x + 30, y + h * 0.80, (180, 40, 40))
    person(cv, x + 42, y + h * 0.80, (40, 60, 140))
    cv.clip = old


def scene_taipei(cv, x, y, w, h):
    old = _clip(cv, x, y, w, h)
    _sky(cv, x, y, w, h, (150, 196, 232), (205, 226, 240), (120, 122, 128),
         gy=0.84)
    building(cv, x + 10, y + h * 0.86, 34, 52, (120, 138, 168),
             (82, 96, 128), roof=(70, 80, 100),
             windows=(3, 4, 5, 6, 4, 6))
    building(cv, x + 52, y + h * 0.86, 30, 66, (96, 116, 152),
             (66, 80, 112), roof=(60, 70, 90),
             windows=(2, 5, 5, 6, 4, 6))
    building(cv, x + 90, y + h * 0.86, 40, 78, (130, 148, 178),
             (88, 102, 134), roof=(75, 86, 106),
             windows=(3, 6, 6, 6, 4, 6))
    building(cv, x + 138, y + h * 0.86, 34, 46, (110, 128, 158),
             (76, 90, 120), roof=(66, 76, 96),
             windows=(3, 3, 5, 6, 4, 6))
    building(cv, x + 180, y + h * 0.86, 30, 58, (122, 140, 170),
             (84, 98, 130), roof=(72, 82, 102),
             windows=(2, 4, 5, 6, 4, 6))
    tree(cv, x + w - 14, y + h * 0.86, 0.9)
    person(cv, x + 22, y + h * 0.86, (180, 40, 40))
    person(cv, x + 32, y + h * 0.86, (40, 60, 140))
    cv.clip = old


def scene_melbourne(cv, x, y, w, h):
    old = _clip(cv, x, y, w, h)
    _sky(cv, x, y, w, h, (160, 202, 236), (212, 230, 242), (140, 190, 110))
    # parliament: cream front, red pitched roof, blue dome, columns
    bx, bw, bh = x + 34, 168, 44
    by = y + h * 0.80
    shadow_ellipse(cv, bx + bw / 2, by + 2, bw * 0.6, 3.0)
    cv.poly([(bx, by - bh), (bx + bw, by - bh),
             (bx + bw + 8, by - bh - 4), (bx + 8, by - bh - 4)],
            (150, 130, 105))
    cv.poly([(bx, by - bh), (bx + bw / 2, by - bh - 26),
             (bx + bw, by - bh)], (200, 55, 48))
    cv.poly([(bx + bw / 2, by - bh - 26), (bx + bw / 2 + 16, by - bh - 26),
             (bx + bw / 2 + 16, by - bh - 8), (bx + bw / 2, by - bh - 8)],
            (150, 40, 38))
    cv.vgrad(bx, by - bh, bx + bw, by, (240, 228, 200), (205, 190, 160), 8)
    for i in range(6):
        cxp = bx + 14 + i * 26
        cv.fill_rect(cxp, by - bh + 6, cxp + 7, by - 3, (250, 242, 220))
        cv.fill_rect(cxp, by - bh + 6, cxp + 2, by - 3, (255, 250, 235))
    cv.circle(bx + bw / 2 + 26, by - bh - 30, 10, (90, 120, 160))
    cv.circle(bx + bw / 2 + 23, by - bh - 33, 4, (140, 175, 210))
    tree(cv, x + 14, by, 1.0)
    tree(cv, x + w - 16, by, 1.0)
    person(cv, bx + 40, by, (180, 40, 40))
    person(cv, bx + 130, by, (40, 60, 140))
    cv.clip = old


def scene_hagway(cv, x, y, w, h):
    old = _clip(cv, x, y, w, h)
    _sky(cv, x, y, w, h, (232, 170, 120), (245, 214, 170), (140, 190, 110))
    # jet in the sky
    jx, jy = x + 30, y + 18
    cv.poly([(jx, jy), (jx + 46, jy + 6), (jx + 40, jy + 12),
             (jx + 6, jy + 10)], (60, 70, 90))
    cv.poly([(jx + 30, jy + 2), (jx + 38, jy - 6), (jx + 42, jy + 4)],
            (80, 90, 110))
    cv.poly([(jx + 46, jy + 6), (jx + 58, jy + 4), (jx + 48, jy + 12)],
            (50, 60, 80))
    building(cv, x + 14, y + h * 0.80, 56, 22, (226, 214, 190),
             (180, 168, 145), roof=(150, 140, 125),
             windows=(4, 1, 6, 6, 5, 5))
    cloud_burst(cv, x + w - 32, y + 40, 0.9)
    tree(cv, x + w - 60, y + h * 0.80, 0.85)
    person(cv, x + 92, y + h * 0.80, (180, 40, 40))
    cv.clip = old


def scene_kyiv(cv, x, y, w, h):
    old = _clip(cv, x, y, w, h)
    _sky(cv, x, y, w, h, (18, 28, 66), (48, 62, 110), (70, 74, 82), gy=0.84)
    cv.circle(x + w - 26, y + 14, 7, (240, 238, 220))
    cv.circle(x + w - 28, y + 12, 3, (255, 255, 245))
    building(cv, x + 8, y + h * 0.86, 36, 46, (52, 62, 96),
             (32, 40, 66), roof=(28, 34, 58),
             windows=(3, 4, 5, 6, 4, 6))
    building(cv, x + 50, y + h * 0.86, 30, 60, (62, 72, 108),
             (38, 46, 76), roof=(32, 38, 64),
             windows=(2, 5, 5, 6, 4, 6))
    building(cv, x + 86, y + h * 0.86, 40, 52, (48, 58, 92),
             (30, 38, 62), roof=(26, 32, 54),
             windows=(3, 4, 6, 6, 4, 6))
    building(cv, x + 132, y + h * 0.86, 34, 66, (58, 68, 104),
             (36, 44, 72), roof=(30, 36, 60),
             windows=(3, 5, 5, 6, 4, 6))
    building(cv, x + 172, y + h * 0.86, 26, 40, (50, 60, 94),
             (31, 39, 64), roof=(27, 33, 56),
             windows=(2, 3, 5, 6, 4, 6))
    # small drone with lights
    cv.fill_rect(x + 96, y + 12, x + 106, y + 15, (200, 200, 210))
    cv.circle(x + 98, y + 13, 2.0, (255, 90, 60))
    cv.circle(x + 104, y + 13, 2.0, (120, 255, 140))
    cv.clip = old


def scene_gaza(cv, x, y, w, h):
    old = _clip(cv, x, y, w, h)
    _sky(cv, x, y, w, h, (165, 205, 236), (212, 230, 242), (140, 190, 110))
    building(cv, x + 16, y + h * 0.80, 96, 34, (245, 244, 238),
             (200, 198, 190), roof=(200, 60, 55),
             windows=(7, 2, 6, 7, 5, 6))
    # red cross on the hospital front
    cxp, cyp = x + 64, y + h * 0.80 - 22
    cv.fill_rect(cxp - 9, cyp - 3, cxp + 9, cyp + 3, (200, 40, 40))
    cv.fill_rect(cxp - 3, cyp - 9, cxp + 3, cyp + 9, (200, 40, 40))
    building(cv, x + 118, y + h * 0.80, 52, 24, (232, 230, 222),
             (190, 188, 180), roof=(120, 120, 125),
             windows=(4, 1, 6, 6, 5, 5))
    tree(cv, x + w - 16, y + h * 0.80, 0.9)
    person(cv, x + 34, y + h * 0.80, (40, 60, 140))
    person(cv, x + 46, y + h * 0.80, (180, 40, 40))
    person(cv, x + 128, y + h * 0.80, (60, 60, 60))
    cv.clip = old


def scene_riyadh(cv, x, y, w, h):
    old = _clip(cv, x, y, w, h)
    _sky(cv, x, y, w, h, (155, 198, 234), (208, 228, 241), (120, 122, 128),
         gy=0.84)
    building(cv, x + 10, y + h * 0.86, 36, 48, (226, 205, 165),
             (180, 160, 122), roof=(140, 120, 90),
             windows=(3, 4, 5, 6, 4, 6))
    building(cv, x + 54, y + h * 0.86, 30, 64, (236, 216, 178),
             (188, 168, 132), roof=(150, 130, 100),
             windows=(2, 5, 5, 6, 4, 6))
    building(cv, x + 92, y + h * 0.86, 38, 42, (222, 200, 160),
             (176, 156, 118), roof=(138, 118, 88),
             windows=(3, 3, 5, 6, 4, 6))
    building(cv, x + 138, y + h * 0.86, 34, 56, (232, 210, 170),
             (184, 164, 126), roof=(146, 126, 96),
             windows=(3, 4, 5, 6, 4, 6))
    # intercept trail
    cv.poly([(x + 150, y + 8), (x + 176, y + 26), (x + 172, y + 30),
             (x + 146, y + 12)], (255, 255, 255))
    cv.circle(x + 178, y + 28, 4, (255, 180, 60))
    cv.circle(x + 178, y + 28, 2, (255, 230, 150))
    person(cv, x + 26, y + h * 0.86, (40, 60, 140))
    cv.clip = old


def scene_newyork_shop(cv, x, y, w, h):
    old = _clip(cv, x, y, w, h)
    _sky(cv, x, y, w, h, (165, 205, 236), (212, 230, 242), (120, 122, 128),
         gy=0.84)
    bx, by, bw, bh = x + 8, y + h * 0.86, 176, 30
    shadow_ellipse(cv, bx + bw / 2, by + 2, bw * 0.6, 3.0)
    cv.vgrad(bx, by - bh, bx + bw, by, (242, 236, 224), (208, 200, 186), 8)
    cv.poly([(bx + bw, by - bh), (bx + bw + 7, by - bh - 4),
             (bx + bw + 7, by - 4), (bx + bw, by)], (180, 172, 158))
    for i, ax in enumerate((16, 62, 108, 150)):
        cv.poly([(bx + ax, by - bh + 2), (bx + ax + 26, by - bh + 2),
                 (bx + ax + 26, by - bh + 12), (bx + ax, by - bh + 12)],
                (200, 55, 48) if i % 2 == 0 else (40, 90, 160))
    cv.fill_rect(bx + 20, by - 20, bx + 48, by - 2, (140, 195, 230))
    cv.fill_rect(bx + 66, by - 20, bx + 94, by - 2, (140, 195, 230))
    cv.fill_rect(bx + 118, by - 20, bx + 138, by - 2, (120, 90, 60))
    # shopping bags
    for i, bc in enumerate(((200, 40, 40), (40, 80, 180), (40, 160, 80))):
        bx2 = bx + 148 + i * 12
        cv.fill_rect(bx2, by - 10, bx2 + 9, by - 1, bc)
        cv.fill_rect(bx2 + 2, by - 13, bx2 + 7, by - 10, bc)
    person(cv, bx + 56, by, (180, 40, 40))
    cv.clip = old


def scene_entebbe(cv, x, y, w, h):
    old = _clip(cv, x, y, w, h)
    _sky(cv, x, y, w, h, (165, 205, 236), (212, 230, 242), (140, 190, 110))
    building(cv, x + 14, y + h * 0.80, 84, 30, (240, 238, 230),
             (195, 192, 184), roof=(60, 160, 90),
             windows=(6, 2, 6, 7, 5, 6))
    building(cv, x + 104, y + h * 0.80, 52, 20, (228, 226, 218),
             (185, 182, 174), roof=(60, 160, 90),
             windows=(4, 1, 6, 6, 5, 5))
    tree(cv, x + w - 16, y + h * 0.80, 0.9)
    person(cv, x + 40, y + h * 0.80, (40, 90, 160))
    person(cv, x + 52, y + h * 0.80, (180, 40, 40))
    person(cv, x + 116, y + h * 0.80, (60, 60, 60))
    cv.clip = old


def scene_falklands(cv, x, y, w, h):
    old = _clip(cv, x, y, w, h)
    _sky(cv, x, y, w, h, (165, 205, 236), (212, 230, 242), (70, 140, 200),
         gy=0.62)
    sea_y = y + h * 0.62
    cv.vgrad(x, sea_y, x + w, y + h, (80, 150, 210), (40, 100, 170), 8)
    cv.fill_rect(x + 10, sea_y + 8, x + 60, sea_y + 10, (255, 255, 255))
    cv.fill_rect(x + 120, sea_y + 16, x + 170, sea_y + 18, (255, 255, 255))
    # oil platform: legs, deck, derrick, crane
    px, py = x + 78, sea_y + 34
    cv.poly([(px - 26, py), (px - 14, py - 34), (px - 10, py - 34),
             (px - 18, py)], (60, 66, 74))
    cv.poly([(px + 26, py), (px + 14, py - 34), (px + 10, py - 34),
             (px + 18, py)], (60, 66, 74))
    cv.fill_rect(px - 30, py - 42, px + 30, py - 32, (90, 96, 106))
    cv.fill_rect(px - 30, py - 42, px + 30, py - 39, (130, 136, 146))
    cv.poly([(px - 6, py - 42), (px + 2, py - 42), (px + 8, py - 66),
             (px + 0, py - 66)], (70, 76, 86))
    cv.poly([(px + 8, py - 66), (px + 40, py - 58), (px + 38, py - 52),
             (px + 6, py - 60)], (80, 86, 96))
    cv.fill_rect(px - 22, py - 32, px - 8, py - 22, (255, 220, 120))
    cv.fill_rect(px + 10, py - 32, px + 24, py - 22, (255, 220, 120))
    cv.circle(px + 34, py - 44, 2.5, (255, 90, 60))
    # gulls
    for gx, gy in ((x + 24, y + 14), (x + 40, y + 20), (x + 150, y + 12)):
        cv.poly([(gx - 5, gy), (gx, gy - 3), (gx + 5, gy)], (40, 40, 50))
    sun(cv, x + w - 22, y + 16, 7)
    cv.clip = old


def scene_crete(cv, x, y, w, h):
    old = _clip(cv, x, y, w, h)
    _sky(cv, x, y, w, h, (165, 205, 236), (212, 230, 242), (70, 140, 200),
         gy=0.45)
    sea_y = y + h * 0.45
    cv.vgrad(x, sea_y, x + w, y + h, (80, 150, 210), (35, 95, 165), 10)
    sun(cv, x + w - 24, y + 14, 7)
    # rescue ship: red hull with darker side, white cabin, mast
    sx, sy = x + 34, sea_y + 30
    shadow_ellipse(cv, sx + 55, sy + 6, 62, 3.0)
    cv.poly([(sx, sy - 8), (sx + 110, sy - 8), (sx + 100, sy + 6),
             (sx + 10, sy + 6)], (205, 55, 45))
    cv.poly([(sx + 110, sy - 8), (sx + 118, sy - 5), (sx + 106, sy + 6),
             (sx + 100, sy + 6)], (150, 38, 32))
    cv.fill_rect(sx + 40, sy - 24, sx + 78, sy - 8, (245, 244, 238))
    cv.fill_rect(sx + 40, sy - 24, sx + 78, sy - 21, (255, 255, 255))
    cv.fill_rect(sx + 46, sy - 20, sx + 56, sy - 12, (140, 195, 230))
    cv.fill_rect(sx + 62, sy - 20, sx + 72, sy - 12, (140, 195, 230))
    cv.fill_rect(sx + 56, sy - 36, sx + 60, sy - 24, (70, 76, 86))
    cv.circle(sx + 58, sy - 38, 2.5, (255, 90, 60))
    # small lifeboat
    cv.poly([(sx + 122, sy + 2), (sx + 150, sy + 2), (sx + 144, sy + 9),
             (sx + 128, sy + 9)], (255, 180, 60))
    cv.poly([(sx + 150, sy + 2), (sx + 156, sy + 4), (sx + 148, sy + 9),
             (sx + 144, sy + 9)], (200, 130, 40))
    person(cv, sx + 132, sy + 2, (40, 60, 140))
    person(cv, sx + 142, sy + 2, (200, 200, 200))
    cv.fill_rect(x + 12, sea_y + 12, x + 44, sea_y + 14, (255, 255, 255))
    cv.fill_rect(x + 130, sea_y + 22, x + 168, sea_y + 24, (255, 255, 255))
    cv.clip = old


def scene_parade(cv, x, y, w, h):
    old = _clip(cv, x, y, w, h)
    _sky(cv, x, y, w, h, (165, 205, 236), (212, 230, 242), (120, 122, 128),
         gy=0.82)
    # balloons
    cv.ellipse(x + 52, y + 20, 16, 12, (205, 55, 45))
    cv.ellipse(x + 50, y + 18, 6, 4, (235, 120, 105))
    cv.fill_rect(x + 51, y + 32, x + 53, y + 46, (90, 90, 95))
    cv.ellipse(x + 138, y + 16, 13, 10, (60, 110, 200))
    cv.ellipse(x + 136, y + 14, 5, 3, (130, 175, 235))
    cv.fill_rect(x + 137, y + 26, x + 139, y + 40, (90, 90, 95))
    building(cv, x + 8, y + h * 0.84, 30, 34, (226, 205, 165),
             (180, 160, 122), roof=(140, 120, 90),
             windows=(2, 3, 5, 6, 4, 6))
    building(cv, x + 158, y + h * 0.84, 30, 40, (210, 200, 185),
             (168, 158, 142), roof=(130, 125, 115),
             windows=(2, 3, 5, 6, 4, 6))
    for i, (px, shirt) in enumerate(((70, (180, 40, 40)), (84, (40, 90, 160)),
                                     (98, (40, 160, 80)), (112, (200, 160, 40)),
                                     (126, (140, 60, 160)))):
        person(cv, x + px, y + h * 0.84, shirt, s=0.9)
    cv.clip = old


def scene_peru(cv, x, y, w, h):
    old = _clip(cv, x, y, w, h)
    _sky(cv, x, y, w, h, (165, 205, 236), (212, 230, 242), (120, 175, 105))
    # green mountains with shaded side faces
    cv.poly([(x + 4, y + h), (x + 62, y + 22), (x + 118, y + h)],
            (90, 160, 95))
    cv.poly([(x + 62, y + 22), (x + 118, y + h), (x + 92, y + h)],
            (60, 125, 70))
    cv.poly([(x + 96, y + h), (x + 148, y + 34), (x + 196, y + h)],
            (105, 175, 105))
    cv.poly([(x + 148, y + 34), (x + 196, y + h), (x + 172, y + h)],
            (70, 135, 78))
    cv.poly([(x + 54, y + 30), (x + 62, y + 22), (x + 70, y + 30)],
            (245, 245, 240))
    # helicopter
    hx, hy = x + 108, y + 20
    cv.fill_rect(hx - 34, hy - 3, hx + 34, hy - 1, (50, 60, 50))
    cv.poly([(hx - 26, hy), (hx + 26, hy), (hx + 18, hy + 12),
             (hx - 18, hy + 12)], (52, 92, 58))
    cv.poly([(hx + 26, hy), (hx + 30, hy + 2), (hx + 22, hy + 12),
             (hx + 18, hy + 12)], (36, 66, 42))
    cv.poly([(hx + 18, hy + 4), (hx + 44, hy + 2), (hx + 44, hy + 7),
             (hx + 18, hy + 9)], (52, 92, 58))
    cv.fill_rect(hx - 14, hy + 1, hx - 2, hy + 9, (160, 210, 230))
    cv.circle(hx - 20, hy + 13, 2.5, (40, 40, 40))
    cv.circle(hx + 12, hy + 13, 2.5, (40, 40, 40))
    cv.circle(hx + 44, hy + 4, 2.0, (200, 60, 50))
    # smoke wisp from the far slope
    cv.circle(x + 158, y + h - 22, 6, (200, 200, 200))
    cv.circle(x + 166, y + h - 28, 5, (215, 215, 215))
    cv.clip = old

# ---------------------------------------------------------------- data
TOP_LINE = ("THE WORLD IN ONE DAY \u2022 44 STORIES \u2022 10 REGIONS "
            "\u2022 13 DRAWN SCENES \u2022 18 SOURCES \u2014 EVERY ONE FROM "
            "SATURDAY 28 NOVEMBER 2026")
MASTHEAD = "Saturday 28 November 2026"
SUBHEAD = ("A blast beside an Afghan school kills 10 \u2022 Taiwan and "
           "Victoria vote \u2022 Black Friday takings hit a record $13.1bn")
UTC_LINE = ("SATURDAY IN UTC  01:24 Missile down \u2022 04:33 Kunar blast "
            "\u2022 06:29 Drones hit Kyiv \u2022 09:42 Myanmar strike "
            "\u2022 11:30 Bridge hit \u2022 13:20 Albanian landslides")

CHIPS = [("EUROPE 9", (47, 111, 208)), ("MIDDLE EAST 6", (200, 106, 30)),
         ("LATIN AM. 6", (46, 158, 91)), ("N. AMERICA 5", (176, 58, 122)),
         ("E. ASIA 4", (211, 58, 44)), ("AFRICA 4", (232, 160, 32)),
         ("SE ASIA 3", (31, 158, 143)), ("OCEANIA 3", (122, 134, 216)),
         ("S. ASIA 2", (142, 95, 192)), ("WORLD 2", (107, 107, 107))]

NUMBERS = [("1,246", "drones downed overnight"),
           ("$13.1bn", "Black Friday online spend"),
           ("110", "hurt in the Kunar school blast"),
           ("4,000", "rescued off Crete in a day"),
           ("$51", "Brent crude"),
           ("12 yrs", "Labor rule in Victoria ends")]

HEROES = [
    dict(num=1, stat="10 DEAD - 110 HURT", kicker="KUNAR \u2022 DISASTER",
         headline="Blast beside Afghan school kills 10",
         body=("A mining-explosives depot beside a middle school in "
               "Asadabad blew up, killing 10 students."),
         why="Officials blame depot carelessness.", source="AFP",
         scene="kunar"),
    dict(num=2, stat="KMT HOLDS TAIPEI", kicker="TAIPEI \u2022 ELECTION",
         headline="Opposition holds Taipei",
         body=("The KMT kept Taipei and New Taipei; the DPP nearly "
               "doubled its seats."),
         why="Opposition keeps the capital.", source="REUTERS",
         scene="taipei"),
    dict(num=3, stat="LABOR OUT - 12 YRS", kicker="MELBOURNE \u2022 ELECTION",
         headline="Labor loses Victoria after 12 years",
         body=("Coalition wins a majority; Premier Ben Carroll concedes "
               "and loses his seat."),
         why="Coalition majority ends Labor rule.", source="GUARDIAN",
         scene="melbourne"),
]

MEDIUMS = [
    dict(num=4, stat="30 DEAD", kicker="HAGWAY \u2022 WAR",
         headline="Myanmar airstrike on school kills at least 30",
         body=("Four 500-pound bombs hit a school and monastery, the "
               "opposition said."),
         source="REUTERS", scene="hagway"),
    dict(num=5, stat="1,246 CLAIMED", kicker="KYIV \u2022 WAR",
         headline="Russia says it downed 1,246 Ukrainian drones",
         body=("Moscow claims a record night; Ukraine reports nine hurt "
               "in Kyiv."),
         source="AP", scene="kyiv"),
    dict(num=6, stat="2 DEAD", kicker="GAZA CITY \u2022 WAR",
         headline="Funerals for two MSF guards killed",
         body=("Mourners bury two MSF guards; MSF says the site was "
               "marked."),
         source="AP", scene="gaza"),
    dict(num=7, stat="MISSILE DOWNED", kicker="RIYADH \u2022 WAR",
         headline="Saudi intercepts Houthi missile over Riyadh",
         body=("A ballistic missile was also downed; strikes on Sanaa "
               "wounded 13."),
         source="REUTERS", scene="riyadh"),
    dict(num=8, stat="$13.1BN", kicker="NEW YORK \u2022 BUSINESS",
         headline="Black Friday online spend hits record $13.1bn",
         body=("Adobe counts Friday\u2019s online takings up 11.7%, "
               "beating its forecast."),
         source="REUTERS", scene="shop"),
    dict(num=9, stat="FIRST mRNA TRIAL", kicker="ENTEBBE \u2022 HEALTH",
         headline="Uganda starts Africa\u2019s first mRNA Ebola trial",
         body=("Targeting Bundibugyo Ebola, which has no licensed "
               "vaccine."),
         source="AL JAZEERA", scene="entebbe"),
    dict(num=10, stat="TRIBUNAL 18-3", kicker="FALKLANDS \u2022 LAW",
         headline="Tribunal rejects Argentine bid to halt oil drilling",
         body=("Voted 18-3, it has no say over sovereignty, clearing "
               "the Sea Lion field."),
         source="OFFICIAL", scene="falklands"),
    dict(num=11, stat="1,000 RESCUED", kicker="CRETE \u2022 MIGRATION",
         headline="Greece rescues about 1,000 off Crete in a day",
         body=("Two boats retrieved and 41 rescued off Gavdos in a "
               "dozen operations."),
         source="REUTERS", scene="crete"),
    dict(num=12, stat="100TH PARADE", kicker="NEW YORK \u2022 CULTURE",
         headline="100th Macy\u2019s parade marches two days late",
         body=("Delayed by Thursday\u2019s storm, it stepped off on "
               "Saturday."),
         source="AP", scene="parade"),
    dict(num=13, stat="8 DEAD", kicker="PERU \u2022 DISASTER",
         headline="Peruvian helicopter crash kills eight",
         body=("It crashed on a rescue mission in a coca region; the "
               "pilot alone survived."),
         source="BBC", scene="peru"),
]

# (number, region colour, text) — 31 items, full text, full source names.
C_NAM = (176, 58, 122)    # North America
C_LAT = (46, 158, 91)     # Latin America
C_EUR = (47, 111, 208)    # Europe
C_ME = (200, 106, 30)     # Middle East
C_AFR = (232, 160, 32)    # Africa
C_ASI = (31, 158, 143)    # Asia
C_EAS = (211, 58, 44)     # East Asia
C_OCE = (122, 134, 216)   # Oceania
C_SAS = (142, 95, 192)    # South Asia
C_WLD = (107, 107, 107)   # World
ALSO = [
    (14, C_NAM, "New York: Storm leaves 1.5 million in the dark (Associated Press)"),
    (15, C_NAM, "San Francisco: OpenAI countersues Apple over secrets (Bloomberg)"),
    (16, C_NAM, "Los Angeles: Magnitude 7.0 quake strikes off the coast (Reuters)"),
    (17, C_LAT, "Brasilia: Lula picks banker Trabuco as finance minister (La Nacion)"),
    (18, C_LAT, "Caracas: Venezuela to repeal opposition ban law (Al Jazeera)"),
    (19, C_LAT, "Buenos Aires: Senate bans gambling ads in 12 to 2 vote (MercoPress)"),
    (20, C_LAT, "Santiago: Chile counts votes in a tight runoff (Reuters)"),
    (21, C_EUR, "Paris: 44,500 march as protest turnout falls (Reuters)"),
    (22, C_EUR, "Tirana: Student-led protest turns violent (Reuters)"),
    (23, C_EUR, "Brussels: European Union summit ends with no budget deal (CNBC)"),
    (24, C_EUR, "London: Energy bills to rise 26 percent in January (Reuters)"),
    (25, C_EUR, "Berlin: Merz hails French outlook for the new year (Reuters)"),
    (26, C_EUR, "Madrid: Spain ceases oil imports from Russia (Reuters)"),
    (27, C_EUR, "Rome: Italy passes 2026 budget after a late vote (Reuters)"),
    (28, C_ME, "Jerusalem: Netanyahu offers new Gaza ceasefire terms (Reuters)"),
    (29, C_ME, "Kuwait City: Italy and Kuwait blame Iran for drone deaths (ANSA)"),
    (30, C_ME, "Baghdad: Iran urges Iraq to reject foreign interference (Reuters)"),
    (31, C_ME, "Doha: Russell takes Qatar Grand Prix pole (Formula 1)"),
    (32, C_AFR, "Johannesburg: Ramaphosa to pull troops from DR Congo (France 24)"),
    (33, C_AFR, "Bissau: Junta delays elections to 2026 (Africanews)"),
    (34, C_AFR, "Algiers: Algeria votes locally, 29.1 percent turnout (APS)"),
    (35, C_ASI, "Bangkok: Thailand to ban Myanmar mining chemicals (Reuters)"),
    (36, C_ASI, "Bangkok: Chinese radar spotted in Cambodian naval base (SCMP)"),
    (37, C_EAS, "Shanghai: Composite jumps 3.71 percent, Hang Seng up 2.1 (CNBC)"),
    (38, C_EAS, "Tokyo: Births rise for first time in 11 years (Japan Times)"),
    (39, C_EAS, "Gwangju: South Korea breaks ground on major AI campus (Yonhap)"),
    (40, C_OCE, "Christchurch: Beach rescues hit a record high (Radio New Zealand)"),
    (41, C_OCE, "Sydney: Heatwave breaks November records (ABC)"),
    (42, C_SAS, "New Delhi: Sensex closes at a record high (Reuters)"),
    (43, C_EUR, "Geneva: Ukraine peace talks open round two (Reuters)"),
    (44, C_WLD, "Malaga: Spain beat Britain to reach Davis Cup Final (Reuters)"),
]

STILL = ("STILL TO COME (UTC):  Spain votes Sun 29 Nov \u2022 Estonia "
         "closes Russia crossings 1 Dec \u2022 Thailand mining-chemical "
         "ban 30 Nov")

DATE_CHECK = ["Pacific Anchor strikes \u2013 Fri 27 Nov",
              "$6.3bn crypto theft \u2013 29 Oct",
              "Kenya cult verdict \u2013 Fri 27 Nov",
              "Norse Atlantic filing \u2013 Fri 27 Nov",
              "ICJ Rohingya ruling \u2013 21 Nov"]

HOW_SURE = [("OFFICIAL", (20, 140, 70), " an authority\u2019s own word"),
            ("CONFIRMED", (30, 90, 200), " two or more sources"),
            ("REPORTED", (220, 140, 20), " one named outlet; "),
            ("CLAIM", (200, 40, 40), " one side\u2019s word"),
            (None, None, "Every story happened on, or was first reported on,"),
            (None, None, "Saturday 28 November 2026.")]

MAP_LEGEND = ["1 Asadabad - 2 Taipei - 3 Melbourne - 4 Hagway - 5 Kyiv - "
              "6 Gaza City - 7 Riyadh",
              "8 New York - 9 Entebbe - 10 Falklands - 11 Crete - "
              "12 New York - 13 Peru"]

SCENES = {"kunar": scene_kunar, "taipei": scene_taipei,
          "melbourne": scene_melbourne, "hagway": scene_hagway,
          "kyiv": scene_kyiv, "gaza": scene_gaza, "riyadh": scene_riyadh,
          "shop": scene_newyork_shop, "entebbe": scene_entebbe,
          "falklands": scene_falklands, "crete": scene_crete,
          "parade": scene_parade, "peru": scene_peru}

# ---------------------------------------------------------------- map
# Continents as (colour, [(u, v), ...]) in map-rect fractions; each region
# a distinct soft colour matching the chip palette.
CONTINENTS = [
    ((178, 222, 158), [(0.03, 0.18), (0.10, 0.06), (0.20, 0.08),
                       (0.26, 0.16), (0.24, 0.28), (0.18, 0.34),
                       (0.12, 0.42), (0.06, 0.38), (0.02, 0.28)]),  # N America
    ((190, 225, 170), [(0.27, 0.05), (0.31, 0.04), (0.32, 0.10),
                       (0.28, 0.12)]),                              # Greenland
    ((215, 228, 130), [(0.20, 0.48), (0.26, 0.44), (0.30, 0.52),
                       (0.28, 0.66), (0.24, 0.76), (0.20, 0.66)]),  # S America
    ((215, 228, 130), [(0.285, 0.79), (0.305, 0.785), (0.31, 0.815),
                       (0.29, 0.825)]),                              # Falklands
    ((196, 178, 228), [(0.44, 0.16), (0.50, 0.10), (0.55, 0.14),
                       (0.53, 0.22), (0.47, 0.24), (0.43, 0.20)]),  # Europe
    ((196, 178, 228), [(0.435, 0.125), (0.455, 0.12), (0.46, 0.165),
                       (0.44, 0.175)]),                              # UK
    ((250, 196, 130), [(0.46, 0.30), (0.54, 0.28), (0.58, 0.36),
                       (0.55, 0.50), (0.50, 0.58), (0.46, 0.46)]),  # Africa
    ((250, 196, 130), [(0.585, 0.52), (0.605, 0.51), (0.61, 0.58),
                       (0.59, 0.59)]),                               # Madagascar
    ((252, 228, 130), [(0.56, 0.10), (0.72, 0.06), (0.86, 0.12),
                       (0.88, 0.24), (0.78, 0.34), (0.66, 0.32),
                       (0.58, 0.24)]),                               # Asia
    ((140, 215, 200), [(0.74, 0.42), (0.78, 0.40), (0.79, 0.46),
                       (0.75, 0.48)]),                               # SE Asia
    ((140, 215, 200), [(0.80, 0.44), (0.83, 0.43), (0.84, 0.48),
                       (0.81, 0.49)]),
    ((252, 228, 130), [(0.88, 0.15), (0.90, 0.14), (0.91, 0.22),
                       (0.89, 0.235)]),                              # Japan
    ((248, 178, 196), [(0.82, 0.62), (0.90, 0.60), (0.94, 0.66),
                       (0.90, 0.74), (0.83, 0.72)]),                 # Australia
    ((248, 178, 196), [(0.95, 0.74), (0.965, 0.73), (0.97, 0.78),
                       (0.95, 0.79)]),                               # New Zealand
]
PINS = [(1, 0.68, 0.22), (2, 0.83, 0.26), (3, 0.88, 0.70),
        (4, 0.72, 0.30), (5, 0.50, 0.17), (6, 0.545, 0.27),
        (7, 0.58, 0.30), (8, 0.10, 0.24), (9, 0.52, 0.44),
        (10, 0.297, 0.805), (11, 0.52, 0.25), (12, 0.135, 0.285),
        (13, 0.23, 0.60)]


def draw_map(cv, x, y, w, h):
    cv.fill_rect(x, y, x + w, y + h, (168, 208, 236))
    for col, pts in CONTINENTS:
        cv.poly([(x + u * w, y + v * h) for (u, v) in pts], col)
    for (n, u, v) in PINS:
        px, py = x + u * w, y + v * h
        cv.circle(px, py, 7.5, (178, 30, 28))
        cv.circle(px, py, 7.5, (178, 30, 28))
        s = str(n)
        cap = 7.5 if n < 10 else 6.5
        draw_centered(cv, px, py + cap / 2 - 0.5, cap, (255, 255, 255), s,
                      bold=True)

# ---------------------------------------------------------------- panels
DEBUG = bool(os.environ.get("FIX9_DEBUG"))


def stat_tag(cv, x, y, w, text, cap=8.5):
    """White tag with red border, top-right inside a panel."""
    while text_width(text, cap) > w - 40 and cap > 6.5:
        cap -= 0.5
    tw = text_width(text, cap)
    bx = x + w - 6 - tw - 10
    cv.fill_rect(bx, y, bx + tw + 10, y + 14, (255, 255, 255))
    cv.frame(bx, y, bx + tw + 10, y + 14, RED, 1.2)
    draw_text(cv, bx + 5, y + 11, cap, RED, text, bold=True)


def badge(cv, cx, cy, num, r=11.0):
    cv.circle(cx, cy, r, RED)
    s = str(num)
    cap = 11.0 if num < 10 else 9.0
    draw_centered(cv, cx, cy + cap / 2 - 0.5, cap, (255, 255, 255), s,
                  bold=True)


def wrap_labeled(text, label_w, kw, cap):
    """Wrap where the first line leaves room for a label."""
    words = text.split(" ")
    lines, cur, first = [], "", True
    for wd in words:
        avail = kw - label_w if first else kw
        trial = wd if not cur else cur + " " + wd
        if text_width(trial, cap) <= avail or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur, first = wd, False
    if cur:
        lines.append(cur)
    return lines


def draw_why(cv, x, y_top, kw, cap, text):
    label = "WHY IT MATTERS: "
    lw = text_width(label, cap)
    lines = wrap_labeled(text, lw, kw, cap)
    lh = cap * 1.18
    y = y_top
    for i, ln in enumerate(lines):
        if i == 0:
            draw_text(cv, x, y + cap, cap, RED, label, bold=True)
            draw_text(cv, x + lw, y + cap, cap, INK, ln)
        else:
            draw_text(cv, x, y + cap, cap, INK, ln)
        y += lh
    return y


def stack_height(blocks):
    """blocks: list of (n_lines, line_height). Returns total height."""
    return sum(n * lh for (n, lh) in blocks)


def hero_panel(cv, x, y, w, h, hero):
    cv.fill_rect(x, y, x + w, y + h, PAPER)
    cv.frame(x, y, x + w, y + h, (40, 36, 30), 1.5)
    ill_h = 66
    SCENES[hero["scene"]](cv, x + 2, y + 2, w - 4, ill_h)
    badge(cv, x + 14, y + 14, hero["num"])
    stat_tag(cv, x, y + 6, w, hero["stat"])
    kx, kw = x + 6, w - 12
    kc = fit_cap(hero["kicker"], 9.5, kw)
    draw_text(cv, kx, y + ill_h + 14, kc, RED, hero["kicker"], bold=True)
    # adaptive stack: headline (bold) + body + WHY must end above source
    top = y + ill_h + 20
    bottom = y + h - 16
    hc, bc, wc = 19.5, 10.0, 9.5
    while True:
        hl = wrap(hero["headline"], kw, hc)
        bl = wrap(hero["body"], kw, bc)
        wl = wrap_labeled(hero["why"],
                          text_width("WHY IT MATTERS: ", wc), kw, wc)
        total = (len(hl) * hc * 1.10 + 3 + len(bl) * bc * 1.15 + 3
                 + len(wl) * wc * 1.18)
        if total <= bottom - top or (hc <= 16.0 and bc <= 8.5):
            break
        hc -= 0.5
        bc -= 0.5
        wc -= 0.5
    if DEBUG:
        print("hero %d caps h=%.1f b=%.1f w=%.1f lines %d/%d/%d total %.1f "
              "avail %.1f" % (hero["num"], hc, bc, wc, len(hl), len(bl),
                              len(wl), total, bottom - top))
    yy = top
    for ln in hl:
        draw_text(cv, kx, yy + hc, hc, INK, ln, bold=True)
        yy += hc * 1.10
    yy += 3
    for ln in bl:
        draw_text(cv, kx, yy + bc, bc, INK, ln)
        yy += bc * 1.15
    yy += 3
    draw_why(cv, kx, yy, kw, wc, hero["why"])
    sc = fit_cap(hero["source"], 10.0, kw)
    draw_text(cv, kx, y + h - 6, sc, RED, hero["source"], bold=True)


def medium_panel(cv, x, y, w, h, med):
    cv.fill_rect(x, y, x + w, y + h, PAPER)
    cv.frame(x, y, x + w, y + h, (40, 36, 30), 1.5)
    ill_h = 44 if h <= 150 else 52
    SCENES[med["scene"]](cv, x + 2, y + 2, w - 4, ill_h)
    badge(cv, x + 12, y + 12, med["num"], r=10.0)
    stat_tag(cv, x, y + 5, w, med["stat"], cap=8.0)
    kx, kw = x + 6, w - 12
    kc = fit_cap(med["kicker"], 8.5, kw)
    draw_text(cv, kx, y + ill_h + 12, kc, RED, med["kicker"], bold=True)
    top = y + ill_h + 16
    bottom = y + h - 12
    hc, bc = 12.5, 9.5
    while True:
        hl = wrap(med["headline"], kw, hc)
        bl = wrap(med["body"], kw, bc)
        total = len(hl) * hc * 1.14 + 2 + len(bl) * bc * 1.18
        if total <= bottom - top or (hc <= 10.5 and bc <= 8.0):
            break
        hc -= 0.5
        bc -= 0.5
    if DEBUG:
        print("med %d caps h=%.1f b=%.1f lines %d/%d total %.1f avail %.1f"
              % (med["num"], hc, bc, len(hl), len(bl), total, bottom - top))
    yy = top
    for ln in hl:
        draw_text(cv, kx, yy + hc, hc, INK, ln, bold=True)
        yy += hc * 1.14
    yy += 2
    for ln in bl:
        draw_text(cv, kx, yy + bc, bc, INK, ln)
        yy += bc * 1.18
    sc = fit_cap(med["source"], 9.0, kw)
    draw_text(cv, kx, y + h - 5, sc, RED, med["source"], bold=True)


def sidebar(cv, x, y, w, h):
    cv.fill_rect(x, y, x + w, y + h, NAVY)
    cv.frame(x, y, x + w, y + h, (40, 36, 30), 1.5)
    cv.fill_rect(x, y, x + w, y + 20, RED)
    hc = fit_cap("THE DAY IN NUMBERS", 11.5, w - 8)
    draw_centered(cv, x + w / 2, y + 15.5, hc, (255, 255, 255),
                  "THE DAY IN NUMBERS", bold=True)
    yy = y + 22
    pitch = (h - 22) / 6.0
    for (big, label) in NUMBERS:
        bc = fit_cap(big, 18.0, w - 12)
        draw_text(cv, x + 8, yy + bc, bc, (255, 205, 90), big, bold=True)
        lc = fit_cap(label, 9.0, w - 16)
        draw_text(cv, x + 8, yy + bc + lc + 2, lc, (255, 255, 255), label)
        yy += pitch


def also_section(cv, y0, y1):
    cv.fill_rect(10, y0, 1014, y0 + 16, RED)
    hc = fit_cap("ALSO ON SATURDAY 28 NOVEMBER - 31 MORE STORIES, BY REGION",
                 11.0, 990)
    draw_text(cv, 14, y0 + 12.5, hc, (255, 255, 255),
              "ALSO ON SATURDAY 28 NOVEMBER - 31 MORE STORIES, BY REGION",
              bold=True)
    rows_y, rows_h = y0 + 18, y1 - (y0 + 18)
    rh = rows_h / 16.0
    left, right = ALSO[:16], ALSO[16:]
    for col_x, items in ((10, left), (517, right)):
        for i, (num, region, text) in enumerate(items):
            ry = rows_y + i * rh
            cv.fill_rect(col_x, ry, col_x + 497, ry + rh,
                         mix(region, CREAM, 0.84))
            cv.fill_rect(col_x, ry, col_x + 4, ry + rh, region)
            cv.fill_rect(col_x + 6, ry + 0.5, col_x + 20, ry + rh - 0.5,
                         region)
            ns = str(num)
            nc = 7.5 if num < 10 else 7.0
            draw_centered(cv, col_x + 13, ry + rh / 2 + nc / 2 - 0.5, nc,
                          (255, 255, 255), ns, bold=True)
            tc = fit_cap(text, 8.2, 497 - 28, min_cap=6.5)
            draw_text(cv, col_x + 24, ry + rh - 1.5, tc, INK, text)


def footer_boxes(cv, y0, y1):
    # map box
    cv.fill_rect(10, y0, 690, y1, PAPER)
    cv.frame(10, y0, 690, y1, (40, 36, 30), 1.5)
    mc = fit_cap("WHERE IT HAPPENED", 11.0, 660)
    draw_text(cv, 16, y0 + 15, mc, RED, "WHERE IT HAPPENED", bold=True)
    draw_map(cv, 14, y0 + 18, 662, 78)
    for i, ln in enumerate(MAP_LEGEND):
        lc = fit_cap(ln, 9.0, 662)
        draw_text(cv, 16, y0 + 18 + 78 + 12 + i * 11.5, lc, INK, ln)
    # date check box
    cv.fill_rect(696, y0, 1014, y0 + 64, PAPER)
    cv.frame(696, y0, 1014, y0 + 64, (40, 36, 30), 1.5)
    cv.fill_rect(696, y0, 1014, y0 + 14, RED)
    dc = fit_cap("DATE CHECK - NOT ON THIS PAGE", 10.0, 306)
    draw_text(cv, 702, y0 + 11, dc, (255, 255, 255),
              "DATE CHECK - NOT ON THIS PAGE", bold=True)
    yy = y0 + 14
    for ln in DATE_CHECK:
        lc = fit_cap(ln, 8.5, 306)
        draw_text(cv, 702, yy + lc + 1.5, lc, INK, ln)
        yy += 9.2
    # how sure box
    hy = y0 + 68
    cv.fill_rect(696, hy, 1014, y1, PAPER)
    cv.frame(696, hy, 1014, y1, (40, 36, 30), 1.5)
    cv.fill_rect(696, hy, 1014, hy + 13, RED)
    hc = fit_cap("HOW SURE", 10.0, 306)
    draw_text(cv, 702, hy + 10.5, hc, (255, 255, 255), "HOW SURE",
              bold=True)
    lines = []
    for (lab, col, rest) in HOW_SURE:
        if lab is None:
            lines.append([(rest, INK, False)])
        elif lab == "REPORTED":
            lines.append([("REPORTED", (220, 140, 20), True),
                          (" one named outlet;", INK, False)])
            lines.append([("CLAIM", (200, 40, 40), True),
                          (" one side\u2019s word", INK, False)])
        else:
            lines.append([(lab, col, True), (rest, INK, False)])
    # wrap the long closing sentence across two lines if needed
    tail = "Every story happened on, or was first reported on, Saturday 28 November 2026."
    tail_lines = wrap(tail, 306, 8.0)
    lines = lines[:4] + [[(t, INK, False)] for t in tail_lines]
    yy = hy + 13
    for segs in lines:
        full = "".join(s for (s, _, _) in segs)
        lc = fit_cap(full, 8.0, 306)
        xx = 702
        for (s, col, bold) in segs:
            xx = draw_text(cv, xx, yy + lc + 1.0, lc, col, s, bold=bold)
        yy += 8.2


# ---------------------------------------------------------------- page
def draw_page(cv):
    cv.frame(4, 4, 1020, 1020, (60, 55, 45), 2.0)
    tc = fit_cap(TOP_LINE, 8.5, 1000)
    draw_centered(cv, 512, 15, tc, INK, TOP_LINE)
    mc = fit_cap(MASTHEAD, 48, 990)
    draw_centered(cv, 512, 70, mc, INK, MASTHEAD, bold=True)
    cv.fill_rect(10, 76, 1014, 78.5, RED)
    sc = fit_cap(SUBHEAD, 12.5, 1000)
    draw_centered(cv, 512, 92, sc, RED, SUBHEAD)
    # chips row
    cc = 10.5
    while True:
        widths = [text_width(t, cc) + 12 for (t, _) in CHIPS]
        if sum(widths) + 3 * 9 <= 1004 or cc <= 7.0:
            break
        cc -= 0.25
    xx = 10
    for (t, col), wd in zip(CHIPS, widths):
        cv.fill_rect(xx, 98, xx + wd, 114, col)
        draw_centered(cv, xx + wd / 2, 110.5, cc, (255, 255, 255), t,
                      bold=True)
        xx += wd + 3
    # UTC strip
    cv.fill_rect(10, 116, 1014, 132, NAVY)
    uc = fit_cap(UTC_LINE, 10.5, 1000)
    draw_text(cv, 12, 128.5, uc, (255, 255, 255), UTC_LINE)
    # heroes + sidebar
    for i, hero in enumerate(HEROES):
        hero_panel(cv, 10 + i * 256, 136, 252, 236, hero)
    sidebar(cv, 778, 136, 236, 236)
    # mediums
    for i, med in enumerate(MEDIUMS[:5]):
        medium_panel(cv, 10 + i * 201, 376, 197, 164, med)
    for i, med in enumerate(MEDIUMS[5:]):
        medium_panel(cv, 10 + i * 201, 542, 197, 150, med)
    # also
    also_section(cv, 694, 870)
    # still to come
    stc = fit_cap(STILL, 10.5, 1004)
    lab = "STILL TO COME (UTC):  "
    lw = text_width(lab, stc)
    draw_text(cv, 10, 880, stc, RED, lab, bold=True)
    draw_text(cv, 10 + lw, 880, stc, INK, STILL[len("STILL TO COME (UTC):  "):])
    # bottom boxes
    footer_boxes(cv, 884, 1018)


def main():
    if DEBUG:
        bad = check_glyphs()
        print("glyph bbox violations:", bad if bad else "none")
    cv = Canvas()
    draw_page(cv)
    outdir = os.environ.get("OUTPUT") or os.environ.get("OUTDIR") or "/output"
    os.makedirs(outdir, exist_ok=True)
    path = os.path.join(outdir, "entry.png")
    write_png(path, cv.downsample())
    print("wrote %s (%d bytes)" % (path, os.path.getsize(path)))


if __name__ == "__main__":
    main()
