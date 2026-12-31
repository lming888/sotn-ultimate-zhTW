#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The prologue scroll's text per dub (ST0, after the Dracula fight;
src/st/st0/3101C_psx.c draws it a line at a time with the BIOS font).

  PS1 dub: the retail script (src/st/st0/prologue_cutscene_script.h)
  PSP dub: the PSP's English scroll (the UMD's PSPBIN/st0.bin), the text as
           it is, re-centred for the PS1 font (the PSP's x offsets are for its
           own renderer)
  JP dub:  the English retranslation (tools/retrans/prologue_scroll.json)

Each copy is a retail-format script (line, then 1 = next line / 2 = next
paragraph, followed by the next line's x; 0 at the end) after one byte: the
first line's x (retail's is fixed at 0x16 in func_801B101C). x = (110 -
width) / 2 in VRAM words, width = 3 a letter, 2 a space, as retail's
(2 * x + width = 108-111 on every US line); a line holds 116.

  prologue_scroll.py         write src/st/st0/mod_prologue_scroll.h (the JP
                             copy in full, the PSP one as a zero-filled array)
                             and build/us/psp_script/prologue_tokens.json
                             (the PSP lines, which the release blanks:
                             builder/node/psp_text_tokens.py)
  prologue_scroll.py --off   the same without the PSP copy (MOD_PSP_DUB=0)
  prologue_scroll.py --apply fill the PSP copy in build/us/ST0.BIN
  prologue_scroll.py --check only check that (and, MOD_ZHTW=1, that ST0.BIN's
                             Chinese scripts are this tree's)

zh-TW (MOD_ZHTW=1): each dub's Chinese (zhtw/strings/A12.tsv, the rows
A12.st0.<the English array>_<paragraph>.<dub>, {01xx} its line breaks) goes
into the header too, under #ifdef MOD_ZHTW (g_ModScrollZhUs / Jp / Psp, the
same shape), in the codes of the build's codebook (zhtw_glyphs.zhtw_codebook);
ModPrologueScript then picks the dub's Chinese. Each paragraph has its
English's lines (the subtitle follows the narration line by line); x is the
English's centring with 3101C_psx.c's double-width drawing: a character 6
(ZH_GLYPH), a space 4 (ZH_SPACE). The English copies stay as they are
(zhtw_extract.py reads their text; the release blanks the PSP English as
before); the PSP dub's Chinese is our translation, compiled in like the JP
copy, not filled from the UMD (the release's blanking takes PSPBIN text only,
as with the PSP and JP dubs' Chinese dialogue).

The music: src/st/st0/prologue_scroll.c plays MU_MOD_PROLOGUE_JP (the
Saturn's SD21, Moonlight Nocturne with the Japanese narration) or
MU_MOD_PROLOGUE_EN (the PSP's English narration, PS_OP_NA.at3) by dub
(mods/sotn-ultimate/tools/gen_saturn_music.py)."""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../.."))
PSP_ST0 = os.path.join(ROOT, "disks/psp/PSPBIN/st0.bin")
RT_JSON = os.path.join(os.path.dirname(os.path.abspath(__file__)), "retrans/prologue_scroll.json")
HEADER = os.path.join(ROOT, "src/st/st0/mod_prologue_scroll.h")
TOKENS = os.path.join(ROOT, "build/us/psp_script/prologue_tokens.json")
BIN = os.path.join(ROOT, "build/us/ST0.BIN")
MAP = os.path.join(ROOT, "build/us/stst0.map")
BASE = 0x80180000
CENTRE = 110
MAX_WIDTH = 116
# characters 3101C_psx.c func_801B11E8 maps to the BIOS font: letters,
# digits, , . ' and (the mod's case) -; others (? ! : ...) land on wrong
# codes through its 'Ａ' - 'A' + ch arithmetic
CHARS = re.compile(r"^[A-Za-z0-9 ,.'\-]*$")
# zh-TW (MOD_ZHTW=1)
RETAIL_H = os.path.join(ROOT, "src/st/st0/prologue_cutscene_script.h")
ZH_STRINGS = os.path.join(ROOT, "mods/sotn-ultimate/zhtw/strings")
ZH_FILE = "A12.tsv"
ZH_GLYPH = 6    # VRAM units a character takes drawn twice as wide (3101C_psx.c ZH_SCROLL_GLYPH)
ZH_SPACE = 4    # a space (ZH_SCROLL_SPACE)
ZH_BREAK = re.compile(r"\{01[0-9A-F]{2}\}")
# (dub, the English array its A12 ids name, the Chinese array)
ZH_DUBS = (("us", "prologue_script_en", "g_ModScrollZhUs"), ("jp", "g_ModScrollJp", "g_ModScrollZhJp"),
           ("psp", "g_ModScrollPsp", "g_ModScrollZhPsp"))


def width(line):
    return sum(2 if c == " " else 3 for c in line)


def x_of(line, where):
    assert CHARS.match(line), "%s: %r has a character the scroll cannot draw" % (where, line)
    w = width(line)
    assert w <= MAX_WIDTH, "%s: %r is %d wide (max %d)" % (where, line, w, MAX_WIDTH)
    return max(0, (CENTRE - w) // 2)


def script(paragraphs, where):
    """[first x] + the retail-format script"""
    lines = [(line, k == len(p) - 1) for p in paragraphs for k, line in enumerate(p)]
    out = bytearray([x_of(lines[0][0], where)])
    for i, (line, last) in enumerate(lines):
        out += line.encode("ascii")
        if i + 1 < len(lines):
            out += bytes([2 if last else 1, x_of(lines[i + 1][0], where)])
    return bytes(out + b"\0")


def psp_paragraphs():
    d = open(PSP_ST0, "rb").read()
    at = d.find(b"Count Dracula had risen")
    assert at >= 0, "PSPBIN/st0.bin: no English prologue scroll"
    raw = d[at:d.index(b"\0", at)]
    paras, cur, i, line = [], [], 0, b""
    while i < len(raw):
        c = raw[i]
        if c in (1, 2):
            cur.append(line.decode("ascii"))
            line = b""
            if c == 2:
                paras.append(cur)
                cur = []
            i += 2
            continue
        line += bytes([c])
        i += 1
    cur.append(line.decode("ascii"))
    paras.append(cur)
    return paras


def jp_paragraphs():
    return json.load(open(RT_JSON, encoding="utf-8"))["paragraphs"]


def zh_on():
    return os.environ.get("MOD_ZHTW") == "1"


def zh_width(b):
    """a Chinese line's width (its bytes): a byte 0x80 up and the next one a character, any other byte
    a letter (both ZH_GLYPH), a space ZH_SPACE"""
    w, i = 0, 0
    while i < len(b):
        w += ZH_SPACE if b[i] == 0x20 else ZH_GLYPH
        i += 2 if b[i] >= 0x80 else 1
    return w


def zh_x(b, where):
    w = zh_width(b)
    assert w <= MAX_WIDTH, "%s: %r is %d wide (max %d)" % (where, b, w, MAX_WIDTH)
    return max(0, (CENTRE - w) // 2)


def zh_script(paragraphs, where):
    """script() of Chinese lines (bytes), each x zh_x's"""
    lines = [(line, k == len(p) - 1) for p in paragraphs for k, line in enumerate(p)]
    out = bytearray([zh_x(lines[0][0], where)])
    for i, (line, last) in enumerate(lines):
        out += line
        if i + 1 < len(lines):
            out += bytes([2 if last else 1, zh_x(lines[i + 1][0], where)])
    return bytes(out + b"\0")


def zh_paragraphs(table, sym, dub, english, codes):
    """the dub's Chinese paragraphs, each its lines in codes (zhtw_glyphs.encode): table's rows
    A12.st0.<sym>_<NNN>.<dub>, NNN english's paragraphs (lists of lines). Exits naming the id: a
    paragraph with no row, a row past english's, other lines than its English's, an escape other than
    {01xx}, an empty line, a character with no code"""
    import zhtw_glyphs as G
    out = []
    for k, en in enumerate(english):
        rid = "A12.st0.%s_%03d.%s" % (sym, k, dub)
        zh = table.get(rid)
        if zh is None:
            sys.exit("prologue_scroll: zh-TW %s: no translation in %s" % (rid, ZH_FILE))
        lines = ZH_BREAK.split(zh)
        if len(lines) != len(en):
            sys.exit("prologue_scroll: zh-TW %s: %d lines, the English %d (the subtitle follows the"
                     " narration line by line)" % (rid, len(lines), len(en)))
        enc = []
        for ln in lines:
            if "{" in ln or "}" in ln:
                sys.exit("prologue_scroll: zh-TW %s: an escape other than {01xx}: %r" % (rid, ln))
            if not ln.strip():
                sys.exit("prologue_scroll: zh-TW %s: an empty line" % rid)
            try:
                enc.append(G.encode(ln, codes))
            except ValueError as err:
                sys.exit("prologue_scroll: zh-TW %s: cannot encode %r: %s" % (rid, ln, err))
        out.append(enc)
    ids = {"A12.st0.%s_%03d.%s" % (sym, k, dub) for k in range(len(english))}
    extra = sorted(i for i in table if i.startswith("A12.st0.%s_" % sym) and i.endswith("." + dub) and i not in ids)
    if extra:
        sys.exit("prologue_scroll: zh-TW %s: no such paragraph (the English has %d)" % (" ".join(extra), len(english)))
    return out


def retail_paragraphs():
    """the PS1 dub's English paragraphs (lines): the US prologue_script_en of prologue_cutscene_script.h
    (after its #else; C string literals, \\xHH escapes)"""
    src = open(RETAIL_H).read()
    m = re.search(r"prologue_script_en\[\] =(.*?);", src[src.index("#else"):], re.S)
    raw = bytearray()
    for lit in re.findall(r'"((?:[^"\\]|\\.)*)"', m.group(1)):
        i = 0
        while i < len(lit):
            if lit.startswith("\\x", i):
                j = i + 2
                while j < len(lit) and lit[j] in "0123456789abcdefABCDEF":
                    j += 1
                raw.append(int(lit[i + 2:j], 16))
                i = j
            else:
                assert lit[i] != "\\", "prologue_cutscene_script.h: escape %r" % lit[i:i + 2]
                raw.append(ord(lit[i]))
                i += 1
    raw.append(0)   # (the literal's own)
    paras, cur, line, i = [], [], b"", 0
    while raw[i]:
        if raw[i] in (1, 2):
            cur.append(line.decode("ascii"))
            line = b""
            if raw[i] == 2:
                paras.append(cur)
                cur = []
            i += 2
            continue
        line += bytes([raw[i]])
        i += 1
    cur.append(line.decode("ascii"))
    paras.append(cur)
    return paras


def zh_scripts(off):
    """MOD_ZHTW=1: {the Chinese array: its script} of each dub (the PSP one unless off)"""
    import zhtw_glyphs as G
    try:
        table = {i: zh for i, zh, _ in G.read_tsv(os.path.join(ZH_STRINGS, ZH_FILE))}
        codes = G.zhtw_codebook(ZH_STRINGS)
    except (OSError, ValueError) as err:
        sys.exit("prologue_scroll: zh-TW: %s" % err)
    english = {"us": retail_paragraphs, "jp": jp_paragraphs, "psp": psp_paragraphs}
    out = {}
    for dub, sym, arr in ZH_DUBS:
        if dub == "psp" and off:
            continue
        out[arr] = zh_script(zh_paragraphs(table, sym, dub, english[dub](), codes), "zh-TW " + arr)
    return out


def c_bytes(b):
    rows = [", ".join("0x%02X" % x for x in b[i:i + 12]) for i in range(0, len(b), 12)]
    return "\n".join("    " + r + "," for r in rows)


def generate(off):
    jp = script(jp_paragraphs(), "retranslation")
    psp = None if off else script(psp_paragraphs(), "PSP scroll")
    zh = zh_scripts(off) if zh_on() else None
    s = ("// Generated by mods/sotn-ultimate/tools/prologue_scroll.py, do not edit\n"
         "// The prologue scroll's text per dub (3101C_psx.c func_801B1298): the\n"
         "// JP dub's English retranslation (Gemini, throughhim413, Tom; used with\n"
         "// permission) and the PSP dub's English scroll; byte 0 = the first\n"
         "// line's x, then a retail-format script\n"
         "#if defined(MOD_SATURN) && defined(VERSION_US)\n"
         "#define MOD_PROLOGUE_SCROLL\n"
         "static const u8 g_ModScrollJp[%d]%s = {\n%s\n};\n"
         % (len(jp), " __attribute__((used))" if zh else "", c_bytes(jp)))
    if psp:
        s += ("#define MOD_PROLOGUE_SCROLL_PSP\n"
              "// filled from the UMD by prologue_scroll.py --apply\n"
              "u8 g_ModScrollPsp[%d] __attribute__((section(\".rodata\"))) = {0};\n" % len(psp))
    if zh:
        s += ("#ifdef MOD_ZHTW\n"
              "// zh-TW: each dub's Chinese (zhtw/strings/A12.tsv) in the codebook's codes, the\n"
              "// same shape, each line's x for the double-width drawing (3101C_psx.c\n"
              "// ModZhScrollChar); the English above stays (zhtw_extract.py reads it)\n"
              "#define MOD_PROLOGUE_SCROLL_ZHTW\n")
        for _, _, arr in ZH_DUBS:
            if arr in zh:
                s += "const u8 %s[%d] = {\n%s\n};\n" % (arr, len(zh[arr]), c_bytes(zh[arr]))
        s += "#endif\n"
    s += ("static u16 g_ModScrollX; // the first line's x\n"
          "static u8* ModPrologueScript(u8* script) {\n"
          "    const u8* s = NULL;\n"
          "\n")
    if zh:
        s += ("#ifdef MOD_PROLOGUE_SCROLL_ZHTW\n"
              "    if (MOD_JP_DUB_ON()) {\n"
              "        s = g_ModScrollZhJp;\n")
        if "g_ModScrollZhPsp" in zh:
            s += ("    } else if (MOD_PSP_DUB_ON()) {\n"
                  "        s = g_ModScrollZhPsp;\n")
        s += ("    } else {\n"
              "        s = g_ModScrollZhUs;\n"
              "    }\n"
              "#else\n")
    s += ("    if (MOD_JP_DUB_ON()) {\n"
          "        s = g_ModScrollJp;\n")
    if psp:
        s += ("    } else if (MOD_PSP_DUB_ON() && g_ModScrollPsp[1]) {\n"
              "        s = g_ModScrollPsp;\n")
    s += "    }\n"
    if zh:
        s += "#endif\n"
    s += ("    if (!s) {\n"
          "        g_ModScrollX = 0x16; // retail's (func_801B101C)\n"
          "        return script;\n"
          "    }\n"
          "    g_ModScrollX = s[0];\n"
          "    return (u8*)s + 1;\n"
          "}\n"
          "#endif\n")
    old = open(HEADER).read() if os.path.exists(HEADER) else None
    if old != s:
        open(HEADER, "w").write(s)
    os.makedirs(os.path.dirname(TOKENS), exist_ok=True)
    lines = [] if off else [line for p in psp_paragraphs() for line in p]
    json.dump({"file": "ST/ST0/ST0.BIN", "tokens": lines,
               "psp": psp.hex() if psp else None}, open(TOKENS, "w"))
    print("prologue scroll: JP %d bytes%s%s" % (len(jp), "" if off else ", PSP %d bytes" % len(psp),
          "; zh-TW %s" % ", ".join("%s %d bytes" % (a[len("g_ModScrollZh"):], len(b)) for a, b in zh.items())
          if zh else ""))


def zh_check():
    """MOD_ZHTW=1: ST0.BIN's Chinese scripts (the map's g_ModScrollZh*) are zh_scripts' now (A12.tsv and the
    codebook as they are: a character added anywhere moves codes); exits naming the one that is not"""
    want = zh_scripts(not json.load(open(TOKENS))["psp"])
    m = open(MAP).read()
    b = open(BIN, "rb").read()
    for arr, s in want.items():
        a = re.search(r"0x([0-9a-f]+)\s+%s\n" % arr, m)
        if not a:
            sys.exit("prologue_scroll: stst0.map: %s not linked (mod_prologue_scroll.h made without"
                     " MOD_ZHTW=1?): run build_disc.sh" % arr)
        o = int(a[1], 16) - BASE
        if b[o:o + len(s)] != s:
            sys.exit("prologue_scroll: build/us/ST0.BIN at 0x%X: %s is not this tree's Chinese (A12.tsv or"
                     " the codebook changed): run build_disc.sh" % (o, arr))
    print("prologue scroll: zh-TW %s in place" % ", ".join(sorted(want)))


def apply(check):
    if check and zh_on():
        zh_check()
    plan = json.load(open(TOKENS))
    if not plan["psp"]:
        return
    psp = bytes.fromhex(plan["psp"])
    m = re.search(r"0x([0-9a-f]+)\s+g_ModScrollPsp\n", open(MAP).read())
    assert m, "stst0.map: g_ModScrollPsp not linked (mod_prologue_scroll.h?)"
    o = int(m[1], 16) - BASE
    b = bytearray(open(BIN, "rb").read())
    if bytes(b[o:o + len(psp)]) == psp:
        print("prologue scroll: PSP copy in place")
        return
    if check:
        sys.exit("prologue_scroll: build/us/ST0.BIN at 0x%X: the PSP copy is not filled" % o)
    assert not any(b[o:o + len(psp)]), "ST0.BIN at 0x%X: not the empty PSP copy" % o
    b[o:o + len(psp)] = psp
    open(BIN, "wb").write(b)
    print("prologue scroll: PSP copy filled (build/us/ST0.BIN)")


if __name__ == "__main__":
    if "--apply" in sys.argv or "--check" in sys.argv:
        apply("--check" in sys.argv)
    else:
        generate("--off" in sys.argv)
