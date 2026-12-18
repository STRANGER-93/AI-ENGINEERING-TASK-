
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


# ==========================================
# 1. INCOMING TICKET SCHEMA
# ==========================================


class TicketRequest(BaseModel):

    model_config = ConfigDict(
        str_strip_whitespace=True,
        strict=True,
        extra="forbid",
    )

    ticket_id: str = Field(
        ...,
        min_length=1,
        max_length=100,
        description="Unique identifier of the support ticket"
    )

    subject: str = Field(
        ...,
        min_length=1,
        max_length=200,
        description="Subject of the support ticket"
    )

    body: str = Field(
        ...,
        min_length=1,
        max_length=5000,
        description="Detailed customer message"
    )

    customer_email: Optional[str] = Field(
        default=None,
        max_length=254
    )

    order_id: Optional[str] = Field(
        default=None,
        max_length=100
    )



# ==========================================
# 2. POLICY CITATION SCHEMA
# ==========================================

class PolicySource(BaseModel):

    source: str
    chunk_id: str
    claim: str
    evidence: str


# ==========================================
# 3. RETRIEVED POLICY SCHEMA
# ==========================================

class RetrievedPolicy(BaseModel):

    source: str
    chunk_id: str
    similarity: Optional[float] = None


# ==========================================
# 4. TRIAGE RESPONSE SCHEMA
# ==========================================

class TriageResponse(BaseModel):

    ticket_id: str
    status: str

    category: str
    reply: str

    policy_status: Optional[str] = None

    policy_sources: list[PolicySource] = Field(
        default_factory=list
    )

    tools_used: list[str] = Field(
        default_factory=list
    )

    retrieved_policies: list[RetrievedPolicy] = Field(
        default_factory=list
    )
    
    confidence: Optional[float] = Field(
    default=None,
    ge=0.0,
    le=1.0
)

    confidence_basis: Optional[str] = None

    escalated: bool = False

    escalation_reason: Optional[str] = None

    original_category: Optional[str] = None

    original_status: Optional[str] = None
    
    tool_rounds: int
    model_requests: int
    tool_requests: int
    tool_executions: int

    latency_ms: float


# ==========================================
# 5. HEALTH CHECK SCHEMA
# ==========================================

class HealthResponse(BaseModel):

    status: str
    service: str
    version: str
