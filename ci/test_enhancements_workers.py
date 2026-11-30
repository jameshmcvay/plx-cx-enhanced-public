"""Existing helper receipts and asynchronous shared-service contract. No TV IO."""
from pathlib import Path
import sys
import threading
import unittest

ROOT = Path(__file__).resolve().parents[1] / 'tools/tv-enhancements'
sys.path.insert(0, str(ROOT))
import coordinator as c
import workers as w
from runtime import Runtime


def reply(feature, state):
    if feature == 'dts':
        return dict(returnValue=True, environment=dict(schema=2, state=state, outcomeUnknown=False))
    if feature == 'privacy':
        return dict(version=1, returnValue=True, scope='boot', state=state, services=dict(acr=state, ads=state))
    if feature == 'rakuten':
        return dict(version=1, returnValue=True, state=state, enabled=state != 'disabled', autostart=False)
    return dict(version=1, scope='boot', state=state)


class WorkerTests(unittest.TestCase):
    def make(self, feature, replies, idle=True):
        self.calls, self.clock = [], 0
        def request(f, a):
            self.calls.append((f, a)); self.assertEqual(f, feature)
            value = replies.pop(0)
            if isinstance(value, Exception): raise value
            return value
        def sleep(seconds): self.clock += seconds
        return w.Workers(request, lambda: idle, lambda: self.clock, sleep)

    def test_all_features_require_preflight_and_fresh_status_after_apply(self):
        for feature, before, after, action in (
                ('dts', 'INACTIVE', 'ACTIVE', 'activate'),
                ('privacy', 'restored', 'blocked', 'apply'),
                ('rakuten', 'disabled', 'active', 'enable'),
                ('usb', 'ready', 'active', 'apply')):
            engine = self.make(feature, [reply(feature, before), reply(feature, after), reply(feature, after)])
            self.assertEqual(engine.apply(feature), c.outcome('active'))
            self.assertEqual(self.calls, [(feature, 'status'), (feature, action), (feature, 'status')])

    def test_already_active_never_repeats_activation(self):
        engine = self.make('dts', [reply('dts', 'ACTIVE')], idle=False)
        self.assertEqual(engine.apply('dts'), c.outcome('already_active'))
        self.assertEqual(self.calls, [('dts', 'status')])

    def test_playback_admission_refuses_before_mutation(self):
        engine = self.make('usb', [reply('usb', 'ready')], idle=False)
        self.assertEqual(engine.apply('usb'), c.outcome('failed', 'idle_required'))
        self.assertEqual(self.calls, [('usb', 'status')])

    def test_privacy_needs_both_services_blocked(self):
        value = reply('privacy', 'blocked'); value['services']['ads'] = 'restored'
        self.assertEqual(w.classify('privacy', value), 'unknown')

    def test_old_dts_and_transport_only_success_do_not_prove_readiness(self):
        for value in ({'returnValue': True}, {'returnValue':True, 'environment':{'state':'ACTIVE'}},
                      dict(returnValue=True, environment=dict(schema=1, state='ACTIVE'))):
            self.assertEqual(w.classify('dts', value), 'unknown')

    def test_dts_safe_refusal_is_distinct_from_missing_reply(self):
        value = dict(returnValue=False, outcomeUnknown=False,
                     environment=dict(schema=2, state='REFUSED', code='IDLE_REQUIRED', outcomeUnknown=False))
        engine = self.make('dts', [reply('dts', 'INACTIVE'), value])
        self.assertEqual(engine.apply('dts'), c.outcome('failed','idle_required'))
        value['environment']['outcomeUnknown'] = True
        self.assertEqual(w.classify('dts', value), 'unknown')

    def test_no_adapter_or_conflicting_names_never_sends_apply(self):
        for state in ('no_adapter', 'unsupported', 'conflict'):
            engine = self.make('usb', [reply('usb', state)])
            self.assertEqual(engine.apply('usb'), c.outcome('failed', state))
            self.assertEqual(len(self.calls), 1)

    def test_usb_rollback_is_known_failure_recovery_required_is_unknown(self):
        for state, expected in [('rolled_back', c.outcome('failed','rolled_back')),
                                ('recovery_required', c.outcome('unknown','activation_unknown'))]:
            engine = self.make('usb', [reply('usb', 'ready'), reply('usb', state)])
            self.assertEqual(engine.apply('usb'), expected)

    def test_timeout_after_send_never_retries(self):
        engine = self.make('dts', [reply('dts','INACTIVE'), w.Uncertain()])
        self.assertEqual(engine.apply('dts')['state'], 'unknown')
        self.assertEqual(self.calls, [('dts','status'),('dts','activate')])

    def test_absent_helper_before_mutation_is_known_failure(self):
        engine = self.make('usb', [w.Unavailable()])
        self.assertEqual(engine.apply('usb'), c.outcome('failed','helper_unavailable'))

    def test_connection_refusal_before_apply_bytes_is_known_failure(self):
        engine = self.make('usb', [reply('usb','ready'), w.Unavailable()])
        self.assertEqual(engine.apply('usb'), c.outcome('failed','helper_unavailable'))

    def test_ready_after_apply_is_not_a_verified_rollback(self):
        engine = self.make('usb', [reply('usb','ready'), reply('usb','ready')])
        self.assertEqual(engine.apply('usb')['state'], 'unknown')

    def test_lost_post_apply_verification_keeps_suspension(self):
        for result in (w.Unavailable(), reply('usb', 'ready')):
            engine = self.make('usb', [reply('usb','ready'), reply('usb','active'), result])
            self.assertEqual(engine.apply('usb')['state'], 'unknown')

    def test_rakuten_waits_for_observer_without_resending_enable(self):
        engine = self.make('rakuten', [reply('rakuten', s) for s in ('disabled','waiting','waiting','active','active')])
        self.assertEqual(engine.apply('rakuten'), c.outcome('active'))
        self.assertEqual(self.calls.count(('rakuten','enable')),1)
        engine = self.make('rakuten', [reply('rakuten', s) for s in ('waiting','active','active')])
        self.assertEqual(engine.apply('rakuten'), c.outcome('active'))
        self.assertNotIn(('rakuten','enable'),self.calls)

    def test_rakuten_timeout_is_not_success_or_automatic_retry(self):
        engine = self.make('rakuten', [reply('rakuten','waiting') for _ in range(81)])
        self.assertEqual(engine.apply('rakuten'), c.outcome('unknown','shortcut_not_ready'))
        self.assertEqual(self.clock, 20)
        self.assertTrue(all(action == 'status' for _, action in self.calls))


