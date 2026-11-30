"""Optional locally rebuilt CX activator packaging. Never downloads, installs or runs a payload."""
import gzip
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import tarfile

ROOT = Path(__file__).resolve().parent
MARKER = "dts-activator-bundled"
MARKER_BYTES = b"cx-04.64.00-v2\n"
ARC_FILE = "bundle/plx_arc.so"
ARC_SHA256 = "bbefbf710e3a603dbaf637d60c11e4515eadbe2389d5465f4031f197e3af3e48"


def build_arc(payload):
    """Reproduce the previously qualified image without executing vendor code."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("cx_arc_builder", ROOT.parent / "research/arc-startup-2026-10-12/build_patch.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.build(payload)


SOURCE_ID = "nz.jhm.dtsactivator.service"
# Public source provenance and build instructions: docs/cx-dts-build.md.
# Trust required member hashes, not archive metadata from one private build.


def digest(blob):
    return hashlib.sha256(blob).hexdigest()


def pinned_files():
    return json.loads((ROOT / "dts-activator-files.json").read_text())


def service_id(app_id):
    return app_id + ".dtsactivator"


def generated_files(app_id):
    if app_id not in ('com.beb.plxnative', 'com.beb.plxnative.debug'):
        raise ValueError('unsupported private CX app identity')
    sid = service_id(app_id)
    audio = (ROOT / "cx_audio.py").read_bytes()
    identity = b"APP_ID = 'com.beb.plxnative'"
    if audio.count(identity) != 1:
        raise ValueError('audio worker identity declaration changed')
    audio = audio.replace(identity, ("APP_ID = '" + app_id + "'").encode())
    def encoded(value):
        return (json.dumps(value, indent=2) + "\n").encode()
    return {
        "cx_audio.py": audio,
        "service.js": (ROOT / "dts-service.js").read_bytes().replace(b"@SERVICE_ID@", sid.encode()),
        "services.json": encoded({
            "id": sid, "description": "Optional CX DTS activation",
            "engine": "native", "executable": "diagnostic-launcher",
            "services": [{"name": sid, "commands": []}],
        }),
        "package.json": encoded({"name": sid, "version": "0.3.0", "main": "service.js", "private": True}),
    }


def read_source(path):
    """Read rebuilt IPKs without extraction; import only exact pinned member bytes."""
    if path.is_symlink() or not path.is_file():
        raise ValueError("activator input must be a regular local IPK")
    with path.open("rb") as stream:
        blob = stream.read(32 * 1024 * 1024 + 1)
    if len(blob) > 32 * 1024 * 1024:
        raise ValueError("activator input exceeds 32 MiB")
    if not blob.startswith(b"!<arch>\n"):
        raise ValueError("invalid activator ar header")
    offset, members = 8, {}
    while offset < len(blob):
        header = blob[offset:offset + 60]
        if len(header) != 60 or header[58:60] != b"`\n":
            raise ValueError("invalid activator ar member")
        name, size = header[:16].decode().strip().rstrip("/"), int(header[48:58])
        end = offset + 60 + size
        if size < 0 or end > len(blob) or name in members:
            raise ValueError("invalid activator ar size/duplicate")
        members[name] = blob[offset + 60:end]
        offset = end + size % 2
    if set(members) != {"debian-binary", "control.tar.gz", "data.tar.gz"}:
        raise ValueError("unexpected activator archive members")
    if members["debian-binary"] != b"2.0\n":
        raise ValueError("unsupported activator package format")
    prefix = "usr/palm/services/" + SOURCE_ID + "/"
    wanted, result = pinned_files(), {}
    # Bound decompression before tarfile parses extended headers or sparse maps.
    with gzip.GzipFile(fileobj=io.BytesIO(members["data.tar.gz"])) as stream:
        unpacked_tar = stream.read(64 * 1024 * 1024 + 1)
    if len(unpacked_tar) > 64 * 1024 * 1024:
        raise ValueError("activator data archive exceeds 64 MiB")
    with tarfile.open(fileobj=io.BytesIO(unpacked_tar), mode="r:") as tf:
        seen, unpacked = set(), 0
        for member in tf:
            unpacked += member.size
            if len(seen) >= 1024 or member.size < 0 or unpacked > 64 * 1024 * 1024:
                raise ValueError("activator archive exceeds member/size limits")
            name = member.name.removeprefix("./")
            if name in seen or PurePosixPath(name).is_absolute() or ".." in PurePosixPath(name).parts:
                raise ValueError("unsafe/duplicate activator tar member")
            seen.add(name)
            if not name.startswith(prefix):
                continue
            relative = name[len(prefix):]
            if relative in wanted:
                if not member.isfile() or member.issparse():
                    raise ValueError("activator inputs must be regular files")
                content = tf.extractfile(member).read()
                if digest(content) != wanted[relative]:
                    raise ValueError("activator file identity mismatch: " + relative)
                result[relative] = content
    if set(result) != set(wanted):
        raise ValueError("activator input is missing pinned files")
    return result


def private_stable_build():
    """Personal on-device release build; never a CI/public release artifact."""
    return (os.environ.get('PLX_PRIVATE_CX_BUILD') == '1'
            and not os.environ.get('CI') and not os.environ.get('GITHUB_ACTIONS'))


def stage(data, app, flavor):
    """Explicit local opt-in only. Refuse stale staged payloads."""
    target = data / "usr/palm/services" / service_id(app["id"])
    marker = data / "usr/palm/applications" / app["id"] / MARKER
    source = os.environ.get("PLX_DTS_ACTIVATOR_IPK")
    if not source:
        if target.exists() or marker.exists():
            raise ValueError("stale bundled activator staging; rerun make ipk to rebuild the stage")
        return False
    if os.environ.get("CI") or os.environ.get("GITHUB_ACTIONS"):
        raise ValueError("firmware-derived activator bundling is local only, never CI")
    debug = flavor == 'debug' and app['id'] == 'com.beb.plxnative.debug'
    stable = flavor == 'stable' and app['id'] == 'com.beb.plxnative' and private_stable_build()
    if not (debug or stable):
        raise ValueError("private activator bundling is restricted to debug or explicit local private CX builds")
    files = read_source(Path(source))
    files[ARC_FILE] = build_arc(files["bundle/layer6c_749a962138bf.so.2.0.0"])
    files.update(generated_files(app["id"]))
    if target.exists() or marker.exists():
        raise ValueError("activator stage already exists; rerun make ipk")
    target.mkdir(parents=True)
    for name, content in sorted(files.items()):
        out = target / name
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(content)
        out.chmod(0o755 if name == "diagnostic-launcher" else 0o644)
    marker.write_bytes(MARKER_BYTES)
    return True


def archive_files(app_id):
    """Expected byte identities, including generated metadata; no private file is needed."""
    prefix = "usr/palm/services/" + service_id(app_id) + "/"
    hashes = {**pinned_files(), ARC_FILE: ARC_SHA256, **{n: digest(b) for n, b in generated_files(app_id).items()}}
    return {prefix + name: sha for name, sha in hashes.items()}


def archive_errors(tf, members, app_id):
    marker = members.get("usr/palm/applications/" + app_id + "/" + MARKER)
    if marker is None:
        return False, []
    errors = []
    if os.environ.get("CI") or os.environ.get("GITHUB_ACTIONS"):
        errors.append("firmware-derived activator bundling is local only, never CI")
    if app_id != 'com.beb.plxnative.debug' and not (app_id == 'com.beb.plxnative' and private_stable_build()):
        errors.append('private activator requires debug or explicit local private CX build')
    if not marker.isfile() or tf.extractfile(marker).read() != MARKER_BYTES:
        errors.append("invalid bundled activator marker")
    for name, sha in archive_files(app_id).items():
        member = members.get(name)
        if member is None or not member.isfile():
            errors.append("missing regular activator file: " + name)
            continue
        mode = 0o755 if name.endswith("/diagnostic-launcher") else 0o644
        if member.mode & 0o7777 != mode or member.uid != 0 or member.gid != 0:
            errors.append("activator file mode/ownership differs: " + name)
        if digest(tf.extractfile(member).read()) != sha:
            errors.append("activator file hash differs: " + name)
    return True, errors


def main():
    """Offline preflight only: never stages, installs or activates anything."""
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ipk", type=Path, help="locally rebuilt DTS Activator IPK")
    args = parser.parse_args()
    try:
        files = read_source(args.ipk)
        arc = build_arc(files["bundle/layer6c_749a962138bf.so.2.0.0"])
        if digest(arc) != ARC_SHA256:
            raise ValueError("ARC patch identity mismatch")
    except (OSError, ValueError, tarfile.TarError, EOFError) as error:
        parser.exit(1, "DTS input rejected: " + str(error) + "\n")
    print(f"PASS: {len(files)} pinned DTS files and derived ARC patch verified; nothing installed")


if __name__ == "__main__":
    main()
