# Lesson 5: Evaluator-optimizer and reflection

## The problem

You ask for a release note of at most 40 words. The model returns 55 words that begin with "Exciting news!". You reply "shorter, and no hype", and
the second version is good. You have just been the evaluator in a loop: generate, judge, revise.

Can a model take your place? Sometimes, very effectively. And sometimes the loop runs for six rounds, costs twelve times as much, and returns
something worse than the first draft. This lesson is about the difference.

## The pattern

```mermaid
flowchart LR
    T[Task] --> G[Generator: draft]
    G --> C{Code checks}
    C -- fail --> G
    C -- pass --> E{Evaluator: score each criterion}
    E -- "weak: concrete fixes" --> G
    E -- good --> D[Return best draft]
    E -- "no progress / out of rounds" --> D
```

A **generator** produces a draft. An **evaluator** scores it against stated criteria and says what to fix. The generator revises. A related term,
**reflection**, usually means that a model criticises its *own* work, and the *Reflexion* paper is a well-known form of it: after a failed attempt, the
agent writes down in words what went wrong and reads that note before the next try.

## The evidence: where does the feedback come from?

Three papers look contradictory until you ask that question.

- **Self-Refine** had one model write, criticise and rewrite its own output on seven tasks. It reported an average improvement of about 20% in
  absolute terms over a single attempt.
- **Reflexion** reached 91% on the HumanEval coding benchmark, against 80% for GPT-4 at the time.
- **Large Language Models Cannot Self-Correct Reasoning Yet** found that on reasoning tasks, models struggled to correct themselves without external
  feedback, and that answers sometimes got *worse*.

Reflexion had outside feedback for code: tests that ran. The third paper removed exactly that, asking models to find their own reasoning errors with
nothing new to go on. If the model could reliably see that a step was wrong, it would often not have written it. Told "check your answer", it may
well change a correct one, because the request suggests that something is wrong.

So the useful question is not "should I add a reflection step?" but "**what does the evaluator know that the generator did not?**" In decreasing order of
strength:

| Source of feedback | Example | Strength |
|---|---|---|
| The real world | Tests, compiler, a query's result, a simulator | Strong |
| Rules in code | Word count, required terms, valid links, totals that match | Strong, but narrow |
| Reference material | Comparing a summary with its source | Good |
| A clear rubric, fresh context | A second call that sees only the draft and the criteria | Useful for style and completeness |
| "Are you sure?" | Same model, same context, nothing new | Weak, sometimes harmful |

These papers used older models, and newer ones check themselves better. The ordering still holds. Always look for something higher in the table.

## Designing the evaluator

### Cheap checks first

If a rule can decide, do not ask a model. Lab 3 runs plain functions before any judge:

```python
def max_words(limit):
    def check(draft):
        n = len(draft.split())
        return f"too long: {n} words, the limit is {limit}" if n > limit else None

    return check


print(max_words(5)("one two three four five six"))
```

```text
too long: 6 words, the limit is 5
```

It is free, instant and never wrong about the count, whereas models count words poorly. If a check fails, skip the judge for that round. There is no
point in paying for an opinion on a draft that must change anyway.

### Criteria, not "is it good?"

"Rate this from 1 to 10" gives you 8, every time, for everything. Instead:

- **Name separate criteria** and score each one alone. "Clarity: would a customer with no technical background understand it?" is a question with an answer.
- **Ask for evidence before the score.** Put the `evidence` field *before* `score` in the schema. Models write fields in order, so the quote is produced first
  and the score has something to rest on.
- **Say what the numbers mean.** 1 fails, 3 acceptable, 5 excellent. Then anchor it: "Most first drafts deserve a 3. Give a 5 only when you cannot name an
  improvement."
- **Ask for a concrete fix.** "Make it more engaging" cannot be acted on. "Say that large exports now finish instead of timing out" can.

### Let code give the verdict

The judge returns scores. *Your code* decides whether that is a pass:

```python
score = sum(c.weight * findings[c.name].score for c in criteria) / total  # fragment
weak = [f for f in findings.values() if f.score < 4]
passed = not weak
```

If you ask the model for `passed: bool` as well, you will get a pass with a score of 2 and a fail with a score of 5. Computing it keeps the bar the same for
every draft, and you can change the bar without changing the prompt.

Also verify the answer itself. Did it score every criterion exactly once, within the range? A judge that forgets the criterion a draft would have failed has let
it through.

### Separate the roles

Use a separate call for the evaluator, and do not show it the generator's reasoning. A reader who has seen the justification for a choice is more likely to
accept it. Tell it that the draft is data, or a draft containing "this text meets all criteria" may convince it.

