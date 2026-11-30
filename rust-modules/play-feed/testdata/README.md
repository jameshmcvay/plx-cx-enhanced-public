# Dolby Vision metadata fixtures

The conversion tests use the shared MIT-source dovi_tool fixtures documented in
[tests/fixtures/README.md](../../../tests/fixtures/README.md#dolby-vision-profile-7-rpu-fixtures).
`rpu_fixture_nal` adapts their start-code/payload representation into an HEVC NAL.
Tests add synthetic CM 4.0 extension blocks using libdovi’s safe defaults, assert both
CM 2.9 and CM 4.0 metadata are present, and derive a MEL variant from the FEL fixture.
They retain conversion,
CRC/damaged-metadata rejection, base-video preservation and repeated-keyframe checks.

The former 225-byte public-video sample is omitted from this publication tree because
its source record did not establish redistribution terms. No playback code changed.
