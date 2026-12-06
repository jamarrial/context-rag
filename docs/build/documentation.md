---
title: Documentation
audience: developer
covers:
  - ops/gen_docs.py
  - ops/docs_check.py
  - docs/workflows.toml
  - ops/_docs.py
  - pyproject.toml
---
# Documentation

These docs are Markdown files in `docs/`, written beside the code they describe. The website is built in a separate repository, `context-rag-site`, which reads this folder at a release tag. A page merged here reaches the website with the next release.

## Commands

| To | Run |
| --- | --- |
| Regenerate the reference pages and `openapi.json` | `uv run poe docs-gen` |
| List pages that may be out of date | `uv run poe docs-stale` |
| Run every documentation check | `uv run poe docs-check` |

`uv run poe check` runs `docs-check` as one of its steps.

## How the docs are organized

| Folder | Reader | Holds |
| --- | --- | --- |
| `docs/use/` | People using the product | Concepts, and one page per workflow |
| `docs/build/` | People running or changing it | How to install, configure, describe, document and release |
| `docs/reference/` | Both | Pages generated from the code |
| `docs/releases/` | Both | The changelog, and one page per release |

The site repository sets the order of pages on the website.

## Front matter

Every page starts with front matter. These five keys are the only ones allowed.

| Key | Value | Which pages |
| --- | --- | --- |
| `title` | The page title | Every page |
| `audience` | `user`, `developer` or `everyone` | Every page |
| `covers` | A list of the files the page describes. An entry is a path or a glob pattern | Every hand-written page |
| `generated` | `true` | Every generated page, in place of `covers` |
| `workflow` | The id of the one workflow the page documents | A workflow page |

Write a value on one line, as `key: value`. Write a list as `key:` followed by one indented `- item` line for each entry.

## Four mechanisms keep the docs current

### 1. Reference pages are generated

Anything that can be read from the code is generated from it. `ops/gen_docs.py` writes the pages in `docs/reference/`. Each says it is generated. Do not edit them; change the source and run `uv run poe docs-gen`.

The same command writes `openapi.json` at the top of the repository: the description of every route, parameter and field, built from the application's routes and models. Do not edit it either.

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

`uv run poe docs-stale` lists every page that is older than a file it covers. A covered file is newer when its last commit is later than the page's, or when it has uncommitted changes. A page with uncommitted changes of its own is never listed. That list is the work queue for `/agent-kit:sync-docs`.

### 3. Claims are checked

`uv run poe docs-check` fails when:

- a reference page, or `openapi.json`, differs from what the generator would write
- a route has no summary, no description or no tag, or a parameter, a response or a field of the API has no description
- a page's front matter lacks `title` or `audience`, or holds a key that [Front matter](#front-matter) does not list
- a page has both `generated` and `covers`, or neither
- a file in `docs/` has the `.mdx` extension, or is named `_category_.json`
- a link to a page does not end in `.md`, points at no file, or leaves `docs/`
- an image points at no file, or at a file outside `docs/`
- a page names a `uv run poe` task that does not exist
- a page names a file path that does not exist
- a page names an environment variable that is not in `.env.example`
- a `covers` entry matches no file, on a page with no Draft note
- the workflow registry is invalid, as described below

The task, path and variable checks read inline code, the text between two backticks. They skip code blocks. A path is checked when it starts with a file or folder at the top of the repository and holds no placeholder such as `<name>` or `*`. A variable name is checked when it starts with `POSTGRES_` or `MLFLOW_`, or ends in `_KEY`, `_URL` or `_URI`.

### 4. Every workflow is registered

`docs/workflows.toml` lists every workflow a person or a program can carry out, with its reader, its build stage and its status. The [Workflows](../reference/workflows.md) page is generated from it, and it is the one place that states what works.

| Status | Meaning |
| --- | --- |
| `planned` | Nothing a reader can use yet |
| `built` | It works, and its page is not finished |
| `documented` | It works, and its page meets the readiness list below |

A page documents one workflow. The check fails when a workflow names a page that does not exist, when a workflow is `documented` and its page lacks the `workflow` key, when two `documented` workflows name the same page, or when a page names a workflow that is not registered. A release is blocked while any workflow it includes is `built` and not `documented`.

## A workflow page

A page that documents a workflow carries the workflow's id:

```yaml
---
title: Create an experience
audience: user
workflow: create-experience
covers:
  - app/api/experiences.py
  - app/services/experiences.py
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
- Every label, command, route and message on the page was copied from the software.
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
- Keep every link and image inside `docs/`. The website fetches this folder alone, so a link to a file elsewhere in the repository breaks there.

## Notes inside a page

```
:::warning[Draft]

Text of the note.

:::
```

The kinds are `note`, `tip`, `info`, `warning` and `danger`. Leave a blank line after the opening line and before the closing one.

## Draft notes

A page with a **Draft** note was written from the design before the code was checked. `/agent-kit:sync-docs` removes the note once every command and file name on the page has been confirmed.
