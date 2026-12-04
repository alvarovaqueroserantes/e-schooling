"""eSchooling's own service: the family panel API and the child's view.

It lives apart from the Open Notebook API for two reasons, set out in
`e-schooling/decisions/001-where-the-family-interface-lives.md`:

1. Its routers are registered by hand — 22 explicit calls in `api/main.py` — so
   adding ours would mean editing an inherited file.
2. The child's view must not be served from the adult's application. That
   Next.js gives access to sources, models, settings and API keys; hiding an
   entry from the menu protects nothing, because the routes are still there.

It starts on port 5056:
    uv run python e-schooling/server/app.py
"""

from __future__ import annotations

import html
import re
import secrets
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import (
    Cookie,
    Depends,
    FastAPI,
    File,
    HTTPException,
    Request,
    Response,
    UploadFile,
)
from fastapi.responses import (
    FileResponse,
    HTMLResponse,
    RedirectResponse,
)
from pydantic import BaseModel, Field

sys.path.insert(0, str(Path(__file__).parent.parent / "tools"))
import settings  # noqa: E402
import transcribe  # noqa: E402

# The child guards live in `tools/` and not here: audio reaches a child too, and
# a guard only one caller can see is a guard somebody has to remember.
from for_the_child import (  # noqa: E402
    for_the_child,
    without_answer_key,
)
from migrate import record_id, rows  # noqa: E402

sys.path.insert(0, str(Path(__file__).parent))
import gate  # noqa: E402
import keeping  # noqa: E402
import product  # noqa: E402
import recover  # noqa: E402
import sessions  # noqa: E402
import tasks  # noqa: E402
import throttle  # noqa: E402
import watch  # noqa: E402
from auth import (  # noqa: E402
    COOKIE,
    SESSION_DAYS,
    decoy_hash,
    hash_password,
    hash_token,
    new_token,
    verify_password,
)


@asynccontextmanager
async def lifespan(_: FastAPI):
    """On startup: closes whatever was left half-done, prunes what has expired,
    and starts looking at the chosen folders.

    The task queue lives in this process, so a restart kills anything that was
    running. Without this it would sit at "running" forever and the screen would
    wait for an ending that is never coming — which is exactly the failure of the
    inherited job system.
    """
    orphans = tasks.rescue_orphans()
    if orphans:
        print(f"  {orphans} tasks were left half-done by the restart; marked as failed")
    expired = tasks.sweep_sessions()
    if expired:
        print(f"  {expired} expired sessions removed")
    watch.start()
    keeping.start()
    try:
        yield
    finally:
        watch.stop()
        keeping.stop()


# The map of every route, served on the laptop and not on the internet
# (`ESCHOOLING_API_DOCS`). With the switch off the three paths do not exist, so
# they answer 404 like any other path that is not there.
DOCS = settings.API_DOCS
app = FastAPI(
    title="eSchooling",
    lifespan=lifespan,
    docs_url="/docs" if DOCS else None,
    redoc_url="/redoc" if DOCS else None,
    openapi_url="/openapi.json" if DOCS else None,
)

#: The only route that takes files. The upload cap is enforced on it as the body
#: arrives, before FastAPI has written anything to disk.
UPLOAD_PATHS = re.compile(r"/api/subjects/[^/]+/documents")

# The panel runs on the inherited Next.js (3000) and calls here (5056); behind
# the edge the product and this service share one origin. What is checked
# before a route runs, and in what order, is in `gate.py`.
#
# A rejected database statement is no longer answered here with its message:
# `sql()` raises, and `gate.Sanitized` turns anything unplanned into a reference
# for the client and a traceback for the log.
gate.protect(
    app,
    edge_secret=settings.EDGE_SECRET,
    public_origin=settings.PUBLIC_ORIGIN,
    cors_origins=settings.CORS_ORIGINS,
    upload_limit_mb=settings.MAX_UPLOAD_MB,
    upload_paths=UPLOAD_PATHS,
)

#: Sign-in attempts, counted in this process. There is exactly one of it; see
#: `throttle.py` for why that makes memory the right place.
logins = throttle.Throttle(settings.LOGIN_ATTEMPTS, settings.LOGIN_WINDOW_SECONDS)


def run(query: str) -> list:
    return rows(query)


def escaped(value: str) -> str:
    """Escapes a string literal. NOT for identifiers."""
    return value.replace("\\", "\\\\").replace('"', '\\"')


def validated(identifier: str) -> str:
    """A RecordID that came from outside, checked before it is interpolated.

    Identifiers are not quoted in SurrealQL, so `escaped()` does not protect
    them: without this, a `student_profile:x; DELETE student_profile;` in the URL
    would run in full.
    """
    try:
        return record_id(identifier)
    except ValueError:
        raise HTTPException(400, "invalid identifier") from None



# ---------------------------------------------------------------- identity


class CredentialsIn(BaseModel):
    email: str = Field(min_length=3, max_length=180)
    password: str = Field(min_length=8, max_length=200)


def account_of(session_of: str | None) -> dict | None:
    """The account behind a valid session, or None.

    It is looked up by the hash of the token: the database never holds a usable
    session.
    """
    if not session_of:
        return None
    records = run(
        "SELECT *, account.* AS account FROM eschooling_session "
        f'WHERE token_hash = "{escaped(hash_token(session_of))}" AND expires > time::now();'
    )
    return records[0].get("account") if records else None


def require_account(session_of: str | None) -> dict:
    account = account_of(session_of)
    if not account:
        raise HTTPException(401, "invalid session")
    return account


#: What a closed sign-up says. It names who can help, because "forbidden" on a
#: sign-up form reads as a bug.
SIGNUP_CLOSED = (
    "new accounts cannot be created here; ask whoever runs this installation "
    "to create one for you"
)


@app.get("/api/auth/config")
def auth_config():
    """What the sign-in and upload screens need to know before they ask.

    No session, because the sign-in screen asks before anybody has one. Nothing
    in it is private: whether sign-up is open, and how big a file may be, are
    both things the server would say anyway the moment someone tried.
    """
    return {
        "signup_open": settings.SIGNUP_OPEN,
        "max_upload_mb": settings.MAX_UPLOAD_MB,
        "max_document_mb": upload_cap(recording=False),
        "max_recording_mb": upload_cap(recording=True),
    }


