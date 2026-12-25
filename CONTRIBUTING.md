# Authoring guide

How every module in this course is written. `scripts/check_course.py` enforces the parts a
script can check.

## Layout

```
modules/NN-name/
  README.md            what you will be able to do, prerequisites, time, lesson and lab tables
  lessons/01-topic.md  read in order
  labs/lab01_name/
    README.md          the brief
    starter.py         what the learner edits
    solution.py        a complete reference answer
    test_lab.py        tests that both files are run against
  quiz.md              8 to 12 questions, answers folded in <details>
capstones/NN-name/     same four lab files, or a package (see "Capstones")
```

Labs and capstones may have extra files (data, fixtures, helper modules).

## Lessons

- Teach from first principles. Assume solid Python and nothing about AI beyond earlier modules.
- Order: the problem, the intuition, the mechanism, working code, what goes wrong, when *not* to
  use it. Define each term where it first appears.
- 1,500 to 3,000 words each. Depth comes from worked examples with real numbers, traces and
  failure cases, never from padding.
- Every code block must run or be clearly a fragment. Show the actual output of code you ran.
- Use Mermaid for diagrams, only where the shape matters (loops, message flows, architectures).
- End with **Check yourself** (3 to 5 questions that need thought, answers in `<details>`), a link
  to the next lesson or lab, and **Further reading** (primary sources, links you have opened).
- Plain, direct sentences. No hype, no filler, no emoji.

## Facts

This field moves monthly. Check anything version-dependent (SDK calls, model names, prices, spec
versions, benchmark numbers) against current docs or the installed package, not memory. Date it
when it will age. If you cannot verify something, leave it out or say so.

## Labs

- Build something real, in steps. Each step in the README says what to build, why, and how to know
  it works. End with stretch goals.
- `starter.py` has full signatures, types and docstrings. The parts to write are
  `raise NotImplementedError("Step 2: ...")`. It must import cleanly.
- `solution.py` has the same public names. It is the code learners will copy, so keep it exemplary.
- `test_lab.py` takes everything through the `lab` fixture (`lab.my_function`), never by importing
  `starter` or `solution`. Test behaviour and the mistakes learners really make.
- Everything runs offline with no API key: use `FakeLLM`, `HashEmbedder` and local servers. Tests
  must be deterministic, quick (a few seconds per lab) and never touch the network.
- `solution.py` has a `main()` demo under `if __name__ == "__main__":` using
  `get_llm(fallback=[...])`, so it works offline and against a real model.
- Before module 03 teaches it, a lab must not import what it asks the learner to build.

## Capstones

A capstone is a small project, not an exercise. Use a package per target so it can span files:
`starter.py` and `solution.py` re-export the public names from `starter_app/` and `solution_app/`
if one file would be unwieldy. The README is a project brief: scenario, requirements, architecture,
milestones, rubric, and extensions.

## Checking your work

```bash
uv sync --all-extras
uv run ruff format . && uv run ruff check .
uv run python scripts/check_course.py modules/03-tools-and-agent-loop   # or no path for all
```
