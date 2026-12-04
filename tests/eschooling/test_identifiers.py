"""The guard against SurrealQL injection.

RecordIDs are not quoted, so escaping quotes protects against nothing: without
this, a `student_profile:x; DELETE student_profile;` arriving through the URL
would run in full. An audit of the code found it, not a production incident, and
that is exactly why it is worth writing down.
"""

import pytest
from migrate import record_id

VALID = [
    "student_profile:5oyumr8dbaq131mpln7v",
    "curriculum_unit:abc123",
    "note:x1",
    "_table:y2",
]

INVALID = [
    "student_profile:x; DELETE student_profile;",
    "student_profile:x OR true",
    "student_profile",
    ":orphan",
    "table:id with spaces",
    "table:id-with-hyphen",
    "",
    "DELETE curriculum_week",
    "table:id/../other",
]


@pytest.mark.parametrize("value", VALID)
def test_a_valid_identifier_passes(value):
    assert record_id(value) == value


@pytest.mark.parametrize("value", INVALID)
def test_what_is_not_an_identifier_is_rejected(value):
    with pytest.raises(ValueError):
        record_id(value)
