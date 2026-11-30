# Asset and branding review — 30 November 2026

Review of `fe548ac` in the local public staging export. The initial inventory changed no artwork or fixtures. The subsequent owner-approved
public-only cleanup is recorded below. Package IDs, TV state, remotes and approved app artwork remain unchanged.

The [inventory](asset-inventory.json) records a path, size, SHA-256, evidence group and
status for the initial **214 tracked assets** in its declared extension set: the prior 191
image/video/font files plus 23 binary media/metadata fixtures and HUD archives. At initial review, every
file was classified: 188 had a recorded source/generation/notice basis and 26 required
an explicit disposition. The current inventory has **209 assets**, with **17 fork identity
files** subsequently retained by explicit owner decision (see below). These are evidence statuses, not a legal clearance label.
Source-embedded SVG and names are also noted below, but not counted as separate files.

## Recorded provenance

| Material | Evidence and result |
| --- | --- |
| 52 ordinary UI icons | `THIRD-PARTY-NOTICES.md` distinguishes original work, Google Material, Feather and Heroicons inputs and modifications. Preserve notices and licence texts. |
| Dolby Vision format badge | Existing notice identifies the Commons source and modifications. The [Commons file record](https://commons.wikimedia.org/wiki/File:Dolby_Vision_(logo).svg) still describes PD-textlogo, while warning other restrictions may apply. This does not establish certification or a trademark permission. |
| 30 application fonts | Inter/Noto provenance, modifications and OFL text are recorded in `THIRD-PARTY-NOTICES.md` and `OFL.txt`; subtitle cuts have `pkg/fonts/subs/manifest.json`. |
| 14 test fonts | `tests/fixtures/make_ass_faces.py` generates solid-square glyphs with deterministic timestamps and explicitly states the repository licence applies. |
| 30 HUD example assets/archives plus one invalid SVG | Per-package manifests declare CC0-1.0 except classic, which declares GPL-3.0-or-later. The invalid SVG is a project negative-test input. Preserve each package's declaration, not one blanket licence for all HUDs. |
| 14 demo screenshots and 28 website media files | 116 demo source records carry source, hash, licence, author and attribution fields. All 35 existing still-manifest file hashes and all six film-output hashes match. `feel-glow*.png` are outside those output lists but have explicit source/derivation recipes in `tools/render-site-glows.py`. These are historical upstream UI/promotional captures, not proof of current fork branding. |
| Eight ACB measurement images | `docs/measurements/uri-acb-dass-2026-11-02.md` records the synthetic video and mock identity, plus saved artifact hashes. A stopped-screen capture was inspected and shows synthetic names/blocks. |
| Three dovi_tool RPUs | `tests/fixtures/README.md` records unmodified MIT-source test assets at revision `614c816b6446dcd1dbaf433403d499a6026fbb5a`. This is separate from the 225-byte sample discussed below. |
| Five generated media/metadata fixtures | ASS header/container: `tests/fixtures/make_ass_header_fixture.py`; DTS tone: `tests/fixtures/README.md`; GBK text: `rust-modules/media/src/ff_subtitle_charset_tests.rs`; compressed PGS/VobSub/SRT: `rust-modules/media/src/ff_image_subtitle_tests.rs`. Recipes describe generated captions/tones rather than extracted commercial film content. |
| Two toolkit icon files | Geometric toolbox SVG and raster derivative in `tools/tv-enhancements/app/`; fork source artwork. |

Licence/source records were inspected, not every historical third-party webpage independently
revalidated. Hash matching proves which bytes the records describe, not ownership of those bytes.

## Initial findings and recommendations

### 1. Seventeen fork identity files

`docs/branding/`, the two master PNGs and packaged icon/splash derivatives are traced to
the owner-approved SVGs. The startup mark is drawn PLX lettering with a blue X, not a font
embedded from an unlicensed typeface. The app icon deliberately follows a Plex-style chevron.

[Plex's published brand guidance](https://www.plex.tv/press/brand/) says use of its marks
requires express written permission and says not to recolour them. The page's direct fetch
returned 403 during this review; its indexed official content was available. The checkout
contains no permission record. This does not itself decide whether our drawing is a protected
mark or whether a particular use is permitted; that legal conclusion was not established.

**Recommendation:** keep the PLX/blue-X design direction and choose an independently drawn
public app symbol, such as an X-based mark, instead of relying on a recoloured Plex-style
chevron. Alternatively record an applicable permission/basis. No redesign is performed here.
Upstream's separate reservation in `TRADEMARKS.md` remains relevant to its original identity.

### 2. Four inherited website identity images

`site/icons/{apple-touch-icon,brand-mark,favicon-32,favicon-48}.png` are inherited, and the
brand mark was visually confirmed to be upstream's orange PLX artwork. They are not the
fork's approved blue-X identity. Replace/rederive them before presenting the website as
this fork. The inherited promotional screenshots/video may also show upstream identity;
retain as clearly attributed historical reference or regenerate for a public product site.

### 3. Three third-party badges and embedded donation/sponsorship copy

`docs/assets/sentry-wordmark-{dark,light}.svg` and
`site/icons/support_me_on_kofi_dark.png` are branded assets. No separate permission/provenance
record for these files was found in the fork's notices. Sentry files appear unreferenced;
the Ko-fi image and embedded SVG link to the upstream author's `0xbeb` account. Existing
website copy also refers to sponsorship that has not been established for this fork.

**Recommendation:** remove unused sponsor assets from the publication tree. Either remove
upstream donation UI or label it explicitly as supporting upstream; do not imply funds go
to the fork. Do not infer sponsorship from keeping the Sentry software dependency.

### 4. One metadata fixture without a recorded licence

`rust-modules/play-feed/testdata/p7-fel-rpu.bin` is a 225-byte metadata NAL, not a video.
Its README links a public sample via Kodi, but records no redistribution licence. Public
availability alone does not fill that evidence gap. The three separately recorded dovi_tool
fixtures already provide a candidate replacement source.

**Recommendation:** adapt the two consuming regression tests to a recorded-licence fixture,
prove they still exercise FEL/MEL conversion, CRC rejection and base-video preservation,
then omit the old sample from the publication snapshot. Do not silently drop coverage.

### 5. One historical panel photograph

`docs/screenshots/navblur-transition.jpg` is a real TV photograph, intentionally excluded
from screenshot regeneration. Inspection shows blurred programme artwork; it is not mapped
to the demo asset manifest. The photo's technical context is documented, but the pictured
media's source/redistribution basis was not found.

**Recommendation:** preserve it privately as technical evidence and use a synthetic/demo
replacement or a textual description in the public document. Do not overwrite the original.

## Publication mechanics

Deleting an asset in a new commit does not remove it from earlier reachable commits. If the
chosen disposition is to omit a file from public redistribution altogether, make the final
publication from a fresh audited snapshot after cleanup, or explicitly review all historical
copies. Preserve this staging history and the original LG backup locally. Do not change the
private source repository's visibility to achieve this.

The review is complete as an inventory and decision record. Publication is still conditional
on those dispositions; it is not blocked by an unclassified mass of assets. Rootkit has none
of these media/branding dependencies and can be considered separately.

## Approved public-only cleanup

Completed after the owner approved the bounded cleanup, with these dispositions:

- Website identity: four PNGs now derive from the approved PLX/blue-X startup paths.
  The app icon and splash derivatives remain byte-identical. The recipe is in
  [branding/README.md](branding/README.md).
- Sponsorship: removed the three unused/third-party badges, upstream donation links
  from pages and generators, and the inherited Sentry sponsorship claim. Software
  dependencies, licence notices and upstream copyright attribution remain.
- Panel photograph: omitted from this tree; its technical observation remains in
  `glass-hardware-budget.md`. The original was verified byte-identical in the private
  checkout before removal: SHA-256
  `27916a7d8007afcf9c5531626cace6f8797a780e9e6f9f7b666fd9c2d06ff3f5`.
- RPU: omitted the 225-byte sample. Tests use the shared MIT-source FEL fixture and
  synthesize CM 4.0 extension blocks with libdovi's safe defaults. A strengthened
  assertion first failed because the replacement alone contained no CM 4.0 metadata;
  the generated extension preserves nonempty CM 2.9/4.0 coverage for FEL and MEL.
  Damaged-metadata rejection, base/static-HDR byte preservation and repeat-keyframe
  checks remain. No playback implementation changed.

All five disposition groups now have a recorded decision. This publication candidate
uses fresh history, excluding the omitted assets; the prior staging history is
preserved separately. Nothing has been published, and this cleanup does not clear historical
marketing captures for use as current fork product screenshots.

## Final owner disposition

On 30 November 2026 the owner explicitly retained the approved blue-chevron app
icon for the public fork and declined the proposed blue-X alternative. The approved
PLX/blue-X splash also remains unchanged. This closes the design choice; it does not
assert third-party permission or make a legal determination. The candidate contains
all 209 reviewed assets with unchanged bytes. No alternative icon is included.
