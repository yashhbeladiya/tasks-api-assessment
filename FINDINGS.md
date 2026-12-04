# Findings

No real service was provided, so I couldn't test one for defects. This file has four parts:

1. **Contract problems:** places where the contract conflicts with standard GraphQL behaviour, or with itself. A real service is likely to "fail" here even if its developers followed common practice.
2. **Defects found in my own stub,** caught by the suite or by review during development. They show the kind of defect the suite catches.
3. **Questions for the product owner:** where the contract is silent.
4. **Assumptions in the stub,** and which test would expose a real service that behaves differently.

Severity scale: **High** means a security or data-integrity risk, or a wrong state. **Medium** means a client would break or misbehave. **Low** means it's cosmetic or has an easy workaround.

---

## 1. Contract problems

### F1. `"data": null` on every failure conflicts with how GraphQL reports field errors
- **Steps to reproduce** (against any spec-compliant GraphQL server):
  - token: `token-b-admin`
  - body: `{"query": "query($id: ID!) { task(id: $id) { id } }", "variables": {"id": "task-01"}}`
- **Expected (contract, Responses):** "A failure is `{ "data": null, "errors": [...] }`"
- **What a standard server returns:** `task` is a *nullable* field, so the GraphQL spec nulls only that field: `{"data": {"task": null}, "errors": [...]}`. For errors found before execution starts (an invalid enum, a missing variable), the spec says `data` should be **absent**, not null.
- **How the suite handles it:** `assert_error` requires the `data` key to be present and `null`, exactly as the contract says. A server that follows the spec defaults would fail every NOT_FOUND test on `task(id)`, and every schema-level BAD_REQUEST test. I checked this by making the stub answer `{"data": {"task": null}}`: 67 tests failed.
- **Severity: Medium.** Clients written against the contract (`if data is None`) will misread a spec-default response as a success with a missing task. One side has to change, and the contract should say which.

### F2. Invalid input caught by the schema may come back as HTTP 400, not 200
- **Steps:**
  - token: `token-a-admin`
  - body: `{"query": "mutation($i: CreateTaskInput!) { createTask(input: $i) { id } }", "variables": {"i": {"name": "x", "category": "FEATURE"}}}`
- **Expected (contract):** "HTTP 400: malformed JSON body. Everything else is HTTP 200", so this should be HTTP 200 with `code: BAD_REQUEST`.
- **Common practice:** the GraphQL-over-HTTP spec, and servers such as Apollo, return **HTTP 400** with codes like `BAD_USER_INPUT` or `GRAPHQL_VALIDATION_FAILED` when a request fails schema validation.
- **How the suite handles it:** the enum, missing-field and transition-input tests assert HTTP 200 + `BAD_REQUEST`, so a real service with those defaults would fail them. A stub mutation that returned 400 for errors failed 67 tests.
- **Severity: Medium.** It's the exact "REST habit" the assignment warns about, and the contract's wording leaves room to disagree. Worth confirming before any implementation starts.

### F3. Enum spelling is inconsistent
- **Where:** `Category`/`Priority`/`TaskEvent` use `UPPER_CASE` (`HIGH`, `SUBMIT_FOR_REVIEW`), while `TaskState` uses `PascalCase` (`InProgress`, `Canceled`).
- **Why it matters:** clients that guess the case get BAD_REQUEST (`test_invalid_enum_value_is_bad_request[lowercase-category]`), and code generators produce mixed styles.
- **Severity: Low.** It's cosmetic, but it's cheap to fix before the first release and expensive after.

### F4. The seed data has no timestamps or external references
- **Where:** the seed gives no `createdAt`, `updatedAt`, `closedAt` or `externalRefs`, yet the contract says list order is "`createdAt` ascending" and `closedAt` is set for `Done`/`Canceled`.
- **What I assumed:** times increase in the order listed. `closedAt` is set for task-04 (Done) and task-05 (Canceled) and null for the rest. `externalRefs` is `[]`.
- **Severity: Low.** The tests encode these assumptions (`test_closed_at_is_set_only_for_final_states`, `test_seed_tasks_come_first_in_seed_order`). A real seed with other values would show up as a clear failure, not a silent pass.

