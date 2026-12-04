#!/usr/bin/env python3
"""Native shutter sound unit: the unity build in its code cave.

The unit is one translation unit, z8shuttersound/src/firmware.c. It pulls in
the nine vendored mark2 sources and the file-scope hook assembly. These tests
compile and link it through z8patch.compiled, as the build does. They pin the
structure that the patcher and the unicorn integration tests rely on:

* the entry (the m2_notice_slot forwarding stub) sits at the cave base
  0x40981000, and the unit ends before the read-only table windows at
  0x40986000;
* the ten displaced-instruction slots are zero in the compiled unit (the
  build refills them from the user's own firmware image);
* every symbol that the unicorn tests resolve by name survives the unity
  build, because an inline step can delete a symbol without a warning;
* the hand-written hook assembly carries the pinned label constants and the
  ten back-jumps, and it does not pin its own layout.

LinkerOriginalSymbolTests covers the linker rule that the ten back-jumps need:
an undefined symbol original_<hex> resolves to the stock address <hex>. Only an
undefined symbol qualifies: a symbol that the unit defines under such a name is
a unit symbol.

ShuttersoundFreezeTests covers builder.freeze, the maintainer tool that returns
the recipe of resources/shuttersound.json. The recipe holds the unit as the
linker emits it (ten replay slots zero), the hash of the unit with the ten stock
words filled in, the symbol table and the record layout dump. The same class
covers the dump that tools/compile_units.py writes next to a candidate unit.

The two compile classes skip without the pinned clang. The freeze class also
needs the stock firmware at firmware/Z_8_0311.bin. No other class reads the
firmware. Instruction decoding uses capstone.
"""
import contextlib
import hashlib
import io
import json
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from z8patch import compiled  # noqa: E402
from z8patch.linker import link  # noqa: E402
from z8shuttersound import builder  # noqa: E402
from z8shuttersound.builder import WAV_LABEL_BASE, WAV_LABEL_COUNT  # noqa: E402

SOURCE = 'z8shuttersound/src/firmware.c'
FIRMWARE = ROOT / 'firmware' / 'Z_8_0311.bin'
# The stock sites of the ten replayed instructions (spec 2.3). A stock image
# address sits at that address minus EG_BASE, the load address of module 2.
SITES = dict(api=0x40E3133C, pcm=0x40D23C4C, flags=0x40F9C5CC, terminal=0x40F9CDA0,
             fast_timer=0x40F9CC64, composite=0x40F9CFA4, cxx_stop=0x40F9D00C,
             notice_sync_end=0x40E35420, notice_async_end=0x40E35590, label=0x4032E130)
EG_BASE = 0x40160000
# The cave window of SPECS['shuttersound']: unit base and the first read-only table window.
CAVE, LIMIT = 0x40981000, 0x40986000
UNIT_FLAGS = ['-fno-pic', '-march=armv8-a', '-mno-outline-atomics',
              '-DM2_CONFIRM_IMPORT=1', '-DM2_CONFIRM_RETRY=1', '-DM2_STAGED_CONFIRM=1']
# Replay slots for original instructions (spec 2.3). The build fills them from the input image.
DISPLACED = ('api', 'pcm', 'flags', 'terminal', 'fast_timer', 'composite',
             'cxx_stop', 'notice_sync_end', 'notice_async_end', 'label')
# The stock address that each hook returns to after its replayed instruction (spec 2.3).
CONTINUE = dict(api=0x40E31340, pcm=0x40D23C50, flags=0x40F9C5D0, terminal=0x40F9CDA4,
                fast_timer=0x40F9CC68, composite=0x40F9CFA8, cxx_stop=0x40F9D010,
                notice_sync_end=0x40E35424, notice_async_end=0x40E35594, label=0x4032E134)
# Symbols that verify_integration.py and verify_staged.py resolve by name (SYMS[...] and Lab.call('...')).
# m2_import is the import boundary of the Lab: its entry must stay a call target of the unit.
UNICORN_SYMBOLS = ('m2_notice_slot', 'm2_notice_retired', 'm2_composite', 'm2_cxx_stop',
                   'm2_flags', 'm2_restore_for_audio', 'mark2_outer_type_text',
                   'mark2_picker_label', 'm2_import', 'm2_native_import',
                   'm2_native_import_buffered', 'buffered_read', 'm2_bind_file')
