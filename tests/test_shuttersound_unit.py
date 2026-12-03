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
an undefined symbol original_<hex> resolves to the stock address <hex>.

Both classes skip without the pinned clang. No firmware is read. The linker
test decodes instructions with capstone.
"""
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from z8patch import compiled  # noqa: E402
from z8patch.linker import link  # noqa: E402
from z8shuttersound.builder import WAV_LABEL_BASE, WAV_LABEL_COUNT  # noqa: E402

SOURCE = 'z8shuttersound/src/firmware.c'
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
UNICORN_SYMBOLS = ('m2_notice_slot', 'm2_notice_retired', 'm2_composite', 'm2_cxx_stop',
                   'm2_flags', 'm2_restore_for_audio', 'mark2_outer_type_text',
                   'mark2_picker_label', 'm2_native_import', 'm2_native_import_buffered',
                   'buffered_read', 'm2_bind_file')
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


if __name__ == '__main__':
    unittest.main(verbosity=2)