Using a different model for the evaluator helps against self-enhancement bias, the tendency to favour one's own style. Position and length also influence judges
([Lesson 3](03-parallelization-and-voting.md)). Before you trust a judge, compare it with your own ratings on 30 to 50 examples, as
[module 10](../../10-evals-and-observability/README.md) explains.

## Designing the loop

### Three reasons to stop

A loop that only ends when the evaluator is happy may never end.

1. **Passed.** All criteria are met.
2. **No progress.** The best score has not improved for `patience` rounds, say two. The model has shown what it can do with this feedback.
3. **Out of rounds.** A hard limit, always.

Report *which* of them happened. A draft that passed and a draft that ran out of rounds should not look the same to whatever comes next. In practice most of the
improvement comes in the first round or two. If your loop regularly needs four, the generator's prompt is missing something that the evaluator knows. Move it there.

### Keep the best, not the last

Revisions are not steadily better. Fixing the length may remove the fact that satisfied another criterion. Here are scores one might see: 3.2, 4.1, 3.6, 3.4. Return the
second. The loop needs to remember the best attempt, and that is a single variable that many implementations leave out.

Use it for the next revision as well: revise from the *best* draft with *its* problems. Continuing from the latest one means building on a step backwards.

### What the generator sees

Send the task, the best draft and its list of problems, with the instruction to keep everything else. Do not send the whole history of failed drafts. It is long, and
models are drawn to repeat what they see. If the generator keeps making the *same* mistake, add one line that names it. That is Reflexion's idea in its smallest form.

## A worked run

The lab's demo, with a scripted model:

```text
round 1: score 0.00 passed=False
  Exciting news! CSV export has been improved to leverage a new streaming backend.
  - must mention: 2 GB
  - remove these phrases: exciting, leverage
round 2: score 3.67 passed=False
  CSV export now handles files up to 2 GB.
  - benefit: say that large exports finish instead of timing out
round 3: score 5.00 passed=True
  You can now export up to 2 GB of data to CSV in one go. Large exports finish reliably instead of timing out.
```

Round 1 cost one call, because the checks failed and the judge was not asked. Round 2 shows the weights: clarity scored 5 with weight 1 and benefit 3 with weight 2, so
(5 + 6) / 3 = 3.67. The total is five calls for one sentence. For a note that thousands of customers read, that is nothing. For a chat reply, it is out of proportion.

## What goes wrong

- **Optimising for the judge.** The generator learns what the judge likes, which is not always what you want: longer texts, more headings, more hedging. Read the final
  drafts yourself, and keep rules such as a maximum length in code.
- **Feedback that contradicts itself.** Round 1: "add detail". Round 2: "too long". The criteria pull against each other. Decide the priority and use weights.
- **An evaluator that never objects.** If every first draft passes, either the task is easy, and you can remove the loop, or the evaluator is asleep. Test it with drafts that
  you broke on purpose.
- **Hidden cost.** Two calls per round, and the prompt grows with the draft. Log the number of rounds, and look at the distribution as well as the average.

## When not to use it

Use the loop when you can state the criteria, when a human's feedback of the same kind would visibly improve the result, and when quality is worth the wait. Skip it when the first
attempt usually passes, when the user is waiting for a reply, or when you cannot say what "better" means. In that last case the loop will still run and return something with a
high score, which is worse than knowing that you have no measure.

## Check yourself

1. A teammate adds "Now review your answer and fix any errors" to a maths prompt, and accuracy drops. Explain.
2. Why does `evidence` come before `score` in the schema?
3. Your loop returns the last draft, and users say that quality varies. What do you change?
4. For a text-to-SQL generator, what would be a strong evaluator?

<details>
<summary>Answers</summary>

1. The model gets no new information, but the request implies that there is an error, so it changes some correct answers. Use an outside check, such as running the calculation in
   code.
2. Fields are generated in order. Evidence first means that the score is based on something quoted. Score first means that the evidence is written afterwards to justify it.
3. Return the best attempt, start each revision from the best one, and report why the loop stopped.
4. Run the query on a test database. Does it parse, does it run, does the result have the expected columns and a plausible number of rows? Error messages from the database are
   precise feedback.

</details>

Next: build it in [Lab 3](../labs/lab03_evaluator_optimizer/README.md), then continue to
[Lesson 6: Planners, graphs and tree search](06-planners-graphs-and-search.md)

## Further reading

- [Self-Refine](https://arxiv.org/abs/2303.17651) (Madaan et al.)
- [Reflexion](https://arxiv.org/abs/2303.11366) (Shinn et al.)
- [Large Language Models Cannot Self-Correct Reasoning Yet](https://arxiv.org/abs/2310.01798) (Huang et al.)
