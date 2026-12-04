# 034 — Serving the app to the internet

**Date:** 2026-09-14 · **Status:** accepted · **Stage:** 2B and 2C of the hosting, English and models plan

## Context

[ADR 032](032-remote-access-through-a-cloudflare-worker.md) put a Cloudflare Worker and Cloudflare Access in front of the stack, precisely because the application behind them was not ready for strangers. It had been written for a laptop on a trusted network, and reading it with the internet in mind found eight gaps:

1. **Anyone could sign up**, and `POST /api/auth/register` answered 409 for a taken email, so it also listed who has an account, one guess at a time.
2. **Nothing limited sign-in attempts.** Each one runs PBKDF2 at 240,000 iterations, about a fifth of a second of CPU, in the one BFF process.
3. **`/docs` and `/openapi.json` were served**, a map of every route.
4. **Database errors went back to the client**, trimmed to 300 characters.
5. **Nothing stopped a page on another site** from posting to the BFF.
6. **The child's audio route never read its token.** It checked that the note belonged to an approved week of *some* child with a live link, so any browser with a note id could play any family's recording.
7. **Uploads did not fit the edge.** The UI sent every chosen file in one request, the BFF accepted 500 MB recordings, and the Cloudflare Free plan cuts any body over 100 MB by closing the connection, with no answer the product could explain.
8. **Addresses were compiled for the laptop.** The UI called `http://localhost:5056`, and `account.py` built reset links on `http://localhost:3001` unless told otherwise.

## Decision

Close each gap in the app, behind settings whose defaults keep the laptop exactly as it was, and let the LIVE stack switch them on in `.env.live`. Two fixes are not switches, because they correct behaviour that was wrong everywhere: the audio route and the error messages.

### What is enforced where

| Concern | Edge (Worker and Access, ADR 032 and lane L) | App (this decision) |
|---|---|---|
| Who may reach the site at all | Access: email one-time PIN, "Emails" policy, all traffic | Nothing new: the app still has its own accounts |
| Did a request come through the edge | Adds `X-Eschooling-Edge-Secret`, drops client copies | With `ESCHOOLING_EDGE_SECRET` set, anything without the matching secret gets 403, except `/health` |
| Client address | Sets `X-Eschooling-Client-IP` from `CF-Connecting-IP` | Believes it only when the edge secret matches; otherwise the socket peer |
| Guessing passwords | Nothing | Per-address limit and per-account backoff, 429 with `Retry-After` |
| Sign-up | Nothing | `ESCHOOLING_SIGNUP_OPEN=false`: 403 before any query or hash |
| Cross-site requests | Nothing | State-changing requests with a foreign `Origin` get 403 |
| API map | Nothing | `ESCHOOLING_API_DOCS=false`: the three paths do not exist |
| Upload size | Cuts bodies over 100 MB without an answer | `ESCHOOLING_MAX_UPLOAD_MB` refused as the body arrives; the UI checks first and sends one file per request |
| Security headers (CSP, HSTS, frame options) | Set by the Worker | None sent, so none can contradict the Worker's; the only header of that family is `Cache-Control: no-store` on the course map |
| TLS | Terminated by Cloudflare | Refuses to start with an https public URL and a cookie without `Secure` |

The checks run as plain ASGI middleware in `e-schooling/server/gate.py`, added by `gate.protect()` from the inside out: the error sanitiser, the upload cap, CORS, the origin check, and the edge gate outermost, so that without the secret nothing else runs at all. The sanitiser and the upload cap sit inside CORS because a 500 or a 413 that a cross-origin page cannot read looks like a dead server.

### The settings

Validated when `settings.py` is imported: a value that is not a yes or no, a number out of its range, or an edge secret that cannot travel in a header stops the process with the variable named, and never echoes the secret.

| Variable | Laptop default | LIVE | Range or form |
|---|---|---|---|
| `ESCHOOLING_SIGNUP_OPEN` | `true` | `false` | true or false |
| `ESCHOOLING_EDGE_SECRET` | unset | long random, same as the Worker's `EDGE_SHARED_SECRET` | 8 or more printable ASCII characters, no spaces |
| `ESCHOOLING_LOGIN_ATTEMPTS` | `10` | `5` | 1 to 1000 |
| `ESCHOOLING_LOGIN_WINDOW_SECONDS` | `900` | `900` | 60 to 86400 |
| `ESCHOOLING_API_DOCS` | `true` | `false` | true or false |
| `ESCHOOLING_MAX_UPLOAD_MB` | unset: 60 MB per document, 500 MB per recording | `95` | 1 to 500; lowers the per-kind caps, never raises them |
| `ESCHOOLING_PUBLIC_URL` | `http://localhost:5056` | `https://eschooling.eschooling-edge.workers.dev` | an http or https address; https requires `ESCHOOLING_COOKIE_SECURE=true` |
| `NEXT_PUBLIC_ESCHOOLING_API` (plataforma build) | `http://localhost:5056` | `same-origin` | `same-origin` means relative `/api/...` calls |
| `ESCHOOLING_DEV_PROXY` (`next dev` only) | unset | not used | `1` forwards `/api/*` and `/learn/*` to `localhost:5056` |

### Sign-in throttling, and why memory is enough

`e-schooling/server/throttle.py` keeps two counts:

- **Per client address:** `ESCHOOLING_LOGIN_ATTEMPTS` failed sign-ins per `ESCHOOLING_LOGIN_WINDOW_SECONDS`. It stops one machine trying many passwords.
- **Per account:** three free failures, then a wait of 1 second that doubles with each failure, capped at 5 minutes and forgotten after a quiet day or a correct password. It stops many machines trying one account. The cap is also the most a stranger can lock a family out for by guessing at their address, which is why it is minutes and not hours.

