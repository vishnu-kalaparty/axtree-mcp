"""The tool definitions and the outcome words are one committed file, so they cannot change
unnoticed. To change them on purpose, run pytest with UPDATE_CONTRACT=1."""

import json
import os
from pathlib import Path

import pytest
from conftest import session, world

from screen_mcp.replies import OUTCOMES

pytestmark = pytest.mark.anyio

FILE = Path(__file__).with_name("contract.json")


async def current() -> dict:
    async with session(world()) as c:
        tools = (await c.list_tools()).tools
        instructions = c.instructions
    return {
        "instructions": instructions,
        "outcomes": list(OUTCOMES),
        "tools": {
            t.name: {
                "description": t.description,
                "input_schema": t.input_schema,
                "annotations": t.annotations.model_dump(exclude_none=True) if t.annotations else {},
            }
            for t in tools
        },
    }


async def test_the_contract_has_not_changed():
    now = await current()
    if os.environ.get("UPDATE_CONTRACT"):
        FILE.write_text(json.dumps(now, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    assert json.loads(FILE.read_text(encoding="utf-8")) == now
