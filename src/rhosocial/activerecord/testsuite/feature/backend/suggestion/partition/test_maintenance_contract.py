# src/rhosocial/activerecord/testsuite/feature/backend/suggestion/partition/test_maintenance_contract.py
"""The shape contract every backend owes, at per-operation granularity (C0-C6).

One operation, one request class, one protocol, one method, one value class.
These assertions hold for every backend, including one with no partitioning at
all: a protocol that is implemented answers its operation; a protocol that is
not implemented is a structural skip, not an ``absent`` value.

C7 (the version matrix) is owned by each backend's own tests: only a backend
knows which engine version it is running against and what that version changes.
"""

import dataclasses
import inspect

import pytest

from rhosocial.activerecord.backend.expression.objects import Table
from rhosocial.activerecord.backend.suggestion import (
    PartitionAddRequest,
    PartitionAddSuggestion,
    PartitionAnalyzeRequest,
    PartitionAnalyzeSuggestion,
    PartitionAttachRequest,
    PartitionAttachSuggestion,
    PartitionBuildRequest,
    PartitionBuildSuggestion,
    PartitionCheckRequest,
    PartitionCheckSuggestion,
    PartitionCoalesceRequest,
    PartitionCoalesceSuggestion,
    PartitionDetachRequest,
    PartitionDetachSuggestion,
    PartitionDropRequest,
    PartitionDropSuggestion,
    PartitionExchangeRequest,
    PartitionExchangeSuggestion,
    PartitionMergeRequest,
    PartitionMergeSuggestion,
    PartitionMoveRequest,
    PartitionMoveSuggestion,
    PartitionOperation,
    PartitionOptimizeRequest,
    PartitionOptimizeSuggestion,
    PartitionRebuildRequest,
    PartitionRebuildSuggestion,
    PartitionRemovePartitioningRequest,
    PartitionRemovePartitioningSuggestion,
    PartitionRepairRequest,
    PartitionRepairSuggestion,
    PartitionRetentionRequest,
    PartitionRetentionSuggestion,
    PartitionSplitRequest,
    PartitionSplitSuggestion,
    PartitionStrategy,
    PartitionSubAddRequest,
    PartitionSubAddSuggestion,
    PartitionSubCoalesceRequest,
    PartitionSubCoalesceSuggestion,
    PartitionSubDropRequest,
    PartitionSubDropSuggestion,
    PartitionSubExchangeRequest,
    PartitionSubExchangeSuggestion,
    PartitionSubMergeRequest,
    PartitionSubMergeSuggestion,
    PartitionSubMoveRequest,
    PartitionSubMoveSuggestion,
    PartitionSubSplitRequest,
    PartitionSubSplitSuggestion,
    PartitionTableDropRequest,
    PartitionTableDropSuggestion,
    PartitionTruncateRequest,
    PartitionTruncateSuggestion,
    SuggestionAnswerStatus,
    SuggestionValueState,
    resolve_partition_suggestion,
)
from rhosocial.activerecord.backend.suggestion import protocols as suggestion_protocols
from rhosocial.activerecord.backend.suggestion.protocols import (
    PartitionAddSuggestionSupport,
    PartitionAnalyzeSuggestionSupport,
    PartitionAttachSuggestionSupport,
    PartitionBuildSuggestionSupport,
    PartitionCheckSuggestionSupport,
    PartitionCoalesceSuggestionSupport,
    PartitionDetachSuggestionSupport,
    PartitionDropSuggestionSupport,
    PartitionExchangeSuggestionSupport,
    PartitionMergeSuggestionSupport,
    PartitionMoveSuggestionSupport,
    PartitionOptimizeSuggestionSupport,
    PartitionRebuildSuggestionSupport,
    PartitionRemovePartitioningSuggestionSupport,
    PartitionRepairSuggestionSupport,
    PartitionRetentionSuggestionSupport,
    PartitionSplitSuggestionSupport,
    PartitionSubAddSuggestionSupport,
    PartitionSubCoalesceSuggestionSupport,
    PartitionSubDropSuggestionSupport,
    PartitionSubExchangeSuggestionSupport,
    PartitionSubMergeSuggestionSupport,
    PartitionSubMoveSuggestionSupport,
    PartitionSubSplitSuggestionSupport,
    PartitionTableDropSuggestionSupport,
    PartitionTruncateSuggestionSupport,
)

