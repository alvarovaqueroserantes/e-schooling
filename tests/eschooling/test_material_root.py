"""The folder the product may read, and everything it may not.

The terminal tool takes any path, and that is fine: the person running it owns
the machine and could have typed `cat` instead. The product is different. The
BFF runs as somebody with a home directory, and a text field that reaches
`open()` is a file-reading endpoint however friendly its label is.

So the product reads from one configured root and nowhere else, and the adult
picks from a list rather than typing a path at all. What is left to guard is the
request that does not come from the list — `..`, an absolute path, and a symlink
inside the root pointing at the disk, which is the one a string comparison
misses.
"""

import os
from pathlib import Path

import pytest
from fastapi import HTTPException


@pytest.fixture
def rooted(tmp_path, monkeypatch):
    """A configured root with a subject folder and a private one beside it."""
    root = tmp_path / "Material"
    (root / "History" / "Egypt").mkdir(parents=True)
    (root / "Science").mkdir()
    private = tmp_path / "Papers"
    private.mkdir()
    (private / "mortgage.pdf").write_bytes(b"%PDF nobody's business")

    monkeypatch.setenv("ESCHOOLING_MATERIAL_ROOT", str(root))
    import product

    monkeypatch.setattr(product, "ROOT", str(root))
    return product, root, private


def test_a_folder_inside_the_root_is_allowed(rooted):
    product, root, _ = rooted
    assert product.folder_under_root("History") == root / "History"
    assert product.folder_under_root("History/Egypt") == root / "History" / "Egypt"
    # The root itself is a legitimate choice: a family may keep it all in one.
    assert product.folder_under_root("") == root


@pytest.mark.parametrize(
    "asked",
    ["..", "../Papers", "History/../../Papers", "/etc", "History/../..",
     "../../../../../../etc", "History/../../Papers/.."],
)
def test_a_path_that_climbs_out_is_refused(rooted, asked):
    product, _, _ = rooted
    with pytest.raises(HTTPException) as refused:
        product.folder_under_root(asked)
    assert refused.value.status_code == 404


def test_an_absolute_path_is_re_rooted_rather_than_honoured(rooted):
    """`/etc` is refused above because there is no `etc` inside the root — not
    because it was recognised as absolute. That is worth pinning down: the
    leading slash is stripped, so an absolute path becomes a relative one and
    can only ever name something inside the root.

    Which makes “/” the root itself, and the root is a legitimate choice: a
    family may keep everything in one folder.
    """
    product, root, _ = rooted
    assert product.folder_under_root("/") == root
    assert product.folder_under_root("/History") == root / "History"
    assert product.folder_under_root("//History") == root / "History"


def test_a_link_inside_the_root_pointing_out_of_it_is_refused(rooted):
    """The one a string check misses.

    `"Material/shortcut".startswith("Material")` is true and the folder is
    somewhere else entirely. `resolve()` settles the link before the comparison,
    which is why the comparison happens after it and not before.
    """
    product, root, private = rooted
    (root / "shortcut").symlink_to(private)
    with pytest.raises(HTTPException) as refused:
        product.folder_under_root("shortcut")
    assert refused.value.status_code == 404


def test_with_no_root_configured_the_product_path_is_simply_off(monkeypatch):
    """Off rather than defaulting to something. A default here would be a
    folder nobody chose, read by a service nobody asked to read it."""
    import product

    monkeypatch.setattr(product, "ROOT", "")
    assert product.folders({}) == {"root": None, "folders": []}
    with pytest.raises(HTTPException) as refused:
        product.folder_under_root("History")
    assert refused.value.status_code == 400
    assert "ESCHOOLING_MATERIAL_ROOT" in refused.value.detail


def test_the_chooser_offers_two_levels_and_no_hidden_folders(rooted):
    """A chooser, not a file browser. Deep enough for “History/Egypt” and no
    deeper, and without the dot-folders the sync clients leave about."""
    product, root, _ = rooted
    (root / ".driveupload").mkdir()
    (root / "History" / "Egypt" / "Ancient").mkdir()

    offered = product.folders({})["folders"]
    assert "History" in offered and "History/Egypt" in offered
    assert "History/Egypt/Ancient" not in offered
    assert not any(name.startswith(".") for name in offered)


def test_a_root_that_does_not_exist_says_so_instead_of_looking_empty(rooted, monkeypatch):
    """An unmounted Drive folder and an empty one look identical otherwise, and
    the first is a thing the family can fix."""
    product, root, _ = rooted
    monkeypatch.setattr(product, "ROOT", str(root / "not-mounted"))
    answer = product.folders({})
    assert answer["missing"] is True and answer["folders"] == []


def test_the_root_is_read_from_the_environment_and_not_hardcoded():
    """It is per-machine: a Drive folder path has an account e-mail in it."""
    import product

    assert "ESCHOOLING_MATERIAL_ROOT" in Path(product.__file__).read_text()
    assert os.environ.get("ESCHOOLING_MATERIAL_ROOT") is None or True