class RuntimeTests(unittest.TestCase):
    def make(self, worker=None, spawn=None):
        store = c.MemoryStore()
        store.put('config',dict(schema=1,automatic=True,selected=['privacy','usb']))
        self.clock = 0
        engine = c.Coordinator(store,'boot-a',self.clock)
        runtime = Runtime(engine,worker or (lambda _:c.outcome('active')),lambda:self.clock,spawn)
        run=engine.record['run']
        runtime.request(dict(method='ui',event='displayed',run=run))
        runtime.request(dict(method='ui',event='apply',run=run))
        return store, runtime

    def test_status_remains_available_while_worker_is_busy(self):
        entered, release, exited = threading.Event(), threading.Event(), threading.Event()
        def worker(feature):
            entered.set(); release.wait(3); exited.set(); return c.outcome('active')
        store, runtime=self.make(worker)
        try:
            runtime.pump(); self.assertTrue(entered.wait(1))
            result=runtime.request(dict(method='status'))
            self.assertEqual(result['status']['phase'],'applying')
            self.assertEqual(store.get('guard')['feature'],'privacy')
            self.assertEqual(result['status']['rows'][0]['state'],'running')
            self.assertEqual(result['status']['rows'][1]['state'],'pending')
            self.assertFalse(runtime.request(dict(method='start'))['returnValue'])
            self.assertIsNone(runtime.coordinator.next_step())
        finally:
            release.set(); self.assertTrue(exited.wait(1))

    def test_guard_is_persisted_before_spawn_and_only_one_worker_runs(self):
        tasks=[]
        store,runtime=self.make(spawn=tasks.append)
        runtime.pump(); runtime.pump()
        self.assertEqual(len(tasks),1)
        self.assertEqual(store.get('guard')['feature'],'privacy')
        tasks.pop()(); runtime.pump()
        self.assertEqual(store.get('guard')['feature'],'usb')
        tasks.pop()(); runtime.pump()
        self.assertIsNone(store.get('guard'))
        self.assertEqual(runtime.request(dict(method='status'))['status']['phase'],'complete')

    def test_worker_exception_stops_remaining_batch(self):
        def worker(_): raise RuntimeError('unavailable')
        tasks=[]
        store,runtime=self.make(worker, tasks.append)
        runtime.pump(); tasks.pop()(); runtime.pump()
        self.assertEqual(runtime.coordinator.record['phase'],'suspended')
        self.assertEqual(store.get('guard')['feature'],'privacy')
        self.assertEqual(tasks,[])

    def test_spawn_failure_preserves_guard(self):
        def spawn(_): raise RuntimeError('thread unavailable')
        store,runtime=self.make(spawn=spawn)
        runtime.pump()
        self.assertEqual(runtime.coordinator.record['phase'],'suspended')
        self.assertIsNotNone(store.get('guard'))

    def test_late_reply_after_spawn_exception_cannot_clear_unknown(self):
        def spawn(target):
            target()
            raise RuntimeError('launcher failed after work')
        store,runtime=self.make(spawn=spawn)
        runtime.pump(); runtime.pump()
        self.assertEqual(runtime.coordinator.record['phase'],'suspended')
        self.assertIsNotNone(store.get('guard'))

    def test_rpc_cannot_accept_shell_paths_or_extra_fields(self):
        _,runtime=self.make()
        for value in (None, {'method':[]}, {'method':'execute','command':'reboot'},
                      {'method':'status','path':'/tmp/file'}, {'method':'ui','event':'apply'}):
            self.assertEqual(runtime.request(value),dict(returnValue=False,code='invalid_request'))

    def test_single_preference_rpc_merges_without_starting_work(self):
        store = c.MemoryStore()
        runtime = Runtime(c.Coordinator(store, 'boot-a', 0),
                          lambda _: self.fail('preferences must not dispatch'), lambda: 0)
        for key, enabled in [('automatic', True), ('usb', False)]:
            result = runtime.request(dict(method='set_preference', key=key, enabled=enabled))
            self.assertTrue(result['returnValue'])
        state = runtime.pump()
        self.assertTrue(state['config']['automatic'])
        self.assertNotIn('usb', state['config']['selected'])
        self.assertEqual(state['phase'], 'idle')
        self.assertFalse(runtime.request(dict(method='set_preference', key='usb', enabled=1))['returnValue'])


