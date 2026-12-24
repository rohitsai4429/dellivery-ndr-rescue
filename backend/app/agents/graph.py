from langgraph.graph import END, START, StateGraph

from app.agents.nodes import process_conversation_turn
from app.agents.safety import safety_engine
from app.agents.state import AgentState
from app.agents.validators import business_validator


async def safety_check_node(state: AgentState) -> dict:
    text = state.get("customer_message", "")
    known_values = state.get("known_pii") or None
    safety = safety_engine.mask_pii(text, known_values=known_values)
    updates: dict = {
        "masked_message": safety.masked_text,
    }
    if safety.opted_out:
        updates["opted_out"] = True
        updates["intent"] = "opt_out"
        updates["pending_action"] = "opt_out"
        updates["pending_payload"] = {"reason": "Customer requested STOP"}
        updates["confirmation_received"] = False
    return updates


def route_after_safety(state: AgentState) -> str:
    if state.get("opted_out"):
        return "opt_out_reply"
    return "process_turn"


async def opt_out_reply_node(state: AgentState) -> dict:
    next_state = await process_conversation_turn(dict(state))
    return dict(next_state)


async def process_turn_node(state: AgentState) -> dict:
    next_state = await process_conversation_turn(dict(state))
    return dict(next_state)


async def validate_policy_node(state: AgentState) -> dict:
    """Defense-in-depth validator ensuring no unvalidated action is confirmed."""
    action = state.get("pending_action")
    payload = state.get("pending_payload") or {}
    if action and state.get("confirmation_received"):
        result = business_validator.validate(action, payload)
        if not result.valid:
            return {
                "confirmation_received": False,
                "validation_errors": result.errors,
                "missing_fields": result.missing_fields,
            }
    return {}


async def finalize_reply_node(state: AgentState) -> dict:
    replies = list(state.get("replies") or [])
    return {"replies": replies}


def build_conversation_graph():
    workflow = StateGraph(AgentState)
    workflow.add_node("safety_check", safety_check_node)
    workflow.add_node("opt_out_reply", opt_out_reply_node)
    workflow.add_node("process_turn", process_turn_node)
    workflow.add_node("validate_policy", validate_policy_node)
    workflow.add_node("finalize_reply", finalize_reply_node)

    workflow.add_edge(START, "safety_check")
    workflow.add_conditional_edges(
        "safety_check",
        route_after_safety,
        {
            "opt_out_reply": "opt_out_reply",
            "process_turn": "process_turn",
        },
    )
    workflow.add_edge("opt_out_reply", "finalize_reply")
    workflow.add_edge("process_turn", "validate_policy")
    workflow.add_edge("validate_policy", "finalize_reply")
    workflow.add_edge("finalize_reply", END)
    return workflow.compile()


conversation_graph = build_conversation_graph()


async def run_conversation_turn(state: dict) -> dict:
    """Execute one turn through the compiled LangGraph workflow."""
    result = await conversation_graph.ainvoke(dict(state))
    return dict(result)
