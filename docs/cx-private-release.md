# Personal CX release build

For the public source staging edition, see [locally rebuilt DTS inputs](cx-dts-build.md).
The instructions below retain the historical private-build environment variable names.

The household install uses `com.beb.plxnative`, normal artwork and the release
feature set/profile. The standalone startup kit, its native client role, DTS
worker, privacy controller, USB controller and Rakuten shortcut target that
identity. A debug install cannot control those stable-only companion endpoints.

This is a private, firmware-specific installation on the owner's CX. Public
release workflows retain their normal payload restrictions. Local packaging of
the owner's pinned activator requires both explicit inputs:

```sh
PLX_PRIVATE_CX_BUILD=1 \
PLX_DTS_ACTIVATOR_IPK=/absolute/private/path/to/activator.ipk \
make FLAVOR=stable RELEASE=1 ipk
```

`PLX_PRIVATE_CX_BUILD` is refused under CI/GitHub Actions. It does not enable
native developer features or bypass the stable package's feature checks. Do not
publish the resulting private payload. Every later build/deploy invocation must
retain `FLAVOR=stable RELEASE=1`; verify the installed package's binary hash and
`features=release` boot log, not its artwork alone.

## Migration from the developer install

Keep the debug app, its DB8 record and copies of all controller files until the
release installation and startup flow pass. Close both app instances before
copying state. Back up both DB8 namespaces and all generated role files privately;
credentials must never enter repository files or command output.

`ci/cx_release_state.py` converts only a completed debug record using the CX's
existing DB8 ACL-protected auth format. It preserves session/client identity,
preferences, profile, consent and recents, adjusts the auth context for stable,
and starts a fresh operation ledger. It refuses ciphertext and pending auth or
imports. Compare the original records again immediately before writing; preserve
the target's DB8 revision for a compare-and-swap update. Verify a readback and the
release helper's successful auth load. No Plex viewing records are changed.

Install the actual stable IPK. Restore the old companion's generated native roles
using its guarded uninstall before replacing it. Preserve startup choices and
receipts, update the remote/USB controllers with exact-file backups, and install
the newly built bridge and companion. Provision privacy for the stable app UID.
The SSH bootstrap's preserved baseline and recorded provisioning/recovery sequence
are maintained in the private [LG CX rootkit](https://github.com/jameshmcvay/lg-cx-rootkit/tree/main/persistence).
Its offline preparer is not an automatic TV installer. Preserve the current
Plx-extended startup and use each companion's guarded rollback; do not replace it
with the historical SSH-only baseline.
A full restart verifies fresh DTS views, native role provisioning, the four
startup steps and Rakuten's stable launch target. Retire the debug tile only after
successful migration; retain recovery backups.

## Compatibility review

The identity migration adds no native-library calls, ABI layouts or DSP patches.
The LS2 bridge still authenticates one named regular client; only its exact name
and generated executable role change. Helper executable checks remain exact paths.
DTS receipts must match the running install, and each packaged audio worker gets
its own app identity. Existing firmware hashes and one-attempt activation guards
remain in force. Device qualification of the new identity is separate from the
historical debug-install checks in `cx-enhancements-prompt.md`.

## Fresh-jail registry preparation

A newly installed app jail can contain the firmware libraries but no GStreamer
registry: the quiet preparation entry intentionally exits before SDL/GStreamer.
Before hardware activation, the worker seeds that missing cache from the host's
current registry using exclusive creation. An existing regular cache is preserved;
symlinks are refused. This changes only the app jail, not the host registry or
firmware. The subsequent bind journal and pinned library/plugin checks are unchanged.

The first stable device run exposed the absent file after successful hardware
activation; it stopped with `REPAIR_REQUIRED` without publishing readiness.
A full reboot is required before testing the corrected fresh setup, because an
unrecorded staging directory is deliberately not adopted by the repair path.

## Device qualification, 2026-11-01

The final stable package was built from `0ef2d858` with IPK SHA-256
`fb9de54d5c57c69e017513675b23dc5dce48209d5a351ce3036c65fede0f5961`.
All 87 installed package files matched the artifact. The complete host gate and
actual-IPK packaging/ELF checks passed before installation.

A full reboot exercised the automatic 20-second countdown and real workers.
All four rows reached `active`, the coordinator reached `complete`, and no
restart guard remained. The fresh-jail registry was created successfully; the
stable readiness receipt, ARC library and registry hashes matched. Generated
native roles matched their guarded installed form. A subsequent normal launch
reported `features=release` and loaded the stored session; no developer remote
FIFO existed. The installed UI contains `USB Ethernet Remap (eth0)`.

The private migration preserved sign-in/settings and startup preferences. The
startup bridge, companion, remote and USB controllers target stable. The debug
installation is retired after qualification, with its installed files, IPK,
DB8 record and old controller configuration backed up privately. The old
standalone DTS Activator was already removed; stable contains the pinned private
activator payload. No Plex viewing records were changed for this verification.

Playback audibility and a physical Rakuten press were not retested in this
session; the startup receipts and running observer are the device evidence.
The USB wake experiment did not establish remote wake. Both temporary wake
settings were restored and checked after reboot; see [the standby findings](cx-usb-standby.md).
