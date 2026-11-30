#!/usr/bin/env python3
"""Regression coverage for checkout/archive ARM build identity and source paths."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


class ReproTests(unittest.TestCase):
    def setUp(self):
        spec = importlib.util.spec_from_file_location('rust_repro', ROOT / 'ci/rust_repro.py')
        self.repro = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.repro)
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.crate = self.root / 'rust-modules'
        self.crate.mkdir()
        (self.crate / 'Cargo.lock').write_text('version=4\n[[package]]\nname="example"\nversion="1.2.3"\nsource="registry+https://github.com/rust-lang/crates.io-index"\n')
        self.cargo = self.root / 'cargo'
        self.sysroot = self.root / 'compiler'
        self.revision = 'a' * 40

    def package(self, parent, directory):
        p = parent / directory
        p.mkdir(parents=True)
        (p / 'Cargo.toml').write_text('[package]\nname="example"\nversion="1.2.3"\n')
        return p

    def maps(self):
        return self.repro.path_maps(self.root, self.cargo, self.sysroot, self.revision)

    def mapped(self, path):
        value = str(path)
        for source, target in reversed(self.maps()):
            if value == source or value.startswith(source + '/'):
                return target + value[len(source):]
        return value

    def test_registry_and_vendor_have_identical_versioned_identity(self):
        registry = self.package(self.cargo / 'registry/src/registry-id', 'example-1.2.3')
        vendor = self.package(self.crate / 'cargo-vendor', 'example')
        self.assertEqual(self.mapped(registry / 'src/lib.rs'), '/cargo/example-1.2.3/src/lib.rs')
        self.assertEqual(self.mapped(vendor / 'src/lib.rs'), self.mapped(registry / 'src/lib.rs'))

    def test_standard_library_paths_match_with_or_without_rust_src(self):
        source = self.sysroot / 'lib/rustlib/src/rust/library/alloc/src/lib.rs'
        self.assertEqual(self.mapped(source), '/rustc/' + self.revision + '/library/alloc/src/lib.rs')
        self.assertEqual(self.mapped('/rustc/' + self.revision + '/library/alloc/src/lib.rs'), self.mapped(source))

    def test_project_paths_do_not_depend_on_checkout_directory(self):
        self.assertEqual(self.mapped(self.crate / 'src/lib.rs'), '/plxnative/rust-modules/src/lib.rs')

    def test_manifest_identity_is_full_validated_commit(self):
        manifest = self.root / 'SOURCE-MANIFEST.json'
        self.assertIsNone(self.repro.archive_commit(self.root))
        manifest.write_text(json.dumps({'git_commit': self.revision}))
        self.assertEqual(self.repro.archive_commit(self.root), self.revision)
        for bad in ['unknown', 'abc1234', 'a' * 40 + '\nINJECT=1']:
            manifest.write_text(json.dumps({'git_commit': bad}))
            with self.assertRaises(ValueError):
                self.repro.archive_commit(self.root)

    def test_existing_flags_preserved_in_encoded_form(self):
        with patch.dict(os.environ, {'RUSTFLAGS': '-C target-cpu=cortex-a9', 'CARGO_ENCODED_RUSTFLAGS': ''}, clear=True):
            env = self.repro.build_env(self.root, self.cargo, self.sysroot, self.revision)
        flags = env['CARGO_ENCODED_RUSTFLAGS'].split('\x1f')
        self.assertEqual(flags[:2], ['-C', 'target-cpu=cortex-a9'])
        self.assertIn('--remap-path-prefix=' + str(self.root) + '=/plxnative', flags)
        self.assertNotIn('PLX_SOURCE_COMMIT', env)

    def test_make_routes_both_arm_builds_through_shared_launcher(self):
        text = (ROOT / 'Makefile').read_text()
        self.assertEqual(text.count('python3 ../ci/rust_repro.py cargo +$(RUST_TOOLCHAIN) rustc'), 2)


class BuildIdentityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from rust_toolchain import pinned
        cls.temp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.temp.name)
        cls.binary = cls.root / 'build-script'
        env = dict(os.environ, CARGO_MANIFEST_DIR=str(cls.root / 'rust-modules'), CARGO_INCREMENTAL='0')
        rustc = str(Path.home() / '.cargo/bin/rustc')
        subprocess.run([rustc, '+' + pinned(), '--edition=2021', str(ROOT / 'rust-modules/build.rs'),
                        '-o', str(cls.binary)], env=env, check=True, capture_output=True)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def run_script(self, commit=None):
        env = {k: v for k, v in os.environ.items() if not k.startswith(('PLX_', 'GIT_'))}
        env.update(CARGO_PKG_VERSION='0.10.0', CARGO_CFG_TARGET_ARCH='arm', PLX_RELEASE='1')
        if commit is not None:
            env['PLX_SOURCE_COMMIT'] = commit
        return subprocess.run([str(self.binary)], cwd=self.root, env=env, text=True, capture_output=True)

    def test_archive_build_uses_supplied_commit(self):
        result = self.run_script('0123456789abcdef0123456789abcdef01234567')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('cargo:rustc-env=PLX_BUILD_SHA=0123456', result.stdout)
        self.assertIn('cargo:rerun-if-env-changed=PLX_SOURCE_COMMIT', result.stdout)

    def test_invalid_archive_identity_fails_closed(self):
        self.assertNotEqual(self.run_script('not-a-commit').returncode, 0)

    def test_unidentified_source_still_builds(self):
        result = self.run_script()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('cargo:rustc-env=PLX_BUILD_SHA=unknown', result.stdout)


if __name__ == '__main__':
    unittest.main()
