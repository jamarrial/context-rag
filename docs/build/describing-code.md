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
class FieldProblem(ApiModel):
    """One part of a request that is not valid."""

    field: str
    """Where the fault is, such as `body.experienceType` or `query.maxPageSize`."""

    message: str
    """What is wrong with it."""
```

`ApiModel` also gives each field its JSON name: a field is `snake_case` in Python and `camelCase` in JSON. A model read from a request body inherits from `ApiRequest`, which accepts the camelCase name only.

### Put a rule in the type before you put it in words

A rule declared in the type appears in the generated schema: a range, a length, a pattern, a fixed set of values, required or optional. A rule enforced only inside a validator function does not appear anywhere a reader can see.

- Prefer a declared constraint to a validator function.
- When a validator function is the only way, state its rule in the field's description as well.

One rule is put in words on purpose. A field of the API that holds one of a fixed set of values is a string in the API description, and its description lists every value. In the code the field is an enum, annotated with `AS_STRING` from `app/domain/base.py`, so a value outside the set is still refused.

```python
state: Annotated[ItemState, AS_STRING]
"""`PENDING` while the file is read, `READY` once it can be searched, `FAILED` when it could not be read."""
```

`tests/test_api_description.py` fails when the API description holds an enum type, or when such a field's description leaves a value out.

### Routes

Give every route a summary, a description, tags and a declared response model. The docstring is the description. Give every parameter a description, and an alias in camelCase when its name has more than one word.

```python
router = APIRouter(
    prefix="/v1/organizations/{organization}/experiences", tags=["experiences"]
)

MaxPageSize = Annotated[
    int,
    Query(
        alias="maxPageSize",
        ge=0,
        description="The most results to return on one page. A page may hold fewer.",
    ),
]


@router.get(
    "",
    summary="List experiences",
    response_description="One page of experiences, newest first",
)
async def list_experiences(
    principal: CallerInOrganization, max_page_size: MaxPageSize = 0
) -> ExperiencePage:
    """List the organization's experiences, newest first.

    The list has ended when `nextPageToken` is `null`.
    """
```

### The API's design rules

The API follows *API Design Patterns* by JJ Geewax. `.claude/rules/api.md` holds its rules as this API applies them: names, data types, identifiers, standard and custom methods, long-running operations, pagination and soft deletion. Read it before you add or change a route.

### Tools

A tool offered to other programs is described by its docstring. The first line is the description an AI agent reads when it decides whether to call the tool, so it says what the tool is for and when to use it. Every parameter has a description.

## Checks

| Check | Command | Catches |
| --- | --- | --- |
| Style and docstrings | `uv run poe lint` | In `app/` and `ops/`: a public function, class or module with no docstring, or one in the wrong form; a missing type annotation |
| Types | `uv run poe typecheck` | A type that does not match its use |
| Generated pages | `uv run poe docs-check` | A task with no `help` string; a variable in `.env.example` with no comment above it |
| API description | `uv run poe docs-check` | A route with no summary, description or tag; a parameter, a response or a field with no description |
| API names and shapes | `uv run pytest tests/test_api_description.py` | A name that is not camelCase; an enum type; a fixed set whose description leaves a value out; a list or an operation in the wrong shape |

The checks confirm that a description exists. The `api-reviewer` reads each one for usefulness: a description that only restates the name is a finding.