@app.post("/api/auth/register")
def records(data: CredentialsIn):
    """Signing a family up, when this installation allows it.

    With no email verification, which is still deferred, so on the internet
    sign-up is closed (`ESCHOOLING_SIGNUP_OPEN=false`) and accounts are made
    from a terminal.

    **It no longer says whether the email was taken.** It used to answer 409,
    which let anyone list who has an account one guess at a time. Now a taken
    email gets the same 200 and the same body as a new one, and the password is
    hashed on both paths so the answer takes as long; what is left between them
    is a few database writes, milliseconds next to the hash.

    Which is also why it no longer signs anybody in. A session cookie on one
    answer and not on the other would be the same leak in a header. The product
    signs in straight after, with the password just chosen, and a taken email
    fails there like any wrong password: through the sign-in throttle, one
    counted attempt at a time.
    """
    if not settings.SIGNUP_OPEN:
        raise HTTPException(403, SIGNUP_CLOSED)
    email = data.email.strip().lower()
    password_hash = hash_password(data.password)
    if not run(f'SELECT id FROM family_account WHERE email = "{escaped(email)}";'):
        account = run(
            f'CREATE family_account SET email = "{escaped(email)}", '
            f'password_hash = "{escaped(password_hash)}";'
        )[0]
        # Their adult, from the first moment. It used to be resolved on read,
        # which was harmless with no adults in the database; with one family
        # already in, the new account linked to theirs and saw their children.
        product.guardian_of(account)
    return {"email": email}


def too_many_attempts(wait: int) -> HTTPException:
    return HTTPException(
        429,
        f"too many sign-in attempts; try again in {throttle.in_words(wait)}",
        headers={"Retry-After": str(wait)},
    )


@app.post("/api/auth/sign-in")
def sign_in(data: CredentialsIn, request: Request, response: Response):
    email = data.email.strip().lower()
    # Before the database and before the hash: an attempt that has to wait
    # costs this process nothing, which is what keeps a flood from being one.
    address = gate.client_address(request, settings.EDGE_SECRET)
    wait = logins.admit(address, email)
    if wait:
        raise too_many_attempts(wait)
    records = run(f'SELECT * FROM family_account WHERE email = "{escaped(email)}";')
    # The same message whether or not the account exists, and the same work: an
    # unknown email is checked against a decoy hash, so the time it takes does
    # not confirm who is registered either.
    saved = records[0]["password_hash"] if records else decoy_hash()
    if not verify_password(data.password, saved) or not records:
        raise HTTPException(401, "wrong email or password")
    logins.succeeded(address, email)
    run(f'UPDATE {records[0]["id"]} SET last_seen = time::now();')
    _open_session(str(records[0]["id"]), request, response)
    return {"email": email}


@app.post("/api/auth/sign-out")
def sign_out(
    response: Response, session_token: str | None = Cookie(default=None, alias=COOKIE)
):
    """Signing out deletes the row: the cookie stops working immediately."""
    if session_token:
        run(f'DELETE eschooling_session WHERE token_hash = "{escaped(hash_token(session_token))}";')
    response.delete_cookie(COOKIE, path="/")
    return {"closed": True}


class ResetIn(BaseModel):
    token: str = Field(min_length=8, max_length=200)
    password: str = Field(min_length=1, max_length=200)


@app.get("/api/auth/reset/{token}")
def route_reset_valid(token: str):
    """Whether that link still works.

    With no session, obviously: whoever arrives here is exactly the one who does
    not have one. And it does not say whose account it is — only whether the link
    works — because a lost link has no business revealing an email address too.
    """
    return {"valid": recover.is_valid(token)}


@app.post("/api/auth/reset")
def route_reset(data: ResetIn, response: Response):
    """Uses up the link and sets the new password."""
    result = recover.change(data.token, data.password)
    if not result["ok"]:
        if result["why"] == "short":
            raise HTTPException(400, f"the password needs at least {recover.MINIMUM} characters")
        raise HTTPException(400, "that link has expired or has already been used")
    # And this tab does not stay signed in either: whatever session was here has
    # just died with the others, and leaving the cookie would mean showing a
    # screen that fails on the next click.
    response.delete_cookie(COOKIE, path="/")
    return result


@app.get("/api/auth/me")
def me(session_token: str | None = Cookie(default=None, alias=COOKIE)):
    account = require_account(session_token)
    return {"email": account["email"], "id": str(account["id"])}


def _open_session(account_id: str, request: Request, response: Response) -> None:
    token, hashed, expires = new_token()
    agent = escaped((request.headers.get("user-agent") or "")[:180])
    run(
        f"CREATE eschooling_session SET account = {record_id(account_id)}, "
        f'token_hash = "{escaped(hashed)}", expires = <datetime>"{expires}", '
        f'user_agent = "{agent}";'
    )
    response.set_cookie(
        COOKIE,
        token,
        max_age=SESSION_DAYS * 24 * 3600,
        httponly=True,                       # the page's JavaScript cannot read it
        samesite=settings.COOKIE_SAMESITE,   # lax: not on third-party cross-site requests
        secure=settings.COOKIE_SECURE,       # False on loopback, True the day it is HTTPS
        path="/",
    )


# ---------------------------------------------------------------- product

# The screens of our own product. All reading goes through here, with a session
# required: `product.py` knows nothing of FastAPI or cookies, it only receives an
# already identified account.


def session_of(session_token: str | None = Cookie(default=None, alias=COOKIE)) -> dict:
    return require_account(session_token)


@app.get("/api/today")
def route_today(account: dict = Depends(session_of)):
    return product.today(account)


@app.get("/api/children")
def route_children(account: dict = Depends(session_of)):
    return product.children(account)


@app.get("/api/subjects")
def route_subjects(account: dict = Depends(session_of)):
    return product.subjects(account)


@app.get("/api/subjects/{unit_id}")
def route_subject(unit_id: str, account: dict = Depends(session_of)):
    return product.subject(account, unit_id)


@app.get("/api/subjects/{unit_id}/week/{number}")
def route_week(unit_id: str, number: int, account: dict = Depends(session_of)):
    return product.week(account, unit_id, number)


