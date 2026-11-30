#!/usr/bin/env python
"""Read the qualified CX driver's cached WoW reason; no policy or file writes.

Python 2.7/3 compatible so this can run through `python -B -` on SSH stdin.
Device qualification is still pending; see docs/cx-wifi-wake.md.
"""
from __future__ import print_function

import array
import glob
import hashlib
import json
import os
import re
import socket
import struct
import sys


DRIVER_SHA256 = "a6815cf88c2e708a05101ea6f071979ec16fc65892f84f3b8e184e2d83ec91a0"
KERNEL = "4.4.84-219.jcl4tvmr.6"
COMMAND = b"GET_WOW_REASON"
CAPACITY = 1024
IOCTL = 0x89f1


def check_abi(system, byteorder, pointer_size, machine):
    if (system not in ("linux", "linux2") or byteorder != "little" or pointer_size != 4
            or machine not in ("armv7l", "armv8l", "aarch64")):
        raise RuntimeError("requires the qualified 32-bit little-endian ARM userspace")


def parse_reply(raw):
    if b"\0" not in raw:
        raise ValueError("driver reply is not NUL-terminated")
    reply = raw.split(b"\0", 1)[0]
    if not reply:
        return {"status": "no_recorded_reason", "reason": None}
    match = re.match(br"\nwakeup_reason:([0-9]{1,3})\Z", reply)
    if match is None or int(match.group(1)) >= 255:
        raise ValueError("unrecognized driver reply; no wake conclusion available")
    return {"status": "recorded", "reason": int(match.group(1))}


def qualify():
    check_abi(sys.platform, sys.byteorder, struct.calcsize("P"), os.uname()[4])
    if os.uname()[2] != KERNEL:
        raise RuntimeError("kernel differs from the qualified CX build")
    if os.geteuid() != 0:
        raise RuntimeError("requires root for the driver diagnostic")
    module = "/sys/class/net/wlan0/device/driver/module"
    if not os.path.islink(module) or os.path.basename(os.path.realpath(module)) != "wlan_mt7668":
        raise RuntimeError("wlan0 is not using the qualified Wi-Fi module")
    paths = glob.glob("/lib/modules/*/kernel/wlan_mt7668.ko")
    if len(paths) != 1:
        raise RuntimeError("cannot identify a unique installed Wi-Fi module")
    digest = hashlib.sha256()
    with open(paths[0], "rb") as source:
        for chunk in iter(lambda: source.read(65536), b""):
            digest.update(chunk)
    if digest.hexdigest() != DRIVER_SHA256:
        raise RuntimeError("installed Wi-Fi module fingerprint differs")


def query():
    qualify()
    import fcntl

    # The matching ARM32 supplicant uses a 32-byte ifreq, data pointer at +16,
    # and a 12-byte private command: u32 buffer pointer, i32 used, i32 capacity.
    # android_private_support_driver_cmd in the matched module copies 12 bytes,
    # then copies only the response buffer back. It does NOT return used_len.
    # Keep all three allocations alive and unchanged in size through ioctl.
    payload = array.array("B", COMMAND + b"\0" * (CAPACITY - len(COMMAND)))
    private = array.array("B", struct.pack("<Iii", payload.buffer_info()[0],
                                           CAPACITY, CAPACITY))
    request = array.array("B", struct.pack("<16sI12x", b"wlan0",
                                           private.buffer_info()[0]))
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        fcntl.ioctl(sock.fileno(), IOCTL, request, True)
    finally:
        sock.close()
    raw = payload.tobytes() if hasattr(payload, "tobytes") else payload.tostring()
    return parse_reply(raw)


def main():
    if len(sys.argv) != 1:
        raise RuntimeError("this probe accepts no arguments or arbitrary driver commands")
    print(json.dumps(query(), sort_keys=True))


if __name__ == "__main__":
    try:
        main()
    except (IOError, OSError, ValueError, RuntimeError, struct.error) as error:
        print("wake-reason probe refused: " + str(error), file=sys.stderr)
        sys.exit(1)
