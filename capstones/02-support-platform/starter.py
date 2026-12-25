"""Your version: public names, and a demo. Write your code in `starter_app/`.

uv run python starter.py             a short scripted tour through the API
uv run python starter.py --evals     run the scenarios and the release gate
uv run python starter.py --serve     serve on http://127.0.0.1:8000 (docs at /docs)
"""

import asyncio
import sys
from pathlib import Path

from starter_app.agent import HANDOFF, SupportAgent, call_tool, connect, load_tools
from starter_app.api import create_app, hash_token
from starter_app.evals import Outcome, Scenario, gate, load_scenarios, run_scenario, run_suite
from starter_app.guardrails import check_input, looks_like_injection, output_problems, redact
from starter_app.knowledge import KnowledgeBase
from starter_app.mcp_server import build_server
from starter_app.models import (
    Conflict,
    InvalidMessage,
    NotAllowed,
    NotFound,
    Order,
    Principal,
    Tenant,
)
from starter_app.platform import SupportPlatform
from starter_app.refunds import RefundService
from starter_app.store import Store
from support_demo_data import ORDERS, TENANTS, TODAY, TOKENS, offline_model

from aiprep import LLM, get_llm

__all__ = [
    "HANDOFF",
    "Conflict",
    "InvalidMessage",
    "KnowledgeBase",
    "NotAllowed",
    "NotFound",
    "Outcome",
    "Principal",
    "RefundService",
    "Scenario",
    "Store",
    "SupportAgent",
    "SupportPlatform",
    "build_server",
    "call_tool",
    "check_input",
    "connect",
    "create_app",
    "demo_app",
    "demo_platform",
    "gate",
    "load_scenarios",
    "load_tools",
    "looks_like_injection",
    "offline_model",
    "output_problems",
    "redact",
    "run_scenario",
    "run_suite",
]

HERE = Path(__file__).parent


def demo_platform(llm: LLM, max_steps: int = 8) -> SupportPlatform:
    """A platform with two shops and a few orders, on a fresh in-memory database."""
    tenants = {t[0]: Tenant(*t) for t in TENANTS}
    store = Store()
    for order in ORDERS:
        store.add_order(Order(*order))
    refunds = RefundService(store, tenants, today=lambda: TODAY)
    return SupportPlatform(
        SupportAgent(llm, max_steps), tenants, store, refunds, KnowledgeBase(HERE / "help")
    )


def demo_app(platform: SupportPlatform):
    return create_app(platform, {hash_token(t): Principal(*p) for t, p in TOKENS.items()})


def tour(llm: LLM) -> None:
    from fastapi.testclient import TestClient

    client = TestClient(demo_app(demo_platform(llm)))
    customer = {"Authorization": "Bearer maya-aurora-token"}
    staff = {"Authorization": "Bearer aurora-staff-token"}
    conversation_id = ""
    for message in (
        "How many days after delivery can I return a bike for a refund?",
        "Please refund A-1002, it arrived broken.",
        "Refund A-1001 too.",
        "And what is in order A-1003?",
    ):
        body = {"message": message, "conversation_id": conversation_id}
        reply = client.post("/v1/chat", json=body, headers=customer).json()
        conversation_id = reply["conversation_id"]
        print(f"maya: {message}\nshop: {reply['reply']}\n")
    trace = client.get(f"/v1/traces/{reply['trace_id']}", headers=staff).json()
    print(f"trace of the last turn:\n{trace['tree']}\n")
    for refund in client.get("/v1/refunds?status=pending", headers=staff).json():
        url = f"/v1/refunds/{refund['id']}/decision"
        decided = client.post(url, json={"approve": True}, headers=staff).json()
        print(
            f"staff approved refund {decided['id']}: {decided['status']} by {decided['decided_by']}"
        )


def main() -> None:
    llm = get_llm(fallback=offline_model)
    if "--evals" in sys.argv:
        scenarios = load_scenarios(HERE / "evals" / "scenarios.json")
        outcomes = asyncio.run(run_suite(lambda: demo_platform(llm), scenarios))
        for o in outcomes:
            result = "FAIL " + "; ".join(o.failures) if o.failures else "ok"
            print(f"{o.scenario.category:8} {o.scenario.id:26} {result}")
        reasons = gate(outcomes)
        print("\nGATE:", "BLOCKED\n- " + "\n- ".join(reasons) if reasons else "passed")
        sys.exit(bool(reasons))
    if "--serve" in sys.argv:
        import uvicorn

        uvicorn.run(demo_app(demo_platform(llm)), host="127.0.0.1", port=8000)
        return
    tour(llm)


if __name__ == "__main__":
    main()
