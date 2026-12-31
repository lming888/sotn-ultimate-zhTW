// SPDX-License-Identifier: AGPL-3.0-or-later
#if defined(VERSION_PSP) || defined(VERSION_HD)
#include "cutscene_actor_name_psp.h"
#else
extern const char* actor_names[];

#ifndef DRAW_NAME_ACTOR_INDEX
#define DRAW_NAME_ACTOR_INDEX actorIndex
#endif

// Creates primitives for the actor name at the head of the dialogue
static void DrawCutsceneActorName(u16 actorIndex, Entity* self) {
    Primitive* prim;
    s16 primIndex;
    s32 x;
    u16 chCount;
    const char* actorName;
    char ch;

    actorName = actor_names[DRAW_NAME_ACTOR_INDEX];
    chCount = 0;
    while (true) {
        ch = *actorName++;
        if (ch == DIAG_EOL) {
            ch = *actorName++;
            if (ch == DIAG_EOS) {
                break;
            }
        }
        if (ch == CH(' ')) {
            continue;
        }
        chCount++;
    }

    // Create chCount amount of sprites based on the actor name's letter count
    primIndex = g_api.AllocPrimitives(PRIM_SPRT, chCount);
    if (primIndex == -1) {
        DestroyEntity(self);
        return;
    }

    // Fill prims to render the actor name on screen
    prim = &g_PrimBuf[primIndex];
    g_Dialogue.primIndex[1] = primIndex;
    actorName = actor_names[DRAW_NAME_ACTOR_INDEX];
    x = 0x38;
    while (prim != NULL) {
        ch = *actorName++;
        if (ch == CH(' ')) {
            x += FONT_SPACE;
        } else {
            prim->type = PRIM_SPRT;
            prim->tpage = 0x1E;
            prim->clut = PAL_UNK_196;
            prim->u0 = (ch & 0x0F) * FONT_W;
            prim->v0 = (ch & 0xF0) / (FONT_H / 4);
            prim->v1 = FONT_H;
            prim->u1 = FONT_W;
            prim->priority = 0x1FF;
            prim->drawMode = DRAW_HIDE;
            prim->x0 = x;
#ifdef DRAW_NAME_PRIM_Y0
            prim->y0 = DRAW_NAME_PRIM_Y0;
#else
            prim->y0 = g_Dialogue.startY + 6;
#endif
            prim = prim->next;
            x += FONT_GAP;
        }
    }
// SOTN Ultimate zh-TW: the name's Chinese (cutscene_mod_zhtw.h), drawn in the
// text page below the text's rows (CUTSCENE_UNK4_V_OFFSET's, or row 128's of
// cutscene_script_box.h). SEL's entry takes its g_Dialogue's primIndex[1].
// CENP's too (CEN's own sources), in rows of its own
// (ZHTW_NAME_V_CENP: Maria's PSP body frames take the rows below the text).
// CEN's as well (MOD_MARIA_BOSS, cen.h): after the Saturn fight her body
// frames take the same rows (mod_maria_boss.h, y 444-511), so its second
// script's name goes in CENP's rows too.
#if defined(ZHTW_NAME_V)
#if defined(MOD_CENP) || defined(MOD_MARIA_BOSS)
#define ZHTW_NAME_WHERE (CUTSCENE_UNK4_TPAGE << 8 | ZHTW_NAME_V_CENP)
#elif defined(CUTSCENE_UNK4_V_OFFSET)
#define ZHTW_NAME_WHERE                                                        \
    (CUTSCENE_UNK4_TPAGE << 8 | (CUTSCENE_UNK4_V_OFFSET + ZHTW_NAME_V))
#else
#define ZHTW_NAME_WHERE (CUTSCENE_UNK4_TPAGE << 8 | (128 + ZHTW_NAME_V))
#endif
#ifdef MOD_ZHTW_SEL_NAME
    ZhtwSelName(ZHTW_NAME_WHERE);
#else
    ZhtwName(primIndex, ZHTW_NAME_WHERE);
#endif
#endif
}
#endif
