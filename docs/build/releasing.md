---
title: Releasing
audience: developer
covers:
  - pyproject.toml
  - changes/**
  - docs/workflows.toml
---
# Releasing

:::warning[Draft]

Written from the design on 4 December 2026, before it was checked against the code. Commands and file names may differ until this note is removed.

:::

A release is a tagged commit. The `context-rag-site` repository reads `docs/` at that tag.

## Record every change

Each change adds one small file to `changes/` for every effect a reader can notice. `/agent-kit:note-change` writes them at the end of a change. They are compiled into the changelog at release time, so the changelog itself is never edited by hand.

Name a record `+short-name.<type>.md`, or `<issue number>.<type>.md` when there is an issue.

| Type | Use it for |
| --- | --- |
| `added` | Something a reader can now do |
| `changed` | Something that behaves differently |
| `fixed` | A problem that is gone |
| `removed` | Something that is no longer there |
| `action` | Something a reader must do when upgrading |
| `internal` | A change with no effect outside the code. Left out of the release notes page. The changelog lists it under Internal |

A record is one or two sentences in the reader's words:

```
You can now upload several documents to an experience in one step.
```

To check the records and see the changelog they would produce, run `uv run poe changes-preview`. It writes nothing, and it fails on a record whose type is not in the table.

## Version numbers

| The release | Step |
| --- | --- |
| Adds or changes a workflow | Minor: 0.1.0 becomes 0.2.0 |
| Only fixes problems | Patch: 0.1.0 becomes 0.1.1 |

The first release is 0.1.0. Tags are written `v0.1.0`.

## The first release

Nothing is released until all of these hold:

- Every workflow marked `mvp = true` in `docs/workflows.toml` has the status `documented`.
- `uv run poe check` passes on an environment built from zero.
- No page for a workflow in the release carries a draft note.

Together those workflows mean a person can prepare an instance, evaluate it against a policy, read the completed questionnaire and validate it.

## Prepare a release

1. Rehearse. This changes nothing:

    ```
    /agent-kit:cut-release minor dry run
    ```

2. Fix what the readiness report lists.
3. Prepare the release:

    ```
    /agent-kit:cut-release minor
    ```

    It compiles the change records, sets the version, writes the release notes page in `docs/releases/` and tags the commit locally. It does not push.

4. Read the release notes. Then push the commit and the tag, and publish the release on GitHub. `cut-release` prints the exact commands, and the commands that undo its work if you change your mind.

## What a release runs

`cut-release` reads these from this page.

| Step | Command or form |
| --- | --- |
| Check the records and preview the changelog | `uv run poe changes-preview` |
| Compile the records into `docs/releases/changelog.md` | `uv run towncrier build --yes --version <version>` |
| Set the version in `pyproject.toml` | `uv version --bump minor`, or `uv version --bump patch` |
| Regenerate the reference pages and `openapi.json`, which carries the version | `uv run poe docs-gen` |
| Release commit message | `Release v<version>` |
| Tag | `v<version>` |
| Release notes page | `docs/releases/v<version>.md` |

Compiling removes the records from `changes/`. The release notes page starts with this front matter:

```yaml
---
title: Version <version>
audience: everyone
covers:
  - docs/releases/changelog.md
---
```

## After a release

In the `context-rag-site` repository, run its `pull-release` skill with the new tag.
