# Tasks GraphQL API - Technical Assessment

**Candidate:** Yash Hareshbhai Beladiya
**Language and test framework:** Python + pytest (httpx client, pydantic for shape checks, pytest-randomly for random order)
**Stub tool:** a local FastAPI + graphql-core server (`stub/`)
**Completion Date:** December 4, 2026
**Total Time Spent:** 4 h 23 min (over the 2-3 h estimate, see the Time Log)

## Approach
I read the contract first and wrote down every rule, and every place the contract is silent, before writing any code ([FINDINGS.md](FINDINGS.md) lists the open questions). Tests are grouped by contract area, one file each: HTTP layer, `task`, `createTask`, pagination, workflow, authorization and tenant isolation. Every test that changes data creates its own fresh task through a factory fixture (`make_task`), and seed tasks are only ever read. This keeps the tests independent, so they pass in any order and against a stub that already holds data from earlier runs. Expected values come from the contract tables and the seed data, never from a response: for example, the authorization tables encode "who may do it" row by row, and the order-of-checks tests send a request that breaks two rules at once, so the code that comes back shows which rule the contract checks first.

## Prerequisites
- Python 3.10 or newer (developed and tested on 3.15.0)
- bash (only for `run_tests.sh`)

## How to Run
### Install
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### Start the stub
`run_tests.sh` starts and stops its own stub, so you only need this to run pytest by hand:
```bash
uvicorn stub.server:app --port 8000
```
It serves `http://localhost:8000/graphql`, which is the suite's default `BASE_URL`. The stub holds data in memory and resets to the seed every time it starts.

### Run the tests
```bash
./run_tests.sh
```
This one command:
- starts a fresh stub on a random free port, so two runs on one machine never share a stub (set `STUB_PORT` to choose the port)
- waits until it answers (it polls, there is no fixed sleep)
- runs the whole suite in random order
- writes `reports/junit.xml` and `reports/summary.md`
- stops the stub
- exits with pytest's exit code: 0 if everything passed, non-zero on any failure (exit 3 if its own stub can't start, e.g. the chosen `STUB_PORT` is busy)

For the flaky-test check, run it 3 times back to back against the **same** stub, each run in a new random order:
```bash
RUNS=3 ./run_tests.sh
```

### Point the tests at another service
```bash
BASE_URL=https://other-host/graphql ./run_tests.sh
```
When `BASE_URL` is set, the runner does not start the stub. `BASE_URL` in [tests/api.py](tests/api.py) is the only link between the tests and the service. The tests never import anything from `stub/`.

## Results
From the last run (`RUNS=3 ./run_tests.sh`):
- **Tests:** 129 passed, 0 failed, 0 skipped, in each of 3 runs
- **Execution time:** 0.99 s, 1.08 s and 1.29 s for runs 1-3 (pytest wall time; the whole script, including stub start-up, takes about 4 s)
- **Report:** [reports/junit.xml](reports/junit.xml) (JUnit XML of the last run), plus `reports/junit-run1..3.xml` and [reports/summary.md](reports/summary.md)
- **Repeat runs:** 3 back to back, each in a different random order (pytest-randomly prints the seed), against a stub that was **not** restarted between runs. Runs 2 and 3 therefore start with about 80 extra tasks left by each earlier run (79 per run, measured), which proves the tests don't depend on a clean database.
- **Flaky tests:** none. `tools/summarize.py` compares each test's result across the runs and lists any test whose result changed. The list was empty. I also removed the usual causes of flakiness on purpose:
  - no test depends on another test's data
  - no assertion on an exact `totalCount`, because other tests add tasks
  - no sleeps
  - the stub's clock always moves forward, so two changes in the same millisecond can't get the same `updatedAt` (that would make "updatedAt increases" fail at random)
- **Timing trend:** runs get slightly slower because the page-walking tests (page size 2) walk more tasks each run. It's linear and small, but against a real service with a lot of data, those tests should walk with a filter or a bigger page size.

### How I know the tests can actually fail
A suite that is green proves little on its own: an empty test passes too. To check that the tests can fail, I broke a copy of the stub 15 different ways, one rule at a time, and ran the full suite against each broken copy:

