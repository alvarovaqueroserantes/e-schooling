"""Slowing down whoever guesses passwords, before a guess costs anything.

Signing in hashes the password with PBKDF2 at 240,000 iterations, which is the
point of it: a stolen database is slow to crack. It also means every attempt
costs this process a fifth of a second of CPU, so without a limit a loop of
wrong passwords is both a guessing attack and a way to keep the one BFF busy.

Two limits, because they stop two different attackers:

  * **Per client address**, a fixed number of failed sign-ins per window
    (`ESCHOOLING_LOGIN_ATTEMPTS`, `ESCHOOLING_LOGIN_WINDOW_SECONDS`). It stops
    one machine trying many passwords, on one account or across many.
  * **Per account**, an exponential backoff after a few free failures. It stops
    many machines trying one account, which the per-address limit cannot see.

**An attempt is counted when it is let in, not when it fails.** Counting only
failures would let a burst of simultaneous requests all pass the check before
the first of them finished hashing, and the flood this exists to stop would
burn the CPU anyway. So every attempt that is admitted counts against both
limits straight away, and a correct password takes its count back.

**In memory, and that is enough here.** The BFF is exactly one process: the
task queue in `tasks.py` already depends on it. A restart forgets the counts,
which gives an attacker one fresh window per restart; not worth a table.

It knows nothing about FastAPI. The caller hands it an address and an account
name and gets back how long to wait.
"""

from __future__ import annotations

import math
import threading
import time
from collections import OrderedDict, deque
from typing import Callable

#: Failures on one account that cost no wait at all. A family mistyping a
#: password twice or three times must not be told to wait.
FREE_FAILURES = 3

#: The first wait after the free failures, in seconds. It doubles with each
#: failure after that.
FIRST_WAIT = 1.0

#: The longest wait between two attempts on one account. Also the most a
#: stranger can lock a family out for by guessing at their address.
LONGEST_WAIT = 5 * 60.0

#: How long an account's failures are remembered without another attempt.
FORGET_AFTER = 24 * 3600.0

#: How many addresses, and how many accounts, are tracked at most. Past it the
#: least recently seen are forgotten, so the counts cannot grow without bound
#: however many addresses or made-up emails arrive.
REMEMBERED = 10_000


def backoff(failures: int) -> float:
    """The wait before the next attempt on an account with that many failures."""
    if failures <= FREE_FAILURES:
        return 0.0
    return min(FIRST_WAIT * 2 ** (failures - FREE_FAILURES - 1), LONGEST_WAIT)


def in_words(seconds: int) -> str:
    """A wait as a person says it: seconds up to a minute, minutes after."""
    if seconds < 60:
        return "1 second" if seconds == 1 else f"{seconds} seconds"
    minutes = math.ceil(seconds / 60)
    return "1 minute" if minutes == 1 else f"{minutes} minutes"


class Throttle:
    """Both limits, for one kind of attempt. Safe to share between threads.

    FastAPI runs the sign-in route in a thread pool, so two attempts can be
    checked at the same moment; the lock is what makes "check, then count" one
    step instead of two.
    """

    def __init__(
        self,
        attempts: int,
        window: float,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if attempts < 1 or window <= 0:
            raise ValueError("a throttle needs at least one attempt and a window")
        self.attempts = attempts
        self.window = float(window)
        self._clock = clock
        self._lock = threading.Lock()
        # Oldest first in both, so trimming starts at the front.
        self._addresses: OrderedDict[str, deque[float]] = OrderedDict()
        self._accounts: OrderedDict[str, tuple[int, float]] = OrderedDict()

    def admit(self, address: str, account: str) -> int:
        """Whole seconds to wait, or 0: the attempt may go ahead and is counted.

        Nothing is counted when the answer is a wait. A refused attempt costs
        the server nothing, so it does not need to cost the client more.
        """
        with self._lock:
            now = self._clock()
            stamps = self._recent(address, now)
            wait = 0.0
            if len(stamps) >= self.attempts:
                wait = stamps[0] + self.window - now
            failures, last = self._failures(account, now)
            wait = max(wait, last + backoff(failures) - now)
            if wait > 0:
                return max(1, math.ceil(wait))

            stamps.append(now)
            self._addresses[address] = stamps
            self._addresses.move_to_end(address)
            self._accounts[account] = (failures + 1, now)
            self._accounts.move_to_end(account)
            self._trim()
            return 0

    def succeeded(self, address: str, account: str) -> None:
        """A correct password: that attempt stops counting against either limit.

        The newest stamp of the address goes, which is this attempt's or one a
        moment younger; the limit reads how many there are, not whose they
        are. The account starts from nothing, since whoever got in is the owner.
        """
        with self._lock:
            stamps = self._addresses.get(address)
            if stamps:
                stamps.pop()
                if not stamps:
                    del self._addresses[address]
            self._accounts.pop(account, None)

    def _recent(self, address: str, now: float) -> deque[float]:
        stamps = self._addresses.get(address) or deque()
        while stamps and stamps[0] <= now - self.window:
            stamps.popleft()
        if not stamps:
            self._addresses.pop(address, None)
        return stamps

    def _failures(self, account: str, now: float) -> tuple[int, float]:
        failures, last = self._accounts.get(account, (0, now))
        if now - last >= FORGET_AFTER:
            self._accounts.pop(account, None)
            return 0, now
        return failures, last

    def _trim(self) -> None:
        while len(self._addresses) > REMEMBERED:
            self._addresses.popitem(last=False)
        while len(self._accounts) > REMEMBERED:
            self._accounts.popitem(last=False)
