"""Apply the vendored SP v36-lite overlay onto a six-group base payload.

The layering order follows the design spec's build step 3: spans first, then
hooks and patches, then the core and arena code placements.  Every write
checks its preimage first, so a base that no longer carries the bytes the
overlay expects fails the build instead of being silently overwritten.  The
discard list keeps out the SP writes that would collide with the six-group
base's own writes: the three identity fields, the language-35 directory
pointer and the shutter-sound hook site.

On top of the layer writes, the overlay re-points the NFP Q3 hook: the big
span recompresses the stock AF cache dispatcher and moves the hooked
instruction, so the hook branch and its baked return word move with it
(spec 4.2.1).  It then writes the chain patch that gives SP's text-lookup
stub an entry while the base's shutter sound unit owns the original hook
site (spec 4.2.3), and scans the whole image for the two branches that may
point at that chain entry.
"""
import bisect
import json
import struct
from pathlib import Path

BASE = 0x40160000
PAYLOAD_LEN = 81_807_709

# Fixed placement and audit addresses (file offsets are VA - BASE).
BOOT_PREFIX = 0x40000
CORE_VA = 0x401A0000
ARENA_VA = 0x401E4000
HOOK_VA = 0x40F3E78C
OPENGATE_LO, OPENGATE_HI = 0x40950000, 0x40A00000
# Identity fields as (file offset, size); the six-group base is their only writer.
IDENTITY_POSITIONS = ((0xEB29FC, 12), (0x14EAA90, 8), (0x4E04954, 8))
# Spec 4.2.1 hook re-pointing: the big span relocates the hooked dispatcher
# instruction `str w0, [x19, #0x378]` from HOOK_VA to MOVED_VA, so the NFP
# hook branch moves there and its baked return word (a branch back to RET_VA,
# the instruction after the original hook site) is retargeted after it.
MOVED_VA = 0x40F3D814
MOVED_STR_WORD = 0xB9037A60
RET_VA = 0x40F3E790
# Spec 4.2.3 shutter-sound chain: the overlay's own patch gives the SP
# text-lookup stub its entry, and the safety scan guards who may point at it.
# CHAIN_POINTER_VA is the big span's own tail call. The other allowed pointer is
# the back-jump of the base's shutter sound unit: its label hook at 0x4032E130
# replays the stock word and returns to CHAIN_VA from inside the unit window
# SHUTTERSOUND_LO..SHUTTERSOUND_HI.
CHAIN_VA = 0x4032E134
CHAIN_TARGET = 0x401A0040
CHAIN_POINTER_VA = 0x40F41290
SHUTTERSOUND_LO, SHUTTERSOUND_HI = 0x40981000, 0x40990000

# The committed NFP combinations manifest and its profile: the six feature
# groups together, the one selection features.py accepts.
COMBINATIONS_PATH = 'resources/combinations.json'
ALL_FEATURES_PROFILE = 'video-recording+log-colour+still-photo-tools+raw-precapture+video-orientation+custom-shutter-sound'

# The private BSS size word of the native startup, in the boot prefix. The
# six-group base grows it from 0x208E000 to 0x2090000 (8192 bytes more) for
# the shutter sound unit state. It is the one exempt byte range of the prefix.
BSS_SIZE_OFF, BSS_SIZE = 0x80E8, 0x2090000

# The discard list: SP writes that would collide with the six-group base.
DROP_SPAN_VAS = frozenset({0x410129FC, 0x4164AA90, 0x44F64954, 0x4327C6B8, 0x4032E130})
DROP_HOOK_VAS = frozenset({0x4032E130})
DROP_PATCH_NAMES = frozenset(('public_version', 'identity_runtime', 'identity_trailer'))


