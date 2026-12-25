# AI Engineering Prep

**Read it online: [ai-engineering-prep-two.vercel.app](https://ai-engineering-prep-two.vercel.app)**

A complete, hands-on course in AI engineering. You start with a single model call and finish by
designing, building, evaluating, securing and shipping multi-agent systems.

You build each core idea from scratch before using a library for it: the tokenizer, attention, the
vector store, the agent loop, the eval harness, the LLM gateway. Frameworks come in module 08, once
you can see what they do for you.

**You do not need an API key.** Every lab runs offline against a scripted model and grades itself
with tests. Add an Anthropic, OpenAI or local Ollama model when you want to see the real thing.

## Start here

You need basic Python (functions, classes, a little `async`), a terminal and
[uv](https://docs.astral.sh/uv/getting-started/installation/).

```bash
git clone https://github.com/haseebdoesdev/harper.git AI-ENGINEERING-PREP
cd AI-ENGINEERING-PREP
uv sync --all-extras
uv run pytest tests        # checks your setup
```

Then open [module 00](modules/00-orientation/README.md), which covers setup on Windows, macOS and
Linux and helps you choose a study plan.

## The course

| Part | Module | You learn to |
|---|---|---|
| **Foundations** | [00 Orientation](modules/00-orientation/README.md) | Set up, plan your study, run a first agent |
| | [01 LLM fundamentals](modules/01-llm-fundamentals/README.md) | Explain tokens, attention and inference; call models reliably |
| | [02 Prompt and context engineering](modules/02-prompt-and-context-engineering/README.md) | Get dependable, structured output |
| **Agents** | [03 Tools and the agent loop](modules/03-tools-and-agent-loop/README.md) | Build an agent from nothing |
| | [04 RAG and vector search](modules/04-rag-and-vector-search/README.md) | Ground answers in your own data, with citations |
| | [05 Memory and state](modules/05-memory-and-state/README.md) | Run long tasks, remember users, resume after a crash |
| | [06 Workflows and patterns](modules/06-workflows-and-patterns/README.md) | Pick the simplest design that works |
| **Ecosystem** | [07 Model Context Protocol](modules/07-mcp/README.md) | Build and connect MCP servers and clients |
| | [08 Agent frameworks](modules/08-agent-frameworks/README.md) | Use and compare OpenAI Agents SDK, LangGraph, CrewAI, Pydantic AI and others |
| | [09 Multi-agent systems](modules/09-multi-agent-systems/README.md) | Coordinate agents, and know when not to |
| **Production** | [10 Evals and observability](modules/10-evals-and-observability/README.md) | Measure quality and debug from traces |
| | [11 Safety and security](modules/11-safety-and-security/README.md) | Contain prompt injection and limit damage |
| | [12 Production](modules/12-production/README.md) | Serve, scale, deploy and control cost |
| **Depth** | [13 Open models and multimodal](modules/13-open-models-and-multimodal/README.md) | Run, quantize and fine-tune open models; use images and audio |
| | [14 AI architecture](modules/14-ai-architecture/README.md) | Design systems, model cost and defend decisions |

## Capstones

Four portfolio-sized [projects](capstones/README.md):

1. [Deep research agent](capstones/01-deep-research-agent/README.md): plans, researches in parallel, writes a cited report.
2. [Support platform](capstones/02-support-platform/README.md): multi-tenant support agent with RAG, MCP tools, approvals, guardrails and an API.
3. [Coding agent](capstones/03-coding-agent/README.md): explores a repository, edits code and iterates until the tests pass.
4. [Architecture dossier](capstones/04-architecture-dossier/README.md): a full system design, as an AI architect would present it.

## How a lab works

Each lab folder has a brief (`README.md`), your file (`starter.py`), a reference answer
(`solution.py`) and tests.

```bash
# 1. Read the brief, then fill in starter.py until this passes
uv run pytest modules/03-tools-and-agent-loop/labs/lab02_agent_loop

# 2. Run the finished version as a demo
uv run python modules/03-tools-and-agent-loop/labs/lab02_agent_loop/solution.py
```

Open `solution.py` after a real attempt, not before. That is where the learning happens.

## Use a real model

Copy `.env.example` to `.env` and add one provider. The same demos then call that model, which
costs money on hosted providers; Ollama is free and local. Tests always stay offline.

## Reference

- [Interview prep](docs/INTERVIEW-PREP.md)
- [Cheat sheet](docs/CHEATSHEET.md)
- [Glossary](docs/GLOSSARY.md)
- [Syllabus](docs/SYLLABUS.md)
- [Sources](docs/SOURCES.md)
- [Authoring guide](CONTRIBUTING.md)

The website is built from these same files. `npm install && npm run dev` previews it, and every push to
`main` publishes it.

Model names, prices and SDK versions were checked in December 2026. They change often, so check
your provider's documentation before relying on them.
