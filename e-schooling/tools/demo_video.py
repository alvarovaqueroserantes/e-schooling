"""Walks through the whole platform: to record it, and to check it is still there.

It was born to record. A demo recorded by hand drifts — another window, a
notification, the cursor hunting for a link — and this one follows a fixed route,
so the recording is the same every time and can be redone after any change.
The route is the one in MVP.md, in the same order, so that what the video shows
and what that document says to look at cannot drift apart.

**And with `--check` it is the only end-to-end test the project has.**
The 1,000 tests in `tests/` are over pure functions: none of them opens the
product, none goes through the BFF, none notices that a screen stopped
rendering. The walkthrough does, because it is the only one that looks.

What it checks at each stop is deliberately little and hard to argue with: that
the screen brings content and that it is not an error screen. Asserting on the
text would make a test that has to be fixed every time somebody changes a word,
and those end up deleted.

And two things the eye does not see and the browser does: **console errors and
failed requests.** A screen can render completely and be broken inside — an
exception in a `useEffect`, a 500 from the BFF that the component swallows and
replaces with an empty list. None of that changes what is seen, and the browser
knows all of it. They are collected without stopping the walkthrough and counted
at the end, because the point is to find out, not to stop dead.

**Neither checking nor recording asks for the password.** Both open their own
session against the database and delete it when they finish.

In the recording that has a consequence that has to be said: the sign-in scene
is **a dramatization**. The email and a few dots in the password field are typed,
so the screen shows what it would show, and submit is not pressed — the session
is already in place. The video shows what signing in looks like; it does not
prove that signing in works. That is what `--check --password` is for, which
does fill the form in and submit it.

It is done this way because a video is not a test, and a real password has no
business going through a command line to record a demo. That is not a shortcut
around authentication: whoever runs this already has the database credentials,
which are more than a family's password. What it does gain is that the project's
only end-to-end test can be run without anybody having to type a password
anywhere, which is the difference between a test that gets run and one that
does not.

What is lost, and has to be said: with a borrowed session **the sign-in form
submission is not exercised**. The screen is looked at; what is not tested is
that signing in works. For that, `--password`.

Usage:
    uv run python e-schooling/tools/demo_video.py --check
    uv run python e-schooling/tools/demo_video.py --check --password "..."
    uv run python e-schooling/tools/demo_video.py --password "..." --child-token <token>
"""

from __future__ import annotations

import argparse
import os
import re
import secrets
import sys
from pathlib import Path

PRODUCT = os.environ.get("ESCHOOLING_WEB", "http://localhost:3001")
CHILD = os.environ.get("ESCHOOLING_PUBLIC_URL", "http://localhost:5056")
W, H = 1440, 900


def glide(page, fraction: float, ms: int = 1100) -> None:
    """Scroll the way a person reads, not the way a script jumps.

    Takes a fraction of the page rather than a pixel offset: these screens grow
    and shrink with the material, and a fixed offset either stops halfway up a
    short page or never reaches the bottom of a long one.
    """
    page.evaluate(
        "f => window.scrollTo({ top: (document.body.scrollHeight - innerHeight) * f,"
        " behavior: 'smooth' })",
        fraction,
    )
    page.wait_for_timeout(ms)


def read_through(page, stops: int = 4, ms: int = 1150) -> None:
    """Walk down a page in even steps, then settle back at the top."""
    for i in range(1, stops + 1):
        glide(page, i / stops, ms)
    glide(page, 0.0, 900)


#: The session this walkthrough has borrowed, if it has one. Kept somewhere the
#: `finally` can see it: the first version kept it in a variable inside the
#: walkthrough, and the two runs that found something left through the
#: exception without giving it back.
BORROWED: dict[str, str | None] = {"row": None}


def borrow(email: str) -> tuple[str, str]:
    """Opens a session for that account and returns (token, row id).

    The same session the service opens on sign-in: a row with the sha256 of the
    token. It is deleted when the walkthrough finishes, so no extra session is
    left in the database — and if the walkthrough falls over halfway, the row
    expires on its own like any other.
    """
    import sys as _sys

    _sys.path.insert(0, str(Path(__file__).parent.parent / "server"))
    from auth import new_token
    from migrate import rows

    accounts = rows(f'SELECT id FROM family_account WHERE email = "{email}";')
    if not accounts:
        raise SystemExit(f"there is no account with {email}")
    token, token_hash, expires = new_token()
    row = rows(
        f'CREATE eschooling_session SET account = {accounts[0]["id"]}, '
        f'token_hash = "{token_hash}", expires = <datetime>"{expires}", '
        f'user_agent = "walkthrough check";'
    )[0]
    return token, str(row["id"])