@app.get("/api/records/{student_id}")
def route_records(student_id: str, account: dict = Depends(session_of)):
    return product.records(account, student_id)


class ChildIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    age: int = Field(ge=2, le=21)
    description: str | None = Field(default=None, max_length=1000)
    language: str = "en-US"
    interests: list[str] = []
    # `Literal` and not `str`: an unknown value here would be written to the
    # profile and quietly decide how a child is assessed for the rest of the
    # year. The schema refuses it too; this refuses it earlier and says so.
    assessment: Literal["quiz", "narration", "both"] = "quiz"


class SubjectIn(BaseModel):
    student: str
    name: str = Field(min_length=1, max_length=140)
    weeks: int = Field(default=8, ge=1, le=52)
    description: str | None = Field(default=None, max_length=1000)
    # Reuses another subject's material instead of starting from scratch.
    material_of: str | None = None


class MaterialIn(BaseModel):
    # A whole channel is ~100 links; the cap is there so an accidental paste
    # does not queue twelve hours of work by mistake.
    urls: list[str] = Field(min_length=1, max_length=120)


class ApproveIn(BaseModel):
    approved: bool = True


class GenerateIn(BaseModel):
    redo: bool = False


@app.post("/api/children", status_code=201)
def route_create_child(data: ChildIn, account: dict = Depends(session_of)):
    return product.create_child(account, data.model_dump())


@app.post("/api/children/{student_id}/access")
def route_grant_access(student_id: str, account: dict = Depends(session_of)):
    """Creates or rotates the child's link. Rotating invalidates the old one."""
    return product.grant_access(account, student_id)


@app.delete("/api/children/{student_id}/access")
def route_revoke_access(student_id: str, account: dict = Depends(session_of)):
    return product.revoke_access(account, student_id)


@app.delete("/api/children/{student_id}")
def route_delete_child(
    student_id: str, material: bool = False, account: dict = Depends(session_of)
):
    """Deletes a child. With `material=true`, their videos and documents too."""
    return product.delete_child(account, student_id, with_material=material)


@app.post("/api/subjects", status_code=201)
def route_create_subject(data: SubjectIn, account: dict = Depends(session_of)):
    return product.create_subject(account, data.model_dump())


@app.post("/api/subjects/{unit_id}/material", status_code=202)
def route_add_material(unit_id: str, data: MaterialIn, account: dict = Depends(session_of)):
    return product.add_material(account, unit_id, data.urls)


@app.post("/api/subjects/{unit_id}/syllabus", status_code=202)
def route_sequence(unit_id: str, account: dict = Depends(session_of)):
    return product.sequence(account, unit_id)


class BriefGoalIn(BaseModel):
    goal: str = Field(min_length=1, max_length=600)
    reason: str | None = Field(default=None, max_length=600)


class BriefAnswersIn(BaseModel):
    answers: list[str] = Field(max_length=5)


class BriefTextIn(BaseModel):
    brief: str = Field(max_length=2000)


@app.get("/api/subjects/{unit_id}/brief")
def route_brief(unit_id: str, account: dict = Depends(session_of)):
    return product.brief(account, unit_id)


@app.post("/api/subjects/{unit_id}/brief/goal", status_code=202)
def route_brief_goal(
    unit_id: str, data: BriefGoalIn, account: dict = Depends(session_of)
):
    """The parent's goal and reason; the consultant's questions arrive as a task."""
    return product.ask_consultant(account, unit_id, data.goal, data.reason)


@app.post("/api/subjects/{unit_id}/brief/answers", status_code=202)
def route_brief_answers(
    unit_id: str, data: BriefAnswersIn, account: dict = Depends(session_of)
):
    return product.answer_consultant(account, unit_id, data.answers)


@app.put("/api/subjects/{unit_id}/brief")
def route_edit_brief(
    unit_id: str, data: BriefTextIn, account: dict = Depends(session_of)
):
    return product.edit_brief(account, unit_id, data.brief)


@app.post("/api/subjects/{unit_id}/week/{number}/approve")
def route_approve(
    unit_id: str, number: int, data: ApproveIn, account: dict = Depends(session_of)
):
    return product.approve_week(account, unit_id, number, data.approved)


@app.post("/api/subjects/{unit_id}/week/{number}/material", status_code=202)
def route_generate_week(
    unit_id: str, number: int, data: GenerateIn, account: dict = Depends(session_of)
):
    return product.generate_week(account, unit_id, number, redo=data.redo)


class AskIn(BaseModel):
    text: str = Field(min_length=3, max_length=500)
    subject: str | None = None


UPLOADS = settings.UPLOADS
# A whole book is a big file and a family pastes a folder at a time. The cap is
# said before the upload starts, not discovered halfway through it.
MAX_FILE_MB = 60
# A recording is an order of magnitude bigger than anything else here: ten hours
# of audiobook at 64 kbps is about 290 MB. Its own cap rather than one cap for
# everything, because 500 MB of *PDF* is not a textbook, it is a mistake.
MAX_AUDIO_MB = 500
# Read and written a megabyte at a time. It used to be `await upload.read()`,
# which holds the whole file in memory while the request that already answered
# waits for the reader in another thread — survivable for a 60 MB book and not
# for an audiobook.
BITE = 1024 * 1024


def upload_cap(recording: bool) -> int:
    """The most one file of that kind may weigh here, in MB.

    The kind's own cap, lowered by `ESCHOOLING_MAX_UPLOAD_MB` when that is set.
    Never raised by it: the per-kind caps are about what a file of that kind
    reasonably is, and the hard cap is about what the connection in front can
    carry. Behind the Cloudflare edge that is 95 MB, so a recording stops there
    and a book keeps its 60.
    """
    kind = MAX_AUDIO_MB if recording else MAX_FILE_MB
    hard = settings.MAX_UPLOAD_MB
    return min(kind, hard) if hard else kind


