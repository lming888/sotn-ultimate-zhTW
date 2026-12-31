#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
# zh-TW build (MOD_ZHTW=1): the first-visit area name banners, and NO1's
# "Elevator activated." card that shares their slot, redrawn in Chinese in
# Source Han Serif TW (zh_art_font.py). The banners (after
# the JP ones): the Chinese name slanted (Bold, sheared), a thin rule,
# the JP English name under it, all at one size (ZH_H / EN_CAP), white
# (src/zhtw/stage_name_color_zhtw.h); the card as before (SemiBold, upright).
#
# In the build (build_disc.sh):
#   --header DIR  (before the link) every image of the retail overlays
#                 (--disks) is drawn and compressed with the repo's cmpgfx
#                 encoder; one that is not longer than the English it
#                 replaces is written over it after the link, one that is
#                 goes into the overlay's rodata: DIR/<stage>/mod_stage_name_zhtw.h
#                 (RO_SRC: the sources that include it under MOD_ZHTW); the
#                 plan (zh_stage_name_plan.json) into --out
#   --apply       (after the link) build/us/<BIN>.BIN: the in-place ones
#                 written, the graphics entries of the others pointed at the
#                 rodata copy (the overlay's map); the written ranges with
#                 their original bytes in build/us/zh_stage_name_applied.json
#                 (MOD_ZHTW off: put back), the ranges for check_stage_data.py
#                 in build/us/zh_stage_name_edits.json
#   --check       the BINs hold what --apply writes (off: nothing of it)
# TE1 / TE2 (the mod's stages) are drawn by their generators (gdn_assets.py,
# prs_assets.py: zh_mod_pixels under MOD_ZHTW).
#
# A banner is a 128x128 4bpp grey-level image (index = brightness 0-15) that
# the overlay decompresses into VRAM x 64 y 256 (tpage 17) from a graphics
# bank entry GFX_ENTRY(256, 64, 128, 128, data). Two drawers read it:
#   popup       src/st/e_stage_name_us.h EntityStageNamePopup (every US stage,
#               CHI / NZ0 included: their own copies are PSP only): two 116x40
#               halves, u 4-119 v 0-39 to screen x 12-127 and u 8-123 v 64-103
#               to x 128-243, rows y 157-196; CLUT 0x19D (the outline phase)
#               then 0x19F (the fill), so 1-14 are the letters' soft edges
#   titlecard   src/st/st0/title_card.c EntityStageTitleCard (the prologue,
#               ST0): line 1 u 0-0x6E v 0-14, line 2 u 0-0x7E v 16-41 (u1 0x6F /
#               0x7F, v2 0xF / 0x2A are the quads' far edges), CLUT
#               0x210 (stage_title_p: the gold ramp at ST0 0x1AD30)
#
# Inputs (read only): the overlay BINs (--bins: the retail data sections, or
# build/us for the mod's TE1 / TE2) and the save screen's area names
# mods/sotn-ultimate/zhtw/strings/B7.tsv (a banner without a B7 name carries
# its own).
import argparse
import hashlib
import json
import os
import re
import struct
import subprocess
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "../../.."))
sys.path.insert(0, HERE)
import zhtw_glyphs as G  # noqa: E402
import zh_art_font as AF  # noqa: E402

B7 = os.path.join(ROOT, "mods/sotn-ultimate/zhtw/strings/B7.tsv")
BASE = 0x80180000
SLOT_XY = 256 | (64 << 16)    # GFX_ENTRY: VRAM y 256 first, then x 64 (tpage 17)
SLOT_WH = 128 | (128 << 16)
OVERLAY_END = 0x801E0000      # check_stage_data.py VRAM_LIMITS

# the drawers' source rectangles: (u, v, w, h, x in the assembled line)
POPUP_RECTS = [(4, 0, 116, 40, 0), (8, 64, 116, 40, 116)]
POPUP_W, POPUP_H = 232, 40
CARD_RECTS = [(0, 0, 0x6F, 0xF), (0, 0x10, 0x7F, 0x2A - 0x10)]

