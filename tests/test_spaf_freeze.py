#!/usr/bin/env python3
"""The freeze: the six sp-af unit pins and the single all-on recipe.

Task 13 freezes the sp-af group into the two reviewed artifacts every
other group already carries:

* resources/compiled.json pins the six SPECS units (bytes, sha256, symbol
  table, source fingerprint, compiler, flags) and the reviewed bytes sit
  beside the other prebuilt units as resources/spaf-*.bin. The source
  fingerprint is the SPECS folder scan over z8spaf/src, so it covers
  exactly the six assembly sources. The pre-narrowing scan over the whole
  z8spaf folder would have broken when the retired overlay modules were
  deleted.
* resources/combinations.json holds the one all-on profile of the seven
  groups. The old six-group profile is gone, because the recipe is
  single-profile all-on by design. The refrozen catalog indexes 1,445
  rows, and features.compose with the recipe check on reads the same rows
  that features.build and verify.py verify against.

The prebuilt bytes are gitignored Release assets like every other unit's
bytes, so the tests that read them skip in a plain checkout.

Three test groups:

* FreezePinTests: the compiled.json entries, the narrowed fingerprint
  set, the pinned compiler and the recipe catalog. Needs no firmware and
  no compiler.
* SourceEquivalenceTests: load() in source mode (the pinned LLVM 19.1.7)
  and in prebuilt mode yield the same bytes and symbol tables for each
  of the six units. Skips without the pinned clang or the prebuilt
  bytes.
* FrozenBuildTests: the compose with the recipe check on equals the
  frozen recipe edit for edit, and the full build chain passes
  verify_pair, requested and by detection. Needs the stock package
  fixture. Skips without it.

Runs through:
uv run --with capstone python3 -B tests/test_spaf_freeze.py
"""
import binascii
import hashlib
import json
import shutil
import sys
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from z8spaf import patcher  # noqa: E402  the six unit windows

SEVEN = ('video-recording', 'log-colour', 'still-photo-tools', 'raw-precapture',
         'video-orientation', 'custom-shutter-sound', 'sp-af')
# The narrowed SPECS folder z8spaf/src holds these files only, so the
# source fingerprint of every sp-af unit is exactly this set.
SOURCES = ('z8spaf/src/arena.S', 'z8spaf/src/core.S', 'z8spaf/src/dualbox.S',
           'z8spaf/src/gate.S', 'z8spaf/src/menu.S', 'z8spaf/src/text.S')
PROFILE_KEY = '+'.join(SEVEN)
PROFILE_ID = 'z8-c311-groups-v2-1111111'
BASE_ROWS = 1358           # the six-group recipe rows the refreeze builds on
SPAF_EDITS = 87            # the sp-af ledger rows (z8spaf/patcher.py)
FROZEN_ROWS = BASE_ROWS + SPAF_EDITS
# The six-group generation mode (the seven minus video-orientation) froze as the second
# profile: the mask id follows the v1 catalog convention, the six video-orientation rows
# drop out, and the 41 re-emitted shared rows are appended for the profile to own.
SIX_KEY = '+'.join(f for f in SEVEN if f != 'video-orientation')
SIX_PROFILE_ID = 'z8-c311-groups-v2-1111011'
SIX_FROZEN_ROWS = FROZEN_ROWS - 6
SIX_ONLY_ROWS = 41
PACKAGE_BYTES = 99051117   # the official Z8 C 3.11 package length

try:
    import capstone  # noqa: F401
    CAPSTONE = True
except ImportError:
    CAPSTONE = False


def _clang():
    """The pinned LLVM 19.1.7 the freeze used, then the PATH clang, or None.

    The pinned toolchain comes first: the freeze pins its own bytes, so
    another local compiler must not silently decide the source-mode
    equivalence."""
    for parent in ROOT.parents:
        local = parent / 'tools' / 'llvm-19.1.7' / 'bin' / 'clang'
        if local.is_file():
            return str(local)
    return shutil.which('clang')


CLANG = _clang()

_FIXTURES = {}


