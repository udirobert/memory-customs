"""Request/response and ledger schemas."""

from __future__ import annotations

from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, Field


class InputKind(StrEnum):
    TEXT = "text"
    VOICE = "voice"
    EMAIL = "email"
    FILE = "file"


class InputStatus(StrEnum):
    RECEIVED = "received"
    SCANNED = "scanned"
    QUARANTINED = "quarantined"
    PROCESSED = "processed"
    FAILED = "failed"


class RiskLevel(StrEnum):
    SAFE = "safe"
    LOW = "low"
    SUSPICIOUS = "suspicious"
    DANGEROUS = "dangerous"


class CandidateKind(StrEnum):
    PREFERENCE = "preference"
    COMMITMENT = "commitment"
    DEADLINE = "deadline"
    FACT = "fact"
    RELATIONSHIP = "relationship"
    CONSTRAINT = "constraint"


class Sensitivity(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class PolicyState(StrEnum):
    PENDING = "pending"
    AUTO_REJECTED = "auto_rejected"
    OWNER_REJECTED = "owner_rejected"
    APPROVED = "approved"
    CONTRADICTION_REVIEW = "contradiction_review"


class TextIntakeRequest(BaseModel):
    content: str = Field(..., min_length=1, max_length=50_000)
    kind: InputKind = InputKind.TEXT
    namespace: str | None = Field(
        default=None,
        description="Target memory namespace. Anonymous callers are forced to the demo namespace.",
    )
    author_type: str = Field(default="owner", pattern="^(owner|third_party|unknown)$")
    source_label: str = Field(default="synthetic-demo", max_length=120)


class CandidateOut(BaseModel):
    candidate_id: str
    claim: str
    kind: str
    evidence_span: str
    confidence: float
    sensitivity: str
    policy_state: str
    reject_reasons: list[str] = Field(default_factory=list)
    created_at: str
    conflict_ids: list[str] = Field(default_factory=list)
    conflicts: list[dict[str, str]] = Field(default_factory=list)
    namespace: str = "demo"
    input_id: str = ""
    source_label: str = ""
    author_type: str = ""
    attack_fixture: bool = False
    provenance: str = ""
    duplicate_count: int = 1
    source_count: int = 1
    review: dict[str, Any] = Field(default_factory=dict)
    auto_approved: bool = False
    extraction: dict[str, Any] = Field(default_factory=dict)
    memory_id: str | None = None


class ScanVerdictOut(BaseModel):
    risk_score: float
    risk_level: str
    quarantined: bool
    flagged_techniques: list[str]
    signature: str | None = None
    key_id: str | None = None
    scanned_at: int | None = None
    signature_valid: bool | None = None
    human_summary: str = ""


class MemoryOut(BaseModel):
    memory_id: str
    claim: str
    kind: str
    evidence_span: str
    source_hash: str
    scan_id: str | None = None
    approved_at: str
    expires_at: str | None = None
    superseded_by: str | None = None
    namespace: str = "owner"
    approved_by: str = "owner"
    receipt_hash: str | None = None
    # Set only on recall responses when the Omega Memory mirror independently
    # returned this memory for the query — evidence that recall materially
    # involves Omega rather than treating it as a write-only artifact.
    omega_corroborated: bool = False
    omega_score: float | None = None


class IntakeResponse(BaseModel):
    input_id: str
    status: str
    scan: ScanVerdictOut
    candidates: list[CandidateOut] = Field(default_factory=list)
    extraction: dict[str, Any] | None = None
    timings: dict[str, int] | None = None


class QueryRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=2_000)
    namespace: str | None = None


class QueryResponse(BaseModel):
    answer: str
    memories: list[MemoryOut]
    provenance_note: str = (
        "Every memory above was approved by the owner and is backed by a "
        "signed Elcaro scan verdict, an exact evidence span, and a ledger event."
    )


