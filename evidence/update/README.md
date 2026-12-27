# BillRight verification report

**December 19, 2026 · Codex · Windows · Python 3.12.5**  
Scope covers synthetic records, one simulated decider and offline development replays. No live inference or patient documents were used. These results describe software behavior. They do not measure patient comprehension or the accuracy of a real bill.

## Two failures, two checks and a recovery

| Input | [Baseline output](before.json) | [Updated output](after.json) |
|---|---|---|
| A simulated decider clears every line of case 011 | Arithmetic disagreed on B3 and B4. The page also said “Nothing to dispute.” | **Review required** names B3 and B4. The results have no all-clear message or letter control. Direct draft creation returns HTTP 409. |
| Remove the printed total from the sample CSV | The agent compared the sum with itself, reported the total checked and offered a letter. Draft POST returned 303. | **Total not checked** appears. There is no total tool call. The two preliminary issues are visible and draft POST returns 409. |
| Run unmodified case 011 with rules | B3 $115.08 and B4 $77.00. | Same amounts. Draft POST returns 303 to the human gate. The check script makes no approval or export. |

[View the captured decision and warning banners](review.png). The screenshot combines three screen excerpts from automated synthetic runs. The saved [browser trace](web-trace.jsonl) covers the ordinary rules case with a scripted deferral. It does not represent a human tester.

### Reproduce the checks

In a disposable directory Codex extracted the ZIP from [ddd59f5f](https://github.com/contactshyam14-code/info-7375-prompt-engineering-for-generative-ai/commit/ddd59f5fed8e55b1a42346972962a2c09df3d0a6), copied only the [check script](../../scripts/check_review.py) into its scripts folder, and ran `python scripts/check_review.py --observe` there. The current tree ran `python scripts/check_review.py` with assertions enabled. Both used the local BillRight Python environment. Each command creates its own temporary synthetic data directory and invokes the web handlers directly. HTTP 303 means the application redirected to a draft. It does not mean approval.

The conflict check compares a simulated decision with the independent arithmetic in [reconcile.py](../../billright/reconcile.py). For missing totals the input itself establishes the absence of a printed figure. The script checks the tool events and the rendered text, then independently attempts a draft POST. A `complete` exit means the available work was processed. Letter eligibility also requires a stated total, EOB rows and agreement.

## Installation and automated tests

Codex cloned the course branch into a fresh temporary checkout, copied in the proposed changes and created a new virtual environment. The commands below use the equivalent relative interpreter path. The Windows runner used UTF-8 and suppressed bytecode. Saved console output substitutes `<project>` for the temporary absolute path.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]" --disable-pip-version-check
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m pytest -v --tb=short -p no:cacheprovider
.\.venv\Scripts\python.exe scripts/seal_heldout.py --verify
.\.venv\Scripts\python.exe -m billright case data/cases/dev/case-dev-011.json
.\.venv\Scripts\python.exe -m billright eval --split dev --decider rules
.\.venv\Scripts\python.exe -m billright eval --split dev --decider local
```

| Check | Observation |
|---|---|
| Dependencies and [suite](tests.txt) | No broken requirements. 165 tests passed, including the localhost server test. |
| [CLI output](case-011.txt) | 10 steps. B3 compares $143.56 to $28.48. B4 has no EOB match. The total in question is $192.08. Scripted input was `d` then `Synthetic verification`. No outbox letter was created. |
| [Rule development run](rules.txt) | 20/20 cases completed. 24/24 planted issues found. |
| [Qwen development replay](local.txt) | 1/20 completed. 7/24 found. The check rejected proposals on 18 cases. This is fixture playback. |
| [Held-out seal](seal.txt) | The digest matched all ten files. No new evaluation of the held-out split was performed. |

[Engine tests](../../tests/test_coverage.py), [web regressions](../../tests/test_review_results.py) and [saved-file tests](../../tests/test_privacy.py) add 42 cases. The three original groups of 12 engine, 12 web and seven privacy tests failed before their respective fixes. Later checks expanded coverage. The privacy tests use temporary files only. The original [held-out findings](../../docs/course/packet/07-evidence.md) describe the December 16 system. These later changes do not establish new held-out performance.
