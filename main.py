#!/usr/bin/env python3
"""Saturday 28 November 2026 - The World in One Day (Sum 28 rev2 fix6).
Stdlib-only single-file renderer. Own solid-filled serif bitmap font:
every glyph is a 6x9 grid of filled blocks, stems two blocks wide, flat
serif feet, no hollow or outline strokes anywhere. Deterministic PNG.
Writes entry.png into the directory named by $OUTPUT (default /output).
"""
import os
import struct
import zlib

W, H = 1024, 1024
PAPER = (246, 241, 227)
INK = (17, 17, 17)
RED = (178, 34, 34)
NAVY = (16, 42, 90)
GREY = (90, 86, 76)

# Region palette (chip colour, tint, dark shade)
REG = {
    "EUROPE": ((52, 96, 168), (219, 231, 245)),
    "MIDEAST": ((168, 92, 32), (245, 228, 210)),
    "LATAM": ((34, 139, 92), (210, 240, 224)),
    "NAMER": ((150, 52, 120), (242, 216, 236)),
    "EASIA": ((178, 34, 34), (245, 214, 214)),
    "AFRICA": ((204, 122, 0), (248, 232, 204)),
    "SEASIA": ((0, 130, 130), (205, 238, 238)),
    "OCEANIA": ((90, 120, 190), (220, 228, 248)),
    "SASIA": ((120, 90, 160), (232, 222, 246)),
    "WORLD": ((90, 90, 90), (228, 228, 228)),
}

# ---------------------------------------------------------------- font
# 6 wide x 9 tall. Row 7 is the baseline, row 8 the descender row.
# '#' = solid filled block. Stems are 2 blocks wide; caps carry flat
# top/bottom bars (serif feet). Lowercase t has a straight stem, a
# crossbar and a foot; f has a top hook and rises higher. E has a
# bottom bar, F has none. p has a bowl plus a descender stem; n has
# none. a is a double-storey a, clearly not o.
FONT = {
"A": ("..##..", ".#..#.", "##..##", "##..##", "######", "##..##", "##..##", "##..##", "......"),
"B": ("#####.", "##..##", "##..##", "#####.", "##..##", "##..##", "##..##", "#####.", "......"),
"C": (".####.", "##..##", "##....", "##....", "##....", "##....", "##..##", ".####.", "......"),
"D": ("####..", "##..##", "##..##", "##..##", "##..##", "##..##", "##..##", "####..", "......"),
"E": ("######", "##....", "##....", "#####.", "##....", "##....", "##....", "######", "......"),
"F": ("######", "##....", "##....", "#####.", "##....", "##....", "##....", "##....", "......"),
"G": (".####.", "##..##", "##....", "##.###", "##..##", "##..##", "##..##", ".####.", "......"),
"H": ("##..##", "##..##", "##..##", "######", "##..##", "##..##", "##..##", "###.##", "......"),
"I": ("######", "...##.", "...##.", "...##.", "...##.", "...##.", "...##.", "######", "......"),
"J": ("..####", "....##", "....##", "....##", "....##", "##..##", "##..##", ".####.", "......"),
"K": ("##..##", "##..##", "##.##.", "####..", "##.##.", "##..##", "##..##", "##..##", "......"),
"L": ("##....", "##....", "##....", "##....", "##....", "##....", "##....", "######", "......"),
"M": ("##..##", "###.##", "##.###", "##..##", "##..##", "##..##", "##..##", "###.##", "......"),
"N": ("##..##", "###.##", "##.###", "##..##", "##..##", "##..##", "##..##", "###.##", "......"),
"O": (".####.", "##..##", "##..##", "##..##", "##..##", "##..##", "##..##", ".####.", "......"),
"P": ("#####.", "##..##", "##..##", "#####.", "##....", "##....", "##....", "##....", "......"),
"Q": (".####.", "##..##", "##..##", "##..##", "##..##", "##.###", "##..##", ".####.", "....##"),
"R": ("#####.", "##..##", "##..##", "#####.", "##.##.", "##..##", "##..##", "##..##", "......"),
"S": (".####.", "##..##", "##....", ".####.", "....##", "##..##", "##..##", ".####.", "......"),
"T": ("######", "...##.", "...##.", "...##.", "...##.", "...##.", "...##.", "...##.", "......"),
"U": ("##..##", "##..##", "##..##", "##..##", "##..##", "##..##", "##..##", ".####.", "......"),
"V": ("##..##", "##..##", "##..##", "##..##", "##..##", ".#..#.", ".#..#.", "..##..", "......"),
"W": ("##..##", "##..##", "##..##", "##..##", "##.###", "###.##", ".####.", "..##..", "......"),
"X": ("##..##", "##..##", ".#..#.", "..##..", "..##..", ".#..#.", "##..##", "##..##", "......"),
"Y": ("##..##", "##..##", "##..##", ".#..#.", "..##..", "..##..", "...##.", "...##.", "......"),
"Z": ("######", "....##", "...##.", "..##..", "..##..", ".##...", "##....", "######", "......"),
"a": ("......", "......", ".####.", "....##", ".#####", "##..##", "##..##", ".#####", "......"),
"b": ("##....", "##....", "#####.", "##..##", "##..##", "##..##", "##..##", "#####.", "......"),
"c": ("......", "......", ".####.", "##..##", "##....", "##....", "##..##", ".####.", "......"),
"d": ("....##", "....##", ".#####", "##..##", "##..##", "##..##", "##..##", ".#####", "......"),
"e": ("......", "......", ".####.", "##..##", "######", "##....", "##..##", ".####.", "......"),
"f": (".####.", "##....", "##....", "######", "##....", "##....", "##....", "##....", "......"),
"g": ("......", "......", ".#####", "##..##", "##..##", "##..##", ".#####", "....##", ".####."),
"h": ("##....", "##....", "#####.", "##..##", "##..##", "##..##", "##..##", "##..##", "......"),
"i": ("......", ".##...", "......", ".##...", ".##...", ".##...", ".##...", ".##...", "......"),
"j": ("......", "...##.", "......", "...##.", "...##.", "...##.", "...##.", "##.##.", ".####."),
"k": ("##....", "##....", "##..##", "##.##.", "####..", "##.##.", "##..##", "##..##", "......"),
"l": (".##...", ".##...", ".##...", ".##...", ".##...", ".##...", ".##...", ".##...", "......"),
"m": ("......", "......", "##.###", "###.##", "##..##", "##..##", "##..##", "##..##", "......"),
"n": ("......", "......", "#####.", "##..##", "##..##", "##..##", "##..##", "##..##", "......"),
"o": ("......", "......", ".####.", "##..##", "##..##", "##..##", "##..##", ".####.", "......"),
"p": ("......", "......", "#####.", "##..##", "##..##", "##..##", "#####.", "##....", "##...."),
"q": ("......", "......", ".#####", "##..##", "##..##", "##..##", ".#####", "....##", "....##"),
"r": ("......", "......", "##.##.", "###.##", "##....", "##....", "##....", "##....", "......"),
"s": ("......", "......", ".####.", "##....", ".####.", "....##", "##..##", ".####.", "......"),
"t": ("......", ".##...", ".##...", "######", ".##...", ".##...", ".##...", ".####.", "......"),
"u": ("......", "......", "##..##", "##..##", "##..##", "##..##", "##..##", ".#####", "......"),
"v": ("......", "......", "##..##", "##..##", "##..##", "##..##", ".#..#.", "..##..", "......"),
"w": ("......", "......", "##..##", "##..##", "##..##", "##.###", "###.##", ".####.", "......"),
"x": ("......", "......", "##..##", "##..##", ".#..#.", "..##..", "##..##", "##..##", "......"),
"y": ("......", "......", "##..##", "##..##", "##..##", ".#####", "....##", ".####.", "......"),
"z": ("......", "......", "######", "....##", "...##.", "..##..", ".##...", "######", "......"),
"0": (".####.", "##..##", "##..##", "##..##", "##..##", "##..##", "##..##", ".####.", "......"),
"1": ("..##..", ".###..", "..##..", "..##..", "..##..", "..##..", "..##..", "######", "......"),
"2": (".####.", "##..##", "....##", "...##.", "..##..", ".##...", "##....", "######", "......"),
"3": ("#####.", "....##", "....##", ".####.", "....##", "....##", "##..##", ".####.", "......"),
"4": ("##..##", "##..##", "##..##", "######", "....##", "....##", "....##", "....##", "......"),
"5": ("######", "##....", "#####.", "....##", "....##", "##..##", "##..##", ".####.", "......"),
"6": (".####.", "##....", "##....", "#####.", "##..##", "##..##", "##..##", ".####.", "......"),
"7": ("######", "....##", "...##.", "...##.", "..##..", "..##..", "..##..", "..##..", "......"),
"8": (".####.", "##..##", "##..##", ".####.", "##..##", "##..##", "##..##", ".####.", "......"),
"9": (".####.", "##..##", "##..##", "##..##", ".#####", "....##", "....##", ".####.", "......"),
" ": ("......", "......", "......", "......", "......", "......", "......", "......", "......"),
".": ("......", "......", "......", "......", "......", "......", "......", ".##...", "......"),
",": ("......", "......", "......", "......", "......", "......", "......", ".##...", ".#...."),
":": ("......", "......", ".##...", ".##...", "......", "......", ".##...", ".##...", "......"),
";": ("......", "......", ".##...", ".##...", "......", "......", ".##...", ".##...", ".#...."),
"'": (".##...", ".##...", ".#....", "......", "......", "......", "......", "......", "......"),
'"': (".##.##", ".##.##", ".##.##", "......", "......", "......", "......", "......", "......"),
"-": ("......", "......", "......", "......", ".####.", "......", "......", "......", "......"),
"/": ("....##", "...##.", "...##.", "..##..", "..##..", ".##...", ".##...", "##....", "......"),
"(": ("...##.", "..##..", ".##...", ".##...", ".##...", ".##...", "..##..", "...##.", "......"),
")": (".##...", "..##..", "...##.", "...##.", "...##.", "...##.", "..##..", ".##...", "......"),
"%": ("##..##", "##..##", "....##", "...##.", "..##..", ".##...", "##..##", "##..##", "......"),
"$": ("..##..", ".####.", "##.##.", "..###.", ".##.##", ".####.", "..##..", "......", "......"),
"+": ("......", "......", "..##..", "..##..", "######", "..##..", "..##..", "......", "......"),
"=": ("......", "......", "......", "######", "......", "######", "......", "......", "......"),
"?": (".####.", "##..##", "....##", "...##.", "..##..", "......", "..##..", "..##..", "......"),
"!": ("..##..", "..##..", "..##..", "..##..", "..##..", "..##..", "......", "..##..", "......"),
"#": (".##.##", ".##.##", "######", ".##.##", ".##.##", "######", ".##.##", ".##.##", "......"),
"*": ("......", "..##..", ".####.", "######", ".####.", "..##..", "......", "......", "......"),
"_": ("......", "......", "......", "......", "......", "......", "......", "......", "######"),
}
BULLET = ("......", "......", "......", ".####.", ".####.", ".####.", "......", "......", "......")
EMDASH = ("......", "......", "......", "......", "######", "......", "......", "......", "......")

