# BillRight (course write-up)

> Archived course README. For the project overview, see the [main README](../../README.md).

**INFO 7375 (Fall 2026) final project · Shyam Sundar Jayaraman Gopalakrishnan (`fall-2026/shyam-g/final-project/`)**

**A privacy-first agent that checks a US medical bill against the insurer's Explanation of Benefits (EOB), flags possible overcharges, and drafts a dispute letter that a person must approve.**

**Live site:** [billright-beta.vercel.app](https://billright-beta.vercel.app), on Vercel with real security headers. It is mirrored at [contactshyam14-code.github.io/billright](https://contactshyam14-code.github.io/billright/). It is a static site showing real runs on synthetic bills, with no uploads and no live AI. It is built from this repository by `scripts/build_static_demo.py`. **[Check your own bill in your browser](https://contactshyam14-code.github.io/billright/check/):** the arithmetic runs in the tab (`web/core.js`) and nothing is uploaded or stored. It reads text PDFs in the tab too, with pdf.js and plain code rather than AI, and you confirm every row (gate G0). The page's Content-Security-Policy blocks every network request, and tests require the same answers as the Python version (see [web/README.md](../../web/README.md)). **Code:** [github.com/contactshyam14-code/billright](https://github.com/contactshyam14-code/billright), a portfolio copy of the course submission.

**Start with the rules.** On ten held-out synthetic cases they found 12 of 12 planted issues. The local Qwen model found 2 of 12 and completed zero cases. These are simulated bills generated from the same rules. The recommended workflow uses the model only for optional extraction, with a person checking each row. The experimental deciders remain available for comparison.

**Verified December 19, 2026** · [165 tests passed](../../evidence/update/tests.txt). The [verification report](../../evidence/update/README.md) shows two reproduced failures and their fixes. [Stranger-run status](STRANGER-RUN.md) separates automated evidence from the builder’s account. Live Claude remains untested.

## Run it from a fresh clone (no API key needed)

Use Git and Python 3.11+ with pip. The Windows rehearsal used Python 3.12.5, anthropic 2.23.0, pypdf 7.4.2 and pytest 9.2.0. See [installed versions](../../evidence/rehearsal/packages.txt). Ollama is optional for live local inference. The tests, default audit and saved replay work without model credentials.

From the portfolio repository, run `git clone https://github.com/contactshyam14-code/billright.git`, then `cd billright`, and skip the first block. Run in PowerShell in a directory with room for a new checkout. If using the Canvas ZIP, extract it and start inside the folder containing `pyproject.toml`, skipping the first block.

```powershell
git clone --depth 1 --filter=blob:none --sparse --branch shyam-g-final-project https://github.com/contactshyam14-code/info-7375-prompt-engineering-for-generative-ai.git BillRight-course
cd BillRight-course
git sparse-checkout set fall-2026/shyam-g/final-project
cd fall-2026/shyam-g/final-project
```

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\pytest.exe -q
.\.venv\Scripts\billright.exe case data/cases/dev/case-dev-011.json
```

Expect **216 passed** on the tested setup (165 at the December 19 verification, plus 51 tests for the static demo, the in-browser checker and its PDF reading added December 25; the browser tests need Node.js and skip without it). A symlink test may skip if your OS disallows creating links. The synthetic case lists $115.08 and $77.00, totaling **$192.08**. At G1 type `d` to defer or `r` to refuse; BillRight then asks for a reason on a second prompt. Type `a` to save a letter locally. Nothing is sent. For the shorter commands below, use `.\.venv\Scripts\billright.exe` wherever you see `billright`, or activate with `.\.venv\Scripts\Activate.ps1`. On macOS or Linux use `python3 -m venv .venv`, `source .venv/bin/activate`, `python -m pip install -e ".[dev]"` and `pytest -q`. Only Windows was rehearsed by Codex.

## The web app (after setup)
```powershell
.\.venv\Scripts\billright.exe ui
```
This opens `http://127.0.0.1:8765/` in your browser and runs on this computer only. Add `--no-browser` to start it without opening a browser. Press **Ctrl+C** in the PowerShell window to stop it. From there you can:
- **Try case 011.** Choose the recommended rules. B3 asks for $143.56 and the EOB shows $28.48. B4 has no matching EOB line, so its difference is unknown. The $77 charge is included as a question for the insurer. Local AI decisions are experimental.
- **Review required** means the check could not support a letter. Resolve disputed rows, supply a missing printed total or add the missing EOB. For an older result, run again with rules. [See the two regressions](../../evidence/update/review.png).
- **Upload a synthetic bill and EOB for the demo** (text PDF, .txt or template .csv). The local AI reads them, and **you check and correct every row** before the audit (gate G0). Any number not found in your document is highlighted.
- **Approve, refuse or defer the letter** (gate G1). The decision is bound to a hash of the exact text shown. Approved letters can be downloaded. BillRight never sends anything.
- **Compare the rules and the local AI** on the Results page.

Use **Saved files** to review and delete one upload group after confirmation. Reports, traces, approvals and exports can remain. `billright forget` separately removes all own-bill outputs after confirmation and leaves uploads and CSVs in place. See [deletion](packet/02-data-boundary.md#deletion). Synthetic sample PDFs to try the upload: `data/samples/sample-bill.pdf` and `sample-eob.pdf`. Scanning and live local decisions require Ollama. Use synthetic samples for demonstrations.

| Command | What it does |
|---|---|
| `billright eval --split dev` | Score the rule-based decider on the 20 dev cases. Writes `evidence/eval/` |
| `billright view runs/<run-id>` | Write `trace.html`: every step, policy decision, arithmetic check and gate |
| `billright mine my-bills/<file>.csv` | Audit **your own** bill offline. See [the own-bill guide](../../templates/OWN-BILL-GUIDE.md) |
| `billright case <path> --decider local --live` | Use the local model through Ollama (install Ollama, then `ollama pull qwen2.5:7b`; see [MODELS.md](../MODELS.md)) |
| `billright eval --split dev --decider local [--local-model deepseek-r1:8b]` | Replay the recorded local-model runs (no Ollama needed). Recordings are kept per model in `fixtures/model/local/<model>/` |
| `billright case <path> --decider claude --live --record` | Use Claude live and save its responses for replay (needs `ANTHROPIC_API_KEY`) |
| `billright case <path> --decider claude` | Replay saved Claude responses. **None exist** (Claude was never run live), so this stops with "no recording" |
| `billright eval --split heldout ...` | **Already run once (2026-12-16). Don't run it again.** It refuses unless the seal verifies |
| `python scripts/build_static_demo.py [out-dir]` | Write a static demo to `site/`: real runs on synthetic cases with no uploads, forms or live AI, ready for GitHub Pages |
| `billright clean` / `billright forget` | Delete run outputs (never `my-bills/`) / delete `my-bills/out/` after asking |

## What ran (2026-12-15 to 2026-12-17, run by Claude in the builder's environment)
- `pytest -q`: **64 passed** in the earlier suite.
- `billright eval --split dev --decider rules`: 20/20 cases complete, **24/24** planted issues found, **0** false flags in 138 lines. Saved in [evidence/eval/](../../evidence/eval).
  - **Read this number carefully.** The rule decider applies the same rules the case generator used to plant the errors, so on these synthetic cases it is expected to be near-perfect. It is the **baseline** Claude has to match, not evidence that BillRight works on real bills.
- `billright case data/cases/dev/case-dev-011.json` with "approve": the letter reached `outbox/`, and the trace shows the G1 decision, its view hash and the submit step.

### Local AI model on the dev set (2026-12-16)
`billright eval --split dev --decider local --live --record`: **1/20 cases complete, 7/24 issues found (29%)**. In 18 cases the model claimed something the arithmetic did not support (17 false alarms on clean lines), and the independent check stopped each run before any letter. Replay reproduces this offline: `billright eval --split dev --decider local`. Details in [packet/07-evidence.md](packet/07-evidence.md).

### Second local model: DeepSeek-R1 8B (2026-12-16)
`billright eval --split dev --decider local --local-model deepseek-r1:8b --live --record`: the first run **crashed** (one model call took over 300 s, which is now fixed: the case ends with `model_error`). The second run was **interrupted** before its report. A replay of the 16 recorded cases: **0/20 complete, 0/24 issues found**, 4 stopped by loop detection, and the rest cut by the 120 s budget. On this laptop the model runs 30% on the CPU, and one step took up to about 175 s.

| Decider (dev set, 20 cases) | Cases complete | Issues found (of 24) | Accepted false flags | Runs stopped by the arithmetic check | Time per case |
|---|---|---|---|---|---|
| Rules | 20 | 24 | 0 | 0 | < 0.1 s |
| qwen2.5:7b (local) | 1 | 7 | 0 | 18 | median 21 s (from traces; excludes one case where the laptop slept) |
| deepseek-r1:8b (local) | 0 | 0 | 0 | 0 | about 120–175 s, cut by the 120 s budget (live) |

### Held-out evaluation, the one reported run (2026-12-16)
The seal was verified before the original run. Neither model was retuned. The December 19 coverage, UI and privacy changes came later. The results below apply to the earlier implementation.

| Decider (held-out, 10 cases) | Cases complete | Issues found (of 12) | Accepted false flags | Runs stopped by the arithmetic check | Time per case |
|---|---|---|---|---|---|
| Rules | 10 | 12 (95% CI 76–100%) | 0 | 0 | < 0.1 s |
| qwen2.5:7b (local, live, recorded) | 0 | 2 (17%, 95% CI 5–45%) | 0 | 10 | median 22 s |

Reports: [rules](../../evidence/eval/eval-heldout-rules-20261216T204028Z.md), [qwen](../../evidence/eval/eval-heldout-local-qwen2.5_7b-20261216T204358Z.md). deepseek-r1:8b was not run on the held-out set (too slow on this laptop).

**So far:** the arithmetic check stopped unsupported claims on these cases, and the rules found more planted issues than Qwen. See the transfer reflection (packet 10) for the ship / narrow / defer / stop decision.

## What did not run
- DeepSeek-R1 never completed a case on this laptop, and its second live run has no report (interrupted).
- No live Claude call (no API key), so `--decider claude` without `--live` stops with "no recording". The Claude decider is tested only with stand-ins.
- Only AI rehearsals are documented. See the demo section for recording status. The [Codex review](packet/09-audit-note.md) was informed by prior project notes.

## The agentic parts, and where they live
| Requirement | Where |
|---|---|
| Loop (observe, decide, act, record, stop) with exits and a budget | [billright/loop.py](../../billright/loop.py), budgets in [billright/config.py](../../billright/config.py) |
| Tools with a permission policy enforced in code | [billright/policy.py](../../billright/policy.py), [billright/tools.py](../../billright/tools.py) |
| State | [billright/state.py](../../billright/state.py), trace in `runs/<id>/trace.jsonl` |
| Stop condition | [Loop](../../billright/loop.py) stops when no work is pending or an exit fires. Missing or conflicting evidence blocks drafting even if the available work finished. |
| Human gate bound to what the person saw | [billright/gate.py](../../billright/gate.py): G1 letter approval, G3 consent before sending your bill to the API |
| Independent check | [billright/reconcile.py](../../billright/reconcile.py): plain arithmetic, re-checks every flag |

## Where things are
| Path | What |
|---|---|
| [packet/](packet/README.md) | The ten-document packet |
| [CONTRACT.md](CONTRACT.md) | The behaviours the tests pin down, and who wrote them |
| `tests/` | Original Claude tests and later Codex regressions. See CONTRACT.md |
| `scripts/` | Case generator, failure-case generator, held-out seal |
| `data/` | Synthetic codes, rules and cases |
| `prompts/decider.md` | The system prompt for Claude as decider |
| [MODELS.md](../MODELS.md) · [SOURCES.md](../../SOURCES.md) · [FRICTIONAL.md](FRICTIONAL.md) · [STRANGER-RUN.md](STRANGER-RUN.md) | Local models and licenses, credits, honest log, stranger run |

## Demo recording

[Five-minute recording guide](DEMO.md)
A 3:40 practice walkthrough was prepared from synthetic runs. The final recording in the builder’s own voice, share link, filename and checksum are still outstanding. Practice videos are kept outside GitHub.

## Change from the October pitch
Stopline was my October pitch. I switched because this feels like a right product. *(In the builder's own words, 2026-12-17.)*

## Not medical, legal or financial advice
BillRight flags *possible* issues worth asking about. Your provider's billing office and your insurer are the authority on your bill.
