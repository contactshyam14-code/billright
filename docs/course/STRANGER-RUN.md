# Stranger run

The builder reported that someone tried BillRight. No tester role, date, version, clean-machine setup, observed steps or resulting changes were supplied. An independent README run cannot be verified from this account. The records below are automated and cannot establish what a person found difficult.

## Independent AI newcomer run · December 20, 2026
**Who:** a separate Claude agent, started with **no project context and no part in building BillRight**. It was given only the GitHub link and told to follow the README exactly, not to read the source code, and to report where a newcomer would get stuck. **It is an AI, not a human stranger.** It cannot show what a person would find confusing; it shows only that the written instructions work as written.

**Where:** a new empty folder on the builder's Windows 11 laptop, with Python 3.12.5, pip 24.2 and git 2.47.1. It used a sparse clone of `shyam-g-final-project` at commit `3b128814`. Nothing was pushed, and no API key or real bill was used.

| README step | Result |
|---|---|
| Sparse clone of the branch and folder | Passed (about 2 s) |
| `python -m venv .venv` | Passed |
| `pip install -e ".[dev]"` | Passed (about 30 s): anthropic 2.23.0, pypdf 7.4.2, pytest 9.2.0, matching the README |
| `pytest -q` | **165 passed.** Claude re-ran this in the agent's checkout and got the same result |
| `billright case data/cases/dev/case-dev-011.json`, answering `d` and `stranger check` | `complete`: B3 $115.08 and B4 $77.00, total $192.08. The G1 decision was **defer**, and no outbox letter was created (Claude checked the trace and the empty outbox) |
| `billright ui --no-browser`, then fetch the home page | HTTP 200, "Is your medical bill right?". Server stopped afterwards |

**Where it hesitated** (none of these stopped it):
- The README didn't say that the defer reason is asked for on a **second** prompt.
- The README didn't mention `--no-browser`, or how to stop the web server.

**What changed:** both points were added to the README on 2026-12-20. The newer library versions it installed already matched the README. Total time was about 1.5 minutes.

## Tester output for the updated build · December 19, 2026

**Tester** · Codex, automated checks on Windows with a new Python 3.12.5 environment. The proposed changes were applied to a temporary branch checkout. No real bills were used.

| Step | Actual result |
|---|---|
| Install and run tests | Dependencies passed `pip check`. [165 tests passed](../../evidence/update/tests.txt). |
| Run synthetic case 011 | [Ten steps](../../evidence/update/case-011.txt). B3 was $115.08 above the insurer’s share. B4 had no match. The two charges in question totaled $192.08. |
| Exercise G1 | [Scripted deferral](../../evidence/update/web-trace.jsonl). The decision was recorded without creating an outbox letter. |
| Try incomplete and conflicting inputs | Both showed [Review required](../../evidence/update/review.png). Direct requests for a letter were refused. |

**What changed** · The earlier tests covered the decision record but missed conflicting statements on the results page. Codex added browser-facing regression checks and a printed-total input. The [reproduction commands](../../evidence/update/README.md) separate these product findings from any unverified tester experience. A personal fallback run by the builder is also undocumented.

## Codex clean clone · December 19, 2026

Codex cloned the published branch into a new temporary directory on the builder’s Windows computer, installed the package in a fresh environment, ran all 123 tests and deferred a synthetic letter. The [commands, results and limitations](../../evidence/rehearsal/README.md) are separate from any human run. The README now names the branch and path, gives direct commands that avoid PowerShell activation restrictions, and explains the expected $192.08 result.

## Fresh-clone rehearsal (2026-12-17) — by Claude, which is NOT a stranger
Claude wrote most of BillRight, so this run cannot count as the stranger run. It was a rehearsal to find README problems before a real stranger tries it.

- **Where:** a fresh `git clone` of the repository into an empty folder, on the builder's laptop (Windows 11, Python 3.12.5, PowerShell 5.1).
- **How:** the README's steps were followed **verbatim**, in order, then the own-bill guide, then the web app.

| Step (as the README said at the time) | What happened |
|---|---|
| `cd final-project` | Worked, but only because the clone's root was already the current folder. The README never said how to get the code or where this folder is in the course repository |
| `python -m venv .venv` | Worked |
| `.venv\Scripts\Activate.ps1` | Worked **only because this machine allows scripts** (LocalMachine policy `Unrestricted`). A default Windows install often blocks this with "running scripts is disabled". The README had no workaround and no macOS/Linux line |
| `pip install -e ".[dev]"` | Worked. pip's "new version available" notice appeared **in red as an error** in PowerShell 5.1, which could alarm a newcomer |
| `pytest -q` | `123 passed` |
| `billright case data/cases/dev/case-dev-011.json`, answering `a` | Result `complete`, the approval screen shown, and the letter written to `outbox/` |
| Own-bill guide: create `my-bills/`, copy the template, run `billright mine` on it **before filling it in** | `refused_bad_template (no bill rows found)`, which is correct but terse |
| `billright mine` on the synthetic sample, answering `d` | `complete`: duplicate B3 $61.28 and possible surprise bill B7 $92.20. `git status` does not show `my-bills/` |
| `billright ui --no-browser`, then fetch the home page | HTTP 200, home page rendered |
| Reading the README top to bottom | The web-app section came **before** setup, so `billright ui` would fail for a reader who followed the page in order. The command table still offered a held-out command (it must not be re-run) and a Claude replay (no recordings exist) |

### What was changed after the rehearsal
- **README:** added prerequisites, a clone step and where the folder lives, the execution-policy workaround, the macOS/Linux activation line, and a note that the pip notice is harmless. Moved "The web app" after setup. Marked the held-out command "already run once, don't re-run" and the Claude replay "no recordings exist". Fixed a stale date.
- **`billright/tools.py`:** the empty-template refusal now says what to do ("fill in at least one row with source 'bill' (see templates/OWN-BILL-GUIDE.md)").

### What this rehearsal cannot show
How a person who has never seen the project reads the README; a machine with a different OS, Python version or default script policy; and whether the own-bill guide is clear to someone filling in a real bill. Only the real stranger run can show those.
