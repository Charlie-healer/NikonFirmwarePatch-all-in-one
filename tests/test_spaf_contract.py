#!/usr/bin/env python3
"""The sp-af contract facts of z8patch.contract.verify_contract (design spec 4.5).

verify_contract takes the two images and the feature list, so the sp-af
facts are image-level: the composition contract re-derives them without
importing the emitter.  The fact list, gated on 'sp-af' like every other
group block (the seven-group compose is all-on fixed):

* dispatcher purity: 0x40F3911C..0x40F433EC equals stock word for word,
  the single exemption being the base opengate Q3 hook word 0x40F3E78C,
  which must decode as an unconditional branch into the opengate unit
  window [0x40950000, 0x40A00000);
* jump-table purity: 0x44EC94B0..0x44ECC1F0 equals stock (the 1,448
  eight-byte entries of the stock table, 11,584 B);
* the chain: 0x4032E130 stays the base shutter-sound label branch, the
  chain patch 0x4032E134 is b 0x401A0040, and exactly one word of the
  whole image branches to 0x4032E134 -- the shutter-sound unit back-jump
  (the word after the label replay slot; 0x40985724 in the frozen recipe);
* the 32 core hook words: each site's word is exactly the pinned branch
  kind (b or bl) and reaches exactly its pinned spaf-core entry, so a
  word pointing at the wrong pinned entry or carrying the wrong link
  bit fails, not just a target outside the entry set;
* the two arena entry words decode as bl 0x401E4000 and b 0x401E5D50, and
  the Z9 slice region 0x401E4500..0x401E5D50 hashes to the pinned digest
  of z8spaf/data/z9-slice.bin;
* the spaf-gate unit window carries the 0x3146415A seeding literal and
  the two seeding constants as MOVZ immediates (0x5F0 photo default,
  0x6F0 video default -- they ride instruction words, not pool
  literals, so the fact decodes the words, and the shape mask pins the
  hw shift bits: a `movz w,#imm,lsl #16` carries the field but loads a
  different value), and the language-35 directory pointer keeps the
  base NFP redirection (the vendored overlay repointed it at its own
  tables).

Two test groups:

* RegistrySyncTests: the contract's own fact tables (the 32 hook-site
  triples and the nine core entries) mirror the emitter ledger of
  z8spaf/patcher.py -- the standalone copy is the pin, the sync test
  keeps the two from drifting apart.  Needs no firmware and no capstone.
* ContractFactTests: the facts over the real seven-group product, built
  once in setUpClass through test_spaf_compose's path (the frozen pins
  feed the six sp-af units through the real load; the class skips
  without the stock fixture or the prebuilt units).  The positive tests
  walk every fact, the fifteen negative controls tamper one byte range
  each and demand the matching fact refuse the image.

Runs through:
uv run --with capstone python3 -B tests/test_spaf_contract.py
"""
import struct
import sys
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_spaf_compose as tsc  # noqa: E402  the build path and the branch codecs
import test_spaf_data  # noqa: E402  the carried-data digest pins
from z8patch import contract  # noqa: E402
from z8spaf import patcher  # noqa: E402

BASE = 0x40160000
Q3_HOOK_VA = 0x40F3E78C          # the base's one edit inside the restored dispatcher
LABEL_VA = 0x4032E130            # the shutter-sound label site sp-af never writes
CHAIN_VA = 0x4032E134            # the sp-af chain patch word
JUMP_TABLE = (0x44EC94B0, 0x44ECC1F0)   # 1,448 eight-byte entries, 11,584 B
SLICE_VA, SLICE_END = 0x401E4500, 0x401E5D50
GATE_WINDOW = (0x401B2000, 0x401B4000)
BACK_JUMP_VA = 0x40985724        # the frozen shutter-sound unit back-jump
LABEL_ENTRY_VA = 0x40985710      # mark2_discovery_label in the frozen recipe


