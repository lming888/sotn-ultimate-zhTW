#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
# zh-TW build (MOD_ZHTW=1): the title flow's English art redrawn in Chinese.
# build_disc.sh runs it in its MOD_ZHTW=1 block (after build_ptbr.py --header)
# with --install build/us: the two files take the retail ones' place on the
# disc (same sizes, so no sector moves).
#
# Inputs (read only): the retail disks/us/ST/SEL/F_SEL.BIN, BIN/F_TITLE1.BIN,
# and two fonts: the menu's six buttons and the
# logo words 選擇你的 / 命運 in Source Han Serif TW (zh_art_font.py;
# the logo words drawn 1x), the rest in the
# zh-TW font mods/sotn-ultimate/zhtw/font/fusion-pixel-12px-monospaced-zh_tw.bdf
# (Fusion Pixel 12px, the Ark Pixel family; read with zhtw_glyphs.load_bdf).
#
# Outputs (--out, never the retail names: build_ptbr.py --header deletes
# build/us/F_SEL.BIN and F_TITLE1.BIN whenever MOD_PTBR != 1):
#   zh_F_SEL.BIN      F_SEL with the five retail buttons (Name entry, File
#                     select, Name change, File copy, File delete) and the
#                     save box's Name / Place labels redrawn in place, and five
#                     new word sprites (選擇你的 / 命運, 夜曲賞析, 等級, 時間) in
#                     unused space of tpage 0xD (u 0x20-0x8F v 0x48-0x77)
#   zh_F_TITLE1.BIN   F_TITLE1 with the JOURNEY card redrawn in place (PRESS START
#                     BUTTON: the retail strips)
#   zh_sel_soundbtn.bin  the mod's Sound mode button (128x32 4bpp, the layout
#                     of gen_sel_soundmode.py --bin / g_ModSoundBtnPix)
#   zh_sel_art.json   every changed rectangle (VRAM / tpage u v w h) per item
# All pixels are palette indices the retail art already uses for that kind of
# element (see STYLES); no new colours, no CLUT changes.
import argparse
import json
import os
import re
import struct
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "../../.."))
sys.path.insert(0, HERE)
import zhtw_glyphs as G  # noqa: E402
import zh_art_font as AF  # noqa: E402

BDF = os.path.join(ROOT, "mods/sotn-ultimate/zhtw/font/fusion-pixel-12px-monospaced-zh_tw.bdf")
CHUNK = 0x2000
# a 0x2000-byte chunk is 32x128 halfwords at x CHUNK_X[n & 31], y (n << 6) &
# 0x80 (dra/cd.c func_801080DC, D_800AC998; F_TITLE1 adds 0x100: its chunks
# are the title load's 32-63). Same table as gen_sel_soundmode.py.
CHUNK_X = [0x200 + (n >> 2) * 0x40 + (n & 1) * 0x20 for n in range(32)]

# ---- translations (in-game strings already use these) ----
BUTTONS = {  # name: (u, v) in tpage 0xC (2C048.c g_MenuHeadGfxU/V), text
    "nameentry": (0x00, 0xC0, "輸入名稱"),
    "fileselect": (0x80, 0x90, "選擇檔案"),
    "namechange": (0x00, 0xE0, "更改名稱"),
    "filecopy": (0x00, 0x80, "複製檔案"),
    "filedelete": (0x00, 0xA0, "刪除檔案"),
}
# the sound mode's button and its page title read 夜曲賞析
SOUND_BTN_TEXT = "夜曲賞析"
DESTINY_TEXT = "選擇你的命運"
SOUND_TITLE_TEXT = "夜曲賞析"
LV_TEXT, TIME_TEXT = "等級", "時間"
NAME_TEXT, PLACE_TEXT = "名稱", "地點"
# the title's PRESS START BUTTON is the retail gold strips: F_TITLE1's tpage 0x18 u 0x80 v 0xB0 / 0xC0 / 0xD0 not written
BTN_W, BTN_H = 128, 32
# the buttons' first character BTN_CAP_H dots tall
# (the ink of 國), the rest BTN_REST_H (draw_button_a)
BTN_CAP_H, BTN_REST_H = 19, 13
# the new sprites SEL draws (their u v w h go into --header); 等級 / 時間 are
# drawn but stay unused: the save box keeps lv / TIME
HEADER_ITEMS = ("destiny1", "destiny2", "soundtitle", "newgame", "csname")

