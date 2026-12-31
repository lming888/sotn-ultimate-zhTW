#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
# zh-TW build: silent XA sectors at the end of the disc image.
#
# Some JP dub lines sit in the last few hundred sectors of the disc, and the
# game stops the drive only about half a second after a line ends: the read
# runs past the image's end (the worst line by 95 sectors). PCSX-Redux sends an
# error and carries on; DuckStation stops the motor and the next line starts a
# second late, so its end is cut. Real-time audio Form 2 sectors of file 0xFE
# (no voice or music uses it: the XA filter drops them) after the last one keep
# the drive reading silence instead.
#
# Each sector: sync, MSF header (BCD, LBA + 150), mode 2, the subheader twice
# (file 0xFE, channel 0x1F, submode 0x64 = real time + audio + form 2,
# coding 0), all-zero data (silent ADPCM), EDC 0 (form 2 allows it). The PVD's
# volume space size (LBA 16, offset 80, both byte orders) becomes the new total
# and that form 1 sector's EDC/ECC are computed again. The cue sheet is left
# alone (one track, its length is the bin's).
#
# Run twice: the second run sees the pad sectors at the end and writes nothing.
# The new image is written to <bin>.padtmp and renamed over <bin> only when
# complete, so a crash leaves the old image (and at most a stale .padtmp that
# the next run overwrites).
# Usage: pad_disc_tail.py BIN SECTORS
import os
import shutil
import struct
import sys

SECTOR = 2352
SYNC = b"\x00" + b"\xff" * 10 + b"\x00"
SUBHEADER = b"\xFE\x1F\x64\x00"
PVD_LBA = 16
VOLUME_SIZE = 24 + 80   # the PVD's data starts after sync, header and subheader


def bcd(n):
    return ((n // 10) << 4) | (n % 10)


def msf(lba):
    x = lba + 150
    return bytes([bcd(x // 4500), bcd(x // 75 % 60), bcd(x % 75)])


def pad_sector(lba):
    return SYNC + msf(lba) + b"\x02" + SUBHEADER * 2 + bytes(SECTOR - 24)


def is_pad_sector(s):
    return s[:12] == SYNC and s[15] == 2 and s[16:24] == SUBHEADER * 2


# EDC (CRC-32, polynomial 0xD8018001 reflected) and ECC (P and Q Reed-Solomon parity) of a mode 2 form 1 sector
EDC_TABLE = []
for _i in range(256):
    _e = _i
    for _ in range(8):
        _e = (_e >> 1) ^ (0xD8018001 if _e & 1 else 0)
    EDC_TABLE.append(_e)
ECC_F = [0] * 256
ECC_B = [0] * 256
for _i in range(256):
    _j = ((_i << 1) ^ (0x11D if _i & 0x80 else 0)) & 0xFF
    ECC_F[_i] = _j
    ECC_B[_i ^ _j] = _i


def edc(data):
    e = 0
    for b in data:
        e = (e >> 8) ^ EDC_TABLE[(e ^ b) & 0xFF]
    return e


def ecc_block(s, major_count, minor_count, major_mult, minor_inc, dest):
    # s: the sector from byte 12 on (header zeroed for mode 2); parity written at s[dest:]
    size = major_count * minor_count
    for major in range(major_count):
        index = (major >> 1) * major_mult + (major & 1)
        a = b = 0
        for _ in range(minor_count):
            t = s[index]
            index += minor_inc
            if index >= size:
                index -= size
            a ^= t
            b ^= t
            a = ECC_F[a]
        a = ECC_B[ECC_F[a] ^ b]
        s[dest + major] = a
        s[dest + major + major_count] = a ^ b


def form1_checksums(sector):
    """sector (bytearray, 2352) with EDC at 2072 and P/Q ECC at 2076/2248 computed again"""
    sector[2072:2076] = struct.pack("<I", edc(sector[16:2072]))
    s = bytearray(4) + sector[16:]          # from byte 12, the header zeroed (mode 2)
    ecc_block(s, 86, 24, 2, 86, 2076 - 12)
    ecc_block(s, 52, 43, 86, 88, 2248 - 12)
    sector[2076:] = s[2076 - 12:]
    return sector


def pad(bin_path: str, sectors: int) -> int:
    """append `sectors` silent XA sectors to bin_path and set the PVD's volume size; returns the new sector
    count (the old one when the image ends in pad sectors already)"""
    size = os.path.getsize(bin_path)
    if size % SECTOR:
        raise ValueError("%s: %d bytes is not whole %d-byte sectors" % (bin_path, size, SECTOR))
    count = size // SECTOR
    with open(bin_path, "rb") as f:
        f.seek((count - 1) * SECTOR)
        if is_pad_sector(f.read(SECTOR)):
            return count
        f.seek(PVD_LBA * SECTOR)
        pvd = bytearray(f.read(SECTOR))
    if pvd[24:30] != b"\x01CD001":
        raise ValueError("%s: no primary volume descriptor at LBA %d" % (bin_path, PVD_LBA))
    total = count + sectors
    pvd[VOLUME_SIZE:VOLUME_SIZE + 8] = struct.pack("<I", total) + struct.pack(">I", total)
    form1_checksums(pvd)
    tmp = bin_path + ".padtmp"
    shutil.copyfile(bin_path, tmp)
    with open(tmp, "r+b") as f:
        f.seek(PVD_LBA * SECTOR)
        f.write(pvd)
        f.seek(count * SECTOR)
        for lba in range(count, total):
            f.write(pad_sector(lba))
        f.flush()
        os.fsync(f.fileno())
    shutil.copymode(bin_path, tmp)
    os.replace(tmp, bin_path)
    return total


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("usage: pad_disc_tail.py BIN SECTORS")
    path, n = sys.argv[1], int(sys.argv[2])
    before = os.path.getsize(path) // SECTOR
    after = pad(path, n)
    if after == before:
        print("OK   disc tail already padded (%d sectors)" % after)
    else:
        print("OK   disc tail: %d silent sectors added (%d -> %d)" % (after - before, before, after))
