# 2. Tokens and context windows

## The problem

You are billed by the token, limited by the token, and slowed down by the token. Yet a token is something you never see. If you guess
"about a word" you will be wrong by a factor of three for Hindi, for JSON, and for source code. This lesson makes tokens concrete, and
then looks at the space they have to fit into: the context window.

## Why not letters or words?

A model needs a fixed vocabulary of pieces, each with its own integer id. There are two obvious choices, and both are bad.

**Whole words.** English alone has hundreds of thousands, before names, typos, code and other languages. Any word not in the list cannot
be represented at all. And "run", "runs" and "running" would be unrelated entries.

**Single characters.** A tiny vocabulary that covers everything, but sequences become about five times as long. Attention compares each
position with every other, so its cost grows with the square of the length.

**Subword tokens** are the compromise. Common words get a token of their own, and rare ones are assembled from parts. This is how OpenAI's
`o200k_base` vocabulary, which has about 200,000 entries, cuts up some samples:

| Text | Characters | Tokens | Pieces |
|---|---|---|---|
| `The agent calls a tool.` | 23 | 6 | `The` `·agent` `·calls` `·a` `·tool` `.` |
| `Antidisestablishmentarianism` | 28 | 6 | `Ant` `idis` `est` `ablishment` `arian` `ism` |
| `1234567` | 7 | 3 | `123` `456` `7` |
| `{"name": "Ada", "age": 36}` | 26 | 12 | `{"` `name` `":` `·"` `Ada` `",` `·"` `age` `":` `·` `36` `}` |
| `नमस्ते दुनिया` ("hello world") | 13 | 5 | |
| `Hello world` | 11 | 2 | `Hello` `·world` |

(`·` marks a space.) Three things are worth noticing.

The space belongs to the *following* word. So `agent` and `·agent` are different tokens, and a prompt that ends with a stray space can put
the model in an unusual position.

Structure costs. The JSON has 12 tokens for two facts. Punctuation, quotes and repeated keys add up.

Numbers are cut in arbitrary places. The model sees `123`, `456`, `7`, and not a quantity.

## Byte-pair encoding

Where does the vocabulary come from? The commonest algorithm is **byte-pair encoding** (BPE), originally a compression method. It is short:

1. Start with the text as raw bytes. This gives 256 possible tokens, and any text in any language can be represented.
2. Count all pairs of neighbouring tokens.
3. Merge the most frequent pair into a new token, everywhere.
4. Repeat until the vocabulary is as large as you want.

Work it through on `aaabdaaabac`:

```text
aaabdaaabac         most frequent pair: a a      -> call it Z
Z a b d Z a b a c   most frequent pair: a b      -> call it Y
Z Y d Z Y a c       most frequent pair: Z Y      -> call it X
X d X a c           no pair appears twice: stop
```

Eleven symbols became five. The learned merges, *in order*, are the tokenizer. To encode new text, start from bytes and apply the merges
in the order in which they were learned. To decode, look up the bytes of each token and join them.

"Token" in `aaabdaaabac` never meant anything linguistic, and it does not in real tokenizers either. `·agent` is a token because it is
frequent, not because it is a word.

You will write all this in [lab 01](../labs/lab01_bpe_tokenizer/README.md), in about 40 lines. Trained on a paragraph about agents, the lab's
tokenizer turns "the agent reads the task" (24 characters) into 8 tokens, and "zebra quickly jumps" (19 characters) into 19, because it has
never seen those words. That is the general rule: **text that resembles the tokenizer's training data is cheap, and anything else is
expensive.**

## What tokenization makes hard

**Spelling and counting letters.** Asked how many times "r" occurs in "strawberry", the model does not see letters. It sees a few ids. It
may know the answer from training, but it cannot simply look. Models have become better at this, mostly by spelling the word out first.

**Arithmetic.** `1234567` is `123|456|7`, but `234567` is `234|567`. The same digit lands in different tokens depending on length. Use a tool
for arithmetic that matters.

**Other languages.** Languages that were less common in the training data need more tokens for the same meaning, so they cost more, run
slower, and fit less in the context window. Measure this if you serve a multilingual audience, because it can change your cost estimate
considerably.

**Partial characters.** An emoji or a Hindi letter can be split across tokens. If you process a raw stream token by token, you may receive half a
character. SDKs deal with this; hand-written stream parsers often do not.

## Counting tokens

**For a rough estimate,** use about 4 characters per token for English prose. Code, JSON and most other languages use more tokens.

**For a real number,** use the tokenizer of the model you will call. They differ between providers and between generations. Anthropic states
that its tokenizer for Claude 4.7 and later produces about 30% more tokens than its predecessor for the same text. So a count from OpenAI's
`tiktoken` library is simply the wrong count for Claude.

- OpenAI models: the `tiktoken` library, which runs locally.
- Claude: the token counting endpoint, `client.messages.count_tokens(...)`.
- Open models: the tokenizer published with the model.

**After the call,** read the `usage` field. That is what you are billed for, and it is the only number that is always right:

```python
from aiprep import get_llm

llm = get_llm(fallback=["Tokens are chunks of text."])
usage = llm.complete("Explain tokens in one sentence.").usage
print(usage)
```

```text
[offline] no model configured, replaying a scripted one

Usage(input_tokens=8, output_tokens=7, cached_tokens=0)
```

(The scripted model estimates, at four characters per token.)

Your prompt is always a little larger than your text. Messages are wrapped in special tokens that mark who is speaking, and tool definitions are
inserted as text. On Claude Opus 5.6, merely having tools adds a system prompt of 285 tokens before you count the definitions themselves
(December 2026).

## The context window

