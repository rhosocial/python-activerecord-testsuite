# src/rhosocial/activerecord/testsuite/feature/ddl/lifecycle/conftest.py
"""L2 environment for the table-lifecycle scope.

This scope runs real DDL, so it owns its own database rather than sharing the
rendering-only one the ``ddl/core`` scope uses.  The model fixtures bind one
sync and one async class to the directory's scenario; the tests then call the
model methods with no explicit backend, exercising the configured path.
"""
from pathlib import Path

import pytest

from rhosocial.activerecord.testsuite.feature.ddl.conftest import *  # noqa: F401,F403
from rhosocial.activerecord.testsuite.pytest_plugin import Declaration
from rhosocial.activerecord.testsuite.pytest_plugin.declarations import database_name

from rhosocial.activerecord.testsuite.feature.ddl.lifecycle.models import (
    AsyncLifecycleItem,
    LifecycleItem,
)

DECLARATION = Declaration(
    uses_database=True,
    parallel=True,
    purpose=(
        "Table lifecycle: the CREATE/DROP chain a backend plans and the model "
        "runs as one ordered operation."
    ),
    passes_means=(
        "the model creates and drops its table through the backend's own chain"
    ),
    fails_means=(
        "a step the backend planned is lost, or a promise the engine cannot keep "
        "is claimed"
    ),
)


@pytest.fixture(scope="session")
def database_config(backend_scenario):
    """The scenario, its configuration, and this directory's database name."""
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


@pytest.fixture(name="lifecycle_item")
def lifecycle_item(database_config, database):
    """The synchronous model bound to this directory's scenario."""
    scenario, config, _name = database_config
    LifecycleItem.configure(config, scenario.backend_class)
    yield LifecycleItem
    LifecycleItem.backend().disconnect()


@pytest.fixture(name="async_lifecycle_item")
async def async_lifecycle_item(database_config, database):
    """The asynchronous model bound to this directory's scenario."""
    scenario, config, _name = database_config
    await AsyncLifecycleItem.configure(config, scenario.async_backend_class)
    yield AsyncLifecycleItem
    await AsyncLifecycleItem.backend().disconnect()
