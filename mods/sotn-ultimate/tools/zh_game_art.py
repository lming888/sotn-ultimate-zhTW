#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""zh-TW build (MOD_ZHTW=1): the English drawn in the game's own VRAM images,
BIN/F_GAME.BIN (Alucard) and BIN/F_GAME2.BIN (Richter / Maria), in Chinese.

DRA loads one of the two to VRAM x 512-1023 y 256-511 (32 chunks of 32x128
halfwords, then 0x2000 bytes of CLUTs, ids 0x100-0x1FF). Five changes:

  Now Loading  both files, tpage 0x1A u 0x80-0xFF v 0xE8-0xFF (game_handlers.c
               AnimateNowLoading: 16 strips of 8 u, retail CLUT PAL_UNK_19F, a
               grey ramp the battle effects use too): 血脈覺醒中 in LOADING_FACE (Source Han Serif TW Regular),
               the ink of 國 LOADING_H dots,
               from the strips' left (u 0x81), each row of its body one step of
               a red-gold ramp (LOADING_COLOURS 5-15, top to bottom), its
               anti-aliased edge 2-4, ringed by 1; in strips 0-12. Strips 13-15
               (DOT_STRIPS) hold a 3x3 dot each on its bottom row, which the
               zh-TW DRA hides by turns (game_handlers.c MOD_ZHTW_LOADING_DOTS).
               The colours are CLUT LOADING_CLUT (0x1DF: the logo's entries
               240-255, unused by its dots), which the zh-TW DRA gives the
               strips; CLUT 0x19F stays the retail bytes.
  RICHTER REST F_GAME2, Richter's plate (DrawRichterHud: screen (33, 20) 64x24,
               tpage 0x1B u 64 v 40, CLUT 0x103: 9 navy, 15 white): RICHTER
               (u 67-98, bottom row v 56) becomes 里希特 in Fusion Pixel 10px
               (PLATE_FONT, its zh_TW BDF as released, sha256 checked), the
               font's own bitmaps in white on navy, 1 dot between the
               characters, from u 67 on v 56; the REST / x00 block right of
               it stays the English one dot for dot .
  MARIA        F_GAME2, the Saturn Maria's plate (gen_mar_hud.py's art, tpage 0x18 u 168 v 136
               64x24; DRA MarHudUpdate draws it with CLUT 0x106, whose 9 and 15 glow with her
               charge): MARIA (15 on the navy 9, u 182-217 v 144-151) becomes 瑪莉亞 in the same
               font, 1 dot between the characters, its bottom row MARIA's (v 151), centred on
               MARIA (u 186-214, half a dot right of MARIA's middle); the frame and the corner ornaments stay gen_mar_hud's. It is
               not a retail rectangle (the retail file is empty there): the letters are
               redrawn in the input. The PSP Maria's plate is not here: her overlay loads the
               PSP's own HUD art (src/maria/ovl_load.c hud_img) over tpage 0x1B.

  HP           F_GAME, the HP circle (DrawHud sprite 4: tpage 0x1F u 0 v 0
               32x32, CLUT 0x171) keeps an English HP, bright green
               (0,248,0), drawn
               bold and larger (the retail
               letters are 7x3 dots): HP_BOLD, 11x5 with 2-dot strokes, in
               HP_LETTERS (u 8-18 v 11-15: the retail letters' box, H u
               10-12 / P u 14-16 v 12-14, grown 2 dots each side and 1 up
               and down, so its middle stays u 13 and v 16, the row above
               the digits, stays free). The box held only the circle's 9
               and the letters' 10; the letters' dots take index 2, the
               rest of the box 9. CLUT 0x171's 10 also draws the circle's
               tick marks (none in the box), so the letters use 2 and CLUT
               0x171's 2 becomes (0,248,0); the ticks stay 10. Of 1-9 the retail
               pictures drawn with CLUT 0x171 use all but 2: the circle 1 and
               3-9, the HP digits (sprites 6-9) 9 (and 14-15, rewritten at run
               time); 2 is only in the block sprites 6-9 start on (u 0 v 32),
               left for 2 frames at stage entry before the digits are set (a
               black screen in the emulator).
  Logo         both files (F_GAME2 too: Richter's, Maria's and the prologue's;
               its retail logo and colours are F_GAME's), the logo below Now
               Loading (game_handlers.c
               AnimateNowLoading's last prim: tpage 0x9D, 8-bit at VRAM x 832,
               u 0-0x7F v 0x80-0xBF, clut 0x1D0, its 256 colours CLUTs
               0x1D0-0x1DF): the Japanese one (悪魔城ドラキュラX / 月下の夜想曲),
               dots and colours as they are on the PSP disc
               LOGO_SRC, the UMD's own F_GAME, holds the Japanese release's: VRAM x
               832-895 local y 128-191 (64 rows of 64 halfwords, file offsets by
               the chunk table) and the 512 bytes at 0x41A00. Cut from the
               builder's disc, not kept in the repository. Not redrawn.

Everything else is the input's: F_GAME comes from the retail file, F_GAME2 is
build/us/F_GAME2.BIN after gen_mar_hud.py (patched in place; applying twice
gives the same bytes). build_ptbr.py --header removes build/us/F_GAME.BIN in a
build without MOD_PTBR, and gen_mar_hud.py writes F_GAME2.BIN again from the
retail one each build, so the off build has no trace of this.

  --install DIR   write DIR/F_GAME.BIN, patch DIR/F_GAME2.BIN (build_disc.sh: build/us)
  --check         MOD_ZHTW=1: DIR's two files are this tool's output; else
                  neither of them has the Chinese pictures
"""
import argparse
import hashlib
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "../../.."))
sys.path.insert(0, HERE)
import zh_art_font as AF  # noqa: E402


def rd(path):
    with open(path, "rb") as f:
        return f.read()


def wr(path, data):
    with open(path, "wb") as f:
        f.write(data)


CHUNK = 0x2000
NCHUNK = 32
# same chunk table as zh_sel_art.py / gen_mar_hud.py (dra/cd.c)
CHUNK_X = [0x200 + (n >> 2) * 0x40 + (n & 1) * 0x20 for n in range(32)]

LOADING_TEXT = "血脈覺醒中"
PLATE_TEXT = "里希特"

# each picture's tpage (its halfword x; y 256 + v) and rectangle u v w h
TPX = {"loading": 0x280, "plate": 0x2C0, "hp": 0x3C0, "logo": 0x340, "mar_plate": 0x200}
LOADING = (0x80, 0xE8, 0x80, 0x18)
PLATE = (64, 40, 64, 24)
HP_LETTERS = (8, 11, 11, 5)    # the bold HP's box (u 8-18 v 11-15; the retail H and P: u 10-12, 14-16, v 12-14)
HP_BOLD = ("XX.XX.XXXXX",      # the letters' dots in it (X)
           "XX.XX.XX.XX",
           "XXXXX.XXXXX",
           "XX.XX.XX...",
           "XX.XX.XX...")
HP_CIRCLE_INK = 9              # the circle's own index around the letters
LOGO_RECT = (0, 0x80, 256, 64)  # in 4-bit units: the 8-bit logo's 128x64 dots, 64 halfwords wide
LOGO_CLUT = 0x1D0               # 8-bit: 256 colours, CLUTs 0x1D0-0x1DF
LOGO_SRC = os.path.join(ROOT, "disks/psp/hdbin/f_game.bin")
LOGO_ART_SHA256 = "0070ab7e26110a9a84281c010e70474affa8a0d2e836dca25da87207d3729e10"
RECTS_GAME = {"loading": LOADING, "hp": HP_LETTERS, "logo": LOGO_RECT}
RECTS_GAME2 = {"loading": LOADING, "plate": PLATE, "logo": LOGO_RECT}

LOADING_FACE = "shs_r"  # zh_art_font.FACES: Source Han Serif TW Regular
LOADING_H = 19          # ink of 國 (the English capitals: 13, v 237-249): the most the 24 rows hold with the ring
LOADING_TRACK = 3
LOADING_X = 0x81        # the text's first (ring) column: the strips' left, 1 clear of their edge
LOADING_CLUT = 0x1DF    # = game_handlers.c MOD_ZHTW_LOADING_CLUT: the logo's entries 240-255 (its dots: 0-231)
RAMP0 = 5               # LOADING_COLOURS: 0 clear, 1 the ring, 2-4 the edge (glow to ink), 5-15 the ramp
# from the target colours of 血脈覺醒中 (each row's median ink colour, 11 steps top to bottom; its glow for
# 1-4), 15-bit with the semi-transparency bit as PAL_UNK_19F's
LOADING_COLOURS = (0x0000, 0x8024, 0x8CCC, 0x9D51, 0xA9F6, 0xBE78, 0x9510, 0xA174, 0xA198, 0xBEDD, 0xBABD,
                   0x9535, 0x90D1, 0x9510, 0x9D31, 0x9D2E)
DOT_STRIPS = (13, 14, 15)   # = 16 - game_handlers.c MOD_ZHTW_LOADING_DOTS ..15: one dot each

NAME_AREA = (66, 46, 100, 57)  # the navy left of the x (u 103): RICHTER is u 68-99 v 51-56 (u0, v0, u1, v1)
PLATE_X = 67                   # 里希特's first column (one left of RICHTER's, u 68)
PLATE_BOTTOM = 56              # its bottom row (the digits' too)
# TakWolf/fusion-pixel-font release 2026.11.10, fusion-pixel-font-10px-monospaced-bdf: the zh_TW file
# unmodified (licences: zhtw/font/OFL.txt, LICENSES/ark-pixel, galmuri, boutique-bitmap-9x9)
PLATE_FONT = os.path.join(ROOT, "mods/sotn-ultimate/zhtw/font/fusion-pixel-10px-monospaced-zh_tw.bdf")
PLATE_FONT_SHA256 = "9fa9a0d8d68bceb7d5a3d2b105fd8f624e16d84d43aa6ee4990e47b632303e90"

# the Saturn Maria's plate, measured on gen_mar_hud.build_art()'s plate (u 168 v 136 64x24, its indices
# printed row by row): border 8 (v 140 and 155, u 168 and 231), frame 12/13 (v 141, 154), corner ornaments 11/12 at u 169-178
# and u 221-230 (v 142-153), the navy 9 inside, MARIA in 15 at u 182-217 v 144-151 (and no other 15)
MAR_PLATE_TEXT = "瑪莉亞"
MAR_PLATE_AREA = (177, 143, 222, 152)  # u0 v0 u1 v1: the navy between the ornaments (v 142 / 153 have them at u 177-178 and 221-222), only 9 and 15 in it
MAR_PLATE_X = 186                      # 瑪莉亞 (29 wide, u 186-214) centred on MARIA (u 182-217, middle 199.5; odd on even: half a dot right)
MAR_PLATE_BOTTOM = 151                 # MARIA's bottom row: 瑪莉亞 (9 high) on v 143-151
MAR_PLATE_INK, MAR_PLATE_BG = 15, 9    # MARIA's index and the navy's (MarHudPalettes glows CLUT 0x106's 15 and 9)

HP_LETTER_INK, HP_BLUE_INDEX = 10, 2     # the letters' index in retail, theirs here
HP_CLUT = 0x171
HP_BLUE = 0 | (248 >> 3) << 5 | 0 << 10   # bright green (0,248,0), 15-bit (the name kept from the blue it was first)


def decode(data):
    """file -> vram[y][x] halfwords (y 0-255 local, x 0-1023)"""
    vram = [[0] * 1024 for _ in range(256)]
    for n in range(NCHUNK):
        x0, y0 = CHUNK_X[n & 31], (n << 6) & 0x80
        for y in range(128):
            vram[y0 + y][x0:x0 + 32] = list(struct.unpack_from("<32H", data, n * CHUNK + y * 64))
    return vram


def encode_into(data, vram):
    out = bytearray(data)
    for n in range(NCHUNK):
        x0, y0 = CHUNK_X[n & 31], (n << 6) & 0x80
        for y in range(128):
            struct.pack_into("<32H", out, n * CHUNK + y * 64, *vram[y0 + y][x0:x0 + 32])
    return bytes(out)


def get4(vram, tpx, u, v):
    return (vram[v][tpx + u // 4] >> ((u & 3) * 4)) & 15


def set4(vram, tpx, u, v, c):
    s = (u & 3) * 4
    vram[v][tpx + u // 4] = (vram[v][tpx + u // 4] & ~(15 << s)) | (c << s)


def crop(vram, tpx, u, v, w, h):
    return [[get4(vram, tpx, u + x, v + y) for x in range(w)] for y in range(h)]


def cov(text, face, h, track):
    return AF.vector_cov(text, AF.face_path(face), h, AF.ASPECT["banner"], track)


# ------------------------------------------------------------ pictures ----
def loading_art():
    """血脈覺醒中: each body dot (coverage >= 0.5) its row's ramp index, the rest of the edge 2-4 by
    coverage, ringed by 1 -> ({(x, y): i}, w, h)"""
    c, w, h = cov(LOADING_TEXT, LOADING_FACE, LOADING_H, LOADING_TRACK)
    rows = [y for y in range(h) if any(v >= 0.5 for v in c[y])]
    top, bot = rows[0], rows[-1]
    art = {}
    for y in range(h):
        step = min(10, max(0, int(round((y - top) / max(1, bot - top) * 10))))
        for x in range(w):
            if c[y][x] >= 0.5:
                art[(x + 1, y + 1)] = RAMP0 + step
            elif c[y][x] > 0.05:
                art[(x + 1, y + 1)] = 2 + min(2, int(c[y][x] * 6))
    body = set(art)
    for x, y in body:
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                art.setdefault((x + dx, y + dy), 1)
    return art, w + 2, h + 2


def dot_art(bottom):
    """a 3x3 dot (the ramp's indices of its rows) ringed by 1, its body's bottom row `bottom` (art
    rows) -> {(x, y): i} from its ring's top-left"""
    art = loading_art()[0]
    ramp = {y: c for (x, y), c in art.items() if c >= RAMP0}
    dot = {}
    for y in range(bottom - 2, bottom + 1):
        for x in range(1, 4):
            dot[(x, y)] = ramp[y]
    for x, y in list(dot):
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                dot.setdefault((x + dx, y + dy), 1)
    return dot


def draw_loading(vram):
    tpx = TPX["loading"]
    u0, v0, w, h = LOADING
    for y in range(v0, v0 + h):
        for x in range(u0, u0 + w):
            set4(vram, tpx, x, y, 0)
    art, aw, ah = loading_art()
    ox, oy = LOADING_X, v0
    assert u0 < ox and ox + aw <= u0 + 8 * DOT_STRIPS[0] and v0 <= oy and oy + ah < v0 + h, (ox, oy, aw, ah)
    for (x, y), c in art.items():
        set4(vram, tpx, ox + x, oy + y, c)
    bottom = max(y for (x, y), c in art.items() if c >= RAMP0)
    for s in DOT_STRIPS:
        for (x, y), c in dot_art(bottom).items():
            set4(vram, tpx, u0 + 8 * s + 1 + x, oy + y, c)


def put_loading_clut(data):
    out = bytearray(data)
    struct.pack_into("<16H", out, 0x40000 + (LOADING_CLUT - 0x100) * 32, *LOADING_COLOURS)
    return bytes(out)


_PIXEL_FONT = {}


def pixel_font(path=PLATE_FONT):
    """the BDF (sha256 checked: ValueError if it is not the released file) -> code point ->
    (w, h, rows of 0/1)"""
    if path not in _PIXEL_FONT:
        data = rd(path)
        got = hashlib.sha256(data).hexdigest()
        if got != PLATE_FONT_SHA256:
            raise ValueError("%s: sha256 %s, not the Fusion Pixel 10px zh_TW release file" % (path, got))
        font, cur, bbx, rows = {}, None, None, None
        for ln in data.decode("utf-8", "replace").splitlines():
            p = ln.split()
            if not p:
                continue
            if p[0] == "ENCODING":
                cur = int(p[1])
            elif p[0] == "BBX":
                bbx = (int(p[1]), int(p[2]))
            elif p[0] == "BITMAP":
                rows = []
            elif p[0] == "ENDCHAR":
                w, h = bbx
                nb = (w + 7) // 8 * 8
                font[cur] = (w, h, [[r >> (nb - 1 - i) & 1 for i in range(w)] for r in rows])
                rows = None
            elif rows is not None:
                rows.append(int(p[0], 16))
        _PIXEL_FONT[path] = font
    return _PIXEL_FONT[path]


def plate_art(text):
    """the characters' bitmaps side by side, 1 dot apart, bottoms aligned -> ({(x, y)}, w, h)"""
    font = pixel_font()
    glyphs = [font[ord(ch)] for ch in text]
    h = max(g[1] for g in glyphs)
    pts, x = set(), 0
    for w, gh, rows in glyphs:
        pts |= {(x + i, h - gh + y) for y, r in enumerate(rows) for i, b in enumerate(r) if b}
        x += w + 1
    return pts, x - 1, h


def draw_plate(vram, retail):
    """RICHTER (the retail 15s in NAME_AREA) to navy, 里希特 from PLATE_X on PLATE_BOTTOM; the rest of
    the plate (frame, REST, x, 00) is retail's"""
    tpx = TPX["plate"]
    x0, y0, x1, y1 = NAME_AREA
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            if get4(retail, tpx, x, y) == 15:
                set4(vram, tpx, x, y, 9)
    name, nw, nh = plate_art(PLATE_TEXT)
    oy = PLATE_BOTTOM - nh + 1
    assert PLATE_X + nw - 1 <= x1 and oy >= y0, (nw, nh)
    for x, y in name:
        set4(vram, tpx, PLATE_X + x, oy + y, 15)


def draw_mar_plate(vram):
    """the Saturn Maria's plate (gen_mar_hud.py's): the letters (MAR_PLATE_INK in MAR_PLATE_AREA:
    MARIA, or an earlier run's 瑪莉亞) to the navy, 瑪莉亞 from MAR_PLATE_X on MAR_PLATE_BOTTOM in
    MARIA's ink; the rest of the plate is gen_mar_hud's"""
    tpx = TPX["mar_plate"]
    x0, y0, x1, y1 = MAR_PLATE_AREA
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            if get4(vram, tpx, x, y) == MAR_PLATE_INK:
                set4(vram, tpx, x, y, MAR_PLATE_BG)
    name, nw, nh = plate_art(MAR_PLATE_TEXT)
    oy = MAR_PLATE_BOTTOM - nh + 1
    assert x0 <= MAR_PLATE_X and MAR_PLATE_X + nw - 1 <= x1 and oy >= y0, (nw, nh)
    for x, y in name:
        set4(vram, tpx, MAR_PLATE_X + x, oy + y, MAR_PLATE_INK)


def blue_hp(vram, data):
    """the HP circle's letters as HP_BOLD in HP_LETTERS: its dots HP_BLUE_INDEX, the rest of the
    box the circle's HP_CIRCLE_INK (the retail letters' 10s gone); CLUT HP_CLUT's HP_BLUE_INDEX to
    HP_BLUE -> the file's bytes"""
    tpx = TPX["hp"]
    u0, v0, w, h = HP_LETTERS
    assert len(HP_BOLD) == h and all(len(r) == w for r in HP_BOLD)
    for y in range(v0, v0 + h):
        for x in range(u0, u0 + w):
            # retail: the circle and the letters; again (idempotent): the circle and the bold letters
            assert get4(vram, tpx, x, y) in (HP_CIRCLE_INK, HP_LETTER_INK, HP_BLUE_INDEX), (x, y)
            dot = HP_BOLD[y - v0][x - u0] == "X"
            set4(vram, tpx, x, y, HP_BLUE_INDEX if dot else HP_CIRCLE_INK)
    out = bytearray(encode_into(data, vram))
    struct.pack_into("<H", out, 0x40000 + (HP_CLUT - 0x100) * 32 + HP_BLUE_INDEX * 2, HP_BLUE)
    return bytes(out)


def logo_bytes(path=LOGO_SRC):
    """the Japanese logo cut from LOGO_SRC (sha256 checked: ValueError if it is not there): its 64
    rows of 64 halfwords, then the 512 bytes of CLUTs 0x1D0-0x1DF"""
    data = rd(path)
    vram, (u, v, w, h), tpx = decode(data), LOGO_RECT, TPX["logo"]
    clut = 0x40000 + (LOGO_CLUT - 0x100) * 32
    art = b"".join(struct.pack("<64H", *vram[v + y][tpx + u // 4:tpx + (u + w) // 4]) for y in range(h)) + \
        data[clut:clut + 512]
    got = hashlib.sha256(art).hexdigest()
    if got != LOGO_ART_SHA256:
        raise ValueError("%s: sha256 %s, not the Japanese logo this tool wants" % (path, got))
    return art


def logo_art(path=LOGO_SRC):
    """the Japanese logo -> (64 rows of 64 halfwords, the 512 bytes of CLUTs 0x1D0-0x1DF)"""
    data = logo_bytes(path)
    return [list(struct.unpack_from("<64H", data, y * 128)) for y in range(64)], data[8192:]


def draw_logo(vram):
    """the logo's dots into LOGO_RECT -> its 512 bytes of CLUTs (for put_logo_clut)"""
    rows, clut = logo_art()
    tpx, (u, vv, w, h) = TPX["logo"], LOGO_RECT
    for y in range(h):
        vram[vv + y][tpx + u // 4:tpx + (u + w) // 4] = rows[y]
    return clut


def put_logo_clut(data, clut):
    out = bytearray(data)
    out[0x40000 + (LOGO_CLUT - 0x100) * 32:0x40000 + (LOGO_CLUT - 0x100) * 32 + 512] = clut
    return bytes(out)


def game(data):
    """F_GAME (retail) -> its zh-TW copy"""
    v = decode(data)
    draw_loading(v)
    clut = draw_logo(v)
    return put_loading_clut(put_logo_clut(blue_hp(v, data), clut))


def game2(data, retail=None):
    """F_GAME2 (gen_mar_hud.py's, or this tool's own output) -> zh-TW. The
    rectangles start from the retail file's (retail: its bytes, default
    disks/us), not the input's, which an earlier run may have drawn on"""
    if retail is None:
        retail = rd(os.path.join(ROOT, "disks/us/BIN/F_GAME2.BIN"))
    retail = decode(retail)
    v = decode(data)
    for k, (u, vv, w, h) in RECTS_GAME2.items():
        tpx = TPX[k]
        for y in range(vv, vv + h):
            for x in range(u, u + w):
                set4(v, tpx, x, y, get4(retail, tpx, x, y))
    draw_loading(v)
    draw_plate(v, retail)
    draw_mar_plate(v)
    clut = draw_logo(v)
    return put_loading_clut(put_logo_clut(encode_into(data, v), clut))


def rects_retail(data, retail, rects):
    v, r = decode(data), decode(retail)
    return all(crop(v, TPX[k], *rect) == crop(r, TPX[k], *rect) for k, rect in rects.items())


def has_zh(data, zh, rects):
    """any of the rectangles holds this tool's picture"""
    v, z = decode(data), decode(zh)
    return any(crop(v, TPX[k], *rect) == crop(z, TPX[k], *rect) for k, rect in rects.items())


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--disks", default=os.path.join(ROOT, "disks/us"), help="retail BIN/F_GAME.BIN, BIN/F_GAME2.BIN")
    ap.add_argument("--install", default=os.path.join(ROOT, "build/us"),
                    help="where F_GAME.BIN goes and F_GAME2.BIN is patched (default build/us)")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    g1 = rd(os.path.join(a.disks, "BIN/F_GAME.BIN"))
    g2r = rd(os.path.join(a.disks, "BIN/F_GAME2.BIN"))
    on = os.environ.get("MOD_ZHTW") == "1"
    p1, p2 = os.path.join(a.install, "F_GAME.BIN"), os.path.join(a.install, "F_GAME2.BIN")
    if a.check:
        errs = []
        cur2 = rd(p2) if os.path.exists(p2) else None
        if on:
            if not os.path.exists(p1) or rd(p1) != game(g1):
                errs.append("%s is not the zh-TW F_GAME" % p1)
            if cur2 is None or game2(cur2, g2r) != cur2 or rects_retail(cur2, g2r, RECTS_GAME2):
                errs.append("%s does not have the zh-TW pictures" % p2)
        else:
            if os.path.exists(p1) and has_zh(rd(p1), game(g1), RECTS_GAME):
                errs.append("%s has zh-TW pictures in an off build" % p1)
            if cur2 is not None and has_zh(cur2, game2(g2r, g2r), RECTS_GAME2):
                errs.append("%s has zh-TW pictures in an off build" % p2)
        for e in errs:
            print("FAIL zh_game_art: " + e)
        if not errs:
            print("OK   zh_game_art: %s" % ("F_GAME, F_GAME2 in Chinese" if on else "no zh-TW pictures"))
        return 1 if errs else 0
    if not on:
        print("zh_game_art: MOD_ZHTW != 1, nothing written")
        return 0
    z1 = game(g1)
    z2 = game2(rd(p2), g2r)
    wr(p1, z1)
    wr(p2, z2)
    print("zh_game_art: F_GAME.BIN (Now Loading, the HP letters' green, the Japanese logo), F_GAME2.BIN (Now Loading,"
          " Richter's name, the Saturn Maria's name, the Japanese logo)"
          " -> %s"
          % a.install)
    return 0


if __name__ == "__main__":
    sys.exit(main())
