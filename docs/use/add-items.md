---
title: Add documents to an experience
audience: user
workflow: add-items
covers:
  - app/api/items.py
  - app/api/operations.py
  - app/api/errors.py
  - app/services/items.py
  - app/services/ingest.py
  - app/services/profiling.py
  - app/services/operations.py
  - app/services/lifecycle.py
  - app/retrieval/parsing.py
  - app/retrieval/chunking.py
  - app/retrieval/locating.py
  - app/llm/profiler.py
  - app/llm/gateway.py
  - app/llm/models.toml
  - app/db/blobs.py
  - app/db/models.py
  - app/domain/item.py
  - app/domain/operation.py
  - app/domain/profile.py
  - app/domain/locator.py
  - app/domain/limits.py
  - app/domain/states.py
---
# Add documents to an experience

## What you get

An item for each file you upload: the application reads the file, describes it in a profile and makes its text searchable within that experience.

## Who can do this

There is no sign-in. Anyone who can reach the API can do this, and acts as the one built-in user.

## Before you start

- You have [created an experience](create-experience.md) and kept its id.
- The file is a PDF, a DOCX, a Markdown file or a text file, and its name ends in `.pdf`, `.docx`, `.md`, `.markdown` or `.txt`.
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

2. Ask for the operation until its `status` is `succeeded` or `failed`. Before that it is `pending`, then `running`.

   ```
   curl http://127.0.0.1:8000/v1/operations/{operation id}
   ```

   A short document takes a few seconds. The first PDF after the application starts takes longer, because the models that read a PDF load then.

3. Read the item.

   ```
   curl http://127.0.0.1:8000/v1/orgs/default/experiences/{id}/items/{item id}
   ```

   Its `status` is `ready` and it has a `profile`.

### Upload the same file again

The same bytes uploaded to the same experience return the item that already holds them, with the status 200, and start nothing. The file's name does not matter.

Two cases start a new operation for that same item, with the status 202. The item then takes the name and the `item_date` of the new upload.

- **The item's last operation failed.** This is how you retry, and how you correct a wrong file name.
- **The item's last operation has been unfinished for more than 30 minutes.** It is marked `failed` with the code `interrupted`.

A failed item stays in the list until you upload its file again or delete it. To have a `ready` item profiled again, delete it and upload the file again.

### List and delete items

| To | Send | You get |
| --- | --- | --- |
| List an experience's items | `GET /v1/orgs/default/experiences/{id}/items` | A page of items, newest first, without profiles |
| Delete an item | `DELETE /v1/orgs/default/experiences/{id}/items/{item id}` | Status 204 and an empty answer |

