# src/rhosocial/activerecord/testsuite/feature/basic/fixtures/types_models.py
"""Scalar-type bare/annotated variants for the ``basic/types`` fixture group.

Two variants of one set of Python field types:

* ``TypedUser`` / ``AsyncTypedUser`` (``typed_users``) write only Python type
  annotations.  The fixture supplies the portable storage each Python type is
  given -- the executable form of the "write a class and get a table" promise.
* ``TypedUserAnnotated`` / ``AsyncTypedUserAnnotated``
  (``typed_users_annotated``) state every storage concept, constraint, index
  and comment from README section 4, so a test can tell what a declaration
  changed.

Identity is not a variant axis (F11): ``Optional[int]`` plus the framework's
``pk_auto_generated()`` default is the whole primary-key declaration on both
sides, and the fixture asks the dialect for the mechanism through
``column_parts``.  Sync and async pairs share one field mixin per variant (P4),
so a single declaration cannot drift between the two twins.
"""

from datetime import date, datetime, time
from decimal import Decimal
from typing import ClassVar, Optional, Tuple

from rhosocial.activerecord.backend.expression import ColumnConstraint, ColumnDefinition
from rhosocial.activerecord.backend.expression.objects import Index, Table
from rhosocial.activerecord.backend.expression.statements import (
    ColumnDefaultConstraint,
    ColumnPrimaryKeyConstraint,
    ColumnUniqueConstraint,
    CreateIndexStatement,
)
from rhosocial.activerecord.backend.expression.types import (
    BooleanType,
    DateType,
    DecimalType,
    DoubleType,
    FloatType,
    IntegerType,
    TextType,
    TimeType,
    TimestampType,
    VarCharType,
)
from rhosocial.activerecord.backend.suggestion import column_parts
from rhosocial.activerecord.base.field_proxy import FieldProxy
from rhosocial.activerecord.base.fields import UseComment, UseConstraint, UseIndex, UseSqlType
from rhosocial.activerecord.model import ActiveRecord, AsyncActiveRecord

try:
    from typing import Annotated
except ImportError:  # pragma: no cover - Python 3.8 baseline
    from typing_extensions import Annotated

from .operations import Operation, TableFixture, creates_standard_index, index_type_for, required

__all__ = [
    "TYPES_FIXTURES",
    "MICROSECOND_FIXTURES",
    "TYPED_FIELD_NAMES",
    "TypedUser",
    "TypedUserAnnotated",
    "AsyncTypedUser",
    "AsyncTypedUserAnnotated",
    "MicrosecondRow",
    "AsyncMicrosecondRow",
]

#: The one field set both variants declare, in declaration order.  Kept here so
#: the declaration contracts in the tests do not repeat a hand-written list.
TYPED_FIELD_NAMES: Tuple[str, ...] = (
    "id",
    "flag",
    "count",
    "amount",
    "ratio",
    "label",
    "born_on",
    "wakes_at",
    "seen_at",
    "note",
)


class TypedUserFields:
    """Bare fields: Python annotations only, zero ``Annotated`` markers."""

    c: ClassVar[FieldProxy] = FieldProxy()

    id: Optional[int] = None
    flag: bool = False
    count: int = 0
    amount: Decimal = Decimal("0.00")
    ratio: float = 0.0
    label: str = ""
    born_on: date = date(1970, 1, 1)
    wakes_at: time = time(7, 0, 0)
    seen_at: datetime = datetime(1970, 1, 1, 0, 0)
    note: Optional[str] = None


class TypedUserAnnotatedFields:
    """Annotated fields: storage, constraints, index and comment all stated."""

    c: ClassVar[FieldProxy] = FieldProxy()

    id: Annotated[Optional[int], UseSqlType(IntegerType())] = None
    flag: Annotated[
        bool,
        UseSqlType(BooleanType()),
        UseConstraint(ColumnDefaultConstraint, value=False),
    ] = False
    count: Annotated[
        int,
        UseSqlType(IntegerType()),
        UseComment("Occurrences recorded for this row"),
    ] = 0
    amount: Annotated[Decimal, UseSqlType(DecimalType(precision=12, scale=2))] = Decimal("0.00")
    ratio: Annotated[float, UseSqlType(FloatType())] = 0.0
    label: Annotated[
        str,
        UseSqlType(VarCharType(length=64)),
        UseConstraint(ColumnUniqueConstraint, name="uq_typed_users_annotated_label"),
        UseIndex("ix_typed_users_annotated_label"),
    ] = ""
    born_on: Annotated[date, UseSqlType(DateType())] = date(1970, 1, 1)
    wakes_at: Annotated[time, UseSqlType(TimeType())] = time(7, 0, 0)
    # Milliseconds are the shared default; microseconds are a separate
    # capability and are deliberately not requested here (README section 4.1).
    seen_at: Annotated[datetime, UseSqlType(TimestampType(precision=3))] = datetime(1970, 1, 1)
    note: Annotated[Optional[str], UseSqlType(TextType())] = None


