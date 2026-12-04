import uuid

import pytest

from api import ADMIN_A, ADMIN_B, USER1_A, USER2_A, USER3_A, assert_error, assert_ok
from models import Task
from queries import CREATE_TASK, GET_TASK


# ---------- helpers ----------

def create(api, token=ADMIN_A, **fields):
    """Send createTask and return the raw response. Fills in a unique name and a category if not given."""
    fields.setdefault("name", f"test-{uuid.uuid4().hex[:8]}")
    fields.setdefault("category", "BUG")
    return api(token, CREATE_TASK, {"input": fields})


def unique_ref():
    """An external ref no other test or earlier run uses, so CONFLICT tests never clash."""
    return {"system": "JIRA", "reference": f"REF-{uuid.uuid4().hex[:8]}"}


# ---------- success ----------

def test_minimal_input_gets_contract_defaults(api):
    response = create(api, USER1_A, name="Minimal task", category="REQUEST")

    task = assert_ok(response, "createTask")
    Task.model_validate(task)
    assert task["state"] == "Open"             # every new task starts Open
    assert task["priority"] == "MEDIUM"        # contract: "default MEDIUM"
    assert task["createdBy"] == "a-user1"      # the caller, from the token
    assert task["tenantId"] == "A"             # the caller's tenant, from the token
    assert task["assignee"] is None
    assert task["assigneePool"] == []
    assert task["externalRefs"] == []
    assert task["closedAt"] is None            # "null otherwise"
    assert task["createdAt"] == task["updatedAt"]


def test_all_fields_are_returned_as_sent(api):
    ref = unique_ref()
    response = create(api, priority="HIGH", assigneePool=["a-user1", "a-user2"], externalRefs=[ref])

    task = assert_ok(response, "createTask")
    assert task["priority"] == "HIGH"
    assert task["assigneePool"] == ["a-user1", "a-user2"]
    assert task["externalRefs"] == [ref]


def test_created_task_is_readable_by_another_user_of_the_tenant(api, make_task):
    task = make_task(USER1_A)
    read = assert_ok(api(USER3_A, GET_TASK, {"id": task["id"]}), "task")
    assert read["id"] == task["id"]

# ---------- validation: BAD_REQUEST ----------

@pytest.mark.parametrize("name, is_valid", [
    pytest.param("", False, id="empty"),
    pytest.param("   ", False, id="only-spaces"),
    pytest.param("a", True, id="1-char-min"),
    pytest.param("a"*100, True, id="100-char-max"),
    pytest.param("a"*101, False, id="101-char-outlimit"),
    pytest.param("a"*100 + " ", True, id="post-space"),
    pytest.param(" " + "a"*100, True, id="100-pre-space"),
    pytest.param(" " + "a"*100 + " ", True, id="100-both-spaces"),
])
def test_name_length_after_trimming(api, name, is_valid):
    response = create(api, name=name)

    if is_valid:
        assert_ok(response, "createTask")
    else:
        assert_error(response, "BAD_REQUEST")


def test_name_is_stored_trimmed(api):
    # Assumption (see FINDINGS.md): the contract trims for the length check; the stub also stores it trimmed
    task = assert_ok(create(api, name="  hello  "), "createTask")

    assert task["name"] == "hello"


@pytest.mark.parametrize("fields", [
    pytest.param({"category": "FEATURE"}, id="unknown-category"),
    pytest.param({"priority": "high"}, id="lowercase-priority"),
    pytest.param({"category": "bug"}, id="lowercase-category"),
    pytest.param({"priority": "URGENT"}, id="unknown-priority"),
])
def test_invalid_enum_value_is_bad_request(api, fields):
    assert_error(create(api, **fields), "BAD_REQUEST")


@pytest.mark.parametrize("pool", [
    pytest.param(["b-admin"], id="user-of-other-tenant"),
    pytest.param(["ghost"], id="unknown-user-ghost"),
    pytest.param(["a-user1", "b-admin"], id="mixed-own-and-other-tenant"),
])
def test_assignee_pool_outside_tenant_is_bad_request(api, pool):
    assert_error(create(api, assigneePool=pool), "BAD_REQUEST")


# ---------- external references: CONFLICT ----------

def test_duplicate_external_ref_in_same_tenant_is_conflict(api):
    ref = unique_ref()
    assert_ok(create(api, USER1_A, externalRefs=[ref]), "createTask")

    response = create(api, USER2_A, externalRefs=[ref])   # different user, SAME tenant

    assert_error(response, "CONFLICT")


def test_other_tenant_may_reuse_external_ref(api):
    # Rule: "Another tenant may reuse it"
    ref = unique_ref()
    assert_ok(create(api, ADMIN_A, externalRefs=[ref]),  "createTask")
    assert_ok(create(api, ADMIN_B, externalRefs=[ref]),  "createTask")


def test_same_system_with_different_reference_is_allowed(api):
    # Rule: the PAIR (system, reference) is unique, not each part
    # Two separate tasks, so the second one is checked against refs already stored in the tenant
    ref1 = unique_ref()
    ref2 = {"system": ref1["system"], "reference": ref1["reference"] + "-other"}
    assert ref1["system"] == ref2["system"]   # guard: the test really uses the same system
    assert_ok(create(api, ADMIN_A, externalRefs=[ref1]), "createTask")
    assert_ok(create(api, ADMIN_A, externalRefs=[ref2]), "createTask")


def test_duplicate_external_ref_within_one_request_is_conflict(api):
    # Assumption (see FINDINGS.md)
    ref = unique_ref()
    assert_error(create(api, ADMIN_A, externalRefs=[ref, ref]),  "CONFLICT")
