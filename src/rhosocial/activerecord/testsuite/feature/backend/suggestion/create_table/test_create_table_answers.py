# src/rhosocial/activerecord/testsuite/feature/backend/suggestion/create_table/test_create_table_answers.py
"""What this backend's CREATE TABLE answer must be consistent with (C3-C5).

Nothing here asserts a specific statement or a specific backend's choice: the
plan may be inline or split, valued or absent, and a dialect without the
protocol is a structural skip. What is asserted is the relationship between the
answer's own fields -- reports cover the request, the failure policy follows the
transactional-DDL promise, and a refusal names a typed alternative.
"""

from rhosocial.activerecord.backend.expression.objects import Table
from rhosocial.activerecord.backend.suggestion import (
    ChangePointFallback,
    CreateTableFallback,
    CreateTableRequest,
    CreateTableSuggestion,
    FailurePolicy,
    SuggestionAnswerStatus,
    TableAdvisory,
    resolve_table_suggestion,
)
from rhosocial.activerecord.backend.suggestion.protocols import (
    CreateTableSuggestionSupport,
)

from ..contracts import assert_refusal_shape, assert_resolution


def _request(dialect):
    return CreateTableRequest(table=Table(dialect, "create_table_contract"))


def _answer(dialect):
    """The backend's answer, or ``None`` for a structural skip."""
    resolution = resolve_table_suggestion(dialect, _request(dialect))
    if not resolution.implemented:
        return None
    return resolution.answer


def test_c4_protocol_presence_drives_the_resolution(dialect):
    resolution = resolve_table_suggestion(dialect, _request(dialect))
    assert_resolution(
        dialect,
        CreateTableSuggestionSupport,
        resolution,
        CreateTableSuggestion,
    )


def test_c3_every_requested_property_is_reported(dialect):
    answer = _answer(dialect)
    if answer is None:
        return
    assert answer.reports_cover(_request(dialect).requested)


def test_c5_the_failure_policy_follows_the_transactional_promise(dialect):
    answer = _answer(dialect)
    if answer is None or answer.status is SuggestionAnswerStatus.REFUSED:
        return
    step_count = len(answer.steps) if answer.steps else 1
    if answer.transactional_ddl:
        assert answer.failure_policy is FailurePolicy.ATOMIC
        assert answer.advisories == ()
    elif step_count <= 1:
        assert answer.failure_policy is FailurePolicy.SINGLE_STATEMENT
        assert answer.advisories == ()
    else:
        assert answer.failure_policy is FailurePolicy.STOP_AND_REPORT
        assert set(answer.advisories) == {
            TableAdvisory.NON_TRANSACTIONAL_CHAIN,
            TableAdvisory.EXTERNAL_INTERFERENCE,
            TableAdvisory.NO_SUCCESS_GUARANTEE,
        }


def test_c2_a_refusal_names_a_typed_alternative_and_a_reason(dialect):
    answer = _answer(dialect)
    if answer is None:
        return
    assert_refusal_shape(answer, (CreateTableFallback, ChangePointFallback))
