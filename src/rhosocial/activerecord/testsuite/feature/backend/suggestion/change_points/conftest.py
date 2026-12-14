# src/rhosocial/activerecord/testsuite/feature/backend/suggestion/change_points/conftest.py
"""Environment fixture for the change-point contracts."""

import pytest

from rhosocial.activerecord.testsuite.feature.backend.suggestion.conftest import *  # noqa: F401,F403


@pytest.fixture
def change_point_dialect(dialect):
    """The dialect that answers the change-point contracts."""
    return dialect
