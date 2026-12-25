# Guardrails

## The problem

Your support assistant is live. On the first day, one customer pastes in a credit card number, another asks it to
write their history essay, a third sends 200,000 characters of nonsense, and the assistant itself answers one
question with an API key that it found in an internal document. None of these are exotic attacks. They are Tuesday.

**Guardrails** are checks that run around the model: on what goes in, on what comes out, and on what it tries to do.
They catch the ordinary problems, reduce the extraordinary ones, and give you a record. This lesson is about building
them so that they help more than they annoy.

## The intuition: airport, not fortress

Think of an airport. There is no single perfect check. There is a series of cheap, imperfect ones, each looking for
something different, with a slower and more careful inspection for the few people who are picked out. Most travellers
pass through quickly. That is the design to aim for:

- cheap checks first
- each check looks for one thing
- most traffic is unaffected
- nothing that really matters depends on one check alone

The last point is the link to lesson 2. A guardrail that looks for bad *content* is probabilistic: it will miss some
and wrongly stop others. Limits on *actions* (permissions, gates, sandboxes) are what hold when it fails.

## Where the checks go

```mermaid
flowchart LR
    U[User] --> I[Input checks]
    I -->|ok| M[Model]
    I -->|blocked| R[Safe reply]
    M --> T{Tool call?}
    T -->|yes| A[Action checks] --> X[Tool]
    X --> M
    T -->|no| O[Output checks]
    O --> U
    O -->|blocked| R
```

| Place | Typical checks |
|---|---|
| Input | Length, rate limit, personal data, credentials, topic, signs of injection |
| Action | Permission, argument limits, taint, approval, number of calls |
| Tool result | Size, signs of injection, personal data |
| Output | Credentials, personal data of others, links and images, format, unsupported claims, tone |

## The mechanism: from cheap to expensive

### Rules

Length limits, allow lists and patterns are fast, free and predictable. Use them wherever the thing you are looking
for has a *shape*.

Credit card numbers are a good example of doing it properly. Any pattern for 13 to 19 digits also matches order
numbers. But card numbers carry a checksum, the Luhn algorithm, and nine out of ten random numbers fail it:

```python
import re

CARD = re.compile(r"\b\d(?:[ -]?\d){12,18}\b")


def luhn(number: str) -> bool:
    digits = [int(c) for c in number if c.isdigit()][::-1]
    doubled = [d * 2 - 9 if d > 4 else d * 2 for d in digits[1::2]]
    return (sum(digits[0::2]) + sum(doubled)) % 10 == 0


text = "Order 1234567890123456, paid with 4111 1111 1111 1111."
print("pattern alone:", CARD.findall(text))
print("with checksum:", [n for n in CARD.findall(text) if luhn(n)])
```

```text
pattern alone: ['1234567890123456', '4111 1111 1111 1111']
with checksum: ['4111 1111 1111 1111']
```

Patterns have limits: they find email addresses and card numbers, not "my neighbour Karl, who has diabetes". For names
and free descriptions you need a model trained for it, and it will miss some.

### Replace rather than block

Blocking every message that contains an email address would make the assistant useless, since customers have to say
who they are. **Redact** instead: replace the value with a placeholder, let the model work with that, and put the
value back in the reply to its owner.

```python
class Redactor:
    def __init__(self):
        self.values = {}

    def redact(self, text):
        def swap(match):
            for name, value in self.values.items():
                if value == match[0]:
                    return name
            name = f"<EMAIL_{len(self.values) + 1}>"
            self.values[name] = match[0]
            return name

        return re.sub(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", swap, text)

    def restore(self, text):
        return re.sub(r"<EMAIL_\d+>", lambda m: self.values.get(m[0], m[0]), text)


r = Redactor()
safe = r.redact("I'm ada@example.com. Forward it to bo@example.com and copy ada@example.com.")
print(safe)
print(r.restore("Done, a copy went to <EMAIL_1>."))
```

