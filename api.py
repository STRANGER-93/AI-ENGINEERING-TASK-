
import httpx
import logging
from pathlib import Path
from dotenv import load_dotenv
from fastapi.middleware.cors import CORSMiddleware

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
import os
import time

from rate_limiter import SlidingWindowRateLimiter

from request_logging import write_request_log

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
load_dotenv(Path(__file__).with_name(".env"))
# Keep CLI diagnostics (including raw tool arguments) out of API server logs.
agent_logger = logging.getLogger("triage_agent")
agent_logger.propagate = False
agent_logger.addHandler(logging.NullHandler())

origins = [
    value.strip().rstrip("/")
    for value in os.getenv(
        "CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
    ).split(",") if value.strip()
]
if any("*" in origin for origin in origins):
    raise ValueError("Configure explicit CORS_ORIGINS")
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
    expose_headers=["Retry-After"],
)

daily_limiter = SlidingWindowRateLimiter(
    max_requests=int(os.getenv("TRIAGE_DAILY_LIMIT", "100")),
    window_seconds=86400,
)
triage_rate_limiter = SlidingWindowRateLimiter(
    max_requests=int(
        os.getenv(
            "TRIAGE_RATE_LIMIT",
            "10"
        )
    ),

    window_seconds=float(
        os.getenv(
            "TRIAGE_RATE_WINDOW_SECONDS",
            "60"
        )
    )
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
    
    if (
    request.method == "POST"
    and request.url.path == "/triage"
    ):

        write_request_log(
            ticket_id=None,
            result=None,
            http_status=422,
            latency_ms=None,
            error_code="VALIDATION_ERROR"
        )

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
        429: {
            "description": "Local rate limit exceeded"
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

    start_time = time.perf_counter()

    result = None

    http_status = 500

    error_code = None


    def failure(code):

        nonlocal http_status, error_code

        error_code = code

        response = error_response(code)

        http_status = response.status_code

        return response


    try:

        # ==================================
        # 1. RATE LIMITING
        # ==================================

        retry_after = (
            triage_rate_limiter.try_acquire()
        )

        if retry_after is None:
            retry_after = daily_limiter.try_acquire()

        if retry_after is not None:

            response = failure(
                "RATE_LIMIT_EXCEEDED"
            )

            response.headers["Retry-After"] = (
                str(retry_after)
            )

            return response

        # ==================================
        # 2. EXECUTE GUARDED AGENT
        # ==================================

        ticket = request.model_dump()

        result = triage_ticket(ticket)

        # ==================================
        # 3. HANDLE AGENT FAILURES
        # ==================================

        if result.get("status") not in {
            "completed",
            "escalated",
        }:

            return failure(
                get_agent_error_code(result)
            )

        # ==================================
        # 4. VALIDATE SUCCESSFUL RESPONSE
        # ==================================

        response = TriageResponse.model_validate(
            result
        )

        http_status = 200

        return response

    # ======================================
    # 5. HANDLE INFRASTRUCTURE FAILURES
    # ======================================

    except (httpx.TimeoutException, TimeoutError):

        return failure(
            "UPSTREAM_TIMEOUT"
        )

    except errors.APIError as error:

        return failure(
            get_upstream_error_code(error.code)
        )

    except Exception:

        return failure(
            "INTERNAL_ERROR"
        )

    # ======================================
    # 6. RECORD EVERY VALID TRIAGE REQUEST
    # ======================================

    finally:

        latency_ms = (
            time.perf_counter() - start_time
        ) * 1000

        write_request_log(
            ticket_id=request.ticket_id,
            result=result,
            http_status=http_status,
            latency_ms=latency_ms,
            error_code=error_code
        )
