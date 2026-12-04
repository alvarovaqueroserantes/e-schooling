"""English guard: Spanish must not come back into paths already migrated to English.

The eSchooling fork is moving every artifact to English one lane at a time. The
lanes, the lexicon and the list of migrated paths live in `english_guard.toml`,
next to this file. Three promises are kept here:

  * every file under the eSchooling paths belongs to exactly one lane, so the
    migration cannot forget a file and two lanes cannot both claim one;
  * every pattern in the config still matches a file, so a rename cannot
    silently turn part of the guard into a no-op;
  * the paths under `[enabled]` contain no Spanish.

The detector is self-contained on purpose and imports nothing from the project.
It flags characters that only Spanish uses and a curated lexicon of Spanish
words that are not also English words or code tokens, matched as whole words in
prose and as components of identifiers (`snake_case`, `camelCase`), after
folding accents and case. Legacy markers the code must keep reading are listed
under `[allow] tokens`; a single line opts out with the inline pragma defined in
`PRAGMA` below.

Files are found by walking the filesystem rather than by asking git, because git
is not usable inside the development container where these tests run.
"""

from __future__ import annotations

import fnmatch
import os
import re
import tomllib
import unicodedata
from dataclasses import dataclass
from functools import cache
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
CONFIG = Path(__file__).with_name("english_guard.toml")
CONFIG_REL = CONFIG.relative_to(ROOT).as_posix()
PRAGMA = "english-guard: allow"
MAX_REPORTED = 50
GLOB_CHARACTERS = frozenset("*?")
WORD_RUN = re.compile(r"\w+")
SEPARATORS = re.compile(r"[\d_]+")


@cache
def config() -> dict:
    with CONFIG.open("rb") as handle:
        return tomllib.load(handle)


# ------------------------------------------------------------------- detector


@dataclass(frozen=True)
class Detector:
    characters: frozenset[str]
    words: frozenset[str]
    allowed: tuple[str, ...] = ()

    @classmethod
    def from_config(cls) -> Detector:
        return cls(
            characters=frozenset(config()["detector"]["characters"]),
            words=frozenset(config()["detector"]["words"]),
            allowed=tuple(config()["allow"]["tokens"]),
        )


def fold(word: str) -> str:
    """Lowercase and accent-free, so every spelling of a word looks the same."""
    decomposed = unicodedata.normalize("NFD", word)
    return "".join(c for c in decomposed if not unicodedata.combining(c)).lower()


def split_identifier(chunk: str) -> list[str]:
    """`fetchHTTPResponse` becomes `fetch`, `HTTP` and `Response`."""
    pieces: list[str] = []
    start = 0
    for i in range(1, len(chunk)):
        before, here = chunk[i - 1], chunk[i]
        after = chunk[i + 1] if i + 1 < len(chunk) else ""
        if (before.islower() and here.isupper()) or (
            before.isupper() and here.isupper() and after.islower()
        ):
            pieces.append(chunk[start:i])
            start = i
    pieces.append(chunk[start:])
    return pieces


def words_of(text: str) -> list[str]:
    """Every word of prose and every component of an identifier, folded."""
    found: list[str] = []
    for run in WORD_RUN.findall(text):
        for chunk in SEPARATORS.split(run):
            if chunk:
                found.extend(fold(piece) for piece in split_identifier(chunk))
    return found


def spanish_in(line: str, detector: Detector) -> tuple[str, ...]:
    """What makes a line Spanish: its Spanish characters, then its Spanish words."""
    if PRAGMA in line:
        return ()
    for token in detector.allowed:
        line = line.replace(token, " ")
    characters = sorted({c for c in line if c in detector.characters})
    words = sorted({w for w in words_of(line) if w in detector.words})
    return tuple(characters + words)


# ---------------------------------------------------------------------- files


@cache
def compiled(pattern: str) -> re.Pattern[str]:
    """A repo-relative POSIX glob: `*` and `?` stay in one segment, `**` crosses them."""
    parts: list[str] = []
    i = 0
    while i < len(pattern):
        if pattern.startswith("**/", i):
            parts.append("(?:.*/)?")
            i += 3
        elif pattern.startswith("**", i):
            parts.append(".*")
            i += 2
        elif pattern[i] == "*":
            parts.append("[^/]*")
            i += 1
        elif pattern[i] == "?":
            parts.append("[^/]")
            i += 1
        else:
            parts.append(re.escape(pattern[i]))
            i += 1
    return re.compile("".join(parts))


def matches(pattern: str, path: str) -> bool:
    return compiled(pattern).fullmatch(path) is not None


def lanes() -> dict[str, list[str]]:
    return {name: lane["paths"] for name, lane in config()["lanes"].items()}


def is_binary(path: Path) -> bool:
    if path.suffix.lower() in config()["coverage"]["binary_suffixes"]:
        return True
    with path.open("rb") as handle:
        return b"\0" in handle.read(4096)


