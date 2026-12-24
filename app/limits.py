"""Limits how often one caller may do something. Used for demo sessions, test tokens and chat messages."""
import threading
from collections import deque

from fastapi import Request

from . import clock
from .settings import PROXY_COUNT


class RateLimit:
    """At most `calls` per `seconds` for each key, for example each IP address.

    The times are kept in memory: IP addresses are never stored, and a restart starts from zero.
    With several copies of the app, each one counts for itself.
    """

    def __init__(self, calls: int, seconds: int):
        self.calls = calls
        self.seconds = seconds
        self._times: dict[str, deque[int]] = {}  # key -> when it called, oldest first
        self._lock = threading.Lock()  # requests run in several threads

    def allow(self, key: str) -> bool:
        """Counts this call and says whether it may go on."""
        with self._lock:
            self._forget_old_calls()
            times = self._times.setdefault(key, deque())
            if len(times) >= self.calls:
                return False
            times.append(clock.now())
            return True

    def reset(self) -> None:
        self._times.clear()

    def _forget_old_calls(self) -> None:
        """Runs on every call, so the memory in use never grows beyond one time window."""
        oldest_allowed = clock.now() - self.seconds
        for key, times in list(self._times.items()):
            while times and times[0] <= oldest_allowed:
                times.popleft()
            if not times:
                del self._times[key]


def client_ip(request: Request) -> str:
    """The caller's address, in a way the caller cannot fake.

    Each proxy adds the address it sees at the END of X-Forwarded-For. A caller can write anything at the
    front, so we count from the end: with one proxy, the last entry is the real one.
    Vercel is one proxy. It even replaces the whole header, so there is only one entry.
    """
    entries = [e.strip() for line in request.headers.getlist("x-forwarded-for") for e in line.split(",")]
    if 0 < PROXY_COUNT <= len(entries):
        return entries[-PROXY_COUNT]
    return request.client.host if request.client else "unknown"
