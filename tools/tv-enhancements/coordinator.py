"""Shared enhancement policy. Python 2.7/3; device operations are injected.

The server serializes calls to this object. Only next_step() authorizes a worker;
it durably records the pending operation before returning it. A display receipt
alone never substitutes for the feature worker's result.
"""
from __future__ import division
import copy
import math
import uuid

try:
    STRING_TYPES = (basestring,)
except NameError:
    STRING_TYPES = (str,)

SCHEMA = 1
COUNTDOWN = 20
VISIBILITY_LEASE = 2.0
FEATURES = ('dts', 'privacy', 'rakuten', 'usb')
LABELS = dict(dts='DTS audio', privacy='Privacy controls', rakuten='Rakuten shortcut', usb='USB Ethernet')
TERMINAL = ('idle', 'skipped', 'complete', 'failed', 'suspended')


class Refused(Exception):
    pass


def selection(value):
    if not isinstance(value, list) or len(value) > len(FEATURES):
        raise Refused('invalid_selection')
    if any(x not in FEATURES for x in value) or len(set(value)) != len(value):
        raise Refused('invalid_selection')
    return [x for x in FEATURES if x in value]


def configuration(value):
    if not isinstance(value, dict) or set(value) != set(('schema', 'automatic', 'selected')):
        raise Refused('invalid_configuration')
    if type(value['schema']) is not int or value['schema'] != SCHEMA or type(value['automatic']) is not bool:
        raise Refused('invalid_configuration')
    return dict(schema=SCHEMA, automatic=value['automatic'], selected=selection(value['selected']))


def outcome(state, code=''):
    if state not in ('active', 'already_active', 'failed', 'unknown'):
        raise Refused('invalid_outcome')
    if not valid_code(code):
        raise Refused('invalid_outcome')
    return dict(state=state, code=code)


def valid_code(value):
    return isinstance(value, STRING_TYPES) and len(value) <= 64 and all(
        c in 'abcdefghijklmnopqrstuvwxyz_0123456789' for c in value)


def valid_id(value, run=False):
    return isinstance(value, STRING_TYPES) and (len(value) == 32 if run else 0 < len(value) <= 64) and all(
        c in ('0123456789abcdef' if run else 'abcdefghijklmnopqrstuvwxyz0123456789-_') for c in value)


def guard_receipt(value):
    if (not isinstance(value, dict) or
            set(value) != set(('schema', 'boot', 'run', 'feature', 'reason')) or
            type(value['schema']) is not int or value['schema'] != SCHEMA or
            not valid_id(value['boot']) or not valid_id(value['run'], run=True) or
            value['feature'] not in FEATURES + (None,) or
            value['reason'] not in ('operation_pending', 'interrupted_operation') or
            (value['feature'] is None and value['reason'] != 'interrupted_operation')):
        raise Refused('invalid_guard')


def attempt_receipt(value, boot):
    keys = ('schema', 'boot', 'run', 'kind', 'phase', 'reason', 'selected', 'rows', 'started')
    if (not isinstance(value, dict) or set(value) != set(keys) or
            type(value['schema']) is not int or value['schema'] != SCHEMA or value['boot'] != boot or
            not valid_id(value['run'], run=True) or value['kind'] not in ('boot', 'manual') or
            value['phase'] not in TERMINAL + ('waiting', 'countdown', 'applying') or
            not valid_code(value['reason']) or not isinstance(value['rows'], list)):
        raise Refused('invalid_boot_receipt')
    if selection(value['selected']) != value['selected']:
        raise Refused('invalid_boot_receipt')
    if value['started'] is not None:
        Coordinator._time(value['started'])
    elif value['phase'] not in ('idle', 'suspended'):
        raise Refused('invalid_boot_receipt')
    rows = value['rows']
    if len(rows) != len(value['selected']) and not (not rows and value['phase'] in ('idle', 'suspended')):
        raise Refused('invalid_boot_receipt')
    for feature, row in zip(value['selected'], rows):
        if (not isinstance(row, dict) or set(row) != set(('feature', 'label', 'state', 'code')) or
                row['feature'] != feature or row['label'] != LABELS[feature] or
                row['state'] not in ('pending', 'running', 'active', 'already_active', 'failed', 'unknown') or
                not valid_code(row['code'])):
            raise Refused('invalid_boot_receipt')


