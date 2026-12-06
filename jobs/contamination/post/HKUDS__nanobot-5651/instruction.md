[WebUI] Channel locale registry drops a locale (e.g. `en`) when two locales load concurrently at startup

### Bug Description


`loadChannelLocale()` in `webui/src/channel-plugins/locale-registry.ts` captures or creates the per-channel translation map at call time:

```ts
const translations = translationsByChannel.get(channel) ?? new Map();
// ... async work ...
translations.set(locale, messages);
translationsByChannel.set(channel, translations);
```

Meanwhile `initializeI18n()` in `webui/src/i18n/index.ts` loads the startup locales **concurrently**:

```ts
const startupLocales = initialLocale === fallbackLocale
  ? [fallbackLocale]
  : [fallbackLocale, initialLocale];   // ["en", "zh-CN"] for any non-English user
await Promise.all(startupLocales.map(loadLocaleResources));
```

When the user's initial locale differs from the fallback (`en`) — e.g. any visitor with a stored `zh-CN` locale — `loadChannelLocale()` is invoked for `en` and `zh-CN` **in parallel for every channel package**. Both calls find no existing map, each creates its own `new Map()`, and the one that finishes later overwrites the map registered by the other. One locale's messages are silently lost from the registry for every channel (in practice the loser is usually `en`, leaving 9 of 10 supported locales).

Consequences:

- `registeredChannelLocales()` reports incomplete locale maps, so `channelLocaleMessages(channel, "en")` returns `undefined` and channel setup labels can fall back incorrectly for affected users.
- The bundled vitest suite fails (4 files / 11 tests) once the initial locale is not `en` — e.g. after changing `defaultLocale` to `zh-CN` in `webui/src/i18n/config.ts`, or for any test run that starts up with a non-English stored locale:
  - `src/tests/channel-locale-registry.test.ts` › "loads every supported locale from every built-in channel package" — channel maps contain 9 locales, missing `en`
  - `src/tests/channel-locale-registry.test.ts` › "keeps structural UI definitions aligned with English locale keys" — "dingtalk English messages: expected undefined to be defined"
  - `src/tests/settings-channels.test.tsx` (7 failures), `src/tests/settings-system.test.tsx` (1), `src/tests/channel-identity.test.ts` (1)

This is a latent race that exists on `main` for any non-English user; it is not tied to a specific channel.

### Steps to Reproduce

1. Source checkout, then:
   ```
   cd webui
   npm install
   ```
2. In `webui/src/i18n/config.ts` change `defaultLocale` from `"en"` to `"zh-CN"` (equivalently: prime `localStorage["nanobot.locale"] = "zh-CN"` before startup, which any real zh-CN user already has).
3. Run:
   ```
   npx vitest run src/tests/channel-locale-registry.test.ts
   ```
4. Two tests fail; the assertion shows a channel map with 9 locales and no `en`:
   ```
   expected [ 'es', 'fr', 'id', 'ja', 'ko', …(4) ] to deeply equal [ 'en', 'es', 'fr', 'id', 'ja', …(5) ]
   dingtalk English messages: expected undefined to be defined
   ```

Minimal repro of the race itself (any channel, no test framework required beyond vitest setup):

```ts
import { initializeI18n, loadAllLocaleResources } from "@/i18n";
import { registeredChannelLocales } from "@/channel-plugins/locale-registry";

await initializeI18n();          // startup loads ["en", "zh-CN"] concurrently
await loadAllLocaleResources();  // en's channel loads are already cached, so en is never re-registered
const dingtalk = registeredChannelLocales().get("dingtalk");
console.log([...dingtalk.keys()]); // 9 locales, "en" missing
```

### Expected Behavior


`registeredChannelLocales()` should contain all 10 supported locales for every channel, regardless of load order or concurrency; the vitest suite should pass for non-English default/stored locales.

### Relevant Logs

```shell
FAIL src/tests/channel-locale-registry.test.ts > channel locale registry > loads every supported locale from every built-in channel package
AssertionError: expected [ 'es', 'fr', 'id', 'ja', 'ko', …(4) ] to deeply equal [ 'en', 'es', 'fr', 'id', 'ja', …(5) ]
  ❯ src/tests/channel-locale-registry.test.ts:60:42

FAIL src/tests/channel-locale-registry.test.ts > channel locale registry > keeps structural UI definitions aligned with English locale keys
AssertionError: dingtalk English messages: expected undefined to be defined
  ❯ src/tests/channel-locale-registry.test.ts:84:55

Test Files  4 failed | 69 passed (73)
     Tests  11 failed | 1117 passed (1128)
```

### nanobot Version

0.3.0 (source checkout of `main`)

### Python Version

3.12

### Operating System

Windows

### Channel / Platform

WebSocket

### LLM Provider

Other (specify below)

### Configuration (Optional)

```yaml

```

### Additional Context


- Affected file: `webui/src/channel-plugins/locale-registry.ts` (`loadChannelLocale`), triggered by the concurrent startup load in `webui/src/i18n/index.ts` (`initializeI18n`).
- The bug predates any `defaultLocale` change: on stock `main` (`defaultLocale = "en"`) it silently affects every user whose stored locale is not `en`, because `startupLocales` is `["en", "<user locale>"]` for them.
- I have a local patch (the diff shown above) and can open a PR if you'd like.