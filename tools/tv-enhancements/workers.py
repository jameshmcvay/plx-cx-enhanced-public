"""Fixed enhancement adapters; Python 2.7/3, with injectable transports.

Only the existing helpers mutate device state. A successful request is not proof
of activation: each adapter checks its feature-specific receipt and a fresh status.
Transport failures after sending a mutation must never trigger an automatic retry.
"""
from coordinator import FEATURES, outcome


class Unavailable(Exception):
    """No request was sent (for example, no installed helper)."""


class Uncertain(Exception):
    """A request may have reached its worker, but no trustworthy reply arrived."""


def version(value, number):
    return type(value) is int and value == number


def classify(feature, reply):
    """Normalize existing wire formats without accepting transport-only success."""
    if not isinstance(reply, dict):
        return 'unknown'
    state = reply.get('state')
    if feature == 'dts':
        env = reply.get('environment')
        if not isinstance(env, dict) or not version(env.get('schema'), 2):
            return 'unknown'
        if env.get('outcomeUnknown') is not False or reply.get('outcomeUnknown', False) is not False:
            return 'unknown'
        if reply.get('returnValue') is True and env.get('state') in ('ACTIVE', 'INACTIVE', 'REPAIR_REQUIRED'):
            return dict(ACTIVE='active', INACTIVE='ready', REPAIR_REQUIRED='repair_required')[env['state']]
        if reply.get('returnValue') is False and env.get('state') == 'REFUSED':
            codes = dict(IDLE_REQUIRED='idle_required', PREFLIGHT_FAILED='preflight_failed',
                         INCOMPATIBLE='unsupported', REPAIR_REQUIRED='repair_required',
                         APP_REOPEN_REQUIRED='app_reopen_required')
            return codes.get(env.get('code'), 'unknown')
        return 'unknown'
    if not version(reply.get('version'), 1):
        return 'unknown'
    if feature == 'usb':
        if reply.get('scope') != 'boot':
            return 'unknown'
        # This helper deliberately has no returnValue field.
        if reply.get('returnValue', True) is not True:
            return 'unknown'
        if state in ('active', 'ready', 'no_adapter', 'unsupported', 'conflict', 'rolled_back', 'refused'):
            return state
        return 'ready' if state == 'restored' else 'unknown'
    if feature == 'privacy':
        if reply.get('returnValue') is not True or reply.get('scope') != 'boot':
            return 'unknown'
        services = reply.get('services')
        if not isinstance(services, dict) or set(services) != set(('acr', 'ads')):
            return 'unknown'
        if state in ('blocked', 'restored') and all(v == state for v in services.values()):
            return 'active' if state == 'blocked' else 'ready'
        if state == 'unsupported' and all(v == 'unsupported' for v in services.values()):
            return 'unsupported'
        return 'unknown'
    if feature == 'rakuten':
        if reply.get('returnValue') is not True or type(reply.get('autostart')) is not bool:
            return 'unknown'
        enabled = reply.get('enabled')
        if enabled is True and state in ('active', 'waiting', 'unsupported'):
            return state
        if enabled is False and state == 'disabled' and reply['autostart'] is False:
            return 'ready'
    return 'unknown'


class Workers(object):
    def __init__(self, request, idle, now, sleep):
        self.request, self.idle, self.now, self.sleep = request, idle, now, sleep

    def status(self, feature):
        if feature not in FEATURES:
            raise ValueError('invalid feature')
        return classify(feature, self.request(feature, 'status'))

    def apply(self, feature):
        if feature not in FEATURES:
            raise ValueError('invalid feature')
        sent = False
        try:
            before = self.status(feature)
            if before == 'active':
                return outcome('already_active')
            if before == 'unknown':
                return outcome('unknown', 'status_unknown')
            if before not in ('ready', 'repair_required', 'waiting'):
                return outcome('failed', before)
            # The worker's own preflight is still authoritative. This admission
            # check additionally prevents network changes during existing playback.
            if self.idle() is not True:
                return outcome('failed', 'idle_required')
            action = dict(dts='activate', privacy='apply', rakuten='enable', usb='apply')[feature]
            # An already-enabled Rakuten observer may still be attaching. Poll it;
            # sending enable again resets its backoff and is not a status check.
            if feature == 'rakuten' and before == 'waiting':
                after = before
            else:
                response = self.request(feature, action)
                sent = True
                after = classify(feature, response)
            if feature == 'rakuten' and after == 'waiting':
                deadline = self.now() + 20
                while after == 'waiting' and self.now() < deadline:
                    self.sleep(0.25)
                    after = self.status(feature)
                if after == 'waiting':
                    # The enabled observer can attach later; do not call it a
                    # completed failure or permit another automatic batch.
                    return outcome('unknown', 'shortcut_not_ready')
            if after == 'unknown':
                return outcome('unknown', 'activation_unknown')
            if after != 'active':
                if after in ('ready', 'waiting'):
                    return outcome('unknown', 'activation_unknown')
                return outcome('failed', after)
            if self.status(feature) != 'active':
                return outcome('unknown', 'verification_failed')
            return outcome('active')
        except Unavailable:
            # Connect failed before sending. During post-apply verification the
            # earlier mutation still matters, so preserve the suspension.
            return outcome('unknown' if sent else 'failed', 'helper_unavailable')
        except Exception:
            return outcome('unknown', 'worker_unavailable')
