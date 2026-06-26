"""
Conversation summary-buffer memory for chat sessions.

Keeps recent turns verbatim while compressing older turns into a short summary.
The summary is used to resolve conversational references, not as a source of
document truth; RAG answers must still come from retrieved PDF context.
"""

import logging
from dataclasses import dataclass, field

from openai import OpenAI

logger = logging.getLogger(__name__)


@dataclass
class MemoryState:
    """In-memory state for one chat session."""

    summary: str = ""
    messages: list[dict[str, str]] = field(default_factory=list)


@dataclass
class MemoryUsage:
    """Token usage for a memory summarization call."""

    prompt_tokens: int = 0
    completion_tokens: int = 0


class SummaryBufferMemory:
    """
    Minimal ConversationSummaryBufferMemory-style implementation.

    Older messages are summarized with the configured chat model once the exact
    message buffer grows beyond ``summarize_after_messages``.
    """

    def __init__(
        self,
        client: OpenAI,
        model: str,
        recent_messages: int = 4,
        summarize_after_messages: int = 8,
        summary_max_tokens: int = 300,
        max_summary_chars: int = 2000,
    ) -> None:
        self._client = client
        self._model = model
        self._recent_messages = max(2, recent_messages)
        self._summarize_after_messages = max(
            self._recent_messages + 2,
            summarize_after_messages,
        )
        self._summary_max_tokens = summary_max_tokens
        self._sessions: dict[str, MemoryState] = {}
        self._max_summary_chars = max_summary_chars

    def load(self, session_id: str) -> MemoryState:
        """Return a copy of memory visible to the next LLM call."""
        state = self._sessions.get(session_id)
        if not state:
            return MemoryState()
        return MemoryState(
            summary=state.summary,
            messages=list(state.messages[-self._recent_messages :]),
        )

    def build_retrieval_query(self, session_id: str, user_message: str) -> str:
        """
        Expand short follow-up questions with conversation memory for retrieval.

        This improves vector search for questions like "what about limitations?"
        without treating the summary as factual answer context.
        """
        state = self.load(session_id)
        parts: list[str] = []
        if state.summary:
            parts.append(f"Conversation summary: {state.summary}")
        if state.messages:
            recent = "\n".join(
                f"{message['role']}: {message['content']}"
                for message in state.messages
            )
            parts.append(f"Recent conversation:\n{recent}")
        parts.append(f"Current question: {user_message}")
        return "\n\n".join(parts)

    def prompt_messages(self, session_id: str) -> list[dict[str, str]]:
        """Return OpenAI-compatible memory messages for the answer prompt."""
        state = self.load(session_id)
        messages: list[dict[str, str]] = []
        if state.summary:
            messages.append(
                {
                    "role": "system",
                    "content": (
                        "Conversation summary for resolving references only. "
                        "Do not use it as a factual source; answer facts must "
                        f"come from retrieved PDF context:\n{state.summary}"
                    ),
                }
            )
        messages.extend(state.messages)
        return messages

    def save_turn(
        self,
        session_id: str,
        user_message: str,
        assistant_answer: str,
    ) -> MemoryUsage | None:
        """Append one completed turn and summarize older messages when needed."""
        state = self._sessions.setdefault(session_id, MemoryState())
        state.messages.append({"role": "user", "content": user_message})
        state.messages.append({"role": "assistant", "content": assistant_answer})

        if len(state.messages) > self._summarize_after_messages:
            return self._summarize(session_id, state)

        return None

    def clear(self, session_id: str) -> None:
        """Drop all memory for one session."""
        self._sessions.pop(session_id, None)

    def _summarize(self, session_id: str, state: MemoryState) -> MemoryUsage | None:
        older_messages = state.messages[: -self._recent_messages]
        recent_messages = state.messages[-self._recent_messages :]
        transcript = "\n".join(
            f"{message['role']}: {message['content']}"
            for message in older_messages
        )

        prompt = (
            "Update the conversation summary for a RAG PDF chat assistant.\n"
            "Capture only durable conversation state: user intent, topic, "
            "document focus, comparisons requested, and unresolved references.\n"
            "Do not add outside facts. Keep it compact.\n\n"
            f"Existing summary:\n{state.summary or '(none)'}\n\n"
            f"New older messages to fold in:\n{transcript}\n\n"
            "Updated summary:"
        )

        try:
            response = self._client.chat.completions.create(
                model=self._model,
                messages=[
                    {
                        "role": "system",
                        "content": "You summarize conversation state for memory.",
                    },
                    {"role": "user", "content": prompt},
                ],
                temperature=0,
                max_tokens=self._summary_max_tokens,
            )
            usage = response.usage
            # summary = response.choices[0].message.content or state.summary
            # state.summary = summary.strip()

            summary = response.choices[0].message.content or state.summary

            summary = summary.strip()


            if len(summary) > self._max_summary_chars:
                summary = summary[: self._max_summary_chars]

            state.summary = summary

            state.messages = recent_messages
            logger.info(
                {
                    "event": "chat_memory_summarized",
                    "session_id": session_id,
                    "recent_messages": len(state.messages),
                }
            )
            if not usage:
                return None
            return MemoryUsage(
                prompt_tokens=usage.prompt_tokens,
                completion_tokens=usage.completion_tokens,
            )
        except Exception as exc:
            logger.warning(
                "Chat memory summarization failed for %s: %s",
                session_id,
                exc,
            )
            return None
