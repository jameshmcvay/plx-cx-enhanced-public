"""Prepare a guarded SSH startup extension offline; never contacts the TV."""
import hashlib
from pathlib import Path
import sys

ORIGINAL = "3f51cd1a6097979b82b9d8a3e4194ad8cbc5bd9021d75f7a7d5cef570d51e105"
HOOK = ('[ ! -x /var/lib/plx-remote/start.sh ] || '
        '(/bin/sh /var/lib/plx-remote/start.sh || :) '
        '</dev/null >>/tmp/plx-remote-boot.log 2>&1 9>&- &')


def extend(original):
    if hashlib.sha256(original).hexdigest() != ORIGINAL:
        raise ValueError("SSH startup differs from the reviewed original; inspect before extending")
    lines = original.decode("ascii").splitlines()
    result = []
    count = 0
    for line in lines:
        result.append(line)
        if line.strip() == "touch /tmp/webosbrew_startup":
            result.append(line[:len(line) - len(line.lstrip())] + HOOK)
            count += 1
    if count != 2:
        raise ValueError("expected both verified-SSH success paths")
    return ("\n".join(result) + "\n").encode("ascii")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("usage: startup_patch.py ORIGINAL OUTPUT")
    output = Path(sys.argv[2])
    # No accidental overwrite of the source, prior evidence or an existing candidate.
    with output.open("xb") as target:
        target.write(extend(Path(sys.argv[1]).read_bytes()))
