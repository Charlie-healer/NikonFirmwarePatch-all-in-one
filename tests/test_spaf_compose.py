#!/usr/bin/env python3
"""The seventh feature group in the all-on compose: the sp-af join.

features.py gains 'sp-af' as the seventh member of FEATURES and an sp-af
load branch after the custom-shutter-sound block: the six SPECS units
load through the same z8patch.compiled.load every other branch uses
(record and the {symbol: int} entry conversion included),
z8spaf.patcher.build_main turns them into the 87-edit sp-af part,
features.merge folds it in, and detail['sp-af'] carries the edit count
and the six unit spans.  SP keeps its own page callbacks (the carried
checkbox page data installs them), so the branch registers no
shared-menu callback slot.  The loader keeps its boundary: every SP
window ends below the copy floor, asserted after loader() runs.

The recipe comparison stays off until Task 13 re-freezes
combinations.json with the sp-af edits (CHECK_RECIPE below).  Until the
freeze the six sp-af units are absent from resources/compiled.json, so
the pre-freeze loader compiles them (the dispatch-ledger ruling: no
resources/ changes before the freeze) while every pinned unit still goes
through the real load.

Three test groups:

* RegistrationTests: the FEATURES tuple, selected_features and the
  verify.py registration (the feature order tuple and the detection
  sites).  Needs no firmware.
* ComposeTests: the compose builds end-to-end (seven groups, recipe
  check off), detail['sp-af'] and the sp-af rows, the stock preimages
  (the sp-af set never rides the six-group base), the detection points,
  the callback-slot absence and the loader coverage.  Needs the stock
  fixture, the prebuilt unit resources and, before the freeze, the
  aarch64 clang.
* FinalImageTests: features.build over the compose (the identity
  writes, the CRC and the window-union audit live inside it): identity
  fields written exactly once each, every sp-af edit present in the
  final image, the 32 hook words, the chain patch, the two arena entry
  words, the Z9 slice bytes, and the two restored regions matching
  stock except the base's Q3 hook word at 0x40F3E78C.

The stock fixture resolves like tests/test_spaf_patcher.py: the worktree
firmware/, then any parent checkout's firmware/Z_8_0311.bin, then the
z8-qemu MAIN.bi module image.  The prebuilt unit bytes are gitignored
Release assets, so the suite copies them from a parent checkout when the
worktree lacks them (load() verifies each sha256 against
resources/compiled.json, so a wrong copy fails loudly).

Runs through:
uv run --with capstone python3 -B tests/test_spaf_compose.py
"""
import binascii
import contextlib
import hashlib
import json
import shutil
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import features  # noqa: E402
import verify  # noqa: E402
from z8spaf import patcher  # noqa: E402
from z8patch import compiled  # noqa: E402

BASE = 0x40160000
SEVEN = ('video-recording', 'log-colour', 'still-photo-tools', 'raw-precapture',
         'video-orientation', 'custom-shutter-sound', 'sp-af')
# Task 13 flips this to True once combinations.json carries the
# seven-group recipe; the direct paths below then replace the pre-freeze
# stubs (the frozen profile lookup and the recipe comparison).
CHECK_RECIPE = False
VERSION, TAG = '03.11', 's1'
SPAF_EDITS = 87            # the emitter's ledger size (z8spaf/patcher.py)
BASE_ROWS = 1358           # the frozen six-group recipe rows
IDENTITY_SPANS = ((0xEB29FC, 0xEB2A08), (0x14EAA90, 0x14EAA98))
Q3_HOOK_VA = 0x40F3E78C    # the base's one edit inside the restored dispatcher
DATA = ROOT / 'z8spaf' / 'data'


def _clang():
    """Locate the maintainer clang for the aarch64 unit build, or None."""
    found = shutil.which('clang')
    if found:
        return found
    for parent in ROOT.parents:
        local = parent / 'tools' / 'llvm-19.1.7' / 'bin' / 'clang'
        if local.is_file():
            return str(local)
    return None


CLANG = _clang()
try:
    import capstone  # noqa: F401
    CAPSTONE = True
except ImportError:
    CAPSTONE = False

_STOCK = {}


