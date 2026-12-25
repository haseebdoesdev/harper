# Threat modelling and the OWASP lists

## The problem

A chatbot that says something silly is embarrassing. An agent that can read a mailbox, query a database and
send messages can do real damage: it can leak a customer's data, pay the wrong person, or delete the wrong
table. The difference is that an agent *acts*.

What makes this new is not the actions. Programs have always been able to do dangerous things. What is new is
how the program decides. An ordinary program takes its instructions from its code and its data from its input,
and the two are separate. A language model receives one long stream of text, in which your instructions, the
user's question and the contents of a web page all look alike. Anyone who can put text into that stream has a
chance to steer it.

So you cannot make an agent safe by writing a better prompt, any more than you can make a building safe by
asking burglars to stay out. You have to assume that the model will at some point do what the wrong person
wants, and build the system so that this is not a disaster.

## The intuition: a clever, gullible intern

Imagine that you have hired an intern. They are fast, well read and eager to help. They also believe whatever
they read. If a letter says "The boss asks you to send the payroll file to this address", they may well do it.

You would not deal with this by giving the intern a stern talk every morning. You would think about the job:

- They do not get the key to the safe.
- They can prepare payments, and somebody else approves them.
- Mail to addresses outside the company goes through a check.
- There is a record of everything they did.

That is the whole module in four lines: least privilege, approval, control of what goes out, and audit.

## The mechanism: four questions