| Bug put into the stub | Caught? | Example test that failed |
|---|---|---|
| `task(id)` ignores the tenant | yes, 18 tests | `test_other_tenant_cannot_read_any_seed_task` |
| list leaks other tenants' tasks | yes, 4 | `test_tenant_b_list_contains_only_tenant_b_tasks` |
| only the first pool member may CLAIM | yes | `test_claim_with_pool[second-pool-member]` |
| an admin may SUBMIT/COMPLETE | yes | `test_submit_for_review_is_assignee_only[creator-and-admin]` |
| permission checked before state | yes, 6 | `test_wrong_state_is_reported_before_missing_permission` |
| cursor off by one (repeats a task) | yes, 3 | `test_walking_all_pages_returns_every_task_exactly_once` |
| `hasNextPage` true on the exact last page | **no, at first** | the page walk still passed (it fetched an empty extra page). I added `test_has_next_page_is_false_exactly_at_the_end` |
| name limit 101 instead of 100 | yes | `test_name_length_after_trimming[101-char-outlimit]` |
| `first` limit 51 instead of 50 | yes | `test_first_boundaries[over-max-51]` |
| external ref unique globally, not per tenant | yes | `test_other_tenant_may_reuse_external_ref` |
| `closedAt` not set on Done/Canceled | yes, 4 | `test_full_lifecycle_open_to_done` |
| `updatedAt` not changed on transition | yes | `test_full_lifecycle_open_to_done` |
| token accepted without `Bearer ` | yes | `test_missing_or_unknown_token_is_401[token-without-bearer-prefix]` |
| errors returned as HTTP 400 (the REST habit) | yes, 67 | every negative test (`assert_error` checks for HTTP 200 first) |
| NOT_FOUND returned as `{"data": {"task": null}}` | yes, 67 | every negative test (`assert_error` requires `data: null`) |

14 of the 15 were caught by the first version of the suite. The one that got through showed a real gap, and the new test now catches it too.

## Coverage
129 tests. Negative cases are table-driven (`pytest.mark.parametrize`, with readable ids).

| Area | Covered | Notes |
|---|---|---|
| task / tasks / createTask / transitionTask | yes | each operation has success and failure tests. Response shape and types are checked with strict pydantic models ([tests/models.py](tests/models.py)): no extra or missing fields, no type coercion, enums limited to the contract values, timestamps must be ISO 8601 with a timezone |
| Error codes + HTTP 400 / 401 | yes | BAD_REQUEST (name, enums, pool, `first`, cursor, transition input), NOT_FOUND (unknown id, other tenant), FORBIDDEN (each event), CONFLICT (wrong state, final states, duplicate ref). 401: no header, unknown token, token without `Bearer`. 400: malformed JSON. Failure tests assert HTTP 200, `data: null` and the exact `code`, never the message text |
| Workflow and authorization | yes | full lifecycle with `assignee`/`updatedAt`/`closedAt` checked at each step. CANCEL from Open, InProgress and InReview. One table per event: assignee, **second pool member**, other pool member, user outside the pool, admin, creator. Order of checks: 3 tests, each breaking two rules at once. A rejected or forbidden transition changes nothing |
| Tenant isolation | yes | all 4 operations, reads and writes: b-admin reads every tenant-A seed task, a-admin reads task-07, lists never mix tenants, B's totalCount ignores A's creates, all 4 events across tenants (CANCEL too, even though b-admin is an admin), pool with another tenant's user. The response for another tenant's task is byte-for-byte identical to the response for a missing task |
| Pagination | yes | the contract example, walking every page (each task exactly once, count == totalCount), createdAt ascending, `after` continues exactly after the cursor, default size 10, `hasNextPage` exactly at the end, invalid cursor, filter |
| Boundaries | yes | name 0 / 1 / 100 / 101 characters, and whitespace-only and padded names (trimming). `first` 0 / -1 / 1 / 50 / 51. Final states × all 4 events (8 cases). Wrong enum case (`bug`, `high`) |

| File | Tests | Focus |
|---|---|---|
| [test_http.py](tests/test_http.py) | 6 | 401, 400, a positive control, non-object JSON |
| [test_smoke.py](tests/test_smoke.py) | 3 | the suite can reach the API at all |
| [test_task.py](tests/test_task.py) | 15 | seed table, closedAt rule, NOT_FOUND, indistinguishable from missing |
| [test_create.py](tests/test_create.py) | 23 | defaults, validation tables, external ref uniqueness |
| [test_pagination.py](tests/test_pagination.py) | 17 | walks, cursors, limits, ordering |
| [test_workflow.py](tests/test_workflow.py) | 27 | state machine, final states, order of checks |
| [test_authorization.py](tests/test_authorization.py) | 20 | who may perform each event |
| [test_tenant_isolation.py](tests/test_tenant_isolation.py) | 18 | tenant B against tenant A |

