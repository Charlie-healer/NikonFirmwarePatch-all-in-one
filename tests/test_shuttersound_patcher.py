#!/usr/bin/env python3
"""The native shutter sound patcher: the recipe edits of the custom-shutter-sound group.

z8shuttersound/patcher.py::build_main is the group's compose branch. It fills
the ten replay slots of the pinned unit from the stock image, places the unit
and its three read-only tables in the cave, and emits the 25 recipe edits of
spec 4.3. ShuttersoundPatcherTests runs it on the two inputs that the compose
branch passes: the stock firmware fixture and the unit that compiled.load
returns. The class pins:

* the slot fill: each slot takes the stock word of its site, nothing else in
  the unit changes, and the filled unit hashes to filled_sha256 of
  resources/shuttersound.json. The stock instruction words stay out of this
  tree (spec 2.3), so that hash is their pin here as well;
* the edit inventory: 29 edits, that is the unit, the three tables and the 25
  recipe edits, each at its spec address with its new bytes and its preimage
  contract, and no RX map edit;
* the three tables, built from the stock records as spec 2.4 describes them;
* the refusal of a doctored input: a changed word at any of the ten hook
  sites, a changed data preimage, an occupied cave byte, a changed stock
  table, a damaged classifier chain or a changed outer text call each stop the
  build before any edit reaches the image;
* the store census: it runs on the two hand-written assembly sections only,
  by symbol address, with an empty whitelist (spec 4.4).

ShuttersoundRegistryTests pins the registry entries of the group and needs no
firmware: the SPECS window equals the patcher constants, the C-unit entry
contract names the two unit entries that the recipe qwords point to, the
reservation census holds the cave window, and the text loader floor covers it.

The patcher class also needs resources/shuttersound.bin, which ships with the
Release toolkit, and skips without it. The store census needs capstone.
"""
import hashlib
import importlib.util
import json
import struct
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from z8patch import compiled  # noqa: E402
from z8prores.menu import Image  # noqa: E402
from z8shuttersound import builder, patcher  # noqa: E402

FIRMWARE = ROOT / 'firmware' / 'Z_8_0311.bin'
UNIT = ROOT / 'resources' / 'shuttersound.bin'
RECIPE = ROOT / 'resources' / 'shuttersound.json'
# The unit window, the reservation window around it and the three table
# windows (spec 4.2), and the hook site that detects the group.
CAVE, UNIT_LIMIT, CAVE_END = 0x40981000, 0x40986000, 0x40990000
RP_AT, EP_AT, CP_AT = 0x40986000, 0x40987000, 0x40988000
DETECTION = 0x40E3133C
# The stock sites of the ten replayed instructions, in spec 2.3 order.
SITES = dict(api=0x40E3133C, pcm=0x40D23C4C, flags=0x40F9C5CC, terminal=0x40F9CDA0,
             fast_timer=0x40F9CC64, composite=0x40F9CFA4, cxx_stop=0x40F9D00C,
             notice_sync_end=0x40E35420, notice_async_end=0x40E35590, label=0x4032E130)
# The stock records that the three tables clone, and the sizes of the tables (spec 2.4).
STOCK_ROWS, STOCK_EVENTS, STOCK_CLASSES = 0x43D64D94, 0x43D64E70, 0x4320A3CC
RP_BYTES, EP_BYTES, CP_BYTES = 264, 208, 3177
# The classifier words and the outer type text call (spec 2.4).
CLASSIFIER_SITES = (0x403EE460, 0x403EE464, 0x403EE468, 0x403EE46C)
OUTER_TEXT_SITE, OUTER_TEXT_STOCK_CALL = 0x405A5618, 0x403F2920
# (VA, format, stock value, new value or unit symbol) of the ten data edits, verbatim.
DATA_EDITS = (
    (0xA028CB040, '<Q', 0x43D64D94, RP_AT),
    (0xA028CB048, '<Q', 0x43D64E70, EP_AT),
    (0xA028CB050, '<H', 0x0005, 6),
    (0xA028CB058, '<H', 0x01E0, 416),
    (0xA028CB060, '<H', 0x01E0, 416),
    (0x43D9EE68, '<Q', 0x405A5878, 'mark2_discovery_submit'),
    (0x43D9EE88, '<Q', 0x405A5878, 'mark2_discovery_submit'),
    (0x43D9EF28, '<Q', 0x405A5878, 'mark2_discovery_submit'),
    (0xA028ED100, '<Q', 0x405A57F4, 'mark2_sound_refresh'),
    (0x401680E8, '<Q', 0x208E000, 0x2090000),
)