# ---------------------------------------------------------------- canvas
class Canvas:
    def __init__(self, w, h, bg):
        self.w, self.h = w, h
        self.px = bytearray(bg[0] for _ in range(0))  # placeholder, replaced below
        self.buf = bytearray(w * h * 3)
        for i in range(w * h):
            self.buf[i * 3] = bg[0]
            self.buf[i * 3 + 1] = bg[1]
            self.buf[i * 3 + 2] = bg[2]

    def rect(self, x, y, w, h, c):
        x0, y0 = max(0, x), max(0, y)
        x1, y1 = min(self.w, x + w), min(self.h, y + h)
        if x1 <= x0 or y1 <= y0:
            return
        r, g, b = c
        for yy in range(y0, y1):
            base = (yy * self.w + x0) * 3
            for xx in range(x0, x1):
                o = base + (xx - x0) * 3
                self.buf[o] = r
                self.buf[o + 1] = g
                self.buf[o + 2] = b

    def hline(self, x, y, w, c):
        self.rect(x, y, w, 1, c)

    def vline(self, x, y, h, c):
        self.rect(x, y, 1, h, c)

    def circle(self, cx, cy, r, c):
        for yy in range(cy - r, cy + r + 1):
            for xx in range(cx - r, cx + r + 1):
                if (xx - cx) ** 2 + (yy - cy) ** 2 <= r * r:
                    if 0 <= xx < self.w and 0 <= yy < self.h:
                        o = (yy * self.w + xx) * 3
                        self.buf[o] = c[0]
                        self.buf[o + 1] = c[1]
                        self.buf[o + 2] = c[2]

    def poly(self, pts, c):
        # Scanline fill of a simple polygon.
        if len(pts) < 3:
            return
        ys = [p[1] for p in pts]
        for yy in range(max(0, min(ys)), min(self.h, max(ys) + 1)):
            xs = []
            n = len(pts)
            for i in range(n):
                x1, y1 = pts[i]
                x2, y2 = pts[(i + 1) % n]
                if (y1 <= yy < y2) or (y2 <= yy < y1):
                    t = (yy - y1) / (y2 - y1)
                    xs.append(x1 + t * (x2 - x1))
            xs.sort()
            for k in range(0, len(xs) - 1, 2):
                self.rect(int(xs[k]), yy, max(1, int(xs[k + 1]) - int(xs[k])), 1, c)

    def png_bytes(self):
        raw = bytearray()
        stride = self.w * 3
        for yy in range(self.h):
            raw.append(0)
            raw += self.buf[yy * stride:(yy + 1) * stride]
        comp = zlib.compress(bytes(raw), 9)

        def chunk(tag, data):
            out = struct.pack(">I", len(data)) + tag + data
            out += struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
            return out

        ihdr = struct.pack(">IIBBBBB", self.w, self.h, 8, 2, 0, 0, 0)
        return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
                + chunk(b"IDAT", comp) + chunk(b"IEND", b""))

# ---------------------------------------------------------------- text
def glyph_rows(ch):
    if ch == "\u2022":
        return BULLET
    if ch == "\u2014":
        return EMDASH
    return FONT.get(ch, FONT[" "])

def text_w(s, sc):
    return len(s) * 7 * sc

def draw_text(cv, x, y, s, c, txt):
    """Draw solid filled glyphs. (x, y) = top-left of the cap row."""
    cx = x
    for ch in txt:
        rows = glyph_rows(ch)
        for ry in range(9):
            row = rows[ry]
            for rx in range(6):
                if row[rx] == "#":
                    cv.rect(cx + rx * s, y + ry * s, s, s, c)
        cx += 7 * s
    return cx - x

