# FRICTIONAL — honest log

**How this log was made:** written **retrospectively on 2026-12-17**, not as I worked. Claude compiled it from **my own messages during the sessions, quoted word for word** (typos kept), together with the commit history and the evidence files. Where I did not say what I learned or felt, the entry says **"not stated"** instead of inventing it, as the course AI policy requires.

## 2026-12-13 — choosing the project
- **Tried:** I pasted the assignment and asked for ideas. I rejected Claude's first four (support refunds, expenses, test-fixing, security alerts) and asked: *"give me unique ideas with chance of higher usability product that humans face mainlly in us"*.
- **Decided:** *"go with the medical bill auditor"*. Why, in my words: *"people just pay bills without checking, wanted to help them"*. My October pitch was Stopline: *"switched because this feels like a right product"*.
- **Claude:** proposed six US-facing ideas and drafted packet 01–05 (`3e375ae`). **Accepted:** the drafts as a starting point.

## 2026-12-15 — data, impact, and handing over the build
- **Real data:** I asked *"Can we get some real data"*. Claude found that CPT, NCCI, Synthea, Blue Button and hospital price files all come with licence or terms strings attached. I decided: *"nothing should cause me problem legally use open source data alone"*. **Result:** synthetic data only (packet 02).
- **Impact:** *"but the project should have a real life impact"*. Claude proposed own-bill mode (your own bill, offline), and I said *"yes update the packet"*.
- **Held-out set:** *"Go with 10 cases"*. The first draw had no "total mismatch" case, so it was regenerated once with a coverage rule before anything ran, then sealed (`3e375ae`, packet 04).
- **Git mistake:** in my words, *"git init in home folder"*. Then `git add -A` tried to add my whole user folder ("Filename too long", `index.lock`). **Fix:** a separate repository for BillRight. **What I learned:** not stated.
- **Tests and code:** I first chose to write the tests myself, then said *"Finish all by yourself and lemme know"*. Claude wrote the tests (committed failing first, `b255a7a`) and all of the code (`a520686`). **Cost:** the assignment's "tests you wrote" device is not met; this is disclosed in CONTRACT.md. **Why I chose this:** not stated beyond the deadline context.
- **Accepted from Claude:** *"use your suggested values for the budgets and targets"* and *"use your suggestions for the persona, failure cases and gates too"* (`54b992c`, `90ff4c9`).

## 2026-12-16 — the API key, the local model, and the UI
- **API key:** `.env` was missing, then held the placeholder `YOUR-KEY` twice, then a Notepad save didn't land, then I asked *"where to find key"* and *"is there any other way i couldn,t find the key"*.
- **Local AI:** I chose *"go with the local model option"*. My reasons: *"i wanted it because was trying to put it n my portfolio cause using claude most do and rnning localy teaches me to learn about ai also ollama"*, and *"free ai in case if i wanna expand it as a product laso its private and runs locally"*. (I also wrote that the models have image reading. The model we used, qwen2.5:7b, is text-only.)
- **What happened:** the first live qwen run confused a tool with a rule 16 times, and the loop detector missed it (`f2fe0dc`). Dev results: 7/24 issues found, 18 of 20 runs stopped by the arithmetic check (`911bbab`). **What surprised me:** not stated.
- **UI:** I asked for *"The UI UX should be perfect"* with a matching palette, and added the idea *"If they upload the bill and report the ai should scan and give suggestion"*. That became the web app with gate G0 (`e8bf854`, `04bd56e`).
- **DeepSeek:** I pasted a DeepSeek task, then chose *"Yes, local only"*, **rejecting the DeepSeek cloud API**. It was too slow on my laptop (30% CPU), crashed the evaluation once, and completed no case (`cc1cdc7`).

## 2026-12-17 — audit, held-out, controlled failure, scope
- **Audit:** *"I needed to find all the problems with it and resolve it"*. A fresh clone plus 7 fixes, listed in PROBLEMS-AND-FIXES.md (`7e17712`).
- **Held-out run:** *"run the held-out evaluation"*. Rules 12/12, qwen 2/12, run once (`9e349b0`).
- **Controlled failure:** *"go with the wrong amount failure and run it"*. The prediction was committed first (`5a97c2a`); the tampered claim was caught by `reconcile.verify_claim` (`cd635a6`).
- **Scope:** photo scanning was built, then I chose *"Then lets keep this reason and settle with PDF"*, so it was removed (never committed).
- **Claude as the agent's AI:** I tried again (*"lets stick to claude"*), but the value in `.env` was not an Anthropic key and the API rejected it. I asked *"need free"*. No verified free API tier was found, so I decided *"lets stay local"*.
- **Decision and sign-off** (chosen from options): **Narrow**, and **Sign, with limits** (packet 10).

## What I accepted, modified or rejected from Claude
- **Accepted:** the medical-bill idea, the packet drafts, targets and budgets, persona, failure cases F1–F9, gates, own-bill mode, the "narrow" option.
- **Modified or redirected:**
  - first ideas → unique, US-usable ones;
  - real data → synthetic;
  - the API → a local AI;
  - added upload-and-scan;
  - asked for a better UI;
  - photo scanning → PDF only.
- **Rejected:** the first four project ideas, the DeepSeek cloud API, the chatbot comparison (for the deadline), and paying for a Claude API key.

## Still unresolved
- No evaluation on real bills.
- Claude never ran live.
- DeepSeek never finished a full run.
- No stranger run yet.
- What I learned and what surprised me: **not stated**.

## December 19 · Reproducibility check by Codex

I asked Codex to check the existing BillRight folder against the assignment and finish what it could. The following observations are Codex’s.

- At [9da37aa9](https://github.com/contactshyam14-code/info-7375-prompt-engineering-for-generative-ai/commit/9da37aa9451174ab839082beaa46a3bcb0011b11), the instructions still used placeholders and gave two test counts. Codex replaced the placeholders and ran the suite. The first ZIP test inside a restricted environment reported 122 passes and a WinError 10013 on the localhost test. With localhost available, all 123 passed. The [fresh clone](../../evidence/rehearsal/tests.txt) also passed, including `test_server_binds_to_this_computer_only`. No server code changed.
- A PowerShell error during installation conflicted with pip’s success log. One subprocess also listed global packages. Codex repeated the checks using explicit virtual environment paths and saved the [package list](../../evidence/rehearsal/packages.txt). The [offline replay](../../evidence/rehearsal/replay.txt) reproduced 7/24 issues found. The held-out set was only seal-checked.
- The [audit](packet/09-audit-note.md) keeps the timing and human-review limits visible. The builder reserved judgment on the findings.


## December 19 · What the first review missed

Codex reproduced two problems on `ddd59f5f` after the original 123 tests had passed. A simulated decider cleared two lines the arithmetic flagged, and a CSV with no total still produced a successful total check. The builder accepted both findings as genuine because a patient could pay a questionable amount or rely on an unsupported total check. The [audit note](packet/09-audit-note.md) records the adopted wording.

The builder asked Codex to fix both issues. The [baseline and updated runs](../../evidence/update/README.md) separate the loop finishing from whether the evidence supports a letter. Codex added tests that submit a draft request directly so hiding a button alone cannot pass. A missing total previously redirected to a draft. It now returns HTTP 409. The ordinary synthetic case still reaches G1. A missing EOB, edited file and changed deletion selection have separate checks.

The first course validation attempt used a sparse checkout missing reference directories. Restoring those directories in a temporary checkout allowed validation to pass. No grading claims or human approvals follow from this run.
