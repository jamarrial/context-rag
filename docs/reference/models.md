---
title: Model aliases
audience: developer
generated: true
---
# Model aliases

:::info[Generated page]

Written by `ops/gen_docs.py`. Do not edit it. Change the source, then run `uv run poe docs-gen`.

:::

Which model does each job use. Generated from `app/llm/models.toml`. The first candidate is the default and the rest are fallbacks.

| Alias | Candidates |
| --- | --- |
| `evaluator` | `anthropic:claude-haiku-5-5` |
| `rule_compiler` | `anthropic:claude-sonnet-5-5` |
| `ingest_profiler` | `anthropic:claude-haiku-5-5` |

## Retrieval models

These run in-process. `uv run poe models` downloads them.

| Role | Model |
| --- | --- |
| Embedder | `Qwen/Qwen3-Embedding-0.6B` |
| Reranker | `BAAI/bge-reranker-v2-m3` |

## Chunking

Counted with the embedder's own tokenizer.

| Limit | Value |
| --- | --- |
| Most tokens in a chunk | 512 |
