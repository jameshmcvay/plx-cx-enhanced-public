"""Exercise preserved-canvas exports without changing tracked artwork."""
import importlib.util
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
try:
    import numpy  # noqa: F401 — the optional artwork tool depends on both libraries
    from PIL import Image, ImageDraw
    HAVE_ARTWORK_DEPS = True
except ImportError:
    HAVE_ARTWORK_DEPS = False

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location('mkicons', ROOT / 'tools/mkicons.py')
icons = importlib.util.module_from_spec(spec)
if HAVE_ARTWORK_DEPS:
    spec.loader.exec_module(icons)

@unittest.skipUnless(HAVE_ARTWORK_DEPS, "artwork export requires Pillow and NumPy")
class CanvasTests(unittest.TestCase):
    def run_export(self, extra, size=(80, 80)):
        with tempfile.TemporaryDirectory(dir=ROOT / 'pkg') as tmp:
            root = Path(tmp)
            source = root / 'master.png'
            image = Image.new('RGB', size, '#0d1519')
            ImageDraw.Draw(image).rectangle((10, 8, 25, 33), fill='#5cc8e8')
            image.save(source)
            args = ['mkicons', str(source), '--sizes=80', '--out-dir=' + str(root), *extra]
            with patch.object(sys, 'argv', args):
                icons.main()
            return image, Image.open(root / 'icon.png').copy()

    def test_canvas_preserves_asymmetric_art_and_padding(self):
        source, result = self.run_export(['--fit=canvas'])
        self.assertEqual(source.tobytes(), result.tobytes())

    def test_badge_does_not_shift_frame(self):
        source, result = self.run_export(['--fit=canvas', '--badge=DEV'])
        self.assertEqual(source.crop((0, 0, 80, 60)).tobytes(),
                         result.crop((0, 0, 80, 60)).tobytes())
        self.assertNotEqual(source.tobytes(), result.tobytes())

    def test_default_still_fits_ink(self):
        source, result = self.run_export([])
        self.assertNotEqual(source.tobytes(), result.tobytes())

    def test_invalid_fit_refused(self):
        with self.assertRaisesRegex(SystemExit, '--fit must'):
            self.run_export(['--fit=typo'])

    def test_non_square_canvas_refused(self):
        with self.assertRaisesRegex(SystemExit, 'square master'):
            self.run_export(['--fit=canvas'], (80, 60))

    def test_canvas_band_conflict_refused(self):
        with self.assertRaisesRegex(SystemExit, 'cannot select'):
            self.run_export(['--fit=canvas', '--band=0'])

if __name__ == '__main__':
    unittest.main()
