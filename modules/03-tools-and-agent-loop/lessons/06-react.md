# 6. ReAct, and what became of it

Almost every agent article mentions ReAct, and some frameworks have a class named after it. It is the
2022 idea behind the loop you just built. Knowing the original explains why agents look the way they
do, and gives you a working method for models that have no tool calling API.

## The problem it solved

In 2022 there were two promising ways to use a language model on hard questions, each with a flaw.

**Chain of thought** asks the model to reason in writing before it answers. This helps, but the
reasoning is sealed off from the world. If the model misremembers a fact in step one, everything after
it is built on sand.

**Acting** lets the model issue commands, such as searches, and read the results. It is grounded in real
data, but without reasoning in between, the model struggles to decide what to look for next or how to
combine what it found.

ReAct (short for *Reason + Act*) simply interleaves them:

```text
Question: Is the author of "The Left Hand of Darkness" older than the author of "Neuromancer"?
Thought: I need both authors and their birth years. I'll start with the first book.
Action: search[The Left Hand of Darkness]
Observation: ... a novel by Ursula K. Le Guin ...
Thought: Now I need her birth year.
Action: search[Ursula K. Le Guin]
Observation: ... born October 21, 1929 ...
Thought: ...
```

Each *thought* uses the last observation to choose the next action. Each *action* fetches facts that
the next thought can rely on.

## What the paper found

Yao et al. tested this with PaLM-540B, using a handful of written-out examples in the prompt. On two
knowledge tasks (their Table 1, in percent):

| Method | HotpotQA | FEVER |
|---|---|---|
| Plain prompting | 28.7 | 57.1 |
| Chain of thought (reason only) | 29.4 | 56.3 |
| Act only | 25.7 | 58.9 |
| **ReAct** | 27.4 | 60.9 |
| Best combination of ReAct and chain of thought | 35.1 | 64.6 |

(The best combination differs by column.) The results are more nuanced than the retellings. ReAct beat
acting alone on both, but on HotpotQA it was slightly *worse* than chain of thought. The paper's manual
review of transcripts explains why, and it is the most useful part:

- When **chain of thought** failed, 56% of the failures involved invented facts. For ReAct that was 0%
  in the sample.
- When **ReAct** failed, 47% were reasoning errors, including getting stuck repeating the same steps,
  and 23% came from searches that returned nothing useful.

You will recognise both of ReAct's failures: loops, and unhelpful tool results. The two previous
lessons are largely about them. On two interactive tasks, ReAct beat learned baselines by larger
margins, 34 and 10 percentage points of success rate.

## Building it: a text protocol

There was no tool calling API, so the protocol was plain text: a prompt that explains the format, a
parser that finds the action, and a loop. It is worth building once.

```python
import re

from aiprep import FakeLLM, Message

FACTS = {
    "The Left Hand of Darkness": "1969 novel by Ursula K. Le Guin.",
    "Neuromancer": "1984 novel by William Gibson.",
    "Ursula K. Le Guin": "American author, born October 21, 1929.",
    "William Gibson": "Author, born March 17, 1948.",
}


def search(query):
    return FACTS.get(query) or f"No page {query!r}. Pages: {', '.join(FACTS)}"


TOOLS = {"search": search}
PROMPT = """Answer the question by thinking and acting in turns. Use exactly this format:

Thought: what you know and what you need next
Action: search[page title]

Then stop. You will receive an Observation. When you know the answer, write:

Thought: why you are sure
Final Answer: the answer"""

ACTION = re.compile(r"^Action:\s*(\w+)\[(.*)\]\s*$", re.M)
FINAL = re.compile(r"^Final Answer:\s*(.+)", re.M | re.S)


def react(llm, question, max_steps=8):
    messages = [Message.user(f"Question: {question}")]
    for _ in range(max_steps):
        text = llm.complete(messages, system=PROMPT).text
        action, final = ACTION.search(text), FINAL.search(text)
        if action:
            text = text[: action.end()]  # drop anything invented after the action
        print(text)
        messages.append(Message.assistant(text))
        if action:
            name, argument = action.groups()
            tool = TOOLS.get(name)
            observation = tool(argument) if tool else f"unknown tool {name}. Use: {list(TOOLS)}"
        elif final:
            return final[1].strip()
        else:
            observation = "I could not find an Action or a Final Answer. Follow the format."
        print(f"Observation: {observation}")
        messages.append(Message.user(f"Observation: {observation}"))
    raise RuntimeError("step limit reached")


llm = FakeLLM(
    [
        "Thought: I need both authors.\nAction: search[The Left Hand of Darkness]",
        "Thought: Le Guin. When was she born?\nAction: search[Ursula K. Le Guin]",
        "Thought: 1929. Next, the other author.\nAction: search[Neuromancer]",
        "Thought: William Gibson. When was he born?\nAction: search[William Gibson]",
        "Thought: 1929 is before 1948.\nFinal Answer: Yes, Le Guin was born 19 years earlier.",
    ]
)
answer = react(llm, "Is the author of The Left Hand of Darkness older than Neuromancer's?")
```

```text
Thought: I need both authors.
Action: search[The Left Hand of Darkness]
Observation: 1969 novel by Ursula K. Le Guin.
Thought: Le Guin. When was she born?
Action: search[Ursula K. Le Guin]
Observation: American author, born October 21, 1929.
Thought: 1929. Next, the other author.
Action: search[Neuromancer]
Observation: 1984 novel by William Gibson.
Thought: William Gibson. When was he born?
Action: search[William Gibson]
Observation: Author, born March 17, 1948.
Thought: 1929 is before 1948.
Final Answer: Yes, Le Guin was born 19 years earlier.
```

