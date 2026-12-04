#!/usr/bin/env python3
"""Guard: the Q3 hook re-points onto the span-moved str, and the chain patch lands.

The fixture reuses test_spaf_overlay's synthetic six-group base and plants one
extra word: the baked return branch b 0x40F3E790 at file offset 0x55000,
standing in for the return word the real NFP recipe bakes into its opengate
unit.  The positive path checks the five spec 4.2.1 steps through the report
and the decoded image, plus the 4.2.3 chain patch with its two pointers: the
span tail call and the unit's back-jump at the chain entry.  The negative
paths prove the overlay rejects a tampered span copy (SP drift), a third
pointer at the chain site, a vendor hook that rewrites the unit's back-jump,
a missing or doubled return word, both bad hook shapes at the T extraction,
and a vendor hook or patch whose VA leaves the payload.  The carried Task 2
finding that a hook already carrying its after word is skipped is covered here
too.  Runs with plain python3; needs no capstone or unicorn.

Under python -O (or PYTHONOPTIMIZE in the environment) the script stops with
one message and exit code 1.  Its checks are assert statements, and -O
removes them, so a PASS under -O would prove nothing.
"""
import json
import struct
import sys
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_spaf_overlay import CAVE_POINTER_VA, build_synth, encode_b, decode_b  # noqa: E402
from z8spaf.overlay import apply, unit_ranges  # noqa: E402
from z8spaf.vendor import VendorData, load_vendor  # noqa: E402

# Pinned locally, independent of z8spaf.overlay, for the same reason
# test_spaf_overlay pins BASE: a drifted module constant must not drag the
# test's expectations along with it.
BASE = 0x40160000
HOOK_VA = 0x40F3E78C
HOOK_OFF = 0xDDE78C
T_EXPECTED = 0x40960000        # build_synth's fake opengate target
MOVED_VA = 0x40F3D814
MOVED_STR_WORD = 0xB9037A60    # str w0, [x19, #0x378]
RET_VA = 0x40F3E790            # the instruction after the original hook site
CHAIN_VA = 0x4032E134
CHAIN_TARGET = 0x401A0040
CHAIN_POINTER_VA = 0x40F41290  # the big span's own tail call into the chain
SCAN_RANGE = (0x50000, 0x60000)  # stands in for the real NFP recipe regions
RETURN_WORD_OFF = 0x55000
R_VA = BASE + RETURN_WORD_OFF
SKIP_HOOK_VA = 0x403DB694      # fx_z8_menu_page: outside every kept span region
PROFILE_KEY = 'video-recording+log-colour+still-photo-tools+raw-precapture+video-orientation+custom-shutter-sound'


def plant_return_word(base: bytes) -> bytes:
    """Plant the fake baked return word: b RET_VA at file offset 0x55000."""
    out = bytearray(base)
    out[RETURN_WORD_OFF:RETURN_WORD_OFF + 4] = encode_b(R_VA, RET_VA)
    return bytes(out)


def tamper_span_copy(vendor, span_off: int) -> VendorData:
    """Copy the vendor data with one flipped byte inside the big span."""
    spans = []
    for span in vendor.spans:
        lo = int(span['va'], 16)
        end = lo + len(span['bytes']) // 2
        if lo <= MOVED_VA < end:
            data = bytearray(bytes.fromhex(span['bytes']))
            data[span_off] ^= 1
            span = dict(span, bytes=bytes(data).hex())
        spans.append(span)
    return VendorData(spans, vendor.hooks, vendor.patches, vendor.core, vendor.arena)


def hook_after(vendor, va: int) -> bytes:
    for hook in vendor.hooks:
        if int(hook['va'], 16) == va:
            return bytes.fromhex(hook['after'])
    raise AssertionError('fixture hook %#x missing from the vendor manifest' % va)


