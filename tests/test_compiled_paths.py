#!/usr/bin/env python3
"""Exercise the released loader with native and Windows-style paths; no firmware or compiler.

Also guards the one exemption of tools/check_repository.py: the vendored SP
snapshot is released by hash lock only, so each negative control builds a
throwaway git repository around the checker.
"""
import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path, PureWindowsPath
import re
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from z8patch import compiled
from tools.check_release import CODE_FILES, TAG

GIT = shutil.which('git')
# The six vendor files that are committed; the two *.bin files of the lock follow the *.bin ignore rule.
VENDOR_LOCK = 'vendor/SP-z8-spd-v36lite.lock.json'
COMMITTED_VENDOR = (
    VENDOR_LOCK,
    'vendor/SP-z8-spd-v36lite/LICENSE',
    'vendor/SP-z8-spd-v36lite/NOTICE',
    'vendor/SP-z8-spd-v36lite/data/af0447-spans-lite.json',
    'vendor/SP-z8-spd-v36lite/data/core-lite-hooks.json',
    'vendor/SP-z8-spd-v36lite/data/patches-lite.json',
)
UNITS = ('precapture','pixelshift','pixelshift-af','opengate','anamorphic','h265','log','quality','shared','precapture-menu','heif-icc','heif-format','heif-capture','heif-drive','area-thumbnail','area-quick','heif-srgb','area-sizes','area-formula','video-orientation','framing-fixes')
FOLDERS = {'precapture':'z8precapture/', 'pixelshift':'z8pixelshift/src/', 'pixelshift-af':'z8pixelshift/src/', 'opengate':'z8opengate/src/', 'anamorphic':'z8anamorphic/', 'h265':'z8h265/', 'log':'z8log/', 'quality':'z8quality/', 'shared':'z8patch/src/','precapture-menu':'z8precapture/menu/','heif-icc':'z8heif/icc/','heif-format':'z8heif/format/','heif-capture':'z8heif/capture/','heif-drive':'z8heif/drive/','area-thumbnail':'z8area/thumbnail/','area-quick':'z8area/quick/','heif-srgb':'z8heif/srgb/','area-sizes':'z8area/sizes/','area-formula':'z8area/formula/','video-orientation':'z8videoorientation/','framing-fixes':'z8opengate/fixes/'}


class WindowsPathView:
    """Keep host file I/O, but let pathlib render relative names as on Windows."""
    def __init__(self, path):
        self.path = path

    def __truediv__(self, other):
        return type(self)(self.path / other)

    def __lt__(self, other):
        return self.path < other.path

    def __getattr__(self, name):
        return getattr(self.path, name)

    def iterdir(self):
        return (type(self)(p) for p in self.path.iterdir())

    def rglob(self, pattern):
        return (type(self)(p) for p in self.path.rglob(pattern))

    def relative_to(self, other):
        relative = self.path.relative_to(other.path)
        return PureWindowsPath(*relative.parts)


class CompiledPathTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='nikon-path-tests-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        # Independently specified manifest keys; no production path/hash helper is used.
        self.sources = {
            'z8precapture/firmware.c': b'/* test fixture, not firmware */\r\n',
            'z8precapture/crc32_table.inc': b'0, 1, 2,\n',
            'z8pixelshift/src/ps8.c': b'/* pixel-shift fixture */\n',
            'z8pixelshift/src/af_unit.c': b'/* AF fixture */\n',
            'z8pixelshift/src/fixture.h': b'#define FIXTURE 1\n',
            'z8opengate/src/d10_hooks.S': b'/* assembly fixture */\n',
            'z8opengate/src/fixture.inc': b'/* include fixture */\n',
            'z8anamorphic/src/hooks.S': b'/* geometry fixture */\n',
            'z8h265/src/hooks.S': b'/* bitrate fixture */\n',
            'z8h265/tiers.json': b'{}\n',
            'z8log/src/hooks.S': b'/* log fixture */\n',
            'z8log/data.json': b'{}\n',
            'z8quality/src/hooks.S': b'/* star fixture */\n',
            'z8quality/icons/fixture.png': b'fake png fixture\n',
            'z8patch/src/shared.S': b'/* shared fixture */\n',
            'z8videoorientation/src/hooks.S': b'/* orientation fixture */\n',
            'z8videoorientation/patcher.py': b'# orientation patcher fixture\n',
        }
        for name in ('precapture-menu', 'heif-icc', 'heif-format', 'heif-capture', 'heif-drive', 'area-thumbnail', 'area-quick', 'heif-srgb', 'area-sizes', 'area-formula', 'framing-fixes'):
            self.sources[FOLDERS[name]+'hooks.S'] = b'/* assembly fixture */\n'
        for name, raw in self.sources.items():
            target = self.root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(raw)
        (self.root / 'resources').mkdir()
        self.profiles = {}
        self.code = {}
        for name in UNITS:
            folder = FOLDERS[name]
            code = b'test-only byte sequence: ' + name.encode('ascii')
            self.code[name] = code
            resource = 'resources/' + name + '.bin'
            (self.root / resource).write_bytes(code)
            # The C-unit source scan (compiled.source_files) iterates the
            # z8precapture top level only, so the precapture-menu fixture
            # below z8precapture/menu/ is not part of the precapture profile.
            flat_only = name == 'precapture'
            self.profiles[name] = {
                'source_sha256': {key: hashlib.sha256(raw).hexdigest()
                                  for key, raw in self.sources.items()
                                  if key.startswith(folder)
                                  and (not flat_only
                                       or '/' not in key[len(folder):])},
                'resource': resource, 'bytes': len(code),
                'sha256': hashlib.sha256(code).hexdigest(), 'symbols': {},
            }
        (self.root / 'resources/compiled.json').write_text(
            json.dumps({'units': self.profiles}), encoding='utf-8')

    def roots(self):
        return (('native', self.root), ('Windows', WindowsPathView(self.root)))

    def test_reviewed_repository_sources_match_on_both_path_flavours(self):
        expected = json.loads((ROOT / 'resources/compiled.json').read_text(encoding='utf-8'))['units']
        for label, root in (('native', ROOT), ('Windows', WindowsPathView(ROOT))):
            with patch.object(compiled, 'ROOT', root):
                for name in UNITS:
                    with self.subTest(paths=label, unit=name):
                        self.assertEqual(compiled.source_files(name), expected[name]['source_sha256'])

    def test_exact_prebuilt_loads_without_compiler(self):
        for label, root in self.roots():
            with patch.object(compiled, 'ROOT', root), patch.object(
                    compiled, 'compile_unit', side_effect=AssertionError('Unexpected compiler')):
                for name in UNITS:
                    with self.subTest(paths=label, unit=name):
                        code, profile = compiled.load(name)
                        self.assertEqual(code, self.code[name])
                        self.assertEqual(profile, self.profiles[name])

    def test_source_mode_uses_same_path_guard(self):
        for label, root in self.roots():
            with patch.object(compiled, 'ROOT', root):
                for name in UNITS:
                    with self.subTest(paths=label, unit=name), patch.object(
                            compiled, 'compile_unit', return_value=(self.code[name], {'symbols': {}})) as compiler:
                        code, _ = compiled.load(name, 'source', 'test-compiler')
                        self.assertEqual(code, self.code[name])
                        compiler.assert_called_once_with(name, 'test-compiler')

    def test_source_byte_changes_are_rejected_before_compilation(self):
        name = 'z8precapture/firmware.c'
        # CRLF -> LF is a byte change, even though paths are normalized.
        (self.root / name).write_bytes(self.sources[name].replace(b'\r\n', b'\n'))
        for label, root in self.roots():
            for mode in ('prebuilt', 'source'):
                with self.subTest(paths=label, mode=mode), patch.object(compiled, 'ROOT', root), patch.object(
                        compiled, 'compile_unit', side_effect=AssertionError('Unexpected compiler')):
                    with self.assertRaisesRegex(ValueError, 'Compiled patch source does not match'):
                        compiled.load('precapture', mode)

    def test_missing_or_additional_source_is_rejected(self):
        missing = self.root / 'z8precapture/firmware.c'
        extra = self.root / 'z8precapture/unreviewed.h'
        for label, root in self.roots():
            with patch.object(compiled, 'ROOT', root):
                for kind in ('missing', 'extra'):
                    with self.subTest(paths=label, change=kind):
                        if kind == 'missing':
                            missing.unlink()
                        else:
                            extra.write_bytes(b'/* extra */\n')
                        try:
                            with self.assertRaisesRegex(ValueError, 'Compiled patch source does not match'):
                                compiled.load('precapture')
                        finally:
                            if kind == 'missing':
                                missing.write_bytes(self.sources['z8precapture/firmware.c'])
                            else:
                                extra.unlink()

    def test_changed_binary_is_rejected(self):
        for label, root in self.roots():
            with patch.object(compiled, 'ROOT', root):
                for name in UNITS:
                    with self.subTest(paths=label, unit=name):
                        path = self.root / self.profiles[name]['resource']
                        raw = self.code[name]
                        path.write_bytes(bytes([raw[0] ^ 1]) + raw[1:])
                        try:
                            with self.assertRaisesRegex(ValueError, 'Patch code differs from the reviewed recipe'):
                                compiled.load(name)
                        finally:
                            path.write_bytes(raw)

    def test_missing_binary_has_no_fallback(self):
        for label, root in self.roots():
            with patch.object(compiled, 'ROOT', root), patch.object(
                    compiled, 'compile_unit', side_effect=AssertionError('Unexpected compiler')):
                for name in UNITS:
                    with self.subTest(paths=label, unit=name):
                        path = self.root / self.profiles[name]['resource']
                        path.unlink()
                        try:
                            with self.assertRaisesRegex(ValueError, 'Precompiled patch missing'):
                                compiled.load(name)
                        finally:
                            path.write_bytes(self.code[name])

    def test_release_code_files_add_exactly_the_shutter_sound_unit(self):
        units = json.loads((ROOT / 'resources/compiled.json').read_text(encoding='utf-8'))['units']
        pin = json.loads((ROOT / 'resources/shuttersound.json').read_text(encoding='utf-8'))
        self.assertIn('resources/shuttersound.bin', CODE_FILES)
        self.assertEqual(set(CODE_FILES) - {u['resource'] for u in units.values()}, {'resources/shuttersound.bin'})
        self.assertEqual(len(CODE_FILES), len(units) + 1)
        self.assertTrue({'bytes', 'sha256', 'filled_sha256'} <= set(pin),
                        'shuttersound.json must pin the unit recipe fields')

    def test_revision_release_tag_is_explicit(self):
        for value in ('v0.3.0', 'v0.3.0-rc.1', 'v0.3.0-r1', 'v0.3.0-r12'):
            with self.subTest(tag=value):
                self.assertIsNotNone(re.fullmatch(TAG, value))
        for value in ('v0.3.0-r0', 'v0.3.0-r01', 'v0.3.0-r', 'v0.3.0-other'):
            with self.subTest(tag=value):
                self.assertIsNone(re.fullmatch(TAG, value))