@cache
def universe(root: Path = ROOT) -> tuple[str, ...]:
    """Every text file the guard knows about: repo-relative, POSIX-style, sorted."""
    coverage = config()["coverage"]
    found: set[str] = set()
    for top in coverage["roots"]:
        for directory, subdirectories, names in os.walk(root / top):
            subdirectories[:] = sorted(
                d for d in subdirectories if d not in coverage["skip_dirs"]
            )
            for name in names:
                path = Path(directory) / name
                if any(fnmatch.fnmatchcase(name, p) for p in coverage["skip_files"]):
                    continue
                if is_binary(path):
                    continue
                found.add(path.relative_to(root).as_posix())
    # Outside the walked roots, a file counts when a lane names it literally.
    for patterns in lanes().values():
        for pattern in patterns:
            literal = not GLOB_CHARACTERS & set(pattern)
            if literal and (root / pattern).is_file():
                found.add(pattern)
    return tuple(sorted(found))


def hits_in(rel: str, detector: Detector) -> list[tuple[int, str, tuple[str, ...]]]:
    """The Spanish lines of one file, as (line number, line, reasons)."""
    if rel == CONFIG_REL:
        # The lexicon is a list of Spanish words by definition.
        return []
    try:
        text = (ROOT / rel).read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return [(0, "the file is not valid UTF-8", ("encoding",))]
    found: list[tuple[int, str, tuple[str, ...]]] = []
    for number, line in enumerate(text.splitlines(), start=1):
        reasons = spanish_in(line, detector)
        if reasons:
            found.append((number, line, reasons))
    return found


def snippet(line: str, width: int = 120) -> str:
    text = " ".join(line.split())
    return text if len(text) <= width else text[: width - 3] + "..."


# ---------------------------------------------------------------- the guard


def test_every_file_belongs_to_exactly_one_lane():
    unowned: list[str] = []
    shared: list[str] = []
    for rel in universe():
        owners = [
            name
            for name, patterns in lanes().items()
            if any(matches(p, rel) for p in patterns)
        ]
        if not owners:
            unowned.append(f"  {rel}")
        elif len(owners) > 1:
            shared.append(f"  {rel}  ->  {', '.join(owners)}")

    problems: list[str] = []
    if unowned:
        problems.append(
            "No lane owns these files. Add each one to exactly one lane in "
            "tests/eschooling/english_guard.toml:\n" + "\n".join(unowned)
        )
    if shared:
        problems.append(
            "More than one lane owns these files. Keep each one in a single "
            "lane:\n" + "\n".join(shared)
        )
    if problems:
        pytest.fail("\n\n".join(problems), pytrace=False)


def test_every_configured_pattern_still_matches_a_file():
    files = universe()
    listed = [
        (f"lanes.{name}", pattern)
        for name, patterns in lanes().items()
        for pattern in patterns
    ]
    listed += [("enabled", pattern) for pattern in config()["enabled"]["paths"]]
    stale = [
        f"  [{section}] {pattern}"
        for section, pattern in listed
        if not any(matches(pattern, rel) for rel in files)
    ]
    if stale:
        pytest.fail(
            "These patterns match no file; a path was renamed or deleted without "
            "updating tests/eschooling/english_guard.toml:\n" + "\n".join(stale),
            pytrace=False,
        )


def test_enabled_paths_contain_no_spanish():
    detector = Detector.from_config()
    enabled = config()["enabled"]["paths"]
    report: list[str] = []
    total = 0
    for rel in universe():
        if not any(matches(p, rel) for p in enabled):
            continue
        for number, line, reasons in hits_in(rel, detector):
            total += 1
            if len(report) < MAX_REPORTED:
                report.append(
                    f"{rel}:{number}: {snippet(line)}  [{', '.join(reasons)}]"
                )
    if total > len(report):
        report.append(f"... and {total - len(report)} more")
    if report:
        pytest.fail(
            "Spanish text found in paths already migrated to English. Translate "
            "it. A legacy value the code must keep reading goes under [allow] "
            f"tokens; a single line can end with `{PRAGMA}`.\n" + "\n".join(report),
            pytrace=False,
        )


# ------------------------------------------------------ the detector itself


@pytest.fixture(scope="module")
def detector() -> Detector:
    return Detector.from_config()


# Spanish-only characters built from their code points, so this file stays ASCII
# and does not trip its own guard.
N_TILDE = chr(0xF1)
E_ACUTE = chr(0xE9)
INVERTED_QUESTION_MARK = chr(0xBF)

SAMPLE = Detector(
    characters=frozenset(N_TILDE),
    words=frozenset({"fichero", "respaldo"}),  # english-guard: allow
    allowed=("SIN RESPALDO",),  # english-guard: allow
)


