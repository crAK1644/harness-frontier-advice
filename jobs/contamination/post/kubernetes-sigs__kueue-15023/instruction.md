A limits-only container is accounted by the LimitRange defaultRequest instead of its limits

/kind bug

## What happened

`AdjustResources` applies the namespace LimitRange defaults before copying
limits into missing requests (`pkg/workload/resources.go`: `handlePodOverhead`
→ `handlePodLimitRange` → `handleLimitsToRequests`). When a container declares
only `limits` and the namespace has a LimitRange with `defaultRequest`, the
default fills the empty `requests` first and the limits copy then finds the
slot occupied (`MergeResourceListKeepFirst`), so the Workload is accounted by
the default.

The real Pod resolves the same situation in the opposite order: requests
default from limits at the API level (Pod defaulting), before the LimitRange
admission plugin ever sees the Pod — a limits-only container always requests
its limits ([docs](https://kubernetes.io/docs/concepts/configuration/manage-resources-containers/#requests-and-limits)).

So Kueue admits by a smaller number than the Pods will actually request:
quota overcommit.

## Reproduction

Integration spec on current `main`: a namespace LimitRange with
`defaultRequest: cpu=1`; a Workload with a single container setting only
`limits: cpu=3`. The Workload is admitted and the ClusterQueue books:

```
- Total: 1   (booked — the LimitRange default)
+ Total: 3   (what the created Pods will actually request)
```

The Pods created after admission request `cpu=3` each (requests are copied
from limits by API defaulting), while the ClusterQueue accounts `cpu=1`.
I can share the spec in a PR.

## Suggested fix

Swap the order in `AdjustResources`: copy limits into missing requests first,
then apply the LimitRange defaults to whatever is still unset — mirroring the
API server, where object defaulting runs before admission plugins. The probe
spec above turns red→green with the swap.

Related: another instance of the `AdjustResources` fragility discussed in
#14964 (alongside #10158, #9939, and #14433).

---

The analysis and the reproduction were done with AI assistance (Claude); I
reviewed and verified the ordering in code and the red test result.
