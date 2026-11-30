"""Fault-injected production coordinator and durable receipt tests. No TV IO."""
import copy
import importlib.util
import os
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1] / 'tools/tv-enhancements'
def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / (name+'.py'))
    result = importlib.util.module_from_spec(spec); spec.loader.exec_module(result); return result
c = load('coordinator'); disk = load('store')


class CoordinatorTests(unittest.TestCase):
    def test_independent_client_edits_merge_without_overwriting_other_choices(self):
        store, engine = self.make(automatic=False)
        engine.set_preference('dts', False, 1)
        engine.set_preference('automatic', True, 2)
        engine.set_preference('usb', False, 3)
        self.assertEqual(store.get('config'), dict(schema=1,automatic=True,selected=['privacy','rakuten']))
        self.assertEqual(engine.snapshot(3)['phase'], 'idle')
        self.assertFalse(engine.launch_needed)
        for key, enabled in [('shell', True), ('dts', 1), ('automatic', None), ([], False)]:
            with self.assertRaises(c.Refused): engine.set_preference(key, enabled, 4)

    def make(self, automatic=True, features=None):
        store = c.MemoryStore()
        store.put('config', dict(schema=1, automatic=automatic, selected=list(c.FEATURES) if features is None else features))
        engine = c.Coordinator(store, 'boot-a', 0)
        return store, engine

    def applying(self, features=None):
        store, engine = self.make(features=features)
        run = engine.snapshot(0)['run']
        engine.ui('displayed', run, 1)
        engine.ui('apply', run, 2)
        return store, engine

    def test_boot_claim_is_durable_before_launch(self):
        store, engine = self.make()
        self.assertTrue(engine.launch_needed)
        self.assertEqual(store.get('attempt')['phase'], 'waiting')
        self.assertEqual(engine.snapshot(0)['seconds'], 20)
        self.assertIsNone(engine.next_step())

    def test_countdown_waits_for_display_and_cannot_expire_unseen(self):
        _, engine = self.make(); run = engine.snapshot(0)['run']
        engine.tick(90)
        self.assertEqual(engine.snapshot(90)['phase'], 'waiting')
        engine.ui('apply', run, 91)
        self.assertEqual(engine.snapshot(91)['phase'], 'waiting')
        engine.tick(121)
        self.assertEqual(engine.snapshot(121)['reason'], 'display_unavailable')
        self.assertIsNone(engine.next_step())

    def test_twenty_seconds_after_visible_ack(self):
        _, engine = self.make(); run = engine.snapshot(0)['run']
        engine.ui('displayed', run, 20)
        for now in range(21, 40):
            self.assertEqual(engine.ui('heartbeat', run, now)['phase'], 'countdown')
        self.assertEqual(engine.ui('heartbeat', run, 40)['phase'], 'applying')

    def test_hidden_skip_and_transport_loss_never_apply(self):
        for action in ('skip', 'hidden', 'failed'):
            _, engine = self.make(); run = engine.snapshot(0)['run']
            engine.ui('displayed', run, 1); engine.ui(action, run, 2)
            engine.ui('apply', run, 30); engine.tick(31)
            self.assertEqual(engine.snapshot(31)['phase'], 'skipped')
            self.assertIsNone(engine.next_step())

    def test_lost_heartbeat_wins_over_expiry(self):
        _, engine = self.make(); run = engine.snapshot(0)['run']
        engine.ui('displayed', run, 1); engine.tick(40)
        self.assertEqual(engine.snapshot(40)['reason'], 'display_lost')

    def test_cancel_at_deadline_prevents_work(self):
        _, engine = self.make(); run = engine.snapshot(0)['run']
        engine.ui('displayed', run, 0)
        for now in range(1, 20): engine.ui('heartbeat', run, now)
        engine.ui('skip', run, 20); engine.tick(20)
        self.assertIsNone(engine.next_step())

    def test_daemon_restart_does_not_repeat_boot_countdown(self):
        store, engine = self.make(); run = engine.snapshot(0)['run']
        engine.ui('displayed', run, 1)
        restarted = c.Coordinator(store, 'boot-a', 2)
        self.assertFalse(restarted.launch_needed)
        self.assertEqual(restarted.snapshot(2)['reason'], 'service_restarted')
        restarted.tick(500)
        self.assertIsNone(restarted.next_step())

    def test_standby_does_not_create_new_attempt(self):
        store, engine = self.make(); run = engine.snapshot(0)['run']
        engine.ui('skip', run, 1)
        restarted = c.Coordinator(store, 'boot-a', 50000)
        self.assertFalse(restarted.launch_needed)
        self.assertEqual(restarted.snapshot(50000)['run'], run)

    def test_selected_order_and_durable_guard_before_each_worker(self):
        store, engine = self.applying(['usb', 'dts', 'privacy'])
        for feature in ('dts', 'privacy', 'usb'):
            self.assertEqual(engine.next_step(), feature)
            self.assertEqual(store.get('guard')['feature'], feature)
            self.assertEqual(store.get('attempt')['rows'][['dts','privacy','usb'].index(feature)]['state'], 'running')
            self.assertIsNone(engine.next_step(), 'no concurrent worker')
            engine.finish_step(feature, c.outcome('active'))
            self.assertIsNone(store.get('guard'))
        self.assertEqual(engine.snapshot(2)['phase'], 'complete')
        self.assertIsNone(engine.next_step())

    def test_already_active_is_success_without_skipping_other_features(self):
        _, engine = self.applying(['dts', 'usb'])
        engine.next_step(); engine.finish_step('dts', c.outcome('already_active'))
        self.assertEqual(engine.next_step(), 'usb')

    def test_ui_loss_during_worker_does_not_interrupt_it(self):
        _, engine = self.applying(['dts']); run = engine.snapshot(2)['run']
        engine.next_step()
        self.assertEqual(engine.ui('hidden', run, 3)['phase'], 'applying')
        self.assertEqual(engine.ui('skip', run, 4)['phase'], 'applying')
        engine.finish_step('dts', c.outcome('active'))
        self.assertEqual(engine.snapshot(4)['phase'], 'complete')

    def test_known_failure_stops_remaining_steps(self):
        store, engine = self.applying(); engine.next_step()
        engine.finish_step('dts', c.outcome('failed', 'idle_required'))
        self.assertEqual(engine.snapshot(2)['phase'], 'failed')
        self.assertIsNone(store.get('guard'))
        self.assertIsNone(engine.next_step())
        self.assertEqual(engine.snapshot(2)['rows'][1]['state'], 'pending')

    def test_unknown_worker_reply_latches_suspension(self):
        for reply in (None, {}, {'state':'success'}, c.outcome('unknown','restart_required')):
            store, engine = self.applying(); engine.next_step(); engine.finish_step('dts', reply)
            self.assertEqual(engine.snapshot(2)['phase'], 'suspended')
            self.assertIsNotNone(store.get('guard'))
            with self.assertRaises(c.Refused): engine.manual(3)

    def test_crash_or_power_loss_blocks_next_boot_until_explicit_recovery(self):
        store, engine = self.applying(); engine.next_step()
        store.values.pop('attempt')  # /tmp lost at full reboot; persistent guard remains.
        restarted = c.Coordinator(store, 'boot-b', 0)
        self.assertFalse(restarted.launch_needed)
        self.assertEqual(restarted.snapshot(0)['phase'], 'suspended')
        self.assertTrue(restarted.snapshot(0)['can_acknowledge_restart'])
        self.assertEqual(restarted.acknowledge_restart(1)['phase'], 'idle')
        self.assertIsNone(store.get('guard'))
        self.assertIsNone(restarted.next_step())

    def test_cannot_clear_unknown_dsp_result_in_same_boot(self):
        store, engine = self.applying(); engine.next_step()
        restarted = c.Coordinator(store, 'boot-a', 3)
        with self.assertRaises(c.Refused): restarted.acknowledge_restart(4)
        self.assertIsNotNone(store.get('guard'))

    def test_receipt_write_failure_never_authorizes_worker(self):
        store, engine = self.applying()
        original = store.put
        def fail(name, value):
            if name == 'guard': raise OSError('disk full')
            original(name, value)
        store.put = fail
        with self.assertRaises(OSError): engine.next_step()
        self.assertIsNone(engine.running)
        self.assertEqual(engine.record['rows'][0]['state'], 'pending')

    def test_crash_between_runtime_save_and_guard_clear_stays_suspended(self):
        store, engine = self.applying(); engine.next_step()
        original = store.put
        def fail(name, value):
            if name == 'guard' and value is None: raise OSError('disk full')
            original(name, value)
        store.put = fail
        with self.assertRaises(OSError): engine.finish_step('dts', c.outcome('active'))
        store.put = original
        self.assertEqual(c.Coordinator(store, 'boot-a', 3).snapshot(3)['phase'], 'suspended')

    def test_preferences_are_explicit_and_frozen_during_attempt(self):
        store, engine = self.make(automatic=False)
        value = dict(schema=1,automatic=True,selected=['usb'])
        engine.configure(value,1)
        self.assertEqual(engine.snapshot(1)['phase'],'idle')
        engine.manual(2)
        with self.assertRaises(c.Refused): engine.configure(value,3)
        value['selected'].append('dts')
        self.assertEqual(engine.record['selected'],['usb'])

    def test_unselected_features_never_enter_worker_queue(self):
        _, engine = self.applying(['privacy'])
        self.assertEqual(engine.next_step(),'privacy')
        engine.finish_step('privacy',c.outcome('active'))
        self.assertIsNone(engine.next_step())

    def test_stale_ui_cannot_cancel_or_start_new_attempt(self):
        _, engine = self.make(); old = engine.snapshot(0)['run']
        engine.ui('skip',old,1); new = engine.manual(2)['run']
        self.assertNotEqual(old,new)
        with self.assertRaises(c.Refused): engine.ui('apply',old,3)
        with self.assertRaises(c.Refused): engine.ui('skip',old,3)
        self.assertEqual(engine.snapshot(3)['phase'],'waiting')

    def test_clock_rollback_cancels_pending_countdown(self):
        _, engine = self.make(); run=engine.snapshot(0)['run']
        engine.ui('displayed',run,10)
        with self.assertRaises(c.Refused): engine.tick(9)
        self.assertEqual(engine.snapshot(10)['reason'],'clock_changed')

    def test_empty_selection_does_not_launch(self):
        _, engine = self.make(features=[])
        self.assertFalse(engine.launch_needed)
        with self.assertRaises(c.Refused): engine.manual(1)

    def test_malformed_guard_cannot_authorize_restart_recovery(self):
        for guard in ({'schema': 1}, {'schema': True},
                      dict(schema=1, boot=None, run='a'*32, feature='dts', reason='operation_pending')):
            store, _ = self.make()
            store.put('guard', guard)
            with self.assertRaises(c.Refused): c.Coordinator(store, 'boot-b', 0)

    def test_malformed_attempt_is_refused_without_replacement(self):
        for field, value in [('phase', 'surprise'), ('run', None), ('rows', None),
                             ('selected', ['dts', 'dts']), ('kind', 'unknown'),
                             ('started', float('nan'))]:
            store, _ = self.make()
            receipt = store.get('attempt'); receipt[field] = value
            store.put('attempt', receipt)
            with self.assertRaises(c.Refused): c.Coordinator(store, 'boot-a', 1)

    def test_corrupt_config_is_not_treated_as_missing(self):
        for config in ({}, False, dict(schema=True, automatic=True, selected=['dts'])):
            store = c.MemoryStore(); store.put('config', config)
            with self.assertRaises(c.Refused): c.Coordinator(store, 'boot-a', 0)

    def test_unicode_worker_code_is_valid(self):
        self.assertEqual(c.outcome('failed', u'idle_required')['code'], 'idle_required')


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.base = Path(self.temp.name)
        self.persistent = self.base/'persistent'; self.runtime=self.base/'runtime'
        self.persistent.mkdir(mode=0o700); self.runtime.mkdir(mode=0o700)
        self.store = disk.Store(str(self.persistent),str(self.runtime),uid=os.getuid())
    def tearDown(self): self.temp.cleanup()

    def test_boot_identity_survives_process_restart_not_new_runtime(self):
        before=self.store.boot_identity()
        self.assertEqual(self.store.boot_identity(),before)
        (self.runtime/'boot.json').unlink()
        self.assertNotEqual(self.store.boot_identity(),before)

    def test_roundtrip_and_guard_clear_are_atomic_records(self):
        self.store.put('guard',dict(pending='dts'))
        self.assertEqual(self.store.get('guard'),dict(pending='dts'))
        self.store.put('guard',None)
        self.assertIsNone(self.store.get('guard'))
        self.assertEqual(len(list(self.persistent.iterdir())),1)

    def test_symlink_and_writable_receipts_are_rejected(self):
        outside=self.base/'outside'; outside.write_text('untouched')
        (self.persistent/'guard.json').symlink_to(outside)
        with self.assertRaises(ValueError): self.store.put('guard',None)
        with self.assertRaises(ValueError): self.store.get('guard')
        self.assertEqual(outside.read_text(),'untouched')
        (self.persistent/'guard.json').unlink()
        self.store.put('guard',{})
        (self.persistent/'guard.json').chmod(0o666)
        with self.assertRaises(ValueError): self.store.get('guard')

    def test_malformed_boot_identity_is_not_replaced(self):
        self.store.put('boot',dict(schema=1,id='bad'))
        with self.assertRaises(ValueError): self.store.boot_identity()

if __name__=='__main__':unittest.main()
