#!/usr/bin/env python
"""Boot-local CX USB Ethernet identity workaround. Python 2.7 / 3.

A separately installed root controller; starting it never changes networking.
The app can request only status/apply/restore. Existing custom IPv4 routes follow
their interface; no saved network settings or firmware files are edited. An interrupted transaction remains visible
as recovery_required; Restore or a full reboot recovers the original names.
"""
from __future__ import print_function
import copy
import errno
import fcntl
import hashlib
import json
import os
import re
import select
import socket
import stat
import struct
import subprocess
import sys
import time

BASE = '/tmp/plx-usb-ethernet'
SOCKET = BASE + '/control.sock'
APP = 'com.beb.plxnative'
ADAPTER_SHA = '9c55e81fa6f621bec01d06fa6b2e77747662e61c251efbf081b4da164da8611c'
PARKED = 'plxlan0'
INSTALLED = '/var/lib/plx-usb-ethernet'


class Refused(Exception):
    pass


def monotonic_seconds():
    if hasattr(time, 'monotonic'):
        return time.monotonic()
    with open('/proc/uptime') as source:
        return float(source.read(128).split()[0])


def reply(state):
    return dict(version=1, scope='boot', state=state)


def identity(link):
    return dict(index=link['index'], device=link['device'], driver=link['driver'])



def hardware_identity(value):
    """Return a complete physical fingerprint or None; never infer missing fields."""
    try:
        fields = ('vendor', 'product', 'revision', 'serial', 'mac')
        result = dict((key, value[key]) for key in fields)
        if any(not re.match(r'^[0-9a-f]{4}$', result[k]) for k in fields[:3]):
            return None
        serial = result['serial']
        if not 1 <= len(serial) <= 128 or any(ord(c) < 33 or ord(c) > 126 for c in serial):
            return None
        mac = result['mac']
        if (not re.match(r'^(?:[0-9a-f]{2}:){5}[0-9a-f]{2}$', mac) or
                mac == '00:00:00:00:00:00' or int(mac[:2], 16) & 1):
            return None
        return result
    except (KeyError, TypeError, ValueError):
        return None


def read_usb_hardware(device, mac):
    # Network device points at a USB interface; its parent is the USB device.
    # Do not walk arbitrary ancestors and accidentally identify a hub instead.
    parent = os.path.dirname(device)
    try:
        def read(name):
            with open(parent + '/' + name) as source:
                return source.read(256).strip()
        return hardware_identity(dict(vendor=read('idVendor'), product=read('idProduct'),
            revision=read('bcdDevice'), serial=read('serial'), mac=mac))
    except (IOError, OSError):
        return None


def qualified_cdc(identity_value, hardware):
    """Only the observed CX port/configuration and AX88179A revision qualify."""
    fingerprint = hardware_identity(hardware)
    return bool(fingerprint and identity_value.get('driver') == 'cdc_ncm' and
                identity_value.get('device', '').endswith('/usb4/4-1/4-1:2.0') and
                all(fingerprint[k] == v for k, v in
                    (('vendor', '0b95'), ('product', '1790'), ('revision', '0200'))))


def ipv4(value, prefix=False):
    parts = value.split('/')
    if len(parts) > (2 if prefix else 1): return False
    if len(parts) == 2 and (not parts[1].isdigit() or not 0 <= int(parts[1]) <= 32): return False
    octets = parts[0].split('.')
    return len(octets) == 4 and all(v.isdigit() and 0 <= int(v) <= 255 for v in octets)


def route_for(route, name):
    if not re.match(r'^(eth[0-9]+|usb[0-9]+|plxlan0)\Z', name):
        raise Refused('unsupported')
    if not route or not ipv4(route[0], True) or len(route) % 2 != 1:
        raise Refused('unsupported')
    seen = set()
    for key, value in zip(route[1::2], route[2::2]):
        if key in seen: raise Refused('unsupported')
        seen.add(key)
        valid = ((key in ('via', 'src') and ipv4(value)) or
                 (key == 'dev' and re.match(r'^(eth[0-9]+|usb[0-9]+|plxlan0)\Z', value)) or
                 (key == 'scope' and value in ('link', 'global', 'host')) or
                 (key == 'proto' and value in ('boot', 'static')) or
                 (key == 'metric' and value.isdigit() and int(value) <= 4294967295))
        if not valid: raise Refused('unsupported')
    if 'dev' not in seen: raise Refused('unsupported')
    result = list(route); result[result.index('dev') + 1] = name
    return result


