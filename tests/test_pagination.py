import pytest

from api import ADMIN_A, ADMIN_B, assert_error, assert_ok
from models import TaskConnection
from queries import LIST_TASKS

# Tenant A's seed tasks in seed (createdAt) order. task-07 belongs to tenant B.
SEED_IDS_A = ["task-01", "task-02", "task-03", "task-04", "task-05", "task-06", "task-08"]


# ---------- helpers ----------

def list_page(api, token=ADMIN_A, **variables):
    """One call to tasks(...). Returns the raw response. Example: list_page(api, first=2, after=cursor)"""
    return api(token, LIST_TASKS, variables)


def ids_of(page):
    """The task ids on one page, in order."""
    ids = []
    for edge in page["edges"]:           # each row on the page
        ids.append(edge["node"]["id"])   # edge → node (the task) → its id
    return ids


def walk_all(api, token=ADMIN_A, page_size=2, **variables):
    """Follow endCursor until hasNextPage is false. Returns (all nodes, list of pages)."""
    nodes = []       # every task seen, across all pages
    pages = []       # every page, in order
    after = None     # no cursor yet: start from the beginning

    while True:
        response = list_page(api, token, first=page_size, after=after, **variables)
        page = assert_ok(response, "tasks")
        pages.append(page)

        for edge in page["edges"]:
            nodes.append(edge["node"])

        if not page["pageInfo"]["hasNextPage"]:   # last page: stop
            return nodes, pages

        after = page["pageInfo"]["endCursor"]     # continue after the last task of this page
        assert len(pages) < 1000, "pagination never ends"   # guard: a bug can't loop forever


# ---------- complete examples ----------

def test_contract_example_first_two(api):
    # Contract example: first: 2 → the two oldest tasks, and there is more
    page = assert_ok(list_page(api, first=2), "tasks")

    assert ids_of(page) == ["task-01", "task-02"]   # seeds are always the oldest
    assert page["pageInfo"]["hasNextPage"] is True


def test_walking_all_pages_returns_every_task_exactly_once(api, make_task):
    make_task()   # make sure there are tasks beyond the seeds too
    nodes, pages = walk_all(api)
    ids = []
    for node in nodes:
        ids.append(node["id"])

    # set() drops duplicates, so if the sizes differ, some id was seen twice
    assert len(ids) == len(set(ids)), "a task appeared on two pages"
    assert len(ids) == pages[0]["totalCount"], "the walk missed tasks"
    assert pages[-1]["pageInfo"]["hasNextPage"] is False


# ---------- shape, order and counts ----------

def test_page_matches_contract_shape(api):
    page = assert_ok(list_page(api, first=3), "tasks")
    TaskConnection.model_validate(page)   # raises ValidationError if any field or type is wrong


def test_walk_is_in_created_at_ascending_order(api, make_task):
    # Rule: "ordered by createdAt ascending"
    make_task()
    make_task()

    nodes, _ = walk_all(api)

    created = []
    for node in nodes:
        created.append(node["createdAt"])

    # Each task must be created at the same time as, or later than, the one before it
    for i in range(1, len(created)):
        assert created[i] >= created[i-1], f"position {i} is out of order: {created[i-1]} then {created[i]}"


def test_seed_tasks_come_first_in_seed_order(api):
    nodes, _ = walk_all(api)

    for i in range(len(SEED_IDS_A)):
        assert nodes[i]["id"] == SEED_IDS_A[i]


def test_total_count_grows_by_number_created(api, make_task):
    page1 = assert_ok(list_page(api), "tasks")
    make_task()
    make_task()
    make_task()
    page2 = assert_ok(list_page(api), "tasks")
    assert page2["totalCount"] == page1["totalCount"] + 3


def test_after_continues_right_after_the_cursor(api):
    page1 = assert_ok(list_page(api, first=3), "tasks")
    page2 = assert_ok(list_page(api, first=3, after=page1["pageInfo"]["endCursor"]), "tasks")
    page_of_6 = assert_ok(list_page(api, first=6), "tasks")

    assert ids_of(page1) + ids_of(page2) == ids_of(page_of_6)


def test_has_next_page_is_false_exactly_at_the_end(api, make_task):
    # A page that ends exactly on the last task must say hasNextPage: false.
    # The page walk alone misses this bug: it would fetch one empty extra page and still pass.
    # Tenant B is used because it stays small (task-07 plus the few tasks tests create there).
    make_task(ADMIN_B)
    total = assert_ok(list_page(api, ADMIN_B, first=1), "tasks")["totalCount"]
    assert 2 <= total <= 50, f"tenant B has {total} tasks, outside the range this test needs"

    all_of_them = assert_ok(list_page(api, ADMIN_B, first=total), "tasks")
    assert len(all_of_them["edges"]) == total
    assert all_of_them["pageInfo"]["hasNextPage"] is False

    one_short = assert_ok(list_page(api, ADMIN_B, first=total - 1), "tasks")
    assert one_short["pageInfo"]["hasNextPage"] is True


# ---------- page size ----------

def test_default_page_size_is_ten(api, make_task):
    # Rule: first defaults to 10. Tenant A has 7 seeds, so 4 more means at least 11 exist
    for _ in range(4):
        make_task()

    page = assert_ok(list_page(api), "tasks")   # no first at all

    assert len(page["edges"]) == 10
    assert page["pageInfo"]["hasNextPage"] is True


@pytest.mark.parametrize("first, is_valid", [
    pytest.param(0, False, id="zero"),
    pytest.param(-1, False, id="negative"),
    pytest.param(1, True, id="min-1"),
    pytest.param(50, True, id="max-50"),
    pytest.param(51, False, id="over-max-51"),
])
def test_first_boundaries(api, first, is_valid):
    response = list_page(api, first=first)

    if is_valid:
        page = assert_ok(response, "tasks")
        assert len(page["edges"]) <= first
    else:
        assert_error(response, "BAD_REQUEST")


def test_first_one_returns_exactly_one_edge(api):
    page = assert_ok(list_page(api, first=1), "tasks")
    assert len(page["edges"]) == 1


# ---------- cursor and filter ----------

def test_invalid_cursor_is_bad_request(api):
    # Assumption (see FINDINGS.md): a cursor the server never issued -> BAD_REQUEST
    assert_error(list_page(api, after="not-a-cursor"), "BAD_REQUEST")


def test_filter_by_category_returns_only_that_category(api, make_task):
    # Assumption (see FINDINGS.md): the contract names filter but not its fields; category is the safest guess
    make_task(category="BUG")
    make_task(category="REQUEST")   # must NOT show up

    nodes, _ = walk_all(api, filter={"category": "BUG"})

    assert len(nodes) > 0, "filter returned nothing, so the loop below would check nothing"
    for node in nodes:
        assert node["category"] == "BUG"
