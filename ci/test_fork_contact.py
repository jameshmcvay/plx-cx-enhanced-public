import contextlib
import ast
import io
import tempfile
from unittest.mock import patch
import json
from pathlib import Path
import unittest
ROOT = Path(__file__).resolve().parents[1]

class ForkContact(unittest.TestCase):
    def test_no_inherited_support_claims_in_active_catalogs(self):
        for path in (ROOT/'locales').glob('*/settings.json'):
            text = path.read_text()
            self.assertNotIn('support@plxnative.com', text, str(path))
            if path.parent.name == 'en':
                self.assertNotIn('in Germany', text)
            self.assertNotIn('Security Advisories for GLinnik21/plx-native', text, str(path))

    def test_public_issues_are_not_a_private_reporting_route(self):
        catalog=json.loads((ROOT/'locales/en/settings.json').read_text())
        body=catalog['settings.legal.contact.body']['value']
        self.assertIn('jameshmcvay/plx-cx-enhanced-public/issues',body)
        self.assertNotIn('not yet published', body)
        self.assertNotIn('publication pending', body)
        self.assertIn('Do not post',body)
        self.assertIn('not configured',body)


class StagingDestinations(unittest.TestCase):
    def test_dependabot_version_updates_require_separate_activation(self):
        # GitHub runs Dependabot even when repository Actions are disabled.
        for name in ("dependabot.yml", "dependabot.yaml"):
            self.assertFalse((ROOT / ".github" / name).exists(), name)
        self.assertTrue((ROOT / "ci/dependabot.disabled.yml").is_file())

    def test_nightly_commands_advertise_nothing_and_do_not_query_github(self):
        import nightly
        with patch.object(nightly, "_nightly_releases", side_effect=AssertionError("staging queried GitHub")):
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                self.assertEqual(nightly.cmd_latest_json("example/staging"), 0)
            self.assertEqual(json.loads(output.getvalue()), {"available": False})
            with tempfile.TemporaryDirectory() as temp, contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(nightly.cmd_repo_json("example/staging", temp), 0)
                self.assertEqual(json.loads((Path(temp)/"repo.json").read_text()), {"packages": []})

    def test_site_origins_are_explicit_unconfigured_placeholders(self):
        import nightly
        self.assertTrue(nightly.SITE_ORIGIN.endswith(".invalid"))
        tree = ast.parse((ROOT/"tools/render-doc-page.py").read_text())
        values = {n.targets[0].id: ast.literal_eval(n.value) for n in tree.body
                  if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name)
                  and n.targets[0].id == "SITE_ORIGIN"}
        self.assertEqual(values["SITE_ORIGIN"], nightly.SITE_ORIGIN)
        self.assertEqual((ROOT/"site/CNAME").read_text().strip(), nightly.SITE_ORIGIN.removeprefix("https://"))

    def test_site_has_no_upstream_download_or_privacy_defaults(self):
        text = (ROOT/"site/index.html").read_text()
        for suffix in ("/releases", "/blob/main/PRIVACY.md", "/issues?q=is%3Aissue"):
            self.assertNotIn('href="https://github.com/GLinnik21/plx-native'+suffix+'"', text)
        self.assertNotIn('href="https://repo.webosbrew.org/apps/com.beb.plxnative/"', text)
        self.assertIn('Public staging', text)
        self.assertIn('cp site/staging.html _site/staging.html', (ROOT/'.github/workflows/pages.yml').read_text())
        self.assertIn('Disallow: /', (ROOT/"site/robots.txt").read_text())

    def test_dashboard_has_no_automatic_upstream_data_source(self):
        text = (ROOT/"site/ci/index.html").read_text()
        self.assertNotIn('const REPO = "GLinnik21/plx-native"', text)
        self.assertNotIn('const RAW = "https://raw.githubusercontent.com/', text)
        self.assertIn('const RAW = "./";', text)

if __name__ == '__main__': unittest.main()
