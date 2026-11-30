#!/usr/bin/env python
"""CX boot-only privacy experiment. No startup installation or firmware writes.

Run as root from /tmp/lg-tv-privacy/helper.py. A local Unix socket accepts only
status/apply/restore from root or the installed private Plx executable. All launch
blocks are bind mounts; reboot clears the helper, socket, state and mounts.
Python 2.7 on the TV; Python 3 compatible for host tests.
"""
from __future__ import print_function
import errno
import fcntl
import hashlib
import json
import os
import signal
import socket
import stat
import struct
import subprocess
import sys
import time
import uuid

BASE = '/tmp/lg-tv-privacy'
SOCKET = BASE + '/control.sock'
APP = 'com.beb.plxnative'
EXE = '/var/palm/jail/' + APP + '/media/developer/apps/usr/palm/applications/' + APP + '/plxnative'
SERVICES = (
    ('acr', '/usr/sbin/acr2', '9c6f9d17b21182edd4e631188cd03c8baea0e48c0c62503f36dac85f9bf534de',
     'luna://com.webos.service.acr/getACRSolutionStatus'),
    ('ads', '/usr/sbin/admanager', '62a844096c19dc16582badd4d98232e0957b5987143adb950d81abf9f8e81491',
     'luna://com.webos.service.admanager/getAdid'),
)
BLOCKER = b'#!/bin/sh\nexit 1\n'
BLOCK_HASH = hashlib.sha256(BLOCKER).hexdigest()


class Ops(object):
    def digest(self, path):
        with open(path, 'rb') as source:
            return hashlib.sha256(source.read()).hexdigest()

    def mounted(self, path):
        with open('/proc/mounts') as source:
            return any(line.split()[1] == path for line in source)

    def pids(self, path):
        result = []
        for name in os.listdir('/proc'):
            if name.isdigit():
                try:
                    if os.readlink('/proc/' + name + '/exe') == path:
                        result.append(int(name))
                except OSError:
                    pass
        return result

    def command(self, args):
        # The CX has BusyBox's older -t interface.
        with open(os.devnull, 'wb') as null:
            subprocess.check_call(['/usr/bin/timeout', '-t', '12'] + args,
                                  stdout=null, stderr=null, close_fds=True)

    def mount(self, path):
        self.command(['/bin/mount', '--bind', BASE + '/disabled', path])

    def unmount(self, path):
        self.command(['/bin/umount', path])

    def stop(self, path):
        # Never signal an unrelated PID, even after a daemon exits/restarts.
        for sig, delay in [(signal.SIGTERM, 5), (signal.SIGKILL, 2)]:
            for pid in self.pids(path):
                try:
                    if os.readlink('/proc/%d/exe' % pid) == path:
                        os.kill(pid, sig)
                except OSError:
                    pass
            for unused in range(delay * 10):
                if not self.pids(path):
                    return
                time.sleep(0.1)
        raise RuntimeError('service did not stop')

    def restart(self, service):
        # Fixed read-only service-bus call reactivates the restored daemon.
        uri = service[3]
        self.command(['/bin/sh', '-c', 'sleep 3 | luna-send -i -w 2000 ' + uri + ' "{}"'])
        if not self.pids(service[1]):
            raise RuntimeError('service did not reactivate')


class Controller(object):
    def __init__(self, ops):
        self.ops = ops

    def inspect(self, service):
        unused, path, expected, unused_uri = service
        mounted = self.ops.mounted(path)
        digest = self.ops.digest(path)
        if mounted and digest == BLOCK_HASH:
            return 'blocked' if not self.ops.pids(path) else 'partial'
        if not mounted and digest == expected:
            return 'restored'
        return 'unsupported'

    def status(self):
        states = dict((s[0], self.inspect(s)) for s in SERVICES)
        values = list(states.values())
        state = values[0] if len(set(values)) == 1 else 'partial'
        return dict(version=1, returnValue=True, scope='boot', state=state, services=states)

    def restore(self):
        errors = []
        for service in SERVICES:
            try:
                unused, path, expected, unused_uri = service
                if self.ops.mounted(path):
                    if self.ops.digest(path) != BLOCK_HASH:
                        raise RuntimeError('foreign mount')
                    self.ops.unmount(path)
                if self.ops.digest(path) != expected:
                    raise RuntimeError('firmware mismatch')
                if not self.ops.pids(path):
                    self.ops.restart(service)
            except Exception:
                errors.append(service[0])
        if errors:
            raise RuntimeError('restore incomplete: ' + ','.join(errors))
        return self.status()

    def apply(self):
        # Validate BOTH before changing either, and permit repeated presses safely.
        if any(self.inspect(s) == 'unsupported' for s in SERVICES):
            raise RuntimeError('firmware or mount mismatch')
        try:
            for service in SERVICES:
                path = service[1]
                if not self.ops.mounted(path):
                    self.ops.mount(path)
                self.ops.stop(path)
            reply = self.status()
            if reply['state'] != 'blocked':
                raise RuntimeError('block not verified')
            return reply
        except Exception:
            self.restore()
            raise


