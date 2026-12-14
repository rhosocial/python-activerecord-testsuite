# CREATE TABLE suggestion contract

One operation, one request class, one protocol, one method, one value class.
The backend either implements `CreateTableSuggestionSupport` or it does not:
absence is a **structural skip**, never an `absent` value.

| Piece | Name |
|---|---|
| Request | `CreateTableRequest` |
| Protocol | `CreateTableSuggestionSupport` |
| Method | `suggest_create_table` |
| Value | `CreateTableSuggestion` |
| Resolution | `resolve_table_suggestion` |

| ID | Assertion |
|----|-----------|
| C0 | the protocol has exactly one method, taking `CreateTableRequest` and returning `CreateTableSuggestion` |
| C1 | the value is a frozen dataclass; `step_statements` is derived from `steps` |
| C2 | `valued` carries statements; `absorbed`/`absent` carry none; `refused` is `absent` with a typed alternative and a reason |
| C3 | an implemented answer reports every property in `request.requested` |
| C4 | protocol present -> `implemented=True` and the answer is a `CreateTableSuggestion`; protocol missing -> `implemented=False` |
| C5 | a failure policy is `atomic` only when the backend promises transactional DDL; a non-transactional multi-step chain is `stop_and_report` with the three advisories |
| C6 | the request accepts only its declared properties and rejects a bare table name |

`test_create_table_contract.py` checks the shared shape with a stub dialect;
`test_create_table_answers.py` checks this backend's answer consistency;
`test_create_table_layout_contract.py` checks the layout decision point's
protocol presence, answer shape, refusal shape and structural skip.
