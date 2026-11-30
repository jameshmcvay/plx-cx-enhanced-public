# Rootkit public-export review — 29 November 2026

Reviewed private rootkit commit `4b2992990cf1c9c34d4a7595f47d772ea6d30f22`.
No repository visibility, rootkit source or TV state was changed.

## Source and history

- 21 tracked files; 33 unique blobs reachable from all locally available refs.
- Credential-pattern scan found no matches in those blobs. No binary/firmware,
  personal host-path, private-LAN-address or MAC-address candidates were found.
- Two available known private literals from the Plx private-file guard were compared
  against reachable objects; neither matched. This is a bounded comparison, not
  a claim to know every secret the owner has ever used.
- Commit metadata contains personal email addresses. Use a new source snapshot
  with fresh history and a GitHub noreply identity instead of publishing that history.
- The source carries an MIT licence and provenance notes. Preserve them. The
  persistence evidence index contains file names and hashes, not the private logs.
- The GitHub workflow runs offline fixture checks with read-only repository access;
  it does not publish or install. Keep it disabled in a staging export until reviewed.

This is an export/privacy review, not a new exploit correctness audit, a guarantee
that pattern matching finds every secret, or a fresh device qualification. The
history scope is the refs present in the local clone, not deleted remote objects,
GitHub Actions artifacts, releases, issues or other account-side records. A fresh
export must copy tracked files only, not ignored inputs, `.git`, logs or keys.

## Official dependencies verified

The [official Homebrew Channel v0.7.3 release](https://github.com/webosbrew/webos-homebrew-channel/releases/tag/v0.7.3)
currently supplies
[`org.webosbrew.hbchannel_0.7.3_all.ipk`](https://github.com/webosbrew/webos-homebrew-channel/releases/download/v0.7.3/org.webosbrew.hbchannel_0.7.3_all.ipk).
Downloaded into temporary host storage and inspected without executing or installing it:

| Item | Result |
| --- | --- |
| IPK size | 1,699,858 bytes |
| IPK SHA-256 | `d10bf3c753551d7c72fb7a92b20fcd2317e502a220ac668ba8e76f6ea78b363c` — matches rootkit baseline |
| Bundled `usr/palm/services/org.webosbrew.hbchannel.service/bin/dropbear` | SHA-256 `8f5b03abd1075b843eba4b204de380cd30f7cb2940090f7c13276b54aab70f20` — matches baseline |
| Bundled `elevate-service` | Present; inspected as archive data only |

Both pinned inputs are obtainable from one official release package. No substitute
binary or private download is required. A public preparer can guide users to that
package and its bundled Dropbear while preserving the existing hash checks. This
observation does not promise the download will remain hosted or qualify upgrades.
The third-party package should remain an external dependency, with its own notices
and terms, rather than being copied into the rootkit's MIT source repository.

## Historical recommendations (completed by source publication)

Prepare a separate local rootkit source export with fresh history. Retain the
exact SSH startup, guards, tests, licence and historical validation boundaries;
add the verified official dependency source and a safe offline extraction path.
Clarify private-workspace references in the recovery guide without copying raw
recovery evidence. Run the existing offline tests and repeat the export scan.

Do not present that as an automatic TV installer: app retention and Homebrew
provisioning remain the recorded manual sequence, and full automatic rollback is
not qualified. Publish only after reviewing the concrete export; then link its
public revision from Plx. The existing private repository can remain unchanged.

## Publication outcome — 30 November 2026

The owner-approved [public source repository](https://github.com/jameshmcvay/lg-cx-rootkit-public/tree/43e7f36147c3822083f1336f202e552f26720ba5) is published at `43e7f36147c3822083f1336f202e552f26720ba5`.
The public Git tree matches all 28 local tracked files and modes. The source passed
59 offline tests, startup shell syntax and the private-value/credential scan. GitHub
Actions is disabled at repository level as well as in the workflow; no Pages site,
workflow runs or binary releases were enabled. Private repositories are unchanged.
This source publication is not new TV or automatic-install qualification.
