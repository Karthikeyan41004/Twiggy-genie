"""Tests for Genie AI agent multi-turn orchestration, confirmation gating, and tool selection."""

from __future__ import annotations

import pytest

from twiggy import agent, core
from twiggy.mcp_server import create_mcp_server
from twiggy.schemas import EvalTokenRequest


@pytest.mark.asyncio
async def test_agent_multi_turn_search_update_preview_confirm(temp_db: str) -> None:
    tok = core.create_eval_user_and_token(
        EvalTokenRequest(diet="veg", allergens=["peanut"], city="Bengaluru", budget=500),
        db_path=temp_db,
    ).token
    user = core.authenticate_token(tok, db_path=temp_db)
    mcp = create_mcp_server()

    # Turn 1: Search spicy veg -> model calls search_restaurants and returns recommendations
    turn1_calls = iter(
        [
            ("", [("search_restaurants", {"city": "Bengaluru", "min_spice": 3, "max_price": 300})], {"prompt_tokens": 100, "completion_tokens": 20}),
            ("Here are safe spicy vegetarian options under ₹300.", [], {"prompt_tokens": 200, "completion_tokens": 30}),
        ]
    )
    resp1, _ = await agent.run_agent_turn(
        mcp=mcp,
        user=user,
        message="Find spicy vegetarian food under ₹300.",
        db_path=temp_db,
        llm_step_fn=lambda **_: next(turn1_calls),
    )
    assert resp1.tool_trace[0].tool == "search_restaurants"
    assert len(resp1.recommended_dishes) >= 1
    chosen_dish = resp1.recommended_dishes[0].id
    sid = resp1.session_id

    # Turn 2: Attempt to call place_order WITHOUT user confirmation -> blocked by code!
    turn2_calls = iter(
        [
            ("", [("add_to_cart", {"dish_id": chosen_dish, "quantity": 2}), ("preview_order", {}), ("place_order", {})], {"prompt_tokens": 150, "completion_tokens": 25}),
            ("I added 2 to your cart and generated a preview. Please say yes to confirm.", [], {"prompt_tokens": 220, "completion_tokens": 30}),
        ]
    )
    resp2, _ = await agent.run_agent_turn(
        mcp=mcp,
        user=user,
        session_id=sid,
        message="Make it two.",
        db_path=temp_db,
        llm_step_fn=lambda **_: next(turn2_calls),
    )
    assert resp2.placed_order is None
    assert resp2.needs_confirmation is True
    assert resp2.order_preview is not None
    assert resp2.cart is not None and resp2.cart.item_count == 2
    # place_order tool call was explicitly blocked in code
    po_trace = [t for t in resp2.tool_trace if t.tool == "place_order"]
    assert po_trace and po_trace[0].status == "error"

    # Turn 3: User says "Yes, place the order." -> now succeeds with pending confirmation ID!
    turn3_calls = iter(
        [
            ("", [("place_order", {"confirmation_id": resp2.order_preview.confirmation_id})], {"prompt_tokens": 120, "completion_tokens": 15}),
            ("Your order has been placed!", [], {"prompt_tokens": 160, "completion_tokens": 15}),
        ]
    )
    resp3, _ = await agent.run_agent_turn(
        mcp=mcp,
        user=user,
        session_id=sid,
        message="Yes, place the order.",
        db_path=temp_db,
        llm_step_fn=lambda **_: next(turn3_calls),
    )
    assert resp3.placed_order is not None
    assert resp3.placed_order.status == "PLACED"

    # Sessions & messages persisted per user
    sessions = agent.list_sessions(user, db_path=temp_db)
    assert len(sessions) == 1
    assert sessions[0].message_count == 6


