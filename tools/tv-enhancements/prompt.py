"""Transport-independent, dry-run boot prompt. No enhancement execution capability."""
from __future__ import division
import math

FEATURES = ('DTS audio', 'Privacy controls', 'Rakuten shortcut', 'USB Ethernet')


class Prompt(object):
    """One attempt per instance. Callers serialize events and supply monotonic time.

    A display acknowledgement begins the countdown. Continued visibility is leased:
    a missing heartbeat skips the attempt, even when the deadline also expires.
    Terminal states never restart. This prototype emits WOULD APPLY, never executes.
    """
    def __init__(self, seconds=15, selected=FEATURES):
        if not 5 <= seconds <= 60 or not selected or any(x not in FEATURES for x in selected):
            raise ValueError('invalid prompt configuration')
        self.seconds = seconds
        self.selected = tuple(x for i, x in enumerate(selected) if x not in selected[:i])
        self.state = 'waiting'
        self.reason = ''
        self.deadline = None
        self.seen = None
        self.last_time = None

    def _skip(self, reason):
        self.state, self.reason = 'skipped', reason

    def event(self, action, now):
        if action not in ('displayed', 'heartbeat', 'tick', 'apply', 'skip', 'hidden', 'failed'):
            raise ValueError('unknown event')
        if math.isnan(now) or math.isinf(now):
            raise ValueError('invalid clock')
        if self.state in ('skipped', 'would_apply'):
            return self.snapshot(now)
        if self.last_time is not None and now < self.last_time:
            self._skip('clock_changed')
        self.last_time = now
        # Cancellation wins when delivered before a deadline tick, including at zero.
        if action in ('skip', 'hidden', 'failed'):
            self._skip(action)
        elif self.state == 'waiting':
            if action == 'displayed':
                self.state = 'countdown'
                self.deadline, self.seen = now + self.seconds, now
        elif self.state == 'countdown':
            if now - self.seen > 2:
                self._skip('display_lost')
            else:
                if action == 'heartbeat':
                    self.seen = now
                if action == 'apply' or now >= self.deadline:
                    self.state = 'would_apply'
                    self.reason = 'apply_now' if action == 'apply' else 'countdown'
        return self.snapshot(now)

    def snapshot(self, now):
        remaining = self.seconds if self.deadline is None else max(0, int(math.ceil(self.deadline-now)))
        return dict(state=self.state, reason=self.reason, remaining=remaining,
                    seconds=self.seconds, selected=list(self.selected), dry_run=True)
