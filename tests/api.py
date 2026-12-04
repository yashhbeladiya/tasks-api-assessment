"""Helpers shared by all tests: where the API is, who calls it, and how to check responses."""
import os

# The ONLY link between the tests and the service. Change it to test a real service.
BASE_URL = os.environ.get("BASE_URL", "http://localhost:8000/graphql")

# Tokens from the contract
ADMIN_A = "token-a-admin"
USER1_A = "token-a-user1"
USER2_A = "token-a-user2"
USER3_A = "token-a-user3"
ADMIN_B = "token-b-admin"


def graphql(client, token, query, variables=None):
    """POST a GraphQL request. token=None sends no Authorization header."""
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    return client.post(BASE_URL, json={"query": query, "variables": variables or {}}, headers=headers)


def assert_ok(response, operation):
    """Assert the contract's success shape and return data[operation]."""
    assert response.status_code == 200, f"HTTP {response.status_code}: {response.text}"
    body = response.json()
    assert "errors" not in body, f"unexpected errors: {body.get('errors')}"
    return body["data"][operation]


def assert_error(response, expected_code):
    """Assert the contract's failure shape: HTTP 200, data null, and exactly this code."""
    assert response.status_code == 200, f"HTTP {response.status_code}: {response.text}"
    body = response.json()
    # Contract: { "data": null, "errors": [...] }. The key must be there and null, not missing
    # and not { "task": null } (see FINDINGS.md, questions 1 and 2).
    assert "data" in body and body["data"] is None, f"data should be null on failure, got {body}"
    errors = body.get("errors", [])
    for error in errors:
        # The message must exist (contract shape), but its TEXT is never asserted
        assert isinstance(error.get("message"), str), f"error without a message: {error}"
    codes = [error.get("extensions", {}).get("code") for error in errors]
    assert codes == [expected_code], f"expected [{expected_code}], got {codes}"