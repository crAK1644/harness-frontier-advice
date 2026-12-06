Retire inactive usage-cache generations safely

Usage-cache format or archive database-ID changes leave obsolete sibling databases on disk indefinitely because SQLite transaction locks cannot prove that another process has released an idle handle.

Introduce a format-gated cross-process retirement lease. Lease-aware openers hold a shared lease for the lifetime of the SQLite pool. Retirement takes the exclusive lease without waiting, revalidates application ID, cache kind, retirement protocol, format, source database ID, and exact generation path, then removes the database and its WAL/SHM sidecars. Preserve the current generation, active generations, pre-protocol generations, and any mismatched or unrecognized file. Keep the lease inode so racing openers remain coordinated.