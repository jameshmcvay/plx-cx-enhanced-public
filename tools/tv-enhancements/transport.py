"""Bounded, fixed-target CX worker transports. Python 2.7/3.

No TCP listener, caller-provided path, shell command or alternate DTS backend.
The Luna PTY pattern matches the existing CX audio coordinator. Service calls and
real activation have been qualified on the CX; see docs/cx-enhancements-prompt.md.
"""
import errno
import json
import os
import select
import socket
import stat
import struct
import subprocess
import sys
import time
from workers import Unavailable, Uncertain

LIMIT = 32768
SOCKETS = dict(privacy='/tmp/lg-tv-privacy/control.sock',
               rakuten='/tmp/plx-remote/control.sock', usb='/tmp/plx-usb-ethernet/control.sock')
ACTIONS = dict(privacy=('status', 'apply'), rakuten=('status', 'enable'), usb=('status', 'apply'),
               dts=('status', 'activate'))
TIMEOUTS = dict(privacy=90, rakuten=4, usb=100)
DTS_MARKER = '/media/developer/apps/usr/palm/applications/com.beb.plxnative/dts-activator-bundled'
DTS_SERVICE = 'com.beb.plxnative.dtsactivator'


def monotonic():
    if hasattr(time, 'monotonic'):
        return time.monotonic()
    # CX Python 2.7 lacks time.monotonic. /proc/uptime is independent of NTP and
    # present on this device. Never substitute its frequently-wrong wall clock.
    with open('/proc/uptime') as source:
        return float(source.read(128).split()[0])


def decode(data):
    def reject(_):
        raise ValueError('non-finite JSON')
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError('duplicate field')
            result[key] = value
        return result
    if len(data) > LIMIT:
        raise Uncertain('oversized reply')
    try:
        result = json.loads(data.decode('utf-8'), object_pairs_hook=unique, parse_constant=reject)
        if not isinstance(result, dict):
            raise ValueError('expected object')
        return result
    except (ValueError, UnicodeError):
        raise Uncertain('invalid reply')


def trusted(path, kind, uid=0):
    info = os.lstat(path)
    if info.st_uid != uid or not kind(info.st_mode) or (not stat.S_ISSOCK(info.st_mode) and info.st_mode & 0o022):
        raise ValueError('untrusted helper path')


def peer_uid(connection):
    # Linux SO_PEERCRED is 17 on the CX. Python 2.7 need not expose its name.
    return struct.unpack('3i', connection.getsockopt(socket.SOL_SOCKET,
                          getattr(socket, 'SO_PEERCRED', 17), 12))[1]


def unix_request(path, action, seconds, uid=0):
    # path/action are supplied only by request() below, never an RPC payload.
    connection = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    deadline = monotonic() + seconds
    try:
        try:
            trusted(os.path.dirname(path), stat.S_ISDIR, uid)
            trusted(path, stat.S_ISSOCK, uid)
            connection.settimeout(seconds)
            connection.connect(path)
            if peer_uid(connection) != uid:
                raise ValueError('unexpected helper owner')
        except (OSError, socket.error, ValueError):
            raise Unavailable('helper unavailable')
        try:
            connection.sendall((action + '\n').encode('ascii'))
            result = b''
            while b'\n' not in result and len(result) <= LIMIT:
                remaining = deadline - monotonic()
                if remaining <= 0:
                    raise Uncertain('reply timeout')
                connection.settimeout(remaining)
                chunk = connection.recv(min(4096, LIMIT + 1 - len(result)))
                if not chunk:
                    raise Uncertain('reply interrupted')
                result += chunk
            if not result.endswith(b'\n'):
                raise Uncertain('reply incomplete')
            return decode(result)
        except (OSError, socket.error, ValueError):
            raise Uncertain('reply unavailable')
    finally:
        connection.close()


