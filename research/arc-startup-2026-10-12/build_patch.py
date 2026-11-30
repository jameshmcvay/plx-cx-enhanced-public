#!/usr/bin/env python3
"""Reproduce the TV-tested CX ARC patch offline from a separately supplied Layer6c ELF."""
import argparse
import hashlib
from pathlib import Path
import struct

INPUT_SHA256 = '749a962138bf9b0262ff84bb059e44c6a1c5f569a75523c53dd644d73dc59d20'
OUTPUT_SHA256 = 'bbefbf710e3a603dbaf637d60c11e4515eadbe2389d5465f4031f197e3af3e48'
# Assembled from arc_post_connect.S at 0x1eb20, ConnectOutput PLT 0x4e6c,
# SetProtectMode PLT 0x4f24. These are our hook instructions, not vendor code.
HOOK = bytes.fromhex('70b50d9c0d46e6f7a2e9002807db032c05d1064628460021e6f7f4e9304670bd')


def require(value, message):
    if not value:
        raise ValueError(message)


def thumb_bl(pc, target):
    delta = target - (pc + 4)
    require(delta % 2 == 0 and -(1 << 24) <= delta < (1 << 24), 'branch range')
    imm = delta >> 1
    s, i1, i2 = (imm >> 23) & 1, (imm >> 22) & 1, (imm >> 21) & 1
    return struct.pack('<HH', 0xf000 | (s << 10) | ((imm >> 11) & 0x3ff),
                       0xd000 | (((~i1 & 1) ^ s) << 13) |
                       (((~i2 & 1) ^ s) << 11) | (imm & 0x7ff))


def build(data):
    require(hashlib.sha256(data).hexdigest() == INPUT_SHA256, 'Layer6c input hash mismatch')
    require(len(data) == 128868 and data[:6] == b'\x7fELF\x01\x01', 'expected ELF32')
    require(struct.unpack_from('<H', data, 18)[0] == 40, 'expected ARM')
    require(struct.unpack_from('<II', data, 0x64) == (0x1eb20, 0x1eb20), 'RX bounds changed')
    require(data[0x13bba:0x13bbe] == bytes.fromhex('f1f758e9'), 'original call changed')
    require(data[0x1eb20:0x1ebdc] == bytes(0xbc), 'code cave is occupied')
    out = bytearray(data)
    out[0x13bba:0x13bbe] = thumb_bl(0x13bba, 0x1eb20)
    out[0x1eb20:0x1eb40] = HOOK
    struct.pack_into('<II', out, 0x64, 0x1eb40, 0x1eb40)
    require(hashlib.sha256(out).hexdigest() == OUTPUT_SHA256, 'output differs from TV-tested image')
    return bytes(out)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('input', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    result = build(args.input.read_bytes())
    # Never overwrite a library, existing artifact or symlink.
    with args.output.open('xb') as stream:
        stream.write(result)
    print(OUTPUT_SHA256)


if __name__ == '__main__':
    main()
