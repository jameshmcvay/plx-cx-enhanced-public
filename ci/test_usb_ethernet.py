"""Host-only network topology fixtures. Never executes ip or contacts a TV."""
import copy
import importlib.util
from pathlib import Path
import unittest
import hashlib
import json
import tarfile
import tempfile
import os
import subprocess
import sys
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('usb', Path(__file__).resolve().parents[1] / 'tools/tv-usb-ethernet-helper.py')
usb = importlib.util.module_from_spec(spec)
spec.loader.exec_module(usb)
def load_tool(name, path):
    spec = importlib.util.spec_from_file_location(name, Path(__file__).resolve().parents[1] / path)
    result = importlib.util.module_from_spec(spec); spec.loader.exec_module(result); return result
installer = load_tool('usb_installer', 'tools/usb-ethernet/install.py')
package = load_tool('usb_package', 'tools/package-usb-ethernet.py')


class FakeOps:
    def __init__(self):
        self.topology = {
            'eth0': dict(name='eth0', index=2, device='/soc/ethernet', driver='stmmac', usb=False, builtin=True, wireless=False, up=True, carrier=False),
            'eth1': dict(name='eth1', index=8, device='/soc/usb4/4-1', driver='ax88179_178a', usb=True, builtin=False, wireless=False, up=True, carrier=True),
            'wlan0': dict(name='wlan0', index=4, device='/soc/usb1/1-1', driver='wifi', usb=True, builtin=False, wireless=True, up=True, carrier=True),
        }
        self.original = copy.deepcopy(self.topology)
        self.record = None
        self.calls = []
        self.fail_at = None
        self.ready = True
        self.supported = True
        self.route_table = {'eth1': [['192.0.2.151', 'dev', 'eth1', 'scope', 'link', 'src', '192.0.2.89']]}
        self.original_routes = copy.deepcopy(self.route_table)
        self.route_failure = False

    def compatible(self): return self.supported
    def links(self): return copy.deepcopy(self.topology)
    def load(self): return copy.deepcopy(self.record)
    def save(self, value): self.record = copy.deepcopy(value)
    def clear(self): self.record = None
    def wait_ready(self, name): return self.ready
    def routes(self, name): return copy.deepcopy(self.route_table.get(name, []))
    def routes_match(self, saved, name):
        expected = [usb.route_for(r, name) for r in saved.get('routes', [])]
        return all(r in self.routes(name) for r in expected)
    def restore_routes(self, saved, name):
        if self.route_failure: raise OSError('route conflict')
        for route in saved.get('routes', []):
            value = usb.route_for(route, name)
            if value not in self.route_table.setdefault(name, []): self.route_table[name].append(value)
    def command(self, *args):
        self.calls.append(args)
        if len(self.calls) == self.fail_at:
            raise OSError('injected failure')
    def set_up(self, name, up):
        self.command('up', name, up)
        self.topology[name]['up'] = up
        if not up: self.route_table.pop(name, None)
    def rename(self, old, new):
        self.command('rename', old, new)
        assert self.record is not None, 'intent must precede any rename'
        assert new not in self.topology
        assert not self.topology[old]['up']
        self.topology[new] = self.topology.pop(old)
        self.topology[new]['name'] = new


