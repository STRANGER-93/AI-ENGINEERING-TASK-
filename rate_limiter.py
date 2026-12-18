
import math
import time

from collections import deque
from threading import Lock


class SlidingWindowRateLimiter:

    def __init__(
        self,
        max_requests=10,
        window_seconds=60,
        clock=time.monotonic
    ):

        if (
            max_requests < 1
            or not math.isfinite(window_seconds)
            or window_seconds <= 0
        ):
            raise ValueError(
                "Rate limit and window must be positive."
            )

        self.max_requests = max_requests
        self.window_seconds = window_seconds

        self._clock = clock

        self._timestamps = deque()

        self._lock = Lock()


    def try_acquire(self):
        """
        Accept a request if capacity is available.

        Returns:
            None: Request accepted.
            int: Seconds until capacity is available.
        """

        with self._lock:

            now = self._clock()

            # Remove expired request timestamps.
            while (
                self._timestamps
                and now - self._timestamps[0]
                >= self.window_seconds
            ):

                self._timestamps.popleft()

            # Reject requests exceeding the limit.
            if len(self._timestamps) >= self.max_requests:

                remaining = (
                    self.window_seconds
                    - (now - self._timestamps[0])
                )

                return max(
                    1,
                    math.ceil(remaining)
                )

            # Record an accepted request.
            self._timestamps.append(now)

            return None
