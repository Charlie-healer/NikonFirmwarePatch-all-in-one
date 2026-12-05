#!/usr/bin/env python3
"""patch.py, the single-product CLI: no feature selection, and the --keep artifacts.

The seven feature groups are one product (spec 4.1, 4.6 and 4.7 of the native
shutter sound design), so the CLI takes no choice of groups:

* a bare invocation, with the input, --version and --output only, builds all
  seven groups and never reads stdin. The interactive menu is gone, with its
  --interactive option;
* argparse refuses the retired --features option before anything of main()
  runs, so a subset on the command line writes nothing;
* --keep DIR receives the three inputs of the shutter-sound emulation Lab,
  z8shuttersound/verify_integration.py. payload.bin is module 2 of the built
  firmware without its CRC16, symbols.txt is the symbol table of the
  shutter-sound unit as nm -n lines (address, type, name), and
  record-layouts.txt is the record layout dump of the unit. Prebuilt mode
  keeps the dump of the reviewed recipe, source mode the dump of the compiler
  that builds the unit. The keep directory must lie outside the output
  directory: patch.py refuses a nested one before it reads the input, because
  it creates the keep directory first and the output directory then. A keep
  directory that already exists is refused at the same place, and --check
  cannot be combined with --keep: argparse refuses that before main() runs;
* record-layouts.txt is also read the way the Lab reads it. The Lab keeps the
  direct fields of struct state and struct picker with two expressions, and
  it takes the field raw_first_hash of struct picker as the mark of the
  staged-IO unit. One test of PatchCliArgumentsTests compares those
  expressions with the source of the Lab.

The type column of symbols.txt is `?`: z8patch.compiled reports no symbol
type, so the pinned table carries the letter nm prints for a type it cannot
classify. The Lab reads the address and the name only.

Every CLI run starts the real script with stdin at /dev/null, so a prompt ends
the run at once, and writes into a temporary directory that goes away
afterwards. The tests need capstone, which patch.py imports through features.
The build tests also need the stock firmware fixture and the reviewed prebuilt
units, run with no compiler on PATH, and skip without them.
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import patch  # noqa: E402
from features import FEATURES  # noqa: E402
from z8prores.package import Package, PACKAGE_BYTES, sha  # noqa: E402
from z8shuttersound import builder  # noqa: E402

CLI = ROOT / 'patch.py'
FIRMWARE = ROOT / 'firmware' / 'Z_8_0311.bin'
RECIPE = ROOT / 'resources' / 'shuttersound.json'
# Module 2 of the official package, CRC16 included: no product grows it.
MODULE_BYTES = 81807711
PROFILE_ID = 'z8-c311-groups-v2-1111111'            # the one reviewed combination
VERSION, TAG = '00.00', 't0'
OUTPUT_NAME = 'Z_8_' + VERSION.replace('.', '') + '.bin'
OUTPUT_FILES = {OUTPUT_NAME, 'manifest.json', 'SHA256SUMS.txt'}
KEEP_FILES = {'payload.bin', 'symbols.txt', 'record-layouts.txt'}
# The cave base of the shutter-sound unit (spec 4.2): the address of its entry stub.
UNIT_BASE = 0x40981000
# One nm -n line: the address in 16 hex digits, one type letter or `?`, and the name.
NM_LINE = re.compile(r'([0-9a-f]{16}) ([A-Za-z?]) (\S+)')
# The reviewed prebuilt units: compiled.json names the resource of each one.
UNITS = json.loads((ROOT / 'resources' / 'compiled.json').read_text(encoding='utf-8'))['units']
PREBUILT = all((ROOT / unit['resource']).is_file() for unit in UNITS.values())
# Prebuilt mode needs no compiler, so the build tests run without one.
NO_COMPILER = dict(os.environ, PATH='')


def run(*arguments):
    """The real CLI, with stdin at /dev/null and no compiler on PATH."""
    return subprocess.run([sys.executable, '-B', str(CLI), *map(str, arguments)],
                          stdin=subprocess.DEVNULL, capture_output=True, text=True,
                          env=NO_COMPILER)


def symbols(keep):
    """The symbol table of the keep directory, read with the expression of the Lab."""
    lines = (keep / 'symbols.txt').read_text(encoding='utf-8').splitlines()
    return lines, {v[2]: int(v[0], 16) for l in lines if len(v := l.split()) == 3}


# The two expressions of the Lab (z8shuttersound/verify_integration.py:12-18): a line that
# opens the dump of struct state or struct picker, and a line of one direct field of it.
LAB_RECORD = re.compile(r'\s*0 \| struct (state|picker)$')
LAB_FIELD = re.compile(r'\s*(\d+) \|   (?!  ).*\b(\w+)$')
# The same three expressions, as literals in the source of the Lab. One test compares
# them with that source, so this reader stays the reader of the Lab.
LAB_SOURCE = ROOT / 'z8shuttersound' / 'verify_integration.py'
LAB_LITERALS = (
    r"re.match(r'\s*0 \| struct (state|picker)$',l)",
    r"re.match(r'\s*(\d+) \|   (?!  ).*\b(\w+)$',l)",
    "STAGED='raw_first_hash' in LAY['picker']",
)
# How the two Lab suites look a field up by name. field('x') and pointer('x') read struct
# state. The same calls with True as the second argument read struct picker. A subscript of
# LAY names its record. Each pattern yields the name twice, once per alternative.
LAB_SOURCES = (LAB_SOURCE, ROOT / 'z8shuttersound' / 'verify_staged.py')
LAB_LOOKUPS = {
    'state': re.compile(r"\.(?:field|pointer)\('(\w+)'\)|LAY\['state'\]\['(\w+)'\]"),
    'picker': re.compile(r"\.(?:field|pointer)\('(\w+)'\s*,\s*True\)|LAY\['picker'\]\['(\w+)'\]"),
}


def lab_layouts(dump):
    """Read one record layout dump the way the Lab reads it.

    Return (layouts, staged). layouts maps each of the two records to
    {field: byte offset} for its direct fields. staged is True when struct
    picker has the field raw_first_hash: the Lab takes it as the mark of the
    staged-IO unit.
    """
    layouts, current = {}, None
    for line in dump.splitlines():
        record = LAB_RECORD.match(line)
        if record:
            current = record.group(1)
            layouts[current] = {}
            continue
        if current and '[sizeof=' in line:
            current = None
        if current:
            field = LAB_FIELD.match(line)
            if field:
                layouts[current][field.group(2)] = int(field.group(1))
    return layouts, 'raw_first_hash' in layouts.get('picker', {})


def lab_field_names(record):
    """The names that the two Lab suites look up in struct `record` by name."""
    names = set()
    for source in LAB_SOURCES:
        for first, second in LAB_LOOKUPS[record].findall(source.read_text(encoding='utf-8')):
            names.add(first or second)
    return names


class PatchCliArgumentsTests(unittest.TestCase):
    """The selection options are gone, --keep takes its record layouts from the code source,
    and the three refusals of a bad --keep call come before the build."""

    def test_features_flag_removed(self):
        with tempfile.TemporaryDirectory(prefix='nikon-patch-cli-') as folder:
            tmp = Path(folder)
            # A missing input and a fresh output directory: argparse must refuse each
            # retired option before main() reads anything, so nothing is written.
            retired = (['--features', 'video-recording'], ['--interactive'])
            for i, flag in enumerate(retired):
                with self.subTest(flag=flag):
                    out = tmp / ('out%d' % i)
                    result = run(tmp / 'no-such-firmware.bin', *flag,
                                 '--version', VERSION, '--tag', TAG, '--output', out)
                    self.assertNotEqual(result.returncode, 0, 'patch.py accepted ' + ' '.join(flag))
                    self.assertIn('unrecognized arguments: ' + ' '.join(flag), result.stderr)
                    self.assertFalse(out.exists(), 'the rejected run wrote output')

    def test_keep_record_layouts_follow_the_code_source(self):
        recipe = json.loads(RECIPE.read_text(encoding='utf-8'))
        with tempfile.TemporaryDirectory(prefix='nikon-patch-cli-') as folder:
            for code_source in ('prebuilt', 'source'):
                with self.subTest(code_source=code_source):
                    keep = Path(folder) / code_source
                    dump = 'record layouts of the compiler under test\n'
                    with mock.patch.object(builder, 'record_layouts', return_value=dump) as layouts:
                        patch.keep_inputs(keep, b'', code_source, 'clang-under-test')
                    kept = (keep / 'record-layouts.txt').read_text(encoding='utf-8')
                    if code_source == 'source':
                        layouts.assert_called_once_with('clang-under-test')
                        self.assertEqual(kept, dump)
                    else:
                        # Prebuilt mode runs no compiler: the reviewed dump is the one to keep.
                        layouts.assert_not_called()
                        self.assertEqual(kept, recipe['record_layouts'])

    def test_lab_layout_reader_follows_the_lab_source(self):
        # lab_layouts reads a kept dump with the expressions of the Lab. The Lab writes
        # them as literals, so each one must still stand in its source.
        source = LAB_SOURCE.read_text(encoding='utf-8')
        for literal in LAB_LITERALS:
            with self.subTest(literal=literal):
                self.assertIn(literal, source)
        # The lookups that lab_field_names collects are real: each record has some.
        for record, names in (('state', lab_field_names('state')), ('picker', lab_field_names('picker'))):
            with self.subTest(record=record):
                self.assertTrue(names, 'no field lookup of struct ' + record + ' was found')

    def test_keep_inside_output_is_refused_before_the_build(self):
        with tempfile.TemporaryDirectory(prefix='nikon-patch-cli-') as folder:
            tmp = Path(folder)
            # A sparse file of the firmware length. It is not the official firmware: a run
            # that reaches the input check stops there with another message. So the refusal
            # of the keep directory proves that it comes before the input check, and so
            # before the build.
            fake = tmp / 'firmware.bin'
            with fake.open('wb') as f:
                f.truncate(PACKAGE_BYTES)
            out = tmp / 'out'
            # Three nestings: a child of the output directory, the output directory
            # itself, and that child again behind `..`.
            nested = (out / 'keep', out, tmp / 'decoy' / '..' / 'out' / 'keep')
            for keep in nested:
                with self.subTest(keep=str(keep.relative_to(tmp))):
                    result = run(fake, '--version', VERSION, '--tag', TAG,
                                 '--output', out, '--keep', keep)
                    self.assertNotEqual(result.returncode, 0,
                                        'patch.py accepted a keep directory inside '
                                        'the output directory')
                    self.assertIn('Keep directory must not lie inside the output directory',
                                  result.stderr)
                    self.assertFalse(out.exists(), 'the refused run created the output directory')
                    self.assertFalse((tmp / 'decoy').exists(),
                                     'the refused run created a parent of the keep directory')
            self.assertEqual([p.name for p in tmp.iterdir()], ['firmware.bin'])

    def test_keep_directory_that_exists_is_refused_before_the_build(self):
        with tempfile.TemporaryDirectory(prefix='nikon-patch-cli-') as folder:
            tmp = Path(folder)
            # The sparse file of the test above, for the same reason: a run that reaches the
            # input check stops there with another message.
            fake = tmp / 'firmware.bin'
            with fake.open('wb') as f:
                f.truncate(PACKAGE_BYTES)
            keep = tmp / 'keep'
            keep.mkdir()
            (keep / 'earlier.txt').write_text('earlier content\n', encoding='utf-8')
            out = tmp / 'out'
            result = run(fake, '--version', VERSION, '--tag', TAG, '--output', out, '--keep', keep)
            self.assertNotEqual(result.returncode, 0,
                                'patch.py accepted a keep directory that already exists')
            self.assertIn('Keep directory already exists; use a new directory', result.stderr)
            # The refusal comes before the input check, and so before the build: no output
            # directory, and the keep directory keeps its earlier content.
            self.assertFalse(out.exists(), 'the refused run created the output directory')
            self.assertEqual([p.name for p in keep.iterdir()], ['earlier.txt'])
            self.assertEqual((keep / 'earlier.txt').read_text(encoding='utf-8'), 'earlier content\n')

    def test_check_with_keep_is_refused_before_main(self):
        with tempfile.TemporaryDirectory(prefix='nikon-patch-cli-') as folder:
            tmp = Path(folder)
            # argparse refuses the combination before main() runs. So nothing reads the
            # missing input, and nothing creates the keep directory.
            keep = tmp / 'keep'
            result = run(tmp / 'no-such-firmware.bin', '--check', '--keep', keep)
            self.assertNotEqual(result.returncode, 0, 'patch.py accepted --check with --keep')
            self.assertIn('error: --check cannot be combined with output options', result.stderr)
            self.assertFalse(keep.exists(), 'the refused run created the keep directory')
            self.assertEqual([p.name for p in tmp.iterdir()], [])


@unittest.skipUnless(FIRMWARE.is_file() and PREBUILT,
                     'needs the stock firmware fixture and the reviewed prebuilt units')
class PatchCliBuildTests(unittest.TestCase):
    """The real build on the stock firmware fixture, without and with --keep."""

    def test_default_builds_all_seven_without_interaction(self):
        self.assertEqual(len(FEATURES), 7)
        with tempfile.TemporaryDirectory(prefix='nikon-patch-cli-') as folder:
            tmp = Path(folder)
            out = tmp / 'out'
            result = run(FIRMWARE, '--version', VERSION, '--tag', TAG, '--output', out)
            self.assertEqual(result.returncode, 0, result.stderr)
            # The three output files, and nothing beside the output directory: --keep is opt-in.
            self.assertEqual({p.name for p in out.iterdir()}, OUTPUT_FILES)
            self.assertEqual([p.name for p in tmp.iterdir()], ['out'])
            report = json.loads(result.stdout)
            self.assertEqual(report['status'], 'BUILT_AND_LOCALLY_VERIFIED')
            self.assertEqual(report['features'], list(FEATURES))
            firmware = out / OUTPUT_NAME
            self.assertEqual(report['sha256'], sha(firmware.read_bytes()))
            self.assertEqual(len(Package(firmware.read_bytes()).eg), MODULE_BYTES)
            manifest = json.loads((out / 'manifest.json').read_text(encoding='utf-8'))
            self.assertEqual(manifest['features'], list(FEATURES))
            self.assertEqual(manifest['profiles'], {'composition': PROFILE_ID})

    def test_keep_artifacts(self):
        with tempfile.TemporaryDirectory(prefix='nikon-patch-cli-') as folder:
            tmp = Path(folder)
            out, keep = tmp / 'out', tmp / 'keep'
            result = run(FIRMWARE, '--version', VERSION, '--tag', TAG, '--output', out,
                         '--keep', keep)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual({p.name for p in out.iterdir()}, OUTPUT_FILES)
            self.assertEqual({p.name for p in keep.iterdir()}, KEEP_FILES)
            # payload.bin is module 2 of the built firmware, without its CRC16.
            module = Package((out / OUTPUT_NAME).read_bytes()).eg
            payload = (keep / 'payload.bin').read_bytes()
            self.assertEqual((len(module), len(payload)), (MODULE_BYTES, MODULE_BYTES - 2))
            self.assertEqual(payload, module[:-2])
            # symbols.txt: the pinned table, every line one nm -n line in address order.
            recipe = json.loads(RECIPE.read_text(encoding='utf-8'))
            lines, syms = symbols(keep)
            self.assertEqual(lines, recipe['symbols'])
            self.assertTrue(lines and all(NM_LINE.fullmatch(line) for line in lines), lines[:3])
            addresses = [int(NM_LINE.fullmatch(line).group(1), 16) for line in lines]
            self.assertEqual(addresses, sorted(addresses))
            # The Lab resolves the entry stub by name; it sits at the cave base.
            self.assertEqual(syms['m2_notice_slot'], UNIT_BASE)
            # record-layouts.txt: the dump of the reviewed recipe, in prebuilt mode.
            kept = (keep / 'record-layouts.txt').read_text(encoding='utf-8')
            self.assertEqual(kept, recipe['record_layouts'])
            # The Lab reads the dump with two expressions of its own (lab_layouts). Read
            # the kept file the same way: it yields the two records, its picker carries
            # the mark of the staged-IO unit, and every field that the Lab looks up by
            # name is there. A nested field stays out, as in the Lab.
            layouts, staged = lab_layouts(kept)
            self.assertEqual(sorted(layouts), ['picker', 'state'])
            self.assertTrue(staged, 'the kept dump does not carry the mark of the staged-IO unit')
            self.assertIn('info', layouts['picker'])
            self.assertNotIn('valid_bytes', layouts['picker'])
            for record in ('state', 'picker'):
                missing = sorted(name for name in lab_field_names(record) if name not in layouts[record])
                self.assertEqual(missing, [], 'struct ' + record)


if __name__ == '__main__':
    unittest.main(verbosity=2)
