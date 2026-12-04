# 035 — The LIVE stack: its own project, built from `main`, reached only through the tunnel

**Date:** 2026-09-14 · **Status:** accepted, integration pending · **Stage:** 2D of the hosting, English and models plan

## Context

ADR 032 put a Cloudflare Worker, Access and a tunnel in front of the owner's PC. Something has to sit behind that tunnel: the stack the evaluator uses. It runs on the same Windows laptop as DEV, which is where the owner develops every day. Six facts shaped it:

1. **DEV is built to be changed.** `docker-compose.eschooling.yml` bind-mounts the checkout into the containers, so a saved file is live code, and it keeps its database in `./surreal_data` and its backups in `./backups`. That is right for development and wrong for anything someone else relies on.
2. **Compose keys everything by project name.** Two stacks under one name recreate each other's containers. Two SurrealDB processes on one RocksDB folder corrupt it, possibly silently (runbook 22, §7).
3. **The automatic backup prunes its own folder** down to the newest 4 verified copies (`e-schooling/server/keeping.py`). Two stacks sharing a folder would delete each other's history.
4. **Docker Desktop's firewall rule admits inbound traffic on Public networks**, so a published port is a door on every public Wi-Fi.
5. **Compose takes variables from the shell it runs in.** A shell variable beats the same variable in `--env-file`, and compose also fills `${NAME:-default}` and valueless environment keys from the shell. Measured while building this: with `SURREAL_PASSWORD=root` in the shell, the resolved LIVE database password was `root`; with `ESCHOOLING_SIGNUP_OPEN=true` in the shell and no such line in the env file, LIVE's sign-up resolved to open.
6. **On Docker Desktop, every container reaches the PC** through `host.docker.internal`, services bound to 127.0.0.1 included (that is how the stacks reach Ollama). A Docker network does not change that.

## Decision

### A separate compose project, sharing nothing with DEV

`docker-compose.live.yml`, project `eschooling-live`:

- **Named volumes** `live-surreal` and `live-data` instead of the checkout's folders, so no path on disk can be mounted by both stacks.
- **The volumes are scoped to the project** (`eschooling-live_live-surreal`) rather than given a fixed name. The same file run under another project name, like the stage 2D smoke test under `eschooling-livetest`, gets empty volumes of its own instead of a second database process on LIVE's.
- **Its own backups folder**, `ESCHOOLING_LIVE_BACKUPS_DIR`, a full path outside every checkout, mounted at `/backups` in the BFF only, so each stack's automatic backup rotates only its own copies.
- **Pre-deploy backups in a subfolder**, `pre-deploy`, which the automatic backup does not count. Frequent deploys therefore never push the weekly history out. The deploy script keeps the newest 5, pruning with `keeping.prune()` and its guard that never deletes the last good copy.

### No published ports; the tunnel on its own network

- **No service publishes a port.** The only way in is `cloudflared`, which dials out. `docker-compose.live.debug.yml` publishes the UI and the BFF on `127.0.0.1` for a throwaway copy of the stack. It is never part of a deploy, and never used on `eschooling-live` itself, because a compose command typed by hand skips the deploy script's guards. It names its own project, `eschooling-livetest`, so a command that forgets `-p` reaches the copy, and its own volumes, because `-p` beats a file's `name:`: even a mistaken `-p eschooling-live` next to it points `down -v` at the throwaway volumes, never at LIVE's data.
- **Two networks:** `backend` (surrealdb, api, worker, bff) and `edge` (cloudflared, plataforma, bff). The tunnel shares a network only with what the Worker routes to. From `edge`, `api` and `surrealdb` do not even resolve, which the deploy's smoke step checks on every deploy.
- **Neither network is `internal`.** The API, its command worker and the BFF call hosted model providers and the host's Ollama, and cloudflared must reach Cloudflare.
- **`cloudflared` cannot reach the PC by name** (fact 6). Its `extra_hosts` point `host.docker.internal` and `gateway.docker.internal` at 192.0.2.1, a documentation address (TEST-NET-1) that routes nowhere, and cloudflared, a Go binary built without cgo, reads `/etc/hosts` before DNS. Not 127.0.0.1, which inside that container is cloudflared itself, metrics included. The API and the BFF keep the real name, for Ollama.
- **What that does not cover:** the gateway's own IP address stays reachable from `cloudflared`, and binding a service to 127.0.0.1 on Windows does not hide it from containers. What keeps DEV's ports and Ollama out of the tunnel is that the Workers VPC services name only `bff` and `plataforma`, so the real control is the Cloudflare account that can change them, which needs two-factor authentication. The deploy's preflight warns when Ollama listens on every interface, which is a separate, LAN exposure (runbook 22, §3.1).
- **Workers VPC names the containers `bff` and `plataforma`**, which cloudflared resolves through Docker's DNS on `edge`. Dotted aliases (`bff.eschooling-live.internal`) are there in case Cloudflare refuses a single-label hostname.
- **Each service gets only the variables its file lists.** The tunnel token reaches `cloudflared` alone. A stolen token lets anyone attach a rogue connector that Cloudflare would route real traffic to, so it must not sit in the BFF's environment.

