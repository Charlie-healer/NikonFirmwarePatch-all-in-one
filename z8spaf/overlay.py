"""Apply the vendored SP v36-lite overlay onto a five-group base payload.

The layering order follows the design spec's build step 3: spans first, then
hooks and patches, then the core and arena code placements.  Every write
checks its preimage first, so a base that no longer carries the bytes the
overlay expects fails the build instead of being silently overwritten.  The
discard list keeps out the SP writes that would collide with the five-group
base's own writes: the three identity fields, the language-35 directory
pointer and the shutter-sound hook site.
"""
import bisect
import struct

BASE = 0x40160000
PAYLOAD_LEN = 81_807_709

# Fixed placement and audit addresses (file offsets are VA - BASE).
BOOT_PREFIX = 0x40000
CORE_VA = 0x401A0000
ARENA_VA = 0x401E4000
HOOK_VA = 0x40F3E78C
OPENGATE_LO, OPENGATE_HI = 0x40950000, 0x40A00000
# Identity fields as (file offset, size); the five-group base is their only writer.
IDENTITY_POSITIONS = ((0xEB29FC, 12), (0x14EAA90, 8), (0x4E04954, 8))

# The discard list: SP writes that would collide with the five-group base.
DROP_SPAN_VAS = frozenset({0x410129FC, 0x4164AA90, 0x44F64954, 0x4327C6B8, 0x4032E130})
DROP_HOOK_VAS = frozenset({0x4032E130})
DROP_PATCH_NAMES = frozenset(('public_version', 'identity_runtime', 'identity_trailer'))


def apply(base, stock, vendor, drop_overrides=None):
    """Layer the SP v36-lite snapshot onto a five-group base payload.

    base is the five-group all-features payload and stock the official module
    payload, both PAYLOAD_LEN bytes without the trailing CRC.  drop_overrides
    replaces the span discard VA set (None uses the standard discard list);
    the hook and patch discard rules stay fixed.  Returns (image, report)
    where report carries the applied windows, the discard list actually used
    and the per-kind counts of writes actually performed.
    """
    if len(base) != PAYLOAD_LEN or len(stock) != PAYLOAD_LEN:
        raise ValueError('overlay inputs must be %d-byte payloads without the trailing CRC; '
                         'got base %d bytes, stock %d bytes' % (PAYLOAD_LEN, len(base), len(stock)))
    span_drops = DROP_SPAN_VAS if drop_overrides is None else frozenset(drop_overrides)
    image = bytearray(base)
    windows = []
    spans_applied = _apply_spans(image, base, stock, vendor.spans, span_drops, windows)
    hooks_applied = _apply_hooks(image, vendor.hooks, windows)
    patches_applied = _apply_patches(image, vendor.patches, windows)
    _place_unit(image, base, CORE_VA, vendor.core, 'core', windows)
    _place_unit(image, base, ARENA_VA, vendor.arena, 'arena', windows)
    _check_identity(image, base)
    _check_boot_prefix(image, stock)
    _audit_layers(image, base, windows)
    return image, {
        'windows': windows,
        'drops': {
            'spans': sorted(span_drops),
            'hooks': sorted(DROP_HOOK_VAS),
            'patches': sorted(DROP_PATCH_NAMES),
        },
        'spans_applied': spans_applied,
        'hooks_applied': hooks_applied,
        'patches_applied': patches_applied,
    }


def _entry_offset(entry, label):
    """Map a manifest entry's VA to its file offset, cross-checking its own field."""
    va = int(entry['va'], 16)
    off = va - BASE
    claimed = entry.get('file_offset')
    if claimed is not None and int(claimed, 16) != off:
        raise ValueError('%s %s: manifest file_offset %s disagrees with va minus BASE %#x'
                         % (label, entry['va'], claimed, BASE))
    return off


def _check_bounds(off, size, what):
    if off < 0 or off + size > PAYLOAD_LEN:
        raise ValueError('%s write at file offset %#x (%d bytes) falls outside the %d-byte payload'
                         % (what, off, size, PAYLOAD_LEN))


def _apply_spans(image, base, stock, spans, drops, windows):
    """Write each non-discarded span after its preimage audit."""
    applied = 0
    for span in spans:
        va = int(span['va'], 16)
        if va in drops:
            continue
        off = _entry_offset(span, 'span')
        data = bytes.fromhex(span['bytes'])
        _check_bounds(off, len(data), 'span %s' % span['va'])
        _check_span_preimage(base, stock, off, len(data), span)
        image[off:off + len(data)] = data
        windows.append((off, len(data)))
        applied += 1
    return applied


def _check_span_preimage(base, stock, off, size, span):
    """Require base == stock over the span region, except the NFP Q3 hook word.

    The exception word (file offset HOOK_VA - BASE) must decode as an
    unconditional branch into the opengate unit window: that branch is the
    five-group base's own hook, which the repoint step later moves onto the
    dispatcher instruction the span relocates.
    """
    end = off + size
    lo, hi = HOOK_VA - BASE, HOOK_VA - BASE + 4
    if off <= lo and hi <= end:
        _check_hook_word(base)
        segments = ((off, lo), (hi, end))
    else:
        segments = ((off, end),)
    for start, stop in segments:
        if base[start:stop] != stock[start:stop]:
            first = next(j for j in range(start, stop) if base[j] != stock[j])
            raise ValueError('span %s preimage mismatch at file offset %#x: base differs from stock '
                             '(span purpose: %s)' % (span['va'], first, span['purpose']))


