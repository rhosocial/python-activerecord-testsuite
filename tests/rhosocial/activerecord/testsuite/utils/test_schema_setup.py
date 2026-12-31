# tests/rhosocial/activerecord/testsuite/utils/test_schema_setup.py
"""Tests for the capability-driven setup used by the autouse schema fixtures."""

import pytest

from rhosocial.activerecord.backend.errors import DatabaseError
from rhosocial.activerecord.backend.expression import (
    ColumnDefinition,
    CreateIndexStatement,
)
from rhosocial.activerecord.backend.expression.objects import Index, Table
from rhosocial.activerecord.backend.expression.types import IntegerType
from rhosocial.activerecord.backend.impl.dummy.dialect import DummyDialect

import rhosocial.activerecord.testsuite.utils.schema_setup as schema_setup
from rhosocial.activerecord.testsuite.feature.basic.fixtures.operations import TableFixture
from rhosocial.activerecord.testsuite.utils.schema_setup import (
    create_table_for_test,
    create_tables_once,
    reset_tables_for_test,
)


class CapabilityDialect(DummyDialect):
    """A real dialect with controllable create- and reset-form capabilities."""

    def __init__(
        self,
        or_replace=False,
        if_not_exists=False,
        truncate=True,
        restart_identity=False,
        name="test",
    ):
        super().__init__()
        self._or_replace = or_replace
        self._if_not_exists = if_not_exists
        self._truncate = truncate
        self._restart_identity = restart_identity
        self._label = name

    @property
    def name(self):
        return self._label

    def supports_create_or_replace_table(self):
        return self._or_replace

    def supports_if_not_exists_table(self):
        return self._if_not_exists

    def supports_truncate(self):
        return self._truncate

    def supports_truncate_restart_identity(self):
        return self._restart_identity


class FakeStatement:
    """A statement that records the form chosen and its render count."""

    def __init__(self, sql="CREATE TABLE t (id INT)"):
        self.sql = sql
        self.if_not_exists = False
        self.table_options = None
        self.rendered = 0

    def to_sql(self):
        self.rendered += 1
        return (self.sql, ())


class FakeFixture:
    """Minimal table handle: a CREATE statement carrying its Table, and a DROP."""

    def __init__(self, dialect):
        self.create_table = FakeStatement()
        self.create_table.table = Table(dialect, "t")
        self.drop_table = FakeStatement("DROP TABLE t")


class FakeDatabase:
    """A database that records how many statements setup executed."""

    def __init__(self, dialect):
        self.dialect = dialect
        self.executed = []

    def execute(self, sql, params, options=None):
        self.executed.append((sql, params, options))


def test_or_replace_when_supported():
    """BigQuery-style dialects get a fresh table in one idempotent DDL."""
    database = FakeDatabase(CapabilityDialect(or_replace=True))
    statement = FakeStatement()

    create_table_for_test(database, statement, "DDL")

    assert statement.table_options is not None
    assert statement.table_options.or_replace is True
    assert statement.if_not_exists is False
    assert statement.rendered == 1
    assert len(database.executed) == 1


def test_if_not_exists_when_or_replace_unsupported():
    """Traditional dialects get an idempotent CREATE, still one DDL."""
    database = FakeDatabase(CapabilityDialect(if_not_exists=True))
    statement = FakeStatement()

    create_table_for_test(database, statement, "DDL")

    assert statement.if_not_exists is True
    assert statement.table_options is None
    assert statement.rendered == 1
    assert len(database.executed) == 1


def test_plain_create_when_no_idempotent_form():
    """A dialect with neither capability keeps the original plain CREATE."""
    database = FakeDatabase(CapabilityDialect())
    statement = FakeStatement()

    create_table_for_test(database, statement, "DDL")

    assert statement.if_not_exists is False
    assert statement.table_options is None
    assert statement.rendered == 1
    assert len(database.executed) == 1


def test_capabilities_win_over_backend_names():
    """Selection reads capability probes, not a dialect name attribute."""
    database = FakeDatabase(CapabilityDialect(or_replace=True, name="plain"))
    statement = FakeStatement()

    create_table_for_test(database, statement, "DDL")

    assert statement.table_options.or_replace is True


def test_create_once_then_truncate_between_tests():
    """A truncate-capable dialect creates once, truncates per test, drops at end."""
    dialect = CapabilityDialect(truncate=True, restart_identity=True)
    database = FakeDatabase(dialect)
    fixture = FakeFixture(dialect)

    session_teardown = create_tables_once(database, [fixture], "DDL")
    assert session_teardown is not None
    assert [sql for sql, _, _ in database.executed] == ["CREATE TABLE t (id INT)"]

    assert reset_tables_for_test(database, [fixture], "DDL") is None
    assert database.executed[-1][0] == 'TRUNCATE TABLE "t" RESTART IDENTITY'

    session_teardown()
    assert database.executed[-1][0] == "DROP TABLE t"


def test_plain_truncate_without_restart_identity():
    """Without the identity capability, TRUNCATE carries no identity clause."""
    dialect = CapabilityDialect(truncate=True, restart_identity=False)
    database = FakeDatabase(dialect)
    fixture = FakeFixture(dialect)

    create_tables_once(database, [fixture], "DDL")
    reset_tables_for_test(database, [fixture], "DDL")

    assert database.executed[-1][0] == 'TRUNCATE TABLE "t"'


