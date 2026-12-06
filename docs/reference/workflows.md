---
title: Workflows
audience: everyone
generated: true
---
# Workflows

:::info[Generated page]

Written by `ops/gen_docs.py`. Do not edit it. Change the source, then run `uv run poe docs-gen`.

:::

Everything a person or a program can do with Context RAG, and whether it works yet. Generated from `docs/workflows.toml`.

## Start

| Workflow | For | Status | First release |
| --- | --- | --- | --- |
| Sign in | User | Planned |  |

## Prepare an instance

| Workflow | For | Status | First release |
| --- | --- | --- | --- |
| [Create an experience](../use/create-experience.md) | User | Works, page in progress | Required |
| [Add documents to an experience](../use/add-items.md) | User | Works, page in progress | Required |
| Check what an experience is missing before evaluating it | User | Planned |  |

## Evaluate

| Workflow | For | Status | First release |
| --- | --- | --- | --- |
| Evaluate an experience against a policy | User | Planned | Required |
| Read a completed questionnaire and its citations | User | Planned | Required |
| See why an answer came out as it did | User | Planned |  |
| Ask a question about one experience | User | Planned |  |

## Validate

| Workflow | For | Status | First release |
| --- | --- | --- | --- |
| Confirm or correct every answer in a questionnaire | Validator | Planned | Required |
| Review where validators disagreed with the automation | Administrator | Planned |  |

## Manage policies

| Workflow | For | Status | First release |
| --- | --- | --- | --- |
| Create a policy and add a draft version | Policy owner | Planned | Required |
| Enter and edit the rules of a draft version | Policy owner | Planned | Required |
| Activate or retire a policy version | Administrator | Planned | Required |
| Replay past experiences against a draft policy version | Policy owner | Planned |  |

## Administer

| Workflow | For | Status | First release |
| --- | --- | --- | --- |
| Add people to an organization and set their roles | Administrator | Planned |  |
| See who read or changed what | Administrator | Planned |  |

## Integrate

| Workflow | For | Status | First release |
| --- | --- | --- | --- |
| Call the API from your own code | Integrator | Planned | Required |
| Search within one experience | Integrator | Works, page in progress |  |
| Connect an AI agent to Context RAG | Integrator | Planned |  |

## Run it yourself

| Workflow | For | Status | First release |
| --- | --- | --- | --- |
| [Install and run on your own machine](../build/getting-started.md) | Operator | Works, page in progress | Required |
| [Start over from a clean state](../build/starting-over.md) | Operator | Works, page in progress |  |
| [Change which AI model does a job](../build/configuration.md) | Operator | Works, page in progress |  |
| [Follow one AI request from start to finish](../build/tracing.md) | Operator | Works, page in progress |  |

## Improve it

| Workflow | For | Status | First release |
| --- | --- | --- | --- |
| Build a test set from validated runs | Operator | Planned |  |
| Compare a model or prompt change before adopting it | Operator | Planned |  |

## Contribute

| Workflow | For | Status | First release |
| --- | --- | --- | --- |
| [Change the code with the AI assistant](../build/ai-assistant.md) | Contributor | Works, page in progress |  |
| [Keep the docs in step with a change](../build/documentation.md) | Contributor | Works, page in progress |  |
| [Record a change for the next release](../build/releasing.md) | Contributor | Works, page in progress |  |
