// SOTN Ultimate zh-TW: the code of the heap block (0x801F0000; this code
// from 0x801F0010, right after the header). DRA's func_80106A28 (a
// character's bitmap, from the Kanji ROM) starts with a jump to the entry
// below: the custom codes (0x8540 up to the header's end value) whose glyph
// cell is not empty, kinds 0, 1 and 3, get a 12x12 glyph from the block;
// anything else (a code in that range with an empty cell too: the reserved
// codes) runs the function as it was. Built by
// mods/sotn-ultimate/tools/build_zhtw.py, which passes ZHTW_FUNC (the
// function's address), ZHTW_ORIG0 / ZHTW_ORIG1 (its first two instruction
// words), ZHTW_SEL_DIALOGUE (SEL's g_Dialogue), ZHTW_NARROW (the codes
// of the punctuation the dialogue draws narrow), ZHTW_PRIM_BUF (g_PrimBuf)
// and ZHTW_STATUS_FLAGS (MOD_STATUS_FLAGS' address: the dub flags), and for
// the menu (ZhtwMenuStr) DRA's ZHTW_MENU_DRAW_IMG / ZHTW_MENU_DRAW_CHAR /
// ZHTW_MENU_TPAGE (MenuDrawImg, MenuDrawChar, func_800F53D4), ZHTW_MENU_BATCH
// / ZHTW_MENU_COLOR (D_80137614, D_8013784C), ZHTW_TIMER (g_Timer) and
// ZHTW_MENU_CACHE (g_ModDub.zhtwMenu), and for the popup (ZhtwPopup)
// ZHTW_POPUP_TIMER (unkGraphicsStruct.BottomCornerTextTimer; its
// BottomCornerTextPrims the next word). The code area is 0x10-0x1010
// (build_zhtw.py CODE_MAX); the glyph cells follow it, then the speakers'
// name table (ZhtwName).
typedef unsigned int u32;
typedef int s32;
typedef unsigned short u16;
typedef unsigned char u8;

#define BLOB ((const u8*)0x801F0000)
#define OUT ((u8*)0x80137EF8) // D_80137EF8: 16 rows of 6 bytes
#define MOVE_IMAGE ((void (*)(void*, s32, s32))0x80012BEC) // MoveImage (SLUS)
#define LOAD_IMAGE ((void (*)(short*, u8*))0x80012B24)     // LoadImage (SLUS)
#define DRAW_SYNC ((s32 (*)(s32))0x8001290C)               // DrawSync (SLUS)
#define SCRIPT(d) (*(u8**)(d))
#define PRIM_BUF ((u8*)ZHTW_PRIM_BUF)
#define NEXT(p) (*(u8**)(p))
#define DUB_FLAGS (*(volatile u8*)ZHTW_STATUS_FLAGS)
#define MENU_CACHE ((MenuCache*)ZHTW_MENU_CACHE)
#define TIMER (*(volatile u32*)ZHTW_TIMER)
#define MENU_BATCH (*(s32*)ZHTW_MENU_BATCH)
#define MENU_COLOR (*(s32*)ZHTW_MENU_COLOR)
#define MENU_DRAW_IMG                                                          \
    ((void (*)(void*, s32, s32, s32, u32, s32, s32, s32, s32, s32, s32))       \
         ZHTW_MENU_DRAW_IMG)
#define MENU_DRAW_CHAR ((void (*)(s32, s32, s32, void*))ZHTW_MENU_DRAW_CHAR)
#define MENU_TPAGE_FN ((void (*)(s32, s32))ZHTW_MENU_TPAGE)
#define POPUP_TIMER (*(volatile s32*)ZHTW_POPUP_TIMER)
#define POPUP_PRIMS (*(volatile s32*)(ZHTW_POPUP_TIMER + 4))
#define HDR16 ((const u16*)BLOB) // [2] count, [4] end, [5] glyphs
#define HOOK 0x801F0010
#define FIRST_CODE 0x8540 // slot 0
#define TRAILS 189        // slots a lead byte: trail bytes 0x40-0xFC
// the lead bytes: 0x85 up, ZHTW_LEADS of them (build_zhtw.py passes
// zhtw_glyphs.LEAD_COUNT, from the block's size; was 9, 0x85-0x8D)
#ifndef ZHTW_LEADS
#error "ZHTW_LEADS: build_zhtw.py passes the lead bytes' count"
#endif
#define CELL_BYTES 18     // 12 rows of 12 bits
#define OUT_BYTES 96
#define FLUSH_CACHE ((void (*)(void))0x800192CC)
// Kind 1 (14 rows of 3 words, then 6 zero words): the glyph's first row
#define ZHTW_ROW_KIND1 1
#if ZHTW_ROW_KIND1 < 0 || ZHTW_ROW_KIND1 + 12 > 14
#error "ZHTW_ROW_KIND1: 12 rows have to fit kind 1's 14"
#endif

#define STR_(x) #x
#define STR(x) STR_(x)