def offset(va):
    """The EG offset of a stock VA. The boot-copied data mirror sits at 0x4B13000 (spec 2.4)."""
    return va - 0xA02808000 + 0x4B13000 if va >= 0xA02808000 else va - 0x40160000


def branch_target(word, at):
    """The target VA of the B or BL `word` at VA `at`. imm26 counts words and is signed."""
    imm = word & 0x3FFFFFF
    if imm & 0x2000000:
        imm -= 0x4000000
    return at + 4 * imm


def wide_immediate(word):
    """(mnemonic, register, shift, immediate) of a 64-bit MOVZ or MOVK word, else None."""
    if word & 0xFF800000 == 0xD2800000:
        return 'movz', 'x%d' % (word & 31), (word >> 21 & 3) * 16, word >> 5 & 0xFFFF
    if word & 0xFF800000 == 0xF2800000:
        return 'movk', 'x%d' % (word & 31), (word >> 21 & 3) * 16, word >> 5 & 0xFFFF
    return None


class RecordingImage(Image):
    """The compose image, keeping the preimage contract of every edit.

    An edit is expect_zero (the stock bytes must be free), or it carries an
    expect preimage, or it has neither. The edit rows of Image record none of
    that, so the tests read the contracts from here: offset -> (bytes,
    expect_zero, expect).
    """

    def __init__(self, data):
        super().__init__(data)
        self.contracts = {}

    def put(self, at, data, purpose, expect_zero=False, expect=None):
        self.contracts[at] = (len(data), expect_zero, expect)
        super().put(at, data, purpose, expect_zero=expect_zero, expect=expect)


