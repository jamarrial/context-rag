---
title: Working with the AI assistant
audience: developer
covers:
  - CLAUDE.md
  - .claude/**
  - .mcp.json
---
# Working with the AI assistant

:::warning[Draft]

Written from the design on 3 December 2026, before it was checked against the code. Commands and file names may differ until this note is removed.

:::

This repository is built with Claude Code. Three things steer it, and all three are committed.

| File | What it does |
| --- | --- |
| `CLAUDE.md` | The project brief and rules, read at the start of every session |
| `.claude/settings.json` | Subscribes this repository to the agent kit and keeps it updated |
| `.mcp.json` | Connects Context7, the server Claude Code uses to read current library documentation |

## First session on a new machine

1. Install Claude Code.
2. Run `uv run poe bootstrap`. It installs the agent kit for this repository.
3. Start `claude` in the repository folder. Approve the `context7` server when asked.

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
| `/agent-kit:cut-release` | When you decide to release. It never pushes |
| `release-reviewer` | Runs inside `cut-release` and reports what blocks a release |
| `docs-auditor` | Before a milestone, to compare these docs with the code |

## The Project profile

The kit knows nothing about this project. It reads seven lines from the **Project profile** section of `CLAUDE.md`: how to verify a change, how to rebuild, the layer order, the notes folder, and the documentation, reference and release conventions. Keep that section correct and the skills keep working.

## Design notes

Plans, decisions and design documents live in a notes folder outside this repository. Do not add them here. This repository holds only what a user or contributor reads: `README.md`, `CLAUDE.md` and `docs/`.
