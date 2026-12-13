# src/rhosocial/activerecord/testsuite/feature/ddl/reshape/test_table_reshape_async.py
"""Real shadow reshapes against the configured backend (async).

Parity of the sync tests: same requests, same row assertions, driven through
``AsyncReshapeExecutor`` and an async backend on the same database.
"""

from rhosocial.activerecord.backend.expression import (
    DropTableStatement,
    InsertStatement,
    Parameter,
    ValuesSource,
)
from rhosocial.activerecord.backend.expression.objects import Table
from rhosocial.activerecord.migration.reshape import AsyncReshapeExecutor
from rhosocial.activerecord.testsuite.feature.ddl.reshape.support import (
    DDL,
    DML,
    DQL,
    declaration,
    merge_request,
    reshape_request,
    split_request,
)


async def _execute(backend, expression, options):
    sql, params = expression.to_sql()
    await backend.execute(sql, params, options=options)


async def _create_source(backend, name):
    await _execute(backend, declaration(backend.dialect, name), DDL)


async def _insert(backend, name, rows):
    dialect = backend.dialect
    for row in rows:
        await _execute(
            backend,
            InsertStatement(
                dialect,
                into=Table(dialect, name),
                source=ValuesSource(
                    dialect, [[Parameter(dialect, value) for value in row]]
                ),
                columns=["id", "code"],
            ),
            DML,
        )


async def _fetch(backend, sql):
    return (await backend.execute(sql, (), options=DQL)).data or []


async def _ids(backend, name):
    rows = await _fetch(backend, f"SELECT id FROM {name} ORDER BY id")
    return [row["id"] for row in rows]


async def _exists(backend, name):
    return await backend.introspector.table_exists(name)


async def _drop(backend, *names):
    dialect = backend.dialect
    for name in names:
        if await _exists(backend, name):
            await _execute(backend, DropTableStatement(dialect, Table(dialect, name)), DDL)


async def test_async_reshape_adds_a_column_and_keeps_every_row(async_database):
    backend = async_database
    await _create_source(backend, "reshape_async_shape")
    await _insert(
        backend, "reshape_async_shape", [(1, "a"), (2, "b"), (3, "c"), (4, "d"), (5, "e")]
    )
    try:
        request = reshape_request(
            backend.dialect,
            "reshape_async_shape",
            "reshape_async_shape__staging",
            "reshape_async_shape__backup",
        )
        result = await AsyncReshapeExecutor(
            backend, batch_size=2, drop_backups=True
        ).reshape(request)

        assert result.completed
        rows = await _fetch(
            backend, "SELECT id, code, note FROM reshape_async_shape ORDER BY id"
        )
        assert [(row["id"], row["code"]) for row in rows] == [
            (1, "a"),
            (2, "b"),
            (3, "c"),
            (4, "d"),
            (5, "e"),
        ]
        assert not await _exists(backend, "reshape_async_shape__staging")
        assert not await _exists(backend, "reshape_async_shape__backup")
    finally:
        await _drop(
            backend,
            "reshape_async_shape",
            "reshape_async_shape__staging",
            "reshape_async_shape__backup",
        )


async def test_async_split_copies_each_row_only_to_its_branch(async_database):
    backend = async_database
    await _create_source(backend, "reshape_async_split")
    await _insert(
        backend, "reshape_async_split", [(1, "a"), (2, "b"), (3, "c"), (4, "d"), (5, "e")]
    )
    try:
        request = split_request(
            backend.dialect,
            "reshape_async_split",
            ("reshape_async_split_a", "reshape_async_split_b"),
            (
                "reshape_async_split_a__staging",
                "reshape_async_split_b__staging",
            ),
            "reshape_async_split__backup",
        )
        result = await AsyncReshapeExecutor(
            backend, batch_size=2, drop_backups=True
        ).reshape(request)

        assert result.completed
        assert await _ids(backend, "reshape_async_split_a") == [1, 2]
        assert await _ids(backend, "reshape_async_split_b") == [3, 4, 5]
        assert not await _exists(backend, "reshape_async_split")
    finally:
        await _drop(
            backend,
            "reshape_async_split",
            "reshape_async_split_a",
            "reshape_async_split_b",
            "reshape_async_split_a__staging",
            "reshape_async_split_b__staging",
            "reshape_async_split__backup",
        )


async def test_async_merge_copies_every_source_into_one_table(async_database):
    backend = async_database
    await _create_source(backend, "reshape_async_merge_a")
    await _create_source(backend, "reshape_async_merge_b")
    await _insert(backend, "reshape_async_merge_a", [(1, "a"), (2, "b")])
    await _insert(backend, "reshape_async_merge_b", [(3, "c"), (4, "d")])
    try:
        request = merge_request(
            backend.dialect,
            ("reshape_async_merge_a", "reshape_async_merge_b"),
            "reshape_async_merged",
            "reshape_async_merged__staging",
            ("reshape_async_merge_a__backup", "reshape_async_merge_b__backup"),
        )
        result = await AsyncReshapeExecutor(
            backend, batch_size=2, drop_backups=True
        ).reshape(request)

        assert result.completed
        assert await _ids(backend, "reshape_async_merged") == [1, 2, 3, 4]
        assert not await _exists(backend, "reshape_async_merge_a")
        assert not await _exists(backend, "reshape_async_merge_b")
    finally:
        await _drop(
            backend,
            "reshape_async_merge_a",
            "reshape_async_merge_b",
            "reshape_async_merged",
            "reshape_async_merged__staging",
            "reshape_async_merge_a__backup",
            "reshape_async_merge_b__backup",
        )
