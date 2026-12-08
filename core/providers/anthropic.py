"""Live Anthropic provider (optional; guarded import so app runs offline)."""

from __future__ import annotations

import json
import os
from typing import Any, Dict, List, Optional

from core.providers.base import BaseLLMProvider
from core.schemas import JournalProposal

try:
    import anthropic
except ImportError:  # pragma: no cover
    anthropic = None  # type: ignore[assignment]


class AnthropicProvider(BaseLLMProvider):
    """Anthropic structured-output provider using anthropic SDK."""

    name = "anthropic"
    is_simulated = False

    def __init__(self, api_key: Optional[str] = None, model: Optional[str] = None) -> None:
        if anthropic is None:
            raise RuntimeError("anthropic package is not installed.")
        self.api_key = api_key or os.getenv("LLM_API_KEY", "")
        if not self.api_key:
            raise RuntimeError("LLM_API_KEY is required for AnthropicProvider.")
        self.model = model or os.getenv("LLM_MODEL") or "claude-3-5-sonnet-latest"
        self.client = anthropic.Anthropic(api_key=self.api_key)

    def propose(
        self,
        raw_input: Dict[str, Any],
        context: Dict[str, Any],
        retry_error: Optional[str] = None,
    ) -> JournalProposal:
        prompt = (
            "Convert this transaction into a valid JSON matching JournalProposal schema. "
            f"COA: {json.dumps(context.get('coa', []))}\n"
            f"Corrections: {json.dumps(context.get('corrections', []))}\n"
            f"Input: {json.dumps(raw_input)}\n"
        )
        if retry_error:
            prompt += f"Fix validation error: {retry_error}\n"

        last_err: Optional[Exception] = None
        for _ in range(2):
            try:
                msg = self.client.messages.create(
                    model=self.model,
                    max_tokens=1024,
                    temperature=0.0,
                    messages=[{"role": "user", "content": prompt}],
                )
                text = msg.content[0].text.strip()
                return JournalProposal.model_validate_json(text)
            except Exception as exc:
                last_err = exc
        raise RuntimeError(f"AnthropicProvider failed after retry: {last_err}")

    def generate_sql(
        self,
        question: str,
        schema_description: str,
        few_shots: List[Dict[str, str]],
    ) -> str:
        prompt = (
            f"Schema:\n{schema_description}\nExamples:\n{json.dumps(few_shots)}\n"
            f"Question: {question}\nReturn ONLY a single SQLite SELECT query."
        )
        msg = self.client.messages.create(
            model=self.model,
            max_tokens=512,
            temperature=0.0,
            messages=[{"role": "user", "content": prompt}],
        )
        return msg.content[0].text.strip().strip("`")
