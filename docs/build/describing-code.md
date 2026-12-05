---
title: Describing code
audience: developer
covers:
  - pyproject.toml
  - app/**
  - ops/gen_docs.py
  - .env.example
---
# Describing code

:::warning[Draft]

Written from the design on 4 December 2026, before it was checked against the code. Commands and file names may differ until this note is removed.

:::

Reference documentation is generated from descriptions in the code. Each kind of description has one place where it is read.

Use `/agent-kit:describe-code` when you add or change anything public.

## Where each description is read from

| You write | In | Read by |
| --- | --- | --- |
| A docstring on a public module, class or function | Python source | `uv run poe lint`, which requires it in `app/` and `ops/` |
| A description on a model field | The data model | The API description that FastAPI serves at `/openapi.json`, shown at `/docs` |
| A summary, a description and tags on a route | The route function | The same API description |
| A description on a route parameter | The parameter's annotation | The same API description |
| A docstring and parameter descriptions on a tool | The tool function | An AI agent that lists the tools |
| A help string on a task | `pyproject.toml` | [Commands](../reference/commands.md) |
| A comment above a variable | `.env.example` | [Settings](../reference/settings.md) |

## Python

### Functions and classes

In `app/` and `ops/`, every public module, class, function and method has a docstring in Google style: one summary line, then arguments, the return value and the errors raised. Every parameter and return value has a type.

```python
def locate_quote(chunk_text: str, quote: str) -> Span | None:
    """Find a quoted passage in a stored chunk.

    Tries an exact match first, then a match that ignores differences in
    spacing and punctuation.

    Args:
        chunk_text: The stored text of one chunk, exactly as parsed.
        quote: The words a model says it relied on.

    Returns:
        Where the quote starts and ends in the chunk, or None if it is not there.
    """
```

### Data models

Every field has a description. Write it as a string directly under the field. Models inherit from `ApiModel` in `app/domain/base.py`, which turns those strings into field descriptions.

```python
from pydantic import BaseModel, ConfigDict, Field


class ApiModel(BaseModel):
    """Base class for every model that crosses the API."""

    model_config = ConfigDict(use_attribute_docstrings=True)


class Citation(ApiModel):
    """A quoted passage and where it sits in its source document."""

    quote: str
    """The exact words relied on, as they appear in the source."""

    page: int = Field(ge=1)
    """Page number in the source document, counted from 1."""
```

### Put a rule in the type before you put it in words

A rule declared in the type appears in the generated schema: a range, a length, a pattern, a fixed set of values, required or optional. A rule enforced only inside a validator function does not appear anywhere a reader can see.

- Prefer a declared constraint to a validator function.
- When a validator function is the only way, state its rule in the field's description as well.

### Routes

Give every route a summary, a description, tags and a declared response model. The docstring is the description. Give every parameter a description.

```python
@router.get(
    "/experiences",
    summary="List experiences",
    tags=["experiences"],
    response_description="One page of experiences the caller may see",
)
async def list_experiences(
    page_size: Annotated[
        int, Query(ge=1, le=100, description="How many to return")
    ] = 20,
) -> ExperiencePage:
    """List the experiences the caller may see, newest first.

    A member sees their own. An organization admin sees every experience
    in the organization.
    """
```

### Tools

A tool offered to other programs is described by its docstring. The first line is the description an AI agent reads when it decides whether to call the tool, so it says what the tool is for and when to use it. Every parameter has a description.

## TypeScript

These rules apply when the front end exists.

- Every exported function, class, type, interface and constant has a TSDoc comment: a summary, then `@param`, `@returns` and `@throws` where they apply.
- Every component has a TSDoc comment, and so does every property of its props type.
- The compiler runs in strict mode. A public signature does not use `any`.

## Checks

| Check | Command | Catches |
| --- | --- | --- |
| Style and docstrings | `uv run poe lint` | In `app/` and `ops/`: a public function, class or module with no docstring, or one in the wrong form; a missing type annotation |
| Types | `uv run poe typecheck` | A type that does not match its use |
| Generated pages | `uv run poe docs-check` | A task with no `help` string; a variable in `.env.example` with no comment above it |

The checks confirm that a description exists. The `api-reviewer` reads each one for usefulness: a description that only restates the name is a finding.