The **context window** is the maximum number of tokens a model can handle in one request. It is the model's entire view of the world. It includes:

- the system prompt,
- tool definitions,
- the whole conversation, including tool results,
- retrieved documents,
- **and the output it is about to generate**, including its reasoning.

The largest models now accept about a million tokens. By Anthropic's estimate that is roughly 555,000 words on its current tokenizer, or several long
novels. Smaller open models often have 8,000 to 256,000.

There are two limits, and people confuse them:

| Limit | Meaning | When you hit it |
|---|---|---|
| context window | input plus output | the request is rejected, or the output is cut short |
| `max_tokens` | the most the model may *generate* in this reply | the output stops mid-sentence, with stop reason `max_tokens` |

`max_tokens` is a ceiling and not a target. The model does not know about it and will not plan its answer to fit. If you want something short, say so
in the prompt.

### A budget, not a bucket

Treat the window as a budget that you allocate. For a support agent on a model with a 32,000-token window:

| Item | Tokens |
|---|---|
| system prompt | 1,200 |
| 12 tool definitions, about 150 each | 1,800 |
| retrieved articles, 5 at 600 | 3,000 |
| reserved for reasoning and output | 6,000 |
| **left for the conversation** | **20,000** |

If a turn with a tool call and its result averages 900 tokens, you have about 22 turns. Now you know when to start trimming or summarizing, before a user
finds out for you. [Module 05](../../05-memory-and-state/README.md) covers how.

### Longer is not better

If a million tokens fit, why not send everything? There are three reasons.

**Cost.** Without caching, you pay for the entire input on every call. 500,000 tokens at $4 per million is $2 per question.

**Latency.** The prompt has to be read before the first token appears.

**Quality.** Models do not use all parts of a long context equally well. The paper *Lost in the Middle* (2023) placed one relevant document among many and moved it
around. Accuracy was highest when it stood at the start or the end, and dropped clearly in the middle. Newer models are much better, but the general point has
held up: irrelevant material distracts, and accuracy tends to fall as context grows. The informal name is **context rot**.

So aim for the *smallest* set of tokens that contains what the model needs. Practical habits that follow:

- Put long documents first and your question last.
- Remove what is not needed, instead of adding "ignore the irrelevant parts".
- Return short tool results. A tool that dumps 40 KB of JSON for a yes/no question is a bug.

### Prompt caching

In an agent loop, each request repeats everything from the one before and adds a little. **Prompt caching** lets the provider store the work done on the
unchanged beginning and reuse it. You pay a fraction of the input price for the cached part and wait less.

It works on **prefixes**. The cache matches from the first token up to the first difference. One changed character near the top means that everything after it is
computed again. This has a direct consequence for how you lay out a prompt: **stable things first, changing things last.** A timestamp at the top of the system
prompt disables caching for the entire conversation. [Lesson 3](03-attention-from-scratch.md) shows why it must be a prefix, and
[lesson 5](05-choosing-models-and-cost.md) shows what it saves.

## What goes wrong

**Truncating by characters.** `text[:10000]` may cut a JSON document in half, or cut away the very part that mattered, and the model will not tell you. If you must shorten,
do so at a natural boundary, say in the text that it was shortened, and log it.

**Forgetting the output.** A request that fills 99% of the window leaves no room for the answer.

**Setting `max_tokens` too low.** On a reasoning model, the thinking counts towards it too. A limit of 500 may be used up before a single visible word.

**Estimating on English and launching in Japan.** Measure on real samples of real users' text.

## When not to care

For a prototype that handles a few hundred short requests, ignore all this and look at `usage` once. Token optimization pays when volume is high, contexts are long, or an agent
loops many times. Shaving 30 tokens off a prompt that runs 100 times a day saves about a cent a day, and may cost you quality.

## Check yourself

1. Your tool returns 200 rows of JSON such as `{"customer_name": ..., "order_total": ...}`. How would you cut the tokens without losing data?
2. Why does BPE start from bytes and not from characters?
3. A model has a 128,000-token window. You send 126,000 tokens and set `max_tokens` to 8,000. What is the problem?
4. A teammate puts `Current time: 2026-12-25 14:03:22` on the first line of the system prompt. Why is this expensive, and what is a better place?

<details>
<summary>Answers</summary>

1. Send the field names once: CSV or a table with a header row. Drop columns that the model does not need, and rows too, if a filter or an aggregate would answer the
   question.
2. There are only 256 bytes, so a base vocabulary of 256 can represent any text at all. Unicode has over 100,000 characters, and an unseen one would have no token.
3. Only 2,000 tokens are left for output. Depending on the provider, the request is rejected or the output is cut off. Reduce the input.
4. The first line changes every second, so no request shares a prefix with the previous one and nothing is served from cache. Put the time at the end, in the latest user
   message. Or leave out the seconds, or offer a clock tool.

</details>

## Next

[Lab 01: build a BPE tokenizer](../labs/lab01_bpe_tokenizer/README.md), then
[Lesson 3: Attention from scratch](03-attention-from-scratch.md)

## Further reading

- [Neural Machine Translation of Rare Words with Subword Units](https://arxiv.org/abs/1508.07909) (2015), which introduced BPE to language models.
- [Byte-Pair Encoding tokenization](https://huggingface.co/learn/llm-course/chapter6/5), Hugging Face LLM course.
- [OpenAI's tokenizer page](https://platform.openai.com/tokenizer), to see any text cut into tokens.
- [Lost in the Middle](https://arxiv.org/abs/2307.03172) (2023).
- [Context windows](https://platform.claude.com/docs/en/build-with-claude/context-windows) and
  [token counting](https://platform.claude.com/docs/en/build-with-claude/token-counting), Anthropic.
