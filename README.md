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

   This checks your tools, creates `.env` with a generated database password, starts PostgreSQL, applies the migrations and downloads the retrieval models. The first run downloads several gigabytes.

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

Once `dev` is running:

| Service | Address |
| --- | --- |
| API | http://127.0.0.1:8000 |
| Client | http://127.0.0.1:8501 |
| MLflow | http://127.0.0.1:5000 |

## Commands

Run a command with `uv run poe <name>`. Run `uv run poe` alone to list them all.

| Command | What it does |
| --- | --- |
| `bootstrap` | Builds this machine's state. Safe to run again: it only does what is missing |
| `dev` | Runs MLflow, the API and the client together. Press Ctrl+C to stop all three |
| `check` | Verifies formatting, types and the docs, then the database, the retrieval models, one traced model call and the tests |
| `lint` | Checks formatting, lint rules and docstrings. Changes nothing |
| `typecheck` | Checks types with mypy |
| `docs-gen` | Regenerates the pages in `docs/reference/` from their sources |
| `docs-check` | Runs every documentation check. Changes nothing |
| `docs-stale` | Lists pages that are older than a file they cover |
| `changes-preview` | Shows the changelog the change records would produce. Writes nothing |
| `test` | Runs the tests |
| `doctor` | Checks Podman, the Compose provider and the ports. Changes nothing |
| `up`, `down` | Starts or removes the PostgreSQL container. The data stays in its volume |
| `migrate` | Applies database migrations |
| `psql` | Opens `psql` in the database container |
| `reset` | Removes setup state. See [Starting over](#starting-over) |

## Starting over

`reset` removes more at each level. It asks before it deletes data.

| Command | Removes | Run next |
| --- | --- | --- |
| `uv run poe reset` | The database container. The data stays | `uv run poe up` |
| `uv run poe reset --data` | Also the data volume and `mlartifacts/`: all application data and all MLflow traces | `uv run poe bootstrap` |
| `uv run poe reset --all` | Also `.venv` and tool caches | `uv run poe bootstrap` |

Two flags add to any level:

- `--env` also deletes `.env`, and always the data volume with it. You paste your API key again afterwards.
- `--models` also deletes the two retrieval models from the Hugging Face cache in your home folder. Downloading them again is the slowest part of a rebuild.

Add `--yes` to skip the question.

## If something goes wrong

**"PostgreSQL rejected the password".** PostgreSQL sets its password once, when the data volume is first created. A volume from an earlier `.env` rejects a newer password. Run `uv run poe reset --data`, then `uv run poe bootstrap`. This deletes the database contents.

**`.env` is missing a variable.** `uv run poe env` lists the names that `.env.example` has and your `.env` lacks. It never overwrites `.env`.

**A port is held by something else.** `uv run poe doctor` names the port. On macOS, AirPlay Receiver also listens on port 5000. That does not stop MLflow from using `127.0.0.1:5000`.

**`dev` stops right after it starts.** One server failing stops the other two. The lines above the stop are prefixed with the name of the server that failed.

## Editors

No setup step lives in an editor. Point your editor at the interpreter in `.venv` after `bootstrap`.

PyCharm shows three run buttons from the `.run/` folder: `bootstrap`, `dev` and `check`. Each one runs the command of the same name.

To add a library, run `uv add <name>` in any terminal.