### A command worker, on the backend only

Found on 14 September 2026: every page, document or transcript added from the product waited five minutes and failed with a 500, "did not complete within 300 seconds". Ingestion calls the legacy `POST /api/sources` with `async_processing=false`, and that path (`_create_source_sync_path` in `api/routers/sources.py`) does not process the source in the request: `execute_command_sync` submits a `process_source` command and waits up to 300 seconds for a `surreal-commands` worker to run it. Neither stack ran one, and DEV's compose file said eSchooling did not need one. Starting `surreal-commands-worker --import-modules commands` inside the api container of a throwaway LIVE-shaped stack ran the pending command at once, and the page was read.

- **Both stacks run a `worker` service:** the API's image, never built by the worker itself (two builds of one tag race), running the command of upstream's `make worker-start` without `uv`. It starts once `api` is healthy, because the API applies the migrations.
- **In LIVE it is on `backend` only.** It serves nothing: it reads the database and the uploads in `live-data`, and calls the models. Its environment is the database anchor and nothing else, which carries `OPEN_NOTEBOOK_ENCRYPTION_KEY` for the stored model credentials. It never gets the tunnel token or the edge secret.
- **Its health check is the process itself.** It has no port, and the image has no `pgrep` or `ps`, so `grep` looks for `[s]urreal-commands-worker` in `/proc/*/cmdline`. The bracket keeps the pattern from matching the shell and the `grep` that run the check.
- **The deploy starts it and waits for it** with the other app services. A rollback to a commit from before the worker starts the four services that commit defines, and says that adding material fails in that version.
- **It does not reload when the code changes.** In DEV, restart it after editing `commands/` or `open_notebook/`. When `provider.py` asks for `api` to be restarted, restart the worker too: it runs the embeddings, and Esperanto caches model instances in its process just as in the API's.

### A production image, and images pinned where they are not ours

- **The Python image gains a `production` target**, the same dependencies without the dev group (no pytest, ruff or mypy) and without uv. The `transcribe` extra stays. The last stage is still `runtime`, so DEV's build without `--target` is unchanged: DEV's compose service hashes were identical before and after.
- **`.dockerignore` matches at any depth.** Docker anchors a pattern without `**/` at the root of the context: `.env` kept out `./.env` and let `plataforma/.env.local` in, and `*.local.json` let `e-schooling/model-overrides.local.json` in. LIVE builds from a worktree where the owner also runs `npm ci` and Wrangler, so every `.env*`, `data`, `backups` and `node_modules` is excluded at any depth. Checked with canary files: the first build still let `edge/wrangler.live.jsonc` in, so the whole `edge/` folder, which no image runs, is excluded too, and then no canary reached either image.
- **SurrealDB is pinned to `v2.6.5` by digest**, the release DEV's `v2` tag resolved to (same digest). **cloudflared is pinned to `2026.9.0` by digest**, the host's version. A pull can never move LIVE's database engine or connector.
- **`pull_policy: never`** on our own images: `eschooling-python` exists only on this PC, and a registry must never supply an image under that name.
- Every service has a health check, `restart: unless-stopped`, JSON log rotation (5 × 10 MB) and `no-new-privileges`. SurrealDB gets 60 seconds to stop, because a SIGKILL during a RocksDB flush is how a routine deploy damages a database.

