#!/usr/bin/env python3
"""Build the all-features firmware with the SP single-point AF overlay and the shutter-sound addition.

The chain composes four reviewed layers and never edits them: the official
package unpacks to the stock module 2, features.build() applies the five
feature groups, z8spaf.overlay.apply() layers the vendored SP v36-lite
snapshot on top (including the Q3 hook re-pointing and the shutter-sound
chain patch), the payload CRC16 is recomputed so the stacked builder's gate
holds, z8shuttersound.stack appends the shutter-sound unit, and stack.pack()
repackages the container with the longer module.

The CLI mirrors shutter_sound.py: build, verify in-process, then create the
output directory only after verification passes.  features and
shutter_sound import capstone at module load, so sp_af.py imports them
inside the library functions; the argument checks then reject malformed
invocations without the optional dependency.
"""
import argparse
import binascii
import json
import os
import re
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from z8prores.package import PACKAGE_BYTES, Package, require, require_official_input, sha  # noqa: E402
from z8prores.patcher import public_words  # noqa: E402
from z8shuttersound import stack  # noqa: E402
from z8spaf import overlay  # noqa: E402
from z8spaf.vendor import load_vendor  # noqa: E402

# Module 2 geometry, mirrored from shutter_sound.py (the direct precedent).
STOCK_BYTES = 81807711
VERSION_AT = 0x14EAA90
CODE_VERSION_AT = 0xEB29FC


def build_spaf(raw, version, tag, code_source='prebuilt', llvm=None, keep=None):
    """Return (packet, meta): five-group base -> SP overlay -> stacked shutter sound."""
    from features import FEATURES, build as features_build
    from shutter_sound import module_name
    require_official_input(raw)
    require(code_source in ('prebuilt', 'source'), 'Select prebuilt or source for the shutter-sound unit')
    package = Package(raw)
    base_eg, base_report = features_build(package.eg, version, tag, list(FEATURES))
    vendor = load_vendor(ROOT)
    image, overlay_report = overlay.apply(base_eg[:-2], package.eg[:-2], vendor,
                                          overlay.unit_ranges(ROOT))
    # The overlay works on the CRC-less payload; recompute the module CRC so
    # the stacked builder's zero-CRC gate on the base module holds.
    eg_sp = bytes(image) + struct.pack('>H', binascii.crc_hqx(bytes(image), 0))
    eg, sound_report = stack.stack(package.eg, eg_sp, llvm=llvm or stack.LLVM,
                                   keep=keep, code_source=code_source)
    name = module_name(version, tag)
    packet = stack.pack(package, eg, name)
    meta = dict(base_features=list(FEATURES), base_sha256=sha(base_eg), base_report=base_report,
                sp_overlay=overlay_report, shutter_sound=sound_report, module_name=name,
                output_identity=f'{version}.{tag}', input_sha256=package.sha256,
                output_sha256=sha(packet), output_bytes=len(packet),
                payload_sha256=sha(eg), payload_bytes=len(eg))
    return packet, meta


