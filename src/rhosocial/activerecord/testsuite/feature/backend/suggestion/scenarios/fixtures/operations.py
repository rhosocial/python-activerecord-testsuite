# src/rhosocial/activerecord/testsuite/feature/backend/suggestion/scenarios/fixtures/operations.py
"""Fixture-table declarations for the suggestion scenarios.

Each table supplies its own columns: the scenario models prove that the type
triad (column class, DDL declaration, value adapter) describes one value, and
the fixture is where that declaration is written down.  The generated-key
table takes the key's storage and clause from the dialect's own specified-key
answer, so the DDL a scenario executes is exactly the answer the test checks.
"""

from rhosocial.activerecord.backend.expression import ColumnConstraint, ColumnDefinition
from rhosocial.activerecord.backend.expression.statements import ColumnPrimaryKeyConstraint
from rhosocial.activerecord.backend.expression.types import (
    BlobType,
    BooleanType,
    DateType,
    DecimalType,
    DoubleType,
    IntegerType,
    TextType,
    TimestampType,
    VarCharType,
)
from rhosocial.activerecord.backend.suggestion import column_parts

from rhosocial.activerecord.testsuite.feature.basic.fixtures.operations import (
    TableFixture,
    required,
)

__all__ = ["suggestion_fixtures"]


def _identity_id_column(dialect):
    """The generated key column: the dialect's specified-key answer, spelled."""
    id_type, id_attributes = column_parts(dialect, IntegerType(dialect))
    return ColumnDefinition(
        dialect,
        "id",
        id_type,
        constraints=[
            ColumnConstraint(dialect, branch=ColumnPrimaryKeyConstraint(dialect)),
            *required(dialect),
        ],
        attributes=id_attributes,
    )


def suggestion_bare_fields_columns(dialect):
    """The ``suggestion_bare_fields`` columns: one kind of bare field per family."""
    return [
        # The key is a required int the caller supplies, so it carries no
        # generated-key clause.
        ColumnDefinition(
            dialect,
            "id",
            IntegerType(dialect),
            constraints=[
                ColumnConstraint(dialect, branch=ColumnPrimaryKeyConstraint(dialect)),
                *required(dialect),
            ],
        ),
        ColumnDefinition(dialect, "text", VarCharType(dialect, 191), constraints=required(dialect)),
        ColumnDefinition(dialect, "whole", IntegerType(dialect), constraints=required(dialect)),
        ColumnDefinition(dialect, "real", DoubleType(dialect), constraints=required(dialect)),
        ColumnDefinition(dialect, "amount", DecimalType(dialect, precision=18, scale=4), constraints=required(dialect)),
        ColumnDefinition(dialect, "flag", BooleanType(dialect), constraints=required(dialect)),
        ColumnDefinition(dialect, "payload", BlobType(dialect), constraints=required(dialect)),
        ColumnDefinition(dialect, "day", DateType(dialect), constraints=required(dialect)),
        ColumnDefinition(
            dialect, "moment", TimestampType(dialect, precision=3), constraints=required(dialect)
        ),
    ]


def suggestion_generated_keys_columns(dialect):
    """The ``suggestion_generated_keys`` columns: one database-generated key."""
    return [
        _identity_id_column(dialect),
        ColumnDefinition(dialect, "name", VarCharType(dialect, 191), constraints=required(dialect)),
    ]


def suggestion_concat_columns(dialect):
    """The ``suggestion_concat`` columns: two text operands of one function."""
    return [
        _identity_id_column(dialect),
        ColumnDefinition(dialect, "left", TextType(dialect), constraints=required(dialect)),
        ColumnDefinition(dialect, "right", TextType(dialect), constraints=required(dialect)),
    ]


def suggestion_fixtures():
    """The three tables this directory creates and drops.

    Built lazily so importing the fixture declaration does not import the
    model classes at module import time.
    """
    from .suggestion_models import (
        SuggestionBareFieldModel,
        SuggestionConcatModel,
        SuggestionGeneratedKeyModel,
    )

    return (
        TableFixture(
            table="suggestion_bare_fields",
            source=SuggestionBareFieldModel,
            columns=suggestion_bare_fields_columns,
        ),
        TableFixture(
            table="suggestion_generated_keys",
            source=SuggestionGeneratedKeyModel,
            columns=suggestion_generated_keys_columns,
        ),
        TableFixture(
            table="suggestion_concat",
            source=SuggestionConcatModel,
            columns=suggestion_concat_columns,
        ),
    )
