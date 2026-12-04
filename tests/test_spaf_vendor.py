#!/usr/bin/env python3
"""Guard: the vendored SP v36-lite snapshot matches its committed hash lock.

The overlay stage builds straight from load_vendor() output, so any drift in
the vendored data (a missing or tampered file) must stop there with the
expected digest and the refetch command, not surface later as a broken
firmware image.  Runs anywhere; needs no firmware, network or unicorn.

Under python -O (or PYTHONOPTIMIZE in the environment) the script stops with
one message and exit code 1.  Its checks are assert statements, and -O
removes them, so a PASS under -O would prove nothing.
"""
import shutil
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from z8spaf.vendor import load_vendor  # noqa: E402

VENDOR = 'vendor/SP-z8-spd-v36lite'
BINS = ('data/core_lite.bin', 'data/arena_v35.bin')


def make_tampered(tmp: Path, which: str, mutate) -> Path:
    """Copy vendor/ into a fresh dir under tmp, mutate one file, return that root."""
    root = Path(tempfile.mkdtemp(dir=tmp))
    shutil.copytree(ROOT / 'vendor', root / 'vendor')
    target = root / VENDOR / which
    target.write_bytes(mutate(target.read_bytes()))
    return root


def make_missing(tmp: Path) -> Path:
    """Copy vendor/ into a fresh dir under tmp, remove both .bin files, return that root."""
    root = Path(tempfile.mkdtemp(dir=tmp))
    shutil.copytree(ROOT / 'vendor', root / 'vendor')
    for name in BINS:
        (root / VENDOR / name).unlink()
    return root


def main():
    # The checks of this script are assert statements. python -O, and
    # PYTHONOPTIMIZE in the environment, remove them. The script then prints
    # its PASS line with no check made. Refuse before anything runs.
    if not __debug__:
        raise SystemExit('ERROR: this script ran under python -O (or PYTHONOPTIMIZE). '
                         'Its checks are assert statements, and -O removes them, '
                         'so a PASS here proves nothing. Run it again without -O.')
    v = load_vendor(ROOT)
    assert len(v.spans) == 39 and len(v.hooks) == 33 and len(v.patches) == 26
    assert len(v.core) == 1552 and len(v.arena) == 7600
    assert v.hooks[0]['va'] == '0x403db694' and v.patches[0]['name'] == 'entry_S2_dualbox_E'
    # Three required failure paths: tampered bytes and both binaries missing.
    with tempfile.TemporaryDirectory() as directory:
        tmp = Path(directory)
        for which in BINS:
            with_dir = make_tampered(tmp, which, lambda b: b'X' + b[1:])
            try:
                load_vendor(with_dir)
                raise AssertionError('tampered accepted')
            except ValueError:
                pass
        missing = make_missing(tmp)
        try:
            load_vendor(missing)
            raise AssertionError('missing accepted')
        except ValueError as e:
            # The guidance must name the refetch script and the expected digest.
            assert 'prepare_sp_af_vendor' in str(e)
    print('test_spaf_vendor: PASS')


if __name__ == '__main__':
    main()
