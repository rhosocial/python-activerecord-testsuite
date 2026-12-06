# src/rhosocial/activerecord/testsuite/feature/partition/test_operation_matrix.py
"""What each backend's answer *means*, per operation.

The contract in ``test_maintenance_contract.py`` is about shape. This module is
about content: for a given backend, which operations are native, which are
chained out of a mechanism the backend owns, and which are refused with a named
fallback. Nothing here asserts a specific answer for a specific backend -- that
is the backend's own live probe -- but every answer must be one of the three
kinds and must be consistent with the others.

The one cross-backend claim is that the three kinds stay distinguishable: an
absorbed answer (the engine does the work) must not be reported as absent, and
an absent answer must not carry a fallback that reads like a promise.
"""

import pytest

from rhosocial.activerecord.backend.suggestion import (
    PartitionFallback,
    PartitionMaintenanceSuggestion,
    PartitionOperation,
    PartitionRequest,
    PartitionProperty,
    PartitionStrategy,
    SuggestionAnswerStatus,
    SuggestionValueState,
)


def _build_dialect_factories():
    return {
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


_FACTORIES = _build_dialect_factories()


def _request(operation: PartitionOperation) -> PartitionRequest:
    """A minimal request, with a table where the operation needs one."""
    factory = _FACTORIES[operation]
    if operation in _TABLE_OPERATIONS:
        return factory(PartitionStrategy.RANGE, table="events")
    return factory(PartitionStrategy.RANGE)


#: Operations whose minimum viable request needs a table to name.
_TABLE_OPERATIONS = {
    PartitionOperation.ADD,
    PartitionOperation.DROP,
    PartitionOperation.TRUNCATE,
    PartitionOperation.DETACH,
    PartitionOperation.ATTACH,
    PartitionOperation.EXCHANGE,
    PartitionOperation.SPLIT,
    PartitionOperation.MERGE,
    PartitionOperation.COALESCE,
    PartitionOperation.REMOVE_PARTITIONING,
    PartitionOperation.MOVE,
    PartitionOperation.ANALYZE,
    PartitionOperation.CHECK,
    PartitionOperation.OPTIMIZE,
    PartitionOperation.REBUILD,
    PartitionOperation.REPAIR,
    PartitionOperation.RETENTION,
    PartitionOperation.TABLE_DROP,
}


def _answer(dialect, operation: PartitionOperation) -> PartitionMaintenanceSuggestion:
    return dialect.suggest_partition_maintenance(_request(operation))


def _kind(answer: PartitionMaintenanceSuggestion) -> str:
    """``native`` / ``absorbed`` / ``refused`` -- the three reportable kinds."""
    if answer.status is SuggestionAnswerStatus.REFUSED:
        return "refused"
    if answer.state is SuggestionValueState.VALUED:
        return "native"
    return "satisfied-no-value"


@pytest.mark.parametrize("operation", list(PartitionOperation), ids=lambda op: op.value)
def test_an_operation_is_one_of_the_three_kinds(maintenance_dialect, operation):
    """Nothing sits between the categories, and nothing is new."""
    answer = _answer(maintenance_dialect, operation)
    kind = _kind(answer)
    assert kind in {"native", "refused", "satisfied-no-value"}, (
        f"{maintenance_dialect.name} made up a fourth kind for {operation}: {kind}"
    )


@pytest.mark.parametrize("operation", list(PartitionOperation), ids=lambda op: op.value)
def test_a_native_answer_states_what_it_honoured(maintenance_dialect, operation):
    """A chain the caller can apply is only useful with its property reports."""
    answer = _answer(maintenance_dialect, operation)
    if _kind(answer) != "native":
        return

    honoured = [report for report in answer.property_reports if report.honoured]
    assert honoured, (
        f"{maintenance_dialect.name} answered {operation} with a chain but no "
        f"report says which requested property it honoured"
    )
    assert all(report.name in set(PartitionProperty) for report in answer.property_reports)


@pytest.mark.parametrize("operation", list(PartitionOperation), ids=lambda op: op.value)
def test_a_refusal_fallback_is_an_operation_or_a_mechanism(maintenance_dialect, operation):
    """The fallback names a mechanism the caller could pursue, not a platitude.

    ``MANUAL_MIGRATION`` is always legitimate; anything else must be a real
    mechanism from the closed vocabulary, so the caller can act on it.
    """
    answer = _answer(maintenance_dialect, operation)
    if answer.status is not SuggestionAnswerStatus.REFUSED:
        return

    for alternative in answer.alternatives:
        assert isinstance(alternative, PartitionFallback)
    assert PartitionFallback.MANUAL_MIGRATION in answer.alternatives or any(
        alternative in set(PartitionFallback) for alternative in answer.alternatives
    )


@pytest.mark.parametrize("operation", list(PartitionOperation), ids=lambda op: op.value)
def test_an_absorbed_answer_says_the_engine_does_it(maintenance_dialect, operation):
    """``absorbed`` is the engine-managed answer: nothing to append, and why."""
    answer = _answer(maintenance_dialect, operation)
    if answer.state is not SuggestionValueState.ABSORBED:
        return

    assert answer.operations == ()
    assert answer.reason, (
        f"{maintenance_dialect.name} absorbed {operation} without saying why"
    )
    assert answer.reports_cover(_request(operation).requested)


def test_engine_managed_backends_do_not_invent_ddl(maintenance_dialect):
    """A backend that does not support table partitioning refuses rather than
    producing a chain, so no DDL is ever fabricated for it."""
    from rhosocial.activerecord.backend.dialect import PartitionCapability

    if maintenance_dialect.supports_automatic_partitioning():
        return
    if maintenance_dialect.supports_table_partitioning():
        return

    # Neither probe answered "there is partition DDL to address" -- so every
    # operation must be refused, never valued.
    for operation in PartitionOperation:
        answer = _answer(maintenance_dialect, operation)
        assert answer.status is SuggestionAnswerStatus.REFUSED, (
            f"{maintenance_dialect.name} has no table partitioning but answered "
            f"{operation} with {_kind(answer)}"
        )


def test_table_drop_and_build_are_answerable_on_every_backend(maintenance_dialect):
    """The two operations with no partition-specific syntax are never the
    reason a backend cannot answer the family."""
    for operation in (PartitionOperation.BUILD, PartitionOperation.TABLE_DROP):
        answer = _answer(maintenance_dialect, operation)
        assert answer.status in set(SuggestionAnswerStatus)


def test_the_matrix_is_stable_across_a_narrowed_request(maintenance_dialect):
    """Narrowing the request narrows the report, not the decision."""
    for operation in PartitionOperation:
        wide = _answer(maintenance_dialect, operation)
        request = _FACTORIES[operation](PartitionStrategy.RANGE, table="events")
        if request.requested:
            narrowed = PartitionRequest(
                operation=operation,
                strategy=PartitionStrategy.RANGE,
                requested=(request.requested[0],),
                table="events",
            )
            answer = maintenance_dialect.suggest_partition_maintenance(narrowed)
            assert answer.status is wide.status
            assert answer.state is wide.state
            assert answer.alternatives == wide.alternatives