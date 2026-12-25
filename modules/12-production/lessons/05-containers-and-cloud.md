# Containers and cloud deployment

Your service runs on your laptop. It has to run somewhere else, all day, for people who are not you. This lesson
packages the service from [lab 1](../labs/lab01_agent_api/README.md) as a container and shows two ways to put it
online: a simple container host, and AWS with models from Amazon Bedrock.

**How this was checked.** We built the image and ran it locally, and the container output below is real. We did
 **not** execute the two cloud walkthroughs. They follow the providers' documentation as of December 2026. Commands
 change, so compare them with the linked pages. Cloud resources cost money until you delete them, and each
 walkthrough ends with how to do that.

## Images and containers

An **image** is a package that holds your code, Python, all libraries and the system files they need. A
**container** is a running copy of an image, separated from everything else on the machine. The image you test is
the image you deploy, byte for byte, which removes most of "but it works on my machine".

A **registry** stores images. The path is always the same: build, push to a registry, run.

A container is disposable. The platform may stop it at any time and start another. Two rules follow:

- **Keep nothing important inside it.** Files written in a container vanish with it. State belongs in a database or
  object storage.
- **Configuration comes from outside**, through environment variables. The same image then serves for test and
  production.

## The Dockerfile

The complete file is [deploy/Dockerfile](../deploy/Dockerfile). It has two **stages**: the first builds, the second
runs.

```dockerfile
FROM python:3.12-slim AS builder
COPY --from=ghcr.io/astral-sh/uv:0.11.32 /uv /bin/
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_NO_DEV=1 UV_PYTHON_DOWNLOADS=0
WORKDIR /app

# Dependencies change rarely and code changes often, so they get separate layers.
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-install-project

COPY aiprep ./aiprep
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-editable
```

Every instruction creates a **layer**, and Docker reuses layers whose inputs have not changed. If you copied all
the code first, each changed line would install every library again. This way, only a change to the lock file does.

`--locked` installs exactly what is in `uv.lock` and stops if the lock file is out of date. Without a lock file, a
build next month may contain other versions than today's.

```dockerfile
FROM python:3.12-slim
RUN useradd --create-home --uid 10001 app
WORKDIR /app
COPY --from=builder /app/.venv ./.venv
COPY modules/12-production/labs/lab01_agent_api/solution.py ./service.py
ENV PATH=/app/.venv/bin:$PATH PYTHONUNBUFFERED=1 PORT=8080
USER app

CMD ["sh", "-c", "exec uvicorn service:build_app --factory --host 0.0.0.0 --port ${PORT} --timeout-keep-alive 75 --timeout-graceful-shutdown 120"]
```

The second stage takes only the finished environment. Build tools and caches stay behind. Some details that look
small:

- **`USER app`.** If somebody finds a hole in one of your tools, they are not root.
- **`0.0.0.0`.** By default uvicorn listens on `127.0.0.1`, which inside a container means "only this container".
  The platform cannot reach it. This is probably the most common first failure.
- **`exec`.** The platform sends SIGTERM to the first process. Without `exec` that could be the shell, uvicorn
  would never hear of it, and every deploy would cut off running requests.
- **`--timeout-keep-alive 75`.** It has to be longer than the idle timeout of the load balancer in front (60
  seconds by default on AWS). Otherwise the balancer sometimes sends a request down a connection that uvicorn is
  just closing, and users see an occasional 502.
- **`PYTHONUNBUFFERED=1`.** Log lines appear at once and not after the crash.

And [Dockerfile.dockerignore](../deploy/Dockerfile.dockerignore) begins with `*`: exclude everything, then allow
four paths. Your `.env` with the API keys is then not even sent to the build. **Never put a secret in an image.**
Deleting it in a later layer does not help, because the earlier layer is still there for anyone who can pull the
image.

## Build and run it

From the root of the repository:

```bash
docker build -f modules/12-production/deploy/Dockerfile -t agent-api .
docker run -d --name agent -p 8080:8080 -e API_KEYS=acme:demo-key -e OFFLINE_DEMO=1 agent-api
curl localhost:8080/readyz
curl -N localhost:8080/v1/runs/stream -H "Authorization: Bearer demo-key" \
  -H "Content-Type: application/json" -d '{"task": "Where is order A-17?"}'
```