// The entry (first in the block's code): a0 the code (its low 16 bits),
// a1 the kind (its low 16 bits). A code in the custom range of kind 0, 1
// or 3 calls ZhtwGlyph (a1 = the kind as a u16) from a frame of its own
// that keeps ra / a0 / a1; a glyph drawn (v0 != 0) returns v0 to the
// caller. Anything else (outside the range, another kind, or a code
// ZhtwGlyph has no glyph for) leaves with sp, ra, a0 and a1 as they came
// (only t0-t9 / v0 / v1 / a2 / a3 changed: the function's scratch registers),
// runs the two replaced words and goes on at the function's third.
// Then, at fixed addresses (build_zhtw.py checks them), the entries the
// overlays' 8x8 paths call. The cutscene dialogue's, each called where the
// overlay called MoveImage(rect, x, y) for a character (ZhtwDialogMove below):
//   0x801F0088  a3 = the overlay's Dialogue (the stages with source, MAR)
//   0x801F00A0  SEL (no room for a 4th argument): a3 = its g_Dialogue, a
//               constant the build gives (ZHTW_SEL_DIALOGUE, from stsel.elf)
//   0x801F00A8  the 5 bosses with only machine code: a3 = s1 (their
//               &g_Dialogue at that call)
//   0x801F00B0  NO4: a3 = its Dialogue3 (another layout: ZhtwDialog3Move)
//   0x801F00C0  the speaker's name (ZhtwName), every overlay's
//               DrawCutsceneActorName (src/st/cutscene_actor_name.h)
//   0x801F00C8  SEL's name (no room for the index): ZhtwSelName(where), the
//               where it gets in a0 moved to a1, then a0 = its g_Dialogue's
//               primIndex[1] (ZHTW_SEL_DIALOGUE + 0x34)
// 0x801F0090 menu: ZhtwMenuStr(str, x, y, ctx), from DRA's MenuDrawStr
// (src/dra/menu.c) before it draws a string: v0 the string it draws then
// (str itself, or an empty one when the string was drawn here).
// 0x801F0098 ZhtwPass: v0 = a0, nothing drawn (an entry that hands a string
// back as it came: the caller draws it its own way).
// The other 8x8 paths
//   0x801F00D8  ZhtwPopup(str, align, self): the bottom corner popup's first
//               call (every stage's BottomCornerText, src/st/popup.h; the
//               Meal ticket's ModBottomCornerText): v0 the string it draws,
//               or 0 when it was drawn here
//   0x801F00E0  ZhtwShopCell(at): the cell in the glyph cache of the code at
//               at (its two bytes), v0 its v << 8 | u in page 0x1C or 0 (a
//               space): ZhtwMenuStr with ctx MENU_SHOP (LIB's two shop paths)
__asm__("    .section .entry,\"ax\",@progbits\n"
        "    .set push\n"
        "    .set noreorder\n"
        "    .set noat\n"
        "    .globl ZhtwEntry\n"
        "ZhtwEntry:\n"
        "    lui   $t3, 0x801F\n"
        "    lhu   $t4, 8($t3)\n"        // the header's end value
        "    andi  $t0, $a0, 0xFFFF\n"   // (t4 not read here: load delay)
        "    ori   $t1, $zero, 0x8540\n" // the first custom code
        "    sltu  $t2, $t0, $t1\n"
        "    bnez  $t2, 1f\n"            // below 0x8540: the function's
        "    sltu  $t2, $t0, $t4\n"      // (delay slot) code < end
        "    beqz  $t2, 1f\n"            // the end or above: the function's
        "    andi  $t5, $a1, 0xFFFF\n"   // (delay slot) the kind, a u16
        "    sltiu $t6, $t5, 2\n"        // kind 0 or 1
        "    bnez  $t6, 2f\n"
        "    ori   $t6, $zero, 3\n"      // (delay slot; bnez read t6 already)
        "    bne   $t5, $t6, 1f\n"       // not 3: the function's
        "    nop\n"
        "2:  addiu $sp, $sp, -32\n"
        "    sw    $ra, 28($sp)\n"
        "    sw    $a0, 24($sp)\n"
        "    sw    $a1, 20($sp)\n"
        "    jal   ZhtwGlyph\n"
        "    move  $a1, $t5\n"           // (delay slot) the kind, a u16
        "    lw    $ra, 28($sp)\n"
        "    lw    $a0, 24($sp)\n"
        "    lw    $a1, 20($sp)\n"
        "    bnez  $v0, 3f\n"            // drawn: return it
        "    addiu $sp, $sp, 32\n"       // (delay slot)
        "1:  .word " STR(ZHTW_ORIG0) "\n" // not in the table: the function's
        "    j     " STR(ZHTW_FUNC) " + 8\n"
        "    .word " STR(ZHTW_ORIG1) "\n"
        "3:  jr    $ra\n"
        "    nop\n"
        "    .org  0x78\n" // 0x801F0088 (the assembler fails if the entry
                           // above outgrows it)
        "    .globl ZhtwDialogEntry\n"
        "ZhtwDialogEntry:\n"
        "    j     ZhtwDialogMove\n"
        "    nop\n"
        "    .org  0x80\n"
        "    .globl ZhtwMenuEntry\n"
        "ZhtwMenuEntry:\n" // 0x801F0090
        "    j     ZhtwMenuStr\n"
        "    nop\n"
        "    .org  0x88\n"
        "    .globl ZhtwPass\n"
        "ZhtwPass:\n" // 0x801F0098
        "    jr    $ra\n"
        "    move  $v0, $a0\n" // (delay slot) the string as it came
        "    .org  0x90\n"
        "    .globl ZhtwSelDialogEntry\n"
        "ZhtwSelDialogEntry:\n" // 0x801F00A0
        "    j     4f\n"
        "    lui   $a3, %hi(" STR(ZHTW_SEL_DIALOGUE) ")\n" // (delay slot)
        "    .org  0x98\n"
        "    .globl ZhtwBossDialogEntry\n"
        "ZhtwBossDialogEntry:\n" // 0x801F00A8
        "    j     ZhtwDialogMove\n"
        "    move  $a3, $s1\n" // (delay slot) their &g_Dialogue
        "    .org  0xA0\n"
        "    .globl ZhtwDialog3Entry\n"
        "ZhtwDialog3Entry:\n" // 0x801F00B0
        "    j     ZhtwDialog3Move\n"
        "    nop\n"
        "4:  j     ZhtwDialogMove\n" // SEL's, on
        "    addiu $a3, $a3, %lo(" STR(ZHTW_SEL_DIALOGUE) ")\n" // (delay slot)
        "    .org  0xB0\n"
        "    .globl ZhtwNameEntry\n"
        "ZhtwNameEntry:\n" // 0x801F00C0
        "    j     ZhtwName\n"
        "    nop\n"
        "    .org  0xB8\n"
        "    .globl ZhtwSelNameEntry\n"
        "ZhtwSelNameEntry:\n" // 0x801F00C8: ZhtwSelName(where), where in a0
        "    move  $a1, $a0\n" // where: ZhtwName's second argument
        "    lui   $a0, %hi(" STR(ZHTW_SEL_DIALOGUE) " + 0x34)\n"
        "    j     ZhtwName\n"
        // (delay slot): primIndex[1]. A load's delay (MIPS I): ZhtwName's first
        // instruction runs before a0 holds it, so that instruction must not
        // read a0 (it is lui v0 now)
        "    lw    $a0, %lo(" STR(ZHTW_SEL_DIALOGUE) " + 0x34)($a0)\n"
        "    .org  0xC8\n"
        "    .globl ZhtwPopupEntry\n"
        "ZhtwPopupEntry:\n" // 0x801F00D8
        "    j     ZhtwPopup\n"
        "    nop\n"
        "    .org  0xD0\n"
        "    .globl ZhtwShopCellEntry\n"
        "ZhtwShopCellEntry:\n" // 0x801F00E0: ZhtwMenuStr(at, -, -, MENU_SHOP)
        "    j     ZhtwMenuStr\n"
        "    li    $a3, 1\n" // (delay slot) ctx: MENU_SHOP
        "    .set pop\n"
        "    .previous\n");

