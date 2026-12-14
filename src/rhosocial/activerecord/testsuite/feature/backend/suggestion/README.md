# Backend suggestion contracts

One directory per suggestion family. A suggestion is a *dialect* answer about
how to spell an operation: it takes a facts-only request and returns a typed
plan or refusal, and it never touches data. The database opened here exists
only to adapt the dialect, so the version-gated capability probes answer.

| Family | Contract |
|---|---|
| `partition/` | partition-maintenance operations |
| `create_table/` | CREATE TABLE |
| `drop_table/` | DROP TABLE |
| `alter_table/` | ALTER TABLE operations |
| `data_types` | suggested data types and specific backend types |
| `column_types/` | suggested column classes, keyed by Python type |
| `data_adapters/` | value adapters, sparse by design |
| `functions/` | the SQL-function catalogue |
| `generated_key/` | generated-key mechanisms, options and sequence plans |
| `string_concatenation/` | operator vs function concatenation |
| `batch_limits/` | static statement-size dimensions |
| `isolation_levels/` | transaction isolation levels |
| `index_type/` | index access methods |
| `change_points/` | migration change points: column reorder, index, constraint, partition scheme |
| `table_options/` | CREATE TABLE layout, storage engine and text encoding |
| `table_reshape/` | table reshape, swap and data-copy suggestions |
| `dml_returning/` | DML returning mechanisms and read-back plans |
| `explain_format/` | EXPLAIN output format: request facts, answer states, alternatives and property reports |
| `scenarios/` | the four suggestion groups exercised together against a live database |

## Shape

One operation = one request class = one protocol = one method = one value
class. A backend either implements an operation's protocol or it does not:
absence is a **structural skip** (`implemented=False`), never an `absent`
value. The resolution layer is keyed by the request class and returns
`implemented` plus the typed answer.

## Fixtures

`conftest.py` provides the environment chain on top of the backend's own
`backend_scenario`:

| Fixture | What it is |
|---|---|
| `database_config` | scenario, connection configuration, directory database name |
| `database` | the adapted sync backend for this directory |
| `dialect` | its dialect |
| `async_database_config` | the same, for the async backend |
| `async_database` | the adapted async backend |
| `async_dialect` | its dialect |

A backend's thin conftest bridges one family with

```python
from rhosocial.activerecord.testsuite.feature.backend.suggestion.<family>.conftest import *  # noqa: F401,F403
```

and its test modules import the shared test bodies from the same family path.
