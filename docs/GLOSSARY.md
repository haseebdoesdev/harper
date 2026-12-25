# Glossary

Plain definitions of the terms used in this course. The number after each is the module that covers
it in depth.

## A

**A2A (Agent2Agent)**: an open protocol for agents built by different teams to find each other and
exchange tasks. MCP connects an agent to tools; A2A connects agents to agents. (09)

**Agent**: a system in which a model decides, in a loop, which actions to take until a goal is met. (03)

**Agentic RAG**: retrieval in which the model decides what to search for, and whether to search again. (04)

**ANN (approximate nearest neighbour)**: vector search that gives up a little accuracy for a lot of
speed by not comparing the query with every vector. (04)

**Attention**: the mechanism that lets each token draw information from the others, weighted by
relevance. (01)

**Autoregressive**: generating one token at a time, each based on everything before it. (01)

## B

**Backoff with jitter**: waiting longer after each failed try, plus a random amount so that clients do
not all retry at the same moment. (12)

**Batch API**: sending many requests to be processed later at a lower price. (12)

**BM25**: a keyword ranking formula that rewards rare matching words and corrects for document
length. (04)

**BPE (byte pair encoding)**: building a token vocabulary by repeatedly merging the most common
neighbouring pair. (01)

## C

**Checkpoint**: saved state from which a run can resume. (05)

**Chunking**: splitting documents into pieces for retrieval. (04)

**Circuit breaker**: code that stops calling a failing service for a while, giving it time to
recover. (12)

**Compaction**: replacing old conversation turns with a summary to free up context. (05)

**Context engineering**: deciding what goes into the context window at each step. (02)

**Context window**: the most tokens a model can handle in one request, input and output together. (01)

**Cosine similarity**: how closely two vectors point the same way, from -1 to 1. (04)

**Cross-encoder**: a model that reads a query and a document together and scores the match. More
accurate than comparing embeddings, and slower; used for reranking. (04)

## D

**Distillation**: training a small model to imitate a larger one. (13)

**DPO (direct preference optimization)**: tuning a model on pairs of better and worse answers,
without a separate reward model. (13)

**Durable execution**: running a job so that it survives crashes and continues where it stopped. (05, 12)

## E

**Embedding**: a list of numbers representing a text, placed so that similar meanings are close
together. (04)

**Eval**: a repeatable test of an AI system's quality: inputs, a way to grade, and a score. (10)

**Evaluator-optimizer**: one call produces, another critiques, and the first revises. (06)

## F

**Faithfulness**: whether an answer is supported by the sources it was given. Also called
groundedness. (04)

**Few-shot prompting**: including worked examples in the prompt. (02)

**Fine-tuning**: continuing to train a model on your own examples, which changes its weights. (13)

**Function calling**: see *tool calling*.

## G

**Golden dataset**: eval cases with trusted, human-checked answers. (10)

**Grounding**: tying an answer to supplied evidence instead of the model's memory. (04)

**Guardrail**: a check on input, output or actions that can block or change them. (11)

## H

**Hallucination**: fluent output that is false or unsupported. (01, 04)

**Handoff**: passing control of a conversation from one agent to another. (09)

**Harness**: the code around the model: the loop, tools, context handling and limits. (03)

**HNSW**: a common ANN index that searches a layered graph of neighbours. (04)

**Human in the loop**: a person approves or corrects at set points. (11)

**Hybrid search**: combining keyword and vector results. (04)

## I

**Idempotency key**: an identifier sent with a request so that a retry does not repeat its effect. (12)

**Indirect prompt injection**: an attack hidden in content the model reads, such as a web page. (11)

**Inference**: running a trained model to get output. (01)

## K

**KV cache**: stored attention keys and values for tokens already processed, so that generating the
next token does not start from scratch. Its size limits how many requests fit in memory. (01, 13)

## L

**Least privilege**: giving each part of a system only the access it needs. (11)

**LLM judge**: a model used to grade output. Compare it with human labels before trusting it. (10)

**LoRA (low-rank adaptation)**: fine-tuning by training two small matrices per layer while the
original weights stay frozen. (13)

## M

**MCP (Model Context Protocol)**: an open standard for connecting AI applications to tools and data
through servers. (07)

**Memory, episodic**: records of what happened. **Memory, semantic**: facts and preferences. **Memory,
procedural**: how to do things. (05)

**Mixture of experts (MoE)**: a model that uses only some of its parameters for each token. (13)

**MRR (mean reciprocal rank)**: the average of 1 ÷ the rank of the first correct result. (04)

**Multimodal**: handling more than text, such as images and audio. (13)

## O

**OpenTelemetry**: an open standard for traces, metrics and logs. (10)

**Orchestrator-workers**: one model call splits a task and hands the parts to others. (06)

## P

**p95 latency**: the time within which 95% of requests finish. (12)

**Planner-executor**: making a full plan first, then carrying it out, possibly replanning. (06)

**Prompt caching**: reusing the processed beginning of a prompt at a lower price. It works on exact
prefixes, so put stable text first. (02, 12)

**Prompt injection**: text that makes a model follow an attacker's instructions instead of yours. (11)

## Q

**QLoRA**: LoRA on a base model whose frozen weights are stored in 4 bits. (13)

**Quantization**: storing weights with fewer bits to save memory, at some loss of accuracy. (13)

## R

**RAG (retrieval-augmented generation)**: finding relevant text and putting it in the prompt. (04)

**ReAct**: alternating reasoning with actions, using each result to decide the next step. (03)

**Reasoning model**: a model trained to work through a problem before it answers. Those extra tokens
are billed. (01)

**Recall@k**: the share of relevant documents that appear in the top k results. (04)

**Reranker**: a second, more careful ranking of the first search results. (04)

**RLHF**: training on human preferences, usually through a learned reward model. (13)

**RRF (reciprocal rank fusion)**: merging ranked lists using positions instead of scores. (04)

## S

**Sandbox**: an isolated environment that limits what code can reach. An ordinary subprocess is not
one. (11)

**SSE (server-sent events)**: a one-way HTTP stream, often used to send tokens to a browser. (12)

**Stop reason**: why generation ended: finished, wants a tool, hit the length limit, or refused. (01)

**Structured output**: output constrained to a schema. It guarantees the shape, not the truth. (02)

**Supervisor**: an agent that delegates to others and combines their results. (09)

**System prompt**: the application's standing instructions to the model. (02)

## T

**Temperature**: how much randomness is used when picking tokens. Some recent models do not let you
set it. (01)

**Time to first token (TTFT)**: the wait before output starts. (01, 12)

**Token**: the unit a model reads and writes, often part of a word. (01)

**Tool calling**: the model returns a structured request to run a function, and your code decides
whether to run it. (03)

**Trace**: a record of one request as nested, timed steps called spans. (10)

**Trajectory**: the sequence of steps an agent took, as opposed to its final answer. (10)

**Transformer**: the neural network design behind nearly all LLMs, built from attention and
feed-forward layers. (01)

## V

**Vector database**: storage built for similarity search over embeddings. (04)

## W

**Workflow**: model calls arranged along paths fixed in code. Compare *agent*. (06)
