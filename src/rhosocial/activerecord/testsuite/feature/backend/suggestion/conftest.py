# src/rhosocial/activerecord/testsuite/feature/backend/suggestion/conftest.py
"""Shared environment fixtures for the backend-suggestion contract family.

Every suggestion contract in this tree asks the same question of a *dialect*
("how would you spell this operation?"), so the fixtures are dialect-level and
the database exists only to adapt the dialect: a dialect nobody adapted cannot
answer the version-gated capability probes.

``backend_scenario`` stays the backend's own contract (it names the backend
classes, the config factory and the database reset).  This module consumes it
and publishes the rest of the chain -- ``database_config``, ``database``,
``dialect`` and their async variants -- so a backend's thin ``conftest.py``
only has to star-import the family directory it bridges.
"""

from pathlib import Path

import pytest

from rhosocial.activerecord.testsuite.pytest_plugin import Declaration

DECLARATION = Declaration(
    # The dialect is adapted through a prepared database; no table is created.
    uses_database=True,
    parallel=True,
    purpose=(
        "Every backend answers each suggestion operation through its own "
        "protocol, in the shared request/plan/answer vocabulary."
    ),
    passes_means=(
        "each operation has one request class, one protocol, one method and one "
        "value class; an implemented protocol answers with that value, an "
        "unimplemented one is a structural skip, and every refusal names a typed "
        "alternative or fallback and a reason"
    ),
    fails_means=(
        "an operation is missing its request, protocol or value; an answer uses "
        "an invented status or value state; a refusal has no alternative or no "
        "reason; or a structural skip is reported as an absent value"
    ),
)


def _database_name(path: Path) -> str:
    """Database name from the test directory's namespace.

    A bridged test lives below ``feature``; the family path is kept so two
    families never share a database.  A run from an unbridged copy keeps the
    directory name only.
    """
    parts = path.parts
    if "feature" in parts:
        parts = parts[parts.index("feature") + 1 :]
    else:
        parts = parts[-2:]
    return "test_" + "_".join(parts[:-1])


@pytest.fixture(scope="module")
def database_config(request, backend_scenario):
    """The scenario, its connection configuration, and the directory database name."""
    name = _database_name(request.node.path)
    return backend_scenario, backend_scenario.make_config(name), name


@pytest.fixture(scope="module")
def database(database_config):
    """The directory's database, adapted once; no tables belong to it."""
    scenario, config, name = database_config
    scenario.reset_database(name)
    backend = scenario.backend_class(connection_config=config)
    backend.connect()
    backend.introspect_and_adapt()
    yield backend
    backend.disconnect()


@pytest.fixture(name="dialect")
def dialect(database):
    """The adapted dialect; suggestions are dialect-level, not sync/async."""
    return database.dialect


@pytest.fixture(name="ddl_dialect")
def ddl_dialect(dialect):
    """The adapted dialect under the DDL contracts' historical fixture name."""
    return dialect


@pytest.fixture(name="dml_dialect")
def dml_dialect(dialect):
    """The adapted dialect under the DML contracts' historical fixture name."""
    return dialect


@pytest.fixture
def async_database_config(request, backend_scenario):
    """The async scenario, its connection configuration, and its database name.

    Function scope keeps the async database inside the default function-scoped
    event loop.
    """
    name = _database_name(request.node.path) + "_async"
    return backend_scenario, backend_scenario.make_config(name), name


@pytest.fixture
async def async_database(async_database_config):
    """The directory's database on the scenario's async backend."""
    scenario, config, name = async_database_config
    scenario.reset_database(name)
    backend = scenario.async_backend_class(connection_config=config)
    await backend.connect()
    await backend.introspect_and_adapt()
    yield backend
    await backend.disconnect()


@pytest.fixture(name="async_dialect")
def async_dialect(async_database):
    """The adapted dialect from the async backend (the same dialect object)."""
    return async_database.dialect