def authorised(pid, uid, app_uid):
    if uid == 0:
        return True
    if uid != app_uid:
        return False
    try:
        return os.readlink('/proc/%d/exe' % pid) == EXE
    except OSError:
        return False


def operate(action, transaction=None):
    if action not in ('status', 'apply', 'restore'):
        return dict(version=1, returnValue=False, state='refused')
    if transaction is not None and action != 'restore':
        return dict(version=1, returnValue=False, state='refused')
    with open(BASE + '/lock', 'a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        control = Controller(Ops())
        active = BASE + '/active-transaction'
        try:
            if transaction is not None:
                # Check ownership UNDER the same lock as apply/restore. An old watchdog
                # must not undo a later attempt, including one still awaiting recovery.
                try:
                    with open(active) as pending:
                        owner = pending.read()
                except IOError as error:
                    if error.errno != errno.ENOENT:
                        raise
                    owner = None
                if owner != transaction:
                    return dict(version=1, returnValue=True, scope='boot', state='superseded')
            if action == 'apply':
                # A separate session rolls back an interrupted apply. Successful
                # applies deliberately remain active for the owner's multi-day trial.
                token = BASE + '/transaction-' + uuid.uuid4().hex
                with open(token, 'w') as pending:
                    pending.write(token)
                try:
                    with open(os.devnull, 'wb') as null:
                        subprocess.Popen([sys.executable, os.path.abspath(__file__), 'watchdog', token],
                                         stdin=null, stdout=null, stderr=null, close_fds=True, preexec_fn=os.setsid)
                    # Publish only after the new guard exists. A failed spawn must leave
                    # any earlier interrupted apply owned by its original watchdog.
                    os.rename(token, active)
                except Exception:
                    # No service was touched; do not leave an unguarded transaction.
                    os.unlink(token)
                    raise
            result = getattr(control, action)()
            if action in ('apply', 'restore'):
                try:
                    os.unlink(active)
                except OSError as error:
                    if error.errno != errno.ENOENT:
                        raise
            return result
        except Exception as error:
            return dict(version=1, returnValue=False, scope='boot', state='unknown', error=str(error))


def serve():
    with open(BASE + '/app-uid') as identity:
        app_uid = int(identity.read())
    if app_uid < 5000:
        raise RuntimeError('unexpected application uid')
    listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    listener.bind(SOCKET)  # Never replace an existing listener or untrusted path.
    os.chown(SOCKET, 0, 5000)
    os.chmod(SOCKET, 0o660)
    listener.listen(2)
    while True:
        connection, unused = listener.accept()
        try:
            connection.settimeout(2)
            pid, uid, unused_gid = struct.unpack('3i', connection.getsockopt(socket.SOL_SOCKET, 17, 12))
            if not authorised(pid, uid, app_uid):
                reply = dict(version=1, returnValue=False, state='refused')
            else:
                request = b''
                while b'\n' not in request and len(request) < 16:
                    part = connection.recv(16 - len(request))
                    if not part:
                        break
                    request += part
                action = request.decode('ascii')
                reply = operate(action[:-1]) if action.endswith('\n') else dict(version=1, returnValue=False, state='refused')
            connection.sendall((json.dumps(reply) + '\n').encode('ascii'))
        except (ValueError, UnicodeError, socket.error):
            pass
        finally:
            connection.close()


def main():
    if os.geteuid() != 0 or os.path.dirname(os.path.abspath(__file__)) != BASE:
        raise RuntimeError('run as root from the boot-local helper directory')
    info = os.lstat(BASE)
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022:
        raise RuntimeError('unsafe helper directory')
    if len(sys.argv) == 3 and sys.argv[1] == 'watchdog':
        token = sys.argv[2]
        prefix = BASE + '/transaction-'
        suffix = token[len(prefix):]
        if not token.startswith(prefix) or len(suffix) != 32 or any(c not in '0123456789abcdef' for c in suffix):
            raise RuntimeError('invalid transaction')
        time.sleep(60)
        print(json.dumps(operate('restore', transaction=token)))
        return
    if len(sys.argv) != 2:
        raise RuntimeError('expected serve/status/apply/restore')
    if sys.argv[1] == 'serve':
        serve()
    else:
        print(json.dumps(operate(sys.argv[1])))


if __name__ == '__main__':
    main()
