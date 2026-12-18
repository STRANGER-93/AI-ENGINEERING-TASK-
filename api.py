
import httpx

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError

from google.genai import errors

from agent_service import triage_ticket

from schemas import (
    TicketRequest,
    TriageResponse,
    HealthResponse,
)

from api_errors import (
    error_response,
    get_agent_error_code,
    get_upstream_error_code,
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
# 2. CUSTOM VALIDATION ERROR HANDLER
# ==========================================

@app.exception_handler(RequestValidationError)
async def validation_exception_handler(
    request: Request,
    exc: RequestValidationError
):

    issues = []

    allowed_fields = {
        "ticket_id",
        "subject",
        "body",
        "customer_email",
        "order_id",
    }

    validation_messages = {
        "missing": "This field is required.",
        "string_type": "Must be a string.",
        "string_too_short": "Value is too short.",
        "string_too_long": "Value is too long.",
        "extra_forbidden": "Unexpected field.",
        "json_invalid": "Malformed JSON.",
    }

    for error in exc.errors():

        location = error.get("loc", ())
        field = location[-1] if location else None

        error_type = error.get("type", "")

        if field not in allowed_fields:

            field = "request"

        issues.append({
            "field": field,
            "message": validation_messages.get(
                error_type,
                "Invalid value."
            )
        })

    return error_response(
        "VALIDATION_ERROR",
        issues=issues
    )


# ==========================================
# 3. ROOT ENDPOINT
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
# 4. HEALTH CHECK ENDPOINT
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
# 5. TRIAGE ENDPOINT
# ==========================================

@app.post(
    "/triage",
    response_model=TriageResponse,
    summary="Process a customer support ticket",
    responses={
        422: {
            "description": "Invalid ticket data"
        },
        502: {
            "description": "Agent or tool failure"
        },
        503: {
            "description": "AI service unavailable"
        },
        504: {
            "description": "AI service timeout"
        },
        500: {
            "description": "Internal application error"
        },
    }
)
def triage(request: TicketRequest):

    try:

        ticket = request.model_dump()

        result = triage_ticket(ticket)

        # Handle failures returned by the agent
        
        if result.get("status") not in {
            "completed",
            "escalated",
        }:

            error_code = get_agent_error_code(
                result
            )

            return error_response(error_code)

        # Validate and filter successful responses
        return TriageResponse.model_validate(
            result
        )

    except (httpx.TimeoutException, TimeoutError):

        return error_response(
            "UPSTREAM_TIMEOUT"
        )

    except errors.APIError as error:

        error_code = get_upstream_error_code(
            error.code
        )

        return error_response(error_code)

    except Exception:

        return error_response(
            "INTERNAL_ERROR"
        )