A list pages the same way as [the list of experiences](create-experience.md#read-list-and-delete): `page_size`, `page_token` and `next_page_token`.

## The result

### The item

| Field | Meaning |
| --- | --- |
| `id`, `experience_id` | The item's id and the experience it belongs to |
| `title` | The name the file was uploaded under. The document's own title is `profile.title` |
| `kind` | Always `document` |
| `media_type` | Decided by the extension of the file's name |
| `size_bytes`, `content_hash` | The file's size in bytes and the SHA-256 hash of its bytes |
| `item_date` | The date you gave, or `null` |
| `status` | `pending` while it is read, `ready` once it can be searched, `failed` when it could not be read |
| `needs_review` | `true` when the AI model gave no valid answer. See below |
| `created_at` | When it was first uploaded |
| `profile` | What is known about the document. `null` until the item is `ready` |

### The profile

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

**The model never says where something is.** For each key field it returns a value and the exact words it read the value from. Code then looks those words up in the stored document and records each place in `places`: the element, the start and end of the words in it, and for a PDF the page and the rectangle.

- Words found once: the key field has one place.
- Words found at 2 to 20 places: the key field has every place and `ambiguous` is `true`. No place is preferred.
- The key field is left out, and `key_fields_dropped` counts it, when the words are not in the document, when the value is not part of the words, or when the words occur at more than 20 places. Words that run across two paragraphs or two table cells are not found.

### When the model gives no valid answer

`needs_review` is `true`. The item is still `ready` and searchable, the fields read by code are filled in, and the model's fields are empty. `profile_error` says why:

| `profile_error` | Cause | Fix |
| --- | --- | --- |
| `provider_error` | No AI provider could be reached or accepted the request. A missing API key ends here | Put the key in `.env`, restart the API, delete the item and upload the file again |
| `invalid_output` | Every answer the model gave failed validation, after two more tries | Delete the item and upload the file again |

## If something goes wrong

An upload that is refused answers with an error and stores nothing.

| Status and `code` | Cause | Fix |
| --- | --- | --- |
| 415 `unsupported_type` | The file's name does not end in `.pdf`, `.docx`, `.md`, `.markdown` or `.txt` | Upload one of those types, named with its extension |
| 413 `too_large` | The file is over 20 MB | Upload a smaller file |
| 422 `empty_file` | The file has no bytes | Upload the file again |
| 422 `invalid_request` | The request is not valid. `errors` names each fault, such as `body.file` when no file was sent or `body.item_date` for a date that is not `YYYY-MM-DD` | Correct what each entry names |
| 404 `organization_not_found` | The path names an organization other than `default` | Use `default` |
| 404 `experience_not_found` | No experience has that id, or it has been deleted | Check the id |
| 404 `item_not_found` | The experience has no item with that id | Check the id |
| 404 `operation_not_found` | No operation has that id | Check the id |
| 400 `invalid_page_token` | `page_token` is not a `next_page_token` this API returned | Leave `page_token` out to start from the first page |
| 500 `internal_error` | The application failed. The answer says no more | Read the API's output where it runs |

An upload that is accepted can still fail while it is read. The operation then has the status `failed` and an `error` with one of these codes, and the item has the status `failed`.

| `error.code` | Cause | Fix |
| --- | --- | --- |
| `unreadable` | The file is damaged, or it is not the type its name gives | Check the file opens. Upload it again, under a name with the right extension |
| `too_many_pages` | A PDF has more than 100 pages | Split the document |
| `no_text` | No text could be read from the file | Check the file has text |
| `models_missing` | The models that read a PDF are not on the server | See [Troubleshooting](../build/troubleshooting.md#a-pdf-upload-fails-with-models_missing) |
| `embedding_failed` | The text could not be turned into vectors | Upload the file again. If it repeats, read the API's output where it runs |
| `interrupted` | The application stopped before the operation finished, or the operation was unfinished for more than 30 minutes | Upload the file again |
| `internal_error` | The application failed | Read the API's output where it runs |

## Do it through the API

Every step on this page is an API request. With the application running, `http://127.0.0.1:8000/docs` shows each route with its fields, under **items** and **operations**.

## What happens to your data

- **Stored on this machine:** the uploaded file and the parsed form of it, in the folder for uploaded files that [Configuration](../build/configuration.md#secrets-and-addresses) names. The document's text in pieces, a vector for each piece, the profile and the AI model's raw answer, in the application's database. The same file uploaded to two experiences is stored once.
- **Sent to an AI provider:** the document's text, up to 24,000 characters, goes to the model behind the alias `ingest_profiler` in `app/llm/models.toml`. Nothing else is sent. It is sent once when the model's first answer is valid, and up to three times when answers fail validation. If the alias lists a second model, the text can go to that model's provider too.
- **Kept in the trace store:** when tracing is on, the text sent to the model and the model's answer are recorded in the trace of the call. [Tracing](../build/tracing.md#traces-from-the-api) says who can read them.
- **Not sent anywhere:** reading the file and turning its text into vectors both run on this machine.
- **Instructions inside a document:** the text is passed to the model between marker lines, as data to describe, with an instruction not to act on anything in it. The model's answer is checked against a fixed form.
- **After you delete an item:** its text, its vectors, its profile and its operations are deleted. Its file is deleted too, unless another item holds the same bytes. The copy in the trace store stays.
