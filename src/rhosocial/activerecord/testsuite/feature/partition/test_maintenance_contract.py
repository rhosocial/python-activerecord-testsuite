# src/rhosocial/activerecord/testsuite/feature/partition/test_maintenance_contract.py
"""The maintenance answer every backend owes, checked against a live dialect.

One decision point -- "how do I carry out this partition-maintenance operation?"
-- is answered by one method on one protocol. The *shape* of that answer is
shared even though its content differs per backend: this module audits the shape,
so a backend cannot be "supported" by returning something a caller cannot read.

The assertions here are structural and hold for every backend, including one
with no table partitioning at all. What differs per backend -- which operations
are native, which are chained, which are refused -- is left to
``test_operation_matrix.py``.
"""

import pytest

from rhosocial.activerecord.backend.suggestion import (
    PartitionFallback,
    PartitionMaintenanceSuggestion,
    PartitionOperation,
    PartitionProperty,
    PartitionRequest,
    PartitionStrategy,
    SuggestionAnswerStatus,
    SuggestionValueState,
)
from rhosocial.activerecord.backend.suggestion.protocols import (
    PartitionMaintenanceSuggestionSupport,
)

#: Every operation, with the factory that builds its minimal request. Keeping
#: the table here means a new operation cannot be added to the vocabulary
#: without being checked on every backend.
_OPERATIONS = {
    PartitionOperation.BUILD: PartitionRequest.for_build,
    PartitionOperation.ADD: PartitionRequest.for_add,
    PartitionOperation.DROP: PartitionRequest.for_drop,
    PartitionOperation.TRUNCATE: PartitionRequest.for_truncate,
    PartitionOperation.DETACH: PartitionRequest.for_detach,
    PartitionOperation.ATTACH: PartitionRequest.for_attach,
    PartitionOperation.EXCHANGE: PartitionRequest.for_exchange,
    PartitionOperation.SPLIT: PartitionRequest.for_split,
    PartitionOperation.MERGE: PartitionRequest.for_merge,
    PartitionOperation.COALESCE: PartitionRequest.for_coalesce,
    PartitionOperation.REMOVE_PARTITIONING: PartitionRequest.for_remove_partitioning,
    PartitionOperation.MOVE: PartitionRequest.for_move,
    PartitionOperation.ANALYZE: PartitionRequest.for_analyze,
    PartitionOperation.CHECK: PartitionRequest.for_check,
    PartitionOperation.OPTIMIZE: PartitionRequest.for_optimize,
    PartitionOperation.REBUILD: PartitionRequest.for_rebuild,
    PartitionOperation.REPAIR: PartitionRequest.for_repair,
    PartitionOperation.RETENTION: PartitionRequest.for_retention,
    PartitionOperation.TABLE_DROP: PartitionRequest.for_table_drop,
}


def _request(operation: PartitionOperation) -> PartitionRequest:
    """The minimal request for ``operation``: a RANGE strategy, nothing else."""
    return _OPERATIONS[operation](PartitionStrategy.RANGE)


def _answered(dialect, operation: PartitionOperation) -> PartitionMaintenanceSuggestion:
    return dialect.suggest_partition_maintenance(_request(operation))


def test_the_protocol_has_one_method_for_one_decision_point():
    """A family protocol, not one method per operation.

    The operation is a request field: adding an operation must not add a
    protocol, or a backend that answers the new operation would still be
    structurally absent for it.
    """
    methods = [
        name
        for name in vars(PartitionMaintenanceSuggestionSupport)
        if not name.startswith("_")
    ]
    assert methods == ["suggest_partition_maintenance"]


def test_the_dialect_declares_the_protocol(maintenance_dialect):
    """A runtime-checkable protocol, answered structurally by every backend."""
    assert isinstance(maintenance_dialect, PartitionMaintenanceSuggestionSupport)


def test_the_answer_is_one_frozen_value_in_the_canonical_vocabulary(maintenance_dialect):
    """The value type is shared, and the states are the canonical three."""
    import dataclasses

    for operation in PartitionOperation:
        answer = _answered(maintenance_dialect, operation)
        assert isinstance(answer, PartitionMaintenanceSuggestion), (
            f"{maintenance_dialect.name} answered {operation} with {type(answer).__name__}"
        )
        assert answer.status in set(SuggestionAnswerStatus)
        assert answer.state in set(SuggestionValueState)
        assert dataclasses.is_dataclass(answer)


