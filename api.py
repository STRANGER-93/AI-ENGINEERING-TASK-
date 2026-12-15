
from fastapi import FastAPI, HTTPException

from agent_service import triage_ticket

from schemas import (
    TicketRequest,
    TriageResponse,
    HealthResponse,
)


# ==========================================
# 1. FASTAPI APPLICATION
# ==========================================

app = FastAPI(
    title="TicketPilot API",
    description=(
        "AI-powered support ticket triage agent "
        "with tool calling and policy-grounded "
        "Agentic RAG."
    ),
    version="1.0.0",
)


# ==========================================
# 2. ROOT ENDPOINT
# ==========================================

@app.get("/")
def root():

    return {
        "service": "TicketPilot",
        "message": "Welcome to TicketPilot API",
        "documentation": "/docs",
        "health": "/health",
    }


# ==========================================
# 3. HEALTH CHECK ENDPOINT
# ==========================================

@app.get(
    "/health",
    response_model=HealthResponse
)
def health_check():

    return {
        "status": "healthy",
        "service": "TicketPilot",
        "version": app.version,
    }


# ==========================================
# 4. TRIAGE ENDPOINT
# ==========================================

@app.post(
    "/triage",
    response_model=TriageResponse,
    summary="Process a customer support ticket",
)
def triage(request: TicketRequest):

    try:

        # Convert Pydantic model into dictionary
        ticket = request.model_dump()

        # Execute the existing shared agent service
        result = triage_ticket(ticket)

        # Handle unsuccessful agent outcomes
        if result.get("status") != "completed":

            raise HTTPException(
                status_code=502,
                detail=(
                    "The triage agent could not "
                    "complete the ticket."
                ),
            )

        # Validate and filter outgoing response
        return TriageResponse.model_validate(
            result
        )

    except HTTPException:

        raise

    except Exception:

        raise HTTPException(
            status_code=500,
            detail=(
                "An unexpected error occurred "
                "while processing the ticket."
            ),
        )
