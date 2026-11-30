"""Companion transactions against disposable paths; no TV or startup access."""
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from types import SimpleNamespace
import sys

BASE=Path(__file__).resolve().parents[1]/'tools/tv-enhancements'
sys.path.insert(0,str(BASE))
spec=importlib.util.spec_from_file_location('enhancements_install',BASE/'install.py')
i=importlib.util.module_from_spec(spec);spec.loader.exec_module(i)
REAL_START=i.start


class NativeRoleTests(unittest.TestCase):
    def setUp(self):
        import native_roles
        self.roles=native_roles
        temporary=tempfile.TemporaryDirectory();self.addCleanup(temporary.cleanup)
        self.root=Path(temporary.name);self.saved=self.root/'saved';self.saved.mkdir()
        self.paths={key:str(self.root/key) for key in ('private','public','client')}
        self.original={}
        for key,path in self.paths.items():
            value=({native_roles.APP:['public','existing.group']} if key=='client' else
                {'role':{'exeName':native_roles.EXE,'type':'regular','allowedNames':['',native_roles.APP]},
                 'permissions':[{'service':native_roles.APP,'outbound':['*'],'inbound':[]}]})
            data=(json.dumps(value,indent=4)+'\n').encode()
            Path(path).write_bytes(data);Path(path).chmod(0o644);self.original[key]=data
        self.reloads=[]
        for replacement in (patch.object(native_roles,'PATHS',self.paths),patch.object(i,'OWNER',os.getuid())):
            replacement.start();self.addCleanup(replacement.stop)
        self.policy=native_roles.Policy(str(self.saved),i.read,i.atomic,i.safe,lambda:self.reloads.append('reload'))

    def test_narrow_regular_identity_and_exact_rollback(self):
        self.policy.prepare();self.policy.apply()
        for key,path in self.paths.items():
            value=json.loads(Path(path).read_bytes())
            if key=='client':
                self.assertEqual(value[self.roles.CLIENT],['public',self.roles.GROUP])
                self.assertEqual(value[self.roles.APP],['public','existing.group'])
            else:
                self.assertEqual(value['role']['type'],'regular')
                self.assertIn(self.roles.CLIENT,value['role']['allowedNames'])
                self.assertEqual(value['permissions'][-1],{'service':self.roles.CLIENT,
                    'outbound':[self.roles.SERVICE,'com.webos.applicationManager'],'inbound':[]})
        self.policy.apply();self.policy.restore()
        for key,path in self.paths.items():self.assertEqual(Path(path).read_bytes(),self.original[key])
        self.assertEqual(len(self.reloads),3)

    def test_later_edit_refuses_before_any_write_or_reload(self):
        self.policy.prepare();self.policy.apply();self.reloads.clear()
        path=Path(self.paths['client']);path.write_bytes(path.read_bytes()+b'\n')
        before={key:Path(p).read_bytes() for key,p in self.paths.items()}
        for action in (self.policy.apply,self.policy.restore):
            with self.assertRaises(ValueError):action()
            self.assertEqual({key:Path(p).read_bytes() for key,p in self.paths.items()},before)
        self.assertFalse(self.reloads)

    def test_interrupted_apply_and_reload_can_be_recovered(self):
        self.policy.prepare()
        writes=[]
        def interrupted(path,data,mode=0o600):
            writes.append(path)
            if len(writes)==2:raise OSError('interrupted write')
            i.atomic(path,data,mode)
        policy=self.roles.Policy(str(self.saved),i.read,interrupted,i.safe,lambda:self.reloads.append('reload'))
        with self.assertRaises(OSError):policy.apply()
        self.assertFalse(self.reloads)
        self.policy.apply()
        failing=self.roles.Policy(str(self.saved),i.read,i.atomic,i.safe,lambda:(_ for _ in ()).throw(OSError('reload failed')))
        with self.assertRaises(OSError):failing.restore()
        self.policy.restore()
        for key,path in self.paths.items():self.assertEqual(Path(path).read_bytes(),self.original[key])

    def test_foreign_executable_privileged_role_or_existing_alias_is_not_adopted(self):
        for field,value in [('exeName','/tmp/other'),('type','privileged'),('allowedNames',[self.roles.CLIENT])]:
            original=json.loads(self.original['private']);original['role'][field]=value
            Path(self.paths['private']).write_text(json.dumps(original))
            with self.assertRaises(ValueError):self.policy.prepare()
            self.assertFalse((self.saved/'native-roles.json').exists())
        Path(self.paths['private']).write_bytes(self.original['private'])
        Path(self.paths['client']).write_text('{"'+self.roles.APP+'":[],"'+self.roles.APP+'":[]}')
        with self.assertRaises(ValueError):self.policy.prepare()
        self.assertFalse((self.saved/'native-roles.json').exists())

    def test_symlink_is_refused_and_backups_are_not_replaced(self):
        self.policy.prepare();journal=(self.saved/'native-roles.json').read_bytes()
        with self.assertRaises(ValueError):self.policy.prepare()
        self.assertEqual((self.saved/'native-roles.json').read_bytes(),journal)
        path=Path(self.paths['private']);path.unlink();path.symlink_to(self.paths['public'])
        with self.assertRaises((ValueError,OSError)):self.policy.apply()
        self.assertFalse(self.reloads)

    def test_reload_requires_bounded_successful_firmware_scan(self):
        good=b'telling hub to reload setting and rescan all directories\r\nPLX_ROLE_RELOAD:0\r\n'
        with patch.object(i.subprocess,'check_output',return_value=good) as call:
            i.reload_native_roles()
            self.assertEqual(call.call_args.args[0][:4],['/usr/bin/timeout','-t','20','/usr/bin/script'])
        for output in (b'PLX_ROLE_RELOAD:0\n',good.replace(b'RELOAD:0',b'RELOAD:1')):
            with patch.object(i.subprocess,'check_output',return_value=output):
                with self.assertRaises(ValueError):i.reload_native_roles()


class InstallerTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        self.root=Path(temp.name);self.dest=self.root/'installed';self.runtime=self.root/'runtime'
        self.startup=self.root/'startup.sh';self.source=self.root/'source';self.source.mkdir()
        self.roles=self.root/'roles';self.roles.mkdir()
        role_paths={key:str(self.roles/key) for key in ('private','public','client')}
        for key,path in role_paths.items():
            value=({i.native_roles.APP:['public']} if key=='client' else
                {'role':{'exeName':i.native_roles.EXE,'type':'regular','allowedNames':['',i.native_roles.APP]},
                 'permissions':[{'service':i.native_roles.APP,'outbound':['*'],'inbound':[]}]})
            Path(path).write_text(json.dumps(value));Path(path).chmod(0o644)
        self.original=b'#!/bin/sh\nif true; then\n    touch /tmp/webosbrew_startup\n    : original-controller\n    exit 0\nfi\ntouch /tmp/webosbrew_startup\n: original-controller\n'
        self.startup.write_bytes(self.original);self.startup.chmod(0o700)
        for name in i.FILES:
            (self.source/name).write_bytes(b'#!/bin/sh\nexit 0\n' if name=='start.sh' else b'payload:'+name.encode())
        self.manifest()
        self.auto=True;self.actions=[]
        def remote(action='status'):
            self.actions.append(action)
            if action!='status':self.auto=action=='auto-on'
            return self.auto
        for replacement in (patch.object(i,'DEST',str(self.dest)),patch.object(i,'BASE',str(self.runtime)),
                patch.object(i,'STARTUP',str(self.startup)),patch.object(i,'OWNER',os.getuid()),
                patch.object(i,'REVIEWED',i.digest(self.original)),patch.object(i,'preflight',return_value=5010),
                patch.object(i,'remote_policy',side_effect=remote),patch.object(i,'stop_coordinator'),
                patch.object(i.native_roles,'PATHS',role_paths),patch.object(i,'reload_native_roles'),
                patch.object(i,'start',return_value={'phase':'idle'})):
            replacement.start();self.addCleanup(replacement.stop)

    def manifest(self):
        (self.source/'manifest.sha256').write_text(''.join(i.digest((self.source/n).read_bytes())+'  '+n+'\n' for n in i.FILES))

    def test_install_preserves_original_and_moves_remote_boot_policy(self):
        self.assertEqual(i.install(str(self.source)),{'phase':'idle'})
        updated=self.startup.read_bytes()
        self.assertEqual(updated.count(i.HOOK.encode()),2)
        self.assertEqual(updated.count(b': original-controller'),2)
        self.assertEqual((self.dest/'startup.before').read_bytes(),self.original)
        self.assertFalse(self.auto)
        receipt=json.loads((self.dest/'receipt.json').read_bytes())
        self.assertTrue(receipt['previous_remote_auto'])
        self.assertEqual(receipt['app_uid'],5010)
        self.assertEqual(self.startup.stat().st_mode&0o777,0o700)
        self.assertFalse((self.dest/'state/config.json').exists(),'install does not arm automatic work')

    def test_same_package_is_idempotent(self):
        i.install(str(self.source));before=self.startup.read_bytes()
        i.install(str(self.source))
        self.assertEqual(self.startup.read_bytes(),before)
        self.assertEqual(self.actions.count('auto-off'),1)

    def test_different_package_refuses_before_replacing_code(self):
        i.install(str(self.source));before=self.startup.read_bytes()
        (self.source/'daemon.py').write_bytes(b'changed');self.manifest()
        with self.assertRaises(ValueError):i.install(str(self.source))
        self.assertEqual(self.startup.read_bytes(),before)
        self.assertNotEqual((self.dest/'daemon.py').read_bytes(),b'changed')

    def test_unknown_startup_or_bad_package_cannot_mutate_policy(self):
        self.startup.write_bytes(self.original+b'# later edit\n')
        with self.assertRaises(ValueError):i.install(str(self.source))
        self.assertFalse(self.dest.exists());self.assertTrue(self.auto)
        self.startup.write_bytes(self.original)
        (self.source/'daemon.py').write_bytes(b'damaged')
        with self.assertRaises(ValueError):i.install(str(self.source))
        self.assertFalse(self.dest.exists());self.assertTrue(self.auto)

    def test_symlink_payload_is_refused(self):
        target=self.source/'daemon.py';target.unlink();target.symlink_to(self.source/'runtime.py')
        self.manifest()
        with self.assertRaises(ValueError):i.install(str(self.source))
        self.assertFalse(self.dest.exists())

    def test_failed_start_restores_startup_and_remote_policy_retains_backup(self):
        i.start.side_effect=RuntimeError('failed to start')
        with self.assertRaises(RuntimeError):i.install(str(self.source))
        self.assertEqual(self.startup.read_bytes(),self.original)
        self.assertTrue(self.auto)
        self.assertTrue((self.dest/'receipt.json').exists())
        i.uninstall()
        self.assertFalse(self.dest.exists())

    def test_failed_start_restores_applied_roles_and_later_edits_block_uninstall(self):
        before={key:Path(path).read_bytes() for key,path in i.native_roles.PATHS.items()}
        def fail_after_roles():
            i.native_policy().apply()
            raise RuntimeError('failed after permissions loaded')
        i.start.side_effect=fail_after_roles
        with self.assertRaises(RuntimeError):i.install(str(self.source))
        self.assertEqual({key:Path(path).read_bytes() for key,path in i.native_roles.PATHS.items()},before)
        self.assertEqual(self.startup.read_bytes(),self.original);self.assertTrue(self.auto)
        path=Path(i.native_roles.PATHS['client']);path.write_bytes(path.read_bytes()+b'\n')
        i.stop_coordinator.reset_mock()
        with self.assertRaises(ValueError):i.uninstall()
        i.stop_coordinator.assert_not_called()

    def test_failed_role_preparation_can_be_uninstalled_without_adopting_existing_alias(self):
        path=Path(i.native_roles.PATHS['client']);value=json.loads(path.read_bytes())
        value[i.native_roles.CLIENT]=['external.group'];path.write_text(json.dumps(value))
        before=path.read_bytes()
        with self.assertRaises(ValueError):i.install(str(self.source))
        i.uninstall()
        self.assertEqual(path.read_bytes(),before);self.assertTrue(self.auto)

    def test_failure_never_enables_previously_disabled_remote_policy(self):
        self.auto=False;i.start.side_effect=RuntimeError('failed to start')
        with self.assertRaises(RuntimeError):i.install(str(self.source))
        self.assertFalse(self.auto)
        self.assertNotIn('auto-on',self.actions)

    def test_uninstall_restores_exact_startup_and_archives_user_state(self):
        i.install(str(self.source))
        (self.dest/'state').mkdir();(self.dest/'state/config.json').write_text('{"selected":["dts"]}')
        i.uninstall()
        self.assertEqual(self.startup.read_bytes(),self.original);self.assertTrue(self.auto)
        archives=list(self.root.glob('installed.removed-*'));self.assertEqual(len(archives),1)
        self.assertEqual((archives[0]/'state/config.json').read_text(),'{"selected":["dts"]}')
        self.assertFalse(self.dest.exists())

    def test_uninstall_preserves_later_startup_and_policy_changes(self):
        i.install(str(self.source));installed=self.startup.read_bytes()
        self.startup.write_bytes(installed+b'# later edit\n')
        i.stop_coordinator.reset_mock()
        with self.assertRaises(ValueError):i.uninstall()
        i.stop_coordinator.assert_not_called()
        self.startup.write_bytes(installed);self.auto=True
        with self.assertRaises(ValueError):i.uninstall()
        self.assertEqual(self.startup.read_bytes(),installed)
        self.assertTrue(self.dest.exists())

    def test_pending_operation_blocks_uninstall_before_restoring_startup(self):
        i.install(str(self.source));installed=self.startup.read_bytes()
        i.stop_coordinator.side_effect=ValueError('pending operation')
        with self.assertRaises(ValueError):i.uninstall()
        self.assertEqual(self.startup.read_bytes(),installed);self.assertTrue(self.dest.exists())

    def test_guard_check_does_not_clear_or_ignore_a_pending_receipt(self):
        (self.dest/'state').mkdir(parents=True)
        guard=self.dest/'state/guard.json';guard.write_text('{"feature":"dts"}')
        with self.assertRaises(ValueError):i.no_pending_operation()
        self.assertEqual(guard.read_text(),'{"feature":"dts"}')

    def test_saved_startup_hash_is_checked_again_after_preparation(self):
        real=i.remote_policy.side_effect
        def changed(action='status'):
            result=real(action)
            if action=='auto-off':self.startup.write_bytes(self.original+b'# concurrent edit\n')
            return result
        i.remote_policy.side_effect=changed
        with self.assertRaises(ValueError):i.install(str(self.source))
        self.assertEqual(self.startup.read_bytes(),self.original+b'# concurrent edit\n')
        self.assertTrue(self.auto)

    def test_start_waits_for_controllers_without_sending_apply(self):
        i.install(str(self.source))
        remote_calls=[];privacy_calls=[];events=[]
        def remote(action='status'):
            remote_calls.append(action)
            if len(remote_calls)==1:raise i.Unavailable('controller still starting')
            return False
        def privacy(path,action,seconds):
            privacy_calls.append(action)
            if len(privacy_calls)==1:raise i.Unavailable('controller still starting')
            return dict(version=1,returnValue=True,scope='boot',state='restored',services=dict(acr='restored',ads='restored'))
        original_safe=i.safe
        def safe(path,directory=False):
            if path not in ('/var/lib/plx-remote/start.sh','/var/lib/plx-usb-ethernet/start.sh'):
                original_safe(path,directory)
        def detached(*args):
            events.append('daemon')
            return SimpleNamespace(pid=12345,poll=lambda:None)
        with patch.object(i,'safe',side_effect=safe),patch.object(i.subprocess,'check_call'), \
                patch.object(i,'prepare_package_files'), \
                patch.object(i,'remote_policy',side_effect=remote),patch.object(i,'unix_request',side_effect=privacy), \
                patch.object(i,'provision_privacy',side_effect=lambda uid:events.append(('privacy',uid))), \
                patch.object(i,'detached',side_effect=detached),patch.object(i.time,'sleep'), \
                patch.object(i,'status',return_value={'rehearsal':False,'phase':'idle'}):
            self.assertEqual(REAL_START()['phase'],'idle')
        self.assertEqual(remote_calls,['status','status'])
        self.assertEqual(privacy_calls,['status','status'])
        self.assertEqual(events,[('privacy',5010),'daemon'])

    def test_privacy_provisioning_stages_only_controller_and_blocker(self):
        i.install(str(self.source));privacy=self.root/'privacy'
        with patch.object(i,'PRIVACY',str(privacy)),patch.object(i.os,'chown'), \
                patch.object(i,'detached',return_value=SimpleNamespace(pid=12345)) as spawn:
            i.provision_privacy(5010)
        self.assertEqual((privacy/'helper.py').read_bytes(),(self.dest/'privacy.py').read_bytes())
        self.assertEqual((privacy/'disabled').read_bytes(),b'#!/bin/sh\nexit 1\n')
        self.assertEqual((privacy/'app-uid').read_text(),'5010')
        self.assertEqual(spawn.call_args.args[0],['/usr/bin/python','-B',str(privacy/'helper.py'),'serve'])
        self.assertFalse((privacy/'active-transaction').exists())

    def test_boot_writable_file_is_replaced_not_chmodded_in_place(self):
        target=self.root/'bridge';payload=b'verified bridge'
        target.write_bytes(payload);target.chmod(0o777)
        old=target.stat()
        with target.open('r+b') as stale_writer:
            self.assertEqual(i.seal_file(str(target),payload,0o555),(old.st_dev,old.st_ino))
            self.assertNotEqual(target.stat().st_ino,old.st_ino)
            stale_writer.seek(0);stale_writer.write(b'changed');stale_writer.flush()
            self.assertEqual(target.read_bytes(),payload)
        self.assertEqual(target.stat().st_mode&0o777,0o555)
        current=target.stat().st_ino
        self.assertIsNone(i.seal_file(str(target),payload,0o555))
        self.assertEqual(target.stat().st_ino,current)

    def test_permission_repair_refuses_different_bytes_and_symlinks(self):
        target=self.root/'bridge';target.write_bytes(b'different');target.chmod(0o777)
        with self.assertRaises(ValueError):i.seal_file(str(target),b'verified',0o555)
        self.assertEqual(target.read_bytes(),b'different')
        target.unlink();target.symlink_to(self.startup)
        with self.assertRaises(OSError):i.seal_file(str(target),self.original,0o555)


if __name__=='__main__':unittest.main()
