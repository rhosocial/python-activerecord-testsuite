# src/rhosocial/activerecord/testsuite/feature/basic/dml/test_dml_returning_suggestion_contract.py
"""The insert-return suggestion: one request shape, every dialect.

The suggestion is the shared middle layer for "how does an INSERT hand the new
record back". The contract does not prescribe one mechanism per engine; it
asserts the implications every dialect must respect:

* a view is not assumed writable;
* ``last_insert_id`` is only offered for a single integer database-generated key;
* ``follow_up`` is only offered when the caller has a key to read back by;
* an immediate returning mechanism is only offered when the dialect can spell it;
* ``none`` carries no result shape;
* bulk ``first_of_batch`` is only a scalar-integer answer.
"""

from __future__ import annotations

import pytest
from rhosocial.activerecord.backend.suggestion.definitions import (
    DMLOperation,
    DMLReturningRequest,
    DMLReturningSuggestion,
    FollowUpKeySource,
    FollowUpTiming,
    ObjectKind,
    PrimaryKeyShape,
    ReturningColumns,
    ReturningConsistency,
    ReturningMechanism,
    ReturningResult,
    ReturningScope,
    ReturningValueType,
)
from rhosocial.activerecord.backend.suggestion.protocols import (
    DMLReturningSuggestionSupport,
)

pytestmark = [
    pytest.mark.feature,
    # The method takes a request and returns a plan, so the marker can only
    # assert the protocol's presence; the shape checks below do the rest.
    pytest.mark.requires_protocol((DMLReturningSuggestionSupport, None)),
]

INTEGER_PK = PrimaryKeyShape(columns=("id",), integer=True, database_generated=True)
STRING_PK = PrimaryKeyShape(columns=("code",), integer=False, database_generated=False)
COMPOSITE_PK = PrimaryKeyShape(columns=("tenant", "code"), integer=False, database_generated=False)


def _request(
    *,
    object_kind: ObjectKind = ObjectKind.TABLE,
    primary_key: PrimaryKeyShape | None = INTEGER_PK,
    natural_key: bool = False,
    caller_key: bool = False,
    bulk: bool = False,
    operation: DMLOperation = DMLOperation.INSERT,
) -> DMLReturningRequest:
    return DMLReturningRequest(
        object_kind=object_kind,
        primary_key=primary_key,
        natural_key=natural_key,
        caller_key=caller_key,
        bulk=bulk,
        operation=operation,
    )


def test_the_suggestion_protocol_is_implemented(dml_dialect):
    assert isinstance(dml_dialect, DMLReturningSuggestionSupport)


def test_the_answer_is_the_shared_value(dml_dialect):
    plan = dml_dialect.suggest_dml_returning(_request())
    assert isinstance(plan, DMLReturningSuggestion)


def test_a_view_is_not_writable(dml_dialect):
    plan = dml_dialect.suggest_dml_returning(_request(object_kind=ObjectKind.VIEW))

    assert plan.writable is False
    assert plan.mechanism is ReturningMechanism.NONE
    assert plan.result is ReturningResult.NONE
    assert plan.columns is ReturningColumns.NONE
    assert plan.value_type is ReturningValueType.NONE
    assert plan.scope is ReturningScope.NONE
    assert plan.consistency is ReturningConsistency.NONE


def test_a_table_is_writable_even_when_it_cannot_read_back(dml_dialect):
    plan = dml_dialect.suggest_dml_returning(_request())

    assert plan.writable is True


@pytest.mark.parametrize(
    "primary_key",
    [STRING_PK, COMPOSITE_PK, None],
    ids=["string", "composite", "keyless"],
)
def test_last_insert_id_requires_one_integer_generated_key(dml_dialect, primary_key):
    plan = dml_dialect.suggest_dml_returning(_request(primary_key=primary_key))

    assert plan.mechanism is not ReturningMechanism.LAST_INSERT_ID


def test_last_insert_id_is_a_scalar_integer_answer(dml_dialect):
    plan = dml_dialect.suggest_dml_returning(_request())
    if plan.mechanism is not ReturningMechanism.LAST_INSERT_ID:
        pytest.skip("this dialect reads the new key another way")

    assert plan.result is ReturningResult.SCALAR
    assert plan.columns is ReturningColumns.PRIMARY_KEY_ONLY
    assert plan.value_type is ReturningValueType.INTEGER
    assert plan.scope is ReturningScope.SINGLE


@pytest.mark.parametrize(
    "primary_key",
    [STRING_PK, COMPOSITE_PK, None],
    ids=["string", "composite", "keyless"],
)
def test_follow_up_requires_a_key_to_read_back_by(dml_dialect, primary_key):
    plan = dml_dialect.suggest_dml_returning(_request(primary_key=primary_key))

    assert plan.mechanism is not ReturningMechanism.FOLLOW_UP


def test_follow_up_is_only_with_a_caller_or_natural_key(dml_dialect):
    plan = dml_dialect.suggest_dml_returning(_request(primary_key=STRING_PK, natural_key=True))
    if plan.mechanism is ReturningMechanism.FOLLOW_UP:
        assert plan.result is ReturningResult.ROW
        assert plan.scope is ReturningScope.SINGLE


