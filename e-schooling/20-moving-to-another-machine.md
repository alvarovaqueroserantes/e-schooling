# 20 — Moving to another machine

How to get this repository running on another computer, and where the move off
the laptop stood when this was written.

**Status as of 11 September 2026:** phases **P0, P1, P2, P3, P5, P6 and P7** are
done; **P4** is the one still ahead. P3, the switch of model provider, was done
**on the development machine, with Ollama still alongside**, for the reason
explained at the end.

---

## What travels with the clone, and what does not

`git clone` brings the code, the schema, the prompts, the tests and the
documentation. It brings none of the following, and the first four are needed:

| What | Size today | How to get it back |
|---|---|---|
| **`.env`** | 4 KB | Copied by hand. It contains secrets: it does not go by email or by chat. |
| **`surreal_data/`** | 202 MB | **Not copied.** Restored from a backup — see below. |
| **`data/`** (uploads and audio) | 5 MB | Comes inside the backup. |
| **`backups/`** | 31 MB | Copy **one** backup folder, the most recent verified one. |
| `plataforma/node_modules/` | 382 MB | `npm install`. |
| Ollama models | ~14 GB | `ollama pull` — see further down. |

> **A warning that took some finding.** `surreal_data/` **was not actually
> ignored by git**: the `.gitignore` pattern said `surreal-data/` with a hyphen,
> and the only thing keeping 202 MB out of the repository was that `*.db`
> happened to match the name `mydatabase.db`. It is fixed. If the database is
> ever named differently, it no longer matters.

---

## Getting it running, in order

### 1. What needs installing

```bash
# The usual tools
brew install ffmpeg yt-dlp
curl -LsSf https://astral.sh/uv/install.sh | sh          # uv
# Node 22 or later, through a version manager or through brew

# SurrealDB v2 in ~/.local/bin/surreal
#   CAREFUL: v2, not v3. `dev-stack.sh` refuses to start without it, and the
#   comment saying Homebrew's v3 does not work comes with no measurement and
#   no ADR — it is noted as still to be checked, not as fact.

# Ollama, with the two models this uses
ollama pull gpt-oss:20b
ollama pull bge-m3
ollama create gpt-oss-eschooling -f e-schooling/models/Modelfile.eschooling

# Apple Silicon only: local transcription
uv tool install mlx-whisper
```

On a machine that is **not** Apple Silicon, `mlx-whisper` does not exist and
local transcription does not work. It blocks nothing else: it is the piece P6
replaces with hosted Whisper at $0.04 per hour of audio.

### 2. The repository

```bash
git clone <remote-url> e-schooling && cd e-schooling
uv sync
npm --prefix plataforma install
cp /path/to/the/other/machine/.env .env
```

`.env` is mandatory, and `dev-stack.sh` **refuses to start without an
`OPEN_NOTEBOOK_PASSWORD` of at least 16 characters**: without a password the
inherited middleware switches off authentication entirely, and anyone who can
reach port 5055 can read and delete everything.

### 3. The data

If you want the history — the subjects, the weeks, the sessions, the index of
1,547 chunks — you have to bring a backup over and restore it. The tool already
knows how to verify itself: it imports into a throwaway namespace and compares
eleven table counts before saying it worked.

```bash
./e-schooling/tools/dev-stack.sh start          # starts the empty database
uv run python e-schooling/tools/backup.py --restore backups/<folder>
```

**The backup has to be one that says `checked`.** An unverified one is a folder
with files in it, which is not the same thing as a backup.

And there is one check that is worth not skipping: `manifest.json` stores the
fingerprint of `OPEN_NOTEBOOK_ENCRYPTION_KEY`. If it does not match the one in
the new `.env`, the restore warns and carries on — but the stored credentials
cannot be decrypted. It is the wrong `.env`.

Starting from scratch is also a legitimate option:

```bash
uv run python e-schooling/tools/account.py --email you@example.com --create
uv run python e-schooling/tools/transformations.py    # installs the fifteen prompts
```

### 4. Checking that it came out right

```bash
uv run pytest tests/eschooling/          # 452 guards, no network or database
uv run pytest tests/                     # 1,108 with the inherited ones
uv run ruff check .
uv run python -m mypy e-schooling/       # baseline: exactly 5 pre-existing errors
cd plataforma && npx tsc --noEmit && npm run build

./e-schooling/tools/dev-stack.sh start
uv run python e-schooling/tools/doctor.py
```

