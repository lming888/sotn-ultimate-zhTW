#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-or-later
# Saturn port mod: BIN/MAR.BIN, the Saturn's playable Maria.
#
# The Saturn Maria (MARIA.PRG) is a fork of the Saturn Richter player code
# with her own sprites, animations and attacks. The same here: MAR.BIN is
# src/ric compiled a second time with -DMOD_MARIA_SAT (the deltas are under
# that define, generated data in build/us/mod/mar/) and linked by a copy of
# RIC's linker script. src/dra/cd.c loads it instead of RIC.BIN when
# g_PlayableCharacter == PLAYER_MARIA.
#
# Usage: build_mar.sh [--same]   (--same: no define; must equal RIC.BIN)
set -euo pipefail
cd "$(dirname "$0")/../../.."
OUT=build/us/mod/mar
mkdir -p "$OUT"
DEF=-DMOD_MARIA_SAT
if [ "${1:-}" = "--same" ]; then DEF=; fi

# MOD_ZHTW: as build_zhtw.py --header wrote it for this build; LEAN with it
# (game_mod.h's MOD_MAR_LEAN)
ZHTW=0
if grep -qx "#define MOD_ZHTW" mods/sotn-ultimate/include/mod_zhtw_build.h; then ZHTW=1; fi
LEAN=0
if [ "$ZHTW" = 1 ]; then LEAN=1; fi
# Code the Saturn Maria never reaches, left out to make room in her player
# region for the Easy commands
# (LEAN: MOD_ZHTW builds; without it MARIA.BIN stays as it
# was).
# - pl_debug.c, the whole file (RicDebug, RicDebugOff and their helpers; an
#   empty object keeps mar.ld's sections): RicDebug's one caller is RicMain's
#   "g_DebugPlayer && RicDebug()", and g_DebugPlayer (main BSS 0x80098850) is
#   never set on US: the only instruction in the built overlays that writes it
#   is MainGame's "sw zero" (src/dra/42398.c "g_DebugPlayer = 0"; the "= 1"
#   is VERSION_HD). src/ric/pl_main.c makes RicDebug() false and
#   RicDebugOff() a plain flag clear under MOD_MARIA_SAT with MOD_MAR_LEAN, so
#   nothing refers to the file.
# - MAR_DROP, single functions (file:function): taken out of the compiler's
#   output from ".globl" to ".end" (with their jump tables, which are inside).
#   Calls between files and within a file name the function (no section
#   offsets), so if anything still called one the link would fail.
#   - RicDoCrash (the item crash): its two callers, RicCheckInput's
#     CHECK_CRASH (pl_collision.c) and the stand step's Triangle
#     (pl_steps.c), are compiled only without MOD_MARIA_SAT: she has no item
#     crash (Saturn 060A9CE8 is a stub; her Triangle is the backdash)
#   - func_8015E484: no caller in src/ric at all (only its definition; the
#     Saturn's Richter header lists it, src/ric/pl_header.c does not)
MAR_DROP="pl_setstep.c:RicDoCrash pl_collision.c:func_8015E484"
# the asm without the given functions; fails if one of them is not there
drop_funcs() {
    awk -v drop="$1" '
        BEGIN { n = split(drop, a, " "); for (i = 1; i <= n; i++) want[a[i]] = 1 }
        $1 == ".globl" && ($2 in want) { skip = $2; seen[$2] = 1 }
        !skip { print }
        skip && $1 == ".end" && $2 == skip { skip = "" }
        END {
            if (skip) { print "FAIL build_mar: no .end for " skip > "/dev/stderr"; exit 1 }
            for (k in want) if (!(k in seen)) {
                print "FAIL build_mar: " k " not found to leave out" > "/dev/stderr"; exit 1
            }
        }'
}
objs=""
for c in src/ric/*.c; do
    b=$(basename "$c")
    drop=""
    if [ -n "$DEF" ] && [ "$LEAN" = 1 ]; then
        if [ "$b" = pl_debug.c ]; then
            mipsel-linux-gnu-as -march=r3000 -o "$OUT/$b.o" /dev/null
            continue
        fi
        for d in $MAR_DROP; do
            if [ "${d%%:*}" = "$b" ]; then drop="$drop ${d#*:}"; fi
        done
    fi
    VERSION=us mipsel-linux-gnu-cpp $DEF -I"$OUT" -Isrc/ric -lang-c -Iinclude -Iinclude/psxsdk \
        -undef -Wall -fno-builtin -Dmips -D__GNUC__=2 -D__OPTIMIZE__ -D__mips__ -D__mips \
        -Dpsx -D__psx__ -D__psx -D_PSYQ -D__EXTENSIONS__ -D_MIPSEL -D_LANGUAGE_C \
        -DLANGUAGE_C -DNO_LOGS -DHACKS -DUSE_INCLUDE_ASM -D_internal_version_us -DSOTN_STR \
        "$c" | tools/sotn_str/target/release/sotn_str process |
        iconv --from-code=UTF-8 --to-code=Shift-JIS |
        bin/cc1-psx-26 -G0 -w -funsigned-char -fpeephole -ffunction-cse \
            -fpcc-struct-return -fcommon -fverbose-asm -msoft-float -g -quiet \
            -mcpu=3000 -fgnu-linker -mgas -gcoff -O2 |
        python3 tools/maspsx/maspsx.py --expand-div --aspsx-version=2.34 |
        python3 mods/sotn-ultimate/tools/align_bss.py |
        drop_funcs "$drop" |
        mipsel-linux-gnu-as -Iinclude -march=r3000 -mtune=r3000 -no-pad-sections \
            -O1 -G0 -o "$OUT/$b.o"
done
sed "s#build/us/src/ric/#$OUT/#g; s/\bric_/mar_/g" build/us/ric.ld > "$OUT/mar.ld"
# DRA data Maria's code reads that Richter's never did (US addresses)
echo "g_ClutIds = 0x8003C104;" > "$OUT/mar_syms.txt"
# DRA's XA volumes (BSS, fixed: check_dra_layout.sh), for her music ducking
echo "g_CdVolume = 0x8013B668;" >> "$OUT/mar_syms.txt"
echo "g_XaMusicVolume = 0x80139820;" >> "$OUT/mar_syms.txt"
# DRA's stopwatch music-mute state (main BSS), for her time stop
echo "D_8006BB00 = 0x8006BB00;" >> "$OUT/mar_syms.txt"
# the Richter animations she never uses are aliases (gen_mar_assets.py
# MAR_UNUSED): stop if her code refers to one
if [ -s "$OUT/mar_unused.txt" ]; then
    used=$(mipsel-linux-gnu-objdump -r "$OUT"/*.c.o | awk '{print $3}' | sort -u |
        grep -xFf "$OUT/mar_unused.txt" || true)
    if [ -n "$used" ]; then
        echo "FAIL MAR uses animations gen_mar_assets.py MAR_UNUSED drops: $used"
        exit 1
    fi
fi
# her byte-identical animations, written once (gen_mar_assets.py)
cat "$OUT/mar_alias.txt" >> "$OUT/mar_syms.txt"
mipsel-linux-gnu-ld -nostdlib --no-check-sections -Map "$OUT/mar.map" -T "$OUT/mar.ld" \
    -T config/undefined_syms.us.txt -T build/us/config/undefined_funcs_auto.us.ric.txt \
    -T build/us/config/undefined_syms_auto.us.ric.txt -T "$OUT/mar_syms.txt" -o "$OUT/mar.elf"
mipsel-linux-gnu-objcopy -O binary "$OUT/mar.elf" build/us/MARIA.BIN
# no misaligned access to her statics (mods/sotn-ultimate/tools/align_bss.py)
python3 mods/sotn-ultimate/tools/check_align.py "$OUT/mar.elf" | tail -1
# the player region ends where stage overlays start
end=$(mipsel-linux-gnu-nm "$OUT/mar.elf" | awk '$3=="mar_BSS_END"{print $1}')
if [ -z "$end" ]; then end=$(mipsel-linux-gnu-nm -n "$OUT/mar.elf" | tail -1 | cut -c1-8); fi
if [ $((16#$end)) -gt $((0x80180000)) ]; then
    echo "FAIL MAR ends at 0x$end, past the player region (0x80180000)"
    exit 1
fi
echo "MARIA.BIN $(stat -c %s build/us/MARIA.BIN) bytes, ends at 0x$end (free $((0x80180000 - 16#$end)))"
