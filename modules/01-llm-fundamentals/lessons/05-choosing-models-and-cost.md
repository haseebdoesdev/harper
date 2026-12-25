# 5. Choosing models and controlling cost

## The problem

There are hundreds of models, the list changes every month, and each announcement includes a chart in which the new one wins. Prices differ by a factor of 80 within a single provider. Choose too small and quality suffers. Choose too large and the finance department calls.

You need a method that still works next year, when every name in this lesson is out of date.

## The market in one table

Providers sell in tiers. Here is a sample from the official price lists, in dollars per million tokens, checked in December 2026:

| Tier | Example | Input | Cached input | Output | Typical use |
|---|---|---|---|---|---|
| Frontier | Claude Fable 5.2 | 8.00 | 0.20 | 40.00 | the hardest reasoning, long autonomous work |
| | GPT-6.3 Astra | 8.00 | 0.40 | 40.00 | |
| Strong | Claude Opus 5.6 | 4.00 | 0.20 | 20.00 | agents, coding, complex analysis |
| Middle | Claude Sonnet 5.6 | 2.00 | 0.10 | 10.00 | general work, good speed |
| | GPT-6.2 Sol | 2.00 | 0.10 | 10.00 | |
| Small | GPT-5.4 mini | 0.75 | 0.075 | 4.50 | simple tasks at volume |
| Smallest | Claude Haiku 5.5 | 0.10 | 0.01 | 0.50 | classification, extraction, routing |
| | GPT-6 Luna | 0.10 | 0.01 | 0.50 | |

Which row a model belongs in is our reading and not an official category. Some prices rise for long prompts: Haiku 5.5 costs five times as much above 100,000 tokens, and the OpenAI models here have a higher rate above 272,000.
**Look the numbers up again before you use them.** What will last is the pattern: each tier costs several times the one below, and output costs several times as much as input.

**Open-weight models** are the other option: you download the parameters and run them yourself, or pay a host. They win on privacy, control and customization. They are not automatically cheaper, because a GPU costs money while idle.
[Module 13](../../13-open-models-and-multimodal/README.md) does that sum.

## What to compare

- **Quality on your task.** Not in general.
- **Cost per completed task.** See below.
- **Latency:** time to first token, and tokens per second.
- **Context window and maximum output.**
- **Features:** tools, structured output, images, reasoning control.
- **Data policy:** where data is processed, how long it is kept, and whether it is used for training. In regulated fields, this alone may decide the matter.
- **Lifetime.** Hosted models are retired, usually with a published date. Put it in the calendar.

### What public benchmarks can tell you

Benchmarks and leaderboards are useful for making a shortlist. They are bad at making the final choice, for four reasons. The test questions may have been in the training data. Providers choose which results to publish, and with which settings. A one-point difference is often within the noise. And above all, none
of them contains *your* emails.

## A method for choosing

1. **Write down what "good enough" means.** For instance: at least 95% correct, under 2 seconds, under half a cent each.
2. **Collect 50 to 200 real examples** with known correct answers.
3. **Start with a strong model.** This tells you whether the task is possible at all. If the best model fails, the problem is the prompt, the data or the task, and trying cheaper models is a waste of time.
4. **Then go down.** Try smaller models and lower reasoning effort until quality falls below the line. Take the cheapest option above it.
5. **Keep the examples.** When a new model appears, rerun them. The decision takes an hour.

Say the result is this:

| Model | Correct | Cost per 1,000 | Median latency |
|---|---|---|---|
| large | 97% | $8.40 | 3.1 s |
| middle | 96% | $4.10 | 1.7 s |
| small | 89% | $0.21 | 0.6 s |

(Invented numbers, for illustration.) With the criteria above, the middle one wins. Large is better by one point, but on 100 examples that is a single email and may be chance. [Module 10](../../10-evals-and-observability/README.md) shows how to calculate that.

But look again at the small model. If it is right 89% of the time, and *you can tell when it is unsure*, you could send only the doubtful cases to the larger one. That is a **cascade**. Whether it pays depends on the numbers, so compute them.

### Cost per task, not cost per token

The cheapest token is not always the cheapest result. Suppose an agent task can be done two ways:

- A strong model at $4 and $20 solves it in 4 steps, using 20,000 input and 2,000 output tokens. That is $0.08 + $0.04 = **$0.12**, and it succeeds 95% of the time.
- A model at half the price takes 11 steps and loses its way now and then: 90,000 input and 7,000 output tokens. That is $0.18 + $0.07 = **$0.25**, and it succeeds 80% of the time.

Per *successful* task that is $0.126 against $0.31. The model with the lower price is about two and a half times as expensive. This happens regularly with agents, and hardly ever with single, simple calls.

Before building anything complicated with several models, try the simple alternative as well: one strong model with less reasoning effort.

## Estimating a bill

Do this before writing code. You need four numbers: requests per month, input tokens, output tokens and price.

```python
from aiprep import Usage
from aiprep.cost import cost_usd

per_request = cost_usd("claude-sonnet-5-6", Usage(input_tokens=3_000, output_tokens=500))
print(f"per request: ${per_request:.4f}")
print(f"per month at 50,000 a day: ${per_request * 50_000 * 30:,.0f}")
```

```text
per request: $0.0110
per month at 50,000 a day: $16,500
```

If the result is alarming, you have learned it at the right time.

The estimate is easy to get wrong in the same direction, too low:

- **Reasoning tokens** count as output. A 100-token answer may be preceded by 1,000 hidden ones.
- **Conversations resend their history.** Ten turns cost much more than ten single questions.
- **Tool definitions** are sent with every request.
- **Retries, evals and developers** use tokens too.

