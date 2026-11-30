"""Public build defaults: exercise make's actual compiler environment without building."""
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
NAMES = ("PLX_SENTRY_DSN", "PLX_POSTHOG_KEY", "PLX_SENTRY_DSN_DEV", "PLX_POSTHOG_KEY_DEV")


class PublicTelemetry(unittest.TestCase):
    def query(self, *args, supplied=None):
        env = {k: v for k, v in os.environ.items() if not k.startswith("PLX_") and k != "TELEMETRY"}
        env.update(supplied or {})
        return subprocess.run(["make", "-s", "print-cargo-env", "TELEMETRY_JSON=/dev/null", *args],
                              cwd=ROOT, env=env, text=True, capture_output=True)

    def test_default_ignores_inherited_credentials(self):
        result = self.query(supplied=dict.fromkeys(NAMES, "synthetic-endpoint"))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("synthetic-endpoint", result.stdout)

    def test_off_ignores_command_line_credentials(self):
        result = self.query("TELEMETRY=off", *[n+"=synthetic-endpoint" for n in NAMES])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("synthetic-endpoint", result.stdout)

    def test_default_ignores_local_config(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "telemetry.json"
            path.write_text('{"sentry_dsn_dev":"synthetic-endpoint","posthog_key_dev":"synthetic-key"}')
            result = self.query("TELEMETRY_JSON=" + str(path))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("synthetic-", result.stdout)

    def test_explicit_modes_only_pass_the_selected_pair(self):
        for mode, selected in (("production", NAMES[:2]), ("development", NAMES[2:])):
            with self.subTest(mode=mode):
                result = self.query("TELEMETRY=" + mode, supplied=dict.fromkeys(NAMES, "synthetic-endpoint"))
                self.assertEqual(result.returncode, 0, result.stderr)
                actual = dict(line.split("=", 1) for line in result.stdout.splitlines())
                for name in NAMES:
                    self.assertEqual(actual.get(name, ""), "synthetic-endpoint" if name in selected else "")

    def test_invalid_mode_fails(self):
        for mode in ("typo", "", "%", "production development"):
            with self.subTest(mode=mode):
                result = self.query("TELEMETRY=" + mode)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("TELEMETRY", result.stderr)

    def test_off_guard_accepts_only_empty_config_and_environment(self):
        with tempfile.TemporaryDirectory() as temp:
            stamp = Path(temp) / "stamp"
            env = {k: v for k, v in os.environ.items() if k not in NAMES}
            for valid_stamp, inherited in ((True, False), (False, False), (True, True)):
                with self.subTest(valid_stamp=valid_stamp, inherited=inherited):
                    stamp.write_text("features:release+tel:" + (hashlib.sha1(b"|||").hexdigest()[:12] if valid_stamp else "bad"))
                    supplied = {**env, **({NAMES[0]: "synthetic"} if inherited else {})}
                    result = subprocess.run(["python3", "-B", "ci/check-telemetry-off.py", str(stamp)], cwd=ROOT, env=supplied, capture_output=True)
                    self.assertEqual(result.returncode == 0, valid_stamp and not inherited)

    def test_public_workflow_callers_default_off(self):
        for name in ("release", "rc", "nightly"):
            content = (ROOT / f".github/workflows/{name}.yml").read_text()
            self.assertIn("telemetry: 'off'", content)
        content = (ROOT / ".github/workflows/build-package.yml").read_text()
        self.assertIn("default: 'off'", content)
        self.assertIn("if: inputs.telemetry != 'off'", content)


if __name__ == "__main__":
    unittest.main()
