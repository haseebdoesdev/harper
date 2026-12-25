# Lesson 03: Structured outputs

So far a person has read the model's replies. From here on, mostly code will. Code needs
`order_id`, not "Sure! The order ID appears to be...". This lesson is about getting data out of a
model in a shape you can rely on, and about how far that reliance should go.

## The problem

You ask for JSON. You get JSON, nearly always. Here is what the rest looks like:

````
Here is the JSON you asked for:
```json
{"category": "refund", "order_id": "ORD-7"}
```
Let me know if you need anything else!
````

`json.loads` fails on the first character. So you strip the code fence. Next week, a reply has a
trailing comma. You add a regex. Then the reply is cut off in the middle, because it hit the token
limit. Meanwhile the worst case raises no error at all: `"refund"` isn't one of your categories, and
the ticket disappears into a queue that nobody reads.

At a 1% failure rate and 50,000 tickets a day, that is 500 failures a day.

## Four levels of control

| Level | How | What you get |
|---|---|---|
| 1. Ask | "Reply with JSON only" | Usually JSON |
| 2. JSON mode | A provider setting | Valid JSON, any shape |
| 3. Structured outputs | Send a JSON Schema | JSON that follows your schema |
| 4. Validation in code | Pydantic plus your own checks | Values that make sense |

Use level 3 where the provider has it, and always add level 4. Level 1 remains the fallback for
models with nothing better. Level 2 is mostly of historical interest: OpenAI's guide recommends
structured outputs over JSON mode whenever they are available.

## The mechanism: constrained decoding

How can a provider *guarantee* a shape? Recall from module 01 that a model gives every token in its
vocabulary a score, and one is picked. **Constrained decoding** adds a step in between: before
picking, rule out every token that would make the output invalid.

You can build a toy version in 30 lines. The "model" below has fixed preferences. The "schema" is a
list of every valid output:

```python
VALID = ['{"label": "bug"}', '{"label": "billing"}', '{"label": "account"}']
VOCAB = ["Sure! ", '{"label": ', '"bug"', '"billing"', '"account"', '"refund"', "}", "<end>"]


def scores(text: str) -> dict[str, float]:
    """A pretend model: it likes to be chatty and wants to say "refund"."""
    if text.endswith('"') and "label" in text and not text.endswith('"label": '):
        return {"}": 9, "<end>": 1}
    if text.endswith(": "):
        return {'"refund"': 9, '"billing"': 6, '"bug"': 2, '"account"': 1}
    if text.endswith("}"):
        return {"<end>": 9}
    return {"Sure! ": 9, '{"label": ': 5} if not text else {'{"label": ': 9}


def allowed(text: str, token: str) -> bool:
    if token == "<end>":
        return text in VALID
    return any(v.startswith(text + token) for v in VALID)


def generate(constrained: bool) -> str:
    text = ""
    while True:
        options = scores(text)
        if constrained:
            options = {t: s for t, s in options.items() if allowed(text, t)}
        token = max(options, key=options.get)
        if token == "<end>":
            return text
        text += token


print("free:       ", generate(constrained=False))
print("constrained:", generate(constrained=True))
```

```text
free:        Sure! {"label": "refund"}
constrained: {"label": "billing"}
```

The model still wants to say "Sure!" and "refund". Those tokens are simply not on offer. Real
systems can't list every valid output, so they compile the schema into a grammar or state machine
that answers `allowed` quickly at each step. The Outlines paper in the reading list describes how
to index a whole vocabulary this way. Compiling takes time, which is why the first request with a
new schema can be slower.

Now look at what the toy shows about limits. The model's first choice was "refund", which isn't a
valid label, so it was pushed to its next preference, "billing". Here that is right. If the ticket
had been about something that fits no label, the constraint would have forced a wrong answer that
looks perfectly valid. **Constrained decoding guarantees the form of an answer. It cannot make the
answer true, and it can hide the fact that the model had no good one.**

## Schemas from Python types

Writing JSON Schema by hand is tedious and drifts from your code. Declare a pydantic model and
derive the schema from it:

```python
from typing import Literal

from pydantic import BaseModel, Field

from aiprep import FakeLLM


class Ticket(BaseModel):
    summary: str = Field(description="One sentence, in English, whatever the ticket's language")
    category: Literal["billing", "bug", "account", "feature", "other"]
    order_id: str | None = Field(description="Like ORD-1234; null if the ticket has none")


reply = '{"summary": "Wants a refund", "category": "billing", "order_id": null}'
ticket = FakeLLM([reply]).parse("...", Ticket)
print(ticket)
```

