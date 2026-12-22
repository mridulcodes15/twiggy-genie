"""The current time. Always call clock.now(), so tests can replace it and jump ahead."""
import time


def now() -> int:
    return int(time.time())  # seconds since 1970 (UTC)