def verify_spaf(original, candidate, version, tag):
    """Independent audit: container readback plus a full rebuild from the stock input."""
    from features import FEATURES, build as features_build
    from shutter_sound import identity, module_name
    require_official_input(original)
    ident = identity(version, tag)
    package = Package(original)
    eg = stack.unpack(package, candidate, module_name(version, tag))
    require(len(eg) > STOCK_BYTES, 'Candidate module did not grow beyond stock')
    with tempfile.TemporaryDirectory() as tmp:
        base_eg, base_report = features_build(package.eg, version, tag, list(FEATURES))
        vendor = load_vendor(ROOT)
        image, overlay_report = overlay.apply(base_eg[:-2], package.eg[:-2], vendor,
                                              overlay.unit_ranges(ROOT))
        eg_sp = bytes(image) + struct.pack('>H', binascii.crc_hqx(bytes(image), 0))
        # Hardcoded code_source='prebuilt' is sound here: z8shuttersound/builder.py's
        # source mode rejects any unit that differs from the reviewed
        # resources/shuttersound.json, so source and prebuilt builds stack identical bytes.
        expected, sound_report = stack.stack(package.eg, eg_sp, keep=Path(tmp) / 'build',
                                            code_source='prebuilt')
    require(eg == expected, 'Stacked EG differs from the independent rebuild')

    # Window audit over the stock prefix: everything outside the declared
    # edits must equal the stock bytes, whatever the manifests claim.  Unlike
    # the shutter-sound-only audit, overlapping windows merge: the SP big
    # span legitimately covers the five-group base's Q3 hook edit at
    # 0xDDE78C, and the stacker's label patch sits right after the chain word.
    windows = {(CODE_VERSION_AT, 12), (VERSION_AT, 8), (STOCK_BYTES - 11, 8), (STOCK_BYTES - 2, 2)}

    def as_offset(value):
        return int(value, 16) if isinstance(value, str) else int(value)

    for row in base_report['edits']:
        windows.add((as_offset(row['offset']), int(row['bytes'])))
    for offset, size in overlay_report['windows']:
        windows.add((int(offset), int(size)))
    for row in sound_report['patches']:
        windows.add((as_offset(row['offset']), int(row['bytes'])))
    merged = []
    for offset, size in sorted(windows):
        end = offset + size
        require(0 <= offset and end <= STOCK_BYTES, 'Out-of-range patch window')
        if merged and offset <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([offset, end])
    end = 0
    for offset, stop in merged:
        require(eg[end:offset] == package.eg[end:offset], 'Unlisted change in preserved stock bytes')
        end = stop
    require(eg[end:STOCK_BYTES] == package.eg[end:STOCK_BYTES], 'Unlisted trailing stock change')
    require(eg[VERSION_AT:VERSION_AT + 8] == ident, 'Runtime identity mismatch')
    require(eg[CODE_VERSION_AT:CODE_VERSION_AT + 12] == public_words(version), 'Public identity mismatch')
    require(eg[-15:-2] == b'Ver.' + ident + b'\0', 'Trailer identity mismatch')
    require(eg[STOCK_BYTES - 15:STOCK_BYTES - 2] == b'Ver.' + ident + b'\0', 'Base trailer mismatch')
    return dict(status='PASS', features=list(FEATURES), version=version, tag=tag, module_bytes=len(eg),
                base_windows=len(base_report['edits']), overlay_windows=len(overlay_report['windows']),
                overlay_drops=overlay_report['drops'], repoint=overlay_report['repoint'],
                shutter_sound_patches=len(sound_report['patches']),
                checks=['container roundtrip', 'independent rebuild', 'stock-prefix merged window audit',
                        'identity fields', 'EG CRC'])


