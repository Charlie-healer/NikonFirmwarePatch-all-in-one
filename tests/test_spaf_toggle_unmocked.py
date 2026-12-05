#!/usr/bin/env python3
"""The native spaf_toggle under the genuine, unmocked stock settings core.

The menu-toggle differential suite of the SP AF port mocks the three
settings transaction functions (acquire 0x41014524, record 0x4101438C,
push 0x41014200), because a differential run needs the oracle bytes and
the native unit to call the same stubs.  That was the blind spot behind
the final review's Critical C1: no suite ever ran the genuine stock
transaction core behind the native toggle, so the claim that the four
carrier descriptor words the overlay wrote are an inert leftover rested
on a one-off script.  This file is that script as a permanent test.

The Lab maps the genuine stock bytes of the settings core
(0x41013000..0x41017000: the transaction functions, the bank registry,
the staging, the dispatch and the settings accessor library with its
setters), the two libc helpers they call, the descriptor table and its
page directory, initialises the 256-handle free list with the genuine
init function 0x41014418, and registers one settings bank with the
genuine register function (veneer 0x41013DF0) subscribed to both carrier
ids.  Acquire, record and push sit inside the mapped core region, and
Lab.mock refuses a page that map already owns, so this Lab cannot mock
the transaction even by accident.

The two carrier scenarios (photo 0x02001D76 with a row-3 toggle, video
0x0200054B with a row-2 toggle) run the compiled spaf_toggle with the
genuine transaction, then play the settings task: 0x41014198 stages
every pending (id, value) pair into the subscribed bank records, and
0x41014218 copies one bank queue into the message buffer and calls the
bank handler (a recorder).  The toggle test pins three facts per
carrier: the SP mask word is written with the expected new value; the
two carrier storage words 0xA03D702F4 and 0xA03D481C8 receive zero
writes over the whole pipeline; and the handler call arrives with the
dispatch's fixed x0 (0x4370000) and its message carrying the (carrier
id, new mask) pair.  The message is also the proof that the
genuine transaction ran: with acquire, record and push unmocked, only
their real work puts the pair into the message.

test_stock_set_is_visible is the control that makes the zero-write
assertion meaningful: a direct call of the genuine set API 0x410130E0
under the stock descriptor words writes the video carrier's storage
word, so the harness does record stores on the carrier storage words
when they happen.

Only OS primitives stay mocked: the mutex lock/unlock (0x40D2C674 /
0x40D2C660), the event-flag kicks (0x41012B7C / 0x41012B94), the sleep,
and the three stock helpers the SP flow itself calls (the row build, the
row refresh and the effective-type refresh).  The bank handler is a
recorder.

Needs the stock firmware fixture (the worktree firmware/ directory, a
parent checkout, or the z8-qemu MAIN.bi module image), unicorn and the
aarch64 clang; the class skips without them.  Run from the worktree root
through:
  uv run --with unicorn --with capstone python3 -B tests/test_spaf_toggle_unmocked.py -v
"""
import binascii
import shutil
import struct
import sys
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from z8spaf.diff import Lab  # noqa: E402
from z8patch import compiled  # noqa: E402
from z8prores.package import Package  # noqa: E402

BASE = 0x40160000          # module 2 load address; eg[va - BASE] is the stock image

# Genuine stock code and data.
CORE_LO, CORE_HI = 0x41013000, 0x41017000    # transaction core + accessor library
LIBC_LO, LIBC_HI = 0x4127A000, 0x4127B000    # memcpy 0x4127A900, memset 0x4127AB40
DESC_LO, DESC_HI = 0x4400A000, 0x44025000    # descriptor table 0x4400A5C0, page directory 0x440244C8
INIT = 0x41014418          # builds the 256-handle free list
REGISTER = 0x41013DF0      # veneer of 0x41013CA0 (w0 class, x1 handler, x2 ids, w3 count)
# The settings task's two steps: process pending stages every pending
# (id, value) pair into the subscribed bank records (the inner stage
# function is 0x41013F58), and dispatch copies one bank queue into the
# message buffer and calls the bank handler.
PROCESS, DISPATCH = 0x41014198, 0x41014218
# The stock dispatch tail hands the bank handler a fixed first argument
# (movz w0, #0x437, lsl #16 at 0x41014348, ahead of mov x1, x20 / blr
# x24); the registered class rides the message itself, not x0.
HANDLER_ARG0 = 0x4370000
SET_API = 0x410130E0       # the stock set API (w0 id, w1 value, w2 flags)
LOCK, UNLOCK, SLEEP = 0x40D2C674, 0x40D2C660, 0x40D2D654
KICK_A, KICK_B = 0x41012B7C, 0x41012B94

