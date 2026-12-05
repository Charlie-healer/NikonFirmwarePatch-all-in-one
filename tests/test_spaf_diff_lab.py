#!/usr/bin/env python3
"""Pin the unicorn differential lab of the native SP AF port.

z8spaf/diff.py is the harness the later compose tasks run their differential
proofs through: a Lab maps the oracle bytes (and the native compose under
test) at their firmware addresses, mocks the stock helpers the code calls,
and calls an entry with a register set.  The RunResult records the exit, the
final registers, the mock calls and the observed stores, and assert_same
compares two runs field by field.  The interface these tests pin is the
contract Tasks 3 to 9 consume, so its names and shapes stay frozen.

The run under test is the original dual-box stub of the pinned v36-lite
arena oracle: arena+0x1D50 (VA 0x401E5D50) gates on w8 0x11/0x13 and the
descriptor word [x23+0x48], then stores [x23+0xA0] and [x23+0xA4] to the
dual-box command/data registers at 0xA03227884/0xA0322788C and branches
back to stock 0x403852C8.  The test maps the arena, a synthetic descriptor
page and the box register page, calls the stub with w8=0x13, and expects
the branch exit with the stock target plus the two mailbox stores; any w8
other than 0x11/0x13 would skip the box path, and every path ends at the
same stock branch.

test_assert_same_identical calls the same Lab twice with the same input
(registers reset per call, memory carries over between calls) and expects
equal RunResults.  test_assert_same_doctored tampers with one compared
field at a time -- exit, branch target, one register, the calls, the
stores -- and expects the comparison assertion to fire for each.
test_assert_same_missing_register_key removes a register key from BOTH
runs: the comparison must demand the key's presence instead of
comparing two missing values as equal.  test_call_clears_flags_between_runs
pins the NZCV reset: a run that ends on a compare leaves Z set, and the
next call's leading conditional branch must not inherit it.
test_map_collision_leaves_no_partial_region pins the whole-region map
check: a mid-way collision fails the map with no page left behind.
The remaining tests pin the mock path the later differential
comparisons rely on: a
hand-assembled caller BLs a mocked helper, the mock records its name with
the x0..x7 arguments and returns its value in x0, and the caller returns
to the sentinel.  That caller's only memory write spills x30 onto the Lab
stack, so the test also expects an empty stores list: stack writes are
build details, not writes into a mapped data region.  The last test BLs
two mocks placed four bytes apart and expects each mock to record exactly
its own call with the caller's arguments.  It pins the mock hook range:
unicorn bounds a hook with a closed address interval, so a range ending
one byte past the `ret` word would fire the first mock on the second
mock's entry word and rewrite x0 under it.

Needs unicorn (requirements-test.txt pins unicorn==2.1.4).  On a host
without a system unicorn, run through:
uv run --with unicorn python3 -B tests/test_spaf_diff_lab.py
"""
import struct
import sys
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from z8spaf.diff import Lab, RunResult, assert_same  # noqa: E402

ARENA = ROOT / 'z8spaf' / 'data' / 'oracle' / 'arena-v35.bin'
ARENA_VA = 0x401E4000
DUALBOX_VA = 0x401E5D50       # arena + 0x1D50
STOCK_RETURN_VA = 0x403852C8  # the stub's final branch back into stock code

# Synthetic AF descriptor: the three words the stub reads.
DESC_VA = 0x50000000
DESC_ACTIVE_OFF = 0x48    # [x23+0x48]: 1 takes the single-point box path
DESC_BOX_CMD_OFF = 0xA0   # [x23+0xA0]: word stored to the box command register
DESC_BOX_DATA_OFF = 0xA4  # [x23+0xA4]: word stored to the box data register
DESC_ACTIVE = 1
DESC_BOX_CMD = 0x11223344
DESC_BOX_DATA = 0x55667788

# Dual-box command/data registers the stub writes (its own movk sequence).
BOX_PAGE_VA = 0xA03227000
BOX_CMD_VA = 0xA03227884
BOX_DATA_VA = 0xA0322788C

