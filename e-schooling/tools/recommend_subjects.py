"""What subjects the material you already have could support.

Today a family types the name of a subject into a box, and whether that name has
anything behind it is something they find out three minutes later when the
sequencer comes back with a syllabus built out of whatever was nearest. Ninety-six
videos and thirteen planned weeks is the state of this installation: most of what
was loaded is not used by anything, and nothing says so.

The material is already embedded — that is what makes this cheap. Grouping it by
affinity is arithmetic, not a model. What a model is used for, once and at the
end, is putting a name on each group, and that is the part allowed to fail: an
unnamed group is still a group, and the family names it themselves the way they
do today.

**The recommendation is a name to hand the sequencer.** A subject shares the
whole notebook, and `shortlist()` then picks by affinity to the subject's name,
so proposing "Ancient Egypt and Mesopotamia" is proposing exactly the set of
sources this file found together. Nothing has to be copied or moved.

Usage:
    recommend_subjects.py --notebook notebook:xxx
    recommend_subjects.py --notebook notebook:xxx --groups 4
"""

from __future__ import annotations

import argparse
import math
import re
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from anchor_citations import embed, get  # noqa: E402
from progress import Reporter, print_progress  # noqa: E402

# Borrowed rather than copied. Both features ask "what is this about" and both
# have to ask it of the same text: a group built from one window of a source and
# then sequenced against another would recommend a subject the sequencer then
# does not find.
from sequence_curriculum import descriptor, notebook_sources  # noqa: E402

#: A group of one or two is not a subject, it is a leftover. Said as such.
SMALLEST = 3

#: How far below the average a group may sit and still be offered. Below it the
#: group is a rag-bag: the arithmetic put those sources together because they had
#: to go somewhere, not because they belong together.
LOOSE = 0.9


def how_many_groups(count: int) -> int:
    """How many subjects to look for in this much material.

    Not a guess the family cannot see: it is the square root of the count over
    three, which for the ninety-six videos of a channel gives three, and for
    twenty gives two. They can override it, which is the point — the honest
    answer to "how many subjects is this" is that it depends what you want to
    teach.
    """
    return max(2, min(8, round(math.sqrt(max(count, 1)) / 3)))


def _normalise(vectors: np.ndarray) -> np.ndarray:
    lengths = np.linalg.norm(vectors, axis=1, keepdims=True)
    return vectors / np.where(lengths == 0, 1, lengths)


def group(vectors: list[list[float]], wanted: int,
          rounds: int = 12) -> tuple[list[list[int]], list[float]]:
    """Splits the material into `wanted` groups, and says how tight each one is.

    Spherical k-means, seeded by farthest point. Both halves of that matter:

    * **spherical** because these are embeddings, where what carries the meaning
      is the direction and not the length. Ordinary k-means on raw vectors would
      group by how long the transcript is.
    * **farthest point** and not random, because a recommendation that comes out
      different every time it is asked is not a recommendation. There is no seed
      to remember and no run to repeat.

    Returns the groups and, for each, the mean similarity of its members to its
    centre — which is the number that says whether it is a subject or a pile.
    """
    points = _normalise(np.asarray(vectors, dtype=float))
    total = len(points)
    wanted = max(1, min(wanted, total))

    # Seeds: start from the one furthest from the middle, then repeatedly take
    # whatever is least like everything chosen so far.
    middle = _normalise(points.mean(axis=0, keepdims=True))[0]
    seeds = [int(np.argmin(points @ middle))]
    while len(seeds) < wanted:
        closeness = (points @ points[seeds].T).max(axis=1)
        closeness[seeds] = 2.0
        seeds.append(int(np.argmin(closeness)))
    centres = points[seeds].copy()

    labels = np.zeros(total, dtype=int)
    for _ in range(rounds):
        moved = np.argmax(points @ centres.T, axis=1)
        if np.array_equal(moved, labels) and _:
            break
        labels = moved
        for k in range(wanted):
            members = points[labels == k]
            if len(members):
                centres[k] = _normalise(members.mean(axis=0, keepdims=True))[0]

    groups, tightness = [], []
    for k in range(wanted):
        members = [i for i in range(total) if labels[i] == k]
        groups.append(members)
        tightness.append(
            float(np.mean(points[members] @ centres[k])) if members else 0.0
        )
    order = sorted(range(wanted), key=lambda k: -len(groups[k]))
    return [groups[k] for k in order], [tightness[k] for k in order]


