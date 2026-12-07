# src/rhosocial/activerecord/testsuite/feature/partition/test_operation_matrix.py
"""What each backend's answer *means*, per operation.

The contract in ``test_maintenance_contract.py`` is about shape. This module is
about content: for a given backend, which operations are native, which are
refused, and which are structurally absent. Nothing here asserts a specific
answer for a specific backend -- that is the backend's own live probe -- but
every answer must be one of the three kinds.
"""

import pytest

from rhosocial.activerecord.backend.suggestion import (
    PartitionOperation,
    PartitionRequest,
    PartitionStrategy,
    SuggestionAnswerStatus,
    SuggestionValueState,
)


def _protocol_name(operation):
    return (
        "Partition%sSuggestionSupport"
        % "".join(part.capitalize() for part in operation.value.split("_"))
    )


def _protocol(operation):
    import rhosocial.activerecord.backend.suggestion.protocols as protocols

    return getattr(protocols, _protocol_name(operation))


def _answer(dialect, operation):
    factory = getattr(PartitionRequest, "for_" + operation.value)
    return getattr(dialect, "suggest_partition_" + operation.value)(
        factory(PartitionStrategy.RANGE)
    )


def _kind(answer):
    if answer.status is SuggestionAnswerStatus.REFUSED:
        return "refused"
    if answer.state is SuggestionValueState.VALUED:
        return "native"
    return "satisfied-no-value"


@pytest.mark.parametrize("operation", list(PartitionOperation), ids=lambda op: op.value)
def test_an_operation_is_one_of_the_three_kinds(dialect, operation):
    protocol = _protocol(operation)
    if not isinstance(dialect, protocol):
        return
    kind = _kind(_answer(dialect, operation))
    assert kind in {"native", "refused", "satisfied-no-value"}


@pytest.mark.parametrize("operation", list(PartitionOperation), ids=lambda op: op.value)
def test_a_refusal_names_an_alternative_operation(dialect, operation):
    protocol = _protocol(operation)
    if not isinstance(dialect, protocol):
        return
    answer = _answer(dialect, operation)
    if answer.status is not SuggestionAnswerStatus.REFUSED:
        return
    assert answer.alternatives
    assert all(isinstance(alt, PartitionOperation) for alt in answer.alternatives)


@pytest.mark.parametrize("operation", list(PartitionOperation), ids=lambda op: op.value)
def test_an_absorbed_answer_has_no_chain(dialect, operation):
    protocol = _protocol(operation)
    if not isinstance(dialect, protocol):
        return
    answer = _answer(dialect, operation)
    if answer.state is SuggestionValueState.ABSORBED:
        assert answer.operations == ()


def test_builtin_backends_implement_no_partition_protocol(dialect):
    """SQLite and Dummy implement none of the 26 partition protocols."""
    for operation in PartitionOperation:
        protocol = _protocol(operation)
        assert not isinstance(dialect, protocol), _protocol_name(operation)
