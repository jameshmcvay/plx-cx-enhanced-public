"""Narrow native LS2 client identity, with exact-byte recovery. Python 2.7/3.

The hub authenticates a named regular client against Plx's executable role. No
privileged application-ID attachment or anonymous caller exemption is needed.
The installer supplies its existing protected file I/O and bounded hub reload.
"""
import json
import os
import stat

APP = 'com.beb.plxnative'
CLIENT = APP + '.enhancements'
EXE = '/media/developer/apps/usr/palm/applications/' + APP + '/plxnative'
SERVICE = 'nz.jhm.tvenhancements.service'
GROUP = SERVICE + '.group'
PATHS = {
    'private': '/var/palm/ls2-dev/roles/prv/' + APP + '.json',
    'public': '/var/palm/ls2-dev/roles/pub/' + APP + '.json',
    'client': '/var/luna-service2-dev/client-permissions.d/' + APP + '.app.json',
}
try:
    string_type = basestring
except NameError:
    string_type = str


def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate role or receipt field')
        result[key] = value
    return result


def decode(data):
    if len(data) > 262144:
        raise ValueError('oversized native role or receipt')
    return json.loads(data.decode('utf-8'), object_pairs_hook=unique)


def strings(value):
    return isinstance(value, list) and all(isinstance(x, string_type) for x in value)


def transform(key, original):
    if len(original) > 65536:
        raise ValueError('oversized generated role')
    value = decode(original)
    if not isinstance(value, dict):
        raise ValueError('invalid generated role')
    if key == 'client':
        if CLIENT in value or not strings(value.get(APP)):
            raise ValueError('unexpected native client permissions')
        value[CLIENT] = ['public', GROUP]
    elif key in ('private', 'public'):
        role, permissions = value.get('role', {}), value.get('permissions')
        if (not isinstance(role, dict) or role.get('exeName') != EXE or role.get('type') != 'regular'
                or not strings(role.get('allowedNames')) or APP not in role['allowedNames']
                or CLIENT in role['allowedNames'] or not isinstance(permissions, list)
                or not all(isinstance(p, dict) for p in permissions)
                or sum(p.get('service') == APP for p in permissions) != 1
                or any(p.get('service') == CLIENT for p in permissions)):
            raise ValueError('unexpected native executable role')
        role['allowedNames'].append(CLIENT)
        permissions.append(dict(service=CLIENT, outbound=[SERVICE, 'com.webos.applicationManager'], inbound=[]))
    else:
        raise ValueError('unknown native role')
    return (json.dumps(value, sort_keys=True, indent=2) + '\n').encode('ascii')


class Policy(object):
    def __init__(self, root, read, atomic, safe, reload):
        self.path = root + '/native-roles.json'
        self.read, self.atomic, self.safe, self.reload = read, atomic, safe, reload

    def prepare(self):
        if os.path.lexists(self.path):
            raise ValueError('native role backup already exists')
        records = {}
        for key, path in sorted(PATHS.items()):
            self.safe(os.path.dirname(path), True)
            self.safe(path)
            before = self.read(path)
            transform(key, before)
            records[key] = dict(before=before.decode('utf-8'), mode=stat.S_IMODE(os.stat(path).st_mode))
        data = json.dumps(dict(schema=1, records=records), sort_keys=True).encode('ascii')
        decode(data)  # Refuse a backup that the recovery path could not read.
        self.atomic(self.path, data)

    def check(self):
        self.safe(self.path)
        saved = decode(self.read(self.path))
        if (not isinstance(saved, dict) or set(saved) != {'schema', 'records'}
                or type(saved['schema']) is not int or saved['schema'] != 1
                or not isinstance(saved['records'], dict) or set(saved['records']) != set(PATHS)):
            raise ValueError('invalid native role backup')
        plan = []
        for key, path in sorted(PATHS.items()):
            record = saved['records'][key]
            if (not isinstance(record, dict) or set(record) != {'before', 'mode'}
                    or not isinstance(record['before'], string_type) or type(record['mode']) is not int
                    or not 0 <= record['mode'] <= 0o777 or record['mode'] & 0o022):
                raise ValueError('invalid native role backup entry')
            before = record['before'].encode('utf-8')
            after = transform(key, before)
            self.safe(os.path.dirname(path), True)
            self.safe(path)
            current = self.read(path)
            if current not in (before, after):
                raise ValueError('native role changed after installation: ' + key)
            plan.append((path, before, after, record['mode'], current))
        return plan

    def _write(self, install):
        # Check ALL files before changing one; partial writes remain recoverable
        # from the durable backup. Unknown later changes are never overwritten.
        for path, before, after, mode, current in self.check():
            target = after if install else before
            if current != target:
                if self.read(path) != current:
                    raise ValueError('native role changed during update')
                self.atomic(path, target, mode)
        # Repeat even with no writes: a previous crash/reload failure may have
        # left disk and hub state different. Reload never restarts the bus.
        self.reload()

    def apply(self):
        self._write(True)

    def restore(self):
        self._write(False)
