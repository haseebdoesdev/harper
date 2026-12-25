# Lesson 07: Agentic RAG

## The problem: one search is a guess

Everything so far follows a fixed route: search once with the user's words, then answer. That breaks for whole classes of questions.

- **Several facts.** "My laptop died. What do I need to rebuild it, and what if I lost the recovery key?" The two answers are in different documents. One search with the whole sentence mixes both topics.
- **Chains.** "Does the plan that includes single sign-on keep a year of history?" You must first find out *which* plan that is.
- **Bad first results.** A person who gets nonsense changes the words and tries again. A fixed pipeline shrugs and answers from nonsense.
- **No search needed.** "Thanks, that helped!" does not need five passages about billing.

In each case somebody has to look at the results and decide what to do next. In [module 03](../../03-tools-and-agent-loop/README.md) you built exactly that: a model in a loop with tools. **Agentic RAG** makes retrieval one of the tools and leaves to the model whether, what and how often to search.

## The mechanism: search is just a tool

```mermaid
sequenceDiagram
  participant U as User
  participant M as Model
  participant S as search_docs
  U->>M: Laptop died. What do I need, and what if I lost the key?
  M->>S: rebuild whole computer recovery drive
  M->>S: lost recovery key password
  S-->>M: [restoring.md#1] ...
  S-->>M: [security.md#1] ...
  M->>U: Answer with both sources
```

There is no new machinery. Here it is with `aiprep`, on a tiny corpus, answering a two-step question:

```python
from aiprep import Agent, FakeLLM, VectorStore, call, tool

store = VectorStore()
store.add(
    [
        "Single sign-on is part of the Team plan only.",
        "The Team plan keeps one year of file history.",
        "The Starter plan keeps thirty days of file history.",
    ],
    [{"id": "plans#1"}, {"id": "history#1"}, {"id": "history#2"}],
)


@tool
def search_docs(query: str) -> str:
    """Search the product documentation. Use a few specific keywords, not a full question.

    Search once per fact you need. If the results do not help, try different words.
    """
    hits = store.search(query, k=1)
    return "\n".join(f"[{h.metadata['id']}] {h.text}" for h in hits)


llm = FakeLLM(
    [
        call("search_docs", query="single sign-on plan"),
        call("search_docs", query="Team plan file history"),
        "Yes. Single sign-on comes with Team [plans#1], which keeps one year of history [history#1].",
    ]
)
result = Agent(llm, tools=[search_docs], system="Answer from search_docs only. Cite ids.").run(
    "Does the plan with single sign-on keep a year of history?"
)
for message in result.messages:
    calls = [c.args["query"] for c in message.tool_calls]
    print(f"{message.role:<10}{message.content or calls}")
```

```text
user      Does the plan with single sign-on keep a year of history?
assistant ['single sign-on plan']
tool      [plans#1] Single sign-on is part of the Team plan only.
assistant ['Team plan file history']
tool      [history#1] The Team plan keeps one year of file history.
assistant Yes. Single sign-on comes with Team [plans#1], which keeps one year of history [history#1].
```

The second query contains the word "Team". No part of the original question does. It came from *reading the first result*, and that is something no single search, however well ranked, can do. Questions that need such chains are called **multi-hop**.

Here the model is scripted, so you see the mechanism, not proof of the model's skill. Run it with `get_llm()` and see what queries a real one writes.

## Designing the search tool

The model knows about your corpus only what you tell it. The advice of module 03 applies, with some specifics.

**Describe how to query.** Left alone, models paste the user's question into the search box. State what works: keywords or sentences, one topic at a time, exact codes in full.

**Expose useful filters** as parameters: product, language, `updated_after`. The model can turn "what changed this year" into a filter, which an embedding cannot. Never expose a filter that enforces permissions. The tenant id comes from the session in your code, not from the model.

**Return passages with ids and headings**, few and short. Everything a tool returns stays in the conversation and is paid for again at each later step.

**Make emptiness informative.** "No matches" leaves the model guessing. "No matches. Try other words, or conclude that the documentation does not say" gives it both honest exits.

**Offer more than one way in.** People do not only search. They open, skim and follow links. Good companions are:

| Tool | For |
|---|---|
| `search_docs(query)` | finding a starting point |
| `read_section(id)` | the full text around a promising passage |
| `list_documents()` | seeing what exists; "do you have anything about X?" |
| `grep(pattern)` | exact strings, codes, function names |

Coding agents often use no vector index at all. They list files, grep and read, because code is full of exact names and changes every minute, which would make any index stale. Anthropic calls this **just-in-time** retrieval: keep light references such as paths and links, and load content when it is needed. It also describes the trade-off: exploring at run time is slower than looking something up in a prepared index.

## Ways to be agentic, from least to most

You do not need to hand over everything at once.

1. **Rewrite.** One model call turns the conversation into a good query. Then the fixed pipeline runs.
2. **Decompose.** One call splits the question into sub-questions. Search for all of them in parallel, merge, answer. This handles "several facts" and not "chains", because it plans before reading.
3. **Retrieve, grade, retry.** After searching, a call asks whether the passages are enough to answer. If not, rewrite the query and search once more. A fixed maximum of rounds.
4. **Full agent.** The model holds the tools and decides everything.

Each step adds flexibility, delay, cost and unpredictability. The first three are *workflows* ([module 06](../../06-workflows-and-patterns/README.md)): your code still controls the order. Take the first level that solves your measured failures.

## What it costs

Compare an ordinary question, with 4 passages of 300 tokens, a system prompt of 500 tokens and answers of 200:

