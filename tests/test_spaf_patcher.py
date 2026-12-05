#!/usr/bin/env python3
"""The native SP AF edit emitter: the fidelity ledger of z8spaf/patcher.py.

build_main(eg, units) turns the six compiled units and the carried data of
z8spaf/data/ into the sp-af edit list (the shape features.merge consumes:
dicts with offset/end/new/old/purpose, EG offsets).  The ledger it realizes
is the design spec 4.3, in three classes:

* kept byte-identical: the 32 core hook words, the chain patch at
  0x4032E134 (b 0x401A0040), the two arena entry words, the ten mask
  immediates, the three small patches, the 18 small spans, the 96-row
  table, the event pointer table and the Z9 slice;
* re-encoded to the native units: the mode-gate word 0x40F18DDC (to
  spaf-gate), the nine trampoline site words (to spaf-text), the twelve
  code-pointer fields of the span-27 page data (to spaf-menu) and the
  span-31 page-record slot 0x44D54FE8 (to the refresh wrapper);
* never written: the restored AF dispatcher 0x40F3911C..0x40F433EC and
  jump table 0x44EC94B0..0x44ECC1F0 (FORBIDDEN_REGIONS), the identity
  fields, the language-35 directory, the shutter-sound site 0x4032E130,
  the two mask literal words, the four carrier words and the toggle hook
  0x40F414DC.

The byte tables below are pinned offline evidence transcribed from the
vendored v36-lite snapshot (core-lite-hooks.json, patches-lite.json and
af0447-spans-lite.json), independent of the patcher module itself, so a
regression in the patcher cannot also rewrite the reference.  The stock
preimage words were verified against the genuine C 3.11 payload.

Four test groups:

* LedgerConstantsTests: the patcher constants (TRAMPOLINE_SITES,
  PAGEDATA_PTR_FIELDS, FORBIDDEN_REGIONS, the entry-pin tables and the
  three stock-region sha256 pins) match their design values, and the
  unit windows agree with SPECS.  Needs no firmware.
* EmitterTests: with a synthetic stock base (built from the ledger
  expectations) and fake units, the whole positive battery plus the
  negative controls of the task brief: an edit thrown into a restored
  region must raise, a pointer field naming an unregistered entry must
  raise, and a wrong preimage must raise (a doctored small-span word,
  and one doctored byte inside each of the three big data-span
  regions).  Two further controls prove the store census and the
  magic literal scan are wired: a fake unit that stores into its own
  window is refused, and a gate without the magic literal is refused.
  The build is stock-strict: every edit's preimage is asserted at
  build time (expect for the word and span edits, expect_zero for the
  placements, the pinned sha256 for the three big data spans), so
  setUpClass swaps the three sha pins for the synthetic regions'
  actual digests; no firmware is needed.
* RealStockTests: against the genuine stock payload (the worktree
  fixture, the main checkout's firmware/ or the z8-qemu MAIN.bi) the
  build passes with every pinned preimage as pinned, the three big
  data spans carry their genuine stock preimage hashes, the payload
  shape and the stock-zero placement windows hold, and a doctored
  hook-site word is refused.  Skips without the firmware fixture.
* RealUnitsTests: with the aarch64 clang, the six real units compile
  and the build passes with them (the store census over real code with
  the written-evidence whitelists, and the magic literal scan over the
  real gate bytes).

The emitter and the real groups need capstone (build_main imports
z8patch.image, and the census disassembles the unit code).  Needs
unicorn for nothing; runs through:
uv run --with capstone python3 -B tests/test_spaf_patcher.py
"""
import binascii
import hashlib
import shutil
import struct
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from z8spaf import patcher  # noqa: E402

BASE = 0x40160000

# The pinned core entries (spec 4.2: the nine spaf-core entries sit at
# their original offsets, which is what keeps the 32 hook words and the
# chain patch byte-identical).
CORE_PINNED = {
    'spaf_menu_page': 0x401A0000, 'spaf_menu_text': 0x401A0040,
    'spaf_menu_navigate': 0x401A00C8, 'spaf_system_dispatch': 0x401A00CC,
    'spaf_ui_poll': 0x401A00D0, 'spaf_ui_wait': 0x401A00DC,
    'spaf_font_enter': 0x401A00E8, 'spaf_font_leave': 0x401A0100,
    'spaf_font_line_metrics': 0x401A0110,
}
# The two arena-class units enter at their window bases (spec 4.2), which
# is what keeps the two vendored arena words byte-identical.
ARENA_PINNED = {'spaf_shim': 0x401E4000, 'spaf_dualbox': 0x401E5D50}
# The gate enters at its unit base (the mode-gate word re-encodes to it).
GATE_PINNED = {'spaf_gate': 0x401B2000}

