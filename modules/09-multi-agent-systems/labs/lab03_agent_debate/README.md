# Lab 03: does debate beat voting?

"Ask five agents and let them discuss" sounds obviously better than asking one. You will build voting and debate, run both on 200 questions, and compare them by the only number that settles the matter: tokens per correct answer.

**Time:** 2.5 hours. **Read first:** [lesson 5](../../lessons/05-failure-modes-and-cost.md).

**Edit:** `starter.py`. **Test:**

```bash
uv run pytest modules/09-multi-agent-systems/labs/lab03_agent_debate
```

**About the numbers.** `simulated.py` provides solvers that are *simulated*. They do not reason. They answer correctly with a set probability, and three dials control how they err: `shared_bias` (how often a wrong solver gives the *same* wrong answer), `conformity` (how readily it adopts what its peers say) and `insight` (how well it can recognise a correct peer argument).
This lets you see *why* a method works. It says nothing about any real model.

## Step 1: count votes

- `normalize` makes `42`, ` 42. ` and `1,042` versus `1042` comparable. Without it, formatting differences split the vote.
- `majority` returns the winner and the counts of normalized answers. Ties go to the answer given first, which `Counter.most_common` already does. Raise `LLMError` if there are no answers.

**How to know it works:** `-k majority` passes.

## Step 2: one answer

`ask` calls `llm.acomplete(prompt, schema=Answer)` and returns the parsed answer *and the usage*. If the reply was cut off or does not validate, return `None` with the usage. You paid for it anyway, and dropping it from the accounts would flatter the expensive methods.

**How to know it works:** together with step 3, `-k "vote or unusable_reply"` passes.

## Step 3: vote

Ask all solvers at the same time with `asyncio.gather`, drop the unusable replies, take the majority and add up the usage. All solvers get the same prompt.

**How to know it works:** five solvers that take one second each should take about one second in total.

## Step 4: the prompt for a revision

`revise_prompt` shows a solver the question, its own previous answer and the peers' answers with their reasoning. The simulated solvers read these lines, so use exactly this wording for the labels:

```
Your previous answer: 72
Peer answer: 144
```

Then ask for what you want: check each line of reasoning, and change the answer only if you can name an error. Do not say how many peers agree. A line like "four of five say 144" invites the solver to give in to the majority, and then you have a slow, expensive vote.

**How to know it works:** print one and read it. It should tell the solver *how* to disagree.

## Step 5: debate

Round one is the same as a vote. Then, while there are rounds left and the solvers do not all agree, build a revision prompt for each and ask again.

- Stop as soon as everyone agrees. Further rounds cost money and change nothing.
- If a revision is unusable, keep that solver's previous answer.
- Each solver sees the others' answers from the *previous* round, so the order in which they reply does not matter.
- Count every call and all usage.

**How to know it works:** `-k "agrees or others or max_rounds or keeps"` passes.

## Step 6: keep score

`tokens_per_correct` is tokens per question divided by accuracy, and infinity if nothing was right. `benchmark` runs a method on every question and averages. Normalize the expected answer as well.

**How to know it works:** all nine tests pass, and running your file prints

```
SIMULATED solvers, 60% accurate alone, 200 questions

setting               method     accuracy  calls  tokens  per correct
independent errors    single          62%    1.0      49           80
independent errors    vote x5         92%    5.0     245          268
independent errors    debate x5       84%   12.8    1413         1692
shared errors         single          62%    1.0      49           80
shared errors         vote x5         70%    5.0     245          347
shared errors         debate x5       66%   12.4    1361         2046
peers who can verify  single          62%    1.0      49           80
peers who can verify  vote x5         70%    5.0     245          347
peers who can verify  debate x5       99%   10.9    1125         1136
```

Your token counts for debate will differ with the length of your prompt. The ranking should not.

Before you move on, answer in your own words: why does debate do *worse* than voting in the first group, and so much better in the last?

If you set an API key, the last part of the demo runs a debate on one real question. The benchmark always uses the simulation.

## Stretch goals

- **Find the crossover.** With `shared_bias=0.9`, vary `insight` from 0 to 1. At what point does debate beat voting on accuracy? On tokens per correct answer?
- **Mixed teams.** Give the solvers different `shared_bias` values, as if they were different models. How much does one independent voice help?
- **The real thing.** Pick 30 questions with checkable answers from your own field, set a small budget, and compare a single call, five votes and a debate with a real model. Which row of the table does it resemble?

**Next:** the [module quiz](../../quiz.md)
