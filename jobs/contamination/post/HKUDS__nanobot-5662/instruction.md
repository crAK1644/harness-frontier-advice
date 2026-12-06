feat(providers): send x-opencode-session header for OpenCode Zen/Go session affinity (required after 2026-09-06)

### Problem / Motivation

OpenCode's official announcement ([@opencode on X, Sep 3, 2026](https://x.com/opencode/status/2095410501400289576)):

> Some tools using OpenCode Go are missing the `x-opencode-session` header which prevents optimization of prompt caching. If impacted you will receive an email soon with personalized suggestions on how to fix. **Starting 09/06 requests missing this header may error.**

nanobot's OpenCode providers (`opencode` / `opencode_zen` / `opencode_go`) — and any custom provider aimed at `opencode.ai` — currently send only the generic `x-session-affinity` default header (a per-process random UUID). That header does not activate OpenCode's backend affinity / prompt-cache routing, and no conversation-scoped session header is sent at all today.

This is time-sensitive: the announced cutoff (2026-09-06) is two days away.

### Proposed Solution

Detect OpenCode targets and send a per-request `x-opencode-session` header:

- **Target detection**: registered `opencode*` provider specs, or any API base URL containing `opencode.ai` (covers custom providers pointed at the relay).
- **Header value**: the stable conversation-scoped `session_id` from `ProviderCallContext` — the same routing key the Codex provider already consumes for `prompt_cache_key`, so backend affinity stays consistent within one conversation while different conversations spread across backends.
- **Coverage of all three request surfaces**: non-streaming chat-completions, streaming chat-completions, and the Responses API path (including compaction-fallback retries).
- **Composition, not replacement**: injected via the OpenAI SDK's per-request `extra_headers`, which the SDK merges over client-level `default_headers` (verified against openai 2.26.0 `_base_client.py: _merge_mappings`). Existing `x-session-affinity`, OpenRouter attribution headers, and user-configured `extraHeaders` are all preserved.

Implementation is complete and tested locally; a PR will follow right after this issue:

- `nanobot/providers/openai_compat_provider.py`: `_opencode_affinity_headers()` + threading through `_build_kwargs` / `_create_response_with_compaction_fallback`
- `tests/providers/test_opencode_provider.py`: enabled/disabled detection matrix + one header-injection test per request surface
- Verified: `ruff` clean, full provider suite (1004 passed), `basedpyright` strict (0 issues)

### Related Component

LLM Provider