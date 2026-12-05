#!/usr/bin/env python3
"""Differential proof of the spaf-text unit against the tail-region islands.

The nine title-lookup trampolines are the second native unit of the SP AF
port.  In the composed v36-lite tail region (z8spaf/data/oracle/
tail-region.bin, 9,156 B at VA 0x40F41028..0x40F433EC) they sit as
islands: trampoline 1 at 0x40F4123C (24 B) serves site 0x4032DB6C, and
trampolines 2 to 9 run from 0x40F41294 to 0x40F41334 (8 stubs of 20 B)
serving sites 0x4032E19C..0x4032E618.  Each stock site's branch word was
re-encoded to its island, one site instruction was displaced, and the
island replays it before returning to site+4.  Task 10 re-encodes the
nine site branch words to the native entries spaf_tramp_1..spaf_tramp_9
instead, so this unit is placed at a new VA (SPECS asm_base 0x401A8000)
and the compiled bytes differ from the oracle islands only in the branch
immediate fields: the differential run, not byte equality, is the proof.

Island semantics (per the capstone disassembly of each island, recorded
in z8spaf/src/text.S): trampolines 2 to 9 compare the message register
w1 with 0xC41, the SP page title message.  On a hit they rewrite w1 to
0x70F; x8 becomes 0xCD5C on both paths (the replayed site instruction),
and the stub branches back to site+4.  Trampoline 1 loads the group
number from [x0]; on a 0xC41 hit it branches straight to the stock
accessor 0x4032DB54 (an early return in front of the site, so the
replay never runs), on a miss it replays mov x9, #0xCD5C and returns
to 0x4032DB70.  Nothing writes memory and nothing is called: the stock
targets are outside mapped memory, so every run ends as a 'branch' exit.

The matrix covers all nine stubs: a hit case (w1=0xC41 for stubs 2 to 9,
[x0]=0xC41 for stub 1), a miss case (w1=0x100, [x0]=0x200) each, and
the crossed stub-1 case (w1=0xC41 with [x0]=0x200) that pins stub 1's
gate on the group word alone -- a mutant testing w1 or [x0] takes the
early return there.  The
two Lab runs map the full tail region at its original VA (every island
then sits where the firmware put it) and the compiled unit at the unit
base, with an identical synthetic argument page, then assert_same
compares exit, branch target, x0..x18, x30, sp, calls and stores field
by field.  Canary registers that no island writes (x0, x2, w1 on stub
1, x9 on stubs 2 to 9) are seeded non-zero, so a pass-through is
distinguishable from an accidental zeroing in each single run.

The unit has no resources pin yet (Task 13 freezes the recipe), so the
compile goes through the maintainer primitive compiled.compile_unit
directly, the pre-pin path.  The placement test pins the contract Task
10 depends on: nine entry symbols inside the SPECS window, each a
distinct 4-byte-aligned VA the site branch words can target.

Needs unicorn and the aarch64 clang.  On a host without a system
unicorn, run through:
uv run --with unicorn python3 -B tests/test_spaf_diff_text.py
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
from z8spaf.patcher import TRAMPOLINE_SITES  # noqa: E402
from z8patch import compiled  # noqa: E402

TAIL = ROOT / 'z8spaf' / 'data' / 'oracle' / 'tail-region.bin'
TAIL_VA = 0x40F41028        # the composed tail region: 9,156 B to 0x40F433EC
UNIT_BASE = 0x401A8000      # SPECS asm_base: where the compiled unit sits
UNIT_LIMIT = 0x401AA000     # SPECS limit: the unit's reserved window

# Site map, spec 2.3 island table: trampoline index -> the stock site
# whose branch word Task 10 re-encodes to this unit's entry symbol.
# TRAMPOLINE_SITES is owned by z8spaf/patcher.py (the emitter's single
# source); importing it here keeps this suite from growing a second
# independent copy.  The import stays capstone-free: the patcher module
# pulls z8patch.image only inside build_main.

# Island VAs inside the tail region (offset = island VA - TAIL_VA, e.g.
# trampoline 1 at 0x214, trampoline 2 at 0x26C): trampoline 1 is the
# 24 B island at 0x40F4123C, trampolines 2..9 the 20 B islands packed
# from 0x40F41294 to 0x40F41334.
ISLAND_VAS = {
    1: 0x40F4123C, 2: 0x40F41294, 3: 0x40F412A8, 4: 0x40F412BC,
    5: 0x40F412D0, 6: 0x40F412E4, 7: 0x40F412F8, 8: 0x40F4130C,
    9: 0x40F41320,
}

STUB1_EARLY_RETURN = 0x4032DB54  # the hit path: the stock accessor

TITLE_MSG = 0xC41       # SP page title message number (decimal 3137)
SUBSTITUTE_MSG = 0x70F  # the hit rewrite: look the title up as 0x70F
REPLAY_IMM = 0xCD5C     # the replayed site instruction's constant

W1_HIT, W1_MISS = TITLE_MSG, 0x100  # stubs 2..9: the message register
X0_HIT, X0_MISS = TITLE_MSG, 0x200  # stub 1: the word x0 points at

# Synthetic argument page for stub 1 (x0 points at its first word);
# stubs 2..9 never read it.
DATA_VA = 0x50000000

# Canary registers no island writes: prove pass-through, not zeroing.
W1_CANARY = 0x357       # stub 1 never touches w1
X2_CANARY = 0x22224444  # no island touches x2
X9_CANARY = 0x36366363  # stubs 2..9 never touch x9 (stub 1's replay
                        # overwrites x9 on the miss path, so stub 1
                        # seeds no x9 and its hit path keeps the call
                        # reset value 0)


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
class SpafTextDiffTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        # Pre-pin path: no resources/compiled.json entry exists for the
        # unit until Task 13, so compile straight from the SPECS source.
        code, observed = compiled.compile_unit('spaf-text', CLANG)
        cls.code = bytes(code)
        cls.entries = {i: int(observed['symbols']['spaf_tramp_%d' % i]['va'],
                              16) for i in range(1, 10)}

    def twin_labs(self, word):
        """Two Labs sharing one scenario state: tail oracle and unit.

        Each Lab maps its own code -- the full tail region image at
        0x40F41028 for the oracle run (every island then sits at its
        original VA), the compiled unit bytes at the unit base for the
        rewrite -- plus an identical synthetic argument page whose first
        word the scenario sets.
        """
        labs = []
        for code, code_va in ((TAIL.read_bytes(), TAIL_VA),
                              (self.code, UNIT_BASE)):
            lab = Lab()
            lab.map(code_va, code)
            page = bytearray(0x1000)
            struct.pack_into('<I', page, 0, word)
            lab.map(DATA_VA, bytes(page))
            labs.append(lab)
        return labs

    def run_pair(self, idx, word, w1, x9=None):
        """Run oracle island and native entry with identical inputs."""
        (oracle_lab, unit_lab) = self.twin_labs(word)
        regs = dict(x0=DATA_VA, w1=w1, x2=X2_CANARY)
        if x9 is not None:
            regs['x9'] = x9
        return (oracle_lab.call(ISLAND_VAS[idx], **regs),
                unit_lab.call(self.entries[idx], **regs))

    def assert_branch_exit(self, result, target):
        """Every path of every island ends in a branch to stock code."""
        self.assertEqual(result.exit, 'branch')
        self.assertEqual(result.branch_target, target)

    def test_unit_entries_fit_the_window(self):
        # Task 10 re-encodes the nine site branch words to these entry
        # VAs: each must be a distinct, 4-byte-aligned address inside
        # the SPECS window the image builder places the code in.
        self.assertLessEqual(UNIT_BASE + len(self.code), UNIT_LIMIT)
        seen = set()
        for idx in sorted(self.entries):
            va = self.entries[idx]
            self.assertEqual(va % 4, 0,
                             'spaf_tramp_%d entry is not branch-aligned' % idx)
            self.assertGreaterEqual(va, UNIT_BASE)
            self.assertLess(va, UNIT_BASE + len(self.code))
            self.assertNotIn(va, seen)
            seen.add(va)

    def test_stub1_hit_takes_the_stock_accessor_early_return(self):
        # [x0] == 0xC41: the group number is the title message, so the
        # island branches to the stock accessor 0x4032DB54 in front of
        # the site; the replay and its x9 write never run.
        oracle, native = self.run_pair(1, X0_HIT, W1_CANARY)
        for result in (oracle, native):
            self.assert_branch_exit(result, STUB1_EARLY_RETURN)
            self.assertEqual(result.regs['x8'], TITLE_MSG)  # the ldr word
            self.assertEqual(result.regs['x9'], 0)          # replay skipped
            self.assertEqual(result.regs['x1'], W1_CANARY)  # w1 passes through
            self.assertEqual(result.regs['x0'], DATA_VA)
            self.assertEqual(result.regs['x2'], X2_CANARY)
            self.assertEqual(result.stores, [])
            self.assertEqual(result.calls, [])
        assert_same(oracle, native)

    def test_stub1_miss_replays_the_site_instruction(self):
        # [x0] != 0xC41: w8 keeps the loaded word, the island replays
        # mov x9, #0xCD5C and returns to the site continuation.
        oracle, native = self.run_pair(1, X0_MISS, W1_CANARY)
        for result in (oracle, native):
            self.assert_branch_exit(result, TRAMPOLINE_SITES[1] + 4)
            self.assertEqual(result.regs['x8'], X0_MISS)
            self.assertEqual(result.regs['x9'], REPLAY_IMM)
            self.assertEqual(result.regs['x1'], W1_CANARY)
            self.assertEqual(result.regs['x0'], DATA_VA)
            self.assertEqual(result.regs['x2'], X2_CANARY)
            self.assertEqual(result.stores, [])
            self.assertEqual(result.calls, [])
        assert_same(oracle, native)

    def test_stub1_w1_hit_with_x0_miss_still_replays(self):
        # The crossed case: w1 carries the title message number but the
        # group word [x0] does not.  Stub 1 gates on [x0] alone, so this
        # is the miss path -- the replay runs and w1 passes through
        # untouched.  A mutant testing w1 OR [x0] would take the early
        # return here and fail this test.
        oracle, native = self.run_pair(1, X0_MISS, W1_HIT)
        for result in (oracle, native):
            self.assert_branch_exit(result, TRAMPOLINE_SITES[1] + 4)
            self.assertEqual(result.regs['x8'], X0_MISS)
            self.assertEqual(result.regs['x9'], REPLAY_IMM)
            self.assertEqual(result.regs['x1'], W1_HIT)
            self.assertEqual(result.regs['x0'], DATA_VA)
            self.assertEqual(result.regs['x2'], X2_CANARY)
            self.assertEqual(result.stores, [])
            self.assertEqual(result.calls, [])
        assert_same(oracle, native)

    def test_stubs_2_to_9_hit_rewrite_the_title_message(self):
        # w1 == 0xC41: the stub rewrites the message to 0x70F, the
        # replayed instruction sets x8 = 0xCD5C, and control returns to
        # site+4 for the redirected title lookup.
        for idx in range(2, 10):
            with self.subTest(idx=idx):
                oracle, native = self.run_pair(idx, X0_MISS, W1_HIT,
                                               x9=X9_CANARY)
                for result in (oracle, native):
                    self.assert_branch_exit(result,
                                            TRAMPOLINE_SITES[idx] + 4)
                    self.assertEqual(result.regs['x1'], SUBSTITUTE_MSG)
                    self.assertEqual(result.regs['x8'], REPLAY_IMM)
                    self.assertEqual(result.regs['x9'], X9_CANARY)
                    self.assertEqual(result.regs['x0'], DATA_VA)
                    self.assertEqual(result.regs['x2'], X2_CANARY)
                    self.assertEqual(result.stores, [])
                    self.assertEqual(result.calls, [])
                assert_same(oracle, native)

    def test_stubs_2_to_9_miss_pass_the_message_through(self):
        # w1 != 0xC41: the rewrite is skipped, but the replayed
        # instruction still sets x8 = 0xCD5C (the miss path replays the
        # site instruction; it is not a pure passthrough).
        for idx in range(2, 10):
            with self.subTest(idx=idx):
                oracle, native = self.run_pair(idx, X0_MISS, W1_MISS,
                                               x9=X9_CANARY)
                for result in (oracle, native):
                    self.assert_branch_exit(result,
                                            TRAMPOLINE_SITES[idx] + 4)
                    self.assertEqual(result.regs['x1'], W1_MISS)
                    self.assertEqual(result.regs['x8'], REPLAY_IMM)
                    self.assertEqual(result.regs['x9'], X9_CANARY)
                    self.assertEqual(result.regs['x0'], DATA_VA)
                    self.assertEqual(result.regs['x2'], X2_CANARY)
                    self.assertEqual(result.stores, [])
                    self.assertEqual(result.calls, [])
                assert_same(oracle, native)


if __name__ == '__main__':
    unittest.main(verbosity=2)
