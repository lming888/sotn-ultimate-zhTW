# SPDX-License-Identifier: AGPL-3.0-or-later
"""zh_make_patch.py: the players' patch (zhtw/player/): BASE (the English Ultimate v1.5 disc) -> NEW (this
build's disc), with nothing in it that comes from a disc.

  zh_make_patch.py BASE.bin NEW.bin SATURN_TRACK1.bin PSP.iso OUT.dat [--xdelta3 PATH]

The pictures the build takes from the builder's discs (the title screen's, zh_title_art.py, and the
Japanese loading logo, zh_game_art.py) are written down as copies from the player's own discs; the
sectors they are in get their checksums from the player's tool, which works them out again. The PSP
Maria's plate (zh_mar2_hud.py) is packed, so with our name on it all of it after the name is other
bytes: the player's tool takes the picture from the PSP disc, unpacks it, puts our dots on it and packs
it again, and the patch has our dots only. The sand over the Game Over screen's English lines
(zh_gameover_art.py) is copied from elsewhere on the same picture of the player's English disc.

OUT.dat (whole numbers little-endian; a varint: 7 bits a byte, the lowest first, bit 7 = more):
  8   "SZTW0003"
  8   the finished disc's size;  16  its MD5 (the tools do not go by these two: the size and SHA-256
      they check the disc with are written in the tools themselves)
  5x4 the lengths of: the title's recipe, the plate's, the sector list, the ops, the literal bytes; then these five
  recipe   zh_title_art.py's, packed (pack_recipe)
  plate    pack_plate
  sectors  u32 each: Mode 2 Form 1 sectors whose EDC / ECC is worked out after writing
  ops      varint (length << 3 | kind), then
             0 the English disc, 1 the PSP disc, 2 the title's picture (240 x 512 indices, 256 colours),
             3 the literal bytes, 5 the PSP Maria's plate, packed: a zigzag varint, the start less the end of
             the kind's last copy
             4 a run: its byte
"""
import argparse
import hashlib
import json
import mmap
import os
import struct
import subprocess
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import zh_game_art as GA  # noqa: E402
import zh_sel_art as S  # noqa: E402
import pad_disc_tail as PD  # noqa: E402
import zh_title_art as TA  # noqa: E402
import zh_mar2_hud as MH  # noqa: E402
import zh_gameover_art as GO  # noqa: E402

ROOT = os.path.normpath(os.path.join(HERE, "../../.."))
RECIPE = os.path.join(ROOT, "mods/sotn-ultimate/zhtw/art/title_recipe.json")
SECTOR, DATA, FORM1 = 2352, 24, 2048
BMP_LBA = 195577            # OMAKE/24/DX02.BMP's first sector in the Saturn image (its data 16 bytes in)
BMP_SIZE = 1327160
PSP_FTITLE0 = b"PSP_GAME/USRDIR/res/ps/hdbin/f_title0.bin"
LIT = 1 << 40
PSP, TITLE, PLATE = 1 << 41, 1 << 42, 1 << 43


def varint(n):
    out = bytearray()
    while n > 127:
        out.append(n & 127 | 128)
        n >>= 7
    out.append(n)
    return bytes(out)


def zigzag(n):
    return n * 2 if n >= 0 else -n * 2 - 1


def view(path):
    with open(path, "rb") as f:
        return mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)


def u16s(v):
    return struct.pack("<%dH" % len(v), *v)


def pack_recipe(r, psp_ftitle0):
    """the recipe for the tools: u32 crop[4], edge, fade, the BMP's sector, f_title0.bin's place in the PSP
    image; u8 lut[3][5][17]; the logo: u16 from[4], to[4], cut[4], cut2[4], u8 tables[2][32][3], u16 n, red[n][2];
    each of line, fill: u16 x, y, w, h, u8 colours[h][3], masks (a byte a dot); credit: the same without
    colours; u16 palette[256]; then the pieces of f_title0.bin: u8 column[32]"""
    q = r["logo"]
    out = struct.pack("<8I", *r["crop"], r["edge"], r["fade"], BMP_LBA, psp_ftitle0)
    out += bytes(v for ch in r["lut"] for a in ch for v in a)
    out += u16s(q["from"]) + u16s(q["to"]) + u16s(q["cut"] + q["cut2"]) + bytes(v for t in q["tables"] for c in t for v in c)
    out += u16s([len(q["red"])]) + u16s([v for e in q["red"] for v in e])
    for name in ("line", "fill", "credit"):
        m = r[name]
        rows = TA.mask_rows(m)
        out += u16s((m.get("at") or r["line"]["at"]) + [len(rows[0]), len(rows)])
        if "colours" in m:
            out += bytes(v for c in m["colours"] for v in c)
        out += bytes(v for row in rows for v in row)
    TA._columns()
    return out + u16s(r["palette"]) + bytes(TA.CHUNK_COL)


