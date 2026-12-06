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
w1 with the SP page title message.  On a hit they rewrite w1 to 0x70F;
x8 becomes 0xCD5C on both paths (the replayed site instruction), and the
stub branches back to site+4.  Trampoline 1 loads the group number from
[x0]; on a title hit it branches straight to the stock accessor
0x4032DB54 (an early return in front of the site, so the replay never
runs), on a miss it replays mov x9, #0xCD5C and returns to 0x4032DB70.
Nothing writes memory and nothing is called: the stock targets are
outside mapped memory, so every run ends as a 'branch' exit.

The title message id moved (2026-12-06): the islands still carry the
oracle's 0xC41, but 0xC41 is decimal 3137, the first opengate-nraw
string id, and a camera with sp-af showed the SP title in place of the
N-RAW 3:2 image-size page's first row.  The native unit compares 0xCB3
(decimal 3251, past the highest registered string id 3250) instead, and
the oracle bytes stay as extracted, so the hit scenarios are paired
ones: the oracle runs with 0xC41 and the unit with 0xCB3, each side
taking its own hit path, and the assertions prove the downstream
behavior (the 0x70F rewrite of stubs 2..9, stub 1's early return)
matches field for field.  The register echoing the input (w1 for stubs
2..9, x8 the loaded group word for stub 1) legitimately differs between
the sides and is ignored in the paired comparison.

The matrix covers all nine stubs: a paired hit case (w1=0xC41 oracle /
0xCB3 unit for stubs 2 to 9, [x0] likewise for stub 1), a miss case
(w1=0x100, [x0]=0x200, the same input on both sides) each, the crossed
stub-1 case (a title id in w1 with [x0]=0x200) that pins stub 1's gate
on the group word alone -- a mutant testing w1 or [x0] takes the early
return there -- and the two crossed-id cases (0xCB3 fed to the oracle,
0xC41 fed to the unit) where both sides must treat the crossed id as a
miss.  The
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

TITLE_MSG_ORACLE = 0xC41   # the islands' title message (decimal 3137, opengate-nraw's)
TITLE_MSG_UNIT = 0xCB3     # the unit's title message (decimal 3251, the 2026-12-06 move)
SUBSTITUTE_MSG = 0x70F     # the hit rewrite: look the title up as 0x70F
REPLAY_IMM = 0xCD5C        # the replayed site instruction's constant

W1_MISS = 0x100            # stubs 2..9: a message neither side intercepts
X0_MISS = 0x200            # stub 1: a group word neither side intercepts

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

    def twin_labs(self, word, word_unit=None):
        """Two Labs sharing one scenario state: tail oracle and unit.

        Each Lab maps its own code -- the full tail region image at
        0x40F41028 for the oracle run (every island then sits at its
        original VA), the compiled unit bytes at the unit base for the
        rewrite -- plus a synthetic argument page whose first word the
        scenario sets.  word_unit (defaulting to word) carries the unit
        side's group word: the paired title scenarios feed the oracle
        the islands' 0xC41 and the unit its moved 0xCB3.
        """
        if word_unit is None:
            word_unit = word
        labs = []
        for word_, code, code_va in ((word, TAIL.read_bytes(), TAIL_VA),
                                     (word_unit, self.code, UNIT_BASE)):
            lab = Lab()
            lab.map(code_va, code)
            page = bytearray(0x1000)
            struct.pack_into('<I', page, 0, word_)
            lab.map(DATA_VA, bytes(page))
            labs.append(lab)
        return labs

    def run_pair(self, idx, word, w1, x9=None, word_unit=None, w1_unit=None):
        """Run oracle island and native entry.

        w1_unit (defaulting to w1) and word_unit carry the unit side's
        message register and group word: identical inputs for the miss
        scenarios, each side's own title id for the paired hit ones and
        each side's crossed id for the crossed ones.
        """
        if w1_unit is None:
            w1_unit = w1
        (oracle_lab, unit_lab) = self.twin_labs(word, word_unit)

        def call(lab, va, message):
            regs = dict(x0=DATA_VA, w1=message, x2=X2_CANARY)
            if x9 is not None:
                regs['x9'] = x9
            return lab.call(va, **regs)

        return (call(oracle_lab, ISLAND_VAS[idx], w1),
                call(unit_lab, self.entries[idx], w1_unit))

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
        # The paired hit: the islands' group word 0xC41 and the unit's
        # moved 0xCB3 both name the title message, so each side takes
        # its own hit path -- the branch to the stock accessor
        # 0x4032DB54 in front of the site; the replay and its x9 write
        # never run.  x8 holds the loaded group word, so it echoes each
        # side's id and is ignored in the paired comparison; everything
        # downstream must match.
        oracle, native = self.run_pair(1, TITLE_MSG_ORACLE, W1_CANARY,
                                       word_unit=TITLE_MSG_UNIT)
        for result, word in ((oracle, TITLE_MSG_ORACLE),
                             (native, TITLE_MSG_UNIT)):
            self.assert_branch_exit(result, STUB1_EARLY_RETURN)
            self.assertEqual(result.regs['x8'], word)       # the ldr word
            self.assertEqual(result.regs['x9'], 0)          # replay skipped
            self.assertEqual(result.regs['x1'], W1_CANARY)  # w1 passes through
            self.assertEqual(result.regs['x0'], DATA_VA)
            self.assertEqual(result.regs['x2'], X2_CANARY)
            self.assertEqual(result.stores, [])
            self.assertEqual(result.calls, [])
        assert_same(oracle, native, ignore=('x8',))

    def test_stub1_miss_replays_the_site_instruction(self):
        # [x0] names no title message on either side: w8 keeps the loaded
        # word, the island replays mov x9, #0xCD5C and returns to the
        # site continuation.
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
        # The crossed case: each side's own title id rides in w1 but the
        # group word [x0] does not name it.  Stub 1 gates on [x0] alone,
        # so this is the miss path -- the replay runs and w1 passes
        # through untouched.  A mutant testing w1 OR [x0] would take the
        # early return here and fail this test.
        oracle, native = self.run_pair(1, X0_MISS, TITLE_MSG_ORACLE,
                                       w1_unit=TITLE_MSG_UNIT)
        for result, message in ((oracle, TITLE_MSG_ORACLE),
                                (native, TITLE_MSG_UNIT)):
            self.assert_branch_exit(result, TRAMPOLINE_SITES[1] + 4)
            self.assertEqual(result.regs['x8'], X0_MISS)
            self.assertEqual(result.regs['x9'], REPLAY_IMM)
            self.assertEqual(result.regs['x1'], message)
            self.assertEqual(result.regs['x0'], DATA_VA)
            self.assertEqual(result.regs['x2'], X2_CANARY)
            self.assertEqual(result.stores, [])
            self.assertEqual(result.calls, [])
        assert_same(oracle, native, ignore=('x1',))

    def test_stub1_crossed_group_word_still_replays(self):
        # The crossed-id case: the unit's 0xCB3 fed to the oracle and
        # the islands' 0xC41 fed to the unit.  Neither side intercepts
        # the other's id, so both gate on the group word, miss, replay
        # mov x9, #0xCD5C and return to the site continuation.  x8
        # echoes each side's crossed group word.
        oracle, native = self.run_pair(1, TITLE_MSG_UNIT, W1_CANARY,
                                       word_unit=TITLE_MSG_ORACLE)
        for result in (oracle, native):
            self.assert_branch_exit(result, TRAMPOLINE_SITES[1] + 4)
            self.assertEqual(result.regs['x9'], REPLAY_IMM)
            self.assertEqual(result.regs['x1'], W1_CANARY)
            self.assertEqual(result.regs['x0'], DATA_VA)
            self.assertEqual(result.regs['x2'], X2_CANARY)
            self.assertEqual(result.stores, [])
            self.assertEqual(result.calls, [])
        self.assertEqual(oracle.regs['x8'], TITLE_MSG_UNIT)
        self.assertEqual(native.regs['x8'], TITLE_MSG_ORACLE)
        assert_same(oracle, native, ignore=('x8',))

    def test_stubs_2_to_9_hit_rewrite_the_title_message(self):
        # The paired hit: w1 = the islands' 0xC41 on the oracle and the
        # unit's 0xCB3 on the native run.  Each side rewrites the
        # message to 0x70F, the replayed instruction sets x8 = 0xCD5C,
        # and control returns to site+4 for the redirected title lookup.
        # The rewrite makes x1 equal on both sides, so the full
        # comparison runs without an ignore.
        for idx in range(2, 10):
            with self.subTest(idx=idx):
                oracle, native = self.run_pair(idx, X0_MISS,
                                               TITLE_MSG_ORACLE,
                                               x9=X9_CANARY,
                                               w1_unit=TITLE_MSG_UNIT)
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
        # w1 = 0x100 on both sides: the rewrite is skipped, but the
        # replayed instruction still sets x8 = 0xCD5C (the miss path
        # replays the site instruction; it is not a passthrough).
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

    def test_stubs_2_to_9_crossed_message_passes_through(self):
        # The crossed-id case: the unit's 0xCB3 fed to the oracle and
        # the islands' 0xC41 fed to the unit.  Neither side intercepts
        # the other's id, so both take the miss path: no rewrite, the
        # replay sets x8 = 0xCD5C, and the crossed message passes
        # through unchanged (x1 echoes it, hence the ignore).
        for idx in range(2, 10):
            with self.subTest(idx=idx):
                oracle, native = self.run_pair(idx, X0_MISS,
                                               TITLE_MSG_UNIT,
                                               x9=X9_CANARY,
                                               w1_unit=TITLE_MSG_ORACLE)
                for result, message in ((oracle, TITLE_MSG_UNIT),
                                        (native, TITLE_MSG_ORACLE)):
                    self.assert_branch_exit(result,
                                            TRAMPOLINE_SITES[idx] + 4)
                    self.assertEqual(result.regs['x1'], message)
                    self.assertEqual(result.regs['x8'], REPLAY_IMM)
                    self.assertEqual(result.regs['x9'], X9_CANARY)
                    self.assertEqual(result.regs['x0'], DATA_VA)
                    self.assertEqual(result.regs['x2'], X2_CANARY)
                    self.assertEqual(result.stores, [])
                    self.assertEqual(result.calls, [])
                assert_same(oracle, native, ignore=('x1',))


if __name__ == '__main__':
    unittest.main(verbosity=2)
