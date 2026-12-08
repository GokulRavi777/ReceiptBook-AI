"""Abstract base class for LLM providers."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional

from core.schemas import JournalProposal


class BaseLLMProvider(ABC):
    """Interface for Mock, Gemini, and Anthropic providers."""

    name: str = "base"
    is_simulated: bool = False

    @abstractmethod
    def propose(
        self,
        raw_input: Dict[str, Any],
        context: Dict[str, Any],
        retry_error: Optional[str] = None,
    ) -> JournalProposal:
        """Propose a double-entry JournalProposal from a raw input item."""

    @abstractmethod
    def generate_sql(
        self,
        question: str,
        schema_description: str,
        few_shots: List[Dict[str, str]],
    ) -> str:
        """Generate a read-only SQLite SELECT query for Ask Your Books."""

    def generate_commentary(self, summary_data: Dict[str, Any]) -> Optional[str]:
        """Optional CFO commentary generation; returns None to use deterministic template."""
        return None