@app.post("/api/subjects/{unit_id}/documents", status_code=202)
async def route_add_documents(
    unit_id: str,
    files: list[UploadFile] = File(...),
    account: dict = Depends(session_of),
):
    """Upload documents into a subject. Queued: a long book takes a while.

    The files are written to disk here rather than passed around in memory: the
    reader runs in the task queue, in another thread, and a 200-page PDF held in
    a request that has already answered is a leak waiting to be measured.

    The product sends one file per request, so each gets its own answer and its
    own task. Several in one request still work, for scripts; each file is held
    to its own cap either way.
    """
    UPLOADS.mkdir(parents=True, exist_ok=True)
    saved: list[dict] = []
    try:
        for upload in files:
            # The name comes from outside, so it never becomes a path: only its
            # suffix survives, and the rest is ours.
            suffix = Path(upload.filename or "").suffix.lower()[:10]
            cap = upload_cap(recording=suffix in transcribe.HEARABLE)
            staged = UPLOADS / f"upload-{secrets.token_hex(8)}{suffix}"
            # Listed before it is written, so a failure halfway through this
            # file is cleaned up by the same loop as the files before it.
            saved.append({"path": str(staged), "filename": upload.filename})
            written = 0
            with staged.open("wb") as out:
                while chunk := await upload.read(BITE):
                    written += len(chunk)
                    if written > cap * 1024 * 1024:
                        raise HTTPException(
                            413, f"{upload.filename} is larger than {cap} MB"
                        )
                    out.write(chunk)
        return product.add_documents(account, unit_id, saved)
    except BaseException:
        # Whatever went wrong, no staged file may stay in the uploads folder:
        # nothing else ever looks at them, and they are the size of the thing
        # that failed. That includes the files before the one that failed, which
        # used to be left behind when the third of three was too big.
        for kept in saved:
            Path(kept["path"]).unlink(missing_ok=True)
        raise


class FolderIn(BaseModel):
    # Relative to the configured root, and validated against it in the BFF.
    # Bounded here as well, because a 4,000-character path is not a mistake.
    path: str = Field(default="", max_length=400)
    download: bool = False
    # Whether to keep looking at it. Separate from choosing it, because “scan
    # this once” and “watch this” are two different requests and the second one
    # spends a GPU with nobody in front of it.
    watch: bool = True


@app.get("/api/folders")
def route_folders(account: dict = Depends(session_of)):
    """The folders on this machine the adult may read material from."""
    return product.folders(account)


@app.post("/api/subjects/{unit_id}/folder", status_code=202)
def route_add_folder(
    unit_id: str, data: FolderIn, account: dict = Depends(session_of)
):
    """Reads a folder of material into a subject. Queued: a folder can be big.

    Running it again is the normal way to use it — a file already read is
    recognised by its contents, so only what is new is loaded.
    """
    return product.add_folder(
        account, unit_id, data.path, data.download, data.watch
    )


class WatchIn(BaseModel):
    on: bool


@app.post("/api/subjects/{unit_id}/folder/watch")
def route_watch_folder(
    unit_id: str, data: WatchIn, account: dict = Depends(session_of)
):
    """Keeps looking at the subject's folder, or stops."""
    return product.watch_folder(account, unit_id, data.on)


@app.get("/api/material/{source_id}/file")
def route_material_file(source_id: str, account: dict = Depends(session_of)):
    """The document behind a citation, so `p. 47` can actually open at page 47.

    The uploads folder is not served statically anywhere: this is the only way
    out of it, and it checks the family first.
    """
    kept = product.material_file(account, source_id)
    path = (UPLOADS / kept["path"]).resolve()
    # The stored name is ours and has no separators in it, but resolving and
    # checking the parent costs nothing and closes the whole class.
    if path.parent != UPLOADS.resolve() or not path.is_file():
        raise HTTPException(404, "not found")
    return FileResponse(
        path,
        media_type=kept["media_type"],
        # `inline` so the browser opens it at the page instead of downloading it,
        # which is the entire point of the link.
        headers={"Content-Disposition": f'inline; filename="{kept["filename"]}"'},
    )


class SessionIn(BaseModel):
    minutes: int | None = Field(default=None, ge=1, le=600)
    # ISO date or datetime. Optional: the common case is "today", and the reason
    # it exists at all is Thursday's entry for Tuesday's museum trip.
    happened_on: str | None = Field(default=None, max_length=40)
    note: str | None = Field(default=None, max_length=500)


@app.post("/api/subjects/{unit_id}/week/{number}/session", status_code=201)
def route_log_session(
    unit_id: str, number: int, data: SessionIn, account: dict = Depends(session_of)
):
    """The adult records that a week was taught, and how long it took."""
    return product.log_session(account, unit_id, number, data.model_dump())


class ReviewOutcomeIn(BaseModel):
    outcome: Literal["independent", "prompted", "not_yet"]


@app.post("/api/subjects/{unit_id}/week/{number}/review")
def route_spaced_review(
    unit_id: str,
    number: int,
    data: ReviewOutcomeIn,
    account: dict = Depends(session_of),
):
    """Record the parent's oral-recall rating for a scheduled review."""
    return product.review_week(account, unit_id, number, data.outcome)


@app.patch("/api/sessions/{session_id}")
def route_amend_session(
    session_id: str, data: SessionIn, account: dict = Depends(session_of)
):
    return product.amend_session(
        account, session_id, data.model_dump(exclude_unset=True)
    )


@app.delete("/api/sessions/{session_id}")
def route_forget_session(session_id: str, account: dict = Depends(session_of)):
    return product.forget_session(account, session_id)


AUDIO = settings.AUDIO


@app.get("/api/subjects/{unit_id}/week/{number}/sheet")
def route_session_sheet(
    unit_id: str, number: int, account: dict = Depends(session_of)
):
    """The week on one page, for the table. No screen, no apparatus."""
    return HTMLResponse(product.session_sheet_for(account, unit_id, number))


@app.post("/api/subjects/{unit_id}/week/{number}/activity", status_code=202)
def route_activity(
    unit_id: str, number: int, account: dict = Depends(session_of)
):
    """Something to do with the hands, out of what is already in the house.

    The step that checks it against the safe list may refuse, and the task says
    so rather than saving an activity nobody checked.
    """
    return product.make_activity(account, unit_id, number)


@app.get("/api/subjects/{unit_id}/week/{number}/disputed")
def route_disputed(
    unit_id: str, number: int, account: dict = Depends(session_of)
):
    """What this week's guide marked as arguable, for choosing a debate from."""
    return product.disputed_in(account, unit_id, number)


