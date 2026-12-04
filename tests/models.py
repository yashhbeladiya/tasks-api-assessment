"""The contract's response shapes. Model.model_validate(data) fails on any missing field, wrong type or bad enum."""
from datetime import datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict


def _iso_timestamp_with_timezone(value: str) -> str:
    if datetime.fromisoformat(value).tzinfo is None:
        raise ValueError("timestamp must include a timezone")
    return value


Timestamp = Annotated[str, AfterValidator(_iso_timestamp_with_timezone)]


class Contract(BaseModel):
    # strict: no type conversion (123 is NOT accepted as "123")
    # extra="forbid": a field the contract doesn't list is a failure
    model_config = ConfigDict(extra="forbid", strict=True)


class ExternalRef(Contract):
    system: str
    reference: str


class Task(Contract):
    id: str
    tenantId: str
    name: str
    category: Literal["BUG", "REQUEST"]
    priority: Literal["LOW", "MEDIUM", "HIGH"]
    state: Literal["Open", "InProgress", "InReview", "Done", "Canceled"]
    createdBy: str
    assignee: str | None              # None allowed: no assignee yet
    assigneePool: list[str]
    externalRefs: list[ExternalRef]
    createdAt: Timestamp
    updatedAt: Timestamp
    closedAt: Timestamp | None        # None until Done or Canceled


class PageInfo(Contract):
    hasNextPage: bool
    endCursor: str | None


class TaskEdge(Contract):
    cursor: str
    node: Task


class TaskConnection(Contract):
    totalCount: int
    edges: list[TaskEdge]
    pageInfo: PageInfo
