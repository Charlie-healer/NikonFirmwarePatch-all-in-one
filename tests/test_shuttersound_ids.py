#!/usr/bin/env python3
"""Guard: WAV picker label IDs stay disjoint from feature string IDs.

The shutter-sound picker intercepts the stock text resolver for its label range.
Feature groups own string IDs 3137 up to the registry's highest id through the
extended shared tables, so any overlap would silently replace feature text with
picker labels at runtime. Runs anywhere; needs no firmware or unicorn.

Under python -O (or PYTHONOPTIMIZE in the environment) the script stops with
one message and exit code 1. Its checks are assert statements, and -O removes
them, so an OK under -O would prove nothing.
"""
import hashlib
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from z8patch.shared import STRING_IDS  # noqa: E402
from z8shuttersound.builder import WAV_LABEL_BASE, WAV_LABEL_COUNT  # noqa: E402


def main():
    # The checks of this script are assert statements. python -O, and
    # PYTHONOPTIMIZE in the environment, remove them. The script then prints
    # its OK line with no check made. Refuse before anything runs.
    if not __debug__:
        raise SystemExit('ERROR: this script ran under python -O (or PYTHONOPTIMIZE). '
                         'Its checks are assert statements, and -O removes them, '
                         'so an OK here proves nothing. Run it again without -O.')
    intervals = sorted((first, first + count, name) for name, (first, count) in STRING_IDS.items())
    # Pairwise disjoint: with the intervals sorted by start, each next
    # interval must begin at or after the previous one ends.  Upstream's
    # open-gate E1/E2, SDR HEIF and crop-area groups occupy 3225..3249, so
    # the fork's video-orientation title had to move past them to 3250.
    for (lo, hi, name), (next_lo, next_hi, next_name) in zip(intervals, intervals[1:]):
        assert next_lo >= hi, ('Feature string ID intervals overlap: %s [%d,%d) and %s [%d,%d)'
                               % (name, lo, hi, next_name, next_lo, next_hi))
    assert STRING_IDS['video-orientation'] == (3250, 1), \
        'video-orientation title id must sit past the upstream 3225..3249 groups'
    used = set()
    for first, count in STRING_IDS.values():
        used.update(range(first, first + count))
    wav = set(range(WAV_LABEL_BASE, WAV_LABEL_BASE + WAV_LABEL_COUNT))
    for lo, hi, name in intervals:
        assert not (lo < WAV_LABEL_BASE + WAV_LABEL_COUNT and WAV_LABEL_BASE < hi), \
            'WAV label range 0xD00..0xD14 overlaps feature strings of %s [%d,%d)' % (name, lo, hi)
    overlap = used & wav
    assert not overlap, 'WAV label IDs overlap feature strings: ' + ', '.join(hex(i) for i in sorted(overlap))
    assert max(used) < WAV_LABEL_BASE, 'Feature strings reach into the WAV picker label range'
    assert WAV_LABEL_BASE + WAV_LABEL_COUNT <= 4095, 'Label range exceeds the CMP 12-bit immediate limit'
    unit, blob = ROOT / 'resources' / 'shuttersound.json', ROOT / 'resources' / 'shuttersound.bin'
    assert unit.is_file(), 'Pinned shuttersound.json recipe missing from the repository'
    profile = json.loads(unit.read_text(encoding='utf-8'))
    assert {'bytes', 'sha256', 'filled_sha256'} <= set(profile), 'shuttersound.json is missing pinned recipe fields'
    if blob.is_file():
        data = blob.read_bytes()
        assert len(data) == profile['bytes'], 'Pinned shuttersound.bin size differs from shuttersound.json'
        assert hashlib.sha256(data).hexdigest() == profile['sha256'], 'Pinned shuttersound.bin hash differs'
        print('shuttersound unit pinned:', profile['bytes'], 'bytes,', profile['compiler'].splitlines()[0][:48])
    else:
        print('shuttersound prebuilt unit not bundled in git (source-only policy); pinned-hash checks skipped')
    print('OK: WAV labels %#x..%#x disjoint from feature strings %d..%d'
          % (WAV_LABEL_BASE, WAV_LABEL_BASE + WAV_LABEL_COUNT - 1, min(used), max(used)))


if __name__ == '__main__':
    main()
