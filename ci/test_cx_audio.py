"""Fault injection for the complete CX audio operation; never runs device code."""
import unittest
import subprocess
import sys
import json
import tempfile
from pathlib import Path
from unittest.mock import patch, mock_open
import cx_audio


class FakeOps:
    def __init__(self, host='INACTIVE', views=False, fail=None):
        self.host, self.views, self.fail = host, views, fail
        self.calls = []

    def step(self, name):
        self.calls.append(name)
        if self.fail == name:
            raise RuntimeError('injected ' + name)

    def inspect(self):
        self.step('inspect')
        return self.host, self.views

    def preflight(self): self.step('preflight')
    def close_client(self): self.step('close')
    def check_idle(self): self.step('idle')
    def activate_host(self):
        self.step('activate_host')
        self.host = 'ACTIVE'
    def apply_views(self):
        self.step('apply_views')
        self.views = True
    def publish_ready(self): self.step('publish')
    def launch_client(self): self.step('launch')
    def verify_views(self): self.step('verify_views')
    def finish_preparation(self): self.step('finish_preparation')


class CompleteAudio(unittest.TestCase):
    def test_quiet_activation_prepares_and_closes_without_foreground_recovery(self):
        ops = FakeOps()
        self.assertEqual(cx_audio.run('activateQuietly', ops)['state'], 'ACTIVE')
        self.assertEqual(ops.calls[-3:], ['launch', 'verify_views', 'finish_preparation'])

    def test_quiet_failure_cleans_up_without_relaunching(self):
        ops = FakeOps(fail='apply_views')
        reply = cx_audio.run('activateQuietly', ops)
        self.assertEqual(reply['code'], 'REPAIR_REQUIRED')
        self.assertNotIn('launch', ops.calls)
        self.assertEqual(ops.calls[-1], 'finish_preparation')

    def test_quiet_preflight_failure_also_cleans_up(self):
        ops = FakeOps(fail='preflight')
        reply = cx_audio.run('activateQuietly', ops)
        self.assertEqual(reply['code'], 'PREFLIGHT_FAILED')
        self.assertEqual(ops.calls, ['inspect', 'preflight', 'finish_preparation'])

    def test_host_activation_alone_is_not_ready(self):
        ops = FakeOps('ACTIVE', False)
        reply = cx_audio.run('status', ops)
        self.assertEqual(reply['state'], 'REPAIR_REQUIRED')
        self.assertEqual(ops.calls, ['inspect'])

    def test_fresh_activation_orders_idle_host_views_readiness_and_relaunch(self):
        ops = FakeOps()
        self.assertEqual(cx_audio.run('activate', ops)['state'], 'ACTIVE')
        self.assertEqual(ops.calls, ['inspect', 'preflight', 'close', 'idle', 'activate_host',
                                    'apply_views', 'verify_views', 'publish', 'launch', 'verify_views'])

    def test_repair_does_not_repeat_dsp_activation(self):
        ops = FakeOps('ACTIVE', False)
        self.assertEqual(cx_audio.run('activate', ops)['state'], 'ACTIVE')
        self.assertNotIn('activate_host', ops.calls)

    def test_duplicate_activation_only_checks_state(self):
        ops = FakeOps('ACTIVE', True)
        self.assertEqual(cx_audio.run('activate', ops)['state'], 'ACTIVE')
        self.assertEqual(ops.calls, ['inspect'])

    def test_preflight_refusal_never_closes_app_or_latches_unknown(self):
        ops = FakeOps(fail='preflight')
        result = cx_audio.run('activate', ops)
        self.assertEqual(result['code'], 'PREFLIGHT_FAILED')
        self.assertFalse(result['outcomeUnknown'])
        self.assertEqual(ops.calls, ['inspect', 'preflight'])

    def test_failure_at_dsp_boundary_requires_restart_without_retry(self):
        ops = FakeOps(fail='activate_host')
        result = cx_audio.run('activate', ops)
        self.assertEqual(result['code'], 'RESTART_REQUIRED')
        self.assertTrue(result['outcomeUnknown'])
        self.assertEqual(ops.calls.count('activate_host'), 1)
        self.assertNotIn('apply_views', ops.calls)

    def test_view_failure_is_repairable_without_repeating_activation(self):
        ops = FakeOps(fail='apply_views')
        result = cx_audio.run('activate', ops)
        self.assertEqual(result['code'], 'REPAIR_REQUIRED')
        self.assertFalse(result['outcomeUnknown'])
        self.assertNotIn('publish', ops.calls)

    def test_failed_relaunch_does_not_claim_complete_success(self):
        result = cx_audio.run('activate', FakeOps(fail='launch'))
        self.assertEqual(result['code'], 'APP_REOPEN_REQUIRED')

    def test_recreated_jail_is_checked_after_launch(self):
        class Recreated(FakeOps):
            def launch_client(self):
                super().launch_client()
                self.fail = 'verify_views'
        self.assertEqual(cx_audio.run('activate', Recreated())['code'], 'REPAIR_REQUIRED')

    def test_unknown_host_state_cannot_cross_activation_boundary(self):
        ops = FakeOps('REBOOT_REQUIRED')
        result = cx_audio.run('activate', ops)
        self.assertEqual(result['code'], 'RESTART_REQUIRED')
        self.assertNotIn('activate_host', ops.calls)


