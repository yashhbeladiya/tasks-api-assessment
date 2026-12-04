"""Fixtures pytest injects into tests by name."""
import uuid

import httpx
import pytest

from api import ADMIN_A, BASE_URL, assert_ok, graphql
from queries import CREATE_TASK, TRANSITION_TASK


@pytest.fixture(scope="session")
def client():
    """One HTTP connection for the whole run. Stops early if nothing is listening."""
    with httpx.Client(timeout=5) as http:
        try:
            http.post(BASE_URL, json={"query": "{ __typename }"})
        except httpx.ConnectError:
            pytest.exit(f"No API at {BASE_URL}. Start the stub first.", returncode=3)
        yield http


@pytest.fixture
def api(client):
    """api(token, query, variables) -> httpx.Response"""
    def call(token, query, variables=None):
        return graphql(client, token, query, variables)
    return call


@pytest.fixture
def make_task(api):
    """Create a fresh task owned by this test. Unique name, so it never clashes with others."""
    def create(token=ADMIN_A, **fields):
        fields.setdefault("name", f"test-{uuid.uuid4().hex[:8]}")
        fields.setdefault("category", "BUG")
        return assert_ok(api(token, CREATE_TASK, {"input": fields}), "createTask")
    return create

@pytest.fixture
def transition(api):
    """transition(token, task_id, event) -> raw httpx.Response of transitionTask."""
    def call(token, task_id, event):
        return api(token, TRANSITION_TASK, {"input": {"taskId": task_id, "event": event}})
    return call
