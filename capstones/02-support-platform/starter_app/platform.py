"""Milestone 5b: one customer message, from arrival to reply."""

from __future__ import annotations

import asyncio
from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass

from aiprep import Message, Tracer

from .agent import SupportAgent
from .knowledge import KnowledgeBase
from .models import ChatReply, NotFound, Principal, Tenant
from .refunds import RefundService
from .store import Store


@dataclass(frozen=True)
class Trace:
    tenant_id: str
    flags: list[str]
    tracer: Tracer


class SupportPlatform:
    """Conversations and traces are kept in memory. See the extensions for a real store."""

    def __init__(
        self,
        agent: SupportAgent,
        tenants: Mapping[str, Tenant],
        store: Store,
        refunds: RefundService,
        knowledge: KnowledgeBase,
    ):
        self.agent = agent
        self.tenants = tenants
        self.store = store
        self.refunds = refunds
        self.knowledge = knowledge
        self._conversations: dict[tuple[str, str, str], list[Message]] = {}
        self._locks: defaultdict[tuple[str, str, str], asyncio.Lock] = defaultdict(asyncio.Lock)
        self._traces: dict[str, Trace] = {}

    async def chat(
        self, principal: Principal, message: str, conversation_id: str = ""
    ) -> ChatReply:
        """Answer one message.

        1. Check and redact the input. A bad message raises before anything is stored.
        2. Load the history. Its key includes the tenant and user, so sending somebody else's
           conversation id opens a new, empty conversation. Use a new uuid4 hex if none given.
        3. Build a server for this principal, `connect` to it and run the agent.
        4. If the reply has output problems, replace it with `HANDOFF`, in the history too:
           the model must not build on something the customer never saw.
        5. Save the history. Save a `Trace` under a new id even when the agent fails, since
           failures are what traces are for.

        `flags` are the output problems, plus `possible_injection` if this turn looks like
        one. Hold the conversation's lock from step 2 on: two messages sent quickly would
        otherwise both start from the same history, and one would be lost.
        """
        raise NotImplementedError("Milestone 5: handle one message")

    def trace(self, staff: Principal, trace_id: str) -> Trace:
        """A trace from the staff member's own tenant. Provided."""
        trace = self._traces.get(trace_id)
        if trace is None or trace.tenant_id != staff.tenant_id:
            raise NotFound(f"no trace {trace_id!r}")
        return trace
