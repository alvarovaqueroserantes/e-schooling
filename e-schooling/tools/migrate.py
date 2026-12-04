"""Applies eSchooling's own schema, apart from Open Notebook's.

Open Notebook lists its migrations by hand in `async_migrate.py` and stores the
database version as an integer counter. Putting ours in that list would produce a
merge conflict every time upstream adds one, and something worse: if the numbers
collided, the database would believe itself migrated without being so.

So we keep our own record, in the `eschooling_migration` table. The files in
`e-schooling/schema/` are applied in order and only once, and since they are all
IF NOT EXISTS, repeating them would break nothing either.

Usage:
    uv run python e-schooling/tools/migrate.py           # applies what is pending
    uv run python e-schooling/tools/migrate.py --status  # only reports
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

SCHEMA_DIR = Path(__file__).parent.parent / "schema"


# A SurrealDB RecordID: table:identifier. Nothing else.
RECORD_ID = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*:[A-Za-z0-9_]+$")


def record_id(value: object) -> str:
    """Validates an identifier before interpolating it into a query.

    SurrealQL takes no variables over the HTTP /sql endpoint we use here, so
    identifiers are interpolated. That is only safe if they are validated:
    without this, a `student_profile:x; DELETE student_profile;` arriving through
    a URL runs in full.

    String literals are escaped separately; this function is for the IDs, which
    are not quoted and which `escaped()` therefore does not protect.
    """
    text = str(value)
    if not RECORD_ID.match(text):
        raise ValueError(f"invalid identifier: {text[:60]!r}")
    return text


def config() -> tuple[str, str, str, str, str]:
    url = os.environ.get("SURREAL_URL", "ws://localhost:8000/rpc")
    host = url.replace("ws://", "http://").replace("wss://", "https://")
    host = host.removesuffix("/rpc")
    return (
        host,
        os.environ.get("SURREAL_USER", "root"),
        os.environ.get("SURREAL_PASSWORD", "root"),
        os.environ.get("SURREAL_NAMESPACE", "open_notebook"),
        os.environ.get("SURREAL_DATABASE", "open_notebook"),
    )


def failures(result: list) -> list[str]:
    return [
        str(r.get("result"))[:200]
        for r in result
        if isinstance(r, dict) and r.get("status") == "ERR"
    ]


class SurrealError(RuntimeError):
    """A statement the database rejected."""


def sql(query: str) -> list:
    host, user, password, namespace, database = config()
    token = base64.b64encode(f"{user}:{password}".encode()).decode()
    req = urllib.request.Request(
        f"{host}/sql",
        data=query.encode(),
        headers={
            "Authorization": f"Basic {token}",
            "Accept": "application/json",
            "surreal-ns": namespace,
            "surreal-db": database,
            "NS": namespace,
            "DB": database,
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=120) as response:
        payload = json.load(response)
    errors = failures(payload)
    if errors:
        raise SurrealError("; ".join(errors))
    return payload


def rows(query: str) -> list:
    """The rows of the last statement in a query.

    It is the pattern five tools each kept their own copy of, four of them
    without looking at the status. SurrealDB does not return an HTTP error code:
    it answers 200 with `status: "ERR"` and the message in the `result` field.
    Anyone not checking ends up iterating over the error string as though it were
    rows — which is exactly what `ORDER BY` on an unindexed table did.
    """
    result = sql(query)
    return (result[-1] if result else {}).get("result") or []


def applied() -> set[str]:
    sql(
        "DEFINE TABLE IF NOT EXISTS eschooling_migration SCHEMALESS; "
        "DEFINE FIELD IF NOT EXISTS file ON eschooling_migration TYPE string; "
        "DEFINE FIELD IF NOT EXISTS applied_at ON eschooling_migration "
        "DEFAULT time::now();"
    )
    result = sql("SELECT file FROM eschooling_migration;")
    records = result[-1].get("result") or [] if result else []
    return {r["file"] for r in records if isinstance(r, dict) and "file" in r}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--status", action="store_true")
    args = ap.parse_args()

    files = sorted(SCHEMA_DIR.glob("*.surql"))
    if not files:
        print(f"no schema files in {SCHEMA_DIR}")
        return 1

    try:
        done = applied()
    except urllib.error.URLError as e:
        print(f"cannot reach SurrealDB: {e}")
        print("start the stack with ./e-schooling/tools/dev-stack.sh start")
        return 1

    pending = [f for f in files if f.name not in done]
    if args.status:
        for f in files:
            print(f"  {'applied' if f.name in done else 'pending'}  {f.name}")
        return 0
    if not pending:
        print(f"nothing to apply ({len(done)} migrations already in the database)")
        return 0

    for f in pending:
        try:
            sql(f.read_text(encoding="utf-8"))
        except SurrealError as e:
            # This is the only place the exception is swallowed: a migration
            # that fails is a foreseen case and deserves a readable message, not
            # a traceback. And above all, it is not marked as applied.
            print(f"  ERROR in {f.name}:")
            for detail in str(e).split("; ")[:5]:
                print(f"    {detail}")
            return 1
        sql(f'CREATE eschooling_migration SET file = "{f.name}";')
        print(f"  applied {f.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
