# BillRight demonstration

## Web walkthrough · 3 minutes 40 seconds

The local practice cut uses an automated run on fictional case 011 and a scripted deferral. Its two simulated failure checks are labeled on screen. The three recovery traces are prior recordings. No synthetic narration counts as a personal recording.

| Start | What to show | Suggested narration for rehearsal |
|---|---|---|
| 0:00 | Homepage | BillRight compares an itemized medical bill with the insurer’s Explanation of Benefits, or EOB. The question is simple. Which charges should a patient ask about before paying? |
| 0:14 | Sample 011 · Rules | This is an automated walkthrough of a fictional case. It uses the offline rules. The local model is optional, and a person has to confirm any rows it extracts from a PDF. |
| 0:30 | Side-by-side comparison | There are two things to ask about. Line B3 exceeds the patient’s share by $115.08. Line B4 is missing from the EOB. Together that’s $192.08 in question, with no guarantee of a refund. |
| 0:47 | Run trace | Here’s the trace of this run. The agent took ten steps. It kept track of four bill lines and the total, updating their status after each decision. |
| 1:01 | Steps 5–6 | Look at steps five and six. The bill asks for $143.56. The insurer lists $28.48 as the patient’s share. Subtraction gives the $115.08 difference. The trace records the tool, permission decision and result. |
| 1:18 | Loop and exits | Here’s the loop in Python. It observes the next unresolved line and asks the decider for an action. The code checks for completion and enforces limits on steps, tokens and elapsed time. It checks time between steps. |
| 1:37 | Policy and verification | The policy checks each proposed tool call before it runs. When the agent flags an issue, a separate function recalculates the amount. A mismatch stops the run before a letter can be drafted. |
| 1:54 | Approval view | This is the human approval gate. It shows the amounts, the limits of the check and the proposed letter. The decision is tied to a hash of that exact view. |
| 2:09 | Defer | The person can approve, refuse or defer. This scripted example defers to ask the insurer about line B4. Changing the draft would invalidate a previous approval. |
| 2:22 | [Deferral and two regression tests](../../evidence/update/review.png) | Deferring leaves the outbox empty. In a second test, arithmetic contradicts a simulated decision. In the third, the printed total is missing. Both cases require review. |
| 2:36 | [Altered claim](../../evidence/controlled-failure/run-1-tampered/trace.html) | Now look at a saved controlled failure. A recorded model claim was deliberately raised by $100. The check recomputed $115.08 and rejected $215.08 at step six. |
| 2:49 | [Original replay](../../evidence/controlled-failure/run-2-untampered-replay/trace.html) | Restoring the original amount let the same check pass. This replay still ran out of recorded responses. It shows a correct step, but it cannot demonstrate a completed model run. |
| 3:04 | [Rules recovery](../../evidence/controlled-failure/run-3-rules-recovery/trace.html) | The rules completed the recovery on the same synthetic case. Both issues match the expected answers, and any letter still requires a decision from the person reviewing it. |
| 3:18 | [Saved results](packet/07-evidence.md) | The ten held-out cases contained twelve planted issues. Qwen found two and completed no cases. Rules found all twelve, but they share logic with the generator. I’d keep the rules for auditing and limit AI to extracting rows a person checks. Real bills remain unverified. |

## Alternative live CLI walkthrough

Use your own voice. Show synthetic data only. Close private windows, disable notifications and avoid showing a personal directory listing. Start in the folder containing `pyproject.toml` with setup complete. Pre-open [the loop](../../billright/loop.py), [policy](../../billright/policy.py), [G1](../../billright/gate.py) and the [three trace links](../../evidence/controlled-failure/README.md).

| Time | Show | Explain in your own words |
|---|---|---|
| 0:00–0:30 | A fictional bill and EOB from [case 011](../../data/cases/dev/case-dev-011.json) | Which charge would you ask about before paying? |
| 0:30–1:20 | Run the command below and pause at G1. Point to B3, B4 and $192.08. | The rules checked the bill against the insurer’s explanation. This is a question for the provider, never an automatic refund. |
| 1:20–2:15 | In `loop.run` show `state.pending()`, `decider.propose`, `policy.check`, `verify_claim` and `trace.event`. | Explain how the next line is chosen, what a denied tool does and why the loop stops after completion or a budget exit. Show the 40-step limit in [config](../../billright/config.py). |
| 2:15–3:05 | Return to the letter. Read the limitations, enter `d` and give a reason. Show `record_g1`. | A different view hash invalidates approval. Defer leaves no approved export. Even approval writes only to a local outbox. |
| 3:05–4:00 | Show the saved tampered trace, original replay and rule recovery. | Label these as recordings. Step six rejects $215.08 against $115.08. The original replay accepts $115.08 but runs out of responses. The rules finish. |
| 4:00–4:35 | [Held-out evidence](packet/07-evidence.md) and [decision](packet/10-transfer-reflection.md) | Ten cases, twelve planted issues. Qwen found two and completed zero cases. Rules found twelve. Explain why the shared generator limits confidence and why you narrowed the model’s role. |

```powershell
.\.venv\Scripts\billright.exe case data/cases/dev/case-dev-011.json
```

Finish before five minutes. Play back the exported video, confirm your voice is audible and check that only synthetic records appear. Keep the MP4 outside GitHub.
