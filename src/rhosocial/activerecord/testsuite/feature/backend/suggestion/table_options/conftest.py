# src/rhosocial/activerecord/testsuite/feature/backend/suggestion/table_options/conftest.py
"""Environment fixture for the CREATE TABLE option contracts."""

import pytest

from rhosocial.activerecord.testsuite.feature.backend.suggestion.conftest import *  # noqa: F401,F403


@pytest.fixture
def table_options_dialect(dialect):
    """The dialect that answers the layout/storage-engine/encoding contracts."""
    return dialect
