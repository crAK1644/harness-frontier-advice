bug: uvicorn keep-alive timer is not cancelled on abnormal connection_lost — every RST-closed request leaks its protocol graph for --timeout-keep-alive (7200 s) -> 2 GiB memcg OOM 2026-09-03

## Summary

Behind a reverse proxy, **every** completed HTTP/1.1 request leaks its uvicorn protocol object graph (protocol, transport wrapper, `RequestResponseCycle`, ASGI scope with all request headers) for the full `--timeout-keep-alive` window. With codex-lb's 7200 s default this drove a 2 GiB memcg OOM of the app container in production on 2026-09-03.

## Incident

- 2026-09-03 07:03 UTC, image `v1.25.0-beta.1` (python 3.14.7, uvicorn 0.52.4, uvloop 0.22.1, `workers=1`, 2x Neoverse-N1): app container hit its 2 GiB memcg limit and was auto-restarted.
- Trigger: API-key traffic surge (16k-20k req/h vs a normal peak of ~8.6k). CPU pegged at 97-101% at ~10k req/h; event-loop lag warnings ~50/h.
- Heap probe before the restart (~2 h uptime, `gc.get_objects`): 1.25M objects, ~18k retained `HttpToolsProtocol` / `RequestResponseCycle` / `TCPTransport` graphs, `asyncio.locks.Event` 37.5k, `AsyncExitStack` 54k, `asyncio.Task` 1125 — the Event 2x / AsyncExitStack 3x per retained protocol fingerprint matches the mechanism below.
- Mitigated in production with `UVICORN_TIMEOUT_KEEP_ALIVE=300` and a 3 GiB memory limit; no stale-socket regressions observed since.

## Root cause

uvicorn (0.52.4 and current `master`) arms the keep-alive timer after every completed response via `loop.call_later(self.timeout_keep_alive, self.timeout_keep_alive_handler)` — a **bound method**, i.e. a strong reference to the protocol. In `connection_lost` it only cancels that timer inside the `if exc is None:` branch (`httptools_impl.py:129-131`, `h11_impl.py:128-130`):

```python
def connection_lost(self, exc):
    ...
    if exc is None:
        self.transport.close()
        self._unset_keepalive_if_required()
    self.parser = None
```

Any abnormal close — RST / `ECONNRESET`, `ETIMEDOUT`, any socket read error — reaches `connection_lost(exc)` with `exc is not None`, so the `TimerHandle` stays in the event loop's timer table (uvloop `loop._timers` / stdlib scheduled heap) and pins the whole per-connection graph until the timer fires `timeout_keep_alive` seconds later. uvicorn's `server_state.connections` already reports the connection gone, so the leak is invisible to its connection accounting.

HAProxy purges idle server-side connections with RST (verified 50/50 with haproxy 3.0), so behind the front door every request ends abnormally and leaks for the full window. Clean FIN closes are unaffected, which is why this only shows under proxy / abort-heavy traffic.

Both application protocol classes (`app/core/http_protocol_httptools.py` `UpgradeTolerantHttpToolsProtocol`, `app/core/http_protocol.py` `UpgradeTolerantH11Protocol`) inherit the stock `connection_lost` unchanged.

## Reproduction

Real sockets, 300 clients each completing one GET then closing, `timeout_keep_alive=7200`, `gc.collect()` then count live protocol weakrefs:

| close type | loop | protocols alive | timer state | tracemalloc / conn |
|---|---|---|---|---|
| RST (`SO_LINGER(0)`) | asyncio 3.14 | **300/300** | ARMED | 6.6 KB |
| RST (`SO_LINGER(0)`) | uvloop 0.22.1 | **300/300** | ARMED | 6.2 KB |
| FIN | asyncio / uvloop | 0/300 | None | — |

With a two-line `connection_lost` override that calls `self._unset_keepalive_if_required()` unconditionally after `super()`: RST -> 0/300 on both loops, 0.2 KB/conn; FIN unchanged. At the incident rate (~18k error-closed idle connections per 2 h) the floor is ~115 MB for minimal requests; real production scopes (full header lists incl. bearer tokens, `scope["state"]` copy, `FlowControl`, `asyncio.Event`) are larger, consistent with the march to the 2 GiB limit.

## Contributing factor: 7200 s default

`app/cli.py` `--timeout-keep-alive` defaults to `7200` since #729 (raised from 300 in #698 with no recorded measurement or rationale in the commit). The race the flag guards against — a client reusing a pooled idle connection at the instant the server closes it — is prevented by `server idle window > client pool idle timeout`; it does not scale with request size. Codex CLI (reqwest) drops pooled connections after 90 s and the repo's own Rust egress uses 120 s, so 300 s already gives a 3.3x margin, while 7200 s multiplied the blast radius of the retention defect by 24x and holds real idle sockets for two hours.

## Proposed fix

1. Override `connection_lost` in both application protocol subclasses to call `super().connection_lost(exc)` then `self._unset_keepalive_if_required()` unconditionally (no `transport.close()` on the exc path; stock semantics otherwise preserved).
2. Return the `--timeout-keep-alive` / `UVICORN_TIMEOUT_KEEP_ALIVE` default to 300 s; keep the env override and document the invariant.
3. Regression tests at the protocol layer (both subclasses), over real sockets with the production wiring (RST close), plus canaries pinning the stock uvicorn behaviour so the override can be retired once upstream fixes it.
4. Upstream: file the `connection_lost` fix against uvicorn (operator action; the canary tests fire when a lock bump includes it).

## Environment

- codex-lb `v1.25.0-beta.1` (main is ahead; the affected code is unchanged on `main`)
- uvicorn 0.52.4, uvloop 0.22.1, python 3.14.7, behind HAProxy 3.0
