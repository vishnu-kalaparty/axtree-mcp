import re

import pytest
from conftest import session, world

pytestmark = pytest.mark.anyio

LIMIT = 4096
CONFIRM_LIKE = re.compile(
    r"confirm|approve|force|consent|override|bypass|skip|unattended|yes", re.I
)


def names(schema, found=None):
    """Every property name anywhere in a schema."""
    found = [] if found is None else found
    if isinstance(schema, dict):
        for k, v in schema.items():
            if k == "properties":
                found += list(v)
            names(v, found)
    elif isinstance(schema, list):
        for v in schema:
            names(v, found)
    return found


async def test_no_tool_takes_a_confirm_like_argument():
    async with session(world()) as c:
        tools = (await c.list_tools()).tools
    for t in tools:
        bad = [n for n in names(t.input_schema) if CONFIRM_LIKE.search(n)]
        assert not bad, f"{t.name} takes {bad}"


async def test_each_description_fits_the_client_limit_and_the_total_is_printed():
    async with session(world()) as c:
        tools = (await c.list_tools()).tools
    sizes = {t.name: len(t.description or "") for t in tools}
    total = sum(len(t.model_dump_json()) for t in tools)
    print(f"tool definitions: {total} characters; descriptions: {sizes}")
    assert all(0 < n < LIMIT for n in sizes.values())


async def test_the_instructions_are_at_most_70_words():
    async with session(world()) as c:
        assert 0 < len((c.instructions or "").split()) <= 70


async def test_steps_are_capped_in_the_schema():
    async with session(world()) as c:
        act = next(t for t in (await c.list_tools()).tools if t.name == "screen_act")
    assert act.input_schema["properties"]["steps"]["anyOf"][0]["maxItems"] == 12