def test_prose_and_identifiers_are_split_into_words():
    assert words_of("Save the file.") == ["save", "the", "file"]
    assert words_of("load_user_profile2") == ["load", "user", "profile"]
    assert words_of("fetchHTTPResponse") == ["fetch", "http", "response"]
    assert words_of("MAX_RETRY_COUNT") == ["max", "retry", "count"]
    assert words_of("dev-stack.sh") == ["dev", "stack", "sh"]


def test_accents_and_case_are_folded_before_lookup():
    assert words_of(f"Caf{E_ACUTE} CAFE cafe") == ["cafe", "cafe", "cafe"]


@pytest.mark.parametrize(
    "line",
    [
        "# Guardar el fichero antes de salir",  # english-guard: allow
        "def guardar_fichero(path):",  # english-guard: allow
        "const leerCuenta = () => null",  # english-guard: allow
        "class ProveedorAlojado:",  # english-guard: allow
        "SESION_TTL = 3600",  # english-guard: allow
        f"the child is called Ni{N_TILDE}o",
        f"{INVERTED_QUESTION_MARK}Ready?",
    ],
)
def test_spanish_is_flagged(line, detector):
    assert spanish_in(line, detector)


@pytest.mark.parametrize(
    "line",
    [
        "No real plan: a final, general, local and total error.",
        "The normal base video idea, on the radio, for an animal hospital.",
        "de la el con sin y o e",
        "A unique technique, an opaque queue, parameters for paragraphs.",
        "del cache[key]  # a Python statement",
        "Solo mode, version ver 2, the TODO list and todos.",
        "const parameterList = fetchHTTPResponse(userAccount)",
    ],
)
def test_english_is_not_flagged(line, detector):
    assert spanish_in(line, detector) == ()


def test_spanish_characters_are_flagged_even_inside_an_english_word():
    assert spanish_in(f"a pi{N_TILDE}ata", SAMPLE) == (N_TILDE,)


def test_allowed_tokens_and_the_pragma_exempt_what_must_stay():
    assert spanish_in("RESPALDO", SAMPLE) == ("respaldo",)  # english-guard: allow
    assert spanish_in(r"\[SIN RESPALDO[^\]]*\]", SAMPLE) == ()  # english-guard: allow
    assert spanish_in("fichero", SAMPLE) == ("fichero",)  # english-guard: allow
    assert spanish_in(f"fichero  # {PRAGMA}", SAMPLE) == ()  # english-guard: allow


# Words that look Spanish but are also English words or code tokens. Flagging
# them would make the guard cry wolf in perfectly English files.
AMBIGUOUS = {
    "a", "al", "algo", "animal", "base", "con", "de", "debate", "decision",
    "del", "dice", "e", "el", "era", "error", "es", "final", "general", "has",
    "he", "hospital", "idea", "la", "lo", "local", "material", "me", "no",
    "normal", "o", "once", "os", "plan", "radio", "real", "sale", "se", "si",
    "sin", "solo", "son", "todo", "todos", "total", "un", "van", "ver",
    "video", "y", "ya",
}  # fmt: skip


def test_the_lexicon_leaves_out_words_english_also_uses(detector):
    assert sorted(AMBIGUOUS & detector.words) == []


def test_the_lexicon_is_folded_and_has_no_duplicates():
    words = config()["detector"]["words"]
    assert len(words) == len(set(words))
    assert [w for w in words if w != fold(w) or not w.isalpha()] == []
    assert len(words) >= 150


def test_the_lexicon_file_is_exempt_from_its_own_guard(detector):
    lines = CONFIG.read_text(encoding="utf-8").splitlines()
    assert any(spanish_in(line, detector) for line in lines)
    assert hits_in(CONFIG_REL, detector) == []


def test_globs_keep_a_single_star_inside_one_directory():
    assert matches("e-schooling/*.md", "e-schooling/README.md")
    assert not matches("e-schooling/*.md", "e-schooling/prompts/debate.md")
    assert matches("plataforma/**", "plataforma/src/i18n/en.ts")
    assert matches("**/conftest.py", "conftest.py")
    assert matches("**/conftest.py", "tests/eschooling/conftest.py")


def test_the_walk_skips_dependencies_caches_and_binaries(tmp_path):
    for rel, content in {
        "plataforma/src/page.tsx": b"export {}",
        "plataforma/node_modules/react/index.js": b"module.exports = {}",
        "plataforma/.next/server/app.js": b"built",
        "plataforma/next-env.d.ts": b"/// <reference types='next' />",
        "plataforma/package-lock.json": b"{}",
        "e-schooling/tools/__pycache__/models.cpython-312.pyc": b"\0\0",
        "e-schooling/deliverables/overview.png": b"\x89PNG",
        "e-schooling/deliverables/blob.bin": b"text\0more",
        "e-schooling/.env": b"SECRET=1",
    }.items():
        path = tmp_path / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)

    assert universe(tmp_path) == ("plataforma/src/page.tsx",)