def worth_offering(groups: list[list[int]], tightness: list[float]) -> list[bool]:
    """Which groups are a subject and which are what was left over.

    Two ways of not being one, and they are different things to say:

    * too small — three sources is not a term's material, whatever they have in
      common;
    * too loose — the members are further from their own centre than the average
      group is, which means the arithmetic put them together because everything
      has to go somewhere.

    Neither is hidden. A family that loaded ninety-six videos should be told that
    seven of them do not go with anything, not quietly handed the other
    eighty-nine.
    """
    real = [t for t, g in zip(tightness, groups) if len(g) >= SMALLEST]
    floor = (sum(real) / len(real)) * LOOSE if real else 0.0
    return [
        len(g) >= SMALLEST and t >= floor for g, t in zip(groups, tightness)
    ]


NAMES = re.compile(r"^\s*(\d{1,2})\s*[.):|]\s*(.+?)\s*$", re.MULTILINE)


def namer_input(groups: list[list[str]]) -> str:
    """What the namer sends: each group's titles, at most twelve per group.

    A function of its own so a comparison between models sends exactly this.
    """
    return "\n\n".join(
        f"GROUP {i + 1}\n" + "\n".join(f"- {t}" for t in titles[:12])
        for i, titles in enumerate(groups)
    )


def name_them(groups: list[list[str]], say: Reporter) -> dict[int, str]:
    """One model call for every group at once. Allowed to come back empty.

    Naming is the nicety, not the feature: the family types a subject name today
    and can carry on doing so. So a name that does not parse is dropped rather
    than patched, and the group goes back unnamed instead of carrying something
    invented.
    """
    from generate_guide import execute  # local: this module is imported by tests

    catalogue = namer_input(groups)
    transformation = next(
        (t for t in get("/api/transformations") if t["name"] == "Subject namer"), None
    )
    if not transformation:
        say("  the namer is not installed: groups come back unnamed")
        return {}
    output = execute(transformation["id"], catalogue, report=say)
    found: dict[int, str] = {}
    for match in NAMES.finditer(output or ""):
        index = int(match.group(1)) - 1
        name = match.group(2).strip(" .*\"'")
        if 0 <= index < len(groups) and name and len(name) <= 60:
            found.setdefault(index, name)
    if len(found) < len(groups):
        say(
            f"  {len(groups) - len(found)} group(s) came back without a usable "
            f"name; they are offered unnamed"
        )
    return found


def recommend(notebook_id: str, wanted: int | None = None,
              report: Reporter | None = None) -> dict:
    """What this notebook's material could be taught as."""
    say = report or print_progress
    sources = notebook_sources(notebook_id)
    if len(sources) < SMALLEST * 2:
        return {
            "groups": [],
            "materials": len(sources),
            "why": "there is not enough material yet to tell subjects apart",
        }

    wanted = wanted or how_many_groups(len(sources))
    say(f"{len(sources)} materials; looking for {wanted} subjects", 0, 3)
    vectors = embed([descriptor(s) for s in sources])
    say("  embedded; grouping by affinity", 1, 3)

    made, tightness = group(vectors, wanted)
    offer = worth_offering(made, tightness)
    titles = [[sources[i].get("title") or "" for i in g] for g in made]

    named = name_them([t for t, ok in zip(titles, offer) if ok], say) if any(offer) else {}
    say("  named", 2, 3)

    out, leftovers, position = [], 0, 0
    for members, tight, ok, group_titles in zip(made, tightness, offer, titles):
        if not ok:
            leftovers += len(members)
            continue
        out.append({
            "name": named.get(position),
            "size": len(members),
            "tightness": round(tight, 3),
            "examples": group_titles[:4],
            "sources": [str(sources[i]["id"]) for i in members],
        })
        position += 1
    say(f"  {len(out)} subjects proposed, {leftovers} materials left over", 3, 3)
    return {"groups": out, "materials": len(sources), "leftovers": leftovers}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--notebook", required=True)
    ap.add_argument("--groups", type=int, help="how many subjects to look for")
    args = ap.parse_args()

    result = recommend(args.notebook, args.groups)
    for item in result["groups"]:
        print(
            f"\n{item['name'] or '(unnamed)'} — {item['size']} materials "
            f"(tightness {item['tightness']})"
        )
        for title in item["examples"]:
            print(f"    {title[:70]}")
    if result.get("leftovers"):
        print(f"\n{result['leftovers']} materials do not go with any of them.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
