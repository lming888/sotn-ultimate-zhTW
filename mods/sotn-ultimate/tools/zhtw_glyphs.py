"""Glyphs and translation encoding: read a BDF bitmap font, pack 12x12 glyphs, and convert translations into game bytes.

A glyph is 12 integers (12 bits per row, bit 11 is the leftmost pixel).

The codebook (zhtw_codebook) is a function of the translation files and the speaker names (the
overlays' actor_names in the sources, their Chinese from the glossary: speaker_names, speaker_zh) alone,
shared by build_zhtw.py and psp_script.py (which runs before any zh-TW build product exists and is
imported by zhtw_extract.py, so it cannot import build_zhtw.py): this module imports nothing of the
project.
"""
import functools
import os
import re
import struct

LINE_MAX = 0x8A          # a line is 0x90 bytes; 6 are kept for the last character
SHOP_MAX = 0x79          # shop item description (src/st/lib/e_shop.c:3194, size 0x7E): the loop
                         # stops the line once pos >= size - 5 after a character (e_shop.c:993-994)
CELL = 12
CELL_BYTES = 18          # a packed 12x12 glyph
FIRST_CODE = 0x8540      # slot 0's code
TRAILS = 189             # trail bytes 0x40-0xFC per lead byte (0x7F included)
# the blob's glyph area offset (build_zhtw.GLYPH_OFF: the 0x10 header and the 0x1000 code area before it)
GLYPH_OFF = 0x1010
# The block's room: from 0x801F0000 (build_zhtw.BLOB_ADDR) AREA_SIZE bytes, its last
# word the tail magic (SEL's "the whole block is in"), so the blob itself at most BLOB_MAX. Was 0x7800
# (up to 0x801F7800, the InitHeap area). The one parameter of the capacity: SEL's one load reads that
# much (PAD + AREA_SIZE, whole sectors: a multiple of 0x800), towards the stack at the top of RAM.
# 0x8800 (to 0x801F8800): 9,728 bytes below the deepest stack seen in the emulator, 0x801FAE00 (DRA's
# AllocPrimitives recurses once per primitive, 40 bytes a level; RCAT's Frozen Half death asks 512, the
# most of any constant count). Making that recursion a loop would let this grow (to
# about 0xC000) with nothing else changed.
AREA_SIZE = 0x8800
BLOB_MAX = AREA_SIZE - 4


def _picture(*rows):
    """12 rows of '#' (a dot) and '.' from column 0 (the rest of a row blank) -> 12 integers."""
    return [int(r.ljust(CELL, '.').replace('#', '1').replace('.', '0'), 2) for r in rows]


# The project's own small glyphs, in no BDF: the "+10" of four relics' descriptions
# (A2.dra.relic_01A_desc to 01D: 力量 / 體質 / 智力 / 幸運 +10; the BIOS's full-width ＋１０ stood taller
# and thinner than the Chinese beside them). The hanzi's height (rows 1-11, as the font's) and its
# 1-dot strokes, half a hanzi wide (5 dots: an advance of 3, 6 dots, where a hanzi's is 12). The
# translations write them as the superscript characters ⁺ ¹ ⁰ (U+207A, U+00B9, U+2070), used nowhere
# else; load_bdf puts them in every font it reads, so they take codes and cells as any character
# (zhtw_text.TW_EXTRA_ALLOWED lets them into the translations).
SMALL_GLYPHS = {
    "\u207a": _picture("", "", "", "", "..#", "..#", "#####", "..#", "..#", "", "", ""),
    "\u00b9": _picture("", "..#", ".##", "#.#", "..#", "..#", "..#", "..#", "..#", "..#", "..#", "#####"),
    "\u2070": _picture("", ".###", "#...#", "#...#", "#...#", "#...#", "#...#", "#...#", "#...#", "#...#",
                        "#...#", ".###"),
}