def custom_routes(output, name, family=4):
    result = []
    for line in output.splitlines():
        route = line.split()
        if not route: continue
        # ConnMan owns the default route, connected prefixes and router advertisements.
        if route[0] == 'default' or any(route[i:i+2] in (['proto', 'kernel'], ['proto', 'dhcp'], ['proto', 'ra']) for i in range(len(route)-1)):
            continue
        # The pinned CX prints its automatic multicast route without a proto tag.
        if family == 6 and route == ['ff00::/8', 'metric', '256', 'pref', 'medium']:
            continue
        if family != 4: raise Refused('unsupported')
        # Observed during carrier recovery: this is kernel status, not route config.
        if route[-1] == 'linkdown': route = route[:-1]
        # `ip route show dev NAME` on this firmware omits the filtered device.
        if 'dev' not in route: route[1:1] = ['dev', name]
        result.append(route_for(route, name))
    if len(result) > 16: raise Refused('unsupported')
    return result


def find(links, saved):
    matches = [v for v in links.values() if identity(v) == saved['identity']]
    if len(matches) != 1:
        raise Refused('recovery_required')
    return matches[0]


class Controller(object):
    def __init__(self, ops):
        self.ops = ops

    def plan(self):
        if not self.ops.compatible():
            raise Refused('unsupported')
        links = self.ops.links()
        built = links.get('eth0')
        if not built or built['usb'] or not built['builtin'] or PARKED in links:
            raise Refused('conflict')
        candidates = [v for v in links.values() if v['usb'] and not v['wireless']]
        if not candidates:
            raise Refused('no_adapter')
        if len(candidates) != 1:
            raise Refused('conflict')
        usb = candidates[0]
        cdc = (getattr(self.ops, 'allow_cdc_remap', False) and
               qualified_cdc(identity(usb), usb.get('hardware')))
        if usb['driver'] != 'ax88179_178a' and not cdc:
            raise Refused('unsupported')
        names = r'^usb[0-9]+\Z' if cdc else r'^eth[1-9][0-9]*\Z'
        if not re.match(names, usb['name']) or built['carrier']:
            raise Refused('conflict')
        if not usb['up'] or not usb['carrier']:
            raise Refused('no_adapter')
        def save(v):
            return dict(name=v['name'], up=v['up'], identity=identity(v), routes=self.ops.routes(v['name']))
        record = dict(version=1, phase='applying', builtin=save(built), usb=save(usb))
        hardware = hardware_identity(usb.get('hardware'))
        if hardware is not None:
            record['usb']['hardware'] = hardware
        return record

    def status(self):
        record = self.ops.load()
        if record is None:
            try:
                self.plan()
                return reply('ready')
            except Refused as error:
                return reply(str(error))
        try:
            links = self.ops.links()
            built, usb = find(links, record['builtin']), find(links, record['usb'])
            if (record['phase'] == 'active' and built['name'] == PARKED and
                    usb['name'] == 'eth0' and usb['up'] and usb['carrier'] and
                    self.ops.routes_match(record['usb'], 'eth0') and
                    self.ops.routes_match(record['builtin'], PARKED)):
                return reply('active')
        except (Refused, KeyError):
            pass
        return reply('recovery_required')

    def recovery_plan(self, record):
        """Rebind only an already-restored topology; never rename or replay routes."""
        if record['phase'] != 'active' or not self.ops.compatible():
            raise Refused('recovery_required')
        hardware = hardware_identity(record['usb'].get('hardware'))
        if hardware is None:
            raise Refused('recovery_required')  # Legacy receipts cannot gain provenance later.
        links = self.ops.links()
        built = find(links, record['builtin'])
        candidates = [v for v in links.values() if v['usb'] and not v['wireless']]
        if len(candidates) != 1:
            raise Refused('recovery_required')
        usb = candidates[0]
        old = record['usb']['identity']
        if (built['name'] != PARKED or not built['builtin'] or built['usb'] or
                built['carrier'] or built['up'] != record['builtin']['up'] or
                usb['name'] != 'eth0' or usb['driver'] != 'ax88179_178a' or
                not usb['up'] or not usb['carrier'] or usb['device'] != old['device'] or
                usb['driver'] != old['driver'] or
                hardware_identity(usb.get('hardware')) != hardware or
                record['usb']['name'] in links or
                any(v['index'] == old['index'] for v in links.values())):
            raise Refused('recovery_required')
        if (not self.ops.routes_match(record['usb'], 'eth0') or
                not self.ops.routes_match(record['builtin'], PARKED)):
            raise Refused('recovery_required')
        updated = copy.deepcopy(record)
        updated['usb']['identity'] = identity(usb)
        return updated

    def recover(self):
        record = self.ops.load()
        if record is None:
            return self.status()
        # Unchanged active identities require no receipt mutation.
        if self.status()['state'] == 'active':
            return reply('active')
        planned = self.recovery_plan(record)
        if self.recovery_plan(record) != planned:
            raise Refused('recovery_required')
        self.ops.save(planned)
        # A later replug still fails the normal strict identity check.
        return self.status()

    def move(self, saved, target):
        links = self.ops.links()
        link = find(links, saved)
        if link['name'] == target:
            return
        if target in links:
            raise Refused('recovery_required')
        self.ops.set_up(link['name'], False)
        # Re-identify after bringing it down: unplug/replug must not select a replacement.
        current = find(self.ops.links(), saved)
        self.ops.rename(current['name'], target)

    def restore(self):
        record = self.ops.load()
        if record is None:
            return self.status()
        # Check both identities and destinations before changing either one.
        links = self.ops.links()
        built, usb = find(links, record['builtin']), find(links, record['usb'])
        if built['name'] not in ('eth0', PARKED) or usb['name'] not in ('eth0', record['usb']['name']):
            raise Refused('recovery_required')
        for target, allowed in [(record['usb']['name'], usb), ('eth0', built if usb['name'] != 'eth0' else usb)]:
            if target in links and links[target]['index'] != allowed['index']:
                raise Refused('recovery_required')
        self.move(record['usb'], record['usb']['name'])
        self.move(record['builtin'], 'eth0')
        for saved in (record['builtin'], record['usb']):
            link = find(self.ops.links(), saved)
            self.ops.set_up(link['name'], saved['up'])
        # Verify identities/names/admin flags, not internet access or DHCP persistence.
        links = self.ops.links()
        for saved in (record['builtin'], record['usb']):
            link = find(links, saved)
            if link['name'] != saved['name'] or link['up'] != saved['up']:
                raise Refused('recovery_required')
            self.ops.restore_routes(saved, saved['name'])
        # Route restoration can wait for network-manager convergence. Re-identify
        # after that I/O, before releasing the journal's authority over devices.
        links = self.ops.links()
        for saved in (record['builtin'], record['usb']):
            link = find(links, saved)
            if (link['name'] != saved['name'] or link['up'] != saved['up'] or
                    not self.ops.routes_match(saved, saved['name'])):
                raise Refused('recovery_required')
        self.ops.clear()
        return reply('restored')

    def apply(self):
        existing = self.ops.load()
        if existing is not None:
            if self.status()['state'] == 'active':
                return reply('active')
            raise Refused('recovery_required')
        record = self.plan()
        self.ops.save(record)  # durable intent before the first interface change
        try:
            self.move(record['builtin'], PARKED)
            self.move(record['usb'], 'eth0')
            self.ops.set_up(PARKED, record['builtin']['up'])
            self.ops.set_up('eth0', True)
            if not self.ops.wait_ready('eth0'):
                raise Refused('failed')
            # Never declare success if either interface was replaced during the operation.
            links = self.ops.links()
            if find(links, record['usb'])['name'] != 'eth0' or find(links, record['builtin'])['name'] != PARKED:
                raise Refused('failed')
            self.ops.restore_routes(record['builtin'], PARKED)
            self.ops.restore_routes(record['usb'], 'eth0')
            record['phase'] = 'active'
            self.ops.save(record)
            return reply('active')
        except Exception:
            try:
                self.restore()
                return reply('rolled_back')
            except Exception:
                return reply('recovery_required')


