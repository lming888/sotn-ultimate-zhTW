# SPDX-License-Identifier: AGPL-3.0-or-later
"""zh_title_art.py: the zh-TW title screen's picture, made from the builder's own discs.

compose(bmp, ftitle0, recipe) -> (240 rows of 512 indices, 256 15-bit colours):
  - the painting: OMAKE/24/DX02.BMP of the Saturn disc (576x768, 24 bits), a part of it scaled to
    the screen, a tone curve a channel, faded to black where the painting ends (column "edge");
  - the Japanese logo: the 8-bit logo of hdbin/f_title0.bin on the PSP disc, its second line left
    out, its colours by a rule, scaled;
  - our own text: the Chinese line and the credit line (coverage masks, 0-15 a dot).
recipe: zhtw/art/title_recipe.json (numbers and our masks; nothing of either disc).

Whole numbers only, every division of a number that is not negative, so the players' tools
(zhtw/player/: Perl, and C# in PowerShell) get the same picture dot for dot. Change one, change all
three (the tools check the finished disc's MD5).
"""
import json
import struct

W, H = 512, 240
BMP_W, BMP_H, BMP_AT = 576, 768, 54
LOGO_ROWS = 100         # the logo's rows in the file's picture


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def painting(bmp, r):
    """-> [[r, g, b], ...] of W * H dots"""
    assert bmp[:2] == b"BM" and struct.unpack_from("<iiHH", bmp, 18) == (BMP_W, BMP_H, 1, 24), "not DX02.BMP"
    x0, dx, y0, dy = r["crop"]          # 1/65536 dots; dx, dy: an eighth of a screen dot
    edge, fade, lut = r["edge"], r["fade"], r["lut"]
    cols = [[(x0 + (8 * x + 2 * i + 1) * dx) >> 16 for i in range(4)] for x in range(edge)]
    out = []
    for y in range(H):
        rows = [BMP_AT + (BMP_H - 1 - ((y0 + (8 * y + 2 * j + 1) * dy) >> 16)) * BMP_W * 3 for j in range(4)]
        for x in range(W):
            if x >= edge:
                out.append([0, 0, 0])
                continue
            at = [o + 3 * sx for o in rows for sx in cols[x]]
            a, g, dot = x >> 7, x & 127, []
            for c in range(3):
                z = (sum(bmp[o + 2 - c] for o in at) + 8) >> 4
                k, f = z >> 4, z & 15
                p, q = lut[c][a], lut[c][a + 1]
                v = ((p[k] * (16 - f) + p[k + 1] * f) * (128 - g) + (q[k] * (16 - f) + q[k + 1] * f) * g + 1024) >> 11
                n = edge - x
                dot.append(v * n // fade if n < fade else v)
            out.append(dot)
    return out


def logo_dots(ftitle0):
    """-> (LOGO_ROWS rows of 512 indices, the 256 colours) of the file's logo: 32 pieces of 32 x 128
    halfwords; the logo at VRAM x 768-1023 from y 0, its colours at x 512-767 y 240"""
    where = {}
    for n in range(32):
        # the pieces' places: x 512 + 32 columns, two rows of 128 (as zh_sel_art.CHUNK_X)
        where[(512 + CHUNK_COL[n] * 32, (n << 6) & 0x80)] = n * 0x2000
    rows = []
    for y in range(LOGO_ROWS):
        rows.append(b"".join(ftitle0[where[(768 + 32 * k, 0)] + y * 64:where[(768 + 32 * k, 0)] + y * 64 + 64]
                             for k in range(8)))
    clut = b"".join(ftitle0[where[(512 + 32 * k, 128)] + 112 * 64:where[(512 + 32 * k, 128)] + 113 * 64] for k in range(8))
    return rows, struct.unpack("<256H", clut)


CHUNK_COL = None        # set by _columns()


def _columns():
    global CHUNK_COL
    import zh_sel_art as S
    CHUNK_COL = [(S.CHUNK_X[n] - 512) // 32 for n in range(32)]


def halo(dots, mask, w, h, x0, y0, num, den):
    """dots darkened around mask (rows of 0..top): v * (den - num * the largest within 2 dots) / den"""
    for y in range(max(0, y0 - 2), min(H, y0 + h + 2)):
        for x in range(max(0, x0 - 2), min(W, x0 + w + 2)):
            e = 0
            for j in range(max(0, y - y0 - 2), min(h, y - y0 + 3)):
                for i in range(max(0, x - x0 - 2), min(w, x - x0 + 3)):
                    if mask[j][i] > e:
                        e = mask[j][i]
            if e:
                d = dots[y * W + x]
                for c in range(3):
                    d[c] = d[c] * (den - num * e) // den


def lay(dots, mask, w, h, x0, y0, colour):
    """colour(y) laid over dots by mask, 0-15"""
    for y in range(h):
        col = colour(y)
        for x in range(w):
            m = mask[y][x]
            if m:
                d = dots[(y0 + y) * W + x0 + x]
                for c in range(3):
                    d[c] = (d[c] * (15 - m) + col[c] * m + 7) // 15


def logo(dots, ftitle0, r):
    q = r["logo"]
    rows, clut = logo_dots(ftitle0)
    sx, sy, sw, sh = q["from"]
    x0, y0, w, h = q["to"]
    # x0, y0, x1, y1 each, left out: its second line; the end of the X's tail, which our line does not cover
    cuts = q["cut"], q["cut2"]
    tables = []                 # the two colour rules, by the colour's brightness (its largest channel, 0-31)
    for t in q["tables"]:
        tables.append([t[max(c & 31, c >> 5 & 31, c >> 10 & 31)] for c in clut])
    red = q["red"]              # [first row, first column from it on], in order: right of it the second rule
    alpha, colour = [], []
    for y in range(h):
        ra, rc = [], []
        for x in range(w):
            a, s = 0, [0, 0, 0]
            for j in range(4):
                v = sy + (8 * y + 2 * j + 1) * sh // (8 * h)
                first = [e[1] for e in red if e[0] <= v][-1]
                for i in range(4):
                    u = sx + (8 * x + 2 * i + 1) * sw // (8 * w)
                    n = rows[v][u]
                    if not clut[n] or any(x0_ <= u < x1_ and y0_ <= v < y1_ for x0_, y0_, x1_, y1_ in cuts):
                        continue
                    a += 1
                    t = tables[1 if u >= first else 0][n]
                    for c in range(3):
                        s[c] += t[c]
            ra.append(a)
            rc.append(s)
        alpha.append(ra)
        colour.append(rc)
    halo(dots, alpha, w, h, x0, y0, 3, 80)
    for y in range(h):
        for x in range(w):
            a = alpha[y][x]
            if a:
                d = dots[(y0 + y) * W + x0 + x]
                for c in range(3):
                    d[c] = (d[c] * (16 - a) + colour[y][x][c] + 8) >> 4


def mask_rows(q):
    return [[int(ch, 16) for ch in row] for row in q["rows"]]


def compose(bmp, ftitle0, r):
    if CHUNK_COL is None:
        _columns()
    dots = painting(bmp, r)
    logo(dots, ftitle0, r)
    line, fill, credit = r["line"], r["fill"], r["credit"]
    for q in (line, fill, credit):
        assert all(len(s) == len(q["rows"][0]) for s in q["rows"])
    x, y = line["at"]
    m = mask_rows(line)
    halo(dots, m, len(m[0]), len(m), x, y, 3, 75)
    lay(dots, m, len(m[0]), len(m), x, y, lambda k: line["colours"][k])
    m = mask_rows(fill)
    lay(dots, m, len(m[0]), len(m), x, y, lambda k: fill["colours"][k])
    m = mask_rows(credit)
    lay(dots, m, len(m[0]), len(m), credit["at"][0], credit["at"][1], lambda k: [248, 248, 248])
    pal = r["palette"]          # 256 colours of 5 bits a channel, r | g << 5 | b << 10
    p5 = [(c & 31, c >> 5 & 31, c >> 10 & 31) for c in pal]
    near, out = {}, bytearray()
    for d in dots:
        k = tuple((v * 31 + 127) // 255 for v in d)
        n = near.get(k)
        if n is None:
            best = 1 << 30
            for i, p in enumerate(p5):
                e = (p[0] - k[0]) * (p[0] - k[0]) + (p[1] - k[1]) * (p[1] - k[1]) + (p[2] - k[2]) * (p[2] - k[2])
                if e < best:
                    best, n = e, i
            near[k] = n
        out.append(n)
    return [bytes(out[y * W:(y + 1) * W]) for y in range(H)], [c or 0x8000 for c in pal]
