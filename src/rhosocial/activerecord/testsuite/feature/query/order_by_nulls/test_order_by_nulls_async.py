# src/rhosocial/activerecord/testsuite/feature/query/order_by_nulls/test_order_by_nulls_async.py
"""Async twin of the ORDER BY NULLS ordering contract."""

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


async def _seed(row_class):
    for name, score in [("b", None), ("a", 1), ("c", 2)]:
        row = row_class(name=name, score=score)
        await row.save()


def _scores(rows):
    return [row.score for row in rows]


def _is_null_first(direction: SortDirection, dialect) -> bool:
    return dialect.default_nulls_order(direction) == NullsOrder.FIRST


async def test_default_null_ordering_matches_dialect(async_row_class):
    await _seed(async_row_class)
    dialect = async_row_class.backend().dialect

    for direction in (SortDirection.ASC, SortDirection.DESC):
        rows = await async_row_class.query().order_by(
            (async_row_class.c.score, direction.value), (async_row_class.c.name, "asc")
        ).all()
        scores = _scores(rows)
        if _is_null_first(direction, dialect):
            assert scores[0] is None
            assert scores[1:] == sorted([s for s in scores[1:] if s is not None], reverse=(direction == SortDirection.DESC))
        else:
            assert scores[-1] is None
            assert scores[:-1] == sorted([s for s in scores[:-1] if s is not None], reverse=(direction == SortDirection.DESC))


async def test_explicit_nulls_first_and_last(async_row_class):
    await _seed(async_row_class)
    dialect = async_row_class.backend().dialect

    async def run(direction, nulls):
        return await async_row_class.query().order_by(
            (async_row_class.c.score, direction, nulls), (async_row_class.c.name, "asc")
        ).all()

    if not dialect.supports_nulls_first_last():
        with pytest.raises(UnsupportedFeatureError):
            await run("asc", "first")
        return

    for direction in ("asc", "desc"):
        first = _scores(await run(direction, "first"))
        last = _scores(await run(direction, "last"))
        assert first[0] is None
        assert last[-1] is None
        non_null = [1, 2] if direction == "asc" else [2, 1]
        assert [s for s in first if s is not None] == non_null
        assert [s for s in last if s is not None] == non_null


async def test_expression_path_nulls_ordering(async_row_class):
    await _seed(async_row_class)
    dialect = async_row_class.backend().dialect

    col = Column(dialect, "score")
    name_col = Column(dialect, "name")
    table = Table(dialect, TABLE)

    async def run(nulls):
        stmt = QueryStatement(
            dialect,
            select=[Column(dialect, "name"), col],
            from_=table,
            order_by=OrderByClause(dialect, [OrderByItem(dialect, col, "asc", nulls), OrderByItem(dialect, name_col, "asc")]),
        )
        sql, params = stmt.to_sql()
        assert "CASE" not in sql.upper()
        assert "IS NULL" not in sql.upper() or nulls is None
        result = await async_row_class.backend().execute(sql, params)
        return [row["score"] for row in result.data]

    if not dialect.supports_nulls_first_last():
        with pytest.raises(UnsupportedFeatureError):
            await run("first")
        return

    assert (await run("first"))[0] is None
    assert (await run("last"))[-1] is None