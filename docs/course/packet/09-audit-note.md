# 09 — Audit note

**Review scope** · Codex examined the existing project on December 19, 2026, then edited the documentation. It had access to Claude’s earlier conclusions. This was an informed AI review, with no independent human observation or blind review.
**Previous:** [08-artifact.md](08-artifact.md) · **Next:** [10-transfer-reflection.md](10-transfer-reflection.md)

## Predictions before critique

No builder predictions were recorded before this review. The [wrong-amount prediction](06-premortem.md) preceded the controlled trigger and followed implementation. It cannot supply a missing pre-critique prediction.

## Review findings

| Finding | Evidence and effect | Response |
|---|---|---|
| A. Setup instructions conflicted | At `9da37aa9` the README said both 119 and 123 and used placeholders for the checkout. [Verbose run](../../../evidence/rehearsal/tests.txt) shows 123. | Codex supplied the branch, path, executable commands and current count. Historical runs retain their original counts. |
| B. Elapsed time can exceed 120 seconds | [loop.py](../../../billright/loop.py) checks pending work and elapsed time before requesting the next proposal. [llm.py](../../../billright/llm.py) uses a fixed local timeout. A call begun at 119 seconds could outlast the remaining second. This example is a code inference. | Corrected [budget description](03-action-surface.md). A hard deadline remains unverified. No decider was retuned. |
| C. Scripted choices cannot demonstrate comprehension | The [defer transcript](../../../evidence/rehearsal/defer.txt) and [G3 spy test](../../../tests/test_llm.py) show control flow. Neither establishes that a person understood the request. | Keep human usability open until someone tries the README. |
| D. Inconsistent conclusion | A simulated decider cleared B3 and B4 despite arithmetic disagreements. The page simultaneously said “Nothing to dispute.” | [Before and after](../../../evidence/update/README.md). Review is now required and a draft POST is rejected. |
| E. Missing printed total | The program compared the calculated sum to itself when a total was absent. | [After the change](../../../evidence/update/after.json), no total tool ran, the page disclosed the missing comparison and no letter was offered. |

**Builder judgment on D and E** · Both bugs are genuine. A patient could pay a questionable charge after seeing “Nothing to dispute.” Adding the rows cannot verify a missing printed total, so the app should show what it couldn’t check.

Codex suggested this wording and the builder explicitly adopted it on December 19. A–C remain undecided by the builder. There were no prior predictions for this review.

## Failed cases
These are failures that actually happened during building and testing, from the traces and commits. None is hypothetical.

