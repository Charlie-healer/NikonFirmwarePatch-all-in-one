#!/usr/bin/env python3
"""Differential proof of the spaf-menu toggle flow against the tail and arena oracles.

The checkbox toggle flow is the fourth native unit of the SP AF port.  In the
composed v36-lite image it is spread over three places: the toggle island at
0x40F4143C..0x40F414F0 (45 instructions, in z8spaf/data/oracle/tail-region.bin
mapped at 0x40F41028), the save stub at arena+0x3E0 = 0x401E43E0 (29
instructions, in z8spaf/data/oracle/arena-v35.bin mapped at 0x401E4000), and
the effective-type refresh island at 0x40F41210..0x40F4123C (11 instructions,
in the tail region), with the 4 B return point b 0x40F41210 at 0x40F414F0 and
the five-qword literal pool (mask base 0xA03D49D04 plus the four bit/compare
table pointers) at 0x40F414F8..0x40F41520.  The toggle also calls the row fill
at 0x40F41394 (42 instructions, in the tail region); the fill stays a local
symbol of the unit until Task 7 translates the page machinery that shares it.

The original control flow (the disassembly conclusions, full listings in
z8spaf/src/menu.S): the toggle saves x19..x23 and x30 in a 0x30 frame, gates
on x0 and [x0] (nulls skip straight to the epilogue), reads the row index as
the halfwords [x19+0x32] + [x19+0x58], gates the page kind word [x19+2] on
0x1AB (photo, index below 10) or 0x1B1 (video, index below 7), checks the row
record word [[x19+0x50]+0x10 + index*44 + 0x18] against the compare table,
EOR-flips the mask word (photo at 0xA03D49D08, video at +0xC) with the bit
from the bits table, calls the fill (which rewrites the ten or seven checkbox
words at 0xA032F9C04 from the new mask and calls the row build 0x40511CE8
with (row context, 0x25, count, compare table) through blr x16), then tail
branches into the arena save stub.  The stub refreshes the row
(0x4050A5F8(row id, new state)), picks the carrier id 0x02001D76 (photo mask
word) or 0x0200054B, runs the settings transaction (acquire 0x41014524,
record 0x4101438C, push 0x41014200) with the new mask word as the record
value, rebuilds x30 = 0x40F414E0 (the toggle epilogue), branches through the
return point into the refresh, and the refresh calls 0x40EC4E08 with (1, the
address of the constant 0x040021F6 on its own frame, 0) before its ret lands
on the epilogue.  The epilogue restores the caller's x19..x23 and x30, so the
final exit, sp and registers match a plain leaf call.

z8spaf/src/menu.S translates the three islands and the fill instruction for
instruction and closes the flow inside the unit: the fill call and the branch
into spaf_save stay internal, the rebuilt x30 targets the unit's own epilogue
label (adr, no absolute address), and the return point becomes the direct
internal branch to spaf_efftype_refresh.

Four test groups.  test_toggle_flips_bit runs the toggle matrix (photo and
video, on-to-off and off-to-on, row 0/3/6/9, a sub-index sum) in twin Labs
(the composed tail region and arena at their original VAs for the oracle, the
compiled unit bytes at the unit base for the rewrite) with identical
synthetic state, and pins the EOR flip as the first store.  test_chain_order
runs the full matrix plus every skip path (null x0, null row context, wrong
page kind, index over each table, record mismatch, a zero acquire handle) and
assert_same compares the whole runs.  test_save_transaction_sequence calls
the stub and spaf_save directly with the toggle's live register state (x20
index, x21 mask word, x22 bits table, x23 compare table) and a planted caller
frame page at 0x7E001000 (the Lab points sp at the first byte past its own
stack page, so the epilogue's pops read that page; the planted x30 word sends
the run back to the sentinel) and pins the call order: row refresh first,
then acquire, record, push, with the carrier id selected by the mask word
address.  test_efftype_refresh calls the refresh island and
spaf_efftype_refresh directly, entering 0x10 above the same planted page so
the frame word becomes a recorded store, and pins the single 0x40EC4E08
call with the arguments 1, the frame address of 0x040021F6, and 0, plus
the store of that constant at exactly that address.

The unit has no resources pin yet (Task 13 freezes the recipe), so the
compile goes through the maintainer primitive compiled.compile_unit directly,
the pre-pin path.  A placement test pins the contract the builder relies on:
the three global entries sit inside the SPECS window 0x401AA000..0x401B2000
(spaf-menu entries are not offset-pinned; Task 7 appends the page machinery
to the same file and Task 10 re-encodes the event pointer fields to the
toggle entry).

Needs unicorn and the aarch64 clang.  On a host without a system unicorn,
run through:
uv run --with unicorn python3 -B tests/test_spaf_diff_menu_toggle.py
"""
import shutil
import struct
import sys
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from z8spaf.diff import Lab, assert_same  # noqa: E402
from z8patch import compiled  # noqa: E402

