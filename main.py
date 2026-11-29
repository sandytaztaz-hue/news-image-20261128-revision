#!/usr/bin/env python3
"""Sum 28 news-image revision (fix8) - broadsheet renderer, stdlib only.
Self-written PNG writer, supersampled vector font. Deterministic.
Glyph rule: digit 2 = top hook + STRAIGHT diagonal + FLAT base.
Letter S = two stacked curves, no diagonal, no flat base.
"""
import math, os, struct, sys, zlib

SS = 3            # supersample factor
W, H = 1024, 1024

# ---------------- PNG writer ----------------

def _chunk(typ, data):
    c = struct.pack(">I", len(data)) + typ + data
    c += struct.pack(">I", zlib.crc32(typ + data) & 0xffffffff)
    return c

def write_png(path, rgb_rows):
    """rgb_rows: list of bytes, each 3*W long."""
    h = len(rgb_rows); w = len(rgb_rows[0]) // 3
    raw = b"".join(b"\x00" + r for r in rgb_rows)
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr)
    png += _chunk(b"IDAT", zlib.compress(raw, 6))
    png += _chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(png)

# ---------------- Canvas (supersampled) ----------------

class Canvas:
    def __init__(self, w, h, bg=(247, 243, 232)):
        self.w, self.h = w, h
        self.sw, self.sh = w * SS, h * SS
        self.clip = None   # (x0, y0, x1, y1) in final coords, or None
        row = bytearray()
        for _ in range(self.sw):
            row += bytes(bg)
        self.rows = [bytearray(row) for _ in range(self.sh)]

    def _cliprect(self, x0, y0, x1, y1):
        if self.clip is not None:
            cx0, cy0, cx1, cy1 = self.clip
            x0 = max(x0, cx0); y0 = max(y0, cy0)
            x1 = min(x1, cx1); y1 = min(y1, cy1)
        return x0, y0, x1, y1

    def _set(self, x, y, col):
        if 0 <= x < self.sw and 0 <= y < self.sh:
            r = self.rows[y]
            i = x * 3
            r[i], r[i + 1], r[i + 2] = col

    def fill_rect(self, x0, y0, x1, y1, col):
        x0, y0, x1, y1 = self._cliprect(x0, y0, x1, y1)
        x0 = max(0, int(round(x0 * SS))); x1 = min(self.sw, int(round(x1 * SS)))
        y0 = max(0, int(round(y0 * SS))); y1 = min(self.sh, int(round(y1 * SS)))
        if x1 <= x0 or y1 <= y0:
            return
        seg = bytes(col) * (x1 - x0)
        for y in range(y0, y1):
            self.rows[y][x0 * 3:x1 * 3] = seg

    def fill_poly(self, pts, col):
        """Scanline fill of a polygon given in final (1x) coords."""
        P = [(x * SS, y * SS) for x, y in pts]
        if len(P) < 3:
            return
        ys = [p[1] for p in P]
        y0 = max(0, int(math.floor(min(ys))))
        y1 = min(self.sh - 1, int(math.ceil(max(ys))))
        if self.clip is not None:
            y0 = max(y0, int(math.floor(self.clip[1] * SS)))
            y1 = min(y1, int(math.ceil(self.clip[3] * SS)) - 1)
        n = len(P)
        for y in range(y0, y1 + 1):
            yc = y + 0.5
            xs = []
            for i in range(n):
                x1, y1p = P[i]; x2, y2p = P[(i + 1) % n]
                if (y1p <= yc < y2p) or (y2p <= yc < y1p):
                    t = (yc - y1p) / (y2p - y1p)
                    xs.append(x1 + t * (x2 - x1))
            if len(xs) < 2:
                continue
            xs.sort()
            for k in range(0, len(xs) - 1, 2):
                a = max(0, int(math.ceil(xs[k])))
                b = min(self.sw, int(math.floor(xs[k + 1])))
                if self.clip is not None:
                    a = max(a, int(math.ceil(self.clip[0] * SS)))
                    b = min(b, int(math.floor(self.clip[2] * SS)))
                if b > a:
                    self.rows[y][a * 3:b * 3] = bytes(col) * (b - a)

    def fill_circle(self, cx, cy, r, col):
        cx *= SS; cy *= SS; r *= SS
        y0 = max(0, int(math.floor(cy - r)))
        y1 = min(self.sh - 1, int(math.ceil(cy + r)))
        if self.clip is not None:
            y0 = max(y0, int(math.floor(self.clip[1] * SS)))
            y1 = min(y1, int(math.ceil(self.clip[3] * SS)) - 1)
        for y in range(y0, y1 + 1):
            dy = (y + 0.5) - cy
            dx = math.sqrt(max(0.0, r * r - dy * dy))
            a = max(0, int(math.ceil(cx - dx)))
            b = min(self.sw, int(math.floor(cx + dx)))
            if self.clip is not None:
                a = max(a, int(math.ceil(self.clip[0] * SS)))
                b = min(b, int(math.floor(self.clip[2] * SS)))
            if b > a:
                self.rows[y][a * 3:b * 3] = bytes(col) * (b - a)

    def stroke_circle(self, cx, cy, r, w, col):
        cx *= SS; cy *= SS; r *= SS; w *= SS
        y0 = max(0, int(math.floor(cy - r - w)))
        y1 = min(self.sh - 1, int(math.ceil(cy + r + w)))
        if self.clip is not None:
            y0 = max(y0, int(math.floor(self.clip[1] * SS)))
            y1 = min(y1, int(math.ceil(self.clip[3] * SS)) - 1)
        for y in range(y0, y1 + 1):
            dy = (y + 0.5) - cy
            for sgn in (1,):
                pass
            d2 = dy * dy
            ro = r + w / 2.0; ri = max(0.0, r - w / 2.0)
            if d2 > ro * ro:
                continue
            dxo = math.sqrt(max(0.0, ro * ro - d2))
            dxi = math.sqrt(max(0.0, ri * ri - d2)) if d2 < ri * ri else 0.0
            for a, b in ((cx - dxo, cx - dxi), (cx + dxi, cx + dxo)):
                a = max(0, int(math.ceil(a))); b = min(self.sw, int(math.floor(b)))
                if self.clip is not None:
                    a = max(a, int(math.ceil(self.clip[0] * SS)))
                    b = min(b, int(math.floor(self.clip[2] * SS)))
                if b > a:
                    self.rows[y][a * 3:b * 3] = bytes(col) * (b - a)

    def line(self, x0, y0, x1, y1, w, col):
        """Thick line as quad + round caps."""
        dx = x1 - x0; dy = y1 - y0
        L = math.hypot(dx, dy)
        if L < 1e-9:
            self.fill_circle(x0, y0, w / 2.0, col)
            return
        nx, ny = -dy / L * w / 2.0, dx / L * w / 2.0
        self.fill_poly([(x0 + nx, y0 + ny), (x1 + nx, y1 + ny),
                        (x1 - nx, y1 - ny), (x0 - nx, y0 - ny)], col)
        self.fill_circle(x0, y0, w / 2.0, col)
        self.fill_circle(x1, y1, w / 2.0, col)

    def polyline(self, pts, w, col):
        for i in range(len(pts) - 1):
            self.line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], w, col)

    def rect(self, x, y, w, h, fill=None, stroke=None, lw=1.0):
        if fill is not None:
            self.fill_rect(x, y, x + w, y + h, fill)
        if stroke is not None:
            self.fill_rect(x, y, x + w, y + lw, stroke)
            self.fill_rect(x, y + h - lw, x + w, y + h, stroke)
            self.fill_rect(x, y, x + lw, y + h, stroke)
            self.fill_rect(x + w - lw, y, x + w, y + h, stroke)

    def hline(self, x0, x1, y, w, col):
        self.fill_rect(x0, y - w / 2.0, x1, y + w / 2.0, col)

    def vgrad(self, x, y, w, h, top, bot, steps=24):
        for i in range(steps):
            t = i / (steps - 1)
            c = tuple(int(top[k] + (bot[k] - top[k]) * t) for k in range(3))
            self.fill_rect(x, y + h * i / steps, x + w, y + h * (i + 1) / steps, c)

    def downsample(self):
        out = []
        for oy in range(self.h):
            r0 = self.rows[oy * SS]; r1 = self.rows[oy * SS + 1]; r2 = self.rows[oy * SS + 2]
            line = bytearray(self.w * 3)
            for ox in range(self.w):
                i = ox * 9
                for c in range(3):
                    line[ox * 3 + c] = (r0[i + c] + r0[i + 3 + c] + r0[i + 6 + c] +
                                        r1[i + c] + r1[i + 3 + c] + r1[i + 6 + c] +
                                        r2[i + c] + r2[i + 3 + c] + r2[i + 6 + c]) // 9
            out.append(bytes(line))
        return out

# ---------------- palette ----------------
CREAM = (247, 243, 232); PAPER = (255, 253, 246); INK = (20, 20, 20)
RED = (198, 32, 32); DRED = (150, 20, 20); NAVY = (16, 32, 86)
SKY = (168, 208, 236); SKY2 = (120, 180, 225); SEA = (150, 198, 232)
GOLD = (255, 200, 40); YEL = (255, 214, 64); WHITE = (255, 255, 255)
GREY = (110, 110, 110); LGREY = (220, 220, 215)

