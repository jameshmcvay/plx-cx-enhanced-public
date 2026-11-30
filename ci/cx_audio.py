# -*- coding: utf-8 -*-
"""Complete, explicit CX audio operation. Python 2.7 on TV; host tests inject Ops.

The pinned legacy worker owns privilege acquisition and the one-attempt DSP boundary.
This adapter never retries that boundary. Only the app's reversible views are repairable.
"""
from __future__ import print_function
import hashlib
import json
import os
import stat
import sys

SCHEMA = 2
APP_ID = 'com.beb.plxnative'
ARC_SHA = 'bbefbf710e3a603dbaf637d60c11e4515eadbe2389d5465f4031f197e3af3e48'
LIB = '/usr/lib/liblxa.so.2.0.0'
GST = '/usr/lib/gstreamer-1.0'
REG = '/mnt/lg/flash/data/gst_1_0_registry.arm.bin'
BASE = '/tmp/plx-cx-audio'
JAIL = '/var/palm/jail/' + APP_ID
SERVICE = '/media/developer/apps/usr/palm/services/' + APP_ID + '.dtsactivator'
CLIENT = '/media/developer/apps/usr/palm/applications/' + APP_ID + '/plxnative'
PREPARATION_PROTOCOL = b'PLX_AUDIO_PREPARATION_V1\x00'


class Refusal(Exception):
    def __init__(self, code):
        self.code = code
        Exception.__init__(self, code)


def result(state, code=None, unknown=False):
    return dict(schema=SCHEMA, state=state, code=code, outcomeUnknown=unknown)


def run(action, ops):
    """Deterministic ordering, with a distinct failure boundary for each operation."""
    phase = 'inspect'
    closed = False
    quiet = action == 'activateQuietly'
    try:
        host, views = ops.inspect()
        if host not in ('ACTIVE', 'INACTIVE'):
            raise Refusal('RESTART_REQUIRED')
        state = 'ACTIVE' if host == 'ACTIVE' and views else ('REPAIR_REQUIRED' if host == 'ACTIVE' else 'INACTIVE')
        if action == 'status' or state == 'ACTIVE':
            return result(state)
        if action not in ('activate', 'activateQuietly'):
            raise Refusal('PREFLIGHT_FAILED')
        phase = 'preflight'
        ops.preflight()
        phase = 'close'
        ops.close_client()
        closed = True
        phase = 'idle'
        ops.check_idle()
        if host == 'INACTIVE':
            phase = 'hardware'
            ops.activate_host()
        phase = 'views'
        ops.apply_views()
        ops.verify_views()
        ops.publish_ready()
        phase = 'launch'
        ops.launch_client()
        closed = False
        phase = 'views'
        ops.verify_views()
        if quiet:
            phase = 'launch'
            ops.finish_preparation()
        return result('ACTIVE')
    except Exception as error:
        if phase == 'hardware':
            code, unknown = 'RESTART_REQUIRED', True
        elif isinstance(error, Refusal):
            code, unknown = error.code, error.code == 'RESTART_REQUIRED'
        else:
            code = {'views': 'REPAIR_REQUIRED', 'launch': 'APP_REOPEN_REQUIRED',
                    'idle': 'IDLE_REQUIRED'}.get(phase, 'PREFLIGHT_FAILED')
            unknown = False
        # Do not relaunch following an uncertain DSP operation. The receipt prohibits retry.
        if quiet:
            try:
                ops.finish_preparation()
            except Exception:
                if not unknown:
                    code = 'APP_REOPEN_REQUIRED'
        elif closed and not unknown:
            try:
                ops.launch_client()
            except Exception:
                code = 'APP_REOPEN_REQUIRED'
        return result('REFUSED', code, unknown)


def require(ok, code='PREFLIGHT_FAILED'):
    if not ok:
        raise Refusal(code)


def digest(path):
    h = hashlib.sha256()
    with open(path, 'rb') as source:
        while True:
            block = source.read(65536)
            if not block:
                break
            h.update(block)
    return h.hexdigest()


def mount_lines(path):
    with open('/proc/1/mounts') as source:
        return [line for line in source if line.split()[1] == path]


def same_file(a, b):
    x, y = os.stat(a), os.stat(b)
    return (x.st_dev, x.st_ino) == (y.st_dev, y.st_ino)


