from api import ADMIN_A, ADMIN_B, assert_error, assert_ok
from queries import GET_TASK

def test_admin_reads_own_tenant_task(api):
    response = api(ADMIN_A, GET_TASK, {"id": "task-01"})

    task = assert_ok(response, "task")
    assert task["id"] == "task-01"
    assert task["state"] == "Open"
    assert task["tenantId"] == "A"

def test_other_tenant_cannot_read_task(api):
    response = api(ADMIN_B, GET_TASK, {"id": "task-01"})

    assert_error(response, "NOT_FOUND")

def test_created_task_starts_open(make_task):
    task = make_task()

    assert task["state"] == "Open"
    assert task["createdBy"] == "a-admin" # make_task use default admin A