# Hand-assembled caller words for the mock tests: str x30,[sp,#-0x10]!;
# mov x0,#7; mov x1,#8; bl HELPER; ldr x30,[sp],#0x10; ret.  The spill
# keeps each BL from clobbering the outer return address, and ARM64 fixed
# 4-byte words keep the encodings exact.
CALLER_VA = 0x401E8000
HELPER_VA = 0x40390000
STR_X30 = 0xF81F0FFE
MOV_X0_7 = 0xD28000E0
MOV_X1_8 = 0xD2800101
MOV_X0_9 = 0xD2800120
LDR_X30 = 0xF84107FE
RET_WORD = 0xD65F03C0


def bl(src, dst):
    """Encode a BL word for the ARM64 branch from src to dst."""
    return 0x94000000 | (((dst - src) // 4) & 0x3FFFFFF)


def b_word(src, dst):
    """Encode a B word for the ARM64 branch from src to dst."""
    return 0x14000000 | (((dst - src) // 4) & 0x3FFFFFF)


# The flags caller: b.eq +8 / ret / b unmapped.  Z clear falls through
# to the ret and the run returns to the sentinel; Z set takes the
# branch out to unmapped memory and the run classifies as 'branch'.
B_EQ_AHEAD = 0x54000040
UNMAPPED_VA = 0x40F40000


class SpafDiffLabTests(unittest.TestCase):

    def lab_with_original_stub(self):
        """Build a Lab with the arena, a descriptor page and the box page."""
        lab = Lab()
        lab.map(ARENA_VA, ARENA.read_bytes())
        descriptor = bytearray(0x1000)
        struct.pack_into('<I', descriptor, DESC_ACTIVE_OFF, DESC_ACTIVE)
        struct.pack_into('<I', descriptor, DESC_BOX_CMD_OFF, DESC_BOX_CMD)
        struct.pack_into('<I', descriptor, DESC_BOX_DATA_OFF, DESC_BOX_DATA)
        lab.map(DESC_VA, bytes(descriptor))
        lab.map(BOX_PAGE_VA, b'\x00' * 0x1000)
        return lab

    def test_lab_runs_original_dualbox(self):
        lab = self.lab_with_original_stub()
        result = lab.call(DUALBOX_VA, w8=0x13, x23=DESC_VA)
        self.assertIsInstance(result, RunResult)
        self.assertEqual(result.exit, 'branch')
        self.assertEqual(result.branch_target, STOCK_RETURN_VA)
        self.assertIn((BOX_CMD_VA, 4, DESC_BOX_CMD), result.stores)
        self.assertIn((BOX_DATA_VA, 4, DESC_BOX_DATA), result.stores)
        self.assertEqual(result.calls, [])

    def test_assert_same_identical(self):
        lab = self.lab_with_original_stub()
        first = lab.call(DUALBOX_VA, w8=0x13, x23=DESC_VA)
        second = lab.call(DUALBOX_VA, w8=0x13, x23=DESC_VA)
        assert_same(first, second)

    def test_assert_same_doctored(self):
        # One compared field tampered at a time: every field's mismatch
        # must raise, not only the register branch.  The doctored clone
        # starts from an identical second run, so exactly one field
        # differs in each subTest.
        lab = self.lab_with_original_stub()
        first = lab.call(DUALBOX_VA, w8=0x13, x23=DESC_VA)
        base = lab.call(DUALBOX_VA, w8=0x13, x23=DESC_VA)

        def doctored(**changes):
            clone = RunResult(dict(base.regs), base.exit, base.branch_target,
                              list(base.calls), list(base.stores))
            for name, value in changes.items():
                setattr(clone, name, value)
            return clone

        for name, clone in (
                ('exit', doctored(exit='fault')),
                ('branch target', doctored(branch_target=STOCK_RETURN_VA + 4)),
                ('register', doctored(regs=dict(base.regs,
                                                x8=base.regs['x8'] + 1))),
                ('calls', doctored(calls=[('helper', [0] * 8)])),
                ('stores', doctored(stores=[(BOX_CMD_VA, 4, 1)])),
        ):
            with self.subTest(field=name):
                with self.assertRaises(AssertionError):
                    assert_same(first, clone)

    def test_assert_same_missing_register_key_fails(self):
        # A compared register key missing from BOTH runs used to pass
        # silently through .get() (None equals None); the comparison
        # must demand the key's presence on both sides.
        lab = self.lab_with_original_stub()
        first = lab.call(DUALBOX_VA, w8=0x13, x23=DESC_VA)
        second = lab.call(DUALBOX_VA, w8=0x13, x23=DESC_VA)
        del first.regs['x8']
        del second.regs['x8']
        with self.assertRaises(AssertionError):
            assert_same(first, second)

    def test_call_clears_flags_between_runs(self):
        # The stub's closing `cmp w8, #0x13` leaves Z set when a run
        # ends; a later call must not inherit it.  The flags caller
        # decides its whole path on the entry Z: clear returns to the
        # sentinel, set branches out to unmapped memory.
        lab = self.lab_with_original_stub()
        caller = (struct.pack('<I', B_EQ_AHEAD)
                  + struct.pack('<I', RET_WORD)
                  + struct.pack('<I', b_word(CALLER_VA + 8, UNMAPPED_VA)))
        lab.map(CALLER_VA, caller)
        self.assertEqual(lab.call(CALLER_VA).exit, 'return')
        stub = lab.call(DUALBOX_VA, w8=0x13, x23=DESC_VA)
        self.assertEqual(stub.exit, 'branch')
        second = lab.call(CALLER_VA)
        self.assertEqual(second.exit, 'return',
                         'the second call inherited the stub run\'s Z flag')

    def test_map_collision_leaves_no_partial_region(self):
        # A region whose later page collides with mapped memory must
        # fail as a whole: no page of the failed region stays mapped,
        # so mapping the free part afterwards succeeds.
        lab = Lab()
        lab.map(DESC_VA, b'X' * 8)
        with self.assertRaises(ValueError):
            lab.map(DESC_VA - 0x1000, b'Y' * 0x1008)
        lab.map(DESC_VA - 0x1000, b'Z' * 8)

    def test_lab_mock_captures_call_and_returns(self):
        lab = Lab()
        caller = [STR_X30, MOV_X0_7, MOV_X1_8,
                  bl(CALLER_VA + 12, HELPER_VA), LDR_X30, RET_WORD]
        lab.map(CALLER_VA,
                b''.join(struct.pack('<I', word) for word in caller))
        lab.mock(HELPER_VA, 'helper', ret=0xBEEF)
        result = lab.call(CALLER_VA)
        self.assertEqual(result.exit, 'return')
        self.assertIsNone(result.branch_target)
        self.assertEqual(result.calls, [('helper', [7, 8, 0, 0, 0, 0, 0, 0])])
        self.assertEqual(result.regs['x0'], 0xBEEF)
        # The caller's only memory write spills x30 onto the Lab stack,
        # and stack writes are build details, so stores stays empty.
        self.assertEqual(result.stores, [])

    def test_lab_adjacent_mocks_record_their_own_calls(self):
        # unicorn bounds a hook with a closed [begin, end] address
        # interval, so a mock hook that ends at fn_va + 4 also fires on
        # an instruction at fn_va + 4, which is the neighboring mock's
        # entry word.  Each mock must record exactly its own call, and
        # the second call must see the caller's x0, not a value the
        # first mock's handler wrote into it.
        lab = Lab()
        caller = [STR_X30, MOV_X0_7, MOV_X1_8,
                  bl(CALLER_VA + 12, HELPER_VA),
                  MOV_X0_9,
                  bl(CALLER_VA + 20, HELPER_VA + 4),
                  LDR_X30, RET_WORD]
        lab.map(CALLER_VA,
                b''.join(struct.pack('<I', word) for word in caller))
        lab.mock(HELPER_VA, 'first', ret=0x11)
        lab.mock(HELPER_VA + 4, 'second', ret=0x22)
        result = lab.call(CALLER_VA)
        self.assertEqual(result.exit, 'return')
        self.assertIsNone(result.branch_target)
        self.assertEqual(result.calls,
                         [('first', [7, 8, 0, 0, 0, 0, 0, 0]),
                          ('second', [9, 8, 0, 0, 0, 0, 0, 0])])
        self.assertEqual(result.regs['x0'], 0x22)
        self.assertEqual(result.stores, [])


if __name__ == '__main__':
    unittest.main(verbosity=2)
