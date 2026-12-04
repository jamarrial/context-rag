---
title: Database
audience: developer
covers:
  - compose.yaml
  - alembic.ini
  - migrations/**
  - ops/ensure_db.py
  - ops/wait_db.py
---
# Database

:::warning[Draft]

Written from the design on 3 December 2026, before it was checked against the code. Commands and file names may differ until this note is removed.

:::

One PostgreSQL server runs in the `rag-postgres` container and holds two databases.

| Database | Holds | Managed by |
| --- | --- | --- |
| `rag` | Application data. The `vector` extension is enabled by the baseline migration | Alembic migrations in `migrations/` |
| `mlflow` | Traces and experiment records | MLflow itself |

## Everyday commands

| To | Run |
| --- | --- |
| Start the database | `uv run poe up` |
| Stop it | `uv run poe down` |
| Apply migrations | `uv run poe migrate` |
| Open a SQL prompt on `rag` | `uv run poe psql` |

## Changing a table

1. Change the SQLAlchemy model.
2. Create a migration with Alembic.
3. Run `uv run poe migrate`.
4. Prove the migration applies to an empty database: `uv run poe reset --data`, then `uv run poe bootstrap`.

Never edit a migration that has already been applied anywhere. Add a new one.

The data lives in a Podman volume named `rag-pgdata`, outside the project folder. It survives deleting the folder.