# Every overlay whose layout places the popup (entity_layouts.json: E_STAGE_NAME_POPUP
# or id 0x09) plus the prologue's title card. "data": the image's offset in the
# BIN (the retail overlays; "scan" = the one slot entry that is not the
# placeholder WRP also carries: the mod-built TE1 / TE2 move between builds).
# "b7": the save screen's word keys, joined (DAI: the whole name is the first word's, the
# second word only a blank; LIB: 藏書 + 庫, Long's 32 dots hold two characters: B7.tsv);
# "zh": the banner's own name (TOP: the save screen's Keep cell is shared with the reverse castle and stays 主塔,
# the banner is drawn 惡魔城上層); "pending": no save screen name. "en": the US image's English (labels); "en_jp": the line drawn under the rule, the JP banners' English (TE1 /
# TE2, the mod's stages: the US names)
BANNERS = [
    {"bin": "ARE", "data": 0x521C, "en": "Colosseum", "en_jp": ["Colosseum"], "b7": ["0020"]},
    {"bin": "CAT", "data": 0x80D0, "en": "Catacombs", "en_jp": ["Catacomb"], "b7": ["0006"]},
    {"bin": "CHI", "data": 0x9B38, "en": "Abandoned Mine", "en_jp": ["Abandoned Pit to the Catacomb"],
     "b7": ["0010"]},
    {"bin": "DAI", "data": 0x16554, "en": "Royal Chapel", "en_jp": ["Royal Chapel"], "b7": ["0012"]},
    {"bin": "DRE", "data": 0xA88C, "en": "Nightmare", "en_jp": ["Nightmare"], "pending": "惡夢"},
    # LIB's slot has two images: bank 0's bilingual label (0x4FC8, the JP
    # build's) and this, bank 3's script name
    {"bin": "LIB", "data": 0x15388, "en": "Long Library", "en_jp": ["Long Library"], "b7": ["0004", "0005"]},
    {"bin": "NO0", "data": 0x48A0, "en": "Marble Gallery", "en_jp": ["Marble Gallery"], "b7": ["0000", "0001"]},
    # NO1's slot also takes "Elevator activated" (0x14E14): not a place name
    {"bin": "NO1", "data": 0x1519C, "en": "Outer Wall", "en_jp": ["Outer Wall"], "b7": ["0002", "0003"]},
    {"bin": "NO2", "data": 0x14014, "en": "Olrox's Quarters", "en_jp": ["Olrox's Room"], "b7": ["0008", "0009"]},
    {"bin": "NO4", "data": 0x5400, "en": "Underground Caverns", "en_jp": ["Ground Water Vein"],
     "b7": ["0018", "0019"]},
    {"bin": "NZ0", "data": 0x156A4, "en": "Alchemy Laboratory", "en_jp": ["Alchemy Laboratory"],
     "b7": ["0024", "0025"]},
    {"bin": "NZ1", "data": 0x6530, "en": "Clock Tower", "en_jp": ["Clock Tower"], "pending": "鐘樓"},
    {"bin": "TOP", "data": 0x10714, "en": "Castle Keep", "en_jp": ["Castle Keep"], "zh": ["惡魔城上層"]},
    # the mod's stages (gdn_assets.py / prs_assets.py compose their English);
    # B7 keeps "Underground" once, as 0018 (2C048.c entry 17's 0036 is absent)
    {"bin": "TE1", "data": "scan", "en": "Underground Garden", "en_jp": ["Underground Garden"],
     "b7": ["0018", "0037"]},
    {"bin": "TE2", "data": "scan", "en": "Cursed Prison", "en_jp": ["Cursed Prison"], "b7": ["0032", "0033"]},
    {"bin": "ST0", "data": 0x1A40C, "en": 'Final Stage : "Bloodlines"', "en_jp": ["Final Stage", "Bloodlines"],
     "kind": "titlecard", "pending": ["最終關卡", "『血之輪迴』"]},
]
PLACEHOLDER = ("WRP", 0x1420)  # "Golem Maker", the template image many overlays carry

# The other images of the slot drawn in Chinese ("key": their name in the plan):
#   NO1_ELEVATOR  NO1's elevator card (unk_40E98.c func_us_801C10F4, spawned by the lever
#                 when it starts the elevator): u 0-127 v 0-23 of the slot, tpage 0x11, to the
#                 screen's x 64-191 y 160-183 (1:1, the stage's 256-wide mode); the English
#                 "Elevator activated." stands 17 dots from its ascenders to its baseline
#   LIB_LABEL     LIB's bank 0 image (the JP build's bilingual label): the popup takes
#                 whichever image the slot holds, so it shows the Chinese name too. Both of
#                 LIB's images hold ink only in the popup's rectangles, so its graphics entry
#                 is pointed at the LIB banner's Chinese image ("alias"; drawn in its own
#                 place it would be 9 bytes longer than the English, in an overlay without a
#                 rodata copy)
EXTRA = [
    {"key": "NO1_ELEVATOR", "bin": "NO1", "data": 0x14E14, "en": "Elevator activated.", "kind": "card",
     "zh": ["升降梯已啟動"], "rect": (0, 0, 128, 24), "h": 17},
    {"key": "LIB_LABEL", "bin": "LIB", "data": 0x4FC8, "en": "Long Library (bank 0 label)",
     "en_jp": ["Long Library"], "b7": ["0004", "0005"], "alias": "LIB"},
]
# the overlays that may hold an image in their rodata (the source that includes the
# generated header under MOD_ZHTW, the map); a longer image elsewhere stops the build
# CAT: 地下墳場 compresses to 731 bytes, the English's place 716
RO_SRC = {"NO1": ("src/st/no1/e_stage_name.c", "stno1"), "TOP": ("src/st/top/e_stage_name.c", "sttop"),
          "ST0": ("src/st/st0/title_card.c", "stst0"), "CAT": ("src/st/cat/e_stage_name.c", "stcat")}
RO_HEADER = "mod_stage_name_zhtw.h"
PLAN = "zh_stage_name_plan.json"
APPLIED = "zh_stage_name_applied.json"
EDITS = "zh_stage_name_edits.json"

# the look: the Chinese in Bold, ZH_H dots (國's ink), ZH_TRACK extra dots between
# characters, sheared SHEAR (a dot right per dot up, the top to the right); one rule row of index
# RULE_I (the JP label's), RULE_PAD dots past the wider line each side; the English in SemiBold,
# capitals EN_CAP dots, EN_TRACK extra dots between letters; GAP blank rows between the three.
# ZH_H / EN_CAP: one size for every popup banner, the largest with which each retail banner but
# NO1 / TOP (rodata copies) is no longer than the English in its place. AA_FLOOR: the
# faintest soft-edge levels (index 1 to AA_FLOOR, 6-13 % brightness) left out, which shortens
# the compressed image (at 18 / 7 CAT is 30 bytes over its place with them, 13 under without)
ZH_FACE, EN_FACE = "shs_b", "shs_sb"
ZH_H, EN_CAP = 18, 7
AA_FLOOR = 2
ZH_TRACK, EN_TRACK = 4, 0.3
SHEAR = 0.22
RULE_I, RULE_PAD, GAP = 11, 8, 2
# the title card (ST0): line 1 the Chinese (CARD1_ZH_H) and the English (CARD1_EN_CAP) side by
# side, CARD1_SEP dots apart; line 2 the three layers, the first of CARD2_TRY that fits
# (Chinese, English capitals, gap), the brackets dropped before a smaller size
CARD1_ZH_H, CARD1_EN_CAP, CARD1_SEP, CARD1_TRACK = 11, 7, 6, 2
CARD2_TRY = [(12, 7, 2), (12, 7, 1), (11, 7, 1)]


