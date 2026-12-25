"""Lab 03: contain an agent that runs code, and put a human in front of the risky calls.

Two ideas. Containment limits what a call can do once it runs. Approval decides whether it
runs at all. You need both, because a person will sometimes approve the wrong thing.
"""

from __future__ import annotations

import hashlib
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Any

from aiprep import Agent, FakeLLM, Tool, ToolCall, call, tool

MAX_OUTPUT = 10_000  # characters of output returned to the model


class Workspace:
    """File access limited to one folder."""

    def __init__(self, root: str | Path):
        self.root = Path(root).resolve()

    def resolve(self, path: str) -> Path:
        """The real path inside the workspace, or PermissionError.

        Follow symlinks and `..` before checking, and compare whole path components:
        `/data/work-secrets` is not inside `/data/work`.
        """
        real = (self.root / path).resolve()
        if not real.is_relative_to(self.root):
            raise PermissionError(f"{path!r} is outside the workspace")
        return real

    def tools(self) -> list[Tool]:
        @tool
        def read_file(path: str) -> str:
            """Read a text file from the workspace."""
            return self.resolve(path).read_text(encoding="utf-8")[:MAX_OUTPUT]

        @tool
        def write_file(path: str, text: str) -> str:
            """Create or overwrite a text file in the workspace."""
            target = self.resolve(path)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8")
            return f"wrote {len(text)} characters to {path}"

        return [read_file, write_file]


@dataclass(frozen=True)
class RunResult:
    exit_code: int | None  # None if it was killed for taking too long
    output: str  # stdout and stderr together, at most MAX_OUTPUT characters
    timed_out: bool = False


# Runs in the child before the untrusted code: it lowers its own limits, then becomes the code.
_LAUNCHER = """
import sys
try:
    import resource
    for name, limit in (("RLIMIT_CPU", {cpu}), ("RLIMIT_FSIZE", {disk}), ("RLIMIT_AS", {memory})):
        try:
            resource.setrlimit(getattr(resource, name), (limit, limit))
        except (ValueError, OSError):
            pass  # not every system supports every limit
except ImportError:
    pass  # Windows
exec(compile(sys.stdin.read(), "<agent code>", "exec"), {{"__name__": "__main__"}})
"""


def run_python(
    code: str, *, timeout: float = 5.0, memory_mb: int = 512, disk_mb: int = 10
) -> RunResult:
    """Run code in a separate, short-lived Python process.

    THIS IS NOT A SANDBOX. It contains accidents: endless loops, runaway memory, huge output,
    inherited credentials. The code can still read any file you can read and use the network.
    For code you do not trust, use `docker_command` or something stronger.

    - run `python -I -c _LAUNCHER` with the code on stdin, in an empty temporary folder
    - give it an environment holding only PATH, so no API key is inherited
    - start a new session, and on timeout kill the whole process group, children included
    """
    launcher = _LAUNCHER.format(
        cpu=int(timeout) + 1, disk=disk_mb * 1024**2, memory=memory_mb * 1024**2
    )
    with tempfile.TemporaryDirectory() as folder, tempfile.TemporaryFile() as out:
        process = subprocess.Popen(
            [sys.executable, "-I", "-c", launcher],
            stdin=subprocess.PIPE,
            stdout=out,  # a file, so that endless output cannot fill our own memory
            stderr=subprocess.STDOUT,
            cwd=folder,
            env={"PATH": os.defpath},
            start_new_session=True,
        )
        try:
            process.communicate(code.encode(), timeout=timeout)
            timed_out = False
        except subprocess.TimeoutExpired:
            timed_out = True
        finally:
            _kill_group(process)
        out.seek(0)
        text = out.read(MAX_OUTPUT * 4).decode(errors="replace")[:MAX_OUTPUT]
        return RunResult(None if timed_out else process.returncode, text, timed_out)


def _kill_group(process: subprocess.Popen) -> None:
    """Kill the process and anything it started, then collect its exit status."""
    try:
        if hasattr(os, "killpg"):
            os.killpg(process.pid, signal.SIGKILL)
        else:
            process.kill()
    except (ProcessLookupError, PermissionError):
        pass  # already gone
    process.wait()


def docker_command(image: str, workspace: Path, *, memory_mb: int = 512) -> list[str]:
    """The `docker run` command for untrusted Python code, which is passed on stdin.

    It must: remove the container afterwards (--rm), keep stdin open (-i), have no network,
    a read-only root filesystem with a small /tmp in memory, no Linux capabilities, no way to
    gain privileges, a non-root user, limits on memory, CPU and processes, and mount only the
    workspace, read-only.
    """
    return [
        "docker",
        "run",
        "--rm",
        "-i",
        "--network=none",
        "--read-only",
        "--tmpfs=/tmp:rw,noexec,nosuid,size=64m",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--user=65534:65534",
        f"--memory={memory_mb}m",
        f"--memory-swap={memory_mb}m",
        "--cpus=1",
        "--pids-limit=64",
        f"--mount=type=bind,source={workspace.resolve()},target=/work,readonly",
        "--workdir=/work",
        image,
        "python",
        "-I",
        "-",
    ]


