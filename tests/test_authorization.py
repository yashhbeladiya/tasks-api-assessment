"""Who may perform each event. One table per event: (caller, expected result).

Contract rules:
  CLAIM              - a member of assigneePool, or any user of the tenant if the pool is empty
  SUBMIT_FOR_REVIEW  - the assignee only
  COMPLETE           - the assignee only
  CANCEL             - the creator or an admin
"""
import pytest

from api import ADMIN_A, USER1_A, USER2_A, USER3_A, assert_error, assert_ok
from queries import GET_TASK

OK = "OK"


def check(response, expected):
    """expected is OK or an error code."""
    if expected == OK:
        return assert_ok(response, "transitionTask")
    assert_error(response, expected)


# ---------- CLAIM ----------

@pytest.mark.parametrize("caller, expected", [
    pytest.param(USER1_A, OK, id="first-pool-member"),
    pytest.param(USER2_A, OK, id="second-pool-member"),
    pytest.param(USER3_A, "FORBIDDEN", id="user-outside-pool"),
    pytest.param(ADMIN_A, "FORBIDDEN", id="admin-outside-pool"),   # assumption: no admin override, see FINDINGS.md
])
def test_claim_with_pool(make_task, transition, caller, expected):
    task = make_task(ADMIN_A, assigneePool=["a-user1", "a-user2"])
    check(transition(caller, task["id"], "CLAIM"), expected)


@pytest.mark.parametrize("caller", [
    pytest.param(USER3_A, id="any-user"),
    pytest.param(ADMIN_A, id="admin"),
])
def test_claim_with_empty_pool_is_open_to_any_tenant_user(make_task, transition, caller):
    task = make_task(USER1_A)   # no pool
    check(transition(caller, task["id"], "CLAIM"), OK)


def test_claim_sets_assignee_to_the_caller(make_task, transition):
    task = make_task(ADMIN_A, assigneePool=["a-user1", "a-user2"])
    claimed = assert_ok(transition(USER2_A, task["id"], "CLAIM"), "transitionTask")
    assert claimed["assignee"] == "a-user2"


# ---------- SUBMIT_FOR_REVIEW and COMPLETE: assignee only ----------

@pytest.fixture
def claimed_by_user2(make_task, transition):
    """Created by a-admin, pool [a-user1, a-user2], claimed by a-user2 -> InProgress."""
    task = make_task(ADMIN_A, assigneePool=["a-user1", "a-user2"])
    return assert_ok(transition(USER2_A, task["id"], "CLAIM"), "transitionTask")


ASSIGNEE_ONLY = [
    pytest.param(USER2_A, OK, id="assignee"),
    pytest.param(USER1_A, "FORBIDDEN", id="other-pool-member"),
    pytest.param(USER3_A, "FORBIDDEN", id="user-outside-pool"),
    pytest.param(ADMIN_A, "FORBIDDEN", id="creator-and-admin"),   # assumption: no admin override, see FINDINGS.md
]


@pytest.mark.parametrize("caller, expected", ASSIGNEE_ONLY)
def test_submit_for_review_is_assignee_only(claimed_by_user2, transition, caller, expected):
    check(transition(caller, claimed_by_user2["id"], "SUBMIT_FOR_REVIEW"), expected)


@pytest.mark.parametrize("caller, expected", ASSIGNEE_ONLY)
def test_complete_is_assignee_only(claimed_by_user2, transition, caller, expected):
    assert_ok(transition(USER2_A, claimed_by_user2["id"], "SUBMIT_FOR_REVIEW"), "transitionTask")
    check(transition(caller, claimed_by_user2["id"], "COMPLETE"), expected)


# ---------- CANCEL: creator or admin ----------

@pytest.mark.parametrize("caller, expected", [
    pytest.param(USER1_A, OK, id="creator"),
    pytest.param(ADMIN_A, OK, id="admin"),
    pytest.param(USER2_A, "FORBIDDEN", id="assignee-not-creator"),
    pytest.param(USER3_A, "FORBIDDEN", id="unrelated-user"),
])
def test_cancel_is_creator_or_admin(make_task, transition, caller, expected):
    task = make_task(USER1_A, assigneePool=["a-user2"])
    assert_ok(transition(USER2_A, task["id"], "CLAIM"), "transitionTask")

    check(transition(caller, task["id"], "CANCEL"), expected)


# ---------- a FORBIDDEN attempt changes nothing ----------

def test_forbidden_transition_changes_nothing(api, make_task, transition):
    task = make_task(ADMIN_A, assigneePool=["a-user1"])

    assert_error(transition(USER3_A, task["id"], "CLAIM"), "FORBIDDEN")

    after = assert_ok(api(ADMIN_A, GET_TASK, {"id": task["id"]}), "task")
    assert after == task
