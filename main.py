#!/usr/bin/env python3
"""Sum up Saturday 28 November 2026 in one broadsheet image.

Pure standard library. Draws a 1024x1024 classic newspaper front page:
44 stories, 13 drawn scenes, a world map, all letterforms are vector
outlines authored in this file in a light high-contrast Didone serif for
the masthead and a Times-like bold / regular serif for the rest.
Writes /output/entry.png when /output exists, else ./entry.png.
Deterministic: same bytes on every run.
"""
import binascii
import math
import os
import struct
import sys
import zlib

W = 1024
H = 1024

# ---------------------------------------------------------------- framebuffer
FB = bytearray(W * H * 3)

PAPER = (247, 241, 222)
PAPER2 = (250, 245, 230)
INK = (28, 28, 28)
RED = (176, 30, 36)
RED_DK = (140, 22, 28)
NAVY = (28, 42, 74)
NAVY_LT = (44, 62, 104)
GOLD = (232, 182, 76)
CREAM_TXT = (247, 241, 222)
GREY = (107, 107, 107)
RULE = (60, 55, 48)


def fill_rect(x0, y0, x1, y1, c):
    x0 = max(0, int(x0))
    y0 = max(0, int(y0))
    x1 = min(W, int(x1))
    y1 = min(H, int(y1))
    if x1 <= x0 or y1 <= y0:
        return
    row = bytes(c) * (x1 - x0)
    ln = len(row)
    for y in range(y0, y1):
        b = (y * W + x0) * 3
        FB[b:b + ln] = row


def _poly_spans(pts):
    """Yield (y, x_left, x_right) integer spans for a polygon (y-down)."""
    n = len(pts)
    if n < 3:
        return
    ys = [p[1] for p in pts]
    ymin = int(math.floor(min(ys)))
    ymax = int(math.ceil(max(ys)))
    if ymax < 0 or ymin >= H:
        return
    ymin = max(0, ymin)
    ymax = min(H - 1, ymax)
    edges = []
    for i in range(n):
        x0, y0 = pts[i]
        x1, y1 = pts[(i + 1) % n]
        if y0 != y1:
            edges.append((x0, y0, x1, y1))
    if not edges:
        return
    for y in range(ymin, ymax + 1):
        yc = y + 0.5
        xs = []
        for x0, y0, x1, y1 in edges:
            if (y0 <= yc < y1) or (y1 <= yc < y0):
                xs.append(x0 + (yc - y0) * (x1 - x0) / (y1 - y0))
        if len(xs) < 2:
            continue
        xs.sort()
        for k in range(0, len(xs) - 1, 2):
            xa = int(math.ceil(xs[k]))
            xb = int(math.floor(xs[k + 1]))
            if xb < xa:
                continue
            if xa < 0:
                xa = 0
            if xb >= W:
                xb = W - 1
            if xb >= xa:
                yield y, xa, xb


def fill_poly(pts, c, grad=None):
    """Fill polygon with solid colour, or a vertical gradient.

    grad is (colour_top, colour_bottom, y_top, y_bottom).
    """
    for y, xa, xb in _poly_spans(pts):
        if grad is not None:
            t = (y - grad[2]) / max(1.0, grad[3] - grad[2])
            t = 0.0 if t < 0.0 else (1.0 if t > 1.0 else t)
            cc = tuple(int(grad[0][i] + (grad[1][i] - grad[0][i]) * t + 0.5)
                       for i in range(3))
        else:
            cc = c
        cnt = xb - xa + 1
        b = (y * W + xa) * 3
        FB[b:b + cnt * 3] = bytes(cc) * cnt


def vgrad_rect(x0, y0, x1, y1, c0, c1):
    h = max(1, int(y1) - int(y0))
    for y in range(int(y0), int(y1)):
        t = (y - y0) / float(h - 1) if h > 1 else 0.0
        c = tuple(int(c0[i] + (c1[i] - c0[i]) * t + 0.5) for i in range(3))
        fill_rect(x0, y, x1, y + 1, c)


def hline(x0, x1, y, c, t=1):
    fill_rect(x0, y, x1, y + t, c)


def vline(x, y0, y1, c, t=1):
    fill_rect(x, y0, x + t, y1, c)


def stroke_rect(x0, y0, x1, y1, c, t=1):
    fill_rect(x0, y0, x1, y0 + t, c)
    fill_rect(x0, y1 - t, x1, y1, c)
    fill_rect(x0, y0, x0 + t, y1, c)
    fill_rect(x1 - t, y0, x1, y1, c)


def ellipse_pts(cx, cy, rx, ry, a0=0.0, a1=360.0, n=28):
    pts = []
    for i in range(n + 1):
        a = math.radians(a0 + (a1 - a0) * i / n)
        pts.append((cx + rx * math.cos(a), cy + ry * math.sin(a)))
    return pts


def circle(cx, cy, r, c):
    fill_poly(ellipse_pts(cx, cy, r, r), c)


def ellipse(cx, cy, rx, ry, c):
    fill_poly(ellipse_pts(cx, cy, rx, ry), c)


def write_png(path, fb, w, h):
    raw = bytearray()
    stride = w * 3
    for y in range(h):
        raw.append(0)
        raw += fb[y * stride:(y + 1) * stride]
    comp = zlib.compress(bytes(raw), 6)

    def chunk(typ, data):
        out = struct.pack(">I", len(data)) + typ + data
        return out + struct.pack(">I", binascii.crc32(typ + data) & 0xFFFFFFFF)

    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", comp)
    png += chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(png)
    return len(png)

# ------------------------------------------------------------------- the font
# A clean classic newspaper serif, authored here as vector outlines on a
# 1000-unit em. Baseline y=0, y grows upward, cap height 700, x-height
# 470, descender -230. Three cuts of one family:
#   DIDONE -- light high-contrast display serif for the masthead:
#             thick verticals, hairline horizontals, hairline flat serifs,
#             normal width, generous spacing. Never bold, never condensed.
#   BOLD   -- Times-like bold for headlines: sturdy stems, bracketed
#             serifs, normal width, open counters.
#   REG    -- regular weight for decks, body and labels.
#
# A glyph is (outlines, counters, advance): outlines are filled, counters
# are knocked out of the glyph mask, so bowls keep open counters.


class Style(object):
    def __init__(self, name, sw, hw, sr, sh, rw):
        self.name = name
        self.sw = sw      # vertical stem width
        self.hw = hw      # hairline / horizontal stroke width
        self.sr = sr      # serif flare each side
        self.sh = sh      # serif height
        self.rw = rw      # curved-stroke weight (rings, bowls, arches):
                          # thinner than the stem, so counters stay open


DIDONE = Style("didone", 115, 30, 44, 20, 80)
BOLD = Style("bold", 145, 80, 55, 35, 105)
REG = Style("reg", 88, 55, 50, 32, 68)

CAP = 700
XH = 470
DESC = -230
SPACE_ADV = 250