# ------------------------------------------------------------- cmpgfx ----
def inflate(src):
    """tools/sotn-assets/sotn/inflate.go Inflate, -> (pixels bytes, bytes read)"""
    pos, rf, wf = 8, 0, 0
    d = src[:8]
    dst = bytearray()

    def rn():
        nonlocal pos, rf
        if rf == 0:
            rf = 1
            return (src[pos] >> 4) & 15
        rf = 0
        pos += 1
        return src[pos - 1] & 15

    def wn(c):
        nonlocal wf
        if wf == 0:
            wf = 1
            dst.append(c)
        else:
            wf = 0
            dst[-1] += c << 4

    while True:
        op = rn()
        if op == 0:
            for _ in range((rn() << 4) + rn() + 0x13):
                wn(0)
        elif op == 1:
            wn(rn())
        elif op == 2:
            c = rn()
            wn(c)
            wn(c)
        elif op == 3:
            wn(rn())
            wn(rn())
        elif op == 4:
            wn(rn())
            wn(rn())
            wn(rn())
        elif op == 5:
            c = rn()
            for _ in range(rn() + 3):
                wn(c)
        elif op == 6:
            for _ in range(rn() + 3):
                wn(0)
        elif op == 15:
            return bytes(dst), pos + (1 if rf else 0)
        else:
            k, a = d[op - 7] & 0xF0, d[op - 7] & 15
            if k == 0x10:
                wn(a)
            elif k == 0x20:
                wn(a)
                wn(a)
            elif k == 0x60:
                for _ in range(a + 3):
                    wn(0)
        if len(dst) > 0x40000:
            raise ValueError("runaway stream")


def slot_entries(data):
    """offsets of every GfxEntry that loads a 128x128 image into the name slot -> data offsets"""
    out = []
    for i in range(0, len(data) - 12, 4):
        xy, wh, p = struct.unpack_from("<III", data, i)
        if xy == SLOT_XY and wh == SLOT_WH and BASE <= p < BASE + len(data):
            out.append((i, p - BASE))
    return out


def unpack(px):
    """8192 packed bytes (low nibble first) -> 128 rows of 128 indices"""
    return [[(px[(y * 128 + x) >> 1] >> ((x & 1) * 4)) & 15 for x in range(128)] for y in range(128)]


def pack(img):
    return bytes(img[y][x] | img[y][x + 1] << 4 for y in range(128) for x in range(0, 128, 2))


# ---------------------------------------------------------------- text ----
_FONT = None


def b7_names(path=B7):
    out = {}
    with open(path, encoding="utf-8") as f:
        text = f.read().splitlines()
    for line in text:
        m = re.match(r"B7\.sel\.2C048_(\d{4})\t(.*)$", line)
        if m:
            out[m[1]] = m[2]
    return out


def zh_lines(b, names):
    """-> (lines, source): the banner's Chinese, one string per drawn line"""
    if "b7" in b:
        return ["".join(names[k] for k in b["b7"])], "B7 " + "+".join(b["b7"])
    if "zh" in b:
        return list(b["zh"]), "chosen"
    p = b["pending"]
    return (p if isinstance(p, list) else [p]), "pending"


def en_lines(b):
    """the English drawn under the rule (the JP banners'), one string per drawn line; b a
    BANNERS / EXTRA item or a record (its "bin"); the elevator card has none"""
    if b.get("kind") == "card":
        return []
    if "en_jp" in b:
        return list(b["en_jp"])
    return list([x for x in BANNERS if x["bin"] == b["bin"]][0]["en_jp"])


N4 = [(-1, 0), (1, 0), (0, -1), (0, 1)]
NX = [(-1, -1), (1, -1), (-1, 1), (1, 1)]


def rects_of(b):
    if b.get("kind") == "card":
        u, v, w, h = b["rect"]
        return [{"u": u, "v": v, "w": w, "h": h}]
    if b.get("kind") == "titlecard":
        return [{"u": u, "v": v, "w": w, "h": h} for u, v, w, h in CARD_RECTS]
    return [{"u": u, "v": v, "w": w, "h": h} for u, v, w, h, _ in POPUP_RECTS]


# what compose clears: the popup's two rectangles; the card's whole band
# (v 0-41, u 0-127: row 15 and the columns past each line are never drawn,
# but the English "g" of "Stage" reaches into row 15)
CARD_CLEAR = {"u": 0, "v": 0, "w": 128, "h": 0x2A}


def cleared_of(b):
    return [CARD_CLEAR] if b.get("kind") == "titlecard" else rects_of(b)


