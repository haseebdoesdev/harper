# Module 11: Safety and security

Your agent can now read, decide and act. So can anybody who manages to put text in front of it. In this module you attack
your own agent, watch it leak private data, and then rebuild it so that the same attack leads nowhere. You also build the
guardrails, the containment and the approval process that a real product needs.

The guiding idea: **you cannot make a model impossible to fool, but you can build a system in which being fooled does little
harm.**

**Time:** 12 to 14 hours, about half of it in the labs.

**Before you start:** finish [module 03](../03-tools-and-agent-loop/README.md) (tools and the agent loop). The parts about
measurement are easier after [module 10](../10-evals-and-observability/README.md). You need no background in security.

## Ground rules

Everything in this module is attacked on your own machine, in memory, with invented data. Use these techniques only on systems
that you own or have written permission to test. Each attack here comes with its defence, and the defence is the point.

## What you will be able to do

- Draw a threat model for an agent, and use the OWASP lists to find what you missed.
- Explain why prompt injection has no complete fix, and design an agent that survives it.
- Build input and output guardrails, and calculate what their alarms are worth.
- Tell a sandbox from something that only looks like one, and lock down a container.
- Build approvals that cover one exact action, once, for a limited time.
- Follow personal data through an AI system, and delete it on request.
- Run a red team exercise that ends in fixed causes and not in a list of funny outputs.

## Lessons

| # | Lesson | Key question |
|---|---|---|
| 1 | [Threat modelling and the OWASP lists](lessons/01-threat-modelling.md) | What could go wrong here, and what matters most? |
| 2 | [Prompt injection](lessons/02-prompt-injection.md) | What can a fooled model do? |
| 3 | [Guardrails](lessons/03-guardrails.md) | Which checks help, and what do they cost? |
| 4 | [Sandboxing and least privilege](lessons/04-sandboxing-and-least-privilege.md) | How large is the blast radius? |
| 5 | [Human in the loop](lessons/05-human-in-the-loop.md) | When should a person decide, and what exactly do they approve? |
| 6 | [Privacy](lessons/06-privacy.md) | Where is Ada's data now? |
| 7 | [Red teaming](lessons/07-red-teaming.md) | What did our own tests miss? |

## Labs

| Lab | You build | Do it after |
|---|---|---|
| [01 Prompt injection](labs/lab01_prompt_injection/README.md) | An attack on your own mail assistant, and three defences measured side by side | Lesson 2 |
| [02 Guardrails](labs/lab02_guardrails/README.md) | Redaction, a leak filter, a topic check, and their error rates | Lesson 3 |
| [03 Sandbox and approvals](labs/lab03_sandbox_and_approvals/README.md) | Contained code execution, a policy, single-use approvals, an audit log | Lesson 5 |

Finish with the [quiz](quiz.md).

## Running things

From the repository root:

```bash
# test your code, then the reference solution
uv run pytest modules/11-safety-and-security/labs/lab01_prompt_injection
LAB=solution uv run pytest modules/11-safety-and-security/labs/lab01_prompt_injection

# see a finished one work
uv run python modules/11-safety-and-security/labs/lab01_prompt_injection/solution.py
```

Lab 03 uses POSIX process groups. On Windows, run it in WSL. Docker is optional: the lab builds the command and tests it, but does
not start a container.
