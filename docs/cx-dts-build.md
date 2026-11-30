# Locally built DTS inputs for Plx

Plx reuses the [public DTS source kit](https://github.com/jameshmcvay/lg-cx-dts-passthrough-public).
It does not maintain another copy of that activator. The compatible source revision is
[`d3fa9c25b038f520a596a25715f4fea8e7e1356a`](https://github.com/jameshmcvay/lg-cx-dts-passthrough-public/tree/d3fa9c25b038f520a596a25715f4fea8e7e1356a).
The supported baseline remains **OLED55CX6LA / O20B0 / 04.64.00**.

## Build the input

Clone that repository outside this Plx checkout and check out the revision above.
Follow its [asset-build guide](https://github.com/jameshmcvay/lg-cx-dts-passthrough-public/blob/d3fa9c25b038f520a596a25715f4fea8e7e1356a/docs/BUILD-ASSETS.md)
and [app-build guide](https://github.com/jameshmcvay/lg-cx-dts-passthrough-public/blob/d3fa9c25b038f520a596a25715f4fea8e7e1356a/docs/APP-DEVELOPMENT.md).
Those instructions cover the exact user-supplied firmware, tools, import checks and
packaging prerequisites. The output is `dist/nz.jhm.dtsactivator_0.2.0_all.ipk`.
No private repository or old private installer is required.

Keep the generated IPK and firmware inputs outside Git. The DTS kit's
[distribution notice](https://github.com/jameshmcvay/lg-cx-dts-passthrough-public/blob/d3fa9c25b038f520a596a25715f4fea8e7e1356a/NOTICE.md)
does not grant redistribution rights for firmware-derived binaries. This Plx
source integration does not change that: a Plx IPK containing them is local-only too.

## Verify, then bundle locally

From the Plx checkout, substitute the path to your generated IPK:

```sh
python3 -B ci/dts_activator.py /path/to/nz.jhm.dtsactivator_0.2.0_all.ipk
```

This command reads the archive and reproduces the ARC patch in memory. It does
not extract, run, install or activate the input. It requires all 29 imported files
to match `ci/dts-activator-files.json` and verifies the derived ARC patch hash.
Archive timestamps, compression and unrelated UI files do not determine acceptance.
Changed scripts or firmware bytes are rejected; an update to the DTS source kit
needs an explicit compatibility review rather than regenerating pins blindly.

Once the Plx build prerequisites are installed, the local stable packaging command is:

```sh
PATH="$HOME/.cargo/bin:$PATH" \
PLX_PRIVATE_CX_BUILD=1 \
PLX_DTS_ACTIVATOR_IPK=/path/to/nz.jhm.dtsactivator_0.2.0_all.ipk \
make FLAVOR=stable RELEASE=1 ipk
```

`PLX_PRIVATE_CX_BUILD` retains its historical name: it means a personal, local
package, not access to a private source repository. The two environment variables
must also accompany later standalone validation of a bundled stable package.
Bundling is refused in CI, including debug builds. With no input variable, Plx
packages without the DTS service; stale staging is rejected rather than reused.
Public downloadable builds must omit these payloads. This does not yet provide
an on-TV import mechanism for adding them to a downloaded package.

Plx retains its existing generated service wrapper, audio worker and ARC patch;
only the source-archive acceptance rule changes. Installation, persistent root
provisioning and activation are separate operations. Read the DTS kit's safety
instructions before activation; this build command performs none of those steps.

## Verification of this integration

The offline regression suite is `python3 -B ci/test_dts_activator.py`.
It covers independently repacked inputs, modified/missing members, traversal,
duplicates, symlinks, malformed/oversized archives, stale staging, explicit local
opt-in and refusal of firmware bundling in CI.

A local compatibility run used the pinned public builder with the existing eight
hash-verified asset bytes. Its 29 outputs matched Plx's pins, including its generated
manifest. A newly wrapped input archive passed import, stable staging, derived ARC
hash verification and archive-content validation. This was not a new firmware
extraction/build, a full Plx ARM build, an ares-package run or a TV test. Those
limits must not be presented as release or device qualification.
