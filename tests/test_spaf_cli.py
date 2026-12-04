#!/usr/bin/env python3
"""Guard: the sp_af CLI rejects malformed invocations without reading firmware bytes.

Four negative paths run the real CLI as a subprocess: a malformed --version,
an output directory that already exists, a firmware file that does not exist,
and the three options of the retired shutter-sound layer (--code-source,
--llvm-bin, --keep), which the CLI no longer defines.  The first three
rejections must surface as patch.py-style SystemExit messages on stderr with
a nonzero exit code. The fourth is the "unrecognized arguments" error of
argparse.  Every rejection fires before anything is written.
Zero firmware dependency: a sparse file of the exact package length stands in
for the input, so the test runs anywhere with plain python3.

Under python -O (or PYTHONOPTIMIZE in the environment) the script stops with
one message and exit code 1. Its checks are assert statements, and -O removes
them, so a PASS under -O would prove nothing.
"""
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / 'sp_af.py'
PACKAGE_BYTES = 99051117


def run(*args):
    return subprocess.run([sys.executable, '-B', str(CLI), *args],
                          capture_output=True, text=True)


def reject(name, result, message):
    assert result.returncode != 0, name + ': CLI exited 0'
    assert result.stderr.startswith('ERROR: '), \
        name + ': stderr lacks the ERROR prefix: ' + repr(result.stderr[:300])
    assert message in result.stderr, \
        name + ': stderr lacks ' + repr(message) + ': ' + repr(result.stderr[:300])
    print(name + ': REJECTED (' + message + ')')


def reject_unknown(name, result, flag):
    """argparse refuses an option the CLI no longer defines, so nothing of main() runs."""
    assert result.returncode != 0, name + ': CLI exited 0'
    assert 'unrecognized arguments: ' + flag in result.stderr, \
        name + ': stderr lacks the unrecognized-argument error: ' + repr(result.stderr[:300])
    print(name + ': REJECTED (unrecognized ' + flag + ')')


def main():
    # The checks of this script are assert statements. python -O, and
    # PYTHONOPTIMIZE in the environment, remove them. The script then prints
    # its PASS line with no check made. Refuse before anything runs.
    if not __debug__:
        raise SystemExit('ERROR: this script ran under python -O (or PYTHONOPTIMIZE). '
                         'Its checks are assert statements, and -O removes them, '
                         'so a PASS here proves nothing. Run it again without -O.')
    with tempfile.TemporaryDirectory() as directory:
        tmp = Path(directory)
        # A sparse file of the exact package length stands in for the firmware;
        # the rejections below fire before its bytes are ever read.
        dummy = tmp / 'dummy.bin'
        with dummy.open('wb') as f:
            f.truncate(PACKAGE_BYTES)
        fresh = [tmp / ('out%d' % i) for i in range(1, 5)]

        # 1. Malformed version formats, rejected before the input is touched.
        for out, bad in zip(fresh[:2], ('4.47', '04.4')):
            reject('bad version ' + bad,
                   run(str(tmp / 'no-such-firmware.bin'), '--version', bad,
                       '--tag', 'a1', '--output', str(out)),
                   'Version must be NN.NN')

        # 2. Output directory that already exists.
        existing = tmp / 'taken'
        existing.mkdir()
        reject('existing output',
               run(str(dummy), '--version', '04.47', '--tag', 'a1',
                   '--output', str(existing)),
               'Output directory already exists')

        # 3. Firmware file that does not exist.
        reject('missing firmware',
               run(str(tmp / 'no-such-firmware.bin'), '--version', '04.47',
                   '--tag', 'a1', '--output', str(fresh[3])),
               'Input must be a regular firmware file')

        # 4. Options that served the retired shutter-sound layer only: --code-source,
        #    --llvm-bin and --keep.  argparse rejects them before the input is read.
        keep = tmp / 'keep'
        for flag, value in (('--code-source', 'source'), ('--llvm-bin', '/nonexistent/llvm/bin'),
                            ('--keep', str(keep))):
            reject_unknown('retired option ' + flag,
                           run(str(dummy), '--version', '04.47', '--tag', 'a1',
                               '--output', str(fresh[2]), flag, value),
                           flag)

        # Rejected runs must leave nothing behind.
        leftovers = [p for p in fresh if p.exists()]
        assert not leftovers, 'rejected run created output: %s' % leftovers
        assert not keep.exists(), 'rejected run created the keep directory'
    print('test_spaf_cli: PASS')


if __name__ == '__main__':
    main()