class DebateIn(BaseModel):
    # Which of the disputed claims to argue. Left out, the first one — but the
    # choice is the adult's and the list above is what it is chosen from.
    claim: str | None = Field(default=None, max_length=400)


@app.post("/api/subjects/{unit_id}/week/{number}/debate", status_code=202)
def route_debate(
    unit_id: str, number: int, data: DebateIn,
    account: dict = Depends(session_of),
):
    """Two sides of something the material genuinely leaves open."""
    return product.debate_week(account, unit_id, number, data.claim)


@app.get("/api/subjects/{unit_id}/week/{number}/review")
def route_review_deck(
    unit_id: str, number: int, account: dict = Depends(session_of)
):
    """Cards for this week, with the earlier ones that come back with them."""
    return HTMLResponse(product.review_deck(account, unit_id, number))


class ReadAloudIn(BaseModel):
    # Which of the child's materials to read. The guide is the adult's and is
    # not offered: it carries the answers by design.
    part: str = Field(default="story", max_length=20)


@app.post("/api/subjects/{unit_id}/week/{number}/audio", status_code=202)
def route_read_aloud(
    unit_id: str, number: int, data: ReadAloudIn,
    account: dict = Depends(session_of),
):
    """Reads a week's material aloud. About a minute of work per story."""
    return product.read_week_aloud(account, unit_id, number, data.part)


@app.get("/api/audio/{note_id}")
def route_audio(note_id: str, account: dict = Depends(session_of)):
    """The audio of a note, once the family has been checked.

    The audio folder is not served statically anywhere, exactly like the
    uploads: this is the only way out of it.
    """
    kept = product.audio_file(account, note_id)
    return _audio_response(kept)


def _audio_response(kept: dict) -> FileResponse:
    path = (AUDIO / kept["path"]).resolve()
    # The stored name is ours and carries no separators, but resolving and
    # checking the parent costs nothing and closes the whole class.
    if path.parent != AUDIO.resolve() or not path.is_file():
        raise HTTPException(404, "not found")
    return FileResponse(
        path,
        media_type="audio/mpeg",
        # `inline`, and `Accept-Ranges` comes with FileResponse: a child who
        # stops halfway and comes back has to be able to seek.
        headers={"Content-Disposition": f'inline; filename="{path.name}"'},
    )


@app.post("/api/subjects/{unit_id}/timeline", status_code=202)
def route_build_timeline(unit_id: str, account: dict = Depends(session_of)):
    """Reads every source for dates. Only what the source says survives."""
    return product.build_timeline(account, unit_id)


@app.get("/api/subjects/{unit_id}/timeline")
def route_timeline(unit_id: str, account: dict = Depends(session_of)):
    return HTMLResponse(product.timeline_page(account, unit_id))


@app.get("/api/subjects/{unit_id}/map")
def route_subject_map(unit_id: str, account: dict = Depends(session_of)):
    """The course drawn on one page: units, weeks, and what builds on what.

    Served as an image and not as data the browser assembles, for the reason in
    ADR 002: the frontend never receives something it has to interpret. It also
    means the family can print it, which several of them will.
    """
    return Response(
        content=product.subject_map(account, unit_id),
        media_type="image/svg+xml",
        # Not cached: a week approved a minute ago has to show as approved.
        headers={"Cache-Control": "no-store"},
    )


class SuggestIn(BaseModel):
    # How many subjects to look for. Left out, it comes from how much material
    # there is — the square root over three, which for a channel's worth is
    # three. The override exists because the honest answer to "how many subjects
    # is this" depends on what you want to teach.
    groups: int | None = Field(default=None, ge=2, le=8)


@app.get("/api/suggestions")
def route_suggestions(account: dict = Depends(session_of)):
    """What the material already loaded could be taught as, from the last look."""
    return product.suggestions(account)


@app.post("/api/suggestions/{notebook_id}", status_code=202)
def route_suggest(
    notebook_id: str, data: SuggestIn, account: dict = Depends(session_of)
):
    """Looks again. It embeds every source and asks the model for names: a minute."""
    return product.suggest_subjects(account, notebook_id, data.groups)


class FamilyLessonIn(BaseModel):
    source: str = Field(max_length=120)
    children: list[str] = Field(min_length=2, max_length=8)
    objective: str | None = Field(default=None, max_length=300)


@app.get("/api/together")
def route_together(account: dict = Depends(session_of)):
    """Who could be taught together, and around what material."""
    return product.teach_together(account)


@app.get("/api/together/{notebook_id}/materials")
def route_shared_materials(notebook_id: str, account: dict = Depends(session_of)):
    """What is in the material these children share, to pick a sitting from."""
    return product.shared_materials(account, notebook_id)


@app.get("/api/together/lessons")
def route_family_lessons(account: dict = Depends(session_of)):
    return product.family_lessons(account)


@app.post("/api/together/lessons", status_code=202)
def route_create_family_lesson(
    data: FamilyLessonIn, account: dict = Depends(session_of)
):
    """One material, several children. The guide takes a couple of minutes."""
    return product.create_family_lesson(account, data.model_dump())


@app.get("/api/together/lessons/{lesson_id}")
def route_family_lesson(lesson_id: str, account: dict = Depends(session_of)):
    return product.family_lesson(account, lesson_id)


@app.post("/api/together/lessons/{lesson_id}/session", status_code=201)
def route_record_family_lesson(
    lesson_id: str, data: SessionIn, account: dict = Depends(session_of)
):
    """One sitting, one action, one session per child."""
    return product.record_family_lesson(account, lesson_id, data.model_dump())


class BreakIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    starts_on: str = Field(max_length=40)
    ends_on: str = Field(max_length=40)


@app.get("/api/breaks")
def route_breaks(account: dict = Depends(session_of)):
    """When the family is not teaching. Shared by every child, because families
    do not go on holiday from maths one subject at a time."""
    return product.breaks(account)


@app.post("/api/breaks", status_code=201)
def route_add_break(data: BreakIn, account: dict = Depends(session_of)):
    return product.add_break(account, data.model_dump())


@app.delete("/api/breaks/{break_id}")
def route_forget_break(break_id: str, account: dict = Depends(session_of)):
    return product.forget_break(account, break_id)


