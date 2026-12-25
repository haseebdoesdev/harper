# Interview preparation

Questions asked of AI engineers and AI architects, with answers you could give out loud. Say your own
answer first, then open ours. A good answer has three parts: the idea, a trade-off, and something you
have seen or measured yourself. Your labs and capstones supply the third.

**On this page:** [Questions by module](#questions-by-module) ·
[System design](#system-design) · [Coding exercises](#coding-exercises) ·
[Take-home projects](#take-home-projects) · [Your own stories](#your-own-stories) ·
[Questions to ask them](#questions-to-ask-them)

## Questions by module

### [LLM fundamentals](../modules/01-llm-fundamentals/README.md)

<details>
<summary><b>1.</b> How does an LLM produce text?</summary>

It turns the prompt into tokens, runs them through the network, and gets a probability for every possible next token. It picks one, appends it and repeats. Nothing in this process looks up facts, which is why output can be fluent and wrong.

</details>

<details>
<summary><b>2.</b> Why do models hallucinate, and what do you do about it?</summary>

Training rewards likely text, and a plausible invention is likely text. You cannot switch it off. Supply the facts (retrieval or tools), allow "I don't know", ask for quotes and check them in code, and measure it with cases that have no answer.

</details>

<details>
<summary><b>3.</b> What is attention, in two minutes?</summary>

Each token makes a query, a key and a value vector. Its query is compared with the keys of the tokens it may see, softmax turns the scores into weights, and it receives the weighted sum of the values. Scores are divided by √d so that softmax does not saturate. Several heads do this in parallel, and in a decoder a mask hides later tokens.

</details>

<details>
<summary><b>4.</b> What is the KV cache and why does it matter?</summary>

Keys and values of earlier tokens do not change, so they are stored rather than computed again for each new token. That makes generation affordable, but the cache grows with context length and with the number of concurrent requests, so it often decides how many users a GPU can serve.

</details>

<details>
<summary><b>5.</b> Why are output tokens slower and dearer than input tokens?</summary>

Input is processed in parallel in one pass. Output comes one token at a time, each needing its own pass. So shortening the output is usually the quickest way to cut latency.

</details>

<details>
<summary><b>6.</b> Which stop reasons must your code handle?</summary>

Finished, wants a tool, hit the length limit, and refused. The usual bug is treating a cut-off answer as complete, or running a tool call whose JSON was cut off.

</details>

<details>
<summary><b>7.</b> The context window is a million tokens. Why not send everything?</summary>

You pay for every token on every call, latency rises, and irrelevant text distracts the model. Large windows make some retrieval unnecessary. They do not remove the need to choose.

</details>

### [Prompt and context engineering](../modules/02-prompt-and-context-engineering/README.md)

<details>
<summary><b>8.</b> How do you improve a prompt methodically?</summary>

Collect real failures, turn them into eval cases, change one thing, measure, keep or revert. Without a fixed test set you fix today's example and break last week's.

</details>

<details>
<summary><b>9.</b> What does structured output guarantee?</summary>

The shape: valid JSON with the right fields and types, provided that generation finished normally. It does not make the values true, so still validate ranges, ids and cross-field rules.

</details>

<details>
<summary><b>10.</b> What is context engineering?</summary>

Choosing what the model sees at each step: instructions, tools, retrieved text, history, notes. In agents it matters more than wording, since most of the context is produced by the run itself.

</details>

<details>
<summary><b>11.</b> How do you design prompts for caching?</summary>

Caches match exact prefixes. Put tools and fixed instructions first and changing content last. A timestamp in the first line, or tools in varying order, makes every request a miss. Confirm with the cached-token count in the usage data.

</details>

<details>
<summary><b>12.</b> When do examples help, and when do they hurt?</summary>

They help with formats and fine judgement calls that are hard to describe. They hurt when they are too alike, because the model copies accidental features such as length or topic. Cover the edge cases and check on inputs unlike the examples.

</details>

### [Tools and the agent loop](../modules/03-tools-and-agent-loop/README.md)

<details>
<summary><b>13.</b> What is an agent? Sketch the loop.</summary>

A model choosing actions in a loop. Send messages and tool definitions; if the model asks for tools, run them, append the results and repeat; if it finishes, return. Add limits on steps, tokens and time. The model never runs anything: your code does.

</details>

<details>
<summary><b>14.</b> When should you <i>not</i> use an agent?</summary>

When you can write the steps down. A workflow is cheaper, faster, and easier to test and debug. Agents suit tasks whose path depends on what they find, and whose mistakes can be caught or undone.

</details>

<details>
<summary><b>15.</b> What makes a tool good?</summary>

A clear name, a description of when to use it, few parameters, types that rule out bad input, compact results, and errors that say what to do next. Design for the task, not the database: `find_free_slot` beats five calendar endpoints.

</details>

<details>
<summary><b>16.</b> An agent repeats the same failing call. What do you do?</summary>

Read the trace first. Often the error is vague, so the model has nothing to go on: fix the message. Then add detection of repeated identical calls, a step limit, and a useful result when limits are reached.

</details>

<details>
<summary><b>17.</b> The model asks for three tools at once. What must you be careful about?</summary>

Return one result for each call, matched by id, all in the next turn. Run them in parallel only if they are independent and have no conflicting side effects. If one fails, return its error next to the other results.

</details>

<details>
<summary><b>18.</b> Why return errors to the model rather than raise?</summary>

A wrong id or a missing file is information the model can act on. Raise for what it cannot fix, such as invalid credentials or an exhausted budget. Never return stack traces or secrets.

</details>

### [RAG and vector search](../modules/04-rag-and-vector-search/README.md)

<details>
<summary><b>19.</b> Walk me through a RAG system.</summary>

Offline: parse, split, embed, index with metadata. Online: rewrite the query if useful, filter by permissions, search by vector and keyword, rerank, build a prompt with numbered sources, generate with citations, check them. Evaluate retrieval and generation separately.

</details>

<details>
<summary><b>20.</b> How do you choose a chunk size?</summary>

By measuring. Small chunks match precisely and lose context; large ones do the opposite. Start from the document's structure, at a few hundred tokens, put titles in front, and compare recall@k on real questions.

</details>

<details>
<summary><b>21.</b> Why combine keyword and vector search?</summary>

They fail differently. Vectors handle paraphrases and miss exact codes and rare names; keywords do the reverse. Reciprocal rank fusion merges them by rank, which avoids comparing scores on different scales.

</details>

<details>
<summary><b>22.</b> Answers are wrong. How do you find the cause?</summary>

Check whether the right passage was retrieved. If not, it is a retrieval problem: parsing, chunking, the query, filters. If it was, look at the prompt as sent: position, noise, contradictions. Then check the citations. Most reports of a bad model turn out to be something else.

</details>

<details>
<summary><b>23.</b> RAG or fine-tuning?</summary>

RAG for knowledge, especially if it changes, needs citations or has access rules. Fine-tuning for behaviour: style, format, or a narrow task at lower cost. They can be combined. Try prompting before either.

</details>

<details>
<summary><b>24.</b> How do you enforce document permissions?</summary>

Filter inside the search, using the verified identity of the user. Filtering afterwards wastes results, and asking the model to keep secrets is not access control. Deletions and permission changes must reach the index too.

</details>

### [Memory and state](../modules/05-memory-and-state/README.md)

<details>
<summary><b>25.</b> What kinds of memory do agents have?</summary>

The context window is working memory. Beyond it, episodic memory records events, semantic memory holds facts and preferences, and procedural memory holds ways of doing things. They need different storage and different rules for forgetting.

</details>

<details>
<summary><b>26.</b> A long run is filling the context. Options?</summary>

Clear old tool results that can be fetched again, summarize older turns, move notes to files, or give parts to sub-agents. Keep the goal, decisions and open problems. Never separate a tool call from its result.

</details>

<details>
<summary><b>27.</b> What goes wrong with long-term memory?</summary>

Stale facts, contradictions, storing guesses as facts, leaking between users, and poisoning, where an attacker plants something that is recalled later. Record the source and date, scope by user, and let people see and delete what is stored.

</details>

<details>
<summary><b>28.</b> How do you resume an agent after a crash?</summary>

Save state after each step and reload it. The hard part is a crash between an action and saving it: you do not know whether it happened. Give the action an idempotency key so that repeating it is safe.

</details>

### [Workflows and patterns](../modules/06-workflows-and-patterns/README.md)

<details>
<summary><b>29.</b> Name five workflow patterns.</summary>

Chaining, routing, parallelization, orchestrator-workers and evaluator-optimizer. Be ready with an example of each and a reason to avoid it.

</details>

<details>
<summary><b>30.</b> How is orchestrator-workers different from parallelization?</summary>

In parallelization the code fixes the parts in advance. In orchestrator-workers a model decides them for each input. That is more flexible and less predictable, so validate and cap the plan.

</details>

<details>
<summary><b>31.</b> When does evaluator-optimizer pay off?</summary>

When the criteria are clear and feedback really improves the result. The strongest evaluator is code: a compiler or a test. A model that shares the generator's blind spots tends to approve its mistakes.

</details>

<details>
<summary><b>32.</b> Ten steps, each 95% reliable. How reliable is the whole?</summary>

About 60%, since 0.95¹⁰ ≈ 0.60, if failures are independent and nothing recovers. So use fewer steps, check between them, and retry the step rather than the run.

</details>

### [MCP](../modules/07-mcp/README.md)

<details>
<summary><b>33.</b> What problem does MCP solve?</summary>

Without a standard, each application needs its own integration for each service. With MCP, a service is wrapped once as a server and any host can use it. It does not make tools good or safe: that is still your job.

</details>

<details>
<summary><b>34.</b> What are hosts, clients and servers? Tools, resources and prompts?</summary>

The host is the application. It creates a client for each server connection. Servers offer tools (the model decides to call them), resources (the application decides to load them) and prompts (the user picks them).

</details>

<details>
<summary><b>35.</b> When would you not use MCP?</summary>

When one application uses its own function in the same process. MCP adds a boundary, which pays off when tools are shared between applications or teams.

</details>

<details>
<summary><b>36.</b> What are the risks of a third-party MCP server?</summary>

Its tool descriptions and results go into your model's context, so it can inject instructions. It can change after approval, and a local server runs with your rights. Pin versions, review and re-approve changes, limit credentials, and isolate it.

</details>

### [Frameworks](../modules/08-agent-frameworks/README.md)

<details>
<summary><b>37.</b> Would you use a framework?</summary>

If its features match a need I have, such as durable state, approvals, tracing or many integrations. For a simple loop, plain code is less to learn and debug. Either way I keep business logic, tools and evals independent, so that switching is possible.

</details>

<details>
<summary><b>38.</b> Compare LangGraph and the OpenAI Agents SDK.</summary>

LangGraph has you draw a graph with explicit state, which suits long, resumable processes with set control points. The Agents SDK gives you a ready loop with handoffs and guardrails, which suits conversational agents and takes less code. Both change quickly, so check current docs.

</details>

<details>
<summary><b>39.</b> How would you evaluate a framework?</summary>

Build the same small task in each. Look at how to see the exact prompt, handle errors, pause for approval, test without a network, and get out again. Check dependencies and how often it breaks compatibility.

</details>

### [Multi-agent systems](../modules/09-multi-agent-systems/README.md)

<details>
<summary><b>40.</b> When do several agents beat one?</summary>

When work splits into independent parts that each need a lot of reading, when parts need different permissions, or when a fresh reviewer helps. Not when steps depend closely on each other. Compare against one agent with the same token budget.

</details>

<details>
<summary><b>41.</b> Supervisor or handoff?</summary>

With a supervisor, one agent keeps control and combines results, which suits tasks with several parts. With a handoff, control moves to a specialist who talks to the user directly, which suits support. Handoffs risk ping-pong and lost context.

</details>

<details>
<summary><b>42.</b> What are common multi-agent failures?</summary>

Vague assignments, duplicated work, conflicting assumptions, errors passed on as facts, endless conversations, and cost. Give each agent a goal, limits, an output format and the context it needs, and set a budget for the whole run.

</details>

<details>
<summary><b>43.</b> Is agent debate worthwhile?</summary>

Sometimes. Agents built on the same model share blind spots and tend to agree. Compare it with asking one model several times and voting, at the same cost.

</details>

### [Evals and observability](../modules/10-evals-and-observability/README.md)

<details>
<summary><b>44.</b> How do you evaluate an agent?</summary>

Check the final state first: was the right refund created? Then the trajectory: forbidden actions, wasted steps, cost. Run each case several times, because one pass shows it is possible, not reliable. Grade with code where you can and a calibrated judge where you cannot.

</details>

<details>
<summary><b>45.</b> How do you know an LLM judge is any good?</summary>

Compare it with human labels on a sample it was not tuned on. Report agreement for passes and failures separately, or a kappa score, since raw agreement misleads when most cases pass. Watch for bias towards long answers, the first option, and its own style.

</details>

<details>
<summary><b>46.</b> Your score went from 80% to 84% on 50 cases. Ship it?</summary>

That is two cases. The 95% interval at n = 50 is about ±11 points. Look at which cases changed, compare pairs, add cases or repeat runs. Ship if nothing important got worse and there is another reason to.

</details>

<details>
<summary><b>47.</b> Where do eval cases come from?</summary>

Real traffic and real failures first, then expert-written edge cases, then synthetic ones that a person checks. Include cases that should be refused. Keep a set you never tune on.

</details>

<details>
<summary><b>48.</b> What do you record in a trace?</summary>

Each model and tool call with timing, tokens, cost, stop reason, errors, and prompt and model versions, linked by one id. Redact personal data, limit access and set a retention period. The test is whether it answers "why did it do that?"

</details>

### [Safety and security](../modules/11-safety-and-security/README.md)

<details>
<summary><b>49.</b> How do you prevent prompt injection?</summary>

You cannot fully prevent it, so design for it to succeed. Limit what the model can do: least privilege, identity taken from the session, approval for risky actions, no route for sending data out. Filters and prompt wording lower the rate and guarantee nothing.

</details>

<details>
<summary><b>50.</b> What is the dangerous combination of capabilities?</summary>

Access to private data, exposure to untrusted content, and a way to send data out. With all three, one malicious document can steal data. Remove one, for example by blocking arbitrary URLs.

</details>

<details>
<summary><b>51.</b> Where do you put a person in the loop?</summary>

Before actions that are costly or cannot be undone. Show exactly what will happen, not the model's summary, and run exactly what was approved. Ask too often and people click yes without reading.

</details>

<details>
<summary><b>52.</b> How would you run code that a model wrote?</summary>

In a container or virtual machine with no network, no credentials, limited CPU, memory and time, and a temporary file system. A subprocess with a timeout stops accidents, not attacks.

</details>

<details>
<summary><b>53.</b> Your output filter is a list of forbidden words. Comments?</summary>

It blocks innocent text and misses paraphrases. Decide what harm you are preventing, enforce it in code where possible, use a classifier for the rest, and measure both missed cases and false alarms.

</details>

### [Production](../modules/12-production/README.md)

<details>
<summary><b>54.</b> The bill doubled. What do you do?</summary>

Break it down by feature, model and token type before changing anything. Common causes are a broken cache, longer histories, retries and loops. Then the usual order: fix caching, trim input, shorten output, batch what can wait, and route easy work to a cheaper model if evals hold.

</details>

<details>
<summary><b>55.</b> How do you make it feel faster?</summary>

Stream, and show progress during tool calls. Then cut real time: shorter output, parallel tools, caching, fewer steps, a smaller model. Report p95 as well as the median, and time to first token separately from total time.

</details>

<details>
<summary><b>56.</b> How do you handle provider errors?</summary>

Retry rate limits, server errors and timeouts with backoff and jitter, respecting `retry-after`. Do not retry bad requests. Set an overall deadline, open a circuit breaker when failures continue, and fall back to another model that you have actually evaluated.

</details>

<details>
<summary><b>57.</b> Why are idempotency keys important for agents?</summary>

Retries happen at every layer: network, queue, framework and the model itself. A key stored with a unique constraint ensures that a payment or an email happens once. Build it from the request, not from the attempt.

</details>

<details>
<summary><b>58.</b> How do you release a prompt change?</summary>

Like code: version, review, run evals in CI, then shadow or canary traffic while watching quality and cost, with quick rollback. Pin model versions, because a provider's update changes behaviour too.

</details>

<details>
<summary><b>59.</b> When do you need a queue?</summary>

When work outlasts a request, arrives in bursts, or must survive a restart. Return a job id, let workers lease jobs, assume that a job may run twice, and move jobs that keep failing to a dead-letter queue.

</details>

### [Open models and multimodal](../modules/13-open-models-and-multimodal/README.md)

<details>
<summary><b>60.</b> Will a 70B model fit on a 24 GB GPU?</summary>

No. At 4 bits the weights alone take about 35 GB. Options are a smaller model, several GPUs, or moving layers to main memory, which is slow. Always add the KV cache to the estimate.

</details>

<details>
<summary><b>61.</b> Explain LoRA. What does QLoRA add?</summary>

LoRA freezes the weights W and trains a low-rank update, W + (α/r)·BA, so far fewer parameters are trained. B starts at zero, so training begins from the original model. QLoRA keeps the frozen weights in 4 bits so that larger models fit on one GPU.

</details>

<details>
<summary><b>62.</b> When is self-hosting cheaper?</summary>

With steady, high use of the hardware. A GPU costs the same when idle. Count engineers, redundancy and upgrades too. Privacy, control or low latency can justify it when cost does not.

</details>

<details>
<summary><b>63.</b> How would you prepare fine-tuning data?</summary>

Start with the eval. Collect a few hundred consistent, correct examples in the exact production format, remove duplicates and personal data, and split by source so that near-copies do not land in the test set. Compare with a well-prompted base model.

</details>

### [AI architecture](../modules/14-ai-architecture/README.md)

<details>
<summary><b>64.</b> A stakeholder wants "an AI agent for HR". First steps?</summary>

Ask what decision or task should improve, how it is done today, how often, and what a mistake costs. Look at real examples. Often a search tool or a form solves it. If not, define the success measure and a small pilot before discussing models.

</details>

<details>
<summary><b>65.</b> Build or buy?</summary>

Buy what is common to everyone; build what sets you apart or touches your core data. Compare the total cost over a few years, including people, and check data terms, how to leave, and whether you can evaluate the product yourself.

</details>

<details>
<summary><b>66.</b> How do you estimate monthly cost?</summary>

Requests × steps per request × tokens per step × price, split into cached input, fresh input and output. Add retries, evals and growth, then vary the uncertain inputs. State the assumptions: they matter more than the total.

</details>

<details>
<summary><b>67.</b> What belongs in an architecture decision record?</summary>

The context, the decision, the options you rejected and why, the consequences, and what would make you reconsider. Keep it to a page or so. Its reader is someone who wants to undo the decision in a year.

</details>

<details>
<summary><b>68.</b> How do you avoid depending on one model provider?</summary>

Keep a thin interface, your own prompts and tools, and above all an eval suite that can qualify a replacement in a day. Do not limit yourself to the features that all providers share: use what helps, and know what it would cost to leave.

</details>

## System design

You usually have 45 minutes. A plan that works:

| Minutes | Do |
|---|---|
| 0 to 8 | Ask about users, volume, data, latency, and what a mistake costs. Agree how success is measured. |
| 8 to 12 | Estimate requests per second, tokens and monthly cost. |
| 12 to 25 | Draw the simplest design that could work and follow one request through it. |
| 25 to 38 | Go deep on the riskiest part. Offer a choice of two. |
| 38 to 45 | Evals, failures, security, rollout, and what you left out. |

What interviewers note: whether you asked before drawing, whether you chose a workflow when a workflow
is enough, whether you brought up evaluation without being asked, and whether you can say "I would
measure that".

### Prompts to practise

**1. Support assistant for an online shop** with 50,000 conversations a day, able to issue refunds.

<details>
<summary>What a strong answer covers</summary>

- Volume: 50,000 a day averages 0.6 conversations a second. Assume a peak several times higher. At, say,
  six model calls each, that is about 3.5 calls a second on average.
- Routing first: many questions are "where is my order?", which needs a lookup and no agent.
- Refund rules and limits in code, identity from the session, approval above a limit, idempotency keys.
- Measures: resolved without a person *and* not reopened, wrong refunds, time to hand over.
- Rollout: suggest replies to human staff first, then automate one category at a time.

[Capstone 2](../capstones/02-support-platform/README.md) builds this.

</details>

**2. Question answering over 10 million internal documents** with access permissions.

<details>
<summary>What a strong answer covers</summary>

- Size: at ten chunks each, 100 million vectors. With 1,024 dimensions of 4 bytes, that is about 410 GB
  before index overhead, so discuss sharding, smaller vectors and quantization.
- Permissions applied inside the search, kept in step with the source system, including removals.
- Ingestion is most of the work: formats, tables, scans, duplicates, updates and deletions.
- Hybrid search, reranking, citations, and a way to say "not found".
- Evals for retrieval and for answers, with questions from each department.

</details>

**3. Assistant that reviews pull requests** for 500 engineers.

<details>
<summary>What a strong answer covers</summary>

- False alarms are the main risk. Engineers ignore a noisy tool within a week, so measure how many
  comments lead to a change, and prefer few, confident ones.
- Context: the diff alone is not enough. Fetch definitions and callers.
- Do not duplicate linters and tests. Run in the background from a queue.
- Code from outside contributors is untrusted input: a read-only token and no secrets.

</details>

**4. Extracting data from 2 million scanned invoices a month.**

<details>
<summary>What a strong answer covers</summary>

- This is a workflow, not an agent. Batch prices apply, as nobody is waiting.
- Schema output, then checks in code: do the lines add up to the total, is the supplier known?
- Failed checks go to people, whose corrections become eval cases.
- Track accuracy per field. An error in the amount matters more than one in the address.
- Compare with a specialised document service. Try a small model first.

</details>

**5. A shared LLM platform for 40 teams.**

<details>
<summary>What a strong answer covers</summary>

- A gateway with authentication, budgets per team, logging, rate limits, fallback and a list of models.
- Offer shared eval and tracing tools, not a mandatory framework.
- Data classes: which data may go to which provider, enforced at the gateway.
- The gateway can take everyone down: keep it simple, redundant and easy to bypass in an emergency.
- Success is measured by teams choosing to use it.

</details>

**6. A voice agent that books medical appointments.**

<details>
<summary>What a strong answer covers</summary>

- Latency shapes everything. A pause of over about a second feels wrong, so stream speech recognition,
  the model and speech output, and handle interruptions.
- Repeat back names, dates and times before booking. Offer a person at any moment.
- Recognise emergencies with a rule that stops the booking flow.
- Health data: consent, retention, location and contracts, with legal advice early on.
- Test with accents, noise and background voices, not only clean text.

</details>

## Coding exercises

Common in interviews. Practise each until you can write it in 30 minutes without notes.

1. An agent loop with two tools, a step limit and error handling.
2. A decorator that turns a typed function into a tool schema.
3. Cosine similarity search over a matrix, returning the top k.
4. A retry function with exponential backoff, jitter and an overall deadline.
5. Splitting text into overlapping chunks without cutting words.
6. Trimming a conversation to a token budget, keeping tool calls together with their results.
7. Reciprocal rank fusion of several ranked lists.
8. A token bucket rate limiter.
9. A small eval runner: cases, a grader, a pass rate and a confidence interval.
10. Finding the bug in a loop that drops all but the first of several tool calls.

Say what you are doing as you write, start with the simplest version that works, and test it with a
scripted model. Suggesting a fake model for the tests makes a good impression by itself.

## Take-home projects

- **Read the brief twice and note the rubric.** Do what was asked before anything extra.
- **Keep to the time limit**, and say what you would do next. Spending twenty hours on a four-hour
  task looks like poor judgement of scope.
- **Start with the eval set.** Ten well-chosen cases and a results table set you apart from most
  submissions, which show one screenshot of a good answer.
- **Make it run in one command**, without your API key. Include tests against a scripted model.
- **Write a one-page README**: what it does, one diagram, the main decisions and what you rejected,
  results, known failures, cost per request.
- **Show a failure** and what you learned from it.
- **Follow their rules about AI assistance**, and be ready to explain every line.
- **Before you send it:** clone it into a new folder, follow your own instructions, and search the
  history for keys.

## Your own stories

Prepare five, each about two minutes long: situation, what you did, result, what you would change.

1. An AI feature that failed, and how you found out why
2. A time you chose the simpler design
3. A disagreement about quality that data settled
4. Something you made cheaper or faster, with numbers
5. A risk you raised that others had missed

If you lack work examples, use the capstones and say so. "In my coding agent, the visible tests passed
and the hidden ones failed" is a better story than a vague claim about production.

Never invent numbers or experience. Follow-up questions find it quickly.

## Questions to ask them

- How do you know when a change to your AI system made it better?
- What happened the last time it failed in front of a customer?
- Who decides what the system may do without a person?
- What share of the work is modelling, data, product and operations?
- Which part would you build differently today?

If nobody can answer the first, you have found either your first project or a reason to be careful.