def real_stock_eg():
    """The genuine C 3.11 EG payload, or None when no fixture is present.

    Tries the worktree firmware/ directory first, then the main checkout
    (any parent carrying firmware/Z_8_0311.bin, read through Package),
    then the z8-qemu MAIN.bi module image (the payload without its
    trailing CRC16, rebuilt here in the 81,807,711-byte compose form)."""
    if 'eg' in _STOCK:
        return _STOCK['eg']
    candidates = [ROOT / 'firmware' / 'Z_8_0311.bin']
    for parent in ROOT.parents:
        candidates.append(parent / 'firmware' / 'Z_8_0311.bin')
        candidates.append(parent / 'z8-qemu' / '.local' / 'firmware' / 'MAIN.bi')
    for path in candidates:
        if not path.is_file():
            continue
        if path.name == 'Z_8_0311.bin':
            from z8prores.package import Package
            _STOCK['eg'] = Package(path.read_bytes()).eg
        else:
            body = path.read_bytes()
            _STOCK['eg'] = body + binascii.crc_hqx(body, 0).to_bytes(2, 'big')
        return _STOCK['eg']
    return None


def _pinned_units():
    return json.loads((ROOT / 'resources/compiled.json').read_text())['units']


def _needs_prepin():
    """True while the six sp-af units are absent from the resource pins."""
    pinned = _pinned_units()
    return any(name not in pinned for name in patcher.UNIT_WINDOWS)


def ensure_units():
    """The reviewed prebuilt unit bytes the compose's pinned groups load.

    They are gitignored Release assets: copy them from a parent checkout
    when the worktree lacks them (load() re-verifies each sha256 against
    resources/compiled.json, so a wrong or drifted copy fails the build
    rather than the test)."""
    units = _pinned_units()
    missing = [u['resource'] for u in units.values() if not (ROOT / u['resource']).is_file()]
    if missing:
        for parent in ROOT.parents:
            source = parent / 'resources'
            if (source / 'compiled.json').is_file():
                for rel in missing:
                    if (source / rel).is_file():
                        shutil.copy2(source / rel, ROOT / rel)
                break
    missing = [u['resource'] for u in units.values() if not (ROOT / u['resource']).is_file()]
    if missing:
        raise unittest.SkipTest('prebuilt unit resources unavailable: '
                                + ', '.join(missing))


def prepin_load():
    """The pre-freeze unit loader, installed only while the six sp-af
    units are absent from resources/compiled.json.

    The shim compiles each unpinned unit (z8patch.compiled.compile_unit,
    the dispatch-ledger ruling for pre-freeze differential runs) and
    passes every pinned unit to the real load untouched, so the compose's
    sp-af branch still exercises the same load, record and entry
    conversion it will use after the freeze.  Task 13 freezes the pins
    and the shim then never installs."""
    if not _needs_prepin():
        return contextlib.nullcontext()
    pinned = _pinned_units()
    real_load = compiled.load

    def shim(name, code_source='prebuilt', compiler='clang'):
        if name in pinned:
            return real_load(name, code_source, compiler)
        return compiled.compile_unit(name, compiler)

    return mock.patch.object(features, 'load', shim)


_CACHE = {}


def _fixtures_ready():
    eg = real_stock_eg()
    if eg is None:
        raise unittest.SkipTest('no stock firmware fixture (worktree '
                                'firmware/, main checkout or z8-qemu MAIN.bi)')
    ensure_units()
    if _needs_prepin() and CLANG is None:
        raise unittest.SkipTest('no clang for the pre-freeze sp-af unit build')
    return eg


def compose_all():
    """One seven-group compose shared by the tests: (eg, img, detail, rows)."""
    if 'compose' not in _CACHE:
        eg = _fixtures_ready()
        with prepin_load():
            _CACHE['compose'] = (eg,) + features.compose(
                eg, list(SEVEN), CLANG, 'prebuilt', check_recipe=CHECK_RECIPE)
    return _CACHE['compose']


