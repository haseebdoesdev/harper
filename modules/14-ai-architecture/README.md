# Module 14: AI architecture

You can now build agents, retrieval, evals and services. This module is about deciding *which* of them to build, how big, at
what risk, and how to convince other people that you are right. It covers the work an AI architect does before and around
the code.

It leans on arithmetic and on writing. Both are quicker to learn than they look, and few engineers practise either.

## What you will be able to do

- Turn a vague request into requirements with numbers, and say no with evidence when that is the right answer.
- Choose between five reference architectures and explain what each extra step of complexity buys.
- Draw the trust boundaries on a design, and break the combinations that lead to data theft.
- Decide what to build, buy and share across teams, and set governance that matches the risk.
- Model tokens, cost, concurrency and rate limits, and find the assumption that matters most.
- Write decision records people still trust a year later, and run a review that finds real problems.

## Before you start

You need [module 03](../03-tools-and-agent-loop/README.md) (agents),
[module 04](../04-rag-and-vector-search/README.md) (retrieval),
[module 06](../06-workflows-and-patterns/README.md) (workflows),
[module 10](../10-evals-and-observability/README.md) (evals),
[module 11](../11-safety-and-security/README.md) (security) and
[module 12](../12-production/README.md) (production). If you are preparing for interviews, you can read this module first
and use it as a map of what to study.

**Time:** 10 to 12 hours, plus the capstone.

## Lessons

| # | Lesson | The question it answers |
|---|---|---|
| 01 | [The AI architect's job](lessons/01-the-ai-architects-job.md) | Which decisions deserve care? |
| 02 | [Requirements and feasibility](lessons/02-requirements-and-feasibility.md) | Should this exist, and what must be true? |
| 03 | [Reference architectures](lessons/03-reference-architectures.md) | What shape is it? |
| 04 | [Build, buy, platform and governance](lessons/04-build-buy-platform-governance.md) | What do we own, share and allow? |
| 05 | [Capacity and cost modelling](lessons/05-capacity-and-cost-modelling.md) | What will it cost, and what breaks first? |
| 06 | [Decision records and design reviews](lessons/06-decisions-and-design-reviews.md) | How do we decide well and remember why? |
| 07 | [Worked case studies](lessons/07-case-studies.md) | What does this look like in practice? |

## Labs

| Lab | You build | Time |
|---|---|---|
| [01 Capacity planner](labs/lab01_capacity_planner/README.md) | A model of tokens, cost, concurrency, queues and quotas, with sensitivity analysis | 2 h |
| [02 Design review assistant](labs/lab02_design_review/README.md) | A linter plus parallel model reviewers whose findings must quote the document | 2 h |

Do lab 01 after lesson 05 and lab 02 after lesson 06. Then take the [quiz](quiz.md).

## Where this leads

[Capstone 04: the architecture dossier](../../capstones/04-architecture-dossier/README.md). You take a realistic brief and
produce the full set of documents an architect would, checked by a validator you write.