#: operation -> its one request class.
REQUESTS = {
    PartitionOperation.BUILD: PartitionBuildRequest,
    PartitionOperation.ADD: PartitionAddRequest,
    PartitionOperation.DROP: PartitionDropRequest,
    PartitionOperation.TRUNCATE: PartitionTruncateRequest,
    PartitionOperation.DETACH: PartitionDetachRequest,
    PartitionOperation.ATTACH: PartitionAttachRequest,
    PartitionOperation.EXCHANGE: PartitionExchangeRequest,
    PartitionOperation.SPLIT: PartitionSplitRequest,
    PartitionOperation.MERGE: PartitionMergeRequest,
    PartitionOperation.COALESCE: PartitionCoalesceRequest,
    PartitionOperation.REMOVE_PARTITIONING: PartitionRemovePartitioningRequest,
    PartitionOperation.MOVE: PartitionMoveRequest,
    PartitionOperation.ANALYZE: PartitionAnalyzeRequest,
    PartitionOperation.CHECK: PartitionCheckRequest,
    PartitionOperation.OPTIMIZE: PartitionOptimizeRequest,
    PartitionOperation.REBUILD: PartitionRebuildRequest,
    PartitionOperation.REPAIR: PartitionRepairRequest,
    PartitionOperation.RETENTION: PartitionRetentionRequest,
    PartitionOperation.TABLE_DROP: PartitionTableDropRequest,
    PartitionOperation.SUB_ADD: PartitionSubAddRequest,
    PartitionOperation.SUB_DROP: PartitionSubDropRequest,
    PartitionOperation.SUB_SPLIT: PartitionSubSplitRequest,
    PartitionOperation.SUB_MERGE: PartitionSubMergeRequest,
    PartitionOperation.SUB_MOVE: PartitionSubMoveRequest,
    PartitionOperation.SUB_EXCHANGE: PartitionSubExchangeRequest,
    PartitionOperation.SUB_COALESCE: PartitionSubCoalesceRequest,
}

#: operation -> its one protocol.
PROTOCOLS = {
    PartitionOperation.BUILD: PartitionBuildSuggestionSupport,
    PartitionOperation.ADD: PartitionAddSuggestionSupport,
    PartitionOperation.DROP: PartitionDropSuggestionSupport,
    PartitionOperation.TRUNCATE: PartitionTruncateSuggestionSupport,
    PartitionOperation.DETACH: PartitionDetachSuggestionSupport,
    PartitionOperation.ATTACH: PartitionAttachSuggestionSupport,
    PartitionOperation.EXCHANGE: PartitionExchangeSuggestionSupport,
    PartitionOperation.SPLIT: PartitionSplitSuggestionSupport,
    PartitionOperation.MERGE: PartitionMergeSuggestionSupport,
    PartitionOperation.COALESCE: PartitionCoalesceSuggestionSupport,
    PartitionOperation.REMOVE_PARTITIONING: PartitionRemovePartitioningSuggestionSupport,
    PartitionOperation.MOVE: PartitionMoveSuggestionSupport,
    PartitionOperation.ANALYZE: PartitionAnalyzeSuggestionSupport,
    PartitionOperation.CHECK: PartitionCheckSuggestionSupport,
    PartitionOperation.OPTIMIZE: PartitionOptimizeSuggestionSupport,
    PartitionOperation.REBUILD: PartitionRebuildSuggestionSupport,
    PartitionOperation.REPAIR: PartitionRepairSuggestionSupport,
    PartitionOperation.RETENTION: PartitionRetentionSuggestionSupport,
    PartitionOperation.TABLE_DROP: PartitionTableDropSuggestionSupport,
    PartitionOperation.SUB_ADD: PartitionSubAddSuggestionSupport,
    PartitionOperation.SUB_DROP: PartitionSubDropSuggestionSupport,
    PartitionOperation.SUB_SPLIT: PartitionSubSplitSuggestionSupport,
    PartitionOperation.SUB_MERGE: PartitionSubMergeSuggestionSupport,
    PartitionOperation.SUB_MOVE: PartitionSubMoveSuggestionSupport,
    PartitionOperation.SUB_EXCHANGE: PartitionSubExchangeSuggestionSupport,
    PartitionOperation.SUB_COALESCE: PartitionSubCoalesceSuggestionSupport,
}