def test_create_drop_per_test_without_truncate():
    """Non-truncate dialects keep the original create-before / drop-after pair."""
    dialect = CapabilityDialect(truncate=False)
    database = FakeDatabase(dialect)
    fixture = FakeFixture(dialect)

    assert create_tables_once(database, [fixture], "DDL") is None
    assert database.executed == []

    teardown = reset_tables_for_test(database, [fixture], "DDL")
    assert [sql for sql, _, _ in database.executed] == ["CREATE TABLE t (id INT)"]

    teardown()
    assert [sql for sql, _, _ in database.executed] == [
        "CREATE TABLE t (id INT)",
        "DROP TABLE t",
    ]


def test_reset_path_ignores_dialect_name():
    """The reset path is chosen by the probe even for an unexpected name."""
    dialect = CapabilityDialect(truncate=True, name="unexpected")
    database = FakeDatabase(dialect)
    fixture = FakeFixture(dialect)

    assert create_tables_once(database, [fixture], "DDL") is not None
    assert reset_tables_for_test(database, [fixture], "DDL") is None


def test_session_drop_tolerates_database_error():
    """A slow endpoint refusing the final DROP does not fail the session."""

    class TimeoutOnDrop(FakeDatabase):
        def execute(self, sql, params, options=None):
            if sql.startswith("DROP"):
                raise DatabaseError("timeout")
            super().execute(sql, params, options)

    dialect = CapabilityDialect(truncate=True)
    database = TimeoutOnDrop(dialect)
    fixture = FakeFixture(dialect)

    teardown = create_tables_once(database, [fixture], "DDL")
    teardown()  # no exception


def test_one_failed_session_drop_does_not_strand_other_tables():
    """A refused DROP is swallowed but every other table is still attempted."""

    class FailsOnFirstDrop(FakeDatabase):
        def __init__(self, dialect):
            super().__init__(dialect)
            self.drop_calls = 0

        def execute(self, sql, params, options=None):
            if sql.startswith("DROP"):
                self.drop_calls += 1
                if self.drop_calls == 1:
                    raise DatabaseError("timeout")
            super().execute(sql, params, options)

    dialect = CapabilityDialect(truncate=True)
    database = FailsOnFirstDrop(dialect)
    fixtures = []
    for name in ("a", "b"):
        fixture = FakeFixture(dialect)
        fixture.create_table.table = Table(dialect, name)
        fixture.drop_table = FakeStatement("DROP TABLE " + name)
        fixtures.append(fixture)

    teardown = create_tables_once(database, fixtures, "DDL")
    teardown()  # no exception

    assert database.drop_calls == 2
    # Reverse order: "b" is attempted first and times out, "a" still succeeds.
    assert [sql for sql, _, _ in database.executed if sql.startswith("DROP")] == [
        "DROP TABLE a",
    ]


def test_failed_truncate_falls_back_to_idempotent_create():
    """A TRUNCATE refused by a slow endpoint cannot leave a colliding table."""

    class FailsOnTruncate(FakeDatabase):
        def execute(self, sql, params, options=None):
            if sql.startswith("TRUNCATE"):
                raise DatabaseError("timeout")
            super().execute(sql, params, options)

    dialect = CapabilityDialect(truncate=True, or_replace=True)
    database = FailsOnTruncate(dialect)
    fixture = FakeFixture(dialect)

    create_tables_once(database, [fixture], "DDL")
    before = len(database.executed)
    assert reset_tables_for_test(database, [fixture], "DDL") is None

    assert [sql for sql, _, _ in database.executed[before:]] == ["CREATE TABLE t (id INT)"]
    assert fixture.create_table.table_options.or_replace is True


def test_adapt_model_fixtures_skips_projections_and_keeps_indexes():
    """A ``TableFixture`` supplies its statements; projections are still skipped."""
    dialect = CapabilityDialect(truncate=True)
    database = FakeDatabase(dialect)

    def columns(built_for):
        return [ColumnDefinition(built_for, "id", IntegerType(built_for))]

    def indexes(built_for):
        return [
            CreateIndexStatement(
                built_for,
                index=Index(built_for, "ix_t"),
                table=Table(built_for, "t"),
                columns=["id"],
            )
        ]

    fixtures = (
        TableFixture(table="t", source=object, columns=columns, indexes=indexes),
        TableFixture(table="a_projection", source=None),
    )

    adapted = schema_setup.adapt_model_fixtures(database, fixtures)
    assert len(adapted) == 1
    assert len(adapted[0].create_indexes) == 1

    teardown = create_tables_once(database, adapted, "DDL")
    executed = [sql for sql, _, _ in database.executed]
    assert executed[0].startswith("CREATE TABLE")
    assert executed[0].count("TRUNCATE") == 0
    assert "ix_t" in executed[1]
    teardown()
    assert database.executed[-1][0].startswith("DROP TABLE")


def test_fixture_that_names_a_model_but_no_columns_is_refused():
    """A model is not a DDL source: a fixture without columns is a defect."""
    fixture = TableFixture(table="t", source=object)
    with pytest.raises(TypeError, match="declares no columns"):
        fixture.create_statement(CapabilityDialect())


def test_fixture_drop_asks_for_if_exists_only_when_the_dialect_answers():
    """DROP TABLE IF EXISTS is requested through the capability probe alone."""

    class WithoutIfExists(CapabilityDialect):
        def supports_if_exists_table(self):
            return False

    fixture = TableFixture(table="t", source=None)
    assert fixture.drop_statement(WithoutIfExists()).if_exists is False
    assert fixture.drop_statement(CapabilityDialect()).if_exists is True
