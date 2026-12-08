---
title: Create an experience
audience: user
workflow: create-experience
covers:
  - app/api/experiences.py
  - app/api/deps.py
  - app/api/errors.py
  - app/api/paging.py
  - app/services/experiences.py
  - app/domain/experience.py
  - app/domain/paging.py
  - app/domain/errors.py
  - app/domain/problem.py
  - app/domain/states.py
  - app/domain/principal.py
---
# Create an experience

## What you get

An experience: an empty container with an id, to which you then [add the documents](add-items.md) of one instance. [Concepts](concepts.md) says what an experience is.

## Who can do this

There is no sign-in. Anyone who can reach the API can do this, and acts as the one built-in user in the one organization, `default`. Every caller sees every experience.

## Before you start

- The application is running. [Getting started](../build/getting-started.md) says how to start it. The API answers at `http://127.0.0.1:8000`.
- You have a name for the kind of instance, such as `loan_application`. It is 1 to 100 characters: lowercase letters, digits, `_` and `-`.

## Steps

1. Send the kind of instance to the experiences route. Field names are camelCase.

   ```
   curl -X POST http://127.0.0.1:8000/v1/organizations/default/experiences \
     -H 'content-type: application/json' \
     -d '{"experienceType": "loan_application"}'
   ```

   The answer has the status 201 and the new experience:

   ```
   {
     "id": "8f7d9203-8945-481a-a88d-5a99d948c689",
     "experienceType": "loan_application",
     "deleted": false,
     "createTime": "2026-12-08T00:34:57.969394Z",
     "deleteTime": null
   }
   ```

2. Keep the `id`. The other routes take it in their path.

## The result

| Field | Meaning |
| --- | --- |
| `id` | The id the other routes take in their path |
| `experienceType` | The kind of instance you gave |
| `deleted` | `false`, until you delete the experience |
| `createTime` | When it was created |
| `deleteTime` | When it was deleted. `null` while it is not deleted |

### Read and list

| To | Send | You get |
| --- | --- | --- |
| Read one experience | `GET /v1/organizations/default/experiences/{id}` | The experience, deleted or not |
| List experiences | `GET /v1/organizations/default/experiences` | A page of experiences, newest first |

A list answers with `results` and `nextPageToken`.

- **`maxPageSize`** is the most experiences one page may hold. Leave it out, or send 0, for 20. A number over 100 is read as 100.
- **`nextPageToken`** is `null` on the last page. Otherwise send it back as `pageToken` to get the next page. A page can hold fewer results than you asked for, so stop when the token is `null`.
- **A token stops working** an hour after it was made, and when the application restarts. Start again from the first page.
- **`includeDeleted=true`** also lists deleted experiences.

### Delete and undelete

| To | Send | You get |
| --- | --- | --- |
| Delete one experience | `DELETE /v1/organizations/default/experiences/{id}` | Status 200 and the experience, with `deleted` `true` and a `deleteTime` |
| Undelete it | `POST /v1/organizations/default/experiences/{id}:undelete` | Status 200 and the experience, with `deleted` `false` |

A deleted experience leaves the list. You can still read it by its id. Its items, their profiles, uploads to it and searches in it answer 404 until you undelete it. Nothing is removed: after an undelete, its items are there as before.

## If something goes wrong

Every error is a JSON document with a `status`, a `detail` for a person and a `code` for a program.

| Status and `code` | Cause | Fix |
| --- | --- | --- |
| 422 `INVALID_REQUEST` | The request is not valid. `errors` lists each fault, such as `body.experienceType`. A field named in snake_case, such as `experience_type`, counts as missing | Correct the field each entry names |
| 404 `ORGANIZATION_NOT_FOUND` | The path names an organization other than `default` | Use `default` |
| 404 `EXPERIENCE_NOT_FOUND` | No experience has that id | Check the id |
| 412 `EXPERIENCE_ALREADY_DELETED` | You deleted an experience that is already deleted | Nothing. It is deleted |
| 412 `EXPERIENCE_NOT_DELETED` | You undeleted an experience that is not deleted | Nothing. It is not deleted |
| 400 `INVALID_PAGE_TOKEN` | `pageToken` is not a `nextPageToken` this API returned, or it is more than an hour old, or the application has restarted since | Leave `pageToken` out to start from the first page |
| 404 `NOT_FOUND` | The path is not one the API has | Check the path |
| 405 `METHOD_NOT_ALLOWED` | The path exists and does not take that method | Check the method |
| 500 `INTERNAL_ERROR` | The application failed. The answer says no more | Read the API's output where it runs |

## Do it through the API

Every step on this page is an API request. With the application running, `http://127.0.0.1:8000/docs` shows each route with its fields, under **experiences**.

## What happens to your data

- **Stored:** the experience's id, its kind, whether and when it was deleted, and when it was created, in the application's database.
- **Sent to an AI provider:** nothing.
- **After you delete an experience:** its row is marked deleted and kept. Its documents, their text and their uploaded files stay stored, and an undelete makes them reachable again. Nothing removes them for good.
