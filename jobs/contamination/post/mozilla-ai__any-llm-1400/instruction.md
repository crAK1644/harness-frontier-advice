feat(azureopenai): migrate provider to Azure v1

## Desired behavior

Make Azure OpenAI v1 (`/openai/v1/`) the default for the `azureopenai` provider, using one consistent client configuration rather than adding a separate route for Files. Preserve Azure API-key and Microsoft Entra authentication, including token refresh, explicit endpoint/credential precedence, and caller-supplied transport options.

Audit every advertised capability, including Chat Completions, Responses, embeddings, model listing, images, and audio. Verify v1 support before changing defaults; document any unsupported operations, compatibility decisions for dated `api_version` and deployment options, and migration steps rather than silently removing functionality.

## Why

Complete this migration and its Azure CI verification before resuming #1397. Files support should then reuse the provider's v1 client instead of maintaining a Files-only exception alongside dated Azure routes. Files implementation remains in #1397.

## Notes

- Prior work: #1348 attempted this migration but was automatically closed for a missing PR checklist and never merged. Review its implementation and unresolved live-verification gaps before starting over.
- Add unit tests for routing, configuration, authentication/token refresh, errors, sync/async behavior, and streaming cleanup. Run live Azure integration tests for supported operations in CI; record results and explicit reasons for missing-credential or unavailable-service skips. Repository lint/type checks and unit tests must pass.
- References: [Microsoft's v1 migration guide](https://learn.microsoft.com/en-us/azure/foundry/openai/api-version-lifecycle), [Azure v1 Files reference](https://learn.microsoft.com/en-us/rest/api/microsoft-foundry/azureopenai/files), and Azure integration-test issue #387.
