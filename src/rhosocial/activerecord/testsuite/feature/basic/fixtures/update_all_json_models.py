# src/rhosocial/activerecord/testsuite/feature/basic/fixtures/update_all_json_models.py
"""The ``update_all_json`` fixture: a JSON document column holding a list.

The table asks one question: when a field's declared Python type is a container
and its declared SQL type is a JSON document, does a bulk update store a
document? A backend that keeps the column as text (SQLite) answers it by
round-trip alone; a backend with a JSON column type refuses the container
outright, which is why the case belongs to the suite rather than to one
backend's tree.

The declaration is written once and shared by the sync/async twins, so a
one-sided drift shows up as a column mismatch.
"""

from typing import ClassVar, List, Optional

try:
    from typing import Annotated
except ImportError:  # Python 3.8
    from typing_extensions import Annotated

from rhosocial.activerecord.backend.expression import ColumnConstraint, ColumnDefinition
from rhosocial.activerecord.backend.expression.statements import ColumnPrimaryKeyConstraint
from rhosocial.activerecord.backend.expression.types import IntegerType, JsonType, VarCharType
from rhosocial.activerecord.backend.suggestion import column_parts
from rhosocial.activerecord.base.field_proxy import FieldProxy
from rhosocial.activerecord.base.fields import UseColumn, UseSqlType
from rhosocial.activerecord.field import IntegerPKMixin
from rhosocial.activerecord.model import ActiveRecord, AsyncActiveRecord

from .operations import Operation, TableFixture, required

TABLE = "update_all_json_rows"

#: Bounded length for the label column (within MySQL's utf8mb4 index budget).
_LABEL_LENGTH = 64


class UpdateAllJsonRow(IntegerPKMixin, ActiveRecord):
    """A row whose document column holds a list of objects."""

    @classmethod
    def table_name(cls):
        return TABLE

    c: ClassVar[FieldProxy] = FieldProxy()

    id: Annotated[Optional[int], UseSqlType(IntegerType())] = None
    name: str = ""
    artifacts: Annotated[List[dict], UseSqlType(JsonType())] = []
    items: Annotated[List[dict], UseColumn("items_json"), UseSqlType(JsonType())] = []


class AsyncUpdateAllJsonRow(IntegerPKMixin, AsyncActiveRecord):
    """The async twin, declaring the same table and fields."""

    @classmethod
    def table_name(cls):
        return TABLE

    c: ClassVar[FieldProxy] = FieldProxy()

    id: Annotated[Optional[int], UseSqlType(IntegerType())] = None
    name: str = ""
    artifacts: Annotated[List[dict], UseSqlType(JsonType())] = []
    items: Annotated[List[dict], UseColumn("items_json"), UseSqlType(JsonType())] = []


_OPS = (Operation("create_table"), Operation("insert"), Operation("drop_table"))


def update_all_json_columns(dialect):
    """The ``update_all_json_rows`` columns: two document lists and a label."""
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
            dialect, "name", VarCharType(dialect, _LABEL_LENGTH), constraints=required(dialect)
        ),
        ColumnDefinition(dialect, "artifacts", JsonType(dialect), constraints=required(dialect)),
        ColumnDefinition(dialect, "items_json", JsonType(dialect), constraints=required(dialect)),
    ]


UPDATE_ALL_JSON_FIXTURES = (
    TableFixture(
        table=TABLE,
        source=UpdateAllJsonRow,
        operations=_OPS,
        columns=update_all_json_columns,
    ),
)

__all__ = [
    "AsyncUpdateAllJsonRow",
    "UpdateAllJsonRow",
    "UPDATE_ALL_JSON_FIXTURES",
    "update_all_json_columns",
]