def shade(col, f):
    return tuple(max(0, min(255, int(c * f))) for c in col)

def mix(a, b, t):
    return tuple(int(a[k] + (b[k] - a[k]) * t) for k in range(3))

# ---------------- vector font ----------------
# Glyph space: cap height 10, x-height 7, descender -3.
# A glyph is (advance, [stroke, ...]); a stroke is a list of (x, y) points,
# or ("dot", x, y, r) for a filled dot. Strokes are drawn as thick polylines.

def ARC(cx, cy, rx, ry, a0, a1, n=12):
    pts = []
    for i in range(n + 1):
        a = math.radians(a0 + (a1 - a0) * i / n)
        pts.append((cx + rx * math.cos(a), cy + ry * math.sin(a)))
    return pts

def ELL(cx, cy, rx, ry, n=24):
    return ARC(cx, cy, rx, ry, 0, 360, n)

def STEM(x, y0, y1):
    """Vertical stem with serif ticks at both ends."""
    return [[(x, y0), (x, y1)],
            [(x - 1.1, y0), (x + 1.1, y0)],
            [(x - 1.1, y1), (x + 1.1, y1)]]

def S_CURVE(cx, cy_top, r, n=10):
    """Letter S: two stacked curves. NO diagonal, NO flat base.
    Top lobe is a C opening down-right: it starts at middle-right, sweeps
    over the TOP and down the LEFT side to the middle. Bottom lobe is a C
    opening up-left: it leaves the middle, sweeps down the RIGHT side and
    around the BOTTOM to end at lower-left. The two lobes meet exactly at
    the middle with a horizontal tangent - never a cusp, never a right-side
    bulge on the top lobe (that shape is a 3, not an S)."""
    rx = r; ry = r * 0.86
    cy_mid = cy_top - ry
    cy_bot = cy_mid - ry
    top = ARC(cx, cy_top, rx, ry, 0, 270, n)
    bot = ARC(cx, cy_bot, rx, ry, 90, -180, n)
    return [top + bot]

def TWO_HOOK(cx, cy, r, n=10):
    """Digit 2: curved hook at the TOP ONLY, then a STRAIGHT diagonal
    from top-right down to bottom-left, then a FLAT HORIZONTAL BASE.
    Built from exactly three parts, never from two arcs."""
    hook = ARC(cx, cy, r, r, 175, -15, n)          # dome over the top
    end = hook[-1]                                  # top-right end of hook
    diag = [(end[0], end[1]), (1.4, 0.9)]          # straight diagonal
    base = [(1.0, 0.2), (7.9, 0.2)]                # flat base
    return [hook + diag + base]

GLYPHS = {}

def G(ch, adv, strokes):
    GLYPHS[ch] = (adv, strokes)

# ---- uppercase ----
G("A", 10, [[(1, 0), (5, 10), (9, 0)], [(3.1, 3.8), (6.9, 3.8)]])
G("B", 9.5, STEM(1, 0, 10) + [[(1, 10), (4.8, 10)] + ARC(5.2, 7.6, 3.3, 2.4, 90, -90, 8)[1:]
        + ARC(5.2, 2.6, 3.6, 2.6, 90, -90, 8)[1:] + [(1, 0)]])
G("C", 9.5, [ARC(5, 5, 4, 5, 50, 310, 16)])
G("D", 10, STEM(1, 0, 10) + [[(1, 10), (5, 10)] + ARC(5, 5, 4.2, 5, 90, -90, 10)[1:] + [(1, 0)]])
G("E", 8.5, STEM(1, 0, 10) + [[(1, 10), (8, 10)], [(1, 5), (6.8, 5)], [(1, 0), (8, 0)]])
G("F", 8.5, STEM(1, 0, 10) + [[(1, 10), (8, 10)], [(1, 5), (6.8, 5)]])
G("G", 10, [ARC(5, 5, 4, 5, 50, 305, 16), [(5.2, 4.2), (8.6, 4.2)], [(8.6, 4.2), (8.6, 1.6)]])
G("H", 9.5, STEM(1, 0, 10) + STEM(8, 0, 10) + [[(1, 5), (8, 5)]])
G("I", 8, [[(4, 0), (4, 10)], [(1.8, 10), (6.2, 10)], [(1.8, 0), (6.2, 0)]])
G("J", 8.5, [[(7.5, 10), (7.5, 2.5), (6.2, 0.6), (3.8, 0.4), (2, 1.6)],
             [(4.6, 10), (8.4, 10)]])
G("K", 9.5, STEM(1, 0, 10) + [[(8.4, 10), (2, 4.6), (8.4, 0)]])
G("L", 8.5, STEM(1, 0, 10) + [[(1, 0), (8, 0)]])
G("M", 11, STEM(1, 0, 10) + STEM(10, 0, 10) + [[(1, 10), (5.5, 4), (10, 10)]])
G("N", 10, STEM(1, 0, 10) + STEM(9, 0, 10) + [[(1, 10), (9, 0)]])
G("O", 10.5, [ELL(5, 5, 4.1, 5)])
G("P", 9, STEM(1, 0, 10) + [[(1, 10), (4.8, 10)] + ARC(5, 7.5, 3.5, 2.5, 90, -90, 8)[1:] + [(1, 5)]])
G("Q", 10.5, [ELL(5, 5, 4.1, 5), [(6.2, 2.6), (9, -0.6)]])
G("R", 9.5, STEM(1, 0, 10) + [[(1, 10), (4.8, 10)] + ARC(5, 7.5, 3.5, 2.5, 90, -90, 8)[1:] + [(1, 5)], [(4.8, 5), (8.8, 0)]])
G("S", 9.5, S_CURVE(5, 7.2, 2.9))
G("T", 9.5, [[(5, 0), (5, 10)], [(1, 10), (9, 10)], [(3.9, 0), (6.1, 0)]])
G("U", 10, [[(1, 10), (1, 2.5)] + ARC(4.5, 2.5, 3.5, 2.5, 180, 360, 10)[1:] + [(8, 10)]])
G("V", 9.5, [[(1, 10), (4.75, 0), (8.5, 10)]])
G("W", 13, [[(0.5, 10), (2.8, 0), (6.5, 6.5), (10.2, 0), (12.5, 10)]])
G("X", 9.5, [[(1, 10), (8, 0)], [(8, 10), (1, 0)]])
G("Y", 9.5, [[(1, 10), (4.75, 5), (8.5, 10)], [(4.75, 5), (4.75, 0)],
             [(3.6, 0), (5.9, 0)]])
G("Z", 9, [[(1, 10), (8, 10)], [(8, 10), (1, 0)], [(1, 0), (8, 0)]])

# ---- lowercase ----
G("a", 8.5, [ELL(4.3, 3.5, 3.1, 3.4), [(7.4, 7.2), (7.4, 0)], [(6.4, 0), (8.2, 0)]])
G("b", 8.5, STEM(1, 0, 10) + [ELL(4.7, 3.5, 3.2, 3.4)])
G("c", 8, [ARC(4.5, 3.5, 3.4, 3.5, 50, 310, 14)])
G("d", 8.5, [ELL(4.4, 3.5, 3.2, 3.4), [(7.6, 0), (7.6, 10)],
             [(6.5, 10), (8.7, 10)]])
G("e", 8.5, [ELL(4.5, 3.5, 3.3, 3.4), [(1.3, 3.8), (7.7, 3.8)]])
G("f", 7, [[(4.8, 11), (2.6, 8.8)], [(4.8, 10.8), (4.8, 0)], [(2.4, 5.5), (6.6, 5.5)]])
G("g", 8.5, [ELL(4.5, 3.5, 3.3, 3.4),
             [(7.8, 3.5), (7.6, 0.5), (6.4, -2), (4, -2.8), (1.8, -1.6), (1.4, 0.2)]])
G("h", 8.5, STEM(1, 0, 10) + [[(1, 5.5), (1.8, 6.8), (3.5, 7.2), (6, 6.8), (7.6, 5.2), (7.6, 0)]])
G("i", 4.5, [[(4, 0), (4, 7)], [("dot", 4, 9.4, 1.05)]])
G("j", 5, [[(4.2, 7), (4.2, -1.5), (3, -2.8), (1.4, -2.4)], [("dot", 4.2, 9.4, 1.05)]])
G("k", 8.5, STEM(1, 0, 10) + [[(7.6, 7), (2, 3.4), (7.6, 0)]])
G("l", 4.5, [[(4, 0), (4, 10)], [(2.9, 0), (5.1, 0)]])
G("m", 12.5, STEM(1, 0, 7) + [
    [(1, 5), (1.9, 6.7), (3.4, 7), (4.6, 5.4), (4.6, 0)],
    [(4.6, 5), (5.5, 6.7), (7, 7), (8.2, 5.4), (8.2, 0)],
    [(7.1, 0), (9.3, 0)], [(3.5, 0), (5.7, 0)]])
