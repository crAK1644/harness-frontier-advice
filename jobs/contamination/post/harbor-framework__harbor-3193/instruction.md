Separate verifier silently drops the task's configured mounts, so grading differs between shared and separate

## Summary

Under `[verifier] environment_mode = "separate"`, mounts configured on the task's environment reach the agent container but not the verifier container. Nothing warns, so a task whose grading depends on a configured mount silently grades in a different environment from the one the task declares — visible only as a reward that changes when the container topology changes.

## Where

`src/harbor/trial/trial.py` at `229a474`:

- `_agent_env_mounts` returns three base binds (verifier dir, agent dir, artifacts dir) **plus** `self.config.environment.mounts`.
- `_verifier_env_mounts` returns a single bind: the trial's verifier directory.

`EnvironmentFactory.create_environment_from_config` never reads `config.mounts`; mounts arrive only through the `mounts=` argument. So in separate mode the configured mounts are dropped entirely.

## Measured

A SWE-bench Multilingual task (`apache__druid-13704`), oracle agent, same task and same artifacts, one invocation configuring one bind mount:

- `shared` → reward 1.0
- `separate` → the eval script's `uv run parser.py` reports `error: No interpreter found for Python >=3.11`, exits 2, reward 0.0

That task's eval script runs under `UV_OFFLINE=1` and `UV_PYTHON_DOWNLOADS=never`, resolving both interpreter and wheels out of a directory supplied by the mount. In shared mode the verifier runs in the agent container and finds it; in separate mode it does not.

## What we are asking for

Not mount inheritance. Making the separate verifier inherit the configured mounts would re-attach a read-write directory shared with the agent to the very container that grades the agent's work, which defeats the isolation separate mode exists to provide. We solved it on our side by baking the grading dependency into the verifier image instead.

The gap worth closing upstream is the silence. A task can declare mounts, run in separate mode, and get a different grading environment with no diagnostic anywhere. Either would be an improvement:

- log clearly, at start-up of the separate verifier environment, that configured mounts are not propagated and list them; or
- fail closed when `environment_mode = "separate"` and `environment.mounts` is non-empty, telling the author to move the dependency into `tests/`.

Happy to send a PR for whichever shape you prefer. If the current behaviour is deliberate, documenting it on `VerifierConfig.environment` would also be enough — the field's docstring currently says the verifier environment is a fresh copy of the top-level `[environment]`, which reads as though mounts come along.
