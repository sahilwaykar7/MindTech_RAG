```python
"""
Token and cost management service for OpenAI usage.

Responsibilities:
- Count tokens
- Calculate request cost
- Track prompt/completion usage
- Provide production analytics

This service centralizes token-related utilities
so the rest of the RAG system stays clean.
"""

from dataclasses import dataclass
from typing import Dict

import tiktoken


# -------------------------------------------------------------------
# OpenAI pricing (example pricing — update when OpenAI changes prices)
#
# Pricing format:
# cost per 1M tokens
# -------------------------------------------------------------------

MODEL_PRICING: Dict[str, Dict[str, float]] = {
    "gpt-4.1-mini": {
        "input": 0.15,
        "output": 0.60,
    },
    "gpt-4o-mini": {
        "input": 0.15,
        "output": 0.60,
    },
    "gpt-4o": {
        "input": 5.00,
        "output": 15.00,
    },
}


# -------------------------------------------------------------------
# Structured response object
# -------------------------------------------------------------------

@dataclass
class TokenUsage:
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    estimated_cost: float


# -------------------------------------------------------------------
# Token Service
# -------------------------------------------------------------------

class TokenService:
    """
    Handles token counting and OpenAI cost estimation.
    """

    def __init__(self, model_name: str):
        self.model_name = model_name

        # tokenizer for model
        self.encoding = tiktoken.encoding_for_model(model_name)

    # ---------------------------------------------------------------
    # Count tokens for text
    # ---------------------------------------------------------------

    def count_tokens(self, text: str) -> int:
        """
        Count tokens in text.
        """

        if not text:
            return 0

        return len(self.encoding.encode(text))

    # ---------------------------------------------------------------
    # Count tokens for chat messages
    # ---------------------------------------------------------------

    def count_message_tokens(
        self,
        messages: list[dict[str, str]]
    ) -> int:
        """
        Estimate token count for OpenAI chat messages.
        """

        total = 0

        for message in messages:

            total += 4

            total += self.count_tokens(
                message.get("content", "")
            )

            total += self.count_tokens(
                message.get("role", "")
            )

        total += 2

        return total

    # ---------------------------------------------------------------
    # Calculate OpenAI cost
    # ---------------------------------------------------------------

    def calculate_cost(
        self,
        prompt_tokens: int,
        completion_tokens: int,
    ) -> float:
        """
        Calculate estimated OpenAI API cost.
        """

        pricing = MODEL_PRICING.get(self.model_name)

        if not pricing:
            return 0.0

        input_cost = (
            prompt_tokens / 1_000_000
        ) * pricing["input"]

        output_cost = (
            completion_tokens / 1_000_000
        ) * pricing["output"]

        return round(input_cost + output_cost, 6)

    # ---------------------------------------------------------------
    # Build structured token usage object
    # ---------------------------------------------------------------

    def build_usage(
        self,
        prompt_tokens: int,
        completion_tokens: int,
    ) -> TokenUsage:
        """
        Create structured usage analytics object.
        """

        total_tokens = (
            prompt_tokens +
            completion_tokens
        )

        cost = self.calculate_cost(
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
        )

        return TokenUsage(
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            estimated_cost=cost,
        )
```
