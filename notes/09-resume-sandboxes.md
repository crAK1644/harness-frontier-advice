# 09 — Resuming the harness run ("+" rows) and restoring sandboxes

Covers: Table 1 caption "'+' rows resume the harness run" and the risk "restoring sandboxes for resumed runs".

## 1. What must be restored at trigger step t

1. **Agent state.** The message list up to t, the elision watermark, detector counters, consult counter, and
   step/cost/time counters. The resumed run continues counting from t, so caps mean the same thing in every
   arm. This is fully in your hands, because the loop is yours (04 §0).
2. **Sandbox state** at t: the repository working tree, plus anything else the agent changed (installed
   packages, files in /tmp, built artifacts, background processes).

Harbor gives no help with (2):
- Its trajectory loading and handoff exist only for `claude-code` and `codex`.
- Handoff "restores the native session history, not files from the trial sandbox".
- Multi-step "resume" continues a native session between task steps.

So restoring the sandbox is your code.

## 2. Options

| Option | How | Fidelity | Cost / effort |
|---|---|---|---|
| **A. Diff replay** (recommended default) | Log `git diff --binary HEAD` plus a tar of untracked files at every step. To resume: fresh sandbox from the same task image → `git apply --binary` → untar → optionally re-run env-mutating commands from the prefix (`pip/uv install`, `go mod download`, `npm i`) | Repo tree exact; outside-repo state lost unless replayed; no processes | Trivial storage (KBs); works on any provider; resumed run is a normal Harbor trial |
| **B. Modal filesystem snapshot** | At each trigger event call `sb.snapshot_filesystem()` → Image (stored as a diff from base, kept 30 days by default, `ttl=` settable). To resume: `modal.Sandbox.create(image=…)` | Whole root FS, including pip installs; no processes | Needs a custom Harbor environment (`environment.import_path`) that subclasses `ModalEnvironment`, exposes `snapshot()`, and starts from an image ID; touches the private `_sandbox` attribute, so pin the Harbor version; no list API, so track image IDs; storage price not published |
| C. Memory snapshot | `_experimental_snapshot()` | Processes too | Experimental; terminates the sandbox; 7-day expiry; no |
| D. No resume | Run each "+" arm as a fresh full run with the treatment at the trigger | n/a | ~2–3× cost, and prefix variance swamps a small advice effect; no |

## 3. Diff replay details (A)

- **Untracked files:** `git ls-files --others --exclude-standard -z | tar --null -T - -czf untracked.tgz`.
  Gitignored outputs (`__pycache__`, `.venv` inside the repo, `*.egg-info`, Go build cache) are not
  captured. Usually that only costs time; a venv the agent created inside the repo is the exception, so
  replay install commands.
- **Baseline cleanliness:** record `git status --porcelain` at task start (images may ship with untracked
  build files) and diff against it, not against an assumed-clean tree.
- **Never commit inside the sandbox** to checkpoint. A grader that extracts the patch with `git diff`
  against the base commit would see an empty diff.
- **Same image digest, working directory and environment variables** as the original run. Log the image
  digest per trial.
- **Replaying env-mutating commands:** keep a small allowlist regex (`pip install`, `uv pip`, `uv add`,
  `poetry add`, `go get`, `go mod`, `npm/yarn/pnpm add|install`, `apt-get install`) and re-run those prefix
  commands in order before handing control to the agent. Log any failure.
- **Message context:**
  - **Reviewer:** the prefix ends with the agent's submit. The first new message is the review or placebo,
    returned as the submit's observation.
  - **Rescuer:** the prefix ends at the detector firing. Advice or nudge goes where the nudge was.
  - **Planner:** the prefix ends *before* the intercepted write (the write was never executed). Advice or
    placebo is its observation.
- **Cost of resuming:** one cache-miss prefill of the restored context, e.g. 50K tokens × $0.04/M = $0.002
  on Reka or $0.012 on Parasail. Negligible.

## 4. Check fidelity before trusting it

1. **Null resume on the tuning tasks.** Resume at t with no intervention, run `git status`, the last test
   command and `pip freeze`/`go env` in both the original (logged) and resumed sandboxes, and diff the
   outputs. Fix A, or switch to B, until they match.
2. **Built-in parity check.** The rescuer placebo *is* the harness nudge, so the rescuer-placebo arm and the
   original harness suffix sample the same distribution if resumption is faithful (05 §6). Compare resolve
   rates (exploratory).
3. **Re-sample both arms.** Treatment and placebo both start from the same restored state. Never compare a
   resumed arm against the original suffix, which ran in the un-restored sandbox, for the confirmatory test.

## 5. Grading resumed runs

Run the resumed suffix as an ordinary Harbor trial of your external agent, e.g.
`--ak resume_from=<harness_trial_id> --ak resume_step=<t> --ak arm=reviewer`. Harbor's verifier then grades
the final tree exactly as for any other trial. The setup is identical for both arms, so grading noise is
shared. `harbor job regrade` can re-run verification later if the verifier changes.

## 6. Recommendation

Start with A (cheap, provider-agnostic) plus the two fidelity checks. Switch to B only if the null-resume
check shows outside-repo state matters on the tuning tasks; Python tasks whose reproduction needed
`pip install -e .` are the likely cases. Write the chosen method and the parity result into the paper.
That turns the listed risk into a measured limitation.

Sources: Harbor docs (agent capability table: resume, load trajectory, handoff; "What is restored");
Harbor `environments/modal.py`; Modal docs "Sandbox snapshots" (filesystem, directory and memory snapshots;
retention; `image_delete`; limitations).