G("n", 8.5, STEM(1, 0, 7) + [[(1, 5), (1.9, 6.7), (3.6, 7), (6, 6.6), (7.4, 5), (7.4, 0)]])
G("o", 8, [ELL(4.2, 3.5, 3.3, 3.5)])
G("p", 8.5, [[(1, 3.5), (1, -3)], [(0, -3), (2, -3)], ELL(4.7, 3.5, 3.2, 3.4)])
G("q", 8.5, [ELL(4.3, 3.5, 3.2, 3.4), [(7.6, 3.5), (7.6, -3)], [(6.6, -3), (8.6, -3)]])
G("r", 7, STEM(1, 0, 7) + [[(1, 6.4), (2.6, 7.2), (4.2, 7), (5.6, 6), (6.2, 4.4)]])
G("s", 8, S_CURVE(4.5, 5.1, 2.1))
G("t", 6.5, [[(4.2, 9), (4.2, 1.2), (5.0, 0.3), (6.2, 0.6)], [(1.8, 5.5), (6.4, 5.5)]])
G("u", 8.5, [[(1, 7), (1, 2.5)] + ARC(4.2, 2.5, 3.2, 2.5, 180, 360, 10)[1:] + [(7.4, 7)]])
G("v", 8, [[(0.8, 7), (4, 0), (7.2, 7)]])
G("w", 12, [[(0.5, 7), (2.2, 0), (4, 5), (5.8, 0), (7.5, 7)]])
G("x", 8, [[(1, 7), (7, 0)], [(7, 7), (1, 0)]])
G("y", 8, [[(0.8, 7), (4, 0), (7.2, 7)], [(4, 0), (3, -2.4), (1.2, -3)]])
G("z", 7.5, [[(1, 7), (7, 7)], [(7, 7), (1, 0)], [(1, 0), (7, 0)]])

# ---- digits: 2 built from hook + straight diagonal + flat base; S never shares that ----
G("0", 8.5, [ELL(4.25, 5, 3.4, 5)])
G("1", 7, [[(2.6, 8), (4.2, 10), (4.2, 0)], [(2, 0), (6.4, 0)]])
G("2", 9, TWO_HOOK(4.6, 7.6, 3.3))
G("3", 9, [ARC(4.3, 7.3, 2.9, 2.9, 150, -60, 10) + ARC(4.3, 2.7, 2.9, 2.9, 60, -150, 10)])
G("4", 9, [[(6.4, 10.2), (1.4, 2), (7.6, 2)], [(6, 10.2), (6, -0.2)]])
G("5", 9, [[(1.6, 10), (7.6, 10)], [(1.6, 10), (1.6, 5.5), (3.3, 5.5)]
           + ARC(4.6, 2.9, 3.1, 2.9, 115, -125, 12)[1:]])
G("6", 9, [[(7, 10), (5.4, 9.6), (3.2, 8.2)] + ARC(4.3, 3.1, 3.2, 3.2, 115, -245, 16)[1:]])
G("7", 9, [[(1.5, 10), (8, 10)], [(8, 10), (2.6, 0)], [(4.6, 5.6), (6.6, 5.6)]])
G("8", 9, [ELL(4.5, 7.4, 2.7, 2.6), ELL(4.5, 2.9, 3.1, 2.9)])
G("9", 9, [ELL(4.5, 7.1, 3.1, 2.9),
           [(7.6, 7.6), (7.4, 3.5), (6.2, 0.8), (4.4, 0.2)]])

# ---- punctuation ----
G(".", 4.5, [[("dot", 2.2, 0.8, 1.0)]])
G(",", 4.5, [[("dot", 2.2, 0.8, 1.0)], [(3, 0.2), (2.2, -1.8), (1, -2.4)]])
G(":", 4.5, [[("dot", 2.2, 6.4, 1.0)], [("dot", 2.2, 0.8, 1.0)]])
G(";", 4.5, [[("dot", 2.2, 6.4, 1.0)], [("dot", 2.2, 0.8, 1.0)], [(3, 0.2), (2.2, -1.8), (1, -2.4)]])
G("!", 4.5, [[(2.2, 10), (2.2, 3)], [("dot", 2.2, 0.8, 1.0)]])
G("?", 8, [ARC(4.5, 7.6, 2.8, 2.8, 55, -115, 10), [(4.5, 4.9), (4.5, 3.4)],
           [("dot", 4.5, 0.8, 1.0)]])
G("-", 7, [[(1.5, 4.6), (6, 4.6)]])
G("–", 9, [[(0.8, 4.6), (8.2, 4.6)]])
G("—", 11, [[(0.5, 4.6), (10.5, 4.6)]])
G("•", 6, [[("dot", 3, 5, 1.7)]])
G("/", 7, [[(2, 0), (5.5, 10)]])
G("(", 5.5, [ARC(6.5, 5, 3.2, 5, 125, 235, 10)])
G(")", 5.5, [ARC(-1, 5, 3.2, 5, -55, 55, 10)])
G("'", 4, [[(2.4, 10), (1.6, 7.4)]])
G('"', 7, [[(2.2, 10), (1.5, 7.4)], [(5.8, 10), (5.1, 7.4)]])
G("+", 9, [[(4.5, 0.5), (4.5, 9.5)], [(0.5, 5), (8.5, 5)]])
G("=", 9, [[(1, 3.2), (8, 3.2)], [(1, 6.8), (8, 6.8)]])
G("*", 8, [[(4, 9.5), (4, 0.5)], [(0.6, 7.4), (7.4, 2.6)], [(7.4, 7.4), (0.6, 2.6)]])
G("#", 10, [[(3.4, 10), (2.6, 0)], [(7, 10), (6.2, 0)],
            [(0.8, 6.8), (9.2, 6.8)], [(0.8, 3.2), (9.2, 3.2)]])
G("&", 9.5, [[(7.2, 9.4), (5.4, 10.2), (2.6, 8.8), (2, 6.2), (4, 4.2), (7.4, 1.4), (7.8, -0.8)],
             [(2.4, 3.4), (7.6, 3.4)]])
G("%", 11, [[("circ", 3, 7.9, 1.9)], [("circ", 8, 2.1, 1.9)], [(1.6, 0.6), (9.4, 9.4)]])
G("$", 9.5, S_CURVE(4.75, 7.2, 2.7) + [[(4.75, 11.2), (4.75, -1.2)]])
G("£", 9, [[(7.6, 9.6), (5.4, 10.4), (2.4, 8.6), (1.8, 6)], [(1.8, 6), (2.6, 3), (2.2, 0)],
            [(1.2, 4.6), (7, 4.6)], [(1.6, 0), (7.4, 0)]])
G("@", 10, [ARC(5, 5, 4, 4.6, 30, 390, 18), [(7.6, 5), (7.6, 2.4), (5.8, 2.4), (4.6, 3.6), (4.6, 5.4), (6.4, 5.4)]])
G("_", 9, [[(1, -2.4), (8, -2.4)]])
G("[", 5, [[(4, 10), (1.5, 10), (1.5, 0), (4, 0)]])
G("]", 5, [[(1, 10), (3.5, 10), (3.5, 0), (1, 0)]])
G("·", 4.5, [[("dot", 2.2, 5, 0.9)]])
G("°", 5, [[("circ", 2.5, 8.6, 1.3)]])
G("×", 8, [[(1.2, 7), (6.8, 0)], [(6.8, 7), (1.2, 0)]])
G("~", 9, [[(1, 4.5), (3, 6.5), (5, 4.5), (7, 6.5), (8, 5.5)]])

NORMALIZE = {"’": "'", "‘": "'", "“": '"', "”": '"', "…": "...", "→": "-", "×": "×",
             "–": "–", "—": "—", "•": "•", "£": "£", "é": "e", "è": "e", "ê": "e",
             "á": "a", "í": "i", "ó": "o", "ú": "u", "ñ": "n", "ü": "u", "ç": "c",
             "É": "E", "à": "a", "â": "a", "ô": "o", "ï": "i", "ö": "o", "ä": "a"}

def glyph_width(ch, size, bold=False):
    adv = GLYPHS.get(ch, (8, []))[0]
    return adv * size / 10.0

def text_width(s, size, bold=False):
    w = 0.0
    for ch in s:
        ch = NORMALIZE.get(ch, ch)
        if ch == " ":
            w += size * 0.42
        else:
            w += glyph_width(ch, size, bold)
    return w

def draw_glyph(cv, ch, ox, baseline, size, col, bold=False):
    adv, strokes = GLYPHS.get(ch, (8, []))
    sc = size / 10.0
    wdt = 1.5 * sc * (1.35 if bold else 1.0)
    for st in strokes:
        if st and st[0] and isinstance(st[0], tuple) and st[0][0] == "dot":
            _, dx, dy, r = st[0]
            cv.fill_circle(ox + dx * sc, baseline - dy * sc, r * sc, col)
            continue
        if st and st[0] and isinstance(st[0], tuple) and st[0][0] == "circ":
            _, dx, dy, r = st[0]
            cv.stroke_circle(ox + dx * sc, baseline - dy * sc, r * sc, wdt * 0.85, col)
            continue
        pts = [(ox + x * sc, baseline - y * sc) for (x, y) in st]
        if len(pts) == 1:
            cv.fill_circle(pts[0][0], pts[0][1], wdt / 2, col)
        elif len(pts) > 1:
            cv.polyline(pts, wdt, col)