class RhythmIn(BaseModel):
    # 1 is Monday and 7 is Sunday, which is `isoweekday()`. An empty list means
    # "whenever we open it", which is what every subject did before this existed.
    days: list[int] | None = Field(default=None)
    starts_on: str | None = Field(default=None, max_length=40)


@app.put("/api/subjects/{unit_id}/rhythm")
def route_rhythm(
    unit_id: str, data: RhythmIn, account: dict = Depends(session_of)
):
    """Which days this subject is worked, and when they started it."""
    return product.set_rhythm(account, unit_id, data.model_dump(exclude_unset=True))


@app.post("/api/ask")
def route_ask(data: AskIn, account: dict = Depends(session_of)):
    """Answers about the material, with the source behind every claim.

    It takes seconds and not minutes — two calls to the model, not a batch — so
    it does not go through the task queue: it is settled inside the request.
    """
    return product.ask_about_material(account, data.text, data.subject)


@app.get("/api/tasks")
def route_tasks(account: dict = Depends(session_of)):
    return tasks.of_the_account(account)


@app.get("/api/quality")
def route_quality(unit: str | None = None, account: dict = Depends(session_of)):
    """How the material measures up, and what is worth a second look.

    Arithmetic over notes that already exist — no model, no embeddings — so it
    answers in the request rather than through a task.
    """
    return product.material_check(account, unit)


@app.post("/api/tasks/{task_id}/stop")
def route_stop_task(task_id: str, account: dict = Depends(session_of)):
    """Asks a task to stop, and answers with what that means for this one.

    Not `DELETE`, and the difference is the point: this does not remove the
    task, and for a running one it does not stop it now — it asks, and the step
    already in flight finishes first. The inherited job system has a `DELETE`
    that claims to cancel and does not, which is the whole reason this project
    kept saying it had no cancellation rather than shipping one that lied.
    """
    return product.stop_task(account, task_id)


@app.get("/api/tasks/{task_id}")
def route_task(task_id: str, account: dict = Depends(session_of)):
    task = tasks.find(validated(task_id), account)
    if not task:
        # The same 404 whether it does not exist or belongs to another family:
        # telling them apart would confirm it exists, and a task's title carries
        # the name of somebody else's subject.
        raise HTTPException(404, "that task does not exist")
    return task
BULLET = re.compile(r"^\s*[-*]\s+")
NUMBERED = re.compile(r"^\s*\d+[.)]\s+")


def markdown_to_html(text: str) -> str:
    out = []
    for line in product.normalise(text).split("\n"):
        clean = html.escape(line.rstrip())
        clean = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", clean)
        clean = re.sub(r"_(.+?)_", r"<em>\1</em>", clean)
        if not clean.strip():
            continue
        # A whole line in bold is a heading. Stories write theirs that way —
        # "**The Lion of Uruk**" — and as a paragraph it has no hierarchy:
        # anyone navigating by headings cannot find where the story starts.
        bold_only = re.fullmatch(r"<strong>([^<]+)</strong>:?", clean)
        if bold_only:
            out.append(f"<h2>{bold_only.group(1)}</h2>")
            continue
        if clean.startswith("#"):
            level = min(len(clean) - len(clean.lstrip("#")), 4)
            out.append(f"<h{level + 1}>{clean.lstrip('# ')}</h{level + 1}>")
        elif clean.lstrip().startswith("&gt;"):
            out.append(f"<blockquote>{clean.lstrip().removeprefix('&gt;').strip()}</blockquote>")
        elif BULLET.match(clean):
            out.append("<li>" + BULLET.sub("", clean) + "</li>")
        elif NUMBERED.match(clean):
            out.append("<li>" + NUMBERED.sub("", clean) + "</li>")
        else:
            out.append(f"<p>{clean}</p>")
    return "\n".join(out)


# What the child reads is in English, like the rest of the product.
#
# `student_profile.language` still exists in the schema and still travels to the
# model, so a family that needs another language is one column away. What no
# longer happens is the product deciding to be Spanish because a default said so:
# the product is English-native, and so is what the child sees.
CHILD_COPY = {
    "greeting": "Hi, {name}",
    "intro": "Here is what is ready for you.",
    "story_and_questions": "Story and questions",
    "story": "Story",
    "empty": "Nothing is ready for you yet. Check back soon.",
    "week": "Week {n}",
    "questions": "Let's see what you remember",
    "previous": "\u2190 Week {n}",
    "next": "Week {n} \u2192",
    "all_weeks": "All weeks",
    "listen": "Listen to it",
    "done": "I have finished this",
    "already_done": "Finished. Well done!",
}


def copy_for(student: dict) -> dict:
    """The child's copy. One language, same as the adult's panel."""
    return CHILD_COPY


