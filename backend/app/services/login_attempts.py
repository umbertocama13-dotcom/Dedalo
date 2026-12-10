"""Counter of failed logins per username, kept in memory (decision of update.md, 1.6).

It never blocks anybody: from the threshold on, the failed-login response carries a
warning, and the next successful login of that username shows it once, then the counter
restarts. Known limits, accepted for an installation on the factory LAN: the counter is
lost when the backend restarts and is not shared between several backend processes.

Usernames that do not exist are counted too, in the same way, so the warning never
reveals whether a username is valid.
"""

import threading
from collections import OrderedDict

# Bounds the memory an attacker could fill by trying many invented usernames.
MAX_TRACKED_USERNAMES = 10_000


class LoginAttemptTracker:
    """Thread-safe counter of consecutive failed logins per username (case-insensitive)."""

    def __init__(self, warn_threshold: int, max_usernames: int = MAX_TRACKED_USERNAMES) -> None:
        """Creates an empty tracker.

        Args:
            warn_threshold: Failed attempts from which the warning is shown.
            max_usernames: Usernames remembered at most; the oldest is forgotten first.
        """
        self.warn_threshold = warn_threshold
        self._max_usernames = max_usernames
        self._failures: OrderedDict[str, int] = OrderedDict()
        # Sync routes run in a thread pool: two logins can update the counter at once.
        self._lock = threading.Lock()

    def record_failure(self, username: str) -> int | None:
        """Counts a failed login.

        Args:
            username: Username typed at login (existing or not).

        Returns:
            The number of consecutive failures when it reached the threshold, else None.
        """
        key = username.casefold()
        with self._lock:
            count = self._failures.pop(key, 0) + 1
            self._failures[key] = count
            while len(self._failures) > self._max_usernames:
                self._failures.popitem(last=False)
        return count if count >= self.warn_threshold else None

    def record_success(self, username: str) -> int | None:
        """Restarts the counter after a successful login.

        Args:
            username: Username that logged in.

        Returns:
            The failures that preceded this login if they reached the threshold (to be
            shown once), else None.
        """
        with self._lock:
            count = self._failures.pop(username.casefold(), 0)
        return count if count >= self.warn_threshold else None
