#!/usr/bin/env python3
"""Run an ARM Cargo build with stable source paths in checkout and source-archive builds.

Fetch first so a cold registry has exactly the same mappings as a warm registry. Cargo's
source replacement and offline policy still apply. The actual build keeps its original
arguments, codegen flags, toolchain and dependency identities.
"""
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tomllib


def archive_commit(root):
    manifest = root / 'SOURCE-MANIFEST.json'
    if not manifest.exists():
        return None
    commit = json.loads(manifest.read_text()).get('git_commit')
    if not isinstance(commit, str) or not re.fullmatch(r'[0-9a-f]{40}', commit):
        raise ValueError('source manifest must carry a full lowercase Git commit')
    return commit


def path_maps(root, cargo_home, sysroot, revision):
    """Broad mappings precede specific ones: rustc uses the LAST matching prefix."""
    maps = [(str(root), '/plxnative')]
    lock = tomllib.loads((root / 'rust-modules/Cargo.lock').read_text())
    locked = {(p['name'], p['version']) for p in lock.get('package', [])
              if p.get('source', '').startswith('registry+')}
    directories = {name + '-' + version for name, version in locked}
    manifests = sorted(p for p in (cargo_home / 'registry/src').glob('*/*/Cargo.toml')
                       if p.parent.name in directories)
    manifests += sorted((root / 'rust-modules/cargo-vendor').glob('*/Cargo.toml'))
    for manifest in manifests:
        package = tomllib.loads(manifest.read_text())['package']
        name, version = package['name'], package['version']
        if not isinstance(name, str) or not isinstance(version, str):
            raise ValueError('dependency package name/version must be literal: ' + str(manifest))
        if (name, version) in locked:
            maps.append((str(manifest.parent), '/cargo/' + name + '-' + version))
    # Prebuilt std metadata already uses /rustc/<revision>; rustc does not remap
    # that foreign virtual filename. Map installed rust-src back to that identity.
    maps += [(str(sysroot / 'lib/rustlib/src/rust/library'), '/rustc/' + revision + '/library')]
    return maps


def build_env(root, cargo_home, sysroot, revision):
    env = dict(os.environ)
    encoded = env.get('CARGO_ENCODED_RUSTFLAGS')
    flags = encoded.split('\x1f') if encoded else shlex.split(env.get('RUSTFLAGS', ''))
    flags += ['--remap-path-prefix=' + source + '=' + target
              for source, target in path_maps(root, cargo_home, sysroot, revision)]
    env['CARGO_ENCODED_RUSTFLAGS'] = '\x1f'.join(flags)
    # Never inherit stale archive identity from a parent invocation.
    env.pop('PLX_SOURCE_COMMIT', None)
    commit = archive_commit(root)
    if commit:
        env['PLX_SOURCE_COMMIT'] = commit
    return env


def main(argv):
    if len(argv) < 3 or argv[0] != 'cargo' or not argv[1].startswith('+') or argv[2] != 'rustc':
        raise ValueError('expected cargo +<toolchain> rustc <unchanged build arguments>')
    root = Path(__file__).resolve().parents[1]
    cargo_home = Path(os.environ.get('CARGO_HOME', str(Path.home() / '.cargo'))).resolve()
    subprocess.run(argv[:2] + ['fetch', '--locked'], check=True)
    compiler = ['rustc', argv[1]]
    sysroot = Path(subprocess.check_output(compiler + ['--print', 'sysroot'], text=True).strip())
    identity = subprocess.check_output(compiler + ['-Vv'], text=True)
    match = re.search(r'^commit-hash: ([0-9a-f]{40})$', identity, re.M)
    if not match:
        raise ValueError('compiler must report its full source revision')
    env = build_env(root, cargo_home, sysroot, match[1])
    os.execvpe(argv[0], argv, env)


if __name__ == '__main__':
    try:
        main(sys.argv[1:])
    except (ValueError, KeyError, OSError, subprocess.CalledProcessError) as error:
        print('rust-repro: ' + str(error), file=sys.stderr)
        sys.exit(1)
