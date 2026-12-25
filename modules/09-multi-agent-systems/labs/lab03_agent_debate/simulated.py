"""Simulated solvers, so you can measure ensembles without paying for thousands of calls.

THIS IS A SIMULATION. The probabilities below are chosen, not measured from any real model.
It shows how the arithmetic of voting and debate behaves when errors are independent or
shared. Whether real models behave like this on your task is a question for your own evals.
"""

import hashlib
import random
import re

from pydantic import BaseModel

from aiprep import LLM, LLMResponse, Usage
from aiprep.llm import as_messages

QUESTIONS = {f"Q{i}: what is {i} * 7 + 3?": str(i * 7 + 3) for i in range(1, 201)}


class SimulatedSolver(LLM):
    """Answers a known question correctly some of the time.

    accuracy     chance a first answer is right
    shared_bias  chance a wrong first answer is the same wrong answer every solver gives
    insight      chance of recognising the right answer when a peer shows it
    conformity   otherwise, chance of adopting the most common peer answer
    """

    def __init__(self, seed: int, *, accuracy=0.6, shared_bias=0.0, insight=0.0, conformity=0.5):
        self.model = f"sim-{seed}"
        self.seed, self.accuracy, self.shared_bias = seed, accuracy, shared_bias
        self.insight, self.conformity = insight, conformity

    def complete(self, messages, *, system="", tools=(), schema=None, max_tokens=16_000):
        prompt = as_messages(messages)[-1].content
        question = next(q for q in QUESTIONS if q in prompt)
        truth = QUESTIONS[question]
        # Seeding from the prompt makes each answer reproducible whatever the thread timing.
        digest = hashlib.sha256(f"{self.seed}|{prompt}".encode()).digest()
        rng = random.Random(digest)
        own = re.search(r"Your previous answer: (\S+)", prompt)
        peers = re.findall(r"Peer answer: (\S+)", prompt)
        if own and peers:
            answer = own[1]
            if truth in peers and rng.random() < self.insight:
                answer = truth
            elif rng.random() < self.conformity:
                top = max(map(peers.count, peers))
                answer = rng.choice(sorted({p for p in peers if peers.count(p) == top}))
        elif rng.random() < self.accuracy:
            answer = truth
        elif rng.random() < self.shared_bias:
            answer = str(int(truth) + 1)
        else:
            answer = str(int(truth) + rng.randint(2, 30))
        body = {"reasoning": "simulated", "answer": answer}
        text = schema(**body).model_dump_json() if issubclass(schema or str, BaseModel) else answer
        return LLMResponse(text, usage=Usage(len(prompt) // 4, 40), model=self.model)