#: operation -> its one value class.
VALUES = {
    PartitionOperation.BUILD: PartitionBuildSuggestion,
    PartitionOperation.ADD: PartitionAddSuggestion,
    PartitionOperation.DROP: PartitionDropSuggestion,
    PartitionOperation.TRUNCATE: PartitionTruncateSuggestion,
    PartitionOperation.DETACH: PartitionDetachSuggestion,
    PartitionOperation.ATTACH: PartitionAttachSuggestion,
    PartitionOperation.EXCHANGE: PartitionExchangeSuggestion,
    PartitionOperation.SPLIT: PartitionSplitSuggestion,
    PartitionOperation.MERGE: PartitionMergeSuggestion,
    PartitionOperation.COALESCE: PartitionCoalesceSuggestion,
    PartitionOperation.REMOVE_PARTITIONING: PartitionRemovePartitioningSuggestion,
    PartitionOperation.MOVE: PartitionMoveSuggestion,
    PartitionOperation.ANALYZE: PartitionAnalyzeSuggestion,
    PartitionOperation.CHECK: PartitionCheckSuggestion,
    PartitionOperation.OPTIMIZE: PartitionOptimizeSuggestion,
    PartitionOperation.REBUILD: PartitionRebuildSuggestion,
    PartitionOperation.REPAIR: PartitionRepairSuggestion,
    PartitionOperation.RETENTION: PartitionRetentionSuggestion,
    PartitionOperation.TABLE_DROP: PartitionTableDropSuggestion,
    PartitionOperation.SUB_ADD: PartitionSubAddSuggestion,
    PartitionOperation.SUB_DROP: PartitionSubDropSuggestion,
    PartitionOperation.SUB_SPLIT: PartitionSubSplitSuggestion,
    PartitionOperation.SUB_MERGE: PartitionSubMergeSuggestion,
    PartitionOperation.SUB_MOVE: PartitionSubMoveSuggestion,
    PartitionOperation.SUB_EXCHANGE: PartitionSubExchangeSuggestion,
    PartitionOperation.SUB_COALESCE: PartitionSubCoalesceSuggestion,
}

#: The exact serialized fields of every partition value.
VALUE_FIELDS = (
    "status",
    "state",
    "operations",
    "alternatives",
    "property_reports",
)

_OPERATIONS = list(PartitionOperation)


def _request(dialect, operation):
    """The minimal request for ``operation``; table_drop names a real table."""
    request_class = REQUESTS[operation]
    if request_class is PartitionTableDropRequest:
        return request_class(PartitionStrategy.RANGE, table=Table(dialect, "partition_contract"))
    return request_class(PartitionStrategy.RANGE)


def test_c0_the_tables_cover_every_operation_once():
    assert set(REQUESTS) == set(PROTOCOLS) == set(VALUES) == set(PartitionOperation)
    assert len(set(REQUESTS.values())) == 26
    assert len(set(PROTOCOLS.values())) == 26
    assert len(set(VALUES.values())) == 26


@pytest.mark.parametrize("operation", _OPERATIONS, ids=lambda op: op.value)
def test_c0_each_operation_has_one_protocol_with_one_method(operation):
    protocol = PROTOCOLS[operation]
    methods = [name for name in vars(protocol) if not name.startswith("_")]
    assert methods == ["suggest_partition_" + operation.value]
    signature = inspect.signature(getattr(protocol, methods[0]))
    parameters = list(signature.parameters.values())
    assert [parameter.name for parameter in parameters] == ["self", "request"]
    assert parameters[1].annotation is REQUESTS[operation]
    assert signature.return_annotation is VALUES[operation]


