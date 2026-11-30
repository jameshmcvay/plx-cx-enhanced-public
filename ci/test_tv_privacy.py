"""Host regression checks for the boot-only root helper's safety boundaries."""
import importlib.util
from pathlib import Path
import stat
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('privacy', Path(__file__).resolve().parents[1] / 'tools/tv-privacy-helper.py')
privacy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(privacy)


class FakeOps:
    def __init__(self):
        self.files = {s[1]: s[2] for s in privacy.SERVICES}
        self.mounts = set()
        self.running = set(self.files)
        self.fail = None

    def digest(self, path):
        return privacy.BLOCK_HASH if path in self.mounts else self.files[path]

    def mounted(self, path):
        return path in self.mounts

    def pids(self, path):
        return [100] if path in self.running else []

    def mount(self, path):
        self.mounts.add(path)

    def unmount(self, path):
        self.mounts.remove(path)

    def stop(self, path):
        if path == self.fail:
            raise RuntimeError('injected stop failure')
        self.running.discard(path)

    def restart(self, service):
        self.running.add(service[1])


class PrivacyTests(unittest.TestCase):
    def test_repeated_apply_and_restore_preserve_originals(self):
        ops = FakeOps()
        control = privacy.Controller(ops)
        originals = ops.files.copy()
        for _ in range(2):
            self.assertEqual(control.apply()['state'], 'blocked')
        self.assertFalse(ops.running)
        for _ in range(2):
            self.assertEqual(control.restore()['state'], 'restored')
        self.assertFalse(ops.mounts)
        self.assertEqual(ops.files, originals)
        self.assertEqual(ops.running, set(originals))

    def test_second_service_failure_restores_first(self):
        ops = FakeOps()
        ops.fail = privacy.SERVICES[1][1]
        with self.assertRaises(RuntimeError):
            privacy.Controller(ops).apply()
        self.assertFalse(ops.mounts)
        self.assertEqual(ops.running, set(ops.files))

    def test_firmware_mismatch_changes_neither_service(self):
        ops = FakeOps()
        ops.files[privacy.SERVICES[1][1]] = 'new-firmware'
        with self.assertRaises(RuntimeError):
            privacy.Controller(ops).apply()
        self.assertFalse(ops.mounts)
        self.assertEqual(ops.running, set(ops.files))

    def test_foreign_overlay_is_not_removed(self):
        ops = FakeOps()
        path = privacy.SERVICES[0][1]
        ops.mounts.add(path)
        ops.digest = lambda p: 'foreign' if p == path else ops.files[p]
        with self.assertRaises(RuntimeError):
            privacy.Controller(ops).restore()
        self.assertIn(path, ops.mounts)

    def test_peer_needs_uid_and_exact_executable(self):
        with patch.object(privacy.os, 'readlink', return_value=privacy.EXE):
            self.assertTrue(privacy.authorised(123, 5093, 5093))
            self.assertFalse(privacy.authorised(123, 5094, 5093))
        with patch.object(privacy.os, 'readlink', return_value='/bin/sh'):
            self.assertFalse(privacy.authorised(123, 5093, 5093))

    def test_unknown_commands_are_refused_before_io(self):
        self.assertFalse(privacy.operate('apply; reboot')['returnValue'])


class TransactionTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.base = directory.name
        self.ops = FakeOps()
        for mocked in (patch.object(privacy, 'BASE', self.base),
                       patch.object(privacy, 'Ops', return_value=self.ops)):
            mocked.start()
            self.addCleanup(mocked.stop)
        process = patch.object(privacy.subprocess, 'Popen')
        self.spawn = process.start()
        self.addCleanup(process.stop)

    def watchdog(self, token):
        # Execute the actual watchdog entry point, without its real minute-long delay.
        with patch.object(privacy, '__file__', self.base + '/helper.py'), \
                patch.object(privacy.sys, 'argv', ['helper.py', 'watchdog', token]), \
                patch.object(privacy.os, 'geteuid', return_value=0), \
                patch.object(privacy.os, 'lstat', return_value=SimpleNamespace(st_mode=stat.S_IFDIR | 0o700, st_uid=0)), \
                patch.object(privacy.time, 'sleep'):
            privacy.main()

    def test_failed_apply_watchdog_cannot_restore_a_later_success(self):
        self.ops.fail = privacy.SERVICES[1][1]
        self.assertFalse(privacy.operate('apply')['returnValue'])
        old_token = self.spawn.call_args.args[0][-1]
        self.ops.fail = None
        self.assertEqual(privacy.operate('apply')['state'], 'blocked')
        self.watchdog(old_token)
        self.assertEqual(privacy.Controller(self.ops).status()['state'], 'blocked')

    def interrupted_apply(self):
        with patch.object(self.ops, 'stop', side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                privacy.operate('apply')
        self.assertTrue(self.ops.mounts)
        return self.spawn.call_args.args[0][-1]

    def test_interrupted_apply_still_recovers(self):
        token = self.interrupted_apply()
        self.watchdog(token)
        self.assertFalse(self.ops.mounts)
        self.assertEqual(self.ops.running, set(self.ops.files))
        self.assertFalse(Path(self.base, 'active-transaction').exists())

    def test_old_watchdog_does_not_steal_a_new_interrupted_transaction(self):
        old_token = self.interrupted_apply()
        new_token = self.interrupted_apply()
        self.assertNotEqual(old_token, new_token)
        mounts = self.ops.mounts.copy()
        self.watchdog(old_token)
        self.assertEqual(self.ops.mounts, mounts)
        self.assertEqual(Path(self.base, 'active-transaction').read_text(), new_token)
        self.watchdog(new_token)
        self.assertFalse(self.ops.mounts)

    def test_verified_apply_and_manual_restore_disarm_watchdogs(self):
        self.assertEqual(privacy.operate('apply')['state'], 'blocked')
        token = self.spawn.call_args.args[0][-1]
        self.assertFalse(Path(self.base, 'active-transaction').exists())
        self.watchdog(token)
        self.assertEqual(privacy.Controller(self.ops).status()['state'], 'blocked')
        token = self.interrupted_apply()
        self.assertEqual(privacy.operate('restore')['state'], 'restored')
        # A later intentional service stop is not this completed transaction's business.
        self.ops.running.clear()
        self.watchdog(token)
        self.assertFalse(self.ops.running)

    def test_watchdog_spawn_failure_never_touches_services(self):
        self.spawn.side_effect = OSError('injected spawn failure')
        self.assertFalse(privacy.operate('apply')['returnValue'])
        self.assertFalse(self.ops.mounts)
        self.assertEqual(self.ops.running, set(self.ops.files))
        self.assertFalse(Path(self.base, 'active-transaction').exists())

    def test_spawn_failure_keeps_an_older_interrupted_apply_guarded(self):
        token = self.interrupted_apply()
        self.spawn.side_effect = OSError('injected spawn failure')
        self.assertFalse(privacy.operate('apply')['returnValue'])
        self.watchdog(token)
        self.assertFalse(self.ops.mounts)
        self.assertEqual(self.ops.running, set(self.ops.files))


if __name__ == '__main__':
    unittest.main()
