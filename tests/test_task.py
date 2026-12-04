import pytest

from api import ADMIN_A, ADMIN_B, assert_error, assert_ok
from models import Task
from queries import GET_TASK


@pytest.mark.parametrize("task_id, state, assignee", [
    pytest.param("task-01", "Open", None, id="task-01-open-unassigned"),
    pytest.param("task-02", "InProgress", "a-user1", id="task-02-in-progress"),
    pytest.param("task-03", "InReview", "a-user1", id="task-03-in-review"),
    pytest.param("task-04", "Done", "a-user2", id="task-04-done"),
    pytest.param("task-05", "Canceled", None, id="task-05-canceled-unassigned"),
    pytest.param("task-06", "Open", None, id="task-06-open-empty-pool"),
    pytest.param("task-08", "Open", None, id="task-08-open-single-pool"),
])

def test_read_seed_task_matches_contract_shape_and_seed(api, task_id, state, assignee):
    task = assert_ok(api(ADMIN_A, GET_TASK, {"id": task_id}), "task")

    Task.model_validate(task)          # shape and types
    assert task["id"] == task_id       # values from the seed data
    assert task["tenantId"] == "A"
    assert task["state"] == state
    assert task["assignee"] == assignee

@pytest.mark.parametrize("task_id, is_closed", [
    pytest.param("task-01", False, id="open"),
    pytest.param("task-02", False, id="in-progress"),
    pytest.param("task-03", False, id="in-review"),
    pytest.param("task-04", True, id="done"),
    pytest.param("task-05", True, id="canceled"),
])
def test_closed_at_is_set_only_for_final_states(api, task_id, is_closed):
    task = assert_ok(api(ADMIN_A, GET_TASK, {"id": task_id}), "task")

    if is_closed: # "done" and "canceled" state
        assert task["closedAt"] is not None
    else:
        assert task["closedAt"] is None

def test_unknown_task_id_is_not_found(api):
    response = api(ADMIN_A, GET_TASK, {"id": "task-does-not-exist"})

    assert_error(response, "NOT_FOUND")

def test_tenant_a_cannot_read_tenant_b_task_by_id(api):
    response = api(ADMIN_A, GET_TASK, {"id": "task-07"})

    assert_error(response, "NOT_FOUND")

def test_other_tenant_task_is_indistinguishable_from_missing(api):
    # task-01 EXISTS (in tenant A). b-admin must not be able to tell it apart from a missing id.
    other_tenant = api(ADMIN_B, GET_TASK, {"id": "task-01"})
    missing = api(ADMIN_B, GET_TASK, {"id": "task-does-not-exist"})

    assert other_tenant.status_code == missing.status_code
    assert other_tenant.json() == missing.json()