class RegistryPreparation(unittest.TestCase):
    def test_fresh_jail_gets_registry_without_overwriting_existing_state(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            source = root / 'host-registry'
            source.write_bytes(b'original registry')
            jail = root / 'jail'
            target = Path(str(jail) + str(source))
            target.parent.mkdir(parents=True)
            with patch.object(cx_audio, 'JAIL', str(jail)), patch.object(cx_audio, 'REG', str(source)):
                cx_audio.prepare_registry_target()
                self.assertEqual(target.read_bytes(), b'original registry')
                self.assertEqual(target.stat().st_mode & 0o777, 0o644)
                target.write_bytes(b'existing app registry')
                cx_audio.prepare_registry_target()
                self.assertEqual(target.read_bytes(), b'existing app registry')

    def test_registry_target_refuses_symlink_instead_of_following_it(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            source = root / 'host-registry'
            source.write_bytes(b'original registry')
            jail = root / 'jail'
            target = Path(str(jail) + str(source))
            target.parent.mkdir(parents=True)
            target.symlink_to(source)
            with patch.object(cx_audio, 'JAIL', str(jail)), patch.object(cx_audio, 'REG', str(source)):
                with self.assertRaises(cx_audio.Refusal):
                    cx_audio.prepare_registry_target()
            self.assertEqual(source.read_bytes(), b'original registry')


class ViewRollback(unittest.TestCase):
    def test_real_cx_v2_native_envelope_is_preparation(self):
        raw = b'/app/plxnative\0{"parameters":{"plxAudioPreparationV1":true},"interfaceVersion":2}\0'
        with patch('builtins.open', mock_open(read_data=raw)):
            self.assertTrue(cx_audio.preparation_process(123))

    def test_quiet_launch_requires_the_actual_process_to_use_preparation_mode(self):
        ops = cx_audio.DeviceOps.__new__(cx_audio.DeviceOps)
        ops.quiet, ops.preparation_pids = True, set()
        with patch.object(ops, 'app_pids', return_value=[1]), patch.object(ops, 'luna'), \
                patch.object(ops, 'wait_client'), patch.object(cx_audio, 'preparation_process', return_value=False):
            with self.assertRaises(cx_audio.Refusal): ops.launch_client()
        self.assertEqual(ops.preparation_pids, set())

    def test_preparation_protocol_marker_must_be_present_in_client(self):
        with tempfile.TemporaryDirectory() as directory:
            client = Path(directory) / 'client'
            client.write_bytes(b'old executable')
            self.assertFalse(cx_audio.client_supports_preparation(str(client)))
            client.write_bytes(b'x' * 65530 + cx_audio.PREPARATION_PROTOCOL + b'end')
            self.assertTrue(cx_audio.client_supports_preparation(str(client)))

    def test_quiet_luna_launch_uses_fixed_preparation_and_preload(self):
        popen = subprocess.Popen
        def caller(command, **kwargs):
            self.assertEqual(json.loads(command[-1]), dict(id=cx_audio.APP_ID,
                params={'plxAudioPreparationV1': True}, preload='full', noSplash=True, spinner=False))
            return popen([sys.executable, '-c', 'print(\'{"returnValue":true}\')'], **kwargs)
        ops = cx_audio.DeviceOps.__new__(cx_audio.DeviceOps)
        ops.quiet = True
        with patch.object(subprocess, 'Popen', side_effect=caller):
            ops.luna('launch')

    def test_quiet_cleanup_never_closes_a_user_launch(self):
        ops = cx_audio.DeviceOps.__new__(cx_audio.DeviceOps)
        ops.quiet, ops.preparation_pids = True, {1}
        with patch.object(ops, 'app_pids', return_value=[2]), patch.object(ops, 'luna') as call:
            with self.assertRaises(cx_audio.Refusal): ops.finish_preparation()
            call.assert_not_called()

    def test_application_call_without_optional_pty_module(self):
        popen=subprocess.Popen
        def caller(command, **kwargs):
            self.assertEqual(command[-2], 'luna://com.webos.applicationManager/launch')
            return popen([sys.executable, '-c', 'print(\'{"returnValue":true}\')'], **kwargs)
        with patch.dict(sys.modules, {'pty': None}), patch.object(subprocess,'Popen',side_effect=caller):
            cx_audio.DeviceOps.__new__(cx_audio.DeviceOps).luna('launch')

    def test_failed_third_mount_restores_only_owned_mounts_in_reverse_order(self):
        calls = []
        def mount(source, target):
            calls.append(('mount', target))
            if target == 'registry':
                raise OSError('injected mount failure')
        with self.assertRaises(OSError):
            cx_audio.bind_transaction([('a', 'library'), ('b', 'plugins'), ('c', 'registry')],
                mount, lambda target: calls.append(('unmount', target)), lambda source, target: None)
        self.assertEqual(calls, [('mount', 'library'), ('mount', 'plugins'), ('mount', 'registry'),
                                 ('unmount', 'plugins'), ('unmount', 'library')])

    def test_changed_mount_ownership_stops_rollback(self):
        unmounted = []
        def verify(source, target):
            raise cx_audio.Refusal('RESTART_REQUIRED')
        with self.assertRaises(cx_audio.Refusal):
            cx_audio.bind_transaction([('a', 'library')], lambda source, target: None,
                                      unmounted.append, verify)
        self.assertEqual(unmounted, [], 'never unmount a target whose identity no longer matches')


class PreparationBootShimTests(unittest.TestCase):
    def test_preparation_never_opens_logs_or_starts_the_application(self):
        root = Path(__file__).resolve().parent.parent
        with tempfile.TemporaryDirectory() as directory:
            executable = Path(directory) / 'preparation'
            subprocess.run(['cc', '-std=gnu11',
                            str(root / 'ci/audio-preparation-test.c'), '-o', str(executable)],
                           check=True, capture_output=True, text=True)
            result = subprocess.run([str(executable)], capture_output=True, text=True, timeout=5)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout, 'PLX_AUDIO_PREPARATION_V1\n')


if __name__ == '__main__':
    unittest.main()