# The 32 core hook words, transcribed from core-lite-hooks.json (33 sites
# minus the dropped shutter-sound site 0x4032E130): site VA, spaf-core
# entry symbol, stock preimage word, applied word (kept byte-identical).
HOOK_SITES = (
    (0x403db694, 'spaf_menu_page', bytes.fromhex('1f180071'), bytes.fromhex('5b12f717')),
    (0x40d60ec8, 'spaf_system_dispatch', bytes.fromhex('f963bca9'), bytes.fromhex('81fcd017')),
    (0x403af53c, 'spaf_menu_navigate', bytes.fromhex('f60f1df8'), bytes.fromhex('e3c2f717')),
    (0x403fe284, 'spaf_ui_wait', bytes.fromhex('3364ff97'), bytes.fromhex('9687f697')),
    (0x403fe2dc, 'spaf_ui_poll', bytes.fromhex('be63ff97'), bytes.fromhex('7d87f697')),
    (0x40401264, 'spaf_ui_wait', bytes.fromhex('3b58ff97'), bytes.fromhex('9e7bf697')),
    (0x404012b0, 'spaf_ui_poll', bytes.fromhex('c957ff97'), bytes.fromhex('887bf697')),
    (0x40507274, 'spaf_ui_wait', bytes.fromhex('3740fb97'), bytes.fromhex('9a63f297')),
    (0x405072b8, 'spaf_ui_poll', bytes.fromhex('c73ffb97'), bytes.fromhex('8663f297')),
    (0x40616888, 'spaf_ui_wait', bytes.fromhex('b202f797'), bytes.fromhex('1526ee97')),
    (0x4061694c, 'spaf_ui_poll', bytes.fromhex('2202f797'), bytes.fromhex('e125ee97')),
    (0x40618b84, 'spaf_ui_wait', bytes.fromhex('f3f9f697'), bytes.fromhex('561dee97')),
    (0x40618be0, 'spaf_ui_poll', bytes.fromhex('7df9f697'), bytes.fromhex('3c1dee97')),
    (0x402ede28, 'spaf_font_enter', bytes.fromhex('caddff97'), bytes.fromhex('b0c8fa97')),
    (0x402ede44, 'spaf_font_leave', bytes.fromhex('c8ddff97'), bytes.fromhex('afc8fa97')),
    (0x402ee174, 'spaf_font_enter', bytes.fromhex('f7dcff97'), bytes.fromhex('ddc7fa97')),
    (0x402ee190, 'spaf_font_leave', bytes.fromhex('f5dcff97'), bytes.fromhex('dcc7fa97')),
    (0x402ee28c, 'spaf_font_enter', bytes.fromhex('b1dcff97'), bytes.fromhex('97c7fa97')),
    (0x402ee2a8, 'spaf_font_leave', bytes.fromhex('afdcff97'), bytes.fromhex('96c7fa97')),
    (0x402ef13c, 'spaf_font_enter', bytes.fromhex('05d9ff97'), bytes.fromhex('ebc3fa97')),
    (0x402ef158, 'spaf_font_leave', bytes.fromhex('03d9ff97'), bytes.fromhex('eac3fa97')),
    (0x402ef284, 'spaf_font_enter', bytes.fromhex('b3d8ff97'), bytes.fromhex('99c3fa97')),
    (0x402ef2a0, 'spaf_font_leave', bytes.fromhex('b1d8ff97'), bytes.fromhex('98c3fa97')),
    (0x402ef3e0, 'spaf_font_enter', bytes.fromhex('5cd8ff97'), bytes.fromhex('42c3fa97')),
    (0x402ef3fc, 'spaf_font_leave', bytes.fromhex('5ad8ff97'), bytes.fromhex('41c3fa97')),
    (0x402ef598, 'spaf_font_enter', bytes.fromhex('eed7ff97'), bytes.fromhex('d4c2fa97')),
    (0x402ef5b4, 'spaf_font_leave', bytes.fromhex('ecd7ff97'), bytes.fromhex('d3c2fa97')),
    (0x402ef7e4, 'spaf_font_enter', bytes.fromhex('5bd7ff97'), bytes.fromhex('41c2fa97')),
    (0x402ef800, 'spaf_font_leave', bytes.fromhex('59d7ff97'), bytes.fromhex('40c2fa97')),
    (0x402ef8a0, 'spaf_font_enter', bytes.fromhex('2cd7ff97'), bytes.fromhex('12c2fa97')),
    (0x402ef8bc, 'spaf_font_leave', bytes.fromhex('2ad7ff97'), bytes.fromhex('11c2fa97')),
    (0x402eeb38, 'spaf_font_line_metrics', bytes.fromhex('ba761694'), bytes.fromhex('76c5fa97')),
)
# The fifteen kept word patches, transcribed from patches-lite.json: site
# VA, vendored name, stock preimage, applied word.
PATCH_WORDS = (
    (0x403852c4, 'entry_S2_dualbox_E', bytes.fromhex('1f4d0071'), bytes.fromhex('a382f917')),
    (0x40dff688, 'entry_S1_producer', bytes.fromhex('0a900094'), bytes.fromhex('5e92cf97')),
    (0x4042c044, 'mask_4042C044', bytes.fromhex('0a0f8752'), bytes.fromhex('ca0f8752')),
    (0x40db64b4, 'mask_40DB64B4', bytes.fromhex('0d0f8752'), bytes.fromhex('cd0f8752')),
    (0x40dfc6b8, 'mask_40DFC6B8', bytes.fromhex('0a038652'), bytes.fromhex('ca038652')),
    (0x40e2cc14, 'mask_40E2CC14', bytes.fromhex('0a038652'), bytes.fromhex('ca038652')),
    (0x40e3e698, 'mask_40E3E698', bytes.fromhex('0b0b8652'), bytes.fromhex('4b0b8652')),
    (0x40f18de8, 'mask_40F18DE8', bytes.fromhex('090b8652'), bytes.fromhex('490b8652')),
    (0x40f2d450, 'mask_40F2D450', bytes.fromhex('0a0b8752'), bytes.fromhex('ca0b8752')),
    (0x40f2d7cc, 'mask_40F2D7CC', bytes.fromhex('0b078752'), bytes.fromhex('cb078752')),
    (0x40f2cc68, 'mask_40F2CC68', bytes.fromhex('0a0f8752'), bytes.fromhex('ca0f8752')),
    (0x40f2ed7c, 'mask_40F2ED7C', bytes.fromhex('0a038652'), bytes.fromhex('ca038652')),
    (0x40f2cb70, 'cond_branch_40f2cb70', bytes.fromhex('08030054'), bytes.fromhex('18000014')),
    (0x4102fee4, 'logical_imm_4102fee4', bytes.fromhex('e92b1d32'), bytes.fromhex('e9331f32')),
    (0x40e2f7e4, 'naturalize_40e2f7e4', bytes.fromhex('e8030032'), bytes.fromhex('fbffff17')),
)
# The 18 kept small spans, transcribed from af0447-spans-lite.json: site
# VA, size, vendored purpose, applied bytes, stock preimage.
SMALL_SPANS = (
    (0x4051852c, 4, 'custom entry: skip obsolete hide33a5 block',
     bytes.fromhex('07000014'), bytes.fromhex('a1748652')),
    (0x405185d8, 4, 'custom entry: skip obsolete hide31f3 block',
     bytes.fromhex('09000014'), bytes.fromhex('613e8652')),
    (0x405187a4, 4, 'custom group table pointer lane 0',
     bytes.fromhex('13ef92d2'), bytes.fromhex('93bc98d2')),
    (0x405187ac, 4, 'custom group table pointer lane 1',
     bytes.fromhex('f364a8f2'), bytes.fromhex('1356a8f2')),
    (0x405187b0, 4, 'custom group table pointer lane 2',
     bytes.fromhex('1300c0f2'), bytes.fromhex('1300c0f2')),
    (0x405187bc, 4, 'custom group table pointer lane 3',
     bytes.fromhex('1300e0f2'), bytes.fromhex('1300e0f2')),
    (0x405187c4, 4, 'custom group lookup count95->96',
     bytes.fromhex('010c8052'), bytes.fromhex('e10b8052')),
    (0x4051ab04, 4, 'custom refresh: skip obsolete hidden33a5 old-value/number block',
     bytes.fromhex('2d000014'), bytes.fromhex('a1748652')),
    (0x4052ee60, 16, 'custom metadata lookup table pointer',
     bytes.fromhex('0aef92d2ea64a8f20a00c0f20a00e0f2'),
     bytes.fromhex('8abc98d20a56a8f20a00c0f20a00e0f2')),
    (0x4052ee9c, 4, 'custom metadata final index94->95',
     bytes.fromhex('3f7d0171'), bytes.fromhex('3f790171')),
    (0x4052eeac, 16, 'custom group-id lookup table pointer',
     bytes.fromhex('09ef92d2e964a8f20900c0f20900e0f2'),
     bytes.fromhex('89bc98d20956a8f20900c0f20900e0f2')),
    (0x4052eee4, 4, 'custom group-id final index94->95',
     bytes.fromhex('1f7d0171'), bytes.fromhex('1f790171')),
    (0x40fdbc7c, 4, 'Downstream type-consumer mode filter permits single1/dynamic2',
     bytes.fromhex('c90f8752'), bytes.fromhex('090f8752')),
    (0x44d69d08, 8, 'photo hidden custom state callbacks -> AF checkbox module',
     bytes.fromhex('50a5274300000000'), bytes.fromhex('d0a68e020a000000')),
    (0x44d69d30, 8, 'photo hidden custom state page -> AF checkbox page',
     bytes.fromhex('78a5274300000000'), bytes.fromhex('30938b020a000000')),
    (0x44d69f48, 8, 'video hidden custom state callbacks -> AF checkbox module',
     bytes.fromhex('48a9274300000000'), bytes.fromhex('c0a78e020a000000')),
    (0x44d69f70, 8, 'video hidden custom state page -> AF checkbox page',
     bytes.fromhex('70a9274300000000'), bytes.fromhex('10958b020a000000')),
    (0x44e96070, 8, 'Raw dynamic subtype record adds existing effective-type refresh association',
     bytes.fromhex('f0a9274300000000'), bytes.fromhex('0000000000000000')),
)
# Single-site ledger facts (design spec 4.3 and the disassembly of the
# vendored tail; the preimage words verified against the genuine payload).
CHAIN_VA, CHAIN_STOCK = 0x4032E134, bytes.fromhex('88ab99d2')  # movz x8,#0xCD5C
GATE_VA, GATE_STOCK = 0x40F18DDC, bytes.fromhex('1f340071')   # cmp w0,#0xD1
REFRESH_SLOT_VA, REFRESH_SLOT_STOCK = 0x44D54FE8, struct.pack('<Q', 0x40518D90)
TRAMPOLINE_SITES = {
    1: 0x4032DB6C, 2: 0x4032E19C, 3: 0x4032E258, 4: 0x4032E2A0,
    5: 0x4032E364, 6: 0x4032E458, 7: 0x4032E4B0, 8: 0x4032E554,
    9: 0x4032E618,
}
TRAMPOLINE_STOCK = {1: bytes.fromhex('89ab99d2')}   # word 0xD299AB89: movz x9,#0xCD5C at site 1
TRAMPOLINE_STOCK.update({i: bytes.fromhex('88ab99d2') for i in range(2, 10)})
# The span-27 pointer fields: field VA, spaf-menu entry, the old tail
# pointer the vendored span carried there (spec 2.3, cross-checked against
# the vendored page-data bytes).
PAGEDATA_PTR_FIELDS = (
    (0x4327A550, 'spaf_page_entry_photo', 0x40F41338),
    (0x4327A948, 'spaf_page_entry_video', 0x40F41360),
    (0x4327A558, 'spaf_cb_ret', 0x40F41388),
    (0x4327A950, 'spaf_cb_ret', 0x40F41388),
    (0x4327A568, 'spaf_cb_one', 0x40F4138C),
    (0x4327A960, 'spaf_cb_one', 0x40F4138C),
    (0x4327A570, 'spaf_fill', 0x40F41394),
    (0x4327A968, 'spaf_fill', 0x40F41394),
    (0x43279FA0, 'spaf_toggle', 0x40F4143C),
    (0x43279FC0, 'spaf_toggle', 0x40F4143C),
    (0x4327A020, 'spaf_toggle', 0x40F4143C),
    (0x4327A060, 'spaf_toggle', 0x40F4143C),
)
# The genuine stock preimage hashes of the three big data spans (computed
# from the official payload; only the genuine stock can match them).
# LedgerConstantsTests pins the patcher's three constants against this
# table, EmitterTests swaps them for the synthetic digests, and
# RealStockTests requires the genuine regions to hash to them.
DATA_SPAN_STOCK_SHA256 = {
    'page-data': 'a8c1948628698bf08be6c5842c8b0a70a0e07f2ee2180025bf6ce65bc4db99f0',
    'rows96': '28cf8134e801212edf1fb7db95d42528dfb74642ea4fac26d051d63d513313a4',
    'events96': '4b3ecf22cc826747b7732d39e042fe9df8b669139d5d0e6ef425979a8d99516f',
}
DATA = ROOT / 'z8spaf' / 'data'
RET = struct.pack('<I', 0xD65F03C0)
MAGIC = 0x3146415A
EDIT_COUNT = 87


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
    (any parent carrying firmware/Z_8_0311.bin, read through Package), then
    the z8-qemu MAIN.bi module image (the payload without its trailing
    CRC16, rebuilt here in the 81,807,711-byte compose form)."""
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


def synthetic_eg():
    """A stock base that satisfies every pinned ledger expectation.

    Built from the patcher's own tables (the hook preimages, the patch
    words, the small-span preimages and the single-site stock words) over
    an otherwise zero image, so the emitter logic is testable without the
    firmware fixture.  The three big data-span regions stay zero here;
    EmitterTests swaps the three sha pins for these regions' actual
    digests, so the stock-strict build passes on this base too."""
    end = 0x44E96070 + 16 - BASE
    eg = bytearray(end)
    w = lambda va, data: eg.__setitem__(slice(va - BASE, va - BASE + len(data)), data)  # noqa: E731
    for va, symbol, before, after in patcher.HOOK_SITES:
        w(va, before)
    w(patcher.CHAIN_VA, patcher.CHAIN_STOCK)
    for va, name, old, new in patcher.PATCH_WORDS:
        w(va, old)
    for va, size, purpose, new, stock in patcher.SMALL_SPANS:
        w(va, stock)
    w(patcher.GATE_VA, patcher.GATE_STOCK)
    for idx, va in patcher.TRAMPOLINE_SITES.items():
        w(va, patcher.TRAMPOLINE_STOCK[idx])
    w(patcher.REFRESH_SLOT_VA, patcher.REFRESH_SLOT_STOCK)
    return bytes(eg)


def fake_units():
    """Units with the real pinned entry VAs and trivial code.

    Every fake entry VA sits inside its unit's fake code span and every
    code fits its window, so the emitter's span validation passes.  The
    gate code carries the magic word so the literal scan has its object;
    no unit stores anything, so the census passes vacuously (the census
    over real code is RealUnitsTests' business)."""
    code = RET * 0x60
    gate_code = RET * 6 + struct.pack('<I', MAGIC) + RET
    return {
        'spaf-core': (code, dict(CORE_PINNED)),
        'spaf-text': (RET * 0x30, {'spaf_tramp_%d' % i: 0x401A8000 + 0x10 * i
                                   for i in range(1, 10)}),
        'spaf-menu': (RET * 0x100, {
            'spaf_page_entry_photo': 0x401AA1F8, 'spaf_page_entry_video': 0x401AA220,
            'spaf_cb_ret': 0x401AA248, 'spaf_cb_one': 0x401AA24C,
            'spaf_fill': 0x401AA0B4, 'spaf_toggle': 0x401AA000,
            'spaf_refresh_wrapper': 0x401AA254}),
        'spaf-gate': (gate_code, dict(GATE_PINNED)),
        'spaf-arena': (RET * 0x10, {'spaf_shim': 0x401E4000}),
        'spaf-dualbox': (RET * 8, {'spaf_dualbox': 0x401E5D50}),
    }


def encode_branch(va, target, link=False):
    delta = target - va
    assert delta % 4 == 0, 'misaligned branch'
    return struct.pack('<I', (0x94000000 if link else 0x14000000)
                       | ((delta // 4) & 0x3FFFFFF))


def decode_branch(va, word):
    top = word >> 26
    assert top in (0x05, 0x25), 'not a b/bl word at %#x' % va
    delta = word & 0x3FFFFFF
    if delta & 0x2000000:
        delta -= 0x4000000
    return va + delta * 4


class LedgerConstantsTests(unittest.TestCase):
    """The patcher constants against their design values."""

    def test_trampoline_sites(self):
        self.assertEqual(patcher.TRAMPOLINE_SITES, TRAMPOLINE_SITES)
        self.assertEqual(set(patcher.TRAMPOLINE_STOCK), set(TRAMPOLINE_SITES))
        for idx, va in TRAMPOLINE_SITES.items():
            self.assertEqual(patcher.TRAMPOLINE_STOCK[idx], TRAMPOLINE_STOCK[idx])

    def test_forbidden_regions(self):
        # The stock jump table holds 1,448 eight-byte entries and runs from
        # 0x44EC94B0 to 0x44ECC1F0 (11,584 B); the forbidden region covers
        # every entry.
        self.assertEqual(tuple(map(tuple, patcher.FORBIDDEN_REGIONS)),
                         ((0x40F3911C, 0x40F433EC), (0x44EC94B0, 0x44ECC1F0)))
        self.assertEqual((0x44ECC1F0 - 0x44EC94B0) // 8, 1448)

    def test_pagedata_pointer_fields(self):
        self.assertEqual(patcher.PAGEDATA_PTR_FIELDS, PAGEDATA_PTR_FIELDS)
        for va, name, old_tail in PAGEDATA_PTR_FIELDS:
            self.assertGreaterEqual(va, patcher.PAGEDATA_BASE)
            self.assertLess(va, patcher.PAGEDATA_BASE + 5564)
            self.assertEqual(va % 8, 0)

    def test_transcribed_tables(self):
        self.assertEqual(len(patcher.HOOK_SITES), 32)
        self.assertEqual(patcher.HOOK_SITES, HOOK_SITES)
        self.assertEqual(len(patcher.PATCH_WORDS), 15)
        self.assertEqual(patcher.PATCH_WORDS, PATCH_WORDS)
        self.assertEqual(len(patcher.SMALL_SPANS), 18)
        self.assertEqual(patcher.SMALL_SPANS, SMALL_SPANS)
        self.assertEqual(patcher.CHAIN_VA, CHAIN_VA)
        self.assertEqual(patcher.CHAIN_STOCK, CHAIN_STOCK)
        self.assertEqual(patcher.GATE_VA, GATE_VA)
        self.assertEqual(patcher.GATE_STOCK, GATE_STOCK)
        self.assertEqual(patcher.REFRESH_SLOT_VA, REFRESH_SLOT_VA)
        self.assertEqual(patcher.REFRESH_SLOT_STOCK, REFRESH_SLOT_STOCK)

    def test_unit_windows_match_specs(self):
        from z8patch import compiled
        for name, (base, limit) in patcher.UNIT_WINDOWS.items():
            spec = compiled.SPECS[name]
            self.assertEqual((spec['asm_base'], spec['limit']), (base, limit),
                             'unit window of %s disagrees with SPECS' % name)
        self.assertEqual(set(patcher.UNIT_WINDOWS), {
            'spaf-core', 'spaf-text', 'spaf-menu', 'spaf-gate',
            'spaf-arena', 'spaf-dualbox'})

    def test_census_whitelists_stay_inside_their_windows(self):
        for name, entries in patcher.STORE_CENSUS_WHITELISTS.items():
            base, limit = patcher.UNIT_WINDOWS[name]
            for address in entries:
                self.assertTrue(base <= address < limit,
                                'whitelist address %#x of %s lies outside its window'
                                % (address, name))

    def test_no_ledger_entry_lands_in_a_restored_region(self):
        sites = [va for va, _, _, _ in patcher.HOOK_SITES]
        sites += [va for va, _, _, _ in patcher.PATCH_WORDS]
        sites += [va for va, _, _, _, _ in patcher.SMALL_SPANS]
        sites += [patcher.CHAIN_VA, patcher.GATE_VA, patcher.REFRESH_SLOT_VA]
        sites += list(patcher.TRAMPOLINE_SITES.values())
        sites += [va for va, _, _ in patcher.PAGEDATA_PTR_FIELDS]
        for va in sites:
            for lo, hi in patcher.FORBIDDEN_REGIONS:
                self.assertFalse(lo <= va < hi,
                                 'ledger site %#x falls inside the restored region'
                                 ' [%#x, %#x)' % (va, lo, hi))


    def test_data_span_stock_pins(self):
        # The three big data spans assert their stock regions through
        # pinned sha256 digests; this pins the pins (a removed or
        # retitled constant in the patcher fails here, and the emitter
        # class below fails the build without them).
        for name, constant, expected in (
                ('page-data', 'PAGEDATA_STOCK_SHA256', DATA_SPAN_STOCK_SHA256['page-data']),
                ('rows96', 'ROWS96_STOCK_SHA256', DATA_SPAN_STOCK_SHA256['rows96']),
                ('events96', 'EVENTS96_STOCK_SHA256', DATA_SPAN_STOCK_SHA256['events96'])):
            self.assertEqual(getattr(patcher, constant, None), expected,
                             'the patcher lost the stock sha256 pin for %s '
                             '(%s)' % (name, constant))


@unittest.skipIf(not CAPSTONE, 'no capstone for the store census')
class EmitterTests(unittest.TestCase):
    """The edit list on a synthetic stock base with fake units.

    The build is stock-strict: every word and span edit asserts its
    pinned preimage, every placement asserts the stock-zero window and
    the three big data spans assert their stock-region sha256.  The
    synthetic base carries its own region bytes, so setUpClass swaps
    the three sha pins for those regions' actual digests (kept for the
    class lifetime and restored in tearDownClass); the genuine-pin
    checks -- the big-span hashes, the payload shape, the stock-zero
    windows, the doctored genuine hook word -- are RealStockTests'."""

    @classmethod
    def setUpClass(cls):
        cls.eg = synthetic_eg()
        cls.units = fake_units()
        spans = (('ROWS96_STOCK_SHA256', patcher.ROWS96_VA, patcher.ROWS96_BYTES),
                 ('EVENTS96_STOCK_SHA256', patcher.EVENTS96_VA, patcher.EVENTS96_BYTES),
                 ('PAGEDATA_STOCK_SHA256', patcher.PAGEDATA_BASE, patcher.PAGEDATA_BYTES))
        cls._pin_patches = []
        try:
            for constant, va, size in spans:
                region = cls.eg[va - BASE:va - BASE + size]
                pinned = mock.patch.object(patcher, constant,
                                           hashlib.sha256(region).hexdigest())
                pinned.start()
                cls._pin_patches.append(pinned)
            cls.edits = patcher.build_main(cls.eg, cls.units)
        except Exception:
            for pinned in cls._pin_patches:
                pinned.stop()
            raise
        cls.by_offset = {e['offset']: e for e in cls.edits}

    @classmethod
    def tearDownClass(cls):
        for pinned in cls._pin_patches:
            pinned.stop()

    def edit_at(self, va):
        self.assertIn(va - BASE, self.by_offset, 'no edit at %#x' % va)
        return self.by_offset[va - BASE]

    def test_edit_count_and_record_shape(self):
        self.assertEqual(len(self.edits), EDIT_COUNT)
        offsets = sorted(e['offset'] for e in self.edits)
        self.assertEqual(len(set(offsets)), EDIT_COUNT)
        for e in self.edits:
            self.assertEqual(sorted(e), ['end', 'new', 'offset', 'old', 'purpose'])
            self.assertIsInstance(e['new'], bytes)
            self.assertIsInstance(e['old'], bytes)
            self.assertTrue(e['purpose'])
            self.assertEqual(e['end'] - e['offset'], len(e['new']))
            # The record's old field is the input's bytes at the edit
            # site (Image.put records them).  The preimage ASSERTION
            # happened inside build_main: expect for the word and span
            # edits, expect_zero for the placements, and the pinned
            # sha256 for the three big data spans -- the per-class
            # tests below pin those expectations against this payload.
            self.assertEqual(e['old'], self.eg[e['offset']:e['end']])

    def test_no_edit_inside_the_restored_regions(self):
        for e in self.edits:
            va = e['offset'] + BASE
            for lo, hi in patcher.FORBIDDEN_REGIONS:
                self.assertFalse(va < hi and lo < e['end'] + BASE,
                                 'edit at %#x overlaps the restored region' % va)

    def test_unit_placements(self):
        codes = {name: unit[0] for name, unit in self.units.items()}
        for name, (base, limit) in patcher.UNIT_WINDOWS.items():
            e = self.edit_at(base)
            self.assertEqual(e['new'], codes[name])
            self.assertFalse(any(e['old']), 'the %s window is not free' % name)

    def test_z9_slice(self):
        e = self.edit_at(0x401E4500)
        self.assertEqual(e['new'], (DATA / 'z9-slice.bin').read_bytes())
        self.assertFalse(any(e['old']))

    def test_hook_words(self):
        for va, symbol, before, after in HOOK_SITES:
            e = self.edit_at(va)
            self.assertEqual(e['old'], before)
            self.assertEqual(e['new'], after)
            target = decode_branch(va, struct.unpack('<I', after)[0])
            self.assertEqual(target, CORE_PINNED[symbol],
                             'hook at %#x does not reach %s' % (va, symbol))

    def test_chain_patch(self):
        e = self.edit_at(CHAIN_VA)
        self.assertEqual(e['old'], CHAIN_STOCK)
        self.assertEqual(e['new'], encode_branch(CHAIN_VA, 0x401A0040))
        self.assertEqual(decode_branch(CHAIN_VA, struct.unpack('<I', e['new'])[0]),
                         CORE_PINNED['spaf_menu_text'])

    def test_arena_entry_words(self):
        for va, name, old, new in PATCH_WORDS[:2]:
            e = self.edit_at(va)
            self.assertEqual(e['old'], old)
            self.assertEqual(e['new'], new)
        shim = self.edit_at(0x40DFF688)
        self.assertEqual(decode_branch(0x40DFF688, struct.unpack('<I', shim['new'])[0]),
                         ARENA_PINNED['spaf_shim'])
        dualbox = self.edit_at(0x403852C4)
        self.assertEqual(decode_branch(0x403852C4, struct.unpack('<I', dualbox['new'])[0]),
                         ARENA_PINNED['spaf_dualbox'])

    def test_mask_immediates_and_small_patches(self):
        for va, name, old, new in PATCH_WORDS[2:]:
            e = self.edit_at(va)
            self.assertEqual(e['old'], old)
            self.assertEqual(e['new'], new)

    def test_small_spans(self):
        for va, size, purpose, new, stock in SMALL_SPANS:
            e = self.edit_at(va)
            self.assertEqual(e['old'], stock)
            self.assertEqual(e['new'], new)
            self.assertIn(purpose, e['purpose'])

    def test_data_spans(self):
        # rows96 and events96 ride their carried files verbatim; the
        # page-data edit re-encodes twelve pointer fields on top of the
        # carried file (test_pagedata_pointer_fields pins that), so its
        # new bytes are not the raw file.  The preimage of each big
        # span is asserted at build time through the region sha256 --
        # here the swapped synthetic pin, on the genuine payload the
        # genuine pin (RealStockTests pins the digest on the emitted
        # record's old bytes).
        for name, va in (('rows96', 0x43A99DD8), ('events96', 0x43A9AE58)):
            e = self.edit_at(va)
            self.assertEqual(e['new'], (DATA / (name + '.bin')).read_bytes())
        self.edit_at(patcher.PAGEDATA_BASE)

    def test_mode_gate_word(self):
        e = self.edit_at(GATE_VA)
        self.assertEqual(e['old'], GATE_STOCK)
        self.assertEqual(e['new'], encode_branch(GATE_VA, GATE_PINNED['spaf_gate']))

    def test_trampoline_site_words(self):
        for idx, va in TRAMPOLINE_SITES.items():
            e = self.edit_at(va)
            self.assertEqual(e['old'], TRAMPOLINE_STOCK[idx])
            target = self.units['spaf-text'][1]['spaf_tramp_%d' % idx]
            self.assertEqual(e['new'], encode_branch(va, target))

    def test_pagedata_pointer_fields(self):
        e = self.edit_at(patcher.PAGEDATA_BASE)
        page = bytearray((DATA / 'page-data.bin').read_bytes())
        menu = self.units['spaf-menu'][1]
        for va, name, old_tail in PAGEDATA_PTR_FIELDS:
            struct.pack_into('<Q', page, va - patcher.PAGEDATA_BASE, menu[name])
        self.assertEqual(e['new'], bytes(page))

    def test_refresh_slot(self):
        e = self.edit_at(REFRESH_SLOT_VA)
        self.assertEqual(e['old'], REFRESH_SLOT_STOCK)
        wrapper = self.units['spaf-menu'][1]['spaf_refresh_wrapper']
        self.assertEqual(e['new'], struct.pack('<Q', wrapper))

    def test_missing_unit_is_refused(self):
        units = dict(self.units)
        del units['spaf-gate']
        with self.assertRaises(ValueError) as caught:
            patcher.build_main(self.eg, units)
        self.assertIn('spaf-gate', str(caught.exception))

    def test_unregistered_entry_name_is_refused(self):
        # A pointer field naming an entry the unit never registered (Review
        # Focus 3: an unregistered pointer name must fail the build).
        doctored = ((0x4327A558, 'spaf_not_registered', 0x40F41388),)
        with mock.patch.object(patcher, 'PAGEDATA_PTR_FIELDS', doctored):
            with self.assertRaises(ValueError) as caught:
                patcher.build_main(self.eg, self.units)
        self.assertIn('spaf_not_registered', str(caught.exception))

    def test_missing_hook_entry_is_refused(self):
        units = dict(self.units)
        entries = dict(units['spaf-core'][1])
        del entries['spaf_font_leave']
        units['spaf-core'] = (units['spaf-core'][0], entries)
        with self.assertRaises(ValueError) as caught:
            patcher.build_main(self.eg, units)
        self.assertIn('spaf_font_leave', str(caught.exception))

    def test_edit_into_a_restored_region_is_refused(self):
        # Review Focus 4: throwing an edit into a restored region must
        # fail the build (the guard fires before any preimage check).
        doctored = ((0x40F40000, 4, 'doctored span inside the restored dispatcher',
                     b'\x00\x00\x00\x14', b'\xaa\xbb\xcc\xdd'),)
        with mock.patch.object(patcher, 'SMALL_SPANS', doctored):
            with self.assertRaises(ValueError) as caught:
                patcher.build_main(self.eg, self.units)
        self.assertIn('restored', str(caught.exception))

    def test_edit_inside_the_jump_table_tail_is_refused(self):
        # The restored jump-table span was extended from its first pin at
        # entry 1,384 (0x44ECBFF0) to 0x44ECC1F0 (1,448 entries), so the
        # last 512 B of the table, past the old endpoint, belongs to the
        # restored region as well: an edit there must fail the
        # forbidden-region guard, not reach the image layer (the guard
        # fires first and names the restored region).
        for va in (0x44ECBFF0, 0x44ECC000, 0x44ECC1E8):
            doctored = ((va, 8, 'doctored span inside the jump-table tail',
                         b'\x00' * 8, b'\xff' * 8),)
            with self.subTest(hex(va)):
                with mock.patch.object(patcher, 'SMALL_SPANS', doctored):
                    with self.assertRaisesRegex(ValueError, 'restored'):
                        patcher.build_main(self.eg, self.units)

    def test_wrong_preimage_is_refused(self):
        eg = bytearray(self.eg)
        va = SMALL_SPANS[0][0]
        eg[va - BASE] ^= 0xFF
        with self.assertRaises(ValueError) as caught:
            patcher.build_main(bytes(eg), self.units)
        self.assertIn('unexpected stock bytes', str(caught.exception))

    def test_store_census_is_wired(self):
        # Guard A wiring: a fake unit that stores into its own window is
        # refused before any edit exists.
        code = (struct.pack('<I', 0xD2840009)      # movz x9, #0x2000
                + struct.pack('<I', 0xF2A80369)    # movk x9, #0x401B, lsl 16
                + struct.pack('<I', 0xB9000128)    # str w8, [x9]
                + struct.pack('<I', MAGIC) + RET)
        units = dict(self.units)
        units['spaf-gate'] = (code, dict(GATE_PINNED))
        with self.assertRaises(ValueError) as caught:
            patcher.build_main(self.eg, units)
        self.assertIn('cave window', str(caught.exception))

    def test_gate_magic_literal_is_required(self):
        # The literal scan: a gate unit without the magic word is refused.
        units = dict(self.units)
        units['spaf-gate'] = (RET * 8, dict(GATE_PINNED))
        with self.assertRaises(ValueError) as caught:
            patcher.build_main(self.eg, units)
        self.assertIn('magic', str(caught.exception))

    def test_wrong_data_span_preimage_is_refused(self):
        # One doctored byte inside each of the three big span regions
        # must fail that region's sha256 pin before the edit exists;
        # each region names itself in the refusal, so a dropped
        # _require_stock call fails exactly its own iteration.
        spans = ((0x43A99DD8, 4224, '96-row table'),
                 (0x43A9AE58, 768, 'event pointer table'),
                 (0x43279498, 5564, 'checkbox page data'))
        for va, size, what in spans:
            eg = bytearray(self.eg)
            eg[va - BASE + size // 2] ^= 0xFF
            with self.assertRaises(ValueError) as caught:
                patcher.build_main(bytes(eg), self.units)
            self.assertIn('genuine C 3.11 payload', str(caught.exception))
            self.assertIn(what, str(caught.exception))


@unittest.skipIf(not CAPSTONE, 'no capstone for the store census')
class RealStockTests(unittest.TestCase):
    """The build against the genuine C 3.11 payload with fake units.

    Only the genuine stock can match the three sha pins as pinned, so
    this group needs the firmware fixture and skips without it."""

    @classmethod
    def setUpClass(cls):
        eg = real_stock_eg()
        if eg is None:
            raise unittest.SkipTest('no stock firmware fixture (worktree '
                                    'firmware/, main checkout or z8-qemu MAIN.bi)')
        cls.eg = eg
        cls.units = fake_units()
        cls.edits = patcher.build_main(eg, cls.units)

    def test_payload_shape(self):
        self.assertEqual(len(self.eg), 81807711)

    def test_every_pinned_preimage_matched_the_genuine_stock(self):
        # The build itself is the proof: every pinned hook, patch, span,
        # gate, trampoline and slot preimage equals the genuine payload,
        # and the three big data spans hashed to their pinned digests.
        self.assertEqual(len(self.edits), EDIT_COUNT)

    def test_big_data_span_preimages(self):
        # The emitted records' old bytes hash to the genuine pins, and
        # the patcher's pins equal the independently pinned digests.
        by_offset = {e['offset']: e for e in self.edits}
        spans = (('rows96', 0x43A99DD8, patcher.ROWS96_STOCK_SHA256),
                 ('events96', 0x43A9AE58, patcher.EVENTS96_STOCK_SHA256),
                 ('page-data', patcher.PAGEDATA_BASE, patcher.PAGEDATA_STOCK_SHA256))
        for name, va, pin in spans:
            e = by_offset[va - BASE]
            self.assertEqual(pin, DATA_SPAN_STOCK_SHA256[name])
            self.assertEqual(hashlib.sha256(e['old']).hexdigest(), pin,
                             'the %s preimage is not the genuine stock' % name)

    def test_placement_windows_are_stock_zero(self):
        for name, (base, limit) in patcher.UNIT_WINDOWS.items():
            self.assertFalse(any(self.eg[base - BASE:limit - BASE]))
        self.assertFalse(any(self.eg[0x401E4500 - BASE:0x401E5D50 - BASE]))

    def test_wrong_real_preimage_is_refused(self):
        # A doctored hook-site word: the expect check of the word edits.
        eg = bytearray(self.eg)
        va = HOOK_SITES[0][0]
        eg[va - BASE] ^= 0xFF
        with self.assertRaises(ValueError) as caught:
            patcher.build_main(bytes(eg), self.units)
        self.assertIn('unexpected stock bytes', str(caught.exception))


@unittest.skipIf(not CAPSTONE, 'no capstone for the store census')
@unittest.skipIf(CLANG is None, 'no clang for the aarch64 unit build')
class RealUnitsTests(unittest.TestCase):
    """The build over the six real compiled units and the real payload."""

    @classmethod
    def setUpClass(cls):
        eg = real_stock_eg()
        if eg is None:
            raise unittest.SkipTest('no stock firmware fixture')
        cls.eg = eg
        from z8patch import compiled
        cls.units = {}
        for name in patcher.UNIT_WINDOWS:
            code, observed = compiled.compile_unit(name, CLANG)
            entries = {k: int(v['va'], 16) for k, v in observed['symbols'].items()}
            cls.units[name] = (bytes(code), entries)
        cls.edits = patcher.build_main(eg, cls.units)

    def test_build_with_real_units(self):
        # The store census ran over the real code with the
        # written-evidence whitelists, and the magic scan found the real
        # gate literal: the build completing is the proof.
        self.assertEqual(len(self.edits), EDIT_COUNT)

    def test_real_entry_coupling(self):
        by_offset = {e['offset']: e for e in self.edits}
        core = self.units['spaf-core'][1]
        menu = self.units['spaf-menu'][1]
        text = self.units['spaf-text'][1]
        gate = self.units['spaf-gate'][1]
        # The re-encoded words reach the real entries.
        word = struct.unpack('<I', by_offset[patcher.GATE_VA - BASE]['new'])[0]
        self.assertEqual(decode_branch(patcher.GATE_VA, word), gate['spaf_gate'])
        for idx, va in TRAMPOLINE_SITES.items():
            word = struct.unpack('<I', by_offset[va - BASE]['new'])[0]
            self.assertEqual(decode_branch(va, word), text['spaf_tramp_%d' % idx])
        # The page-data pointer fields equal the real spaf-menu entries.
        page = by_offset[patcher.PAGEDATA_BASE - BASE]['new']
        for va, name, old_tail in PAGEDATA_PTR_FIELDS:
            at = va - patcher.PAGEDATA_BASE
            self.assertEqual(struct.unpack_from('<Q', page, at)[0], menu[name])
        # The span-31 slot equals the real refresh wrapper.
        slot = struct.unpack('<Q', by_offset[REFRESH_SLOT_VA - BASE]['new'])[0]
        self.assertEqual(slot, menu['spaf_refresh_wrapper'])
        # The pinned entries keep the kept words byte-identical.
        for va, symbol, before, after in HOOK_SITES:
            self.assertEqual(by_offset[va - BASE]['new'], after)
            self.assertEqual(core[symbol], CORE_PINNED[symbol])
        self.assertEqual(menu['spaf_toggle'], 0x401AA000)


if __name__ == '__main__':
    unittest.main(verbosity=2)
