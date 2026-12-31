#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""zh_gameover_art.py: the zh-TW Game Over screen's quote and GAME OVER letters.

HandleGameOver (src/dra/game_handlers.c, Gameover_4) loads BIN/F_GO.BIN in four
parts: the GAME OVER letters (4 bpp, [0, 0x8000): four glint frames of 32
rows, its own CLUT: the first CLUT block's first row, CLUT_OFF), the
background (8 bpp, 256x256 at BG_OFF, two 128-dot halves drawn 256x240), and
two CLUT blocks; the background's 256 colours are the second block's first
row (PAL_OFF). The English quote ("Let us go out this evening for pleasure. /
The night is still young.") is drawn in the background's own dots, white with
a dark edge.

zh-TW the melt, the program and the background's colours
stay the retail ones; the background's dots in QUOTE_BAND change:
  - the English lines are covered with dots from elsewhere on the same picture: SAND says which
    ([y, x, how many, from y, from x], numbers only), the dots are the builder's own disc's;
  - QUOTE_TEXT drawn over it as one line at the game's resolution in
    QUOTE_FACE (Source Han Serif TW Bold), white over a soft 1-dot dark edge,
    each dot the background colour nearest the blend; ink QUOTE_H dots (the
    largest whose line with its edge keeps QUOTE_MARGIN dots clear on both
    sides), the comma and the full stop half a cell, centred on
    (QUOTE_CX, QUOTE_CY);
and the letters: LETTERS (GAME OVER, 256 x 32, 16 colours, index 0 see-through)
in all four glint frames, so the fade-in stays and the glint adds nothing, and
its 16 colours at CLUT_OFF.

The title
cover's credit line (zh_title_cover.py's CREDIT_TEXT in its face, ink height,
track, half cell and white) at this screen's dot aspect, one line centred on
(CREDIT_CX, CREDIT_CY), just above the quote; each dot it covers the
background colour nearest the blend of white over it. With the
quote's soft 1-dot dark edge (DARK, text_layer's weights), so the line reads
over the cross as over the sand (credit_edge).

  zh_gameover_art.py --install DIR      MOD_ZHTW=1: DIR/F_GO.BIN (the disc takes
                                        it over the retail one); else nothing
                                        written (a zh-TW run's copy removed)
  zh_gameover_art.py --check --install DIR
"""
import argparse
import hashlib
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "../../.."))
sys.path.insert(0, HERE)
import zh_art_font as AF  # noqa: E402
import zh_title_cover as TC  # noqa: E402

NAME = "F_GO.BIN"
RETAIL_SHA256 = "0057ff6058c4c42b27866cb02d248e276dd1e38beeea32159572b4c14c0f0c9f"
BG_OFF = 0x8000                 # the background: 256 rows of 256 indices (240 shown)
PAL_OFF = 0x1A000               # its 256 colours
CLUT_OFF = 0x18000              # the letters' 16 colours
QUOTE_BAND = (176, 228)         # the rows SAND covers (y0, y1)

SAND = os.path.join(ROOT, "mods/sotn-ultimate/zhtw/art/gameover_sand.json")

QUOTE_TEXT = "血族的盛宴現在才要開始，暗夜還很漫長。"
QUOTE_HALF = "，。"             # set half a cell (zh_art_font.vector_cov's half)
QUOTE_FACE = "shs_b"            # zh_art_font.FACES: Source Han Serif TW Bold
QUOTE_H = 14                    # the ink of 國, dots: the largest that fits (QUOTE_MARGIN)
QUOTE_TRACK = 1
QUOTE_ASPECT = (4 / 3) / (256 / 240)
QUOTE_MARGIN = 8                # dots kept clear left and right of the line with its edge
QUOTE_CX = 127.5                # the screen's middle
QUOTE_CY = 204.5                # the middle of the English quote's two lines (196.5, 212.5)
WHITE = (248, 248, 248)
DARK = (16, 8, 8)
# the credit line (see the docstring): above the quote's ink (from y 197)
CREDIT_ASPECT = QUOTE_ASPECT   # the same screen's dot aspect
CREDIT_CX, CREDIT_CY = 127.5, 187

LETTERS = os.path.join(ROOT, "mods/sotn-ultimate/zhtw/art/gameover_letters.png")
LETTERS_SHA256 = "c70910a5e7104e79038c0c37ae02fd66bec3633d47e27077131d79652da1dc1e"
LETTERS_ROWS = 32               # one glint frame; the file holds four from row 0


def rd(path):
    with open(path, "rb") as f:
        return f.read()


def on():
    return os.environ.get("MOD_ZHTW") == "1"


def palette_rgb(data):
    """the background's 256 colours, 8-bit RGB (5-bit << 3)"""
    return [((c & 31) << 3, (c >> 5 & 31) << 3, (c >> 10 & 31) << 3)
            for c in struct.unpack_from("<256H", data, PAL_OFF)]


def bg_rows(data):
    return [list(data[BG_OFF + y * 256:BG_OFF + (y + 1) * 256]) for y in range(240)]


def text_cover(font_dir=None):
    """QUOTE_TEXT's coverage and place -> (rows of floats, w, h, x, y of its top-left)"""
    cov, w, h = AF.vector_cov(QUOTE_TEXT, AF.face_path(QUOTE_FACE, font_dir), QUOTE_H, QUOTE_ASPECT,
                              QUOTE_TRACK, half=QUOTE_HALF)
    return cov, w, h, int(round(QUOTE_CX - (w - 1) / 2)), int(round(QUOTE_CY - (h - 1) / 2))


def text_layer(font_dir=None):
    """{(x, y): (ink, edge)} on the background: ink the coverage, edge the dark one's weight (twice the
    largest coverage of the dot and its 8 neighbours, at most 1)"""
    cov, w, h, ox, oy = text_cover(font_dir)

    def c(x, y):
        return cov[y][x] if 0 <= x < w and 0 <= y < h else 0.0
    out = {}
    for y in range(-1, h + 1):
        for x in range(-1, w + 1):
            a = min(1.0, 2 * max(c(x + dx, y + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)))
            if a > 0.02:
                out[(ox + x, oy + y)] = (c(x, y), a)
    return out


def credit_cover(font_dir=None):
    """the title cover's credit line at this screen's aspect -> (rows of floats, w, h, x, y of its
    top-left); font_dir: another folder holding the face's file (as text_cover's; the sha256 is checked)"""
    kind, path, sha = TC.CREDIT_FACES[TC.CREDIT_FACE]
    if font_dir:
        path = os.path.join(font_dir, os.path.basename(path))
    cov, w, h = TC.credit_cov((kind, path, sha), CREDIT_ASPECT)
    ox, oy = int(round(CREDIT_CX - (w - 1) / 2)), int(round(CREDIT_CY - (h - 1) / 2))
    assert 0 <= ox and ox + w <= 256, (ox, w)
    return cov, w, h, ox, oy


def credit_edge(font_dir=None):
    """{(x, y): (ink, edge)} of the credit line with its dark edge, weighted as text_layer's (twice the
    largest coverage of the dot and its 8 neighbours, at most 1)"""
    cov, w, h, ox, oy = credit_cover(font_dir)

    def c(x, y):
        return cov[y][x] if 0 <= x < w and 0 <= y < h else 0.0
    out = {}
    for y in range(-1, h + 1):
        for x in range(-1, w + 1):
            a = min(1.0, 2 * max(c(x + dx, y + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)))
            if a > 0.02:
                out[(ox + x, oy + y)] = (c(x, y), a)
    return out


def letters(png=LETTERS):
    """the letters' picture -> (LETTERS_ROWS rows of 256 indices, the 16 colours as PS1 15-bit: 0 for
    index 0, the rest with the semi-transparent bit as the retail ones)"""
    from PIL import Image
    got = hashlib.sha256(rd(png)).hexdigest()
    if got != LETTERS_SHA256:
        raise ValueError("%s: sha256 %s, not the recorded letters" % (png, got))
    im = Image.open(png)
    assert im.mode == "P" and im.size == (256, LETTERS_ROWS), (im.mode, im.size)
    b = im.tobytes()
    pal = im.getpalette()
    clut = [0] + [0x8000 | pal[3 * i] >> 3 | (pal[3 * i + 1] >> 3) << 5 | (pal[3 * i + 2] >> 3) << 10
                  for i in range(1, 16)]
    return [list(b[y * 256:(y + 1) * 256]) for y in range(LETTERS_ROWS)], clut


def nearest(rgb, raw, want):
    """the background colour nearest `want` (never one whose 15-bit value is 0: see-through)"""
    return min((i for i in range(256) if raw[i]), key=lambda i: sum((rgb[i][k] - want[k]) ** 2 for k in range(3)))


def sand_runs(path=SAND):
    """[y, x, how many, from y, from x] each: dots of QUOTE_BAND and where on the background they are taken from"""
    with open(path, encoding="utf-8") as f:
        runs = json.load(f)
    y0, y1 = QUOTE_BAND
    over = {(y, x + i) for y, x, n, _, _ in runs for i in range(n)}
    for y, x, n, sy, sx in runs:
        assert y0 <= y < y1 and 0 <= sy < 240 and n > 0 and min(x, sx) >= 0 and max(x, sx) + n <= 256, (y, x, n, sy, sx)
        assert not any((sy, sx + i) in over for i in range(n)), "from a dot that is covered itself"
    return runs


def sand_rows(retail, path=SAND):
    """the 240 rows of the disc's own background -> the same with the English lines covered"""
    out = [row[:] for row in retail]
    for y, x, n, sy, sx in sand_runs(path):
        out[y][x:x + n] = retail[sy][sx:sx + n]
    return out


def apply(data, sand=SAND, letters_png=LETTERS, font_dir=None):
    """the retail F_GO.BIN -> the zh-TW one (ValueError for any other input)"""
    got = hashlib.sha256(data).hexdigest()
    if got != RETAIL_SHA256:
        raise ValueError("F_GO.BIN: sha256 %s, not the retail file" % got)
    rgb = palette_rgb(data)
    raw = struct.unpack_from("<256H", data, PAL_OFF)
    y0, y1 = QUOTE_BAND
    rows = sand_rows(bg_rows(data), sand)
    near = {}
    for (x, y), (c, a) in sorted(text_layer(font_dir).items()):
        b = rgb[rows[y][x]]
        want = tuple(round((b[k] * (1 - a) + DARK[k] * a) * (1 - c) + WHITE[k] * c, 3) for k in range(3))
        if want not in near:
            near[want] = nearest(rgb, raw, want)
        rows[y][x] = near[want]
    # the credit line over the band's dots (sand and quote included), with the quote's dark edge
    for (x, y), (c, a) in sorted(credit_edge(font_dir).items()):
        assert y0 <= y < y1, (x, y)
        b = rgb[rows[y][x]]
        want = tuple(round((b[k] * (1 - a) + DARK[k] * a) * (1 - c) + TC.CREDIT_WHITE[k] * c, 3)
                     for k in range(3))
        if want not in near:
            near[want] = nearest(rgb, raw, want)
        rows[y][x] = near[want]
    idx, clut = letters(letters_png)
    out = bytearray(data)
    for y in range(y0, y1):
        out[BG_OFF + y * 256:BG_OFF + (y + 1) * 256] = bytes(rows[y])
    for k in range(4):
        for y, r in enumerate(idx):
            o = (LETTERS_ROWS * k + y) * 128
            out[o:o + 128] = bytes(r[i] | r[i + 1] << 4 for i in range(0, 256, 2))
    struct.pack_into("<16H", out, CLUT_OFF, *clut)
    return bytes(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--disks", default=os.path.join(ROOT, "disks/us"), help="retail files (BIN/F_GO.BIN)")
    ap.add_argument("--install", metavar="DIR")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    data = rd(os.path.join(a.disks, "BIN", NAME))
    if not a.install:
        ap.error("--install DIR")
    path = os.path.join(a.install, NAME)
    if a.check:
        if on():
            if not os.path.exists(path):
                print("FAIL zh_gameover_art: %s missing" % path)
                return 1
            if rd(path) != apply(data):
                print("FAIL zh_gameover_art: %s is not the Chinese Game Over" % path)
                return 1
            print("OK   zh_gameover_art: %s is the Chinese Game Over" % path)
        else:
            if os.path.exists(path):
                print("FAIL zh_gameover_art: %s left in a build without MOD_ZHTW" % path)
                return 1
            print("OK   zh_gameover_art: MOD_ZHTW off, no %s" % NAME)
        return 0
    if not on():
        if os.path.exists(path):
            os.remove(path)
            print("zh_gameover_art: MOD_ZHTW off, removed %s; nothing written" % path)
        else:
            print("zh_gameover_art: MOD_ZHTW off, nothing written")
        return 0
    with open(path, "wb") as f:
        f.write(apply(data))
    print("zh_gameover_art: %s (the quote in Chinese, the red-silver letters, the credit line)" % path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
