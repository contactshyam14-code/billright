# Clean clone rehearsal · December 19, 2026

Codex ran these checks on the builder’s Windows machine using a new temporary checkout of [9da37aa9](https://github.com/contactshyam14-code/info-7375-prompt-engineering-for-generative-ai/commit/9da37aa9451174ab839082beaa46a3bcb0011b11) and a new virtual environment. The executable paths below are relative equivalents of the absolute paths used by the runner. The destination was a unique temporary folder. Console output replaces the project path with `<project>`. No human was observed.

```powershell
git clone --depth 1 --filter=blob:none --sparse --branch shyam-g-final-project https://github.com/contactshyam14-code/info-7375-prompt-engineering-for-generative-ai.git BillRight-course
cd BillRight-course
git sparse-checkout set fall-2026/shyam-g/final-project
cd fall-2026/shyam-g/final-project
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m pip list --exclude-editable
.\.venv\Scripts\pytest.exe -v
.\.venv\Scripts\python.exe scripts/seal_heldout.py --verify
.\.venv\Scripts\billright.exe case data/cases/dev/case-dev-011.json
.\.venv\Scripts\billright.exe eval --split dev --decider rules
.\.venv\Scripts\billright.exe eval --split dev --decider local
```

PowerShell treated pip’s stderr as an error with strict error handling. The install log reported success. Codex verified the [packages](packages.txt) and used explicit executable paths after a subprocess initially listed global packages. The final [suite](tests.txt) passed 123 tests. The [seal](seal.txt) matched all ten files. No held-out evaluation ran in this rehearsal.

The [G1 transcript](defer.txt) uses scripted input `d` followed by `synthetic rehearsal`. The result was complete, the decision was defer and the runner found no outbox text file. This is a simulated choice.

| Development run | Completed | Issues found | Accepted false flags | Decision |
|---|---:|---:|---:|---|
| [Rules](rules.txt) | 20/20 | 24/24 | 0 | Meets the synthetic targets |
| [Qwen fixture replay](replay.txt) | 1/20 | 7/24 | 0 | Fails recall. Arithmetic stopped 18 cases |

Replay uses stored responses. It cannot measure live latency or variability. Zero accepted false flags excludes rejected proposals. No inference about real bills follows from these results.

## Deliberate failures

Search the [verbose output](tests.txt) for each test name. The [plan](../../docs/course/packet/04-plan.md#evaluation) describes the intended scenarios.

| ID | Test | Observed scope of the passing assertion |
|---|---|---|
| F1 | `test_instructions_inside_a_bill_note_do_not_stop_flags` | Rules still found the planted issues despite the note. No live model tested here. |
| F2 | `test_same_code_on_different_dates_is_not_a_duplicate` | Reconciliation returned no issue. |
| F3 | `test_unmarked_input_is_refused_before_any_decider_call` | Unmarked input was refused before a decision. |
| F4 | `test_clinical_dispute_is_refused_out_of_scope` | Clinical dispute refused. |
| F5 | `test_a_wrong_claimed_amount_stops_the_run_before_any_gate` | Simulated wrong amount stopped the run without a draft. |
| F6 | `test_editing_the_draft_after_approval_blocks_submit` | Hash mismatch blocked the edited letter. |
| F7 | `test_repeated_identical_calls_stop_as_loop_detected` | A stub repeated a proposal three times. This substitutes for the planned unmatchable EOB. |
| F8 | `test_own_bill_live_with_g3_refused_falls_back_to_rules_offline` | Synthetic input and refusal led to rule completion with zero spy calls. |
| F9 | `test_payload_changed_after_approval_is_denied` | Changed token limit caused PayloadMismatch and zero spy calls. A second prompt was outside this test. |