def draw_text(cv, x, y, s, size, col, bold=False, align="l"):
    """Draw text with baseline y. Returns (width, x_end)."""
    if align in ("c", "r"):
        w = text_width(s, size, bold)
        if align == "c":
            x -= w / 2
        else:
            x -= w
    ox = x
    for ch in s:
        ch = NORMALIZE.get(ch, ch)
        if ch == " ":
            ox += size * 0.42
            continue
        draw_glyph(cv, ch, ox, y, size, col, bold)
        ox += glyph_width(ch, size, bold)
    return ox - x, ox

def fit_size(s, maxw, start, bold=False, minimum=5):
    size = start
    while size > minimum and text_width(s, size, bold) > maxw:
        size -= 0.5
    return size

def wrap_text(s, size, maxw, bold=False):
    words = s.split(" ")
    lines = []
    cur = ""
    for wd in words:
        trial = (cur + " " + wd) if cur else wd
        if text_width(trial, size, bold) <= maxw or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = wd
    if cur:
        lines.append(cur)
    return lines

def para(cv, x, y, w, s, size, leading, col, bold=False, align="l"):
    """Draw wrapped paragraph starting at top y (first baseline = y + size).
    Returns bottom y."""
    lines = wrap_text(s, size, w, bold)
    yy = y
    for ln in lines:
        yy += size * 0.96 if yy == y else leading
        draw_text(cv, x, yy, ln, size, col, bold, align)
    return yy

# ---------------- illustration helpers (all 3D: side faces >= 6px) ----------------

def building3d(cv, x, ybot, w, h, front, side, top, dx=7, dy=-7, win=None, wincol=None):
    """ybot = ground line (bottom of front face). Side face on the right,
    top face above. Windows: (cols, rows) grid drawn on the front face."""
    cv.fill_poly([(x + w, ybot - h), (x + w + dx, ybot - h + dy),
                  (x + w + dx, ybot), (x + w, ybot)], side)
    cv.fill_poly([(x, ybot - h), (x + w, ybot - h), (x + w + dx, ybot - h + dy),
                  (x + dx, ybot - h + dy)], top)
    cv.fill_rect(x, ybot - h, x + w, ybot, front)
    if win:
        cols, rows = win
        wc = wincol or (255, 240, 160)
        ww = w / (cols * 2 + 1); hh = h / (rows * 2 + 1)
        for r in range(rows):
            for c in range(cols):
                cv.fill_rect(x + ww * (2 * c + 1), ybot - h + hh * (2 * r + 1),
                             x + ww * (2 * c + 2), ybot - h + hh * (2 * r + 2), wc)

def shadow(cv, x, y, w, h, col=(0, 0, 0)):
    cv.fill_poly([(x, y), (x + w, y), (x + w + 5, y + h), (x + 5, y + h)], col)

def blast(cv, cx, cy, r):
    for (dx, dy, rr, c) in ((-r * 0.45, r * 0.2, r * 0.55, (255, 140, 40)),
                            (r * 0.4, r * 0.1, r * 0.5, (255, 180, 60)),
                            (0, -r * 0.35, r * 0.55, (255, 220, 90)),
                            (-r * 0.1, r * 0.35, r * 0.4, (255, 200, 70)),
                            (r * 0.55, -r * 0.4, r * 0.35, (120, 120, 120)),
                            (-r * 0.6, -r * 0.45, r * 0.32, (90, 90, 90))):
        cv.fill_circle(cx + dx, cy + dy, rr, c)

def sky(cv, x, y, w, h, top=(168, 208, 236), bot=(225, 240, 248)):
    cv.vgrad(x, y, w, h, top, bot)

def ground(cv, x, y, w, h, col=(120, 190, 110)):
    cv.fill_rect(x, y, x + w, y + h, col)

def scene_frame(cv, x, y, w, h):
    cv.rect(x, y, w, h, fill=None, stroke=INK, lw=1)

# ---- the 13 drawn scenes ----
def sc_kunar(cv, x, y, w, h):
    sky(cv, x, y, w, h - 16)
    ground(cv, x, y + h - 16, w, 16)
    building3d(cv, x + 12, y + h - 16, 62, 52, (245, 235, 200), (190, 175, 140),
               (255, 245, 220), win=(3, 3), wincol=(90, 140, 190))
    cv.fill_poly([(x + 12, y + h - 68), (x + 74, y + h - 68), (x + 74, y + h - 78),
                  (x + 43, y + h - 88), (x + 12, y + h - 78)], (170, 60, 50))
    blast(cv, x + w - 34, y + 34, 22)
    cv.fill_circle(x + w - 60, y + h - 30, 7, (90, 90, 90))
    cv.fill_circle(x + w - 70, y + h - 42, 5, (120, 120, 120))

def sc_taipei(cv, x, y, w, h):
    sky(cv, x, y, w, h - 14)
    ground(cv, x, y + h - 14, w, 14, (150, 150, 150))
    building3d(cv, x + 10, y + h - 14, 34, 60, (120, 150, 200), (80, 105, 150),
               (170, 195, 230), win=(2, 5), wincol=(255, 240, 150))
    building3d(cv, x + 52, y + h - 14, 44, 84, (60, 90, 150), (40, 62, 110),
               (110, 140, 190), win=(3, 7), wincol=(255, 240, 150))
    building3d(cv, x + 104, y + h - 14, 30, 52, (140, 170, 210), (95, 120, 160),
               (185, 210, 240), win=(2, 4), wincol=(255, 240, 150))
    building3d(cv, x + 142, y + h - 14, 40, 70, (90, 120, 180), (60, 85, 135),
               (140, 170, 210), win=(2, 5), wincol=(255, 240, 150))
    cv.fill_rect(x + 70, y + 2, x + 72, y + 16, (60, 60, 60))
    cv.fill_poly([(x + 72, y + 2), (x + 92, y + 6), (x + 72, y + 10)], (200, 40, 40))
    cv.fill_poly([(x + 72, y + 6), (x + 92, y + 6), (x + 92, y + 10), (x + 72, y + 10)], (30, 60, 160))
    cv.fill_circle(x + w - 16, y + 12, 7, (255, 220, 90))

def sc_melbourne(cv, x, y, w, h):
    sky(cv, x, y, w, h - 14)
    ground(cv, x, y + h - 14, w, 14, (110, 180, 105))
    bx, bw, bh = x + 18, w - 36, 58
    building3d(cv, bx, y + h - 14, bw, bh, (240, 230, 205), (185, 170, 140),
               (255, 248, 230))
    cv.fill_poly([(bx - 4, y + h - 14 - bh), (bx + bw + 4, y + h - 14 - bh),
                  (bx + bw / 2, y + h - 14 - bh - 16)], (170, 50, 45))
    cv.fill_circle(bx + bw / 2, y + h - 14 - bh - 14, 9, (90, 140, 190))
    for i in range(6):
        cx = bx + 12 + i * (bw - 24) / 5
        cv.fill_rect(cx - 3, y + h - 14 - bh + 8, cx + 3, y + h - 14, (250, 248, 240))
        cv.fill_rect(cx - 3, y + h - 14 - bh + 8, cx + 1, y + h - 14, (200, 195, 185))
    cv.fill_rect(bx + bw / 2 - 14, y + h - 26, bx + bw / 2 + 14, y + h - 14, (90, 60, 40))
    cv.fill_rect(x + w - 30, y + 4, x + w - 28, y + 20, (60, 60, 60))
    cv.fill_poly([(x + w - 28, y + 4), (x + w - 12, y + 8), (x + w - 28, y + 12)], (30, 90, 170))

def sc_hagway(cv, x, y, w, h):
    sky(cv, x, y, w, h - 14, top=(240, 200, 160), bot=(250, 235, 210))
    ground(cv, x, y + h - 14, w, 14)
    building3d(cv, x + 10, y + h - 14, 56, 40, (240, 225, 190), (185, 170, 140),
               (255, 245, 220), win=(3, 2), wincol=(90, 140, 190))
    cv.fill_poly([(x + 30, y + 26), (x + 78, y + 18), (x + 86, y + 22), (x + 40, y + 32)],
                 (70, 70, 80))
    cv.fill_poly([(x + 62, y + 20), (x + 76, y + 12), (x + 80, y + 18)], (50, 50, 60))
    cv.fill_poly([(x + 44, y + 30), (x + 52, y + 38), (x + 56, y + 30)], (50, 50, 60))
    blast(cv, x + w - 30, y + 44, 18)
    cv.fill_circle(x + 24, y + h - 26, 4, (60, 60, 60))
    cv.fill_circle(x + 34, y + h - 22, 3, (60, 60, 60))

