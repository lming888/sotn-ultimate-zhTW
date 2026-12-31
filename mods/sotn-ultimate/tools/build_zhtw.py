#!/usr/bin/env python3
"""zh-TW: assembly of the heap-area blob (0x801F0000): intercept code, 12x12 glyphs.

Blob format (little-endian):
  0x00 u32 magic "ZHT1"
  0x04 u16 number of characters on this page, u16 glyph page number
  0x08 u16 end value of the assigned character codes (last code + 1), u16 glyph area offset (0x1010)
  0x0C u32 address of the install function (ZhtwInstall)
  0x10 code (0x801F0010 = intercept entry), at most 0x1000; fixed entries for the 8x8 paths:
       0x801F0088 (dialogue), 0x801F0090 (menu: ZhtwMenuStr, MenuDrawStr's), 0x801F0098
       (ZhtwPass: returns a0), 0x801F00A0 (SEL's
       dialogue), 0x801F00A8 (the bosses' dialogue), 0x801F00B0 (NO4's dialogue, Dialogue3),
       0x801F00C0 (the speaker's name, ZhtwName); 0x801F00D8 (the bottom corner
       popup: ZhtwPopup), 0x801F00E0 (LIB's shop: ZhtwShopCell, a code's cache cell)
  0x1010 glyph area, no code table: the cell of code ((0x85 + n // 189) << 8) | (0x40 + n % 189)
  is 0x1010 + n * 18 (n = 0, 1, ... up to the end value's); a reserved code's cell (and one with no
  character) is all 0
  then, at the end value's cell, the speakers' name table (name_table)

On the disc (MONSTER2.BIN from sector MOD_ZHTW_SECTOR, FILE_SIZE // 2048 sectors): PAD zero bytes,
then the blob (at most BLOB_MAX), zero-filled to FILE_SIZE, the magic again in the last 4 bytes (heap
0x801F0000 + TAIL_OFF: SEL's "the whole block is in"; the area is G.AREA_SIZE). SEL reads the whole file with the demo-key load (to DEMO_KEY_PTR),
so the blob lands on 0x801F0000; the CD ring buffer (RING, 8 sectors) is in the padding's range.

The translations (zhtw/strings/<family>.tsv, id<TAB>zh) of FAMILIES are written in place of their
original text: each id is the extraction's row (zhtw_extract.py, run on this tree), which names the
file and offset; DRA's go into DRA.BIN (from the objcopy of dra.elf), the others into the overlay
BINs; sysopt.bin's and charmenu.bin's into their copies in ARC_F2.BIN (ARC_MEMBERS: build_sysopt.sh
and build_charmenu.sh append them there before make disk, so the .bin files themselves are never
written). The blob's characters are the ones the written translations use. The cutscene dialogue of
DIALOGUE (B1 and the Librarian's B9, the us dub) goes over each box's own run of its script, padded
with spaces to the original's bytes (pad_dialogue: the time each box takes stays the original's).
The 8x8 names and labels (B families, rule "8x8"): an 8x8 string's characters as their
codes, its ASCII as the 8x8 cells (kind s) or bytes (kind r), ended by its own end mark; a kind s
string shorter than its original has its FF 00 right after its last character (0 is a blank 8x8
cell, so 0s go only after the end mark): one byte short, the FF 00 runs into the original's end
mark's place (never past it); one longer than its original may take the 0 bytes after its end mark up to the next 4-byte boundary (slack);
so may the rows of SLACK_ROWS (SEL's save label "Maria").

A translation is bound to its original by zhtw/source_hashes.tsv (zhtw_text.py): an id whose
original's hash differs (the ids moved), or that is not listed, fails the build. So does a written
string whose bytes overlap another section of the file, and a character that is not a Taiwan
Traditional one (zhtw_text.is_tw_char, and NOT_TW_IN_BIG5).
"""
import functools
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import zhtw_glyphs as G  # noqa: E402
import zhtw_extract as X  # noqa: E402
import zhtw_text as T  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../.."))
BUS = os.path.join(ROOT, "build/us")
DRA_ELF = os.path.join(BUS, "dra.elf")
DRA_BIN = os.path.join(BUS, "DRA.BIN")
DRA_BASE = 0x800A0000
HOOK_FUNC = "func_80106A28"
CODE_SRC = os.path.join(ROOT, "mods/sotn-ultimate/src/zhtw/zhtw_blob.c")
BDF = os.path.join(ROOT, "mods/sotn-ultimate/zhtw/font/fusion-pixel-12px-monospaced-zh_tw.bdf")

MAGIC = 0x3154485A        # "ZHT1"
BLOB_ADDR = 0x801F0000
# the block's area: G.AREA_SIZE bytes from BLOB_ADDR (0x801F0000-0x801F8800; was the InitHeap
# area 0x801F0000-0x801F7800), less the tail magic
BLOB_MAX = G.BLOB_MAX
TAIL_OFF = G.BLOB_MAX     # the magic again at the area's last word: the whole block is in
AREA_END = BLOB_ADDR + G.AREA_SIZE
CODE_OFF = 0x10
CODE_ADDR = BLOB_ADDR + CODE_OFF
# The code area (0x600 -> 0x800, the speakers' names did not fit; 0x800 -> 0x1000, the
# menu's 8x8 drawing of the names and labels; the glyph area right after it is found through the
# header's offset, the file's size is FILE_SIZE either way; the cells less the speakers' name table
# after them: G.max_chars characters with this tree's names; the larger
# area G.AREA_SIZE more)
CODE_MAX = 0x1000
GLYPH_OFF = CODE_OFF + CODE_MAX   # 0x1010: the glyph area right after the code area (G.GLYPH_OFF)
# the fixed entries the overlays' 8x8 paths call (zhtw_blob.c pins them; blob_code checks)
DIALOG_ENTRY = 0x801F0088       # the cutscene dialogue: a3 = the caller's Dialogue
MENU_ENTRY = 0x801F0090         # MenuDrawStr's (src/dra/menu.c, MOD_ZHTW_MENU_ENTRY): ZhtwMenuStr
PASS_ENTRY = 0x801F0098         # ZhtwPass: v0 = a0 (a string handed back as it came)
# The menu's glyph cache state (zhtw_blob.c MenuCache, MENU_CACHE_BYTES): g_ModDub.zhtwMenu, at this
# offset in g_ModDub (game_mod.h checks the offset and the size under MOD_ZHTW)
MENU_CACHE_OFF = 0xE64
SEL_DIALOG_ENTRY = 0x801F00A0   # SEL's dialogue: a3 = its g_Dialogue (built in)
BOSS_DIALOG_ENTRY = 0x801F00A8  # the 5 bosses with only machine code: a3 = s1
DIALOG3_ENTRY = 0x801F00B0      # NO4's dialogue: a3 = its Dialogue3
NAME_ENTRY = 0x801F00C0         # the speaker's name (ZhtwName): every DrawCutsceneActorName's
SEL_NAME_ENTRY = 0x801F00C8     # SEL's name: a0 = its g_Dialogue.primIndex[1] (built in)
POPUP_ENTRY = 0x801F00D8        # the bottom corner popup (src/st/popup.h, holder_code.c): ZhtwPopup
SHOP_CELL_ENTRY = 0x801F00E0    # LIB's e_shop.c: ZhtwShopCell (a code's cache cell: ZhtwMenuStr, ctx 1)
# unkGraphicsStruct.BottomCornerTextTimer (include/game.h 0x80097410, g_unkGraphicsStruct 0x800973F8):
# ZhtwPopup's cells are not the menu's while it is not 0; BottomCornerTextPrims the next word
POPUP_TIMER_OFF = 0x18
SEL_ELF = os.path.join(BUS, "stsel.elf")
OVERLAY_START = 0x80180000      # the stage / boss overlays' area
OVERLAY_END = 0x801E0000        # an overlay's end, BSS included, stays below (check_stage_data.py)
# the overlays with source whose dialogue draw calls the block (src/st/<x>/cutscene.c or
# e_cutscene_dialogue.c, src/boss/mar/cutscene.c, under MOD_ZHTW): BIN name -> the entry it calls.
# LIB its JP dub's Chinese is JP.tsv's; its PS1 script's family (B9) is written
DIALOGUE_HOOKS = {n: DIALOG_ENTRY for n in ("NO3", "ST0", "DAI", "DRE", "NZ0", "TOP", "CEN",
                                             "RCEN", "MAR", "LIB")}
DIALOGUE_HOOKS.update({"NO4": DIALOG3_ENTRY, "SEL": SEL_DIALOG_ENTRY})
# The bosses with only machine code (asm/us/boss/*): --apply patches the one jal MoveImage of their
# dialogue draw (found by BOSS_DRAW, checked by boss_hook) into a jal to the bosses' entry. BO6RIC2
# is BO6 with the coat (build_bo6ric2.py: same code, same script bytes), patched the same way.
BOSS_HOOKS = {n: BOSS_DIALOG_ENTRY for n in ("BO2", "BO5", "BO6", "RBO2", "RBO6", "BO6RIC2")}
# copies with a dialogue draw that calls the block and is not checked above: CENP (CEN's sources
# with -DMOD_CENP, build_cenp.sh: its scripts are not written: under the PS1 dub it plays the PSP
# lines gen_cen_maria.py puts in (PSP_PRE / PSP_POST), which have no translation rows, and its
# cutscene_data, CEN's English, is not reached there) and SELRIC2 (the final SEL.BIN with the coat,
# build_selric2.py)
COPY_HOOKS = {"CENP": DIALOG_ENTRY, "SELRIC2": SEL_DIALOG_ENTRY}
ALL_HOOKS = dict(DIALOGUE_HOOKS, **BOSS_HOOKS, **COPY_HOOKS)
# link map (build/us/<it>.map; its basename_BSS_END) where it is not st<name>
HOOK_MAPS = {"BO6RIC2": "bobo6", "SELRIC2": "stsel", "CENP": "mod/cenp/stcenp"}
# the overlays whose DrawCutsceneActorName (src/st/cutscene_actor_name.h, the bosses' too: it is C in
# them) calls a name entry once -> that entry: all of them (CENP too too: CEN's names,
# as CEN's); SEL (and its copy) through its own
NAME_HOOKS = {n: SEL_NAME_ENTRY if n in ("SEL", "SELRIC2") else NAME_ENTRY for n in ALL_HOOKS}
NAME_ENTRIES = (NAME_ENTRY, SEL_NAME_ENTRY)
# SEL's speaker names SEL loads its own PAL_UNK_196 (src/st/sel/banks.c D_801805FC, retail
# data at its retail address: check_stage_data.py), the disc's with colour 6 only (the text's light
# gray), so the names' colour ZHTW_NAME_INK (7, zhtw_blob.c) is clear there. --apply writes the other
# stages' colour 7 (light yellow, as 7b read it in ST0) into it (sel_ink): listed in zhtw_edits.json
# and ZHTW_APPLIED like the strings, so check_stage_data.py lets it through in a zh-TW build only and
# the off build puts the disc's back (restore_originals); SELRIC2 is made from that SEL.BIN
# (build_selric2.py, after --apply)
SEL_REL = "build/us/SEL.BIN"
SEL_INK_PALETTE = 0x801805FC - 0x80180000          # D_801805FC's offset in SEL.BIN
SEL_INK_PALETTE_DISC = (0,) * 6 + (0x6339,) + (0,) * 9
SEL_INK = 7                                        # zhtw_blob.c ZHTW_NAME_INK
SEL_INK_COLOUR = 0x1F5F
# a copy of a dialogue overlay whose script bytes are the source's: the source's B1 patches go
# into it too (BO6RIC2 is made from BO6.BIN before --apply, build_disc.sh)
DIALOGUE_COPIES = {"build/us/BO6RIC2.BIN": "build/us/BO6.BIN"}
MOVE_IMAGE = 0x80012BEC


def jal(addr):
    return 0x0C000000 | (addr >> 2 & 0x03FFFFFF)


# the bosses' dialogue draw (asm/us/boss/<name>: the default case of the script byte switch, the
# machine code of the stages' "default:" in st/*/cutscene.c, from the skip test to the j after
# nextCharX += 2; 49 words, the same in BO2 BO5 BO6 RBO2 RBO6 of the
# retail BINs), retail BO5 0x801A58A8. s1 is the
# Dialogue (speed +0x17, timer +0x16); X, Y: nextCharX / nextCharY (Dialogue + 0xA / + 0xE) by their
# absolute address; word BOSS_CALL is jal MoveImage(a0 rect, a1 X, a2 y set in the delay slot).
# The words themselves are not here: this block and the three below are read from the builder's own
# disc, the retail BO5.BIN (retail_words)
RETAIL_BO5 = "disks/us/BOSS/BO5/BO5.BIN"
RETAIL_BO5_SHA256 = "b3beb8a8d5dfca90d9e60d28a022d78ae2bd75ea1fe2edf501a423904c776228"
BOSS_DRAW = (0x258A8, 49)       # where in the retail BO5.BIN (retail_words), how many words
BOSS_CALL = 39
# relocated fields: %hi / %lo halves (skip flag 0-1, X 11-12 24-25 41-42 45-46, Y 26-27) and the
# branch offset to the loop head (3) are the low half; the j targets (16, 47) the low 26 bits
BOSS_DRAW_MASK = {i: 0xFFFF0000 for i in (0, 1, 3, 11, 12, 24, 25, 26, 27, 41, 42, 45, 46)}
BOSS_DRAW_MASK.update({16: 0xFC000000, 47: 0xFC000000, BOSS_CALL: 0})
# the loop head the skip path goes back to (retail BO5 0x801A5080): s4 = Dialogue + 0x16 (lui / addiu),
# s1 = s4 - 22 (the Dialogue), s0, s3; then scriptCur (Dialogue + 0) read and incremented, the byte
# in a2, and a byte >= 25 (no op) branches to the draw block (word 22)
BOSS_LOOP = (0x25080, 24)
BOSS_LOOP_HEAD = 5
BOSS_LOOP_MASK = {i: 0xFFFF0000 for i in (0, 1, 9, 10, 12, 22)}
# The box's Chinese layout (the stages' values are cutscene_mod_zhtw.h's: ZHTW_LINE_SPACING,
# ZHTW_SCROLL_FRAMES): line spacing 14 dots, the scroll 7 frames of 2 dots. The bosses' C helpers
# (CutsceneUnk1, CutsceneUnk4: the first line, the lines' x) take the header; their machine code's two
# constants are patched like the call (boss_layout): retail BO5 0x801A512C, nextLineY += 12 in the
# line break (lhu v0, -4(s0); nop; addiu v0, v0, 12; sh v0, -4(s0)), and 0x801A596C, the scroll's end
# (jal ScaleCutsceneAvatar; ori a0, zero, 2; lui / lh v0, portraitAnimTimer; nop; slti v0, v0, 6)
LINE_SPACING = 14
SCROLL_FRAMES = LINE_SPACING // 2
BOSS_SPACING = (0x2512C, 4)
BOSS_SPACING_AT = 2
BOSS_SCROLL = (0x2596C, 6)
BOSS_SCROLL_AT = 5
BOSS_SCROLL_MASK = {0: 0xFC000000, 2: 0xFFFF0000, 3: 0xFFFF0000}
PAD = 0x8000             # file bytes before the blob: DEMO_KEY_PTR up to BLOB_ADDR
FILE_SIZE = PAD + G.AREA_SIZE   # PAD + the area: the one load's size, SEL's MOD_ZHTW_SIZE (was 0xF800)
DEMO_KEY_PTR = 0x801E8000  # the demo-key load's destination (include/game.h)
RING = 0x801EC000         # D_801EC000: the CD sector ring (8 x 0x800), below the heap
DEMO_SIZE = 0x2000        # g_LbaBinDemokey's size in DRA.BIN (SEL puts this value back)
DEMOLOC = 0x7415          # g_LbaBinDemokey's loc in DRA.BIN (src/dra/cd.c; SEL puts it back)
DEMOKEY = 0x800ACA88      # g_LbaBinDemokey's loc
HDR = os.path.join(ROOT, "mods/sotn-ultimate/include/mod_zhtw_build.h")
MON2 = os.path.join(BUS, "MONSTER2.BIN")
# the same line build_disc.sh writes before the build (unchanged: no rebuild)
EMPTY = "// Written by mods/sotn-ultimate/tools/build_zhtw.py --header (MOD_ZHTW=1: the zh-TW build)\n"


def _read(path, mode="r"):
    with open(path, mode) as f:
        return f.read()


def _write(path, data, mode="w"):
    with open(path, mode) as f:
        f.write(data)


def write_if_changed(path, text):
    if os.path.exists(path) and _read(path) == text:
        return
    _write(path, text)


def disc_file(b):
    """The file put in MONSTER2.BIN: PAD zero bytes, the blob, zero-filled, and the magic in the
    last 4 bytes (heap offset TAIL_OFF: read last, so SEL knows the whole block is in)."""
    if len(b) > BLOB_MAX:
        raise ValueError("zhtw blob %d bytes > 0x%X" % (len(b), BLOB_MAX))
    return (bytes(PAD) + b + bytes(FILE_SIZE - 4 - PAD - len(b)) +
            struct.pack("<I", MAGIC))


def is_branch_or_jump(word):
    """MIPS I branch / jump instructions (including REGIMM, the BC branches of COPz, and SPECIAL's jr / jalr)."""
    op = word >> 26
    if 1 <= op <= 7:
        return True
    if 0x10 <= op <= 0x13 and (word >> 21) & 0x1F == 8:
        return True
    return op == 0 and (word & 0x3F) in (8, 9)


def check_hook_words(word0, word1):
    """The two replaced words: the first is the function prologue (addiu sp, sp, -n), and neither
    is a branch / jump (the second one runs in the delay slot of the j at the intercept entry)."""
    if word0 >> 16 != 0x27BD:
        sys.exit("FAIL zhtw hook: %s starts with 0x%08X, not addiu sp, sp, -n"
                 % (HOOK_FUNC, word0))
    for w in (word0, word1):
        if is_branch_or_jump(w):
            sys.exit("FAIL zhtw hook: %s's first two words 0x%08X 0x%08X: a branch / jump"
                     % (HOOK_FUNC, word0, word1))


def _nm(elf, name):
    out = subprocess.run(["mipsel-linux-gnu-nm", elf], check=True,
                         capture_output=True, text=True).stdout
    for line in out.splitlines():
        p = line.split()
        if len(p) == 3 and p[2] == name:
            return int(p[0], 16)
    sys.exit("FAIL zhtw blob: %s not found in %s" % (name, elf))


def linked_dra():
    """objcopy of dra.elf: the DRA.BIN bytes before any translation is written over them."""
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "dra.bin")
        subprocess.run(["mipsel-linux-gnu-objcopy", "-O", "binary", DRA_ELF, p], check=True)
        return _read(p, "rb")


def dra_hook_info(linked):
    """(address of func_80106A28, its first instruction word, its second instruction word), read from the linked DRA bytes."""
    addr = _nm(DRA_ELF, HOOK_FUNC)
    word0, word1 = struct.unpack_from("<2I", linked, addr - DRA_BASE)
    return addr, word0, word1


