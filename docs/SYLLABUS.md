# Syllabus

| # | Module | Lessons | Labs |
|---|---|---|---|
| 00 | `00-orientation` | what AI engineering is; the roadmap and how to study; environment setup; your first agent | lab01_first_agent |
| 01 | `01-llm-fundamentals` | how LLMs work (next-token prediction, training, inference); tokens and context windows; attention from scratch; model APIs, streaming, stop reasons and errors; choosing models, pricing | lab01_bpe_tokenizer, lab02_attention, lab03_resilient_client |
| 02 | `02-prompt-and-context-engineering` | prompt anatomy; examples and reasoning; structured outputs; context engineering; prompt iteration and versioning | lab01_structured_extractor, lab02_prompt_optimizer |
| 03 | `03-tools-and-agent-loop` | what an agent is; tool calling on the wire; the agent loop from scratch; designing tools; planning, stopping and error recovery; ReAct | lab01_tool_decorator, lab02_agent_loop, lab03_data_analyst_agent |
| 04 | `04-rag-and-vector-search` | embeddings; vector search and indexes; chunking and ingestion; hybrid search and reranking; grounded generation and citations; RAG evaluation; agentic RAG | lab01_vector_store, lab02_hybrid_search, lab03_cited_rag |
| 05 | `05-memory-and-state` | kinds of memory; managing the context window (trimming, compaction, tool-result clearing); long-term memory (extract, store, retrieve, forget); sessions, checkpoints and resuming | lab01_context_compaction, lab02_long_term_memory, lab03_durable_agent |
| 06 | `06-workflows-and-patterns` | workflows vs agents; chaining and routing; parallelization and voting; orchestrator-workers; evaluator-optimizer and reflection; planner-executor, DAGs, tree search | lab01_support_router, lab02_orchestrator_workers, lab03_evaluator_optimizer |
| 07 | `07-mcp` | why MCP and its architecture; the protocol on the wire; building servers (tools, resources, prompts); clients and hosts; remote servers, auth and security | lab01_mcp_server, lab02_mcp_agent, lab03_wire_protocol |
| 08 | `08-agent-frameworks` | how to judge a framework; OpenAI Agents SDK; LangGraph; CrewAI; Pydantic AI, Google ADK and Claude Agent SDK; choosing and migrating | lab01_openai_agents, lab02_langgraph, lab03_pydantic_ai |
| 09 | `09-multi-agent-systems` | when many agents beat one; topologies (supervisor, handoff, pipeline, blackboard); communication and shared state; A2A; failure modes and cost | lab01_supervisor, lab02_handoffs, lab03_agent_debate |
| 10 | `10-evals-and-observability` | why evals; building datasets; graders (code, LLM judge, human) and calibrating them; evaluating agents and trajectories; statistics; tracing and OpenTelemetry; evals in CI | lab01_eval_harness, lab02_llm_judge, lab03_trace_analyzer |
| 11 | `11-safety-and-security` | threat modelling, OWASP lists; prompt injection; guardrails; sandboxing and least privilege; human in the loop; privacy; red teaming | lab01_prompt_injection, lab02_guardrails, lab03_sandbox_and_approvals |
| 12 | `12-production` | serving agents over HTTP with streaming; reliability (timeouts, retries, idempotency, circuit breakers); cost and latency (caching, routing, batching); queues and durable jobs; containers and cloud deployment; LLMOps rollout | lab01_agent_api, lab02_llm_gateway, lab03_job_queue |
| 13 | `13-open-models-and-multimodal` | the open model landscape and running locally; quantization and hardware sizing; when to fine-tune; LoRA and QLoRA; preference tuning and distillation; multimodal agents (vision, audio, documents) | lab01_lora_from_scratch, lab02_finetuning_dataset, lab03_quantization |
| 14 | `14-ai-architecture` | the AI architect's job; requirements and feasibility; reference architectures; build vs buy, platform and governance; capacity and cost modelling; architecture decision records and design reviews; worked case studies | lab01_capacity_planner, lab02_design_review |

Capstones: `01-deep-research-agent`, `02-support-platform`, `03-coding-agent`, `04-architecture-dossier`.

Reference: `docs/GLOSSARY.md`, `docs/INTERVIEW-PREP.md`, `docs/CHEATSHEET.md`, `docs/SOURCES.md`.
