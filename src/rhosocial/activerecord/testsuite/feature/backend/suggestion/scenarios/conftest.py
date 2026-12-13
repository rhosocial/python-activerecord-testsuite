# src/rhosocial/activerecord/testsuite/feature/backend/suggestion/scenarios/conftest.py
"""L2 environment fixtures for the four-group suggestion scenarios.

This directory is one database per scenario. It creates the three scenario
tables before each test and drops them after, so a generated-key test starts
from a reset identity state and the round-trip test never sees a leftover row.
"""

from rhosocial.activerecord.testsuite.feature.backend.suggestion.conftest import *  # noqa: F401,F403

import pytest
from rhosocial.activerecord.backend.options import ExecutionOptions
from rhosocial.activerecord.backend.schema import StatementType
from rhosocial.activerecord.base.derivation import _TableDeriver

from rhosocial.activerecord.testsuite.feature.backend.suggestion.scenarios.fixtures.operations import (
    suggestion_fixtures,
)
from rhosocial.activerecord.testsuite.feature.backend.suggestion.scenarios.fixtures.suggestion_models import (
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


@pytest.fixture(name="suggestion_schema", autouse=True)
def suggestion_schema(database):
    """Create the three scenario tables, then drop them."""
    create_statements = tuple(
        _TableDeriver(fixture.source, database.dialect).create_statement()
        for fixture in suggestion_fixtures()
    )
    drop_statements = tuple(
        _TableDeriver(fixture.source, database.dialect).drop_statement()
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