def text_center(cv, cx, y, s, c, txt):
    draw_text(cv, cx - text_w(txt, s) // 2, y, s, c, txt)

def wrap(txt, maxw, sc):
    words = txt.split(" ")
    lines, cur = [], ""
    for wd in words:
        trial = wd if not cur else cur + " " + wd
        if text_w(trial, sc) <= maxw:
            cur = trial
        else:
            if cur:
                lines.append(cur)
            cur = wd
    if cur:
        lines.append(cur)
    return lines

def fit_lines(lines, maxw, sc):
    for ln in lines:
        if text_w(ln, sc) > maxw:
            raise ValueError("line too wide: %r" % ln)

def para(cv, x, y, maxw, sc, c, txt, lh):
    lines = wrap(txt, maxw, sc)
    fit_lines(lines, maxw, sc)
    for i, ln in enumerate(lines):
        draw_text(cv, x, y + i * lh, sc, c, ln)
    return y + len(lines) * lh

# ---------------------------------------------------------------- scenes
def shade(c, f):
    return (max(0, min(255, int(c[0] * f))),
            max(0, min(255, int(c[1] * f))),
            max(0, min(255, int(c[2] * f))))

def sky(cv, x, y, w, h, top, bot):
    # Vertical gradient in bands, plus a pale sun and two clouds.
    bands = 6
    for i in range(bands):
        t = i / (bands - 1)
        c = tuple(int(top[k] + (bot[k] - top[k]) * t) for k in range(3))
        cv.rect(x, y + i * h // bands, w, h // bands + 1, c)

def cloud(cv, x, y, s, c=(255, 255, 255)):
    cv.rect(x, y + 2 * s, 10 * s, 3 * s, c)
    cv.rect(x + 2 * s, y, 5 * s, 2 * s, c)
    cv.rect(x + 7 * s, y + s, 3 * s, 2 * s, c)

def sun(cv, x, y, r):
    cv.circle(x, y, r, (255, 214, 90))
    cv.circle(x, y, max(1, r - 3), (255, 232, 150))

def ground(cv, x, y, w, h, c):
    cv.rect(x, y, w, h, c)

def building(cv, x, y, w, h, face, side, roof, lit):
    """3D block: lit face, darker side face at least 6px wide, roof slab,
    lit windows, cast shadow on the ground line below."""
    sd = 6
    cv.rect(x + 3, y + h, w + sd, 3, (0, 0, 0))  # cast shadow
    cv.rect(x + w, y + 4, sd, h - 4, side)       # side face
    cv.poly([(x + w, y + 4), (x + w + sd, y), (x + w + sd, y + 4),
             (x + w, y + 8)], side)
    cv.rect(x, y, w, h, face)                    # front face
    cv.rect(x, y, w, 4, roof)                    # roof slab
    cv.rect(x, y, w, 1, shade(roof, 1.25))
    # windows: lit grid
    wx, wy = x + 4, y + 8
    while wy + 5 < y + h - 2:
        xx = wx
        while xx + 4 < x + w - 2:
            cv.rect(xx, wy, 4, 5, lit)
            xx += 8
        wy += 9

def tree(cv, x, y, s):
    cv.rect(x + s, y + 3 * s, s, 3 * s, (110, 72, 30))
    cv.circle(x + 2 * s, y + 2 * s, 3 * s, (46, 125, 60))
    cv.circle(x + s, y + s, 2 * s, (80, 165, 90))

def person(cv, x, y, c):
    cv.circle(x, y, 2, (40, 30, 25))
    cv.rect(x - 2, y + 2, 4, 6, c)
    cv.rect(x - 2, y + 8, 2, 5, (30, 30, 40))
    cv.rect(x, y + 8, 2, 5, (30, 30, 40))

def blast(cv, cx, cy, r):
    # Grey smoke cloud dominant, hot orange core low and small, so the
    # blast reads as an explosion, not a sun.
    cv.circle(cx - r // 2, cy - r // 2, r // 2, (110, 110, 110))
    cv.circle(cx + r // 2, cy - r // 2, r // 3, (90, 90, 90))
    cv.circle(cx, cy - r // 2, r // 3, (140, 140, 140))
    cv.circle(cx - r // 3, cy, r // 2, (150, 150, 150))
    cv.circle(cx + r // 3, cy, r // 2, (130, 130, 130))
    cv.circle(cx, cy + r // 4, r // 2, (255, 170, 40))
    cv.circle(cx, cy + r // 4, r // 3, (255, 215, 110))

def scene_box(cv, x, y, w, h):
    cv.rect(x, y, w, h, (0, 0, 0))
    cv.rect(x + 1, y + 1, w - 2, h - 2, (255, 255, 255))

def scene_school(cv, x, y, w, h):
    sky(cv, x + 1, y + 1, w - 2, h - 2, (168, 205, 235), (232, 240, 245))
    sun(cv, x + 34, y + 14, 7)
    cloud(cv, x + 12, y + 8, 1)
    ground(cv, x + 1, y + h - 16, w - 2, 15, (150, 190, 120))
    building(cv, x + 10, y + h - 52, 52, 36, (240, 225, 190), (170, 140, 95),
             (178, 60, 50), (255, 240, 170))
    building(cv, x + 68, y + h - 44, 40, 28, (225, 215, 200), (150, 135, 115),
             (120, 120, 130), (200, 225, 245))
    blast(cv, x + w - 34, y + h - 34, 16)
    tree(cv, x + w - 62, y + h - 26, 2)
    person(cv, x + 30, y + h - 26, (178, 34, 34))
    person(cv, x + 44, y + h - 26, (16, 42, 90))

def scene_city(cv, x, y, w, h, palette):
    sky(cv, x + 1, y + 1, w - 2, h - 2, (150, 190, 228), (228, 238, 248))
    sun(cv, x + 18, y + 12, 6)
    cloud(cv, x + w - 52, y + 8, 1)
    ground(cv, x + 1, y + h - 12, w - 2, 11, (120, 125, 130))
    hs = [52, 68, 44, 60, 38]
    xx = x + 6
    for i, bh in enumerate(hs):
        face, side = palette[i % len(palette)]
        building(cv, xx, y + h - 12 - bh, 34, bh, face, side,
                 (70, 70, 85), (255, 235, 150))
        xx += 38
    tree(cv, x + w - 24, y + h - 22, 2)
    person(cv, x + 16, y + h - 22, (178, 34, 34))
    person(cv, x + 26, y + h - 22, (16, 42, 90))

def scene_taipei(cv, x, y, w, h):
    sky(cv, x + 1, y + 1, w - 2, h - 2, (150, 190, 228), (228, 238, 248))
    sun(cv, x + 18, y + 12, 6)
    cloud(cv, x + w - 52, y + 8, 1)
    ground(cv, x + 1, y + h - 12, w - 2, 11, (120, 125, 130))
    base = y + h - 12
    # stepped landmark tower in the centre, with a darker side face
    cx = x + w // 2
    cv.rect(cx - 16, base - 64, 32, 64, (90, 110, 150))
    cv.rect(cx + 16, base - 60, 6, 60, (60, 75, 110))
    cv.rect(cx - 12, base - 76, 24, 12, (110, 130, 170))
    cv.rect(cx - 8, base - 86, 16, 10, (130, 150, 190))
    cv.rect(cx - 1, base - 96, 2, 10, (60, 60, 70))
    for wy in range(base - 60, base - 6, 9):
        for wx in (cx - 12, cx - 4, cx + 4):
            cv.rect(wx, wy, 5, 5, (255, 235, 150))
    for bx, bh in [(8, 40), (52, 52), (168, 46), (200, 34)]:
        building(cv, x + bx, base - bh, 30, bh, (150, 165, 190),
                 (100, 115, 140), (70, 70, 85), (255, 235, 150))
    tree(cv, x + w - 24, y + h - 22, 2)
    person(cv, x + 16, y + h - 22, (178, 34, 34))
    person(cv, x + 26, y + h - 22, (16, 42, 90))

def scene_parliament(cv, x, y, w, h):
    sky(cv, x + 1, y + 1, w - 2, h - 2, (170, 200, 230), (235, 240, 245))
    cloud(cv, x + 14, y + 8, 1)
    ground(cv, x + 1, y + h - 14, w - 2, 13, (140, 180, 110))
    # classical hall: columns + pediment + dome, with side face
    cv.rect(x + 30, y + h - 46, 150, 32, (235, 225, 205))
    cv.rect(x + 180, y + h - 46, 8, 32, (180, 165, 140))
    cv.poly([(x + 30, y + h - 46), (x + 105, y + h - 66),
             (x + 180, y + h - 46)], (200, 60, 55))
    cv.poly([(x + 105, y + h - 66), (x + 118, y + h - 66),
             (x + 118, y + h - 46), (x + 105, y + h - 46)], (160, 45, 40))
    for cx in range(x + 38, x + 175, 22):
        cv.rect(cx, y + h - 44, 8, 30, (250, 245, 230))
        cv.rect(cx, y + h - 44, 8, 2, (200, 190, 160))
    cv.circle(x + 105, y + h - 72, 12, (90, 130, 170))
    cv.rect(x + 100, y + h - 72, 10, 4, (60, 90, 130))
    tree(cv, x + 12, y + h - 24, 2)
    tree(cv, x + w - 26, y + h - 24, 2)
    person(cv, x + 60, y + h - 24, (178, 34, 34))
    person(cv, x + 150, y + h - 24, (16, 42, 90))

def scene_strike(cv, x, y, w, h):
    sky(cv, x + 1, y + 1, w - 2, h - 2, (200, 150, 120), (245, 220, 190))
    cloud(cv, x + 10, y + 10, 1, (240, 230, 220))
    ground(cv, x + 1, y + h - 18, w - 2, 17, (120, 160, 100))
    # plane with trail
    cv.poly([(x + 30, y + 22), (x + 62, y + 14), (x + 62, y + 26),
             (x + 30, y + 30)], (60, 70, 90))
    cv.poly([(x + 44, y + 14), (x + 52, y + 6), (x + 56, y + 14)], (90, 100, 120))
    cv.rect(x + 8, y + 18, 24, 3, (255, 255, 255))
    blast(cv, x + w - 40, y + h - 30, 14)
    building(cv, x + 16, y + h - 40, 44, 24, (225, 210, 180), (160, 140, 105),
             (140, 90, 60), (255, 240, 170))
    tree(cv, x + w - 70, y + h - 28, 2)
    person(cv, x + 90, y + h - 28, (178, 34, 34))

def scene_drones(cv, x, y, w, h):
    sky(cv, x + 1, y + 1, w - 2, h - 2, (30, 45, 80), (90, 110, 160))
    # stars + moon
    for sx, sy in [(20, 12), (60, 8), (110, 16), (160, 10), (200, 20)]:
        cv.rect(x + sx, y + sy, 2, 2, (255, 255, 220))
    cv.circle(x + 34, y + 14, 8, (240, 235, 200))
    ground(cv, x + 1, y + h - 14, w - 2, 13, (40, 55, 70))
    # skyline silhouettes with lit windows
    for bx, bh in [(8, 40), (48, 56), (92, 34), (136, 48), (180, 30)]:
        building(cv, x + bx, y + h - 14 - bh, 36, bh, (55, 70, 100),
                 (30, 40, 65), (40, 50, 75), (255, 220, 120))
    # drone dots with trails
    for dx, dy in [(40, 26), (90, 20), (140, 30), (180, 18)]:
        cv.circle(x + dx, y + dy, 3, (255, 120, 60))
        cv.rect(x + dx - 14, y + dy - 1, 12, 2, (255, 180, 120))

def scene_clinic(cv, x, y, w, h):
    sky(cv, x + 1, y + 1, w - 2, h - 2, (170, 205, 235), (235, 242, 248))
    sun(cv, x + 18, y + 12, 6)
    ground(cv, x + 1, y + h - 14, w - 2, 13, (150, 185, 120))
    building(cv, x + 24, y + h - 50, 90, 36, (245, 245, 240), (180, 180, 175),
             (200, 60, 55), (200, 225, 245))
    cv.rect(x + 58, y + h - 46, 6, 14, (200, 40, 40))
    cv.rect(x + 53, y + h - 41, 16, 6, (200, 40, 40))
    building(cv, x + 122, y + h - 40, 48, 26, (225, 225, 215), (165, 165, 155),
             (120, 120, 130), (255, 240, 170))
    tree(cv, x + w - 24, y + h - 24, 2)
    person(cv, x + 40, y + h - 24, (255, 255, 255))
    person(cv, x + 54, y + h - 24, (178, 34, 34))

def scene_missile(cv, x, y, w, h):
    sky(cv, x + 1, y + 1, w - 2, h - 2, (140, 170, 210), (225, 235, 245))
    cloud(cv, x + 12, y + 8, 1)
    ground(cv, x + 1, y + h - 14, w - 2, 13, (130, 140, 135))
    for bx, bh in [(10, 44), (52, 60), (96, 38), (140, 52)]:
        building(cv, x + bx, y + h - 14 - bh, 36, bh, (210, 200, 170),
                 (150, 135, 105), (110, 100, 90), (255, 235, 150))
    # interceptor streaks
    cv.rect(x + 60, y + 12, 90, 3, (255, 120, 40))
    cv.rect(x + 80, y + 22, 70, 2, (255, 180, 90))
    blast(cv, x + 158, y + 14, 9)
    person(cv, x + 30, y + h - 24, (16, 42, 90))

def scene_shop(cv, x, y, w, h):
    sky(cv, x + 1, y + 1, w - 2, h - 2, (150, 190, 230), (235, 240, 248))
    sun(cv, x + 18, y + 12, 6)
    ground(cv, x + 1, y + h - 14, w - 2, 13, (150, 150, 150))
    # storefront with awning stripes and side face
    cv.rect(x + 20, y + h - 48, 120, 34, (245, 240, 225))
    cv.rect(x + 140, y + h - 48, 8, 34, (190, 180, 160))
    for i in range(6):
        cv.rect(x + 20 + i * 20, y + h - 48, 10, 8,
                (200, 50, 50) if i % 2 == 0 else (245, 245, 245))
    cv.rect(x + 34, y + h - 36, 26, 22, (120, 180, 220))
    cv.rect(x + 74, y + h - 36, 26, 22, (120, 180, 220))
    cv.rect(x + 108, y + h - 36, 20, 22, (90, 70, 50))
    # shopping bags + parcels
    for bx, bc in [(x + 160, (200, 50, 50)), (x + 172, (16, 42, 90)),
                   (x + 184, (34, 139, 92))]:
        cv.rect(bx, y + h - 26, 10, 12, bc)
        cv.rect(bx + 2, y + h - 30, 6, 4, bc)
    person(cv, x + 46, y + h - 24, (178, 34, 34))

def scene_lab(cv, x, y, w, h):
    sky(cv, x + 1, y + 1, w - 2, h - 2, (175, 210, 235), (238, 244, 248))
    ground(cv, x + 1, y + h - 14, w - 2, 13, (160, 190, 130))
    building(cv, x + 14, y + h - 46, 60, 32, (240, 240, 235), (175, 175, 168),
             (120, 120, 130), (200, 225, 245))
    # big flask with liquid
    cv.rect(x + 108, y + 12, 8, 18, (200, 220, 240))
    cv.poly([(x + 100, y + 30), (x + 124, y + 30), (x + 136, y + h - 22),
             (x + 88, y + h - 22)], (210, 230, 245))
    cv.poly([(x + 94, y + h - 34), (x + 130, y + h - 34),
             (x + 136, y + h - 22), (x + 88, y + h - 22)], (60, 180, 90))
    cv.rect(x + 100, y + 8, 24, 4, (120, 130, 140))
    person(cv, x + 40, y + h - 24, (255, 255, 255))
    person(cv, x + 150, y + h - 24, (178, 34, 34))

def scene_oil(cv, x, y, w, h):
    sky(cv, x + 1, y + 1, w - 2, h - 2, (165, 200, 230), (235, 240, 245))
    sun(cv, x + 20, y + 12, 6)
    ground(cv, x + 1, y + h - 14, w - 2, 13, (200, 180, 130))
    # derrick tower
    cv.poly([(x + 60, y + 8), (x + 78, y + 8), (x + 88, y + h - 14),
             (x + 50, y + h - 14)], (70, 70, 80))
    cv.rect(x + 56, y + 20, 26, 4, (50, 50, 60))
    cv.rect(x + 52, y + 36, 34, 4, (50, 50, 60))
    cv.rect(x + 96, y + h - 30, 60, 16, (90, 110, 140))
    cv.rect(x + 96, y + h - 30, 60, 3, (130, 150, 180))
    cv.circle(x + 126, y + h - 34, 5, (40, 40, 50))
    # sea
    cv.rect(x + 1, y + h - 14, w - 2, 4, (60, 130, 190))
    person(cv, x + 30, y + h - 24, (178, 34, 34))

def scene_boat(cv, x, y, w, h):
    sky(cv, x + 1, y + 1, w - 2, h - 2, (160, 200, 235), (230, 240, 248))
    sun(cv, x + 16, y + 12, 6)
    cloud(cv, x + 90, y + 8, 1)
    # sea bands
    cv.rect(x + 1, y + h - 34, w - 2, 33, (70, 140, 200))
    cv.rect(x + 1, y + h - 26, w - 2, 3, (140, 190, 230))
    cv.rect(x + 1, y + h - 16, w - 2, 3, (140, 190, 230))
    # rescue boat with side face and crew
    cv.poly([(x + 40, y + h - 44), (x + 140, y + h - 44),
             (x + 128, y + h - 28), (x + 52, y + h - 28)], (220, 70, 50))
    cv.poly([(x + 140, y + h - 44), (x + 148, y + h - 44),
             (x + 136, y + h - 28), (x + 128, y + h - 28)], (160, 40, 30))
    cv.rect(x + 78, y + h - 62, 24, 18, (245, 245, 240))
    cv.rect(x + 84, y + h - 58, 12, 8, (120, 180, 220))
    for px in (60, 74, 116, 130):
        person(cv, x + px, y + h - 56, (255, 210, 60))
    cv.circle(x + 165, y + h - 40, 6, (255, 200, 60))

def scene_parade(cv, x, y, w, h):
    sky(cv, x + 1, y + 1, w - 2, h - 2, (150, 190, 230), (235, 240, 248))
    sun(cv, x + 16, y + 12, 6)
    ground(cv, x + 1, y + h - 14, w - 2, 13, (130, 130, 135))
    # balloons: big round + character balloon, strings, crowd
    cv.circle(x + 60, y + 22, 14, (220, 60, 60))
    cv.circle(x + 56, y + 18, 5, (255, 150, 150))
    cv.circle(x + 130, y + 26, 11, (60, 120, 220))
    cv.circle(x + 126, y + 23, 4, (150, 200, 255))
    cv.rect(x + 59, y + 36, 1, 16, (90, 90, 90))
    cv.rect(x + 129, y + 37, 1, 14, (90, 90, 90))
    for bx, bh in [(10, 30), (170, 36)]:
        building(cv, x + bx, y + h - 14 - bh, 26, bh, (200, 190, 170),
                 (140, 125, 105), (100, 100, 110), (255, 235, 150))
    for px, pc in [(50, (178, 34, 34)), (70, (16, 42, 90)), (90, (34, 139, 92)),
                   (110, (220, 140, 40)), (150, (150, 52, 120))]:
        person(cv, x + px, y + h - 24, pc)

def scene_heli(cv, x, y, w, h):
    sky(cv, x + 1, y + 1, w - 2, h - 2, (165, 200, 225), (232, 238, 244))
    cloud(cv, x + 120, y + 8, 1)
    # mountains with snow caps and shaded side
    cv.poly([(x + 10, y + h - 14), (x + 70, y + 18), (x + 130, y + h - 14)],
            (110, 140, 110))
    cv.poly([(x + 70, y + 18), (x + 86, y + 34), (x + 70, y + 40),
             (x + 56, y + 32)], (245, 245, 245))
    cv.poly([(x + 70, y + 18), (x + 130, y + h - 14), (x + 100, y + h - 14)],
            (80, 105, 80))
    cv.poly([(x + 110, y + h - 14), (x + 160, y + 30), (x + 200, y + h - 14)],
            (140, 165, 135))
    ground(cv, x + 1, y + h - 14, w - 2, 13, (120, 160, 100))
    # helicopter: body, tail, rotor, skids
    cv.rect(x + 60, y + 22, 44, 16, (60, 90, 60))
    cv.rect(x + 104, y + 26, 34, 6, (50, 75, 50))
    cv.rect(x + 136, y + 18, 4, 16, (50, 75, 50))
    cv.rect(x + 48, y + 18, 68, 3, (40, 40, 40))
    cv.rect(x + 66, y + 26, 14, 8, (180, 220, 240))
    cv.rect(x + 64, y + 40, 4, 6, (40, 40, 40))
    cv.rect(x + 92, y + 40, 4, 6, (40, 40, 40))
    tree(cv, x + 20, y + h - 24, 2)
    person(cv, x + 150, y + h - 24, (178, 34, 34))

# ---------------------------------------------------------------- layout
def blit_vscale(src, dst, x, y, w, h):
    """Copy src canvas into dst at (x, y, w, h), nearest-neighbour."""
    for dy in range(h):
        sy = dy * src.h // h
        for dx in range(w):
            sx = dx * src.w // w
            o = (sy * src.w + sx) * 3
            d = ((y + dy) * dst.w + (x + dx)) * 3
            dst.buf[d] = src.buf[o]
            dst.buf[d + 1] = src.buf[o + 1]
            dst.buf[d + 2] = src.buf[o + 2]

def badge(cv, x, y, r, num, c=RED):
    cv.circle(x, y, r, c)
    cv.circle(x, y, r - 2, c)
    txt = str(num)
    draw_text(cv, x - text_w(txt, 1) // 2, y - 4, 1, (255, 255, 255), txt)

def tag_box(cv, x, y, txt, c=RED):
    w = text_w(txt, 1) + 10
    cv.rect(x, y, w, 13, (255, 255, 255))
    cv.rect(x, y, w, 1, c)
    cv.rect(x, y + 12, w, 1, c)
    cv.rect(x, y, 1, 13, c)
    cv.rect(x + w - 1, y, 1, 13, c)
    draw_text(cv, x + 5, y + 2, 1, c, txt)
    return w

def draw_why(cv, x, y, maxw, why):
    full = "WHY IT MATTERS: " + why
    lines = wrap(full, maxw, 1)
    if len(lines) > 2:
        raise ValueError("WHY too long: %r" % full)
    for i, ln in enumerate(lines):
        if i == 0 and ln.startswith("WHY IT MATTERS:"):
            lab = "WHY IT MATTERS: "
            draw_text(cv, x, y, 1, RED, lab)
            draw_text(cv, x + text_w(lab, 1), y, 1, INK, ln[len(lab):])
        else:
            draw_text(cv, x, y + i * 11, 1, INK, ln)
    return y + len(lines) * 11

HEROES = [
    dict(num=1, region="SASIA", kicker="KUNAR \u2022 DISASTER",
         headline="Blast beside Afghan school kills 10",
         body="A mining-explosives depot beside a middle school in Asadabad blew up, killing 10 students.",
         why="Officials blame depot carelessness.",
         source="AFP", tag="10 DEAD - 110 HURT", scene=scene_school),
    dict(num=2, region="EASIA", kicker="TAIPEI \u2022 ELECTION",
         headline="Opposition holds Taipei",
         body="The KMT kept Taipei and New Taipei; the DPP nearly doubled its seats.",
         why="Opposition keeps the capital.",
         source="REUTERS", tag="KMT HOLDS TAIPEI", scene=scene_taipei),
    dict(num=3, region="OCEANIA", kicker="MELBOURNE \u2022 ELECTION",
         headline="Labor loses Victoria after 12 years",
         body="Coalition wins a majority; Premier Ben Carroll concedes and loses his seat.",
         why="Coalition majority ends Labor rule.",
         source="GUARDIAN", tag="LABOR OUT - 12 YRS", scene=scene_parliament),
]

NUMBERS = [
    ("1,246", "drones Russia says it downed overnight"),
    ("$13.1bn", "Black Friday online spend, a record"),
    ("110", "hurt in the Kunar school blast"),
    ("4,000", "rescued off Crete in a single day"),
    ("$51", "Brent crude"),
    ("12 yrs", "Labor rule in Victoria ends"),
]

def draw_header(cv):
    topline = ("THE WORLD IN ONE DAY \u2022 44 STORIES \u2022 10 REGIONS \u2022 13 DRAWN "
               "SCENES \u2022 18 SOURCES \u2014 EVERY ONE FROM SATURDAY 28 NOVEMBER 2026")
    text_center(cv, 512, 5, 1, INK, topline)
    text_center(cv, 512, 17, 4, INK, "Saturday 28 November 2026")
    cv.rect(8, 56, 1008, 2, RED)
    sub = ("A blast beside an Afghan school kills 10 \u2022 Taiwan and Victoria "
           "vote \u2022 Black Friday takings hit a record $13.1bn")
    text_center(cv, 512, 60, 1, RED, sub)
    # region chips, one line, clear gaps
    chips = [("EUROPE", 9), ("MIDDLE EAST", 6), ("LATIN AM.", 6),
             ("N. AMERICA", 5), ("E. ASIA", 4), ("AFRICA", 4),
             ("SE ASIA", 3), ("OCEANIA", 3), ("S. ASIA", 2), ("WORLD", 2)]
    keymap = {"EUROPE": "EUROPE", "MIDDLE EAST": "MIDEAST", "LATIN AM.": "LATAM",
              "N. AMERICA": "NAMER", "E. ASIA": "EASIA", "AFRICA": "AFRICA",
              "SE ASIA": "SEASIA", "OCEANIA": "OCEANIA", "S. ASIA": "SASIA",
              "WORLD": "WORLD"}
    widths = []
    total = 0
    for name, n in chips:
        t = "%s %d" % (name, n)
        wch = text_w(t, 1) + 12
        widths.append(wch)
        total += wch
    total += 6 * (len(chips) - 1)
    if total > 1008:
        raise ValueError("chips too wide: %d" % total)
    x = 8 + (1008 - total) // 2
    for (name, n), wch in zip(chips, widths):
        col, _tint = REG[keymap[name]]
        cv.rect(x, 76, wch, 18, col)
        draw_text(cv, x + 6, 79, 1, (255, 255, 255), "%s %d" % (name, n))
        x += wch + 6
    # UTC strip, one line
    cv.rect(8, 98, 1008, 18, NAVY)
    utc = ("SATURDAY IN UTC  01:24 Missile down - 04:33 Kunar blast - "
           "06:29 Drones hit Kyiv - 09:42 Myanmar strike - 11:30 Bridge hit "
           "- 13:20 Albanian lands")
    utc = utc.replace(" - ", " \u2022 ")
    if text_w(utc, 1) > 1008:
        raise ValueError("UTC strip too wide: %d" % text_w(utc, 1))
    text_center(cv, 512, 101, 1, (255, 255, 255), utc)

def draw_hero(cv, x, y, w, h, hero):
    cv.rect(x, y, w, h, (255, 255, 255))
    cv.rect(x, y, w, 1, INK)
    cv.rect(x, y + h - 1, w, 1, INK)
    cv.rect(x, y, 1, h, INK)
    cv.rect(x + w - 1, y, 1, h, INK)
    # scene: fixed 92px tall at the top
    scene_h = 92
    hero["scene"](cv, x + 1, y + 1, w - 2, scene_h)
    cv.rect(x, y + scene_h + 1, w, 1, INK)
    badge(cv, x + 13, y + 13, 11, hero["num"])
    tw = text_w(hero["tag"], 1) + 10
    tag_box(cv, x + w - tw - 5, y + 6, hero["tag"])
    tx = x + 8
    twidth = w - 16
    # FIXED text slots inside the panel: nothing may pass the panel bottom.
    # kicker
    draw_text(cv, tx, y + scene_h + 8, 1, RED, hero["kicker"])
    # headline, scale 2, max 3 lines
    hl = wrap(hero["headline"], twidth, 2)
    if len(hl) > 3:
        raise ValueError("hero headline too long: %r" % hero["headline"])
    hy = y + scene_h + 22
    for i, ln in enumerate(hl):
        draw_text(cv, tx, hy + i * 19, 2, INK, ln)
    # body, scale 1, max 3 lines
    bl = wrap(hero["body"], twidth, 1)
    if len(bl) > 3:
        raise ValueError("hero body too long: %r" % hero["body"])
    by = hy + 3 * 19 + 2
    for i, ln in enumerate(bl):
        draw_text(cv, tx, by + i * 11, 1, INK, ln)
    # WHY, max 2 lines
    wy = by + 3 * 11 + 4
    draw_why(cv, tx, wy, twidth, hero["why"])
    # source tag
    sy = wy + 2 * 11 + 4
    draw_text(cv, tx, sy, 1, RED, hero["source"])
    if sy + 9 > y + h - 6:
        raise ValueError("hero text spills past panel: %r" % hero["kicker"])

def draw_numbers(cv, x, y, w, h):
    cv.rect(x, y, w, h, NAVY)
    cv.rect(x, y, w, 20, RED)
    draw_text(cv, x + 8, y + 5, 1, (255, 255, 255), "THE DAY IN NUMBERS")
    nums = [
        ("1,246", "drones downed overnight"),
        ("$13.1bn", "Black Friday online spend"),
        ("110", "hurt in the Kunar school blast"),
        ("4,000", "rescued off Crete in a day"),
        ("$51", "Brent crude"),
        ("12 yrs", "Labor rule in Victoria ends"),
    ]
    yy = y + 26
    for num, lab in nums:
        draw_text(cv, x + 8, yy, 2, (255, 200, 90), num)
        if text_w(lab, 1) > w - 16:
            raise ValueError("number label too long: %r" % lab)
        draw_text(cv, x + 8, yy + 19, 1, (255, 255, 255), lab)
        yy += 34
    if yy > y + h:
        raise ValueError("numbers sidebar overflow")

MEDIUMS = [
    dict(num=4, region="SEASIA", kicker="MAGWAY \u2022 WAR",
         headline="Myanmar airstrike on school kills at least 30",
         body="Four 500-pound bombs hit a school and monastery, the opposition said.",
         source="REUTERS", tag="30 DEAD", scene=scene_strike),
    dict(num=5, region="EUROPE", kicker="KYIV \u2022 WAR",
         headline="Russia says it downed 1,246 Ukrainian drones",
         body="Moscow claims a record night; Ukraine reports nine hurt in Kyiv.",
         source="AP", tag="1,246 CLAIMED", scene=scene_drones),
    dict(num=6, region="MIDEAST", kicker="GAZA CITY \u2022 WAR",
         headline="Funerals for two MSF guards killed",
         body="Mourners bury two MSF guards; MSF says the site was marked.",
         source="AP", tag="2 DEAD", scene=scene_clinic),
    dict(num=7, region="MIDEAST", kicker="RIYADH \u2022 WAR",
         headline="Saudi intercepts Houthi missile over Riyadh",
         body="A ballistic missile was also downed; strikes on Sanaa wounded 13.",
         source="REUTERS", tag="MISSILE DOWNED", scene=scene_missile),
    dict(num=8, region="NAMER", kicker="NEW YORK \u2022 BUSINESS",
         headline="Black Friday online spend hits record $13.1bn",
         body="Adobe counts Friday's online takings up 11.7%, beating its forecast.",
         source="REUTERS", tag="$13.1BN", scene=scene_shop),
    dict(num=9, region="AFRICA", kicker="ENTEBBE \u2022 HEALTH",
         headline="Uganda starts Africa's first mRNA Ebola trial",
         body="Targeting Bundibugyo Ebola, which has no licensed vaccine.",
         source="AL JAZEERA", tag="FIRST mRNA TRIAL", scene=scene_lab),
    dict(num=10, region="LATAM", kicker="FALKLANDS \u2022 LAW",
         headline="Tribunal rejects Argentine bid to halt oil drilling",
         body="Voted 18-3, it has no say over sovereignty, clearing the Sea Lion field.",
         source="OFFICIAL", tag="TRIBUNAL 18-3", scene=scene_oil),
    dict(num=11, region="EUROPE", kicker="CRETE \u2022 MIGRATION",
         headline="Greece rescues about 1,000 off Crete in a day",
         body="Two boats retrieved and 41 rescued off Gavdos in a dozen operations.",
         source="REUTERS", tag="1,000 RESCUED", scene=scene_boat),
    dict(num=12, region="NAMER", kicker="NEW YORK \u2022 CULTURE",
         headline="100th Macy's parade marches two days late",
         body="Delayed by Thursday's storm, it stepped off on Saturday.",
         source="AP", tag="100TH PARADE", scene=scene_parade),
    dict(num=13, region="LATAM", kicker="PERU \u2022 DISASTER",
         headline="Peruvian helicopter crash kills eight",
         body="It crashed on a rescue mission in a coca region; the pilot alone survived.",
         source="BBC", tag="8 DEAD", scene=scene_heli),
]

# ALSO items 14-44: (number, region key, text). Full city names, full
# phrases, full source names. Each must fit one line in its column.
ALSO = [
    (14, "NAMER", "New York: Storm leaves 1.5 million in the dark (Associated Press)"),
    (15, "NAMER", "San Francisco: OpenAI countersues Apple over secrets (Bloomberg)"),
    (16, "NAMER", "Los Angeles: Magnitude 7.0 quake strikes off the coast (Reuters)"),
    (17, "LATAM", "Brasilia: Lula picks banker Trabuco as finance minister (La Nacion)"),
    (18, "LATAM", "Caracas: Venezuela to repeal opposition ban law (Al Jazeera)"),
    (19, "LATAM", "Buenos Aires: Senate bans gambling ads in 12 to 2 vote (MercoPress)"),
    (20, "LATAM", "Santiago: Chile counts votes in a tight runoff (Reuters)"),
    (21, "EUROPE", "Paris: 44,500 march as protest turnout falls (Reuters)"),
    (22, "EUROPE", "Tirana: Student-led protest turns violent (Reuters)"),
    (23, "EUROPE", "Brussels: European Union summit ends with no budget deal (CNBC)"),
    (24, "EUROPE", "London: Pharmacy bills to rise 26 percent in January (Reuters)"),
    (25, "EUROPE", "Berlin: Merz hails French outlook for the new year (Reuters)"),
    (26, "EUROPE", "Madrid: Spain ceases oil imports from Russia (Reuters)"),
    (27, "EUROPE", "Rome: Italy passes 2026 budget after a late vote (Reuters)"),
    (28, "MIDEAST", "Jerusalem: Netanyahu offers new Gaza ceasefire terms (Reuters)"),
    (29, "MIDEAST", "Kuwait City: Italy and Kuwait blame Iran for drone deaths (ANSA)"),
    (30, "MIDEAST", "Baghdad: Iran urges Iraq to reject foreign interference (Reuters)"),
    (31, "MIDEAST", "Doha: Russell takes Qatar Grand Prix pole (Formula 1)"),
    (32, "AFRICA", "Johannesburg: Ramaphosa to pull troops from DR Congo (France 24)"),
    (33, "AFRICA", "Bissau: Junta delays elections to 2026 (Africanews)"),
    (34, "AFRICA", "Algiers: Algeria votes locally, 29.1 percent turnout (APS)"),
    (35, "SEASIA", "Bangkok: Thailand to ban Myanmar mining chemicals (Reuters)"),
    (36, "SEASIA", "Bangkok: Chinese radar spotted in Cambodian naval base (SCMP)"),
    (37, "EASIA", "Shanghai: Composite jumps 3.71 percent, Hang Seng up 2.1 (CNBC)"),
    (38, "EASIA", "Tokyo: Births rise for first time in 11 years (Japan Times)"),
    (39, "EASIA", "Gwangju: South Korea breaks ground on major AI campus (Yonhap)"),
    (40, "OCEANIA", "Christchurch: Beach rescues hit a record high (Radio New Zealand)"),
    (41, "OCEANIA", "Sydney: Heatwave breaks November records (ABC)"),
    (42, "SASIA", "New Delhi: Sensex closes at a record high (Reuters)"),
    (43, "WORLD", "Geneva: Ukraine peace talks open round two (Reuters)"),
    (44, "WORLD", "Malaga: Spain beat Britain to reach Davis Cup final (Reuters)"),
]

def draw_medium(cv, x, y, w, h, med):
    cv.rect(x, y, w, h, (255, 255, 255))
    cv.rect(x, y, w, 1, INK)
    cv.rect(x, y + h - 1, w, 1, INK)
    cv.rect(x, y, 1, h, INK)
    cv.rect(x + w - 1, y, 1, h, INK)
    # scene: drawn at 90px tall on a temp canvas, squashed to 52px
    scene_h = 52
    tmp = Canvas(w - 2, 90, (255, 255, 255))
    med["scene"](tmp, 0, 0, w - 2, 90)
    blit_vscale(tmp, cv, x + 1, y + 1, w - 2, scene_h)
    cv.rect(x, y + scene_h + 1, w, 1, INK)
    badge(cv, x + 11, y + 11, 9, med["num"])
    tw = text_w(med["tag"], 1) + 10
    tag_box(cv, x + w - tw - 4, y + 5, med["tag"])
    tx = x + 6
    twidth = w - 12
    # FIXED slots: kicker, headline (2 lines), body (3 lines), source.
    draw_text(cv, tx, y + scene_h + 5, 1, RED, med["kicker"])
    hl = wrap(med["headline"], twidth, 1)
    if len(hl) > 2:
        raise ValueError("medium headline too long: %r" % med["headline"])
    hy = y + scene_h + 16
    for i, ln in enumerate(hl):
        draw_text(cv, tx, hy + i * 10, 1, INK, ln)
    bl = wrap(med["body"], twidth, 1)
    if len(bl) > 3:
        raise ValueError("medium body too long: %r" % med["body"])
    by = hy + 2 * 10 + 1
    for i, ln in enumerate(bl):
        draw_text(cv, tx, by + i * 10, 1, INK, ln)
    sy = by + 3 * 10 + 2
    draw_text(cv, tx, sy, 1, RED, med["source"])
    if sy + 9 > y + h - 2:
        raise ValueError("medium text spills: %r" % med["kicker"])

def draw_also(cv, x, y, w, h):
    cv.rect(x, y, w, 16, RED)
    draw_text(cv, x + 6, y + 3, 1, (255, 255, 255),
              "ALSO ON SATURDAY 28 NOVEMBER - 31 MORE STORIES, BY REGION")
    left = ALSO[:16]
    right = ALSO[16:]
    colw = (w - 12) // 2
    for col, items in ((x + 2, left), (x + 2 + colw + 8, right)):
        yy = y + 18
        for num, rk, txt in items:
            colr, tint = REG[rk]
            cv.rect(col, yy, colw, 11, tint)
            cv.rect(col, yy, 4, 11, colr)
            # solid region-coloured number badge
            bw = 16 if num < 20 else 16
            cv.rect(col + 5, yy + 1, bw, 9, colr)
            draw_text(cv, col + 5 + (bw - text_w(str(num), 1)) // 2, yy + 1,
                      1, (255, 255, 255), str(num))
            if text_w(txt, 1) > colw - 26:
                raise ValueError("ALSO item too long: %r" % txt)
            draw_text(cv, col + 24, yy + 1, 1, INK, txt)
            yy += 11
    return y + 18 + 16 * 11

# ---------------------------------------------------------------- map
def draw_map(cv, x, y, w, h):
    cv.rect(x, y, w, h, (255, 255, 255))
    cv.rect(x, y, w, 1, INK)
    cv.rect(x, y + h - 1, w, 1, INK)
    cv.rect(x, y, 1, h, INK)
    cv.rect(x + w - 1, y, 1, h, INK)
    draw_text(cv, x + 6, y + 4, 1, RED, "WHERE IT HAPPENED")
    mx, my = x + 6, y + 16
    mw, mh = w - 12, 100
    cv.rect(mx, my, mw, mh, (188, 216, 232))  # blue ocean
    # continents, each a distinct soft colour matching the chip palette
    def P(pts):
        return [(mx + px, my + py) for px, py in pts]
    cv.poly(P([(30, 6), (150, 3), (172, 19), (140, 37), (112, 32), (92, 50),
               (60, 45), (34, 24)]), (168, 208, 141))          # N America
    cv.poly(P([(36, 3), (52, 2), (56, 8), (40, 10)]), (150, 195, 130))  # Greenland
    cv.poly(P([(150, 53), (186, 48), (196, 69), (176, 90), (156, 77)]),
            (201, 214, 107))                                     # S America
    cv.poly(P([(300, 11), (342, 6), (352, 24), (326, 34), (300, 29)]),
            (150, 165, 220))                                     # Europe
    cv.poly(P([(300, 37), (360, 34), (368, 61), (330, 85), (304, 64)]),
            (244, 196, 110))                                     # Africa
    cv.poly(P([(360, 8), (520, 3), (562, 21), (542, 45), (480, 50),
               (430, 40), (415, 54), (395, 50), (378, 32)]), (248, 228, 130))
    cv.poly(P([(470, 53), (502, 48), (512, 64), (480, 69)]), (140, 205, 200))
    cv.poly(P([(520, 69), (572, 64), (578, 82), (530, 85)]), (245, 170, 190))
    cv.poly(P([(186, 91), (196, 90), (198, 94), (188, 96)]), (201, 214, 107))
    cv.poly(P([(332, 35), (340, 34), (342, 37), (334, 38)]), (150, 165, 220))
    # 13 numbered red pins, all on land
    pins = [(420, 30), (505, 36), (555, 78), (465, 44), (320, 18), (358, 44),
            (400, 44), (85, 24), (335, 62), (192, 93), (338, 35),
            (102, 35), (160, 64)]
    for i, (px, py) in enumerate(pins, 1):
        badge(cv, mx + px, my + py, 8, i)
    # legend, two lines
    draw_text(cv, x + 6, y + 16 + mh + 4, 1, INK,
              "1 Asadabad - 2 Taipei - 3 Melbourne - 4 Magway - 5 Kyiv - "
              "6 Gaza City - 7 Riyadh")
    draw_text(cv, x + 6, y + 16 + mh + 15, 1, INK,
              "8 New York - 9 Entebbe - 10 Falklands - 11 Crete - "
              "12 New York - 13 Peru")

def draw_box(cv, x, y, w, h, title, lines, sc=1, lh=11):
    cv.rect(x, y, w, h, (255, 255, 255))
    cv.rect(x, y, w, 1, RED)
    cv.rect(x, y + h - 1, w, 1, INK)
    cv.rect(x, y, 1, h, INK)
    cv.rect(x + w - 1, y, 1, h, INK)
    cv.rect(x, y, w, 16, RED)
    draw_text(cv, x + 6, y + 3, 1, (255, 255, 255), title)
    yy = y + 20
    for ln in lines:
        draw_text(cv, x + 6, yy, sc, INK, ln)
        yy += lh
    return yy

# ---------------------------------------------------------------- main
def draw_footer_boxes(cv):
    # DATE CHECK box
    x, y, w, h = 648, 867, 368, 71
    cv.rect(x, y, w, h, (255, 255, 255))
    cv.rect(x, y, w, 16, RED)
    draw_text(cv, x + 6, y + 3, 1, (255, 255, 255), "DATE CHECK - NOT ON THIS PAGE")
    cv.rect(x, y, w, 1, RED)
    cv.rect(x, y + h - 1, w, 1, INK)
    cv.rect(x, y, 1, h, INK)
    cv.rect(x + w - 1, y, 1, h, INK)
    dc = ["Pacific Anchor strikes \u2014 Fri 27 Nov",
          "Crypto theft $96.3bn \u2014 29 Oct",
          "Kenya cult verdict \u2014 Fri 27 Nov",
          "Norse Atlantic filing \u2014 Fri 27 Nov",
          "ICJ Rohingya ruling \u2014 21 Nov"]
    yy = y + 19
    for ln in dc:
        draw_text(cv, x + 6, yy, 1, INK, ln)
        yy += 10
    # HOW SURE box
    x2, y2, w2, h2 = 648, 944, 368, 68
    cv.rect(x2, y2, w2, h2, (255, 255, 255))
    cv.rect(x2, y2, w2, 16, RED)
    draw_text(cv, x2 + 6, y2 + 3, 1, (255, 255, 255), "HOW SURE")
    cv.rect(x2, y2, w2, 1, RED)
    cv.rect(x2, y2 + h2 - 1, w2, 1, INK)
    cv.rect(x2, y2, 1, h2, INK)
    cv.rect(x2 + w2 - 1, y2, 1, h2, INK)
    yy = y2 + 19
    for lab, col, rest in [
            ("OFFICIAL", (34, 139, 92), "an authority's own word"),
            ("CONFIRMED", (52, 96, 168), "two or more sources"),
            ("REPORTED", (204, 122, 0), "one named outlet; CLAIM one side's word")]:
        draw_text(cv, x2 + 6, yy, 1, col, lab)
        rx = x2 + 6 + text_w(lab + " ", 1)
        if "CLAIM" in rest:
            pre, post = rest.split("CLAIM", 1)
            draw_text(cv, rx, yy, 1, INK, pre)
            rx += text_w(pre, 1)
            draw_text(cv, rx, yy, 1, RED, "CLAIM")
            rx += text_w("CLAIM", 1)
            draw_text(cv, rx, yy, 1, INK, post)
        else:
            draw_text(cv, rx, yy, 1, INK, rest)
        yy += 10
    foot = ("Every story happened on, or was first reported on, "
            "Saturday 28 November 2026.")
    fl = wrap(foot, w2 - 12, 1)
    if len(fl) > 2:
        raise ValueError("footer wraps to %d lines" % len(fl))
    for ln in fl:
        draw_text(cv, x2 + 6, yy, 1, INK, ln)
        yy += 10

def build():
    cv = Canvas(W, H, PAPER)
    draw_header(cv)
    # heroes + numbers sidebar
    hx = [8, 261, 514]
    for xx, hero in zip(hx, HEROES):
        draw_hero(cv, xx, 120, 247, 252, hero)
    draw_numbers(cv, 770, 120, 246, 252)
    # medium rows: 5 across, 2 rows
    mx = [8, 211, 414, 617, 820]
    for i, med in enumerate(MEDIUMS[:5]):
        draw_medium(cv, mx[i], 378, 196, 132, med)
    for i, med in enumerate(MEDIUMS[5:]):
        draw_medium(cv, mx[i], 516, 196, 132, med)
    # ALSO list
    draw_also(cv, 8, 654, 1008, 194)
    # still to come
    lab = "STILL TO COME (UTC): "
    draw_text(cv, 8, 852, 1, RED, lab)
    draw_text(cv, 8 + text_w(lab, 1), 852, 1, INK,
              "Spain votes Sun 29 Nov \u2022 Estonia closes Russia crossings "
              "1 Dec \u2022 Thailand mining-chemical ban 30 Nov")
    # map + footer boxes
    draw_map(cv, 8, 867, 632, 145)
    draw_footer_boxes(cv)
    return cv

def main():
    outdir = os.environ.get("OUTPUT", "/output")
    cv = build()
    data = cv.png_bytes()
    path = os.path.join(outdir, "entry.png")
    with open(path, "wb") as f:
        f.write(data)

if __name__ == "__main__":
    main()
