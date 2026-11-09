import threading
import time

class CircuitOpenError(Exception):
    pass

class BulkheadFullError(Exception):
    pass

class CircuitBreaker:
    """CLOSED -> (N failures) -> OPEN -> (timeout) -> HALF_OPEN -> success: CLOSED / failure: OPEN"""

    def __init__(self, name, failure_threshold=3, reset_timeout=15):
        self.name = name
        self.failure_threshold = failure_threshold
        self.reset_timeout = reset_timeout
        self.state = "CLOSED"
        self.failures = 0
        self.opened_at = 0.0
        self.lock = threading.Lock()

    def call(self, fn, *args, **kwargs):
        with self.lock:
            if self.state == "OPEN":
                if time.time() - self.opened_at >= self.reset_timeout:
                    self._set("HALF_OPEN")
                else:
                    raise CircuitOpenError(f"{self.name} circuit is OPEN")
        try:
            result = fn(*args, **kwargs)
        except Exception:
            with self.lock:
                self.failures += 1
                if self.state == "HALF_OPEN" or self.failures >= self.failure_threshold:
                    self.opened_at = time.time()
                    self._set("OPEN")
            raise
        with self.lock:
            self.failures = 0
            if self.state != "CLOSED":
                self._set("CLOSED")
        return result

    def _set(self, state):
        print(f"[circuit:{self.name}] {self.state} -> {state}")
        self.state = state

class Bulkhead:
    """Caps concurrent calls to one dependency so it can't use up every worker thread."""

    def __init__(self, name, max_concurrent, wait_seconds=2):
        self.name = name
        self.sem = threading.BoundedSemaphore(max_concurrent)
        self.wait_seconds = wait_seconds

    def call(self, fn, *args, **kwargs):
        if not self.sem.acquire(timeout=self.wait_seconds):
            raise BulkheadFullError(f"{self.name} bulkhead full")
        try:
            return fn(*args, **kwargs)
        finally:
            self.sem.release()
