---
title: Commands
audience: developer
generated: true
---
# Commands

:::info[Generated page]

Written by `ops/gen_docs.py`. Do not edit it. Change the source, then run `uv run poe docs-gen`.

:::

Run each as `uv run poe <task>`. Generated from the task table in `pyproject.toml`.

| Task | What it does |
| --- | --- |
| `bootstrap` | Build this machine's state: environment file, database, migrations, models |
| `doctor` | Check Podman, the Compose provider and the project's ports |
| `env` | Create .env from .env.example. Never overwrites an existing .env |
| `up` | Start PostgreSQL, wait for it, and create the MLflow database |
| `down` | Stop and remove the PostgreSQL container. Data stays in its volume |
| `migrate` | Apply database migrations |
| `models` | Download the retrieval models and the models that read a PDF |
| `kit` | Install the agent-kit plugin for Claude Code |
| `mlflow` | Start the MLflow server on 127.0.0.1:5000 |
| `api` | Start the API with reload on 127.0.0.1:8000 |
| `ui` | Start the Streamlit client on 127.0.0.1:8501 |
| `dev` | Run MLflow, the API and the client together. One failure stops all three |
| `check` | Verify the code, the docs and the stack. Needs `dev` running and an API key in .env |
| `check-db` | Check the database connection and the vector extension |
| `check-models` | Load the retrieval models and rank two sample texts |
| `check-trace` | Send one model call through the graph and record its trace in MLflow |
| `test` | Run the test suite |
| `lint` | Check formatting, lint rules and docstrings. Changes nothing |
| `typecheck` | Check types with mypy |
| `docs-gen` | Regenerate the pages in docs/reference/ and openapi.json from their sources |
| `docs-check` | Run every documentation check. Changes nothing |
| `docs-stale` | List pages that are older than a file they cover |
| `changes-preview` | Show the changelog the change records would produce. Writes nothing |
| `psql` | Open psql in the database container |
| `reset` | Remove setup state. Flags: --data, --all, --env, --models, --yes |