class Ops(object):
    def __init__(self, allow_cdc_remap=False):
        self.allow_cdc_remap = allow_cdc_remap

    def compatible(self):
        with open('/usr/sbin/webos-connman-adapter', 'rb') as source:
            return hashlib.sha256(source.read()).hexdigest() == ADAPTER_SHA

    def links(self):
        result = {}
        for name in os.listdir('/sys/class/net'):
            base = '/sys/class/net/' + name
            def read(part):
                with open(base + '/' + part) as source:
                    return source.read().strip()
            try:
                index = int(read('ifindex'))
                device = os.path.realpath(base + '/device')
                try:
                    with open(base + '/device/of_node/compatible', 'rb') as source:
                        builtin = b'lge,lg115x-dwmac\0' in source.read()
                except IOError:
                    builtin = False
                try:
                    carrier = read('carrier') == '1'
                except IOError:
                    carrier = False
                is_usb = bool(re.search(r'/usb[0-9]+/', device))
                hardware = read_usb_hardware(device, read('address')) if is_usb else None
                if int(read('ifindex')) != index:
                    continue
                result[name] = dict(name=name, index=index, device=device, hardware=hardware,
                    driver=os.path.basename(os.path.realpath(base + '/device/driver')),
                    usb=is_usb, builtin=builtin,
                    wireless=os.path.isdir(base + '/wireless') or os.path.exists(base + '/phy80211'),
                    up=bool(int(read('flags'), 16) & 1), carrier=carrier)
            except (IOError, OSError):
                continue
        return result

    def command(self, args):
        ip = next((p for p in ('/sbin/ip', '/bin/ip', '/usr/sbin/ip', '/usr/bin/ip') if os.access(p, os.X_OK)), None)
        if ip is None:
            raise Refused('unsupported')
        with open(os.devnull, 'wb') as null:
            return subprocess.check_output(['/usr/bin/timeout', '-t', '4', ip] + args,
                                           stderr=null, close_fds=True).decode('ascii')

    def routes(self, name):
        custom_routes(self.command(['-6', 'route', 'show', 'dev', name]), name, 6)
        return custom_routes(self.command(['-4', 'route', 'show', 'dev', name]), name)

    def routes_match(self, saved, name):
        current = self.routes(name)
        return all(route_for(route, name) in current for route in saved.get('routes', []))

    def restore_routes(self, saved, name):
        settle_deadline = None
        for route in saved.get('routes', []):
            value = route_for(route, name)
            if value in self.routes(name): continue
            if 'src' in value:
                source = value[value.index('src') + 1]
                for unused in range(30):
                    addresses = self.command(['-o', '-4', 'addr', 'show', 'dev', name])
                    if re.search(r'\binet ' + re.escape(source) + r'/', addresses): break
                    time.sleep(0.25)
                else: raise Refused('recovery_required')
            # Add, never replace: a new conflicting route must not be overwritten.
            try:
                self.command(['-4', 'route', 'add'] + value)
            except subprocess.CalledProcessError:
                # ConnMan may create this exact route between our read and add.
                # Verify the intended result, never overwrite a conflicting route
                # or treat an arbitrary failed add as a successful restoration.
                if settle_deadline is None:
                    settle_deadline = monotonic_seconds() + 5
                for attempt in range(21):
                    if value in self.routes(name):
                        break
                    remaining = settle_deadline - monotonic_seconds()
                    if attempt == 20 or remaining <= 0:
                        raise
                    time.sleep(min(0.25, remaining))
        if not self.routes_match(saved, name): raise Refused('recovery_required')

    def set_up(self, name, up):
        self.command(['link', 'set', 'dev', name, 'up' if up else 'down'])

    def rename(self, old, new):
        self.command(['link', 'set', 'dev', old, 'name', new])

    def wait_ready(self, name):
        for unused in range(30):
            link = self.links().get(name)
            if link and link['up'] and link['carrier']:
                return True
            time.sleep(0.25)
        return False

    def load(self):
        try:
            fd = os.open(BASE + '/state.json', os.O_RDONLY | os.O_NOFOLLOW)
        except OSError as error:
            if error.errno == errno.ENOENT:
                return None
            raise
        with os.fdopen(fd) as source:
            record = json.load(source)
        if record.get('version') != 1 or record.get('phase') not in ('applying', 'active'):
            raise Refused('recovery_required')
        for key in ('builtin', 'usb'):
            saved = record[key]
            # A root-enabled CDC trial must remain restorable after restarting
            # without the opt-in. This does not grant fresh-apply permission.
            cdc_name = (key == 'usb' and
                        re.match(r'^usb[0-9]+\Z', saved['name']) and
                        qualified_cdc(saved['identity'], saved.get('hardware')))
            if ((not re.match(r'^eth[0-9]+\Z', saved['name']) and not cdc_name) or
                    type(saved['up']) is not bool):
                raise Refused('recovery_required')
            for route in saved.get('routes', []): route_for(route, saved['name'])
        if record['builtin']['name'] != 'eth0' or record['usb']['name'] == 'eth0':
            raise Refused('recovery_required')
        return record

    def save(self, record):
        # Directory is private to root for writes. O_NOFOLLOW also rejects stale symlinks.
        fd = os.open(BASE + '/state.new', os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, 'w') as target:
            json.dump(record, target)
            target.flush()
            os.fsync(target.fileno())
        os.rename(BASE + '/state.new', BASE + '/state.json')

    def clear(self):
        os.unlink(BASE + '/state.json')


