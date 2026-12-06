#!/usr/bin/env python3
"""Differential proof of the spaf-core unit against the vendored v36-lite core.

The menu observer core is the largest and last unit of the SP AF port: the
1,552 B z8spaf/data/oracle/core-lite.bin maps at 0x401A0000 and carries nine
entries at PINNED offsets.  The offsets are the contract: the 32 stock hook
words and the chain patch 0x4032E134 `b 0x401A0040` stay byte-identical only
while every entry sits exactly where the vendored core put it, so the first
test pins all nine offsets before any behavior runs.  The acceptance gates
are two, the differential scenarios below AND byte identity with the oracle:
the compiled unit must equal the 1,552 oracle bytes word-for-word, the only
exemptions being the two adrp-to-movz encodings at +0xD0/+0xDC (each
asserted to compute the same register value) and the two words of the title
id move, +0x4D8 and +0x5CC (asserted to carry the moved id 0xCB3 where the
oracle keeps its 0xC41).  Byte identity matters
because no scenario can execute the whole unit: the matrix plus the
mocked tail scenarios below cover 165 of the 346 instruction words, and
the 181 words no scenario reaches (the scope-gated observer bodies, the
walker and the scanner) are dead code in the lite core that must still
match the oracle byte-for-byte.  Before the mocked tails existed, even
the font_enter and line_metrics tails (+0x200..+0x20C, +0x340..+0x35C),
which run on the real device once the stock lock and measure calls
return, were unexecuted; the review planted four single-word mutations
in such spans and every differential run passed them.  The byte-identity
scan is the gate that fails on every one of them.

The nine entries and their semantics (the full capstone disassembly of
core-lite.bin, cross-checked against the Fenestra sources
platform/z8_c311_full/menu.c and src/native_font.c, which implement the same
observer family for the full core):

+0x00 spaf_menu_page(group w0, id w1): the stock page-record lookup.
   id is masked to its low 16 bits, group must be 0..6 (unsigned b.ls) and
   the base entry [0xA032B50C8 + 8*group] non-null; the result is
   base + 96*low16(id), else NULL.  This is fx_z8_menu_page's stock() tail
   with its id &= 65535u mask; the Fenestra page-interception legs are
   compiled out of the lite core.
+0x40 spaf_menu_text(lang w0, msg w1, out_str x2, out_len x3): the stock
   string resolver with the SP title intercept in front.  The classifier
   helper (at +0x4CC) returns 1 and writes the outputs itself for the
   title message (the oracle's 0xC41, the native unit's moved 0xCB3;
   the string pointers 0x4327AA00 and, for
   language 8, 0x4327AA40, with lengths 64 and 20 -- the patch's own
   page-data span carries the bytes at blob offsets 0x1568 and 0x15A8,
   and the stock image has other bytes at 0x4327AA00, so the content
   comes from the patch, while the lengths match the oracle's csel
   constants) and msg 0xC40 (the empty string at 0x401A05D4, length 0).
   Every other message takes the stock resolver body: the boundary word
   [0xA0281CD5C] clamps the index (signed csel), the offset pair comes
   from [[0xA02F2AC48 + 8*lang] + 4*index], the string is
   [[0xA02F2AC38 + 8*lang] + offset] with length next_offset - offset.
   The stock function 0x4032E130 (body 0x4032E130..0x4032E198, 26
   instructions on x8/x9/x10) performs exactly these reads and stores;
   the core's miss path (+0x68..+0xB4, 20 instructions, its arguments
   kept in w21/w22/x19/x20) computes the same outputs through different
   code -- equal results, not an instruction-for-instruction copy.
+0xC8 spaf_menu_navigate(event w0): a one-instruction branch into the
   navigate implementation at +0x558, which redoes the stock prologue
   (its four instructions are byte-identical to the stock function
   entry 0x403AF53C, which the Task 10 hook words replace) and
   tail-branches to the body entry 0x403AF54C (pool word +0x570), so
   the stock body reads the event word from w20 (its cmp w22, w20 at
   0x403AF584).  The stock function pops the 0x30 frame itself at its
   epilogue 0x403AF680..0x403AF68C, so the caller returns normally with
   sp unchanged.
+0xCC spaf_system_dispatch(message x0, sync w1): a branch into the
   implementation at +0x538, which redoes the stock prologue
   (byte-identical to the stock dispatcher's function entry 0x40D60EC8)
   and tail-branches to the body entry 0x40D60ED8 (pool word at +0x550),
   leaving x0/w1 untouched; the stock function pops the 0x40 frame at
   its epilogue 0x40D60FA0..0x40D60FAC.
+0xD0 spaf_ui_poll(flags x0): loads the stock poll function 0x403D71D4
   from the pool word at +0x5E0 into x1 and tail-branches to it, x0 (the
   flags) passing through.
+0xDC spaf_ui_wait(): loads the stock wait function 0x403D7350 from the
   pool word at +0x5E8 into x0 and tail-branches to it; the incoming x0 is
   discarded (the stock wait takes no argument).
+0xE8 spaf_font_enter(request x0): discards the caller's x0/x2/x3 (the
   lite core compiles the observer state to absent), sets x1 to the font
   profile table at +0x578 and jumps to the implementation at +0x12C,
   which saves a 0x30 frame and calls the profile's first entry
   ([table] = 0x402E5550, the font lock) through blr x8.  The observer
   body after the call (fx_native_font_enter's scope tracking: the
   text-region walker, the engine/face bookkeeping at
   [engine_root 0xA02E8CA90], open_font 0x40881888, select_font
   0x40880DB8) is dead in the lite core because the scope pointer x19 is
   always zero, but it is translated faithfully.
+0x100 spaf_font_leave(): sets x1 to the profile, zeroes x0, jumps to
   +0x210, which (scope always zero) skips the select_font restore body
   and tail-branches to the profile's unlock 0x402E5564 with the frame
   already popped.
+0x110 spaf_font_line_metrics(engine x0, layout x1, dims x2): shuffles
   the caller's (x0, x1, x2) into the implementation's (x2, x3, x4) with
   x1 = the profile and x0 = 0, then +0x258 saves a 0x60 frame, loads the
   profile's measure 0x4088C620 (+0x38) and calls it with the caller's
   original three arguments passed back through.  The retry body
   (set_layout 0x4088BDAC probing INT32_MAX heights) is dead in the lite
   core (scope x24 = 0), translated faithfully.

Who writes the RAM tables and when (spec section 7, the open item; the
conclusions below close it, with the stock disassembly as evidence):

- 0xA02F2AC38 (the pool/blob directory global) and 0xA02F2AC48 (the
  language directory global) are RAM globals beyond the boot data mirror.
  The stock firmware writes them through dedicated setter leaves (the
  functions at 0x4032E05C and 0x4032E08C; their str x0 instructions sit
  at 0x4032E06C and 0x4032E09C).  Each leaf has one call site, the bl at
  0x403EE45C (its four-word x0 load starts at 0x403EE44C) and the bl at
  0x403EE484 (load start 0x403EE474), both inside the initializer
  0x403EDF3C, which installs the pair with the stock 3.11 values pool
  0x439DAF58 and language 0x4327C5A0.  The call chain, as far as the
  static image shows: the initializer's only call site is the bl at
  0x403FE0F4; the caller 0x403FE0B8 first tests the one-shot flag
  [0xA032CFB38] bit 0 (a tbnz skips the call, and the code after it sets
  the flag); 0x403FE0B8 itself has no direct callers, only the
  function-pointer table entry at 0x44C989E8 references it.  That shape
  matches boot-time initialization, but the image alone does not prove
  when the table runs.  The design document's blob directory 0x4391AF58
  is a typo of the stock 0x439DAF58; the synthetic memory below maps the
  blob directory at the stock value 0x439DAF58, with the same synthetic
  content in both Labs, so the address choice does not affect the
  differential.
- 0xA0281CD5C (the boundary word menu_text compares the message id
  against) sits inside the boot data mirror (RAM 0xA02808000 mirrors the
  firmware image at package offset 0x4B13000): the static image value
  there is 0xFFFF, "no limit".  A stock setter exists with function
  entry 0x4032DAC4: it branches on w0, so the arm at 0x4032DAD0 writes
  w1 to 0xA0281CD5C and the arm at 0x4032DAE4 writes w1 to 0xA0281CD58,
  both joining at the str w1,[x8] at 0x4032DAF4, and any other w0
  returns without writing.  No bl or b in the 3.11 image reaches the
  entry, so the word keeps its boot-copied 0xFFFF in practice.  The core
  only reads it.
- The design document's 0xA02FF2AC38/0xA02FF2AB70 spellings are typos:
  the real title-directory struct is 0xA02F2AC38 (the design's older
  2026-12-03 overlay document has it right), and 0xA02F2AB70 is a
  different variable -- the menu system's current-title-row tracker
  (writer 0x4032DAFC via tail branches at 0x403EE644/0x403F2C1C, getter
  0x4032DB54) which the core never reads or writes.  The core reads
  exactly three RAM words: [0xA0281CD5C], [0xA02F2AC38] and
  [0xA02F2AC38+0x10].  Its only non-stack stores are the *x2/*x3
  outputs, so the RAM tables are inputs, never outputs, of the core.

The matrix runs every entry with at least a hit and a miss shape:
menu_text over message ids (the shared 0xC40, 0x100 stock and 0xC50 NFP
range on both sides; the title id per side, the oracle running 0xC41 and
the unit its moved 0xCB3; and the two crossed ids, 0xC41 and 0xCB3 fed
to both sides so each side meets the id the other intercepts) x
languages {0, 8} (the full 8-cell grid), menu_page over valid/NULL/out-of-
range group table entries, and one pair of inputs for each of the
branch-through entries.  Both Labs mount identical synthetic memory: the
language directory page at 0x4327C5A0, the blob directory page at
0x439DAF58, the RAM globals page at 0xA02F2A000 carrying the directory
pointers, the boundary word page at 0xA0281C000, the page-group table at
0xA032B50C8 and the synthetic per-language offset tables and string pools.
assert_same compares exit, branch target, x0..x18, x30, sp, calls and
stores; the RAM-table write equivalence rides the stores comparison (the
only data stores any entry performs are menu_text's *x2/*x3 writes).

Negative controls: three doctored builds of the compiled unit must FAIL
the differential -- a wrong message id comparison (the classifier's
title immediate doctored off the unit's id), a wrong output pointer (menu_text's
`str x9,[x20]` retargeted to x19) and a dropped RAM-table write (the
`str w8,[x19]` replaced by a nop).  A wrong entry offset fails the pinned
offsets test itself.  Each doctor first checks the compiled word still
sits where the control means it (equal to the oracle word there, or one
of the two id-move words for the title compare), so a layout drift fails
loudly instead of patching the wrong instruction.  A fourth control mutates a
word the scenarios cannot see (the font_enter tail's restore offset at
+0x204, never executed by the matrix, and the dispatch prologue's store
offset at +0x544, whose effect lands on the excluded stack): the
differential passes both mutations -- the coverage gap the review
demonstrated with four such mutations -- and the byte-identity test is
the gate that fails.

The unit has no resources pin yet (Task 13 freezes the recipe), so the
compile goes through the maintainer primitive compiled.compile_unit
directly, the pre-pin path.

Needs unicorn and the aarch64 clang.  On a host without a system
unicorn, run through:
uv run --with unicorn python3 -B tests/test_spaf_diff_core.py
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

CORE = ROOT / 'z8spaf' / 'data' / 'oracle' / 'core-lite.bin'
CORE_VA = 0x401A0000        # the oracle core: 1,552 B
UNIT_BASE = 0x401A0000      # SPECS asm_base: where the compiled unit sits
UNIT_LIMIT = 0x401A8000     # SPECS limit: the unit's reserved window

# The pinned entry offsets (the contract the 32 hook words and the chain
# patch 0x4032E134 `b 0x401A0040` encode against).
PINNED_ENTRIES = {
    'spaf_menu_page': 0x00,
    'spaf_menu_text': 0x40,
    'spaf_menu_navigate': 0xC8,
    'spaf_system_dispatch': 0xCC,
    'spaf_ui_poll': 0xD0,
    'spaf_ui_wait': 0xDC,
    'spaf_font_enter': 0xE8,
    'spaf_font_leave': 0x100,
    'spaf_font_line_metrics': 0x110,
}

# The two encoding exemptions the byte-identity test allows: the oracle's
# adrp x8, 0x401A0000 at +0xD0/+0xDC became movz x8, #0x401a, lsl #16
# (the assembler linker relocates branches only), each computing the same
# x8 value.
ADR2MOVZ_OFFSETS = (0xD0, 0xDC)

# The title message id per side (the 2026-12-06 id move): the oracle core
# still intercepts 0xC41, but 0xC41 is decimal 3137, the first
# opengate-nraw string id, and on a real camera the SP title replaced the
# N-RAW 3:2 image-size page's first row.  The native unit compares 0xCB3
# (decimal 3251, past the highest registered string id 3250, free in both
# the six-group and the seven-group table shapes).  The paired scenarios
# below feed each side its own id and prove the downstream outputs match.
TITLE_MSG_ORACLE = 0xC41
TITLE_MSG_UNIT = 0xCB3

# The two words of the id move, the second byte-identity exemption: the
# classifier's compare at +0x4D8 (both sides a 32-bit cmp w1, imm12
# 0xC41 oracle / 0xCB3 native, all other fields equal) and the data-tail
# SP message id word at +0x5CC (0x00000c41 oracle / 0x00000cb3 native,
# the font index metadata the stock font code reads through the profile).
# CLASSIFY_CMP_OFF also names the menu_text offset the negative controls
# doctor.
CLASSIFY_CMP_OFF = 0x4D8    # the classifier's title compare
ID_WORD_OFF = 0x5CC         # the data-tail title id word
ID_MOVE_OFFSETS = (CLASSIFY_CMP_OFF, ID_WORD_OFF)
EXEMPT_OFFSETS = ADR2MOVZ_OFFSETS + ID_MOVE_OFFSETS

# The stock tail-branch targets each branch-through entry reaches (loaded
# from the unit's own pool or profile data, never relocated).  The
# navigate and dispatch values are the stock functions' BODY entries, the
# instructions after the prologues the stubs redo; the function entries
# are 0x403AF53C and 0x40D60EC8, where Task 10's hook words go.
NAVIGATE_TARGET = 0x403AF54C
DISPATCH_TARGET = 0x40D60ED8
POLL_TARGET = 0x403D71D4
WAIT_TARGET = 0x403D7350
FONT_LOCK = 0x402E5550      # the profile's first entry (font_enter calls it)
FONT_UNLOCK = 0x402E5564    # the profile's second entry (font_leave tails it)
FONT_MEASURE = 0x4088C620   # the profile's measure (line_metrics calls it)
PROFILE_VA = 0x401A0578     # the font profile table inside the unit
EMPTY_STRING_VA = 0x401A05D4  # the 0xC40 output: the in-unit empty string

# The SP title outputs (the page-data span strings, per the classifier).
TITLE_DEFAULT_VA, TITLE_DEFAULT_LEN = 0x4327AA00, 64
TITLE_LANG8_VA, TITLE_LANG8_LEN = 0x4327AA40, 20

# The synthetic text-bank state (identical in both Labs).
LANG_DIR_VA = 0x4327C5A0    # the language directory array
POOL_DIR_VA = 0x439DAF58    # the blob directory array (the stock value)
GLOBALS_PAGE_VA = 0xA02F2A000   # holds [0xA02F2AC38] and [0xA02F2AC48]
LIMIT_VA = 0xA0281CD5C      # the boundary word
LIMIT_PAGE_VA = 0xA0281C000
TEXT_LIMIT = 0x200          # 512: msg 0x100 indexes directly, 0xC50 clamps
PAGE_TABLE_VA = 0xA032B50C8  # menu_page's group base table
PAGE_TABLE_PAGE_VA = 0xA032B5000

# The synthetic per-language state.  Two languages, different content, so
# a translation that ignores the language register fails the matrix.
LANG0_TABLE_VA, LANG8_TABLE_VA = 0x50010000, 0x50012000
LANG0_POOL_VA, LANG8_POOL_VA = 0x50011000, 0x50013000
LANG0_POOL = b'\x11' * 0x10 + b'\x22' * 0x08   # string 0: 16 B, string 1: 8 B
LANG8_POOL = b'\x33' * 0x20 + b'\x44' * 0x08   # string 0: 32 B, string 1: 8 B
LANG0_TABLE = {0x0: (0x00, 0x10), 0x400: (0x10, 0x18)}
LANG8_TABLE = {0x0: (0x00, 0x20), 0x400: (0x20, 0x28)}

# The synthetic page-group table: groups 0..6, group 5 NULL.
PAGE_GROUP_BASES = (0x50030000, 0x50031000, 0x50032000, 0x50033000,
                    0x50034000, 0, 0x50036000)

# menu_text's output slots (one mapped page, two distinct words).
OUT_STR_VA = 0x50020000
OUT_LEN_VA = 0x50020008
OUT_PAGE_VA = 0x50020000

# Synthetic input pointers (mapped or not: the entries only branch
# through them, and the differential only checks the registers).
FONT_CTX_VA = 0x50050000
METRICS_ENGINE_VA, METRICS_LAYOUT_VA = 0x50060000, 0x50061000
METRICS_DIMS_VA = 0x50062000

STACK_TOP = 0x7E001000      # the Lab's stack top (sp at every call start)
SENTINEL_VA = 0x7E100000    # where a returning function lands

# Canary registers no entry writes (prove pass-through, not zeroing).
X4_CANARY = 0x4444AAAA4444BBBB
X11_CANARY = 0x1111EEEE1111FFFF
X19_CANARY = 0x1907190719071907
X21_CANARY = 0x2107210721072107
X22_CANARY = 0x2207220722072207
X25_CANARY = 0x2507250725072507

# menu_text instruction offsets inside the unit (pinned by the layout):
# the miss-path output stores the negative controls doctor.
TEXT_STR_X20_OFF = 0xB0     # str x9, [x20]   (the string pointer store)
TEXT_STR_X19_OFF = 0xB4     # str w8, [x19]   (the length store)
NOP = 0xD503201F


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


def _lang_table_bytes(entries):
    """A synthetic per-language offset table page: word pairs (offset,
    next offset) at the indices the matrix looks up."""
    page = bytearray(0x1000)
    for at, (start, end) in entries.items():
        struct.pack_into('<II', page, at, start, end)
    return bytes(page)


def _dir_page():
    """The RAM globals page: [0xA02F2AC38] the pool directory,
    [0xA02F2AC48] the language directory (the same pair the stock
    resolver 0x4032E130 reads)."""
    page = bytearray(0x1000)
    struct.pack_into('<Q', page, 0xA02F2AC38 - GLOBALS_PAGE_VA, POOL_DIR_VA)
    struct.pack_into('<Q', page, 0xA02F2AC48 - GLOBALS_PAGE_VA, LANG_DIR_VA)
    return bytes(page)


def _dir_arrays_page(dir_va, lang0, lang8):
    """One directory page: the lang 0 slot at dir_va and the lang 8 slot
    at dir_va + 8*8."""
    page = bytearray(0x1000)
    base = dir_va & 0xFFF
    struct.pack_into('<Q', page, base, lang0)
    struct.pack_into('<Q', page, base + 8 * 8, lang8)
    return bytes(page)


def _adrp_value(word, va):
    """The page value an adrp word placed at va computes."""
    immlo = (word >> 29) & 0x3
    immhi = (word >> 5) & 0x7FFFF
    imm = (immhi << 2) | immlo
    if imm & (1 << 20):
        imm -= 1 << 21
    return (va & ~0xFFF) + (imm << 12)


def _movz_value(word):
    """The value a 64-bit movz word computes: imm16 shifted by hw."""
    return ((word >> 5) & 0xFFFF) << (16 * ((word >> 21) & 0x3))


@unittest.skipIf(CLANG is None, 'no clang for the aarch64 unit build')
class SpafCoreDiffTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        # Pre-pin path: no resources/compiled.json entry exists for the
        # unit until Task 13, so compile straight from the SPECS source.
        code, observed = compiled.compile_unit('spaf-core', CLANG)
        cls.code = bytes(code)
        cls.observed = observed
        cls.entries = {name: int(observed['symbols'][name]['va'], 16)
                       for name in PINNED_ENTRIES}
        cls.core = CORE.read_bytes()

    # -- the pinned offsets ---------------------------------------------

    def test_entries_at_pinned_offsets(self):
        # The hook-word contract: the 32 stock hook words and the chain
        # patch 0x4032E134 encode absolute entry addresses, so each of
        # the nine entries must sit at exactly its pinned offset inside
        # the SPECS window.  A wrong offset anywhere fails here before
        # any differential run.
        self.assertLessEqual(UNIT_BASE + len(self.code), UNIT_LIMIT)
        for name, offset in PINNED_ENTRIES.items():
            with self.subTest(name):
                va = self.entries[name]
                self.assertEqual(va, UNIT_BASE + offset,
                                 '%s moved off its pinned offset' % name)

    # -- byte identity with the oracle ----------------------------------

    def word_diffs(self, code):
        """The offsets of the 4-byte words where code differs from the
        oracle core bytes."""
        return [off for off in range(0, len(self.core) - 3, 4)
                if code[off:off + 4] != self.core[off:off + 4]]

    def test_byte_identity_with_oracle(self):
        # No scenario executes the whole unit: the matrix plus the mocked
        # tail scenarios cover 165 of the 346 instruction words, and the
        # remaining 181 (the scope-gated observer bodies, the walker and
        # the scanner) are dead code in the lite core.  Those words earn
        # their protection here: every word of the compiled unit must
        # equal the oracle's, the standing exemptions alone excepted (the
        # adrp-to-movz pair, asserted by the next test, and the two
        # id-move words, asserted by the test after it).  The review
        # planted four single-word mutations in never-executed spans and
        # the whole matrix passed them; this scan is the gate that fails
        # on every one of them.
        self.assertEqual(len(self.code), len(self.core),
                         'the compiled unit changed size')
        self.assertEqual(self.word_diffs(self.code),
                         sorted(EXEMPT_OFFSETS),
                         'words beyond the standing exemptions differ from '
                         'the oracle')

    def test_exempt_words_are_the_adrp_to_movz_pair(self):
        # Each exemption must be exactly the adrp-to-movz encoding
        # change: the oracle word decodes as adrp, the native word as a
        # 64-bit movz, both name the same destination register, and both
        # compute the same value (the unit's page base, so the following
        # ldr reads the same pool word either way).
        for off in ADR2MOVZ_OFFSETS:
            with self.subTest(offset=off):
                oracle = struct.unpack_from('<I', self.core, off)[0]
                native = struct.unpack_from('<I', self.code, off)[0]
                # adrp opcode: bit 31 set, bits 28:24 = 10000.
                self.assertEqual((oracle >> 24) & 0x9F, 0x90,
                                 'oracle word at +%#x is not adrp' % off)
                # 64-bit movz opcode: sf=1, opc=10, fixed 100101.
                self.assertEqual((native >> 23) & 0x1FF, 0x1A5,
                                 'native word at +%#x is not movz' % off)
                self.assertEqual(oracle & 0x1F, native & 0x1F,
                                 'the register fields differ at +%#x' % off)
                value = _adrp_value(oracle, CORE_VA + off)
                self.assertEqual(value, _movz_value(native),
                                 'the computed values differ at +%#x' % off)
                self.assertEqual(value, UNIT_BASE)

    def test_exempt_words_are_the_title_id_move(self):
        # Each id-move exemption must be exactly the 2026-12-06 id
        # migration: at +0x4D8 both sides carry a 32-bit cmp w1, the
        # oracle with imm12 0xC41 and the native with imm12 0xCB3, every
        # field outside imm12 equal (so the instruction and the layout
        # stand); at +0x5CC the words are the id values themselves (the
        # data-tail SP message id the font index metadata carries).
        # 0xCB3 must stay past the registered string ids: the sweep of
        # tests/test_spaf_message_ids.py guards that against the
        # registry; this test pins the two bytes the move actually
        # changed.
        oracle = struct.unpack_from('<I', self.core, CLASSIFY_CMP_OFF)[0]
        native = struct.unpack_from('<I', self.code, CLASSIFY_CMP_OFF)[0]
        for word, imm in ((oracle, 0xC41), (native, 0xCB3)):
            # 32-bit cmp (SUBS immediate, 32-bit): bits 31..29 = 011,
            # bits 28..24 = 10001.
            self.assertEqual((word >> 29) & 0x7, 0x3,
                             'the word at +0x4D8 is not a 32-bit SUBS')
            self.assertEqual((word >> 24) & 0x1F, 0x11,
                             'the word at +0x4D8 is not a SUBS immediate')
            self.assertEqual((word >> 10) & 0xFFF, imm,
                             'the word at +0x4D8 does not compare %#x' % imm)
            self.assertEqual((word >> 5) & 0x1F, 1,
                             'the word at +0x4D8 does not read w1')
        self.assertEqual(oracle & ~(0xFFF << 10), native & ~(0xFFF << 10),
                         'the compare at +0x4D8 changed beyond the imm12')
        self.assertEqual(struct.unpack_from('<I', self.core, ID_WORD_OFF)[0],
                         0xC41, 'the oracle data-tail id word is not 0xC41')
        self.assertEqual(struct.unpack_from('<I', self.code, ID_WORD_OFF)[0],
                         0xCB3, 'the native data-tail id word is not 0xCB3')

    # -- the shared scenario machinery ----------------------------------

    def twin_labs(self, native_code=None):
        """Two Labs sharing one scenario state: oracle core and unit.

        Each Lab maps its own code -- the oracle core-lite bytes at
        0x401A0000 for the oracle run, the compiled unit bytes (or a
        doctored copy) at the same base for the rewrite -- plus the
        identical synthetic memory the entries read.
        """
        code = self.code if native_code is None else native_code
        labs = []
        for image in (self.core, code):
            lab = Lab()
            lab.map(CORE_VA, image)
            self.mount_synthetic(lab)
            labs.append(lab)
        return labs

    def mount_synthetic(self, lab):
        """Map the shared synthetic memory (see the module docstring)."""
        lab.map(GLOBALS_PAGE_VA, _dir_page())
        limit = bytearray(0x1000)
        struct.pack_into('<I', limit, LIMIT_VA - LIMIT_PAGE_VA, TEXT_LIMIT)
        lab.map(LIMIT_PAGE_VA, bytes(limit))
        lab.map(LANG_DIR_VA & ~0xFFF,
                _dir_arrays_page(LANG_DIR_VA, LANG0_TABLE_VA, LANG8_TABLE_VA))
        lab.map(POOL_DIR_VA & ~0xFFF,
                _dir_arrays_page(POOL_DIR_VA, LANG0_POOL_VA, LANG8_POOL_VA))
        lab.map(LANG0_TABLE_VA, _lang_table_bytes(LANG0_TABLE))
        lab.map(LANG8_TABLE_VA, _lang_table_bytes(LANG8_TABLE))
        lab.map(LANG0_POOL_VA, LANG0_POOL)
        lab.map(LANG8_POOL_VA, LANG8_POOL)
        page = bytearray(0x1000)
        for group, base in enumerate(PAGE_GROUP_BASES):
            struct.pack_into('<Q', page,
                             PAGE_TABLE_VA - PAGE_TABLE_PAGE_VA + 8 * group,
                             base)
        lab.map(PAGE_TABLE_PAGE_VA, bytes(page))
        lab.map(OUT_PAGE_VA, bytes(0x1000))

    def run_pair(self, name, native_code=None, msg_unit=None, **regs):
        """Run the oracle entry and the native entry with one state.

        msg_unit (defaulting to regs['w1']) carries the unit side's
        message id: identical ids for the miss scenarios, each side's
        own title id for the paired hit ones.
        """
        oracle_lab, native_lab = self.twin_labs(native_code)
        unit_regs = dict(regs)
        if msg_unit is not None:
            unit_regs['w1'] = msg_unit
        return (oracle_lab.call(CORE_VA + PINNED_ENTRIES[name], **regs),
                native_lab.call(self.entries[name], **unit_regs))

    def run_mocked_pair(self, name, mocks, native_code=None, **regs):
        """Run the oracle entry and the native entry with stock helpers
        mocked, so the runs continue past the branch-out points and the
        tails after the stock calls execute.

        mocks is a sequence of (fn_va, mock_name, ret) tuples; each
        becomes a mock on both Labs, standing in for one stock function
        the entry calls (Lab.mock plants a ret and records the call).
        """
        oracle_lab, native_lab = self.twin_labs(native_code)
        for fn_va, mock_name, ret in mocks:
            oracle_lab.mock(fn_va, mock_name, ret=ret)
            native_lab.mock(fn_va, mock_name, ret=ret)
        return (oracle_lab.call(CORE_VA + PINNED_ENTRIES[name], **regs),
                native_lab.call(self.entries[name], **regs))

    def assert_return(self, result):
        """A framed entry that popped its frame lands back on the
        sentinel with the original sp."""
        self.assertEqual(result.exit, 'return')
        self.assertEqual(result.regs['x30'], SENTINEL_VA)
        self.assertEqual(result.regs['sp'], STACK_TOP)

    def assert_branch(self, result, target, frame=0, x30=SENTINEL_VA):
        """A branch-through entry leaves the Lab's pages at the stock
        target, with x30 either still the caller's (the br exits) or
        the unit-internal return address (the blr exits), and sp frame
        bytes lower."""
        self.assertEqual(result.exit, 'branch')
        self.assertEqual(result.branch_target, target)
        self.assertEqual(result.regs['x30'], x30)
        self.assertEqual(result.regs['sp'], STACK_TOP - frame)

    # -- spaf_menu_text -------------------------------------------------

    def expected_text_stores(self, msg, lang, title):
        """The two output stores menu_text performs for one cell.

        0xC40 writes the in-unit empty string with length 0 (the
        language is not consulted); the title message named by `title`
        (the oracle's 0xC41 or the unit's 0xCB3) writes the page-data
        title string (64 B, or the 20 B language-8 variant); every other
        id falls through to the stock resolver body -- the boundary word
        clamps the index, so 0x100 reads its own entry while 0xC50 (the
        NFP extended range, past the synthetic limit) clamps to string 0.
        """
        if msg == 0xC40:
            return [(OUT_STR_VA, 8, EMPTY_STRING_VA), (OUT_LEN_VA, 4, 0)]
        if msg == title:
            if lang == 8:
                return [(OUT_STR_VA, 8, TITLE_LANG8_VA),
                        (OUT_LEN_VA, 4, TITLE_LANG8_LEN)]
            return [(OUT_STR_VA, 8, TITLE_DEFAULT_VA),
                    (OUT_LEN_VA, 4, TITLE_DEFAULT_LEN)]
        table = LANG0_TABLE if lang == 0 else LANG8_TABLE
        pool = LANG0_POOL_VA if lang == 0 else LANG8_POOL_VA
        index = msg if msg < TEXT_LIMIT else 0
        start, end = table[4 * index]
        return [(OUT_STR_VA, 8, pool + start), (OUT_LEN_VA, 4, end - start)]

    def test_menu_text_matrix(self):
        # The scenario grid, two languages each:
        # - 0xC40 (the subtitle id that never moved) and the miss ids
        #   0x100 (stock range) and 0xC50 (NFP range, clamped) run with
        #   the same id on both sides: hit cells prove the intercept
        #   constant, miss cells prove the stock resolver body (the
        #   boundary word, the two directory loads, the offset pair,
        #   both output stores).
        # - The paired title cell: the oracle runs 0xC41 and the unit
        #   its moved 0xCB3, each side hitting with its own id; the
        #   stores, the hit return in x0 and every register except the
        #   message echo x1 must match (assert_same ignores x1).
        # - The two crossed cells: 0xC41 fed to both sides (the oracle
        #   hits, the unit must treat it as a miss through the stock
        #   resolver) and 0xCB3 fed to both sides (the unit hits, the
        #   oracle must miss).  Each side is asserted against its own
        #   expected stores, so a side silently intercepting the other
        #   side's id fails here.
        for lang in (0, 8):
            for msg in (0xC40, 0x100, 0xC50):
                with self.subTest(lang=lang, msg=msg):
                    oracle, native = self.run_pair(
                        'spaf_menu_text', x0=lang, w1=msg,
                        x2=OUT_STR_VA, x3=OUT_LEN_VA,
                        x4=X4_CANARY, x11=X11_CANARY)
                    for result, title in ((oracle, TITLE_MSG_ORACLE),
                                          (native, TITLE_MSG_UNIT)):
                        self.assert_return(result)
                        self.assertEqual(
                            result.stores,
                            self.expected_text_stores(msg, lang, title))
                        self.assertEqual(result.regs['x4'], X4_CANARY)
                        self.assertEqual(result.regs['x11'], X11_CANARY)
                    if msg == 0xC40:
                        for result in (oracle, native):
                            self.assertEqual(result.regs['x0'], 1)
                    else:
                        _, _, string_va = self.expected_text_stores(
                            msg, lang, TITLE_MSG_ORACLE)[0]
                        for result in (oracle, native):
                            self.assertEqual(result.regs['x9'], string_va)
                    assert_same(oracle, native)
            with self.subTest(lang=lang, msg='paired title'):
                oracle, native = self.run_pair(
                    'spaf_menu_text', x0=lang, w1=TITLE_MSG_ORACLE,
                    x2=OUT_STR_VA, x3=OUT_LEN_VA,
                    x4=X4_CANARY, x11=X11_CANARY,
                    msg_unit=TITLE_MSG_UNIT)
                for result, msg in ((oracle, TITLE_MSG_ORACLE),
                                    (native, TITLE_MSG_UNIT)):
                    self.assert_return(result)
                    self.assertEqual(result.stores,
                                     self.expected_text_stores(msg, lang,
                                                               msg))
                    # The classifier's hit return survives in x0.
                    self.assertEqual(result.regs['x0'], 1)
                    self.assertEqual(result.regs['x4'], X4_CANARY)
                    self.assertEqual(result.regs['x11'], X11_CANARY)
                assert_same(oracle, native, ignore=('x1',))
            for crossed in (TITLE_MSG_ORACLE, TITLE_MSG_UNIT):
                with self.subTest(lang=lang, msg='crossed', crossed=crossed):
                    oracle, native = self.run_pair(
                        'spaf_menu_text', x0=lang, w1=crossed,
                        x2=OUT_STR_VA, x3=OUT_LEN_VA,
                        x4=X4_CANARY, x11=X11_CANARY)
                    for result, title in ((oracle, TITLE_MSG_ORACLE),
                                          (native, TITLE_MSG_UNIT)):
                        self.assert_return(result)
                        self.assertEqual(
                            result.stores,
                            self.expected_text_stores(crossed, lang, title))
                        self.assertEqual(result.regs['x4'], X4_CANARY)
                        self.assertEqual(result.regs['x11'], X11_CANARY)
                        if crossed == title:
                            # The side that owns the crossed id hits: the
                            # classifier's return survives in x0.
                            self.assertEqual(result.regs['x0'], 1)
                        else:
                            # The other side treats the crossed id as a
                            # miss: the stock resolver leaves the string
                            # pointer in x9.
                            _, _, string_va = self.expected_text_stores(
                                crossed, lang, title)[0]
                            self.assertEqual(result.regs['x9'], string_va)

    # -- spaf_menu_page -------------------------------------------------

    def test_menu_page(self):
        # The group table lookup: a valid base returns base + 96*id (the
        # id masked to its low 16 bits), a NULL base and an out-of-range
        # group both return NULL.  The returned pointers are raw values;
        # only the table page itself needs mapping.
        cases = (
            (0, 0x21, PAGE_GROUP_BASES[0] + 0x21 * 0x60),
            (2, 0x10005, PAGE_GROUP_BASES[2] + 5 * 0x60),  # high half masked
            (5, 3, 0),                                      # NULL base
            (7, 3, 0),                                      # group > 6
        )
        for group, ident, expected in cases:
            with self.subTest(group=group, id=ident):
                oracle, native = self.run_pair(
                    'spaf_menu_page', w0=group, w1=ident,
                    x4=X4_CANARY, x11=X11_CANARY)
                for result in (oracle, native):
                    self.assert_return(result)
                    self.assertEqual(result.regs['x0'], expected)
                    self.assertEqual(result.stores, [])
                    self.assertEqual(result.regs['x4'], X4_CANARY)
                    self.assertEqual(result.regs['x11'], X11_CANARY)
                assert_same(oracle, native)

    # -- the branch-through entries -------------------------------------

    def test_menu_navigate(self):
        # The navigate stub: the stock prologue redone (a 0x30 frame, the
        # event word copied into w20 for the stock body's cmp w22, w20 at
        # 0x403AF584), the pool word's body entry in x16, and the tail
        # branch out of the Lab's pages.  The stock function pops the
        # frame at its own epilogue 0x403AF680..0x403AF68C, outside the
        # Lab, so the run ends at the branch out with sp 0x30 lower.
        for event in (0, 0x9E37):
            with self.subTest(event=event):
                oracle, native = self.run_pair(
                    'spaf_menu_navigate', w0=event,
                    x19=X19_CANARY, x21=X21_CANARY, x22=X22_CANARY)
                for result in (oracle, native):
                    self.assert_branch(result, NAVIGATE_TARGET, frame=0x30)
                    self.assertEqual(result.regs['x16'], NAVIGATE_TARGET)
                    self.assertEqual(result.regs['x20'], event)
                    self.assertEqual(result.regs['x0'], event)
                    self.assertEqual(result.regs['x19'], X19_CANARY)
                    self.assertEqual(result.regs['x21'], X21_CANARY)
                    self.assertEqual(result.regs['x22'], X22_CANARY)
                    self.assertEqual(result.stores, [])
                assert_same(oracle, native)

    def test_system_dispatch(self):
        # The dispatch stub: the stock prologue redone (a 0x40 frame),
        # the pool word's body entry in x16, the message and sync words
        # passing through untouched.  The stock function pops the frame
        # at its own epilogue 0x40D60FA0..0x40D60FAC, outside the Lab,
        # so the run ends at the branch out with sp 0x40 lower.
        for message, sync in ((0x50040000, 0), (0x50040008, 1)):
            with self.subTest(message=message, sync=sync):
                oracle, native = self.run_pair(
                    'spaf_system_dispatch', x0=message, w1=sync,
                    x19=X19_CANARY, x25=X25_CANARY)
                for result in (oracle, native):
                    self.assert_branch(result, DISPATCH_TARGET, frame=0x40)
                    self.assertEqual(result.regs['x16'], DISPATCH_TARGET)
                    self.assertEqual(result.regs['x0'], message)
                    self.assertEqual(result.regs['x1'], sync)
                    self.assertEqual(result.regs['x19'], X19_CANARY)
                    self.assertEqual(result.regs['x25'], X25_CANARY)
                    self.assertEqual(result.stores, [])
                assert_same(oracle, native)

    def test_ui_poll(self):
        # The poll trampoline: no frame, the flags in x0 passing through,
        # the stock poll function address in x1 and the page base
        # (0x401A0000, what the oracle's adrp computed) in x8.
        for flags in (0, 0x7F3):
            with self.subTest(flags=flags):
                oracle, native = self.run_pair(
                    'spaf_ui_poll', x0=flags,
                    x4=X4_CANARY, x11=X11_CANARY)
                for result in (oracle, native):
                    self.assert_branch(result, POLL_TARGET, frame=0)
                    self.assertEqual(result.regs['x1'], POLL_TARGET)
                    self.assertEqual(result.regs['x8'], UNIT_BASE)
                    self.assertEqual(result.regs['x0'], flags)
                    self.assertEqual(result.regs['x4'], X4_CANARY)
                    self.assertEqual(result.regs['x11'], X11_CANARY)
                    self.assertEqual(result.stores, [])
                assert_same(oracle, native)

    def test_ui_wait(self):
        # The wait trampoline: no frame, the incoming x0 replaced by the
        # stock wait function address (the stock wait takes no argument).
        for counter in (0x123456, 0):
            with self.subTest(counter=counter):
                oracle, native = self.run_pair(
                    'spaf_ui_wait', x0=counter,
                    x4=X4_CANARY, x11=X11_CANARY)
                for result in (oracle, native):
                    self.assert_branch(result, WAIT_TARGET, frame=0)
                    self.assertEqual(result.regs['x0'], WAIT_TARGET)
                    self.assertEqual(result.regs['x8'], UNIT_BASE)
                    self.assertEqual(result.regs['x4'], X4_CANARY)
                    self.assertEqual(result.regs['x11'], X11_CANARY)
                    self.assertEqual(result.stores, [])
                assert_same(oracle, native)

    # -- the font observer entries --------------------------------------

    def test_font_enter(self):
        # font_enter discards the caller's context (the lite core's
        # observer state is absent), sets x1 to the profile and calls the
        # profile's lock through blr: the run ends branching to the lock
        # with the return address 0x401A0154 inside the unit.
        for context in (FONT_CTX_VA, 0):
            with self.subTest(context=context):
                oracle, native = self.run_pair(
                    'spaf_font_enter', x0=context,
                    x4=X4_CANARY, x11=X11_CANARY)
                for result in (oracle, native):
                    self.assert_branch(result, FONT_LOCK, frame=0x30,
                                       x30=CORE_VA + 0x154)
                    self.assertEqual(result.regs['x0'], 0)
                    self.assertEqual(result.regs['x1'], PROFILE_VA)
                    self.assertEqual(result.regs['x2'], 0)
                    self.assertEqual(result.regs['x3'], 0)
                    self.assertEqual(result.regs['x8'], FONT_LOCK)
                    self.assertEqual(result.regs['x20'], PROFILE_VA)
                    self.assertEqual(result.regs['x4'], X4_CANARY)
                    self.assertEqual(result.regs['x11'], X11_CANARY)
                    self.assertEqual(result.stores, [])
                assert_same(oracle, native)

    def test_font_leave(self):
        # font_leave's scope is always zero, so the implementation skips
        # the select_font restore body and tail-branches to the unlock
        # with the frame already popped: a clean branch with the
        # sentinel return address and the original sp.
        for context in (FONT_CTX_VA, 0):
            with self.subTest(context=context):
                oracle, native = self.run_pair(
                    'spaf_font_leave', x0=context,
                    x4=X4_CANARY, x11=X11_CANARY)
                for result in (oracle, native):
                    self.assert_branch(result, FONT_UNLOCK, frame=0)
                    self.assertEqual(result.regs['x0'], FONT_UNLOCK)
                    self.assertEqual(result.regs['x4'], X4_CANARY)
                    self.assertEqual(result.regs['x11'], X11_CANARY)
                    self.assertEqual(result.stores, [])
                assert_same(oracle, native)

    def test_font_line_metrics(self):
        # line_metrics wraps the stock measure call: the caller's
        # (engine, layout, dims) pass through to the call, the entry's
        # register shuffle stays visible (x3 the layout, x4 the dims),
        # and the run ends branching to the measure function with the
        # return address 0x401A029C inside the unit.
        for engine, layout, dims in ((METRICS_ENGINE_VA, METRICS_LAYOUT_VA,
                                      METRICS_DIMS_VA),
                                     (0x50063000, 0x50064000, 0x50065000)):
            with self.subTest(engine=engine):
                oracle, native = self.run_pair(
                    'spaf_font_line_metrics', x0=engine, x1=layout, x2=dims,
                    x4=X4_CANARY, x11=X11_CANARY)
                for result in (oracle, native):
                    self.assert_branch(result, FONT_MEASURE, frame=0x60,
                                       x30=CORE_VA + 0x29C)
                    self.assertEqual(result.regs['x0'], engine)
                    self.assertEqual(result.regs['x1'], layout)
                    self.assertEqual(result.regs['x2'], dims)
                    self.assertEqual(result.regs['x3'], layout)
                    self.assertEqual(result.regs['x4'], dims)
                    self.assertEqual(result.regs['x23'], PROFILE_VA)
                    self.assertEqual(result.regs['x25'], FONT_MEASURE)
                    self.assertEqual(result.regs['x11'], X11_CANARY)
                    self.assertEqual(result.stores, [])
                assert_same(oracle, native)

    # -- the tails past the stock calls (mocked) -------------------------

    def test_font_enter_tail_runs_to_ret(self):
        # With the font lock mocked to return 0, the call comes back and
        # the scope check (x19 = 0) jumps to the tail the plain scenario
        # never reaches: the +0x200 epilogue pops the 0x30 frame and
        # returns to the sentinel with the original sp.  On the device
        # the stock lock returns the same way, so this tail is live
        # code: the plain scenario pins the call contract, this scenario
        # executes the tail, and the byte-identity scan pins its bytes.
        oracle, native = self.run_mocked_pair(
            'spaf_font_enter', [(FONT_LOCK, 'font_lock', 0)],
            x0=FONT_CTX_VA, x4=X4_CANARY, x11=X11_CANARY)
        for result in (oracle, native):
            self.assert_return(result)
            self.assertEqual(
                result.calls,
                [('font_lock',
                  [0, PROFILE_VA, 0, 0, X4_CANARY, 0, 0, 0])])
            self.assertEqual(result.stores, [])
            self.assertEqual(result.regs['x0'], 0)
            self.assertEqual(result.regs['x4'], X4_CANARY)
            self.assertEqual(result.regs['x11'], X11_CANARY)
        assert_same(oracle, native)

    def test_font_line_metrics_tail_runs_to_ret(self):
        # Same shape for line_metrics: the mocked measure returns, the
        # scope check (x24 = 0) skips the retry body, and the +0x340
        # epilogue unwinds the 0x60 frame and hands the measure's return
        # value back through w20 into x0.
        for measure_ret in (0, 0x35):
            with self.subTest(measure_ret=measure_ret):
                oracle, native = self.run_mocked_pair(
                    'spaf_font_line_metrics',
                    [(FONT_MEASURE, 'font_measure', measure_ret)],
                    x0=METRICS_ENGINE_VA, x1=METRICS_LAYOUT_VA,
                    x2=METRICS_DIMS_VA, x11=X11_CANARY)
                for result in (oracle, native):
                    self.assert_return(result)
                    # The call sees the caller's (engine, layout, dims)
                    # in x0..x2, with the entry's shuffle still visible
                    # behind them (x3 the layout, x4 the dims).
                    self.assertEqual(
                        result.calls,
                        [('font_measure',
                          [METRICS_ENGINE_VA, METRICS_LAYOUT_VA,
                           METRICS_DIMS_VA, METRICS_LAYOUT_VA,
                           METRICS_DIMS_VA, 0, 0, 0])])
                    self.assertEqual(result.stores, [])
                    self.assertEqual(result.regs['x0'], measure_ret)
                assert_same(oracle, native)

    # -- the negative controls (doctored builds must fail) -------------

    def doctor_word(self, offset, word, what, id_move=False):
        """Patch one instruction word of the compiled unit.

        The compiled word at the offset must still equal the oracle's
        word there (the layout self-check), otherwise the doctor would
        patch the wrong instruction and the control would be vacuous.
        The two id-move words are exempt from byte identity by design,
        so a doctor there must name one of them and rely on the shape
        assertions the caller already made.
        """
        if id_move:
            self.assertIn(offset, ID_MOVE_OFFSETS,
                          'an id-move doctor must name one of %s'
                          % (ID_MOVE_OFFSETS,))
        else:
            self.assertEqual(
                self.code[offset:offset + 4],
                self.core[offset:offset + 4],
                'layout drift at %#x: cannot doctor %s' % (offset, what))
        doctored = bytearray(self.code)
        struct.pack_into('<I', doctored, offset, word)
        return bytes(doctored)

    def test_negative_wrong_message_id(self):
        # The classifier's title comparison doctored from the unit's
        # 0xCB3 to 0xC42: the paired hit scenario (the oracle running
        # 0xC41, the unit 0xCB3) now falls through to the stock resolver
        # body on the unit side, reads the synthetic tables with the
        # clamped index and writes different outputs, so assert_same
        # must fail.
        word = struct.unpack_from('<I', self.code, CLASSIFY_CMP_OFF)[0]
        self.assertEqual((word >> 10) & 0xFFF, TITLE_MSG_UNIT,
                         'the pinned word is not the %#x compare'
                         % TITLE_MSG_UNIT)
        doctored = self.doctor_word(
            CLASSIFY_CMP_OFF, (word & ~(0xFFF << 10)) | (0xC42 << 10),
            'the title message compare', id_move=True)
        oracle, broken = self.run_pair(
            'spaf_menu_text', native_code=doctored, x0=0,
            w1=TITLE_MSG_ORACLE, msg_unit=TITLE_MSG_UNIT,
            x2=OUT_STR_VA, x3=OUT_LEN_VA)
        self.assertNotEqual(oracle.stores, broken.stores)
        with self.assertRaises(AssertionError):
            assert_same(oracle, broken, ignore=('x1',))

    def test_negative_wrong_output_pointer(self):
        # menu_text's string store retargeted from [x20] to [x19]: the
        # string pointer lands in the length slot, so the stores list
        # differs and assert_same must fail.
        word = struct.unpack_from('<I', self.code, TEXT_STR_X20_OFF)[0]
        self.assertEqual((word >> 5) & 0x1F, 20,
                         'the pinned word is not the str x9, [x20]')
        doctored = self.doctor_word(
            TEXT_STR_X20_OFF, (word & ~(0x1F << 5)) | (19 << 5),
            'the string output store')
        oracle, broken = self.run_pair(
            'spaf_menu_text', native_code=doctored, x0=0, w1=0x100,
            x2=OUT_STR_VA, x3=OUT_LEN_VA)
        self.assertNotEqual(oracle.stores, broken.stores)
        with self.assertRaises(AssertionError):
            assert_same(oracle, broken)

    def test_negative_dropped_output_store(self):
        # menu_text's length store replaced by a nop: the RAM-table write
        # equivalence breaks, so assert_same must fail.
        word = struct.unpack_from('<I', self.code, TEXT_STR_X19_OFF)[0]
        self.assertEqual((word >> 5) & 0x1F, 19,
                         'the pinned word is not the str w8, [x19]')
        doctored = self.doctor_word(TEXT_STR_X19_OFF, NOP,
                                    'the length output store')
        oracle, broken = self.run_pair(
            'spaf_menu_text', native_code=doctored, x0=0, w1=0x100,
            x2=OUT_STR_VA, x3=OUT_LEN_VA)
        self.assertNotEqual(oracle.stores, broken.stores)
        with self.assertRaises(AssertionError):
            assert_same(oracle, broken)

    def test_negative_mutations_only_byte_identity_catches(self):
        # The review's four invisible mutations, reproduced one by one:
        # M1 +0x544 (the dispatch prologue's stp offset) writes only the
        # excluded Lab stack; M2 +0x204 (the font_enter tail's ldp
        # offset) touches only the excluded callee-saved registers; M3
        # +0x15C (a cbz in the dead observer body) never executes; M4
        # +0x4D0 (the classifier's null-out cbz target) never takes its
        # branch in the matrix.  The differential passes every doctored
        # build -- that is the coverage gap the review demonstrated --
        # and the byte-identity scan is the gate that fails on exactly
        # the doctored word.
        mutations = (
            (0x544, 'the dispatch prologue store offset',
             'spaf_system_dispatch', dict(x0=0x50040000, w1=0), ()),
            (0x204, 'the font_enter tail restore offset',
             'spaf_font_enter', dict(x0=FONT_CTX_VA),
             [(FONT_LOCK, 'font_lock', 0)]),
            (0x15C, 'the font_enter observer-body branch',
             'spaf_font_enter', dict(x0=FONT_CTX_VA), ()),
            (0x4D0, 'the classifier null-out branch',
             'spaf_menu_text', dict(x0=0, w1=0x100, x2=OUT_STR_VA,
                                    x3=OUT_LEN_VA), ()),
        )
        for offset, what, entry, regs, mocks in mutations:
            with self.subTest(offset=offset):
                word = struct.unpack_from('<I', self.code, offset)[0]
                doctored = self.doctor_word(offset, word ^ (1 << 10), what)
                oracle, broken = self.run_mocked_pair(
                    entry, mocks, native_code=doctored, **regs)
                assert_same(oracle, broken)
                # The scan flags the doctored word on top of the standing
                # exemptions.
                self.assertEqual(
                    self.word_diffs(doctored),
                    sorted(set(EXEMPT_OFFSETS + (offset,))))


if __name__ == '__main__':
    unittest.main(verbosity=2)
