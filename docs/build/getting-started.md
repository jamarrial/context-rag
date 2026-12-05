---
title: Getting started
audience: developer
covers:
  - pyproject.toml
  - compose.yaml
  - ops/**
  - .env.example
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

    This checks your machine, creates `.env` with a generated database password, starts PostgreSQL, creates the databases, applies migrations and downloads the retrieval models.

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

## Starting over

`reset` has three levels. Each deletes more than the one before.

| Command | Deletes | Run next |
| --- | --- | --- |
| `uv run poe reset` | The container | `uv run poe up` |
| `uv run poe reset --data` | Also all application data and all traces | `uv run poe bootstrap` |
| `uv run poe reset --all` | Also `.venv` and tool caches | `uv run poe bootstrap` |

Add `--env` to delete `.env` as well. That always deletes the data too, and you paste your API key again afterwards. Add `--models` to delete the two retrieval models from the Hugging Face cache.

`reset` lists what it will delete and asks before it deletes data. Add `--yes` to skip the question.

To rebuild from nothing, run `uv run poe reset --all --env` before you delete the project folder. The database volume lives outside the folder, and deleting the folder alone leaves it behind. See [Troubleshooting](troubleshooting.md#the-database-rejects-the-password).

Every command is listed in [Commands](../reference/commands.md).