def authorised(pid, uid, app_uid):
    if uid == 0:
        return True
    if uid < 5000 or (app_uid is not None and uid != app_uid):
        return False
    prefix = '/media/developer/apps/usr/palm/applications/' + APP + '/plxnative'
    try:
        return os.readlink('/proc/%d/exe' % pid) in (prefix, '/var/palm/jail/' + APP + prefix)
    except OSError:
        return False


def operate(action, ops):
    if action not in ('status', 'apply', 'restore', 'recover'):
        return reply('refused')
    try:
        return getattr(Controller(ops), action)()
    except Refused as error:
        return reply(str(error))
    except Exception:
        return reply('recovery_required')



def requested_action(request, uid):
    if request == b'recover\n':
        return 'recover' if uid == 0 else None
    return {b'status\n': 'status', b'apply\n': 'apply', b'restore\n': 'restore'}.get(request)


def network_notification(data, peer):
    """Kernel multicast is only a hint; never derive device authority from it."""
    if not peer or peer[0] != 0:
        return False
    offset, changed = 0, False
    sizes = {16: 16, 17: 16, 20: 8, 21: 8, 24: 12, 25: 12}
    while offset < len(data):
        if len(data) - offset < 16:
            return False
        size, kind, flags, sequence, sender = struct.unpack_from('=IHHII', data, offset)
        aligned = (size + 3) & ~3
        if size < 16 or offset + aligned > len(data):
            return False
        if kind in sizes:
            # rtmsg_fib may copy the initiating request's sender/sequence;
            # the recvfrom peer, not these header fields, authenticates origin.
            if size < 16 + sizes[kind]:
                return False
            changed = True
        offset += aligned
    return changed