def _check_hook_word(base):
    """Assert the base's Q3 hook word is an opengate-bound unconditional branch.

    Returns the branch target for the repoint step.
    """
    word = struct.unpack_from('<I', base, HOOK_VA - BASE)[0]
    if (word & 0xFC000000) != 0x14000000:
        raise ValueError('the base word at the Q3 hook site %#x must be an unconditional ARM64 branch '
                         '(the five-group opengate hook); got %#010x' % (HOOK_VA, word))
    imm = word & 0x03FFFFFF
    if imm & 0x02000000:
        imm -= 0x04000000
    target = HOOK_VA + imm * 4
    if not OPENGATE_LO <= target < OPENGATE_HI:
        raise ValueError('the Q3 hook branch at %#x must target the opengate unit window [%#x, %#x); '
                         'it targets %#x' % (HOOK_VA, OPENGATE_LO, OPENGATE_HI, target))
    return target


def _apply_hooks(image, hooks, windows):
    """Write each non-discarded hook: skip when already applied, else require the preimage."""
    applied = 0
    for hook in hooks:
        va = int(hook['va'], 16)
        if va in DROP_HOOK_VAS:
            continue
        off = _entry_offset(hook, 'hook')
        before, after = bytes.fromhex(hook['before']), bytes.fromhex(hook['after'])
        if len(before) != 4 or len(after) != 4:
            raise ValueError('hook %s at %s: before/after must be 4-byte words (got %d and %d bytes)'
                             % (hook['symbol'], hook['va'], len(before), len(after)))
        current = bytes(image[off:off + 4])
        if current == after:
            continue  # already applied
        if current != before:
            raise ValueError('hook %s at %s: current bytes %s match neither the stock preimage %s '
                             'nor the applied hook %s'
                             % (hook['symbol'], hook['va'], current.hex(), before.hex(), after.hex()))
        image[off:off + 4] = after
        windows.append((off, 4))
        applied += 1
    return applied


def _apply_patches(image, patches, windows):
    """Write each non-discarded patch: skip when already applied, else require the preimage."""
    applied = 0
    for patch in patches:
        if patch['name'] in DROP_PATCH_NAMES:
            continue
        off = _entry_offset(patch, 'patch')
        old, new = bytes.fromhex(patch['old_hex']), bytes.fromhex(patch['new_hex'])
        width = patch['width']
        if len(old) != width or len(new) != width:
            raise ValueError('patch %s at %s: width %d disagrees with the %d and %d byte hex payloads'
                             % (patch['name'], patch['va'], width, len(old), len(new)))
        current = bytes(image[off:off + width])
        if current == new:
            continue  # already applied (a span wrote the same bytes)
        if current != old:
            raise ValueError('patch %s at %s: current bytes %s match neither the preimage %s nor '
                             'the patched bytes %s'
                             % (patch['name'], patch['va'], current.hex(), old.hex(), new.hex()))
        image[off:off + width] = new
        windows.append((off, width))
        applied += 1
    return applied


def _place_unit(image, base, va, data, what, windows):
    """Place the core or arena blob; the base region must be all zero."""
    off = va - BASE
    _check_bounds(off, len(data), what)
    region = base[off:off + len(data)]
    if region.count(0) != len(region):
        first = next(i for i, byte in enumerate(region) if byte)
        raise ValueError('%s placement region at file offset %#x..%#x must be zero in the base; '
                         'first nonzero byte at %#x' % (what, off, off + len(data), off + first))
    image[off:off + len(data)] = data
    windows.append((off, len(data)))


def _check_identity(image, base):
    """Assert the overlay never touched the identity fields."""
    for off, size in IDENTITY_POSITIONS:
        if bytes(image[off:off + size]) != base[off:off + size]:
            raise ValueError('identity position at file offset %#x (%d bytes) was written by the '
                             'overlay; the five-group base is the sole identity writer '
                             '(check the span discard list)' % (off, size))


def _check_boot_prefix(image, stock):
    if bytes(image[:BOOT_PREFIX]) != stock[:BOOT_PREFIX]:
        raise ValueError('the boot prefix [0, %#x) must stay byte-identical to the stock payload'
                         % BOOT_PREFIX)


def _audit_layers(image, base, windows):
    """Assert every byte the overlay changed falls inside a reported window."""
    merged = _merge_windows(windows)
    starts = [lo for lo, hi in merged]
    for a in range(0, len(image), 0x10000):
        stop = min(a + 0x10000, len(image))
        if image[a:stop] != base[a:stop]:
            for j in range(a, stop):
                if image[j] != base[j] and not _covered(j, merged, starts):
                    raise ValueError('layered audit failed: the image differs from the base at '
                                     'file offset %#x outside every applied window' % j)


def _merge_windows(windows):
    merged = []
    for off, size in sorted(windows):
        end = off + size
        if merged and off <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([off, end])
    return merged


def _covered(j, merged, starts):
    i = bisect.bisect_right(starts, j) - 1
    return i >= 0 and j < merged[i][1]
