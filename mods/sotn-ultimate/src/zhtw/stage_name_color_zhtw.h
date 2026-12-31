// SPDX-License-Identifier: AGPL-3.0-or-later
// zh-TW (MOD_ZHTW only): the area name banners' text colour and how long they stay,
// read by src/st/e_stage_name_us.h and src/st/stage_name_dissolver.h (every stage).
//
// The colour is the text prims' vertex colour at full brightness: 128 draws the
// picture as it is (the retail grey, white as the JP banners), above 128 brightens
// that channel (to 255, twice). The fill, the second half's fade and the dissolve
// strips take it, scaled by their brightness (v * ZH_SN_x >> 7).
#define ZH_SN_R 128
#define ZH_SN_G 128
#define ZH_SN_B 128

// frames the banner stays fully shown on top of the retail 64 before it dissolves
// (about 2 s longer)
#define ZH_SN_HOLD 120
