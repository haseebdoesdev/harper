# 6. Choosing and migrating

You have now seen one problem solved seven ways: by hand and in six frameworks. This lesson turns that into a decision you can defend, and
then into a structure that keeps the decision reversible. The second part matters more. You will choose with incomplete information, the
libraries will change, and a design that lets you switch turns a wrong choice into a week's work.

## Start from the job

Ignore names for a moment and answer five questions about the work.

```mermaid
flowchart TD
    A{Can you list the steps<br/>in advance?} -- yes --> B{Must it survive restarts<br/>or wait for people?}
    B -- no --> F[Plain functions<br/>and an LLM client]
    B -- yes --> G[Graph engine<br/>or a workflow engine]
    A -- no --> C{Is the work mainly files<br/>and shell commands?}
    C -- yes --> D[A complete agent<br/>such as Claude Agent SDK]
    C -- no --> E[A loop: your own,<br/>OpenAI Agents SDK, Pydantic AI, ADK]
```

1. **Is the order of steps known?** If yes, code should own it.
2. **How long can a run last?** Seconds need no durability. Hours or days do.
3. **Who can stop it?** An approval in the middle of a run rules out anything that can only block.
4. **Which models, now and next year?** If you may switch providers, test two during the evaluation.
5. **Who maintains it?** A team that knows typed Python will be productive in Pydantic AI in a day. A team that already runs LangGraph in
   production should need a strong reason to add something else.

"None" is a real answer to the framework question. Microsoft's documentation for its own Agent Framework says: "If you can write a function to
handle the task, do that instead of using an AI agent."

### Weigh what is expensive to change

| Decision | Cost to reverse later |
|---|---|
| Model or provider | Low, if you have evals |
| Loop library | Low to moderate, if tools and rules are separate |
| State and checkpoint format | **High**: live conversations are stored in it |
| Tracing vendor | Moderate; lower if you emit OpenTelemetry |
| Business rules inside prompts | **High**: nobody knows which sentence does what |

Spend your evaluation time on the high rows.

## Keep the framework thin

The three labs in this module share one file, unchanged: `refund_desk.py`. It holds the orders, the rules, the ledger and the `Decision` type, and it
imports nothing from any framework. That is the whole trick.

```mermaid
flowchart LR
    subgraph Yours
      R[Rules and data<br/>RefundDesk] --- T[Types<br/>Decision]
    end
    R --> A1[OpenAI Agents SDK<br/>adapter]
    R --> A2[LangGraph<br/>adapter]
    R --> A3[Pydantic AI<br/>adapter]
    A1 --> H["one entry point<br/>message in, decision out"]
    A2 --> H
    A3 --> H
    H --> W[Web app, queue, tests]
```

Four rules keep it so:

- **Rules in plain code.** `issue_refund` rejects a late refund itself. The agent is a caller like any other, and not a trusted one.
- **Tools are thin wrappers.** Two or three lines: unwrap arguments, call your code, format the result. If a tool holds logic, move the logic out.
- **One entry point.** The rest of the application calls a function such as `handle(message, desk, model, approve)` and gets back *your* type. No framework class
  crosses that line.
- **Prompts are yours.** `POLICY` is a string in your module, not a framework template.

The test: search your codebase for the framework's import. If it appears in more than a few files, it has leaked.

```bash
grep -rl "from agents import\|import langgraph\|from pydantic_ai" src/ | wc -l
```

This is not an argument for writing your own abstraction over every framework. A home-made `UniversalAgent` interface that supports three libraries becomes a fourth
one, with worse documentation. Separate your *business logic* from the framework. Do not wrap the framework.

## Contract tests

If the entry points agree, the same tests can check every implementation. State the outcomes that must hold regardless of how the agent works:

```python
CASES = [
    # order, amount asked, supervisor says yes, ledger afterwards
    ("A-100", 59, False, {"A-100": 59}),  # small: the supervisor is never asked
    ("A-200", 1200, True, {"A-200": 1200}),
    ("A-200", 1200, False, {}),
    ("A-300", 35, True, {}),  # too late, whatever anyone says
]

for run_case in (openai_agents, langgraph, pydantic_ai):
    print(f"{run_case.__name__:14}", [run_case(a, b, c) == d for a, b, c, d in CASES])
```

We wrote a small adapter for each lab solution, a function that builds a fresh desk, plays a scripted model that attempts the refund, and returns the ledger:

```
openai_agents  [True, True, True, True]
langgraph      [True, True, True, True]
pydantic_ai    [True, True, True, True]
```

Look at what is asserted: the *ledger*, not the wording and not which tools were called. In the last case the scripted model tries to refund an expired order, and the
supervisor would approve; the money still does not move. Contract tests on effects survive a rewrite. Tests on internal steps do not.

Writing those three adapters is a good exercise once you have finished the labs.

## The three labs compared

These are the finished solutions for the same behaviour:

