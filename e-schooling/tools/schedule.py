"""The calendar, and why it never says a family is behind.

The single most common reason a home-educating family abandons a planner is that
it is built on a rigid calendar: it assigns week 7 to the week of 20 October, the
child gets ill for nine days, and from then on the screen is a wall of red. What
the software calls "overdue" the family calls "the week my son had a fever", and
the tool that keeps saying it stops being used.

So the plan here follows the family and not the clock. **A week is due when the
week before it has been taught**, not on a date decided in September. There is no
late, because there is nothing to be late for.

That leaves the calendar with three honest jobs:

  * say which days a subject is worked on, so `/today` can say what is on today
    instead of listing everything at once;
  * skip the breaks, so nothing is proposed on Christmas Day;
  * and project a finish, so a family can see whether the pace they actually
    keep gets them where they wanted to go.

That last one is the one worth being careful with. A projection is a claim about
the future, and there is only one way to make it honestly: from the pace the
family has actually kept. Until there is enough taught to measure that, this
module says it does not know — it does not fall back to assuming a week a week.
Document 12's rule, applied to arithmetic instead of to a model: a transformation
that cannot verify its result abstains, it does not continue.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

# Monday is 1 and Sunday is 7, which is `date.isoweekday()`. Stored as numbers
# rather than names so the interface can label them in whatever language it is
# showing, and so ordering them is not a lookup.
MONDAY, SUNDAY = 1, 7
EVERY_DAY = [1, 2, 3, 4, 5]

# Below this, a pace is an anecdote rather than a measurement. Two weeks taught
# is a fortnight of enthusiasm; it says nothing about March.
ENOUGH_TO_MEASURE = 3


@dataclass(frozen=True)
class Break:
    """A stretch of days nobody is teaching. Both ends included."""

    name: str
    starts_on: date
    ends_on: date

    def covers(self, day: date) -> bool:
        return self.starts_on <= day <= self.ends_on


def monday_of(day: date) -> date:
    return day - timedelta(days=day.isoweekday() - MONDAY)


def resting(day: date, breaks: list[Break]) -> str | None:
    """The name of the break this day falls in, if it falls in one."""
    for pause in breaks:
        if pause.covers(day):
            return pause.name
    return None


def week_off(monday: date, breaks: list[Break], days: list[int]) -> bool:
    """True when every day this subject is taught in that week is in a break.

    Not "the week overlaps a break": a family that teaches Monday and Wednesday
    loses nothing to a break that runs Thursday to Sunday, and skipping the whole
    week over it would push the whole plan a week later for no reason.
    """
    return all(
        resting(monday + timedelta(days=d - MONDAY), breaks) for d in days or EVERY_DAY
    )


def working_weeks(start: date, count: int, breaks: list[Break],
                  days: list[int] | None = None) -> list[date]:
    """The Mondays of the next `count` weeks this subject is actually worked.

    Weeks lost entirely to a break are skipped rather than consumed, which is the
    whole point of recording the breaks: a course does not spend three of its
    thirty weeks on Christmas.
    """
    out: list[date] = []
    monday = monday_of(start)
    # A course of 52 weeks with generous holidays still lands well inside this;
    # the cap only stops a malformed break list from spinning forever.
    for _ in range(count * 3 + 520):
        if len(out) == count:
            break
        if not week_off(monday, breaks, days or EVERY_DAY):
            out.append(monday)
        monday += timedelta(days=7)
    return out


def last_day_of(monday: date, breaks: list[Break], days: list[int] | None = None) -> date:
    """The last day of that week this subject is actually worked.

    The projection lands on a week, and a week is not a date anybody recognises.
    Handing back its Monday reads as a past date every time the answer is "this
    week"; handing back the Friday they finish on reads as what it is.
    """
    worked = [
        monday + timedelta(days=d - MONDAY)
        for d in sorted(days or EVERY_DAY)
        if not resting(monday + timedelta(days=d - MONDAY), breaks)
    ]
    # A week with every teaching day inside a break is never chosen as the
    # finishing week, but falling back to its Monday beats returning nothing.
    return worked[-1] if worked else monday


def on_today(days: list[int] | None, breaks: list[Break], today: date) -> bool:
    """Whether this subject is worked today.

    A subject with no days set is worked whenever the family opens it, so it is
    always on: saying "nothing today" to somebody who never told us their days
    would be inventing a rule they did not ask for.
    """
    if resting(today, breaks):
        return False
    return not days or today.isoweekday() in days


def next_day(days: list[int] | None, breaks: list[Break], after: date) -> date | None:
    """When this subject is next worked, `after` included."""
    for ahead in range(0, 366):
        day = after + timedelta(days=ahead)
        if on_today(days, breaks, day):
            return day
    return None


@dataclass(frozen=True)
class Pace:
    """How fast this subject is actually being taught, or that we cannot say."""

    weeks_taught: int
    calendar_weeks: int
    #: Curriculum weeks per calendar week. None when there is not enough to say.
    rate: float | None
    #: The last day worked in the week the remaining weeks would be finished
    #: in, at that rate. None likewise.
    finishing: date | None

    @property
    def known(self) -> bool:
        return self.rate is not None


def pace(taught_on: list[date], remaining: int, breaks: list[Break],
         days: list[int] | None = None, today: date | None = None) -> Pace:
    """The pace kept so far, and where it lands — or an honest shrug.

    `taught_on` is the day each session happened, which is the only record of
    what really occurred: the dates the guides were written say when a laptop was
    busy, not when a child was taught.

    Two things are deliberately not done here. It does not compare the pace to
    any target, because there is no target — the family chose thirty weeks, not a
    deadline. And it does not estimate from an empty record: three taught weeks
    is the floor, and under it `rate` is None and the interface says so rather
    than drawing a line through two points.
    """
    today = today or date.today()
    taught = sorted(taught_on)
    if len(taught) < ENOUGH_TO_MEASURE:
        return Pace(len(taught), 0, None, None)

    # From the first session to today, not to the last one: a subject untouched
    # since March is going slower than it was in March, and measuring only up to
    # the last session would hide exactly that.
    spanned = (monday_of(today) - monday_of(taught[0])).days // 7 + 1
    # Weeks the family was never going to teach do not count against them.
    off = sum(
        1 for monday in (monday_of(taught[0]) + timedelta(days=7 * i) for i in range(spanned))
        if week_off(monday, breaks, days or EVERY_DAY)
    )
    calendar_weeks = max(1, spanned - off)
    rate = len(taught) / calendar_weeks

    if not remaining:
        return Pace(len(taught), calendar_weeks, rate, None)
    # Ceiling: half a week of progress does not finish a week.
    needed = int(-(-remaining // rate)) if rate else 0
    weeks = working_weeks(today, needed, breaks, days)
    finishing = last_day_of(weeks[-1], breaks, days) if weeks else None
    return Pace(len(taught), calendar_weeks, rate, finishing)
