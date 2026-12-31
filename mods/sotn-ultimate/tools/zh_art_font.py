#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
# zh-TW build (MOD_ZHTW=1): the Chinese drawn as pictures (the title menu's
# buttons and logo words, the area name banners, NO1's elevator card) is
# rendered from Source Han Serif TW by zh_sel_art.py and zh_stage_name_art.py through here.
#
# The faces are in the repo, unmodified (SIL OFL 1.1, LICENSE.txt beside them):
# mods/sotn-ultimate/zhtw/font/source-han-serif-tw/SourceHanSerifTW-{Bold,SemiBold,Regular}.otf,
# from https://github.com/adobe-fonts/source-han-serif/releases/download/2.003R/
# 15_SourceHanSerifTW.zip (SubsetOTF/TW). A file whose sha256 differs is refused.
#
# A line is rendered 4x4 supersampled, box-filtered to the target size with
# the scene's pixel aspect folded in (so the glyphs look square on a 4:3
# screen), the sub-dot phase with the crispest result kept, and quantised to
# the palette indices the retail art of that element uses (q_light: the
# menu's 3 grey steps and an outline; q_grey: the banners' 16 brightness
# levels). Pillow renders the glyphs (FreeType): versions() is recorded in
# the outputs' manifests.
import hashlib
import os
import struct

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "../../.."))
FONT_DIR = os.path.join(ROOT, "mods/sotn-ultimate/zhtw/font/source-han-serif-tw")

# key -> (file, sha256 of the file as published in the 2.003R zip)
FACES = {
    "shs_b": ("SourceHanSerifTW-Bold.otf", "b5b9bdb1a0d938ddb665e09c5b84161410ec4ea13e546d14e6f551f6860df474"),
    "shs_sb": ("SourceHanSerifTW-SemiBold.otf", "089660b2a0123885b3157bba02963e867eb9109fe2f5b1c30aa68db158a17702"),
    "shs_r": ("SourceHanSerifTW-Regular.otf", "45f730307894dbe594366ed022efee4f9c4dcc0f41dc5db87c9ef8b8c0588bde"),
}

# the screen modes' pixel aspect (width / height of one dot on a 4:3 screen,
# 240 lines): SEL 384 wide (DISP_MENU_W), stages 256 (DISP_STAGE_W)
ASPECT = {"menu": (4 / 3) / (384 / 240), "banner": (4 / 3) / (256 / 240)}

# heights in dots (the ink of 國), measured from the retail English
# (the button words' ascender 14, the logo's
# small capitals 13, the banners' ascender 21); the menu's first character
# is limited by its blue box (cap_height)
H = {"btn_rest": 14, "gothic": 13, "banner": 21}
BTN_CAP = 21
# the blue box behind the menu's first character: x 1-31 y 0-29; the
# character and its outline stay 2 dots inside it
BOX = (1, 0, 31, 29)
BOX_IN = (BOX[0] + 2, BOX[1] + 2, BOX[2] - 2, BOX[3] - 2)
# extra dots between characters (gothic 1: the two logo lines share one shelf of FREE)
TRACK = {"rest": 2, "gothic": 1, "banner": 4}

_CHECKED = {}


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for blk in iter(lambda: f.read(1 << 20), b""):
            h.update(blk)
    return h.hexdigest()


def face_path(key, font_dir=None):
    """the face's file, its sha256 checked once (a different file is refused)"""
    name, want = FACES[key]
    path = os.path.join(font_dir or FONT_DIR, name)
    if path not in _CHECKED:
        got = sha256_file(path)
        if got != want:
            raise SystemExit("zh_art_font: %s sha256 %s, expected %s" % (path, got, want))
        _CHECKED[path] = True
    return path


def versions():
    import PIL
    from PIL import features
    return {"pillow": PIL.__version__, "freetype2": features.version("freetype2")}


# ------------------------------------------------------------ coverage ----
# -------------------------------------------------------------- vector ----
SS = 4


