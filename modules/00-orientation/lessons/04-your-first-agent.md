# 4. Your first agent

## The problem

Ask a language model how many weeks you need to finish this course and it will give you an answer. The
answer will sound sensible, and it will be made up. The model does not know how long the modules take or
how much time you have. It produces plausible text, and "about ten weeks" is plausible.

You could paste the module hours into the prompt. That works until the numbers change, or until the
question needs a different fact. A better approach is to let the model *ask* for what it needs. You
provide functions, the model says which one to run and with which arguments, your code runs it and hands
back the result. Do that in a loop and you have an agent.

This lesson builds one in small steps. You will type about 40 lines. Module 03 goes through the same
ideas in depth, so do not worry about mastering every detail now.

## Step 1: call a model

Create a file called `hello.py` in the course root:

```python
from aiprep import get_llm

llm = get_llm(fallback=["Hello! I am a scripted reply, because no model is configured."])
response = llm.complete("Say hello in one sentence.")
print(response.text)
print("model:", response.model)
print("tokens in/out:", response.usage.input_tokens, response.usage.output_tokens)
```

```bash
uv run python hello.py
```

```text
[offline] no model configured, replaying a scripted one

Hello! I am a scripted reply, because no model is configured.
model: fake
tokens in/out: 7 16
```

`aiprep` is the course's small library. `get_llm()` looks in your `.env` and returns a client for your
provider. `fallback` is the script to replay when there is none. With a real provider, the text and the
token counts come from the model, and yours will differ from anything printed here.

Everything interesting is in `complete`. Text goes in, text comes out. The `usage` numbers are what you
would be billed for.

## Step 2: discover that the model has no memory

```python
from aiprep import Message, get_llm

llm = get_llm(fallback=["Nice to meet you, Ada.", "I don't know your name.", "Your name is Ada."])

r = llm.complete("My name is Ada.")
print(r.text)
print(llm.complete("What is my name?").text)

history = [Message.user("My name is Ada."), r.to_message(), Message.user("What is my name?")]
print(llm.complete(history).text)
```

```text
Nice to meet you, Ada.
I don't know your name.
Your name is Ada.
```

Each call starts from nothing. The second call fails because the model never saw the first. Chat
applications *look* as if they remember because they send the whole conversation again every time, as the
third call does.

Hold on to this, because it explains most of what follows. **The list of messages is the agent's entire
state.** Whatever is not in the list does not exist for the model.

Messages have a role. `user` is what comes from outside, `assistant` is what the model said, and `tool`,
which you are about to meet, is the result of a function.

## Step 3: describe a function to the model

```python
from aiprep import tool


@tool
def module_hours(topic: str) -> int:
    """Look up how many study hours one course topic takes."""
    return {"agents": 11, "rag": 12}[topic.lower()]


print(module_hours.name)
print(module_hours.description)
print(module_hours.parameters)
print(module_hours.run({"topic": "RAG"}))
```

```text
module_hours
Look up how many study hours one course topic takes.
{'additionalProperties': False, 'properties': {'topic': {'title': 'Topic', 'type': 'string'}}, 'required': ['topic'], 'title': 'module_hours_args', 'type': 'object'}
12
```

The model never sees your Python. It sees three things: the name, the description, and a schema of the
arguments. `@tool` builds them from the function's name, docstring and type hints. A **schema** is a
machine-readable description of what data must look like. Here it says: an object with one required string
called `topic`.

So the docstring is not a comment. It is the only documentation the model gets, and a vague one leads to
wrong calls.

## Step 4: see the model ask

```python
from aiprep import call, get_llm

llm = get_llm(fallback=[call("module_hours", topic="rag")])
response = llm.complete("How long does the RAG topic take?", tools=[module_hours])
print(repr(response.text))
print(response.stop_reason)
print(response.tool_calls)
```

(Add this below the code from step 3.)

```text
''
tool_use
[ToolCall(name='module_hours', args={'topic': 'rag'}, id='call_1')]
```

This is the point that beginners most often miss: **the model did not run anything.** It cannot. It
returned a request, "please run `module_hours` with topic `rag`", and then stopped. `stop_reason` tells you
that it is waiting for a tool result. Your code decides whether to run it. That gap between asking and doing
is where all permission checks, logging and safety measures live.

The `id` matters because a model may ask for several tools at once. Each result must say which request it
answers.

## Step 5: close the loop

Now put the pieces together:

```python
from aiprep import Message, call, get_llm, tool


@tool
def module_hours(topic: str) -> int:
    """Look up how many study hours one course topic takes."""
    return {"agents": 11, "rag": 12}[topic.lower()]


@tool
def weeks_needed(total_hours: float, hours_per_week: float) -> int:
    """Convert a number of study hours into whole weeks, rounded up."""
    return -int(-total_hours // hours_per_week)


tools = {t.name: t for t in (module_hours, weeks_needed)}

llm = get_llm(
    fallback=[
        [call("module_hours", topic="agents"), call("module_hours", topic="rag")],
        call("weeks_needed", total_hours=23, hours_per_week=6),
        "That is 23 hours, so about 4 weeks.",
    ]
)

messages = [Message.user("I have 6 hours a week. How long for agents and RAG?")]
for step in range(10):
    response = llm.complete(messages, tools=list(tools.values()))
    messages.append(response.to_message())
    if not response.tool_calls:
        print("ANSWER:", response.text)
        break
    for tool_call in response.tool_calls:
        result = tools[tool_call.name].run(tool_call.args)
        print("TOOL:  ", tool_call.name, tool_call.args, "->", result)
        messages.append(Message.tool_result(tool_call, result))
```

