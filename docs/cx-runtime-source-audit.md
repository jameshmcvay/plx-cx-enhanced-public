# CX public installer: runtime-source evidence

This audit concerns the stable installer built from `d70bb1c77b41d57a940014d637f62c73afd18d1c`,
whose source tree landed unchanged in `00d46391d92dc659fd52e9433ab222bffb479c50`.
The audited IPK SHA-256 is
`257c033c9fb98fa5d04d35952c85e668802e79f0fdd48d294d26327dff43f701`.
The checkout and isolated source-archive builds produced identical IPKs. This establishes
reproducibility for those builds, not complete source/licensing coverage or TV acceptance.

## What the linked installer contains

All seven packaged ELFs were matched to their SHA-bound linker maps and input traces.
The following counts are archive members selected by the linker, not a byte-level attribution
of every retained machine-code section after garbage collection.

| Packaged ELF | Selected libgcc members | Selected libc_nonshared members |
| --- | ---: | ---: |
| libass-plx.so.0 | 14 | 1 |
| libavcodec-plx.so.63 | 11 | 0 |
| libavformat-plx.so.63 | 10 | 2 |
| libavutil-plx.so.61 | 10 | 1 |
| plxnative | 0 | 6 |
| sentry-crash | 9 | 1 |
| plxnative-storage | 0 | 5 |

Across the package, the 14 selected GCC members are `_aeabi_ldivmod.o`,
`_aeabi_uldivmod.o`, `_arm_addsubdf3.o`, `_arm_addsubsf3.o`, `_ctzdi2.o`, `_divsi3.o`,
`_dvmd_lnx.o`, `_fixdfdi.o`, `_fixsfdi.o`, `_fixunsdfdi.o`, `_fixunssfdi.o`,
`_popcountdi2.o`, `_udivmoddi4.o` and `_udivsi3.o`.

The eight selected glibc archive members are `aeabi_read_tp.oS`, `atexit.oS`,
`elf-init.oS`, `fstat64.oS`, `fstatat.oS`, `fstatat64.oS`, `lstat64.oS` and `stat64.oS`.
Startup inputs also include `crt1.o`/`Scrt1.o`, `crti.o`, `crtn.o`, and GCC's
`crtbegin.o`/`crtbeginS.o` and `crtend.o`/`crtendS.o`.
No `libstdc++.a` members were selected. The maps and traces contain no
`glibc_polyfills` input; the existing link-evidence gate independently rejects it.

## Exact public source trail

