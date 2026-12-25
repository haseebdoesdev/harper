# Lesson 1: Kinds of memory

## The problem

You tell a chatbot your name, and three messages later it uses it. It is natural to conclude that the
model remembered. It did not. Here is the same exchange with the illusion removed:

```python
from aiprep import FakeLLM, Message


def model(messages):
    """Stands in for a real model: it can only use what is in `messages`."""
    everything = " ".join(m.content for m in messages)
    return "Your name is Ada." if "I'm Ada" in everything else "I don't know your name."


llm = FakeLLM(model)
llm.complete("Hi, I'm Ada.")
print(llm.complete("What's my name?").text)

history = [Message.user("Hi, I'm Ada."), Message.assistant("Hello Ada!")]
print(llm.complete([*history, Message.user("What's my name?")]).text)
```

```text
I don't know your name.
Your name is Ada.
```

The first pair of calls are strangers to each other. The second works because the code sent the
history along. A real model behaves the same way: its weights are fixed at inference time, so the
only thing that differs between two calls is the prompt. (Some providers offer server-side
conversations that store the history for you. The model is still stateless. Someone else is
re-sending the text.)

This gives us the definition for the whole module. **Memory is whatever your system does so that
the right past information is in the prompt of the current call.** It has three parts:

1. **Write:** decide what is worth keeping, and where.
2. **Store:** keep it in a list, a file, a database, or an index.
3. **Read:** decide what to put back into the prompt, and when.

Most memory bugs are failures of part 1 or part 3. Storage is the easy part.

## The intuition: a desk and a filing cabinet

Picture a contractor who loses all memory every evening. In the morning they read what is on the
desk and start working. The desk is the context window: everything on it is instantly usable, but it
has a fixed size, and a cluttered desk makes them slower and more likely to miss something. The
filing cabinet is external storage: practically unlimited, but useless until somebody fetches the
right folder and puts it on the desk.

The *MemGPT* paper made a similar comparison with an operating system, where a small fast memory and
a large slow one work together, and data is moved ("paged") between them. The lesson from both
pictures is that the interesting work is the movement: what to file, and what to fetch.

## Four kinds of memory

Cognitive scientists divide human memory by what it holds, and the *CoALA* paper (Cognitive
Architectures for Language Agents) carries the division over to agents. It is useful because each
kind is written, stored and read differently.

| Kind | Holds | Example for a support agent | Usually stored in |
|---|---|---|---|
| **Working** | What matters right now | This ticket, the last tool results, the plan | The context window |
| **Episodic** | What happened, and when | "On 3 March we replaced their lamp" | An event log, searchable |
| **Semantic** | Facts, without the occasion | "This customer prefers email" | A database or vector store |
| **Procedural** | How to do things | The refund steps, the tone guide | Prompts, tools, code |

The same event can end up in several. A customer writes "stop calling me, just email". The ticket
itself is an episode. The distilled fact "prefers email" is semantic. If fifty customers say it and
you change the agent's instructions to email first, that is procedural.

### Working memory

This is the message list plus the system prompt. In [module 03](../../03-tools-and-agent-loop/README.md)
you appended to it forever, and that is the right starting point. Lesson 2 covers what to do when it
grows too large.

A detail that pays off later: working memory does not have to be the raw transcript. A to-do list
that the agent rewrites as it goes is also working memory, and often the most valuable part of it,
because it is short and it states what matters. Agents that work for hours commonly keep such notes
in a file and re-read it after each compaction.

### Episodic memory

A complete, timestamped record of what happened. Keep it even if no model ever reads it, because it
is your audit trail and your debugging tool, and because every other kind of memory can be rebuilt
from it. If you extract facts with a prompt today and find next month that the prompt was poor, a raw
log lets you run a better one over the same history.

Agents read episodes in two ways. One is recall: "what did we try last time this error appeared?".
The other is learning from examples: retrieving two or three similar past cases that went well and
showing them as examples, as you did by hand in
[module 02](../../02-prompt-and-context-engineering/README.md).

### Semantic memory

Facts that hold beyond the conversation they came from. There are two shapes, and the choice matters
more than which database you pick.

- **A profile** is one small document per user with known fields: name, language, plan, allergies.
  You load all of it on every call. Updating means overwriting a field.
- **A collection** is an open-ended set of short statements. You search it and load the best few.
  Updating means finding the old statement and replacing it.

Profiles are simpler and never miss, because nothing depends on search quality. Collections scale to
things you could not list in advance. A good default is a profile for anything the agent must *never*
forget and a collection for the rest. Lesson 3 shows an example where search ranks a peanut allergy
below a remark about night shifts, which is why the allergy belongs in the profile.

### Procedural memory

Instructions, tool definitions and code. In most systems people write it, review it and deploy it.
It is possible to let an agent edit its own instructions, for example by adding a rule after each
mistake. Treat that like letting a program modify its own source: keep versions, evaluate each change
([module 10](../../10-evals-and-observability/README.md)), and require review. An agent that can
rewrite its rules can also be talked into rewriting them by whoever sends it text.

