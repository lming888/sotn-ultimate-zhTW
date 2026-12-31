// SPDX-License-Identifier: AGPL-3.0-or-later
#include "bo2.h"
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

#include "../../st/cutscene_unk1.h"

#include "../../st/set_cutscene_script.h"

#include "../../st/cutscene_unk3.h"

#include "../../st/cutscene_unk4.h"

#include "../../st/cutscene_actor_name.h"

#include "../../st/set_cutscene_events.h"

#include "../../st/cutscene_events.h"

#include "../../st/cutscene_skip.h"

#include "../../st/cutscene_scale_avatar.h"

INCLUDE_RODATA("boss/bo2/nonmatchings/e_cutscene_dialogue", D_us_801A1F6C);

INCLUDE_RODATA("boss/bo2/nonmatchings/e_cutscene_dialogue", D_us_801A1F78);

INCLUDE_ASM("boss/bo2/nonmatchings/e_cutscene_dialogue", EntityCutsceneDialogue);

#ifdef MOD_SATURN
// the PSP English script: room for the lines that do not fit the retail
// script's bytes (mods/sotn-ultimate/tools/psp_script.py; empty when not
// needed)
#endif
