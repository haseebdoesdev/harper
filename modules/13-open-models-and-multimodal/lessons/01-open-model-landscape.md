# 1. The open model landscape and running locally

## The problem

Every module so far has treated the model as a service: you send text to a company and pay per
token. That is the right default. It stops being right when one of these is true:

- **The data may not leave.** A hospital, a bank or a defence contractor may have no legal way to
  send a document to a third party.
- **There is no network**, or the round trip is too slow: a factory floor, a ship, a phone.
- **You need to change the model itself**, not just its prompt.
- **You need the model to stay the same.** Hosted models are retired on the provider's schedule. A
  file on your disk is not.
- **The volume is large, steady and simple** enough that owning hardware beats renting tokens.

In those cases you want a model whose weights you can download. This lesson covers what is
available, what you are allowed to do with it, and how to get one answering requests.

## What "open" means

A trained model is a file of numbers (the **weights**) plus code that knows how to multiply them.
Models differ in how much of the recipe is published:

| Term | You get | Example |
|---|---|---|
| Closed | An API | Claude, GPT |
| Open weight | The weights and a licence to use them | Qwen, Gemma, gpt-oss, DeepSeek |
| Open source | Weights, training code, and enough data detail to rebuild it | Few models meet this bar |

The Open Source Initiative's definition requires all three parts of that last row. Most models
called "open source" in blog posts are open *weight*. The difference matters when someone asks what
the model was trained on. For an open-weight model, you often cannot say.

### Licences decide more than benchmarks

These are examples checked on Hugging Face in December 2026:

| Model | Released | Licence | In practice |
|---|---|---|---|
| `openai/gpt-oss-20b`, `gpt-oss-120b` | Aug 2025 | Apache 2.0 | Commercial use, modification, redistribution |
| `google/gemma-4-31B-it` | Mar 2026 | Apache 2.0 | Same |
| `Qwen/Qwen3.8-27B` | Aug 2026 | Apache 2.0 | Same |
| `Qwen/Qwen3.8-2.4T-A95B` | Aug 2026 | Custom | Read it: the same family, different terms |
| `deepseek-ai/DeepSeek-V4-Flash` | Apr 2026 | MIT | Very permissive |
| `mistralai/Mistral-Large-4-1T-A52B` | Sep 2026 | Custom | Read it |
| `meta-llama/Llama-3.1-8B` | Jul 2024 | Llama 3.1 Community | Conditions, below |

A custom licence is not a formality. The Llama 3.1 licence asks companies that had more than 700
million monthly users at release to obtain a separate licence from Meta. It requires "Built with
Llama" to be displayed by products that contain it. And if you use its *outputs* to improve another
model that you distribute, that model's name must begin with "Llama". That last clause surprises
teams who only meant to generate some synthetic data.

Two habits follow. Record the licence next to the model name in your architecture notes, and check
the exact repository you download, because a family can mix licences.

## Reading a model card

Take `Qwen3.8-27B` and `DeepSeek-V4-Flash`. The names carry most of what you need.

**Parameters.** `27B` is about 27 billion numbers. More parameters usually means more knowledge and
always means more memory. [The next lesson](02-quantization-and-hardware.md) turns this into
gigabytes.

**Active parameters.** In a **dense** model, every token uses every weight. In a
**mixture-of-experts** (MoE) model, the network contains many parallel sub-networks, and a small
router picks a few for each token. DeepSeek-V4-Flash has 284 billion parameters with 13 billion
active. You need memory for all 284, but each token costs the arithmetic of 13. A suffix such as
`A95B` in a name gives the active count.

**Base, instruct, reasoning.** A **base** model only continues text. Ask it a question and it may
reply with more questions, because that is what a page of questions looks like. An **instruct** (or
`-it`, or `chat`) model has been trained to follow instructions. Use instruct models for
applications, and base models only as a starting point for heavy fine-tuning. A **reasoning** model
has also been trained to work through a problem before answering. This costs tokens and time.

**Context length.** The advertised figure is what the architecture accepts, not what your hardware
can hold or what the model uses well. You will compute the memory cost shortly.

**Modalities.** Many recent open models accept images as well as text. See
[lesson 6](06-multimodal-agents.md).

