#!/usr/bin/env python3
"""Sum 28 revision round 3, fix7: smooth vector-serif broadsheet renderer.

Rebuilt from a prose brief only. Every letter is drawn from solid filled
polygons (stems, bars, diagonals, stroked arcs, rings) sampled with many
small steps, rendered at 3x supersampling and box-downsampled, so curves
and diagonals come out smooth at 2x zoom -- no bitmap font anywhere.
Stdlib only. Deterministic. Writes entry.png into the /output dir given
by the environment (OUTPUT_DIR, else /output).
"""
import math
import os
import struct
import zlib

SS = 3
W = 1024
H = 1024
HW = W * SS
HH = H * SS

# ---------------------------------------------------------------- canvas
class Canvas:
    def __init__(self):
        self.buf = bytearray(bytes((247, 243, 233)) * (HW * HH))

    def _row(self, y):
        return y * HW * 3

    def rect(self, x0, y0, x1, y1, col):
        x0 = max(0, int(round(x0 * SS))); y0 = max(0, int(round(y0 * SS)))
        x1 = min(HW, int(round(x1 * SS))); y1 = min(HH, int(round(y1 * SS)))
        if x1 <= x0 or y1 <= y0:
            return
        r, g, b = col
        row = bytes((r, g, b)) * (x1 - x0)
        for y in range(y0, y1):
            o = self._row(y) + x0 * 3
            self.buf[o:o + len(row)] = row

    def vgrad(self, x0, y0, x1, y1, top, bot):
        """Vertical gradient rectangle."""
        x0 = max(0, int(round(x0 * SS))); y0 = max(0, int(round(y0 * SS)))
        x1 = min(HW, int(round(x1 * SS))); y1 = min(HH, int(round(y1 * SS)))
        if x1 <= x0 or y1 <= y0:
            return
        n = y1 - y0
        wdt = x1 - x0
        for i in range(n):
            t = i / max(1, n - 1)
            c = tuple(int(round(top[k] + (bot[k] - top[k]) * t)) for k in range(3))
            row = bytes(c) * wdt
            o = self._row(y0 + i) + x0 * 3
            self.buf[o:o + len(row)] = row

    def poly(self, contours, col):
        """Fill one shape: list of contours (each a list of (x,y) in final
        coords). Even-odd rule, so inner contours are holes."""
        r, g, b = col
        edges = []
        ymin = 10 ** 9
        ymax = -10 ** 9
        for pts in contours:
            n = len(pts)
            if n < 3:
                continue
            ip = [(int(round(px * SS)), int(round(py * SS))) for (px, py) in pts]
            for i in range(n):
                x0, y0 = ip[i]
                x1, y1 = ip[(i + 1) % n]
                if y0 == y1:
                    continue
                if y0 > y1:
                    x0, y0, x1, y1 = x1, y1, x0, y0
                edges.append((x0, y0, x1, y1))
                if y0 < ymin:
                    ymin = y0
                if y1 > ymax:
                    ymax = y1
        if not edges:
            return
        ymin = max(0, ymin)
        ymax = min(HH, ymax)
        for y in range(ymin, ymax):
            xs = []
            for (x0, y0, x1, y1) in edges:
                if y0 <= y < y1:
                    xs.append(x0 + (x1 - x0) * (y + 0.5 - y0) / (y1 - y0))
            if not xs:
                continue
            xs.sort()
            base = self._row(y)
            for k in range(0, len(xs) - 1, 2):
                a = int(math.ceil(xs[k]))
                bb = int(math.floor(xs[k + 1]))
                if bb <= a:
                    continue
                a = max(0, a)
                bb = min(HW, bb)
                if bb <= a:
                    continue
                o = base + a * 3
                self.buf[o:o + (bb - a) * 3] = bytes((r, g, b)) * (bb - a)

    def ellipse(self, cx, cy, rx, ry, col, n=28):
        pts = []
        for i in range(n):
            a = 2.0 * math.pi * i / n
            pts.append((cx + rx * math.cos(a), cy - ry * math.sin(a)))
        self.poly([pts], col)

    def circle(self, cx, cy, r, col):
        self.ellipse(cx, cy, r, r, col, 32)

    def ring(self, cx, cy, r, wdt, col):
        self.poly([[ (cx + r * math.cos(2 * math.pi * i / 40),
                      cy - r * math.sin(2 * math.pi * i / 40)) for i in range(40)],
                   [ (cx + (r - wdt) * math.cos(2 * math.pi * i / 40),
                      cy - (r - wdt) * math.sin(2 * math.pi * i / 40)) for i in range(40)]], col)

    def line(self, x0, y0, x1, y1, wdt, col):
        dx = x1 - x0
        dy = y1 - y0
        ln = math.hypot(dx, dy)
        if ln < 0.001:
            return
        nx = -dy / ln * wdt / 2.0
        ny = dx / ln * wdt / 2.0
        self.poly([[(x0 + nx, y0 + ny), (x1 + nx, y1 + ny),
                   (x1 - nx, y1 - ny), (x0 - nx, y0 - ny)]], col)

    def frame(self, x0, y0, x1, y1, wdt, col):
        self.rect(x0, y0, x1, y0 + wdt, col)
        self.rect(x0, y1 - wdt, x1, y1, col)
        self.rect(x0, y0, x0 + wdt, y1, col)
        self.rect(x1 - wdt, y0, x1, y1, col)

    def downsample_png(self):
        """3x3 box average to 1024x1024, then PNG encode (filter 0)."""
        src = self.buf
        out = bytearray(W * H * 3)
        for oy in range(H):
            y0 = oy * SS
            orow = oy * W * 3
            for ox in range(W):
                x0 = ox * SS
                sr = sg = sb = 0
                for dy in range(SS):
                    o = ((y0 + dy) * HW + x0) * 3
                    for dx in range(SS):
                        p = o + dx * 3
                        sr += src[p]
                        sg += src[p + 1]
                        sb += src[p + 2]
                q = orow + ox * 3
                out[q] = (sr + 4) // 9
                out[q + 1] = (sg + 4) // 9
                out[q + 2] = (sb + 4) // 9
        raw = bytearray()
        stride = W * 3
        for y in range(H):
            raw.append(0)
            raw += out[y * stride:(y + 1) * stride]
        comp = zlib.compress(bytes(raw), 9)

        def chunk(typ, data):
            c = struct.pack(">I", len(data)) + typ + data
            return c + struct.pack(">I", zlib.crc32(typ + data) & 0xFFFFFFFF)

        png = (b"\x89PNG\r\n\x1a\n"
               + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
               + chunk(b"IDAT", comp)
               + chunk(b"IEND", b""))
        return png

# ---------------------------------------------------------------- font
# Glyph units: baseline 0, cap height 70, x-height 48, descender -20.
# Every glyph is a list of shapes; each shape is a list of contours;
# each contour is a list of (x, y) points, y up. Curves are sampled in
# many small steps so edges stay smooth. Stroke width w: 10 regular,
# 14 bold. Slab serifs: small bars at stem ends.

