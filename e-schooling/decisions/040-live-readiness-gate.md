# 040 — LIVE only opens after source readiness

**Date:** 2026-09-25 · **Status:** accepted · **Supersedes:** ADR 035's non-blocking doctor gate

## Context

The LIVE compose already defined a backend-only command worker, but the deploy script captured
Compose's service list as one nested PowerShell array. Its membership check therefore omitted the
worker from `up` and from the health gate. The release completed while source ingestion remained
unable to finish.

The same deployment reported a missing default embedding model. This is a functional failure:
vector search silently returns no passages. The product already has a guarded local setup command
(`provider.py --tier free`) that checks Ollama, required models and any existing embedding choice
before changing configuration.

## Decision

- Compose output is emitted as individual lines so each service declared by the deployed commit is
  selected correctly. The worker remains optional only for historical commits that predate it.
- The deploy waits for every selected service, including the worker when present.
- `doctor.py` must exit successfully before smoke checks and tunnel reconnection. Warnings that do
  not produce a failing exit remain advisory. A failure leaves the tunnel closed and prints the
  existing rollback guidance.
- Deployment does not silently choose or replace a model tier. An operator configures the intended
  tier with the guarded provider tool; the deployment gate then confirms search readiness.

## Consequences

A first-time LIVE database must complete model setup before public traffic is enabled. A rollback
to an older commit still starts only the services that commit defines. The chosen provider and
embedding configuration persist in the LIVE data volume and are not rewritten on routine deploys.