class Tests(unittest.TestCase):
    def cdc_fixture(self):
        ops = FakeOps()
        link = ops.topology.pop('eth1')
        link.update(name='usb0', driver='cdc_ncm',
                    device='/soc/usb4/4-1/4-1:2.0',
                    hardware=dict(vendor='0b95', product='1790', revision='0200',
                                  serial='TEST-ADAPTER-1', mac='02:00:00:00:00:01'))
        ops.topology['usb0'] = link
        ops.route_table = {'usb0': [['192.0.2.151', 'dev', 'usb0', 'scope', 'link', 'src', '192.0.2.89']]}
        ops.original = copy.deepcopy(ops.topology)
        ops.original_routes = copy.deepcopy(ops.route_table)
        ops.allow_cdc_remap = True
        return ops

    def test_cdc_remap_is_opt_in_and_restores_original_name_and_routes(self):
        ops = self.cdc_fixture(); ops.allow_cdc_remap = False
        self.assertEqual(usb.operate('apply', ops)['state'], 'unsupported')
        self.assertEqual(ops.calls, [])
        ops.allow_cdc_remap = True
        self.assertEqual(usb.operate('apply', ops)['state'], 'active')
        self.assertEqual(ops.topology['eth0']['driver'], 'cdc_ncm')
        self.assertEqual(ops.record['usb']['name'], 'usb0')
        # Turning off the experimental policy must never prevent rollback.
        ops.allow_cdc_remap = False
        self.assertEqual(usb.operate('restore', ops)['state'], 'restored')
        self.assertEqual(ops.topology, ops.original)
        self.assertEqual(ops.route_table['usb0'], ops.original_routes['usb0'])

    def test_cdc_remap_refuses_unqualified_or_ambiguous_adapters(self):
        mutations = [lambda o: o.topology['usb0'].update(driver='cdc_ether'),
                     lambda o: o.topology['usb0'].update(hardware=None),
                     lambda o: o.topology['usb0']['hardware'].update(product='1791'),
                     lambda o: o.topology['usb0']['hardware'].update(revision='0100'),
                     lambda o: o.topology['usb0']['hardware'].update(serial=''),
                     lambda o: o.topology['usb0'].update(device='/soc/usb4/4-2/4-2:2.0'),
                     lambda o: o.topology['usb0'].update(device='/soc/usb4/4-1/4-1:1.0'),
                     lambda o: o.topology['usb0'].update(carrier=False),
                     lambda o: o.topology['eth0'].update(carrier=True),
                     lambda o: o.topology.update(usb1=copy.deepcopy(o.topology['usb0']))]
        for change in mutations:
            ops = self.cdc_fixture(); change(ops)
            self.assertNotEqual(usb.operate('apply', ops)['state'], 'active')
            self.assertEqual(ops.calls, [])
            self.assertIsNone(ops.record)

    def test_cdc_remap_failure_rolls_back_and_replacement_is_refused(self):
        for fail_at in range(1, 7):
            ops = self.cdc_fixture(); ops.fail_at = fail_at
            self.assertEqual(usb.operate('apply', ops)['state'], 'rolled_back', fail_at)
            self.assertEqual(ops.topology, ops.original)
            self.assertIsNone(ops.record)
        ops = self.cdc_fixture()
        self.assertEqual(usb.operate('apply', ops)['state'], 'active')
        ops.topology['eth0']['index'] += 1
        ops.calls.clear()
        self.assertEqual(usb.operate('restore', ops)['state'], 'recovery_required')
        self.assertEqual(ops.calls, [])

    def test_cdc_receipt_survives_reload_but_invalid_usb_names_are_rejected(self):
        ops = self.cdc_fixture()
        self.assertEqual(usb.operate('apply', ops)['state'], 'active')
        with tempfile.TemporaryDirectory() as directory, patch.object(usb, 'BASE', directory):
            disk = usb.Ops()
            disk.save(ops.record)
            self.assertEqual(disk.load(), ops.record)
            for key, value in [('driver', 'cdc_ether'), ('device', '/soc/usb4/4-1/4-1:1.0')]:
                bad = copy.deepcopy(ops.record); bad['usb']['identity'][key] = value
                disk.save(bad)
                with self.assertRaises(usb.Refused): disk.load()
            for name in ['wlan0', 'usb0;reboot', 'usb0\n']:
                bad = copy.deepcopy(ops.record); bad['usb']['name'] = name
                disk.save(bad)
                with self.assertRaises(usb.Refused): disk.load()

    def test_cdc_routes_accept_only_wired_interface_names(self):
        self.assertEqual(usb.custom_routes('192.0.2.1 scope link\n', 'usb0'),
                         [['192.0.2.1', 'dev', 'usb0', 'scope', 'link']])
        for name in ['wlan0', 'usb0;reboot', 'usb0\n']:
            with self.assertRaises(usb.Refused):
                usb.route_for(['192.0.2.1', 'dev', name, 'scope', 'link'], 'eth0')

    def test_cdc_opt_in_requires_root_provisioning_and_valid_start_flags(self):
        from types import SimpleNamespace
        cases = [(['--allow-cdc-remap'], dict(allow_cdc_remap=True)),
                 (['--allow-cdc-remap', '--recover-after-wake'],
                  dict(allow_cdc_remap=True, recover_after_wake=True)),
                 (['--allow-cdc-remap', '--allow-cdc-remap'], None),
                 (['--allow-cdc-remap', '--unknown'], None)]
        for flags, expected in cases:
            with patch.object(usb.sys, 'platform', 'linux2'), \
                 patch.object(usb.sys, 'argv', ['helper.py', 'serve', 'auto'] + flags), \
                 patch.object(usb.os, 'geteuid', return_value=0), \
                 patch.object(usb.os.path, 'abspath', return_value=usb.BASE + '/helper.py'), \
                 patch.object(usb.os, 'lstat', return_value=SimpleNamespace(st_uid=0, st_mode=0o100600)), \
                 patch.object(usb.os, 'open', return_value=123), \
                 patch.object(usb.os.path, 'lexists', return_value=False), \
                 patch.object(usb.os, 'fdopen'), patch.object(usb.fcntl, 'flock'), \
                 patch.object(usb, 'serve') as serve:
                if expected is None:
                    with self.assertRaises(RuntimeError): usb.main()
                    serve.assert_not_called()
                else:
                    usb.main()
                    serve.assert_called_once_with(None, **expected)
        with patch.object(usb.sys, 'platform', 'linux2'), \
             patch.object(usb.os, 'geteuid', return_value=5001), \
             patch.object(usb, 'serve') as serve:
            with self.assertRaises(RuntimeError): usb.main()
            serve.assert_not_called()
        self.assertFalse(usb.Ops().allow_cdc_remap)
        self.assertNotIn('--allow-cdc-remap',
                         (Path(__file__).resolve().parents[1] / 'tools/usb-ethernet/start.sh').read_text())

    def test_cdc_opt_in_does_not_adopt_a_changed_asix_receipt_after_wake(self):
        ops = self.recovery_fixture()
        ops.allow_cdc_remap = True
        prior = copy.deepcopy(ops.record)
        link = ops.topology.pop('eth0')
        link.update(index=12, name='usb0', driver='cdc_ncm', device='/soc/usb4/4-1/4-1:2.0')
        ops.topology['usb0'] = link
        ops.calls.clear()
        for action in ('status', 'recover', 'apply', 'restore'):
            self.assertEqual(usb.operate(action, ops)['state'], 'recovery_required')
        self.assertEqual(ops.calls, [])
        self.assertEqual(ops.record, prior)

    def test_cx_filtered_routes_retain_interface_and_ignore_kernel_multicast(self):
        # Sanitized output from this CX's `ip route show dev eth1`.
        text = 'default via 192.0.2.1\n192.0.2.0/24 proto kernel scope link src 192.0.2.89\n192.0.2.1 scope link\n192.0.2.151 scope link src 192.0.2.89\n'
        routes = usb.custom_routes(text, 'eth1')
        self.assertEqual(len(routes), 2)
        self.assertEqual(routes[1], ['192.0.2.151', 'dev', 'eth1', 'scope', 'link', 'src', '192.0.2.89'])
        self.assertEqual(usb.custom_routes('fe80::/64 proto kernel metric 256 pref medium\nff00::/8 metric 256 pref medium\n', 'eth1', 6), [])
        with self.assertRaises(usb.Refused):
            usb.custom_routes('ff00::/8 via 2001:db8::1 metric 256 pref medium', 'eth1', 6)

    def test_restore_accepts_transient_linkdown_observation_without_replaying_it(self):
        route = ['192.0.2.1', 'dev', 'eth1', 'scope', 'link']
        self.assertEqual(usb.custom_routes('192.0.2.1 scope link linkdown\n', 'eth1'), [route])
        with self.assertRaises(usb.Refused):
            usb.route_for(route + ['linkdown'], 'eth0')

    def test_existing_nas_route_survives_apply_and_restore(self):
        ops = FakeOps()
        self.assertEqual(usb.operate('apply', ops)['state'], 'active')
        self.assertEqual(ops.route_table.get('eth0'), [['192.0.2.151', 'dev', 'eth0', 'scope', 'link', 'src', '192.0.2.89']])
        self.assertEqual(usb.operate('restore', ops)['state'], 'restored')
        self.assertEqual(ops.route_table.get('eth1'), ops.original_routes['eth1'])

    def test_restore_accepts_exact_route_created_concurrently_by_network_manager(self):
        ops = usb.Ops()
        saved = dict(routes=[['192.0.2.1', 'dev', 'eth0', 'scope', 'link']])
        expected = ['192.0.2.1', 'dev', 'eth1', 'scope', 'link']
        present = []
        def add(args):
            self.assertEqual(args, ['-4', 'route', 'add'] + expected)
            present.append(expected)  # ConnMan won between our read and add.
            raise subprocess.CalledProcessError(2, args)
        with patch.object(ops, 'routes', side_effect=lambda name: list(present)), \
             patch.object(ops, 'command', side_effect=add) as command:
            ops.restore_routes(saved, 'eth1')
            self.assertEqual(command.call_count, 1)
            self.assertTrue(ops.routes_match(saved, 'eth1'))

    def test_restore_waits_boundedly_for_expected_route_after_failed_add(self):
        ops = usb.Ops()
        saved = dict(routes=[['192.0.2.1', 'dev', 'eth0', 'scope', 'link']])
        expected = ['192.0.2.1', 'dev', 'eth1', 'scope', 'link']
        reads = [0]
        def routes(name):
            reads[0] += 1
            return [expected] if reads[0] >= 4 else []
        with patch.object(ops, 'routes', side_effect=routes), \
             patch.object(ops, 'command', side_effect=subprocess.CalledProcessError(2, 'ip')) as command, \
             patch.object(usb.time, 'sleep') as sleep:
            ops.restore_routes(saved, 'eth1')
            self.assertEqual(command.call_count, 1)  # only observe after failure
            self.assertEqual(sleep.call_count, 2)

    def test_restore_rechecks_identity_after_restoring_routes(self):
        ops = FakeOps(); usb.operate('apply', ops)
        original = ops.restore_routes
        def replacing(saved, name):
            original(saved, name)
            if name == 'eth1': ops.topology[name]['index'] = 99
        ops.restore_routes = replacing
        self.assertEqual(usb.operate('restore', ops)['state'], 'recovery_required')
        self.assertIsNotNone(ops.record)

    def test_restore_does_not_accept_conflicting_route_or_hide_failed_add(self):
        for present_after in ([], [['192.0.2.1', 'dev', 'eth1', 'scope', 'link', 'metric', '50']]):
            ops = usb.Ops()
            saved = dict(routes=[['192.0.2.1', 'dev', 'eth0', 'scope', 'link']])
            present = []
            def add(args):
                present.extend(present_after)
                raise subprocess.CalledProcessError(2, args)
            with patch.object(ops, 'routes', side_effect=lambda name: list(present)), \
                 patch.object(ops, 'command', side_effect=add) as command, \
                 patch.object(usb.time, 'sleep') as sleep:
                with self.assertRaises(subprocess.CalledProcessError):
                    ops.restore_routes(saved, 'eth1')
                self.assertEqual(command.call_count, 1)
                self.assertEqual(present, present_after)
                self.assertLessEqual(sleep.call_count, 20)

    def test_missing_route_is_not_reported_as_active_and_failed_restore_keeps_journal(self):
        ops = FakeOps(); usb.operate('apply', ops)
        ops.route_table.clear()
        self.assertEqual(usb.operate('status', ops)['state'], 'recovery_required')
        ops.route_failure = True
        self.assertEqual(usb.operate('restore', ops)['state'], 'recovery_required')
        self.assertIsNotNone(ops.record)
        ops.route_failure = False
        self.assertEqual(usb.operate('restore', ops)['state'], 'restored')

    def test_python2_linux_platform_passes_provisioning_guard(self):
        from types import SimpleNamespace
        with patch.object(usb.sys, 'platform', 'linux2'), \
             patch.object(usb.sys, 'argv', ['helper.py', 'serve', '5093']), \
             patch.object(usb.os, 'geteuid', return_value=0), \
             patch.object(usb.os.path, 'abspath', return_value=usb.BASE + '/helper.py'), \
             patch.object(usb.os, 'lstat', return_value=SimpleNamespace(st_uid=0, st_mode=0o100600)), \
             patch.object(usb.os, 'open', return_value=123), \
             patch.object(usb.os.path, 'lexists', return_value=False), \
             patch.object(usb.os, 'fdopen') as fdopen, \
             patch.object(usb.fcntl, 'flock'), \
             patch.object(usb, 'serve') as serve:
            usb.main()
            serve.assert_called_once_with(5093)

    def test_route_parser_excludes_managed_routes_and_rejects_unsupported_shapes(self):
        text = 'default via 192.0.2.1 dev eth1\n192.0.2.0/24 dev eth1 proto kernel scope link src 192.0.2.89\n192.0.2.151 dev eth1 scope link src 192.0.2.89\n'
        self.assertEqual(usb.custom_routes(text, 'eth1'), [['192.0.2.151', 'dev', 'eth1', 'scope', 'link', 'src', '192.0.2.89']])
        for text in ('192.0.2.1 dev eth1 nexthop bad', '192.0.2.1 dev eth1 src 999.0.0.1', 'blackhole 192.0.2.0/24'):
            with self.assertRaises(usb.Refused): usb.custom_routes(text, 'eth1')
        with self.assertRaises(usb.Refused): usb.custom_routes('2001:db8::1 dev eth1 proto static', 'eth1', 6)

    def test_status_has_no_writes_and_never_selects_usb_wifi(self):
        ops = FakeOps()
        self.assertEqual(usb.operate('status', ops)['state'], 'ready')
        self.assertEqual(ops.calls, [])
        self.assertIsNone(ops.record)
        del ops.topology['eth1']
        self.assertEqual(usb.operate('status', ops)['state'], 'no_adapter')

    def test_apply_restore_and_repeated_requests(self):
        ops = FakeOps()
        self.assertEqual(usb.operate('apply', ops)['state'], 'active')
        self.assertEqual(ops.topology['eth0']['index'], 8)
        self.assertEqual(ops.topology['plxlan0']['index'], 2)
        count = len(ops.calls)
        self.assertEqual(usb.operate('apply', ops)['state'], 'active')
        self.assertEqual(len(ops.calls), count)
        self.assertEqual(usb.operate('restore', ops)['state'], 'restored')
        self.assertEqual(ops.topology, ops.original)
        count = len(ops.calls)
        usb.operate('restore', ops)
        self.assertEqual(len(ops.calls), count)

    def test_each_change_failure_rolls_back_original_names_and_admin_flags(self):
        for fail_at in range(1, 7):
            ops = FakeOps()
            ops.fail_at = fail_at
            self.assertEqual(usb.operate('apply', ops)['state'], 'rolled_back', fail_at)
            self.assertEqual(ops.topology, ops.original, fail_at)
            self.assertEqual(ops.route_table.get('eth1'), ops.original_routes['eth1'])
            self.assertIsNone(ops.record)
        ops = FakeOps()
        ops.ready = False
        self.assertEqual(usb.operate('apply', ops)['state'], 'rolled_back')
        self.assertEqual(ops.topology, ops.original)

    def test_conflicts_refuse_before_changes(self):
        for mutate in [lambda o: o.topology['eth0'].update(carrier=True),
                       lambda o: o.topology.update(plxlan0=copy.deepcopy(o.topology['eth0'])),
                       lambda o: o.topology['eth1'].update(driver='unknown'),
                       lambda o: o.topology.update(eth2=copy.deepcopy(o.topology['eth1'])),
                       lambda o: setattr(o, 'supported', False)]:
            ops = FakeOps(); mutate(ops)
            self.assertNotEqual(usb.operate('apply', ops)['state'], 'active')
            self.assertEqual(ops.calls, [])
            self.assertIsNone(ops.record)

    def test_interrupted_apply_is_recoverable_not_silently_reapplied(self):
        ops = FakeOps(); controller = usb.Controller(ops)
        ops.save(controller.plan())
        controller.move(ops.record['builtin'], usb.PARKED)
        self.assertEqual(controller.status()['state'], 'recovery_required')
        count = len(ops.calls)
        self.assertEqual(usb.operate('apply', ops)['state'], 'recovery_required')
        self.assertEqual(len(ops.calls), count)
        self.assertEqual(controller.restore()['state'], 'restored')
        self.assertEqual(ops.topology, ops.original)

    def test_replugged_adapter_or_foreign_name_is_not_touched(self):
        for mutation in ('replacement', 'collision'):
            ops = FakeOps(); usb.operate('apply', ops)
            if mutation == 'replacement': ops.topology['eth0']['index'] = 99
            else: ops.topology['eth1'] = dict(ops.original['eth1'], index=99)
            before = copy.deepcopy(ops.topology); count = len(ops.calls)
            self.assertEqual(usb.operate('restore', ops)['state'], 'recovery_required')
            self.assertEqual(ops.topology, before)
            self.assertEqual(len(ops.calls), count)
            self.assertIsNotNone(ops.record)

    def recovery_fixture(self):
        ops = FakeOps()
        ops.topology['eth1']['hardware'] = dict(vendor='0b95', product='1790',
            revision='0200', serial='TEST-ADAPTER-1', mac='02:00:00:00:00:01')
        self.assertEqual(usb.operate('apply', ops)['state'], 'active')
        ops.topology['eth0']['index'] = 17
        return ops

    def test_recovery_recognises_same_adapter_after_resume_without_network_changes(self):
        ops = self.recovery_fixture()
        before = copy.deepcopy(ops.topology); calls = list(ops.calls)
        record = copy.deepcopy(ops.record)
        self.assertEqual(usb.operate('status', ops)['state'], 'recovery_required')
        self.assertEqual(ops.record, record)  # status never adopts an identity
        self.assertEqual(usb.operate('recover', ops)['state'], 'active')
        self.assertEqual(ops.topology, before)
        self.assertEqual(ops.calls, calls)
        self.assertEqual(ops.record['usb']['identity']['index'], 17)
        self.assertEqual(ops.record['usb']['name'], 'eth1')
        self.assertEqual(ops.record['usb']['routes'], record['usb']['routes'])
        self.assertEqual(usb.operate('recover', ops)['state'], 'active')
        self.assertEqual(usb.operate('restore', ops)['state'], 'restored')
        self.assertEqual(ops.topology['eth1']['index'], 17)
        self.assertEqual(ops.topology['eth0']['index'], 2)
        self.assertEqual(ops.route_table['eth1'], ops.original_routes['eth1'])

    def test_recovery_refuses_changed_or_unproven_hardware(self):
        for key in ('vendor', 'product', 'revision', 'serial', 'mac'):
            ops = self.recovery_fixture()
            ops.topology['eth0']['hardware'][key] = 'changed'
            before = copy.deepcopy(ops.record); calls = list(ops.calls)
            self.assertEqual(usb.operate('recover', ops)['state'], 'recovery_required', key)
            self.assertEqual(ops.record, before)
            self.assertEqual(ops.calls, calls)
        for which in ('receipt', 'live'):
            ops = self.recovery_fixture()
            if which == 'receipt': ops.record['usb'].pop('hardware', None)
            else: ops.topology['eth0'].pop('hardware', None)
            before = copy.deepcopy(ops.record)
            self.assertEqual(usb.operate('recover', ops)['state'], 'recovery_required')
            self.assertEqual(ops.record, before)

    def test_recovery_refuses_conflicts_and_incomplete_resume(self):
        mutations = [
            lambda o: o.topology['eth0'].update(device='/soc/usb4/4-2'),
            lambda o: o.topology['eth0'].update(driver='other'),
            lambda o: o.topology['eth0'].update(carrier=False),
            lambda o: o.topology['eth0'].update(up=False),
            lambda o: o.topology['plxlan0'].update(index=99),
            lambda o: o.topology['plxlan0'].update(carrier=True),
            lambda o: o.topology.update(eth1=dict(o.topology['eth0'], name='eth1', index=22)),
            lambda o: o.topology['wlan0'].update(index=8),
            lambda o: o.record.update(phase='applying'),
            lambda o: o.route_table.clear(),
            lambda o: setattr(o, 'supported', False),
        ]
        for change in mutations:
            ops = self.recovery_fixture(); change(ops)
            before = copy.deepcopy(ops.record); calls = list(ops.calls)
            self.assertNotEqual(usb.operate('recover', ops)['state'], 'active')
            self.assertEqual(ops.record, before)
            self.assertEqual(ops.calls, calls)

    def test_recovery_rechecks_identity_before_publishing_receipt(self):
        ops = self.recovery_fixture(); original = ops.links
        reads = [0]
        def changing_links():
            reads[0] += 1
            result = original()
            if reads[0] >= 3: result['eth0']['index'] = 23
            return result
        ops.links = changing_links
        before = copy.deepcopy(ops.record)
        self.assertEqual(usb.operate('recover', ops)['state'], 'recovery_required')
        self.assertEqual(ops.record, before)

    def test_usb_hardware_requires_complete_unicast_fingerprint(self):
        good = dict(vendor='0b95', product='1790', revision='0200',
                    serial='TEST-ADAPTER-1', mac='02:00:00:00:00:01')
        self.assertEqual(usb.hardware_identity(good), good)
        for key, value in [('serial', ''), ('serial', 'bad\nserial'),
                           ('serial', 'x' * 129), ('mac', '00:00:00:00:00:00'),
                           ('mac', 'ff:ff:ff:ff:ff:ff'), ('mac', '03:00:00:00:00:01'),
                           ('vendor', 'zzzz'), ('product', None), ('revision', '1')]:
            self.assertIsNone(usb.hardware_identity(dict(good, **{key: value})))
        self.assertIsNone(usb.hardware_identity(None))
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            interface = root / '4-1:1.0'; interface.mkdir()
            for name, value in [('idVendor', '0b95'), ('idProduct', '1790'),
                                ('bcdDevice', '0200'), ('serial', 'TEST-ADAPTER-1')]:
                (root / name).write_text(value + '\n')
            self.assertEqual(usb.read_usb_hardware(str(interface), good['mac']), good)
            (root / 'serial').unlink()
            self.assertIsNone(usb.read_usb_hardware(str(interface), good['mac']))

    def test_recovery_failed_save_keeps_old_receipt(self):
        ops = self.recovery_fixture(); before = copy.deepcopy(ops.record)
        def fail_save(record): raise OSError('disk failure')
        ops.save = fail_save
        self.assertEqual(usb.operate('recover', ops)['state'], 'recovery_required')
        self.assertEqual(ops.record, before)

    def test_recovery_socket_action_is_root_only(self):
        self.assertEqual(usb.requested_action(b'recover\n', 0), 'recover')
        self.assertIsNone(usb.requested_action(b'recover\n', 5001))
        self.assertEqual(usb.requested_action(b'status\n', 5001), 'status')

    def test_automatic_recovery_reconciles_only_after_notification(self):
        ops = self.recovery_fixture(); before = copy.deepcopy(ops.record)
        calls = list(ops.calls); watch = usb.AutoRecovery(ops)
        self.assertIsNone(watch.timeout(0))
        self.assertIsNone(watch.step(10))
        self.assertEqual(ops.record, before)
        watch.notify(10)
        self.assertEqual(watch.timeout(10), 1)
        self.assertIsNone(watch.step(10.5))
        self.assertEqual(watch.step(11), 'active')
        self.assertEqual(ops.record['usb']['identity']['index'], 17)
        self.assertEqual(ops.calls, calls)
        self.assertIsNone(watch.timeout(12))

    def test_automatic_recovery_waits_for_routes_without_changing_them(self):
        ops = self.recovery_fixture(); routes = copy.deepcopy(ops.route_table)
        ops.route_table.clear(); calls = list(ops.calls)
        watch = usb.AutoRecovery(ops); watch.notify(0)
        self.assertEqual(watch.step(1), 'recovery_required')
        self.assertEqual(ops.record['usb']['identity']['index'], 8)
        ops.route_table = routes
        self.assertEqual(watch.step(2), 'active')
        self.assertEqual(ops.calls, calls)

    def test_automatic_recovery_window_is_bounded_and_notifications_do_not_extend_it(self):
        ops = self.recovery_fixture(); ops.topology['eth0']['carrier'] = False
        before = copy.deepcopy(ops.record); calls = list(ops.calls)
        watch = usb.AutoRecovery(ops); watch.notify(0)
        for now in range(1, 30):
            watch.notify(now)
            self.assertEqual(watch.step(now), 'recovery_required')
        self.assertIsNone(watch.step(30))
        self.assertIsNone(watch.timeout(30))
        self.assertEqual(ops.record, before); self.assertEqual(ops.calls, calls)
        # A genuinely later event can start a new bounded observation.
        ops.topology['eth0']['carrier'] = True
        watch.notify(40); self.assertEqual(watch.step(41), 'active')

    def test_automatic_recovery_never_applies_off_or_interrupted_or_legacy_state(self):
        for mutate in (lambda o: setattr(o, 'record', None),
                       lambda o: o.record.update(phase='applying'),
                       lambda o: o.record['usb'].pop('hardware')):
            ops = self.recovery_fixture(); mutate(ops)
            before = copy.deepcopy(ops.record); calls = list(ops.calls)
            watch = usb.AutoRecovery(ops); watch.notify(0); watch.step(1)
            self.assertEqual(ops.record, before); self.assertEqual(ops.calls, calls)
            self.assertIsNone(watch.timeout(2))

    def test_automatic_recovery_stops_when_user_restores_or_cancels_window(self):
        ops = self.recovery_fixture(); watch = usb.AutoRecovery(ops)
        watch.notify(0); ops.record = None
        watch.step(1); self.assertIsNone(watch.timeout(1))
        watch.notify(2); watch.cancel()
        self.assertIsNone(watch.timeout(3))

    def test_netlink_notification_requires_complete_kernel_frame(self):
        import struct
        def frame(kind=16, payload=b'x' * 16, pid=0, seq=0):
            size = 16 + len(payload)
            return struct.pack('=IHHII', size, kind, 0, seq, pid) + payload + b'\0' * ((-size) % 4)
        self.assertTrue(usb.network_notification(frame(), (0, 1)))
        self.assertTrue(usb.network_notification(frame(24, b'x'*12), (0, 64)))
        # Kernel rtmsg_fib copies the originating request's port/sequence into
        # multicast headers; only the socket peer establishes kernel origin.
        self.assertTrue(usb.network_notification(frame(24, b'x'*12, pid=9, seq=4), (0, 64)))
        self.assertTrue(usb.network_notification(frame(3, b'') + frame(), (0, 1)))
        for data, peer in ((frame(), (123, 1)), (frame(16, b''), (0, 1)),
                           (frame()[:-1], (0, 1)), (frame()+b'x', (0, 1)),
                           (struct.pack('=IHHII', 0, 16, 0, 0, 0), (0, 1))):
            self.assertFalse(usb.network_notification(data, peer))

    def test_connection_dispatch_preserves_root_only_recovery_and_status_purity(self):
        import struct
        class Connection:
            def __init__(self, request, uid): self.request=request; self.uid=uid; self.sent=None
            def settimeout(self, seconds): pass
            def getsockopt(self, *args): return struct.pack('3i', 42, self.uid, 5000)
            def recv(self, maximum): data=self.request; self.request=b''; return data
            def sendall(self, data): self.sent=json.loads(data)
        ops = self.recovery_fixture(); before=copy.deepcopy(ops.record)
        with patch.object(usb, 'authorised', return_value=True):
            denied=Connection(b'recover\n', 5001)
            self.assertIsNone(usb.handle_connection(denied, 5001, ops))
            self.assertEqual(denied.sent['state'], 'refused')
            self.assertEqual(ops.record,before)
            status=Connection(b'status\n', 5001)
            self.assertEqual(usb.handle_connection(status, 5001, ops),'status')
            self.assertEqual(ops.record,before)
            root=Connection(b'recover\n', 0)
            self.assertEqual(usb.handle_connection(root, 5001, ops),'recover')
            self.assertEqual(root.sent['state'],'active')

    def test_automatic_recovery_refuses_another_adapter_and_does_not_repair_names(self):
        for change in (lambda o:o.topology['eth0']['hardware'].update(serial='REPLACEMENT'),
                       lambda o:o.topology['eth0'].update(name='eth2')):
            ops=self.recovery_fixture();change(ops)
            before=copy.deepcopy(ops.record);calls=list(ops.calls)
            watch=usb.AutoRecovery(ops);watch.notify(0)
            self.assertEqual(watch.step(1),'recovery_required')
            self.assertEqual(ops.record,before);self.assertEqual(ops.calls,calls)

    def test_unknown_actions_and_wrong_callers_have_no_authority(self):
        ops = FakeOps()
        self.assertEqual(usb.operate('apply; reboot', ops)['state'], 'refused')
        self.assertEqual(ops.calls, [])
        with patch.object(usb.os, 'readlink', return_value='/usr/bin/other'):
            self.assertFalse(usb.authorised(42, 5001, 5001))
        self.assertFalse(usb.authorised(42, 5002, 5001))
        with patch.object(usb.os, 'readlink', return_value='/media/developer/apps/usr/palm/applications/' + usb.APP + '/plxnative'):
            self.assertTrue(usb.authorised(42, 5001, 5001))
            self.assertTrue(usb.authorised(42, 5093, None))
            self.assertFalse(usb.authorised(42, 1000, None))
        with patch.object(usb.os, 'readlink', return_value='/usr/bin/other'):
            self.assertFalse(usb.authorised(42, 5093, None))