STATUS_FLAGS_PROBE = "#include <game.h>\nu8* const zhtw_flags_at = &MOD_STATUS_FLAGS;\n"
_PROBE_RE = re.compile(r"^zhtw_flags_at:\s*\n\s*\.word\s+g_Status\s*\+\s*(\d+)\s*$", re.M)


def status_flags_offset(asm):
    """MOD_STATUS_FLAGS' offset in g_Status from the compiler's output for STATUS_FLAGS_PROBE
    (`.word g_Status+<n>`); ValueError when it is not there"""
    m = _PROBE_RE.search(asm)
    if not m:
        raise ValueError("no `.word g_Status+<n>` for zhtw_flags_at")
    return int(m[1])


def status_flags():
    """MOD_STATUS_FLAGS' address (g_Status.saveName[11], the dub flags ZhtwName reads): the game's
    headers compiled the way the overlays are (cpp + cc1-psx; this mod's g_Status is longer than
    retail's) for the offset, dra.elf's g_Status"""
    cpp = subprocess.run(["mipsel-linux-gnu-cpp", "-lang-c", "-Iinclude", "-Iinclude/psxsdk", "-undef",
                          "-fno-builtin", "-Dmips", "-D__GNUC__=2", "-D__OPTIMIZE__", "-D__mips__",
                          "-D__mips", "-Dpsx", "-D__psx__", "-D__psx", "-D_PSYQ", "-D__EXTENSIONS__",
                          "-D_MIPSEL", "-D_LANGUAGE_C", "-DLANGUAGE_C", "-DNO_LOGS", "-DHACKS",
                          "-DUSE_INCLUDE_ASM", "-D_internal_version_us"],
                         input=STATUS_FLAGS_PROBE, cwd=ROOT, env=dict(os.environ, VERSION="us"),
                         check=True, capture_output=True, text=True).stdout
    asm = subprocess.run([os.path.join(ROOT, "bin/cc1-psx-26"), "-G0", "-w", "-funsigned-char",
                          "-quiet", "-mcpu=3000", "-msoft-float", "-O2"], input=cpp, cwd=ROOT,
                         check=True, capture_output=True, text=True).stdout
    try:
        return _nm(DRA_ELF, "g_Status") + status_flags_offset(asm)
    except ValueError as err:
        sys.exit("FAIL zhtw blob: MOD_STATUS_FLAGS: %s" % err)


def blob_code(addr, word0, word1, sel_dialogue, narrow=()):
    """Compile zhtw_blob.c (linked at 0x801F0010); return (code bytes, ZhtwInstall address).
    sel_dialogue: SEL's g_Dialogue, which SEL's dialogue entry puts in a3. narrow: the codes the
    dialogue draws narrow (G.narrow_codes of the codebook: ZHTW_NARROW; none: 0, no code is).
    The speaker's name (ZhtwName) gets dra.elf's g_PrimBuf (ZHTW_PRIM_BUF) and the dub flags'
    address (ZHTW_STATUS_FLAGS, status_flags())."""
    if not OVERLAY_START <= sel_dialogue < OVERLAY_END:
        sys.exit("FAIL zhtw blob: SEL's g_Dialogue 0x%08X is not in the overlay area" % sel_dialogue)
    with tempfile.TemporaryDirectory() as d:
        o, e, b, ld = (os.path.join(d, n) for n in ("c.o", "c.elf", "c.bin", "c.ld"))
        open(ld, "w").write(
            "SECTIONS {\n . = 0x%08X;\n .text : { *(.entry) *(.text*) *(.rodata*)"
            " *(.data*) *(.sdata*) *(.sbss*) *(.bss*) *(COMMON) }\n"
            " /DISCARD/ : { *(.reginfo) *(.MIPS.*) *(.pdr) *(.comment) *(.gnu.*)"
            " *(.note*) }\n}\n" % CODE_ADDR)
        subprocess.run(["mipsel-linux-gnu-gcc", "-march=r3000", "-mabi=32", "-msoft-float",
                        "-mno-abicalls", "-fno-pic", "-G0", "-O2", "-ffreestanding",
                        "-fno-builtin", "-fno-tree-loop-distribute-patterns",
                        "-nostdlib", "-I", os.path.join(ROOT, "mods/sotn-ultimate/include"),
                        "-DZHTW_FUNC=0x%08X" % addr,
                        "-DZHTW_LEADS=%d" % len(LEADS),   # a code's lead bytes
                        "-DZHTW_ORIG0=0x%08X" % word0,
                        "-DZHTW_ORIG1=0x%08X" % word1,
                        "-DZHTW_SEL_DIALOGUE=0x%08X" % sel_dialogue,
                        "-DZHTW_NARROW=%s" % (",".join("0x%04X" % c for c in sorted(narrow)) or "0"),
                        "-DZHTW_PRIM_BUF=0x%08X" % _nm(DRA_ELF, "g_PrimBuf"),
                        "-DZHTW_STATUS_FLAGS=0x%08X" % status_flags(),
                        # the menu (ZhtwMenuStr): DRA's drawing and its state, the cache's place
                        "-DZHTW_MENU_DRAW_IMG=0x%08X" % _nm(DRA_ELF, "MenuDrawImg"),
                        "-DZHTW_MENU_DRAW_CHAR=0x%08X" % _nm(DRA_ELF, "MenuDrawChar"),
                        "-DZHTW_MENU_TPAGE=0x%08X" % _nm(DRA_ELF, "func_800F53D4"),
                        "-DZHTW_MENU_BATCH=0x%08X" % _nm(DRA_ELF, "D_80137614"),
                        "-DZHTW_MENU_COLOR=0x%08X" % _nm(DRA_ELF, "D_8013784C"),
                        "-DZHTW_TIMER=0x%08X" % _nm(DRA_ELF, "g_Timer"),
                        "-DZHTW_MENU_CACHE=0x%08X" % (_nm(DRA_ELF, "g_ModDub") + MENU_CACHE_OFF),
                        # the popup (ZhtwPopup): its timer and primitives
                        "-DZHTW_POPUP_TIMER=0x%08X" % (_nm(DRA_ELF, "g_unkGraphicsStruct")
                                                       + POPUP_TIMER_OFF),
                        "-c", CODE_SRC, "-o", o], check=True)
        subprocess.run(["mipsel-linux-gnu-ld", "-T", ld, "-o", e, o], check=True)
        subprocess.run(["mipsel-linux-gnu-objcopy", "-O", "binary", "-j", ".text", e, b],
                       check=True)
        code = open(b, "rb").read()
        install = _nm(e, "ZhtwInstall")
        for name, want in (("ZhtwEntry", CODE_ADDR), ("ZhtwDialogEntry", DIALOG_ENTRY),
                           ("ZhtwMenuEntry", MENU_ENTRY), ("ZhtwPass", PASS_ENTRY),
                           ("ZhtwSelDialogEntry", SEL_DIALOG_ENTRY),
                           ("ZhtwBossDialogEntry", BOSS_DIALOG_ENTRY),
                           ("ZhtwDialog3Entry", DIALOG3_ENTRY),
                           ("ZhtwNameEntry", NAME_ENTRY),
                           ("ZhtwSelNameEntry", SEL_NAME_ENTRY),
                           ("ZhtwPopupEntry", POPUP_ENTRY),
                           ("ZhtwShopCellEntry", SHOP_CELL_ENTRY)):
            if _nm(e, name) != want:
                sys.exit("FAIL zhtw blob: %s at 0x%08X, not 0x%08X" % (name, _nm(e, name), want))
    code += b"\0" * (-len(code) % 4)
    if len(code) > CODE_MAX:
        sys.exit("FAIL zhtw blob: code %d bytes > %d" % (len(code), CODE_MAX))
    return code, install


def name_table(names, codes):
    """The speakers' name table ZhtwName reads (zhtw_blob.c): names {English: Chinese}, codes the codebook;
    per name its key (G.name_key, u16) and its count n (u8), then its n codes (2 bytes each, lead
    first); a key 0 ends it. ValueError: a character with no code, two names with one key, a key 0,
    a name longer than G.NAME_MAX."""
    out, keys = bytearray(), {}
    for en, zh in sorted(names.items()):
        k = G.name_key(en)
        if k == 0 or k in keys:
            raise ValueError("speaker name %s: key 0x%04X %s" % (
                en, k, "is 0" if k == 0 else "is %s's too" % keys[k]))
        keys[k] = en
        if len(zh) > G.NAME_MAX:
            raise ValueError("speaker name %s: %s, %d characters > %d" % (en, zh, len(zh), G.NAME_MAX))
        missing = [c for c in zh if c not in codes]
        if missing:
            raise ValueError("speaker name %s: %s not in the codebook" % (en, "".join(missing)))
        out += struct.pack("<HB", k, len(zh)) + b"".join(codes[c].to_bytes(2, "big") for c in zh)
    return bytes(out + b"\0\0")


def blob(chars, total_codes, code, install_addr=0, names=b"\0\0"):
    """This page's characters (codes are assigned by assign_codes in Unicode order), the number of
    assigned codes, and the code; names: the name table (name_table; default an empty one), right after
    the cells (the end value's cell)."""
    if len(code) > CODE_MAX:
        sys.exit("FAIL zhtw blob: code %d bytes > %d" % (len(code), CODE_MAX))
    try:
        codes = G.assign_codes(sorted(set(chars)))
    except ValueError as err:
        sys.exit("FAIL zhtw blob: %s" % err)
    page = sorted(codes, key=codes.get)
    if total_codes <= 0 or total_codes < len(page):
        sys.exit("FAIL zhtw blob: total codes %d < the page's %d characters"
                 % (total_codes, len(page)))
    end = max(G.assign_codes(range(total_codes)).values()) + 1
    # one cell per slot up to the end value's: a reserved code's, and an assigned code with no
    # character on this page, stay all 0 (the runtime hands those to the original function)
    slots = G.code_slot(end - 1) + 1
    size = GLYPH_OFF + slots * G.CELL_BYTES + len(names)
    if size > BLOB_MAX:
        sys.exit("FAIL zhtw blob: %d bytes > %d" % (size, BLOB_MAX))
    font = G.load_bdf(BDF)
    cells = bytearray(slots * G.CELL_BYTES)
    for ch in page:
        rows = font.get(ord(ch))
        if rows is None:
            sys.exit("FAIL zhtw blob: glyph missing: %s U+%04X" % (ch, ord(ch)))
        try:
            G.validate_glyph(rows)
        except ValueError as err:
            sys.exit("FAIL zhtw blob: %s: %s U+%04X" % (err, ch, ord(ch)))
        at = G.code_slot(codes[ch]) * G.CELL_BYTES
        cells[at:at + G.CELL_BYTES] = G.pack(rows)
    out = bytearray(struct.pack("<IHHHHI", MAGIC, len(page), 0, end, GLYPH_OFF, install_addr))
    out += code + b"\0" * (CODE_MAX - len(code))
    out += cells + names
    assert len(out) == size
    return bytes(out)


# ---------------------------------------------------------------- the translations
# The families written into the disc: the A family, the BIOS-font text whose
# drawing goes through func_80106A28 (kinds 0, 1, 3) and reads a two-byte code as one character.
# family -> its width rule (check_row)
FAMILIES = {
    "A1": "desc",       # equipment / accessory descriptions (menu.c ShowText; the shop, e_shop.c)
    "A2": "relic",      # relic names (relic menu, 0x3C-byte line; the stages' "Obtained") / descriptions
    "A3": "menu",       # spell names (copied in byte pairs, menu.c:2706) / descriptions
    "A4": "menu",       # the System screen's info bar (menu.c:4081)
    "A5": "menu",       # memory card messages (62DEC.c, func_800F9D88)
    "A6": "bestiary",   # the Librarian's enemy list descriptions (e_shop.c:5051, size 0x6E, @ a line)
    "A7": "shop",       # the shop's document descriptions (e_shop.c:3194, size 0x7E)
    "A8": "obtained",   # every stage's "Obtained " before the relic name (BlitChar, stride 0xC0)
    "A9": "msgbox",     # the stages' message boxes (EntityMessageBox: width, height, BlitChar)
    "A10": "menu",      # SEL's messages (func_801B2108, kind 3, 0x90-byte line)
    # the B families of 8x8 names and labels ; their drawing takes the codes in
    # DRA, SEL and the shop (MOD_ZHTW's branches). rule_of: an r string of BIOS_R_RULE's files and B11's composed descriptions (kind v) take a 12x12 rule instead
    "B3": "8x8",        # DRA's menu labels (g_MenuStr, the spells' combos: MenuDrawStr)
    "B4": "8x8",        # equipment / accessory names (MenuDrawStr, the shop, "Obtained")
    "B5": "8x8",        # enemy names (the bestiary, MenuDrawStr)
    "B7": "8x8",        # SEL's area names (DrawImages8x8)
    "B8": "8x8",        # the Librarian's shop labels (e_shop.c: func_us_801B1064 / func_us_801B0FBC)
    "B10": "8x8",       # the Ultimate menus (SEL's select panels, charmenu, sysopt, one DRA label)
    "B11": "8x8",       # SEL's copies into DRA (mod_dub_text.h): CHECK_ONLY
}
# families not written, and why (A13: its input reads one byte per character)
NOT_WRITTEN = {
    "A12": "the prologue scroll: prologue_scroll.py compiles its Chinese into ST0 (mod_prologue_scroll.h);"
           " its characters take codes here (CODED)",
    "A13": "the credits: the preload loop (sel/cutscene.c:622-660) reads one byte per character",
    "B2": "the speakers' names: the blob's name table draws them (ZhtwName)",
}
# families whose rows are encoded and checked (their characters in the codebook) but not written in
# place: B11 is a source header's text that SEL copies into DRA when a game starts; its translation
# goes into SEL's mod_dub_text_zhtw.h (header(): sel_menu_text), each string whole
CHECK_ONLY = {"B11": "SEL copies it into DRA when a game starts: mod_dub_text_zhtw.h (build_zhtw.py"
                     " --header)"}
# rows of a written family that cannot be written, and why
NOT_WRITTEN_IDS = {
    "B10.sel.2C048_mod_player_select_0072":
        "the sound mode's title: ModGothic draws a-z as 16x16 pictures (2C048_mod_sound_menu.h)",
}
# r strings of an 8x8 family drawn by a 12x12 BIOS-font path: charmenu's (ShowText, func_800F99B8:
# the info line, the commands' names) -> that path's width rule
BIOS_R_RULE = {"build/us/mod/charmenu/charmenu.bin": "menu"}
# the files whose copies in ARC_F2.BIN go on the disc (build_sysopt.sh, build_charmenu.sh append them
# after --apply's first run; make disk takes ARC_F2.BIN): their rows are written into the copy, found
# by the .bin's bytes (exactly once in ARC_F2.BIN, else FAIL)
ARC_REL = "build/us/ARC_F2.BIN"
ARC_MEMBERS = ("build/us/mod/sysopt/sysopt.bin", "build/us/mod/charmenu/charmenu.bin")
# an 8x8 string's end mark (kind s: FF 00), any other's (0)
END_MARK = {"s": b"\xFF\x00"}
# the files with a symbol table (slack: no symbol may sit in the padding) -> (ELF, its file's base
# address; None: the .text VMA, 4-byte aligned)
SYMBOL_ELFS = {
    "build/us/dra.elf": ("build/us/dra.elf", 0x800A0000),
    "build/us/LIB.BIN": ("build/us/stlib.elf", 0x80180000),
    "build/us/SEL.BIN": ("build/us/stsel.elf", 0x80180000),
    "build/us/mod/sysopt/sysopt.bin": ("build/us/mod/sysopt/sysopt.elf", None),
    "build/us/mod/charmenu/charmenu.bin": ("build/us/mod/charmenu/charmenu.elf", None),
}
# ASCII characters a family's drawing reads as a raw byte (the shop routine's @ is a line break);
# any other ASCII symbol or digit is written as its full-width Shift-JIS pair (G.encode)
RAW_ASCII = {"A6": "@", "A7": "@"}
RELIC_NAME_MAX = 0x3C - 6   # the relic menu draws a name on a 0x3C-byte line (menu.c:2646, arg2)
BESTIARY_SIZE = 0x6E        # e_shop.c:5051: func_us_801B0C40(..., 0x6E)
OBTAINED_STRIDE = 0xC0      # e_collect.h:1320: BlitChar(msg, &msgLen, chPix, 0xC0)
GLYPH_BYTES = 6             # a character's 12 dots: 6 bytes from its position
FIRST_CUSTOM = 0x8540       # any custom code: two bytes
QUOTE = b"\x81\x68"         # the drawing routines skip the 2 bytes after it (the original's pairs)
STRINGS = os.path.join(ROOT, "mods/sotn-ultimate/zhtw/strings")
# translations longer than their original's bytes, kept in the original until they are shortened
# (id<TAB>note): only such rows may be listed, so a listed row that fits now fails the build
TOO_LONG = os.path.join(ROOT, "mods/sotn-ultimate/zhtw/too_long.tsv")
SOURCE_HASHES = str(T.SOURCE_HASHES)       # id -> hash of the original (zhtw_text.py)
# simplified (14) and Japanese (7) forms Big5 / cp950 encode, so is_tw_char lets them through
# (党 is in both lists). 鎮 and 郎 are not listed: they are the
# Taiwan standard forms (the Japanese-only forms 鎭 / 郞 are outside Big5 and fail is_tw_char already).
NOT_TW_IN_BIG5 = frozenset("万与优价党据构气异确离种网适" "体証触伝党弁豊")
MENU_TEXT = os.path.join(BUS, "menu_text.json")   # gen_menu_text.py: the DRA strings SEL edits
# SEL's tables of those strings, each whole in its translation (sel_menu_text):
# 2C048_mod_player_select.h includes it instead of gen_menu_text.py's mod_dub_text.h when MOD_ZHTW
# rows of other families that may take the slack too (B families' rule): SEL's save label "Maria"
# (2C048.c func_801ACFBC, kind 3 through func_801B2108: drawn on the file select only, never in a
# save; its literal's 2 padding bytes take 瑪莉亞's 6 bytes and end)
SLACK_ROWS = {"A10.sel.2C048_0220"}
SEL_MENU_ZHTW = os.path.join(ROOT, "src/st/sel/mod_dub_text_zhtw.h")
# the translation's credit in the staff roll: zh_title_cover.py's line
# (CREDIT_TEXT) in lines (three, the
# line without the game's name), before the copyright line (the
# line with CREDITS_BEFORE). Only added: the retail roll, cutscene_credits (A13, not written), keeps
# every byte and line; cutscene.c reads SEL_CREDITS_ZHTW's g_ModZhtwCredits when it gets to that
# line's opener (MOD_ZHTW_CREDITS_AT) and goes on right after that opener when it is through
SEL_CREDITS_ZHTW = os.path.join(ROOT, "src/st/sel/mod_credits_zhtw.h")
CREDITS_YAML = os.path.join(ROOT, "assets/st/sel/credits.yaml")
CREDITS_ADDED = ("真說繁中化烈傳_TW:", "Ming Liu", "_V1.0_2027")
CREDITS_BEFORE = b" KONAMI"
# the roll's ops (tools/sotn-assets credits handler; sel/cutscene.c func_801B79D4): an opener ends
# a line and starts the next one at its x (4-dot units), with its kind's gap (ENTRY 6 dots, SECTION 12)
CREDITS_OPS = {"END_CREDITS": 0, "CREDITS_SUBTEXT": 1, "CREDITS_ENTRY": 2, "CREDITS_SECTION": 3}
SEL_BASE = 0x80180000                              # SEL.BIN's address (stsel.elf)
APPLIED = os.path.join(ROOT, X.ZHTW_APPLIED)
EDITS = os.path.join(BUS, "zhtw_edits.json")      # the overlay ranges written (check_stage_data.py)
DRA_REL = "build/us/dra.elf"                       # the extraction's name for DRA's bytes
MENU_TABLES = ("g_EquipDefs", "g_AccessoryDefs", "g_EnemyDefs", "g_RelicDefs", "g_MenuStr")

