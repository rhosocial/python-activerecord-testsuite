# src/rhosocial/activerecord/testsuite/feature/backend/suggestion/explain_format/conftest.py
"""Environment fixtures for the EXPLAIN-format suggestion contract.

Bridged from the suggestion tree so a backend's thin conftest can star-import
this family directly. Two hooks are added on top:

* ``explain_format_dialect`` -- the dialect that answers the contract. It
  defaults to the family's adapted ``dialect``; a backend (or core's Dummy
  test) may override it when no database is behind the dialect.
* ``explain_format_version_dialects`` -- the version matrix (C10). A backend
  that can build a dialect at a historical version contributes
  ``(label, dialect, expected formats)`` entries. The empty default means the
  backend's own version tests own the matrix, which is what a versionless
  contract can honestly check.
"""

import pytest

from rhosocial.activerecord.testsuite.feature.backend.suggestion.conftest import *  # noqa: F401,F403


@pytest.fixture
def explain_format_dialect(dialect):
    """The dialect that answers the EXPLAIN-format contract."""
    return dialect


@pytest.fixture
def explain_format_version_dialects():
    """``(label, dialect, expected formats)`` triples for the C10 matrix."""
    return ()
