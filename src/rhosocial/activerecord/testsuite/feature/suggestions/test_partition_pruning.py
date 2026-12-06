# src/rhosocial/activerecord/testsuite/feature/suggestions/test_partition_pruning.py
"""The partition-pruning advice: one request shape, every dialect.

The suggestion answers whether an operation will use the table's partitioning
(rule S15). The contract does not prescribe a verdict per engine -- an engine
whose pruning is decided at runtime by the values honestly answers ``unknown``
-- it asserts the implications every dialect must respect:

* the verdict is a closed-vocabulary member, and ``unknown`` is never
  reported as ``used``;
* a ``not-used`` verdict names what the caller can do (a fallback member) or
  says why in ``reason`` -- a warning that says nothing actionable is noise;
* ``unknown`` carries nothing to act on except ``engine_managed``;
* ``used`` carries nothing at all: there is no to-do where the layout already
  does the work;
* a request that constrains no partition key column is never ``used``: no
  engine prunes on a predicate that is not there;
* the answer is pure -- no I/O, no EXPLAIN, no statistics: the same request
  asked twice gives the same answer, and asking never raises.
"""

from __future__ import annotations

import pytest
from rhosocial.activerecord.backend.dialect.partition_capability import (
    PartitionCapability,
    resolve_partition_capability,
)
from rhosocial.activerecord.backend.suggestion.definitions import (
    ConstraintKind,
    PartitionPruningFallback,
    PartitionPruningRequest,
    PartitionStrategy,
    PruningVerdict,
)
from rhosocial.activerecord.backend.suggestion.protocols import (
    PartitionPruningSuggestionSupport,
)

pytestmark = [
    pytest.mark.feature,
    # The method takes a request and returns a verdict, so the marker can only
    # assert the protocol's presence; the shape checks below do the rest.
    pytest.mark.requires_protocol((PartitionPruningSuggestionSupport, None)),
]

KEY = ("created_day",)


def _request(
    dialect,
    *,
    constrained: tuple = (),
    kinds: dict | None = None,
    strategy: PartitionStrategy | None = PartitionStrategy.RANGE,
    required_filter: bool = False,
) -> PartitionPruningRequest:
    return PartitionPruningRequest(
        key_columns=KEY,
        strategy=strategy,
        subpartition=False,
        constrained=constrained,
        constraint_kinds=kinds or {},
        required_filter=required_filter,
    )


#: One request per real situation, as the caller layer builds them.
FACTLESS = dict()
EQUALITY = dict(constrained=KEY, kinds={KEY[0]: ConstraintKind.EQUALITY})
RANGE = dict(constrained=KEY, kinds={KEY[0]: ConstraintKind.RANGE})
UNREAD = dict(constrained=KEY, kinds={})


@pytest.mark.parametrize(
    ("facts", "request_id"),
    [(FACTLESS, "factless"), (EQUALITY, "equality"), (RANGE, "range"), (UNREAD, "unread-shape")],
)
def test_the_verdict_is_a_closed_vocabulary_member(dialect, facts, request_id):
    answer = dialect.suggest_partition_pruning(_request(dialect, **facts))
    assert isinstance(answer.verdict, PruningVerdict), request_id
    assert answer.verdict in set(PruningVerdict), request_id


@pytest.mark.parametrize("facts", [FACTLESS, EQUALITY, RANGE, UNREAD])
def test_the_answer_never_raises_and_stays_pure(dialect, facts):
    """No I/O and no state: the request is answered twice, identically."""
    first = dialect.suggest_partition_pruning(_request(dialect, **facts))
    second = dialect.suggest_partition_pruning(_request(dialect, **facts))
    assert first == second


@pytest.mark.parametrize("facts", [FACTLESS, EQUALITY, RANGE, UNREAD])
def test_a_not_used_verdict_names_an_action_or_a_reason(dialect, facts):
    answer = dialect.suggest_partition_pruning(_request(dialect, **facts))
    if answer.verdict is not PruningVerdict.NOT_USED:
        pytest.skip("this engine prunes, or cannot tell")
    assert answer.alternatives or answer.reason
    assert all(alternative in set(PartitionPruningFallback) for alternative in answer.alternatives)


@pytest.mark.parametrize("facts", [FACTLESS, EQUALITY, RANGE, UNREAD])
def test_unknown_carries_only_engine_managed(dialect, facts):
    answer = dialect.suggest_partition_pruning(_request(dialect, **facts))
    if answer.verdict is not PruningVerdict.UNKNOWN:
        pytest.skip("this engine can tell")
    assert set(answer.alternatives) <= {PartitionPruningFallback.ENGINE_MANAGED}


@pytest.mark.parametrize("facts", [FACTLESS, EQUALITY, RANGE, UNREAD])
def test_used_carries_no_alternatives(dialect, facts):
    answer = dialect.suggest_partition_pruning(_request(dialect, **facts))
    if answer.verdict is not PruningVerdict.USED:
        pytest.skip("the layout is not used here")
    assert answer.alternatives == ()


def test_a_factless_request_is_never_used(dialect):
    """A predicate that is not there prunes nowhere: never report used."""
    answer = dialect.suggest_partition_pruning(_request(dialect, **FACTLESS))
    assert answer.verdict is not PruningVerdict.USED


def test_an_automatic_mode_answers_unknown_with_engine_managed(dialect):
    """An engine-managed layout has no key to address: unknown, and nothing to do."""
    if resolve_partition_capability(dialect) is not PartitionCapability.AUTOMATIC:
        pytest.skip("this dialect renders addressable partition DDL")
    answer = dialect.suggest_partition_pruning(_request(dialect, **FACTLESS))
    assert answer.verdict is PruningVerdict.UNKNOWN
    assert PartitionPruningFallback.ENGINE_MANAGED in answer.alternatives


def test_a_declared_engine_filter_gate_is_reported_not_refused(dialect):
    """The required-filter gate is a fact the advice reports, never a refusal."""
    answer = dialect.suggest_partition_pruning(_request(dialect, required_filter=True, **FACTLESS))
    if answer.verdict is PruningVerdict.USED:
        pytest.skip("nothing to gate: the request already prunes")
    assert answer.reason or answer.alternatives
