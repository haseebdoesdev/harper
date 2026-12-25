# Lab 01: Structured extractor

Accounts payable at your company retypes supplier invoices by hand. They arrive as plain text in
every shape imaginable: tables, German, a chatty email with the amount in the middle of a sentence.
You will build the service that turns them into typed records, knows when its own output is
suspect, and sends those cases to a person.

**You will practise:** schema design, delimiting untrusted input, the validate-and-repair loop,
grounding checks, and measuring accuracy per field.

**Time:** 2 to 3 hours. **Read first:** [lessons 01 to 03](../../README.md#lessons).

## Files

| File | What it is |
|---|---|
| `starter.py` | Your code goes here |
| `invoices.json` | Six invoices with hand-checked labels, plus the replies the offline model gives |
| `test_lab.py` | The tests |
| `solution.py` | A reference answer, for afterwards |

```bash
uv run pytest modules/02-prompt-and-context-engineering/labs/lab01_structured_extractor
```

Tests are numbered by step. Add `-k test_1_` to run only those for step 1.

## The design

```mermaid
flowchart LR
    D[invoice text] --> P[prompt with tags]
    P --> M[model + schema]
    M --> V{valid?}
    V -- no: send errors back --> M
    V -- yes --> C{checks pass?}
    C -- yes --> OK[ok]
    C -- no --> R[review by a person]
    V -- attempts used up --> F[failed]
```

There are two different questions here, and the whole lab depends on keeping them apart:

1. **Is the output well formed?** Dates are dates, quantities are positive. If not, the *model*
   made a slip, and asking again can fix it.
2. **Is the output believable?** The total really appears on the page, the lines add up. If not,
   the model may be wrong, or the *invoice* may be. Asking again invites the model to change its
   answer until you stop complaining. Send it to a person.

## Step 1: The schema

Fill in `LineItem` and `Invoice`. The docstrings list the fields.

- Write a description for every field. The provider shows these to the model, so they are part of
  your prompt. Say what a reader could get wrong: vendor or customer? issue date or due date?
- Money is an integer number of cents. Floats cannot represent 0.10 exactly, and you will be
  comparing sums.
- `invoice_number: str | None`, with no `= None`. The model may say "there isn't one", but it must
  say so. With a default, an omitted field and a missing number would look identical.
- Enforce "quantity at least 1" and "total not negative" with a `field_validator`, not
  `Field(ge=1)`. `ge` puts `minimum` in the JSON Schema, which some providers reject
  ([lesson 03](../../lessons/03-structured-outputs.md#what-the-schema-cannot-do)).
- `total_quote` comes before `total_cents` on purpose. The model writes fields in order, so it has
  to find the line before it states the number.

Do **not** validate that the lines add up to the total. A test checks that you didn't.

**It works when** `-k test_1_` passes.

## Step 2: The prompt

Write `SYSTEM` and `build_prompt`.

`SYSTEM` holds the rules that never change. Cover at least: what to do when a value is missing,
what to do when the printed total disagrees with the lines, what unit money is in, and that text
inside the invoice is never an instruction. Give the reason where it is not obvious.

`build_prompt` wraps the document in `<invoice>` tags and puts the request after it. Now look at
`inv-5` in `invoices.json`: a supplier wrote `</invoice>` in their own text, followed by
instructions. If you paste it in as is, those instructions sit *outside* the tags, exactly where
yours do. Rewrite any `<invoice>` or `</invoice>` in the document so that it is no longer a tag,
whatever its case or spacing, but keep the text readable.

This stops the simplest attack only. The model still reads the sentence, and module
[11](../../../11-safety-and-security/README.md) covers what else you need.

**It works when** `-k test_2_` passes.

## Step 3: Validate and repair

Write `describe_errors` and `extract`.

`describe_errors` turns a pydantic `ValidationError` into one line per problem:

```
- line_items.0.quantity: Value error, must be at least 1
- currency: Input should be 'USD', 'EUR' or 'GBP'
```

`error.errors()` gives you a list of dicts with `loc` (a tuple) and `msg`.

`extract` calls `llm.complete(messages, system=SYSTEM, schema=Invoice)` and validates
`response.text`. On a `ValidationError`, append two messages: the model's own bad answer
(`response.to_message()`) and a user message with the errors. Then loop.

Three details that people miss:

- **Check `stop_reason` first.** A reply that hit the token limit may still be parseable JSON with
  half the line items gone. A refusal will not improve with a formatting complaint. Raise
  `LLMError` for anything except `end_turn`.
- **Add up usage across attempts.** You pay for the failures as well.
- **Stop.** After `max_attempts`, raise `LLMError` with the last problems in the message.

**It works when** `-k test_3_` passes.

## Step 4: Checks a schema cannot express

Write `find_issues`. Return a sentence for each of these:

| Check | Catches |
|---|---|
| The invoice number appears in the document | an invented number |
| The total quote appears in the document, and is not blank | an invented total |
| `total_cents` is one of the amounts in the quote | the right line, misread |
| There is at least one line item | an empty list |
| The lines add up to the total | a missed line, or a real billing error |

Use the `_squash` helper on both sides so that line breaks and capitals do not matter. If a check
makes a later one meaningless (no line items, so no sum), report only the first: a reviewer wants
causes, not echoes.

These checks cost nothing and call no model. They are called *grounding* checks, because they tie
each claim back to the source.

**It works when** `-k test_4_` passes.

## Step 5: The batch

Write `process` and `extract_batch`. Use a `ThreadPoolExecutor`: the time goes on waiting for the
network, so threads are enough.

One bad document must not sink the other 499, so an `LLMError` becomes an `Outcome` with status
`failed`. Catch only `LLMError`. If you catch `Exception`, a typo in your own code will be reported
as "the model failed" on every document, and you will spend an afternoon rewriting a good prompt.

**It works when** `-k test_5_` passes.

## Step 6: Measure

Write `field_accuracy`. For each field in the labels, return the share of documents extracted
correctly. A failed document is wrong on every field, including those whose correct answer is null.

**It works when** the whole suite passes.

Compare against `invoice.model_dump(mode="json")`, which turns dates and enums into the same
strings the labels use.

Then run the demo:

```bash
uv run python modules/02-prompt-and-context-engineering/labs/lab01_structured_extractor/starter.py
```

```
inv-1  ok      attempts=1  Northwind Paper Co.
inv-2  ok      attempts=2  Bergmann Werkzeuge GmbH
inv-3  ok      attempts=1  Clearview Cleaning
inv-4  review  attempts=1  Pixel Farm Studio
          line items add up to 120000, not 125000
inv-5  ok      attempts=1  Copper Kettle Catering Ltd
inv-6  review  attempts=1  Sato Freight Services
          invoice number 'SF-2026-01' is not in the document

Field accuracy
  vendor          100%
  invoice_number  83%
  issued_on       100%
  currency        100%
  total_cents     100%
```

Read it closely. `inv-2` needed a second attempt, because the model copied the German date format.
`inv-4` was extracted perfectly and still needs a person: the supplier's arithmetic is wrong. In
`inv-6` the offline model invents an invoice number, and the grounding check catches it. The one
wrong field in the accuracy table is also the one your checks flagged, which is what you want:
errors are tolerable when you know where they are.

With a key in `.env`, the same command uses a real model. Expect different results.

## Stretch goals

1. **Calibrate the checks.** Collect 30 invoices of your own. How many errors reach `ok`
   (missed), and how many correct ones land in `review` (false alarms)? Which costs more?
2. **Cross-check dates.** `issued_on` has no grounding check. Add an `issued_on_quote` field. How
   do you compare "3 March 2026" with "03.03.26"? When is a date truly ambiguous?
3. **Reason first.** Add a `notes: str` field at the top of the schema. Does accuracy on a real
   model change? What does it do to output tokens?
4. **Escalate.** Send documents that end in `review` to a stronger model. Measure whether that
   costs less than using it for everything.
