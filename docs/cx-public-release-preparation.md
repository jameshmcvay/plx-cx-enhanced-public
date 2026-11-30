# CX enhanced public release preparation

## Repository identity

- Private working repository: `jameshmcvay/plx-cx-enhanced`.
- Proposed public edition: `jameshmcvay/plx-cx-enhanced-public`.
- Upstream: [GLinnik21/plx-native](https://github.com/GLinnik21/plx-native).

The repository rename does not rename the installed app, its service identities,
local checkout, or stable companion endpoints. Keep the working repository private.
The public edition is a planned destination, not an available release.

## Before publishing

1. Prepare and inspect a sanitised source export. Audit tracked files, generated
   artifacts and any history that would be published for credentials, household
   identifiers, firmware dumps and private payloads. Preserve source attribution,
   licensing and notices. Do not flip the existing repository's visibility.
2. Keep the firmware-derived DTS bundle out of public installers. Local builds now
   accept per-file verified inputs from the pinned public DTS source kit; see
   [DTS build integration](cx-dts-build.md). This removes the old private-IPK
   dependency, but does not grant redistribution rights or add an on-TV import flow.
3. The app's launcher title is **Plx**. The approved unframed PLX splash and blue
   chevron icon follow the owner's Kestrel palette; sources and regeneration
   instructions are in [branding](branding/README.md). They are integrated into
   the local package assets, not yet deployed to the TV.
   Resolve the name overlap with upstream's reserved PLX identity before publishing.
   Follow upstream's
   [brand guidance](../TRADEMARKS.md). Review companion service and app identities
   together before changing them; the startup toolkit currently targets the
   household stable identity.
4. Audit fork-specific downloads, update channels, telemetry configuration and
   CI publishing destinations. Remove claims of upstream sponsorship or support
   for this fork. A renamed repository alone does not change these settings.
5. Make the root/persistence guidance and required dependencies accessible.
   The [public setup map](cx-root-setup.md) records the private rootkit dependency
   and [verified official Homebrew/Dropbear source](cx-rootkit-public-audit.md).
   Review and export that repository for publication separately. The public GFX root research and DTS
   activator are not replacements for its persistent-access provisioning guide.
6. Build through the release workflow with `FLAVOR=stable RELEASE=1`, verify the
   actual artifact and its licence/payload inventory, and qualify the public
   installation path separately from our existing private installation. Publish
   supported firmware scope, known limitations and recovery instructions.

No public repository, release tag or public binary is created by this identity
and documentation preparation. See the [release skill](../.agents/skills/cut-release/SKILL.md)
for the release gates and [private procedure](cx-private-release.md) for the
existing household build's different payload constraints.
