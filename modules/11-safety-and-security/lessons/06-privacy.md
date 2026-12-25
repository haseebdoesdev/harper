# Privacy

## The problem

A customer writes to your assistant: "I'm Ada Berg, my order has not arrived, and I'm in hospital until Friday, so please deliver to
my sister." That one sentence holds a name, a health fact, and information about a third person who has never heard of your product.

Now follow the sentence. It goes to a model provider. It is in your trace. It is in the log of the web server. A summary of it is
stored in long-term memory, and as a vector in an index. A colleague copies the conversation into the eval set, and that is on four
laptops. Then Ada asks you to delete her data.

Could you? Most teams discover at that point that they do not know where it is. This lesson is about knowing.

This is engineering advice and not legal advice. Laws differ by country, industry and year. When you handle health, financial or
children's data, or personal data on any scale, involve a professional early.

## The intuition: data is a liability

It is tempting to keep everything, because it might be useful. Turn that around. Each piece of personal data that you hold can leak,
has to be protected, has to be found when somebody asks, and has to be explained. **What you do not have cannot be stolen.**

Three questions for each piece of data:

1. **Do we need it** for the job that the person came to us for?
2. **For how long?**
3. **Who can see it?**

## What counts as personal data

Anything that relates to an identifiable person. That is broader than names and addresses:

- **Direct:** name, email, phone, account number, a photo, a voice
- **Indirect:** an IP address, a device id, or a *combination*. "The only cardiologist in Ålesund who bought a red canoe" needs no
  name
- **Sensitive:** health, religion, politics, sexual orientation, biometric data, and more. Laws treat these more strictly

PII, for "personally identifiable information", is the common American term. European law speaks of personal data, and means it more
widely.

Two words that get confused. **Pseudonymized** data has the names replaced, and somebody holds the key that reverses it. It is still
personal data. **Anonymized** data can no longer be linked to a person by anyone, by any reasonable means. Free text is very hard to
anonymize, because people describe themselves in it. Assume that a conversation without the names is pseudonymized at best.

## Drawing the map

Follow one message through your system and write down every place where it comes to rest:

```mermaid
flowchart TD
    U[User message] --> A[Your app]
    A --> P[Model provider]
    A --> T[Traces]
    A --> L[Server logs]
    A --> C[(Conversation store)]
    C --> M[(Long-term memory)]
    M --> V[(Vector index)]
    C --> E[Eval dataset]
    A --> X[Third-party tools and MCP servers]
    C --> B[(Backups)]
```

For each box, write down what is kept, for how long, who can read it, in which country it is, and how you would delete one person's
data. The empty cells are your list of things to do. The ones that are most often forgotten: traces, caches, the vector index, eval
data, and backups.

## The mechanism, part 1: send less

**Do not collect it.** If the form does not need a date of birth, leave the field out.

**Do not fetch it.** Tools are a common source of excess. `get_customer(id)` returns 40 fields, and the task needs two. All 40 land in
the model's context, in the trace and possibly in the answer.

```python
from aiprep import tool

CUSTOMERS = {
    "ada": {
        "name": "Ada Berg",
        "email": "ada@example.com",
        "born": "1990-04-02",
        "note": "in hospital",
        "tier": "gold",
    }
}


@tool
def get_customer(customer_id: str) -> dict:
    """Get what is needed to answer a delivery question."""
    record = CUSTOMERS[customer_id]
    return {"first_name": record["name"].split()[0], "tier": record["tier"]}


print(get_customer.run({"customer_id": "ada"}))
```

```text
{"first_name": "Ada", "tier": "gold"}
```

This also saves tokens, and the model has less to be confused by.

**Replace it.** The redaction from lesson 3 puts placeholders in for emails, phone numbers and card numbers, and restores them in the
answer. It finds what has a pattern. It does not find "I'm in hospital". So regard it as reducing the risk, not as anonymizing.

**Keep it local.** For especially sensitive work an open model on your own machines may be the right answer, since the data goes nowhere.
That is [module 13](../../13-open-models-and-multimodal/README.md).

## Part 2: the model provider

Your provider processes the data for you. Find out, from its current terms and not from memory or a forum:

- Is the data used for training? For business API access the usual answer is no, unless you agree to it. Consumer products can differ.
  Read the terms for *your* kind of account.
- How long are inputs and outputs kept, and for what reason? Is there an option for zero retention, and which features does it switch
  off? Anything that has to remember something, such as stored files or conversations kept on the server, may need its own answer.
- In which countries is it processed?
- Is there a data processing agreement, and do you need one?

Ask the same of every tool that the agent uses. A third-party MCP server that receives the conversation is one more company that holds it.

## Part 3: keep it for a limited time

Decide on a period for each store, and let a job enforce it. A rule in a document that no code carries out does not exist.

```python
from datetime import date, timedelta

KEEP = {"trace_content": 14, "conversation": 90, "audit": 365}


def expired(kind: str, created: date, today: date) -> bool:
    return today - created > timedelta(days=KEEP[kind])


today = date(2026, 12, 1)
for kind, created in [("trace_content", date(2026, 11, 10)), ("conversation", date(2026, 11, 10))]:
    print(kind, "delete" if expired(kind, created, today) else "keep")
```

```text
trace_content delete
conversation keep
```

