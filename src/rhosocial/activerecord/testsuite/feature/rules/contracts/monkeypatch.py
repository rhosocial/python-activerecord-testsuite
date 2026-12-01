# src/rhosocial/activerecord/testsuite/feature/rules/contracts/monkeypatch.py
"""Validation is checked with real expressions, never with monkeypatch.

A `validate_*` method answers a question about a real expression instance:
which capability the dialect declares, which option the node carries, whether
a name is legal. Swapping that answer with ``monkeypatch.setattr`` (or assigning
a method on the dialect) tests the test's own stub, not the framework's
contract, and hides the exact reachability problem it pretends to solve.

When a branch is unreachable with real inputs, that is a signal the validator
or its capability answer is wrong — not a reason to patch it. The rule reads the
AST of the repository's tests and reports two spellings of a patch: the pytest
``monkeypatch``/``mock.patch`` calls targeting a capability or validator, and
direct attribute assignment to one. Other monkeypatch uses (DB connections,
clock, filesystem) are out of scope and are not reported.
"""

#: Rules this module asserts. See ``rule_ids.py`` for what each claims,
#: which language facts it depends on, and where it is enforced.
from __future__ import annotations
RULE_IDS = ("SRC-04",)



import ast
from pathlib import Path
from typing import List

#: Only these names count as validation answers. Patching anything else is a
#: legitimate test double, not a shortcut around a real expression check.
_CAPABILITY_PREFIX = "supports_"
_VALIDATOR_PREFIX = "validate_"


def _is_validation_name(name: str) -> bool:
    return name.startswith(_CAPABILITY_PREFIX) or name.startswith(_VALIDATOR_PREFIX)


def _target_name(node: ast.AST) -> str:
    """The attribute name an assignment writes, or '' when not an attribute."""
    # Only attribute assignment counts; a bare local like ``supports_names = [...]``
    # is an ordinary variable, not a patched dialect capability.
    if isinstance(node, ast.Attribute):
        return node.attr
    return ""


def _is_dialect_owner(node: ast.Attribute) -> bool:
    """Whether ``node.value`` names a dialect (not an arbitrary object)."""
    v = node.value
    if isinstance(v, ast.Name):
        return v.id in ("dialect", "self")
    if isinstance(v, ast.Call):
        f = v.func
        if isinstance(f, ast.Name):
            return f.id.endswith("Dialect")
        if isinstance(f, ast.Attribute):
            return f.attr.endswith("Dialect")
    return False


def monkeypatch_offenders(root: Path) -> List[str]:
    """Report patch-based validation under *root* (a repository root)."""
    found: List[str] = []
    tests = root / "tests"
    if not tests.is_dir():
        return found
    for path in sorted(tests.rglob("test_*.py")):
        if "__pycache__" in path.parts:
            continue
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except (SyntaxError, UnicodeDecodeError):
            continue
        for node in ast.walk(tree):
            hit = None
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                method = node.func.attr
                owner = node.func.value
                owner_name = owner.id if isinstance(owner, ast.Name) else (
                    owner.attr if isinstance(owner, ast.Attribute) else ""
                )
                # monkeypatch.setattr(target, name, ...) / mock.patch(...)
                if method in ("setattr", "delitem") and owner_name == "monkeypatch":
                    if len(node.args) >= 2:
                        name = _target_name(node.args[1])
                    elif any(k.arg == "name" for k in node.keywords):
                        k = next(k for k in node.keywords if k.arg == "name")
                        name = _target_name(k.value)
                    else:
                        name = ""
                    if _is_validation_name(name):
                        hit = f"monkeypatch {name}"
                elif method == "patch" and owner_name in ("mock", "patch"):
                    target = node.args[0] if node.args else None
                    if isinstance(target, ast.Constant) and isinstance(target.value, str):
                        leaf = target.value.rsplit(".", 1)[-1]
                        if _is_validation_name(leaf):
                            hit = f"mock.patch {leaf}"
            elif isinstance(node, ast.Assign):
                for t in node.targets:
                    if isinstance(t, ast.Attribute) and _is_dialect_owner(t):
                        name = _target_name(t)
                        if _is_validation_name(name):
                            hit = f"assignment to {name}"
                            break
            if hit:
                found.append(f"{path.relative_to(root).as_posix()}:{node.lineno}: {hit}")
    return found


def test_validation_uses_real_expressions(request) -> None:
    """No monkeypatch in place of a real expression when checking validation."""
    root = Path(str(request.config.rootdir))
    offenders = monkeypatch_offenders(root)
    assert not offenders, "\n".join(offenders)
