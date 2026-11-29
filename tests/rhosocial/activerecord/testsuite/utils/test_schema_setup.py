# tests/rhosocial/activerecord/testsuite/utils/test_schema_setup.py
"""Tests for the self-healing CREATE used by the autouse schema fixtures."""

from rhosocial.activerecord.backend.impl.dummy.dialect import DummyDialect
from rhosocial.activerecord.testsuite.utils.schema_setup import create_table_for_test


class CapabilityDialect(DummyDialect):
    """A real dialect with controllable create-form capabilities."""

    def __init__(self, or_replace=False, if_not_exists=False):
        super().__init__()
        self._or_replace = or_replace
        self._if_not_exists = if_not_exists

    def supports_create_or_replace_table(self):
        return self._or_replace

    def supports_if_not_exists_table(self):
        return self._if_not_exists


class FakeStatement:
    """A CREATE statement that records the form chosen and its render count."""

    def __init__(self):
        self.if_not_exists = False
        self.table_options = None
        self.rendered = 0

    def to_sql(self):
        self.rendered += 1
        return ("CREATE TABLE t (id INT)", ())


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
    database = FakeDatabase(CapabilityDialect(or_replace=True))
    statement = FakeStatement()

    create_table_for_test(database, statement, "DDL")

    assert statement.table_options.or_replace is True
