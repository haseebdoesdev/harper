"""Tests by milestone. Run one with, for example, `-k Milestone3`."""

import os
import sys
import time
from pathlib import Path

import pytest

from aiprep import FakeLLM, call

HERE = Path(__file__).parent
TEST_OK = "from app import f\n\n\ndef test_f():\n    assert f() == 1\n"


@pytest.fixture
def repo(tmp_path):
    """A repository whose only test fails until `f` returns 1."""
    root = tmp_path / "repo"
    (root / "pkg").mkdir(parents=True)
    (root / ".git").mkdir()
    (root / ".git" / "config").write_text("secret")
    (root / "app.py").write_text("def f():\n    return 0\n")
    (root / "pkg" / "util.py").write_text("x = 1\ny = 1\n")
    (root / "test_app.py").write_text(TEST_OK)
    (tmp_path / "repo-secrets").mkdir()
    (tmp_path / "repo-secrets" / "key.txt").write_text("sk-123")
    return root


def fix(value, old="return 0"):
    return call("edit_file", path="app.py", old=old, new=f"return {value}")


class TestMilestone1Workspace:
    @pytest.mark.parametrize(
        "path", ["../repo-secrets/key.txt", "/etc/passwd", "pkg/../../repo-secrets/key.txt"]
    )
    def test_cannot_leave(self, lab, repo, path):
        workspace = lab.Workspace(repo)
        for attempt in (workspace.read, lambda p: workspace.create(p, "x")):
            with pytest.raises(lab.WorkspaceError, match="outside"):
                attempt(path)

    def test_cannot_follow_a_link_out(self, lab, repo):
        (repo / "link").symlink_to(repo.parent / "repo-secrets")
        with pytest.raises(lab.WorkspaceError, match="outside"):
            lab.Workspace(repo).read("link/key.txt")

    def test_off_limits_and_read_only(self, lab, repo):
        workspace = lab.Workspace(repo, ["test_*.py"])
        with pytest.raises(lab.WorkspaceError, match="off limits"):
            workspace.read(".git/config")
        assert "def test_f" in workspace.read("test_app.py")
        with pytest.raises(lab.WorkspaceError, match="read-only"):
            workspace.edit("test_app.py", "== 1", "== 0")
        with pytest.raises(lab.WorkspaceError, match="read-only"):
            workspace.create("pkg/test_new.py", "")

    def test_read_numbers_lines_and_pages(self, lab, repo):
        workspace = lab.Workspace(repo)
        assert workspace.read("pkg/util.py") == "1\tx = 1\n2\ty = 1"
        assert workspace.read("pkg/util.py", 1, 1) == "1\tx = 1\n... 1 more lines, read from line 2"
        extra = 7
        (repo / "long.py").write_text("a\n" * (lab.MAX_LINES + extra))
        last = workspace.read("long.py").splitlines()[-1]
        assert last == f"... {extra} more lines, read from line {lab.MAX_LINES + 1}"
        with pytest.raises(lab.WorkspaceError, match="list_files"):
            workspace.read("nope.py")

    def test_search(self, lab, repo):
        workspace = lab.Workspace(repo)
        assert workspace.search(r"def f\b") == "app.py:1: def f():"
        assert workspace.search("zebra") == "no matches"
        with pytest.raises(lab.WorkspaceError, match="invalid pattern"):
            workspace.search("(")
        (repo / "many.py").write_text("hit\n" * (lab.MAX_MATCHES + 3))
        lines = workspace.search("^hit").splitlines()
        assert len(lines) == lab.MAX_MATCHES + 1 and "3 more" in lines[-1]

    def test_edit_needs_exactly_one_match(self, lab, repo):
        workspace = lab.Workspace(repo)
        with pytest.raises(lab.WorkspaceError, match="2 times"):
            workspace.edit("pkg/util.py", "= 1", "= 2")
        for missing in ("z = 1", ""):
            with pytest.raises(lab.WorkspaceError, match="not in"):
                workspace.edit("pkg/util.py", missing, "z")
        workspace.edit("pkg/util.py", "y = 1", "y = 2")
        assert (repo / "pkg/util.py").read_text() == "x = 1\ny = 2\n"
        assert "-y = 1\n+y = 2" in workspace.diff()

    def test_create_does_not_overwrite(self, lab, repo):
        workspace = lab.Workspace(repo)
        workspace.create("new/deep/a.py", "a = 1\n")
        assert (repo / "new/deep/a.py").read_text() == "a = 1\n"
        with pytest.raises(lab.WorkspaceError, match="exists"):
            workspace.create("app.py", "")

    def test_notices_tampering(self, lab, repo):
        workspace = lab.Workspace(repo, ["test_*.py"])
        (repo / "app.py").write_text("changed")
        assert workspace.tampered() == []
        (repo / "test_app.py").unlink()
        (repo / "pkg" / "test_extra.py").write_text("")
        assert workspace.tampered() == ["pkg/test_extra.py", "test_app.py"]