## Short-term, long-term, and the word "session"

You will also meet a simpler split by lifetime:

- **Short-term (session) memory** lives for one conversation, often called a *thread*.
- **Long-term memory** outlives it, and is scoped to something larger: a user, a team, a project.

```mermaid
flowchart LR
    subgraph request [One model call]
        P[System prompt + profile]
        R[Retrieved memories]
        H[Recent messages]
    end
    L[(Session log)] -- trim or compact --> H
    M[(Long-term store)] -- load --> P
    M -- search --> R
    L -- extract facts at session end --> M
```

The scope is part of the design, not a detail. "The user prefers dark mode" belongs to a user. "The
deploy script needs Node 22" belongs to a project, and teammates should see it. Storing the second as
a user memory hides it from the team. Storing the first as a project memory annoys everyone else.
Write down the scope of each memory type before you create a table, because it becomes the key that
every query filters on.

## Choosing: a worked example

You are building a tutoring agent for a language school. Walk through what it needs to remember:

| Need | Kind | Decision |
|---|---|---|
| The sentence being practised | Working | Message list. Nothing to build |
| Level, native language, goals | Semantic | Profile, loaded on every call. About 100 tokens |
| Words the student keeps getting wrong | Semantic | A table with counts. **Not a vector store**: you want "top ten by mistakes", which is a SQL query |
| "Last week we did restaurant vocabulary" | Episodic | One summary row per lesson. Load the last three |
| Every message ever exchanged | Episodic | Append-only log. Not loaded by default |
| How to correct mistakes kindly | Procedural | System prompt, versioned in git |

No embeddings appear anywhere, and the design is better for it. Reach for similarity search when the
question is "what do I have that is *about* this?". When the question is "what is the value of X?" or
"what are the latest N?", a normal query is cheaper, exact and easier to test.

A rough token budget makes the design concrete. Suppose the system prompt is 800 tokens, the profile
100, three lesson summaries 450, and the live conversation averages 3,000. Each call sends 4,350
tokens. If you had loaded the full transcripts of twenty past lessons at 6,000 tokens each, it would
send over 120,000, with most of it irrelevant.

## What goes wrong

**Storing everything, retrieving badly.** A store with 40,000 statements like "the user said thanks"
buries the ones that matter. Be strict when writing. An empty extraction is often correct.

**Remembering what is no longer true.** "Works at Acme" was true in March. Facts need a date and a
way to be replaced. An agent that states outdated facts confidently is worse than one that asks.

**Treating the model's guesses as facts.** If the agent says "you must love hiking!" and your
extractor reads both sides of the conversation, it may store that the user loves hiking. Extract from
what the user said, or from tool results, not from the agent's own speculation.

**Surprising people.** A user who mentioned a divorce in one conversation may not want it raised in
the next. Let people see, correct and delete what is stored, and do not store sensitive categories
unless the product needs them. [Module 11](../../11-safety-and-security/README.md) covers privacy.

## When not to add long-term memory

Every memory feature adds an extraction prompt, a store, a retrieval step, a deletion path and a new
way to be wrong. Skip it when:

- each request stands alone (classification, one-off document questions)
- the source of truth is elsewhere. Do not "remember" an order's status. Call the orders API
- users can state their preferences once in a settings page, which is more reliable than inference
- a wrong memory would do more harm than a repeated question, as in most medical or legal intake

Start with a complete session log and, if you need it, a small explicit profile. Add a searchable
collection only when you can point to conversations it would have improved.

## Check yourself

1. A teammate says "the model learned my preferences after we chatted for an hour". What actually
   happened, and how could you prove it?
2. An agent should know that a customer's subscription was cancelled yesterday. Is that a memory
   problem?
3. You have a profile and a collection. A user says "I'm allergic to penicillin". Where does it go,
   and why not the other?
4. Why keep the raw log if you already extract facts from it?

<details>
<summary>Answers</summary>

1. The preferences were in the conversation history that the application re-sent on every call. To
   prove it, log the request body and look, or start a new session without the history.
2. No. Cancellation status has a source of truth, the billing system. Give the agent a tool to read
   it. A remembered copy can go stale and there is no reason to accept that risk.
3. The profile. It must be present on every relevant call, and a collection only returns it when the
   search happens to rank it highly.
4. Extraction loses information and your extraction prompt will improve. The log lets you rebuild,
   audit what was said, and debug why a memory exists.

</details>

Next: [Lesson 2: Managing the context window](02-managing-the-context-window.md)

## Further reading

- [Cognitive Architectures for Language Agents](https://arxiv.org/abs/2309.02427) (Sumers et al.),
  the source of the four-way division
- [MemGPT: Towards LLMs as Operating Systems](https://arxiv.org/abs/2310.08560) (Packer et al.)
- [Effective context engineering for AI agents](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents)
