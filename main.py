#!/usr/bin/env python3
"""One Saturday, the Whole World — broadsheet of 28 November 2026.

Draws a 1024x1024 newspaper front page summing up 44 news stories from
Saturday 28 November 2026 (UTC): 3 hero stories, 10 medium stories, 31
short stories, a map of where it happened, a day-in-numbers panel and the
date-check / how-sure footers. Every letter is drawn from a hand-authored
stroke font defined below, every picture is a layered vector scene with
real depth (gradient skies, gradient ground, cast shadows, two-face
buildings, highlight strokes, atmospheric perspective). Python standard
library only; the same bytes come out on every run.

Run:  python3 main.py        (writes /output/entry.png, or
                              $MAKEFUN_OUTPUT_DIR/entry.png when set)
"""
import os
import struct
import zlib

W, H = 1024, 1024

# ---------------------------------------------------------------- canvas

def _clamp(v, lo=0, hi=255):
    return lo if v < lo else hi if v > hi else v


def _mix(a, b, t):
    return tuple(_clamp(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


def _shade(c, f):
    """Multiply colour by f (f<1 darkens, f>1 lightens toward white)."""
    if f < 1:
        return tuple(_clamp(round(v * f)) for v in c)
    return tuple(_clamp(round(v + (255 - v) * (f - 1))) for v in c)


def _hex(s):
    return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))


