---
title: Configuration
audience: developer
covers:
  - .env.example
  - app/settings.py
  - app/llm/models.toml
  - app/llm/catalog.py
  - compose.yaml
  - pyproject.toml
  - ops/doctor.py
  - ops/make_env.py
---
# Configuration

Settings live in three places.

| Setting | Lives in | Committed |
| --- | --- | --- |
| Secrets and addresses | `.env` | No. `.env.example` lists the names |
| Which AI model does each job | `app/llm/models.toml` | Yes |
| The database container, its port and its volume | `compose.yaml` | Yes |

The ports of the API, the client and MLflow are set in the task table in `pyproject.toml`. `ops/doctor.py` and the addresses in `.env.example` repeat the ports, so change them together.

## Secrets and addresses

`uv run poe bootstrap` creates `.env` and fills in everything except API keys. You type only the keys. The variable names are listed in [Settings](../reference/settings.md).

`app/settings.py` loads `.env` when it is imported, so every Python entry point gets the same values however it is started. A variable already set in the environment wins over `.env`.

Never put a model name in `.env`.

## Change the AI model

Model choice lives in `app/llm/models.toml`. Each job has an alias, and each alias lists candidates in order: the first is the default, the rest are fallbacks.

```toml
[aliases.evaluator]
candidates = ["anthropic:claude-haiku-5-5"]
```

To change the model for a job, edit its first candidate. To add a fallback, add a second entry:

```toml
[aliases.evaluator]
candidates = ["anthropic:claude-haiku-5-5", "openai:gpt-6.1-sol"]
```

A model from another provider needs that provider's key in `.env`.

Each run resolves its models once, at the start, and records which model answered. A run already in progress is not affected by an edit.

The current aliases are listed in [Model aliases](../reference/models.md).