**Chat template.** Weights are trained on conversations flattened with specific marker tokens. Send
the wrong markers and quality drops with no error. Serving tools apply the template stored with the
model, which is a strong reason to use their chat endpoint rather than building prompt strings
yourself.

### Choosing without being fooled by leaderboards

Public benchmarks tell you which models to try, not which to use. Test questions leak into training
data, and your task is not on the list. A sound process:

1. Write the hard constraints: licence, languages, memory, image input, tool calling.
2. Shortlist three models that satisfy them, at different sizes.
3. Run your own evaluation set from [module 10](../../10-evals-and-observability/README.md) on all
   three, plus one strong hosted model as a reference.
4. Take the smallest model that passes.

The reference in step 3 is what makes the results readable. If the hosted model also fails, your
prompt or your evaluation is at fault, and no open model will rescue it.

## Running a model

An **inference server** loads the weights, applies the chat template, generates tokens, and exposes
an HTTP API. Nearly all of them imitate OpenAI's Chat Completions format, so your code barely
changes. The choice depends on who is calling:

| | Ollama | llama.cpp | vLLM |
|---|---|---|---|
| For | One developer | One machine, any hardware | Many users on GPU servers |
| Strength | Two commands to start | Runs almost anywhere, fine control | Throughput under load |
| Model files | Its own library, GGUF | GGUF | Hugging Face repositories |

### Ollama on your laptop