```text
TOOL:   module_hours {'topic': 'agents'} -> 11
TOOL:   module_hours {'topic': 'rag'} -> 12
TOOL:   weeks_needed {'total_hours': 23, 'hours_per_week': 6} -> 4
ANSWER: That is 23 hours, so about 4 weeks.
```

That is an agent. The `for` loop has four parts:

1. Send the whole conversation, with the list of available tools.
2. Add the model's reply to the conversation.
3. If it asked for no tools, it has finished.
4. Otherwise run each requested tool, add each result, and go round again.

Here is the same run as a sequence of messages:

```mermaid
sequenceDiagram
    participant U as You
    participant C as Your code
    participant M as Model
    U->>C: How long for agents and RAG?
    C->>M: question + tool descriptions
    M-->>C: call module_hours twice
    C->>C: run both
    C->>M: everything so far + 11, 12
    M-->>C: call weeks_needed(23, 6)
    C->>C: run it
    C->>M: everything so far + 4
    M-->>C: That is 23 hours, so about 4 weeks.
    C->>U: answer
```

Look at what nobody told the model. Our code never says "first look up both topics, then add them, then
divide". The model worked that out from the question and the tool descriptions. (In offline mode our script
plays that part. Run it with a real model to see it happen.) Ask "Which takes longer, agents or RAG?" and
the same code follows a different path.

If you have a real provider configured, try these now:

- "Which topic is longer, and by how much?"
- "How long would RAG take at 3 hours a week? What about at 12?"
- "What is the capital of Norway?" It should answer without tools.
- "How many hours does the cooking topic take?" Watch what happens.

## What goes wrong

That last question crashes the program:

```text
KeyError: 'cooking'
```

The model asked for something that does not exist, and the exception ended the run. Your instinct as a
programmer may be to prevent the bad call. In agent code, it is usually better to **tell the model what went
wrong and let it try again**:

```python
try:
    result, failed = tools[tool_call.name].run(tool_call.args), False
except Exception as e:
    result, failed = f"{type(e).__name__}: {e}", True
messages.append(Message.tool_result(tool_call, result, is_error=failed))
```

The model reads the error like any other result and can correct itself, or tell the user honestly that there
is no such topic. This works best when the message says how to do better.
`unknown topic 'cooking', choose from: agents, rag` leads to a fix. `KeyError: 'cooking'` leads to a guess.

Other failures you should expect:

| Failure | What you see | Defence |
|---|---|---|
| The model never finishes | the same tool, called again and again | a step limit, such as `range(10)` |
| The model invents a tool name | `KeyError` on `tools[...]` | return an error listing the real names |
| The model skips the tool and guesses | a confident number from nowhere | say in the instructions when tools must be used |
| Cost grows quickly | later steps are dearer than early ones | see below |

About cost: each round sends *everything so far*. If the conversation starts at 1,000 tokens and each step
adds 500, five steps send 1,000 + 1,500 + 2,000 + 2,500 + 3,000 = 10,000 input tokens, and not 3,000.
Long agent runs grow roughly with the square of the number of steps. Providers soften this with prompt
caching, which module 01 explains.

## When not to use an agent

This example did not need one. If the question is always "how many weeks for these topics at this pace",
write a function with three arguments. It would be instant, free and always right.

The agent earns its cost when questions vary in ways that you cannot list in advance. A practical test: if
you can write the steps down before seeing the question, write them as code.

## Check yourself

1. In step 5, why must we append the model's own reply to `messages` before we append the tool results?
2. Your agent has a `delete_file` tool. At what point can you stop it from deleting something important?
3. You renamed a tool from `weeks_needed` to `calc2` and removed its docstring. The Python code still works.
   What will change?
4. An agent run takes eight steps. The first request has 2,000 input tokens, and each step adds 1,000. How
   many input tokens are sent in total?

<details>
<summary>Answers</summary>

1. The model has no memory. Without its own request in the history, the results answer a question that was
   never asked. Providers check this too, and reject a tool result with no matching call.
2. Between the model's request and your call to `.run()`. The model only asks. Your code can refuse, ask a
   human, or check the path.
3. The model will use it badly or not at all, because the name and description are all it knows about the
   tool. (`@tool` in fact refuses a function without a docstring, for this reason.)
4. 2,000 + 3,000 + ... + 9,000 = 44,000.

</details>

## Next

Build a sturdier version yourself: [Lab 01: your first agent](../labs/lab01_first_agent/README.md). Then take
the [quiz](../quiz.md).

## Further reading

- [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents), Anthropic.
- The course's own reference loop, [`aiprep/agent.py`](../../../aiprep/agent.py). It is about 80 lines, and you
  can already read most of it.