class Canvas:
    def __init__(self, w, h, bg):
        self.w, self.h = w, h
        self.px = bytearray(bg) * (w * h)

    def set(self, x, y, c):
        if 0 <= x < self.w and 0 <= y < self.h:
            i = (y * self.w + x) * 3
            self.px[i], self.px[i + 1], self.px[i + 2] = c

    def fill(self, x, y, w, h, c):
        x0, y0 = max(0, x), max(0, y)
        x1, y1 = min(self.w, x + w), min(self.h, y + h)
        if x1 <= x0 or y1 <= y0:
            return
        row = bytes(c) * (x1 - x0)
        for yy in range(y0, y1):
            i = (yy * self.w + x0) * 3
            self.px[i:i + len(row)] = row

    def vgrad(self, x, y, w, h, top, bot):
        """Vertical gradient, deeper at the top, pale at the horizon."""
        for yy in range(max(0, y), min(self.h, y + h)):
            t = (yy - y) / max(1, h - 1)
            self.fill(x, yy, w, 1, _mix(top, bot, t))

    def hgrad(self, x, y, w, h, left, right):
        for xx in range(max(0, x), min(self.w, x + w)):
            t = (xx - x) / max(1, w - 1)
            self.fill(xx, y, 1, h, _mix(left, right, t))

    def disc(self, cx, cy, r, c):
        cx, cy = int(cx), int(cy)
        r = int(r)
        if r < 0:
            return
        for yy in range(cy - r, cy + r + 1):
            d = r * r - (yy - cy) ** 2
            if d >= 0:
                dx = int(d ** 0.5)
                self.fill(cx - dx, yy, 2 * dx + 1, 1, c)

    def ellipse(self, cx, cy, rx, ry, c):
        cx, cy = int(cx), int(cy)
        rx, ry = int(rx), int(ry)
        if rx < 0 or ry < 0:
            return
        for yy in range(cy - ry, cy + ry + 1):
            t = (yy - cy) / max(1, ry)
            dx = int(rx * (max(0.0, 1 - t * t)) ** 0.5)
            self.fill(cx - dx, yy, 2 * dx + 1, 1, c)

    def ring(self, cx, cy, r, t, c):
        cx, cy, r = int(cx), int(cy), int(r)
        for k in range(t):
            rr = r - k
            if rr <= 0:
                break
            for yy in range(cy - rr, cy + rr + 1):
                d = rr * rr - (yy - cy) ** 2
                if d >= 0:
                    dx = int(d ** 0.5)
                    self.set(cx - dx, yy, c)
                    self.set(cx + dx, yy, c)
            for xx in range(cx - rr, cx + rr + 1):
                d = rr * rr - (xx - cx) ** 2
                if d >= 0:
                    dy = int(d ** 0.5)
                    self.set(xx, cy - dy, c)
                    self.set(xx, cy + dy, c)

    def line(self, x0, y0, x1, y1, c, wd=1):
        """Thick line with round caps, drawn as a filled quad + end discs."""
        dx, dy = x1 - x0, y1 - y0
        ln = (dx * dx + dy * dy) ** 0.5
        if ln < 0.5:
            self.disc(x0, y0, max(1, wd // 2), c)
            return
        nx, ny = -dy / ln * wd / 2.0, dx / ln * wd / 2.0
        quad = [(x0 + nx, y0 + ny), (x1 + nx, y1 + ny),
                (x1 - nx, y1 - ny), (x0 - nx, y0 - ny)]
        self.poly(quad, c)
        self.disc(x0, y0, wd / 2.0, c)
        self.disc(x1, y1, wd / 2.0, c)

    def poly(self, pts, c):
        """Scanline fill of a simple polygon (float coords allowed)."""
        if len(pts) < 3:
            return
        ys = [p[1] for p in pts]
        y0, y1 = int(max(0, min(ys))), int(min(self.h - 1, max(ys)))
        n = len(pts)
        for yy in range(y0, y1 + 1):
            xs = []
            for i in range(n):
                ax, ay = pts[i]
                bx, by = pts[(i + 1) % n]
                if (ay <= yy < by) or (by <= yy < ay):
                    t = (yy + 0.5 - ay) / (by - ay)
                    xs.append(ax + t * (bx - ax))
            xs.sort()
            for k in range(0, len(xs) - 1, 2):
                xa, xb = int(xs[k]), int(xs[k + 1])
                if xb >= xa:
                    self.fill(xa, yy, xb - xa + 1, 1, c)

    def circle(self, cx, cy, r, c):
        self.disc(cx, cy, r, c)

    def rect(self, x, y, w, h, c):
        self.fill(x, y, w, h, c)

    def frame(self, x, y, w, h, c, t=1):
        self.fill(x, y, w, t, c)
        self.fill(x, y + h - t, w, t, c)
        self.fill(x, y, t, h, c)
        self.fill(x + w - t, y, t, h, c)

    def png_bytes(self):
        raw = bytearray()
        stride = self.w * 3
        for yy in range(self.h):
            raw.append(0)
            raw += self.px[yy * stride:(yy + 1) * stride]
        comp = zlib.compress(bytes(raw), 9)

        def chunk(kind, data):
            out = struct.pack(">I", len(data)) + kind + data
            return out + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

        ihdr = struct.pack(">IIBBBBB", self.w, self.h, 8, 2, 0, 0, 0)
        return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
                + chunk(b"IDAT", comp) + chunk(b"IEND", b""))


# ---------------------------------------------------------------- colours

PAPER = _hex("f7f1dd")
PAPER2 = _hex("efe6cb")
INK = _hex("17150f")
NAVY = _hex("14213d")
NAVY2 = _hex("1f3355")
RED = _hex("b91c1c")
RED2 = _hex("dc2626")
GOLD = _hex("b45309")
GREY = _hex("5b5648")
LINE = _hex("8a8271")

# region palette: (chip colour, light tint wash)
REG = {
    "EU": (_hex("1d4ed8"), _hex("dbeafe")),
    "ME": (_hex("b45309"), _hex("fef0c7")),
    "LA": (_hex("15803d"), _hex("dcfce7")),
    "NA": (_hex("b91c1c"), _hex("fee2e2")),
    "EA": (_hex("6d28d9"), _hex("ede9fe")),
    "AF": (_hex("c2410c"), _hex("ffedd5")),
    "SEA": (_hex("0f766e"), _hex("ccfbf1")),
    "OC": (_hex("0e7490"), _hex("cffafe")),
    "SA": (_hex("be185d"), _hex("fce7f3")),
    "WO": (_hex("475569"), _hex("e2e8f0")),
}

# ---------------------------------------------------------------- stroke font
# Hand-authored single-stroke capitals on a 6-wide by 9-tall grid
# (baseline y=9, x-height letters run y=3..9, descenders to y=11.5).
# Each glyph is strokes separated by "|", points "x,y" separated by spaces.
# Drawn with a wide round stroke, so no stem is ever 1px thin.

_G = {}
def _g(ch, s):
    _G[ch] = s

_g("A", "0,9 3,0 6,9|1.2,6 4.8,6")
_g("B", "0,9 0,0|0,0 4,0 5.5,1.5 4,4.5 0,4.5|0,4.5 4.5,4.5 5.5,6.5 4,9 0,9")
_g("C", "5.5,2 4,0 1.5,0 0,2 0,7 1.5,9 4,9 5.5,7")
_g("D", "0,9 0,0|0,0 3.5,0 6,2 6,7 3.5,9 0,9")
_g("E", "6,0 0,0 0,9 6,9|0,4.5 4.5,4.5")
_g("F", "0,9 0,0 6,0|0,4.5 4.5,4.5")
_g("G", "5.5,2 4,0 1.5,0 0,2 0,7 1.5,9 4,9 6,7 6,4.5|3.5,4.5 6,4.5")
_g("H", "0,0 0,9|6,0 6,9|0,4.5 6,4.5")
_g("I", "3,0 3,9|1,0 5,0|1,9 5,9")
_g("J", "5,0 5,7 3.5,9 1.5,9 0.5,7.5")
_g("K", "0,0 0,9|5.5,0 0,4.5 5.5,9")
_g("L", "0,0 0,9 6,9")
_g("M", "0,9 0,0 3,5 6,0 6,9")
_g("N", "0,9 0,0 6,9 6,0")
_g("O", "1.5,0 4.5,0 6,2 6,7 4.5,9 1.5,9 0,7 0,2 1.5,0")
_g("P", "0,9 0,0 4,0 5.5,1.5 5.5,3 4,4.5 0,4.5")
_g("Q", "1.5,0 4.5,0 6,2 6,7 4.5,9 1.5,9 0,7 0,2 1.5,0|3.5,6.5 6,9")
_g("R", "0,9 0,0 4,0 5.5,1.5 5.5,3 4,4.5 0,4.5|2.5,4.5 6,9")
_g("S", "5.5,2 4,0 2,0 0.8,1.5 0.8,3 2.5,4.5 5,4.5 5.8,6 4.5,9 2,9 0.5,7.5")
_g("T", "0,0 6,0|3,0 3,9")
_g("U", "0,0 0,7 1.5,9 4.5,9 6,7 6,0")
_g("V", "0,0 3,9 6,0")
_g("W", "0,0 1.5,9 3,4.5 4.5,9 6,0")
_g("X", "0,0 6,9|6,0 0,9")
_g("Y", "0,0 3,4.5 6,0|3,4.5 3,9")
_g("Z", "0,0 6,0 0,9 6,9")
_g("0", "1.5,0 4.5,0 6,2 6,7 4.5,9 1.5,9 0,7 0,2 1.5,0|1.5,2.5 4.5,6.5")
_g("1", "2,1.5 3.5,0 3.5,9|1.5,9 5.5,9")
_g("2", "0.5,2 2,0 4,0 5.5,1.5 5.5,3 0,9 6,9")
_g("3", "0.5,1.5 2,0 4,0 5.5,1.5 5.5,3 3.5,4.5 5.5,6 5.5,7.5 4,9 2,9 0.5,7.5")
_g("4", "4.5,0 4.5,9|0,6 5.5,6|4.5,0 0.5,6")
_g("5", "6,0 0,0 0,4 4,4 5.5,5.5 5.5,7.5 4,9 1.5,9 0,7.5")
_g("6", "5.5,1.5 4,0 2,0 0.5,2 0,5 0,7 1.5,9 4,9 5.5,7.5 5.5,6 4,4.5 2,4.5 0.8,6")
_g("7", "0,0 6,0 3,9")
_g("8", "2,0 4,0 5.5,1.5 5.5,3 4,4.5 2,4.5 0.5,3 0.5,1.5 2,0|2,4.5 4,4.5 5.5,6 5.5,7.5 4,9 2,9 0.5,7.5 0.5,6 2,4.5")
_g("9", "0.5,7.5 2,9 4,9 5.5,7 6,4 6,2 4.5,0 2,0 0.5,1.5 0.5,3 2,4.5 4,4.5 5.2,3")
_g("a", "1,3.5 3,3 5,4.5 5,7.5 3,9 1,9 0,7.5 0,4.5 1,3.5|5,3 5,9")
_g("b", "0,0 0,9|0,6 1.5,3.5 3.5,3.5 5,5 5,7.5 3.5,9 1.5,9 0,7")
_g("c", "5,4.5 3.5,3 1.5,3 0,4.5 0,7.5 1.5,9 3.5,9 5,7.5")
_g("d", "5,0 5,9|5,6 3.5,3.5 1.5,3.5 0,5 0,7.5 1.5,9 3.5,9 5,7")
_g("e", "5,6 4.5,3.5 3,3 1,3.5 0,5.5 0,7 1.5,9 3.5,9 5,7.5|0,6 5,6")
_g("f", "2,3 3.5,1 4.5,1 4.5,2.5 4,3 3,3 3,9|1,5 4.5,5")
_g("g", "1,3.5 3,3 5,4.5 5,7.5 3,9 1,9 0,7.5 0,4.5 1,3.5|5,3 5,9 4,11.5 2,11.5 1,10.5")
_g("h", "0,0 0,9|0,6 1.5,3.5 3.5,3.5 5,5 5,9")
_g("i", "3,3.5 3,9|2.5,1 3.5,1")
_g("j", "4.5,3.5 4.5,9 3,11 1.5,11 0.8,9.5|4,0.5 5,0.5")
_g("k", "0,0 0,9|5,3.5 1.5,6 5,9")
_g("l", "3,0 3,9")
_g("m", "0,9 0,4 1,3.2 2,3.2 2.5,5.5 3,3.2 4,3.2 5,4 5,9")
_g("n", "0,9 0,3.5 1.5,3.5 3.5,3.5 5,5 5,9")
_g("o", "1,3.5 3,3 5,4.5 5,7.5 3,9 1,9 0,7.5 0,4.5 1,3.5")
_g("p", "0,3.5 0,11|0,6 1.5,3.5 3.5,3.5 5,5 5,7.5 3.5,9 1.5,9 0,7")
_g("q", "5,3.5 5,11|5,6 3.5,3.5 1.5,3.5 0,5 0,7.5 1.5,9 3.5,9 5,7")
_g("r", "0,9 0,3.5|0,5.5 1.5,3.5 3,3.5 4,4.5")
_g("s", "4.5,4 3,3 1.5,3 0.5,4.5 0.5,5.5 2,6.5 4,6.5 5,7.5 4,9 2,9 0.5,8")
_g("t", "3,0.5 3,9|3,9 2,10.5 3,11 4.5,11 5,9.5|0.5,5 4.5,5")
_g("u", "0,3.5 0,7.5 1,9 3,9 4.5,8 5,7 5,3.5|5,3.5 5,9")
_g("v", "0,3.5 2.5,9 5,3.5")
_g("w", "0,3.5 1.2,9 2.5,5 3.8,9 5,3.5")
_g("x", "0,3.5 5,9|5,3.5 0,9")
_g("y", "0,3.5 2.5,8.5 5,3.5|2.5,8.5 2,11 0.5,11")
_g("z", "0,3.5 5,3.5 0,9 5,9")
_g(".", "2.5,8.3 3.5,8.3")
_g(",", "3,8.3 3,9.5 2,11")
_g(";", "2.5,8.3 3.5,8.3|3,5 3,6.5 2,7.5")
_g(":", "2.5,3.5 3.5,3.5|2.5,7 3.5,7")
_g("'", "2.5,0 3.5,1.5")
_g('"', "1.5,0 2.5,1.5|4,0 5,1.5")
_g("!", "3,0 3,6.5|2.5,8.3 3.5,8.3")
_g("?", "1,2 2,0 4,0 5,1.5 5,3 3,4.5 3,6|2.5,8.3 3.5,8.3")
_g("-", "0,4.5 6,4.5")
_g("–", "0,4.5 6,4.5")
_g("—", "0,4.5 6,4.5")
_g("·", "2.5,4 3.5,4")
_g("/", "5,0 1,9")
_g("(", "4,0 2,2 2,7 4,9")
_g(")", "2,0 4,2 4,7 2,9")
_g("$", "1,2.5 2,1 4,1 5,2.5 5,4 3,5 1,6 0.5,7.5 2,9 4,9 5,7.5|3,0 3,10")
_g("%", "5,0 1,9|1,0.5 2.5,0.5 3,2 3,3.5 1.5,3.5 0.5,2|4,5.5 5.5,5.5 6,7 6,8.5 4.5,8.5 3.5,7")
_g("&", "4.5,0 3,1.5 1.5,3.5 3,5.5 5.5,7.5 5,9 3,9 1,7.5 2,6 5.5,3.5 5.5,1.5")
_g("+", "3,1.5 3,7.5|0.5,4.5 5.5,4.5")
_g("=", "0.5,3 5.5,3|0.5,6 5.5,6")
_g("~", "0,5 1.5,3.5 3,5 4.5,6.5 6,5")
_g("#", "2,0 1.5,9|4,0 3.5,9|0,3 6,3|0,6 6,6")
_g("_", "0,9.5 6,9.5")
_g("[", "4,0 1,0 1,9 4,9")
_g("]", "2,0 5,0 5,9 2,9")
_g("×", "1,3 5,7|5,3 1,7")
_g("’", "2.5,0 3.5,1.5")
_g("‘", "3.5,0 2.5,1.5")
_g("“", "2,0 1,1.5|4.5,0 3.5,1.5")
_g("”", "1.5,0 2.5,1.5|4,0 5,1.5")
_g("•", "2,3.5 4,3.5 4,5.5 2,5.5 2,3.5")
_g("€", "5,1 3,0 1,1 0,3 0,6 1,8 3,9 5,8|0,3.5 4.5,3.5|0,6 4.5,6")

_NARROW = set("il1.,:;!'·/ftj()[]’‘\"“”")
_WIDE = set("MWmw@%")
_ADV = {}
for _ch, _s in _G.items():
    _mx = 0.0
    for _st in _s.split("|"):
        for _pt in _st.split():
            _mx = max(_mx, float(_pt.split(",")[0]))
    _ADV[_ch] = _mx + 1.5
_ADV[" "] = 4.0
for _ch in _NARROW:
    if _ch in _ADV:
        _ADV[_ch] = min(_ADV[_ch], 4.7)
for _ch in _WIDE:
    _ADV[_ch] = max(_ADV.get(_ch, 6.0), 8.1)


def fit_size(s, size, maxw):
    """Largest size <= `size` at which s fits in maxw (min 7)."""
    while size > 7 and text_w(s, size) > maxw:
        size -= 0.5
    return size


def _glyph_pts(ch):
    out = []
    for st in _G[ch].split("|"):
        pts = []
        for p in st.split():
            a, b = p.split(",")
            pts.append((float(a), float(b)))
        out.append(pts)
    return out


def text_w(s, size):
    """Width in px of string s at cap-height `size`."""
    sc = size / 9.0
    return sum(_ADV.get(ch, 6.5) for ch in s) * sc


def draw_text(cv, x, y, s, size, color, bold=False):
    """Draw s with its cap top at y. Returns width drawn."""
    sc = size / 9.0
    wd = max(1.4, size * (0.16 if bold else 0.13))
    cx = float(x)
    for ch in s:
        if ch == " ":
            cx += _ADV[" "] * sc
            continue
        if ch not in _G:
            cx += 6.5 * sc
            continue
        for pts in _glyph_pts(ch):
            for i in range(len(pts) - 1):
                ax, ay = pts[i]
                bx, by = pts[i + 1]
                cv.line(cx + ax * sc, y + ay * sc, cx + bx * sc,
                       y + by * sc, color, wd)
        cx += _ADV[ch] * sc
    return cx - x


def draw_text_c(cv, cx, y, s, size, color, bold=False):
    draw_text(cv, cx - text_w(s, size) / 2, y, s, size, color, bold)


def wrap(s, size, maxw):
    """Word-wrap into lines no wider than maxw. Returns list of lines."""
    words = s.split(" ")
    lines, cur = [], ""
    for w in words:
        trial = (cur + " " + w) if cur else w
        if text_w(trial, size) <= maxw or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def draw_para(cv, x, y, s, size, color, maxw, lh=None, bold=False, maxlines=None):
    """Wrapped paragraph; returns y just below the last line."""
    lh = lh or round(size * 1.28)
    lines = wrap(s, size, maxw)
    if maxlines:
        lines = lines[:maxlines]
    for ln in lines:
        draw_text(cv, x, y, ln, size, color, bold)
        y += lh
    return y

# ---------------------------------------------------------------- depth helpers
# Every scene is built from the same depth kit: a gradient sky (deep above,
# pale at the horizon), a gradient ground, a soft offset cast shadow under
# each solid thing, two-face boxes (bright front, darker side, lit top),
# highlight strokes on roof tops and water, and layered background /
# midground / foreground where the background is paler and bluer.

def sky(cv, x, y, w, h, top, hor):
    cv.vgrad(x, y, w, h, top, hor)


def ground(cv, x, y, w, h, near, far):
    cv.vgrad(x, y, w, h, far, near)


def shadow(cv, cx, gy, rx, c):
    """Soft offset cast shadow: a small dark ellipse squashed on the ground."""
    cv.ellipse(cx + 3, gy, max(3, int(rx * 0.55)), max(2, int(rx * 0.55) // 5),
               _shade(c, 1.3))


def box2(cv, x, y, w, h, front, side, top, d=7, hi=None):
    """A building with two faces: bright front, darker side, lit top."""
    d = min(d, max(3, w // 4))
    cv.poly([(x + w, y), (x + w + d, y - d), (x + w + d, y + h - d),
             (x + w, y + h)], side)
    cv.poly([(x, y), (x + d, y - d), (x + w + d, y - d), (x + w, y)], top)
    cv.rect(x, y, w, h, front)
    if hi:
        cv.line(x, y, x + w, y, hi, 2)
        cv.line(x, y, x + d, y - d, hi, 1)


def roof(cv, x, y, w, c, d=7):
    cv.poly([(x - 3, y), (x + w // 2, y - 9), (x + w + 3, y)], c)
    cv.line(x - 3, y, x + w // 2, y - 9, _shade(c, 1.35), 2)


def windows(cv, x, y, w, h, cols, rows, c):
    cw, ch = w // (cols + 1), h // (rows + 1)
    for r in range(rows):
        for cc in range(cols):
            cv.rect(x + cw * (cc + 1) - 2, y + ch * (r + 1) - 2, 4, 5, c)


def person(cv, x, gy, h, shirt, pants, skin=_hex("c98d64")):
    """A figure with volume: head, torso with a side shade, legs."""
    hw = max(2, h // 9)
    cv.ellipse(x + 3, gy, hw + 4, 2, _shade(pants, 0.55))
    cv.disc(x, gy - h + hw, hw, skin)
    cv.rect(x - hw, gy - h + 2 * hw, 2 * hw, h // 2, shirt)
    cv.rect(x + hw - 1, gy - h + 2 * hw, 2, h // 2, _shade(shirt, 0.7))
    cv.rect(x - hw, gy - h // 2, hw - 1, h // 2, pants)
    cv.rect(x + 1, gy - h // 2, hw - 1, h // 2, _shade(pants, 0.85))


def tree(cv, x, gy, h, leaf, trunk=_hex("6b4423")):
    cv.rect(x - 1, gy - h // 2, 3, h // 2, trunk)
    cv.disc(x, gy - h // 2 - h // 6, h // 3, leaf)
    cv.disc(x - h // 5, gy - h // 3, h // 4, _shade(leaf, 1.15))
    cv.disc(x + h // 5, gy - h // 3, h // 4, _shade(leaf, 0.8))


def burst(cv, cx, cy, r, core=_hex("ffd23f"), mid=_hex("f97316"),
          edge=_hex("dc2626")):
    for rr, c in ((r, edge), (int(r * 0.72), mid), (int(r * 0.45), core)):
        cv.disc(cx, cy, rr, c)
    for k in range(8):
        import math
        a = k * 0.785
        cv.line(cx, cy, cx + int(r * 1.25 * math.cos(a)),
                cy + int(r * 1.25 * math.sin(a)), mid, 2)


def smoke(cv, cx, cy, r, c=_hex("9aa0a6")):
    for dx, dy, rr in ((-r, 0, r // 2), (0, -r // 2, r // 2 + 1),
                       (r, 0, r // 2), (0, r // 3, r // 3)):
        cv.disc(cx + dx, cy + dy, rr, _shade(c, 0.92 + (dx + r) * 0.02))


# ---------------------------------------------------------------- the 13 scenes
# Each scene(x, y, w, h): sky gradient, pale far layer, saturated near
# layer, shadows and highlights throughout.

def sc_kunar(cv, x, y, w, h):
    sky(cv, x, y, w, h * 3 // 5, _hex("7ea6d8"), _hex("f6e8c8"))
    ground(cv, x, y + h * 3 // 5, w, h * 2 // 5, _hex("c9a86a"), _hex("e8d5a0"))
    cv.poly([(x, y + h * 3 // 5), (x + w // 3, y + h // 4),
             (x + 2 * w // 3, y + h * 3 // 5)], _shade(_hex("8aa5c9"), 1.25))
    cv.poly([(x + w // 2, y + h * 3 // 5), (x + 5 * w // 6, y + h // 5),
             (x + w, y + h * 3 // 5)], _shade(_hex("8aa5c9"), 1.35))
    gy = y + h - 8
    shadow(cv, x + w // 4, gy, w // 5, _shade(_hex("c9a86a"), 0.6))
    box2(cv, x + 8, y + h // 2, w // 2 - 8, h // 3, _hex("f3ead2"),
         _hex("b9a06a"), _hex("fff6da"), 6, hi=_hex("ffffff"))
    roof(cv, x + 8, y + h // 2, w // 2 - 8, _hex("b3402e"))
    windows(cv, x + 8, y + h // 2, w // 2 - 8, h // 3, 3, 1, _hex("3b5a7a"))
    shadow(cv, x + 3 * w // 4, gy, w // 6, _shade(_hex("c9a86a"), 0.6))
    box2(cv, x + 5 * w // 8, y + 2 * h // 3, w // 4, h // 5, _hex("8a6f4d"),
         _hex("5d4a33"), _hex("a98f66"), 5)
    burst(cv, x + 3 * w // 4, y + h // 3, h // 4)
    smoke(cv, x + 3 * w // 4, y + h // 6, h // 7)
    person(cv, x + w // 6, gy, 13, _hex("2563eb"), _hex("1f2937"))
    person(cv, x + w // 3, gy, 12, _hex("dc2626"), _hex("1f2937"))


def sc_taipei(cv, x, y, w, h):
    sky(cv, x, y, w, h * 3 // 5, _hex("5b8fd6"), _hex("eaf3fb"))
    ground(cv, x, y + h * 3 // 5, w, h * 2 // 5, _hex("9aa3ad"), _hex("c7ccd1"))
    for i, (bx, bw, bh, c) in enumerate(
            [(2, 12, 30, _hex("aebfd4")), (20, 14, 42, _hex("9fb4cc")),
             (70, 12, 26, _hex("b9c9dc")), (86, 12, 36, _hex("a3b8d0"))]):
        bx = x + bx * w // 100
        bw = bw * w // 100
        bh = bh * h // 100
        cv.rect(bx, y + h - bh - 6, bw, bh, _shade(c, 1.15))
    gy = y + h - 6
    shadow(cv, x + w // 2, gy, w // 3, _shade(_hex("9aa3ad"), 0.55))
    # Taipei 101 style tapered tower, two faces, lit top tiers
    tx, tw = x + w // 2 - 9, 18
    for k in range(5):
        ww = tw - k * 2
        yy = y + h // 6 + k * 8
        cv.rect(tx + (tw - ww) // 2, yy, ww, 9, _shade(_hex("3f6ea5"), 1.0 + k * 0.06))
        cv.rect(tx + (tw - ww) // 2 + ww - 3, yy, 3, 9, _shade(_hex("3f6ea5"), 0.65))
        cv.line(tx + (tw - ww) // 2, yy, tx + (tw - ww) // 2 + ww, yy,
                _hex("bfe3ff"), 1)
    cv.rect(tx + 7, y + h // 6 - 6, 4, 7, _hex("2c4f73"))
    cv.disc(tx + 9, y + h // 6 - 8, 2, _hex("ffd23f"))
    box2(cv, x + 8, y + h // 2, 26, h // 3, _hex("e8eef4"), _hex("9fb0c2"),
         _hex("ffffff"), 6, hi=_hex("ffffff"))
    windows(cv, x + 8, y + h // 2, 26, h // 3, 2, 2, _hex("33506e"))
    box2(cv, x + w - 34, y + 3 * h // 5, 26, h // 4, _hex("dfe7ef"),
         _hex("93a5b8"), _hex("ffffff"), 6, hi=_hex("ffffff"))
    person(cv, x + w // 4, gy, 12, _hex("1d4ed8"), _hex("1f2937"))
    person(cv, x + w // 4 + 12, gy, 12, _hex("059669"), _hex("1f2937"))


def sc_melbourne(cv, x, y, w, h):
    sky(cv, x, y, w, h * 3 // 5, _hex("6fa8dc"), _hex("fdf3d0"))
    ground(cv, x, y + h * 3 // 5, w, h * 2 // 5, _hex("7d9b6a"), _hex("b5cf9f"))
    cv.poly([(x, y + h * 3 // 5), (x + w // 4, y + h // 4),
             (x + w // 2, y + h * 3 // 5)], _shade(_hex("8aa5c9"), 1.3))
    gy = y + h - 7
    shadow(cv, x + w // 2, gy, w // 3, _shade(_hex("7d9b6a"), 0.55))
    box2(cv, x + w // 4, y + h // 3, w // 2, h // 3, _hex("f0e6c8"),
         _hex("b3a37e"), _hex("fff8e0"), 7, hi=_hex("ffffff"))
    cv.poly([(x + w // 4 - 2, y + h // 3), (x + w // 2, y + h // 3 - 12),
             (x + 3 * w // 4 + 2, y + h // 3)], _hex("8a6d3b"))
    for i in range(4):
        cx = x + w // 4 + 8 + i * (w // 2 - 16) // 3
        cv.rect(cx, y + h // 2 - 4, 4, h // 6, _hex("fff8e0"))
    # tram, two faces, highlight along its roof
    ty = y + 3 * h // 4
    cv.ellipse(x + w // 2, ty + 10, w // 3, 3, _shade(_hex("7d9b6a"), 0.55))
    cv.rect(x + w // 6, ty - 8, 2 * w // 3, 12, _hex("0e7490"))
    cv.rect(x + 5 * w // 6 - 6, ty - 8, 6, 12, _shade(_hex("0e7490"), 0.6))
    cv.line(x + w // 6, ty - 8, x + 5 * w // 6, ty - 8, _hex("a5f3fc"), 2)
    windows(cv, x + w // 6, ty - 8, 2 * w // 3, 12, 5, 1, _hex("fef9c3"))
    tree(cv, x + 12, gy, 16, _hex("2f7a3d"))
    tree(cv, x + w - 12, gy, 14, _hex("3d8b4f"))


def sc_magway(cv, x, y, w, h):
    sky(cv, x, y, w, h * 3 // 5, _hex("c97b4a"), _hex("fbe3c2"))
    ground(cv, x, y + h * 3 // 5, w, h * 2 // 5, _hex("a8895a"), _hex("d9c08a"))
    gy = y + h - 7
    shadow(cv, x + w // 4, gy, w // 5, _shade(_hex("a8895a"), 0.55))
    box2(cv, x + 8, y + h // 2, w // 3, h // 3, _hex("f3ead2"),
         _hex("b9a06a"), _hex("fff6da"), 6, hi=_hex("ffffff"))
    roof(cv, x + 8, y + h // 2, w // 3, _hex("7c3aed"))
    # tiered monastery roof, background paler
    mx, mw = x + 3 * w // 5, w // 3
    for k in range(3):
        ww = mw - k * 8
        yy = y + h // 2 - k * 7
        cv.poly([(mx + (mw - ww) // 2 - 3, yy), (mx + mw // 2, yy - 7),
                 (mx + (mw - ww) // 2 + ww + 3, yy)], _shade(_hex("b45309"), 1.1 - k * 0.08))
    cv.rect(mx + 6, y + h // 2, mw - 12, h // 3, _hex("e8d5a0"))
    cv.line(x + w // 8, y + h // 5, x + w // 3, y + h // 4, _hex("374151"), 3)
    cv.ellipse(x + w // 4, y + h // 5 - 2, 6, 2, _hex("374151"))
    burst(cv, x + 2 * w // 3, y + h // 3, h // 5)
    smoke(cv, x + w // 2, y + h // 5, h // 8)
    person(cv, x + w // 6, gy, 11, _hex("7c3aed"), _hex("1f2937"))


def sc_kyiv(cv, x, y, w, h):
    sky(cv, x, y, w, h * 3 // 5, _hex("1e2a4a"), _hex("f5c96b"))
    ground(cv, x, y + h * 3 // 5, w, h * 2 // 5, _hex("5b6470"), _hex("8a93a3"))
    for i, (bx, bw, bh) in enumerate([(4, 14, 34), (24, 12, 46), (42, 14, 30),
                                      (62, 12, 40), (80, 14, 28)]):
        bx = x + bx * w // 100
        bw = bw * w // 100
        bh = bh * h // 100
        cv.rect(bx, y + h - bh - 6, bw, bh, _shade(_hex("6b7a94"), 1.05 + (i % 2) * 0.12))
        cv.rect(bx + bw - 3, y + h - bh - 6, 3, bh, _shade(_hex("6b7a94"), 0.6))
        cv.line(bx, y + h - bh - 6, bx + bw, y + h - bh - 6, _hex("ffd97a"), 1)
    gy = y + h - 6
    for dx, dy in ((18, 12), (38, 8), (62, 14), (80, 10)):
        cv.disc(x + dx * w // 100, y + dy * h // 100, 2, _hex("ffd23f"))
        cv.line(x + dx * w // 100 - 4, y + dy * h // 100,
                x + dx * w // 100 + 4, y + dy * h // 100, _hex("fff3c4"), 1)
    burst(cv, x + w // 2, y + h // 4, 7)
    smoke(cv, x + w // 4, y + h // 3, 8)
    smoke(cv, x + 3 * w // 4, y + h // 4, 7)
    cv.disc(x + w // 2, y + h - 14, 5, _hex("ffd23f"))
    cv.line(x + w // 2 - 8, y + h - 14, x + w // 2 + 8, y + h - 14,
            _hex("fff3c4"), 2)


def sc_gaza(cv, x, y, w, h):
    sky(cv, x, y, w, h * 3 // 5, _hex("8fb4d9"), _hex("fdeeda"))
    ground(cv, x, y + h * 3 // 5, w, h * 2 // 5, _hex("cbb289"), _hex("e6d3a5"))
    gy = y + h - 7
    shadow(cv, x + w // 3, gy, w // 4, _shade(_hex("cbb289"), 0.55))
    box2(cv, x + 8, y + h // 2, w // 2 - 6, h // 3, _hex("f7f3e8"),
         _hex("b8ab8d"), _hex("ffffff"), 6, hi=_hex("ffffff"))
    cv.rect(x + 8, y + h // 2 - 5, w // 2 - 6, 5, _hex("dc2626"))
    cv.line(x + 8, y + h // 2 - 5, x + w // 2 + 2, y + h // 2 - 5,
            _hex("fca5a5"), 1)
    windows(cv, x + 8, y + h // 2, w // 2 - 6, h // 3, 3, 1, _hex("3b5a7a"))
    cv.disc(x + w // 4, y + h // 2 + 8, 4, _hex("dc2626"))
    cv.line(x + w // 4 - 4, y + h // 2 + 8, x + w // 4 + 4, y + h // 2 + 8,
            _hex("ffffff"), 2)
    cv.line(x + w // 4, y + h // 2 + 4, x + w // 4, y + h // 2 + 12,
            _hex("ffffff"), 2)
    for i, sh in enumerate((_hex("1f2937"), _hex("374151"), _hex("4b5563"),
                           _hex("6b7280"))):
        person(cv, x + 3 * w // 5 + i * 11, gy, 13, sh, _hex("1f2937"))
    tree(cv, x + w - 12, gy, 15, _hex("4d7c3a"))


def sc_riyadh(cv, x, y, w, h):
    sky(cv, x, y, w, h * 3 // 5, _hex("e07840"), _hex("fde8c9"))
    ground(cv, x, y + h * 3 // 5, w, h * 2 // 5, _hex("b99c6e"), _hex("dcc49a"))
    for i, (bx, bw, bh) in enumerate([(4, 13, 30), (22, 11, 42), (66, 13, 34),
                                      (84, 12, 26)]):
        bx = x + bx * w // 100
        bw = bw * w // 100
        bh = bh * h // 100
        cv.rect(bx, y + h - bh - 6, bw, bh, _shade(_hex("c9a06a"), 1.1))
        cv.rect(bx + bw - 3, y + h - bh - 6, 3, bh, _shade(_hex("c9a06a"), 0.62))
    gy = y + h - 6
    shadow(cv, x + w // 2, gy, w // 4, _shade(_hex("b99c6e"), 0.55))
    # missile trail arcing down to an interception flash
    import math
    for k in range(9):
        t = k / 8.0
        px = x + w // 5 + int(t * w * 0.45)
        py = y + h // 8 + int(t * t * h * 0.45)
        cv.disc(px, py, 2, _hex("fff3c4") if k % 2 else _hex("fbbf24"))
    cv.line(x + w // 5, y + h // 8, x + w // 5 + 8, y + h // 8 + 3,
            _hex("fff3c4"), 3)
    burst(cv, x + 2 * w // 3, y + h // 3, 9)
    box2(cv, x + w // 3, y + 2 * h // 3, w // 3, h // 5, _hex("e8dcc0"),
         _hex("a08a64"), _hex("fff6da"), 5, hi=_hex("ffffff"))
    cv.disc(x + w // 2, y + h // 6, 4, _hex("ffd23f"))


def sc_blackfriday(cv, x, y, w, h):
    sky(cv, x, y, w, h * 2 // 5, _hex("3b6ea5"), _hex("fde68a"))
    ground(cv, x, y + h * 2 // 5, w, h * 3 // 5, _hex("8a7a5c"), _hex("c9b88f"))
    gy = y + h - 7
    # shopfronts, two faces, lit awnings
    for i, (bx, aw, c) in enumerate([(4, 26, _hex("b91c1c")),
                                     (36, 26, _hex("1d4ed8")),
                                     (68, 26, _hex("15803d"))]):
        bx = x + bx * w // 100
        aw = aw * w // 100
        shadow(cv, bx + aw // 2, gy, aw // 2, _shade(_hex("8a7a5c"), 0.55))
        box2(cv, bx, y + h // 2, aw, h // 3, _shade(c, 1.25), _shade(c, 0.7),
             _shade(c, 1.5), 5, hi=_hex("ffffff"))
        cv.rect(bx, y + h // 2, aw, 6, _hex("fef3c7"))
        windows(cv, bx, y + h // 2, aw, h // 3, 2, 1, _hex("fef9c3"))
    # rising chart arrow over the shops
    cv.line(x + 8, y + h // 3, x + w // 3, y + h // 4, _hex("dc2626"), 3)
    cv.line(x + w // 3, y + h // 4, x + 2 * w // 3, y + h // 5, _hex("dc2626"), 3)
    cv.line(x + 2 * w // 3, y + h // 5, x + w - 8, y + h // 8, _hex("dc2626"), 3)
    cv.poly([(x + w - 8, y + h // 8), (x + w - 16, y + h // 8 + 1),
             (x + w - 10, y + h // 8 + 9)], _hex("dc2626"))
    person(cv, x + w // 4, gy, 12, _hex("f59e0b"), _hex("1f2937"))
    person(cv, x + 3 * w // 4, gy, 12, _hex("7c3aed"), _hex("1f2937"))


def sc_entebbe(cv, x, y, w, h):
    sky(cv, x, y, w, h * 3 // 5, _hex("5da271"), _hex("e8f7e0"))
    ground(cv, x, y + h * 3 // 5, w, h * 2 // 5, _hex("6f9a52"), _hex("a9cf8a"))
    cv.poly([(x, y + h * 3 // 5), (x + w // 4, y + h // 4),
             (x + w // 2, y + h * 3 // 5)], _shade(_hex("7fb069"), 1.2))
    cv.poly([(x + w // 2, y + h * 3 // 5), (x + 3 * w // 4, y + h // 3),
             (x + w, y + h * 3 // 5)], _shade(_hex("7fb069"), 1.3))
    gy = y + h - 7
    shadow(cv, x + w // 3, gy, w // 4, _shade(_hex("6f9a52"), 0.55))
    box2(cv, x + 8, y + h // 2, w // 2 - 6, h // 3, _hex("f7f3e8"),
         _hex("b8ab8d"), _hex("ffffff"), 6, hi=_hex("ffffff"))
    cv.rect(x + 8, y + h // 2 - 4, w // 2 - 6, 4, _hex("059669"))
    cv.disc(x + w // 4, y + h // 2 + 9, 4, _hex("059669"))
    cv.line(x + w // 4 - 4, y + h // 2 + 9, x + w // 4 + 4, y + h // 2 + 9,
            _hex("ffffff"), 2)
    cv.line(x + w // 4, y + h // 2 + 5, x + w // 4, y + h // 2 + 13,
            _hex("ffffff"), 2)
    # vial + syringe, foreground, with highlight
    cv.rect(x + 3 * w // 5, y + h // 2, 8, 16, _hex("dbeafe"))
    cv.rect(x + 3 * w // 5 + 2, y + h // 2, 2, 16, _hex("ffffff"))
    cv.rect(x + 3 * w // 5 - 1, y + h // 2 - 3, 10, 3, _hex("1d4ed8"))
    cv.line(x + 4 * w // 5, y + h // 2 + 2, x + 4 * w // 5 + 8, y + h - 12,
            _hex("94a3b8"), 2)
    cv.rect(x + 4 * w // 5 - 2, y + h // 2, 5, 10, _hex("e2e8f0"))
    person(cv, x + w // 6, gy, 12, _hex("ffffff"), _hex("1f2937"))
    tree(cv, x + w - 12, gy, 15, _hex("2f7a3d"))


def sc_falklands(cv, x, y, w, h):
    sky(cv, x, y, w, h // 2, _hex("6ea8d8"), _hex("eaf3fb"))
    sea = _hex("2f6f9f")
    cv.vgrad(x, y + h // 2, w, h // 2, _hex("7fb2d9"), _hex("1d4e6e"))
    for i in range(3):
        yy = y + h // 2 + 6 + i * 7
        cv.line(x + 4 + i * 9, yy, x + w - 8 - i * 7, yy, _hex("bfe3ff"), 2)
    gy = y + h - 8
    shadow(cv, x + w // 2, gy, w // 3, _shade(sea, 0.5))
    # oil rig: legs, two-face deck, derrick
    cv.rect(x + w // 4, y + h // 3, 4, h // 2, _hex("374151"))
    cv.rect(x + 3 * w // 4 - 4, y + h // 3, 4, h // 2, _hex("374151"))
    box2(cv, x + w // 5, y + h // 3 - 8, 3 * w // 5, 12, _hex("f59e0b"),
         _hex("92400e"), _hex("fcd34d"), 5, hi=_hex("fef3c7"))
    cv.poly([(x + w // 2 - 3, y + h // 3 - 8), (x + w // 2, y + h // 8),
             (x + w // 2 + 3, y + h // 3 - 8)], _hex("374151"))
    cv.line(x + w // 2 - 3, y + h // 3 - 8, x + w // 2, y + h // 8,
            _hex("9ca3af"), 1)
    cv.disc(x + w // 2, y + h // 8 - 2, 2, _hex("dc2626"))
    cv.ellipse(x + w // 6, y + h - 12, 10, 3, _hex("bfe3ff"))


def sc_crete(cv, x, y, w, h):
    sky(cv, x, y, w, h // 2, _hex("5b9bd5"), _hex("fdf0c9"))
    cv.vgrad(x, y + h // 2, w, h // 2, _hex("6fb0dc"), _hex("155e8a"))
    for i in range(3):
        yy = y + h // 2 + 6 + i * 7
        cv.line(x + 6 + i * 8, yy, x + w - 10 - i * 6, yy, _hex("bfe3ff"), 2)
    # lighthouse, background paler
    cv.rect(x + w - 20, y + h // 4, 8, h // 2, _hex("f3ead2"))
    cv.rect(x + w - 20, y + h // 4, 8, 4, _hex("dc2626"))
    cv.disc(x + w - 16, y + h // 4 - 3, 3, _hex("ffd23f"))
    # two rescue boats, two faces, highlight on the waterline
    for bx, bw in ((8, w // 3), (w // 2, w // 3)):
        by = y + 2 * h // 3
        cv.ellipse(x + bx + bw // 2, by + 8, bw // 2, 3, _shade(_hex("155e8a"), 0.6))
        cv.poly([(x + bx, by), (x + bx + bw, by), (x + bx + bw - 5, by + 8),
                 (x + bx + 5, by + 8)], _hex("dc2626"))
        cv.line(x + bx, by, x + bx + bw, by, _hex("fecaca"), 2)
        cv.rect(x + bx + bw // 2 - 3, by - 9, 6, 9, _hex("f7f3e8"))
        person(cv, x + bx + bw // 3, by - 2, 10, _hex("f59e0b"), _hex("1f2937"))
        cv.ring(x + bx + 2 * bw // 3, by - 4, 4, 2, _hex("f59e0b"))
    cv.ring(x + w // 2, y + h // 2 + 10, 5, 2, _hex("f59e0b"))


def sc_parade(cv, x, y, w, h):
    sky(cv, x, y, w, h * 3 // 5, _hex("7ea6d8"), _hex("fdf3d0"))
    ground(cv, x, y + h * 3 // 5, w, h * 2 // 5, _hex("9aa3ad"), _hex("c7ccd1"))
    for i, (bx, bw, bh) in enumerate([(2, 12, 30), (84, 12, 34)]):
        bx = x + bx * w // 100
        bw = bw * w // 100
        bh = bh * h // 100
        cv.rect(bx, y + h - bh - 6, bw, bh, _shade(_hex("aebfd4"), 1.15))
    gy = y + h - 6
    # big balloon, gradient by stacked discs, highlight arc
    bx, by = x + w // 2, y + h // 4
    for r, c in ((16, _hex("dc2626")), (13, _hex("ef4444")),
                 (10, _hex("f87171")), (7, _hex("fca5a5"))):
        cv.disc(bx, by, r, c)
    cv.line(bx - 8, by - 8, bx - 2, by - 12, _hex("fecaca"), 2)
    cv.line(bx, by + 16, bx, by + 22, _hex("374151"), 1)
    cv.disc(bx - 10, by + 24, 2, _hex("374151"))
    cv.disc(bx + 10, by + 24, 2, _hex("374151"))
    # marching band, foreground
    for i, sh in enumerate((_hex("1d4ed8"), _hex("dc2626"), _hex("15803d"),
                           _hex("b45309"))):
        px = x + w // 6 + i * (2 * w // 3) // 3
        shadow(cv, px, gy, 8, _shade(_hex("9aa3ad"), 0.5))
        person(cv, px, gy, 13, sh, _hex("1f2937"))
        cv.disc(px + 6, gy - 12, 3, _hex("f59e0b"))
    cv.disc(x + w // 5, y + h // 5, 4, _hex("f59e0b"))
    cv.disc(x + 4 * w // 5, y + h // 6, 3, _hex("1d4ed8"))


def sc_peru(cv, x, y, w, h):
    sky(cv, x, y, w, h * 3 // 5, _hex("7ea6d8"), _hex("f6e8c8"))
    # mountains: far ridge pale blue, near ridge darker green
    cv.poly([(x, y + h * 3 // 5), (x + w // 4, y + h // 6),
             (x + w // 2, y + h * 3 // 5)], _shade(_hex("8aa5c9"), 1.35))
    cv.poly([(x + w // 3, y + h * 3 // 5), (x + 2 * w // 3, y + h // 8),
             (x + w, y + h * 3 // 5)], _shade(_hex("8aa5c9"), 1.25))
    cv.poly([(x, y + h * 3 // 5), (x + w // 3, y + h // 3),
             (x + 2 * w // 3, y + h * 3 // 5)], _hex("5d7d4f"))
    ground(cv, x, y + h * 3 // 5, w, h * 2 // 5, _hex("7d9b6a"), _hex("b5cf9f"))
    gy = y + h - 7
    # helicopter: two-face body, lit rotor, cast shadow
    hx, hy = x + w // 2, y + h // 4
    cv.ellipse(hx, gy, 18, 3, _shade(_hex("7d9b6a"), 0.5))
    cv.line(hx - 16, hy - 8, hx + 16, hy - 8, _hex("9ca3af"), 2)
    cv.line(hx, hy - 8, hx, hy - 2, _hex("374151"), 2)
    cv.ellipse(hx, hy, 9, 6, _hex("15803d"))
    cv.ellipse(hx + 2, hy - 1, 6, 4, _shade(_hex("15803d"), 1.3))
    cv.line(hx + 8, hy, hx + 20, hy + 2, _hex("166534"), 2)
    cv.disc(hx - 4, hy, 2, _hex("bfe3ff"))
    cv.line(hx - 8, hy + 6, hx + 8, hy + 6, _hex("a7f3d0"), 1)
    person(cv, x + w // 6, gy, 12, _hex("dc2626"), _hex("1f2937"))
    tree(cv, x + w - 12, gy, 14, _hex("2f7a3d"))


SCENES = [sc_kunar, sc_taipei, sc_melbourne, sc_magway, sc_kyiv, sc_gaza,
          sc_riyadh, sc_blackfriday, sc_entebbe, sc_falklands, sc_crete,
          sc_parade, sc_peru]

# ---------------------------------------------------------------- the 44 stories

# heroes: (number, place, kicker, headline, body, why, source, tag, badge)
HEROES = [
    (1, "KUNAR", "DISASTER",
     "Blast beside Afghan school kills 10 students",
     "Depot beside a middle school in Asadabad blew up.",
     "Officials blame depot carelessness.", "BBC · NPR", "REPORTED",
     "10 DEAD · 110 HURT"),
    (2, "TAIPEI", "ELECTION",
     "Taiwan opposition holds Taipei as ruling party gains",
     "KMT kept Taipei; DPP nearly doubled its seats.",
     "The DPP nearly doubled its seats.", "THE GUARDIAN", "CONFIRMED",
     "KMT HOLDS TAIPEI"),
    (3, "MELBOURNE", "ELECTION",
     "Labor loses Victoria after 12 years",
     "Coalition wins a majority; Carroll concedes.",
     "Coalition wins a majority.", "THE GUARDIAN", "CONFIRMED",
     "LABOR OUT · 12 YRS"),
]

# mediums: (number, place, kicker, headline, body, source, tag, badge)
MEDIUMS = [
    (4, "MAGWAY", "WAR", "Myanmar airstrike on school kills at least 30",
     "500-pound bombs hit a school and monastery.",
     "REUTERS", "REPORTED", "30+ DEAD"),
    (5, "KYIV", "WAR", "Russia says it downed 1,246 Ukrainian drones",
     "Near-record night; nine killed, Kyiv hit.",
     "REUTERS", "CLAIM", "1,246 DOWNED — CLAIM"),
    (6, "GAZA CITY", "WAR", "Funerals for two MSF guards killed in Gaza strike",
     "Mourners bury two watchmen; clinic marked.",
     "AP", "REPORTED", "MSF CLINIC HIT"),
    (7, "RIYADH", "WAR", "Saudi intercepts Houthi missile over Riyadh",
     "Missile downed; Sanaa strikes wounded 15.",
     "AP", "REPORTED", "MISSILE INTERCEPTED"),
    (8, "NEW YORK", "BUSINESS", "Black Friday online spend hits record $13.1bn",
     "Friday online takings up 11.1%, a record.",
     "REUTERS", "CONFIRMED", "$13.1BN"),
    (9, "ENTEBBE", "HEALTH", "Uganda starts Africa's first mRNA Ebola trial",
     "Bundibugyo Ebola trial; no licensed vaccine.",
     "AL JAZEERA", "OFFICIAL", "FIRST mRNA TRIAL"),
    (10, "FALKLANDS", "LAW", "Tribunal rejects Argentina bid to halt oil drilling",
     "18–3 vote clears the Sea Lion oil field.",
     "REUTERS", "OFFICIAL", "TRIBUNAL 18–3"),
    (11, "CRETE", "MIGRATION", "Greece rescues about 1,000 off Crete in a day",
     "Two boats retrieved, 41 rescued at Gavdos.",
     "REUTERS", "OFFICIAL", "~1,000 RESCUED"),
    (12, "NEW YORK", "CULTURE", "100th Macy's parade finally marches, two days late",
     "Storm-delayed two days, it marched at last.",
     "AP", "CONFIRMED", "100TH PARADE"),
    (13, "PERU", "DISASTER", "Peruvian military helicopter crash kills eight",
     "Crashed on a rescue mission in a coca region.",
     "BBC", "REPORTED", "8 DEAD"),
]

# also list: (number, region key, city, headline, source)
ALSO = [
    (14, "NA", "New York", "US stocks leave 7,000,000 without power", "BBC"),
    (15, "NA", "San Francisco", "OpenAI countersues Apple over inside secrets", "BBC"),
    (16, "NA", "Los Angeles", "M5.0 quake strikes off Manhattan Beach", "USGS"),
    (17, "LA", "Brasília", "Lula picks banker Trabuco as finance minister", "La Nación"),
    (18, "LA", "Caracas", "Venezuela to repeal opposition ban law", "Al Jazeera"),
    (19, "LA", "Mexico City", "Albanian lands after Costa Rica banned him", "Reuters"),
    (20, "LA", "Buenos Aires", "Senate bans gambling ads in 72-vote law", "MercoPress"),
    (21, "EU", "Paris", "44,500 march as protest turnout falls", "Reuters"),
    (22, "EU", "Tirana", "Students-led protest turns violent", "Reuters"),
    (23, "EU", "Brussels", "EU summit ends with no budget deal", "CNBC"),
    (24, "EU", "London", "Energy bills to rise 26% in January", "BBC"),
    (25, "EU", "Paris", "S&P cuts France outlook to negative", "Reuters"),
    (26, "EU", "Madrid", "Spain pauses on the eve of Sunday's vote", "Reuters"),
    (27, "ME", "Jerusalem", "Netanyahu offers Elgar's first term", "Reuters"),
    (28, "ME", "Kuwait", "Italy and Kuwait blame Iran for drone deaths", "ANSA"),
    (29, "ME", "Baghdad", "Iran urges Iraq to reject US interference", "Reuters"),
    (30, "ME", "Doha", "Russell takes Qatar Grand Prix pole", "Formula 1"),
    (31, "ME", "Paris", "Eight nations urge Palestine in elections", "Reuters"),
    (32, "AF", "Lubango", "Uganda to pull troops from E. DR Congo", "France 24"),
    (33, "AF", "Bissau", "Junta delays elections to 2028", "Africanews"),
    (34, "AF", "Algiers", "Algeria votes locally, 29.1% turnout", "APS"),
    (35, "SA", "Tiruvannamalai", "Karthigai Deepam lit under count necklaces", "PTI"),
    (36, "SEA", "Bangkok", "Thailand to ban Myanmar mining chemicals", "Reuters"),
    (37, "SEA", "Ream", "Chinese radar spotted at Cambodian naval base", "SCMP"),
    (38, "EA", "Shanghai", "Composite jumps 3.73%, Hang Seng up 2.1%", "CNBC"),
    (39, "EA", "Tokyo", "Births rise for first time in 11 years", "Japan Times"),
    (40, "EA", "Gwangju", "South Korea breaks ground on major AI centre", "Yonhap"),
    (41, "OC", "Christchurch", "Akash Deep five-for, NZ out for 356", "Sportsstar"),
    (42, "OC", "Canberra", "Matildas beat Colombia 3–1 in Coffs's 150th", "ABC"),
    (43, "WO", "Geneva", "Gukesh–Sindarov Game 4 drawn, 2–2", "Sportsstar"),
    (44, "WO", "Davis Cup", "Spain beat Britain, reach final", "AP"),
]

CHIPS = [("EUROPE", "9", "EU"), ("MIDDLE EAST", "6", "ME"),
         ("LATIN AM.", "6", "LA"), ("N. AMERICA", "5", "NA"),
         ("E. ASIA", "4", "EA"), ("AFRICA", "4", "AF"),
         ("SE ASIA", "3", "SEA"), ("OCEANIA", "3", "OC"),
         ("S. ASIA", "2", "SA"), ("WORLD", "2", "WO")]

UTC_STRIP = ("01:24 Houthi missile intercepted · 04:33 Kunar depot blast · "
             "06:29 Drones hit Kyiv · 09:42 Myanmar strike reported · "
             "11:30 Kerch bridge attacked · 13:30 Albanian lands in Mexico City")

NUMBERS = [
    ("1,246", "drones Russia says it downed"),
    ("$13.1bn", "US Black Friday online spend, a record"),
    ("110", "hurt in the Kunar school blast"),
    ("~1,000", "rescued off Crete in one day"),
    ("$91", "Brent crude, near a barrel"),
    ("12 yrs", "Labor rule in Victoria ends"),
]

MAP_PINS = [(1, "Asadabad"), (2, "Taipei"), (3, "Melbourne"), (4, "Magway"),
            (5, "Kyiv"), (6, "Gaza City"), (7, "Riyadh"), (8, "New York"),
            (9, "Entebbe"), (10, "Falklands"), (11, "Crete"),
            (12, "New York"), (13, "Peru")]

# pin positions on the map panel (fractions of the map rect)
PIN_XY = {1: (0.66, 0.36), 2: (0.86, 0.45), 3: (0.90, 0.82),
          4: (0.72, 0.52), 5: (0.49, 0.18), 6: (0.52, 0.40),
          7: (0.58, 0.50), 8: (0.25, 0.38), 9: (0.55, 0.62),
          10: (0.30, 0.88), 11: (0.45, 0.32), 12: (0.19, 0.33),
          13: (0.28, 0.66)}


def tag_color(tag):
    return {"OFFICIAL": _hex("15803d"), "CONFIRMED": _hex("1d4ed8"),
            "REPORTED": _hex("b45309"), "CLAIM": _hex("b91c1c")}.get(tag, GREY)


def pill(cv, x, y, s, size, bg, fg):
    w = int(text_w(s, size)) + 10
    h = size + 8
    cv.rect(x, y, w, h, bg)
    draw_text(cv, x + 5, y + 4, s, size, fg, bold=True)
    return w


# ---------------------------------------------------------------- map

def draw_map(cv, x, y, w, h):
    cv.vgrad(x, y, w, h, _hex("bcd9f2"), _hex("8fc0e8"))
    # continents as soft-coloured landmasses with borders
    land = [
        # North America — soft red/pink
        ([(0.03, 0.22), (0.10, 0.10), (0.20, 0.08), (0.28, 0.16),
          (0.26, 0.30), (0.18, 0.42), (0.10, 0.40), (0.04, 0.32)],
         REG["NA"][1], _shade(REG["NA"][0], 0.7)),
        # South America — soft yellow-green
        ([(0.24, 0.52), (0.30, 0.48), (0.36, 0.54), (0.35, 0.70),
          (0.30, 0.86), (0.26, 0.72), (0.23, 0.60)], _hex("e9f5b8"),
         _hex("8a9a3b")),
        # Europe — soft blue
        ([(0.44, 0.14), (0.50, 0.10), (0.56, 0.13), (0.55, 0.22),
          (0.50, 0.26), (0.45, 0.22)], REG["EU"][1], _shade(REG["EU"][0], 0.7)),
        # Africa — soft orange
        ([(0.46, 0.34), (0.54, 0.30), (0.60, 0.36), (0.58, 0.52),
          (0.53, 0.66), (0.48, 0.58), (0.45, 0.44)], REG["AF"][1],
         _shade(REG["AF"][0], 0.7)),
        # Middle East — soft tan
        ([(0.56, 0.30), (0.62, 0.28), (0.65, 0.36), (0.60, 0.42),
          (0.56, 0.38)], REG["ME"][1], _shade(REG["ME"][0], 0.7)),
        # Asia — soft greens/purples
        ([(0.62, 0.12), (0.72, 0.08), (0.86, 0.12), (0.94, 0.22),
          (0.90, 0.34), (0.80, 0.40), (0.70, 0.36), (0.64, 0.26)],
         _hex("e3f2d5"), _hex("5b8a4a")),
        # SE Asia islands — soft teal
        ([(0.74, 0.46), (0.80, 0.44), (0.84, 0.50), (0.78, 0.54),
          (0.73, 0.50)], REG["SEA"][1], _shade(REG["SEA"][0], 0.7)),
        # Oceania — soft teal
        ([(0.86, 0.72), (0.92, 0.70), (0.96, 0.76), (0.92, 0.84),
          (0.87, 0.80)], REG["OC"][1], _shade(REG["OC"][0], 0.7)),
    ]
    for shape, fillc, bord in land:
        pts = [(x + fx * w, y + fy * h) for fx, fy in shape]
        cv.poly(pts, fillc)
        for i in range(len(pts)):
            ax, ay = pts[i]
            bx, by = pts[(i + 1) % len(pts)]
            cv.line(ax, ay, bx, by, bord, 2)
    # equator hint
    cv.line(x, y + h // 2, x + w, y + h // 2, _hex("ffffff"), 1)
    # numbered red pins, white numbers, always on land
    for n, _name in MAP_PINS:
        fx, fy = PIN_XY[n]
        px, py = int(x + fx * w), int(y + fy * h)
        cv.disc(px, py, 8, RED2)
        cv.disc(px, py, 8, RED2)
        cv.ring(px, py, 8, 1, _hex("ffffff"))
        s = str(n)
        draw_text(cv, px - text_w(s, 9) / 2, py - 5, s, 9, _hex("ffffff"),
                  bold=True)


# ---------------------------------------------------------------- layout

def build():
    cv = Canvas(W, H, PAPER)
    cv.fill(0, 0, W, H, PAPER)
    mx = 10  # side margin

    # ---- top strip
    cv.fill(0, 0, W, 20, NAVY)
    draw_text(cv, mx, 4, "THE WORLD IN ONE DAY", 13, _hex("ffffff"), bold=True)
    r = "44 STORIES · 10 REGIONS · 13 DRAWN SCENES · 18 SOURCES — EVERY ONE FROM SATURDAY 28 NOVEMBER 2026"
    draw_text(cv, W - mx - text_w(r, 10), 5, r, 10, _hex("ffd23f"), bold=True)

    # ---- masthead
    draw_text_c(cv, W // 2, 22, "Saturday 28 November 2026", 38, INK, bold=True)
    cv.line(mx, 64, W - mx, 64, INK, 2)
    sub = ("A blast beside an Afghan school kills 10 · Taiwan and Victoria vote · "
           "Black Friday takings hit a record $13.1bn")
    fs = fit_size(sub, 15, W - 2 * mx)
    draw_text_c(cv, W // 2, 68, sub, fs, RED, bold=True)

    # ---- region chips
    cx = mx
    cy = 87
    for name, n, key in CHIPS:
        label = name + " " + n
        w = int(text_w(label, 12)) + 12
        cv.rect(cx, cy, w, 18, REG[key][0])
        draw_text(cv, cx + 6, cy + 3, label, 12, _hex("ffffff"), bold=True)
        cx += w + 4

    # ---- navy UTC strip (one line, auto-fit)
    cv.fill(0, 109, W, 18, NAVY2)
    utc = "UTC · " + UTC_STRIP
    fs = fit_size(utc, 10, W - 2 * mx)
    draw_text(cv, mx, 112, utc, fs, _hex("ffffff"))

    # ---- heroes + Day in Numbers
    hy = 131
    hcard = 210
    hcol = (W - 2 * mx - 176 - 16) // 3
    scene_h = 50
    for i, (num, place, kick, head, body, why, src, tag, badge) in enumerate(HEROES):
        x = mx + i * (hcol + 8)
        cv.frame(x, hy, hcol, hcard, LINE, 1)
        cv.fill(x + 1, hy + 1, hcol - 2, scene_h, PAPER2)
        SCENES[num - 1](cv, x + 1, hy + 1, hcol - 2, scene_h)
        cv.disc(x + 14, hy + 14, 10, RED2)
        draw_text(cv, x + 14 - text_w(str(num), 12) / 2, hy + 8, str(num), 12,
                  _hex("ffffff"), bold=True)
        bw = int(text_w(badge, 10)) + 10
        cv.rect(x + hcol - bw - 4, hy + 5, bw, 16, INK)
        draw_text(cv, x + hcol - bw + 1, hy + 8, badge, 10, _hex("ffd23f"),
                  bold=True)
        ty = hy + scene_h + 5
        draw_text(cv, x + 6, ty, place + " · " + kick, 12, RED, bold=True)
        ty += 15
        ty = draw_para(cv, x + 6, ty, head, 15, INK, hcol - 12, lh=20,
                       bold=True, maxlines=3)
        ty += 2
        ty = draw_para(cv, x + 6, ty, body, 12, INK, hcol - 12, lh=16,
                       maxlines=2)
        ty += 2
        draw_text(cv, x + 6, ty, "WHY IT MATTERS", 10, RED, bold=True)
        ty += 11
        wfs = fit_size(why, 11, hcol - 12)
        draw_text(cv, x + 6, ty, why, wfs, _hex("3a352a"))
        draw_text(cv, x + 6, hy + hcard - 15, src, 11, GREY, bold=True)
        tw = int(text_w(tag, 10)) + 8
        cv.rect(x + hcol - tw - 6, hy + hcard - 17, tw, 14, tag_color(tag))
        draw_text(cv, x + hcol - tw - 1, hy + hcard - 14, tag, 10,
                  _hex("ffffff"), bold=True)

    # Day in Numbers sidebar: 2 columns x 3 rows
    sx = W - mx - 176
    cv.fill(sx, hy, 176, hcard, NAVY)
    draw_text(cv, sx + 8, hy + 8, "THE DAY IN NUMBERS", 13, _hex("ffd23f"),
              bold=True)
    for k, (big, small) in enumerate(NUMBERS):
        col, row = k % 2, k // 2
        bx = sx + 8 + col * 88
        by = hy + 30 + row * 60
        draw_text(cv, bx, by, big, 16, _hex("ffffff"), bold=True)
        draw_para(cv, bx, by + 19, small, 9.5, _hex("dbeafe"), 82, lh=12,
                  maxlines=3)
        if row < 2:
            cv.line(sx + 8, by + 56, sx + 168, by + 56, _hex("33507e"), 1)

    # ---- mediums, two rows of five
    my = 347
    mcol = (W - 2 * mx - 4 * 6) // 5
    mscene = 36
    mcard = 148
    for row in range(2):
        for col in range(5):
            num, place, kick, head, body, src, tag, badge = MEDIUMS[row * 5 + col]
            x = mx + col * (mcol + 6)
            y = my + row * (mcard + 6)
            cv.frame(x, y, mcol, mcard, LINE, 1)
            cv.fill(x + 1, y + 1, mcol - 2, mscene, PAPER2)
            SCENES[num - 1](cv, x + 1, y + 1, mcol - 2, mscene)
            cv.disc(x + 12, y + 12, 9, RED2)
            draw_text(cv, x + 12 - text_w(str(num), 11) / 2, y + 7, str(num),
                      11, _hex("ffffff"), bold=True)
            bw = int(text_w(badge, 9)) + 8
            cv.rect(x + mcol - bw - 3, y + 4, bw, 14, INK)
            draw_text(cv, x + mcol - bw + 1, y + 7, badge, 9, _hex("ffd23f"),
                      bold=True)
            ty = y + mscene + 4
            draw_text(cv, x + 5, ty, place + " · " + kick, 11, RED, bold=True)
            ty += 13
            ty = draw_para(cv, x + 5, ty, head, 13, INK, mcol - 10, lh=17,
                           bold=True, maxlines=3)
            ty += 2
            draw_para(cv, x + 5, ty, body, 11, INK, mcol - 10, lh=14,
                      maxlines=2)
            draw_text(cv, x + 5, y + mcard - 13, src, 10, GREY, bold=True)
            tw = int(text_w(tag, 9)) + 7
            cv.rect(x + mcol - tw - 5, y + mcard - 15, tw, 13, tag_color(tag))
            draw_text(cv, x + mcol - tw - 1, y + mcard - 12, tag, 9,
                      _hex("ffffff"), bold=True)

    # ---- ALSO list, two even columns, colourful per country
    ay = 655
    draw_text(cv, mx, ay, "ALSO ON SATURDAY 28 NOVEMBER — 31 MORE STORIES, BY REGION",
              15, INK, bold=True)
    cv.line(mx, ay + 19, W - mx, ay + 19, INK, 2)
    ly = ay + 25
    row_h = 14
    col_w = (W - 2 * mx - 8) // 2
    cols = [ALSO[:16], ALSO[16:]]
    for ci, items in enumerate(cols):
        x = mx + ci * (col_w + 8)
        for ri, (num, key, city, head, src) in enumerate(items):
            y = ly + ri * row_h
            chip, tint = REG[key]
            cv.fill(x, y, col_w, row_h - 1, tint)
            cv.fill(x, y, 5, row_h - 1, chip)
            cv.disc(x + 16, y + 7, 8, chip)
            ns = str(num)
            draw_text(cv, x + 16 - text_w(ns, 8) / 2, y + 3, ns, 8,
                      _hex("ffffff"), bold=True)
            line = city + ": " + head + " (" + src + ")"
            fs = 12.5
            while fs > 10 and text_w(line, fs) > col_w - 30:
                fs -= 0.5
            draw_text(cv, x + 27, y + 1, line, fs, INK)

    # ---- bottom block: map left, date check right, legend + how-sure below
    by = 908
    draw_text(cv, mx, by, "WHERE IT HAPPENED", 14, INK, bold=True)
    still = ("STILL TO COME (UTC): Spain votes Sun 29 Nov · Estonia closes "
             "Russia crossings 1 Dec · Thailand mining-chemical ban 30 Nov")
    sfs = fit_size(still, 9, W - mx - 220)
    draw_text(cv, W - mx - text_w(still, sfs), by + 2, still, sfs, RED,
              bold=True)
    map_w, map_h = 560, 64
    draw_map(cv, mx, by + 18, map_w, map_h)
    cv.frame(mx, by + 18, map_w, map_h, LINE, 1)
    leg = " · ".join(str(n) + " " + nm for n, nm in MAP_PINS)
    lfs = fit_size(leg, 9, W - 2 * mx)
    draw_text(cv, mx, by + 18 + map_h + 2, leg, lfs, INK)

    rx = mx + map_w + 12
    rw = W - mx - rx
    cv.frame(rx, by + 18, rw, map_h, RED, 1)
    draw_text(cv, rx + 5, by + 21, "DATE CHECK — NOT ON THIS PAGE", 10, RED,
              bold=True)
    draw_para(cv, rx + 5, by + 34,
              "US strikes Pacific Anchor Fri 27 Nov · Kenya cult verdict Fri 27 Nov · Germany EU budget Fri 27 Nov · ICJ Rohingya ruling 21 Nov · $6.3bn crypto theft 29 Oct · Norse Atlantic filing Fri 27 Nov · Mercury sunk off FL by a storm in Nov · Niger attack Fri 21 Nov",
              8.5, INK, rw - 10, lh=11, maxlines=4)

    hs = ("HOW SURE — OFFICIAL an authority's own word on count · CONFIRMED two or "
          "more sources · REPORTED one named outlet · CLAIM one side's word, "
          "unverified — Every story happened on or was first reported on "
          "Saturday 28 November 2026 (UTC). Sources are drawn, not printed.")
    hfs = fit_size(hs, 8.5, W - 2 * mx)
    draw_para(cv, mx, by + 18 + map_h + 2 + 11, hs, hfs, INK, W - 2 * mx,
              lh=9, maxlines=2)
    return cv


def main():
    outdir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(outdir, exist_ok=True)
    data = build().png_bytes()
    with open(os.path.join(outdir, "entry.png"), "wb") as f:
        f.write(data)


if __name__ == "__main__":
    main()