# Stock RAM the core owns (48 flag blocks at 0xA03BDDD20 of 0xF98 B, 48
# bank records at 0xA03C0C9A8 of 0x1008 B, the 48-slot bank ring at
# 0xA03C3DB48); every address decodes from the core's movz/movk chains.
RAM_LO, RAM_HI = 0xA03BDD000, 0xA03D41000
HANDLER_MSG = 0xA03C3CB34   # the message the bank handler receives
# The accessor library's five type jump tables (80 B each, contiguous at
# 0xA02A97E50..0xA02A97FE0) are boot-copied from the data mirror: payload
# file offset 0x4B13000 maps to RAM 0xA02808000.
JUMP_LO = 0xA02A97E50
MIRROR_FILE, MIRROR_RAM = 0x4B13000, 0xA02808000
HANDLER_VA = 0x40390000     # the recorder handler, outside every mapped page
IDS_VA = 0x50030000         # the two carrier ids the bank subscribes to
BANK_CLASS = 0x4320000

# The two carriers and their stock descriptors (0x44013788 / 0x4400B838).
# Each descriptor is 24 B, with an 8-byte storage pointer at +8 and an
# 8-byte default-value pointer at +0x10.  The overlay re-encoded the
# 8-byte storage pointer and the low 4-byte word of the default-value
# pointer in each of the two descriptors, four edits in all (widths
# 8+4+8+4), so a stock settings write would land on the SP mask words.
# The native port leaves them stock, so the two settings items stay
# wired to their own storage words below.
PHOTO_CARRIER, VIDEO_CARRIER = 0x02001D76, 0x0200054B
PHOTO_STORAGE, VIDEO_STORAGE = 0xA03D702F4, 0xA03D481C8

# The SP state: the synthetic state of tests/test_spaf_diff_menu_toggle.py.
# The mask record (marker, photo mask at +4, video mask at +8), the
# checkbox page the fill rewrites, the four bit/compare tables, the row
# context and the two row sources (44 B records, the checked word at
# +0x18).
MASK_BASE = 0xA03D49D04
MASK_PAGE, MASK_OFF = MASK_BASE & -0x1000, MASK_BASE & 0xFFF
MAGIC = 0x3146415A          # the seeded marker (the upstream template magic)
PHOTO_VA, VIDEO_VA = MASK_BASE + 4, MASK_BASE + 8
CHECKBOX_VA, CHECKBOX_PAGE = 0xA032F9C04, 0xA032F9000
TABLES_PAGE = 0x4327A000
PHOTO_CMP_VA, PHOTO_BITS_VA = 0x4327A500, 0x4327A528
VIDEO_CMP_VA, VIDEO_BITS_VA = 0x4327A910, 0x4327A92C
PHOTO_BITS = [1 << i for i in range(10)]
PHOTO_CMP = [0x3250 + i for i in range(10)]
VIDEO_BITS = [1 << (16 + i) for i in range(7)]
VIDEO_CMP = [0x3260 + i for i in range(7)]
PHOTO_KIND, VIDEO_KIND = 0x1AB, 0x1B1
X0_PAGE, ROWCTX_VA = 0x50000000, 0x50001000
PHOTO_ROWSRC, VIDEO_ROWSRC = 0x50002000, 0x50004000
ROW_SIZE = 44
ROW_BUILD_VA, ROW_REFRESH_VA, EFFTYPE_CALL_VA = 0x40511CE8, 0x4050A5F8, 0x40EC4E08
EFFTYPE_RET = 0x5EED0001
UNIT_BASE = 0x401AA000      # the spaf-menu SPECS asm_base

