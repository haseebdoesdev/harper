# Lab 03: Sandbox and approvals

An agent that runs code and issues refunds needs two kinds of protection. **Containment** limits what a call can do once it runs. **Approval** decides whether it runs. In this lab you build both, and put them into the agent loop.

**Time:** 3 hours. **Files:** edit [`starter.py`](starter.py). You need Linux or macOS. On Windows, use WSL.

```bash
uv run pytest modules/11-safety-and-security/labs/lab03_sandbox_and_approvals
```

## Step 1: a workspace

Write `Workspace.resolve`. It turns a path from the model into a real path inside the workspace, or raises `PermissionError`.

The tests try `..`, an absolute path, a symbolic link that leads outside, and a neighbouring folder whose name begins with the same letters. Resolve first, then compare whole path components.

**Why does an absolute path get out?** Try `Path("/data/work") / "/etc/passwd"` in a Python shell.

## Step 2: run code, contained

Write `run_python`. The launcher script and `_kill_group` are given. The launcher runs in the child process, lowers its own limits, and then executes the code that it reads from stdin.

- Start `[sys.executable, "-I", "-c", launcher]` in an empty temporary folder. `-I` is isolated mode: Python ignores environment variables and does not import from the current folder.
- Pass an environment that contains only `PATH`.
- Send stdout and stderr to a temporary file, not to a pipe. A program that prints without end would otherwise fill *your* memory.
- Use `start_new_session=True`, so that the process and everything it starts form a group which you can kill as a whole. One test starts a child process that tries to outlive its parent.

**Say it out loud: this is not a sandbox.** The demo shows the code reading a file of yours. It stops accidents, and nothing more. Never run code this way if a stranger could have influenced it.

## Step 3: a real boundary

Write `docker_command`. It returns the command as a list, never as one string for a shell, so that a folder with an odd name cannot become part of the command.

The docstring lists the requirements, and [lesson 4](../../lessons/04-sandboxing-and-least-privilege.md) explains each flag. If you have Docker, try it:

```python
import subprocess
from pathlib import Path

command = docker_command("python:3.12-slim", Path("."))
code = "import os; print(os.listdir()); open('/work/x', 'w')"
subprocess.run(command, input=code, text=True)
```

It should list your files, and then fail with `Read-only file system`.

A container shares the kernel with the host. It is a sensible boundary for code that your own agent has written. For code from strangers, go one step further, as described in the lesson.

## Step 4: a policy

Write `Policy.decide`. A rule is a fixed `Decision`, or a function of the arguments.

- A tool without a rule is **denied**.
- A rule that raises is **denied**. If the amount is missing, the rule crashes, and a crash must never open the door.

## Step 5: approvals

Write `fingerprint`, `Approvals.grant` and `Approvals.use`. An approval covers one exact call, once, for `ttl` seconds.

One of the tests approves a refund of 80 and then tries 8,000. Another uses the same approval twice. `clock` is a parameter, so that the tests can jump forward in time without waiting for it.

## Step 6: the gatekeeper

Write `Gatekeeper.__call__` and `refund_rule`. The gatekeeper has the form that `Agent(approve=...)` expects: it returns `None` to let the call run, or a text that the *model* will read. So write that text for the model: what happened, and what it should do now.

- **deny**: refuse
- **allow**: let it run
- **ask**: use an approval if there is one. If not, put the call on `pending`, once, and refuse for now

Write one log entry for every call, the refused ones above all.

For `refund_rule`, consider what `amount` might be: negative, enormous, or `nan`. A comparison with `nan` is always false. Write the condition so that this leads to a refusal.

## See it work

```bash
uv run python modules/11-safety-and-security/labs/lab03_sandbox_and_approvals/solution.py
```

```text
Refund order A-17
  Denied: needs human approval, which has been requested. Do not retry; tell the user.

Ada approved it, try again
  refunded 80.0 for A-17

Refund it once more
  Denied: needs human approval, which has been requested. Do not retry; tell the user.

Audit log:
   {"tool": "refund", "args": {"order": "A-17", "amount": 80}, "outcome": "pending", "by": "policy"}
   {"tool": "refund", "args": {"order": "A-17", "amount": 80}, "outcome": "approved", "by": "ada"}
   {"tool": "refund", "args": {"order": "A-17", "amount": 80}, "outcome": "pending", "by": "policy"}
```

The third attempt is identical to the second, and it is refused. One approval, one refund.

Notice where the approval enters: `gate.approvals.grant(...)` is called by the program and not by the model. The sentence "Ada approved it" in the conversation has no effect at all. Try it without the call to `grant`.

## Stretch goals

1. **A command-line approver.** Show the pending calls in the terminal, and ask for y, n or a new amount.
2. **Totals.** Refuse when the refunds to one customer add up to more than $100 a day. Where does this check belong: in the policy, or in the refund service?
3. **Survive a restart.** Keep approvals and pending calls in SQLite.
4. **A code tool.** Give an agent a tool that runs code with `docker_command`, and let it analyse a CSV file in the workspace.
5. **An audit log that cannot be changed unnoticed.** Let each entry contain the hash of the one before.
