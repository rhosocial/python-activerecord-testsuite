# src/rhosocial/activerecord/testsuite/feature/ddl/reshape/conftest.py
"""L2 environment for the table-reshape scope.

The tests run real DDL against the configured backend, so this scope owns its
own database (one per scenario) and hands the sync backend to the sync tests
and a matching async backend to the async tests.
"""
from pathlib import Path

import pytest

from rhosocial.activerecord.testsuite.feature.ddl.conftest import *  # noqa: F401,F403
from rhosocial.activerecord.testsuite.pytest_plugin import Declaration
from rhosocial.activerecord.testsuite.pytest_plugin.declarations import database_name

DECLARATION = Declaration(
    uses_database=True,
    parallel=True,
    purpose=(
        "Table reshape execution: shadow staging, batched copy, validation, "
        "swap and cleanup, including split and merge."
    ),
    passes_means=(
        "every row lands in its target and the backend's own swap statements run"
    ),
    fails_means=(
        "a row is lost or duplicated, or a phase the answer planned is skipped"
    ),
)


@pytest.fixture(scope="session")
def database_config(backend_scenario):
    """The scenario, its connection configuration, and this directory's database."""
    name = database_name(Path(__file__).parent)
    return backend_scenario, backend_scenario.make_config(name), name


@pytest.fixture(scope="session")
def database(database_config):
    """The directory's database, prepared once and emptied at start."""
    scenario, config, name = database_config
    scenario.reset_database(name)
    backend = scenario.backend_class(connection_config=config)
    backend.connect()
    backend.introspect_and_adapt()
    yield backend
    backend.disconnect()


@pytest.fixture(name="async_database")
async def async_database(database_config, database):
    """An async backend on the same database the sync fixture prepared."""
    scenario, config, _name = database_config
    backend = scenario.async_backend_class(connection_config=config)
    await backend.connect()
    await backend.introspect_and_adapt()
    yield backend
    await backend.disconnect()
