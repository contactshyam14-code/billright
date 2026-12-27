# Models

BillRight can use an open-weight language model that runs **on your own computer** through [Ollama](https://ollama.com). The model weights are **never committed** to this repository. You download them yourself with `ollama pull`, and Ollama stores them in its own folder (on Windows, `%USERPROFILE%\.ollama\models`).

**You don't need a model** for most of BillRight. The rule-based decider, every recorded evaluation replay and the tests all run without Ollama. A model is needed only for:

- live local decisions: `billright case <path> --decider local --live`;
- reading uploaded PDFs or TXT files into rows (gate G0, in `billright ui`).

## The models

| Model | Ollama tag | Ollama ID | Download | Parameters | Quantization | Context | License | Used for |
|---|---|---|---|---|---|---|---|---|
| Qwen2.5 7B | `qwen2.5:7b` | `845dbda0ea48` | 4.7 GB | 7.6B | Q4_K_M | 32,768 | Apache-2.0 | **Default** local decider and PDF/TXT row extraction |
| DeepSeek-R1 8B | `deepseek-r1:8b` | `6995872bfe4c` | 5.2 GB | 8.2B | Q4_K_M | 131,072 | MIT ("Copyright (c) 2023 DeepSeek") | Second local decider, for comparison only |

| Runtime | Version used | License | Role |
|---|---|---|---|
| Ollama | 0.40.22 for the recorded runs (2026-12-16); 0.40.25 installed on 2026-12-25 | MIT | Serves the model on `127.0.0.1:11434` |

The ID, size, parameters, quantization and context come from `ollama list` and `ollama show <tag>`, run on 2026-12-25. The licenses were read from `ollama show <tag> --license` on 2026-12-16. The Ollama license was read from the LICENSE file at github.com/ollama/ollama. See [SOURCES.md](../SOURCES.md).

## Install

1. Install Ollama from https://ollama.com/download, or on Windows run `winget install Ollama.Ollama`.
2. Pull the models:

   ```powershell
   ollama pull qwen2.5:7b
   ```

   ```powershell
   ollama pull deepseek-r1:8b
   ```

   (Only `qwen2.5:7b` is needed. `deepseek-r1:8b` is optional.)
3. Check that the ID matches the table above:

   ```powershell
   ollama list
   ```

   A tag on the Ollama library can point to newer weights later. If the ID is different, your results may not match the recorded runs.

## How BillRight uses them

- **Choosing a model.** The default is `qwen2.5:7b`. Override it with `--local-model <tag>` or the `BILLRIGHT_LOCAL_MODEL` environment variable (`billright/config.py`).
- **This computer only.** `ollama_transport` (`billright/llm.py`) talks only to `http://127.0.0.1:11434` and refuses any other host. No bill text leaves the machine.
- **Fixed settings.** Decisions use temperature 0, seed 7 and a 4,096-token context (`billright/deciders.py`). Extraction uses temperature 0, seed 7, an 8,192-token context and a JSON schema (`billright/extract.py`). These settings override the model's own defaults, such as DeepSeek's temperature 0.6.
- **Tool calling.** BillRight asks Ollama for the model's capabilities. It uses native tool calls when the model supports them, and JSON in the reply text otherwise.
- **Reasoning text.** DeepSeek-R1's `<think>` text is kept in the trace only, never in a letter.
- **Every claim is checked.** Whatever the model proposes passes through the policy and the arithmetic check (`reconcile.verify_claim`) before it is recorded. A model can't put a wrong amount into a letter.
- **Text only.** Both models are text-only. Scanned images and photos are not supported.

## What happened with each model

These figures come from the real runs on 2026-12-16, on a laptop with a Ryzen 7 4800H, a GTX 1660 Ti and 16 GB RAM. Details are in the [README](course/README.md) and [packet/07-evidence.md](course/packet/07-evidence.md).

| | qwen2.5:7b | deepseek-r1:8b |
|---|---|---|
| Dev set (20 cases) | 7/24 issues found, 1/20 complete, 18 claims refused by the arithmetic check | 0/24, 0/20 (replay of an interrupted run; about 30% on the CPU, too slow for the 120 s budget) |
| Held-out set (10 cases, run once) | 2/12 issues found | not run |

For comparison, the rule-based baseline found 24/24 dev issues and 12/12 held-out issues. The rules share logic with the synthetic generator, so that number is an upper bound, not a fair contest.

## Replays without Ollama

The model's responses from the live runs are recorded in `fixtures/model/local/qwen2.5_7b/` and `fixtures/model/local/deepseek-r1_8b/`. `billright eval --split dev --decider local [--local-model deepseek-r1:8b]` replays them, so you can check the numbers above without downloading anything.

## Claude

`LLMDecider` (Claude) is in the code and tested with stand-ins, but it has **never been run live**: no API key was available. Using it would send data to a cloud API, so gate G3 asks for consent first. No Claude recordings exist.