TAIL = ROOT / 'z8spaf' / 'data' / 'oracle' / 'tail-region.bin'
TAIL_VA = 0x40F41028        # the composed tail region: 9,156 B to 0x40F433EC
ARENA = ROOT / 'z8spaf' / 'data' / 'oracle' / 'arena-v35.bin'
ARENA_VA = 0x401E4000        # the composed v35 arena: 7,600 B to 0x401E5DB0
TOGGLE_VA = 0x40F4143C      # the oracle toggle island: 180 B to 0x40F414F0
SAVE_VA = 0x401E43E0        # the oracle save stub: arena+0x3E0, 116 B
REFRESH_VA = 0x40F41210     # the oracle refresh island: 44 B to 0x40F4123C
UNIT_BASE = 0x401AA000      # SPECS asm_base: where the compiled unit sits
UNIT_LIMIT = 0x401B2000     # SPECS limit: the unit's reserved window

# The stock functions both Labs mock (the fill's row build, the save stub's
# row refresh and settings transaction, the refresh's effective-type call).
ROW_BUILD_VA = 0x40511CE8
ROW_REFRESH_VA = 0x4050A5F8
ACQUIRE_VA = 0x41014524
RECORD_VA = 0x4101438C
PUSH_VA = 0x41014200
EFFTYPE_CALL_VA = 0x40EC4E08

# The mask record the flow flips and persists: the marker word (mapped with
# the gate's magic so the record looks seeded), the photo mask at +4, the
# video mask at +8.
MASK_BASE = 0xA03D49D04
MASK_PAGE = MASK_BASE & -0x1000      # 0xA03D49000
MASK_OFF = MASK_BASE - MASK_PAGE     # 0xD04
MAGIC = 0x3146415A          # the seeded marker (the upstream template magic)
PHOTO_VA = MASK_BASE + 4
VIDEO_VA = MASK_BASE + 8

# The checkbox array the fill rewrites from the mask (0xA032F9C04, the
# 0xA032F9B70 record plus 0x94 from the fill's movz/movk/add chain).
CHECKBOX_VA = 0xA032F9C04
CHECKBOX_PAGE = CHECKBOX_VA & -0x1000

# The bit/compare tables in span 27: photo compare 0x4327A500 (10 words, up
# to the bits table), photo bits 0x4327A528, video compare 0x4327A910 (7
# words), video bits 0x4327A92C.  Synthetic values: single-bit rows make the
# EOR flip and the checkbox derivation unambiguous.
TABLES_PAGE = 0x4327A000
PHOTO_CMP_VA = 0x4327A500
PHOTO_BITS_VA = 0x4327A528
VIDEO_CMP_VA = 0x4327A910
VIDEO_BITS_VA = 0x4327A92C
PHOTO_BITS = [1 << i for i in range(10)]
PHOTO_CMP = [0x3250 + i for i in range(10)]
VIDEO_BITS = [1 << (16 + i) for i in range(7)]
VIDEO_CMP = [0x3260 + i for i in range(7)]
PHOTO_COUNT, VIDEO_COUNT = 10, 7

PHOTO_KIND = 0x1AB
VIDEO_KIND = 0x1B1
PHOTO_CARRIER = 0x02001D76
VIDEO_CARRIER = 0x0200054B
FILL_MSG_ID = 0x25          # the fill's row build argument 1
CARRIER_PROBE = 0xA03D49D08  # the photo mask word address the stub compares

