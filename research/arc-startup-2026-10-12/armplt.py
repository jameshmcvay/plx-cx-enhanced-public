#!/usr/bin/env python3
"""Resolve ARM PLT stubs by DECODING them, not by assuming a header size.

Each classic ARM PLT entry is:
    add ip, pc, #imm    (e28fcXXX)
    add ip, ip, #imm    (e28ccXXX)
    ldr pc, [ip, #imm]! (e5bcfXXX)
The three immediates sum with pc to give the GOT slot, which .rel.plt maps to a symbol.
That is exact, so it survives whatever header size a particular linker emitted.
"""
import struct, sys


def rot_imm(v):
    imm, rot = v & 0xff, (v >> 8) & 0xf
    return ((imm >> (2 * rot)) | (imm << (32 - 2 * rot))) & 0xffffffff


def sections(d):
    e_shoff, = struct.unpack_from("<I", d, 0x20)
    e_shentsize, e_shnum, e_shstrndx = struct.unpack_from("<HHH", d, 0x2e)
    out = []
    for i in range(e_shnum):
        o = e_shoff + i * e_shentsize
        nm, typ, fl, addr, off, size = struct.unpack_from("<IIIIII", d, o)
        out.append({"nameoff": nm, "addr": addr, "off": off, "size": size})
    stro = out[e_shstrndx]["off"]
    for s in out:
        e = d.index(b"\0", stro + s["nameoff"])
        s["name"] = d[stro + s["nameoff"]:e].decode("latin1")
    return out


def got_to_sym(d, secs):
    dynsym = next(s for s in secs if s["name"] == ".dynsym")
    dynstr = next(s for s in secs if s["name"] == ".dynstr")
    relplt = next(s for s in secs if s["name"] in (".rel.plt", ".rela.plt"))
    ent = 8 if relplt["name"] == ".rel.plt" else 12
    m = {}
    for i in range(relplt["size"] // ent):
        o = relplt["off"] + i * ent
        r_offset, r_info = struct.unpack_from("<II", d, o)
        so = dynsym["off"] + (r_info >> 8) * 16
        st_name, = struct.unpack_from("<I", d, so)
        e = d.index(b"\0", dynstr["off"] + st_name)
        m[r_offset] = d[dynstr["off"] + st_name:e].decode("latin1")
    return m


def resolve_bytes(d):
    secs = sections(d)
    plt = next(s for s in secs if s["name"] == ".plt")
    g2s = got_to_sym(d, secs)
    stubs = {}
    for off in range(0, plt["size"] - 11, 4):
        w = struct.unpack_from("<3I", d, plt["off"] + off)
        if (w[0] & 0xfffff000) != 0xe28fc000: continue
        if (w[1] & 0xfffff000) != 0xe28cc000: continue
        if (w[2] & 0xfffff000) != 0xe5bcf000: continue
        addr = plt["addr"] + off
        got = (addr + 8 + rot_imm(w[0] & 0xfff) + rot_imm(w[1] & 0xfff)
               + (w[2] & 0xfff)) & 0xffffffff
        if got in g2s:
            stubs[addr] = g2s[got]
    return d, secs, stubs
