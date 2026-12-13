# src/rhosocial/activerecord/testsuite/feature/ddl/reshape/test_table_reshape_dependents.py
"""Rebuilding a dependent view around the swap, where a backend offers it.

A backend bridges this module only when its reshape answer can actually drop
and recreate a dependent object; a backend that blocks dependents does not
collect it.
"""

from rhosocial.activerecord.migration.reshape import (
    ReshapeExecutor,
    ReshapePhase,
    ReshapePhaseStatus,
)
from rhosocial.activerecord.testsuite.feature.ddl.reshape.support import (
    create_source_table,
    create_view,
    dependents_request,
    drop_tables,
    drop_views,
    fetch,
    ids,
    insert_rows,
    view_query,
)


def test_a_dependent_view_is_dropped_before_the_swap_and_rebuilt_after(database):
    backend = database
    create_source_table(backend, "reshape_dep")
    insert_rows(backend, "reshape_dep", [(1, "a"), (2, "b")])
    query = view_query(backend.dialect, "reshape_dep", ("id", "code"))
    create_view(backend, "reshape_dep_view", query)
    try:
        request = dependents_request(
            backend.dialect,
            "reshape_dep",
            "reshape_dep__staging",
            "reshape_dep__backup",
            "reshape_dep_view",
            query,
        )
        result = ReshapeExecutor(backend, batch_size=2, drop_backups=True).reshape(request)

        assert result.completed
        assert ids(backend, "reshape_dep") == [1, 2]
        rows = fetch(backend, "SELECT id, code FROM reshape_dep_view ORDER BY id")
        assert [(row["id"], row["code"]) for row in rows] == [(1, "a"), (2, "b")]
        post = next(
            phase for phase in result.phases if phase.phase is ReshapePhase.POST_SWAP
        )
        assert post.status is ReshapePhaseStatus.COMPLETED
    finally:
        drop_views(backend, "reshape_dep_view")
        drop_tables(
            backend, "reshape_dep", "reshape_dep__staging", "reshape_dep__backup"
        )
