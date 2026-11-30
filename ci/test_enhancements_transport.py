"""Fixed transport boundaries using local disposable sockets; never contacts TV."""
import json
import os
from pathlib import Path
import socket
import struct
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1] / 'tools/tv-enhancements'
sys.path.insert(0, str(ROOT))
import transport as t
from workers import Unavailable, Uncertain


class TransportTests(unittest.TestCase):
    def setUp(self):
        # macOS Unix socket names have a short limit; use a private /tmp directory.
        self.temp = tempfile.TemporaryDirectory(prefix='enh-rpc-', dir='/tmp')
        self.path = self.temp.name + '/control.sock'
    def tearDown(self): self.temp.cleanup()

    def exchange(self, response, expected=b'status\n', peer=None):
        listener=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM)
        listener.bind(self.path); listener.listen(1); listener.settimeout(2)
        received=[]; errors=[]
        def serve():
            try:
                connection,_=listener.accept()
                with connection:
                    connection.settimeout(1)
                    received.append(connection.recv(64))
                    if received[-1]:
                        for part in response: connection.sendall(part)
            except (OSError,TimeoutError):
                # Refused clients deliberately close without writing a request.
                pass
            except Exception as error: errors.append(error)
        thread=threading.Thread(target=serve); thread.start()
        try:
            with patch.object(t,'peer_uid',return_value=os.getuid() if peer is None else peer):
                return t.unix_request(self.path,'status',0.3,uid=os.getuid())
        finally:
            thread.join(3); listener.close()
            self.assertFalse(thread.is_alive())
            self.assertFalse(errors)
            self.assertEqual(received,[expected])

    def test_complete_fragmented_reply_and_fixed_command(self):
        self.assertEqual(self.exchange([b'{"state":',b'"ready"}\n']),dict(state='ready'))

    def test_peer_must_be_expected_owner_before_sending(self):
        with self.assertRaises(Unavailable): self.exchange([],expected=b'',peer=os.getuid()+1)

    def test_missing_helper_is_unavailable_not_uncertain(self):
        with self.assertRaises(Unavailable): t.unix_request(self.path,'status',0.1,uid=os.getuid())

    def test_socket_symlink_is_refused_before_connect(self):
        target=Path(self.temp.name)/'other'; target.write_text('untouched')
        Path(self.path).symlink_to(target)
        with self.assertRaises(Unavailable): t.unix_request(self.path,'status',0.1,uid=os.getuid())
        self.assertEqual(target.read_text(),'untouched')

    def test_readable_json_without_terminator_is_not_complete(self):
        with self.assertRaises(Uncertain): self.exchange([b'{"state":"active"}'])

    def test_closed_connection_after_request_is_uncertain(self):
        with self.assertRaises(Uncertain): self.exchange([])

    def test_oversized_reply_is_uncertain(self):
        with self.assertRaises(Uncertain): self.exchange([b' '* (t.LIMIT+1)])

    def test_duplicate_fields_nonfinite_and_multiple_objects_are_rejected(self):
        for text in (b'{"state":"active","state":"ready"}',b'{"x":NaN}',b'{}\n{}',b'[]',b'\xff'):
            with self.assertRaises(Uncertain): t.decode(text)

    def test_no_caller_selected_socket_command_or_service(self):
        for feature,action in [('usb','restore'),('dts','reboot'),('shell','apply'),('/tmp/evil','status')]:
            with self.assertRaises(ValueError): t.request(feature,action)

    def test_old_audio_worker_is_refused_without_launching_service(self):
        marker=Path(self.temp.name)/'marker'; marker.write_bytes(b'cx-04.64.00-v1\n')
        with patch.object(t,'DTS_MARKER',str(marker)), patch.object(t,'trusted'), patch.object(t.subprocess,'Popen') as spawn:
            with self.assertRaises(Unavailable): t.luna_request('activate')
            spawn.assert_not_called()

    def test_luna_round_trip_without_optional_pty_module(self):
        # CX ships os.openpty, but omits the Python pty wrapper module.
        marker=Path(self.temp.name)/'marker'; marker.write_bytes(b'cx-04.64.00-v2\n')
        popen=t.subprocess.Popen
        def caller(command, **kwargs):
            self.assertEqual(command[-2:], ['--luna-client', 'status'])
            return popen([sys.executable, '-c', 'print(\'{"returnValue":true}\')'], **kwargs)
        with patch.object(t,'DTS_MARKER',str(marker)), patch.object(t,'trusted'), \
                patch.dict(sys.modules, {'pty': None}), patch.object(t.subprocess,'Popen',side_effect=caller):
            self.assertEqual(t.luna_request('status'), {'returnValue': True})

    def test_linux_peer_credential_layout(self):
        class Connection:
            def getsockopt(self, level, option, count):
                self.args=(level,option,count)
                return struct.pack('3i',123,456,789)
        connection=Connection()
        self.assertEqual(t.peer_uid(connection),456)
        self.assertEqual(connection.args[2],12)

    def test_startup_never_uses_foreground_audio_activation(self):
        with patch.object(t,'exec_luna') as call:
            t.luna_client('activate')
            call.assert_called_once_with('luna://' + t.DTS_SERVICE + '/activateQuietly','{}',250)

    def test_old_quiet_protocol_refused_before_worker_dispatch(self):
        marker=Path(self.temp.name)/'marker'; marker.write_bytes(b'cx-04.64.00-v2\n')
        for protocol in (None,0,1):
            reply=dict(returnValue=True, environment=dict(schema=2,state='INACTIVE',
                outcomeUnknown=False, preparationProtocol=protocol))
            with patch.object(t,'DTS_MARKER',str(marker)), patch.object(t,'trusted'), \
                    patch.object(t,'pty_request',return_value=reply) as call:
                result=t.luna_request('status')
                self.assertEqual(result['returnValue'], protocol==1)
                call.assert_called_once_with(['--luna-client','status'],130)

    def test_boot_launch_is_fixed_and_independent_of_dts_installation(self):
        with patch.object(t,'pty_request',return_value={'returnValue':True}) as call:
            self.assertEqual(t.launch_ui(),{'returnValue':True})
            call.assert_called_once_with(['--launch-ui'],15)
        with patch.object(t,'exec_luna') as call:
            t.launch_ui_client()
            call.assert_called_once_with('luna://com.webos.applicationManager/launch',
                                         '{"id":"nz.jhm.tvenhancements"}',15)


if __name__=='__main__':unittest.main()