class BootLaunchTests(unittest.TestCase):
    def make(self, automatic=True, launch=None):
        self.clock=0; self.tasks=[]; self.launched=[]; self.applied=[]
        self.store=c.MemoryStore()
        self.store.put('config',dict(schema=1,automatic=automatic,selected=['dts']))
        self.engine=c.Coordinator(self.store,'boot-a',0)
        def present():
            self.launched.append(True)
            return {'returnValue':True}
        self.runtime=Runtime(self.engine,self.applied.append,lambda:self.clock,
                             spawn=self.tasks.append,launch_ui=launch or present)
        return self.runtime

    def test_boot_launch_is_once_and_success_is_not_display_acknowledgement(self):
        runtime=self.make()
        runtime.pump(); runtime.pump()
        self.assertEqual(len(self.tasks),1)
        self.assertEqual(self.store.get('attempt')['phase'],'waiting')
        self.tasks.pop()(); runtime.pump()
        self.assertEqual(self.launched,[True])
        self.clock=31; runtime.pump()
        self.assertEqual(runtime.request({'method':'status'})['status']['phase'],'waiting')
        self.assertEqual(self.applied,[])
        self.assertIsNone(self.store.get('guard'))
        self.clock=121; runtime.pump()
        self.assertEqual(self.engine.record['reason'],'display_unavailable')
        self.assertEqual(self.tasks,[])

    def test_failed_launch_skips_without_retry_or_enhancement_work(self):
        for launch in (lambda:{'returnValue':False},lambda:None):
            runtime=self.make(launch=launch)
            runtime.pump(); self.tasks.pop()(); runtime.pump(); runtime.pump()
            self.assertEqual(self.engine.record['phase'],'skipped')
            self.assertEqual(self.applied,[])
            self.assertEqual(self.tasks,[])

    def test_lost_launch_reply_cannot_override_a_real_display_acknowledgement(self):
        runtime=self.make(launch=lambda:{'returnValue':False})
        runtime.pump()
        runtime.request(dict(method='ui',event='displayed',run=self.engine.record['run']))
        self.tasks.pop()(); runtime.pump()
        self.assertEqual(self.engine.record['phase'],'countdown')

    def test_service_restart_does_not_launch_same_boot_again(self):
        runtime=self.make(); runtime.pump()
        restarted=c.Coordinator(self.store,'boot-a',1)
        tasks=[]
        runtime=Runtime(restarted,self.applied.append,lambda:1,
                        spawn=tasks.append,launch_ui=lambda:True)
        runtime.pump()
        self.assertEqual(restarted.record['reason'],'service_restarted')
        self.assertEqual(tasks,[])

    def test_manual_attempt_and_disabled_boot_never_steal_foreground(self):
        runtime=self.make(automatic=False); runtime.pump()
        runtime.request({'method':'start'}); runtime.pump()
        self.assertEqual(self.tasks,[])

    def test_spawn_failure_skips_without_leaving_an_operation_guard(self):
        runtime=self.make()
        def fail(_): raise RuntimeError('no thread')
        runtime.spawn=fail; runtime.pump()
        self.assertEqual(self.engine.record['phase'],'skipped')
        self.assertIsNone(self.store.get('guard'))

    def test_cancel_before_first_pump_prevents_launch(self):
        runtime=self.make()
        runtime.request(dict(method='ui',event='skip',run=self.engine.record['run']))
        runtime.pump()
        self.assertEqual(self.tasks,[])

    def test_late_failure_does_not_cancel_a_new_manual_attempt(self):
        runtime=self.make(launch=lambda:{'returnValue':False}); runtime.pump()
        runtime.request(dict(method='ui',event='skip',run=self.engine.record['run']))
        runtime.request({'method':'start'})
        self.tasks.pop()(); runtime.pump()
        self.assertEqual(self.engine.record['kind'],'manual')
        self.assertEqual(self.engine.record['phase'],'waiting')

    def test_slow_launch_does_not_block_status_or_cancellation(self):
        entered,release=threading.Event(),threading.Event()
        def launch():
            entered.set(); release.wait(3)
            return {'returnValue':True}
        runtime=self.make(launch=launch); threads=[]
        def spawn(target):
            thread=Runtime._spawn(target); threads.append(thread); return thread
        runtime.spawn=spawn
        try:
            runtime.pump(); self.assertTrue(entered.wait(1))
            self.assertEqual(runtime.request({'method':'status'})['status']['phase'],'waiting')
            runtime.request(dict(method='ui',event='skip',run=self.engine.record['run']))
        finally:
            release.set()
            for thread in threads: thread.join(2)
        runtime.pump()
        self.assertEqual(self.engine.record['phase'],'skipped')
        self.assertEqual(self.applied,[])


if __name__=='__main__': unittest.main()