# The two carrier scenarios: photo row 3 flips bit 3 of the photo mask
# (0x10 to 0x18), video row 2 flips bit 18 of the video mask (0x30000 to
# 0x70000).  The other kind's mask sits at its seeded default so both
# mask words look live.
TOGGLE_SCENARIOS = [
    ('photo_row3', PHOTO_KIND, 3, 0x10, 0x6F0),
    ('video_row2', VIDEO_KIND, 2, 0x5F0, 0x30000),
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

_STOCK = {}


def stock_eg():
    """The genuine C 3.11 EG payload, or None when no fixture is present.

    Tries the worktree firmware/ directory first, then the main checkout
    (any parent carrying firmware/Z_8_0311.bin, read through Package),
    then the z8-qemu MAIN.bi module image (the payload without its
    trailing CRC16, rebuilt here in the 81,807,711-byte compose form).
    """
    if 'eg' in _STOCK:
        return _STOCK['eg']
    candidates = [ROOT / 'firmware' / 'Z_8_0311.bin']
    for parent in ROOT.parents:
        candidates.append(parent / 'firmware' / 'Z_8_0311.bin')
        candidates.append(parent / 'z8-qemu' / '.local' / 'firmware' / 'MAIN.bi')
    for path in candidates:
        if not path.is_file():
            continue
        if path.name == 'Z_8_0311.bin':
            _STOCK['eg'] = Package(path.read_bytes()).eg
        else:
            body = path.read_bytes()
            _STOCK['eg'] = body + binascii.crc_hqx(body, 0).to_bytes(2, 'big')
        return _STOCK['eg']
    return None


def stock(eg, lo, hi):
    """A slice of the genuine EG payload at its load addresses."""
    return eg[lo - BASE:hi - BASE]


def read_words(lab, va, count):
    """Read count 32-bit words of Lab memory at va."""
    return struct.unpack('<%dI' % count, lab._uc.mem_read(va, 4 * count))


def core_lab(eg):
    """A Lab with the genuine stock settings core, initialised and with one bank registered.

    The core, its libc helpers, the descriptor table and the two aux
    pages come from the genuine payload; the accessor's jump tables are
    copied from the data mirror as the boot does; the core's RAM maps
    zeroed; the carrier storage pages map zeroed, the factory default of
    both items.  The OS primitives are mocked, INIT builds the handle
    free list, and REGISTER subscribes one bank carrying both carrier
    ids to the recorder handler.
    """
    lab = Lab()
    lab.map(CORE_LO, stock(eg, CORE_LO, CORE_HI))
    lab.map(LIBC_LO, stock(eg, LIBC_LO, LIBC_HI))
    lab.map(DESC_LO, stock(eg, DESC_LO, DESC_HI))
    lab.map(0x4402E000, stock(eg, 0x4402E000, 0x44030000))    # the aux words of page 0x05
    lab.map(0x44039000, stock(eg, 0x44039000, 0x4403A000))    # the aux words of page 0x1D
    jumps = bytearray(0x1000)
    mirror = MIRROR_FILE + JUMP_LO - MIRROR_RAM
    off = JUMP_LO - (JUMP_LO & -0x1000)
    jumps[off:off + 5 * 80] = eg[mirror:mirror + 5 * 80]
    lab.map(JUMP_LO & -0x1000, bytes(jumps))
    lab.map(RAM_LO, bytes(RAM_HI - RAM_LO))
    # The detector pages: the carriers' stock storage words start at the
    # factory default 0.
    lab.map(PHOTO_STORAGE & -0x1000, bytes(0x1000))
    lab.map(VIDEO_STORAGE & -0x1000, bytes(0x1000))
    lab.map(IDS_VA, struct.pack('<II', PHOTO_CARRIER, VIDEO_CARRIER))
    for va, name, ret in ((LOCK, 'mutex_lock', 1), (UNLOCK, 'mutex_unlock', 0),
                          (SLEEP, 'sleep', 0), (KICK_A, 'kick_ring', 0),
                          (KICK_B, 'kick_pending', 0),
                          (HANDLER_VA, 'bank_handler', 0)):
        lab.mock(va, name, ret=ret)
    assert lab.call(INIT).exit == 'return'
    registered = lab.call(REGISTER, w0=BANK_CLASS, x1=HANDLER_VA, x2=IDS_VA, w3=2)
    assert registered.exit == 'return' and registered.regs['x0'] == 0x100, registered
    return lab


@unittest.skipIf(CLANG is None, 'no clang for the aarch64 unit build')
class UnmockedTransactionTests(unittest.TestCase):
    """The genuine stock settings core behind the native toggle entry."""

    @classmethod
    def setUpClass(cls):
        # Compile and link the unit as the build does, once per class.
        cls.eg = stock_eg()
        if cls.eg is None:
            raise unittest.SkipTest('no stock firmware fixture (worktree '
                                    'firmware/, a parent checkout or '
                                    'z8-qemu MAIN.bi)')
        code, observed = compiled.compile_unit('spaf-menu', CLANG)
        cls.code = bytes(code)
        cls.toggle = int(observed['symbols']['spaf_toggle']['va'], 16)

    def toggle_lab(self, kind, row, photo, video):
        """One Lab with the stock core, the SP state and the unit mounted.

        The SP state is the synthetic state of the menu-toggle suite: the
        mask record (marker, photo mask, video mask), the checkbox page,
        the four bit/compare tables, the row context and the two row
        sources.  Only the three stock helpers the SP flow itself calls
        stay mocked: the row build, the row refresh and the
        effective-type refresh.
        """
        lab = core_lab(self.eg)
        mask = bytearray(0x1000)
        struct.pack_into('<III', mask, MASK_OFF, MAGIC, photo, video)
        lab.map(MASK_PAGE, bytes(mask))
        lab.map(CHECKBOX_PAGE, bytes(0x1000))
        tables = bytearray(0x1000)
        for va, values in ((PHOTO_CMP_VA, PHOTO_CMP), (PHOTO_BITS_VA, PHOTO_BITS),
                           (VIDEO_CMP_VA, VIDEO_CMP), (VIDEO_BITS_VA, VIDEO_BITS)):
            for i, value in enumerate(values):
                struct.pack_into('<I', tables, va - TABLES_PAGE + 4 * i, value)
        lab.map(TABLES_PAGE, bytes(tables))
        x0page = bytearray(0x1000)
        struct.pack_into('<Q', x0page, 0, ROWCTX_VA)
        lab.map(X0_PAGE, bytes(x0page))
        rowctx = bytearray(0x1000)
        src = PHOTO_ROWSRC if kind == PHOTO_KIND else VIDEO_ROWSRC
        struct.pack_into('<H', rowctx, 0x02, kind)
        struct.pack_into('<H', rowctx, 0x32, row)
        struct.pack_into('<Q', rowctx, 0x50, src)
        lab.map(ROWCTX_VA, bytes(rowctx))
        for base, compare in ((PHOTO_ROWSRC, PHOTO_CMP), (VIDEO_ROWSRC, VIDEO_CMP)):
            rows = bytearray(0x1000)
            struct.pack_into('<Q', rows, 0x10, base + 0x100)
            for i, value in enumerate(compare):
                struct.pack_into('<I', rows, 0x100 + ROW_SIZE * i + 0x18, value)
            lab.map(base, bytes(rows))
        for va, name in ((ROW_BUILD_VA, 'row_build'), (ROW_REFRESH_VA, 'row_refresh')):
            lab.mock(va, name, ret=0)
        lab.mock(EFFTYPE_CALL_VA, 'efftype', ret=EFFTYPE_RET)
        lab.map(UNIT_BASE, self.code)
        return lab

    def test_toggle_leaves_the_carrier_settings_untouched(self):
        # The C1 closure, one scenario per carrier: the full unmocked
        # pipeline (toggle, acquire, record, push, stage, dispatch, the
        # bank-handler boundary) writes the SP mask word with the new
        # value, delivers the (carrier id, new mask) pair to the bank
        # handler's message, and writes nothing on either carrier
        # storage word.
        for name, kind, row, photo, video in TOGGLE_SCENARIOS:
            with self.subTest(name):
                is_photo = kind == PHOTO_KIND
                bits = PHOTO_BITS if is_photo else VIDEO_BITS
                old = photo if is_photo else video
                new = old ^ bits[row]
                carrier = PHOTO_CARRIER if is_photo else VIDEO_CARRIER
                target = PHOTO_VA if is_photo else VIDEO_VA
                lab = self.toggle_lab(kind, row, photo, video)
                phases = [lab.call(self.toggle, x0=X0_PAGE),
                          lab.call(PROCESS),
                          lab.call(DISPATCH)]
                for phase in phases:
                    self.assertEqual(phase.exit, 'return')
                # The mask flip: the toggle phase stores the new value,
                # and the word holds it after the run.
                self.assertIn((target, 4, new), phases[0].stores)
                self.assertEqual(read_words(lab, target, 1), (new,))
                # The pair reaches the bank handler: exactly one handler
                # call during dispatch, x0 carrying the dispatch's fixed
                # argument, x1 carrying the message buffer, and the
                # message holding the class, the count and the
                # (carrier id, new mask) entry.
                handlers = [args for callee, args in phases[2].calls
                            if callee == 'bank_handler']
                self.assertEqual(len(handlers), 1)
                self.assertEqual(handlers[0][0], HANDLER_ARG0)
                self.assertEqual(handlers[0][1], HANDLER_MSG)
                self.assertEqual(read_words(lab, HANDLER_MSG, 4),
                                 (BANK_CLASS, 1, carrier, new))
                # The carriers: zero stores on either storage word over
                # the whole pipeline, and both words still hold the
                # factory default.
                hit = [store for phase in phases for store in phase.stores
                       if store[0] in (PHOTO_STORAGE, VIDEO_STORAGE)]
                self.assertEqual(hit, [])
                for storage in (PHOTO_STORAGE, VIDEO_STORAGE):
                    self.assertEqual(read_words(lab, storage, 1), (0,))

    def test_stock_set_is_visible(self):
        # The control for the zero-write assertion: under the stock
        # descriptor words a direct call of the genuine set API writes
        # the video carrier's storage word, so the harness does record
        # stores on the carrier storage words when they happen.
        lab = core_lab(self.eg)
        result = lab.call(SET_API, w0=VIDEO_CARRIER, w1=1, w2=0)
        self.assertEqual(result.exit, 'return')
        self.assertEqual(result.regs['x0'], 0)
        self.assertIn((VIDEO_STORAGE, 4, 1), result.stores)
        self.assertEqual(read_words(lab, VIDEO_STORAGE, 1), (1,))


if __name__ == '__main__':
    unittest.main(verbosity=2)
