"""A child's link plays that child's recordings, and nobody else's.

The audio route used to check only that the note belonged to an approved week of
*some* child with a live link. Its `token` parameter was accepted and never
read, so any child's link, or no link at all, played every family's recordings
to whoever had the note ids. Now the token has to be a live link, and the note
has to be that child's.
"""

import re

import app
import pytest
from fastapi.testclient import TestClient

ANA = "a" * 32
BEN = "b" * 32


@pytest.fixture
def two_children(monkeypatch, tmp_path):
    """Two children in two families, each with one story read aloud."""
    tokens = {ANA: "student_profile:ana", BEN: "student_profile:ben"}
    owners = {"note:ana_story": "student_profile:ana", "note:ben_story": "student_profile:ben"}

    def run(query: str) -> list:
        if query.startswith("SELECT * FROM student_profile WHERE access_token"):
            student = tokens.get(query.split('"')[1])
            return [{"id": student, "name": "a child"}] if student else []
        if query.startswith("SELECT id FROM curriculum_week"):
            note = re.search(r"story_note = (\S+) ", query).group(1)
            if "approved = true" not in query or note not in owners:
                return []
            scoped = re.search(r"unit\.student_profile = (\S+) ", query)
            if scoped:
                return [{"id": "curriculum_week:w"}] if owners[note] == scoped.group(1) else []
            # The old question, "does any child have a live link?", which every
            # approved note in this fixture answers yes to.
            return [{"id": "curriculum_week:w"}]
        raise AssertionError(f"unexpected query: {query}")

    monkeypatch.setattr(app, "run", run)
    monkeypatch.setattr(app, "AUDIO", tmp_path)
    (tmp_path / "ana.mp3").write_bytes(b"ID3 ana's story")
    (tmp_path / "ben.mp3").write_bytes(b"ID3 ben's story")
    monkeypatch.setattr(
        app.product,
        "spoken",
        lambda note_id: {"seconds": 90, "voice": "v", "path": note_id.split(":")[1].split("_")[0] + ".mp3"},
    )
    return TestClient(app.app)


def test_a_child_hears_their_own_story(two_children):
    answer = two_children.get(f"/learn/audio/note:ana_story?token={ANA}")
    assert answer.status_code == 200
    assert answer.content == b"ID3 ana's story"


def test_a_childs_link_does_not_play_another_childs_story(two_children):
    answer = two_children.get(f"/learn/audio/note:ben_story?token={ANA}")
    assert answer.status_code == 404
    assert answer.json() == {"detail": "not found"}


@pytest.mark.parametrize("query", ["", "?token=", f"?token={'c' * 32}", "?token=short"])
def test_no_live_link_plays_nothing(two_children, query):
    """Missing, made up or malformed: the same 404 as a note that is not theirs."""
    answer = two_children.get(f"/learn/audio/note:ana_story{query}")
    assert answer.status_code == 404
    assert answer.json() == {"detail": "not found"}


def test_the_player_on_the_week_page_carries_the_childs_token(two_children):
    player = app._listen(ANA, "note:ana_story", app.CHILD_COPY)
    assert f"src='/learn/audio/note:ana_story?token={ANA}'" in player
    # And the address it builds is one the route accepts.
    source = re.search(r"src='([^']+)'", player).group(1)
    assert two_children.get(source).status_code == 200
