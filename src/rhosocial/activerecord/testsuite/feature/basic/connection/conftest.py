# src/rhosocial/activerecord/testsuite/feature/basic/connection/conftest.py
"""L2 environment fixtures for ``basic/connection``.

The directory owns one database; pool fixtures build pools against it and
configure the model classes through ``ActiveRecord.configure``.
"""

import pytest

from rhosocial.activerecord.backend.options import ExecutionOptions
from rhosocial.activerecord.backend.schema import StatementType
from rhosocial.activerecord.connection.pool import AsyncBackendPool, BackendPool
from rhosocial.activerecord.connection.pool.config import PoolConfig
from rhosocial.activerecord.testsuite.feature.basic.connection.fixtures import (
    AsyncTestUser,
    TestUser,
)
from rhosocial.activerecord.testsuite.feature.basic.fixtures.connection_models import (
    TEST_USER_FIXTURES,
)
from rhosocial.activerecord.testsuite.pytest_plugin import Declaration
from rhosocial.activerecord.testsuite.utils.schema_setup import (
    adapt_model_fixtures,
    create_tables_once,
    reset_tables_for_test,
)


DECLARATION = Declaration(
    # This scope needs a prepared database; the L1 gate requests `schema`.
    uses_database=True,
    parallel=True,
    purpose='Connection and pool lifecycle, context managers and pool transaction paths.',
    passes_means='connections are acquired and released exactly once per context',
    fails_means='a connection leaks or a pool transaction is shared across the wrong tasks',
)

DDL = ExecutionOptions(stmt_type=StatementType.DDL)


@pytest.fixture(scope="session")
def database_config(backend_scenario):
    """Scenario, connection configuration, and the directory database name."""
    name = "test_basic_connection"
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
    fixtures = adapt_model_fixtures(database, TEST_USER_FIXTURES)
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


@pytest.fixture(name="sync_pool_and_model")
def sync_pool_and_model(database_config):
    scenario, config, _name = database_config
    pool = BackendPool.create(
        PoolConfig(
            min_size=1,
            max_size=5,
            backend_factory=lambda: scenario.backend_class(connection_config=config),
        )
    )
    TestUser.configure(config, scenario.backend_class)
    yield pool, TestUser
    try:
        pool.close(timeout=1.0, force=True)
    except Exception:
        pass
    TestUser.backend().disconnect()


@pytest.fixture(name="async_pool_and_model")
async def async_pool_and_model(database_config):
    scenario, config, _name = database_config
    pool = await AsyncBackendPool.create(
        PoolConfig(
            min_size=1,
            max_size=5,
            backend_factory=lambda: scenario.async_backend_class(connection_config=config),
        )
    )
    await AsyncTestUser.configure(config, scenario.async_backend_class)
    yield pool, AsyncTestUser
    try:
        await pool.close(timeout=1.0, force=True)
    except Exception:
        pass
    await AsyncTestUser.backend().disconnect()


@pytest.fixture(name="sync_pool_for_crud")
def sync_pool_for_crud(database_config):
    scenario, config, _name = database_config
    pool = BackendPool.create(
        PoolConfig(
            min_size=1,
            max_size=5,
            backend_factory=lambda: scenario.backend_class(connection_config=config),
        )
    )
    TestUser.configure(config, scenario.backend_class)
    yield pool, TestUser
    try:
        pool.close(timeout=1.0, force=True)
    except Exception:
        pass
    TestUser.backend().disconnect()


@pytest.fixture(name="async_pool_for_crud")
async def async_pool_for_crud(database_config):
    scenario, config, _name = database_config
    pool = await AsyncBackendPool.create(
        PoolConfig(
            min_size=1,
            max_size=5,
            backend_factory=lambda: scenario.async_backend_class(connection_config=config),
        )
    )
    await AsyncTestUser.configure(config, scenario.async_backend_class)
    yield pool, AsyncTestUser
    try:
        await pool.close(timeout=1.0, force=True)
    except Exception:
        pass
    await AsyncTestUser.backend().disconnect()