class RegistrySyncTests(unittest.TestCase):
    """The contract's fact tables mirror the emitter ledger (no firmware)."""

    def test_hook_site_table_equals_the_emitter_ledger(self):
        # The 33rd vendored site (0x4032E130) belongs to the shutter-sound
        # group, so the contract table carries exactly the 32 sites the
        # emitter patches, each as a (site, link bit, pinned entry)
        # triple: all three columns mirror the ledger's applied words.
        want = tuple(
            (va, struct.unpack('<I', after)[0] >> 26 == 0x25,
             patcher.CORE_BASE + patcher.CORE_PINNED[symbol])
            for va, symbol, _, after in patcher.HOOK_SITES)
        self.assertEqual(tuple(contract.SPAF_HOOK_SITES), want)

    def test_core_entry_table_equals_the_pinned_offsets(self):
        want = tuple(sorted(patcher.CORE_BASE + off
                            for off in patcher.CORE_PINNED.values()))
        self.assertEqual(tuple(sorted(contract.SPAF_CORE_ENTRIES)), want)


@unittest.skipIf(not tsc.CAPSTONE, 'no capstone for the store census')
class ContractFactTests(unittest.TestCase):
    """The sp-af fact list over the real seven-group compose product."""

    @classmethod
    def setUpClass(cls):
        # One build shared by every test: the frozen pins feed the six
        # sp-af units through the real load path, so the product is the
        # compose Task 11 pinned (87 sp-af edits on the six-group base,
        # the recipe comparison on).  Skips without the stock fixture or
        # the prebuilt unit resources.
        cls.eg, cls.out, cls.report = tsc.build_all()
        cls.chosen = list(tsc.SEVEN)

    def _verify(self, new):
        return contract.verify_contract(self.eg, new, self.chosen)

    def _tamper(self, va, data):
        doctored = bytearray(self.out)
        at = va - BASE
        doctored[at:at + len(data)] = data
        return bytes(doctored)

    def _flip(self, va):
        doctored = bytearray(self.out)
        at = va - BASE
        doctored[at] ^= 0xFF
        return bytes(doctored)

    # ---- positives: every fact holds on the compose product ----

    def test_the_contract_passes_and_reports_the_spaf_facts(self):
        result = self._verify(self.out)
        self.assertEqual(result['status'], 'PASS')
        self.assertIn('sp-af', result)

    def test_the_result_records_the_chain_facts(self):
        chain = self._verify(self.out)['sp-af']['chain']
        self.assertEqual(chain['label'], '0x4032e130 -> 0x%08x' % LABEL_ENTRY_VA)
        self.assertEqual(chain['patch'], '0x4032e134 -> 0x401a0040')
        self.assertEqual(chain['back_jump'], '0x%08x -> 0x4032e134' % BACK_JUMP_VA)

    def test_the_result_records_the_remaining_facts(self):
        result = self._verify(self.out)['sp-af']
        self.assertTrue(result['dispatcher'].startswith(
            '0x40f3911c-0x40f433ec stock-pure; exemption 0x40f3e78c -> 0x4095'))
        self.assertEqual(result['jump_table'], '0x44ec94b0-0x44ecc1f0 stock-pure')
        self.assertEqual(result['core_hooks'], 32)
        self.assertEqual(result['arena'], dict(producer='0x40dff688 -> 0x401e4000',
                                               dualbox='0x403852c4 -> 0x401e5d50'))
        self.assertEqual(result['z9_slice_sha256'],
                         test_spaf_data.PINNED['z9-slice.bin'][1])
        self.assertEqual(result['gate_magic'], '0x3146415a')
        self.assertEqual(result['gate_seeds'], dict(
            photo='movz 0x5f0 at 0x401b2018', video='movz 0x6f0 at 0x401b2020'))

    def test_the_gate_window_carries_the_magic_literal(self):
        window = self.out[GATE_WINDOW[0] - BASE:GATE_WINDOW[1] - BASE]
        self.assertIn(struct.pack('<I', 0x3146415A), window)

    def _gate_movz(self, immediate):
        """(va, word) of the MOVZ word carrying one seeding immediate.

        The shape mask pins the hw shift bits (lsl #0 only): a shifted
        MOVZ carries the immediate field but loads a different value.
        """
        window = self.out[GATE_WINDOW[0] - BASE:GATE_WINDOW[1] - BASE]
        for at in range(0, len(window) - 3, 4):
            word = struct.unpack_from('<I', window, at)[0]
            if (word & 0xFFE00000) == 0x52800000 and (word >> 5) & 0xFFFF == immediate:
                return GATE_WINDOW[0] + at, word
        self.fail('the product carries no MOVZ word with immediate %#x' % immediate)

    def test_the_slice_region_equals_the_carried_bytes(self):
        at = SLICE_VA - BASE
        self.assertEqual(self.out[at:at + SLICE_END - SLICE_VA],
                         (ROOT / 'z8spaf' / 'data' / 'z9-slice.bin').read_bytes())

    # ---- negative 1: the dispatcher Q3 exemption word ----

    def test_negative_q3_word_made_a_non_branch(self):
        # A nop in the exemption slot: the word must stay the base's
        # unconditional branch into the opengate unit window.
        doctored = self._tamper(Q3_HOOK_VA, struct.pack('<I', 0xD503201F))
        with self.assertRaisesRegex(ValueError, 'Q3 hook word'):
            self._verify(doctored)

    def test_negative_q3_word_made_an_out_of_window_branch(self):
        # Still an unconditional branch, but into the spaf-core window:
        # the exemption only accepts the opengate unit window.
        doctored = self._tamper(Q3_HOOK_VA, tsc.encode_branch(Q3_HOOK_VA, 0x401A0000))
        with self.assertRaisesRegex(ValueError, 'Q3 hook word'):
            self._verify(doctored)

    def test_negative_dispatcher_region_extra_edit(self):
        # One extra word inside the restored dispatcher: nothing but the
        # Q3 hook may differ from stock.
        doctored = self._tamper(0x40F41028, struct.pack('<I', 0xD503201F))
        with self.assertRaisesRegex(ValueError, 'dispatcher purity'):
            self._verify(doctored)

    # ---- negative 2: the jump table region ----

    def test_negative_jump_table_byte(self):
        # One flipped byte inside the restored jump table.
        doctored = self._flip(JUMP_TABLE[0] + 0x137)
        with self.assertRaisesRegex(ValueError, 'jump table purity'):
            self._verify(doctored)

    def test_negative_jump_table_tail_byte(self):
        # The stock jump table runs to 0x44ECC1F0 (1,448 entries); the
        # purity span was extended from its first pin at entry 1,384
        # (0x44ECBFF0) to the full table.  A flipped byte past the old
        # endpoint must refuse the image: the purity fact covers every
        # entry of the table.
        for va in (JUMP_TABLE[0] + 0x2B40, JUMP_TABLE[0] + 0x2B41,
                   JUMP_TABLE[1] - 1):
            with self.subTest(hex(va)):
                doctored = self._flip(va)
                with self.assertRaisesRegex(ValueError, 'jump table purity'):
                    self._verify(doctored)

    # ---- negative 3: the chain patch word ----

    def test_negative_chain_word(self):
        # The chain patch branches to a wrong core address (still an
        # unconditional b, so the shape check passes and the target fact
        # is what must refuse it).
        doctored = self._tamper(CHAIN_VA, tsc.encode_branch(CHAIN_VA, 0x401A0000))
        with self.assertRaisesRegex(ValueError, 'chain patch'):
            self._verify(doctored)

    # ---- negative 4: one core hook word ----

    def test_negative_hook_word(self):
        # The first hook site of the ledger branches to 0x401A0004: a
        # core-window address that is not one of the nine pinned entries.
        va, _, _ = contract.SPAF_HOOK_SITES[0]
        doctored = self._tamper(va, tsc.encode_branch(va, 0x401A0004))
        with self.assertRaisesRegex(ValueError, 'core hook'):
            self._verify(doctored)

    def test_negative_hook_word_wrong_pinned_entry(self):
        # The first site retargeted onto a pinned entry that is not its
        # own (the text entry instead of the page entry it froze): the
        # word is still a b onto a pinned core entry, so only the
        # per-site target column of the fact can refuse it.
        va, symbol, _, after = patcher.HOOK_SITES[0]
        target = patcher.CORE_BASE + patcher.CORE_PINNED[symbol]
        other = [entry for entry in contract.SPAF_CORE_ENTRIES
                 if entry != target][0]
        doctored = self._tamper(va, tsc.encode_branch(va, other))
        with self.assertRaisesRegex(ValueError, 'core hook'):
            self._verify(doctored)

    def test_negative_hook_word_wrong_link_bit(self):
        # The first site's branch kind flipped (b becomes bl) with the
        # target unchanged: only the per-site link column of the fact
        # can refuse it.
        va, symbol, _, after = patcher.HOOK_SITES[0]
        target = patcher.CORE_BASE + patcher.CORE_PINNED[symbol]
        link = struct.unpack('<I', after)[0] >> 26 == 0x25
        word = (0x94000000 if not link else 0x14000000) \
            | (((target - va) // 4) & 0x3FFFFFF)
        doctored = self._tamper(va, struct.pack('<I', word))
        with self.assertRaisesRegex(ValueError, 'core hook'):
            self._verify(doctored)

    # ---- negative 5: the Z9 slice region ----

    def test_negative_slice_byte(self):
        # One flipped byte inside the Z9 producer slice.
        doctored = self._flip(SLICE_VA + 0x1001)
        with self.assertRaisesRegex(ValueError, 'Z9 slice'):
            self._verify(doctored)

    # ---- negative 7 and 8: the two gate seeding constants ----

    def _retarget_gate_movz(self, immediate, other):
        """Rewrite one seeding MOVZ immediate, keeping the word a MOVZ."""
        va, word = self._gate_movz(immediate)
        return self._tamper(va, struct.pack('<I', (word & ~0x1FFFE0) | (other << 5)))

    def test_negative_gate_photo_seed_immediate(self):
        # The photo default 0x5F0 moves off its MOVZ word (to 0x5E0, an
        # immediate the gate code never loads): the seeding constant is
        # gone from the placed unit.
        doctored = self._retarget_gate_movz(0x5F0, 0x5E0)
        with self.assertRaisesRegex(ValueError, 'gate seed'):
            self._verify(doctored)

    def test_negative_gate_video_seed_immediate(self):
        # The video default 0x6F0 moves off its MOVZ word (to 0x6E0).
        doctored = self._retarget_gate_movz(0x6F0, 0x6E0)
        with self.assertRaisesRegex(ValueError, 'gate seed'):
            self._verify(doctored)

    def test_negative_gate_seed_shifted_variant(self):
        # The MOVZ shape must pin the hw shift bits: the photo seed word
        # rewritten as `movz w8, #0x5f0, lsl #16` still carries 0x5F0 in
        # its immediate field but loads 0x5F00000, so the fact must
        # refuse the image (a mask that ignores the shift bits accepts
        # the shifted word as the seeding constant).
        va, word = self._gate_movz(0x5F0)
        shifted = word | (1 << 21)          # hw = 01: lsl #16
        doctored = self._tamper(va, struct.pack('<I', shifted))
        with self.assertRaisesRegex(ValueError, 'gate seed'):
            self._verify(doctored)

    # ---- negative: the gate magic literal ----

    def test_negative_gate_magic_literal(self):
        # The seeded marker corrupted in its pool form at the unit tail:
        # the in-gate mask seeding is gone, so the magic fact must refuse
        # the image.  The patcher suite holds the emitter-side negative
        # (a gate unit without the literal); this is the contract-side
        # control over the built product.
        window = self.out[GATE_WINDOW[0] - BASE:GATE_WINDOW[1] - BASE]
        at = window.index(struct.pack('<Q', 0x3146415A)) + GATE_WINDOW[0]
        doctored = self._tamper(at, struct.pack('<Q', 0x3146415B))
        with self.assertRaisesRegex(ValueError, 'gate magic'):
            self._verify(doctored)

    # ---- negative 6: the language-35 directory pointer ----

    def test_negative_language35_pointer(self):
        # The vendored overlay repointed the language-35 directory at its
        # own tables; the native build keeps the base NFP redirection, so
        # a foreign pointer must be refused.  The shared language-table
        # fact owns the byte and fires first; the sp-af mirror fact sits
        # right behind it inside the sp-af gate.
        doctored = self._tamper(0x4327C6B8, struct.pack('<Q', 0x40A50000))
        with self.assertRaisesRegex(ValueError, 'language table position'):
            self._verify(doctored)


if __name__ == '__main__':
    unittest.main(verbosity=2)
