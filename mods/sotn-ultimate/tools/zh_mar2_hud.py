#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""zh-TW build (MOD_ZHTW=1): the PSP Maria's HUD plate (BIN/MARIA2.BIN) in Chinese.

Her overlay loads the PSP's own HUD art over tpage 0x1B u 0-127 v 0-127
(src/maria/ovl_load.c hud_img, from MarLoadGraphics in src/maria/pl_main.c):
src/maria/gen/hud_en.h, the US UMD's maria.bin cmpgfx hud_en (128x128 4bpp,
mods/sotn-ultimate/tools/psp_us_assets.yaml), which build_mar2.sh extracts. DRA's
DrawRichterHud draws the plate from there (u 64 v 40 64x24, CLUT 0x103), so the
F_GAME2 plate zh_game_art.py redraws for Richter is not what she shows. Her
plate has Richter's layout: MARIA in 15 on the navy 9 at u 69-96 v 51-56, REST
and x 00 right of it (from u 104). MARIA becomes 瑪莉亞 as zh_game_art.py draws
里希特 on Richter's plate (both Marias' plates in Chinese): the
15s in NAME_AREA to 9, then zh_game_art.plate_art (Fusion Pixel 10px, 1 dot
between the characters) in 15 from PLATE_X on PLATE_BOTTOM; every other dot is
the PSP's. The Saturn Maria does not load MARIA2.BIN (dra/cd.c: MOD_MARIA_PSP()
picks it), so her plate and pause sprites are F_GAME2's.

  --install DIR  MOD_ZHTW=1: DIR/gen/hud_en.h, the redrawn image compressed with the
                 repo's cmpgfx encoder (bin/sotn-assets build-assets, sotn.Deflate; it
                 gives back src/maria/gen/hud_en.h for the PSP image), and DIR/ovl_load.c,
                 src/maria/ovl_load.c as it is. build_mar2.sh compiles that copy in place
                 of src/maria/ovl_load.c: its own folder comes first for "gen/hud_en.h",
                 -iquote src/maria gives it every other header. The work files are in
                 DIR/work. MOD_ZHTW off: nothing written (the off build compiles
                 src/maria/ovl_load.c as before).
