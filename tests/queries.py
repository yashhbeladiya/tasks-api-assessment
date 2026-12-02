"""GraphQL documents used by the tests. Each asks for every field, so shape checks see everything."""

TASK_FIELDS = """
    id tenantId name category priority state createdBy assignee assigneePool
    externalRefs { system reference } createdAt updatedAt closedAt
"""

GET_TASK = f"query($id: ID!) {{ task(id: $id) {{ {TASK_FIELDS} }} }}"

LIST_TASKS = f"""
query($filter: TaskFilter, $first: Int, $after: String) {{
  tasks(filter: $filter, first: $first, after: $after) {{
    totalCount
    edges {{ cursor node {{ {TASK_FIELDS} }} }}
    pageInfo {{ hasNextPage endCursor }}
  }}
}}"""

CREATE_TASK = f"mutation($input: CreateTaskInput!) {{ createTask(input: $input) {{ {TASK_FIELDS} }} }}"

TRANSITION_TASK = f"mutation($input: TransitionTaskInput!) {{ transitionTask(input: $input) {{ {TASK_FIELDS} }} }}"