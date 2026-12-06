# context-rag

A two-layer context RAG service. It checks one instance (a filled-out form or a set of documents) against one policy and returns a completed questionnaire, with one cited answer per criterion. [Workflows](docs/reference/workflows.md) lists each thing it does and whether that part works.

## Before you start

Install three tools. Everything else is installed by the first command.

- **[uv](https://docs.astral.sh/uv/)** 0.13.10 or later, which installs Python 3.13 and every dependency.
- **[Podman](https://podman.io/)** with a Compose provider, either `docker-compose` or `podman-compose`. Podman Desktop includes both. Start the Podman machine before the first command.
- **[Git](https://git-scm.com/)**, which the documentation checks also use.

## Set up and run

1. Build this machine's state:

   ```bash
   uv run poe bootstrap
   ```

   This checks your tools, creates `.env` with a generated database password, starts PostgreSQL, applies the migrations and downloads the retrieval models and the models that read a PDF. The first run downloads several gigabytes.

2. Open `.env` and paste your API key after `ANTHROPIC_API_KEY=`.

3. Start the MLflow server, the API and the client:

   ```bash
   uv run poe dev
   ```

4. In a second terminal, verify the stack:

   ```bash
   uv run poe check
   ```

   This sends one small request to the model, so it needs the API key and the servers from step 3.

## Where to read more

| To | Read |
| --- | --- |
| Follow the setup step by step, and find each server's address | [Getting started](docs/build/getting-started.md) |
| See every command | [Commands](docs/reference/commands.md), or run `uv run poe` |
| Remove what setup built | [Starting over](docs/build/starting-over.md) |
| Fix a failure | [Troubleshooting](docs/build/troubleshooting.md) |

## Editors

No setup step lives in an editor. Point your editor at the interpreter in `.venv` after `bootstrap`.

PyCharm shows three run buttons from the `.run/` folder: `bootstrap`, `dev` and `check`. Each one runs the command of the same name.

To add a library, run `uv add <name>` in any terminal.