---

## 2. Defects found in my own stub during development

Each was caught by a test or by review, then fixed. They show what the suite is built to catch.

### D1. A token without the `Bearer ` prefix was accepted
- **Steps:** header `Authorization: token-a-admin` (no `Bearer `), body `{"query": "{ __typename }"}`
- **Expected (contract, Authentication):** `Authorization: Bearer <token>`, otherwise 401 ("missing or unknown token")
- **Actual (before the fix):** HTTP 200. `removeprefix("Bearer ")` leaves a string unchanged when the prefix is missing, so the bare token still matched.
- **Severity: High.** Authentication accepted a malformed credential. Caught by `test_missing_or_unknown_token_is_401[token-without-bearer-prefix]`, a case I added because "missing token" and "unknown token" alone wouldn't cover it. The first fix also broke every valid request (it stored the result of `startswith` as the token). The positive-control test `test_valid_request_is_200` caught that regression straight away.

### D2. `TaskState` values had the wrong case
- **Steps:** `task(id: "task-01") { state }` as `token-a-admin`
- **Expected (contract, Workflow table and seed):** `Open`
- **Actual (before the fix):** `OPEN`
- **Severity: Medium.** Every client comparing states would break. Caught by the strict model (`Literal["Open", ...]`) and the seed table in `test_task.py`.

### D3. Unexpected stub errors were reported as a contract code
- **Expected:** a crash inside a resolver shouldn't look like a valid contract answer.
- **Actual (first draft):** errors without a code were mapped to `NOT_FOUND`, so a bug in the stub could make a NOT_FOUND test pass.
- **Fix:** schema errors (no path) map to `BAD_REQUEST`. Errors raised during execution without a code map to `INTERNAL_SERVER_ERROR`, a code that is **not** in the contract, so a test can never expect it by accident.
- **Severity: Medium** for the stub's trustworthiness. A test that can't fail is worse than no test.

### D4. A gap in my own suite: `hasNextPage` on the exact last page
- Not a stub defect: a gap in the suite, found by mutation testing (see README, "How I know the tests can actually fail").
- **Bug put into the stub:** `hasNextPage: true` when the page ends exactly on the last task.
- **Result:** all 128 tests still passed. The page walk fetched one empty extra page and stopped, so nothing failed.
- **Fix:** I added `test_has_next_page_is_false_exactly_at_the_end`, which now fails on that bug.

### D5. Two runs on one machine could share a stub (found by the clean-clone check)
- **Steps:** start `./run_tests.sh` twice at the same moment on one machine (here: my clean-clone check from GitHub, plus a second run).
- **Expected:** each run tests its own fresh stub (task 3: "tests must be independent").
- **Actual (before the fix):** both runs used port 8001. Both busy-port checks passed at the same instant, one stub failed to bind, and that run's readiness poll was answered by the *other* run's stub. Each run then saw the other's tasks, and 2 pagination tests failed (`assert 143 == 134`: tasks walked against `totalCount`).
- **Severity: Medium** for CI. Two pipelines on a shared runner would get random failures that look like flaky tests, but the cause is the harness.
- **Fix:** each run picks a random free port, and after start-up the runner checks with `lsof` that the listening process is its own stub. Two simultaneous runs now both pass 129/129. The failing assertions themselves were correct, and they are what exposed the problem.

---

## 3. Questions for the product owner

**Authentication and HTTP**
1. When the token is missing **and** the body is malformed, which comes first, 401 or 400? *(The stub does 401 first: unknown callers learn nothing about the API.)*
2. Is valid JSON that isn't a request object (e.g. `[1, 2]`), or a body without `query`, "malformed"? Should it be 400? *(Stub: 400.)* And if `variables` isn't an object? *(Stub: 400.)*
3. Is the `Bearer` scheme case-sensitive (`bearer token-a-admin`)? RFC 7235 says schemes are case-insensitive. *(Stub: case-sensitive, so 401.)*
4. On failure, must `data` be present and `null` even for errors on a nullable field, or before execution? See F1. Should schema-validation errors be HTTP 200 or 400? See F2.

