"""Milestone 6: the HTTP API.

No `from __future__ import annotations` here: FastAPI must evaluate the annotations of routes
defined inside `create_app`, and as strings they could not refer to its local names.
"""

import hashlib
from collections.abc import Mapping

from fastapi import FastAPI
from pydantic import BaseModel

from .models import Conflict, InvalidMessage, NotAllowed, NotFound, Principal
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
    raise NotImplementedError("Milestone 6: build the API")
