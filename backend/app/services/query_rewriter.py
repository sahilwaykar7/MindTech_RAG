"""
Query rewriting service.

Converts conversational follow-up questions into standalone retrieval queries.

Example:

User: Explain self-attention

User: What are its limitations?

↓

What are the limitations of self-attention?
"""

import logging
from dataclasses import dataclass

from openai import OpenAI

logger = logging.getLogger(__name__)


FOLLOW_UP_TERMS = {
    "it",
    "its",
    "they",
    "them",
    "their",
    "this",
    "that",
    "those",
    "these",
    "former",
    "latter",
    "he",
    "she",
    "him",
    "her",
    "there",
    "such",
    "earlier", 
    "above", 
    "mentioned", 
    "discussed",
    "previous", 
    "previously", 
    "said", 
    "stated",
    "first", 
    "second", 
    "both", 
    "latter", 
    "former",
    "again", 
    "also", 
    "same", 
    "another", 
    "other",
}


@dataclass
class QueryRewriteResult:
    query: str
    prompt_tokens: int = 0
    completion_tokens: int = 0


class QueryRewriter:
    """Rewrite conversational questions into standalone retrieval queries."""

    def __init__(
        self,
        client: OpenAI,
        model: str,
    ) -> None:
        self._client = client
        self._model = model

    # def needs_rewrite(self, question: str) -> bool:

    #     words = {
    #         token.strip(".,?!").lower()
    #         for token in question.split()
    #     }

    #     if words & FOLLOW_UP_TERMS:
    #         return True

    #     if len(question.split()) <= 6:
    #         return True

    #     return False

    def needs_rewrite(self, question: str) -> bool:
        """
        Determine whether query rewriting is required.

        Rewrite only when the question contains
        conversational references such as:
        it, its, they, this, that...
        """

        words = {
            token.strip(".,?!").lower()
            for token in question.split()
        }

        should_rewrite = bool(
            words & FOLLOW_UP_TERMS
        )

        if not should_rewrite:
            logger.info(
                {
                    "event": "query_rewrite_skipped",
                    "question": question,
                }
            )

        return should_rewrite


    def rewrite(
        self,
        summary: str,
        recent_messages: list[dict[str, str]],
        question: str,
    ) -> QueryRewriteResult:
        """Return a standalone retrieval query."""

        conversation = "\n".join(
            f"{message['role']}: {message['content']}"
            for message in recent_messages[-4:]
        )

        prompt = f"""
        You are a retrieval query rewriter.

        Rewrite the user's question into a standalone search query.

        Rules:
        - Resolve ALL references including:
        * Pronouns: it, its, they, them, this, that
        * Conversational references: "we discussed", "you mentioned", 
            "earlier", "the first paper", "the second paper",
            "the previous answer", "the sub-layer we discussed"
        * Ordinal references: "first", "second", "both papers"

        - For document references like "first paper" or "second paper",
        use the actual document title from conversation history if available.

        - Prefer resolving references using the MOST RECENT topic discussed.

        - Use older conversation only if the recent messages
        do not contain a clear subject.

        - Resolve references such as:
        it, its, they, them, this, that,
        those, these, former, latter.

        - If multiple entities are possible,
        prefer the most recently discussed entity.

        - If ambiguity remains,
        keep the original wording.

        - Do not answer the question.

        - Return ONLY the rewritten query.

        - Maximum 30 words.

        Recent Conversation:
        {conversation}

        Current Question:
        {question}
        """


        logger.info(
        {
            "event": "query_rewrite_started",
            "original_question": question,
        }
        )

        response = self._client.chat.completions.create(
            model=self._model,
            temperature=0,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You rewrite conversational questions into "
                        "standalone retrieval queries."
                    ),
                },
                {
                    "role": "user",
                    "content": prompt,
                },
            ],
        )

        # return response.choices[0].message.content.strip()

        rewritten_query = (
            response.choices[0]
            .message
            .content
            .strip()
        )
        usage = response.usage

        logger.info(
            {
                "event": "query_rewrite_completed",
                "original_question": question,
                "rewritten_question": rewritten_query,
            }
        )

        return QueryRewriteResult(
            query=rewritten_query,
            prompt_tokens=usage.prompt_tokens if usage else 0,
            completion_tokens=usage.completion_tokens if usage else 0,
        )