// The code's 12x12 glyph into D_80137EF8 (as func_80106A28 leaves it):
// 12 rows of 6 bytes, from row 2 (kinds 0 / 3) or row ZHTW_ROW_KIND1
// (kind 1), every other byte 0; two dots a byte (the left one in the low
// 4 bits), a dot 8. kind: 0, 1 or 3 (the entry passes nothing else).
// The code's cell is straight from the code: slot n = (lead - 0x85) * 189 +
// trail - 0x40, at the glyph area + n * 18 (no table). A code that is not
// a slot (below 0x8540, from the end value up, a trail byte outside
// 0x40-0xFC) or whose cell is empty (a reserved code): 0, nothing written
// (the entry hands it to the function).
static const u8* Cell(u32 ch) {
    return BLOB + HDR16[5] +
           ((ch >> 8) - (FIRST_CODE >> 8)) * (TRAILS * CELL_BYTES) +
           ((ch & 0xFF) - 0x40) * CELL_BYTES;
}

__attribute__((used, noinline)) u16* ZhtwGlyph(u32 ch, s32 kind) {
    const u8 *g, *p;
    u8* out = OUT;
    s32 r, x;
    u32 row, trail, any;

    ch &= 0xFFFF;
    trail = ch & 0xFF;
    if (ch < FIRST_CODE || ch >= HDR16[4] || trail < 0x40 ||
        trail >= 0x40 + TRAILS) {
        return 0;
    }
    g = Cell(ch);
    any = 0;
    for (r = 0; r < CELL_BYTES; r++) {
        any |= g[r];
    }
    if (!any) {
        return 0;
    }
    for (r = 0; r < OUT_BYTES; r++) {
        out[r] = 0;
    }
    out += (kind == 1 ? ZHTW_ROW_KIND1 : 2) * 6;
    for (r = 0; r < 12; r++) {
        // row r at bit 12 * r: an even row from a byte's start, an odd
        // one from its middle (the first byte's low 4 bits)
        p = g + ((r * 3) >> 1);
        row = r & 1 ? ((p[0] & 0xF) << 8) | p[1] : (p[0] << 4) | (p[1] >> 4);
        for (x = 0; x < 6; x++) {
            out[r * 6 + x] = (row >> (11 - 2 * x) & 1 ? 0x08 : 0) |
                             (row >> (10 - 2 * x) & 1 ? 0x80 : 0);
        }
    }
    return (u16*)OUT;
}