def sc_kyiv(cv, x, y, w, h):
    cv.vgrad(x, y, w, h - 14, (18, 28, 70), (50, 70, 130))
    ground(cv, x, y + h - 14, w, 14, (40, 45, 55))
    building3d(cv, x + 8, y + h - 14, 30, 52, (40, 50, 90), (28, 36, 66),
               (70, 85, 130), win=(2, 4), wincol=(255, 220, 90))
    building3d(cv, x + 46, y + h - 14, 40, 70, (55, 65, 110), (38, 46, 80),
               (85, 100, 150), win=(3, 6), wincol=(255, 220, 90))
    building3d(cv, x + 94, y + h - 14, 34, 46, (45, 55, 95), (32, 40, 70),
               (75, 90, 135), win=(2, 4), wincol=(255, 220, 90))
    for (dx, dy) in ((30, 14), (70, 10), (110, 20), (52, 26), (95, 30)):
        cv.fill_circle(x + dx, y + dy, 2.5, (255, 80, 60))
        cv.fill_circle(x + dx + 5, y + dy + 2, 1.5, (255, 220, 90))
    blast(cv, x + w - 22, y + 52, 13)
    for (dx, dy) in ((18, 8), (46, 6), (88, 12), (120, 8), (140, 14)):
        cv.fill_circle(x + dx, y + dy, 1.2, WHITE)

def sc_gaza(cv, x, y, w, h):
    sky(cv, x, y, w, h - 14)
    ground(cv, x, y + h - 14, w, 14, (200, 180, 140))
    building3d(cv, x + 12, y + h - 14, 84, 48, (250, 248, 240), (200, 195, 185),
               (255, 255, 255), win=(4, 3), wincol=(120, 170, 210))
    cx = x + 54
    cv.fill_rect(cx - 3, y + h - 14 - 44, cx + 3, y + h - 14 - 24, RED)
    cv.fill_rect(cx - 10, y + h - 14 - 37, cx + 10, y + h - 14 - 31, RED)
    for (dx, c) in ((104, (60, 60, 60)), (114, (90, 90, 90)), (124, (60, 60, 60))):
        cv.fill_circle(x + dx, y + h - 22, 3.5, c)
        cv.fill_rect(x + dx - 2, y + h - 19, x + dx + 2, y + h - 14, c)
    cv.fill_circle(x + w - 18, y + 12, 6, (255, 220, 90))

def sc_riyadh(cv, x, y, w, h):
    sky(cv, x, y, w, h - 14, top=(250, 220, 170), bot=(240, 235, 245))
    ground(cv, x, y + h - 14, w, 14, (150, 150, 150))
    building3d(cv, x + 8, y + h - 14, 26, 44, (150, 170, 200), (105, 120, 150),
               (190, 205, 230), win=(2, 3), wincol=(255, 240, 150))
    building3d(cv, x + 42, y + h - 14, 30, 66, (120, 145, 190), (85, 105, 140),
               (165, 185, 220), win=(2, 5), wincol=(255, 240, 150))
    building3d(cv, x + 80, y + h - 14, 36, 56, (170, 185, 215), (120, 135, 165),
               (205, 220, 240), win=(2, 4), wincol=(255, 240, 150))
    building3d(cv, x + 124, y + h - 14, 24, 40, (140, 160, 195), (100, 115, 145),
               (180, 195, 225), win=(2, 3), wincol=(255, 240, 150))
    cv.line(x + 120, y + 8, x + 70, y + 34, 2.5, (255, 255, 255))
    cv.line(x + 120, y + 8, x + 96, y + 20, 2.5, (255, 160, 60))
    blast(cv, x + 66, y + 36, 10)
    cv.fill_circle(x + 122, y + 6, 3, (255, 120, 40))

def sc_nybiz(cv, x, y, w, h):
    sky(cv, x, y, w, h - 14)
    ground(cv, x, y + h - 14, w, 14, (150, 150, 150))
    building3d(cv, x + 10, y + h - 14, 92, 46, (200, 60, 60), (150, 40, 40),
               (230, 120, 120))
    for i in range(4):
        cv.fill_rect(x + 18 + i * 22, y + h - 14 - 30, x + 36 + i * 22, y + h - 14 - 12,
                     (180, 230, 255))
    cv.fill_poly([(x + 10, y + h - 60), (x + 102, y + h - 60), (x + 96, y + h - 48),
                  (x + 16, y + h - 48)], (255, 220, 90))
    cv.line(x + 116, y + h - 20, x + 150, y + h - 58, 4, (30, 140, 60))
    cv.fill_poly([(x + 150, y + h - 58), (x + 138, y + h - 56), (x + 148, y + h - 44)],
                 (30, 140, 60))
    for (dx, c) in ((116, (255, 80, 90)), (128, (60, 140, 255)), (140, (255, 200, 60))):
        cv.fill_rect(x + dx, y + h - 34, x + dx + 10, y + h - 20, c)
        cv.fill_rect(x + dx + 2, y + h - 20, x + dx + 8, y + h - 14, shade(c, 0.7))
        cv.line(x + dx + 2, y + h - 34, x + dx + 8, y + h - 34, 1.5, (255, 255, 255))

def sc_entebbe(cv, x, y, w, h):
    sky(cv, x, y, w, h - 14)
    ground(cv, x, y + h - 14, w, 14)
    building3d(cv, x + 10, y + h - 14, 70, 50, (235, 240, 245), (185, 190, 195),
               (255, 255, 255), win=(3, 3), wincol=(90, 160, 220))
    cv.fill_rect(x + 42, y + h - 14 - 46, x + 48, y + h - 14 - 30, (30, 160, 80))
    cv.fill_rect(x + 36, y + h - 14 - 40, x + 54, y + h - 14 - 36, (30, 160, 80))
    cv.line(x + 96, y + 12, x + 118, y + 44, 5, (200, 210, 220))
    cv.line(x + 96, y + 12, x + 104, y + 24, 2, (120, 120, 120))
    cv.fill_poly([(x + 116, y + 42), (x + 126, y + 52), (x + 120, y + 58), (x + 110, y + 48)],
                 (150, 220, 255))
    cv.fill_circle(x + 130, y + 62, 4, (255, 90, 90))

def sc_falklands(cv, x, y, w, h):
    sky(cv, x, y, w, h - 14)
    cv.vgrad(x, y + h - 34, w, 34, (60, 140, 200), (30, 100, 170))
    for i in range(4):
        cv.line(x + 6 + i * 40, y + h - 22, x + 26 + i * 40, y + h - 22, 2, WHITE)
    px, py = x + 46, y + h - 34
    cv.fill_rect(px, py - 26, px + 70, py - 18, (90, 90, 100))
    cv.fill_rect(px + 8, py - 18, px + 14, py, (70, 70, 80))
    cv.fill_rect(px + 56, py - 18, px + 62, py, (70, 70, 80))
    cv.fill_poly([(px + 70, py - 26), (px + 78, py - 26), (px + 78, py - 6), (px + 70, py - 6)],
                 (60, 60, 70))
    cv.fill_rect(px + 20, py - 44, px + 30, py - 26, (200, 60, 50))
    cv.fill_rect(px + 20, py - 44, px + 24, py - 26, (150, 40, 35))
    cv.fill_rect(px + 46, py - 38, px + 52, py - 26, (220, 220, 220))
    cv.fill_circle(x + w - 20, y + 12, 7, (255, 220, 90))

def sc_crete(cv, x, y, w, h):
    sky(cv, x, y, w, h - 14)
    cv.vgrad(x, y + h - 36, w, 36, (70, 150, 210), (25, 95, 165))
    for i in range(5):
        cv.line(x + 4 + i * 32, y + h - 24, x + 22 + i * 32, y + h - 24, 2, WHITE)
        cv.line(x + 14 + i * 32, y + h - 12, x + 30 + i * 32, y + h - 12, 2, WHITE)
    bx, by = x + 44, y + h - 40
    cv.fill_poly([(bx, by), (bx + 66, by), (bx + 58, by + 12), (bx + 8, by + 12)], (220, 50, 40))
    cv.fill_poly([(bx + 66, by), (bx + 74, by), (bx + 74, by + 8), (bx + 66, by + 8)], (170, 35, 30))
    cv.fill_rect(bx + 30, by - 16, bx + 36, by, (255, 255, 255))
    cv.fill_rect(bx + 30, by - 16, bx + 33, by, (200, 200, 200))
    cv.fill_rect(bx + 22, by - 24, bx + 44, by - 16, WHITE)
    cv.fill_poly([(bx + 44, by - 24), (bx + 52, by - 20), (bx + 44, by - 16)], (220, 50, 40))
    for (dx, c) in ((16, (255, 200, 60)), (96, (255, 120, 60)), (128, (60, 220, 120))):
        cv.stroke_circle(x + dx, y + h - 18, 6, 3, c)
    cv.fill_circle(x + 20, y + h - 34, 3, (255, 220, 90))
    cv.fill_circle(x + 26, y + h - 32, 3, (255, 220, 90))

