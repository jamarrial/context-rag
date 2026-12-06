---
title: Describing code
audience: developer
covers:
  - pyproject.toml
  - app/**
  - ops/gen_docs.py
  - ops/docs_check.py
  - .env.example
---
# Describing code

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
def contains(text: str, part: str) -> bool:
    """Say whether ``part`` occurs in ``text``, ignoring case, punctuation and spacing.

    An empty ``part``, or one that is only punctuation, occurs nowhere.

    Args:
        text: The words to look in.
        part: The words to look for.

    Returns:
        True when ``part`` is in ``text``.
    """
```

### Data models

Every field has a description. Write it as a string directly under the field. Models inherit from `ApiModel` in `app/domain/base.py`, which turns those strings into field descriptions.

```python
from pydantic import BaseModel, ConfigDict


class ApiModel(BaseModel):
    """Base class for every model that crosses the API."""

    model_config = ConfigDict(use_attribute_docstrings=True)


class FieldProblem(ApiModel):
    """One part of a request that is not valid."""

    field: str
    """Where the fault is, such as `body.experience_type` or `query.page_size`."""

    message: str
    """What is wrong with it."""
```

### Put a rule in the type before you put it in words

A rule declared in the type appears in the generated schema: a range, a length, a pattern, a fixed set of values, required or optional. A rule enforced only inside a validator function does not appear anywhere a reader can see.

- Prefer a declared constraint to a validator function.
- When a validator function is the only way, state its rule in the field's description as well.

### Routes

Give every route a summary, a description, tags and a declared response model. The docstring is the description. Give every parameter a description.

```python
router = APIRouter(prefix="/v1/orgs/{org}/experiences", tags=["experiences"])

PageSize = Annotated[
    int, Query(ge=1, le=100, description="How many to return on one page.")
]


@router.get(
    "",
    summary="List experiences",
    response_description="One page of experiences, newest first",
)
async def list_experiences(
    principal: CallerInOrg, page_size: PageSize = 20
) -> ExperiencePage:
    """List the organization's experiences, newest first.

    Deleted experiences are left out.
    """
```

### Tools

A tool offered to other programs is described by its docstring. The first line is the description an AI agent reads when it decides whether to call the tool, so it says what the tool is for and when to use it. Every parameter has a description.

## Checks

| Check | Command | Catches |
| --- | --- | --- |
| Style and docstrings | `uv run poe lint` | In `app/` and `ops/`: a public function, class or module with no docstring, or one in the wrong form; a missing type annotation |
| Types | `uv run poe typecheck` | A type that does not match its use |
| Generated pages | `uv run poe docs-check` | A task with no `help` string; a variable in `.env.example` with no comment above it |
| API description | `uv run poe docs-check` | A route with no summary, description or tag; a parameter, a response or a field with no description |

The checks confirm that a description exists. The `api-reviewer` reads each one for usefulness: a description that only restates the name is a finding.
