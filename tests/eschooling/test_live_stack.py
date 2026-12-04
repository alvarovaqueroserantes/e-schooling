"""The LIVE stack's shape, checked without Docker.

`docker-compose.live.yml` is what stands between the family's data and the
internet once Cloudflare has let a request through. Its guarantees are
properties of files, so they are tested as properties of files: a change that
publishes a port, mounts a folder, puts the tunnel on the database's network,
gives a secret a default or lets a shell variable into LIVE fails here, long
before anybody deploys it. Why each one matters is in
`e-schooling/decisions/035-the-live-stack.md`.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
LIVE = ROOT / "docker-compose.live.yml"
DEBUG = ROOT / "docker-compose.live.debug.yml"
DOCKERFILE = ROOT / "e-schooling" / "docker" / "Dockerfile"
DOCKERIGNORE = ROOT / ".dockerignore"
DEPLOY = ROOT / "scripts" / "deploy-live.ps1"
WRANGLER = ROOT / "edge" / "wrangler.jsonc"
WORKER = ROOT / "edge" / "src" / "index.js"

SERVICES = {"surrealdb", "api", "worker", "bff", "plataforma", "cloudflared"}

#: What the worker runs, the same in DEV (test_dev_stack.py) and LIVE.
WORKER_COMMAND = ["surreal-commands-worker", "--import-modules", "commands", "--max-tasks", "1"]
WORKER_HEALTHCHECK = [
    "CMD-SHELL",
    "grep -qs '[s]urreal-commands-worker' /proc/[0-9]*/cmdline",
]
SECRETS = (
    "SURREAL_USER",
    "SURREAL_PASSWORD",
    "OPEN_NOTEBOOK_PASSWORD",
    "OPEN_NOTEBOOK_ENCRYPTION_KEY",
    "ESCHOOLING_EDGE_SECRET",
    "CLOUDFLARE_TUNNEL_TOKEN",
    "ESCHOOLING_LIVE_BACKUPS_DIR",
    "ESCHOOLING_LIVE_TAG",
)

#: Keys that would take a container out of its box: the host's network,
#: processes or devices, extra privileges, another container's volumes.
ESCAPES = {
    "privileged",
    "network_mode",
    "pid",
    "ipc",
    "cap_add",
    "devices",
    "userns_mode",
    "volumes_from",
}

#: What must never enter an image built from this repository.
REQUIRED_IGNORES = {
    ".git",
    "**/.env",
    "**/.env.*",
    "**/.dev.vars",
    "**/*.local.json",
    "**/data",
    "**/backups",
    "**/video",
    "**/node_modules",
    "**/.venv",
    "edge",
    "docker-compose*",
}

#: `${NAME...}` or `$NAME`, but not `$$NAME`, which compose reads as a literal
#: dollar: the variables compose interpolates.
REFERENCE = re.compile(r"(?<!\$)\$\{?([A-Za-z_][A-Za-z0-9_]*)")


@pytest.fixture(scope="module")
def live() -> dict:
    return yaml.safe_load(LIVE.read_text(encoding="utf-8"))


def networks_of(service: dict) -> set[str]:
    declared = service.get("networks") or {}
    return set(declared) if isinstance(declared, (dict, list)) else set()


def compose_variables(path: Path) -> set[str]:
    """What compose can take from the shell it runs in: every interpolated name,
    and every environment key without a value, which compose passes through."""
    text = path.read_text(encoding="utf-8")
    names = {
        match.group(1)
        for line in text.splitlines()
        if not line.lstrip().startswith("#")
        for match in REFERENCE.finditer(line)
    }
    for service in (yaml.safe_load(text).get("services") or {}).values():
        environment = service.get("environment") or {}
        if isinstance(environment, dict):
            names |= {key for key, value in environment.items() if value is None}
        else:
            names |= {entry for entry in environment if "=" not in entry}
    return names


def hiding_rule() -> tuple[re.Pattern[str], set[str]]:
    """The two marked lines of deploy-live.ps1 that say what it always hides."""
    text = DEPLOY.read_text(encoding="utf-8")
    prefix = re.search(
        r"^\$HidePrefix = '([^']+)'\s+# hiding rule: prefix$", text, flags=re.MULTILINE
    )
    names = re.search(
        r"^\$HideNames = @\(([^)]*)\)\s+# hiding rule: names$", text, flags=re.MULTILINE
    )
    assert prefix and names, "deploy-live.ps1 has lost its marked hiding-rule lines"
    # PowerShell's -match ignores case, and so do Windows variable names.
    listed = {name.upper() for name in re.findall(r"'([^']+)'", names.group(1))}
    return re.compile(prefix.group(1), re.IGNORECASE), listed


def dockerfile_stages() -> dict[str, tuple[str, str]]:
    """Each stage of the Python Dockerfile, in order: name -> (parent, body)."""
    text = DOCKERFILE.read_text(encoding="utf-8")
    parts = re.split(r"^FROM\s+(\S+)\s+AS\s+(\S+)[ \t]*$", text, flags=re.MULTILINE)
    return {parts[i + 1]: (parts[i], parts[i + 2]) for i in range(1, len(parts), 3)}


def lines_starting(prefix: str, body: str) -> list[str]:
    return [line.strip() for line in body.splitlines() if line.startswith(prefix)]


def test_it_is_its_own_project_with_its_six_services(live):
    assert live["name"] == "eschooling-live"
    assert set(live["services"]) == SERVICES


def test_nothing_is_published_on_the_host(live):
    published = {name for name, service in live["services"].items() if service.get("ports")}
    assert published == set()


def test_the_debug_override_publishes_on_loopback_only():
    debug = yaml.safe_load(DEBUG.read_text(encoding="utf-8"))
    ports = [p for service in debug["services"].values() for p in service.get("ports", [])]
    assert ports
    assert all(str(p).startswith("127.0.0.1:") for p in ports)


def test_the_debug_override_can_never_address_live_data(live):
    debug = yaml.safe_load(DEBUG.read_text(encoding="utf-8"))
    # Its own project, so a command that forgets -p reaches the throwaway copy.
    assert debug["name"] == "eschooling-livetest"
    assert debug["name"] != live["name"]
    # Its own volume names, which even a mistaken `-p eschooling-live` cannot
    # turn into LIVE's: `down -v` with this file never deletes LIVE's data.
    names = {key: (spec or {}).get("name") for key, spec in debug["volumes"].items()}
    assert names == {
        "live-surreal": "eschooling-livetest_live-surreal",
        "live-data": "eschooling-livetest_live-data",
    }


def test_the_tunnel_shares_a_network_only_with_the_ui_and_the_bff(live):
    services = live["services"]
    members = {
        network: {name for name, service in services.items() if network in networks_of(service)}
        for network in live["networks"]
    }
    assert members == {
        "backend": {"surrealdb", "api", "worker", "bff"},
        "edge": {"cloudflared", "plataforma", "bff"},
    }


def test_the_networks_belong_to_this_project(live):
    # A fixed or external network could be shared with DEV or another project.
    assert set(live["networks"]) == {"backend", "edge"}
    for name, spec in live["networks"].items():
        assert not {"name", "external"} & set(spec or {}), name


def test_no_service_escapes_its_container(live):
    for name, service in live["services"].items():
        assert not ESCAPES & set(service), name


def test_the_tunnel_cannot_reach_the_pc_by_name(live):
    services = live["services"]
    assert sorted(services["cloudflared"]["extra_hosts"]) == [
        "gateway.docker.internal:192.0.2.1",
        "host.docker.internal:192.0.2.1",
    ]
    # The API and the BFF reach Ollama on the PC through that very name.
    for name in SERVICES - {"cloudflared"}:
        assert "extra_hosts" not in services[name], name


def test_every_service_restarts_checks_its_health_and_rotates_its_logs(live):
    for name, service in live["services"].items():
        assert service["restart"] == "unless-stopped", name
        assert service["healthcheck"]["test"], name
        logging = service["logging"]
        assert logging["driver"] == "json-file", name
        assert {"max-size", "max-file"} <= set(logging["options"]), name
        assert "no-new-privileges:true" in service["security_opt"], name


def test_the_worker_runs_the_legacy_commands_on_the_backend_only(live):
    # The legacy API adds material by submitting `process_source` and waiting for
    # a worker to run it (ADR 035). Without this service, every page, document or
    # transcript added from the product fails after five minutes.
    services = live["services"]
    worker = services["worker"]
    assert worker["command"] == WORKER_COMMAND
    assert worker["healthcheck"]["test"] == WORKER_HEALTHCHECK
    # The API's image and tag, never built here: two builds of one tag race.
    assert worker["image"] == services["api"]["image"]
    assert "build" not in worker
    assert worker["pull_policy"] == "never"
    assert worker["init"] is True
    # It serves nothing, and the edge has no business reaching it.
    assert networks_of(worker) == {"backend"}
    assert not {"ports", "expose"} & set(worker)
    # The API applies the migrations first.
    assert worker["depends_on"] == {"api": {"condition": "service_healthy"}}
    # The database settings and the credentials' encryption key, and nothing
    # else: no tunnel token, no edge secret, no eSchooling setting.
    assert worker["environment"] == live["x-database-environment"]
    assert "OPEN_NOTEBOOK_ENCRYPTION_KEY" in worker["environment"]


def test_each_service_mounts_exactly_its_own_data(live):
    services = live["services"]
    assert services["surrealdb"]["volumes"] == ["live-surreal:/mydata"]
    assert services["api"]["volumes"] == ["live-data:/app/data"]
    # The uploads the API saves, which the worker reads.
    assert services["worker"]["volumes"] == ["live-data:/app/data"]
    assert len(services["bff"]["volumes"]) == 2, services["bff"]["volumes"]
    data, backups = services["bff"]["volumes"]
    assert data == "live-data:/app/data"
    assert set(backups) == {"type", "source", "target"}
    assert backups["type"] == "bind"
    assert backups["target"] == "/backups"
    assert backups["source"].startswith("${ESCHOOLING_LIVE_BACKUPS_DIR:?")
    for name in ("plataforma", "cloudflared"):
        assert "volumes" not in services[name], name
    # No fixed name: the same file under another project name must get volumes
    # of its own, not a second database process on LIVE's.
    assert live["volumes"] == {"live-surreal": {}, "live-data": {}}


def test_secrets_and_the_tag_fail_loudly_instead_of_defaulting():
    text = LIVE.read_text(encoding="utf-8")
    for name in SECRETS:
        uses = re.findall(r"\$\{" + name + r"(:?[-?+]?)", text)
        assert uses, name
        assert set(uses) == {":?"}, f"{name} is used as {sorted(set(uses))}"


def test_the_deploy_script_hides_every_variable_compose_could_take_from_the_shell():
    prefix, listed = hiding_rule()
    referenced = compose_variables(LIVE) | compose_variables(DEBUG)
    # Proof the files were really read: an interpolated name and a pass-through one.
    assert {"ESCHOOLING_SIGNUP_OPEN", "GROQ_API_KEY"} <= referenced
    uncovered = sorted(n for n in referenced if not prefix.match(n) and n.upper() not in listed)
    assert uncovered == []
    for name in (
        "ESCHOOLING_SIGNUP_OPEN",
        "ESCHOOLING_BACKUP_DAYS",
        "ESCHOOLING_COOKIE_SAMESITE",
        "SURREAL_NAMESPACE",
        "GROQ_API_KEY",
        "CLOUDFLARE_TUNNEL_TOKEN",
    ):
        assert prefix.match(name), name
    assert "COMPOSE_PROFILES" in listed


def test_the_deploy_log_is_stamped_in_utc():
    # `ToString('u')` writes a Z but does not convert: on this PC a local 02:31
    # became "02:31:24Z" in the stage 2D rehearsal. Every 'u' timestamp the
    # script writes must come from a UTC time.
    text = DEPLOY.read_text(encoding="utf-8")
    stamps = re.findall(r"(\S*)\.ToString\('u'\)", text)
    assert stamps
    assert all(stamp.endswith(".ToUniversalTime()") for stamp in stamps), stamps


def test_the_tunnel_token_reaches_only_cloudflared(live):
    holders = {
        name
        for name, service in live["services"].items()
        if "CLOUDFLARE_TUNNEL_TOKEN" in yaml.safe_dump(service.get("environment", {}))
    }
    assert holders == {"cloudflared"}


def test_the_edge_secret_reaches_only_the_bff(live):
    # The one service that checks it. Anything else holding it could hand it out.
    holders = {
        name
        for name, service in live["services"].items()
        if "ESCHOOLING_EDGE_SECRET" in yaml.safe_dump(service.get("environment", {}))
    }
    assert holders == {"bff"}


def test_the_deploy_script_starts_and_waits_for_every_app_service(live):
    # Everything but the tunnel, which starts only once the checks pass. A
    # service missing from this list would never be recreated on the new tag.
    text = DEPLOY.read_text(encoding="utf-8")
    listed = re.search(r"^\$AppServices = @\(([^)]*)\)$", text, flags=re.MULTILINE)
    optional = re.search(r"^\$OptionalServices = @\(([^)]*)\)$", text, flags=re.MULTILINE)
    assert listed and optional, "deploy-live.ps1 has lost its service lists"
    assert set(re.findall(r"'([^']+)'", listed.group(1))) == SERVICES - {"cloudflared"}
    # Only the worker may be missing, from commits made before it existed.
    assert re.findall(r"'([^']+)'", optional.group(1)) == ["worker"]
    # The health step checks that every service running one of our images runs
    # the new tag.
    expected = re.search(r"^\s*\$expected = @\{(.*)\}$", text, flags=re.MULTILINE)
    assert expected, "deploy-live.ps1 has lost the tag check of the health step"
    checked = set(re.findall(r"(\w+) = \"\$\{(?:PythonImage|WebImage)\}:\$Tag\"", expected.group(1)))
    ours = {
        name
        for name, service in live["services"].items()
        if service["image"].startswith(("eschooling-python:", "eschooling-plataforma:"))
    }
    assert checked == ours == {"api", "worker", "bff", "plataforma"}


def test_the_bff_starts_closed_when_a_line_is_missing(live):
    environment = live["services"]["bff"]["environment"]
    assert environment["ESCHOOLING_SIGNUP_OPEN"] == "${ESCHOOLING_SIGNUP_OPEN:-false}"
    assert environment["ESCHOOLING_API_DOCS"] == "${ESCHOOLING_API_DOCS:-false}"
    assert environment["ESCHOOLING_COOKIE_SECURE"] == "${ESCHOOLING_COOKIE_SECURE:-true}"
    assert environment["ESCHOOLING_WATCH_MINUTES"] == "0"
    assert environment["ESCHOOLING_OLLAMA_URL"] == "http://host.docker.internal:11434"
    for name in ("api", "bff"):
        assert live["services"][name]["environment"]["API_RELOAD"] == "false", name


def test_the_bff_keeps_child_tokens_out_of_the_logs(live):
    # `/learn/<token>` is a path, and uvicorn's access log writes every path.
    command = live["services"]["bff"]["command"]
    assert command[:2] == ["python", "-c"]
    assert "uvicorn.run(app.app, host=settings.HOST, port=settings.PORT, access_log=False)" in command[2]


def test_the_worker_keeps_request_urls_out_of_workers_logs():
    # Invocation logs store every URL, and child and reset links carry tokens.
    text = WRANGLER.read_text(encoding="utf-8")
    config = json.loads(
        "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("//"))
    )
    observability = config["observability"]
    assert observability.get("enabled") is False or (
        observability["logs"]["invocation_logs"] is False
    )
    # And the Worker writes no log line of its own.
    assert "console." not in WORKER.read_text(encoding="utf-8")


def test_the_images_are_built_for_production_or_pinned_by_digest(live):
    services = live["services"]
    assert services["api"]["build"]["target"] == "production"
    for name in ("api", "worker", "bff", "plataforma"):
        assert services[name]["image"].split(":", 1)[1].startswith("${ESCHOOLING_LIVE_TAG:?"), name
        assert services[name]["pull_policy"] == "never", name
    # One build per image: two services building the same tag race in buildx.
    assert {name for name, service in services.items() if "build" in service} == {
        "api",
        "plataforma",
    }
    assert services["plataforma"]["build"]["args"]["NEXT_PUBLIC_ESCHOOLING_API"] == (
        "${ESCHOOLING_API_PUBLIC_URL:-same-origin}"
    )
    for name in ("surrealdb", "cloudflared"):
        assert re.search(r":[\w.]+@sha256:[0-9a-f]{64}$", services[name]["image"]), name


def test_the_production_image_gets_production_dependencies_and_no_uv():
    stages = dockerfile_stages()
    # The last stage is what a build without --target gets, which is DEV's.
    assert list(stages)[-1] == "runtime"

    _, dev_builder = stages["builder"]
    assert lines_starting("RUN uv sync", dev_builder) == [
        "RUN uv sync --frozen --no-install-project --extra transcribe"
    ]
    _, production_builder = stages["builder-production"]
    assert lines_starting("RUN uv sync", production_builder) == [
        "RUN uv sync --frozen --no-install-project --extra transcribe --no-dev"
    ]

    base_parent, base = stages["base"]
    assert base_parent.startswith("python:")
    assert lines_starting("COPY", base) == []

    parent, production = stages["production"]
    assert parent == "base"
    assert lines_starting("COPY", production) == [
        "COPY --from=builder-production /app/.venv /app/.venv",
        "COPY . /app",
    ]

    parent, runtime = stages["runtime"]
    assert parent == "base"
    assert "COPY --from=builder /app/.venv /app/.venv" in lines_starting("COPY", runtime)


def test_the_build_context_keeps_secrets_and_data_out():
    patterns = {
        line.strip()
        for line in DOCKERIGNORE.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    }
    assert REQUIRED_IGNORES <= patterns
    # An exception (`!pattern`) could let one of them back in.
    assert [p for p in patterns if p.startswith("!")] == []
