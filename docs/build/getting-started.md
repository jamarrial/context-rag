---
title: Getting started
audience: developer
covers:
  - pyproject.toml
  - compose.yaml
  - ops/doctor.py
  - ops/make_env.py
  - ops/wait_db.py
  - ops/ensure_db.py
  - ops/pull_models.py
  - .env.example
  - main.py
---
# Getting started

One command builds the environment. It does not depend on any editor.

## Before you start

You need three things installed:

- **uv** 0.13.10 or later, which installs Python and every dependency
- **Podman**, with its machine started and `podman compose` working
- **Git**

You also need an API key for one AI provider. Anthropic is the default.

## Build and run

1. Clone the repository and open a terminal in its folder.
2. Build the environment:

    ```
    uv run poe bootstrap
    ```

    This checks your machine, creates `.env` with a generated database password, starts PostgreSQL, creates the databases, applies migrations and downloads the retrieval models and the models that read a PDF.

3. Open `.env` and paste your API key after `ANTHROPIC_API_KEY=`.
4. Start the three servers:

    ```
    uv run poe dev
    ```

5. In a second terminal, prove it works:

    ```
    uv run poe check
    ```

`check` needs `dev` running and an API key in `.env`, because one of its checks calls a model.

## What is running

| Service | Address |
| --- | --- |
| API | `http://127.0.0.1:8000`, with interactive API docs at `/docs` |
| Tracing (MLflow) | `http://127.0.0.1:5000` |
| Client (Streamlit) | `http://127.0.0.1:8501` |
| PostgreSQL | `127.0.0.1:5432`, in the `rag-postgres` container |

To remove what `bootstrap` built, see [Starting over](starting-over.md).

Every command is listed in [Commands](../reference/commands.md).