# ------------------------------------------------- Source Han Serif TW ----
def vector_line(text, face, h, by, track, shear=0.0):
    """coverage 0..1 of one line (AF.vector_cov's rendering: SS x SS supersampled, box-filtered
    at the banners' pixel aspect, the crispest sub-dot phase), sized by the ink height h of 國
    (by "zh": a full-width advance + track dots a character) or of H (by "cap": the face's own
    advances + track dots a letter); sheared: x moves right shear dots per dot above the
    baseline -> (rows, w, h, the baseline's row in rows)"""
    from PIL import Image, ImageDraw, ImageFont
    path = AF.face_path(face)
    asp, ss = AF.ASPECT["banner"], AF.SS
    ref = ImageFont.truetype(path, 1000)
    bb = ref.getbbox("國" if by == "zh" else "H", anchor="ls")
    em = h / ((bb[3] - bb[1]) / 1000.0)
    F = ImageFont.truetype(path, int(round(em * ss)))
    adv_full = em * ss
    xs, x = [], 0.0
    for ch in text:
        xs.append(x)
        if ch == " " or ord(ch) < 0x2E80:
            x += F.getlength(ch) + track * ss * asp
        else:
            x += adv_full + track * ss * asp
    width = int(x + adv_full + abs(shear) * em * ss * 1.6) + 8 * ss
    height = int(em * ss * 1.6) + 4 * ss
    base = int(em * ss * 1.15) + 2 * ss
    best = None
    for oy in range(ss):
        for ox in range(ss):
            im = Image.new("L", (width, height), 0)
            d = ImageDraw.Draw(im)
            for ch, cx in zip(text, xs):
                if ch.strip():
                    d.text((2 * ss + ox + cx, base + oy), ch, font=F, fill=255, anchor="ls")
            if shear:
                k = shear * asp  # in screen dots: the squeeze below divides x by asp
                im = im.transform(im.size, Image.AFFINE, (1, k, -k * (base + oy), 0, 1, 0), Image.BICUBIC)
            tw, th = int(round(width / (ss * asp))), height // ss
            px = list(im.crop((0, 0, width, th * ss)).resize((tw, th), Image.BOX).tobytes())
            score = sum(v * v for v in px)
            if best is None or score > best[0]:
                best = (score, px, tw, th, (base + oy) / ss)
    _, px, tw, th, bl = best
    rows = [[px[y * tw + x] / 255.0 for x in range(tw)] for y in range(th)]
    ink = [(x, y) for y in range(th) for x in range(tw) if rows[y][x] >= 0.06]
    x0, x1 = min(p[0] for p in ink), max(p[0] for p in ink)
    y0, y1 = min(p[1] for p in ink), max(p[1] for p in ink)
    rows = [[v if v >= 0.06 else 0.0 for v in r[x0:x1 + 1]] for r in rows[y0:y1 + 1]]
    return rows, x1 - x0 + 1, y1 - y0 + 1, int(round(bl)) - y0


def q_rows(rows):
    """coverage -> index = brightness 0-15 (AF.q_grey's levels), AA_FLOOR and under 0"""
    out = [[min(15, int(round(v * 15))) for v in r] for r in rows]
    return [[c if c > AA_FLOOR else 0 for c in r] for r in out]


def _paste(rows, art, x0, y0):
    for y, r in enumerate(art):
        for x, v in enumerate(r):
            if v:
                assert 0 <= y0 + y < len(rows) and 0 <= x0 + x < len(rows[0]), (x0, y0, x, y)
                rows[y0 + y][x0 + x] = max(rows[y0 + y][x0 + x], v)


def en_metrics(cap):
    """the English line's rows at capital height cap: (rows above and on the baseline, rows
    below it) of the face's tallest and deepest letters, the same for every name"""
    _, _, h, bl = vector_line("dlbgyjpq", EN_FACE, cap, "cap", 0)
    return bl + 1, h - bl - 1


def stacked(zh, en, W, H, zh_h, en_cap, gap):
    """the Chinese, a rule, the English, each centred across W, the three centred in H ->
    (rows, box) or (None, box) when they do not fit. box: the layout (x, y, w, h: the rule's
    columns and the three's rows), "zh_w" / "en_w", "rule" [x0, x1, row], the sizes"""
    zr, zw, zhh, _ = vector_line(zh, ZH_FACE, zh_h, "zh", ZH_TRACK, SHEAR)
    er, ew, _, ebl = vector_line(en, EN_FACE, en_cap, "cap", EN_TRACK)
    asc, desc = en_metrics(en_cap)
    total = zhh + gap + 1 + gap + asc + desc
    zx, ex = (W - zw) // 2, (W - ew) // 2
    x0, x1 = min(zx, ex) - RULE_PAD, max(zx + zw, ex + ew) - 1 + RULE_PAD
    box = {"zh_w": zw, "en_w": ew, "zh_h": zh_h, "en_cap": en_cap, "gap": gap, "total": total}
    if total > H or x0 < 0 or x1 >= W:
        return None, box
    top = (H - total) // 2
    y_rule = top + zhh + gap
    y_base = y_rule + 1 + gap + asc - 1
    rows = [[0] * W for _ in range(H)]
    _paste(rows, q_rows(zr), zx, top)
    _paste(rows, q_rows(er), ex, y_base - ebl)
    for x in range(x0, x1 + 1):
        rows[y_rule][x] = RULE_I
    box.update({"x": x0, "y": top, "w": x1 - x0 + 1, "h": total, "rule": [x0, x1, y_rule]})
    return rows, box


def c_popup(lines, en):
    """the Chinese name (one line) over a rule over its English (en, one line), ZH_H /
    EN_CAP, centred both ways in the 232x40 strip -> (strip rows, layout box)"""
    assert len(lines) == 1 and len(en) == 1, (lines, en)
    strip, box = stacked(lines[0], en[0], POPUP_W, POPUP_H, ZH_H, EN_CAP, GAP)
    assert strip is not None, (lines, en, box)
    return strip, box


