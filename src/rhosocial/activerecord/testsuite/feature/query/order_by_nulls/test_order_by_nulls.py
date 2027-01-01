# src/rhosocial/activerecord/testsuite/feature/query/order_by_nulls/test_order_by_nulls.py
"""NULL ordering in ORDER BY follows the dialect capability and its default.

``none`` means the caller did not ask for a placement, so the result must match
the engine's own default for that direction. ``first``/``last`` is a native
syntax request: it is rendered only when the dialect supports it, and refused
(with no emulated SQL) when it does not.
"""

import pytest

from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError
from rhosocial.activerecord.backend.expression import (
    Column,
    OrderByClause,
    OrderByItem,
    QueryStatement,
)
from rhosocial.activerecord.backend.expression.objects import Table
from rhosocial.activerecord.backend.expression.query_parts.query_parts import NullsOrder, SortDirection

from .conftest import TABLE


def _seed(row_class):
    # Three rows: one NULL score and two non-NULL scores, plus a name tiebreaker.
    for name, score in [("b", None), ("a", 1), ("c", 2)]:
        row = row_class(name=name, score=score)
        row.save()


def _scores(rows):
    return [row.score for row in rows]


def _is_null_first(direction: SortDirection, dialect) -> bool:
    # Exercise both enum and string forms of the direction.
    assert dialect.default_nulls_order(direction.value) == dialect.default_nulls_order(direction)
    return dialect.default_nulls_order(direction) == NullsOrder.FIRST


def test_default_null_ordering_matches_dialect(row_class):
    _seed(row_class)
    dialect = row_class.backend().dialect

    for direction in (SortDirection.ASC, SortDirection.DESC):
        rows = row_class.query().order_by((row_class.c.score, direction.value), (row_class.c.name, "asc")).all()
        scores = _scores(rows)
        if _is_null_first(direction, dialect):
            assert scores[0] is None
            assert scores[1:] == sorted([s for s in scores[1:] if s is not None], reverse=(direction == SortDirection.DESC))
        else:
            assert scores[-1] is None
            assert scores[:-1] == sorted([s for s in scores[:-1] if s is not None], reverse=(direction == SortDirection.DESC))


def test_explicit_nulls_first_and_last(row_class):
    _seed(row_class)
    dialect = row_class.backend().dialect

    def run(direction, nulls):
        return row_class.query().order_by((row_class.c.score, direction, nulls), (row_class.c.name, "asc")).all()

    if not dialect.supports_nulls_first_last():
        with pytest.raises(UnsupportedFeatureError):
            run("asc", "first")
        return

    for direction in ("asc", "desc"):
        first = _scores(run(direction, "first"))
        last = _scores(run(direction, "last"))
        assert first[0] is None
        assert last[-1] is None
        non_null = [1, 2] if direction == "asc" else [2, 1]
        assert [s for s in first if s is not None] == non_null
        assert [s for s in last if s is not None] == non_null


def test_expression_path_nulls_ordering(row_class):
    _seed(row_class)
    dialect = row_class.backend().dialect

    col = Column(dialect, "score")
    name_col = Column(dialect, "name")
    table = Table(dialect, TABLE)

    def run(nulls):
        stmt = QueryStatement(
            dialect,
            select=[Column(dialect, "name"), col],
            from_=table,
            order_by=OrderByClause(dialect, [OrderByItem(dialect, col, "asc", nulls), OrderByItem(dialect, name_col, "asc")]),
        )
        sql, params = stmt.to_sql()
        # Negative assertion: native syntax only, never emulated.
        assert "CASE" not in sql.upper()
        assert "IS NULL" not in sql.upper() or nulls is None
        result = row_class.backend().execute(sql, params)
        return [row["score"] for row in result.data]

    if not dialect.supports_nulls_first_last():
        with pytest.raises(UnsupportedFeatureError):
            run("first")
        return

    assert run("first")[0] is None
    assert run("last")[-1] is None