"""Tenant B must never see or change tenant A's data, through any of the 4 operations.

Rule: "Another tenant's task behaves exactly like a task that does not exist (NOT_FOUND)."
"""
import pytest

from api import ADMIN_A, ADMIN_B, USER1_A, assert_error, assert_ok
from queries import CREATE_TASK, GET_TASK, LIST_TASKS

SEED_IDS_A = ["task-01", "task-02", "task-03", "task-04", "task-05", "task-06", "task-08"]
ALL_EVENTS = ["CLAIM", "SUBMIT_FOR_REVIEW", "COMPLETE", "CANCEL"]


def all_nodes(api, token):
    """Every task the caller can list, following endCursor to the last page."""
    nodes, after = [], None
    while True:
        page = assert_ok(api(token, LIST_TASKS, {"first": 50, "after": after}), "tasks")
        for edge in page["edges"]:
            nodes.append(edge["node"])
        if not page["pageInfo"]["hasNextPage"]:
            return nodes
        after = page["pageInfo"]["endCursor"]


def total_count(api, token):
    return assert_ok(api(token, LIST_TASKS, {"first": 1}), "tasks")["totalCount"]


# ---------- task(id) ----------

@pytest.mark.parametrize("task_id", SEED_IDS_A)
def test_other_tenant_cannot_read_any_seed_task(api, task_id):
    assert_error(api(ADMIN_B, GET_TASK, {"id": task_id}), "NOT_FOUND")


def test_tenant_a_cannot_read_tenant_b_seed_task(api):
    assert_error(api(ADMIN_A, GET_TASK, {"id": "task-07"}), "NOT_FOUND")


# ---------- tasks(...) ----------

def test_tenant_b_list_contains_only_tenant_b_tasks(api, make_task):
    make_task(ADMIN_A)   # a fresh tenant-A task that must not leak

    nodes = all_nodes(api, ADMIN_B)

    assert len(nodes) > 0, "b-admin should at least see task-07"
    for node in nodes:
        assert node["tenantId"] == "B", f"{node['id']} from tenant {node['tenantId']} leaked to B"


def test_tenant_a_list_never_contains_task_07(api):
    ids = []
    for node in all_nodes(api, ADMIN_A):
        ids.append(node["id"])
    assert "task-07" not in ids


def test_tenant_b_total_count_ignores_tenant_a_creates(api, make_task):
    before = total_count(api, ADMIN_B)
    make_task(ADMIN_A)
    make_task(USER1_A)
    assert total_count(api, ADMIN_B) == before


# ---------- transitionTask ----------

@pytest.mark.parametrize("event", ALL_EVENTS)
def test_other_tenant_cannot_transition(make_task, transition, event):
    # NOT_FOUND for every event, even CANCEL, which b-admin could do as an admin in its own tenant
    task = make_task(ADMIN_A)
    assert_error(transition(ADMIN_B, task["id"], event), "NOT_FOUND")


def test_failed_cross_tenant_attempts_change_nothing(api, make_task, transition):
    task = make_task(ADMIN_A)

    for event in ALL_EVENTS:
        assert_error(transition(ADMIN_B, task["id"], event), "NOT_FOUND")

    after = assert_ok(api(ADMIN_A, GET_TASK, {"id": task["id"]}), "task")
    assert after == task


# ---------- createTask ----------

def test_other_tenant_cannot_put_tenant_a_users_in_pool(api):
    response = api(ADMIN_B, CREATE_TASK, {"input": {"name": "x", "category": "BUG", "assigneePool": ["a-user1"]}})
    assert_error(response, "BAD_REQUEST")


def test_task_created_by_tenant_b_belongs_to_b_and_is_hidden_from_a(api, make_task):
    task = make_task(ADMIN_B)

    assert task["tenantId"] == "B"     # from the token, never from the client
    assert task["createdBy"] == "b-admin"
    assert_error(api(ADMIN_A, GET_TASK, {"id": task["id"]}), "NOT_FOUND")
