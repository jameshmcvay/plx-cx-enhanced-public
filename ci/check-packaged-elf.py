#!/usr/bin/env python3
"""Verify every ELF against link receipts or the locally built activator's exact payload pins."""
import argparse
import importlib.util
import io
from pathlib import Path
import tarfile
import tempfile
import dts_activator
from mkipk import storage_archive_errors

spec = importlib.util.spec_from_file_location('evidence', Path(__file__).with_name('check-link-evidence.py'))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

def check(ipk, evidence):
    raw = ipk.read_bytes()
    if not raw.startswith(b'!<arch>\n'):
        raise ValueError('not ar')
    pos, data = 8, None
    while pos < len(raw):
        header = raw[pos:pos + 60]
        if len(header) != 60 or header[58:] != b'`\n':
            raise ValueError('malformed ar')
        size = int(header[48:58]); name = header[:16].decode().strip().rstrip('/')
        blob = raw[pos + 60:pos + 60 + size]
        if len(blob) != size:
            raise ValueError('truncated ar')
        if name == 'data.tar.gz':
            if data is not None: raise ValueError('duplicate data archive')
            data = blob
        pos += 60 + size + size % 2
    if data is None: raise ValueError('missing data archive')
    found, pinned = set(), set()
    with tempfile.TemporaryDirectory() as d, tarfile.open(fileobj=io.BytesIO(data)) as t:
        markers = [member for member in t.getmembers() if Path(member.name).name == dts_activator.MARKER]
        allowed = {}
        if markers:
            if len(markers) != 1:
                raise ValueError('duplicate activator marker')
            app_id = Path(markers[0].name).parent.name
            errors = storage_archive_errors(data, app_id)
            if errors:
                raise ValueError('invalid activator package: ' + '; '.join(errors))
            allowed = dts_activator.archive_files(app_id)
        for member in t:
            if not member.isfile(): continue
            blob = t.extractfile(member).read()
            if blob[:4] != b'\x7fELF': continue
            if member.name in allowed:
                # These vendor/worker assets were not linked by this build. They are pinned
                # byte-for-byte to the qualified per-file identities, never a broad exemption.
                if dts_activator.digest(blob) != allowed[member.name]:
                    raise ValueError('activator ELF hash mismatch')
                pinned.add(member.name)
                continue
            name = Path(member.name).name
            if name in found: raise ValueError('duplicate ELF basename')
            found.add(name)
            elf = Path(d) / name; elf.write_bytes(blob)
            m.check_elf(elf, evidence / name)
    expected = {p.name[:-len('.link.json')] for p in evidence.glob('*.link.json')}
    if not found or found != expected:
        raise ValueError(f'ELF closure mismatch: actual {sorted(found)}, receipts {sorted(expected)}')
    print(f'PASS actual IPK: {len(found)} linked ELF files verified; {len(pinned)} local activator ELF files hash-pinned')

if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('ipk', type=Path); p.add_argument('evidence', type=Path)
    a = p.parse_args(); check(a.ipk, a.evidence)
