"""Load the vendored SP v36-lite single-point detection snapshot against its hash lock.

The snapshot comes from South-Bridge/z8-single-point-subject-detection tag
v36-lite.  Its JSON data files are committed; the two *.bin files are not
(they match the repository's *.bin ignore rule), so a fresh checkout must run
tools/prepare_sp_af_vendor.py once before load_vendor() can succeed.
"""
import hashlib
import json
from pathlib import Path, PurePosixPath

SCHEMA = 'nfp.sp-af-vendor/v1'
VENDOR_NAME = 'SP-z8-spd-v36lite'
PREPARE = 'python3 tools/prepare_sp_af_vendor.py'


class VendorData:
    """The verified snapshot: parsed manifests plus the raw code and arena bytes."""

    def __init__(self, spans, hooks, patches, core, arena):
        self.spans = spans
        self.hooks = hooks
        self.patches = patches
        self.core = core
        self.arena = arena

    def __repr__(self):
        return ('VendorData(spans=%d, hooks=%d, patches=%d, core=%d bytes, arena=%d bytes)'
                % (len(self.spans), len(self.hooks), len(self.patches), len(self.core), len(self.arena)))


def sha(payload):
    return hashlib.sha256(payload).hexdigest()


def checked_path(name):
    """Reject lock keys that could escape the vendor directory."""
    relative = PurePosixPath(name)
    if relative.is_absolute() or '..' in relative.parts or '\\' in name or ':' in name:
        raise ValueError('unsafe vendor snapshot path %r' % name)
    return relative


def lock_path(root):
    return Path(root) / 'vendor' / (VENDOR_NAME + '.lock.json')


def vendor_dir(root):
    return Path(root) / 'vendor' / VENDOR_NAME


def read_lock(root):
    """Parse the committed lock and check its schema."""
    path = lock_path(root)
    if not path.is_file():
        raise ValueError('vendor lock %s is missing; it is committed to the repository' % path)
    metadata = json.loads(path.read_text(encoding='utf-8'))
    if metadata.get('schema') != SCHEMA:
        raise ValueError('unexpected vendor lock schema %r in %s' % (metadata.get('schema'), path))
    if not isinstance(metadata.get('files'), dict) or not metadata['files']:
        raise ValueError('vendor lock %s lists no files' % path)
    return metadata


def checked_file(root, name, row):
    """Return one installed file's bytes, or raise ValueError naming the expected digest."""
    path = vendor_dir(root) / checked_path(name)
    expected = row['sha256']
    if not path.is_file():
        raise ValueError('vendored SP file %s is missing (expected sha256 %s, %s bytes); run %s'
                         % (name, expected, row['bytes'], PREPARE))
    payload = path.read_bytes()
    if len(payload) != row['bytes'] or sha(payload) != expected:
        raise ValueError('vendored SP file %s differs from the lock (expected sha256 %s, %s bytes; '
                         'got sha256 %s, %s bytes); run %s'
                         % (name, expected, row['bytes'], sha(payload), len(payload), PREPARE))
    return payload


def load_vendor(root):
    """Verify every locked file, then return the parsed v36-lite snapshot."""
    metadata = read_lock(root)
    payloads = {name: checked_file(root, name, row) for name, row in metadata['files'].items()}
    spans = json.loads(payloads['data/af0447-spans-lite.json'])['spans']
    hooks_manifest = json.loads(payloads['data/core-lite-hooks.json'])
    patches = json.loads(payloads['data/patches-lite.json'])['patches']
    core = payloads['data/core_lite.bin']
    arena = payloads['data/arena_v35.bin']
    # Three-way check: the code blob, the hooks manifest and the lock must all agree.
    code_bytes, code_sha = hooks_manifest['code_bytes'], hooks_manifest['code_sha256']
    if len(core) != code_bytes or sha(core) != code_sha:
        raise ValueError('core_lite.bin disagrees with the core-lite-hooks manifest: bin is %d bytes '
                         'sha256 %s, manifest claims code_bytes %s, code_sha256 %s'
                         % (len(core), sha(core), code_bytes, code_sha))
    return VendorData(spans, hooks_manifest['hooks'], patches, core, arena)
