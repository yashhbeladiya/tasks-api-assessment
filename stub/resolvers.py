"""Business rules of the Tasks contract.

One resolver per operation. Each resolver gets the caller from
info.context["user"] and raises contract_error(...) when a rule is broken.
"""
import base64
import binascii
import uuid

from graphql import GraphQLError

from .store import FINAL_STATES, TASKS, now, to_iso, users_of_tenant

DEFAULT_PAGE_SIZE = 10
MAX_PAGE_SIZE = 50
NAME_MAX_LENGTH = 100

# event -> (states it is allowed from, state it moves to)
TRANSITIONS = {
    "CLAIM": ({"Open"}, "InProgress"),
    "SUBMIT_FOR_REVIEW": ({"InProgress"}, "InReview"),
    "COMPLETE": ({"InReview"}, "Done"),
    "CANCEL": ({"Open", "InProgress", "InReview"}, "Canceled"),
}


def contract_error(code, message):
    return GraphQLError(message, extensions={"code": code})


def _caller(info):
    return info.context["user"]


# --- Tenant isolation -------------------------------------------------------

def _find_task_for(user, task_id):
    """Return the task only if it belongs to the caller's tenant.

    Another tenant's task gets exactly the same error and message as a task
    that does not exist, so the response never reveals that it exists.
    """
    for task in TASKS:
        if task["id"] == task_id and task["tenantId"] == user["tenantId"]:
            return task
    raise contract_error("NOT_FOUND", "Task not found")


# --- task(id) ---------------------------------------------------------------

def resolve_task(info, id):
    return _find_task_for(_caller(info), id)


# --- tasks(filter, first, after) --------------------------------------------

def _encode_cursor(task):
    return base64.urlsafe_b64encode(f"cursor:{task['seq']}".encode()).decode()


def _decode_cursor(cursor):
    """Turn a cursor back into a position. Anything we did not issue is BAD_REQUEST."""
    try:
        decoded = base64.urlsafe_b64decode(cursor.encode()).decode()
        prefix, seq = decoded.split(":")
        if prefix != "cursor":
            raise ValueError
        return int(seq)
    except (ValueError, binascii.Error, UnicodeDecodeError):
        raise contract_error("BAD_REQUEST", "Invalid cursor") from None


def _matches(task, task_filter):
    # Every filter field that was given (and not null) must match exactly.
    return all(task[field] == value for field, value in task_filter.items() if value is not None)


def resolve_tasks(info, **args):
    user = _caller(info)

    first = args.get("first")
    if first is None:  # missing or explicit null -> the default
        first = DEFAULT_PAGE_SIZE
    if not 1 <= first <= MAX_PAGE_SIZE:
        raise contract_error("BAD_REQUEST", f"first must be between 1 and {MAX_PAGE_SIZE}")

    after = args.get("after")
    start_after = _decode_cursor(after) if after is not None else -1

    task_filter = args.get("filter") or {}
    matching = sorted(
        (t for t in TASKS if t["tenantId"] == user["tenantId"] and _matches(t, task_filter)),
        key=lambda t: t["seq"],  # createdAt ascending
    )
    remaining = [t for t in matching if t["seq"] > start_after]
    page = remaining[:first]

    edges = [{"cursor": _encode_cursor(t), "node": t} for t in page]
    return {
        "totalCount": len(matching),  # all matching tasks, not just this page
        "edges": edges,
        "pageInfo": {
            "hasNextPage": len(remaining) > first,
            "endCursor": edges[-1]["cursor"] if edges else None,
        },
    }


# --- createTask(input) ------------------------------------------------------

def resolve_create_task(info, input):
    user = _caller(info)

    # Validation first: every BAD_REQUEST before any CONFLICT.
    name = input["name"].strip()
    if not 1 <= len(name) <= NAME_MAX_LENGTH:
        raise contract_error("BAD_REQUEST", f"name must be 1-{NAME_MAX_LENGTH} characters after trimming")

    pool = input.get("assigneePool") or []
    outsiders = [u for u in pool if u not in users_of_tenant(user["tenantId"])]
    if outsiders:
        raise contract_error("BAD_REQUEST", "assigneePool may only contain users of your tenant")

    refs = input.get("externalRefs") or []
    if any(not r["system"].strip() or not r["reference"].strip() for r in refs):
        raise contract_error("BAD_REQUEST", "externalRefs need a non-empty system and reference")

    # Uniqueness of (system, reference) within the caller's tenant.
    pairs = [(r["system"], r["reference"]) for r in refs]
    if len(set(pairs)) != len(pairs):
        raise contract_error("CONFLICT", "Duplicate external reference in the request")
    taken = {
        (r["system"], r["reference"])
        for t in TASKS
        if t["tenantId"] == user["tenantId"]
        for r in t["externalRefs"]
    }
    if any(pair in taken for pair in pairs):
        raise contract_error("CONFLICT", "External reference already used in this tenant")

    stamp = to_iso(now())
    task = {
        "id": f"task-{uuid.uuid4().hex[:12]}",
        "seq": TASKS[-1]["seq"] + 1,
        "tenantId": user["tenantId"],  # from the token, never from the client
        "name": name,
        "category": input["category"],
        "priority": input.get("priority") or "MEDIUM",
        "state": "Open",
        "createdBy": user["id"],
        "assignee": None,
        "assigneePool": list(pool),
        "externalRefs": [{"system": s, "reference": r} for s, r in pairs],
        "createdAt": stamp,
        "updatedAt": stamp,
        "closedAt": None,
    }
    TASKS.append(task)
    return task


# --- transitionTask(input) --------------------------------------------------

def _may_perform(user, task, event):
    if event == "CLAIM":
        # A pool member, or any user of the tenant when the pool is empty.
        return not task["assigneePool"] or user["id"] in task["assigneePool"]
    if event in ("SUBMIT_FOR_REVIEW", "COMPLETE"):
        return task["assignee"] == user["id"]
    if event == "CANCEL":
        return task["createdBy"] == user["id"] or user["role"] == "admin"
    return False


def resolve_transition_task(info, input):
    user = _caller(info)
    event = input["event"]

    # Contract order: input valid -> task exists -> allowed from state -> caller permitted.
    # 1. Input valid. The schema already rejects a missing taskId or an unknown event.
    if not input["taskId"].strip():
        raise contract_error("BAD_REQUEST", "taskId must not be empty")

    # 2. Task exists for this caller (another tenant's task counts as missing).
    task = _find_task_for(user, input["taskId"])

    # 3. Event allowed from the current state. Final states allow nothing.
    allowed_from, new_state = TRANSITIONS[event]
    if task["state"] not in allowed_from:
        raise contract_error("CONFLICT", f"{event} is not allowed from {task['state']}")

    # 4. Caller permitted.
    if not _may_perform(user, task, event):
        raise contract_error("FORBIDDEN", f"You may not {event} this task")

    stamp = to_iso(now())
    task["state"] = new_state
    task["updatedAt"] = stamp
    if event == "CLAIM":
        task["assignee"] = user["id"]
    if new_state in FINAL_STATES:
        task["closedAt"] = stamp
    return task


# graphql-core calls these when a query or mutation asks for the field of the same name.
ROOT = {
    "task": resolve_task,
    "tasks": resolve_tasks,
    "createTask": resolve_create_task,
    "transitionTask": resolve_transition_task,
}
