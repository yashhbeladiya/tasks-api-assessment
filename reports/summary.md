## Test run metrics

| Run | Tests | Passed | Failed | Errors | Skipped | Time (s) |
|---|---|---|---|---|---|---|
| 1 | 129 | 129 | 0 | 0 | 0 | 0.83 |
| 2 | 129 | 129 | 0 | 0 | 0 | 1.37 |
| 3 | 129 | 129 | 0 | 0 | 0 | 1.53 |

**Flaky tests** (result changed between runs): 0

**Failing in every run:** 0

**Slowest tests** (average over runs):

- 179.0 ms  tests.test_pagination::test_filter_by_category_returns_only_that_category
- 159.0 ms  tests.test_pagination::test_walk_is_in_created_at_ascending_order
- 152.0 ms  tests.test_pagination::test_walking_all_pages_returns_every_task_exactly_once
- 151.3 ms  tests.test_pagination::test_seed_tasks_come_first_in_seed_order
- 13.0 ms  tests.test_tenant_isolation::test_tenant_a_list_never_contains_task_07