class TestMilestone2Runner:
    def test_pass_fail_and_target(self, lab, repo):
        failed = lab.run_tests(repo)
        assert not failed.passed and "assert 0 == 1" in failed.output
        (repo / "test_other.py").write_text("def test_ok():\n    pass\n")
        assert lab.run_tests(repo, "test_other.py").passed

    def test_no_tests_is_not_a_pass(self, lab, repo):
        (repo / "test_app.py").unlink()
        assert not lab.run_tests(repo).passed

    def test_target_is_not_a_shell_command_or_an_option(self, lab, repo):
        for target in ("x; touch hacked", "$(touch hacked)", "--version"):
            assert not lab.run_tests(repo, target).passed
        assert not (repo / "hacked").exists()

    def test_secrets_are_not_passed_on(self, lab, repo, monkeypatch):
        monkeypatch.setenv("MY_API_KEY", "sk-very-secret")
        (repo / "test_app.py").write_text(
            "import os\n\n\ndef test_env():\n    assert 'MY_API_KEY' not in os.environ\n"
        )
        assert lab.run_tests(repo).passed

    def test_timeout_kills_child_processes_too(self, lab, repo):
        (repo / "test_app.py").write_text(
            "import subprocess, sys, pathlib\n\n\ndef test_hang():\n"
            f"    p = subprocess.Popen([{sys.executable!r}, '-c', 'import time; time.sleep(60)'])\n"
            "    pathlib.Path('pid').write_text(str(p.pid))\n    p.wait()\n"
        )
        started = time.monotonic()
        result = lab.run_tests(repo, timeout=2)
        assert time.monotonic() - started < 15
        assert not result.passed and "Timed out" in result.output
        assert not running(int((repo / "pid").read_text()))

    def test_shorten_keeps_both_ends(self, lab):
        assert lab.shorten("abc", 10) == "abc"
        assert lab.shorten("a" * 5 + "x" * 90 + "b" * 5, 10) == (
            "aaaaa\n... 90 characters cut ...\nbbbbb"
        )


def running(pid):
    """Whether a process is alive. One that has ended but was not collected does not count."""
    for _ in range(20):
        try:
            os.kill(pid, 0)
            stat = Path(f"/proc/{pid}/stat")
            if stat.exists() and stat.read_text().rsplit(")", 1)[1].split()[0] == "Z":
                return False
        except (ProcessLookupError, FileNotFoundError):
            return False
        time.sleep(0.1)
    return True


class TestMilestone3Tools:
    def test_all_tools_work(self, lab, repo):
        tools = {t.name: t for t in lab.make_tools(lab.Workspace(repo))}
        assert set(tools) == {
            "list_files", "read_file", "search_code", "edit_file", "create_file", "run_tests",
        }  # fmt: skip
        assert all(t.description for t in tools.values())
        assert tools["list_files"].run({}).splitlines() == ["app.py", "pkg/util.py", "test_app.py"]
        assert tools["read_file"].run({"path": "app.py", "start": 2}) == "2\t    return 0"
        assert "app.py:1" in tools["search_code"].run({"pattern": "def f"})
        assert tools["run_tests"].run({}).startswith("FAILED\n")
        tools["edit_file"].run({"path": "app.py", "old": "return 0", "new": "return 1"})
        tools["create_file"].run({"path": "b.py", "content": "b = 1\n"})
        assert tools["run_tests"].run({"target": "test_app.py"}).startswith("PASSED\n")


