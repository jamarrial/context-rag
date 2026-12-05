---
title: Describing code
audience: developer
covers:
  - pyproject.toml
  - app/**
  - ops/gen_docs.py
---
# Describing code

:::warning[Draft]

Written from the design on 4 December 2026, before it was checked against the code. Commands and file names may differ until this note is removed.

:::

The reference pages are generated from the code. A description written in the right place appears in the reference with no further work. A description written anywhere else does not.

Use `/agent-kit:describe-code` when you add or change anything public.

## Where each description is read from

| You write | In | It appears in |
| --- | --- | --- |
| A docstring on a public module, class or function | Python source | The Python reference |
| A description on a model field | The data model | The API reference, the Python reference and the tool reference |
| A summary, a description and tags on a route | The route function | The API reference |
| A description on a route parameter | The parameter's annotation | The API reference |
| A docstring and parameter descriptions on a tool | The tool function | The tool reference |
| A help string on a task | `pyproject.toml` | [Commands](../reference/commands.md) |
| A comment above a variable | `.env.example` | [Settings](../reference/settings.md) |

## Python

### Functions and classes

Every public module, class, function and method has a docstring in Google style: one summary line, then arguments, the return value and the errors raised. Every parameter and return value has a type.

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

Every field has a description. Write it as a string directly under the field. Models inherit from one base class that turns those strings into field descriptions.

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

Every route has a summary, a description, tags and a declared response model. The docstring is the description. Every parameter has a description.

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
| Style and docstrings | `uv run poe lint` | A public function, class or module with no docstring, or one in the wrong form; a missing type annotation |
| Types | `uv run poe typecheck` | A type that does not match its use |
| Reference completeness | Part of `uv run poe docs-check` | A model field, a route, a route parameter or a tool with no description |

A check can tell that a description exists. It cannot tell that the description is useful. The `api-reviewer` reads for that: a description that only restates the name is a finding.