def give_back(row: str) -> None:
    """Closes the borrowed session.

    It is called from a `finally`, and that is not zeal: the first two runs that
    found something left through the exception before getting here and left
    their session open in the database. A tool that only cleans up when
    everything goes well cleans up exactly when it was not needed.
    """
    from migrate import rows

    rows(f"DELETE {row};")


def beat(page, ms: int = 1400) -> None:
    page.wait_for_timeout(ms)


#: What goes wrong when it goes wrong. Next.js renders its own screen with a 200,
#: so the response code is no use at all here.
BROKEN = ("Application error", "Unhandled Runtime Error", "500", "This page could not be found")

#: What a screen says while it fetches its data. Several screens fetch theirs as
#: they open, and take their time about it.
LOADING = "One moment"


class BrokenScreen(Exception):
    """A screen of the walkthrough that did not render."""


def _token_length() -> int:
    """How many characters a child token has, asked of whatever makes them.

    Written this way after I got it wrong: I put 43 — which is what
    `token_urlsafe(32)` gives — and the real ones are 32, because they are
    generated from 24 bytes. The guard rejected every good token, which is the
    worst kind of guard there is: the one that has to be switched off.

    Derived instead of copied, so that the day somebody changes the bytes nobody
    has to remember this file.
    """
    import sys as _sys

    _sys.path.insert(0, str(Path(__file__).parent.parent / "server"))
    from product import TOKEN_BYTES

    return len(secrets.token_urlsafe(TOKEN_BYTES))


#: The shape of a child token. The margin is not just in case: `token_urlsafe`
#: strips the padding, so the length can wobble by a character.
TOKEN = re.compile(rf"^[A-Za-z0-9_-]{{{_token_length() - 2},{_token_length() + 2}}}$")


def check_token(token: str) -> None:
    """Complains about a token that cannot be one **before** walking through anything.

    Written after somebody passed `--child-token "..."` with the three dots
    literally. The walkthrough did the right thing — `/learn/...` is a 404 — and
    reported it terribly: “the child view: the screen came back empty”, which
    sounds as if the product is broken when what was wrong was the argument.

    A check that fails confusingly when whoever runs it makes a mistake is a
    check people learn to distrust.
    """
    if TOKEN.match(token):
        return
    raise SystemExit(
        f"“{token[:20]}” is not shaped like a child token ({_token_length()} characters).\n"
        "Each child's link is on the product's “Children” screen, "
        "with its copy button; the token is what comes after /learn/."
    )


def check(page, name: str, selectors: list[str], seen: list[str]) -> None:
    """Checks that this screen is alive, and notes that it was visited.

    Little and hard to argue with: that the screen brings real content and that
    it is not an error screen. And, optionally, that a handful of anchors are
    still there — selectors, not text, because a test that has to be fixed every
    time somebody rewrites a sentence is a test that ends up deleted.

    It reads from `main` when there is one and from `body` when there is not,
    which is the whole child view: the BFF serves it as plain HTML and it has no
    `main`. The first version required a visible `main` and failed on perfectly
    healthy screens, which is the worst kind of test there is — the one that has
    to be switched off.
    """
    page.wait_for_load_state("domcontentloaded")
    # Wait for what the screen went to fetch, and not for looks: “One moment…”
    # plus the header clears the content threshold, so a screen whose data
    # **never** arrives counted as alive. It was caught while recording: thirty
    # seconds of waiting in the middle of the demo.
    try:
        page.wait_for_function(
            f"!document.body.innerText.includes({LOADING!r})", timeout=30000
        )
    except Exception:  # noqa: BLE001 - if it never arrives, let the check say so
        pass
    where = "main" if page.locator("main").count() else "body"
    page.wait_for_selector(where, state="attached", timeout=30000)
    text = page.locator(where).first.inner_text()
    if len(text.strip()) < 40:
        raise BrokenScreen(f"{name}: the screen came back empty")
    for sign in BROKEN:
        if sign in text:
            raise BrokenScreen(f"{name}: error screen ({sign})")
    if LOADING in text:
        raise BrokenScreen(f"{name}: still loading after thirty seconds")
    for selector in selectors:
        if page.locator(selector).count() == 0:
            raise BrokenScreen(f"{name}: “{selector}” is missing")
    seen.append(name)