def llvm_folder(value):
    folder = value or os.environ.get('Z8_LLVM_BIN') or stack.LLVM
    require(folder, 'Set --llvm-bin or Z8_LLVM_BIN for the shutter-sound unit')
    return folder


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('firmware', type=Path, help='User-supplied complete Z8 firmware .bin')
    ap.add_argument('--check', action='store_true', help='Read-only input compatibility and integrity check')
    ap.add_argument('--version', help='Output version NN.NN shared by the feature base and the final firmware')
    ap.add_argument('--tag', default='p0', help='Internal revision suffix: lowercase letter plus digit; default p0')
    ap.add_argument('--code-source', choices=['prebuilt', 'source'], default='prebuilt',
                    help='Shutter-sound unit: reviewed prebuilt zero-slot bytes (default) or compile with LLVM')
    ap.add_argument('--llvm-bin', help='LLVM bin directory for the shutter-sound unit; also Z8_LLVM_BIN')
    ap.add_argument('--keep', type=Path, help='Directory receiving the shutter-sound build working files')
    ap.add_argument('--output', type=Path, help='New output directory; must not already exist')
    a = ap.parse_args()
    if a.check and (a.output or a.version or a.tag != 'p0' or a.keep or a.llvm_bin
                    or a.code_source != 'prebuilt'):
        ap.error('--check cannot be combined with output options')
    if not a.check:
        require(a.version and a.output, 'Building requires --version and --output; use --check for read-only inspection')
        require(re.fullmatch(r'[0-9]{2}\.[0-9]{2}', a.version), 'Version must be NN.NN')
        require(re.fullmatch(r'[a-z][0-9]', a.tag), 'Tag must be a lowercase letter and digit')
    require(a.firmware.is_file(), 'Input must be a regular firmware file')
    require(a.firmware.stat().st_size == PACKAGE_BYTES, 'Unsupported firmware length')
    if not a.check:
        require(not a.output.exists(), 'Output directory already exists; use a new directory')
        if not a.keep:
            a.keep = a.output.with_name(a.output.name + '-sp-af-build')
    raw = a.firmware.read_bytes()
    require_official_input(raw)
    package = Package(raw)
    if a.check:
        try:
            load_vendor(ROOT)
            sp_overlay = 'v36-lite vendored and locked'
        except (ValueError, OSError, KeyError) as exc:
            sp_overlay = 'unavailable: ' + str(exc)
        info = dict(status='COMPATIBLE', input_sha256=package.sha256,
                    identity=package.eg[VERSION_AT:VERSION_AT + 8].decode(), modules=package.modules,
                    base_features='the five feature groups (fixed)', sp_overlay=sp_overlay,
                    shutter_sound_unit='prebuilt' if (ROOT / 'resources' / 'shuttersound.bin').is_file() else 'missing')
        print(json.dumps(info, indent=2))
        return
    llvm = llvm_folder(a.llvm_bin) if a.code_source == 'source' else (a.llvm_bin or os.environ.get('Z8_LLVM_BIN') or stack.LLVM)
    packet, meta = build_spaf(raw, a.version, a.tag, a.code_source, llvm, a.keep)
    independent = verify_spaf(raw, packet, a.version, a.tag)
    name = 'Z_8_' + a.version.replace('.', '') + '.bin'
    provenance = dict(source_commit=None, source_tree_clean=None)
    release = ROOT / 'release-manifest.json'
    if release.is_file():
        record = json.loads(release.read_text())
        provenance.update(source_commit=record['source_commit'], release_tag=record['tag'],
                          release_manifest_sha256=sha(release.read_bytes()))
    else:
        try:
            commit = subprocess.check_output(['git', '-C', str(ROOT), 'rev-parse', 'HEAD'],
                                             stderr=subprocess.DEVNULL, text=True).strip()
            dirty = subprocess.check_output(['git', '-C', str(ROOT), 'status', '--porcelain'],
                                            stderr=subprocess.DEVNULL, text=True)
            provenance.update(source_commit=commit, source_tree_clean=not dirty.strip())
        except (OSError, subprocess.CalledProcessError):
            pass
    base = meta['base_report']
    report = dict(base_features=meta['base_features'], output_identity=meta['output_identity'],
                  provenance=provenance, status='BUILT_AND_LOCALLY_VERIFIED',
                  input_sha256=meta['input_sha256'], input_filename=a.firmware.name, input_bytes=len(raw),
                  output_sha256=meta['output_sha256'], output_bytes=meta['output_bytes'], output_filename=name,
                  output_eg_sha256=meta['payload_sha256'], output_eg_bytes=meta['payload_bytes'],
                  input_modules=package.modules, module_name=meta['module_name'],
                  base_sha256=meta['base_sha256'],
                  base_report=dict(features=base['features'], input_identity=base['input_identity'],
                                   output_identity=base['output_identity'], profiles=base['profiles'],
                                   edits=len(base['edits']), preserved_ranges=len(base['preserved_ranges']),
                                   all_bytes_outside_edits_preserved=base['all_bytes_outside_edits_preserved']),
                  sp_overlay=meta['sp_overlay'], shutter_sound=meta['shutter_sound'],
                  independent_verification=independent,
                  scope='All five feature groups plus the SP single-point AF overlay and the shutter-sound '
                        'addition; offline-verified only; on-camera status per docs/validation.md')
    # Create only after verification. Exclusive creation never replaces input or an earlier build.
    # On I/O failure the directory is kept, without a successful manifest, for inspection.
    a.output.mkdir(parents=True, exist_ok=False)
    with (a.output / name).open('xb') as f:
        f.write(packet)
        f.flush()
        os.fsync(f.fileno())
    require(sha((a.output / name).read_bytes()) == report['output_sha256'], 'Output readback mismatch')
    require(sha(a.firmware.read_bytes()) == meta['input_sha256'], 'Input changed during build')
    with (a.output / 'SHA256SUMS.txt').open('x') as f:
        f.write(report['output_sha256'] + '  ' + name + '\n')
    with (a.output / 'manifest.json').open('x') as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
        f.write('\n')
    print(json.dumps(dict(status=report['status'], output=str(a.output / name), sha256=report['output_sha256'],
                          features=meta['base_features'], output_identity=report['output_identity'],
                          repoint=meta['sp_overlay']['repoint']), ensure_ascii=False, indent=2))


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, ImportError, EOFError, AssertionError, KeyError) as e:
        raise SystemExit('ERROR: ' + str(e))
