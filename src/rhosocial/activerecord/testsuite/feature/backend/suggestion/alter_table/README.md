# ALTER TABLE operation tests

Each ALTER intent is its own decision point: one operation, one request class,
one protocol, one method and one value class. A backend implements only the
operations it truly provides; the rest stay structurally skipped
(`implemented=False`), which is not an `absent` value.

The shared schema lives in core (`backend.suggestion`):

- `AlterTableOperation` names the 20 intents;
- `AlterRequestBase` plus one `Alter<Operation>Request` per intent;
- `Alter<Operation>SuggestionSupport` is the per-operation protocol;
- `Alter<Operation>Suggestion` is the per-operation value, sharing
  `AlterSuggestionBase`'s shape (`steps`, derived `statements`,
  `alternatives`, `fallbacks`, `reason`, `property_reports`,
  `failure_policy`, `advisories`, `requires_data`, `rebuild`);
- `resolve_alter_suggestion` maps a request class to its protocol and answer.

## The contract

| ID | Assertion |
|----|-----------|
| C0 | every `AlterTableOperation` has exactly one request, protocol, `suggest_alter_<op>` method and value class |
| C1 | every value is a frozen dataclass with exactly the shared fields; `statements` is a property |
| C2 | `valued` carries a complete chain; non-valued carries no statement; `refused` is `absent` with a typed alternative or fallback and a reason |
| C3 | an implemented answer reports every property in `request.requested` |
| C4 | protocol present -> `implemented=True` and the answer is the operation's value; protocol missing -> `implemented=False`, `answer=None` |
| C5 | the same request yields the same answer twice |

## What is checked

| File | Question |
|------|----------|
| `test_operation_contract.py` | does the shared schema have the contract's shape (C0-C2, C4) with a stub dialect? |
| `test_operation_matrix.py` | is this backend's content one of the reportable kinds, consistently, and does every operation resolve to its own protocol and value class (C3-C5)? |