def main():
    # The checks of this script are assert statements. python -O, and
    # PYTHONOPTIMIZE in the environment, remove them. The script then prints
    # its PASS line with no check made. Refuse before anything runs.
    if not __debug__:
        raise SystemExit('ERROR: this script ran under python -O (or PYTHONOPTIMIZE). '
                         'Its checks are assert statements, and -O removes them, '
                         'so a PASS here proves nothing. Run it again without -O.')
    v = load_vendor(ROOT)
    base, stock = build_synth(v)
    base = plant_return_word(base)
    image, report = apply(base, stock, v, unit_ranges=[SCAN_RANGE])
    T, R = report['repoint']['T'], report['repoint']['R']
    assert T == T_EXPECTED and R == R_VA, 'repoint addresses drifted: T=%#x R=%#x' % (T, R)
    assert decode_b(image, MOVED_VA) == T
    assert decode_b(image, R) == MOVED_VA + 4
    assert image[MOVED_VA - BASE:MOVED_VA - BASE + 4] != struct.pack('<I', MOVED_STR_WORD), \
        'the moved str word was not replaced by the hook branch'
    assert decode_b(image, CHAIN_VA) == CHAIN_TARGET
    assert report['chain'] == {'va': CHAIN_VA, 'target': CHAIN_TARGET}
    assert decode_b(image, CHAIN_POINTER_VA) == CHAIN_VA, 'the span tail call at the chain entry is missing'
    assert decode_b(image, CAVE_POINTER_VA) == CHAIN_VA, "the unit's back-jump at the chain entry is missing"
    # unit_ranges expands the committed six-group profile into sorted intervals.
    ranges = unit_ranges(ROOT)
    assert ranges and ranges == sorted(ranges)
    assert all(0 <= lo < hi <= len(base) for lo, hi in ranges)
    manifest = json.loads((ROOT / 'resources' / 'combinations.json').read_text(encoding='utf-8'))
    assert list(manifest['profiles']) == [PROFILE_KEY], 'the catalog holds profiles other than the six groups'
    ids = manifest['profiles'][PROFILE_KEY]['patches']
    expect = sorted((int(manifest['patches'][i]['offset'], 16),
                     int(manifest['patches'][i]['offset'], 16) + manifest['patches'][i]['bytes'])
                    for i in ids)
    assert ranges == expect, 'unit_ranges disagrees with an independent manifest expansion'
    assert any(lo <= CAVE_POINTER_VA - BASE < hi for lo, hi in ranges), \
        'the six-group recipe does not cover the unit back-jump'
    # Review Focus 1: a tampered span byte at the moved str must fail the word assertion.
    bad_span = tamper_span_copy(v, 0x46F8)
    try:
        apply(base, stock, bad_span, unit_ranges=[SCAN_RANGE])
        raise AssertionError('SP drift accepted')
    except ValueError as e:
        assert 'moved' in str(e), 'rejected by the wrong assertion: %s' % e
    # Review Focus 2: a third branch pointing at the chain site must fail the safety scan.
    injected = bytearray(base)
    injected[0x60000:0x60004] = encode_b(BASE + 0x60000, CHAIN_VA)
    try:
        apply(bytes(injected), stock, v, unit_ranges=[(0x50000, 0x61000)])
        raise AssertionError('third pointer accepted')
    except ValueError as e:
        assert 'safety scan' in str(e) and 'exactly two' in str(e), 'rejected by the wrong assertion: %s' % e
    # The unit's back-jump is checked against the base: a vendor hook that
    # rewrites it into another branch family, still at the chain entry, must fail.
    cave_hook = dict(symbol='test_unit_backjump', kind='function-entry', va='%#x' % CAVE_POINTER_VA,
                     before=encode_b(CAVE_POINTER_VA, CHAIN_VA).hex(),
                     after=struct.pack('<I', 0x94000000 | ((CHAIN_VA - CAVE_POINTER_VA) // 4 & 0x3FFFFFF)).hex())
    rewriting = VendorData(v.spans, [cave_hook] + v.hooks, v.patches, v.core, v.arena)
    try:
        apply(base, stock, rewriting, unit_ranges=[SCAN_RANGE])
        raise AssertionError('rewritten unit back-jump accepted')
    except ValueError as e:
        assert 'must come from the base' in str(e), 'rejected by the wrong assertion: %s' % e
    # No recipe regions to scan: the return-word scan must fail on zero hits.
    try:
        apply(base, stock, v, unit_ranges=[])
        raise AssertionError('missing return word accepted')
    except ValueError as e:
        assert 'return' in str(e), 'rejected by the wrong assertion: %s' % e
    # Two baked return words: the scan must fail on the double hit.
    doubled = bytearray(base)
    doubled[0x58000:0x58004] = encode_b(BASE + 0x58000, RET_VA)
    try:
        apply(bytes(doubled), stock, v, unit_ranges=[SCAN_RANGE])
        raise AssertionError('doubled return word accepted')
    except ValueError as e:
        assert 'return' in str(e), 'rejected by the wrong assertion: %s' % e
    # Carried finding: a hook site already carrying its after word is skipped, not counted.
    pre = bytearray(base)
    pre[SKIP_HOOK_VA - BASE:SKIP_HOOK_VA - BASE + 4] = hook_after(v, SKIP_HOOK_VA)
    _, report2 = apply(bytes(pre), stock, v, unit_ranges=[SCAN_RANGE])
    assert report2['hooks_applied'] == 31, 'the pre-applied hook was not skipped'
    # Carried finding: the T extraction rejects a hook word that is not a branch.
    notab = bytearray(base)
    notab[HOOK_OFF:HOOK_OFF + 4] = struct.pack('<I', MOVED_STR_WORD)
    try:
        apply(bytes(notab), stock, v, unit_ranges=[SCAN_RANGE])
        raise AssertionError('non-branch hook word accepted')
    except ValueError as e:
        assert 'unconditional' in str(e), 'rejected by the wrong assertion: %s' % e
    # Carried finding: the T extraction rejects a target outside the opengate window.
    far = bytearray(base)
    far[HOOK_OFF:HOOK_OFF + 4] = encode_b(HOOK_VA, BASE + 0x60000)
    try:
        apply(bytes(far), stock, v, unit_ranges=[SCAN_RANGE])
        raise AssertionError('out-of-window hook target accepted')
    except ValueError as e:
        assert 'opengate' in str(e), 'rejected by the wrong assertion: %s' % e
    # Carried finding: a vendor hook whose VA leaves the payload fails the bounds check.
    oob_hook = VendorData(v.spans, [dict(v.hooks[0], va='0x90000000')] + v.hooks[1:],
                          v.patches, v.core, v.arena)
    try:
        apply(base, stock, oob_hook, unit_ranges=[SCAN_RANGE])
        raise AssertionError('out-of-bounds hook accepted')
    except ValueError as e:
        assert 'outside' in str(e), 'rejected by the wrong assertion: %s' % e
    # Carried finding: a vendor patch whose VA leaves the payload fails the bounds check.
    oob_off = 0x90000000 - BASE
    oob_patch = VendorData(v.spans, v.hooks,
                           [dict(v.patches[0], va='0x90000000', file_offset='%#x' % oob_off)]
                           + v.patches[1:], v.core, v.arena)
    try:
        apply(base, stock, oob_patch, unit_ranges=[SCAN_RANGE])
        raise AssertionError('out-of-bounds patch accepted')
    except ValueError as e:
        assert 'outside' in str(e), 'rejected by the wrong assertion: %s' % e
    print('test_spaf_repoint: PASS')


if __name__ == '__main__':
    main()
