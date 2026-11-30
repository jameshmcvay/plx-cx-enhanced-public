#!/usr/bin/env python3
"""Read-only qualification of the captured CX kernel; never opens the TV."""
import argparse
import hashlib
import json
from pathlib import Path
import struct

IMAGE_SHA256 = "bbfdf09811294676367a9642153830cace3549fe1e906918eab78e3f24ffd328"
BASE = 0xFFFFFFC000088000
CALL = 0xFFFFFFC00051E824
VBUS = 0xFFFFFFC00051E360
SYMBOLS = {
    "_text": BASE,
    "lg1k_usb2_suspend_late": 0xFFFFFFC00051E720,
    "lg1k_usbphy_set_vbus": VBUS,
    "lg1k_usb2_resume": 0xFFFFFFC00051E998,
    "aarch64_insn_patch_text_sync": 0xFFFFFFC000093F38,
    "pm_suspend": 0xFFFFFFC0000E9DF8,
    "pm_mutex": 0xFFFFFFC0017AF0C0,
    "ax88179_suspend": 0xFFFFFFC0004F7168,
    "ax88179_write_cmd_nopm.part.6": 0xFFFFFFC0004F6078,
    "__ax88179_write_cmd": 0xFFFFFFC0004F5588,
    "usbnet_suspend": 0xFFFFFFC0004FBF10,
}
FUNCTIONS = {
    "lg1k_usb2_suspend_late": (456, "6f480579b0b4480e3c0d053a897cd9ed073b15218dd7d706cf1a321d00c1923d"),
    "lg1k_usbphy_set_vbus": (384, "ff36bd99ea60099a1b74b00a17e0dc8b1d9b60b27ff8407a03bb5e2a77aafee1"),
    "lg1k_usb2_resume": (536, "5ad48a00ea51da52a6a5ef29916f0986473c08c1b0f709c77ce600b19860a67a"),
    "aarch64_insn_patch_text_sync": (64, "2bff1618c74e35c6ca430a03ab9d06b10e6cf0a889a7d1438931eaab91b911df"),
    "ax88179_suspend": (240, "257b06938401da74b4b0c6d99bda278b144416c47702668b8ff38c0d7a64116c"),
    "ax88179_write_cmd_nopm.part.6": (40, "f2998b7bee81e912cb2bd6bcbfacaf9698aef2148ea265fd65f9240c8482dd01"),
    "__ax88179_write_cmd": (144, "60019ed670123510137fe0ad07bac083cbc005f8382c7b90b4b37446223e6546"),
    "usbnet_suspend": (256, "ab8ec4d4bf34aed8eb286640d20da912e127ab0b1ee136ce09abc836c82243ae"),
}
ADAPTER_CALLS = {
    "phy_power": (0xFFFFFFC0004F7200, 0x97FFFB9E, "ax88179_write_cmd_nopm.part.6"),
    "clock": (0xFFFFFFC0004F7224, 0x97FFF8D9, "__ax88179_write_cmd"),
}


class Refused(ValueError):
    pass


def bl_target(address, instruction):
    if address % 4 or instruction & 0xFC000000 != 0x94000000:
        raise Refused("not an aligned ARM64 BL instruction")
    immediate = instruction & 0x03FFFFFF
    if immediate & 0x02000000:
        immediate -= 0x04000000
    return address + immediate * 4


def encode_bl(address, target):
    displacement = target - address
    if address % 4 or target % 4 or not -(1 << 27) <= displacement < (1 << 27):
        raise Refused("BL target is unaligned or outside the signed 128 MiB range")
    return 0x94000000 | ((displacement // 4) & 0x03FFFFFF)


def parse_symbols(text):
    found = {}
    for line in text.splitlines():
        fields = line.split()
        if len(fields) >= 3 and fields[2] in SYMBOLS:
            name = fields[2]
            if name in found:
                raise Refused("duplicate symbol: " + name)
            found[name] = int(fields[0], 16)
    if found != SYMBOLS:
        raise Refused("symbol addresses do not match the qualified kernel")
    return found


def audit(image, symbols):
    if hashlib.sha256(image).hexdigest() != IMAGE_SHA256:
        raise Refused("unqualified kernel image; no offsets may be reused")
    parse_symbols(symbols)
    for name, (size, digest) in FUNCTIONS.items():
        start = SYMBOLS[name] - BASE
        if hashlib.sha256(image[start:start + size]).hexdigest() != digest:
            raise Refused("function differs: " + name)
    instruction, = struct.unpack_from("<I", image, CALL - BASE)
    if bl_target(CALL, instruction) != VBUS:
        raise Refused("late-suspend call no longer targets the VBUS helper")
    for name, (address, expected, target) in ADAPTER_CALLS.items():
        actual, = struct.unpack_from("<I", image, address - BASE)
        if actual != expected or bl_target(address, actual) != SYMBOLS[target]:
            raise Refused("ASIX suspend call differs: " + name)
    return {
        "schema": 1,
        "image_sha256": IMAGE_SHA256,
        "static_evidence": "matched",
        "live_patch_qualified": False,
        "reason": "Module ABI, live bytes, hook range, synchronization and rollback still require qualification.",
        "late_suspend_call": hex(CALL),
        "original_instruction": hex(instruction),
        "original_target": hex(VBUS),
        "scope": {"phy_id": 2, "ctrl_gpio": 90, "ocd_gpio": 91},
        "adapter_power_calls": {
            name: {"address": hex(address), "instruction": hex(word), "target": target}
            for name, (address, word, target) in ADAPTER_CALLS.items()
        },
        "functions": {name: {"bytes": n, "sha256": digest} for name, (n, digest) in FUNCTIONS.items()},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", required=True, type=Path, help="Decoded, unmodified on-disk Image")
    parser.add_argument("--symbols", required=True, type=Path, help="Captured kallsyms")
    args = parser.parse_args()
    try:
        result = audit(args.image.read_bytes(), args.symbols.read_text())
    except (OSError, ValueError) as error:
        parser.exit(1, "REFUSED: " + str(error) + "\n")
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