# The save screen's NEW GAME (DrawString16x16 in 2C048.c), the Player select
# header and the three names (2C048_mod_player_select.h: the Saturn cells' English)
# and the prologue's JOURNEY card (F_TITLE1). The card windows' CARD stays the retail
# English letters
NEWGAME_TEXT = "新遊戲"
CHARSEL_HEADER_TEXT = "選擇角色"  # as 選擇檔案; drawn into the Saturn header (charsel_header_art)
CHARSEL_NAMES = ("阿魯卡多", "里希特", "瑪莉亞")  # g_ModCharsel's ids 0 1 2
JOURNEY_TEXT = ("回到 1792 年", "羅馬尼亞的外西凡尼亞鄉間")
H_NEWGAME = 13  # Source Han Serif TW Bold (zh_art_font.gothic), as the 16-dot letters' cells
H_CHARSEL = 12  # the names: one dot less (SHELF2's 16 rows)
# tpage 0xD's last 16 rows: all 0 in retail F_SEL, and no SEL prim on tpage 0xD reads
# below v 239 (the wide windows v 0x78-0xEF, the panels' box up to v 0xF0 - b)
SHELF2 = (0xD, 0, 240, 255, 255)
SHELF2_ITEMS = ("csname", "newgame")
# the card windows (GFX_WND_CARD_1: tpage 0xC u 0xB0, _2: tpage 0xD u 0x90, 0x50 x 0x78
# from v 0): not written (their CARD plates are the retail art)
CARD_WINDOWS = (("card1", 0xC, 0xB0, 0x50, 0x78), ("card2", 0xD, 0x90, 0x50, 0x78))
# the JOURNEY card: F_TITLE1 tpage 0x1C u 0-255 v 0-31 (two English lines, rows 2-14 u 38-191
# and 17-29 u 4-226; the Japanese line under them, v 33-44, is not drawn by the US game),
# drawn 1:1 in the 320-wide mode: Source Han Serif TW SemiBold at aspect 1, index = brightness
JOURNEY_RECT = (0x1C, 0, 0, 256, 32)
JOURNEY_CX = 115  # the English lines' middle ((4 + 226) / 2)
JOURNEY_CY = (8, 23)
JOURNEY_H = 11
JOURNEY_TRACK = 1

# unused space for the new sprites: tpage 0xD u 0x20-0x8F v 0x48-0x77 (no
# prim reads it: logo quad u 0-0x8F v 0-0x47, small frame u 0-0x1F v
# 0x48-0x67, card 2 u 0x90-0xDF v 0-0x77, wide window v 0x78+); a 1 px guard
FREE = (0xD, 0x21, 0x49, 0x8E, 0x76)  # tpage, u0, v0, u1, v1 (inclusive)


def need_chars():
    s = "".join(t for _, _, t in BUTTONS.values()) + SOUND_BTN_TEXT + DESTINY_TEXT + \
        SOUND_TITLE_TEXT + LV_TEXT + TIME_TEXT + NAME_TEXT + PLACE_TEXT
    return sorted(set(c for c in s if c != " "))


# ---------------------------------------------------------------- VRAM ----
def decode(data, nchunks):
    """file -> vram[y][x] halfwords (y local 0-255, x absolute 0-1023)"""
    vram = [[0] * 1024 for _ in range(256)]
    for n in range(nchunks):
        x0, y0 = CHUNK_X[n & 31], (n << 6) & 0x80
        for y in range(128):
            row = struct.unpack_from("<32H", data, n * CHUNK + y * 64)
            vram[y0 + y][x0:x0 + 32] = row
    return vram


def encode(vram, nchunks, size):
    out = bytearray(size)
    for n in range(nchunks):
        x0, y0 = CHUNK_X[n & 31], (n << 6) & 0x80
        for y in range(128):
            struct.pack_into("<32H", out, n * CHUNK + y * 64, *vram[y0 + y][x0:x0 + 32])
    return bytes(out)


