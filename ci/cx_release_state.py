"""Offline conversion for the owner's explicit CX debug-to-stable migration.

No bus calls, file writes or network access. The operator must stop both apps,
back up both DB8 records privately, compare their revisions before writing, and
verify the result. Never print the returned record: it contains credentials.
Encrypted or unfinished imports are deliberately refused rather than weakened.
"""
import copy
import json


def convert(record):
    if (not isinstance(record, dict) or set(record) != {'_id', '_kind', '_rev', 'state'}
            or record['_id'] != 'plxstate.debug'
            or record['_kind'] != 'com.beb.plxnative.debug.storage:1'):
        raise ValueError('unexpected source record')
    state = json.loads(record['state'])
    if (state.get('format') != 'plxnative-state' or state.get('schema') != 1
            or state.get('flavor') != 'debug' or state.get('_id') != 'plxstate.debug'
            or state.get('status') != 'Active' or state.get('pending_auth') is not None):
        raise ValueError('source state is not ready for migration')
    for domain in ('session', 'consent'):
        migration = state.get('migrations', {}).get(domain, {})
        if migration.get('progress') != 'Complete' or migration.get('pending_import') is not None:
            raise ValueError('source import is unfinished')
    expected = {key: state[key] for key in ('format', 'schema', 'flavor', 'epoch', 'auth_generation')}
    result = copy.deepcopy(state)
    envelope = state.get('auth_envelope')
    if envelope is not None:
        envelope = json.loads(envelope)
        if (envelope.get('format') != 'db8-acl-only-v1' or envelope.get('context') != expected
                or not isinstance(envelope.get('plaintext'), str)):
            raise ValueError('source auth requires its original helper; cannot relabel ciphertext')
        envelope['context']['flavor'] = 'stable'
        result['auth_envelope'] = json.dumps(envelope, separators=(',', ':'))
    result['flavor'] = 'stable'
    result['_id'] = 'plxstate.stable'
    # No operation from the stopped developer instance is in flight on the new
    # install. Keep revision/generation and domain state; begin a fresh RPC ledger.
    result['operations'] = []
    return {'_id': 'plxstate.stable', '_kind': 'com.beb.plxnative.storage:1',
            'state': json.dumps(result, separators=(',', ':'))}
