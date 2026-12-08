"""Pydantic v2 schemas for AI proposals, rule results, and API contracts."""

from __future__ import annotations

from typing import List, Literal, Optional
from pydantic import BaseModel, Field


class ProposalLine(BaseModel):
    account_code: str = Field(..., description="Chart of accounts code, e.g. '5000'")
    debit_paise: int = Field(0, ge=0, description="Debit amount in integer paise")
    credit_paise: int = Field(0, ge=0, description="Credit amount in integer paise")


class JournalProposal(BaseModel):
    date: str = Field(..., description="Transaction date in YYYY-MM-DD format")
    narration: str = Field(..., description="Human-readable narration")
    lines: List[ProposalLine] = Field(..., min_length=1)
    payment_mode: Literal["CASH", "BANK", "AP", "AR", "ADJUSTMENT", "OTHER"] = "BANK"
    counterparty: str = Field("", description="Extracted counterparty or vendor/client name")
    tax_rate: float = Field(0.0, ge=0.0, le=1.0, description="GST rate if applicable (e.g. 0.05 or 0.18)")
    confidence: float = Field(..., ge=0.0, le=1.0)
    reasoning: str = Field("", description="Explanation for the proposed classification")
    injected_error: Optional[str] = Field(
        None, description="Internal tag for evaluation when MOCK_LLM_ERROR_RATE injects a fault"
    )


class RuleResult(BaseModel):
    rule: str
    severity: Literal["BLOCK", "REVIEW"]
    passed: bool
    message: str


class ValidationOutcome(BaseModel):
    decision: Literal["AUTO_POST", "QUEUED", "REJECTED"]
    results: List[RuleResult]
    block_failures: List[str] = Field(default_factory=list)
    review_flags: List[str] = Field(default_factory=list)
