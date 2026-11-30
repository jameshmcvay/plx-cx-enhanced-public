"""Root coordinator host. Fixed local RPC only; no TCP or caller-supplied commands.

Run from the guarded companion installation. --rehearsal uses volatile receipts
and simulated workers; it never calls an enhancement helper or changes boot hooks.
The installer owns directory creation and the protected bridge reference.
"""
from __future__ import print_function
import errno
import fcntl
import hashlib
import json
import os
import socket
import stat
import struct
import sys
import time
from coordinator import Coordinator
from runtime import Runtime
from store import Store
from transport import decode, monotonic, request as worker_request, trusted, launch_ui
from workers import Workers, Uncertain

BASE = '/tmp/plx-tv-enhancements'
INSTALLED = '/var/lib/plx-tv-enhancements'
MAX_REQUEST = 4096
BRIDGE = '/media/developer/apps/usr/palm/services/nz.jhm.tvenhancements.service/bridge'


class BridgeIdentity(object):
    """Lease the installed executable inode after comparing protected bytes.

    App directories are replaceable and jail mounts do not propagate reliably.
    A held descriptor pins the verified inode even if its pathname is replaced;
    only that executable can authenticate, not a same-content replacement. Its
    root-owned, non-writable-to-app inode prevents content changes by app users.
    This needs no bind mount in either the host or an app jail.
    """
    def __init__(self, reference, installed, owner=0):
        self.fd = None
        expected = self._open(reference, owner)
        try:
            expected_hash = self._digest(expected)
        finally:
            os.close(expected)
        candidate = self._open(installed, owner)
        try:
            if self._digest(candidate) != expected_hash:
                raise ValueError('bridge differs from protected reference')
            self.fd = candidate
            self.owner = owner
            self.original = os.fstat(candidate)
        finally:
            if self.fd is None:
                os.close(candidate)

    @staticmethod
    def _open(path, owner):
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
        try:
            info = os.fstat(fd)
            if (info.st_uid != owner or not stat.S_ISREG(info.st_mode) or
                    info.st_mode & 0o022 or not 0 < info.st_size <= 262144):
                raise ValueError('unsafe bridge executable')
            fcntl.fcntl(fd, fcntl.F_SETFD, fcntl.FD_CLOEXEC)
            return fd
        except Exception:
            os.close(fd)
            raise

    @staticmethod
    def _digest(fd):
        value = hashlib.sha256()
        while True:
            block = os.read(fd, 16384)
            if not block:
                return value.digest()
            value.update(block)

    def matches(self, path):
        if self.fd is None:
            return False
        expected, actual = os.fstat(self.fd), os.stat(path)
        return (expected.st_uid == self.owner and not expected.st_mode & 0o022 and
                (expected.st_size, expected.st_mtime) == (self.original.st_size, self.original.st_mtime) and
                (actual.st_dev, actual.st_ino) == (expected.st_dev, expected.st_ino))

    def close(self):
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()


def authorized(connection, bridge, proc='/proc'):
    pid, uid, gid = struct.unpack('3i', connection.getsockopt(socket.SOL_SOCKET, 17, 12))
    if uid == 0:
        return True
    if uid < 5000 or gid != 5000:
        return False
    try:
        return bridge.matches(proc + '/%d/exe' % pid)
    except (OSError, ValueError):
        return False


def receive(connection, count, deadline):
    data = b''
    while len(data) < count:
        remaining = deadline - monotonic()
        if remaining <= 0:
            raise ValueError('frame timeout')
        connection.settimeout(remaining)
        part = connection.recv(count - len(data))
        if not part:
            raise ValueError('incomplete frame')
        data += part
    return data


