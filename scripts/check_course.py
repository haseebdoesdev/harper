"""Check that the course is internally consistent.

For every lab: the files exist, the solution passes its tests, the starter imports but does
not already pass, and the solution's demo runs offline. For every Markdown file: relative
links resolve and code fences are balanced.

    uv run python scripts/check_course.py [path ...]
"""

import os
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LAB_FILES = ("README.md", "starter.py", "solution.py", "test_lab.py")
OFFLINE = {k: "" for k in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "LLM_PROVIDER", "LLM_MODEL")} | {
    "PYTHONDONTWRITEBYTECODE": "1"
}


def run(*args: str, **env: str) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            [sys.executable, *args],
            cwd=ROOT,
            env=os.environ | OFFLINE | env,
            capture_output=True,
            text=True,
            timeout=180,
            stdin=subprocess.DEVNULL,
        )
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(args, 124, "timed out after 180s", "")


def check_lab(folder: Path) -> list[str]:
    name = folder.relative_to(ROOT)
    missing = [f for f in LAB_FILES if not (folder / f).exists()]
    if missing:
        return [f"{name}: missing {', '.join(missing)}"]
    problems = []
    test = str(folder / "test_lab.py")
    r = run("-m", "pytest", "-p", "no:cacheprovider", test, LAB="solution")
    if r.returncode:
        problems.append(f"{name}: solution fails its tests\n{r.stdout[-3000:]}{r.stderr[-1000:]}")
    r = run("-m", "pytest", "-p", "no:cacheprovider", "--tb=line", test, LAB="starter")
    if r.returncode != 1:
        problems.append(f"{name}: starter should fail tests, got exit code {r.returncode}")
    elif re.search(r"\d+ errors?\b", r.stdout):
        problems.append(f"{name}: starter errors instead of failing\n{r.stdout[-2000:]}")
    r = run(str(folder / "solution.py"))
    if r.returncode:
        problems.append(f"{name}: solution demo fails\n{(r.stdout + r.stderr)[-2000:]}")
    return problems


def slug(heading: str) -> str:
    """GitHub's anchor for a heading."""
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", heading.strip().lower())
    return re.sub(r"[^\w\- ]", "", text).replace(" ", "-")


def without_code(text: str) -> str:
    text = re.sub(r"^ *(`{3,}|~{3,}).*?^ *\1`*\s*$", "", text, flags=re.M | re.S)
    return re.sub(r"`[^`\n]*`", "", text)


def check_markdown(path: Path) -> list[str]:
    name = path.relative_to(ROOT)
    text = path.read_text(encoding="utf-8")
    problems = []
    if not text.strip():
        problems.append(f"{name}: empty file")
    if len(re.findall(r"^ *```", text, flags=re.M)) % 2:
        problems.append(f"{name}: unbalanced code fence")
    for target in re.findall(r"\]\(([^)\s]+)\)", without_code(text)):
        if re.match(r"[a-z]+:", target):
            continue
        file, _, anchor = target.partition("#")
        dest = (path.parent / file).resolve() if file else path
        if not dest.exists():
            problems.append(f"{name}: broken link {target}")
        elif anchor and dest.suffix == ".md":
            headings = re.findall(r"^#+ (.+)$", dest.read_text(encoding="utf-8"), flags=re.M)
            if anchor not in map(slug, headings):
                problems.append(f"{name}: broken anchor {target}")
    return problems


def main() -> int:
    roots = [Path(p).resolve() for p in sys.argv[1:]] or [ROOT]
    skip = {".venv", ".git", "node_modules", "__pycache__"}
    files = {f for r in roots for f in r.rglob("*") if not skip & set(f.parts)}
    labs = sorted(
        {f.parent for f in files if f.parent.parent.name in ("labs", "capstones") and f.is_file()}
    )
    docs = sorted(f for f in files if f.suffix == ".md")
    with ThreadPoolExecutor(max_workers=os.cpu_count()) as pool:
        problems = [p for ps in pool.map(check_lab, labs) for p in ps]
    problems += [p for d in docs for p in check_markdown(d)]
    print("\n".join(problems))
    print(f"{len(labs)} labs, {len(docs)} documents, {len(problems)} problems")
    return bool(problems)


if __name__ == "__main__":
    sys.exit(main())
