# Capstones

Four projects that combine what the modules teach one piece at a time. Each is big enough to show an
employer and small enough to finish.

| Project | You build | Main skills | Time | After module |
|---|---|---|---|---|
| [1. Deep research agent](01-deep-research-agent/README.md) | planner, parallel researchers, a report whose citations are checked | orchestration, grounding, evals | 12 to 20 h | 10 |
| [2. Support platform](02-support-platform/README.md) | multi-tenant agent with refunds, approvals, MCP tools and an API | security, isolation, serving | 20 to 30 h | 12 |
| [3. Coding agent](03-coding-agent/README.md) | an agent that edits code until the tests pass, and a benchmark for it | tool design, verification, limits | 15 to 25 h | 11 |
| [4. Architecture dossier](04-architecture-dossier/README.md) | a system design with estimates, decisions and risks | architecture, cost, communication | 10 to 15 h | 14 |

**Short of time?** Do number 2 if you want an engineering job, or number 4 if you are moving towards
architecture. Number 1 is the gentlest start.

## How to work

1. Read the whole brief, then sketch the design yourself before looking at ours.
2. Work through the milestones in order in the starter files. Projects 1 to 3 have tests for each one:
   `uv run pytest capstones/01-deep-research-agent -k Milestone1`.
3. Get everything working offline, then switch to a real model. Expect new failures: that is where
   most of the learning is.
4. Keep an experiment log from the first real run: what you changed, why, and what the scores did.
5. Compare with the reference only after a milestone passes. Where yours differs, decide which
   is better and why.

Passing the tests is the halfway point. Each brief has a "finished when" list or a rubric that
asks for the rest: your own eval cases, measurements with a real model, and an honest account of
what does not work.

## Presenting your work

Someone deciding whether to interview you will spend about two minutes on the repository. Lead with:

- one sentence on the problem and one diagram
- a table of eval results, with the date, the model and the number of runs
- the most interesting failure you found and how you fixed it
- known limits, in your own words

Say that you built it as part of a course, and point out what you added. Your extensions, eval cases
and experiment log are what set your version apart.
