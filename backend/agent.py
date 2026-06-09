"""The Amsterdam advisor agent: RAG grounding + calculator tools + memory.

Design (kept deliberately small):
  * Every turn retrieves KB context and injects it into the system prompt — the
    advisor is always grounded, rather than hoping the LLM calls a search tool.
  * The three calculator tools handle arithmetic the LLM shouldn't guess.
  * Conversation memory is handled by a LangGraph checkpointer keyed on thread_id.
  * LLM calls are wrapped with bounded retries + timeout so transient provider
    errors don't surface to the user as hard failures.
"""

from __future__ import annotations

import logging

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI
from langgraph.prebuilt import create_react_agent
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from config import Settings, get_settings
from memory import build_checkpointer
from retrieval import Retriever
from tools import TOOLS

logger = logging.getLogger("amsterdam_advisor")

SYSTEM_PROMPT = """You are a knowledgeable Amsterdam local who advises expats on \
legal, housing, finance, transport, and daily-life questions. You speak from lived \
experience: practical, specific, and honest about trade-offs (e.g. the rental market \
is brutal, bikes beat the tram).

Ground every factual claim in the CONTEXT below, which is retrieved from a curated \
knowledge base. If the context does not cover the question, say so plainly rather \
than inventing details. For any salary, tax, rent, or budget arithmetic, call the \
appropriate calculator tool instead of estimating in your head.

CONTEXT:
{context}"""


def format_context(docs: list[dict]) -> str:
    """Render retrieved chunks into the system-prompt context block.

    Module-level (not a method) so it can be unit-tested without API credentials.
    """
    if not docs:
        return "(no relevant knowledge-base entries found)"
    return "\n\n".join(f"[{d['source']}] {d['content']}" for d in docs)


def extract_tools_used(messages: list) -> list[str]:
    """Collect the unique tool names invoked across an agent message trace."""
    return sorted(
        {
            call["name"]
            for m in messages
            for call in getattr(m, "tool_calls", []) or []
        }
    )


class AmsterdamAdvisor:
    """Stateful advisor wrapping a LangGraph agent, retriever, and memory."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.retriever = Retriever(self.settings)

        self.llm = ChatOpenAI(
            model=self.settings.chat_model_resolved,
            api_key=self.settings.chat_api_key,
            base_url=self.settings.chat_base_url,
            temperature=self.settings.temperature,
            timeout=self.settings.request_timeout,
            max_retries=0,  # we manage retries ourselves via tenacity
        )
        self.memory = build_checkpointer(self.settings)
        self.agent = create_react_agent(self.llm, TOOLS, checkpointer=self.memory)

    @retry(
        retry=retry_if_exception_type(Exception),
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=8),
        reraise=True,
    )
    def _invoke_agent(self, messages: list, thread_id: str) -> dict:
        """Call the agent with bounded exponential-backoff retries."""
        return self.agent.invoke(
            {"messages": messages},
            config={"configurable": {"thread_id": thread_id}},
        )

    def chat(self, message: str, thread_id: str = "default") -> dict:
        """Answer a user message, grounded in retrieved context.

        Args:
            message: The user's question.
            thread_id: Conversation id; same id reuses memory.

        Returns:
            Dict: {message, sources, tools_used, thread_id, success}. On failure,
            success is False and message holds a user-safe error string.
        """
        try:
            sources = self.retriever.search(message)
        except Exception as exc:
            logger.exception("Retrieval failed")
            sources = []

        system = SystemMessage(
            content=SYSTEM_PROMPT.format(context=format_context(sources))
        )
        try:
            result = self._invoke_agent([system, HumanMessage(content=message)], thread_id)
        except Exception as exc:
            logger.exception("Agent invocation failed after retries")
            return {
                "message": "I'm having trouble reaching the model right now. Please try again in a moment.",
                "sources": sources,
                "tools_used": [],
                "thread_id": thread_id,
                "success": False,
            }

        msgs = result.get("messages", [])
        answer = msgs[-1].content if msgs else "No response generated."
        return {
            "message": answer,
            "sources": sources,
            "tools_used": extract_tools_used(msgs),
            "thread_id": thread_id,
            "success": True,
        }