def reservation_census():
    """The CENSUS table of ReservationCensusTests in tests/test_videoorientation.py."""
    spec = importlib.util.spec_from_file_location('test_videoorientation',
                                                  ROOT / 'tests' / 'test_videoorientation.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.ReservationCensusTests.CENSUS


class ShuttersoundRegistryTests(unittest.TestCase):
    """The registry entries of the group. No firmware and no unit bytes needed."""

    def test_constants_name_the_spec_windows(self):
        self.assertEqual((patcher.CAVE, patcher.UNIT_LIMIT, patcher.RP_AT, patcher.EP_AT,
                          patcher.CP_AT, patcher.DETECTION),
                         (0x40981000, 0x40986000, 0x40986000, 0x40987000, 0x40988000, 0x40E3133C))
        spec = compiled.SPECS['shuttersound']
        self.assertEqual((spec['cave'], spec['limit'], spec['entry']),
                         (patcher.CAVE, patcher.UNIT_LIMIT, 'm2_notice_slot'))
        # The reservation window spans 0xF000 bytes: the unit window, the three
        # table pages and the tail. The detection site is the api hook site.
        self.assertEqual(patcher.CAVE_END - patcher.CAVE, 0xF000)
        self.assertEqual(patcher.DETECTION, builder.DISPLACED['api'])
        self.assertTrue(patcher.CAVE <= patcher.UNIT_LIMIT <= patcher.RP_AT < patcher.EP_AT < patcher.CP_AT
                        < patcher.CAVE_END)

    def test_unit_entry_contract(self):
        from z8patch.contract import C_UNIT_ENTRY_CONTRACT, registered_unit_entries
        names = ('mark2_discovery_submit', 'mark2_sound_refresh')
        self.assertEqual(C_UNIT_ENTRY_CONTRACT['shuttersound'], names)
        units = json.loads((ROOT / 'resources' / 'compiled.json').read_text(encoding='utf-8'))['units']
        symbols = {name: int(sym['va'], 16) for name, sym in units['shuttersound']['symbols'].items()}
        registered = registered_unit_entries('shuttersound', symbols, compiled.unit_sources('shuttersound'))
        self.assertEqual(registered, {name: symbols[name] for name in names})
        for va in registered.values():
            self.assertTrue(patcher.CAVE <= va < patcher.CAVE + units['shuttersound']['bytes'], hex(va))

    def test_reservation_census_row(self):
        row = (0x40981000, 0x40990000, 'shuttersound unit window')
        census = reservation_census()
        self.assertIn(row, census)
        # The row is the patcher's reservation window, clear of every other reservation.
        self.assertEqual((row[0], row[1]), (patcher.CAVE, patcher.CAVE_END))
        for start, end, owner in census:
            if (start, end) != (row[0], row[1]):
                self.assertTrue(end <= row[0] or row[1] <= start, owner)

    def test_loader_floor(self):
        from z8patch.shared import loader
        # An image that holds the stock loader boundary words at 0x1024D8C, packed as
        # loader() packs a boundary, and nothing else.
        data = bytearray(0x1024D94)
        stock_end = 0x408BF8F0
        struct.pack_into('<II', data, 0x1024D8C, 0xD2800008 | ((stock_end & 0xFFFF) << 5),
                         0xF2A00008 | ((stock_end >> 16) << 5))
        self.assertEqual(loader(Image(bytes(data)), ['custom-shutter-sound'])['end'], '0x40990000')


@unittest.skipUnless(FIRMWARE.is_file() and UNIT.is_file(),
                     'needs the stock firmware fixture and the reviewed shutter sound unit')
class ShuttersoundPatcherTests(unittest.TestCase):
    """build_main on the stock firmware fixture and the reviewed unit."""

    @classmethod
    def setUpClass(cls):
        from z8prores.package import Package
        cls.eg = Package(FIRMWARE.read_bytes()).eg
        cls.zero_slot, profile = compiled.load('shuttersound', 'prebuilt')
        cls.symbols = {name: int(sym['va'], 16) for name, sym in profile['symbols'].items()}
        cls.recipe = json.loads(RECIPE.read_text(encoding='utf-8'))

    def build(self, image=None):
        """Run build_main on the stock fixture; return the unit, the image and the facts."""
        code, detail = bytearray(self.zero_slot), {}
        img = Image(self.eg) if image is None else image
        patcher.build_main(self.eg, code, self.symbols, img, detail)
        return code, img, detail['custom-shutter-sound']

    def assert_refused(self, eg, unit, message):
        """build_main raises for this input, and leaves the unit and the image as they were."""
        code, img = bytearray(unit), Image(eg)
        with self.assertRaisesRegex(ValueError, message):
            patcher.build_main(eg, code, self.symbols, img, {})
        self.assertEqual((bytes(code), img.edits, bytes(img.new)), (unit, [], eg))

    def test_fills_slots_and_pins_filled_sha(self):
        code, _, facts = self.build()
        slots = {}
        for name, site in SITES.items():
            at = self.symbols['displaced_' + name] - CAVE
            slots[at] = self.eg[offset(site):offset(site) + 4]
            self.assertEqual(bytes(code[at:at + 4]), slots[at], name)
        # The ten slots, and no other word of the unit, change.
        self.assertEqual([at for at in range(0, len(code), 4) if code[at:at + 4] != self.zero_slot[at:at + 4]],
                         sorted(slots))
        self.assertEqual(hashlib.sha256(code).hexdigest(), self.recipe['filled_sha256'])
        self.assertEqual(facts['unit'], dict(bytes=len(code), sha256=self.recipe['sha256'],
                                             filled_sha256=self.recipe['filled_sha256']))
        self.assertEqual(facts['cave'], dict(window=[hex(CAVE), hex(CAVE_END)], stock_zero=True,
                                             unit_limit=hex(UNIT_LIMIT)))
        self.assertEqual(facts['slots'], {name: [hex(site), hex(self.symbols['displaced_' + name])]
                                          for name, site in SITES.items()})
        self.assertEqual(facts['detection'], hex(DETECTION))

    def test_unit_other_than_the_recipe_is_refused(self):
        # The hash of the zero-slot unit pins the whole unit. One changed byte,
        # inside a replay slot or anywhere else, refuses the unit before the fill.
        for at in (8, self.symbols['displaced_api'] - CAVE):
            damaged = bytearray(self.zero_slot)
            damaged[at] ^= 1
            with self.subTest(byte=hex(CAVE + at)):
                self.assert_refused(self.eg, bytes(damaged),
                                    'zero-slot shutter-sound unit differs from the reviewed recipe')

    def test_edit_inventory(self):
        img = RecordingImage(self.eg)
        code, _, facts = self.build(image=img)
        edits = {edit['offset']: edit for edit in img.edits}
        # The 29 edits: the unit, the three tables, and the 25 recipe edits of spec 4.3.
        sizes = {offset(CAVE): len(code), offset(RP_AT): RP_BYTES,
                 offset(EP_AT): EP_BYTES, offset(CP_AT): CP_BYTES}
        for site in list(SITES.values()) + [OUTER_TEXT_SITE] + list(CLASSIFIER_SITES):
            sizes[offset(site)] = 4
        for va, fmt, _, _ in DATA_EDITS:
            sizes[offset(va)] = struct.calcsize(fmt)
        self.assertEqual({edit['offset']: edit['end'] - edit['offset'] for edit in img.edits}, sizes)
        self.assertEqual(len(img.edits), 29)
        self.assertEqual(facts['edits'], dict(unit=1, tables=3, hooks=10, outer_type_text=1,
                                              classifier=4, qwords=4, sound_page=5, bss=1, total=29))
        # The unit and the tables land on stock zero, each as one expect_zero edit.
        placed = ((CAVE, len(code)), (RP_AT, RP_BYTES), (EP_AT, EP_BYTES), (CP_AT, CP_BYTES))
        for va, size in placed:
            self.assertEqual(img.contracts[offset(va)], (size, True, None), hex(va))
            self.assertEqual(edits[offset(va)]['old'], bytes(size), hex(va))
        self.assertEqual(edits[offset(CAVE)]['new'], bytes(code))
        # The rest of the reservation window stays stock zero.
        window = img.new[offset(CAVE):offset(CAVE_END)]
        for va, size in placed:
            window[va - CAVE:va - CAVE + size] = bytes(size)
        self.assertEqual(window, bytes(CAVE_END - CAVE))
        # The RX map edits of the stacked product are gone (spec 4.3).
        for va in (0xA02AAB050, 0xA02AAB120):
            self.assertNotIn(offset(va), edits)
        # Ten hook branches: the preimage is the stock word of the site, and the
        # branch goes to the unit's hook for that site.
        for name, site in SITES.items():
            stock = self.eg[offset(site):offset(site) + 4]
            self.assertEqual(img.contracts[offset(site)], (4, False, stock), name)
            word, = struct.unpack('<I', edits[offset(site)]['new'])
            target = self.symbols['mark2_discovery_label' if name == 'label' else 'hook_' + name]
            self.assertEqual((word >> 26, branch_target(word, site)), (0x05, target), name)
        self.assertEqual(branch_target(struct.unpack('<I', edits[offset(DETECTION)]['new'])[0], DETECTION),
                         self.symbols['hook_api'])
        # One BL: the outer type text call.
        word, = struct.unpack('<I', edits[offset(OUTER_TEXT_SITE)]['new'])
        self.assertEqual((word >> 26, branch_target(word, OUTER_TEXT_SITE)),
                         (0x25, self.symbols['mark2_outer_type_text']))
        # Four classifier words: the chain that loads the stock classifier now loads cp.
        # 0x40988000 is 0x8000 in its low half and 0x4098 in its high half.
        stock_chain = [('movz', 'x0', 0, 0xA3CC), ('movk', 'x0', 16, 0x4320),
                       ('movk', 'x0', 32, 0), ('movk', 'x0', 48, 0)]
        self.assertEqual([wide_immediate(struct.unpack_from('<I', self.eg, offset(pc))[0])
                          for pc in CLASSIFIER_SITES], stock_chain)
        self.assertEqual([wide_immediate(struct.unpack('<I', edits[offset(pc)]['new'])[0])
                          for pc in CLASSIFIER_SITES],
                         [('movz', 'x0', 0, 0x8000), ('movk', 'x0', 16, 0x4098),
                          ('movk', 'x0', 32, 0), ('movk', 'x0', 48, 0)])
        self.assertEqual(facts['classifier'], dict(stock=hex(STOCK_CLASSES), table=hex(CP_AT),
                                                   sites=[hex(pc) for pc in CLASSIFIER_SITES]))
        # Ten data edits with their spec 2.4 preimages.
        for va, fmt, stock, new in DATA_EDITS:
            old = struct.pack(fmt, stock)
            replacement = struct.pack(fmt, self.symbols[new] if isinstance(new, str) else new)
            self.assertEqual(img.contracts[offset(va)], (len(old), False, old), hex(va))
            self.assertEqual(edits[offset(va)]['new'], replacement, hex(va))
        self.assertEqual(facts['tables'], dict(rp=[hex(RP_AT), hex(RP_AT + RP_BYTES)],
                                               ep=[hex(EP_AT), hex(EP_AT + EP_BYTES)],
                                               cp=[hex(CP_AT), hex(CP_AT + CP_BYTES)]))
        self.assertEqual(facts['bss'], dict(site='0x401680e8', stock='0x208e000', size='0x2090000'))
        self.assertEqual(facts['entries'], {name: hex(self.symbols[name]) for name in (
            'hook_api', 'hook_pcm', 'hook_flags', 'hook_terminal', 'hook_fast_timer', 'hook_composite',
            'hook_cxx_stop', 'hook_notice_sync_end', 'hook_notice_async_end', 'mark2_discovery_label',
            'mark2_discovery_submit', 'mark2_sound_refresh', 'mark2_outer_type_text')})
        # Every edit replaced stock bytes with its own bytes, and nothing else moved.
        for edit in img.edits:
            self.assertEqual(edit['old'], self.eg[edit['offset']:edit['end']])
            self.assertEqual(img.new[edit['offset']:edit['end']], edit['new'])

    def test_tables_clone_the_stock_records(self):
        _, img, _ = self.build()
        table = {va: bytes(img.new[offset(va):offset(va) + size])
                 for va, size in ((RP_AT, RP_BYTES), (EP_AT, EP_BYTES), (CP_AT, CP_BYTES))}
        # rp: the five stock sound rows, and a sixth cloned from the fifth with the
        # picker label 0xD00 and the item id 0x7E20.
        rows = self.eg[offset(STOCK_ROWS):offset(STOCK_ROWS) + 5 * 44]
        sixth = bytearray(rows[-44:])
        struct.pack_into('<H', sixth, 0, 0xD00)
        struct.pack_into('<I', sixth, 24, 0x7E20)
        self.assertEqual(table[RP_AT], rows + sixth)
        # ep: five stock bindings, all 0x43D9EDC0, and 21 clones of the first.
        first = struct.pack('<Q', 0x43D9EDC0)
        self.assertEqual(self.eg[offset(STOCK_EVENTS):offset(STOCK_EVENTS) + 40], first * 5)
        self.assertEqual(table[EP_AT], first * 26)
        # cp: the stock label classifier and 41 zero class bytes.
        stock = self.eg[offset(STOCK_CLASSES):offset(STOCK_CLASSES) + 0xC40]
        self.assertEqual((len(stock), stock[0x925]), (0xC40, 0))
        self.assertEqual(table[CP_AT], stock + bytes(41))

    def test_doctored_hook_site_rejected(self):
        # The stock words are pinned only through filled_sha256 (spec 2.3). A changed
        # word at any of the ten sites therefore fails the fill check, before any edit.
        for name, site in SITES.items():
            doctored = bytearray(self.eg)
            doctored[offset(site)] ^= 1
            with self.subTest(site=name):
                self.assert_refused(bytes(doctored), self.zero_slot,
                                    'Filled shutter-sound unit differs from the reviewed recipe')

    def test_doctored_stock_facts_rejected(self):
        movz, = struct.unpack_from('<I', self.eg, offset(CLASSIFIER_SITES[0]))
        other_movz = (movz & ~(0xFFFF << 5)) | (0xA3CD << 5)     # the classifier head, immediate changed
        nop = 0xD503201F
        cases = (
            ('occupied cave tail', (CAVE_END - 1, '<B', 1), 'cave is not free in the stock image'),
            ('sound page rows pointer', (0xA028CB040, '<Q', 0x43D64D98), 'differs at 0xa028cb040'),
            ('sound page row count', (0xA028CB050, '<H', 4), 'differs at 0xa028cb050'),
            ('sound page list rectangle', (0xA028CB060, '<H', 0x1E1), 'differs at 0xa028cb060'),
            ('submit event qword', (0x43D9EE88, '<Q', 0x405A587C), 'differs at 0x43d9ee88'),
            ('refresh qword', (0xA028ED100, '<Q', 0x405A57F0), 'differs at 0xa028ed100'),
            ('BSS size word', (0x401680E8, '<Q', 0x208E008), 'differs at 0x401680e8'),
            ('outer type text call', (OUTER_TEXT_SITE, '<I', nop), 'is not a BL to 0x403f2920'),
            ('classifier head', (CLASSIFIER_SITES[0], '<I', other_movz), 'expected exactly one'),
            ('classifier chain loses a word', (CLASSIFIER_SITES[2], '<I', nop),
             'classifier chain .* is not the four words'),
            ('event bindings', (STOCK_EVENTS + 8, '<Q', 0x43D9EDC4), 'five equal pointers'),
            ('classifier fill byte', (STOCK_CLASSES + 0x925, '<B', 2), 'byte at \\+0x925 is not zero'),
        )
        for label, (va, fmt, value), message in cases:
            doctored = bytearray(self.eg)
            struct.pack_into(fmt, doctored, offset(va), value)
            with self.subTest(doctored=label):
                self.assert_refused(bytes(doctored), self.zero_slot, message)

    def test_store_census_on_hand_written_asm(self):
        calls = []
        census = patcher.assert_no_cave_store_targets

        def recording(code, base, window, whitelist=None):
            calls.append((bytes(code), base, window, whitelist))
            return census(code, base, window, whitelist)

        code = bytearray(self.zero_slot)
        detail = {}
        with mock.patch.object(patcher, 'assert_no_cave_store_targets', recording):
            patcher.build_main(self.eg, code, self.symbols, Image(self.eg), detail)
        s = self.symbols
        hooks = (s['hook_api'], s['displaced_notice_async_end'] + 8)
        labels = (s['mark2_discovery_label'], s['displaced_label'] + 8)
        # Two calls, one per hand-written section: the filled unit's bytes of that
        # section, the section address as the base, the cave window, an empty whitelist.
        self.assertEqual([(base, window, whitelist) for _, base, window, whitelist in calls],
                         [(hooks[0], (CAVE, CAVE_END), {}), (labels[0], (CAVE, CAVE_END), {})])
        filled = bytes(code)
        self.assertEqual(calls[0][0], filled[hooks[0] - CAVE:hooks[1] - CAVE])
        self.assertEqual(calls[1][0], filled[labels[0] - CAVE:labels[1] - CAVE])
        # The two ranges are the hand-written code: every hook, thunk and replay slot
        # label of the unit lies in the hooks range, the text intercept in the other.
        self.assertEqual({name for name, va in s.items() if hooks[0] <= va < hooks[1]},
                         {'hook_' + n for n in SITES if n != 'label'}
                         | {'displaced_' + n for n in SITES if n != 'label'}
                         | {'notice_slot_%d' % i for i in range(64)} | {'api_rejected', 'original_api'})
        self.assertEqual({name for name, va in s.items() if labels[0] <= va < labels[1]},
                         {'mark2_discovery_label', 'displaced_label'})
        self.assertEqual(detail['custom-shutter-sound']['store_census'],
                         dict(window=[hex(CAVE), hex(CAVE_END)], whitelist=0,
                              sections={'.text.hooks': [hex(hooks[0]), hex(hooks[1])],
                                        '.text.labels': [hex(labels[0]), hex(labels[1])]}))
        # The census result reaches the caller: a refused store stops the build.
        with mock.patch.object(patcher, 'assert_no_cave_store_targets',
                               side_effect=ValueError('Store census: test')):
            with self.assertRaisesRegex(ValueError, 'Store census: test'):
                patcher.build_main(self.eg, bytearray(self.zero_slot), self.symbols, Image(self.eg), {})

    def test_loader_floor_covers_the_tables(self):
        from z8patch.shared import loader
        _, img, _ = self.build()
        # The last table ends at 0x40988C69. The floor of the group lies above it.
        self.assertEqual(loader(img, ['custom-shutter-sound'])['end'], '0x40990000')


if __name__ == '__main__':
    unittest.main(verbosity=2)