PAGE = """<!doctype html>
<html lang="{language}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex, nofollow">
<title>{heading}</title>
<style>
 /* No external sources on purpose: loading them from a CDN would tell a third
    party about a child's visit, and the whole product rests on the data staying
    at home. The system serif is contrast enough against the body face. */
 :root {{
   --paper: #fbfaf7; --ink: #2b2b2b; --forest: #1e4d3b; --leaf: #3a7059;
   --muted: #5a6b66; --line: #e3e0d8; --tint: #edf3f0;
 }}
 html {{ color-scheme: light dark; }}
 * {{ box-sizing: border-box; }}
 body {{ font-family: -apple-system, system-ui, sans-serif; line-height: 1.7;
        max-width: 38rem; margin: 0 auto; padding: 1.5rem 1.25rem 5rem;
        color: var(--ink); background: var(--paper);
        /* A little larger than usual: a child reads it, sometimes on a tablet. */
        font-size: 1.08rem; }}
 h1, h2, h3, h4 {{ font-family: ui-serif, Georgia, "Times New Roman", serif;
                   color: var(--forest); line-height: 1.25; text-wrap: balance; }}
 h1 {{ font-size: 1.9rem; margin: .2rem 0 1.4rem; }}
 h2 {{ font-size: 1.35rem; margin-top: 2.4rem; }}
 h3, h4 {{ font-size: 1.1rem; color: var(--leaf); margin-top: 1.6rem; }}
 a {{ color: var(--forest); }}
 .greeting {{ color: var(--muted); font-size: .95rem; margin: 0; }}
 .label {{ color: var(--muted); font-size: .85rem; text-transform: uppercase;
              letter-spacing: .06em; margin: 0 0 .2rem; }}
 .cards {{ list-style: none; padding: 0; margin: 1rem 0 0;
           display: grid; gap: .7rem; grid-template-columns: repeat(auto-fill, minmax(9rem, 1fr)); }}
 .cards a {{ display: block; background: #fff; border: 1px solid var(--line);
             border-radius: 12px; padding: .9rem 1rem; text-decoration: none; }}
 .cards a:hover, .cards a:focus-visible {{ border-color: var(--leaf); background: var(--tint); }}
 .cards .n {{ font-family: ui-serif, Georgia, serif; font-size: 1.5rem; color: var(--forest); }}
 .cards .what {{ display: block; color: var(--muted); font-size: .9rem; }}
 .done {{ margin: 1.4rem 0 0; }}
 .done button {{ font: inherit; font-size: 1.05rem; cursor: pointer;
        background: var(--forest); color: var(--paper); border: 0;
        border-radius: 12px; padding: .8rem 1.4rem; width: 100%; }}
 .done button:hover {{ background: var(--leaf); }}
 .done p {{ margin: 0; padding: .8rem 1.4rem; text-align: center;
        border: 1px solid var(--leaf); border-radius: 12px; color: var(--forest);
        background: var(--tint); }}
 .part {{ background: #fff; border: 1px solid var(--line); border-radius: 14px;
          padding: 1.2rem 1.4rem; margin: 1.4rem 0; }}
 .part > :first-child {{ margin-top: 0; }}
 ol.questions {{ padding-left: 1.2rem; }}
 ol.questions li {{ margin: .9rem 0; }}
 .steps {{ display: flex; gap: 1rem; justify-content: space-between;
           margin-top: 2.5rem; padding-top: 1.2rem; border-top: 1px solid var(--line);
           font-size: .95rem; }}
 .steps a {{ text-decoration: none; }}
 .steps a:hover {{ text-decoration: underline; }}
 .empty {{ color: var(--muted); }}
 :focus-visible {{ outline: 2px solid var(--forest); outline-offset: 3px; border-radius: 6px; }}
 @media (prefers-reduced-motion: no-preference) {{ a {{ transition: background-color .15s, border-color .15s; }} }}
 /* If the system is in dark mode, so is this page: a child opening their link
    at night on the tablet should not be handed a sheet of full daylight.
    It goes at the END on purpose. The rules above set `background: #fff` at the
    same specificity, and at equal specificity the last one wins. Placed before,
    the card stayed white with near-white text on it: illegible, and in a
    screenshot it just looks like an odd grey. */
 @media (prefers-color-scheme: dark) {{
   :root {{
     --paper: #14161a; --ink: #e8e6e1; --forest: #a9d6bd; --leaf: #6fb392;
     --muted: #9aa5a1; --line: #2b2f36; --tint: #1c2f27;
   }}
   .cards a, .part {{ background: #1b1e23; }}
 }}
 .listen {{ display: flex; align-items: center; gap: .75rem; flex-wrap: wrap;
            margin: 0 0 1.1rem; }}
 .listen audio {{ height: 2.2rem; max-width: 100%; }}
 .listen span {{ color: var(--muted); font-size: .92rem; }}
 @media (prefers-color-scheme: dark) {{
 }}
</style></head><body>{body}</body></html>"""


def _student_by_token(token: str) -> dict:
    if not re.fullmatch(r"[A-Za-z0-9_-]{20,64}", token):
        raise HTTPException(404, "not found")
    students = run(f'SELECT * FROM student_profile WHERE access_token = "{escaped(token)}";')
    if not students:
        raise HTTPException(404, "not found")
    return students[0]


def _weeks_ready(unit_id: str) -> list[dict]:
    """The weeks the child may see: approved and with material."""
    weeks = run(
        "SELECT *, story_note.content AS story, quiz_note.content AS quiz, "
        "narration_note.content AS narration, guide_note.content AS guide "
        f"FROM curriculum_week WHERE unit = {unit_id} "
        "AND approved = true ORDER BY week;"
    )
    return [
        s
        for s in weeks
        if s.get("story") or s.get("quiz") or s.get("narration") or s.get("guide")
    ]


def _listen(token: str, note_id: str, txt: dict) -> str:
    """A play button, when the material has been read aloud.

    Nothing when it has not: a player with no file is a promise the page cannot
    keep, and this reader is exactly the one who cannot work out why it did
    nothing.

    The audio is served through the child's own token and not the adult's
    session — this page has no account behind it, and it is the whole reason the
    link is shaped this way. The token travels in the audio's address because an
    `<audio>` element sends nothing else that could say whose page it is on.
    """
    if not note_id:
        return ""
    found = product.spoken(note_id)
    if not found:
        return ""
    minutes, seconds = divmod(int(found.get("seconds") or 0), 60)
    source = f"/learn/audio/{note_id}?token={token}"
    return (
        "<p class='listen'>"
        f"<audio controls preload='none' src='{html.escape(source)}'>"
        "</audio>"
        f"<span>{html.escape(txt['listen'])} · {minutes}:{seconds:02d}</span></p>"
    )


@app.get("/learn/audio/{note_id}")
def child_audio(note_id: str, token: str | None = None):
    """The audio, for the child whose link is in use, and nobody else's.

    The check is the page's own: the token has to be a live link, and the note
    has to be the material of an **approved** week of *that* child. It used to
    ask only whether some child anywhere had a live link, and never read the
    token at all, so any browser with a note id could play any family's
    recording. A missing token, a dead one and somebody else's note all answer
    the same 404.
    """
    student = _student_by_token(token or "")
    identifier = validated(note_id)
    columns = " OR ".join(
        f"{c} = {identifier}" for c in ("story_note", "quiz_note", "narration_note")
    )
    reachable = run(
        f"SELECT id FROM curriculum_week WHERE ({columns}) AND approved = true "
        f"AND unit.student_profile = {record_id(str(student['id']))} LIMIT 1;"
    )
    if not reachable:
        raise HTTPException(404, "not found")
    kept = product.spoken(identifier)
    if not kept:
        raise HTTPException(404, "not found")
    return _audio_response(kept)


def _page(student: dict, body: str) -> HTMLResponse:
    return HTMLResponse(
        PAGE.format(
            heading=f"eSchooling — {html.escape(student['name'])}",
            body=body,
            language="en",
        )
    )


