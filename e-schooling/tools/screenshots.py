"""Product screenshots for the documents that go outside.

A script and not screenshots by hand for a practical reason: the .docx has to be
regenerated every time something changes, and hand-taken screenshots decay — taken
at different sizes, with different data, with the window half-scrolled — until the
document stops resembling the product.

It doubles as a visual test: if a screen does not load, this fails.

Usage:
    uv run python e-schooling/tools/screenshots.py
    uv run python e-schooling/tools/screenshots.py --password "your-password"
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

DEST = Path(__file__).parent.parent / "deliverables" / "images"
PRODUCT = os.environ.get("ESCHOOLING_WEB", "http://localhost:3001")
CHILD = os.environ.get("ESCHOOLING_PUBLIC_URL", "http://localhost:5056")

# Laptop width and a generous height: this product's screens are long, and a
# screenshot cut off mid-sentence illustrates nothing.
WIDTH, HEIGHT = 1280, 900


def screens(child_token: str | None) -> list[tuple[str, str, int]]:
    """(file name, url, screenshot height)."""
    shots = [
        ("01-landing", f"{PRODUCT}/", 1500),
        ("02-today", f"{PRODUCT}/today", 900),
        ("03-subjects", f"{PRODUCT}/subjects", 900),
        ("06-children", f"{PRODUCT}/children", 1100),
    ]
    if child_token:
        shots += [
            ("07-child-index", f"{CHILD}/learn/{child_token}", 800),
        ]
    return shots


def a_child_token() -> tuple[str | None, str | None]:
    """The token and unit of a student who has material, to illustrate with."""
    sys.path.insert(0, str(Path(__file__).parent))
    from migrate import rows

    for student in rows("SELECT id, access_token FROM student_profile;"):
        if not student.get("access_token"):
            continue
        for unit in rows(
            f"SELECT id FROM curriculum_unit WHERE student_profile = {student['id']};"
        ):
            weeks = rows(
                f"SELECT week FROM curriculum_week WHERE unit = {unit['id']} "
                "AND approved = true AND story_note != NONE ORDER BY week;"
            )
            if weeks:
                return str(student["access_token"]), (
                    f"{str(unit['id']).split(':')[-1]}/{weeks[0]['week']}"
                )
    return None, None


def unit_with_guide() -> str | None:
    """A week with a guide and anchored citations: the screenshot that says most."""
    sys.path.insert(0, str(Path(__file__).parent))
    from migrate import rows

    records = rows(
        "SELECT unit, week FROM curriculum_week "
        "WHERE approved = true AND guide_note != NONE ORDER BY week LIMIT 1;"
    )
    if not records:
        return None
    return f"{records[0]['unit']}/week/{records[0]['week']}"


def main() -> int:
    from playwright.sync_api import sync_playwright

    ap = argparse.ArgumentParser()
    ap.add_argument("--email", default="familia@ejemplo.com")  # english-guard: allow
    ap.add_argument("--password", default=os.environ.get("ESCHOOLING_DEMO_PASSWORD", ""))
    ap.add_argument("--diagrams", action="store_true", help="only the SVG diagrams")
    ap.add_argument(
        "--question",
        default="Why did the Egyptians stop building pyramids?",
        help="the one asked for the “ask” screenshot",
    )
    args = ap.parse_args()

    DEST.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(
            viewport={"width": WIDTH, "height": HEIGHT}, device_scale_factor=2
        )

        # The diagrams are local SVG files: they are opened and captured, which is
        # cheaper than installing a converter just for this.
        for svg in sorted((DEST.parent / "diagrams").glob("*.svg")):
            page.goto(svg.as_uri())
            box = page.locator("svg").bounding_box()
            page.screenshot(
                path=DEST / f"{svg.stem}.png",
                clip=box if box else None,
            )
            print(f"  diagram {svg.stem}.png")
        if args.diagrams:
            browser.close()
            return 0

        if not args.password:
            raise SystemExit(
                "a password is required: --password or ESCHOOLING_DEMO_PASSWORD"
            )

        page.goto(f"{PRODUCT}/sign-in")
        page.fill("#email", args.email)
        page.fill("#password", args.password)
        page.click("button[type=submit]")
        page.wait_for_url(f"{PRODUCT}/today", timeout=30000)

        token, _ = a_child_token()
        week = unit_with_guide()
        wanted = list(screens(token))
        if week:
            wanted.insert(3, ("04-week-with-citations", f"{PRODUCT}/subjects/{week}", 1600))

        # An empty “Ask” illustrates nothing: the question is actually asked and
        # the answer waited for, which takes between half a minute and one.
        page.set_viewport_size({"width": WIDTH, "height": 1400})
        page.goto(f"{PRODUCT}/ask", wait_until="networkidle")
        page.fill("textarea", args.question)
        page.click("button[type=submit]")
        try:
            # The superscript citation links are what say the answer arrived
            # grounded, which is the whole point of the screen.
            page.wait_for_selector("sup a", timeout=180000)
            page.wait_for_timeout(1500)
            page.screenshot(path=DEST / "05-ask.png")
            print("  05-ask.png")
        except Exception as e:
            print(f"  05-ask.png SKIPPED: {type(e).__name__}")

        for name, url, height in wanted:
            page.set_viewport_size({"width": WIDTH, "height": height})
            page.goto(url, wait_until="networkidle")
            # The screens load their data after painting; without this it would
            # capture the “One moment…” instead of the content.
            page.wait_for_timeout(2500)
            page.screenshot(path=DEST / f"{name}.png")
            print(f"  {name}.png")

        browser.close()
    print(f"\nin {DEST}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
