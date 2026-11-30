"""Serialized coordinator host with one asynchronous enhancement worker.

The server calls request()/pump() from ONE thread. Worker threads only publish a
result; all receipts and state transitions stay on the owning thread. UI polling
does not wait for the DSP or network worker. Python 2.7/3.
"""
import threading
try:
    import queue
except ImportError:
    import Queue as queue
from coordinator import Refused, outcome


class Runtime(object):
    def __init__(self, coordinator, worker, now, spawn=None, launch_ui=None):
        self.coordinator, self.worker, self.now = coordinator, worker, now
        self.spawn = spawn or self._spawn
        self.results = queue.Queue(maxsize=1)
        self.inflight = None
        self.launch_ui = launch_ui
        self.launch_results = queue.Queue(maxsize=1)

    def _present(self, run):
        try:
            reply = self.launch_ui()
            accepted = isinstance(reply, dict) and reply.get('returnValue') is True
        except BaseException:
            accepted = False
        self.launch_results.put((run, accepted))

    def _presentation(self):
        engine = self.coordinator
        try:
            run, accepted = self.launch_results.get_nowait()
        except queue.Empty:
            pass
        else:
            # The UI's actual display acknowledgement outranks a lost launch
            # reply. A late reply must also never affect a newer manual attempt.
            if not accepted and engine.record['run'] == run and engine.record['phase'] == 'waiting':
                engine.ui('failed', run, self.now())
        if self.launch_ui is not None and engine.launch_needed:
            # Coordinator persisted this boot attempt before exposing the flag.
            # Service restart never reclaims it, even if spawning fails here.
            engine.launch_needed = False
            if engine.record['kind'] == 'boot' and engine.record['phase'] == 'waiting':
                run = engine.record['run']
                try:
                    self.spawn(lambda: self._present(run))
                except Exception:
                    engine.ui('failed', run, self.now())

    @staticmethod
    def _spawn(target):
        thread = threading.Thread(target=target)
        # Process exit never pretends to cancel a remote helper. The durable
        # operation guard is retained for recovery after an interrupted daemon.
        thread.daemon = True
        thread.start()
        return thread

    def _work(self, feature):
        try:
            result = self.worker(feature)
        except BaseException:
            result = outcome('unknown', 'worker_unavailable')
        self.results.put((feature, result))

    def pump(self):
        try:
            feature, result = self.results.get_nowait()
        except queue.Empty:
            pass
        else:
            if feature != self.inflight:
                raise RuntimeError('unexpected worker result')
            if self.coordinator.record['phase'] == 'applying':
                self.coordinator.finish_step(feature, result)
            # A launcher that raised after starting work already suspended the
            # attempt. Its late reply cannot clear the durable unknown guard.
            self.inflight = None
        self.coordinator.tick(self.now())
        self._presentation()
        if self.inflight is None:
            feature = self.coordinator.next_step()
            if feature is not None:
                self.inflight = feature
                try:
                    self.spawn(lambda: self._work(feature))
                except Exception:
                    # Do not infer that a launcher exception proves no work ran.
                    # Keep the durable guard; any eventual reply is left unread.
                    self.coordinator.finish_step(feature, outcome('unknown', 'worker_unavailable'))
        return self.coordinator.snapshot(self.now())

    def request(self, payload):
        """Fixed methods only. The transport must authenticate before calling."""
        try:
            if not isinstance(payload, dict):
                raise Refused('invalid_request')
            method = payload.get('method')
            fields = dict(status=('method',), configure=('method', 'config'),
                          set_preference=('method', 'key', 'enabled'),
                          start=('method',), ui=('method', 'event', 'run'),
                          acknowledge_restart=('method',))
            if not isinstance(method, str) and not isinstance(method, type(u'')):
                raise Refused('invalid_request')
            if method not in fields or set(payload) != set(fields[method]):
                raise Refused('invalid_request')
            now = self.now()
            if method == 'configure':
                result = self.coordinator.configure(payload['config'], now)
            elif method == 'set_preference':
                result = self.coordinator.set_preference(payload['key'], payload['enabled'], now)
            elif method == 'start':
                result = self.coordinator.manual(now)
            elif method == 'ui':
                result = self.coordinator.ui(payload['event'], payload['run'], now)
            elif method == 'acknowledge_restart':
                result = self.coordinator.acknowledge_restart(now)
            else:
                result = self.coordinator.snapshot(now)
            # Dispatch happens in pump(), after the UI's cancel event had a
            # chance to win at the deadline. No worker starts in an RPC handler.
            return dict(returnValue=True, status=result)
        except Refused as error:
            return dict(returnValue=False, code=str(error))
