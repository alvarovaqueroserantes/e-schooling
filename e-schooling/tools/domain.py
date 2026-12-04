"""Manages eSchooling's domain models: adults, students and units.

Until the family panel exists (phase 5), this is the only way to create and
inspect profiles. It talks to SurrealDB directly because these are our own
tables: the Open Notebook API does not know them and has no reason to.

Usage:
    domain.py adult add --name "Alvaro"
    domain.py student add --adult guardian:xxx --name "Marta" --age 9 \\
        --description "Reads fluently but gets lost with the abstract"
    domain.py unit add --notebook notebook:xxx --student student_profile:xxx \\
        --subject "Ancient history" --weeks 8
    domain.py list
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from migrate import SurrealError, rows  # noqa: E402


def escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"')


def run(query: str) -> list:
    try:
        return rows(query)
    except SurrealError as e:
        raise SystemExit(f"SurrealDB error: {e}") from None


def add_guardian(args) -> None:
    fields = [f'name = "{escape(args.name)}"']
    if args.email:
        fields.append(f'email = "{escape(args.email)}"')
    row = run(f"CREATE guardian SET {', '.join(fields)};")[0]
    print(f"adult created: {row['id']}")


def add_student(args) -> None:
    fields = [
        f"guardian = {args.adult}",
        f'name = "{escape(args.name)}"',
        f"age = {args.age}",
        f'language = "{escape(args.language)}"',
    ]
    if args.description:
        fields.append(f'description = "{escape(args.description)}"')
    if args.interests:
        items = ", ".join(f'"{escape(i.strip())}"' for i in args.interests.split(","))
        fields.append(f"interests = [{items}]")
    row = run(f"CREATE student_profile SET {', '.join(fields)};")[0]
    print(f"student created: {row['id']}")


def add_unit(args) -> None:
    fields = [
        f"notebook = {args.notebook}",
        f"student_profile = {args.student}",
        f'subject = "{escape(args.subject)}"',
        f"weeks = {args.weeks}",
    ]
    row = run(f"CREATE curriculum_unit SET {', '.join(fields)};")[0]
    print(f"unit created: {row['id']}")


def list_all(_args) -> None:
    guardians = run("SELECT * FROM guardian ORDER BY created;")
    if not guardians:
        print("there is no adult yet. Start with: domain.py adult add --name ...")
        return
    for guardian in guardians:
        print(f"\n{guardian['name']}  ({guardian['id']})")
        students = run(
            f"SELECT * FROM student_profile WHERE guardian = {guardian['id']} ORDER BY age;"
        )
        for student in students:
            interests = ", ".join(student.get("interests") or []) or "-"
            print(f"   {student['name']}, {student['age']} years old [{student['language']}]  {student['id']}")
            if student.get("description"):
                print(f"      {student['description'][:88]}")
            print(f"      interests: {interests}")
            units = run(
                "SELECT *, notebook.name AS notebook FROM curriculum_unit "
                f"WHERE student_profile = {student['id']};"
            )
            for unit in units:
                print(
                    f"      unit: {unit['subject']} · {unit['weeks']} weeks "
                    f"· notebook \"{unit.get('notebook')}\"  {unit['id']}"
                )


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="entity", required=True)

    g = sub.add_parser("adult").add_subparsers(dest="action", required=True)
    ga = g.add_parser("add")
    ga.add_argument("--name", required=True)
    ga.add_argument("--email")
    ga.set_defaults(func=add_guardian)

    s = sub.add_parser("student").add_subparsers(dest="action", required=True)
    sa = s.add_parser("add")
    sa.add_argument("--adult", required=True, help="the guardian's id")
    sa.add_argument("--name", required=True, help="interface only; never goes to the model")
    sa.add_argument("--age", type=int, required=True)
    sa.add_argument("--description", help="what this child is like as a student")
    sa.add_argument("--language", default="en-US")
    sa.add_argument("--interests", help="comma-separated list")
    sa.set_defaults(func=add_student)

    u = sub.add_parser("unit").add_subparsers(dest="action", required=True)
    ua = u.add_parser("add")
    ua.add_argument("--notebook", required=True, help="id of the notebook holding the sources")
    ua.add_argument("--student", required=True)
    ua.add_argument("--subject", required=True)
    ua.add_argument("--weeks", type=int, required=True)
    ua.set_defaults(func=add_unit)

    ls = sub.add_parser("list")
    ls.set_defaults(func=list_all, action="list")

    args = ap.parse_args()
    args.func(args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
