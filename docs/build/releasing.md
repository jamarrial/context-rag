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

A release is a tagged commit. The website documents the latest release, never the main branch.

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
| `internal` | A change with no effect outside the code. Left out of release notes |

A record is one or two sentences in the reader's words:

```
You can now upload several documents to an experience in one step.
```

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

Together those workflows mean a person can sign in, prepare an instance, evaluate it against a policy, read the completed questionnaire and validate it.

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

## After a release

In the `context-rag-site` repository, pull the new version with its `pull-release` skill. The website then shows this version's documentation.
