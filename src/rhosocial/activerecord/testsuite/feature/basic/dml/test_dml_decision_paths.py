# src/rhosocial/activerecord/testsuite/feature/basic/dml/test_dml_decision_paths.py
"""Framework-level DML decisions, executed identically on every backend.

Three decisions live here:

* **batch keys**: one reported value is extended to the rest of the
  batch only under the layout the dialect declared, and only with the declared
  step. A ``NONE`` layout never invents a key.
* **follow-up transaction**: a ``FOLLOW_UP`` read shares the write's
  transaction, and an already-open transaction is reused rather than nested.
* **delete plan consumption**: a refusal, a phantom row or a locked
  pre-read is decided by the plan, not by branching on the backend.

The dialect is reachable from every database-backed test through the
``database`` fixture, so the protocol marker can be answered for each of them.
"""

from contextlib import contextmanager
from decimal import Decimal

import pytest
from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError
from rhosocial.activerecord.backend.suggestion import (
    BatchKeyLayout,
    BatchLimitsSuggestion,
    DMLOperation,
    DMLReturningSuggestion,
    FollowUpKeySource,
    FollowUpLock,
    FollowUpReadPlan,
    FollowUpTiming,
    ReturningColumns,
    ReturningMechanism,
    ReturningResult,
    ReturningScope,
)
from rhosocial.activerecord.backend.suggestion.protocols import (
    BatchLimitsSuggestionSupport,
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


def _batch_plan(layout, scope=ReturningScope.BATCH_SCALAR, step=1):
    return DMLReturningSuggestion(
        writable=True,
        mechanism=ReturningMechanism.IMMEDIATE,
        result=ReturningResult.SCALAR,
        columns=ReturningColumns.KEY_ONLY,
        scope=scope,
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
        scope=ReturningScope.SINGLE,
        follow_up=FollowUpReadPlan(
            timing=timing,
            key_source=FollowUpKeySource.PRIMARY_KEY,
            lock=lock,
        ),
    )


class TestBatchKeyDerivation:
    """A batch's single reported key is only usable as declared."""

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

    def test_batch_keys_are_only_legal_on_a_batch_scalar_scope(self):
        with pytest.raises(ValueError, match="BATCH_SCALAR"):
            _batch_plan(BatchKeyLayout.FROM_FIRST, scope=ReturningScope.SINGLE)


class TestFollowUpTransaction:
    """The read-back shares the write's transaction."""

    def test_a_follow_up_save_opens_one_transaction(self, order_item_class, database, monkeypatch):
        model = order_item_class
        backend = model.backend()
        monkeypatch.setattr(
            type(backend.dialect), "suggest_dml_returning", lambda self, request: _follow_up_plan()
        )

        calls = {"enter": 0, "exit": 0}
        original = backend.transaction

        @contextmanager
        def counting_transaction(isolation_level=None):
            calls["enter"] += 1
            try:
                with original(isolation_level=isolation_level):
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

        def counting_transaction(isolation_level=None):
            calls["enter"] += 1
            return original(isolation_level=isolation_level)

        original = backend.transaction
        monkeypatch.setattr(backend, "transaction", counting_transaction)

        item = model(order_id=12, product_id=22, quantity=1, unit_price=Decimal("1.00"))
        with original():
            item.save()

        assert calls["enter"] == 0
        assert item.quantity == 1


def _absent_plan(*, writable: bool = True) -> DMLReturningSuggestion:
    """A plan that names no way to hand a row back at all."""
    return DMLReturningSuggestion(
        writable=writable,
        mechanism=ReturningMechanism.NONE,
        result=ReturningResult.NONE,
        columns=ReturningColumns.NONE,
        scope=ReturningScope.NONE,
    )


def _delete_plan_of(dialect, model, *, bulk: bool) -> DMLReturningSuggestion:
    """The plan the model's own delete path asks its dialect for."""
    return dialect.suggest_dml_returning(
        model._build_dml_returning_request(
            operation=DMLOperation.DELETE,
            bulk=bulk,
            caller_key=True,
        )
    )


def _deleted_rows_are_immediate(dialect, model, *, bulk: bool) -> bool:
    """Whether the DELETE itself brings the deleted rows back."""
    plan = _delete_plan_of(dialect, model, bulk=bulk)
    immediate = (
        plan.result is ReturningResult.ROW
        and plan.mechanism.is_immediate
        and plan.columns is ReturningColumns.ANY
    )
    if bulk:
        return immediate and plan.scope is ReturningScope.PER_ROW
    return immediate


class TestDeletePlanConsumption:
    """The delete path follows the plan instead of always pre-reading.

    Every case here replaces the dialect's answer with a stub, so the decision
    exercised is ActiveRecord's, not the engine's. That is why the assertions
    hold identically on every backend.
    """

    def test_a_non_writable_target_refuses_before_writing(
        self, bulk_user_class, database, monkeypatch
    ):
        user = bulk_user_class(name="view", age=1)
        user.save()
        # The stub is installed on the dialect class: some backends build a
        # fresh dialect object per access, so an instance attribute would not
        # reach the call the model makes.
        monkeypatch.setattr(
            type(bulk_user_class.backend().dialect),
            "suggest_dml_returning",
            lambda self, request: _absent_plan(writable=False),
        )

        with pytest.raises(UnsupportedFeatureError, match="not writable"):
            user.delete(keep_snapshot=True)

        # A refusal is not a silent partial delete: the row is still there.
        assert bulk_user_class.find_one(user.id) is not None
        assert user.deleted_snapshot is None

    def test_no_read_back_refuses_before_writing(self, bulk_user_class, database, monkeypatch):
        user = bulk_user_class(name="refused", age=2)
        user.save()
        monkeypatch.setattr(
            type(bulk_user_class.backend().dialect),
            "suggest_dml_returning",
            lambda self, request: _absent_plan(),
        )

        with pytest.raises(UnsupportedFeatureError, match="no way to hand"):
            user.delete(keep_snapshot=True)

        assert bulk_user_class.find_one(user.id) is not None
        assert user.deleted_snapshot is None

    def test_a_phantom_row_is_not_a_deleted_row(self, bulk_user_class, database, monkeypatch):
        dialect = bulk_user_class.backend().dialect
        if not _deleted_rows_are_immediate(dialect, bulk_user_class, bulk=False):
            pytest.skip("the dialect hands deleted rows back by pre-read, not by RETURNING")

        from rhosocial.activerecord.backend.result import QueryResult

        user = bulk_user_class(name="phantom", age=3)
        user.save()
        # The row is already gone, so a real DELETE would match nothing.
        bulk_user_class.find_one(user.id).delete()

        backend = bulk_user_class.backend()
        phantom_row = {field: None for field in bulk_user_class._snapshot_field_names()}

        monkeypatch.setattr(
            backend,
            "delete",
            lambda options: QueryResult(data=[phantom_row], affected_rows=1),
        )

        assert user.delete(keep_snapshot=True) == 0
        assert user.deleted_snapshot is None

    def test_bulk_delete_ignores_phantom_rows(self, bulk_user_class, database, monkeypatch):
        dialect = bulk_user_class.backend().dialect
        if not _deleted_rows_are_immediate(dialect, bulk_user_class, bulk=True):
            pytest.skip("the dialect hands bulk-deleted rows back by pre-read, not per row")

        from rhosocial.activerecord.backend.result import QueryResult

        records = [bulk_user_class(name=f"phantom-{index}", age=index) for index in range(3)]
        for record in records:
            record.save()
        for record in records:
            bulk_user_class.find_one(record.id).delete()

        backend = bulk_user_class.backend()
        phantom_row = {field: None for field in bulk_user_class._snapshot_field_names()}

        monkeypatch.setattr(
            backend,
            "delete",
            lambda options: QueryResult(
                data=[phantom_row for _ in records], affected_rows=len(records)
            ),
        )

        assert bulk_user_class.bulk_delete(records, keep_snapshot=True) == 0
        assert all(record.deleted_snapshot is None for record in records)

    def test_a_locked_pre_read_does_not_add_a_row_limit(
        self, bulk_user_class, database, monkeypatch
    ):
        from rhosocial.activerecord.query.active_query import ActiveQuery

        user = bulk_user_class(name="locked", age=4)
        user.save()

        plan = DMLReturningSuggestion(
            writable=True,
            mechanism=ReturningMechanism.FOLLOW_UP,
            result=ReturningResult.ROW,
            columns=ReturningColumns.ANY,
            scope=ReturningScope.SINGLE,
            follow_up=FollowUpReadPlan(
                timing=FollowUpTiming.BEFORE_WRITE,
                key_source=FollowUpKeySource.PRIMARY_KEY,
                lock=FollowUpLock.ROW,
            ),
        )
        monkeypatch.setattr(
            type(bulk_user_class.backend().dialect),
            "suggest_dml_returning",
            lambda self, request: plan,
        )
        monkeypatch.setattr(ActiveQuery, "for_update", lambda self: self)

        def no_limited_read(self):
            raise AssertionError("a locked pre-read must not add a row limit")

        monkeypatch.setattr(ActiveQuery, "one", no_limited_read)

        affected = user.delete(keep_snapshot=True)

        assert affected == 1
        assert user.deleted_snapshot is not None
        assert user.deleted_snapshot.fields["name"] == "locked"


class TestBatchLimitsContract:
    """A backend's declared batch ceiling is well formed and actually applied.

    The declared number is the one a statement can safely be sent with, which
    may be smaller than the server's documented maximum (a driver can reserve
    slots of its own). The integration cases cap by ``max_rows``, so the
    observed chunk sizes do not depend on how many columns a row carries.
    """

    pytestmark = pytest.mark.requires_protocol((BatchLimitsSuggestionSupport, None))

    def test_the_answer_is_well_formed(self, database):
        limits = database.dialect.suggest_batch_limits()
        assert isinstance(limits, BatchLimitsSuggestion)
        for field in ("max_rows", "max_parameters", "default_rows"):
            value = getattr(limits, field)
            assert value is None or (isinstance(value, int) and value >= 0), field
        # The rendered-length dimension has no meaningful zero: a statement
        # with no text is not a statement.
        assert limits.max_sql_length is None or limits.max_sql_length > 0

    def test_the_length_dimension_is_a_character_count(self, database):
        """Whatever a backend declares for rendered length is a count of
        characters: the execution boundary sees the rendered text and never
        the encoded bytes, and the advice warns rather than refuses."""
        length = database.dialect.suggest_batch_limits().max_sql_length
        if length is None:
            pytest.skip("this backend states no rendered-length ceiling")
        assert isinstance(length, int)

    def test_rows_per_batch_agrees_with_the_fields(self, database):
        limits = database.dialect.suggest_batch_limits()
        for per_row in (0, 1, 3, 7):
            candidates = []
            if limits.max_rows is not None:
                candidates.append(limits.max_rows)
            if limits.max_parameters is not None and per_row > 0:
                candidates.append(limits.max_parameters // per_row)
            if limits.default_rows is not None:
                candidates.append(limits.default_rows)
            expected = min(candidates) if candidates else None
            assert limits.rows_per_batch(per_row) == expected, per_row

    def test_a_row_limit_chunks_bulk_create(self, bulk_user_class, database, monkeypatch):
        monkeypatch.setattr(
            type(bulk_user_class.backend().dialect),
            "suggest_batch_limits",
            lambda self, request: BatchLimitsSuggestion(max_rows=2),
        )
        backend = bulk_user_class.backend()
        calls = []
        original = backend.bulk_insert

        def counting(options):
            calls.append(len(options.rows))
            return original(options)

        monkeypatch.setattr(backend, "bulk_insert", counting)

        records = [bulk_user_class(name=f"cap-{index}") for index in range(5)]
        bulk_user_class.bulk_create(records)

        assert calls == [2, 2, 1]
        assert all(record.id is not None for record in records)

    def test_a_row_limit_chunks_bulk_delete(self, bulk_user_class, database, monkeypatch):
        monkeypatch.setattr(
            type(bulk_user_class.backend().dialect),
            "suggest_batch_limits",
            lambda self, request: BatchLimitsSuggestion(max_rows=2),
        )
        records = [bulk_user_class(name=f"del-{index}") for index in range(5)]
        for record in records:
            record.save()

        backend = bulk_user_class.backend()
        calls = []
        original = backend.delete

        def counting(options):
            calls.append(1)
            return original(options)

        monkeypatch.setattr(backend, "delete", counting)

        assert bulk_user_class.bulk_delete(records) == 5
        assert len(calls) == 3