def apply(base, stock, vendor, unit_ranges, drop_overrides=None):
    """Layer the SP v36-lite snapshot onto a six-group base payload.

    base is the six-group all-features payload and stock the official module
    payload, both PAYLOAD_LEN bytes without the trailing CRC.  unit_ranges
    lists the NFP recipe's write regions as (offset, end) file intervals; the
    re-pointing scans them for the return word the recipe baked in (build it
    with unit_ranges(root)).  drop_overrides replaces the span discard VA set
    (None uses the standard discard list); the hook and patch discard rules
    stay fixed.

    After the span, hook, patch and unit writes, this applies the spec 4.2.1
    hook re-pointing (move the NFP Q3 hook onto the str the big span
    relocated, and retarget the baked return word after it), the spec 4.2.3
    chain patch at the shutter-sound label path entry, and the whole-image
    branch-family safety scan guarding the chain site.  Returns (image,
    report) where the report adds the 'repoint' (T and R) and 'chain'
    entries to the Task 2 keys.
    """
    if len(base) != PAYLOAD_LEN or len(stock) != PAYLOAD_LEN:
        raise ValueError('overlay inputs must be %d-byte payloads without the trailing CRC; '
                         'got base %d bytes, stock %d bytes' % (PAYLOAD_LEN, len(base), len(stock)))
    _check_unit_ranges(unit_ranges)
    span_drops = DROP_SPAN_VAS if drop_overrides is None else frozenset(drop_overrides)
    image = bytearray(base)
    windows = []
    hook_target = _check_hook_word(base)  # spec 4.2.1 step 1: take T before any span writes.
    spans_applied = _apply_spans(image, base, stock, vendor.spans, span_drops, windows)
    repoint = _repoint_hook(image, unit_ranges, hook_target, windows)  # spec 4.2.1 steps 2-5.
    hooks_applied = _apply_hooks(image, vendor.hooks, windows)
    patches_applied = _apply_patches(image, vendor.patches, windows)
    _place_unit(image, base, CORE_VA, vendor.core, 'core', windows)
    _place_unit(image, base, ARENA_VA, vendor.arena, 'arena', windows)
    chain = _apply_chain_patch(image, base, stock, windows)  # spec 4.2.3 chain entry.
    _check_identity(image, base)
    _check_boot_prefix(image, stock)
    _audit_layers(image, base, windows)
    _check_chain_safety(image, base, vendor.spans)  # spec 4.2.3 whole-image safety scan.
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
        'repoint': repoint,
        'chain': chain,
    }


def unit_ranges(root):
    """Return the six-group NFP recipe's write regions as (offset, end) intervals.

    Reads the committed combinations manifest, takes its one profile (all six
    feature groups) and expands its patch ids through the top-level patches
    table.  The intervals are sorted; they may touch or overlap, and the
    return-word scan merges them before scanning.
    """
    data = json.loads((Path(root) / COMBINATIONS_PATH).read_text(encoding='utf-8'))
    try:
        ids = data['profiles'][ALL_FEATURES_PROFILE]['patches']
        patches = data['patches']
    except (KeyError, TypeError) as exc:
        raise ValueError('combinations manifest %s lacks the six-group profile or the patches '
                         'table: %s' % (COMBINATIONS_PATH, exc)) from None
    ranges = []
    for pid in ids:
        try:
            entry = patches[pid]
            off = int(entry['offset'], 16)
            size = entry['bytes']
        except (IndexError, KeyError, TypeError, ValueError) as exc:
            raise ValueError('combinations patch %r is malformed: %s' % (pid, exc)) from None
        if not isinstance(size, int):
            raise ValueError('combinations patch %r: bytes must be an integer, got %r' % (pid, size))
        ranges.append((off, off + size))
    return sorted(ranges)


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


