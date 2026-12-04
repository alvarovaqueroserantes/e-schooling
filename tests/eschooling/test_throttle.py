"""Slowing down whoever guesses passwords, on a clock the tests move by hand.

Every limit here is about time, and a test that sleeps to check a fifteen-minute
window is a test nobody runs. So the throttle takes its clock as an argument and
these tests hand it one that only moves when told to.
"""

import threading

import pytest
import throttle


class Clock:
    """Monotonic seconds that advance only when a test says so."""

    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


@pytest.fixture
def clock() -> Clock:
    return Clock()


def test_an_address_gets_its_attempts_and_then_waits_for_the_oldest_to_expire(clock):
    """Five wrong passwords, each on a different account, from one address.

    Different accounts on purpose: the per-account backoff must not be what
    stops this, or the test would pass for the wrong reason.
    """
    limit = throttle.Throttle(attempts=5, window=900, clock=clock)
    for n in range(5):
        assert limit.admit("203.0.113.9", f"guess{n}@example.com") == 0
        clock.advance(10)

    # The first attempt was at 1000 and counts until 1900; it is now 1050.
    assert limit.admit("203.0.113.9", "another@example.com") == 850
    clock.advance(849)
    assert limit.admit("203.0.113.9", "another@example.com") == 1
    clock.advance(1)
    assert limit.admit("203.0.113.9", "another@example.com") == 0


def test_another_address_is_not_held_back_by_the_first(clock):
    limit = throttle.Throttle(attempts=2, window=900, clock=clock)
    assert limit.admit("203.0.113.9", "a@example.com") == 0
    assert limit.admit("203.0.113.9", "b@example.com") == 0
    assert limit.admit("203.0.113.9", "c@example.com") > 0
    assert limit.admit("198.51.100.4", "c@example.com") == 0


def test_attempts_are_counted_before_they_finish(clock):
    """The burst this exists for: every request arrives before any has hashed.

    Counting only finished failures would let all of them through the check,
    and every one of them would then spend a fifth of a second of CPU.
    """
    limit = throttle.Throttle(attempts=3, window=900, clock=clock)
    admitted = [limit.admit("203.0.113.9", f"burst{n}@example.com") for n in range(10)]
    assert admitted.count(0) == 3


