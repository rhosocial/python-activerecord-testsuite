# src/rhosocial/activerecord/testsuite/feature/ddl/reshape/test_table_reshape_native.py
"""The native rebuild route, where a backend offers it.

Only backends whose own test tree bridges this module run it: a backend that
has no native route does not collect the file at all, rather than skipping it.
The request asks for ``ReshapeStrategy.NATIVE``; the assertions require the
answer to have actually taken that route.
"""

from rhosocial.activerecord.migration.reshape import (
    ReshapeExecutor,
    ReshapePhase,
    ReshapePhaseStatus,
)
from rhosocial.activerecord.testsuite.feature.ddl.reshape.support import (
    create_source_table,
    drop_tables,
    ids,
    insert_rows,
    native_request,
    table_exists,
)


def test_native_reshape_rewrites_the_table_in_place(database):
    backend = database
    create_source_table(backend, "reshape_native")
    insert_rows(backend, "reshape_native", [(1, "a"), (2, "b"), (3, "c")])
    try:
        request = native_request(
            backend.dialect, "reshape_native", "reshape_native__backup"
        )
        result = ReshapeExecutor(backend, drop_backups=True).reshape(request)

        assert result.completed
        phases = {phase.phase: phase for phase in result.phases}
        assert phases[ReshapePhase.NATIVE_REBUILD].status is ReshapePhaseStatus.COMPLETED
        assert phases[ReshapePhase.COPY].status is ReshapePhaseStatus.SKIPPED
        assert ids(backend, "reshape_native") == [1, 2, 3]
        assert not table_exists(backend, "reshape_native__staging")
    finally:
        drop_tables(
            backend,
            "reshape_native",
            "reshape_native__staging",
            "reshape_native__backup",
        )
