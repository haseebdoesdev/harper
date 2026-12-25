"""Memory that outlives a conversation: extract, reconcile, retrieve, forget."""

# ruff: noqa: F401  (you will need these imports as you fill in the steps)

from __future__ import annotations

import json
import sqlite3
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Literal

import numpy as np
from pydantic import BaseModel, Field

from aiprep import LLM, Embedder, HashEmbedder, Message, get_llm

DAY = 86_400.0


@dataclass
class Memory:
    id: int
    text: str
    importance: int
    created: float
    last_used: float
    score: float = 0.0


class Candidate(BaseModel):
    text: str = Field(description="One self-contained fact, third person: 'The user is vegetarian'")
    importance: int = Field(description="1 (trivial) to 10 (must never be forgotten)")


class Extraction(BaseModel):
    memories: list[Candidate]


class Decision(BaseModel):
    action: Literal["add", "replace", "delete", "skip"]
    target_id: int | None = Field(description="Existing memory to replace or delete, else null")


EXTRACT_SYSTEM = """Extract facts about the user that will still be useful in a different
conversation weeks from now: preferences, constraints, ongoing projects, decisions.
Only use what the user said. Ignore small talk, one-off details and anything the assistant
guessed. Never extract passwords, card numbers or other secrets. An empty list is a good answer."""

DECIDE_SYSTEM = """Compare a new fact with existing memories about the same user.
add: it is new. replace: it updates or corrects an existing memory.
delete: it says an existing memory is no longer true and there is nothing to store instead.
skip: an existing memory already says it."""


class MemoryStore:
    """Memories in SQLite. Every method takes a user id, so users cannot see each other."""

    def __init__(
        self,
        path: str = ":memory:",
        embedder: Embedder | None = None,
        clock: Callable[[], float] = time.time,
    ):
        self.embedder = embedder or HashEmbedder()
        self.clock = clock
        self.db = sqlite3.connect(path)
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS memories (id INTEGER PRIMARY KEY, user_id TEXT NOT NULL,"
            " text TEXT NOT NULL, importance INTEGER NOT NULL, created REAL NOT NULL,"
            " last_used REAL NOT NULL, vector BLOB NOT NULL)"
        )

    def add(self, user_id: str, text: str, importance: int = 5) -> int:
        """Store a memory and return its id."""
        raise NotImplementedError(
            "Step 1: embed the text, clamp importance to 1..10, insert a row, return its id"
        )

    def all(self, user_id: str) -> list[Memory]:
        """Every memory of this user, oldest first."""
        raise NotImplementedError("Step 1: select this user's rows in id order")

    def delete(self, user_id: str, memory_id: int) -> bool:
        """Delete one of this user's memories. False if there is no such memory."""
        raise NotImplementedError("Step 1: delete by id AND user, report whether a row went away")

    def similar(self, user_id: str, text: str, k: int = 3) -> list[Memory]:
        """The k most similar memories by meaning alone. Does not count as a use."""
        return self._rank(user_id, text, lambda m, relevance: relevance)[:k]

    def search(
        self, user_id: str, query: str, k: int = 5, half_life_days: float = 30.0
    ) -> list[Memory]:
        """The k best memories by relevance, recency and importance. Marks them as used."""
        raise NotImplementedError(
            "Step 2: relevance + 0.3 * recency + 0.3 * importance / 10, then update last_used"
        )

    def forget_stale(
        self, user_id: str, max_idle_days: float = 90, keep_importance: int = 8
    ) -> int:
        """Delete memories unused for `max_idle_days`, unless they are important."""
        raise NotImplementedError("Step 3: delete rows that are idle and not important")

    def _rank(
        self, user_id: str, text: str, score: Callable[[Memory, float], float]
    ) -> list[Memory]:
        """All of the user's memories with `score(memory, cosine similarity)` set, best first."""
        raise NotImplementedError("Step 2: score every memory of this user, best first")


def extract(llm: LLM, messages: Sequence[Message]) -> list[Candidate]:
    """Durable facts from what the user said."""
    raise NotImplementedError("Step 4: send only the user's messages, parse an Extraction")


def remember(llm: LLM, store: MemoryStore, user_id: str, candidate: Candidate) -> str:
    """Reconcile one candidate with what is stored. Returns the action taken."""
    raise NotImplementedError(
        "Step 5: find similar memories, get a Decision, check target_id, apply it"
    )


def memory_block(memories: Sequence[Memory]) -> str:
    """Memories formatted for a prompt, marked as background data."""
    raise NotImplementedError("Step 6: list the memories inside <memories>, marked as background")


class MemoryAssistant:
    """A chat assistant that remembers its user between sessions."""

    def __init__(self, llm: LLM, store: MemoryStore, user_id: str):
        self.llm = llm
        self.store = store
        self.user_id = user_id
        self.history: list[Message] = []
        self._said: list[Message] = []

    def chat(self, text: str) -> str:
        """Answer one message, using memories relevant to it."""
        raise NotImplementedError(
            "Step 6: search, attach memories to the new user turn, complete, record"
        )

    def end_session(self) -> list[str]:
        """Store what was learned and start fresh. Returns the actions taken."""
        raise NotImplementedError("Step 6: extract from what the user said, remember each, reset")


def main() -> None:
    llm = get_llm(
        fallback=[
            "Noted! Try a mushroom risotto.",
            Extraction(memories=[Candidate(text="The user is vegetarian", importance=8)]),
            "Good to know. How about grilled fish tacos?",
            Extraction(memories=[Candidate(text="The user now eats fish", importance=8)]),
            Decision(action="replace", target_id=1),
        ]
    )
    store = MemoryStore()
    for text in (
        "I'm vegetarian. What should I cook tonight?",
        "Dinner idea? By the way I'm not vegetarian any more, I eat fish now.",
    ):
        assistant = MemoryAssistant(llm, store, "ada")
        print(f"user: {text}\nassistant: {assistant.chat(text)}")
        print(f"memory actions: {assistant.end_session()}")
        print(f"stored: {[m.text for m in store.all('ada')]}\n")


if __name__ == "__main__":
    main()
