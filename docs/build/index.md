---
title: Building Context RAG
audience: developer
covers:
  - ops/gen_docs.py
---
# Building Context RAG

For anyone who runs, changes or reviews the code.

| Page | Read it to |
| --- | --- |
| [Getting started](getting-started.md) | Go from a fresh clone to a running environment |
| [Starting over](starting-over.md) | Remove what setup built, one level at a time |
| [Configuration](configuration.md) | Find where a setting lives, and change the AI model |
| [Architecture](architecture.md) | Know where code goes and which rules must not break |
| [Database](database.md) | Work with the databases and migrations |
| [Tracing](tracing.md) | Read the record of an AI request |
| [Working with the AI assistant](ai-assistant.md) | Use Claude Code and the agent kit on this repo |
| [Describing code](describing-code.md) | Write docstrings and descriptions that the reference pages are generated from |
| [Documentation](documentation.md) | Write a page, and understand how pages stay current |
| [Releasing](releasing.md) | Record a change, and prepare a release |
| [Troubleshooting](troubleshooting.md) | Fix a known failure |

Reference pages are generated from the code and are never edited by hand:

| Page | Generated from |
| --- | --- |
| [Commands](../reference/commands.md) | The task table in `pyproject.toml` |
| [Settings](../reference/settings.md) | `.env.example` |
| [Model aliases](../reference/models.md) | `app/llm/models.toml` |
| [Workflows](../reference/workflows.md) | `docs/workflows.toml` |

`openapi.json`, at the top of the repository, is generated the same way from the application's routes and models.