def atomic_json(path, value):
    temporary = path + '.new'
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644)
    try:
        os.fchmod(fd, 0o644)
        with os.fdopen(fd, 'w') as target:
            json.dump(value, target, sort_keys=True)
            target.flush()
            os.fsync(target.fileno())
        os.rename(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def bind_transaction(pairs, mount, unmount, verify):
    """Roll back only binds installed by this transaction, in reverse order."""
    installed = []
    try:
        for source, target in pairs:
            mount(source, target)
            installed.append((source, target))
            verify(source, target)
    except Exception:
        for source, target in reversed(installed):
            verify(source, target)
            unmount(target)
        raise


def prepare_registry_target():
    """Seed a fresh app jail's cache before crossing the DSP boundary.

    SAM creates the jail directories, but a pre-SDL preparation launch does not
    run GStreamer and therefore need not create its registry. Preserve any
    existing regular cache; never replace one or follow a jail symlink.
    """
    import errno
    target = JAIL + REG
    parent = os.path.dirname(target)
    require(os.path.realpath(parent) == parent and os.path.isdir(parent), 'INCOMPATIBLE')
    if os.path.lexists(target):
        require(stat.S_ISREG(os.lstat(target).st_mode), 'INCOMPATIBLE')
        return
    source_fd = os.open(REG, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(source_fd, 'rb') as source:
        require(stat.S_ISREG(os.fstat(source.fileno()).st_mode), 'INCOMPATIBLE')
        payload = source.read()
    require(bool(payload), 'INCOMPATIBLE')
    try:
        fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644)
    except OSError as error:
        if error.errno != errno.EEXIST:
            raise
        require(stat.S_ISREG(os.lstat(target).st_mode), 'INCOMPATIBLE')
        return
    with os.fdopen(fd, 'wb') as destination:
        os.fchmod(destination.fileno(), 0o644)
        destination.write(payload)
        destination.flush()
        os.fsync(destination.fileno())


class DeviceOps:
    def __init__(self, worker, activation, environment, quiet=False):
        self.worker, self.activation, self.environment = worker, activation, environment
        self.manifest = activation.verify_bundle()
        self.pairs = [(BASE + '/arc.so', JAIL + LIB), (BASE + '/plugins', JAIL + GST),
                      (BASE + '/registry.bin', JAIL + REG)]
        self.host = None
        self.closed = False
        self.quiet = quiet
        self.preparation_pids = set()

    def inspect(self):
        # Rooted worker has already checked firmware and read every pinned kernel site.
        try:
            answer = self.activation.activate('status', self.environment['kernelSites'])
        except Exception:
            raise Refusal('RESTART_REQUIRED')
        self.host = answer['state']
        ready = False
        if self.host == 'ACTIVE':
            try:
                self.verify_views()
                with open(BASE + '/ready.json') as source:
                    ready = json.load(source) == self.ready_record()
            except (IOError, OSError, Refusal, ValueError):
                pass
        return self.host, ready

    def app_pids(self):
        import glob
        matches = []
        for path in glob.glob('/proc/[0-9]*/exe'):
            try:
                if os.readlink(path).endswith('/' + APP_ID + '/plxnative'):
                    matches.append(int(path.split('/')[2]))
            except OSError:
                pass
        return matches

    def preflight(self):
        if self.quiet:
            # An old native client ignores launch parameters and opens a window.
            # This marker belongs to our own bounded pre-SDL entry, not firmware.
            require(client_supports_preparation(CLIENT), 'INCOMPATIBLE')
            require(not self.app_pids(), 'IDLE_REQUIRED')
        # Refuse other apps' active decoders; only our app may be closed by this operation.
        import glob
        owned = self.app_pids()
        for path in glob.glob('/proc/[0-9]*/maps'):
            try:
                maps = open(path).read()
            except IOError:
                continue
            if 'libgstlxaudiodec' in maps or 'libgstlxaudiosink' in maps:
                require(int(path.split('/')[2]) in owned, 'IDLE_REQUIRED')
        self.activation.check_venc()
        require(digest(SERVICE + '/bundle/plx_arc.so') == ARC_SHA, 'INCOMPATIBLE')
        if os.path.lexists(BASE):
            info = os.lstat(BASE)
            require(stat.S_ISDIR(info.st_mode) and info.st_uid == 0 and not info.st_mode & 0o022)
            # An interrupted, unrecorded staging directory is not safe to guess about.
            require(os.path.isfile(BASE + '/views.json'), 'RESTART_REQUIRED')
        # A fresh jail must exist before inspecting/replacing its views. Launch only our
        # app, without keys or media parameters; it will be closed before any audio write.
        if not os.path.isfile(JAIL + LIB):
            self.launch_client()
        require(os.path.isfile(JAIL + LIB))
        prepare_registry_target()

    def luna(self, method):
        # Fixed target and methods, PTY required by this firmware; no caller shell input.
        import select
        import fcntl
        import termios
        import subprocess
        import time
        # CX Python omits the optional pty module; os.openpty is available.
        master, slave = os.openpty()
        payload = {'id': APP_ID}
        if method == 'launch' and getattr(self, 'quiet', False):
            payload.update(params={'plxAudioPreparationV1': True}, preload='full',
                           noSplash=True, spinner=False)
        command = ['/usr/bin/luna-send', '-n', '1', '-w', '10000',
                   'luna://com.webos.applicationManager/' + method, json.dumps(payload)]
        def own_terminal():
            os.setsid()
            fcntl.ioctl(0, termios.TIOCSCTTY, 0)
        child = subprocess.Popen(command, stdin=slave, stdout=slave, stderr=slave, close_fds=True,
                                 preexec_fn=own_terminal)
        os.close(slave)
        output = b''
        deadline = time.time() + 12
        try:
            while time.time() < deadline and len(output) < 16384:
                readable, _, _ = select.select([master], [], [], 0.1)
                if readable:
                    try:
                        chunk = os.read(master, 4096)
                    except OSError:
                        break
                    if not chunk:
                        break
                    output += chunk
                if child.poll() is not None:
                    break
            for line in output.decode('utf-8', 'replace').splitlines():
                try:
                    if json.loads(line).get('returnValue') is True:
                        return
                except ValueError:
                    pass
            raise Refusal('APP_REOPEN_REQUIRED' if method == 'launch' else 'IDLE_REQUIRED')
        finally:
            os.close(master)
            if child.poll() is None:
                child.terminate()
            child.wait()

    def wait_client(self, running):
        import time
        for _ in range(100):
            if bool(self.app_pids()) == running and (not running or os.path.isfile(JAIL + LIB)):
                return
            time.sleep(0.1)
        raise Refusal('APP_REOPEN_REQUIRED' if running else 'IDLE_REQUIRED')

    def close_client(self):
        running = set(self.app_pids())
        if running:
            if self.quiet:
                require(running.issubset(self.preparation_pids) and
                        all(preparation_process(pid) for pid in running), 'IDLE_REQUIRED')
            self.luna('closeByAppId')
            self.wait_client(False)
        self.closed = True

    def check_idle(self):
        try:
            self.activation.check_idle()
        except Exception:
            raise Refusal('IDLE_REQUIRED')
        require(not self.app_pids(), 'IDLE_REQUIRED')

    def activate_host(self):
        answer = self.activation.activate('activate', self.environment['kernelSites'])
        require(answer.get('state') == 'ACTIVE', 'RESTART_REQUIRED')

    def check_bound(self, source, target):
        require(len(mount_lines(target)) == 1 and same_file(source, target), 'REPAIR_REQUIRED')

    def verify_views(self):
        for source, target in self.pairs:
            self.check_bound(source, target)
        require(digest(JAIL + LIB) == ARC_SHA, 'REPAIR_REQUIRED')
        for name, expected in self.manifest['active_plugins'].items():
            require(digest(JAIL + GST + '/' + name) == expected, 'REPAIR_REQUIRED')
        require(digest(JAIL + REG) == digest(REG), 'REPAIR_REQUIRED')
        names = ['liblxa.so.2.0.0'] + list(self.manifest['active_plugins'])
        for pid in self.app_pids():
            with open('/proc/%d/maps' % pid) as source:
                for line in source:
                    fields = line.split()
                    if len(fields) < 6 or os.path.basename(fields[5]) not in names:
                        continue
                    name = os.path.basename(fields[5])
                    path = JAIL + LIB if name == 'liblxa.so.2.0.0' else JAIL + GST + '/' + name
                    info = os.stat(path)
                    major, minor = [int(v, 16) for v in fields[3].split(':')]
                    require(len(fields) == 6 and int(fields[4]) == info.st_ino and
                            os.makedev(major, minor) == info.st_dev, 'REPAIR_REQUIRED')

    def apply_views(self):
        import shutil
        import subprocess
        # A journal binds rollback to the actual original files, not a boot UUID or an
        # old experiment's registry hash. Reuse never stacks or adopts unknown mounts.
        if not os.path.lexists(BASE):
            os.mkdir(BASE, 0o755)
            os.chmod(BASE, 0o755)
        journal_path = BASE + '/views.json'
        if os.path.exists(journal_path):
            with open(journal_path) as source:
                journal = json.load(source)
            require(journal.get('schema') == SCHEMA and journal.get('target') == APP_ID, 'RESTART_REQUIRED')
            for source, target in reversed(self.pairs):
                if mount_lines(target):
                    self.check_bound(source, target)
                    subprocess.check_call(['/bin/umount', target])
            require(digest(JAIL + LIB) == journal['original_library'], 'RESTART_REQUIRED')
            require(digest(JAIL + REG) == journal['original_registry'], 'RESTART_REQUIRED')
        else:
            require(all(not mount_lines(target) for _, target in self.pairs), 'RESTART_REQUIRED')
            require(digest(JAIL + LIB) == self.activation.STOCK_SHA, 'INCOMPATIBLE')
            for name, expected in self.manifest['stock_plugins'].items():
                require(digest(JAIL + GST + '/' + name) == expected, 'INCOMPATIBLE')
            require(not os.path.exists(JAIL + GST + '/libgstdtsparse.so'), 'INCOMPATIBLE')
            journal = dict(schema=SCHEMA, target=APP_ID, original_library=digest(JAIL + LIB),
                           original_registry=digest(JAIL + REG))
            atomic_json(journal_path, journal)
        if os.path.exists(BASE + '/ready.json'):
            os.unlink(BASE + '/ready.json')
        # Staging lives in a root-owned directory. Files are replaced, never overwritten
        # beneath a mapped inode. Plugin copies stay in RAM and preserve their mtimes.
        for name in ('arc.so', 'registry.bin'):
            path = BASE + '/' + name
            if os.path.lexists(path):
                require(stat.S_ISREG(os.lstat(path).st_mode), 'RESTART_REQUIRED')
                os.unlink(path)
        if os.path.lexists(BASE + '/plugins'):
            require(stat.S_ISDIR(os.lstat(BASE + '/plugins').st_mode), 'RESTART_REQUIRED')
            shutil.rmtree(BASE + '/plugins')
        shutil.copy2(SERVICE + '/bundle/plx_arc.so', BASE + '/arc.so')
        shutil.copytree('/tmp/gstshadow', BASE + '/plugins', symlinks=True)
        shutil.copy2(REG, BASE + '/registry.bin')
        os.chmod(BASE + '/registry.bin', 0o644)
        require(digest(BASE + '/arc.so') == ARC_SHA)
        for name, expected in self.manifest['active_plugins'].items():
            require(digest(BASE + '/plugins/' + name) == expected)
        raw = open(BASE + '/registry.bin', 'rb').read()
        require(b'dts_audiodec' in raw and b'dcaparse' in raw)
        bind_transaction(self.pairs,
                         lambda src, dst: subprocess.check_call(['/bin/mount', '--bind', src, dst]),
                         lambda dst: subprocess.check_call(['/bin/umount', dst]), self.check_bound)

    def ready_record(self):
        return dict(schema=SCHEMA, target=APP_ID, firmware='04.64.00',
                    registry_sha256=digest(REG), arc_sha256=ARC_SHA,
                    plugins=self.manifest['active_plugins'])

    def publish_ready(self):
        atomic_json(BASE + '/ready.json', self.ready_record())

    def launch_client(self):
        try:
            self.luna('launch')
            self.wait_client(True)
        finally:
            if self.quiet:
                for pid in self.app_pids():
                    if preparation_process(pid):
                        self.preparation_pids.add(pid)
        if self.quiet:
            running = set(self.app_pids())
            require(running and running.issubset(self.preparation_pids), 'APP_REOPEN_REQUIRED')

    def finish_preparation(self):
        # Never close a normal Plx session the user opened during preparation.
        running = set(self.app_pids())
        if not running or not self.preparation_pids:
            return
        require(running.issubset(self.preparation_pids) and
                all(preparation_process(pid) for pid in running), 'IDLE_REQUIRED')
        self.close_client()


def client_supports_preparation(path):
    with open(path, 'rb') as source:
        tail = b''
        while True:
            block = source.read(65536)
            if not block:
                return False
            if PREPARATION_PROTOCOL in tail + block:
                return True
            tail = block[-len(PREPARATION_PROTOCOL):]


def preparation_process(pid):
    try:
        with open('/proc/%d/cmdline' % pid, 'rb') as source:
            parts = source.read(8192).split(b'\x00')
        if len(parts) != 3 or parts[-1] != b'':
            return False
        params = json.loads(parts[1])
        return params.get('parameters', params).get('plxAudioPreparationV1') is True
    except (IOError, ValueError, AttributeError):
        return False


def main():
    require(sys.argv[1:] in (['--status'], ['--activate'], ['--activateQuietly']))
    # Imported only on the TV entry point. Unit tests never load the rooting worker.
    import app_worker
    import activation
    try:
        environment = app_worker.worker('--status')
        answer = run(sys.argv[1][2:], DeviceOps(app_worker, activation, environment,
                                             quiet=sys.argv[1] == '--activateQuietly'))
        if sys.argv[1] == '--status':
            answer['preparationProtocol'] = 1 if client_supports_preparation(CLIENT) else 0
    except Exception:
        answer = result('REFUSED', 'PREFLIGHT_FAILED')
    print(json.dumps(answer, sort_keys=True))
    return 0 if answer['state'] != 'REFUSED' else 1


if __name__ == '__main__':
    sys.exit(main())
