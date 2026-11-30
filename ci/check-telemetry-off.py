#!/usr/bin/env python3
"""Refuse a telemetry-off artifact whose build configuration contains endpoints."""
import hashlib
import os
from pathlib import Path
import sys


def check(stamp):
    names = ("PLX_SENTRY_DSN", "PLX_POSTHOG_KEY", "PLX_SENTRY_DSN_DEV", "PLX_POSTHOG_KEY_DEV")
    if any(os.environ.get(name) for name in names):
        raise ValueError("telemetry-off workflow received endpoint credentials")
    empty = hashlib.sha1(b"|||").hexdigest()[:12]
    if not stamp.read_text().strip().endswith("+tel:" + empty):
        raise ValueError("telemetry-off build has a nonempty telemetry configuration")


if __name__ == "__main__":
    try:
        check(Path(sys.argv[1]))
    except (OSError, ValueError, IndexError) as error:
        raise SystemExit("Telemetry-off check failed: " + str(error))
    print("PASS: telemetry-off build configuration; no endpoints configured")