The pinned [native-toolchain release recipe](https://github.com/webosbrew/native-toolchain/tree/a2787d6c9607f70a5946454fcd06d99909a7a604)
is `webos-d7ed7ee.6`. It builds GCC 12.2.0 with patches from the pinned
[Buildroot source](https://github.com/openlgtv/buildroot-nc4/tree/79af0e655b4ae9252a93ec55a2cd786b335c4a6c)
and imports the sysroot from that Buildroot release's SDK.

The GCC source archive's SHA-512 matches `package/gcc/gcc.hash` in that Buildroot tree:

```
e9e857bd81bf7a370307d6848c81b2f5403db8c7b5207f54bce3f3faac3bde63445684092c2bc1a2427cddb6f7746496d9fbbef05fbbd77f2810b2998f1f9173
```

The recipe applies `0001-disable-split-stack-for-non-thread-builds.patch`,
`0002-fix-condvar.patch` and `0003-lgtv-compat.patch`. The GCC source headers checked
in `libgcc/config/arm/{lib1funcs.S,ieee754-df.S,ieee754-sf.S,bpabi.S}`,
`libgcc/libgcc2.c` and `libgcc/crtstuff.c` carry the GCC Runtime Library Exception.
That is evidence about those source files. Applying the exception also requires its
conditions to hold for the actual compilation; it is not blanket permission for every
file shipped by a compiler. See the [exception](https://www.gnu.org/licenses/gcc-exception-3.1.html)
and [FSF explanation](https://www.gnu.org/licenses/gcc-exception-3.1-faq.html).

Buildroot pins [OpenLGTV glibc commit ddbe440](https://github.com/openlgtv/glibc/tree/ddbe4400ebed0b7fb34e989a3ac7a73a71669bf9).
Its `version.h` identifies 2.12.2. The downloaded source archive matches the recipe's SHA-256:

```
33fdcbc103f02ff1088f1bd3448d67885e7e4c0abf47eda53dc3bc4015111a60
```

The source headers checked in `csu/elf-init.c`, `stdlib/atexit.c`,
`io/{stat64,fstat64,lstat64,fstatat,fstatat64}.c`, `ports/sysdeps/arm/elf/start.S`,
`ports/sysdeps/arm/initfini.c`, and
`ports/sysdeps/unix/sysv/linux/arm/aeabi_read_tp.S` carry additional permission for
linking their compiled forms into other programs. Their other LGPL obligations are not
thereby erased. The checked public archives and pinned recipes are preserved with the
local audit evidence; the release source collector now requires these four checksum-pinned archives.

## Installed SDK identity

The macOS ARM SDK download matches the pinned SHA-256
`954333694ab1fe1f7737e81a0be1e3188cdfffc1a119c81c86f5fcebf1857c45`.
All **11 compared inputs match its bytes exactly**: the eight distinct startup object files,
`libgcc.a`, `libc_nonshared.a`, and `arm-webos-linux-gnueabi-gcc.br_real`.
This binds the installed runtime inputs to the published SDK and its pinned recipe trail.
It is not a rebuild of the SDK from source, or proof that arbitrary local SDK modifications
would retain the same permissions.

## Checked object/source coverage

`ci/runtime-source-policy.json` maps all 30 observed inputs (14 GCC archive members,
eight glibc archive members and eight startup objects) to 16 pinned source files.
Each file records its SHA-256, permission notice and unresolved conditions review.
This is a reference audit of the installer identified above, not an attestation about
subsequent binaries. The source archive URLs and hashes locate external archives;
the index alone does not include those archives or establish complete corresponding source.
The collector now copies the four archives into the bundle as `runtime_source_materials`,
separately from dependency license declarations. Finished-archive validation checks their
bytes against the policy, in addition to the bundle file hashes.

New source bundles carry the policy and bind its hash in `runtime_source_review`.
The validator requires exact coverage of the listed inputs and rejects missing policy
bindings or removal/clearance of either runtime or LG-library blocker. Historical bundles
that predate this mechanism remain readable. The gate checks internal coverage and preserves
the unresolved decisions; it does not independently derive the inventory from a new binary.

## What remains unresolved

1. **Artifact-specific runtime coverage.** Acquisition and installed-SDK identity are now
   evidenced, and the reference per-member source mapping is recorded. Resolve the permission
   conditions for the actual compilation, revalidate coverage against the release artifact,
   and preserve its build conditions in the release materials before considering clearance.
   Do not treat the mere presence of a GCC exception text as a blanket clearance.
2. **LG-specific libraries.** `libplayerAPIs.so.1` and `libpf-1.0.so.1` appear in the actual
   dynamic dependency list. ACB is opened at runtime in `src/video_plane.c`, so `DT_NEEDED`
   alone is not the complete inventory. Ordinary C/POSIX runtime libraries and proprietary
   media/control interfaces need separate treatment. Merely shipping with the TV, or being
   omitted from the IPK, does not by itself prove the GPL section 1 System Library criteria.
   Document the interface and packaging facts and obtain a supportable distribution basis;
   do not assume that dynamic loading removes the question. See [GPLv3 section 1](https://www.gnu.org/licenses/gpl-3.0.html).
3. **Release source collection.** Preserve the applicable sources, patches, configuration,
   notices and instructions in the final versioned release materials. The existing
   `excluded_inputs` blockers in `ci/collect-source-inputs.py` remain in force. A successful
   rebuild must not silently convert either blocker into clearance.

No firmware binaries were copied into the public source tree. No TV access, installation,
network test against the TV, or binary publication was performed for this audit.

## Collecting the runtime materials

Pass `--runtime-source-root DIRECTORY` to `ci/collect-source-inputs.py` or
`ci/prepare-source-release.py`. The directory must contain the four exact filenames
and hashes in `ci/runtime-source-policy.json`; neither command downloads missing files.
Download GCC and glibc from the recorded source URLs. Prepare the GCC snapshot with
`python3 ci/runtime_archive.py --input gcc-12.2.0.tar.xz --output gcc-12.2.0-runtime-sources.tar.gz`.
The script verifies the original archive and removes only 11 recorded Go test fixtures:
a core dump containing a credential-shaped value, unsafe or deliberately malformed archive
fixtures, and example test keys. The policy records every omitted path, hash and reason.
Compiler and libgcc runtime sources remain intact; this snapshot is not the complete Go
regression-test corpus. Both the original and prepared archive hashes are recorded.
Generate the two recipe snapshots with
`git archive --format=tar.gz COMMIT` in clones of the recorded repositories, using
the full pinned commits in each material's `origin` field. Redirect each archive to
its listed filename. For Buildroot, pass the recorded exclusion pathspecs after `--`.
Two absolute symlinks from unrelated target-filesystem templates are represented by
`omitted_absolute_symlinks` in the policy instead of live links in the archive. Their
original paths and targets are preserved there; no compiler sources, patches or build
recipes are removed. A source tree that needs those target templates can recreate the
two symlinks from that map. The original git commit remains the provenance anchor.
The collector refuses a hash mismatch.

The Buildroot snapshot carries the GCC patches, glibc recipe and platform configuration;
the native-toolchain snapshot carries the SDK build recipe. These are recipe snapshots,
not proof that the entire SDK has been rebuilt from source. They contain no SDK binary
archive or copied proprietary firmware. The package still needs artifact-specific
compilation-condition review and LG-library classification before binary publication.

`python3 ci/runtime_provision.py --output DIRECTORY` acquires and prepares all four
materials from the pinned upstream archives and commits, using the existing dependency
downloader. A correct prepared material is reused; altered downloads or outputs fail
checksum validation. The public source-audit job exercises this on a clean Linux runner.
The dormant release workflow now provisions this directory and passes it to source
collection, but remains disabled pending the other release requirements.
