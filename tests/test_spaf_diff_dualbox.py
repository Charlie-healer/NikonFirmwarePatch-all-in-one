#!/usr/bin/env python3
"""Differential proof of the spaf-dualbox unit against the arena oracle stub.

The dual-box stub is the first native rewrite of the SP AF port.  The
original is the 96-byte island at arena+0x1D50 (VA 0x401E5D50) of the
pinned v36-lite arena oracle z8spaf/data/oracle/arena-v35.bin: it gates
the single-point box path on w8 0x11/0x13 plus the descriptor word
[x23+0x48], writes the two descriptor words [x23+0xA0] and [x23+0xA4]
to the box mailbox registers 0xA03227884 and 0xA0322788C, sets w8 to 6
for the stock combo-element handler, and branches back to stock
0x403852C8.  x0 and the rectangle fields never meet: the fields go to
the mailbox through w11, and x0 passes the stub untouched.
z8spaf/src/dualbox.S is the instruction-faithful rewrite placed at the
same VA; Task 10 will emit the entry branch 0x403852C4 -> 0x401E5D50.

The four scenarios cover both gate legs and both skip legs: single17
(w8=0x11, [x23+0x48]=1) and single19 (w8=0x13, same) take the box
path, non_single (w8=0x13, [x23+0x48]=0) fails the descriptor gate,
other_state (w8=6, [x23+0x48]=1) fails the w8 gate.  Each scenario runs
the oracle island and the compiled unit in twin Labs -- the full arena
mapped at 0x401E4000 for the oracle, the compiled unit bytes at the
unit base for the rewrite -- with an identical synthetic descriptor
page and mailbox page, then assert_same compares exit, branch target,
x0..x18, x30, sp, calls and stores field by field.  Canary registers
seed x0 (never loaded) and x9/x10/x11 (saved and restored), so the
pass-through proof is real: with only zero inputs a rewrite that
zeroed any of them would match the oracle's zeros.

The unit has no resources pin yet (Task 13 freezes the recipe), so the
compile goes through the maintainer primitive compiled.compile_unit
directly, the pre-pin path, and the placement test pins the contract
the Task 10 entry branch depends on: the spaf_dualbox entry sits at
the unit base 0x401E5D50 and the code fits the 96-byte island window
that ends at 0x401E5DB0.

Needs unicorn and the aarch64 clang.  On a host without a system
unicorn, run through:
uv run --with unicorn python3 -B tests/test_spaf_diff_dualbox.py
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

ARENA = ROOT / 'z8spaf' / 'data' / 'oracle' / 'arena-v35.bin'
ARENA_VA = 0x401E4000
DUALBOX_VA = 0x401E5D50       # arena + 0x1D50; the unit base and entry VA
UNIT_LIMIT = 0x401E5DB0       # the 96-byte island window: base + 0x60
STOCK_RETURN_VA = 0x403852C8  # the stub's final branch back into stock code

# Synthetic AF descriptor: the three words the stub reads.
DESC_VA = 0x50000000
DESC_ACTIVE_OFF = 0x48    # [x23+0x48]: 1 takes the single-point box path
DESC_BOX_CMD_OFF = 0xA0   # [x23+0xA0]: word stored to the box command register
DESC_BOX_DATA_OFF = 0xA4  # [x23+0xA4]: word stored to the box data register
DESC_ACTIVE = 1
DESC_BOX_CMD = 0x11223344
DESC_BOX_DATA = 0x55667788

# Box command/data mailbox registers the stub writes (its own movz/movk
# sequence builds 0xA03227884; +8 is the data register).
BOX_PAGE_VA = 0xA03227000
BOX_CMD_VA = 0xA03227884
BOX_DATA_VA = 0xA0322788C

# The routed combo-element state and the two w8 gate values.
W8_COMBINED = 6
W8_SINGLE_A = 0x11
W8_SINGLE_B = 0x13

# Canary registers: x0 the stub never loads, x9/x10/x11 the frame saves
# and restores.  Distinctive entry values make the pass-through visible
# per run (a zeroing rewrite leaves 0 and fails the per-run assertion)
# and between the twin runs (the oracle keeps the canary, so
# assert_same fires as well).
X0_CANARY = 0x0A0B0C0D
X9_CANARY = 0x19190001
X10_CANARY = 0x1A1A0002
X11_CANARY = 0x1B1B0003
FRAME_CANARIES = dict(x9=X9_CANARY, x10=X10_CANARY, x11=X11_CANARY)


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
class SpafDualboxDiffTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        # Pre-pin path: no resources/compiled.json entry exists for the
        # unit until Task 13, so compile straight from the SPECS source.
        code, observed = compiled.compile_unit('spaf-dualbox', CLANG)
        cls.code = bytes(code)
        cls.entry = int(observed['symbols']['spaf_dualbox']['va'], 16)

    def twin_labs(self, active):
        """Two Labs sharing one scenario state: arena oracle and unit.

        Each Lab maps its own code -- the full arena image at 0x401E4000
        for the oracle run, the compiled unit bytes at the unit entry for
        the rewrite -- plus an identical synthetic descriptor page (the
        active word set by the scenario) and the mailbox page.  The two
        code pages overlap in address space, so one Lab cannot hold both.
        """
        labs = []
        for code, code_va, call_va in (
                (ARENA.read_bytes(), ARENA_VA, DUALBOX_VA),
                (self.code, self.entry, self.entry)):
            lab = Lab()
            lab.map(code_va, code)
            descriptor = bytearray(0x1000)
            struct.pack_into('<I', descriptor, DESC_ACTIVE_OFF, active)
            struct.pack_into('<I', descriptor, DESC_BOX_CMD_OFF,
                             DESC_BOX_CMD)
            struct.pack_into('<I', descriptor, DESC_BOX_DATA_OFF,
                             DESC_BOX_DATA)
            lab.map(DESC_VA, bytes(descriptor))
            lab.map(BOX_PAGE_VA, b'\x00' * 0x1000)
            labs.append((lab, call_va))
        return labs

    def run_pair(self, w8, active):
        """Run oracle and rewrite with identical inputs; return both."""
        (oracle_lab, oracle_va), (unit_lab, unit_va) = self.twin_labs(active)
        regs = dict(w8=w8, x23=DESC_VA, x0=X0_CANARY, **FRAME_CANARIES)
        return (oracle_lab.call(oracle_va, **regs),
                unit_lab.call(unit_va, **regs))

    def assert_branch_exit(self, result):
        """Every path of the stub ends in the stock branch."""
        self.assertEqual(result.exit, 'branch')
        self.assertEqual(result.branch_target, STOCK_RETURN_VA)

    def assert_passthrough(self, result):
        """x0 and the three frame registers leave with their entry values."""
        self.assertEqual(result.regs['x0'], X0_CANARY)
        for reg, canary in FRAME_CANARIES.items():
            self.assertEqual(result.regs[reg], canary)

    def test_unit_sits_at_the_island_base(self):
        # Task 10 emits the fixed entry branch 0x403852C4 -> 0x401E5D50,
        # so the entry must sit exactly at the unit base and the code
        # must fit the island window the SPECS entry reserves.
        self.assertEqual(self.entry, DUALBOX_VA)
        self.assertLessEqual(DUALBOX_VA + len(self.code), UNIT_LIMIT)

    def test_single17_routes_and_mails_the_box(self):
        oracle, native = self.run_pair(W8_SINGLE_A, DESC_ACTIVE)
        for result in (oracle, native):
            self.assert_branch_exit(result)
            self.assertEqual(result.regs['x8'], W8_COMBINED)
            # The rectangle fields go to the mailbox, never to x0; the
            # frame registers round-trip their canaries.
            self.assert_passthrough(result)
            self.assertEqual(result.stores,
                             [(BOX_CMD_VA, 4, DESC_BOX_CMD),
                              (BOX_DATA_VA, 4, DESC_BOX_DATA)])
            self.assertEqual(result.calls, [])
        assert_same(oracle, native)

    def test_single19_routes_and_mails_the_box(self):
        oracle, native = self.run_pair(W8_SINGLE_B, DESC_ACTIVE)
        for result in (oracle, native):
            self.assert_branch_exit(result)
            self.assertEqual(result.regs['x8'], W8_COMBINED)
            self.assert_passthrough(result)
            self.assertEqual(result.stores,
                             [(BOX_CMD_VA, 4, DESC_BOX_CMD),
                              (BOX_DATA_VA, 4, DESC_BOX_DATA)])
        assert_same(oracle, native)

    def test_non_single_skips_the_box(self):
        # w8 passes its gate but the descriptor is not in single-point
        # mode, so the box path is skipped and w8 survives unchanged.
        oracle, native = self.run_pair(W8_SINGLE_B, 0)
        for result in (oracle, native):
            self.assert_branch_exit(result)
            self.assertEqual(result.regs['x8'], W8_SINGLE_B)
            self.assert_passthrough(result)
            self.assertEqual(result.stores, [])
        assert_same(oracle, native)

    def test_other_state_skips_the_box(self):
        # w8 6 is neither gate value: the whole box path is skipped and
        # the stub is a pure passthrough to the stock branch.
        oracle, native = self.run_pair(W8_COMBINED, DESC_ACTIVE)
        for result in (oracle, native):
            self.assert_branch_exit(result)
            self.assertEqual(result.regs['x8'], W8_COMBINED)
            self.assert_passthrough(result)
            self.assertEqual(result.stores, [])
        assert_same(oracle, native)


if __name__ == '__main__':
    unittest.main(verbosity=2)