def sc_nyculture(cv, x, y, w, h):
    sky(cv, x, y, w, h - 14)
    ground(cv, x, y + h - 14, w, 14, (150, 150, 150))
    building3d(cv, x + 8, y + h - 14, 30, 48, (150, 120, 90), (105, 84, 63),
               (190, 160, 120), win=(2, 3), wincol=(255, 240, 150))
    building3d(cv, x + 120, y + h - 14, 30, 56, (120, 140, 180), (85, 100, 130),
               (165, 185, 220), win=(2, 4), wincol=(255, 240, 150))
    cv.fill_circle(x + 78, y + 26, 20, (230, 60, 60))
    cv.fill_circle(x + 78, y + 26, 20, (230, 60, 60))
    cv.fill_poly([(x + 78, y + 6), (x + 86, y + 20), (x + 98, y + 20), (x + 88, y + 28),
                  (x + 92, y + 40), (x + 78, y + 32), (x + 64, y + 40), (x + 68, y + 28),
                  (x + 58, y + 20), (x + 70, y + 20)], (255, 220, 60))
    cv.fill_circle(x + 78, y + 26, 5, (255, 220, 60))
    for (dx, dy, c) in ((30, 12, (255, 80, 90)), (52, 8, (60, 140, 255)), (106, 10, (255, 200, 60)),
                        (126, 16, (60, 220, 120)), (140, 8, (255, 80, 90)), (16, 20, (60, 220, 120))):
        cv.fill_circle(x + dx, y + dy, 2.5, c)
    for dx in (58, 70, 82, 94):
        cv.fill_circle(x + dx, y + h - 22, 3, (60, 60, 60))
        cv.fill_rect(x + dx - 2, y + h - 19, x + dx + 2, y + h - 14, (60, 60, 60))

def sc_peru(cv, x, y, w, h):
    sky(cv, x, y, w, h - 14)
    ground(cv, x, y + h - 14, w, 14, (90, 160, 90))
    cv.fill_poly([(x, y + h - 14), (x + 46, y + 8), (x + 92, y + h - 14)], (60, 130, 70))
    cv.fill_poly([(x + 46, y + 8), (x + 58, y + 22), (x + 46, y + 30), (x + 34, y + 22)], WHITE)
    cv.fill_poly([(x + 60, y + h - 14), (x + 116, y + 16), (x + w, y + h - 14)], (45, 110, 60))
    cv.fill_poly([(x + 116, y + 16), (x + 126, y + 28), (x + 116, y + 34), (x + 106, y + 28)], WHITE)
    cv.fill_circle(x + 78, y + 30, 16, (200, 40, 40))
    cv.fill_rect(x + 62, y + 30, x + 94, y + 38, (200, 40, 40))
    cv.fill_rect(x + 62, y + 30, x + 94, y + 33, (150, 25, 25))
    cv.line(x + 56, y + 28, x + 100, y + 28, 2, (120, 120, 120))
    cv.fill_circle(x + 66, y + 40, 3, (40, 40, 40))
    cv.fill_circle(x + 88, y + 40, 3, (40, 40, 40))
    cv.fill_circle(x + 30, y + 52, 6, (120, 120, 120))
    cv.fill_circle(x + 40, y + 58, 4, (140, 140, 140))

# ---------------- world map ----------------
REG_COL = {
    "EUROPE": (60, 110, 200), "ME": (230, 120, 40), "LATAM": (40, 160, 80),
    "NA": (0, 150, 150), "EASIA": (220, 175, 25), "AFRICA": (140, 90, 190),
    "SEASIA": (230, 90, 140), "OCEANIA": (110, 200, 90), "SASIA": (205, 50, 50),
    "WORLD": (120, 120, 120),
}

def draw_map(cv, x, y, w, h):
    """Colourful stylised world map with 13 numbered red pins."""
    cv.fill_rect(x, y, x + w, y + h, SEA)
    def P(pts, col):
        cv.fill_poly([(x + u * w, y + v * h) for (u, v) in pts], col)
    # North America (teal-green) with Alaska + Florida
    P([(0.02, 0.14), (0.07, 0.06), (0.16, 0.04), (0.24, 0.07), (0.30, 0.14),
       (0.29, 0.22), (0.26, 0.30), (0.235, 0.38), (0.21, 0.40), (0.185, 0.33),
       (0.15, 0.30), (0.09, 0.26), (0.03, 0.20)], mix(REG_COL["NA"], WHITE, 0.25))
    P([(0.305, 0.05), (0.335, 0.03), (0.35, 0.08), (0.325, 0.11)], mix(REG_COL["NA"], WHITE, 0.25))
    # South America (green), tapered south
    P([(0.215, 0.44), (0.27, 0.42), (0.315, 0.50), (0.30, 0.62), (0.265, 0.76),
       (0.235, 0.85), (0.215, 0.74), (0.19, 0.60), (0.185, 0.50)], mix(REG_COL["LATAM"], WHITE, 0.25))
    # Africa (purple) with western bulge
    P([(0.44, 0.34), (0.50, 0.29), (0.565, 0.33), (0.585, 0.44), (0.565, 0.56),
       (0.535, 0.70), (0.505, 0.72), (0.485, 0.60), (0.455, 0.50), (0.425, 0.40)],
      mix(REG_COL["AFRICA"], WHITE, 0.3))
    # Europe (blue)
    P([(0.455, 0.13), (0.51, 0.09), (0.555, 0.12), (0.575, 0.18), (0.545, 0.24),
       (0.50, 0.25), (0.465, 0.20)], mix(REG_COL["EUROPE"], WHITE, 0.25))
    P([(0.435, 0.10), (0.455, 0.08), (0.465, 0.13), (0.45, 0.15)], mix(REG_COL["EUROPE"], WHITE, 0.25))
    # Asia (yellow-orange)
    P([(0.575, 0.09), (0.70, 0.05), (0.83, 0.08), (0.92, 0.15), (0.94, 0.22),
       (0.88, 0.28), (0.82, 0.30), (0.78, 0.40), (0.72, 0.34), (0.66, 0.28),
       (0.60, 0.22), (0.575, 0.15)], mix(REG_COL["EASIA"], WHITE, 0.3))
    P([(0.925, 0.20), (0.945, 0.18), (0.955, 0.24), (0.94, 0.27)], mix(REG_COL["EASIA"], WHITE, 0.3))
    # SE Asia islands (pink)
    P([(0.775, 0.40), (0.81, 0.38), (0.83, 0.44), (0.80, 0.46)], mix(REG_COL["SEASIA"], WHITE, 0.3))
    P([(0.85, 0.46), (0.885, 0.44), (0.895, 0.50), (0.865, 0.52)], mix(REG_COL["SEASIA"], WHITE, 0.3))
    # Australia (light green island)
    P([(0.835, 0.60), (0.905, 0.58), (0.955, 0.64), (0.945, 0.74), (0.885, 0.77),
       (0.84, 0.69)], mix(REG_COL["OCEANIA"], WHITE, 0.25))
    # Falklands dot
    P([(0.295, 0.90), (0.31, 0.89), (0.315, 0.92), (0.30, 0.93)], mix(REG_COL["LATAM"], WHITE, 0.25))
    pins = [(1, 0.715, 0.27), (2, 0.875, 0.29), (3, 0.915, 0.72), (4, 0.795, 0.36),
            (5, 0.52, 0.15), (6, 0.565, 0.25), (7, 0.60, 0.30), (8, 0.19, 0.17),
            (9, 0.525, 0.54), (10, 0.305, 0.905), (11, 0.525, 0.245),
            (12, 0.225, 0.215), (13, 0.255, 0.64)]
    for (n, u, v) in pins:
        px, py = x + u * w, y + v * h
        cv.fill_circle(px, py, 6.5, RED)
        cv.stroke_circle(px, py, 6.5, 1, WHITE)
        draw_text(cv, px, py + 2.6, str(n), 7.5, WHITE, bold=True, align="c")

# ---------------- panels ----------------

def badge(cv, cx, cy, n, r, size):
    cv.fill_circle(cx, cy, r, RED)
    cv.stroke_circle(cx, cy, r, 1, WHITE)
    draw_text(cv, cx, cy + size * 0.36, str(n), size, WHITE, bold=True, align="c")

def stat_tag(cv, x, y, s, size=10):
    w = text_width(s, size, True) + 10
    cv.rect(x - w, y, w, 15, fill=PAPER, stroke=RED, lw=1.2)
    draw_text(cv, x - w / 2, y + 11.5, s, size, RED, bold=True, align="c")
    return w

def fit_lines(s, maxw, start, maxlines, bold=False, minimum=7.5):
    """Largest size (<= start) whose wrap fits in maxlines lines."""
    size = start
    while size > minimum:
        if len(wrap_text(s, size, maxw, bold)) <= maxlines:
            return size, wrap_text(s, size, maxw, bold)
        size -= 0.5
    return size, wrap_text(s, size, maxw, bold)

def hero_panel(cv, x, y, w, h, num, tag, scene, kicker, head, body, why, src):
    cv.rect(x, y, w, h, fill=PAPER, stroke=INK, lw=1.5)
    sh = 78
    cv.clip = (x + 1.5, y + 1.5, x + w - 1.5, y + 1.5 + sh)
    scene(cv, x + 1.5, y + 1.5, w - 3, sh)
    cv.clip = None
    badge(cv, x + 14, y + 14, num, 11, 13)
    stat_tag(cv, x + w - 5, y + 6, tag, 10)
    # adaptive stack: shrink body, then headline, then why until it fits
    hsize, hlines = fit_lines(head, w - 14, 16, 2, True, 12)
    bsize, blines = fit_lines(body, w - 14, 9, 2, False, 7.5)
    wsize, wlines = fit_lines(why, w - 14, 9, 1, False, 7.5)
    def stack():
        return (sh + 12 + 3 + len(hlines) * (hsize + 8) + 2 +
                len(blines) * (bsize + 6) + 2 + 10 + len(wlines) * (wsize + 6) + 20)
    while stack() > h and bsize > 7.5:
        bsize -= 0.5; blines = wrap_text(body, bsize, w - 14)
    while stack() > h and hsize > 12:
        hsize -= 0.5; hlines = wrap_text(head, hsize, w - 14, True)
    while stack() > h and wsize > 7.5:
        wsize -= 0.5; wlines = wrap_text(why, wsize, w - 14)
    yy = y + sh + 12
    draw_text(cv, x + 7, yy, kicker, 10, RED, bold=True)
    yy += 3
    for ln in hlines:
        yy += hsize + 8
        draw_text(cv, x + 7, yy, ln, hsize, INK, bold=True)
    yy += 2
    for ln in blines:
        yy += bsize + 6
        draw_text(cv, x + 7, yy, ln, bsize, INK)
    yy += 2
    draw_text(cv, x + 7, yy + 10, "WHY IT MATTERS:", 9.5, RED, bold=True)
    yy += 10
    for ln in wlines:
        yy += wsize + 6
        draw_text(cv, x + 7, yy, ln, wsize, INK)
    draw_text(cv, x + 7, y + h - 7, src, 9, INK, bold=True)

