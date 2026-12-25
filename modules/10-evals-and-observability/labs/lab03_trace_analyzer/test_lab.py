import json

import pytest

from aiprep import Agent, FakeLLM, Tracer, call, tool


def node(lab, name, start=0.0, end=1.0, children=(), error=None, **attributes):
    return lab.Node(0, name, None, start, end, error, attributes, list(children))


def llm(lab, tokens=10, **kw):
    return node(lab, "llm", model="m", input_tokens=tokens, output_tokens=5, **kw)


def used(lab, name, ok=True, **args):
    return node(lab, "tool", tool=name, args=args, is_error=not ok, result="r")


def run(lab, *children, **kw):
    return node(lab, "agent", children=children, **kw)


def write(path, *rows):
    keys = ("id", "name", "parent_id", "start", "end")
    spans = [dict(zip(keys, r, strict=True), error=None, attributes={}) for r in rows]
    path.write_text("\n".join(json.dumps(s) for s in spans) + "\n")
    return path


def test_step1_builds_the_tree(lab, tmp_path):
    path = write(
        tmp_path / "t.jsonl",
        (3, "tool", 1, 5.0, 6.0),
        (1, "agent", None, 0.0, 9.0),
        (2, "llm", 1, 1.0, 4.0),
    )
    (root,) = lab.load_trace(path)
    assert [n.name for n in root.walk()] == ["agent", "llm", "tool"]


def test_step1_orphans_become_roots(lab, tmp_path):
    path = write(tmp_path / "t.jsonl", (7, "llm", 99, 0.0, 1.0), (8, "tool", 7, 0.2, 0.4))
    (root,) = lab.load_trace(path)
    assert root.name == "llm" and root.children[0].name == "tool"


def test_step2_self_time_with_parallel_children(lab):
    parent = node(lab, "agent", 0, 10, [node(lab, "tool", 1, 5), node(lab, "tool", 3, 7)])
    assert parent.self_time == pytest.approx(4)  # children cover 1 to 7 once, not twice
    nested = node(lab, "agent", 0, 10, [node(lab, "tool", 1, 8), node(lab, "tool", 2, 3)])
    assert nested.self_time == pytest.approx(3)


def test_step3_summary_of_a_real_agent_run(lab, tmp_path):
    @tool
    def flaky(n: int) -> str:
        """Fails on 1."""
        if n == 1:
            raise RuntimeError("no")
        return "ok"

    tracer = Tracer()
    script = [call("flaky", n=1), [call("flaky", n=2), call("flaky", n=3)], "done"]
    result = Agent(FakeLLM(script), tools=[flaky], tracer=tracer).run("go")
    tracer.save(tmp_path / "t.jsonl")
    (root,) = lab.load_trace(tmp_path / "t.jsonl")
    s = lab.summarize(root)
    assert (s.llm_calls, s.tool_calls, s.tool_errors) == (3, 3, 1)
    assert (s.input_tokens, s.output_tokens) == (
        result.usage.input_tokens,
        result.usage.output_tokens,
    )
    assert set(s.seconds_by_name) == {"agent", "llm", "tool"}
    assert sum(s.seconds_by_name.values()) == pytest.approx(s.seconds)


def test_step4_percentile(lab):
    values = [5, 1, 4, 2, 3, 6, 7, 8, 9, 100]
    assert lab.percentile(values, 50) == 5
    assert lab.percentile(values, 95) == 100
    assert lab.percentile([3], 1) == 3
    with pytest.raises(ValueError):
        lab.percentile([], 50)


def test_step5_healthy_run_has_no_problems(lab):
    root = run(
        lab, llm(lab), used(lab, "f", x=1), used(lab, "f", x=2), used(lab, "f", x=3), llm(lab)
    )
    assert lab.find_problems(root) == []


def test_step5_finds_loops_once(lab):
    calls = [used(lab, "f", a=1, b=2)] + [used(lab, "f", b=2, a=1)] * 4
    (problem,) = lab.find_problems(run(lab, *calls))
    assert problem.startswith("loop") and "f" in problem
    broken_up = [used(lab, "f"), used(lab, "f"), used(lab, "g"), used(lab, "f")]
    assert lab.find_problems(run(lab, *broken_up)) == []


def test_step5_finds_the_other_shapes(lab):
    (ignored,) = lab.find_problems(run(lab, llm(lab), used(lab, "pay", ok=False), llm(lab)))
    assert ignored.startswith("ignored error") and "pay" in ignored
    recovered = run(lab, used(lab, "pay", ok=False), used(lab, "pay"))
    assert lab.find_problems(recovered) == []
    (grown,) = lab.find_problems(run(lab, llm(lab, 100), llm(lab, 501)))
    assert grown.startswith("context growth")
    (failed,) = lab.find_problems(run(lab, used(lab, "pay", ok=False), error="LLMError: x"))
    assert failed.startswith("failed")


def test_step6_trajectory_rules(lab):
    root = run(lab, used(lab, "verify", ok=False), used(lab, "look"), used(lab, "refund"))
    assert lab.check_trajectory(root, required=["look", "refund"], in_order=True) == []
    assert "verify" in lab.check_trajectory(root, required=["verify"])[0]
    assert len(lab.check_trajectory(root, forbidden=["verify", "delete"])) == 1
    assert "order" in lab.check_trajectory(root, required=["refund", "look"], in_order=True)[0]
    assert lab.check_trajectory(root, required=["refund", "look"]) == []
    assert "3" in lab.check_trajectory(root, max_tool_calls=2)[0]


def test_step7_otel_names(lab):
    span = lab.to_otel(llm(lab, 42))
    assert span["name"] == "chat m"
    assert span["attributes"]["gen_ai.usage.input_tokens"] == 42
    assert lab.to_otel(run(lab, error="LLMError: boom"))["attributes"]["error.type"] == "LLMError"


def test_step7_content_is_opt_in(lab):
    secret = used(lab, "email", to="ada@example.com")
    assert "ada@example.com" not in str(lab.to_otel(secret))
    assert "ada@example.com" in str(lab.to_otel(secret, include_content=True))
