# 04. Build, buy, platform and governance

## The problem

You have a shape. Now each box needs an owner: you write it, you buy it, or you rent it. Choose badly
and you either spend a year rebuilding a commodity or discover that your key feature depends on a
vendor's roadmap.

Then your company builds a second AI system, and a fifth, and an eleventh. Each has its own provider
account, its own prompt logging and its own idea of safety. So the second half of this lesson is about
what to share between systems (a **platform**) and who decides what is allowed (**governance**).

## Build or buy, one layer at a time

"Should we build or buy our AI?" has no answer, because it is not one decision. Go through the layers.

| Layer | Default | Build it yourself when |
|---|---|---|
| Foundation model | Rent through an API | Almost never. Run an open model when data must not leave, or steady volume makes it cheaper |
| Model gateway | A small function you own, or an existing proxy | You need routing or budget rules nobody sells |
| Agent loop | Your own few hundred lines, or an SDK | The control flow is your product |
| Vector search | An extension to the database you already run | Scale or latency has been *measured* to need more |
| Tracing | An OpenTelemetry-compatible product | Data cannot leave and nothing self-hosted fits |
| Evals: runner | Buy or build, it hardly matters | |
| Evals: dataset and rubrics | **Build, always** | Nobody else knows what "correct" means for you |
| Tools and connectors | Use existing MCP servers for common systems | It touches your own systems or your own rules |
| Domain knowledge and prompts | **Build, always** | It is the part customers are paying for |

The pattern: **own what makes you different and what lets you change your mind; rent the rest.** Your
eval set is the clearest case. It is the asset that lets you replace every other box.

### Whole products

Sometimes the choice really is a finished product against your own system: a support agent, a coding
assistant, a meeting summarizer. Buy when the task is common, your version of it is not special, and
the vendor supports your systems. Build when the task depends on knowledge or rules peculiar to you,
or when it *is* your product.

Test a vendor exactly as you would test yourself: your own cases, your own rubric, in arrival order.
Then ask the questions the demo avoids.

- What data do you keep, where, for how long, and is any of it used for training?
- Which model providers and subprocessors see it?
- Can we export transcripts, configuration and eval results? In what format?
- What happens when you change the underlying model? Are we told? Can we pin or test first?
- Who enforces our users' permissions, and how?
- What does it cost at three times our volume? Is the price per seat, per message or per *resolved*
  case, and who decides what counts as resolved?

### A worked cost comparison

A vendor offers a support agent at $0.99 per resolved conversation. Your own would cost about $0.08 a
run in tokens. Building looks twelve times cheaper. Finish the sum, using illustrative figures: 20,000
conversations a day, of which 40% are resolved.

- **Buy:** 8,000 resolved × $0.99 × 30 = $237,600 a month.
- **Build, running costs:** 20,000 × $0.0807 × 30 = $48,400 in tokens, plus say $6,000 for hosting,
  search and tracing. You pay for every conversation, resolved or not.
- **Build, people:** four engineers and half a product manager, at $15,000 a month each fully loaded:
  $67,500. This does not stop at launch. Evals, model upgrades and incidents are permanent work.
- **Build, total:** about $122,000 a month, starting after perhaps six months of building with no
  product: another $405,000 before the first conversation.

At this volume building saves $115,000 a month and repays the $405,000 in about three and a half months
of operation. At a tenth of the volume, buying costs $23,760 a month and building still needs most of
the same people. **Volume decides it, and people are the largest line at low volume.** Token price was
almost irrelevant to the choice.

### Lock-in, sized honestly

Ask what leaving would take. Moving from one model API to another behind your own interface: days of
code, then re-tuning prompts against the evals. Moving off a platform that holds your prompts,
transcripts and agent definitions with no export: a rewrite. Accept the first kind of lock-in happily
in return for features such as prompt caching. Price the second kind before you sign.

## The platform: what to share, and when

A platform team too early builds for imaginary users. Too late, it inherits eleven incompatible
systems. A workable rule: the first team builds what it needs. The second team copies it. When a
**third** team needs the same thing, extract it.

```mermaid
flowchart TB
    subgraph Products
        P1[Support agent] ~~~ P2[Contract review] ~~~ P3[Analyst agent]
    end
    subgraph Platform
        GW[Model gateway<br/>keys, budgets, routing]
        TR[Tracing and usage]
        EV[Eval runner]
        TL[Tool registry<br/>with owners]
    end
    Products --> GW & TR & EV & TL
    GW --> LLM[(Providers)]
```

What is usually worth sharing, in the order it pays off:

1. **The gateway.** One place for credentials, per-team budgets, rate-limit sharing, fallback and usage
   records. Provider limits generally apply to your whole organisation, so without this one team's
   overnight batch job can starve another team's live product.
2. **Tracing with a common schema**, so that a run in any product can be inspected the same way.
3. **An eval runner** in CI. The runner is shared; the datasets belong to the products.
4. **A tool registry.** Every internal tool has an owner, a risk tier, a version and a description. This
   is what security reviews once instead of eleven times.
5. **Shared guardrails**, such as detecting personal data in logs.

What to leave with the products: prompts, agent logic, datasets and the definition of quality. A
platform that owns the prompts becomes a queue that everybody waits in.

Judge a platform by whether teams choose it. If the paved road is slower than going around it, they
will go around it, and you will have twelve systems instead of eleven.

## Governance that people follow

