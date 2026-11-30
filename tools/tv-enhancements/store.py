"""Atomic, owner-checked coordinator files. Works on the CX's Python 2.7."""
from __future__ import print_function
import json
import os
import stat
import uuid

try:
    STRING_TYPES = (basestring,)
except NameError:
    STRING_TYPES = (str,)


class Store(object):
    def __init__(self, persistent, runtime, uid=0):
        self.paths = dict(config=persistent+'/config.json', guard=persistent+'/guard.json',
                          attempt=runtime+'/attempt.json', boot=runtime+'/boot.json')
        self.uid = uid
        for directory in (persistent, runtime):
            self.check(directory, directory=True)

    def check(self, path, directory=False):
        info = os.lstat(path)
        kind = stat.S_ISDIR if directory else stat.S_ISREG
        if info.st_uid != self.uid or info.st_mode & 0o022 or not kind(info.st_mode):
            raise ValueError('unsafe coordinator storage')

    def get(self, name):
        path = self.paths[name]
        try:
            self.check(path)
        except OSError as error:
            if error.errno == 2:
                return None
            raise
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
        with os.fdopen(fd) as source:
            text = source.read(32769)
        if len(text) > 32768:
            raise ValueError('oversized coordinator receipt')
        return json.loads(text)

    def put(self, name, value):
        path = self.paths[name]
        if os.path.lexists(path):
            self.check(path)
        directory = os.path.dirname(path)
        self.check(directory, directory=True)
        temporary = path + '.' + uuid.uuid4().hex
        fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        try:
            with os.fdopen(fd, 'w') as target:
                json.dump(value, target, sort_keys=True, allow_nan=False)
                target.flush()
                os.fsync(target.fileno())
            os.rename(temporary, path)
            parent = os.open(directory, os.O_RDONLY)
            try:
                os.fsync(parent)
            finally:
                os.close(parent)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)

    def boot_identity(self):
        # The directory is volatile. CX boot UUIDs can repeat, but this /tmp file
        # was verified to disappear on a full reboot. Standby retains it.
        current = self.get('boot')
        if current is None:
            current = dict(schema=1, id=uuid.uuid4().hex)
            self.put('boot', current)
        if (not isinstance(current, dict) or set(current) != set(('schema', 'id')) or
                type(current['schema']) is not int or current['schema'] != 1 or
                not isinstance(current['id'], STRING_TYPES)):
            raise ValueError('invalid boot identity')
        if len(current['id']) != 32 or any(c not in '0123456789abcdef' for c in current['id']):
            raise ValueError('invalid boot identity')
        return current['id']