def _check_unit_ranges(unit_ranges):
    """Validate the NFP recipe regions: (offset, end) int pairs inside the payload."""
    for item in unit_ranges:
        try:
            lo, hi = item
            ok = isinstance(lo, int) and isinstance(hi, int) and 0 <= lo < hi <= PAYLOAD_LEN
        except (TypeError, ValueError):
            ok = False
        if not ok:
            raise ValueError('unit_ranges entries must be (offset, end) pairs of integer file offsets '
                             'inside the %d-byte payload; got %r' % (PAYLOAD_LEN, item))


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
    six-group base's own hook, which the repoint step later moves onto the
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
                         '(the six-group opengate hook); got %#010x' % (HOOK_VA, word))
    imm = word & 0x03FFFFFF
    if imm & 0x02000000:
        imm -= 0x04000000
    target = HOOK_VA + imm * 4
    if not OPENGATE_LO <= target < OPENGATE_HI:
        raise ValueError('the Q3 hook branch at %#x must target the opengate unit window [%#x, %#x); '
                         'it targets %#x' % (HOOK_VA, OPENGATE_LO, OPENGATE_HI, target))
    return target


def _repoint_hook(image, unit_ranges, hook_target, windows):
    """Apply spec 4.2.1 steps 2 to 5: re-point the Q3 hook onto the moved str.

    The big span recompresses the AF cache dispatcher and relocates the hooked
    instruction from HOOK_VA to MOVED_VA.  The hook branch moves with it:
    MOVED_VA gets `b T`, and the return word the NFP recipe baked as a branch
    back to RET_VA is rewritten to land on the instruction after the moved
    site.  Returns the report entry carrying T and R.
    """
    moved_off = MOVED_VA - BASE
    word = struct.unpack_from('<I', image, moved_off)[0]
    if word != MOVED_STR_WORD:
        raise ValueError('the big span must write the moved dispatcher str %#010x at %#x; the image '
                         'carries %#010x instead (SP upstream drift: the hooked instruction moved '
                         'again)' % (MOVED_STR_WORD, MOVED_VA, word))
    image[moved_off:moved_off + 4] = _encode_b(MOVED_VA, hook_target)
    windows.append((moved_off, 4))
    r_va = _repoint_return_word(image, unit_ranges, windows)
    # Spec 4.2.1 step 5: decode both rewritten branches back and check their targets.
    for va, expected in ((MOVED_VA, hook_target), (r_va, MOVED_VA + 4)):
        word = struct.unpack_from('<I', image, va - BASE)[0]
        if (word & 0xFC000000) != 0x14000000:
            raise ValueError('repoint verification failed: the word rewritten at %#x is not an '
                             'unconditional branch (%#010x)' % (va, word))
        target = va + _sext(word & 0x03FFFFFF, 26) * 4
        if target != expected:
            raise ValueError('repoint verification failed: the branch rewritten at %#x targets %#x, '
                             'expected %#x' % (va, target, expected))
    return {'T': hook_target, 'R': r_va}


