# Module 12: Production

An agent that works on your laptop is a demo. This module turns it into a service that other people can rely on:
reachable over HTTP, calm when a provider fails, within its budget, and safe to change.

## What you will be able to do

- Serve an agent over HTTP, with live streaming, authentication and limits.
- Decide what to retry, when to stop, and how to make a repeated action harmless.
- Say where an agent's time and money go, and reduce both without guessing.
- Run long agent jobs that survive crashes and deploys without paying twice.
- Package a service as a container, and deploy it to a container host or to AWS with Bedrock.
- Release a new prompt or model to a few users first, judge the result, and go back quickly.

## Prerequisites

- [Module 03: Tools and the agent loop](../03-tools-and-agent-loop/README.md)
- [Module 05: Memory and state](../05-memory-and-state/README.md)
- [Module 10: Evals and observability](../10-evals-and-observability/README.md), above all for lesson 6
- Helpful: basic HTTP, basic SQL, and a little `async` Python

You do **not** need a cloud account. All labs run offline. Docker is needed only if you want to build the image in
lesson 5.

## Lessons

| # | Lesson | Time |
|---|---|---|
| 1 | [Serving agents over HTTP](lessons/01-serving-agents.md) | 45 min |
| 2 | [Reliability](lessons/02-reliability.md) | 45 min |
| 3 | [Cost and latency](lessons/03-cost-and-latency.md) | 45 min |
| 4 | [Queues and durable jobs](lessons/04-queues-and-durable-jobs.md) | 45 min |
| 5 | [Containers and cloud deployment](lessons/05-containers-and-cloud.md) | 60 min, plus the walkthrough you choose |
| 6 | [LLMOps: changing a system that is running](lessons/06-llmops-rollout.md) | 45 min |

## Labs

| Lab | You build | After lesson | Time |
|---|---|---|---|
| [lab01_agent_api](labs/lab01_agent_api/README.md) | A streaming HTTP service with keys, limits and deadlines | 1 | 2.5 to 3 h |
| [lab02_llm_gateway](labs/lab02_llm_gateway/README.md) | A gateway with failover, caching and budgets | 3 | 2.5 to 3 h |
| [lab03_job_queue](labs/lab03_job_queue/README.md) | A durable job queue, and a worker you can kill | 4 | 3 h |

Then take the [quiz](quiz.md).

## Deployment files

The files used in lesson 5 are in [deploy/](deploy/): a [Dockerfile](deploy/Dockerfile) for the lab 1 service, a
[Render blueprint](deploy/render.yaml) and an [IAM policy](deploy/bedrock-task-policy.json) for Bedrock.

We built and ran the image locally. The cloud walkthroughs follow the providers' documentation of December 2026 and
were not executed. Cloud resources cost money while they exist, so delete them when you are done.

**Total time:** about 13 to 15 hours.

**Next:** [Module 13: Open models and multimodal](../13-open-models-and-multimodal/README.md)