| # | What failed | How it showed up | What caught it | Recovery (commit) | Reviewed by |
|---|---|---|---|---|---|
| 1 | **Local model confused a tool with a rule.** On its first live run, qwen2.5:7b called `flag_issue` with rule `"mark_clean"` 16 times | 33 steps on `case-dev-011`, stopped only by the 120 s time budget ([trace](../../../evidence/model/local-2026-12-16-first-run/trace.html)) | The **policy** refused all 16 calls, so nothing wrong was recorded. The **3-identical-calls check missed it**, because the model alternated two calls | A no-progress stop (8 steps), facts kept across refused steps, and denial messages listing the valid rules (`f2fe0dc`), with the regression test `test_alternating_calls_without_progress_stop_as_loop_detected` | not yet reviewed by the builder |
| 2 | **Local model raised false alarms on clean lines.** On the dev set it claimed issues the arithmetic did not support | 18 of 20 cases ended in `reconciliation_mismatch`: 17 flagged a clean line, 1 named the wrong rule ([report](../../../evidence/eval/eval-dev-local-20261216T145008Z.md)) | **`reconcile.verify_claim`**, the independent arithmetic check. No unsupported claim reached a letter | Not "fixed". This is the model's measured performance, reported as is. Prompt tuning stopped after 4 tries on one dev case | not yet reviewed by the builder |
| 3 | **Model argument format.** The model passed a whole EOB record as `eob_line` | Run 2 of `case-dev-011`: right rule and amount, refused by the check | `verify_claim` (EOB line comparison) | Argument formats spelled out in the prompt and tool schema (`f2fe0dc`) | not yet reviewed by the builder |
| 4 | **Windows console crash.** `billright eval` crashed with `UnicodeEncodeError` on "≥" | The first real run of `billright eval` on the builder's laptop | A **human-run command**, not the tests | `cli.entry` reconfigures the output, with the regression test `test_console_output_survives_a_cp1252_windows_console` (`a520686`) | not yet reviewed by the builder |
| 5 | **A new check reused an old approval.** The web UI showed "Approved" for a check the person had never approved | Browser walkthrough: the draft ID depended only on the case and issues, so it matched an earlier CLI approval | **Manual browser check** | Draft IDs include the run (`04bd56e`), with the regression test `test_a_second_check_of_the_same_bill_needs_its_own_approval` | not yet reviewed by the builder |
| 6 | **Scan missed the place of service, then kept its brackets** | B7 audited as `balance_billing` instead of `possible_surprise_bill` after a PDF scan | Comparison with the case's ground truth | Extraction prompt asks for it, a G0 warning when it's empty, and loader normalisation (`e8bf854`). After the fix, the scan-to-audit result matched the ground truth | not yet reviewed by the builder |
| 7 | **Scan skipped the bill total** | 15 rows, no `bill_total`, so the total check silently could not run | Manual inspection of the extracted rows | The G0 page warns when no total was read (`e8bf854`). The model still skips it | not yet reviewed by the builder |
| 8 | **Replay crashed when a recording ended early** | Replaying `case-dev-011`, whose live run had been cut by the time budget | Running the replay | The loop ends that case with `no_recording` (`911bbab`) | not yet reviewed by the builder |
| 9 | **Personal path in committed evidence.** The home-folder path appeared in a committed results file | Found by a search for home paths before committing | A manual `git grep` | Message fixed, file regenerated (`6ac23a5`). **The earlier commit still holds the path in history** | not yet reviewed by the builder |
| 10 | **The time budget counts wall-clock time** | `case-dev-011` shows 30,817 s in the live local-model run; most likely the laptop slept | Reading the report | Not fixed. Noted in the evidence | not yet reviewed by the builder |
| 11 | **Evaluation crashed on a slow model call.** A deepseek-r1:8b request exceeded the 300 s socket timeout | The live dev run crashed on `case-dev-010` with no report ([log](../../../evidence/model/deepseek-2026-12-16-crash/eval.log)) | The traceback | Model errors end that case and the evaluation continues, with tests written first (`cc1cdc7`) | not yet reviewed by the builder |
| 12 | **One model call could outlast the case budget**, because the budget was only checked between steps | One DeepSeek step took about 175 s against the 120 s budget | Reading the run timings | The local decider has a 120 s socket timeout, and a timeout is reported as `budget_time`. The catch was narrowed so BillRight bugs still raise. Tests written first (2026-12-17) | not yet reviewed by the builder |

### Controlled failure (assignment requirement) — done 2026-12-17
**Predicted** in 06 (committed `5a97c2a` before triggering; written after the dev and held-out runs, as 06 states). **Triggered:** a correct recorded qwen claim with only its amount changed, $115.08 → $215.08. **Caught:** `reconcile.verify_claim` → `reconciliation_mismatch`, with no draft or letter. **Recovered:** the untampered replay accepts the true amount, and the rule decider completes the case correctly. Evidence: [evidence/controlled-failure/](../../../evidence/controlled-failure/README.md). **Review** · Codex compared all three recorded traces on December 19. The builder has yet to sign the recovery.

## Gap Account (what a reviewer of this kind could never reach)
What a code-and-document reviewer, human or AI, reading this repository cannot establish:

- **Real bills.** Every number comes from synthetic cases and two synthetic PDFs. No reviewer of this repository can see how BillRight does on a real bill, a scanned bill, or a real coding system (CPT).
- **Claude.** The Claude decider was never run live (no API key). Reading `LLMDecider` shows what it would send, not how Claude would behave.
- **Whether people read before approving.** The gate records bind decisions to content. They cannot establish what someone read or understood. There is no approver authentication.
- **Whose bill it is.** G3 and own-bill mode cannot check that the bill belongs to the person or that they have permission.
- **Privacy beyond accidents.** The synthetic marker and the `my-bills/` folder check guard against mistakes. They don't stop someone copying real data into `data/cases/`.
- **Whether a letter would work.** Nothing here measures whether a provider would correct a bill.
- **Circularity of the baseline.** The rule decider and the case generator encode the same rules, so the rules' 24/24 says little on its own. A reviewer can see this from the code, but cannot measure how much it inflates confidence.
- **Model behaviour over time.** Results are for `qwen2.5:7b` (Ollama ID 845dbda0ea48) at temperature 0 on one laptop. A different model version or machine may behave differently.
- **Whose work it is.** Claude wrote the tests and the implementation at the builder's request (SOURCES.md, CONTRACT.md). A reviewer can read that disclosure but cannot verify the builder's understanding. Only questioning the builder can.