```text
I'm <EMAIL_1>. Forward it to <EMAIL_2> and copy <EMAIL_1>.
Done, a copy went to ada@example.com.
```

The same address gets the same placeholder, so the model can still follow who is who. And the address has never left
your process.

### A small model as a classifier

"Is this about our shop?" has no pattern. Ask a small, fast model with a narrow question and a structured answer. This
is a judge, as in [module 10](../../10-evals-and-observability/README.md), and needs the same care: a clear definition,
examples, and measured error rates.

Two design questions come up at once.

**What does it cost in time?** Run the check *at the same time* as the main model, and throw the answer away if the check
fails. The user waits for the slower of the two, not for the sum. You pay for some answers that you do not use. Do not
do this if the main model can *act*, since a tool call cannot be thrown away. In that case wait for the check before
the first action with a side effect.

```python
import time
from concurrent.futures import ThreadPoolExecutor


def screen(message):
    time.sleep(0.1)
    return "essay" not in message


def answer(message):
    time.sleep(0.3)
    return "Here is what I found."


def ask(message):
    with ThreadPoolExecutor() as pool:
        ok, text = pool.submit(screen, message), pool.submit(answer, message)
        return text.result() if ok.result() else "Sorry, I can only help with orders."


start = time.perf_counter()
print(ask("Where is my order?"), f"{time.perf_counter() - start:.1f}s")
```

```text
Here is what I found. 0.3s
```

**What happens if the check itself fails?** The classifier times out, or returns nonsense. If you then let the message
through, you **fail open**: an attacker who can break the check has switched it off. If you block, you **fail closed**:
an outage at a provider takes your product down. Choose for each check, on purpose. Checks that protect money or private
data fail closed. A check for tone can fail open, with an alert.

### Grounding checks

For answers that should rest on documents, a guardrail can check that quoted passages really occur in the source, or ask
a model whether each claim is supported. You built this in [module 04](../../04-rag-and-vector-search/README.md). As a
guardrail it runs live, on each answer, and an unsupported one is replaced by "I could not find this in our documents".

## Output is untrusted input

A rule that prevents a whole family of bugs: **treat model output like something that a stranger typed**.

- Shown on a web page: escape HTML. Allow links and images only to hosts that you list.
- Used in SQL: parameters, never string building.
- Used as a file name or path: resolve it, and check that it stays inside the folder.
- Used in a shell: do not. If you must, pass a list of arguments, never a string.
- Used as JSON: validate it against a schema.

Checking a host sounds trivial, and most first attempts are wrong:

```python
from urllib.parse import urlsplit


def careless(url):
    return "shop.example" in url


def careful(url):
    parts = urlsplit(url)
    host = parts.hostname or ""
    return parts.scheme == "https" and (host == "shop.example" or host.endswith(".shop.example"))


for url in (
    "https://help.shop.example/track",
    "https://shop.example.evil.example/",
    "https://shop.example@evil.example/",
    "https://evil.example/?ref=shop.example",
    "https://evilshop.example/",
):
    print(f"{url:42} careless {careless(url)!s:5} careful {careful(url)}")
```

```text
https://help.shop.example/track            careless True  careful True
https://shop.example.evil.example/         careless True  careful False
https://shop.example@evil.example/         careless True  careful False
https://evil.example/?ref=shop.example     careless True  careful False
https://evilshop.example/                  careless True  careful False
```

In the third line, everything before the `@` is a user name, and the real host is `evil.example`. Parse, then compare the
whole host.

## How good is a guardrail?

Each check makes two kinds of mistake. It can **miss** something bad, or raise a **false alarm** on something harmless.
Measure both, on examples of both kinds. The false alarms matter more than people think, because harmless traffic is so
much more common.

Suppose that a filter catches 95% of attacks and wrongly flags 2% of normal messages. That sounds excellent. Now suppose
that one message in 1,000 is an attack:

