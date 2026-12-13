# src/rhosocial/activerecord/testsuite/feature/ddl/lifecycle/models.py
"""Fixture models for the shared table-lifecycle contract.

One table, columns only.  A declared index or comment would make the chain
backend-dependent in ways this scope does not test: the point here is that the
backend's own ordered chain creates and drops the table on every engine.
"""
from typing import ClassVar, Optional

from rhosocial.activerecord.base.field_proxy import FieldProxy
from rhosocial.activerecord.field import IntegerPKMixin
from rhosocial.activerecord.model import ActiveRecord, AsyncActiveRecord


class LifecycleItem(IntegerPKMixin, ActiveRecord):
    @classmethod
    def table_name(cls):
        return "ddl_lifecycle_items"

    c: ClassVar[FieldProxy] = FieldProxy()

    id: Optional[int] = None
    name: str
    quantity: int = 0


class AsyncLifecycleItem(IntegerPKMixin, AsyncActiveRecord):
    @classmethod
    def table_name(cls):
        return "ddl_lifecycle_items"

    c: ClassVar[FieldProxy] = FieldProxy()

    id: Optional[int] = None
    name: str
    quantity: int = 0


__all__ = ["LifecycleItem", "AsyncLifecycleItem"]
