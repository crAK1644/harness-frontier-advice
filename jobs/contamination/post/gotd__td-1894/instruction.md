telegram: invokeSub creates sub-DC connections under a global mutex without a timeout

### Description

On `FILE_MIGRATE`/`STATS_MIGRATE`, `invokeSub` (`telegram/sub_conns.go:12-28`) takes the client-wide `subConnsMux` and holds it while `c.dc` dials, does the key exchange and the auth export/import (`pool.go:179`). While that runs:

- every other redirected call blocks, including calls to DCs that already have a cached sub-connection (the cached lookup takes the same lock);
- nothing bounds it except the caller's ctx (`MigrationTimeout` is used only in `migrate_to_dc.go:49`), and downloads often have no deadline;
- a failed or unauthorized pool is cached until client restart (`connect.go:176-182`); a dead sub-pool is never evicted.

For long-running apps one slow or unreachable media DC stalls all downloads of the account. Combined with #1842 (the nested export re-enters user middlewares) it can hang forever.

### Proposal

- Create sub-connections per DC with a singleflight, without holding the map lock during I/O.
- Bound creation and transfer with `MigrationTimeout` (or a new `SubConnTimeout`).
- Drop the entry when creation fails or the pool dies.
- Run the transfer export on the raw invoker (#1842).
