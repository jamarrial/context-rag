---
title: Documentation
audience: developer
covers:
  - ops/gen_docs.py
  - ops/docs_check.py
  - docs/workflows.toml
---
# Documentation

:::warning[Draft]

Written from the design on 4 December 2026, before it was checked against the code. Commands and file names may differ until this note is removed.

:::

These docs are Markdown files in `docs/`, written beside the code they describe. The public website is a separate repository, `context-rag-site`. It fetches this folder at a released version, so what is merged here reaches the website only with a release.

## Commands

| To | Run |
| --- | --- |
| Regenerate the reference pages | `uv run poe docs-gen` |
| List pages that may be out of date | `uv run poe docs-stale` |
| Run every documentation check | `uv run poe docs-check` |

`uv run poe check` runs `docs-check` as one of its steps. None of these needs Node.js.

To see the pages as the website shows them, use the preview command in the `context-rag-site` repository. It reads this folder from your local copy.

## How the docs are organized

| Folder | Reader | Holds |
| --- | --- | --- |
| `docs/use/` | People using the product | Concepts, and one page per workflow |
| `docs/build/` | People running or changing it | How to install, configure, describe, document and release |
| `docs/reference/` | Both | Pages generated from the code |
| `docs/releases/` | Both | One page per release |

The order of pages on the website is not set here. It belongs to the site repository.

## Four mechanisms keep the docs current

### 1. Reference pages are generated

Anything that can be read from the code is generated from it, so it cannot drift. `ops/gen_docs.py` writes the pages in `docs/reference/`. Each says it is generated. Do not edit them; change the source and run `uv run poe docs-gen`.

[Describing code](describing-code.md) says how to write the docstrings and descriptions these pages are built from.

### 2. Every page says what it covers

Each hand-written page starts with a `covers` list:

```yaml
---
title: Database
audience: developer
covers:
  - compose.yaml
  - migrations/**
---
```

`uv run poe docs-stale` lists every page whose covered files changed after the page last changed. That list is the work queue for `/agent-kit:sync-docs`.

### 3. Claims are checked

`uv run poe docs-check` fails when:

- a reference page differs from what the generator would write
- a page names a `uv run poe` task that does not exist
- a page names a file path that does not exist
- a page names an environment variable that is not in `.env.example`
- a `covers` entry matches no file
- a link between pages points at nothing
- a file in `docs/` has the `.mdx` extension
- the workflow registry is invalid, as described below

### 4. Every workflow is registered

`docs/workflows.toml` lists every workflow a person or a program can carry out, with its reader, its build stage and its status. The [Workflows](../reference/workflows.md) page is generated from it, and it is the one place that states what works.

| Status | Meaning |
| --- | --- |
| `planned` | Nothing a reader can use yet |
| `built` | It works, and its page is not finished |
| `documented` | It works, and its page meets the readiness list below |

The check fails when a workflow is `documented` and its page does not exist, when a page names a workflow that is not registered, or when a workflow page lacks the `workflow` key. A release is blocked while any workflow it includes is `built` and not `documented`.

## A workflow page

A page that documents a workflow carries the workflow's id:

```yaml
---
title: Evaluate an experience
audience: user
workflow: evaluate
covers:
  - app/api/evaluations.py
  - app/services/evaluation.py
---
```

It has these parts, in this order:

1. **What you get.** One sentence on the result.
2. **Who can do this.** The role or permission needed.
3. **Before you start.** What must exist, what you must have, limits on size or format.
4. **Steps.** Numbered. One action each, with the exact label or command, and what you see afterwards.
5. **The result.** What is produced and how to read it.
6. **If something goes wrong.** Each error the software can show, with its cause and fix.
7. **Do it through the API.** A link to the routes in the reference, when there are any.
8. **What happens to your data.** What is stored, and what is sent to an AI provider.

## Readiness list

A workflow's status becomes `documented` only when every item holds:

- The workflow was run from start to finish while the page was written, on an environment built by `uv run poe bootstrap`.
- Every label, command, route and message on the page was copied from the software, not from the design.
- The role needed was read from the permission check in the code.
- Every error the code can raise for this workflow is on the page.
- Screens are shown by screenshots taken by a script, so they can be retaken.
- The routes it uses appear in the API reference with descriptions.
- A change record exists for it.

## Writing a page

Use `/agent-kit:write-doc`. If you write by hand:

- One page answers one question for one reader.
- Describe only what works. A page about a planned feature says so in a note at the top.
- State each fact once and link to it from elsewhere.
- Name the file with the `.md` extension.
- Link to other pages by their file path, such as `../build/database.md`.

## Notes inside a page

```
:::warning[Draft]

Text of the note.

:::
```

The kinds are `note`, `tip`, `info`, `warning` and `danger`. Leave a blank line after the opening line and before the closing one.

## Draft notes

A page with a **Draft** note was written from the design before the code was checked. `/agent-kit:sync-docs` removes the note once every command and file name on the page has been confirmed.
