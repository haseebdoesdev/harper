# 3. Set up your environment

## The goal

At the end of this lesson, one command runs every kind of code in the course on your machine:

```bash
uv run pytest tests
```

You will need four things: Git, `uv`, an editor and, optionally, a model provider. Allow 45 minutes. If
a step fails, there is a [troubleshooting table](#troubleshooting) at the end.

## What each tool is for

**Git** downloads the course and records your changes.

**uv** installs Python and Python packages. Python projects suffer from a well-known problem: project A
needs version 1 of a library and project B needs version 2. The solution is a **virtual environment**, a
private folder of packages for each project. `uv` creates that folder, picks the right Python version,
downloads one if necessary, and installs the exact versions recorded in the file `uv.lock`. So your
machine runs the same code that the course was tested with. You do not need to install Python yourself.

**An editor.** Any will do. [Visual Studio Code](https://code.visualstudio.com/) with its Python
extension is a safe choice.

**A model provider** is a company or program that runs the model. You can skip this at first.

## Step 1: open a terminal

- **Windows:** press Start, type `PowerShell`, press Enter. Use PowerShell and not the older "Command
  Prompt". (If you already use WSL, open it and follow the Linux instructions instead.)
- **macOS:** press Cmd+Space, type `Terminal`, press Enter.
- **Linux:** open your terminal application.

## Step 2: install Git

Check whether you already have it:

```bash
git --version
```

If you see a version number, go on. Otherwise:

| System | Install |
|---|---|
| Windows | `winget install --id Git.Git -e`, or the installer from [git-scm.com](https://git-scm.com/downloads) |
| macOS | `xcode-select --install`, and accept the dialog |
| Debian, Ubuntu | `sudo apt install git` |
| Fedora | `sudo dnf install git` |

Close the terminal, open a new one, and check again. Terminals read the list of installed programs only
when they start.

## Step 3: install uv

**Windows (PowerShell):**

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

**macOS and Linux:**

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

These commands download a script and run it. That is convenient, and it is also a reason to check that
the address is right. If you prefer a package manager, use `winget install --id=astral-sh.uv -e` on
Windows or `brew install uv` on a Mac with Homebrew.

Open a new terminal and check:

```bash
uv --version
```

Any recent version is fine. This course was tested with 0.11.

## Step 4: get the course

If you want to save your work on GitHub, click **Fork** on the repository page first and clone your
fork. Otherwise clone the original:

```bash
git clone https://github.com/haseebdoesdev/harper.git AI-ENGINEERING-PREP
cd AI-ENGINEERING-PREP
```

Work on your own branch, so that you can pull updates without conflicts:

```bash
git switch -c my-work
```

On Windows, choose a short path such as `C:\code`, and avoid folders synced by OneDrive. Sync tools lock
files while `uv` is trying to write them.

## Step 5: install the packages

```bash
uv sync
```

This reads `pyproject.toml` and `uv.lock`, downloads Python 3.12 if needed, and creates a `.venv` folder.
The first run takes a minute or two. Later runs take a second.

There is no need to "activate" anything. Put `uv run` in front of a command and it runs inside the
project's environment.

Module 08 needs a few more packages. When you get there, run `uv sync --all-extras`.

## Step 6: check that it works

```bash
uv run pytest tests
```

You should see a row of dots and `passed`, with no failures. These tests cover `aiprep`, the small library
that the course is built on.

Now run a real lab solution:

```bash
uv run python modules/00-orientation/labs/lab01_first_agent/solution.py
```

```text
[offline] no model configured, replaying a scripted one

Plain question: A token is a small chunk of text, often part of a word, that a model reads and writes.

Agent task: I can study 6 hours a week. How long will the agents and RAG topics take me?
  module_hours({'topic': 'agents'}) -> 11
  module_hours({'topic': 'RAG'}) -> 12
  weeks_needed({'total_hours': 23, 'hours_per_week': 6}) -> 4
Answer: Agents and RAG take 23 hours together, so plan on 4 weeks at 6 hours a week.
```

Look at the first line. No model is configured, so the program used a **scripted fake**: a stand-in that
replays prepared answers. The tools really ran, but the "model" was a list of strings. All labs work this
way, so you can take the whole course at no cost.

If you see this output, your environment is ready. The rest of this lesson connects a real model.

## Step 7: choose a model provider

| Option | Cost | You need | Good for |
|---|---|---|---|
| None | free | nothing | all labs and tests |
| Ollama | free | a computer with spare memory | privacy, offline use, unlimited practice |
| OpenAI | pay per use | an account and payment method | experimenting |
| Anthropic | pay per use | an account and payment method | experimenting |

**Our suggestion:** do modules 00 and 01 with none. Then add a paid provider with a small spending limit.
Talking to a capable model teaches things that a script cannot, and coursework costs little: in most labs
one demo run is a few thousand tokens. At December 2026 prices, 5,000 input and 1,000 output tokens cost
4 cents on Claude Opus 5.6 and a tenth of a cent on Claude Haiku 5.5.

A chat subscription such as Claude Pro or ChatGPT Plus is a different product from API access. In general,
the API has its own account settings and its own bill.

### How the course finds your key

Your key goes in a file called `.env` in the root of the course. Create it from the template:

```bash
cp .env.example .env
```

(That works in PowerShell too.) Open `.env` in your editor. Lines starting with `#` are ignored, so remove
the `#` from the lines you want and fill in the value.

### Option A: Anthropic

1. Create an account at [platform.claude.com](https://platform.claude.com). The API has no free tier, and
   the smallest credit purchase is $5 (December 2026).
2. Create an API key in the console, and copy it. It is shown only once.
3. In `.env`:

```bash
ANTHROPIC_API_KEY=your-key-here
# The default is claude-opus-5-6. For cheap practice, use the small model:
LLM_MODEL=claude-haiku-5-5
```

### Option B: OpenAI

1. Create an account and add a payment method.
2. Create a key at [platform.openai.com/api-keys](https://platform.openai.com/api-keys).
3. In `.env`:

```bash
OPENAI_API_KEY=your-key-here
# The default is gpt-5.4-mini. To use another model, set LLM_MODEL.
```

If both keys are set, the course uses Anthropic. Set `LLM_PROVIDER=openai` to change that. When you switch
provider, remember to change or remove `LLM_MODEL` as well.

### Option C: Ollama, on your own computer

[Ollama](https://ollama.com/download) downloads open models and runs them locally.

1. Install it from [ollama.com/download](https://ollama.com/download) and start it.
2. Download a model that supports tools:

```bash
ollama pull qwen3
```

3. In `.env`:

```bash
LLM_PROVIDER=ollama
LLM_MODEL=qwen3
```

The default `qwen3` is a 5.2 GB download, and the model has to fit in memory with room to spare: 16 GB of
RAM is comfortable. On a smaller machine use `qwen3:1.7b` (1.4 GB) or `qwen3:0.6b` (523 MB), and set
`LLM_MODEL` to match. Small models are noticeably worse at following instructions and choosing tools. If a
lab behaves strangely with one, check whether it passes its tests before you doubt your code. Without a
graphics card, expect replies to take many seconds.

### Test the connection

```bash
uv run python -c "from aiprep import get_llm; print(get_llm().complete('Say hello in one sentence.').text)"
```

With a provider configured, you get a greeting from the model. Without one, you get
`RuntimeError: No model configured. Copy .env.example to .env and add a key.` That is correct behaviour:
this command has no script to fall back on.

## Keep your key safe

An API key is a password that spends money. Bots scan public repositories for leaked keys, often within
minutes of a push.

- **Never put a key in code**, in a notebook, or in a chat message. It belongs in `.env`, which this
  repository's `.gitignore` excludes. Check with `git status`: `.env` should not be listed.
- **Set a spending limit** in the provider's billing settings before your first call. A loop with a bug can
  make thousands of calls while you eat lunch.
- **If a key leaks, revoke it at once** in the console and create a new one. Deleting the commit does not
  help, because the key stays in the history and in every copy.

The test suite blanks out your keys while it runs, so `pytest` never spends money. Only running a script
directly (`uv run python ...`) can.

## Daily use

```bash
# Run your version of a lab
uv run python modules/00-orientation/labs/lab01_first_agent/starter.py

# Test your version
uv run pytest modules/00-orientation/labs/lab01_first_agent

# Test only step 2, and stop at the first failure
uv run pytest modules/00-orientation/labs/lab01_first_agent -k step2 -x
```

To test the reference solution instead of your own code, set the variable `LAB`:

```bash
# macOS and Linux
LAB=solution uv run pytest modules/00-orientation/labs/lab01_first_agent
```

```powershell
# Windows PowerShell. The second line switches back to your own code.
$env:LAB = "solution"; uv run pytest modules/00-orientation/labs/lab01_first_agent
Remove-Item Env:LAB
```

In VS Code, run **Python: Select Interpreter** from the command palette and choose the one inside `.venv`,
or the editor will underline every import.

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `uv: command not found`, or "not recognized" | the terminal started before the install | open a new terminal |
| `ModuleNotFoundError: No module named 'aiprep'` | you ran `python` and not `uv run python` | put `uv run` in front |
| `No module named 'pytest'` or similar | packages not installed, or wrong folder | `cd` to the course root, then `uv sync` |
| Every test fails with `NotImplementedError` | nothing is wrong: the starter is not written yet | do the lab |
| `[offline] no model configured`, although you set a key | `.env` is misnamed, still has the `#`, or is in another folder | it must be called exactly `.env`, in the course root. On Windows, check that it is not `.env.txt` |
| 401 or "authentication" error | the key is wrong, revoked or incomplete | copy it again, without quotes or spaces |
| 404 "model not found" | `LLM_MODEL` belongs to a different provider | remove `LLM_MODEL` or correct it |
| 429, or a billing error | no credit, or too many requests | add credit, wait, or use a smaller model |
| `Connection refused` on port 11434 | Ollama is not running | start the Ollama app, or run `ollama serve` |
| Certificate errors on a company network | a proxy re-signs traffic | set `UV_SYSTEM_CERTS=1`, or ask IT for the certificate settings |

If none of these fits, read the *last* line of the error first. Python prints the actual problem at the
bottom and the path that led there above it.

## What not to bother with yet

You do not need Docker, a cloud account, CUDA, a vector database or a framework. Each is introduced in the
module that needs it. Installing them now only adds ways to be stuck.

## Check yourself

1. What does `uv.lock` give you that `pyproject.toml` alone does not?
2. You run a lab and see `[offline] no model configured`, but you did add a key. Name two things to check.
3. You accidentally committed `.env` and pushed it. You then deleted the file and pushed again. Are you
   safe?
4. Will `uv run pytest` on a lab cost you money if a real key is configured?

<details>
<summary>Answers</summary>

1. Exact versions of every package, including indirect ones. `pyproject.toml` says "at least 2.0"; the lock
   file says precisely which one, so everybody gets the same environment.
2. That the file is named `.env` and sits in the course root, and that the line is not still commented out
   with `#`. You could also check for an empty value.
3. No. The key is still in the Git history, and may already have been copied. Revoke it.
4. No. The test configuration blanks the keys, and labs are tested with a scripted model.

</details>

## Next

[Lesson 4: Your first agent](04-your-first-agent.md)

## Further reading

- [Installing uv](https://docs.astral.sh/uv/getting-started/installation/) and
  [working on projects](https://docs.astral.sh/uv/guides/projects/), Astral.
- [Get started with the Claude API](https://platform.claude.com/docs/en/get-started), Anthropic.
- [OpenAI developer quickstart](https://developers.openai.com/api/docs/quickstart).
- [Ollama quickstart](https://docs.ollama.com/quickstart).
- [Pro Git](https://git-scm.com/book/en/v2), a free book, if Git is new to you.
