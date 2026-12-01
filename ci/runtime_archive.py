"""Prepare the pinned GCC source snapshot, excluding recorded Go test fixtures only."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import os
import tarfile
import tempfile


def prepare(source, output, record):
    if hashlib.sha256(source.read_bytes()).hexdigest() != record['upstream_archive_sha256']:
        raise ValueError('wrong upstream GCC archive')
    omitted = record['omitted_test_fixtures']
    if not omitted or any(not name.startswith('gcc-12.2.0/libgo/go/') or
                          not ('/testdata/' in name or name.endswith('_test.go')) for name in omitted):
        raise ValueError('only recorded Go test fixtures may be omitted')
    seen = set()
    output.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(dir=output.parent)
    try:
        with os.fdopen(fd, 'wb') as raw, gzip.GzipFile(fileobj=raw, mode='wb', filename='', mtime=0) as compressed:
            with tarfile.open(source, 'r:*') as incoming, tarfile.open(fileobj=compressed, mode='w|', format=tarfile.PAX_FORMAT) as outgoing:
                for member in incoming:
                    if member.name in omitted:
                        if not member.isfile() or hashlib.sha256(incoming.extractfile(member).read()).hexdigest() != omitted[member.name]['sha256']:
                            raise ValueError('changed omitted GCC fixture')
                        seen.add(member.name)
                        continue
                    outgoing.addfile(member, incoming.extractfile(member) if member.isfile() else None)
        if seen != set(omitted):
            raise ValueError('missing omitted GCC fixture')
        if hashlib.sha256(Path(temporary).read_bytes()).hexdigest() != record['sha256']:
            raise ValueError('prepared GCC archive does not match pin')
        os.replace(temporary, output)
    finally:
        Path(temporary).unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    policy = json.loads((Path(__file__).resolve().parent / 'runtime-source-policy.json').read_text())
    record = next(row for row in policy['source_materials'] if 'omitted_test_fixtures' in row)
    prepare(args.input, args.output, record)
    print('Prepared GCC runtime source snapshot: PASS')


if __name__ == '__main__':
    main()