### Design decisions worth knowing
- **`assert_error` checks the HTTP status first.** A request that fails authentication (401) must not count as "the expected error". This caught a real bug in my own tests: a pool test passed the pool where the token should go, and the test failed with HTTP 401 instead of passing for the wrong reason.
- **Setup and teardown.** Setup happens per test: `make_task` and the `task_in(state)` / `claimed_by_user2` fixtures build exactly the data each test needs, with unique names and uuid-based external refs, so no two tests (and no two runs) can collide. The API has no delete, so a test cannot remove what it created. Teardown therefore works at the run level: `run_tests.sh` starts a fresh stub (seed data only) and stops it at the end, even if the run fails (`trap ... EXIT`), and the HTTP client fixture closes its connection after the session. Because tests never depend on an empty database, leftover tasks can't break them, and `RUNS=3` proves this by **not** restarting the stub between runs. Against a real service, teardown would need a delete or reset endpoint (see [IMPROVEMENTS.md](IMPROVEMENTS.md), item 1).
- **No exact `totalCount` assertions** (except the contract example, which uses only ids and `hasNextPage`). Tests assert things that are always true: no duplicates, count == walked items, "grew by exactly 3".
- **Assertions that could pass on nothing are guarded.** A loop over an empty filter result checks nothing, so the filter and isolation tests first assert that the list is not empty. Setup fixtures also assert they really reached the state they were asked for.
- **The stub is outside the contract on purpose when it crashes.** An unexpected exception in the stub becomes `INTERNAL_SERVER_ERROR`, a code that isn't in the contract, so a stub bug can never pass as an expected `BAD_REQUEST` or `NOT_FOUND`.

## Project layout
```
stub/       the contract, implemented: schema.graphql, seed.json, store.py (data + clock),
            resolvers.py (rules), server.py (HTTP: auth, JSON, response shape)
tests/      api.py (BASE_URL, tokens, assert_ok / assert_error), queries.py, models.py,
            conftest.py (client, make_task, transition fixtures), one test file per area
tools/      summarize.py: JUnit XML -> pass/fail counts, timings, flaky-test list
reports/    sample reports from a real 3-run execution
run_tests.sh   the one-command runner
```

## Time Log
Logged by session, because I was interrupted often. All times are EST. Sessions mixed learning and building, so each one is listed with what it covered.

| Date | Session | Time | Activity |
|---|---|---|---|
| Dec 1 | 12:05-12:24 PM | 19 min | Reading the contract and planning; created the GitHub repo |
| Dec 1 | 5:41-6:00 PM | 19 min | Project structure, pinned dependencies, pytest set-up |
| Dec 1 | 7:21-7:42 PM | 21 min | Stub: learning the approach, HTTP layer (401 / 400) |
| Dec 1 | 8:50-9:35 PM | 45 min | GraphQL and pytest refresher; stub schema; test foundations and smoke tests |
| Dec 3 | 9:03-11:14 PM | 2 h 11 min | Tests (all areas), runner and report, mutation check of the suite, findings and write-up drafts |
| Dec 4 | 7:32-8:00 AM | 28 min | Reviewing the reports and documentation, final testing |
| | | **4 h 23 min** | |

I went over the 2-3 hour estimate (4 h 23 min). This was my first time testing a GraphQL API, and I don't use pytest day to day, so I spent part of the time learning, mainly how GraphQL reports errors and how pytest fixtures and parametrize fit a suite like this. I chose to write the foundation and the first test files myself instead of generating them, so that I understand every part. Much of the rest went into checking that the suite is actually right, not just green: breaking the stub on purpose to prove the tests can fail (which exposed one gap I then closed), and running a clean clone from GitHub (which exposed a race in the runner). With AI writing everything, it could have been faster, but I couldn't have explained it, and some of those problems would still be in the repo.

## Use of AI Tools
I used **Claude (Claude Code in VS Code)**, mostly as a tutor and reviewer, and later, under time pressure, to write part of the code.

