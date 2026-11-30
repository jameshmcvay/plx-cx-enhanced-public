"""Standalone package, bridge identity and bounded coordinator RPC. No TV access."""
import importlib.util
import fcntl
import io
import json
import os
from pathlib import Path
import socket
import struct
import subprocess
import sys
import tarfile
import tempfile
import threading
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/'tools/tv-enhancements'
sys.path.insert(0,str(BASE))
import coordinator as c
import daemon as d
from runtime import Runtime
spec=importlib.util.spec_from_file_location('enhancement_package',BASE/'package.py')
package=importlib.util.module_from_spec(spec); spec.loader.exec_module(package)


class AppTests(unittest.TestCase):
    def test_native_bridge_caller_boundary(self):
        with tempfile.TemporaryDirectory() as directory:
            binary=Path(directory)/'selftest'
            subprocess.run(['cc','-std=c11','-Wall','-Wextra','-Werror','-DBRIDGE_SELFTEST',str(BASE/'bridge.c'),'-o',str(binary)],check=True)
            subprocess.run([str(binary)],check=True)

    def test_ui_policy(self):
        subprocess.run(['node',str(ROOT/'ci/test_enhancements_ui.js')],check=True)
        subprocess.run(['node',str(ROOT/'ci/test_enhancements_connection.js')],cwd=ROOT,check=True)
        for name in ('app.js','model.js'):
            subprocess.run(['node','--check',str(BASE/'app'/name)],check=True)

    def test_package_reproducibility_permissions_and_separation(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory); bridge=root/'bridge'
            elf=bytearray(52); elf[:7]=b'\x7fELF\x01\x01\x01'; struct.pack_into('<H',elf,18,40)
            bridge.write_bytes(elf)
            first=package.build(bridge,root/'one'); second=package.build(bridge,root/'two')
            for a,b in zip(first,second): self.assertEqual(a.read_bytes(),b.read_bytes())
            raw=first[0].read_bytes(); self.assertEqual(raw[:8],b'!<arch>\n')
            offset=8; members={}
            while offset<len(raw):
                header=raw[offset:offset+60]; size=int(header[48:58]); name=header[:16].decode().strip()
                members[name]=raw[offset+60:offset+60+size]; offset+=60+size+size%2
            self.assertEqual(set(members),{'debian-binary','control.tar.gz','data.tar.gz'})
            with tarfile.open(fileobj=io.BytesIO(members['data.tar.gz']),mode='r:gz') as archive:
                entries={e.name:e for e in archive.getmembers()}
                self.assertTrue(all(e.uid==0 and e.gid==0 and e.isfile() for e in entries.values()))
                self.assertEqual(entries['usr/palm/services/'+package.APP+'.service/bridge'].mode,0o755)
                descriptor=json.load(archive.extractfile('usr/palm/packages/'+package.APP+'/packageinfo.json'))
                self.assertEqual(descriptor['app'],package.APP)
                self.assertEqual(descriptor['services'],[package.APP+'.service'])
                self.assertFalse(any(name.endswith('.py') for name in entries),'root code is not an app service')
                self.assertFalse(any('preview' in name or 'rehearsal' in name for name in entries))
            with tarfile.open(first[1]) as archive:
                self.assertEqual(set(archive.getnames()),set(package.MODULES)|set(package.EXTRAS)|{'bridge','manifest.sha256'})

    def test_non_arm_bridge_cannot_be_packaged(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'bridge'; path.write_bytes(b'not an ARM executable')
            with self.assertRaises(ValueError): package.build(path,Path(directory)/'output')

    def test_root_peer_or_exact_pinned_executable_only(self):
        class Connection:
            def __init__(self,uid,gid):self.uid,self.gid=uid,gid
            def getsockopt(self,*_):return struct.pack('3i',123,self.uid,self.gid)
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory); bridge=root/'bridge'; bridge.write_text('trusted')
            proc=root/'proc/123'; proc.mkdir(parents=True); (proc/'exe').symlink_to(bridge)
            with d.BridgeIdentity(str(bridge),str(bridge),owner=os.getuid()) as identity:
                self.assertTrue(d.authorized(Connection(0,0),identity,str(root/'proc')))
                self.assertTrue(d.authorized(Connection(5001,5000),identity,str(root/'proc')))
                self.assertFalse(d.authorized(Connection(5001,99),identity,str(root/'proc')))
                other=root/'other'; other.write_text('trusted')
                (proc/'exe').unlink(); (proc/'exe').symlink_to(other)
                self.assertFalse(d.authorized(Connection(5001,5000),identity,str(root/'proc')),
                                 'matching bytes or path labels cannot replace pinned inode identity')

    def test_bridge_lease_pins_verified_inode_across_path_replacement(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory); reference=root/'reference'; installed=root/'installed'
            reference.write_bytes(b'verified executable'); installed.write_bytes(reference.read_bytes())
            running=root/'running'; os.link(installed,running)
            with d.BridgeIdentity(str(reference),str(installed),owner=os.getuid()) as identity:
                self.assertTrue(fcntl.fcntl(identity.fd,fcntl.F_GETFD)&fcntl.FD_CLOEXEC)
                installed.unlink(); installed.write_bytes(reference.read_bytes())
                self.assertTrue(identity.matches(str(running)))
                self.assertFalse(identity.matches(str(installed)))
            self.assertFalse(identity.matches(str(running)))

    def test_bridge_lease_rejects_changed_bytes_symlink_and_writable_inode(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory); reference=root/'reference'; installed=root/'installed'
            reference.write_bytes(b'verified executable'); installed.write_bytes(b'other executable')
            with self.assertRaises(ValueError):
                d.BridgeIdentity(str(reference),str(installed),owner=os.getuid())
            installed.write_bytes(reference.read_bytes()); installed.chmod(0o666)
            with self.assertRaises(ValueError):
                d.BridgeIdentity(str(reference),str(installed),owner=os.getuid())
            installed.unlink(); installed.symlink_to(reference)
            with self.assertRaises(OSError):
                d.BridgeIdentity(str(reference),str(installed),owner=os.getuid())

    def test_bridge_lease_stops_trusting_an_inode_made_writable_after_start(self):
        with tempfile.TemporaryDirectory() as directory:
            bridge=Path(directory)/'bridge';bridge.write_bytes(b'verified executable')
            with d.BridgeIdentity(str(bridge),str(bridge),owner=os.getuid()) as identity:
                self.assertTrue(identity.matches(str(bridge)))
                bridge.chmod(0o777)
                self.assertFalse(identity.matches(str(bridge)))

    def test_status_and_rehearsal_flag_over_real_socket_frame(self):
        store=c.MemoryStore(); engine=c.Coordinator(store,'boot-a',0)
        runtime=Runtime(engine,lambda _:c.outcome('active'),lambda:0)
        client,server=socket.socketpair(); errors=[]
        def serve():
            try:
                with patch.object(d,'authorized',return_value=True): d.answer(server,runtime,'unused',True)
            except Exception as error: errors.append(error)
            finally: server.close()
        thread=threading.Thread(target=serve); thread.start()
        try:
            payload=b'{"method":"status"}'
            client.sendall(struct.pack('!I',len(payload))+payload)
            client.settimeout(1)
            size=struct.unpack('!I',d.receive(client,4,d.monotonic()+1))[0]
            result=json.loads(d.receive(client,size,d.monotonic()+1))
            self.assertTrue(result['status']['rehearsal'])
            self.assertEqual(result['status']['phase'],'idle')
            self.assertFalse(result['status']['config']['automatic'])
        finally:
            client.close(); thread.join(2)
        self.assertFalse(errors); self.assertFalse(thread.is_alive())

    def test_idle_admission_uses_decoder_maps_and_venc_ownership(self):
        with tempfile.TemporaryDirectory() as directory:
            proc=Path(directory)/'123'; proc.mkdir(); (proc/'fd').mkdir()
            (proc/'maps').write_text('ordinary mapping\n')
            self.assertTrue(d.audio_idle(directory))
            (proc/'maps').write_text('/usr/lib/gstreamer-1.0/libgstlxaudiodec.so\n')
            self.assertFalse(d.audio_idle(directory))
            (proc/'maps').write_text('')
            (proc/'fd/10').symlink_to('/dev/lg/venc0')
            self.assertFalse(d.audio_idle(directory))


if __name__=='__main__':unittest.main()
