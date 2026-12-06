client/mcp/doctor/profiler: four findings from #4165 that were scoped out and still reproduce on v4.31.4 (tenant-header cache collision, MCP skips clientHooks, doctor suggests an unrunnable read, query-param dependents undetected)

Re-filing the four findings from #4165 that were explicitly scoped out of that pass and are still reproducible on `main`.

**On the provenance, so this doesn't read as a nudge:** on #4165 you said, clearly and reasonably, *"I'm picking up findings 1, 2, and 4 only as part of the scoped sync silent-success / canonical-resource fix cluster. Findings 3, 5, 6, 7, and 8 remain out of scope for this pass."* That scoping call was the right one and I'm not asking you to revisit it. The issue was then closed as completed when #4185 merged, so the out-of-scope findings lost their tracker rather than being deferred to one. This issue just restores the tracker for the ones that still reproduce. Prioritise them however you like, including not at all.

**Verified against `main` @ `ba4e6914c3de726ff3be284c4ceb40761c95c265` (v4.31.4).** I re-checked all five before filing; one is fixed and is not re-filed (see the bottom section). Each finding below has either a runtime repro or an exact code citation, and where a defect is partly fixed I've said so rather than restating the original text.

---

## 1. A tenant-selecting header is sent on the wire but is not part of the cache key (was #4165 §5)

`canonicalRepresentationHeaders` folds only `accept`, `content-type`, `revision`, `version` and anything containing `api-version` into the cache identity (`internal/generator/templates/client.go.tmpl:1095`). Every other configured header is sent on the request (`client.go.tmpl:2174`, `for k, v := range c.Config.Headers`) but is invisible to `cacheKeyFor` (`client.go.tmpl:1014`).

That is correct for representation headers, which change the *encoding* of a resource. It is not correct for a header that selects *which* resource comes back. One MSP token addresses many customer organizations, and the tenant is chosen per invocation by header, so two invocations that differ only in tenant produce the same cache key.

`config_path` is in the key, so tenants kept in separate config files do partition. Tenants selected within one config (the common shape, since the token is the same) do not.

**Runtime repro**, generated from a minimal spec on v4.31.4:

```go
func newClientForOrg(org string) *Client {
    cfg := &config.Config{
        BaseURL: "https://api.reqflag-demo.com/v1",
        Path:    "/home/user/.config/reqflag-pp-cli/config.toml",
        Headers: map[string]string{"ManagedOrganizationId": org},
    }
    return New(cfg, 0, 0)
}
a := newClientForOrg("customer-A")
b := newClientForOrg("customer-B")
a.cacheKeyFor("GET", "/widgets", nil, nil, nil)  // 2f5508501f09f2a6
b.cacheKeyFor("GET", "/widgets", nil, nil, nil)  // 2f5508501f09f2a6  <- same
```

Control, to show the key is not simply degenerate: swapping `Accept: application/xml` in instead yields `76467db8f19dd2f9`, a different key. So the mechanism works, the whitelist is just scoped to representation.

Impact: for the cache TTL, one tenant is served another tenant's rows. Of the five findings this is the one I'd call user-visible-harmful rather than papercut.

The MCP surface is not affected: `newMCPClientFromConfig` sets `c.NoCache = true`.

**Suggested fix:** a spec-declared per-request tenant header that the generator both injects and folds into the cache key. The `EndpointTemplateVars` block a few lines below in the same function already does exactly this for the path-templated flavour of tenancy, with a comment naming the same hazard - this would be the header-shaped sibling of that.

## 2. The MCP server cannot see `clientHooks`, so per-connector client wiring is silently CLI-only (was #4165 §6)

`(*rootFlags).newClient` runs a hook chain before returning (`root.go.tmpl:967`):

```go
for _, hook := range clientHooks {
    if err := hook(c); err != nil { return nil, err }
}
```

`clientHooks` is declared at `root.go.tmpl:167-173` and is documented in-template as the extension point for *"preserved package-local extensions"* - that is, exactly the hand-authored per-connector customization that is meant to survive regeneration.

`newMCPClientFromConfig` (`mcp_tools.go.tmpl`) calls `client.New` directly and runs no hooks. In generated output the two live in different packages (`internal/cli` vs `internal/mcp`) and `clientHooks` is unexported, so the MCP side cannot reach it even deliberately. `bindPlatformClient` is likewise CLI-only.

Verified on generated output: `grep -rn "clientHooks\|registerClientHook" internal/mcp/` returns nothing, while `internal/cli/root.go` has the var at :140 and the loop at :717.

Impact: any connector that wires client behaviour through a hook (in our case tenant headers, which is how finding 1 shows up in practice) has it on the CLI surface and missing from the MCP surface, with nothing detecting the drift.

**Suggested fix:** one exported client-construction entry point both surfaces call, or an exported hook registry in a package both can import.

## 3. `doctor` suggests a read command that exits 0 without dialing the API (was #4165 §7)

Partly fixed since 4.30.2, and credit where due: `isSuggestableReadLeaf` now requires the `pp:endpoint` annotation (so `feedback list` / `profile list` are correctly excluded) and rejects any `Use` containing `<` or `[` (so required *positionals* are excluded). Both of those were real holes and they're closed.

