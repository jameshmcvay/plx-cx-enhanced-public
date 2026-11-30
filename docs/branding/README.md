# Plx approved branding

Current direction: an unframed uppercase ivory PL with a blue X, centred on a
dark splash screen. The approved app icon keeps Kestrel's rounded tile and palette
with a Plex-inspired blue chevron.

- `plx-startup-mark.svg`: standalone transparent startup wordmark, with no badge or border.
- `plx-startup-screen.svg`: centred 1920×1080 startup composition.
- `plx-app-icon.svg`: owner-approved launcher icon design.
- `plx-branding-preview.svg`: side-by-side review sheet.
- `plx-concept.svg`: superseded lowercase first concept, retained for design history.

All new shapes are SVG paths, with no font dependency in the actual assets.
Colours and tile geometry follow the owner's Kestrel asset. The chevron is drawn
here with reference to the [Plex brand](https://www.plex.tv/press/brand/), not
presented as the official Plex app. Plex's published brand guidance requires
permission to use its marks. The owner explicitly chose to retain this approved
blue-chevron design for the public fork on 30 November 2026; the blue-X alternative
was declined. This records the design decision, not a finding of third-party permission. The approved icon and unframed splash now supply the packaged artwork; the app's
visible title is Plx. Existing package/service IDs remain unchanged so the private
installation and startup companions retain their established identities.

The [public asset review](../asset-review.md) records the specific publication decisions;
this design approval is preserved and no replacement has been made by that review.

## Regenerate packaged artwork

From the repository root, with CairoSVG, Pillow and NumPy installed:

```sh
python3 - <<'PY_RENDER'
from pathlib import Path
import cairosvg
for source, target, width, height in (
    ('plx-app-icon.svg', 'logo-master.png', 1024, 1024),
    ('plx-startup-screen.svg', 'splash-master.png', 1920, 1080),
):
    cairosvg.svg2png(url=str(Path('docs/branding') / source),
                    write_to=str(Path('assets') / target),
                    output_width=width, output_height=height,
                    background_color='#0d1519')
PY_RENDER
python3 tools/mkicons.py assets/logo-master.png --fit=canvas --splash=assets/splash-master.png
python3 tools/mkicons.py assets/logo-master.png --fit=canvas --out-dir=pkg/dev --sizes=80,130 --badge=DEV
python3 tools/mkicons.py assets/logo-master.png --fit=canvas --out-dir=pkg/nightly --sizes=80,130 --badge=NIGHTLY --badge-fill='#cdd3dd'
```

`--fit=canvas` preserves the approved frame instead of enlarging its outline as if
it were the logo. Stable icons have no development badge. The flavour badges are
bottom overlays and do not move the frame.

## Website identity derivatives

The public staging website uses the approved startup wordmark rather than the app
chevron or upstream orange logo. Regenerate its four square PNGs with CairoSVG:

```sh
python3 - <<'PY_RENDER'
from pathlib import Path
import cairosvg
source = Path('docs/branding/plx-startup-mark.svg').read_text()
body = source[source.index('<path'):source.rindex('</svg>')]
svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256">'
       '<rect width="256" height="256" fill="#0d1519"/>'
       '<g transform="translate(-4 0)">' + body + '</g></svg>')
for name, size in [('brand-mark', 256), ('apple-touch-icon', 180),
                   ('favicon-32', 32), ('favicon-48', 48)]:
    cairosvg.svg2png(bytestring=svg.encode(), write_to=f'site/icons/{name}.png',
                    output_width=size, output_height=size)
PY_RENDER
```

This does not regenerate or change any packaged app icon or splash.
