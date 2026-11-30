#!/usr/bin/env python
"""Guarded TV-side liblxa-only swap. Run as root through the real-root chroot.
No DSP/kernel writes, service restarts, or plugin-registry regeneration.
"""
from __future__ import print_function
import glob
import hashlib
import os
import subprocess
import sys

LIVE = '/usr/lib/liblxa.so.2.0.0'
OLD = '/tmp/.lxa_staged'
NEW = '/tmp/layer6c_749a962138bf.so.2.0.0'
OLD_SHA = 'e57160f1b99dd375eff59555aa318e552945053fe503777e7cbbf270120b6aa1'
NEW_SHA = '749a962138bf9b0262ff84bb059e44c6a1c5f569a75523c53dd644d73dc59d20'
STOCK_SHA = '2a4c910631c84070956746961aeac605700feed9f446832285b62919e624bb1f'
PLUGINS = {
 'libgstdecproxy.so':'6a1d50a6d01bf26e68ee2afc113940bd89ddb1d7bafdc22efd18cf62e6ddd6bb',
 'libgstfakedec.so':'39a09f59289b98a535051e9951fe9f5bc6a32d3d3d51f3259b39e10b05890a46',
 'libgstlxaudiodec.so':'758cc40e0d24bf0b8f14d04b19cf8d655848667d2918e7ed90e77c40f2604326',
 'libgstmatroska.so':'2ad74a626daf6af2961a951777ad4addbf2ef0461cbcfb703bb12345d791d955',
 'libgstdtsparse.so':'9f6229c5cd654367d18994ab8240c40e63f0648c7f7dbb1de246d63488107460'}

def require(ok, why):
    if not ok:
        raise RuntimeError(why)

def digest(path):
    with open(path, 'rb') as f:
        return hashlib.sha256(f.read()).hexdigest()

def mounts(path):
    with open('/proc/1/mounts') as f:
        return [line.strip() for line in f if line.split()[1] == path]

def processes():
    live, venc = [], []
    for d in glob.glob('/proc/[0-9]*'):
        try:
            cmd = open(d+'/cmdline', 'rb').read().replace(b'\0', b' ')
            maps = open(d+'/maps', 'rb').read()
        except IOError:
            continue
        if b'starfish-media-pipeline' in cmd:
            active = b'libgstlxaudiodec' in maps or b'libgstlxaudiosink' in maps
            print('pipeline', d, 'audio-libraries-mapped', active)
            if active:
                live.append(d)
        for fd in glob.glob(d+'/fd/*'):
            try:
                if '/dev/lg/venc0' in os.readlink(fd):
                    venc.append(fd)
            except OSError:
                pass
    print('venc consumers', venc)
    return live, venc

def preflight():
    require(os.geteuid() == 0, 'root required')
    print('uptime', open('/proc/uptime').read().strip())
    print('liblxa mounts', mounts(LIVE))
    print('plugin mounts', mounts('/usr/lib/gstreamer-1.0'))
    for p in (LIVE, OLD, NEW):
        print('SHA256', digest(p), p)
    require(len(mounts(LIVE)) == 1, 'expected exactly one liblxa bind')
    require(len(mounts('/usr/lib/gstreamer-1.0')) == 1, 'expected one plugin bind')
    require(digest(OLD) == OLD_SHA and digest(NEW) == NEW_SHA, 'staged hash mismatch')
    require(os.stat(NEW).st_size == 128868, 'candidate size mismatch')
    for p, expected in sorted(PLUGINS.items()):
        got = digest('/usr/lib/gstreamer-1.0/'+p)
        print('plugin', p, got)
        require(got == expected, 'plugin mismatch '+p)
    active, venc = processes()
    require(not active, 'audio pipeline still mapped; close its app normally first')
    require(not venc, 'another venc consumer is active')

def main():
    require(sys.argv[1:] in (['--preflight'], ['--apply'], ['--rollback']), 'explicit mode required')
    preflight()
    if sys.argv[1] == '--preflight':
        print('PREFLIGHT PASS; no writes')
        return
    source, expected, current = (NEW, NEW_SHA, OLD_SHA) if sys.argv[1] == '--apply' else (OLD, OLD_SHA, NEW_SHA)
    restore = OLD if sys.argv[1] == '--apply' else NEW
    require(digest(LIVE) == current, 'unexpected live hash; refusing swap')
    # Never overwrite an inode already mapped by a process, and never stack binds.
    subprocess.check_call(['/bin/umount', '-l', LIVE])
    try:
        require(len(mounts(LIVE)) == 0, 'old bind remains')
        require(digest(LIVE) == STOCK_SHA, 'underlying file is not pinned stock')
        subprocess.check_call(['/bin/mount', '--bind', source, LIVE])
        require(len(mounts(LIVE)) == 1 and digest(LIVE) == expected, 'post-swap verification failed')
    except Exception:
        if len(mounts(LIVE)) == 1:
            subprocess.check_call(['/bin/umount', '-l', LIVE])
        require(len(mounts(LIVE)) == 0, 'manual recovery required: unexpected mount count')
        subprocess.check_call(['/bin/mount', '--bind', restore, LIVE])
        require(digest(LIVE) == current, 'restoration verification failed')
        print('PREVIOUS LIBRARY RESTORED after swap failure')
        raise
    print('SWAP VERIFIED', expected, 'inode', os.stat(LIVE).st_ino)
    print('DSP, kernel, plugins and plugin registry were not modified.')

if __name__ == '__main__':
    main()
