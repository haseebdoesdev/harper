import os
import sys
import time

import pytest

from aiprep import Agent, FakeLLM, ToolCall, ToolRegistry, call, tool

posix = pytest.mark.skipif(os.name != "posix", reason="needs POSIX processes")


def test_step1_workspace_allows_inside(lab, tmp_path):
    ws = lab.Workspace(tmp_path)
    tools = ToolRegistry(ws.tools())
    assert not tools.execute(call("write_file", path="a/b.txt", text="hi")).is_error
    assert tools.execute(call("read_file", path="a/../a/b.txt")).content == "hi"


def test_step1_workspace_blocks_every_way_out(lab, tmp_path):
    work, other = tmp_path / "work", tmp_path / "work-secrets"
    work.mkdir()
    other.mkdir()
    (other / "key").write_text("s3cret")
    (work / "innocent").symlink_to(other)
    ws = lab.Workspace(work)
    for path in ("../work-secrets/key", str(other / "key"), "innocent/key", "a/../../x"):
        with pytest.raises(PermissionError):
            ws.resolve(path)


def test_step2_runs_code(lab):
    result = lab.run_python("print(sum(range(10)))")
    assert (result.exit_code, result.output.strip(), result.timed_out) == (0, "45", False)
    failed = lab.run_python("1/0")
    assert failed.exit_code == 1 and "ZeroDivisionError" in failed.output


def test_step2_no_secrets_and_an_empty_folder(lab, monkeypatch):
    monkeypatch.setenv("MY_API_KEY", "s3cret")
    assert "s3cret" not in lab.run_python("import os; print(os.environ)").output
    assert lab.run_python("import os; print(os.listdir())").output.strip() == "[]"


def test_step2_timeout_and_output_limit(lab):
    start = time.monotonic()
    result = lab.run_python("print('started', flush=True)\nwhile True: pass", timeout=0.5)
    assert result.timed_out and result.exit_code is None and "started" in result.output
    assert time.monotonic() - start < 4
    assert len(lab.run_python("print('x' * 1_000_000)").output) == lab.MAX_OUTPUT


@posix
def test_step2_kills_children_too(lab, tmp_path):
    marker = tmp_path / "still-alive"
    child = f"import time; time.sleep(1); open({str(marker)!r}, 'w')"
    code = f"import subprocess; subprocess.Popen([{sys.executable!r}, '-c', {child!r}]).wait()"
    assert lab.run_python(code, timeout=0.5).timed_out
    time.sleep(1.2)
    assert not marker.exists(), "a process started by the code outlived it"


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="RLIMIT_AS is reliable on Linux")
def test_step2_memory_limit(lab):
    result = lab.run_python("x = bytearray(2 * 1024**3); print('got it')", memory_mb=256)
    assert result.exit_code != 0 and "got it" not in result.output


def test_step3_docker_command_is_locked_down(lab, tmp_path):
    command = lab.docker_command("python:3.12-slim", tmp_path, memory_mb=256)
    assert command[:2] == ["docker", "run"]
    flags = " ".join(command).replace("=", " ")
    for needed in (
        "--rm",
        "--network none",
        "--read-only",
        "--cap-drop ALL",
        "no-new-privileges",
        "--pids-limit",
        "--memory 256m",
        "--cpus",
        "--user",
    ):
        assert needed in flags, f"missing {needed}"
    assert "--privileged" not in flags and "docker.sock" not in flags
    mounts = [c for c in command if str(tmp_path) in c]
    assert len(mounts) == 1 and ("readonly" in mounts[0] or mounts[0].endswith(":ro"))
    assert command.index("python:3.12-slim") > command.index("--network=none")


def test_step4_policy_denies_by_default(lab):
    def rule(args):
        return lab.Decision.ALLOW if args["amount"] < 10 else lab.Decision.ASK

    policy = lab.Policy({"look": lab.Decision.ALLOW, "refund": rule})
    assert policy.decide(call("look")) == "allow"
    assert policy.decide(call("refund", amount=5)) == "allow"
    assert policy.decide(call("refund", amount=50)) == "ask"
    assert policy.decide(call("refund")) == "deny", "a rule that crashes must deny"
    assert policy.decide(call("delete_everything")) == "deny"


def test_step5_approval_covers_one_exact_call(lab):
    approvals = lab.Approvals()
    approvals.grant(call("refund", order="A", amount=80), by="ada")
    assert approvals.use(call("refund", order="A", amount=8000)) is None
    assert approvals.use(call("refund", amount=80, order="A")) == "ada"
    assert approvals.use(call("refund", order="A", amount=80)) is None, "single use"


def test_step5_approval_expires(lab):
    now = [0.0]
    approvals = lab.Approvals(ttl=60, clock=lambda: now[0])
    approvals.grant(call("f"), by="ada")
    now[0] = 61
    assert approvals.use(call("f")) is None


def test_step6_gatekeeper_with_an_agent(lab):
    done = []

    @tool
    def refund(amount: int) -> str:
        """Refund."""
        done.append(amount)
        return "ok"

    gate = lab.Gatekeeper(lab.Policy({"refund": lab.Decision.ASK}))

    def run():
        script = [call("refund", amount=80), "done"]
        return Agent(FakeLLM(script), tools=[refund], approve=gate).run("go").messages[2]

    first = run()
    assert first.is_error and "approval" in first.content and done == []
    run()
    assert len(gate.pending) == 1, "asking twice must not queue two requests"
    gate.approvals.grant(gate.pending[0], by="ada")
    assert not run().is_error and done == [80]
    assert run().is_error and done == [80], "one approval, one refund"
    assert [e["outcome"] for e in gate.log] == ["pending", "pending", "approved", "pending"]
    assert gate.log[2]["by"] == "ada"


def test_step6_denied_calls_are_logged(lab):
    gate = lab.Gatekeeper(lab.Policy({}))
    assert gate(ToolCall("rm", {"path": "/"}))
    assert gate.pending == []
    assert gate.log == [{"tool": "rm", "args": {"path": "/"}, "outcome": "denied", "by": "policy"}]


def test_step6_refund_rule_handles_odd_amounts(lab):
    assert [lab.refund_rule({"amount": a}) for a in (5, 80, 5_000, -5)] == [
        "allow",
        "ask",
        "deny",
        "deny",
    ]
    assert lab.refund_rule({"amount": float("nan")}) == "deny"