So measure `usage` on 20 realistic requests and calculate from that.

### Conversations, with and without caching

This compares a chat with a 3,000-token system prompt, 200 tokens per user message and 400 per reply. It ignores the extra that providers charge for writing to the cache:

```python
from aiprep import Usage
from aiprep.cost import cost_usd

system, turn, reply = 3_000, 200, 400


def conversation(turns, cached):
    total, history = 0.0, system
    for t in range(turns):
        prompt = history + turn
        hit = history if cached and t > 0 else 0
        total += cost_usd("claude-opus-5-6", Usage(prompt, reply, hit))
        history = prompt + reply
    return total


for turns in (1, 10, 50):
    print(
        f"{turns:>3} turns: ${conversation(turns, False):.3f} uncached, ${conversation(turns, True):.3f} cached"
    )
```

```text
  1 turns: $0.021 uncached, $0.021 cached
 10 turns: $0.316 uncached, $0.111 cached
 50 turns: $3.980 uncached, $0.628 cached
```

Five times as many turns cost more than twelve times as much without a cache, since each turn carries all previous ones. Caching cuts the 50-turn conversation by 84%. In agent loops, where each step is a turn, this is usually the largest saving available, and it costs no quality.

A cache write costs extra, though: 1.25 times the normal input price for five minutes of storage at Anthropic. So caching a prompt that is used only once loses money.

## Saving money, in the right order

Start with what costs no quality:

1. **Cache.** Put stable content first ([lesson 2](02-tokens-and-context-windows.md)), then check that `cached_tokens` is really above zero.
2. **Send less.** Shorter tool results, fewer retrieved documents, no unused tools.
3. **Ask for less.** Output is the expensive side. "Reply with the category only" beats a paragraph of justification that nobody reads.
4. **Batch what can wait.** Both Anthropic and OpenAI offer asynchronous batch processing at a discount. Anthropic's is 50%.

Only then come the trade-offs, each checked against your examples:

5. **Lower the reasoning effort** where the task is easy.
6. **Use a smaller model** for the easy requests.
7. **Fine-tune a small model**, if volume is large and the task narrow and stable.

And first of all: does this need a model call? A cache of exact repeated questions, or a regular expression that handles 40% of cases, costs nothing per use.

## Latency

The formula from lesson 1 tells you where to look: time to first token, plus output tokens divided by speed.

- Too long until *anything* appears: less reasoning, smaller model, prompt caching, shorter prompt.
- Too long until it is *finished*: shorter output, faster model, or split the work into parallel calls.
- An agent that is slow because of 12 sequential steps: fewer steps. Give it better tools that do more per call.

And stream, because perceived time is what users complain about.

## What goes wrong

**Hard-coding the model name** in thirty files. Keep it in configuration, so that changing it is one line. This course uses `LLM_MODEL` in `.env`.

**Moving to a new model without testing.** A better model may follow your prompt *more literally* and break something that worked by luck.

**Using an alias that moves.** Some names point to whatever is newest, so behaviour changes without any change of yours. In production, use a fixed version if the provider offers one.

**Optimizing too soon.** At 100 requests a day, the most expensive model costs less per month than an hour of your time. Get the quality right first.

**No spending limit.** A loop with a bug at three in the morning does not know when to stop. Set limits with the provider and in your code.

## When not to switch

If your current model meets the requirement, a newer one is not a reason to change. Switching costs testing time and carries risk. Move when it gives you something that you can name: quality you were missing, a real saving, or a retirement date.

## Check yourself

1. The strongest model scores 71% on your task, and you need 95%. What now?
2. A document assistant sends a 40,000-token manual with every question and answers in 300 tokens. Which cost lever comes first, and what is the approximate saving on Claude Opus 5.6?
3. A cascade sends all requests to a small model at $0.20 per 1,000, and passes 25% on to a large one at $8.00 per 1,000. What does it cost, compared with using the large one for everything? What else must you know before you decide?
4. Your estimate was $900 for the month, and the bill is $3,100. Name three likely reasons.

<details>
<summary>Answers</summary>

1. Do not try smaller models. Read the failures: the instructions may be ambiguous, information may be missing, or the labels may be wrong. Consider splitting the task, giving the model tools, or keeping a person in the loop.
2. Prompt caching with the manual first. Uncached, a question costs 40,000 × $4/M + 300 × $20/M = $0.166. With a cache hit, it is 40,000 × $0.20/M + $0.006 = $0.014, over 90% less. This assumes that questions arrive within the cache lifetime.
3. $0.20 + 0.25 × $8.00 = $2.20 per 1,000, against $8.00. You need to know how well the system detects which cases to pass on. The small model's *undetected* mistakes reach the user. Uncertain cases also take longer, because two models run in turn.
4. Hidden reasoning tokens, resent conversation history, caching that does not work, longer inputs than assumed, retries, or use by developers and evals.

</details>

## Next

Take the [quiz](../quiz.md), then go on to [Module 02: Prompt and context engineering](../../02-prompt-and-context-engineering/README.md).

## Further reading

- [Models overview](https://platform.claude.com/docs/en/about-claude/models/overview),
  [choosing a model](https://platform.claude.com/docs/en/about-claude/models/choosing-a-model) and
  [pricing](https://platform.claude.com/docs/en/about-claude/pricing), Anthropic.
- [Pricing](https://developers.openai.com/api/docs/pricing), OpenAI.
- [Prompt caching](https://platform.claude.com/docs/en/build-with-claude/prompt-caching) and
  [batch processing](https://platform.claude.com/docs/en/build-with-claude/batch-processing), Anthropic.
