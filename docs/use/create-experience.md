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

1. Send the kind of instance to the experiences route.

   ```
   curl -X POST http://127.0.0.1:8000/v1/orgs/default/experiences \
     -H 'content-type: application/json' \
     -d '{"experience_type": "loan_application"}'
   ```

   The answer has the status 201 and the new experience:

   ```
   {
     "id": "ecfc2e45-21bc-4fc4-b63c-5a49d589f9e1",
     "experience_type": "loan_application",
     "status": "active",
     "created_at": "2026-12-06T04:39:19.987833Z"
   }
   ```

2. Keep the `id`. The other routes take it in their path.

## The result

| Field | Meaning |
| --- | --- |
| `id` | The id the other routes take in their path |
| `experience_type` | The kind of instance you gave |
| `status` | Always `active`. A deleted experience is not returned by any route |
| `created_at` | When it was created |

### Read, list and delete

| To | Send | You get |
| --- | --- | --- |
| Read one experience | `GET /v1/orgs/default/experiences/{id}` | The experience |
| List experiences | `GET /v1/orgs/default/experiences` | A page of experiences, newest first |
| Delete one experience | `DELETE /v1/orgs/default/experiences/{id}` | Status 204 and an empty answer |

A list returns 20 experiences unless you give `page_size`, which may be 1 to 100. When more remain, the answer has a `next_page_token`. Send it back as `page_token` to get the next page. On the last page `next_page_token` is `null`.

A deleted experience leaves every list. Every later request that names it answers 404. See [What happens to your data](#what-happens-to-your-data) for what stays stored.

## If something goes wrong

Every error is a JSON document with a `status`, a `detail` for a person and a `code` for a program.

| Status and `code` | Cause | Fix |
| --- | --- | --- |
| 422 `invalid_request` | The request is not valid. `errors` lists each fault, such as `body.experience_type` | Correct the field each entry names |
| 404 `organization_not_found` | The path names an organization other than `default` | Use `default` |
| 404 `experience_not_found` | No experience has that id, or it has been deleted | Check the id |
| 400 `invalid_page_token` | `page_token` is not a `next_page_token` this API returned | Leave `page_token` out to start from the first page |
| 404 `not_found` | The path is not one the API has | Check the path |
| 405 `method_not_allowed` | The path exists and does not take that method | Check the method |
| 500 `internal_error` | The application failed. The answer says no more | Read the API's output where it runs |

## Do it through the API

Every step on this page is an API request. With the application running, `http://127.0.0.1:8000/docs` shows each route with its fields, under **experiences**.

## What happens to your data

- **Stored:** the experience's id, its kind, its status and when it was created, in the application's database.
- **Sent to an AI provider:** nothing.
- **After you delete an experience:** its row is marked deleted and kept. Its documents, their text and their uploaded files stay stored. Nothing removes them yet.
