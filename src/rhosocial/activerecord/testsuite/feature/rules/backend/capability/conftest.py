# src/rhosocial/activerecord/testsuite/feature/rules/backend/capability/conftest.py
"""The default subject for collecting the gate contract on its own.

Every backend imports the test functions in ``contracts.capability`` unchanged
and supplies the subject that describes its own namespace. This fixture is for
the one case where that package is collected directly: the shared layer's
generic backend is the subject, because it is the only tree this suite can
describe without a caller supplying one.
"""

from __future__ import annotations

import importlib
from pathlib import Path

import pytest

from rhosocial.activerecord.testsuite.feature.rules.contracts.subject import (
    ExpressionSubject,
    Root,
)


def _backend_root() -> Path:
    package = importlib.import_module("rhosocial.activerecord.backend")
    for candidate in vars(package).get("__path__", ()):
        path = Path(candidate).resolve()
        if path.is_dir():
            return path
    raise AssertionError("the installed backend package exposes no directory")


@pytest.fixture
def subject() -> ExpressionSubject:
    """The shared layer, with its implementation extension point excluded."""
    root = _backend_root()
    return ExpressionSubject(
        label="shared",
        roots=(Root("shared", root, "rhosocial.activerecord.backend"),),
        excluded_dirs=("impl",),
        open_package_root=root / "impl",
    )