**The tests pass on a clean clone with nothing running.** That has been checked,
not assumed: none of them opens the database, the network or a model. If they
fail on a new machine, the problem is the Python installation, not the
environment.

`doctor.py` does need the environment running, and on a machine that is not a
Mac it will complain about Ollama and `mlx_whisper`. Those complaints are correct
today, and they stop making sense in P4, when half of its seventeen checks get
rewritten for a server.

---

## With Docker: the shortest route, and the one recommended on Windows

**Actually tested**, not written by guesswork: built, brought up, and with the
463 guards and `doctor.py` passing inside the container.

```bash
git clone  && cd e-schooling
# copy the .env and one backups/ folder from the other computer here
docker compose -f docker-compose.eschooling.yml up -d --build
```

The first build takes a few minutes — that is 1.6 GB of Python dependencies —
and the ones after it take seconds. When it finishes:

| | Where | What |
|---|---|---|
| Product | http://localhost:3001 | what the family uses |
| BFF | http://localhost:5056 | the child view and our own API |
| Inherited API | http://localhost:5055 | internal; the migrations run here |
| SurrealDB | http://localhost:8000 | the database |

A fifth container, `worker`, publishes no port. It runs the inherited API's
commands: that API adds material by submitting a `process_source` command and
waiting for a worker to run it, so without this container every page, document
or transcript fails after five minutes. It does not reload when the code
changes; after editing `commands/` or `open_notebook/`, restart it with
`docker compose -f docker-compose.eschooling.yml restart worker`.

Restoring the data and checking that it came out right:

```bash
docker compose -f docker-compose.eschooling.yml exec bff \
  python e-schooling/tools/backup.py --restore backups/<folder>
docker compose -f docker-compose.eschooling.yml exec bff \
  python e-schooling/tools/doctor.py
```

### What this stack leaves out, on purpose

- **Ollama.** It does not fit in an image, and it is fourteen gigabytes. With
  `ESCHOOLING_LLM_PROVIDER=hosted` — which is the default here — it is not
  needed: `models.generate()` skips the whole local branch. Without an API key
  you can browse the material that already exists; **generating anything new
  needs the key**.
- **The inherited technical panel** on port 3000, which the family never opens.
- **Reverse proxy and TLS.** This is for development. Serving it for real needs a
  single domain in front, and that is another conversation.
- **`mlx_whisper`**, which is Apple Silicon only: local transcription does not
  work in a container. Until P6 that part is done on the Mac.

### The code is mounted live

`.:/app` is mounted, so **editing a file shows up without rebuilding**. Without
that, changing one line would cost several minutes of image build, and a loop
like that is not a development environment: it is a place where you stop trying
things.

The `.venv` stays the image's own, with an anonymous volume on top of the mount
— built for Linux, not for the host.

### The `.env` on Windows, which is where the most time gets lost

PowerShell's `Add-Content` **appends the text exactly as it is**. If the file
does not end in a newline, the new variable gets welded onto the previous one:

    OPEN_NOTEBOOK_WORKER_MAX_TASKS=1ESCHOOLING_EMBED_URL=https://...

And then that variable simply **does not exist**, without anything saying so.
The symptom is a tool complaining that something is missing that you have just
added.

Before recreating the containers, look at it:

```powershell
Get-Content .env
docker compose -f docker-compose.eschooling.yml exec bff sh -c 'env | grep ESCHOOLING'
```

The first one tells you whether the file is right; the second, whether the
container sees it. When they disagree, it is the file.

And one more of the same kind: `Set-Content` without `-Encoding ASCII` writes
UTF-16, which Docker cannot read.

### Three traps that took some finding

**Never bring up the native stack and the Docker one at the same time.** They
share `./surreal_data`, and two processes on the same RocksDB is the quick way to
corrupt the database. On the Mac: `./e-schooling/tools/dev-stack.sh stop` before
`docker compose up`, and the other way around.

**`--force-recreate` does not refresh the `.venv`.** It is an anonymous volume,
and those survive recreation: it still holds whatever it had the day it was
created. Picking up a new image takes `down -v`, with the v.

