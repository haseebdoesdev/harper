# 2. The roadmap and how to study

## The problem

AI engineering has too much to learn and no agreed order. New frameworks appear monthly, half the
tutorials you find are out of date, and it is easy to spend three months watching videos and still be
unable to build anything.

The way out is to notice that the field changes at two speeds. Framework APIs, model names and prices
change constantly. The ideas underneath hardly change at all: tokens, context, tools, loops,
retrieval, evaluation, isolation. This course teaches the slow layer first, by having you build each
piece yourself, and only then shows you the fast layer. Once you have written an agent loop, a new
agent framework is an afternoon's reading.

## The map

```mermaid
flowchart TD
    subgraph F[Foundations]
      M00[00 Orientation] --> M01[01 LLM fundamentals] --> M02[02 Prompt and context]
    end
    subgraph C[Core skills]
      M03[03 Tools and agent loop] --> M04[04 RAG] --> M05[05 Memory and state]
    end
    subgraph S[Systems]
      M06[06 Workflows] --> M07[07 MCP] --> M08[08 Frameworks] --> M09[09 Multi-agent]
    end
    subgraph P[Production]
      M10[10 Evals] --> M11[11 Security] --> M12[12 Production]
    end
    subgraph D[Depth]
      M13[13 Open models] --> M14[14 Architecture]
    end
    F --> C --> S --> P --> D
```

| Phase | Modules | After it you can |
|---|---|---|
| Foundations | 00, [01](../../01-llm-fundamentals/README.md), [02](../../02-prompt-and-context-engineering/README.md) | call models reliably, get structured data out, estimate cost |
| Core skills | [03](../../03-tools-and-agent-loop/README.md), [04](../../04-rag-and-vector-search/README.md), [05](../../05-memory-and-state/README.md) | build a single agent that uses tools, searches documents and remembers |
| Systems | [06](../../06-workflows-and-patterns/README.md), [07](../../07-mcp/README.md), [08](../../08-agent-frameworks/README.md), [09](../../09-multi-agent-systems/README.md) | choose between patterns, connect to external systems, use the main frameworks |
| Production | [10](../../10-evals-and-observability/README.md), [11](../../11-safety-and-security/README.md), [12](../../12-production/README.md) | measure quality, defend against attacks, deploy and operate |
| Depth | [13](../../13-open-models-and-multimodal/README.md), [14](../../14-ai-architecture/README.md) | run and fine-tune open models, design and defend whole systems |

