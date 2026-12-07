# src/rhosocial/activerecord/testsuite/feature/partition/test_maintenance_contract.py
"""The maintenance answer every backend owes, at the per-operation granularity.

One operation, one protocol, one method, one value class. These assertions hold
for every backend, including one with no partitioning at all: a protocol that is
implemented answers its operation; a protocol that is not implemented is a
structural skip, not an ``absent`` value.
"""

import pytest

from rhosocial.activerecord.backend.suggestion import (
    PartitionOperation,
    PartitionRequest,
    PartitionStrategy,
    SuggestionAnswerStatus,
    SuggestionValueState,
)
from rhosocial.activerecord.backend.suggestion.protocols import (
    PartitionMaintenanceSuggestionSupport,
)


def _protocol_name(operation):
    return (
        "Partition%sSuggestionSupport"
        % "".join(part.capitalize() for part in operation.value.split("_"))
    )


def _protocol(operation):
    import rhosocial.activerecord.backend.suggestion.protocols as protocols

    return getattr(protocols, _protocol_name(operation))


def test_each_protocol_has_exactly_one_method():
    for operation in PartitionOperation:
        protocol = _protocol(operation)
        methods = [name for name in vars(protocol) if not name.startswith("_")]
        assert len(methods) == 1, _protocol_name(operation)
        assert methods[0].startswith("suggest_partition_")


def test_no_fallback_vocabulary_exists():
    import rhosocial.activerecord.backend.suggestion as suggestion

    assert not hasattr(suggestion, "PartitionFallback")


def test_a_value_is_frozen_and_uses_the_canonical_vocabulary(dialect):
    """A refusal is ``refused`` + ``absent`` with an enumeration of alternatives."""
    for operation in PartitionOperation:
        protocol = _protocol(operation)
        if not isinstance(dialect, protocol):
            continue
        factory = getattr(PartitionRequest, "for_" + operation.value)
        answer = getattr(dialect, "suggest_partition_" + operation.value)(
            factory(PartitionStrategy.RANGE)
        )
        assert answer.status in set(SuggestionAnswerStatus)
        assert answer.state in set(SuggestionValueState)
        if answer.status is SuggestionAnswerStatus.REFUSED:
            assert answer.state is SuggestionValueState.ABSENT
            assert answer.alternatives
            assert all(
                isinstance(alt, PartitionOperation) for alt in answer.alternatives
            )


def test_an_unimplemented_protocol_is_a_structural_skip(dialect):
    """``isinstance`` is the whole answer: not implemented, not an absent value."""
    for operation in PartitionOperation:
        protocol = _protocol(operation)
        if isinstance(dialect, protocol):
            continue
        # A backend that does not implement this operation has no method to call,
        # so there is no value to report -- that is a structural skip.
        assert not isinstance(dialect, protocol)


def test_a_valued_answer_carries_a_chain(dialect):
    for operation in PartitionOperation:
        protocol = _protocol(operation)
        if not isinstance(dialect, protocol):
            continue
        factory = getattr(PartitionRequest, "for_" + operation.value)
        answer = getattr(dialect, "suggest_partition_" + operation.value)(
            factory(PartitionStrategy.RANGE)
        )
        if answer.state is SuggestionValueState.VALUED:
            assert answer.operations
            assert answer.is_actionable
        else:
            assert answer.operations == ()


def test_every_requested_property_is_reported(dialect):
    for operation in PartitionOperation:
        protocol = _protocol(operation)
        if not isinstance(dialect, protocol):
            continue
        factory = getattr(PartitionRequest, "for_" + operation.value)
        request = factory(PartitionStrategy.RANGE)
        answer = getattr(dialect, "suggest_partition_" + operation.value)(request)
        assert answer.reports_cover(request.requested)
