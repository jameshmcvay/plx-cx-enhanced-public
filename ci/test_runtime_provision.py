"""Runtime source provisioning must verify bytes before replacing prepared materials."""
import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from runtime_provision import provision


class ProvisionTests(unittest.TestCase):
    def test_correct_cached_material_needs_no_acquisition(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / 'recipe.tar.gz'
            path.write_bytes(b'correct')
            record = {'path': path.name, 'sha256': hashlib.sha256(b'correct').hexdigest()}
            self.assertEqual(provision(record, root, root / 'cache'), path)

    def test_wrong_recipe_bytes_do_not_replace_previous_output(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / 'recipe.tar.gz'
            path.write_bytes(b'previous')
            record = {'path': path.name, 'sha256': '0' * 64,
                      'acquisition': {'kind': 'git'}}
            with patch('runtime_provision.git_archive', return_value=b'wrong'):
                with self.assertRaisesRegex(ValueError, 'prepared runtime archive checksum'):
                    provision(record, root, root / 'cache')
            self.assertEqual(path.read_bytes(), b'previous')

    def test_verified_recipe_is_published(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            record = {'path': 'recipe.tar.gz', 'sha256': hashlib.sha256(b'correct').hexdigest(),
                      'acquisition': {'kind': 'git'}}
            with patch('runtime_provision.git_archive', return_value=b'correct'):
                path = provision(record, root, root / 'cache')
            self.assertEqual(path.read_bytes(), b'correct')


if __name__ == '__main__':
    unittest.main()