_RETURNING_PROBE_BY_OPERATION = {
    DMLOperation.INSERT: "supports_returning_insert",
    DMLOperation.UPDATE: "supports_returning_update",
    DMLOperation.DELETE: "supports_returning_delete",
}


@pytest.mark.parametrize("operation", list(DMLOperation), ids=[o.value for o in DMLOperation])
def test_immediate_returning_requires_the_operation_capability(dml_dialect, operation):
    plan = dml_dialect.suggest_dml_returning(_request(operation=operation))
    if plan.mechanism in (
        ReturningMechanism.RETURNING,
        ReturningMechanism.OUTPUT,
        ReturningMechanism.RETURNING_INTO,
    ):
        assert getattr(dml_dialect, _RETURNING_PROBE_BY_OPERATION[operation])()


def test_none_carries_no_result_shape(dml_dialect):
    plan = dml_dialect.suggest_dml_returning(_request(primary_key=None))
    if plan.mechanism is not ReturningMechanism.NONE:
        pytest.skip("this dialect has a return mechanism for the keyless request")

    assert plan.result is ReturningResult.NONE
    assert plan.columns is ReturningColumns.NONE
    assert plan.value_type is ReturningValueType.NONE
    assert plan.scope is ReturningScope.NONE
    assert plan.consistency is ReturningConsistency.NONE


def test_first_of_batch_is_only_a_scalar_integer_answer(dml_dialect):
    plan = dml_dialect.suggest_dml_returning(_request(bulk=True))
    if plan.scope is not ReturningScope.FIRST_OF_BATCH:
        pytest.skip("this dialect does not answer a bulk insert with a first row")

    assert plan.result is ReturningResult.SCALAR
    assert plan.value_type is ReturningValueType.INTEGER


def test_per_row_is_only_a_row_answer(dml_dialect):
    plan = dml_dialect.suggest_dml_returning(_request(bulk=True))
    if plan.scope is not ReturningScope.PER_ROW:
        pytest.skip("this dialect does not answer a bulk insert per row")

    assert plan.result is ReturningResult.ROW


def test_every_field_is_a_member_of_its_enum(dml_dialect):
    plan = dml_dialect.suggest_dml_returning(_request())

    assert type(plan.mechanism) is ReturningMechanism
    assert type(plan.result) is ReturningResult
    assert type(plan.columns) is ReturningColumns
    assert type(plan.value_type) is ReturningValueType
    assert type(plan.scope) is ReturningScope
    assert type(plan.consistency) is ReturningConsistency
    if plan.follow_up is not None:
        assert type(plan.follow_up.timing) is FollowUpTiming
        assert type(plan.follow_up.key_source) is FollowUpKeySource
        assert type(plan.follow_up.columns) is ReturningColumns
        assert type(plan.follow_up.scope) is ReturningScope
        assert type(plan.follow_up.consistency) is ReturningConsistency


@pytest.mark.parametrize(
    "operation",
    [DMLOperation.INSERT, DMLOperation.UPDATE, DMLOperation.DELETE],
    ids=["insert", "update", "delete"],
)
def test_follow_up_carries_the_recipe_that_makes_it_executable(dml_dialect, operation):
    plan = dml_dialect.suggest_dml_returning(_request(primary_key=None, operation=operation))
    if plan.mechanism is not ReturningMechanism.FOLLOW_UP:
        pytest.skip("this dialect reads the row another way")

    assert plan.follow_up is not None
    assert plan.follow_up.consistency is plan.consistency
    assert plan.follow_up.scope is ReturningScope.SINGLE
    if operation is DMLOperation.DELETE:
        assert plan.follow_up.timing is FollowUpTiming.BEFORE_WRITE
    else:
        assert plan.follow_up.timing is FollowUpTiming.AFTER_WRITE


def test_a_non_follow_up_answer_carries_no_recipe(dml_dialect):
    plan = dml_dialect.suggest_dml_returning(_request())
    if plan.mechanism is ReturningMechanism.FOLLOW_UP:
        pytest.skip("this dialect answers the default insert with a follow-up")

    assert plan.follow_up is None


def test_a_follow_up_insert_uses_a_key_the_caller_can_name(dml_dialect):
    plan = dml_dialect.suggest_dml_returning(
        _request(primary_key=None, natural_key=True, caller_key=True)
    )
    if plan.mechanism is not ReturningMechanism.FOLLOW_UP:
        pytest.skip("this dialect reads the new row another way")

    assert plan.follow_up is not None
    assert plan.follow_up.key_source in (
        FollowUpKeySource.PRIMARY_KEY,
        FollowUpKeySource.NATURAL_KEY,
    )
    assert plan.follow_up.timing is FollowUpTiming.AFTER_WRITE


@pytest.mark.parametrize(
    "operation",
    [DMLOperation.UPDATE, DMLOperation.DELETE],
    ids=["update", "delete"],
)
def test_update_and_delete_may_reuse_the_write_predicate(dml_dialect, operation):
    plan = dml_dialect.suggest_dml_returning(_request(primary_key=None, operation=operation))
    if plan.mechanism is not ReturningMechanism.FOLLOW_UP:
        pytest.skip("this dialect reads the row another way")

    assert plan.follow_up is not None
    assert plan.follow_up.key_source in (
        FollowUpKeySource.PRIMARY_KEY,
        FollowUpKeySource.WRITE_PREDICATE,
    )
