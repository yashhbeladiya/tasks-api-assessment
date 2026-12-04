import pytest

from api import ADMIN_A, BASE_URL

VALID_QUERY = {"query": "{ __typename }"}


@pytest.mark.parametrize("headers", [
    pytest.param({}, id="no-authorization-header"),
    pytest.param({"Authorization": "Bearer token-nope"}, id="unknown-token"),
    pytest.param({"Authorization": ADMIN_A}, id="token-without-bearer-prefix")
])
def test_missing_or_unknown_token_is_401(client, headers):
    response = client.post(BASE_URL, json=VALID_QUERY, headers=headers)
    assert response.status_code == 401


def test_malformed_json_body_is_400(client):
    response = client.post(
        BASE_URL,
        content=b"{not json",
        headers={"Authorization": f"Bearer {ADMIN_A}", "Content-Type": "application/json"},
    )
    assert response.status_code == 400


def test_valid_request_is_200(client):
    response = client.post(
        BASE_URL,
        json=VALID_QUERY,
        headers={"Authorization": f"Bearer {ADMIN_A}", "Content-Type": "application/json"},
    )
    assert response.status_code == 200

def test_json_that_is_not_an_object_is_400(client):
    # Assumption (see FINDINGS.md): valid JSON that isn't a request object is treated as malformed
    response = client.post(BASE_URL, json=[1, 2], headers={"Authorization": f"Bearer {ADMIN_A}"})
    assert response.status_code == 400