We then checked four things you should check with any image. Who does it run as?

```text
$ docker exec agent id
uid=10001(app) gid=10001(app) groups=10001(app)
```

Does it shut down properly? `docker stop` sends SIGTERM. The log should show an orderly end, and the exit code
should be 0:

```text
INFO:     Shutting down
INFO:     Waiting for application shutdown.
INFO:     Application shutdown complete.
INFO:     Finished server process [1]
```

`[1]` confirms that uvicorn is the first process. Does it fail loudly without configuration? Leave out
`OFFLINE_DEMO` and the keys:

```text
RuntimeError: No model configured. Copy .env.example to .env and add a key.

ERROR:    Application startup failed. Exiting.
```

And how large is it? 427 MB on disk, 87 MB compressed, which is roughly what a registry transfers. 205 MB of it are
Python libraries. If you want it smaller, start with dependencies you do not need. (The course installs everything
in one project. A real service would have its own, much shorter list.)

To run it with a real model, pass your key when you start it, never when you build it: `docker run --env-file .env
-e API_KEYS=... agent-api`.

## What agents need from a platform

Before you choose a host, look at these points. Defaults are made for short web requests:

| Question | Why |
|---|---|
| How long may a request last, and how long may it be silent? | Runs take minutes |
| Is the response passed through unbuffered? | Otherwise there is no streaming |
| How long is the pause between SIGTERM and SIGKILL? | It should cover your longest run |
| Is there a plan that never sleeps? | A cold start adds seconds |
| What triggers autoscaling? | See below |

**Do not scale on CPU.** An agent service mostly waits. At 8 of 8 runs the CPU may show 5%, and an autoscaler that
 watches CPU sees no reason to act. Scale on concurrent requests per container, and set that target below your
 admission limit.

**Your real ceiling is the provider's rate limit.** Twice as many containers do not double the tokens per minute.
 Without a shared limit, more containers only bring more 429s.

## Option A: a container host

Several companies run a container from a Git repository: you connect the repository, they build, provide HTTPS and
restart. We use Render as the example, and others work in a similar way. A file in the repository describes the
service, so the setup is reviewed like code:

```yaml
services:
  - type: web
    name: agent-api
    runtime: docker
    dockerfilePath: ./modules/12-production/deploy/Dockerfile
    dockerContext: .
    healthCheckPath: /readyz
    autoDeployTrigger: checksPass # deploy only commits whose CI passed
    maxShutdownDelaySeconds: 150 # longer than the longest run
    envVars:
      - key: ANTHROPIC_API_KEY
        sync: false # asked for in the dashboard, never committed
```

The whole file is [deploy/render.yaml](../deploy/render.yaml). The steps:

1. Push your fork to GitHub. Render expects `render.yaml` in the root by default, so copy it there or enter its
   path.
2. In the Render dashboard, create a new Blueprint and choose the repository.
3. Enter values for the variables marked `sync: false`: your model key and `API_KEYS`. Use a long random value as
   the client key, for example from `python -c "import secrets; print(secrets.token_urlsafe(32))"`.
4. Wait for the deploy, then send the `curl` commands from above to the new address. Check that the stream arrives
   in pieces.
5. Press Deploy again during a long run. It should finish.
6. When you are done, delete the service in its settings.

What happens during a deploy: Render starts the new version, waits for `/readyz`, and moves the traffic. After a
further 60 seconds it sends SIGTERM to the old version, and SIGKILL after the shutdown delay. A version that never
becomes ready gets no traffic.

One trap for [lab 3](../labs/lab03_job_queue/README.md): SQLite needs a disk that survives. On Render, a service
with a persistent disk cannot be deployed without interruption, and several containers cannot share the file. For
more than one container, use PostgreSQL.

## Option B: AWS with Bedrock

Companies on AWS often want everything there: one bill, one permission system, data within their own boundary.
**Amazon Bedrock** offers models from several makers through AWS. The largest practical gain is that **there is no
API key**. The container has an IAM role, AWS supplies short-lived credentials, and nothing can leak from a `.env`
file.

Which service runs the container? Older tutorials say App Runner. It has been closed to new customers since 30
April 2026, and AWS points to **ECS Express Mode**. That takes an image and two roles, and creates the rest: a
Fargate service, a load balancer with HTTPS, autoscaling, logs and gradual deployments.