// The cutscene dialogue's character (the entries above). The overlay has just
// read the character's byte (scriptCur[-1]), set the timer to the speed and
// made rect the byte's 8x8 cell in the font page; after this it adds 2 to
// nextCharX (re-read from memory). A byte that is not a lead byte (ZHTW_LEADS)
// goes on to MoveImage(rect, x, y) as before. A lead byte: the trail byte is
// read too, the code's 12x12 glyph is put at (x, y) (3 x 12 VRAM units, its
// dots the font page's value DIALOG_INK, the rest 0), nextCharX + 1 (12 px
// with the overlay's 2) and the timer + speed + 1 (two characters' time: the
// translation keeps the original's bytes and the original's timing). A code
// with no glyph is not drawn but takes the same two bytes, room and time.
// Writes only the dialogue's fields and D_80137EF8, never the block.
// x_at / timer_at: nextCharX's / nextCharTimer's offsets in the dialogue
// (Dialogue 0x0A / 0x16, Dialogue3 0x04 / 0x0A); the speed (unk17) is the
// byte after the timer.
// The punctuation of narrow_codes (，。！？、：, their codes in this build's
// codebook: build_zhtw.py passes ZHTW_NARROW) is drawn narrow in every box:
// its glyph moved left by whole bytes (two dots) until a dot is in byte 0,
// and nextCharX not + 1 (8 px with the overlay's 2). The cell is still
// written 12 px wide (its right part empty: the next character overwrites
// it). Only the dialogue comes here; the menus' text does not .
#define DIALOG_INK 6 // the 8x8 font page's dot value (VRAM 0x380, 0xF0)
#ifndef ZHTW_NARROW
#define ZHTW_NARROW 0
#endif
static const u16 narrow_codes[] = {ZHTW_NARROW};

// The code's 12x12 glyph (ZhtwGlyph, kind 0: D_80137EF8's rows 2-13) made
// VRAM dots in place (4 bits a dot: ink where the font has a dot, 0
// elsewhere) and loaded at (x, y), 3 x 12 VRAM units. A code among the first
// n_narrow of narrow_codes (the dialogue passes them all, a name none) is
// narrow: moved left by whole bytes (two dots) until a dot is in byte 0 (at
// most 5). Returns 1 for a narrow code, else 0. A code with no glyph:
// nothing loaded. The dialogue's characters and the speakers' names
// (ZhtwName). Compiled for its size (-Os, as the menu's code:; -O2 unrolled the narrow codes' loop into a compare each).
static __attribute__((noinline, optimize("Os"))) s32 GlyphLoad(u32 code, s32 x,
                                                               s32 y, s32 ink,
                                                               s32 n_narrow) {
    u8* out = OUT + 2 * 6;
    s32 i, c, k, narrow;
    u8 b;
    short r[4];

    narrow = 0;
    for (i = 0; i < n_narrow; i++) {
        if (narrow_codes[i] == code) {
            narrow = 1;
        }
    }
    if (!ZhtwGlyph(code, 0)) {
        return narrow;
    }
    // k: the bytes a narrow glyph moves left, its first byte column with a
    // dot (0 for the others)
    k = 0;
    while (narrow && k < 5) {
        b = 0;
        for (i = k; i < 12 * 6; i += 6) {
            b |= out[i];
        }
        if (b) {
            break;
        }
        k++;
    }
    // in place, a row's byte c from its byte c + k (read ahead)
    for (i = 0, c = 0; i < 12 * 6; i++) {
        b = c + k < 6 ? out[i + k] : 0;
        out[i] = (b & 0x08 ? ink : 0) | (b & 0x80 ? ink << 4 : 0);
        if (++c == 6) {
            c = 0;
        }
    }
    r[0] = x;
    r[1] = y;
    r[2] = 3;
    r[3] = 12;
    LOAD_IMAGE(r, out);
    return narrow;
}

static __attribute__((noinline)) void DialogDraw(void* rect, s32 x, s32 y,
                                                 u8* d, s32 x_at,
                                                 s32 timer_at) {
    u8* cur = SCRIPT(d);
    u32 lead = cur[-1];

    if (lead - 0x85 >= ZHTW_LEADS) {
        MOVE_IMAGE(rect, x, y);
        return;
    }
    *(u32*)d += 1; // scriptCur++: the trail byte
    if (!GlyphLoad((lead << 8) | cur[0], x, y, DIALOG_INK,
                   sizeof(narrow_codes) / sizeof(narrow_codes[0]))) {
        *(short*)(d + x_at) += 1;
    }
    d[timer_at] += d[timer_at + 1] + 1;
}

__attribute__((used, noinline)) void ZhtwDialogMove(void* rect, s32 x, s32 y,
                                                    u8* d) {
    DialogDraw(rect, x, y, d, 0x0A, 0x16);
}

__attribute__((used, noinline)) void ZhtwDialog3Move(void* rect, s32 x,
                                                     s32 y, u8* d) {
    DialogDraw(rect, x, y, d, 0x04, 0x0A);
}

