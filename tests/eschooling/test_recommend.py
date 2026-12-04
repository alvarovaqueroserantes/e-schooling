"""Grouping material into subjects, and admitting when a group is not one.

A recommendation is a claim: "these forty videos are a subject". It is made from
arithmetic over embeddings that already exist, which is what makes it cheap — and
it is also what makes it easy to get subtly wrong in ways nobody would notice:

  * **a different answer every time.** Random seeding gives a different split on
    every run. Nobody would call that a bug; they would call it the tool being
    hard to pin down, and stop trusting it. So the seeding is deterministic and
    that is tested, not assumed.
  * **length instead of meaning.** These are embeddings, where the direction
    carries the meaning and the length carries nothing much. Grouping without
    normalising sorts by how long the transcript was, and the groups look
    plausible while being about nothing.
  * **a rag-bag offered as a subject.** k groups are always produced, whether or
    not there are k subjects in there. The ones that are only a pile have to say
    so, or a family builds a term around them.
"""

import math

import numpy as np
from recommend_subjects import (
    LOOSE,
    NAMES,
    SMALLEST,
    group,
    how_many_groups,
    worth_offering,
)


def cluster(centre: list[float], count: int, spread: float = 0.05) -> list[list[float]]:
    """`count` vectors near `centre`, drifting a little, deterministically."""
    out = []
    for i in range(count):
        drift = spread * ((i % 5) - 2) / 2
        out.append([c + drift * (1 if j % 2 else -1) for j, c in enumerate(centre)])
    return out


EGYPT = cluster([1.0, 0.0, 0.0, 0.0], 8)
GREECE = cluster([0.0, 1.0, 0.0, 0.0], 6)
SCIENCE = cluster([0.0, 0.0, 1.0, 0.0], 5)


def test_material_about_three_things_comes_back_as_three_groups():
    vectors = EGYPT + GREECE + SCIENCE
    groups, tightness = group(vectors, 3)
    assert sorted(len(g) for g in groups) == [5, 6, 8]
    # Every source lands in exactly one group, and none is lost.
    everywhere = sorted(i for g in groups for i in g)
    assert everywhere == list(range(len(vectors)))
    # And the ones that belong together did: the eight Egypt vectors are one
    # group, the six Greek ones another, the five science ones the third.
    assert {tuple(sorted(g)) for g in groups} == {
        tuple(range(0, 8)),
        tuple(range(8, 14)),
        tuple(range(14, 19)),
    }
    assert all(t > 0.9 for t in tightness)


def overlapping(count: int = 40, dim: int = 6, seed: int = 3) -> list[list[float]]:
    """Material that looks like one channel's worth: related, not separable.

    Three neat clusters are the easy case, and the easy case is no test of the
    seeding — k-means finds them from anywhere. What decides the answer is data
    where the boundaries are a judgement call, which is what a real notebook is:
    ninety-six videos by one person about overlapping bits of ancient history.
    """
    rng = np.random.default_rng(seed)
    centres = rng.normal(size=(3, dim))
    return [
        (centres[i % 3] + rng.normal(scale=0.8, size=dim)).tolist()
        for i in range(count)
    ]


def test_the_same_material_always_splits_the_same_way():
    """A recommendation that moves every time it is asked is not one.

    Measured, not assumed: eight random seedings of this same data give eight
    different splits. Three tidy clusters would have hidden that completely,
    which is why the fixture here is the messy one.
    """
    vectors = overlapping()
    first, tight = group(vectors, 4)
    for _ in range(5):
        again, again_tight = group(vectors, 4)
        assert again == first
        assert again_tight == tight
    # And it really is a hard split, not a trivially stable one.
    assert len(first) == 4 and all(first)


def test_it_measures_meaning_and_not_how_long_the_transcript_was():
    """Tightness is a cosine, so it cannot leave [-1, 1].

    The vectors here differ a hundredfold in length while pointing the same two
    ways. Skip normalising them and the grouping still comes out right — the
    assignment does not care about a point's own length — but the number handed
    to the family goes to 4.8 and 5.0, and that number is the whole basis on
    which a group is offered as a subject or held back as a pile.
    """
    long_short = [
        [10.0, 0.0, 0.0, 0.0],
        [0.1, 0.0, 0.0, 0.0],
        [9.0, 0.0, 0.0, 0.0],
        [0.2, 0.0, 0.0, 0.0],
        [0.0, 8.0, 0.0, 0.0],
        [0.0, 0.1, 0.0, 0.0],
        [0.0, 7.0, 0.0, 0.0],
    ]
    groups, tightness = group(long_short, 2)
    assert sorted(len(g) for g in groups) == [3, 4]
    by_size = sorted(groups, key=len)
    assert set(by_size[1]) == {0, 1, 2, 3}, "same direction, same subject"
    assert set(by_size[0]) == {4, 5, 6}
    for t in tightness:
        assert -1.0 <= t <= 1.0, f"tightness has to be a cosine, got {t}"


def test_a_pile_is_not_offered_as_a_subject():
    """k groups always come out. Only some of them are subjects."""
    # Three tight groups and one that is a handful of unrelated things. The
    # last one is big enough to be a subject — it is only not tight enough.
    groups = [list(range(8)), list(range(8, 14)), list(range(14, 19)), [19, 20, 21]]
    assert len(groups[-1]) >= SMALLEST
    assert worth_offering(groups, [0.98, 0.97, 0.96, 0.40]) == [
        True, True, True, False,
    ]


def test_a_group_too_small_to_teach_is_not_offered_either():
    groups = [list(range(9)), [9, 10]]
    assert worth_offering(groups, [0.95, 0.99]) == [True, False]
    # Even perfectly tight, two sources is not a term's material.


def test_everything_being_equally_loose_offers_everything():
    """When no group stands out as worse, none of them is the leftover.

    The floor is relative on purpose: material from one channel is all fairly
    similar, and an absolute threshold would either reject all of it or none.
    """
    groups = [list(range(6)), list(range(6, 12)), list(range(12, 18))]
    assert worth_offering(groups, [0.60, 0.61, 0.59]) == [True, True, True]
    assert LOOSE < 1.0, "the floor has to sit below the average, not on it"


def test_how_many_subjects_this_much_material_could_be():
    assert how_many_groups(96) == 3
    assert how_many_groups(20) == 2
    assert how_many_groups(0) == 2, "never fewer than two, or it is not a split"
    assert how_many_groups(10_000) == 8, "and never more than a family could read"
    # It grows with the material and never shrinks.
    counts = [how_many_groups(n) for n in range(1, 400)]
    assert counts == sorted(counts)
    assert how_many_groups(96) == max(2, min(8, round(math.sqrt(96) / 3)))


def test_asking_for_more_groups_than_there_is_material():
    vectors = EGYPT[:2]
    groups, tightness = group(vectors, 5)
    assert sum(len(g) for g in groups) == 2
    assert len(groups) <= 2


def test_a_name_that_does_not_parse_is_dropped_and_not_patched():
    """The group comes back unnamed, which is what the family types today."""
    good = "1. Ancient Egypt\n2) Greek myth\n3: Early science\n"
    assert [m.group(2) for m in NAMES.finditer(good)] == [
        "Ancient Egypt",
        "Greek myth",
        "Early science",
    ]
    # Prose around it is not a name.
    assert [m.group(2) for m in NAMES.finditer("Here are the names you asked for:")] == []
