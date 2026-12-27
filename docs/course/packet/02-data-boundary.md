# 02 — Data Boundary

**Status** · Initial inventory drafted December 13, 2026. Updated December 19 to distinguish local storage, loopback processing and optional external requests.
**Previous:** [01-brief.md](01-brief.md) · **Next:** [03-action-surface.md](03-action-surface.md)

## Labels
Each file gets exactly one label, using the policy below.

| Label | Meaning in this project |
|---|---|
| **public** | Published by its owner for anyone to use. The license is recorded in SOURCES.md. |
| **synthetic** | Generated for this project. Describes no real person or claim. Every synthetic file has `"synthetic": true` at the top level (JSON) or a `# SYNTHETIC` first line (CSV). |
| **internal** | Written by the builder for this project, such as code, prompts and policy tables. Not about any person. |
| **personal** | About a real, identifiable person. **None are allowed in the repository.** Exists only on a patient's own machine, under `my-bills/`, in own-bill mode. |
| **unknown** | Origin not yet confirmed. **Not allowed in the repository.** The file must be relabeled or deleted before submission. |

## Sources and files
| Path (planned) | What it is | Label | Origin | Retention |
|---|---|---|---|---|
| `data/cases/dev/*.json` | Pairs of a bill and an EOB, with expected findings (development set) | synthetic | Made by `scripts/make_cases.py`, fixed seed, fictional persona | Kept in the repository |
| `data/cases/heldout/*.json` | Same as above (held-out set) | synthetic | Same script, different seed | Kept in the repository. Its SHA-256 is recorded in [04-plan.md](04-plan.md#evaluation) **before** any tuning |
| `data/cases/failures/*.json` | The ≥ 5 deliberate failure cases | synthetic | Written by hand by the builder | Kept in the repository |
| `data/codes.csv` | Service-code table: code, description, typical price range | synthetic | Made up. See the note on codes below | Kept in the repository |
| `data/policy_rules.json` | Discrepancy rules: duplicate, over-allowed, missing from EOB, arithmetic mismatch, possible surprise bill | internal | Written by the builder | Kept in the repository |
| `prompts/*.md` | System and task prompts | internal | Builder, with Claude's help (recorded in SOURCES.md) | Kept in the repository |
| `fixtures/model/*.json` | Recorded model responses, replayed so the system runs without an API key | synthetic (model output on synthetic input) | Recorded from real API calls; each file stores its date and model ID | Kept in the repository |
| `runs/<run-id>/trace.jsonl` | Log of every loop step, tool call, permission decision and gate decision | synthetic | Produced by the agent | The evidence runs cited in the packet are kept. Others are git-ignored and deleted with `billright clean` |
| `drafts/`, `outbox/` | Draft letters and approved letters | synthetic | Produced by the agent | Git-ignored. The evidence copies live under `evidence/` |
| `approvals/*.json` | Gate decision records | synthetic | Produced by the gate CLI | The copies cited as evidence are kept. Others are git-ignored |
| `data/samples/sample-own-bill.csv` | Example of a filled-in own-bill template, made from `case-dev-001` | synthetic | `scripts/make_cases.py --own-bill-sample` | Kept in the repository |
| `templates/own-bill.csv` | Empty template with column headers and one example row, marked as an example | internal | Builder | Kept in the repository |
| `my-bills/**` | A patient's own filled-in template, plus own-bill outputs (`my-bills/out/`: report, drafts, outbox, approvals, trace) | **personal** | The patient, on their own machine | **Never committed.** Covered by `.gitignore`. A test fails if any path under `my-bills/` is tracked by git. Stays until the patient deletes it |
| `my-bills/uploads/*` | A person's uploaded bill and EOB files (web UI) | **personal** | The person, on their own machine | **Never committed** (`my-bills/` is git-ignored). Read by pypdf and the local model only |
| `my-bills/out/scans/*.json` | The text read from uploads, plus the AI's extracted rows | **personal** | Produced on the machine | Never committed. Deleted by `billright forget` |
| `my-bills/scan-*.csv` | Rows the person confirmed at G0, in template form | **personal** | The person | Never committed |
| `data/samples/sample-bill.pdf`, `sample-eob.pdf` | Synthetic PDFs made from `case-dev-001` by `scripts/make_sample_pdfs.py` | synthetic | This project | Kept in the repository |
| `.env` | `ANTHROPIC_API_KEY` | **secret** | The builder's own machine | **Never committed.** `.env.example` is committed instead. A test checks that `.gitignore` covers `.env` |
| Demo recording (MP4) | Five-minute screen recording | synthetic on screen | The builder | Keep the video out of GitHub. Link and checksum pending |

### Note on codes
Real medical billing uses CPT codes. **CPT descriptions are copyrighted by the American Medical Association and licensed.** To avoid that license, this project uses a **made-up code table** (`SYN-0001` …).

### Licensing decision (2026-12-15)
The builder decided to use **no third-party data that carries license terms**. Every case, code and price in this repository is generated by this project's own script. Sources that were considered and rejected:

| Source | Why it was rejected |
|---|---|
| CPT codes and descriptions | AMA copyright and license |
| CMS NCCI edit tables | Download requires accepting AMA CPT copyright terms |
| Synthea output | The generated data is described as public domain, but it contains SNOMED CT codes, and SNOMED CT is licensed (in the US, through NLM's UMLS license) with limits on redistribution |
| CMS Blue Button sandbox | Requires registration and accepting its terms of use |
| Hospital price transparency files | Each hospital site has its own terms of use |

The research behind this table was done with Claude on 2026-12-15, from web search results. It is not legal advice, and the builder has not had a lawyer review it.

## Refusal rule
The mode decides which inputs are accepted. Both checks are plain code that runs before the model is called, never a model judgment.

| Mode | Accepted input | Otherwise |
|---|---|---|
| Evaluation (`billright case <path>`) | Files under `data/cases/` that carry the synthetic marker | `refused_not_synthetic`, with zero model calls. Deliberate failure case F3 |
| Own-bill (`billright mine <path>`) | Files under `my-bills/` only | `refused_path`. Outputs go only to `my-bills/out/` |

Own-bill files do not require a synthetic marker. They stay in the ignored `my-bills/` tree. Local scanning can pass text to Ollama before G0. G0 controls use of the extracted rows for the audit. [G3](05-gates.md#g3--send-to-the-model-api-own-bill-mode) controls optional transmission to Claude.

What these rules do **not** establish: a file in `data/cases/` can carry the marker and still contain real data, and nothing stops a person from copying their own bill somewhere else. The marker and the folder check guard against accidents. They are not privacy guarantees. These limits go into the audit note's Gap Account.

## What leaves the machine
| Data | Destination | When |
|---|---|---|
| Synthetic bill and EOB text, prompts | Anthropic API | Only in evaluation mode with `--live`. Replay mode makes no network calls, and a test checks that |
| A patient's own bill lines | Anthropic API | **Only** in own-bill mode with `--live`, **and** only after the patient approves gate G3. G3 shows the exact text that would be sent, and nothing else is sent. Without that approval: zero network calls, and the offline report is still produced |
| Bill lines and prompts (local decider) | Local HTTP to Ollama on this computer | `--decider local` / `mine --local`. The code refuses any non-local host |
| Nothing else | — | — |

## Rehearsal files

`evidence/rehearsal/` and `evidence/update/` contain synthetic CLI output and internal test and package metadata. Codex replaced the temporary checkout path with `<project>`. These records stay with the submitted source. Remove them from future releases by deleting that directory and updating the links. Existing Git history and downloaded copies remain. The demo must use synthetic cases only. A recording of the builder’s voice is personal and should be shared only with the intended audience.

## Deletion

**Saved files** lists uploaded groups. After reviewing the named copies and explicitly confirming, a user can delete the selected local bill, EOB, scan JSON and confirmed scan CSV. A changed file selection or content invalidates confirmation. This is ordinary file deletion. A file-system error can leave part of the group behind. Reports, traces including comparison rows, approvals, letters, manual CSVs, originals elsewhere and backups are outside that action. [Tests](../../../tests/test_privacy.py) use disposable files.
- `billright clean` deletes `runs/`, `drafts/`, `outbox/` and `approvals/`, keeping only what is under `evidence/`. It **does not touch `my-bills/`**, so a patient's files are never deleted by surprise.
- `billright forget` asks before removing `my-bills/out/`. It leaves the original templates, uploaded copies under `my-bills/uploads/` and confirmed `my-bills/<scan-id>.csv` files. The user must remove these separately when no longer needed, along with any downloads or backups.
- Data a patient sent to the API after approving G3 is covered by Anthropic's retention policy, not by this project. G3 says so on screen.
- **Anthropic API retention**, from [How long do you store my organization's data?](https://privacy.claude.com/en/articles/7996866). The page shows the date July 1, 2026, and Claude read it on 2026-12-15. It says: "For Anthropic API users, we automatically delete inputs and outputs on our backend within 30 days of receipt or generation". The exceptions it lists:
  - services with longer retention under the user's control (e.g. the Files API, which BillRight does not use)
  - inputs flagged for Usage Policy violations: kept up to 2 years, with classification scores up to 7 years
  - feedback submissions: 5 years
  - legal requirements
  - "Covered Models", for which some retention applies as part of safety work, with no duration given on that page
  - anonymized data, where the contract permits it

  BillRight sends no feedback and uses no Files API. Policies change, so check the page again before submitting.

## Other people's data
- **In the repository, evaluation and demo:** none. Every person in the cases is fictional, and the main demo persona is **Dana Rivera (fictional)**. Generated cases draw from a fixed list of eight fictional names in `scripts/make_cases.py`.
- **Own-bill mode.** Use only your own files or files you have permission to process. Local extraction uses Ollama. External Claude use requires G3. To contest a flag, compare the referenced lines with the source documents, correct the input, rerun and defer the letter if still unsure. A provider or insurer must resolve any dispute.
- **Optional real-world tester:** if a friend runs own-bill mode on their own bill, they keep their files. Only what they agree to share in words (it ran / found something / was confusing) is recorded, with their consent noted in STRANGER-RUN.md.