def pack_plate(src_at, src_len):
    """the PSP Maria's plate for the tools: u32 its place in the PSP image and packed length; u16 the area the
    name is in [4] (both ends in it), the name's colour, the navy, our name's x, y, w, h; a byte a dot"""
    area, ink, navy, x, y, w, h, dots = MH.plate()
    return struct.pack("<2I", src_at, src_len) + u16s([*area, ink, navy, x, y, w, h]) + dots


# ---------------------------------------------------------------- VCDIFF (RFC 3284), as xdelta3 -S none writes it
def code_table():
    t, no = [], (0, 0, 0)               # (type, size, mode): 1 ADD, 2 RUN, 3 COPY
    t.append(((2, 0, 0), no))
    t += [((1, s, 0), no) for s in range(18)]
    for m in range(9):
        t.append(((3, 0, m), no))
        t += [((3, s, m), no) for s in range(4, 19)]
    for m in range(9):
        t += [((1, a, 0), (3, c, m)) for a in range(1, 5) for c in range(4, 7 if m < 6 else 5)]
    t += [((3, 4, m), (1, 1, 0)) for m in range(9)]
    return t


def windows(delta):
    """each window's origins: an int64 a byte: a BASE offset, or LIT + a place in the literals (ADDed so far)"""
    table, p, lits = code_table(), 4, bytearray()

    def vint(b, i):
        v = 0
        while True:
            c = b[i]
            i += 1
            v = v << 7 | c & 127
            if c < 128:
                return v, i
    ind = delta[p]
    p += 1
    if ind & 1:
        p += 1
    if ind & 4:
        n, p = vint(delta, p)
        p += n
    while p < len(delta):
        win = delta[p]
        p += 1
        slen = spos = 0
        if win & 1:
            slen, p = vint(delta, p)
            spos, p = vint(delta, p)
        assert not win & 2
        n, p = vint(delta, p)
        end = p + n
        tlen, p = vint(delta, p)
        assert delta[p] == 0, "a compressed section (xdelta3 -S none)"
        p += 1
        dl, p = vint(delta, p)
        il, p = vint(delta, p)
        al, p = vint(delta, p)
        if win & 4:
            p += 4
        d, i, a = p, p + dl, p + dl + il
        iend = a
        assert a + al == end
        org = np.empty(tlen, np.int64)
        near, same, nx, at = [0] * 4, [0] * 768, 0, 0
        while i < iend:
            pair = table[delta[i]]
            i += 1
            for typ, size, mode in pair:
                if not typ:
                    continue
                if not size:
                    size, i = vint(delta, i)
                if typ == 1:
                    org[at:at + size] = np.arange(LIT + len(lits), LIT + len(lits) + size)
                    lits += delta[d:d + size]
                    d += size
                elif typ == 2:
                    org[at:at + size] = LIT + len(lits)
                    lits.append(delta[d])
                    d += 1
                else:
                    here = slen + at
                    if mode < 6:
                        v, a = vint(delta, a)
                        addr = v if mode == 0 else here - v if mode == 1 else near[mode - 2] + v
                    else:
                        addr = same[(mode - 6) * 256 + delta[a]]
                        a += 1
                    near[nx] = addr
                    nx = (nx + 1) & 3
                    same[addr % 768] = addr
                    if addr + size <= slen:
                        org[at:at + size] = np.arange(spos + addr, spos + addr + size)
                    else:
                        assert addr >= slen
                        f, left, to = addr - slen, size, at
                        while left:
                            k = min(left, to - f)
                            org[to:to + k] = org[f:f + k]
                            to += k
                            left -= k
                at += size
        assert at == tlen
        p = end
        yield org, lits


