#!/bin/sh
# Optional companion, called only after SSH has started successfully.
# Its failure has no effect on SSH. No firmware files or LG services are changed.
set -eu
PATH=/usr/sbin:/usr/bin:/sbin:/bin
export PATH
cd /var/lib/plx-remote
[ "$(id -u)" = 0 ]
[ ! -L watch ] && [ -x watch ]
sha256sum -c manifest.sha256 >/dev/null 2>&1
# The native supervisor's flock makes repeated invocations harmless.
# Close the SSH startup's lock descriptor before detaching.
setsid ./watch --serve </dev/null >>/tmp/plx-remote-controller.log 2>&1 9>&- &