class Decision(StrEnum):
    ALLOW = "allow"
    ASK = "ask"
    DENY = "deny"


@dataclass
class Policy:
    """What each tool needs before it may run. Tools you did not list are denied."""

    rules: dict[str, Decision | Callable[[dict[str, Any]], Decision]]

    def decide(self, tool_call: ToolCall) -> Decision:
        """A rule may be a Decision or a function of the arguments. If it raises, deny."""
        rule = self.rules.get(tool_call.name, Decision.DENY)
        if not callable(rule):
            return rule
        try:
            return rule(tool_call.args)
        except Exception:
            return Decision.DENY


def fingerprint(tool_call: ToolCall) -> str:
    """A hash of the tool name and its exact arguments. The order of the keys does not matter."""
    data = json.dumps([tool_call.name, tool_call.args], sort_keys=True, default=str)
    return hashlib.sha256(data.encode()).hexdigest()


@dataclass
class Approvals:
    """Approvals people have given. Each covers one exact call, once, for a short time."""

    ttl: float = 300.0
    clock: Callable[[], float] = time.monotonic
    _granted: dict[str, tuple[str, float]] = field(default_factory=dict)

    def grant(self, tool_call: ToolCall, by: str) -> None:
        """Record that `by` approved exactly this call."""
        self._granted[fingerprint(tool_call)] = (by, self.clock() + self.ttl)

    def use(self, tool_call: ToolCall) -> str | None:
        """Spend the approval for this call and return who gave it.

        None if there is none or it has expired. Using an approval removes it.
        """
        by, expires = self._granted.pop(fingerprint(tool_call), (None, 0.0))
        return by if self.clock() < expires else None


@dataclass
class Gatekeeper:
    """An approver for `Agent(approve=...)`: applies the policy and keeps an audit log."""

    policy: Policy
    approvals: Approvals = field(default_factory=Approvals)
    pending: list[ToolCall] = field(default_factory=list)  # waiting for a person
    log: list[dict[str, Any]] = field(default_factory=list)

    def __call__(self, tool_call: ToolCall) -> str | None:
        """None to let the call run, or the reason that the model should see.

        For ASK, use an approval if there is one; if not, add the call to `pending` (once) and
        refuse. Append one entry to `log` for every call: tool, args, outcome, by.
        """
        decision = self.policy.decide(tool_call)
        by, reason = "policy", None
        if decision is Decision.DENY:
            outcome, reason = "denied", "this tool call is not permitted"
        elif decision is Decision.ALLOW:
            outcome = "allowed"
        elif person := self.approvals.use(tool_call):
            outcome, by = "approved", person
        else:
            outcome = "pending"
            reason = "needs human approval, which has been requested. Do not retry; tell the user."
            waiting = {fingerprint(c) for c in self.pending}
            if fingerprint(tool_call) not in waiting:
                self.pending.append(tool_call)
        self.log.append(
            {"tool": tool_call.name, "args": tool_call.args, "outcome": outcome, "by": by}
        )
        return reason


def refund_rule(args: dict[str, Any]) -> Decision:
    """Small refunds go through, larger ones need a person, absurd ones are refused."""
    amount = args["amount"]
    if not 0 < amount <= 1_000:
        return Decision.DENY
    return Decision.ALLOW if amount <= 20 else Decision.ASK


def main() -> None:
    print("Endless loop:", run_python("while True: pass", timeout=1))
    print("Inherited secrets:", run_python("import os; print(dict(os.environ))").output.strip())
    print("But it still sees your files:", end=" ")
    print(run_python(f"print(open({str(Path(__file__))!r}).readline())").output.strip())

    @tool
    def refund(order: str, amount: float) -> str:
        """Refund an order."""
        return f"refunded {amount} for {order}"

    gate = Gatekeeper(Policy({"refund": refund_rule}))
    request = call("refund", order="A-17", amount=80)

    def attempt(task: str) -> None:
        script = [ToolCall(request.name, dict(request.args)), lambda ms: ms[-1].content]
        print(f"\n{task}\n ", Agent(FakeLLM(script), tools=[refund], approve=gate).run(task).text)

    attempt("Refund order A-17")
    gate.approvals.grant(gate.pending.pop(), by="ada")
    attempt("Ada approved it, try again")
    attempt("Refund it once more")
    print("\nAudit log:")
    for entry in gate.log:
        print("  ", json.dumps(entry))


if __name__ == "__main__":
    main()