Our code needs one switch, in `build_llm`:

```python
if os.getenv("LLM_PROVIDER") == "bedrock":
    import anthropic

    # Credentials come from the container's IAM role and the region from AWS_REGION.
    return AnthropicLLM(os.environ["LLM_MODEL"], anthropic.AnthropicBedrock())
```

We built the image with Bedrock support and saw it start and become ready with this setting. We did not send a
request to Bedrock. In particular, the course library asks for automatic prompt caching, and we have not confirmed
how Bedrock treats that. Look at `cached_input_tokens` in your first runs.

**1. Get access to the model.** Open Claude Opus 5.6 in the Bedrock console. The first use of an Anthropic model
 requires a short form about your use case. Then read the model card's section on **data retention**. For this
 model you have to set your account's mode to `aws_review`, which lets AWS keep prompts and answers for up to 30
 days and have flagged traffic reviewed by people, unless your account is approved for zero retention. That may
 collide with what you promised your customers, so it is a decision for whoever is responsible for data protection.
 Other models have other conditions.

**2. Choose the model id.** On Bedrock, this model is called through an **inference profile**, which spreads
 requests over several regions:

- `us.anthropic.claude-opus-5-6` stays within the US geography.
- `global.anthropic.claude-opus-5-6` may be processed in any commercial region.

If you must keep data in one geography, the prefix is a legal question and not a technical one. In December 2026
this model had no EU profile.

**3. Build and push the image.** The registry on AWS is called ECR.

```bash
export AWS_REGION=us-east-1 ACCOUNT=111122223333
export REPO=$ACCOUNT.dkr.ecr.$AWS_REGION.amazonaws.com/agent-api

aws ecr create-repository --repository-name agent-api
aws ecr get-login-password | docker login --username AWS --password-stdin $ACCOUNT.dkr.ecr.$AWS_REGION.amazonaws.com
docker build --platform linux/amd64 --build-arg BEDROCK=1 \
  -f modules/12-production/deploy/Dockerfile -t $REPO:v1 .
docker push $REPO:v1
```

`--platform` matters on a Mac with an Apple chip. It would otherwise build for ARM, while Express Mode expects
x86-64 unless you tell it differently.

**4. Create three roles.** They are easy to confuse:

| Role | Who uses it | For what |
|---|---|---|
| Execution role | ECS, before your code runs | pull the image, write logs, read secrets |
| Infrastructure role | ECS | create the load balancer, scaling and certificates |
| **Task role** | **your code** | call Bedrock |

The first two get AWS's managed policies `AmazonECSTaskExecutionRolePolicy` and
`AmazonECSInfrastructureRoleforExpressGatewayServices`. The [AWS
tutorial](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/express-service-getting-started.html) has the
commands. The task role is ours, with the same trust policy as the execution role:

```bash
aws iam create-role --role-name agentTaskRole --assume-role-policy-document '{
  "Version": "2012-10-17",
  "Statement": [{"Effect": "Allow", "Principal": {"Service": "ecs-tasks.amazonaws.com"},
                 "Action": "sts:AssumeRole"}]}'
aws iam put-role-policy --role-name agentTaskRole --policy-name call-one-model \
  --policy-document file://modules/12-production/deploy/bedrock-task-policy.json
```

First replace the account number in [the policy](../deploy/bedrock-task-policy.json). It allows one model through
one profile and nothing else. A container that someone takes over can then ask Claude questions, but cannot read
your S3 buckets.

**5. Store the client keys as a secret.** `API_KEYS` is a secret too. Create it in Secrets Manager, and give the
 *execution* role the permission `secretsmanager:GetSecretValue` for this one secret.

**6. Create the service.**

```bash
aws ecs create-express-gateway-service \
  --service-name agent-api \
  --execution-role-arn arn:aws:iam::$ACCOUNT:role/ecsTaskExecutionRole \
  --infrastructure-role-arn arn:aws:iam::$ACCOUNT:role/ecsInfrastructureRoleForExpressServices \
  --task-role-arn arn:aws:iam::$ACCOUNT:role/agentTaskRole \
  --health-check-path /readyz \
  --scaling-target '{"minTaskCount": 1, "maxTaskCount": 4}' \
  --primary-container "{
    \"image\": \"$REPO:v1\", \"containerPort\": 8080,
    \"environment\": [
      {\"name\": \"LLM_PROVIDER\", \"value\": \"bedrock\"},
      {\"name\": \"LLM_MODEL\", \"value\": \"us.anthropic.claude-opus-5-6\"},
      {\"name\": \"AWS_REGION\", \"value\": \"$AWS_REGION\"}],
    \"secrets\": [{\"name\": \"API_KEYS\", \"valueFrom\": \"<ARN of your secret>\"}]}" \
  --monitor-resources
```