# The Interfaces block of the plan: the entry stub and its target, the callback
# vector, the unit entries that the recipe edits name, and the nine hook_*
# labels (the tenth site, label, is mark2_discovery_label).
ENTRY_SYMBOLS = ('m2_notice_slot', 'm2_notice_slot_impl', 'callback_slots',
                 'mark2_discovery_label', 'mark2_discovery_submit', 'mark2_sound_refresh',
                 'mark2_outer_type_text')


def _clang():
    """Locate the maintainer clang for the aarch64 unit build, or None."""
    found = shutil.which('clang')
    if found:
        return found
    local = ROOT.parent / 'tools' / 'llvm-19.1.7' / 'bin' / 'clang'
    return str(local) if local.is_file() else None


CLANG = _clang()


@unittest.skipIf(CLANG is None, 'no clang for the aarch64 unit build')
class ShuttersoundUnitTests(unittest.TestCase):
    linked = None

    def compile(self):
        """Compile and link the unit as the build does; return (bytes, {symbol: va}) once per class."""
        if type(self).linked is None:
            code, observed = compiled.compile_unit('shuttersound', CLANG)
            symbols = {name: int(sym['va'], 16) for name, sym in observed['symbols'].items()}
            type(self).linked = bytes(code), symbols
        return type(self).linked

    def test_specs_entry(self):
        spec = compiled.SPECS['shuttersound']
        self.assertEqual(spec, dict(source=SOURCE, flags=compiled.FLAGS + UNIT_FLAGS,
                                    cave=CAVE, limit=LIMIT, entry='m2_notice_slot'))

    def test_source_fingerprint_covers_the_vendored_sources(self):
        # The fingerprint covers the unity source and every vendored mark2 source, at its pinned bytes.
        manifest = json.loads((ROOT / 'z8shuttersound' / 'source-provenance.json').read_text(encoding='utf-8'))
        expected = {SOURCE} | {'z8shuttersound/firmware/' + name for name in manifest['files']}
        fingerprint = compiled.source_files('shuttersound')
        self.assertEqual(set(fingerprint), expected)
        self.assertEqual(len(manifest['files']), 9)
        for name, entry in manifest['files'].items():
            self.assertEqual(fingerprint['z8shuttersound/firmware/' + name], entry['adapted_sha256'], name)

    def test_entry_at_cave_base_and_size_bound(self):
        code, symbols = self.compile()
        self.assertEqual(symbols['m2_notice_slot'], CAVE)
        self.assertLessEqual(len(code), LIMIT - CAVE)

    def test_displaced_slots_are_zero(self):
        code, symbols = self.compile()
        self.assertEqual(sorted(name for name in symbols if name.startswith('displaced_')),
                         sorted('displaced_' + name for name in DISPLACED))
        for name in DISPLACED:
            at = symbols['displaced_' + name] - CAVE
            self.assertEqual(code[at:at + 4], bytes(4), name)

    def test_unit_symbol_set(self):
        code, symbols = self.compile()
        missing = [name for name in ENTRY_SYMBOLS if name not in symbols]
        self.assertEqual(missing, [])
        hooks = tuple('hook_' + name for name in DISPLACED if name != 'label')
        self.assertEqual([name for name in hooks if name not in symbols], [])
        thunks = tuple('notice_slot_%d' % i for i in range(64))
        self.assertEqual([name for name in thunks if name not in symbols], [])
        # .rodata.callbacks holds one qword per thunk, in slot order.
        table = symbols['callback_slots'] - CAVE
        for i, thunk in enumerate(thunks):
            self.assertEqual(int.from_bytes(code[table + 8 * i:table + 8 * i + 8], 'little'),
                             symbols[thunk], thunk)

    def test_unicorn_symbols_present(self):
        _, symbols = self.compile()
        # The pinned list stays in step with the names the unicorn scripts resolve by name.
        used = set()
        for script in ('verify_integration.py', 'verify_staged.py'):
            text = (ROOT / 'z8shuttersound' / script).read_text(encoding='utf-8')
            used |= set(re.findall(r"SYMS\['(\w+)'\]", text)) | set(re.findall(r"\.call\('(\w+)'", text))
        self.assertEqual(used, set(UNICORN_SYMBOLS))
        self.assertEqual([name for name in UNICORN_SYMBOLS if name not in symbols], [])

    def test_source_has_no_org_and_pinned_label_constants(self):
        text = (ROOT / SOURCE).read_text(encoding='utf-8')
        self.assertNotIn('.org', text)
        # Interception range: WAV_LABEL_BASE up to (not including) WAV_LABEL_BASE + WAV_LABEL_COUNT.
        first, end = 'cmp w1,#%#x' % WAV_LABEL_BASE, 'cmp w1,#%#x' % (WAV_LABEL_BASE + WAV_LABEL_COUNT)
        self.assertEqual((first, end), ('cmp w1,#0xd00', 'cmp w1,#0xd15'))
        self.assertEqual(text.count(first), 1)
        self.assertEqual(text.count(end), 1)

    def test_back_jumps_name_the_pinned_continue_addresses(self):
        text = (ROOT / SOURCE).read_text(encoding='utf-8')
        jumps = re.findall(r'\bb original_([0-9a-f]+)\b', text)
        self.assertCountEqual(jumps, ['%x' % CONTINUE[name] for name in DISPLACED])
        self.assertEqual(len(jumps), len(DISPLACED))

    def test_back_jumps_decode_to_the_continue_addresses(self):
        # The source names the ten addresses; this checks the linked unit. The
        # back-jump is the word after its replay slot. Through the real linker,
        # each one must branch to the stock address that spec 2.3 names.
        import capstone
        decode = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM)
        code, symbols = self.compile()
        for name in DISPLACED:
            jump = symbols['displaced_' + name] - CAVE + 4
            (ins,) = decode.disasm(code[jump:jump + 4], CAVE + jump)
            self.assertEqual((ins.mnemonic, ins.op_str), ('b', '#0x%x' % CONTINUE[name]), name)


