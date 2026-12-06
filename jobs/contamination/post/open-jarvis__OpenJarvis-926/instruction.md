Feature: You.com web_search engine with a keyless zero-config default

### Problem Statement

`web_search` is effectively single-provider. `WebSearchTool` reads `TAVILY_API_KEY` and calls Tavily directly; when that raises for any reason — including no key being set — a bare `except Exception` drops to a DuckDuckGo HTML scrape:

https://github.com/open-jarvis/OpenJarvis/blob/main/src/openjarvis/tools/web_search.py

Two consequences:

1. **There is no zero-config API-backed path.** A fresh install with no keys gets the DDG scrape, which is rate-limited, unranked, and returns a one-line `body` per hit. For a framework whose whole premise is that everything else runs locally, the one primitive that *cannot* run locally degrades to the weakest available option unless the user goes and gets a paid key.
2. **The fallback is silent.** `logger.debug` is the only signal, so a typo'd key looks identical to a working install with quieter results. `metadata["engine"]` records it, but nothing surfaces it.

Separately, `execute()` short-circuits to `_fetch_url()` when the query contains a URL, and that path is a regex HTML strip (`<script>`/`<style>` removal, tag strip, 6000-char truncate). It works, but it's the weakest link in the `deep_research` path, where full page text matters more than snippets.

### Proposed Solution

Add You.com as a selectable `web_search` engine, with the keyless tier as the zero-config default. Happy to build and maintain this.

**1. Provider selection.** Introduce an explicit engine choice rather than another `try/except` layer — resolution order stays deterministic and observable:

- configured engine, else
- first engine with credentials present, else
- keyless You.com, else
- DuckDuckGo.

**2. Keyless as the no-key default.** You.com's search endpoint serves unauthenticated requests on a rate-limited free tier — no key, no account. The proposition here isn't "a fifteenth paid provider"; it's that a fresh clone with zero configuration gets ranked results with multiple extracted passages per hit instead of an HTML scrape. Setting `YDC_API_KEY` lifts the limits, but nothing breaks without it.

**3. Contents API for the URL path.** Where `_fetch_url` currently regex-strips HTML, You.com's Contents API returns extracted markdown. I'd wire it as an opt-in upgrade to that branch, leaving the existing fetch as the fallback so there's no new hard dependency on it.

**Two design questions I'd rather settle here than in review:**

**`TOOL_CREDENTIALS` has no notion of an optional key.** It's `dict[str, list[str]]` — `"web_search": ["TAVILY_API_KEY"]` — so anything listed reads as required, and the Settings UI and `jarvis doctor` treat it that way. A keyless-capable engine has no way to say "this key is an upgrade, not a prerequisite." I'd suggest a small optional/required distinction; open to whatever shape you prefer.

**`data_boundary_audit.py` keys egress off credentials, which misses keyless egress.** Today:

```python
"TAVILY_API_KEY": ("Tavily web search", {"tavily", "web_search"}),
```

A keyless provider sends the user's query off-device with no credential involved, so a credential-keyed map is structurally blind to it. Given how central the data-boundary story is here, I don't want to add an egress path the audit can't see. I'd extend the audit so an engine can declare egress independent of credentials — which also covers the existing DuckDuckGo fallback, which has the same gap today.

**Surfaces touched:** `tools/web_search.py`, `core/credentials.py`, `security/data_boundary_audit.py`, `tests/tools/test_web_search.py`, `pyproject.toml` (optional extra), plus docs (`getting-started/quickstart.md`, `getting-started/configuration.md`, `user-guide/deep-research.md`) and Settings → Tools → Web Search in the frontend. I'd keep the frontend and docs as follow-ups if you'd rather review the tool change on its own.

**On evaluation:** I don't think a provider swap should be taken on faith, and I'd rather not pick my own benchmark. If you have a preferred harness — the LiveResearchBench / DeepResearchBench setups already in the repo seem like the natural fit — tell me the metric and I'll run it and publish the numbers in the PR, whichever way they come out. Given the Intelligence Per Watt framing, answer quality per call seems more relevant than raw recall, but that's your call to make.

### Primitive Area

Tools

### Alternatives Considered

- **Leave Tavily as the only API engine and improve the DDG fallback.** Doesn't fix zero-config quality; the scrape is fragile and unranked regardless of formatting.
- **Add You.com as a plain second key-gated provider.** Simplest patch, but it gives up the actual benefit — a good default for users who never configure anything — and adds a provider without addressing the required-vs-optional credential gap.
- **A general multi-provider plugin interface.** Cleaner long-term, much larger diff, and speculative until there's a second and third engine to generalize from. I'd rather add one engine behind a narrow seam and let the abstraction emerge if more follow.
