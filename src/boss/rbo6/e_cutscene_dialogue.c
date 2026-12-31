// SPDX-License-Identifier: AGPL-3.0-or-later
#include "rbo6.h"
#include "mod_psp_script.h" // the PSP dub toggle's script copies
#include <cutscene.h>
// SOTN Ultimate zh-TW: the Chinese layout's values for the C helpers below
// (CutsceneUnk1, CutsceneUnk4); build_zhtw.py patches the line spacing and the
// scroll into the machine code
#ifdef MOD_ZHTW
#include "../../../mods/sotn-ultimate/src/zhtw/cutscene_mod_zhtw.h"
#endif

extern Dialogue g_Dialogue;
extern const char* actor_names[];

#define CUTSCENE_UNK1_NEXT_X 0
#include "../../st/cutscene_unk1.h"

#include "../../st/set_cutscene_script.h"

#include "../../st/cutscene_unk3.h"

#include "../../st/cutscene_unk4.h"

#include "../../st/cutscene_actor_name.h"

#include "../../st/set_cutscene_events.h"

#define CUTSCENE_TILEMAP_SCROLL
#include "../../st/cutscene_events.h"

#include "../../st/cutscene_skip.h"

#include "../../st/cutscene_scale_avatar.h"

INCLUDE_RODATA("boss/rbo6/nonmatchings/e_cutscene_dialogue", D_us_8019CE94);

INCLUDE_RODATA("boss/rbo6/nonmatchings/e_cutscene_dialogue", D_us_8019CEA0);

INCLUDE_ASM("boss/rbo6/nonmatchings/e_cutscene_dialogue", EntityCutscene);
