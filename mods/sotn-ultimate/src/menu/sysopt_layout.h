// SPDX-License-Identifier: AGPL-3.0-or-later
// The Extra settings popup's layout (sysopt.c): the rows, the cursor box and
// the window.
#define ROWS 4 // the popup's options
// zh-TW builds the credit row, one row of
// text above the options: no choice, and the cursor never on it (g_PopRow
// still counts the options only, 0 = Boss Richter: nothing renumbered).
// The window grows upwards by that row (it still ends at 188)
#if defined(MOD_ZHTW) && !defined(MOD_PTBR)
#define POP_CREDIT 1
#else
#define POP_CREDIT 0
#endif
#if defined(MOD_PTBR)
#define LANG ROWS
#define POP_ROWS (ROWS + 1)
#define POP_X 156
#define POP_Y 108
#define POP_W 200
#define POP_H 80
#else
#define POP_ROWS ROWS
#define POP_X 172 // the popup's window (the Sound box's is 172, 112, 57, 32)
#define POP_Y (124 - POP_CREDIT * 16) // (ends at 188: the info bar starts at 193)
#define POP_W 168 // (the right margin as wide as the left one)
#define POP_H (64 + POP_CREDIT * 16)
#endif
#define VALUE_DX 112
// from the window's top: the text of option r (r = -1: the credit row) and
// the cursor box's top when g_PopRow is r (12 high, 4 apart: 16 a row)
#define POP_TEXT_Y(r) (4 + ((r) + POP_CREDIT) * 16)
#define POP_BOX_Y(r) (2 + ((r) + POP_CREDIT) * 16)