// The speaker's name from every overlay's DrawCutsceneActorName
// (src/st/cutscene_actor_name.h) through 0x801F00C0, once the English name's
// sprites are made (hidden): index, the first of them in g_PrimBuf (a chain,
// one 8x8 sprite a letter, the spaces none: x 0x38 the first, y its own);
// where, the dialogue's text page (its tpage << 8) and the VRAM row (v)
// below its 5 text rows (ZHTW_NAME_V). The name's key is made from its
// letters, as each sprite's u0 / v0 has it (key * 33 + letter); the name
// table (after the glyph cells, at the end value's cell; build_zhtw.py's
// name_table: a key, a count n, n codes, ...; key 0 the end) gives its
// Chinese. Not there: the English stays. Every dub's copy is Chinese (the PS1
// script, the JP copy from JP.tsv, the PSP copy from PSP.tsv), so
// the dub flags are not read. Else each character's
// 12x12 glyph is put in the text page at (page x + 3 i, row v) in
// ZHTW_NAME_INK, the first sprite shows them all (12 rows from v, 12 dots a
// character, at x 0x38, 4 dots higher than the 8x8 letters: their bottoms
// line up) and the others go off the screen (the overlay only sets their
// drawMode after this, and frees the chain as it was).
// ZHTW_NAME_INK: the name's colour, a dot value of the clut the English name
// is drawn with (PAL_UNK_196, kept): 7 light yellow (0x1F5F) and 0xB light
// blue (0x7EF0), as the emulator read the clut's 16 colours in ST0. SEL loads
// its own (src/st/sel/banks.c D_801805FC, only colour 6 on the disc): in a
// zh-TW build build_zhtw.py --apply writes this light yellow into its colour 7
// (sel_ink).
#ifndef ZHTW_NAME_INK
#define ZHTW_NAME_INK 7
#endif
#define PRIM_BYTES 0x34
__attribute__((used, noinline)) void ZhtwName(s32 index, u32 where) {
    u8 *first, *p;
    const u8* t;
    u32 key, v;
    s32 i, n;

    first = PRIM_BUF + index * PRIM_BYTES;
    key = 0;
    for (p = first; p; p = NEXT(p)) {
        key = key * 33 + (((p[0xD] << 1) & 0xF0) | p[0xC] >> 3);
    }
    key &= 0xFFFF;
    n = 0;
    for (t = Cell(HDR16[4]); t[0] | t[1]; t += 3 + 2 * n) {
        n = t[2];
        if ((t[0] | t[1] << 8) == key) {
            break;
        }
    }
    if (!(t[0] | t[1])) {
        return;
    }
    v = where & 0xFF;
    for (i = 0; i < n; i++) {
        // the page's x (tpage bits 0-3: 64 units each), y (bit 4: 256)
        GlyphLoad(t[3 + 2 * i] << 8 | t[4 + 2 * i],
                  ((where >> 2) & 0x3C0) + 3 * i,
                  (where & 0x1000 ? 256 : 0) + v, ZHTW_NAME_INK, 0);
        DRAW_SYNC(0); // the next glyph goes into the same D_80137EF8
    }
    for (p = NEXT(first); p; p = NEXT(p)) {
        *(short*)(p + 8) = -0x100; // x0
    }
    *(u16*)(first + 0x1A) = where >> 8; // tpage
    first[0xC] = 0;                     // u0
    first[0xD] = v;                     // v0
    first[0x18] = n * 12;               // u1: the width
    first[0x19] = 12;                   // v1: the height
    *(short*)(first + 0xA) -= 4;        // y0
}

