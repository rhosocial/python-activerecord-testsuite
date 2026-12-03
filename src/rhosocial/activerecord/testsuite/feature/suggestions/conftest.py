# src/rhosocial/activerecord/testsuite/feature/suggestions/conftest.py
"""L2 environment fixtures for the four-group suggestion scenarios.

This directory is one database per scenario. It creates the three scenario
tables before each test and drops them after, so a generated-key test starts
from a reset identity state and the round-trip test never sees a leftover row.
"""

import pytest

from rhosocial.activerecord.backend.options import ExecutionOptions
from rhosocial.activerecord.backend.schema import StatementType
from rhosocial.activerecord.base.derivation import (
    build_create_table_statement,
    build_drop_table_statement,
)
from rhosocial.activerecord.testsuite.feature.suggestions.fixtures.operations import (
    suggestion_fixtures,
)
from rhosocial.activerecord.testsuite.feature.suggestions.fixtures.suggestion_models import (
    SuggestionBareFieldModel,
    SuggestionConcatModel,
    SuggestionGeneratedKeyModel,
)
from rhosocial.activerecord.testsuite.pytest_plugin import Declaration
from rhosocial.activerecord.testsuite.utils.schema_setup import create_table_for_test

DECLARATION = Declaration(
    uses_database=True,
    parallel=True,
    purpose=(
        "The four suggestion groups work together: the type triad stores and "
        "reads a bare field, the generated key is declared and read back, and "
        "the concatenation suggestion renders and executes."
    ),
    passes_means=(
        "each suggestion's answer is what the server actually does; a field "
        "written through the suggested adapter reads back equal, a generated "
        "key gets a non-null value, and a concatenated value matches"
    ),
    fails_means=(
        "a suggestion disagrees with its own backend: the DDL it recommends is "
        "not the mechanism the server honours, the type triad loses a value on "
        "the way through, or the function it recommends cannot run"
    ),
)

DDL = ExecutionOptions(stmt_type=StatementType.DDL)


@pytest.fixture(scope="session")
def database_config(backend_scenario):
    """Scenario, connection configuration, and the directory database name."""
    name = "test_suggestions"
    return backend_scenario, backend_scenario.make_config(name), name


@pytest.fixture(scope="session")
def database(database_config):
    """The directory's database, prepared once."""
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


@pytest.fixture(name="suggestion_schema", autouse=True)
def suggestion_schema(database):
    """Create the three scenario tables, then drop them."""
    create_statements = tuple(
        build_create_table_statement(fixture.source, database.dialect)
        for fixture in suggestion_fixtures()
    )
    drop_statements = tuple(
        build_drop_table_statement(fixture.source, database.dialect)
        for fixture in suggestion_fixtures()
    )
    for statement in create_statements:
        create_table_for_test(database, statement, DDL)
    yield
    for statement in drop_statements:
        try:
            database.execute(*statement.to_sql(), options=DDL)
        except Exception:  # a slow endpoint may refuse a DROP; next setup heals
            pass


def _configure(model, database_config):
    scenario, config, _name = database_config
    model.configure(config, scenario.backend_class)


def _disconnect(model) -> None:
    backend = getattr(model, "__backend__", None)
    if backend is not None:
        backend.disconnect()


@pytest.fixture(name="bare_model_class")
def bare_model_class(database_config):
    _configure(SuggestionBareFieldModel, database_config)
    yield SuggestionBareFieldModel
    _disconnect(SuggestionBareFieldModel)


@pytest.fixture(name="generated_model_class")
def generated_model_class(database_config):
    _configure(SuggestionGeneratedKeyModel, database_config)
    yield SuggestionGeneratedKeyModel
    _disconnect(SuggestionGeneratedKeyModel)


@pytest.fixture(name="concat_model_class")
def concat_model_class(database_config):
    _configure(SuggestionConcatModel, database_config)
    yield SuggestionConcatModel
    _disconnect(SuggestionConcatModel)
