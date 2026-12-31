# SPDX-License-Identifier: AGPL-3.0-or-later
"""zh_title_cover.py: the zh-TW title screen's picture.

The Chinese build's title screen is a picture made from the builder's own discs
(zh_title_art.py: the painting of the Saturn disc, the Japanese logo of the PSP
disc) with the subtitle in Chinese and the translator's credit line, in place of
the retail background and logo.

The retail title (src/st/sel/3410C.c HandleTitleScreen; F_TITLE0.BIN, loaded
at VRAM x 512-1023 y 0-255) draws:
  7-10   the background, 8bpp, 512x240 (VRAM x 512-767 y 0-239, two dots a
         halfword), CLUT 0x10 (VRAM (512, 241): 256 entries), tinted 3/4, 7/8,
         3/4 as it fades in
  11-14  the Castlevania / Symphony of the Night logo, 8bpp, VRAM x 768-1023
         y 0-135 (its CLUT at (512, 240))
  15-16  swaying leaves over the two corners (F_TITLE1, tpage 0x18-0x1B)
  0-2    PRESS START (F_TITLE1 tpage 0x18, CLUT 0x20: the retail strips)
         at y 168 (0xA8), 16 rows, flashing
  3-6    the Konami line at y 214 (0xD6), 8 rows (F_TITLE1, CLUT 0x21)

zh-TW: the picture takes the background's dots and all 256 CLUT 0x10
entries (F_TITLE0 only, same size: build/us/F_TITLE0.BIN, which the disc
takes over the retail one). SEL under MOD_ZHTW draws it untinted and hides
11-16 (the picture has its own title; leaves would lie over it). PRESS
START and the Konami line stay the game's own, a little lower (PRESS_Y,
KONAMI_Y).

The repository has no picture: zhtw/art/title_recipe.json is numbers and the
coverage of our own two lines of text (--text sets them again from the fonts:
the Chinese line, and the credit line, CREDIT_*, white, centred above the
Konami line). Black is 0x8000, as 0x0000 would be see-through.

  zh_title_cover.py --install DIR       MOD_ZHTW=1: DIR/F_TITLE0.BIN; else
                                        nothing written (a zh-TW run's copy removed)
  zh_title_cover.py --check --install DIR
  zh_title_cover.py --text              write the two lines into the recipe
"""
import argparse
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "../../.."))
sys.path.insert(0, HERE)
import zh_sel_art as S  # noqa: E402  (decode / encode of the title's VRAM files)
import zh_art_font as AF  # noqa: E402  (vector_cov: a line of a vector face, square on screen)
import zh_title_art as TA  # noqa: E402

RECIPE = os.path.join(ROOT, "mods/sotn-ultimate/zhtw/art/title_recipe.json")
# the two pictures of the builder's discs
PAINTING = ("saturn/OMAKE/24/DX02.BMP", "952193f63464554b43c2ca37ca47e8d0a0ee2c91e616a7574a0cab7ab2e3c0e9")
JP_TITLE = ("psp/hdbin/f_title0.bin", "bd4aaf0cf207ff05234c16fa7ed67349ced987aad44a42b96cefb9361e44a2df")
NAME = "F_TITLE0.BIN"
BG = (512, 240)          # dots; VRAM x 512-767 y 0-239
BG_X = 512
CLUT_Y, CLUT_X = 241, 512
# SEL under MOD_ZHTW draws its PRESS START (glyph rows 2-13 of 16) and Konami line (rows 0-6
# of 8) here (y 174-185, 221-227), not at the retail y 0xA8 / 0xD6
PRESS_Y = 0xAC
KONAMI_Y = 0xDD

# the credit line drawn at the title's resolution (512 dots a row: a dot is CREDIT_ASPECT as wide
# as tall on a 4:3 screen) in CREDIT_WHITE, its ink centred on (CREDIT_CX, CREDIT_CY).
# CREDIT_FACE is a CREDIT_FACES key: key -> (kind, file, sha256 of the file as
# published, unmodified, SIL OFL 1.1 with its licence beside it).
# The line is as large as fits in one row inside CREDIT_LIMIT: no wider than the Konami line below it
# (its ink x 16-495), between PRESS START (ink ends at y 184) and the Konami line (from y 221), centred
# on the screen (x 255.5, the Konami line's centre too).
# The Game Over screen draws this same line (zh_gameover_art.py)
CREDIT_TEXT = "真說繁中化烈傳_TW:Ming Liu _V1.0_2027"
CREDIT_FACES = {
    # Source Han Serif TW Bold (zh_art_font.py's)
    "serif_b": ("vector", os.path.join(AF.FONT_DIR, AF.FACES["shs_b"][0]), AF.FACES["shs_b"][1]),
}
CREDIT_FACE = "serif_b"
CREDIT_H = 8.2           # the ink of 國
CREDIT_TRACK = 0
CREDIT_HALF = ""        # half a cell (zh_art_font.vector_cov's half; no full-width mark in the line)
CREDIT_ASPECT = (4 / 3) / (512 / 240)
CREDIT_CX, CREDIT_CY = 255.5, 207
# where the drawn line's cells may go (x0, y0, x1, y1, end exclusive): the Konami line's ink
# columns (16-495), rows 196-216 (below PRESS START, above the Konami line)
CREDIT_LIMIT = (16, 196, 496, 217)
CREDIT_WHITE = (248, 248, 248)
# the Chinese line: its face, width in dots, and the edge around it (in 1/8 of its size's dots)
LINE_TEXT, LINE_FACE, LINE_W, LINE_SIZE, LINE_EDGE = "月下夜想曲 終極版", "shs_b", 292, 184, 8