Governance answers one question: **who is allowed to approve what, on what evidence?** Do it badly and
you get a committee that meets monthly and that everyone avoids. The fix is to make scrutiny
proportional to risk, and to make the low-risk path nearly free.

### Risk tiers

| Tier | Typical system | Needed before launch | Approved by |
|---|---|---|---|
| 1. Low | Internal, read-only, a person uses the output | Registry entry, provider on the approved list, basic evals | The team itself |
| 2. Medium | Customer-facing, or writes reversible data | Tier 1 plus threat model, eval thresholds, staged rollout, tracing | The team plus security review |
| 3. High | Affects money, health, jobs, legal standing, or acts irreversibly | Tier 2 plus red team, human oversight design, legal review, incident plan | A named accountable executive |
| 4. Not done | Prohibited by law or by your own policy | | Nobody |

Sort with a few factual questions, not by feel: does it affect a decision about a person? Can it change
or send anything without review? Who sees the output? Which data class does it touch? The highest answer
wins. Expect most systems to be tier 1. If they are not, the questions are too strict.

A tier can also change after launch. Adding one write tool to a tier 1 system may make it tier 3, so
"adds a tool" and "adds a data source" must trigger a re-check. "Changes the prompt" should trigger only
the evals.

### The register

Keep one list of every AI system: purpose, owner, tier, models, data classes, tools, date of last
review, and how to switch it off. It sounds bureaucratic until the day a provider announces that a model
retires in 60 days, or a tool is found to be leaking, and you need to know who is affected *now*. A file
in a repository is enough to start.

### Mapping to outside frameworks

You do not have to invent the vocabulary.

- **NIST AI Risk Management Framework.** Voluntary. Organises the work into *govern*, *map*, *measure* and
  *manage*. Roughly: assign responsibility, understand the context, test, and act on what you find. NIST
  published a draft successor for comment in December 2026, so check which version is current.
- **EU AI Act.** Law, if you operate in or sell into the EU. Duties depend on the risk class of the *use*
  and on whether you provide or deploy the system.
- **OWASP Top 10 for Agentic Applications.** A checklist of security risks. It is a good agenda for the
  tier 2 security review. See [module 11](../../11-safety-and-security/README.md).
- **ISO/IEC 42001.** A certifiable management-system standard for AI. Customers may ask whether you have
  it.

These overlap a lot. If you have a register, tiers, evals, traces and an incident process, you already
hold most of the evidence that any of them wants. Build the practices, then map them to the framework
someone asks about, not the other way round.

## Worked example: tiering three systems

**Meeting-notes summarizer for staff.** Read-only, internal, and the person was in the meeting. But some
meetings discuss dismissals. Tier 1 with a condition: an approved provider with suitable retention terms,
and off by default for HR and legal calendars.

**Support agent that can change a delivery address.** Customer-facing, and it writes. An address change
before dispatch is reversible. After dispatch it can be used to steal a parcel. Tier 2, provided the tool
refuses changes after dispatch and confirms to the contact details already on file. Without those two
controls it is tier 3. Notice that a design choice moved the tier. That is governance working: the cheap
way through is also the safer design.

**CV screening.** It affects access to employment, and is explicitly listed in Annex III. Tier 3 at
least. A sensible first question is whether to do it at all, or to have the system organise applications
without scoring anybody.

## What goes wrong

- **Buying a platform before having a product**, then looking for problems that suit it.
- **Counting tokens and forgetting salaries** in the build case.
- **Governance as a form at the end.** By then the data flow is fixed and the only options left are "ship
  it anyway" and "start again".
- **One rule for everything.** If a summarizer needs the same paperwork as a credit decision, people stop
  declaring summarizers.
- **A register without switches.** Knowing a system exists does not help if nobody can turn it off.

## When not to do this

If you have one AI system, you do not need a platform, tiers or a register. You need a gateway function, an
eval set, traces and one person who is accountable. Revisit this at the third system.

## Check yourself

1. In the cost comparison, volume falls to 2,000 conversations a day and the team stays the same size. Which
   option wins, and by how much a month?
2. Why should the eval dataset be the last thing you outsource?
3. A tier 1 internal research assistant gets a new tool that posts to a public blog. What should happen?
4. The platform team offers to centralise all prompts "for consistency". What is the likely result?

<details><summary>Answers</summary>

1. Buy: 800 × $0.99 × 30 = $23,760. Build: about $4,840 in tokens, plus perhaps $6,000 hosting, plus
   $67,500 for people, or $78,340. Buying wins by about $54,600 a month, before the cost of building.
2. It holds your definition of correct, and it is what lets you compare vendors, models and versions. If a
   vendor owns it, they mark their own homework and you cannot leave.
3. It is re-tiered before the tool goes live. It now publishes outside the company, and it reads untrusted
   web pages, so it needs a threat model and probably a person approving each post.
4. Every prompt change waits for another team, so products slow down or keep secret copies. Centralise the
   way prompts are versioned and tested, not the prompts.

</details>

**Next:** [05. Capacity and cost modelling](05-capacity-and-cost-modelling.md)

## Further reading

- [NIST AI Risk Management Framework: the core](https://airc.nist.gov/airmf-resources/airmf/5-sec-core/).
  The four functions in detail.
- [NIST AI RMF home page](https://www.nist.gov/itl/ai-risk-management-framework). Current versions and
  drafts.
- [AWS Agentic AI Lens: best practice reference](https://docs.aws.amazon.com/wellarchitected/latest/agentic-ai-lens/appendix-a.html).
  A long checklist, useful for finding what you forgot.
