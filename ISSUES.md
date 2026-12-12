# Issue Policy

This document defines what can be reported in
`python-activerecord-testsuite` and where. The same policy applies across the
rhosocial-activerecord series; each repository carries its own copy with
repository-specific routing.

## Discussions first

The issue tracker is for confirmed, actionable work. Start with
[Discussions](https://github.com/rhosocial/python-activerecord-testsuite/discussions):

- test-case proposals → **Ideas**;
- suspected testsuite defects → **General**;
- usage questions → **Q&A**.

A maintainer converts a discussion into an issue when the item is confirmed, or
asks the reporter to open one. An issue that turns out to be premature may be
converted back to a discussion. Security reports never go through Discussions.

## Accepted categories

| Category | Starts in | Becomes an issue when |
|---|---|---|
| Testsuite bug | **General** discussion if suspected; **Testsuite Bug Report** directly if already reproducible | reproduced |
| Test case request | **Ideas** discussion | accepted, with a 10/10 matrix |
| Backend bug | the backend repository | never here |
| Core bug or feature request | [`python-activerecord`](https://github.com/rhosocial/python-activerecord) | never here |
| New backend request | core **Ideas & Feedback** discussion | never here |
| Security vulnerability | private advisory | never public |

## Testsuite bugs

Report a defect in the testsuite itself, not in a backend. If it reproduces on
the current testsuite release branch, open a **Testsuite Bug Report** directly.
If you are not sure whether the problem is in the testsuite, start a **General**
discussion first. Include:

- testsuite version and core version;
- backend and driver versions;
- Python and operating system;
- the exact pytest command and test path;
- expected and actual behavior;
- the full traceback;
- whether the failure reproduces on the current testsuite release branch.

If a test fails only on one backend, it is usually a backend defect. If the
test's expectation is wrong, use a test case request instead.

## Test case requests

Test-case proposals start as an **Ideas** discussion. The testsuite is the shared
contract consumed by ten backend implementations:

SQLite (built into the core), MySQL, PostgreSQL, MariaDB, SQL Server, Oracle,
Snowflake, ClickHouse, BigQuery, and Firebird.

### The gate

A new or adjusted test must:

- pass on **all ten** backends;
- not use `pytest.skip`, capability-based skip mechanisms, or `xfail`;
- require no changes to the core framework or to the testsuite's own core
  machinery;
- be a generic contract, not a backend-specific behavior;
- include a reasoned expected-result matrix for all ten backends.

If a behavior is specific to one backend or a subset, it does not belong here.
Add it to that backend's own test suite instead. If a backend should support
the behavior but fails, that is a backend bug; the test cannot be accepted
until the backend is fixed.

This rule applies to new and adjusted tests. Existing tests that already use
capability-based skips are grandfathered; a separate cleanup may migrate them.

### What to include

A test-case proposal is discussed first. Once a maintainer accepts it and asks
for a formal request, the issue must include:

- the feature category and target test file;
- whether this is a new test or a change to an existing test;
- the observable behavior being specified;
- references: SQL standard, vendor documentation, RFC, or an existing API
  contract;
- why the behavior is generic across backends;
- why current coverage is insufficient, or why the current assertion is wrong;
- proposed fixtures, models, schema, and provider interface changes;
- the capability or protocol the test relies on, and confirmation that all ten
  backends satisfy it;
- the ten-backend matrix (all `pass`, with reasons);
- impact on existing tests, providers, and downstream version pins;
- the justification for adding or changing the contract.

### Verification

Maintainers verify the change by running the core/SQLite suite and all nine
backend repositories against the proposed testsuite ref. The issue is accepted
only when the ten-backend matrix is green. The testsuite is then released and
the backends update their pinned ref.

## Out of scope

- backend-specific tests and backend defects;
- core library defects and feature requests;
- new database backends;
- items that are still at the discussion stage;
- usage questions and installation help;
- code review, consulting, or patches;
- pull requests, including documentation pull requests;
- security vulnerabilities (use [SECURITY.md](SECURITY.md)).

## Before you submit

1. Confirm the item is confirmed and actionable.
2. Search existing issues and discussions.
3. Reproduce on the current testsuite release branch.
4. Use the matching form; blank issues are disabled.
5. Link the discussion where the item was confirmed, or write
   `maintainer-created`.
6. Remove credentials, tokens, and other secrets.
7. Use English, or include an English translation.

## Triage and outcomes

Issues are triaged on a best-effort basis. We may ask for more information,
transfer the issue, convert it back to a discussion, or close it as out of scope
or duplicate. There is no service-level agreement, and opening an issue does not
guarantee that a change will be made.

Closing an out-of-scope, duplicate, or unactionable issue is scope management,
not a Code of Conduct enforcement action. Conduct is governed separately by
[CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).

## Templates

- [Testsuite Bug Report](https://github.com/rhosocial/python-activerecord-testsuite/issues/new?template=01-bug.yml)
- [Test Case Request](https://github.com/rhosocial/python-activerecord-testsuite/issues/new?template=02-test-case.yml)
- [Ideas discussion](https://github.com/rhosocial/python-activerecord-testsuite/discussions/new?category=ideas)
- [General discussion](https://github.com/rhosocial/python-activerecord-testsuite/discussions/new?category=general)
- [Q&A discussion](https://github.com/rhosocial/python-activerecord-testsuite/discussions/new?category=q-a)