# The row context: x0 points at a word holding the row context pointer; the
# context carries the page kind at +2, the row id at +0x32, the sub index at
# +0x58, and at +0x50 a block whose +0x10 word is the row table base (44 B
# records, the checked word at +0x18).  Photo and video contexts point at
# separate blocks.
X0_PAGE = 0x50000000
ROWCTX_VA = 0x50001000
PHOTO_ROWSRC = 0x50002000
VIDEO_ROWSRC = 0x50004000
ROW_SIZE = 44

# The Lab's fixed geometry (z8spaf.diff): every call starts with sp at the
# first byte past the Lab's own stack page and x30 at the sentinel; writes to
# the Lab stack page are not stores.  The refresh's frame sits 0x20 below the
# sp it enters with, and its third argument is sp+0x10.  Called from the
# toggle the frame chain is 0x30 (toggle frame) plus 0x20 (refresh); called
# directly it is 0x20 alone.  The planted caller frame page for the direct
# save call sits at 0x7E001000, the page one above the Lab stack page, so the
# toggle epilogue's pops read the planted x30 word at [sp+0x28].
STACK_TOP = 0x7E001000
SENTINEL_VA = 0x7E100000
CALLER_FRAME_VA = 0x7E001000
CHAIN_EFFTYPE_ARG = STACK_TOP - 0x30 - 0x20 + 0x10
DIRECT_EFFTYPE_ARG = STACK_TOP - 0x20 + 0x10
# The direct refresh call enters 0x10 above the same planted page, so after
# its 0x20 push the argument word [sp+0x10] lands on the first word of that
# page (STACK_TOP) and becomes a recorded store, while the x29/x30 spills
# stay 0x20..0x18 below it, inside the Lab stack page.
REFRESH_FRAME_WORD_VA = STACK_TOP

# Mock return values: the acquire handle (zero skips the record and push),
# and the effective-type return that ends as the final x0.
HANDLE = 0xAAAA0001
EFFTYPE_RET = 0x5EED0001

# Canary registers no taken path leaves alone: x1 survives every skip
# path (the taken paths overwrite it with the carrier and the frame
# address), and x2 survives the skip paths too (the fill's row-count
# argument overwrites it on the taken path).
X1_CANARY = 0x11112222
X2_CANARY = 0x22224444


def _sc(kind, row, sub=0, photo=0x5F0, video=0x6F0, handle=HANDLE,
        bad_record=False, null_rowctx=False, x0=X0_PAGE):
    """One chain scenario: the register inputs plus the memory words."""
    return dict(kind=kind, row=row, sub=sub, photo=photo, video=video,
                handle=handle, bad_record=bad_record,
                null_rowctx=null_rowctx, x0=x0)


def chain_taken(sc):
    """Does the scenario pass every gate and reach the fill and the stub?

    A transcription of the 0x40F4143C gates: null x0, null row context, a
    page kind other than 0x1AB/0x1B1, an index at or above the table, and a
    row record word that differs from the compare word all skip to the
    epilogue.
    """
    if sc['x0'] == 0 or sc['null_rowctx']:
        return False
    if sc['kind'] not in (PHOTO_KIND, VIDEO_KIND):
        return False
    index = sc['row'] + sc['sub']
    if sc['kind'] == PHOTO_KIND and index >= PHOTO_COUNT:
        return False
    if sc['kind'] == VIDEO_KIND and index >= VIDEO_COUNT:
        return False
    if sc['bad_record']:
        return False
    return True


def _tables(sc):
    """The effective (count, bits, compare values, compare VA) of a scenario."""
    if sc['kind'] == PHOTO_KIND:
        return PHOTO_COUNT, PHOTO_BITS, PHOTO_CMP, PHOTO_CMP_VA
    return VIDEO_COUNT, VIDEO_BITS, VIDEO_CMP, VIDEO_CMP_VA


def _new_mask(sc):
    """The mask word after the toggle's EOR flip."""
    count, bits, _, _ = _tables(sc)
    old = sc['photo'] if sc['kind'] == PHOTO_KIND else sc['video']
    return old ^ bits[sc['row'] + sc['sub']]


