# src/rhosocial/activerecord/testsuite/feature/cli/test_cli_partition.py
"""CLI partition contract tests (synchronous).

One copy for every backend, and what it asserts is derived from the dialect's
partition capability rather than from a backend list.  Where the engine
natively renders partition DDL the command is offered, every intent answers
through the shared report, a dry run renders the plan and writes nothing, and
a destructive intent still stops for confirmation before anything live
happens.  Where the engine manages partitioning itself -- or has none -- the
maintenance verbs do not apply, so these tests skip instead of failing.

A word the engine cannot answer comes back as a report naming the refusal and
its alternatives; no path invents a statement the backend never declared.  The
flag spellings themselves are exercised once, in core's own CLI tests: this
contract checks the answers each dialect gives, not the parser shapes.
"""

import json

import pytest

from .utils import (
    PARTITION_DESTRUCTIVE,
    PARTITION_INTENTS,
    partition_intent_argv,
    require_native_partition_capability,
    run_cli,
)


def _dry_run_payload(models, intent):
    """Run one intent as a dry run and return its JSON payload."""
    code, out, err = run_cli(
        partition_intent_argv(intent, models.model, dry_run=True) + ["-o", "json"]
    )
    assert code == 0, err
    return json.loads(out)


class TestCLIPartition:
    def test_command_offers_every_intent(self, cli_models):
        require_native_partition_capability(cli_models.module.User)
        code, out, err = run_cli(["partition", "--help"])
        assert code == 0, err
        for intent, _words in PARTITION_INTENTS:
            assert intent in out

    def test_dry_run_reports_each_intent_and_writes_nothing(self, cli_models):
        require_native_partition_capability(cli_models.module.User)
        for intent, _words in PARTITION_INTENTS:
            payload = _dry_run_payload(cli_models, intent)
            assert payload["command"] == "partition"
            assert payload["intent"] == intent
            assert payload["capability"] == "native"
            # The dry run renders; nothing is written.  The count is the
            # contract: an applied statement would mean the flag was ignored.
            assert payload["applied"] == 0
            assert payload["report"]
            assert isinstance(payload["statements"], list)

    def test_a_refusal_invents_no_statement(self, cli_models):
        require_native_partition_capability(cli_models.module.User)
        for intent, _words in PARTITION_INTENTS:
            payload = _dry_run_payload(cli_models, intent)
            if payload["state"] == "actions":
                continue
            # A refusal is the report and its alternatives; the rendered
            # statement list stays empty, so nothing was fabricated.
            assert payload["statements"] == [], intent

    def test_destructive_live_run_stops_for_confirmation(self, cli_models):
        require_native_partition_capability(cli_models.module.User)
        actionable = [
            intent
            for intent, _words in PARTITION_INTENTS
            if intent in PARTITION_DESTRUCTIVE
            and _dry_run_payload(cli_models, intent)["state"] == "actions"
        ]
        if not actionable:
            pytest.skip("no destructive intent is actionable on this dialect")
        for intent in actionable:
            # Live, no --yes: the plan is answered, then the run stops before
            # any statement is sent.  A zero exit would mean the gate moved.
            code, _out, err = run_cli(partition_intent_argv(intent, cli_models.model))
            assert code != 0, "%s ran without confirmation" % intent
            assert err, "%s refused without saying why" % intent