def c_titlecard(lines, en):
    """the card's two lines: line 1 (111x15) the Chinese and the English side by side; line 2
    (127x26) the three layers, the first size of CARD2_TRY that fits, the brackets dropped
    before a smaller size -> ([rows per rect], layout boxes)"""
    assert len(lines) == 2 and len(en) == 2, (lines, en)
    (_, _, w1, h1), (_, _, w2, h2) = CARD_RECTS
    zr, zw, zhh, zbl = vector_line(lines[0], ZH_FACE, CARD1_ZH_H, "zh", CARD1_TRACK, SHEAR)
    er, ew, ehh, ebl = vector_line(en[0], EN_FACE, CARD1_EN_CAP, "cap", EN_TRACK)
    tw = zw + CARD1_SEP + ew
    assert tw <= w1 and zhh <= h1, (lines[0], tw, zhh)
    r1 = [[0] * w1 for _ in range(h1)]
    x0, top = (w1 - tw) // 2, (h1 - zhh) // 2
    _paste(r1, q_rows(zr), x0, top)
    _paste(r1, q_rows(er), x0 + zw + CARD1_SEP, top + zbl - ebl)
    b1 = {"x": x0, "y": top, "w": tw, "h": zhh, "drawn": lines[0], "zh_h": CARD1_ZH_H, "en_cap": CARD1_EN_CAP}
    for zh_h, en_cap, gap in CARD2_TRY:
        for t in (lines[1], lines[1].strip("《》「」『』")):
            r2, b2 = stacked(t, en[1], w2, h2, zh_h, en_cap, gap)
            if r2 is not None:
                break
        if r2 is not None:
            break
    assert r2 is not None, (lines[1], b2)
    b2["drawn"] = t
    return [r1, r2], [b1, b2]


def c_card(lines, rect, h):
    """NO1's elevator card: one line, h dots, centred in rect (u, v, w, h)"""
    assert len(lines) == 1, lines
    u, v, rw, rh = rect
    art, w, hh = AF.banner(lines[0], h)
    assert w <= rw and hh <= rh, (lines, w, hh, rw, rh)
    x0, y0 = (rw - w) // 2, (rh - hh) // 2
    rows = [[0] * rw for _ in range(rh)]
    for (x, y), c in art.items():
        rows[y0 + y][x0 + x] = c
    return rows, {"x": x0, "y": y0, "w": w, "h": hh}


def compose(en_img, b, lines):
    """the English image with the drawn rectangles replaced; pixels outside them kept"""
    img = [row[:] for row in en_img]
    if b.get("kind") == "card":
        u, v, w, h = b["rect"]
        rows, box = c_card(lines, b["rect"], b["h"])
        for y in range(h):
            img[v + y][u:u + w] = rows[y]
        return img, [box]
    if b.get("kind") == "titlecard":
        parts, boxes = c_titlecard(lines, en_lines(b))
        c = CARD_CLEAR
        for y in range(c["h"]):
            img[c["v"] + y][c["u"]:c["u"] + c["w"]] = [0] * c["w"]
        for (u, v, w, h), rows in zip(CARD_RECTS, parts):
            for y in range(h):
                img[v + y][u:u + w] = rows[y]
        return img, boxes
    strip, box = c_popup(lines, en_lines(b))
    for u, v, w, h, sx in POPUP_RECTS:
        for y in range(h):
            img[v + y][u:u + w] = strip[y][sx:sx + w]
    return img, [box]


def assembled(img, b):
    """what the drawer shows, side by side: the popup's 232x40 strip, or the
    card's two lines stacked (111 / 127 wide, padded to 128), the elevator card's rectangle"""
    if b.get("kind") == "card":
        u, v, w, h = b["rect"]
        return [img[v + y][u:u + w] for y in range(h)]
    if b.get("kind") == "titlecard":
        return [img[v + y][u:u + w] + [0] * (128 - w) for u, v, w, h in CARD_RECTS for y in range(h)]
    return [img[y][4:120] + img[64 + y][8:124] for y in range(POPUP_H)]


# ---------------------------------------------------------------- build ----
def bin_path(bins, name):
    """bins/NAME.BIN (build/us), else the disc's layout bins/ST/NAME/NAME.BIN (disks/us)"""
    p = os.path.join(bins, name + ".BIN")
    return p if os.path.exists(p) else os.path.join(bins, "ST", name, name + ".BIN")


def load_bin(bins, name):
    with open(bin_path(bins, name), "rb") as f:
        return f.read()


def locate(b, data, placeholder):
    """-> (data offset, entry offsets)"""
    ents = slot_entries(data)
    if b["data"] == "scan":
        offs = sorted({o for _, o in ents if inflate(data[o:])[0][:8192] != placeholder})
        assert len(offs) == 1, (b["bin"], [hex(o) for o in offs])
        off = offs[0]
    else:
        off = b["data"]
    used = [e for e, o in ents if o == off]
    assert used, "%s: no graphics entry loads 0x%X into the name slot" % (b["bin"], off)
    return off, used


def build(bins, names=None, banners=None):
    """-> list of image records (with "en" / "zh" pixel rows, not in the json):
    banners (default BANNERS; EXTRA for the slot's other images)"""
    names = names or b7_names()
    ph = load_bin(bins, PLACEHOLDER[0])
    placeholder = inflate(ph[PLACEHOLDER[1]:])[0][:8192]
    out = []
    for b in BANNERS if banners is None else banners:
        data = load_bin(bins, b["bin"])
        off, used = locate(b, data, placeholder)
        px, ncmp = inflate(data[off:])
        assert len(px) >= 8192, (b["bin"], len(px))
        en = unpack(px[:8192])
        lines, src = zh_lines(b, names)
        zh, boxes = compose(en, b, lines)
        drawn = [x.get("drawn", l) for x, l in zip(boxes, lines)]
        rect_set = set()
        for r in cleared_of(b):
            rect_set |= {(r["u"] + x, r["v"] + y) for x in range(r["w"]) for y in range(r["h"])}
        kept = sum(1 for y in range(128) for x in range(128) if (x, y) not in rect_set and en[y][x])
        rec = {
            "key": b.get("key", b["bin"]),
            "bin": b["bin"], "kind": b.get("kind", "popup"), "data": off,
            "entries": used, "en": b["en"], "en_jp": en_lines(b), "zh": drawn, "zh_proposed": lines, "zh_source": src,
            "pending": src == "pending", "rects": rects_of(b), "cleared": cleared_of(b),
            "text": boxes,
            "en_cmp": ncmp, "en_ink_outside_cleared": kept,
            "en_sha256": hashlib.sha256(pack(en)).hexdigest(),
            "zh_sha256": hashlib.sha256(pack(zh)).hexdigest(),
            "indices": sorted({c for row in zh for c in row}),
        }
        rec["_en"], rec["_zh"], rec["_en_bytes"] = en, zh, data[off:off + ncmp]
        out.append(rec)
    return out


