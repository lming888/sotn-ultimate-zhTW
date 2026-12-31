#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-or-later
# The first build of the zh-TW disc from a fresh clone (Ubuntu 24.04, WSL too).
#
#   MOD_ZHTW=1 bash mods/sotn-ultimate/tools/build_fresh.sh
#   SKIP_FETCH=1 ...   skip steps 1-3 (submodules, venv, dependencies: done already)
#   SKIP_PREP=1 ...    skip steps 1-4 as well
#
# Precondition: this is a clone with the
# three discs extracted into disks/ (disks/sotn.us.bin/.cue, disks/us/,
# disks/saturn/, disks/psp/), and the toolchain from tools/requirements-debian.txt,
# Go, Node 22+, Rust (cargo) installed.
#
# Why: mods/sotn-ultimate/tools/build_disc.sh assumes a tree that was built
# before (and a machine with the builder's toolchain). On a fresh clone it
# misses, in its own order:
#   - build/us/st{np3,no3,rno3}.map  (gen_np3_sconce.py)       -> step 5a
#   - the splat output, e.g. assets/dra/*.bin (port_saturn_icons.py) -> 5a
#   - bin/satxa, compiled by a later step (gen_no3_sounds.py)   -> 5b
#   - NODE as a full path (psp_dub.py checks it exists)         -> below
#   - build/mod-work/builder/audio/audio_core.js (psp_dub.py; emsdk 4.0.10 +
#     FFmpeg 7.1.1, README Requirements)                        -> 0, 5c
#   - the Saturn map converter's crates (`cargo build --offline`) -> 5d
#   - src/saturn/zero/gen/stgspr*.h (gen_mar_assets.py)         -> 5e
#   - include/lba_us.h naming the mod's disc files (build_charmenu.sh) -> 6
# Each step below says more. Steps that are done already are skipped.
#
# The maps: gen_np3_sconce.py reads
# build/us/stnp3.map, stno3.map and strno3.map (the address of the stage's
# gfxBanks table, to look up the retail bank pointers in disks/us/ST/*/*.BIN),
# but the build that makes those maps needs the headers the generator writes
# (src/st/{np3,no3,rno3}/mod_sconce.h). The stages' data sections are
# retail's (the mod does not move them), so vanilla NP3 / NO3 / RNO3
# (-DNO_MOD_ULTIMATE, include/game.h) give the same addresses. Step 5 links
# only those three overlays, from a build.ninja with the flag added (removed
# afterwards); no tracked file is changed. The real build then recompiles
# them with the mod on (ninja sees a different command line) and overwrites
# the maps.
VANILLA_OVLS=${VANILLA_OVLS:-"stnp3 stno3 strno3"}
set -euo pipefail
if [ -f ~/.profile ]; then source ~/.profile; fi
REPO=$(cd "$(dirname "$0")/../../.." && pwd)
cd "$REPO"
TLOG=$REPO/build/build_fresh_times.txt
mkdir -p build
: > "$TLOG"
step() { # name, command...
    local name=$1; shift
    local t0=$(date +%s)
    echo "=== [$(date +%T)] $name"
    "$@"
    local dt=$(( $(date +%s) - t0 ))
    printf '%-28s %4ds\n' "$name" "$dt" | tee -a "$TLOG"
}

venv() {
    [ -x .venv/bin/python ] || python3 -m venv .venv
    .venv/bin/pip install -q -r tools/requirements-python.txt
    .venv/bin/pip install -q -r mods/sotn-ultimate/tools/requirements.txt
}

