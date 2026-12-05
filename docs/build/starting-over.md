---
title: Starting over
audience: developer
covers:
  - ops/reset.py
  - pyproject.toml
---
# Starting over

`uv run poe reset` removes what setup built. It has three levels, and each removes more than the one before.

| Command | Removes | Run next |
| --- | --- | --- |
| `uv run poe reset` | The database container. The data stays in its volume | `uv run poe up` |
| `uv run poe reset --data` | Also the data volume and `mlartifacts/`: all application data and all traces | `uv run poe bootstrap` |
| `uv run poe reset --all` | Also `.venv` and the tool caches | `uv run poe bootstrap` |

Two flags add to any level:

- `--env` also deletes `.env`, and always the data volume with it. You paste your API key again afterwards.
- `--models` also deletes the two retrieval models from the Hugging Face cache in your home folder.

`reset` lists what it will delete and asks before it deletes data. Type `yes` to continue, or add `--yes` to skip the question.

## Before you delete the project folder

Run `uv run poe reset --all --env` first. The database volume lives outside the folder, and deleting the folder alone leaves it behind. See [Troubleshooting](troubleshooting.md#the-database-rejects-the-password).
