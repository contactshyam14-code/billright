# 10 — Transfer reflection

**Status** · The builder chose narrow scope and a limited sign-off on December 17. Codex edited the first-person answers below from the builder’s December 19 responses and prior recorded choices. Claude drafted the original evidence summary.
**Previous:** [09-audit-note.md](09-audit-note.md)

## What I will hand to an agent more readily

I would let a local model read a PDF and put the bill and insurer’s explanation of benefits into rows for me to check. I want to know whether the charges make sense. For that part I chose the rules. On the [held-out cases](07-evidence.md), the rules found 12 of 12 planted issues and Qwen found two. I would check the rows before using those calculations.

## What I will keep practicing

I want to keep running local models and reading their traces. One example worth following is [the wrong amount](../../../evidence/controlled-failure/README.md). At step six, the proposed $215.08 and the recalculated $115.08 explain why the run stopped. A final screen saying that a run stopped would tell me much less.

## The driver's seat
**Contributions** · Claude wrote the original application, tests and most packet drafts, and ran the original evaluations. Codex added 42 regression cases and revised the result, privacy and review flows. See [SOURCES](../../../SOURCES.md).

**The decisions that were mine,** in my own words from our sessions (quoted, dated):
- **The problem** (2026-12-13): *"go with the medical bill auditor"*, because *"people just pay bills without checking, wanted to help them."*
- **Legal safety over real data** (2026-12-15): *"nothing should cause me problem legally use open source data alone."*
- **Real-world use** (2026-12-15): *"the project should have a real life impact"*, which led to own-bill mode.
- **Handing over implementation** (2026-12-15): *"Finish all by yourself."*
- **A local AI instead of a paid API** (2026-12-16, kept on 2026-12-17): free, private, and *"running locally teaches me to learn about ai"*. Also *"lets stay local"* after no free Claude key was available.
- **Local only, not a cloud API** (2026-12-16): *"Yes, local only"* (the DeepSeek API rejected).
- **The controlled failure** (2026-12-17): *"go with the wrong amount failure."*
- **Scope** (2026-12-17): *"settle with PDF"* (photo scanning dropped).
- **The decision and the sign-off below**, chosen from options on 2026-12-17.

**Why I keep those decisions** · I chose this problem because people sometimes pay bills without checking. The model can help organize the charges. I want a person to check the amounts and decide whether the letter is worth using.

## Sign-off
*Chosen by the builder from options on 2026-12-17: "Sign, with limits". The option read: "I sign for the synthetic-data results and the safety design, and state that I did not check real bills, Claude live, or every line of Claude's code."*

- **What I checked, and how** · I tried the web app and looked at its output. I cannot reliably reconstruct the exact case or how many letters were approved from memory. The counts below come from the saved evaluation reports. The automated runs are credited to the agents. My sign-off does not cover the three recovery traces.
- **What I did not check:** real bills; Claude running live (no working API key); every line of Claude's code.
- **What I am not claiming:** that BillRight works on real bills, that any letter would succeed, or that the AI decider is reliable. These follow from the evidence above and match the limits in the chosen option.
- **Signed / withheld:** **Signed, with limits.**
- **Date:** 2026-12-17

## Evidence for the decision (from 07 and 09)
| | Rules (baseline) | Local AI `qwen2.5:7b` |
|---|---|---|
| Dev cases completed | 20/20 | 1/20 |
| Planted issues found (dev) | 24/24 (95% CI 86–100%) | 7/24 (29%, 95% CI 15–49%) |
| Accepted false flags | 0 | 0 |
| Unsupported claims stopped by the arithmetic check | 0 | 18 of 20 cases |
| Wrong claims that reached a letter | 0 | 0 |
| Scan of synthetic PDFs → audit (one pair) | n/a | Extraction 15/15 rows, place-of-service correction confirmed, missing total still reported in audit item 7; audit matched the ground truth |
| Held-out split (10 cases, run once on 2026-12-16) | 10/10 complete, 12/12 found, 0 false flags | 0/10 complete, 2/12 found (17%), 10 runs stopped by the arithmetic check |

**What the evidence supports:**
- The original arithmetic check rejected unsupported amounts. The [later review](09-audit-note.md) found that the interface could still give a contradictory all-clear message or imply that a missing total had been checked. Both problems now have regression tests.
- **The rule decider does the audit reliably on synthetic data.** It encodes the same rules as the generator, though, so this is a baseline, not proof.
- **The small local model is not reliable as the decider** (29% recall, mostly false alarms).
- **The same model did well at reading documents** in the one scan tested, *with* a person confirming the rows.

**What it does not support:** any claim about real bills, Claude, or larger models.

## Decision: ship / narrow / defer / stop, with reasons tied to evidence
- **Decision: NARROW.** Chosen by the builder from options on 2026-12-17.
- **Reasons** (the option as chosen): *"Keep rules as the auditor; use AI only to read PDFs, with a person confirming every row. Don't use the small model to decide."* The evidence is above: rules 12/12 vs. the local AI 2/12 on the held-out set, and every unsupported AI claim stopped by the arithmetic check.
The decision concerns a synthetic demonstration. The single PDF example cannot establish extraction accuracy across other layouts. The app can save a letter after G1. It never delivers one.
