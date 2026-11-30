#!/bin/sh
# Start only the controller. No interface or route changes happen at boot.
set -eu
PATH=/usr/sbin:/usr/bin:/sbin:/bin
export PATH
cd /var/lib/plx-usb-ethernet
[ "$(id -u)" = 0 ]
sha256sum -c manifest.sha256 >/dev/null
/usr/bin/python -c 'import os,stat
p="/tmp/plx-usb-ethernet"
try: os.mkdir(p,0o750)
except OSError:
 if not os.path.isdir(p): raise
s=os.lstat(p)
assert s.st_uid == 0 and not s.st_mode & 0o022 and not stat.S_ISLNK(s.st_mode)
os.chown(p,0,5000)
os.chmod(p,0o750)'
# Do not inherit the SSH startup lock. Helper flock makes duplicate starts harmless.
setsid /usr/bin/python /var/lib/plx-usb-ethernet/helper.py serve auto </dev/null >>/tmp/plx-usb-ethernet/controller.log 2>&1 9>&- &
