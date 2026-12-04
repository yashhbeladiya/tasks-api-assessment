"""transitionTask: the state machine, final states, and the contract's order of checks.

Every test drives its OWN fresh task, so tests never depend on each other or on seed data.
"""
import pytest

from api import ADMIN_A, ADMIN_B, USER1_A, USER3_A, assert_error, assert_ok
from models import Task
from queries import GET_TASK, TRANSITION_TASK

# The events that move a fresh task (empty pool, so ADMIN_A may claim) forward to each state.
PATH_TO = {
    "Open": [],
    "InProgress": ["CLAIM"],
    "InReview": ["CLAIM", "SUBMIT_FOR_REVIEW"],
    "Done": ["CLAIM", "SUBMIT_FOR_REVIEW", "COMPLETE"],
    "Canceled": ["CANCEL"],
}
ALL_EVENTS = ["CLAIM", "SUBMIT_FOR_REVIEW", "COMPLETE", "CANCEL"]


@pytest.fixture
def task_in(make_task, transition):
    """task_in("InReview") -> a fresh task, created and claimed by a-admin, already in that state."""
    def build(state):
        task = make_task(ADMIN_A)
        for event in PATH_TO[state]:
            task = assert_ok(transition(ADMIN_A, task["id"], event), "transitionTask")
        assert task["state"] == state   # guard: the setup really reached the state
        return task
    return build


# ---------- happy path ----------

def test_full_lifecycle_open_to_done(make_task, transition):
    task = make_task(ADMIN_A, assigneePool=["a-user1"])
    assert task["closedAt"] is None

    claimed = assert_ok(transition(USER1_A, task["id"], "CLAIM"), "transitionTask")
    assert claimed["state"] == "InProgress"
    assert claimed["assignee"] == "a-user1"        # CLAIM sets the assignee to the caller
    assert claimed["closedAt"] is None

    in_review = assert_ok(transition(USER1_A, task["id"], "SUBMIT_FOR_REVIEW"), "transitionTask")
    assert in_review["state"] == "InReview"
    assert in_review["closedAt"] is None

    done = assert_ok(transition(USER1_A, task["id"], "COMPLETE"), "transitionTask")
    Task.model_validate(done)
    assert done["state"] == "Done"
    assert done["closedAt"] is not None            # "Both set closedAt"

    # updatedAt moves forward on every change (ISO strings in one format sort by time)
    assert task["updatedAt"] < claimed["updatedAt"] < in_review["updatedAt"] < done["updatedAt"]


@pytest.mark.parametrize("start", ["Open", "InProgress", "InReview"])
def test_cancel_is_allowed_from_every_non_final_state(task_in, transition, start):
    task = task_in(start)

    canceled = assert_ok(transition(ADMIN_A, task["id"], "CANCEL"), "transitionTask")

    assert canceled["state"] == "Canceled"
    assert canceled["closedAt"] is not None


def test_transition_result_is_what_task_returns_afterwards(api, task_in):
    # The mutation's answer must match what is stored, not just what was computed
    task = task_in("InProgress")
    stored = assert_ok(api(ADMIN_A, GET_TASK, {"id": task["id"]}), "task")
    assert stored == task


# ---------- CONFLICT: event not allowed from the current state ----------

@pytest.mark.parametrize("final_state", ["Done", "Canceled"])
@pytest.mark.parametrize("event", ALL_EVENTS)
def test_final_states_allow_no_event(task_in, transition, final_state, event):
    # Rule: "Done and Canceled are final". 2 states x 4 events = 8 cases
    task = task_in(final_state)
    assert_error(transition(ADMIN_A, task["id"], event), "CONFLICT")


@pytest.mark.parametrize("start, event", [
    pytest.param("Open", "SUBMIT_FOR_REVIEW", id="submit-from-open"),
    pytest.param("Open", "COMPLETE", id="complete-from-open"),
    pytest.param("InProgress", "CLAIM", id="claim-from-inprogress"),
    pytest.param("InProgress", "COMPLETE", id="complete-from-inprogress"),
    pytest.param("InReview", "CLAIM", id="claim-from-inreview"),
    pytest.param("InReview", "SUBMIT_FOR_REVIEW", id="submit-from-inreview"),
])
def test_event_from_wrong_state_is_conflict(task_in, transition, start, event):
    # a-admin is the assignee here, so permission is fine: only the state is wrong
    task = task_in(start)
    assert_error(transition(ADMIN_A, task["id"], event), "CONFLICT")


def test_rejected_transition_changes_nothing(api, task_in, transition):
    task = task_in("Open")

    assert_error(transition(ADMIN_A, task["id"], "COMPLETE"), "CONFLICT")

    after = assert_ok(api(ADMIN_A, GET_TASK, {"id": task["id"]}), "task")
    assert after == task   # same state, same updatedAt, same everything


# ---------- order of checks: input -> exists -> state -> permission ----------

def test_wrong_state_is_reported_before_missing_permission(make_task, transition):
    # a-user3 is not the assignee (FORBIDDEN) AND the task is Open (CONFLICT): state is checked first
    task = make_task(ADMIN_A)
    assert_error(transition(USER3_A, task["id"], "COMPLETE"), "CONFLICT")


def test_not_found_is_reported_before_wrong_state(task_in, transition):
    # The task is Done (CONFLICT) AND in another tenant (NOT_FOUND): existence is checked first
    task = task_in("Done")
    assert_error(transition(ADMIN_B, task["id"], "CLAIM"), "NOT_FOUND")


def test_invalid_input_is_reported_before_not_found(api):
    # "FLY" is not a TaskEvent (BAD_REQUEST) AND the task does not exist (NOT_FOUND): input first
    response = api(ADMIN_A, TRANSITION_TASK, {"input": {"taskId": "nope", "event": "FLY"}})
    assert_error(response, "BAD_REQUEST")


@pytest.mark.parametrize("input_", [
    pytest.param({"taskId": "", "event": "CLAIM"}, id="empty-task-id"),     # assumption, see FINDINGS.md
    pytest.param({"event": "CLAIM"}, id="missing-task-id"),
    pytest.param({"taskId": "task-01"}, id="missing-event"),
])
def test_invalid_transition_input_is_bad_request(api, input_):
    assert_error(api(ADMIN_A, TRANSITION_TASK, {"input": input_}), "BAD_REQUEST")


def test_unknown_task_is_not_found(transition):
    assert_error(transition(ADMIN_A, "task-does-not-exist", "CLAIM"), "NOT_FOUND")
