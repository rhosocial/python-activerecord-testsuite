# src/rhosocial/activerecord/testsuite/feature/query/cross_schema/conftest.py
"""L2 environment fixtures for ``query/cross_schema``.

The directory's own database is created and emptied like every other query
directory, but no table belongs to its default namespace: the tests only
provision schema-qualified tables.  A backend opts in by declaring an optional
``schema_setup`` callable on its scenario object.  It receives this directory's
``database_config`` triple and a suffix, and returns the configured models the
tests use.  Backends without it skip these tests instead of emulating schemas
they do not have.
"""

from pathlib import Path

import pytest

from rhosocial.activerecord.backend.options import ExecutionOptions
from rhosocial.activerecord.backend.schema import StatementType

from rhosocial.activerecord.testsuite.pytest_plugin import Declaration
from rhosocial.activerecord.testsuite.utils.schema_setup import (
    create_tables_once,
    reset_tables_for_test,
)

DECLARATION = Declaration(
    # This scope opens a database; the plugin enforces this declaration.
    uses_database=True,
    parallel=True,
    purpose="Directory-owned database for query/cross_schema/conftest.py.",
    passes_means="the directory's tests run on one worker per scenario",
    fails_means="two workers share the same database file",
)

DDL = ExecutionOptions(stmt_type=StatementType.DDL)

# No tables belong to this group: only capability-gated tests live here, and
# they provision their cross-schema models themselves.
DEFINITIONS = ()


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


@pytest.fixture(name="schema_fixtures")
def schema_fixtures(database_config):
    scenario, _config, _name = database_config
    setup = getattr(scenario, "schema_setup", None)
    if setup is None:
        pytest.skip("backend does not declare cross-schema fixtures")
    yield setup(database_config, "schema")


@pytest.fixture(name="async_schema_fixtures")
async def async_schema_fixtures(database_config):
    scenario, _config, _name = database_config
    setup = getattr(scenario, "schema_setup", None)
    if setup is None:
        pytest.skip("backend does not declare cross-schema fixtures")
    yield setup(database_config, "async_schema")


@pytest.fixture(name="mixed_schema_fixtures")
def mixed_schema_fixtures(database_config):
    scenario, _config, _name = database_config
    setup = getattr(scenario, "schema_setup", None)
    if setup is None:
        pytest.skip("backend does not declare cross-schema fixtures")
    yield setup(database_config, "mixed_schema")


@pytest.fixture(name="async_mixed_schema_fixtures")
async def async_mixed_schema_fixtures(database_config):
    scenario, _config, _name = database_config
    setup = getattr(scenario, "schema_setup", None)
    if setup is None:
        pytest.skip("backend does not declare cross-schema fixtures")
    yield setup(database_config, "async_mixed_schema")
