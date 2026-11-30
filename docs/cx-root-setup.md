# CX root access and public setup status

**Root provisioning source is public; installation remains a reviewed manual procedure.**
The Plx package does not provision persistent root or make itself immune to Developer
Mode expiry. Our recorded setup runs without ongoing Developer Mode. The separate
[CX rootkit source](https://github.com/jameshmcvay/lg-cx-rootkit-public/tree/43e7f36147c3822083f1336f202e552f26720ba5) provides its guarded initial-access helper,
preserved SSH baseline and provisioning/recovery documentation at revision `43e7f36147c3822083f1336f202e552f26720ba5`.
This page maps the dependencies; it is not a fresh-install command sequence.

## Which repository does what?

| Component | Access status (rootkit checked 30 November 2026) | Purpose and limits |
| --- | --- | --- |
| [DTS source kit](https://github.com/jameshmcvay/lg-cx-dts-passthrough-public) | Public | Rebuilds the firmware-derived audio inputs and provides temporary activation on the qualified CX. Its documented installation starts with Developer Mode. It does not install persistent SSH or boot hooks. |
| [Root research](https://github.com/jameshmcvay/lg-venc-root) | Public | The current README describes a GFX-device physical-memory/root proof of concept, despite the repository name. It is research, not the consolidated CX maintenance-access or app-retention installer. Offline findings for other models do not qualify Plx enhancements on them. |
| [CX rootkit](https://github.com/jameshmcvay/lg-cx-rootkit-public/tree/43e7f36147c3822083f1336f202e552f26720ba5) | Public source | Guarded CX temporary-root helper, preserved SSH baseline, dependency pins, offline bundle preparation and manual provisioning/recovery documentation. Not an automatic installer. |
| [Plx startup toolkit](../tools/tv-enhancements/README.md) | In this staging export | Adds the countdown and enhancement controllers to an already provisioned root setup. It does not establish the underlying root SSH or Homebrew boot callback. |

The CX baseline is **OLED55CX6LA / O20B0 / firmware 04.64.00**. Do not substitute
another firmware or model based on broader root-research results.

## The recorded dependency chain

1. Owner-configured Developer Mode access supplied the initial SSH connection.
   The guarded temporary-root helper used that connection; it did not enrol the TV
   in Developer Mode or obtain a developer key.
2. The recorded Homebrew Channel **0.7.3** package supplied its elevation mechanism,
   boot service and **Dropbear 2022.83**. Exact package and binary hashes are preserved
   in the rootkit; a version label alone is not sufficient to select replacements.
3. Homebrew's elevated persistent activity invoked the SSH startup script. It started
   key-only root SSH independently of Developer Mode, using the owner's public key
   and the TV's private host identity.
4. A separate, firmware-specific app-preservation arrangement retained developer apps.
   Developer Mode was removed on the recorded set. This is not a generic instruction
   to remove the app or create its marker: previous marker/token conflicts are recorded.
5. Plx's companion installers later extended that startup with guarded controllers.
   The startup kit reapplies selected temporary enhancements after a real reboot.

Steps 2–4 write persistent configuration to writable TV storage. They are not RAM-only,
even though the initial root credential patch and audio enhancements are volatile.
The record does not involve replacing stock firmware boot code or flashing a donor EPK.
Persistent installation and root access do not themselves keep DTS active after reboot.

## What is established

The preserved October baseline records root SSH returning after an owner power cycle,
password authentication disabled, Developer Mode absent, the Homebrew boot activity
returning and the installed DTS app retained. Later Plx startup extensions have separate
records. The SSH-only baseline must not overwrite a newer extended startup script.

The rootkit's November consolidation preserved the baseline and tested offline bundle
preparation. It did not repeat TV provisioning. Its preparer verifies supplied dependencies
and a public key, then writes a local bundle; it does not install or connect to a TV.
Firmware upgrades, other models, an automated fresh install and a complete automatic
uninstall are not qualified by those records. Reliable USB standby power or Wi-Fi wake
is not established by persistent SSH either.

## Public provisioning references and remaining limits

Use the reviewed public rootkit revision above:

- [Dependency inputs](https://github.com/jameshmcvay/lg-cx-rootkit-public/blob/43e7f36147c3822083f1336f202e552f26720ba5/docs/DEPENDENCIES.md) — official Homebrew Channel 0.7.3 and pinned Dropbear extraction.
- [Manual persistence procedure](https://github.com/jameshmcvay/lg-cx-rootkit-public/blob/43e7f36147c3822083f1336f202e552f26720ba5/docs/PERSISTENCE.md) — provisioning responsibilities and safeguards.
- [Recovery procedure](https://github.com/jameshmcvay/lg-cx-rootkit-public/blob/43e7f36147c3822083f1336f202e552f26720ba5/docs/PERSISTENCE-RECOVERY.md) — required owner backups and recovery limits.
- [Historical persistence validation](https://github.com/jameshmcvay/lg-cx-rootkit-public/blob/43e7f36147c3822083f1336f202e552f26720ba5/docs/PERSISTENCE-VALIDATION.md) — what was actually tested on the recorded CX.

The [rootkit source/dependency audit](cx-rootkit-public-audit.md) and source publication
are complete. Publication does not repeat TV provisioning, qualify another model or
firmware, or provide an automatic installer/uninstaller. Do not substitute the DTS
activator or the GFX research POC for this provisioning dependency.

Plx's Developer Mode independence remains a property of the provisioned CX, not a
feature obtained merely by installing its IPK. Keep client private keys, TV host keys,
raw household logs and firmware packages out of published source. The rootkit source
publication did not contact the TV or install anything. Plx source publication does not qualify a binary installer.