def load_bdf(path):
    """Unicode code point -> 12 integers; placed into the 12x12 cell on the baseline using BBX and FONT_DESCENT.
    SMALL_GLYPHS in place of the file's own for those code points."""
    font = {}
    descent = 0
    cur = None
    bbx = None
    rows = None
    with open(path, encoding='utf-8', errors='replace') as f:
        for line in f:
            p = line.split()
            if not p:
                continue
            key = p[0]
            if key == 'FONT_DESCENT':
                descent = int(p[1])
            elif key == 'ENCODING':
                cur = int(p[1])
                rows = None
            elif key == 'BBX':
                bbx = tuple(int(x) for x in p[1:5])
            elif key == 'BITMAP':
                rows = []
            elif key == 'ENDCHAR':
                if cur is not None and cur >= 0 and rows is not None:
                    font[cur] = _place(bbx, rows, descent)
                cur = None
                rows = None
            elif rows is not None:
                rows.append(key)
    font.update({ord(c): list(rows) for c, rows in SMALL_GLYPHS.items()})
    return font


def _place(bbx, hexrows, descent):
    w, h, xo, yo = bbx
    cell = [0] * CELL
    y0 = CELL - descent - (yo + h)
    for r, hx in enumerate(hexrows):
        v = int(hx, 16)
        nbits = len(hx) * 4
        for x in range(w):
            if v >> (nbits - 1 - x) & 1 and 0 <= y0 + r < CELL and 0 <= xo + x < CELL:
                cell[y0 + r] |= 1 << (CELL - 1 - (xo + x))
    return cell


def pack(rows):
    """12 rows x 12 bits -> 18 B; row-major, left to right, most significant bit first within a byte."""
    v = 0
    for r in rows:
        v = (v << CELL) | (r & 0xFFF)
    return v.to_bytes(18, 'big')


def name_table_bytes(names=None):
    """The bytes of the speakers' name table build_zhtw.name_table puts right after the cells: per name
    its key (2) and count (1) and 2 per character, then the 2-byte end key. names {English: Chinese};
    default this tree's (speaker_zh of speaker_names, the glossary)."""
    if names is None:
        names = speaker_zh(speaker_names())
    return 2 + sum(3 + 2 * len(zh) for zh in names.values())


def max_slots(blob_max=BLOB_MAX, glyph_off=GLYPH_OFF, names=None):
    """Most glyph cells one blob can hold: glyph_off + 18 B per slot + the name table
    (name_table_bytes(names), always after the cells, build_zhtw.name_table) <= blob_max. (Before
    before only the table's 2-byte end key was counted: the 10 names' 88 bytes went over the
    blob at link time with 1470 characters, 4 below the capacity printed then.)"""
    return (blob_max - glyph_off - name_table_bytes(names)) // CELL_BYTES


def max_chars(blob_max=BLOB_MAX, glyph_off=GLYPH_OFF, names=None):
    """Most characters one blob can hold: the max_slots() cells less the reserved codes' (their
    cells stay empty, the numbering does not skip them)."""
    n = max_slots(blob_max, glyph_off, names)
    return n - sum(1 for c in RESERVED_CODES if code_slot(c) < n)


# The lead bytes a custom code can have: as many as the area's cells need (LEAD_COUNT, from
# AREA_SIZE: the most cells a blob of BLOB_MAX holds, with no name table), from 0x85 on. Every runtime
# test "is this byte a code's lead" uses the same number (build_zhtw.py passes it: ZHTW_LEADS to the
# block's code, MOD_ZHTW_LEADS in mod_zhtw_build.h to the overlays). Was 9 (0x85-0x8D).
LEAD_COUNT = -(-((BLOB_MAX - GLYPH_OFF) // CELL_BYTES) // TRAILS)
LEADS = range(0x85, 0x85 + LEAD_COUNT)   # a custom code's lead byte (assign_codes); its trail byte is 0x40-0xFC

# Codes never given to a character: the Shift-JIS codes of the Japanese characters in SEL's string
# literals (src/st/sel/2C048.c: the title menu's preloaded strings, output mode 3, drawn through the
# Kanji ROM) that fall inside the custom range; a glyph for them would replace those Japanese
# characters. Their glyph cells stay empty (all 0): the runtime passes a code whose cell is empty to the
# original function. Scanned from the source when this module is loaded, not written here: the
# wider lead range takes in more of them (0x85-0x8D had 4: 0x89BB 0x8A6D 0x8AFA 0x8C88).
SEL_MENU_SRC = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                             "../../../src/st/sel/2C048.c"))
_C_STRING_RE = re.compile(r'"((?:[^"\\\n]|\\.)*)"')


