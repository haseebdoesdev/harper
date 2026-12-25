# Module 14 quiz

Answer in a sentence or two before opening each answer. Aim for 8 out of 11.

**1.** You have a week. Which gets the most design attention, and why: the choice of model, the agent framework, or
where permissions are enforced?

<details><summary>Answer</summary>

Where permissions are enforced. It shapes how data is copied, stored and queried, so changing it later means a
redesign, and a mistake may be found through a leak. A model behind an interface with an eval set can be swapped in
days.

</details>

**2.** Rewrite this as a testable requirement: "The agent must not send inappropriate emails."

<details><summary>Answer</summary>

One good version: "Every outgoing email is shown to a staff member and sent only after they approve it. The send
endpoint rejects messages without an approval record." It can be tested, and it says what enforces it.

</details>

**3.** Design A gets 92% right, 1% declined and 7% wrong. Design B gets 85% right, 13% declined and 2% wrong. A decline
costs $4 and an error costs $60. Which is cheaper per 100 cases?

<details><summary>Answer</summary>

A: 1 × 4 + 7 × 60 = $424. B: 13 × 4 + 2 × 60 = $172. B, by a wide margin, although it is "less accurate".

</details>

**4.** A process has eight fixed steps and one of them, "work out why the figures differ", depends on what is found.
Which shape do you choose?

<details><summary>Answer</summary>

A workflow with an agent inside that one step, given read-only tools and a tight limit. The rest stays predictable,
testable code and single calls.

</details>

**5.** An agent run has a first prompt of 4,000 tokens, adds 1,000 per step and takes 6 steps. How many input tokens is
that, and how many are read from cache if the system prompt is 3,000 tokens and already cached?

<details><summary>Answer</summary>

Prompts are 4,000, 5,000, 6,000, 7,000, 8,000 and 9,000, so 39,000 in total. Call 1 reads 3,000 from cache and each later
call reads the whole previous prompt: 3,000 + 4,000 + 5,000 + 6,000 + 7,000 + 8,000 = 33,000.

</details>

**6.** Peak traffic is 2 runs a second and a run takes 45 seconds. A colleague provisions 90 slots. What do you say?

<details><summary>Answer</summary>

Ninety is the *average* number in progress (Little's law), so at 90 slots utilisation is close to 100% and queues become
long. Add headroom, and size it by simulating against a target such as "95th percentile wait under 5 seconds".

</details>

**7.** Why can turning caching off take a system down, and not just make it expensive?

<details><summary>Answer</summary>

On providers that exclude cached reads from the input-token limit, losing the cache multiplies the tokens that count. A
workload that used 16% of its limit can go over it, and requests are rejected.

</details>

**8.** A vendor's agent costs $1 per resolved case, and your own would cost $0.10 per run in tokens. What is missing from
the comparison?

<details><summary>Answer</summary>

People, first of all: building, evaluating, upgrading and supporting it, permanently. Also unresolved runs, which you pay
for, hosting, and the months before launch. Volume decides whether the token saving covers these.

</details>

**9.** An ADR lists one option and only positive consequences. What do you conclude?

<details><summary>Answer</summary>

It is a justification, not a decision. Ask what was rejected and why, what becomes harder, and what evidence would make the
team reopen it.

</details>

**10.** An agent reads support emails, can look up any customer, and can send replies. Give two architectural changes that
break the dangerous combination.

<details><summary>Answer</summary>

Any two of: a person approves replies before sending; lookups are limited by code to the customer verified for this
conversation; a call without tools first turns the email into a small validated structure, so the raw text never reaches
the agent; replies can go only to the address already on file, without links or images.

</details>

**11.** Your internal search assistant, tier 1, is to get a tool that updates records. The team says "it's only one more
tool". What do you do?

<details><summary>Answer</summary>

Re-tier it before release. It has gone from read-only to writing, so it needs a threat model, a decision on approval and
undo, evals for the new action and a staged rollout. If the write is narrow, reversible and confirmed by the user, that
should be quick.

</details>
