#!/usr/bin/env python3
"""Guard: the SP overlay layers onto a five-group base with preimage audits.

The fixture is synthetic: a zero payload that carries each non-discarded
write's stock preimage, plus the planted fake return word the Task 3
re-pointing step looks for, so the test needs no firmware image while still
exercising the real vendor JSON and binaries.  The two negative paths prove
the overlay refuses a stale span preimage, and refuses the identity
double-write when the span discard list is bypassed.  Runs anywhere with
plain python3; needs no capstone or unicorn.
"""
import struct
import sys
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from z8spaf.overlay import (  # noqa: E402
    DROP_HOOK_VAS, DROP_PATCH_NAMES, DROP_SPAN_VAS, apply,
)
from z8spaf.vendor import load_vendor  # noqa: E402

# Pinned independently of z8spaf.overlay so a drifted BASE cannot make the
# fixture and the overlay drift together.
BASE = 0x40160000
PAYLOAD_LEN = 81_807_709
HOOK_VA = 0x40F3E78C        # NFP Q3 hook site, file offset 0xDDE78C
HOOK_OFF = 0xDDE78C
OPENGATE_TARGET = 0x40960000  # fake hook target inside the opengate unit window
IDENTITY_POSITIONS = ((0xEB29FC, 12), (0x14EAA90, 8), (0x4E04954, 8))  # file offsets
CORE_OFF, CORE_LEN = 0x40000, 1552
ARENA_OFF, ARENA_LEN = 0x84000, 7600
RET_VA = 0x40F3E790        # the instruction after the NFP Q3 hook site
RETURN_WORD_OFF = 0x55000  # the planted fake return word's file offset
SCAN_RANGE = (0x50000, 0x60000)  # stands in for the real NFP recipe regions


def encode_b(src: int, dst: int) -> bytes:
    """Encode the ARM64 word for `b dst` placed at VA src, little-endian."""
    return struct.pack('<I', 0x14000000 | ((dst - src) // 4 & 0x3FFFFFF))


def decode_b(buf, va: int) -> int:
    """Decode the unconditional branch word at VA va and return its target."""
    word = struct.unpack_from('<I', buf, va - BASE)[0]
    assert (word & 0xFC000000) == 0x14000000, \
        'word at %#x is not an unconditional branch: %#010x' % (va, word)
    imm = word & 0x03FFFFFF
    if imm & 0x02000000:
        imm -= 0x04000000
    return va + imm * 4


def build_synth(vendor) -> tuple[bytes, bytes]:
    """Build the synthetic five-group base and stock payload pair.

    stock is a zero payload carrying every non-discarded write's stock
    preimage: hook `before` words, patch `old_hex` payloads and 0xEE-filled
    span regions.  base copies stock with exactly one difference: the fake
    NFP Q3 hook branch at the span preimage exception word.
    """
    stock = bytearray(PAYLOAD_LEN)
    for hook in vendor.hooks:
        if int(hook['va'], 16) in DROP_HOOK_VAS:
            continue
        off = int(hook['va'], 16) - BASE
        stock[off:off + 4] = bytes.fromhex(hook['before'])
    for patch in vendor.patches:
        if patch['name'] in DROP_PATCH_NAMES:
            continue
        off = int(patch['va'], 16) - BASE
        stock[off:off + patch['width']] = bytes.fromhex(patch['old_hex'])
    for span in vendor.spans:
        if int(span['va'], 16) in DROP_SPAN_VAS:
            continue
        off = int(span['va'], 16) - BASE
        size = len(span['bytes']) // 2
        stock[off:off + size] = b'\xee' * size
    base = bytearray(stock)
    base[HOOK_OFF:HOOK_OFF + 4] = encode_b(HOOK_VA, OPENGATE_TARGET)
    return bytes(base), bytes(stock)


def in_windows(j: int, windows) -> bool:
    """Return True when file offset j falls inside one of the (offset, size) windows."""
    return any(off <= j < off + size for off, size in windows)


def main():
    v = load_vendor(ROOT)
    base, stock = build_synth(v)
    # Plant the fake baked return word (b RET_VA) where the scan range looks
    # for it; the re-pointing step rewrites it onto the moved str's successor.
    planted = bytearray(base)
    planted[RETURN_WORD_OFF:RETURN_WORD_OFF + 4] = encode_b(BASE + RETURN_WORD_OFF, RET_VA)
    base = bytes(planted)
    assert decode_b(base, HOOK_VA) == OPENGATE_TARGET, 'fixture hook word does not decode to its target'
    image, report = apply(base, stock, v, unit_ranges=[SCAN_RANGE])
    assert report['spans_applied'] == 34 and report['hooks_applied'] == 32 and report['patches_applied'] == 19
    assert report['repoint']['R'] == BASE + RETURN_WORD_OFF
    # Windows cover exactly the writes actually performed: spans, hooks,
    # patches, the core and arena placements, plus the three Task 3 writes
    # (the re-pointed hook branch, the rewritten return word, the chain patch).
    assert len(report['windows']) == 34 + 32 + 19 + 2 + 3
    assert report['drops'] == {
        'spans': [0x4032E130, 0x410129FC, 0x4164AA90, 0x4327C6B8, 0x44F64954],
        'hooks': [0x4032E130],
        'patches': ['identity_runtime', 'identity_trailer', 'public_version'],
    }
    assert image[:0x40000] == stock[:0x40000]
    assert bytes(image[CORE_OFF:CORE_OFF + CORE_LEN]) == v.core
    assert bytes(image[ARENA_OFF:ARENA_OFF + ARENA_LEN]) == v.arena
    for off, size in IDENTITY_POSITIONS:
        assert bytes(image[off:off + size]) == base[off:off + size], \
            'identity position at file offset %#x was touched' % off
    # Layered audit: every difference from the base falls inside a reported window.
    diffs = [j for j in range(len(image)) if image[j] != base[j]]
    assert all(in_windows(j, report['windows']) for j in diffs)
    # Negative path 1: one flipped byte inside the big span (not the exception
    # word) must fail the span preimage audit.
    broken = bytearray(base)
    broken[0xDDA000] ^= 1
    try:
        apply(bytes(broken), stock, v, unit_ranges=[SCAN_RANGE])
        raise AssertionError('stale preimage accepted')
    except ValueError as e:
        assert 'preimage' in str(e), 'rejected by the wrong assertion: %s' % e
    # Negative path 2: dropping nothing lets the identity spans write; the
    # identity assertion must reject the double-write.
    try:
        apply(base, stock, v, unit_ranges=[SCAN_RANGE], drop_overrides=set())
        raise AssertionError('identity double-write accepted')
    except ValueError as e:
        assert 'identity' in str(e), 'rejected by the wrong assertion: %s' % e
    print('test_spaf_overlay: PASS')


if __name__ == '__main__':
    main()
