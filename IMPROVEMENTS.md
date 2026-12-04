# Suggested quality improvements for the service team

## 1. Testability: give each test run its own tenant, or a reset endpoint
**Problem.** The API has no delete and no reset. Every test run leaves tasks behind, so:
- a test can't assert an exact `totalCount` (the contract example `totalCount: 7` holds only on a fresh service)
- the page-walking tests get slower as data piles up (visible in `reports/summary.md`: run 3 is slower than run 1)
- two CI pipelines that share an environment can see each other's data

**Suggestion.** In non-production environments, add one of these:
- **a tenant per test run:** for example a `POST /test/tenants` that returns fresh tokens for an empty tenant. Isolation then comes for free, and runs can happen in parallel. This is the best option.
- **a seed/reset endpoint** that restores the documented seed data.

**Reason.** Exact-count and "empty state" tests become possible, runs stop interfering with each other, and the suite's speed stops depending on how many runs came before.

## 2. Contract clarity: publish the schema, and settle the error format
**Problem.** The written contract leaves out details a client needs, and part of it conflicts with standard GraphQL behaviour:
- **the error shape:** `data: null` against the spec's `{"task": null}` on nullable fields, and HTTP 200 against 400 for schema validation errors (FINDINGS F1, F2)
- **which code wins** when a request breaks two rules in `createTask`. `transitionTask` has an order of checks, `createTask` doesn't.
- **the `filter` fields**, and the exact enum spellings (FINDINGS F3)

**Suggestion.**
- Publish the GraphQL SDL as the source of truth, checked in and versioned.
- Add a short "errors" section: the HTTP status for each error class, the exact JSON shape, and the order of checks for **every** operation.
- Add a CI contract check that compares the service's introspection result with the published SDL.

**Reason.** Most of my 21 product-owner questions would have been answered by the schema plus one page on errors. A contract check turns schema drift into one clear failure, not dozens of confusing ones.

## 3. Observability: request ids in errors, and an audit trail for transitions
**Problem.** Every failure is HTTP 200, so the usual dashboards (rate of 4xx/5xx) show **nothing** when clients start getting FORBIDDEN or CONFLICT. When a transition is rejected, there's no way to tell which check rejected it, or who changed a task's state and when.

**Suggestion.**
- Add a `requestId` to `extensions` on every error, and log the same id on the server.
- Emit a metric per error `code` and operation, e.g. `graphql_errors_total{operation="transitionTask", code="CONFLICT"}`.
- Keep an audit record for each successful transition: task, event, caller, old state, new state, time. It could also be exposed as a read-only `history` field on `Task`.

**Reason.** A support ticket that quotes a request id can be traced in seconds. A spike in FORBIDDEN after a deploy shows up on a dashboard, not in a customer complaint. The audit trail also makes "who cancelled this?" answerable, which matters in a multi-tenant product.
