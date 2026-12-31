// SPDX-License-Identifier: AGPL-3.0-or-later
// The CUTSCENE_UNK3_RECT_X and CUTSCENE_UNK4_TPAGE macros must be defined in
// the overlay

static void CutsceneUnk3(s16 nextCharY) {
    RECT rect;
    rect.x = CUTSCENE_UNK3_RECT_X;
    rect.y = (nextCharY * 12) + 384;
    rect.w = 64;
    rect.h = 12;
    ClearImage(&rect, 0, 0, 0);
#if defined(VERSION_PSP)
    memset(cutsceneUnk3Unknown, 0, LEN(cutsceneUnk3Unknown));
#endif
}

#ifdef CUTSCENE_UNK4_HAS_ARGS
static void CutsceneUnk4(s32 nextLineY) {
#else
static void CutsceneUnk4(void) {
#endif
    Primitive* prim;

    CutsceneUnk3(g_Dialogue.nextCharY);
    prim = g_Dialogue.prim[g_Dialogue.nextCharY];
    prim->tpage = CUTSCENE_UNK4_TPAGE;
#ifdef CUTSCENE_UNK4_HAS_ARGS
    prim->clut = PAL_UNK_1A1;
// SOTN Ultimate zh-TW: NO4's lines in the Chinese layout (cutscene_mod_zhtw.h):
// its box is the others' at startY 24 (the name at 30, the first line at 44 =
// 24 + 0x14), so the first line 24 + the layout's, a line spacing apart (the
// argument stays nextCharY * 12: the text's VRAM row)
#ifdef ZHTW_LINE_X
    prim->x0 = ZHTW_LINE_X;
    prim->u0 = 0;
    prim->y0 = g_Dialogue.nextCharY * ZHTW_LINE_SPACING + 44 - 0x14 + ZHTW_FIRST_LINE;
#else
    prim->x0 = 56;
    prim->u0 = 0;
    prim->y0 = nextLineY + 44;
#endif
    prim->v0 = nextLineY - 128;
#else
    prim->clut = g_Dialogue.clutIndex;
    prim->y0 = g_Dialogue.nextLineY;
    prim->u0 = 0;
// SOTN Ultimate zh-TW: the Chinese layout's lines start at the name's x
// (cutscene_mod_zhtw.h)
#ifdef ZHTW_LINE_X
    prim->x0 = ZHTW_LINE_X;
#else
    prim->x0 = g_Dialogue.startX + 4;
#endif
    prim->v0 = g_Dialogue.nextCharY * 12 + 128;
#endif
    prim->u1 = 192;
    prim->v1 = 12;
    prim->priority = 0x1FF;
    prim->drawMode = DRAW_DEFAULT;
}
