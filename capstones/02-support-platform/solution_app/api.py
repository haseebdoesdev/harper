"""Milestone 6: the HTTP API.

No `from __future__ import annotations` here: FastAPI must evaluate the annotations of routes
defined inside `create_app`, and as strings they could not refer to its local names.
"""

import hashlib
from collections.abc import Mapping
from dataclasses import asdict
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel

from aiprep import LLMError

from .models import Conflict, InvalidMessage, NotAllowed, NotFound, Principal, SupportError
from .platform import SupportPlatform

STATUS = {InvalidMessage: 422, NotAllowed: 403, NotFound: 404, Conflict: 409}


class ChatRequest(BaseModel):
    message: str
    conversation_id: str = ""


class Decision(BaseModel):
    approve: bool


def hash_token(token: str) -> str:
    """Store this, not the token, so that a leaked table is not a set of working keys. Provided."""
    return hashlib.sha256(token.encode()).hexdigest()


def create_app(platform: SupportPlatform, tokens: Mapping[str, Principal]) -> FastAPI:
    """Build the app. `tokens` maps `hash_token(token)` to who the token belongs to.

    | Route | Who | Returns |
    |---|---|---|
    | GET /healthz | anyone | `{"status": "ok"}` |
    | POST /v1/chat | customers | reply, conversation_id, trace_id |
    | GET /v1/refunds?status= | staff | their tenant's refunds |
    | POST /v1/refunds/{refund_id}/decision | staff | the refund |
    | GET /v1/traces/{trace_id} | staff | flags and an indented span tree |

    A missing or unknown token is 401 and the wrong role is 403. A `SupportError` maps to
    `STATUS` with its message as `detail`. An `LLMError` is 503 with a general message: the
    details are for our logs. Do not return `flags` to customers, as that would tell an
    attacker which attempts were noticed.
    """
    app = FastAPI(title="Support platform")
    bearer = HTTPBearer(auto_error=False)

    def authenticate(
        credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    ) -> Principal:
        principal = tokens.get(hash_token(credentials.credentials)) if credentials else None
        if principal is None:
            raise HTTPException(401, "invalid token", {"WWW-Authenticate": "Bearer"})
        return principal

    def require(role: str):
        def check(principal: Annotated[Principal, Depends(authenticate)]) -> Principal:
            if principal.role != role:
                raise HTTPException(403, f"only {role} accounts can do this")
            return principal

        return Depends(check)

    @app.exception_handler(SupportError)
    async def support_error(_: Request, e: SupportError) -> JSONResponse:
        return JSONResponse({"detail": str(e)}, STATUS.get(type(e), 400))

    @app.exception_handler(LLMError)
    async def llm_error(_: Request, e: LLMError) -> JSONResponse:
        return JSONResponse({"detail": "the assistant is unavailable, try again shortly"}, 503)

    @app.get("/healthz")
    async def healthz() -> dict:
        return {"status": "ok"}

    @app.post("/v1/chat")
    async def chat(body: ChatRequest, principal: Annotated[Principal, require("customer")]) -> dict:
        reply = await platform.chat(principal, body.message, body.conversation_id)
        return {
            "reply": reply.text,
            "conversation_id": reply.conversation_id,
            "trace_id": reply.trace_id,
        }

    @app.get("/v1/refunds")
    def list_refunds(staff: Annotated[Principal, require("staff")], status: str = "") -> list[dict]:
        return [asdict(r) for r in platform.store.refunds(staff.tenant_id, status=status)]

    @app.post("/v1/refunds/{refund_id}/decision")
    def decide(
        refund_id: int, body: Decision, staff: Annotated[Principal, require("staff")]
    ) -> dict:
        return asdict(platform.refunds.decide(staff, refund_id, body.approve))

    @app.get("/v1/traces/{trace_id}")
    def trace(trace_id: str, staff: Annotated[Principal, require("staff")]) -> dict:
        found = platform.trace(staff, trace_id)
        return {"flags": found.flags, "tree": found.tracer.tree()}

    return app