def R(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def _ell_pts(cx, cy, rx, ry, a0, a1, step=4.0):
    pts = []
    a = a0
    while a <= a1:
        t = math.radians(a)
        pts.append((cx + rx * math.cos(t), cy + ry * math.sin(t)))
        a += step
    t = math.radians(a1)
    pts.append((cx + rx * math.cos(t), cy + ry * math.sin(t)))
    return pts


def EL(cx, cy, rx, ry):
    return _ell_pts(cx, cy, rx, ry, 0.0, 360.0, 10.0)


def RG(cx, cy, rx, ry, w):
    outer = _ell_pts(cx, cy, rx, ry, 0.0, 360.0, 8.0)
    inner = _ell_pts(cx, cy, max(1.0, rx - w), max(1.0, ry - w), 0.0, 360.0, 8.0)
    return [outer, inner]


def AR(cx, cy, rx, ry, a0, a1, w):
    """Stroked arc: filled polygon hugging a sampled centreline."""
    cen = _ell_pts(cx, cy, rx, ry, a0, a1, 3.0)
    left = []
    right = []
    n = len(cen)
    for i, (x, y) in enumerate(cen):
        a = math.radians(a0 + (a1 - a0) * i / max(1, n - 1))
        nx = math.cos(a) / rx
        ny = math.sin(a) / ry
        ln = math.hypot(nx, ny)
        nx /= ln
        ny /= ln
        left.append((x + nx * w / 2.0, y + ny * w / 2.0))
        right.append((x - nx * w / 2.0, y - ny * w / 2.0))
    return left + right[::-1]


def ST(x, y0, y1, w, ser=True):
    """Vertical stem with slab serif feet."""
    s = [R(x - w / 2.0, y0, x + w / 2.0, y1)]
    if ser:
        s.append(R(x - w / 2.0 - 5, y1 - 7, x + w / 2.0 + 5, y1))
        s.append(R(x - w / 2.0 - 5, y0, x + w / 2.0 + 5, y0 + 7))
    return s


def HB(x0, x1, y, w, ser=True):
    """Horizontal bar with slab serif ticks at the ends."""
    s = [R(x0, y - w / 2.0, x1, y + w / 2.0)]
    if ser:
        s.append(R(x0, y - w / 2.0 - 5, x0 + 7, y + w / 2.0 + 5))
        s.append(R(x1 - 7, y - w / 2.0 - 5, x1, y + w / 2.0 + 5))
    return s


def DG(x0, y0, x1, y1, w):
    dx = x1 - x0
    dy = y1 - y0
    ln = math.hypot(dx, dy)
    nx = -dy / ln * w / 2.0
    ny = dx / ln * w / 2.0
    return [(x0 + nx, y0 + ny), (x1 + nx, y1 + ny),
            (x1 - nx, y1 - ny), (x0 - nx, y0 - ny)]


def build_font(bold):
    w = 14.0 if bold else 10.0
    G = {}

    def put(ch, adv, shapes):
        G[ch] = (adv, shapes)

    # ---- uppercase ----
    put('A', 68, [DG(4, 0, 34, 70, w), DG(64, 0, 34, 70, w)]
        + HB(17, 51, 22, w) + [R(0, 0, 10, 7), R(58, 0, 68, 7)])
    put('B', 64, ST(9, 0, 70, w) + [RG(33, 51, 21, 19, w)]
        + [RG(33, 19, 23, 19, w)] + HB(9, 54, 70, w, False)
        + HB(9, 56, 0, w, False))
    put('C', 66, [AR(34, 35, 26, 35, 48, 312, w)])
    put('D', 68, ST(9, 0, 70, w) + [AR(9, 35, 50, 35, -90, 90, w)]
        + HB(9, 59, 70, w, False) + HB(9, 59, 0, w, False))
    put('E', 60, ST(9, 0, 70, w) + HB(9, 56, 70, w, False)
        + HB(9, 48, 35, w, False) + HB(9, 56, 0, w, False))
    put('F', 58, ST(9, 0, 70, w) + HB(9, 56, 70, w, False)
        + HB(9, 48, 38, w, False))
    put('G', 68, [AR(34, 35, 26, 35, 42, 318, w)]
        + [R(34, 12, 60, 22)] + ST(55, 12, 38, w, False))
    put('H', 68, ST(9, 0, 70, w) + ST(59, 0, 70, w) + HB(9, 59, 33, w, False))
    put('I', 34, ST(17, 0, 70, w) + HB(6, 28, 70, w, False)
        + HB(6, 28, 0, w, False))
    put('J', 56, ST(44, 18, 70, w, False) + HB(33, 55, 70, w, False)
        + [AR(28, 18, 16, 18, 180, 360, w)])
    put('K', 66, ST(9, 0, 70, w) + [DG(12, 34, 58, 70, w), DG(30, 32, 58, 0, w)])
    put('L', 58, ST(9, 0, 70, w) + HB(9, 56, 0, w, False))
    put('M', 76, ST(7, 0, 70, w) + ST(69, 0, 70, w)
        + [DG(7, 70, 38, 20, w), DG(69, 70, 38, 20, w)])
    put('N', 70, ST(7, 0, 70, w) + ST(63, 0, 70, w) + [DG(7, 70, 63, 0, w)])
    put('O', 70, [RG(35, 35, 27, 35, w)])
    put('P', 62, ST(9, 0, 70, w) + [RG(32, 51, 20, 19, w)]
        + HB(9, 52, 70, w, False))
    put('Q', 70, [RG(35, 35, 27, 35, w), DG(44, 16, 64, -2, w)])
    put('R', 64, ST(9, 0, 70, w) + [RG(32, 51, 20, 19, w)]
        + HB(9, 52, 70, w, False) + [DG(28, 32, 60, 0, w)])
    put('S', 64, [AR(34, 52, 22, 18, -75, 180, w), AR(34, 18, 22, 18, 100, 360, w)])
    put('T', 62, HB(4, 58, 70, w, False) + ST(31, 0, 70, w))
    put('U', 68, ST(9, 18, 70, w, False) + ST(59, 18, 70, w, False)
        + [AR(34, 18, 25, 18, 180, 360, w)])
    put('V', 66, [DG(6, 70, 33, 0, w), DG(60, 70, 33, 0, w)])
    put('W', 92, [DG(4, 70, 23, 0, w), DG(23, 0, 46, 46, w),
                  DG(46, 46, 69, 0, w), DG(69, 0, 88, 70, w)])
    put('X', 66, [DG(6, 70, 60, 0, w), DG(60, 70, 6, 0, w)])
    put('Y', 64, [DG(4, 70, 32, 32, w), DG(60, 70, 32, 32, w)] + ST(32, 0, 32, w))
    put('Z', 62, HB(6, 56, 70, w, False) + HB(6, 56, 0, w, False)
        + [DG(56, 70, 6, 0, w)])
    return G

def build_font_low(bold):
    w = 14.0 if bold else 10.0
    G = {}

    def put(ch, adv, shapes):
        G[ch] = (adv, shapes)

    # ---- lowercase (x-height 48, descender -20) ----
    put('a', 56, [RG(27, 24, 20, 24, w)] + ST(47, 0, 48, w))
    put('b', 56, ST(9, 0, 70, w) + [RG(29, 24, 20, 24, w)])
    put('c', 52, [AR(28, 24, 22, 24, 48, 312, w)])
    put('d', 56, [RG(26, 24, 20, 24, w)] + ST(46, 0, 70, w))
    put('e', 54, [AR(28, 24, 22, 24, -8, 292, w)] + HB(8, 48, 28, w, False))
    put('f', 40, ST(20, 0, 64, w, False)
        + [AR(20, 56, 12, 12, 0, 100, w)] + HB(6, 34, 38, w, False))
    put('g', 56, [RG(27, 24, 20, 24, w)] + ST(47, -14, 48, w, False)
        + [AR(35, -12, 12, 9, 180, 360, w)])
    put('h', 56, ST(9, 0, 70, w) + ST(47, 0, 48, w, False)
        + [AR(28, 48, 19, 13, 0, 180, w)])
    put('i', 28, ST(14, 0, 48, w) + [EL(14, 61, 6.5, 6.5)])
    put('j', 30, ST(16, -12, 48, w, False)
        + [AR(9, -10, 8, 8, 180, 360, w), EL(16, 61, 6.5, 6.5)])
    put('k', 54, ST(9, 0, 70, w) + [DG(12, 26, 46, 48, w), DG(28, 24, 46, 0, w)])
    put('l', 28, ST(14, 0, 70, w))
    put('m', 84, ST(7, 0, 48, w, False) + ST(43, 0, 48, w, False)
        + ST(77, 0, 48, w, False) + [AR(25, 48, 18, 12, 0, 180, w)]
        + [AR(60, 48, 17, 12, 0, 180, w)])
    put('n', 56, ST(9, 0, 48, w, False) + ST(47, 0, 48, w, False)
        + [AR(28, 48, 19, 12, 0, 180, w)])
    put('o', 54, [RG(27, 24, 21, 24, w)])
    put('p', 56, ST(9, -20, 48, w, False) + [RG(29, 24, 20, 24, w)])
    put('q', 56, [RG(26, 24, 20, 24, w)] + ST(46, -20, 48, w, False))
    put('r', 40, ST(9, 0, 48, w, False)
        + [AR(24, 38, 14, 12, 0, 165, w)])
    put('s', 52, [AR(28, 36, 18, 12, -75, 180, w), AR(28, 12, 18, 12, 100, 360, w)])
    put('t', 36, ST(18, 0, 62, w, False) + HB(6, 32, 38, w, False)
        + [AR(24, 2, 9, 7, 180, 360, w)])
    put('u', 56, ST(9, 0, 48, w, False) + ST(47, 0, 48, w, False)
        + [AR(28, 0, 19, 12, 180, 360, w)])
    put('v', 54, [DG(6, 48, 27, 0, w), DG(48, 48, 27, 0, w)])
    put('w', 80, [DG(4, 48, 20, 0, w), DG(20, 0, 40, 32, w),
                  DG(40, 32, 60, 0, w), DG(60, 0, 76, 48, w)])
    put('x', 52, [DG(6, 48, 46, 0, w), DG(46, 48, 6, 0, w)])
    put('y', 54, [DG(4, 48, 27, 8, w), DG(50, 48, 27, 8, w), DG(27, 8, 12, -20, w)])
    put('z', 50, HB(6, 44, 48, w, False) + HB(6, 44, 0, w, False)
        + [DG(44, 48, 6, 0, w)])
    # ---- digits (cap height 70) ----
    put('0', 62, [RG(31, 35, 24, 35, w)])
    put('1', 58, ST(38, 0, 70, w, False) + [DG(38, 70, 20, 52, w)]
        + HB(22, 52, 0, w, False))
    put('2', 60, [AR(30, 50, 22, 20, -10, 225, w), DG(14, 38, 52, 0, w)]
        + HB(8, 52, 0, w, False))
    put('3', 60, [AR(31, 51, 20, 18, -60, 185, w), AR(31, 19, 20, 18, -60, 185, w)])
    put('4', 60, ST(40, 0, 70, w, False) + [DG(40, 70, 10, 18, w)]
        + HB(8, 52, 18, w, False))
    put('5', 60, HB(8, 52, 70, w, False) + ST(12, 35, 70, w, False)
        + [AR(30, 18, 22, 18, 170, 370, w)])
    put('6', 60, [RG(30, 22, 21, 22, w), AR(30, 48, 21, 22, 95, 265, w)])
    put('7', 58, HB(6, 54, 70, w, False) + [DG(54, 70, 22, 0, w)])
    put('8', 60, [RG(30, 50, 20, 20, w), RG(30, 20, 22, 20, w)])
    put('9', 60, [RG(30, 48, 21, 22, w), AR(30, 22, 21, 22, -85, 85, w)]
        + ST(51, 0, 48, w, False))
    # ---- punctuation ----
    put('.', 28, [EL(14, 2, 6, 6)])
    put(',', 28, [EL(14, 2, 6, 6), DG(14, 0, 6, -16, 7)])
    put(':', 28, [EL(14, 14, 6, 6), EL(14, 48, 6, 6)])
    put(';', 28, [EL(14, 48, 6, 6), EL(14, 14, 6, 6), DG(14, 12, 6, -6, 7)])
    put("'", 24, [DG(10, 70, 18, 50, 8)])
    put('\u2019', 24, [DG(10, 70, 18, 50, 8)])
    put('"', 38, [DG(8, 70, 16, 50, 8), DG(24, 70, 32, 50, 8)])
    put('\u201c', 38, [DG(8, 70, 16, 50, 8), DG(24, 70, 32, 50, 8)])
    put('\u201d', 38, [DG(8, 70, 16, 50, 8), DG(24, 70, 32, 50, 8)])
    put('(', 30, [AR(36, 35, 16, 35, 100, 260, 9)])
    put(')', 30, [AR(-6, 35, 16, 35, -80, 80, 9)])
    put('-', 34, HB(4, 30, 26, w, False))
    put('\u2013', 44, HB(4, 40, 26, w, False))
    put('\u2014', 56, HB(2, 54, 26, w, False))
    put('\u2022', 30, [EL(15, 24, 9, 9)])
    put('%', 66, [RG(17, 52, 12, 12, 7), RG(45, 16, 12, 12, 7),
                  DG(54, 70, 8, 0, 8)])
    put('$', 58, [AR(29, 52, 20, 17, -75, 180, w), AR(29, 18, 20, 17, 100, 360, w)]
        + ST(29, -8, 78, 8, False))
    put('/', 40, [DG(10, 0, 30, 70, 8)])
    put('!', 28, ST(14, 22, 70, w, False) + [EL(14, 2, 6.5, 6.5)])
    put('?', 40, [AR(20, 54, 15, 15, -20, 250, w)] + ST(20, 26, 40, w, False)
        + [EL(20, 2, 6.5, 6.5)])
    put('+', 44, HB(4, 40, 30, w, False) + ST(22, 8, 52, w, False))
    put('=', 44, HB(4, 40, 22, w, False) + HB(4, 40, 42, w, False))
    put('&', 62, [RG(26, 20, 18, 18, 9), DG(46, 70, 8, 0, 9)])
    put('\u00b7', 24, [EL(12, 30, 5, 5)])
    put(' ', 30, [])
    return G


FONT_R = build_font(False)
FONT_R.update(build_font_low(False))
FONT_B = build_font(True)
FONT_B.update(build_font_low(True))


def text_width(s, size, bold=False, track=0.0):
    font = FONT_B if bold else FONT_R
    sc = size / 70.0
    tot = 0.0
    for ch in s:
        g = font.get(ch)
        if g is None:
            tot += 40 * sc
        else:
            tot += g[0] * sc
        tot += track
    return tot


def draw_text(cv, x, ybase, size, s, col, bold=False, align='l', track=0.0):
    """Draw string; ybase is the baseline in final coords."""
    font = FONT_B if bold else FONT_R
    sc = size / 70.0
    wdt = text_width(s, size, bold, track)
    if align == 'c':
        x -= wdt / 2.0
    elif align == 'r':
        x -= wdt
    cx = x
    for ch in s:
        g = font.get(ch)
        if g is None:
            cx += 40 * sc + track
            continue
        adv, shapes = g
        for e in shapes:
            # an element is either one contour (list of points) or a
            # multi-contour shape such as a ring [outer, inner]
            contours = [e] if isinstance(e[0], tuple) else e
            out = [[(cx + px * sc, ybase - py * sc) for (px, py) in pts]
                   for pts in contours]
            cv.poly(out, col)
        cx += adv * sc + track
    return wdt


def wrap_text(s, size, maxw, bold=False):
    """Greedy word wrap; returns list of lines."""
    words = s.split(' ')
    lines = []
    cur = ''
    for wd in words:
        trial = wd if not cur else cur + ' ' + wd
        if text_width(trial, size, bold) <= maxw or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = wd
    if cur:
        lines.append(cur)
    return lines


def draw_para(cv, x, ytop, size, s, col, maxw, bold=False, lh=None, align='l'):
    """Draw wrapped paragraph; ytop is the top of the cap height."""
    if lh is None:
        lh = size * 1.22
    lines = wrap_text(s, size, maxw, bold)
    y = ytop + size
    for ln in lines:
        draw_text(cv, x, y, size, ln, col, bold, align)
        y += lh
    return y

# ---------------------------------------------------------------- scenes
def sky(cv, x0, y0, x1, y1, top=(198, 226, 246), bot=(238, 246, 252)):
    cv.vgrad(x0, y0, x1, y1, top, bot)


def ground(cv, x0, y0, x1, y1, col=(138, 188, 108)):
    cv.rect(x0, y0, x1, y1, col)
    cv.rect(x0, y0, x1, y0 + 2, (110, 160, 88))


def box3d(cv, x, yb, w, h, d, front, side, top):
    """3D box: front face, darker side face (>=6px), top face."""
    cv.rect(x, yb - h, x + w, yb, front)
    cv.poly([[(x + w, yb - h), (x + w + d, yb - h - 6),
              (x + w + d, yb - 6), (x + w, yb)]], side)
    cv.poly([[(x, yb - h), (x + w, yb - h), (x + w + d, yb - h - 6),
              (x + d, yb - h - 6)]], top)


def windows(cv, x, yb, w, h, cols, rows, col=(70, 110, 160), lit=(255, 220, 120)):
    cw = w / cols
    ch = h / rows
    for i in range(cols):
        for j in range(rows):
            wx = x + 3 + i * cw + cw * 0.2
            wy = yb - h + 3 + j * ch + ch * 0.22
            ww = cw * 0.6
            wh = ch * 0.56
            c = lit if (i * 7 + j * 3) % 5 == 0 else col
            cv.rect(wx, wy, wx + ww, wy + wh, c)


def cloud(cv, x, y, s):
    cv.ellipse(x, y, 14 * s, 7 * s, (255, 255, 255))
    cv.ellipse(x + 10 * s, y - 3 * s, 11 * s, 8 * s, (255, 255, 255))
    cv.ellipse(x + 22 * s, y, 12 * s, 7 * s, (255, 255, 255))


def tree(cv, x, yb, s=1.0):
    cv.rect(x - 1.5 * s, yb - 10 * s, x + 1.5 * s, yb, (110, 70, 40))
    cv.circle(x, yb - 14 * s, 8 * s, (60, 140, 70))
    cv.circle(x - 5 * s, yb - 10 * s, 6 * s, (80, 160, 85))
    cv.circle(x + 5 * s, yb - 10 * s, 6 * s, (50, 125, 60))


def scene_kunar(cv, x0, y0, x1, y1):
    sky(cv, x0, y0, x1, y1)
    cv.circle(x1 - 26, y0 + 12, 7, (255, 225, 120))
    cloud(cv, x0 + 8, y0 + 10, 0.8)
    ground(cv, x0, y1 - 12, x1, y1)
    gy = y1 - 12
    cv.ellipse(x0 + 55, gy + 3, 52, 3, (105, 155, 85))
    box3d(cv, x0 + 12, gy, 84, 30, 8, (250, 238, 205), (205, 185, 150), (235, 215, 175))
    cv.rect(x0 + 12, gy - 30, x0 + 96, gy - 26, (190, 60, 55))
    windows(cv, x0 + 16, gy, 76, 24, 5, 2)
    cv.rect(x0 + 46, gy - 12, x0 + 58, gy, (120, 80, 50))
    tree(cv, x0 + 112, gy, 0.9)
    tree(cv, x1 - 12, gy, 0.8)
    bx, by = x1 - 52, y0 + 26
    cv.circle(bx, by, 13, (255, 140, 40))
    cv.circle(bx - 8, by + 6, 10, (255, 190, 60))
    cv.circle(bx + 8, by + 7, 9, (255, 90, 30))
    cv.circle(bx, by - 6, 8, (255, 210, 90))
    cv.circle(bx - 16, by - 4, 6, (120, 120, 120))
    cv.circle(bx + 16, by - 8, 6, (140, 140, 140))
    cv.circle(bx, by - 14, 5, (160, 160, 160))


def scene_taipei(cv, x0, y0, x1, y1):
    sky(cv, x0, y0, x1, y1)
    cloud(cv, x0 + 10, y0 + 8, 0.9)
    ground(cv, x0, y1 - 10, x1, y1, (120, 130, 140))
    gy = y1 - 10
    cv.rect(x0, gy, x1, y1, (150, 155, 165))
    box3d(cv, x0 + 8, gy, 30, 34, 7, (150, 170, 205), (105, 125, 160), (185, 200, 225))
    windows(cv, x0 + 10, gy, 26, 30, 3, 4)
    box3d(cv, x0 + 62, gy, 36, 52, 8, (90, 120, 175), (60, 85, 130), (130, 160, 200))
    windows(cv, x0 + 64, gy, 32, 48, 3, 6)
    cv.poly([[(x0 + 74, gy - 52), (x0 + 84, gy - 52), (x0 + 79, gy - 64)]], (70, 95, 140))
    box3d(cv, x0 + 128, gy, 30, 40, 7, (170, 185, 215), (125, 140, 170), (200, 210, 230))
    windows(cv, x0 + 130, gy, 26, 36, 3, 5)
    box3d(cv, x0 + 182, gy, 26, 28, 7, (140, 160, 195), (100, 118, 150), (175, 195, 220))
    windows(cv, x0 + 184, gy, 22, 24, 2, 3)
    tree(cv, x0 + 48, gy, 0.8)
    tree(cv, x0 + 112, gy, 0.8)


def scene_melbourne(cv, x0, y0, x1, y1):
    sky(cv, x0, y0, x1, y1)
    cv.circle(x1 - 24, y0 + 11, 6, (255, 225, 120))
    cloud(cv, x0 + 12, y0 + 9, 0.8)
    ground(cv, x0, y1 - 12, x1, y1)
    gy = y1 - 12
    cv.ellipse(x0 + 110, gy + 3, 95, 3, (105, 155, 85))
    box3d(cv, x0 + 28, gy, 168, 30, 9, (245, 232, 205), (200, 180, 145), (228, 210, 175))
    cv.poly([[(x0 + 28, gy - 30), (x0 + 196, gy - 30), (x0 + 112, gy - 44)]], (185, 55, 50))
    cv.ellipse(x0 + 112, gy - 30, 16, 9, (120, 140, 170))
    cv.ellipse(x0 + 112, gy - 32, 16, 9, (150, 170, 200))
    for cx in range(x0 + 44, x0 + 190, 22):
        cv.rect(cx, gy - 26, cx + 6, gy, (255, 250, 235))
    cv.rect(x0 + 106, gy - 14, x0 + 118, gy, (110, 75, 45))
    cv.rect(x0 + 112, gy - 52, x0 + 114, gy - 44, (90, 90, 90))
    cv.poly([[(x0 + 114, gy - 52), (x0 + 128, gy - 49), (x0 + 114, gy - 46)]], (200, 40, 40))
    tree(cv, x0 + 14, gy, 0.9)
    tree(cv, x1 - 12, gy, 0.9)


def scene_jets(cv, x0, y0, x1, y1):
    cv.vgrad(x0, y0, x1, y1, (250, 215, 180), (252, 240, 220))
    cloud(cv, x0 + 14, y0 + 26, 0.9)
    cloud(cv, x1 - 60, y0 + 12, 0.8)
    gy = y1 - 12
    cv.poly([[(x0, y1), (x0, gy + 4), (x1 // 2, gy - 6), (x1, gy + 4), (x1, y1)]],
            (110, 160, 95))
    cv.poly([[(x0, y1), (x0, gy + 8), (x1 // 3, gy), (x1, gy + 8), (x1, y1)]],
            (90, 140, 80))

    def jet(jx, jy, s, col):
        cv.poly([[(jx, jy), (jx + 34 * s, jy - 3 * s), (jx + 40 * s, jy),
                  (jx + 34 * s, jy + 3 * s)]], col)
        cv.poly([[(jx + 12 * s, jy - 2 * s), (jx + 20 * s, jy - 12 * s),
                  (jx + 24 * s, jy - 2 * s)]], (col[0] - 20, col[1] - 20, col[2] - 20))
        cv.poly([[(jx + 12 * s, jy + 2 * s), (jx + 20 * s, jy + 10 * s),
                  (jx + 24 * s, jy + 2 * s)]], (col[0] - 20, col[1] - 20, col[2] - 20))

    jet(x0 + 30, y0 + 22, 1.0, (60, 70, 85))
    jet(x0 + 110, y0 + 40, 0.8, (80, 90, 105))
    cv.line(x0 + 30, y0 + 26, x0 + 52, y0 + 52, 2, (180, 180, 180))
    cv.line(x0 + 110, y0 + 44, x0 + 128, y0 + 62, 2, (180, 180, 180))
    cv.circle(x0 + 52, y0 + 54, 3, (60, 60, 60))
    cv.circle(x0 + 128, y0 + 64, 3, (60, 60, 60))


def scene_kyiv(cv, x0, y0, x1, y1):
    cv.vgrad(x0, y0, x1, y1, (24, 38, 80), (58, 78, 138))
    for sx, sy in [(20, 8), (60, 14), (120, 6), (170, 12), (200, 8)]:
        cv.circle(x0 + sx, y0 + sy, 1.5, (255, 255, 255))
    gy = y1 - 10
    box3d(cv, x0 + 10, gy, 34, 30, 7, (40, 52, 90), (28, 36, 64), (60, 72, 110))
    windows(cv, x0 + 12, gy, 30, 26, 3, 4)
    box3d(cv, x0 + 66, gy, 30, 44, 7, (48, 60, 100), (32, 42, 72), (68, 80, 120))
    windows(cv, x0 + 68, gy, 26, 40, 3, 5)
    box3d(cv, x0 + 118, gy, 34, 34, 7, (42, 54, 92), (30, 38, 66), (62, 74, 112))
    windows(cv, x0 + 120, gy, 30, 30, 3, 4)
    box3d(cv, x0 + 172, gy, 28, 26, 7, (46, 58, 96), (32, 40, 68), (66, 78, 116))
    windows(cv, x0 + 174, gy, 24, 22, 2, 3)
    cv.poly([[(x0 + 60, gy), (x0 + 76, gy), (x0 + 150, y0 + 10), (x0 + 138, y0 + 10)]],
            (210, 220, 150))
    cv.poly([[(x0 + 140, gy), (x0 + 152, gy), (x0 + 205, y0 + 18), (x0 + 196, y0 + 18)]],
            (210, 220, 150))
    for dx, dy in [(90, 16), (140, 26), (180, 12)]:
        cv.circle(x0 + dx, y0 + dy, 2.5, (255, 255, 255))
        cv.circle(x0 + dx, y0 + dy, 1.2, (255, 60, 60))


def scene_hospital(cv, x0, y0, x1, y1):
    sky(cv, x0, y0, x1, y1)
    cloud(cv, x0 + 12, y0 + 10, 0.9)
    ground(cv, x0, y1 - 12, x1, y1)
    gy = y1 - 12
    box3d(cv, x0 + 30, gy, 130, 34, 8, (245, 245, 240), (195, 195, 190), (225, 225, 220))
    cv.rect(x0 + 30, gy - 34, x0 + 160, gy - 30, (200, 60, 55))
    windows(cv, x0 + 34, gy, 122, 26, 7, 2, col=(90, 140, 190))
    cx, cy = x0 + 95, gy - 18
    cv.rect(cx - 4, cy - 10, cx + 4, cy + 10, (210, 40, 40))
    cv.rect(cx - 10, cy - 4, cx + 10, cy + 4, (210, 40, 40))
    cv.rect(x0 + 12, gy - 10, x0 + 34, gy - 2, (255, 255, 255))
    cv.rect(x0 + 12, gy - 10, x0 + 34, gy - 8, (220, 40, 40))
    cv.circle(x0 + 17, gy - 1, 2.5, (40, 40, 40))
    cv.circle(x0 + 29, gy - 1, 2.5, (40, 40, 40))
    tree(cv, x1 - 14, gy, 0.9)


def scene_riyadh(cv, x0, y0, x1, y1):
    sky(cv, x0, y0, x1, y1)
    cloud(cv, x0 + 100, y0 + 8, 0.9)
    ground(cv, x0, y1 - 10, x1, y1, (200, 185, 140))
    gy = y1 - 10
    box3d(cv, x0 + 8, gy, 26, 30, 7, (200, 180, 150), (150, 132, 108), (225, 205, 175))
    windows(cv, x0 + 10, gy, 22, 26, 2, 4)
    box3d(cv, x0 + 52, gy, 30, 46, 8, (220, 200, 165), (168, 150, 120), (240, 222, 190))
    windows(cv, x0 + 54, gy, 26, 42, 3, 5)
    cv.poly([[(x0 + 62, gy - 46), (x0 + 72, gy - 46), (x0 + 67, gy - 56)]], (180, 150, 110))
    box3d(cv, x0 + 104, gy, 28, 34, 7, (205, 185, 155), (155, 138, 112), (230, 210, 180))
    windows(cv, x0 + 106, gy, 24, 30, 2, 4)
    box3d(cv, x0 + 152, gy, 30, 26, 7, (215, 195, 160), (162, 145, 115), (235, 215, 185))
    windows(cv, x0 + 154, gy, 26, 22, 3, 3)
    cv.poly([[(x0 + 150, y0 + 14), (x0 + 168, y0 + 26), (x0 + 186, y0 + 40)]],
            (255, 255, 255))
    cv.circle(x0 + 186, y0 + 40, 6, (255, 200, 60))
    cv.circle(x0 + 186, y0 + 40, 10, (255, 150, 40))
    cv.circle(x0 + 186, y0 + 40, 3, (255, 255, 255))
    cv.line(x0 + 150, y0 + 14, x0 + 168, y0 + 26, 2, (255, 255, 255))


def scene_shopping(cv, x0, y0, x1, y1):
    sky(cv, x0, y0, x1, y1)
    ground(cv, x0, y1 - 10, x1, y1, (150, 155, 165))
    gy = y1 - 10
    cv.rect(x0, gy, x1, y1, (170, 175, 185))
    for i, (sx, awn, sign) in enumerate([(8, (210, 60, 60), (255, 255, 255)),
                                         (72, (60, 120, 200), (255, 255, 255)),
                                         (136, (60, 170, 90), (255, 255, 255))]):
        bx = x0 + sx
        box3d(cv, bx, gy, 56, 30, 7, (245, 240, 225), (195, 188, 170), (228, 222, 205))
        for k in range(4):
            cv.rect(bx + 4 + k * 13, gy - 30, bx + 10 + k * 13, gy - 22, awn if k % 2 == 0 else sign)
        cv.rect(bx + 4, gy - 30, bx + 52, gy - 28, (200, 200, 200))
        cv.rect(bx + 8, gy - 20, bx + 48, gy - 6, (120, 170, 210))
        cv.rect(bx + 22, gy - 20, bx + 34, gy, (110, 80, 50))
    for bx, bc in [(x0 + 30, (220, 60, 60)), (x0 + 105, (60, 120, 200)), (x0 + 165, (240, 170, 40))]:
        cv.poly([[(bx, gy - 2), (bx + 12, gy - 2), (bx + 10, gy + 8), (bx + 2, gy + 8)]], bc)
        cv.line(bx + 3, gy - 2, bx + 9, gy - 2, 1.5, (90, 60, 40))
    cv.circle(x0 + 60, gy - 4, 2.5, (40, 40, 40))
    cv.circle(x0 + 140, gy - 4, 2.5, (40, 40, 40))

def scene_lab(cv, x0, y0, x1, y1):
    sky(cv, x0, y0, x1, y1)
    cloud(cv, x0 + 110, y0 + 10, 0.8)
    ground(cv, x0, y1 - 12, x1, y1)
    gy = y1 - 12
    box3d(cv, x0 + 14, gy, 110, 32, 8, (240, 244, 248), (190, 196, 204), (222, 228, 234))
    windows(cv, x0 + 18, gy, 102, 26, 6, 2, col=(70, 130, 190))
    cv.rect(x0 + 60, gy - 12, x0 + 74, gy, (90, 120, 160))
    for i, lc in enumerate([(90, 190, 90), (70, 140, 220), (240, 170, 60)]):
        vx = x1 - 52 + i * 14
        cv.rect(vx, gy - 26, vx + 8, gy - 6, (220, 230, 235))
        cv.rect(vx + 1, gy - 16, vx + 7, gy - 7, lc)
        cv.rect(vx - 1, gy - 28, vx + 9, gy - 26, (180, 185, 190))
    cv.ellipse(x1 - 24, gy - 2, 16, 3, (105, 155, 85))


def scene_oilrig(cv, x0, y0, x1, y1):
    cv.vgrad(x0, y0, x1, y1, (170, 215, 240), (120, 185, 220))
    cloud(cv, x0 + 12, y0 + 8, 0.9)
    wy = y1 - 16
    cv.rect(x0, wy, x1, y1, (70, 140, 190))
    for wx in range(x0 + 6, x1 - 6, 26):
        cv.ellipse(wx, wy + 5, 12, 3, (220, 240, 250))
    px, py = x0 + 70, wy - 8
    box3d(cv, px, py, 70, 10, 8, (90, 95, 105), (60, 64, 72), (120, 126, 136))
    for lx in (px + 6, px + 58):
        cv.line(lx, py, lx - 4, y1 - 2, 3, (70, 75, 85))
        cv.line(lx + 4, py, lx + 8, y1 - 2, 3, (70, 75, 85))
    cv.poly([[(px + 30, py - 10), (px + 44, py - 10), (px + 40, py - 34),
              (px + 34, py - 34)]], (110, 115, 125))
    cv.line(px + 30, py - 10, px + 40, py - 34, 2, (80, 85, 95))
    cv.line(px + 44, py - 10, px + 34, py - 34, 2, (80, 85, 95))
    cv.line(px + 32, py - 18, px + 42, py - 18, 2, (80, 85, 95))
    cv.line(px + 33, py - 26, px + 41, py - 26, 2, (80, 85, 95))
    cv.rect(px + 8, py - 20, px + 22, py - 10, (240, 200, 60))
    cv.circle(px + 62, py - 16, 3, (255, 80, 40))
    cv.ellipse(x0 + 30, wy + 3, 14, 3, (220, 240, 250))


def scene_rescue(cv, x0, y0, x1, y1):
    cv.vgrad(x0, y0, x1, y1, (180, 220, 242), (130, 190, 225))
    cloud(cv, x0 + 120, y0 + 8, 0.9)
    wy = y1 - 18
    cv.rect(x0, wy, x1, y1, (60, 135, 185))
    for wx in range(x0 + 4, x1 - 4, 30):
        cv.ellipse(wx, wy + 6, 13, 3, (225, 242, 252))
    bx, by = x0 + 60, wy + 2
    cv.poly([[(bx, by), (bx + 80, by), (bx + 70, by + 12), (bx + 10, by + 12)]],
            (215, 50, 45))
    cv.poly([[(bx + 80, by), (bx + 88, by), (bx + 82, by + 12), (bx + 70, by + 12)]],
            (170, 35, 30))
    box3d(cv, bx + 24, by, 34, 12, 6, (255, 255, 255), (200, 200, 200), (235, 235, 235))
    cv.rect(bx + 28, by - 10, bx + 52, by - 8, (200, 200, 200))
    for px, pc in [(bx + 34, (255, 220, 60)), (bx + 44, (90, 190, 220))]:
        cv.circle(px, by - 4, 3, (240, 200, 160))
        cv.rect(px - 3, by - 1, px + 3, by + 3, pc)
    cv.ring(x1 - 34, y0 + 22, 9, 4, (255, 130, 40))
    cv.circle(x1 - 60, wy - 14, 3, (240, 200, 160))
    cv.rect(x1 - 63, wy - 11, x1 - 57, wy - 2, (255, 140, 60))


def scene_parade(cv, x0, y0, x1, y1):
    sky(cv, x0, y0, x1, y1)
    cloud(cv, x0 + 8, y0 + 8, 0.8)
    gy = y1 - 12
    ground(cv, x0, gy, x1, y1, (150, 155, 165))
    cv.rect(x0, gy, x1, y1, (170, 175, 185))
    box3d(cv, x0 + 8, gy, 40, 26, 7, (200, 170, 140), (150, 125, 100), (225, 195, 165))
    windows(cv, x0 + 10, gy, 36, 22, 3, 2)
    box3d(cv, x0 + 150, gy, 42, 26, 7, (170, 185, 205), (125, 140, 155), (200, 210, 225))
    windows(cv, x0 + 152, gy, 38, 22, 3, 2)
    cv.ellipse(x0 + 100, y0 + 16, 26, 16, (230, 60, 60))
    cv.ellipse(x0 + 100, y0 + 14, 26, 16, (240, 90, 90))
    cv.ellipse(x0 + 92, y0 + 10, 6, 4, (255, 255, 255))
    cv.line(x0 + 88, y0 + 30, x0 + 80, gy - 6, 1.5, (90, 90, 90))
    cv.line(x0 + 112, y0 + 30, x0 + 120, gy - 6, 1.5, (90, 90, 90))
    for i, cc in enumerate([(40, 90, 200), (220, 60, 60), (60, 170, 90), (240, 170, 40)]):
        fx = x0 + 62 + i * 18
        cv.circle(fx, gy - 14, 3.5, (240, 200, 160))
        cv.rect(fx - 3, gy - 11, fx + 3, gy - 2, cc)
        cv.rect(fx - 3, gy - 2, fx - 1, gy, (40, 40, 40))
        cv.rect(fx + 1, gy - 2, fx + 3, gy, (40, 40, 40))
    for cx, cy, cc in [(x0 + 30, y0 + 20, (255, 80, 80)), (x0 + 160, y0 + 14, (80, 160, 255)),
                       (x0 + 60, y0 + 8, (255, 200, 60)), (x0 + 140, y0 + 30, (120, 220, 120))]:
        cv.circle(cx, cy, 2, cc)


def scene_helicopter(cv, x0, y0, x1, y1):
    sky(cv, x0, y0, x1, y1)
    cloud(cv, x0 + 130, y0 + 8, 0.8)
    gy = y1 - 10
    cv.poly([[(x0, y1), (x0, gy + 2), (x0 + 70, gy - 26), (x0 + 130, gy + 2), (x0, y1)]],
            (90, 150, 85))
    cv.poly([[(x0 + 70, gy - 26), (x0 + 130, gy + 2), (x1, gy + 2), (x1, y1), (x0, y1),
              (x0, gy + 2)]], (70, 130, 70))
    cv.poly([[(x0 + 55, gy - 18), (x0 + 70, gy - 26), (x0 + 85, gy - 18)]],
            (250, 250, 250))
    cv.poly([[(x0 + 120, gy + 2), (x1, gy - 14), (x1, gy + 2)]], (110, 165, 100))
    cv.rect(x0, gy + 2, x1, y1, (80, 140, 75))
    hx, hy = x0 + 100, y0 + 24
    cv.ellipse(hx, hy, 24, 10, (200, 50, 45))
    cv.ellipse(hx, hy - 2, 24, 10, (220, 70, 60))
    cv.poly([[(hx + 20, hy - 2), (hx + 44, hy - 6), (hx + 44, hy + 1), (hx + 20, hy + 2)]],
            (180, 40, 35))
    cv.poly([[(hx + 40, hy - 6), (hx + 52, hy - 14), (hx + 54, hy - 10), (hx + 44, hy - 2)]],
            (170, 35, 30))
    cv.rect(hx - 8, hy - 12, hx + 34, hy - 10, (60, 60, 60))
    cv.ellipse(hx - 12, hy - 2, 7, 5, (180, 220, 240))
    cv.line(hx - 10, hy + 8, hx - 14, hy + 14, 2, (60, 60, 60))
    cv.line(hx + 10, hy + 8, hx + 14, hy + 14, 2, (60, 60, 60))

# ---------------------------------------------------------------- layout
INK = (28, 28, 34)
RED = (198, 32, 32)
NAVY = (22, 38, 84)
CREAM = (247, 243, 233)
PANEL = (255, 255, 255)
YELLOW = (255, 210, 90)

CHIPS = [
    ("EUROPE 9", (70, 110, 190)), ("MIDDLE EAST 6", (228, 118, 38)),
    ("LATIN AM. 6", (58, 158, 78)), ("N. AMERICA 5", (38, 148, 148)),
    ("E. ASIA 4", (208, 48, 48)), ("AFRICA 4", (228, 168, 28)),
    ("SE ASIA 3", (28, 158, 138)), ("OCEANIA 3", (58, 108, 198)),
    ("S. ASIA 2", (138, 88, 188)), ("WORLD 2", (118, 118, 118)),
]
REGION_COL = {
    'NA': (38, 148, 148), 'LATAM': (58, 158, 78), 'EU': (58, 108, 198),
    'ME': (228, 118, 38), 'AF': (228, 138, 28), 'EA': (208, 48, 48),
    'SEA': (28, 158, 138), 'OC': (58, 108, 198), 'SA': (138, 88, 188),
}


def tint(col, f=0.88):
    return tuple(int(round(255 + (c - 255) * (1 - f))) for c in col)


def draw_header(cv):
    cv.frame(4, 4, 1020, 1020, 2, INK)
    draw_text(cv, 512, 17, 9.5, "THE WORLD IN ONE DAY \u2022 44 STORIES \u2022 10 REGIONS "
              "\u2022 13 DRAWN SCENES \u2022 18 SOURCES \u2014 EVERY ONE FROM "
              "SATURDAY 28 NOVEMBER 2026", INK, bold=True, align='c', track=0.4)
    draw_text(cv, 512, 71, 50, "Saturday 28 November 2026", INK, bold=True, align='c')
    cv.rect(8, 78, 1016, 81, RED)
    draw_text(cv, 512, 96, 13.5, "A blast beside an Afghan school kills 10 \u2022 "
              "Taiwan and Victoria vote \u2022 Black Friday takings hit a record "
              "$13.1bn", RED, bold=True, align='c')
    # region chips, one row
    x = 8
    total = 1008
    widths = []
    for name, _ in CHIPS:
        widths.append(text_width(name, 11, True) + 16)
    gap = (total - sum(widths)) / (len(CHIPS) - 1)
    y0, y1 = 101, 120
    for (name, col), wd in zip(CHIPS, widths):
        cv.rect(x, y0, x + wd, y1, col)
        draw_text(cv, x + wd / 2.0, y1 - 5.5, 11, name, (255, 255, 255),
                  bold=True, align='c')
        x += wd + gap
    # navy UTC strip, one line
    cv.rect(8, 124, 1016, 141, NAVY)
    draw_text(cv, 512, 137.5, 10, "SATURDAY IN UTC   01:24 Missile down \u2022 "
              "04:33 Kunar blast \u2022 06:29 Drones hit Kyiv \u2022 09:42 Myanmar "
              "strike \u2022 11:30 Bridge hit \u2022 13:20 Albanian lands",
              (255, 255, 255), bold=True, align='c')


def badge(cv, cx, cy, r, num, size):
    cv.circle(cx, cy, r, RED)
    cv.ring(cx, cy, r - 1.5, 1.2, (255, 255, 255))
    draw_text(cv, cx, cy + size * 0.36, size, str(num), (255, 255, 255),
              bold=True, align='c')


def tag(cv, x1, y0, text, size=9):
    wdt = text_width(text, size, True) + 10
    cv.rect(x1 - wdt, y0, x1, y0 + 13, (255, 255, 255))
    cv.frame(x1 - wdt, y0, x1, y0 + 13, 1.2, RED)
    draw_text(cv, x1 - wdt / 2.0, y0 + 10, size, text, RED, bold=True, align='c')


def hero(cv, x, y0, num, scene, tagtxt, kicker, headline, body, why, source):
    y1 = y0 + 226
    cv.rect(x, y0, x + 246, y1, PANEL)
    cv.frame(x, y0, x + 246, y1, 2, INK)
    scene(cv, x + 2, y0 + 2, x + 244, y0 + 66)
    badge(cv, x + 15, y0 + 15, 11, num, 13)
    tag(cv, x + 242, y0 + 5, tagtxt, 9)
    draw_text(cv, x + 8, y0 + 83, 10.5, kicker, RED, bold=True)
    hlines = wrap_text(headline, 16, 230, True)
    hy = y0 + 89 + 16
    for ln in hlines:
        draw_text(cv, x + 8, hy, 16, ln, INK, bold=True)
        hy += 19.5
    blines = wrap_text(body, 10, 230)
    by = hy - 19.5 + 8 + 10
    for ln in blines:
        draw_text(cv, x + 8, by, 10, ln, INK)
        by += 10.5
    # WHY IT MATTERS block, bottom-anchored above the source line
    wlines = wrap_text("WHY IT MATTERS: " + why, 10, 230, False)
    wy = y1 - 14 - 11.5 * len(wlines)
    wx = x + 8
    first = True
    for ln in wlines:
        if first and ln.startswith("WHY IT MATTERS:"):
            pre = "WHY IT MATTERS: "
            draw_text(cv, wx, wy + 10, 10, pre, RED, bold=True)
            draw_text(cv, wx + text_width(pre, 10, True), wy + 10, 10,
                      ln[len(pre):], INK)
            first = False
        else:
            draw_text(cv, wx, wy + 10, 10, ln, INK)
        wy += 11.5
    draw_text(cv, x + 8, y1 - 5, 10.5, source, RED, bold=True)


def draw_heroes(cv):
    y0 = 145
    hero(cv, 8, y0, 1, scene_kunar, "10 DEAD - 110 HURT", "KUNAR \u2022 DISASTER",
         "Blast beside Afghan school kills 10",
         "A mining-explosives depot beside a middle school in Asadabad blew "
         "up, killing 10 students.",
         "Officials blame depot carelessness.", "AFP")
    hero(cv, 261, y0, 2, scene_taipei, "KMT HOLDS TAIPEI", "TAIPEI \u2022 ELECTION",
         "Opposition holds Taipei",
         "The KMT kept Taipei and New Taipei; the DPP nearly doubled its seats.",
         "Opposition keeps the capital.", "REUTERS")
    hero(cv, 514, y0, 3, scene_melbourne, "LABOR OUT - 12 YRS", "MELBOURNE \u2022 ELECTION",
         "Labor loses Victoria after 12 years",
         "Coalition wins a majority; Premier Ben Carroll concedes and loses "
         "his seat.",
         "Coalition ends Labor rule.", "GUARDIAN")
    # Day in Numbers sidebar
    x0, x1, y1 = 767, 1016, 371
    cv.rect(x0, y0, x1, y1, NAVY)
    cv.frame(x0, y0, x1, y1, 2, INK)
    cv.rect(x0, y0, x1, y0 + 22, RED)
    draw_text(cv, (x0 + x1) / 2.0, y0 + 16, 14, "THE DAY IN NUMBERS",
              (255, 255, 255), bold=True, align='c')
    items = [
        ("1,246", "drones downed overnight"),
        ("$13.1bn", "Black Friday online spend"),
        ("110", "hurt in the Kunar school blast"),
        ("4,000", "rescued off Crete in a day"),
        ("$51", "Brent crude"),
        ("12 yrs", "Labor rule in Victoria ends"),
    ]
    yy = y0 + 21
    for big, small in items:
        draw_text(cv, x0 + 12, yy + 19, 19, big, YELLOW, bold=True)
        draw_text(cv, x0 + 12, yy + 31, 10, small, (255, 255, 255))
        yy += 34

def medium(cv, x, y0, num, scene, tagtxt, kicker, headline, body, source):
    y1 = y0 + 134
    cv.rect(x, y0, x + 199, y1, PANEL)
    cv.frame(x, y0, x + 199, y1, 1.8, INK)
    scene(cv, x + 2, y0 + 2, x + 197, y0 + 54)
    badge(cv, x + 13, y0 + 13, 9, num, 10.5)
    tag(cv, x + 195, y0 + 4, tagtxt, 8)
    draw_text(cv, x + 8, y0 + 62, 9, kicker, RED, bold=True)
    hlines = wrap_text(headline, 10.5, 183, True)
    hy = y0 + 65 + 10.5
    for ln in hlines:
        draw_text(cv, x + 8, hy, 10.5, ln, INK, bold=True)
        hy += 11.5
    blines = wrap_text(body, 7.5, 183)
    by = hy - 11.5 + 7 + 7.5
    for ln in blines:
        draw_text(cv, x + 8, by, 7.5, ln, INK)
        by += 9
    draw_text(cv, x + 8, y0 + 131, 9, source, RED, bold=True)


def draw_mediums(cv):
    xs = [8, 210, 412, 614, 816]
    row1 = [
        (4, scene_jets, "30 DEAD", "HAGWAY \u2022 WAR",
         "Myanmar airstrike on school kills at least 30",
         "Four 500-pound bombs hit a school in northern Myanmar, the opposition said.",
         "REUTERS"),
        (5, scene_kyiv, "1,246 CLAIMED", "KYIV \u2022 WAR",
         "Russia says it downed 1,246 Ukrainian drones",
         "Moscow claims a record night; Ukraine reports nine hurt in Kyiv.", "AP"),
        (6, scene_hospital, "2 DEAD", "GAZA CITY \u2022 WAR",
         "Funerals for two RSF guards killed",
         "Mourners bury two RSF guards; RSF says the site was marked.", "AP"),
        (7, scene_riyadh, "MISSILE DOWNED", "RIYADH \u2022 WAR",
         "Saudi intercepts Houthi missile over Riyadh",
         "A ballistic missile was intercepted; strikes on Sanaa wounded 13.", "REUTERS"),
        (8, scene_shopping, "$13.1BN", "NEW YORK \u2022 BUSINESS",
         "Black Friday online spend hits record $13.1bn",
         "Adobe counts Friday's online takings up 11.7%, beating its forecast.", "REUTERS"),
    ]
    row2 = [
        (9, scene_lab, "FIRST mRNA TRIAL", "ENTEBBE \u2022 HEALTH",
         "Uganda starts Africa's first mRNA Ebola trial",
         "Targeting Bundibugyo strain; 2,000 to get licensed vaccine.", "AL JAZEERA"),
        (10, scene_oilrig, "TRIBUNAL 10-3", "FALKLANDS \u2022 LAW",
         "Tribunal rejects Argentine bid to halt oil drilling",
         "Vote 10-3. It has no say over the Sea Lion field.", "OFFICIAL"),
        (11, scene_rescue, "1,000 RESCUED", "CRETE \u2022 MIGRATION",
         "Greece rescues about 1,000 off Crete in a day",
         "Two boats retrieved and 41 beach rescues in a dozen operations.", "REUTERS"),
        (12, scene_parade, "100TH PARADE", "NEW YORK \u2022 CULTURE",
         "100th Macy's parade marches two days late",
         "Delayed by Thursday's rain, it stepped off on Saturday.", "AP"),
        (13, scene_helicopter, "8 DEAD", "PERU \u2022 DISASTER",
         "Peruvian helicopter crash kills eight",
         "It crashed on a coca region; the pilot alone survived.", "BBC"),
    ]
    for (num, sc, tg, kick, head, body, src), x in zip(row1, xs):
        medium(cv, x, 376, num, sc, tg, kick, head, body, src)
    for (num, sc, tg, kick, head, body, src), x in zip(row2, xs):
        medium(cv, x, 514, num, sc, tg, kick, head, body, src)


ALSO_LEFT = [
    (14, 'NA', "New York: Storm leaves 1.5 million in the dark (Associated Press)"),
    (15, 'NA', "San Francisco: OpenAI countersues Apple over secrets (Bloomberg)"),
    (16, 'NA', "Los Angeles: Magnitude 7.0 quake strikes off the coast (Reuters)"),
    (17, 'LATAM', "Brasilia: Lula picks banker Trabuco as finance minister (La Nacion)"),
    (18, 'LATAM', "Caracas: Venezuela to repeal opposition ban law (Al Jazeera)"),
    (19, 'LATAM', "Buenos Aires: Senate bans gambling ads in 12 to 2 vote (Mercopress)"),
    (20, 'LATAM', "Santiago: Chile counts votes in a tight runoff (Reuters)"),
    (21, 'EU', "Paris: 44,500 march as protest turnout falls (Reuters)"),
    (22, 'EU', "Tirana: Student-led protest turns violent (Reuters)"),
    (23, 'EU', "Brussels: European Union summit ends with no budget deal (CNBC)"),
    (24, 'EU', "London: Energy bills to rise 26 percent in January (Reuters)"),
    (25, 'EU', "Berlin: Merz hails French outlook for the new year (Reuters)"),
    (26, 'EU', "Madrid: Spain ceases oil imports from Russia (Reuters)"),
    (27, 'EU', "Rome: Italy passes 2026 budget after a late vote (Reuters)"),
    (28, 'ME', "Jerusalem: Netanyahu offers new Gaza ceasefire terms (Reuters)"),
    (29, 'ME', "Kuwait City: Italy and Kuwait blame Iran for drone deaths (ANSA)"),
]
ALSO_RIGHT = [
    (30, 'ME', "Baghdad: Iran urges Iraq to reject foreign interference (Reuters)"),
    (31, 'ME', "Doha: Russell takes Qatar Grand Prix pole (Formula 1)"),
    (32, 'AF', "Johannesburg: Ramaphosa to pull troops from DR Congo (France 24)"),
    (33, 'AF', "Bissau: Junta delays elections to 2026 (Africanews)"),
    (34, 'AF', "Algiers: Algeria votes locally, 29.1 percent turnout (APS)"),
    (35, 'SEA', "Bangkok: Thailand to ban Myanmar mining chemicals (Reuters)"),
    (36, 'SEA', "Bangkok: Chinese radar spotted in Cambodian naval base (SCMP)"),
    (37, 'EA', "Shanghai: Composite jumps 3.71 percent, Hang Seng up 2.1 (CNBC)"),
    (38, 'EA', "Tokyo: Births rise for first time in 11 years (Japan Times)"),
    (39, 'EA', "Guangju: South Korea breaks ground on major AI campus (Yonhap)"),
    (40, 'OC', "Christchurch: Beach rescues hit a record high (Radio New Zealand)"),
    (41, 'OC', "Sydney: Heatwave breaks November records (ABC)"),
    (42, 'SA', "New Delhi: Sensex closes at a record high (Reuters)"),
    (43, 'EU', "Geneva: Ukraine peace talks open round two (Reuters)"),
    (44, 'EU', "Malaga: Spain beat Britain to reach Davis Cup Final (Reuters)"),
]


def draw_also(cv):
    cv.rect(8, 653, 1016, 671, RED)
    draw_text(cv, 14, 666, 13, "ALSO ON SATURDAY 28 NOVEMBER \u2014 31 MORE "
              "STORIES, BY REGION", (255, 255, 255), bold=True)
    rh = 8.5
    for col_x, items in ((8, ALSO_LEFT), (512, ALSO_RIGHT)):
        col_w = 497 if col_x == 8 else 504
        for i, (num, reg, text) in enumerate(items):
            ry = 675 + i * rh
            col = REGION_COL[reg]
            cv.rect(col_x, ry, col_x + col_w, ry + rh, tint(col, 0.90))
            cv.rect(col_x, ry, col_x + 3, ry + rh, col)
            cv.rect(col_x + 3, ry, col_x + 19, ry + rh, col)
            draw_text(cv, col_x + 11, ry + 6.5, 7, str(num), (255, 255, 255),
                      bold=True, align='c')
            draw_text(cv, col_x + 23, ry + 6.5, 7.5, text, INK)
    draw_text(cv, 8, 822, 10.5, "STILL TO COME (UTC): ", RED, bold=True)
    w0 = text_width("STILL TO COME (UTC): ", 10.5, True)
    draw_text(cv, 8 + w0, 822, 10.5, "Spain votes Sun 29 Nov \u2022 Estonia closes "
              "Russia crossings 1 Dec \u2022 Thailand mining-chemical ban 30 Nov", INK)


def draw_map(cv):
    x0, y0, x1, y1 = 8, 829, 700, 1016
    cv.rect(x0, y0, x1, y1, (190, 220, 240))
    cv.frame(x0, y0, x1, y1, 2, INK)
    draw_text(cv, x0 + 8, y0 + 15, 11, "WHERE IT HAPPENED", RED, bold=True)
    continents = [
        ((150, 200, 130), [(58, 862), (70, 852), (120, 848), (180, 850), (240, 852),
                           (275, 858), (290, 868), (278, 880), (258, 886), (246, 896),
                           (256, 910), (244, 918), (232, 906), (214, 908), (198, 920),
                           (186, 930), (172, 922), (158, 906), (130, 890), (95, 878),
                           (68, 870)]),
        ((150, 200, 130), [(300, 848), (330, 844), (342, 852), (330, 862), (308, 860)]),
        ((240, 210, 90), [(215, 936), (245, 930), (285, 934), (310, 946), (305, 962),
                          (285, 972), (262, 972), (245, 958), (228, 946)]),
        ((240, 160, 60), [(365, 902), (350, 912), (358, 930), (375, 946), (395, 962),
                          (410, 972), (425, 958), (438, 940), (452, 922), (468, 908),
                          (450, 898), (420, 892), (390, 892)]),
        ((170, 160, 220), [(360, 868), (372, 852), (390, 848), (410, 850), (430, 856),
                           (438, 868), (425, 876), (408, 872), (395, 878), (378, 876)]),
        ((245, 215, 110), [(440, 856), (500, 848), (580, 846), (650, 850), (678, 862),
                           (660, 878), (640, 890), (620, 898), (600, 912), (585, 932),
                           (575, 948), (560, 932), (545, 918), (530, 906), (500, 896),
                           (470, 888), (448, 872)]),
        ((240, 170, 180), [(615, 938), (660, 932), (682, 942), (672, 958),
                           (640, 962), (618, 954)]),
        ((240, 170, 180), [(688, 962), (694, 972), (690, 976), (686, 968)]),
    ]
    for col, pts in continents:
        cv.poly([pts], col)
    pins = [(1, 560, 892), (2, 648, 898), (3, 655, 958), (4, 580, 912),
            (5, 415, 860), (6, 428, 882), (7, 445, 898), (8, 240, 884),
            (9, 415, 935), (10, 292, 980), (11, 412, 880), (12, 228, 878),
            (13, 225, 948)]
    for num, px, py in pins:
        badge(cv, px, py, 7, num, 8)
    draw_text(cv, x0 + 8, 996, 8.5, "1 Asadabad - 2 Taipei - 3 Melbourne - 4 Hagway - "
              "5 Kyiv - 6 Gaza City - 7 Riyadh", INK)
    draw_text(cv, x0 + 8, 1008, 8.5, "8 New York - 9 Entebbe - 10 Falklands - "
              "11 Crete - 12 New York - 13 Peru", INK)


def draw_footers(cv):
    x0, x1 = 706, 1016
    # DATE CHECK
    cv.rect(x0, 829, x1, 930, PANEL)
    cv.frame(x0, 829, x1, 930, 2, INK)
    cv.rect(x0, 829, x1, 849, RED)
    draw_text(cv, x0 + 8, 843, 12, "DATE CHECK \u2014 NOT ON THIS PAGE",
              (255, 255, 255), bold=True)
    lines = ["Pacific Anchor strikes \u2013 Fri 27 Nov",
             "Crypto theft $6.3bn \u2013 29 Oct",
             "Kenya cult verdict \u2013 Fri 27 Nov",
             "Norse Atlantic filing \u2013 Fri 27 Nov",
             "ICJ Rohingya ruling \u2013 21 Nov"]
    yy = 866
    for ln in lines:
        draw_text(cv, x0 + 8, yy, 10.5, ln, INK)
        yy += 14
    # HOW SURE
    cv.rect(x0, 936, x1, 1016, PANEL)
    cv.frame(x0, 936, x1, 1016, 2, INK)
    cv.rect(x0, 936, x1, 956, RED)
    draw_text(cv, x0 + 8, 950, 12, "HOW SURE", (255, 255, 255), bold=True)
    sure = [
        (("OFFICIAL ", RED, True), ("an authority's own word", INK, False)),
        (("CONFIRMED ", (200, 130, 20), True), ("two or more sources", INK, False)),
        (("REPORTED ", (60, 120, 190), True), ("one named outlet;", INK, False)),
        (("CLAIM ", RED, True), ("one side's word", INK, False)),
    ]
    yy = 966
    for (pre, pcol, pb), (rest, rcol, rb) in sure:
        draw_text(cv, x0 + 8, yy, 8.5, pre, pcol, bold=pb)
        draw_text(cv, x0 + 8 + text_width(pre, 8.5, pb), yy, 8.5, rest, rcol,
                  bold=rb)
        yy += 9
    draw_text(cv, x0 + 8, 1002, 8.5, "Every story happened on, or was first reported on,",
              INK)
    draw_text(cv, x0 + 8, 1011, 8.5, "Saturday 28 November 2026.", INK, bold=True)


def main():
    cv = Canvas()
    draw_header(cv)
    draw_heroes(cv)
    draw_mediums(cv)
    draw_also(cv)
    draw_map(cv)
    draw_footers(cv)
    outdir = os.environ.get('OUTPUT_DIR') or '/output'
    os.makedirs(outdir, exist_ok=True)
    with open(os.path.join(outdir, 'entry.png'), 'wb') as f:
        f.write(cv.downsample_png())


if __name__ == '__main__':
    main()
