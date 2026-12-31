# SPDX-License-Identifier: AGPL-3.0-or-later
"""ric_nobss.py --cut | --check: RIC.BIN without its BSS (MOD_ZHTW builds: game_mod.h's
MOD_RIC_NOBSS; build_disc.sh).

RIC.BIN must take exactly its retail 116 sectors: the disc's files follow one another
(config/disk.us.lba), and src/dra/cd.c and SEL have the sectors of the files after it as literals.
objcopy writes the overlay's BSS into it as zeros: with the Easy commands
(mods/sotn-ultimate/src/commands/simple_cmd.h) the file no longer fits. A zh-TW build cuts the
BSS off and fills the file with zeros to the end of its 116 sectors (DRA reads that many bytes,
include/lba_us.h LEN_BIN_RIC: zeros into the BSS's first part, below 0x80176000); src/ric/pl_main.c
(RicBssClear) zeroes the whole BSS at the first init after each load of the file.

The BSS is the linker's: ric_BSS_START..ric_BSS_END (build/us/ric.ld, nm build/us/ric.elf), which
must end the overlay (ric_VRAM_END) and be all zero in the file.

--cut    after the build: RIC.BIN cut at ric_BSS_START, then 0 to 116 sectors (already done: left
         as it is)
--check  after make disk: RIC.BIN and RIC2.BIN (made from it) are 116 sectors long, all zero from
         ric_BSS_START on; prints what is left of the 116 sectors and of the RAM up to the stage
         overlays (0x80180000); both fail when the BSS ends past 0x80180000 (the 116 sectors
         no longer bound the RAM the overlay takes)
"""
import os
import subprocess
import sys

RIC = "build/us/RIC.BIN"
RIC2 = "build/us/RIC2.BIN"
SECTORS = 116           # the retail RIC.BIN's (DRA's file table)
RAM_END = 0x80180000    # the stage overlay's address


def fail(msg):
    print("FAIL ric_nobss: " + msg)
    sys.exit(1)


def syms():
    out = subprocess.run(["mipsel-linux-gnu-nm", "build/us/ric.elf"], capture_output=True, text=True,
                         check=True).stdout
    s = {}
    for line in out.split("\n"):
        f = line.split()
        if len(f) == 3 and f[2] in ("ric_VRAM", "ric_BSS_START", "ric_BSS_END", "ric_VRAM_END"):
            s[f[2]] = int(f[0], 16)
    if len(s) != 4:
        fail("build/us/ric.elf lacks %s" % sorted({"ric_VRAM", "ric_BSS_START", "ric_BSS_END",
                                                   "ric_VRAM_END"} - set(s)))
    if s["ric_BSS_END"] != s["ric_VRAM_END"] or not s["ric_VRAM"] <= s["ric_BSS_START"] <= s["ric_BSS_END"]:
        fail("the BSS 0x%08x-0x%08x is not the overlay's tail (it ends at 0x%08x)"
             % (s["ric_BSS_START"], s["ric_BSS_END"], s["ric_VRAM_END"]))
    return s


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    if mode not in ("--cut", "--check"):
        sys.exit("usage: ric_nobss.py --cut | --check")
    s = syms()
    if s["ric_BSS_END"] > RAM_END:   # (the 116 sectors no longer bound it: the file lacks the BSS)
        fail("the BSS ends at 0x%08x, past 0x%08x (the stage overlay)" % (s["ric_BSS_END"], RAM_END))
    cut = s["ric_BSS_START"] - s["ric_VRAM"]
    full = s["ric_BSS_END"] - s["ric_VRAM"]
    size = SECTORS * 2048
    if cut > size:
        fail("the code and data (%d bytes, up to ric_BSS_START) do not fit RIC.BIN's %d sectors" % (cut, SECTORS))
    with open(RIC, "rb") as f:
        data = f.read()
    if mode == "--cut":
        if len(data) == full:
            if data[cut:].strip(b"\x00"):
                fail("%s's BSS (0x%x-0x%x) is not all zero" % (RIC, cut, full))
            with open(RIC, "wb") as f:
                f.write(data[:cut] + bytes(size - cut))
        elif len(data) != size or data[cut:].strip(b"\x00"):
            fail("%s is %d bytes: neither the overlay with its BSS (%d) nor cut (%d, 0 from %d)"
                 % (RIC, len(data), full, size, cut))
        return
    for path in (RIC, RIC2):
        if not os.path.exists(path):
            fail("no " + path)
        with open(path, "rb") as f:
            d = f.read()
        if len(d) != size or d[cut:].strip(b"\x00"):
            fail("%s is %d bytes, not %d sectors with 0 from 0x%x (ric_BSS_START; a later build made it again?)"
                 % (path, len(d), SECTORS, cut))
    print("RIC.BIN: %d bytes of code and data, then 0 to its %d sectors (%d bytes left); BSS 0x%08x-0x%08x "
          "(%d bytes) zeroed by RicInit; RAM to 0x%08x (%d free before 0x%08x)"
          % (cut, SECTORS, size - cut, s["ric_BSS_START"], s["ric_BSS_END"], full - cut, s["ric_BSS_END"],
             RAM_END - s["ric_BSS_END"], RAM_END))

if __name__ == "__main__":
    main()
