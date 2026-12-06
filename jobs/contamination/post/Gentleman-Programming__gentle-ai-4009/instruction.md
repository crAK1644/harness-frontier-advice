bug(sdd): status has no positive archived terminal projection — an archived change reports as not found / sdd-new

### Pre-flight Checklist

- [x] I have searched [existing issues](https://github.com/Gentleman-Programming/gentle-ai/issues) and this is not a duplicate
- [x] I understand that PRs will be rejected if the linked issue does not have `status:approved`

### 📝 Bug Description

Native SDD status has no positive archived terminal projection. After a change is archived, `sdd-status` represents completion only negatively:

- OpenSpec store: an archived change (folder moved to `openspec/changes/archive/YYYY-MM-DD-<change>`) resolves through `blockedStatus(..., "sdd-new", ["Active OpenSpec change not found: <change>."])` — `internal/sddstatus/status.go:521`. The archive location is known to the store layout, yet status reports the change as **not found**.
- Engram store: the only archived handling (`internal/sddstatus/status.go:917-924`, from #3480) sets `Dependencies.Archive = all_done` and `NextRecommended = "sdd-new"`, but still reports through the **blocked** channel with a prose reason naming the archive report. That is suppression of re-routing, not a projection.
- The `gentle-ai.sdd-status/v2` contract surface (`internal/sddstatus/status_v2.go:12-35`) has no archived/terminal field and no archive-location field; `grep -n "Archived" internal/sddstatus/*.go internal/cli/*.go` (non-test) has zero hits.

A consumer that just completed a full SDD cycle cannot distinguish "this change was archived successfully, here is the artifact" from "this change never existed" without hand-built mechanical proof (checking the active path is absent, finding the dated archive folder, diffing specs).

### 🔄 Steps to Reproduce

1. Complete an SDD change through archive in OpenSpec mode (the change folder moves to `openspec/changes/archive/YYYY-MM-DD-<change>`).
2. Run `gentle-ai sdd-status` for that change name.
3. Observe a blocked status with "Active OpenSpec change not found" and `nextRecommended: sdd-new`; nothing exposes the archive location or an archived terminal state.

### ✅ Expected Behavior

Status projects explicit completion: a positive archived terminal state carrying the archive artifact location (e.g. `archived: { path: openspec/changes/archive/YYYY-MM-DD-<change> }`), with no `sdd-new` recommendation and no blocked channel. Matches gentle-pi #535 acceptance criterion: "Post-archive status exposes explicit completion and the archived artifact location."

### ❌ Actual Behavior

The archived change is reported as missing (OpenSpec) or as blocked with a prose hint (Engram). In the gentle-pi #535 end-to-end journey (row 8, cluster B) the runtime had to build independent mechanical proof of archive completion: active path absent, dated archive present, report present, canonical spec byte-identical.

### Gentle AI Version

v2.5.0-rc.3 (re-verified on current main)

### Operating System

Linux (Other)

### AI Agent / Client

Other

### 📋 Affected Area

CLI (commands, flags)

### 💡 Logs / Error Output

_No response_

### Additional Context

- `internal/sddstatus/engram_archived_test.go` asserts only negatives (`NextRecommended != archive`, `Dependencies.Archive != ready`); nothing asserts a positive archived state.
- gentle-pi shipped a Pi-side archived projection in gentle-pi#538; the native contract remains without one, so every other runtime still reconstructs completion by hand.
- Related (not duplicates): #3480 (closed — suppression of re-routing), #3008 (closed — discovery exclusion), #3123/#3538 (closed — verify→archive routing).
- Umbrella evidence: Gentleman-Programming/gentle-pi#535, cluster B.