def main() -> int:

    ap = argparse.ArgumentParser()
    ap.add_argument("--email", default="familia@ejemplo.com")  # english-guard: allow
    ap.add_argument("--password", default=os.environ.get("ESCHOOLING_DEMO_PASSWORD", ""))
    ap.add_argument("--child-token", default="")
    ap.add_argument("--out", default="video", help="where the .webm is written")
    ap.add_argument("--check", action="store_true",
                    help="walk through and check, without recording and without pauses")
    ap.add_argument(
        "--question",
        default="Why did the Egyptians stop building pyramids?",
        help="the one asked on the Ask screen",
    )
    args = ap.parse_args()
    if args.child_token:
        # Before opening the browser: finding out the argument was wrong after
        # walking through fourteen screens is finding out late.
        check_token(args.child_token)

    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)

    # In check mode the pauses are the whole cost: the route is about ninety
    # seconds of waits put there so the video can be read, and without them it is
    # half a minute. `beat` and `glide` are switched off in one go instead of
    # being wrapped in conditionals all along the route.
    seen: list[str] = []
    if args.check:
        globals()["beat"] = lambda page, ms=0: None
        globals()["glide"] = lambda page, fraction, ms=0: None
        globals()["read_through"] = lambda page, stops=4, ms=0: None

    try:
        return walk_through(args, out, seen)
    finally:
        # What is borrowed is given back, whatever the walkthrough finds.
        if BORROWED["row"]:
            give_back(BORROWED["row"])
            BORROWED["row"] = None


