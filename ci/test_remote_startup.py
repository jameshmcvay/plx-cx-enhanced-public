"""The optional remote companion cannot delay or fail SSH's successful return."""
import importlib.util
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("remote_startup", ROOT / "tools/cx-remote/startup_patch.py")
startup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(startup)


class RemoteStartupTests(unittest.TestCase):
    def test_native_observer_and_supervisor_policy(self):
        with tempfile.TemporaryDirectory() as root:
            binary = str(Path(root) / "watch")
            subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror", "-Os",
                            str(ROOT / "tools/cx-remote/watch.c"), "-o", binary], check=True)
            subprocess.run([binary, "--self-test"], check=True)
            subprocess.run([binary, "--service-self-test"], check=True)

    def test_unknown_startup_is_never_patched(self):
        with self.assertRaises(ValueError):
            startup.extend(b"#!/bin/sh\necho different SSH setup\n")

    def test_hook_failure_is_async_and_cannot_own_the_ssh_lock(self):
        self.assertIn("9>&-", startup.HOOK)
        with tempfile.TemporaryDirectory() as root:
            root = Path(root)
            helper = root / "start.sh"
            helper.write_text("#!/bin/sh\nsleep 2\nexit 7\n")
            helper.chmod(0o755)
            hook = startup.HOOK.replace("/var/lib/plx-remote/start.sh", str(helper)).replace("/tmp/plx-remote-boot.log", str(root / "boot.log"))
            script = root / "startup.sh"
            script.write_text("#!/bin/sh\nset -eu\nexec 9>" + str(root / "lock") + "\n" + hook + "\nexit 0\n")
            subprocess.run(["sh", "-n", str(script)], check=True)
            # A synchronous hook times out; a propagated helper failure returns 7.
            subprocess.run(["sh", str(script)], timeout=1, check=True)


if __name__ == "__main__":
    unittest.main()