def credit_cov(face, aspect=CREDIT_ASPECT):
    """face (a CREDIT_FACES value; ValueError if its file is not the recorded one) -> the
    credit line's coverage (rows of 0..1, w, h); aspect: the screen's dot aspect (the Game
    Over screen draws the same line, zh_gameover_art.py)"""
    kind, path, sha = face
    got = AF.sha256_file(path)
    if got != sha:
        raise ValueError("%s: sha256 %s, not the recorded file" % (path, got))
    return AF.vector_cov(CREDIT_TEXT, path, CREDIT_H, aspect, CREDIT_TRACK, half=CREDIT_HALF)


def text_masks():
    """-> the recipe's line and fill rows (the Chinese line with its edge, without) and the credit line's
    (rows, x, y): a hex digit a dot, 0 none, f all"""
    from PIL import Image, ImageDraw, ImageFont
    font = ImageFont.truetype(AF.face_path(LINE_FACE), LINE_SIZE)
    size = (int(font.getlength(LINE_TEXT)) + 80, 300)
    full, edge = Image.new("L", size), Image.new("L", size)
    ImageDraw.Draw(full).text((40, 30), LINE_TEXT, font=font, fill=255)
    ImageDraw.Draw(edge).text((40, 30), LINE_TEXT, font=font, fill=255, stroke_width=LINE_EDGE)
    box = edge.getbbox()
    h = round((box[3] - box[1]) / (box[2] - box[0]) * LINE_W * CREDIT_ASPECT)

    def rows(im):
        b = im.crop(box).resize((LINE_W, h), Image.BOX).tobytes()
        return ["".join("%x" % ((v * 15 + 127) // 255) for v in b[y * LINE_W:(y + 1) * LINE_W]) for y in range(h)]
    cov, w, h2 = credit_cov(CREDIT_FACES[CREDIT_FACE])
    x, y = int(round(CREDIT_CX - (w - 1) / 2)), int(round(CREDIT_CY - (h2 - 1) / 2))
    x0, y0, x1, y1 = CREDIT_LIMIT
    assert x0 <= x and x + w <= x1 and y0 <= y and y + h2 <= y1, (x, y, w, h2)
    return rows(edge), rows(full), (["".join("%x" % int(round(v * 15)) for v in r) for r in cov], x, y)


def disc_file(disks, what):
    """a picture's file of the builder's disc (ValueError if it is another)"""
    path = os.path.join(disks, what[0])
    with open(path, "rb") as f:
        data = f.read()
    got = hashlib.sha256(data).hexdigest()
    if got != what[1]:
        raise ValueError("%s: sha256 %s, not the disc's" % (path, got))
    return data


def apply(t0, disks):
    """the retail F_TITLE0 -> the Chinese one: the background's dots and CLUT 0x10"""
    idx, cols = TA.compose(disc_file(disks, PAINTING), disc_file(disks, JP_TITLE), TA.load(RECIPE))
    v = S.decode(t0, 32)
    for y in range(BG[1]):
        row = idx[y]
        v[y][BG_X:BG_X + BG[0] // 2] = [row[2 * i] | row[2 * i + 1] << 8 for i in range(BG[0] // 2)]
    v[CLUT_Y][CLUT_X:CLUT_X + 256] = cols
    return S.encode(v, 32, len(t0))


def on():
    return os.environ.get("MOD_ZHTW") == "1"


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--disks", default=os.path.join(ROOT, "disks"),
                    help="the three discs' files (us/BIN/F_TITLE0.BIN, saturn, psp)")
    ap.add_argument("--install", metavar="DIR")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--text", action="store_true")
    a = ap.parse_args()
    if a.text:
        r = TA.load(RECIPE)
        r["line"]["rows"], r["fill"]["rows"], (r["credit"]["rows"], x, y) = text_masks()
        r["credit"]["at"] = [x, y]
        assert len(r["line"]["rows"]) == len(r["line"]["colours"]), "the line's height changed: its colours a row"
        with open(RECIPE, "w", encoding="utf-8") as f:
            json.dump(r, f, separators=(",", ":"))
            f.write("\n")
        print("zh_title_cover: the two lines -> %s" % RECIPE)
        return 0
    if not a.install:
        ap.error("--install DIR or --text")
    with open(os.path.join(a.disks, "us/BIN", NAME), "rb") as f:
        t0 = f.read()
    path = os.path.join(a.install, NAME)
    if a.check:
        if on():
            if not os.path.exists(path):
                print("FAIL zh_title_cover: %s missing" % path)
                return 1
            with open(path, "rb") as f:
                if f.read() != apply(t0, a.disks):
                    print("FAIL zh_title_cover: %s is not the title picture" % path)
                    return 1
            print("OK   zh_title_cover: %s is the title picture" % path)
        else:
            if os.path.exists(path):
                print("FAIL zh_title_cover: %s left in a build without MOD_ZHTW" % path)
                return 1
            print("OK   zh_title_cover: MOD_ZHTW off, no %s" % NAME)
        return 0
    if not on():
        if os.path.exists(path):
            os.remove(path)
            print("zh_title_cover: MOD_ZHTW off, removed %s; nothing written" % path)
        else:
            print("zh_title_cover: MOD_ZHTW off, nothing written")
        return 0
    data = apply(t0, a.disks)
    with open(path, "wb") as f:
        f.write(data)
    print("zh_title_cover: %s (the title picture)" % path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
