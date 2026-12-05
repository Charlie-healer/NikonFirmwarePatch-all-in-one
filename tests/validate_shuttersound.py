#!/usr/bin/env python3
"""Build the seven feature groups with --keep, then run the shutter-sound emulation Lab on the build.

The Lab is z8shuttersound/verify_integration.py (27 scenarios) and
z8shuttersound/verify_staged.py (13 scenarios). Both run the compiled ARM code
of the shutter-sound unit under unicorn. This script is the one call that runs
them on the native build:

1. patch.py builds the seven feature groups from the stock firmware into a new
   output directory, with --keep. The keep directory is a sibling of the output
   directory. It receives payload.bin, symbols.txt and record-layouts.txt.
2. The script sets sys.argv[1] to the keep directory. verify_integration.py
   reads sys.argv[1] when it is imported, and runs its 27 scenarios then.
3. The script imports verify_staged.py next. It runs its 13 scenarios then.
4. The script compares the two counts with 27 and 13, prints one line per
   stage and exits with 0. A failed build, a failed assertion or a wrong count
   gives exit code 1.

Under python -O (or PYTHONOPTIMIZE in the environment) the script stops with
one message and exit code 1. The checks of the Lab are assert statements, and
-O removes them. Without the refusal the script prints the two PASS lines with
no check made.

Run: uv run --with capstone==5.0.7 --with unicorn==2.1.4 python3 -B tests/validate_shuttersound.py

The script takes no option. It skips with exit 0 when the stock firmware
fixture or the reviewed prebuilt units are absent. The skip needs no package,
so the script runs on a fresh checkout. Without capstone or unicorn it stops
with one message and exit code 1.
"""
import argparse
import importlib
import json
import os
import subprocess
import sys
import tempfile
import traceback
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

CLI = ROOT / 'patch.py'
FIRMWARE = ROOT / 'firmware' / 'Z_8_0311.bin'
VERSION, TAG = '00.00', 't0'
# The reviewed prebuilt units: compiled.json names the resource of each one.
UNITS = json.loads((ROOT / 'resources' / 'compiled.json').read_text(encoding='utf-8'))['units']
PREBUILT = all((ROOT / unit['resource']).is_file() for unit in UNITS.values())
# Prebuilt mode needs no compiler, so the build runs without one.
NO_COMPILER = dict(os.environ, PATH='', PYTHONUTF8='1')
# The two Lab suites and the number of scenarios each one must pass.
SUITES = (('verify_integration', 27), ('verify_staged', 13))


def needed(*modules):
    """Stop with one message when a package that this script needs is absent."""
    for module in modules:
        try:
            importlib.import_module(module)
        except ImportError:
            raise SystemExit('ERROR: this script needs the ' + module + ' package. Run it with: '
                             'uv run --with capstone==5.0.7 --with unicorn==2.1.4 '
                             'python3 -B tests/validate_shuttersound.py')


def need(ok, message):
    if not ok:
        raise RuntimeError(message)


def build(out, keep):
    """Run patch.py on the stock firmware. Return its stdout as JSON."""
    # features imports capstone. The import stands here, after the skip of main().
    from features import FEATURES
    command = [sys.executable, '-B', str(CLI), str(FIRMWARE), '--version', VERSION, '--tag', TAG,
               '--output', str(out), '--keep', str(keep)]
    result = subprocess.run(command, cwd=ROOT, env=NO_COMPILER, stdin=subprocess.DEVNULL,
                            capture_output=True, text=True, encoding='utf-8')
    detail = result.stderr[-6000:] or result.stdout[-6000:]
    need(result.returncode == 0, 'patch.py failed: ' + detail)
    report = json.loads(result.stdout)
    need(report['status'] == 'BUILT_AND_LOCALLY_VERIFIED',
         'patch.py did not report a verified build')
    need(report['features'] == list(FEATURES),
         'patch.py did not build the seven feature groups')
    return report


def run_lab(keep):
    """Import the two Lab suites in this process. Return {suite: number of passed scenarios}.

    verify_integration.py reads sys.argv[1] when it is imported, so sys.argv
    comes first. verify_staged.py imports verify_integration again, which is
    then in sys.modules, so the 27 scenarios run one time only. A suite that
    stops at a failed assertion maps to None, and the suites after it do not run.
    """
    sys.argv = ['z8shuttersound.verify_staged', str(keep)]
    passed = {}
    for suite, _ in SUITES:
        print('RUN ' + suite, flush=True)
        try:
            passed[suite] = len(importlib.import_module('z8shuttersound.' + suite).rows)
        except Exception:
            # The Lab stops at the first failed assertion. Its traceback names the line.
            traceback.print_exc()
            passed[suite] = None
            break
    return passed


def main():
    # The checks of the Lab are assert statements. python -O, and
    # PYTHONOPTIMIZE in the environment, remove them. The two suites then
    # report their full counts with no check made. Refuse before anything runs.
    if not __debug__:
        raise SystemExit('ERROR: this script ran under python -O (or PYTHONOPTIMIZE). '
                         'The Lab checks are assert statements, and -O removes them, '
                         'so a PASS here proves nothing. Run it again without -O.')
    # The script takes no option. An option of the retired stacked matrix, --stock or
    # --report, stops the run here instead of being ignored.
    argparse.ArgumentParser(description=__doc__).parse_args()
    if not FIRMWARE.is_file() or not PREBUILT:
        print('SKIP: needs the stock firmware fixture and the reviewed prebuilt units')
        return 0
    needed('capstone', 'unicorn')
    failed = False
    # The keep directory is outside the output directory: the two are siblings.
    with tempfile.TemporaryDirectory(prefix='nikon-shuttersound-') as directory:
        out, keep = Path(directory) / 'out', Path(directory) / 'keep'
        try:
            report = build(out, keep)
        except (RuntimeError, ValueError) as error:
            print('build: FAIL ' + str(error), flush=True)
            failed = True
        else:
            print('build: PASS output_sha256=' + report['sha256'], flush=True)
            passed = run_lab(keep)
            for suite, expected in SUITES:
                count = passed.get(suite)
                if count == expected:
                    verdict = 'PASS %d of %d' % (count, expected)
                elif suite not in passed:
                    verdict = 'FAIL not run'
                elif count is None:
                    verdict = 'FAIL stopped at a failed assertion'
                else:
                    verdict = 'FAIL %d of %d scenarios passed' % (count, expected)
                print(suite + ': ' + verdict, flush=True)
                failed = failed or count != expected
    print('validate_shuttersound: ' + ('FAIL' if failed else 'PASS'))
    return 1 if failed else 0


if __name__ == '__main__':
    raise SystemExit(main())