```text
summary='Wants a refund' category='billing' order_id=None
```

`llm.parse` sends the schema and validates the reply. It also closes the schema for you, setting
`additionalProperties: false` and listing every field as required, as both big providers ask:

```python
import json

from aiprep.llm import strict_schema

schema = strict_schema(Ticket)
print(json.dumps(schema["properties"]["order_id"]))
print(schema["required"], schema["additionalProperties"])
```

```text
{"anyOf": [{"type": "string"}, {"type": "null"}], "description": "Like ORD-1234; null if the ticket has none", "title": "Order Id"}
['summary', 'category', 'order_id'] False
```

## Designing a schema

The schema is part of the prompt. The model reads your field names and descriptions, so everything
in lesson 01 applies to them.

**Give every reality a place.** If tickets can lack an order number, allow `null`. If a ticket can
fit no category, add `"other"`. Then watch how often `other` turns up: when it grows, your
categories are out of date. A schema with no honest option forces dishonest answers.

**Required but nullable.** Write `order_id: str | None` with no default. The key must appear, and
the model must commit to a value or to `null`. If the field were optional, you couldn't tell
"there's none" from "I forgot". OpenAI requires every property to be listed as required, and
Anthropic recommends it.

**Put evidence before conclusions.** Fields are written in order. Place `quote` before `amount` and
`reason` before `decision`, for the reasons in lesson 02.

**Use enums for anything your code branches on.** `"high"`, `"High"` and `"urgent"` are three
different strings to an `if` statement.

**Choose types that survive.** Use integer cents, not floats, for money. Use ISO dates. Use a list
of `{key, value}` objects in place of a dictionary with unknown keys, because a closed schema can't
express those.

**Keep it small.** Each field you add is one more thing to get wrong. Ask for what the next step
uses. If you need 40 fields, two calls with 20 related fields each may do better than one, and are
easier to test.

### What the schema cannot do

Providers support different parts of JSON Schema. As of December 2026, according to their docs:

| Feature | Anthropic | OpenAI |
|---|---|---|
| `enum`, `anyOf`, nested objects | yes | yes, but the root can't be an `anyOf` |
| `pattern` and common `format`s | yes, no lookarounds or `\b` | yes |
| `minimum`, `maximum`, `multipleOf` | rejected with an error | yes |
| `minLength`, `maxLength` | accepted, **not enforced** | yes |
| `minItems`, `maxItems` | only `minItems` of 0 or 1 | yes |
| `allOf` | partly | no |
| Dictionaries with arbitrary keys | no | no |

So the innocent-looking `priority: int = Field(ge=1, le=5)` works on one provider and fails on
another, since pydantic turns it into `minimum` and `maximum`. The portable approach is to keep
ranges out of the schema: state the rule in the description and enforce it with a validator.
(`strict_schema` does this for you, moving such limits into the description, but don't count on every
library being so careful.)

```python
from pydantic import ValidationError, field_validator


class Triage(BaseModel):
    reason: str
    priority: int = Field(description="1 (can wait) to 5 (customer cannot work)")

    @field_validator("priority")
    @classmethod
    def in_range(cls, value: int) -> int:
        if not 1 <= value <= 5:
            raise ValueError("must be from 1 to 5")
        return value


print("minimum" in json.dumps(Triage.model_json_schema()))
try:
    Triage.model_validate_json('{"reason": "Site is down", "priority": 10}')
except ValidationError as e:
    print(e.errors()[0]["loc"], e.errors()[0]["msg"])
```

```text
False
('priority',) Value error, must be from 1 to 5
```

The official SDKs have helpers that rewrite a pydantic model for you, for instance by moving
unsupported limits into the description. `aiprep` leaves out that step to stay small, so with it,
use validators.

## Validate, then repair

Even with a guaranteed shape, your validators can fail. The error message is useful: send it back.

```mermaid
sequenceDiagram
    participant C as Your code
    participant M as Model
    C->>M: prompt + schema
    M-->>C: {"priority": 10, ...}
    Note over C: validator: must be from 1 to 5
    C->>M: history + "priority: must be from 1 to 5"
    M-->>C: {"priority": 5, ...}
```

Include the model's own bad answer in the history. Without it, "fix the priority" refers to
nothing. Cap the attempts at two or three: if the model fails twice on the same error, the prompt or
the schema is asking for something the input doesn't support, and a third try will cost money
without changing that.

You will write this loop in lab 01.

### When not to retry

Before you parse anything, check *why* the model stopped:

