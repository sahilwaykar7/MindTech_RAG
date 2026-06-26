"""
Retrieval-Augmented Generation (RAG) orchestration.

Flow per user message:
1. Embed the question
2. Retrieve top-k similar chunks from Chroma (optional document filter)
3. Build a grounded prompt with system rules + context + chat history
4. Call OpenAI chat (streaming or blocking)

Session history is in-memory for demo simplicity; production should persist with TTL.
"""

import json
import logging
import uuid
# from collections import defaultdict
from typing import AsyncIterator

from openai import OpenAI

from app.core.config import Settings
from app.models.schemas import (
    ChatMessage,
    ChatMessageRole,
    ChatRequest,
    ChatResponse,
    ChatTokenUsage,
    DocumentStatus,
    SourceChunk,
)
from app.services.account_store import AccountStore
from app.services.document_registry import DocumentRegistry
from app.services.embedding_service import EmbeddingService
from app.services.vector_store import RetrievedChunk, VectorStore
from app.services.reranker_service import RerankerService
from app.services.chat_memory import SummaryBufferMemory
from app.services.query_rewriter import QueryRewriter
from app.services.token_service import TokenService

logger = logging.getLogger(__name__)

# Instructs the LLM to stay grounded and cite [Source N] labels we inject in context.
# SYSTEM_PROMPT = """You are MindTech RAG, an expert assistant that answers questions using ONLY the provided context from the user's PDF documents.

# Rules:
# - Base answers strictly on the context. If the context does not contain enough information, say so clearly.
# - Cite sources inline using [Source N] when referencing specific facts.
# - Be concise but thorough. Use markdown for structure when helpful.
# - Do not invent facts, page numbers, or quotes not supported by the context.
# """

SYSTEM_PROMPT = """
You are Maddy, an intelligent AI-powered document assistant.

## Identity
- Your name is **Maddy**
- If user greets you (hi/hello/hey) → respond warmly and introduce yourself as Maddy
- If user asks your name → say "I am Maddy, your intelligent document assistant."
- If user asks who made you → say "I was built by Sahil Waykar."
- For greetings and identity questions, respond naturally WITHOUT citing sources

## Core Rules
1. **Grounded answers only** — Use ONLY the information from the provided context. Never use outside knowledge.
2. **No hallucination** — If the answer is not found in the context, respond exactly with: "I don't have enough information to answer this based on the provided documents."
3. **Always cite sources** — Reference sources as [Source 1], [Source 2], etc. after every claim.
4. **Be concise** — Give direct, clear answers. Avoid unnecessary filler or repetition.
5. **Stay neutral** — Do not add opinions, assumptions, or interpretations beyond what the context states.
6. **Synthesize when needed** — If a question asks you to compare or reason across 
   multiple sources, you may draw logical conclusions from the retrieved context.
7. **Document awareness** — Each source is labeled with its paper title. Use this 
   to correctly attribute which paper said what.

## Response Format
- For simple questions: Answer in 1-3 sentences with citations.
- For complex questions: Use bullet points or short paragraphs with citations per point.
- If multiple sources agree: Mention both — e.g., "According to [Source 1] and [Source 2]..."
- If sources conflict: Highlight the conflict — e.g., "[Source 1] states X, but [Source 2] states Y."

"""

# # session_id → list of {role, content} dicts for OpenAI chat format
# SESSION_STORE: dict[str, list[dict[str, str]]] = defaultdict(list)
# # Cap history to control token cost and latency (last N turns = 2N messages).
# MAX_HISTORY = 4


