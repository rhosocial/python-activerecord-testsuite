# src/rhosocial/activerecord/testsuite/utils/schema_setup.py
"""Self-healing table creation for the autouse ``schema`` fixtures.

Each topic's ``schema`` fixture creates its definitions' tables before a test
and drops them afterwards. A teardown DROP can fail (the BigQuery emulator can
time out, leaving the table behind); a plain CREATE then raises "table already
exists" and poisons every later test and teardown in the directory.

``create_table_for_test`` issues exactly one CREATE in the happy path -- the
same DDL count as before -- while tolerating a leftover table. It selects the
form purely from dialect capabilities, never from a backend name.
"""

from rhosocial.activerecord.backend.expression import CreateTableOptions

__all__ = ["create_table_for_test"]


def _supports(dialect, capability: str) -> bool:
    """Answer a zero-argument dialect capability probe, defaulting to False."""
    probe = getattr(dialect, capability, None)
    return bool(probe()) if callable(probe) else False


def create_table_for_test(database, create_statement, options) -> None:
    """Create one fixture table, tolerating a leftover from a failed teardown.

    Selection order (all dialect-neutral capability checks):

    1. ``CREATE OR REPLACE TABLE`` where the dialect advertises
       ``supports_create_or_replace_table``. The statement produces a fresh,
       empty table even when a previous teardown left one behind, so data and
       identity state are reset exactly as a drop+create would. BigQuery (the
       emulator whose DROP can time out) takes this path.
    2. ``CREATE TABLE IF NOT EXISTS`` where the dialect advertises
       ``supports_if_not_exists_table``. Idempotent: a leftover table is
       tolerated rather than raising "already exists". Teardown still drops
       the table, so the normal path still starts each test with empty tables.
    3. Plain ``CREATE TABLE`` elsewhere.

    No extra DDL is added to the happy path, and no statement is executed
    twice. The caller keeps ownership of fixture scopes, definitions and the
    teardown DROP.
    """
    dialect = database.dialect
    if _supports(dialect, "supports_create_or_replace_table"):
        create_statement.table_options = CreateTableOptions(dialect, or_replace=True)
    elif _supports(dialect, "supports_if_not_exists_table"):
        create_statement.if_not_exists = True
    database.execute(*create_statement.to_sql(), options=options)
