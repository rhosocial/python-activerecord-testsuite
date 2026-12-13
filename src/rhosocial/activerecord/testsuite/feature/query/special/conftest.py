# src/rhosocial/activerecord/testsuite/feature/query/special/conftest.py
"""L2 environment fixtures for ``query/special``.

- ``database``: one database per directory (session scope, emptied at start);
- ``schema``: the tables emptied before every test (function scope), by TRUNCATE
  where available or by a drop/recreate pair otherwise, so each test starts
  from empty tables and sequence/identity state is reset.

The directory owns one fixture group: every test prepares the whole group,
even when it only uses part of it.
"""

from pathlib import Path

import pytest

from rhosocial.activerecord.backend.options import ExecutionOptions
from rhosocial.activerecord.backend.schema import StatementType
from rhosocial.activerecord.testsuite.feature.query.fixtures.definitions import (
    SearchableItemsDefinition,
    UsersDefinition,
    OrdersDefinition,
    OrderItemsDefinition,
    ExtendedOrdersDefinition,
    ExtendedOrderItemsDefinition,
    PostsDefinition,
    CommentsDefinition,
    NodesDefinition,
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
    purpose="Directory-owned database for query/special/conftest.py.",
    passes_means="the directory's tests run on one worker per scenario",
    fails_means="two workers share the same database file",
)

DDL = ExecutionOptions(stmt_type=StatementType.DDL)

DEFINITIONS = (
    SearchableItemsDefinition,
    UsersDefinition,
    OrdersDefinition,
    OrderItemsDefinition,
    ExtendedOrdersDefinition,
    ExtendedOrderItemsDefinition,
    PostsDefinition,
    CommentsDefinition,
    NodesDefinition,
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
    """Create this directory's tables once per session when TRUNCATE is available."""
    fixtures = [definition(database.dialect) for definition in DEFINITIONS]
    teardown = create_tables_once(database, fixtures, DDL)
    yield fixtures
    if teardown is not None:
        teardown()


@pytest.fixture(scope="function", autouse=True)
def schema(database, session_tables):
    """Reset this directory's tables before each test (TRUNCATE when available)."""
    teardown = reset_tables_for_test(database, session_tables, DDL)
    yield
    if teardown is not None:
        teardown()
