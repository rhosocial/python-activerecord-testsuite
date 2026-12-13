# src/rhosocial/activerecord/testsuite/feature/backend/suggestion/scenarios/fixtures/operations.py
"""Fixture-table declarations for the suggestion scenarios."""

from rhosocial.activerecord.testsuite.feature.basic.fixtures.operations import (
    TableFixture,
)

__all__ = ["suggestion_fixtures"]


def suggestion_fixtures():
    """The three tables this directory creates and drops.

    Built lazily so importing the fixture declaration does not import the
    model classes at module import time.
    """
    from .suggestion_models import (
        SuggestionBareFieldModel,
        SuggestionConcatModel,
        SuggestionGeneratedKeyModel,
    )

    return (
        TableFixture(table="suggestion_bare_fields", source=SuggestionBareFieldModel),
        TableFixture(table="suggestion_generated_keys", source=SuggestionGeneratedKeyModel),
        TableFixture(table="suggestion_concat", source=SuggestionConcatModel),
    )
