# src/rhosocial/activerecord/testsuite/feature/ddl/reshape/test_table_reshape.py
"""Real shadow reshapes against the configured backend (sync).

Each test owns its tables and drops them afterwards; the shared database is
only the common namespace.  The assertions are rows and names, never the
backend's SQL spelling.
"""

from rhosocial.activerecord.migration.reshape import ReshapeExecutor
from rhosocial.activerecord.testsuite.feature.ddl.reshape.support import (
    create_source_table,
    drop_tables,
    fetch,
    ids,
    insert_rows,
    merge_request,
    reshape_request,
    split_request,
    table_exists,
)


def test_reshape_adds_a_column_and_keeps_every_row(database):
    backend = database
    create_source_table(backend, "reshape_shape")
    insert_rows(backend, "reshape_shape", [(1, "a"), (2, "b"), (3, "c"), (4, "d"), (5, "e")])
    try:
        request = reshape_request(
            backend.dialect,
            "reshape_shape",
            "reshape_shape__staging",
            "reshape_shape__backup",
        )
        result = ReshapeExecutor(backend, batch_size=2, drop_backups=True).reshape(request)

        assert result.completed
        rows = fetch(backend, "SELECT id, code, note FROM reshape_shape ORDER BY id")
        assert [(row["id"], row["code"]) for row in rows] == [
            (1, "a"),
            (2, "b"),
            (3, "c"),
            (4, "d"),
            (5, "e"),
        ]
        assert all(row["note"] is None for row in rows)
        assert not table_exists(backend, "reshape_shape__staging")
        assert not table_exists(backend, "reshape_shape__backup")
    finally:
        drop_tables(
            backend,
            "reshape_shape",
            "reshape_shape__staging",
            "reshape_shape__backup",
        )


def test_split_copies_each_row_only_to_its_branch(database):
    backend = database
    create_source_table(backend, "reshape_split")
    insert_rows(backend, "reshape_split", [(1, "a"), (2, "b"), (3, "c"), (4, "d"), (5, "e")])
    try:
        request = split_request(
            backend.dialect,
            "reshape_split",
            ("reshape_split_a", "reshape_split_b"),
            ("reshape_split_a__staging", "reshape_split_b__staging"),
            "reshape_split__backup",
        )
        result = ReshapeExecutor(backend, batch_size=2, drop_backups=True).reshape(request)

        assert result.completed
        assert ids(backend, "reshape_split_a") == [1, 2]
        assert ids(backend, "reshape_split_b") == [3, 4, 5]
        assert not table_exists(backend, "reshape_split")
    finally:
        drop_tables(
            backend,
            "reshape_split",
            "reshape_split_a",
            "reshape_split_b",
            "reshape_split_a__staging",
            "reshape_split_b__staging",
            "reshape_split__backup",
        )


def test_merge_copies_every_source_into_one_table(database):
    backend = database
    create_source_table(backend, "reshape_merge_a")
    create_source_table(backend, "reshape_merge_b")
    insert_rows(backend, "reshape_merge_a", [(1, "a"), (2, "b")])
    insert_rows(backend, "reshape_merge_b", [(3, "c"), (4, "d")])
    try:
        request = merge_request(
            backend.dialect,
            ("reshape_merge_a", "reshape_merge_b"),
            "reshape_merged",
            "reshape_merged__staging",
            ("reshape_merge_a__backup", "reshape_merge_b__backup"),
        )
        result = ReshapeExecutor(backend, batch_size=2, drop_backups=True).reshape(request)

        assert result.completed
        assert ids(backend, "reshape_merged") == [1, 2, 3, 4]
        assert not table_exists(backend, "reshape_merge_a")
        assert not table_exists(backend, "reshape_merge_b")
    finally:
        drop_tables(
            backend,
            "reshape_merge_a",
            "reshape_merge_b",
            "reshape_merged",
            "reshape_merged__staging",
            "reshape_merge_a__backup",
            "reshape_merge_b__backup",
        )


def test_the_backup_survives_when_drop_backups_is_off(database):
    backend = database
    create_source_table(backend, "reshape_keep")
    insert_rows(backend, "reshape_keep", [(1, "a"), (2, "b")])
    try:
        request = reshape_request(
            backend.dialect,
            "reshape_keep",
            "reshape_keep__staging",
            "reshape_keep__backup",
        )
        result = ReshapeExecutor(backend, batch_size=2).reshape(request)

        assert result.completed
        assert table_exists(backend, "reshape_keep")
        assert table_exists(backend, "reshape_keep__backup")
    finally:
        drop_tables(
            backend,
            "reshape_keep",
            "reshape_keep__staging",
            "reshape_keep__backup",
        )
