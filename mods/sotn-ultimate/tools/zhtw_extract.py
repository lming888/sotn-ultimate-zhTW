#!/usr/bin/env python3
"""zh-TW: every piece of game text and where it is in the build products, for build_zhtw.py to write
the translations there (Extractor(repo).run() -> [Row]).

The sections of one file never overlap (run() fails naming the rows otherwise), except those of
SEL's composed menu text, whose offsets are indexes into a header's tables (indexed_files).

The text is read from the build products (build/us: the overlays' BINs, the objcopy of dra.elf,
since DRA.BIN of a MOD_ZHTW build already holds translations; mod/sysopt, mod/charmenu) and from
the generated headers whose bytes the build compiles in. A MOD_ZHTW build also writes translations
into overlay BINs (build_zhtw.py --apply): every range it wrote is listed in ZHTW_APPLIED with the
bytes that were there before, and a BIN is read with those ranges put back (only where the BIN
still holds what build_zhtw.py wrote), so the text read is the original either way.

A Row is one piece of text, its fields
  id family dub scope file loc width text
  id      <family>.<file short name>.<ordinal or symbol>[.<dub>], unique
  family  the kind of text (A1..A13, B1..B11, U3: build_zhtw.py FAMILIES)
  dub     us / psp / jp (the in-game Dub row's three scripts), - (the same with every dub)
  scope   stage code (st0, no3, ...), dra (main program menus), sel, lib
  file    the build product (or generated header) the bytes are in, from the repo root
  loc     <kind>:<offset in that file>[+<run>] (kinds below); U3 rows: the image or symbol name
  width   column limit in English characters, 0 = not known
  text    the original; bytes that are not plain text are hex escapes in braces: {01} a line
          break, {8144} a Shift-JIS symbol pair, {0310} an op with its argument; { and } of the
          text itself are {7B} / {7D}. No raw tab or newline.

A section is the byte range one or more rows come from: a string (without its terminator), a
cutscene script (or a whole PSP / JP copy array), the credits script, a prologue scroll. A row is
one run of text in its section.

Kinds: r BIOS-font string (raw bytes, Shift-JIS pairs, ends at 0); m message box string (r with
two leading size bytes); s 8x8 font string (_S cell numbers, ends at 0xFF 0); c cutscene script
(a run is one box's text with its line breaks / speed / waits); k credits script; p prologue
scroll (a run is a paragraph); v a composed string (SEL's fixed / Dub-row menu text: the retail
DRA string with SEL's edit applied)."""
import argparse
import collections
import json
import os
import re
import struct
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import psp_script as P  # noqa: E402  (cutscene ops, OVERLAYS, retail_script)

COLUMNS = ("id", "family", "dub", "scope", "file", "loc", "width", "text")
OVL_BASE = 0x80180000
DRA_BASE = 0x800A0000
ARC_F_BASE = 0x8013C000  # ARC_F2.BIN's load address: the Ultimate settings code (sysopt.bin)
OUT_DIR = "build/zhtw_extract"
# the ranges build_zhtw.py --apply wrote into overlay BINs: {file: {"offset": [original hex,
# [hex it may hold now, ...]]}} (offset in decimal, file from the repo root)
ZHTW_APPLIED = OUT_DIR + "/zhtw_applied.json"


def load_applied(repo):
    """ZHTW_APPLIED, {} when there is none"""
    p = Path(repo) / ZHTW_APPLIED
    if not p.exists():
        return {}
    return json.loads(p.read_text(encoding="utf-8"))


def undo_applied(data, ranges):
    """data with every range of ranges ({"offset": [original hex, [written hex, ...]]}) that holds
    one of the written versions put back to the original; other ranges are left alone (a BIN made
    again since, or not written yet)"""
    out = bytearray(data)
    for off, (old, written) in ranges.items():
        off, old = int(off), bytes.fromhex(old)
        cur = bytes(out[off:off + len(old)])
        if cur != old and any(cur == bytes.fromhex(w) for w in written):
            out[off:off + len(old)] = old
    return bytes(out)

# stage / boss overlays searched for the shared stage strings (relic "Obtained", message boxes,
# actor names): every one built in build/us
OVERLAY_BINS = (
    "ARE BO0 BO1 BO2 BO3 BO4 BO5 BO6 BO6RIC2 BO7 CAT CEN CENP CHI DAI DRE LIB MAD MAR NO0 NO1 "
    "NO2 NO3 NO3RIDE NO4 NP3 NZ0 NZ1 RARE RBO0 RBO1 RBO2 RBO3 RBO4 RBO5 RBO6 RBO7 RBO8 RCAT "
    "RCEN RCHI RDAI RLIB RNO0 RNO1 RNO2 RNO3 RNO4 RNZ0 RNZ1 RTOP RWRP SEL SELRIC2 ST0 TE1 TE2 "
    "TE3 TE4 TOP WRP").split()


@dataclass
class Row:
    id: str
    family: str
    dub: str
    scope: str
    file: str
    loc: str
    width: int
    text: str
    sec: str = field(default="", repr=False, compare=False)  # section key ("" for U3)
    run: int = field(default=0, repr=False, compare=False)

    def tsv(self):
        return "\t".join(str(getattr(self, c)) for c in COLUMNS)


@dataclass
class Section:
    key: str        # unique: file:kind:offset
    file: str
    kind: str
    off: int
    data: bytes     # the source bytes
    runs: list      # [(start, end)] in data


# ---------------------------------------------------------------- text <-> bytes
SJIS_LEAD = set(range(0x81, 0xA0)) | set(range(0xE0, 0xF0))


def _plain(b):
    return 0x20 <= b < 0x7F and b not in (0x7B, 0x7D)


