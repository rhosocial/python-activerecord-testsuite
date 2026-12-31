# src/rhosocial/activerecord/testsuite/feature/backend/suggestion/scenarios/test_generated_key_lifecycle.py
"""The generated key, end to end: DDL answer, INSERT, read-back answer."""

import pytest
from rhosocial.activerecord.backend.expression.types import IntegerType
from rhosocial.activerecord.backend.suggestion.definitions import (
    GeneratedKeyAction,
    GeneratedKeyRequest,
    ReturningMechanism,
)
from rhosocial.activerecord.backend.suggestion.protocols import (
    DMLReturningSuggestionSupport,
    GeneratedKeySuggestionSupport,
)

from rhosocial.activerecord.testsuite.feature.backend.suggestion.scenarios.fixtures.operations import (
    suggestion_fixtures,
)

pytestmark = [
    # Both suggestion points are request-shaped (request in, plan out), so the
    # marker asserts the protocol only; each answer is checked by the test.
    pytest.mark.requires_protocol((GeneratedKeySuggestionSupport, None)),
    pytest.mark.requires_protocol((DMLReturningSuggestionSupport, None)),
]


def _generated_key_answer(dialect):
    return dialect.suggest_generated_key(GeneratedKeyRequest(default_type=IntegerType(dialect)))


def _generated_key_fixture(generated_model_class):
    """The fixture table the generated-key model is written to."""
    for fixture in suggestion_fixtures():
        if fixture.source is generated_model_class:
            return fixture
    raise LookupError(
        "no suggestion fixture is registered for {}".format(generated_model_class.__name__)
    )


def test_the_default_answer_matches_the_rendered_ddl(
    generated_model_class, dialect, suggestion_schema
):
    """The mechanism the suggestion names is the one the DDL contains."""
    if not hasattr(dialect, "suggest_generated_key"):
        pytest.skip("this dialect has no generated-key suggestion")

    answer = _generated_key_answer(dialect)
    if answer.action is not GeneratedKeyAction.GENERATE and (
        answer.action is not GeneratedKeyAction.EMBED_IN_TYPE
    ):
        pytest.skip(f"the dialect declines a generated key ({answer.reason})")

    ddl = (
        _generated_key_fixture(generated_model_class)
        .create_statement(dialect)
        .to_sql()[0]
        .upper()
    )

    if answer.action is GeneratedKeyAction.GENERATE:
        assert answer.clause is not None
        rendered = answer.clause.to_sql()[0].strip().upper()
        assert rendered in ddl, (
            "the suggested clause is not in the rendered DDL: " f"{rendered!r} not in {ddl!r}"
        )
    else:
        assert answer.storage_type is not None
        rendered = answer.storage_type.to_sql()[0].upper()
        assert rendered in ddl, (
            "the suggested storage type is not in the rendered DDL: " f"{rendered!r} not in {ddl!r}"
        )


def test_a_new_record_gets_a_key(generated_model_class, dialect, suggestion_schema):
    """Omitting the key lets the server supply one, and it is readable."""
    answer = _generated_key_answer(dialect)
    if not answer.actionable:
        pytest.skip(f"the dialect declines a generated key ({answer.reason})")

    first = generated_model_class(name="first")
    first.save()
    assert first.id is not None, (
        "the row was written without a key and no key came back; the generated-key "
        "suggestion therefore claims a mechanism the write path cannot use"
    )

    second = generated_model_class(name="second")
    second.save()
    assert second.id is not None
    assert second.id != first.id


def test_the_read_back_plan_agrees_with_the_declaration(
    generated_model_class, dialect, suggestion_schema
):
    """The DML answer for this key is a mechanism that can actually return it."""
    key = _generated_key_answer(dialect)
    if not key.actionable:
        pytest.skip(f"the dialect declines a generated key ({key.reason})")

    request = generated_model_class._build_dml_returning_request(bulk=False, caller_key=False)
    plan = dialect.suggest_dml_returning(request)
    assert plan.writable is True

    if plan.mechanism is ReturningMechanism.NONE:
        pytest.skip(
            f"{dialect.name} declares a database-generated key but documents no "
            "read-back mechanism; the DDL answer and the DML answer are "
            "intentionally not the same promise"
        )

    assert plan.mechanism in (
        ReturningMechanism.IMMEDIATE,
        ReturningMechanism.FOLLOW_UP,
    )
