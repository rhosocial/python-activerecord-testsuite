# src/rhosocial/activerecord/testsuite/feature/basic/dml/conftest.py
"""L2 environment fixture for the DML-returning suggestion contract.

The suggestion depends on an adapted dialect (version-sensitive mechanisms),
so this directory owns one database and hands the tests the connected dialect.
No tables are created: the contract only asks the dialect, it does not write.
"""

import pytest

from rhosocial.activerecord.testsuite.pytest_plugin import Declaration

DECLARATION = Declaration(
    uses_database=True,
    parallel=True,
    purpose="The insert-return suggestion contract under ``basic/dml``",
    passes_means="every dialect answers the shared request with a valid plan",
    fails_means="a plan is impossible under the request's conditions",
)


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


@pytest.fixture(name="dml_dialect")
def dml_dialect(database):
    """The adapted dialect, shared by sync and async rendering alike."""
    return database.dialect
