# Lab 3: Evaluator-optimizer

You will build a loop that writes a text, checks it with code, has it judged against criteria, and revises it until it passes or stops being worth it. It never returns a worse draft than its best.

**You will practise:** checks in code, structured judging, stopping rules, tracking the best result. **Time:** 2 to 3 hours. **Read first:** [Lesson 5](../../lessons/05-evaluator-optimizer.md).

## Run it

```bash
uv run pytest modules/06-workflows-and-patterns/labs/lab03_evaluator_optimizer
uv run python modules/06-workflows-and-patterns/labs/lab03_evaluator_optimizer/solution.py   # demo
```

The writer and the evaluator are separate parameters, so they can be different models, and the tests can script each one.

## Step 1: checks

`max_words`, `must_mention` and `no_phrases` each *return a function* that takes a draft and returns a problem or `None`. Write problems that the writer can act on: "too long: 55 words, the limit is 40" is better than "too long".

**Watch out:** `no_phrases("art")` must not object to "smart". Match whole words, and use `re.escape` for phrases that contain special characters.

## Step 2: `judge`

Parse a `Critique`, with the task and the draft inside tags. Then verify it: every criterion scored exactly once, and all scores from 1 to 5. Otherwise raise `LLMError`. Compare *sorted lists* of names, not sets, or a criterion scored twice goes unnoticed.

## Step 3: `evaluate`

1. Run all checks. If any fail, return score 0 with *all* problems and do not call the model.
2. Judge the draft and compute the weighted average.
3. The draft passes if no criterion is below 4. List the weak ones with their fix, or with the evidence if there is no fix.

**It works when** `test_score_is_weighted_and_verdict_computed_in_code` passes: scores of 5 (weight 1) and 3 (weight 3) give 14 / 4 = 3.5.

## Step 4: `revise_prompt`

Include the task, the best draft and its problems, and ask to keep everything else. Leave out earlier drafts.

## Step 5: `refine` and `_rank`

For each round, up to `max_rounds`:

1. Write a first draft, or revise the *best* attempt so far. Raise `LLMError` if the writer was cut off.
2. Evaluate it and record the attempt.
3. If it ranks higher than the best, it becomes the best and the count of stale rounds returns to zero. Otherwise add one.
4. Stop with `"passed"` or, after `patience` stale rounds, with `"no_progress"`.

`_rank` returns a tuple for comparison: passed, then score, then fewer problems. The third part matters for drafts that fail the checks. They all score 0, and going from three problems to one is progress.

**It works when** all tests pass. `test_best_draft_wins_not_the_last` and `test_revision_starts_from_the_best_draft` catch the two classic mistakes.

## Try it for real

Write criteria for something you often write, such as a commit message or a status update. Then test the evaluator before you trust the loop: give `evaluate` one text that you like and one that you broke on purpose. If the scores are close, sharpen the criteria.

Then run `refine` ten times and note the number of rounds. If the first draft usually passes, you do not need the loop.

## Stretch goals

1. **Best of n.** Generate three first drafts in parallel, evaluate them all, and refine only the best.
2. **A real evaluator.** Replace the judge with code execution: the task is a Python function, and the evaluation runs tests in a subprocess. (Read [module 11](../../../11-safety-and-security/README.md) before you run untrusted code.)
3. **A budget.** Add up token usage, and stop when a limit is reached.
4. **Calibrate.** Rate 20 drafts yourself, compare with the judge, and compute how often you agree within one point.
