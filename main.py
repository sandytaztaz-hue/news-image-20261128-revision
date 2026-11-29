#!/usr/bin/env python3
"""Sum 28 (news-image-20261128) — broadsheet of Saturday 28 November 2026.

Draws a 1024x1024 classic-newspaper front page entirely from vector shapes:
every letterform is a filled polygon outline authored here, every picture is a
layered vector scene with real 3D depth (top face, darker side face, shadow).
Python standard library only. Writes /output/entry.png (or
$MAKEFUN_OUTPUT_DIR/entry.png). Deterministic: same bytes on every run.
"""
import math
import os
import struct
import zlib

W, H = 1024, 1024
SS = 2                      # supersample factor for smooth edges
SW, SH = W * SS, H * SS     # supersampled canvas size

# ---------------------------------------------------------------- PNG writer
def write_png(path, w, h, rgb):
    def chunk(kind, data):
        c = struct.pack(">I", len(data)) + kind + data
        return c + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    raw = bytearray()
    stride = w * 3
    for y in range(h):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
    png += chunk(b"IDAT", zlib.compress(bytes(raw), 9))
    png += chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


def downsample(buf):
    """Average 2x2 blocks of the supersampled RGB buffer into 1024x1024."""
    out = bytearray(W * H * 3)
    ws3 = SW * 3
    for oy in range(H):
        r0 = oy * 2 * ws3
        r1 = r0 + ws3
        ob = oy * W * 3
        for ox in range(W):
            i0 = r0 + ox * 6
            i1 = r1 + ox * 6
            o = ob + ox * 3
            out[o] = (buf[i0] + buf[i0 + 3] + buf[i1] + buf[i1 + 3]) >> 2
            out[o + 1] = (buf[i0 + 1] + buf[i0 + 4] + buf[i1 + 1] + buf[i1 + 4]) >> 2
            out[o + 2] = (buf[i0 + 2] + buf[i0 + 5] + buf[i1 + 2] + buf[i1 + 5]) >> 2
    return bytes(out)


# ------------------------------------------------------------------ canvas
def hx(s):
    s = s.lstrip("#")
    return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))


def shade(rgb, f):
    return tuple(max(0, min(255, int(c * f))) for c in rgb)


def mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


class Canvas:
    def __init__(self, paper):
        self.buf = bytearray(bytes(paper) * (SW * SH))
        self.w3 = SW * 3

    def rect(self, x, y, w, h, color):
        """Fill an axis-aligned rect; coords in device pixels (floats ok)."""
        x0 = max(0, int(math.floor(x * SS)))
        x1 = min(SW, int(math.ceil((x + w) * SS)))
        y0 = max(0, int(math.floor(y * SS)))
        y1 = min(SH, int(math.ceil((y + h) * SS)))
        if x1 <= x0 or y1 <= y0:
            return
        fill = bytes(color) * (x1 - x0)
        for yy in range(y0, y1):
            o = yy * self.w3 + x0 * 3
            self.buf[o:o + (x1 - x0) * 3] = fill

    def hline(self, x, y, w, color, thick=1):
        self.rect(x, y, w, thick, color)

    def vline(self, x, y, h, color, thick=1):
        self.rect(x, y, thick, h, color)

    def poly(self, pts, color):
        """Fill a polygon (device-pixel coords) with the even-odd rule."""
        spans = poly_spans(pts)
        self.paint(spans, color)

    def paint(self, spans, color):
        fill3 = bytes(color)
        buf = self.buf
        w3 = self.w3
        for (yy, x0, x1) in spans:
            if yy < 0 or yy >= SH or x1 <= x0:
                continue
            x0 = max(0, x0)
            x1 = min(SW, x1)
            if x1 <= x0:
                continue
            o = yy * w3 + x0 * 3
            buf[o:o + (x1 - x0) * 3] = fill3 * (x1 - x0)

    def circle(self, cx, cy, r, color, n=30):
        pts = [(cx + r * math.cos(2 * math.pi * i / n),
                cy + r * math.sin(2 * math.pi * i / n)) for i in range(n)]
        self.poly(pts, color)

    def ellipse(self, cx, cy, rx, ry, color, n=30):
        pts = [(cx + rx * math.cos(2 * math.pi * i / n),
                cy + ry * math.sin(2 * math.pi * i / n)) for i in range(n)]
        self.poly(pts, color)

    def grad_rect(self, x, y, w, h, top, bottom, bands=20):
        for i in range(bands):
            t = (i + 0.5) / bands
            self.rect(x, y + h * i / bands, w, h / bands + 0.6,
                      mix(top, bottom, t))

    def thick_line(self, x0, y0, x1, y1, width, color):
        dx, dy = x1 - x0, y1 - y0
        ln = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / ln * width / 2.0, dx / ln * width / 2.0
        self.poly([(x0 + nx, y0 + ny), (x1 + nx, y1 + ny),
                   (x1 - nx, y1 - ny), (x0 - nx, y0 - ny)], color)


def poly_spans(pts):
    """Scanline spans (y, x0, x1) in supersampled pixels, even-odd fill."""
    sp = [(x * SS, y * SS) for (x, y) in pts]
    ys = [p[1] for p in sp]
    # NOTE: y may be negative (glyph-local coords sit above the baseline);
    # paint() skips rows outside the canvas, so do NOT clamp here.
    y0 = int(math.floor(min(ys)))
    y1 = int(math.ceil(max(ys)))
    out = []
    n = len(sp)
    for yy in range(y0, y1):
        yc = yy + 0.5
        xs = []
        for i in range(n):
            ax, ay = sp[i]
            bx, by = sp[(i + 1) % n]
            if ay == by:
                continue
            if (ay <= yc < by) or (by <= yc < ay):
                xs.append(ax + (yc - ay) * (bx - ax) / (by - ay))
        if len(xs) < 2:
            continue
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            x0 = int(math.floor(xs[i]))
            x1 = int(math.ceil(xs[i + 1]))
            if x1 > x0:
                out.append((yy, x0, x1))
    return out


# ------------------------------------------------------------------ 3D kit
def box3d(cv, x, y, w, h, d, front, top=None, side=None, shadow=True,
          ground=None):
    """A box with a lighter top face, a darker side face (>=6px wide) and a
    soft shadow underneath. (x, y) is the top-left of the front face."""
    d = max(d, 6.0)
    if shadow:
        sh = shade(ground if ground else (120, 110, 95), 0.55)
        cv.ellipse(x + w / 2 + d / 2, y + h + 2.5, w / 2 + d / 2 + 2, 3.2, sh)
    tc = top if top is not None else shade(front, 1.28)
    sc = side if side is not None else shade(front, 0.58)
    cv.poly([(x, y), (x + w, y), (x + w + d, y - d * 0.55),
             (x + d, y - d * 0.55)], tc)                    # top face
    cv.poly([(x + w, y), (x + w + d, y - d * 0.55),
             (x + w + d, y + h - d * 0.55), (x + w, y + h)], sc)  # side face
    cv.rect(x, y, w, h, front)                             # front face
    cv.hline(x, y - d * 0.55, w + d, (255, 255, 255), 1.2)  # top highlight


def roof_prism(cv, x, y, w, h, d, color, dark=None):
    """A gabled roof sitting on a box whose front face starts at (x, y)."""
    dk = dark if dark is not None else shade(color, 0.55)
    cv.poly([(x - 3, y), (x + w / 2, y - h), (x + w + 3, y)], color)
    cv.poly([(x + w + 3, y), (x + w / 2, y - h),
             (x + w / 2 + d, y - h - d * 0.4), (x + w + d + 3, y - d * 0.4)],
            dk)


def person(cv, x, y, s, color, head=None):
    cv.circle(x, y - 7.5 * s, 3.2 * s, head if head else shade(color, 1.6))
    cv.rect(x - 2.6 * s, y - 4.4 * s, 5.2 * s, 9.5 * s, color)
    cv.rect(x - 2.6 * s, y + 5.0 * s, 2.0 * s, 6.0 * s, shade(color, 0.7))
    cv.rect(x + 0.6 * s, y + 5.0 * s, 2.0 * s, 6.0 * s, shade(color, 0.7))


def tree(cv, x, y, s, ground=None):
    cv.rect(x - 1.2 * s, y - 6 * s, 2.4 * s, 6 * s, (110, 72, 40))
    cv.circle(x, y - 9 * s, 4.6 * s, (52, 122, 62))
    cv.circle(x - 3 * s, y - 6 * s, 3.2 * s, (64, 138, 72))
    cv.circle(x + 3 * s, y - 6 * s, 3.2 * s, (44, 108, 54))


def sun(cv, x, y, r=9):
    cv.circle(x, y, r, (250, 196, 66))
    cv.circle(x, y, r * 0.62, (255, 224, 130))


def cloud(cv, x, y, s=1.0, color=(255, 255, 255)):
    cv.ellipse(x, y, 12 * s, 5 * s, color)
    cv.ellipse(x - 8 * s, y + 1 * s, 7 * s, 4 * s, color)
    cv.ellipse(x + 8 * s, y + 1 * s, 7 * s, 4 * s, color)

# ============================================================ vector serif font
# Glyph space: em 1000, baseline y=0, cap height 700, x-height 500,
# descender -220. Every glyph is a list of contours; contours are lists of
# (x, y) points in y-up space. Filled with the even-odd rule, so a bowl is
# an outer contour plus an inner contour. Thick verticals, thin horizontals,
# serif feet on free stem ends: a clean classic newspaper serif.
# wt = weight factor: 1.0 regular, 1.38 bold.

