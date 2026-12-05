#!/usr/bin/env python3
"""Differential proof of the producer shim against the arena oracle.

The shim is the spaf-arena unit: the first 924 B (231 instructions) of
the composed v36-lite arena image z8spaf/data/oracle/arena-v35.bin, at
VA 0x401E4000..0x401E439C.  It is the producer front end the image
patch 0x40DFF688 calls (bl 0x401E4000, Task 10 emits it): it checks the
caller's arguments against fixed windows, builds the detection request
on its own 0x870 stack frame, calls the carried Z9 5.30 producer slice
at 0x401E4500 (the 6,224 B at arena offset +0x500, identical bytes in
z8spaf/data/z9-slice.bin), writes the results back, and returns.  Any
failed precondition branches (b, a tail call) to the original producer
0x40E236B0, which the caller then sees as the shim's behavior.

Disassembly conclusions of the shim (capstone, VA 0x401E4000, full
listing in z8spaf/src/arena.S):

- The preconditions run before any frame: x0 inside
  [0xA037D68B8, 0xA037D9420), x1 equal to the magic 0xA038FD9B0, x2
  inside [0xA0000000, 0xA0600000) or [0x800000000, 0x1000000000) and
  8-aligned, then a pointer chain: [0xA034F7998] non-null and below
  0x1000000000, its +0x9e0 word the same, and the mode word
  [[0xA034F7998]+0x9e0]+0x58 equal to 1 or 0xC.  Each failure leaves a
  marker in w10 (0x12 the x0 window, 0x13 the magic, 0x14 the x2
  window, 0x15 the chain) and tail-branches to 0x40E236B0 with x0, x1
  and x2 still exactly as the caller passed them.  x15 carries
  0xA0382E8F0 (the engine state base) from the first instruction on
  every path, checked or not.
- The success path keeps a 0x870 frame (x19..x26 and x30 spilled at
  [sp..0x48]), x19 = x0, x21 = x1, x22 = x2, x23 = 0xA0382E8F0, x20 =
  sp+0x50 (the request buffer: seven 0x100 B boxes at the slots 0x0,
  0x128, 0x240, 0x358, 0x470, 0x588 and 0x6A0, a 0xC B record at
  0x7B4, and the engine state region at 0x7C0) and x24 = sp+0x810
  (the engine scratch, the request's own +0x7C0 region).  The build
  copies the boxes from the context (stride 0x110), the record from
  0xA037D9414, and the engine state into the scratch with the word at
  scratch+0x24 replaced by w10, where w10 is [x1-0x298] or, when that
  pointer is non-null, [[x1-0x298]+0x1214].  Everything moves through
  the in-shim byte memcpy at 0x401E4384 (20 of the shim's 21 BLs).
- The slice call passes (x0 = the request, x1 = the magic, x2 = the
  caller's output buffer) and returns normally.  The slice never
  touches the context directly: it reads the boxes through the
  request, treats request+0x7C0 as the engine state and updates engine
  words there, reads fields of the magic region and the output buffer,
  and writes flags to absolute RAM around 0xA0292xxxx.  The writeback
  replays every build copy in reverse direction, so the slice's engine
  updates persist and everything else returns unchanged, the epilogue
  restores the frame and the run returns to the caller.  The
  post-slice marker 0x16 and the pre-frame marker 0x11 in w10 are
  transient: the writeback word copies overwrite w10, so the final x10
  is an engine state word.
- The shim's externals are exactly two: the slice entry 0x401E4500
  (one bl) and the original producer 0x40E236B0 (four b tails).  The
  roughly thirty BLs to ten stock functions named in the task brief
  belong to the SLICE, not the shim: 0x40DB7650, 0x40DFE878,
  0x40DFE898, 0x40DFE988, 0x40DFEA00, 0x40E03740, 0x40E038E8,
  0x40E03DB0, 0x40E116E8 and 0x40E24E18, 30 call sites in total.  The
  test mocks all ten so the slice executes for real.

Differential design: the original Lab maps the whole arena-v35.bin at
0x401E4000, so the shim at +0 and the slice at +0x500 sit at their
original VAs.  The native Lab maps the compiled unit at 0x401E4000
padded to +0x500 with the carried z9-slice.bin at +0x500: both Labs
carry the same slice bytes at the same address, so the slice runs FOR
REAL on both sides and its calls, stores and register effects join the
assert_same comparison.  Both Labs mock the ten slice callees above.
The scenario state (the context region with a deterministic byte
pattern, the engine state page, the x1 magic page and its w10 record,
the pointer chain 0xA034F7998 -> P1 -> P2 with the mode word, the
output buffer, the slice's flag page 0xA02920000) is identical on both
sides.  The entry sp points 0x880 into three planted pages above the
Lab stack page, so the whole 0x870 frame lands on recorded pages: the
spills, the request build, the slice's own writes and the writeback
all become comparable stores.

Two mandatory scenario classes, plus the static pin:

- test_unit_bytes_match_the_oracle_shim: the compiled unit must equal
  the oracle's first 924 B word for word.  The unit sits at the
  oracle's own base with the same instruction sequence, the same
  constants and the same branch targets, so every encoding matches.
- test_shim_failure_fallback: fourteen broken preconditions (both ends
  of every window, the magic, all six x2 rejection shapes, all five
  chain rejections), each ending as a branch out to 0x40E236B0 with
  the right w10 marker, the last compare constant still in x9, no
  calls and no stores.
- test_shim_success_path: six success shapes (both mode legs, the w10
  pointer chain, a zero context, the high output window, zero mock
  returns), each with the frame spills, the seven box builds, the
  record pair, the box writebacks, the scratch save, the slice's real
  calls, the engine restore and the final registers pinned, plus
  assert_same against the oracle run.

The unit has no resources pin yet (Task 13 freezes the recipe), so the
compile goes through the maintainer primitive compiled.compile_unit
directly, the pre-pin path.  A placement test pins the contract Task 10
depends on: the entry symbol spaf_shim sits exactly at the SPECS base
0x401E4000 (the 0x40DFF688 bl encodes that absolute target) and the
unit fits the 0x500 window the slice starts at.

Needs unicorn and the aarch64 clang.  On a host without a system
unicorn, run through:
uv run --with unicorn python3 -B tests/test_spaf_diff_shim.py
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
SLICE = ROOT / 'z8spaf' / 'data' / 'z9-slice.bin'

UNIT_BASE = 0x401E4000      # SPECS asm_base: where the compiled unit sits
UNIT_LIMIT = 0x401E4500     # SPECS limit: the slice starts here
SHIM_LEN = 0x39C            # the oracle shim: 924 B, 231 instructions
SLICE_VA = 0x401E4500       # the carried Z9 producer slice: 6,224 B
FALLBACK_VA = 0x40E236B0    # the original producer: the tail branch target

# The precondition state the shim reads.
CTX_VA = 0xA037D68B8        # x0 window base: the producer context object
CTX_END = 0xA037D9420       # x0 window end (the 0xC B record ends here)
X1_MAGIC = 0xA038FD9B0      # x1 must equal this magic
W10_SRC = X1_MAGIC - 0x298  # the w10 chain root: [x1-0x298]
W10_REC = 0x50040000        # the w10 record: its +0x1214 word is w10
ENGINE_VA = 0xA0382E8F0     # the engine state: 0x58 B the shim saves
CHAIN_ROOT = 0xA034F7998    # [0xA034F7998] -> P1, [P1+0x9e0] -> P2
P1_VA = 0x50020000
P2_VA = 0x50030000
PHOTO_MODE = 1              # [P2+0x58]: the accepted mode words
VIDEO_MODE = 0xC
OUT_VA = 0xA0100000         # x2: inside [0xA0000000, 0xA0600000)
OUT_HIGH_VA = 0x900000000   # x2: inside [0x800000000, 0x1000000000)
FLAG_PAGE = 0xA02920000     # the slice's absolute flag writes land here

# The failure markers (w10 at the fallback branch).
MARK_X0 = 0x12
MARK_X1 = 0x13
MARK_X2 = 0x14
MARK_CHAIN = 0x15

# The ten stock functions the slice calls (30 BL sites inside the
# slice).  The Labs mock them so the slice runs to completion.
SLICE_CALLEES = (
    (0x40DB7650, 'fn_40db7650'),
    (0x40DFE878, 'fn_40dfe878'),
    (0x40DFE898, 'fn_40dfe898'),
    (0x40DFE988, 'fn_40dfe988'),
    (0x40DFEA00, 'fn_40dfea00'),
    (0x40E03740, 'fn_40e03740'),
    (0x40E038E8, 'fn_40e038e8'),
    (0x40E03DB0, 'fn_40e03db0'),
    (0x40E116E8, 'fn_40e116e8'),
    (0x40E24E18, 'fn_40e24e18'),
)
LIVE_RET = 0x53000001       # a live mock return: odd, distinctive

# The Lab's fixed geometry: the entry sp sits 0x880 into three planted
# pages, so the shim's whole 0x870 frame (and the slice's 0x60 push
# below it) lands on recorded pages instead of the Lab's stack page.
STACK_PLANT = 0x7E001000
ENTRY_SP = 0x7E003880
FRAME = 0x870
SPILL_BASE = ENTRY_SP - FRAME       # 0x7E003010: the frame floor
REQ_VA = SPILL_BASE + 0x50          # 0x7E003060: the request buffer
SCRATCH_VA = SPILL_BASE + 0x810     # 0x7E003820: the engine scratch
SENTINEL_VA = 0x7E100000

# The seven request box slots (destination offsets inside the request)
# against their source offsets inside the context, plus the 0xC B
# record: the whole build and writeback copy table.
BOX_SLOTS = (0x0, 0x128, 0x240, 0x358, 0x470, 0x588, 0x6A0)
BOX_SOURCES = (0x0, 0x110, 0x210, 0x310, 0x410, 0x510, 0x610)
RECORD_VA = 0xA037D9414
RECORD_SLOT = 0x7B4
RECORD_LEN = 0xC

# The engine state scratch layout: the w10 word at +0x24, a 0x24 B
# copy, four words (engine 0x24..0x30 saved at +0x28..0x34), then
# 0x20 B.  The shim saves before the slice call and restores after, so
# the slice's engine updates persist through the restore.

# Register canaries: x19..x26 are spilled at frame setup and restored
# by the epilogue, so distinctive entry values pin both round trips.
X19_CANARY = 0x19190001
X20_CANARY = 0x20200002
X21_CANARY = 0x21210003
X22_CANARY = 0x22220004
X23_CANARY = 0x23230005
X24_CANARY = 0x24240006
X25_CANARY = 0x25250007
X26_CANARY = 0x26260008
FRAME_CANARIES = dict(x19=X19_CANARY, x20=X20_CANARY, x21=X21_CANARY,
                      x22=X22_CANARY, x23=X23_CANARY, x24=X24_CANARY,
                      x25=X25_CANARY, x26=X26_CANARY)


def ctx_byte(off):
    """The context byte at offset off: a deterministic pattern."""
    return (off * 7 + 0x33) & 0xFF


# The engine page is patterned over its whole page, and the state sits
# 0x8F0 into it, so the state's byte at state offset o is the page
# pattern at 0x8F0 + o.
ENGINE_PAGE = ENGINE_VA & -0x1000
ENGINE_PAGE_OFF = ENGINE_VA - ENGINE_PAGE


def engine_page_byte(off):
    """The engine page byte at page offset off: a second pattern."""
    return (off * 7 + 0x55) & 0xFF


def engine_byte(off):
    """The engine state byte at state offset off."""
    return engine_page_byte(ENGINE_PAGE_OFF + off)


def engine_word(off):
    """The little-endian engine state word at offset off."""
    return int.from_bytes(bytes(engine_byte(off + i) for i in range(4)),
                          'little')


def _sc(x0=CTX_VA, x1=X1_MAGIC, x2=OUT_VA, mode=PHOTO_MODE, w10=None,
        ctx='pattern', chain='ok', rets='live'):
    """One scenario: the argument triple and the planted state switches.

    w10 None means the zero chain ([x1-0x298] is null).  An int means
    the pointer chain with that word at [record+0x1214].  ctx selects
    the pattern or the all-zero context.  chain picks the planted
    pointer chain shape.  rets picks the mock return regime.
    """
    return dict(x0=x0, x1=x1, x2=x2, mode=mode, w10=w10, ctx=ctx,
                chain=chain, rets=rets)


# Every precondition rejection: (name, scenario, w10 marker, final x9).
# x9 keeps the last constant the failed compare loaded, so each row
# pins the exact compare that rejected the input.
FAILURE_SCENARIOS = [
    ('x0_below_the_window', _sc(x0=CTX_VA - 8), MARK_X0, 0xA037D68B8),
    ('x0_at_the_window_end', _sc(x0=CTX_END), MARK_X0, 0xA037D9420),
    ('x1_not_the_magic', _sc(x1=X1_MAGIC + 4), MARK_X1, X1_MAGIC),
    ('x2_below_the_low_window', _sc(x2=0x9FFFF000), MARK_X2, 0xA0000000),
    ('x2_at_the_low_window_end', _sc(x2=0xA0600000), MARK_X2, 0xA0600000),
    ('x2_above_the_low_window', _sc(x2=0xA1000000), MARK_X2, 0xA0600000),
    ('x2_at_the_high_window_end', _sc(x2=0x1000000000), MARK_X2,
     0x1000000000),
    ('x2_low_unaligned', _sc(x2=OUT_VA + 4), MARK_X2, 0xA0600000),
    ('x2_high_unaligned', _sc(x2=OUT_HIGH_VA + 4), MARK_X2, 0x1000000000),
    ('chain_root_null', _sc(chain='root_null'), MARK_CHAIN, 0),
    ('chain_root_out_of_window', _sc(chain='root_huge'), MARK_CHAIN,
     0x1000000000),
    ('chain_mid_null', _sc(chain='mid_null'), MARK_CHAIN, 0),
    ('chain_mid_out_of_window', _sc(chain='mid_huge'), MARK_CHAIN,
     0x1000000000),
    ('chain_mode_word_rejected', _sc(chain='mode_wrong'), MARK_CHAIN, P2_VA),
]

W10_PTR_VALUE = 0x0B0C0D0E

# The success shapes: both mode legs, the w10 pointer chain, the
# all-zero context, the high output window, and zero mock returns.
SUCCESS_SCENARIOS = [
    ('photo_mode_pattern_context', _sc()),
    ('video_mode_pattern_context', _sc(mode=VIDEO_MODE)),
    ('w10_pointer_chain', _sc(w10=W10_PTR_VALUE)),
    ('zero_context', _sc(ctx='zero')),
    ('high_window_output', _sc(x2=OUT_HIGH_VA)),
    ('zero_mock_returns', _sc(rets='zero')),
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
class SpafShimDiffTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        # Pre-pin path: no resources/compiled.json entry exists for the
        # unit until Task 13, so compile straight from the SPECS source.
        code, observed = compiled.compile_unit('spaf-arena', CLANG)
        cls.code = bytes(code)
        cls.shim = int(observed['symbols']['spaf_shim']['va'], 16)
        # The native image: the unit at +0, zero padding up to the
        # slice's VA, then the carried slice at that VA.  One blob, so
        # the unit's pages and the slice's pages stay disjoint inside
        # one Lab and the slice lands at exactly 0x401E4500.
        pad = SLICE_VA - (UNIT_BASE + len(cls.code))
        assert pad >= 0, 'unit overruns the 0x500 window the slice needs'
        cls.blob = cls.code + bytes(pad) + SLICE.read_bytes()

    # -- shared state ---------------------------------------------------

    def mount_state(self, lab, sc):
        """Map the scenario state pages into one Lab.

        The context page carries the pattern (or zeros), the engine
        page its pattern, the x1 magic page the w10 chain root, the
        chain pages the pointer chain with the mode word, the output
        buffer starts zeroed, and the flag page stays zero for the
        slice's absolute writes.
        """
        ctx = (bytes(CTX_END - CTX_VA) if sc['ctx'] == 'zero' else
               bytes(ctx_byte(i) for i in range(CTX_END - CTX_VA)))
        lab.map(CTX_VA, ctx)
        engine = bytes(engine_page_byte(i) for i in range(0x1000))
        lab.map(ENGINE_PAGE, engine)

        magic = bytearray(0x1000)
        if sc['w10'] is not None:
            struct.pack_into('<Q', magic,
                             W10_SRC - (W10_SRC & -0x1000), W10_REC)
        lab.map(W10_SRC & -0x1000, bytes(magic))
        if sc['w10'] is not None:
            rec = bytearray(0x2000)
            struct.pack_into('<I', rec, 0x1214, sc['w10'])
            lab.map(W10_REC, bytes(rec))

        root = bytearray(0x1000)
        p1 = bytearray(0x1000)
        p2 = bytearray(0x1000)
        if sc['chain'] == 'ok':
            struct.pack_into('<Q', root,
                             CHAIN_ROOT - (CHAIN_ROOT & -0x1000), P1_VA)
            struct.pack_into('<Q', p1, 0x9E0, P2_VA)
            struct.pack_into('<I', p2, 0x58, sc['mode'])
        elif sc['chain'] == 'root_huge':
            struct.pack_into('<Q', root,
                             CHAIN_ROOT - (CHAIN_ROOT & -0x1000),
                             0x1000000000)
        elif sc['chain'] == 'mid_null':
            struct.pack_into('<Q', root,
                             CHAIN_ROOT - (CHAIN_ROOT & -0x1000), P1_VA)
        elif sc['chain'] == 'mid_huge':
            struct.pack_into('<Q', root,
                             CHAIN_ROOT - (CHAIN_ROOT & -0x1000), P1_VA)
            struct.pack_into('<Q', p1, 0x9E0, 0x1000000000)
        elif sc['chain'] == 'mode_wrong':
            struct.pack_into('<Q', root,
                             CHAIN_ROOT - (CHAIN_ROOT & -0x1000), P1_VA)
            struct.pack_into('<Q', p1, 0x9E0, P2_VA)
            struct.pack_into('<I', p2, 0x58, 2)
        lab.map(CHAIN_ROOT & -0x1000, bytes(root))
        lab.map(P1_VA, bytes(p1))
        lab.map(P2_VA, bytes(p2))

        lab.map(sc['x2'], bytes(0x2000))
        lab.map(FLAG_PAGE, bytes(0x1000))

    def mount_mocks(self, lab, sc):
        """Stand in for the ten stock functions the slice calls."""
        for va, name in SLICE_CALLEES:
            ret = (0 if sc['rets'] == 'zero'
                   else LIVE_RET + (va & 0xFFF))
            lab.mock(va, name, ret)

    def make_lab(self, sc, native):
        """One Lab with its code and the scenario state mounted."""
        lab = Lab()
        if native:
            lab.map(UNIT_BASE, self.blob)
        else:
            lab.map(UNIT_BASE, ARENA.read_bytes())
        self.mount_state(lab, sc)
        self.mount_mocks(lab, sc)
        lab.map(STACK_PLANT, bytes(0x3000))
        return lab

    def run_pair(self, sc):
        """Run the oracle shim and the unit shim with one input.

        Both Labs carry the real Z9 slice at 0x401E4500, so the slice
        executes for real on both sides and its effects join the
        comparison.  The entry sp plants the whole 0x870 frame on
        recorded pages, and the frame canaries make the spills and the
        epilogue restores unambiguous.
        """
        labs = [self.make_lab(sc, native) for native in (False, True)]
        regs = dict(x0=sc['x0'], x1=sc['x1'], x2=sc['x2'], sp=ENTRY_SP,
                    **FRAME_CANARIES)
        return (labs[0].call(UNIT_BASE, **regs),
                labs[1].call(self.shim, **regs))

    # -- placement and bytes ---------------------------------------------

    def test_unit_entries_fit_the_window(self):
        # Task 10 encodes the absolute bl target 0x401E4000 at
        # 0x40DFF688, so the entry symbol must sit exactly at the SPECS
        # base, and the unit must fit the 0x500 window the carried
        # slice starts at.
        self.assertEqual(self.shim, UNIT_BASE)
        self.assertLessEqual(UNIT_BASE + len(self.code), UNIT_LIMIT)
        self.assertEqual(len(self.code), SHIM_LEN)

    def test_unit_bytes_match_the_oracle_shim(self):
        # The strongest pin: the unit sits at the oracle's own base
        # with the same instruction sequence, the same constants and
        # the same branch targets, so every 4-byte word must match the
        # oracle shim.  A deviating encoding, a changed constant or a
        # moved instruction fails here before any run starts.
        oracle = ARENA.read_bytes()[:SHIM_LEN]
        for off in range(0, SHIM_LEN, 4):
            self.assertEqual(self.code[off:off + 4], oracle[off:off + 4],
                             'shim word at +%#x differs from the oracle'
                             % off)

    # -- the failure fallback --------------------------------------------

    def test_shim_failure_fallback(self):
        # Every broken precondition: the run ends as a branch out to
        # the original producer 0x40E236B0 (the Lab classifies the
        # unmapped fetch as exit 'branch'), the marker in w10 names the
        # failed check, x9 keeps the last compare constant, x15 still
        # carries the engine base, the arguments pass through
        # untouched (the producer sees exactly the caller's x0..x2),
        # and nothing is called or stored: no frame was built.
        for name, sc, marker, x9 in FAILURE_SCENARIOS:
            with self.subTest(name):
                oracle, native = self.run_pair(sc)
                for result in (oracle, native):
                    self.assertEqual(result.exit, 'branch')
                    self.assertEqual(result.branch_target, FALLBACK_VA)
                    self.assertEqual(result.calls, [])
                    self.assertEqual(result.stores, [])
                    self.assertEqual(result.regs['x10'], marker)
                    self.assertEqual(result.regs['x9'], x9)
                    self.assertEqual(result.regs['x15'], ENGINE_VA)
                    self.assertEqual(result.regs['x0'], sc['x0'])
                    self.assertEqual(result.regs['x1'], sc['x1'])
                    self.assertEqual(result.regs['x2'], sc['x2'])
                    self.assertEqual(result.regs['x30'], SENTINEL_VA)
                    self.assertEqual(result.regs['sp'], ENTRY_SP)
                assert_same(oracle, native)

    # -- the success path ------------------------------------------------

    def expected_frame_stores(self):
        """The nine spill words: x19..x26 then the caller's x30."""
        return [(SPILL_BASE + 8 * i, 8, canary) for i, canary in enumerate(
            (X19_CANARY, X20_CANARY, X21_CANARY, X22_CANARY, X23_CANARY,
             X24_CANARY, X25_CANARY, X26_CANARY, SENTINEL_VA))]

    def expected_request_build(self, sc, slot, src):
        """One box's build stores: the context bytes in slot order.

        The first memcpy writes the context's 0x100 B into the request
        slot one byte at a time, in order.  With the zero context the
        same records carry zeros.  The slice writes nothing into the
        box slots, so each slot's filtered stream is exactly its copy.
        """
        zero = sc['ctx'] == 'zero'
        return [(REQ_VA + slot + i, 1, 0 if zero else ctx_byte(src + i))
                for i in range(0x100)]

    def expected_record_build(self, sc):
        """The 0xC B record copy into the request tail."""
        base = CTX_END - RECORD_LEN - CTX_VA
        return [(REQ_VA + RECORD_SLOT + i, 1,
                 ctx_byte(base + i) if sc['ctx'] == 'pattern' else 0)
                for i in range(RECORD_LEN)]

    def expected_record_writeback(self, sc):
        """The 0xC B record writeback to its context address."""
        base = CTX_END - RECORD_LEN - CTX_VA
        return [(RECORD_VA + i, 1,
                 ctx_byte(base + i) if sc['ctx'] == 'pattern' else 0)
                for i in range(RECORD_LEN)]

    def expected_box_writeback(self, sc):
        """The seven box writebacks: the pattern bytes return home."""
        stores = []
        for src in BOX_SOURCES:
            stores += [(CTX_VA + src + i, 1,
                        ctx_byte(src + i) if sc['ctx'] == 'pattern' else 0)
                       for i in range(0x100)]
        return stores

    def expected_scratch_save(self, sc):
        """The engine state save into the frame scratch.

        The w10 word lands at scratch+0x24 (the zero chain stores 0),
        then the 0x24 B copy, the four engine words (destinations
        scratch+0x28..0x34, sources engine+0x24..0x30) and the 0x20 B
        copy, in that order.  The save fully precedes the slice call,
        so the slice's own scratch writes (its engine updates) follow
        these records in the stream.
        """
        w10 = 0 if sc['w10'] is None else sc['w10']
        stores = [(SCRATCH_VA + 0x24, 4, w10)]
        stores += [(SCRATCH_VA + i, 1, engine_byte(i))
                   for i in range(0x24)]
        stores += [(SCRATCH_VA + 0x28 + 4 * k, 4, engine_word(0x24 + 4 * k))
                   for k in range(4)]
        stores += [(SCRATCH_VA + 0x38 + i, 1, engine_byte(0x38 + i))
                   for i in range(0x20)]
        return stores

    def expected_engine_restore(self):
        """The engine state restore: the save replayed with the slice's
        updates.

        The two byte-copy tails return the pattern bytes (the slice
        does not touch them), so their records pin fully.  Of the four
        word records at engine+0x24..0x30 the slice updates only the
        middle two (engine+0x28 and engine+0x2C): the outer two
        (engine+0x24 and engine+0x30) return the page pattern, so they
        pin fully too.  The middle pair's values are the slice's
        output read back from the scratch: those carry the None
        wildcard here, and assert_same compares them between the two
        Labs.
        """
        stores = [(ENGINE_VA + i, 1, engine_byte(i)) for i in range(0x24)]
        stores += [(ENGINE_VA + 0x24, 4, engine_word(0x24)),
                   (ENGINE_VA + 0x28, 4, None),
                   (ENGINE_VA + 0x2C, 4, None),
                   (ENGINE_VA + 0x30, 4, engine_word(0x30))]
        stores += [(ENGINE_VA + 0x38 + i, 1, engine_byte(0x38 + i))
                   for i in range(0x20)]
        return stores

    def assert_store_records(self, got, expected, what):
        """Compare recorded stores against expected records.

        A None value in an expected record means the value is not
        pinned here (the slice's output flows through that slot), only
        the address, the width and the order are.
        """
        self.assertEqual(len(got), len(expected),
                         '%s: store record count differs' % what)
        for record, want in zip(got, expected):
            self.assertEqual(record[0], want[0],
                             '%s: store address differs' % what)
            self.assertEqual(record[1], want[1],
                             '%s: store width differs' % what)
            if want[2] is not None:
                self.assertEqual(record[2], want[2],
                                 '%s: store value differs' % what)

    def stores_between(self, result, lo, hi):
        """The recorded stores whose address falls in [lo, hi), in order."""
        return [s for s in result.stores if lo <= s[0] < hi]

    def assert_success_contract(self, result, sc):
        """The success-path contract: calls, frame, copies, registers.

        The pinned store sub-lists cover the frame spills, the first
        request box build, the 0xC B record build and writeback, the
        seven box writebacks, the scratch save (the prefix before the
        slice's own writes) and the engine restore.  The slice's own
        writes (its request word updates, the flag bytes, the magic
        page words, its engine updates) stay in the compared stream of
        assert_same.
        """
        self.assertEqual(result.exit, 'return')
        self.assertEqual(result.regs['x30'], SENTINEL_VA)
        self.assertEqual(result.regs['sp'], ENTRY_SP)
        self.assertEqual(result.regs['x15'], ENGINE_VA)
        # The slice ran for real: it called two of the ten mocks (the
        # exact argument values join the assert_same comparison).
        self.assertEqual([name for name, _ in result.calls],
                         ['fn_40e116e8', 'fn_40dfe988'])
        # The last memcpy of the writeback leaves its post-index state
        # in x0/x1/x2: the engine tail and its scratch mirror, and a
        # zero count.
        self.assertEqual(result.regs['x0'], ENGINE_VA + 0x58)
        self.assertEqual(result.regs['x1'], SCRATCH_VA + 0x58)
        self.assertEqual(result.regs['x2'], 0)
        self.assertEqual(
            self.stores_between(result, SPILL_BASE, SPILL_BASE + 0x48),
            self.expected_frame_stores())
        for slot, src in zip(BOX_SLOTS, BOX_SOURCES):
            self.assertEqual(
                self.stores_between(result, REQ_VA + slot,
                                    REQ_VA + slot + 0x100),
                self.expected_request_build(sc, slot, src))
        self.assertEqual(
            self.stores_between(result, REQ_VA + RECORD_SLOT,
                                REQ_VA + RECORD_SLOT + RECORD_LEN),
            self.expected_record_build(sc))
        self.assertEqual(
            self.stores_between(result, RECORD_VA, RECORD_VA + RECORD_LEN),
            self.expected_record_writeback(sc))
        self.assertEqual(
            self.stores_between(result, CTX_VA, CTX_VA + 0x710),
            self.expected_box_writeback(sc))
        # The save is the 73 records before the slice's own scratch
        # writes join the stream.
        save = self.stores_between(result, SCRATCH_VA, SCRATCH_VA + 0x58)
        self.assertGreaterEqual(len(save), 73)
        self.assert_store_records(save[:73], self.expected_scratch_save(sc),
                                  'the scratch save')
        self.assert_store_records(
            self.stores_between(result, ENGINE_VA, ENGINE_VA + 0x58),
            self.expected_engine_restore(), 'the engine restore')
        # The spill canaries survive the round trip: all eight frame
        # registers, not a sample of two.
        for reg, canary in FRAME_CANARIES.items():
            self.assertEqual(result.regs[reg], canary)

    def test_shim_success_path(self):
        # The success shapes: the request is built, the real slice
        # runs, the writeback replays the build, and the frame round
        # trip ends at the caller's x30 with sp restored.  The store
        # sub-lists above pin the copy table (a wrong slot offset, a
        # dropped copy or a wrong size all fail them), and assert_same
        # compares the whole stream, including the slice's own writes.
        for name, sc in SUCCESS_SCENARIOS:
            with self.subTest(name):
                oracle, native = self.run_pair(sc)
                for result in (oracle, native):
                    self.assert_success_contract(result, sc)
                assert_same(oracle, native)


if __name__ == '__main__':
    unittest.main(verbosity=2)