def luna_request(method):
    if method not in ACTIONS['dts']:
        raise ValueError('invalid DTS method')
    try:
        trusted(DTS_MARKER, stat.S_ISREG)
        with open(DTS_MARKER, 'rb') as source:
            if source.read(64) != b'cx-04.64.00-v2\n':
                raise ValueError('complete DTS worker not installed')
    except (OSError, ValueError):
        raise Unavailable('complete DTS worker not installed')
    seconds = 130 if method == 'status' else 250
    reply = pty_request(['--luna-client', method], seconds)
    if method == 'status' and isinstance(reply, dict):
        env = reply.get('environment')
        if (isinstance(env, dict) and env.get('schema') == 2 and
                env.get('state') in ('INACTIVE', 'REPAIR_REQUIRED') and
                (type(env.get('preparationProtocol')) is not int or env.get('preparationProtocol') != 1)):
            # A v2 worker without the quiet entry must never fall back to a
            # foreground launch. Already-active audio needs no preparation.
            return dict(returnValue=False, outcomeUnknown=False, environment=dict(
                schema=2, state='REFUSED', code='INCOMPATIBLE', outcomeUnknown=False))
    return reply


def launch_ui():
    # One fixed application, no media parameters and no arbitrary launch API.
    # A SAM acknowledgement is not permission to start the countdown.
    return pty_request(['--launch-ui'], 15)


def pty_request(arguments, seconds):
    # The CX's minimal Python includes this POSIX primitive, not the pty module.
    master, slave = os.openpty()
    child = None
    try:
        # Start a fresh interpreter to claim the PTY. preexec_fn in the daemon's
        # worker thread can deadlock on inherited Python locks after fork.
        command = [sys.executable, os.path.abspath(__file__)] + arguments
        try:
            child = subprocess.Popen(command, stdin=slave, stdout=slave, stderr=slave,
                                     close_fds=True)
        except OSError:
            raise Unavailable('service caller unavailable')
        os.close(slave); slave = None
        output = b''
        deadline = monotonic() + seconds + 2
        while monotonic() < deadline and len(output) <= LIMIT:
            ready, _, _ = select.select([master], [], [], 0.1)
            if ready:
                try:
                    chunk = os.read(master, min(4096, LIMIT + 1 - len(output)))
                except OSError as error:
                    if error.errno == errno.EIO:
                        break  # PTY child closed; parse its complete output below.
                    raise Uncertain('service read failed')
                if not chunk:
                    break
                output += chunk
            elif child.poll() is not None:
                break
        if child.poll() is None:
            # A valid-looking prefix before a hung client exits is insufficient.
            end = monotonic() + 0.2
            while child.poll() is None and monotonic() < end:
                time.sleep(0.01)
        if child.poll() != 0:
            raise Uncertain('service call incomplete')
        return decode(output.strip())
    finally:
        if slave is not None:
            os.close(slave)
        os.close(master)
        if child is not None:
            if child.poll() is None:
                child.terminate()
                end = monotonic() + 1
                while child.poll() is None and monotonic() < end:
                    time.sleep(0.02)
                if child.poll() is None:
                    child.kill()
            child.wait()


def request(feature, action):
    if feature not in ACTIONS or action not in ACTIONS[feature]:
        raise ValueError('invalid helper request')
    if feature == 'dts':
        return luna_request(action)
    return unix_request(SOCKETS[feature], action, TIMEOUTS[feature])


def luna_client(method):
    if method not in ACTIONS['dts']:
        raise ValueError('invalid DTS method')
    seconds = 130 if method == 'status' else 250
    wire_method = 'activateQuietly' if method == 'activate' else method
    exec_luna('luna://' + DTS_SERVICE + '/' + wire_method, '{}', seconds)


def launch_ui_client():
    exec_luna('luna://com.webos.applicationManager/launch',
              '{"id":"nz.jhm.tvenhancements"}', 15)


def exec_luna(uri, payload, seconds):
    # Internal constants only; neither the socket RPC nor CLI accepts a URI.
    import fcntl
    import termios
    os.setsid()
    fcntl.ioctl(0, termios.TIOCSCTTY, 0)
    command = ['/usr/bin/luna-send', '-n', '1', '-w', str(seconds * 1000),
               uri, payload]
    os.execv(command[0], command)


if __name__ == '__main__':
    if sys.argv[1:] == ['--launch-ui']:
        launch_ui_client()
    elif len(sys.argv) == 3 and sys.argv[1] == '--luna-client':
        luna_client(sys.argv[2])
    else:
        raise SystemExit('fixed internal Luna client only')
