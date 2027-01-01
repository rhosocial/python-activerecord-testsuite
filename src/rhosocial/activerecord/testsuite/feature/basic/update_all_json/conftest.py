# src/rhosocial/activerecord/testsuite/feature/basic/update_all_json/conftest.py
"""L2 environment fixtures for the ``basic/update_all_json`` group.

One table, declared by :mod:`...fixtures.update_all_json_models`, holds a JSON
document column carrying a list. The group is skipped, with the refusing
declaration named, when a dialect cannot declare a JSON column at all.
"""

import pytest

from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError
from rhosocial.activerecord.backend.errors import DatabaseError
from rhosocial.activerecord.backend.options import ExecutionOptions
from rhosocial.activerecord.backend.schema import StatementType

from rhosocial.activerecord.testsuite.feature.basic.fixtures.update_all_json_models import (
    UPDATE_ALL_JSON_FIXTURES,
    AsyncUpdateAllJsonRow,
    UpdateAllJsonRow,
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
    purpose="A bulk update stores a JSON document where a list field declares one",
    passes_means="update_all keeps the document shape and the row reads back as a list",
    fails_means="a bulk update hands the driver a Python container, or loses the stored list",
)

DDL = ExecutionOptions(stmt_type=StatementType.DDL)


def _unsupported_reason(dialect):
    """A named skip reason when the dialect cannot declare the JSON column."""
    for fixture in UPDATE_ALL_JSON_FIXTURES:
        if fixture.source is None:
            continue
        try:
            fixture.create_statement(dialect).to_sql()
        except (TypeError, ValueError, UnsupportedFeatureError) as error:
            return "{} cannot declare a JSON document column ({})".format(
                getattr(dialect, "name", type(dialect).__name__), error
            )
    return None


@pytest.fixture(scope="session")
def database_config(backend_scenario):
    name = "test_basic_update_all_json"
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
    why = _unsupported_reason(database.dialect)
    if why is not None:
        pytest.skip(why)
    fixtures = adapt_model_fixtures(database, UPDATE_ALL_JSON_FIXTURES)
    try:
        teardown = create_tables_once(database, fixtures, DDL)
    except DatabaseError as error:
        # A dialect may spell the declaration and have the server refuse it
        # (a JSON column type that arrived in a later server version). The
        # refusal is a reason to skip the group, not a failure of the contract.
        pytest.skip(
            "{} cannot create a JSON document column ({})".format(
                getattr(database.dialect, "name", type(database.dialect).__name__), error
            )
        )
    yield fixtures
    if teardown is not None:
        teardown()


@pytest.fixture(scope="function", autouse=True)
def schema(database, session_tables):
    teardown = reset_tables_for_test(database, session_tables, DDL)
    yield
    if teardown is not None:
        teardown()


@pytest.fixture(name="json_row_class")
def json_row_class(database_config):
    scenario, config, _name = database_config
    UpdateAllJsonRow.configure(config, scenario.backend_class)
    yield UpdateAllJsonRow
    UpdateAllJsonRow.backend().disconnect()


@pytest.fixture(name="async_json_row_class")
async def async_json_row_class(database_config):
    scenario, config, _name = database_config
    await AsyncUpdateAllJsonRow.configure(config, scenario.async_backend_class)
    yield AsyncUpdateAllJsonRow
    await AsyncUpdateAllJsonRow.backend().disconnect()
