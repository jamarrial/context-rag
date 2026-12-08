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

1. Upload the file to the experience's items route. `itemDate` is optional: the date the information refers to, as `YYYY-MM-DD`.

   ```
   curl -X POST http://127.0.0.1:8000/v1/organizations/default/experiences/{id}/items \
     -F 'file=@pay-stub.pdf' \
     -F 'itemDate=2026-10-03'
   ```

   The answer comes back at once with the status 202. It is the operation that reads the file. `metadata.itemId` is the id of the new item.

   ```
   {
     "id": "5773f35b-8b66-48e8-ad45-3535f120b7ed",
     "done": false,
     "result": null,
     "metadata": {
       "type": "INGEST",
       "itemId": "8dbbc155-238a-4dca-8dcc-75b6ddcc4ab2",
       "state": "PENDING",
       "createTime": "2026-12-08T00:35:03.329391Z",
       "startTime": null,
       "endTime": null
     }
   }
   ```

2. Ask for the operation until `done` is `true`.

   ```
   curl http://127.0.0.1:8000/v1/operations/{operation id}
   ```

   A short document takes a few seconds. The first PDF after the application starts takes longer, because the models that read a PDF load then.

3. Read `result`. When the file was read, it is the item, with the `state` `READY`. When it was not, it is an error with a `code`, a `message` and `details`: see [If something goes wrong](#if-something-goes-wrong). Reading an operation answers 200 either way.

4. Read what the application found in the document.

   ```
   curl http://127.0.0.1:8000/v1/organizations/default/experiences/{id}/items/{item id}/profile
   ```

### Upload the same file again

The same bytes uploaded to the same experience return the operation that read them, with the status 200, and start nothing. The file's name does not matter.

Two cases start a new operation for that same item, with the status 202. The item then takes the name and the `itemDate` of the new upload.

- **The item's last operation failed.** This is how you retry, and how you correct a wrong file name.
- **The item's last operation has been unfinished for more than 30 minutes.** It is marked `FAILED` with the code `INTERRUPTED`.

A failed item stays in the list until you upload its file again or delete it. To have a `READY` item profiled again, delete it and upload the file again.

### Read, list and delete items

| To | Send | You get |
| --- | --- | --- |
| Read one item | `GET /v1/organizations/default/experiences/{id}/items/{item id}` | The item |
| Read its profile | `GET /v1/organizations/default/experiences/{id}/items/{item id}/profile` | The profile |
| List an experience's items | `GET /v1/organizations/default/experiences/{id}/items` | A page of items, newest first |
| Delete an item | `DELETE /v1/organizations/default/experiences/{id}/items/{item id}` | Status 204 and an empty answer |

A list pages the same way as [the list of experiences](create-experience.md#read-and-list): `maxPageSize`, `pageToken`, `results` and `nextPageToken`.

A deleted item is gone for good and cannot be undeleted.

## The result

### The operation

| Field | Meaning |
| --- | --- |
| `id` | The id the operations route takes in its path |
| `done` | `true` once the work has ended, whether the file was read or not |
| `result` | `null` until `done` is `true`. Then the item, or an error |
| `metadata.type` | Always `INGEST` |
| `metadata.itemId` | The item the operation reads |
| `metadata.state` | `PENDING`, then `RUNNING`, then `SUCCEEDED` or `FAILED` |
| `metadata.createTime`, `metadata.startTime`, `metadata.endTime` | When the operation was created, when the work started and when it ended |

### The item

| Field | Meaning |
| --- | --- |
| `id`, `experienceId` | The item's id and the experience it belongs to |
| `type` | Always `DOCUMENT` |
| `title` | The name the file was uploaded under. The document's own title is the profile's `title` |
| `mediaType` | Decided by the extension of the file's name |
| `sizeBytes`, `contentHash` | The file's size in bytes and the SHA-256 hash of its bytes |
| `itemDate` | The date you gave, or `null` |
| `state` | `PENDING` while it is read, `READY` once it can be searched, `FAILED` when it could not be read |
| `reviewRequired` | `true` when the AI model gave no valid answer. See below |
| `createTime` | When it was first uploaded |

### The profile

An item has one profile, once it is `READY`. Before that, and for a `FAILED` item, the profile route answers 404 `PROFILE_NOT_FOUND`.

The profile has two kinds of fields.

| Read from the file by code | Meaning |
| --- | --- |
| `title`, `titleSource` | The document's title, and whether it came from the file's own title (`PARSE`), from the AI model (`MODEL`) or nowhere (`NONE`) |
| `pageCount` | How many pages a PDF has. 0 for the other file types |
| `sections` | Each heading, with the pages it spans in a PDF |
| `tables` | Each table: the cells of its first row and how many rows it has |
| `mediaType`, `sizeBytes`, `contentHash` | Facts about the uploaded file |
| `textCharacterCount`, `sentCharacterCount` | How many characters of text the document has, and how many of them the AI model was sent |

| Judged by the AI model | Meaning |
| --- | --- |
| `documentKind` | One of `FORM`, `STATEMENT`, `LETTER`, `CONTRACT`, `CERTIFICATE`, `REPORT`, `OTHER` |
| `language` | The main language, such as `en` |
| `keyFields` | The dates, amounts, names and identifiers a reviewer would check. Each has a `valueType`: `TEXT`, `DATE`, `AMOUNT`, `NUMBER` or `IDENTIFIER` |
| `sensitivity` | Any of `PERSONAL_DATA`, `FINANCIAL`, `HEALTH`, `GOVERNMENT_ID` |
| `summary` | Two sentences on what the document is and states |
| `unreadable` | Notes on anything garbled or cut off |
| `profiledBy` | The model that answered |

**The model never says where something is.** For each key field it returns a value and the exact words it read the value from. Code then looks those words up in the stored document and records each place in `places`: the element, `characterStart` and `characterEnd` of the words in it, and for a PDF the page and the rectangle. `matchedBy` is `EXACT` when the words were found as written and `NORMALIZED` when they were found after case, punctuation and spacing were set aside.

- Words found once: the key field has one place.
- Words found at 2 to 20 places: the key field has every place and `ambiguous` is `true`. No place is preferred.
- The key field is left out, and `keyFieldsDropped` counts it, when the words are not in the document, when the value is not part of the words, or when the words occur at more than 20 places. Words that run across two paragraphs or two table cells are not found.

### When the model gives no valid answer

`reviewRequired` is `true`. The item is still `READY` and searchable, the fields read by code are filled in, and the model's fields are empty. The profile's `profileError` says why:

| `profileError` | Cause | Fix |
| --- | --- | --- |
| `PROVIDER_ERROR` | No AI provider could be reached or accepted the request. A missing API key ends here | Put the key in `.env`, restart the API, delete the item and upload the file again |
| `INVALID_OUTPUT` | Every answer the model gave failed validation, after two more tries | Delete the item and upload the file again |

## If something goes wrong

An upload that is refused answers with an error and stores nothing.

| Status and `code` | Cause | Fix |
| --- | --- | --- |
| 415 `UNSUPPORTED_TYPE` | The file's name does not end in `.pdf`, `.docx`, `.md`, `.markdown` or `.txt` | Upload one of those types, named with its extension |
| 413 `TOO_LARGE` | The file is over 20 MB | Upload a smaller file |
| 422 `EMPTY_FILE` | The file has no bytes | Upload the file again |
| 422 `INVALID_REQUEST` | The request is not valid. `errors` names each fault, such as `body.file` when no file was sent or `body.itemDate` for a date that is not `YYYY-MM-DD` | Correct what each entry names |
| 404 `ORGANIZATION_NOT_FOUND` | The path names an organization other than `default` | Use `default` |
| 404 `EXPERIENCE_NOT_FOUND` | No experience has that id, or it has been deleted | Check the id. [Undelete](create-experience.md#delete-and-undelete) a deleted experience |
| 404 `ITEM_NOT_FOUND` | The experience has no item with that id | Check the id |
| 404 `PROFILE_NOT_FOUND` | The item has no profile, because it is not `READY` | Follow the item's operation until it is done |
| 404 `OPERATION_NOT_FOUND` | No operation has that id | Check the id |
| 400 `INVALID_PAGE_TOKEN` | `pageToken` is not a `nextPageToken` this API returned, or it is more than an hour old, or the application has restarted since | Leave `pageToken` out to start from the first page |
| 500 `INTERNAL_ERROR` | The application failed. The answer says no more | Read the API's output where it runs |

An upload that is accepted can still fail while it is read. The operation is then `done`, its `metadata.state` is `FAILED`, its `result` is an error with one of these codes, and the item has the `state` `FAILED`.

```
"result": {
  "code": "UNREADABLE",
  "message": "The file could not be read as the type its name gives.",
  "details": null
}
```

| `result.code` | Cause | Fix |
| --- | --- | --- |
| `UNREADABLE` | The file is damaged, or it is not the type its name gives | Check the file opens. Upload it again, under a name with the right extension |
| `TOO_MANY_PAGES` | A PDF has more than 100 pages | Split the document |
| `NO_TEXT` | No text could be read from the file | Check the file has text |
| `MODELS_MISSING` | The models that read a PDF are not on the server | See [Troubleshooting](../build/troubleshooting.md#a-pdf-upload-fails-with-models_missing) |
| `EMBEDDING_FAILED` | The text could not be turned into vectors | Upload the file again. If it repeats, read the API's output where it runs |
| `INTERRUPTED` | The application stopped before the operation finished, or the operation was unfinished for more than 30 minutes | Upload the file again |
| `INTERNAL_ERROR` | The application failed | Read the API's output where it runs |

## Do it through the API

Every step on this page is an API request. With the application running, `http://127.0.0.1:8000/docs` shows each route with its fields, under **items** and **operations**.

## What happens to your data

- **Stored on this machine:** the uploaded file and the parsed form of it, in the folder for uploaded files that [Configuration](../build/configuration.md#secrets-and-addresses) names. The document's text in pieces, a vector for each piece, the profile and the AI model's raw answer, in the application's database. The same file uploaded to two experiences is stored once.
- **Sent to an AI provider:** the document's text, up to 24,000 characters, goes to the model behind the alias `ingest_profiler` in `app/llm/models.toml`. Nothing else is sent. It is sent once when the model's first answer is valid, and up to three times when answers fail validation. If the alias lists a second model, the text can go to that model's provider too.
- **Kept in the trace store:** when tracing is on, the text sent to the model and the model's answer are recorded in the trace of the call. [Tracing](../build/tracing.md#traces-from-the-api) says who can read them.
- **Not sent anywhere:** reading the file and turning its text into vectors both run on this machine.
- **Instructions inside a document:** the text is passed to the model between marker lines, as data to describe, with an instruction not to act on anything in it. The model's answer is checked against a fixed form.
- **After you delete an item:** its text, its vectors, its profile and its operations are deleted. Its file is deleted too, unless another item holds the same bytes. The copy in the trace store stays.