### Deploys from a `main` worktree, tagged with the commit

`scripts/deploy-live.ps1` is the only way LIVE changes:

- **A detached worktree of `main`** in `<home>\Documents\GitHub\e-schooling-live`, never the main checkout, where DEV's bind mount would pick up `main`'s code. The script refuses a dirty worktree, one with a branch checked out, or the main checkout.
- **Images tagged with the 12-character commit SHA.** Every deploy leaves its images behind, so a rollback is starting the previous pair again (`-Rollback <tag>`), with the compose file of that commit, and no build.
- **Preflight before any change:**
  - the env file, checked by name only, plus a byte order mark, UTF-16, a missing final newline and glued lines (the traps of document 20);
  - LIVE's secrets differing from DEV's `.env`;
  - storage shared between the stacks, in both directions: no LIVE volume in a DEV container, and no LIVE folder equal to, inside or around a folder a DEV container binds, or inside a checkout. Docker Desktop's `/run/desktop/mnt/host/c/...` form of a bind source is read as `C:\...`, and the backups folder must be a full path;
  - a LIVE database whose bff is not running, which could not be backed up;
  - the git remote and the GitHub account.
- **The shell cannot leak into LIVE** (fact 5). While compose runs, the script removes from its own environment, and restores afterwards: every variable the compose files reference, whether interpolated or a valueless key; every key of the env file; and every name the hiding rule matches (the prefixes `ESCHOOLING_`, `SURREAL_`, `OPEN_NOTEBOOK_`, `OLLAMA_`, `GROQ_`, `DEEPINFRA_`, `CLOUDFLARE_`, `TUNNEL_`, and `COMPOSE_PROFILES`). Its preflight names, never prints, the variables it will hide. `test_live_stack.py` checks that the hiding rule alone covers every variable the LIVE compose files reference.
- **Nobody reaches code that has not passed its checks.** LIVE keeps serving during the build. Then the script stops a running `cloudflared`, backs up, replaces `surrealdb`, `api`, `worker`, `bff` and `plataforma`, waits for their health, runs `migrate.py`, `transformations.py`, the doctor and the smoke check, and only then starts the tunnel again, or creates it on a first deploy. `-Rollback` follows the same order.
- **A stopped tunnel stays stopped, unless `-OpenTunnel`.** After a failed deploy the stopped tunnel looks exactly like the kill switch, and the script cannot tell them apart, so by default it never reopens one. `-OpenTunnel` says it may: the tunnel is started at the end of a deploy or rollback whose checks all pass. The advice printed after a failure carries the switch only when that deploy had closed a running tunnel.
- **What a failure leaves depends on where it happens.** Before the tunnel closes, LIVE is untouched. Between the tunnel closing and the smoke check passing, the tunnel stays closed and the script prints the rollback to the tag LIVE ran before; after a failed `-Rollback`, that is the tag the rollback started from, named as such. Once the smoke check has passed, a failure is the tunnel's alone, typically Cloudflare unreachable from this network: the new version stays deployed, the script says not to roll back, because the database is already migrated for it, and to open the tunnel once Cloudflare is reachable.
- **The backup is taken with the tunnel closed**, right before the containers are replaced, so it holds everything written until the switch, and a failed backup stops the deploy. A LIVE database whose bff is not running stops it too, unless `-SkipBackup` says to rely on the newest automatic backup.
- **The schema and the prompts follow the code.** The BFF does not apply eSchooling's migrations on start, so the deploy runs `migrate.py` (blocking) and `transformations.py` (reported). Without that, a `main` with a new migration would run against the old schema.
- **The doctor is reported, not blocking**, because it fails on a new database before models exist. The smoke step is blocking.
- `-DryRun` runs the read-only checks and prints every command.

### Secrets generated on the host

`scripts/new-live-env.ps1` writes `.env.live` outside the repository with fresh random values from the operating system's generator (URL-safe base64, so neither the env parser nor interpolation can misread them). It never prints them, never overwrites a file, refuses a path inside a repository, and writes UTF-8 without BOM with a final newline. The tunnel token is left empty for the owner to paste. The edge secret goes to the Worker piped straight from that file into `wrangler secret put`, never shown and never on the clipboard. The compose file uses `${VAR:?message}` for every secret and for the tag, so a missing one stops compose before anything starts; the edge flags default to their closed values (sign-up off, docs off, secure cookie).

