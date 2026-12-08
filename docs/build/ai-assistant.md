---
title: Working with the AI assistant
audience: developer
covers:
  - CLAUDE.md
  - .claude/**
  - ops/docs_check.py
  - pyproject.toml
---
# Working with the AI assistant

This repository is built with Claude Code. Three files steer it, and all are committed.

| File | What it does |
| --- | --- |
| `CLAUDE.md` | The project brief and rules, read at the start of every session |
| `.claude/rules/api.md` | The API's design rules, loaded when a file under `app/api`, `app/domain` or `app/services`, or `openapi.json`, is read |
| `.claude/settings.json` | Subscribes this repository to the agent kit and keeps it updated. Holds the hook described under [The docs reminder](#the-docs-reminder) |

## First session on a new machine

1. Install Claude Code 2.1.292 or later.
2. Run `uv run poe bootstrap`. It installs the agent kit for this repository. `uv run poe kit` installs the kit alone.
3. Start `claude` in the repository folder, and accept the trust question for the folder. Hooks run only in a trusted folder.

## The agent kit

The kit is a separate, reusable set of skills and reviewers. Type `/agent-kit:` in a session to list them.

| Skill or reviewer | Use it |
| --- | --- |
| `/agent-kit:take-stock` | At the start of a session, to establish what is actually built |
| `/agent-kit:plan-change` | Before any change that touches more than one file |
| `scope-guard` | Runs at the end of `plan-change` and reviews the plan |
| `/agent-kit:check-library` | Before using a library function, flag or setting |
| `/agent-kit:record-decision` | When a choice between real alternatives is settled |
| `/agent-kit:write-doc` | To add a page to these docs |
| `/agent-kit:describe-code` | When adding or changing anything public, to write its docstrings and descriptions |
| `/agent-kit:sync-docs` | At the end of a change, to bring these docs up to date |
| `/agent-kit:note-change` | At the end of a change, to write its change record |
| `/agent-kit:write-release-notes` | Inside a release, to write the release notes page from the change records |
| `api-reviewer` | After a route or a service function changes, to review structure, safety and descriptions |
| `/agent-kit:cut-release` | When you decide to release. It never pushes |
| `release-reviewer` | Runs inside `cut-release` and reports what blocks a release |
| `docs-auditor` | Before a milestone, to compare these docs with the code |

## The docs reminder

When a turn ends, a hook in `.claude/settings.json` looks at the uncommitted changes. If one of them touches a file that a docs page covers, and that page is unchanged, Claude Code shows the pages concerned and names `/agent-kit:sync-docs`. It shows nothing otherwise, and it stops once the change is committed.

To see the same list at any time, with pages that are older by commit time as well, run `uv run poe docs-stale`. [Documentation](documentation.md) explains how a page states what it covers.

## The Project profile

The kit knows nothing about this project. It reads eight lines from the **Project profile** section of `CLAUDE.md`: how to verify a change, how to rebuild, the layer order, the notes folder, the documentation, reference and release conventions, and the API's design standard. Keep that section correct and the skills keep working.

## Design notes

Plans, decisions and design documents live in a notes folder outside this repository. Do not add them here. The Markdown in this repository is what a user or contributor reads: `README.md`, `CLAUDE.md`, `docs/`, the change records in `changes/` and the files in `.claude/`.