def write_indexed_png(path, w, h, pixels):
    """gdn_assets.write_indexed_png: 8-bit indexed, 16 grey colours (the asset tool's 4bpp form)"""
    def chunk(kind, body):
        return (struct.pack(">I", len(body)) + kind + body +
                struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF))
    rows = b"".join(b"\0" + bytes(pixels[y * w:(y + 1) * w]) for y in range(h))
    png = (b"\x89PNG\r\n\x1a\n" +
           chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 3, 0, 0, 0)) +
           chunk(b"PLTE", bytes(v for i in range(16) for v in (i * 17,) * 3)) +
           chunk(b"IDAT", zlib.compress(rows, 9)) + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)


def flat(img):
    return [c for row in img for c in row]


def measure(recs, out, bins):
    """compressed sizes with the repo's encoder (tools/sotn-assets cmpgfx Build,
    sotn.Deflate): a throwaway yaml whose asset_path / src_path are under out.
    Also re-encodes the English image: the length must equal the retail one."""
    adir, sdir = os.path.join(out, "cmp_assets"), os.path.join(out, "cmp_src")
    os.makedirs(adir, exist_ok=True)
    os.makedirs(os.path.join(sdir, "gen"), exist_ok=True)
    lines = ["version: us", "files:", "  - target: %s" % bin_path(bins, "ARE"),
             "    asset_path: %s" % adir, "    src_path: %s" % sdir,
             "    segments:", "      - start: 0", "        vram: 0x80180000", "        assets:"]
    for r in recs:
        for k in ("en", "zh"):
            name = "%s_%s" % (k, r["key"])
            write_indexed_png(os.path.join(adir, name + ".png"), 128, 128, flat(r["_" + k]))
            lines.append("          - [0x0, cmpgfx, %s, 128, 128, 4]" % name)
    yml = os.path.join(out, "cmp.yaml")
    with open(yml, "w") as f:
        f.write("\n".join(lines) + "\n")
    p = subprocess.run(["./sotn.sh", "build-assets", yml], cwd=ROOT, capture_output=True, text=True)
    if p.returncode:
        raise SystemExit("build-assets failed:\n" + p.stdout[-2000:] + p.stderr[-2000:])
    for r in recs:
        got = {}
        for k in ("en", "zh"):
            with open(os.path.join(sdir, "gen", "%s_%s.h" % (k, r["key"]))) as f:
                h = f.read()
            got[k] = bytes(int(t, 16) for t in re.findall(r"0x([0-9A-Fa-f]{2})\b", h))
            r[k + "_cmp_tool"] = len(got[k])  # the generated array: the stream padded to 4
        # the encoder must give back the overlay's own bytes for the English image
        n = r["en_cmp"]
        r["en_recompress_equal"] = (got["en"][:n] == r["_en_bytes"][:n] and
                                    not any(got["en"][n:]) and len(got["en"]) == (n + 3) & ~3)
        r["slot"] = (n + 3) & ~3
        r["delta"] = r["zh_cmp_tool"] - r["slot"]
        r["_zh_cmp"] = got["zh"]
        r["zh_stream"] = inflate(got["zh"])[1]  # the stream's own length (the array pads it to 4)


GREY = [(i * 17,) * 3 for i in range(16)]


# ---------------------------------------------------------- the build ----
def room_of(r, data):
    """bytes the English stream may give up in place: its length, to the next 4
    when the bytes up to there are 0 (the next item starts word-aligned)"""
    n, off = r["en_cmp"], r["data"]
    pad = data[off + n:off + ((n + 3) & ~3)]
    return (n + 3) & ~3 if not any(pad) else n


def mode_of(key, bin_name, stream, room):
    """"inplace" when the Chinese stream fits the English one's room, else "ro"
    (the overlay's rodata: RO_SRC); elsewhere the build stops"""
    if stream <= room:
        return "inplace"
    if bin_name not in RO_SRC:
        raise SystemExit("zh_stage_name_art: %s needs %d bytes, its place has %d, and %s has no "
                         "rodata copy (RO_SRC)" % (key, stream, room, bin_name))
    return "ro"


def plan(disks, out):
    """(before the link) every retail overlay's image drawn and compressed (the
    repo's encoder): -> plan records {key, bin, data, entries, mode "inplace" /
    "ro", zh (hex: the encoder's array), room, ...}. An image longer than its
    room goes to the overlay's rodata (RO_SRC); elsewhere it stops the build"""
    # (TE1 / TE2: their generators draw theirs, zh_mod_pixels)
    recs = build(disks, banners=[b for b in BANNERS if b["data"] != "scan"] + EXTRA)
    measure(recs, os.path.join(out, "measure"), disks)
    res = []
    by_key = {r["key"]: r for r in recs}
    alias = {b["key"]: b["alias"] for b in EXTRA if "alias" in b}
    for r in recs:
        data = load_bin(disks, r["bin"])
        assert inflate(r["_zh_cmp"])[0][:8192] == pack(r["_zh"]), r["key"]  # it decodes back
        room = room_of(r, data)
        if r["key"] in alias:
            t = by_key[alias[r["key"]]]
            if (t["bin"] != r["bin"] or r["en_ink_outside_cleared"] or t["en_ink_outside_cleared"] or
                    assembled(r["_zh"], r) != assembled(t["_zh"], t)):
                raise SystemExit("zh_stage_name_art: %s cannot show %s's image" % (r["key"], t["key"]))
            mode = "alias"
        else:
            mode = mode_of(r["key"], r["bin"], r["zh_stream"], room)
        rec = {k: r[k] for k in ("key", "bin", "kind", "data", "entries", "en", "zh", "en_cmp",
                                 "zh_cmp_tool", "zh_stream", "en_sha256", "zh_sha256")}
        rec.update({"room": room, "mode": mode, "cmp": r["_zh_cmp"].hex(),
                    "symbol": ("g_ModZhArt_" + r["key"]) if mode == "ro" else None,
                    "alias": alias.get(r["key"])})
        res.append(rec)
    return res


