"""The calendar, tested for what it refuses to say.

Arithmetic over dates is easy to get right and easy to test, so most of these are
not really about the arithmetic. They are about the two promises the module
makes, both of which are easy to break by accident while making it "more useful":

  * **nothing is ever late.** The moment a projection starts being compared to a
    plan drawn in September, the screen has a wall of red on it and the family
    stops opening the tool. That is the documented reason families abandon
    planners, and it is one helpful-looking commit away.
  * **a pace nobody can measure is not estimated.** Two sessions is a fortnight
    of enthusiasm. Drawing a finish date through it produces a number that looks
    like a measurement and is a guess, in the one screen a family might have to
    show an evaluator.
"""

from datetime import date

import pytest
from schedule import (
    ENOUGH_TO_MEASURE,
    Break,
    last_day_of,
    monday_of,
    next_day,
    on_today,
    pace,
    resting,
    week_off,
    working_weeks,
)

CHRISTMAS = Break("Christmas", date(2026, 12, 21), date(2027, 1, 4))
HALF_TERM = Break("Half term", date(2026, 10, 26), date(2026, 10, 30))
MON_WED_FRI = [1, 3, 5]


def test_a_day_inside_a_break_is_named_not_just_flagged():
    """The interface says “Christmas”, not “unavailable”."""
    assert resting(date(2026, 12, 25), [CHRISTMAS, HALF_TERM]) == "Christmas"
    assert resting(date(2026, 10, 28), [CHRISTMAS, HALF_TERM]) == "Half term"
    assert resting(date(2026, 11, 3), [CHRISTMAS, HALF_TERM]) is None
    # Both ends of a break are inside it.
    assert resting(CHRISTMAS.starts_on, [CHRISTMAS]) == "Christmas"
    assert resting(CHRISTMAS.ends_on, [CHRISTMAS]) == "Christmas"


def test_a_break_only_costs_a_week_if_it_takes_every_teaching_day():
    """A Thursday-to-Sunday break costs a Monday/Wednesday family nothing.

    Skipping the week anyway would push a thirty-week course a week later for a
    break it never ran into.
    """
    thu_to_sun = Break("Long weekend", date(2026, 11, 5), date(2026, 11, 8))
    monday = date(2026, 11, 2)
    assert week_off(monday, [thu_to_sun], MON_WED_FRI) is False
    # And a break that does take all three does cost the week.
    whole = Break("Ill", date(2026, 11, 2), date(2026, 11, 8))
    assert week_off(monday, [whole], MON_WED_FRI) is True


def test_a_week_lost_to_a_break_is_skipped_and_not_spent():
    """Thirty weeks of course do not spend three of them on Christmas."""
    weeks = working_weeks(date(2026, 12, 14), 3, [CHRISTMAS])
    assert weeks[0] == date(2026, 12, 14)
    # The weeks of 21 and 28 December are gone entirely; the next two are the
    # first ones back.
    assert weeks[1] == date(2027, 1, 4)
    assert weeks[2] == date(2027, 1, 11)


def test_it_asks_for_as_many_weeks_as_it_was_asked_for():
    assert len(working_weeks(date(2026, 9, 7), 30, [CHRISTMAS, HALF_TERM])) == 30
    assert working_weeks(date(2026, 9, 7), 0, []) == []


def test_a_subject_is_only_on_the_days_it_is_taught():
    # Monday, Wednesday, Friday of a normal week.
    assert on_today(MON_WED_FRI, [], date(2026, 11, 2)) is True
    assert on_today(MON_WED_FRI, [], date(2026, 11, 3)) is False
    assert on_today(MON_WED_FRI, [], date(2026, 11, 4)) is True
    # And never during a break, whatever the day.
    assert on_today(MON_WED_FRI, [CHRISTMAS], date(2026, 12, 21)) is False


def test_a_subject_with_no_days_set_is_always_on():
    """Saying “nothing today” to somebody who never told us their days would be
    inventing a rule they did not ask for."""
    assert on_today(None, [], date(2026, 11, 3)) is True
    assert on_today([], [], date(2026, 11, 7)) is True
    # A break still applies: that one they did tell us.
    assert on_today(None, [CHRISTMAS], date(2026, 12, 25)) is False


def test_when_it_is_next_on():
    # From a Tuesday, a Monday/Wednesday/Friday subject is next on Wednesday.
    assert next_day(MON_WED_FRI, [], date(2026, 11, 3)) == date(2026, 11, 4)
    # Today counts if it is on today.
    assert next_day(MON_WED_FRI, [], date(2026, 11, 4)) == date(2026, 11, 4)
    # And it comes out the other side of Christmas rather than giving up.
    # The break runs to Monday 4 January inclusive, Tuesday is not one of this
    # subject's days, so the next time it is worked is Wednesday the 6th.
    assert next_day(MON_WED_FRI, [CHRISTMAS], date(2026, 12, 22)) == date(2027, 1, 6)


