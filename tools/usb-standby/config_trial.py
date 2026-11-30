#!/usr/bin/env python
"""One temporary AX88179A configuration-selection trial; no boot integration.

Run as root under the TV lease: python -B config_trial.py PORT
The owner creates BASE/stop after wake. Expiry also removes the rule, with a
30-second grace after userspace resumes to retain the full USB event sequence.
Private device identity and logs stay in BASE for collection after cleanup.
"""
from __future__ import print_function

import hashlib
import json
import os
import re
import signal
import stat
import subprocess
import sys
import time

BASE = '/tmp/plx-usb-config-trial'
RULE_DIR = '/run/udev/rules.d'
RULE = RULE_DIR + '/50-plx-usb-vendor-trial.rules'
UDEV = '/bin/udevadm'
LIMIT = 900


def exact(value, pattern):
    if not isinstance(value, str) or not re.match(pattern + r'\Z', value):
        raise ValueError('unsupported identity or rule metacharacters')
    return value


def make_rule(port, identity):
    exact(port, r'[1-9][0-9]*-[1-9][0-9]*(?:\.[1-9][0-9]*)*')
    for key, expected in [('idVendor', '0b95'), ('idProduct', '1790'),
                          ('bcdDevice', '0200'), ('bConfigurationValue', '1')]:
        if identity.get(key) != expected:
            raise ValueError('trial requires the known adapter active in configuration 1')
    serial = exact(identity.get('serial'), r'[A-Za-z0-9_-]{1,64}')
    # No shell/RUN command, EEPROM command, global VID-only rule, or broad trigger.
    return ('ACTION=="add", SUBSYSTEM=="usb", ENV{DEVTYPE}=="usb_device", '
            'KERNEL=="%s", ATTR{idVendor}=="0b95", ATTR{idProduct}=="1790", '
            'ATTR{bcdDevice}=="0200", ATTR{serial}=="%s", '
            'ATTR{bConfigurationValue}!="1", ATTR{bConfigurationValue}="1", '
            'ENV{PLX_USB_VENDOR_TRIAL}="1"\n' % (port, serial))


def read(path):
    with open(path) as source:
        return source.read().strip()


def secure_dir(path):
    info = os.lstat(path)
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022:
        raise ValueError('unsafe directory: ' + path)


def reload_rules():
    subprocess.check_call([UDEV, 'control', '--reload-rules'])


def remove_owned_rule(path, expected):
    info = os.lstat(path)
    if (not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or
            info.st_mode & 0o022):
        raise ValueError('rule changed; refusing to remove unrelated content')
    with open(path, 'rb') as source:
        if source.read() != expected:
            raise ValueError('rule changed; refusing to remove unrelated content')
    os.unlink(path)


def write_json(name, value):
    with open(BASE + '/' + name, 'w') as target:
        json.dump(value, target, sort_keys=True)


def snapshot(name):
    with open(BASE + '/' + name, 'wb') as target:
        subprocess.check_call(['dmesg'], stdout=target)


def trial(port):
    if sys.platform not in ('linux', 'linux2') or os.geteuid() != 0:
        raise ValueError('root on the qualified TV required')
    if os.uname()[2] != '4.4.84-219.jcl4tvmr.6':
        raise ValueError('unqualified kernel')
    exact(port, r'[1-9][0-9]*-[1-9][0-9]*(?:\.[1-9][0-9]*)*')
    device = '/sys/bus/usb/devices/' + port
    identity = dict((k, read(device + '/' + k)) for k in
                    ('idVendor', 'idProduct', 'bcdDevice', 'serial',
                     'bConfigurationValue', 'bNumConfigurations'))
    rule = make_rule(port, identity).encode('ascii')
    secure_dir('/run'); secure_dir('/run/udev')
    with open('/proc/mounts') as source:
        mounts = [line.split() for line in source]
    if not any(row[1:3] == ['/run', 'tmpfs'] for row in mounts):
        raise ValueError('/run is not a temporary filesystem')
    if os.path.lexists(BASE) or os.path.lexists(RULE):
        raise ValueError('existing trial state: inspect before retrying')
    os.mkdir(BASE, 0o700)
    made_dir = False
    installed = False
    monitor = None
    monitor_log = None
    stop_requested = [False]
    def stop(unused_signum, unused_frame):
        stop_requested[0] = True
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, stop)
    try:
        if not os.path.lexists(RULE_DIR):
            os.mkdir(RULE_DIR, 0o755); made_dir = True
        secure_dir(RULE_DIR)
        write_json('before.json', dict(identity=identity, port=port,
                                      rule_sha256=hashlib.sha256(rule).hexdigest()))
        snapshot('before-dmesg.txt')
        monitor_log = open(BASE + '/udev-events.txt', 'wb')
        monitor = subprocess.Popen([UDEV, 'monitor', '--udev', '--property',
                                    '--subsystem-match=usb'], stdout=monitor_log,
                                   stderr=subprocess.STDOUT, close_fds=True)
        time.sleep(1)
        if monitor.poll() is not None:
            raise ValueError('udev monitor failed')
        fd = os.open(RULE, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644)
        installed = True
        with os.fdopen(fd, 'wb') as target:
            target.write(rule); target.flush(); os.fsync(target.fileno())
        reload_rules()
        write_json('ready.json', dict(pid=os.getpid(), monitor_pid=monitor.pid))
        deadline = time.time() + LIMIT
        while time.time() < deadline and not stop_requested[0] and not os.path.exists(BASE + '/stop'):
            if monitor.poll() is not None:
                raise ValueError('udev monitor ended during trial')
            if os.path.getsize(BASE + '/udev-events.txt') > 2 * 1024 * 1024:
                raise ValueError('event capture size limit reached')
            time.sleep(1)
        # Userspace can thaw before asynchronous USB resume finishes. An expired
        # wall-clock deadline must not discard the exact event being investigated.
        time.sleep(30)
        snapshot('after-dmesg.txt')
        write_json('after.json', dict((k, read(device + '/' + k)) for k in
                                     ('idVendor', 'idProduct', 'bcdDevice',
                                      'bConfigurationValue', 'bNumConfigurations')))
    finally:
        # Preserve cleanup evidence on error; never clear or rewrite remap receipts.
        try:
            if installed:
                remove_owned_rule(RULE, rule)
                reload_rules()
            if made_dir and not os.listdir(RULE_DIR):
                os.rmdir(RULE_DIR)
            write_json('rollback.json', dict(rule_absent=not os.path.lexists(RULE),
                                            rules_reloaded=installed))
        finally:
            if monitor is not None and monitor.poll() is None:
                monitor.terminate(); monitor.wait()
            if monitor_log is not None:
                monitor_log.close()
        write_json('finished.json', dict(finished=True))


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit('usage: config_trial.py USB_PORT')
    trial(sys.argv[1])
