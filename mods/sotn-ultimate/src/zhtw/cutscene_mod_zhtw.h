// SOTN Ultimate zh-TW: the cutscene dialogue's character move goes through the
// heap block's fixed entries (mods/sotn-ultimate/src/zhtw/zhtw_blob.c;
// build_zhtw.py checks the addresses and that each overlay calls its entry
// once). Called where the dialogue called MoveImage(rect, x, y): a byte that is
// not a Chinese lead byte (ZHTW_LEADS from 0x85) goes on to MoveImage
// unchanged; a lead byte takes the next byte too and is drawn as a 12x12 glyph
// (nextCharX one more, the timer the speed + 1 more). Absolute symbols, so each
// call is a single jal (SEL has 4 bytes of room). Included only under MOD_ZHTW,
// after the file's Dialogue / Dialogue3.
void ZhtwDialogMove(RECT* rect, s32 x, s32 y, Dialogue* d); // 0x801F0088
void ZhtwSelDialogMove(RECT* rect, s32 x, s32 y); // 0x801F00A0: SEL's g_Dialogue built in
void ZhtwDialog3Move(RECT* rect, s32 x, s32 y, Dialogue3* d); // 0x801F00B0 (NO4)
// the speaker's name DrawCutsceneActorName (cutscene_actor_name.h)
// hands its English name's sprites over once they are made; the block draws
// the name's Chinese into the text page's row v (where: tpage << 8 | v) and
// shows it with the first sprite (ZhtwName, zhtw_blob.c)
void ZhtwName(s32 primIndex, u32 where); // 0x801F00C0
void ZhtwSelName(u32 where); // 0x801F00C8: SEL's g_Dialogue.primIndex[1] built in
__asm__(".set ZhtwDialogMove, 0x801F0088\n"
        ".set ZhtwSelDialogMove, 0x801F00A0\n"
        ".set ZhtwDialog3Move, 0x801F00B0\n"
        ".set ZhtwName, 0x801F00C0\n"
        ".set ZhtwSelName, 0x801F00C8\n");

// The box's Chinese layout the 12x12 characters get 2 more dots
// between lines, the first line goes up to make room for the 4th, and the
// lines start where the speaker's name does (x 0x38). The files that draw
// Chinese dialogue use these only under #ifdef of them (the original line in
// #else): the stages with source and SEL (their line break and scroll),
// cutscene_unk1.h / cutscene_script_text.h (the first line), cutscene_unk4.h /
// cutscene_script_box.h (the lines' x; NO4's lines), and the bosses' sources
// (their C helpers; build_zhtw.py patches the same two values into their
// machine code: LINE_SPACING, SCROLL_FRAMES). The PS1 build only.
#ifndef VERSION_PSP
// nextLineY's step at a line break (CS_LINE_SPACING 12)
#define ZHTW_LINE_SPACING 14
// the first line's top below startY (0x14): its 4th line ends 1 dot above
// the box's bottom (startY + 72 - 2), the name (y startY + 6) above it
#define ZHTW_FIRST_LINE 15
// a line's sprite x: the text at the name's x 0x38 (cutscene_actor_name.h).
// The text starts CUTSCENE_UNK1_NEXT_X - CUTSCENE_UNK3_RECT_X units (4 dots)
// into the sprite (nextCharX's start past the text's VRAM x): 2 in most files
// (the sprite at 48), 0 in RBO6 (at 56). Was startX + 4. Expanded where the
// file's two macros are defined (cutscene_unk4.h, cutscene_script_box.h).
#define ZHTW_LINE_X (0x38 - 4 * (CUTSCENE_UNK1_NEXT_X - CUTSCENE_UNK3_RECT_X))
// the scroll (ScaleCutsceneAvatar(2): 2 dots a frame) lasts until the lines
// have moved one line spacing (6 frames for 12)
#define ZHTW_SCROLL_FRAMES (ZHTW_LINE_SPACING / 2)
// the speaker name's VRAM rows in the text page, below the 5 text rows (12
// each from the text's v, which CutsceneUnk3 clears one by one): rows 60-71
#define ZHTW_NAME_V (5 * 12)
// CENP's name rows its page's row (v) itself: out there, outside
// the fight, Maria's PSP body frames take page 16's y 444-511, ZHTW_NAME_V's
// rows (mods/sotn-ultimate/src/maria_psp/mod_cenp.c); the rows between the
// portraits (y 256-327) and the text lines (y 384-443) are free: y 356-367.
// CEN's (the Saturn fight's, MOD_MARIA_BOSS) too: after the fight her body
// frames go to y 444-511 as well (mods/sotn-ultimate/src/maria_saturn/
// mod_maria_boss.h); in the fight her slots 8 / 9 (y 257, frames at most 77
// rows: gen_cen_maria.py) end above y 337. Only a stage change's screen copy
// (game_handlers.c MoveImage to (0, 256)) leaves stale dots there.
#define ZHTW_NAME_V_CENP 100
#endif
