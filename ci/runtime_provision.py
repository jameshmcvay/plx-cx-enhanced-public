"""Acquire pinned runtime source materials without a pre-existing developer checkout."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

import deps
from runtime_archive import prepare
from runtime_sources import POLICY_PATH, validate_policy


def git_archive(record):
    acquisition = record['acquisition']
    revision = acquisition['commit']
    if len(revision) != 40 or any(c not in '0123456789abcdef' for c in revision):
        raise ValueError('runtime recipe needs a full pinned commit')
    url = acquisition['url']
    if not url.startswith('https://'):
        raise ValueError('runtime recipe needs an HTTPS repository')
    with tempfile.TemporaryDirectory(prefix='runtime-recipe-') as directory:
        subprocess.run(['git', 'init', '--bare', '--quiet', directory], check=True)
        subprocess.run(['git', '-C', directory, 'fetch', '--quiet', '--depth=1', '--no-tags', url, revision], check=True)
        observed = subprocess.check_output(['git', '-C', directory, 'rev-parse', 'FETCH_HEAD'], text=True).strip()
        if observed != revision:
            raise ValueError('runtime recipe commit differs')
        paths = ['.'] + [':(exclude)' + p for p in record.get('omitted_absolute_symlinks', {})]
        return subprocess.check_output(['git', '-C', directory, 'archive', '--format=tar.gz', revision, '--', *paths])


def provision(record, output, cache):
    target = output / record['path']
    if target.is_file() and deps.digest(target) == record['sha256']:
        return target
    output.mkdir(parents=True, exist_ok=True)
    acquisition = record['acquisition']
    if acquisition['kind'] == 'download':
        return deps.fetch_asset({'name': record['path'], 'url': acquisition['url'],
                                 'sha256': record['sha256']}, target, label='runtime sources')
    if acquisition['kind'] == 'gcc-snapshot':
        source = deps.fetch_asset({'name': acquisition['name'], 'url': acquisition['url'],
                                   'sha256': record['upstream_archive_sha256']},
                                  cache / acquisition['name'], label='runtime sources')
        prepare(source, target, record)
        return target
    if acquisition['kind'] != 'git':
        raise ValueError('unknown runtime source acquisition kind')
    data = git_archive(record)
    if hashlib.sha256(data).hexdigest() != record['sha256']:
        raise ValueError('prepared runtime archive checksum mismatch: ' + record['path'])
    fd, temporary = tempfile.mkstemp(dir=output)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(data)
        os.chmod(temporary, 0o644)
        os.replace(temporary, target)
    finally:
        Path(temporary).unlink(missing_ok=True)
    return target


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--cache', type=Path, help='upstream download cache (default: output/upstream)')
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    policy = json.loads((root / POLICY_PATH).read_text())
    validate_policy(policy)
    cache = args.cache or args.output / 'upstream'
    for record in policy['source_materials']:
        path = provision(record, args.output, cache)
        print('Verified runtime material: ' + path.name, flush=True)


if __name__ == '__main__':
    main()
