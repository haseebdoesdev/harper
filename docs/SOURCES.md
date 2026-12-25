# Sources

This is an independent course. It is not affiliated with, endorsed by, or copied from any course,
company or roadmap named here. The lessons, labs and projects were written for this repository.
The sources below were used to check that the syllabus covers what the field expects.

## Roadmaps and courses

| Source | Used to check | How it was read |
|---|---|---|
| [roadmap.sh: AI Engineer](https://roadmap.sh/ai-engineer) | models, prompting, embeddings, RAG, open models, multimodal | the roadmap's PDF, December 2026 |
| [roadmap.sh: AI Agents](https://roadmap.sh/ai-agents) | tools, memory, architectures, MCP, evaluation, security | the roadmap's PDF, December 2026 |
| [Ed Donner: agents](https://github.com/ed-donner/agents) | the range of agent frameworks and MCP | the repository's front page, December 2026 |
| [Ed Donner: production](https://github.com/ed-donner/production) | that deployment deserves a full module | the repository's front page, December 2026 |

Ed Donner's repositories accompany his Udemy courses. We could not open the course pages on Udemy,
so no claim is made here about their detailed curriculum. If you prefer to learn from video, they are
a good companion to this course.

### Where the roadmap topics are covered

| Roadmap topic | Module |
|---|---|
| LLM basics, tokens, context windows, pricing, streaming, sampling | [01](../modules/01-llm-fundamentals/README.md) |
| Prompt engineering, structured output | [02](../modules/02-prompt-and-context-engineering/README.md) |
| Tools, function calling, the agent loop, ReAct | [03](../modules/03-tools-and-agent-loop/README.md) |
| Embeddings, vector databases, RAG | [04](../modules/04-rag-and-vector-search/README.md) |
| Short-term, long-term, episodic and semantic memory | [05](../modules/05-memory-and-state/README.md) |
| Planner-executor, DAG agents, tree of thought | [06](../modules/06-workflows-and-patterns/README.md) |
| MCP hosts, clients, servers and deployment | [07](../modules/07-mcp/README.md) |
| Frameworks | [08](../modules/08-agent-frameworks/README.md) |
| Evaluation, tracing, observability | [10](../modules/10-evals-and-observability/README.md) |
| Prompt injection, sandboxing, privacy, red teaming | [11](../modules/11-safety-and-security/README.md) |
| Open models, Ollama, fine-tuning, multimodal | [13](../modules/13-open-models-and-multimodal/README.md) |

Multi-agent systems (09), production (12) and architecture (14) go further than the two roadmaps do.

## Key references

- Anthropic, [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents):
  the difference between workflows and agents, and the pattern names used in module 06.
- OWASP GenAI Security Project,
  [Top 10 for Agentic Applications](https://genai.owasp.org/resource/owasp-top-10-for-agentic-applications-for-2026/):
  the risk list used in module 11.
- [Model Context Protocol](https://modelcontextprotocol.io) and its
  [Python SDK](https://github.com/modelcontextprotocol/python-sdk): module 07 uses version 2 of the SDK.

Each lesson lists its own further reading.

## What will go out of date

Model names, prices, SDK calls and specification versions were checked in December 2026. Package
versions are pinned in `uv.lock`, so the code keeps running after the ecosystem moves on. When a
lesson and the official documentation disagree, trust the documentation.