vanilla_maps() {
    local o missing=""
    for o in $VANILLA_OVLS; do
        # (ld writes the map even when the link fails: the .elf is the proof)
        [ -f "build/us/$o.elf" ] && grep -qE "0x[0-9a-f]+ +gfxBanks$" "build/us/$o.map" 2>/dev/null ||
            missing="$missing $o"
    done
    echo "vanilla maps to build:${missing:- none}"
    # build.ninja as gen.py writes it, with -DNO_MOD_ULTIMATE on every compile
    # and these as its only default targets: `split` (splat for every
    # overlay: the generators read its output too, e.g. port_saturn_icons.py
    # assets/dra/g_PalEquipIcon.bin; splat does not depend on the flag, so the
    # real build keeps it) and the overlays. The stamp file makes ./sotn.sh
    # build keep it, so the tool still fetches and places its own build deps
    # (bin/cc1-psx-26, bin/sotn-assets: EnsureBuildDeps) before ninja runs
    SKIP_CHECK=1 VERSION=us .venv/bin/python tools/builds/gen.py
    sed -i 's/-DSOTN_STR/-DSOTN_STR -DNO_MOD_ULTIMATE/g' build.ninja
    echo "NO_MOD_ULTIMATE added to $(grep -c NO_MOD_ULTIMATE build.ninja) lines"
    printf 'default split\n' >> build.ninja
    for o in $missing; do
        printf 'default build/us/%s.elf\n' "$o" >> build.ninja
        # objects from an earlier failed try (an empty object from a failed
        # cpp has the same command line and inputs: ninja would keep it)
        rm -rf "build/us/src/st/${o#st}"
    done
    printf 'us,SKIP_CHECK' > build.ninja.version
    # NO3's cutscene.c includes mod_psp_script.h (written by psp_script.py,
    # .gitignore'd) even with the mod off; with no file, cpp fails, the
    # cc1 | as pipe still makes an empty object and the link fails. An empty
    # placeholder for this build only (psp_script.py writes the real one)
    local ph=""
    if [ ! -f src/st/no3/mod_psp_script.h ]; then
        printf '// build_fresh.sh placeholder (vanilla NO3 build only)\n' > src/st/no3/mod_psp_script.h
        ph=src/st/no3/mod_psp_script.h
    fi
    SKIP_CHECK=1 ./sotn.sh build us
    [ -z "$ph" ] || rm -f src/st/no3/mod_psp_script.h
    # forget the vanilla ninja file: the next ./sotn.sh build regenerates it
    # (and ninja recompiles them with the mod on: the command line differs)
    rm -f build.ninja build.ninja.version
    for o in $VANILLA_OVLS; do
        echo "$o: $(grep -E "0x[0-9a-f]+ +gfxBanks$" "build/us/$o.map")"
    done
}

# The builder's audio module (mods/sotn-ultimate/README.md, Requirements:
# emsdk 4.0.10 and the FFmpeg 7.1.1 source). psp_dub.py, and the builder's
# TypeScript steps whose maths come from its dsp.c, need
# build/mod-work/builder/audio/audio_core.js. The exact emsdk version matters
# for a byte-identical disc. Installed once in $HOME, shared by clones.
EMSDK=${EMSDK:-$HOME/emsdk}
FFMPEG_SRC=${FFMPEG_SRC:-$HOME/ffmpeg-7.1.1}
export EMSDK FFMPEG_SRC
audio_toolchain() {
    if [ ! -f "$EMSDK/upstream/emscripten/emcc" ]; then
        [ -d "$EMSDK" ] || git clone -q https://github.com/emscripten-core/emsdk.git "$EMSDK"
        (cd "$EMSDK" && ./emsdk install 4.0.10 && ./emsdk activate 4.0.10)
    fi
    (source "$EMSDK/emsdk_env.sh" >/dev/null 2>&1 && emcc --version | head -1)
    if [ ! -f "$FFMPEG_SRC/configure" ]; then
        curl -sSfL -o "$HOME/ffmpeg-7.1.1.tar.xz" https://ffmpeg.org/releases/ffmpeg-7.1.1.tar.xz
        tar -C "$HOME" -xJf "$HOME/ffmpeg-7.1.1.tar.xz"
    fi
    head -1 "$FFMPEG_SRC/RELEASE"
}
audio_module() {
    local js=build/mod-work/builder/audio/audio_core.js
    if [ -f "$js" ]; then echo "$js already there"; return; fi
    MOD_WORK=$PWD/build/mod-work bash mods/sotn-ultimate/tools/builder/native/build.sh
}
# bin/satxa: gen_saturn_music.py compiles it (this same command), but
# build_disc.sh runs gen_no3_sounds.py, which calls it, 17 lines earlier
# (only when missing or older than satxa.c, as gen_saturn_music.py: a fresh
# binary is newer than every cached encode, which are then all redone)
satxa() {
    local src=mods/sotn-ultimate/tools/satxa.c
    if [ -x bin/satxa ] && [ ! bin/satxa -ot "$src" ]; then echo "bin/satxa current"; return; fi
    mkdir -p bin
    gcc -O2 -Wall -o bin/satxa "$src" -lm
}

# build_disc.sh defaults NODE to "node", but psp_dub.py checks
# os.path.exists(NODE) along with its other inputs: give it the full path
NODE=${NODE:-$(command -v node)}
export NODE