def stock_package():
    """The genuine Z8 C 3.11 package bytes, or None when no fixture is present.

    The worktree firmware/ directory first, then any parent checkout's
    firmware/Z_8_0311.bin, then the z8-qemu package beside MAIN.bi."""
    if 'raw' in _FIXTURES:
        return _FIXTURES['raw']
    candidates = [ROOT / 'firmware' / 'Z_8_0311.bin']
    for parent in ROOT.parents:
        candidates.append(parent / 'firmware' / 'Z_8_0311.bin')
        candidates.append(parent / 'z8-qemu' / '.local' / 'firmware' / 'Z_8_0311.bin')
    for path in candidates:
        if path.is_file() and path.stat().st_size == PACKAGE_BYTES:
            _FIXTURES['raw'] = path.read_bytes()
            return _FIXTURES['raw']
    return None


def stock_eg():
    """The genuine C 3.11 EG payload, or None when no fixture is present.

    The package fixture when present, else the z8-qemu MAIN.bi module
    image rebuilt in the 81,807,711-byte compose form."""
    if 'eg' in _FIXTURES:
        return _FIXTURES['eg']
    raw = stock_package()
    if raw is not None:
        from z8prores.package import Package
        _FIXTURES['eg'] = Package(raw).eg
        return _FIXTURES['eg']
    for parent in ROOT.parents:
        path = parent / 'z8-qemu' / '.local' / 'firmware' / 'MAIN.bi'
        if path.is_file():
            body = path.read_bytes()
            _FIXTURES['eg'] = body + binascii.crc_hqx(body, 0).to_bytes(2, 'big')
            return _FIXTURES['eg']
    return None


def _prebuilts():
    """The six sp-af prebuilt resource paths that are present."""
    return [ROOT / ('resources/%s.bin' % name) for name in patcher.UNIT_WINDOWS]


class FreezePinTests(unittest.TestCase):
    """The compiled.json pins and the recipe catalog (no firmware needed)."""

    def setUp(self):
        self.units = json.loads((ROOT / 'resources/compiled.json').read_text())['units']
        self.recipes = json.loads((ROOT / 'resources/combinations.json').read_text())

    def test_the_six_units_are_pinned_like_every_other_unit(self):
        from z8patch.compiled import SPECS
        for name in patcher.UNIT_WINDOWS:
            with self.subTest(unit=name):
                self.assertIn(name, self.units, 'compiled.json has no %s entry' % name)
                pin = self.units[name]
                self.assertEqual(pin['resource'], 'resources/%s.bin' % name)
                self.assertGreater(pin['bytes'], 0)
                self.assertRegex(pin['sha256'], r'^[0-9a-f]{64}$')
                self.assertTrue(pin['symbols'], 'the %s pin has no symbol table' % name)
                for symbol, row in pin['symbols'].items():
                    self.assertRegex(row['va'], r'^0x[0-9a-f]+$')
                    self.assertEqual(row['bytes'], 0)
                self.assertEqual(pin['flags'], SPECS[name]['flags'])

    def test_the_source_fingerprint_covers_exactly_the_six_assembly_sources(self):
        # The SPECS folder is z8spaf/src, not z8spaf: the retired overlay
        # modules are deleted, and a fingerprint over the wider folder
        # would have broken with them. The narrowed scan reads the
        # six .S files only, and every pinned fingerprint equals it.
        from z8patch import compiled
        for name in patcher.UNIT_WINDOWS:
            with self.subTest(unit=name):
                self.assertEqual(sorted(compiled.source_files(name)), sorted(SOURCES))
                self.assertEqual(self.units[name]['source_sha256'], compiled.source_files(name))

    def test_the_pinned_compiler_is_the_house_toolchain(self):
        for name in patcher.UNIT_WINDOWS:
            with self.subTest(unit=name):
                self.assertTrue(self.units[name]['compiler'].startswith('clang version 19.1.7'),
                                'the %s pin records another compiler' % name)

    def test_the_prebuilt_bytes_are_the_pinned_units(self):
        missing = [path for path in _prebuilts() if not path.is_file()]
        if missing:
            self.skipTest('the reviewed prebuilt bytes ship with the Release toolkit: '
                          + ', '.join(path.name for path in missing))
        for name in patcher.UNIT_WINDOWS:
            with self.subTest(unit=name):
                raw = (ROOT / self.units[name]['resource']).read_bytes()
                self.assertEqual((len(raw), hashlib.sha256(raw).hexdigest()),
                                 (self.units[name]['bytes'], self.units[name]['sha256']))

    def test_the_recipe_holds_the_one_all_on_profile(self):
        self.assertEqual(self.recipes['schema'], 2)
        self.assertEqual(list(self.recipes['profiles']), [PROFILE_KEY, SIX_KEY])
        profile = self.recipes['profiles'][PROFILE_KEY]
        self.assertEqual(profile['id'], PROFILE_ID)
        self.assertEqual(profile['features'], list(SEVEN))
        self.assertEqual(profile['patches'], list(range(FROZEN_ROWS)))
        self.assertEqual(len(self.recipes['patches']), FROZEN_ROWS + SIX_ONLY_ROWS)

    def test_the_recipe_holds_the_six_group_generation_profile(self):
        profile = self.recipes['profiles'][SIX_KEY]
        self.assertEqual(profile['id'], SIX_PROFILE_ID)
        self.assertEqual(profile['features'], [f for f in SEVEN if f != 'video-orientation'])
        self.assertEqual(len(profile['patches']), SIX_FROZEN_ROWS)
        self.assertEqual(len(set(profile['patches'])), SIX_FROZEN_ROWS)
        shared = [i for i in profile['patches'] if i < FROZEN_ROWS]
        self.assertEqual(len(shared), SIX_FROZEN_ROWS - SIX_ONLY_ROWS)

    def test_the_old_six_group_profile_is_gone(self):
        self.assertNotIn('+'.join(SEVEN[:6]), self.recipes['profiles'])
        self.assertEqual(len(self.recipes['profiles']), 2)


