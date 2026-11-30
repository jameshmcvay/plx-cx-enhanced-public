#!/usr/bin/env python3
"""Exercise the C runtime ABI gate with synthetic mapped ELF headers (no vendor blobs)."""
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SOURCE = r'''
#include <assert.h>
#include "seek-layout.h"
int main(void) {
    unsigned char page[4096] = {0x7f,'E','L','F',1,1,1};
    const unsigned char id[20] = {1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20};
    const unsigned char note[16] = {4,0,0,0,20,0,0,0,3,0,0,0,'G','N','U',0};
    page[16] = 3; page[18] = 40;
    memcpy(page + 0x114, note, sizeof note);
    memcpy(page + 0x124, id, sizeof id);
    assert(seek_layout_build_matches(page, sizeof page, id));
    assert(!seek_layout_build_matches(NULL, sizeof page, id));
    assert(!seek_layout_build_matches(page, 0x137, id));
    /* Reject changes to every identity byte, not just missing symbols/version strings. */
    for (size_t i = 0; i < 0x138; ++i) {
        if (!(i < 7 || (i >= 16 && i <= 19) || i >= 0x114)) continue;
        page[i] ^= 1;
        assert(!seek_layout_build_matches(page, sizeof page, id));
        page[i] ^= 1;
    }
    return 0;
}
'''
with tempfile.TemporaryDirectory(prefix="plx-seek-layout-") as tmp:
    source = Path(tmp) / "test.c"
    binary = Path(tmp) / "test"
    source.write_text(SOURCE)
    subprocess.run(["cc", "-std=c99", "-Wall", "-Wextra", "-Werror", "-I", str(ROOT / "src"), str(source), "-o", str(binary)], check=True)
    subprocess.run([str(binary)], check=True)
print("seek layout identity: PASS")