Compare it with lesson 3. The skeleton is identical: a bounded loop, a model call, run the action,
append the result. Only the *encoding* of the request differs.

## Why text protocols are fragile

Models do not always follow formats. Here are three real categories of trouble, fed to the same parser:

```python
samples = {
    "invented observation": "Thought: look it up\nAction: search[Neuromancer]\n"
    "Observation: Written by Isaac Asimov.\nFinal Answer: Asimov",
    "decorated format": "**Thought:** look it up\n**Action:** search[Neuromancer]",
    "two arguments": 'Thought: book it\nAction: book_table["Chez Ana, Lyon", 4]',
}
for name, text in samples.items():
    action = ACTION.search(text)
    print(f"{name:22} action={action.groups() if action else None}")
```

```text
invented observation   action=('search', 'Neuromancer')
decorated format       action=None
two arguments          action=('book_table', '"Chez Ana, Lyon", 4')
```

- **Invented observations.** Having learned the pattern, the model happily writes the *next* line too
  and answers from its own fiction. Our loop drops everything after the first action. People also pass
  `Observation:` as a *stop sequence*, a string at which generation ends.
- **Decoration.** Bold markers, a code fence, a missing colon: the parser finds nothing. The error
  observation gives the model a chance to correct itself, at the price of a step.
- **Structure.** There is no schema. With two arguments, is the comma inside the name a separator? You
  end up inventing a small language and hoping that the model learns it from your prompt.

Native tool calling removes all three. The provider trains the model on one format, delimits calls with
special tokens, returns parsed structures, stops generation when a call is complete, and can enforce
your schema.

| | ReAct as text | Native tool calling |
|---|---|---|
| Action format | You define and parse it | API returns structured data |
| Arguments | A string | JSON matching a schema |
| Several calls at once | Awkward | Built in |
| Invented results | Must be cut off | Generation stops at the call |
| Works with | Any text model | Models trained for it |

## Where did the thoughts go?

ReAct's other half was the written thought before every action. Today's reasoning models do this
internally: they are trained to think before responding, and between tool calls too. Providers return
this as separate blocks, often summarised or hidden, and you pass them back unchanged so that the model
keeps its train of thought ([lesson 2](02-tool-calling-on-the-wire.md)).

This has a practical consequence. **Do not add "Thought:" scaffolding to a reasoning model with native
tools.** You would be asking it to think twice, the second time in a format it was not trained on. If you
want to follow along, ask for something with a purpose: *"Before a group of tool calls, say in one
sentence what you are about to check."* That gives users visible progress and you a readable trace.

Do not treat such text, or a reasoning summary, as proof of how the model reached its decision. It is
more generated text. For auditing, rely on what was *done*: the calls, the arguments and the results.

## When the text version still earns its place

- **Models without tool support**: small local models, older ones, or base models. Even then, first try
  constraining the output to a JSON schema, for example
  `{"thought": ..., "tool": ..., "args": {...}}`, which many local servers can enforce. That keeps the
  idea and drops the regular expressions.
- **Actions written as code.** A close relative lets the model write a short program that calls your
  tools, runs it in a sandbox, and returns the output. One step can then loop over fifty items or filter a
  large result before the model sees it. This is powerful, and it needs a real sandbox
  ([module 11](../../11-safety-and-security/README.md)).
- **Understanding other people's code.** When a framework offers a "ReAct agent", check whether it means
  this text format or simply a tool calling loop. Most now mean the loop.

## Summary of the module

You began with a model that can only write text. You then described functions as data, let the model ask
for them, ran them under your own rules, fed back the results, and put limits around the whole thing.
That is an agent, and every framework in [module 08](../../08-agent-frameworks/README.md) is a variation
on it.

## Check yourself

1. On HotpotQA, ReAct scored slightly below chain of thought. Why might someone still choose it?

<details><summary>Answer</summary>

Its answers were grounded: in the paper's sample, none of its failures came from hallucination, against
56% for chain of thought. A system that fails visibly ("search found nothing") is easier to trust and
improve than one that fails by inventing plausible facts. It can also use information newer than its
training data.
</details>

2. In `react`, what happens if you remove the line that cuts the text after the action?

<details><summary>Answer</summary>

Any invented observation stays in the history. The model then sees its own made-up result next to the
real one, and may prefer it. The loop would still run the action, which makes the bug hard to notice.
</details>

3. Name two of the paper's reported failure modes and the technique from this module that addresses each.

<details><summary>Answer</summary>

Repeating the same steps: detecting repeated calls and limiting steps (lesson 5). Uninformative search
results: tools that report what is available and suggest a next step, as `search` does here by listing
the pages (lesson 4).
</details>

4. A colleague adds "Always write Thought: before each tool call" to the prompt of a current reasoning
   model. What do you advise?

<details><summary>Answer</summary>

Remove it. The model already reasons before calls, so this duplicates effort and fights its trained
format. If the aim is visibility, ask for a one-sentence progress note instead. If the aim is
auditability, log the calls and results.
</details>

**Next:** [lab 03: a data analyst agent](../labs/lab03_data_analyst_agent/README.md), then the
[quiz](../quiz.md)

## Further reading

- Yao et al., [ReAct: Synergizing Reasoning and Acting in Language Models](https://arxiv.org/abs/2210.03629)
  (ICLR 2023). Tables 1 and 2 are the source of the numbers above.