@unittest.skipIf(CLANG is None, 'no clang for the aarch64 unit build')
class LinkerOriginalSymbolTests(unittest.TestCase):
    """The C-unit linker resolves an undefined symbol original_<hex> to the stock
    address <hex>. Unit hooks name a back-jump into the stock code this way (the
    z8videoorientation/src/hooks.S convention)."""

    CAVE, LIMIT = 0x40981000, 0x40982000

    def link_probe(self, *lines):
        """Compile a translation unit that holds only the given assembly, then link it."""
        with tempfile.TemporaryDirectory(prefix='nikon-original-symbol-') as folder:
            source, obj = Path(folder) / 'probe.c', Path(folder) / 'probe.o'
            source.write_text('__asm__(\n' + ''.join('"%s\\n"\n' % line for line in lines) + ');\n',
                              encoding='utf-8')
            build = subprocess.run([CLANG, *compiled.FLAGS, '-c', str(source), '-o', str(obj)],
                                   capture_output=True, text=True)
            self.assertEqual(build.returncode, 0, build.stderr)
            return link(obj.read_bytes(), self.CAVE, self.LIMIT, 'probe_entry')

    def test_linker_resolves_original_symbols(self):
        import capstone
        decode = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM)
        head = ('.globl probe_entry', 'probe_entry:')
        # In range: the branch goes to the stock address, and the relocation
        # record keeps the back-jump visible to the callers of link().
        code, _, _, relocations = self.link_probe(*head, '    b original_40e31340')
        (ins,) = decode.disasm(bytes(code), self.CAVE)
        self.assertEqual((ins.mnemonic, ins.op_str), ('b', '#0x40e31340'))
        self.assertEqual([(r['symbol'], r['resolved']) for r in relocations],
                         [('original_40e31340', '0x40e31340')])
        # Out of the +-128 MB range of a direct branch.
        with self.assertRaisesRegex(ValueError, 'Invalid AArch64 object or relocation'):
            self.link_probe(*head, '    b original_90000000')
        # An undefined symbol with another name stays unresolved. original_api is
        # the defined label next to the back-jumps in the unit; a prefix match
        # on original_ must not turn such a name into an address.
        for name in ('continue_api', 'original_api'):
            with self.subTest(symbol=name), self.assertRaisesRegex(ValueError, 'unresolved symbol'):
                self.link_probe(*head, '    b ' + name)
        # Only a direct branch can name a stock address.
        with self.assertRaisesRegex(ValueError, 'unresolved symbol'):
            self.link_probe(*head, '    nop', '    .quad original_40e31340')

    def test_defined_original_symbol_is_not_a_stock_address(self):
        head = ('.globl probe_entry', 'probe_entry:')
        # The rule reads undefined symbols only. A symbol that the unit defines
        # under such a name is a unit symbol, so the linker must not turn its
        # branch into a jump to the stock address. Two such definitions: a global
        # label in an allocated section that stays empty (the linker places only
        # sections that hold bytes), and a common symbol. The label must be
        # global: a relocation to a local label names its section symbol instead.
        allocated = ('    .section .rodata.empty,\\"a\\"', '    .globl original_40e31340',
                     'original_40e31340:', '    .previous')
        common = ('    .comm original_40e31340,4,4',)
        for label, define in (('allocated section', allocated), ('common symbol', common)):
            with self.subTest(defined=label), self.assertRaisesRegex(ValueError, 'unresolved symbol'):
                self.link_probe(*head, *define, '    b original_40e31340')


