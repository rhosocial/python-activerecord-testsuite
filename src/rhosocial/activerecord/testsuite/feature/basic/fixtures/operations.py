# src/rhosocial/activerecord/testsuite/feature/basic/fixtures/operations.py
"""What each fixture table asks of a dialect, and how the operations run.

Two halves, deliberately kept apart:

* the **registry** says, per table, which DDL/DML operations the fixture
  performs and which dialect switches each of them requires to be on or off.
  The fixture supplies its own DDL, so nothing else could answer that question:
  a table's columns are built here, next to the declaration of what is done
  to them.
* the **operations** execute statements. They do not decide, skip or probe:
  a caller has already evaluated the registry and knows whether the operation
  is expected to work. An assertion inside an operation would make a
  capability question look like a defect.

Switch names resolve through a fixed order, because the dialect answers
capability questions through two channels that do not overlap (measured: on
SQLite ``supports_json_type`` is a method that is not a key of
``format_data_type_json``, and ``json`` has no probe method):

1. a zero-argument boolean method of that name on the dialect -- the shape
   ``pytest_plugin.requirements`` already answers strictly;
2. a ``format_data_type_<concept>`` formatter -- the capability declaration;
3. neither: :class:`MissingRequirementError`, naming the dialect and the
   switch.

The third outcome is a failure, never a skip. A dialect that never answered
the question cannot be said to have answered "no".
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Iterable, Optional, Sequence, Tuple

from rhosocial.activerecord.backend.expression import (
    ColumnConstraint,
    CreateTableStatement,
    DropTableStatement,
)
from rhosocial.activerecord.backend.expression.objects import Table
from rhosocial.activerecord.backend.expression.statements import (
    ColumnNotNullConstraint,
    ColumnNullableConstraint,
)
from rhosocial.activerecord.backend.expression.types import ArrayType, TextType
from rhosocial.activerecord.backend.options import ExecutionOptions
from rhosocial.activerecord.backend.schema import StatementType

from rhosocial.activerecord.testsuite.pytest_plugin.requirements import (
    MissingRequirementError,
    answer,
)

__all__ = [
    "DDL",
    "Operation",
    "TableFixture",
    "create_schema",
    "drop_schema",
    "nullable",
    "operation_reason",
    "reload",
    "required",
    "seed",
    "switch_answer",
    "table_reason",
]

#: Every statement this module executes is DDL or DML; naming it once keeps
#: the backend from guessing from the text of the statement.
DDL = ExecutionOptions(stmt_type=StatementType.DDL)


@dataclass(frozen=True)
class Operation:
    """One thing the fixture does to a table, and what it needs to work.

    ``name`` is the fixture's own word for it (``"create_table"``,
    ``"insert"``, ``"drop_table"``), so a skip reason can name the operation
    the reader is looking at rather than the assertion that failed.

    ``column`` narrows the requirement to one column. The complex group needs
    this: a bare ``dict`` column cannot be inserted on a dialect whose
    value-family table answers ``None`` for ``dict``, while the rest of the
    row is fine.
    """

    name: str
    requires_on: Tuple[str, ...] = ()
    requires_off: Tuple[str, ...] = ()
    column: Optional[str] = None

    def describe(self) -> str:
        if self.column is None:
            return self.name
        return "{} on column {}".format(self.name, self.column)


@dataclass(frozen=True)
class TableFixture:
    """A fixture table: how it is built, and what is done to it.

    A fixture **supplies its own statements**.  ``columns`` and
    ``table_constraints`` are builders that receive the dialect and answer the
    declarations for this table; ``indexes`` answers ready-made CREATE INDEX
    statements where the table declares any.  Nothing infers a table from a
    model: a model is not a DDL source, so a fixture that names one without
    naming its columns is a defect this class refuses by name.

    ``source`` is the model the tests map to this table (or ``None`` for a
    projection -- a model bound to a table another fixture builds).

    Builders rather than values because a ``DataType`` is bound to a dialect:
    the same fixture is used against every backend, so the declarations are
    made once per setup, not once per database backend.
    """

    table: str
    source: Optional[type]
    operations: Tuple[Operation, ...] = field(default_factory=tuple)
    columns: Optional[Callable[[Any], Sequence[Any]]] = None
    table_constraints: Optional[Callable[[Any], Sequence[Any]]] = None
    indexes: Optional[Callable[[Any], Sequence[Any]]] = None

    def create_statement(self, dialect: Any) -> CreateTableStatement:
        """The CREATE TABLE this fixture declares on *dialect*.

        Raises:
            TypeError: the fixture names a model but no columns of its own.
        """
        if self.columns is None:
            raise TypeError(
                "fixture table {!r} declares no columns: a fixture supplies its "
                "own column list (columns=<builder>); a model is no longer a "
                "DDL source, so there is nothing to infer the table from{}".format(
                    self.table,
                    ""
                    if self.source is None
                    else " (it names the model {})".format(self.source.__name__),
                )
            )
        return CreateTableStatement(
            dialect,
            Table(dialect, self.table),
            columns=list(self.columns(dialect)),
            table_constraints=list(self.table_constraints(dialect) if self.table_constraints else ()),
        )

    def create_index_statements(self, dialect: Any) -> Tuple[Any, ...]:
        """The CREATE INDEX statements this fixture declares, if any."""
        if self.indexes is None:
            return ()
        return tuple(self.indexes(dialect))

    def drop_statement(self, dialect: Any) -> DropTableStatement:
        """The DROP TABLE this fixture declares on *dialect*.

        ``if_exists`` is requested only where the dialect advertises
        ``supports_if_exists_table``: asking for it elsewhere would raise on a
        clause the server cannot spell, and the setup knows it created the
        table itself.
        """
        return DropTableStatement(
            dialect,
            Table(dialect, self.table),
            if_exists=_supports(dialect, "supports_if_exists_table"),
        )


def _supports(dialect: Any, capability: str) -> bool:
    """Answer a zero-argument dialect capability probe, defaulting to False."""
    probe = getattr(dialect, capability, None)
    return bool(probe()) if callable(probe) else False


def required(dialect: Any) -> Tuple[Any, ...]:
    """The column constraints a column that rejects NULL carries."""
    return (ColumnConstraint(dialect, branch=ColumnNotNullConstraint(dialect)),)


def nullable(dialect: Any) -> Tuple[Any, ...]:
    """The column constraints a column explicitly declared NULL carries."""
    return (ColumnConstraint(dialect, branch=ColumnNullableConstraint(dialect)),)


def list_storage(dialect: Any, element_type: Any) -> Any:
    """A native array where the engine has one, else a text carrier.

    A list-valued field travels as the engine's array type when the API takes a
    Python list for it (BigQuery binds a list for ``ARRAY<T>``), and as text
    elsewhere. The probe is the data-type concept declaration, which is
    version-aware where the engine's array support is.
    """
    probe = getattr(dialect, "supports_data_type_array", None)
    if callable(probe) and probe():
        return ArrayType(dialect, element_type=element_type)
    return TextType(dialect)


#: Index spellings that the standard ``CREATE INDEX ... USING <method>`` form
#: can carry. An engine whose index needs a bespoke grammar (ClickHouse's
#: ``TYPE MINMAX``) is not one of them.
_STANDARD_INDEX_METHODS = frozenset(
    {"BTREE", "HASH", "CLUSTERED", "NONCLUSTERED", "COLUMNSTORE", "BITMAP", "FUNCTION-BASED"}
)


def _suggested_index_types(dialect: Any) -> tuple:
    """The index types the dialect names, or an empty tuple."""
    suggest = getattr(dialect, "suggest_index_types", None)
    if not callable(suggest):
        return ()
    return tuple(getattr(suggest(), "types", ()) or ())


def creates_standard_index(dialect: Any) -> bool:
    """Whether the dialect's ``CREATE INDEX`` takes the standard statement form.

    A dialect that advertises no index types, or names a conventional method,
    can render the shared statement. One that must spell a bespoke type -- and
    therefore needs its own grammar -- is left to its own suite. The fixture
    never spells a type itself: ``USING BTREE`` is accepted by PostgreSQL and
    MySQL but not by MariaDB, so the plain form is the portable one.
    """
    probe = getattr(dialect, "supports_create_index", None)
    if callable(probe) and not probe():
        return False
    type_probe = getattr(dialect, "supports_index_type", None)
    if not callable(type_probe) or not type_probe():
        return True
    types = _suggested_index_types(dialect)
    return not types or types[0].upper() in _STANDARD_INDEX_METHODS


def switch_answer(dialect: Any, switch: str) -> bool:
    """Ask the dialect one switch, through whichever channel answers it.

    Raises:
        MissingRequirementError: neither channel knows the switch.
    """
    if callable(getattr(dialect, switch, None)):
        return answer(dialect, switch)

    # Second channel: the capability protocol declares a storage concept by
    # providing its format_data_type_<concept> formatter. Support is exactly
    # "how many formatters are defined" -- no summary table is involved.
    # An attribute that exists but is not callable is an *explicit* "no"
    # (a dialect may disable a concept by setting the formatter to None on
    # the instance); an absent attribute means the dialect never answered.
    formatter = "format_data_type_" + switch
    if hasattr(dialect, formatter):
        return callable(getattr(dialect, formatter))

    dialect_name = getattr(dialect, "name", type(dialect).__name__)
    raise MissingRequirementError(
        "{}.{}: the dialect implements neither a zero-argument method nor the "
        "format_data_type_{} capability, so it has not answered the "
        "question".format(dialect_name, switch, switch)
    )


def operation_reason(dialect: Any, operation: Operation) -> Optional[str]:
    """Why *operation* cannot run on *dialect*, or ``None`` when it can."""
    for switch in operation.requires_on:
        if not switch_answer(dialect, switch):
            return _refused(dialect, operation, switch, "answer yes")
    for switch in operation.requires_off:
        if switch_answer(dialect, switch):
            return _refused(dialect, operation, switch, "answer no")
    return None


def table_reason(dialect: Any, fixture: TableFixture) -> Optional[str]:
    """Why no operation of *fixture* can run on *dialect*, or ``None``."""
    for operation in fixture.operations:
        why = operation_reason(dialect, operation)
        if why is not None:
            return why
    return None


def _refused(dialect: Any, operation: Operation, switch: str, expected: str) -> str:
    dialect_name = getattr(dialect, "name", type(dialect).__name__)
    return "{} requires {} to {}, but {} answered the opposite".format(
        operation.describe(), switch, expected, dialect_name
    )


def create_schema(backend: Any, fixtures: Iterable[TableFixture]) -> None:
    """Create every table a fixture declares, with its indexes.

    A table without a ``source`` is a projection: something else creates it.
    """
    for fixture in fixtures:
        if fixture.source is None:
            continue
        backend.execute(*fixture.create_statement(backend.dialect).to_sql(), options=DDL)
        for index in fixture.create_index_statements(backend.dialect):
            backend.execute(*index.to_sql(), options=DDL)


def drop_schema(backend: Any, fixtures: Iterable[TableFixture]) -> None:
    """Drop every table this fixture created.

    ``if_exists`` follows what the dialect advertises, so a namespace left
    behind by a failed teardown is still dropped.
    """
    for fixture in fixtures:
        if fixture.source is None:
            continue
        backend.execute(*fixture.drop_statement(backend.dialect).to_sql(), options=DDL)


def seed(model: type, rows: Sequence[Any]) -> Tuple[Any, ...]:
    """Insert the canonical rows and return the saved instances.

    Each row is a mapping of field names to values, or an instance of
    *model*. Values are passed through untouched: a fixture that has to
    prepare a value differently per backend is describing a backend, not a
    fixture.
    """
    saved = []
    for row in rows:
        instance = row if isinstance(row, model) else model(**row)
        instance.save()
        saved.append(instance)
    return tuple(saved)


def reload(model: type, pk: Any) -> Any:
    """Read one row back by primary key."""
    return model.find_one(pk)
