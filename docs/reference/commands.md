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
| `bootstrap` | Build the environment from nothing: check the machine, create `.env`, start the database, migrate, download models |
| `dev` | Start the tracing server, the API and the client together |
| `check` | Prove the environment works: database, models, tracing, tests, docs |
| `reset` | Remove state by level. Flags: `--data`, `--all`, `--env`, `--models` |
| `doctor` | Check that Podman works and the needed ports are free |
| `env` | Create `.env` from `.env.example` if it does not exist |
| `up` | Start the database and wait until it is ready |
| `down` | Stop the database |
| `migrate` | Apply database migrations |
| `models` | Download the retrieval models |
| `mlflow` | Start the tracing server alone |
| `api` | Start the API alone |
| `ui` | Start the client alone |
| `psql` | Open a SQL prompt on the `rag` database |
| `lint` | Check formatting, style and docstrings |
| `typecheck` | Check types |
| `docs-gen` | Regenerate the reference pages |
| `docs-stale` | List pages whose covered files changed after the page |
| `docs-check` | Run every documentation check |