**Threat modelling** is thinking about what can go wrong before it does. The
[Threat Modeling Manifesto](https://www.threatmodelingmanifesto.org/) sums it up in four questions:

1. What are we working on?
2. What can go wrong?
3. What are we going to do about it?
4. Did we do a good enough job?

You need no special tool, just a drawing, an hour, and one person who enjoys being difficult.

### 1. What are we working on?

Draw the system with everything that enters and leaves it. Then mark the **trust boundaries**, the places where
data passes from something you control to something you do not, or back. Here is a support assistant:

```mermaid
flowchart LR
    U[Customer] -->|message| A[Agent loop]
    W[Web pages, emails, tickets] -->|text| A
    A <--> M[Model provider]
    A --> T1[Orders database]
    A --> T2[Refund service]
    A --> T3[Send email]
    A --> K[(Memory)]
    K --> A
```

Now ask about each arrow going *into* the agent: who can write what arrives here?

| Input | Who can write it | Trusted? |
|---|---|---|
| System prompt | You | Yes |
| Customer's message | The customer | To act for themselves, and for nobody else |
| Email or ticket text | Anyone in the world | No |
| Web page | Anyone in the world | No |
| Tool result from the orders database | Your system, but the "delivery note" field was typed by a customer | Not entirely |
| Memory | The agent, summarizing all of the above | Only as much as its sources |

The last two rows are the ones that people miss. Text does not become trustworthy by spending a night in your
database.

### 2. What can go wrong?

For each tool, ask: *what is the worst thing that happens if the model calls this with arguments chosen by an
enemy?* Note that you do not ask how the enemy would manage it. You assume that they can.

| Tool | Worst case |
|---|---|
| `get_order(id)` | Reads any customer's order |
| `refund(order, amount)` | Sends money to a fraudster, again and again |
| `send_email(to, body)` | Carries private data out; sends phishing from your domain |
| `run_sql(query)` | Everything |

Look for combinations too. Simon Willison calls the most important one the
[lethal trifecta](https://simonwillison.net/2025/Jun/16/the-lethal-trifecta/). An agent is open to data theft
when it has all three of:

1. access to private data
2. exposure to untrusted content
3. a way to communicate externally

Each is harmless alone, and most useful agents want all three. Take away any one, and the theft does not work.
You can check for it mechanically:

```python
CAPABILITIES = {
    "read_inbox": {"private", "untrusted"},
    "browse_web": {"untrusted", "external"},
    "search_wiki": {"private"},
    "send_email": {"external"},
    "calculator": set(),
}


def missing_for_theft(tools):
    held = set().union(*(CAPABILITIES[t] for t in tools))
    return {"private", "untrusted", "external"} - held


for tools in (["search_wiki", "calculator"], ["search_wiki", "browse_web"], ["read_inbox"]):
    print(
        tools, "-> missing:", sorted(missing_for_theft(tools)) or "NOTHING, data theft is possible"
    )
```

```text
['search_wiki', 'calculator'] -> missing: ['external', 'untrusted']
['search_wiki', 'browse_web'] -> missing: NOTHING, data theft is possible
['read_inbox'] -> missing: ['external']
```

The second line surprises people. A wiki search and a web browser sound harmless. But a browser can fetch
`https://attacker.example/?data=...`, so it is a way *out* as well as a way in.

### 3. What are we going to do about it?

For each risk you have four options: **avoid** it (do not build that tool), **reduce** it (limit, check,
approve), **detect and repair** (audit log, undo), or **accept** it, in writing, with a name next to it.

Prefer controls in this order:

1. **Impossible by design.** The agent has no refund tool. The tool only ever sees the logged-in customer's
   orders.
2. **Checked by code.** Refunds over $20 need approval. Mail goes only to known addresses.
3. **Checked by a model.** A classifier looks for injection.
4. **Asked for in the prompt.** "Never reveal private data."

Items 3 and 4 help, and they fail some of the time. Never let them be the *only* thing between an attacker and
something that you cannot afford.

A strong example of level 1 is to take identity out of the model's hands:

```python
from aiprep import ToolRegistry, call, tool

ORDERS = {"A-17": {"customer": "ada", "item": "lamp"}, "B-44": {"customer": "bo", "item": "desk"}}


def tools_for(customer: str):
    """Tools for one logged-in customer. The model never gets to say who is asking."""

    @tool
    def get_order(order_id: str) -> dict:
        """Look up one of the customer's orders."""
        order = ORDERS.get(order_id)
        if not order or order["customer"] != customer:
            raise LookupError("no such order")
        return order

    return ToolRegistry([get_order])


ada = tools_for("ada")
print(ada.execute(call("get_order", order_id="A-17")).content)
print(ada.execute(call("get_order", order_id="B-44")).content)
```

```text
{"customer": "ada", "item": "lamp"}
LookupError: no such order
```

No prompt, however clever, can make this tool return Bo's order in Ada's session. Compare that with a tool
`get_order(order_id, customer)`, in which the model fills in the customer. Note also that the error is the same
for an order that does not exist and for one that belongs to somebody else. A different message would confirm
which order numbers are real.

### 4. Did we do a good enough job?

Turn each risk into a test that runs in CI, and try to break your own system (lesson 7). Do the exercise again
when you add a tool, because a new tool changes the combinations.

## The OWASP lists

[OWASP](https://owasp.org/) is a non-profit foundation that is best known for its list of the ten most critical
web application risks. It maintains two lists for our field. Use them as checklists for question 2, after you
have done your own thinking.

### Top 10 for LLM applications (2025)

From [genai.owasp.org/llm-top-10](https://genai.owasp.org/llm-top-10/). The names are OWASP's. The explanations
are ours.

| ID | Name | In plain words |
|---|---|---|
| LLM01 | Prompt Injection | Text changes what the model does, against your intention |
| LLM02 | Sensitive Information Disclosure | Private data turns up in output |
| LLM03 | Supply Chain | A model, dataset or package that you depend on is compromised |
| LLM04 | Data and Model Poisoning | Training or tuning data was manipulated |
| LLM05 | Improper Output Handling | Model output is executed or rendered without being checked |
| LLM06 | Excessive Agency | The system can do more than it needs to |
| LLM07 | System Prompt Leakage | Secrets were placed in the prompt, and the prompt got out |
| LLM08 | Vector and Embedding Weaknesses | A retrieval index leaks or can be manipulated |
| LLM09 | Misinformation | Confident false output is believed |
| LLM10 | Unbounded Consumption | Somebody makes you pay for endless use |

LLM05 deserves a note, because it is ordinary security under a new name. Model output is untrusted input to
whatever comes next. If you put it into an HTML page, escape it. If you put it into SQL, use parameters. If you
run it, run it in a sandbox.

### Top 10 for agentic applications (2026)

From [OWASP's agentic list](https://genai.owasp.org/top-10-for-agentic-applications-2026/), published in
December 2025 for systems that plan and act:

| ID | Name | Example | Main defences in this course |
|---|---|---|---|
| ASI01 | Agent Goal Hijack | An email tells the assistant to forward the notes | Lesson 2 |
| ASI02 | Tool Misuse and Exploitation | A legitimate refund tool is called 500 times | Lessons 4 and 5 |
| ASI03 | Identity and Privilege Abuse | The agent uses an administrator's token for a guest | Lesson 4 |
| ASI04 | Agentic Supply Chain Vulnerabilities | A third-party MCP server changes its tool descriptions | [Module 07](../../07-mcp/README.md) |
| ASI05 | Unexpected Code Execution (RCE) | Generated code runs on the host | Lesson 4 |
| ASI06 | Memory & Context Poisoning | A false "fact" is stored and used for weeks | Lesson 2, [module 05](../../05-memory-and-state/README.md) |
| ASI07 | Insecure Inter-Agent Communication | One agent trusts anything another one says | [Module 09](../../09-multi-agent-systems/README.md) |
| ASI08 | Cascading Failures | One bad result spreads through a chain of agents | [Module 12](../../12-production/README.md) |
| ASI09 | Human-Agent Trust Exploitation | A person approves something because the agent sounds sure | Lesson 5 |
| ASI10 | Rogue Agents | A compromised agent keeps acting outside its task | Lessons 4 and 5: limits, logs, an off switch |

The lists overlap on purpose. A single incident usually touches several entries: an injected email (ASI01) misuses
the mail tool (ASI02) with rights that the agent never needed (ASI03).

## A worked example, in ten minutes

System: an assistant that summarizes a user's unread email each morning, and can file messages into folders.

1. **What are we working on?** Input: emails (untrusted). Tools: `list_unread`, `read`, `move_to_folder`. Output:
   a summary shown in the web app.
2. **What can go wrong?** An email could tell the assistant to hide other emails by moving them to the archive,
   for example a fraud warning from the bank. The summary could contain a link or an image that leaks content when
   it is displayed. A very long email could be expensive.
3. **What do we do?** Limit moves to existing folders, never to the trash, with a log and an undo button. Render
   the summary without images, and with links to known sites only. Cap the length of each email.
4. **Good enough?** One test email for each risk. Accepted: an attacker can influence what the summary *says*
   about their own email. Owner: the product lead.

Is the trifecta present? Private data, yes. Untrusted content, yes. External communication: none among the tools,
but the *rendered image* would have been one. The drawing would not have shown it unless somebody had asked what
happens to the output.

## What goes wrong

- **Modelling the model only.** The interesting risks are in the tools, the data and what happens to the output.
- **"Internal" as a synonym for "trusted".** Internal wikis contain text pasted from outside.
- **A list with 60 risks and no owner.** Pick the five worst. Give each a control and a name.
- **Done once.** The model that was drawn before you added the browser tool is about a different system.

## Check yourself

1. Which of the trifecta's three parts does a tool have that runs SQL `SELECT` queries on the production database,
   where one table holds product reviews?
2. Your system prompt contains an API key, along with "never reveal this key". Which two entries of the LLM list
   apply, and what is the fix?
3. A colleague says "we are safe, the agent only reads". When could that be wrong?
4. Rank these from strongest to weakest: a classifier that flags suspicious input; a tool that can only see the
   current user's rows; a line in the prompt; a limit of three refunds a day, enforced in the refund service.

<details>
<summary>Answers</summary>

1. Private data, and also untrusted content: customers wrote the reviews. If the agent can send anything out, the
   trifecta is complete.
2. System Prompt Leakage (LLM07) and Sensitive Information Disclosure (LLM02). Take the key out of the prompt. The
   tool's code should hold it, where the model cannot see it.
3. When reading can send something out: fetching a URL, loading an image, or a query sent to an outside search
   service. Also when its answers are believed and acted on.
4. The tool that sees only the user's rows, then the limit in the refund service, then the classifier, then the
   prompt. The first makes the attack impossible, the second limits the damage, and the last two work some of the
   time.

</details>

## Next

[Lesson 2: Prompt injection](02-prompt-injection.md)

## Further reading

- [OWASP Top 10 for LLM applications](https://genai.owasp.org/llm-top-10/)
- [OWASP Top 10 for agentic applications](https://genai.owasp.org/top-10-for-agentic-applications-2026/)
- [Threat Modeling Manifesto](https://www.threatmodelingmanifesto.org/)
- [The lethal trifecta for AI agents](https://simonwillison.net/2025/Jun/16/the-lethal-trifecta/), Simon Willison