def medium_panel(cv, x, y, w, h, num, tag, scene, kicker, head, body, src):
    cv.rect(x, y, w, h, fill=PAPER, stroke=INK, lw=1.5)
    sh = 40
    cv.clip = (x + 1.5, y + 1.5, x + w - 1.5, y + 1.5 + sh)
    scene(cv, x + 1.5, y + 1.5, w - 3, sh)
    cv.clip = None
    badge(cv, x + 12, y + 12, num, 9, 11)
    stat_tag(cv, x + w - 4, y + 5, tag, 8.5)
    hsize, hlines = fit_lines(head, w - 12, 11, 2, True, 9)
    bsize, blines = fit_lines(body, w - 12, 8.5, 2, False, 7.5)
    def stack():
        return (sh + 11 + 2 + len(hlines) * (hsize + 6) + 1 +
                len(blines) * (bsize + 5.5) + 18)
    while stack() > h and bsize > 7:
        bsize -= 0.5; blines = wrap_text(body, bsize, w - 12)
    while stack() > h and hsize > 9:
        hsize -= 0.5; hlines = wrap_text(head, hsize, w - 12, True)
    yy = y + sh + 11
    draw_text(cv, x + 6, yy, kicker, 8.5, RED, bold=True)
    yy += 2
    for ln in hlines:
        yy += hsize + 6
        draw_text(cv, x + 6, yy, ln, hsize, INK, bold=True)
    yy += 1
    for ln in blines:
        yy += bsize + 5.5
        draw_text(cv, x + 6, yy, ln, bsize, INK)
    draw_text(cv, x + 6, y + h - 6, src, 8, INK, bold=True)

# ---------------- page assembly ----------------

HEROES = [
    (1, "10 DEAD - 110 HURT", sc_kunar, "KUNAR • DISASTER",
     "Blast beside Afghan school kills 10",
     "A depot blast beside a school in Asadabad killed 10 students.",
     "Officials blame depot carelessness.", "AFP"),
    (2, "KMT HOLDS TAIPEI", sc_taipei, "TAIPEI • ELECTION",
     "Opposition holds Taipei",
     "The KMT kept Taipei; the DPP nearly doubled its seats.",
     "Opposition keeps the capital.", "REUTERS"),
    (3, "LABOR OUT - 12 YRS", sc_melbourne, "MELBOURNE • ELECTION",
     "Labor loses Victoria after 12 years",
     "Coalition wins a majority; Premier Carroll concedes his seat.",
     "Coalition ends Labor rule.", "GUARDIAN"),
]

MEDIUMS = [
    (4, "30 DEAD", sc_hagway, "HAGWAY • WAR",
     "Myanmar airstrike on school kills at least 30",
     "Four 500-pound bombs hit a school in northern Myanmar.", "REUTERS"),
    (5, "1,246 CLAIMED", sc_kyiv, "KYIV • WAR",
     "Russia says it downed 1,246 Ukrainian drones",
     "Moscow claims a record night; nine hurt in Kyiv.", "AP"),
    (6, "2 DEAD", sc_gaza, "GAZA CITY • WAR",
     "Funerals for two RSF guards killed",
     "Mourners bury two RSF guards; the site was marked.", "AP"),
    (7, "MISSILE DOWNED", sc_riyadh, "RIYADH • WAR",
     "Saudi intercepts Houthi missile over Riyadh",
     "A ballistic missile was downed; Sanaa wounded 13.", "REUTERS"),
    (8, "$13.1BN", sc_nybiz, "NEW YORK • BUSINESS",
     "Black Friday online spend hits record",
     "Adobe counts Friday's online takings up 11.7%.", "REUTERS"),
    (9, "FIRST mRNA TRIAL", sc_entebbe, "ENTEBBE • HEALTH",
     "Uganda starts Africa's first mRNA Ebola trial",
     "First mRNA Ebola trial targets Bundibugyo strain.", "AL JAZEERA"),
    (10, "TRIBUNAL 10-3", sc_falklands, "FALKLANDS • LAW",
     "Tribunal rejects Argentine oil bid",
     "Vote 10-3. It has no say over the Sea Lion field.", "OFFICIAL"),
    (11, "1,000 RESCUED", sc_crete, "CRETE • MIGRATION",
     "Greece rescues about 1,000 off Crete in a day",
     "Two boats retrieved and 41 beach rescues.", "REUTERS"),
    (12, "100TH PARADE", sc_nyculture, "NEW YORK • CULTURE",
     "100th Macy's parade marches two days late",
     "Delayed by rain, it stepped off on Saturday.", "AP"),
    (13, "8 DEAD", sc_peru, "PERU • DISASTER",
     "Peruvian helicopter crash kills eight",
     "Crash in a coca region; pilot alone survived.", "BBC"),
]

# (num, city, headline, source, region)
ALSO = [
    (14, "New York", "Storm leaves 1.5 million in the dark", "Associated Press", "NA"),
    (15, "San Francisco", "OpenAI countersues Apple over secrets", "Bloomberg", "NA"),
    (16, "Los Angeles", "Magnitude 7.0 quake strikes off the coast", "Reuters", "NA"),
    (17, "Brasilia", "Lula picks banker Trabuco as finance minister", "La Nacion", "LATAM"),
    (18, "Caracas", "Venezuela to repeal opposition ban law", "Al Jazeera", "LATAM"),
    (19, "Buenos Aires", "Senate backs Milei's labour reform in 12 to 2 vote", "MercoPress", "LATAM"),
    (20, "Santiago", "Chile counts votes in a tight runoff", "Reuters", "LATAM"),
    (21, "Paris", "44,500 march as protest turnout falls", "Reuters", "EUROPE"),
    (22, "Tirana", "Student-led protest turns violent", "Reuters", "EUROPE"),
    (23, "Brussels", "European Union summit ends with no budget deal", "CNBC", "EUROPE"),
    (24, "London", "Energy bills to rise 26 percent in January", "Reuters", "EUROPE"),
    (25, "Berlin", "Merz hails French outlook for the new year", "Reuters", "EUROPE"),
    (26, "Madrid", "Spain ceases oil imports from Russia", "Reuters", "EUROPE"),
    (27, "Rome", "Italy passes 2026 budget after a late vote", "Reuters", "EUROPE"),
    (28, "Jerusalem", "Netanyahu offers new Gaza ceasefire terms", "Reuters", "ME"),
    (29, "Kuwait City", "Italy and Kuwait blame Iran for drone deaths", "ANSA", "ME"),
    (30, "Baghdad", "Iran urges Iraq to reject foreign interference", "Reuters", "ME"),
    (31, "Doha", "Russell takes Qatar Grand Prix pole", "Formula 1", "ME"),
    (32, "Johannesburg", "Ramaphosa to pull troops from DR Congo", "France 24", "AFRICA"),
    (33, "Bissau", "Junta delays elections to 2026", "Africanews", "AFRICA"),
    (34, "Algiers", "Algeria votes locally, 29.1 percent turnout", "APS", "AFRICA"),
    (35, "Bangkok", "Thailand to ban Myanmar mining", "Reuters", "SEASIA"),
    (36, "Bangkok", "Chinese radar spotted in Cambodian naval base", "SCMP", "SEASIA"),
    (37, "Shanghai", "Composite jumps 3.71 percent, Hang Seng up 2.1", "CNBC", "EASIA"),
    (38, "Tokyo", "Births rise for first time in 11 years", "Japan Times", "EASIA"),
    (39, "Gwangju", "South Korea breaks ground on major AI campus", "Yonhap", "EASIA"),
    (40, "Christchurch", "Beach rescues hit a record high", "Radio New Zealand", "OCEANIA"),
    (41, "Sydney", "Heatwave breaks November records", "ABC", "OCEANIA"),
    (42, "New Delhi", "Sensex closes at a record high", "Reuters", "SASIA"),
    (43, "Geneva", "Ukraine peace talks open round two", "Reuters", "EUROPE"),
    (44, "Malaga", "Spain beat Britain to reach Davis Cup Final", "Reuters", "EUROPE"),
]