| Stop reason | Meaning | Do |
|---|---|---|
| `end_turn` | Finished | Validate |
| `max_tokens` | Cut off | Raise the limit, or split the task. Never parse a partial reply |
| `refusal` | Declined | Don't argue. Send it to a person, or another route |
| `other` | Includes the provider giving up on matching the schema | Resend once, then look at the schema |

The second row is the dangerous one. A cut-off reply normally breaks the JSON, but a lenient parser
will "repair" it by closing the brackets, and you get a valid invoice with 6 of its 40 lines. The
last row is real as well: Anthropic's newest models can return the stop reason
`schema_enforcement_failed` with an unusable body, which `aiprep` reports as `other`.

## Valid is not true

Everything above checks form. An invoice total of `$9,999.00` is well formed whether or not it
appears on the invoice. You need separate checks on the content:

- **Grounding.** Ask for a verbatim quote and search for it in the source. This is cheap, needs no
  model, and catches many inventions.
- **Consistency.** Do the lines add up to the total? Is the end date after the start date?
- **Existence.** Look up the order number in your database.

Handle these failures differently. A malformed date is the model's slip, and a retry is
appropriate. Lines that don't add up may mean that the *invoice* is wrong. Tell the model to fix it,
and it will alter a number until the sum works, destroying the evidence. **Retry on form. Escalate
on content.**

## Does structure hurt quality?

It can. A 2024 study titled "Let Me Speak Freely?" found that models reasoned significantly worse
when forced into strict formats, and that stricter formats hurt more. The usual explanation is
simple: a schema that goes straight to the answer leaves no room to think.

There are three ways to give that room back:

1. Use a model with built-in reasoning. On Claude, the schema applies only to the final reply and
   not to the thinking before it.
2. Put a `reasoning` field first.
3. Make two calls: one to work the problem out in free text, and one to extract the result into the
   schema. The second can use a small, cheap model.

Measure it on your task before choosing the most expensive option.

## When not to use structured outputs

- A person will read the result. Prose forced through JSON tends to come out flat, and long
  Markdown strings inside JSON are awkward for the model and for you.
- You are generating code or a document. Ask for it directly, between tags.
- You want the model to *do* something. That is tool calling
  ([module 03](../../03-tools-and-agent-loop/README.md)), which uses the same schemas to describe
  arguments.
- You need citations attached to the text. Some providers' citation features can't be combined with
  a schema. Module 04 covers the alternatives.

## Check yourself

1. Your schema has `sentiment: Literal["positive", "negative"]`. In testing, neutral messages are
   split about evenly between the two. The model is not confused. What is wrong?

   <details><summary>Answer</summary>

   The schema has no place for the truth. The model has to choose one of two wrong answers. Add
   `"neutral"`, and possibly `"mixed"`, and decide what your code does with them.
   </details>

2. Extraction works in development. In production, long contracts produce valid objects with
   missing clauses. Where do you look first?

   <details><summary>Answer</summary>

   The stop reason. Long contracts mean long outputs, which hit `max_tokens`. If anything between
   the API and your code repairs broken JSON, a truncated reply turns into a valid object with a
   short list.
   </details>

3. A validator checks that `total == sum(lines)`, and the repair loop feeds failures back. Accuracy
   on `total` drops. Why?

   <details><summary>Answer</summary>

   On documents where the printed total disagrees with the lines, or where a line was missed, the
   model is told that its correct total is an error. So it changes it. The check is about content.
   It should flag the document, not trigger a retry.
   </details>

4. Why does `reason` belong before `priority` in `Triage`?

   <details><summary>Answer</summary>

   Fields are generated in order. With `reason` first, the priority is chosen after the argument
   for it has been written. The other way round, the reason is written to justify a number that is
   already fixed.
   </details>

## Further reading

- [Structured outputs](https://platform.claude.com/docs/en/build-with-claude/structured-outputs) and [schema rules](https://platform.claude.com/docs/en/build-with-claude/structured-outputs/schema-rules), Anthropic
- [Structured outputs](https://developers.openai.com/api/docs/guides/structured-outputs), OpenAI
- [Efficient Guided Generation for Large Language Models](https://arxiv.org/abs/2307.09702) (Willard and Louf, 2023), the paper behind Outlines
- [Let Me Speak Freely?](https://arxiv.org/abs/2408.02442) (Tam et al., 2024)

**Next:** build it in [Lab 01: Structured extractor](../labs/lab01_structured_extractor/README.md),
then read [Lesson 04: Context engineering](04-context-engineering.md)
