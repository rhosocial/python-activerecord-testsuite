# src/rhosocial/activerecord/testsuite/feature/backend/suggestion/partition/test_operation_matrix.py
"""What each backend's answer *means*, per operation.

The contract in ``test_maintenance_contract.py`` is about shape. This module is
about content: for a given backend, an implemented operation answers as a
native chain, a refusal, or a satisfied answer with no value. Nothing here
asserts a specific answer for a specific backend -- that is the backend's own
live probe -- but every answer must be one of the three kinds, and a refusal
must name :class:`PartitionOperation` alternatives.
"""

import pytest

from rhosocial.activerecord.backend.expression.objects import Table
from rhosocial.activerecord.backend.suggestion import (
    PartitionOperation,
    PartitionRequestBase,
    PartitionStrategy,
    SuggestionAnswerStatus,
    SuggestionValueState,
    resolve_partition_suggestion,
)

#: operation -> its request class, discovered from the shared schema.
REQUEST_CLASSES = {
    request_class.OPERATION: request_class
    for request_class in PartitionRequestBase.__subclasses__()
}

_OPERATIONS = list(PartitionOperation)


def _request(dialect, operation):
    request_class = REQUEST_CLASSES[operation]
    if request_class.__name__ == "PartitionTableDropRequest":
        return request_class(PartitionStrategy.RANGE, table=Table(dialect, "partition_matrix"))
    return request_class(PartitionStrategy.RANGE)


def test_the_shared_schema_has_one_request_class_per_operation():
    assert set(REQUEST_CLASSES) == set(PartitionOperation)
    assert len(set(REQUEST_CLASSES.values())) == 26


@pytest.mark.parametrize("operation", _OPERATIONS, ids=lambda op: op.value)
def test_an_implemented_operation_answers_one_of_three_kinds(dialect, operation):
    resolution = resolve_partition_suggestion(dialect, _request(dialect, operation))
    if not resolution.implemented:
        return
    answer = resolution.answer
    if answer.status is SuggestionAnswerStatus.REFUSED:
        assert answer.state is SuggestionValueState.ABSENT
        return
    assert answer.status is SuggestionAnswerStatus.SATISFIED
    if answer.state is SuggestionValueState.VALUED:
        assert answer.operations
    else:
        assert answer.operations == ()


@pytest.mark.parametrize("operation", _OPERATIONS, ids=lambda op: op.value)
def test_a_refusal_names_an_alternative_operation(dialect, operation):
    resolution = resolve_partition_suggestion(dialect, _request(dialect, operation))
    if not resolution.implemented:
        return
    answer = resolution.answer
    if answer.status is not SuggestionAnswerStatus.REFUSED:
        return
    assert answer.alternatives
    assert all(isinstance(alt, PartitionOperation) for alt in answer.alternatives)


@pytest.mark.parametrize("operation", _OPERATIONS, ids=lambda op: op.value)
def test_an_implemented_answer_is_reproducible(dialect, operation):
    request = _request(dialect, operation)
    first = resolve_partition_suggestion(dialect, request)
    second = resolve_partition_suggestion(dialect, request)
    assert first.implemented == second.implemented
    if not first.implemented:
        return
    assert first.answer.status is second.answer.status
    assert first.answer.state is second.answer.state
    assert first.answer.alternatives == second.answer.alternatives
    assert first.answer.property_reports == second.answer.property_reports
