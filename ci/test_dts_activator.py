"""Offline packaging contracts; synthetic payloads, no device or firmware needed."""
import io
import os
from pathlib import Path
import tarfile
import tempfile
import unittest
from unittest.mock import patch
import dts_activator as dts

PREFIX = "usr/palm/services/" + dts.SOURCE_ID + "/"


def ipk(entries, timestamp=0):
    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode="w:gz") as tf:
        for name, data, kind in entries:
            member = tarfile.TarInfo(name)
            member.type = kind
            member.size = len(data) if kind == tarfile.REGTYPE else 0
            member.linkname = "elsewhere" if kind == tarfile.SYMTYPE else ""
            tf.addfile(member, io.BytesIO(data))
    result = b"!<arch>\n"
    for name, data in (("debian-binary", b"2.0\n"), ("control.tar.gz", b"unused"), ("data.tar.gz", stream.getvalue())):
        header = f"{name:<16}{timestamp:<12}{0:<6}{0:<6}{'100644':<8}{len(data):<10}`\n".encode()
        result += header + data + (b"\n" if len(data) % 2 else b"")
    return result


class Inputs(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.payload = {"activation.py": b"verified script", "bundle/cand.bin": b"verified payload"}
        self.entries = [(PREFIX + n, b, tarfile.REGTYPE) for n, b in self.payload.items()]
        pins = {n: dts.digest(b) for n, b in self.payload.items()}
        self.pins = patch.object(dts, "pinned_files", return_value=pins)
        self.pins.start()
        self.addCleanup(self.pins.stop)

    def read(self, entries=None, timestamp=0):
        path = self.root / "input.ipk"
        path.write_bytes(ipk(self.entries if entries is None else entries, timestamp))
        return dts.read_source(path)

    def test_rebuilt_container_accepts_identical_members(self):
        self.assertEqual(self.read(timestamp=17), self.payload)
        self.assertEqual(self.read(timestamp=32), self.payload)

    def test_changed_payload_rejected(self):
        entries = self.entries.copy()
        entries[0] = (entries[0][0], b"modified", tarfile.REGTYPE)
        with self.assertRaisesRegex(ValueError, "identity mismatch"):
            self.read(entries)

    def test_missing_payload_rejected(self):
        with self.assertRaisesRegex(ValueError, "missing pinned"):
            self.read(self.entries[:1])

    def test_duplicate_and_traversal_rejected(self):
        for extra in (self.entries[0], ("../escape", b"bad", tarfile.REGTYPE), ("/absolute", b"bad", tarfile.REGTYPE)):
            with self.subTest(extra=extra[0]), self.assertRaisesRegex(ValueError, "unsafe/duplicate"):
                self.read(self.entries + [extra])

    def test_symlink_member_rejected(self):
        entries = self.entries.copy()
        entries[0] = (entries[0][0], b"", tarfile.SYMTYPE)
        with self.assertRaisesRegex(ValueError, "regular files"):
            self.read(entries)

    def test_symlink_input_rejected(self):
        self.read()
        link = self.root / "link.ipk"
        link.symlink_to(self.root / "input.ipk")
        with self.assertRaisesRegex(ValueError, "regular local"):
            dts.read_source(link)

    def test_unselected_files_not_imported(self):
        self.assertEqual(self.read(self.entries + [(PREFIX + "service.js", b"not imported", tarfile.REGTYPE)]), self.payload)

    def test_no_opt_in_is_noop_and_stale_rejected(self):
        with patch.dict(os.environ, {}, clear=True):
            app = {"id": "com.beb.plxnative"}
            self.assertFalse(dts.stage(self.root, app, "stable"))
            marker = self.root / "usr/palm/applications" / app["id"] / dts.MARKER
            marker.parent.mkdir(parents=True)
            marker.write_bytes(dts.MARKER_BYTES)
            with self.assertRaisesRegex(ValueError, "stale"):
                dts.stage(self.root, app, "stable")

    def test_ci_rejects_even_debug_bundle_before_reading(self):
        for flag in ("CI", "GITHUB_ACTIONS"):
            with self.subTest(flag=flag), patch.dict(os.environ, {flag: "true", "PLX_DTS_ACTIVATOR_IPK": "unused"}, clear=True):
                with patch.object(dts, "read_source") as read:
                    with self.assertRaisesRegex(ValueError, "local"):
                        dts.stage(self.root, {"id": "com.beb.plxnative.debug"}, "debug")
                    read.assert_not_called()

    def test_archive_guard_rejects_ci_debug_bundle(self):
        for flag in ("CI", "GITHUB_ACTIONS"):
            app_id = "com.beb.plxnative.debug"
            name = "usr/palm/applications/" + app_id + "/" + dts.MARKER
            stream = io.BytesIO()
            with tarfile.open(fileobj=stream, mode="w") as tf:
                member = tarfile.TarInfo(name)
                member.size = len(dts.MARKER_BYTES)
                tf.addfile(member, io.BytesIO(dts.MARKER_BYTES))
            stream.seek(0)
            with tarfile.open(fileobj=stream, mode="r") as tf, patch.dict(os.environ, {flag: "true"}, clear=True):
                bundled, errors = dts.archive_errors(tf, {m.name: m for m in tf.getmembers()}, app_id)
                self.assertTrue(bundled)
                self.assertIn("firmware-derived activator bundling is local only, never CI", errors)

    def test_truncated_container_rejected(self):
        path = self.root / "truncated.ipk"
        path.write_bytes(ipk(self.entries)[:-10])
        with self.assertRaisesRegex(ValueError, "size/duplicate"):
            dts.read_source(path)

    def test_oversized_input_rejected(self):
        path = self.root / "large.ipk"
        with path.open("wb") as stream:
            stream.truncate(32 * 1024 * 1024 + 1)
        with self.assertRaisesRegex(ValueError, "32 MiB"):
            dts.read_source(path)

    def test_member_count_bounded(self):
        extra = [(f"unused/{i}", b"", tarfile.REGTYPE) for i in range(1024)]
        with self.assertRaisesRegex(ValueError, "member/size limits"):
            self.read(self.entries + extra)

    def test_stable_requires_explicit_local_opt_in(self):
        with patch.dict(os.environ, {"PLX_DTS_ACTIVATOR_IPK": "unused"}, clear=True):
            with self.assertRaisesRegex(ValueError, "local"):
                dts.stage(self.root, {"id": "com.beb.plxnative"}, "stable")


if __name__ == "__main__":
    unittest.main()