// The menu's 8x8 strings DRA's MenuDrawStr (src/dra/menu.c) hands
// every string to the menu entry (0x801F0090) before it draws it and draws
// what comes back. A string with no custom code (no lead byte, ZHTW_LEADS, and
// a trail byte after it that is not FF, where a character starts, walked as
// MenuDrawStr walks it) comes back as it is. One with a code is drawn here,
// all of it, and an empty string (FF 00) comes back: MenuDrawStr's loop ends
// at once and adds its draw mode (the 8x8 font's page 0x1E) as always.
// Here: each code's 12x12 glyph, from a cell of the glyph cache (texture page
// 0x1C, VRAM x 800-829, y 384-503: 10 x 10 cells of 12x12 dots, free in every
// menu), as one 12x12 sprite 3 dots above the 8x8 line (the
// glyph's ink, cell rows 1-11, is y - 2 .. y + 8: centred on the 8x8 letters'
// y .. y + 6), 12 dots on; every other byte as MenuDrawStr draws it
// (MenuDrawChar, 8 dots on; an FF pair a mark over the cell before; the
// colour mark C0 D2 after a character, the code's trail byte for a code).
// The glyph sprites go in first, then a draw mode for page 0x1C, then the 8x8
// cells (the list is drawn last in, first out: the cells after MenuDrawStr's
// page 0x1E, the glyphs after page 0x1C). D_8013784C (the colour) is as it
// came when this returns, D_80137614 0.
// The cache: which code each cell holds, in g_ModDub (ZHTW_MENU_CACHE), never
// in the block. A code is looked up in one of MENU_BUCKETS hash chains (not a
// scan of the 100 cells). One not there takes a cell no code has had since the
// cache was emptied, or else the one drawn longest ago (by frame, g_Timer's low
// byte), never one drawn this frame; its glyph is loaded there (DrawSync before
// and after: D_80137EF8 is the kanji path's too). No such cell (every cell
// drawn this frame: that is remembered until the next frame), or a code with
// no glyph: a full-width space, nothing drawn, never another glyph. A call
// with a frame or more between it and the last call (a frame with no menu
// string: the menu was shut, a stage or a save may have been loaded since)
// empties the cache first; so does a cache with no cell taken (fill 0: also
// g_ModDub as the game started, all zero, whose chains would loop) and one
// nothing here left (fill > 100). Walking a chain stops after 100 cells and
// at a cell number past the cells, whatever g_ModDub holds .
// The last MENU_POPUP cells are the bottom corner popup's (ZhtwPopup) while
// one is up (unkGraphicsStruct.BottomCornerTextTimer not 0) that loaded a
// glyph there (its mask in cell 99's code, MENU_MARK): its sprites stay
// while its timer runs, a menu opened over it neither takes nor moves them.
// The timer runs only in the stage's update (st_update.h), not while the menu
// is open, so the menu has 92 cells all the time it is open over such a
// popup. With no popup up, or one with no Chinese, the menu has all 100.
// The library's shop (LIB) gets cells one code at a time
// (ZhtwShopCell: ZhtwMenuStr with ctx MENU_SHOP) for its names' sprites and
// copies them into its text page: the same cache, the same frames.
#define MENU_SLOTS 100
#define MENU_COLS 10
#define MENU_VX 800      // the cells' VRAM x (16-bit units), y
#define MENU_VY 384
#define MENU_PAGE 0x1C   // their texture page (4-bit: x 768, y 256)
#define MENU_U0 128      // (MENU_VX - 768) * 4: the cells in the page, in dots
#define MENU_V0 128      // MENU_VY - 256
#define MENU_CLUT 0x196  // MenuDrawChar's (the 8x8 font's)
#define MENU_INK 6       // the 8x8 font's dot value (as DIALOG_INK)
#define MENU_BUCKETS 8
#define MENU_END 0xFF
#define MENU_POPUP 8 // the popup's cells: 92-99 (B5's longest name has 8 codes)
// the popup's mark: cell 99's code, which ZhtwPopup sets to its mask
// (the cells it loaded, 0-0xFF; 0: none, or a string with no code). A code is
// 0x8500 or more, and the menu writes cell 99's code only with all 100 cells
// (no mark), so 1-0xFF there is a popup's that loaded glyphs.
#define MENU_MARK(c) ((c)->code[MENU_SLOTS - 1])
#define MENU_CACHE_BYTES 412 // game_mod.h MOD_ZHTW_MENU_BYTES: g_ModDub.zhtwMenu
typedef struct {
    u16 code[MENU_SLOTS];   // each cell's code, 0 none
    u8 used[MENU_SLOTS];    // g_Timer's low byte when the cell was last drawn
    u8 next[MENU_SLOTS];    // the next cell of its chain, MENU_END the last
    u8 head[MENU_BUCKETS];  // each chain's first cell
    u16 frame;              // g_Timer's low 16 bits at the last call
    u8 full;                // 1: no cell could be freed this frame
    u8 fill;                // cells 0 .. fill - 1 have had a code since emptied
} MenuCache;
typedef char MenuCacheFits[sizeof(MenuCache) == MENU_CACHE_BYTES ? 1 : -1];
static const u8 menu_empty[2] = {0xFF, 0x00};
// the menu's code is compiled for its size (-Os; the code area is 0x1000 bytes)
#define MENU_OS __attribute__((noinline, optimize("Os")))

// the head of a code's chain (its two bytes added: the trail byte's low bits)
#define MENU_CHAIN(c, code)                                                    \
    ((c)->head + (((code) + ((code) >> 8)) & (MENU_BUCKETS - 1)))

// A cell's place in the texture page: its v << 8 | its u (never 0)
static MENU_OS u32 MenuUV(s32 s) {
    u32 uv = MENU_V0 << 8 | MENU_U0;

    while (s >= MENU_COLS) {
        s -= MENU_COLS;
        uv += 12 << 8;
    }
    return uv + s * 12;
}

// A code's glyph loaded into cell s: its v << 8 | u, or 0 (no glyph: nothing
// loaded). DrawSync before (D_80137EF8 free: a LoadImage from it may still be
// queued) and after (loaded before anything writes D_80137EF8 again).
static MENU_OS u32 CellLoad(u32 code, s32 s) {
    u32 uv;

    DRAW_SYNC(0);
    if (!ZhtwGlyph(code, 0)) {
        return 0;
    }
    uv = MenuUV(s);
    GlyphLoad(code, 768 + ((uv & 0xFF) >> 2), 256 + (uv >> 8), MENU_INK, 0);
    DRAW_SYNC(0);
    return uv;
}