def esc_raw(b):
    """BIOS-font bytes -> text: ASCII as is, Shift-JIS pairs {XXXX}, anything else {XX}"""
    out, i = [], 0
    while i < len(b):
        c = b[i]
        if _plain(c):
            out.append(chr(c))
            i += 1
        elif c in SJIS_LEAD and i + 1 < len(b) and 0x40 <= b[i + 1] <= 0xFC and b[i + 1] != 0x7F:
            out.append("{%02X%02X}" % (c, b[i + 1]))
            i += 2
        else:
            out.append("{%02X}" % c)
            i += 1
    return "".join(out)


def esc_msg(b):
    """message box: the two size bytes, then a BIOS-font string"""
    return "".join("{%02X}" % c for c in b[:2]) + esc_raw(b[2:])


def esc_s(b):
    """_S cell numbers -> text: the ASCII cells (cell + 0x20) as is, 0xFF pairs {FFXX}, else {XX}"""
    out, i = [], 0
    while i < len(b):
        c = b[i]
        if c in S_CHAR:
            out.append(S_CHAR[c])
            i += 1
        elif c == 0xFF and i + 1 < len(b):
            out.append("{FF%02X}" % b[i + 1])
            i += 2
        else:
            out.append("{%02X}" % c)
            i += 1
    return "".join(out)


def esc_script(b, kind):
    """a script run -> text: characters (8x8 font cells = ASCII) as is; an op with its argument
    one escape: cutscene {01} line break, {02XX} speed, {03XX} wait; prologue {01XX} line break
    with the next line's x; other bytes {XX}"""
    out, i = [], 0
    args = {"c": {2: 1, 3: 1}, "p": {1: 1}}.get(kind, {})
    while i < len(b):
        c = b[i]
        if c < 0x20 and c in args:
            n = 1 + args[c]
            out.append("{" + b[i:i + n].hex().upper() + "}")
            i += n
        elif _plain(c):
            out.append(chr(c))
            i += 1
        else:
            out.append("{%02X}" % c)
            i += 1
    return "".join(out)


ESC_RE = re.compile(r"\{([0-9A-F]{2}(?:[0-9A-F]{2})*)\}|([^{}])", re.S)


# ---------------------------------------------------------------- the 8x8 (_S) table
def load_s_table(repo):
    """tools/sotn_str's TABLE (cell -> character), from its source"""
    src = (repo / "tools/sotn_str/src/main.rs").read_text(encoding="utf-8")
    m = re.search(r"^const TABLE: \[char; 256\] = \[(.*?)^\];", src, re.S | re.M)
    body = "\n".join(l for l in m.group(1).split("\n") if not l.strip().startswith("//"))
    chars = [c.replace("\\'", "'").replace("\\\\", "\\")
             for c in re.findall(r"'(\\'|\\\\|[^'])'", body)]
    assert len(chars) == 256, len(chars)
    return chars


S_TABLE = []
S_CHAR = {}   # cell -> ASCII character shown (cells whose table entry is plain ASCII)
S_CELL = {}   # the inverse


def init_s(repo):
    global S_TABLE
    if S_TABLE:
        return
    S_TABLE[:] = load_s_table(repo)
    # a character in the table twice (' is cells 2 and 7): sotn_str's map keeps the last one
    last = {ch: cell for cell, ch in enumerate(S_TABLE)}
    for ch, cell in last.items():
        if len(ch) == 1 and 0x20 <= ord(ch) < 0x7F and ch not in "{}":
            S_CHAR[cell] = ch
            S_CELL[ch] = cell


DAKUTEN = dict(zip("がぎぐげござじずぜぞだぢづでどばびぶべぼガギグゲゴザジズゼゾダヂヅデドバビブベボヴ",
                   "かきくけこさしすせそたちつてとはひふへほカキクケコサシスセソタチツテトハヒフヘホウ"))
HANDAKUTEN = dict(zip("ぱぴぷぺぽパピプペポ", "はひふへほハヒフヘホ"))


def s_encode(text):
    """tools/sotn_str's _S(): cells, then 0xFF (the C string's 0 follows). A character the
    table has twice takes its last cell, as sotn_str's UTF8_TO_INDEX (' is cell 7, not 2)."""
    idx = {ch: cell for cell, ch in enumerate(S_TABLE)}
    out = bytearray()
    for ch in text:
        if ch in DAKUTEN:
            out += bytes([idx[DAKUTEN[ch]], 0xFF, 158])
        elif ch in HANDAKUTEN:
            out += bytes([idx[HANDAKUTEN[ch]], 0xFF, 159])
        elif ch == "月":
            out += b"\xFF\xFF"
        elif ch in idx:
            out.append(idx[ch])
    return bytes(out) + b"\xFF"


# ---------------------------------------------------------------- build products
class Files:
    """the build products, read once"""

    def __init__(self, repo):
        self.repo = repo
        self.cache = {}
        self.syms = {}
        self.applied = load_applied(repo)

    def path(self, rel):
        return self.repo / rel

    def get(self, rel):
        """the file's bytes; an overlay BIN build_zhtw.py wrote translations into is read with
        its original bytes put back (undo_applied)"""
        if rel not in self.cache:
            if rel == "build/us/dra.elf":
                with tempfile.TemporaryDirectory() as d:
                    p = os.path.join(d, "dra.bin")
                    subprocess.run(["mipsel-linux-gnu-objcopy", "-O", "binary",
                                    str(self.path(rel)), p], check=True)
                    self.cache[rel] = open(p, "rb").read()
            else:
                self.cache[rel] = undo_applied(self.path(rel).read_bytes(),
                                               self.applied.get(rel, {}))
        return self.cache[rel]

    def sym(self, elf, name):
        if elf not in self.syms:
            out = subprocess.run(["mipsel-linux-gnu-readelf", "-sW", str(self.path(elf))],
                                 check=True, capture_output=True, text=True).stdout
            d = {}
            for line in out.splitlines():
                p = line.split()
                if len(p) == 8 and p[0].endswith(":") and re.fullmatch(r"[0-9a-f]+", p[1]):
                    d.setdefault(p[7], int(p[1], 16))
            self.syms[elf] = d
        return self.syms[elf].get(name)


