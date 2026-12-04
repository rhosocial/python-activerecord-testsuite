# src/rhosocial/activerecord/testsuite/feature/basic/dml/test_deleted_snapshot.py
"""Cross-backend contract for delete and bulk-delete row snapshots.

The snapshot is produced by ActiveRecord's own pre-read, not by DELETE
RETURNING: a backend that cannot return deleted rows can still keep a complete,
frozen row. The tests therefore require no DELETE-return capability, only a
readable table. Generated columns and soft delete are capability-gated.
"""

from dataclasses import FrozenInstanceError, is_dataclass
from datetime import datetime, timedelta
from decimal import Decimal

import pytest
from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError
from rhosocial.activerecord.backend.errors import DatabaseError
from rhosocial.activerecord.backend.options import ExecutionOptions
from rhosocial.activerecord.backend.schema import StatementType
from rhosocial.activerecord.backend.suggestion import (
    DMLOperation,
    DMLReturningRequest,
    DMLReturningSuggestion,
    FollowUpKeySource,
    FollowUpLock,
    FollowUpReadPlan,
    FollowUpTiming,
    ObjectKind,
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
from rhosocial.activerecord.base import DeletedRecordSnapshot
from rhosocial.activerecord.base.derivation import (
    build_create_table_statement,
    build_drop_table_statement,
)

from ..fixtures.user_models import GeneratedSnapshotUser

DDL = ExecutionOptions(stmt_type=StatementType.DDL)


def _assert_utc_microsecond(value: datetime) -> None:
    assert value.tzinfo is not None
    assert value.utcoffset() == timedelta(0)
    assert isinstance(value.microsecond, int)


def _assert_frozen(snapshot: DeletedRecordSnapshot) -> None:
    assert is_dataclass(snapshot)
    with pytest.raises(FrozenInstanceError):
        snapshot.deleted_at = snapshot.deleted_at
    with pytest.raises(TypeError):
        snapshot.fields["name"] = "changed"
    with pytest.raises(TypeError):
        snapshot.primary_key["id"] = 0


def _can_keep_bulk_snapshot(dialect) -> bool:
    """Whether a bulk delete can hand back one full row per deleted record.

    A single snapshot can always be pre-read, but a batch needs either an
    immediate per-row return or a before-write follow-up. A dialect that reports
    neither must not be asked for per-record snapshots.
    """
    plan = dialect.suggest_dml_returning(
        DMLReturningRequest(
            object_kind=ObjectKind.TABLE,
            primary_key=None,
            operation=DMLOperation.DELETE,
            bulk=True,
            caller_key=True,
        )
    )
    if plan.scope is ReturningScope.PER_ROW and plan.mechanism.is_immediate:
        return True
    return plan.follow_up is not None and plan.follow_up.timing is FollowUpTiming.BEFORE_WRITE


def _absent_plan(*, writable: bool = True) -> DMLReturningSuggestion:
    """A plan that names no way to hand a row back at all."""
    return DMLReturningSuggestion(
        writable=writable,
        mechanism=ReturningMechanism.NONE,
        result=ReturningResult.NONE,
        columns=ReturningColumns.NONE,
        value_type=ReturningValueType.NONE,
        scope=ReturningScope.NONE,
        consistency=ReturningConsistency.NONE,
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


class TestSyncSingleDeleteSnapshot:
    def test_snapshot_contains_every_mapped_column(self, bulk_user_class):
        user = bulk_user_class(name="snapshot", age=30, email="snapshot@test.com")
        user.save()

        affected = user.delete(keep_snapshot=True)

        assert affected == 1
        snapshot = user.deleted_snapshot
        assert snapshot is not None
        assert snapshot.model_name == bulk_user_class.__name__
        assert snapshot.primary_key["id"] == snapshot.fields["id"]
        assert snapshot.fields["name"] == "snapshot"
        assert snapshot.fields["age"] == 30
        assert snapshot.fields["email"] == "snapshot@test.com"
        _assert_utc_microsecond(snapshot.deleted_at)
        _assert_frozen(snapshot)

    def test_no_row_means_no_snapshot(self, bulk_user_class):
        user = bulk_user_class(name="gone", age=1)
        user.save()
        bulk_user_class.find_one(user.id).delete()

        assert user.delete(keep_snapshot=True) == 0
        assert user.deleted_snapshot is None

    def test_save_after_delete_clears_snapshot(self, bulk_user_class):
        user = bulk_user_class(name="before", age=2)
        user.save()
        user.delete(keep_snapshot=True)
        old_id = user.deleted_snapshot.primary_key["id"]

        user.name = "after"
        user.age = 3
        user.save()

        assert user.id is not None
        assert user.id != old_id
        assert user.deleted_snapshot is None


class TestSyncBulkDeleteSnapshot:
    def test_every_record_keeps_its_own_snapshot(self, bulk_user_class, dml_dialect):
        if not _can_keep_bulk_snapshot(dml_dialect):
            pytest.skip("the dialect cannot hand per-record deleted rows back")
        users = [bulk_user_class(name=f"user-{index}", age=index) for index in range(3)]
        for user in users:
            user.save()

        affected = bulk_user_class.bulk_delete(users, keep_snapshot=True)

        assert affected == 3
        snapshots = [user.deleted_snapshot for user in users]
        assert all(isinstance(snapshot, DeletedRecordSnapshot) for snapshot in snapshots)
        assert len({snapshot.deleted_at for snapshot in snapshots}) == 1
        assert [snapshot.fields["name"] for snapshot in snapshots] == [
            "user-0",
            "user-1",
            "user-2",
        ]
        for snapshot in snapshots:
            _assert_utc_microsecond(snapshot.deleted_at)
            _assert_frozen(snapshot)

    def test_partial_batch_does_not_claim_unconfirmed_snapshots(self, bulk_user_class, dml_dialect):
        if not _can_keep_bulk_snapshot(dml_dialect):
            pytest.skip("the dialect cannot hand per-record deleted rows back")
        users = [bulk_user_class(name=f"user-{index}") for index in range(3)]
        for user in users:
            user.save()
        bulk_user_class.find_one(users[0].id).delete()

        affected = bulk_user_class.bulk_delete(users, keep_snapshot=True)

        assert affected == 2
        assert all(user.deleted_snapshot is None for user in users)


class TestSyncDeletePlanConsumption:
    """D1/D3/E4: the delete path follows the plan instead of always pre-reading.

    Every case here replaces the dialect's answer with a stub, so the decision
    exercised is ActiveRecord's, not the engine's. That is why the assertions
    hold identically on every backend.
    """

    pytestmark = pytest.mark.requires_protocol((DMLReturningSuggestionSupport, None))

    def test_a_non_writable_target_refuses_before_writing(self, bulk_user_class, database):
        user = bulk_user_class(name="view", age=1)
        user.save()
        dialect = bulk_user_class.backend().dialect
        original = dialect.suggest_dml_returning
        dialect.suggest_dml_returning = lambda request: _absent_plan(writable=False)
        try:
            with pytest.raises(UnsupportedFeatureError, match="not writable"):
                user.delete(keep_snapshot=True)
        finally:
            dialect.suggest_dml_returning = original

        # A refusal is not a silent partial delete: the row is still there.
        assert bulk_user_class.find_one(user.id) is not None
        assert user.deleted_snapshot is None

    def test_no_read_back_refuses_before_writing(self, bulk_user_class, database):
        user = bulk_user_class(name="refused", age=2)
        user.save()
        dialect = bulk_user_class.backend().dialect
        original = dialect.suggest_dml_returning
        dialect.suggest_dml_returning = lambda request: _absent_plan()
        try:
            with pytest.raises(UnsupportedFeatureError, match="no way to hand"):
                user.delete(keep_snapshot=True)
        finally:
            dialect.suggest_dml_returning = original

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
            value_type=ReturningValueType.ANY,
            scope=ReturningScope.SINGLE,
            consistency=ReturningConsistency.SAME_TRANSACTION,
            follow_up=FollowUpReadPlan(
                timing=FollowUpTiming.BEFORE_WRITE,
                key_source=FollowUpKeySource.PRIMARY_KEY,
                columns=ReturningColumns.ANY,
                scope=ReturningScope.SINGLE,
                consistency=ReturningConsistency.SAME_TRANSACTION,
                lock=FollowUpLock.ROW,
            ),
        )
        dialect = bulk_user_class.backend().dialect
        original = dialect.suggest_dml_returning
        dialect.suggest_dml_returning = lambda request: plan
        monkeypatch.setattr(ActiveQuery, "for_update", lambda self: self)

        def no_limited_read(self):
            raise AssertionError("a locked pre-read must not add a row limit")

        monkeypatch.setattr(ActiveQuery, "one", no_limited_read)

        try:
            affected = user.delete(keep_snapshot=True)
        finally:
            dialect.suggest_dml_returning = original

        assert affected == 1
        assert user.deleted_snapshot is not None
        assert user.deleted_snapshot.fields["name"] == "locked"


class TestAsyncDeleteSnapshot:
    @pytest.mark.asyncio
    async def test_async_single_delete_keeps_every_column(self, async_bulk_user_class):
        user = async_bulk_user_class(name="async", age=4)
        await user.save()

        affected = await user.delete(keep_snapshot=True)

        assert affected == 1
        snapshot = user.deleted_snapshot
        assert snapshot is not None
        assert snapshot.fields["name"] == "async"
        assert snapshot.fields["age"] == 4
        _assert_utc_microsecond(snapshot.deleted_at)

    @pytest.mark.asyncio
    async def test_async_bulk_delete_keeps_one_snapshot_per_record(
        self, async_bulk_user_class, dml_dialect
    ):
        if not _can_keep_bulk_snapshot(dml_dialect):
            pytest.skip("the dialect cannot hand per-record deleted rows back")
        users = [async_bulk_user_class(name=f"async-{index}") for index in range(3)]
        for user in users:
            await user.save()

        affected = await async_bulk_user_class.bulk_delete(users, keep_snapshot=True)

        assert affected == 3
        snapshots = [user.deleted_snapshot for user in users]
        assert all(isinstance(snapshot, DeletedRecordSnapshot) for snapshot in snapshots)
        assert len({snapshot.deleted_at for snapshot in snapshots}) == 1


class TestCompositePkDeleteSnapshot:
    def test_composite_key_is_preserved(self, order_item_class):
        item = order_item_class(
            order_id=7,
            product_id=9,
            quantity=3,
            unit_price=Decimal("12"),
        )
        item.save()

        affected = item.delete(keep_snapshot=True)

        assert affected == 1
        snapshot = item.deleted_snapshot
        assert snapshot is not None
        assert snapshot.primary_key["order_id"] == 7
        assert snapshot.primary_key["product_id"] == 9
        assert snapshot.fields["quantity"] == 3
        assert snapshot.fields["unit_price"] == Decimal("12")


class TestSoftDeleteSnapshot:
    def test_snapshot_is_the_row_before_the_soft_delete(self, task_model):
        task = task_model(title="soft")
        task.save()

        affected = task.delete(keep_snapshot=True)

        assert affected == 1
        snapshot = task.deleted_snapshot
        assert snapshot is not None
        assert snapshot.fields["title"] == "soft"
        assert snapshot.fields["is_completed"] is False
        assert snapshot.fields["deleted_at"] is None


class TestGeneratedColumnSnapshot:
    def test_generated_column_is_in_the_snapshot(self, database_config, database):
        scenario, config, _name = database_config
        dialect = database.dialect
        if not (
            getattr(dialect, "supports_generated_columns", lambda: False)()
            and getattr(dialect, "supports_stored_generated_columns", lambda: False)()
        ):
            pytest.skip(
                f"{getattr(dialect, 'name', 'this dialect')} does not support "
                "stored generated columns"
            )

        GeneratedSnapshotUser.configure(config, scenario.backend_class)
        backend = GeneratedSnapshotUser.backend()
        created = False
        drop = None
        try:
            try:
                create = build_create_table_statement(GeneratedSnapshotUser, backend.dialect)
                drop = build_drop_table_statement(GeneratedSnapshotUser, backend.dialect)
                backend.execute(*create.to_sql(), options=DDL)
                created = True
            except (DatabaseError, UnsupportedFeatureError) as exc:
                pytest.skip(
                    f"{getattr(dialect, 'name', 'this dialect')} cannot create "
                    f"the generated-column table: {exc}"
                )

            try:
                record = GeneratedSnapshotUser(base=7)
                record.save()
                record.reload()
                assert record.doubled == 14

                record.delete(keep_snapshot=True)
                snapshot = record.deleted_snapshot
                assert snapshot is not None
                assert snapshot.fields["base"] == 7
                assert snapshot.fields["doubled"] == 14
            except (DatabaseError, UnsupportedFeatureError) as exc:
                pytest.skip(
                    f"{getattr(dialect, 'name', 'this dialect')} cannot read "
                    f"the generated column: {exc}"
                )
        finally:
            if created and drop is not None:
                try:
                    backend.execute(*drop.to_sql(), options=DDL)
                except Exception:
                    pass
            backend.disconnect()
