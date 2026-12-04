"""A cheap net for the habits the Spanish-to-English migration left behind.

The English guard stops Spanish words. It cannot tell that "the material of"
or "in the house" is a word-for-word translation. This test catches the
recurring ones in what a parent or child reads: the UI strings, the child's
page and the prompts. It is not a style checker; add a phrase here only after
it has actually slipped through once.
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

USER_FACING = [
    ROOT / "plataforma" / "src" / "i18n" / "en.ts",
    *sorted((ROOT / "e-schooling" / "prompts").glob("*.md")),
]

# Spanish quotation marks and inverted question and exclamation marks.
PUNCTUATION = re.compile("[\u00ab\u00bb\u00bf\u00a1]")

# Calques and false friends seen in this product. Each is wrong in any context
# a parent or child would read.
CALQUES = [
    r"\bgets? lost with the abstract\b",
    r"\bthe material of\b",
    r"\bactually[- ]currently\b",
    r"\bassist (?:to|at) (?:the|a) (?:class|lesson)\b",
    r"\bin your house\b",
    r"\bmind your (?:grammar and )?agreement\b",
    r"\ba (?:student|child) of \d+\b",
    r"\bhand(?:ing)? it in\b",
    r"\bworked today\b",
]


def _text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_no_spanish_punctuation_in_user_facing_text():
    offenders = [
        f"{path.relative_to(ROOT)}: {match.group(0)!r}"
        for path in USER_FACING
        for match in PUNCTUATION.finditer(_text(path))
    ]
    assert not offenders, offenders


def test_no_known_calques_in_user_facing_text():
    offenders = [
        f"{path.relative_to(ROOT)}: {match.group(0)!r}"
        for path in USER_FACING
        for pattern in CALQUES
        for match in re.finditer(pattern, _text(path), re.IGNORECASE)
    ]
    assert not offenders, offenders
