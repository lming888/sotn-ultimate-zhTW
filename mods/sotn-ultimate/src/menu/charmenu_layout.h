// SPDX-License-Identifier: AGPL-3.0-or-later
// The character menu's Extra settings popup layout (charmenu.c): the rows, the
// cursor box and the window.
//
// The rows, top to bottom: zh-TW builds the credit row (text only:
// the cursor never on it, as Alucard's popup, sysopt_layout.h); the options,
// g_PopRow 0..POP_OPTS - 1 (Costume / Version, Balance, Dub, MOD_PTBR the
// Language).
#if defined(MOD_PTBR)
#define POP_OPTS 4
#else
#define POP_OPTS 3
#endif
#if defined(MOD_ZHTW) && !defined(MOD_PTBR)
#define POP_CREDIT 1
#else
#define POP_CREDIT 0
#endif
#define POP_ROWS POP_OPTS // the cursor's rows
// (16 px left of Alucard's popup and 16 wider: the Balance row's "Ultimate"
// ends 64 px after VALUE_DX)
#define POP_X 156
#define POP_W 184
#define POP_H (4 + (POP_CREDIT + POP_ROWS) * 16)
// its first option level with "Extra settings" (y 0x60), the credit row
// above it (ends at 144 either way)
#define POP_Y (92 - POP_CREDIT * 16)
#define VALUE_DX 112
// from the window's top: the text of row r (r = -1: the credit row) and the
// cursor box's top when g_PopRow is r (12 high, 4 apart: 16 a row)
#define POP_TEXT_Y(r) (4 + ((r) + POP_CREDIT) * 16)
#define POP_BOX_Y(r) (2 + ((r) + POP_CREDIT) * 16)

