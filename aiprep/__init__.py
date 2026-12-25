"""aiprep: the small, readable toolkit the course is built on.

Nothing here is magic. Module 03 has you build the tool decorator and agent loop
yourself, module 04 the vector store; later modules import these reference versions.
"""

from aiprep.agent import Agent, AgentResult, StepLimitExceeded
from aiprep.embeddings import Embedder, HashEmbedder, OpenAIEmbedder
from aiprep.llm import LLM, AnthropicLLM, FakeLLM, OpenAILLM, call, get_llm
from aiprep.tools import Tool, ToolRegistry, tool
from aiprep.tracing import Span, Tracer
from aiprep.types import LLMError, LLMResponse, Message, ToolCall, Usage
from aiprep.vectorstore import Hit, VectorStore

__all__ = [
    "LLM", "Agent", "AgentResult", "AnthropicLLM", "Embedder", "FakeLLM", "HashEmbedder", "Hit",
    "LLMError", "LLMResponse", "Message", "OpenAIEmbedder", "OpenAILLM", "Span",
    "StepLimitExceeded", "Tool", "ToolCall", "ToolRegistry", "Tracer", "Usage", "VectorStore",
    "call", "get_llm", "tool",
]  # fmt: skip
