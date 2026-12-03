#!/usr/bin/env python3
"""Fetch or verify the vendored SP v36-lite snapshot against the committed hash lock."""
import argparse
import os
import sys
import tempfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from z8spaf.vendor import checked_file, checked_path, read_lock, sha, vendor_dir  # noqa: E402

# raw.githubusercontent.com serves the pinned tag's tree one file at a time.
RAW_BASE = 'https://raw.githubusercontent.com/South-Bridge/z8-single-point-subject-detection/v36-lite/'
TIMEOUT = 60


def download(name):
    url = RAW_BASE + name
    try:
        with urllib.request.urlopen(url, timeout=TIMEOUT) as response:
            return response.read()
    except OSError as e:
        raise ValueError('could not fetch %s: %s' % (url, e)) from e


def _install(source, target):
    """Copy one staged file onto its target atomically: temp file, then os.replace."""
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=str(target.parent), prefix=target.name + '-',
                                     suffix='.part', delete=False) as handle:
        handle.write(source.read_bytes())
        temp = Path(handle.name)
    try:
        os.replace(temp, target)
    except OSError:
        temp.unlink(missing_ok=True)
        raise


def fetch():
    """Download every locked file to a temp dir, verify all digests, only then install."""
    metadata = read_lock(ROOT)
    with tempfile.TemporaryDirectory() as temp:
        staged = Path(temp) / 'staged'
        for name, row in metadata['files'].items():
            payload = download(name)
            if len(payload) != row['bytes'] or sha(payload) != row['sha256']:
                raise ValueError('upstream file differs from the lock: %s (expected sha256 %s, %s '
                                 'bytes; got sha256 %s, %s bytes); nothing was written'
                                 % (name, row['sha256'], row['bytes'], sha(payload), len(payload)))
            path = staged / checked_path(name)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(payload)
        for name in metadata['files']:
            # One path expression (checked_path) for staging and install alike.
            _install(staged / checked_path(name), vendor_dir(ROOT) / checked_path(name))
    return len(metadata['files'])


def verify():
    """Check the installed snapshot against the lock; never touches the network."""
    metadata = read_lock(ROOT)
    for name, row in metadata['files'].items():
        checked_file(ROOT, name, row)
    return len(metadata['files'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true',
                        help='check the installed snapshot offline instead of fetching')
    args = parser.parse_args()
    try:
        count = verify() if args.verify else fetch()
    except (ValueError, OSError) as e:
        sys.exit('error: %s' % e)
    action = 'PASS: verified' if args.verify else 'Installed'
    print('%s %d locked files in %s' % (action, count, vendor_dir(ROOT).relative_to(ROOT)))


if __name__ == '__main__':
    main()
