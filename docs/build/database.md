---
title: Database
audience: developer
covers:
  - compose.yaml
  - alembic.ini
  - migrations/**
  - ops/ensure_db.py
  - ops/wait_db.py
  - ops/reset.py
  - pyproject.toml
  - app/db/models.py
  - app/db/blobs.py
  - tests/conftest.py
---
# Database

One PostgreSQL server runs in the `rag-postgres` container and holds three databases.

| Database | Holds | Managed by |
| --- | --- | --- |
| `rag` | Application data. The `vector` extension is enabled by the baseline migration | Alembic migrations in `migrations/` |
| `mlflow` | Traces and experiment records | MLflow itself |
| `rag_test` | Nothing between test runs. Each run of `uv run pytest` drops it, creates it and applies every migration | The tests, in `tests/conftest.py` |

The tables of `rag` are defined in `app/db/models.py`. Every table but `organization` has an `org_id` column. The second migration creates one organization, whose slug is `default`, and one user. The slug is the organization's identifier in a route and never changes.

A column has the name its field has in the API, in snake_case: the API's `createTime` is the column `create_time`. A column that holds one of a fixed set of values holds it in upper case, under a check constraint.

## Running the tests

`uv run pytest` needs PostgreSQL running and the models downloaded: run `uv run poe up` and `uv run poe models` first. The tests load models from the local cache only and never from the network.

Tests never touch `rag`: `tests/conftest.py` points the application's engine at `rag_test` and stops the run if it is on any other database.

## Everyday commands

| To | Run |
| --- | --- |
| Start the database | `uv run poe up` |
| Stop it | `uv run poe down` |
| Apply migrations | `uv run poe migrate` |
| Open a SQL prompt on `rag` | `uv run poe psql` |

## Changing a table

1. Change the table's model in `app/db/models.py`.
2. Create a migration file: `uv run alembic revision --autogenerate -m "<what it changes>"`. It appears in `migrations/versions/`.
3. Read the file. Correct its `upgrade` function and the reverse in `downgrade`, and add any rows the change needs.
4. Prove the migration applies to an empty database: `uv run pytest`. The tests build `rag_test` from empty with every migration.
5. Run `uv run poe migrate` to apply it to `rag`.

Never edit a migration that has already been applied anywhere. Add a new one.

The data lives in a Podman volume named `rag-pgdata`, outside the project folder. It survives deleting the folder.

Uploaded files are not in the database. They are in the folder that [Configuration](configuration.md#secrets-and-addresses) names, each stored once under the SHA-256 hash of its bytes.
