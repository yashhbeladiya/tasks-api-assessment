"""HTTP layer of the stub: authentication, body parsing and response shape.

Run from the repo root:  uvicorn stub.server:app --port 8000
"""
import json
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from graphql import build_schema, graphql_sync

from .resolvers import ROOT
from .store import USERS_BY_TOKEN

app = FastAPI()

SCHEMA = build_schema((Path(__file__).parent / "schema.graphql").read_text())


def to_contract_response(result):
    """Turn a graphql-core result into the contract's response shape."""
    if not result.errors:
        return {"data": result.data}

    errors = []
    for error in result.errors:
        code = error.extensions.get("code")
        if code is None:
            # No path: the schema rejected the request before any resolver ran.
            # A path but no code: a crash in the stub itself. That code is not in
            # the contract on purpose, so a stub bug can't pass as an expected error.
            code = "BAD_REQUEST" if error.path is None else "INTERNAL_SERVER_ERROR"
        errors.append({"message": error.message, "extensions": {"code": code}})

    return {"data": None, "errors": errors}


@app.post("/graphql")
async def graphql_endpoint(request: Request):
    # 1. Authentication (checked first, so unknown callers learn nothing)
    auth_header = request.headers.get("authorization", "")
    if not auth_header.startswith("Bearer "):
        return JSONResponse({"error": "unauthorized"}, status_code=401)
    token = auth_header.removeprefix("Bearer ")
    user = USERS_BY_TOKEN.get(token)
    if user is None:
        return JSONResponse({"error": "unauthorized"}, status_code=401)

    # 2. Parse the body
    raw = await request.body()
    try:
        body = json.loads(raw)
    except json.JSONDecodeError:
        return JSONResponse({"error": "malformed JSON"}, status_code=400)

    # 3. The body must be a JSON object with a "query" string (assumption -> 400)
    variables = body.get("variables") if isinstance(body, dict) else None
    if (
        not isinstance(body, dict)
        or not isinstance(body.get("query"), str)
        or not isinstance(variables, (dict, type(None)))
    ):
        return JSONResponse({"error": "body must be an object with a query string"}, status_code=400)

    # 4. Run the query; resolvers read the caller from the context
    result = graphql_sync(
        SCHEMA,
        body["query"],
        root_value=ROOT,
        context_value={"user": user},
        variable_values=variables,
        operation_name=body.get("operationName"),
    )

    # 5. Always HTTP 200 from here on; success or failure is in the body
    return to_contract_response(result)
