# src/rhosocial/activerecord/testsuite/feature/backend/suggestion/drop_table/test_drop_table_answers.py
"""What this backend's DROP TABLE answer must be consistent with (C3-C5).

Nothing here asserts a specific statement or a specific backend's choice: the
plan may be inline or split, valued or absent. What is asserted is the
relationship between the answer's own fields -- reports cover the request,
the failure policy follows the transactional-DDL promise, and a refusal names
a typed alternative.
"""

from rhosocial.activerecord.backend.expression.objects import Table
from rhosocial.activerecord.backend.suggestion import (
    ChangePointFallback,
    DropTableFallback,
    DropTableRequest,
    DropTableSuggestion,
    FailurePolicy,
    SuggestionAnswerStatus,
    TableAdvisory,
    resolve_table_suggestion,
)
from rhosocial.activerecord.backend.suggestion.protocols import (
    DropTableSuggestionSupport,
)


def _request(dialect):
    return DropTableRequest(table=Table(dialect, "drop_table_contract"))


def test_c4_protocol_presence_drives_the_resolution(dialect):
    resolution = resolve_table_suggestion(dialect, _request(dialect))
    assert (
        resolution.implemented is True
    ), "every backend implements the DROP TABLE lifecycle protocol"
    assert isinstance(resolution.answer, DropTableSuggestion)
    assert isinstance(dialect, DropTableSuggestionSupport)


def test_c3_every_requested_property_is_reported(dialect):
    request = _request(dialect)
    answer = resolve_table_suggestion(dialect, request).answer
    assert answer.reports_cover(request.requested)


def test_c5_the_failure_policy_follows_the_transactional_promise(dialect):
    answer = resolve_table_suggestion(dialect, _request(dialect)).answer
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
    answer = resolve_table_suggestion(dialect, _request(dialect)).answer
    if answer.status is not SuggestionAnswerStatus.REFUSED:
        return
    assert answer.alternatives
    assert all(
        isinstance(item, (DropTableFallback, ChangePointFallback)) for item in answer.alternatives
    )
    assert answer.reason
