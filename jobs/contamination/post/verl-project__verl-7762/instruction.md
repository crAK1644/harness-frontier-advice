[trainer][ckpt] V1 async resume still submits warmup batches after reissuing in-flight prompts

### System Info

Reproduced by reading current main (`23af6a7a`).

Affects V1 async trainers after checkpoint resume:
- `verl/trainer/ppo/v1/trainer_base.py` (`fit` → `_reissue_inflight_prompts` then `on_train_begin`)
- `verl/trainer/ppo/v1/trainer_colocate_async.py`
- `verl/trainer/ppo/v1/trainer_separate_async.py`

### Information

- [x] The official example scripts
- [ ] My own modified scripts

### Tasks

- [x] An officially supported task in the `examples` folder (such as GLUE/SQuAD, ...)
- [ ] My own task or dataset (give details below)

### Reproduction

V1 async resume already restores TransferQueue state and re-submits in-flight prompts:

```python
# trainer_base.fit()
self._reissue_inflight_prompts()
...
self.on_train_begin()
```

`_reissue_inflight_prompts` pulls pending/running prompt groups from the restored queue and calls `agent_loop_manager.generate_sequences(...)`. That is the intended way to refill the pipeline after preemption.

Both async trainers then **unconditionally** submit more warmup batches from the already-restored dataloader:

```python
# trainer_colocate_async.py / trainer_separate_async.py
def on_train_begin(self):
    if self.config.skip.rollout_tq.enable:
        return
    num_warmup_batches = self.config.trainer.v1.<mode>.num_warmup_batches
    for _ in range(num_warmup_batches):
        self._add_batch_to_generate()
```

`SkipManager` only skips warmup when `skip.rollout_tq.enable` is on. Resume is not a skip condition. `prepare_step()` then fetches yet another batch.

User-visible effect after `resume_mode=auto` on `colocate_async` / `separate_async`:

- Extra dataloader rows are consumed that were not in-flight at save time (prompts are skipped vs. a non-preempted run).
- The replay / in-flight window is overfilled relative to the checkpointed TransferQueue state.

If TransferQueue checkpoint support is missing (`_tq_supports_checkpoint()` is false), reissue returns 0 and warmup is still the correct fallback.

#### Minimal check

1. `trainer.use_v1=true`, `trainer.v1.trainer_mode=colocate_async` (or `separate_async`), `num_warmup_batches>=1`, TransferQueue >= 0.1.9.
2. Train past at least one save with in-flight prompts (`save_freq` mid-run).
3. Resume with `resume_mode=auto`.
4. Expected: only reissued UIDs are submitted before the first step.
   Actual: reissue **plus** `num_warmup_batches` new `_add_batch_to_generate()` calls.

Not a duplicate of #7401 (SFT epoch-boundary dataloader) or #7579 (RFC for a crash-durable replay buffer). This is only the extra warmup after a successful TQ restore + reissue.

### Expected behavior

- If `_reissue_inflight_prompts()` restored at least one in-flight prompt, skip the extra warmup loop.
- If reissue returned 0 (fresh start, or no TQ checkpoint), keep the current warmup behavior.
- `skip.rollout_tq.enable` continues to short-circuit warmup as today.
