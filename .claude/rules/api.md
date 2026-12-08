---
paths:
  - "app/api/**/*.py"
  - "app/domain/**/*.py"
  - "app/services/**/*.py"
  - "openapi.json"
---
# API rules

The API follows *API Design Patterns* by JJ Geewax. These are its rules as this API applies them, with the chapter each comes from. `tests/test_api_description.py` checks the ones marked "checked".

## Names (chapter 3)

- JSON is camelCase: fields, query parameters, form fields. Python is snake_case, and the two are the same name. Checked.
- A request is read in camelCase only. A field sent in snake_case is treated as absent. Checked.
- No abbreviations in a name or a path: `organizations`, `documentKind`, `maxResults`, `reference`. `id` is the exception. Checked for the names the API had before.
- A time ends in `Time` and uses no past tense: `createTime`, `startTime`, `endTime`, `deleteTime`.
- A measured value carries its unit: `sizeBytes`.
- A boolean is an affirmative adjective or past participle: `deleted`, `done`, `ambiguous`, `reviewRequired`. Not a verb phrase, a negative or an `is` prefix.
- A collection in a path is a plural noun in camelCase: `experiences`, `items`, `operations`.

## Data types (chapter 5)

- A field that holds one of a fixed set is a string, with every value listed in its description. It is not an enum type in the API description. Inside the code it is an enum, annotated `Annotated[TheEnum, AS_STRING]`. Checked.
- The values are UPPER_SNAKE_CASE, with the words separated: `BOTTOM_LEFT`. Checked for upper case.
- A value from the parser's own open vocabulary is passed through in the parser's spelling, and its description says so. An element's `label` is the one case.
- A string that a caller sends has a maximum length: in a body, a query parameter and a path. A list a caller sends has a maximum length.
- A missing field and a `null` field mean the same. An optional field of a request accepts `null` and reads it as left out.

## Identifiers (chapter 6)

- An identifier never changes and is never reused. The organization's slug, `default`, is an identifier.
- The field is `id`. A reference to another resource is `<resource>Id`: `experienceId`, `itemId` (chapter 13).

## Resources and standard methods (chapters 4 and 7)

- The hierarchy is organization, experience, item. A child's route is under its parent, and a child cannot be reached while its parent is deleted.
- An operation is not a child of an experience. It is read while the experience of its item is deleted, and its `result` still holds the item. The book's notes do not cover this case.
- Create is `POST` on the collection and returns the resource, or an operation when the work is long.
- Get and List are `GET` and change nothing. List returns no count.
- Delete of something that does not exist answers 404. Deleting an item, which is gone for good, answers 204 with no body.
- A resource the caller may not see answers 404, never 403.
- Experiences and items have no Update: nothing about them is changed after creation. One exception is accepted: uploading the bytes of an item whose last operation failed, or has been unfinished for 30 minutes, retries it, and the item takes the new upload's name, media type and `itemDate`. A `READY` item is never changed.
- Uploading bytes an experience already holds answers 200 with the operation that read them, and creates nothing.

## Custom methods (chapter 9)

- A custom method is `POST` on `…/{resource}:verb`: `:search`, `:undelete`. Its route is registered before any route with the same HTTP method whose path could match it.

## Long-running operations (chapter 10)

- A method that starts long work returns an `Operation`, not the resource.
- An operation has `id`, `done`, `result` and `metadata`. `result` is `null` until `done` is true, then the resource or an error with `code`, `message` and `details`. Checked.
- A failure of the work is in `result`. The HTTP status of reading the operation is still 200.
- Operations are a top-level collection: `/v1/operations/{operation}`.
- `metadata` says what the operation does and how far it has come: `type`, `itemId`, `state`, and its times.

## Sub-resources (chapter 12)

- Data that is large, or written on its own schedule, is a singleton sub-resource: one per parent, no id of its own, read at a path under the parent. An item's profile is `…/items/{item}/profile`.

## Polymorphism (chapter 16)

- A resource whose sort decides which of its fields apply has a string field `type`, fixed at creation. An item has one.
- An experience's `experienceType` is not such a field. Every experience has the same fields, and the value is a caller's label that selects the policy rules which apply.

## Pagination (chapter 21)

- A list takes `maxPageSize` and `pageToken`, and answers `results` and `nextPageToken`. Checked.
- `maxPageSize` is a maximum. None or 0 gives the default, 20. More than 100 is read as 100 and is not an error.
- The list has ended when `nextPageToken` is `null`, not when `results` is empty.
- A token is opaque: encrypted, and refused once altered or an hour old. Use `Cursor` in `app/domain/paging.py`. A token is not tied to the list it came from.

## Soft deletion (chapter 25)

- A resource that is soft-deleted has a boolean `deleted`, and `deleteTime`.
- Delete marks it and returns the resource. Get returns it. List leaves it out unless `includeDeleted` is true.
- `POST …:undelete` restores it and returns it.
- Deleting what is already deleted, and undeleting what is not deleted, answer 412.

## Errors

- A request that is refused answers RFC 9457 problem details with `status`, `detail` and an upper-case `code`. This is the one place the word `status` is used: it is the HTTP status.
- An operation's error has `code`, `message` and `details`, as chapter 10 has it.

## When a route needs a pattern the API does not use yet

Follow the book for it from the start.

| Need | Pattern | Chapter |
| --- | --- | --- |
| Change part of a resource | `PATCH` with a `fieldMask` | 7, 8 |
| Return part of a resource | A `fieldMask` query parameter on Get | 8 |
| See, wait for or stop operations | `GET /v1/operations`, `GET …:wait`, `POST …:cancel` | 10 |
| Several resources in one request | `POST …/{collection}:batchCreate`, all or nothing | 18 |
| Delete by a condition | `POST …/{collection}:purge` with `filter` and `force` | 19 |
| Narrow a list | A `filter` string on List | 22 |
| Remove a deleted resource for good | `POST …:expunge`, and `expireTime` | 25 |
| Make a retry safe | A `requestId` field in the request | 26 |
| Check a request without doing it | A `validateOnly` field in the request | 27 |