class MemoryStore(object):
    """Test/preview store; production uses the durable store with the same interface."""
    def __init__(self):
        self.values = {}
    def get(self, name):
        return copy.deepcopy(self.values.get(name))
    def put(self, name, value):
        self.values[name] = copy.deepcopy(value)


class Coordinator(object):
    def __init__(self, store, boot, now):
        self.store, self.boot = store, boot
        if not valid_id(boot):
            raise Refused('invalid_boot_identity')
        self.last_time = self._time(now)
        saved_config = store.get('config')
        self.config = configuration(dict(schema=SCHEMA, automatic=False, selected=list(FEATURES))
                                    if saved_config is None else saved_config)
        self.guard = store.get('guard')
        self.record = store.get('attempt')
        self.presented = None
        self.seen = None
        self.deadline = None
        self.running = None
        self.launch_needed = False
        if self.guard is not None:
            # No automatic activation after an interrupted process or a power loss.
            guard_receipt(self.guard)
            self.record = self._record('suspended', 'interrupted_operation')
            self._save()
        elif self.record is not None:
            attempt_receipt(self.record, boot)
            if self.record.get('phase') == 'applying':
                self.guard = dict(schema=SCHEMA, boot=boot, run=self.record.get('run'), feature=None, reason='interrupted_operation')
                store.put('guard', self.guard)
                self.record['phase'], self.record['reason'] = 'suspended', 'interrupted_operation'
                self._save()
            elif self.record.get('phase') in ('waiting', 'countdown'):
                self.record['phase'], self.record['reason'] = 'skipped', 'service_restarted'
                self._save()
        else:
            self.record = self._record('idle')
            # A durable boot receipt claims the attempt BEFORE any UI launch.
            if self.config['automatic'] and self.config['selected']:
                self._begin('boot', now)
                self.launch_needed = True
            else:
                self._save()

    @staticmethod
    def _time(now):
        if isinstance(now, bool) or not isinstance(now, (int, float)) or math.isnan(now) or math.isinf(now) or now < 0:
            raise Refused('invalid_clock')
        return now

    def _record(self, phase, reason=''):
        return dict(schema=SCHEMA, boot=self.boot, run=uuid.uuid4().hex, kind='boot', phase=phase,
                    reason=reason, selected=list(self.config['selected']), rows=[], started=None)

    def _save(self):
        self.store.put('attempt', self.record)

    def _begin(self, kind, now):
        self.record = self._record('waiting')
        self.record['kind'], self.record['started'] = kind, now
        self.record['rows'] = [dict(feature=f, label=LABELS[f], state='pending', code='') for f in self.record['selected']]
        self.presented = self.seen = self.deadline = None
        self.running = None
        self._save()

    def _check_time(self, now):
        self._time(now)
        if now < self.last_time:
            if self.record['phase'] in ('waiting', 'countdown'):
                self._skip('clock_changed')
            raise Refused('clock_changed')
        self.last_time = now

    def _check_run(self, run):
        if run != self.record['run']:
            raise Refused('stale_attempt')

    def _skip(self, reason):
        self.record['phase'], self.record['reason'] = 'skipped', reason
        self._save()

    def configure(self, value, now):
        self._check_time(now)
        if self.record['phase'] not in TERMINAL:
            raise Refused('attempt_running')
        new = configuration(value)
        self.store.put('config', new)
        self.config = new
        # Changing preferences never initiates activation during the current boot.
        return self.snapshot(now)

    def set_preference(self, key, enabled, now):
        # Both UIs edit one choice at a time. Merge on the serialized owner so
        # a stale client cannot overwrite another client's unrelated choices.
        if key not in FEATURES + ('automatic',) or type(enabled) is not bool:
            raise Refused('invalid_configuration')
        value = copy.deepcopy(self.config)
        if key == 'automatic':
            value['automatic'] = enabled
        else:
            selected = set(value['selected'])
            if enabled:
                selected.add(key)
            else:
                selected.discard(key)
            value['selected'] = [feature for feature in FEATURES if feature in selected]
        return self.configure(value, now)

    def manual(self, now):
        self._check_time(now)
        if self.guard is not None:
            raise Refused('suspended')
        if self.record['phase'] not in TERMINAL:
            raise Refused('attempt_running')
        if not self.config['selected']:
            raise Refused('no_features_selected')
        self._begin('manual', now)
        return self.snapshot(now)

    def acknowledge_restart(self, now):
        """Explicit user recovery, allowed only after a different full boot.

        This clears only our suspension. Feature-specific DSP receipts and journals
        remain authoritative and can still refuse the next operation.
        """
        self._check_time(now)
        if self.guard is None or self.guard.get('boot') == self.boot or self.running is not None:
            raise Refused('restart_required')
        self.store.put('guard', None)
        self.guard = None
        self.record = self._record('idle')
        self._save()
        return self.snapshot(now)

    def ui(self, event, run, now):
        self._check_time(now)
        self._check_run(run)
        if event not in ('displayed', 'heartbeat', 'skip', 'hidden', 'failed', 'apply'):
            raise Refused('invalid_event')
        phase = self.record['phase']
        if phase not in ('waiting', 'countdown'):
            # Losing the UI must never terminate an in-flight DSP worker.
            return self.snapshot(now)
        if event in ('skip', 'hidden', 'failed'):
            self._skip(event)
        elif phase == 'waiting':
            if event == 'displayed':
                self.presented = self.seen = now
                self.deadline = now + COUNTDOWN
                self.record['phase'] = 'countdown'
                self._save()
        elif now - self.seen > VISIBILITY_LEASE:
            self._skip('display_lost')
        else:
            if event == 'heartbeat':
                self.seen = now
            if event == 'apply' or now >= self.deadline:
                self.record['phase'] = 'applying'
                self.record['reason'] = 'apply_now' if event == 'apply' else 'countdown'
                self._save()
        return self.snapshot(now)

    def tick(self, now):
        self._check_time(now)
        phase = self.record['phase']
        if phase == 'waiting' and now - self.record['started'] > 120:
            self._skip('display_unavailable')
        elif phase == 'countdown':
            if now - self.seen > VISIBILITY_LEASE:
                self._skip('display_lost')
            elif now >= self.deadline:
                self.record['phase'], self.record['reason'] = 'applying', 'countdown'
                self._save()
        return self.snapshot(now)

    def next_step(self):
        if self.record['phase'] != 'applying' or self.running is not None or self.guard is not None:
            return None
        row = next((row for row in self.record['rows'] if row['state'] == 'pending'), None)
        if row is None:
            self.record['phase'] = 'complete'
            self._save()
            return None
        pending = dict(schema=SCHEMA, boot=self.boot, run=self.record['run'], feature=row['feature'], reason='operation_pending')
        self.store.put('guard', pending)  # MUST succeed before a worker can be called.
        self.guard = pending
        row['state'] = 'running'
        self._save()
        self.running = row['feature']
        return self.running

    def finish_step(self, feature, result):
        if self.running != feature or self.record['phase'] != 'applying':
            raise Refused('unexpected_completion')
        if not isinstance(result, dict) or set(result) != set(('state', 'code')):
            result = outcome('unknown', 'invalid_worker_result')
        else:
            try:
                result = outcome(result['state'], result['code'])
            except Refused:
                result = outcome('unknown', 'invalid_worker_result')
        row = next(row for row in self.record['rows'] if row['feature'] == feature)
        row.update(result)
        self.running = None
        if result['state'] == 'unknown':
            self.record['phase'], self.record['reason'] = 'suspended', result['code']
        elif result['state'] == 'failed':
            self.record['phase'], self.record['reason'] = 'failed', result['code']
        self._save()
        if result['state'] != 'unknown':
            self.store.put('guard', None)
            self.guard = None
        if self.record['phase'] == 'applying' and all(row['state'] in ('active', 'already_active') for row in self.record['rows']):
            self.record['phase'] = 'complete'
            self._save()

    def snapshot(self, now):
        remaining = COUNTDOWN if self.deadline is None else max(0, int(math.ceil(self.deadline - now)))
        return dict(schema=SCHEMA, run=self.record['run'], phase=self.record['phase'], reason=self.record['reason'],
                    seconds=COUNTDOWN, remaining=remaining, config=copy.deepcopy(self.config),
                    rows=copy.deepcopy(self.record['rows']), restart_required=self.guard is not None,
                    can_acknowledge_restart=self.guard is not None and self.guard.get('boot') != self.boot)
