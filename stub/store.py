"""In-memory data for the stub: users, tasks and a clock.

Everything lives in memory and is rebuilt from seed.json each time the
server starts, so every run of the suite begins from the same state.
"""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

# From the contract's token table.
USERS_BY_TOKEN = {
    "token-a-admin": {"id": "a-admin", "tenantId": "A", "role": "admin"},
    "token-a-user1": {"id": "a-user1", "tenantId": "A", "role": "user"},
    "token-a-user2": {"id": "a-user2", "tenantId": "A", "role": "user"},
    "token-a-user3": {"id": "a-user3", "tenantId": "A", "role": "user"},
    "token-b-admin": {"id": "b-admin", "tenantId": "B", "role": "admin"},
}

FINAL_STATES = {"Done", "Canceled"}

# Seed tasks get fixed timestamps one minute apart, so createdAt increases in
# the order listed, as the contract requires.
_SEED_START = datetime(2026, 1, 1, tzinfo=timezone.utc)
_last_time = _SEED_START


def now():
    """Current UTC time, guaranteed to be later than the previous call.

    Two changes in the same millisecond would otherwise get the same
    timestamp, and a test checking that updatedAt changed would fail at
    random. Forcing time to always move forward prevents that flakiness.
    """
    global _last_time
    current = datetime.now(timezone.utc)
    if current <= _last_time:
        current = _last_time + timedelta(milliseconds=1)
    _last_time = current
    return current


def to_iso(moment):
    """ISO 8601 in UTC with milliseconds, e.g. 2026-01-01T00:00:00.000Z."""
    return moment.isoformat(timespec="milliseconds").replace("+00:00", "Z")


def users_of_tenant(tenant_id):
    return {user["id"] for user in USERS_BY_TOKEN.values() if user["tenantId"] == tenant_id}


def _load_seed():
    global _last_time
    raw = json.loads((Path(__file__).parent / "seed.json").read_text())
    tasks = []
    for position, task in enumerate(raw["tasks"]):
        created = _SEED_START + timedelta(minutes=position)
        stamp = to_iso(created)
        task.update(
            seq=position,  # internal ordering key; not part of the schema, never returned
            externalRefs=[],
            createdAt=stamp,
            updatedAt=stamp,
            closedAt=stamp if task["state"] in FINAL_STATES else None,
        )
        tasks.append(task)
        _last_time = created
    return tasks


# All tasks of every tenant, in createdAt order. Resolvers must filter by tenant.
TASKS = _load_seed()