// Empty: every chain without a cell, no cell taken
static MENU_OS void MenuEmpty(MenuCache* c) {
    s32 i;

    for (i = 0; i < MENU_BUCKETS; i++) {
        c->head[i] = MENU_END;
    }
    c->fill = 0;
}

// The first call of a frame: the cache emptied when the last call was a frame
// or more ago (the menu or the shop shut since), when no cell is taken, or
// when its state is not this code's; a new frame frees every cell again
static inline __attribute__((always_inline)) void MenuBegin(MenuCache* c, u32 now) {
    u32 d = (u16)(now - c->frame);

    if (d > 1 || c->fill > MENU_SLOTS || !c->fill) {
        MenuEmpty(c);
    }
    if (d) {
        c->full = 0;
        c->frame = now;
    }
}

// The code's cell (drawn this frame from now on) as MenuUV gives it, or 0: a
// full-width space. With a popup up its cells are not the cache's.
static inline __attribute__((always_inline)) u32 MenuSlot(MenuCache* c, u32 code, u32 now) {
    u8* link = MENU_CHAIN(c, code);
    u8* p;
    s32 s, n, lim;
    u32 age, oldest, uv;

    for (s = *link, n = MENU_SLOTS; s < MENU_SLOTS && n; s = c->next[s], n--) {
        if (c->code[s] == code) {
            c->used[s] = now;
            return MenuUV(s);
        }
    }
    if (c->full) {
        return 0;
    }
    lim = POPUP_TIMER && (u32)(MENU_MARK(c) - 1) < 0xFF ? MENU_SLOTS - MENU_POPUP
                                                       : MENU_SLOTS;
    s = c->fill;
    if (s >= lim) {
        // the cell drawn longest ago; one drawn this frame (age 0) never
        oldest = 0;
        for (p = c->used; p < c->used + lim; p++) {
            age = (u8)(now - *p);
            if (age > oldest) {
                oldest = age;
                s = p - c->used;
            }
        }
        if (!oldest) {
            c->full = 1;
            return 0;
        }
    }
    uv = CellLoad(code, s);
    if (!uv) {
        return 0; // no glyph: the cell keeps what it had
    }
    if (s == c->fill) {
        c->fill++;
    } else { // out of its old code's chain (found within 100 cells)
        for (p = MENU_CHAIN(c, c->code[s]), n = MENU_SLOTS;
             *p != s && *p < MENU_SLOTS && --n; p = c->next + *p) {
        }
        if (*p == s) {
            *p = c->next[s];
        }
    }
    c->code[s] = code;
    c->used[s] = now;
    c->next[s] = *link;
    *link = s;
    return uv;
}

// Twice over the string, as MenuDrawStr walks it: the codes' glyphs (pass 0),
// then the 8x8 cells (pass 1). No code in pass 0: the string goes back as it is.
// ctx MENU_SHOP (the shop's entry, 0x801F00E0: ZhtwShopCell(at), LIB's
// e_shop.c; MenuDrawStr's ctx is a context or 0): at is a code (its lead and
// trail bytes); its cell comes back (v << 8 | u in page 0x1C, or 0: a
// full-width space), got as the menu's are, nothing drawn, D_80137614 and
// D_8013784C as they came.
#define MENU_SHOP ((u8*)1)
MENU_OS __attribute__((used)) const u8* ZhtwMenuStr(const u8* str, s32 x,
                                                     s32 y, u8* ctx) {
    MenuCache* c = MENU_CACHE;
    const u8* p;
    u32 now = TIMER;
    u32 ch, uv;
    s32 color, pass, codes, cx, xc, yc;

    MenuBegin(c, now);
    color = MENU_COLOR;
    if (ctx != MENU_SHOP) {
        MENU_BATCH = 0;
    }
    codes = 0;
    for (pass = 0; pass < 2; pass++) {
        p = str;
        cx = x;
        for (;;) {
            xc = cx;
            yc = y;
            ch = *p++;
            // a lead byte (ZHTW_LEADS) and a trail byte not FF: a code
            if (ch - 0x85 < ZHTW_LEADS && *p != 0xFF) {
                ch = ch << 8 | *p++;
            }
            if (p[0] == 0xC0 && p[1] == 0xD2) {
                MENU_COLOR = 2;
                p += 2;
            } else {
                MENU_COLOR = color;
            }
            if (ch > 0xFF) {
                if (!pass) {
                    codes++;
                    uv = MenuSlot(c, ch, now);
                    if (ctx == MENU_SHOP) {
                        MENU_COLOR = color;
                        return (const u8*)(unsigned long)uv;
                    }
                    if (uv) {
                        MENU_DRAW_IMG(ctx, cx, y - 3, 12, 12, uv & 0xFF,
                                      uv >> 8, MENU_CLUT, MENU_PAGE, 1, 0);
                    }
                }
                cx += 12;
                continue;
            }
            if (ch == 0xFF) {
                ch = *p++;
                if (!ch) {
                    break;
                }
                if (ch != 0xFF) {
                    xc -= 8;
                    yc -= 8;
                    cx -= 8;
                }
            }
            if (pass) {
                MENU_DRAW_CHAR(ch, xc, yc, ctx);
            }
            cx += 8;
        }
        if (!codes) {
            MENU_COLOR = color;
            return str;
        }
        if (!pass) {
            MENU_BATCH = 1; // func_800F53D4 adds the draw mode only then
            MENU_TPAGE_FN(MENU_PAGE, ctx ? *(short*)(ctx + 0x18) + 2 : 0x1FF);
            MENU_BATCH = 0;
        }
    }
    MENU_COLOR = color;
    return menu_empty;
}

