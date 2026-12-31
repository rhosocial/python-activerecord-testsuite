# src/rhosocial/activerecord/testsuite/feature/basic/fixtures/composite_pk_models.py
"""The ``crud_composite_pk`` group: its models and table registrations.

The composite-key model bodies moved here from ``models.py``; a composite key
is never identity-generated, so no identifier annotation is needed. The table
registrations in ``operations.py`` supply the columns each table declares.
"""

from decimal import Decimal
from typing import Optional

try:  # Python 3.8
    from typing import Annotated, ClassVar
except ImportError:  # pragma: no cover
    from typing_extensions import Annotated, ClassVar

from rhosocial.activerecord.base.fields import UseColumn, UseSqlType
from rhosocial.activerecord.base.field_proxy import FieldProxy
from rhosocial.activerecord.backend.expression import ColumnConstraint, ColumnDefinition
from rhosocial.activerecord.backend.expression.statements import (
    ColumnPrimaryKeyConstraint,
    TableConstraint,
    TablePrimaryKeyConstraint,
)
from rhosocial.activerecord.backend.expression.types import (
    DecimalType,
    IntegerType,
    TimestampType,
    VarCharType,
)
from rhosocial.activerecord.backend.suggestion import column_parts
from rhosocial.activerecord.field import CompositePKMixin, DefaultTimestampMixin, IntegerPKMixin
from rhosocial.activerecord.model import ActiveRecord, AsyncActiveRecord

from .operations import Operation, TableFixture, required

# =============================================================================
# Composite Primary Key Models
# =============================================================================


class OrderItem(CompositePKMixin, ActiveRecord):
    """Composite PK (order_id, product_id), PK provided by application."""

    @classmethod
    def table_name(cls):
        return "order_items"

    @classmethod
    def primary_key(cls):
        return ("order_id", "product_id")

    c: ClassVar[FieldProxy] = FieldProxy()

    order_id: int
    product_id: int
    quantity: int = 1
    unit_price: Decimal = Decimal("0.00")


class AsyncOrderItem(CompositePKMixin, AsyncActiveRecord):
    """Async variant of OrderItem."""

    @classmethod
    def table_name(cls):
        return "order_items"

    @classmethod
    def primary_key(cls):
        return ("order_id", "product_id")

    c: ClassVar[FieldProxy] = FieldProxy()

    order_id: int
    product_id: int
    quantity: int = 1
    unit_price: Decimal = Decimal("0.00")


class StoreInventory(CompositePKMixin, ActiveRecord):
    """Triple-column composite PK."""

    @classmethod
    def table_name(cls):
        return "store_inventory"

    @classmethod
    def primary_key(cls):
        return ("store_id", "product_id", "batch_id")

    c: ClassVar[FieldProxy] = FieldProxy()

    store_id: int
    product_id: int
    # A bare str becomes MySQL's TEXT, which cannot be a key without a prefix
    # length; the PK member declares a bounded VARCHAR so it is a valid key.
    batch_id: Annotated[str, UseSqlType(VarCharType(length=32))]
    stock: int = 0


class AsyncStoreInventory(CompositePKMixin, AsyncActiveRecord):
    """Async variant of StoreInventory."""

    @classmethod
    def table_name(cls):
        return "store_inventory"

    @classmethod
    def primary_key(cls):
        return ("store_id", "product_id", "batch_id")

    c: ClassVar[FieldProxy] = FieldProxy()

    store_id: int
    product_id: int
    # A bare str becomes MySQL's TEXT, which cannot be a key without a prefix
    # length; the PK member declares a bounded VARCHAR so it is a valid key.
    batch_id: Annotated[str, UseSqlType(VarCharType(length=32))]
    stock: int = 0


class Order(IntegerPKMixin, DefaultTimestampMixin, ActiveRecord):
    """Single-column auto-increment PK — backward compatibility control group."""

    @classmethod
    def table_name(cls):
        return "orders"

    c: ClassVar[FieldProxy] = FieldProxy()

    id: Annotated[Optional[int], UseSqlType(IntegerType())] = None
    total: Decimal = Decimal("0.00")


class AsyncOrder(IntegerPKMixin, DefaultTimestampMixin, AsyncActiveRecord):
    """Async variant of Order."""

    @classmethod
    def table_name(cls):
        return "orders"

    c: ClassVar[FieldProxy] = FieldProxy()

    id: Annotated[Optional[int], UseSqlType(IntegerType())] = None
    total: Decimal = Decimal("0.00")


