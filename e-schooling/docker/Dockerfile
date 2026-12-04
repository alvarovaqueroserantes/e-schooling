# eSchooling's Python image: the legacy API (5055) and our own BFF (5056).
#
# Separate from the root `Dockerfile` on purpose. That one builds the original
# Open Notebook and its technical panel, and it stays upstream's: changing it
# here would turn every upstream update into a conflict. This one builds what
# the family uses, which is something else.
#
# One image for two services, because they are the same code with different
# entry points, and two nearly identical images are two chances to drift apart.
#
# Two targets, and the difference between them is one flag:
#
#   runtime     The default, because it is the last stage. DEV builds it
#               (docker-compose.eschooling.yml): dependencies with the dev
#               group, plus uv.
#   production  LIVE builds it (docker-compose.live.yml, `target: production`):
#               the same dependencies without the dev group, and no uv, because
#               nothing installs anything in a running LIVE container.
#
# Secrets, family data and local build output never enter either image:
# `.dockerignore` keeps out every `.env*`, `data/`, `backups/`, `node_modules/`
# and local configuration file, at any depth.

FROM python:3.12-slim AS dependencies

COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/
WORKDIR /app

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never

# Only the manifest first: while the dependencies do not change, this layer is
# reused and a rebuild takes seconds instead of minutes.
COPY pyproject.toml uv.lock ./
COPY open_notebook/__init__.py ./open_notebook/__init__.py


FROM dependencies AS builder

# With the dev group: this image is where the work happens when the machine is
# not a Mac, and without `pytest`, `ruff` and `mypy` inside nothing can be
# verified from there. It weighs more, and in exchange the container is useful.
RUN uv sync --frozen --no-install-project --extra transcribe


FROM dependencies AS builder-production

# Without the dev group: LIVE runs the product, not its tests. `transcribe`
# stays, because transcription is a product feature.
RUN uv sync --frozen --no-install-project --extra transcribe --no-dev


FROM python:3.12-slim AS base

# ffmpeg for audio. `mlx_whisper` is not here and cannot be: it is Apple
# Silicon only. **Transcription does work here**, on the CPU, with the
# `transcribe` extra installed above: about three times real time instead of
# twenty-five, with no GPU and no account anywhere.
RUN apt-get update && apt-get install -y --no-install-recommends \
        ffmpeg curl \
    && rm -rf /var/lib/apt/lists/*

# The official binary, not the package: `yt-dlp` is not in Debian slim's
# repositories, and where it is, it usually lags months behind. With YouTube
# that is the same as not having it, because what breaks is the download.
RUN curl -fsSL https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp \
        -o /usr/local/bin/yt-dlp \
    && chmod a+rx /usr/local/bin/yt-dlp

WORKDIR /app

ENV PATH="/app/.venv/bin:$PATH" \
    VIRTUAL_ENV="/app/.venv" \
    PYTHONUNBUFFERED=1

# `e-schooling/` is not an installable package: everything is imported by path.
# Instead of converting it, which would touch the imports of hundreds of tests
# for nothing, the interpreter is told where to look. That is what
# `sys.path.insert` does in every file, and here it comes for free.
ENV PYTHONPATH="/app:/app/e-schooling/tools:/app/e-schooling/server"

# The data lives in a volume, not inside the image.
# `/app/data` and not `/data`: it is where upstream already keeps its own, so
# the container ends up with the same shape as the laptop, and a backup made
# there restores here without translating paths.
ENV ESCHOOLING_DATA_ROOT=/app/data \
    ESCHOOLING_BACKUPS=/backups \
    ESCHOOLING_HOST=0.0.0.0

# The Whisper weights (1.6 GB) land in the volume and not in the image, so they
# are downloaded once and survive recreating the container. In the image they
# would have bloated every layer and been downloaded again on every rebuild.
ENV HF_HOME=/app/data/hf

EXPOSE 5055 5056


FROM base AS production

COPY --from=builder-production /app/.venv /app/.venv
COPY . /app


# Last on purpose: a build without `--target` gets this one, which is what DEV
# has always built.
FROM base AS runtime

COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/
COPY --from=builder /app/.venv /app/.venv
COPY . /app
