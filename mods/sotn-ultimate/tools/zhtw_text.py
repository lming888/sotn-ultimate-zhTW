# SPDX-License-Identifier: AGPL-3.0-or-later
"""What build_zhtw.py checks of the translation tables (mods/sotn-ultimate/zhtw/strings) as it writes
them: the control codes, the characters, and that each translation still belongs to its original.

zhtw/source_hashes.tsv has `id hash`, a hash of each original (no original text). It binds a
translation to the original it was made for: ids carry ordinals, so a string added or dropped before
them moves every later id.
"""
import hashlib
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import zhtw_glyphs as G  # noqa: E402

SOURCE_HASHES = HERE.parent / "zhtw" / "source_hashes.tsv"
# Characters Traditional Chinese text uses that neither big5 nor cp950 can encode: the katakana
# middle dot in names, and the build's own small glyphs (the relics' small +10)
TW_EXTRA_ALLOWED = frozenset("・") | frozenset(G.SMALL_GLYPHS)


def is_control(token):
    """A control code: first byte below 0x20, and not {07} (the apostrophe)."""
    return int(token[1:3], 16) < 0x20 and token.upper() != "{07}"


def is_tw_char(ch):
    """Can a Traditional Chinese text hold ch?"""
    if ch in TW_EXTRA_ALLOWED:
        return True
    for codec in ("big5", "cp950"):
        try:
            ch.encode(codec)
            return True
        except UnicodeEncodeError:
            pass
    return False


def source_hash(text):
    """the hash source_hashes.tsv keeps of an original (all.tsv's text column)"""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def read_source_hashes(path):
    """source_hashes.tsv -> {id: hash}. OSError when there is no file; ValueError for a line that
    is not `id<TAB>hash` or an id given twice. # lines and the header are skipped."""
    out = {}
    with open(path, encoding="utf-8-sig", newline="") as f:
        for n, line in enumerate(f, 1):
            line = line.rstrip("\r\n")
            if not line.strip() or line.startswith("#") or line == "id\thash":
                continue
            p = line.split("\t")
            where = "%s:%d" % (Path(path).name, n)
            if len(p) != 2 or not re.fullmatch(r"[0-9a-f]{16}", p[1]):
                raise ValueError("%s: want id<TAB>hash" % where)
            if p[0] in out:
                raise ValueError("%s: %s given twice" % (where, p[0]))
            out[p[0]] = p[1]
    return out


def source_problems(texts, ids, hashes):
    """[(id, why)] of the translated ids not bound to their original: texts {id: the extraction's
    original}, ids the translated ids (in the order reported), hashes read_source_hashes()"""
    out = []
    for i in ids:
        if i not in texts:
            out.append((i, "id not in the extraction"))
        elif i not in hashes:
            out.append((i, "not in source_hashes.tsv"))
        elif hashes[i] != source_hash(texts[i]):
            out.append((i, "the original changed since source_hashes.tsv"))
    return out
