#!/usr/bin/env python3
"""Full sp_af build, independent verification and determinism on the real firmware.

Skips with exit 0 when the official firmware or the vendored SP binaries are
absent, so the script stays runnable on a fresh checkout.  Otherwise it runs
the complete chain (five feature groups, SP overlay), the independent audit,
a second build for determinism, cheap tamper controls and the CLI end to end,
and pins the spec 4.2.2 re-pointing values.  Module 2 keeps its stock length:
the sp_af product carries no stacked layer.
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sp_af import build_spaf, verify_spaf  # noqa: E402

FIRMWARE = ROOT / 'firmware' / 'Z_8_0311.bin'
VERSION, TAG = '04.47', 'a1'
OUTPUT_NAME = 'Z_8_0447.bin'
STOCK_LEN = 81807711  # module 2 of the official package; the sp_af product never grows it
# Spec 4.2.2 records the re-pointing result for these pinned inputs: the Q3
# hook target T and the rewritten return word R both sit in the opengate unit.
EXPECT_T, EXPECT_R = 0x40951510, 0x40951534


def need(ok, message):
    if not ok:
        raise RuntimeError(message)


def reject(name, fn):
    try:
        fn()
    except (ValueError, KeyError, RuntimeError):
        print(name + ': REJECTED', flush=True)
        return
    raise RuntimeError('Accepted negative control: ' + name)


def main():
    if not FIRMWARE.is_file():
        print('SKIP: ' + str(FIRMWARE.relative_to(ROOT)) + ' is missing')
        return
    try:
        from z8spaf.vendor import load_vendor
        load_vendor(ROOT)
    except (ValueError, OSError, KeyError) as exc:
        print('SKIP: ' + str(exc))
        return
    raw = FIRMWARE.read_bytes()

    packet, meta = build_spaf(raw, VERSION, TAG)
    repoint = meta['sp_overlay']['repoint']
    need(repoint == {'T': EXPECT_T, 'R': EXPECT_R},
         're-pointing mismatch: got T=%#x R=%#x, spec 4.2.2 records T=%#x R=%#x'
         % (repoint['T'], repoint['R'], EXPECT_T, EXPECT_R))
    print('repoint: T=%#x R=%#x (matches spec 4.2.2)' % (repoint['T'], repoint['R']), flush=True)
    # Five groups plus SP only: module 2 stays at its stock length and the meta
    # carries no stacked-layer report.
    need(meta['payload_bytes'] == STOCK_LEN, 'module 2 is not at its stock length')
    need(not {'shutter_sound', 'module_name'} & set(meta), 'meta still carries a stacked-layer field')

    verify = verify_spaf(raw, packet, VERSION, TAG)
    need(verify['status'] == 'PASS', 'independent verification failed')
    need(verify['module_bytes'] == STOCK_LEN, 'verified module 2 is not the stock length')
    print('verify_spaf: PASS', flush=True)

    packet2, _ = build_spaf(raw, VERSION, TAG)
    need(packet2 == packet, 'second build differs from the first')
    print('determinism: PASS', flush=True)

    # Cheap tamper controls: each must be refused, at container level.
    # EG byte 0x1400000 is menu-text padding far from any declared window;
    # packet offset 550000 sits inside module 1, outside the EG.
    eg_at = 32 + 581844 + 0x1400000
    reject('wrong version', lambda: verify_spaf(raw, packet, '04.48', TAG))
    reject('wrong tag', lambda: verify_spaf(raw, packet, VERSION, 'b0'))
    reject('tampered EG byte', lambda: verify_spaf(
        raw, bytes(bytearray(packet)[:eg_at] + bytes([packet[eg_at] ^ 1]) + bytearray(packet)[eg_at + 1:]),
        VERSION, TAG))
    reject('tampered other module', lambda: verify_spaf(
        raw, bytes(bytearray(packet)[:550000] + bytes([packet[550000] ^ 1]) + bytearray(packet)[550001:]),
        VERSION, TAG))

    # CLI end to end: same packet, manifest and checksums, nothing else.  The
    # parent of the output directory must hold that directory alone: the build
    # leaves no working files next to its output.
    with tempfile.TemporaryDirectory() as directory:
        out = Path(directory) / 'cli'
        r = subprocess.run([sys.executable, '-B', str(ROOT / 'sp_af.py'), str(FIRMWARE),
                            '--version', VERSION, '--tag', TAG, '--output', str(out)],
                           capture_output=True, text=True)
        need(r.returncode == 0, 'CLI failed: ' + r.stderr[-400:])
        need((out / OUTPUT_NAME).read_bytes() == packet, 'CLI output differs from the library build')
        need({p.name for p in out.iterdir()} == {OUTPUT_NAME, 'manifest.json', 'SHA256SUMS.txt'},
              'Unexpected CLI output members')
        need([p.name for p in Path(directory).iterdir()] == ['cli'],
             'The CLI left files outside its output directory')
        manifest = json.loads((out / 'manifest.json').read_text())
        need(manifest['status'] == 'BUILT_AND_LOCALLY_VERIFIED'
             and manifest['output_sha256'] == meta['output_sha256']
             and manifest['output_eg_bytes'] == STOCK_LEN
             and manifest['sp_overlay']['repoint'] == repoint, 'CLI manifest mismatch')
        need(not {'shutter_sound', 'module_name'} & set(manifest),
             'CLI manifest still carries a stacked-layer field')
        need((out / 'SHA256SUMS.txt').read_text() == meta['output_sha256'] + '  ' + OUTPUT_NAME + '\n',
              'CLI checksums mismatch')
        print('CLI: PASS', flush=True)

    print('validate_spaf: PASS  sha256=' + meta['output_sha256'])


if __name__ == '__main__':
    main()