# The toggle matrix: both kinds, both flip directions, rows at the table
# edges, and a sub-index sum.
FLIP_SCENARIOS = [
    ('photo_row3_off_to_on', _sc(PHOTO_KIND, 3, photo=0x10)),
    ('photo_row3_on_to_off', _sc(PHOTO_KIND, 3, photo=0x18)),
    ('photo_row0_first', _sc(PHOTO_KIND, 0, photo=0)),
    ('photo_row9_last', _sc(PHOTO_KIND, 9, photo=0x7FF)),
    ('photo_sub5_row1_sum6', _sc(PHOTO_KIND, 1, sub=5, photo=0x40)),
    ('video_row2_off_to_on', _sc(VIDEO_KIND, 2, video=0x30000)),
    ('video_row6_on_to_off', _sc(VIDEO_KIND, 6, video=0x7F0000)),
]

# The chain matrix: the toggle matrix plus the transaction and every skip
# path (null x0, null row context, an unknown page kind, an index at or
# above each table bound, and a record mismatch).
CHAIN_SCENARIOS = FLIP_SCENARIOS + [
    ('photo_acquire_zero', _sc(PHOTO_KIND, 3, photo=0x10, handle=0)),
    ('video_acquire_zero', _sc(VIDEO_KIND, 2, video=0x30000, handle=0)),
    ('skip_null_x0', _sc(PHOTO_KIND, 3, x0=0)),
    ('skip_null_row_context', _sc(PHOTO_KIND, 3, null_rowctx=True)),
    ('skip_unknown_kind', _sc(0x199, 3, sub=2)),
    ('skip_photo_index_10', _sc(PHOTO_KIND, 10)),
    ('skip_video_index_7', _sc(VIDEO_KIND, 7)),
    ('skip_record_mismatch', _sc(PHOTO_KIND, 3, bad_record=True)),
]

# The direct save scenarios: the stub with the toggle's live register state.
# The mask words are the post-flip values the stub would read.
SAVE_SCENARIOS = [
    ('photo_state_on', _sc(PHOTO_KIND, 3, photo=0x18)),
    ('photo_state_off', _sc(PHOTO_KIND, 3, photo=0x10)),
    ('video_state_on', _sc(VIDEO_KIND, 2, video=0x70000)),
    ('acquire_zero_skips_record', _sc(PHOTO_KIND, 3, photo=0x18, handle=0)),
]


def _clang():
    """Locate the maintainer clang for the aarch64 unit build, or None."""
    found = shutil.which('clang')
    if found:
        return found
    # The pinned LLVM sits above the worktree: walk up from this checkout
    # (worktree, main checkout or release clone) until tools/llvm-19.1.7.
    for parent in ROOT.parents:
        local = parent / 'tools' / 'llvm-19.1.7' / 'bin' / 'clang'
        if local.is_file():
            return str(local)
    return None


CLANG = _clang()