def test_threads_checking_at_the_same_moment_cannot_all_slip_through(clock):
    """FastAPI runs the sign-in route in a thread pool; the check and the count
    have to be one step, or two threads both see "one attempt left"."""
    limit = throttle.Throttle(attempts=10, window=900, clock=clock)
    results: list[int] = []
    lock = threading.Lock()

    def attempt(n: int) -> None:
        wait = limit.admit("203.0.113.9", f"thread{n}@example.com")
        with lock:
            results.append(wait)

    threads = [threading.Thread(target=attempt, args=(n,)) for n in range(60)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert results.count(0) == 10


def test_a_refused_attempt_is_not_counted(clock):
    """Knocking while told to wait does not push the wait further away."""
    limit = throttle.Throttle(attempts=1, window=900, clock=clock)
    assert limit.admit("203.0.113.9", "a@example.com") == 0
    for _ in range(20):
        assert limit.admit("203.0.113.9", "b@example.com") == 900
    clock.advance(900)
    assert limit.admit("203.0.113.9", "b@example.com") == 0


def test_a_correct_password_takes_its_attempt_back(clock):
    """The limit counts failures. Signing in correctly is not one."""
    limit = throttle.Throttle(attempts=3, window=900, clock=clock)
    assert limit.admit("203.0.113.9", "wrong1@example.com") == 0
    assert limit.admit("203.0.113.9", "wrong2@example.com") == 0
    assert limit.admit("203.0.113.9", "family@example.com") == 0
    limit.succeeded("203.0.113.9", "family@example.com")

    assert limit.admit("203.0.113.9", "wrong3@example.com") == 0
    assert limit.admit("203.0.113.9", "wrong4@example.com") > 0


def test_one_account_backs_off_exponentially_after_the_free_failures(clock):
    """Many addresses, one account: what the per-address limit cannot see.

    Each attempt comes from a new address, so only the account's backoff can be
    what makes them wait.
    """
    limit = throttle.Throttle(attempts=100, window=900, clock=clock)
    addresses = (f"198.51.100.{n}" for n in range(1, 200))

    for _ in range(throttle.FREE_FAILURES + 1):
        assert limit.admit(next(addresses), "family@example.com") == 0

    waits = []
    for _ in range(6):
        wait = limit.admit(next(addresses), "family@example.com")
        waits.append(wait)
        clock.advance(wait)
        assert limit.admit(next(addresses), "family@example.com") == 0
    assert waits == [1, 2, 4, 8, 16, 32]


def test_the_backoff_stops_growing(clock):
    """Also the most a stranger can lock a family out for by guessing."""
    assert throttle.backoff(throttle.FREE_FAILURES) == 0
    assert throttle.backoff(throttle.FREE_FAILURES + 1) == throttle.FIRST_WAIT
    assert throttle.backoff(60) == throttle.LONGEST_WAIT

    limit = throttle.Throttle(attempts=1000, window=900, clock=clock)
    for n in range(40):
        clock.advance(limit.admit(f"198.51.100.{n}", "family@example.com"))
        assert limit.admit(f"198.51.100.{n}", "family@example.com") == 0
    assert limit.admit("203.0.113.1", "family@example.com") == throttle.LONGEST_WAIT


def test_the_right_password_clears_the_account(clock):
    limit = throttle.Throttle(attempts=100, window=900, clock=clock)
    for n in range(throttle.FREE_FAILURES + 1):
        assert limit.admit(f"198.51.100.{n}", "family@example.com") == 0
    assert limit.admit("203.0.113.1", "family@example.com") > 0

    clock.advance(1)
    assert limit.admit("203.0.113.1", "family@example.com") == 0
    limit.succeeded("203.0.113.1", "family@example.com")
    # From nothing: the free failures are free again.
    for n in range(throttle.FREE_FAILURES + 1):
        assert limit.admit("203.0.113.1", "family@example.com") == 0


def test_an_account_is_forgotten_after_a_quiet_day(clock):
    """A family that mistyped a dozen times yesterday starts today from zero."""
    limit = throttle.Throttle(attempts=1000, window=900, clock=clock)
    for n in range(12):
        clock.advance(limit.admit(f"198.51.100.{n}", "family@example.com"))
        limit.admit(f"198.51.100.{n}", "family@example.com")
    assert limit.admit("203.0.113.1", "family@example.com") > 0

    clock.advance(throttle.FORGET_AFTER)
    for _ in range(throttle.FREE_FAILURES + 1):
        assert limit.admit("203.0.113.1", "family@example.com") == 0


def test_the_memory_it_keeps_is_bounded(clock, monkeypatch):
    """However many addresses and made-up emails arrive, the counts stop growing."""
    monkeypatch.setattr(throttle, "REMEMBERED", 5)
    limit = throttle.Throttle(attempts=10, window=900, clock=clock)
    for n in range(50):
        limit.admit(f"198.51.100.{n}", f"made-up{n}@example.com")
    assert len(limit._addresses) == 5
    assert len(limit._accounts) == 5


def test_a_throttle_without_attempts_or_window_is_refused():
    with pytest.raises(ValueError):
        throttle.Throttle(attempts=0, window=900)
    with pytest.raises(ValueError):
        throttle.Throttle(attempts=5, window=0)


@pytest.mark.parametrize(
    ("seconds", "said"),
    [
        (1, "1 second"),
        (42, "42 seconds"),
        (60, "1 minute"),
        (61, "2 minutes"),
        (900, "15 minutes"),
    ],
)
def test_a_wait_is_said_the_way_a_person_says_it(seconds, said):
    assert throttle.in_words(seconds) == said
