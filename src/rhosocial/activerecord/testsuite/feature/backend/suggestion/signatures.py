# src/rhosocial/activerecord/testsuite/feature/backend/suggestion/signatures.py
"""Version-independent signature inspection for the suggestion contracts."""

import inspect
import typing
from typing import Any


def signature_of(callable_: Any) -> inspect.Signature:
    """``inspect.signature`` with string annotations resolved on every version.

    ``eval_str=True`` only exists from Python 3.10; this resolves annotations
    through ``typing.get_type_hints`` instead.
    """
    signature = inspect.signature(callable_)
    hints = typing.get_type_hints(callable_)
    parameters = [
        parameter.replace(annotation=hints.get(name, parameter.annotation))
        for name, parameter in signature.parameters.items()
    ]
    return signature.replace(parameters=parameters)