def cstr(data, off, term=b"\0"):
    end = data.index(term, off)
    return data[off:end]


def s_str(data, off):
    """an _S string's cells, up to its 0xFF 0 (0xFF pairs are dakuten / 月)"""
    i = off
    while not (data[i] == 0xFF and data[i + 1] == 0):
        i += 2 if data[i] == 0xFF else 1
    return data[off:i]


# ---------------------------------------------------------------- the extractor
class Extractor:
    def __init__(self, repo):
        self.repo = Path(repo)
        init_s(self.repo)
        self.f = Files(self.repo)
        self.rows = []
        self.sections = collections.OrderedDict()
        self.missing = []   # (what, why)
        self.dub_us = set()  # DRA (table, index, field) the Dub row replaces with the PSP dubs
        self.indexed_files = set()  # files whose sections' offsets are indexes, not byte offsets

    # -- sections and rows
    def add_string(self, fam, dub, scope, file, kind, off, data, ident, width=0, loc=None):
        """one string section (r / m / s / v); returns False when empty or already taken"""
        key = "%s:%s:%X" % (file, kind, off)
        if key in self.sections or not data:
            return False
        self.sections[key] = Section(key, file, kind, off, data, [(0, len(data))])
        esc = {"r": esc_raw, "m": esc_msg, "s": esc_s, "v": esc_raw}[kind]
        self.rows.append(Row(ident + ("" if dub == "-" else "." + dub), fam, dub, scope, file,
                             loc or "%s:0x%X" % (kind, off), width, esc(data), key, 0))
        return True

    def add_runs(self, fam, dub, scope, file, kind, off, data, runs, prefix, width=0):
        key = "%s:%s:%X" % (file, kind, off)
        assert key not in self.sections, key
        self.sections[key] = Section(key, file, kind, off, data, runs)
        for n, (a, b) in enumerate(runs):
            self.rows.append(Row("%s_%03d%s" % (prefix, n, "" if dub == "-" else "." + dub), fam,
                                 dub, scope, file, "%s:0x%X+%d" % (kind, off, n), width,
                                 esc_script(data[a:b], kind), key, n))

    def add_picture(self, fam, scope, file, ident, loc, text):
        self.rows.append(Row(ident, fam, "-", scope, file, loc, 0, text, "", 0))

    # -- DRA tables (A1 A2 A3 A4 B3 B4 B5)
    def dra_tables(self):
        elf = "build/us/dra.elf"
        dra = self.f.get(elf)
        hdr = self.repo / "src/dra/gen/us"
        n_equip = len(re.findall(r"^/\* 0x", (hdr / "equipment_mod.h").read_text(), re.M))
        n_acc = len(re.findall(r"^/\* 0x", (hdr / "accessories_mod.h").read_text(), re.M))
        n_enemy = len(re.findall(r"^/\* 0x", (hdr / "enemydefs.h").read_text(), re.M)) + \
            len(re.findall(r"^/\* 0x", (hdr / "enemydefs_mod.h").read_text(), re.M))
        # g_MenuStr: up to the next table (g_EnemyDefs follows it)
        n_menu = (self.f.sym(elf, "g_EnemyDefs") - self.f.sym(elf, "g_MenuStr")) // 4
        assert (self.f.sym(elf, "g_AccessoryDefs") - self.f.sym(elf, "g_EquipDefs")) == n_equip * 0x34
        assert (self.f.sym(elf, "g_MenuStr") - self.f.sym(elf, "g_AccessoryDefs")) == n_acc * 0x20
        # (sym, short, count, stride, [(field, kind, family, width)])
        tables = [
            ("g_EquipDefs", "equip", n_equip, 0x34, [(0, "s", "B4", 14), (4, "r", "A1", 0)]),
            ("g_AccessoryDefs", "acc", n_acc, 0x20, [(0, "s", "B4", 14), (4, "r", "A1", 0)]),
            ("g_RelicDefs", "relic", 32, 0x10, [(0, "r", "A2", 0), (4, "r", "A2", 0)]),
            ("g_SpellDefs", "spell", 28, 0x1C, [(0, "r", "A3", 0), (4, "s", "B3", 0),
                                                (8, "r", "A3", 0)]),
            ("g_EnemyDefs", "enemy", n_enemy, 0x28, [(0, "s", "B5", 15)]),
            ("g_MenuStr", "menustr", n_menu, 4, [(0, "s", "B3", 0)]),
            ("D_800A2D48", "help", 9, 4, [(0, "r", "A4", 0)]),
        ]
        table_no = {"g_EquipDefs": 0, "g_AccessoryDefs": 1, "g_EnemyDefs": 2, "g_RelicDefs": 3,
                    "g_MenuStr": 4}
        fname = {0: "name", 4: "desc"}
        # the System screen's "Ultimate settings" row: its info bar text is in sysopt.bin's header
        # (MOD_SYSOPT_BAR_TEXT, src/menu/sysopt.c; ARC_F2.BIN's copy is written), drawn by
        # ShowText as the other help lines (its own row)
        gm = (self.repo / "mods/sotn-ultimate/include/game_mod.h").read_text()
        sysopt_addr = int(re.search(r"#define MOD_SYSOPT_ADDR (0x[0-9A-Fa-f]+)", gm)[1], 16)
        assert "#define MOD_SYSOPT_BAR_TEXT (MOD_SYSOPT_ADDR + 16)" in gm
        sysopt_bar = sysopt_addr + 16
        for sym, short, count, stride, fields in tables:
            base = self.f.sym(elf, sym) - DRA_BASE
            for i in range(count):
                for fo, kind, fam, width in fields:
                    ptr = struct.unpack_from("<I", dra, base + i * stride + fo)[0]
                    if sym == "D_800A2D48" and ptr == sysopt_bar:
                        rel = "build/us/mod/sysopt/sysopt.bin"
                        off = ptr - sysopt_addr
                        # (its two entries point at it: one row, the first's)
                        self.add_string(fam, "-", "dra", rel, "r", off, cstr(self.f.get(rel), off),
                                        "%s.sysopt.%s_%03X" % (fam, short, i), width)
                        continue
                    if not DRA_BASE <= ptr < min(DRA_BASE + len(dra), ARC_F_BASE):
                        continue  # NULL, or not DRA's
                    off = ptr - DRA_BASE
                    data = s_str(dra, off) if kind == "s" else cstr(dra, off)
                    tag = "" if len(fields) == 1 else "_" + (
                        {0: "name", 4: "combo", 8: "desc"}[fo] if short == "spell" else fname[fo])
                    dub = "us" if (table_no.get(sym), i, fo) in self.dub_us else "-"
                    self.add_string(fam, dub, "dra", elf, kind, off, data,
                                    "%s.dra.%s_%03X%s" % (fam, short, i, tag), width)

    # -- SEL's fixed and Dub-row menu text (B11)
    def menu_text(self):
        hdr_rel = "src/st/sel/mod_dub_text.h"
        self.indexed_files.add(hdr_rel)   # its sections' offsets: n, 0x100 + n, 0x200 + n (table rows)
        src = (self.repo / hdr_rel).read_text(encoding="utf-8")
        gen = (self.repo / "mods/sotn-ultimate/tools/gen_menu_text.py").read_text()
        elf = "build/us/dra.elf"
        dra = self.f.get(elf)
        tbase = [self.f.sym(elf, s) - DRA_BASE for s in
                 ("g_EquipDefs", "g_AccessoryDefs", "g_EnemyDefs", "g_RelicDefs", "g_MenuStr")]

        def arr(sym):
            m = re.search(r"%s\[\] MOD_RO = \{(.*?)\};" % sym, src, re.S)
            return bytes(int(x, 16) for x in re.findall(r"0x([0-9A-F]{2})", m.group(1)))

        def retail(table, ptroff):
            ptr = struct.unpack_from("<I", dra, tbase[table] + ptroff)[0] - DRA_BASE
            return ptr

        fixed = re.findall(r"^\s*\{(\d+), (\d+), 0x([0-9A-F]+), (\d+), (\d+), (\d+)\}, // (.*)$",
                           src.split("g_ModFixedTextBytes")[0], re.M)
        fb, at = arr("g_ModFixedTextBytes"), 0
        for n, (table, pos, ptroff, dele, ins, _, note) in enumerate(fixed):
            table, pos, ptroff, dele, ins = int(table), int(pos), int(ptroff, 16), int(dele), int(ins)
            new = fb[at:at + ins]
            at += ins
            p = retail(table, ptroff)
            if dele == 0xFF:
                assert new.endswith(b"\xFF\0"), note
                data, kind = new[:-2], "s"
            else:
                old = cstr(dra, p)
                data, kind = old[:pos] + new + old[pos + dele:], "v"
            self.add_string("B11", "-", "sel", hdr_rel, kind, n, data,
                            "B11.mod_dub_text.fixed_%02d" % n, loc="%s:g_ModFixedTextSrc[%d]" % (kind, n))
        # the zh-TW-only fixed names (gen_menu_text.FIXED_ZHTW): not in this (English)
        # header; their originals are the names there
        import gen_menu_text as M
        for n, (_, _, _, name) in enumerate(M.FIXED_ZHTW):
            self.add_string("B11", "-", "sel", hdr_rel, "s", 0x200 + n, M.s_bytes(name)[:-2],
                            "B11.mod_dub_text.fixed_zh_%02d" % n, loc="s:FIXED_ZHTW[%d]" % n)
        dub = re.findall(r"^\s*\{(\d+), 0x([0-9A-F]+), (\d+)\}, // (.*)$",
                         src.split("g_ModDubTextSrc")[1].split("g_ModDubTextBytes")[0], re.M)
        db, at = arr("g_ModDubTextBytes"), 0
        # the DUB list's (table, index, field): its PS1 strings show with the PS1 dub only
        for t, i, fo in re.findall(r"^\s*\((\d), (0x[0-9A-F]+|\d+), (\d), \"", gen.split("DUB = [")[1]
                                   .split("]\n")[0], re.M):
            self.dub_us.add((int(t), int(i, 0), int(fo)))
        for n, (tb, ptroff, ln, note) in enumerate(dub):
            tb, ptroff, ln = int(tb), int(ptroff, 16), int(ln)
            table, lo = tb & 7, tb >> 3
            ps1, psp = db[at:at + ln], db[at + ln:at + 2 * ln]
            at += 2 * ln
            p = retail(table, ptroff)
            is_s = table in (2, 4) or (table in (0, 1) and ptroff % (0x34 if table == 0 else 0x20) == 0)
            old = s_str(dra, p) if is_s else cstr(dra, p)
            assert old[lo:lo + ln] == ps1[:len(old[lo:lo + ln])], note
            full = old[:lo] + psp + old[lo + ln:]
            if is_s:
                cut = full.find(b"\xFF\0")
                full = full[:cut] if cut >= 0 else full
            else:
                full = full.split(b"\0")[0]
            kind = "s" if is_s else "v"
            self.add_string("B11", "psp", "sel", hdr_rel, kind, 0x100 + n, full,
                            "B11.mod_dub_text.dub_%02d" % n, loc="%s:g_ModDubTextSrc[%d]" % (kind, n))

    # -- cutscene dialogue (B1, B9): three dubs
    def dialogue(self):
        hdr_of = {o: (P.SPILL_C[o].rsplit("/", 1)[0] + "/mod_psp_script.h") for o in P.OVERLAYS}
        for ovl, (retail_rel, mapname, scripts) in P.OVERLAYS.items():
            fam = "B9" if ovl == "lib" else "B1"
            width = P.box_limits(ovl)[0]
            elf = "build/us/%s.elf" % mapname
            binrel = "build/us/%s.BIN" % ovl.upper()
            built = self.f.get(binrel)
            retail = (self.repo / "disks/us" / retail_rel).read_bytes()
            for sc in scripts:
                if "c" in sc:
                    blob = P.assemble(P.read_c_array(sc["c"], sc["sym"]))
                    label = sc["sym"]
                    off = self.f.sym(elf, sc["sym"]) - OVL_BASE
                    assert built[off:off + len(blob)] == blob, (ovl, label)
                else:
                    toks, roff = P.retail_script(retail, sc, ovl)
                    blob = P.assemble(toks)
                    label = (os.path.basename(sc["yaml"]).rsplit(".", 1)[0] if "yaml" in sc
                             else "%X" % sc["addr"])
                    at = [m.start() for m in re.finditer(re.escape(blob), built)]
                    # the retail offset first (a PSP copy may hold the same bytes)
                    off = roff if roff in at else (at[0] if len(at) == 1 else None)
                    if off is None:
                        self.missing.append(("%s %s (PS1 dub)" % (ovl, label),
                                             "the retail script is found %d times in %s"
                                             % (len(at), binrel)))
                        continue
                self.script_section(fam, "us", ovl, binrel, off, len(blob),
                                    "%s.%s.%s" % (fam, ovl, label), width)
            # the PSP and JP copies
            hdr = (self.repo / hdr_of[ovl]).read_text(encoding="utf-8")
            if ovl in P.C_ARRAYS:
                for m in re.finditer(r"^u8 g_Mod(Psp|Jp)Copy(\d+)\[\][^=]*= \{(.*?)\};", hdr, re.S | re.M):
                    n = len(re.findall(r"0x[0-9A-Fa-f]+|\b\d+\b", m.group(3)))
                    sym = "g_Mod%sCopy%s" % (m.group(1), m.group(2))
                    off = self.f.sym(elf, sym) - OVL_BASE
                    dub = m.group(1).lower()
                    self.script_section(fam, dub, ovl, binrel, off, n,
                                        "%s.%s.%s" % (fam, ovl, sym), width)
            else:
                for m in re.finditer(r"^u8 g_Mod(Psp|Jp)Spill\[(\d+)\]", hdr, re.M):
                    sym = "g_Mod%sSpill" % m.group(1)
                    off = self.f.sym(elf, sym) - OVL_BASE
                    dub = m.group(1).lower()
                    self.script_section(fam, dub, ovl, binrel, off, int(m.group(2)),
                                        "%s.%s.%s" % (fam, ovl, sym), width)

    def script_section(self, fam, dub, scope, file, off, size, prefix, width):
        data = self.f.get(file)[off:off + size]
        toks = linear_disassemble(data)
        assert P.assemble(toks) == data, prefix
        runs, pos, start, has_text = [], 0, None, False
        for t in toks + [("END",)]:
            n = len(P.assemble([t])) if t[0] != "END" else 0
            if t[0] in P.TEXT_OPS:
                if start is None:
                    start, has_text = pos, False
                has_text |= t[0] == "TEXT"
            else:
                if start is not None and has_text:
                    runs.append((start, pos))
                start = None
            pos += n
        # a run's trailing / leading ops stay in it (they belong to the box's text)
        self.add_runs(fam, dub, scope, file, "c", off, data, runs, prefix, width)

    # -- prologue scroll (A12): three dubs
    def prologue(self):
        elf, binrel = "build/us/stst0.elf", "build/us/ST0.BIN"
        st0 = self.f.get(binrel)
        hdr = (self.repo / "src/st/st0/mod_prologue_scroll.h").read_text()
        for sym, dub, lead in (("prologue_script_en", "us", 0), ("g_ModScrollPsp", "psp", 1),
                               ("g_ModScrollJp", "jp", 1)):
            a = self.f.sym(elf, sym)
            if a is None:
                self.missing.append(("A12 prologue %s" % sym, "no symbol in stst0.elf"))
                continue
            off = a - OVL_BASE
            m = re.search(r"%s\[(\d+)\]" % sym, hdr)
            end = prologue_end(st0, off + lead)
            if end is None or (m and end - off > int(m.group(1))):
                self.missing.append(("A12 prologue %s" % sym, "the script does not end in its array"
                                     " (a zero-filled copy: prologue_scroll.py --apply not run)"))
                continue
            data = st0[off:end]
            runs, pos, start = [], lead, None
            # paragraphs: text and line breaks (1 x) up to a paragraph break (2 x) or the end (0)
            i = lead
            while i < len(data):
                c = data[i]
                if c in (0, 2):
                    if start is not None:
                        runs.append((start, i))
                    start = None
                    i += 1 if c == 0 else 2
                elif c == 1:
                    i += 2
                else:
                    if start is None:
                        start = i
                    i += 1
            if start is not None:
                runs.append((start, len(data)))
            self.add_runs("A12", dub, "st0", binrel, "p", off, data, runs, "A12.st0.%s" % sym)

    # -- credits (A13)
    def credits(self):
        binrel = "build/us/SEL.BIN"
        sel = self.f.get(binrel)
        y = (self.repo / "assets/st/sel/credits.yaml").read_text(encoding="utf-8")
        first = re.search(r'\[TEXT, "([^"]+)"\]', y).group(1).encode()
        off = 0xBC54  # config/assets.us.yaml (SEL is linked with its retail data layout)
        if sel[off:off + 64].find(first) < 0:
            self.missing.append(("A13 credits", "not at SEL 0xBC54"))
            return
        i, runs, start = off, [], None
        while True:
            c = sel[i]
            if c < 4:
                if start is not None:
                    runs.append((start - off, i - off))
                    start = None
                if c == 0:
                    break
                i += 2
            else:
                if start is None:
                    start = i
                i += 2 if 0x80 <= c <= 0x9F else 1
        data = sel[off:i + 1]
        self.add_runs("A13", "-", "sel", binrel, "k", off, data, runs, "A13.sel.credits")
        # credits text escapes Shift-JIS pairs like r
        for r in self.rows:
            if r.sec == self.rows[-1].sec:
                a, b = self.sections[r.sec].runs[r.run]
                r.text = esc_raw(data[a:b])

    # -- C string literals found in the build products
    def literals(self, groups):
        """groups: (source files, target files, {"r": family of BIOS-font strings, "s": of _S
        strings, "16x16": of DrawString16x16 words}, kind of the BIOS-font strings, {array:
        family} for the strings of those arrays). Debug prints (FntPrint, printf) are skipped.

        Two passes, so the ids of the first never move: 1. the occurrences find_all takes;
        2. the ones find_more takes (after a pointer word / data block; an _S string right
        after a BIOS-font string this extraction took), numbered after pass 1's. A literal
        with no occurrence taken, and every occurrence neither pass takes, go in MISSING."""
        later = []   # pass 2: (fam, scope, tgt, kind, body, ident base, counter key, offset, rule)
        count = {}   # (src, literal number, target) -> occurrences taken
        covered = {}  # the same key -> an occurrence is a section (its own or an equal literal's)
        lits_seen = []  # (src, lineno, text, counter keys, rejected [(target, offset)])
        for srcs, targets, fams, rkind, arrays in groups:
            for src in srcs:
                lits = c_literals(self.repo / src)
                stem = Path(src).stem
                spans = [(array_lines(self.repo / src, a), f) for a, f in arrays.items()]
                for k, (lineno, line, is_s, text, raw) in enumerate(lits):
                    if re.search(r"\b(FntPrint|printf|sprintf)\s*\(", line):
                        continue
                    fam = fams.get("16x16" if "DrawString16x16" in line else ("s" if is_s else "r"))
                    if fam is None:
                        continue
                    if fam == "U3":
                        self.add_picture("U3", "sel", "build/us/SEL.BIN",
                                         "U3.sel.%s_%04d" % (stem, k), "DrawString16x16", text)
                        continue
                    for (lo, hi), f in spans:
                        if not is_s and lo <= lineno <= hi:
                            fam = f
                    needle = (s_encode(raw) if is_s else raw) + b"\0"
                    words = re.sub(r"%[-0-9.]*[a-zA-Z]|\{[0-9A-F]+\}", "", text)
                    if sum(ch.isalpha() for ch in words) < 2:
                        continue
                    body = needle[:-2] if is_s else needle[:-1]
                    kind = "s" if is_s else rkind
                    keys, rejected = [], []
                    for tgt in targets:
                        data = self.f.get(tgt)
                        short = Path(tgt).stem.lower()
                        scope = {"dra": "dra", "sysopt": "dra", "charmenu": "dra"}.get(short, short)
                        base = "%s.%s.%s_%04d" % (fam, short, stem, k)
                        ck = (src, k, tgt)
                        keys.append(ck)
                        count[ck] = 0
                        taken = find_all(data, needle, is_s)
                        covered[ck] = bool(taken)  # (an offset another literal took counts)
                        for at in taken:
                            ident = base + ("" if count[ck] == 0 else "_%d" % count[ck])
                            if self.add_string(fam, "-", scope, tgt, kind, at, body, ident,
                                               14 if fam == "B4" else 0):
                                count[ck] += 1
                        more = find_more(data, needle, is_s)
                        for at in all_offsets(data, needle):
                            if at in taken:
                                continue
                            if at in more:
                                later.append((fam, scope, tgt, kind, body, base, ck, at, more[at]))
                            else:
                                rejected.append((tgt, at))
                    lits_seen.append((src, lineno, text, keys, rejected))
        # pass 2
        raw_end = {(sec.file, sec.off + len(sec.data)) for sec in self.sections.values()
                   if sec.kind in ("r", "m")}
        late_rejected = collections.defaultdict(list)
        for fam, scope, tgt, kind, body, base, ck, at, rule in later:
            if rule == "after-raw" and (tgt, at - 1) not in raw_end:
                late_rejected[ck].append((tgt, at))
                continue
            covered[ck] = True
            ident = base + ("" if count[ck] == 0 else "_%d" % count[ck])
            if self.add_string(fam, "-", scope, tgt, kind, at, body, ident,
                               14 if fam == "B4" else 0):
                count[ck] += 1
        nzero = nrej = 0
        for src, lineno, text, keys, rejected in lits_seen:
            rejected = rejected + [x for ck in keys for x in late_rejected.get(ck, [])]
            if not any(covered[ck] for ck in keys):
                nzero += 1
                self.missing.append(("literal %s:%d %r" % (src, lineno, text[:16]),
                                     "no occurrence taken in %s" % " ".join(
                                         sorted({Path(t).name for _, _, t in keys}))
                                     if len(keys) <= 4 else "no occurrence taken in %d files"
                                     % len(keys)))
            for tgt, at in rejected:
                nrej += 1
                self.missing.append(("literal %s:%d %r" % (src, lineno, text[:16]),
                                     "occurrence not taken as a string start: %s 0x%X"
                                     % (Path(tgt).name, at)))
        self.literal_summary = (len(lits_seen), nzero, nrej)

    # -- pictures (U3)
    def pictures(self):
        self.add_picture("U3", "dra", "build/us/dra.elf", "U3.dra.att", "D_800A2D68[0]", "ATT")
        self.add_picture("U3", "dra", "build/us/dra.elf", "U3.dra.def", "D_800A2D68[1]", "DEF")
        self.missing.append(("U3 text_item_up (src/dra/d_2217C.c)",
                             "a picture; the words in it need the image looked at"))
        names = sorted({p.parent.name for p in (self.repo / "src/st").glob("*/e_stage_name.c")})
        self.missing.append(("U3 stage name banners (%d overlays with e_stage_name.c)" % len(names),
                             "pictures (cmpgfx); the words need the images looked at, not read"
                             " from the source"))

    def run(self):
        self.menu_text()      # first: fills dub_us
        self.dra_tables()
        self.dialogue()
        self.prologue()
        self.credits()
        dra = "build/us/dra.elf"
        mods = "mods/sotn-ultimate/src/menu/"
        ovls = ["build/us/%s.BIN" % n for n in OVERLAY_BINS]
        cut_srcs = sorted(str(p.relative_to(self.repo)) for d in ("src/st", "src/boss")
                          for p in (self.repo / d).glob("*/*.c")
                          if "cutscene" in p.name)
        self.literals([
            (["src/dra/62DEC.c"], [dra], {"r": "A5"}, "r", {}),
            (["src/dra/menu.c"], [dra], {"r": "A4", "s": "B3"}, "r", {}),
            (["mods/sotn-ultimate/src/items/menu_mod_equip_rows.h", mods + "menu_mod_sysopt.h", mods + "menu_mod_charmenu.h",
              mods + "sysopt.c", mods + "charmenu.c", mods + "2C048_mod_player_select.h",
              mods + "2C048_mod_sound_menu.h", mods + "2C048_mod_sound_button.h",
              mods + "game_handlers_mod_access.h", mods + "game_handlers_mod_balance.h",
              mods + "pads_mod_button_setup.h", mods + "5F60C_mod_hud_swap.h",
              "mods/sotn-ultimate/src/items/holder_code.c"],
             [dra, "build/us/mod/sysopt/sysopt.bin", "build/us/mod/charmenu/charmenu.bin",
              "build/us/SEL.BIN"], {"r": "B10", "s": "B10"}, "r", {}),
            (["src/st/sel/2C048.c", "src/st/sel/318CC.c"], ["build/us/SEL.BIN"],
             {"r": "A10", "s": "B7", "16x16": "U3"}, "r", {}),
            # the shop: bestiary and document descriptions, the rest its 8x8 labels
            (["src/st/lib/e_shop.c"], ["build/us/LIB.BIN"], {"r": "B8", "s": "B8"}, "r",
             {"D_us_80180FB4": "A6", "D_us_8018168C": "A7"}),
            (["src/st/lib/mod_bestiary.h"], ["build/us/LIB.BIN"], {"r": "A6", "s": "B8"}, "r", {}),
            (["src/st/e_collect.h"], ovls, {"r": "A8"}, "r", {}),
            (["src/st/e_mist_door.h", "src/st/e_sealed_door.h", "src/st/no4/first_c_file.c"],
             ovls, {"r": "A9"}, "m", {}),
            (cut_srcs, ovls, {"s": "B2"}, "r", {}),
        ])
        self.pictures()
        ids = collections.Counter(r.id for r in self.rows)
        dup = [i for i, n in ids.items() if n > 1]
        assert not dup, dup[:5]
        self.check_sections()
        return self.rows

    def check_sections(self):
        """ValueError naming the rows when two sections of one file overlap (indexed_files aside)"""
        pairs = section_overlaps(self.sections.values(), self.indexed_files)
        if not pairs:
            return
        ids = collections.defaultdict(list)
        for r in self.rows:
            ids[r.sec].append(r.id)

        def name(s):
            return "0x%X+%d (%s)" % (s.off, len(s.data), " ".join(ids[s.key]) or s.key)
        raise ValueError("sections overlap: %s" % "; ".join(
            "%s %s overlaps %s" % (a.file, name(a), name(b)) for a, b in pairs))


