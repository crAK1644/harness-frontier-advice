[ENH][auto] duplication-percentage-clamped-at-scoring-threshold: reported code_duplication_percentage is capped at 30% so heavily-duplicated projects are indistinguishable

**Track**: tuning (reported-metric accuracy)

## Summary

`code_duplication_percentage` is clamped to the scoring saturation constant before being stored, so it stops being a measurement. Any project whose true fragment-clone ratio exceeds 30% reports **exactly `30.0`** — indistinguishable from any other such project, whether the real figure is 31% or 95%.

The clamp is **redundant for scoring**: `DuplicationPenalty` already saturates internally. Removing it changes no score and only fixes the reported number.

## Evidence

On `jodal/pykka@30af213` (21 files analyzed), the clone statistics and the summary disagree:

```json
"statistics": { "total_fragments": 61, "total_clones": 32 },
"summary":    { "code_duplication_percentage": 30, "duplication_score": 0 }
```

True ratio is `32 / 61 = 52.46%`, reported as `30.0`. The terminal summary prints `8.6%`-style text from this same field:

```
Duplication:      0/100 ❌  (30.0% fragments cloned, 3 groups)
```

The clamped value reaches every output surface: JSON (`domain/analyze.go:263`), terminal (`cmd/pyscn/analyze.go:549`), HTML (`service/analyze_html.go:435`, `:954`), and CSV (`service/analyze_formatter.go:202`).

## Root cause

`app/analyze_usecase.go:991`:

```go
if totalFragments > 0 && totalClones > 0 {
    summary.CodeDuplication = math.Min(domain.DuplicationThresholdHigh, float64(totalClones)/float64(totalFragments)*100)
}
```

`DuplicationThresholdHigh = 30.0` (`polyscan/core@v0.2.4/domain/scoring.go:20`, the version pinned at `go.mod:24`) is reused for two different jobs: as this input cap, and as the saturation point of the scoring curve. The comment directly above the line states it "Measures what proportion of all code fragments are involved in duplication" — which the clamp makes false.

The clamp is unnecessary because `DuplicationPenalty` (`polyscan/core@v0.2.4/domain/scoring.go:96-108`) already caps itself:

```go
penaltyRange := DuplicationThresholdHigh - DuplicationThresholdLow
penalty := (duplicationPercent - DuplicationThresholdLow) / penaltyRange * 20.0
if penalty > 20.0 {
    penalty = 20.0
}
```

So `DuplicationPenalty(30.0) == DuplicationPenalty(52.46) == 20`. `calculateDuplicationPenalty` (`domain/analyze.go:433`) just forwards to it.

## Repro

Any project above ~30% fragment-clone ratio. Verified with a synthetic case (5 near-identical functions among 15 fragments, true ratio 33.3%) run through the real binary — it also reported exactly `30.0`, confirming the clamp fires generically rather than being specific to one repo.

## Proposed change

Drop the `math.Min` at `app/analyze_usecase.go:991` and let `CodeDuplication` carry the true ratio:

```go
summary.CodeDuplication = float64(totalClones) / float64(totalFragments) * 100
```

`DuplicationPenalty`'s own clamp preserves the existing saturation behaviour, so **no score changes**. Only the reported percentage becomes accurate.

## Verification

Survived refutation — an independent pass confirmed the redundancy claim by reading `DuplicationPenalty`, reproduced the clamp on a synthetic repo with the real binary, audited every consumer of `CodeDuplication` (none assume a `<= 30` bound; the only width-styled HTML bar uses a separately-normalized per-type percentage at `analyze_html.go:993`), and found no doc, comment, or CHANGELOG entry asserting the cap is intentional. `git log -S` shows it was carried over unchanged in commit `4faf98f` ("fix(score): change duplication metric from group density to fragment ratio"), i.e. copy-paste carryover rather than a deliberate decision. `domain/analyze.go:325-326` validates only `0-100`, with no `<= 30` constraint anywhere.

## Impact / effort / confidence

- **Impact**: medium — no score changes, but the headline duplication figure shown in every report format is wrong for exactly the projects with the most duplication, and it silently destroys the ability to track duplication over time or compare projects once past 30%.
- **Effort**: small (one line)
- **Confidence**: high

pyscn version: `v1.30.0-2-g5eb0bd9`

Found via the pyscn-enhancement-audit skill in repo `jodal/pykka@30af2130c66936762cc68ef06ecfe850d8bc9fee`.