class AutoRecovery(object):
    """One bounded observation window; this never issues network mutations."""
    def __init__(self, ops):
        self.ops = ops
        self.cancel()

    def cancel(self):
        self.due = self.deadline = None

    def notify(self, now):
        if self.deadline is None or now >= self.deadline:
            self.due, self.deadline = now + 1, now + 30

    def timeout(self, now):
        if self.due is None:
            return None
        return max(0, min(self.due, self.deadline) - now)

    def step(self, now):
        if self.deadline is None:
            return None
        if now >= self.deadline:
            self.cancel()
            return None
        if now < self.due:
            return None
        self.due = min(now + 1, self.deadline)
        try:
            record = self.ops.load()
            if (record is None or record['phase'] != 'active' or
                    hardware_identity(record['usb'].get('hardware')) is None):
                self.cancel()
                return None
            # Existing exact identity needs no reconciliation. Avoid route scans
            # on ordinary link/address notifications for an unchanged interface.
            if any(identity(v) == record['usb']['identity'] for v in self.ops.links().values()):
                self.cancel()
                return None
        except Exception:
            self.cancel()
            return None
        result = operate('recover', self.ops)['state']
        if result == 'active':
            self.cancel()
        return result


def open_network_notifications():
    # Linux 4.4 UAPI: NETLINK_ROUTE=0; LINK | IPV4_IFADDR | IPV4_ROUTE.
    # Subscribe only: no dump requests, configuration messages or sends.
    source = socket.socket(socket.AF_NETLINK, socket.SOCK_RAW, 0)
    try:
        fcntl.fcntl(source.fileno(), fcntl.F_SETFD, fcntl.FD_CLOEXEC)
        source.bind((0, 0x51))
        source.setblocking(False)
        return source
    except Exception:
        source.close()
        raise