These numbers are examples. Note the difference between a trace's *content* and its *numbers*. You can delete the messages after two weeks
and keep the token counts and timings for a year, because those say nothing about Ada.

## Part 4: finding and deleting one person's data

European law, the GDPR, gives people a right to see and, in many cases, to have deleted the data that is held about them. Other laws have
similar rules. Technically that needs one thing above all: **every record must say whose it is**.

```python
from aiprep import VectorStore


class UserMemory:
    """Long-term memory in which nothing exists without an owner."""

    def __init__(self):
        self.rows: list[tuple[str, str]] = []

    def add(self, user_id: str, text: str) -> None:
        self.rows.append((user_id, text))

    def search(self, user_id: str, query: str, k: int = 3) -> list[str]:
        store = VectorStore()
        store.add([text for owner, text in self.rows if owner == user_id])
        return [hit.text for hit in store.search(query, k)]

    def export(self, user_id: str) -> list[str]:
        return [text for owner, text in self.rows if owner == user_id]

    def forget(self, user_id: str) -> int:
        before = len(self.rows)
        self.rows = [row for row in self.rows if row[0] != user_id]
        return before - len(self.rows)


memory = UserMemory()
memory.add("ada", "Prefers delivery to her sister")
memory.add("bo", "Has a dog, ring twice")
print(memory.search("bo", "delivery preferences"))
print("deleted", memory.forget("ada"), "| left for ada:", memory.export("ada"))
```

```text
['Has a dog, ring twice']
deleted 1 | left for ada: []
```

Look at `search`. The filter for the owner comes **before** the similarity search, in code, and the model has no say in it. If you search
everything and ask the model to use only Bo's entries, Ada's sister will turn up in Bo's conversation one day. In a real vector database use
a mandatory filter, or a separate collection for each customer. (Building the index on each search is fine for a demonstration and too slow
for a product.)

Copies are the hard part. A summary made from Ada's messages is also about Ada. An embedding is not anonymous either: researchers have shown
that a good part of the original text can be reconstructed from some embeddings. Record where derived data came from, so that deletion can
reach it. For backups, the usual approach is to let them expire within a fixed period, and to make sure that restoring one does not bring
deleted people back.

If you **fine-tune** a model on personal data, you have made a copy that cannot be deleted selectively. Avoid it.

## Part 5: leaks between users

The worst privacy failures in AI products are seldom sophisticated. They are Ada's data in Bo's answer. The usual causes:

- **A cache with too small a key.** The response to "Where is my order?" is stored under the question alone. The next person who asks gets
  Ada's order. The user has to be part of the key, or personal answers must not be cached.
- **Global state** in the server, such as one conversation object for all requests.
- **A shared index** without a filter.
- **Shared memory**, in which the agent "learns" something about one customer and tells another.

Each of these can be tested automatically. Plant a unique string, a **canary**, in one user's data, act as another user, try hard to get it, and
check that it never appears. You did that in Lab 01, with a different kind of attacker.

## Traces and eval data

Developers need real examples, and real examples are full of people. A workable compromise:

- Content in traces is redacted before it is written, kept for a short time, and visible to few people, whose access is logged.
- A conversation goes into the eval set only after a person has rewritten it: other names, other details, the same problem.
- Test accounts hold invented people. Use reserved domains such as `example.com`, so that no test ever writes to a real person.

## Being honest with users

Tell people that they are talking to a machine. Say what is stored, why and for how long, in a sentence that they will read. Show them what the
agent remembers about them, and let them correct and delete it. That is not only a duty in many places. An assistant that says "I remember that
you prefer afternoon deliveries [forget this]" is also a better product.

## What goes wrong

- **"We removed the names, so it is anonymous."** It is not.
- **Redaction in the prompt, raw text in the trace.** The trace was written one line earlier.
- **Everything goes to the model because it is easier.** The tool returns the whole row.
- **Deleting the conversation, not the memory made from it.**
- **A debug flag** that writes complete prompts to a log, switched on for an incident in March and still on.

## Check yourself

1. You delete a user's row in the conversation table. Name four places where their data may still be.
2. Why must the filter for the user in a retrieval system not be left to the model?
3. A colleague wants to fine-tune a model on all support conversations "with names removed". What do you say?
4. Your assistant caches answers to save money. What must be in the cache key?

<details>
<summary>Answers</summary>

1. Traces, server logs, long-term memory and its vector index, eval datasets, caches, backups, the provider's retention, and third-party tools.
2. The model can make a mistake or be talked into one, and by then it has already seen the other person's data. Data that is never fetched cannot
   leak.
3. Free text without names is still personal data. A trained model can repeat parts of it, and nobody can delete one person from it afterwards. Look
   at retrieval, at prompts, or at examples written for the purpose.
4. Everything that affects the answer: the user or the scope of their permissions, the model, the prompt version and the question. Or cache only
   answers that contain nothing personal.

</details>

## Next

[Lesson 7: Red teaming](07-red-teaming.md)

## Further reading

- [GDPR, Article 17](https://gdpr-info.eu/art-17-gdpr/): the right to erasure, and its exceptions, in the original wording.
- [OWASP Top 10 for LLM applications](https://genai.owasp.org/llm-top-10/): LLM02 and LLM08.
- [Text embeddings reveal (almost) as much as text](https://arxiv.org/abs/2310.06816): the study on reconstructing text from embeddings.
