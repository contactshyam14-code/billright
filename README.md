# BillRight

**Know what you really owe on a medical bill.**

BillRight compares an itemized US medical bill with the insurer's Explanation of Benefits (EOB), line by line. It flags possible overcharges with the arithmetic shown and drafts a dispute letter that you must approve. It never pays or sends anything, and your bill never leaves your device.

[**Try it live →**](https://billright-beta.vercel.app/check/) · [Sample report](https://billright-beta.vercel.app/run-rules-two-issues.html) · [Evaluation results](https://billright-beta.vercel.app/results.html)

[![Tests and deploy](https://github.com/contactshyam14-code/billright/actions/workflows/pages.yml/badge.svg)](https://github.com/contactshyam14-code/billright/actions/workflows/pages.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-0F766E.svg)](LICENSE)

![BillRight home page](docs/images/home.png)

---

## What it catches

| Flag | Meaning |
|---|---|
| Billed twice | The same service appears twice on the bill |
| Not on your EOB | A charge your insurer has no record of |
| Extra units | More units billed than the EOB shows |
| Billed above your share | The bill asks for more than your patient responsibility on the EOB |
| Possible surprise bill | An out-of-network emergency charge above your EOB share |
| Total doesn't add up | The printed total is more than the sum of the lines |

Each flag is a question worth asking the provider or insurer, not a guaranteed refund. BillRight gives no medical, legal or financial advice.

![A sample report](docs/images/report.png)

## How it works

**In the browser** ([billright-beta.vercel.app/check](https://billright-beta.vercel.app/check/)):
1. **Add your bill and EOB.** Open text PDFs (read in the tab with pdf.js), use the CSV template, or type the rows.
2. **Confirm every row.** Code checks that each amount appears in your document. You confirm the rows against your paper before anything is compared.
3. **See what to ask about.** Every difference comes with its arithmetic and the questions to ask, plus a letter you approve word for word.

**The desktop agent** (`billright ui`) adds an optional local AI model, saved checks and a full trace of every step:

```
load → decider proposes ONE tool call → permission policy → run tool → recompute every amount → trace → code decides when to stop
```

- **Code, not AI, decides what's true.** Every amount a decider claims is recomputed from the bill and EOB by `reconcile.verify_claim`. A claim the numbers don't support stops the run before any letter.
- **Human gates.** G0: you confirm rows read from a document. G1: letter approval is bound to the SHA-256 of the exact text you saw, so any change voids it. G3: consent before any cloud API call.
- **Budgets.** 40 steps, 60k tokens and 120 s per case, with loop and no-progress detection.

## Privacy and safety

- **Nothing is uploaded.** The browser checker runs entirely in the tab. Its Content-Security-Policy (`default-src 'none'; connect-src 'none'`) blocks every network request, and Vercel sends it as an HTTP header too, along with `frame-ancestors 'none'`. Nothing is stored; closing the tab clears it.
- **Same answers as the reference.** The JavaScript checker is tested to give exactly the same results as the Python implementation on every dev and failure case, every letter, and CSV and money edge cases.
- **Local AI only.** The desktop app's AI runs on your machine through [Ollama](docs/MODELS.md) and only talks to `127.0.0.1`.

## Results

Evaluated on synthetic bills with planted errors. The held-out set was sealed and run once.

| | Rule engine | Local AI (qwen2.5:7b) |
|---|---|---|
| Held-out set (10 cases) | **12 / 12** issues found | 2 / 12 |
| Dev set (20 cases) | 24 / 24 | 7 / 24 |

- **No incorrect claim ever reached a letter.** The arithmetic check refused every unsupported AI claim.
- **A controlled failure** was predicted in writing and then triggered: a correct $115.08 claim was tampered to $215.08, and the check caught it ([evidence](evidence/controlled-failure/README.md)).
- **Honest caveat:** the rule engine shares logic with the case generator, so its score is an upper bound. BillRight has **not yet been tested on real bills**.

That finding shaped the design: rules make the decisions, and AI is limited to optional help reading documents.

## Run it locally

Requires Python 3.11+ and Git. No API key needed.

```bash
git clone https://github.com/contactshyam14-code/billright.git
cd billright
python -m venv .venv
# Windows: .\.venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
python -m pip install -e ".[dev]"
pytest -q                                            # 220 tests (browser tests need Node.js, else they skip)
billright case data/cases/dev/case-dev-011.json      # audit a synthetic bill; flags $115.08 and $77.00
billright ui                                         # the local web app at http://127.0.0.1:8765
```

Optional: install [Ollama](https://ollama.com) and run `ollama pull qwen2.5:7b` to try the local AI decider (see [docs/MODELS.md](docs/MODELS.md)). To build the static site: `python scripts/build_static_demo.py`.

## Project structure

```
billright/        Python package: agent loop, policy, arithmetic check, gates, letters, local web app, site builder
web/              In-browser checker (JavaScript port, PDF reading, design system; pdf.js vendored)
tests/            220 tests, including browser parity and PDF tests run with Node.js
data/             Synthetic cases (dev, failure, sealed held-out) and samples
evidence/         Recorded evaluation runs, traces and the controlled-failure evidence
fixtures/         Recorded local-model responses, used for offline replay
scripts/          Case generator, held-out seal, controlled failure, static site build
docs/             Model notes, screenshots, and the original course write-up (docs/course/)
```

## Built with

Python 3.12 · vanilla JavaScript · [pdf.js](web/vendor/pdfjs/README.md) · Ollama (qwen2.5:7b) · GitHub Actions · Vercel

## About

BillRight started as my final project for INFO 7375 at Northeastern University (Fall 2026). The full course write-up, with design packet, decisions, evaluation, audit and reflections, is in [docs/course/](docs/course/README.md). It was built with AI assistance (Claude Code). What was generated and what I decided is recorded in [SOURCES.md](SOURCES.md).

All data is synthetic. Persons, providers and codes (`SYN-*`) are fictional. No third-party medical data is used.

## License

[MIT](LICENSE). Vendored pdf.js keeps its Apache-2.0 license.
