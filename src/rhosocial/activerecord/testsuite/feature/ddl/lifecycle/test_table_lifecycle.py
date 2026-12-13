# src/rhosocial/activerecord/testsuite/feature/ddl/lifecycle/test_table_lifecycle.py
"""The model-level CREATE/DROP chain, run against the configured backend.

The chain is the backend's own answer: it may be one statement or several,
and it may or may not be able to roll back.  These tests assert the contract
that holds on every engine -- the statements the plan carries are the statements
that run, the failure policy agrees with the backend's transactional-DDL answer,
and the table really exists (or really does not) afterwards.
"""

import pytest
from rhosocial.activerecord.backend.errors import DatabaseError
from rhosocial.activerecord.backend.suggestion import TableAdvisory, TableStepRole
from rhosocial.activerecord.base import TableDDLExecutor, TableDDLOperation
from rhosocial.activerecord.base.derivation import _TableDeriver


def _query_reaches_table(model) -> bool:
    """Prove the table exists by reaching it, when the catalog cannot answer."""
    backend = model.backend()
    try:
        sql, params = model.query().limit(0).to_sql()
        backend.execute(sql, params)
    except DatabaseError:
        return False
    return True


def _table_exists(model) -> bool:
    """Whether the model's table exists, tolerating unquoted-name casing.

    Firebird, Oracle and other engines store an unquoted identifier in its
    folded case, so a lookup by the declaration's spelling can miss it.  A
    catalogue that cannot answer for a live table (the BigQuery emulator
    serves no ``INFORMATION_SCHEMA.ddl``) falls back to a zero-row query.
    """
    introspector = model.backend().introspector
    name = model.table_name()
    try:
        return introspector.table_exists(name) or introspector.table_exists(name.upper())
    except DatabaseError:
        return _query_reaches_table(model)


def _executor(model) -> TableDDLExecutor:
    return TableDDLExecutor(model.backend())


def _deriver(model) -> _TableDeriver:
    return _TableDeriver(model, model.backend().dialect)


def _drop_if_present(model) -> None:
    # Existence is already established, so the drop carries no IF EXISTS:
    # not every dialect can spell it (Oracle refuses it), and asking for it
    # would raise UnsupportedFeatureError on a table that is there.
    if _table_exists(model):
        _executor(model).execute(_deriver(model).drop_plan())


@pytest.fixture(autouse=True)
def no_lifecycle_table(lifecycle_item):
    """Start and end every test with the table absent."""
    model = lifecycle_item
    _drop_if_present(model)
    yield
    _drop_if_present(model)


def test_create_table_runs_the_backends_ordered_chain(lifecycle_item):
    model = lifecycle_item
    result = _executor(model).execute(_deriver(model).create_plan())

    assert result.operation is TableDDLOperation.CREATE
    assert result.plan.table_name == model.table_name()
    assert result.plan.statements
    assert result.count == len(result.plan.statements)
    assert TableStepRole.TABLE in result.plan.step_roles

    # The promise is the backend's own transactional-DDL answer, never a guess.
    assert result.plan.is_atomic is result.plan.transactional_ddl
    if result.plan.is_atomic:
        assert result.advisories == ()
    elif result.count > 1:
        assert TableAdvisory.NON_TRANSACTIONAL_CHAIN in result.advisories
        assert TableAdvisory.NO_SUCCESS_GUARANTEE in result.advisories

    assert _table_exists(model)


def test_create_table_dry_run_applies_nothing(lifecycle_item):
    model = lifecycle_item
    result = _executor(model).execute(_deriver(model).create_plan(), dry_run=True)

    assert result.dry_run is True
    assert result.count == len(result.plan.statements)
    assert result.statements_sql()
    assert not _table_exists(model)


def test_drop_table_runs_the_reverse_chain(lifecycle_item):
    model = lifecycle_item
    _executor(model).execute(_deriver(model).create_plan())

    result = _executor(model).execute(_deriver(model).drop_plan())

    assert result.operation is TableDDLOperation.DROP
    assert result.plan.table_name == model.table_name()
    assert result.count == len(result.plan.statements)
    assert result.plan.is_atomic is result.plan.transactional_ddl
    assert not _table_exists(model)
