generator: hints and help assert capabilities the emitted CLI lacks (no-op sync, auth on auth.type:none)

> Filed by `/printing-press-retro` from a **ufcstats** run (scorecard 96/100, verify 100%, live dogfood 155/155). Two HTML sources, no OpenAPI spec, `auth.type: none`.

## What happens

Generated hints and help text assert capabilities the emitted CLI does not have. Two instances of one pattern, both from the same run:

**1. Hints name a `sync` that is a no-op.** Roughly twenty hints across `doctor`, `search`, `analytics`, `data_source`, `sync_hint`, and `internal/mcp/tools.go` ended in "run `<cli> sync`". This CLI's `defaultSyncResources()` is deliberately empty (on-demand per-entity backfill, a scraped source where bulk crawling is inappropriate). A first-run user ran `doctor`, was told to sync, ran `sync`, and got `total_records: 0` with no path forward. The two messages contradicted each other.

**2. Auth language on a no-auth CLI.** Root help said "run doctor to verify auth and connectivity", and `doctor --fail-on warn` advertised "credential/path warnings" — on a CLI with `auth.type: none` that holds no credentials and cannot raise an auth warning or an auth exit code.

## Impact

(1) is a dead end on first run — the worst moment to contradict yourself. (2) is not merely cosmetic: `doctor --fail-on warn` advertises an exit condition that can never fire, so a script gating on it is checking for something that does not exist.

Both live in generated files, so the local fix (six files plus tests plus `SKILL.md`) is reverted by every regen.

## Root cause

Hint and help strings are emitted as fixed text rather than derived from what the generator actually emitted — **even though the generator holds both facts at generation time**: the contents of `defaultSyncResources()` and `auth.type`. It is not guessing, it is ignoring available input.

## Durable fix

Derive the text from the emitted surface:

- If `defaultSyncResources()` is empty, emit no hint naming a bare `sync`.
- If it is partial, name the invocation that works (`sync --resources a,b`). On this CLI `sync --resources events,fighters` genuinely populates 25 events — the bare form was the only broken one.
- If `auth.type` is `none`, drop auth language from root help and drop the credential warning class from `doctor`'s advertised warnings and exit codes.

No behavioral change — text derivation only.

## Acceptance criteria

- positive: a CLI with empty `defaultSyncResources()` emits no hint naming a bare `sync`; with a partial surface, hints name the working `sync --resources ...` form.
- positive: a CLI with `auth.type: none` emits no auth language in root help and advertises no credential warning class in `doctor`.
- negative: a CLI with a populated sync surface and bearer auth keeps both unchanged.

## Related issues

- #3405 — generated `SKILL.md` auth block naming env vars the binary doesn't read. Same class: emitted text drifting from the emitted surface.
- #3783, #3779 — sync-hint subsystem emitting dead flags and failing tests when disabled. Adjacent: the sync-hint surface not tracking what was actually emitted.
- #2586 — no convention for signalling an empty/unsynced store in local-store commands. The user-facing other half of (1).

---

*Intended labels (the filing account lacks label permissions on this repo): `source:retro`, `bug`, `priority:P2`, `comp:generator`.*