The topics were chosen by comparing the
[AI Engineer](https://roadmap.sh/ai-engineer) and [AI Agents](https://roadmap.sh/ai-agents) roadmaps
with what popular agent courses teach, then adding the parts that production work demands and
roadmaps often skip: evaluation statistics, durable execution, cost modelling and architecture
reviews.

### Which modules depend on which

Modules 01 to 03 are the trunk. Everything else assumes them, so do not skip them. After that you have
some freedom:

- **04 and 05** can be done in either order.
- **07** needs only 03.
- **10** can be done straight after 04. If you are already building something at work, do it early. It
  is the module most people wish they had done sooner.
- **13** needs only 01 and 02.
- **14** and the capstones expect everything else.

## How a module works

Every module has the same three parts.

**Lessons** explain one topic each. They go from the problem to the intuition to working code to
what goes wrong. Type the code out and run it. Each ends with questions that need thought: write your
answer down before you unfold ours.

**Labs** are where the learning happens. Each lab folder has four files:

| File | Purpose |
|---|---|
| `README.md` | the brief, in steps |
| `starter.py` | your workspace: signatures are given, bodies raise `NotImplementedError` |
| `test_lab.py` | tests that tell you when a step is right |
| `solution.py` | a complete reference answer |

The loop is: read a step, write the code, run the tests, read the failure, repeat.

```bash
uv run pytest modules/00-orientation/labs/lab01_first_agent -k step1
```

`-k step1` runs only the tests for step 1. Drop it to run them all.

**Quizzes** close each module. If you score below about 70%, reread the lessons behind the questions
you missed before going on.

### Using the solution well

Try each step for at least 20 minutes before opening `solution.py`. Being stuck is not wasted time.
Trying to produce an answer, even a wrong one, makes the explanation stick far better than reading it
cold. When you do look, read only the function you are stuck on, close the file, and write it
from memory. After you pass, compare: if yours differs, work out whether the difference matters.

### Using AI assistants while you learn

You are learning to build with AI, so it would be odd to ban it. But an assistant can finish any lab
here in a minute, and then you will have learned nothing. A rule that works:

- **Good:** "Explain this error." "Quiz me on attention." "Review my solution, but give hints and not
  code." "What edge case do these tests miss?"
- **Bad:** "Implement step 3."

From the capstones onward, use every tool you like. By then you can judge what it gives you.

## Study plans

Estimated time is about 8 to 14 hours a module including labs, and 15 to 25 hours a capstone. Beginners
to Python should add half again. Pick a plan, write the dates down, and adjust after two weeks once
you know your real pace.

### Steady: 16 weeks, 10 to 12 hours a week

For people with a job. For example, two weekday evenings of two hours, and a longer weekend session
for labs.

| Week | Work | Finish the week able to |
|---|---|---|
| 1 | 00, start 01 | run every lab, explain a token |
| 2 | 01 | write a client that survives failures |
| 3 | 02 | extract validated data from messy text |
| 4 | 03 | write an agent loop from memory |
| 5 | 04 | answer from documents, with citations |
| 6 | 05 | keep a long conversation inside its budget |
| 7 | 06 | pick the right pattern and say why |
| 8 | 07, catch up | publish your own MCP server |
| 9 | Capstone 1 | show someone a research agent |
| 10 | 08 | build the same agent in three frameworks |
| 11 | 09 | say when *not* to use several agents |
| 12 | 10 | put a number on quality |
| 13 | 11 | attack your own agent, then defend it |
| 14 | 12 | deploy an agent behind an API |
| 15 | 13, 14 | size a system and cost it |
| 16 | Capstone 2 or 3 | have a portfolio project |

### Intensive: 6 weeks, 30 to 35 hours a week

For people between jobs, or on a sabbatical.

| Week | Work |
|---|---|
| 1 | 00, 01, 02 |
| 2 | 03, 04, 05 |
| 3 | 06, 07, and capstone 1 |
| 4 | 08, 09, 10 |
| 5 | 11, 12, 13 |
| 6 | 14, and capstone 2 or 3 |

Intensive study fails by forgetting, not by lack of hours. Start each morning by redoing one lab
function from the day before, from a blank file.

### Targeted: 2 to 4 weeks

For experienced engineers with a specific need. Do 01 to 03 quickly (skip a lesson if you can answer
its *Check yourself* questions), and then:

| Your goal | Modules |
|---|---|
| Ship a document Q&A feature | 04, 10, 11, 12 |
| Build an internal agent | 05, 07, 10, 11 |
| Prepare for interviews | 04, 06, 10, 14, and [docs/INTERVIEW-PREP.md](../../../docs/INTERVIEW-PREP.md) |
| Lead or review AI projects | 06, 10, 11, 14, capstone 4 |

### Work out your own finish date

The lab in this module builds an agent that does this sum for you. The sum itself is simple:

```python
import math

module_hours = 14 * 11 + 5  # fourteen full modules plus this one
capstone_hours = 2 * 20
for pace in (6, 12, 35):
    print(pace, "hours a week:", math.ceil((module_hours + capstone_hours) / pace), "weeks")
```

```text
6 hours a week: 34 weeks
12 hours a week: 17 weeks
35 hours a week: 6 weeks
```

Six hours a week is a real plan too. Consistency beats intensity. What does not work is two hours,
because you spend most of each session remembering where you were.

## Habits that pay off

**Keep an engineering log.** After each session write three lines: what you built, what surprised you,
what you do not understand yet. The third line is your agenda for next time. In an interview six
months from now, the second line is your best material.

**Commit your work.** Work on your own fork or branch and commit after each lab. Your history becomes
evidence that you can build things.

**Break things on purpose.** After passing a lab, delete a line and predict which test will fail. If
you predict wrongly, you have found something you did not understand.

**Read transcripts.** From module 03 on, print the full list of messages your agent sent and received,
and read it. Nearly every agent bug is visible in the transcript, and nearly nobody looks.

**Check dates.** Prices, model names and SDK calls in this course were checked in December 2026. If
something does not work, look at the provider's current documentation before assuming that you made a
mistake.

## What goes wrong

**Collecting instead of building.** Bookmarks, courses and starred repositories feel like progress. The
test is whether you can write it from a blank file.

**Skipping to frameworks.** You can build a demo with a framework on day one, and you will be helpless
when it misbehaves on day two, because you cannot see what it sends to the model.

**Perfectionism in the early modules.** You do not need to derive the transformer before calling an API.
If a detail in module 01 will not settle after an honest hour, note it in your log and continue. It
often makes sense later, when you need it.

**Studying alone in silence.** Explain one idea a week to somebody else, in writing or out loud.
Whatever you cannot explain is what to study next.

## When not to follow the plan

If you have a real problem at work that needs a model, let it lead. Do modules 01 to 03, build the
simplest version, then take the modules in the order your problem demands them. A real project with
real users will teach you things that no course can. Come back for the modules you skipped.

## Check yourself

1. Why does the course have you write an agent loop by hand in module 03 but not touch frameworks until
   module 08?
2. You have eight hours a week and one month, and your team is about to launch a document Q&A feature.
   Which modules would you do, in what order?
3. You passed all the tests of a lab after reading the solution. What should you do next?

<details>
<summary>Answers</summary>

1. The loop is the stable idea, and frameworks are changing implementations of it. Knowing the loop lets
   you judge a framework, debug it, and replace it.
2. About 32 hours, so roughly three modules. Skim 01 and 02 for tokens, context and structured output,
   then do 04 in full, then 10 so that you can measure answer quality before launch. Read the prompt
   injection lesson of 11 before you ship. You will have to leave the rest for later.
3. Close the solution and write it again from an empty starter, a day later if possible. Passing after
   reading shows that you can follow the answer, not that you can produce it.

</details>

## Next

[Lesson 3: Set up your environment](03-environment-setup.md)

## Further reading

- [AI Agents roadmap](https://roadmap.sh/ai-agents), roadmap.sh.
- [AI Engineer roadmap](https://roadmap.sh/ai-engineer), roadmap.sh.
- [Course syllabus](../../../docs/SYLLABUS.md), every lesson and lab in one table.
