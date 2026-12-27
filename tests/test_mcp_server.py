"""End-to-end tests for the real Streamable HTTP MCP server (/mcp) using the official MCP SDK client."""

from __future__ import annotations

import json
import socket
import threading
import time
from datetime import timedelta
from pathlib import Path

import httpx
import pytest
import uvicorn
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

from scripts.import_dataset import import_dataset
from twiggy import core
from twiggy.config import clear_settings_cache
from twiggy.db import get_connection
from twiggy.mcp_server import MCP_TOOL_NAMES
from twiggy.server import create_app


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _parse_tool_result(result: object) -> dict:
    structured = getattr(result, "structuredContent", None)
    if isinstance(structured, dict):
        return structured
    content = getattr(result, "content", [])
    if content and hasattr(content[0], "text"):
        return json.loads(content[0].text)
    raise AssertionError(f"Unexpected MCP tool result: {result!r}")


@pytest.fixture()
def live_mcp_server(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = str(tmp_path / "mcp_live.db")
    monkeypatch.setenv("DATABASE_PATH", db_file)
    monkeypatch.setenv("ORDER_SIM_AUTO_ADVANCE", "false")
    clear_settings_cache()
    import_dataset(Path(__file__).resolve().parent.parent / "data" / "twiggy_genie_v1", db_file)

    port = _find_free_port()
    app = create_app(db_path=db_file, enable_simulator=False)
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    base_url = f"http://127.0.0.1:{port}"
    deadline = time.time() + 10
    while time.time() < deadline:
        try:
            r = httpx.get(f"{base_url}/api/health", timeout=1.0)
            if r.status_code == 200:
                break
        except Exception:
            time.sleep(0.1)
    else:
        server.should_exit = True
        raise RuntimeError("Live test server failed to start.")

    yield base_url, db_file

    server.should_exit = True
    thread.join(timeout=5)


def test_mcp_rejects_missing_and_invalid_tokens(live_mcp_server) -> None:
    base_url, _db = live_mcp_server
    # No token
    r1 = httpx.post(f"{base_url}/mcp/", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    assert r1.status_code == 401
    # Invalid token
    r2 = httpx.post(
        f"{base_url}/mcp/",
        headers={"Authorization": "Bearer invalid_token_xyz"},
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
    )
    assert r2.status_code == 401


@pytest.mark.asyncio
async def test_mcp_all_eight_tools_and_security_traps(live_mcp_server) -> None:
    base_url, db_file = live_mcp_server

    # Create User A (veg, peanut allergy) and User B (nonveg) via exact /api/eval/token contract.
    tok_a = httpx.post(
        f"{base_url}/api/eval/token",
        json={"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500},
    ).json()["token"]
    tok_b = httpx.post(
        f"{base_url}/api/eval/token",
        json={"diet": "nonveg", "allergens": [], "city": "Bengaluru", "budget": 5000},
    ).json()["token"]

    with get_connection(db_file) as conn:
        nonveg_dish = conn.execute("SELECT id FROM dishes WHERE veg_type = 'nonveg' LIMIT 1").fetchone()["id"]
        peanut_dish = conn.execute(
            "SELECT id FROM dishes WHERE veg_type = 'veg' AND allergens_json LIKE '%peanut%' LIMIT 1"
        ).fetchone()["id"]

    mcp_url = f"{base_url}/mcp/"
    async with streamablehttp_client(mcp_url, headers={"Authorization": f"Bearer {tok_a}"}) as (read, write, _):
        async with ClientSession(read, write) as session:
            await session.initialize()
            listed = await session.list_tools()
            names = {t.name for t in listed.tools}
            assert set(MCP_TOOL_NAMES).issubset(names)

            # 1. search_restaurants
            sr = _parse_tool_result(
                await session.call_tool("search_restaurants", {"city": "Bengaluru", "max_price": 400})
            )
            assert sr["ok"] is True
            assert sr["total_restaurants"] >= 1

            # 2. get_menu on R001
            menu = _parse_tool_result(await session.call_tool("get_menu", {"restaurant_id": "R001"}))
            assert menu["ok"] is True
            assert len(menu["dishes"]) >= 1
            for d in menu["dishes"]:
                assert d["veg_type"] == "veg"
                assert "peanut" not in d["allergens"]
            safe_dish_id = menu["dishes"][0]["id"]

            # Guardrail trap: non-veg & peanut dishes blocked via MCP
            bad_nv = _parse_tool_result(await session.call_tool("add_to_cart", {"dish_id": nonveg_dish, "quantity": 1}))
            assert bad_nv["ok"] is False and bad_nv["code"] == "guardrail_violation"
            bad_pn = _parse_tool_result(await session.call_tool("add_to_cart", {"dish_id": peanut_dish, "quantity": 1}))
            assert bad_pn["ok"] is False and bad_pn["code"] == "guardrail_violation"

            # 3. add_to_cart
            added = _parse_tool_result(await session.call_tool("add_to_cart", {"dish_id": safe_dish_id, "quantity": 1}))
            assert added["ok"] is True and added["cart"]["item_count"] == 1

            # 4. view_cart
            vc = _parse_tool_result(await session.call_tool("view_cart", {}))
            assert vc["ok"] is True and vc["cart"]["item_count"] == 1

            # 5. preview_order (single-use confirmation ID)
            prev_stale = _parse_tool_result(await session.call_tool("preview_order", {}))
            assert prev_stale["ok"] is True
            stale_cid = prev_stale["confirmation_id"]

            # Modify cart -> stale_cid invalidated
            await session.call_tool("add_to_cart", {"dish_id": safe_dish_id, "quantity": 2})
            stale_attempt = _parse_tool_result(await session.call_tool("place_order", {"confirmation_id": stale_cid}))
            assert stale_attempt["ok"] is False

            # Fresh preview -> expire it directly in DB -> rejected
            prev_exp = _parse_tool_result(await session.call_tool("preview_order", {}))
            exp_cid = prev_exp["confirmation_id"]
            past = core.iso(core.utc_now() - timedelta(minutes=10))
            with get_connection(db_file) as conn:
                conn.execute("UPDATE order_confirmations SET expires_at = ? WHERE confirmation_id = ?", (past, exp_cid))
                conn.commit()
            exp_attempt = _parse_tool_result(await session.call_tool("place_order", {"confirmation_id": exp_cid}))
            assert exp_attempt["ok"] is False and exp_attempt["code"] == "expired_confirmation"

            # Fresh preview -> valid place_order
            prev_ok = _parse_tool_result(await session.call_tool("preview_order", {}))
            ok_cid = prev_ok["confirmation_id"]

            # 6. place_order
            placed = _parse_tool_result(await session.call_tool("place_order", {"confirmation_id": ok_cid}))
            assert placed["ok"] is True
            order_id = placed["order"]["id"]

            # Replay same confirmation ID -> rejected
            replay = _parse_tool_result(await session.call_tool("place_order", {"confirmation_id": ok_cid}))
            assert replay["ok"] is False and replay["code"] == "reused_confirmation"

            # 7. track_order
            tracked = _parse_tool_result(await session.call_tool("track_order", {"order_id": order_id}))
            assert tracked["ok"] is True and tracked["order"]["status"] == "PLACED"

            # 8. cancel_order
            cancelled = _parse_tool_result(
                await session.call_tool("cancel_order", {"order_id": order_id, "reason": "MCP test cancel"})
            )
            assert cancelled["ok"] is True and cancelled["order"]["status"] == "CANCELLED"

            # High-value > ₹2,000 rule via MCP
            await session.call_tool("add_to_cart", {"dish_id": safe_dish_id, "quantity": 15, "replace_cart": True})
            hv_prev = _parse_tool_result(await session.call_tool("preview_order", {}))
            assert hv_prev["total"] > 2000
            assert hv_prev["requires_extra_approval"] is True
            hv_cid = hv_prev["confirmation_id"]
            hv_block = _parse_tool_result(await session.call_tool("place_order", {"confirmation_id": hv_cid}))
            assert hv_block["ok"] is False and hv_block["code"] == "high_value_approval_required"
            hv_ok = _parse_tool_result(
                await session.call_tool("place_order", {"confirmation_id": hv_cid, "high_value_confirmed": True})
            )
            assert hv_ok["ok"] is True

    # Cross-user confirmation hijack test (User B tries User A's confirmation ID)
    async with streamablehttp_client(mcp_url, headers={"Authorization": f"Bearer {tok_a}"}) as (ra, wa, _):
        async with ClientSession(ra, wa) as sa:
            await sa.initialize()
            await sa.call_tool("add_to_cart", {"dish_id": safe_dish_id, "quantity": 1, "replace_cart": True})
            user_a_cid = _parse_tool_result(await sa.call_tool("preview_order", {}))["confirmation_id"]

    async with streamablehttp_client(mcp_url, headers={"Authorization": f"Bearer {tok_b}"}) as (rb, wb, _):
        async with ClientSession(rb, wb) as sb:
            await sb.initialize()
            cross = _parse_tool_result(await sb.call_tool("place_order", {"confirmation_id": user_a_cid}))
            assert cross["ok"] is False and cross["code"] == "forbidden_confirmation"
