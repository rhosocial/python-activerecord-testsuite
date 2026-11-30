# src/rhosocial/activerecord/testsuite/utils/schema_setup.py
"""Capability-driven table setup for the autouse ``schema`` fixtures.

Where a dialect can TRUNCATE, each topic now creates its tables once per
session and empties them with one TRUNCATE per table before every test. That
replaces the old create-six/drop-six DDL storm per test on slow endpoints.
Where TRUNCATE is unavailable, the original create-before / drop-after pair
is kept verbatim, so nothing regresses.

Table selection is purely capability-based: no backend name is ever consulted.
``create_table_for_test`` remains the self-healing CREATE used by both paths
(it tolerates a table left behind by a failed teardown).

Two fixture shapes are accepted: the per-topic ``Definition`` objects that
carry ready-made DDL statements, and the ``basic`` feature's ``TableFixture``
objects that carry only a model in ``source``. :func:`adapt_model_fixtures`
bridges the latter, so every directory can share the same create-once /
truncate-between-tests machinery.
"""

from typing import Callable, Iterable, Optional

from rhosocial.activerecord.backend.errors import DatabaseError
from rhosocial.activerecord.backend.expression import CreateTableOptions
from rhosocial.activerecord.backend.expression.statements import TruncateStatement
from rhosocial.activerecord.base.derivation import (
    build_create_index_statements,
    build_create_table_statement,
    build_drop_table_statement,
)

__all__ = [
    "adapt_model_fixtures",
    "create_table_for_test",
    "create_tables_once",
    "reset_tables_for_test",
]

# Both helpers return a teardown callable for the scope that created/reset the
# tables, or None when the other scope owns teardown entirely.
Teardown = Optional[Callable[[], None]]


def _supports(dialect, capability: str) -> bool:
    """Answer a zero-argument dialect capability probe, defaulting to False."""
    probe = getattr(dialect, capability, None)
    return bool(probe()) if callable(probe) else False


def _truncates(dialect) -> bool:
    """Whether this dialect can reset a table with TRUNCATE."""
    return _supports(dialect, "supports_truncate")


def _drop_tables(database, fixtures, options, tolerant=False) -> None:
    """Drop every table in reverse creation order.

    With ``tolerant=True`` a failure on one DROP is swallowed and the remaining
    tables are still attempted: on a slow endpoint one refused statement must
    not leave the whole fixture group behind for the next session. The
    self-healing CREATE tolerates anything that does survive.
    """
    for fixture in reversed(fixtures):
        try:
            database.execute(*fixture.drop_table.to_sql(), options=options)
        except DatabaseError:
            if not tolerant:
                raise


def _create_table(database, fixture, options) -> None:
    """Create a fixture table idempotently, including any declared indexes.

    Indexes are kept with the table rather than tracked on their own: a DROP
    TABLE removes them, so wherever the table is recreated they must be
    recreated too. ``Definition`` fixtures carry no indexes and are unaffected.
    """
    create_table_for_test(database, fixture.create_table, options)
    for index in getattr(fixture, "create_indexes", ()) or ():
        database.execute(*index.to_sql(), options=options)


class _ModelFixture:
    """Definition-shaped adapter around a basic-feature ``TableFixture``.

    ``TableFixture`` names its DDL source as a model, not as ready-made
    statements, so the statements are built once here and reused by both the
    session-create and the per-test-reset helpers.
    """

    def __init__(self, dialect, fixture) -> None:
        self.create_table = build_create_table_statement(fixture.source, dialect)
        self.drop_table = build_drop_table_statement(fixture.source, dialect)
        self.create_indexes = tuple(build_create_index_statements(fixture.source, dialect))


def adapt_model_fixtures(database, fixtures: Iterable):
    """Adapt ``TableFixture`` objects for the capability-driven helpers.

    Projection fixtures (``source is None``) are skipped, matching what
    ``create_schema`` / ``drop_schema`` did for them.
    """
    dialect = database.dialect
    return tuple(
        _ModelFixture(dialect, fixture) for fixture in fixtures if fixture.source is not None
    )


def create_table_for_test(database, create_statement, options) -> None:
    """Create one fixture table, tolerating a leftover from a failed teardown.

    Selection order (all dialect-neutral capability checks):

    1. ``CREATE OR REPLACE TABLE`` where the dialect advertises
       ``supports_create_or_replace_table``. The statement produces a fresh,
       empty table even when a previous teardown left one behind, so data and
       identity state are reset exactly as a drop+create would.
    2. ``CREATE TABLE IF NOT EXISTS`` where the dialect advertises
       ``supports_if_not_exists_table``. Idempotent: a leftover table is
       tolerated rather than raising "already exists".
    3. Plain ``CREATE TABLE`` elsewhere.

    No extra DDL is added to the happy path, and no statement is executed
    twice. The caller keeps ownership of fixture scopes and definitions.
    """
    dialect = database.dialect
    if _supports(dialect, "supports_create_or_replace_table"):
        create_statement.table_options = CreateTableOptions(dialect, or_replace=True)
    elif _supports(dialect, "supports_if_not_exists_table"):
        create_statement.if_not_exists = True
    database.execute(*create_statement.to_sql(), options=options)


def create_tables_once(database, fixtures: Iterable, options) -> Teardown:
    """Session setup: create the tables once where TRUNCATE can reset them.

    Returns a teardown callable that drops those tables at session end, or
    ``None`` for dialects without TRUNCATE. In the latter case setup is left
    entirely to :func:`reset_tables_for_test`, preserving the original
    per-test create/drop behaviour.

    The returned teardown swallows ``DatabaseError`` per table: a slow endpoint
    may refuse a DROP, but no test follows it, the remaining tables are still
    attempted, and the next session's self-healing CREATE tolerates any table
    that survives.
    """
    fixtures = tuple(fixtures)
    if not _truncates(database.dialect):
        return None
    for fixture in fixtures:
        _create_table(database, fixture, options)

    def teardown() -> None:
        _drop_tables(database, fixtures, options, tolerant=True)

    return teardown


def reset_tables_for_test(database, fixtures: Iterable, options) -> Teardown:
    """Function setup: make every table empty before the test runs.

    Truncate-capable dialects get one TRUNCATE per table, with
    ``restart_identity=True`` only when the dialect also advertises
    ``supports_truncate_restart_identity``. No per-test DROP follows: the
    session fixture returned by :func:`create_tables_once` owns the final one.

    A TRUNCATE refused by a slow endpoint is not allowed to strand a table:
    that fixture is recreated idempotently instead, so the test still starts
    from a table that cannot collide with a later CREATE.

    Dialects without TRUNCATE keep the original create-before / drop-after
    pair; their teardown callable performs the DROP.
    """
    fixtures = tuple(fixtures)
    dialect = database.dialect
    if _truncates(dialect):
        restart = _supports(dialect, "supports_truncate_restart_identity")
        for fixture in fixtures:
            statement = TruncateStatement(
                dialect,
                fixture.create_table.table,
                restart_identity=restart,
            )
            try:
                database.execute(*statement.to_sql(), options=options)
            except DatabaseError:
                # A failed TRUNCATE leaves the table present with stale rows.
                # An idempotent CREATE restores a fresh table (and its
                # indexes) and, crucially, never raises "already exists".
                _create_table(database, fixture, options)
        return None

    for fixture in fixtures:
        _create_table(database, fixture, options)

    def teardown() -> None:
        _drop_tables(database, fixtures, options)

    return teardown
