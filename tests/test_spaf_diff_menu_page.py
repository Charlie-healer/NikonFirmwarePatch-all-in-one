#!/usr/bin/env python3
"""Differential proof of the spaf-menu page machinery against the tail oracle.

The page machinery is the Task 7 half of the spaf-menu unit: the two
checkbox page entries, the two empty callbacks, the row fill as a global
entry, and the span-31 refresh wrapper.  In the composed v36-lite tail
region (z8spaf/data/oracle/tail-region.bin, 9,156 B at VA
0x40F41028..0x40F433EC) it lives in three places: the entry-handler island
0x40F41338..0x40F41394 (the photo entry at 0x40F41338, the video entry at
0x40F41360, the empty callbacks at 0x40F41388 and 0x40F4138C), the row fill
0x40F41394..0x40F4143C (translated in Task 6 as a local symbol, global
since this task), and the refresh wrapper 0x40F41520..0x40F4164C (the
300 B right after the toggle island's five-qword literal pool).

The original control flow (the disassembly conclusions, full listings in
z8spaf/src/menu.S): a page entry keeps a 0x10 frame holding x19 and the
caller's x30, moves the incoming page context from x0 to x19, calls the
page dispatcher 0x403B0048 through a register call (movz/movk x16 then
blr) with w1 = 0x350E (photo) or 0x3510 (video), restores the context into
x0 and calls the fill; the fill's own gates (page kind 0x1AB/0x1B1) then
decide whether any row is built, and the dispatch return value is
discarded.  The empty callbacks are a bare ret and a mov w0,#1; ret.  The
refresh wrapper keeps a 0x20 frame, calls 0x40518D90 first and returns
that call's result through x20, then -- only for a non-null context whose
page kind halfword [x19+2] equals 0x17E -- runs four row lookups 0x4050A6F0
with the argument pairs (0x33A5, 0x4BAA), (0x33A5, 0x4BA7), (0x31F3,
0x4BAA), (0x31F3, 0x4BA7): each 0x4BAA hit runs the text call 0x403F645C
(0xD8B or 0xD97) and the state call 0x403F6254 (0x4000, 0x45 or 0x4B) on
the row handle, each 0x4BA7 hit runs the state clear 0x403F17F0 (0, 0);
every stock call is a register call whose final x16 survives into the
caller, and every return except the first call's is discarded.

Five test groups, all differential (the original islands at their VAs in a
tail-region Lab versus the compiled unit entries at the SPECS base,
identical inputs, assert_same).  test_page_entry_photo and
test_page_entry_video enter the page entries 0x10 above a planted page at
0x7E001000 (the page one above the Lab stack page, the Task 6 technique:
the entry's x19/x30 spills land on that page and become recorded stores,
pinning the 0x10 frame and the saved pair) and pin the dispatch id, the
fill's row build and checkbox stores, and the skip shape when the fill's
page-kind gate rejects the context.  test_fill_states calls the fill
directly (legal since the globalization) for both kinds, the all-on,
all-off and mixed masks, an off-by-one kind and a null context.
test_empty_callbacks pins the two trivial callbacks.  test_refresh_wrapper
runs the null-context, wrong-page (including the off-by-one 0x17F),
all-miss and all-hit shapes with pinned call sequences -- the negative
controls: a dropped call, a wrong message id or a wrong page constant all
fail the expected lists.  test_refresh_wrapper_frame_stores enters the
wrapper 0x20 above the planted page so all four frame words become
recorded stores.

The lookup mock returns one fixed value, so the four lookups of a single
run either all hit or all miss; both cbz directions of every lookup are
covered across the two shapes, and the code between the lookups is
straight line, so the mixed shapes follow from the instruction-for-
instruction translation and need no separate oracle run.

The unit has no resources pin yet (Task 13 freezes the recipe), so the
compile goes through the maintainer primitive compiled.compile_unit
directly, the pre-pin path.  A placement test pins the contract Task 10
depends on: the six new global entries sit inside the SPECS window
0x401AA000..0x401B2000 (spaf-menu entries are not offset-pinned).

Needs unicorn and the aarch64 clang.  On a host without a system unicorn,
run through:
uv run --with unicorn python3 -B tests/test_spaf_diff_menu_page.py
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
ENTRY_PHOTO_VA = 0x40F41338  # the oracle photo page entry: 40 B
ENTRY_VIDEO_VA = 0x40F41360  # the oracle video page entry: 40 B
CB_RET_VA = 0x40F41388      # the oracle empty callback: a bare ret
CB_ONE_VA = 0x40F4138C      # the oracle one callback: mov w0,#1; ret
FILL_VA = 0x40F41394        # the oracle row fill: 168 B to 0x40F4143C
WRAP_VA = 0x40F41520        # the oracle refresh wrapper: 300 B to 0x40F4164C
UNIT_BASE = 0x401AA000      # SPECS asm_base: where the compiled unit sits
UNIT_LIMIT = 0x401B2000     # SPECS limit: the unit's reserved window

# The stock functions the Labs mock: the page dispatcher and the fill's row
# build for the page entries, the wrapper's first refresh, the row lookup
# and the three row mutators for the refresh wrapper.
DISPATCH_VA = 0x403B0048
ROW_BUILD_VA = 0x40511CE8
WRAP_FIRST_VA = 0x40518D90
LOOKUP_VA = 0x4050A6F0
TEXT_VA = 0x403F645C
SET_VA = 0x403F6254
CLEAR_VA = 0x403F17F0

# The page dispatcher's w1 argument: the photo page entry passes 0x350E,
# the video page entry 0x3510 (the disassembly, not the page kind word).
PHOTO_PAGE_ID = 0x350E
VIDEO_PAGE_ID = 0x3510

# The mask record the fill reads (the gates and the toggle flip it): the
# photo mask at +4, the video mask at +8.
MASK_BASE = 0xA03D49D04
MASK_PAGE = MASK_BASE & -0x1000      # 0xA03D49000
MASK_OFF = MASK_BASE - MASK_PAGE     # 0xD04

# The checkbox array the fill rewrites (0xA032F9B70 + 0x94).
CHECKBOX_VA = 0xA032F9C04
CHECKBOX_PAGE = CHECKBOX_VA & -0x1000

# The bit/compare tables in span 27, synthetic single-bit rows so the
# checkbox derivation is unambiguous (the same tables as the toggle test).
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

PHOTO_KIND = 0x1AB          # the photo checkbox page kind
VIDEO_KIND = 0x1B1          # the video checkbox page kind
WRAP_PAGE_KIND = 0x17E      # the span-31 page the wrapper serves
FILL_MSG_ID = 0x25          # the fill's row build argument 1

# The wrapper's lookup arguments: the first pair asks with message 0x33A5,
# the second pair with 0x31F3; the w2 word 0x4BAA selects the rows that
# get the text and state pair, 0x4BA7 the rows that get the state clear.
LOOKUP_MSG_FIRST = 0x33A5
LOOKUP_MSG_SECOND = 0x31F3
TEXT_ROW_ARG = 0x4BAA
CLEAR_ROW_ARG = 0x4BA7
TEXT_MSG_FIRST = 0xD8B      # the first text block's message id
TEXT_MSG_SECOND = 0xD97     # the second text block's message id
SET_STATE_WORD = 0x4000     # the state call's w1
SET_ARG_FIRST = 0x45        # the first state call's w2
SET_ARG_SECOND = 0x4B       # the second state call's w2

# The page context: the page entries take it in x0 (mov x19, x0) and the
# fill reads the page kind halfword at +2 -- the documented offset.
PAGECTX_VA = 0x50001000

# The Lab's fixed geometry (z8spaf.diff): every call starts with sp at the
# first byte past the Lab's own stack page and x30 at the sentinel.  The
# page one above the Lab stack page (0x7E001000, the same address as that
# default sp -- one name for it in this file, STACK_TOP) is planted as
# data: entering a frame-pusher 0x10 or 0x20 above it turns its spills
# into recorded stores.  The fill's own 0x30 frame stays inside the Lab
# stack page however the entries are entered.
STACK_TOP = 0x7E001000
SENTINEL_VA = 0x7E100000

# Mock return values: distinctive, so a call whose return leaks into a
# register it must not reach fails a pin.
DISPATCH_RET = 0xD15E0001
ROW_BUILD_RET = 0x5EEC0001
FIRST_RET = 0x5EED0002      # the wrapper's own return value
LOOKUP_HIT = 0xAAAA0002     # a row handle the wrapper would act on
TEXT_RET = 0x7E770001
SET_RET = 0x7E770002
CLEAR_RET = 0x7E770003

# Canary registers the flows must preserve on their skip paths.
X0_CANARY = 0x9999ABCD
X1_CANARY = 0x11112222
X2_CANARY = 0x22224444
X3_CANARY = 0x33336666
X19_CANARY = 0x44448888
X20_CANARY = 0x55559999
X21_CANARY = 0x66667777


def _sc(kind, photo=0x5F0, video=0x6F0, x0=PAGECTX_VA, hit=False):
    """One scenario: the context kind, the mask pair and the switches.

    photo/video default to the seeded mask defaults (the gate unit's
    0x5F0/0x6F0).  hit selects the lookup mock's return for the wrapper
    runs: LOOKUP_HIT when set, zero (a miss) when clear.
    """
    return dict(kind=kind, photo=photo, video=video, x0=x0, hit=hit)


def fill_taken(sc):
    """Does the fill run past its gates for this scenario?

    A transcription of the 0x40F41394 gates: a null context or a page kind
    other than 0x1AB/0x1B1 skips to the epilogue.
    """
    if sc['x0'] == 0:
        return False
    return sc['kind'] in (PHOTO_KIND, VIDEO_KIND)


def _tables(sc):
    """The effective (count, bits, compare values, compare VA)."""
    if sc['kind'] == PHOTO_KIND:
        return PHOTO_COUNT, PHOTO_BITS, PHOTO_CMP, PHOTO_CMP_VA
    return VIDEO_COUNT, VIDEO_BITS, VIDEO_CMP, VIDEO_CMP_VA


# The photo entry matrix: the seeded default masks, both checkbox
# extremes, and a context whose kind the fill's gate rejects (the entry
# itself does not gate -- the dispatcher still runs).
ENTRY_PHOTO_SCENARIOS = [
    ('photo_default_masks', _sc(PHOTO_KIND)),
    ('photo_all_on', _sc(PHOTO_KIND, photo=0x3FF)),
    ('photo_all_off', _sc(PHOTO_KIND, photo=0)),
    ('photo_unknown_kind_skips_fill', _sc(0x199)),
]

ENTRY_VIDEO_SCENARIOS = [
    ('video_partial', _sc(VIDEO_KIND, video=0x30000)),
    ('video_all_on', _sc(VIDEO_KIND, video=0x1F0000)),
    ('video_all_off', _sc(VIDEO_KIND, video=0)),
]

# The direct fill matrix: both kinds, every checkbox shape, the off-by-one
# kind 0x1AC (a cmp #0x1ac typo would accept it; the oracle rejects it)
# and the null context.
FILL_SCENARIOS = [
    ('photo_default_masks', _sc(PHOTO_KIND)),
    ('photo_all_on', _sc(PHOTO_KIND, photo=0x3FF)),
    ('photo_mixed', _sc(PHOTO_KIND, photo=0x55A)),
    ('photo_all_off', _sc(PHOTO_KIND, photo=0)),
    ('video_partial', _sc(VIDEO_KIND, video=0x30000)),
    ('video_all_on', _sc(VIDEO_KIND, video=0x1F0000)),
    ('photo_off_by_one_kind_1ac', _sc(0x1AC)),
    ('null_context_skips', _sc(VIDEO_KIND, x0=0)),
]

# The wrapper matrix: the served page with every lookup hitting and every
# lookup missing, two wrong page kinds (the photo page and the off-by-one
# 0x17F -- a cmp #0x17f typo would accept it; the oracle rejects it), and
# the null context.
WRAP_SCENARIOS = [
    ('page_17e_all_hits', _sc(WRAP_PAGE_KIND, hit=True)),
    ('page_17e_all_misses', _sc(WRAP_PAGE_KIND, hit=False)),
    ('wrong_page_1ab_skips_lookups', _sc(PHOTO_KIND, hit=True)),
    ('off_by_one_page_17f_skips_lookups', _sc(0x17F, hit=True)),
    ('null_context_skips_all', _sc(WRAP_PAGE_KIND, x0=0, hit=True)),
]

WRAP_FRAME_SC = _sc(WRAP_PAGE_KIND, hit=True)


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
class SpafMenuPageDiffTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        # Pre-pin path: no resources/compiled.json entry exists for the
        # unit until Task 13, so compile straight from the SPECS source.
        code, observed = compiled.compile_unit('spaf-menu', CLANG)
        cls.code = bytes(code)
        cls.entry_photo = int(
            observed['symbols']['spaf_page_entry_photo']['va'], 16)
        cls.entry_video = int(
            observed['symbols']['spaf_page_entry_video']['va'], 16)
        cls.cb_ret = int(observed['symbols']['spaf_cb_ret']['va'], 16)
        cls.cb_one = int(observed['symbols']['spaf_cb_one']['va'], 16)
        cls.fill = int(observed['symbols']['spaf_fill']['va'], 16)
        cls.wrapper = int(
            observed['symbols']['spaf_refresh_wrapper']['va'], 16)

    # -- shared state ---------------------------------------------------

    def map_page_state(self, lab, sc):
        """Map the scenario state pages into one Lab.

        The context page carries the page kind halfword at +2, the tables
        page the four synthetic tables, the mask page the scenario masks,
        and the checkbox page starts zeroed for the fill to rewrite.
        """
        ctx = bytearray(0x1000)
        struct.pack_into('<H', ctx, 0x02, sc['kind'])
        lab.map(PAGECTX_VA, bytes(ctx))
        tables = bytearray(0x1000)
        for va, values in ((PHOTO_CMP_VA, PHOTO_CMP),
                           (PHOTO_BITS_VA, PHOTO_BITS),
                           (VIDEO_CMP_VA, VIDEO_CMP),
                           (VIDEO_BITS_VA, VIDEO_BITS)):
            for i, value in enumerate(values):
                struct.pack_into('<I', tables, va - TABLES_PAGE + 4 * i, value)
        lab.map(TABLES_PAGE, bytes(tables))
        mask = bytearray(0x1000)
        struct.pack_into('<I', mask, MASK_OFF + 4, sc['photo'])
        struct.pack_into('<I', mask, MASK_OFF + 8, sc['video'])
        lab.map(MASK_PAGE, bytes(mask))
        lab.map(CHECKBOX_PAGE, bytes(0x1000))

    def mount_wrap_mocks(self, lab, hit):
        """Stand in for the five stock functions the wrapper calls."""
        for va, name, ret in ((WRAP_FIRST_VA, 'first', FIRST_RET),
                              (LOOKUP_VA, 'lookup',
                               LOOKUP_HIT if hit else 0),
                              (TEXT_VA, 'text', TEXT_RET),
                              (SET_VA, 'set', SET_RET),
                              (CLEAR_VA, 'clear', CLEAR_RET)):
            lab.mock(va, name, ret)

    def make_lab(self, sc, native):
        """One Lab with its code and the fill's scenario state mounted."""
        lab = Lab()
        if native:
            lab.map(UNIT_BASE, self.code)
        else:
            lab.map(TAIL_VA, TAIL.read_bytes())
        self.map_page_state(lab, sc)
        return lab

    # -- the page entries -----------------------------------------------

    def run_entry_pair(self, sc, oracle_va, native_va):
        """Run the oracle page entry and the unit entry with one input.

        The entry keeps a 0x10 frame, so the call enters 0x10 above the
        planted page at STACK_TOP (the page one above the Lab stack page):
        the entry's x19/x30 spills land on that page and become recorded
        stores, while the fill's deeper 0x30 frame stays inside the Lab
        stack page.  x19 enters as a canary so the spill word and the
        epilogue's restore are both pinned.
        """
        labs = []
        for native in (False, True):
            lab = self.make_lab(sc, native)
            lab.mock(DISPATCH_VA, 'dispatch', DISPATCH_RET)
            lab.mock(ROW_BUILD_VA, 'row_build', ROW_BUILD_RET)
            lab.map(STACK_TOP, bytes(0x1000))
            labs.append(lab)
        regs = dict(x0=sc['x0'], sp=STACK_TOP + 0x10, x19=X19_CANARY,
                    x1=X1_CANARY, x2=X2_CANARY, x3=X3_CANARY)
        return (labs[0].call(oracle_va, **regs),
                labs[1].call(native_va, **regs))

    def expected_entry_calls(self, sc, page_id):
        """The mock sequence the page entry produces.

        The dispatcher always runs (the entry does not gate the context),
        the fill's row build only when the fill's own gates pass.  The
        page id here is the w1 immediate: a translation that swapped the
        photo and video ids, or got one wrong, fails this list.
        """
        calls = [('dispatch', [sc['x0'], page_id, X2_CANARY, X3_CANARY,
                               0, 0, 0, 0])]
        if fill_taken(sc):
            count, _, _, cmp_va = _tables(sc)
            calls.append(('row_build', [sc['x0'], FILL_MSG_ID, count,
                                        cmp_va, 0, 0, 0, 0]))
        return calls

    def expected_entry_stores(self, sc):
        """The recorded stores: the entry's two spills, then the fill's."""
        stores = [(STACK_TOP, 8, X19_CANARY),
                  (STACK_TOP + 8, 8, SENTINEL_VA)]
        if fill_taken(sc):
            count, bits, _, _ = _tables(sc)
            mask = sc['photo'] if sc['kind'] == PHOTO_KIND else sc['video']
            for i in range(count):
                stores.append((CHECKBOX_VA + 4 * i, 4,
                               1 if mask & bits[i] else 0))
        return stores

    def assert_entry_contract(self, result, sc, page_id):
        """The page-entry contract: the calls, the stores, the state."""
        self.assertEqual(result.calls, self.expected_entry_calls(sc, page_id))
        self.assertEqual(result.stores, self.expected_entry_stores(sc))
        self.assertEqual(result.exit, 'return')
        self.assertEqual(result.regs['x30'], SENTINEL_VA)
        self.assertEqual(result.regs['sp'], STACK_TOP + 0x10)
        self.assertEqual(result.regs['x19'], X19_CANARY)
        self.assertEqual(result.regs['x8'], sc['kind'])
        # The last register call pins x16: the fill's row build on the
        # taken path, the dispatcher on the skip path.
        self.assertEqual(result.regs['x16'],
                         ROW_BUILD_VA if fill_taken(sc) else DISPATCH_VA)
        if fill_taken(sc):
            count, _, _, cmp_va = _tables(sc)
            self.assertEqual(result.regs['x0'], ROW_BUILD_RET)
            self.assertEqual(result.regs['x1'], FILL_MSG_ID)
            self.assertEqual(result.regs['x2'], count)
            self.assertEqual(result.regs['x3'], cmp_va)
            self.assertEqual(result.regs['x9'], CHECKBOX_VA + 4 * count)
        else:
            # The dispatch return dies at the entry's mov x0, x19, the
            # fill skips, and the context pointer survives as the final
            # x0 with the dispatch id still in x1.
            self.assertEqual(result.regs['x0'], sc['x0'])
            self.assertEqual(result.regs['x1'], page_id)
            self.assertEqual(result.regs['x2'], X2_CANARY)
            self.assertEqual(result.regs['x3'], X3_CANARY)
            self.assertEqual(result.regs['x9'], MASK_BASE)

    def test_unit_entries_fit_the_window(self):
        # Task 10 points page-data pointer fields and the span-31
        # page-record slot at these six entries, so each must sit inside
        # the SPECS window at a distinct 4-byte-aligned address
        # (spaf-menu entries are not offset-pinned).
        self.assertLessEqual(UNIT_BASE + len(self.code), UNIT_LIMIT)
        seen = set()
        for name, va in (('spaf_page_entry_photo', self.entry_photo),
                         ('spaf_page_entry_video', self.entry_video),
                         ('spaf_cb_ret', self.cb_ret),
                         ('spaf_cb_one', self.cb_one),
                         ('spaf_fill', self.fill),
                         ('spaf_refresh_wrapper', self.wrapper)):
            self.assertEqual(va % 4, 0,
                             '%s entry is not branch-aligned' % name)
            self.assertGreaterEqual(va, UNIT_BASE)
            self.assertLess(va, UNIT_BASE + len(self.code))
            self.assertNotIn(va, seen)
            seen.add(va)

    def test_page_entry_photo(self):
        # The photo page entry: dispatch(ctx, 0x350E) first, then the fill
        # with the context restored; the fill's own page-kind gate decides
        # whether rows are built.  The spills and checkbox words are
        # recorded stores, so a wrong frame, a dropped store or a wrong
        # checkbox word all fail here.
        for name, sc in ENTRY_PHOTO_SCENARIOS:
            with self.subTest(name):
                oracle, native = self.run_entry_pair(
                    sc, ENTRY_PHOTO_VA, self.entry_photo)
                for result in (oracle, native):
                    self.assert_entry_contract(result, sc, PHOTO_PAGE_ID)
                assert_same(oracle, native)

    def test_page_entry_video(self):
        # The video page entry: the same shape with the dispatch id 0x3510
        # and the video tables and count behind the fill.
        for name, sc in ENTRY_VIDEO_SCENARIOS:
            with self.subTest(name):
                oracle, native = self.run_entry_pair(
                    sc, ENTRY_VIDEO_VA, self.entry_video)
                for result in (oracle, native):
                    self.assert_entry_contract(result, sc, VIDEO_PAGE_ID)
                assert_same(oracle, native)

    # -- the fill, called directly --------------------------------------

    def run_fill_pair(self, sc):
        """Run the oracle fill and the unit's spaf_fill directly.

        spaf_fill is a global entry since this task, so the direct call is
        legal; the call uses the Lab's default sp, keeping the fill's
        spills inside the Lab stack page (Task 6's differential already
        covers the fill through the toggle flow).
        """
        labs = []
        for native in (False, True):
            lab = self.make_lab(sc, native)
            lab.mock(ROW_BUILD_VA, 'row_build', ROW_BUILD_RET)
            labs.append(lab)
        regs = dict(x0=sc['x0'], x1=X1_CANARY, x2=X2_CANARY)
        return (labs[0].call(FILL_VA, **regs),
                labs[1].call(self.fill, **regs))

    def assert_fill_contract(self, result, sc):
        """The fill's own contract: the checkbox words and the row build."""
        self.assertEqual(result.exit, 'return')
        self.assertEqual(result.regs['x30'], SENTINEL_VA)
        self.assertEqual(result.regs['sp'], STACK_TOP)
        if fill_taken(sc):
            count, bits, _, cmp_va = _tables(sc)
            mask = sc['photo'] if sc['kind'] == PHOTO_KIND else sc['video']
            self.assertEqual(result.calls,
                             [('row_build', [sc['x0'], FILL_MSG_ID, count,
                                             cmp_va, 0, 0, 0, 0])])
            self.assertEqual(result.stores, [
                (CHECKBOX_VA + 4 * i, 4, 1 if mask & bits[i] else 0)
                for i in range(count)])
            self.assertEqual(result.regs['x0'], ROW_BUILD_RET)
            self.assertEqual(result.regs['x1'], FILL_MSG_ID)
            self.assertEqual(result.regs['x2'], count)
            self.assertEqual(result.regs['x3'], cmp_va)
            self.assertEqual(result.regs['x8'], sc['kind'])
            # The movz/movk chain leaves the checkbox base plus one word
            # per row in x9.
            self.assertEqual(result.regs['x9'], CHECKBOX_VA + 4 * count)
            self.assertEqual(result.regs['x16'], ROW_BUILD_VA)
        else:
            # The gates: a null context or an unknown kind skips to the
            # epilogue with nothing called, nothing stored and the
            # canaries intact (x9 carries the mask base on the kind
            # path, zero on the null path).
            self.assertEqual(result.calls, [])
            self.assertEqual(result.stores, [])
            self.assertEqual(result.regs['x1'], X1_CANARY)
            self.assertEqual(result.regs['x2'], X2_CANARY)
            self.assertEqual(result.regs['x16'], 0)
            if sc['x0'] == 0:
                self.assertEqual(result.regs['x8'], 0)
                self.assertEqual(result.regs['x9'], 0)
            else:
                self.assertEqual(result.regs['x8'], sc['kind'])
                self.assertEqual(result.regs['x9'], MASK_BASE)

    def test_fill_states(self):
        # The fill, entered directly: every checkbox word follows the mask
        # bit for its row, the row build sees the context, the message id
        # 0x25, the row count and the compare table, and the gates skip
        # the null context and the off-by-one kind.
        for name, sc in FILL_SCENARIOS:
            with self.subTest(name):
                oracle, native = self.run_fill_pair(sc)
                for result in (oracle, native):
                    self.assert_fill_contract(result, sc)
                assert_same(oracle, native)

    # -- the empty callbacks ---------------------------------------------

    def run_cb_pair(self, oracle_va, native_va):
        """Run one oracle callback and its unit translation directly."""
        labs = []
        for native in (False, True):
            lab = Lab()
            if native:
                lab.map(UNIT_BASE, self.code)
            else:
                lab.map(TAIL_VA, TAIL.read_bytes())
            labs.append(lab)
        regs = dict(x0=X0_CANARY, x1=X1_CANARY, x2=X2_CANARY)
        return (labs[0].call(oracle_va, **regs),
                labs[1].call(native_va, **regs))

    def test_empty_callbacks(self):
        # spaf_cb_ret: a bare ret -- nothing called, nothing stored, every
        # register untouched.  spaf_cb_one: mov w0,#1 then ret -- the same
        # with exactly x0 replaced by 1.
        oracle, native = self.run_cb_pair(CB_RET_VA, self.cb_ret)
        for result in (oracle, native):
            self.assertEqual(result.calls, [])
            self.assertEqual(result.stores, [])
            self.assertEqual(result.exit, 'return')
            self.assertEqual(result.regs['x0'], X0_CANARY)
            self.assertEqual(result.regs['x1'], X1_CANARY)
            self.assertEqual(result.regs['x2'], X2_CANARY)
            self.assertEqual(result.regs['x30'], SENTINEL_VA)
            self.assertEqual(result.regs['sp'], STACK_TOP)
        assert_same(oracle, native)
        oracle, native = self.run_cb_pair(CB_ONE_VA, self.cb_one)
        for result in (oracle, native):
            self.assertEqual(result.calls, [])
            self.assertEqual(result.stores, [])
            self.assertEqual(result.exit, 'return')
            self.assertEqual(result.regs['x0'], 1)
            self.assertEqual(result.regs['x1'], X1_CANARY)
            self.assertEqual(result.regs['x2'], X2_CANARY)
            self.assertEqual(result.regs['x30'], SENTINEL_VA)
            self.assertEqual(result.regs['sp'], STACK_TOP)
        assert_same(oracle, native)

    # -- the refresh wrapper ---------------------------------------------

    def run_wrap_pair(self, sc):
        """Run the oracle wrapper and spaf_refresh_wrapper with one input."""
        labs = []
        for native in (False, True):
            lab = Lab()
            if native:
                lab.map(UNIT_BASE, self.code)
            else:
                lab.map(TAIL_VA, TAIL.read_bytes())
            ctx = bytearray(0x1000)
            struct.pack_into('<H', ctx, 0x02, sc['kind'])
            lab.map(PAGECTX_VA, bytes(ctx))
            self.mount_wrap_mocks(lab, sc['hit'])
            labs.append(lab)
        regs = dict(x0=sc['x0'], x1=X1_CANARY, x2=X2_CANARY, x3=X3_CANARY)
        return (labs[0].call(WRAP_VA, **regs),
                labs[1].call(self.wrapper, **regs))

    def expected_wrap_calls(self, sc):
        """The mock sequence the wrapper produces.

        The first call always runs.  The four lookups and their blocks run
        only for a non-null context of page kind 0x17E.  Each 0x4BAA hit
        adds its text and state pair, each 0x4BA7 hit its clear -- the
        exact argument lists are the negative controls: a dropped call, a
        wrong message id or a swapped row argument all fail them.
        """
        calls = [('first', [sc['x0'], X1_CANARY, X2_CANARY, X3_CANARY,
                            0, 0, 0, 0])]
        if sc['x0'] == 0 or sc['kind'] != WRAP_PAGE_KIND:
            return calls
        ctx = sc['x0']
        if not sc['hit']:
            return calls + [
                ('lookup', [ctx, LOOKUP_MSG_FIRST, TEXT_ROW_ARG,
                            X3_CANARY, 0, 0, 0, 0]),
                ('lookup', [ctx, LOOKUP_MSG_FIRST, CLEAR_ROW_ARG,
                            X3_CANARY, 0, 0, 0, 0]),
                ('lookup', [ctx, LOOKUP_MSG_SECOND, TEXT_ROW_ARG,
                            X3_CANARY, 0, 0, 0, 0]),
                ('lookup', [ctx, LOOKUP_MSG_SECOND, CLEAR_ROW_ARG,
                            X3_CANARY, 0, 0, 0, 0]),
            ]
        return calls + [
            ('lookup', [ctx, LOOKUP_MSG_FIRST, TEXT_ROW_ARG,
                        X3_CANARY, 0, 0, 0, 0]),
            # The text call still carries the lookup's w2 in x2; the
            # wrapper only reloads w2 for the state call.
            ('text', [LOOKUP_HIT, TEXT_MSG_FIRST, TEXT_ROW_ARG,
                      X3_CANARY, 0, 0, 0, 0]),
            ('set', [LOOKUP_HIT, SET_STATE_WORD, SET_ARG_FIRST,
                     X3_CANARY, 0, 0, 0, 0]),
            ('lookup', [ctx, LOOKUP_MSG_FIRST, CLEAR_ROW_ARG,
                        X3_CANARY, 0, 0, 0, 0]),
            ('clear', [LOOKUP_HIT, 0, 0, X3_CANARY, 0, 0, 0, 0]),
            ('lookup', [ctx, LOOKUP_MSG_SECOND, TEXT_ROW_ARG,
                        X3_CANARY, 0, 0, 0, 0]),
            ('text', [LOOKUP_HIT, TEXT_MSG_SECOND, TEXT_ROW_ARG,
                      X3_CANARY, 0, 0, 0, 0]),
            ('set', [LOOKUP_HIT, SET_STATE_WORD, SET_ARG_SECOND,
                     X3_CANARY, 0, 0, 0, 0]),
            ('lookup', [ctx, LOOKUP_MSG_SECOND, CLEAR_ROW_ARG,
                        X3_CANARY, 0, 0, 0, 0]),
            ('clear', [LOOKUP_HIT, 0, 0, X3_CANARY, 0, 0, 0, 0]),
        ]

    def assert_wrap_contract(self, result, sc):
        """The wrapper's contract: the calls and the final state."""
        self.assertEqual(result.calls, self.expected_wrap_calls(sc))
        self.assertEqual(result.stores, [])
        self.assertEqual(result.exit, 'return')
        self.assertEqual(result.regs['x0'], FIRST_RET)
        self.assertEqual(result.regs['x30'], SENTINEL_VA)
        self.assertEqual(result.regs['sp'], STACK_TOP)
        if sc['x0'] == 0 or sc['kind'] != WRAP_PAGE_KIND:
            # The gates: the canaries survive and x16 still carries the
            # first call's address.
            self.assertEqual(result.regs['x1'], X1_CANARY)
            self.assertEqual(result.regs['x2'], X2_CANARY)
            self.assertEqual(result.regs['x16'], WRAP_FIRST_VA)
            self.assertEqual(result.regs['x8'],
                             sc['kind'] if sc['x0'] else 0)
            return
        self.assertEqual(result.regs['x8'], WRAP_PAGE_KIND)
        if sc['hit']:
            # The last call was the final clear: x16 carries its address,
            # and its zeroed w1/w2 arguments survive.
            self.assertEqual(result.regs['x1'], 0)
            self.assertEqual(result.regs['x2'], 0)
            self.assertEqual(result.regs['x16'], CLEAR_VA)
        else:
            # The last call was the final lookup: its message and row
            # argument survive in x1/x2.
            self.assertEqual(result.regs['x1'], LOOKUP_MSG_SECOND)
            self.assertEqual(result.regs['x2'], CLEAR_ROW_ARG)
            self.assertEqual(result.regs['x16'], LOOKUP_VA)

    def test_refresh_wrapper(self):
        # The wrapper's differential: the null context, the wrong page
        # (including the off-by-one 0x17F), and the served page with every
        # lookup hitting and every lookup missing, each with the exact
        # call sequence, the final registers and no data stores pinned.
        for name, sc in WRAP_SCENARIOS:
            with self.subTest(name):
                oracle, native = self.run_wrap_pair(sc)
                for result in (oracle, native):
                    self.assert_wrap_contract(result, sc)
                assert_same(oracle, native)

    def wrap_frame_pair(self):
        """Run the wrapper 0x20 above the planted page at STACK_TOP.

        The wrapper's 0x20 frame then lands entirely on that page: all
        four spill words (x19, x20, x21 and the caller's x30) become
        recorded stores, pinning the frame size and the slot layout.  The
        x19/x20/x21 canaries make the spill values unambiguous, and the
        run is the all-hit shape so the whole body executes under the
        raised sp.
        """
        labs = []
        for native in (False, True):
            lab = Lab()
            if native:
                lab.map(UNIT_BASE, self.code)
            else:
                lab.map(TAIL_VA, TAIL.read_bytes())
            ctx = bytearray(0x1000)
            struct.pack_into('<H', ctx, 0x02, WRAP_PAGE_KIND)
            lab.map(PAGECTX_VA, bytes(ctx))
            self.mount_wrap_mocks(lab, True)
            lab.map(STACK_TOP, bytes(0x1000))
            labs.append(lab)
        regs = dict(x0=PAGECTX_VA, sp=STACK_TOP + 0x20, x19=X19_CANARY,
                    x20=X20_CANARY, x21=X21_CANARY, x1=X1_CANARY,
                    x2=X2_CANARY, x3=X3_CANARY)
        return (labs[0].call(WRAP_VA, **regs),
                labs[1].call(self.wrapper, **regs))

    def test_refresh_wrapper_frame_stores(self):
        # The frame contract: the only stores of an all-hit run entered
        # 0x20 above the planted page are the four spill words, in order,
        # at the exact slot addresses, and the epilogue restores x19..x21
        # and returns to the caller's x30 with sp back at its entry
        # value.  A wrong frame size, a wrong slot order or a wrong spill
        # register all fail the expected list.
        oracle, native = self.wrap_frame_pair()
        expected_stores = [
            (STACK_TOP, 8, X19_CANARY),
            (STACK_TOP + 8, 8, X20_CANARY),
            (STACK_TOP + 0x10, 8, X21_CANARY),
            (STACK_TOP + 0x18, 8, SENTINEL_VA),
        ]
        for result in (oracle, native):
            self.assertEqual(result.calls, self.expected_wrap_calls(
                WRAP_FRAME_SC))
            self.assertEqual(result.stores, expected_stores)
            self.assertEqual(result.exit, 'return')
            self.assertEqual(result.regs['x0'], FIRST_RET)
            self.assertEqual(result.regs['x30'], SENTINEL_VA)
            self.assertEqual(result.regs['sp'], STACK_TOP + 0x20)
            self.assertEqual(result.regs['x19'], X19_CANARY)
            self.assertEqual(result.regs['x20'], X20_CANARY)
            self.assertEqual(result.regs['x21'], X21_CANARY)
        assert_same(oracle, native)


if __name__ == '__main__':
    unittest.main(verbosity=2)
