---
title: Settings
audience: developer
generated: true
---
# Settings

:::info[Generated page]

Written by `ops/gen_docs.py`. Do not edit it. Change the source, then run `uv run poe docs-gen`.

:::

The variables in `.env`. Generated from `.env.example`.

| Variable | Purpose |
| --- | --- |
| `POSTGRES_PASSWORD` | Generated. Password the database is created with. |
| `DATABASE_URL` | Generated. Connection to the `rag` database. |
| `MLFLOW_BACKEND_STORE_URI` | Generated. Connection the MLflow server uses for its own database, `mlflow`. |
| `MLFLOW_TRACKING_URI` | Generated. Address the application sends traces to. |
| `BLOB_DIR` | Folder that uploaded files are kept in. A relative path starts at the project folder. |
| `ANTHROPIC_API_KEY` | You paste it. Key for Anthropic models. |
| `OPENAI_API_KEY` | You paste it, if you use OpenAI models. Otherwise leave it empty. |
| `GOOGLE_API_KEY` | You paste it, if you use Google models. Otherwise leave it empty. |