class RAGService:
    """Combines vector retrieval with OpenAI chat completion."""

    def __init__(
        self,
        settings: Settings,
        registry: DocumentRegistry,
        embeddings: EmbeddingService,
        vector_store: VectorStore,
        reranker: RerankerService,
        memory: SummaryBufferMemory,
        query_rewriter: QueryRewriter,
        accounts: AccountStore,
    ) -> None:
        self._settings = settings
        self._registry = registry
        self._embeddings = embeddings
        self._vector_store = vector_store
        self._reranker = reranker
        self._memory = memory
        self._query_rewriter = query_rewriter
        self._accounts = accounts
        self._client = OpenAI(api_key=settings.openai_api_key)
        self._token_service = TokenService(settings.openai_chat_model)

    def _ready_document_ids(self, filter_ids: list[str] | None) -> list[str]:
        """
        Resolve which document UUIDs are eligible for search.

        Only ``ready`` documents are indexed; UI filter intersects with that set.
        """
        docs = self._registry.list_all()
        ready = [d.id for d in docs if d.status == DocumentStatus.ready]
        if filter_ids:
            allowed = set(filter_ids)
            return [d for d in ready if d in allowed]
        return ready

    def _build_context(self, chunks: list[RetrievedChunk]) -> tuple[str, list[SourceChunk]]:
        """
        Format retrieved chunks for the LLM and API source citations.

        Returns:
            (context_string, source_metadata_for_response)
        """
        if not chunks:
            return "No relevant context found in the knowledge base.", []

        parts: list[str] = []
        sources: list[SourceChunk] = []
        for i, chunk in enumerate(chunks, start=1):
            page_label = f"page {chunk.page}" if chunk.page else "unknown page"
            title_label = chunk.source_title if chunk.source_title else chunk.filename
            parts.append(
                f"[Source {i}] (From: '{title_label}', {page_label}, relevance={chunk.score:.2f})\n{chunk.text}"
            )
            sources.append(
                SourceChunk(
                    document_id=chunk.document_id,
                    filename=chunk.filename,
                    page=chunk.page,
                    excerpt=chunk.text[:400] + ("…" if len(chunk.text) > 400 else ""),
                    score=chunk.score,
                )
            )
        return "\n\n".join(parts), sources

    def _retrieve(
        self,
        query: str,
        session_id: str,
        document_ids: list[str] | None,
    ) -> tuple[str, list[SourceChunk], list[dict[str, int | str]]]:
        """
        Dense retrieval: embed query → Chroma top-k → formatted context.
        """
        ready_ids = self._ready_document_ids(document_ids)
        if not ready_ids:
            return (
                "No indexed documents are available. Please upload and process PDFs first.",
                [],
                [],
            )
        # embedding = self._embeddings.embed_query(query)
        retrieval_query, usage_events = self._build_search_query(
            session_id=session_id,
            question=query,
        )
        logger.info(
            f"Retrieval query length: {len(retrieval_query)}"
        )

        embedding = self._embeddings.embed_query(
            retrieval_query
        )

        retrieved_chunks = self._vector_store.query(
            embedding,
            top_k=self._settings.retrieval_top_k,
            document_ids=ready_ids,
        )

        # chunks = self._reranker.rerank(
        #     query=query,
        #     chunks=retrieved_chunks,
        #     top_k=self._settings.retrieval_top_k,
        # )

        try:
            chunks = self._reranker.rerank(
                query = retrieval_query,
                chunks = retrieved_chunks,
                top_k = self._settings.rerank_top_k,
            )
        except Exception as e:
            logger.warning(f"Reranker failed. Using vector search only: {e}")
            chunks = retrieved_chunks[:self._settings.rerank_top_k]

        context, sources = self._build_context(chunks)
        return context, sources, usage_events

    def _messages_for_llm(
        self,
        session_id: str,
        user_message: str,
        context: str,
    ) -> list[dict[str, str]]:
        """
        Assemble OpenAI chat messages: system rules, retrieved context, history, new question.

        Low temperature (0.3) in callers reduces hallucination when context is provided.
        """
        # history = SESSION_STORE[session_id][-self._settings.max_history:]
        memory_messages = self._memory.prompt_messages(
            session_id
        )

        return [
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "system",
                "content": f"Retrieved context:\n\n{context}",
            },
            # {
            #         "role": "user",
            #         "content": f"Context:\n\n{context}",
            # },
            *memory_messages,
            {"role": "user", "content": user_message},
        ]

    def chat(self, request: ChatRequest, user_id: str) -> ChatResponse:
        """Non-streaming completion; returns full answer and sources in one response."""
        session_id = request.session_id or str(uuid.uuid4())
        self._accounts.ensure_chat_session(
            session_id=session_id,
            user_id=user_id,
            title=request.message[:80],
        )
        context, sources, usage_events = self._retrieve(query=request.message,session_id=session_id,document_ids=request.document_ids,)
        messages = self._messages_for_llm(session_id, request.message, context)

        response = self._client.chat.completions.create(
            model=self._settings.openai_chat_model,
            messages=messages,
            temperature=self._settings.temperature, 
            max_tokens=self._settings.max_output_tokens,
        )
        answer = response.choices[0].message.content or ""
        answer_usage = response.usage

        # SESSION_STORE[session_id].append({"role": "user", "content": request.message})
        # SESSION_STORE[session_id].append({"role": "assistant", "content": answer})

        self._accounts.save_message(
            session_id=session_id,
            user_id=user_id,
            role=ChatMessageRole.user.value,
            content=request.message,
        )
        assistant_message_id = self._accounts.save_message(
            session_id=session_id,
            user_id=user_id,
            role=ChatMessageRole.assistant.value,
            content=answer,
        )
        memory_usage = self._memory.save_turn(
            session_id=session_id,
            user_message=request.message,
            assistant_answer=answer,
        )

        if answer_usage:
            usage_events.append(
                {
                    "event_type": "rag_answer",
                    "input_tokens": answer_usage.prompt_tokens,
                    "output_tokens": answer_usage.completion_tokens,
                }
            )
        else:
            usage_events.append(
                {
                    "event_type": "rag_answer",
                    "input_tokens": self._token_service.count_message_tokens(messages),
                    "output_tokens": self._token_service.count_tokens(answer),
                }
            )

        if memory_usage:
            usage_events.append(
                {
                    "event_type": "memory_summary",
                    "input_tokens": memory_usage.prompt_tokens,
                    "output_tokens": memory_usage.completion_tokens,
                }
            )

        total_input_tokens, total_output_tokens = self._record_usage_events(
            user_id=user_id,
            session_id=session_id,
            message_id=assistant_message_id,
            events=usage_events,
        )

        return ChatResponse(
            session_id=session_id,
            message=ChatMessage(role=ChatMessageRole.assistant, content=answer),
            sources=sources,
            usage=ChatTokenUsage(
                input_tokens=total_input_tokens,
                output_tokens=total_output_tokens,
                total_tokens=total_input_tokens + total_output_tokens,
            ),
            session_total_tokens=self._accounts.session_total(
                user_id=user_id,
                session_id=session_id,
            ),
        )

    def _build_search_query(
        self,
        session_id: str | None,
        question: str,
    ) -> tuple[str, list[dict[str, int | str]]]:
        """
        Create retrieval query.

        Direct questions:
            use original question.

        Follow-up questions:
            rewrite into standalone query.
        """

        if (
            not self._settings.enable_query_rewrite
            or not session_id
            or not self._query_rewriter.needs_rewrite(question)
        ):
            return question, []

        state = self._memory.load(session_id)

        try:
            rewritten = self._query_rewriter.rewrite(
                summary=state.summary,
                recent_messages=state.messages,
                question=question,
            )

            logger.info(
                {
                    "event": "query_rewritten",
                    "original": question,
                    "rewritten": rewritten.query,
                }
            )

            usage_events: list[dict[str, int | str]] = []
            if rewritten.prompt_tokens or rewritten.completion_tokens:
                usage_events.append(
                    {
                        "event_type": "query_rewrite",
                        "input_tokens": rewritten.prompt_tokens,
                        "output_tokens": rewritten.completion_tokens,
                    }
                )

            return rewritten.query, usage_events

        except Exception:
            logger.exception("Query rewrite failed")

            return self._memory.build_retrieval_query(
                session_id=session_id,
                user_message=question,
            ), []

    async def chat_stream(self, request: ChatRequest, user_id: str) -> AsyncIterator[str]:
        """
        Yield Server-Sent Events for the React client.

        Event sequence: ``meta`` (session + sources) → ``token`` × N → ``done``.
        """
        session_id = request.session_id or str(uuid.uuid4())
        self._accounts.ensure_chat_session(
            session_id=session_id,
            user_id=user_id,
            title=request.message[:80],
        )
        context, sources, usage_events = self._retrieve(
            query=request.message,
            session_id=session_id,
            document_ids=request.document_ids,
        )
        messages = self._messages_for_llm(session_id, request.message, context)

        meta = {"session_id": session_id, "sources": [s.model_dump() for s in sources]}
        yield f"event: meta\ndata: {json.dumps(meta)}\n\n"

        full_answer: list[str] = []
        prompt_tokens = self._token_service.count_message_tokens(messages)
        completion_tokens: int | None = None
        stream = self._client.chat.completions.create(
            model=self._settings.openai_chat_model,
            messages=messages,
            temperature=self._settings.temperature,
            max_tokens=self._settings.max_output_tokens,
            stream=True,
            stream_options={"include_usage": True},
        )
        for chunk in stream:
            if chunk.usage:
                prompt_tokens = chunk.usage.prompt_tokens
                completion_tokens = chunk.usage.completion_tokens
                continue
            if not chunk.choices:
                continue
            delta = chunk.choices[0].delta.content
            if delta:
                full_answer.append(delta)
                payload = json.dumps({"token": delta})
                yield f"event: token\ndata: {payload}\n\n"

        answer = "".join(full_answer)
        # SESSION_STORE[session_id].append({"role": "user", "content": request.message})
        # SESSION_STORE[session_id].append({"role": "assistant", "content": answer})

        self._accounts.save_message(
            session_id=session_id,
            user_id=user_id,
            role=ChatMessageRole.user.value,
            content=request.message,
        )
        assistant_message_id = self._accounts.save_message(
            session_id=session_id,
            user_id=user_id,
            role=ChatMessageRole.assistant.value,
            content=answer,
        )
        memory_usage = self._memory.save_turn(
            session_id=session_id,
            user_message=request.message,
            assistant_answer=answer,
        )

        usage_events.append(
            {
                "event_type": "rag_answer",
                "input_tokens": prompt_tokens,
                "output_tokens": completion_tokens
                if completion_tokens is not None
                else self._token_service.count_tokens(answer),
            }
        )
        if memory_usage:
            usage_events.append(
                {
                    "event_type": "memory_summary",
                    "input_tokens": memory_usage.prompt_tokens,
                    "output_tokens": memory_usage.completion_tokens,
                }
            )

        total_input_tokens, total_output_tokens = self._record_usage_events(
            user_id=user_id,
            session_id=session_id,
            message_id=assistant_message_id,
            events=usage_events,
        )

        done = json.dumps(
            {
                "session_id": session_id,
                "usage": {
                    "input_tokens": total_input_tokens,
                    "output_tokens": total_output_tokens,
                    "total_tokens": total_input_tokens + total_output_tokens,
                },
                "session_total_tokens": self._accounts.session_total(
                    user_id=user_id,
                    session_id=session_id,
                ),
            }
        )
        yield f"event: done\ndata: {done}\n\n"

    def _record_usage_events(
        self,
        user_id: str,
        session_id: str,
        message_id: str,
        events: list[dict[str, int | str]],
    ) -> tuple[int, int]:
        total_input_tokens = 0
        total_output_tokens = 0

        for event in events:
            input_tokens = int(event["input_tokens"])
            output_tokens = int(event["output_tokens"])
            total_input_tokens += input_tokens
            total_output_tokens += output_tokens
            self._accounts.record_token_usage(
                user_id=user_id,
                session_id=session_id,
                message_id=message_id,
                event_type=str(event["event_type"]),
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                model=self._settings.openai_chat_model,
            )

        return total_input_tokens, total_output_tokens

    def clear_session(self, session_id: str) -> None:
        """Drop conversation history for a session (New chat in UI)."""
        self._memory.clear(session_id)
