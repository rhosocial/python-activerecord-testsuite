# src/rhosocial/activerecord/testsuite/feature/cli/utils.py
"""Helpers for invoking the CLI in-process."""

import asyncio
import io
from contextlib import redirect_stderr, redirect_stdout

import pytest
from rhosocial.activerecord.backend.dialect.protocols import CTESupport, SetOperationSupport
from rhosocial.activerecord.cli import main


def supports_basic_cte(model) -> bool:
    """Whether the configured model's dialect supports basic CTEs.

    CLI contract tests cannot use the ``requires_protocol`` marker: its
    fixture lives under ``feature/query`` and looks only at query fixtures,
    not at ``cli_models``.
    """
    dialect = model.backend().dialect
    return isinstance(dialect, CTESupport) and dialect.supports_basic_cte()


def supports_set_operation(model, probe_name: str) -> bool:
    """Whether the configured model's dialect supports a set operation.

    ``probe_name`` names one of the ``SetOperationSupport`` probes.  Every
    dialect includes the set-operation mixin, so ``isinstance`` alone is not
    a sufficient gate -- the specific probe must be called.  Capability
    answers are version-dependent for several backends.
    """
    dialect = model.backend().dialect
    return isinstance(dialect, SetOperationSupport) and getattr(dialect, probe_name)()


def run_cli(argv):
    """Run the CLI and return ``(exit_code, stdout, stderr)``."""
    out, err = io.StringIO(), io.StringIO()
    code = 0
    with redirect_stdout(out), redirect_stderr(err):
        try:
            code = main(argv)
        except SystemExit as exc:
            code = exc.code if exc.code is not None else 0
    return code, out.getvalue(), err.getvalue()


async def run_cli_async(argv):
    """Run the CLI in a worker thread so its own ``asyncio.run`` can start.

    ``main()`` is a process entry point and owns its event loop.  A testsuite
    async test already runs inside one, so invoking ``main()`` directly would
    raise ``asyncio.run() cannot be called from a running event loop``.
    """
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(None, run_cli, argv)


#: The partition intents and the per-intent words each one needs beyond the
#: shared ``--strategy``.  One table serves the sync and the async contract
#: alike; the parser shapes themselves belong to core and are not restated
#: here -- the contract checks the answers, not the flag spellings.
PARTITION_INTENTS = (
    ("build", ("--key", "created_day")),
    ("add", ("--definition", "PARTITION p_next VALUES LESS THAN (10)")),
    ("drop", ("--name", "p0")),
    ("split", ("--source", "p0")),
    ("merge", ("--source", "p0")),
    ("retention", ("--cutoff", "2026-01-01")),
    ("table_alter", ("--mode", "remove")),
    ("table_drop", ()),
)

#: The intents whose execution changes partitioning that already exists.  The
#: CLI carries the confirmation flag on exactly these; the contract names the
#: set itself so it never has to read a private core name to know where the
#: live path begins, and stays off that path for every other intent.
PARTITION_DESTRUCTIVE = frozenset(
    {"drop", "split", "merge", "retention", "table_alter", "table_drop"}
)


def partition_capability_of(model):
    """The dialect's partition capability word, or ``None`` if core cannot say.

    ``None`` means the installed core predates the capability switches, which
    is a different thing from a capability of ``unsupported``.
    """
    try:
        from rhosocial.activerecord.backend.dialect.partition_capability import (
            resolve_partition_capability,
        )
    except ImportError:  # pragma: no cover - core predates the switches
        return None
    return str(resolve_partition_capability(model.backend().dialect))


def require_native_partition_capability(model) -> None:
    """Skip unless the dialect natively manages partitioning.

    The maintenance verbs are meaningful where the engine renders partition
    DDL the caller can address.  Where the engine manages partitioning itself,
    or has none, every intent answers with a report and nothing runs -- the
    command's existence assertion does not apply there, so the tests skip
    rather than fail.
    """
    capability = partition_capability_of(model)
    if capability is None:
        pytest.skip("core does not report a partition capability for this dialect")
    if capability != "native":
        pytest.skip("partition capability is %s" % capability)


def partition_intent_argv(intent, model_ref, dry_run=False, extra=()):
    """The CLI arguments for one partition intent, dry run by default.

    ``RANGE`` is core's own vocabulary, so the word parses on every dialect;
    one that words its schemes differently answers with a refusal report,
    which is a valid answer this contract accepts.
    """
    words = dict(PARTITION_INTENTS)[intent]
    argv = ["partition", intent, "--strategy", "RANGE", "--model", model_ref]
    argv.extend(words)
    if dry_run:
        argv.append("--dry-run")
    argv.extend(extra)
    return argv
