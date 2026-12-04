"""Looking at the watched folders, and mostly doing nothing.

[ADR 025](../../e-schooling/decisions/025-the-folder-the-family-already-has.md)
argued against a watcher, and the argument was good: a daemon that ingests
without being asked is what transcribes an audiobook library at three in the
morning. What changed is not the argument, it is that each half of it now has an
answer — the folder is chosen per subject, the cloud-only files are still left
alone, and everything queues behind everything else.

What is left is the failure a watcher has that a button does not: **noise**. A
scan queued every quarter of an hour would fill the family's task list with
“Done. already there: 12”, and the one time something did arrive it would be the
thirteenth identical line. So the tests here are mostly about the passes where
nothing happens, because those are almost all of them.
"""

import product
import pytest
import watch


@pytest.fixture
def stack(monkeypatch, tmp_path):
    """One watched subject, its folder, and a record of what was queued."""
    root = tmp_path / "Material"
    (root / "History").mkdir(parents=True)
    monkeypatch.setattr(product, "ROOT", str(root))

    state = {
        "units": [{
            "id": "curriculum_unit:a",
            "subject": "Ancient History",
            "notebook": "notebook:n",
            "folder": "History",
            "account": "family_account:f",
        }],
        "busy": False,
        "new": [],
        "queued": [],
        "scanned": [],
        "said": [],
    }
    monkeypatch.setattr(watch, "watched", lambda: state["units"])
    monkeypatch.setattr(watch, "busy", lambda unit_id: state["busy"])
    monkeypatch.setattr(
        watch.ingest_folder, "what_is_new", lambda folder, notebook: state["new"]
    )
    monkeypatch.setattr(
        watch, "sql", lambda query: state["scanned"].append(query) or []
    )
    monkeypatch.setattr(
        watch.tasks, "create",
        lambda kind, account, heading, target=None: state["queued"].append(
            {"kind": kind, "account": account, "heading": heading, "target": target}
        ) or "eschooling_task:t",
    )
    monkeypatch.setattr(watch.tasks, "launch", lambda task, job: None)
    monkeypatch.setattr(watch, "_complained", set())
    return state


def test_a_pass_with_nothing_new_makes_no_task_at_all(stack):
    """Almost every pass. A task per quarter of an hour saying “already there”
    would make the list useless for the one time it mattered."""
    stack["new"] = []
    assert watch.look_once(say=stack["said"].append) == 0
    assert stack["queued"] == []
    assert stack["said"] == []


def test_a_pass_that_finds_something_queues_exactly_one_task(stack):
    stack["new"] = [{"path": "/x/a.pdf", "filename": "a.pdf", "digest": "d1"}]
    assert watch.look_once(say=stack["said"].append) == 1
    assert len(stack["queued"]) == 1
    queued = stack["queued"][0]
    assert queued["target"] == "curriculum_unit:a"
    assert "1 new" in queued["heading"] and "History" in queued["heading"]


def test_the_task_belongs_to_the_family_whose_folder_it_is(stack):
    """A task created without an account is invisible to the people it was made
    for: the family's list is filtered by exactly that."""
    stack["new"] = [{"path": "/x/a.pdf", "filename": "a.pdf", "digest": "d1"}]
    watch.look_once(say=stack["said"].append)
    assert stack["queued"][0]["account"] == {"id": "family_account:f"}


def test_it_does_not_queue_behind_work_that_is_already_running(stack):
    """A folder whose first scan is a three-hour audiobook would otherwise have
    a second scan queued fifteen minutes later, and a third after that, every
    one of them about to find the same file."""
    stack["busy"] = True
    stack["new"] = [{"path": "/x/a.pdf", "filename": "a.pdf", "digest": "d1"}]
    assert watch.look_once(say=stack["said"].append) == 0
    assert stack["queued"] == []


def test_when_it_looked_is_written_down_even_when_it_found_nothing(stack):
    """“Nothing came in” and “nobody looked” are different, and only one of them
    is a reason for the adult to go and check the folder themselves."""
    stack["new"] = []
    watch.look_once(say=stack["said"].append)
    assert any("folder_scanned" in q for q in stack["scanned"])


def test_a_folder_that_is_not_there_is_complained_about_once(stack):
    """Usually a Drive that has not mounted, and it will not have mounted in
    fifteen minutes either. Four times an hour forever is not a warning, it is
    a log nobody reads."""
    stack["units"][0]["folder"] = "Missing"
    for _ in range(4):
        watch.look_once(say=stack["said"].append)
    assert len(stack["said"]) == 1
    assert "not there" in stack["said"][0]

    # And when it comes back, it is not still complaining.
    stack["units"][0]["folder"] = "History"
    stack["new"] = []
    watch.look_once(say=stack["said"].append)
    assert len(stack["said"]) == 1


def test_one_bad_folder_does_not_stop_the_others(stack):
    stack["units"].append({
        "id": "curriculum_unit:b", "subject": "Science",
        "notebook": "notebook:m", "folder": "History",
        "account": "family_account:f",
    })
    stack["units"][0]["folder"] = "../escaping"
    stack["new"] = [{"path": "/x/a.pdf", "filename": "a.pdf", "digest": "d1"}]
    assert watch.look_once(say=stack["said"].append) == 1
    assert stack["queued"][0]["target"] == "curriculum_unit:b"


# ------------------------------------------------------- turning it on and off


def test_with_no_interval_it_never_starts(monkeypatch):
    monkeypatch.setattr(watch, "MINUTES", 0)
    monkeypatch.setattr(watch, "_thread", None)
    assert watch.start(say=lambda m: None) is False


def test_with_no_root_it_never_starts(monkeypatch):
    """No root means no folders. A household that has not configured one has
    not asked for a background thread."""
    monkeypatch.setattr(watch, "MINUTES", 15)
    monkeypatch.setattr(watch, "_thread", None)
    monkeypatch.setattr(product, "ROOT", "")
    assert watch.start(say=lambda m: None) is False


def test_starting_twice_leaves_one_thread(monkeypatch, tmp_path):
    monkeypatch.setattr(watch, "MINUTES", 15)
    monkeypatch.setattr(watch, "_thread", None)
    monkeypatch.setattr(product, "ROOT", str(tmp_path))
    try:
        assert watch.start(say=lambda m: None) is True
        assert watch.start(say=lambda m: None) is False
    finally:
        watch.stop()
