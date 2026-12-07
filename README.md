# Can a better harness and a little frontier advice help an open AI model fix real code?

CMPE586 course project. An open model (Qwen3.8-Flash-Next) fixes 41 recent GitHub tasks from SWE-rebench, and I test two cheap ways to help it:

- a better **harness**: the program that drives the model, with workflow advice, hidden old outputs, stuck nudges, a pre-submit check and a budget line;
- a short **review by Sonnet 5.5** when the open model is about to submit, compared with a **placebo**: a fixed "re-check your work" message sent at the same moment.

The design and the one main test were frozen before any test run (SHA-256 `a4189e2057f03005693849e3408ac1c1c48dca7b0942e628d1df85ec78983f17`, file `notes/13-preregistration.md`).

**Main result:** the review did not beat the placebo (69.2% vs 66.7% of tasks resolved, p = 0.33). The harness matched the stock agent's accuracy while using about a third less quota. The open model alone (68.4%) was not detectably worse than Sonnet 5.5 alone (62.5%), at about a tenth of the cost per resolved task.

The final report is [`final/CMPE586-final.pdf`](final/CMPE586-final.pdf).

## Layout

| Folder | What |
|---|---|
| `final/` | Final report (NeurIPS 2026 style): LaTeX source and PDF |
| `progress/`, `idea/`, `report/` | Progress report, proposal, and the earlier detailed draft with its number checker (`report/check_numbers.py`) |
| `harness/` | The experiment code: agent, loop, detectors, advisor bridge, launcher and run scripts (see `harness/README.md`) |
| `notes/` | Design notes, pre-registration, results, and analysis scripts; `notes/stats/results.json` holds every number in the reports |
| `jobs/` | Per-run logs (see below) |
| `neurips_2024_style/`, `neurips_2026_style/` | Official NeurIPS style files |

## Running the code

The offline self-check runs the whole agent against a fake model, sandbox and advisor. It needs no network, keys or money:

```bash
uv venv harness/.venv --python 3.12
uv pip install --python harness/.venv -r harness/requirements.txt
PYTHONPATH=. harness/.venv/bin/python -m harness.selfcheck
```

It ends with `selfcheck passed`.

The demo replays one real task from the logs in `jobs/`: the same moment of one Harness run, continued once with Sonnet's review and once with the placebo, with each arm's commands, the message it got and its hidden-test result. It needs only Python 3:

```bash
python3 -m harness.demo                  # kueue-11619, sample 2: the review led to a fix, the placebo did not
python3 -m harness.demo pyscn-548 1      # any task and sample (1-3)
```

Real runs also need a Modal account (sandboxes), an EVREN or other OpenAI-compatible key (the open model) and a Claude login (the advisor). `harness/README.md` lists every command.

## What is not in this repository

- `jobs/**/trajectory.json` (1.7 GB): it repeats what `steps.jsonl` in the same folder holds.
- `jobs/**/snapshots/`: sandbox archives used to resume runs.
- The Sonnet-alone runs' `agent/` folders: they hold Claude Code session and account files. Their results and verifier output are kept.
- `tasks/`: copies of the SWE-rebench tasks. `harness/scripts/prepare_tasks.py` and `make_tuning_tasks.py` rebuild them.
- `vendor/`: the pinned Claude Code CLI binary (2.1.308), which is Anthropic's.
- API keys, which never entered any file.
