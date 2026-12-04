# src/rhosocial/activerecord/testsuite/feature/basic/dml/test_dml_decision_paths.py
"""Framework-level DML decisions, executed identically on every backend.

Two decisions live here:

* **batch keys** (D4/D5): one reported value is extended to the rest of the
  batch only under the layout the dialect declared, and only with the declared
  step. A ``NONE`` layout never invents a key. This part needs no database.
* **follow-up transaction** (D2/D3): a ``FOLLOW_UP`` read shares the write's
  transaction, and an already-open transaction is reused rather than nested.
  This part runs against the directory's tables.

The dialect is reachable from every database-backed test through the
``database`` fixture, so the protocol marker can be answered for each of them.
"""

from contextlib import contextmanager
from decimal import Decimal

import pytest
from rhosocial.activerecord.backend.suggestion import (
    BatchKeyLayout,
    DMLReturningSuggestion,
    FollowUpKeySource,
    FollowUpLock,
    FollowUpReadPlan,
    FollowUpTiming,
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
from rhosocial.activerecord.base.bulk_operations import _first_generated_key

pytestmark = [
    pytest.mark.feature,
    # Every follow-up-capable dialect answers the DML-returning suggestion.
    pytest.mark.requires_protocol((DMLReturningSuggestionSupport, None)),
]


class _Record:
    """A stand-in for a row whose generated key has not been filled yet."""

    def __init__(self, value=None):
        self.id = value


def _batch_plan(layout, scope=ReturningScope.FIRST_OF_BATCH, step=1):
    return DMLReturningSuggestion(
        writable=True,
        mechanism=ReturningMechanism.LAST_INSERT_ID,
        result=ReturningResult.SCALAR,
        columns=ReturningColumns.PRIMARY_KEY_ONLY,
        value_type=ReturningValueType.INTEGER,
        scope=scope,
        consistency=ReturningConsistency.NONE,
        batch_keys=layout,
        batch_key_step=step,
    )


def _follow_up_plan(
    timing: FollowUpTiming = FollowUpTiming.AFTER_WRITE,
    lock: FollowUpLock = FollowUpLock.NONE,
) -> DMLReturningSuggestion:
    """The recipe a dialect answers when the row is read back separately."""
    return DMLReturningSuggestion(
        writable=True,
        mechanism=ReturningMechanism.FOLLOW_UP,
        result=ReturningResult.ROW,
        columns=ReturningColumns.ANY,
        value_type=ReturningValueType.ANY,
        scope=ReturningScope.SINGLE,
        consistency=ReturningConsistency.SAME_TRANSACTION,
        follow_up=FollowUpReadPlan(
            timing=timing,
            key_source=FollowUpKeySource.PRIMARY_KEY,
            columns=ReturningColumns.ANY,
            scope=ReturningScope.SINGLE,
            consistency=ReturningConsistency.SAME_TRANSACTION,
            lock=lock,
        ),
    )


class TestBatchKeyDerivation:
    """D4/D5: a batch's single reported key is only usable as declared."""

    def test_from_first_reads_the_reported_value_as_the_first_key(self):
        plan = _batch_plan(BatchKeyLayout.FROM_FIRST)
        assert _first_generated_key(plan, 10, 3, [_Record(), _Record(), _Record()], "id") == 10

    def test_from_last_subtracts_the_rest_of_the_batch(self):
        plan = _batch_plan(BatchKeyLayout.FROM_LAST)
        assert _first_generated_key(plan, 12, 3, [_Record(), _Record(), _Record()], "id") == 10

    def test_a_step_greater_than_one_is_honoured(self):
        plan = _batch_plan(BatchKeyLayout.FROM_FIRST, step=2)
        assert _first_generated_key(plan, 10, 3, [_Record(), _Record(), _Record()], "id") == 10
        assert plan.batch_key_step == 2

        plan = _batch_plan(BatchKeyLayout.FROM_LAST, step=2)
        assert _first_generated_key(plan, 14, 3, [_Record(), _Record(), _Record()], "id") == 10

    def test_none_never_invents_a_key(self):
        plan = _batch_plan(BatchKeyLayout.NONE)
        assert _first_generated_key(plan, 10, 3, [_Record(), _Record(), _Record()], "id") is None

    def test_a_caller_supplied_key_breaks_the_consecutive_assumption(self):
        plan = _batch_plan(BatchKeyLayout.FROM_FIRST)
        records = [_Record(5), _Record(), _Record()]
        assert _first_generated_key(plan, 10, 3, records, "id") is None

    def test_a_missing_reported_value_is_not_a_key(self):
        plan = _batch_plan(BatchKeyLayout.FROM_FIRST)
        assert _first_generated_key(plan, None, 3, [_Record()] * 3, "id") is None

    def test_batch_keys_are_only_legal_on_a_first_of_batch_scope(self):
        with pytest.raises(ValueError, match="FIRST_OF_BATCH"):
            _batch_plan(BatchKeyLayout.FROM_FIRST, scope=ReturningScope.SINGLE)


class TestFollowUpTransaction:
    """D2/D3: the read-back shares the write's transaction."""

    def test_a_follow_up_save_opens_one_transaction(self, order_item_class, database, monkeypatch):
        model = order_item_class
        backend = model.backend()
        monkeypatch.setattr(
            type(backend.dialect), "suggest_dml_returning", lambda self, request: _follow_up_plan()
        )

        calls = {"enter": 0, "exit": 0}
        original = backend.transaction

        @contextmanager
        def counting_transaction():
            calls["enter"] += 1
            try:
                with original():
                    yield
            finally:
                calls["exit"] += 1

        monkeypatch.setattr(backend, "transaction", counting_transaction)

        item = model(order_id=11, product_id=21, quantity=2, unit_price=Decimal("3.50"))
        item.save()

        assert calls == {"enter": 1, "exit": 1}
        assert item.quantity == 2
        assert item.unit_price == Decimal("3.50")

    def test_a_follow_up_save_reuses_an_active_transaction(
        self, order_item_class, database, monkeypatch
    ):
        model = order_item_class
        backend = model.backend()
        monkeypatch.setattr(
            type(backend.dialect), "suggest_dml_returning", lambda self, request: _follow_up_plan()
        )

        calls = {"enter": 0}

        def counting_transaction():
            calls["enter"] += 1
            return original()

        original = backend.transaction
        monkeypatch.setattr(backend, "transaction", counting_transaction)

        item = model(order_id=12, product_id=22, quantity=1, unit_price=Decimal("1.00"))
        with original():
            item.save()

        assert calls["enter"] == 0
        assert item.quantity == 1