def answer(connection, runtime, bridge, rehearsal=False):
    connection.settimeout(0.2)
    if not authorized(connection, bridge):
        result = dict(returnValue=False, code='unauthorized')
    else:
        deadline = monotonic() + 0.2
        count = struct.unpack('!I', receive(connection, 4, deadline))[0]
        if not 0 < count <= MAX_REQUEST:
            result = dict(returnValue=False, code='invalid_request')
        else:
            result = runtime.request(decode(receive(connection, count, deadline)))
            if result.get('returnValue') is True:
                result['status']['rehearsal'] = rehearsal
    payload = json.dumps(result, separators=(',', ':'), allow_nan=False).encode('ascii')
    connection.sendall(struct.pack('!I', len(payload)) + payload)


def audio_idle(proc='/proc'):
    """Conservative admission based on the existing CX activator's idle checks.

    Worker-specific preflights still run immediately before their own changes.
    An unreadable live process is a refusal, not proof that playback is stopped.
    """
    for pid in os.listdir(proc):
        if not pid.isdigit():
            continue
        base = proc + '/' + pid
        try:
            with open(base + '/maps') as source:
                for line in source:
                    if 'libgstlxaudiodec' in line or 'libgstlxaudiosink' in line:
                        return False
            for fd in os.listdir(base + '/fd'):
                try:
                    if os.readlink(base + '/fd/' + fd) == '/dev/lg/venc0':
                        return False
                except OSError as error:
                    if error.errno != errno.ENOENT:
                        return False
        except (IOError, OSError) as error:
            if error.errno != errno.ENOENT:
                return False
    return True


def bind_listener(base):
    trusted(base, stat.S_ISDIR)
    path = base + '/lock'
    fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        info = os.fstat(fd)
        if info.st_uid != 0 or not stat.S_ISREG(info.st_mode) or info.st_mode & 0o077:
            raise ValueError('unsafe lock')
        fcntl.fcntl(fd, fcntl.F_SETFD, fcntl.FD_CLOEXEC)
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        path = base + '/control.sock'
        if os.path.lexists(path):
            trusted(path, stat.S_ISSOCK)
            os.unlink(path)
        listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        listener.bind(path)
        os.chown(path, 0, 5000)
        os.chmod(path, 0o660)
        listener.listen(4)
        listener.settimeout(0.1)
        return fd, listener
    except Exception:
        os.close(fd)
        raise


def serve(rehearsal=False):
    if os.geteuid() != 0 or sys.platform not in ('linux', 'linux2'):
        raise ValueError('root CX service only')
    persistent = BASE + '/rehearsal/state' if rehearsal else INSTALLED + '/state'
    volatile = BASE + '/rehearsal/runtime' if rehearsal else BASE + '/runtime'
    reference = BASE + '/bridge' if rehearsal else INSTALLED + '/bridge'
    # Take the singleton lock BEFORE reading/creating the boot receipt.
    lock, listener = bind_listener(BASE)
    bridge = None
    try:
        bridge = BridgeIdentity(reference, BRIDGE)
        store = Store(persistent, volatile)
        engine = Coordinator(store, store.boot_identity(), monotonic())
        workers = Workers(worker_request, audio_idle, monotonic, time.sleep)
        def simulated(_):
            time.sleep(1)
            return dict(state='active', code='')
        runtime = Runtime(engine, simulated if rehearsal else workers.apply, monotonic,
                          launch_ui=None if rehearsal else launch_ui)
        print('enhancements: ready; mode=' + ('rehearsal' if rehearsal else 'device'))
        sys.stdout.flush()
        while True:
            try:
                connection, _ = listener.accept()
            except socket.timeout:
                connection = None
            if connection is not None:
                try:
                    answer(connection, runtime, bridge, rehearsal)
                except (ValueError, socket.error, Uncertain):
                    pass
                finally:
                    connection.close()
            # A cancelled/hidden UI event is handled before deadline dispatch.
            runtime.pump()
    finally:
        listener.close()
        os.close(lock)
        if bridge is not None:
            bridge.close()


if __name__ == '__main__':
    if sys.argv[1:] not in ([], ['--rehearsal']):
        raise SystemExit('usage: daemon.py [--rehearsal]')
    serve(bool(sys.argv[1:]))
