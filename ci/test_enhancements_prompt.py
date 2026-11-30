"""Pure countdown policy tests. No TV, service calls, or enhancement execution."""
import importlib.util
from pathlib import Path
import unittest
import http.client
import json
import sys
import threading

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('enhancement_prompt', ROOT / 'tools/tv-enhancements/prompt.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
Prompt = module.Prompt
sys.path.insert(0, str(ROOT / 'tools/tv-enhancements'))
from preview import Preview
sys.path.pop(0)


class Tests(unittest.TestCase):
    def test_no_display_means_no_countdown_or_apply(self):
        p = Prompt()
        for action in ('tick', 'heartbeat', 'apply'):
            self.assertEqual(p.event(action, 500)['state'], 'waiting')

    def test_countdown_starts_at_display_not_process_start(self):
        p = Prompt()
        p.event('tick', 0)
        self.assertEqual(p.event('displayed', 100)['remaining'], 15)
        self.assertEqual(p.event('heartbeat', 101)['remaining'], 14)

    def test_visible_countdown_completes_without_an_executor(self):
        p = Prompt(); p.event('displayed', 0)
        for now in range(1, 15):
            self.assertEqual(p.event('heartbeat', now)['state'], 'countdown')
        value = p.event('heartbeat', 15)
        self.assertEqual((value['state'], value['reason'], value['dry_run']), ('would_apply', 'countdown', True))
        self.assertFalse(hasattr(p, 'executor'))

    def test_apply_now_is_explicit_and_terminal(self):
        p = Prompt(); p.event('displayed', 0)
        self.assertEqual(p.event('apply', 1)['reason'], 'apply_now')
        for action in ('displayed', 'skip', 'apply', 'tick'):
            self.assertEqual(p.event(action, 2)['state'], 'would_apply')

    def test_skip_back_hidden_and_failure_cannot_be_rearmed(self):
        for action in ('skip', 'hidden', 'failed'):
            p = Prompt(); p.event('displayed', 0); p.event(action, 1)
            for event in ('displayed', 'heartbeat', 'apply', 'tick'):
                self.assertEqual(p.event(event, 30)['state'], 'skipped')

    def test_cancel_at_deadline_wins_if_delivered_before_tick(self):
        p = Prompt(); p.event('displayed', 0)
        for now in range(1, 15): p.event('heartbeat', now)
        self.assertEqual(p.event('skip', 15)['state'], 'skipped')
        self.assertEqual(p.event('tick', 15)['state'], 'skipped')

    def test_lost_display_cannot_expire_into_apply(self):
        for action in ('tick', 'heartbeat', 'apply'):
            p = Prompt(); p.event('displayed', 0)
            result = p.event(action, 30)
            self.assertEqual((result['state'], result['reason']), ('skipped', 'display_lost'))

    def test_repeat_display_does_not_extend_deadline(self):
        p = Prompt(); p.event('displayed', 10)
        self.assertEqual(p.event('displayed', 11)['remaining'], 14)

    def test_clock_rollback_skips(self):
        p = Prompt(); p.event('displayed', 10)
        self.assertEqual(p.event('heartbeat', 9)['reason'], 'clock_changed')

    def test_invalid_clock_and_protocol_do_not_advance(self):
        p = Prompt()
        for value in (float('inf'), float('nan')):
            with self.assertRaises(ValueError): p.event('displayed', value)
        with self.assertRaises(ValueError): p.event('execute_shell', 0)
        self.assertEqual(p.state, 'waiting')

    def test_selected_features_are_fixed_for_the_attempt(self):
        selected = ['DTS audio', 'Privacy controls']
        p = Prompt(selected=selected); selected.append('USB Ethernet')
        self.assertEqual(p.snapshot(0)['selected'], ['DTS audio', 'Privacy controls'])
        for args in ({'seconds': 0}, {'seconds': 61}, {'selected': []}, {'selected': ['unknown']}):
            with self.assertRaises(ValueError): Prompt(**args)

class ProtocolTests(unittest.TestCase):
    def setUp(self):
        self.server = Preview(0)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown(); self.thread.join(); self.server.server_close()

    def request(self, action, run=None, origin=None):
        connection = http.client.HTTPConnection('127.0.0.1', self.server.server_port, timeout=2)
        connection.request('POST', '/event', json.dumps(dict(action=action, run=run)),
                           {'Origin': self.server.origin if origin is None else origin})
        response = connection.getresponse()
        result = response.status, json.loads(response.read())
        connection.close()
        return result

    def test_start_display_cancel_and_terminal_receipt(self):
        status, value = self.request('new'); self.assertEqual(status, 200)
        run = value['run']; self.assertEqual(value['state'], 'waiting')
        self.assertEqual(self.request('displayed', run)[1]['state'], 'countdown')
        self.assertEqual(self.request('skip', run)[1]['state'], 'skipped')
        self.assertEqual(self.request('apply', run)[1]['state'], 'skipped')

    def test_old_page_cannot_act_on_a_new_attempt(self):
        old = self.request('new')[1]['run']; current = self.request('new')[1]['run']
        self.assertNotEqual(old, current)
        self.assertEqual(self.request('apply', old)[0], 409)
        self.assertEqual(self.server.prompt.state, 'waiting')

    def test_cross_origin_cannot_start_an_attempt(self):
        for _ in range(25):
            self.assertEqual(self.request('new', origin='https://example.org')[0], 403)
        self.assertIsNone(self.server.prompt)

    def test_requests_without_a_run_or_with_unknown_actions_are_rejected(self):
        self.assertEqual(self.request('apply')[0], 409)
        run = self.request('new')[1]['run']
        self.assertEqual(self.request('shell', run)[0], 400)
        self.assertEqual(self.server.prompt.state, 'waiting')

    def test_preview_serves_only_its_fixed_assets(self):
        for path, expected in (('/', 200), ('/preview.js', 200), ('/theme.css', 200), ('/../../src/config.local.h', 404)):
            connection = http.client.HTTPConnection('127.0.0.1', self.server.server_port, timeout=2)
            connection.request('GET', path); response = connection.getresponse()
            self.assertEqual(response.status, expected)
            self.assertIn("frame-ancestors 'none'", response.getheader('Content-Security-Policy'))
            response.read(); connection.close()


if __name__ == '__main__': unittest.main()
