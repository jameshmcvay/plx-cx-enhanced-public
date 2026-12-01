# PlxNative licensing

Copyright (c) 2026 Gleb Linnik and contributors.
PlxNative's own code is licensed under the GNU General Public License, version 3 or
(at your option) any later version: **GPL-3.0-or-later**. The complete license is in `LICENSE`.
There is no warranty, to the extent permitted by applicable law.

You may use, modify and redistribute this software, including selling copies, under those terms.
Third-party components retain their own licenses and copyrights; see `THIRD-PARTY-NOTICES.md`
and `licenses/`. Vendored headers are not PlxNative-owned code. Earlier MIT permissions remain
available for the versions and contributions originally offered under them; their original grant
is preserved in `licenses/PlxNative-historical-MIT.txt`. The GPL election does not revoke old grants.
Trademark guidance is separate in `TRADEMARKS.md` and does not narrow the copyright license.

The public installer does not bundle the LG webOS runtime libraries it calls (including
Starfish, ACB and libpf). Their absence from the installer alone does not establish that each
qualifies as a System Library under GPL section 1. That classification and the matching
source/distribution basis remain release-review items; this document does not grant an
additional linking exception. See [the runtime-source evidence](docs/cx-runtime-source-audit.md)
for the distinction between bundled runtime objects, ordinary platform libraries and
LG-specific interfaces, and the evidence still needed before binary publication.

Before conveying a binary, publish its matching complete source bundle and build instructions
next to that binary, at no additional charge, with clear version-specific directions. Retain the
source access required by GPL section 6(d); do not substitute a moving main-branch link. Include
required dependency sources, patches and configuration, and applicable installation information.
Existing source offers for older releases are not cancelled. No binary is published by this change.
