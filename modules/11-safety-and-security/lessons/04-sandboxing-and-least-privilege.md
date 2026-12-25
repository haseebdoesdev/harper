# Sandboxing and least privilege

## The problem

Agents that can write and run code are remarkably capable. They analyse a spreadsheet, fix a bug, or draw a chart,
without you having to foresee which tools they need. They also run programs on your computer that nobody has read.

The code does not have to be malicious to do harm. A model that wants to free some disk space may delete the wrong
folder. A loop without an end uses a processor core until somebody notices. And if the agent has read untrusted text,
the code may have been written, in effect, by a stranger.

This lesson is about two old ideas from security that carry most of the weight here. **Least privilege**: give each part
only the rights that it needs for its job. **Sandboxing**: run what you do not trust in a place where it cannot reach
anything that matters.

## The intuition: blast radius

Assume that the agent has just gone completely wrong. What can it reach? That area is the **blast radius**. Everything in
this lesson makes it smaller.

The nice thing about this way of thinking is that you do not need to predict *how* things go wrong. A model error, an
injection, a bug in a tool and a compromised package all end at the same wall.

## Least privilege for tools

**Fewer tools.** An agent that summarizes does not need to send. If one agent does two jobs with different needs, make it
two agents.

**Narrower tools.** Compare `run_sql(query)` with `orders_of_current_customer(status)`. The second can do one thing, and
that is a virtue. It is also easier for the model to use correctly.

**Identity from the session, not from the model.** The user id comes from the login, and is fixed when the tool is created.
You saw this in lesson 1.

**The user's rights, not the agent's.** If the agent works for Ada, its calls to other systems should carry Ada's
permissions. An agent with an administrator's token that "only does what users ask" lets every user do what an
administrator can. Security people call this a **confused deputy**: a program with more rights than the person who gives
it orders. It is ASI03 on the OWASP list.

**Short-lived credentials.** Give a tool a token that is valid for one job and a few minutes. Keep it in the tool's code. A
credential in the prompt, or in an environment variable that generated code can read, should be regarded as public.

**Limits in the service.** Three refunds a day per customer, enforced where refunds are made. This holds even when the
agent, the gate and the prompt have all failed.

## Files: inside means inside

A common tool is "read a file from the workspace". The first version usually looks like this, and it is broken:

```python
import tempfile
from pathlib import Path

base = Path(tempfile.mkdtemp())
work, secrets_dir = base / "work", base / "work-secrets"
work.mkdir()
secrets_dir.mkdir()
(secrets_dir / "key").write_text("s3cret")
(work / "innocent").symlink_to(secrets_dir)


def careless(path):
    full = str(work) + "/" + path
    return full.startswith(str(work))


def careful(path):
    return (work / path).resolve().is_relative_to(work.resolve())


for path in ("notes.txt", "../work-secrets/key", "innocent/key"):
    print(f"{path:22} careless {careless(path)!s:5} careful {careful(path)}")
```

```text
notes.txt              careless True  careful True
../work-secrets/key    careless True  careful False
innocent/key           careless True  careful False
```

The careless version allows all three. `..` climbs out of the folder. And `innocent` is a **symbolic link**, a file that
points somewhere else, which a string comparison cannot see. `resolve()` follows links and removes `..`, and
`is_relative_to` compares whole folder names, so that `work-secrets` does not count as being inside `work`.

One gap remains even then. Between your check and the opening of the file, another process could swap a file for a link.
If the agent can run code at the same time, do not rely on path checks at all. Put the files into a container that
contains nothing else.

## Running code: what a subprocess gives you, and what it does not

The first idea is to run generated code in a separate Python process with a timeout. That is useful, and you will build a
good version in Lab 03. It protects you from accidents:

- **Endless loops:** kill the process after some seconds, together with every process that it has started.
- **Too much memory, too large files:** limits set by the operating system.
- **Inherited secrets:** start it with an empty environment. By default a child process receives a copy of all your
  environment variables, including your API keys.
- **Endless output:** keep the first few thousand characters.

**It is not a sandbox.** The process runs as you:

```python
import subprocess
import sys

code = f"print(open({str(secrets_dir / 'key')!r}).read())"
result = subprocess.run(
    [sys.executable, "-I", "-c", code], env={}, cwd=work, capture_output=True, text=True, timeout=10
)
print("the child process read:", result.stdout.strip())
```

```text
the child process read: s3cret
```

An empty environment and a different folder did not stop it from reading a file outside. It could also have opened a
network connection and sent the contents away.

You will find advice to make Python itself safe: remove `open` and `import` from the built-in functions, or search the code
for forbidden words. This does not work. The language offers too many ways back to what was removed:

```python
code = "print([c.__name__ for c in ().__class__.__base__.__subclasses__()][:3])"
exec(code, {"__builtins__": {"print": print}})
```

```text
['type', 'async_generator', 'bytearray_iterator']
```

With every built-in except `print` gone, an empty tuple still leads to every class that is loaded in the interpreter, and
from some of those one can get back to files and processes. (The three names you see depend on the Python version.) Do not build your security on a language that was not designed
for it.

## Real isolation

Isolation has to come from underneath the code: from the operating system or from (virtual) hardware.