def _rect(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def _ell(cx, cy, rx, ry, n=26):
    return [(cx + rx * math.cos(2 * math.pi * i / n),
             cy + ry * math.sin(2 * math.pi * i / n)) for i in range(n)]


def _arc(cx, cy, rx, ry, a0, a1, n=22):
    a0r, a1r = math.radians(a0), math.radians(a1)
    if a1r <= a0r:
        a1r += 2 * math.pi
    return [(cx + rx * math.cos(a0r + (a1r - a0r) * i / n),
             cy + ry * math.sin(a0r + (a1r - a0r) * i / n))
            for i in range(n + 1)]


def _ring(cx, cy, rx, ry, t):
    irx = max(12, rx - t)
    iry = max(12, ry - t)
    return [_ell(cx, cy, rx, ry), _ell(cx, cy, irx, iry)[::-1]]


def _band(cx, cy, rx, ry, t, a0, a1):
    """A curved stroke: outer arc a0..a1, inner arc back. One closed contour."""
    outer = _arc(cx, cy, rx, ry, a0, a1)
    irx = max(12, rx - t)
    iry = max(12, ry - t)
    inner = _arc(cx, cy, irx, iry, a0, a1)[::-1]
    return [outer + inner]


def _diag(x0, y0, x1, y1, w):
    dx, dy = x1 - x0, y1 - y0
    ln = math.hypot(dx, dy) or 1.0
    nx, ny = -dy / ln * w / 2.0, dx / ln * w / 2.0
    return [(x0 + nx, y0 + ny), (x1 + nx, y1 + ny),
            (x1 - nx, y1 - ny), (x0 - nx, y0 - ny)]


def _stem(x, y0, y1, wt, stop=False, sbot=False):
    w = 104 * wt
    cs = [_rect(x, y0, x + w, y1)]
    if stop:
        cs.append(_rect(x - 52, y1 - 44, x + w + 52, y1))
    if sbot:
        cs.append(_rect(x - 52, y0, x + w + 52, y0 + 44))
    return cs


def _bar(x0, x1, y0, y1, wt):
    return [_rect(x0, y0, x1, y1 + (30 * (wt - 1.0)))]


def _stroke(pts, w):
    """Outline of a stroked polyline spine (flat end caps). One contour."""
    n = len(pts)
    left, right = [], []
    for i, (x, y) in enumerate(pts):
        if i == 0:
            dx, dy = pts[1][0] - x, pts[1][1] - y
        elif i == n - 1:
            dx, dy = x - pts[i - 1][0], y - pts[i - 1][1]
        else:
            dx, dy = pts[i + 1][0] - pts[i - 1][0], pts[i + 1][1] - pts[i - 1][1]
        ln = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / ln * w / 2.0, dx / ln * w / 2.0
        left.append((x + nx, y + ny))
        right.append((x - nx, y - ny))
    return [left + right[::-1]]


_S_SPINE = [(520, 580), (430, 660), (320, 680), (200, 660), (110, 580),
            (90, 500), (140, 420), (240, 370), (320, 350), (400, 330),
            (480, 290), (540, 220), (540, 150), (480, 80), (380, 30),
            (280, 20), (180, 50), (120, 110), (110, 160)]


def _s_spine_small():
    return [(270 + (x - 320) * 0.70, 255 + (y - 350) * 0.64)
            for (x, y) in _S_SPINE]


def G(adv, *contour_groups):
    """Assemble a glyph: adv = advance width, groups = contour lists or
    single contours (a group whose first item is a point is one contour)."""
    cs = []
    for g in contour_groups:
        if not g:
            continue
        if isinstance(g[0][0], (int, float)):
            cs.append(g)
        else:
            cs.extend(g)
    return (adv, cs)


def build_glyphs(wt):
    sw = 104 * wt          # stem width
    rt = 104 * wt          # ring thickness
    bh = 96 * wt           # bar height
    g = {}
    g["A"] = G(640, _diag(70, 0, 320, 700, sw), _diag(570, 0, 320, 700, sw),
               _bar(185, 455, 240, 240 + bh, wt),
               [_rect(18, 0, 150, 44)], [_rect(490, 0, 622, 44)])
    g["B"] = G(620, _stem(0, 0, 700, wt, True, True),
               _band(104, 540, 400, 160, rt, -90, 90),
               _band(104, 160, 430, 160, rt, -90, 90))
    g["C"] = G(620, _band(330, 350, 300, 350, rt, -52, 232))
    g["D"] = G(640, _stem(0, 0, 700, wt, True, True),
               _band(104, 350, 460, 350, rt, -90, 90))
    g["E"] = G(580, _stem(0, 0, 700, wt, True, True),
               _bar(0, 540, 700 - bh, 700, wt), _bar(0, 460, 302, 302 + bh, wt),
               _bar(0, 560, 0, bh, wt))
    g["F"] = G(540, _stem(0, 0, 700, wt, True, True),
               _bar(0, 520, 700 - bh, 700, wt), _bar(0, 440, 302, 302 + bh, wt))
    g["G"] = G(640, _band(330, 350, 300, 350, rt, -48, 228),
               _bar(340, 600, 260, 260 + bh, wt), [_rect(508, 140, 600, 348)])
    g["H"] = G(640, _stem(0, 0, 700, wt, True, True),
               _stem(536, 0, 700, wt, True, True),
               _bar(104, 536, 302, 302 + bh, wt))
    g["I"] = G(320, _stem(108, 0, 700, wt),
               _bar(0, 320, 700 - bh, 700, wt), _bar(0, 320, 0, bh, wt))
    g["J"] = G(540, _stem(380, 120, 700, wt),
               _band(360, 150, 240, 150, rt * 0.95, 170, 285),
               _bar(220, 600, 700 - bh, 700, wt))
    g["K"] = G(620, _stem(0, 0, 700, wt, True, True),
               _diag(210, 360, 540, 700, sw), _diag(280, 330, 560, 0, sw))
    g["L"] = G(560, _stem(0, 0, 700, wt, True, True),
               _bar(0, 540, 0, bh, wt))
    g["M"] = G(760, _stem(0, 0, 700, wt, True, True),
               _stem(656, 0, 700, wt, True, True),
               _diag(104, 700, 380, 120, sw * 0.95),
               _diag(656, 700, 380, 120, sw * 0.95))
    g["N"] = G(680, _stem(0, 0, 700, wt, True, True),
               _stem(576, 0, 700, wt, True, True),
               _diag(104, 700, 576, 0, sw))
    g["O"] = G(660, _ring(330, 350, 300, 350, rt))
    g["P"] = G(600, _stem(0, 0, 700, wt, True, True),
               _band(104, 520, 400, 180, rt, -90, 90))
    g["Q"] = G(660, _ring(330, 350, 300, 350, rt),
               _diag(430, 180, 600, -60, sw * 0.85))
    g["R"] = G(620, _stem(0, 0, 700, wt, True, True),
               _band(104, 520, 400, 180, rt, -90, 90),
               _diag(240, 340, 580, 0, sw))
    g["S"] = G(600, _stroke(_S_SPINE, 104 * wt))
    g["T"] = G(620, _bar(0, 620, 700 - bh, 700, wt),
               _stem(258, 0, 660, wt, False, True))
    g["U"] = G(660, _stem(0, 150, 700, wt, True, False),
               _stem(556, 150, 700, wt, True, False),
               _band(330, 150, 278, 150, rt, 180, 360))
    g["V"] = G(640, _diag(40, 700, 320, 0, sw), _diag(600, 700, 320, 0, sw))
    g["W"] = G(920, _diag(20, 700, 230, 0, sw * 0.95),
               _diag(440, 700, 230, 0, sw * 0.95),
               _diag(480, 700, 690, 0, sw * 0.95),
               _diag(900, 700, 690, 0, sw * 0.95))
    g["X"] = G(620, _diag(50, 700, 570, 0, sw), _diag(570, 700, 50, 0, sw))
    g["Y"] = G(620, _diag(40, 700, 310, 280, sw),
               _diag(580, 700, 310, 280, sw),
               _stem(258, 0, 340, wt, False, True))
    g["Z"] = G(600, _bar(0, 600, 700 - bh, 700, wt),
               _diag(560, 700 - bh, 40, bh, sw), _bar(0, 600, 0, bh, wt))
    return g

def build_lower(wt):
    sw = 92 * wt
    rt = 92 * wt
    bh = 88 * wt
    g = {}
    g["a"] = G(560, _ring(270, 250, 200, 250, rt),
               _stem(440, 0, 520, wt, True, True))
    g["b"] = G(560, _stem(0, 0, 700, wt, False, True),
               _ring(300, 250, 210, 250, rt))
    g["c"] = G(520, _band(280, 250, 200, 250, rt, -48, 228))
    g["d"] = G(560, _ring(260, 250, 200, 250, rt),
               _stem(440, 0, 700, wt, True, True))
    g["e"] = G(520, _band(280, 260, 200, 240, rt, -55, 235),
               _bar(70, 500, 250, 250 + bh, wt))
    g["f"] = G(440, _stem(150, 0, 700, wt),
               _band(200, 620, 140, 90, rt * 0.95, 0, 180),
               _bar(60, 400, 380, 380 + bh, wt))
    g["g"] = G(560, _ring(280, 250, 200, 250, rt),
               _stem(440, -200, 500, wt),
               _band(330, -100, 180, 120, rt * 0.95, 180, 360))
    g["h"] = G(560, _stem(0, 0, 700, wt, False, True),
               _band(300, 300, 200, 200, rt, 0, 180),
               _stem(448, 0, 320, wt))
    g["i"] = G(280, [_ell(140, 620, 56, 56)], _stem(92, 0, 500, wt, True, True))
    g["j"] = G(300, [_ell(150, 620, 56, 56)], _stem(104, -200, 500, wt),
               _band(150, -120, 130, 90, rt * 0.95, 180, 300))
    g["k"] = G(540, _stem(0, 0, 700, wt, False, True),
               _diag(180, 300, 480, 500, sw), _diag(240, 280, 500, 0, sw))
    g["l"] = G(280, _stem(92, 0, 700, wt, True, True))
    g["m"] = G(840, _stem(0, 0, 500, wt, False, True),
               _stem(368, 0, 320, wt), _stem(736, 0, 320, wt),
               _band(272, 300, 184, 200, rt, 0, 180),
               _band(640, 300, 184, 200, rt, 0, 180))
    g["n"] = G(560, _stem(0, 0, 500, wt, False, True),
               _band(300, 300, 200, 200, rt, 0, 180),
               _stem(448, 0, 320, wt))
    g["o"] = G(540, _ring(270, 250, 200, 250, rt))
    g["p"] = G(560, _stem(0, -200, 500, wt),
               _ring(320, 250, 200, 250, rt))
    g["q"] = G(560, _ring(260, 250, 200, 250, rt),
               _stem(440, -200, 500, wt))
    g["r"] = G(400, _stem(0, 0, 500, wt, False, True),
               _band(240, 360, 160, 140, rt * 0.95, 0, 140))
    g["s"] = G(500, _stroke(_s_spine_small(), 92 * wt))
    g["t"] = G(400, _stem(130, 0, 640, wt),
               _bar(40, 380, 380, 380 + bh, wt),
               _band(180, 60, 120, 90, rt * 0.95, 180, 320))
    g["u"] = G(560, _stem(0, 180, 500, wt, True, False),
               _stem(448, 180, 500, wt, True, False),
               _band(280, 180, 190, 180, rt, 180, 360))
    g["v"] = G(520, _diag(30, 500, 260, 0, sw), _diag(490, 500, 260, 0, sw))
    g["w"] = G(760, _diag(20, 500, 190, 0, sw * 0.95),
               _diag(360, 500, 190, 0, sw * 0.95),
               _diag(400, 500, 570, 0, sw * 0.95),
               _diag(740, 500, 570, 0, sw * 0.95))
    g["x"] = G(500, _diag(40, 500, 460, 0, sw), _diag(460, 500, 40, 0, sw))
    g["y"] = G(520, _diag(30, 500, 260, 60, sw),
               _diag(490, 500, 260, 60, sw),
               _diag(260, 60, 120, -200, sw * 0.95))
    g["z"] = G(480, _bar(0, 480, 500 - bh, 500, wt),
               _diag(440, 500 - bh, 40, bh, sw), _bar(0, 480, 0, bh, wt))
    return g


def build_digits(wt):
    sw = 100 * wt
    rt = 100 * wt
    bh = 96 * wt
    g = {}
    g["0"] = G(560, _ring(280, 350, 240, 350, rt))
    g["1"] = G(400, _diag(90, 540, 230, 700, sw),
               _stem(180, 0, 700, wt), _bar(60, 360, 0, bh, wt))
    g["2"] = G(560, _band(280, 520, 240, 180, rt, 0, 205),
               _diag(480, 400, 80, bh, sw), _bar(40, 520, 0, bh, wt))
    g["3"] = G(560, _band(290, 520, 230, 170, rt, -70, 110),
               _band(290, 180, 250, 170, rt, -75, 105))
    g["4"] = G(580, _diag(420, 700, 120, 140, sw),
               _bar(60, 500, 140, 140 + bh, wt), _stem(380, 0, 700, wt))
    g["5"] = G(560, _bar(80, 520, 700 - bh, 700, wt),
               _stem(80, 170, 700, wt),
               _band(290, 170, 240, 170, rt, 180, 360))
    g["6"] = G(560, _ring(280, 190, 230, 190, rt),
               _diag(90, 330, 300, 700, sw * 0.95))
    g["7"] = G(560, _bar(40, 540, 700 - bh, 700, wt),
               _diag(500, 700 - bh, 140, 0, sw))
    g["8"] = G(560, _ring(280, 520, 210, 170, rt * 0.95),
               _ring(280, 180, 230, 170, rt * 0.95))
    g["9"] = G(560, _ring(280, 520, 230, 170, rt),
               _stem(396, 0, 500, wt))
    return g


def build_punct(wt):
    sw = 96 * wt
    g = {}
    g[" "] = G(280)
    g["."] = G(280, [_ell(140, 40, 60, 60)])
    g[","] = G(280, [_ell(140, 60, 60, 60)], _diag(180, 60, 90, -140, 70))
    g[":"] = G(280, [_ell(140, 420, 60, 60)], [_ell(140, 60, 60, 60)])
    g[";"] = G(280, [_ell(140, 420, 60, 60)], [_ell(140, 60, 60, 60)],
               _diag(180, 60, 90, -140, 70))
    g["!"] = G(300, [_rect(104, 220, 196, 700)], [_ell(150, 60, 62, 62)])
    g["?"] = G(540, _band(270, 520, 200, 170, 92 * wt, -10, 200),
               [_rect(224, 180, 316, 350)], [_ell(270, 60, 62, 62)])
    g["'"] = G(280, _diag(200, 700, 120, 470, 80))
    g['"'] = G(480, _diag(180, 700, 110, 470, 80),
               _diag(380, 700, 310, 470, 80))
    g["-"] = G(360, _bar(40, 320, 280, 280 + 88 * wt, wt))
    g["–"] = G(520, _bar(30, 490, 280, 280 + 88 * wt, wt))
    g["—"] = G(760, _bar(20, 740, 280, 280 + 88 * wt, wt))
    g["·"] = G(300, [_ell(150, 300, 56, 56)])
    g["•"] = G(340, [_ell(170, 300, 86, 86)])
    g["("] = G(360, _band(220, 350, 160, 350, 80 * wt, 55, 305))
    g[")"] = G(360, _band(140, 350, 160, 350, 80 * wt, -125, 125))
    g["/"] = G(360, _diag(260, 700, 100, 0, 80))
    g["$"] = G(560, _stroke(_S_SPINE, 88 * wt),
               [_rect(236, -40, 324, 740)])
    g["%"] = G(760, _ring(190, 520, 140, 170, 80 * wt),
               _ring(570, 180, 140, 170, 80 * wt),
               _diag(620, 700, 140, 0, 80))
    g["~"] = G(520, _band(260, 350, 200, 90, 80 * wt, 20, 160),
               _band(260, 350, 200, 90, 80 * wt, 200, 340))
    g["&"] = G(640, _ring(280, 200, 180, 200, 88 * wt),
               _band(280, 480, 180, 140, 88 * wt, 0, 200),
               _diag(140, 420, 480, 700, 88 * wt))
    g["+"] = G(520, _bar(60, 460, 300, 300 + 88 * wt, wt),
               [_rect(210, 100, 310, 600)])
    g["="] = G(520, _bar(60, 460, 420, 420 + 88 * wt, wt),
               _bar(60, 460, 200, 200 + 88 * wt, wt))
    g["’"] = G(280, _diag(200, 700, 120, 470, 80))
    g["…"] = G(760, [_ell(140, 40, 60, 60)], [_ell(380, 40, 60, 60)],
               [_ell(620, 40, 60, 60)])
    return g


def build_accents(wt):
    def acute(cx):
        return _diag(cx - 45, 640, cx + 55, 830, 72 * wt)
    g = {}
    g["í"] = G(280, _stem(92, 0, 500, wt, True, True), acute(150))
    g["ó"] = G(540, _ring(270, 250, 200, 250, 92 * wt), acute(280))
    g["á"] = G(560, _ring(270, 250, 200, 250, 92 * wt),
               _stem(440, 0, 520, wt, True, True), acute(290))
    g["é"] = G(520, _band(280, 260, 200, 240, 92 * wt, -55, 235),
               _bar(70, 500, 250, 250 + 88 * wt, wt), acute(290))
    g["ú"] = G(560, _stem(0, 180, 500, wt, True, False),
               _stem(448, 180, 500, wt, True, False),
               _band(280, 180, 190, 180, 92 * wt, 180, 360), acute(280))
    return g


FONTS = {}
for _wt, _name in ((1.0, "reg"), (1.38, "bold")):
    _all = {}
    _all.update(build_glyphs(_wt))
    _all.update(build_lower(_wt))
    _all.update(build_digits(_wt))
    _all.update(build_punct(_wt))
    _all.update(build_accents(_wt))
    FONTS[_name] = _all
del _wt, _name, _all


# -------------------------------------------------------------- text engine
_glyph_cache = {}


def _glyph_spans(ch, size, bold):
    key = (ch, size, bold)
    hit = _glyph_cache.get(key)
    if hit is not None:
        return hit
    font = FONTS["bold" if bold else "reg"]
    adv, contours = font.get(ch, (500, []))
    # scale is in device px; poly_spans applies the SS factor itself.
    scale = size / 1000.0
    spans = []
    for contour in contours:
        pts = [(x * scale, -y * scale) for (x, y) in contour]
        spans.extend(poly_spans(pts))
    res = (adv * scale, spans)
    _glyph_cache[key] = res
    return res


def text_width(text, size, bold=False):
    w = 0.0
    for ch in text:
        adv, _ = _glyph_spans(ch, size, bold)
        w += adv
    return w


def draw_text(cv, x, baseline_y, text, size, color, bold=False, align="left"):
    w = text_width(text, size, bold)
    if align == "center":
        x -= w / 2.0
    elif align == "right":
        x -= w
    pen = x * SS
    by = baseline_y * SS
    for ch in text:
        adv, spans = _glyph_spans(ch, size, bold)
        if spans:
            shifted = [(yy + int(round(by)), xx + int(round(pen)),
                        xx2 + int(round(pen))) for (yy, xx, xx2) in spans]
            cv.paint(shifted, color)
        pen += adv * SS
    return x + w


def fit_size(text, max_w, start, floor, bold=False):
    size = start
    while size > floor and text_width(text, size, bold) > max_w:
        size -= 0.5
    return size


def wrap_text(text, max_w, size, bold=False, max_lines=2):
    words = text.split(" ")
    lines, cur = [], ""
    for word in words:
        trial = word if not cur else cur + " " + word
        if text_width(trial, size, bold) <= max_w or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines[:max_lines]


def draw_lines(cv, x, y, lines, size, color, bold=False, leading=None):
    lead = leading if leading is not None else size + 2.5
    for i, ln in enumerate(lines):
        draw_text(cv, x, y + i * lead + size * 0.82, ln, size, color, bold)
    return y + len(lines) * lead

# ------------------------------------------------------------------- scenes
# Each scene paints inside rect (x, y, w, h). Ground line at y + h.
# Every building/vehicle is a box3d: light top face, dark side face >= 6px,
# soft shadow underneath, white highlight on top edges.

def scene_school(cv, x, y, w, h):
    cv.grad_rect(x, y, w, h, (168, 205, 232), (238, 228, 200))
    sun(cv, x + w - 16, y + 14, 8)
    cv.poly([(x, y + h - 26), (x + 30, y + h - 52), (x + 62, y + h - 26)],
            (150, 168, 140))
    cv.poly([(x + 44, y + h - 26), (x + 84, y + h - 58), (x + 124, y + h - 26)],
            (132, 152, 126))
    gy = y + h - 22
    cv.grad_rect(x, gy, w, 22, (196, 186, 138), (168, 156, 110))
    box3d(cv, x + 14, gy - 34, 74, 34, 8, (244, 238, 222), ground=(196, 186, 138))
    roof_prism(cv, x + 14, gy - 34, 74, 16, 8, (178, 52, 44))
    cv.rect(x + 22, gy - 22, 10, 22, (90, 60, 46))
    cv.rect(x + 40, gy - 26, 12, 12, (120, 170, 210))
    cv.rect(x + 58, gy - 26, 12, 12, (120, 170, 210))
    box3d(cv, x + 108, gy - 22, 34, 22, 7, (150, 108, 66), ground=(196, 186, 138))
    cv.circle(x + 150, gy - 30, 7, (200, 200, 200))
    cv.circle(x + 158, gy - 36, 9, (210, 210, 210))
    cv.circle(x + 166, gy - 28, 6, (195, 195, 195))
    tree(cv, x + w - 22, gy, 1.1)
    person(cv, x + 96, gy - 1, 1.0, (40, 70, 130))
    person(cv, x + 104, gy - 1, 1.0, (130, 40, 40))


def scene_taipei(cv, x, y, w, h):
    cv.grad_rect(x, y, w, h, (150, 196, 228), (226, 222, 196))
    cloud(cv, x + 30, y + 12, 0.8)
    cloud(cv, x + w - 40, y + 22, 0.7)
    gy = y + h - 16
    cv.grad_rect(x, gy, w, 16, (150, 150, 148), (120, 120, 118))
    bx = x + w / 2 - 14
    for i, (bw, bh) in enumerate(((30, 16), (26, 16), (22, 15), (18, 14))):
        yy = gy - sum(b for _, b in ((30, 16), (26, 16), (22, 15), (18, 14))[:i]) - bh
        # Left-aligned tiers: each upper tier leaves the one below's darker
        # side face and lighter top face exposed on the right.
        box3d(cv, bx, yy, bw, bh, 8,
              (38, 110, 128) if i % 2 == 0 else (52, 128, 146),
              ground=(150, 150, 148), shadow=(i == 0))
    box3d(cv, bx + 11, gy - 76, 4, 10, 5, (220, 180, 60),
          ground=(150, 150, 148), shadow=False)
    box3d(cv, x + 8, gy - 26, 30, 26, 7, (120, 132, 150), ground=(150, 150, 148))
    box3d(cv, x + w - 42, gy - 32, 32, 32, 7, (104, 118, 138), ground=(150, 150, 148))
    tree(cv, x + 52, gy, 0.9)
    tree(cv, x + w - 52, gy, 0.9)


def scene_melbourne(cv, x, y, w, h):
    cv.grad_rect(x, y, w, h, (170, 208, 234), (240, 232, 204))
    sun(cv, x + 18, y + 13, 8)
    gy = y + h - 20
    cv.grad_rect(x, gy, w, 20, (110, 168, 96), (88, 140, 78))
    box3d(cv, x + 22, gy - 34, 108, 34, 8, (236, 228, 206),
          ground=(110, 168, 96))
    for cx in (34, 54, 74, 94, 114):
        cv.rect(x + cx, gy - 30, 5, 30, (210, 200, 176))
        cv.rect(x + cx - 2, gy - 32, 9, 3, (200, 190, 164))
    cv.ellipse(x + 76, gy - 34, 20, 10, (196, 178, 140))
    cv.rect(x + 74, gy - 52, 3, 18, (120, 90, 60))
    cv.poly([(x + 77, gy - 52), (x + 90, gy - 47), (x + 77, gy - 42)],
            (200, 40, 40))
    box3d(cv, x + 140, gy - 20, 26, 20, 6, (150, 150, 148),
          ground=(110, 168, 96))
    tree(cv, x + 12, gy, 0.9)
    tree(cv, x + w - 12, gy, 0.9)
    person(cv, x + 60, gy - 1, 0.9, (30, 60, 110))
    person(cv, x + 100, gy - 1, 0.9, (110, 30, 30))


def scene_magway(cv, x, y, w, h):
    cv.grad_rect(x, y, w, h, (196, 214, 190), (240, 230, 190))
    cv.poly([(x + 96, y + 6), (x + 108, y + 12), (x + 118, y + 8),
             (x + 112, y + 16), (x + 96, y + 16)], (70, 70, 78))
    cv.rect(x + 88, y + 12, 22, 3, (70, 70, 78))
    gy = y + h - 24
    cv.grad_rect(x, gy, w, 24, (140, 176, 100), (112, 148, 80))
    box3d(cv, x + 12, gy - 28, 56, 28, 8, (240, 232, 210),
          ground=(140, 176, 100))
    roof_prism(cv, x + 12, gy - 28, 56, 13, 8, (160, 48, 40))
    box3d(cv, x + 82, gy - 24, 44, 24, 7, (214, 178, 110),
          ground=(140, 176, 100))
    cv.poly([(x + 80, gy - 24), (x + 104, gy - 38), (x + 128, gy - 24)],
            (212, 168, 60))
    cv.circle(x + 150, gy - 34, 6, (190, 190, 190))
    cv.circle(x + 158, gy - 42, 8, (200, 200, 200))
    tree(cv, x + w - 16, gy, 1.0)
    person(cv, x + 74, gy - 1, 0.9, (30, 60, 110))


def scene_kyiv(cv, x, y, w, h):
    cv.grad_rect(x, y, w, h, (18, 28, 58), (58, 74, 110))
    cv.circle(x + w - 20, y + 14, 7, (235, 230, 200))
    cv.circle(x + 30, y + 12, 1.4, (255, 255, 255))
    cv.circle(x + 70, y + 22, 1.4, (255, 255, 255))
    cv.circle(x + 120, y + 10, 1.4, (255, 255, 255))
    gy = y + h - 18
    cv.grad_rect(x, gy, w, 18, (40, 44, 52), (28, 30, 38))
    for bx, bw, bh in ((6, 26, 34), (38, 20, 48), (64, 30, 30), (100, 22, 42),
                       (128, 26, 28)):
        box3d(cv, x + bx, gy - bh, bw, bh, 6, (52, 58, 78),
              ground=(40, 44, 52))
        cv.rect(x + bx + 4, gy - bh + 5, 3, 4, (255, 214, 110))
        cv.rect(x + bx + bw - 8, gy - bh + 12, 3, 4, (255, 214, 110))
    for dx, dy in ((46, 30), (84, 44), (118, 26)):
        cv.circle(x + dx, y + dy, 2.2, (255, 200, 80))
        cv.thick_line(x + dx - 8, y + dy + 6, x + dx, y + dy, 1.2,
                      (255, 200, 80))
    cv.poly([(x + 84, y + 20), (x + 90, y + 32), (x + 102, y + 34),
             (x + 92, y + 40), (x + 96, y + 52), (x + 84, y + 44),
             (x + 72, y + 52), (x + 76, y + 40), (x + 64, y + 34),
             (x + 78, y + 32)], (255, 214, 90))


def scene_gaza(cv, x, y, w, h):
    cv.grad_rect(x, y, w, h, (210, 200, 176), (238, 228, 200))
    cloud(cv, x + 34, y + 12, 0.7, (240, 236, 226))
    gy = y + h - 20
    cv.grad_rect(x, gy, w, 20, (176, 164, 140), (150, 138, 116))
    box3d(cv, x + 12, gy - 32, 64, 32, 8, (244, 242, 236),
          ground=(176, 164, 140))
    cv.rect(x + 38, gy - 26, 12, 4, (200, 40, 40))
    cv.rect(x + 42, gy - 30, 4, 12, (200, 40, 40))
    cv.rect(x + 20, gy - 20, 9, 20, (90, 60, 46))
    box3d(cv, x + 92, gy - 18, 40, 18, 7, (240, 240, 240),
          ground=(176, 164, 140))
    cv.rect(x + 96, gy - 15, 30, 3, (200, 40, 40))
    cv.rect(x + 120, gy - 24, 6, 6, (120, 170, 210))
    cv.poly([(x + 140, gy), (x + 152, gy - 8), (x + 164, gy),
             (x + 172, gy - 6), (x + 178, gy)], (140, 132, 120))
    person(cv, x + 84, gy - 1, 1.0, (40, 40, 40))
    person(cv, x + 140, gy - 1, 1.0, (70, 70, 70))
    person(cv, x + 148, gy - 1, 1.0, (90, 40, 40))


def scene_riyadh(cv, x, y, w, h):
    cv.grad_rect(x, y, w, h, (120, 60, 80), (250, 170, 90))
    gy = y + h - 18
    cv.grad_rect(x, gy, w, 18, (120, 100, 84), (96, 80, 66))
    for bx, bw, bh in ((8, 24, 40), (38, 18, 54), (62, 28, 34), (96, 20, 48),
                       (122, 26, 30)):
        box3d(cv, x + bx, gy - bh, bw, bh, 6, (96, 84, 96),
              ground=(120, 100, 84))
        cv.rect(x + bx + 4, gy - bh + 5, 3, 4, (255, 210, 120))
    cv.thick_line(x + 20, y + 52, x + 120, y + 10, 1.6, (255, 240, 200))
    cv.circle(x + 122, y + 10, 3.4, (255, 200, 80))
    cv.poly([(x + 118, y + 2), (x + 124, y + 12), (x + 134, y + 14),
             (x + 124, y + 18), (x + 126, y + 28), (x + 118, y + 20),
             (x + 110, y + 28), (x + 112, y + 18), (x + 102, y + 14),
             (x + 114, y + 12)], (255, 214, 90))
    cv.circle(x + 60, y + 34, 2.0, (255, 230, 160))


def scene_business(cv, x, y, w, h):
    cv.grad_rect(x, y, w, h, (200, 222, 240), (244, 238, 220))
    gy = y + h - 22
    cv.grad_rect(x, gy, w, 22, (150, 150, 148), (122, 122, 120))
    for bx, bw, bh in ((10, 26, 16), (40, 26, 26), (70, 26, 38), (100, 26, 52)):
        box3d(cv, x + bx, gy - bh, bw, bh, 6, (52, 120, 180),
              ground=(150, 150, 148))
    cv.poly([(x + 12, gy - 18), (x + 42, gy - 28), (x + 72, gy - 40),
             (x + 102, gy - 54), (x + 128, gy - 62)], (200, 40, 40))
    for px, py in ((12, 18), (42, 28), (72, 40), (102, 54), (128, 62)):
        cv.circle(x + px, gy - py, 2.4, (200, 40, 40))
    box3d(cv, x + 138, gy - 20, 34, 20, 6, (220, 120, 60),
          ground=(150, 150, 148))
    cv.rect(x + 138, gy - 20, 34, 5, (180, 40, 40))
    person(cv, x + 150, gy - 1, 0.9, (30, 60, 110))


def scene_entebbe(cv, x, y, w, h):
    cv.grad_rect(x, y, w, h, (172, 210, 226), (232, 238, 214))
    sun(cv, x + w - 18, y + 13, 8)
    gy = y + h - 22
    cv.grad_rect(x, gy, w, 22, (120, 170, 110), (96, 142, 90))
    box3d(cv, x + 14, gy - 30, 66, 30, 8, (244, 246, 240),
          ground=(120, 170, 110))
    cv.rect(x + 40, gy - 24, 12, 4, (40, 160, 80))
    cv.rect(x + 44, gy - 28, 4, 12, (40, 160, 80))
    cv.rect(x + 22, gy - 18, 9, 18, (90, 60, 46))
    cv.rect(x + 60, gy - 18, 12, 12, (120, 170, 210))
    box3d(cv, x + 96, gy - 16, 30, 16, 6, (210, 225, 240),
          ground=(120, 170, 110))
    cv.rect(x + 104, gy - 30, 6, 14, (200, 220, 240))
    cv.rect(x + 104, gy - 33, 8, 4, (60, 90, 130))
    tree(cv, x + 140, gy, 0.9)
    tree(cv, x + 158, gy, 0.8)
    person(cv, x + 88, gy - 1, 0.9, (200, 200, 200))


def scene_falklands(cv, x, y, w, h):
    cv.grad_rect(x, y, w, h, (170, 205, 230), (220, 232, 220))
    cloud(cv, x + 30, y + 10, 0.7)
    gy = y + h - 26
    cv.grad_rect(x, gy, w, 26, (70, 130, 170), (52, 108, 148))
    cv.ellipse(x + 40, gy + 6, 26, 3, (200, 225, 240))
    cv.ellipse(x + 130, gy + 14, 30, 3, (200, 225, 240))
    box3d(cv, x + 60, gy - 34, 56, 12, 7, (90, 90, 96),
          ground=(70, 130, 170), shadow=False)
    cv.ellipse(x + 88, gy + 2, 30, 2.6, (40, 80, 115))
    cv.poly([(x + 72, gy - 34), (x + 78, gy - 62), (x + 84, gy - 62),
             (x + 90, gy - 34)], (120, 120, 126))
    cv.poly([(x + 96, gy - 34), (x + 102, gy - 56), (x + 108, gy - 56),
             (x + 114, gy - 34)], (110, 110, 116))
    cv.thick_line(x + 78, gy - 62, x + 108, gy - 56, 1.4, (140, 140, 146))
    box3d(cv, x + 10, gy - 20, 30, 20, 6, (236, 228, 206),
          ground=(70, 130, 170))
    for cx in (14, 24, 34):
        cv.rect(x + cx, gy - 17, 3, 17, (210, 200, 176))
    person(cv, x + 130, gy - 34, 0.8, (30, 60, 110))


def scene_crete(cv, x, y, w, h):
    cv.grad_rect(x, y, w, h, (150, 198, 230), (210, 228, 240))
    sun(cv, x + 16, y + 12, 7)
    gy = y + h - 30
    cv.grad_rect(x, gy, w, 30, (60, 125, 175), (44, 100, 150))
    for wy in (gy + 8, gy + 18):
        cv.ellipse(x + 40, wy, 30, 2.6, (210, 230, 244))
        cv.ellipse(x + 130, wy + 3, 34, 2.6, (210, 230, 244))
    box3d(cv, x + 18, gy - 14, 52, 14, 7, (230, 230, 230),
          ground=(60, 125, 175))
    cv.rect(x + 30, gy - 26, 16, 12, (200, 80, 60))
    cv.rect(x + 52, gy - 34, 3, 20, (90, 70, 50))
    cv.poly([(x + 55, gy - 34), (x + 70, gy - 26), (x + 55, gy - 22)],
            (240, 240, 240))
    box3d(cv, x + 100, gy - 10, 40, 10, 6, (240, 200, 120),
          ground=(60, 125, 175))
    person(cv, x + 34, gy - 15, 0.85, (30, 60, 110))
    person(cv, x + 44, gy - 15, 0.85, (110, 30, 30))
    cv.circle(x + 84, gy + 4, 5, (255, 80, 60))
    cv.circle(x + 84, gy + 4, 2.6, (255, 255, 255))


def scene_parade(cv, x, y, w, h):
    cv.grad_rect(x, y, w, h, (168, 204, 234), (240, 232, 204))
    gy = y + h - 18
    cv.grad_rect(x, gy, w, 18, (140, 140, 138), (112, 112, 110))
    box3d(cv, x + 6, gy - 30, 26, 30, 6, (120, 130, 150),
          ground=(140, 140, 138))
    box3d(cv, x + 142, gy - 38, 30, 38, 6, (104, 116, 140),
          ground=(140, 140, 138))
    cv.ellipse(x + 86, y + 26, 26, 18, (230, 120, 60))
    cv.ellipse(x + 86, y + 26, 10, 7, (255, 220, 160))
    cv.ellipse(x + 40, y + 18, 12, 9, (80, 140, 220))
    cv.ellipse(x + 132, y + 18, 12, 9, (220, 80, 90))
    cv.thick_line(x + 86, y + 44, x + 86, gy - 4, 1.0, (120, 100, 80))
    for px, py, c in ((30, 46, (220, 60, 60)), (60, 50, (60, 140, 220)),
                      (110, 50, (240, 200, 60)), (140, 46, (60, 180, 90)),
                      (90, 52, (200, 80, 160))):
        cv.circle(x + px, y + py, 1.8, c)
    for i, px in enumerate((24, 44, 64, 84, 104, 124, 144)):
        person(cv, x + px, gy - 1, 0.8, ((30, 60, 110), (110, 30, 30),
                                          (30, 110, 60))[i % 3])


def scene_peru(cv, x, y, w, h):
    cv.grad_rect(x, y, w, h, (172, 208, 232), (238, 230, 200))
    sun(cv, x + w - 16, y + 12, 7)
    cv.poly([(x, y + h - 24), (x + 46, y + h - 56), (x + 92, y + h - 24)],
            (96, 140, 88))
    cv.poly([(x + 70, y + h - 24), (x + 120, y + h - 62), (x + 172, y + h - 24)],
            (80, 122, 76))
    cv.poly([(x + 108, y + h - 62), (x + 120, y + h - 62),
             (x + 126, y + h - 52), (x + 114, y + h - 52)], (245, 245, 245))
    gy = y + h - 22
    cv.grad_rect(x, gy, w, 22, (110, 160, 90), (88, 132, 72))
    cv.ellipse(x + 86, y + 26, 16, 6, (200, 60, 50))
    cv.rect(x + 70, y + 22, 22, 8, (200, 60, 50))
    cv.rect(x + 92, y + 24, 16, 4, (120, 120, 126))
    cv.thick_line(x + 62, y + 20, x + 116, y + 20, 1.6, (80, 80, 86))
    cv.thick_line(x + 76, y + 32, x + 72, gy - 2, 1.2, (80, 80, 86))
    cv.thick_line(x + 96, y + 32, x + 100, gy - 2, 1.2, (80, 80, 86))
    tree(cv, x + 16, gy, 1.0)
    tree(cv, x + 30, gy, 0.8)
    tree(cv, x + 156, gy, 1.0)


SCENES = {1: scene_school, 2: scene_taipei, 3: scene_melbourne,
          4: scene_magway, 5: scene_kyiv, 6: scene_gaza, 7: scene_riyadh,
          8: scene_business, 9: scene_entebbe, 10: scene_falklands,
          11: scene_crete, 12: scene_parade, 13: scene_peru}

# --------------------------------------------------------------------- map
# Continent outlines as (lon, lat) polygons; projected with a mild vertical
# squash so the shapes stay recognisable. Each region a distinct soft color.
CONTINENTS = [
    ("N. AMERICA", (168, 205, 170), [
        (-168, 66), (-158, 58), (-140, 60), (-130, 54), (-125, 49),
        (-124, 42), (-120, 34), (-114, 29), (-108, 25), (-105, 20),
        (-97, 16), (-92, 15), (-86, 12), (-83, 9), (-79, 9), (-81, 13),
        (-84, 16), (-88, 21), (-90, 21), (-97, 26), (-93, 30), (-89, 30),
        (-84, 30), (-81, 26), (-76, 35), (-74, 40), (-70, 42), (-66, 45),
        (-60, 47), (-55, 47), (-60, 52), (-65, 58), (-68, 58), (-72, 62),
        (-78, 62), (-85, 66), (-92, 66), (-95, 69), (-110, 68), (-125, 70),
        (-140, 70), (-155, 71), (-165, 68)]),
    ("S. AMERICA", (244, 196, 140), [
        (-78, 7), (-72, 11), (-64, 11), (-60, 8), (-55, 6), (-52, 4),
        (-50, 0), (-44, -3), (-38, -5), (-35, -8), (-38, -15), (-40, -22),
        (-48, -28), (-52, -33), (-58, -38), (-62, -41), (-65, -45),
        (-68, -50), (-66, -55), (-70, -54), (-73, -50), (-73, -44),
        (-72, -37), (-70, -30), (-70, -22), (-75, -15), (-79, -8),
        (-81, -4), (-80, 0), (-79, 4)]),
    ("EUROPE", (186, 196, 238), [
        (-10, 36), (-9, 43), (-2, 48), (0, 50), (4, 52), (8, 57), (10, 59),
        (12, 64), (18, 69), (26, 71), (31, 70), (30, 66), (24, 60),
        (21, 56), (19, 54), (24, 58), (28, 60), (23, 60), (21, 57),
        (18, 56), (15, 55), (12, 54), (8, 54), (7, 50), (3, 47), (0, 44),
        (-1, 43), (-5, 36)]),
    ("UK", (186, 196, 238), [
        (-5, 50), (-3, 53), (-5, 56), (-3, 58), (-1, 57), (0, 53), (1, 51)]),
    ("AFRICA", (170, 214, 150), [
        (-6, 35), (-10, 31), (-15, 27), (-17, 21), (-17, 15), (-16, 12),
        (-13, 8), (-8, 5), (-4, 5), (2, 6), (6, 4), (9, 4), (9, 0),
        (12, -2), (13, -6), (12, -12), (13, -18), (12, -24), (14, -28),
        (18, -32), (20, -35), (26, -34), (30, -31), (33, -26), (36, -22),
        (40, -16), (40, -11), (42, -5), (46, -1), (51, 2), (51, 11),
        (48, 11), (44, 11), (42, 15), (40, 18), (38, 22), (35, 28),
        (32, 31), (25, 32), (19, 33), (11, 34), (10, 37), (5, 37), (-1, 35)]),
    ("ASIA", (244, 190, 188), [
        (28, 41), (30, 44), (33, 44), (36, 45), (40, 44), (42, 46),
        (44, 47), (48, 46), (52, 47), (55, 46), (58, 45), (62, 45),
        (65, 44), (68, 44), (70, 43), (73, 43), (76, 42), (80, 44),
        (83, 46), (87, 49), (90, 52), (95, 53), (100, 53), (105, 53),
        (110, 54), (115, 55), (120, 56), (125, 57), (130, 58), (135, 59),
        (140, 60), (145, 60), (150, 60), (155, 60), (158, 59), (160, 60),
        (162, 58), (160, 56), (158, 54), (156, 51), (155, 48), (152, 46),
        (150, 44), (148, 42), (146, 40), (144, 40), (142, 42), (140, 44),
        (138, 46), (136, 44), (134, 44), (132, 43), (130, 42), (128, 38),
        (126, 38), (124, 40), (122, 40), (120, 38), (118, 36), (116, 34),
        (114, 32), (112, 30), (110, 28), (108, 22), (106, 20), (104, 18),
        (102, 16), (100, 14), (98, 12), (96, 10), (94, 14), (92, 16),
        (90, 20), (88, 22), (86, 20), (84, 19), (82, 17), (80, 15),
        (78, 14), (76, 12), (75, 10), (73, 12), (72, 16), (70, 20),
        (68, 23), (66, 25), (64, 25), (61, 25), (58, 26), (59, 22),
        (55, 17), (48, 14), (43, 13), (39, 24), (42, 29), (48, 28),
        (50, 25), (54, 26), (57, 26), (56, 27), (54, 28), (52, 29),
        (50, 30), (48, 30), (44, 29), (40, 28), (36, 27), (35, 30),
        (33, 31), (30, 33), (27, 36), (23, 36), (22, 38), (26, 40)]),
    ("AUSTRALIA", (248, 226, 140), [
        (114, -22), (114, -30), (115, -33), (118, -35), (124, -33),
        (129, -32), (132, -32), (135, -35), (138, -35), (140, -38),
        (145, -38), (150, -37), (153, -32), (153, -27), (150, -23),
        (146, -19), (142, -15), (142, -11), (140, -17), (136, -15),
        (135, -12), (132, -11), (130, -13), (126, -14), (122, -17),
        (118, -20)]),
]

PINS = [  # (number, lon, lat, label)
    (1, 70.9, 34.9, "Asadabad"), (2, 121.6, 25.0, "Taipei"),
    (3, 145.0, -37.8, "Melbourne"), (4, 94.9, 20.1, "Magway"),
    (5, 30.5, 50.4, "Kyiv"), (6, 34.5, 31.5, "Gaza City"),
    (7, 46.7, 24.6, "Riyadh"), (8, -74.0, 40.7, "New York"),
    (9, 32.5, 0.05, "Entebbe"), (10, -58.0, -51.7, "Falklands"),
    (11, 25.0, 35.2, "Crete"), (12, -74.0, 40.7, "New York"),
    (13, -75.0, -10.0, "Peru"),
]


def draw_map(cv, x, y, w, h):
    cv.rect(x, y, w, h, (232, 238, 240))
    lat_top, lat_bot = 72.0, -55.0
    def proj(lon, lat):
        px = x + (lon + 180.0) / 360.0 * w
        py = y + (lat_top - lat) / (lat_top - lat_bot) * h
        return (px, py)
    for _name, color, pts in CONTINENTS:
        cv.poly([proj(lon, lat) for (lon, lat) in pts], color)
    for (num, lon, lat, _label) in PINS:
        px, py = proj(lon, lat)
        if num == 12:
            px += 13
            py -= 9
        if num == 8:
            px -= 4
            py += 3
        cv.circle(px, py, 6.2, (255, 255, 255))
        cv.circle(px, py, 5.2, (198, 32, 28))
        lab = str(num)
        tw = text_width(lab, 8, bold=True)
        draw_text(cv, px - tw / 2, py + 2.9, lab, 8, (255, 255, 255), bold=True)


# -------------------------------------------------------------------- data
NAVY = (24, 32, 64)
CREAM = (248, 244, 232)
INK = (26, 24, 22)
RED = (178, 34, 28)
GOLD = (198, 158, 60)

REGION_COLORS = {
    "EUROPE": (58, 96, 178), "MIDDLE EAST": (146, 96, 44),
    "LATIN AM.": (214, 116, 32), "N. AMERICA": (36, 130, 150),
    "E. ASIA": (128, 76, 164), "AFRICA": (46, 140, 84),
    "SE ASIA": (22, 150, 130), "OCEANIA": (42, 140, 190),
    "S. ASIA": (196, 64, 128), "WORLD": (110, 110, 118),
    "AMERICA": (36, 130, 150),
}
CHIPS = [("EUROPE", 9), ("MIDDLE EAST", 6), ("LATIN AM.", 6), ("N. AMERICA", 5),
         ("E. ASIA", 4), ("AFRICA", 4), ("SE ASIA", 3), ("OCEANIA", 3),
         ("S. ASIA", 2), ("WORLD", 2)]

UTC_ENTRIES = [
    "01:24 Houthi missile intercepted", "04:33 Kunar depot blast",
    "06:29 Drones hit Kyiv", "09:42 Myanmar strike reported",
    "11:30 Kerch bridge attacked", "13:30 Albanian lands in Mexico City",
]

HEROES = [
    dict(num=1, kicker="KUNAR · DISASTER",
         headline="Blast beside Afghan school kills 10 students",
         body="A mining-explosives depot beside a middle school in Asadabad blew up on Saturday",
         why="Officials blame depot carelessness", source="BBC · NPR",
         tag="REPORTED", badge="10 DEAD · 110 HURT"),
    dict(num=2, kicker="TAIPEI · ELECTION",
         headline="Taiwan opposition holds Taipei as ruling party gains",
         body="The KMT kept Taipei and New Taipei; the DPP nearly doubled its seats",
         why="The DPP nearly doubled its seats", source="THE GUARDIAN",
         tag="CONFIRMED", badge="KMT HOLDS TAIPEI"),
    dict(num=3, kicker="MELBOURNE · ELECTION",
         headline="Labor loses Victoria after 12 years",
         body="Coalition wins a majority; Premier Ben Carroll concedes and loses his seat",
         why="Coalition wins a majority", source="THE GUARDIAN",
         tag="CONFIRMED", badge="LABOR OUT · 12 YRS"),
]

MEDIUMS = [
    dict(num=4, kicker="MAGWAY · WAR",
         headline="Myanmar airstrike on school kills at least 30",
         body="Four 500-pound bombs hit a school and monastery",
         source="REUTERS", tag="REPORTED", badge="30+ DEAD"),
    dict(num=5, kicker="KYIV · WAR",
         headline="Russia says it downed 1,246 Ukrainian drones",
         body="Moscow claims a near-record night; nine killed, Kyiv hit",
         source="REUTERS", tag="CLAIM", badge="1,246 DOWNED — CLAIM"),
    dict(num=6, kicker="GAZA CITY · WAR",
         headline="Funerals for two MSF guards killed in Gaza strike",
         body="Mourners bury two watchmen; MSF says the clinic was marked",
         source="AP", tag="REPORTED", badge="MSF CLINIC HIT"),
    dict(num=7, kicker="RIYADH · WAR",
         headline="Saudi intercepts Houthi missile over Riyadh",
         body="A ballistic missile was also downed; strikes on Sanaa wounded 15",
         source="AP", tag="REPORTED", badge="MISSILE INTERCEPTED"),
    dict(num=8, kicker="NEW YORK · BUSINESS",
         headline="Black Friday online spend hits record $13.1bn",
         body="Adobe counts Friday's takings up 11.1%, beating its forecast",
         source="REUTERS", tag="CONFIRMED", badge="$13.1BN"),
    dict(num=9, kicker="ENTEBBE · HEALTH",
         headline="Uganda starts Africa's first mRNA Ebola trial",
         body="Moderna jab targets Bundibugyo Ebola; no licensed vaccine",
         source="AL JAZEERA", tag="OFFICIAL", badge="FIRST mRNA TRIAL"),
    dict(num=10, kicker="FALKLANDS · LAW",
         headline="Tribunal rejects Argentina bid to halt oil drilling",
         body="Voted 18–3 it has no say over sovereignty; Sea Lion cleared",
         source="REUTERS", tag="OFFICIAL", badge="TRIBUNAL 18–3"),
    dict(num=11, kicker="CRETE · MIGRATION",
         headline="Greece rescues about 1,000 off Crete in a day",
         body="Two boats retrieved and 41 rescued at Gavdos in dozen operations",
         source="REUTERS", tag="OFFICIAL", badge="~1,000 RESCUED"),
    dict(num=12, kicker="NEW YORK · CULTURE",
         headline="100th Macy's parade finally marches, two days late",
         body="Delayed by Thursday's storm, a first in 100 years, it marched",
         source="AP", tag="CONFIRMED", badge="100TH PARADE"),
    dict(num=13, kicker="PERU · DISASTER",
         headline="Peruvian military helicopter crash kills eight",
         body="It crashed on a rescue mission in a coca region; pilot survived",
         source="BBC", tag="REPORTED", badge="8 DEAD"),
]

# ALSO rows: (number, region key, display text incl. city, source)
ALSO = [
    (14, "AMERICA", "AMERICA · New York: US stocks leave 7,000,000 without power", "BBC"),
    (15, "AMERICA", "San Francisco: OpenAI countersues Apple over inside secrets", "BBC"),
    (16, "AMERICA", "Los Angeles: M5.0 quake strikes off Manhattan Beach", "USGS"),
    (17, "AMERICA", "Brasília: Lula picks banker Trabuco as finance minister", "La Nación"),
    (18, "AMERICA", "Caracas: Venezuela to repeal opposition ban law", "Al Jazeera"),
    (19, "AMERICA", "Mexico City: Albanian lands after Costa Rica banned him", "Reuters"),
    (20, "AMERICA", "Buenos Aires: Senate bans gambling ads in 72-vote law", "MercoPress"),
    (21, "EUROPE", "EUROPE · Paris: 44,500 march as protest turnout falls", "Reuters"),
    (22, "EUROPE", "Tirana: Students-led protest turns violent", "Reuters"),
    (23, "EUROPE", "Brussels: EU summit ends with no budget deal", "CNBC"),
    (24, "EUROPE", "London: Energy bills to rise 26% in January", "BBC"),
    (25, "EUROPE", "EUROPE · Paris: S&P cuts France outlook to negative", "Reuters"),
    (26, "EUROPE", "Madrid: Spain pauses on the eve of Sunday's vote", "Reuters"),
    (27, "MIDDLE EAST", "Jerusalem: Netanyahu offers Elgar's first term", "Reuters"),
    (28, "MIDDLE EAST", "Kuwait: Italy and Kuwait blame Iran for drone deaths", "ANSA"),
    (29, "MIDDLE EAST", "Baghdad: Iran urges Iraq to reject US interference", "Reuters"),
    (30, "MIDDLE EAST", "Doha: Russell takes Qatar Grand Prix pole", "Formula 1"),
    (31, "EUROPE", "Paris: Eight nations urge Palestine in elections", "Reuters"),
    (32, "AFRICA", "AFRICA · Lubango: Uganda to pull troops from E. DR Congo", "France 24"),
    (33, "AFRICA", "Bissau: Junta delays elections to 2028", "Africanews"),
    (34, "AFRICA", "Algiers: Algeria votes locally, 29.1% turnout", "APS"),
    (35, "S. ASIA", "Tiruvannamalai: Karthigai Deepam lit under count necklaces", "PTI"),
    (36, "SE ASIA", "Bangkok: Thailand to ban Myanmar mining chemicals", "Reuters"),
    (37, "SE ASIA", "Ream: Chinese radar spotted at Cambodian naval base", "SCMP"),
    (38, "E. ASIA", "E. ASIA · Shanghai: Composite jumps 3.73%, Hang Seng up 2.1%", "CNBC"),
    (39, "E. ASIA", "Tokyo: Births rise for first time in 11 years", "Japan Times"),
    (40, "E. ASIA", "Gwangju: South Korea breaks ground on major AI centre", "Yonhap"),
    (41, "OCEANIA", "Christchurch: Akash Deep five-for, NZ out for 356", "Sportsstar"),
    (42, "OCEANIA", "Canberra: Matildas beat Colombia 3–1 in Coffs's 150th", "ABC"),
    (43, "WORLD", "WORLD · Geneva: Gukesh–Sindarov Game 4 drawn, 2–2", "Sportsstar"),
    (44, "WORLD", "Davis Cup: Spain beat Britain, reach final", "AP"),
]

NUMBERS = [
    ("1,246", "drones downed overnight, Russia says"),
    ("$13.1bn", "Black Friday online spend hits record"),
    ("110", "hurt in the Kunar school blast"),
    ("~1,000", "rescued off Crete in a single day"),
    ("$91", "Brent crude"),
    ("12 yrs", "Labor rule in Victoria ends"),
]

DATE_CHECK = ("US strikes Pacific Anchor Fri 27 Nov · Kenya cult verdict Fri 27 Nov · "
              "Germany EU budget Fri 27 Nov · ICJ Rohingya ruling 21 Nov · "
              "$6.3bn crypto theft 29 Oct · Norse Atlantic filing Fri 27 Nov · "
              "Mercury sunk off FL by a storm in Nov · Niger attack Fri 21 Nov")

STILL_TO_COME = ("STILL TO COME (UTC): Spain votes Sun 29 Nov · "
                 "Estonia closes Russia crossings 1 Dec · "
                 "Thailand mining-chemical ban 30 Nov")

# ------------------------------------------------------------------- layout
def tag_box(cv, x, y, text, fill, fg=(255, 255, 255)):
    size = 10.5
    w = text_width(text, size, bold=True) + 10
    cv.rect(x, y, w, 13, fill)
    draw_text(cv, x + 5, y + 10.2, text, size, fg, bold=True)
    return w


def badge_chip(cv, x, y, text, fill=(20, 20, 20)):
    size = 10
    w = text_width(text, size, bold=True) + 10
    cv.rect(x, y, w, 13, fill)
    draw_text(cv, x + 5, y + 10, text, size, (255, 255, 255), bold=True)
    return w


def num_disc(cv, x, y, num, color=RED):
    cv.circle(x + 8, y + 8, 8, (255, 255, 255))
    cv.circle(x + 8, y + 8, 7, color)
    lab = str(num)
    tw = text_width(lab, 10, bold=True)
    draw_text(cv, x + 8 - tw / 2, y + 11.6, lab, 10, (255, 255, 255), bold=True)


def draw_hero(cv, x, y, w, h, st):
    cv.rect(x, y, w, h, (255, 255, 255))
    cv.rect(x, y, w, h, (255, 255, 255))
    cv.rect(x, y, w, 1.2, (60, 60, 60))
    cv.rect(x, y + h - 1.2, w, 1.2, (60, 60, 60))
    cv.rect(x, y, 1.2, h, (60, 60, 60))
    cv.rect(x + w - 1.2, y, 1.2, h, (60, 60, 60))
    img_h = 86
    SCENES[st["num"]](cv, x + 4, y + 4, w - 8, img_h)
    num_disc(cv, x + 6, y + 6, st["num"])
    bw = text_width(st["badge"], 10, bold=True) + 10
    cv.rect(x + w - 8 - bw, y + 6, bw, 13, (20, 20, 20))
    draw_text(cv, x + w - 8 - bw + 5, y + 16, st["badge"], 10,
              (255, 255, 255), bold=True)
    tx = x + 6
    draw_text(cv, tx, y + img_h + 15, st["kicker"], 11.5, RED, bold=True)
    hl = wrap_text(st["headline"], w - 12, 15.5, bold=True, max_lines=2)
    draw_lines(cv, tx, y + img_h + 19, hl, 15.5, INK, bold=True, leading=17)
    by = y + img_h + 19 + len(hl) * 17 + 3
    bl = wrap_text(st["body"], w - 12, 12, max_lines=2)
    draw_lines(cv, tx, by, bl, 12, (50, 48, 44), leading=13.5)
    wy = by + len(bl) * 13.5 + 2
    wl = wrap_text("WHY IT MATTERS: " + st["why"], w - 12, 11.5, max_lines=2)
    draw_lines(cv, tx, wy, wl, 11.5, (90, 40, 36), leading=12.5)
    sy = y + h - 16
    draw_text(cv, tx, sy + 10, st["source"], 10.5, (80, 78, 72), bold=True)
    tw = text_width(st["tag"], 10.5, bold=True) + 10
    tag_box(cv, x + w - 6 - tw, sy - 1, st["tag"],
            (30, 110, 60) if st["tag"] == "CONFIRMED" else
            (150, 90, 20) if st["tag"] == "CLAIM" else
            (140, 40, 36) if st["tag"] == "REPORTED" else (30, 70, 130))


def draw_medium(cv, x, y, w, h, st):
    cv.rect(x, y, w, h, (255, 255, 255))
    cv.rect(x, y, w, 1, (70, 70, 70))
    cv.rect(x, y + h - 1, w, 1, (70, 70, 70))
    cv.rect(x, y, 1, h, (70, 70, 70))
    cv.rect(x + w - 1, y, 1, h, (70, 70, 70))
    img_h = 48
    SCENES[st["num"]](cv, x + 3, y + 3, w - 6, img_h)
    num_disc(cv, x + 4, y + 4, st["num"])
    bw = text_width(st["badge"], 9.5, bold=True) + 9
    cv.rect(x + w - 3 - bw, y + 4, bw, 12, (20, 20, 20))
    draw_text(cv, x + w - 3 - bw + 4.5, y + 12.6, st["badge"], 9.5,
              (255, 255, 255), bold=True)
    tx = x + 5
    draw_text(cv, tx, y + img_h + 13, st["kicker"], 10.5, RED, bold=True)
    hl = wrap_text(st["headline"], w - 10, 13, bold=True, max_lines=2)
    draw_lines(cv, tx, y + img_h + 16, hl, 13, INK, bold=True, leading=14.5)
    by = y + img_h + 16 + len(hl) * 14.5 + 2
    bl = wrap_text(st["body"], w - 10, 11, max_lines=2)
    draw_lines(cv, tx, by, bl, 11, (50, 48, 44), leading=12)
    sy = y + h - 13
    draw_text(cv, tx, sy + 9.5, st["source"], 10, (80, 78, 72), bold=True)
    tw = text_width(st["tag"], 10, bold=True) + 9
    tag_box(cv, x + w - 5 - tw, sy - 1, st["tag"],
            (30, 110, 60) if st["tag"] == "CONFIRMED" else
            (150, 90, 20) if st["tag"] == "CLAIM" else
            (140, 40, 36) if st["tag"] == "REPORTED" else (30, 70, 130))


def also_row_text(num, text, source):
    return "%s (%s)" % (text, source)


def fit_also_row(text, max_w):
    """Full wording at 12.5px; fall back to 12px; then drop a trailing
    clause (never abbreviate, never clip). Returns (text, size)."""
    if text_width(text, 12.5) <= max_w:
        return text, 12.5
    if text_width(text, 12.0) <= max_w:
        return text, 12.0
    words = text.split(" ")
    while len(words) > 4 and text_width(" ".join(words), 12.0) > max_w:
        words.pop()
    return " ".join(words), 12.0


def draw_also(cv, x, y, w, rows, row_h=12.5):
    for i, (num, region, text, source) in enumerate(rows):
        ry = y + i * row_h
        col = REGION_COLORS[region]
        tint = mix(col, (255, 255, 255), 0.86)
        cv.rect(x, ry, w, row_h, tint)
        cv.rect(x, ry, 4, row_h, col)
        cv.rect(x + 5, ry + 1, 17, row_h - 2, col)
        lab = str(num)
        tw = text_width(lab, 10, bold=True)
        draw_text(cv, x + 5 + 8.5 - tw / 2, ry + row_h - 3.2, lab, 10,
                  (255, 255, 255), bold=True)
        full = also_row_text(num, text, source)
        fitted, size = fit_also_row(full, w - 30)
        draw_text(cv, x + 26, ry + row_h - 2.6, fitted, size, INK)


def draw_numbers(cv, x, y, w, h):
    cv.rect(x, y, w, h, NAVY)
    draw_text(cv, x + 10, y + 17, "THE DAY IN NUMBERS", 13, GOLD, bold=True)
    cv.hline(x + 10, y + 22, w - 20, GOLD, 1.2)
    yy = y + 26
    for big, lab in NUMBERS:
        draw_text(cv, x + 10, yy + 15, big, 17, (255, 255, 255), bold=True)
        lab_lines = wrap_text(lab, w - 20, 10.5, max_lines=2)
        ly = yy + 17
        for ln in lab_lines:
            draw_text(cv, x + 10, ly + 8.5, ln, 10.5, (205, 210, 225))
            ly += 11.5
        yy += 31
    return yy


def build():
    cv = Canvas(CREAM)
    # ---- top bar: the FULL line, auto-fit, nothing cut off
    top_line = ("THE WORLD IN ONE DAY · 44 STORIES · 10 REGIONS · "
                "13 DRAWN SCENES · 18 SOURCES — EVERY ONE FROM "
                "SATURDAY 28 NOVEMBER 2026")
    cv.rect(0, 0, W, 16, NAVY)
    ts = fit_size(top_line, W - 16, 13, 12, bold=True)
    draw_text(cv, W / 2, 12.4, top_line, ts, (255, 255, 255), bold=True,
              align="center")
    # ---- masthead
    draw_text(cv, W / 2, 74, "Saturday 28 November 2026", 58, INK, bold=True,
              align="center")
    draw_text(cv, W / 2, 96,
              "A blast beside an Afghan school kills 10 · Taiwan and "
              "Victoria vote · Black Friday takings hit a record $13.1bn",
              15, RED, bold=True, align="center")
    # ---- region chips: ALL TEN ON ONE LINE, auto-fit
    chip_y, chip_h = 100, 20
    total = sum(text_width("%s %d" % c, 12, bold=True) + 16 for c in CHIPS)
    total += 9 * 5
    cs = 12.0
    pad = 10.0
    while total > W - 20 and cs > 10.5:
        cs -= 0.5
        total = sum(text_width("%s %d" % c, cs, bold=True) + 2 * pad
                    for c in CHIPS) + 9 * 5
    cx = (W - total) / 2
    for name, n in CHIPS:
        lab = "%s %d" % (name, n)
        cw = text_width(lab, cs, bold=True) + 2 * pad
        cv.rect(cx, chip_y, cw, chip_h, REGION_COLORS[name])
        draw_text(cv, cx + pad, chip_y + chip_h - 5.6, lab, cs,
                  (255, 255, 255), bold=True)
        cx += cw + 5
    # ---- UTC strip: SIX ENTRIES ON ONE LINE, auto-fit
    utc = "SATURDAY IN UTC · " + " · ".join(UTC_ENTRIES)
    cv.rect(0, 122, W, 17, NAVY)
    us = fit_size(utc, W - 16, 12.5, 10.5)
    draw_text(cv, W / 2, 134.6, utc, us, (255, 255, 255), align="center")
    # ---- heroes + numbers sidebar
    hy, hh = 141, 214
    hw, gap = 250, 8
    for i, st in enumerate(HEROES):
        draw_hero(cv, 10 + i * (hw + gap), hy, hw, hh, st)
    sx = 10 + 3 * (hw + gap)
    draw_numbers(cv, sx, hy, W - 10 - sx, hh)
    # ---- mediums: two rows of five
    mw = (W - 20 - 4 * 6) / 5
    for r in range(2):
        for c in range(5):
            st = MEDIUMS[r * 5 + c]
            draw_medium(cv, 10 + c * (mw + 6), 358 + r * 130, mw, 127, st)
    # ---- ALSO header + two columns, 16 / 15
    ay = 618
    draw_text(cv, 10, ay + 12, "ALSO ON SATURDAY 28 NOVEMBER — 31 MORE STORIES, BY REGION",
              13, INK, bold=True)
    cv.hline(10, ay + 15, W - 20, RED, 1.6)
    col_w = (W - 20 - 6) / 2
    draw_also(cv, 10, 636, col_w, ALSO[:16])
    draw_also(cv, 10 + col_w + 6, 636, col_w, ALSO[16:])
    # ---- still to come
    draw_text(cv, 10, 848, STILL_TO_COME, 12, INK, bold=True)
    # ---- bottom: map + date check + how sure
    by = 854
    bh = 160
    cv.rect(10, by, 620, bh, (255, 255, 255))
    cv.rect(10, by, 620, 1.2, (60, 60, 60))
    cv.rect(10, by + bh - 1.2, 620, 1.2, (60, 60, 60))
    cv.rect(10, by, 1.2, bh, (60, 60, 60))
    cv.rect(629, by, 1.2, bh, (60, 60, 60))
    draw_text(cv, 18, by + 13, "WHERE IT HAPPENED", 11.5, INK, bold=True)
    draw_text(cv, 630 - 12, by + 13, "pins = pictured stories", 10.5,
              (90, 88, 82), align="right")
    draw_map(cv, 18, by + 17, 604, 106)
    legend = ("1 Asadabad · 2 Taipei · 3 Melbourne · 4 Magway · 5 Kyiv · "
              "6 Gaza City · 7 Riyadh · 8 New York · 9 Entebbe · "
              "10 Falklands · 11 Crete · 12 New York · 13 Peru")
    ll = wrap_text(legend, 604, 11, max_lines=2)
    draw_lines(cv, 18, by + 126, ll, 11, (50, 48, 44), leading=12)
    rx = 636
    rw = W - 10 - rx
    cv.rect(rx, by, rw, 76, (255, 255, 255))
    cv.rect(rx, by, rw, 1.2, (60, 60, 60))
    cv.rect(rx, by + 75, rw, 1.2, (60, 60, 60))
    cv.rect(rx, by, 1.2, 76, (60, 60, 60))
    cv.rect(rx + rw - 1.2, by, 1.2, 76, (60, 60, 60))
    draw_text(cv, rx + 8, by + 13, "DATE CHECK — NOT ON THIS PAGE", 11.5,
              RED, bold=True)
    dl = wrap_text(DATE_CHECK, rw - 16, 11, max_lines=4)
    draw_lines(cv, rx + 8, by + 17, dl, 11, INK, leading=12.5)
    hy2 = by + 80
    hh2 = by + bh - hy2
    cv.rect(rx, hy2, rw, hh2, NAVY)
    draw_text(cv, rx + 8, hy2 + 13, "HOW SURE", 11.5, GOLD, bold=True)
    hs = ("OFFICIAL an authority's own word · CONFIRMED two or "
          "more sources · REPORTED one named outlet · CLAIM one side's "
          "word, unverified")
    hl = wrap_text(hs, rw - 16, 11, max_lines=3)
    draw_lines(cv, rx + 8, hy2 + 17, hl, 11, (225, 228, 235), leading=12.5)
    fy = hy2 + 17 + len(hl) * 12.5 + 2
    fl = wrap_text("Every story happened on or was first reported on "
                   "Saturday 28 November 2026 (UTC). Sources are drawn, "
                   "not printed.", rw - 16, 11, max_lines=2)
    draw_lines(cv, rx + 8, fy, fl, 11, GOLD, leading=12.5)
    return cv


def main():
    outdir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    os.makedirs(outdir, exist_ok=True)
    cv = build()
    path = os.path.join(outdir, "entry.png")
    size = write_png(path, W, H, downsample(cv.buf))
    print("wrote %s (%d bytes)" % (path, size))


if __name__ == "__main__":
    main()
