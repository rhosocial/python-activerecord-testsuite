# src/rhosocial/activerecord/testsuite/feature/backend/suggestion/test_environment.py
"""The environment chain every suggestion family imports.

A suggestion contract only needs an adapted dialect, but the fixture chain is
part of the shared tree: a backend bridges one family conftest and gets
``database_config`` / ``database`` / ``dialect`` (and the async variants).  This
module proves the chain resolves on the scenario before any family asserts
something about its answers.
"""

import pytest


def test_the_sync_dialect_is_adapted(dialect):
    assert dialect is not None
    assert dialect.version is not None


@pytest.mark.asyncio
async def test_the_async_dialect_is_adapted(async_dialect):
    assert async_dialect is not None
    assert async_dialect.version is not None