"""
import argparse
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "../../.."))
sys.path.insert(0, HERE)
import zh_game_art as Z  # noqa: E402
import zh_stage_name_art as S  # noqa: E402

HUD_EN = os.path.join(ROOT, "src/maria/gen/hud_en.h")
OVL_LOAD = os.path.join(ROOT, "src/maria/ovl_load.c")
ASSET_TOOL = os.path.join(ROOT, "bin/sotn-assets")   # the Makefile's SOTNASSETS
W = H = 128

# measured on hud_en (its indices printed for u 60-127 v 38-65): frame 8 / 12 / 13 at u 65-126 v 44-59,
# the navy 9 inside, MARIA in 15 at u 69-96 v 51-56, REST at u 106-124 v 47-50, x at u 104-106 and 00 at
# u 110-123 v 52-56 (15) -- Richter's plate's layout, so zh_game_art's numbers for it
PLATE_TEXT = "瑪莉亞"
NAME_AREA = Z.NAME_AREA          # (66, 46, 100, 57): the navy left of the x; only 9 and 15 in it
PLATE_X = Z.PLATE_X              # 67: one left of MARIA's first column (u 69) as 里希特 is of RICHTER's
PLATE_BOTTOM = Z.PLATE_BOTTOM    # 56: MARIA's bottom row (the digits' too): 瑪莉亞 on v 48-56
INK, NAVY = 15, 9                # MARIA's index and the navy's


def header_bytes(path):
    """a gen/*.h cmpgfx header -> its bytes"""
    with open(path) as f:
        return bytes(int(t, 16) for t in re.findall(r"0x([0-9A-Fa-f]{2})\b", f.read()))


def image(data):
    """compressed bytes -> 128 rows of 128 indices (low nibble first)"""
    px = S.inflate(data)[0]
    assert len(px) == W * H // 2, len(px)
    return [[(px[(y * W + x) // 2] >> (4 * (x & 1))) & 15 for x in range(W)] for y in range(H)]


def draw(img):
    """MARIA (the 15s in NAME_AREA) to the navy, 瑪莉亞 from PLATE_X on PLATE_BOTTOM in 15 -> a new image"""
    out = [row[:] for row in img]
    x0, y0, x1, y1 = NAME_AREA
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            if out[y][x] == INK:
                out[y][x] = NAVY
    name, nw, nh = Z.plate_art(PLATE_TEXT)
    oy = PLATE_BOTTOM - nh + 1
    assert x0 <= PLATE_X and PLATE_X + nw - 1 <= x1 and oy >= y0, (nw, nh)
    for x, y in name:
        out[oy + y][PLATE_X + x] = INK
    return out


def encode(img, work):
    """the repo's cmpgfx encoder (bin/sotn-assets build-assets: a yaml whose asset_path / src_path
    are under work) -> the header's text"""
    adir, sdir = os.path.join(work, "assets"), os.path.join(work, "src")
    os.makedirs(adir, exist_ok=True)
    os.makedirs(os.path.join(sdir, "gen"), exist_ok=True)
    S.write_indexed_png(os.path.join(adir, "hud_en.png"), W, H, S.flat(img))
    yml = os.path.join(work, "hud_en.yaml")
    with open(yml, "w") as f:
        f.write("\n".join(["version: pspeu", "files:", "  - target: disks/psp/PSPBIN/maria.bin",
                           "    asset_path: %s" % adir, "    src_path: %s" % sdir, "    segments:",
                           "      - start: 0", "        vram: 0x092A0000", "        assets:",
                           "          - [0x0, cmpgfx, hud_en, 128, 128, 4]"]) + "\n")
    p = subprocess.run([ASSET_TOOL, "build-assets", yml], cwd=ROOT, capture_output=True, text=True)
    if p.returncode:
        raise SystemExit("zh_mar2_hud: build-assets failed:\n" + p.stdout[-2000:] + p.stderr[-2000:])
    with open(os.path.join(sdir, "gen", "hud_en.h")) as f:
        return f.read()


def deflate(dots):
    """tools/sotn-assets/sotn/deflate.go Deflate for this picture's half-bytes (no filler to add: that is for
    less than 0x2000 bytes), -> the packed bytes. The players' tools (zhtw/player/) pack the plate with the same
    steps, so what is here, there and in the build is the same stream."""
    out, dictable, i, n = [], {}, 0, len(dots)

    def short(op, v):                   # op 1, 2, 6: one half-byte when the dictionary has it
        d = op << 4 | v
        dictable[d] = dictable.get(d, 0) + 1
        out.append(256 + d)
    while i < n:
        r = 1
        while i + r < n and dots[i + r] == dots[i]:
            r += 1
        v = dots[i]
        while r >= 2:
            if v == 0 and r >= 19:
                c = min(r, 274)
                out.extend((0, (c - 19) >> 4, (c - 19) & 15))
            elif r >= 3:
                c = min(r, 18)
                if v:
                    out.extend((5, v, c - 3))
                else:
                    short(6, c - 3)
            else:
                c = 2
                short(2, v)
            i += c
            r -= c
        if r == 0:
            continue
        j = i
        while i < n and not (i + 1 < n and dots[i + 1] == dots[i]):
            i += 1
        while i - j >= 3:
            out.extend((4, dots[j], dots[j + 1], dots[j + 2]))
            j += 3
        if i - j == 2:
            out.extend((3, dots[j], dots[j + 1]))
        elif i - j == 1:
            short(1, dots[j])
    words = sorted(dictable, key=lambda d: (-dictable[d], d))[:8]
    half = [h for d in words + [0] * (8 - len(words)) for h in (d >> 4, d & 15)]
    for t in out:
        if t < 16:
            half.append(t)
        elif t - 256 in words:
            half.append(7 + words.index(t - 256))
        else:
            half.extend(((t - 256) >> 4, t & 15))
    half.append(15)
    half += [0] * (-len(half) % 8)
    return bytes(half[k] << 4 | half[k + 1] for k in range(0, len(half), 2))


def plate():
    """what is ours on the plate, for the players' patch -> (NAME_AREA, INK, NAVY, x, y, w, h, a byte a dot:
    1 our name's). draw() with these numbers: the INK in NAME_AREA to NAVY, then our dots in INK"""
    name, w, h = Z.plate_art(PLATE_TEXT)
    return NAME_AREA, INK, NAVY, PLATE_X, PLATE_BOTTOM - h + 1, w, h, bytes((x, y) in name for y in range(h) for x in range(w))


def install(out):
    zh = draw(image(header_bytes(HUD_EN)))
    text = encode(zh, os.path.join(out, "work"))
    got = image(bytes(int(t, 16) for t in re.findall(r"0x([0-9A-Fa-f]{2})\b", text)))
    assert got == zh, "the encoder's stream does not decode to the redrawn image"
    os.makedirs(os.path.join(out, "gen"), exist_ok=True)
    with open(os.path.join(out, "gen", "hud_en.h"), "w") as f:
        f.write(text)
    shutil.copyfile(OVL_LOAD, os.path.join(out, "ovl_load.c"))
    return text


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--install", required=True, help="the folder for gen/hud_en.h and ovl_load.c")
    a = ap.parse_args()
    if os.environ.get("MOD_ZHTW") != "1":
        print("zh_mar2_hud: MOD_ZHTW != 1, nothing written")
        return 0
    text = install(a.install)
    n = len(re.findall(r"0x[0-9A-Fa-f]{2}\b", text))
    print("zh_mar2_hud: hud_en with %s on the plate (%d bytes, the PSP's %d) -> %s"
          % (PLATE_TEXT, n, len(header_bytes(HUD_EN)), a.install))
    return 0


if __name__ == "__main__":
    sys.exit(main())