When it is ready, it shows an address. Test it as before.

**7. Adjust it for agents.** Express Mode scales on average CPU by default. Set the metric to
 `REQUEST_COUNT_PER_TARGET`. The time between SIGTERM and SIGKILL is 30 seconds, and Fargate allows 120 at most,
 which you set in the task definition. Longer work belongs in a queue. The load balancer closes connections that
 are silent for 60 seconds, and FastAPI's keep-alive every 15 seconds prevents that for streams. The JSON endpoint
 sends nothing until it is done, so a run of more than a minute gets cut off there.

**8. Clean up.** `aws ecs delete-express-gateway-service --service-arn <arn>` removes the service and the
 infrastructure that Express Mode manages. Delete the image repository, the secret, the roles and the log group
 yourself.

### Would AgentCore be easier?

Amazon Bedrock AgentCore Runtime is a host made for agents. Your container has to offer `POST /invocations` and
`GET /ping` on port 8080, and by default be built for ARM64. It is worth a look if you want its sessions and
identity features. A normal container keeps you more portable.

## What goes wrong

- **It works locally, and the platform says "unhealthy".** Wrong address (`127.0.0.1`), wrong port, or a health
  path that requires a key.
- **`latest` as a tag.** Nobody knows which version is running, and you cannot go back. Tag with the git commit.
- **`AccessDenied` from Bedrock.** Usually the permission is on the execution role and not on the task role, or the
  regions behind the profile are missing.
- **A rotated secret has no effect.** Containers read secrets when they start. Deploy again.
- **A surprise on the invoice.** Load balancers and minimum containers cost money without a single request. Set a
  billing alarm on the first day.

## When not to use containers

For a script that runs once a day, a scheduled function or a CI job is less work. If your product already lives on
a platform that runs Python directly, use that. And you do not need Kubernetes for one service. Choose it when you
have a team that already runs it.

## Check yourself

1. Why are the libraries installed before the code is copied?
2. Which AWS role needs permission to call Bedrock, and which one to read `API_KEYS`?
3. Eight runs are active and the CPU is at 4%. What does an autoscaler that looks at CPU do?
4. You deleted `.env` in the last line of the Dockerfile. Is the key safe?
5. What happens to a run of three minutes when a deploy sends SIGTERM and the platform waits 30 seconds?

<details><summary>Answers</summary>

1. Docker reuses unchanged layers. Code changes all the time and libraries do not, so most builds skip the
   installation.
2. The task role calls Bedrock, because your code does that. The execution role reads the secret, because ECS does
   that before your code starts.
3. Nothing, or it removes containers. Yet the service is full and refuses the ninth run. Scale on concurrent
   requests.
4. No. It is still in an earlier layer. Rotate the key, and keep the file out of the build with `.dockerignore`.
5. It is cut off with SIGKILL after 30 seconds. Extend the period where possible, or move long runs into durable
   jobs.

</details>

**Next:** [LLMOps: changing a system that is running](06-llmops-rollout.md)

## Further reading

- [uv: using uv in Docker](https://docs.astral.sh/uv/guides/integration/docker/)
- [Render: Blueprint specification](https://render.com/docs/blueprint-spec) and
  [Deploys](https://render.com/docs/deploys)
- [Amazon ECS Express
  Mode](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/express-service-overview.html)
- [Claude Opus 5.6 on Bedrock: model
  card](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-anthropic-claude-opus-5-6.html) and [data
  retention](https://docs.aws.amazon.com/bedrock/latest/userguide/data-retention.html)
- [Geographic cross-Region
  inference](https://docs.aws.amazon.com/bedrock/latest/userguide/geographic-cross-region-inference.html), with the
  IAM policy ours is based on
- [AgentCore Runtime service
  contract](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/runtime-service-contract.html)
