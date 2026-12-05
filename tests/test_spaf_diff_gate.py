#!/usr/bin/env python3
"""Differential proof of the spaf-gate unit against the tail-region engine gate.

The engine gate is the third native unit of the SP AF port.  In the
composed v36-lite tail region (z8spaf/data/oracle/tail-region.bin, 9,156
B at VA 0x40F41028..0x40F433EC) it is the 260 B island at 0x40F41100
(65 instructions to 0x40F41204) plus its own 8 B mask-base literal at
0x40F41208 (value 0xA03D49D04).  The mode-gate patch word at 0x40F18DDC
branches into the island and the island branches back out to
0x40F18DFC.  The gate maps the AF engine state w0 onto one bit of a
mask word: the constant legs 1, 3, 4, 5, 6, 0xB, 0xC and 0xD produce
the bits 0x1, 0x10, 0x20, 0x100, 0x400, 0x200, 0x40 and 0x80, and the
dynamic leg 2 computes 2 << mode from a mode word that the caller frame
word [sp+0xA4] selects between three sources: [x20+0xAC4] directly, the
word [x26+0xD8] for frame word 1, and for frame word 2 the value
[x20+0x424]-1 whenever it is unsigned below 4.  A mode above 2 leaves
w8 zero.  The gate then reads the runtime mask pair at 0xA03D49D04
(+4 the photo mask, +8 the video mask, w24 == 0 selects photo) and
copies w10 to w11 when the state bit is set in the selected mask, else
w11 becomes zero.  z8spaf/src/gate.S translates the island instruction
for instruction; the mask-base literal becomes a literal of the unit.

The unit adds one designed behavior that has no oracle counterpart:
in-gate mask seeding (design document section 4.4).  On entry the gate
reads the marker word at 0xA03D49D04.  When it differs from the magic
0x3146415A, the photo default 0x5F0 and the video default 0x6F0 are
written first and the marker last, so an interruption leaves at most a
missing marker and the next entry self-heals.  When the marker is
present nothing is stored, so a user who turned every mode off keeps
that state.  The seeding uses x9, w12 and w8 only; the gate overwrites
all three before any read, so a magic-present run is register-identical
to the oracle run.

Two test groups.  The equivalence group (test_gate_magic_present_*)
maps the marker word as present in both Labs, so the oracle and the
rewrite see identical memory, and runs a 39-scenario matrix: w0 at, above
and below the 0xD boundary plus unmatched values, every constant leg
with hit and miss masks and the w24 gates, the full dynamic-leg
selector including the clamp and the wraparound of the -1, the
all-off zero masks, and four edge inputs -- w24 = 2 with state bits
set (the mask selection must still read the whole word), w24 with
only the top bit set (one-bit and signed readings see the same input
as 0), the mode word 0x80000001 (the clamp compares unsigned), and
x10 with a non-zero upper half (the hit copy is a 32-bit csel, so
x11 keeps only the low word).  Each scenario runs the oracle island and the
compiled entry in twin Labs (the full tail region at 0x40F41028 for the
oracle, the compiled unit bytes at the unit base for the rewrite) with
identical synthetic state pages, then assert_same compares exit, branch
target, x0..x18, x30, sp, calls and stores.  The seeding group has no
oracle run and pins the designed store sequence: data before marker,
an interrupted seed replayed in full, and no store at all when the
marker is present over zero masks (the user's all-off choice).

The unit has no resources pin yet (Task 13 freezes the recipe), so the
compile goes through the maintainer primitive compiled.compile_unit
directly, the pre-pin path.  The placement test pins the contract Task
10 depends on: the spaf_gate entry sits at the unit base 0x401B2000
(the re-encoded patch word at 0x40F18DDC targets it) and the code fits
the SPECS window.  A literal test pins the two pool constants Task 10's
disassembly scan looks for: the mask base and the magic.

Needs unicorn and the aarch64 clang.  On a host without a system
unicorn, run through:
uv run --with unicorn python3 -B tests/test_spaf_diff_gate.py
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
GATE_VA = 0x40F41100        # the engine gate island: 260 B to 0x40F41204
UNIT_BASE = 0x401B2000      # SPECS asm_base: where the compiled unit sits
UNIT_LIMIT = 0x401B4000     # SPECS limit: the unit's reserved window
EXIT_VA = 0x40F18DFC        # the gate's branch back into stock code

# The mask record the gate reads and the seeding writes: the marker word
# at the base, the photo mask at +4, the video mask at +8 (the same
# words the toggle stub persists through the settings transaction).
MASK_BASE = 0xA03D49D04
MASK_PAGE = MASK_BASE & -0x1000      # 0xA03D49000
MASK_OFF = MASK_BASE - MASK_PAGE     # 0xD04
MAGIC = 0x3146415A          # the seeded marker (the upstream template magic)
PHOTO_DEFAULT = 0x5F0       # the seeded photo mask (upstream template)
VIDEO_DEFAULT = 0x6F0       # the seeded video mask (upstream template)

# Synthetic state pages: the engine context in x20 ([+0xAC4] the mode
# word, [+0x424] the alternative mode source), the second context in x26
# ([+0xD8]), and the caller frame page.  The Lab points sp at the first
# byte past its stack page (0x7E001000), so the frame word [sp+0xA4]
# lives in the page one above the stack page, mapped here as data.
X20_VA = 0x50000000
X26_VA = 0x50001000
X20_MODE_OFF = 0xAC4
X20_ALT_OFF = 0x424
X26_WORD_OFF = 0xD8
CALLER_FRAME_VA = 0x7E001000
FRAME_WORD_OFF = 0xA4

# The pass-through value: the gate copies w10 to w11 on a mask hit (a
# 32-bit csel in the oracle, so x11 keeps only the low word), and w10
# itself survives every path.  Canaries prove pass-through rather than
# zeroing for registers no gate path writes.
W10_PASS = 0x99AABBCC
# A full-width pass value: the upper half must not leak into x11 (a
# 64-bit copy mutant would keep it) and must survive in x10 whole.
W10_WIDE = 0xAAAA000099AABBCC
X1_CANARY = 0x11112222
X2_CANARY = 0x22224444


def _sc(w0, w24, photo=0, video=0, frame_word=0, mode=0, x26_word=0,
        x20_alt=0, x10=W10_PASS):
    """One gate scenario: the register inputs plus the memory words.

    x10 carries the full 64-bit pass-through value (W10_WIDE seeds the
    non-zero upper half of the edge-input scenarios).
    """
    return dict(w0=w0, w24=w24, photo=photo, video=video,
                frame_word=frame_word, mode=mode, x26_word=x26_word,
                x20_alt=x20_alt, x10=x10)


def gate_bits(sc):
    """The w8 state bits the oracle gate derives from one scenario.

    A transcription of the 0x40F41100 dispatch: w0 above 0xd or matching
    no leg leaves w8 zero, each constant leg sets one bit, leg 5 needs
    w24 == 0, leg 0xb needs w24 == 1, and leg 2 computes 2 << mode with
    the mode word the caller frame selects, kept when unsigned at most 2.
    """
    w0, w24 = sc['w0'], sc['w24']
    if w0 > 0xd:
        return 0
    if w0 == 1:
        return 0x1
    if w0 == 2:
        if w24 != 0:
            return 0
        if sc['frame_word'] == 1:
            mode = sc['x26_word']
        elif sc['frame_word'] == 2:
            clamped = (sc['x20_alt'] - 1) & 0xFFFFFFFF
            mode = clamped if clamped < 4 else sc['mode']
        else:
            mode = sc['mode']
        return 0 if mode > 2 else (2 << mode)
    if w0 == 3:
        return 0x10
    if w0 == 4:
        return 0x20
    if w0 == 5:
        return 0 if w24 != 0 else 0x100
    if w0 == 6:
        return 0x400
    if w0 == 0xb:
        return 0x200 if w24 == 1 else 0
    if w0 == 0xc:
        return 0x40
    if w0 == 0xd:
        return 0x80
    return 0


# The equivalence matrix.  Every scenario runs the oracle island and the
# compiled unit with the marker present, so the seeding stays silent and
# the two runs are comparable field by field.
BOUNDARY_SCENARIOS = [
    # w0 at the 0xd boundary and beyond it, with the seeded default masks.
    ('d_photo_default', _sc(0xd, 0, PHOTO_DEFAULT, VIDEO_DEFAULT)),
    ('d_video_default', _sc(0xd, 1, PHOTO_DEFAULT, VIDEO_DEFAULT)),
    ('above_d_passes_through', _sc(0xe, 0, PHOTO_DEFAULT, VIDEO_DEFAULT)),
    ('far_above_d_passes', _sc(0x20, 1, 0xFFF, 0xFFF)),
    # w0 below the boundary but matching no leg: w8 stays zero.
    ('unmatched_0_zero_bits', _sc(0, 0, 0xFFF, 0xFFF)),
    ('unmatched_7_zero_bits', _sc(7, 1, 0xFFF, 0xFFF)),
    ('unmatched_9_zero_bits', _sc(9, 0, 0xFFF, 0xFFF)),
]

CONSTANT_SCENARIOS = [
    # Every constant-bit leg, each with a hit mask and a miss mask.
    ('state_1_hit', _sc(1, 0, 0x1, 0)),
    ('state_1_miss', _sc(1, 0, 0, 0)),
    ('state_3_hit', _sc(3, 0, 0x10, 0)),
    ('state_4_video_hit', _sc(4, 1, 0, 0x20)),
    ('state_4_video_miss', _sc(4, 1, 0x20, 0)),
    ('state_5_photo_hit', _sc(5, 0, 0x100, 0)),
    # Leg 5 needs w24 == 0 (cbnz w24 skips it) -- w24 == 2 must skip too.
    ('state_5_w24_blocks', _sc(5, 2, 0x100, 0x100)),
    ('state_6_hit', _sc(6, 0, 0x400, 0)),
    # Leg 0xb needs w24 == 1 exactly: 0 and 2 both skip it.
    ('state_b_video_hit', _sc(0xb, 1, 0, 0x200)),
    ('state_b_w24_0_blocks', _sc(0xb, 0, 0x200, 0x200)),
    ('state_b_w24_2_blocks', _sc(0xb, 2, 0x200, 0x200)),
    ('state_c_hit', _sc(0xc, 0, 0x40, 0)),
    # The user's all-off state as an equivalence run: magic present, both
    # masks zero, the gate answers miss for every state.
    ('all_off_zero_masks', _sc(0xd, 0, 0, 0)),
    ('all_off_zero_masks_video', _sc(1, 1, 0, 0)),
]

DYNAMIC_SCENARIOS = [
    # Leg 2 with the caller frame word 0: the mode word [x20+0xAC4] as is.
    ('w2_mode_0_hit', _sc(2, 0, 0x2, 0, frame_word=0, mode=0)),
    ('w2_mode_1_hit', _sc(2, 0, 0x4, 0, frame_word=0, mode=1)),
    ('w2_mode_2_hit', _sc(2, 0, 0x8, 0, frame_word=0, mode=2)),
    ('w2_mode_1_miss', _sc(2, 0, 0, 0, frame_word=0, mode=1)),
    # A mode above 2 leaves w8 zero (b.hi out of the shift).
    ('w2_mode_3_over_clamp', _sc(2, 0, 0xF, 0, frame_word=0, mode=3)),
    # w24 != 0 skips the whole selector (cbnz w24).
    ('w2_w24_blocks', _sc(2, 1, 0xF, 0xF, frame_word=0, mode=0)),
    # Frame word 1: the mode word comes from [x26+0xD8].
    ('w2_sp1_reads_x26', _sc(2, 0, 0x4, 0, frame_word=1, mode=0, x26_word=1)),
    ('w2_sp1_x26_over_clamp',
     _sc(2, 0, 0xF, 0, frame_word=1, mode=0, x26_word=3)),
    # Frame word 2: [x20+0x424]-1 wins while unsigned below 4 (csel lo).
    ('w2_sp2_csel_clamps', _sc(2, 0, 0x8, 0, frame_word=2, mode=0, x20_alt=3)),
    ('w2_sp2_csel_zero', _sc(2, 0, 0x2, 0, frame_word=2, mode=1, x20_alt=1)),
    ('w2_sp2_csel_keeps_mode',
     _sc(2, 0, 0x2, 0, frame_word=2, mode=0, x20_alt=0x10)),
    # x20_alt 0 wraps the -1 to 0xFFFFFFFF: unsigned not below 4, so the
    # mode word survives; a signed reading of the csel would clamp out.
    ('w2_sp2_sub_wraparound',
     _sc(2, 0, 0x4, 0, frame_word=2, mode=1, x20_alt=0)),
    # Frame words other than 1 and 2 keep [x20+0xAC4].
    ('w2_sp5_keeps_mode', _sc(2, 0, 0x2, 0, frame_word=5, mode=0)),
    ('w2_sp3_keeps_mode', _sc(2, 0, 0x2, 0, frame_word=3, mode=0)),
]

EDGE_SCENARIOS = [
    # Four inputs the matrix above never presented, one per surviving
    # mutant class: every leg the w24 gates do not own fires with
    # w24 == 2 (a mask-selection mutant reading one bit of w24, or
    # blocking such legs on w24, diverges only here); the top bit of
    # w24 alone must still select the video mask (a one-bit or signed
    # reading of w24 sees the same inputs as 0); the mode word
    # 0x80000001 is unsigned above 2 (a signed clamp compare reads it
    # as negative and lets it through); and x10 with a non-zero upper
    # half pins the hit copy at 32 bits (a 64-bit csel keeps the upper
    # half) and the pass-through at 64 bits.
    ('state_1_w24_2', _sc(1, 2, 0, 0x1)),
    ('w24_top_bit', _sc(0xd, 0x80000000, 0, 0x80)),
    ('w2_mode_80000001', _sc(2, 0, 0xF, 0, frame_word=0, mode=0x80000001)),
    ('x10_nonzero_upper_half', _sc(1, 0, 0x1, 0, x10=W10_WIDE)),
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
class SpafGateDiffTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        # Pre-pin path: no resources/compiled.json entry exists for the
        # unit until Task 13, so compile straight from the SPECS source.
        code, observed = compiled.compile_unit('spaf-gate', CLANG)
        cls.code = bytes(code)
        cls.entry = int(observed['symbols']['spaf_gate']['va'], 16)

    def map_state(self, lab, sc, marker, photo, video):
        """Map the scenario state pages into one Lab.

        The mask record carries the given marker and mask pair (the
        equivalence runs pass the magic, the seeding runs vary it); the
        x20 context, the x26 context and the caller frame page carry the
        scenario words.
        """
        mask = bytearray(0x1000)
        struct.pack_into('<I', mask, MASK_OFF, marker)
        struct.pack_into('<I', mask, MASK_OFF + 4, photo)
        struct.pack_into('<I', mask, MASK_OFF + 8, video)
        lab.map(MASK_PAGE, bytes(mask))
        x20 = bytearray(0x1000)
        struct.pack_into('<I', x20, X20_ALT_OFF, sc['x20_alt'])
        struct.pack_into('<I', x20, X20_MODE_OFF, sc['mode'])
        lab.map(X20_VA, bytes(x20))
        x26 = bytearray(0x1000)
        struct.pack_into('<I', x26, X26_WORD_OFF, sc['x26_word'])
        lab.map(X26_VA, bytes(x26))
        frame = bytearray(0x1000)
        struct.pack_into('<I', frame, FRAME_WORD_OFF, sc['frame_word'])
        lab.map(CALLER_FRAME_VA, bytes(frame))

    def call_regs(self, sc):
        """The register set every run starts from."""
        return dict(w0=sc['w0'], w24=sc['w24'], x20=X20_VA, x26=X26_VA,
                    x10=sc['x10'], x1=X1_CANARY, x2=X2_CANARY)

    def twin_labs(self, sc):
        """Two Labs sharing one scenario state: tail oracle and unit.

        Each Lab maps its own code -- the full tail region image at
        0x40F41028 for the oracle run (the island and its mask-base
        literal then sit at their original VAs), the compiled unit bytes
        at the unit base for the rewrite -- plus the state pages with
        the marker present.
        """
        labs = []
        for code, code_va, call_va in (
                (TAIL.read_bytes(), TAIL_VA, GATE_VA),
                (self.code, self.entry, self.entry)):
            lab = Lab()
            lab.map(code_va, code)
            self.map_state(lab, sc, MAGIC, sc['photo'], sc['video'])
            labs.append((lab, call_va))
        return labs

    def run_pair(self, sc):
        """Run oracle island and native entry with identical inputs."""
        (oracle_lab, oracle_va), (unit_lab, unit_va) = self.twin_labs(sc)
        regs = self.call_regs(sc)
        return (oracle_lab.call(oracle_va, **regs),
                unit_lab.call(unit_va, **regs))

    def assert_gate_verdict(self, result, sc, mask_pair):
        """The gate contract: the stock branch, the w8 bits, the w11 word.

        mask_pair is the effective (photo, video) pair the run read --
        the scenario masks for the equivalence runs, the seeded defaults
        for the seeding runs.  The hit copies w10 to w11, a 32-bit word
        in the oracle, so x11 keeps only the low half of the pass value.
        """
        self.assertEqual(result.exit, 'branch')
        self.assertEqual(result.branch_target, EXIT_VA)
        bits = gate_bits(sc)
        self.assertEqual(result.regs['x8'], bits)
        mask = mask_pair[0] if sc['w24'] == 0 else mask_pair[1]
        self.assertEqual(result.regs['x11'],
                         (sc['x10'] & 0xFFFFFFFF) if bits & mask else 0)

    def assert_passthrough(self, result, sc):
        """x10, the canaries, the context pointers and no calls/stores."""
        self.assertEqual(result.regs['x10'], sc['x10'])
        self.assertEqual(result.regs['x1'], X1_CANARY)
        self.assertEqual(result.regs['x2'], X2_CANARY)
        self.assertEqual(result.regs['x20'], X20_VA)
        self.assertEqual(result.regs['x26'], X26_VA)
        self.assertEqual(result.calls, [])

    def test_unit_sits_at_the_window_base(self):
        # Task 10 re-encodes the mode-gate patch word at 0x40F18DDC to
        # branch to the entry, so the entry must sit exactly at the unit
        # base and the code must fit the SPECS window.
        self.assertEqual(self.entry, UNIT_BASE)
        self.assertLessEqual(UNIT_BASE + len(self.code), UNIT_LIMIT)

    def test_unit_carries_the_mask_and_magic_literals(self):
        # The oracle carried the mask base as its own PC-relative literal
        # at 0x40F41208; the design moves that literal into the unit and
        # the seeding adds the magic word.  Both must sit in the compiled
        # bytes as pool literals (Task 10's disassembly scan reads them).
        self.assertIn(struct.pack('<Q', MASK_BASE), self.code)
        self.assertIn(struct.pack('<I', MAGIC), self.code)

    def test_gate_magic_present_boundary_w0(self):
        for name, sc in BOUNDARY_SCENARIOS:
            with self.subTest(name):
                oracle, native = self.run_pair(sc)
                for result in (oracle, native):
                    self.assert_gate_verdict(
                        result, sc, (sc['photo'], sc['video']))
                    self.assert_passthrough(result, sc)
                    self.assertEqual(result.stores, [])
                assert_same(oracle, native)

    def test_gate_magic_present_constant_state_legs(self):
        for name, sc in CONSTANT_SCENARIOS:
            with self.subTest(name):
                oracle, native = self.run_pair(sc)
                for result in (oracle, native):
                    self.assert_gate_verdict(
                        result, sc, (sc['photo'], sc['video']))
                    self.assert_passthrough(result, sc)
                    self.assertEqual(result.stores, [])
                assert_same(oracle, native)

    def test_gate_magic_present_dynamic_state_legs(self):
        for name, sc in DYNAMIC_SCENARIOS:
            with self.subTest(name):
                oracle, native = self.run_pair(sc)
                for result in (oracle, native):
                    self.assert_gate_verdict(
                        result, sc, (sc['photo'], sc['video']))
                    self.assert_passthrough(result, sc)
                    self.assertEqual(result.stores, [])
                assert_same(oracle, native)

    def test_gate_magic_present_edge_inputs(self):
        # The four inputs the boundary/constant/dynamic lists never
        # presented; see EDGE_SCENARIOS for the mutant class each one
        # kills.
        for name, sc in EDGE_SCENARIOS:
            with self.subTest(name):
                oracle, native = self.run_pair(sc)
                for result in (oracle, native):
                    self.assert_gate_verdict(
                        result, sc, (sc['photo'], sc['video']))
                    self.assert_passthrough(result, sc)
                    self.assertEqual(result.stores, [])
                assert_same(oracle, native)

    def test_gate_magic_absent_seeds(self):
        # No oracle counterpart: the designed seeding.  The marker word
        # is absent, so the unit must write the two default words first
        # and the marker last (data before marker: an interruption
        # leaves the marker absent and the next entry self-heals), then
        # run the gate on the just-seeded masks.  The photo-side run
        # (w0=0xd) and the video-side run (w0=0xb with w24=1) each pick
        # a verdict only the freshly written mask word can produce.
        for name, sc in (('photo_side', _sc(0xd, 0)),
                         ('video_side', _sc(0xb, 1))):
            with self.subTest(name):
                lab = Lab()
                lab.map(self.entry, self.code)
                self.map_state(lab, sc, 0, 0, 0)
                first = lab.call(self.entry, **self.call_regs(sc))
                self.assertEqual(first.stores, [
                    (MASK_BASE + 4, 4, PHOTO_DEFAULT),
                    (MASK_BASE + 8, 4, VIDEO_DEFAULT),
                    (MASK_BASE, 4, MAGIC),
                ])
                self.assert_gate_verdict(
                    first, sc, (PHOTO_DEFAULT, VIDEO_DEFAULT))
                self.assert_passthrough(first, sc)
                # The marker now sits in the Lab memory: a second entry
                # with the same state stores nothing.
                second = lab.call(self.entry, **self.call_regs(sc))
                self.assertEqual(second.stores, [])
                self.assert_gate_verdict(
                    second, sc, (PHOTO_DEFAULT, VIDEO_DEFAULT))
                self.assertEqual(second.regs['x11'], first.regs['x11'])

    def test_gate_interrupted_seed_self_heals(self):
        # The interrupted state: both default words written, the marker
        # still absent.  The next entry replays the full sequence in the
        # same order and commits the marker.
        sc = _sc(0xd, 0)
        lab = Lab()
        lab.map(self.entry, self.code)
        self.map_state(lab, sc, 0, PHOTO_DEFAULT, VIDEO_DEFAULT)
        result = lab.call(self.entry, **self.call_regs(sc))
        self.assertEqual(result.stores, [
            (MASK_BASE + 4, 4, PHOTO_DEFAULT),
            (MASK_BASE + 8, 4, VIDEO_DEFAULT),
            (MASK_BASE, 4, MAGIC),
        ])
        self.assert_gate_verdict(result, sc, (PHOTO_DEFAULT, VIDEO_DEFAULT))
        self.assertEqual(result.regs['x11'], W10_PASS)

    def test_gate_magic_present_zero_mask(self):
        # Review focus: the user's all-off choice (marker present, both
        # mask words zero) must never be re-seeded.  Every entry stores
        # nothing and the gate answers miss for every state asked.
        for name, sc in (('photo_state_d', _sc(0xd, 0)),
                         ('video_state_b', _sc(0xb, 1)),
                         ('photo_state_1', _sc(1, 0)),
                         ('dynamic_state_2', _sc(2, 0, frame_word=0, mode=1)),
                         ('unmatched_state_9', _sc(9, 0))):
            with self.subTest(name):
                lab = Lab()
                lab.map(self.entry, self.code)
                self.map_state(lab, sc, MAGIC, 0, 0)
                result = lab.call(self.entry, **self.call_regs(sc))
                self.assertEqual(result.stores, [])
                self.assert_gate_verdict(result, sc, (0, 0))
                self.assert_passthrough(result, sc)


if __name__ == '__main__':
    unittest.main(verbosity=2)