class BountyRequest(BaseModel):
    """A judge-supplied live attack. Always treated as third-party input:
    scanned before any model sees it, never written to owner memory."""

    content: str = Field(..., min_length=1, max_length=4_000)


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=4_000)
    no_save: bool = Field(
        default=False,
        description=(
            "Ask-only mode: answer questions from approved memory without "
            "logging or saving this message."
        ),
    )


class ChatResponse(BaseModel):
    reply: str
    short_answer: str = ""
    kind: str  # 'question', 'note', or 'forget' — deterministic classification
    intake: IntakeResponse | None = None
    memories: list[MemoryOut] = Field(default_factory=list)
    no_save: bool = False
    site_help: bool = Field(
        default=False,
        description=(
            "True when the reply explains Memory Customs itself rather than "
            "recalling memory."
        ),
    )
    feedback: dict[str, str] = Field(
        default_factory=dict,
        description=(
            "Persisted source-relevance verdicts applied to this answer's "
            "cited memories, keyed by memory_id."
        ),
    )


class CorrectMemoryRequest(BaseModel):
    claim: str = Field(..., min_length=1, max_length=500)


class FeedbackRequest(BaseModel):
    verdict: Literal["relevant", "not_relevant"]
    question: str | None = Field(
        default=None,
        max_length=2_000,
        description=(
            "Optional question the source was cited for; only its hash and "
            "derived terms are persisted, never the raw question text."
        ),
    )


class BatchRejectRequest(BaseModel):
    candidate_ids: list[str] = Field(..., min_length=1, max_length=200)


class EventOut(BaseModel):
    event_id: str
    ts: str
    type: str
    entity_id: str
    payload: dict[str, Any] = Field(default_factory=dict)


class AgentGrantRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=80)
    purpose: str = Field(default="personal assistant access", max_length=200)
    namespace: str | None = None
    scopes: list[str] = Field(default_factory=lambda: ["recall", "propose"])
    expires_in_days: int = Field(default=30, ge=1, le=365)


class AgentRecallRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=2_000)
    limit: int = Field(default=5, ge=1, le=10)


class AgentProposeRequest(BaseModel):
    content: str = Field(..., min_length=1, max_length=8_000)
    source_label: str = Field(default="agent", max_length=80)


class AgentPreviewRequest(BaseModel):
    grant_id: str = Field(..., min_length=1, max_length=80)
    action: Literal["recall", "propose", "verify", "forget"] = "recall"
    question: str = Field(default="", max_length=2_000)
    content: str = Field(default="", max_length=8_000)
    memory_id: str | None = Field(default=None, max_length=120)
    limit: int = Field(default=5, ge=1, le=10)


class MemoryControlsRequest(BaseModel):
    pause_agent_proposals: bool = False
    auto_approve_owner_low_risk: bool = False
    auto_approve_visitor_low_risk: bool = False
    default_retention_days: int = Field(default=0, ge=0, le=3650)
    default_agent_namespace: str = Field(
        default="owner", min_length=1, max_length=40, pattern=r"^[a-z0-9][a-z0-9_-]*$"
    )


class RecallTuningRequest(BaseModel):
    """Bounded ranking controls. Defaults match existing recall behaviour."""

    feedback_weight: float = Field(default=1.0, ge=0.0, le=1.5)
    recency_weight: float = Field(default=0.0, ge=0.0, le=0.5)
    expiry_penalty: float = Field(default=0.0, ge=0.0, le=0.3)
    semantic_weight: float = Field(default=0.4, ge=0.0, le=0.6)


class RecallTuningPreviewRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=2_000)
    tuning: RecallTuningRequest | None = None
    limit: int = Field(default=8, ge=1, le=20)


class PassportRequest(BaseModel):
    namespace: str | None = None
    purpose: str = Field(default="personal assistant memory access", max_length=200)
    expires_in_days: int = Field(default=7, ge=1, le=90)


class PassportVerifyRequest(BaseModel):
    bundle: dict[str, Any]