| | OpenAI Agents SDK | LangGraph | Pydantic AI |
|---|---|---|---|
| Lines in `solution.py` | 145 | 167 | 141 |
| Model calls to refund A-200 | 4 (one is the handoff) | 2 | 3 |
| Who guarantees "look up first"? | nobody; the desk's rules limit the harm | the graph | nobody; same |
| Saved while waiting for a person | when you serialize the state | after every step | when you store the messages |
| Easiest thing | handoffs, guardrails | proving what cannot happen | testing, typed results |
| Most annoying thing | silent defaults | more concepts up front | two message types for one pause |

The line counts are nearly equal, so they should not influence your decision. The number of model calls is a consequence of *design*, not of the library: LangGraph needs
two because the graph takes work away from the model. You could write the same design in plain Python and also need two.

## Migrating without a big rewrite

Suppose you have a working agent on framework A and want B.

1. **Write down why.** "B is more popular" will not survive the third week. "We need approvals that outlive a deploy" will.
2. **Pull out the core.** Move rules and tools into plain modules while still on A. Ship that. Often the pain disappears here and you can stop.
3. **Capture behaviour.** Collect real inputs and outcomes as an eval set ([module 10](../../10-evals-and-observability/README.md)). Without it you cannot say whether B is
   equivalent.
4. **Build B behind the same entry point** and run the contract tests.
5. **Run in shadow.** Send B a copy of the traffic with tools that record instead of acting, and compare decisions. Never let both versions hold a real `issue_refund`.
6. **Move new conversations first.** Conversations in progress are stored in A's format. Let them finish on A instead of translating them.
7. **Delete A.** A migration that leaves two frameworks in place has doubled your maintenance.

Step 6 is where teams get hurt. Message histories hold provider-specific and framework-specific pieces: tool call ids, reasoning blocks, output tools such as `final_result`.
Translating them is possible and rarely worth it. If you must keep the history, reduce it to plain user and assistant text plus a summary of facts, and start fresh.

### Upgrading is a small migration

These libraries release weekly and change defaults. Treat an upgrade as a change to production:

- Pin exact versions and commit the lock file.
- Read the changelog for *defaults*, not just removed functions.
- Run contract tests and evals before and after.
- Keep one test that asserts the exact request sent to the model for a simple case. When an upgrade alters a hidden prompt, that test fails and tells you why the evals moved.

## What goes wrong

**The rewrite as procrastination.** The agent gives poor answers, and the team decides the framework is at fault. Read twenty failing traces first. Nearly always the cause is
missing context, a vague tool description or an absent eval, and it will follow you to the next framework.

**Lowest common denominator.** Refusing to use anything specific "to stay portable" means paying for a framework and not using it. Use LangGraph's checkpoints fully, if that is why you
chose it. Keep *your* logic portable, not every line.

**Evaluating on the easy case.** A-100, the small refund, looks much the same in every framework. The differences only appeared with A-200.

## When not to choose at all

If you are still learning what your product should do, delay. A loop of a hundred lines that you fully understand can be changed in an hour. Adopt a framework when you can name the thing you
are tired of maintaining.

## Check yourself

1. Your company uses LangGraph for a claims process. A new team wants a small question-answering agent with two read-only tools and proposes Pydantic AI. Approve?

<details><summary>Answer</summary>

It is defensible either way; the reasoning matters. For: the task is a loop, the dependency is small, and the services are separate. Against: a second framework to patch, monitor and train people on, for
something a hundred lines or the existing stack could do. Ask what they gain, and whether tracing and evals will work the same way.
</details>

2. Which of these belongs in framework-specific code: the 30-day window; the approval pause; the text of the policy; the format of a tool's result?

<details><summary>Answer</summary>

The pause mechanism, and wrapping the result in the shape the framework expects. The window is a rule for `RefundDesk`. The policy text is yours, passed in as a string. *Whether* approval is needed
(`amount > APPROVAL_LIMIT`) is also your rule; only *how* the run pauses is the framework's.
</details>

3. In shadow mode, version B agrees with version A on 97% of cases. Is B ready?

<details><summary>Answer</summary>

Unknown until you read the 3%. B may be right where A was wrong, or it may fail precisely on large refunds. Classify each disagreement, weight by cost, and check any case where money would move.
</details>

4. Why let old conversations finish on the old version?

<details><summary>Answer</summary>

Their stored state is in the old framework's format, perhaps with approvals pending. Translating it risks losing or repeating an action. Conversations end by themselves, so waiting is cheap.
</details>

**Next:** the [module quiz](../quiz.md), then [Module 09: multi-agent systems](../../09-multi-agent-systems/README.md)

## Further reading

- [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents), on when frameworks help
- [Microsoft Agent Framework overview](https://learn.microsoft.com/en-us/agent-framework/overview/)
- [The Twelve-Factor App](https://12factor.net/), for the habit of separating code, configuration and state