def scan_reserved(path=SEL_MENU_SRC, leads=None):
    """The Shift-JIS codes (sorted, a tuple) of the characters in the C string literals of path (utf-8
    source, as the build encodes it) that are custom codes: lead byte in LEADS, trail 0x40-0xFC. A
    character Shift-JIS has not is skipped (it cannot be a two-byte code there). leads: another lead
    range (default LEADS). OSError: no file."""
    leads = LEADS if leads is None else leads
    with open(path, encoding="utf-8") as f:
        text = f.read()
    codes = set()
    for lit in _C_STRING_RE.findall(text):
        for ch in lit:
            if ord(ch) < 0x80:
                continue
            try:
                b = ch.encode("shift_jis")
            except UnicodeEncodeError:
                continue
            if len(b) == 2 and b[0] in leads and 0x40 <= b[1] < 0x40 + TRAILS:
                codes.add(b[0] << 8 | b[1])
    return tuple(sorted(codes))


RESERVED_CODES = scan_reserved()


def _slot_code(slot):
    return ((0x85 + slot // TRAILS) << 8) | (0x40 + slot % TRAILS)


def code_slot(code):
    """The slot (glyph cell number) of a code of the sequence: _slot_code's inverse."""
    lead, trail = code >> 8, code & 0xFF
    if lead < 0x85 or not 0x40 <= trail <= 0x40 + TRAILS - 1:
        raise ValueError('not a custom code: 0x%04X' % code)
    return (lead - 0x85) * TRAILS + trail - 0x40


def assign_codes(chars):
    """Sorted by Unicode, each character gets the next code of the sequence
    ((0x85 + s // 189) << 8) | (0x40 + s % 189), s = 0, 1, 2, ..., skipping RESERVED_CODES (so the
    codes stay strictly ascending). s is also the character's glyph cell in the blob (code_slot).
    The one place that decides the codes: strings, glyph cells and end value all come from here.
    More than max_chars() characters do not fit the heap: ValueError naming both numbers."""
    chars = sorted(chars)
    if len(chars) > max_chars():
        raise ValueError('too many characters: %d > capacity %d' % (len(chars), max_chars()))
    codes, slot = {}, 0
    for ch in chars:
        while _slot_code(slot) in RESERVED_CODES:
            slot += 1
        codes[ch] = _slot_code(slot)
        slot += 1
    return codes


# ASCII symbols that shift_jis cannot encode as a full-width form, or that get special handling, use this fixed table; None = unsupported.
_ASCII_PUNCT = {
    "'": b'\x81\x66',    # how the game's original data writes the apostrophe
    '-': b'\x81\x7c',
    '~': b'\x81\x60',
    '"': None,           # 0x8168 gets special handling in menu.c:2507, unsupported in this phase
}


def encode(text, codes):
    """Translation -> game bytes (without the terminating 0)."""
    out = bytearray()
    for ch in text:
        o = ord(ch)
        if ('a' <= ch <= 'z') or ('A' <= ch <= 'Z') or ch == ' ':
            out.append(o)
        elif ch in _ASCII_PUNCT:
            if _ASCII_PUNCT[ch] is None:
                raise ValueError('unsupported character %r (U+%04X)' % (ch, o))
            out += _ASCII_PUNCT[ch]
        elif 0x21 <= o <= 0x7E:
            try:
                out += chr(o + 0xFEE0).encode('shift_jis')
            except UnicodeEncodeError:
                raise ValueError('cannot encode character %r (U+%04X)' % (ch, o)) from None
        elif ch in codes:
            out += codes[ch].to_bytes(2, 'big')
        else:
            raise ValueError('cannot encode character %r (U+%04X)' % (ch, o))
    return bytes(out)


def advance(rows):
    """Unit is 2 dots; follows src/dra/menu.c:2516-2566. None (a blank character) returns 3."""
    if rows is None:
        return 3
    lo = hi = None            # leftmost / rightmost byte that has a lit pixel (2 columns per byte)
    for b in range(CELL // 2):
        mask = 0x3 << (CELL - 2 * (b + 1))
        if any(r & mask for r in rows):
            if lo is None:
                lo = b
            hi = b
    if lo is None:
        raise ValueError('blank glyph')
    j = hi - lo
    right_col_bit = 1 << (CELL - 1 - (2 * hi + 1))   # right half of byte hi (odd column)
    if any(r & right_col_bit for r in rows):
        j += 1
    if j < CELL // 2:
        j += 1
    return j


def line_width(text, codes, font):
    """Sum of the widths of all characters. A space is 3, a character with a custom code uses
    advance(its glyph in font), English letters and ASCII symbols / digits converted to full-width are 4,
    and any other full-width symbol that is not a custom character is 6.
    The English and symbol widths are estimates; the actual width is decided by the BIOS glyph."""
    w = 0
    for ch in text:
        if ch == ' ':
            w += advance(None)
        elif ch in codes:
            w += advance(font[ord(ch)])
        elif 0x21 <= ord(ch) <= 0x7E:
            w += 4
        else:
            w += 6
    return w


def shop_width(text, codes, font):
    """The shop's position before the last character: the widths of all characters but the last.
    The shop's item description (func_us_801B0C40, src/st/lib/e_shop.c:878) gives each character
    the same width as menu.c (empty left columns trimmed, the rightmost lit byte, +1 for a lit right
    dot, +1 below 6, +2 for a space), so line_width's per-character widths apply; but it checks
    after drawing each character and stops the line once pos >= SHOP_MAX (the rest goes on 16 rows
    lower). The whole translation is drawn on its line when this is < SHOP_MAX."""
    return line_width(text[:-1], codes, font)


def validate_glyph(rows):
    if not any(rows):
        raise ValueError('blank glyph')
    if any(r & 1 for r in rows):
        raise ValueError('glyph touches column 11')


# ---------------------------------------------------------------- the codebook (build_zhtw.py, psp_script.py)
STRINGS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "zhtw", "strings")
# the families whose characters get a code: build_zhtw.WRITTEN (FAMILIES + DIALOGUE + CODED), and JP_FILE, PSP_FILE
# (the 8x8 names and labels B3 B4 B5 B7 B8 B10 B11, the Librarian's us script B9; A12, the
# prologue scroll, which prologue_scroll.py compiles into ST0)
CODEBOOK_FAMILIES = ("A1", "A2", "A3", "A4", "A5", "A6", "A7", "A8", "A9", "A10", "A12", "B1",
                     "B3", "B4", "B5", "B7", "B8", "B9", "B10", "B11")
# The JP dub's Chinese text (psp_script.py, MOD_ZHTW=1): id<TAB>zh, id = JP.<overlay>.0x<Japanese disc voice
# id, upper-case hex> (the key of tools/retrans/dialogue_jp.json), zh one sentence with {01} at each line
# break (no other control code), empty = not translated (the copy keeps its English). Not written in place
# like the families: psp_script.py puts it into the JP copies it makes; its characters take codes here.
# The id's hex has no leading zero: JP.st0.0x0356 would be JP.st0.0x356's key again.
JP_FILE = "JP.tsv"
JP_ID_RE = re.compile(r"JP\.([a-z0-9]+)\.0x([1-9A-F][0-9A-F]*)")
JP_BREAK = "{01}"
# The PSP dub's Chinese text: JP_FILE's shape and rules, id = PSP.<overlay>.0x<PSP voice id,
# upper-case hex> (psp_script.py's line for a PS1 slot: its TEXT_OVERRIDE, else slot - 2; APPEND's PSP-only
# line, rbo6's 0x531, too). psp_script.py puts it into the PSP copies it makes; its characters take codes
# here. A MOD_ZHTW build needs a line for every voiced line of a PSP copy (psp_script.py fails otherwise).
PSP_FILE = "PSP.tsv"
PSP_ID_RE = re.compile(r"PSP\.([a-z0-9]+)\.0x([1-9A-F][0-9A-F]*)")
_ESC_RE = re.compile(r"\{([0-9A-F]{2}(?:[0-9A-F]{2})*)\}|([^{}])", re.S)   # zhtw_extract.ESC_RE


def read_tsv(path):
    """[(id, zh, line number)] of an id<TAB>zh file (utf-8-sig; # lines, blank lines, the id<TAB>zh header
    and empty translations skipped), as build_zhtw.read_strings reads it. ValueError naming the line for
    one that is not two columns."""
    out = []
    with open(path, encoding="utf-8-sig") as f:
        for n, line in enumerate(f, 1):
            line = line.rstrip("\r\n")
            if not line.strip() or line.startswith("#") or line == "id\tzh":
                continue
            parts = line.split("\t")
            if len(parts) != 2:
                raise ValueError("%s:%d: want id<TAB>zh" % (os.path.basename(path), n))
            if parts[1]:
                out.append((parts[0], parts[1], n))
    return out


def text_chars(text):
    """The characters of a translation that need a code: the non-ASCII ones outside the {..} escapes
    (build_zhtw.text_chars). ValueError on a stray brace."""
    out, pos = [], 0
    for m in _ESC_RE.finditer(text):
        if m.start() != pos:
            break
        pos = m.end()
        if m.group(2) and ord(m.group(2)) > 0x7F:
            out.append(m.group(2))
    if pos != len(text):
        raise ValueError("bad {..} escape at %d" % pos)
    return out


def codebook_chars(texts):
    """The sorted characters of the translations texts that take a code"""
    return sorted({c for t in texts for c in text_chars(t)})


def read_jp(path=None):
    """{id: zh} of JP_FILE (path; default STRINGS_DIR's), the empty ones left out; no file: {}.
    ValueError naming the line: not two columns, an id not JP.<overlay>.0x<HEX>, an id given twice."""
    return _read_dub(path or os.path.join(STRINGS_DIR, JP_FILE), JP_ID_RE, "JP")


def read_psp(path=None):
    """read_jp of PSP_FILE (path; default STRINGS_DIR's): ids PSP.<overlay>.0x<HEX>"""
    return _read_dub(path or os.path.join(STRINGS_DIR, PSP_FILE), PSP_ID_RE, "PSP")


def _read_dub(path, id_re, tag):
    """read_jp / read_psp: path's {id: zh}, ids id_re's (tag.<overlay>.0x<HEX>)"""
    if not os.path.exists(path):
        return {}
    out, seen = {}, {}
    with open(path, encoding="utf-8-sig") as f:
        for n, line in enumerate(f, 1):
            line = line.rstrip("\r\n")
            if not line.strip() or line.startswith("#") or line == "id\tzh":
                continue
            at = "%s:%d" % (os.path.basename(path), n)
            parts = line.split("\t")
            if len(parts) != 2:
                raise ValueError("%s: want id<TAB>zh" % at)
            i, zh = parts
            if not id_re.fullmatch(i):
                raise ValueError("%s: %r is not %s.<overlay>.0x<upper-case hex voice id, no leading zero>"
                                 % (at, i, tag))
            if i in seen:
                raise ValueError("%s: %s already at %s" % (at, i, seen[i]))
            seen[i] = at
            if zh:
                out[i] = zh
    return out


def jp_key(i):
    """JP.<overlay>.0x<id> -> (overlay, voice id)"""
    m = JP_ID_RE.fullmatch(i)
    return m.group(1), int(m.group(2), 16)


def psp_key(i):
    """PSP.<overlay>.0x<id> -> (overlay, PSP voice id)"""
    m = PSP_ID_RE.fullmatch(i)
    return m.group(1), int(m.group(2), 16)


def jp_split(zh):
    """A JP_FILE sentence -> its lines (split at {01}). ValueError on any other {..} or a stray brace."""
    lines = zh.split(JP_BREAK)
    for ln in lines:
        if "{" in ln or "}" in ln:
            raise ValueError("only %s may be in braces: %r" % (JP_BREAK, ln))
    return lines


def zhtw_jp_lines(path=None):
    """{(overlay, Japanese disc voice id): [line, ...]} of JP_FILE (read_jp, jp_split); ValueError naming
    the id for a bad sentence"""
    return _dub_lines(read_jp(path), jp_key)


def zhtw_psp_lines(path=None):
    """zhtw_jp_lines of PSP_FILE: {(overlay, PSP voice id): [line, ...]}"""
    return _dub_lines(read_psp(path), psp_key)


def _dub_lines(table, key):
    out = {}
    for i, zh in table.items():
        try:
            out[key(i)] = jp_split(zh)
        except ValueError as err:
            raise ValueError("%s: %s" % (i, err)) from None
    return out


def zhtw_texts(strings_dir=None):
    """Every translation that takes codes: the CODEBOOK_FAMILIES' files, JP_FILE and PSP_FILE in strings_dir
    (default STRINGS_DIR). ValueError: a family's file missing, a line in another shape."""
    d = strings_dir or STRINGS_DIR
    out = []
    for fam in CODEBOOK_FAMILIES:
        p = os.path.join(d, fam + ".tsv")
        if not os.path.exists(p):
            raise ValueError("%s missing" % p)
        out += [zh for _, zh, _ in read_tsv(p)]
    return (out + list(read_jp(os.path.join(d, JP_FILE)).values()) +
            list(read_psp(os.path.join(d, PSP_FILE)).values()))


def zhtw_codebook(strings_dir=None, names=None):
    """{character: code} of every translation (zhtw_texts) and of the speaker names' Chinese (names; default
    name_texts(): this tree's): assign_codes over codebook_chars. The one codebook: build_zhtw.py's
    strings, blob and name table, psp_script.py's JP and PSP copies. ValueError over capacity or for a speaker
    name the glossary has not."""
    return assign_codes(codebook_chars(zhtw_texts(strings_dir) +
                                       list(name_texts() if names is None else names)))


# ---------------------------------------------------------------- the speaker names
# The name above the cutscene box (src/st/cutscene_actor_name.h): each overlay's actor_names, read from
# the sources (src/st/<x>/*.c, src/boss/<x>/*.c: `static const char* actor_names[] = {_S(".."), ..};`;
# the PSP files, *_psp, skipped) and from the bosses with only machine code (asm/us/<st|boss>/<x>/data/
# *.data.s: `glabel actor_names`, .words naming the strings, whose .words are the game's text bytes: a
# character - 0x20, FF 00 the end). Their Chinese is the glossary's (whatever its status); the blob's
# name table (build_zhtw.name_table) has each one's codes, ZhtwName (zhtw_blob.c) draws them.
REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
GLOSSARY = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "zhtw", "glossary.tsv")
# A name's Chinese is drawn from x 0x38 (the English name's), 12 dots a character, and stays left of
# x 240, where the box's text lines end (ZH_COLS; the same in every box, NO4's and the bosses' too):
# (240 - 0x38) // 12 = 15 characters. (Its VRAM row below the text holds 64 units = 21 characters.)
NAME_MAX = (240 - 0x38) // 12
_C_NAMES_RE = re.compile(r"^static const char\* actor_names\[\] = \{(.*?)\};", re.M | re.S)
_S_RE = re.compile(r'_S\("([^"]*)"\)')
_GLABEL_RE = re.compile(r"^glabel (\w+)\n(.*?)^\.size ", re.M | re.S)
_WORD_RE = re.compile(r"\.word (0x[0-9A-Fa-f]+|\w+)")


def asm_labels(text):
    """{label: [.word value, ...]} of a .s file's glabels (a value an int, or the symbol a word names)"""
    out = {}
    for label, body in _GLABEL_RE.findall(text):
        out[label] = [int(w, 16) if w.startswith("0x") else w for w in _WORD_RE.findall(body)]
    return out


def game_text(words):
    """The English of the game's text bytes in .word values (little-endian): a character - 0x20, up to
    FF 00. ValueError when FF 00 is not there."""
    b = b"".join(struct.pack("<I", w) for w in words)
    end = b.find(b"\xFF\x00")
    if end < 0 or any(c == 0xFF for c in b[:end]):
        raise ValueError("no FF 00 end in %s" % b.hex())
    return "".join(chr(c + 0x20) for c in b[:end])


@functools.lru_cache(maxsize=None)
def speaker_names(root=None):
    """{English name: (overlay, ...)} of every overlay's actor_names (the overlay its BIN's name: ST0, MAR,
    BO2 ...); see above. ValueError for an actor_names the strings of which are not found."""
    root = root or REPO
    out = {}
    for kind in ("st", "boss"):
        base = os.path.join(root, "src", kind)
        for d in sorted(os.listdir(base)) if os.path.isdir(base) else ():
            if d.endswith("_psp") or not os.path.isdir(os.path.join(base, d)):
                continue
            for f in sorted(os.listdir(os.path.join(base, d))):
                if not f.endswith(".c") or "_psp" in f:
                    continue
                with open(os.path.join(base, d, f), encoding="utf-8", errors="replace") as fh:
                    for body in _C_NAMES_RE.findall(fh.read()):
                        for name in _S_RE.findall(body):
                            out.setdefault(name, set()).add(d.upper())
        base = os.path.join(root, "asm", "us", kind)
        for d in sorted(os.listdir(base)) if os.path.isdir(base) else ():
            data = os.path.join(base, d, "data")
            if d.endswith("_psp") or not os.path.isdir(data):
                continue
            labels = {}
            for f in sorted(os.listdir(data)):
                if f.endswith(".s"):
                    with open(os.path.join(data, f), encoding="utf-8", errors="replace") as fh:
                        labels.update(asm_labels(fh.read()))
            for sym in labels.get("actor_names", ()):
                if sym not in labels:
                    raise ValueError("%s: actor_names' %s not in its data" % (d.upper(), sym))
                out.setdefault(game_text(labels[sym]), set()).add(d.upper())
    return {k: tuple(sorted(v)) for k, v in out.items()}


def read_glossary_zh(path=None):
    """{en: zh} of every glossary row (any status; path default GLOSSARY)"""
    out = {}
    with open(path or GLOSSARY, encoding="utf-8-sig") as f:
        for n, line in enumerate(f, 1):
            p = line.rstrip("\r\n").split("\t")
            if n > 1 and len(p) >= 2 and p[0] and p[1]:
                out[p[0]] = p[1]
    return out


def speaker_zh(names, glossary=None):
    """{English name: its Chinese} of names (speaker_names) from the glossary (read_glossary_zh(glossary)).
    ValueError naming the names the glossary has not."""
    g = read_glossary_zh(glossary)
    missing = sorted(n for n in names if n not in g)
    if missing:
        raise ValueError("speaker names not in the glossary: %s" % ", ".join(missing))
    return {n: g[n] for n in names}


def name_texts(root=None, glossary=None):
    """The speaker names' Chinese, sorted (speaker_zh of speaker_names): what the codebook takes for them"""
    return sorted(set(speaker_zh(speaker_names(root), glossary).values()))


def name_key(name):
    """The key ZhtwName makes of a name's 8x8 letters (zhtw_blob.c): key * 33 + letter (its game byte, the
    character - 0x20; the spaces have no sprite), 16 bits"""
    k = 0
    for c in name:
        if c != " ":
            k = (k * 33 + ord(c) - 0x20) & 0xFFFF
    return k


# The cutscene box's Chinese layout (cutscene_mod_zhtw.h, zhtw_blob.c). The punctuation drawn
# narrow: moved left in its cell and 8 dots wide (one column, as a half-width character), the rest of
# the Chinese characters 12 (1.5 columns); … stays full-width (its dots span 10 columns of the font).
NARROW = "，。！？、："
# A line's columns (8 dots each): the text starts at the speaker's name's x 56 and ends at x 240
# (where the English's 21 columns from x 72 ended; the 192-dot text sprite holds it in every box), so
# 184 dots = 23 columns. 15 Chinese characters.
ZH_COLS = 23


def cjk_cols(s):
    """Display columns of a line of text: a Chinese (non-ASCII) character 1.5, one of NARROW 1,
    anything else 1"""
    return sum(1.5 if ord(c) > 0x7F and c not in NARROW else 1 for c in s)


def narrow_codes(codes):
    """The codes of the NARROW characters a codebook ({character: code}) has, a frozenset"""
    return frozenset(codes[c] for c in NARROW if c in codes)


def code_cols(b, narrow=frozenset()):
    """cjk_cols of game bytes (bytes, or a latin-1 str of them): a custom code (lead byte in LEADS and
    the byte after it) 1.5, one in narrow (narrow_codes of the codebook the bytes are in) 1, any other
    byte 1"""
    if isinstance(b, str):
        b = b.encode("latin-1")
    cols, i = 0, 0
    while i < len(b):
        if b[i] in LEADS and i + 1 < len(b):
            cols += 1 if (b[i] << 8 | b[i + 1]) in narrow else 1.5
            i += 2
        else:
            cols, i = cols + 1, i + 1
    return cols