# The cutscene dialogue written in place of its original run (a box's text, zhtw_extract's kind c),
# and the one dub written: the Dub row's PSP and JP scripts keep every byte of the original. B9: the
# Librarian's (LIB's dialogue draw calls the block already)
DIALOGUE = {"B1": "us", "B9": "us"}
# families not written here whose characters take codes all the same: A12, the
# prologue scroll, whose Chinese prologue_scroll.py (MOD_ZHTW=1) compiles into ST0 in this codebook's codes
CODED = ("A12",)
WRITTEN = tuple(FAMILIES) + tuple(DIALOGUE) + CODED   # every family whose file read_strings reads for the build
LEADS = G.LEADS   # a custom code's lead byte (G.assign_codes: from the capacity); a trail byte is 0x40-0xFC
# A box's line, in the units of nextCharX (4 dots): the sprite is 0xC0 dots wide (cutscene_unk4.h),
# a line starts at CUTSCENE_UNK1_NEXT_X 2 (cutscene_unk1.h, relative to nextLineX), and goes back to
# it at LINE_BREAK and at SET_PORTRAIT (CutsceneUnk1, no3/cutscene.c:313-317, :415).
LINE_UNITS = 48
LINE_X0 = 2
# the two line checks (the narrow punctuation): (a) a line's Chinese
# characters at most G.ZH_COLS columns (2 + 23 x 2 = 48: 15 characters, a narrow one 1 column; the
# box's Chinese layout, the text from x 56, the same number psp_script uses);
# (b) with the padding, a line no wider than LINE_UNITS or the original's own line, whichever is wider
# (pad_dialogue's limits)
ZH_UNITS = 3       # a Chinese character: 12 dots (the stage adds 2 after the call, the blob's entry 1)
NARROW_UNITS = 2   # one of G.NARROW: 8 dots (the blob's entry adds nothing; zhtw_blob.c DialogDraw)
SPACE_UNITS = 2    # a space: nothing drawn, nextCharX += 2 (no3/cutscene.c:709-711)
EN_UNITS = 2       # an English 8x8 character: MoveImage, then nextCharX += 2 (no3/cutscene.c:806-807)
# ops after which the walk of a script (plan_dialogue, in byte order) starts a line: LINE_BREAK and
# SET_PORTRAIT reset X; after END_CUTSCENE the next script starts (SetCutsceneScript: CutsceneUnk1),
# after a jump or a switch the bytes are a jump target, taken as a line's start (no flow followed)
LINE_STARTS = frozenset({"LINE_BREAK", "SET_PORTRAIT", "END_CUTSCENE", "SCRIPT_UNKNOWN_15",
                         "SCRIPT_SWITCH"})
# the op bytes after which nothing more is drawn on a line: LINE_STARTS, and the ops that clear or
# hide the box (HIDE_DIALOG, NEXT_DIALOG, CLOSE_DIALOG). A run followed by another op (SET_FLAG,
# PLAY_SOUND, ...) leaves its last line open: the next run goes on in it.
LINE_ENDS = frozenset(code for name, (code, _) in X.P.OPS.items()
                      if name in LINE_STARTS | {"HIDE_DIALOG", "NEXT_DIALOG", "CLOSE_DIALOG"})
# op -> its bytes with the arguments (psp_script's table; SCRIPT_SWITCH's size varies: never in a box)
OP_SIZE = {code: 1 + sum(params) for code, params in X.P.OPS.values() if params is not None}
# the most a dialogue run's frames may differ from the original's (pad_dialogue's frames; only where
# its spaces cannot all be typed at the speed of the bytes they stand for): 10 frames, 1/6 s. In
# the emulator (105 boxes) every box's time was this count within 2 frames; the boxes
# that stood out there were 27 frames short (TOP) and 13 + 7 over (the ending), by spaces typed at
# another speed.
DIALOGUE_FRAMES_MAX = 10
# MAR's skip path takes the byte after every text byte with it (mar/cutscene.c:386-389): there each
# text piece between two ops keeps the original's own length, so a skip reads the same bytes
PER_PIECE = frozenset({"build/us/MAR.BIN"})


def fail(msg):
    sys.exit("FAIL zhtw strings: %s" % msg)


def read_strings(path=None, families=FAMILIES):
    """{id: translation} of the families' files (<family>.tsv: id<TAB>zh; # lines, blank lines
    and an id<TAB>zh header skipped; an empty translation = not translated). A family's file
    missing, a line in another shape, an id of another family, an id given twice: FAIL naming it."""
    out, where = {}, {}
    for fam in families:
        p = os.path.join(path or STRINGS, fam + ".tsv")
        if not os.path.exists(p):
            fail("%s missing (every family of FAMILIES has a file; an empty one means nothing"
                 " translated)" % p)
        with open(p, encoding="utf-8-sig") as f:
            for n, line in enumerate(f, 1):
                line = line.rstrip("\r\n")
                if not line.strip() or line.startswith("#") or line == "id\tzh":
                    continue
                at = "%s:%d" % (os.path.basename(p), n)
                parts = line.split("\t")
                if len(parts) != 2:
                    fail("%s: want id<TAB>zh" % at)
                i, zh = parts
                if not i.startswith(fam + "."):
                    fail("%s: %s is not a %s id" % (at, i, fam))
                if i in out:
                    fail("%s: %s already at %s" % (at, i, where[i]))
                if zh:
                    out[i], where[i] = zh, at
    return out


def read_jp(path=None):
    """G.read_jp of STRINGS' JP file (path: another), a bad file a FAIL naming the line"""
    try:
        return G.read_jp(path or os.path.join(STRINGS, G.JP_FILE))
    except ValueError as err:
        fail(str(err))


def read_psp(path=None):
    """G.read_psp of STRINGS' PSP file (path: another), a bad file a FAIL naming the line: the PSP
    dub's Chinese, which psp_script.py writes into its PSP copies (its characters take codes, as JP's)"""
    try:
        return G.read_psp(path or os.path.join(STRINGS, G.PSP_FILE))
    except ValueError as err:
        fail(str(err))


def read_too_long(path=None):
    """{id: note} of TOO_LONG (# lines, blank lines and an id<TAB>note header skipped); no file: {}"""
    out, path = {}, path or TOO_LONG
    if not os.path.exists(path):
        return out
    with open(path, encoding="utf-8-sig") as f:
        for n, line in enumerate(f, 1):
            line = line.rstrip("\r\n")
            if not line.strip() or line.startswith("#") or line == "id\tnote":
                continue
            parts = line.split("\t")
            if len(parts) != 2 or not parts[1].strip():
                fail("%s:%d: want id<TAB>note" % (os.path.basename(path), n))
            if parts[0] in out:
                fail("%s:%d: %s listed twice" % (os.path.basename(path), n, parts[0]))
            out[parts[0]] = parts[1]
    return out


def units(text):
    """A translation -> [("esc", bytes) | ("ch", character)]; ValueError on a stray brace."""
    out, pos = [], 0
    for m in X.ESC_RE.finditer(text):
        if m.start() != pos:
            break
        pos = m.end()
        out.append(("esc", bytes.fromhex(m.group(1))) if m.group(1) else ("ch", m.group(2)))
    if pos != len(text):
        raise ValueError("bad {..} escape at %d" % pos)
    return out


def text_chars(text):
    """The characters that need a glyph: the non-ASCII ones outside the {..} escapes."""
    return [v for k, v in units(text) if k == "ch" and ord(v) > 0x7F]


def encode_text(text, codes, raw=""):
    """A translation -> game bytes (no terminating 0): an escape is its bytes, a character of raw
    its own byte, anything else G.encode's (letters and spaces as they are, other ASCII as full-width
    pairs, a translated character as its code)."""
    out = bytearray()
    for k, v in units(text):
        if k == "esc":
            out += v
        elif v in raw:
            out.append(ord(v))
        else:
            out += G.encode(v, codes)
    return bytes(out)


# ---------------------------------------------------------------- the 8x8 strings
_S_ROOT = ROOT          # the 8x8 cell table's source (tools/sotn_str) in this repo, read once


def rule_of(fam, kind, rel):
    """the width rule of a row: FAMILIES', but an 8x8 family's r string of a BIOS_R_RULE file that
    file's, and its composed descriptions (kind v, B11) A1's ("desc")"""
    rule = FAMILIES[fam]
    if rule != "8x8":
        return rule
    if kind == "v":
        return "desc"
    if kind == "r":
        return BIOS_R_RULE.get(rel, "8x8")
    return "8x8"


def encode_8x8(text, codes, kind):
    """An 8x8 string's translation -> its bytes (no end mark): an escape its bytes, a character its
    code, ASCII its 8x8 cell (kind s, zhtw_extract.S_CELL) or its own byte (kind r). ValueError: an
    ASCII character with no cell, a character with no code."""
    X.init_s(X.Path(_S_ROOT))
    out = bytearray()
    for k, v in units(text):
        if k == "esc":
            out += v
        elif ord(v) <= 0x7F:
            if kind != "s":
                out.append(ord(v))
            elif v in X.S_CELL:
                out.append(X.S_CELL[v])
            else:
                raise ValueError("no 8x8 cell for %r" % v)
        elif v in codes:
            out += codes[v].to_bytes(2, "big")
        else:
            raise ValueError("cannot encode %r (U+%04X)" % (v, ord(v)))
    return bytes(out)


def dots_8x8(us, kind):
    """An 8x8 string's width in dots: a character 12, an ASCII cell 8; an escape's bytes 8 each but an
    FF pair (kind s: a mark drawn over the cell before) and a control byte below 0x20 (kind r) 0"""
    w = 0
    for k, v in us:
        if k == "ch":
            w += 12 if ord(v) > 0x7F else 8
            continue
        i = 0
        while i < len(v):
            if kind == "s" and v[i] == 0xFF:
                i += 2
                continue
            w += 0 if kind != "s" and v[i] < 0x20 else 8
            i += 1
    return w


def code_range_cells(data, kind):
    """the offsets of the bytes in LEADS an 8x8 string's original has as cells (LEADS: a code's lead
    byte), walked as the drawing does (kind s: an FF pair one unit)"""
    out, i = [], 0
    while i < len(data):
        if kind == "s" and data[i] == 0xFF:
            i += 2
            continue
        if data[i] in LEADS:
            out.append(i)
        i += 1
    return out


_PUNCT_ASCII = {v: k for k, v in G._ASCII_PUNCT.items() if v}


def width_text(us):
    """units -> the text G.line_width measures: a full-width form of ASCII (or a pair G.encode
    writes for an ASCII symbol) as that ASCII (estimated 4, as the old item_desc.tsv's ASCII was),
    the full-width space as a space, another pair as a character with no code (6), any other
    escape (control codes, size bytes) as nothing."""
    s = []
    for k, v in us:
        if k == "ch":
            s.append(v)
        elif len(v) == 2 and v[0] >= 0x81:
            if v == b"\x81\x40":
                s.append(" ")
            elif v in _PUNCT_ASCII:
                s.append(_PUNCT_ASCII[v])
            else:
                try:
                    u = ord(v.decode("shift_jis"))
                except UnicodeDecodeError:
                    u = 0
                s.append(chr(u - 0xFEE0) if 0xFF01 <= u <= 0xFF5E else "￿")
    return "".join(s)


def split_units(us, sep):
    """units split at a separator unit (kept out of the parts)"""
    parts = [[]]
    for u in us:
        if u == sep:
            parts.append([])
        else:
            parts[-1].append(u)
    return parts


def sel_rewritten(linked, nm=None):
    """DRA offsets of the strings SEL rewrites when a game starts (gen_menu_text.py: its fixed
    edits, made by byte position, and the Dub row's strings, written over DRA's): their text is
    SEL's (the B11 rows), a translation there would be cut by the edit. From build/us/menu_text.json
    and the linked DRA's table pointers."""
    if not os.path.exists(MENU_TEXT):
        fail("%s missing: run build_disc.sh (gen_menu_text.py)" % MENU_TEXT)
    data = json.loads(_read(MENU_TEXT))
    nm = nm or _nm
    tables = [nm(DRA_ELF, s) for s in MENU_TABLES]
    out = set()
    for kind in ("fixed", "dub"):
        for table, off, _ in data[kind]:
            ptr = struct.unpack_from("<I", linked, tables[table] + off - DRA_BASE)[0]
            out.add(ptr - DRA_BASE)
    return out


class Plan:
    """What --apply writes: per file (DRA_REL for DRA.BIN), [(offset, original bytes, new bytes
    padded with 0 to the original's length, id)]; the characters, their codes; the ids left out."""

    def __init__(self):
        self.patches = {}
        self.chars = []
        self.codes = {}
        self.excluded = []      # (id, why) of translated rows not written
        self.families = {}      # family -> rows written
        self.hooks = {}         # file -> [(offset, original word, patched word, "hook.<name>")]
        self.data = {}          # file -> [(offset, original bytes, new bytes, "ink.<name>")] (sel_ink)
        self.midline = []       # ids of dialogue rows whose padding still sits inside a line
        self.frames = {}        # dialogue id -> its run's frames minus the original's (not 0)
        self.scripts = {}       # file -> offsets of the scripts (sections) dialogue is written into

    def count(self, files=None):
        return sum(len(v) for k, v in self.patches.items() if files is None or k in files)


def b11_room(rid):
    """the bytes a B11 row's translation may take (no end mark): a fixed string is
    stored whole in g_ModDub.fixedText, so no bound of its English (its table's u8 count: 253, and
    the header's total, SEL's STATIC_ASSERT); a Dub-row string (dub_NN) is written over DRA's retail
    PS1 string every frame: that string's bytes (gen_menu_text.DUB's PS1 text) without its end"""
    m = re.match(r"B11\.mod_dub_text\.dub_(\d+)\b", rid)
    if not m:
        return 253
    import gen_menu_text as M
    _, _, _, ps1, _, kind = M.DUB[int(m.group(1))]
    return len(M.s_bytes(ps1)) - 2 if kind == "s" else len(M.c_bytes(ps1)) - 1


def dub_us_id(table, idx, field):
    """the .us row (the PS1 dub's translation) of a gen_menu_text.DUB entry's DRA string"""
    fmt = {0: "B4.dra.equip_%03X_name", 1: "B4.dra.acc_%03X_name", 2: "B5.dra.enemy_%03X",
           4: "B3.dra.menustr_%03X"}.get(table, "A2.dra.relic_%03X_" + ("desc" if field else "name"))
    return fmt % idx + ".us"


def sel_menu_text(codes, strings):
    """SEL_MENU_ZHTW's text and its two byte arrays (fixed, Dub row):
    gen_menu_text.zhtw_rows over FIXED's B11 rows (B11.mod_dub_text.fixed_NN), FIXED_ZHTW's (
    B11.mod_dub_text.fixed_zh_NN: names) and DUB's (PS1: the DRA string's .us row, dub_us_id; PSP:
    B11.mod_dub_text.dub_NN.psp), in codes; an _S name (FIXED's and FIXED_ZHTW's names, DUB's kind s)
    the 8x8 encoding and FF 00, a description or a relic's name (a C string)
    encode_text's and 0. A row with no translation: its English (a Dub-row string: both versions
    English unless both are translated). ValueError (naming the row): a character with no code, a
    string too long for its place."""
    import gen_menu_text as M

    def enc(rid, zh, name):
        try:
            return (encode_8x8(zh, codes, "s") + END_MARK["s"]) if name else encode_text(zh, codes) + b"\0"
        except ValueError as err:
            raise ValueError("%s: %s" % (rid, err))
    fixed = []
    for n, (_, _, _, change) in enumerate(M.FIXED):
        rid = "B11.mod_dub_text.fixed_%02d" % n
        fixed.append(enc(rid, strings[rid], isinstance(change, str)) if rid in strings else None)
    dub = []
    for n, (table, idx, field, _, _, kind) in enumerate(M.DUB):
        ids = (dub_us_id(table, idx, field), "B11.mod_dub_text.dub_%02d.psp" % n)
        dub.append(tuple(enc(i, strings[i], kind == "s") for i in ids)
                   if all(i in strings for i in ids) else None)
    zh = []
    for n in range(len(M.FIXED_ZHTW)):
        rid = "B11.mod_dub_text.fixed_zh_%02d" % n
        zh.append(enc(rid, strings[rid], True) if rid in strings else None)
    rows = M.zhtw_rows(fixed, dub, zh)
    return M.render(*rows, head=M.ZHTW_HEAD), rows[1], rows[3]


def credits_retail(path=None):
    """the staff roll's bytes (SEL's cutscene_credits, gen/credits.h) from assets/st/sel/credits.yaml:
    an op its byte and (END_CREDITS none) its argument's, TEXT its ASCII, BYTE the byte"""
    out = bytearray()
    with open(path or CREDITS_YAML, encoding="utf-8") as f:
        text = f.read()
    for n, line in enumerate(text.splitlines(), 1):
        m = re.match(r"\s*- \[(\w+)(?:, (.+))?\]\s*$", line)
        if not m:
            continue
        op, arg = m.groups()
        if op == "TEXT":
            out += json.loads(arg).encode("ascii")
        elif op == "BYTE":
            out.append(int(arg, 0))
        elif op in CREDITS_OPS:
            out.append(CREDITS_OPS[op])
            if op != "END_CREDITS":
                out.append(int(arg, 0))
        else:
            raise ValueError("credits.yaml line %d: unknown op %s" % (n, op))
    return bytes(out)


def credits_lines(data):
    """the roll's lines as func_801B79D4 reads them, up to END_CREDITS: [(opener's offset, op, x,
    text bytes)]; a byte from 0x80 up starts a 2-byte code"""
    lines, i = [], 0
    while data[i]:
        if data[i] < 4:
            lines.append([i, data[i], data[i + 1], b""])
            i += 2
        else:
            n = 2 if data[i] & 0x80 else 1
            lines[-1][3] += data[i:i + n]
            i += n
    return [tuple(r) for r in lines]


def credits_cells(text):
    """a line's 12-dot cells: each 2-byte code and each byte (a space too)"""
    n = i = 0
    while i < len(text):
        i += 2 if text[i] & 0x80 else 1
        n += 1
    return n