**An attempt counts when it is admitted, not when it fails.** The check runs before the database and before the hash, and a correct password takes its count back. Counting only finished failures would let a burst of simultaneous requests all pass the check and all spend their fifth of a second.

**In memory is acceptable because the BFF is exactly one process.** `tasks.py` already depends on that: its queue lives in the process, and `rescue_orphans()` would mark a second process's work as failed. A restart forgets the counts, which gives an attacker one fresh window per restart, behind Access, on a machine that restarts rarely. A table would survive restarts and add a write to every failed sign-in, to defend against an attacker who can restart the service. The counts are bounded (10,000 addresses and 10,000 accounts, least recently seen forgotten first), so made-up emails cannot grow them without limit.

An unknown email is checked against a decoy hash, so a wrong sign-in takes as long whether or not the account exists.

### Sign-up that does not say who is registered

With sign-up open, a taken email now gets the same 200 and the same body as a new one, and the password is hashed on both paths. **Register no longer signs anyone in**: a session cookie on only one of the two answers would be the same leak moved into a header. The product signs in straight after, with the password just chosen, so a family creating an account still lands on their first screen.

What is left is inherent to open sign-up without email verification: whoever registers an address and then cannot sign in with the password they chose learns that the address was taken. That second step goes through the sign-in throttle and leaves an account behind for every address that was free, so enumeration is now slow and noisy instead of a loop of 409s. The small timing difference left, a few database writes next to a fifth of a second of hashing, is not worth hiding. On the internet sign-up is closed anyway.

### Uploads

- **95 MB on the internet.** The Free plan cuts bodies over 100 MB; 95 MiB plus the multipart framing is about 99.6 million bytes, under the limit however Cloudflare counts a megabyte.
- **The UI checks before sending.** `GET /api/auth/config` reports the effective limit for a document and for a recording, and the upload form names any file over its limit as soon as it is chosen. That file is never sent.
- **One file per request**, sent with `XMLHttpRequest` for per-file progress, each with its own answer and its own task. A partial failure leaves only the unsent files chosen.
- **The BFF checks twice.** `gate.UploadLimit` refuses a body over the cap plus 64 KiB of framing before FastAPI spools it to disk, at once when `Content-Length` declares it and while it streams otherwise. The route then holds each file to the lower of its kind's cap and the hard cap, and deletes every staged file of a request that fails.

### Errors

An unexpected exception answers 500 with `something went wrong on the server (reference 1a2b3c4d)` and a `reference` field. The log line names the reference, the method and the route template, never the raw path, which can carry a child's token or a reset token, followed by the traceback. Answers the product means to give, such as `wrong email or password` or `not found`, are `HTTPException`s and pass unchanged.

### One origin for the UI

Built with `NEXT_PUBLIC_ESCHOOLING_API=same-origin`, the product calls `/api/...` relative to its own origin, and the Worker routes those paths to the BFF. The session cookie stays host-only and first-party. Document links (`/api/material/{id}/file#page=47`) and the child's pages and audio (`/learn/...`) were already site-relative, built by the BFF, so they work unchanged; on the laptop's split origins they still need `ESCHOOLING_DEV_PROXY=1` under `next dev`. A same-origin build carries no `localhost:5056` in its browser bundle or standalone output.

### Links

The child's link is `ESCHOOLING_PUBLIC_URL` + `/learn/<token>`, read from `settings` whenever it is built. The reset link printed by `account.py --reset` is built by `recover.link()` on `settings.WEB_URL`, which is the public URL itself, except when the public URL is the BFF's own loopback port (`localhost:5056` or `127.0.0.1:5056`, the laptop's default). That port serves no pages, so the link keeps pointing at the product on `:3001`, as it always did. `--web` still overrides it.

### The child's audio

`/learn/audio/{note_id}?token=<token>` requires the token to be a live link and the note to be the material of an approved week of that child. A missing or dead token and another child's note all answer the same 404. The week page puts the child's token in the player's address.

## Consequences

- **The LIVE stack must set the variables above**, and the BFF refuses to start with an https public URL unless `ESCHOOLING_COOKIE_SECURE=true`. The Worker's `EDGE_SHARED_SECRET` and `ESCHOOLING_EDGE_SECRET` must be the same value.
- **Anything inside the LIVE stack that calls the BFF, other than `/health`, needs the secret.** Today that is nothing: the health checks and `doctor.py` use `/health`.
- **On the laptop nothing changes** unless a variable is set, with three deliberate exceptions that were wrong everywhere: database errors are no longer echoed, the audio route checks its token, and register answers a taken email like a new one and no longer signs in.
- **Scripts that register accounts over HTTP** must sign in afterwards to get a session. None in the repository did.
- **Tokens still travel in addresses.** The child's token is in `/learn/<token>` and now also in the audio's query string, and uvicorn's access log prints both. The sanitiser keeps them out of its own error lines; the access log is a deployment choice.

## Deferred

- **Hashing child tokens.** `student_profile.access_token` is stored in the clear, unlike sessions and reset tokens. Hashing it means looking children up by digest and showing the link only when it is issued, which changes the children screen.
- **Email verification**, and with it an open sign-up that does not reveal taken addresses at all. Blocked on the legal work already in the roadmap.
- **CAPTCHA.** Access already puts an email PIN in front of everything, and the throttle bounds guessing behind it. A CAPTCHA would matter for a second entrance without Access, such as the children's Worker ADR 032 describes.
- **Throttling sign-up itself.** Open sign-up hashes a password per request with no limit; it is closed on the internet, and the laptop is on loopback.
- **Doctor checks for exposure**, such as an https public URL without an edge secret, come after the models lane (3A) merges its changes to `doctor.py`.
