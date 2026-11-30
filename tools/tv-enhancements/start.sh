#!/bin/sh
# Detached by SSH's success paths. Failure here must never prevent SSH starting.
set -eu
PATH=/usr/sbin:/usr/bin:/sbin:/bin
export PATH
cd /var/lib/plx-tv-enhancements
[ "$(id -u)" = 0 ]
sha256sum -c manifest.sha256 >/dev/null
exec /usr/bin/python -B /var/lib/plx-tv-enhancements/install.py start