Install it from [ollama.com](https://ollama.com), then:

```bash
ollama pull qwen3:8b      # download
ollama run qwen3:8b       # chat in the terminal
ollama ps                 # what is loaded, and whether it is on the GPU or the CPU
```

If your machine has less than about 8 GB free, use `qwen3:4b` or `qwen3:1.7b`. The course library
talks to it through three lines in your `.env` file:

```bash
LLM_PROVIDER=ollama
LLM_MODEL=qwen3:8b
OLLAMA_BASE_URL=http://localhost:11434/v1
```

Every lab demo in this course now runs against your own machine:

```python
from aiprep import get_llm

llm = get_llm(fallback=["Paris."])
print(llm.complete("What is the capital of France? One word.").text)
```

Look inside `OpenAILLM` in `aiprep/llm.py` to see how little is involved: it is the OpenAI client
with a different `base_url`.

### The setting that silently breaks agents

Ollama's documentation gives a default context window of **4,096 tokens**, whatever the model
supports. When a conversation outgrows it, the start is lost. The start is where your system prompt
and tool definitions live. The symptom is an agent that works for three turns and then forgets that
it has tools.

The OpenAI-compatible endpoint has no field for this, so set it on the server:

```bash
OLLAMA_CONTEXT_LENGTH=32768 ollama serve
```

or build a variant of the model from a file named `Modelfile`:

```text
FROM qwen3:8b
PARAMETER num_ctx 32768
```

```bash
ollama create qwen3-32k -f Modelfile
```

Two other differences matter to agents. The compatible endpoint does not support `tool_choice`, so
you cannot force a tool call. And images must be sent as base64, because it will not fetch URLs.

### vLLM for a team

Generating tokens one user at a time leaves a GPU mostly idle. vLLM keeps a running batch: it adds
new requests and removes finished ones at every step (**continuous batching**), and it manages the
attention cache in small pages, the way an operating system manages memory. The paper that
introduced it reports 2 to 4 times the throughput of the systems it was compared with, at the same
latency.

```bash
vllm serve Qwen/Qwen3-8B --enable-auto-tool-choice --tool-call-parser hermes
```

The tool flags are not optional for agents. A model emits a tool call as *text* in a format it was
trained on, and the server must parse that into the structured `tool_calls` field. The parser has to
match the model. vLLM's documentation lists `hermes` for the Qwen2.5 family and other names for
newer ones, so look yours up. If calls arrive as text in `content`, you have the wrong parser.

vLLM also needs an NVIDIA, AMD or similar accelerator to be worth using. We did not run it for this
lesson.

### Hosted open models

You do not have to own a GPU to use an open model. Many providers sell the same weights per token.
This gives you a wide choice and an exit, since you can move to another host or your own servers
later, but not data isolation. Check which quantization the host serves, because two hosts can give
different quality under one model name.

## What goes wrong with local agents

Small models can chat convincingly long before they can act reliably. Expect these, and test for
them:

- **Malformed tool calls**: missing arguments, invented tool names. Validate everything and return
  the error to the model, as the registry from
  [module 03](../../03-tools-and-agent-loop/README.md) does.
- **Loops**: the same call with the same arguments, again and again. Keep `max_steps` low.
- **Weak instruction following over many turns.** Repeat the critical rule near the end of the
  context, and keep the tool list short. Five tools work much better than thirty.
- **Broken JSON.** Pass a schema and let the server constrain generation. This guarantees the shape,
  not the truth.
- **A slow first token.** A long prompt must be processed before the first word appears, and a
  laptop processes prompts slowly.

A productive compromise is a **hybrid**. Use a local model for the bulk of simple, private work, such
as classification, extraction and redaction, and a hosted model for the hard steps. Redact first,
locally, and the hosted model never sees the sensitive part.

### Security

Weights are data, but some formats are not. Older PyTorch checkpoints use Python's pickle, which can
run code when opened. Prefer `safetensors` or GGUF. Treat `trust_remote_code=True` as what it is:
running a stranger's Python on your machine. Pin the revision you tested, and do not expose a local
inference server to a network without authentication in front of it.

## When not to run your own

Do the arithmetic honestly. Suppose a server costs $2 per hour, an assumption to replace with your
own quote. That is about $1,460 a month whether or not anyone uses it. At a blended $1 per million
tokens for a small hosted model, you would need 1.46 billion tokens a month just to break even, before
paying anyone to keep it running.

```python
hourly, price_per_million = 2.00, 1.00
monthly = hourly * 730
tokens = monthly / price_per_million * 1e6
print(f"${monthly:,.0f} a month = {tokens / 1e9:.2f} billion tokens")
print(f"that is {tokens / (730 * 3600):,.0f} tokens every second, day and night")
```

```text
$1,460 a month = 1.46 billion tokens
that is 556 tokens every second, day and night
```

Cost alone rarely justifies self-hosting at small scale. Privacy, control, latency and customisation
do. [Module 14](../../14-ai-architecture/README.md) works through the full comparison.

## Check yourself

1. A model is described as `120B` with 5B active parameters. Which number decides whether it fits on
   your GPU, and which one mostly decides how fast it runs?
2. Your agent works in a hosted playground but, on Ollama, forgets its tools after a few turns. What
   do you check first?
3. A colleague wants to use Llama 3.1 outputs to fine-tune a Qwen model that you will publish. What
   do you tell them?
4. Three open models beat your current one on a public leaderboard. What do you do next?

<details>
<summary>Answers</summary>

1. The total (120B) decides whether it fits, because any expert may be needed for the next token. The
   active count (5B) mostly decides speed, because only those weights are read for each token.
2. The context window. The default of 4,096 tokens drops the start of the conversation, including the
   system prompt and tool definitions. Raise it, and check that you have the memory.
3. The Llama 3.1 licence requires a distributed model that was improved with Llama outputs to have a
   name that begins with "Llama". Accept that, use a model with different terms, or do not publish.
   Ask your legal team, not a course.
4. Check their licences and memory needs, then run your own evaluation set on the ones that pass, next
   to your current model.

</details>

## Next

[Quantization and hardware sizing](02-quantization-and-hardware.md)

## Further reading

- [The Open Source AI Definition](https://opensource.org/ai/open-source-ai-definition), Open Source Initiative
- [Ollama: OpenAI compatibility](https://docs.ollama.com/api/openai-compatibility) and [FAQ](https://docs.ollama.com/faq)
- [vLLM: tool calling](https://docs.vllm.ai/en/latest/features/tool_calling.html)
- [Efficient Memory Management for LLM Serving with PagedAttention](https://arxiv.org/abs/2309.06180), the vLLM paper
- [gpt-oss-20b model card](https://huggingface.co/openai/gpt-oss-20b), a good example of what to look for
- [Llama 3.1 Community License](https://dev.meta.ai/llama/llama3_1/license)