```python
SYSTEM, QUESTION, PASSAGES, ANSWER, QUERY = 500, 50, 4 * 300, 200, 40

single = SYSTEM + QUESTION + PASSAGES
print(f"fixed pipeline: 1 call, {single} input tokens, {ANSWER} output tokens")

history = SYSTEM + QUESTION
total_input = total_output = 0
for _ in range(3):  # three searches, one per step
    total_input += history
    total_output += QUERY
    history += QUERY + PASSAGES
total_input += history  # the final call sees everything
total_output += ANSWER
print(f"agent:          4 calls, {total_input} input tokens, {total_output} output tokens")
print(f"input ratio:    {total_input / single:.1f}x")
```

```text
fixed pipeline: 1 call, 1750 input tokens, 200 output tokens
agent:          4 calls, 9640 input tokens, 320 output tokens
input ratio:    5.5x
```

Input grows faster than the number of searches, because each step resends all that came before. Prompt caching softens this a great deal, since the beginning of the conversation is identical every time. The delay remains: four model calls in a row instead of one.

Ways to keep it under control:

- **Search first, then let the agent continue.** Run one retrieval with the user's question and put the results in the first message. Easy questions finish in one call. Hard ones carry on. This hybrid is often the best default.
- **Search in parallel.** Models can request several searches in one step when the facts are independent. Tell them to.
- **Set limits.** `max_steps` is a must. When it is reached, answer from what was found and say what is missing, instead of showing an error.
- **Route.** Send simple questions down the fixed pipeline, and only the rest to the agent.

## Keeping answers grounded

An agent has more ways to go wrong than a pipeline. It can stop searching and answer from memory, or cite a passage it never saw. So record every passage a tool returns, and check the citations against that record:

```python
import re

seen = {"plans#1", "history#1"}
for answer in (
    "Yes, for a year [history#1].",
    "Yes, for ten years [history#9].",
    "Yes, most vendors keep a year of history.",
):
    cited = set(re.findall(r"\[([^\[\]\s]+#\d+)\]", answer))
    if not cited:
        verdict = "no citation: ask again or refuse"
    elif cited - seen:
        verdict = f"never retrieved: {cited - seen}"
    else:
        verdict = "ok"
    print(f"{verdict:<36}{answer}")
```

```text
ok                                  Yes, for a year [history#1].
never retrieved: {'history#9'}      Yes, for ten years [history#9].
no citation: ask again or refuse    Yes, most vendors keep a year of history.
```

You can combine this with lesson 05: let the agent collect passages, then run the strict quote-checked generation over what it collected. Exploring and writing are different jobs, and separating them makes both easier to test.

The security picture changes too. The agent now reads several untrusted documents, and each one can influence what it does *next*. If it only has search tools over data the user may read anyway, the damage is limited. Add a tool that writes or sends, and you need the defences of [module 11](../../11-safety-and-security/README.md).

## Failure modes

- **Query thrashing.** Five near-identical searches in a row. Tell it which words were already tried, cap the steps, and improve the "no results" message.
- **Stopping too early.** It finds one of the two facts and answers confidently. Ask it to list the facts it needs before searching, and check at the end that each has a source.
- **Stopping too late.** It keeps verifying something it already knows. A step limit and "stop when you have a source for each part" help.
- **Losing the question.** After ten long results, the original request is far back. Keep results short. See [module 05](../../05-memory-and-state/README.md) for clearing old tool results.

## Evaluating it

The retrieval metrics from lesson 06 still work if you treat the union of all passages the agent saw as "retrieved". Add the number of searches, tokens and seconds per question. Then compare with the fixed pipeline *per kind of question*. If the gain is concentrated in multi-hop questions, and simple ones just cost more, that is your argument for routing.

## When not to use it

- Most questions need one lookup. Then the pipeline is faster, cheaper and easier to test.
- You need answers in under a second or so.
- Retrieval itself is poor. An agent with a bad search tool fails slowly and expensively. Fix lessons 03 and 04 first.

## Check yourself

1. "Compare the refund policies of Starter and Team." Which of the four levels would you use, and why not the next one up?
2. Your agent needs a `customer_id` filter so that people see only their own documents. Why must it not be a parameter of the tool?
3. An agent uses 4 calls where the pipeline uses 1, but costs more than 4 times as much input. Explain.
4. For a code base, why might `grep` and `read_file` beat a carefully tuned vector index?

<details>
<summary>Answers</summary>

1. Decomposition. The two facts are independent and known in advance, so both searches can run in parallel. Nothing needs to be read to plan the second one, and a full agent would add steps without adding anything.
2. The model would then choose whose data to read. A user, or a poisoned document, could talk it into another id. Take the id from the authenticated session and apply it in code.
3. Every call resends the system prompt, the question and all earlier results. The later calls are much larger than the first.
4. Code is searched by exact names, which embeddings blur. It changes constantly, so an index goes stale. And files have a natural structure to navigate. The price is more steps per question.

</details>

**Next:** put the whole module together in [Lab 03: answers with citations that are checked](../labs/lab03_cited_rag/README.md), then test yourself with the [quiz](../quiz.md).

## Further reading

- [Effective context engineering for AI agents](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents) (Anthropic, 2025): just-in-time retrieval and hybrid strategies.
- [Measuring and Narrowing the Compositionality Gap](https://arxiv.org/abs/2210.03350) (Press et al., 2022): why models that know both facts still fail to combine them, and the self-ask method.
- [Active Retrieval Augmented Generation](https://arxiv.org/abs/2305.06983) (Jiang et al., 2023): deciding during generation when to retrieve.
