import threading
import time


class RateLimiter:
    """Allow at most `limit` recorded events per key within `window` seconds."""

    def __init__(self, limit, window, clock=time.monotonic):
        self.limit = limit
        self.window = window
        self.clock = clock
        self.events = {}  # key -> times of recent events
        self.lock = threading.Lock()

    def retry_after(self, key):
        """Whole seconds until another attempt is allowed, or 0 if one is allowed now."""
        with self.lock:
            recent, now = self._recent(key)
            if len(recent) < self.limit:
                return 0
            return int(self.window - (now - recent[-self.limit])) + 1

    def record(self, key):
        with self.lock:
            recent, now = self._recent(key)
            self.events[key] = recent + [now]
            if len(self.events) > 10_000:  # never let attackers grow memory without limit
                for other in list(self.events):
                    self._recent(other)

    def reset(self, key):
        with self.lock:
            self.events.pop(key, None)

    def clear(self):
        with self.lock:
            self.events.clear()

    def _recent(self, key):
        now = self.clock()
        recent = [t for t in self.events.get(key, []) if now - t < self.window]
        if recent:
            self.events[key] = recent
        else:
            self.events.pop(key, None)
        return recent, now