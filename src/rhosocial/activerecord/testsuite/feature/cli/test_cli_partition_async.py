# src/rhosocial/activerecord/testsuite/feature/cli/test_cli_partition_async.py
"""CLI partition contract tests (asynchronous).

The async twin of the sync contract: same assertions, awaited.  The intents,
the capability gate and the confirmation gate are one implementation shared by
both directions, so a difference here is the bug this file exists to catch.
"""

import json

import pytest

from .utils import (
    PARTITION_DESTRUCTIVE,
    PARTITION_INTENTS,
    partition_intent_argv,
    require_native_partition_capability,
    run_cli_async,
)


async def _dry_run_payload(models, intent):
    """Run one intent as a dry run and return its JSON payload."""
    code, out, err = await run_cli_async(
        partition_intent_argv(intent, models.model, dry_run=True) + ["-o", "json"]
    )
    assert code == 0, err
    return json.loads(out)


class TestAsyncCLIPartition:
    async def test_command_offers_every_intent(self, async_cli_models):
        require_native_partition_capability(async_cli_models.module.User)
        code, out, err = await run_cli_async(["partition", "--help"])
        assert code == 0, err
        for intent, _words in PARTITION_INTENTS:
            assert intent in out

    async def test_dry_run_reports_each_intent_and_writes_nothing(self, async_cli_models):
        require_native_partition_capability(async_cli_models.module.User)
        for intent, _words in PARTITION_INTENTS:
            payload = await _dry_run_payload(async_cli_models, intent)
            assert payload["command"] == "partition"
            assert payload["intent"] == intent
            assert payload["capability"] == "native"
            # The dry run renders; nothing is written.  The count is the
            # contract: an applied statement would mean the flag was ignored.
            assert payload["applied"] == 0
            assert payload["report"]
            assert isinstance(payload["statements"], list)

    async def test_a_refusal_invents_no_statement(self, async_cli_models):
        require_native_partition_capability(async_cli_models.module.User)
        for intent, _words in PARTITION_INTENTS:
            payload = await _dry_run_payload(async_cli_models, intent)
            if payload["state"] == "actions":
                continue
            # A refusal is the report and its alternatives; the rendered
            # statement list stays empty, so nothing was fabricated.
            assert payload["statements"] == [], intent

    async def test_destructive_live_run_stops_for_confirmation(self, async_cli_models):
        require_native_partition_capability(async_cli_models.module.User)
        actionable = [
            intent
            for intent, _words in PARTITION_INTENTS
            if intent in PARTITION_DESTRUCTIVE
            and (await _dry_run_payload(async_cli_models, intent))["state"] == "actions"
        ]
        if not actionable:
            pytest.skip("no destructive intent is actionable on this dialect")
        for intent in actionable:
            # Live, no --yes: the plan is answered, then the run stops before
            # any statement is sent.  A zero exit would mean the gate moved.
            code, _out, err = await run_cli_async(
                partition_intent_argv(intent, async_cli_models.model)
            )
            assert code != 0, "%s ran without confirmation" % intent
            assert err, "%s refused without saying why" % intent