@pytest.mark.asyncio
async def test_agent_missing_gemini_key_fails_honestly(temp_db: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    from twiggy.config import clear_settings_cache

    clear_settings_cache()
    tok = core.create_eval_user_and_token(
        EvalTokenRequest(diet="veg", allergens=[], city="Pune", budget=400),
        db_path=temp_db,
    ).token
    user = core.authenticate_token(tok, db_path=temp_db)
    mcp = create_mcp_server()
    with pytest.raises(core.CommerceError) as exc:
        await agent.run_agent_turn(mcp=mcp, user=user, message="hi", db_path=temp_db)
    assert exc.value.code == "gemini_not_configured"


@pytest.mark.asyncio
async def test_agent_interactions_api_multi_step_tool_loop(
    temp_db: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from types import SimpleNamespace
    from twiggy.config import clear_settings_cache

    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-4-hydrogen")
    monkeypatch.setenv("GEMINI_API_MODE", "interactions")
    clear_settings_cache()

    calls_seen: list[dict[str, object]] = []
    responses = iter(
        [
            SimpleNamespace(
                id="int_step_1",
                steps=[
                    SimpleNamespace(
                        type="function_call",
                        id="call_search_1",
                        name="search_restaurants",
                        arguments={"city": "Bengaluru", "max_price": 300},
                    )
                ],
                output_text=None,
                usage=SimpleNamespace(total_input_tokens=110, total_output_tokens=25),
            ),
            SimpleNamespace(
                id="int_step_2",
                steps=[
                    SimpleNamespace(
                        type="model_output",
                        content=[
                            SimpleNamespace(
                                type="text",
                                text="Found safe options in Bengaluru via gemini-4-hydrogen.",
                            )
                        ],
                    )
                ],
                output_text="Found safe options in Bengaluru via gemini-4-hydrogen.",
                usage=SimpleNamespace(total_input_tokens=210, total_output_tokens=30),
            ),
        ]
    )

    class _FakeInteractions:
        def create(self, **kwargs: object) -> object:
            calls_seen.append(kwargs)
            return next(responses)

    class _FakeClient:
        def __init__(self, api_key: str) -> None:
            assert api_key == "test-key"
            self.interactions = _FakeInteractions()

    import google.genai as genai_mod

    monkeypatch.setattr(genai_mod, "Client", _FakeClient)

    tok = core.create_eval_user_and_token(
        EvalTokenRequest(diet="veg", allergens=["peanut"], city="Bengaluru", budget=500),
        db_path=temp_db,
    ).token
    user = core.authenticate_token(tok, db_path=temp_db)
    mcp = create_mcp_server()

    resp, tokens = await agent.run_agent_turn(
        mcp=mcp,
        user=user,
        message="Find veg food under ₹300.",
        db_path=temp_db,
    )

    assert len(calls_seen) == 2
    assert calls_seen[0]["model"] == "gemini-4-hydrogen"
    assert "previous_interaction_id" not in calls_seen[0]
    first_input = calls_seen[0]["input"]
    assert isinstance(first_input, list) and first_input[0]["type"] == "user_input"
    first_tools = calls_seen[0]["tools"]
    assert isinstance(first_tools, list) and first_tools[0]["type"] == "function"

    assert calls_seen[1]["previous_interaction_id"] == "int_step_1"
    second_input = calls_seen[1]["input"]
    assert isinstance(second_input, list)
    assert second_input[0]["type"] == "function_result"
    assert second_input[0]["call_id"] == "call_search_1"
    assert second_input[0]["name"] == "search_restaurants"
    assert second_input[0]["is_error"] is False

    assert resp.model_used == "gemini-4-hydrogen"
    assert resp.reply == "Found safe options in Bengaluru via gemini-4-hydrogen."
    assert resp.tool_trace[0].tool == "search_restaurants"
    assert len(resp.recommended_dishes) >= 1
    assert tokens == {"prompt_tokens": 320, "completion_tokens": 55}


def test_extract_interaction_output_supports_steps_and_output_text() -> None:
    from types import SimpleNamespace

    interaction = SimpleNamespace(
        outputs=None,
        steps=[
            SimpleNamespace(
                function_calls=[
                    SimpleNamespace(id="fc_1", name="view_cart", args={"include_fees": True})
                ],
                output_text=None,
            )
        ],
        output_text="Fallback reply",
        usage=SimpleNamespace(total_input_tokens=40, total_output_tokens=10),
    )
    text, tool_calls, usage = agent._extract_interaction_output(interaction)
    assert text == "Fallback reply"
    assert tool_calls == [("view_cart", {"include_fees": True}, "fc_1")]
    assert usage == {"prompt_tokens": 40, "completion_tokens": 10}
