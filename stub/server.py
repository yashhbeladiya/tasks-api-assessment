import json

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

app = FastAPI()

USERS_BY_TOKEN = {
    "token-a-admin": {"id": "a-admin", "tenantId": "A", "role": "admin"},
    "token-a-user1": {"id": "a-user1", "tenantId": "A", "role": "user"},
    "token-a-user2": {"id": "a-user2", "tenantId": "A", "role": "user"},
    "token-a-user3": {"id": "a-user3", "tenantId": "A", "role": "user"},
    "token-b-admin": {"id": "b-admin", "tenantId": "B", "role": "admin"}
}

@app.post("/graphql")
async def graphql_endpoint(request: Request):
    # authorization
    auth_header = request.headers.get("authorization", "")
    if not auth_header.startswith("Bearer "):
        return JSONResponse({"error": "unauthorized"}, status_code=401)
    token = auth_header.removeprefix("Bearer ")
    user = USERS_BY_TOKEN.get(token)
    if user is None:
        return JSONResponse({"error": "unauthorized"}, status_code=401)

    # parse the body
    raw = await request.body()
    try:
        body = json.loads(raw)
    except json.JSONDecodeError:
        return JSONResponse({"error": "malformed JSON"}, status_code=400)

    return {"user": user, "received": body}