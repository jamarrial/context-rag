---
title: Concepts
audience: user
covers:
  - app/domain/**
---
# Concepts

:::note[Describes the design]

The features on this page are designed and not yet built. [Workflows](../reference/workflows.md) says what works today.

:::

Context RAG answers one question: does this instance satisfy this policy, and where is the proof?

## The words

| Term | Meaning |
| --- | --- |
| Policy | A document that states requirements. Policies are kept by version |
| Criterion | One requirement or check in a policy |
| Instance | The thing being checked: one completed form, or a set of about 1 to 10 documents |
| Experience | One instance checked against one version of a policy |
| Answer | The result for one criterion |
| Questionnaire | Every answer for one experience, in the policy's order |
| Citation | A quoted passage and where it sits in its source document |
| Validator | The person who confirms or corrects every answer |

## What an answer contains

- **The criterion** being checked
- **The rule** it comes from, cited from the policy
- **A verdict**, one of four
- **The value** found in the instance, when the criterion asks for one
- **The evidence**, cited from the instance documents
- **The reasoning** that links the evidence to the verdict

## The four verdicts

| Verdict | Meaning |
| --- | --- |
| Satisfied | The instance meets the criterion, and the evidence shows where |
| Not satisfied | The instance fails the criterion. The answer cites what is wrong and the rule it breaks |
| Not enough evidence | The documents do not contain what is needed to decide. The system does not guess |
| Not applicable | The criterion does not apply to this instance |

## How citations stay honest

The AI model proposes a quote. Separate code then finds that exact quote in the stored document and records its page and position. A quote that cannot be found is rejected, and the answer becomes "not enough evidence".

## How validation works

A validator sees every answer beside its evidence and either confirms it or corrects it. The automated answer is never overwritten: both versions are kept, and each difference is recorded. Those differences are what the system learns from.

## What the system will not do

- It does not guess when evidence is missing.
- It does not treat text inside an instance document as an instruction. Instructions come only from policies.
- It does not let a model decide which rules apply. Rules are selected by policy version and date.