def section_overlaps(sections, skip=()):
    """[(a, b)] of the sections of one file whose byte ranges overlap, a before b by offset (a
    section inside a longer one counts). skip: files whose offsets are not byte offsets."""
    by_file = collections.defaultdict(list)
    for s in sections:
        if s.file not in skip:
            by_file[s.file].append(s)
    out = []
    for f in sorted(by_file):
        active = []          # the sections before this one that reach past its start
        for s in sorted(by_file[f], key=lambda s: (s.off, -len(s.data))):
            active = [a for a in active if a.off + len(a.data) > s.off]
            out += [(a, s) for a in active]
            active.append(s)
    return out


def array_lines(path, sym):
    """(first, last) line numbers of a C array's initializer, (0, -1) when absent"""
    lines = path.read_text(encoding="utf-8").split("\n")
    for i, l in enumerate(lines):
        if re.search(r"\b%s\[\]\s*=" % sym, l):
            for j in range(i, len(lines)):
                if lines[j].startswith("};"):
                    return i + 1, j + 1
    return 0, -1


def find_all(data, needle, is_s=False):
    """offsets of needle that start a string. A BIOS-font string: a 0 byte before it, or word
    aligned (static char arrays in .data, the stages' "Obtained " right after g_RelicOrbTexts).
    An _S string: its cells use 0 for a space, so a 0 before it may be a longer name's space
    ("Lord Dracula"): the previous string's 0xFF 0 (and padding 0s) before it, or word aligned
    after two or more 0s."""
    out, i = [], data.find(needle)
    while i >= 0:
        if i == 0:
            ok = True
        elif is_s:
            j = i
            while j > 0 and data[j - 1] == 0:
                j -= 1
            ok = j < i and (j == 0 or data[j - 1] == 0xFF or (i % 4 == 0 and i - j >= 2))
        else:
            ok = data[i - 1] == 0 or i % 4 == 0
        if ok:
            out.append(i)
        i = data.find(needle, i + 1)
    return out