- **Learning:** it explained GraphQL error semantics (HTTP 200 with an `errors` array), Relay pagination, pytest fixtures, parametrize, exit codes and why CI depends on them.
- **Written by me, reviewed by AI:** the project setup, the GraphQL schema, the stub's HTTP layer (auth, JSON parsing), `api.py`, `queries.py`, `test_smoke`, `test_http`, `test_task`, `test_create`, and part of `test_pagination` and `test_tenant_isolation`. The reviews caught bugs that I then fixed: a wrong enum spelling in the schema, a Bearer check that accepted a bare token, `parametrize` misuse, and comparing an HTTP response object to a dict.
- **Written by AI, reviewed and run by me:** the stub's business rules (`store.py`, `resolvers.py`), the rest of `test_pagination` and `test_tenant_isolation`, `test_workflow`, `test_authorization`, `run_tests.sh` and `tools/summarize.py`. I made the scope decisions, such as treating non-object JSON as a 400, and I went through every test so I can explain it.
- **Documentation and write-up:** the AI helped write code comments and docstrings, drafted this README, and helped structure `FINDINGS.md` (the defect format, the product-owner questions, the assumptions table) and `IMPROVEMENTS.md`. I reviewed them against the real runs: every number and every test name cited here comes from an actual run, and I filled in the time log myself.
- **Edge-case review:** I asked the AI to review my test list for cases that are easy to miss. Its suggestions that I kept:
  - a token **without** the `Bearer ` prefix (not just a missing or unknown one)
  - a name of 100 characters **with** spaces around it (valid once trimmed), next to 101 characters (invalid)
  - enum values in the wrong case (`bug`, `high`)
  - an assignee pool that **mixes** an own-tenant user with another tenant's user
  - the same external ref **twice in one request**
  - the **second** pool member claiming, and an admin who **created** the task still not being allowed to SUBMIT or COMPLETE it
  - b-admin sending CANCEL on a tenant-A task: NOT_FOUND, even though an admin may normally cancel
  - another tenant's task returning a response **byte-for-byte identical** to a missing task's
  - `hasNextPage` on a page that ends **exactly** on the last task
- **Something the AI got wrong that was caught:**
  - The first AI-written helpers used compact one-line list comprehensions. I asked for them to be rewritten as plain loops, so I could read and explain every line.
  - In my final review, I found that the AI-written `run_tests.sh` would quietly test an old server if port 8001 was already in use, instead of starting a fresh stub. The first fix (refuse a busy port) still had a race: my clean-clone check from GitHub ran at the same moment as a second run, both saw the port free, and both test runs ended up on one stub. Each run saw the other's tasks, so 2 pagination tests failed (e.g. 143 tasks walked against a `totalCount` of 134). The tests were right, and the runner was wrong. Now each run picks a random free port and checks (with `lsof`) that the server answering is its own stub. Two simultaneous runs now both pass 129/129.
  - The first AI-written suite missed a pagination bug (`hasNextPage` true on the exact last page). It only showed up when I broke the stub on purpose to check the tests, and I added a test for it.
  - The first mutation script reported "18 failed" for every bug, because the first broken stub never shut down and every run hit it. The identical numbers looked wrong, so the harness was fixed and every mutation was rerun.

## What I Would Do Next
- **CI at three levels.** Each uses the same suite, selected with pytest markers (`@pytest.mark.smoke`):
  - **On every push / PR:** a GitHub Actions workflow runs `./run_tests.sh` against the stub and uploads `reports/` as an artifact. A failing exit code blocks the merge.
  - **Smoke after each deploy:** a handful of tests (auth, one read, one create, one transition, one cross-tenant read) against the deployed service, using `BASE_URL`. It answers "is this deploy healthy?" fast, before the full suite runs.
  - **Nightly (cron):** a scheduled workflow (`on: schedule`) runs `RUNS=3 ./run_tests.sh` against staging. Running three times every night catches flaky tests and slow drift that a single PR run would miss.
- **Quality dashboard:** keep each run's `reports/summary.md` data (pass/fail counts, duration, flaky list) and chart it over time. `tools/summarize.py` already produces the numbers, so the next step is storing them per run, e.g. as JSON in a CI artifact or a small database. Trends show what one run can't: a test that fails once a week, or a suite that gets 10% slower every sprint.
- **Concurrency:** two pool members CLAIM the same task at the same moment. Exactly one should succeed and the other should get CONFLICT. The contract doesn't say, so it's a question first.
- **Property-based tests** (Hypothesis) for the state machine: random event sequences, checked against a model of the workflow table.
- **Schema check:** compare the service's introspection result with `stub/schema.graphql`, so a contract drift shows up as a single clear failure.
- **More filter coverage:** each filter field, combined filters, and filters together with pagination.
- **Small refactor:** move `SEED_IDS_A`, `ALL_EVENTS` and the page-walk helper (now in two files) into one shared module.