def vector_cov(text, path, h, aspect, track, half=""):
    """coverage 0..1 of a line in a TrueType / OpenType face (path): the
    ideograph ink (of 國) h dots tall, full-width advance + track dots; a dot
    shows `aspect` as wide as tall, so the line is drawn 1 / aspect as wide
    (square on screen); rendered SS x SS supersampled, box-filtered, and the
    sub-dot phase with the crispest result kept -> (rows of floats, w, h).
    Characters in `half` (full-width marks the TW faces centre in their cell)
    take half a cell, drawn a quarter cell to the left"""
    from PIL import Image, ImageDraw, ImageFont
    ref = ImageFont.truetype(path, 1000)
    bb = ref.getbbox("國", anchor="ls")
    em = h / ((bb[3] - bb[1]) / 1000.0)  # em in dots such that 國's ink is h dots
    size = int(round(em * SS))
    F = ImageFont.truetype(path, size)
    adv_full = em * SS
    # positions in hi-res units (before the horizontal squeeze)
    xs, x = [], 0.0
    for ch in text:
        xs.append(x)
        if ch in half:
            xs[-1] -= adv_full / 4
            x += adv_full / 2 + track * SS * aspect
        elif ch == " ":
            x += adv_full * 0.3
        elif ord(ch) < 0x2E80:
            x += F.getlength(ch) + SS
        else:
            x += adv_full + track * SS * aspect
    width = int(x + adv_full) + 4 * SS
    height = int(em * SS * 1.5) + 4 * SS
    base = int(em * SS * 1.1) + 2 * SS
    best = None
    for oy in range(SS):
        for ox in range(SS):
            im = Image.new("L", (width, height), 0)
            d = ImageDraw.Draw(im)
            for ch, cx in zip(text, xs):
                if ch.strip():
                    d.text((2 * SS + ox + cx, base + oy), ch, font=F, fill=255, anchor="ls")
            tw = int(round(width / (SS * aspect)))
            th = height // SS
            im = im.crop((0, 0, width, th * SS)).resize((tw, th), Image.BOX)
            px = list(im.tobytes())
            score = sum(v * v for v in px)
            if best is None or score > best[0]:
                best = (score, px, tw, th)
    _, px, tw, th = best
    rows = [[px[y * tw + x] / 255.0 for x in range(tw)] for y in range(th)]
    ink = [(x, y) for y in range(th) for x in range(tw) if rows[y][x] >= 0.06]
    x0, x1 = min(p[0] for p in ink), max(p[0] for p in ink)
    y0, y1 = min(p[1] for p in ink), max(p[1] for p in ink)
    rows = [[v if v >= 0.06 else 0.0 for v in r[x0:x1 + 1]] for r in rows[y0:y1 + 1]]
    return rows, x1 - x0 + 1, y1 - y0 + 1


N8 = [(dx, dy) for dy in (-1, 0, 1) for dx in (-1, 0, 1) if dx or dy]


def q_light(cov, w, h, outline):
    """the menu's look: body 5 / 4 / 3 by coverage (the retail words' 3 grey
    steps), an outline of `outline` (button 1, logo 2) around it"""
    art = {}
    for y in range(h):
        for x in range(w):
            c = cov[y][x]
            i = 5 if c >= 0.66 else 4 if c >= 0.40 else 3 if c >= 0.16 else 0
            if i:
                art[(x + 1, y + 1)] = i
    body = set(art)
    for x, y in body:
        for dx, dy in N8:
            q = (x + dx, y + dy)
            if q not in body:
                art[q] = outline
    return art, w + 2, h + 2


def q_grey(cov, w, h):
    """banner / card look: index = brightness 0-15 (the retail letters' soft edges)"""
    art = {}
    for y in range(h):
        for x in range(w):
            i = int(round(cov[y][x] * 15))
            if i:
                art[(x, y)] = min(15, i)
    return art, w, h


def norm(art):
    x0 = min(p[0] for p in art)
    y0 = min(p[1] for p in art)
    art = {(x - x0, y - y0): c for (x, y), c in art.items()}
    return art, max(p[0] for p in art) + 1, max(p[1] for p in art) + 1


# ------------------------------------------------------------ elements ----
# (art {(x, y): index}, w, h) per element; faces: Bold for
# the menu, SemiBold for the banners
def button_cap(ch, h, font_dir=None):
    cov, w, hh = vector_cov(ch, face_path("shs_b", font_dir), h, ASPECT["menu"], TRACK["rest"])
    return q_light(cov, w, hh, 1)


def gothic(text, h=None, font_dir=None):
    cov, w, hh = vector_cov(text, face_path("shs_b", font_dir), h or H["gothic"], ASPECT["menu"],
                            TRACK["gothic"])
    return q_light(cov, w, hh, 2)


def banner(text, h=None, font_dir=None):
    cov, w, hh = vector_cov(text, face_path("shs_sb", font_dir), h or H["banner"], ASPECT["banner"],
                            TRACK["banner"])
    return q_grey(cov, w, hh)

