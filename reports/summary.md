## Test run metrics

| Run | Tests | Passed | Failed | Errors | Skipped | Time (s) |
|---|---|---|---|---|---|---|
| 1 | 129 | 129 | 0 | 0 | 0 | 0.99 |
| 2 | 129 | 129 | 0 | 0 | 0 | 1.08 |
| 3 | 129 | 129 | 0 | 0 | 0 | 1.29 |

**Flaky tests** (result changed between runs): 0

**Failing in every run:** 0

**Slowest tests** (average over runs):

- 163.0 ms  tests.test_pagination::test_seed_tasks_come_first_in_seed_order
- 126.3 ms  tests.test_pagination::test_walking_all_pages_returns_every_task_exactly_once
- 124.3 ms  tests.test_pagination::test_walk_is_in_created_at_ascending_order
- 124.3 ms  tests.test_pagination::test_filter_by_category_returns_only_that_category
- 18.3 ms  tests.test_workflow::test_final_states_allow_no_event[CLAIM-Canceled]