class TypedUser(TypedUserFields, ActiveRecord):
    __primary_key__ = "id"
    """Bare scalar-type variant, bound to ``typed_users``."""

    @classmethod
    def table_name(cls) -> str:
        return "typed_users"


class AsyncTypedUser(TypedUserFields, AsyncActiveRecord):
    __primary_key__ = "id"
    """Async twin of :class:`TypedUser` (P4: same fields, same table)."""

    @classmethod
    def table_name(cls) -> str:
        return "typed_users"


class TypedUserAnnotated(TypedUserAnnotatedFields, ActiveRecord):
    __primary_key__ = "id"
    """Fully annotated scalar-type variant, bound to ``typed_users_annotated``."""

    @classmethod
    def table_name(cls) -> str:
        return "typed_users_annotated"


class AsyncTypedUserAnnotated(TypedUserAnnotatedFields, AsyncActiveRecord):
    __primary_key__ = "id"
    """Async twin of :class:`TypedUserAnnotated` (P4)."""

    @classmethod
    def table_name(cls) -> str:
        return "typed_users_annotated"


_OPS = (Operation("create_table"), Operation("insert"), Operation("drop_table"))

#: README section 9: the storage concepts the scalar group asks a dialect for.
#: ``datetime`` is the section's switch name for the ``TimestampType`` column.
#: The two twins share a source model, so one registration covers each table.
_COLUMN_SWITCHES = (
    ("id", "integer"),
    ("flag", "boolean"),
    ("count", "integer"),
    ("amount", "decimal"),
    ("ratio", "float"),
    ("label", "varchar"),
    ("born_on", "date"),
    ("wakes_at", "time"),
    ("seen_at", "datetime"),
    ("note", "text"),
)
_COLUMN_OPS = tuple(
    Operation("create_table", requires_on=(switch,), column=column)
    for column, switch in _COLUMN_SWITCHES
)

def typed_users_columns(dialect):
    """The ``typed_users`` columns: one portable type per Python type."""
    id_type, id_attributes = column_parts(dialect, IntegerType(dialect))
    return [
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
        ColumnDefinition(dialect, "flag", BooleanType(dialect), constraints=required(dialect)),
        ColumnDefinition(dialect, "count", IntegerType(dialect), constraints=required(dialect)),
        ColumnDefinition(dialect, "amount", DecimalType(dialect, precision=18, scale=4), constraints=required(dialect)),
        ColumnDefinition(dialect, "ratio", DoubleType(dialect), constraints=required(dialect)),
        ColumnDefinition(dialect, "label", VarCharType(dialect, 191), constraints=required(dialect)),
        ColumnDefinition(dialect, "born_on", DateType(dialect), constraints=required(dialect)),
        ColumnDefinition(dialect, "wakes_at", TimeType(dialect), constraints=required(dialect)),
        ColumnDefinition(
            dialect, "seen_at", TimestampType(dialect, precision=3), constraints=required(dialect)
        ),
        ColumnDefinition(dialect, "note", TextType(dialect)),
    ]