def get4(vram, tpx, u, v):
    """4bpp pixel; tpx = the tpage's halfword x (tpage & 0xF) * 64"""
    return (vram[v][tpx + u // 4] >> ((u & 3) * 4)) & 15


def set4(vram, tpx, u, v, c):
    s = (u & 3) * 4
    h = vram[v][tpx + u // 4]
    vram[v][tpx + u // 4] = (h & ~(15 << s)) | (c << s)


def crop(vram, tpx, u, v, w, h):
    return [[get4(vram, tpx, u + x, v + y) for x in range(w)] for y in range(h)]


def paste(vram, tpx, u, v, img):
    for y, row in enumerate(img):
        for x, c in enumerate(row):
            set4(vram, tpx, u + x, v + y, c)


# ---------------------------------------------------------------- text ----
_FONT = None


def font():
    global _FONT
    if _FONT is None:
        _FONT = G.load_bdf(BDF)
        missing = [c for c in need_chars() if ord(c) not in _FONT]
        assert not missing, "font lacks %s" % "".join(missing)
    return _FONT


def text_mask(text, sx=1, sy=1, space=4):
    """body pixels of a line: CJK on the 12-dot cell (its own 1 dot of
    spacing), half-width glyphs trimmed to their ink + 1 dot; scaled sx x sy
    (nearest), trimmed to the ink. -> (set of (x, y), w, h)"""
    f = font()
    pts, x = set(), 0
    for ch in text:
        if ch == " ":
            x += space
            continue
        rows = f[ord(ch)]
        ink = [(cx, cy) for cy in range(12) for cx in range(12) if rows[cy] >> (11 - cx) & 1]
        if ord(ch) >= 0x2E80:
            lo, adv = 0, 12
        else:
            lo = min(p[0] for p in ink)
            adv = max(p[0] for p in ink) - lo + 2
        for cx, cy in ink:
            pts.add((x + cx - lo, cy))
        x += adv
    big = {(px * sx + i, py * sy + j) for px, py in pts for i in range(sx) for j in range(sy)}
    x0 = min(p[0] for p in big)
    y0 = min(p[1] for p in big)
    big = {(px - x0, py - y0) for px, py in big}
    return big, max(p[0] for p in big) + 1, max(p[1] for p in big) + 1


N8 = [(dx, dy) for dy in (-1, 0, 1) for dx in (-1, 0, 1) if dx or dy]
N4 = [(-1, 0), (1, 0), (0, -1), (0, 1)]


def ring(pts, nb):
    return {(x + dx, y + dy) for x, y in pts for dx, dy in nb} - pts


def style_gothic(body, h):
    # DrawString16x16's sheet (u 0x80 v 0xB0): outline 2 (no 1), white body
    # with 4 / 3 toward the bottom
    out = {}
    for x, y in body:
        out[(x, y)] = 3 if y == h - 1 else 4 if y >= h - 3 else 5
    for p in ring(body, N8):
        out[p] = 2
    return out


def style_label(body, h):
    # the save box's "Name :" / "Place :" (u 0x80 / 0xA8 v 0xF0): white body,
    # 4 on the top row, 4 then 3 on the bottom rows, outline 2 and a 1 fringe
    out = {}
    for x, y in body:
        out[(x, y)] = 4 if y == 0 or y == h - 2 else 3 if y == h - 1 else 5
    o2 = ring(body, N8)
    for p in o2:
        out[p] = 2
    for p in ring(body | o2, N4):
        out[p] = 1
    return out


def style_small(body, h):
    # "lv" / "TIME" (u 0xE0 / 0xE8 v 0x80): outline 1, 4 on the top and bottom
    # rows, 5 between
    out = {}
    for x, y in body:
        out[(x, y)] = 4 if y in (0, h - 1) else 5
    for p in ring(body, N8):
        out[p] = 1
    return out


STYLES = {  # the indices each kind of element may write
    "button": {1, 3, 4, 5}, "gothic": {2, 3, 4, 5}, "label": {1, 2, 3, 4, 5},
    "small": {1, 4, 5},
    "journey": set(range(1, 16)),
}


STYLE_FN = {"gothic": style_gothic, "label": style_label, "small": style_small}


def styled(text, fn, sx=1, sy=1):
    body, w, h = text_mask(text, sx, sy)
    art = fn(body, h)
    x0 = min(p[0] for p in art)
    y0 = min(p[1] for p in art)
    art = {(x - x0, y - y0): c for (x, y), c in art.items()}
    return art, max(p[0] for p in art) + 1, max(p[1] for p in art) + 1


# ------------------------------------------------------------- buttons ----
def button_template(sel):
    """the five retail buttons with their words removed (gen_sel_soundmode.py's
    method: per pixel, the most common value among the buttons whose word
    (3 / 4 / 5 and their outline) does not cover it)"""
    tpx = 0xC * 64
    btn = {k: crop(sel, tpx, u, v, BTN_W, BTN_H) for k, (u, v, _) in BUTTONS.items()}
    word = (3, 4, 5)

    def word_mask(b):
        m = [[False] * BTN_W for _ in range(BTN_H)]
        for y in range(BTN_H):
            for x in range(BTN_W):
                if x < 8 or y < 7:
                    continue
                for yy in range(max(0, y - 1), min(BTN_H, y + 2)):
                    for xx in range(max(0, x - 1), min(BTN_W, x + 2)):
                        if b[yy][xx] in word:
                            m[y][x] = True
        return m

    masks = {k: word_mask(b) for k, b in btn.items()}
    tmpl = [[0] * BTN_W for _ in range(BTN_H)]
    for y in range(BTN_H):
        for x in range(BTN_W):
            c = Counter(btn[k][y][x] for k in btn if not masks[k][y][x])
            if c:
                tmpl[y][x] = c.most_common(1)[0][0]
            elif x < 31:
                tmpl[y][x] = None
    for y in range(BTN_H):
        for x in range(BTN_W):
            if tmpl[y][x] is None:
                for dx in (-7, 7, -14, 14, -21, 21):
                    if 0 <= x + dx < BTN_W and tmpl[y][x + dx] is not None \
                            and not any(masks[k][y][x + dx] for k in btn):
                        tmpl[y][x] = tmpl[y][x + dx]
                        break
                else:
                    tmpl[y][x] = 6
    return tmpl


def draw_button_a(tmpl, text):
    """the first character BTN_CAP_H tall (zh_art_font.button_cap)
    centred on the blue box (x 16), the rest BTN_REST_H tall (Source Han Serif TW Bold, the menu's
    aspect and track, q_light with a 1-dot outline) from x 32; both pictures' bottom row on row 30"""
    img = [row[:] for row in tmpl]
    cap, cw, ch = AF.button_cap(text[0], BTN_CAP_H)
    cx, cy = 16 - cw // 2, 31 - ch
    assert cy >= 0 and cx >= 0 and cx + cw <= 32, (text, cw, ch, cx, cy)
    for (x, y), c in cap.items():
        img[cy + y][cx + x] = c
    cov, w, h = AF.vector_cov(text[1:], AF.face_path("shs_b"), BTN_REST_H, AF.ASPECT["menu"], AF.TRACK["rest"])
    rest, rw, rh = AF.q_light(cov, w, h, 1)
    rx, ry = 32, 31 - rh
    assert rx + rw <= BTN_W and ry >= 0, (text, rw, rh)
    for (x, y), c in rest.items():
        img[ry + y][rx + x] = c
    return img


def destiny_h():
    """the logo words' height: zh_art_font.H gothic, one dot less while the two
    lines do not fit side by side on one shelf of FREE"""
    free_w = FREE[3] - FREE[1] + 1
    gh = AF.H["gothic"]
    while AF.gothic(DESTINY_TEXT[:4], gh)[1] + 1 + AF.gothic(DESTINY_TEXT[4:], gh)[1] > free_w:
        gh -= 1
    return gh


def charsel_names_art():
    """the three names side by side, each centred in a slot as wide as the widest
    -> (art, w, h, slot)"""
    names = [AF.norm(AF.gothic(t, H_CHARSEL)[0]) for t in CHARSEL_NAMES]
    slot = max(w for _, w, _ in names)
    nh = max(h for _, _, h in names)
    art = {}
    for i, (a, w, h) in enumerate(names):
        ox, oy = i * slot + (slot - w) // 2, (nh - h) // 2
        for (x, y), c in a.items():
            art[(ox + x, oy + y)] = c
    return art, slot * 3, nh, slot


# ------------------------------------------------- Player select header ----
# the Saturn "Player select" header (gen_title_portraits.py's
# src/st/sel/mod_charsel_gfx.h: 18 x 4 cells, tiles 1-66 its own, CLUT g_ModCharselClut4[0]: 1-5
# the letters' grey ramp, the menu's own 0x200 one; 6-8 the box's blues; 9-12 the gold) keeps its
# box and ornament and is drawn in Chinese the way the main menu's buttons are (輸入名稱): the
# English letters erased (the box's P to the box's blue 6, the others see-through, with their dark
# 1 outline where that is not the gold's), 選 in the box, 擇角色 after it over the ornament.
# SEL stretches the quad 144 -> MOD_CHARSEL_SX(144) dots across (91 / 80), so the characters are
# drawn that much narrower: on screen they keep the menu's proportions.
# --charsel-gfx writes the whole file again as mod_charsel_gfx_zhtw.h with the header's tiles
# swapped (2C048_mod_player_select.h includes that one under MOD_ZHTW): no more tiles than the
# English header's, so SEL's rodata does not grow.
CHARSEL_TILES_DECL = "const u32 g_ModCharselTiles[] MOD_RO = {"
CHARSEL_HW, CHARSEL_HH = 18, 4
CHARSEL_EN_TILES = 66
CHARSEL_BOX_X = 32  # the box: x 1-31 (zh_art_font.BOX)
CHARSEL_GOLD = (9, 10, 11, 12)
CHARSEL_SX = 91 / 80  # MOD_CHARSEL_PORTRAIT_W / MOD_CHARSEL_TEX_W


def _charsel_q(text, h):
    cov, w, hh = AF.vector_cov(text, AF.face_path("shs_b"), h, AF.ASPECT["menu"] * CHARSEL_SX,
                               AF.TRACK["rest"])
    return AF.q_light(cov, w, hh, 1)


def charsel_header_text():
    """-> ((選擇角色's art, x, y, w, h),) in the header's 144 x 32: one line, every character
    btn_rest tall, 選 centred across the box's inside
    (zh_art_font.BOX_IN), the outline's bottom on row 30"""
    bx0, by0, bx1, by1 = AF.BOX_IN
    art, w, h = _charsel_q(CHARSEL_HEADER_TEXT, AF.H["btn_rest"])
    x = bx0 + (bx1 - bx0 + 1 - _charsel_q(CHARSEL_HEADER_TEXT[0], AF.H["btn_rest"])[1]) // 2
    return ((art, x, 31 - h, w, h),)


def charsel_header_art(en):
    """the English header (rows of indices, 144 x 32) -> the Chinese one"""
    hh, ww = len(en), len(en[0])
    out = [r[:] for r in en]

    def near_gold(x, y):
        return any(0 <= x + dx < ww and 0 <= y + dy < hh and en[y + dy][x + dx] in CHARSEL_GOLD
                   for dx in (-1, 0, 1) for dy in (-1, 0, 1))
    for y in range(hh):
        for x in range(1, ww):
            c = en[y][x]
            if x < CHARSEL_BOX_X:  # the box's P (grey, its 1 outline inside the box's edge)
                if c in (2, 3, 4, 5) or (c == 1 and 0 < y < 30 and x < 31):
                    out[y][x] = 6
            elif c in (2, 3, 4, 5) or (c == 1 and not near_gold(x, y)):
                out[y][x] = 0
    for art, ox, oy, w, h in charsel_header_text():
        assert 0 <= ox and ox + w <= ww and 0 <= oy and oy + h <= hh, (ox, oy, w, h)
        for (x, y), c in art.items():
            out[oy + y][ox + x] = c
    return out


def charsel_gfx_zh(src):
    """mod_charsel_gfx.h's text -> mod_charsel_gfx_zhtw.h's: the header's tiles (the tile list's
    first CHARSEL_EN_TILES lines) replaced by the Chinese header's, the other maps renumbered"""
    lines = src.split("\n")
    i0 = lines.index(CHARSEL_TILES_DECL)
    i1 = lines.index("};", i0)
    body = lines[i0 + 1:i1]
    assert not any(l.startswith("#") for l in body[:CHARSEL_EN_TILES])
    tiles = [[int(t, 16) for t in re.findall(r"0x[0-9A-Fa-f]+", l)] for l in body[:CHARSEL_EN_TILES]]
    assert all(len(t) == 8 for t in tiles)
    maps = {}
    for k, l in enumerate(lines):
        m = re.match(r"const u8 (g_ModCharselMap_\w+)\[(\d+)\] MOD_RO = \{$", l)
        if m:
            e = lines.index("};", k)
            maps[m.group(1)] = (k, e)
    hk, he = maps["g_ModCharselMap_header"]
    hmap = [int(t) for t in re.findall(r"\d+", " ".join(lines[hk + 1:he]))]
    assert len(hmap) == CHARSEL_HW * CHARSEL_HH and set(hmap) - {0} == set(range(1, CHARSEL_EN_TILES + 1))
    en = [[0] * (CHARSEL_HW * 8) for _ in range(CHARSEL_HH * 8)]
    for cy in range(CHARSEL_HH):
        for cx in range(CHARSEL_HW):
            t = hmap[cy * CHARSEL_HW + cx]
            for r in range(8 if t else 0):
                for i in range(8):
                    en[cy * 8 + r][cx * 8 + i] = (tiles[t - 1][r] >> (4 * i)) & 15
    zh = charsel_header_art(en)
    uniq, zmap = [], []
    for cy in range(CHARSEL_HH):
        for cx in range(CHARSEL_HW):
            t = tuple(sum(zh[cy * 8 + r][cx * 8 + i] << (4 * i) for i in range(8)) for r in range(8))
            if not any(t):
                zmap.append(0)
                continue
            if t not in uniq:
                uniq.append(t)
            zmap.append(uniq.index(t) + 1)
    assert len(uniq) <= CHARSEL_EN_TILES, len(uniq)
    shift = len(uniq) - CHARSEL_EN_TILES

    def renumber(l):
        return re.sub(r"\b\d+\b", lambda m: str(int(m.group()) + shift if int(m.group()) > CHARSEL_EN_TILES
                                                else int(m.group())), l)
    out = []
    for k, l in enumerate(lines):
        if k == i0 + 1:
            out += ["    " + ", ".join("0x%08X" % w for w in t) + "," for t in uniq]
        if i0 + 1 <= k < i0 + 1 + CHARSEL_EN_TILES:
            continue
        if hk < k < he:
            if k == hk + 1:
                out += ["    " + ", ".join(str(t) for t in zmap[r * CHARSEL_HW:(r + 1) * CHARSEL_HW]) + ","
                        for r in range(CHARSEL_HH)]
            continue
        if any(a < k < b for n, (a, b) in maps.items() if n != "g_ModCharselMap_header"):
            l = renumber(l)
        out.append(l)
    return ("// zh-TW (MOD_ZHTW=1): mod_charsel_gfx.h with the Player select header in Chinese, "
            "written by mods/sotn-ultimate/tools/zh_sel_art.py --charsel-gfx. Do not edit.\n" + "\n".join(out))

def sprite_art(item, text, style):
    """a new sprite's art: the logo lines in Source Han Serif TW, the others
    the 12-dot font -> (art, w, h)"""
    if item in ("destiny1", "destiny2"):
        return AF.gothic(text, destiny_h())
    if item == "newgame":
        return AF.gothic(text, H_NEWGAME)
    if item == "csname":
        return charsel_names_art()[:3]
    return styled(text, STYLE_FN[style])


def soundbtn_bin(img):
    return bytes(b for y in range(BTN_H) for x in range(0, BTN_W, 4)
                 for w16 in [sum(img[y][x + i] << (i * 4) for i in range(4))]
                 for b in (w16 & 0xFF, w16 >> 8))


def sel_header(snd, man):
    """the header SEL compiles in the zh-TW build (2C048_mod_sound_button.h includes it instead
    of gen_sel_soundmode.py's mod_sel_soundmode_gfx.h): the Sound mode button, the English
    header's declaration and size; MOD_ZH_ART_TPAGE and each HEADER_ITEMS sprite's
    MOD_ZH_ART_<ITEM>_U / _V / _W / _H, from the manifest"""
    words = struct.unpack("<%dH" % (len(snd) // 2), snd)
    rects = {r["item"]: r for r in man["F_SEL"]}
    tpages = {rects[k]["tpage"] for k in HEADER_ITEMS}
    assert len(tpages) == 1 and max(tpages) < 16, tpages  # one 4bpp page at y 0: its tpage value
    defs = ["#define MOD_ZH_ART_TPAGE 0x%X" % tpages.pop()]
    for k in HEADER_ITEMS:
        # csname: W one name's slot (SEL: U + id * W)
        defs += ["#define MOD_ZH_ART_%s_%s 0x%X" % (k.upper(), f.upper(),
                                                     rects[k]["slot" if (k, f) == ("csname", "w") else f])
                 for f in "uvwh"]
    lines = ["// generated by mods/sotn-ultimate/tools/zh_sel_art.py (MOD_ZHTW=1), do not edit",
             "#define MOD_SOUND_BTN_W %d" % BTN_W, "#define MOD_SOUND_BTN_H %d" % BTN_H,
             "static const u16 g_ModSoundBtnPix[] MOD_RO __attribute__((aligned(4))) = {"]
    for y in range(BTN_H):
        row = words[y * BTN_W // 4:(y + 1) * BTN_W // 4]
        lines.append("    " + ", ".join("0x%04X" % w for w in row) + ",")
    lines.append("};")
    return "\n".join(lines + defs) + "\n"


# ---------------------------------------------------------------- build ----
def rect(file, tpage, u, v, w, h, item, style):
    tp = tpage & 0xF
    return {"item": item, "style": style, "file": file, "tpage": tpage, "u": u, "v": v, "w": w, "h": h,
            "vram_x": tp * 64 + u // 4, "vram_y": v + (256 if tpage & 0x10 else 0),
            "vram_w": (u + w + 3) // 4 - u // 4}


def build(fsel, ftitle1):
    """-> (zh F_SEL bytes, zh F_TITLE1 bytes, sound button bytes, manifest)"""
    assert len(fsel) == 24 * CHUNK and len(ftitle1) == 32 * CHUNK
    sel = decode(fsel, 24)
    man = {"F_SEL": [], "F_TITLE1": [], "soundbtn": {}, "text": {}, "versions": AF.versions(),
           "faces": {k: v[0] for k, v in AF.FACES.items()}}
    tC, tD = 0xC * 64, 0xD * 64

    # (a) buttons in place, (a) Sound mode button standalone (Source Han Serif TW; the
    # first character larger, draw_button_a)
    tmpl = button_template(sel)
    for k, (u, v, text) in BUTTONS.items():
        paste(sel, tC, u, v, draw_button_a(tmpl, text))
        man["F_SEL"].append(rect("F_SEL", 0xC, u, v, BTN_W, BTN_H, k, "button"))
        man["text"][k] = text
    snd = draw_button_a(tmpl, SOUND_BTN_TEXT)
    man["soundbtn"] = {"w": BTN_W, "h": BTN_H, "vram_x": 960, "vram_y": 96,
                       "text": SOUND_BTN_TEXT}

    # (c) Name / Place in place: the word x 0-31 redrawn, the colon (x 32-39) kept
    for u, text, item in ((0x80, NAME_TEXT, "name"), (0xA8, PLACE_TEXT, "place")):
        art, w, h = styled(text, style_label)
        assert w <= 32 and h <= 16, (text, w, h)
        for y in range(16):
            for x in range(32):
                set4(sel, tC, u + x, 0xF0 + y, 0)
        ox, oy = 31 - w + 1, (16 - h) // 2
        for (x, y), c in art.items():
            set4(sel, tC, u + ox + x, 0xF0 + oy + y, c)
        man["F_SEL"].append(rect("F_SEL", 0xC, u, 0xF0, 32, 16, item, "label"))
        man["text"][item] = text

    # (a') (d) (c) new sprites, shelf-packed into the free block
    _, fu0, fv0, fu1, fv1 = FREE
    # 選擇你的命運: two lines cut after the 4th character, one
    # sprite each (its own outline at the cut), Source Han Serif TW; SEL draws them 1x
    new = [("destiny1", DESTINY_TEXT[:4], "gothic"), ("destiny2", DESTINY_TEXT[4:], "gothic"),
           ("lv", LV_TEXT, "small"), ("soundtitle", SOUND_TITLE_TEXT, "gothic"),
           ("time", TIME_TEXT, "small")]
    u, v, shelf = fu0, fv0, 0
    for item, text, st in new:
        art, w, h = sprite_art(item, text, st)
        if u + w - 1 > fu1:
            u, v, shelf = fu0, v + shelf + 1, 0
        assert u + w - 1 <= fu1 and v + h - 1 <= fv1, ("no room", item, w, h)
        for y in range(h):  # the block is all 0 in retail F_SEL: checked
            for x in range(w):
                assert get4(sel, tD, u + x, v + y) == 0, (item, u + x, v + y)
        for (x, y), c in art.items():
            set4(sel, tD, u + x, v + y, c)
        man["F_SEL"].append(rect("F_SEL", 0xD, u, v, w, h, item, st))
        man["text"][item] = text
        u, shelf = u + w + 1, max(shelf, h)

    # The names (equal slots, each centred) and 新遊戲 on SHELF2
    _, su0, sv0, su1, sv1 = SHELF2
    for y in range(sv0, sv1 + 1):  # all 0 in retail F_SEL: checked
        for x in range(su0, su1 + 1):
            assert get4(sel, tD, x, y) == 0, (x, y)
    art, w, nh, slot = charsel_names_art()
    u = su0
    assert u + w - 1 <= su1 and sv0 + nh - 1 <= sv1, ("no room", "csname", w, nh)
    for (x, y), c in art.items():
        set4(sel, tD, u + x, sv0 + y, c)
    r = rect("F_SEL", 0xD, u, sv0, w, nh, "csname", "gothic")
    r["slot"] = slot
    man["F_SEL"].append(r)
    man["text"]["csname"] = "/".join(CHARSEL_NAMES)
    u += slot * 3 + 1
    art, w, h = sprite_art("newgame", NEWGAME_TEXT, "gothic")
    assert u + w - 1 <= su1 and sv0 + h - 1 <= sv1, ("no room", "newgame", u, w, h)
    for (x, y), c in art.items():
        set4(sel, tD, u + x, sv0 + y, c)
    man["F_SEL"].append(rect("F_SEL", 0xD, u, sv0, w, h, "newgame", "gothic"))
    man["text"]["newgame"] = NEWGAME_TEXT

    # (b) PRESS START (title prims 0-2, 3410C.c: tpage 0x18 u 0x80, v 0xB0 / 0xC0 / 0xD0): it
    # keeps the retail strips, so nothing is written there
    tit = decode(ftitle1, 32)

    # The JOURNEY card, two lines centred on the English lines' middle
    jt, ju, jv, jw, jh = JOURNEY_RECT
    jx = (jt & 0xF) * 64
    for y in range(jv, jv + jh):
        for x in range(ju, ju + jw):
            set4(tit, jx, x, y, 0)
    for text, cy in zip(JOURNEY_TEXT, JOURNEY_CY):
        cov, w, h = AF.vector_cov(text, AF.face_path("shs_sb"), JOURNEY_H, 1.0, JOURNEY_TRACK)
        art, w, h = AF.norm(AF.q_grey(cov, w, h)[0])
        ox = int(round(JOURNEY_CX - (w - 1) / 2))
        oy = int(round(cy - (h - 1) / 2))
        assert ju <= ox and ox + w <= ju + jw and jv <= oy and oy + h <= jv + jh, (text, ox, oy, w, h)
        for (x, y), c in art.items():
            set4(tit, jx, ox + x, oy + y, c)
    man["F_TITLE1"].append(rect("F_TITLE1", jt, ju, jv, jw, jh, "journey", "journey"))
    man["text"]["journey"] = "/".join(JOURNEY_TEXT)
    # tit's y is the file's local y (0-255) = v of tpage 0x18
    return encode(sel, 24, len(fsel)), encode(tit, 32, len(ftitle1)), soundbtn_bin(snd), man


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--disks", default=os.path.join(ROOT, "disks/us"),
                    help="retail files (ST/SEL/F_SEL.BIN, BIN/F_TITLE1.BIN)")
    ap.add_argument("--out", default=os.path.join(ROOT, "build/us"))
    ap.add_argument("--install", help="also copy zh_F_SEL.BIN / zh_F_TITLE1.BIN here as F_SEL.BIN / "
                    "F_TITLE1.BIN (build_disc.sh: build/us, which makedisk takes over the retail "
                    "files; build_ptbr.py --header deletes them again in a build without MOD_ZHTW)")
    ap.add_argument("--header", help="write SEL's header here (sel_header; build_disc.sh: "
                    "src/st/sel/mod_sel_art_zhtw.h), only when its text changed")
    ap.add_argument("--charsel-gfx", nargs=2, metavar=("IN", "OUT"),
                    help="write IN (gen_title_portraits.py's mod_charsel_gfx.h) again as OUT with the "
                    "Player select header in Chinese (charsel_gfx_zh), only when its text changed")
    a = ap.parse_args()
    if os.environ.get("MOD_ZHTW") != "1":
        print("zh_sel_art: MOD_ZHTW != 1, nothing written")
        return 0
    fsel = open(os.path.join(a.disks, "ST/SEL/F_SEL.BIN"), "rb").read()
    ft1 = open(os.path.join(a.disks, "BIN/F_TITLE1.BIN"), "rb").read()
    zsel, zt1, zsnd, man = build(fsel, ft1)
    os.makedirs(a.out, exist_ok=True)
    for name, data in (("zh_F_SEL.BIN", zsel), ("zh_F_TITLE1.BIN", zt1),
                       ("zh_sel_soundbtn.bin", zsnd)):
        open(os.path.join(a.out, name), "wb").write(data)
    with open(os.path.join(a.out, "zh_sel_art.json"), "w", encoding="utf-8") as f:
        json.dump(man, f, ensure_ascii=False, indent=1)
    print("zh_sel_art: %d F_SEL rects, %d F_TITLE1 rects -> %s" % (
        len(man["F_SEL"]), len(man["F_TITLE1"]), a.out))
    if a.install:
        for name, data in (("F_SEL.BIN", zsel), ("F_TITLE1.BIN", zt1)):
            open(os.path.join(a.install, name), "wb").write(data)
        print("zh_sel_art: F_SEL.BIN, F_TITLE1.BIN -> %s" % a.install)
    if a.header:
        text = sel_header(zsnd, man)
        if not os.path.exists(a.header) or open(a.header, encoding="utf-8").read() != text:
            with open(a.header, "w", encoding="utf-8") as f:
                f.write(text)
        print("zh_sel_art: header -> %s" % a.header)
    if a.charsel_gfx:
        src, dst = a.charsel_gfx
        text = charsel_gfx_zh(open(src, encoding="utf-8").read())
        if not os.path.exists(dst) or open(dst, encoding="utf-8").read() != text:
            with open(dst, "w", encoding="utf-8") as f:
                f.write(text)
        print("zh_sel_art: Player select header -> %s" % dst)
    return 0


if __name__ == "__main__":
    sys.exit(main())