def handle_connection(connection, app_uid, ops):
    connection.settimeout(2)
    pid, uid, unused_gid = struct.unpack('3i', connection.getsockopt(socket.SOL_SOCKET, 17, 12))
    request = b''
    if authorised(pid, uid, app_uid):
        while b'\n' not in request and len(request) < 16:
            chunk = connection.recv(16 - len(request))
            if not chunk:
                break
            request += chunk
    action = requested_action(request, uid)
    # Single server serializes operations. Client closure never cancels a transaction.
    result = operate(action, ops)
    connection.sendall((json.dumps(result) + '\n').encode('ascii'))
    return action


def serve(app_uid, recover_after_wake=False, allow_cdc_remap=False):
    listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    listener.bind(SOCKET)  # refuse an existing socket; never replace another helper
    os.chown(SOCKET, 0, 5000)
    os.chmod(SOCKET, 0o660)
    listener.listen(2)
    ops = Ops(allow_cdc_remap=allow_cdc_remap)
    source = None
    watch = AutoRecovery(ops)
    if recover_after_wake:
        try:
            source = open_network_notifications()
        except (AttributeError, OSError, socket.error):
            sys.stderr.write('USB automatic recovery unavailable; manual controls remain available\n')
    try:
        while True:
            now = monotonic_seconds()
            inputs = [listener] + ([source] if source is not None else [])
            try:
                readable, unused_w, unused_x = select.select(inputs, [], [], watch.timeout(now))
            except (select.error, OSError) as error:
                if error.args[0] == errno.EINTR:
                    continue
                raise
            if source is not None and source in readable:
                try:
                    data, peer = source.recvfrom(65536)
                    if network_notification(data, peer):
                        watch.notify(monotonic_seconds())
                except (OSError, socket.error) as error:
                    if error.errno == errno.ENOBUFS:
                        # A lost event requires a fresh guarded observation, not
                        # trusting a possibly incomplete notification stream.
                        watch.notify(monotonic_seconds())
                    elif error.errno not in (errno.EAGAIN, errno.EWOULDBLOCK):
                        source.close(); source = None; watch.cancel()
                        sys.stderr.write('USB automatic recovery stopped; manual controls remain available\n')
            if listener in readable:
                connection, unused = listener.accept()
                try:
                    action = handle_connection(connection, app_uid, ops)
                    if action in ('apply', 'restore', 'recover'):
                        watch.cancel()
                except (ValueError, UnicodeError, socket.error):
                    pass
                finally:
                    connection.close()
            if watch.step(monotonic_seconds()) == 'active':
                sys.stderr.write('USB recovery reconciled the returning adapter identity\n')
    finally:
        if source is not None:
            source.close()
        listener.close()


def main():
    if sys.platform not in ('linux', 'linux2') or os.geteuid() != 0 or os.path.abspath(__file__) not in (BASE + '/helper.py', INSTALLED + '/helper.py'):
        raise RuntimeError('provision this helper as root in its supported directory')
    for path in (BASE, os.path.dirname(os.path.abspath(__file__)), os.path.abspath(__file__)):
        info = os.lstat(path)
        if info.st_uid != 0 or info.st_mode & 0o022 or stat.S_ISLNK(info.st_mode):
            raise RuntimeError('unsafe helper ownership or permissions')
    flags = sys.argv[3:]
    if (len(sys.argv) not in (3, 4, 5) or sys.argv[1] != 'serve' or
            len(set(flags)) != len(flags) or
            any(flag not in ('--recover-after-wake', '--allow-cdc-remap') for flag in flags) or
            not (sys.argv[2] == 'auto' or (sys.argv[2].isdigit() and int(sys.argv[2]) >= 5000))):
        raise RuntimeError('expected serve auto|APP_UID [--recover-after-wake] [--allow-cdc-remap]')
    fd = os.open(BASE + '/lock', os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    # Only the lock holder may remove an abandoned socket; retain the recovery journal.
    if os.path.lexists(SOCKET):
        info = os.lstat(SOCKET)
        if info.st_uid != 0 or not stat.S_ISSOCK(info.st_mode): raise RuntimeError('unsafe socket')
        os.unlink(SOCKET)
    pidfd = os.open(BASE + '/pid', os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
    with os.fdopen(pidfd, 'w') as target: target.write(str(os.getpid()))
    app_uid = None if sys.argv[2] == 'auto' else int(sys.argv[2])
    options = {}
    if '--recover-after-wake' in flags:
        options['recover_after_wake'] = True
    if '--allow-cdc-remap' in flags:
        options['allow_cdc_remap'] = True
    serve(app_uid, **options)


if __name__ == '__main__':
    main()
