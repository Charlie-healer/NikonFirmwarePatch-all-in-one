#!/usr/bin/env python3
"""Guard: no residual 0xC41 message id rides the committed SP AF data.

The SP AF page title moved off 0xC41 (decimal 3137, the first string id
of the opengate N-RAW group) to 0xCB3 (decimal 3251, past the highest
registered id 3250) in two waves.  The 2026-12-06 move covered the three
code-side touchpoints: the classifier cmp and the data-tail id word of
z8spaf/src/core.S, the nine trampoline cmps of z8spaf/src/text.S, and the
two title words of page-data.bin.  The 2026-12-08 move covered the fourth
touchpoint the first wave missed: z8spaf/data/rows96.bin, the carried
96-row table, rows 17 (photo item 0x33A5) and 95 (video g6 item 0x31F3)
requesting the title id at their two id fields (in-row offsets 0 and 8 of
the 44-byte row), four little-endian words at file offsets 748, 756, 4180
and 4188.  On a real camera those label lookups hit string table row 3137,
so the「活动拍摄对象侦测选项」menu rows showed the N-RAW 3:2 resolution
text「[FX] 8256×5504  30p」instead.

The sweep scans every *.bin under z8spaf/data/ -- the four build inputs
the emitter carries (page-data, rows96, events96, z9-slice) and the three
differential oracles -- at both u16 and u32 little-endian widths, because
a residual id can ride either.  The source-side guard of tests/
test_spaf_message_ids.py cannot see these bytes: the row table's id
fields are data, not cmp immediates, so a data-file residue needs its own
sweep.

One legal 0xC41 exists in a non-request context: oracle/core-lite.bin,
offset 1484.  The oracle is the unmodified v36-lite reference binary,
hash-pinned like every data file, and its data tail carries the upstream
SP message id block {0xC40, 0xC41, 0xC42} with the original title id.
Oracle bytes never enter a firmware image (the differential layer
compares execution against them, it does not emit them), so the word is
not a lookup anyone performs; it is whitelisted below, entry by entry,
and the companion test fails if the bytes under a whitelist entry stop
matching, so the exemption cannot rot into a blanket one.

Runs anywhere; needs no firmware, capstone or unicorn.  Run directly:
python -B tests/test_spaf_data_message_ids.py
"""
import sys
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'z8spaf' / 'data'

OLD_TITLE_ID = 0xC41  # decimal 3137, the opengate-nraw first string id
WIDTHS = (2, 4)  # u16 and u32 little-endian scans

# (file under z8spaf/data, width, offset): the one occurrence the sweep
# exempts.  oracle/core-lite.bin +0x5CC is the upstream v36-lite message
# id block {0xC40, 0xC41, 0xC42}; reference bytes only, never emitted.
WHITELIST = {
    ('oracle/core-lite.bin', 2, 1484),
    ('oracle/core-lite.bin', 4, 1484),
}


def occurrences(data, width):
    """Every offset where the little-endian `width`-byte 0xC41 appears."""
    needle = OLD_TITLE_ID.to_bytes(width, 'little')
    return [i for i in range(len(data) - width + 1)
            if data[i:i + width] == needle]


def data_files():
    """Every committed data or oracle file, in path order."""
    return sorted(DATA.rglob('*.bin'), key=lambda p: p.relative_to(DATA).as_posix())


class SpafDataMessageIdTests(unittest.TestCase):

    def test_no_residual_title_id_in_the_data_files(self):
        # Parser sanity: the sweep must see the seven committed files
        # (four build inputs plus three oracles), or a rename or a move
        # silenced it.
        names = [p.relative_to(DATA).as_posix() for p in data_files()]
        self.assertEqual(names, [
            'events96.bin', 'oracle/arena-v35.bin', 'oracle/core-lite.bin',
            'oracle/tail-region.bin', 'page-data.bin', 'rows96.bin',
            'z9-slice.bin'])
        hits = []
        for path in data_files():
            rel = path.relative_to(DATA).as_posix()
            data = path.read_bytes()
            for width in WIDTHS:
                for off in occurrences(data, width):
                    if (rel, width, off) not in WHITELIST:
                        hits.append('%s: u%d 0x%X at offset %d (decimal %d)'
                                    % (rel, width * 8, OLD_TITLE_ID, off,
                                       OLD_TITLE_ID))
        self.assertFalse(
            hits,
            'Residual 0xC41 message id in the SP AF data files: '
            + '; '.join(hits))

    def test_the_whitelist_entries_still_name_real_occurrences(self):
        # A whitelist entry whose bytes no longer hold 0xC41 is stale:
        # remove it, so the exemption stays exact.
        for rel, width, off in sorted(WHITELIST):
            path = DATA / rel
            self.assertTrue(path.is_file(), 'whitelist names a missing file: %s' % rel)
            data = path.read_bytes()
            self.assertTrue(off + width <= len(data),
                            'whitelist offset %d runs past %s' % (off, rel))
            self.assertEqual(int.from_bytes(data[off:off + width], 'little'),
                             OLD_TITLE_ID,
                             'stale whitelist entry: %s u%d offset %d no '
                             'longer holds 0x%X' % (rel, width * 8, off,
                                                    OLD_TITLE_ID))


if __name__ == '__main__':
    unittest.main(verbosity=2)