**`api` and `bff` share `image:` on purpose.** Without that line, compose builds
one image per service even though the `Dockerfile` is the same, and then
rebuilding "the image" updates one and leaves the other with the old code. It
happened, and it took a while to spot because everything started up fine.

## On Windows without Docker: through WSL

**This does not run natively on Windows**, and it is worth knowing exactly why
before trying:

| Piece | Why not |
|---|---|
| `tools/dev-stack.sh` | It is bash. PowerShell does not run it. |
| `tools/gpu.py` | It calls `launchctl`, which is macOS. |
| `tools/transcribe.py`, `ingest_whisper.py` | They use MLX, which is Apple Silicon only. |
| `doctor.py` | It checks `brew`, `mlx_whisper` and Ollama's GPU split. |

The way out is **WSL2 with Ubuntu**, which is also the environment where P4 will
have to be done, with containers.

And there is a shortcut that simplifies it a lot: **with the hosted provider,
Ollama is not needed**. `models.generate()` skips the whole `if LOCAL:` block, so
there are no models to download, no GPU to watch and no `context_window` to tune.
A Windows machine is a perfectly good place to develop once P3 is done — and a
bad one before that.

The only thing really lost is **local transcription**, which is MLX. Until P6 —
hosted Whisper — that part is done on the Mac.

### The steps

```powershell
# PowerShell as administrator, once. Restart afterward.
wsl --install -d Ubuntu
```

```bash
# Now inside Ubuntu
sudo apt update && sudo apt install -y gh ffmpeg build-essential curl
curl -LsSf https://astral.sh/uv/install.sh | sh
curl -fsSL https://deb.nodesource.com/setup_22.x | sudo -E bash - && sudo apt install -y nodejs

# SurrealDB v2 — v2, not v3
curl -sSf https://install.surrealdb.com | sh
surreal version        # it has to say 2.x

# The repository is private: without authenticating, GitHub answers "not found"
gh auth login          # GitHub.com · HTTPS · browser
gh repo clone alvarovaqueroserantes/e-schooling && cd e-schooling
uv sync && npm --prefix plataforma install
```

**Work inside the Linux filesystem** (`~/e-schooling`), not in `/mnt/c/...`.
Crossing the boundary between the two is slow and causes permission problems with
`uv` and `node_modules`.

### What to bring over from the Mac

The `.env` and one `backups/` folder. That is about 31 MB; anything will do — an
external drive, OneDrive, `scp`. Then, inside Ubuntu:

```bash
./e-schooling/tools/dev-stack.sh start
uv run python e-schooling/tools/backup.py --restore backups/<folder>
```

`dev-stack.sh` will try to start Ollama and complain: there is no Ollama on this
machine, and with the hosted provider it is not needed. `doctor.py` will also
complain about Ollama and `mlx_whisper`, and those two complaints are correct and
expected here.

## Bringing the Claude Code session along too

The repository and the data are half of it. The other half is the context: what
was decided and why, which in this project is worth as much as the code.

Claude Code keeps it in `~/.claude/projects/<project-path-with-hyphens>/`,
which for this repository is
`-Users-user-Documents-Projects-e-schooling`. Inside there are two
very different things:

| What | Size | Bring it? |
|---|---|---|
| `memory/` | a few KB | **Yes, always.** These are the lasting facts: positioning, the market, the evidence that corrects narration and the quiz, the rules for rewards. They are written to outlive the conversation. |
| `*.jsonl` | ~76 MB | Only if you want `claude --resume` with the whole conversation. Not needed to work. |

```bash
# On the new machine, with the SAME project path:
D=~/.claude/projects/-Users-user-Documents-Projects-e-schooling
mkdir -p "$D"
rsync -av other-machine:"$D/memory/" "$D/memory/"
```

**The folder name comes from the repository path**, with the slashes turned into
hyphens. If the repository lives somewhere else on the other machine, the folder
has a different name and the memory is not found on its own: either clone to the
same path, or rename the folder by hand.

## Where the move stands

### P0 — The environment is read in one place ✔

Everything whose value changes on another machine lives in
[`tools/settings.py`](tools/settings.py), **with the value that used to be
hardcoded as its default**. Without touching the environment you get exactly the
installation that already worked, and `test_settings.py` pins that down.