def all_offsets(data, needle):
    out, i = [], data.find(needle)
    while i >= 0:
        out.append(i)
        i = data.find(needle, i + 1)
    return out


def find_more(data, needle, is_s):
    """offsets of needle find_all leaves that may still start a string: {offset: rule}.
    "word": word aligned with a byte other than 0 before it (a pointer table, a data block:
    SEL's Saturn area name "Hell" follows a table of 06 00 ff 5b words). "after-raw": an _S string word aligned after exactly one 0,
    taken only if that 0 ends a BIOS-font string this extraction took (the shop's "HP" after
    "$EF"); else the 0 may be a space of a longer name."""
    out = {}
    for i in all_offsets(data, needle):
        if i == 0 or i % 4:
            continue
        if data[i - 1] != 0:
            out[i] = "word"
        elif is_s and data[i - 2] != 0:
            out[i] = "after-raw"
    return out


def prologue_end(data, i):
    """the offset after a prologue script's final 0 (text, 1 x / 2 x breaks), None if it runs off"""
    while i < len(data):
        c = data[i]
        if c == 0:
            return i + 1
        i += 2 if c in (1, 2) else 1
    return None


def linear_disassemble(b):
    """psp_script's ops over all of b (copies hold several scripts, END_CUTSCENE between)"""
    toks, i = [], 0
    while i < len(b):
        sub, j = P.disassemble(b + b"\0", i, stop_at_end=True) if b[i] != 0 else ([("END_CUTSCENE",)], i + 1)
        # disassemble stops after the first END_CUTSCENE; past the end: the sentinel 0 (a
        # script whose last part ends in a jump has no END_CUTSCENE of its own)
        if j > len(b):
            assert sub[-1] == ("END_CUTSCENE",) and j == len(b) + 1, sub[-1]
            sub, j = sub[:-1], len(b)
        toks += sub
        i = j
    return toks


