# Capstone 3: Coding agent

Build an agent that is given a repository and a task, reads the code, edits it, runs the tests,
and keeps going until they pass. Then find out how often "the tests pass" means "it is right".

**Time:** 15 to 25 hours. **Before you start:** modules
[03](../../modules/03-tools-and-agent-loop/README.md),
[05](../../modules/05-memory-and-state/README.md),
[10](../../modules/10-evals-and-observability/README.md) and
[11](../../modules/11-safety-and-security/README.md).

## Read this first: a subprocess is not a sandbox

This agent runs tests, and tests are code. Some of that code was written by a model. In this
project it runs as an ordinary process **with your user's permissions**. The workspace limits what
the agent's *file tools* can touch. It does not limit what the *code it writes* can do. That code
could read your SSH keys or send them somewhere.

What the reference does and does not do:

| Protection | Stops | Does not stop |
|---|---|---|
| Temporary copy of the repository | damage to your files by the edit tools | code that writes to other paths |
| Path checks, protected tests | the tools leaving the workspace or editing tests | the same, done by code during a test run |
| Environment without your variables | keys leaking through environment variables | code that reads key files from disk |
| Timeout that kills the process group | endless loops, forgotten child processes | a process that starts its own session |
| Tampering check afterwards | accepting work that altered the tests | the alteration itself |

That is acceptable for the practice tasks here, whose code you can read. For a repository or a task
you do not fully trust, including issues written by strangers, run the whole program in a
container or virtual machine with no network, no credentials and no mounted home folder. The
first extension does that. Do it before you use this agent for real work.

## Scenario

Your team has a backlog of small, well-tested bugs. You want an agent to take a first pass at each
and hand over a small diff with an honest summary. A reviewer's time is what you are saving, so a
wrong fix that looks right costs more than no fix.

## Requirements

1. Work on a private copy. Never change the original.
2. Offer six narrow tools and no general shell.
3. Refuse paths outside the workspace, including through links. Test files are read-only.
4. Run the full suite *yourself* before calling a task solved.
5. Feed failures back, up to three attempts, and stop early when nothing changes.
6. End in exactly one status: `solved`, `failed`, `stuck` or `tampered`.
7. Score the agent on tests it has never seen.

## Architecture

```mermaid
flowchart TD
    T[Task + repository] --> W[Workspace:<br/>private copy]
    W --> A[Agent loop]
    A <-->|list, read, search,<br/>edit, create, run_tests| W
    A -->|says it is done,<br/>or out of steps| V[Run the full suite ourselves]
    V --> X{Test files changed?}
    X -->|yes| TA[tampered]
    X -->|no| P{Passed?}
    P -->|yes| S[solved]
    P -->|no| D{Diff changed since<br/>last attempt?}
    D -->|no| ST[stuck]
    D -->|yes, tries left| A
    D -->|yes, none left| F[failed]
```

There are two loops. In the inner one the model decides what to do next. The outer one is
ordinary code: it decides whether the work is finished. Keep them apart. A model that marks its own
work will, now and then, pass itself.

| File | Role | Milestone |
|---|---|---|
| `workspace.py` | files, edits, diffs, limits | 1 |
| `runner.py` | tests in a limited process | 2 |
| `tools.py` | what the model can call | 3 |
| `agent.py` | the outer loop | 4 |
| `evals.py` | a benchmark with hidden tests | 5 |

## Getting started

Work in `starter_app/`. You need Linux, macOS or WSL, because the runner uses process groups.

```bash
# from the repository root
uv run pytest capstones/03-coding-agent -k Milestone1        # your code
LAB=solution uv run pytest capstones/03-coding-agent         # the reference
uv run python capstones/03-coding-agent/starter.py           # fix one practice task
uv run python capstones/03-coding-agent/starter.py --evals   # score all of them
```

With no API key, `offline_coding_model.py` replays recorded sessions, mistakes included.

## Milestones

### 1. Workspace

`resolve` is the security boundary for the file tools, so everything goes through it. Resolve the
path first, then compare *paths*. As strings, `/work/repo-secrets` starts with `/work/repo`.

`edit` replaces one exact, unique piece of text. This is a deliberate choice of interface. Line
numbers go stale after the first edit. Rewriting whole files is slow, costs output tokens and
drops code by accident. An exact match fails loudly when the model's picture of the file is
wrong, and that is when you want a failure.

Every error says what to do next. "That text occurs 2 times: include more lines around it" gets a
correct second try. "Edit failed" does not.

### 2. Test runner

Pass an argument list, never a shell string, because the target comes from the model. Put `./` in
front of it, or a target of `--version` is read as an option: pytest prints its version, exits
with 0, and you report a pass. The usual `--` separator does not help here, because pytest looks
for `--version` everywhere on the command line. A test for this is how the author found out.

Kill the process *group* on timeout. Then check exit codes: 5 means that no tests ran, which is not
a pass. Shorten output from the middle, since the first failure and the summary are at the ends.

### 3. Tools

These are thin wrappers, and the descriptions do the work. Try leaving out the note that line
numbers are not part of the file, then watch a real model paste them into an edit.

### 4. The outer loop

Work, verify, feed back, repeat. Two of the tests describe how this goes wrong in practice:

- the agent says "All tests pass!" and they do not
- the tests are green because the code under test rewrote the test file

Check for tampering *before* you check whether the tests passed.

### 5. Benchmark

Each task has visible tests, which the agent can read, and hidden ones, which are copied in after
it finishes. The reference with the offline recordings:

```
task             status    visible  hidden  lines steps
cart-discount    solved    pass     FAIL        2     6
interval-merge   solved    pass     pass       15     6
slugify-bug      solved    pass     pass        4     9

solved 2 of 3 (hidden tests)
```

Look at `cart-discount`. Status `solved`, tests green, tidy two-line diff, and wrong: the task
also said how to round, no visible test covered it, and the agent did not mention it. This gap
between visible and hidden is the most useful number your benchmark produces. Everyone who
uses a coding agent runs into it.

## Finished when

- all tests pass
- a real model has run the benchmark at least five times, and you report the pass rate for each task,
  not only the best run
- you have added five tasks from real bugs you have met, each with hidden tests
- you have changed one thing (a prompt, a tool description, a limit) and measured the effect
- you have written half a page on a failure: what the trace showed and what you did about it

## Rubric

| Area | Meets the bar | Stands out |
|---|---|---|
| Safety (30%) | all milestone 1 and 2 tests; limits described honestly | runs in a container with no network |
| Agent loop (25%) | independent check, feedback, four clear endings | recovers from its own bad edits |
| Evaluation (25%) | 8+ tasks, repeated runs, hidden tests | explains the visible-to-hidden gap by cause |
| Tools (10%) | errors that lead to a correct next step | a tool changed because of what traces showed |
| Code (10%) | small and readable; no leftovers | a reviewer could merge its diffs as they are |

## Extensions

1. **A real sandbox.** Make `run_tests` start a container with no network, a read-only base image,
   memory and process limits, and only the workspace mounted. Write a test that proves code
   inside cannot open a network connection.
2. **Reviewer agent.** Give a second model the task and the diff, but not the conversation. Does it
   catch the rounding mistake? How often does it object to good fixes?
3. **Context management.** Long sessions fill up with old test output. Clear it using
   [module 05](../../modules/05-memory-and-state/README.md) and measure tokens and pass rate.
4. **Requirements checklist.** Have the agent list each requirement in the task and say how it
   checked it. See whether the hidden pass rate improves.
5. **Issue to pull request.** Read an issue and open a draft pull request. Issue text is untrusted
   input, so do the first extension before this one.