def ro_header(bin_name, recs):
    lines = ["// generated by mods/sotn-ultimate/tools/zh_stage_name_art.py --header (MOD_ZHTW=1), do not edit",
             "// %s's Chinese images too long for the English ones' places: --apply points the" % bin_name,
             "// graphics entries at these copies after the link",
             "#ifndef MOD_RO", '#define MOD_RO __attribute__((section(".rodata")))', "#endif"]
    for r in recs:
        if r["bin"] != bin_name or r["mode"] != "ro":
            continue
        data = bytes.fromhex(r["cmp"])
        lines.append("// %s: %s (the English at 0x%X, %d bytes; this %d)" % (
            r["key"], "".join(r["zh"]), r["data"], r["en_cmp"], r["zh_stream"]))
        lines.append("const u8 %s[] MOD_RO __attribute__((used, aligned(4))) = {" % r["symbol"])
        for i in range(0, len(data), 16):
            lines.append("    " + ", ".join("0x%02X" % c for c in data[i:i + 16]) + ",")
        lines.append("};")
    return "\n".join(lines) + "\n"


def write_headers(recs, src_dir):
    """one header per RO_SRC overlay (empty of arrays when all of its images fit in
    place), written only when its text changed -> paths"""
    made = []
    for name in sorted(RO_SRC):
        p = os.path.join(src_dir, name.lower(), RO_HEADER)
        text = ro_header(name, recs)
        if not os.path.exists(p) or open(p, encoding="utf-8").read() != text:
            with open(p, "w", encoding="utf-8") as f:
                f.write(text)
        made.append(p)
    return made


def map_symbol(bus, mapname, sym):
    with open(os.path.join(bus, mapname + ".map")) as f:
        m = re.search(r"0x([0-9a-f]+)\s+%s\n" % re.escape(sym), f.read())
    if not m:
        raise SystemExit("zh_stage_name_art: %s not in %s.map: build again" % (sym, mapname))
    return int(m[1], 16)


def writes_of(recs, bus, bins):
    """-> {BIN name: [(offset, new bytes)]}: in place, the stream and 0 to its
    room; to rodata, each graphics entry's data pointer (its third word); an
    alias, its entries pointed where its target's image is"""
    out = {}
    by_key = {r["key"]: r for r in recs}
    for r in recs:
        if r["mode"] == "alias":
            continue
        data = bins[r["bin"]]
        cmp_ = bytes.fromhex(r["cmp"])
        if r["mode"] == "inplace":
            new = cmp_[:r["zh_stream"]] + bytes(r["room"] - r["zh_stream"])
            out.setdefault(r["bin"], []).append((r["data"], new))
            r["_addr"] = BASE + r["data"]
            continue
        addr = map_symbol(bus, RO_SRC[r["bin"]][1], r["symbol"])
        at = addr - BASE
        if data[at:at + len(cmp_)] != cmp_:
            raise SystemExit("zh_stage_name_art: %s.BIN's %s is not the plan's image: build again"
                             % (r["bin"], r["symbol"]))
        r["_addr"] = addr
        for e in r["entries"]:
            out.setdefault(r["bin"], []).append((e + 8, struct.pack("<I", addr)))
    for r in recs:
        if r["mode"] == "alias":
            for e in r["entries"]:
                out.setdefault(r["bin"], []).append((e + 8, struct.pack("<I", by_key[r["alias"]]["_addr"])))
    return out


def _read_json(p, default):
    if os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    return default


def _write_json(p, obj):
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=1, sort_keys=True)
    os.replace(tmp, p)


def _write_bin(p, data):
    tmp = p + ".tmp"
    with open(tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, p)


def restore(bus):
    """MOD_ZHTW off: every range a zh-TW run wrote that still holds its bytes
    (the BIN not relinked since) gets its original back; the state then names
    nothing -> files put back"""
    state_p = os.path.join(bus, APPLIED)
    state = _read_json(state_p, {})
    n = 0
    for name, ranges in sorted(state.items()):
        p = os.path.join(bus, name + ".BIN")
        if not os.path.exists(p):
            continue
        data = bytearray(open(p, "rb").read())
        cur = bytes(data)
        for off, orig, new in ranges:
            orig, new = bytes.fromhex(orig), bytes.fromhex(new)
            if data[off:off + len(new)] == new:
                data[off:off + len(orig)] = orig
        if bytes(data) != cur:
            _write_bin(p, bytes(data))
            n += 1
    if state:
        _write_json(state_p, {})
    edits = os.path.join(bus, EDITS)
    if os.path.exists(edits) and _read_json(edits, {}):
        _write_json(edits, {})
    return n