def build_all():
    """One full features.build shared by the tests: (eg, out, report).

    The identity writes, the CRC and the window-union audit live inside
    features.build, so this is the path that proves them.  Before the
    Task 13 freeze combinations.json carries only the six-group profile,
    so the unfrozen path stubs the profile lookup (a temp combinations
    holding one empty seven-group profile) and switches the recipe
    comparison off; CHECK_RECIPE then takes the direct path."""
    if 'build' not in _CACHE:
        eg = _fixtures_ready()
        if CHECK_RECIPE:
            _CACHE['build'] = (eg,) + features.build(eg, VERSION, TAG, list(SEVEN), CLANG)
        else:
            real_compose = features.compose

            def unchecked(*args, **kwargs):
                kwargs['check_recipe'] = False
                return real_compose(*args, **kwargs)

            stub = {'schema': 2, 'patches': [],
                    'profiles': {'+'.join(SEVEN): dict(id='pre-freeze',
                                                       features=list(SEVEN), patches=[])}}
            with tempfile.TemporaryDirectory(prefix='spaf-compose-') as folder:
                (Path(folder) / 'resources').mkdir()
                (Path(folder) / 'resources' / 'combinations.json').write_text(json.dumps(stub))
                with mock.patch.object(features, 'ROOT', Path(folder)), \
                        mock.patch.object(features, 'compose', unchecked), \
                        prepin_load():
                    _CACHE['build'] = (eg,) + features.build(eg, VERSION, TAG, list(SEVEN), CLANG)
    return _CACHE['build']


def decode_branch(va, word):
    """The target of one b/bl word (the emitter suites' decoder)."""
    top = word >> 26
    assert top in (0x05, 0x25), 'not a b/bl word at %#x' % va
    delta = word & 0x3FFFFFF
    if delta & 0x2000000:
        delta -= 0x4000000
    return va + delta * 4