@unittest.skipUnless(GIT and (ROOT / VENDOR_LOCK).is_file(), 'needs git and the vendored SP snapshot')
class RepositoryVendorExemptionTests(unittest.TestCase):
    """The vendor/ exemption of tools/check_repository.py is a hash lock, not a blanket allow.

    The checker runs in CI on every host with plain python3, as this file does,
    so its negative controls live here. Each test writes the checker and the six
    committed vendor files, exactly as the index of this checkout holds them,
    into throwaway git repositories under one temporary directory. The real
    index is never touched.
    """

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='nikon-repository-check-')
        self.addCleanup(self.temp.cleanup)
        # A hook or another git context must not leak into the throwaway repositories.
        self.env = {key: value for key, value in os.environ.items() if not key.startswith('GIT_')}
        try:
            raw = self.git(ROOT, 'cat-file', '--batch',
                           data=b''.join(b':' + name.encode() + b'\n' for name in COMMITTED_VENDOR)).stdout
        except (OSError, subprocess.CalledProcessError):
            self.skipTest('this checkout is not a git repository')
        self.committed = {}
        for name in COMMITTED_VENDOR:
            header, _, raw = raw.partition(b'\n')
            if header.endswith(b' missing'):
                self.skipTest('the vendored SP snapshot is not in the index of this checkout')
            size = int(header.rsplit(b' ', 1)[1])
            self.committed[name], raw = raw[:size], raw[size + 1:]

    def git(self, folder, *args, data=None):
        return subprocess.run(['git', '-C', str(folder), *args], input=data, env=self.env,
                              capture_output=True, check=True)

    def stage(self, files):
        """Write the checker and `files` ({path: bytes}) into a new git repository; return its root."""
        repo = Path(self.temp.name) / ('repo%d' % len(list(Path(self.temp.name).iterdir())))
        (repo / 'tools').mkdir(parents=True)
        shutil.copyfile(ROOT / 'tools' / 'check_repository.py', repo / 'tools' / 'check_repository.py')
        for name, raw in files.items():
            (repo / name).parent.mkdir(parents=True, exist_ok=True)
            (repo / name).write_bytes(raw)
        self.git(repo, 'init', '-q')
        self.git(repo, '-c', 'core.autocrlf=false', 'add', '-A')
        return repo

    def check(self, repo, *modes):
        """Run the checker in `repo`; return (exit code, stdout, [flagged path: reason])."""
        result = subprocess.run([sys.executable, '-B', 'tools/check_repository.py', *modes],
                                cwd=repo, env=self.env, capture_output=True, text=True)
        return result.returncode, result.stdout, result.stderr.splitlines()

    def test_committed_vendor_files_pass(self):
        code, out, issues = self.check(self.stage(dict(self.committed)), '--all')
        self.assertEqual((code, issues), (0, []), out)
        self.assertIn('issues: 0.', out)

    def test_tampered_vendor_file_is_rejected(self):
        # Each committed vendor file in turn, with its last byte replaced.
        for name, raw in self.committed.items():
            with self.subTest(path=name):
                code, out, issues = self.check(self.stage({**self.committed, name: raw[:-1] + b'X'}), '--all')
                self.assertEqual(code, 1, out)
                if name == VENDOR_LOCK:
                    # A changed lock fails its pin, and an untrusted lock releases
                    # nothing: the other five files are refused as well.
                    self.assertIn(VENDOR_LOCK + ': vendor lock differs from the reviewed pin', issues)
                    self.assertEqual(len(issues), len(COMMITTED_VENDOR), issues)
                else:
                    self.assertEqual(issues, [name + ': vendor file differs from the lock'], out)

    def test_rewritten_lock_does_not_release_a_tampered_file(self):
        # The lock and one file change so that they agree with each other. The
        # pin on the lock itself must still refuse the whole vendor directory.
        name = 'vendor/SP-z8-spd-v36lite/NOTICE'
        tampered = self.committed[name][:-1] + b'X'
        lock = json.loads(self.committed[VENDOR_LOCK])
        lock['files']['NOTICE'] = dict(sha256=hashlib.sha256(tampered).hexdigest(), bytes=len(tampered))
        files = {**self.committed, VENDOR_LOCK: json.dumps(lock, indent=2).encode(), name: tampered}
        code, out, issues = self.check(self.stage(files), '--all')
        self.assertEqual(code, 1, out)
        self.assertIn(VENDOR_LOCK + ': vendor lock differs from the reviewed pin', issues)
        self.assertIn(name + ': no reviewed vendor lock, so no vendor file is released', issues)

    def test_unlisted_vendor_file_stays_rejected(self):
        extra = 'vendor/SP-z8-spd-v36lite/data/extra.json'
        code, out, issues = self.check(self.stage({**self.committed, extra: b'{}\n'}), '--all')
        self.assertEqual((code, issues), (1, [extra + ': vendor file is not in the lock']), out)

    def test_staged_vendor_file_is_judged_against_the_unchanged_lock(self):
        # The pre-commit path: only the vendor file is staged, so the lock is not
        # among the checked names. The checker must still read it from the index.
        repo = self.stage(dict(self.committed))
        self.git(repo, '-c', 'user.name=test', '-c', 'user.email=test@example.invalid',
                 '-c', 'commit.gpgsign=false', 'commit', '-q', '--no-verify', '-m', 'base')
        name = 'vendor/SP-z8-spd-v36lite/NOTICE'
        (repo / name).write_bytes(self.committed[name][:-1] + b'X')
        self.git(repo, 'add', '-A')
        code, out, issues = self.check(repo, '--staged')
        self.assertEqual((code, issues), (1, [name + ': vendor file differs from the lock']), out)


if __name__ == '__main__':
    unittest.main(verbosity=2)
