# e-Schooling

> Learning platform built on top of Open Notebook (open-source NotebookLM alternative), extended for structured courses and tutoring.

![domain](https://img.shields.io/badge/domain-AI%20Agents-0A66C2)
![status](https://img.shields.io/badge/status-portfolio-555)
![license](https://img.shields.io/badge/license-see%20LICENSE-blue)

**Domain:** AI Agents · RAG · EdTech  ·  **Topics:** `rag` `notebooklm` `edtech` `llm` `open-source`

---

## 1. Problem

Teachers and learners want NotebookLM-style grounded answers over their own material, but with course structure, privacy and model choice.

## 2. Approach

Fork of [lfnovo/open-notebook](https://github.com/lfnovo/open-notebook) (MIT). The upstream notebook/RAG engine is kept; this repo adds the `e-schooling/` and `plataforma/` layers for course organisation and a dedicated deployment.

## 3. Architecture

```mermaid
flowchart LR
  U[Learner / teacher] --> FE[Next.js frontend]
  FE --> API[FastAPI]
  API --> ON[Open Notebook core: sources, notes, chat, podcasts]
  API --> ES[e-Schooling layer: courses, tutoring]
  ON --> DB[(SurrealDB)]
  ON --> LLM[Any LLM provider]
```

## 4. Key capabilities

- Grounded chat over uploaded sources (upstream)
- Multi-provider LLM support (upstream)
- Course and tutoring layer (this fork)
- Docker deployment for the e-Schooling stack (this fork)

## 5. Tech stack

Python · FastAPI · SurrealDB · Next.js · Docker

## 6. Quickstart

```bash
cp docker-compose.override.yml.example docker-compose.override.yml
docker compose -f docker-compose.eschooling.yml up -d
```

## 7. Project structure

| Path | Purpose |
|---|---|
| `open_notebook/` | Upstream core |
| `e-schooling/, plataforma/` | Fork-specific layers |
| `frontend/` | Web UI |
| `api/` | API |
| `tests/` | Tests |

## 8. Design decisions

- Build on a strong open-source base instead of re-implementing RAG.
- Keep fork changes isolated in their own folders to ease upstream merges.

## 9. Status & data policy

Fork with additional layers. Credit for the core platform goes to the Open Notebook authors.

This repository is **data-agnostic**: it contains no client data, personal data, credentials or proprietary
datasets. Inputs are supplied by the user at runtime and are never committed.

## 10. Author & license

Built by **[Álvaro Vaquero Serantes](https://github.com/alvarovaqueroserantes)** — physicist turned AI solutions
engineer (AI FDE · AI Engineer · AI Solutions Architect).

License: see LICENSE. Detailed legacy documentation: [`docs/overview.md`](docs/overview.md).

**Acknowledgements.** Parts of this repository, such as the `.github` templates, come from [Open Notebook](https://github.com/lfnovo/open-notebook). Credit goes to its authors.
