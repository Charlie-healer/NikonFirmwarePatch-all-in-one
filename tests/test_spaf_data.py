#!/usr/bin/env python3
"""Pin the carried data and differential-test oracles of the native SP AF port.

The four files directly under z8spaf/data/ are the build inputs of the
port: page-data, rows96 and events96 are the frozen menu records the
emitter re-points, and z9-slice is the Z9-derived producer slice the arena
rebuild starts from.  The three files under z8spaf/data/oracle/ are the
original reference bytes the differential tests of Tasks 2 to 9 compare
the native compose against: core-lite and arena-v35 are the unmodified
v36-lite binaries (the SP core and the arena), and tail-region is the
v36-lite composed tail region at 0x40F41028..0x40F433EC.  arena-v35 is
also the file z9-slice was sliced from, so it doubles as the extraction
evidence for that one slice.  These committed bytes replaced the old
vendor fetch of the retired overlay chain: no vendor directory and no
prepare tool exists any more, and the data is part of the repository.

Every file is committed to git (the *.bin ignore rule is lifted for exactly
these paths in .gitignore), so the size and sha256 pins below hold the
checkout itself: a changed, truncated or replaced byte fails this test before
any build or differential run consumes it.  The digests were computed once
from the hash-locked v36-lite vendor snapshot (South-Bridge/
z8-single-point-subject-detection, tag v36-lite, commit f1f6ac97) and are
independent of any code that reads the files.  z8spaf/NOTICE carries the
provenance, the extraction map and the upstream lock digests; the three
NOTICE needles below make sure it names the release, the commit and the
license it is distributed under.

Runs anywhere with plain python3; needs no firmware, capstone or unicorn.
"""
import hashlib
import sys
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'z8spaf' / 'data'

# name -> (byte count, sha256).  Sizes are design facts of the port; digests
# pin the exact extraction from the vendor snapshot (see z8spaf/NOTICE).
PINNED = {
    # Frozen menu records and the Z9 producer slice (build inputs of the emitter).
    # page-data.bin carries the 2026-12-06 title-id migration: the two little-
    # endian 0xC41 words at offsets 3268 and 4468 became 0xCB3 (the opengate-
    # nraw string id 3137 collision); the digest moved with them.
    'page-data.bin': (5564, '39d6665455d7eb691c1f09e2f9e4a9454207af6259525dd3cc4979495510ebba'),
    # rows96.bin carries the 2026-12-08 completion of that migration: the row
    # table's rows 17 (photo item 0x33A5) and 95 (video g6 item 0x31F3) still
    # requested the old title id at their two id fields, four little-endian
    # 0xC41 words at offsets 748, 756, 4180 and 4188, so the menu rows showed
    # the stock 3137 resolution text on a real camera; all four became 0xCB3
    # and the digest moved with them.  tests/test_spaf_data_message_ids.py
    # guards against the id riding the data files again.
    'rows96.bin': (4224, '94dc7a45aceb60c36945543ebdc2cea43ec6e6065f4021c0109e2123fceed72a'),
    'events96.bin': (768, '8c8e61bbc07e92f4feabbb686b258f248708758215ec9fb78226acdadf17a0c7'),
    'z9-slice.bin': (6224, 'a03999b3c6b309d36040c12f1d2027437454c665b2b365b4da005054ec1bbd58'),
    # Original reference bytes of the differential tests: the two unmodified
    # v36-lite binaries and the composed tail-region extraction.
    'oracle/core-lite.bin': (1552, 'bddb329f746446e61e3641ee7162b5a212a568dddd4689164915db937c4f247a'),
    'oracle/arena-v35.bin': (7600, '68f01f1cb9df467ce8a9a8d3dc25545c4d7c3fd85529c8fcf5ffb1fa07b0b86f'),
    'oracle/tail-region.bin': (9156, '575cc40cd5523385b8df739316a3695ce8b94da9dd0919b5441338e5baefa777'),
}

NOTICE_NEEDLES = ('v36-lite', 'f1f6ac97', 'GPL-3.0-only')


class SpafDataPinTests(unittest.TestCase):

    def test_data_files_match_size_and_digest(self):
        for name, (size, digest) in sorted(PINNED.items()):
            with self.subTest(name):
                path = DATA / name
                self.assertTrue(path.is_file(), 'pinned data file missing: %s' % name)
                data = path.read_bytes()
                self.assertEqual(len(data), size, '%s byte count changed' % name)
                actual = hashlib.sha256(data).hexdigest()
                self.assertEqual(actual, digest, '%s sha256 changed' % name)

    def test_notice_names_release_commit_and_license(self):
        notice = ROOT / 'z8spaf' / 'NOTICE'
        self.assertTrue(notice.is_file(), 'z8spaf/NOTICE missing')
        text = notice.read_text(encoding='utf-8')
        for needle in NOTICE_NEEDLES:
            self.assertIn(needle, text, 'z8spaf/NOTICE lost the mark %r' % needle)


if __name__ == '__main__':
    unittest.main(verbosity=2)