### No child token in the logs

A child's link is a path, `/learn/<token>`, and a password-reset link carries its token in the query (`/reset?t=<token>`). Anything that writes request URLs can hand out a child's view or an account.

- **LIVE's BFF runs with uvicorn's access log off.** Docker keeps container logs on disk (5 × 10 MB per service here). The compose command is the `__main__` block of `app.py` with `access_log=False`, because `app.py` belongs to the server lane and DEV keeps its log. Errors and the application's own messages are still logged.
- **The Worker keeps Workers Logs, without invocation logs**, which store every request's URL (`observability.logs.invocation_logs: false` in `edge/wrangler.jsonc`, which `wrangler.live.jsonc` copies). The Worker never writes a log line itself, so what Workers Logs can still record is an uncaught exception. `wrangler tail` shows requests live to whoever runs it, and stores nothing.
- The legacy API keeps its access log: it is unreachable from the edge, and its paths carry record ids, not tokens. `cloudflared` logs request URLs only at debug level, and runs at info.

### Security headers at the edge

The Worker adds HSTS, `nosniff`, `strict-origin-when-cross-origin`, `X-Frame-Options: DENY`, a CSP of `frame-ancestors 'none'` and a Permissions-Policy without camera, microphone, geolocation, payment or USB to every response, the offline page included. The CSP forbids framing and nothing else: Next.js inlines bootstrap scripts that change with every build, the child's pages use an inline `<style>`, and the UI opens documents as `blob:` URLs that inherit the policy. A stricter policy has to come from the app, with nonces, once it can be shown not to break those. The Worker sends the edge secret only with the requests it routes to the BFF, the one service that checks it.

## Consequences

- **LIVE is started, updated and rolled back only by the script.** The compose file does not resolve without the env file and the tag, which is deliberate: day-to-day commands use `docker exec eschooling-live-bff-1 ...` and `docker stop eschooling-live-cloudflared-1` by container name.
- **A variable added to the code does not reach LIVE until `docker-compose.live.yml` lists it.** The price of giving each service only what it needs. A variable it lists outside the hiding rule's prefixes fails `test_live_stack.py` until the rule covers it.
- **`tests/eschooling/test_live_stack.py` pins the shape:** no published ports; the debug override's own project and volume names; each service's exact mounts; the network split, with no fixed or external network; the worker on `backend` alone, with the database environment and nothing else; the deploy script's list of app services; no service with host access; the tunnel's `extra_hosts`; health checks, restart policies and log rotation; no default for a secret; the token in `cloudflared` only; the hiding rule; the BFF's access log off; invocation logs off and no logging in the Worker; pinned digests; the production stage built from the production dependencies, without uv; and the `.dockerignore` exclusions.
- **Docker Desktop creates a missing bind-mount folder silently**, even with `create_host_path: false` (tried on 14 September 2026). The deploy's preflight is what refuses a backups folder that does not exist.
- **A deploy takes the site offline while it checks itself**: from the backup until the smoke check passes, a few minutes, visitors get the Worker's offline page. The build before it does not.
- **Deploys never open a tunnel the kill switch closed**, unless run with `-OpenTunnel`. The summary prints `docker start eschooling-live-cloudflared-1`, or, when the deploy changed the tunnel's settings, a `-Rollback <tag> -OpenTunnel` command that recreates the container with them.
- **After a failed deploy the site stays offline** until someone rolls back, with `-OpenTunnel` as the script suggests, or opens the tunnel by hand. A person decides when LIVE is safe to reopen.
- **A tunnel that cannot connect does not undo a good deploy.** During a LaLiga block, for example, the deploy ends with the new version live on this PC, the tunnel stopped, and a line in `deploys.log` saying so.
- **Migrations only go forward.** A rollback restores code, not schema; the `pre-deploy` backup is the way back for data.
- **Images accumulate**: about 2.4 GB for the Python image, mostly shared layers. Old tags are removed by hand.
- **Measured on 14 September 2026, with dummy secrets and without cloudflared**, under the throwaway project `eschooling-livetest`: both images built; surrealdb, api, bff and plataforma became healthy; `/health` answered 200 through the debug override; from `edge`, `bff` and `plataforma` answered and `api` and `surrealdb` did not resolve; `migrate.py` applied 22 migrations and then found nothing to apply; a pre-deploy backup was made and verified on a Windows bind mount; requests to `/learn/<token>` left no line in the BFF's log. Rebuilt on top of the app hardening (ADR 034): without the edge secret every path but `/health` answered 403; with it, `/docs` and `/openapi.json` answered 404 and registering answered 403; the plataforma bundle held no `localhost:5056`. The stack and its volumes were removed afterwards.
- **The deploy script was rehearsed on 14 September 2026**, end to end except Cloudflare. It ran from a scratch clone and worktree, as a copy of `deploy-live.ps1` whose only changes were the project (`eschooling-livetest`), a 45-second tunnel wait and default paths, with dummy secrets and a tunnel token that cannot connect. Six runs:
  - a first deploy fetched, built and passed every check; the tunnel it then created could not connect, and the script said the version was deployed and verified and not to roll back;
  - with the tunnel running, a commit whose migration throws: the script stopped the tunnel and backed up, and `api`, `bff` and `plataforma` were recreated while the `cloudflared` container kept its ID; `migrate.py` failed, the tunnel stayed stopped, and the advice was to roll back to the previous tag with `-OpenTunnel`;
  - that rollback started the stopped tunnel after its checks passed;
  - a rollback to the broken commit failed and named the tag LIVE ran before it started;
  - a clean rollback left the stopped tunnel stopped and printed `docker start`, because `config --hash cloudflared` equalled the container's `com.docker.compose.config-hash` label;
  - a last run confirmed the timestamp fix below.
