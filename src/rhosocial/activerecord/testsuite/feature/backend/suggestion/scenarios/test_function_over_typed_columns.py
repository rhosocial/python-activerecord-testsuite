# src/rhosocial/activerecord/testsuite/feature/backend/suggestion/scenarios/test_function_over_typed_columns.py
"""The function suggestion, end to end, over columns the type triad resolved."""

import pytest
from rhosocial.activerecord.backend.expression import Column
from rhosocial.activerecord.backend.expression.functions import concat_op
from rhosocial.activerecord.backend.suggestion.protocols import (
    FunctionSuggestionSupport,
    StringConcatenationSuggestionSupport,
)

pytestmark = [
    pytest.mark.requires_protocol((FunctionSuggestionSupport, None)),
    pytest.mark.requires_protocol((StringConcatenationSuggestionSupport, None)),
]


def test_the_concat_spelling_is_what_the_catalogue_claims(dialect):
    """A function answer must name a function the catalogue lists."""
    from rhosocial.activerecord.backend.suggestion import ConcatenationMechanism

    suggestion = dialect.suggest_string_concatenation()
    if suggestion.mechanism is not ConcatenationMechanism.FUNCTION:
        return  # the dialect uses the || operator; no catalogue entry is implied

    catalogue = dialect.suggest_functions().functions
    names = {name.lower() for name in catalogue}
    assert suggestion.function.lower() in names, (
        f"{dialect.name} recommends concatenation via {suggestion.function!r}, "
        "but its function catalogue does not list that name"
    )


def test_concatenation_renders_and_executes(
    concat_model_class, dialect, database, suggestion_schema
):
    """The rendered spelling runs and returns the concatenated value."""
    row = concat_model_class(left="foo", right="bar")
    row.save()

    expression = concat_op(
        dialect,
        Column(dialect, "left", table="suggestion_concat"),
        Column(dialect, "right", table="suggestion_concat"),
    )
    sql, params = expression.to_sql()

    rows = database.fetch_all(f"SELECT {sql} AS combined FROM suggestion_concat", params)
    assert rows
    assert rows[0]["combined"] == "foobar", (
        f"the concatenation answer rendered {sql!r}, which returned "
        f"{rows[0]['combined']!r} instead of 'foobar'"
    )
