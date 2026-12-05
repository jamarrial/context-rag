---
title: Tracing
audience: developer
covers:
  - scripts/check_trace.py
  - app/tracing/**
  - app/llm/**
---
# Tracing

:::warning[Draft]

Written from the design on 3 December 2026, before it was checked against the code. Commands and file names may differ until this note is removed.

:::

MLflow records an AI request as a trace: what was asked, which model answered, and how long each step took. Open `http://127.0.0.1:5000` while `uv run poe dev` is running.

## Check that tracing works

`uv run poe check` includes a trace check. It runs a one-step graph, asks a model one question and writes one trace to the `setup-check` experiment.

A healthy trace has these steps nested in this order:

1. The graph
2. The `evaluate` step
3. `gateway_call`, the project's own step around the model call
4. The agent run
5. The request to the model provider

## Reading the timings

- **A step's time includes every step inside it.** The four outer steps therefore show nearly the same duration. That is expected.
- **The innermost step is the time spent waiting for the model.** The gap between it and its parent is the project's own overhead.
- **The first request after a start is slower.** Compare second and later requests when you measure.

## What a trace records about models

The run's candidates are recorded as inputs of `gateway_call`. The model that answered is recorded in the output of the `evaluate` step, as `answered_by`. When a fallback answers, the two differ.
