# src/rhosocial/activerecord/testsuite/feature/adapters/conftest.py
"""L2 environment fixtures for the neutral-type contract.

- ``database``: one database per directory (session scope, emptied at start);
- ``session_tables``: tables created once where TRUNCATE is available;
- ``schema``: tables emptied before every test (function scope);
- model fixtures use ``ActiveRecord.configure`` with this directory's config
  and backend class.
"""

import pytest

from rhosocial.activerecord.backend.options import ExecutionOptions
from rhosocial.activerecord.backend.schema import StatementType
from rhosocial.activerecord.testsuite.feature.adapters.fixtures import (
    NeutralTypesFixture,
)

from rhosocial.activerecord.testsuite.pytest_plugin import Declaration
from rhosocial.activerecord.testsuite.utils.schema_setup import (
    create_tables_once,
    reset_tables_for_test,
)

DECLARATION = Declaration(
    # This scope opens a database; the plugin enforces this declaration.
    uses_database=True,
    parallel=True,
    purpose="Directory-owned database for adapters/conftest.py.",
    passes_means="the directory's tests run on one worker per scenario",
    fails_means="two workers share the same database file",
)

DDL = ExecutionOptions(stmt_type=StatementType.DDL)


@pytest.fixture(scope="session")
def database_config(backend_scenario):
    """The scenario, its connection configuration, and the directory database name."""
    name = "test_adapters"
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
    """Create this directory's table once per session when TRUNCATE is available.

    Some dialects cannot declare all neutral families in one table (e.g.
    ClickHouse rejects a nested Geometry inside Nullable). Where the table
    cannot be built, this whole directory skips rather than failing.
    """
    from rhosocial.activerecord.backend.errors import DatabaseError

    fixtures = [NeutralTypesFixture(database.dialect)]
    try:
        teardown = create_tables_once(database, fixtures, DDL)
    except DatabaseError as exc:
        pytest.skip(f"dialect cannot build the neutral-types table: {exc}")
    yield fixtures
    if teardown is not None:
        teardown()


@pytest.fixture(scope="function", autouse=True)
def schema(database, session_tables):
    """Reset this directory's table before each test (TRUNCATE when available)."""
    from rhosocial.activerecord.backend.errors import DatabaseError

    try:
        teardown = reset_tables_for_test(database, session_tables, DDL)
    except DatabaseError as exc:
        pytest.skip(f"dialect cannot build the neutral-types table: {exc}")
    yield
    if teardown is not None:
        teardown()


@pytest.fixture
def neutral_types(database_config):
    """The sync model class, configured against the directory's database."""
    scenario, config, _name = database_config
    NeutralTypesFixture.model.configure(config, scenario.backend_class)
    yield NeutralTypesFixture.model
    NeutralTypesFixture.model.backend().disconnect()


@pytest.fixture
async def async_neutral_types(database_config):
    """The async model class, configured for the test's event loop."""
    scenario, config, _name = database_config
    await NeutralTypesFixture.async_model.configure(config, scenario.async_backend_class)
    yield NeutralTypesFixture.async_model
    await NeutralTypesFixture.async_model.backend().disconnect()
