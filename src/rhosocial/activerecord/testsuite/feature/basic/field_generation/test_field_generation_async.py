# src/rhosocial/activerecord/testsuite/feature/basic/fields/test_field_generation_async.py
"""Async mirror of the field-generation contracts.

Generators are pure Python, so the async variant exercises the same runner on
``AsyncActiveRecord`` models. There is no I/O in generation itself; the mirror
exists to keep sync/async parity for the contract surface.
"""
try:  # Python 3.8 has no typing.Annotated
    from typing import Annotated, Optional
except ImportError:  # pragma: no cover - only on 3.8
    from typing_extensions import Annotated

    from typing import Optional

from datetime import datetime, timezone

from rhosocial.activerecord.base import UseFieldGenerator
from rhosocial.activerecord.base.field_generation import apply_field_generators
from rhosocial.activerecord.interface.base import ModelEvent
from rhosocial.activerecord.field import DefaultSoftDeleteMixin, DefaultTimestampMixin
from rhosocial.activerecord.model import AsyncActiveRecord
from rhosocial.activerecord.types import WriteOperation


class AsyncGenerated(AsyncActiveRecord):
    @classmethod
    def table_name(cls):
        return "ts_async_field_generation"

    __primary_key__ = "id"

    id: Optional[int] = None
    token: Annotated[str, UseFieldGenerator(before_insert=lambda self: "new")] = ""
    touched: Annotated[
        str,
        UseFieldGenerator(
            before_insert=lambda self: "insert",
            before_update=lambda self: "update",
            before_soft_delete=lambda self: "delete",
            before_restore=lambda self: "restore",
        ),
    ] = ""


async def test_async_generator_fills_and_filters_per_operation():
    row = AsyncGenerated()
    insert = apply_field_generators(AsyncGenerated, row, WriteOperation.INSERT, {"token": "", "touched": ""})
    assert insert == {"token": "new", "touched": "insert"}

    update = apply_field_generators(AsyncGenerated, row, WriteOperation.UPDATE, {"token": "stale", "touched": ""})
    assert update == {"touched": "update"}

    assert apply_field_generators(AsyncGenerated, row, WriteOperation.SOFT_DELETE, {}) == {"touched": "delete"}
    assert apply_field_generators(AsyncGenerated, row, WriteOperation.RESTORE, {}) == {"touched": "restore"}


async def test_async_mixins_stamp_timestamps_from_one_event_clock():
    class Doc(DefaultTimestampMixin, DefaultSoftDeleteMixin, AsyncActiveRecord):
        __primary_key__ = "id"
        id: Optional[int] = None

    generators = Doc.field_generators()
    assert "created_at" not in generators
    assert "updated_at" not in generators
    assert "deleted_at" not in generators

    doc = Doc()
    stamp = datetime(2026, 1, 1, tzinfo=timezone.utc)

    insert_data: dict = {}
    await doc._trigger_event(ModelEvent.BEFORE_INSERT, data=insert_data, now=stamp)
    assert insert_data["created_at"] == stamp
    assert insert_data["updated_at"] == stamp

    delete_data: dict = {}
    await doc._trigger_event(
        ModelEvent.BEFORE_UPDATE, data=delete_data, now=stamp,
        operation=WriteOperation.SOFT_DELETE,
    )
    assert delete_data["updated_at"] == stamp
    assert delete_data["deleted_at"] == stamp
