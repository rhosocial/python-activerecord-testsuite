# DROP TABLE suggestion contract

One operation, one request class, one protocol, one method, one value class.
The backend either implements `DropTableSuggestionSupport` or it does not:
absence is a **structural skip**, never an `absent` value.

| Piece | Name |
|---|---|
| Request | `DropTableRequest` |
| Protocol | `DropTableSuggestionSupport` |
| Method | `suggest_drop_table` |
| Value | `DropTableSuggestion` |
| Resolution | `resolve_table_suggestion` |

| ID | Assertion |
|----|-----------|
| C0 | the protocol has exactly one method, taking `DropTableRequest` and returning `DropTableSuggestion` |
| C1 | the value is a frozen dataclass; `step_statements` is derived from `steps` |
| C2 | `valued` carries statements; `absorbed`/`absent` carry none; `refused` is `absent` with a typed alternative and a reason |
| C3 | an implemented answer reports every property in `request.requested` |
| C4 | protocol present -> `implemented=True` and the answer is a `DropTableSuggestion`; protocol missing -> `implemented=False` |
| C5 | a failure policy is `atomic` only when the backend promises transactional DDL; a non-transactional multi-step chain is `stop_and_report` with the three advisories |
| C6 | the request rejects a bare table name and `cascade` together with `restrict` |

`test_drop_table_contract.py` checks the shared shape with a stub dialect;
`test_drop_table_answers.py` checks this backend's answer consistency.