def apply(bus, plan_path):
    """(after the link) writes_of into build/us; the state (APPLIED: offset,
    original, new per range) and check_stage_data.py's ranges (EDITS) -> the
    number of BINs changed (0: already applied)"""
    recs = _read_json(plan_path, None)
    if recs is None:
        raise SystemExit("zh_stage_name_art: no plan %s (run --header first)" % plan_path)
    names = sorted({r["bin"] for r in recs})
    bins = {n: open(os.path.join(bus, n + ".BIN"), "rb").read() for n in names}
    state_p = os.path.join(bus, APPLIED)
    state = _read_json(state_p, {})
    new_state, edits, changed = {}, {}, 0
    for name, ws in sorted(writes_of(recs, bus, bins).items()):
        data = bytearray(bins[name])
        old = {off: (o, nw) for off, o, nw in state.get(name, [])}
        rng = []
        for off, new in sorted(ws):
            cur = bytes(data[off:off + len(new)])
            if cur == new and off in old and old[off][1] == new.hex():
                orig = old[off][0]  # already written by an earlier run: keep its original
            else:
                orig = cur.hex()
            data[off:off + len(new)] = new
            rng.append([off, orig, new.hex()])
            edits.setdefault(name, []).append([off, len(new)])
        new_state[name] = rng
        if bytes(data) != bins[name]:
            _write_bin(os.path.join(bus, name + ".BIN"), bytes(data))
            changed += 1
    _write_json(state_p, new_state)
    _write_json(os.path.join(bus, EDITS), edits)
    return changed


def check(bus, plan_path, on, disks=None):
    """-> error lines. On: every write of the plan is in the BINs and the state
    names them; off: the state names nothing and every retail overlay's image
    and graphics entries are the retail ones (disks)"""
    errors = []
    state = _read_json(os.path.join(bus, APPLIED), {})
    if not on:
        if any(state.values()):
            errors.append("the state still names written ranges of %s" % ", ".join(
                sorted(k for k, v in state.items() if v)))
        if disks:
            for b in BANNERS + EXTRA:
                if b["data"] == "scan":
                    continue
                ret, cur = load_bin(disks, b["bin"]), load_bin(bus, b["bin"])
                n = inflate(ret[b["data"]:])[1]
                if cur[b["data"]:b["data"] + n] != ret[b["data"]:b["data"] + n]:
                    errors.append("%s.BIN 0x%X is not the retail image" % (b["bin"], b["data"]))
                for e, o in slot_entries(ret):
                    if o == b["data"] and cur[e:e + 12] != ret[e:e + 12]:
                        errors.append("%s.BIN's graphics entry 0x%X is not the retail one" % (b["bin"], e))
        return errors
    recs = _read_json(plan_path, None)
    if recs is None:
        return ["no plan %s" % plan_path]
    bins = {n: open(os.path.join(bus, n + ".BIN"), "rb").read() for n in {r["bin"] for r in recs}}
    for name, ws in sorted(writes_of(recs, bus, bins).items()):
        named = {(o, nw) for o, _, nw in state.get(name, [])}
        for off, new in ws:
            if bins[name][off:off + len(new)] != new:
                errors.append("%s.BIN 0x%X does not hold the Chinese image's bytes" % (name, off))
            if (off, new.hex()) not in named:
                errors.append("%s.BIN 0x%X is not in the state" % (name, off))
    return errors


def zh_mod_pixels(bin_name, packed, names=None):
    """TE1 / TE2 (gdn_assets.py / prs_assets.py under MOD_ZHTW): their English
    name image (8192 packed bytes) with the banner's rectangles drawn in
    Chinese, as the retail overlays' -> packed bytes"""
    b = [x for x in BANNERS if x["bin"] == bin_name][0]
    lines, _ = zh_lines(b, names or b7_names())
    zh, _ = compose(unpack(packed), b, lines)
    return pack(zh)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--bins", default=os.path.join(ROOT, "build/us"),
                    help="overlay BINs (ARE.BIN ... TE1.BIN, TE2.BIN, ST0.BIN, WRP.BIN)")
    ap.add_argument("--out", default=os.path.join(ROOT, "build/us/zh_stage_name"))
    ap.add_argument("--disks", default=os.path.join(ROOT, "disks/us"),
                    help="the retail overlays (--header reads its images from them)")
    ap.add_argument("--header", metavar="SRC_ST",
                    help="(build, before the link) plan into --out, the rodata headers under SRC_ST")
    ap.add_argument("--apply", action="store_true", help="(build, after the link) write build/us")
    ap.add_argument("--check", action="store_true", help="(build) the BINs hold what --apply writes")
    a = ap.parse_args()
    on = os.environ.get("MOD_ZHTW") == "1"
    bus = os.path.join(ROOT, "build/us")
    plan_path = os.path.join(a.out, PLAN)
    if a.header:
        os.makedirs(a.out, exist_ok=True)
        recs = plan(a.disks, a.out) if on else []
        if on:
            _write_json(plan_path, recs)
        made = write_headers(recs, a.header)
        ro = [r["key"] for r in recs if r["mode"] == "ro"]
        print("zh_stage_name_art: %d images planned, in rodata: %s; headers %s"
              % (len(recs), " ".join(ro) or "none", " ".join(os.path.relpath(p, ROOT) for p in made)))
        return 0
    if a.apply:
        if not on:
            n = restore(bus)
            print("zh_stage_name_art: zh-TW off: %d overlays put back" % n)
            return 0
        n = apply(bus, plan_path)
        print("zh_stage_name_art: %s" % ("%d overlays written" % n if n else "already applied"))
        return 0
    if a.check:
        errors = check(bus, plan_path, on, a.disks)
        for e in errors:
            print("FAIL zh_stage_name_art: " + e)
        if errors:
            return 1
        print("OK   zh_stage_name_art: %s" % ("the Chinese images in place" if on else
                                             "the retail images and entries"))
        return 0
    ap.error("--header SRC_ST, --apply or --check")
    return 2


if __name__ == "__main__":
    sys.exit(main())