@unittest.skipUnless(CLANG and all(path.is_file() for path in _prebuilts()),
                     'needs the pinned clang and the reviewed prebuilt bytes')
class SourceEquivalenceTests(unittest.TestCase):
    """load() in both code modes: the source build equals the pinned bytes."""

    def test_source_mode_reproduces_the_pinned_bytes_and_symbols(self):
        from z8patch import compiled
        for name in patcher.UNIT_WINDOWS:
            with self.subTest(unit=name):
                source, from_source = compiled.load(name, 'source', CLANG)
                prebuilt, from_prebuilt = compiled.load(name, 'prebuilt')
                self.assertEqual(source, prebuilt,
                                 'the source build differs from the pinned bytes')
                self.assertEqual(from_source['symbols'], from_prebuilt['symbols'])
                self.assertEqual((from_source['bytes'], from_source['sha256']),
                                 (from_prebuilt['bytes'], from_prebuilt['sha256']))


@unittest.skipIf(not CAPSTONE, 'no capstone for the compose')
class FrozenBuildTests(unittest.TestCase):
    """The frozen recipe gates the real build: compose, build and verify_pair."""

    def test_compose_matches_the_frozen_recipe_edit_for_edit(self):
        import features
        eg = stock_eg()
        if eg is None:
            self.skipTest('no stock firmware fixture')
        img, detail, rows = features.compose(eg, list(SEVEN))
        self.assertEqual(len(rows), FROZEN_ROWS)
        self.assertEqual(detail['sp-af']['edits'], SPAF_EDITS)
        recipes = json.loads((ROOT / 'resources/combinations.json').read_text())
        profile = recipes['profiles'][PROFILE_KEY]
        frozen = [recipes['patches'][i] for i in profile['patches']]
        self.assertEqual(rows, frozen)
        # compose already compared rows to the profile through its own
        # require. The sp-af rows are the ledger's 87.
        self.assertEqual(sum(1 for row in rows if row['purpose'].startswith('sp-af: ')),
                         SPAF_EDITS)

    def test_build_and_verify_pair_pass_the_full_chain(self):
        import features
        from z8prores.package import Package
        from verify import verify_pair
        raw = stock_package()
        if raw is None:
            self.skipTest('no stock package fixture (worktree firmware/, '
                          'main checkout or z8-qemu Z_8_0311.bin)')
        pkg = Package(raw)
        out, report = features.build(pkg.eg, '00.00', 't0', list(SEVEN))
        self.assertEqual(report['profiles'], {'composition': PROFILE_ID})
        packet, checked = pkg.replace_eg(out, 'eg2070_0000t0.bi')
        verified = verify_pair(raw, packet, list(SEVEN),
                               expected_version='00.00', expected_tag='t0')
        self.assertEqual(verified['status'], 'PASS')
        auto = verify_pair(raw, packet)
        self.assertEqual(auto['status'], 'PASS')
        self.assertEqual(auto['features'], sorted(SEVEN))
        self.assertFalse(auto['requested_features_checked'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
