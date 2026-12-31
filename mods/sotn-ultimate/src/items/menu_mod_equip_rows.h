// SPDX-License-Identifier: AGPL-3.0-or-later
// SOTN Ultimate: included by src/dra/menu.c (at file scope, in place)
// Saturn port: the third hand (game.h MOD_HOLDER_ON,
// mods/sotn-ultimate/src/items/mod_holder.h): an 8th equip row,
// MOD_HOLDER_SLOT, 11 px apart so the 8 fit the overview box (retail 7 rows, 13
// px), and an 8th button config row (action 8)
#define MOD_EQUIP_ROWS() (ModHolderOn() ? 8 : 7)
#if defined(MOD_ZHTW)
// zh-TW the overview's names are 12-dot glyphs (a cell
// drawn 3 dots above the text y; its first row is blank, its ink is the other
// 11), so with the holder the 8 rows are 12 px apart (96 px: the 97 high box
// holds them with no room to spare: the first cell starts on the top border,
// text y 27, its ink on y 25; the select bar is the ink's 11 rows, y 25; the
// icons' art starts a row below their cell, icon y 0x18). Without the holder
// the 7 rows keep retail's 13 px, text y 30, icon y 0x1A, bar y 0x1C. Each y is
// a * pitch + b of the row, a and b chosen so both pitches give those numbers
// (text: (row + 3) * pitch - 9 = 12 * row + 27 / 13 * row + 30; icon:
// (row + 2) * pitch = 12 * row + 24 / 13 * row + 26; bar: (row + 3) * pitch -
// 11 = 12 * row + 25 / 13 * row + 28), with one call of ModHolderOn() each as
// before
#define MOD_EQUIP_PITCH() (ModHolderOn() ? 12 : 13)
#define MOD_EQUIP_TEXT_FIRST (3 * MOD_EQUIP_PITCH() - 9)
#define MOD_EQUIP_TEXT_AT(row) (((row) + 3) * MOD_EQUIP_PITCH() - 9)
#define MOD_EQUIP_ICON_HALF() (5 * MOD_EQUIP_PITCH() / 2)
#define MOD_EQUIP_ICON_AT(row) (((row) + 2) * MOD_EQUIP_PITCH())
#define MOD_EQUIP_BAR_AT(row) (((row) + 3) * MOD_EQUIP_PITCH() - 11)
#else
#define MOD_EQUIP_PITCH() (ModHolderOn() ? 11 : 13)
#endif
#define MOD_BUTTON_ROWS() (ModHolderOn() ? 8 : 7)
// the equip select's other hand (two-handed weapons): none for the holder
#define MOD_HAND_PAIR() (D_801375D0 < 2)
static const char* const g_ModHolderStr = _S("Holder");
#if defined(MOD_PTBR)
#define MOD_HOLDER_STR (*(const char* const volatile*)&g_ModHolderStr)
#else
#define MOD_HOLDER_STR g_ModHolderStr
#endif
// the holder shows as the 3rd row, after the hands, as on the Saturn; its
// slot (cursorEquip) stays MOD_HOLDER_SLOT. Slot -> row on screen, and back
static s32 ModEquipRow(s32 slot) {
    if (!ModHolderOn() || slot < 2) {
        return slot;
    }
    return slot == MOD_HOLDER_SLOT ? 2 : slot + 1;
}
static s32 ModEquipSlot(s32 row) {
    if (!ModHolderOn() || row < 2) {
        return row;
    }
    return row == 2 ? MOD_HOLDER_SLOT : row - 1;
}