- **Also checked in the rehearsal:**
  - With `ESCHOOLING_SIGNUP_OPEN=true` in the shell and no such line in the env file, the bff saw `false` and refused registration.
  - Inside `cloudflared`, `/etc/hosts` held the two 192.0.2.1 lines for those names and nothing else about them.
  - The cloudflared binary's own resolver sent `host.docker.internal` to 192.0.2.1, where the connection was refused, and still reached `bff` and `plataforma`. Without the override the same name resolved to 192.168.65.254, the PC.
  - `deploys.log` had stamped local time with a `Z`; it now writes UTC.
  - DEV's containers kept their start times, and the throwaway project, its volumes and images were removed.

**Still to verify** during integration with the owner, because they need Cloudflare:

- `cloudflared`'s health check turns healthy once the real tunnel connects, and `-OpenTunnel` then leaves a connected tunnel;
- Workers VPC accepts `bff` and `plataforma` as hostnames, and the tunnel routes to them;
- Access, with scope All traffic and the Emails policy, answers every path of the LIVE Worker with a redirect to the team login;
- the Worker secret `EDGE_SHARED_SECRET` matches `ESCHOOLING_EDGE_SECRET`, so the BFF accepts the edge's requests and rejects the rest;
- a request to `/learn/<token>` leaves no invocation log in Workers Logs.

**Not done here:**

- The Python image still runs as root, like DEV's. Moving to a non-root user touches the data volume, the Windows bind mount and every tool that writes under `/app`, so it needs its own change and test.
- The base images are not pinned by digest: `python:3.12-slim`, `node:22-slim` and `ghcr.io/astral-sh/uv:latest`, the last one not even to a version. A LIVE build gets whatever those tags point at that day.
- `yt-dlp` is downloaded as `latest` at build time, with no version or checksum. That is on purpose for YouTube, which breaks old releases, and it means each build can bring a different binary.
- Nothing rolls back automatically. The script prints the command, and a person decides.
- The worker runs one task at a time (`--max-tasks 1`), as `e-schooling/tools/dev-stack.sh` does (ADR 003), not `surreal-commands-worker`'s default of five. Its commands today are source extraction and embeddings, and they share the host's Ollama and GPU with generation.
- CI does not build the LIVE images; `test_live_stack.py` checks the files' shape offline.