class MappedOrderItem(CompositePKMixin, ActiveRecord):
    """Composite PK with UseColumn mapping — Python field names differ from DB column names."""

    @classmethod
    def table_name(cls):
        return "order_items"

    @classmethod
    def primary_key(cls):
        return ("order_id", "product_id")

    order_ref: Annotated[int, UseColumn("order_id")]
    product_ref: Annotated[int, UseColumn("product_id")]
    quantity: int = 1
    unit_price: Decimal = Decimal("0.00")


class AsyncMappedOrderItem(CompositePKMixin, AsyncActiveRecord):
    """Async variant of MappedOrderItem."""

    @classmethod
    def table_name(cls):
        return "order_items"

    @classmethod
    def primary_key(cls):
        return ("order_id", "product_id")

    c: ClassVar[FieldProxy] = FieldProxy()

    order_ref: Annotated[int, UseColumn("order_id")]
    product_ref: Annotated[int, UseColumn("product_id")]
    quantity: int = 1
    unit_price: Decimal = Decimal("0.00")


_OPS = (Operation("create_table"), Operation("insert"), Operation("drop_table"))


def orders_columns(dialect):
    """The ``orders`` columns: one generated integer key, one decimal total."""
    id_type, id_attributes = column_parts(dialect, IntegerType(dialect))
    return [
        ColumnDefinition(
            dialect,
            "created_at",
            TimestampType(dialect, precision=3),
            constraints=required(dialect),
        ),
        ColumnDefinition(
            dialect,
            "updated_at",
            TimestampType(dialect, precision=3),
            constraints=required(dialect),
        ),
        ColumnDefinition(
            dialect,
            "id",
            id_type,
            constraints=[
                ColumnConstraint(dialect, branch=ColumnPrimaryKeyConstraint(dialect)),
                *required(dialect),
            ],
            attributes=id_attributes,
        ),
        ColumnDefinition(dialect, "total", DecimalType(dialect, precision=18, scale=4), constraints=required(dialect)),
    ]


def order_items_columns(dialect):
    """The ``order_items`` columns; the key is declared at table level."""
    return [
        ColumnDefinition(dialect, "order_id", IntegerType(dialect), constraints=required(dialect)),
        ColumnDefinition(dialect, "product_id", IntegerType(dialect), constraints=required(dialect)),
        ColumnDefinition(dialect, "quantity", IntegerType(dialect), constraints=required(dialect)),
        ColumnDefinition(
            dialect,
            "unit_price",
            DecimalType(dialect, precision=18, scale=4),
            constraints=required(dialect),
        ),
    ]


def order_items_table_constraints(dialect):
    """The composite key ``order_items`` declares."""
    return [
        TableConstraint(
            dialect,
            branch=TablePrimaryKeyConstraint(dialect, columns=["order_id", "product_id"]),
        ),
    ]


def store_inventory_columns(dialect):
    """The ``store_inventory`` columns; a three-column key is declared at table level."""
    return [
        ColumnDefinition(dialect, "store_id", IntegerType(dialect), constraints=required(dialect)),
        ColumnDefinition(dialect, "product_id", IntegerType(dialect), constraints=required(dialect)),
        ColumnDefinition(
            dialect, "batch_id", VarCharType(dialect, 32), constraints=required(dialect)
        ),
        ColumnDefinition(dialect, "stock", IntegerType(dialect), constraints=required(dialect)),
    ]


def store_inventory_table_constraints(dialect):
    """The composite key ``store_inventory`` declares."""
    return [
        TableConstraint(
            dialect,
            branch=TablePrimaryKeyConstraint(
                dialect, columns=["store_id", "product_id", "batch_id"]
            ),
        ),
    ]


COMPOSITE_PK_FIXTURES = (
    TableFixture(
        table="orders", source=Order, operations=_OPS, columns=orders_columns
    ),
    TableFixture(
        table="order_items",
        source=OrderItem,
        operations=_OPS,
        columns=order_items_columns,
        table_constraints=order_items_table_constraints,
    ),
    TableFixture(
        table="store_inventory",
        source=StoreInventory,
        operations=_OPS,
        columns=store_inventory_columns,
        table_constraints=store_inventory_table_constraints,
    ),
)

__all__ = [
    "AsyncOrder",
    "AsyncOrderItem",
    "COMPOSITE_PK_FIXTURES",
    "MappedOrderItem",
    "Order",
    "OrderItem",
    "StoreInventory",
]
