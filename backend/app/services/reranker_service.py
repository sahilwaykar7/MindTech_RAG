"""
Cross-Encoder reranking service.

Purpose:
- Improve retrieval precision
- Reduce irrelevant chunks
- Lower token usage
- Improve RAG answer quality

Flow:
Retrieved chunks
    ↓
Cross-Encoder reranking
    ↓
Best chunks only
"""

import logging
from typing import List

import torch
from sentence_transformers import CrossEncoder

from app.services.vector_store import RetrievedChunk
from app.core.config import Settings

logger = logging.getLogger(__name__)


class RerankerService:
    """
    Cross-Encoder reranker service.

    Uses:
    BAAI/bge-reranker-base

    This model:
    - reads query + chunk together
    - predicts relevance score
    - improves retrieval precision
    """

    def __init__(
        self,
        settings: Settings,
        model_name: str = "BAAI/bge-reranker-base",
    ) -> None:
        self._settings = settings

        # ---------------------------------------------------------
        # Safe device selection
        # ---------------------------------------------------------

        device = "cpu"

        # try:

        #     if torch.cuda.is_available():

        #         # Test whether CUDA actually works
        #         torch.rand(1).cuda()

        #         device = "cuda"

        # except Exception as e:

        #     logger.warning(
        #         f"CUDA unavailable. Falling back to CPU: {e}"
        #     )

        #     device = "cpu"

        logger.info(
            {
                "event": "reranker_loading",
                "model": model_name,
                "device": device,
            }
        )

        # ---------------------------------------------------------
        # Load model
        # ---------------------------------------------------------

        self._model = CrossEncoder(
            model_name,
            device=device,
            local_files_only=True,
        )

        logger.info(
            {
                "event": "reranker_loaded",
                "device": device,
            }
        )

    # -------------------------------------------------------------
    # Main reranking method
    # -------------------------------------------------------------

    def rerank(
        self,
        query: str,
        chunks: List[RetrievedChunk],
        top_k: int = 3,
    ) -> List[RetrievedChunk]:
        """
        Rerank retrieved chunks using Cross-Encoder.

        Steps:
        1. Create query-chunk pairs
        2. Predict relevance scores
        3. Sort by score
        4. Return top_k chunks
        """

        if not chunks:
            return []

        logger.info(
            {
                "event": "reranking_started",
                "query": query,
                "retrieved_chunks": len(chunks),
            }
        )


        query = query[: self._settings.reranker_max_query_chars]

        # ---------------------------------------------------------
        # Create query-document pairs
        # ---------------------------------------------------------

        pairs = [
            [query, chunk.text]
            for chunk in chunks
        ]

        # ---------------------------------------------------------
        # Predict relevance scores
        # ---------------------------------------------------------

        scores = self._model.predict(
            pairs,
            batch_size=8,
            show_progress_bar=False,
        )

        # ---------------------------------------------------------
        # Attach rerank scores
        # ---------------------------------------------------------

        for chunk, score in zip(chunks, scores):

            chunk.rerank_score = float(score)

        # ---------------------------------------------------------
        # Sort by rerank score
        # ---------------------------------------------------------

        reranked_chunks = sorted(
            chunks,
            key=lambda chunk: chunk.rerank_score,
            reverse=True,
        )

        # ---------------------------------------------------------
        # Keep top-k chunks only
        # ---------------------------------------------------------

        final_chunks = reranked_chunks[:top_k]

        logger.info(
            {
                "event": "reranking_completed",
                "returned_chunks": len(final_chunks),
                "top_scores": [
                    round(chunk.rerank_score, 4)
                    for chunk in final_chunks
                ],
            }
        )

        return final_chunks
