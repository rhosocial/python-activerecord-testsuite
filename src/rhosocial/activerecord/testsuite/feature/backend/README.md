# Backend Feature Support

Backend-specific feature declaration utilities and the backend-suggestion contracts.

`suggestion/` holds the shared suggestion contracts, one subdirectory per family
(partition, CREATE/DROP/ALTER TABLE, data types, table reshape, DML returning)
plus the cross-group scenarios. Its `conftest.py` provides the environment
chain every family imports; see [suggestion/README.md](suggestion/README.md).

| File | Description |
|------|-------------|
| `sqlite_features.py` | `SQLiteFeatureSupport` — declares SQLite database capabilities (window functions, RETURNING, etc.) based on SQLite version. Used by the capability-based test framework to skip tests for unsupported features. |
