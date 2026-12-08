---
title: Troubleshooting
audience: developer
covers:
  - ops/**
  - scripts/**
  - app/settings.py
  - app/retrieval/parsing.py
  - app/services/ingest.py
  - app/tracing/setup.py
  - .claude/settings.json
---
# Troubleshooting

:::warning[Draft]

Written from the design on 3 December 2026, before it was checked against the code. Commands and file names may differ until this note is removed.

:::

Each entry gives what you see, its cause and the fix.

## A script says the API key is not set

**You see:** `Set the ANTHROPIC_API_KEY environment variable`, or a similar message for another provider.

**Cause:** `.env` holds no key for that provider.

**Fix:** paste the key into `.env`. `app/settings.py` loads `.env` however a script is started.

## The database rejects the password

**You see:** `PostgreSQL rejected the password in DATABASE_URL` from `uv run poe up` or `uv run poe bootstrap`.

**Cause:** PostgreSQL sets its password only when it first creates its data volume. If `.env` was regenerated while the old volume survived, the new password does not match.

**Fix:** run `uv run poe reset --data`, then `uv run poe bootstrap`. This deletes all local data.

## `.env` lacks a variable

**You see:** a line that starts with `missing` and names variables, from `uv run poe env` or `uv run poe bootstrap`. `bootstrap` stops with `.env has no usable value for` when the database cannot start without one of them.

**Cause:** `.env.example` has a variable that your `.env` lacks. `env` never overwrites an existing `.env`.

**Fix:** copy the named lines from `.env.example` into `.env`. Where a line says `__DB_PASSWORD__`, put the database password that `.env` already uses.

## A port is held by something else

**You see:** `port 5000 is held by something that is not MLflow` from `uv run poe doctor`, or the same line for port 8000, 8501 or 5432.

**Cause:** another process listens on a port this project uses.

**Fix:** stop that process. For port 5432, `podman ps` shows a container that holds it. On macOS, AirPlay Receiver listens on port 5000 on every interface; MLflow still binds `127.0.0.1:5000` beside it, and `doctor` accepts that.

## The database does not accept connections

**You see:** `PostgreSQL did not accept connections at 127.0.0.1:5432 within 60 seconds` from `uv run poe up` or `uv run poe bootstrap`.

**Cause:** the container did not start, or is still starting.

**Fix:** read `podman compose logs postgres`, then run the command again.

## A retrieval model does not download

**You see:** `is not in the local cache and the Hugging Face Hub cannot be reached`, or `Downloading` followed by a model name and `failed`, from `uv run poe models` or `uv run poe bootstrap`.

**Cause:** there is no network, or the disk is full.

**Fix:** connect to the network, free disk space, then run `uv run poe models` again.

## A PDF upload fails with `MODELS_MISSING`

**You see:** an operation that is `done`, whose `metadata.state` is `FAILED` and whose `result.code` is `MODELS_MISSING`. The API's output has the line `The models that read a PDF are not downloaded.`

**Cause:** the two models that read a PDF are not in the Hugging Face cache, and the Hub cannot be reached.

**Fix:** connect to the network, run `uv run poe models`, then upload the file again.

## Model calls are not traced

**You see:** `The MLflow server cannot be reached, so model calls are not traced.` in the API's output.

**Cause:** MLflow was not running when the API started.

**Fix:** start it with `uv run poe mlflow`, or start all three servers with `uv run poe dev`, then restart the API.

## `dev` stops right after it starts

**You see:** all three servers stop a moment after `uv run poe dev` starts them.

**Cause:** one server failed, and one failure stops the other two.

**Fix:** read the lines above the stop. Each is prefixed with the name of the server that printed it.

## Claude Code cannot read the notes folder

**You see:** `operation not permitted` when a skill reads the notes folder.

**Cause:** on macOS, access to `Documents`, `Desktop` and `Downloads` is granted per application. The application you run Claude Code from does not have it.

**Fix:** open **System Settings | Privacy & Security | Files & Folders**, find the application you run `claude` from, turn on **Documents Folder**, then quit and reopen that application.

## A kit skill is missing from the menu

**You see:** a skill named in these docs does not appear after typing `/agent-kit:`.

**Cause:** the session started before the kit's latest version arrived.

**Fix:** run `claude plugin update agent-kit@agent-kit-catalog --scope project`, then type `/reload-plugins` in the session.

## Every step in a trace shows the same duration

This is expected. See [Reading the timings](tracing.md#reading-the-timings).