def credits_x(cells):
    """a line's x as the retail roll centres its names (ROBERT BELGRADE, 15 cells: 16; KIMBERLY
    FORSYTHE, 17: 13; MICHAEL G., 10: 24; JEFF MANNING, 12: 21): 39 - ceil(3 * cells / 2)"""
    return 39 - (3 * cells + 1) // 2


def credits_insert(retail, codes, lines=CREDITS_ADDED):
    """-> (at, tail). at: retail's offset of the opener of the line with CREDITS_BEFORE. tail: the
    lines in codes (encode_text), the first opened as that line is, the others CREDITS_ENTRY, each
    at credits_x; then the openers of the empty lines before that line and its own opener (the gap
    the retail roll leaves before it: the same gap before and after the added lines). ValueError:
    no such line (or more than one), a character with no code, a line longer than the longest
    retail one"""
    rows = credits_lines(retail)
    k = [n for n, r in enumerate(rows) if CREDITS_BEFORE in r[3]]
    if len(k) != 1:
        raise ValueError("%d lines of the roll have %r" % (len(k), CREDITS_BEFORE))
    k = k[0]
    at, op = rows[k][0], rows[k][1]
    g = k
    while g > 0 and not rows[g - 1][3]:
        g -= 1
    longest = max(credits_cells(r[3]) for r in rows)
    tail = bytearray()
    for n, line in enumerate(lines):
        text = encode_text(line, codes)
        cells = credits_cells(text)
        if cells > longest or min(text) < 0x20:
            raise ValueError("%r: %d cells (the longest retail line: %d)" % (line, cells, longest))
        tail += bytes((op if n == 0 else CREDITS_OPS["CREDITS_ENTRY"], credits_x(cells))) + text
    return at, bytes(tail + retail[rows[g][0]:at + 2])


def credits_header(codes, retail=None):
    """SEL_CREDITS_ZHTW's text: MOD_ZHTW_CREDITS_AT and g_ModZhtwCredits (credits_insert)"""
    at, tail = credits_insert(credits_retail() if retail is None else retail, codes)
    rows = ["    " + ", ".join("0x%02X" % b for b in tail[i:i + 12]) + "," for i in range(0, len(tail), 12)]
    return ("// Written by mods/sotn-ultimate/tools/build_zhtw.py --header (MOD_ZHTW=1), do not edit\n"
            "// the staff roll's added lines (CREDITS_ADDED) in the codebook's codes, then the openers\n"
            "// up to the copyright line's: cutscene.c reads them when it gets to that opener\n"
            "#define MOD_ZHTW_CREDITS_AT 0x%X // the copyright line's opener in cutscene_credits\n"
            "static const u8 g_ModZhtwCredits[] __attribute__((section(\".rodata\"))) = {\n%s\n};\n"
            % (at, "\n".join(rows)))


def check_row(fam, rid, kind, old, us, new, codes, font, rule=None, room=None, width=0):
    """Every check of one row (FAIL naming the id): bytes, control codes, the family's width. rule:
    rule_of's (default FAMILIES'); room: the bytes it may take (default the original's; with the
    padding after its end mark, slack); width: all.tsv's (an 8x8 row's field, in 8-dot cells)."""
    rule = rule or FAMILIES[fam]
    X.init_s(X.Path(_S_ROOT))
    o = units({"m": X.esc_msg, "s": X.esc_s}.get(kind, X.esc_raw)(old))
    if room is None or room == len(old):
        if len(new) > len(old):
            fail("%s: translation %d bytes > the original's %d" % (rid, len(new), len(old)))
    elif len(new) > room:
        fail("%s: translation %d bytes > the original's %d and its padding %d"
             % (rid, len(new), len(old), room - len(old)))
    if kind != "s" and b"\0" in new:
        fail("%s: a 0 byte inside the translation" % rid)
    ctrl = lambda u: [v.hex().upper() for k, v in u if k == "esc" and T.is_control("{%s}" % v.hex())]
    if ctrl(o) != ctrl(us):
        fail("%s: control codes %s, the original has %s" % (rid, " ".join(ctrl(us)) or "-",
                                                            " ".join(ctrl(o)) or "-"))
    raw = RAW_ASCII.get(fam, "")
    marks = lambda u: [v for k, v in u if k == "ch" and v in raw]
    if marks(o) != marks(us):
        fail("%s: %d line marks (%s), the original has %d" % (rid, len(marks(us)), raw, len(marks(o))))
    # a message box may be narrower than the original (EntityMessageBox centres
    # the box on its position and draws the text from its left edge: a box as wide as its text
    # centres the text), never wider, the height kept
    if kind == "m" and (new[0] > old[0] or new[1] != old[1]):
        fail("%s: the message box size bytes %s, the original's %s (the width may only shrink, the"
             " height stays)" % (rid, new[:2].hex(), old[:2].hex()))
    if rule == "8x8":
        check_8x8(rid, kind, old, o, us, new, codes, width)
        return
    i = 0
    while i < len(new):                       # walk the bytes as the drawing routines do
        c = new[i]
        if kind == "m" and i < 2:
            i += 1
            continue
        if c < 0x20 or ("a" <= chr(c) <= "z") or ("A" <= chr(c) <= "Z") or c == 0x20 or chr(c) in raw:
            i += 1
            continue
        if new[i:i + 2] == QUOTE and new[i + 2:i + 4] != QUOTE:
            fail("%s: a closing quote pair must follow each %s (the routines skip it)" % (rid, QUOTE.hex()))
        i += 4 if new[i:i + 2] == QUOTE else 2
    text = width_text(us)
    if rule == "relic" and rid.endswith("_name"):
        w = G.line_width(text, codes, font)
        if w > RELIC_NAME_MAX:
            fail("%s: width %d > %d (the relic menu's line)" % (rid, w, RELIC_NAME_MAX))
        return
    if rule in ("menu", "desc", "relic"):
        w = G.line_width(text, codes, font)
        if w > G.LINE_MAX:
            fail("%s: width %d > %d" % (rid, w, G.LINE_MAX))
    if rule in ("desc", "relic", "shop"):
        w = G.shop_width(text, codes, font)
        if w >= G.SHOP_MAX:
            fail("%s: width %d before the last character, the shop's line stops at %d"
                 % (rid, w, G.SHOP_MAX))
    if rule == "bestiary":
        # the routine breaks the line once pos >= 0x69 after a character (e_shop.c:993-996): on a
        # line that an @ ends, that would happen after its last character too and the @ add a
        # second, empty line (e_shop.c:1000-1011), so such a line is measured whole
        lines = split_units(us, ("ch", "@"))
        for n, line in enumerate(lines):
            last = n == len(lines) - 1
            w = (G.shop_width if last else G.line_width)(width_text(line), codes, font)
            if w >= BESTIARY_SIZE - 5:
                fail("%s: a line %d wide %s, the enemy list's line stops at %d"
                     % (rid, w, "before its last character" if last else "before its @",
                        BESTIARY_SIZE - 5))
    if rule == "msgbox":
        room = new[0] // 2 - GLYPH_BYTES      # the translation's own box width
        for line in split_units(us[2:], ("esc", b"\x01")):
            w = G.shop_width(width_text(line), codes, font)
            if w > room:
                fail("%s: a line %d wide before its last character, the box (%d dots) holds %d"
                     % (rid, w, new[0], room))


def check_8x8(rid, kind, old, o, us, new, codes, width):
    """An 8x8 row's own checks (check_row): (rule one) walked as the drawing
    does, every byte in LEADS is a code of the codebook (none of the original's graphic cells in that
    range is left: the drawing would read it as a code) and no end mark sits inside; an original with
    such cells is not written as itself; the width within all.tsv's field (width x 8 dots) or, with
    none, the original's own dots"""
    valid, i = set(codes.values()), 0
    while i < len(new):
        c = new[i]
        if kind == "s" and c == 0xFF:
            if i + 1 >= len(new) or new[i + 1] == 0:
                fail("%s: an end mark FF 00 inside the translation" % rid)
            i += 2
            continue
        if c in LEADS:
            code = int.from_bytes(new[i:i + 2], "big")
            if i + 1 >= len(new) or code not in valid:
                fail("%s: 0x%04X at %d is no character's code (a graphic cell 0x%02X the drawing would"
                     " read as one)" % (rid, code if i + 1 < len(new) else c, i, c))
            i += 2
            continue
        i += 1
    if code_range_cells(old, kind) and new[:len(old)] == old:
        fail("%s: the original's bytes, with cells in LEADS (rule one: written as its translation)" % rid)
    w, lim = dots_8x8(us, kind), (width * 8 if width else dots_8x8(o, kind))
    if w > lim:
        fail("%s: %d dots wide > %d (%s)" % (rid, w, lim, "the field's %d cells" % width if width
                                              else "the original's"))


# ---------------------------------------------------------------- the dialogue (B1, us)
def dialogue_items(b):
    """A box's script bytes -> [(kind, bytes)], the ops read first with their arguments (the op
    table, OP_SIZE), the text after: "op" an op and its arguments, "zh" a custom code's two bytes
    (lead in LEADS), "sp" a space, "en" any other text byte (the original's English). ValueError:
    a byte below 0x20 that is no op of a box, an op or a custom code cut short."""
    out, i = [], 0
    while i < len(b):
        c = b[i]
        if c < 0x20:
            if c not in OP_SIZE:
                raise ValueError("byte 0x%02X at %d is no op of a box's text" % (c, i))
            n = OP_SIZE[c]
            kind = "op"
        elif c in LEADS:
            n, kind = 2, "zh"
        else:
            n, kind = 1, "sp" if c == 0x20 else "en"
        if i + n > len(b):
            raise ValueError("%s 0x%02X at %d cut short" % (kind, c, i))
        out.append((kind, bytes(b[i:i + n])))
        i += n
    return out


def text_pieces(items):
    """dialogue_items -> the text between the ops: one bytes per piece (empty ones too), so a run
    with n ops has n + 1 pieces"""
    out = [b""]
    for k, v in items:
        if k == "op":
            out.append(b"")
        else:
            out[-1] += v
    return out


def encode_dialogue(text, codes):
    """A dialogue translation -> its bytes, no padding: each {..} escape must be whole ops of the
    table ({01}, {0208}, {0330}: read with their arguments, written as they are), a space is 0x20,
    any other character its custom code (codes). Anything else is a ValueError: a half-width
    character (ASCII other than the space), an escape that is not ops ({FF}, a Shift-JIS pair), a
    character with no code. So the output holds custom codes (lead in LEADS), 0x20 and ops only,
    never the 0x81xx pairs G.encode writes for ' - ~ (the 8x8 path would draw them as two cells)."""
    out = bytearray()
    for k, v in units(text):
        if k == "esc":
            try:
                items = dialogue_items(v)
            except ValueError:
                items = [("?", v)]
            if any(kind != "op" for kind, _ in items):
                raise ValueError("not a control code: {%s}" % v.hex().upper())
            out += v
        elif v == " ":
            out.append(0x20)
        elif ord(v) <= 0x7F:
            raise ValueError("a half-width %r: dialogue takes full-width characters and spaces only" % v)
        elif v in codes:
            out += codes[v].to_bytes(2, "big")
        else:
            raise ValueError("cannot encode %r (U+%04X)" % (v, ord(v)))
    return bytes(out)


def _walk_line(x, zh, items, limit, note="", narrow=frozenset()):
    """(X, the units of the Chinese characters in the line) after items of one line (narrow: the codes
    NARROW_UNITS wide, G.narrow_codes); ValueError on (a) Chinese characters wider than G.ZH_COLS
    columns (2 units a column), (b) an X past limit"""
    for k, v in items:
        if k == "zh":
            w = NARROW_UNITS if int.from_bytes(v, "big") in narrow else ZH_UNITS
            zh += w
        else:
            w = {"sp": SPACE_UNITS, "en": EN_UNITS}[k]
        x += w
        if zh > 2 * G.ZH_COLS:
            raise ValueError("a line's Chinese characters %g columns > %d%s" % (zh / 2, G.ZH_COLS, note))
        if x > limit:
            raise ValueError("a line %d units wide > %d%s" % (x, limit, note))
    return x, zh


def _frames_per_byte(s, speed0):
    """frames a text byte takes at SET_SPEED s (its op bytes; None: speed0, the speed before the
    run, 0 when not known): the stage sets the timer to the speed and reads the next byte when it
    is back to 0 (st/*/cutscene.c: nextCharTimer = unk17)"""
    return (s[1] if s else (speed0 or 0)) + 1


def _spread(left, need, held, speed0):
    """{speed: spaces} for left spaces over the speeds with a line end (held: speed -> room) when
    the spaces cannot each go to the speed whose bytes they stand for (need: speed -> bytes the
    translation lacks there, < 0 where it has more): the run's frames closest to the original's
    first, then the fewest spaces at a speed beyond its own need. ValueError when the speed before
    the run (speed0) is not known and its time has to be weighed: bytes the translation lacks or has
    more of at it, or spaces given to a line end typed at it"""
    if speed0 is None and need.get(None):
        raise ValueError("the speed before the run is not known: its %d bytes' time cannot be"
                         " weighed" % need[None])
    speeds = list(held)
    base = -sum(n * _frames_per_byte(s, speed0) for s, n in need.items())
    states = {(0, base): (0, ())}             # (spaces given, frames off) -> (spaces beyond need, gives)
    for s in speeds:
        w, own, nxt = _frames_per_byte(s, speed0), max(need.get(s, 0), 0), {}
        for (used, off), (extra, gives) in states.items():
            for k in range(min(held[s], left - used) + 1):
                key, cost = (used + k, off + k * w), extra + max(0, k - own)
                if key not in nxt or cost < nxt[key][0]:
                    nxt[key] = (cost, gives + (k,))
        states = nxt
    _, _, gives = min((abs(off), extra, gives) for (used, off), (extra, gives) in states.items()
                      if used == left)
    out = dict(zip(speeds, gives))
    if speed0 is None and out.get(None):
        raise ValueError("the speed before the run is not known: %d spaces of padding at it cannot be"
                         " weighed" % out[None])
    return out