CHIPS = [("EUROPE", 9), ("MIDDLE EAST", 6), ("LATIN AM.", 6), ("N. AMERICA", 5),
         ("E. ASIA", 4), ("AFRICA", 4), ("SE ASIA", 3), ("OCEANIA", 3),
         ("S. ASIA", 2), ("WORLD", 2)]
CHIP_COL = [(60, 110, 200), (230, 120, 40), (40, 160, 80), (0, 150, 150),
            (220, 175, 25), (140, 90, 190), (230, 90, 140), (110, 200, 90),
            (205, 50, 50), (120, 120, 120)]

def draw_also_row(cv, x, y, w, rh, num, city, head, src, region):
    col = REG_COL[region]
    cv.fill_rect(x, y, x + w, y + rh, mix(col, PAPER, 0.88))
    cv.fill_rect(x, y, x + 4, y + rh, col)
    cv.fill_rect(x + 6, y + 1, x + 19, y + rh - 1, col)
    draw_text(cv, x + 12.5, y + rh - 3.5, str(num), 8, WHITE, bold=True, align="c")
    txt = "%s: %s (%s)" % (city, head, src)
    draw_text(cv, x + 23, y + rh - 3, txt, 8.2, INK, bold=True)

def draw_page(cv):
    cv.fill_rect(0, 0, W, H, CREAM)
    cv.rect(4, 4, W - 8, H - 8, fill=None, stroke=INK, lw=2)
    # top line
    top = ("THE WORLD IN ONE DAY • 44 STORIES • 10 REGIONS • 13 DRAWN SCENES • "
           "18 SOURCES — EVERY ONE FROM SATURDAY 28 NOVEMBER 2026")
    draw_text(cv, W / 2, 13, top, fit_size(top, 1000, 10.5, True), INK, bold=True, align="c")
    # masthead
    draw_text(cv, W / 2, 65, "Saturday 28 November 2026",
              fit_size("Saturday 28 November 2026", 1000, 54, True), INK, bold=True, align="c")
    cv.hline(8, 1016, 70, 2, RED)
    sub = ("A blast beside an Afghan school kills 10 • Taiwan and Victoria vote • "
           "Black Friday takings hit a record $13.1bn")
    draw_text(cv, W / 2, 84, sub, fit_size(sub, 1000, 13, True), RED, bold=True, align="c")
    # region chips
    cx = 8
    total = sum(text_width("%s %d" % c, 11, True) + 12 for c in CHIPS)
    gap = (1008 - total) / (len(CHIPS) - 1)
    for i, (name, n) in enumerate(CHIPS):
        lab = "%s %d" % (name, n)
        cw = text_width(lab, 11, True) + 12
        cv.fill_rect(cx, 90, cx + cw, 108, CHIP_COL[i])
        draw_text(cv, cx + cw / 2, 104, lab, 11, WHITE, bold=True, align="c")
        cx += cw + gap
    # UTC strip
    cv.fill_rect(8, 112, 1016, 130, NAVY)
    utc = ("SATURDAY IN UTC   01:24 Missile down • 04:33 Kunar blast • 06:29 Drones hit Kyiv • "
           "09:42 Myanmar strike • 11:30 Bridge hit • 13:20 Albanian landslides")
    draw_text(cv, 12, 126, utc, fit_size(utc, 1000, 11, True), WHITE, bold=True)
    # heroes + sidebar
    hx = [8, 262, 516]
    for i, h in enumerate(HEROES):
        hero_panel(cv, hx[i], 134, 248, 222, *h)
    sx, sw = 770, 246
    cv.fill_rect(sx, 134, sx + sw, 356, NAVY)
    cv.fill_rect(sx, 134, sx + sw, 154, RED)
    draw_text(cv, sx + sw / 2, 149, "THE DAY IN NUMBERS", 12.5, WHITE, bold=True, align="c")
    nums = [("1,246", "drones downed overnight"), ("$13.1bn", "Black Friday online spend"),
            ("110", "hurt in the Kunar school blast"), ("4,000", "rescued off Crete in a day"),
            ("$51", "Brent crude"), ("12 yrs", "Labor rule in Victoria ends")]
    yy = 154
    for (n, cap) in nums:
        yy += 20
        draw_text(cv, sx + 12, yy, n, 18, YEL, bold=True)
        yy += 11
        draw_text(cv, sx + 12, yy, cap, 10, WHITE)
    # medium rows
    mx = [8, 211, 414, 617, 820]
    for i, m in enumerate(MEDIUMS[:5]):
        medium_panel(cv, mx[i], 362, 197, 140, *m)
    for i, m in enumerate(MEDIUMS[5:]):
        medium_panel(cv, mx[i], 508, 197, 140, *m)
    # ALSO header + list
    cv.fill_rect(8, 652, 1016, 668, RED)
    draw_text(cv, 12, 664, "ALSO ON SATURDAY 28 NOVEMBER – 31 MORE STORIES, BY REGION",
              11.5, WHITE, bold=True)
    rh = 11.2
    col1 = ALSO[:16]; col2 = ALSO[16:]
    for i, a in enumerate(col1):
        draw_also_row(cv, 8, 672 + i * rh, 498, rh, *a)
    for i, a in enumerate(col2):
        draw_also_row(cv, 518, 672 + i * rh, 498, rh, *a)
    # still to come
    draw_text(cv, 8, 860, "STILL TO COME (UTC): Spain votes Sun 29 Nov • Estonia closes Russia "
              "crossings 1 Dec • Thailand mining-chemical ban 30 Nov", 10, INK, bold=True)
    # map box
    cv.rect(8, 866, 632, 150, fill=PAPER, stroke=INK, lw=1.5)
    draw_text(cv, 14, 880, "WHERE IT HAPPENED", 11, RED, bold=True)
    draw_map(cv, 14, 884, 620, 100)
    draw_text(cv, 14, 997, "1 Asadabad - 2 Taipei - 3 Melbourne - 4 Hagway - 5 Kyiv - 6 Gaza City - 7 Riyadh",
              8.5, INK)
    draw_text(cv, 14, 1008, "8 New York - 9 Entebbe - 10 Falklands - 11 Crete - 12 New York - 13 Peru",
              8.5, INK)
    # date check
    rx, rw = 646, 370
    cv.rect(rx, 866, rw, 70, fill=PAPER, stroke=INK, lw=1.5)
    cv.fill_rect(rx, 866, rx + rw, 880, RED)
    draw_text(cv, rx + 6, 877, "DATE CHECK – NOT ON THIS PAGE", 10.5, WHITE, bold=True)
    dc = ["Pacific Anchor strikes – Fri 27 Nov", "$6.3bn crypto theft – 29 Oct",
          "Kenya cult verdict – Fri 27 Nov", "Norse Atlantic filing – Fri 27 Nov",
          "ICJ Rohingya ruling – 21 Nov"]
    yy = 880
    for d in dc:
        yy += 11
        draw_text(cv, rx + 6, yy, d, 8, INK)
    # how sure
    hy = 942
    cv.rect(rx, hy, rw, 74, fill=PAPER, stroke=INK, lw=1.5)
    cv.fill_rect(rx, hy, rx + rw, hy + 14, RED)
    draw_text(cv, rx + 6, hy + 11, "HOW SURE", 10.5, WHITE, bold=True)
    hs = [("OFFICIAL", "an authority's own word"),
          ("CONFIRMED", "two or more sources"),
          ("REPORTED", "one named outlet; CLAIM one side's word")]
    yy = hy + 14
    for (a, b) in hs:
        yy += 11
        draw_text(cv, rx + 6, yy, a, 8, RED, bold=True)
        draw_text(cv, rx + 6 + text_width(a + " ", 8, True), yy, b, 8, INK)
    yy += 11
    draw_text(cv, rx + 6, yy, "Every story happened on, or was first reported on,", 8, INK)
    yy += 11
    draw_text(cv, rx + 6, yy, "Saturday 28 November 2026.", 8, INK, bold=True)

def draw_glyph_test(cv):
    cv.fill_rect(0, 0, W, H, WHITE)
    s = "S 2 28 2026 STORIES SOURCES Storm 5 $ 1 l I 0 O 6 8 9 %"
    draw_text(cv, 20, 120, s, 34, INK, bold=True)
    draw_text(cv, 20, 220, "Saturday 28 November 2026", 44, INK, bold=True)
    draw_text(cv, 20, 320, "S 2 5 6 8 9 0 O l I 1 $ % 26 percent", 34, INK)
    draw_text(cv, 20, 420, "Blast beside Afghan school kills 10", 30, INK, bold=True)
    draw_text(cv, 20, 520, "Energy bills to rise 26 percent in January (Reuters)", 26, INK)
    draw_text(cv, 20, 620, "$6.3bn crypto theft – 29 Oct", 26, INK)

def out_dir():
    d = os.environ.get("OUTPUT_DIR")
    if d:
        return d
    if os.path.isdir("/output"):
        return "/output"
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "out")

def main():
    cv = Canvas(W, H)
    if os.environ.get("GLYPH_TEST"):
        draw_glyph_test(cv)
        path = os.path.join(out_dir(), "glyph-test.png")
    else:
        draw_page(cv)
        path = os.path.join(out_dir(), "entry.png")
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    write_png(path, cv.downsample())
    print("wrote", path)

if __name__ == "__main__":
    main()