# ---------------------------------------------------------------- the pictures
def sector_of(new, data, what):
    """the sector a file starts at, every sector of it there"""
    k = next(i for i in range(0, len(data), FORM1) if len(set(data[i:i + FORM1])) > 100)
    hits, p = [], new.find(data[k:k + FORM1])
    while p >= 0:
        lba = (p - DATA) // SECTOR - k // FORM1
        if (p - DATA) % SECTOR == 0 and all(
                new[(lba + i) * SECTOR + DATA:(lba + i) * SECTOR + DATA + FORM1] == data[i * FORM1:(i + 1) * FORM1]
                for i in range(len(data) // FORM1)):
            hits.append(lba)
        p = new.find(data[k:k + FORM1], p + 1)
    assert len(hits) == 1, (what, hits)
    return hits[0]


def by_sector(lba, at, size, origin):
    """bytes at.. of the file at lba -> (offset in the disc, length, origin) a sector"""
    while size:
        n = min(size, FORM1 - at % FORM1)
        yield (lba + at // FORM1) * SECTOR + DATA + at % FORM1, n, origin
        at, size, origin = at + n, size - n, origin + n


def plate_pieces(new, iso):
    """the PSP Maria's plate -> (its pieces in the new disc, pack_plate's bytes)"""
    src = MH.header_bytes(MH.HUD_EN)
    src_at = iso.find(src)
    assert src_at > 0, "hud_en is not in one piece in the PSP image"
    made = MH.deflate([v for row in MH.draw(MH.image(src)) for v in row])
    with open(os.path.join(ROOT, "build/us/MARIA2.BIN"), "rb") as f:
        g = f.read()
    at = g.find(made)
    assert at > 0 and g.find(made, at + 1) < 0, "the plate packed here is not the one in MARIA2.BIN"
    return list(by_sector(sector_of(new, g, "MARIA2"), at, len(made), PLATE)), pack_plate(src_at, len(src))


def sand_pieces(base, new):
    """the rows of the Game Over screen's English lines: every dot that our text leaves as it is -> pieces of the
    new disc, each from its place on the English disc (whose F_GO.BIN is the retail one)"""
    with open(os.path.join(ROOT, "disks/us/BIN/F_GO.BIN"), "rb") as f:
        old = f.read()
    with open(os.path.join(ROOT, "build/us/F_GO.BIN"), "rb") as f:
        g = f.read()
    to, at = sector_of(new, g, "F_GO"), sector_of(base, old, "the English disc's F_GO")
    y0, y1 = GO.QUOTE_BAND
    source = {y * 256 + x: y * 256 + x for y in range(y0, y1) for x in range(256)}
    for y, x, n, sy, sx in GO.sand_runs():
        source.update({y * 256 + x + i: sy * 256 + sx + i for i in range(n)})
    out = []
    for d, s in sorted(source.items()):
        if g[GO.BG_OFF + d] == old[GO.BG_OFF + s]:
            o, k, origin = next(by_sector(to, GO.BG_OFF + d, 1, 0))[0], 1, next(by_sector(at, GO.BG_OFF + s, 1, 0))[0]
            if out and out[-1][0] + out[-1][1] == o and out[-1][2] + out[-1][1] == origin:
                k += out.pop()[1]
            out.append((o - k + 1, k, origin - k + 1))
    return out


def pictures(new, iso, title):
    """-> ([(offset in the new disc, length, origin)], the sectors whose checksums the tool makes)"""
    out, fix = [], set()

    def put(*a):
        for o, n, origin in by_sector(*a):
            fix.add(o // SECTOR)
            out.append((o, n, origin))

    def find(data, what):
        return sector_of(new, data, what)
    us = os.path.join(ROOT, "build/us")
    with open(os.path.join(us, "F_TITLE0.BIN"), "rb") as f:
        t0 = f.read()
    lba = find(t0, "F_TITLE0")
    where = {(S.CHUNK_X[n & 31], (n << 6) & 0x80): n * S.CHUNK for n in range(32)}
    for y in range(240):
        for k in range(8):
            at = where[(512 + 32 * k, y & 128)] + (y & 127) * 64
            assert t0[at:at + 64] == title[y * 512 + k * 64:][:64]
            put(lba, at, 64, TITLE + y * 512 + k * 64)
    for k in range(8):
        at = where[(512 + 32 * k, 128)] + 113 * 64
        assert t0[at:at + 64] == title[122880 + k * 64:][:64]
        put(lba, at, 64, TITLE + 122880 + k * 64)
    with open(GA.LOGO_SRC, "rb") as f:
        src = f.read()
    psp = iso.find(src)
    assert psp > 0, "f_game.bin is not in one piece in the PSP image"
    for name in ("F_GAME.BIN", "F_GAME2.BIN"):
        with open(os.path.join(us, name), "rb") as f:
            g = f.read()
        lba = find(g, name)
        for at in LOGO_AT:
            assert g[at:at + 64] == src[at:at + 64]
            put(lba, at, 64, PSP + psp + at)
        assert len(LOGO_AT) == 128, name
        at = 0x40000 + (GA.LOGO_CLUT - 0x100) * 32
        assert g[at:at + 480] == src[at:at + 480]
        put(lba, at, 480, PSP + psp + at)
    return out, sorted(fix)


def logo_at():
    """the file offsets of the logo's 64 rows of 2 x 64 bytes (its rectangle through GA.decode's layout)"""
    u, v, w, h = GA.LOGO_RECT
    marks = [[0] * 1024 for _ in range(256)]
    for y in range(h):
        for q in range(w // 128):
            marks[v + y][GA.TPX["logo"] + u // 4 + q * 32] = y * 2 + q + 1
    z = GA.encode_into(bytes(270336), marks)
    return sorted({i - i % 64 for i in range(0, 0x40000, 2) if z[i] or z[i + 1]})


LOGO_AT = logo_at()


def checksum_sectors(new, segs, done):
    """the Mode 2 Form 1 sectors with literal bytes in their EDC / ECC (each one's checksums tried first: only
    those the tool gets right)"""
    want, pos = set(), 0
    for o, n, _ in segs:
        if LIT <= o < PSP:
            for s in range(pos // SECTOR, (pos + n - 1) // SECTOR + 1):
                if s not in done and pos + n > s * SECTOR + 2072:
                    want.add(s)
        pos += n
    out = []
    for s in sorted(want):
        b = new[s * SECTOR:(s + 1) * SECTOR]
        if b[15] == 2 and not b[18] & 0x20 and PD.form1_checksums(bytearray(b)) == b:
            out.append(s)
    return out


def overlay(segs, pieces):
    """segs with each piece (offset, length, origin; in order, none over another) in place of what is there"""
    out, pos, k = [], 0, 0
    for o, n, run in segs:
        end = pos + n
        while pos < end:
            while k < len(pieces) and pieces[k][0] + pieces[k][1] <= pos:
                k += 1
            p0, p1 = (pieces[k][0], pieces[k][0] + pieces[k][1]) if k < len(pieces) else (1 << 60, 1 << 60)
            if pos < p0:
                to = min(end, p0)
                out.append([o, to - pos, run and to - pos > 1])
            else:
                to = min(end, p1)
                out.append([pieces[k][2] + pos - p0, to - pos, False])
            if not run and o >= 0:
                o += to - pos
            pos = to
    return out


def carve(segs, holes):
    """segs with each hole (offset, length) a run of zeros instead"""
    out, pos, k = [], 0, 0
    for o, n, run in segs:
        end = pos + n
        while pos < end:
            while k < len(holes) and holes[k][0] + holes[k][1] <= pos:
                k += 1
            h0, h1 = (holes[k][0], sum(holes[k])) if k < len(holes) else (1 << 60, 1 << 60)
            if pos < h0:
                to = min(end, h0)
                out.append([o, to - pos, run])
                kept = True
            else:
                to = min(end, h1)
                out.append([-1, to - pos, True])
                kept = False
            if not run and o >= 0:
                o += to - pos
            pos = to
            if kept and out[-1][1] == 1:
                out[-1][2] = False
    # the pieces of one hole as one
    one = []
    for s in out:
        if one and s[0] == -1 and one[-1][0] == -1:
            one[-1][1] += s[1]
        else:
            one.append(s)
    return one


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    for n in ("base", "new", "saturn", "psp", "out"):
        ap.add_argument(n)
    ap.add_argument("--xdelta3", default="xdelta3")
    a = ap.parse_args()
    base, new, sat, iso = view(a.base), view(a.new), view(a.saturn), view(a.psp)
    recipe = TA.load(RECIPE)
    bmp = b"".join(sat[(BMP_LBA + i) * SECTOR + 16:(BMP_LBA + i) * SECTOR + 16 + FORM1]
                   for i in range(-(-BMP_SIZE // FORM1)))[:BMP_SIZE]
    with open(os.path.join(ROOT, "disks/psp/hdbin/f_title0.bin"), "rb") as f:
        ft = f.read()
    ft_at = iso.find(ft)
    assert ft_at > 0
    idx, pal = TA.compose(bmp, ft, recipe)
    title = b"".join(idx) + u16s(pal)
    pics, fix = pictures(new, iso, title)
    plate, plate_rec = plate_pieces(new, iso)
    # the new disc without the checksums the tool makes: what the ops write
    work = a.out + ".work"
    with open(work, "wb") as f:
        f.write(new)
        for s in fix:
            f.seek(s * SECTOR + 2072)
            f.write(bytes(280))
    subprocess.run([a.xdelta3, "-e", "-f", "-9", "-S", "none", "-B", "1073741824", "-s", a.base, work, a.out + ".vc"],
                   check=True)
    with open(a.out + ".vc", "rb") as f:
        delta = f.read()
    target = np.memmap(work, np.uint8, "r")
    pics += [(s * SECTOR + 2072, 280, None) for s in fix]
    pics.sort()
    segs, at, pi = [], 0, 0             # [origin, length, a run of one byte?]
    for org, lits in windows(delta):
        end = at + len(org)
        while pi < len(pics) and pics[pi][0] < end:
            o, n, src = pics[pi]
            f, t = max(o, at), min(o + n, end)
            if t > f:
                org[f - at:t - at] = -1 if src is None else np.arange(src + f - o, src + t - o)
            if o + n > end:
                break
            pi += 1
        start = np.concatenate(([0], np.flatnonzero(np.diff(org) != 1) + 1))    # pieces going on byte by byte
        size, first = np.diff(np.append(start, len(org))), org[start]
        # single bytes of one origin after another: a run
        again = np.concatenate(([False], (size[1:] == 1) & (size[:-1] == 1) & (first[1:] == first[:-1])))
        head = np.flatnonzero(~again)
        many = np.diff(np.append(head, len(size)))
        segs += [[int(first[h]), int(size[h]) if m == 1 else int(m), bool(m > 1)] for h, m in zip(head, many)]
        at = end
    assert at == len(target) and sum(s[1] for s in segs) == at, (at, len(target), sum(s[1] for s in segs))
    # every other sector with new bytes in its checksums: the tool works them out too
    more = checksum_sectors(new, segs, set(fix))
    segs = carve(segs, [(s * SECTOR + 2072, 280) for s in more])
    fix = sorted(fix + more)
    segs = overlay(segs, sorted(plate + sand_pieces(base, new)))
    # neighbours that go on from one another as one
    ops = []
    for o, n, run in segs:
        if ops and not run and not ops[-1][2] and 0 <= ops[-1][0] == o - ops[-1][1]:
            ops[-1][1] += n
        else:
            ops.append([o, n, run])
    keep, pool, out, ends, pos = {}, bytearray(), bytearray(), [0] * 6, 0
    count = [0] * 6
    for o, n, run in ops:
        if o < 0 or run:
            kind = 4
        elif o >= PLATE:
            kind, src = 5, o - PLATE
        elif o >= TITLE:
            kind, src = 2, o - TITLE
        elif o >= PSP:
            kind, src = 1, o - PSP
        elif o >= LIT:
            kind = 3
            want = bytes(target[pos:pos + n])
            src = keep.get(o) if n > 8 else None
            if src is None or pool[src:src + n] != want:
                src = len(pool)
                pool += want
                keep[o] = src
        else:
            kind, src = 0, o
        count[kind] += 1
        out += varint(n << 3 | kind)
        if kind == 4:
            byte = 0 if o == -1 else int(target[pos])
            assert o == -1 or (target[pos:pos + n] == byte).all()
            out.append(byte)
        else:
            out += varint(zigzag(src - ends[kind]))
            ends[kind] = src + n
        pos += n
    rec = pack_recipe(recipe, ft_at)
    md5 = hashlib.md5(new).digest()
    with open(a.out, "wb") as f:
        f.write(b"SZTW0003" + struct.pack("<Q", len(new)) + md5)
        f.write(struct.pack("<5I", len(rec), len(plate_rec), 4 * len(fix), len(out), len(pool)))
        f.write(rec + plate_rec + struct.pack("<%dI" % len(fix), *fix) + out + pool)
    os.remove(work)
    os.remove(a.out + ".vc")
    print("zh_make_patch: %s: %d bytes; %d ops (English disc %d, PSP %d, title %d, literal %d, runs %d, plate %d), %d literal bytes, "
          "%d sectors to finish; the disc's MD5 %s, SHA-256 %s" % (a.out, os.path.getsize(a.out), sum(count), *count, len(pool), len(fix), md5.hex(), hashlib.sha256(new).hexdigest()))


if __name__ == "__main__":
    main()
