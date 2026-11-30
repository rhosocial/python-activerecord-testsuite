# src/rhosocial/activerecord/testsuite/feature/basic/types/conftest.py
"""L2 environment fixtures for the ``basic/types`` scalar-type variant set.

Mirrors ``basic/crud/conftest.py``:

* ``database`` -- one database per directory (session scope, reset at start);
* ``schema`` -- the two variant tables this directory owns, dropped and
  recreated for every test so each one starts from empty tables and sequence
  state.

The difference is step one of README section 9: a table whose required storage
concept a dialect refuses is left out of the session table set instead of
blowing up in setup.  The tests ask the same registry through ``table_reason`` /
``operation_reason`` and skip with the returned, named reason.
"""

from pathlib import Path

import pytest

from rhosocial.activerecord.backend.errors import DatabaseError
from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError
from rhosocial.activerecord.backend.options import ExecutionOptions
from rhosocial.activerecord.backend.schema import StatementType
from rhosocial.activerecord.testsuite.feature.basic.fixtures.operations import table_reason
from rhosocial.activerecord.testsuite.pytest_plugin.requirements import (
    MissingRequirementError,
)
from rhosocial.activerecord.testsuite.feature.basic.fixtures.types_models import (
    MICROSECOND_FIXTURES,
    TYPES_FIXTURES,
    AsyncMicrosecondRow,
    AsyncTypedUser,
    AsyncTypedUserAnnotated,
    MicrosecondRow,
    TypedUser,
    TypedUserAnnotated,
)
from rhosocial.activerecord.testsuite.pytest_plugin import Declaration
from rhosocial.activerecord.testsuite.utils.schema_setup import (
    adapt_model_fixtures,
    create_tables_once,
    reset_tables_for_test,
)

DDL = ExecutionOptions(stmt_type=StatementType.DDL)

DECLARATION = Declaration(
    # This scope needs a prepared database; the L1 gate requests `schema`.
    uses_database=True,
    parallel=True,
    purpose="Scalar types in bare and fully annotated variants, side by side.",
    passes_means="both variants derive a table and round-trip every Python type in the set",
    fails_means="a variant silently changes storage, loses a value, or drifts from its async twin",
)


def _database_name() -> str:
    """Database name from this directory's namespace (below ``feature``)."""
    parts = Path(__file__).parent.parts
    start = parts.index("feature") + 1
    return "test_" + "_".join(parts[start:])


@pytest.fixture(scope="session")
def database_config(backend_scenario):
    """The scenario, its connection configuration, and the directory database name."""
    name = _database_name()
    return backend_scenario, backend_scenario.make_config(name), name


@pytest.fixture(scope="session")
def database(database_config):
    """The directory's database, prepared once and left for later files."""
    scenario, config, name = database_config
    scenario.reset_database(name)
    backend = scenario.backend_class(connection_config=config)
    backend.connect()
    backend.introspect_and_adapt()
    yield backend
    backend.disconnect()


@pytest.fixture(scope="session")
def session_tables(database):
    """Build the dialect-renderable scalar-type tables once per session.

    A refused concept or a DDL the server rejects is an answered capability
    gap, so the DB tests skip with a named reason instead of erroring in setup.
    """
    dialect = database.dialect
    try:
        fixtures = TYPES_FIXTURES + MICROSECOND_FIXTURES
        usable = tuple(fixture for fixture in fixtures if table_reason(dialect, fixture) is None)
        tables = adapt_model_fixtures(database, usable)
        teardown = create_tables_once(database, tables, DDL)
    except (MissingRequirementError, UnsupportedFeatureError, DatabaseError) as error:
        pytest.skip("{} cannot build the scalar-type tables ({})".format(dialect.name, error))
    yield tables
    if teardown is not None:
        teardown()


@pytest.fixture(scope="function", autouse=True)
def schema(database, session_tables):
    """Reset this directory's tables before each test (TRUNCATE when available)."""
    teardown = reset_tables_for_test(database, session_tables, DDL)
    yield
    if teardown is not None:
        teardown()


def _disconnect(model) -> None:
    backend = getattr(model, "__backend__", None)
    if backend is not None:
        backend.disconnect()


async def _disconnect_async(model) -> None:
    backend = getattr(model, "__backend__", None)
    if backend is not None:
        await backend.disconnect()


@pytest.fixture(name="typed_user_class")
def typed_user_class(database_config):
    """The bare scalar-type model, configured against the directory database."""
    scenario, config, _name = database_config
    TypedUser.configure(config, scenario.backend_class)
    yield TypedUser
    _disconnect(TypedUser)


@pytest.fixture(name="typed_user_annotated_class")
def typed_user_annotated_class(database_config):
    """The annotated scalar-type model, configured against the directory database."""
    scenario, config, _name = database_config
    TypedUserAnnotated.configure(config, scenario.backend_class)
    yield TypedUserAnnotated
    _disconnect(TypedUserAnnotated)


@pytest.fixture(name="async_typed_user_class")
async def async_typed_user_class(database_config):
    """Async twin of the bare scalar-type model."""
    scenario, config, _name = database_config
    await AsyncTypedUser.configure(config, scenario.async_backend_class)
    yield AsyncTypedUser
    await _disconnect_async(AsyncTypedUser)


@pytest.fixture(name="async_typed_user_annotated_class")
async def async_typed_user_annotated_class(database_config):
    """Async twin of the annotated scalar-type model."""
    scenario, config, _name = database_config
    await AsyncTypedUserAnnotated.configure(config, scenario.async_backend_class)
    yield AsyncTypedUserAnnotated
    await _disconnect_async(AsyncTypedUserAnnotated)


@pytest.fixture(name="microsecond_row_class")
def microsecond_row_class(database_config):
    """The microsecond probe model, configured against the directory database."""
    scenario, config, _name = database_config
    MicrosecondRow.configure(config, scenario.backend_class)
    yield MicrosecondRow
    _disconnect(MicrosecondRow)


@pytest.fixture(name="async_microsecond_row_class")
async def async_microsecond_row_class(database_config):
    """Async twin of the microsecond probe model."""
    scenario, config, _name = database_config
    await AsyncMicrosecondRow.configure(config, scenario.async_backend_class)
    yield AsyncMicrosecondRow
    await _disconnect_async(AsyncMicrosecondRow)