def pad_dialogue(orig, new, x=LINE_X0, per_piece=False, limits=(), zh=0, open_end=False,
                 gaps=None, speed0=None, frames=None, narrow=frozenset()):
    """A box's run padded to its original's bytes -> (padded bytes, X after it, the units of the
    Chinese characters in its last line). orig: the original run; new: encode_dialogue's bytes of its
    translation (the same ops, checked before); x, zh: where the run's first line starts and the units
    of the Chinese characters already in it (a run may go on in a line the one before began); narrow:
    the codes drawn NARROW_UNITS wide (G.narrow_codes; the others ZH_UNITS); limits: each of the run's
    lines' width limit (plan_dialogue: the wider of LINE_UNITS and the original's own line; LINE_UNITS
    where not given); open_end: the op after the run is not a LINE_ENDS one, so its last line goes
    on in the next run.

    The time is kept: the stage gives a text byte one tick of the speed in effect (SET_SPEED v: a
    tick is v + 1 frames), a Chinese character two (the blob's entry adds the second), a space one;
    so the run keeps the original's number of text bytes at each speed, the missing ones as spaces
    (0x20: not drawn, one tick, SPACE_UNITS wide). A space goes at the end of a line typed at the
    speed whose bytes it stands for: the end of a line that ends in the run (after its last
    character, before the ops that end it), the run's last line first, then the lines before it, as
    far as each line's limit holds; when the run's last line is open, after its last character
    inside it as the last resort (gaps, a list, gets a note then: spaces inside a line; so does a
    MAR piece followed by an op that does not end the line). Where the translation has more text
    than the original at a speed, the speeds left take fewer spaces than they lack, chosen to bring
    the run's frames closest to the original's (speed0: the speed in effect before the run, None
    unknown); frames (a list) gets that difference in frames (0: the same time). per_piece (MAR):
    every text piece between two ops gets the spaces up to its own original's length, after its
    last character.
    ValueError: longer than the original, a piece longer than its own (per_piece), a line's Chinese
    characters wider than G.ZH_COLS columns, a line past its limit, spaces no line can hold, the speed
    before the run not known (speed0 None) where its time has to be weighed (_spread). Spaces whose
    speed has no line end go to another speed's line ends (frames gets the time off), not an error."""
    if len(new) > len(orig):
        raise ValueError("translation %d bytes > the original's %d (%d over)"
                         % (len(new), len(orig), len(new) - len(orig)))
    oi, ni = dialogue_items(orig), dialogue_items(new)
    opieces, npieces = text_pieces(oi), text_pieces(ni)
    ops = [v for k, v in ni if k == "op"]
    limit = lambda line: limits[line] if line < len(limits) else LINE_UNITS
    # each piece's line, and every line's width before any padding
    line_of, ends, xx, zz = [], [x], x, zh
    for n, piece in enumerate(npieces):
        line = len(ends) - 1
        line_of.append(line)
        xx, zz = _walk_line(xx, zz, dialogue_items(piece), limit(line), narrow=narrow)
        ends[-1] = xx
        if n < len(ops) and ops[n] == b"\x01":
            xx, zz = LINE_X0, 0
            ends.append(xx)
    add = [0] * len(npieces)
    # a piece ends its line when the op after it is LINE_BREAK, or (the run's last piece) the run
    # is not open_end; the speed each piece is typed at (None: the one before the run)
    ends_line = [ops[n][0] in LINE_ENDS if n < len(ops) else not open_end
                 for n in range(len(npieces))]
    closed = {line_of[n] for n in range(len(npieces)) if ends_line[n]}
    speed, sp = [], None
    for n in range(len(npieces)):
        speed.append(sp)
        if n < len(ops) and ops[n][0] == 0x02:
            sp = ops[n]
    if per_piece:
        for n, (o, w) in enumerate(zip(opieces, npieces)):
            if len(w) > len(o):
                raise ValueError("text piece %d: %d bytes > the original's %d (MAR keeps each piece's"
                                 " length)" % (n, len(w), len(o)))
            add[n] = len(o) - len(w)
            # a piece with spaces whose line goes on (text after it in the run, or an open end)
            if add[n] and not ends_line[n] and (n + 1 < len(npieces) and any(npieces[n + 1:])
                                                 or open_end):
                if gaps is not None:
                    gaps.append("text piece %d: %d spaces inside its line" % (n, add[n]))
        if frames is not None:
            frames.append(0)                         # every piece its own length: the same time
    else:
        left = len(orig) - len(new)
        filled = [n for n, w in enumerate(npieces) if w] or [n for n, o in enumerate(opieces) if o]
        last = filled[-1] if filled else len(npieces) - 1
        # the last piece with text of each line, the last line first
        cands, seen = [], set()
        for n in reversed(filled or [last]):
            if line_of[n] not in seen:
                seen.add(line_of[n])
                cands.append(n)
        room = lambda n: max(0, (limit(line_of[n]) - ends[line_of[n]]) // SPACE_UNITS)
        # the slots: the end of each line that ends in the run (the last line first), then the
        # open last line after its last character (spaces inside a line: the last resort)
        slots = [n for n in cands if line_of[n] in closed]
        if line_of[last] not in closed:
            slots.append(last)
        # the time is kept speed by speed: the spaces typed at a speed are the bytes the
        # translation lacks at that speed (need): a space after a SET_SPEED takes that speed's
        # time, not the time of the bytes it stands for. Only where that cannot be (a speed with
        # no line end, its text inside a line; more translated text than the original's at a
        # speed) does _spread put them elsewhere, the run's frames as close to the original's as
        # the line ends allow (frames gets the difference)
        need = {}
        for n, (o, w) in enumerate(zip(opieces, npieces)):
            need[speed[n]] = need.get(speed[n], 0) + len(o) - len(w)
        held = {}
        for n in slots:
            held[speed[n]] = held.get(speed[n], 0) + room(n)
        if sum(held.values()) < left:
            raise ValueError("%d spaces of padding fit no line (room for %d)"
                             % (left, sum(held.values())))
        # each speed its own need, only when that is every speed's need exactly (no speed lacking
        # bytes without a line end, none with more text) and each fits its line ends
        give = {s: max(need.get(s, 0), 0) for s in held}
        if any(give[s] > held[s] for s in held) or \
                any(give.get(s, 0) != n for s, n in need.items()):
            give = _spread(left, need, held, speed0)
        resid = sum((give.get(s, 0) - n) * _frames_per_byte(s, speed0) for s, n in need.items())
        if frames is not None:
            frames.append(resid)
        for n in slots:
            k = min(give[speed[n]], room(n))
            add[n] += k
            give[speed[n]] -= k
            if k and line_of[n] not in closed and gaps is not None:
                gaps.append("%d spaces inside a line that goes on in the next run" % k)
    out, xx, zz = bytearray(), x, zh
    for n, piece in enumerate(npieces):
        out += piece + b" " * add[n]
        xx, zz = _walk_line(xx, zz, dialogue_items(piece + b" " * add[n]), limit(line_of[n]),
                            " (with the padding)", narrow)
        if n < len(ops):
            out += ops[n]
            if ops[n] == b"\x01":
                xx, zz = LINE_X0, 0
    assert len(out) == len(orig)
    return bytes(out), xx, zz


def check_dialogue_ops(old, new):
    """ValueError unless new has the original's ops (with their arguments) in the same order"""
    hexes = lambda b: [v.hex().upper() for k, v in dialogue_items(b) if k == "op"]
    o, n = hexes(old), hexes(new)
    if o != n:
        raise ValueError("control codes %s, the original has %s" % (" ".join(n) or "-", " ".join(o) or "-"))


def original_lines(sec):
    """A script's original walked in byte order as the stage draws it -> ({line: the X its English
    reaches}, {run: [the line of each of the run's lines]}); a line ends at LINE_BREAK, and outside
    the runs at LINE_STARTS"""
    starts = {a: n for n, (a, _) in enumerate(sec.runs)}
    widths, lines, line, x, pos, run, end = {0: LINE_X0}, {}, 0, LINE_X0, 0, None, 0
    for t in X.linear_disassemble(sec.data):
        if pos in starts:
            run = starts[pos]
            end = sec.runs[run][1]
            lines[run] = [line]
        inside = run is not None and pos < end
        if t[0] == "TEXT":
            x += EN_UNITS * len(t[1])
            widths[line] = max(widths[line], x)
        elif t[0] == "LINE_BREAK" or (not inside and t[0] in LINE_STARTS):
            line, x = line + 1, LINE_X0
            widths[line] = x
            if inside:
                lines[run].append(line)
        pos += len(X.P.assemble([t]))
    return widths, lines


def open_after(tokens, k):
    """tokens: a script's (position, token) in order; True when the text after tokens[k:] goes on in
    the line before it: a TEXT comes before any LINE_ENDS op (False at the script's end)"""
    for _, t in tokens[k:]:
        if t[0] == "TEXT":
            return True
        if X.P.assemble([t])[0] in LINE_ENDS:
            return False
    return False


def plan_dialogue(todo, sections, codes, midline=None, frames=None):
    """The dialogue rows of todo ((row, section, zh, units)) -> [(file, (offset, original run,
    padded translation, id))], each script walked in order so a run starts at the X (and the
    Chinese characters) the bytes before it leave (LINE_STARTS put them back); each line's limit is
    the wider of LINE_UNITS and the original's own line (original_lines: the padding is spaces,
    nothing drawn, and the original's text reaches that far); a run whose last line the text after
    it goes on in (open_after) puts its padding at the end of a line of its own (pad_dialogue's
    open_end). midline (a list) gets the ids whose padding still sits inside a line; frames (a dict)
    the ids whose run takes another number of frames than the original's, with the difference
    (pad_dialogue's frames; the speed before a run is the last SET_SPEED before it in byte order).
    The narrow punctuation's codes in codes (G.narrow_codes) are 8 dots wide in the lines.
    Every failing row is named in one FAIL."""
    narrow = G.narrow_codes(codes)
    mine = {}
    for r, sec, zh, _ in todo:
        mine.setdefault(sec.key, {})[r.run] = (r, zh)
    out, bad = [], []
    for key, runs in mine.items():
        sec = sections[key] if isinstance(sections, dict) else next(s for s in sections if s.key == key)
        widths, lines = original_lines(sec)
        starts = {a: n for n, (a, _) in enumerate(sec.runs)}
        tokens, pos = [], 0
        for t in X.linear_disassemble(sec.data):
            tokens.append((pos, t))
            pos += len(X.P.assemble([t]))
        at = {p: k for k, (p, _) in enumerate(tokens)}
        x, nzh, until, speed0 = LINE_X0, 0, 0, None
        for k, (pos, t) in enumerate(tokens):
            if pos >= until and pos in starts:
                n = starts[pos]
                a, until = sec.runs[n]
                old = sec.data[a:until]
                if n in runs:
                    r, zh = runs[n]
                    limits = [max(LINE_UNITS, widths[line]) for line in lines[n]]
                    gaps, diff = [], []
                    try:
                        new = encode_dialogue(zh, codes)
                        check_dialogue_ops(old, new)
                        new, x, nzh = pad_dialogue(old, new, x, sec.file in PER_PIECE, limits, nzh,
                                                   open_after(tokens, at.get(until, len(tokens))),
                                                   gaps, speed0, diff, narrow)
                    except ValueError as err:
                        bad.append("%s: %s" % (r.id, err))
                        x, nzh = LINE_X0, 0
                    else:
                        out.append((sec.file, (sec.off + a, old, new, r.id)))
                        if gaps and midline is not None:
                            midline.append(r.id)
                        if diff and abs(diff[0]) > DIALOGUE_FRAMES_MAX:
                            bad.append("%s: the box's time %+d frames from the original's (at most"
                                       " %d)" % (r.id, diff[0], DIALOGUE_FRAMES_MAX))
                        elif diff and diff[0] and frames is not None:
                            frames[r.id] = diff[0]
                else:                                # the original's English: only its X counts
                    for k, v in dialogue_items(old):
                        if v == b"\x01":
                            x, nzh = LINE_X0, 0
                        elif k != "op":
                            x += EN_UNITS
            elif pos >= until and t[0] in LINE_STARTS:
                x, nzh = LINE_X0, 0
            if t[0] == "SET_SPEED":
                speed0 = t[1]
    if bad:
        fail("%d dialogue rows: %s" % (len(bad), "; ".join(bad)))
    return out


def plan(rows, sections, strings, linked, font, nm=None, too_long=None, *, hashes, jp=None, names=None,
         read=None, symbols=None):
    """The translations of FAMILIES -> Plan. rows / sections: the extraction's (zhtw_extract);
    strings: read_strings(); too_long: read_too_long() (default: none); hashes:
    T.read_source_hashes(SOURCE_HASHES); jp: G.read_jp() (the JP dub's Chinese, which psp_script.py
    writes into its JP copies: its characters take codes too) and G.read_psp() (the PSP dub's,
    into the PSP copies), ids JP.* / PSP.*; names: {English: Chinese} of the speaker
    names (G.speaker_zh; their characters take codes too: ZhtwName draws them). The codes (p.chars,
    p.codes) are those of every translation in strings and jp and of names (G.codebook_chars,
    G.assign_codes: G.zhtw_codebook's, so psp_script.py's), written or not. A translation whose id the extraction has not, or whose
    original is not the one source_hashes.tsv has; a character the font has not, or not a Taiwan
    one; a written string overlapping another section of its file; more characters than the blob
    holds, any check_row failure, a too_long id that is not a written row longer than its
    original: FAIL. The DIALOGUE families' rows of their dub go over their own run of the script
    (plan_dialogue: encode_dialogue, the same ops, pad_dialogue); their other dubs' rows are left
    out. The patches all have the same shape and go through the same apply().
    An 8x8 row (rule_of "8x8") is encoded by encode_8x8 and ends with its own end mark
    (END_MARK); a B row longer than its original may take the slack after it (read: file -> its
    original bytes, DRA_REL's the linked ones; symbols: file -> the offsets of its symbols, None for a
    file without a table; no read: no slack); a CHECK_ONLY row is checked, never written (a failure is
    listed in its excluded reason, not a FAIL); an 8x8 row whose original has cells in LEADS that is
    not written FAILs (rule one); with read, ARC_MEMBERS' patches go into ARC_REL's copy (arc_copy)."""
    p = Plan()
    by_id = {r.id: r for r in rows}
    secs_of = {}
    for sec in (sections.values() if isinstance(sections, dict) else sections):
        secs_of.setdefault(sec.file, []).append(sec)

    def end_mark(sec):
        return END_MARK.get(sec.kind, b"\0")

    def slack(sec):
        """the padding bytes after sec's end mark it may take (0: none): up to the next 4-byte
        boundary, all 0 in the file, no extracted section's, no symbol's"""
        if read is None:
            return 0
        data, mark = read(sec.file), end_mark(sec)
        end = sec.off + len(sec.data)
        a = end + len(mark)
        b = a + (-a % 4)
        if a == b or data[end:a] != mark or b > len(data) or any(data[a:b]):
            return 0
        if any(o.off < b and o.off + len(o.data) > a for o in secs_of.get(sec.file, ())):
            return 0
        syms = symbols(sec.file) if symbols else None
        if syms is not None and any(a <= x < b for x in syms):
            return 0
        return b - a

    def encode_row(r, sec, zh, codes):
        if rule_of(r.family, sec.kind, sec.file) == "8x8":
            return encode_8x8(zh, codes, sec.kind)
        return encode_text(zh, codes, RAW_ASCII.get(r.family, ""))
    unbound = T.source_problems({r.id: r.text for r in rows}, sorted(strings), hashes)
    if unbound:
        fail("%d translations not bound to their original (source_hashes.tsv): %s"
             % (len(unbound), ", ".join("%s (%s)" % u for u in unbound)))
    skip = sel_rewritten(linked, nm)
    too_long = dict(too_long or {})
    todo, check_only = [], []
    for rid, zh in strings.items():
        r = by_id.get(rid)
        if r is None:
            fail("%s: id not in the extraction (zhtw_extract.py)" % rid)
        fam = r.family
        if fam in DIALOGUE:
            if r.dub != DIALOGUE[fam]:
                p.excluded.append((rid, "the %s dub's dialogue: only the %s dub's is written"
                                   % (r.dub, DIALOGUE[fam])))
                continue
        elif fam not in FAMILIES:
            p.excluded.append((rid, NOT_WRITTEN.get(fam, "not a written family")))
            continue
        sec = sections[r.sec]
        if fam in DIALOGUE:
            if sec.kind != "c":
                fail("%s: a %s section, not a cutscene script" % (rid, sec.kind))
        elif sec.kind not in ("r", "m", "s", "v") or sec.runs != [(0, len(sec.data))]:
            fail("%s: a %s section, not a string" % (rid, sec.kind))
        if rid in NOT_WRITTEN_IDS:
            p.excluded.append((rid, NOT_WRITTEN_IDS[rid]))
            continue
        if fam in CHECK_ONLY:
            try:
                us = units(zh)
            except ValueError as err:
                fail("%s: %s" % (rid, err))
            check_only.append((r, sec, zh, us))
            continue
        if sec.file == DRA_REL and sec.off in skip:
            p.excluded.append((rid, "SEL rewrites this DRA string (gen_menu_text.py): its B11 row, or a"
                                    " Dub-row string's .us row, goes into mod_dub_text_zhtw.h"))
            continue
        try:
            us = units(zh)
        except ValueError as err:
            fail("%s: %s" % (rid, err))
        if too_long.pop(rid, None) is not None:
            dummy = {c: FIRST_CUSTOM for c in text_chars(zh)}
            if fam in DIALOGUE:
                a, e = sec.runs[r.run]
                size = e - a
                try:
                    n = len(encode_dialogue(zh, dummy))
                except ValueError as err:
                    fail("%s: %s" % (rid, err))
            else:
                try:
                    n = len(encode_row(r, sec, zh, dummy))
                except ValueError as err:
                    fail("%s: %s" % (rid, err))
                size = len(sec.data) + (slack(sec) if (fam.startswith("B") or rid in SLACK_ROWS)
                                         and n > len(sec.data) else 0)
            if n <= size:
                fail("%s: in too_long.tsv, but %d bytes fit the original's %d now: take it off"
                     % (rid, n, size))
            p.excluded.append((rid, "%d bytes > the original's %d (too_long.tsv)" % (n, size)))
            continue
        for ch in text_chars(zh):
            rows12 = font.get(ord(ch))
            if rows12 is None:
                fail("%s: no glyph for %s U+%04X in the font" % (rid, ch, ord(ch)))
            try:
                G.validate_glyph(rows12)
            except ValueError as err:
                fail("%s: %s: %s U+%04X" % (rid, err, ch, ord(ch)))
        todo.append((r, sec, zh, us))
    if too_long:
        fail("too_long.tsv: not a translated row of a written family: %s" % " ".join(sorted(too_long)))
    check_overlaps(todo, sections)
    users = {}
    # (the families G.zhtw_codebook reads: WRITTEN's rows, written here or left out, and JP's)
    texts = dict({rid: zh for rid, zh in strings.items() if rid.split(".")[0] in WRITTEN}, **(jp or {}))
    texts.update({"speaker name %s" % en: zh for en, zh in (names or {}).items()})
    for rid, zh in texts.items():
        try:
            for c in G.text_chars(zh):
                users.setdefault(c, []).append(rid)
        except ValueError as err:
            fail("%s: %s" % (rid, err))
    p.chars = G.codebook_chars(texts.values())
    assert p.chars == sorted(users)
    for c in p.chars:                          # (the written rows' were checked above, with their ids)
        if font.get(ord(c)) is None:
            fail("%s: no glyph for %s U+%04X in the font" % (" ".join(users[c]), c, ord(c)))
        try:
            G.validate_glyph(font[ord(c)])
        except ValueError as err:
            fail("%s: %s: %s U+%04X" % (" ".join(users[c]), err, c, ord(c)))
    not_tw = [c for c in p.chars if not T.is_tw_char(c) or c in NOT_TW_IN_BIG5]
    if not_tw:
        fail("not a Taiwan character: %s" % "; ".join(
            "%s U+%04X in %s" % (c, ord(c), " ".join(users[c])) for c in not_tw))
    cap = G.max_chars(names=names or {})     # the cells' room less this tree's name table (G.name_table_bytes)
    if len(p.chars) > cap:
        fail("%d characters > capacity %d (%d over)" % (len(p.chars), cap, len(p.chars) - cap))
    p.codes = _assign_codes(p.chars)
    names = {}       # relic names as the "Obtained" message shows them: the written ones, else the original
    for r in rows:
        if r.family == "A2" and r.id.endswith("_name"):
            names[r.id] = units(r.text)
    for f, patch in plan_dialogue([t for t in todo if t[0].family in DIALOGUE], sections, p.codes,
                                  p.midline, p.frames):
        p.patches.setdefault(f, []).append(patch)
        fam = patch[3].split(".")[0]
        p.families[fam] = p.families.get(fam, 0) + 1
    for r, sec, _, _ in todo:
        if r.family in DIALOGUE:
            p.scripts.setdefault(sec.file, set()).add(sec.off)
    # a copy of a dialogue overlay takes the same dialogue patches (patched() checks that it holds
    # the same original there); not counted again in families
    for copy, src in DIALOGUE_COPIES.items():
        same = [t for t in p.patches.get(src, []) if t[3].split(".")[0] in DIALOGUE]
        if same:
            p.patches.setdefault(copy, []).extend(same)
    for r, sec, zh, us in todo:
        if r.family in DIALOGUE:
            continue
        try:
            new = encode_row(r, sec, zh, p.codes)
        except ValueError as err:
            fail("%s: %s" % (r.id, err))
        rule, old = rule_of(r.family, sec.kind, sec.file), sec.data
        extra = slack(sec) if (r.family.startswith("B") or r.id in SLACK_ROWS) and len(new) > len(old) else 0
        check_row(r.family, r.id, sec.kind, old, us, new, p.codes, font, rule=rule,
                  room=len(old) + extra, width=getattr(r, "width", 0))
        if r.family == "A2" and r.id.endswith("_name"):
            names[r.id] = us
        mark = end_mark(sec)
        if extra:                              # the patch runs over the end mark and the padding
            old = read(sec.file)[sec.off:sec.off + len(sec.data) + len(mark) + extra]
            new = new + mark
        elif len(mark) > 1 and len(new) < len(old):
            # an 8x8 string ends at its own FF 00 right after its characters (0 is a blank cell, so
            # the 0s go after the end mark); one byte short of the original, the end mark runs into
            # the original's (FF 00 -> the new 00, then the original's 00): never past it
            if len(new) + len(mark) > len(old):
                if read is not None and read(sec.file)[sec.off + len(old):sec.off + len(old) + len(mark)] != mark:
                    fail("%s: the original's end mark %s is not right after it" % (r.id, mark.hex()))
                old = old + mark
            new = new + mark
        p.patches.setdefault(sec.file, []).append((sec.off, old, new + bytes(len(old) - len(new)), r.id))
        p.families[r.family] = p.families.get(r.family, 0) + 1
    for r, sec, zh, us in check_only:          # (B11: checked, not written in place)
        why = CHECK_ONLY[r.family]
        try:
            new = encode_row(r, sec, zh, p.codes)
            room = b11_room(r.id)
            if len(new) > room:
                raise ValueError("%s: %d bytes > %d, DRA's string it is written over" % (r.id, len(new), room))
            check_row(r.family, r.id, sec.kind, sec.data, us, new, p.codes, font,
                      rule=rule_of(r.family, sec.kind, sec.file), room=max(room, len(sec.data)),
                      width=getattr(r, "width", 0))
        except ValueError as err:
            why += "; would not fit: %s" % err
        except SystemExit as err:
            why += "; would not fit: %s" % str(err.code).replace("FAIL zhtw strings: ", "")
        p.excluded.append((r.id, why))
    # rule one: an 8x8 row whose original has cells in LEADS is written (as its translation)
    done = {rid for v in p.patches.values() for _, _, _, rid in v}
    for r in rows:
        if r.family not in FAMILIES or r.family in CHECK_ONLY or r.id in done:
            continue
        sec = sections[r.sec]
        if rule_of(r.family, sec.kind, sec.file) == "8x8" and code_range_cells(sec.data, sec.kind):
            fail("%s: its original has cells in LEADS (the drawing would read them as codes) and it is"
                 " not written (rule one: every such row is written as its translation)" % r.id)
    if read is not None:
        arc_copy(p, read)
    for rid in sorted(i for f in p.patches.values() for _, _, _, i in f if i.startswith("A8.")):
        a8 = units(strings[rid])
        for name in names.values():
            w = G.shop_width(width_text(a8 + name), p.codes, font)
            if w + GLYPH_BYTES > OBTAINED_STRIDE:
                fail("%s: with the longest relic name %d wide before the last character, the"
                     " message holds %d" % (rid, w, OBTAINED_STRIDE - GLYPH_BYTES))
    return p


def arc_copy(p, read):
    """ARC_MEMBERS' patches (offsets in the .bin) moved to ARC_REL's copy of the .bin: where its
    original bytes (read) are in ARC_REL's (read: the original text put back), exactly once, else FAIL"""
    for member in ARC_MEMBERS:
        v = p.patches.pop(member, None)
        if not v:
            continue
        try:
            arc, b = read(ARC_REL), read(member)
        except OSError as err:
            fail("%s's copy in %s: %s" % (member, ARC_REL, err))
        at = arc.find(b)
        n = 0 if at < 0 else 1 + (arc.find(b, at + 1) >= 0)
        if n != 1 or not b:
            fail("%s's bytes found %d times in %s (its copy must be there exactly once)"
                 % (member, n, ARC_REL))
        p.patches.setdefault(ARC_REL, []).extend((at + off, old, new, rid) for off, old, new, rid in v)


_SYMBOLS = {}


def file_symbols(rel):
    """the offsets in rel (a file of SYMBOL_ELFS) of its ELF's symbols (nm; absolute and undefined ones
    left out); None for a file without a symbol table (slack then looks at the bytes alone)"""
    if rel not in SYMBOL_ELFS:
        return None
    elf, base = SYMBOL_ELFS[rel]
    path = os.path.join(ROOT, elf)
    if path not in _SYMBOLS:
        if base is None:
            out = subprocess.run(["mipsel-linux-gnu-objdump", "-h", path], check=True,
                                 capture_output=True, text=True).stdout
            vma = [int(ln.split()[3], 16) for ln in out.splitlines()
                   if len(ln.split()) > 3 and ln.split()[1] == ".text"]
            if not vma or vma[0] % 4:
                fail("%s: no 4-byte aligned .text (%s)" % (elf, vma))
            base = vma[0]
        out = subprocess.run(["mipsel-linux-gnu-nm", path], check=True, capture_output=True,
                             text=True).stdout
        _SYMBOLS[path] = {int(ln.split()[0], 16) - base for ln in out.splitlines()
                          if len(ln.split()) == 3 and ln.split()[1] not in "aAuUw"}
    return _SYMBOLS[path]


def check_overlaps(todo, sections):
    """FAIL when the bytes a translation goes into overlap any other section of the file (the
    extraction checks its own sections too; this is the build's own guard)"""
    secs = list(sections.values()) if isinstance(sections, dict) else list(sections)
    written = {sec.key: r.id for r, sec, _, _ in todo}
    files = {sec.file for _, sec, _, _ in todo}
    bad = []
    for a, b in X.section_overlaps([s for s in secs if s.file in files]):
        for w, o in ((a, b), (b, a)):
            if w.key in written:
                bad.append("%s: its bytes %s 0x%X-0x%X overlap %s (0x%X-0x%X)"
                           % (written[w.key], w.file, w.off, w.off + len(w.data), o.key, o.off,
                              o.off + len(o.data)))
    if bad:
        fail("a written string overlaps another section: %s" % "; ".join(bad))


def patched(data, patches):
    """data with the patches written over it"""
    d = bytearray(data)
    for off, old, new, rid in patches:
        if bytes(d[off:off + len(old)]) != old:
            fail("%s: the file does not hold the original at 0x%X" % (rid, off))
        d[off:off + len(new)] = new
    return bytes(d)


def extraction():
    """zhtw_extract's rows and sections of this tree (overlays read with the original text put
    back), and its file reader (the same bytes)"""
    ex = X.Extractor(ROOT)
    try:
        rows = ex.run()
    except Exception as err:                  # a build product missing or not the expected one
        fail("the extraction failed (%s: %s): run build_disc.sh" % (type(err).__name__, err))
    return rows, ex.sections, ex.f


def _assign_codes(chars):
    """G.assign_codes; over the capacity: one FAIL line with both numbers, not a traceback."""
    try:
        return G.assign_codes(chars)
    except ValueError as err:
        sys.exit("FAIL zhtw strings: %s" % err)


def overlay_writes(p, rel):
    """everything p writes into the overlay file rel: its strings, hooks and data (sel_ink)"""
    return p.patches.get(rel, []) + p.hooks.get(rel, []) + p.data.get(rel, [])


def overlay_targets(p, files, applied):
    """{file: (bytes now, bytes wanted)} of every overlay file p writes or a run before wrote:
    the extraction's view of it (original text) with p's patches."""
    out = {}
    for rel in sorted(set(p.patches) | set(p.hooks) | set(p.data) | set(applied)):
        if rel == DRA_REL:
            continue
        path = os.path.join(ROOT, rel)
        cur = _read(path, "rb")
        want = patched(files.get(rel), overlay_writes(p, rel))
        if len(want) != len(cur):
            fail("%s: %d bytes after the patches, the file has %d" % (rel, len(want), len(cur)))
        out[rel] = (cur, want)
    return out


def applied_state(p, before=None):
    """ZHTW_APPLIED for p's overlay patches and boss hooks; with before, the written versions of
    both (the state kept while the files are being written)"""
    out = {}
    for rel in set(p.patches) | set(p.hooks) | set(p.data):
        if rel == DRA_REL:
            continue
        for off, old, new, _ in overlay_writes(p, rel):
            out.setdefault(rel, {})[str(off)] = [old.hex(), [new.hex()]]
    for rel, ranges in (before or {}).items():
        for off, (old, written) in ranges.items():
            cur = out.setdefault(rel, {}).setdefault(off, [old, []])
            cur[1] += [w for w in written if w not in cur[1]]
    return out


def data_edits(p):
    """zhtw_edits.json (check_stage_data.py): BIN name -> [[offset, size]] (by offset) of the data p
    writes into the overlays (the strings, sel_ink; not the hooks: code)"""
    out = {}
    for rel, v in list(p.patches.items()) + list(p.data.items()):
        if rel != DRA_REL:
            out.setdefault(os.path.basename(rel)[:-4], []).extend([off, len(old)] for off, old, _, _ in v)
    return {k: sorted(v) for k, v in out.items()}


def sel_ink(files):
    """{SEL_REL: [(offset, original, new, "ink.sel")]}: colour SEL_INK of SEL's PAL_UNK_196 made
    SEL_INK_COLOUR. The palette in the extraction's view (what a run before wrote put back) must be
    the disc's (SEL_INK_PALETTE_DISC), else FAIL."""
    data = files.get(SEL_REL)
    pal = struct.unpack_from("<16H", data, SEL_INK_PALETTE)
    if pal != SEL_INK_PALETTE_DISC:
        fail("%s: the palette at 0x%X is not the disc's PAL_UNK_196 (%s)"
             % (SEL_REL, SEL_INK_PALETTE, " ".join("%04X" % c for c in pal)))
    off = SEL_INK_PALETTE + 2 * SEL_INK
    return {SEL_REL: [(off, bytes(data[off:off + 2]), struct.pack("<H", SEL_INK_COLOUR), "ink.sel")]}


def load_applied():
    """APPLIED ({} when there is none): what zhtw_extract reads back"""
    if not os.path.exists(APPLIED):
        return {}
    return json.loads(_read(APPLIED))


def _write_json(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".zhtw-tmp"
    _write(tmp, json.dumps(obj, indent=0, sort_keys=True))
    os.replace(tmp, path)


def first_diff(a, b):
    """Offset of the first difference; None if identical (if the lengths differ, the shorter length is the offset)."""
    for i, (x, y) in enumerate(zip(a, b)):
        if x != y:
            return i
    return None if len(a) == len(b) else min(len(a), len(b))


def monster2_has_blob(m, sector, b):
    """MONSTER2.BIN is already "the sector count recorded in the header + this time's disc_file" (all 31 sectors, padding included)."""
    return len(m) == sector * 2048 + len(b) and m[sector * 2048:] == b


def _write_atomic(path, data):
    tmp = path + ".zhtw-tmp"
    _write(tmp, data, "wb")
    shutil.copymode(path, tmp)
    os.replace(tmp, path)


def _hdr_int(name):
    for line in _read(HDR).splitlines():
        p = line.split()
        if len(p) >= 3 and p[0] == "#define" and p[1] == name:
            return int(p[2], 0)
    sys.exit("FAIL %s has no %s: run build_zhtw.py --header first" % (HDR, name))


def _ghost_edition():
    """The same test as build_disc.sh: when MOD_OUTER_WALL_GHOST is on, MONSTER2 is generated by the Python version."""
    pat = re.compile(r"^#define MOD_OUTER_WALL_GHOST *$", re.M)
    return any(pat.search(_read(os.path.join(ROOT, p)))
               for p in ("include/game.h", "mods/sotn-ultimate/include/game_mod.h"))


def header():
    on = os.environ.get("MOD_ZHTW") == "1"
    if on and os.environ.get("MOD_PTBR") == "1":
        sys.exit("FAIL MOD_ZHTW and MOD_PTBR cannot both be on")
    if not on:
        write_if_changed(HDR, EMPTY)
        return
    # MONSTER2.BIN's own size: make it now, build_disc.sh makes it again
    # later the same way (as build_ptbr.py does)
    if _ghost_edition():
        cmd = [sys.executable, "mods/sotn-ultimate/tools/build_monster2.py"]
    else:
        cmd = [os.environ.get("NODE", "node"),
               "mods/sotn-ultimate/tools/builder/node/monster2.ts"]
    subprocess.run(cmd, check=True, cwd=ROOT, stdout=subprocess.DEVNULL)
    sector = os.path.getsize(MON2) // 2048
    # fail early on a character the font has not (the build products the extraction needs are not
    # there yet: every translation of FAMILIES is looked at; --apply checks the rest)
    font = G.load_bdf(BDF)
    for rid, zh in dict(read_strings(families=WRITTEN), **read_jp(), **read_psp()).items():
        try:
            chars = text_chars(zh)
        except ValueError as err:
            fail("%s: %s" % (rid, err))
        for ch in chars:
            if ord(ch) not in font:
                fail("%s: no glyph for %s U+%04X in the font" % (rid, ch, ord(ch)))
    # SEL's menu text in the codebook's codes (check() reads it back from SEL.BIN)
    try:
        text = sel_menu_text(codebook(), read_strings(families=WRITTEN))[0]
    except ValueError as err:
        fail("mod_dub_text_zhtw.h: %s" % err)
    write_if_changed(SEL_MENU_ZHTW, text)
    # the staff roll's added lines, in the same codes (cutscene.c)
    try:
        write_if_changed(SEL_CREDITS_ZHTW, credits_header(codebook()))
    except (OSError, ValueError) as err:
        fail("mod_credits_zhtw.h: %s" % err)
    write_if_changed(HDR, EMPTY +
                     "#define MOD_ZHTW\n"
                     "#define MOD_ZHTW_SECTOR %d // the blob's file in MONSTER2.BIN\n"
                     "#define MOD_ZHTW_SIZE 0x%X // the file: one demo-key load\n"
                     "#define MOD_ZHTW_TAIL 0x%X // the tail magic's offset in the block\n"
                     "#define MOD_ZHTW_LEADS %d // a code's lead byte: 0x85 up to 0x85 + this - 1\n"
                     "#define MOD_ZHTW_DEMOKEY 0x%X // g_LbaBinDemokey (loc; size at +8)\n"
                     "#define MOD_ZHTW_DEMOLOC 0x%X // g_LbaBinDemokey's own loc\n"
                     "#define MOD_ZHTW_MENU_ENTRY 0x%08X // MenuDrawStr's call (ZhtwMenuStr)\n"
                     "#define MOD_ZHTW_POPUP_ENTRY 0x%08X // the bottom corner popup's (ZhtwPopup)\n"
                     "#define MOD_ZHTW_SHOP_CELL 0x%08X // LIB's shop (ZhtwShopCell)\n"
                     % (sector, FILE_SIZE, TAIL_OFF, len(LEADS), DEMOKEY, DEMOLOC, MENU_ENTRY,
                        POPUP_ENTRY, SHOP_CELL_ENTRY))
    print("mod_zhtw_build.h: MONSTER2 sector %d, file 0x%X bytes" % (sector, FILE_SIZE))


def _plan_tree(linked):
    """(Plan, extraction file reader) for this tree's translations"""
    rows, sections, files = extraction()
    try:
        hashes = T.read_source_hashes(SOURCE_HASHES)
    except (OSError, ValueError) as err:
        fail("source_hashes.tsv: %s" % err)
    read = lambda rel: linked if rel == DRA_REL else files.get(rel)
    p = plan(rows, sections, read_strings(families=WRITTEN), linked, G.load_bdf(BDF),
             too_long=read_too_long(), hashes=hashes, jp=dict(read_jp(), **read_psp()), names=speaker_zh(),
             read=read, symbols=lambda rel: file_symbols(rel))
    p.hooks = boss_hooks(files)
    p.data = sel_ink(files)
    return p, files


def speaker_zh():
    """{English: Chinese} of this tree's (ROOT's) speaker names (G.speaker_names, G.speaker_zh, its
    glossary): FAIL for a name the glossary has not, and when the tree has none (the scan found no
    actor_names: the names would quietly stay English)."""
    try:
        names = G.speaker_names(ROOT)
        if not names:
            raise ValueError("none found in %s (src/st, src/boss actor_names)" % ROOT)
        return G.speaker_zh(names, os.path.join(ROOT, "mods/sotn-ultimate/zhtw/glossary.tsv"))
    except (OSError, ValueError) as err:
        fail("speaker names: %s" % err)


def codebook():
    """G.zhtw_codebook of STRINGS and this tree's speaker names (speaker_zh): the plan's codes"""
    return G.zhtw_codebook(STRINGS, names=list(speaker_zh().values()))


def restore_originals():
    """MOD_ZHTW off: an overlay BIN an earlier zh-TW run wrote that still holds its text (not
    relinked since) gets its original bytes back; the state then names nothing"""
    applied = load_applied()
    n = 0
    for rel, ranges in sorted(applied.items()):
        path = os.path.join(ROOT, rel)
        if not os.path.exists(path):
            continue
        cur = _read(path, "rb")
        orig = X.undo_applied(cur, ranges)
        if orig != cur:
            _write_atomic(path, orig)
            n += 1
    if applied:
        _write_json(APPLIED, {})
    if n:
        print("zh-TW off: the original text put back in %d overlay files" % n)


def apply():
    if os.environ.get("MOD_ZHTW") != "1":
        restore_originals()
        return
    want = _hdr_int("MOD_ZHTW_SECTOR")
    if _hdr_int("MOD_ZHTW_SIZE") != FILE_SIZE:
        sys.exit("FAIL SEL was built for a 0x%X-byte zhtw file, not 0x%X: build again"
                 % (_hdr_int("MOD_ZHTW_SIZE"), FILE_SIZE))
    # the tail magic's place and the lead range SEL and LIB were built with (the header's)
    if _hdr_int("MOD_ZHTW_TAIL") != TAIL_OFF:
        sys.exit("FAIL SEL was built for the tail magic at 0x%X, not 0x%X: build again"
                 % (_hdr_int("MOD_ZHTW_TAIL"), TAIL_OFF))
    if _hdr_int("MOD_ZHTW_LEADS") != len(LEADS):
        sys.exit("FAIL the overlays were built for %d lead bytes, not %d: build again"
                 % (_hdr_int("MOD_ZHTW_LEADS"), len(LEADS)))
    if _hdr_int("MOD_ZHTW_DEMOLOC") != DEMOLOC:
        sys.exit("FAIL SEL was built to put back loc 0x%X, not 0x%X: build again"
                 % (_hdr_int("MOD_ZHTW_DEMOLOC"), DEMOLOC))
    # the file, sector-aligned after MONSTER2's own records; a run before
    # left its file there: cut back to the header's sector count first
    m = _read(MON2, "rb")
    base = want * 2048
    if (len(m) % 2048 or len(m) < base or
            (len(m) > base and m[base + PAD:base + PAD + 4] != struct.pack("<I", MAGIC))):
        sys.exit("FAIL MONSTER2.BIN is %d sectors, SEL was built for %d: build again"
                 % (len(m) // 2048, want))
    # SEL loads the file to DEMO_KEY_PTR: the blob must land on the heap,
    # and the load goes through the ring at RING (below the heap)
    if DEMO_KEY_PTR + PAD != BLOB_ADDR:
        sys.exit("FAIL zhtw: DEMO_KEY_PTR 0x%X + PAD 0x%X != 0x%X"
                 % (DEMO_KEY_PTR, PAD, BLOB_ADDR))
    if _nm(DRA_ELF, "D_801EC000") != RING:
        sys.exit("FAIL D_801EC000 (the CD ring) is not at 0x%X: the zhtw load would hit it"
                 % RING)
    if _nm(DRA_ELF, "g_LbaBinDemokey") != DEMOKEY:
        sys.exit("FAIL g_LbaBinDemokey moved: fix DEMOKEY in build_zhtw.py")
    # always start from the linked output of dra.elf (never from the DRA.BIN a run before
    # translated): the result depends only on dra.elf and the TSV, however often the TSV changed
    linked = linked_dra()
    # SEL puts loc and size back as constants: they have to be DRA's own values
    loc, size = struct.unpack_from("<i4xi", linked, DEMOKEY - DRA_BASE)
    if loc != DEMOLOC:
        sys.exit("FAIL g_LbaBinDemokey's loc is 0x%X in DRA.BIN, SEL puts back 0x%X"
                 % (loc, DEMOLOC))
    if size != DEMO_SIZE:
        sys.exit("FAIL g_LbaBinDemokey's size is 0x%X in DRA.BIN, SEL puts back 0x%X"
                 % (size, DEMO_SIZE))
    addr, word0, word1 = dra_hook_info(linked)
    check_hook_words(word0, word1)
    # SEL's dialogue entry has SEL's g_Dialogue built in: SEL is linked by now; the dialogue draws
    # the codebook's narrow punctuation 8 dots wide (the plan's codes are the same codebook's)
    try:
        narrow = G.narrow_codes(codebook())
    except ValueError:
        narrow = None   # over the capacity: the plan below fails with the numbers
    code, install = blob_code(addr, word0, word1, _nm(SEL_ELF, "g_Dialogue"), narrow or ())
    # the overlays are read with the text an earlier run wrote put back (zhtw_extract)
    before = load_applied()
    p, files = _plan_tree(linked)
    if G.narrow_codes(p.codes) != narrow:
        fail("the plan's narrow punctuation codes are not the codebook's (zhtw_codebook)")
    names = speaker_zh()
    try:
        table = name_table(names, p.codes)
    except ValueError as err:
        fail(str(err))
    # no character at all (nothing translated): one empty cell, every code goes to the original function
    b = blob(p.chars, max(1, len(p.chars)), code, install, table)
    used = len(b)
    f = disc_file(b)
    want_dra = patched(linked, p.patches.get(DRA_REL, []))
    others = overlay_targets(p, files, before)
    cur_dra = _read(DRA_BIN, "rb")        # every read and check is done before the first write
    written = []
    if not monster2_has_blob(m, want, f):
        _write_atomic(MON2, m[:base] + f)
        written.append("MONSTER2.BIN")
    if cur_dra != want_dra:
        _write_atomic(DRA_BIN, want_dra)
        written.append("DRA.BIN")
    changed = [rel for rel, (cur, new) in others.items() if cur != new]
    # the state names what this run writes before it writes (zhtw_extract reads it back), and
    # keeps an earlier run's versions until every file is written
    _write_json(APPLIED, applied_state(p, before))
    for rel in changed:
        _write_atomic(os.path.join(ROOT, rel), others[rel][1])
    _write_json(APPLIED, applied_state(p))
    _write_json(EDITS, data_edits(p))
    if changed:
        written.append("%d overlay files" % len(changed))
    n_dra = p.count([DRA_REL])
    # build_disc.sh remakes the image unless the output starts with this
    if not written:
        print("already applied: zh-TW blob at MONSTER2 sector %d, %d DRA.BIN strings, %d strings"
              " in %d overlay files" % (want, n_dra, p.count() - n_dra, len(others)))
    else:
        print("zh-TW: %d characters, file %d bytes (blob %d used of %d) at MONSTER2 sector %d; "
              "DRA.BIN %d strings, %d strings in %d overlay files (written: %s)" % (
                  len(p.chars), len(f), used, BLOB_MAX, want, n_dra, p.count() - n_dra,
                  len(others), ", ".join(written)))
    # the blob's capacity (characters; after the first line, which the scripts read)
    cap = G.max_chars(BLOB_MAX, GLYPH_OFF, names)     # less the name table written after the cells
    print("ZHTW_CAPACITY=%d" % cap)
    print("zh-TW charset: %d used of %d (%d left)" % (len(p.chars), cap, cap - len(p.chars)))
    print("zh-TW speaker names: %d (%d-byte table after the cells): %s; code %d of %d bytes" % (
        len(names), len(table), ", ".join("%s %s" % kv for kv in sorted(names.items())),
        len(code), CODE_MAX))
    print("zh-TW strings: %s; %d translated rows not written" % (
        ", ".join("%s %d" % (k, v) for k, v in sorted(p.families.items(),
                                                     key=lambda kv: (kv[0][0], int(kv[0][1:])))),
        len(p.excluded)))
    unfit = ["%s (%s)" % (i, w.split("would not fit: ", 1)[1]) for i, w in p.excluded if "would not fit: " in w]
    if unfit:
        print("zh-TW check-only rows that would not fit: %s" % "; ".join(unfit))
    if p.midline:
        print("zh-TW dialogue: %d rows keep padding inside a line: %s" % (len(p.midline), ", ".join(p.midline)))
    if p.frames:
        print("zh-TW dialogue: %d rows' boxes take another time (frames, at most %d): %s" % (
            len(p.frames), DIALOGUE_FRAMES_MAX,
            ", ".join("%s %+d" % kv for kv in sorted(p.frames.items()))))
    for rel, v in sorted(p.data.items()):
        print("zh-TW data: %s" % ", ".join("%s 0x%X %s -> %s" % (os.path.basename(rel), off, old.hex(),
                                                                new.hex()) for off, old, new, _ in v))
    if p.hooks:
        print("zh-TW boss hooks (jal 0x%08X): %s" % (BOSS_DIALOG_ENTRY, ", ".join(
            "%s 0x%X" % (os.path.basename(rel)[:-4], v[0][0]) for rel, v in sorted(p.hooks.items()))))


def _s16(v):
    return v - 0x10000 if v & 0x8000 else v


@functools.lru_cache(None)
def retail_words(at, n):
    """n words at an offset of the retail BO5.BIN (ValueError if it is another file)"""
    with open(os.path.join(ROOT, RETAIL_BO5), "rb") as f:
        data = f.read()
    got = hashlib.sha256(data).hexdigest()
    if got != RETAIL_BO5_SHA256:
        raise ValueError("%s: sha256 %s, not the PS1 USA disc's" % (RETAIL_BO5, got))
    return struct.unpack_from("<%dI" % n, data, at)


def _hilo(hi, lo):
    """the address a lui (hi) and an addiu / load / store (lo) make"""
    return ((hi & 0xFFFF) << 16) + _s16(lo & 0xFFFF)


def _masked(words, at, pattern, masks):
    return all(words[at + i] & masks.get(i, 0xFFFFFFFF) == w & masks.get(i, 0xFFFFFFFF)
               for i, w in enumerate(pattern))


def boss_draw_sites(data):
    """(the file's words, the word indexes where BOSS_DRAW is, its relocated fields masked and its
    call word either jal MoveImage or the bosses' entry)"""
    n = len(data) // 4
    words = struct.unpack_from("<%dI" % n, data)
    calls = (jal(MOVE_IMAGE), jal(BOSS_DIALOG_ENTRY))
    draw = retail_words(*BOSS_DRAW)
    first = draw[0] & BOSS_DRAW_MASK.get(0, 0xFFFFFFFF)
    sites = [k for k in range(n - len(draw) + 1)
             if words[k] & 0xFFFF0000 == first and words[k + BOSS_CALL] in calls
             and _masked(words, k, draw, BOSS_DRAW_MASK)]
    return words, sites


def boss_hook(name, data):
    """A boss BIN's dialogue draw -> (offset of its jal MoveImage, that word, the word calling the
    bosses' entry, the Dialogue's address). The block must be there once, its relocated fields
    consistent (X 4 times the same, Y = X + 4, both j to one loop head, every address in the overlay
    area), and the loop head its skip path goes to must set s1 = the Dialogue (s4 = X - 0xA + 0x16,
    s1 = s4 - 22), read the byte through scriptCur (s1 + 0) and branch to this block: the entry's
    move a3, s1 then hands it the Dialogue at X - 0xA (scriptCur +0, nextCharX +0xA, timer +0x16,
    speed +0x17). ValueError naming the file otherwise, also when the call is already the entry's
    (the original is what is patched: the zh-TW state names a written word)."""
    words, sites = boss_draw_sites(data)
    if len(sites) != 1:
        raise ValueError("%s: the dialogue draw block is there %d times, not once" % (name, len(sites)))
    k = sites[0]
    w = words[k:k + BOSS_DRAW[1]]
    at = OVERLAY_START + 4 * k
    xs = {_hilo(w[a], w[b]) for a, b in ((11, 12), (24, 25), (41, 42), (45, 46))}
    if len(xs) != 1:
        raise ValueError("%s: nextCharX at %s, not one address" % (name, " ".join("0x%08X" % x for x in sorted(xs))))
    x = xs.pop()
    d = x - 0xA
    if _hilo(w[26], w[27]) != x + 4:
        raise ValueError("%s: nextCharY 0x%08X is not nextCharX 0x%08X + 4" % (name, _hilo(w[26], w[27]), x))
    jumps = {0x80000000 | (w[i] & 0x03FFFFFF) << 2 for i in (16, 47)}
    if len(jumps) != 1:
        raise ValueError("%s: the block's two j go to different places" % name)
    loop = at + 4 * 4 + 4 * _s16(w[3] & 0xFFFF)      # bnez at word 3: its delay slot + the offset
    skip = _hilo(w[0], w[1])
    for what, a in (("the Dialogue", d), ("the skip flag", skip), ("the loop head", loop),
                    ("the j target", min(jumps))):
        if not OVERLAY_START <= a < OVERLAY_END:
            raise ValueError("%s: %s 0x%08X is outside the overlay area" % (name, what, a))
    head = (loop - OVERLAY_START) // 4 - BOSS_LOOP_HEAD
    pattern = retail_words(*BOSS_LOOP)
    if (head < 0 or head + len(pattern) > len(words)
            or not _masked(words, head, pattern, BOSS_LOOP_MASK)):
        raise ValueError("%s: the loop head at 0x%08X is not the one that sets s1 and reads the byte"
                         % (name, loop))
    lw = words[head:head + len(pattern)]
    if _hilo(lw[0], lw[1]) != d + 0x16:
        raise ValueError("%s: s4 = 0x%08X, not the Dialogue 0x%08X (nextCharX - 0xA) + 0x16"
                         % (name, _hilo(lw[0], lw[1]), d))
    if _hilo(lw[9], lw[10]) != skip:
        raise ValueError("%s: the loop head reads another skip flag" % name)
    to = OVERLAY_START + 4 * (head + 22) + 4 + 4 * _s16(lw[22] & 0xFFFF)
    if to != at:
        raise ValueError("%s: the byte dispatch goes to 0x%08X, not the block 0x%08X" % (name, to, at))
    if w[BOSS_CALL] != jal(MOVE_IMAGE):
        # the BIN is stripped from its ELF (build.ninja: build/us/<it>.BIN: psx-strip) with the
        # jal MoveImage; BO6RIC2 is copied from BO6.BIN by build_disc.sh
        src = "BO6.BIN and BO6RIC2.BIN" if name in ("BO6", "BO6RIC2") else name + ".BIN"
        raise ValueError("%s: the draw already calls 0x%08X at 0x%X, and the zh-TW state does not say"
                         " so (the state was lost or reset): delete build/us/%s and run build_disc.sh"
                         " again (it strips them from their ELF anew, with the original call)"
                         % (name, BOSS_DIALOG_ENTRY, 4 * (k + BOSS_CALL), src))
    return (4 * (k + BOSS_CALL), struct.pack("<I", w[BOSS_CALL]),
            struct.pack("<I", jal(BOSS_DIALOG_ENTRY)), d)


def _imm(pattern, at, value):
    """pattern with the 16-bit immediate of its word at replaced by value"""
    return pattern[:at] + (pattern[at] & 0xFFFF0000 | value,) + pattern[at + 1:]


def boss_layout_sites(data):
    """{"line spacing" / "scroll": [(word index of the constant, its immediate)]} of a boss BIN: the
    BOSS_SPACING / BOSS_SCROLL words with the retail constant (12, 6) or the zh-TW one (14, 7)"""
    n = len(data) // 4
    words = struct.unpack_from("<%dI" % n, data)
    out = {}
    for what, pat, at, mask, vals in (
            ("line spacing", retail_words(*BOSS_SPACING), BOSS_SPACING_AT, {}, (12, LINE_SPACING)),
            ("scroll", retail_words(*BOSS_SCROLL), BOSS_SCROLL_AT, BOSS_SCROLL_MASK, (6, SCROLL_FRAMES))):
        out[what] = [(k + at, words[k + at] & 0xFFFF) for v in vals
                     for k in range(n - len(pat) + 1)
                     if words[k] & mask.get(0, 0xFFFFFFFF) == pat[0] & mask.get(0, 0xFFFFFFFF)
                     and _masked(words, k, _imm(pat, at, v), mask)]
    return out


def boss_layout(name, data, d):
    """A boss BIN's two layout constants -> [(offset, the word, the word with the zh-TW value,
    "layout.<name>.spacing"), (..., "layout.<name>.scroll")]: BOSS_SPACING's 12 -> LINE_SPACING and
    BOSS_SCROLL's 6 -> SCROLL_FRAMES, each found once, the scroll's timer read (lui / lh) the
    Dialogue's portraitAnimTimer (d, boss_hook's Dialogue, + 0x10). ValueError naming the file
    otherwise, also when a constant is already the zh-TW one (as boss_hook's call)."""
    sites = boss_layout_sites(data)
    words = struct.unpack_from("<%dI" % (len(data) // 4), data)
    out = []
    for what, rid, new, at in (("line spacing", "spacing", LINE_SPACING, BOSS_SPACING_AT),
                               ("scroll", "scroll", SCROLL_FRAMES, BOSS_SCROLL_AT)):
        got = sites[what]
        if len(got) != 1:
            raise ValueError("%s: the %s constant is there %d times, not once" % (name, what, len(got)))
        k, v = got[0]
        if v == new:
            raise ValueError("%s: the %s constant is already %d at 0x%X, and the zh-TW state does not"
                             " say so (the state was lost or reset): delete build/us/%s.BIN and run"
                             " build_disc.sh again" % (name, what, v, 4 * k, name))
        if what == "scroll" and _hilo(words[k - 3], words[k - 2]) != d + 0x10:
            raise ValueError("%s: the scroll reads 0x%08X, not the Dialogue's portraitAnimTimer 0x%08X"
                             % (name, _hilo(words[k - 3], words[k - 2]), d + 0x10))
        out.append((4 * k, struct.pack("<I", words[k]),
                    struct.pack("<I", words[k] & 0xFFFF0000 | new), "layout.%s.%s" % (name, rid)))
    return out


def boss_hooks(files):
    """{file: [(offset, jal MoveImage, jal the bosses' entry, "hook.<name>"), then boss_layout's two
    constants]} of BOSS_HOOKS, read through files (the extraction's reader: a word an earlier run
    patched is read back as it was); any boss_hook / boss_layout error: one FAIL line naming every
    file"""
    out, bad = {}, []
    for name in sorted(BOSS_HOOKS):
        rel = "build/us/%s.BIN" % name
        try:
            data = files.get(rel)
            off, old, new, d = boss_hook(name, data)
            layout = boss_layout(name, data, d)
        except (ValueError, OSError) as err:
            bad.append(str(err))
            continue
        out[rel] = [(off, old, new, "hook." + name)] + layout
    if bad:
        sys.exit("FAIL zhtw boss hook: %s" % "; ".join(bad))
    return out


def dialogue_map(name):
    """the link map of an ALL_HOOKS overlay (build/us/<it>.map; its BSS_END is <basename>_BSS_END)"""
    if name in HOOK_MAPS:
        return HOOK_MAPS[name]
    return ("bo" if name == "MAR" or name in BOSS_HOOKS else "st") + name.lower()


def dialogue_hooks(bins, maps, hooks=None):
    """bins: BIN name -> its bytes, maps: BIN name -> its link map's text, for hooks (name -> entry;
    default DIALOGUE_HOOKS). Each BIN must hold exactly one jal to its entry (on a word boundary),
    and the overlay must end (BSS included) by OVERLAY_END. Returns (errors, bytes left by name)."""
    errors, rooms = [], {}
    for name, entry in sorted((DIALOGUE_HOOKS if hooks is None else hooks).items()):
        data = bins[name]
        word = struct.pack("<I", jal(entry))
        n = sum(1 for i in range(0, len(data) - 3, 4) if data[i:i + 4] == word)
        if n != 1:
            errors.append("%s.BIN calls the dialogue entry 0x%08X %d times, not once"
                          % (name, entry, n))
        sym = os.path.basename(dialogue_map(name))
        m = re.search(r"0x([0-9a-f]+)\s+%s_BSS_END = " % sym, maps[name])
        if not m:
            errors.append("%s: no %s_BSS_END in its map" % (name, sym))
            continue
        rooms[name] = OVERLAY_END - int(m[1], 16)
        if rooms[name] < 0:
            errors.append("%s: the overlay ends at 0x%s, past 0x%08X" % (name, m[1], OVERLAY_END))
    return errors, rooms


def name_hooks(bins, names=None):
    """bins: BIN name -> its bytes; names: BIN name -> its name entry (default NAME_HOOKS). A BIN of
    names must hold exactly one jal to its entry (on a word boundary), and none to the other name
    entry (NAME_ENTRIES); any other BIN none. Error lines."""
    errors = []
    names = NAME_HOOKS if names is None else names
    for name, data in sorted(bins.items()):
        for entry in NAME_ENTRIES:
            word = struct.pack("<I", jal(entry))
            n = sum(1 for i in range(0, len(data) - 3, 4) if data[i:i + 4] == word)
            want = 1 if names.get(name) == entry else 0
            if n != want:
                errors.append("%s.BIN calls the name entry 0x%08X %d times, not %d" % (name, entry, n, want))
    return errors


def check_dialogue_hooks():
    """dialogue_hooks and name_hooks on build/us for ALL_HOOKS: FAIL (exit 1) on an error, else OK
    lines (the overlays with source, the bosses patched by --apply, the copies, the names)"""
    bins = {n: _read(os.path.join(BUS, n + ".BIN"), "rb") for n in ALL_HOOKS}
    maps = {n: _read(os.path.join(BUS, dialogue_map(n) + ".map")) for n in ALL_HOOKS}
    errors, rooms = dialogue_hooks(bins, maps, ALL_HOOKS)
    errors += name_hooks(bins)
    for e in errors:
        print("FAIL dialogue hook: " + e)
    if errors:
        sys.exit(1)
    for title, names in (("dialogue hooks", DIALOGUE_HOOKS), ("boss dialogue hooks", BOSS_HOOKS),
                         ("copies' dialogue hooks", COPY_HOOKS)):
        print("OK   %s: %d overlays call the block once (%s); bytes left: %s" % (
            title, len(names),
            ", ".join("0x%08X %s" % (e, " ".join(sorted(n for n in names if names[n] == e)))
                      for e in sorted(set(names.values()))),
            ", ".join("%s %d" % (n.lower(), rooms[n]) for n in sorted(names, key=rooms.get))))
    rest = sorted(n for n in ALL_HOOKS if n not in NAME_HOOKS)
    print("OK   name hooks: %d overlays call a name entry once (%s)%s" % (
        len(NAME_HOOKS), ", ".join("0x%08X %s" % (e, " ".join(sorted(n for n in NAME_HOOKS if NAME_HOOKS[n] == e)))
                                   for e in NAME_ENTRIES),
        ", %s none" % " ".join(rest) if rest else ""))


TOP_COAT_WORDS = 231   # mod_ric2.h MOD_TOP_RIC2_WORDS (build_topric2.py WORDS)


def top_coat_error(top, map_text):
    """None when TOP.BIN's g_ModTopRic2 (map_text: sttop.map) holds anything; else what is wrong
    (the linker leaves it all zero: build_topric2.py fills it after the last link)"""
    m = re.search(r"^\s+0x([0-9a-f]+)\s+g_ModTopRic2\s*$", map_text, re.M)
    if not m:
        return "no g_ModTopRic2 in sttop.map"
    at = int(m[1], 16) - OVERLAY_START
    if at + 4 * TOP_COAT_WORDS > len(top):
        return "g_ModTopRic2 0x%s ends past TOP.BIN's %d bytes" % (m[1][-8:], len(top))
    if not any(top[at:at + 4 * TOP_COAT_WORDS]):
        return "g_ModTopRic2 0x%08X (%d bytes) is all zero: run build_topric2.py" % (
            int(m[1], 16), 4 * TOP_COAT_WORDS)
    return None


def check_top_coat():
    """top_coat_error on build/us: FAIL (exit 1), else one OK line. Both builds have the coat."""
    top = _read(os.path.join(BUS, "TOP.BIN"), "rb")
    text = _read(os.path.join(BUS, "sttop.map"))
    err = top_coat_error(top, text)
    if err:
        print("FAIL TOP coat: " + err)
        sys.exit(1)
    at = int(re.search(r"^\s+0x([0-9a-f]+)\s+g_ModTopRic2\s*$", text, re.M)[1], 16)
    block = top[at - OVERLAY_START:at - OVERLAY_START + 4 * TOP_COAT_WORDS]
    print("OK   TOP coat: g_ModTopRic2 0x%08X, %d of %d bytes set" % (
        at, sum(1 for b in block if b), len(block)))


ENTRIES = (DIALOG_ENTRY, MENU_ENTRY, PASS_ENTRY, SEL_DIALOG_ENTRY, BOSS_DIALOG_ENTRY, DIALOG3_ENTRY,
           NAME_ENTRY, SEL_NAME_ENTRY, POPUP_ENTRY, SHOP_CELL_ENTRY)


def off_leftovers(applied, bins):
    """MOD_ZHTW off: what a zh-TW run left behind -> error lines. applied: the zh-TW state
    (APPLIED: restore_originals empties it once every file has its original back); bins: BIN name
    -> its bytes (None: missing). A file the state still names, a missing BIN, a jal to any
    block entry (ENTRIES) on a word boundary of a BIN, and a boss (BOSS_HOOKS) whose layout constant
    is the zh-TW one (boss_layout_sites)."""
    errors = []
    for rel, ranges in sorted(applied.items()):
        if ranges:
            errors.append("the zh-TW state still names %d written ranges of %s (not put back)"
                          % (len(ranges), rel))
    words = {struct.pack("<I", jal(e)): e for e in ENTRIES}
    zh_value = {"line spacing": LINE_SPACING, "scroll": SCROLL_FRAMES}
    for name, data in sorted(bins.items()):
        if data is None:
            errors.append("build/us/%s.BIN missing" % name)
            continue
        for i in range(0, len(data) - 3, 4):
            e = words.get(data[i:i + 4])
            if e is not None:
                errors.append("%s.BIN calls the zh-TW block 0x%08X at 0x%X" % (name, e, i))
        if name in BOSS_HOOKS:
            for what, got in sorted(boss_layout_sites(data).items()):
                for k, v in got:
                    if v == zh_value[what]:
                        errors.append("%s.BIN has the zh-TW %s constant %d at 0x%X" % (name, what, v, 4 * k))
    return errors


def check_off():
    """off_leftovers on build/us for every BIN a zh-TW build puts a call into (ALL_HOOKS): FAIL
    (exit 1) on any, else one OK line. Reads only."""
    bins = {}
    for n in ALL_HOOKS:
        p = os.path.join(BUS, n + ".BIN")
        bins[n] = _read(p, "rb") if os.path.exists(p) else None
    errors = off_leftovers(load_applied(), bins)
    for e in errors:
        print("FAIL zh-TW off: " + e)
    if errors:
        sys.exit(1)
    print("OK   zh-TW off: the state names no written range; %d overlays call no block entry (%s)"
          % (len(bins), " ".join(sorted(n.lower() for n in bins))))


def sel_dialogue_of(code):
    """The g_Dialogue address SEL's entry (SEL_DIALOG_ENTRY) puts in a3, read from the block's code
    (bytes from CODE_ADDR): j to a tail, lui a3, hi in its delay slot; at the tail j, then addiu a3,
    a3, lo in that delay slot (zhtw_blob.c). ValueError when the words are not that."""
    def word(addr):
        at = addr - CODE_ADDR
        if not 0 <= at <= len(code) - 4:
            raise ValueError("0x%08X is outside the block's code" % addr)
        return struct.unpack_from("<I", code, at)[0]
    first, lui = word(SEL_DIALOG_ENTRY), word(SEL_DIALOG_ENTRY + 4)
    if first >> 26 != 2 or lui >> 16 != 0x3C07:
        raise ValueError("SEL's entry 0x%08X is 0x%08X 0x%08X, not j / lui a3"
                         % (SEL_DIALOG_ENTRY, first, lui))
    tail = (CODE_ADDR & 0xF0000000) | (first & 0x03FFFFFF) << 2
    j, addiu = word(tail), word(tail + 4)
    if j >> 26 != 2 or addiu >> 16 != 0x24E7:
        raise ValueError("SEL's entry's tail 0x%08X is 0x%08X 0x%08X, not j / addiu a3, a3"
                         % (tail, j, addiu))
    return _hilo(lui, addiu) & 0xFFFFFFFF


MOVE_A1_A0 = (0x00802821, 0x00802825)   # move a1, a0 (addu / or with zero)


def sel_name_of(code):
    """The address SEL's name entry (SEL_NAME_ENTRY) reads the name's primIndex from: move a1, a0
    (the caller's where: ZhtwName's second argument), lui a0, j ZhtwName, lw a0, (a0) in its delay
    slot (zhtw_blob.c; SEL's g_Dialogue + 0x34, its primIndex[1]). ValueError when the words are
    not that."""
    at = SEL_NAME_ENTRY - CODE_ADDR
    if not 0 <= at <= len(code) - 16:
        raise ValueError("0x%08X is outside the block's code" % SEL_NAME_ENTRY)
    move, lui, j, lw = struct.unpack_from("<4I", code, at)
    if move not in MOVE_A1_A0:
        raise ValueError("SEL's name entry 0x%08X starts 0x%08X, not move a1, a0 (the where)"
                         % (SEL_NAME_ENTRY, move))
    if lui >> 16 != 0x3C04 or j >> 26 != 2 or lw >> 16 != 0x8C84:
        raise ValueError("SEL's name entry 0x%08X is 0x%08X 0x%08X 0x%08X, not lui a0 / j / lw a0, (a0)"
                         % (SEL_NAME_ENTRY, lui, j, lw))
    return _hilo(lui, lw) & 0xFFFFFFFF


def check_sel_dialogue():
    """The g_Dialogue address in the block on the disc (MONSTER2.BIN from MOD_ZHTW_SECTOR) must be
    stsel.elf's: SEL relinked after --apply (its g_Dialogue moved) would have the entry write the
    dialogue state somewhere else. FAIL (exit 1), else one OK line."""
    m = _read(MON2, "rb")
    base = _hdr_int("MOD_ZHTW_SECTOR") * 2048 + PAD
    if m[base:base + 4] != struct.pack("<I", MAGIC):
        print("FAIL SEL dialogue: no zh-TW block in MONSTER2.BIN at 0x%X" % base)
        sys.exit(1)
    try:
        got = sel_dialogue_of(m[base + CODE_OFF:base + CODE_OFF + CODE_MAX])
    except ValueError as err:
        print("FAIL SEL dialogue: %s" % err)
        sys.exit(1)
    want = _nm(SEL_ELF, "g_Dialogue")
    if got != want:
        print("FAIL SEL dialogue: the block's entry 0x%08X has g_Dialogue 0x%08X, stsel.elf 0x%08X:"
              " run build_zhtw.py --apply again" % (SEL_DIALOG_ENTRY, got, want))
        sys.exit(1)
    try:
        name_at = sel_name_of(m[base + CODE_OFF:base + CODE_OFF + CODE_MAX])
    except ValueError as err:
        print("FAIL SEL dialogue: %s" % err)
        sys.exit(1)
    if name_at != want + 0x34:
        print("FAIL SEL dialogue: the block's name entry 0x%08X reads 0x%08X, not stsel.elf's"
              " g_Dialogue.primIndex[1] 0x%08X: run build_zhtw.py --apply again"
              % (SEL_NAME_ENTRY, name_at, want + 0x34))
        sys.exit(1)
    print("OK   SEL dialogue: the block's entry 0x%08X has stsel.elf's g_Dialogue 0x%08X, its name"
          " entry 0x%08X reads its primIndex[1] 0x%08X" % (SEL_DIALOG_ENTRY, got, SEL_NAME_ENTRY, name_at))


# the other dubs' scripts (psp_script.py): each overlay's generated mod_psp_script.h has the map
# retail script address -> its copy that SetCutsceneScript plays instead (ModPspScript): g_ModJpMap
# first while the JP dub is on, then g_ModPspMap (MOD_PSP_DUB_ON: any dub but the PS1 one)
_DUB_MAP_RE = re.compile(r"g_Mod(Psp|Jp)Map\[\]\[2\] = \{(.*?)\n\};", re.S)
_DUB_ENTRY_RE = re.compile(r"\{\s*(?:\(u8\s*\*\)\s*(0x[0-9A-Fa-f]+)|(\w+))\s*,\s*(\w+)\s*(?:\+\s*(\d+))?\s*\}")


def dub_maps(text, sym):
    """{"Psp": {retail address: copy address}, "Jp": {...}} of a mod_psp_script.h's text (no map:
    not there); sym(name) -> a symbol's address (KeyError when it has none)"""
    out = {}
    for which, body in _DUB_MAP_RE.findall(text):
        m = out.setdefault(which, {})
        for hexa, name, copy, plus in _DUB_ENTRY_RE.findall(body):
            m[int(hexa, 16) if hexa else sym(name)] = sym(copy) + int(plus or 0)
    return out


def dub_copy_errors(scripts, written, maps, dub_on):
    """scripts: file -> offsets of the scripts dialogue is written into; written: file -> [(offset,
    length)] of the bytes written; maps: file -> dub_maps (None: the overlay's header missing);
    dub_on: the build's dub toggle (build_disc.sh's MOD_PSP_DUB, default 1).
    Error lines: a script the PSP dub, or the JP dub, would play as it is (no copy for its address:
    the player would see the translation with that dub), a copy that starts inside written bytes,
    a header with no map at all while dub_on (its overlay would have no dub copies). With the
    toggle off (MOD_PSP_DUB=0: psp_script.py --off) a header has no map: nothing to check there."""
    errors = []
    for rel in sorted(scripts):
        m = maps.get(rel)
        if m is None:
            errors.append("%s: no mod_psp_script.h" % rel)
            continue
        if not m:
            if dub_on:
                errors.append("%s: its mod_psp_script.h has no dub map, but the build's dub toggle is"
                              " on (MOD_PSP_DUB=1): with the PSP or JP dub the translation would show"
                              % rel)
            continue
        psp, jp = m.get("Psp", {}), m.get("Jp", {})
        for off in sorted(scripts[rel]):
            addr = OVERLAY_START + off
            for dub, copy in (("PSP", psp.get(addr)), ("JP", jp.get(addr, psp.get(addr)))):
                if copy is None:
                    errors.append("%s: the script at 0x%08X has no %s copy: with that dub the"
                                  " translation would show" % (rel, addr, dub))
                elif any(o <= copy - OVERLAY_START < o + n for o, n in written.get(rel, ())):
                    errors.append("%s: the %s copy of the script at 0x%08X, 0x%08X, starts inside"
                                  " written bytes" % (rel, dub, addr, copy))
    return errors


def check_dub_copies(p):
    """dub_copy_errors on this tree (each dialogue overlay's src/<st|boss>/<x>/mod_psp_script.h,
    its symbols from its link map; the copies of an overlay, BO6RIC2, share its source's): FAIL
    (exit 1), else one OK line"""
    maps = {}
    scripts = {rel: offs for rel, offs in p.scripts.items() if rel not in DIALOGUE_COPIES}
    for rel in scripts:
        name = os.path.basename(rel)[:-4]
        stem = dialogue_map(name)
        hdr = os.path.join(ROOT, "src", "boss" if stem.startswith("bo") else "st", stem[2:],
                           "mod_psp_script.h")
        if not os.path.exists(hdr):
            maps[rel] = None
            continue
        text = _read(os.path.join(BUS, stem + ".map"))

        def sym(n, text=text):
            m = re.search(r"^\s+0x([0-9a-f]+)\s+%s\s*$" % re.escape(n), text, re.M)
            if not m:
                raise KeyError("%s not in %s.map" % (n, stem))
            return int(m[1], 16) & 0xFFFFFFFF
        try:
            maps[rel] = dub_maps(_read(hdr), sym)
        except KeyError as err:
            print("FAIL dub copies: %s" % err.args[0])
            sys.exit(1)
    errors = dub_copy_errors(scripts, {rel: [(o, len(old)) for o, old, _, _ in v]
                                       for rel, v in p.patches.items()}, maps,
                             os.environ.get("MOD_PSP_DUB", "1") == "1")
    for e in errors:
        print("FAIL dub copies: " + e)
    if errors:
        sys.exit(1)
    toggled = [rel for rel in scripts if maps[rel]]
    print("OK   dub copies: %d scripts in %d overlays have a PSP and a JP copy outside the written"
          " bytes%s" % (sum(len(scripts[r]) for r in toggled), len(toggled),
                        "; %d overlays have no dub toggle" % (len(scripts) - len(toggled))
                        if len(toggled) < len(scripts) else ""))


def decode_dialogue(b, codes):
    """A dialogue run's bytes -> its text: a custom code the character codes gives it (codes:
    character -> code), a space " ", an op "{XX..}" (upper-case hex with its arguments). ValueError on
    anything else (an English byte, a code no character has, a code cut short)."""
    chars = {v: k for k, v in codes.items()}
    out = []
    for kind, v in dialogue_items(b):
        if kind == "op":
            out.append("{%s}" % v.hex().upper())
        elif kind == "sp":
            out.append(" ")
        elif kind == "zh" and int.from_bytes(v, "big") in chars:
            out.append(chars[int.from_bytes(v, "big")])
        else:
            raise ValueError("byte(s) %s are no character of the codebook" % v.hex().upper())
    return "".join(out)


def decoded_errors(p, strings, codes, read):
    """The dialogue (DIALOGUE families) as the overlays hold it -> error lines: each written run, read
    back (read(file) -> its bytes) over its original's own bytes and decoded with codes
    (G.zhtw_codebook: the codes psp_script.py uses too), must be the translation of strings, its
    padding spaces aside (the spaces may only be more)"""
    errors = []
    for rel, v in sorted(p.patches.items()):
        data = None
        for off, old, _, rid in v:
            if rid.split(".")[0] not in DIALOGUE:
                continue
            data = read(rel) if data is None else data
            try:
                text = decode_dialogue(data[off:off + len(old)], codes)
            except ValueError as err:
                errors.append("%s 0x%X %s: %s" % (rel, off, rid, err))
                continue
            # (the translation's escapes one op each, as decode_dialogue writes them)
            zh = "".join("".join("{%s}" % b.hex().upper() for _, b in dialogue_items(u)) if k == "esc"
                         else u for k, u in units(strings[rid]))
            if text.replace(" ", "") != zh.replace(" ", "") or text.count(" ") < zh.count(" "):
                errors.append("%s 0x%X %s: reads back as %r, not %r" % (rel, off, rid, text, zh))
    return errors


def check():
    """TOP's coat must be there (check_top_coat, in both builds). With MOD_ZHTW off: no zh-TW run
    may have left anything (check_off: the state empty, no call into the block). With MOD_ZHTW=1:
    DRA.BIN must equal the linked output of dra.elf with the translations written over it, and
    every overlay file the translations go into must hold them (replaces check_no_dirt.sh); the
    overlays' dialogue draws must call the block (check_dialogue_hooks), SEL's entry must have
    stsel.elf's g_Dialogue (check_sel_dialogue), and every script dialogue is written into must
    have its PSP and JP copies (check_dub_copies)."""
    check_top_coat()
    if os.environ.get("MOD_ZHTW") != "1":
        check_off()
        return
    linked = linked_dra()
    p, files = _plan_tree(linked)
    want = patched(linked, p.patches.get(DRA_REL, []))
    at = first_diff(want, _read(DRA_BIN, "rb"))
    if at is not None:
        print("FAIL DRA.BIN differs from dra.elf + zhtw strings at 0x%X" % at)
        sys.exit(1)
    n = p.count([DRA_REL])
    print("OK   DRA.BIN matches dra.elf + zhtw strings (%d patches)" % n)
    others = overlay_targets(p, files, load_applied())
    for rel, (cur, new) in others.items():
        at = first_diff(new, cur)
        if at is not None:
            print("FAIL %s differs from its original + zhtw strings at 0x%X" % (rel, at))
            sys.exit(1)
    print("OK   %d overlay files match their original + zhtw strings (%d patches)"
          % (len(others), p.count() - n))
    # the codes move when a character is added: the dialogue read back with the shared codebook
    try:
        codes = codebook()
    except ValueError as err:
        fail(str(err))
    strings = read_strings(families=WRITTEN)
    errors = decoded_errors(p, strings, codes, lambda rel: _read(os.path.join(ROOT, rel), "rb"))
    for e in errors:
        print("FAIL dialogue read back: " + e)
    if errors:
        sys.exit(1)
    print("OK   dialogue read back: %d runs decode (zhtw_codebook, %d characters) to their translation,"
          " each in its original's bytes" % (
              sum(1 for v in p.patches.values() for *_, rid in v if rid.split(".")[0] in DIALOGUE),
              len(codes)))
    dialogue = {rel: sum(1 for *_, rid in v if rid.split(".")[0] in DIALOGUE)
                for rel, v in p.patches.items()}
    print("OK   dialogue: %d pieces (%s) in %d overlay files" % (
        sum(dialogue.values()), ", ".join("%s %s" % kv for kv in DIALOGUE.items()),
        sum(1 for v in dialogue.values() if v)))
    ids = {rid for v in p.patches.values() for *_, rid in v if rid.split(".")[0] in DIALOGUE}
    print("OK   dialogue time: %d rows take the original's frames, %d within %d (largest %d)"
          % (len(ids) - len(p.frames), len(p.frames), DIALOGUE_FRAMES_MAX,
             max([abs(v) for v in p.frames.values()] or [0])))
    check_dialogue_hooks()
    check_sel_dialogue()
    check_dub_copies(p)
    check_sel_menu_text(codes, strings)


def check_sel_menu_text(codes, strings):
    """SEL's menu text, made at --header time, is the codebook's now: the header
    on disk is sel_menu_text's, and SEL.BIN holds its two byte arrays (the codes move when a
    character is added: a stale one would draw other characters)"""
    try:
        text, fixed, dub = sel_menu_text(codes, strings)
    except ValueError as err:
        fail("mod_dub_text_zhtw.h: %s" % err)
    if not os.path.exists(SEL_MENU_ZHTW) or _read(SEL_MENU_ZHTW) != text:
        print("FAIL %s is not this codebook's: build again" % os.path.relpath(SEL_MENU_ZHTW, ROOT))
        sys.exit(1)
    sel = _read(os.path.join(ROOT, SEL_REL), "rb")
    for sym, want in (("g_ModFixedTextBytes", fixed), ("g_ModDubTextBytes", dub)):
        at = _nm(SEL_ELF, sym) - SEL_BASE
        if sel[at:at + len(want)] != want:
            print("FAIL SEL.BIN's %s is not mod_dub_text_zhtw.h's: build again" % sym)
            sys.exit(1)
    print("OK   SEL menu text: %d fixed and %d Dub-row bytes in SEL.BIN are the codebook's"
          % (len(fixed), len(dub)))


if __name__ == "__main__":
    {"--header": header, "--apply": apply, "--check": check}[sys.argv[1]]()