def _repoint_return_word(image, unit_ranges, windows):
    """Apply spec 4.2.1 step 4: find and rewrite the recipe's baked return word.

    The NFP recipe bakes a return branch to RET_VA into its unit code, and a
    branch word's encoding depends on its own address.  The scan therefore
    compares every 4-byte-aligned word in the merged recipe regions against
    the branch-to-RET_VA encoding for that word's own address.  Exactly one
    hit must exist; it is rewritten to branch to the instruction after the
    moved str.  Returns the hit's VA.
    """
    hits = []
    for start, stop in _merge_windows([(lo, hi - lo) for lo, hi in unit_ranges]):
        for off in range((start + 3) & ~3, stop - 3, 4):
            word = struct.unpack_from('<I', image, off)[0]
            if word == 0x14000000 | ((RET_VA - (BASE + off)) // 4 & 0x3FFFFFF):
                hits.append(off)
    if len(hits) != 1:
        listed = ', '.join('%#x' % (BASE + off) for off in hits) or 'none'
        raise ValueError('the NFP recipe regions hold %d words encoding a branch to the old return '
                         'site %#x (%s); expected exactly the one baked return word'
                         % (len(hits), RET_VA, listed))
    off = hits[0]
    r_va = BASE + off
    image[off:off + 4] = _encode_b(r_va, MOVED_VA + 4)
    windows.append((off, 4))
    return r_va


def _apply_hooks(image, hooks, windows):
    """Write each non-discarded hook: skip when already applied, else require the preimage."""
    applied = 0
    for hook in hooks:
        va = int(hook['va'], 16)
        if va in DROP_HOOK_VAS:
            continue
        off = _entry_offset(hook, 'hook')
        _check_bounds(off, 4, 'hook %s' % hook['va'])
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
        _check_bounds(off, patch['width'], 'patch %s' % patch['va'])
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


def _apply_chain_patch(image, base, stock, windows):
    """Apply spec 4.2.3: give the shutter-sound label path its chain entry.

    The overlay drops SP's span and hook at 0x4032E130 because the base's
    shutter sound unit owns that site; SP's text-lookup stub still needs an
    entry, so the overlay writes its own branch at the next instruction.  The
    site must carry stock bytes in the base and stay untouched until this patch.
    """
    off = CHAIN_VA - BASE
    if base[off:off + 4] != stock[off:off + 4]:
        raise ValueError('chain patch preimage at %#x: the base differs from stock; the site must '
                         'carry untouched stock bytes' % CHAIN_VA)
    if image[off:off + 4] != stock[off:off + 4]:
        raise ValueError('chain patch site %#x was written by an earlier overlay write; only the '
                         'chain patch may own it' % CHAIN_VA)
    image[off:off + 4] = _encode_b(CHAIN_VA, CHAIN_TARGET)
    windows.append((off, 4))
    return {'va': CHAIN_VA, 'target': CHAIN_TARGET}


def _check_identity(image, base):
    """Assert the overlay never touched the identity fields."""
    for off, size in IDENTITY_POSITIONS:
        if bytes(image[off:off + size]) != base[off:off + size]:
            raise ValueError('identity position at file offset %#x (%d bytes) was written by the '
                             'overlay; the six-group base is the sole identity writer '
                             '(check the span discard list)' % (off, size))


def _check_boot_prefix(image, stock):
    """The boot prefix equals the stock payload, except the private BSS size word.

    The six-group base grows the private BSS of the native startup by 8192
    bytes for the shutter sound unit state: the qword at file offset
    BSS_SIZE_OFF carries BSS_SIZE instead of the stock 0x208E000. That qword
    is the only exempt range. Every other byte of the prefix must equal stock,
    so the overlay writes nothing there.
    """
    lo, hi = BSS_SIZE_OFF, BSS_SIZE_OFF + 8
    if bytes(image[:lo]) != stock[:lo] or bytes(image[hi:BOOT_PREFIX]) != stock[hi:BOOT_PREFIX]:
        raise ValueError('the boot prefix [0, %#x) must stay byte-identical to the stock payload '
                         'outside the private BSS size word at file offset %#x' % (BOOT_PREFIX, lo))
    word = bytes(image[lo:hi])
    if word != struct.pack('<Q', BSS_SIZE):
        raise ValueError('the private BSS size word at file offset %#x must be %#x (the six-group '
                         'base grows it for the shutter sound unit state); the payload carries %s'
                         % (lo, BSS_SIZE, word.hex()))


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


# One table entry per byte value: 1 when some branch-family recognizer could
# accept a word carrying that byte in its most significant position (the
# little-endian word's byte 3), else 0.  Filtering on those bytes first, via
# one strided slice and one translate pass, keeps the whole-image scan at
# bytes speed; only candidate words pay the bit-math decode.
_TOP_BYTE_CANDIDATES = bytes(
    1 if (b & 0x7C) == 0x14 or b == 0x54 or (b & 0x7E) in (0x34, 0x36) else 0
    for b in range(256))


def _check_chain_safety(image, base, spans):
    """Assert exactly two branches in the image target the chain entry, each from its own source.

    The big span's own tail call at CHAIN_POINTER_VA is one, and its word must
    equal the vendored span bytes there.  The other is the back-jump of the
    base's shutter sound unit: the label hook replays the stock word of
    0x4032E130 and returns to CHAIN_VA, so exactly one unconditional branch
    inside the unit window names the chain entry, and its word must equal the
    base's word there.  Any other word branching to CHAIN_VA, or a changed
    cave word, is an unexpected entry into the chain and must fail the build.
    """
    hits = dict(_scan_chain_targets(image))
    cave = [va for va in hits if SHUTTERSOUND_LO <= va < SHUTTERSOUND_HI]
    if len(hits) != 2 or len(cave) != 1 or CHAIN_POINTER_VA not in hits:
        listed = ', '.join('%#x' % va for va in sorted(hits)) or 'none'
        raise ValueError('branch-family safety scan: found %d words branching to the chain entry %#x '
                         '(%s); expected exactly two: the span tail call at %#x and one back-jump '
                         'inside the shutter sound unit window [%#x, %#x)'
                         % (len(hits), CHAIN_VA, listed, CHAIN_POINTER_VA, SHUTTERSOUND_LO, SHUTTERSOUND_HI))
    expected = _span_word_at(spans, CHAIN_POINTER_VA)
    if hits[CHAIN_POINTER_VA] != expected:
        raise ValueError('the chain pointer at %#x is %#010x in the image but %#010x in the vendored '
                         'span bytes; the image word must come from the span itself'
                         % (CHAIN_POINTER_VA, hits[CHAIN_POINTER_VA], expected))
    cave_va = cave[0]
    at = cave_va - BASE
    image_word, base_word = hits[cave_va], struct.unpack_from('<I', base, at)[0]
    if image_word & 0xFC000000 != 0x14000000 or image_word != base_word:
        raise ValueError('the chain pointer at %#x is %#010x in the image but %#010x in the base; '
                         'the back-jump of the shutter sound unit is an unconditional branch and '
                         'must come from the base' % (cave_va, image_word, base_word))


def _scan_chain_targets(image):
    """Return (va, word) for every aligned word that decodes to a branch at CHAIN_VA.

    Covers the PC-relative branch families by pure bit math: b and bl
    (imm26), b.cond, cbz and cbnz (imm19), tbz and tbnz (imm14).
    """
    top = image[3::4]
    marked = top.translate(_TOP_BYTE_CANDIDATES)
    hits = []
    pos = marked.find(1)
    while pos != -1:
        off = pos * 4
        word = struct.unpack_from('<I', image, off)[0]
        if _branch_target(word, BASE + off) == CHAIN_VA:
            hits.append((BASE + off, word))
        pos = marked.find(1, pos + 1)
    return hits


def _branch_target(word, at):
    """Decode a branch-family word to its target VA; None when it is no branch family."""
    if (word & 0x7C000000) == 0x14000000:  # b / bl
        return at + _sext(word & 0x03FFFFFF, 26) * 4
    if (word & 0xFF000010) == 0x54000000:  # b.cond
        return at + _sext((word >> 5) & 0x7FFFF, 19) * 4
    if (word & 0x7E000000) == 0x34000000:  # cbz / cbnz
        return at + _sext((word >> 5) & 0x7FFFF, 19) * 4
    if (word & 0x7E000000) == 0x36000000:  # tbz / tbnz
        return at + _sext((word >> 5) & 0x3FFF, 14) * 4
    return None


def _span_word_at(spans, va):
    """Return the vendored word at VA va from whichever span covers it."""
    for span in spans:
        lo = int(span['va'], 16)
        size = len(span['bytes']) // 2
        if lo <= va < lo + size:
            return struct.unpack_from('<I', bytes.fromhex(span['bytes']), va - lo)[0]
    raise ValueError('no vendored span covers the safety-scan anchor %#x; the big span must contain '
                     'the chain tail call' % va)


def _encode_b(va, target):
    """Encode the ARM64 word for `b target` placed at VA va, little-endian."""
    return struct.pack('<I', 0x14000000 | ((target - va) // 4 & 0x3FFFFFF))


def _sext(value, bits):
    """Sign-extend the low `bits` bits of value."""
    if value & (1 << (bits - 1)):
        value -= 1 << bits
    return value
