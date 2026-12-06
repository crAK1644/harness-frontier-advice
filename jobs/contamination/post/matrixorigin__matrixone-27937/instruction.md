[Bug]: main Big Data 1Y full 100M indexed UPDATE exceeds 1800s

### Is there an existing issue for the same bug?

- [x] I checked existing issues. [#17340](https://github.com/matrixorigin/matrixone/issues/17340) used the same 100M table and full-table `UPDATE col3 = col3 + 1`, but it was closed after the historical `stream closed` symptom stopped occurring. The current main failure is a 30-minute execution timeout, so this is filed as a recurrence/new performance symptom rather than claiming #17340 is still open.

### Branch Name

`main`

### Commit ID

`46950ae0bd00e5a504445865abb6448f9dbefced`

### Environment

- Workflow: [Big Data Test 1Y (main), run 33260546716](https://github.com/matrixorigin/mo-nightly-regression/actions/runs/33260546716)
- Failed job: [Query 1Y / 08 DML](https://github.com/matrixorigin/mo-nightly-regression/actions/runs/33260546716/job/99136185227)
- Regression case: `tools/mo-regression-test/cases/big_data_test/04_QUERIES/15_write_dml_100M.sql` from test ref `576a86feb1d6bcadf4a7df67bc56587e02df7867`
- Topology: 3 CN replicas, 1 DN replica, 3 LogService replicas
- SQL timeout: `MO_REGRESSION_SQL_TIMEOUT=1800`

### Actual Behavior

The 100M-row clone table has a primary key, a secondary index on `col3`, and a unique key on `col4`. The full-table update of the indexed column did not return within 1800 seconds:

```sql
update big_data_test.table_with_pk_index_for_write_100M_copy01
set col3 = col3 + 1;
```

CST timeline from the Actions log:

```text
02:16:42  full-table UPDATE starts
02:46:43  regression runner reports: Execution timeout after 1800s
```

The client did not receive a MatrixOne SQL error before the runner timeout.

The following `SELECT SUM(col3)` on the same clone also timed out after exactly 1800 seconds. It is likely a downstream effect of the preceding timed-out operation/connection state, not independent evidence that aggregation is slow. Afterward, other DML on different clones completed, including DELETE 1M rows in 57.5s and DELETE 10M rows in 38.7s.

### Same-run controls

Before the failing statement, the same job completed these updates successfully:

| Statement | Cost |
|---|---:|
| Update 1M rows on the source table | 62.9s |
| Update 10M rows on a clone | 65.3s |
| Update all 100M rows on `copy01` | timeout, >1800s |

This isolates the failure to the whole-table update path rather than general SQL connectivity, clone creation, or all DML. The run created all five clone tables successfully before executing the DML.

A historical control shows the exact full-table SQL can complete: it took 245.1s in [run 32747047088 / DML job](https://github.com/matrixorigin/mo-nightly-regression/actions/runs/32747047088/job/97524672255) on `4.2-dev`. This is only a functional/performance control, **not** a main good/bad comparison.

### Steps to Reproduce

Prepare a 100M-row table with the relevant keys, clone it, then update the indexed column without a filter:

```sql
create table big_data_test.table_with_pk_index_for_write_100M (
  id bigint primary key,
  col3 int,
  col4 bigint,
  key(col3),
  unique key(col4)
  -- remaining Big Data test columns omitted
);

-- load 100,000,000 rows
create table big_data_test.table_with_pk_index_for_write_100M_copy01
clone big_data_test.table_with_pk_index_for_write_100M;

update big_data_test.table_with_pk_index_for_write_100M_copy01
set col3 = col3 + 1;
```

### Expected Behavior

The full-table update should finish and return normally; it must not remain executing for more than 30 minutes. If a client timeout/cancellation occurs, MatrixOne should make the connection usable for subsequent statements rather than leaving a follow-up query blocked.

### Stability and investigation status

- Observed once on the above main commit/run (1/1); a fresh 3/3 standalone reproduction has not been run yet.
- No CN/DN goroutine dump or server-side profile was retained for the 02:16:42–02:46:43 CST window, so the exact blocking point is not confirmed.
- Please inspect the full-table update path, including secondary-index maintenance for `col3`, distributed update/delete+insert work, and cancellation/cleanup behavior.
