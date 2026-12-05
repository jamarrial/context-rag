---
title: Architecture
audience: developer
covers:
  - app/**
  - main.py
---
# Architecture

:::warning[Draft]

Written from the design on 3 December 2026, before it was checked against the code. Commands and file names may differ until this note is removed.

:::

## Where code goes

Put new code in the folder that names its kind.

```
app/
  api/         routers, auth and pagination dependencies
  domain/      Pydantic models, roles, permissions
  services/    policy, experience, evaluation
  graphs/      LangGraph graphs
  retrieval/   chunking, embedder, reranker, search
  llm/         model catalog, gateway, prompts
  tracing/     MLflow setup
  db/          SQLAlchemy models and repositories
ops/           setup scripts, which create machine state, and the docs scripts
scripts/       checks: they verify machine state
migrations/    Alembic migrations
ui/            Streamlit client
evals/         test cases and scorers
tests/         automated tests
docs/          this documentation, as Markdown
changes/       one small file per change, compiled into the changelog at release
```

## Which layer may call which

`app/api` calls `app/services`. Services call `app/db`, `app/retrieval` and `app/llm`. Graphs and MCP tools call services.

- **Routers hold no logic.** A route checks permission, calls one service function and returns its result.
- **Every entry point shares the services.** The API, a graph and an MCP tool that do the same thing call the same function.
- **Model calls go through `app/llm`.** No other package under `app/` imports a provider's library.

## Rules that must not break

1. The evaluation pipeline is a fixed graph. Code sets its steps and their order.
2. Rules are selected in SQL by policy version and date. A model never chooses which rules apply.
3. Text from an instance document is data. It is never treated as an instruction.
4. A citation's page and position come from code that locates the quote. A model supplies only the quote.
5. When evidence is missing, the answer is "not enough evidence".
6. The automated answer is frozen when a run ends. A validator's correction is stored beside it.
7. Model names live in `app/llm/models.toml`. Never in code, never in `.env`.

The reasons behind each rule are recorded as decisions in the project's design notes, which live outside this repository.