def _R(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def _arc(cx, cy, rx, ry, a0, a1, n=26):
    pts = []
    for i in range(n + 1):
        a = math.radians(a0 + (a1 - a0) * i / n)
        pts.append((cx + rx * math.cos(a), cy + ry * math.sin(a)))
    return pts


def _band(cx, cy, rx, ry, t, a0, a1, n=26):
    """A thick curved stroke: annular sector from a0 to a1 degrees."""
    t = max(20, min(t, rx - 25, ry - 25))
    outer = _arc(cx, cy, rx, ry, a0, a1, n)
    inner = _arc(cx, cy, rx - t, ry - t, a1, a0, n)
    return outer + inner


def _ring(cx, cy, rx, ry, t):
    """Full ring: outer ellipse outline, inner ellipse counter."""
    t = max(20, min(t, rx - 25, ry - 25))
    return (_arc(cx, cy, rx, ry, 0, 360, 36),
            _arc(cx, cy, rx - t, ry - t, 0, 360, 36))


def _stem(x, w, y0, y1, P, top=True, bot=True):
    polys = [_R(x, y0, x + w, y1)]
    if top:
        polys.append([(x, y1 - P.sh), (x + w, y1 - P.sh),
                      (x + w + P.sr, y1), (x - P.sr, y1)])
    if bot:
        polys.append([(x - P.sr, y0), (x + w + P.sr, y0),
                      (x + w, y0 + P.sh), (x, y0 + P.sh)])
    return polys


def _diag(x0, y0, x1, y1, w):
    dx, dy = x1 - x0, y1 - y0
    ln = math.hypot(dx, dy) or 1.0
    nx, ny = -dy / ln * w / 2.0, dx / ln * w / 2.0
    return [(x0 + nx, y0 + ny), (x1 + nx, y1 + ny),
            (x1 - nx, y1 - ny), (x0 - nx, y0 - ny)]


def _bar(x0, x1, y, t):
    return [_R(x0, y, x1, y + t)]


def _half_bowl(x, cy, rx, ry, t, y0, y1):
    """Right half of a bowl against a stem at x: outline + counter."""
    t = max(20, min(t, rx - 25, ry - 25))
    out = [(x, y1)] + _arc(x, cy, rx, ry, 90, -90, 22) + [(x, y0)]
    cnt = [(x + t, y1 - t)] + _arc(x, cy, rx - t, ry - t, 90, -90, 22) \
        + [(x + t, y0 + t)]
    return out, cnt


def _glyph(ch, P):
    """Return (outlines, counters, advance) for ch in style P."""
    S = P.sw
    Hh = P.hw
    Rw = P.rw
    o = []
    c = []
    if ch == "A":
        o += [_diag(70, 0, 360, CAP, S), _diag(650, 0, 360, CAP, S)]
        o += _bar(185, 545, 235, Hh)
        o += [_R(28, 0, 112, P.sh), _R(608, 0, 692, P.sh)]
        return o, c, 720
    if ch == "B":
        o += _stem(70, S, 0, CAP, P)
        ob, cb = _half_bowl(70 + S, 480, 205, 220, Rw, 265, CAP)
        o.append(ob)
        c.append(cb)
        ob, cb = _half_bowl(70 + S, 235, 225, 235, Rw, 0, 265)
        o.append(ob)
        c.append(cb)
        return o, c, 660
    if ch == "C":
        o.append(_band(340, 350, 300, 350, Rw, 52, 308))
        return o, c, 660
    if ch == "D":
        o += _stem(70, S, 0, CAP, P)
        ob, cb = _half_bowl(70 + S, 350, 270, 350, Rw, 0, CAP)
        o.append(ob)
        c.append(cb)
        return o, c, 720
    if ch == "E":
        o += _stem(70, S, 0, CAP, P)
        o += _bar(70, 600, CAP - Hh, Hh)
        o += _bar(70, 520, 325, Hh)
        o += _bar(70, 620, 0, Hh)
        return o, c, 600
    if ch == "F":
        o += _stem(70, S, 0, CAP, P)
        o += _bar(70, 580, CAP - Hh, Hh)
        o += _bar(70, 500, 325, Hh)
        return o, c, 560
    if ch == "G":
        o.append(_band(360, 350, 300, 350, Rw, -48, 228))
        o += _bar(360, 640, 300, Hh)
        o += [_R(640 - S, 300, 640, 500)]
        return o, c, 720
    if ch == "H":
        o += _stem(70, S, 0, CAP, P)
        o += _stem(650 - S, S, 0, CAP, P)
        o += _bar(70, 650, 320, Hh)
        return o, c, 720
    if ch == "I":
        o += _stem(110, S, 0, CAP, P, top=False, bot=False)
        o += _bar(40, 260, CAP - Hh, Hh)
        o += _bar(40, 260, 0, Hh)
        return o, c, 300
    if ch == "J":
        o += _stem(330, S, 150, CAP, P, top=True, bot=False)
        o += _bar(240, 500, CAP - Hh, Hh)
        o.append(_band(240, 150, 150, 150, Rw, 180, 270))
        o += [_R(90, 60, 90 + S, 150)]
        return o, c, 520
    if ch == "K":
        o += _stem(70, S, 0, CAP, P)
        o.append(_diag(150, 360, 590, CAP, Hh))
        o.append(_diag(180, 330, 620, 0, S))
        return o, c, 660
    if ch == "L":
        o += _stem(70, S, 0, CAP, P)
        o += _bar(70, 600, 0, Hh)
        return o, c, 560
    if ch == "M":
        o += _stem(70, S, 0, CAP, P)
        o += _stem(760 - S, S, 0, CAP, P)
        o.append(_diag(70 + S, CAP, 415, 0, Hh))
        o.append(_diag(760 - S, CAP, 415, 0, Hh))
        return o, c, 830
    if ch == "N":
        o += _stem(70, S, 0, CAP, P)
        o += _stem(650 - S, S, 0, CAP, P)
        o.append(_diag(70 + S, CAP, 650 - S, 0, Hh))
        return o, c, 720
    if ch == "O":
        ob, cb = _ring(360, 350, 290, 350, Rw)
        o.append(ob)
        c.append(cb)
        return o, c, 720
    if ch == "P":
        o += _stem(70, S, 0, CAP, P)
        ob, cb = _half_bowl(70 + S, 480, 205, 220, Rw, 265, CAP)
        o.append(ob)
        c.append(cb)
        return o, c, 660
    if ch == "Q":
        ob, cb = _ring(350, 350, 280, 350, Rw)
        o.append(ob)
        c.append(cb)
        o.append(_diag(500, 200, 680, -30, Hh))
        return o, c, 720
    if ch == "R":
        o += _stem(70, S, 0, CAP, P)
        ob, cb = _half_bowl(70 + S, 480, 205, 220, Rw, 265, CAP)
        o.append(ob)
        c.append(cb)
        o.append(_diag(300, 300, 620, 0, S))
        return o, c, 660
    if ch == "S":
        o.append(_band(330, 490, 185, 210, Rw, 25, 235))
        o.append(_band(330, 210, 185, 210, Rw, 205, 415))
        return o, c, 600
    if ch == "T":
        o += _bar(30, 590, CAP - Hh, Hh)
        o += _stem(310 - S / 2, S, 0, CAP, P, top=False, bot=True)
        return o, c, 620
    if ch == "U":
        o += _stem(70, S, 150, CAP, P, top=True, bot=False)
        o += _stem(650 - S, S, 150, CAP, P, top=True, bot=False)
        o.append(_band(360, 150, 290, 150, Rw, 180, 360))
        return o, c, 720
    if ch == "V":
        o.append(_diag(70, CAP, 360, 0, S))
        o.append(_diag(650, CAP, 360, 0, S))
        return o, c, 660
    if ch == "W":
        o.append(_diag(60, CAP, 240, 0, S))
        o.append(_diag(240, 0, 470, CAP, S))
        o.append(_diag(470, CAP, 700, 0, S))
        o.append(_diag(700, 0, 880, CAP, S))
        return o, c, 940
    if ch == "X":
        o.append(_diag(70, CAP, 590, 0, S))
        o.append(_diag(590, CAP, 70, 0, S))
        return o, c, 660
    if ch == "Y":
        o.append(_diag(60, CAP, 300, 320, S))
        o.append(_diag(540, CAP, 300, 320, S))
        o += _stem(300 - S / 2, S, 0, 320, P, top=False, bot=True)
        return o, c, 600
    if ch == "Z":
        o += _bar(60, 600, CAP - Hh, Hh)
        o += _bar(60, 600, 0, Hh)
        o.append(_diag(590, CAP - Hh, 70, Hh, Hh))
        return o, c, 600
    return None


def _arch_pair(x_l, x_r, P):
    """A lowercase arch between two stems: outlines + counter.

    x_l is the left stem's right edge, x_r the right stem's left edge.
    Top of the arch is the x-height, feet at the baseline.
    """
    Rw = P.rw
    Hh = P.hw
    cx = (x_l + x_r) / 2.0
    rx = (x_r - x_l) / 2.0
    outs = [_band(cx, 235, rx, 235, Rw, 0, 90),
            _R(x_l, XH - Hh, cx, XH)]
    cnt = ([(x_l, 0), (x_l, XH - Hh), (cx, XH - Hh)]
           + _arc(cx, 235, max(15, rx - Rw), max(15, 235 - Rw), 90, 0, 14)
           + [(x_r, 235), (x_r, 0)])
    return outs, cnt


def _glyph_lower(ch, P):
    S = P.sw
    Hh = P.hw
    Rw = P.rw
    o = []
    c = []
    if ch == "a":
        ob, cb = _ring(230, 235, 170, 235, Rw)
        o.append(ob)
        c.append(cb)
        o += _stem(370, S, 0, XH, P, top=False, bot=True)
        o += _bar(200, 370 + S, XH - Hh, Hh)
        return o, c, 440
    if ch == "b":
        o += _stem(70, S, 0, CAP, P)
        ob, cb = _half_bowl(70 + S, 235, 180, 235, Rw, 0, XH)
        o.append(ob)
        c.append(cb)
        return o, c, 500
    if ch == "c":
        o.append(_band(230, 235, 180, 235, Rw, 50, 310))
        return o, c, 440
    if ch == "d":
        ob, cb = _ring(240, 235, 180, 235, Rw)
        o.append(ob)
        c.append(cb)
        o += _stem(380, S, 0, CAP, P)
        return o, c, 500
    if ch == "e":
        ob, cb = _ring(230, 235, 175, 235, Rw)
        o.append(ob)
        o += _bar(70, 400, 235, Hh)
        erx = max(25, 175 - Rw)
        ery = max(25, 235 - Rw)
        # upper eye, chord just above the bar so the bar survives
        c.append(_arc(230, 235, erx, ery, 30, 150, 18))
        # lower bowl, chord on the bar's bottom edge
        c.append(_arc(230, 235, erx, ery, 180, 360, 18))
        return o, c, 440
    if ch == "f":
        o += _stem(100, S, 0, CAP, P, top=False, bot=True)
        o.append(_band(190, 610, 110, 110, Rw, 0, 90))
        o += _bar(60, 330, XH - Hh, Hh)
        return o, c, 330
    if ch == "g":
        ob, cb = _ring(240, 235, 170, 235, Rw)
        o.append(ob)
        c.append(cb)
        o += _stem(380, S, DESC, XH, P, top=False, bot=False)
        ob, cb = _ring(250, -115, 140, 115, Rw)
        o.append(ob)
        c.append(cb)
        o += _bar(210, 380 + S, XH - Hh, Hh)
        return o, c, 500
    if ch == "h":
        o += _stem(70, S, 0, CAP, P)
        ao, ac = _arch_pair(70 + S, 330, P)
        o += ao
        c.append(ac)
        o += _stem(330, S, 0, XH, P, top=False, bot=True)
        return o, c, 500
    if ch == "i":
        o += _stem(110, S, 0, XH, P, top=False, bot=True)
        o.append(_arc(165, 590, 55, 55, 0, 360, 14))
        return o, c, 278
    if ch == "j":
        o += _stem(110, S, -120, XH, P, top=False, bot=False)
        o.append(_band(165, -120, 110, 110, Rw, 180, 270))
        o.append(_arc(165, 590, 55, 55, 0, 360, 14))
        return o, c, 278
    if ch == "k":
        o += _stem(70, S, 0, CAP, P)
        o.append(_diag(170, 280, 440, XH, Hh))
        o.append(_diag(200, 250, 460, 0, S))
        return o, c, 500
    if ch == "l":
        o += _stem(110, S, 0, CAP, P)
        return o, c, 278
    if ch == "m":
        o += _stem(70, S, 0, CAP, P)
        ao, ac = _arch_pair(70 + S, 330, P)
        o += ao
        c.append(ac)
        o += _stem(330, S, 0, XH, P, top=False, bot=True)
        ao, ac = _arch_pair(330 + S, 590, P)
        o += ao
        c.append(ac)
        o += _stem(590, S, 0, XH, P, top=False, bot=True)
        return o, c, 780
    if ch == "n":
        o += _stem(70, S, 0, CAP, P)
        ao, ac = _arch_pair(70 + S, 330, P)
        o += ao
        c.append(ac)
        o += _stem(330, S, 0, XH, P, top=False, bot=True)
        return o, c, 500
    if ch == "o":
        ob, cb = _ring(250, 235, 180, 235, Rw)
        o.append(ob)
        c.append(cb)
        return o, c, 500
    if ch == "p":
        o += _stem(70, S, DESC, XH, P, top=False, bot=False)
        ob, cb = _half_bowl(70 + S, 235, 180, 235, Rw, 0, XH)
        o.append(ob)
        c.append(cb)
        return o, c, 500
    if ch == "q":
        ob, cb = _ring(250, 235, 180, 235, Rw)
        o.append(ob)
        c.append(cb)
        o += _stem(380, S, DESC, XH, P, top=False, bot=False)
        return o, c, 500
    if ch == "r":
        o += _stem(70, S, 0, CAP, P)
        o.append(_band(210, 235, 150, 235, max(Rw, 78), 0, 90))
        o += _bar(70 + S, 210, XH - Hh, Hh)
        return o, c, 400
    if ch == "s":
        o.append(_band(200, 350, 140, 120, Rw, 25, 235))
        o.append(_band(200, 120, 140, 120, Rw, 205, 415))
        return o, c, 394
    if ch == "t":
        o += _stem(100, S, 0, 640, P, top=False, bot=False)
        o += _bar(40, 280, XH - Hh, Hh)
        o.append(_band(190, 0, 90, 90, Rw, 180, 270))
        return o, c, 278
    if ch == "u":
        o += _stem(70, S, 0, XH, P, top=True, bot=False)
        o += _stem(330, S, 0, XH, P, top=True, bot=False)
        o.append(_band(200, 235, 130, 235, Rw, 180, 360))
        cnt = ([(70 + S, XH), (330, XH), (330, 235)]
               + _arc(200, 235, max(15, 130 - Rw), max(15, 235 - Rw), 0, 180, 18)
               + [(70 + S, 235)])
        c.append(cnt)
        return o, c, 500
    if ch == "v":
        o.append(_diag(60, XH, 250, 0, S))
        o.append(_diag(440, XH, 250, 0, S))
        return o, c, 500
    if ch == "w":
        o.append(_diag(50, XH, 190, 0, S))
        o.append(_diag(190, 0, 360, XH, S))
        o.append(_diag(360, XH, 530, 0, S))
        o.append(_diag(530, 0, 670, XH, S))
        return o, c, 720
    if ch == "x":
        o.append(_diag(70, XH, 430, 0, S))
        o.append(_diag(430, XH, 70, 0, S))
        return o, c, 500
    if ch == "y":
        o.append(_diag(60, XH, 250, 120, S))
        o.append(_diag(440, XH, 250, 120, S))
        o.append(_diag(250, 120, 150, DESC, Hh))
        return o, c, 500
    if ch == "z":
        o += _bar(60, 440, XH - Hh, Hh)
        o += _bar(60, 440, 0, Hh)
        o.append(_diag(430, XH - Hh, 70, Hh, Hh))
        return o, c, 440
    if ch == "0":
        ob, cb = _ring(250, 350, 190, 350, Rw)
        o.append(ob)
        c.append(cb)
        return o, c, 500
    if ch == "1":
        o += _stem(270, S, 0, CAP, P, top=False, bot=False)
        o.append(_diag(270, CAP, 120, 560, Hh))
        o += _bar(140, 400, 0, Hh)
        return o, c, 500
    if ch == "2":
        o.append(_band(250, 480, 200, 220, Rw, 0, 180))
        o.append(_diag(450, 480, 80, 0, Hh))
        o += _bar(60, 450, 0, Hh)
        return o, c, 500
    if ch == "3":
        o.append(_band(250, 500, 170, 200, Rw, -90, 90))
        o.append(_band(250, 200, 190, 200, Rw, -90, 90))
        o += _bar(90, 250, CAP - Hh, Hh)
        return o, c, 500
    if ch == "4":
        o.append(_diag(360, CAP, 120, 120, Hh))
        o += _bar(60, 420, 120, Hh)
        o += _stem(330, S, 0, CAP, P, top=False, bot=False)
        return o, c, 500
    if ch == "5":
        o += _bar(80, 440, CAP - Hh, Hh)
        o += _stem(80, S, 430, CAP, P, top=False, bot=False)
        o.append(_band(260, 215, 185, 215, Rw, 180, 360))
        o += [_R(445 - S, 215, 445, 430)]
        return o, c, 500
    if ch == "6":
        ob, cb = _ring(250, 210, 190, 210, Rw)
        o.append(ob)
        c.append(cb)
        o.append(_band(250, 350, 190, 350, Rw, 90, 180))
        return o, c, 500
    if ch == "7":
        o += _bar(60, 440, CAP - Hh, Hh)
        o.append(_diag(440, CAP, 180, 0, Hh))
        return o, c, 500
    if ch == "8":
        # Two stacked bowls. The counters are clipped flat at the waist
        # (y=395 / y=305) so neither counter eats the other bowl's stroke.
        ob, cb = _ring(250, 490, 160, 210, Rw)
        o.append(ob)
        c.append(_arc(250, 490, max(25, 160 - Rw), 110, 300.2, 599.8, 24))
        ob, cb = _ring(250, 210, 190, 210, Rw)
        o.append(ob)
        c.append(_arc(250, 210, max(25, 190 - Rw), 110, 120.2, 419.8, 24))
        return o, c, 500
    if ch == "9":
        ob, cb = _ring(250, 490, 190, 210, Rw)
        o.append(ob)
        c.append(cb)
        o += _stem(380, S, 0, 490, P, top=False, bot=True)
        return o, c, 500
    if ch == ".":
        o.append(_arc(165, 55, 55, 55, 0, 360, 14))
        return o, c, 278
    if ch == ",":
        o.append(_arc(165, 55, 55, 55, 0, 360, 14))
        o.append(_diag(165, 55, 80, -140, Hh))
        return o, c, 278
    if ch == ":":
        o.append(_arc(165, 55, 55, 55, 0, 360, 14))
        o.append(_arc(165, 400, 55, 55, 0, 360, 14))
        return o, c, 278
    if ch == ";":
        o.append(_arc(165, 400, 55, 55, 0, 360, 14))
        o.append(_arc(165, 55, 55, 55, 0, 360, 14))
        o.append(_diag(165, 55, 80, -140, Hh))
        return o, c, 278
    if ch in ("'", "\u2019", "\u2018"):
        o.append([(180, CAP), (240, CAP), (220, 580), (260, 500),
                  (200, 500), (170, 590)])
        return o, c, 278
    if ch in ('"', "\u201c", "\u201d"):
        o.append([(120, CAP), (180, CAP), (160, 580), (200, 500),
                  (140, 500), (110, 590)])
        o.append([(300, CAP), (360, CAP), (340, 580), (380, 500),
                  (320, 500), (290, 590)])
        return o, c, 500
    if ch == "-":
        o += _bar(60, 360, 280, Hh)
        return o, c, 420
    if ch == "\u2013":
        o += _bar(40, 460, 280, Hh)
        return o, c, 500
    if ch == "\u2014":
        o += _bar(20, 580, 280, Hh)
        return o, c, 600
    if ch == "\u2022":
        o.append(_arc(250, 350, 110, 110, 0, 360, 18))
        return o, c, 500
    if ch == "\u00b7":
        o.append(_arc(250, 350, 70, 70, 0, 360, 12))
        return o, c, 300
    if ch == "(":
        o.append(_band(420, 350, 200, 380, Rw, 110, 250))
        return o, c, 333
    if ch == ")":
        o.append(_band(-80, 350, 200, 380, Rw, -70, 70))
        return o, c, 333
    if ch == "%":
        o.append(_arc(350, 520, 90, 90, 0, 360, 16))
        o.append(_arc(150, 180, 90, 90, 0, 360, 16))
        o.append(_diag(420, CAP, 80, 0, Hh))
        return o, c, 778
    if ch == "$":
        o.append(_band(250, 480, 160, 180, Rw, 25, 235))
        o.append(_band(250, 220, 160, 180, Rw, 205, 415))
        o += [_R(230, -40, 230 + Hh, 740)]
        return o, c, 556
    if ch == "/":
        o.append(_diag(350, CAP, 150, 0, Hh))
        return o, c, 500
    if ch == "!":
        o += _stem(210, S, 250, CAP, P, top=False, bot=False)
        o.append(_arc(265, 80, 60, 60, 0, 360, 14))
        return o, c, 333
    if ch == "?":
        o.append(_band(250, 520, 170, 180, Rw, -30, 240))
        o += _stem(230, S, 180, 330, P, top=False, bot=False)
        o.append(_arc(265, 80, 60, 60, 0, 360, 14))
        return o, c, 500
    return None


_glyph_upper = _glyph


def _glyph(ch, P):
    g = _glyph_upper(ch, P)
    if g is not None:
        return g
    g = _glyph_lower(ch, P)
    if g is not None:
        return g
    return ([], [], SPACE_ADV)

# ------------------------------------------------------------- text rendering
# Glyphs are rasterised into small grayscale masks at 3x supersampling,
# downsampled for anti-aliasing, cached per (char, style, size), then
# alpha-blended onto the page. Counters are knocked out of the mask, so
# bowls stay open on any background colour.
SS = 3


def _mask_fill(m, mw, mh, pts, val):
    n = len(pts)
    if n < 3:
        return
    ys = [p[1] for p in pts]
    ymin = int(math.floor(min(ys)))
    ymax = int(math.ceil(max(ys)))
    if ymax < 0 or ymin >= mh:
        return
    ymin = max(0, ymin)
    ymax = min(mh - 1, ymax)
    edges = []
    for i in range(n):
        x0, y0 = pts[i]
        x1, y1 = pts[(i + 1) % n]
        if y0 != y1:
            edges.append((x0, y0, x1, y1))
    if not edges:
        return
    for y in range(ymin, ymax + 1):
        yc = y + 0.5
        xs = []
        for x0, y0, x1, y1 in edges:
            if (y0 <= yc < y1) or (y1 <= yc < y0):
                xs.append(x0 + (yc - y0) * (x1 - x0) / (y1 - y0))
        if len(xs) < 2:
            continue
        xs.sort()
        for k in range(0, len(xs) - 1, 2):
            xa = int(math.ceil(xs[k]))
            xb = int(math.floor(xs[k + 1]))
            if xb < xa:
                continue
            if xa < 0:
                xa = 0
            if xb >= mw:
                xb = mw - 1
            if xb >= xa:
                b = y * mw + xa
                m[b:b + xb - xa + 1] = bytes([val]) * (xb - xa + 1)


def _raster_glyph(outlines, counters, scale):
    """Rasterise one glyph at 3x into a 1x mask.

    Returns (sparse, mw, mh, left, top): sparse is a list of
    (x, y, value) pixels; left/top are the offsets of mask pixel (0,0)
    from the glyph origin / baseline, in 1x pixels.
    """
    allpts = [p for poly in outlines for p in poly]
    allpts += [p for poly in counters for p in poly]
    if not allpts:
        return None
    minx = min(p[0] for p in allpts)
    maxx = max(p[0] for p in allpts)
    miny = min(p[1] for p in allpts)
    maxy = max(p[1] for p in allpts)
    pad = 1
    mw3 = int(math.ceil((maxx - minx) * scale)) + 2 * pad
    mh3 = int(math.ceil((maxy - miny) * scale)) + 2 * pad
    if mw3 <= 0 or mh3 <= 0:
        return None
    m = bytearray(mw3 * mh3)

    def xf(pts):
        return [((x - minx) * scale + pad, (maxy - y) * scale + pad)
                for (x, y) in pts]

    for poly in outlines:
        _mask_fill(m, mw3, mh3, xf(poly), 255)
    for poly in counters:
        _mask_fill(m, mw3, mh3, xf(poly), 0)
    mw = mw3 // SS
    mh = mh3 // SS
    if mw <= 0 or mh <= 0:
        return None
    half = (SS * SS) // 2
    sparse = []
    for yy in range(mh):
        for xx in range(mw):
            s = 0
            for dy in range(SS):
                base = (yy * SS + dy) * mw3 + xx * SS
                for dx in range(SS):
                    s += m[base + dx]
            v = (s + half) // (SS * SS)
            if v:
                sparse.append((xx, yy, v))
    left = minx * (scale / SS) - pad / float(SS)
    top = -maxy * (scale / SS) - pad / float(SS)
    return sparse, mw, mh, left, top


_GLYPH_CACHE = {}


def _sprite(ch, style, size):
    key = (ch, style.name, round(size, 1))
    spr = _GLYPH_CACHE.get(key)
    if spr is not None:
        return spr
    outlines, counters, adv = _glyph(ch, style)
    if not outlines and not counters:
        spr = (None, 0, 0, 0.0, 0.0, adv * size / 1000.0)
    else:
        scale = SS * size / 1000.0
        r = _raster_glyph(outlines, counters, scale)
        if r is None:
            spr = (None, 0, 0, 0.0, 0.0, adv * size / 1000.0)
        else:
            sparse, mw, mh, left, top = r
            spr = (sparse, mw, mh, left, top, adv * size / 1000.0)
    _GLYPH_CACHE[key] = spr
    return spr


def _char_adv(ch, style, size):
    if ch == " " or ch == "\u00a0":
        return SPACE_ADV * size / 1000.0
    return _sprite(ch, style, size)[5]


def measure(text, style, size, tracking=0.0):
    w = 0.0
    n = len(text)
    for i, ch in enumerate(text):
        w += _char_adv(ch, style, size)
        if tracking and i < n - 1:
            w += tracking
    return w


def draw_text(x, y_base, text, style, size, color, tracking=0.0):
    """Draw text with baseline at y_base (image coords, y down)."""
    pen = float(x)
    r, g, b = color
    n = len(text)
    for i, ch in enumerate(text):
        if ch == " " or ch == "\u00a0":
            pen += SPACE_ADV * size / 1000.0
        else:
            sparse, mw, mh, left, top, adv = _sprite(ch, style, size)
            if sparse:
                dx0 = int(round(pen + left))
                dy0 = int(round(y_base + top))
                for (xx, yy, v) in sparse:
                    dx = dx0 + xx
                    dy = dy0 + yy
                    if 0 <= dx < W and 0 <= dy < H:
                        j = (dy * W + dx) * 3
                        iv = 255 - v
                        FB[j] = (FB[j] * iv + r * v) // 255
                        FB[j + 1] = (FB[j + 1] * iv + g * v) // 255
                        FB[j + 2] = (FB[j + 2] * iv + b * v) // 255
            pen += adv
        if tracking and i < n - 1:
            pen += tracking
    return pen - x


def wrap_text(text, style, size, maxw, tracking=0.0):
    """Greedy word wrap. \\u00a0 joins words that must stay together."""
    words = text.split(" ")
    lines = []
    cur = ""
    for wd in words:
        trial = wd if not cur else cur + " " + wd
        if measure(trial, style, size, tracking) <= maxw or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = wd
    if cur:
        lines.append(cur)
    # safety: split any single over-wide word by characters
    fixed = []
    for ln in lines:
        if measure(ln, style, size, tracking) <= maxw:
            fixed.append(ln)
            continue
        part = ""
        for ch in ln:
            if part and measure(part + ch, style, size, tracking) > maxw:
                fixed.append(part)
                part = ch
            else:
                part += ch
        if part:
            fixed.append(part)
    return fixed


def draw_lines(x, y_top, lines, style, size, color, lh, tracking=0.0,
               align="left", width=None):
    """Draw wrapped lines; y_top is the top of the first line's cap box."""
    y = y_top
    for ln in lines:
        w = measure(ln, style, size, tracking)
        if align == "center" and width is not None:
            lx = x + (width - w) / 2.0
        elif align == "right" and width is not None:
            lx = x + width - w
        else:
            lx = x
        draw_text(lx, y + size * 0.70, ln, style, size, color, tracking)
        y += lh
    return y

# -------------------------------------------------------------------- content
REGION = {
    "EUROPE": (43, 94, 167),
    "MIDDLE EAST": (176, 48, 48),
    "LATIN AM.": (208, 122, 31),
    "N. AMERICA": (42, 127, 127),
    "E. ASIA": (122, 74, 158),
    "AFRICA": (63, 125, 58),
    "SE ASIA": (47, 143, 107),
    "OCEANIA": (90, 158, 196),
    "S. ASIA": (176, 74, 125),
    "WORLD": (107, 107, 107),
}


def tint(c, f=0.84):
    return tuple(int(c[i] + (PAPER[i] - c[i]) * f + 0.5) for i in range(3))


TOP_STRIP = ("THE WORLD IN ONE DAY \u2022 44 STORIES \u2022 10 REGIONS "
             "\u2022 13 DRAWN SCENES \u2022 18 SOURCES \u2014 EVERY ONE FROM "
             "SATURDAY 28 NOVEMBER 2026")
MASTHEAD = "Saturday 28 November 2026"
SUBHEAD = ("A blast beside an Afghan school kills 10 \u2022 Taiwan and "
           "Victoria vote \u2022 Black Friday takings hit a record $13.1bn")
CHIPS = [("EUROPE", 9), ("MIDDLE EAST", 6), ("LATIN AM.", 6),
         ("N. AMERICA", 5), ("E. ASIA", 4), ("AFRICA", 4), ("SE ASIA", 3),
         ("OCEANIA", 3), ("S. ASIA", 2), ("WORLD", 2)]
UTC_STRIP = ("SATURDAY IN UTC  01:24 Missile down \u2022 04:33 Kunar blast "
             "\u2022 06:29 Drones hit Kyiv \u2022 09:42 Myanmar strike "
             "\u2022 11:30 Bridge hit \u2022 13:20 Albanian landslides")

# heroes: (place, field, chip, headline, deck, why, source, scene)
HEROES = [
    ("KUNAR", "DISASTER", "10 DEAD \u00b7 110 HURT",
     "Blast beside Afghan school kills 10",
     "A mining-explosives depot beside a middle school in Asadabad blew "
     "up, killing 10 students.",
     "Officials blame depot carelessness.", "AFP", "kunar"),
    ("TAIPEI", "ELECTION", "KMT HOLDS TAIPEI",
     "Opposition holds Taipei",
     "The KMT kept Taipei and New Taipei, the DPP nearly doubled its seats.",
     "Opposition keeps the capital.", "REUTERS", "taipei"),
    ("MELBOURNE", "ELECTION", "LABOR OUT \u00b7 12 YRS",
     "Labor loses Victoria after 12 years",
     "Coalition wins a majority; Premier Ben Carroll concedes and loses "
     "his seat.",
     "Coalition majority ends Labor rule.", "GUARDIAN", "melbourne"),
]

# mediums: (num, place, field, chip, headline, deck, source, scene)
# NBSP (\u00a0) keeps "at least 30" on one line in panel 4.
MEDIUMS = [
    (4, "HAGWAY", "WAR", "30 DEAD",
     "Myanmar airstrike on school kills at\u00a0least\u00a030",
     "Four 500-pound bombs hit a school and monastery, the opposition said.",
     "REUTERS", "myanmar"),
    (5, "KYIV", "WAR", "1,246 CLAIMED",
     "Russia says it downed 1,246 Ukrainian drones",
     "Moscow claims a record night; Ukraine reports nine hurt in Kyiv.",
     "AP", "kyiv"),
    (6, "GAZA CITY", "WAR", "2 DEAD",
     "Funerals for two MSF guards killed",
     "Mourners bury two MSF guards; MSF says the site was marked.",
     "AP", "gaza"),
    (7, "RIYADH", "WAR", "MISSILE DOWNED",
     "Saudi intercepts Houthi missile over Riyadh",
     "A ballistic missile was also downed; strikes on Sanaa wounded 13.",
     "REUTERS", "riyadh"),
    (8, "NEW YORK", "BUSINESS", "$13.1BN",
     "Black Friday online spend hits record $13.1bn",
     "Adobe counts Friday\u2019s online takings up 11.7%, beating its forecast.",
     "REUTERS", "blackfriday"),
    (9, "ENTEBBE", "HEALTH", "FIRST mRNA TRIAL",
     "Uganda starts Africa\u2019s first mRNA Ebola trial",
     "Targeting Bundibugyo Ebola, which has no licensed vaccine.",
     "AL JAZEERA", "entebbe"),
    (10, "FALKLANDS", "LAW", "TRIBUNAL 18\u20133",
     "Tribunal rejects Argentina bid to halt oil drilling",
     "Voted 18\u20133, it has no say over sovereignty, clearing the Sea Lion field.",
     "OFFICIAL", "falklands"),
    (11, "CRETE", "MIGRATION", "1,000 RESCUED",
     "Greece rescues about 1,000 off Crete in a day",
     "Two boats retrieved and 41 rescued off Gavdos in a dozen operations.",
     "REUTERS", "crete"),
    (12, "NEW YORK", "CULTURE", "100TH PARADE",
     "100th Macy\u2019s parade marches two days late",
     "Delayed by Thursday\u2019s storm, it stepped off on Saturday.",
     "AP", "macys"),
    (13, "PERU", "DISASTER", "8 DEAD",
     "Peruvian helicopter crash kills eight",
     "It crashed on a rescue mission in a coca region; the pilot alone survived.",
     "BBC", "peru"),
]

NUMBERS = [
    ("1,246", "drones downed overnight"),
    ("$13.1bn", "Black Friday online spend"),
    ("110", "hurt in the Kunar school blast"),
    ("4,000", "rescued off Crete in a day"),
    ("$51", "Brent crude"),
    ("12 yrs", "Labor rule in Victoria ends"),
]

# also list: (num, region, city, text, source)
ALSO = [
    (14, "N. AMERICA", "New York", "Storm leaves 1.5 million in the dark",
     "Associated Press"),
    (15, "N. AMERICA", "San Francisco", "OpenAI countersues Apple over secrets",
     "Bloomberg"),
    (16, "N. AMERICA", "Los Angeles", "Magnitude 7.0 quake strikes off the coast",
     "Reuters"),
    (17, "LATIN AM.", "Brasilia", "Lula picks banker Trabuco as finance minister",
     "La Naci\u00f3n"),
    (18, "LATIN AM.", "Caracas", "Venezuela to repeal opposition ban law",
     "Al Jazeera"),
    (19, "LATIN AM.", "Buenos Aires", "Senate bans gambling ads in 12 to 2 vote",
     "MercoPress"),
    (20, "LATIN AM.", "Santiago", "Chile counts votes in a tight runoff",
     "Reuters"),
    (21, "EUROPE", "Paris", "44,500 march as protest turnout falls",
     "Reuters"),
    (22, "EUROPE", "Tirana", "Student-led protest turns violent",
     "Reuters"),
    (23, "EUROPE", "Brussels", "European Union summit ends with no budget deal",
     "CNBC"),
    (24, "EUROPE", "London", "Energy bills to rise 26 percent in January",
     "Reuters"),
    (25, "EUROPE", "Berlin", "Merz hails French outlook for the new year",
     "Reuters"),
    (26, "EUROPE", "Madrid", "Spain ceases oil imports from Russia",
     "Reuters"),
    (27, "EUROPE", "Rome", "Italy passes 2026 budget after a late vote",
     "Reuters"),
    (28, "MIDDLE EAST", "Jerusalem", "Netanyahu offers new Gaza ceasefire terms",
     "Reuters"),
    (29, "MIDDLE EAST", "Kuwait City", "Italy and Kuwait blame Iran for drone deaths",
     "ANSA"),
    (30, "MIDDLE EAST", "Baghdad", "Iran urges Iraq to reject foreign interference",
     "Reuters"),
    (31, "MIDDLE EAST", "Doha", "Russell takes Qatar Grand Prix pole",
     "Formula 1"),
    (32, "AFRICA", "Johannesburg", "Ramaphosa to pull troops from DR Congo",
     "France 24"),
    (33, "AFRICA", "Bissau", "Junta delays elections to 2026",
     "Africanews"),
    (34, "AFRICA", "Algiers", "Algeria votes locally, 29.1 percent turnout",
     "APS"),
    (35, "SE ASIA", "Bangkok", "Thailand to ban Myanmar mining chemicals",
     "Reuters"),
    (36, "SE ASIA", "Bangkok", "Chinese radar spotted in Cambodian naval base",
     "SCMP"),
    (37, "E. ASIA", "Shanghai", "Composite jumps 3.71 percent, Hang Seng up 2.1",
     "CNBC"),
    (38, "E. ASIA", "Tokyo", "Births rise for first time in 11 years",
     "Japan Times"),
    (39, "E. ASIA", "Gwangju", "South Korea breaks ground on major AI campus",
     "Yonhap"),
    (40, "OCEANIA", "Christchurch", "Beach rescues hit a record high",
     "Radio New Zealand"),
    (41, "OCEANIA", "Sydney", "Heatwave breaks November records",
     "ABC"),
    (42, "S. ASIA", "New Delhi", "Sensex closes at a record high",
     "Reuters"),
    (43, "WORLD", "Geneva", "Ukraine peace talks open round two",
     "Reuters"),
    (44, "WORLD", "Malaga", "Spain beat Britain to reach Davis Cup Final",
     "Reuters"),
]

STILL_TO_COME = ("Spain votes Sun 29 Nov \u2022 Estonia closes Russia "
                 "crossings 1 Dec \u2022 Thailand mining-chemical ban 30 Nov")

DATE_CHECK = [
    ("Pacific Archer strikes", "Fri 27 Nov"),
    ("$6.3bn crypto theft", "Fri 27 Nov"),
    ("Kenya cult verdict", "Fri 27 Nov"),
    ("Norse Atlantic filing", "Fri 27 Nov"),
    ("ICJ Rohingya ruling", "21 Nov"),
]

HOW_SURE = [
    ("OFFICIAL", "an authority\u2019s own word or count"),
    ("CONFIRMED", "two or more sources"),
    ("REPORTED", "one named outlet"),
    ("CLAIM", "one side\u2019s word, unverified"),
]

HOW_SURE_FOOT = ("Every story happened on, or was first reported on, "
                 "Saturday 28 November 2026.")

MAP_LEGEND = ("1 Asadabad - 2 Taipei - 3 Melbourne - 4 Hagway - 5 Kyiv - "
              "6 Gaza City - 7 Riyadh - 8 New York - 9 Entebbe - "
              "10 Falklands - 11 Crete - 12 New York - 13 Peru")

# --------------------------------------------------------------------- scenes
# Thirteen small vector scenes: gradient sky, ground, buildings and
# figures with cast shadows and a lit side, drawn from simple shapes.


def _win_grid(x0, y0, cols, rows, cw, ch, gx, gy, col, lit):
    for r in range(rows):
        for cc in range(cols):
            c = lit if (r * 7 + cc * 3) % 4 != 0 else col
            fill_rect(x0 + cc * (cw + gx), y0 + r * (ch + gy),
                      x0 + cc * (cw + gx) + cw, y0 + r * (ch + gy) + ch, c)


def _tree(x, y, s, trunk=(90, 60, 40)):
    fill_rect(x - s * 0.06, y - s * 0.45, x + s * 0.06, y, trunk)
    circle(x, y - s * 0.62, s * 0.34, (58, 122, 62))
    circle(x - s * 0.2, y - s * 0.45, s * 0.24, (74, 140, 74))
    circle(x + s * 0.2, y - s * 0.45, s * 0.24, (48, 108, 54))


def _person(x, y, s, col):
    circle(x, y - s * 0.82, s * 0.16, (222, 190, 160))
    fill_rect(x - s * 0.16, y - s * 0.66, x + s * 0.16, y, col)


def _blast(x, y, r, core=(255, 214, 90)):
    pts = []
    for i in range(16):
        a = math.radians(i * 22.5)
        rr = r if i % 2 == 0 else r * 0.45
        pts.append((x + rr * math.cos(a), y + rr * math.sin(a)))
    fill_poly(pts, (240, 120, 30))
    circle(x, y, r * 0.55, core)


def _smoke(x, y, r, col=(120, 116, 110)):
    circle(x - r * 0.5, y, r * 0.55, col)
    circle(x + r * 0.4, y - r * 0.2, r * 0.6, (140, 136, 130))
    circle(x, y - r * 0.55, r * 0.5, (105, 101, 96))


def _shadow(x, y, w, h=5, c=(70, 70, 70)):
    # a dark ground-tinted ellipse, drawn before the subject so it reads
    # as a cast shadow rather than a hard black shape
    ellipse(x, y, w / 2.0, h, c)


def scene_kunar(x, y, w, h):
    vgrad_rect(x, y, x + w, y + h * 0.62, (250, 214, 170), (244, 178, 128))
    fill_rect(x, y + h * 0.62, x + w, y + h, (126, 176, 96))
    _shadow(x + w * 0.30, y + h * 0.80, w * 0.42, 4, (88, 128, 66))
    fill_rect(x + w * 0.10, y + h * 0.34, x + w * 0.48, y + h * 0.78,
              (238, 226, 200))
    fill_poly([(x + w * 0.08, y + h * 0.36), (x + w * 0.29, y + h * 0.16),
               (x + w * 0.50, y + h * 0.36)], (178, 60, 44))
    _win_grid(x + w * 0.15, y + h * 0.44, 3, 2, w * 0.06, h * 0.07,
              w * 0.04, h * 0.05, (120, 110, 90), (255, 220, 130))
    _blast(x + w * 0.66, y + h * 0.42, h * 0.22)
    _smoke(x + w * 0.82, y + h * 0.30, h * 0.13)
    _tree(x + w * 0.88, y + h * 0.80, h * 0.30)
    _person(x + w * 0.58, y + h * 0.80, h * 0.22, (60, 60, 120))


def scene_taipei(x, y, w, h):
    vgrad_rect(x, y, x + w, y + h * 0.66, (168, 196, 222), (214, 226, 238))
    fill_rect(x, y + h * 0.66, x + w, y + h, (120, 120, 118))
    fill_rect(x + w * 0.06, y + h * 0.30, x + w * 0.22, y + h * 0.80,
              (96, 110, 140))
    fill_rect(x + w * 0.26, y + h * 0.44, x + w * 0.40, y + h * 0.80,
              (120, 134, 164))
    fill_poly([(x + w * 0.48, y + h * 0.80), (x + w * 0.48, y + h * 0.34),
               (x + w * 0.56, y + h * 0.10), (x + w * 0.64, y + h * 0.34),
               (x + w * 0.64, y + h * 0.80)], (70, 96, 130))
    _win_grid(x + w * 0.09, y + h * 0.36, 2, 4, w * 0.045, h * 0.05,
              w * 0.03, h * 0.04, (60, 70, 90), (255, 214, 120))
    _win_grid(x + w * 0.50, y + h * 0.40, 2, 3, w * 0.04, h * 0.05,
              w * 0.03, h * 0.04, (60, 70, 90), (255, 214, 120))
    fill_rect(x + w * 0.72, y + h * 0.52, x + w * 0.92, y + h * 0.80,
              (150, 160, 170))
    _tree(x + w * 0.84, y + h * 0.80, h * 0.26)


def scene_melbourne(x, y, w, h):
    vgrad_rect(x, y, x + w, y + h * 0.60, (190, 214, 236), (236, 232, 214))
    fill_rect(x, y + h * 0.60, x + w, y + h, (110, 168, 96))
    fill_rect(x + w * 0.12, y + h * 0.30, x + w * 0.88, y + h * 0.72,
              (238, 228, 196))
    fill_poly([(x + w * 0.10, y + h * 0.32), (x + w * 0.50, y + h * 0.12),
               (x + w * 0.90, y + h * 0.32)], (120, 90, 60))
    for i in range(6):
        cx = x + w * (0.18 + i * 0.118)
        fill_rect(cx, y + h * 0.40, cx + w * 0.035, y + h * 0.72,
                  (210, 198, 160))
    fill_rect(x + w * 0.46, y + h * 0.52, x + w * 0.54, y + h * 0.72,
              (90, 70, 50))
    _tree(x + w * 0.06, y + h * 0.78, h * 0.30)
    _tree(x + w * 0.94, y + h * 0.78, h * 0.30)
    fill_rect(x + w * 0.42, y + h * 0.06, x + w * 0.44, y + h * 0.30,
              (90, 60, 40))
    fill_rect(x + w * 0.44, y + h * 0.04, x + w * 0.62, y + h * 0.10,
              (30, 60, 140))


def scene_myanmar(x, y, w, h):
    vgrad_rect(x, y, x + w, y + h * 0.62, (244, 176, 110), (238, 140, 80))
    fill_rect(x, y + h * 0.62, x + w, y + h, (120, 172, 96))
    _shadow(x + w * 0.30, y + h * 0.80, w * 0.44, 4, (82, 124, 64))
    fill_rect(x + w * 0.10, y + h * 0.36, x + w * 0.46, y + h * 0.78,
              (232, 220, 192))
    fill_poly([(x + w * 0.08, y + h * 0.38), (x + w * 0.28, y + h * 0.20),
               (x + w * 0.48, y + h * 0.38)], (200, 150, 40))
    _win_grid(x + w * 0.15, y + h * 0.46, 3, 2, w * 0.06, h * 0.07,
              w * 0.04, h * 0.05, (120, 110, 90), (255, 220, 130))
    fill_rect(x + w * 0.56, y + h * 0.44, x + w * 0.78, y + h * 0.78,
              (214, 186, 120))
    fill_poly([(x + w * 0.54, y + h * 0.46), (x + w * 0.67, y + h * 0.30),
               (x + w * 0.80, y + h * 0.46)], (178, 120, 30))
    _blast(x + w * 0.66, y + h * 0.34, h * 0.18)
    _smoke(x + w * 0.84, y + h * 0.28, h * 0.12)
    _tree(x + w * 0.90, y + h * 0.80, h * 0.28)


def scene_kyiv(x, y, w, h):
    vgrad_rect(x, y, x + w, y + h, (16, 24, 54), (44, 58, 96))
    for (fx, fy) in ((0.12, 0.16), (0.30, 0.08), (0.52, 0.20), (0.72, 0.10),
                     (0.88, 0.24), (0.42, 0.30)):
        circle(x + w * fx, y + h * fy, 1.6, (240, 240, 220))
    circle(x + w * 0.82, y + h * 0.18, h * 0.10, (238, 230, 200))
    fill_rect(x + w * 0.08, y + h * 0.46, x + w * 0.24, y + h * 0.86,
              (24, 32, 62))
    fill_rect(x + w * 0.28, y + h * 0.34, x + w * 0.46, y + h * 0.86,
              (34, 44, 78))
    fill_rect(x + w * 0.52, y + h * 0.52, x + w * 0.66, y + h * 0.86,
              (24, 32, 62))
    fill_rect(x + w * 0.70, y + h * 0.40, x + w * 0.90, y + h * 0.86,
              (34, 44, 78))
    _win_grid(x + w * 0.11, y + h * 0.52, 2, 3, w * 0.04, h * 0.05,
              w * 0.03, h * 0.04, (20, 26, 48), (255, 214, 120))
    _win_grid(x + w * 0.31, y + h * 0.40, 2, 4, w * 0.045, h * 0.05,
              w * 0.03, h * 0.04, (20, 26, 48), (255, 214, 120))
    _blast(x + w * 0.58, y + h * 0.30, h * 0.16)
    for (fx, fy) in ((0.18, 0.28), (0.38, 0.20), (0.64, 0.36)):
        circle(x + w * fx, y + h * fy, 2.0, (255, 220, 140))


def scene_gaza(x, y, w, h):
    vgrad_rect(x, y, x + w, y + h * 0.60, (226, 224, 210), (206, 196, 176))
    fill_rect(x, y + h * 0.60, x + w, y + h, (176, 164, 138))
    fill_rect(x + w * 0.12, y + h * 0.30, x + w * 0.52, y + h * 0.76,
              (244, 242, 236))
    fill_rect(x + w * 0.30, y + h * 0.36, x + w * 0.34, y + h * 0.50,
              (200, 40, 40))
    fill_rect(x + w * 0.22, y + h * 0.42, x + w * 0.42, y + h * 0.46,
              (200, 40, 40))
    _win_grid(x + w * 0.16, y + h * 0.54, 3, 2, w * 0.05, h * 0.06,
              w * 0.035, h * 0.04, (120, 110, 90), (180, 170, 150))
    fill_poly([(x + w * 0.60, y + h * 0.76), (x + w * 0.66, y + h * 0.60),
               (x + w * 0.72, y + h * 0.76)], (150, 140, 120))
    fill_poly([(x + w * 0.74, y + h * 0.76), (x + w * 0.80, y + h * 0.66),
               (x + w * 0.86, y + h * 0.76)], (130, 120, 100))
    _person(x + w * 0.62, y + h * 0.82, h * 0.24, (50, 50, 56))
    _person(x + w * 0.72, y + h * 0.82, h * 0.24, (90, 80, 70))
    _person(x + w * 0.82, y + h * 0.82, h * 0.24, (50, 50, 56))
    _tree(x + w * 0.92, y + h * 0.78, h * 0.26)


def scene_riyadh(x, y, w, h):
    vgrad_rect(x, y, x + w, y + h * 0.66, (240, 190, 130), (214, 150, 96))
    fill_rect(x, y + h * 0.66, x + w, y + h, (196, 164, 110))
    fill_rect(x + w * 0.08, y + h * 0.40, x + w * 0.24, y + h * 0.82,
              (150, 140, 130))
    fill_poly([(x + w * 0.30, y + h * 0.82), (x + w * 0.30, y + h * 0.30),
               (x + w * 0.38, y + h * 0.12), (x + w * 0.46, y + h * 0.30),
               (x + w * 0.46, y + h * 0.82)], (120, 130, 150))
    fill_rect(x + w * 0.54, y + h * 0.50, x + w * 0.70, y + h * 0.82,
              (170, 150, 130))
    fill_rect(x + w * 0.76, y + h * 0.58, x + w * 0.92, y + h * 0.82,
              (140, 130, 120))
    _win_grid(x + w * 0.32, y + h * 0.40, 2, 4, w * 0.04, h * 0.05,
              w * 0.03, h * 0.04, (80, 88, 100), (255, 220, 140))
    fill_poly([(x + w * 0.60, y + h * 0.16), (x + w * 0.86, y + h * 0.34),
               (x + w * 0.84, y + h * 0.38), (x + w * 0.58, y + h * 0.20)],
              (240, 240, 230))
    _blast(x + w * 0.88, y + h * 0.38, h * 0.14)


def scene_blackfriday(x, y, w, h):
    vgrad_rect(x, y, x + w, y + h * 0.55, (70, 90, 150), (120, 140, 190))
    fill_rect(x, y + h * 0.55, x + w, y + h, (90, 80, 74))
    fill_rect(x + w * 0.08, y + h * 0.30, x + w * 0.92, y + h * 0.78,
              (240, 230, 210))
    fill_poly([(x + w * 0.08, y + h * 0.30), (x + w * 0.92, y + h * 0.30),
               (x + w * 0.86, y + h * 0.44), (x + w * 0.14, y + h * 0.44)],
              (176, 30, 36))
    fill_rect(x + w * 0.16, y + h * 0.50, x + w * 0.40, y + h * 0.78,
              (90, 110, 150))
    fill_rect(x + w * 0.48, y + h * 0.50, x + w * 0.60, y + h * 0.78,
              (60, 80, 120))
    fill_rect(x + w * 0.66, y + h * 0.50, x + w * 0.84, y + h * 0.78,
              (120, 140, 180))
    fill_rect(x + w * 0.22, y + h * 0.56, x + w * 0.34, y + h * 0.70,
              (255, 220, 130))
    for (fx, fy, cc) in ((0.16, 0.14, (255, 210, 90)), (0.38, 0.10, (90, 200, 120)),
                         (0.60, 0.16, (240, 120, 120)), (0.82, 0.12, (120, 180, 240))):
        fill_rect(x + w * fx, y + h * fy, x + w * fx + 4, y + h * fy + 3, cc)


def scene_entebbe(x, y, w, h):
    vgrad_rect(x, y, x + w, y + h * 0.60, (190, 224, 200), (228, 238, 220))
    fill_rect(x, y + h * 0.60, x + w, y + h, (110, 170, 100))
    fill_rect(x + w * 0.10, y + h * 0.32, x + w * 0.58, y + h * 0.78,
              (240, 240, 236))
    fill_rect(x + w * 0.30, y + h * 0.38, x + w * 0.34, y + h * 0.52,
              (40, 140, 80))
    fill_rect(x + w * 0.22, y + h * 0.44, x + w * 0.42, y + h * 0.48,
              (40, 140, 80))
    _win_grid(x + w * 0.14, y + h * 0.56, 3, 1, w * 0.06, h * 0.08,
              w * 0.04, h * 0.04, (120, 110, 90), (170, 220, 240))
    fill_rect(x + w * 0.64, y + h * 0.44, x + w * 0.70, y + h * 0.62,
              (200, 220, 240))
    fill_rect(x + w * 0.62, y + h * 0.38, x + w * 0.72, y + h * 0.44,
              (150, 170, 190))
    circle(x + w * 0.82, y + h * 0.30, h * 0.10, (255, 220, 120))
    _tree(x + w * 0.88, y + h * 0.78, h * 0.28)
    _person(x + w * 0.60, y + h * 0.82, h * 0.22, (240, 240, 236))


def scene_falklands(x, y, w, h):
    vgrad_rect(x, y, x + w, y + h * 0.55, (180, 210, 232), (224, 234, 244))
    fill_rect(x, y + h * 0.55, x + w, y + h, (70, 130, 170))
    fill_rect(x + w * 0.06, y + h * 0.62, x + w * 0.94, y + h * 0.66,
              (240, 240, 230))
    fill_rect(x + w * 0.30, y + h * 0.40, x + w * 0.70, y + h * 0.62,
              (200, 90, 50))
    fill_rect(x + w * 0.34, y + h * 0.30, x + w * 0.44, y + h * 0.40,
              (160, 70, 40))
    fill_rect(x + w * 0.58, y + h * 0.22, x + w * 0.62, y + h * 0.40,
              (120, 120, 120))
    fill_rect(x + w * 0.56, y + h * 0.16, x + w * 0.64, y + h * 0.22,
              (240, 80, 60))
    for i in range(5):
        fill_rect(x + w * (0.10 + i * 0.17), y + h * 0.72,
                  x + w * (0.22 + i * 0.17), y + h * 0.75,
                  (240, 245, 250))
    fill_rect(x + w * 0.12, y + h * 0.84, x + w * 0.30, y + h * 0.87,
              (240, 245, 250))


def scene_crete(x, y, w, h):
    vgrad_rect(x, y, x + w, y + h * 0.50, (150, 200, 235), (205, 228, 242))
    fill_rect(x, y + h * 0.50, x + w, y + h, (60, 140, 190))
    fill_rect(x + w * 0.06, y + h * 0.66, x + w * 0.30, y + h * 0.78,
              (190, 180, 140))
    fill_poly([(x + w * 0.30, y + h * 0.78), (x + w * 0.62, y + h * 0.78),
               (x + w * 0.56, y + h * 0.62), (x + w * 0.36, y + h * 0.62)],
              (240, 110, 40))
    fill_rect(x + w * 0.44, y + h * 0.46, x + w * 0.50, y + h * 0.62,
              (240, 240, 235))
    fill_rect(x + w * 0.42, y + h * 0.42, x + w * 0.52, y + h * 0.46,
              (240, 240, 235))
    circle(x + w * 0.80, y + h * 0.72, h * 0.10, (240, 90, 60))
    circle(x + w * 0.80, y + h * 0.72, h * 0.055, (240, 245, 250))
    for i in range(4):
        fill_rect(x + w * (0.08 + i * 0.22), y + h * 0.84,
                  x + w * (0.20 + i * 0.22), y + h * 0.87,
                  (220, 235, 245))
    circle(x + w * 0.84, y + h * 0.22, h * 0.09, (255, 224, 130))


def scene_macys(x, y, w, h):
    vgrad_rect(x, y, x + w, y + h * 0.62, (170, 200, 232), (226, 234, 242))
    fill_rect(x, y + h * 0.62, x + w, y + h, (110, 108, 104))
    fill_rect(x + w * 0.06, y + h * 0.34, x + w * 0.22, y + h * 0.80,
              (120, 130, 150))
    fill_rect(x + w * 0.76, y + h * 0.28, x + w * 0.94, y + h * 0.80,
              (140, 120, 110))
    _win_grid(x + w * 0.09, y + h * 0.40, 2, 4, w * 0.04, h * 0.05,
              w * 0.03, h * 0.04, (70, 78, 92), (255, 220, 130))
    ellipse(x + w * 0.50, y + h * 0.34, w * 0.20, h * 0.16, (214, 60, 50))
    ellipse(x + w * 0.44, y + h * 0.30, w * 0.05, h * 0.07, (214, 60, 50))
    ellipse(x + w * 0.56, y + h * 0.30, w * 0.05, h * 0.07, (214, 60, 50))
    circle(x + w * 0.46, y + h * 0.32, 2.0, (255, 255, 255))
    circle(x + w * 0.54, y + h * 0.32, 2.0, (255, 255, 255))
    for (fx, fy, cc) in ((0.30, 0.20, (255, 210, 90)), (0.66, 0.16, (90, 200, 120)),
                         (0.72, 0.44, (240, 120, 120)), (0.28, 0.48, (120, 180, 240))):
        fill_rect(x + w * fx, y + h * fy, x + w * fx + 4, y + h * fy + 3, cc)
    _person(x + w * 0.36, y + h * 0.84, h * 0.20, (40, 60, 120))
    _person(x + w * 0.46, y + h * 0.84, h * 0.20, (120, 40, 40))
    _person(x + w * 0.56, y + h * 0.84, h * 0.20, (40, 100, 60))
    _person(x + w * 0.66, y + h * 0.84, h * 0.20, (40, 60, 120))


def scene_peru(x, y, w, h):
    vgrad_rect(x, y, x + w, y + h * 0.55, (180, 210, 235), (232, 236, 240))
    fill_poly([(x, y + h * 0.80), (x + w * 0.30, y + h * 0.22),
               (x + w * 0.58, y + h * 0.80)], (110, 140, 90))
    fill_poly([(x + w * 0.40, y + h * 0.80), (x + w * 0.72, y + h * 0.30),
               (x + w, y + h * 0.80)], (90, 120, 76))
    fill_poly([(x + w * 0.24, y + h * 0.34), (x + w * 0.30, y + h * 0.22),
               (x + w * 0.36, y + h * 0.34)], (245, 245, 240))
    fill_poly([(x + w * 0.66, y + h * 0.40), (x + w * 0.72, y + h * 0.30),
               (x + w * 0.78, y + h * 0.40)], (245, 245, 240))
    fill_rect(x, y + h * 0.80, x + w, y + h, (96, 130, 84))
    fill_rect(x + w * 0.36, y + h * 0.52, x + w * 0.60, y + h * 0.62,
              (200, 60, 50))
    fill_rect(x + w * 0.60, y + h * 0.54, x + w * 0.66, y + h * 0.60,
              (200, 60, 50))
    fill_rect(x + w * 0.20, y + h * 0.50, x + w * 0.78, y + h * 0.53,
              (120, 120, 120))
    circle(x + w * 0.48, y + h * 0.50, 2.5, (60, 60, 60))
    _blast(x + w * 0.48, y + h * 0.68, h * 0.10, core=(255, 230, 140))
    _tree(x + w * 0.12, y + h * 0.86, h * 0.24)
    _tree(x + w * 0.88, y + h * 0.86, h * 0.24)


SCENES = {
    "kunar": scene_kunar, "taipei": scene_taipei,
    "melbourne": scene_melbourne, "myanmar": scene_myanmar,
    "kyiv": scene_kyiv, "gaza": scene_gaza, "riyadh": scene_riyadh,
    "blackfriday": scene_blackfriday, "entebbe": scene_entebbe,
    "falklands": scene_falklands, "crete": scene_crete,
    "macys": scene_macys, "peru": scene_peru,
}

# ------------------------------------------------------------------ map
# Coarse equirectangular continents (lon, lat), regions in distinct soft
# colours on a blue ocean, 13 numbered red pins on land.


def _lonlat(x0, y0, x1, y1, lon, lat):
    px = x0 + (lon + 168.0) / 360.0 * (x1 - x0)
    py = y0 + (78.0 - lat) / 134.0 * (y1 - y0)
    return (px, py)


CONTINENTS = [
    ([(-168, 66), (-150, 70), (-135, 70), (-125, 71), (-115, 73), (-100, 73),
      (-95, 80), (-85, 70), (-80, 73), (-70, 62), (-75, 45), (-80, 32),
      (-84, 30), (-97, 26), (-105, 20), (-95, 16), (-87, 13), (-92, 15),
      (-100, 18), (-110, 24), (-125, 40), (-125, 49), (-140, 60),
      (-155, 58)], (207, 224, 174)),
    ([(-55, 60), (-45, 60), (-30, 68), (-20, 70), (-30, 76), (-55, 76),
      (-60, 70)], (220, 228, 200)),
    ([(-80, 10), (-75, 5), (-80, -5), (-85, -15), (-75, -20), (-70, -30),
      (-65, -40), (-70, -52), (-65, -55), (-55, -35), (-48, -28),
      (-40, -20), (-35, -8), (-40, -3), (-50, 0), (-60, 5), (-70, 10)],
     (238, 217, 164)),
    ([(-10, 36), (-10, 43), (-2, 48), (0, 51), (5, 53), (8, 57), (10, 59),
      (18, 56), (21, 55), (28, 59), (30, 70), (40, 68), (45, 68), (40, 60),
      (35, 55), (30, 46), (28, 41), (23, 36), (19, 40), (12, 44), (8, 44),
      (3, 43), (-2, 37), (-9, 37)], (232, 198, 214)),
    ([(-6, 35), (-10, 31), (-15, 27), (-17, 15), (-12, 8), (-8, 5), (0, 6),
      (9, 4), (13, -2), (12, -10), (13, -18), (18, -28), (20, -35),
      (28, -33), (32, -29), (36, -22), (40, -15), (42, -10), (46, -2),
      (51, 2), (51, 11), (44, 11), (40, 15), (38, 20), (35, 28), (33, 31),
      (25, 32), (19, 30), (11, 34), (10, 37)], (244, 226, 158)),
    ([(30, 70), (45, 68), (60, 69), (70, 72), (80, 73), (90, 75), (110, 77),
      (130, 72), (150, 70), (170, 66), (178, 65), (170, 60), (162, 58),
      (158, 52), (150, 45), (142, 40), (140, 35), (135, 33), (130, 30),
      (127, 35), (122, 38), (120, 32), (115, 23), (110, 20), (105, 10),
      (100, 8), (98, 15), (95, 20), (90, 22), (85, 20), (80, 15), (76, 10),
      (72, 20), (66, 25), (60, 25), (55, 26), (52, 28), (48, 30), (44, 29),
      (40, 31), (36, 36), (33, 31), (30, 36), (28, 41), (30, 46), (35, 55),
      (40, 60)], (207, 227, 192)),
    ([(114, -22), (114, -30), (115, -35), (120, -34), (124, -33), (129, -32),
      (132, -32), (135, -35), (138, -35), (140, -38), (145, -38), (150, -37),
      (153, -32), (153, -27), (150, -23), (146, -19), (142, -15), (142, -11),
      (137, -12), (135, -15), (132, -12), (130, -13), (126, -14), (122, -17),
      (118, -20)], (227, 211, 168)),
    ([(-5, 50), (-3, 53), (-5, 56), (-2, 58), (0, 53), (1, 51)],
     (232, 198, 214)),
    ([(130, 31), (132, 33), (135, 34), (138, 35), (140, 38), (141, 41),
      (142, 44), (140, 40), (137, 37), (133, 34)], (207, 227, 192)),
    ([(167, -45), (170, -42), (174, -39), (176, -38), (174, -41), (170, -44)],
     (227, 211, 168)),
]

# (number, lon, lat) -- 13 pictured stories. Pin 12 is offset a touch from
# pin 8 so both New York pins stay visible.
PINS = [
    (1, 71, 34.5), (2, 121, 25), (3, 145, -37.8), (4, 95.5, 20.5),
    (5, 30.5, 50.4), (6, 34.5, 31.5), (7, 46.7, 24.6), (8, -74, 40.7),
    (9, 32.5, 0.05), (10, -59, -51.7), (11, 25, 35.3), (12, -71, 41.5),
    (13, -77, -12),
]


def draw_map(x0, y0, x1, y1):
    fill_rect(x0, y0, x1, y1, (168, 200, 224))
    for pts, col in CONTINENTS:
        fill_poly([_lonlat(x0, y0, x1, y1, lo, la) for (lo, la) in pts], col)
    for num, lon, lat in PINS:
        px, py = _lonlat(x0, y0, x1, y1, lon, lat)
        r = 8 if num >= 10 else 7
        # keep the whole pin (circle + number) inside the map rect
        px = min(max(px, x0 + r + 2), x1 - r - 2)
        py = min(max(py, y0 + r + 2), y1 - r - 2)
        circle(px, py, r, (192, 32, 32))
        circle(px, py, r, (192, 32, 32))
        s = str(num)
        tw = measure(s, BOLD, 8)
        draw_text(px - tw / 2.0, py + 2.8, s, BOLD, 8, (255, 255, 255))


# ------------------------------------------------------------------ chrome
def draw_chip(x, y, text, size, fg, bg, border):
    """A small labelled chip: text with padding, top-left at (x, y)."""
    w = measure(text, BOLD, size, 0.4) + 12
    h = size + 7
    fill_rect(x, y, x + w, y + h, bg)
    stroke_rect(x, y, x + w, y + h, border, 1)
    draw_text(x + 6, y + size * 0.70 + 3.5, text, BOLD, size, fg, 0.4)
    return w


def draw_badge(cx, cy, r, num, size):
    circle(cx, cy, r, (192, 32, 32))
    s = str(num)
    tw = measure(s, BOLD, size)
    draw_text(cx - tw / 2.0, cy + size * 0.35, s, BOLD, size,
              (255, 255, 255))


def _diag_log(msg):
    sys.stderr.write(msg + "\n")


# ------------------------------------------------------------------ layout
MX = 12


def draw_top():
    w = measure(TOP_STRIP, BOLD, 10.5, 0.3)
    draw_text((W - w) / 2.0, 14, TOP_STRIP, BOLD, 10.5, INK, 0.3)
    hline(MX, W - MX, 20, INK, 1)
    # masthead: light Didone, fitted to the page width
    size = 60.0
    w = measure(MASTHEAD, DIDONE, size, 1.0)
    size = min(80.0, 60.0 * 954.0 / w)
    w = measure(MASTHEAD, DIDONE, size, 1.0)
    _diag_log("masthead size=%.1f width=%.1f" % (size, w))
    draw_text((W - w) / 2.0, 78, MASTHEAD, DIDONE, size, INK, 1.0)
    hline(MX, W - MX, 90, INK, 1)
    w = measure(SUBHEAD, REG, 15)
    draw_text((W - w) / 2.0, 110, SUBHEAD, REG, 15, RED)
    # region chips, centred as a row
    widths = []
    total = 0
    for name, n in CHIPS:
        t = "%s %d" % (name, n)
        tw = measure(t, BOLD, 10.5, 0.4) + 14
        widths.append(tw)
        total += tw
    total += 6 * (len(CHIPS) - 1)
    x = (W - total) / 2.0
    for (name, n), tw in zip(CHIPS, widths):
        fill_rect(x, 116, x + tw, 134, REGION[name])
        t = "%s %d" % (name, n)
        draw_text(x + 7, 116 + 10.5 * 0.70 + 3.5, t, BOLD, 10.5,
                  (255, 255, 255), 0.4)
        x += tw + 6
    # UTC strip: bold label, regular items
    fill_rect(MX, 138, W - MX, 156, NAVY)
    _utc_label = "SATURDAY IN UTC  "
    _utc_rest = ("01:24 Missile down \u2022 04:33 Kunar blast \u2022 06:29 "
                 "Drones hit Kyiv \u2022 09:42 Myanmar strike \u2022 11:30 "
                 "Bridge hit \u2022 13:20 Albanian landslides")
    w = (measure(_utc_label, BOLD, 12)
         + measure(_utc_rest, REG, 12))
    _diag_log("utc width=%.1f" % w)
    _ux = (W - w) / 2.0
    draw_text(_ux, 152, _utc_label, BOLD, 12, CREAM_TXT)
    draw_text(_ux + measure(_utc_label, BOLD, 12), 152, _utc_rest, REG, 12,
              CREAM_TXT)


def _wrap_wim(why, maxw):
    """Wrap "WHY IT MATTERS: <why>" with the label in bold, rest regular.

    Returns lines of (text, bold_prefix_len): the first line starts with
    the bold label, later lines are all regular.
    """
    words = [("WHY", True), ("IT", True), ("MATTERS:", True)]
    words += [(wd, False) for wd in why.split(" ")]
    lines = []
    cur = []
    cur_w = 0.0
    for wd, bold in words:
        ww = measure(wd, BOLD if bold else REG, 10.5)
        sp = measure(" ", REG, 10.5) if cur else 0.0
        if cur and cur_w + sp + ww > maxw:
            lines.append(cur)
            cur = [(wd, bold)]
            cur_w = ww
        else:
            cur.append((wd, bold))
            cur_w += sp + ww
    if cur:
        lines.append(cur)
    return lines


def _draw_wim(x, y_top, why, maxw):
    y = y_top
    for ln in _wrap_wim(why, maxw):
        pen = float(x)
        for wd, bold in ln:
            st = BOLD if bold else REG
            col = RED if bold else INK
            draw_text(pen, y + 10.5 * 0.70, wd, st, 10.5, col)
            pen += measure(wd, st, 10.5) + measure(" ", REG, 10.5)
        y += 12.5
    return y


def draw_hero(x, y0, hero, idx):
    place, field, chip, head, deck, why, src, kind = hero
    w = 244
    h = 206
    stroke_rect(x, y0, x + w, y0 + h, INK, 1)
    SCENES[kind](x + 2, y0 + 2, w - 4, 54)
    draw_badge(x + 13, y0 + 13, 11, idx + 1, 12)
    cw = measure(chip, BOLD, 10, 0.4) + 12
    cx = x + w - 2 - 3 - cw
    fill_rect(cx, y0 + 5, cx + cw, y0 + 5 + 17, PAPER2)
    stroke_rect(cx, y0 + 5, cx + cw, y0 + 5 + 17, RED, 1)
    draw_text(cx + 6, y0 + 5 + 10 * 0.70 + 3.5, chip, BOLD, 10, RED, 0.4)
    ix = x + 5
    iw = w - 10
    draw_text(ix, y0 + 74, "%s \u2022 %s" % (place, field), BOLD, 11, RED, 0.4)
    lines = wrap_text(head, BOLD, 24, iw)
    dlines = wrap_text(deck, REG, 11.5, iw)
    wlines = _wrap_wim(why, iw)
    # spread any slack evenly so a short panel stays airy instead of
    # leaving one big gap above the source line
    content = (len(lines) * 27 + 3 + len(dlines) * 13.5 + 3
               + len(wlines) * 12.5)
    slack = max(0.0, (y0 + 192) - (y0 + 80 + content))
    g1 = 3 + slack * 0.4
    g2 = 3 + slack * 0.4
    y = draw_lines(ix, y0 + 80, lines, BOLD, 24, INK, 27)
    y = draw_lines(ix, y + g1, dlines, REG, 11.5, INK, 13.5)
    y = _draw_wim(ix, y + g2, why, iw)
    draw_text(ix, y0 + h - 4, src, BOLD, 10, RED, 0.4)
    _diag_log("hero %d head=%d deck=%d bottom=%.1f" %
              (idx + 1, len(lines), len(dlines), y))


def draw_sidebar(x, y0):
    w = 244
    h = 206
    fill_rect(x, y0, x + w, y0 + 20, RED)
    t = "THE DAY IN NUMBERS"
    tw = measure(t, BOLD, 13, 0.4)
    draw_text(x + (w - tw) / 2.0, y0 + 13 * 0.70 + 3.5, t, BOLD, 13,
              (255, 255, 255), 0.4)
    fill_rect(x, y0 + 20, x + w, y0 + h, NAVY)
    stroke_rect(x, y0, x + w, y0 + h, INK, 1)
    for i, (num, label) in enumerate(NUMBERS):
        ey = y0 + 20 + i * 31
        draw_text(x + 8, ey + 15, num, BOLD, 20, GOLD)
        draw_text(x + 8, ey + 27, label, REG, 10, CREAM_TXT)


def draw_medium(x, y0, med):
    num, place, field, chip, head, deck, src, kind = med
    w = 194
    h = 142
    stroke_rect(x, y0, x + w, y0 + h, INK, 1)
    SCENES[kind](x + 2, y0 + 2, w - 4, 42)
    draw_badge(x + 11, y0 + 11, 10, num, 11)
    cw = measure(chip, BOLD, 9, 0.4) + 12
    cx = x + w - 2 - 3 - cw
    fill_rect(cx, y0 + 5, cx + cw, y0 + 5 + 16, PAPER2)
    stroke_rect(cx, y0 + 5, cx + cw, y0 + 5 + 16, RED, 1)
    draw_text(cx + 6, y0 + 5 + 9 * 0.70 + 3.5, chip, BOLD, 9, RED, 0.4)
    ix = x + 5
    iw = w - 10
    draw_text(ix, y0 + 56, "%s \u2022 %s" % (place, field), BOLD, 10, RED, 0.4)
    lines = wrap_text(head, BOLD, 14.5, iw)
    y = draw_lines(ix, y0 + 62, lines, BOLD, 14.5, INK, 17.5)
    dlines = wrap_text(deck, REG, 10, iw)
    y = draw_lines(ix, y + 3, dlines, REG, 10, INK, 12.5)
    draw_text(ix, y0 + 138, src, BOLD, 9, RED, 0.4)
    _diag_log("med %d head=%d deck=%d bottom=%.1f %s" %
              (num, len(lines), len(dlines), y, lines))


def draw_also(y0):
    h = 228
    fill_rect(MX, y0, W - MX, y0 + 13, RED)
    t = "ALSO ON SATURDAY 28 NOVEMBER \u2014 31 MORE STORIES, BY REGION"
    tw = measure(t, BOLD, 11, 0.4)
    draw_text(MX + 6, y0 + 11 * 0.70 + 2.5, t, BOLD, 11, (255, 255, 255), 0.4)
    stroke_rect(MX, y0, W - MX, y0 + h, INK, 1)
    left = ALSO[:16]
    right = ALSO[16:]
    pitch = (h - 13) / 16.0
    for col_i, items in enumerate((left, right)):
        cx = MX + col_i * 508
        for ri, (num, region, city, text, src) in enumerate(items):
            ry = y0 + 13 + ri * pitch
            fill_rect(cx, ry, cx + 492, ry + pitch, tint(REGION[region]))
            bw = 17
            fill_rect(cx, ry, cx + bw, ry + pitch, REGION[region])
            s = str(num)
            tw = measure(s, BOLD, 8.5)
            draw_text(cx + (bw - tw) / 2.0, ry + 10.4, s, BOLD, 8.5,
                      (255, 255, 255))
            tx = cx + bw + 5
            draw_text(tx, ry + 9.9, city + ": ", BOLD, 12, INK)
            cw = measure(city + ": ", BOLD, 12)
            draw_text(tx + cw, ry + 9.9,
                      text + " (" + src + ")", REG, 12, INK)


def draw_still(y0):
    t1 = "STILL TO COME (UTC): "
    w1 = measure(t1, BOLD, 11, 0.3)
    draw_text(MX, y0 + 9, t1, BOLD, 11, RED, 0.3)
    draw_text(MX + w1, y0 + 9, STILL_TO_COME, REG, 11, INK)


def draw_bottom(y0):
    # map, left -- title sits inside the map over the empty Pacific
    fill_rect(MX, y0, 700, y0 + 80, (168, 200, 224))
    stroke_rect(MX, y0, 700, y0 + 80, INK, 1)
    draw_map(MX + 1, y0 + 1, 699, y0 + 79)
    draw_text(MX + 6, y0 + 12, "WHERE IT HAPPENED", BOLD, 11, RED, 0.4)
    draw_text(MX, y0 + 92, MAP_LEGEND, REG, 9.5, INK)
    # right column: date check + how sure
    rx = 708
    rw = W - MX - rx
    # DATE CHECK
    fill_rect(rx, y0, rx + rw, y0 + 11, RED)
    draw_text(rx + 5, y0 + 9.5 * 0.70 + 2.0, "DATE CHECK \u2014 NOT ON THIS PAGE",
              BOLD, 9.5, (255, 255, 255), 0.3)
    stroke_rect(rx, y0, rx + rw, y0 + 56, INK, 1)
    for i, (what, when) in enumerate(DATE_CHECK):
        by = y0 + 18 + i * 8.8
        draw_text(rx + 5, by, what + " \u2014 ", REG, 8, INK)
        w1 = measure(what + " \u2014 ", REG, 8)
        draw_text(rx + 5 + w1, by, when, BOLD, 8, RED)
    # HOW SURE
    hy = y0 + 58
    fill_rect(rx, hy, rx + rw, hy + 11, RED)
    draw_text(rx + 5, hy + 9.5 * 0.70 + 2.0, "HOW SURE", BOLD, 9.5,
              (255, 255, 255), 0.3)
    stroke_rect(rx, hy, rx + rw, y0 + 106, INK, 1)
    for i, (label, defi) in enumerate(HOW_SURE):
        by = hy + 18 + i * 8.5
        lw = measure(label + " ", BOLD, 8, 0.3)
        draw_text(rx + 5, by, label + " ", BOLD, 8, RED, 0.3)
        draw_text(rx + 5 + lw, by, defi, REG, 8, INK)
    # closing line, centred under the map
    w = measure(HOW_SURE_FOOT, REG, 9)
    draw_text((700 - w) / 2.0, y0 + 101, HOW_SURE_FOOT, REG, 9, INK)


def main():
    fill_rect(0, 0, W, H, PAPER)
    draw_top()
    # heroes + numbers sidebar
    hx = [MX, MX + 252, MX + 504, MX + 756]
    for i, hero in enumerate(HEROES):
        draw_hero(hx[i], 158, hero, i)
    draw_sidebar(hx[3], 158)
    # mediums, two rows of five
    for r in range(2):
        for c in range(5):
            med = MEDIUMS[r * 5 + c]
            draw_medium(MX + c * 201.5, 370 + r * 148, med)
    draw_also(666)
    draw_still(898)
    draw_bottom(914)
    outdir = "/output" if os.path.isdir("/output") else "."
    path = os.path.join(outdir, "entry.png")
    n = write_png(path, FB, W, H)
    sys.stderr.write("wrote %s %d bytes\n" % (path, n))


if __name__ == "__main__":
    main()