# gdn_assets.py (build_gdn.sh and the other new stages) builds the Saturn map
# converter with `cargo build --offline`: its crates (Cargo.lock) must be in
# the cargo cache first
crates() {
    cargo fetch --manifest-path tools/saturn/assets/Cargo.toml
}

# gen_mar_assets.py (the Saturn Maria's graphics, run when
# build/us/mod/mar/mar_sprites.h is missing) reads the Saturn decomp's
# generated src/saturn/zero/gen/stgspr0-14.h: the Saturn asset config, as
# upstream's tool extracts and rebuilds it (none of its sources is CD3)
saturn_assets() {
    if [ -f src/saturn/zero/gen/stgspr14.h ]; then echo "Saturn headers already there"; return; fi
    ./sotn.sh extract-assets config/assets.saturn.yaml
    ./sotn.sh build-assets config/assets.saturn.yaml
    ls src/saturn/zero/gen/stgspr*.h | wc -l
}

# The disc: build_disc.sh, with one fresh-tree repair. DRA's code for the
# mod's disc files is compiled only when include/lba_us.h names them
# (src/dra/cd.c: OFF_BIN_RIC2 != 0 ...), and only make disk writes that
# header, but build_charmenu.sh (which needs that code: ModCharSdLocs) runs
# before make disk. The clone's lba_us.h is upstream's (no mod files), so the
# first pass stops there. By then every disc file is built but SELRIC2.BIN
# (build_selric2.py, from the SEL and RIC2 already built): make it, write the
# header as make disk does (sotn.sh disk --lba-dry-run) and build again;
# build_disc.sh's own rerun absorbs what moves after that (ARC_F2 grows)
disc() {
    local log=build/build_fresh_disc_pass1.log
    if bash mods/sotn-ultimate/tools/build_disc.sh 2>&1 | tee "$log"; then return 0; fi
    if grep -q "OFF_BIN_MARIA " include/lba_us.h || ! grep -q "^FAIL charmenu" "$log"; then
        return 1
    fi
    echo "=== [$(date +%T)] seeding include/lba_us.h (pass 1 stopped at charmenu)"
    (cd mods/sotn-ultimate/tools && python3 build_selric2.py)
    VERSION=us ./sotn.sh disk --lba-dry-run > build/lba_seed.h
    grep -q "OFF_BIN_MARIA " build/lba_seed.h
    cp build/lba_seed.h include/lba_us.h
    echo "=== [$(date +%T)] build_disc.sh pass 2"
    bash mods/sotn-ultimate/tools/build_disc.sh
}

# include/game.h includes mods/sotn-ultimate/include/game_mod.h, which
# includes mod_ptbr_build.h (.gitignore'd): build_disc.sh writes this same
# one-line file first thing, but `make extract` (it runs cpp on the stage
# headers) comes before it
ptbr_header() {
    [ -f mods/sotn-ultimate/include/mod_ptbr_build.h ] ||
        printf '// Written by mods/sotn-ultimate/tools/build_ptbr.py --header\n' \
            > mods/sotn-ultimate/include/mod_ptbr_build.h
    [ -f mods/sotn-ultimate/include/mod_zhtw_build.h ] ||
        printf '// Written by mods/sotn-ultimate/tools/build_zhtw.py --header (MOD_ZHTW=1: the zh-TW build)\n' \
            > mods/sotn-ultimate/include/mod_zhtw_build.h
}

T0=$(date +%s)
step "0 audio toolchain"        audio_toolchain
if [ "${SKIP_PREP:-0}" != 1 ]; then
    if [ "${SKIP_FETCH:-0}" != 1 ]; then
        step "1 submodules"    git submodule update --init --recursive
        step "2 python venv"   venv
        step "3 update-deps"   make update-dependencies
    fi
    step "4 headers"           ptbr_header
    step "4a extract"          make -j"$(nproc)" extract
    step "4b build_assets"     make build_assets
fi
. .venv/bin/activate
step "5a split + vanilla maps" vanilla_maps
step "5b satxa"                satxa
step "5c audio module"         audio_module
step "5d cargo crates"         crates
step "5e saturn assets"        saturn_assets
step "6 build_disc.sh"         disc
printf '%-28s %4ds\n' "total" "$(( $(date +%s) - T0 ))" | tee -a "$TLOG"
ls -la build/sotn_ultimate.bin
md5sum build/sotn_ultimate.bin build/sotn.us.bin
echo BUILD_FRESH_DONE