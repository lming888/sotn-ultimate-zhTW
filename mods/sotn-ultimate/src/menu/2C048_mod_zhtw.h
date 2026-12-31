// SOTN Ultimate zh-TW: the heap block (0x801F0000, build_zhtw.py) read straight
// onto the heap by one demo-key load: the file in MONSTER2.BIN (MOD_ZHTW_SIZE
// bytes: 0x8000 of padding, the block, the magic again in its last word) goes
// to DEMO_KEY_PTR 0x801E8000, so the block lands on 0x801F0000 and the tail
// magic on 0x801F0000 + MOD_ZHTW_TAIL (the header gives both, from
// zhtw_glyphs.AREA_SIZE; was 0x801F77FC). The block is in when both magics are:
// the tail is read last (the head comes as soon as the block's first sector
// does), and the head is the word the BIOS's InitHeap clears (main() runs it
// again on a reset that kept RAM). Then the block's ZhtwInstall (the address at
// +0x0C) hooks DRA's Kanji ROM glyph function; ZhtwInstall does nothing once
// the hook is in. Whenever the CD is idle and this SEL's own load is not
// running, the demo-key file's loc and size go back to DRA's own values
// (constants, not saved ones: a soft reset mid-load leaves them changed, and
// reloads SEL with this flag at 0). Written small: SEL has little room left. 0:
// not tried; 1: loading; -1: the load is over without the block (the BIOS
// glyphs)
static s32 g_ModZhtwLoading;
// 1: still loading (call again next frame); 0: go on
s32 ModZhtwLoad(void) {
    s32* lba = (s32*)MOD_ZHTW_DEMOKEY; // g_LbaBinDemokey: [0] loc, [2] size
    s32* state = &g_ModZhtwLoading;
    u32* blob = MOD_ZHTW_BLOB;
    s32 loading = *state;

    if (loading < 0) {
        return 0;
    }
    if (g_CdStep != CdStep_None) {
        return 1;
    }
    lba[0] = MOD_ZHTW_DEMOLOC;
    lba[2] = 0x2000; // DRA's own (build_zhtw.py --apply checks both)
    if (blob[0] == MOD_ZHTW_MAGIC && blob[MOD_ZHTW_TAIL / 4] == MOD_ZHTW_MAGIC) {
        ((void (**)(void))blob)[3](); // *(0x801F000C): ZhtwInstall
        return 0;
    }
    if (loading) {
        *state = -1;
        return 0;
    }
    *state = 1;
    lba[0] = OFF_BIN_MONSTER2 + MOD_ZHTW_SECTOR;
    lba[2] = MOD_ZHTW_SIZE;
    g_LoadOvlIdx = 0;
    g_LoadFile = CdFile_DemoKey;
    g_CdStep = CdStep_LoadInit;
    return 1;
}