The remaining hole is a required **non-positional** flag. `endpointHasRequiredInput` (`internal/generator/generator.go:7986`) is true when a param is `Required && !Positional`, and the generated `RunE` then returns `cmd.Help()` on bare invocation (`command_endpoint.go.tmpl:105`). `isSuggestableReadLeaf` inspects `Hidden`, `HasSubCommands`, `Runnable`, the annotation, the verb, `Use`, and the `Args` validator - none of which can see a required flag. So such a command is still suggestable.

**Runtime repro on v4.31.4.** Spec: one resource, two endpoints (so `list` stays a subcommand rather than being promoted), where `list` has one required non-positional query param:

```yaml
resources:
  widgets:
    endpoints:
      list:
        method: GET
        path: "/widgets"
        params:
          - {name: organization_id, type: string, required: true}
      get:
        method: GET
        path: "/widgets/{widget_id}"
        params:
          - {name: widget_id, type: string, required: true, positional: true}
```

Result:

```
suggestReadCommand(root) -> "widgets list"

$ reqflag-pp-cli widgets list
List widgets for an organization

Usage:
...
$ echo $?
0
```

`doctor` renders that as ``present, not verified. Run `reqflag-pp-cli widgets list` to confirm the token works end-to-end.`` The user runs it, sees help and exit 0, and reads it as the token being fine. No request is made.

Correctly scoped: machine callers are already safe. `widgets list --json` exits 2 with `{"error": "requires input", ...}`. This is a human/default-mode issue only, which is also the mode `doctor`'s suggestion string is written for.

**Suggested fix:** have the guard consult required-flag state as well (either `MarkFlagRequired` so cobra exposes it, or an annotation the generator emits when `endpointHasRequiredInput` is true), and prefer a candidate with no required input over the first alphabetical match.

## 4. A dependent resource keyed by a query param is never detected (was #4165 §8)

`detectDependentResources` -> `dependentPathContext` (`internal/profiler/profiler.go:1754` and below) begins with `firstPathParam(entry.meta.Path)` and returns false immediately when the path has no `{placeholder}`. Upstream of that, an endpoint only enters the `parameterized` map at all when `strings.Contains(endpoint.Path, "{")` (`profiler.go:600`). So a child collection whose parent key arrives as a required *query* parameter can never become a dependent resource.

**Observed on generated output.** Spec with `organizations` (flat list) plus `application_files` whose list takes a required `organization_id` query param:

```
defaultSyncResources()    -> ["organizations"]
knownSyncResourceNames()  -> ["application_files", "organizations"]
```

and `grep -n "ParentResource\|dependentResources" internal/cli/sync.go` finds no parent-child wiring. `application_files` is registered flat, never as a child of `organizations`, so it can't be enumerated per parent.

**This is materially better than when #4165 was filed** and worth recording: `hasRequiredScopeParams` now sets `SkipDefaultSync`, so these resources are excluded from a default `sync` instead of failing inside it. The silent-failure half is gone. What remains is that the data is simply unreachable by sync without hand-declaring a walker.

There is also now a supported escape hatch, which may make this low priority: `x-pp-sync-walker` with an explicit `key_param` handles the query-param case, and #3816 fixed actually sending it. So the gap is auto-detection only.

Honest scope note: I did not get a matched path-placeholder control to register in the same hand-authored spec, so treat the code citation as the primary evidence for the auto-detection claim and the generated-output listing as corroboration. The original observation came from ThreatLocker, where `application-files` (`applicationId`) and `maintenance` (`computerId`) both take the parent key as a query param.

**Suggested fix:** treat a required query param whose name matches a known parent resource's key field as a dependent-resource relationship, i.e. the same inference already applied to path placeholders.

---

## Not re-filed: #4165 §3 is fixed

`--research-dir` re-emitting implemented novel commands as TODO scaffolds is fixed on v4.31.4 and I'm recording the receipts so nobody re-derives it:

- `TestGenerateCmdForcePreservesImplementedNovelScaffoldAndStandaloneFiles` (`internal/cli/generate_test.go:1184`) runs `generate --research-dir --force` twice with the scaffold body hand-implemented in between and asserts it survives verbatim and contains no `TODO: implement novel feature`. It passes at `ba4e6914`: `ok github.com/mvanhorn/cli-printing-press/v4/internal/cli 11.165s`.
- The second half of that finding is closed too: `dogfood.go:515` calls `novelFeatureHasStubMarker`, so a scaffold no longer counts toward `novel_features_built` on the strength of answering `--help`.

## Method

Each finding was re-checked against `ba4e6914` before filing rather than carried over from #4165. Findings 1 and 3 have runtime repros built by generating a throwaway CLI from a minimal spec with the v4.31.4 binary; finding 2 is a citation plus a grep over generated output; finding 4 is a citation plus generated-output corroboration. Happy to attach the throwaway specs if useful.

Downstream context, for anyone tracing this: Servosity/msp-skills#208, #217, #222.