def typed_users_annotated_columns(dialect):
    """The ``typed_users_annotated`` columns: storage, constraints and index."""
    id_type, id_attributes = column_parts(dialect, IntegerType(dialect))
    return [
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
        ColumnDefinition(
            dialect,
            "flag",
            BooleanType(dialect),
            constraints=[
                ColumnConstraint(dialect, branch=ColumnDefaultConstraint(dialect, value=False)),
                *required(dialect),
            ],
        ),
        ColumnDefinition(dialect, "count", IntegerType(dialect), constraints=required(dialect)),
        ColumnDefinition(
            dialect, "amount", DecimalType(dialect, precision=12, scale=2), constraints=required(dialect)
        ),
        ColumnDefinition(dialect, "ratio", FloatType(dialect), constraints=required(dialect)),
        ColumnDefinition(
            dialect,
            "label",
            VarCharType(dialect, 64),
            constraints=[
                ColumnConstraint(
                    dialect,
                    branch=ColumnUniqueConstraint(dialect),
                    name="uq_typed_users_annotated_label",
                ),
                *required(dialect),
            ],
        ),
        ColumnDefinition(dialect, "born_on", DateType(dialect), constraints=required(dialect)),
        ColumnDefinition(dialect, "wakes_at", TimeType(dialect), constraints=required(dialect)),
        ColumnDefinition(
            dialect, "seen_at", TimestampType(dialect, precision=3), constraints=required(dialect)
        ),
        ColumnDefinition(dialect, "note", TextType(dialect)),
    ]


def typed_users_annotated_indexes(dialect):
    """The one index ``typed_users_annotated`` declares on ``label``."""
    if not creates_standard_index(dialect):
        return []
    return [
        CreateIndexStatement(
            dialect,
            index=Index(dialect, "ix_typed_users_annotated_label"),
            table=Table(dialect, "typed_users_annotated"),
            columns=["label"],
            index_type=index_type_for(dialect),
        )
    ]


TYPES_FIXTURES: Tuple[TableFixture, ...] = (
    TableFixture(
        table="typed_users",
        source=TypedUser,
        operations=_OPS + _COLUMN_OPS,
        columns=typed_users_columns,
    ),
    TableFixture(
        table="typed_users_annotated",
        source=TypedUserAnnotated,
        operations=_OPS + _COLUMN_OPS,
        columns=typed_users_annotated_columns,
        indexes=typed_users_annotated_indexes,
    ),
)


# --- Microsecond supplement (README sections 4.1, 9, 10 step 2b) ------------


class MicrosecondRowFields:
    """The two-column microsecond probe: annotated only, no bare variant.

    ``precise_at`` asks for all six fractional digits. Firebird answers False
    to ``supports_microsecond_timestamp`` (its TIMESTAMP keeps only four), so
    the registry leaves this table out of the schema and the tests skip with
    that named reason instead of losing digits silently.
    """

    c: ClassVar[FieldProxy] = FieldProxy()

    id: Annotated[Optional[int], UseSqlType(IntegerType())] = None
    precise_at: Annotated[datetime, UseSqlType(TimestampType(precision=6))] = datetime(1970, 1, 1)


class MicrosecondRow(MicrosecondRowFields, ActiveRecord):
    __primary_key__ = "id"
    """Microsecond probe bound to ``microsecond_rows``."""

    @classmethod
    def table_name(cls) -> str:
        return "microsecond_rows"


class AsyncMicrosecondRow(MicrosecondRowFields, AsyncActiveRecord):
    __primary_key__ = "id"
    """Async twin of :class:`MicrosecondRow` (P4)."""

    @classmethod
    def table_name(cls) -> str:
        return "microsecond_rows"


#: Every operation needs the dialect to keep all six fractional digits; the
#: column name on ``insert`` makes the skip reason name ``precise_at`` as well.
_MICROSECOND_OPS = (
    Operation("create_table", requires_on=("supports_microsecond_timestamp",)),
    Operation(
        "insert",
        requires_on=("supports_microsecond_timestamp",),
        column="precise_at",
    ),
    Operation("drop_table", requires_on=("supports_microsecond_timestamp",)),
)

def microsecond_rows_columns(dialect):
    """The ``microsecond_rows`` columns: one six-digit timestamp probe."""
    id_type, id_attributes = column_parts(dialect, IntegerType(dialect))
    return [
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
        ColumnDefinition(
            dialect, "precise_at", TimestampType(dialect, precision=6), constraints=required(dialect)
        ),
    ]


MICROSECOND_FIXTURES: Tuple[TableFixture, ...] = (
    TableFixture(
        table="microsecond_rows",
        source=MicrosecondRow,
        operations=_MICROSECOND_OPS,
        columns=microsecond_rows_columns,
    ),
)