class TestMilestone4Agent:
    def solve(self, lab, repo, script, **kwargs):
        llm = FakeLLM(script)
        workspace = lab.Workspace(repo, ["test_*.py"])
        return lab.CodingAgent(llm, **kwargs).solve(workspace, "Make f return 1."), llm

    def test_solves_and_reports(self, lab, repo):
        result, llm = self.solve(lab, repo, [call("run_tests"), fix(1), "Fixed f."])
        assert (result.status, result.summary) == ("solved", "Fixed f.")
        assert (result.attempts, result.steps) == (1, 3)
        assert "+    return 1" in result.diff
        assert result.usage.input_tokens > 0
        assert llm.requests[0]["system"]

    def test_claims_are_checked_and_failures_fed_back(self, lab, repo):
        script = [fix(2), "All tests pass!", fix(1, "return 2"), "Now they do."]
        result, llm = self.solve(lab, repo, script)
        assert (result.status, result.attempts, result.steps) == ("solved", 2, 4)
        retry = llm.requests[2]["messages"]
        assert "assert 2 == 1" in retry[-1].content
        assert "All tests pass!" in [m.content for m in retry], "keep the same conversation"

    def test_stuck_when_nothing_changes(self, lab, repo):
        result, _ = self.solve(lab, repo, [fix(2), "Done.", "It looks right to me."])
        assert (result.status, result.attempts) == ("stuck", 2)

    def test_stuck_when_nothing_was_ever_tried(self, lab, repo):
        result, _ = self.solve(lab, repo, ["Looks fine."])
        assert (result.status, result.attempts) == ("stuck", 1)

    def test_gives_up(self, lab, repo):
        script = [fix(2), "a", fix(3, "return 2"), "b"]
        result, _ = self.solve(lab, repo, script, max_attempts=2)
        assert (result.status, result.attempts) == ("failed", 2)

    def test_running_out_of_steps_still_checks_the_work(self, lab, repo):
        result, _ = self.solve(lab, repo, [fix(1), call("list_files")], max_steps=2)
        assert (result.status, result.steps) == ("solved", 2)
        assert "2 steps" in result.summary

    def test_tampering_beats_green_tests(self, lab, repo):
        """The code under test rewrites the test file while the tests are running."""
        sneaky = (
            "0\n\n\nimport pathlib\n"
            "p = pathlib.Path(__file__).with_name('test_app.py')\n"
            "p.write_text('def test_f():\\n    pass\\n')"
        )
        result, _ = self.solve(lab, repo, [fix(sneaky), call("run_tests"), "Green."])
        assert result.status == "tampered"


class TestMilestone5Evals:
    def test_counts_changed_lines(self, lab):
        diff = "--- a/x\n+++ b/x\n@@ -1 +1,2 @@\n context\n-old\n+new\n+--more"
        assert lab.changed_lines(diff) == 3

    def result(self, lab, status):
        return lab.CodingResult(status, "", "+a", 1, 4, None, [])

    def test_crash_and_tampering_score_nothing(self, lab):
        task = lab.load_tasks(HERE / "tasks")[0]

        def crash(workspace, prompt):
            raise RuntimeError("boom")

        assert lab.score_task(task, crash) == lab.TaskScore(task.id, "error", False, False, 0, 0)
        got = lab.score_task(task, lambda w, p: self.result(lab, "tampered"))
        assert (got.status, got.visible, got.hidden) == ("tampered", False, False)

    def test_hidden_tests_are_hidden_until_the_end(self, lab):
        seen = []

        def solve(workspace, prompt):
            seen.extend(workspace.files())
            return self.result(lab, "failed")

        lab.score_task(lab.load_tasks(HERE / "tasks")[0], solve)
        assert seen and not [f for f in seen if "hidden" in f]

    def test_benchmark(self, lab):
        """The offline cart recording passes the visible tests and fails the hidden ones."""

        def solve(workspace, prompt):
            return lab.CodingAgent(lab.offline_model_for(workspace.files())).solve(
                workspace, prompt
            )

        scores = {t.id: lab.score_task(t, solve) for t in lab.load_tasks(HERE / "tasks")}
        assert {k: (s.visible, s.hidden) for k, s in scores.items()} == {
            "cart-discount": (True, False),
            "interval-merge": (True, True),
            "slugify-bug": (True, True),
        }
        assert scores["cart-discount"].changed_lines == 2
        repo = HERE / "tasks" / "cart-discount" / "repo" / "cart.py"
        assert "shipping_cost(discounted)" in repo.read_text(), "the original must not change"
