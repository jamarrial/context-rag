---
title: Troubleshooting
audience: developer
covers:
  - ops/**
  - scripts/**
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