# ---------------------------------------------------------------- C string literals
LIT_RE = re.compile(r'//[^\n]*|/\*.*?\*/|\'(?:\\.|[^\'\\])\'|(_S\s*\(\s*)?((?:"(?:\\.|[^"\\])*"\s*)+)', re.S)


def c_unescape(body):
    """a C string literal's content -> the bytes the build makes (UTF-8 source -> Shift-JIS)"""
    out, i = bytearray(), 0
    while i < len(body):
        c = body[i]
        if c == "\\":
            n = body[i + 1]
            if n == "x":
                m = re.match(r"[0-9A-Fa-f]{1,2}", body[i + 2:])
                out.append(int(m.group(0), 16))
                i += 2 + len(m.group(0))
                continue
            if n in "01234567":
                m = re.match(r"[0-7]{1,3}", body[i + 1:])
                out.append(int(m.group(0), 8))
                i += 1 + len(m.group(0))
                continue
            esc = {"n": b"\n", "t": b"\t", "\\": b"\\", '"': b'"', "'": b"'", "r": b"\r"}
            if n in esc:
                out += esc[n]
                i += 2
                continue
            i += 1  # an unknown escape (non-US branches): the character itself
            continue
        try:
            out += c.encode("shift_jis")
        except UnicodeEncodeError:
            # not Shift-JIS (other languages' branches): such a literal is not in a US build
            out += c.encode("cp932", errors="replace")
        i += 1
    return bytes(out)


def c_literals(path):
    """[(line number, source line, is _S, text, bytes)] of every string literal, comments and #include
    lines skipped; adjacent literals joined"""
    src = path.read_text(encoding="utf-8")
    src = re.sub(r"^\s*#\s*include[^\n]*", "", src, flags=re.M)
    lines = src.split("\n")
    out = []
    for m in LIT_RE.finditer(src):
        if not m.group(2):
            continue
        parts = re.findall(r'"((?:\\.|[^"\\])*)"', m.group(2))
        body = "".join(parts)
        lineno = src.count("\n", 0, m.start())
        line = lines[lineno]
        if m.group(1):
            text = re.sub(r"\\(.)", r"\1", body)
            out.append((lineno + 1, line, True, text, text))
        else:
            raw = c_unescape(body)
            out.append((lineno + 1, line, False, esc_raw(raw), raw))
    return out