@unittest.skipIf(CLANG is None, 'no clang for the aarch64 unit build')
class SpafMenuToggleDiffTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        # Pre-pin path: no resources/compiled.json entry exists for the
        # unit until Task 13, so compile straight from the SPECS source.
        code, observed = compiled.compile_unit('spaf-menu', CLANG)
        cls.code = bytes(code)
        cls.toggle = int(observed['symbols']['spaf_toggle']['va'], 16)
        cls.save = int(observed['symbols']['spaf_save']['va'], 16)
        cls.efftype = int(observed['symbols']['spaf_efftype_refresh']['va'],
                          16)

    def map_state(self, lab, sc):
        """Map the scenario state pages into one Lab.

        The tables page carries the four synthetic tables, the mask page the
        marker and the scenario masks, the checkbox page starts zeroed for
        the fill to rewrite, the x0 page and the row context page carry the
        register inputs, and the two row-source pages carry the row records
        (the checked word at record+0x18, the compare value by default).
        """
        tables = bytearray(0x1000)
        for va, values in ((PHOTO_CMP_VA, PHOTO_CMP),
                           (PHOTO_BITS_VA, PHOTO_BITS),
                           (VIDEO_CMP_VA, VIDEO_CMP),
                           (VIDEO_BITS_VA, VIDEO_BITS)):
            for i, value in enumerate(values):
                struct.pack_into('<I', tables, va - TABLES_PAGE + 4 * i, value)
        lab.map(TABLES_PAGE, bytes(tables))
        mask = bytearray(0x1000)
        struct.pack_into('<I', mask, MASK_OFF, MAGIC)
        struct.pack_into('<I', mask, MASK_OFF + 4, sc['photo'])
        struct.pack_into('<I', mask, MASK_OFF + 8, sc['video'])
        lab.map(MASK_PAGE, bytes(mask))
        lab.map(CHECKBOX_PAGE, bytes(0x1000))
        x0page = bytearray(0x1000)
        if not sc['null_rowctx']:
            struct.pack_into('<Q', x0page, 0, ROWCTX_VA)
        lab.map(X0_PAGE, bytes(x0page))
        rowctx = bytearray(0x1000)
        if not sc['null_rowctx']:
            src = (PHOTO_ROWSRC if sc['kind'] == PHOTO_KIND
                   else VIDEO_ROWSRC)
            struct.pack_into('<H', rowctx, 0x02, sc['kind'])
            struct.pack_into('<H', rowctx, 0x32, sc['row'])
            struct.pack_into('<H', rowctx, 0x58, sc['sub'])
            struct.pack_into('<Q', rowctx, 0x50, src)
        lab.map(ROWCTX_VA, bytes(rowctx))
        for base, compare, is_kind in ((PHOTO_ROWSRC, PHOTO_CMP,
                                        sc['kind'] == PHOTO_KIND),
                                       (VIDEO_ROWSRC, VIDEO_CMP,
                                        sc['kind'] == VIDEO_KIND)):
            rows = bytearray(0x1000)
            struct.pack_into('<Q', rows, 0x10, base + 0x100)
            for i, value in enumerate(compare):
                word = value
                if is_kind and sc['bad_record'] and i == sc['row'] + sc['sub']:
                    word = value ^ 0x55
                struct.pack_into('<I', rows, 0x100 + ROW_SIZE * i + 0x18, word)
            lab.map(base, bytes(rows))

    def mount_mocks(self, lab, sc):
        """Stand in for the six stock functions the flow calls."""
        for va, name, ret in ((ROW_BUILD_VA, 'row_build', 0),
                              (ROW_REFRESH_VA, 'row_refresh', 0),
                              (ACQUIRE_VA, 'acquire', sc['handle']),
                              (RECORD_VA, 'record', 0),
                              (PUSH_VA, 'push', 0),
                              (EFFTYPE_CALL_VA, 'efftype', EFFTYPE_RET)):
            lab.mock(va, name, ret)

    def make_lab(self, sc, native):
        """One Lab with its code and the scenario state mounted."""
        lab = Lab()
        if native:
            lab.map(UNIT_BASE, self.code)
        else:
            lab.map(TAIL_VA, TAIL.read_bytes())
            lab.map(ARENA_VA, ARENA.read_bytes())
        self.map_state(lab, sc)
        self.mount_mocks(lab, sc)
        return lab

    def call_regs(self, sc):
        """The register set every run starts from."""
        return dict(x0=sc['x0'], x1=X1_CANARY, x2=X2_CANARY)

    def run_pair(self, sc):
        """Run the oracle toggle and the native entry with identical inputs."""
        oracle = self.make_lab(sc, native=False)
        native = self.make_lab(sc, native=True)
        regs = self.call_regs(sc)
        return (oracle.call(TOGGLE_VA, **regs),
                native.call(self.toggle, **regs))

    def expected_calls(self, sc):
        """The full-chain mock sequence the flow produces."""
        if not chain_taken(sc):
            return []
        count, bits, compare, cmp_va = _tables(sc)
        index = sc['row'] + sc['sub']
        new = _new_mask(sc)
        carrier = (PHOTO_CARRIER if sc['kind'] == PHOTO_KIND
                   else VIDEO_CARRIER)
        state = 1 if new & bits[index] else 0
        calls = [
            ('row_build', [ROWCTX_VA, FILL_MSG_ID, count, cmp_va,
                           0, 0, 0, 0]),
            # x2 keeps the fill's row count at the next two calls: the
            # fill passes the count to the row build in w2 and its epilogue
            # never restores the caller-saved x2.
            ('row_refresh', [compare[index], state, count, cmp_va,
                             0, 0, 0, 0]),
            ('acquire', [0, carrier, count, cmp_va, 0, 0, 0, 0]),
        ]
        if sc['handle']:
            calls.append(('record', [sc['handle'], carrier, new, cmp_va,
                                     0, 0, 0, 0]))
            calls.append(('push', [sc['handle'], carrier, new, cmp_va,
                                   0, 0, 0, 0]))
        calls.append(('efftype', [1, CHAIN_EFFTYPE_ARG, 0, cmp_va,
                                  0, 0, 0, 0]))
        return calls

    def expected_stores(self, sc):
        """The data stores the flow produces: the flip, then the checkboxes."""
        if not chain_taken(sc):
            return []
        count, bits, _, _ = _tables(sc)
        new = _new_mask(sc)
        target = PHOTO_VA if sc['kind'] == PHOTO_KIND else VIDEO_VA
        stores = [(target, 4, new)]
        for i in range(count):
            stores.append((CHECKBOX_VA + 4 * i, 4,
                           1 if new & bits[i] else 0))
        return stores

    def assert_chain_contract(self, result, sc):
        """The taken-path contract: the calls, the stores, the final state."""
        self.assertEqual(result.calls, self.expected_calls(sc))
        self.assertEqual(result.stores, self.expected_stores(sc))
        self.assertEqual(result.exit, 'return')
        self.assertEqual(result.regs['x30'], SENTINEL_VA)
        self.assertEqual(result.regs['sp'], STACK_TOP)
        self.assertEqual(result.regs['x0'], EFFTYPE_RET)
        self.assertEqual(result.regs['x1'], CHAIN_EFFTYPE_ARG)
        self.assertEqual(result.regs['x2'], 0)
        self.assertEqual(result.regs['x3'], _tables(sc)[3])
        self.assertEqual(result.regs['x8'], 0x040021F6)
        self.assertEqual(result.regs['x9'], CARRIER_PROBE)
        self.assertEqual(result.regs['x10'], _new_mask(sc))
        self.assertEqual(result.regs['x16'], ROW_BUILD_VA)

    def assert_skip_contract(self, result, sc):
        """The skip-path contract: nothing called, nothing stored, x30 back."""
        self.assertEqual(result.calls, [])
        self.assertEqual(result.stores, [])
        self.assertEqual(result.exit, 'return')
        self.assertEqual(result.regs['x30'], SENTINEL_VA)
        self.assertEqual(result.regs['sp'], STACK_TOP)
        self.assertEqual(result.regs['x1'], X1_CANARY)
        self.assertEqual(result.regs['x2'], X2_CANARY)

    def test_unit_entries_fit_the_window(self):
        # Task 10 re-encodes the event pointer fields to the toggle entry and
        # Task 13 freezes the recipe, so all three global entries must sit
        # inside the SPECS window at distinct 4-byte-aligned addresses
        # (spaf-menu entries are not offset-pinned; the fill stays local
        # until Task 7).
        self.assertLessEqual(UNIT_BASE + len(self.code), UNIT_LIMIT)
        seen = set()
        for name, va in (('spaf_toggle', self.toggle),
                         ('spaf_save', self.save),
                         ('spaf_efftype_refresh', self.efftype)):
            self.assertEqual(va % 4, 0,
                             '%s entry is not branch-aligned' % name)
            self.assertGreaterEqual(va, UNIT_BASE)
            self.assertLess(va, UNIT_BASE + len(self.code))
            self.assertNotIn(va, seen)
            seen.add(va)

    def test_toggle_flips_bit(self):
        # The row-index-to-bit-table mapping and the EOR flip: the first
        # store of every taken run is the mask word XOR the row's bit, at
        # +4 for the photo kind and +8 for the video kind.
        for name, sc in FLIP_SCENARIOS:
            with self.subTest(name):
                oracle, native = self.run_pair(sc)
                _, bits, _, _ = _tables(sc)
                index = sc['row'] + sc['sub']
                old = sc['photo'] if sc['kind'] == PHOTO_KIND else sc['video']
                target = PHOTO_VA if sc['kind'] == PHOTO_KIND else VIDEO_VA
                for result in (oracle, native):
                    self.assertEqual(result.exit, 'return')
                    self.assertEqual(result.stores[0],
                                     (target, 4, old ^ bits[index]))
                    # The flipped word survives in x10 (the save stub's read)
                    # and the checkbox derivation follows the new mask.
                    self.assertEqual(result.regs['x10'], old ^ bits[index])
                assert_same(oracle, native)

    def test_chain_order(self):
        # The flow-level differential: starting from the toggle entry, the
        # whole run -- call order (row build, row refresh, acquire, record,
        # push, effective type), stores (the flip then the checkbox words),
        # final registers, x30 and sp -- equals the composed oracle flow
        # across the toggle matrix, the transaction variants and every skip
        # path.
        for name, sc in CHAIN_SCENARIOS:
            with self.subTest(name):
                oracle, native = self.run_pair(sc)
                check = (self.assert_chain_contract if chain_taken(sc)
                         else self.assert_skip_contract)
                for result in (oracle, native):
                    check(result, sc)
                assert_same(oracle, native)

    def direct_save_pair(self, sc):
        """Run the oracle save stub and spaf_save with the toggle's state.

        The registers are the live state the toggle hands the stub: x20 the
        row index, x21 the flipped mask word address, x22 the bits table,
        x23 the compare table.  The planted caller frame page at 0x7E001000
        (the page one above the Lab stack page) carries the toggle frame the
        epilogue pops, with the x30 word set to the sentinel, so both runs
        end as clean returns instead of faulting on an absent frame.
        """
        labs = []
        for native in (False, True):
            lab = Lab()
            if native:
                lab.map(UNIT_BASE, self.code)
            else:
                lab.map(TAIL_VA, TAIL.read_bytes())
                lab.map(ARENA_VA, ARENA.read_bytes())
            tables = bytearray(0x1000)
            for va, values in ((PHOTO_CMP_VA, PHOTO_CMP),
                               (PHOTO_BITS_VA, PHOTO_BITS),
                               (VIDEO_CMP_VA, VIDEO_CMP),
                               (VIDEO_BITS_VA, VIDEO_BITS)):
                for i, value in enumerate(values):
                    struct.pack_into('<I', tables, va - TABLES_PAGE + 4 * i,
                                     value)
            lab.map(TABLES_PAGE, bytes(tables))
            mask = bytearray(0x1000)
            struct.pack_into('<I', mask, MASK_OFF + 4, sc['photo'])
            struct.pack_into('<I', mask, MASK_OFF + 8, sc['video'])
            lab.map(MASK_PAGE, bytes(mask))
            self.mount_mocks(lab, sc)
            frame = bytearray(0x1000)
            struct.pack_into('<Q', frame, 0x28, SENTINEL_VA)
            lab.map(CALLER_FRAME_VA, bytes(frame))
            labs.append(lab)
        photo = sc['kind'] == PHOTO_KIND
        regs = dict(x20=sc['row'] + sc['sub'],
                    x21=PHOTO_VA if photo else VIDEO_VA,
                    x22=PHOTO_BITS_VA if photo else VIDEO_BITS_VA,
                    x23=PHOTO_CMP_VA if photo else VIDEO_CMP_VA,
                    x1=X1_CANARY, x2=X2_CANARY,
                    x3=PHOTO_CMP_VA if photo else VIDEO_CMP_VA)
        return (labs[0].call(SAVE_VA, **regs),
                labs[1].call(self.save, **regs))

    def test_save_transaction_sequence(self):
        # The stub's own contract, called directly: the row refresh comes
        # first (row id from the compare table, the new state from the mask
        # word AND the row's bit), then acquire with the carrier id chosen
        # by the mask word address (0xA03D49D08 means photo), then record
        # and push with the handle, the carrier and the new mask word, and
        # finally the effective-type call after the rebuilt x30 lands the
        # run back on the toggle epilogue and the planted caller frame.
        for name, sc in SAVE_SCENARIOS:
            with self.subTest(name):
                oracle, native = self.direct_save_pair(sc)
                count, bits, compare, cmp_va = _tables(sc)
                index = sc['row'] + sc['sub']
                mask_word = (sc['photo'] if sc['kind'] == PHOTO_KIND
                             else sc['video'])
                carrier = (PHOTO_CARRIER if sc['kind'] == PHOTO_KIND
                           else VIDEO_CARRIER)
                state = 1 if mask_word & bits[index] else 0
                expected = [
                    ('row_refresh', [compare[index], state, X2_CANARY,
                                     cmp_va, 0, 0, 0, 0]),
                    ('acquire', [0, carrier, X2_CANARY, cmp_va, 0, 0, 0, 0]),
                ]
                if sc['handle']:
                    expected.append(('record', [sc['handle'], carrier,
                                                mask_word, cmp_va,
                                                0, 0, 0, 0]))
                    expected.append(('push', [sc['handle'], carrier,
                                              mask_word, cmp_va,
                                              0, 0, 0, 0]))
                expected.append(('efftype', [1, DIRECT_EFFTYPE_ARG, 0,
                                             cmp_va, 0, 0, 0, 0]))
                for result in (oracle, native):
                    self.assertEqual(result.calls, expected)
                    self.assertEqual(result.stores, [])
                    self.assertEqual(result.exit, 'return')
                    self.assertEqual(result.regs['x30'], SENTINEL_VA)
                    self.assertEqual(result.regs['sp'], STACK_TOP + 0x30)
                    self.assertEqual(result.regs['x0'], EFFTYPE_RET)
                    self.assertEqual(result.regs['x1'], DIRECT_EFFTYPE_ARG)
                    self.assertEqual(result.regs['x2'], 0)
                    self.assertEqual(result.regs['x9'], CARRIER_PROBE)
                    self.assertEqual(result.regs['x10'], mask_word)
                assert_same(oracle, native)

    def direct_refresh_pair(self):
        """Run the oracle refresh island and spaf_efftype_refresh directly.

        The call enters with sp 0x10 above the page at 0x7E001000 (the page
        one above the Lab stack page, the same page direct_save_pair plants
        its caller frame in, here mapped zeroed): the refresh's 0x20 push
        puts its x29/x30 spills inside the Lab stack page, so they stay out
        of the stores, while the argument word at [sp+0x10] lands on the
        first word of the mapped page and is recorded.  That makes the run
        prove the address passed in x1 carries the constant 0x040021F6, not
        just any address.
        """
        labs = []
        for native in (False, True):
            lab = Lab()
            if native:
                lab.map(UNIT_BASE, self.code)
            else:
                lab.map(TAIL_VA, TAIL.read_bytes())
            lab.mock(EFFTYPE_CALL_VA, 'efftype', EFFTYPE_RET)
            lab.map(CALLER_FRAME_VA, bytes(0x1000))
            labs.append(lab)
        regs = dict(sp=STACK_TOP + 0x10, x1=X1_CANARY, x2=X2_CANARY)
        return (labs[0].call(REFRESH_VA, **regs),
                labs[1].call(self.efftype, **regs))

    def test_efftype_refresh(self):
        # The refresh's own contract, called directly: exactly one
        # 0x40EC4E08 call with the arguments 1, the frame address that holds
        # the constant 0x040021F6, and 0; the constant rides in x8, the
        # caller's x30 comes back, and the frame word itself is a recorded
        # store.  x1 is the frame slot address and the slot carries
        # 0x040021F6: the one recorded store is that word at exactly that
        # address, so a wrong offset, a dropped store or a wrong constant
        # all fail here.
        oracle, native = self.direct_refresh_pair()
        for result in (oracle, native):
            self.assertEqual(result.calls,
                             [('efftype', [1, REFRESH_FRAME_WORD_VA, 0,
                                           0, 0, 0, 0, 0])])
            self.assertEqual(result.stores,
                             [(REFRESH_FRAME_WORD_VA, 4, 0x040021F6)])
            self.assertEqual(result.exit, 'return')
            self.assertEqual(result.regs['x30'], SENTINEL_VA)
            self.assertEqual(result.regs['sp'], STACK_TOP + 0x10)
            self.assertEqual(result.regs['x0'], EFFTYPE_RET)
            self.assertEqual(result.regs['x1'], REFRESH_FRAME_WORD_VA)
            self.assertEqual(result.regs['x2'], 0)
            self.assertEqual(result.regs['x8'], 0x040021F6)
        assert_same(oracle, native)


if __name__ == '__main__':
    unittest.main(verbosity=2)