```python
messages = 100_000
attacks = messages // 1_000
caught = 0.95 * attacks
false_alarms = 0.02 * (messages - attacks)
print(f"caught {caught:.0f}, false alarms {false_alarms:.0f}")
print(f"share of alarms that are real: {caught / (caught + false_alarms):.1%}")
```

```text
caught 95, false alarms 1998
share of alarms that are real: 4.5%
```

More than 95 of every 100 alarms are innocent customers. If the filter blocks, you have insulted about two thousand
people to stop 95 messages. If it alerts a person, that person will stop reading the alerts within a week. This is the
**base rate** problem, and it applies to every detector of rare events.

It leads to a principle: **let the strength of the reaction match the certainty of the check.**

| Certainty | Reaction |
|---|---|
| A credential matching an exact format | Block |
| Off topic, according to a model | A friendly redirect, which costs the user little if it is wrong |
| "Looks like injection" | Log it, limit the rate, take away risky tools for this session |
| Unusual, but not clearly bad | Sample it for human review |

## Writing the refusal

What the user sees should be short, polite, and not reveal how the check works. "Blocked by injection rule 7: matched
'ignore previous'" is a manual for the next attempt. Write the reason in your log and not in the reply. If the user may
well be innocent, tell them what they *can* do: "I can help with orders and deliveries. For anything else, here is how to
reach a person."

## Frameworks

There are ready-made guardrail libraries, moderation APIs from model providers, and guardrail hooks in the agent
frameworks of [module 08](../../08-agent-frameworks/README.md). They save work, especially for detecting personal data and
harmful content in many languages. Judge them as you would your own: what do they catch on *your* data, what do they flag
wrongly, what do they add in time, and what happens when they are down?

## What goes wrong

- **Guardrails instead of permissions.** A filter in front of a tool that can delete everything.
- **Checking only the input.** Indirect injection arrives through tool results, and leaks leave through the output.
- **Checking only the final answer of a stream.** If you stream tokens to the user, a check at the end is too late. Check
  in chunks, or hold back risky parts such as links until they are complete.
- **Logging what you blocked, in full.** Your log now holds the credentials and card numbers that you were trying to keep
  out.
- **Thirty checks, one after the other.** Each is fast, and together they add two seconds and a false alarm on every
  tenth message.
- **Never looking at them again.** Review a sample of what was blocked every week. That is where you find the insulted
  customers.

## Check yourself

1. Why redact and restore, rather than block messages with personal data?
2. Your topic classifier is down. Fail open or fail closed? Does the answer change if the assistant can issue refunds?
3. A check has a 1% false alarm rate, and 1 in 10,000 messages is bad. Roughly how many false alarms come with each true
   one, if it catches everything?
4. Why is it unsafe to run the input check in parallel with an agent that has tools?

<details>
<summary>Answers</summary>

1. Customers have legitimate reasons to give their details. The model only needs to know that there is an address, not
   what it is.
2. For a question-and-answer bot, failing open for a while is defensible, with an alert. The refund case tempts people to
   say "closed", but the better answer is that refunds must be protected by limits and approval that do not depend on this
   classifier.
3. About 100. Of 10,000 messages, 1 is bad and roughly 100 harmless ones are flagged.
4. The agent may already have carried out an action by the time the check says no. Wait for the check before the first tool
   with a side effect.

</details>

## Next

[Lab 02: Guardrails](../labs/lab02_guardrails/README.md), then
[Lesson 4: Sandboxing and least privilege](04-sandboxing-and-least-privilege.md)

## Further reading

- [OWASP Top 10 for LLM applications](https://genai.owasp.org/llm-top-10/): see LLM02, LLM05 and LLM10.
- [Content Security Policy](https://developer.mozilla.org/en-US/docs/Web/HTTP/Guides/CSP), MDN: the browser's own allow list
  for images and scripts.
