# src/rhosocial/activerecord/testsuite/feature/backend/suggestion/column_types/conftest.py
"""Environment fixture for the column-type contract."""

import pytest

from rhosocial.activerecord.testsuite.feature.backend.suggestion.conftest import *  # noqa: F401,F403


@pytest.fixture
def column_types_dialect(dialect):
    """The dialect that answers the column-type contract."""
    return dialect