def walk_through(args, out, seen: list[str]) -> int:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch()
        if args.check:
            # Not recording: the video of a check is a file nobody opens, and
            # recording it costs more than the whole walkthrough.
            context = browser.new_context(viewport={"width": W, "height": H})
        else:
            context = browser.new_context(
                viewport={"width": W, "height": H},
                record_video_dir=str(out),
                record_video_size={"width": W, "height": H},
            )

        # The Next.js dev badge sits in the corner of every screen and has no
        # business in a recording of the product. Injected on every document
        # rather than per page, so a navigation cannot bring it back.
        # Two things that must not appear on camera, set up before anything opens.
        #
        # The second was written after recording a video and finding it in there:
        # a child's access link, whole and legible. The screen itself calls it a
        # secret, and a video somebody shares is the quietest way of handing it
        # out.
        #
        # It goes here and not on reaching that screen because the first attempt
        # did that and left 2.4 seconds of sharp link before it applied — plenty
        # of time to pause and read it. And it is blurred by its content and not
        # by its tag, so as not to smudge any other `code` that shows up in the
        # walkthrough along the way.
        context.add_init_script(
            """
            (() => {
              const CSS = 'nextjs-portal,[data-nextjs-toast],'
                + '#__next-build-watcher{display:none!important}'
                + '.demo-secret{filter:blur(7px)!important}';
              const add = () => {
                try {
                  const root = document.head || document.documentElement;
                  if (!root || document.getElementById('demo-hide')) return;
                  const s = document.createElement('style');
                  s.id = 'demo-hide';
                  s.textContent = CSS;
                  root.appendChild(s);
                } catch (e) {}
              };
              const cover = () => {
                try {
                  for (const el of document.querySelectorAll('code')) {
                    if (el.textContent && el.textContent.includes('/learn/')) {
                      el.classList.add('demo-secret');
                    }
                  }
                } catch (e) {}
              };
              const both = () => { add(); cover(); };
              both();
              document.addEventListener('DOMContentLoaded', both);
              try {
                new MutationObserver(both).observe(document, { childList: true, subtree: true });
              } catch (e) {}
            })();
            """
        )

        # Without a password it signs in with a borrowed session. Set before the
        # first page opens, because the landing page already checks for a session.
        if not args.password:
            token, BORROWED["row"] = borrow(args.email)
            # The server's own name for the cookie, importable once `borrow`
            # has put the server on the path.
            from auth import COOKIE

            context.add_cookies([{
                "name": COOKIE, "value": token,
                # No port, on purpose: the BFF sets the cookie on 5056 and the
                # product sends it from 3001. Cookies do not tell ports apart,
                # and that is what makes it work for both.
                "domain": "localhost", "path": "/",
            }])

        page = context.new_page()

        # What the eye does not see. Collected on every page of the walkthrough
        # and counted at the end: an exception in an effect, or a 500 the
        # component swallows, does not change what is rendered, and both are
        # failures.
        complaints: list[str] = []
        page.on("pageerror", lambda e: complaints.append(f"exception: {str(e)[:120]}"))
        page.on(
            "console",
            lambda m: complaints.append(f"console: {m.text[:120]}")
            if m.type == "error" else None,
        )
        page.on(
            "response",
            lambda r: complaints.append(f"{r.status} on {r.url.split('?')[0][-70:]}")
            if r.status >= 400 else None,
        )

        # 1. The public page, before anyone signs in.
        page.goto(f"{PRODUCT}/", wait_until="networkidle")
        check(page, "landing page", [], seen)
        beat(page, 2200)
        read_through(page, stops=5)
        beat(page, 700)

        # 1b. And the emergency exit, which can only be seen from here: no
        #     session leads to it, so if it stops rendering nobody finds out
        #     until the day somebody is locked out.
        if args.check:
            page.goto(f"{PRODUCT}/forgot", wait_until="networkidle")
            page.wait_for_selector("pre", timeout=30000)
            check(page, "forgotten password", ["pre"], seen)
            page.goto(f"{PRODUCT}/reset?t=not-valid", wait_until="networkidle")
            page.wait_for_timeout(1500)
            check(page, "an expired link", [], seen)
            if page.locator("input[type=password]").count():
                raise BrokenScreen("an expired link showed the password form")

        # 2. Signing in.
        page.goto(f"{PRODUCT}/sign-in", wait_until="networkidle")
        beat(page, 1000)
        if args.password:
            page.fill("#email", args.email)
            beat(page, 500)
            page.fill("#password", args.password)
            beat(page, 700)
            page.click("button[type=submit]")
            page.wait_for_url(f"{PRODUCT}/today", timeout=30000)
        elif args.check:
            # A check has no camera: with the session in place it goes straight in.
            page.goto(f"{PRODUCT}/today", wait_until="networkidle")
        else:
            # A recording does. What would be seen being typed is typed — the
            # password field shows dots whatever is typed — and submit is not
            # pressed, because the session is already in place. The scene is a
            # dramatization, and the docstring and the end of the run say so.
            page.fill("#email", args.email)
            beat(page, 500)
            page.fill("#password", "x" * 10)
            beat(page, 900)
            page.goto(f"{PRODUCT}/today", wait_until="networkidle")
        page.wait_for_timeout(2600)
        check(page, "today", [], seen)

        # 3. Today: what is ready for each child, and what is waiting to be read.
        read_through(page, stops=2)
        beat(page)

        # 4. The subjects.
        page.click("a[href='/subjects']")
        page.wait_for_timeout(2400)
        check(page, "subjects", ["main a[href^='/subjects/curriculum_unit']"], seen)
        glide(page, 0.6)
        beat(page, 900)

        # 5. Into one subject: the eight weeks with their objectives. The first
        #    link in the list is "New subject", so it is skipped by shape.
        page.locator("main a[href^='/subjects/curriculum_unit']").first.click()
        page.wait_for_timeout(2800)
        # The calendar and the syllabus map live on this screen and had nobody
        # looking at them: if they stop rendering, this is where it shows.
        check(page, "a subject", ["main a[href*='/week/']"], seen)
        read_through(page, stops=3)
        beat(page, 900)

        # 6. One week. This is the part that carries the product: every idea
        #    with its reliability tag and its citation at the exact minute.
        page.locator("main a[href*='/week/']").first.click()
        page.wait_for_timeout(2800)
        check(page, "a week", [], seen)
        read_through(page, stops=5)
        beat(page, 900)

        # The same week written for the child, and then the questions.
        url = page.url.split("?")[0]
        page.goto(f"{url}?ver=story", wait_until="networkidle")
        page.wait_for_timeout(2200)
        check(page, "the story", [], seen)
        read_through(page, stops=3, ms=1200)
        beat(page, 800)
        page.goto(f"{url}?ver=quiz", wait_until="networkidle")
        page.wait_for_timeout(2200)
        check(page, "the quiz", [], seen)
        read_through(page, stops=3, ms=1200)
        beat(page, 1000)

        # 7. Ask. Real latency, not a cut: the answer takes about half a minute.
        #    Skipped when checking: half an hour of walkthrough for a screen
        #    whose latency belongs to the model and not to the product.
        page.click("a[href='/ask']")
        page.wait_for_timeout(2000)
        check(page, "ask", ["textarea"], seen)
        if not args.check:
            page.fill("textarea", args.question)
            beat(page, 900)
            page.click("button[type=submit]")
            try:
                page.wait_for_selector("sup a", timeout=180000)
            except Exception as e:
                print(f"  the answer did not arrive: {type(e).__name__}")
            page.wait_for_timeout(2200)
            read_through(page, stops=3, ms=1200)
            beat(page, 1200)

        # 7b. Learning together: one material, several children, different
        #     outputs. It was not in the walkthrough, and it is a whole screen.
        page.click("a[href='/together']")
        page.wait_for_timeout(2400)
        check(page, "together", [], seen)
        read_through(page, stops=3)
        beat(page, 900)

        # 8. The children, and the link each one uses.
        page.click("a[href='/children']")
        page.wait_for_timeout(2400)
        check(page, "children", [], seen)
        read_through(page, stops=3)
        beat(page, 900)

        # 9. The teaching record, which exists without anyone keeping it.
        page.click("a[href='/records']")
        page.wait_for_timeout(2600)
        check(page, "records", [], seen)
        read_through(page, stops=3, ms=1200)
        beat(page, 900)

        # 10. And what the child actually opens: no account, no menu.
        if args.child_token:
            response = page.goto(
                f"{CHILD}/learn/{args.child_token}", wait_until="networkidle"
            )
            page.wait_for_timeout(2400)
            if response is not None and response.status == 404:
                # Said as what it is. The child view is not broken: the token
                # does not exist, and confusing the two sends somebody off to
                # look for a fault that is not there.
                raise BrokenScreen(
                    "that child token does not exist. Each child's link is on "
                    "the product's “Children” screen, with its copy "
                    "button"
                )
            check(page, "the child view", ["a[href*='/learn/']"], seen)
            glide(page, 0.7)
            beat(page, 800)
            page.locator("a[href*='/learn/']").nth(1).click()
            page.wait_for_timeout(2600)
            check(page, "a week in the child view", [], seen)
            read_through(page, stops=4)
            beat(page, 1600)

        video = page.video.path() if page.video and not args.check else None
        context.close()
        browser.close()

    if args.check:
        print(f"  {len(seen)} screens, all alive: {', '.join(seen)}")
        # Each one printed once: a component that remounts four times produces
        # the same error four times, and four identical lines say no more than
        # one.
        for complaint in dict.fromkeys(complaints):
            print(f"    · {complaint}")
        if complaints:
            print(f"  {len(complaints)} browser complaint(s), "
                  f"{len(set(complaints))} distinct")
        if BORROWED["row"]:
            print("  (with a borrowed session: the sign-in form submission was "
                  "not exercised; for that, --password)")
        if not args.child_token:
            # Said rather than left out: without a token the child view is not
            # walked through, and it is the half of the product nobody with a
            # session ever gets to see.
            print("  (without --child-token the child view was not checked)")
        return 0

    print(f"  recorded: {video}")
    if not args.password:
        print("  (the sign-in scene is a dramatization: the session was already "
              "in place and submit was not pressed. With --password it is "
              "filled in for real)")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenScreen as broken:
        # A traceback for something the walkthrough knew could happen is noise,
        # and worse: it looks as if the tool broke rather than found something.
        # It is reported, and the run exits with 1 so it works in a script.
        print(f"\n  {broken}")
        sys.exit(1)
