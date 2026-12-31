"""Request limits kept in memory.

They reset when the server restarts and are counted separately by each server
process, so run one process. The provider's own free-plan limit is the backstop.
"""
import threading
import time
from collections import deque

DAY = 24 * 60 * 60


class RateLimiter:
    def __init__(self, per_minute, per_day, clock=time.time):
        self.per_minute = per_minute
        self.per_day = per_day
        self.clock = clock
        self.lock = threading.Lock()
        self.visitors = {}
        self.day = None
        self.used_today = 0

    def check(self, visitor):
        """Count one request. Return None if allowed, or "minute" / "day" if refused."""
        now = self.clock()
        with self.lock:
            today = int(now // DAY)
            if today != self.day:
                self.day = today
                self.used_today = 0

            self._forget_old(now)
            if self.used_today >= self.per_day:
                return "day"
            recent = self.visitors.setdefault(visitor, deque())
            if len(recent) >= self.per_minute:
                return "minute"

            recent.append(now)
            self.used_today += 1
            return None

    def _forget_old(self, now):
        for visitor in list(self.visitors):
            times = self.visitors[visitor]
            while times and now - times[0] >= 60:
                times.popleft()
            if not times:
                del self.visitors[visitor]


def visitor_address(peer, forwarded_for, trusted_proxies):
    """Find the visitor's address.

    Each trusted proxy appends the address it saw to X-Forwarded-For, so only the
    last `trusted_proxies` entries can be believed. Earlier ones can be faked.
    """
    if trusted_proxies > 0 and forwarded_for:
        entries = [entry.strip() for entry in forwarded_for.split(",")]
        if len(entries) >= trusted_proxies:
            return entries[-trusted_proxies]
    return peer