@pytest.mark.parametrize("operation", _OPERATIONS, ids=lambda op: op.value)
def test_c1_a_value_is_frozen_with_the_canonical_fields(operation):
    value_class = VALUES[operation]
    assert dataclasses.is_dataclass(value_class)
    assert value_class.__dataclass_params__.frozen
    assert tuple(field.name for field in dataclasses.fields(value_class)) == VALUE_FIELDS
    answer = value_class(
        status=SuggestionAnswerStatus.SATISFIED,
        state=SuggestionValueState.ABSENT,
        alternatives=(PartitionOperation.EXCHANGE,),
    )
    assert isinstance(answer.alternatives, tuple)
    assert all(isinstance(item, PartitionOperation) for item in answer.alternatives)


@pytest.mark.parametrize("operation", _OPERATIONS, ids=lambda op: op.value)
def test_c2_the_value_invariants_are_enforced(operation):
    value_class = VALUES[operation]
    chain = (object(),)
    value_class(
        status=SuggestionAnswerStatus.SATISFIED,
        state=SuggestionValueState.VALUED,
        operations=chain,
    )
    value_class(status=SuggestionAnswerStatus.SATISFIED, state=SuggestionValueState.ABSORBED)
    value_class(status=SuggestionAnswerStatus.SATISFIED, state=SuggestionValueState.ABSENT)
    value_class(
        status=SuggestionAnswerStatus.REFUSED,
        state=SuggestionValueState.ABSENT,
        alternatives=(PartitionOperation.EXCHANGE,),
    )
    with pytest.raises(ValueError):
        value_class(status=SuggestionAnswerStatus.SATISFIED, state=SuggestionValueState.VALUED)
    with pytest.raises(ValueError):
        value_class(
            status=SuggestionAnswerStatus.SATISFIED,
            state=SuggestionValueState.ABSENT,
            operations=chain,
        )
    with pytest.raises(ValueError):
        value_class(
            status=SuggestionAnswerStatus.REFUSED,
            state=SuggestionValueState.VALUED,
            alternatives=(PartitionOperation.EXCHANGE,),
        )
    with pytest.raises(ValueError):
        value_class(status=SuggestionAnswerStatus.REFUSED, state=SuggestionValueState.ABSENT)


@pytest.mark.parametrize("operation", _OPERATIONS, ids=lambda op: op.value)
def test_c3_every_requested_property_is_reported(dialect, operation):
    request = _request(dialect, operation)
    resolution = resolve_partition_suggestion(dialect, request)
    if not resolution.implemented:
        return
    assert resolution.answer.reports_cover(request.requested)


@pytest.mark.parametrize("operation", _OPERATIONS, ids=lambda op: op.value)
def test_c4_protocol_presence_drives_the_resolution(dialect, operation):
    request = _request(dialect, operation)
    resolution = resolve_partition_suggestion(dialect, request)
    if isinstance(dialect, PROTOCOLS[operation]):
        assert resolution.implemented is True
        assert isinstance(resolution.answer, VALUES[operation])
    else:
        assert resolution.implemented is False
        assert resolution.answer is None


def test_c5_table_drop_is_answerable_for_every_backend(dialect):
    request = PartitionTableDropRequest(
        PartitionStrategy.RANGE, table=Table(dialect, "partition_contract")
    )
    resolution = resolve_partition_suggestion(dialect, request)
    assert resolution.implemented is True
    assert resolution.answer.state is SuggestionValueState.VALUED
    assert resolution.answer.operations


def test_c6_there_is_no_family_protocol_or_method(dialect):
    assert not hasattr(dialect, "suggest_partition_maintenance")
    assert "PartitionMaintenanceSuggestionSupport" not in vars(suggestion_protocols)