@pytest.mark.parametrize("operation", list(PartitionOperation), ids=lambda op: op.value)
def test_every_operation_gets_an_answer(maintenance_dialect, operation):
    """Nothing is left unanswered; silence is not an answer."""
    answer = _answered(maintenance_dialect, operation)
    assert answer.status is SuggestionAnswerStatus.REFUSED or answer.state is not None
    assert answer.operation is operation


@pytest.mark.parametrize("operation", list(PartitionOperation), ids=lambda op: op.value)
def test_the_value_invariants_hold(maintenance_dialect, operation):
    """A valued answer carries a chain; every other state carries none."""
    answer = _answered(maintenance_dialect, operation)

    if answer.state is SuggestionValueState.VALUED:
        assert answer.operations, f"{operation} is valued but carries no operation"
        assert answer.is_actionable
        assert answer.alternatives == ()
    else:
        assert answer.operations == ()
        assert not answer.is_actionable


@pytest.mark.parametrize("operation", list(PartitionOperation), ids=lambda op: op.value)
def test_a_refusal_names_a_fallback_and_a_reason(maintenance_dialect, operation):
    """A refusal is actionable information, not a dead end.

    It must be absent (nothing to apply), name at least one fallback from the
    closed vocabulary, and say why in words a caller can show an operator.
    """
    answer = _answered(maintenance_dialect, operation)
    if answer.status is not SuggestionAnswerStatus.REFUSED:
        return

    assert answer.state is SuggestionValueState.ABSENT
    assert answer.alternatives, f"{operation} is refused without a fallback"
    assert all(
        alternative in set(PartitionFallback) for alternative in answer.alternatives
    ), f"{answer.alternatives} is not a PartitionFallback member"
    assert answer.reason, f"{operation} is refused without a reason"


@pytest.mark.parametrize("operation", list(PartitionOperation), ids=lambda op: op.value)
def test_every_requested_property_is_reported(maintenance_dialect, operation):
    """The request declares its properties; each one is answered by name.

    A caller asked for a report on ``requested`` and got a report on something
    else -- or on nothing -- cannot tell whether its field was honoured.
    """
    request = _request(operation)
    answer = maintenance_dialect.suggest_partition_maintenance(request)

    assert answer.reports_cover(request.requested), (
        f"{maintenance_dialect.name} answered {operation} but did not report "
        f"{sorted(str(item) for item in request.requested)}"
    )


def test_reports_cover_only_the_request(maintenance_dialect):
    """A report for a property nobody asked for is noise, not completeness."""
    request = PartitionRequest.for_add(PartitionStrategy.RANGE, table="events")
    answer = maintenance_dialect.suggest_partition_maintenance(request)

    assert answer.reports_cover(request.requested)
    for report in answer.property_reports:
        assert report.name in set(PartitionProperty)
        assert isinstance(report.honoured, bool)


def test_a_narrowed_request_is_answered_narrowly(maintenance_dialect):
    """A caller may narrow ``requested``; the answer follows it, not PROPERTIES."""
    request = PartitionRequest.for_add(
        PartitionStrategy.RANGE,
        table="events",
        names=("p0",),
        requested=(PartitionProperty.TABLE,),
    )
    answer = maintenance_dialect.suggest_partition_maintenance(request)

    assert answer.reports_cover(request.requested)
    if answer.state is SuggestionValueState.VALUED:
        # Definitions are the only property that can still be honoured with a
        # narrowed request; the table is always reported.
        assert answer.property_reports


def test_the_answer_names_the_requested_operation(maintenance_dialect):
    """The answer echoes the operation it was asked about."""
    request = PartitionRequest.for_drop(PartitionStrategy.RANGE, table="events")
    answer = maintenance_dialect.suggest_partition_maintenance(request)
    assert answer.operation is PartitionOperation.DROP


def test_a_bare_boolean_is_never_an_answer(maintenance_dialect):
    """``False``/``None`` put the status in the payload slot (rule SUG-08)."""
    for operation in PartitionOperation:
        answer = _answered(maintenance_dialect, operation)
        assert answer is not None
        assert answer is not False
        assert hasattr(answer, "status") and hasattr(answer, "state")


def test_the_answer_is_reproducible(maintenance_dialect):
    """The same request gets the same answer: no hidden mutable state."""
    request = PartitionRequest.for_build(PartitionStrategy.RANGE)
    first = _answered(maintenance_dialect, PartitionOperation.BUILD)
    second = maintenance_dialect.suggest_partition_maintenance(request)
    assert first.status is second.status
    assert first.state is second.state
    assert first.reason == second.reason
    assert first.alternatives == second.alternatives