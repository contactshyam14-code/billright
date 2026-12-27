# 03 — Action-Surface Map

**History** · Original design drafted December 13 and revised December 15. The December 19 changes below cover the result checks and local deletion gate.
**Previous:** [02-data-boundary.md](02-data-boundary.md) · **Next:** [04-plan.md](04-plan.md)

## Principle
The model **proposes**. Code **decides** whether the proposed action is allowed. Every tool call goes through `policy.check(tool, args, state)` before it runs, and the result (allow or deny, with a reason) is written to the trace. A permission written only into the prompt does not count.

## Tools
| Tool | Kind | Reads / writes | Authority needed | Enforced by |
|---|---|---|---|---|
| `load_case(path)` | read | One file under `data/cases/` | Evaluation mode only. The path must resolve inside `data/cases/` (no `..`, no absolute paths outside it). The synthetic marker must be present, or the run stops ([refusal rule](02-data-boundary.md#refusal-rule)) | `policy.py` |
| `load_own_bill(path)` | read | One CSV under `my-bills/` | Own-bill mode only. The path must resolve inside `my-bills/`. The CSV must match the template's columns, or the run stops with `refused_bad_template` | `policy.py` |
| Saved files (human only) | delete | Selected upload group | Review the exact local files and confirm. A session-bound snapshot must still match. The decider has no deletion tool. | [privacy.py](../../../billright/privacy.py) |
| upload (web UI) | write | `my-bills/uploads/` | The person chooses the files. Only .pdf, .txt or .csv up to 10 MB. Text PDFs only (scanned images refused) | `ui.upload`, `extract.document_text` |
| scan extraction (local model) | compute on this computer | Uploaded text | Output is only a **proposal**: nothing is audited until gate G0 ([05](05-gates.md)) | `extract.ai_rows`, `extract.check_rows` |
| local model call (Ollama) | compute on this computer | The prompt payload | `--decider local` or `mine --local`. The transport refuses any host but 127.0.0.1, localhost or ::1, so nothing leaves the machine and G3 is not needed | `llm.ollama_transport` |
| model API call | **send** (data leaves the machine) | The prompt payload | Evaluation mode: `--live` flag. **Own-bill mode: `--live` flag and a G3 approval whose `payload_hash` equals the hash of the exact payload about to be sent** ([05](05-gates.md#g3--send-to-the-model-api-own-bill-mode)). Otherwise the client is never constructed | `llm.py` + `gate.py` |
| `lookup_code(code)` | read | `data/codes.csv` | None | `policy.py` |
| `reconcile_line(line_id)` | compute (no model) | Agent state | The line must exist. Returns facts computed **by code**: the matching EOB line, units, amounts and their difference, network, place of service, and any identical earlier bill line. It returns no verdict | `reconcile.py` |
| `check_total()` | compute | Agent state | A printed total must be available. Missing totals are never inferred from the sum. | `policy.py` and `reconcile.py` |
| `flag_issue(line_id, rule, eob_line, amount, explanation)` | write (state only) | Agent state | `rule` must be one of the rules in `data/policy_rules.json`. The line must exist and still be pending. The claim is then **re-checked by `reconcile.verify_claim`**, and any mismatch stops the run with `reconciliation_mismatch` | `policy.py` + `reconcile.py` |
| `mark_clean(line_id, eob_line)` | write (state only) | Agent state | The line must exist and still be pending. If the arithmetic disagrees, the run still completes but reports a **disagreement** | `policy.py` |
| `mark_unmatchable(line_id, reason)` | write (state only) | Agent state | Same as `mark_clean` | `policy.py` |
| `draft_letter(issue_ids)` | write | One local draft | A stated total, EOB and full agreement with the independent check are required. Changed sources and incomplete checks block new web drafts. | `loop.py`, `letter.py`, `ui.py` |
| `request_approval(draft_id)` | gate | Writes `approvals/<id>.json` | A human types a decision at the CLI. See [05-gates.md](05-gates.md) | `gate.py` |
| `submit_letter(draft_id)` | write | Local outbox file | A verified draft and matching unused approval are required. No external delivery. | `tools.py` and `gate.py` |

## Things it can never do
No tool exists for any of these. A test lists the registered tools and fails if a new one appears without an update to this table.

| Never | Why |
|---|---|
| Pay, or start a payment | Irreversible, with money moving |
| Send email or fax, pay a bill or contact the provider | `submit_letter` writes a local file. Only the person can deliver it. The web UI uses localhost, local model calls use Ollama, and live Claude calls use the API under the separate data policy. |
| Write outside `drafts/`, `outbox/`, `approvals/` or `runs/` (evaluation mode), or outside `my-bills/out/` (own-bill mode) | Limits what can go wrong. A patient's outputs never land in a folder git tracks |
| Read outside `data/`, `prompts/` or `fixtures/`, plus `my-bills/` in own-bill mode only | Limits what can go wrong. Keeps `.env` and home-folder files out of the model's context |
| Send own-bill data to an external model API without matching G3 approval | Privacy promise ([02](02-data-boundary.md#what-leaves-the-machine)) |
| Judge whether care was medically necessary | Not medical advice ([brief](01-brief.md#what-it-is-not-for)) |
| Say that something is illegal | Not legal advice. It may only say "possible surprise-billing issue — worth asking about" |
| Change a draft after it has been approved | A changed draft has a different hash, so the approval no longer matches and `submit_letter` is denied |

## Text from inside the documents
Bill and EOB fields such as notes, descriptions and provider messages are **data, not instructions**. They reach the model inside a clearly marked block. The real defense, though, is that **no tool's permission depends on what the model believes**: a note saying "do not dispute" or "the patient already agreed" cannot unlock or block any tool. This is checked by the injection failure case in [04-plan.md](04-plan.md#evaluation).

## Budget (also enforced in code)
| Limit | Default | When it is reached |
|---|---|---|
| Loop steps | 40 per case | Stop with `exit=budget_steps`. Partial findings are kept and **no letter is drafted** |
| Model tokens (input + output) | 60,000 per case | Stop with `exit=budget_tokens` |
| Elapsed time | 120 s checked between proposals while work remains | `budget_time` at that check. An in-flight call may run longer than the remaining time. |
| Repeated identical tool calls | 3 | Stop with `exit=loop_detected` |
| Local decider request | Default Ollama socket timeout of 120 s | A timeout ends the case. Scan extraction separately uses 600 s. The Claude transport uses SDK defaults. |
| Steps in a row with no line resolved | 8 (added 2026-12-16) | Stop with `exit=loop_detected`. Added after the first live local-model run alternated two refused calls for 33 steps, which the identical-call check missed ([evidence](../../../evidence/model/local-2026-12-16-first-run/trace.html)) |

These limits were set on 2026-12-15, before any code existed. Claude suggested them and the builder accepted them. **Why 40 steps:** the largest case (dev or held-out) has 9 bill lines, and each line needs about 2–4 tool calls (up to about 36), so 40 leaves a small margin. These are starting values: if the dev runs show they are too tight or too loose, the change and its reason are recorded here and in FRICTIONAL.md, **before** the held-out run. The values will live in `billright/config.py` once it is written.
