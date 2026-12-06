capture_rpc_registry.py drops 16 live registrations: _ID_LOOKBACK too short for inline anonymous ctors

## Summary

`extract_registry()` in `scripts/capture_rpc_registry.py` silently drops **16 of 187** live RPC
registrations from the bundle it parses. The misses are systematic, not random: every dropped
registration is one whose constructor arguments are **inline anonymous classes**, which pushes the rpc
id further back from the `"/Service.Method"` anchor than `_ID_LOOKBACK = 160` allows.

Found while probing the Chat & query bucket for #2283.

## Repro

Against the bundle saved on 2026-08-31 (the one the #2283 inventory was built from):

```python
from capture_rpc_registry import extract_registry
len(extract_registry(bundle))          # 171

# strict forward parse of the same file:
#   new _.xC("<id>", <ctor>, <ctor>, [ …, "/Service.Method" ])
#   scanning forward from each `new _.` to the next one
len(strict_parse(bundle))              # 187
```

No disagreements (`{}`) and nothing the script finds that the strict parse misses — these are pure
false negatives. Sweeping the lookback recovers them and plateaus:

| `_ID_LOOKBACK` | registrations parsed |
|---|---|
| 160 (current) | 171 |
| 240 | 183 |
| 320 | 186 |
| **400** | **187** |
| 600 / 1000 | 187 |

A dropped registration, for scale — the id sits ~180 chars before the path anchor:

```js
new _.dC("WJkjP",class extends _.n{constructor(a){super(a)}},class extends _.n{constructor(a){
super(a)}Xs(a){return _.io(this,_.Ru,2,a)}Lc(){return _.r(this,4)}},[_.ne,!0,_.me,
"/LabsTailwindOrchestrationService.GetSuggestedArtifactFromChat"]);
```

## The 16 missed

```
rBs0R    /LabsNotebookService.ListNotebooks
rSHHAd   BatchLoadSourcePreview          R27wvc   CopySourcesAsync
ycKzQe   CreateMultiArtifact             JVwa1c   GenerateSourceDerivatives
iy8g7b   GetInternalSources              INI1Jd   GetNotebook
PGIOzd   GetNotebookContext              WJkjP    GetSuggestedArtifactFromChat
itA0pc   GuidebookGenerateAnswer         fprTef   ListNotebooks
JKjuUb   ListSources                     XKvvEc   MutateSourceAsync
OcvKNc   NextStepSuggestions             gs7dJf   ReindexEnterpriseProject
rvNohe   StatelessGenerateDocumentGuides
```

## Root cause

`extract_registry` anchors on each `"/Service.Method"` string and scans **backward** `_ID_LOOKBACK = 160`
chars for the nearest quoted short token, taking that as the id. The comment above the constant sizes the
window for the `_.uD(id, ReqCtor, RespCtor, [flags, path])` form, "~100 chars … 160 leaves headroom for
longer minified constructor names". That assumption holds only while the ctors are *named* (`var AKb =
class …; new _.dC("wXbhsf", AKb, …)`). When the bundle inlines them as anonymous classes the two ctor
arguments are 150–400 chars of source, the id falls outside the window, and the path is skipped entirely.

## Impact

No effect on the drift alarm the script exists for: all 48 of our ids parse fine and their
CONFIRMED/ABSENT verdicts are unchanged. The damage is confined to the **UNMAPPED inventory**, and it is
biased in an unfortunate direction — inline anonymous ctors are exactly what a *dormant* registration
looks like (no named ctor because nothing references the stub), so the parser preferentially hides the
unexposed surface the inventory is meant to discover.

Concretely, #2283 inventories 123 UNMAPPED ids and lists none of the 16 above. Live probing (see the
Chat & query comment on #2283) found that at least one of them, `OcvKNc NextStepSuggestions`, **returns
real data today** on a plain `[None, notebook_id]` call; `JKjuUb ListSources` — also missing from the
inventory — was used as the known-good calibration RPC by the sources-bucket run.

There is also a latent mis-mapping risk in the same code path: `out[ids[-1]] = path` takes the nearest
preceding quoted 5–8 char token whether or not it is really a registration id. It happens to be correct
on today's bundle, but nothing checks that the token is the first argument of a `new _.xC(` call.

## Suggested fix

1. Parse **forward** from each `new _.<helper>("<id>"` to the first `"/Service.Method"` before the next
   `new _.` — the id and the path then come from the same registration by construction, which removes
   both the window-size tuning and the mis-mapping risk. (Anchoring on `new _.` re-introduces a
   dependence on the helper form; keeping the path anchor as a fallback preserves today's robustness.)
2. Minimum viable alternative: `_ID_LOOKBACK = 400`, which recovers all 16 and plateaus.
3. Add a regression test with an inline-anonymous-ctor registration fixture (`WJkjP` above is a real one).
4. Consider reporting a **parse-coverage count** — `new _.xC(` occurrences vs registrations parsed — so a
   future minifier change that widens the gap shows up as a number instead of a silently shorter inventory.

## Follow-up

After the fix, re-run the inventory for #2283 and re-bucket the 16. Three are chat-surface RPCs already
probed in that issue's Chat & query comment (`WJkjP`, `OcvKNc`, `itA0pc`); the rest — notably
`PGIOzd GetNotebookContext`, `iy8g7b GetInternalSources`, `rSHHAd BatchLoadSourcePreview` — are unprobed.
