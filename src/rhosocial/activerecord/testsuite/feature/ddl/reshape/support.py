# src/rhosocial/activerecord/testsuite/feature/ddl/reshape/support.py
"""Expressions and requests the reshape tests share across backends.

Everything here is built from core expression nodes, so each backend renders
it with its own dialect -- the tests never spell SQL by hand.
"""

from rhosocial.activerecord.backend.expression import (
    Column,
    ColumnConstraint,
    ColumnDefinition,
    ColumnPrimaryKeyConstraint,
    ComparisonPredicate,
    CreateTableStatement,
    CreateViewStatement,
    DropTableStatement,
    DropViewStatement,
    InsertStatement,
    NamedRelationRef,
    Parameter,
    QueryStatement,
    ValuesSource,
)
from rhosocial.activerecord.backend.expression.objects import Table, View
from rhosocial.activerecord.backend.expression.types import IntegerType, TextType
from rhosocial.activerecord.backend.options import ExecutionOptions
from rhosocial.activerecord.backend.schema import StatementType
from rhosocial.activerecord.backend.suggestion import (
    DependentObject,
    ReshapeMode,
    ReshapeStrategy,
    TableReshapeRequest,
)

DDL = ExecutionOptions(stmt_type=StatementType.DDL)
DML = ExecutionOptions(stmt_type=StatementType.DML)
DQL = ExecutionOptions(stmt_type=StatementType.DQL)

MAPPING = (("id", "id"), ("code", "code"))


def declaration(dialect, name, extra_column: bool = False):
    """A full CREATE TABLE payload: id primary key, code, optional note."""
    columns = [
        ColumnDefinition(
            dialect,
            "id",
            IntegerType(dialect),
            constraints=[
                ColumnConstraint(dialect, branch=ColumnPrimaryKeyConstraint(dialect))
            ],
        ),
        ColumnDefinition(dialect, "code", TextType(dialect)),
    ]
    if extra_column:
        columns.append(ColumnDefinition(dialect, "note", TextType(dialect)))
    return CreateTableStatement(dialect, Table(dialect, name), columns)


def create_source_table(backend, name: str) -> None:
    """Create ``name(id PK, code)`` through the backend's own dialect."""
    sql, params = declaration(backend.dialect, name).to_sql()
    backend.execute(sql, params, options=DDL)


def insert_rows(backend, name: str, rows) -> None:
    """Insert ``(id, code)`` rows as bound parameters, one statement per row."""
    dialect = backend.dialect
    for row in rows:
        statement = InsertStatement(
            dialect,
            into=Table(dialect, name),
            source=ValuesSource(
                dialect, [[Parameter(dialect, value) for value in row]]
            ),
            columns=["id", "code"],
        )
        sql, params = statement.to_sql()
        backend.execute(sql, params, options=DML)


def fetch(backend, sql: str):
    """Run a DQL statement and return its rows as dictionaries."""
    return backend.execute(sql, (), options=DQL).data or []


def ids(backend, name: str):
    """The ids of ``name`` in order -- the portable shape assertion."""
    return [row["id"] for row in fetch(backend, f"SELECT id FROM {name} ORDER BY id")]


def drop_tables(backend, *names: str) -> None:
    """Drop each table that exists, rendered by the backend's dialect."""
    dialect = backend.dialect
    for name in names:
        if backend.introspector.table_exists(name):
            sql, params = DropTableStatement(dialect, Table(dialect, name)).to_sql()
            backend.execute(sql, params, options=DDL)


def table_exists(backend, name: str) -> bool:
    return backend.introspector.table_exists(name)


def reshape_request(dialect, name, staging, backup, extra_column: bool = True):
    return TableReshapeRequest(
        mode=ReshapeMode.RESHAPE,
        sources=(Table(dialect, name),),
        targets=(Table(dialect, name),),
        target_declarations=(declaration(dialect, staging, extra_column),),
        staging_names=(staging,),
        backup_names=(backup,),
        column_mappings=(MAPPING,),
    )


def split_request(dialect, name, targets, stagings, backup):
    return TableReshapeRequest(
        mode=ReshapeMode.SPLIT,
        sources=(Table(dialect, name),),
        targets=tuple(Table(dialect, target) for target in targets),
        target_declarations=tuple(declaration(dialect, staging) for staging in stagings),
        staging_names=tuple(stagings),
        backup_names=(backup,),
        column_mappings=(MAPPING, MAPPING),
        split_rules=(
            ComparisonPredicate(
                dialect, "<=", Column(dialect, "id"), Parameter(dialect, 2)
            ),
            ComparisonPredicate(
                dialect, ">", Column(dialect, "id"), Parameter(dialect, 2)
            ),
        ),
    )


def merge_request(dialect, sources, target, staging, backups):
    return TableReshapeRequest(
        mode=ReshapeMode.MERGE,
        sources=tuple(Table(dialect, source) for source in sources),
        targets=(Table(dialect, target),),
        target_declarations=(declaration(dialect, staging),),
        staging_names=(staging,),
        backup_names=tuple(backups),
        column_mappings=(MAPPING,),
        merge_rules=tuple(
            ComparisonPredicate(
                dialect, ">=", Column(dialect, "id"), Parameter(dialect, 0)
            )
            for _ in sources
        ),
    )


def native_request(dialect, name, backup):
    return TableReshapeRequest(
        mode=ReshapeMode.RESHAPE,
        sources=(Table(dialect, name),),
        targets=(Table(dialect, name),),
        target_declarations=(declaration(dialect, name),),
        staging_names=(f"{name}__staging",),
        backup_names=(backup,),
        column_mappings=(MAPPING,),
        strategy=ReshapeStrategy.NATIVE,
    )


def create_view(backend, name, query):
    dialect = backend.dialect
    sql, params = CreateViewStatement(
        dialect, view=View(dialect, name), query=query
    ).to_sql()
    backend.execute(sql, params, options=DDL)


def drop_views(backend, *names):
    dialect = backend.dialect
    for name in names:
        sql, params = DropViewStatement(
            dialect, view=View(dialect, name), if_exists=True
        ).to_sql()
        backend.execute(sql, params, options=DDL)


def view_query(dialect, table_name, columns):
    return QueryStatement(
        dialect,
        select=[Column(dialect, column) for column in columns],
        from_=NamedRelationRef(dialect, Table(dialect, table_name)),
    )


def dependents_request(dialect, name, staging, backup, view_name, query):
    return TableReshapeRequest(
        mode=ReshapeMode.RESHAPE,
        sources=(Table(dialect, name),),
        targets=(Table(dialect, name),),
        target_declarations=(declaration(dialect, staging),),
        staging_names=(staging,),
        backup_names=(backup,),
        column_mappings=(MAPPING,),
        dependents=(DependentObject("view", view_name, query),),
    )
