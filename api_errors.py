
from fastapi.responses import JSONResponse


# ==========================================
# 1. STANDARD ERROR DEFINITIONS
# ==========================================

ERROR_DEFINITIONS = {

    "VALIDATION_ERROR": (
        422,
        "The submitted ticket contains invalid data."
    ),

    "AGENT_FAILURE": (
        502,
        "The triage agent could not complete the ticket."
    ),

    "TOOL_FAILURE": (
        502,
        "A required tool failed during ticket processing."
    ),

    "UPSTREAM_UNAVAILABLE": (
        503,
        "The AI service is temporarily unavailable. "
        "Please try again later."
    ),

    "UPSTREAM_TIMEOUT": (
        504,
        "The AI service took too long to respond."
    ),

    "INTERNAL_ERROR": (
        500,
        "An unexpected application error occurred."
    ),
    "RATE_LIMIT_EXCEEDED": (
    429,
    "Too many requests. Please try again later."
),
}


# ==========================================
# 2. BUILD STANDARD JSON ERROR RESPONSE
# ==========================================

def error_response(
    error_code: str,
    issues: list | None = None
) -> JSONResponse:

    status_code, message = ERROR_DEFINITIONS[
        error_code
    ]

    content = {
        "status": "error",
        "error": {
            "code": error_code,
            "message": message,
        }
    }

    if issues is not None:

        content["error"]["issues"] = issues

    return JSONResponse(
        status_code=status_code,
        content=content
    )


# ==========================================
# 3. MAP UPSTREAM HTTP ERRORS
# ==========================================

def get_upstream_error_code(
    status_code: int
) -> str:

    if status_code in {408, 504}:

        return "UPSTREAM_TIMEOUT"

    if status_code in {429, 500, 502, 503}:

        return "UPSTREAM_UNAVAILABLE"

    return "AGENT_FAILURE"


# ==========================================
# 4. MAP UNSUCCESSFUL AGENT RESULTS
# ==========================================

def get_agent_error_code(
    result: dict
) -> str:

    status = result.get("status")
    internal_error = result.get("error") or ""

    if status == "api_error":

        # Explicit timeout from main.py
        if internal_error == "upstream_timeout":

            return "UPSTREAM_TIMEOUT"

        # Existing SDK error format
        prefix = "Gemini API error: "

        if (
            isinstance(internal_error, str)
            and internal_error.startswith(prefix)
        ):

            raw_code = internal_error[
                len(prefix):
            ]

            if raw_code.isdigit():

                return get_upstream_error_code(
                    int(raw_code)
                )

        return "AGENT_FAILURE"

    # Detect tool errors in unsuccessful workflows
    tool_history = result.get("tool_history") or []

    if any(
        entry.get("status") == "error"
        for entry in tool_history
    ):

        return "TOOL_FAILURE"

    return "AGENT_FAILURE"