# --------------------------------------------------------------------- pace


def mondays(count: int, frm: date = date(2026, 9, 7)) -> list[date]:
    return [date.fromordinal(frm.toordinal() + 7 * i) for i in range(count)]


def test_a_pace_nobody_can_measure_is_not_estimated():
    """Under three taught weeks there is no rate and no finish date.

    Not zero, not a default of one-a-week: None, so the interface has to say it
    does not know yet instead of drawing a line through two points.
    """
    for taught in range(ENOUGH_TO_MEASURE):
        p = pace(mondays(taught), remaining=27, breaks=[], today=date(2026, 9, 28))
        assert p.rate is None
        assert p.finishing is None
        assert p.known is False
        assert p.weeks_taught == taught


def test_a_family_keeping_up_finishes_when_you_would_expect():
    """Four weeks taught in four calendar weeks: a week a week."""
    p = pace(mondays(4), remaining=6, breaks=[], today=date(2026, 9, 28))
    assert p.rate == 1.0
    # Six weeks left at a week a week, starting the week of 28 September: the
    # sixth is the week of 2 November, and the answer is the Friday they finish
    # on rather than that week's Monday. "The week of" is not a date a family
    # recognises, and half the time its Monday has already gone past.
    assert p.finishing == date(2026, 11, 6)
    assert p.finishing.isoweekday() == 5


def test_a_family_going_slower_gets_a_later_date_and_no_scolding():
    """Three weeks in six is half a week a week, and that is a fact, not a fault.

    The whole design rests on this: the projection moves, the plan does not go
    red, and nothing anywhere calls the family behind.
    """
    taught = [date(2026, 9, 7), date(2026, 9, 21), date(2026, 10, 5)]
    p = pace(taught, remaining=6, breaks=[], today=date(2026, 10, 12))
    assert p.rate == pytest.approx(0.5)
    assert p.calendar_weeks == 6
    # Six weeks left at half a week a week is twelve calendar weeks: the week
    # of 28 December, finishing on the Friday.
    assert p.finishing == date(2027, 1, 1)
    assert p.finishing > date(2026, 11, 23), "going slower has to land later"


def test_the_measure_runs_to_today_and_not_to_the_last_session():
    """A subject untouched since March is going slower than it was in March.

    Measuring only up to the last session would report the pace of the good
    stretch forever and hide the stop completely.
    """
    taught = mondays(4)  # four weeks in a row, then nothing
    busy = pace(taught, remaining=6, breaks=[], today=date(2026, 9, 28))
    stopped = pace(taught, remaining=6, breaks=[], today=date(2026, 12, 7))
    assert stopped.rate is not None and busy.rate is not None
    assert stopped.rate < busy.rate
    assert stopped.finishing > busy.finishing


def test_weeks_the_family_was_never_teaching_do_not_count_against_them():
    """Christmas is not a slow patch."""
    taught = [date(2026, 12, 7), date(2026, 12, 14), date(2027, 1, 4)]
    without = pace(taught, remaining=4, breaks=[], today=date(2027, 1, 4))
    withit = pace(taught, remaining=4, breaks=[CHRISTMAS], today=date(2027, 1, 4))
    assert withit.calendar_weeks < without.calendar_weeks
    assert withit.rate > without.rate


def test_a_finished_course_is_not_given_a_finish_date():
    p = pace(mondays(30), remaining=0, breaks=[], today=date(2027, 4, 5))
    assert p.known is True
    assert p.finishing is None


def test_the_projection_steps_over_the_breaks_it_lands_in():
    p = pace(mondays(4), remaining=4, breaks=[CHRISTMAS], today=date(2026, 12, 7))
    assert p.finishing is not None
    assert resting(p.finishing, [CHRISTMAS]) is None


def test_the_finish_lands_on_a_day_the_family_actually_works():
    """Monday/Wednesday/Friday finishes on a Friday; a break moves it earlier."""
    monday = date(2026, 11, 2)
    assert last_day_of(monday, [], MON_WED_FRI) == date(2026, 11, 6)
    # With that Friday inside a break, the last day worked is the Wednesday.
    friday_off = Break("Wedding", date(2026, 11, 6), date(2026, 11, 8))
    assert last_day_of(monday, [friday_off], MON_WED_FRI) == date(2026, 11, 4)
    # No days set means the usual Monday-to-Friday.
    assert last_day_of(monday, [], None) == date(2026, 11, 6)


def test_a_projection_never_lands_on_a_day_off():
    for today in (date(2026, 12, 7), date(2026, 12, 14), date(2026, 12, 21)):
        p = pace(mondays(4), remaining=3, breaks=[CHRISTMAS], today=today)
        assert p.finishing is not None
        assert resting(p.finishing, [CHRISTMAS]) is None


def test_monday_of():
    for day in range(2, 9):  # a whole week of November 2026
        assert monday_of(date(2026, 11, day)) == date(2026, 11, 2)