The new variables are documented in `.env.example`. None of them is needed to
develop locally.

Along the way, a bug that already existed got fixed: `backup.py` had
`127.0.0.1:8000` hardcoded and ignored `SURREAL_URL`. On this laptop it happened
to match; on any other it would have gone looking for a database that is not
there.

### P1 — A single door to the models ✔

[`tools/models.py`](tools/models.py) and [ADR 030](decisions/030-one-door-out-and-two-guards-inside.md).
Before, there were two paths, and the more exposed one — the one the family's
question takes — was the one without guards.

The provider is chosen with `ESCHOOLING_LLM_PROVIDER`; the default is `local`,
which is how it always was.

### P2 — The two guards ✔

Privacy and abstention, each with its test, and **all three checked by switching
them off and watching their own test fail**, which is the ritual in this house.
They are in `tests/eschooling/test_models.py`, and each one says in its
docstring which line to comment out to watch it fail.

---

## P3 — done, on 11 September 2026

**It passed the gate.** The same unit, the same two weeks, the same prompt:

| | ideas | **anchored** | unsupported | disputed | time |
|---|---|---|---|---|---|
| `gpt-oss:20b` local, Mac | 15 | **12 of 15** | 0 | 10 | failed twice, 14 min |
| `openai/gpt-oss-20b` on Groq | 14 | **14 of 14** | 0 | 9 | **91 s** |

The condition for P3 was that changing where it runs would not cost quality. It
did not.

**What can be claimed:** it did not get worse, no idea was left unsupported, and
generation went from failing twice because of GPU degradation to finishing in a
minute and a half. That last point is not a subtle improvement: on the laptop
this same task **could not be completed**.

**What cannot be claimed:** that going from 12 to 14 anchored is the model's
doing. The noise between runs was never measured — both attempts to measure it
on the Mac died with the GPU down — so with two guides that difference may be
normal variation. The rise in the anchoring *rate*, from 80% to 100%, points in
the right direction and proves nothing on its own.

### The configuration that stuck

**Groq generates; Ollama embeds on the machine of whoever is working.** It is not
a workaround: it is the hybrid setup chosen at the start, and it turns out to be
the most conservative of the three that were tried.

What goes through the embeddings is **the question the family types** — search
embeds the adult's sentence — whereas generation sends material the family
already owns. Keeping the embeddings at home keeps what the family writes inside.
It costs 1.2 GB of `bge-m3` and no account.

That also answers the second of the two open questions: the upstream embeddings
path stays local too, because it points at the same Ollama.

### What it took to get here, so it does not take it again

Three failures, all three in the code and not in the machine, all three now
covered by a test:

1. **Two services building the same image in parallel.** Buildx exports both at
   once and the second dies with "already exists". It created no container, and
   the symptom — `service "bff" is not running` with an empty `ps -a` — looked
   nothing like the cause.
2. **The embeddings tied to the generation switch.** Groq serves no embedding
   model, and it has no reason to. They are separate decisions.
3. **The `.env` written without a final newline.** The next thing added got
   welded on — `…PROVIDER=hostedESCHOOLING_EMBED_URL=…` — and that variable
   stopped existing without anything saying so.

And a 402 from the embeddings provider that came out as twenty lines of
traceback to say "out of credit". Now it says just that.

## P5, P6 and P7 — done on 11 September 2026

### P7 · How many jobs at once

**One with local models, three with a hosted provider**, decided by the provider
and not by a flag someone has to remember — so the same code is correct on both
machines. `ESCHOOLING_MAX_TASKS` sets it by hand.

Three and not "as many as fit": it is what a family asks for in one go, it lets
the watcher's ingestion run alongside a generation, and it is capped so that a
bug cannot open fifty calls against an endpoint that bills by the token.

And the constraint that comes with it, which was invisible, is now written down
in `tasks.py`: **a single BFF process, `restart: always`, no rolling deploys.**
`rescue_orphans()` closes every running row without filtering by owner, which is
correct with one process and destructive with two.

### P6 · Transcribing off this machine

**Three paths, and one is enough.** They are tried in order of measured speed:

| Path | Speed | What it needs | Where it works |
|---|---|---|---|
| Hosted (`ESCHOOLING_TRANSCRIBE_URL`) | ~200x real time | a key | everywhere |
| MLX | ~25x | a Mac with Apple Silicon | only there |
| **Right here** (`uv sync --extra transcribe`) | ~3x on CPU, **tens of times on GPU** | patience, or an NVIDIA card | **everywhere, no account** |

The third uses the graphics card if it finds one: `ESCHOOLING_WHISPER_DEVICE` is
set to `auto` and asks CTranslate2 — not `nvidia-smi` — whether **this** stack can
talk to it, which inside a container without the devices passed through is not
the same thing. With a graphics card, an hour of recording goes from twenty
minutes to one or two.

For a container to see the GPU, the devices have to be passed through; in Docker
Desktop with WSL2 that is `--gpus all` or the `deploy.resources` block in the
compose file, plus the NVIDIA Container Toolkit.

The third path was added later, and for a specific reason: the other two left
Windows out — MLX does not exist there, and an endpoint is another account and
another key. With `faster-whisper`, the **same Whisper weights** run on the
processor, with no GPU and nothing to sign up for. A twenty-minute video means
about a seven-minute wait, which is plenty for ingesting recordings in the
background.

**It already comes installed in the Docker image**, so in a container there is
nothing to do. The 1.6 GB of weights are downloaded on first use and land in the
volume — `HF_HOME=/app/data/hf` — so they survive recreating the container.

With this, **the project's last tie to Apple Silicon is gone**.

Two details that are not obvious:

- **The audio is cut into FLAC when it has to be uploaded**, not WAV. Ten minutes
  at 16 kHz is about 19 MB of WAV, and FLAC halves that **without losing a single
  sample**. A lossy format would upload faster and silently change what gets
  transcribed, which is exactly the kind of hidden variable this project is in
  the business of removing.
- **A transcript without timings is rejected.** Without timings there is no
  position marker, and without a marker no citation is checkable. That failure
  would look perfect — the text arrives whole — and it would leave the material
  without a single verifiable reference.

### P5 · The backup happens on its own

**Its scope changed, and it is worth saying why.** It was going to be object
storage, which solves "the server's disk is ephemeral" — a problem this
installation does not have, in exchange for another account and another key.

The risk that did exist was a different one: **nobody was running the backup.**
The latest one existed because someone launched it by hand one day, and
`doctor.py` only warned after thirty days, to whoever was already looking. A
backup that depends on someone remembering is a backup that does not exist, and
you find that out the day you need it.

So `server/keeping.py` makes one on its own every seven days, **always verified**
— by importing it into a throwaway space and comparing eleven counts — and keeps
the last four.

The guard that matters is in the pruning: **if the new backup could not be
verified, nothing is deleted.** The worst possible sequence is making a dubious
backup, pruning the old ones to make room, and ending up with the one that does
not work and without the ones that did.

Where they are kept was already settled back in P0: `ESCHOOLING_BACKUPS` points
wherever you want. A backup on the same disk as the database protects against a
deletion, not against a disk failure.

## P3 — how it is done, if it has to be repeated

The tool is written: [`tools/provider.py`](tools/provider.py). It does the five
steps of the switch — the encrypted credential through the API, the model row,
this machine's model choice, reinstalling the transformations and keeping the
`.env` consistent — and **going back is the same command in reverse**, which is
the property that makes the experiment safe.

```bash
uv run --env-file .env python e-schooling/tools/provider.py --show
echo 'GROQ_API_KEY=…' >> .env        # you add the key yourself; it never goes in as an argument
uv run --env-file .env python e-schooling/tools/provider.py --to hosted --confirm-hosted
uv run --env-file .env python e-schooling/tools/check_material.py
uv run --env-file .env python e-schooling/tools/provider.py --tier free   # go back
```

The switch never writes the tracked prompts. Each prompt's `model:` header is
the committed default, the local model; `--to hosted` writes
`{"default": "openai/gpt-oss-20b"}` to `e-schooling/model-overrides.local.json`
(gitignored; `ESCHOOLING_MODEL_OVERRIDES` moves it). Going back used to remove that
default; since stage 3D it is `--tier free` (or `--to local`, the same command),
which writes the free tier there instead ([document 25](25-model-tiers.md)), and
`--to hosted` asks for `--confirm-hosted` before anything leaves the machine. A `"prompts": {"<file stem>": "<model>"}` entry pins a single
prompt. `--show` shows the model every prompt ends up with and where it comes
from. The precedence lives in [`tools/model_choice.py`](tools/model_choice.py).

