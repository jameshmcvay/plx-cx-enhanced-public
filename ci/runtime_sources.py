"""Validate the reference runtime audit without promoting it to release clearance."""
import hashlib
import json
from pathlib import PurePosixPath
import re

POLICY_PATH = 'ci/runtime-source-policy.json'
RUNTIME_COMPONENT = 'glibc/GCC runtime source closure'
LG_COMPONENT = 'LG firmware/sysroot'


def require(condition, reason):
    if not condition:
        raise ValueError('runtime review: ' + reason)


def sha(value, length=64):
    return isinstance(value, str) and re.fullmatch('[0-9a-f]{' + str(length) + '}', value) is not None


def validate_policy(policy):
    require(policy.get('schema') == 1, 'unsupported policy schema')
    require(policy.get('release_clearance') == 'BLOCKED', 'reference audit cannot grant release clearance')
    require(sha(policy.get('audited_ipk_sha256')), 'missing audited package hash')
    require(sha(policy.get('audited_build_commit'), 40), 'missing audited build commit')
    materials = policy.get('source_materials', [])
    require(len({x['path'] for x in materials}) == len(materials), 'duplicate material path')
    for entry in materials:
        name = entry['path']
        require(bool(name) and name not in {'.', '..'} and '/' not in name and '\\' not in name,
                'unsafe material path')
        require(sha(entry.get('sha256')), 'missing material archive pin')
    components = policy.get('components', {})
    require(set(components) == {'gcc', 'glibc'}, 'missing runtime source component')
    for component in components.values():
        require(sha(component.get('source_archive_sha256')), 'missing archive pin')
        require(bool(component.get('version')) and bool(component.get('source_url')), 'missing source identity')
        require(bool(component.get('files')), 'empty source-file coverage')
        for path, entry in component['files'].items():
            parts = PurePosixPath(path)
            require(not parts.is_absolute() and '..' not in parts.parts and str(parts) == path,
                    'unsafe source path')
            require(sha(entry.get('sha256')) and bool(entry.get('permission_notice')), 'missing source-header evidence')
            require(entry.get('decision') == 'CONDITIONS_REVIEW_REQUIRED', 'permission conditions cannot be waived')
    observed = policy.get('observed_archive_members', {})
    require(set(observed) == {'libgcc.a', 'libc_nonshared.a'}, 'missing observed archive set')
    expected = set()
    for archive, members in observed.items():
        require(bool(members) and len(members) == len(set(members)), 'empty or duplicate observed members')
        expected.update(archive + ':' + name for name in members)
    startup = policy.get('observed_startup_objects', [])
    require(bool(startup) and len(startup) == len(set(startup)), 'empty or duplicate startup inputs')
    expected.update('startup:' + name for name in startup)
    mappings = policy.get('object_source_mapping', {})
    require(set(mappings) == expected, 'object/source mapping does not cover exactly the observed inputs')
    for refs in mappings.values():
        require(bool(refs), 'object has no source evidence')
        for ref in refs:
            require(ref.get('component') in components, 'unknown source component')
            require(ref.get('path') in components[ref['component']]['files'], 'source reference has no pinned evidence')
    require(set(policy.get('lg_specific_interfaces', [])) ==
            {'libplayerAPIs.so.1', 'libpf-1.0.so.1', 'libAcbAPI.so.1'}, 'LG interface review omitted')


def review_record(data):
    policy = json.loads(data)
    validate_policy(policy)
    return {'policy_path': POLICY_PATH, 'policy_sha256': hashlib.sha256(data).hexdigest(),
            'audited_ipk_sha256': policy['audited_ipk_sha256'],
            'scope': 'REFERENCE_AUDIT_ONLY', 'release_clearance': 'BLOCKED'}


def blockers():
    return [
        {'component': RUNTIME_COMPONENT, 'status': 'BLOCKED',
         'reason': 'Reference object/source mapping and SDK provenance do not establish permission conditions and source coverage for the release artifact.'},
        {'component': LG_COMPONENT, 'status': 'BLOCKED',
         'reason': 'Proprietary firmware not copied; source acquisition does not establish GPL exclusion/distribution basis.'},
    ]


def validate_bundle_review(contents, manifest):
    # Historical archives predate this mechanism. New source trees must carry the
    # policy and its hash-bound manifest record, even if a caller edits the input spec.
    uses_policy = any(b'from runtime_sources import' in contents.get(path, b'')
                      for path in ['ci/source_bundle.py', 'ci/collect-source-inputs.py'])
    if not uses_policy and 'ci/runtime_sources.py' not in contents and POLICY_PATH not in contents:
        return
    require('ci/runtime_sources.py' in contents, 'missing policy validator source')
    require(POLICY_PATH in contents, 'missing source policy')
    require(manifest.get('runtime_source_review') == review_record(contents[POLICY_PATH]),
            'missing or incorrect source-policy binding')
    policy = json.loads(contents[POLICY_PATH])
    if b'material_records' in contents.get('ci/collect-source-inputs.py', b''):
        require(bool(policy.get('source_materials')), 'runtime material policy omitted')
    validate_materials(contents, manifest, policy)
    excluded = manifest.get('excluded_inputs', [])
    for component in [RUNTIME_COMPONENT, LG_COMPONENT]:
        rows = [r for r in excluded if r.get('component') == component]
        require(len(rows) == 1 and rows[0].get('status') == 'BLOCKED',
                component + ' must remain explicitly blocked')


def material_records(policy):
    """Name the actual source archives separately from license-cleared dependencies."""
    validate_policy(policy)
    return [{'path': 'dependencies/runtime-audit/' + row['path'], 'sha256': row['sha256']}
            for row in policy.get('source_materials', [])]


def validate_materials(contents, manifest, policy):
    expected = material_records(policy)
    require(manifest.get('runtime_source_materials', []) == expected,
            'missing or incorrect runtime source materials')
    for row in expected:
        data = contents.get(row['path'])
        require(data is not None and hashlib.sha256(data).hexdigest() == row['sha256'],
                'missing or altered runtime material: ' + row['path'])
