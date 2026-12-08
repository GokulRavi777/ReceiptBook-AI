"""Live Gemini provider (optional; guarded import so app runs offline)."""

from __future__ import annotations

import json
import os
from typing import Any, Dict, List, Optional

from core.providers.base import BaseLLMProvider
from core.schemas import JournalProposal

try:
    from google import genai
except ImportError:  # pragma: no cover
    genai = None  # type: ignore[assignment]


class GeminiProvider(BaseLLMProvider):
    """Gemini structured-output provider using google-genai SDK."""

    name = "gemini"
    is_simulated = False

    def __init__(self, api_key: Optional[str] = None, model: Optional[str] = None) -> None:
        if genai is None:
            raise RuntimeError("google-genai package is not installed.")
        self.api_key = api_key or os.getenv("LLM_API_KEY", "")
        if not self.api_key:
            raise RuntimeError("LLM_API_KEY is required for GeminiProvider.")
        self.model = model or os.getenv("LLM_MODEL") or "gemini-2.5-flash"
        self.client = genai.Client(api_key=self.api_key)

    def propose(
        self,
        raw_input: Dict[str, Any],
        context: Dict[str, Any],
        retry_error: Optional[str] = None,
    ) -> JournalProposal:
        prompt = (
            "You are an Indian small-business accounting assistant. "
            "Convert the input transaction into a balanced double-entry JournalProposal JSON.\n"
            f"Chart of Accounts: {json.dumps(context.get('coa', []))}\n"
            f"Learned Corrections: {json.dumps(context.get('corrections', []))}\n"
            f"Similar Past Entries: {json.dumps(context.get('similar_entries', [])[:10])}\n"
            f"Input: {json.dumps(raw_input)}\n"
        )
        if retry_error:
            prompt += f"\nPrevious attempt failed validation: {retry_error}. Fix the error.\n"

        last_err: Optional[Exception] = None
        for _ in range(2):
            try:
                resp = self.client.models.generate_content(
                    model=self.model,
                    contents=prompt,
                    config={
                        "temperature": 0.0,
                        "response_mime_type": "application/json",
                        "response_schema": JournalProposal,
                    },
                )
                return JournalProposal.model_validate_json(resp.text)
            except Exception as exc:
                last_err = exc
        raise RuntimeError(f"GeminiProvider failed after retry: {last_err}")

    def generate_sql(
        self,
        question: str,
        schema_description: str,
        few_shots: List[Dict[str, str]],
    ) -> str:
        prompt = (
            "Generate a single read-only SQLite SELECT query using ONLY the allowlisted views.\n"
            f"Schema:\n{schema_description}\n"
            f"Examples:\n{json.dumps(few_shots)}\n"
            f"Question: {question}\nReturn ONLY the SQL string."
        )
        resp = self.client.models.generate_content(
            model=self.model,
            contents=prompt,
            config={"temperature": 0.0},
        )
        return (resp.text or "").strip().strip("`").replace("sql\n", "", 1).strip()
