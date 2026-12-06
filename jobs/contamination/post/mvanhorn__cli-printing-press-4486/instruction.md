spec-parser: a spec parse failure is reported as a GraphQL error, and `type <word>` in description prose triggers the misdetection

## What happened

`generate --spec <internal-yaml>` failed with:

```
Error: parsing spec internal-spec.yaml: no GraphQL root operation types found:
looked for query type "Query" and mutation type "Mutation"
```

The spec is valid internal YAML (`name:`, `base_url:`, `resources:`) and declares no
GraphQL anything. Bisection narrowed the cause to a single param description:

```yaml
- name: payment_type
  description: Free-text payment type label. The accepted value set is undocumented.
```

Changing that one word — `type` -> `kind` — flipped the whole 2,871-line file from reject
to accept, with nothing else altered.

## Root cause

Two compounding defects in format detection:

1. The detector matches the GraphQL SDL construct `type <Name>` inside **description
   strings**, where it carries no structural meaning.
2. When internal-YAML parsing fails for any reason, the chain falls through to the GraphQL
   parser and surfaces *its* error. The message names a format the author never chose and
   hides the real cause. A separate failure in the same run (two resources declaring the
   same method+path) produced the identical GraphQL error, which is how long the second
   diagnosis took.

## Why this generalizes

The trigger is ordinary English, not an API property. "payment type", "content type",
"record type", "media type", "account type" are all natural in a parameter description.
Any hand-authored internal spec is exposed. Evidence here is one API, stated plainly; the
mechanism is not vendor-specific.

## Acceptance criteria

- positive: an internal spec containing `description: "Free-text payment type label"` parses
- positive: an internal spec with a genuine structural error reports **that** error, naming
  internal YAML — not "no GraphQL root operation types found"
- negative: a real GraphQL SDL document still parses as GraphQL

## Scope boundary

Does not change the internal spec schema; does not touch OpenAPI detection.

## Workaround used

Scrubbed `type|schema|mutation|query|enum|interface` from `description`/`example`/`happy_args`
prose (25 substitutions). That workaround then **corrupted a flag name** —
`happy_args: --type=customers` became `--kind=customers` — which only surfaced in the live
dogfood matrix. Worth noting as the cost of the fallback.

---
Component: `internal/spec` · reproduced on v4.31.2