// The bottom corner popup (BottomCornerText, every stage's src/st/popup.h, and
// the Meal ticket's ModBottomCornerText, src/items/holder_code.c): each calls
// this first with its string, its alignment and itself. A string with no code
// (walked as the popup walks it: a code where a character starts, the byte
// after an FF its pair's) comes back as it is. One with codes: each code's
// glyph goes into the next of the popup's MENU_POPUP cells (a code with no
// glyph, or past them: a space), the cache is emptied (those cells may have
// been its), the popup is called again with the string's layout (each code
// the tag cell POPUP_TAG and a 0: as many bytes; in BottomCornerText's
// layout 12 dots and one sprite) and that call's sprites past the box's
// POPUP_BOX are changed: each tag cell's (u 0x70, v 0x78 in page 0x1E) is its
// code's glyph, 12x12 from page 0x1C, 2 dots up (a space: hidden). 0 comes
// back: drawn. (ModBottomCornerText's layout gives a code 16 dots: it moves
// the sprites itself.)
#define POPUP_TAG 0xFE // a cell the popups' strings do not have
#define POPUP_BOX 4    // the box, its left and right ends, its middle
// the popup's cells 92-99: the cache's last row (row 9), u 152 + 12 n
#define POPUP_UV0 ((MENU_V0 + 9 * 12) << 8 | (MENU_U0 + 2 * 12))
typedef char PopupCellsInARow[MENU_SLOTS - MENU_POPUP == 9 * MENU_COLS + 2 ? 1 : -1];
MENU_OS __attribute__((used)) u8* ZhtwPopup(u8* str, s32 align, void* self) {
    u8 buf[68]; // the popup copies 64 bytes at most
    u8* q = buf;
    u8* p = str;
    u8* prim;
    u32 ch, mask = 0, n = 0;

    while (q < buf + 64) {
        ch = *p++;
        if (ch == 0xFF) {
            if (!*p) {
                break;
            }
            *q++ = ch;
            ch = *p++;
        } else if (ch - 0x85 < ZHTW_LEADS && *p != 0xFF) {
            if (n < MENU_POPUP &&
                CellLoad(ch << 8 | *p, MENU_SLOTS - MENU_POPUP + n)) {
                mask |= 1 << n;
            }
            p++;
            n++;
            *q++ = POPUP_TAG;
            ch = 0;
        }
        *q++ = ch;
    }
    // the mark: these cells kept from the menu only if glyphs went in
    // (no code: 0, a popup with no Chinese keeps none). The popups run in the
    // stage's update, never while the menu or the shop is drawing.
    MENU_MARK(MENU_CACHE) = mask;
    if (!n) {
        return str;
    }
    q[0] = 0xFF;
    q[1] = 0;
    MenuEmpty(MENU_CACHE);
    ((void (*)(u8*, s32))self)(buf, align);
    // again: the popup called this first with the layout (no code: it set 0)
    MENU_MARK(MENU_CACHE) = mask;
    n = POPUP_PRIMS;
    if (n != -1) {
        prim = PRIM_BUF + n * PRIM_BYTES;
        for (n = 0; n < POPUP_BOX; n++) {
            prim = NEXT(prim);
        }
        for (ch = POPUP_UV0; prim; prim = NEXT(prim)) {
            // u0, v0 (a halfword: v0 << 8 | u0): the tag cell's?
            if (*(u16*)(prim + 0xC) ==
                ((POPUP_TAG & 0xF0) >> 1 << 8 | (POPUP_TAG & 0xF) << 3)) {
                if (mask & 1) {
                    *(u16*)(prim + 0x1A) = MENU_PAGE; // tpage
                    *(u16*)(prim + 0xC) = ch;         // u0, v0
                    *(u16*)(prim + 0x18) = 12 << 8 | 12; // u1, v1
                    *(short*)(prim + 0xA) -= 2;       // y0
                } else {
                    *(u16*)(prim + 0x32) = 8; // drawMode: DRAW_HIDE
                }
                mask >>= 1;
                ch += 12;
            }
        }
    }
    return 0;
}

// The jump into func_80106A28: only over the two words the build found
// there (already the jump: nothing to do; anything else: left alone)
__attribute__((used, noinline)) void ZhtwInstall(void) {
    volatile u32* f = (volatile u32*)ZHTW_FUNC;

    if (f[0] == ZHTW_ORIG0 && f[1] == ZHTW_ORIG1) {
        f[0] = 0x08000000 | ((HOOK >> 2) & 0x03FFFFFF); // j 0x801F0010
        f[1] = 0;                                       // nop
        FLUSH_CACHE();
    }
}
