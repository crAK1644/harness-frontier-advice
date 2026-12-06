Expose pass@k and pass^k metrics for --repeat runs

## Description

Expose pass@k and pass^k metrics in the `Summary` and `Result` types when `--repeat N` is used, so downstream consumers (Gordon's ingest pipeline, the stats dashboard) can compute statistical reliability from the wrapped-result JSON.

## Current state

`--repeat N` already works: `eval.go` duplicates each eval N times with `RepeatIndex` suffixes. The `baseline.go` comparison already collapses repeats pessimistically (pass^k — "if any repetition failed, it counts as failed"). But:

- `Result` doesn't carry `RepeatIndex` or `RepeatGroup` in the JSON output
- `Summary` doesn't compute or expose pass@k / pass^k
- The wrapped-result JSON doesn't distinguish repeat trials from distinct evals — downstream consumers see N separate sessions with `#1`, `#2` title suffixes but no machine-readable grouping

## What to do

### In `types.go`:

Add to `Result`:
```go
RepeatIndex int    `json:"repeat_index,omitempty"` // 1-based; 0 = no repeat
RepeatGroup string `json:"repeat_group,omitempty"` // eval key without #N suffix
```

Add to `Summary`:
```go
RepeatK      int     `json:"repeat_k,omitempty"`      // k used (0 = no repeats)
RepeatGroups int     `json:"repeat_groups,omitempty"`  // number of distinct evals
PassAtK      float64 `json:"pass_at_k,omitempty"`     // fraction with ≥1 pass across k trials
PassPowK     float64 `json:"pass_pow_k,omitempty"`    // fraction with all k trials passing
```

### In `scoring.go`:

Add a `computeRepeatMetrics` function:
```go
func computeRepeatMetrics(results []Result) (passAtK, passPowK float64, groups, k int) {
    // Group results by RepeatGroup
    // For each group: anyPassed? allPassed?
    // passAtK = groups_with_any_pass / total_groups
    // passPowK = groups_with_all_pass / total_groups
    // k = max repeat index seen
}
```

Wire it into `computeSummary`.

### In `eval.go`:

When building `InputSession` with `RepeatIndex`, also set `RepeatGroup` to the base eval key (title sans `#N`). Carry both through to `Result`.

### In `save.go`:

Ensure `RepeatIndex` and `RepeatGroup` are persisted in the session output so the Gordon ingest pipeline can parse them.

## Why

Without repeat metrics, every pass-rate number in the eval system has an unquantified confidence interval. A single trial on a task with 75% true success rate has a 25% chance of registering a spurious failure. pass@k (optimistic: did the agent ever succeed?) and pass^k (pessimistic: does it always succeed?) are the standard metrics for handling non-deterministic agents, per Anthropic's published eval methodology.

The `--repeat` flag already does the hard work (running N trials); this issue just makes the results machine-readable and statistically useful.

## Acceptance criteria

- [ ] `Result` JSON includes `repeat_index` and `repeat_group` when `--repeat > 1`
- [ ] `Summary` JSON includes `pass_at_k`, `pass_pow_k`, `repeat_k`, `repeat_groups` when `--repeat > 1`
- [ ] `printSummary` displays pass@k and pass^k when repeats are used
- [ ] `--repeat 1` (default) produces identical output to today (no repeat fields)
- [ ] `baseline.go` comparison still works correctly with the new fields
