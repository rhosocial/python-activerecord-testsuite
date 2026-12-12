# Contributing to rhosocial-activerecord-testsuite

`rhosocial-activerecord-testsuite` is the shared test contract for the
rhosocial-activerecord series. It is maintained by the rhosocial team, and
**we do not accept external pull requests** — neither code nor documentation.

Pull request creation is restricted by GitHub to repository collaborators
(`pull_request_creation_policy: collaborators_only`). Forking remains allowed
under the Apache License 2.0.

## Discussions first

Most proposals start in
[GitHub Discussions](https://github.com/rhosocial/python-activerecord-testsuite/discussions),
not in the issue tracker. Use Discussions to:

- propose a new shared test or a correction to an existing test;
- ask whether a failure is a testsuite defect or a backend defect;
- ask a usage question.

A maintainer moves a discussion into an issue when the item is confirmed and
actionable, or asks you to open an issue.

## Where to go

| You want to... | Where |
|---|---|
| Propose a new generic test, or a correction to an existing test | Start an **Ideas** discussion. |
| Report a suspected testsuite defect | Start a **General** discussion. |
| Report a confirmed testsuite defect | Open a **Testsuite Bug Report** in this repository. |
| Report a backend-specific defect | Open a bug report in that backend's repository. |
| Request a core feature or report a core defect | Open an issue in [`python-activerecord`](https://github.com/rhosocial/python-activerecord/issues). |
| Request a new database backend | Start an **Ideas & Feedback** discussion in [`python-activerecord`](https://github.com/rhosocial/python-activerecord/discussions). |
| Report a security vulnerability | Follow [SECURITY.md](SECURITY.md). Do **not** open a public issue or discussion. |
| Ask a usage question | Start a **Q&A** discussion. |

The full scope and routing rules are in [ISSUES.md](ISSUES.md).

All participation in this project is governed by the
[Code of Conduct](CODE_OF_CONDUCT.md).

## Pull requests

- External pull requests are not accepted. GitHub will not let an account
  without write access create one.
- We do not review, merge, or endorse third-party forks. You are free to fork
  and modify the code under the Apache License 2.0, but a fork is an independent
  project.
- Code or patches pasted into an issue or discussion are treated as suggestions,
  not as contributions intended for inclusion.
- Members of the rhosocial organization with write access to the repository
  follow the normal internal branch/PR workflow. See the core
  [`.claude/version_control.md`](https://github.com/rhosocial/python-activerecord/blob/main/.claude/version_control.md)
  and
  [`.claude/testing.md`](https://github.com/rhosocial/python-activerecord/blob/main/.claude/testing.md).

## Test case gate

New and adjusted tests must pass on all ten backend implementations:

SQLite (built into the core), MySQL, PostgreSQL, MariaDB, SQL Server, Oracle,
Snowflake, ClickHouse, BigQuery, and Firebird.

They must not use `pytest.skip`, capability-based skip mechanisms, or `xfail`.
A test that only applies to a subset of backends belongs in the backend's own
test suite, not here.

## Before you open an issue

1. Confirm the item is actionable: a confirmed testsuite defect, or an accepted
   test-case proposal.
2. Search existing issues and discussions.
3. Reproduce with the current testsuite release branch and a supported backend.
4. Provide the exact command, test path, and environment.
5. Link the discussion where the item was confirmed, or write
   `maintainer-created`.
6. Remove credentials, tokens, and other secrets.
7. Use English, or include an English translation.

## What happens after you file

Issues are triaged on a best-effort basis. We may ask for more information,
transfer the issue, convert it back to a discussion, or close it as out of
scope. There is no service-level agreement, and opening an issue does not
guarantee that a change will be made.

## Security

Please report security vulnerabilities privately through the repository's
**Security** tab. See [SECURITY.md](SECURITY.md) for details. Never include
exploit details in a public issue or discussion.

## Supporting the project

- Star the repositories.
- Report reproducible defects and well-scoped test-case proposals.
- Sponsor the project through
  [GitHub Sponsors](https://github.com/sponsors/rhosocial) or
  [Open Collective](https://opencollective.com/rhosocial-activerecord).

Thank you for respecting the project's contribution model.
