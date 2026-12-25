# 5. Planning, stopping and error recovery

The loop from lesson 3 works on short tasks. Give it something that takes thirty steps and new
problems show up: it forgets half the request, circles around a dead end, or declares victory with the
job half done. This lesson is about keeping a longer run on course.

## Planning

### Why plans help

An agent chooses one step at a time, and each choice is made by looking at the conversation so far. By
step 20, that conversation is mostly tool results. The original request ("update the prices, *and*
email the suppliers, *and* log the change") is a small sentence far above, and the third part gets
lost.

Writing a plan helps in two ways. It makes the model break the task down before acting, when the
request is still fresh. And if the plan is kept up to date, it repeats the goals near the end of the
context, where they influence the next choice.

### Do you need to ask for it?

Current reasoning models plan internally before they act, so telling them to "think step by step"
adds little. What they cannot do internally is *keep* a plan visible across many turns, to themselves
and to you. So make the plan a piece of state with a tool to change it. Coding agents commonly work
this way, with a to-do list.

```python
from typing import Literal

from pydantic import BaseModel

from aiprep import Agent, FakeLLM, Message, ToolCall, ToolRegistry, call, tool


class Task(BaseModel):
    title: str
    status: Literal["todo", "doing", "done"] = "todo"


class Plan:
    """A to-do list the model maintains and your code can read."""

    def __init__(self):
        self.tasks: list[Task] = []

    def render(self) -> str:
        marks = {"todo": " ", "doing": ">", "done": "x"}
        return "\n".join(f"[{marks[t.status]}] {t.title}" for t in self.tasks) or "(empty)"

    def tools(self):
        @tool
        def update_plan(tasks: list[Task]) -> str:
            """Replace the to-do list. Use for any job with three or more steps.

            Write the list before starting. Keep exactly one task 'doing', and mark a task 'done'
            only after checking its result.
            """
            if sum(t.status == "doing" for t in tasks) > 1:
                raise ValueError("only one task may be 'doing' at a time")
            self.tasks = tasks
            return self.render()

        return [update_plan]


def tasks(*status):
    names = ["Update prices", "Email suppliers", "Log the change"]
    return [{"title": n, "status": s} for n, s in zip(names, status, strict=True)]


plan = Plan()
llm = FakeLLM(
    [
        call("update_plan", tasks=tasks("doing", "todo", "todo")),
        call("update_plan", tasks=tasks("done", "doing", "todo")),
        "Prices are updated and suppliers informed.",
    ]
)
print(Agent(llm, tools=plan.tools()).run("Update prices, email suppliers, log it.").text)
print(plan.render())
```

```text
Prices are updated and suppliers informed.
[x] Update prices
[>] Email suppliers
[ ] Log the change
```

The tool "does" nothing: it stores a list and prints it back. Its value is that the model restates its
progress, and that *your code can now see the plan*. Here the run ended with two tasks unfinished while
the text sounds complete. We will use that in a moment.

### Plans are guesses

A plan is made when the agent knows least. The first query may show that the second step is impossible.
So avoid designs that write a plan once and execute it blindly. Update it as results arrive. The
alternative, a fixed plan carried out by separate workers, suits predictable jobs and is covered in
[module 06](../../06-workflows-and-patterns/README.md).

Skip planning for tasks of one or two steps. It adds a call and gains nothing.

## Stopping

A run can end in more ways than most code admits. Your caller needs to tell them apart:

| Outcome | How you detect it | What the caller should do |
|---|---|---|
| Done | Model finished *and* your checks pass | Use the answer |
| Claims to be done | Model finished, checks fail | Send it back with the reason |
| Blocked | Model says it cannot continue | Ask the user |
| Out of steps, tokens or time | Your counters | Report partial progress, perhaps resume |
| Cut off or refused | Stop reason | Report, do not retry blindly |

Return the outcome as data, as `Run.stopped` does in lab 02. If a run that hit its limit looks the same
as one that finished, someone will show the half-finished one to a customer.

### Do not take the model's word for "done"

"End of turn" means that the model chose to stop talking. It is not evidence. Wherever you can, check
the *state of the world* instead of the claim: the tests pass, the file exists, the totals agree, the
plan has no open items.

```python
def run_until_verified(agent, task, check, attempts=3):
    """Run the agent; if `check` finds a problem, send it back with the reason."""
    history, message = [], task
    for attempt in range(1, attempts + 1):
        result = agent.run(message, history)
        problem = check()
        if problem is None:
            return result.text, attempt
        print(f"attempt {attempt} rejected: {problem}")
        history = result.messages
        message = f"Not finished: {problem}. Continue."
    raise RuntimeError(f"still not right after {attempts} attempts: {problem}")


def nothing_left():
    left = [t.title for t in plan.tasks if t.status != "done"]
    return f"open tasks: {', '.join(left)}" if left else None


plan = Plan()
llm = FakeLLM(
    [
        call("update_plan", tasks=tasks("done", "doing", "todo")),
        "All done!",
        call("update_plan", tasks=tasks("done", "done", "done")),
        "Prices updated, suppliers emailed, change logged.",
    ]
)
print(run_until_verified(Agent(llm, tools=plan.tools()), "Update, email, log.", nothing_left))
```

```text
attempt 1 rejected: open tasks: Email suppliers, Log the change
('Prices updated, suppliers emailed, change logged.', 2)
```

This check is weak, because the model marks its own tasks as done. It catches forgetting, not
mistakes. In order of strength:

1. **Code that checks reality**: run the tests, query the database, compare the sum.
2. **A second model** reviewing the output against criteria, ideally without seeing the first one's
   justifications ([module 10](../../10-evals-and-observability/README.md)).
3. **Asking the same model** "are you sure?" This is cheap, and it mostly returns "yes".

### Budgets

Limit several things at once, since each misses something:

- **Steps** catch loops, but one step may cost a hundred times another.
- **Tokens or money** catch expensive steps.
- **Wall-clock time** catches hanging tools, and is what users feel.
- **Per-tool limits** cap a specific risk, such as five emails per run.

Hitting a limit should not throw the work away. A useful last move is one more call *without tools*,
asking for a summary of what was found and what remains:

```python
def wrap_up(llm, messages):
    note = "You are out of steps. Summarise what you found, what is unverified and what remains."
    return llm.complete([*messages, Message.user(note)]).text


history = [Message.user("Audit 40 invoices"), Message.assistant("I checked 25 so far...")]
print(
    wrap_up(FakeLLM(["25 of 40 checked, 2 mismatches: #7, #19. Not checked: 26 to 40."]), history)
)
```

```text
25 of 40 checked, 2 mismatches: #7, #19. Not checked: 26 to 40.
```

One practical detail: the transcript must be valid at that point. Every tool call needs its result
before you add a user message, so check budgets *after* appending results, not between a call and its
answer.

## Error recovery

### Four kinds of failure

| Kind | Example | Right response |
|---|---|---|
| Transient | Timeout, 503 | Retry in code, with backoff. The model never needs to know |
| Correctable | Wrong column name | Return a helpful error. The model fixes it |
| Permanent | Permission denied | Tell the model clearly not to retry, so that it changes course |
| Fatal | Your bug, bad credentials | Stop the run |

Using the model to retry a timeout costs a full step of tokens and gives it a chance to do something
else instead. Handle it below the model:

```python
import random
import time


def with_retries(fn, attempts=3, base=0.01, transient=(TimeoutError, ConnectionError)):
    """Call fn, retrying transient failures with exponential backoff and jitter."""
    for attempt in range(attempts):
        try:
            return fn()
        except transient as e:
            if attempt == attempts - 1:
                raise RuntimeError(
                    f"service unavailable after {attempts} tries, do not retry"
                ) from e
            time.sleep(base * 2**attempt * random.uniform(0.5, 1.5))


outcomes = iter([TimeoutError(), TimeoutError(), "42 units"])


@tool
def warehouse_stock(sku: str) -> str:
    """Get units in the warehouse."""

    def request():
        outcome = next(outcomes)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    return with_retries(request)


print(ToolRegistry([warehouse_stock]).execute(ToolCall("warehouse_stock", {"sku": "L2"})).content)
```

```text
42 units
```

Only retry actions that are safe to repeat. A payment that timed out may have succeeded
([lesson 4](04-designing-tools.md) on idempotency).

### Getting out of loops

The classic failure looks like this in a trace:

```text
search_docs("reset password API") -> no results
search_docs("reset password API") -> no results
search_docs("API reset password") -> no results
search_docs("reset password API") -> no results
```

It happens because the context now contains several examples of the model making that call, which makes
the same call *more* likely next time. Detect it in code, as `RepeatGuard` does in lab 02: count
identical calls (same tool, same arguments), and after two, refuse to run it and say why. The refusal is
new information, which is what the model lacked.

Do not count polling as a loop by accident. If a tool checks on a job, let the *tool* wait and return
when something changes, so that the model does not spend steps asking "is it ready yet?".

Near-duplicates, like line three, slip past an exact match. The step limit is your backstop, and a
no-progress check (no new successful result in the last five steps) catches more.

### Cleaning up after wrong turns

Failed attempts stay in the conversation, cost tokens, and can keep pulling the model back. If a run
has clearly gone astray, starting fresh with a short note ("approach X failed because Y") often beats
arguing with a polluted context. The *Reflexion* paper made this systematic: after a failed attempt the
agent writes down what it learned, and the next attempt starts with those notes. The authors report 91%
on the HumanEval coding benchmark, against 80% for GPT-4, the previous best. Note what made it work:
running tests provided a real signal of failure. Reflection without a reliable signal is just more text.

### Failing well

Sometimes the right result is "I could not do this". Models lean towards producing *something*, so make
the honest exit explicit in the system prompt:

```text
If you cannot complete the task, stop and say so. State what you tried, what blocked you, and what
you would need. An incomplete but honest answer is better than a guess.
```

## Very long tasks

Some jobs outlast a single context window. Anthropic's write-up on long-running agents describes two
typical failures: trying to do everything in one go and running out of room halfway, and arriving later,
seeing some progress, and concluding that the job is finished. The remedies are the ideas in this lesson
moved out of the conversation and into files: a list of requirements with a pass or fail status, a
progress log, small commits, and a check that everything still works at the start of each session.
[Module 05](../../05-memory-and-state/README.md) builds the machinery.

## Check yourself

1. Your agent marks all tasks done, yet the email was never sent: the send tool returned an error that the
   model ignored. Which layer should have caught this?

<details><summary>Answer</summary>

Verification against reality. For example, `check()` could look for a successful `send_email` result in
the transcript, or query the mail system. The plan only records what the model believes.
</details>

2. Why is it a mistake to check the token budget between receiving tool calls and appending their
   results?

<details><summary>Answer</summary>

Stopping there leaves a transcript that ends in unanswered calls. You cannot resume it or ask for a
summary, because the API rejects a conversation in which a call has no result.
</details>

3. A tool returns "503 Service Unavailable" to the model, which tries again four times and then
   succeeds. The task worked. What was wasted, and what would you change?

<details><summary>Answer</summary>

Four extra model calls, each resending the whole conversation, plus the risk that the model might have
given up or improvised. Retry with backoff inside the tool, and only surface the error if it persists.
</details>

4. When is a written plan a waste?

<details><summary>Answer</summary>

For tasks of one or two steps, or where the path is fixed (then write a workflow). It costs a call and
tokens without improving the outcome.
</details>

**Next:** [6. ReAct, and what became of it](06-react.md)

## Further reading

- Anthropic, [Effective harnesses for long-running agents](https://www.anthropic.com/engineering/effective-harnesses-for-long-running-agents).
- Shinn et al., [Reflexion: Language Agents with Verbal Reinforcement Learning](https://arxiv.org/abs/2303.11366).
- Wang et al., [Plan-and-Solve Prompting](https://arxiv.org/abs/2305.04091): evidence that writing a plan
  first reduced missed steps in models without built-in reasoning.
