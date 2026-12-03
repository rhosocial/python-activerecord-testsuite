# src/rhosocial/activerecord/testsuite/feature/basic/dml/conftest.py
"""L2 environment fixtures for the DML-returning contract.

The suggestion tests only ask the dialect; the delete-snapshot tests write and
read rows. This directory therefore owns one database and a small table set:
``bulk_users`` for ordinary rows, the composite-primary-key tables for the
composite case, and ``tasks`` for the soft-delete case.

The tables are derived from shared model declarations by
``adapt_model_fixtures`` / ``TaskDefinition``; no backend-specific DDL lives
here.
"""

import pytest

from rhosocial.activerecord.backend.options import ExecutionOptions
from rhosocial.activerecord.backend.schema import StatementType
from rhosocial.activerecord.testsuite.feature.basic.fixtures.composite_pk_models import (
    COMPOSITE_PK_FIXTURES,
    AsyncOrderItem,
    OrderItem,
)
from rhosocial.activerecord.testsuite.feature.basic.fixtures.user_models import (
    BULK_FIXTURES,
)
from rhosocial.activerecord.testsuite.feature.mixins.fixtures import resolve as resolve_mixins
from rhosocial.activerecord.testsuite.feature.mixins.fixtures.definitions import (
    TaskDefinition,
)
from rhosocial.activerecord.testsuite.pytest_plugin import Declaration
from rhosocial.activerecord.testsuite.utils.schema_setup import (
    adapt_model_fixtures,
    create_tables_once,
    reset_tables_for_test,
)

DECLARATION = Declaration(
    uses_database=True,
    parallel=True,
    purpose="The DML-returning suggestion and delete-snapshot contracts",
    passes_means="dialects answer valid plans and deletes keep complete snapshots",
    fails_means="a plan is impossible, or a snapshot loses columns or lies about deletion",
)

DDL = ExecutionOptions(stmt_type=StatementType.DDL)

Task = resolve_mixins("Task")
AsyncTask = resolve_mixins("AsyncTask")


@pytest.fixture(scope="session")
def database_config(backend_scenario):
    name = "test_basic_dml"
    return backend_scenario, backend_scenario.make_config(name), name


@pytest.fixture(scope="session")
def database(database_config):
    scenario, config, name = database_config
    scenario.reset_database(name)
    backend = scenario.backend_class(connection_config=config)
    backend.connect()
    backend.introspect_and_adapt()
    yield backend
    backend.disconnect()


@pytest.fixture(scope="session")
def session_tables(database):
    """Create the directory's tables once per session when TRUNCATE is available."""
    fixtures = list(adapt_model_fixtures(database, BULK_FIXTURES + COMPOSITE_PK_FIXTURES))
    fixtures.append(TaskDefinition(database.dialect))
    teardown = create_tables_once(database, fixtures, DDL)
    yield fixtures
    if teardown is not None:
        teardown()


@pytest.fixture(scope="function", autouse=True)
def schema(database, session_tables):
    """Reset the directory's tables before every test."""
    teardown = reset_tables_for_test(database, session_tables, DDL)
    yield
    if teardown is not None:
        teardown()


@pytest.fixture(name="dml_dialect")
def dml_dialect(database):
    """The adapted dialect, shared by sync and async rendering alike."""
    return database.dialect


@pytest.fixture(name="order_item_class")
def order_item_class(database_config):
    scenario, config, _name = database_config
    OrderItem.configure(config, scenario.backend_class)
    model = OrderItem
    yield model
    model.backend().disconnect()


@pytest.fixture(name="async_order_item_class")
async def async_order_item_class(database_config):
    scenario, config, _name = database_config
    await AsyncOrderItem.configure(config, scenario.async_backend_class)
    model = AsyncOrderItem
    yield model
    await model.backend().disconnect()


@pytest.fixture(name="task_model")
def task_model(database_config):
    scenario, config, _name = database_config
    Task.configure(config, scenario.backend_class)
    yield Task
    Task.backend().disconnect()


@pytest.fixture(name="async_task_model")
async def async_task_model(database_config):
    scenario, config, _name = database_config
    await AsyncTask.configure(config, scenario.async_backend_class)
    yield AsyncTask
    await AsyncTask.backend().disconnect()
