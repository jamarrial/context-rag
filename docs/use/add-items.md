---
title: Add documents to an experience
audience: user
workflow: add-items
covers:
  - app/api/items.py
  - app/api/operations.py
  - app/services/items.py
  - app/services/ingest.py
  - app/services/profiling.py
  - app/services/operations.py
  - app/retrieval/parsing.py
  - app/retrieval/chunking.py
  - app/llm/profiler.py
  - app/domain/item.py
  - app/domain/operation.py
  - app/domain/profile.py
  - app/domain/limits.py
---
# Add documents to an experience

Upload a file to an experience and it becomes an item: the application reads it, describes it and makes its text searchable within that experience.

## What you get

An item whose status is `ready`, with a profile of the document: its title, sections, tables, kind, language, key facts and a short summary.

## Who can do this

There is no sign-in. Anyone who can reach the API can do this, and acts as the one built-in user.

## Before you start

- You have [created an experience](create-experience.md) and kept its id.
- The file is a PDF, a DOCX, a Markdown file or a text file, and its name ends in `.pdf`, `.docx`, `.md`, `.markdown` or `.txt`. The extension decides how the file is read.
- The file is at most 20 MB (20,971,520 bytes) and not empty.
- A PDF has at most 100 pages.

## Steps

1. Upload the file to the experience's items route. `item_date` is optional: the date the information refers to, as `YYYY-MM-DD`.

   ```
   curl -X POST http://127.0.0.1:8000/v1/orgs/default/experiences/{id}/items \
     -F 'file=@pay-stub.pdf' \
     -F 'item_date=2026-10-03'
   ```

   The answer comes back at once with the status 202. It holds the `item`, with the status `pending`, and the `operation` that reads the file, also `pending`.

2. Ask for the operation until its `status` is `succeeded` or `failed`.

   ```
   curl http://127.0.0.1:8000/v1/operations/{operation id}
   ```

   A short document takes a few seconds. The first PDF after the application starts takes longer, because the models that read a PDF load then.

3. Read the item.

   ```
   curl http://127.0.0.1:8000/v1/orgs/default/experiences/{id}/items/{item id}
   ```

   Its `status` is `ready` and it has a `profile`.

## The result

An item has one of three statuses: `pending` while it is read, `ready` once it can be searched, and `failed` when it could not be read.

The profile has two kinds of fields.

| Read from the file by code | Meaning |
| --- | --- |
| `title`, `title_source` | The document's title, and whether it came from the file's own title (`parse`), from the AI model (`model`) or nowhere (`none`) |
| `page_count` | How many pages a PDF has. 0 for the other file types |
| `sections` | Each heading, with the pages it spans in a PDF |
| `tables` | Each table: the cells of its first row and how many rows it has |
| `media_type`, `size_bytes`, `content_hash` | Facts about the uploaded file |
| `text_chars_total`, `text_chars_sent` | How much text the document has, and how much of it the AI model was sent |

| Judged by the AI model | Meaning |
| --- | --- |
| `doc_kind` | One of `form`, `statement`, `letter`, `contract`, `certificate`, `report`, `other` |
| `language` | The main language, such as `en` |
| `key_fields` | The dates, amounts, names and identifiers a reviewer would check |
| `sensitivity` | Any of `personal_data`, `financial`, `health`, `government_id` |
| `summary` | Two sentences on what the document is and states |
| `unreadable` | Notes on anything garbled or cut off |
| `profiled_by` | The model that answered |

**The model never says where something is.** For each key field it returns the exact words it read. Code then looks those words up in the stored document and records each place in `places`: the element, the start and end of the words in it, and for a PDF the page and the rectangle.

- Words found once: the key field has one place.
- Words found more than once: the key field has every place and `ambiguous` is `true`. No place is preferred.
- Words not found: the key field is left out, and `key_fields_dropped` counts it. This also happens when the words run across two paragraphs or two table cells.

When `needs_review` is `true`, the AI model gave no valid answer. The item is still `ready` and searchable, the fields read by code are filled in, the model's fields are empty, and `profile_error` is `invalid_output` or `provider_error`.

## Upload the same file again

The same bytes uploaded to the same experience return the item that already holds them, with the status 200, and start nothing. The file's name does not matter.

If that item's last operation failed, a new operation starts for the same item and the answer has the status 202. This is how you retry.

To have a `ready` item profiled again, delete it and upload the file again.

## List and delete items

| To | Send | You get |
| --- | --- | --- |
| List an experience's items | `GET /v1/orgs/default/experiences/{id}/items` | A page of items, newest first, without profiles |
| Delete an item | `DELETE /v1/orgs/default/experiences/{id}/items/{item id}` | Status 204 and an empty answer |

A list pages the same way as the list of experiences: `page_size`, `page_token` and `next_page_token`.

## If something goes wrong

An upload that is refused answers with an error and stores nothing.

| Status and `code` | Cause | Fix |
| --- | --- | --- |
| 415 `unsupported_type` | The file's name does not end in `.pdf`, `.docx`, `.md`, `.markdown` or `.txt` | Upload one of those types, named with its extension |
| 413 `too_large` | The file is over 20 MB | Upload a smaller file |
| 422 `empty_file` | The file has no bytes | Upload the file again |
| 422 `invalid_request` | The request is not valid. `errors` names each fault, such as `body.file` when no file was sent or `body.item_date` for a date that is not `YYYY-MM-DD` | Correct what each entry names |
| 404 `experience_not_found` | No experience has that id, or it has been deleted | Check the id |
| 404 `item_not_found` | The experience has no item with that id | Check the id |
| 404 `operation_not_found` | No operation has that id | Check the id |

An upload that is accepted can still fail while it is read. The operation then has the status `failed` and an `error` with one of these codes, and the item has the status `failed`.

| `error.code` | Cause | Fix |
| --- | --- | --- |
| `unreadable` | The file is not what its name says, or it is damaged | Check the file opens, then upload it again |
| `too_many_pages` | A PDF has more than 100 pages | Split the document |
| `no_text` | No text could be read from the file | Check the file has text |
| `models_missing` | The models that read a PDF are not downloaded | Run `uv run poe models`, then upload the file again |
| `embedding_failed` | The text could not be turned into vectors | Upload the file again. If it repeats, read the API's output where it runs |
| `interrupted` | The application stopped before the operation finished | Upload the file again |
| `internal_error` | The application failed | Read the API's output where it runs |

## Do it through the API

Every step on this page is an API request. With the application running, `http://127.0.0.1:8000/docs` shows each route with its fields, under **items** and **operations**.

## What happens to your data

- **Stored on this machine:** the uploaded file and the parsed form of it, in the folder `BLOB_DIR` names, which is `var/blobs` unless you changed it. The document's text in pieces, a vector for each piece and the profile, in the application's database. The same file uploaded to two experiences is stored once.
- **Sent to an AI provider:** the document's text, up to 24,000 characters, goes to the model behind the alias `ingest_profiler` in `app/llm/models.toml`. That is the only thing sent, once for each upload that is read.
- **Kept in the trace store:** when tracing is on, the text sent to that model is recorded in the trace of the call. [Tracing](../build/tracing.md) says where traces are kept.
- **Not sent anywhere:** reading the file and turning its text into vectors both run on this machine.
- **Instructions inside a document are not followed.** The text is passed to the model as data to describe.
- **After you delete an item:** its text, its vectors, its profile and its operations are deleted. Its file is deleted too, unless another item holds the same bytes.