class PackagingTests(unittest.TestCase):
    def test_python2_installer_lock_is_not_inherited_by_daemon(self):
        with tempfile.NamedTemporaryFile() as lock:
            fd = os.open(lock.name, os.O_RDWR)
            os.set_inheritable(fd, True)  # Python 2's default.
            real_open = os.open
            def launch():
                # An exec child must not retain the installer's locked descriptor.
                subprocess.check_call([sys.executable, '-c', 'import os; os.fstat(%d)' % fd], close_fds=False,
                                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                with patch.object(installer.sys, 'platform', 'linux2'), patch.object(installer.sys, 'argv', ['install.py', 'start']), \
                     patch.object(installer.os, 'geteuid', return_value=0), \
                     patch.object(installer.os, 'open', side_effect=lambda path,*args: fd if path == '/tmp/plx-usb-install.lock' else real_open(path,*args)), \
                     patch.object(installer, 'verify_package'), patch.object(installer, 'start', side_effect=launch):
                    with self.assertRaises(subprocess.CalledProcessError): installer.main()
            finally: os.close(fd)

    def test_hook_only_extends_the_reviewed_two_success_paths(self):
        original = b'#!/bin/sh\nif true; then\n    touch /tmp/webosbrew_startup\n    exit 0\nfi\ntouch /tmp/webosbrew_startup\n'
        with patch.object(installer, 'REVIEWED', hashlib.sha256(original).hexdigest()):
            result = installer.extend(original)
            self.assertEqual(result.decode().count(installer.HOOK), 2)
            self.assertEqual(b'\n'.join(line for line in result.split(b'\n') if installer.HOOK.encode() not in line), original)
            with self.assertRaises(RuntimeError): installer.extend(original+b'# later edit\n')

    def test_bundle_is_deterministic_complete_and_contains_no_private_files(self):
        with tempfile.TemporaryDirectory() as temp:
            a, b = Path(temp)/'a.tgz', Path(temp)/'b.tgz'
            package.build(a); package.build(b)
            self.assertEqual(a.read_bytes(), b.read_bytes())
            with tarfile.open(a) as archive:
                self.assertEqual(set(archive.getnames()), {'plx-usb-ethernet/'+n for n in installer.FILES+('manifest.sha256',)})
                manifest=archive.extractfile('plx-usb-ethernet/manifest.sha256').read().decode()
                for line in manifest.splitlines():
                    checksum,name=line.split('  ',1)
                    self.assertEqual(checksum,hashlib.sha256(archive.extractfile('plx-usb-ethernet/'+name).read()).hexdigest())

    def test_uninstall_refuses_later_startup_edits_before_stopping_anything(self):
        with tempfile.TemporaryDirectory() as temp:
            dest=Path(temp)/'installed';dest.mkdir();startup=Path(temp)/'startup.sh';startup.write_bytes(b'new user edit')
            (dest/'receipt.json').write_text(json.dumps(dict(installed_sha='installed',original_sha='old')))
            with patch.object(installer,'DEST',str(dest)),patch.object(installer,'STARTUP',str(startup)),patch.object(installer,'safe'),patch.object(installer,'stop') as stop:
                with self.assertRaises(RuntimeError):installer.uninstall()
                stop.assert_not_called();self.assertEqual(startup.read_bytes(),b'new user edit')

    def test_uninstall_restores_exact_backup_then_removes_only_its_directory(self):
        with tempfile.TemporaryDirectory() as temp:
            dest=Path(temp)/'installed';dest.mkdir();startup=Path(temp)/'startup.sh';startup.write_bytes(b'installed')
            backup=b'original SSH startup\n';(dest/'startup.before').write_bytes(backup)
            (dest/'receipt.json').write_text(json.dumps(dict(installed_sha=installer.digest(b'installed'),original_sha=installer.digest(backup),startup_mode=0o700)))
            with patch.object(installer,'DEST',str(dest)),patch.object(installer,'STARTUP',str(startup)),patch.object(installer,'safe'),patch.object(installer,'stop') as stop:
                installer.uninstall();stop.assert_called_once();self.assertEqual(startup.read_bytes(),backup);self.assertFalse(dest.exists())

if __name__ == '__main__': unittest.main()