def encode_branch(va, target):
    delta = target - va
    assert delta % 4 == 0, 'misaligned branch'
    return struct.pack('<I', 0x14000000 | ((delta // 4) & 0x3FFFFFF))


def spaf_rows(rows):
    """The rows a features-level merge attributed to the sp-af group."""
    return [r for r in rows if r['purpose'].startswith('sp-af: ')]


class RegistrationTests(unittest.TestCase):
    """The feature registration both files own (no firmware needed)."""

    def test_features_tuple_gains_sp_af_as_the_seventh(self):
        self.assertEqual(tuple(features.FEATURES), SEVEN)

    def test_selected_features_takes_only_the_full_seven(self):
        self.assertEqual(features.selected_features(list(SEVEN)), list(SEVEN))
        with self.assertRaises(ValueError):
            features.selected_features(list(SEVEN[:6]))
        with self.assertRaises(ValueError):
            features.selected_features(list(SEVEN) + ['sp-af'])

    def test_verify_order_tuple_gains_sp_af(self):
        self.assertEqual(tuple(verify.FEATURE_ORDER), SEVEN)

    def test_verify_detection_sites_stay_pinned(self):
        # The hoisted table must keep the six existing hook words exactly
        # (behavior-preserving refactor) and name one sp-af word: the
        # chain patch at EG 0x1CE134 (VA 0x4032E134).
        self.assertEqual(tuple(verify.DETECTION_SITES), (
            ('video-recording', 0x62E150),
            ('log-colour', 0xFBA508),
            ('still-photo-tools', 0x40EC8D24 - 0x40160000),
            ('raw-precapture', 0xE0FE90),
            ('video-orientation', 0xB8FD60),
            ('custom-shutter-sound', 0x40E3133C - 0x40160000),
            ('sp-af', 0x1CE134)))


@unittest.skipIf(not CAPSTONE, 'no capstone for the store census')
class ComposeTests(unittest.TestCase):
    """The seven-group compose end-to-end with the recipe check off."""

    @classmethod
    def setUpClass(cls):
        cls.eg, cls.img, cls.detail, cls.rows = compose_all()

    def test_compose_completes_with_the_seventh_group(self):
        # The merge (no unregistered overlap), the .org scan, the shared
        # menu, the loader and the cross-region pointer sweep all ran
        # inside compose; the row count is the frozen six-group recipe
        # plus the sp-af ledger.
        self.assertEqual(len(self.rows), BASE_ROWS + SPAF_EDITS)
        self.assertEqual(self.detail['sp-af']['edits'], SPAF_EDITS)
        self.assertEqual(len(spaf_rows(self.rows)), SPAF_EDITS)

    def test_detail_records_the_six_unit_spans(self):
        # detail['sp-af']['units'] mirrors what record() placed: each
        # span starts at the window base and ends at base+len(code), so
        # the span bytes are the placed code and the reservation tail
        # stays stock zero.
        units = self.detail['sp-af']['units']
        self.assertEqual(set(units), set(patcher.UNIT_WINDOWS))
        for name, (base, limit) in patcher.UNIT_WINDOWS.items():
            lo, hi = (int(x, 16) for x in units[name])
            self.assertEqual(lo, base, 'the %s span must start at the window base' % name)
            self.assertLess(lo, hi)
            self.assertLessEqual(hi, limit, 'the %s span exceeds its window' % name)
            span = slice(lo - BASE, hi - BASE)
            self.assertTrue(any(self.img.new[span]), 'the %s span carries no code' % name)
            tail = self.img.new[hi - BASE:limit - BASE]
            self.assertFalse(any(tail), 'the %s reservation tail changed' % name)

    def test_spaf_rows_carry_stock_preimages(self):
        # merge demands a stock base for every non-overlapping edit, so
        # each sp-af row's old bytes equal the stock payload: the sp-af
        # set never rides the six-group base's edits (no refinement).
        for row in spaf_rows(self.rows):
            at, size = int(row['offset'], 16), row['bytes']
            self.assertEqual(row['old_sha256'],
                             hashlib.sha256(self.eg[at:at + size]).hexdigest(),
                             'sp-af edit at %s does not sit on the stock base' % row['offset'])

    def test_detection_points_all_fire(self):
        # verify.py detects the groups by comparing one hook word per
        # group; the all-on image must trip every one of the seven.
        for name, offset in verify.DETECTION_SITES:
            self.assertNotEqual(self.eg[offset:offset + 4],
                                bytes(self.img.new[offset:offset + 4]),
                                'the %s detection word did not change' % name)

    def test_no_shared_menu_callback_slot_for_sp_af(self):
        # SP owns its page callbacks (the carried checkbox page data),
        # so the shared menu's slot ring must stay the five slots of the
        # six groups: no sp-af entry.
        callbacks = self.detail['menu']['callbacks']
        self.assertEqual(set(callbacks), {'prores', 'h265', 'anamorphic', 'log',
                                          'video-orientation'})
        self.assertNotIn('sp-af', callbacks)

    def test_compose_writes_no_identity(self):
        # features.build owns the identity writes; the compose (and with
        # it the sp-af branch) must leave all four fields untouched.
        spans = IDENTITY_SPANS + ((len(self.eg) - 11, len(self.eg) - 3),
                                  (len(self.eg) - 2, len(self.eg)))
        for row in self.rows:
            at, end = int(row['offset'], 16), int(row['offset'], 16) + row['bytes']
            for lo, hi in spans:
                self.assertFalse(at < hi and lo < end,
                                 'the compose touched the identity field [%#x, %#x)'
                                 % (lo, hi))

    def test_loader_covers_the_spaf_windows(self):
        # The SP windows (and the Z9 slice below the dualbox limit) end
        # far below the copy floor, so the boundary the six groups froze
        # already copies them; the guard inside compose asserts it, and
        # the end value itself must not move.
        end = int(self.detail['loader']['end'], 16)
        self.assertGreaterEqual(end, max(limit for _, limit in patcher.UNIT_WINDOWS.values()))
        self.assertEqual(end, 0x40BA0000, 'the sp-af join moved the copy boundary')


@unittest.skipIf(not CAPSTONE, 'no capstone for the store census')
class FinalImageTests(unittest.TestCase):
    """features.build over the seven-group compose: the final image."""

    @classmethod
    def setUpClass(cls):
        cls.eg, cls.out, cls.report = build_all()

    def test_identity_fields_written_exactly_once_each(self):
        purposes = [e['purpose'] for e in self.report['edits']]
        for want in ('public version', 'runtime identity', 'trailer identity', 'EG CRC16'):
            self.assertEqual(purposes.count(want), 1,
                             'the identity write %r is not exactly once' % want)
        w0, w1, w2 = struct.unpack_from('<3I', self.out, 0xEB29FC)
        value = struct.pack('<I', ((w0 >> 5) & 65535) | (((w1 >> 5) & 65535) << 16)) \
            + struct.pack('<H', (w2 >> 5) & 65535)
        text = f'{VERSION}.{TAG}'.encode()
        self.assertEqual(value, text[:5] + b'\0', 'public identity words')
        self.assertEqual(self.out[0x14EAA90:0x14EAA98], text, 'runtime identity field')
        self.assertEqual(self.out[-11:-3], text, 'trailer identity field')
        self.assertEqual(self.report['output_identity'], text.decode())

    def test_final_payload_crc_and_preservation(self):
        # The CRC and the window-union audit are features.build's own
        # requires; re-assert them here so the evidence stays visible.
        self.assertEqual(binascii.crc_hqx(self.out, 0), 0)
        self.assertTrue(self.report['all_bytes_outside_edits_preserved'])
        self.assertTrue(self.report['preserved_ranges'])

    def test_every_spaf_edit_lands_in_the_final_image(self):
        rows = [e for e in self.report['edits'] if e['purpose'].startswith('sp-af: ')]
        self.assertEqual(len(rows), SPAF_EDITS)
        for row in rows:
            at, size = row['offset'], row['bytes']
            self.assertEqual(hashlib.sha256(self.out[at:at + size]).hexdigest(),
                             row['after_sha256'],
                             'the sp-af edit at %#x did not survive the build' % at)

    def test_hook_words_reach_the_pinned_core_entries(self):
        for va, symbol, before, after in patcher.HOOK_SITES:
            word = self.out[va - BASE:va - BASE + 4]
            self.assertEqual(self.eg[va - BASE:va - BASE + 4], before,
                             'the stock hook word at %#x drifted' % va)
            self.assertEqual(word, after, 'the hook word at %#x differs from '
                             'the vendored applied word' % va)
            target = decode_branch(va, struct.unpack('<I', word)[0])
            self.assertEqual(target, patcher.CORE_BASE + patcher.CORE_PINNED[symbol],
                             'the hook at %#x does not reach %s' % (va, symbol))

    def test_chain_patch_is_the_spaf_text_entry(self):
        va = patcher.CHAIN_VA
        self.assertEqual(self.eg[va - BASE:va - BASE + 4], patcher.CHAIN_STOCK,
                         'the six-group base already changed the chain word')
        word = struct.unpack('<I', self.out[va - BASE:va - BASE + 4])[0]
        self.assertEqual(decode_branch(va, word),
                         patcher.CORE_BASE + patcher.CORE_PINNED['spaf_menu_text'])
        self.assertEqual(self.out[va - BASE:va - BASE + 4],
                         encode_branch(va, 0x401A0040))

    def test_arena_entry_patches_reach_the_window_bases(self):
        for va, limit, symbol in ((0x403852C4, 0x401E5D50, 'spaf_dualbox'),
                                  (0x40DFF688, 0x401E4000, 'spaf_shim')):
            word = struct.unpack('<I', self.out[va - BASE:va - BASE + 4])[0]
            self.assertEqual(decode_branch(va, word), limit,
                             'the arena word at %#x does not reach the %s base'
                             % (va, symbol))

    def test_z9_slice_bytes(self):
        at, size = patcher.Z9_SLICE_VA - BASE, patcher.Z9_SLICE_BYTES
        self.assertEqual(self.out[at:at + size], (DATA / 'z9-slice.bin').read_bytes())

    def test_restored_regions_match_stock_except_the_base_q3_hook(self):
        # The dispatcher and the jump table keep their stock bytes in the
        # final image (the vendored overlay's edits never ride the
        # native build); the single exception is the base's own Q3 hook
        # word, which must be present and changed.
        for lo, hi in patcher.FORBIDDEN_REGIONS:
            self.assertEqual((hi - lo) % 4, 0)
            for va in range(lo, hi, 4):
                if va == Q3_HOOK_VA:
                    self.assertNotEqual(self.out[va - BASE:va - BASE + 4],
                                        self.eg[va - BASE:va - BASE + 4],
                                        'the base Q3 hook word at %#x is missing' % va)
                    continue
                self.assertEqual(self.out[va - BASE:va - BASE + 4],
                                 self.eg[va - BASE:va - BASE + 4],
                                 'the restored region byte at %#x changed' % va)


if __name__ == '__main__':
    unittest.main(verbosity=2)
