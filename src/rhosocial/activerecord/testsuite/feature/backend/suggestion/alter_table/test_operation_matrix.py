# src/rhosocial/activerecord/testsuite/feature/backend/suggestion/alter_table/test_operation_matrix.py
"""What this backend's ALTER answers mean, per operation (C3, C5).

The contract in ``test_operation_contract.py`` is about shape. This module is
about content: an implemented operation answers as a native chain, a refusal,
or a satisfied answer with no value. Nothing here asserts a specific answer for
a specific backend -- that is the backend's own live probe -- but every answer
must be one of the three kinds, and a refusal must name a typed alternative or
fallback plus a reason.
"""

import pytest
from rhosocial.activerecord.backend.suggestion import (
    AlterModifyColumnRequest,
    AlterSuggestionBase,
    AlterTableOperation,
    ChangePointFallback,
    FailurePolicy,
    SuggestionAnswerStatus,
    SuggestionValueState,
    TableAdvisory,
    definitions,
    dialect_transactional_ddl,
)
from rhosocial.activerecord.backend.suggestion import protocols as suggestion_protocols
from rhosocial.activerecord.backend.suggestion import resolve_alter_suggestion

_OPERATIONS = list(AlterTableOperation)

_REQUIRED = {
    AlterTableOperation.DROP_COLUMN: {"name": "legacy"},
    AlterTableOperation.RENAME_COLUMN: {"name": "legacy", "new_name": "current"},
    AlterTableOperation.MODIFY_COLUMN: {"name": "amount"},
    AlterTableOperation.REORDER_COLUMN: {"name": "amount"},
    AlterTableOperation.DROP_INDEX: {"name": "ix_amount"},
    AlterTableOperation.RENAME_INDEX: {"name": "ix_amount", "new_name": "ix_value"},
    AlterTableOperation.RENAME_CONSTRAINT: {"name": "uq_amount", "new_name": "uq_value"},
    AlterTableOperation.DROP_SEQUENCE: {"name": "amount_seq"},
    AlterTableOperation.ALTER_SEQUENCE: {"name": "amount_seq"},
    AlterTableOperation.RENAME_TABLE: {"new_name": "orders_v2"},
}


def _camel(operation):
    return "".join(part.capitalize() for part in operation.value.split("_"))


def _schema(operation):
    """The request, protocol and value class the operation is named by."""
    stem = "Alter" + _camel(operation)
    request_name = stem + "Request"
    protocol_name = stem + "SuggestionSupport"
    value_name = stem + "Suggestion"
    assert request_name in vars(definitions), f"{request_name} is missing from the shared schema"
    assert protocol_name in vars(
        suggestion_protocols
    ), f"{protocol_name} is missing from the shared schema"
    assert value_name in vars(definitions), f"{value_name} is missing from the shared schema"
    return (
        vars(definitions)[request_name],
        vars(suggestion_protocols)[protocol_name],
        vars(definitions)[value_name],
    )


def _request_class(operation):
    return _schema(operation)[0]


def _request(operation):
    return _request_class(operation)(**_REQUIRED.get(operation, {}))


@pytest.mark.parametrize("operation", _OPERATIONS, ids=lambda op: op.value)
def test_the_resolution_maps_each_operation_to_its_protocol_and_value(dialect, operation):
    """Presence of the operation's protocol, and only it, decides the answer type."""
    request_class, protocol, value_class = _schema(operation)
    request = _request(operation)
    assert type(request) is request_class
    assert request.operation is operation
    resolution = resolve_alter_suggestion(dialect, request)
    assert resolution.implemented is isinstance(dialect, protocol)
    if resolution.implemented:
        assert isinstance(resolution.answer, value_class)
    else:
        assert resolution.answer is None


@pytest.mark.parametrize("operation", _OPERATIONS, ids=lambda op: op.value)
def test_an_implemented_operation_answers_one_of_three_kinds(dialect, operation):
    resolution = resolve_alter_suggestion(dialect, _request(operation))
    if not resolution.implemented:
        return
    answer = resolution.answer
    assert isinstance(answer, AlterSuggestionBase)
    if answer.status is SuggestionAnswerStatus.REFUSED:
        assert answer.state is SuggestionValueState.ABSENT
        return
    assert answer.status is SuggestionAnswerStatus.SATISFIED
    if answer.state is SuggestionValueState.VALUED:
        assert answer.statements
    else:
        assert answer.statements == ()


@pytest.mark.parametrize("operation", _OPERATIONS, ids=lambda op: op.value)
def test_a_refusal_names_an_alternative_or_a_fallback(dialect, operation):
    resolution = resolve_alter_suggestion(dialect, _request(operation))
    if not resolution.implemented:
        return
    answer = resolution.answer
    if answer.status is not SuggestionAnswerStatus.REFUSED:
        return
    assert answer.alternatives or answer.fallbacks
    assert all(isinstance(item, AlterTableOperation) for item in answer.alternatives)
    assert all(isinstance(item, ChangePointFallback) for item in answer.fallbacks)
    assert answer.reason


@pytest.mark.parametrize("operation", _OPERATIONS, ids=lambda op: op.value)
def test_an_implemented_answer_reports_what_was_requested(dialect, operation):
    request = _request(operation)
    resolution = resolve_alter_suggestion(dialect, request)
    if not resolution.implemented:
        return
    assert resolution.answer.reports_cover(request.requested)


@pytest.mark.parametrize("operation", _OPERATIONS, ids=lambda op: op.value)
def test_a_valued_chain_never_promises_more_than_the_dialect_can_roll_back(dialect, operation):
    resolution = resolve_alter_suggestion(dialect, _request(operation))
    if not resolution.implemented:
        return
    answer = resolution.answer
    if answer.state is not SuggestionValueState.VALUED:
        return
    if not dialect_transactional_ddl(dialect):
        assert answer.failure_policy is not FailurePolicy.ATOMIC
        if len(answer.steps) > 1:
            assert TableAdvisory.NON_TRANSACTIONAL_CHAIN in answer.advisories


def test_a_modify_that_needs_a_backfill_is_reported_incomplete(dialect):
    request = AlterModifyColumnRequest(name="amount", needs_backfill=True)
    resolution = resolve_alter_suggestion(dialect, request)
    if not resolution.implemented:
        return
    answer = resolution.answer
    if answer.state is not SuggestionValueState.VALUED:
        return
    assert answer.requires_data
    assert not answer.is_complete


@pytest.mark.parametrize("operation", _OPERATIONS, ids=lambda op: op.value)
def test_an_implemented_answer_is_reproducible(dialect, operation):
    request = _request(operation)
    first = resolve_alter_suggestion(dialect, request)
    second = resolve_alter_suggestion(dialect, request)
    assert first.implemented == second.implemented
    if not first.implemented:
        return
    assert first.answer.status is second.answer.status
    assert first.answer.state is second.answer.state
    assert first.answer.step_roles == second.answer.step_roles
    assert first.answer.alternatives == second.answer.alternatives
    assert first.answer.fallbacks == second.answer.fallbacks
    assert first.answer.property_reports == second.answer.property_reports