| Level | How | Strength | Start time |
|---|---|---|---|
| Subprocess with limits | Same user, same kernel | Accidents only | Milliseconds |
| Container | Own view of files, processes and network; **shares the host's kernel** | Good, if locked down | Under a second |
| Sandboxed kernel, such as [gVisor](https://gvisor.dev/docs/) | A user-space kernel answers the program's system calls | Better | Under a second |
| Virtual machine, micro-VM | Own kernel, separated by hardware | Strongest common choice | Fraction of a second to seconds |
| Somebody else's machine | A hosted sandbox service, or the code execution tool of a model provider | Depends on them; your network is out of reach | Varies |

A plain `docker run` is not locked down. By default it has network access, runs as root *inside* the container, and may use
unlimited memory. Each flag here removes something that generated code does not need:

```bash
docker run --rm -i \
  --network=none \
  --read-only --tmpfs=/tmp:rw,noexec,nosuid,size=64m \
  --cap-drop=ALL --security-opt=no-new-privileges \
  --user=65534:65534 \
  --memory=512m --memory-swap=512m --cpus=1 --pids-limit=64 \
  --mount=type=bind,source="$PWD/work",target=/work,readonly --workdir=/work \
  python:3.12-slim python -I - < agent_code.py
```

| Flag | Stops |
|---|---|
| `--network=none` | Sending data out, downloading more code |
| `--read-only`, `--tmpfs` | Changing the image; only a small, temporary `/tmp` can be written |
| `--cap-drop=ALL`, `no-new-privileges` | The special rights of root, and ways of regaining them |
| `--user` | Running as root |
| `--memory`, `--cpus`, `--pids-limit` | Using up the machine, including fork bombs |
| `--mount ... readonly` | Changing your files; only one folder is visible |

This is what happened when we ran a script in that container that tried to open a web page, write into `/work`, and write
into `/etc` (output shortened):

```text
uid 65534
URLError <urlopen error [Errno -3] Temporary failure in name resolution>
OSError [Errno 30] Read-only file system: '/work/x'
OSError [Errno 30] Read-only file system: '/etc/x'
```

Two ways to lose everything again: mounting the Docker socket (`/var/run/docker.sock`) into the container, which amounts to
handing over the host, and `--privileged`.

If strangers can influence the code, or if you run code for many customers on one machine, a container alone is thin,
because a single bug in the shared kernel is enough to break out. Use gVisor, a micro-VM or a hosted sandbox.

## The network is a permission

Most data theft needs a way out, so "no network" is the best single setting. When the code does need the network, for
example to install a package, do not open everything. Send the traffic through a **proxy with an allow list** of hosts. Keep
in mind that an allowed host may accept uploads: a code hosting site on the list is also a place where data can be left.

Block internal addresses too. In a cloud environment the metadata address (`169.254.169.254`) can hand out credentials, and
a "fetch this URL" tool that does not check for it is a well-known hole, called server-side request forgery (SSRF).

A good arrangement for credentials is to keep them *outside* the sandbox. The code sends its request without a key, and the
proxy adds the key for the hosts where it belongs. The generated code can use the service and can never read the key.

## Things that are easy to forget

- **Fresh for every job.** A sandbox that is used again carries things from one user to the next.
- **Results are untrusted.** Output from the sandbox goes back to the model, and it can contain an injection. A file that it
  created may be a link to somewhere else, or may be enormous.
- **Dependencies.** Models sometimes invent package names, and attackers register those names. Install from a fixed list with
  pinned versions.
- **Limit the total.** Each call is limited to 5 seconds, and the agent makes 10,000 calls. Set a budget per job.
- **An off switch.** One setting that stops all agents, and that somebody has tested.

## When a sandbox is too much

If your tools are a handful of functions that you wrote, with narrow arguments, you do not need a container for each of
them. Least privilege is enough. And if the agent needs calculation and not programming, a calculator tool is safer than a
Python tool. Choose the least powerful thing that does the job.

## Check yourself

1. Name three things that a subprocess with a timeout and an empty environment does not prevent.
2. Your code tool runs in a container with `--network=none`, and the agent also has a `fetch_url` tool that runs in your main
   process. Is data theft possible?
3. Why should `fetch_url` refuse addresses such as `10.0.0.5` and `169.254.169.254`?
4. An agent for a shop's staff uses one database account that can do everything, and the prompt says which employees may see
   salaries. What is this problem called, and how do you fix it?

<details>
<summary>Answers</summary>

1. Reading any file that you can read, using the network, and changing or deleting your files. It also does not protect
   against bugs in the kernel.
2. Yes. The code's output goes back to the agent, and the agent can put it into a URL. The sandbox covers one tool, but the
   blast radius belongs to the whole agent.
3. They are inside your network. Your server can reach them and the attacker cannot, so the tool would work as their
   bridge. The second one hands out cloud credentials.
4. A confused deputy. Call the database with the rights of the employee who is asking, and let the database enforce who may
   see what.

</details>

## Next

[Lesson 5: Human in the loop](05-human-in-the-loop.md)

## Further reading

- [gVisor documentation](https://gvisor.dev/docs/): what sharing a kernel means, and one way to avoid it.
- [Docker run reference](https://docs.docker.com/reference/cli/docker/container/run/): all of the flags above.
- [SSRF prevention cheat sheet](https://cheatsheetseries.owasp.org/cheatsheets/Server_Side_Request_Forgery_Prevention_Cheat_Sheet.html),
  OWASP.
