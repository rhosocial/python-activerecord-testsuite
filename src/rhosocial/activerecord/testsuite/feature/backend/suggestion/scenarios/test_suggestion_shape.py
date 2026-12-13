# src/rhosocial/activerecord/testsuite/feature/backend/suggestion/scenarios/test_suggestion_shape.py
"""Cross-group shapes, without a database.

These assertions catch the contradictions a per-group test cannot see: a read
-back mechanism that relies on a generated key the DDL answer declines, a
preference silently replaced by another mechanism, or a function catalogue that
still carries availability flags instead of the supported set.
"""

import pytest
from rhosocial.activerecord.backend.expression.types import IntegerType
from rhosocial.activerecord.backend.suggestion.definitions import (
    DMLReturningRequest,
    GeneratedKeyAction,
    GeneratedKeyPreference,
    GeneratedKeyRequest,
    ObjectKind,
    PrimaryKeyShape,
    ReturningMechanism,
    ReturningResult,
)
from rhosocial.activerecord.backend.suggestion.protocols import (
    DMLReturningSuggestionSupport,
    FunctionSuggestionSupport,
    GeneratedKeySuggestionSupport,
)

pytestmark = [
    # Request-shaped suggestion points: presence is what the marker can assert.
    pytest.mark.requires_protocol((GeneratedKeySuggestionSupport, None)),
    pytest.mark.requires_protocol((DMLReturningSuggestionSupport, None)),
    pytest.mark.requires_protocol((FunctionSuggestionSupport, None)),
]


def _integer_key_request(dialect) -> GeneratedKeyRequest:
    return GeneratedKeyRequest(default_type=IntegerType(dialect))


def test_the_function_catalogue_is_a_supported_set(dialect):
    catalogue = dialect.suggest_functions()
    assert isinstance(
        catalogue.functions, frozenset
    ), "the catalogue must hold only supported names, not per-name flags"
    assert all(isinstance(name, str) for name in catalogue.functions)


def test_scalar_identity_requires_an_actionable_key_answer(dialect):
    """A scalar identity mechanism cannot rest on a key the DDL declines."""
    request = DMLReturningRequest(
        object_kind=ObjectKind.TABLE,
        primary_key=PrimaryKeyShape(columns=("id",), integer=True, database_generated=True),
    )
    plan = dialect.suggest_dml_returning(request)
    if (
        plan.mechanism is not ReturningMechanism.IMMEDIATE
        or plan.result is not ReturningResult.SCALAR
    ):
        return

    answer = dialect.suggest_generated_key(_integer_key_request(dialect))
    assert answer.actionable, (
        f"{dialect.name} reads the new key as an immediate scalar but its "
        f"generated-key answer is {answer.action.value!r}, so the value it "
        "expects the server to assign may never be assigned"
    )


@pytest.mark.parametrize(
    "preference, mechanism",
    (
        (GeneratedKeyPreference.AUTO_INCREMENT, "auto_increment"),
        (GeneratedKeyPreference.IDENTITY, "identity"),
        (GeneratedKeyPreference.SERIAL, "serial"),
        (GeneratedKeyPreference.SEQUENCE, "sequence"),
    ),
)
def test_a_preference_is_honoured_or_refused_never_replaced(dialect, preference, mechanism):
    """An explicit preference either answers that mechanism or says unsupported."""
    answer = dialect.suggest_generated_key(
        GeneratedKeyRequest(default_type=IntegerType(dialect), preference=preference)
    )
    if answer.action is GeneratedKeyAction.UNSUPPORTED:
        assert answer.mechanism.value == "none"
        assert (
            answer.alternatives
        ), "a refused preference must name the mechanisms this dialect does offer"
        return
    assert answer.mechanism.value == mechanism, (
        f"{dialect.name} was asked for {preference.value!r} and answered "
        f"{answer.mechanism.value!r} without reporting the substitution"
    )
