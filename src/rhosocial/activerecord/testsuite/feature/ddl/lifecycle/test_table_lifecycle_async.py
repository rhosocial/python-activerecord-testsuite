# src/rhosocial/activerecord/testsuite/feature/ddl/lifecycle/test_table_lifecycle_async.py
"""Async parity of the table-lifecycle contract.

Method names and signatures are identical to the synchronous model; only the
await points differ.
"""

import pytest
from rhosocial.activerecord.backend.errors import DatabaseError
from rhosocial.activerecord.backend.suggestion import TableAdvisory, TableStepRole
from rhosocial.activerecord.base import AsyncTableDDLExecutor, TableDDLOperation
from rhosocial.activerecord.base.derivation import _TableDeriver


async def _query_reaches_table(model) -> bool:
    """Prove the table exists by reaching it, when the catalog cannot answer."""
    backend = model.backend()
    try:
        sql, params = model.query().limit(0).to_sql()
        await backend.execute(sql, params)
    except DatabaseError:
        return False
    return True


async def _table_exists(model) -> bool:
    """Whether the model's table exists, tolerating unquoted-name casing."""
    introspector = model.backend().introspector
    name = model.table_name()
    try:
        return bool(await introspector.table_exists(name)) or bool(
            await introspector.table_exists(name.upper())
        )
    except DatabaseError:
        return await _query_reaches_table(model)


def _executor(model) -> AsyncTableDDLExecutor:
    return AsyncTableDDLExecutor(model.backend())


def _deriver(model) -> _TableDeriver:
    return _TableDeriver(model, model.backend().dialect)


async def _drop_if_present(model) -> None:
    # Existence is already established, so the drop carries no IF EXISTS:
    # not every dialect can spell it (Oracle refuses it), and asking for it
    # would raise UnsupportedFeatureError on a table that is there.
    if await _table_exists(model):
        await _executor(model).execute(_deriver(model).drop_plan())


@pytest.fixture(autouse=True)
async def no_async_lifecycle_table(async_lifecycle_item):
    """Start and end every test with the table absent."""
    model = async_lifecycle_item
    await _drop_if_present(model)
    yield
    await _drop_if_present(model)


async def test_async_create_table_runs_the_backends_ordered_chain(
    async_lifecycle_item,
):
    model = async_lifecycle_item
    result = await _executor(model).execute(_deriver(model).create_plan())

    assert result.operation is TableDDLOperation.CREATE
    assert result.plan.table_name == model.table_name()
    assert result.plan.statements
    assert result.count == len(result.plan.statements)
    assert TableStepRole.TABLE in result.plan.step_roles

    assert result.plan.is_atomic is result.plan.transactional_ddl
    if result.plan.is_atomic:
        assert result.advisories == ()
    elif result.count > 1:
        assert TableAdvisory.NON_TRANSACTIONAL_CHAIN in result.advisories
        assert TableAdvisory.NO_SUCCESS_GUARANTEE in result.advisories

    assert await _table_exists(model)


async def test_async_create_table_dry_run_applies_nothing(async_lifecycle_item):
    model = async_lifecycle_item
    result = await _executor(model).execute(_deriver(model).create_plan(), dry_run=True)

    assert result.dry_run is True
    assert result.count == len(result.plan.statements)
    assert result.statements_sql()
    assert not await _table_exists(model)


async def test_async_drop_table_runs_the_reverse_chain(async_lifecycle_item):
    model = async_lifecycle_item
    await _executor(model).execute(_deriver(model).create_plan())

    result = await _executor(model).execute(_deriver(model).drop_plan())

    assert result.operation is TableDDLOperation.DROP
    assert result.plan.table_name == model.table_name()
    assert result.count == len(result.plan.statements)
    assert result.plan.is_atomic is result.plan.transactional_ddl
    assert not await _table_exists(model)
