#!/usr/bin/env python
"""Reversible CX companion installation. Fixed paths; Python 2.7/3.

Installation provisions controllers, not enhancements. Automatic application
defaults off. Uninstall restores the exact startup script, native bus roles and Rakuten boot policy;
temporary hardware/service effects remain until the next full boot.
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
from transport import decode, peer_uid, trusted, unix_request, SOCKETS, DTS_MARKER
from workers import Unavailable, classify
import native_roles

DEST = '/var/lib/plx-tv-enhancements'
BASE = '/tmp/plx-tv-enhancements'
PRIVACY = '/tmp/lg-tv-privacy'
STARTUP = '/var/lib/webosbrew/startup.sh'
REVIEWED = 'e3efaec45e2504ba5149cf00b6ff6fa3a6536ea22ffca0245a3e24f1310d42c1'
FILES = ('coordinator.py', 'store.py', 'runtime.py', 'workers.py', 'transport.py',
         'daemon.py', 'install.py', 'native_roles.py', 'start.sh', 'privacy.py', 'bridge')
HOOK = ('[ ! -x /var/lib/plx-tv-enhancements/start.sh ] || '
        '(/bin/sh /var/lib/plx-tv-enhancements/start.sh || :) '
        '</dev/null >>/tmp/plx-tv-enhancements-boot.log 2>&1 9>&- &')
OWNER = 0


def read(path):
    with open(path, 'rb') as source:
        return source.read()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def safe(path, directory=False):
    trusted(path, stat.S_ISDIR if directory else stat.S_ISREG, OWNER)


def directory(path, mode=0o700, group=None):
    try:
        os.mkdir(path, mode)
    except OSError as error:
        if error.errno != errno.EEXIST:
            raise
    safe(path, True)
    if group is not None:
        os.chown(path, OWNER, group)
    os.chmod(path, mode)


def atomic(path, data, mode=0o600):
    safe(os.path.dirname(path), True)
    if os.path.lexists(path):
        safe(path)
    temporary = path + '.' + uuid.uuid4().hex
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, mode)
    try:
        os.fchmod(fd, mode)
        with os.fdopen(fd, 'wb') as target:
            target.write(data); target.flush(); os.fsync(target.fileno())
        os.rename(temporary, path)
        parent = os.open(os.path.dirname(path), os.O_RDONLY)
        try:
            os.fsync(parent)
        finally:
            os.close(parent)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def save(path, value):
    atomic(path, json.dumps(value, sort_keys=True).encode('ascii'))


def load(path):
    safe(path)
    return json.loads(read(path))


def reload_native_roles():
    # The CX's own ls-control subscribes to configScanComplete before SIGHUP and
    # waits for the rescan. Bound it and check a completion marker because script
    # does not consistently propagate its child's exit status on this firmware.
    command = '/usr/sbin/ls-control scan-services; result=$?; echo PLX_ROLE_RELOAD:$result'
    with open(os.devnull, 'rb') as null:
        result = subprocess.check_output(['/usr/bin/timeout', '-t', '20', '/usr/bin/script',
                                          '-qc', command, '/dev/null'], stdin=null)
    lines = result.splitlines()
    if (b'PLX_ROLE_RELOAD:0' not in lines or
            b'telling hub to reload setting and rescan all directories' not in lines):
        raise ValueError('native role reload was not confirmed')


def native_policy():
    return native_roles.Policy(DEST, read, atomic, safe, reload_native_roles)


def extend(original):
    if digest(original) != REVIEWED:
        raise ValueError('SSH startup differs from reviewed version')
    lines, count = [], 0
    for line in original.decode('ascii').splitlines():
        lines.append(line)
        if line.strip() == 'touch /tmp/webosbrew_startup':
            lines.append(line[:len(line)-len(line.lstrip())] + HOOK)
            count += 1
    if count != 2:
        raise ValueError('expected both SSH success paths')
    return ('\n'.join(lines) + '\n').encode('ascii')


def verify_package(source):
    safe(source, True); safe(source + '/manifest.sha256')
    entries = {}
    for line in read(source + '/manifest.sha256').decode('ascii').splitlines():
        value, name = line.split('  ', 1)
        if name not in FILES or name in entries or len(value) != 64:
            raise ValueError('invalid companion manifest')
        safe(source + '/' + name)
        if digest(read(source + '/' + name)) != value:
            raise ValueError('companion checksum mismatch: ' + name)
        entries[name] = value
    if set(entries) != set(FILES):
        raise ValueError('incomplete companion')
    return entries


def remote_policy(action='status'):
    if action not in ('status', 'auto-on', 'auto-off'):
        raise ValueError('invalid boot policy action')
    result = unix_request(SOCKETS['rakuten'], action, 4)
    if result.get('returnValue') is not True or result.get('version') != 1 or type(result.get('autostart')) is not bool:
        raise ValueError('Rakuten controller unavailable')
    if action != 'status' and result['autostart'] != (action == 'auto-on'):
        raise ValueError('Rakuten boot policy was not saved')
    return result['autostart']


def verify_existing(path, payload):
    # webOS resets developer-package modes to 0777 at boot. Bytes and ownership
    # still have to match before we replace our fixed packaged files.
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    try:
        info = os.fstat(fd)
        if info.st_uid != OWNER or not stat.S_ISREG(info.st_mode) or info.st_size != len(payload):
            raise ValueError('unexpected packaged file')
        with os.fdopen(fd, 'rb') as source:
            fd = None
            if source.read(len(payload) + 1) != payload:
                raise ValueError('packaged bytes differ from protected reference')
        return info
    finally:
        if fd is not None:
            os.close(fd)


def seal_file(path, payload, mode):
    previous = verify_existing(path, payload)
    if stat.S_IMODE(previous.st_mode) == mode:
        return None
    parent = os.path.dirname(path)
    info = os.lstat(parent)
    if info.st_uid != OWNER or not stat.S_ISDIR(info.st_mode):
        raise ValueError('unexpected package directory')
    temporary = path + '.sealed-' + uuid.uuid4().hex
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    try:
        with os.fdopen(fd, 'wb') as target:
            target.write(payload); target.flush(); os.fsync(target.fileno())
            os.fchmod(target.fileno(), mode)
        # Fresh inode: a writer that opened the old 0777 file cannot modify the
        # authenticated executable after this replacement. chmod alone cannot do that.
        os.rename(temporary, path)
        directory_fd = os.open(parent, os.O_RDONLY)
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
        safe(path)
        verify_existing(path, payload)
    finally:
        if os.path.lexists(temporary):
            os.unlink(temporary)
    return previous.st_dev, previous.st_ino


def prepare_package_files(source):
    from daemon import BRIDGE
    old = seal_file(BRIDGE, read(source + '/bridge'), 0o555)
    seal_file(DTS_MARKER, b'cx-04.64.00-v2\n', 0o644)
    if old is None:
        return
    # An already-started LS2 bridge may still execute the replaced inode. Stop
    # only that executable under an app UID so LS2 can start the protected copy.
    for name in os.listdir('/proc'):
        if not name.isdigit():
            continue
        path = '/proc/' + name
        try:
            process, executable = os.stat(path), os.stat(path + '/exe')
            if process.st_uid >= 5000 and (executable.st_dev, executable.st_ino) == old:
                os.kill(int(name), signal.SIGTERM)
        except OSError as error:
            if error.errno != errno.ENOENT and error.errno != errno.ESRCH:
                raise


def preflight(source):
    from daemon import BRIDGE
    verify_existing(BRIDGE, read(source + '/bridge'))
    verify_existing(DTS_MARKER, b'cx-04.64.00-v2\n')
    usb = unix_request(SOCKETS['usb'], 'status', 4)
    if usb.get('version') != 1 or usb.get('scope') != 'boot' or usb.get('state') not in ('ready', 'active', 'restored', 'no_adapter'):
        raise ValueError('USB controller not ready')
    # Retain the existing direct Plx privacy client during migration to the shared
    # service. Root coordinator requests do not depend on this compatibility UID.
    suffix = '/com.beb.plxnative/plxnative'
    identities = set()
    for name in os.listdir('/proc'):
        if not name.isdigit():
            continue
        try:
            if os.readlink('/proc/' + name + '/exe').endswith(suffix):
                identities.add(os.stat('/proc/' + name).st_uid)
        except OSError:
            pass
    if len(identities) != 1 or next(iter(identities)) < 5000:
        raise ValueError('open Plx once to establish its privacy-client identity')
    return next(iter(identities))


def status():
    trusted(BASE, stat.S_ISDIR)
    trusted(BASE + '/control.sock', stat.S_ISSOCK)
    connection = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    connection.settimeout(1)
    try:
        connection.connect(BASE + '/control.sock')
        if peer_uid(connection) != 0:
            raise ValueError('unexpected coordinator owner')
        payload = b'{"method":"status"}'
        connection.sendall(struct.pack('!I', len(payload)) + payload)
        def receive(count):
            data = b''
            while len(data) < count:
                chunk = connection.recv(count-len(data))
                if not chunk:
                    raise ValueError('incomplete coordinator response')
                data += chunk
            return data
        count = struct.unpack('!I', receive(4))[0]
        if not 0 < count <= 32768:
            raise ValueError('oversized coordinator response')
        reply = decode(receive(count))
        if reply.get('returnValue') is not True or reply.get('status', {}).get('schema') != 1:
            raise ValueError('invalid coordinator response')
        return reply['status']
    finally:
        connection.close()


def no_pending_operation():
    # A persistent guard is never discarded by installation or uninstall.
    for path in (DEST + '/state/guard.json', BASE + '/rehearsal/state/guard.json'):
        if os.path.exists(path) and load(path) is not None:
            raise ValueError('resolve the pending enhancement operation first')


def stop_coordinator():
    no_pending_operation()
    pid_path = BASE + '/daemon.pid'
    if not os.path.exists(pid_path):
        if os.path.exists(BASE + '/control.sock'):
            raise ValueError('unowned coordinator socket')
        return
    safe(pid_path); pid = int(read(pid_path))
    if not os.path.exists('/proc/%d' % pid):
        return
    args = read('/proc/%d/cmdline' % pid).split(b'\0')
    expected = [b'/usr/bin/python', b'-B', (DEST + '/daemon.py').encode(), b'']
    rehearsal = [b'/usr/bin/python', b'-B', (BASE + '/daemon.py').encode(), b'--rehearsal', b'']
    if args not in (expected, rehearsal) or os.stat('/proc/%d' % pid).st_uid != 0:
        raise ValueError('coordinator PID belongs to another process')
    current = status()
    if current['phase'] not in ('idle', 'complete', 'skipped', 'failed') or current['restart_required']:
        raise ValueError('coordinator operation must finish before installation changes')
    if (args == rehearsal) != current['rehearsal']:
        raise ValueError('coordinator mode mismatch')
    os.kill(pid, signal.SIGTERM)
    for unused in range(40):
        if not os.path.exists('/proc/%d' % pid):
            # A UI action could have reached dispatch between status and SIGTERM.
            # Never remove an operation guard or proceed with uninstall in that race.
            no_pending_operation()
            return
        time.sleep(.1)
    raise ValueError('coordinator did not stop')


def detached(arguments, log_path):
    if os.path.exists(log_path):
        safe(log_path)
    with open(os.devnull, 'rb') as null, open(log_path, 'ab') as log:
        return subprocess.Popen(arguments, stdin=null, stdout=log, stderr=log,
                                close_fds=True, preexec_fn=os.setsid)


def provision_privacy(app_uid):
    directory(PRIVACY, 0o750, 5000)
    helper, pid_path = PRIVACY + '/helper.py', PRIVACY + '/pid'
    payload = read(DEST + '/privacy.py')
    if os.path.exists(PRIVACY + '/active-transaction'):
        raise ValueError('privacy watchdog recovery is pending')
    if os.path.exists(pid_path):
        safe(pid_path); pid = int(read(pid_path))
        if os.path.exists('/proc/%d' % pid):
            expected = [b'/usr/bin/python', b'-B', helper.encode(), b'serve', b'']
            if read('/proc/%d/cmdline' % pid).split(b'\0') != expected or os.stat('/proc/%d' % pid).st_uid != 0:
                raise ValueError('privacy PID belongs to another process')
            safe(helper)
            if read(helper) != payload or read(PRIVACY + '/app-uid') != str(app_uid).encode():
                raise ValueError('different privacy controller already running')
            return
    if os.path.exists(PRIVACY + '/control.sock'):
        # Never adopt/delete a socket from an earlier manually provisioned helper.
        raise ValueError('existing privacy socket requires inspection')
    atomic(helper, payload)
    atomic(PRIVACY + '/disabled', b'#!/bin/sh\nexit 1\n', 0o555)
    atomic(PRIVACY + '/app-uid', str(app_uid).encode())
    child = detached(['/usr/bin/python', '-B', helper, 'serve'], PRIVACY + '/controller.log')
    atomic(pid_path, str(child.pid).encode())


def start():
    verify_package(DEST)
    receipt = load(DEST + '/receipt.json')
    if digest(read(STARTUP)) != receipt['installed_sha']:
        raise ValueError('startup changed after companion installation')
    native_policy().apply()
    directory(BASE, 0o755)
    directory(BASE + '/runtime')
    directory(DEST + '/state')
    if os.path.exists(BASE + '/daemon.pid'):
        pid = int(read(BASE + '/daemon.pid'))
        if os.path.exists('/proc/%d' % pid):
            current = status()
            if current['rehearsal']:
                raise ValueError('rehearsal controller still running')
            return current
    prepare_package_files(DEST)
    # Existing provider startup scripts are idempotent controllers, not apply calls.
    for path in ('/var/lib/plx-remote/start.sh', '/var/lib/plx-usb-ethernet/start.sh'):
        safe(path)
        subprocess.check_call(['/bin/sh', path], close_fds=True)
    for attempt in range(50):
        try:
            if remote_policy():
                raise ValueError('Rakuten has an independent boot policy enabled')
            break
        except (IOError, OSError, Unavailable):
            if attempt == 49:
                raise
            time.sleep(.1)
    provision_privacy(receipt['app_uid'])
    for attempt in range(50):
        try:
            answer = unix_request(SOCKETS['privacy'], 'status', 4)
            if classify('privacy', answer) not in ('ready', 'active'):
                raise ValueError('privacy controller status unavailable')
            break
        except (IOError, OSError, Unavailable):
            if attempt == 49:
                raise
            time.sleep(.1)
    child = detached(['/usr/bin/python', '-B', DEST + '/daemon.py'], BASE + '/daemon.log')
    atomic(BASE + '/daemon.pid', str(child.pid).encode())
    for unused in range(50):
        if child.poll() is not None:
            raise ValueError('coordinator exited; inspect daemon.log')
        try:
            current = status()
            if current['rehearsal']:
                raise ValueError('unexpected rehearsal controller')
            return current
        except (IOError, OSError):
            time.sleep(.1)
    raise ValueError('coordinator did not become ready')


def install(source):
    entries = verify_package(source)
    safe(os.path.dirname(DEST), True); safe(STARTUP); safe(os.path.dirname(STARTUP), True)
    if os.path.lexists(DEST):
        safe(DEST, True)
        receipt = load(DEST + '/receipt.json')
        if entries != receipt['files'] or verify_package(DEST) != entries:
            raise ValueError('different companion installed; uninstall before replacing it')
        if digest(read(STARTUP)) != receipt['installed_sha']:
            raise ValueError('incomplete/changed installation; preserve its recovery backup')
        return start()
    original = read(STARTUP); updated = extend(original)
    app_uid, previous_auto = preflight(source), remote_policy()
    stop_coordinator()
    directory(DEST)
    receipt = dict(schema=1, original_sha=digest(original), installed_sha=digest(updated),
                   startup_mode=stat.S_IMODE(os.stat(STARTUP).st_mode),
                   previous_remote_auto=previous_auto, app_uid=app_uid, files=entries)
    atomic(DEST + '/startup.before', original)
    save(DEST + '/receipt.json', receipt)
    for name in FILES:
        atomic(DEST + '/' + name, read(source + '/' + name), 0o555 if name == 'bridge' else 0o700 if name == 'start.sh' else 0o600)
    atomic(DEST + '/manifest.sha256', read(source + '/manifest.sha256'))
    native_policy().prepare()
    candidate = DEST + '/startup.candidate'
    atomic(candidate, updated, receipt['startup_mode'])
    subprocess.check_call(['/bin/sh', '-n', candidate])
    try:
        # The saved independent Rakuten policy must be off before our boot hook exists.
        remote_policy('auto-off')
        if digest(read(STARTUP)) != receipt['original_sha']:
            raise ValueError('SSH startup changed during installation')
        atomic(STARTUP, updated, receipt['startup_mode'])
        return start()
    except Exception:
        if digest(read(STARTUP)) == receipt['installed_sha']:
            atomic(STARTUP, original, receipt['startup_mode'])
        try:
            native_policy().restore()
        finally:
            if previous_auto and remote_policy() is False:
                remote_policy('auto-on')
        # Keep the complete receipt/backups. An incomplete installation never erases evidence.
        raise


def uninstall():
    safe(DEST, True); safe(STARTUP)
    receipt = load(DEST + '/receipt.json')
    original = read(DEST + '/startup.before')
    current = digest(read(STARTUP))
    if digest(original) != receipt['original_sha'] or current not in (receipt['installed_sha'], receipt['original_sha']):
        raise ValueError('startup or backup changed; refusing to overwrite later edits')
    expected_auto = False if current == receipt['installed_sha'] else receipt['previous_remote_auto']
    if remote_policy() != expected_auto:
        raise ValueError('Rakuten boot policy changed after installation; preserve the later choice')
    roles = native_policy() if os.path.lexists(DEST + '/native-roles.json') else None
    if roles is not None:
        roles.check()
    elif current != receipt['original_sha']:
        raise ValueError('native role backup missing from installed companion')
    stop_coordinator()
    if digest(read(STARTUP)) != current:
        raise ValueError('startup changed during uninstall')
    if roles is not None:
        roles.restore()
    if current == receipt['installed_sha']:
        atomic(STARTUP, original, receipt['startup_mode'])
    remote_policy('auto-on' if receipt['previous_remote_auto'] else 'auto-off')
    # Preserve preferences, receipts and rollback evidence instead of deleting them.
    archive = DEST + '.removed-' + uuid.uuid4().hex
    os.rename(DEST, archive)
    print('Startup restored. Temporary enhancements clear on full boot. Backup: ' + archive)


def main():
    if os.geteuid() != 0 or sys.platform not in ('linux', 'linux2'):
        raise ValueError('root CX only')
    if len(sys.argv) != 2 or sys.argv[1] not in ('install', 'start', 'status', 'uninstall'):
        raise ValueError('usage: install.py install|start|status|uninstall')
    fd = os.open('/tmp/plx-enhancements-install.lock', os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        info = os.fstat(fd)
        if info.st_uid != 0 or not stat.S_ISREG(info.st_mode) or info.st_mode & 0o077:
            raise ValueError('unsafe installer lock')
        fcntl.fcntl(fd, fcntl.F_SETFD, fcntl.FD_CLOEXEC)
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        action = sys.argv[1]
        if action == 'uninstall':
            uninstall()
        else:
            answer = install(os.path.dirname(os.path.abspath(__file__))) if action == 'install' else start() if action == 'start' else status()
            print(json.dumps(answer, sort_keys=True))
    finally:
        os.close(fd)


if __name__ == '__main__':
    main()