@app.get("/learn/{token}", response_class=HTMLResponse)
def child_view(token: str):
    """The child's front page: their subjects and their weeks, to choose from.

    This used to dump all eight weeks in a row onto an endless page, and a child
    has no way of finding what they are meant to do today in that. Now it is an
    index and each week opens on its own.

    No links to administration, no listing of sources, no settings.
    """
    student = _student_by_token(token)
    txt = copy_for(student)
    parts = [
        f"<h1>{html.escape(txt['greeting'].format(name=student['name']))}</h1>",
        f"<p class='greeting'>{html.escape(txt['intro'])}</p>",
    ]

    has_anything = False
    for unit in run(
        f"SELECT * FROM curriculum_unit WHERE student_profile = {student['id']};"
    ):
        weeks = _weeks_ready(str(unit["id"]))
        if not weeks:
            continue
        has_anything = True
        parts.append(f"<h2>{html.escape(unit['subject'])}</h2>")
        cards = []
        for week in weeks:
            has = (
                txt["story_and_questions"]
                if week.get("quiz") or week.get("narration")
                else txt["story"]
            )
            cards.append(
                f"<li><a href='/learn/{html.escape(token)}"
                f"/{str(unit['id']).split(':')[-1]}/{week['week']}'>"
                f"<span class='n'>{week['week']}</span>"
                f"<span class='what'>{has}</span></a></li>"
            )
        parts.append(f"<ul class='cards'>{''.join(cards)}</ul>")

    if not has_anything:
        parts.append(f"<p class='empty'>{html.escape(txt['empty'])}</p>")
    return _page(student, "\n".join(parts))


@app.get("/learn/{token}/{unit}/{number}", response_class=HTMLResponse)
def child_view_week(token: str, unit: str, number: int):
    """One week, on its own. With its story, its questions and where to go next."""
    student = _student_by_token(token)
    units = run(
        f"SELECT * FROM curriculum_unit WHERE student_profile = {student['id']} "
        f"AND id = {validated('curriculum_unit:' + unit)};"
    )
    if not units:
        raise HTTPException(404, "not found")

    weeks = _weeks_ready(str(units[0]["id"]))
    current = next((s for s in weeks if s["week"] == number), None)
    if not current:
        raise HTTPException(404, "not found")

    position = weeks.index(current)
    base = f"/learn/{html.escape(token)}/{unit}"

    # One h1 per page, and it should say where you are. "Week 3" is what orients
    # a child; the subject name goes above it, small.
    txt = copy_for(student)
    parts = [
        f"<p class='label'>{html.escape(units[0]['subject'])}</p>",
        f"<h1>{html.escape(txt['week'].format(n=current['week']))}</h1>",
    ]

    if current.get("story"):
        parts.append(
            "<div class='part'>"
            + _listen(token, str(current.get("story_note") or ""), txt)
            + markdown_to_html(current["story"])
            + "</div>"
        )
    if current.get("quiz"):
        parts.append(
            f"<div class='part'><h2>{html.escape(txt['questions'])}</h2>"
            + markdown_to_html(without_answer_key(current["quiz"]))
            + "</div>"
        )
    if current.get("narration"):
        # Same guard as the quiz, and for the same reason: the narration ends
        # with what the adult should listen for, which is a list of what the
        # child is supposed to say.
        # No heading added here, unlike the quiz: the narration carries its own
        # ("Tell it back"), the same way the story carries its title.
        parts.append(
            "<div class='part'>"
            + markdown_to_html(without_answer_key(current["narration"]))
            + "</div>"
        )
    # With no material of their own, it falls back to the adult's guide,
    # filtered. Worse — it is written for another reader — but better than an
    # empty page.
    if (
        not current.get("story")
        and not current.get("quiz")
        and not current.get("narration")
        and current.get("guide")
    ):
        parts.append(
            f"<div class='part'>{markdown_to_html(for_the_child(current['guide']))}</div>"
        )

    # The one thing the child can write. A plain form and not a fetch: this page
    # has no JavaScript at all, and a button that silently does nothing when a
    # script fails to load is worse on a child's tablet than on anything else.
    done = sessions.child_marked(str(current["id"]), str(student["id"]))
    if done:
        parts.append(f"<div class='done'><p>{html.escape(txt['already_done'])}</p></div>")
    else:
        parts.append(
            f"<form class='done' method='post' action='{base}/{current['week']}/done'>"
            f"<button type='submit'>{html.escape(txt['done'])}</button></form>"
        )

    steps = [
        f"<a href='{base}/{weeks[position - 1]['week']}'>"
        f"{html.escape(txt['previous'].format(n=weeks[position - 1]['week']))}</a>"
        if position > 0
        else "<span></span>",
        f"<a href='/learn/{html.escape(token)}'>{html.escape(txt['all_weeks'])}</a>",
        f"<a href='{base}/{weeks[position + 1]['week']}'>"
        f"{html.escape(txt['next'].format(n=weeks[position + 1]['week']))}</a>"
        if position < len(weeks) - 1
        else "<span></span>",
    ]
    parts.append(f"<nav class='steps'>{''.join(steps)}</nav>")
    return _page(student, "\n".join(parts))


@app.post("/learn/{token}/{unit}/{number}/done")
def child_marks_done(token: str, unit: str, number: int):
    """The child says they have done this week.

    Everything worth refusing is refused inside `sessions.mark_done`: the week
    has to be theirs and approved, and a week that is not theirs answers the same
    404 as one that does not exist.

    It answers with a redirect and not a body because the caller is a form on a
    page with no JavaScript, and 303 is what sends the browser back with a GET
    so a reload does not mark it twice.
    """
    student = _student_by_token(token)
    sessions.mark_done(student, unit, number)
    return RedirectResponse(f"/learn/{token}/{unit}/{number}", status_code=303)


@app.get("/health")
def health():
    return {"status": "ok"}


if __name__ == "__main__":
    import uvicorn

    # Loopback and 5056 by default, which is what it always was. In a container
    # ESCHOOLING_HOST has to be 0.0.0.0 or nothing outside reaches it.
    uvicorn.run(app, host=settings.HOST, port=settings.PORT)