### The baseline it is compared against

Measured on 11 September 2026, with `gpt-oss-eschooling:latest` running locally:

| | weeks | ideas | anchored | unsupported | disputed |
|---|---|---|---|---|---|
| All the material | 13 | 90 | 87 | 0 | 43 |
| Unit "Pyramids and Gilgamesh" | 2 | 15 | 12 | 0 | 10 |

**The noise between runs was left unmeasured, and that is worth knowing.** There
were two attempts to regenerate those two weeks with the same local model, to
learn how much the numbers move on their own, and both failed — see below. So a
small difference after the switch cannot be read with confidence; a large one
can.

### What trying it taught us: a hole in the GPU guard

Both runs died the same way, with a 502 after minutes of waiting, and the cause
has been measured:

    attempt 1 → 502 after 14 min · the GPU had dropped to 34%
    attempt 2 → the GPU dropped to 38% during the run

The split explains everything. `relevant_excerpt()` loads **`bge-m3` first** to
pick the relevant excerpt, and `gpt-oss:20b` goes in afterward, into whatever
VRAM is left. And `gpu.make_sure()` — which exists precisely for this — looks
**before the large model is loaded**, so it sees "nothing loaded", reports that
all is well, and the degradation happens afterward, inside the request.

In other words: the guard can only see a model that is already loaded, and the
failure it is chasing happens while the model loads.
`./e-schooling/tools/dev-stack.sh gpu` fixes it after the fact, but it happens
again on the next run.

It is deliberately not fixed here: **P3 makes it irrelevant**, because with the
hosted model there is no VRAM to share out. If a reliable local mode is ever
wanted, the fix is to load the large model *before* embedding, or to reserve its
slot.

## The order of P3, and why

**The provider switch is done here, on the development machine, with Ollama
still alongside.** Not after the move. Two reasons:

1. Rolling back is an environment variable. On a server it is a deployment.
2. On the server **there is no local Ollama left to compare against**. If a guide
   comes out wrong after moving *and* switching provider at the same time, there
   is no way to know which of the two it was.

And it debuts **with the same model**, not a better one: `gpt-oss-20b` exists
hosted, with the same weights. That way quality should not move, and
`quality.py` can prove it. Moving up to `gpt-oss-120b` or trying Gemini is a
separate step, later, with measurements.

The full order, and why, is in the
[infrastructure document](https://claude.ai/code/artifact/676727aa-a986-4b1f-bd4d-f7e7a87e77a4).

### Before writing P3 code there are two questions to decide

Neither has an obvious answer, and both change how the guard is written:

1. **Do `description` and `interests` count as identifying data?** Today they are
   sent to the model: they are the free-text characterization the adult wrote
   about *that* child. Under a strict reading of the rule, they identify; in
   practice, all the adaptation of the material depends on them. They are left
   as they were on purpose, rather than changed silently. It is decided in the
   `SENT` tuple, in one place.
2. **Can the inherited embeddings path leave the machine?** `ask.py` calls
   `POST /api/search` on the original Open Notebook, which embeds the family's
   question with **its own** credential, outside `models.py`. Either it stays
   local or it is routed to the same place. It should not be decided by whichever
   credential row happens to exist.

---

## What is still unfixed, and known

- **`doctor.py` has `127.0.0.1:8000` hardcoded** in its list of services. It is
  correct for the local environment and stops being so on a server. It gets
  rewritten in P4, along with the rest of its checks, rather than piecemeal now.
- **`e-schooling/` is not an installable package**, and everything goes through
  `sys.path.insert`. Hosting it does not need that — `PYTHONPATH` in the
  container is enough — and converting it would touch the imports of 452 tests
  for nothing.
- **The folder watcher** reads `ESCHOOLING_MATERIAL_ROOT`, which is a Drive
  folder mounted on the Mac. On a server there is no direct equivalent: it has to
  be rethought or retired, and that is a product decision, not an infrastructure
  one.