**createTask**

5. Is the stored `name` the trimmed value or the raw input? *(Stub: trimmed.)*
6. If one request has both a validation error and a duplicate ref, which code wins? *(Stub: BAD_REQUEST first, then CONFLICT.)*
7. The same `(system, reference)` pair twice in **one** request: CONFLICT or BAD_REQUEST? *(Stub: CONFLICT.)*
8. Are external refs case-sensitive (`JIRA`/`jira`)? Do refs on Done/Canceled tasks still block reuse? *(Stub: yes and yes.)*
9. Are empty `system` or `reference` strings allowed? *(Stub: BAD_REQUEST.)*
10. Are duplicate ids in `assigneePool` allowed, rejected, or de-duplicated? *(Stub: stored as given.)*
11. Are `priority`, `assigneePool` and `externalRefs` optional? *(Stub: yes. Defaults are MEDIUM, [] and [].)*

**Workflow and authorization**

12. Does an admin have any special rights besides CANCEL, e.g. CLAIM from a pool they aren't in, or COMPLETE someone else's task? *(Stub: no.)*
13. Does CANCEL keep `assignee`, or clear it? *(Stub: keeps it.)*
14. Is an empty `taskId` BAD_REQUEST (input invalid) or NOT_FOUND? *(Stub: BAD_REQUEST.)*
15. Two pool members CLAIM at the same moment: must exactly one succeed, with the other getting CONFLICT?
16. Is "admin" scoped to the tenant? The contract implies it (another tenant's task is NOT_FOUND, and that check comes before permission), but saying it explicitly would remove any doubt for CANCEL.

**Pagination**

17. Which fields can `filter` use? The contract names `filter` but not its fields. *(Stub: category, priority, state, createdBy, assignee.)*
18. Is `first: null` the default (10) or invalid? *(Stub: default.)*
19. Is a cursor that was never issued BAD_REQUEST? Does a cursor stay valid after new tasks are created? *(Stub: BAD_REQUEST, and yes, because cursors are positions in a list that only grows at the end.)*
20. On an empty page, is `endCursor` null? *(Stub: null.)*
21. Is `totalCount` the count of all tasks matching the filter, or only those on the page? *(Stub: all matching, as the contract example implies.)*

---

## 4. Assumptions in the stub and how the suite would expose them

| Assumption | Stub behaviour | Test that fails if a real service differs |
|---|---|---|
| 401 before 400 | auth checked first | none yet. Would need a request with no token and a broken body (question 1) |
| Non-object JSON is malformed | 400 | `test_json_that_is_not_an_object_is_400` |
| Bearer prefix required, case-sensitive | 401 otherwise | `test_missing_or_unknown_token_is_401[token-without-bearer-prefix]` |
| Name stored trimmed | `"  hello  "` → `"hello"` | `test_name_is_stored_trimmed` |
| Duplicate ref inside one request | CONFLICT | `test_duplicate_external_ref_within_one_request_is_conflict` |
| Admin gets no extra rights except CANCEL | FORBIDDEN | `test_claim_with_pool[admin-outside-pool]`, `test_submit_for_review_is_assignee_only[creator-and-admin]` |
| Empty `taskId` is invalid input | BAD_REQUEST | `test_invalid_transition_input_is_bad_request[empty-task-id]` |
| Invalid cursor | BAD_REQUEST | `test_invalid_cursor_is_bad_request` |
| Filter by `category` exists | only matching tasks | `test_filter_by_category_returns_only_that_category` |
| `data` key present and `null` on failure | `{"data": null, ...}` | every negative test, through `assert_error` (F1) |
| Seed timestamps in listed order, closedAt for final states | one minute apart | `test_seed_tasks_come_first_in_seed_order`, the closedAt table in `test_task.py` |

Each test (or table row) that checks one of the stub's own choices, not a contract rule, has an `# Assumption ... see FINDINGS.md` comment, so whoever reads a failing test is pointed straight to the reason.