@unittest.skipIf(CLANG is None or not FIRMWARE.is_file(), 'needs the pinned clang and the stock firmware fixture')
class ShuttersoundFreezeTests(unittest.TestCase):
    """builder.freeze returns the recipe of resources/shuttersound.json for the unit
    as z8patch.compiled links it today. The class freezes once, and the tests read
    the result. The unit and its symbol table come from a second compile, so that
    the recipe is checked against the compiler and not against freeze itself."""

    @classmethod
    def setUpClass(cls):
        from z8prores.package import Package
        cls.stock_eg = Package(FIRMWARE.read_bytes()).eg
        cls.recipe = builder.freeze(CLANG, cls.stock_eg)
        code, cls.observed = compiled.compile_unit('shuttersound', CLANG)
        cls.code = bytes(code)
        cls.symbols = {name: int(sym['va'], 16) for name, sym in cls.observed['symbols'].items()}

    def test_freeze_recipe_shape(self):
        recipe = self.recipe
        self.assertEqual(set(recipe), {'bytes', 'sha256', 'filled_sha256', 'compiler', 'symbols', 'record_layouts'})
        self.assertNotEqual(recipe['sha256'], recipe['filled_sha256'])
        # sha256 hashes the zero-slot unit: the bytes that ship, and that compiled.json pins.
        self.assertEqual((recipe['bytes'], recipe['sha256']),
                         (len(self.code), hashlib.sha256(self.code).hexdigest()))
        self.assertEqual(recipe['compiler'], self.observed['compiler'])

    def test_freeze_fill_matches_stock_words(self):
        # Build the filled unit by hand: the unit as the linker emits it, with the
        # stock word of each spec 2.3 site in that replay slot. freeze must hash
        # exactly this unit.
        filled = bytearray(self.code)
        for name in DISPLACED:
            at, site = self.symbols['displaced_' + name] - CAVE, SITES[name] - EG_BASE
            filled[at:at + 4] = self.stock_eg[site:site + 4]
            self.assertNotEqual(filled[at:at + 4], bytes(4), name)
        self.assertEqual(builder.fill(self.code, self.symbols, self.stock_eg), bytes(filled))
        self.assertEqual(hashlib.sha256(filled).hexdigest(), self.recipe['filled_sha256'])

    def test_record_layouts_cover_state_and_picker(self):
        dump = self.recipe['record_layouts']
        self.assertIn('struct state', dump)
        self.assertIn('struct picker', dump)
        # verify_integration.py finds the two records by these lines and reads
        # each field up to [sizeof=. Parse the dump the same way.
        layouts, current = {}, None
        for line in dump.splitlines():
            record = re.fullmatch(r'\s*0 \| struct (state|picker)', line)
            if record:
                current = record.group(1)
                self.assertNotIn(current, layouts, 'a record is dumped once')
                layouts[current] = {}
            elif current is None:
                continue
            elif '[sizeof=' in line:
                current = None
            else:
                field = re.fullmatch(r'\s*(\d+) \|   (?!  ).*\b(\w+)', line)
                if field:
                    layouts[current][field.group(2)] = int(field.group(1))
        self.assertEqual(sorted(layouts), ['picker', 'state'])
        self.assertIn('slots', layouts['state'])
        self.assertIn('raw_first_hash', layouts['picker'])
        # The dump must not depend on the checkout: no absolute path of this tree.
        self.assertNotIn(str(ROOT), dump)

    def test_freeze_symbols_are_address_sorted_lines(self):
        # verify_integration.py:10 splits each line of symbols.txt on whitespace
        # into address, type and name. Every unit symbol is one line, in address
        # order. The mapping symbols $x and $d stay out, as they do in nm -n output.
        rows = [line.split() for line in self.recipe['symbols']]
        self.assertTrue(all(len(row) == 3 for row in rows), rows)
        self.assertIn('$x', self.symbols)
        expected = {name: va for name, va in self.symbols.items() if not name.startswith('$')}
        self.assertEqual({row[2]: int(row[0], 16) for row in rows}, expected)
        self.assertEqual([row[0] for row in rows], ['%016x' % va for va in sorted(expected.values())])
        self.assertEqual(rows[0], ['%016x' % CAVE, rows[0][1], 'm2_notice_slot'])

    def test_freeze_rejects_any_other_module(self):
        # The recipe pins bytes that come from the input. Only the exact stock module freezes.
        doctored = bytearray(self.stock_eg)
        doctored[0x40E3133C - EG_BASE] ^= 1
        for label, bad in (('doctored', bytes(doctored)), ('truncated', self.stock_eg[:-2]), ('empty', b'')):
            with self.subTest(input=label), self.assertRaisesRegex(ValueError, 'exact original Z8 C3.11 MAIN module'):
                builder.freeze(CLANG, bad)

    def test_fill_rejects_a_damaged_call_site(self):
        # The two shape checks that freeze carries over from the stacked build():
        # 0x40e31304 calls the api site 0x40e3133c, and 0x40e314a4 is a BL. Both
        # words come from the input image.
        nop, self_call = 0xD503201F, 0x94000000
        for label, edits in (('0x40e31304 is not a BL', {0x40E31304: nop}),
                             ('0x40e31304 calls elsewhere', {0x40E31304: self_call}),
                             ('0x40e314a4 is not a BL', {0x40E314A4: nop})):
            doctored = bytearray(self.stock_eg)
            for va, word in edits.items():
                struct.pack_into('<I', doctored, va - EG_BASE, word)
            with self.subTest(damage=label), self.assertRaises(ValueError):
                builder.fill(self.code, self.symbols, bytes(doctored))

    def test_fill_rejects_a_slot_that_is_not_zero(self):
        # The source carries .inst 0 in each replay slot. A word that is already
        # there would hide a wrong fill, so fill refuses it, in each of the ten slots.
        for name in DISPLACED:
            code = bytearray(self.code)
            at = self.symbols['displaced_' + name] - CAVE
            code[at:at + 4] = b'\x01\x00\x00\x00'
            with self.subTest(slot=name), self.assertRaisesRegex(ValueError, 'displaced_' + name):
                builder.fill(bytes(code), self.symbols, self.stock_eg)
        # A unit without one of the ten slot symbols is refused as well.
        symbols = {name: va for name, va in self.symbols.items() if name != 'displaced_label'}
        with self.assertRaisesRegex(ValueError, 'displaced_label'):
            builder.fill(self.code, symbols, self.stock_eg)

    def test_compile_units_publishes_the_record_layouts(self):
        # tools/compile_units.py writes the dump next to the candidate bytes of a
        # unit that requests it, and writes nothing extra for the other units.
        from tools import compile_units
        with tempfile.TemporaryDirectory(prefix='nikon-compile-units-') as folder:
            out = Path(folder) / 'candidates'
            specs = {name: compiled.SPECS[name] for name in ('shared', 'shuttersound')}
            argv = ['compile_units.py', '--output', str(out), '--compiler', CLANG]
            with mock.patch.object(compile_units, 'SPECS', specs), mock.patch('sys.argv', argv), \
                    contextlib.redirect_stdout(io.StringIO()) as printed:
                compile_units.main()
            self.assertEqual(sorted(path.name for path in out.iterdir()),
                             ['compiled.json', 'shared.bin', 'shuttersound.bin', 'shuttersound.record-layouts.txt'])
            self.assertEqual([line.split()[0] for line in printed.getvalue().splitlines()], ['shared', 'shuttersound'])
            units = json.loads((out / 'compiled.json').read_text(encoding='utf-8'))['units']
            self.assertEqual(sorted(units), ['shared', 'shuttersound'])
            # The candidate unit is the zero-slot unit of the recipe.
            self.assertEqual((units['shuttersound']['bytes'], units['shuttersound']['sha256']),
                             (self.recipe['bytes'], self.recipe['sha256']))
            self.assertEqual(hashlib.sha256((out / 'shuttersound.bin').read_bytes()).hexdigest(), self.recipe['sha256'])
            self.assertEqual((out / 'shuttersound.record-layouts.txt').read_text(encoding='utf-8'),
                             self.recipe['record_layouts'])


class BranchTargetTests(unittest.TestCase):
    """branch_target is the shape check's BL decoder: imm26 counts words and is signed."""

    def test_forward_backward_and_self(self):
        at = 0x40E31304
        # The stock api call: BL +14 words lands on the hook site 0x40E3133C.
        self.assertEqual(builder.branch_target(0x9400000E, at), 0x40E3133C)
        # BL -2 words. An unsigned imm26 would decode this to a far higher address.
        self.assertEqual(builder.branch_target(0x97FFFFFE, at), at - 8)
        self.assertEqual(builder.branch_target(0x14000000, at), at)
        self.assertEqual(builder.branch_target(0x14000001, at), at + 4)


if __name__ == '__main__':
    unittest.main(verbosity=2)
